"""
speech_engine.py (modules/live_translate)
===========================================
Lớp STT hoán đổi được (`SpeechEngine`). Hiện có một triển khai: `WhisperEngine`
(faster-whisper / CTranslate2). Muốn dùng model Whisper đã fine-tune của tan-main, chỉ cần
trỏ biến môi trường WHISPER_MODEL_PATH tới thư mục CT2 (có model.bin) — không phải sửa router.

Nguồn gốc (theo CLAUDE.md):
- [EXISTING] faster-whisper, model nền Systran/faster-whisper-small.
- [EXISTING / từ tan-main] tham số giải mã (beam 2, repetition_penalty 1.2, no_repeat_ngram 3,
  Silero VAD có đệm 400 ms, prompt tiếng Việt) trong unified_speech_recognizer.py.
- [CUSTOM — điều chỉnh của nhóm]
  * Chọn thiết bị bằng ctranslate2 và KIỂM TRA thật bằng một lần giải mã thử; nếu thiếu
    cuBLAS/cuDNN thì tự lùi về CPU int8 (bản gốc chọn bằng torch.cuda hoặc chỉ bắt lỗi lúc nạp).
  * Prompt tiếng Việt chỉ dùng khi ép language="vi" (không dùng ở chế độ tự nhận).
  * Cho phép ép ngôn ngữ: bỏ bước nhận diện ngôn ngữ, đo thực tế nhanh ~2 lần trên CPU.
"""

from __future__ import annotations

import logging
import os
import threading
from dataclasses import dataclass
from typing import Protocol

import numpy as np

logger = logging.getLogger("classbridge.speech_engine")

_cuda_failed = False  # nhớ lỗi CUDA trong suốt vòng đời tiến trình

VI_INITIAL_PROMPT = (
    "Xin chào, đây là bài giảng bằng tiếng Việt, có đầy đủ dấu thanh và dấu câu."
)


@dataclass
class SpeechResult:
    text: str
    language: str | None          # ngôn ngữ Whisper phát hiện/được ép ("en", "vi", ...)
    language_prob: float
    no_speech_prob: float         # lớn nhất trong các đoạn giữ lại
    avg_logprob: float            # trung bình các đoạn giữ lại
    duration: float


class SpeechEngine(Protocol):
    name: str

    def load(self) -> None: ...

    def transcribe(self, audio: np.ndarray, language: str | None = None) -> SpeechResult | None: ...


class WhisperEngine:
    name = "faster-whisper"

    def __init__(
        self,
        model_path: str | None = None,
        beam_size: int = 2,
        device: str = "auto",
    ) -> None:
        self.model_path = model_path or os.getenv("WHISPER_MODEL_PATH") or None
        self.beam_size = beam_size
        self.requested_device = device
        self.device = "cpu"
        self.compute_type = "int8"
        self.model = None
        self._lock = threading.Lock()

    # ------------------------------------------------------------------
    def _resolve_source(self) -> str:
        if self.model_path and os.path.isdir(self.model_path):
            return self.model_path
        if self.model_path:
            logger.warning("WHISPER_MODEL_PATH không tồn tại (%s), dùng model nền.", self.model_path)
        try:
            from huggingface_hub import snapshot_download

            return snapshot_download("Systran/faster-whisper-small", local_files_only=True)
        except Exception:
            return "small"  # faster-whisper sẽ tự tải

    def load(self) -> None:
        from faster_whisper import WhisperModel

        source = self._resolve_source()
        global _cuda_failed
        candidates: list[tuple[str, str]] = []
        # Đã thử CUDA và lỗi (thiếu cuBLAS/cuDNN) thì không thử lại trong cùng tiến trình:
        # đo thực tế thấy nạp CUDA lần thứ hai sau khi lỗi có thể treo.
        if self.requested_device in ("auto", "cuda") and not _cuda_failed:
            try:
                import ctranslate2

                if ctranslate2.get_cuda_device_count() > 0:
                    candidates.append(("cuda", "float16"))
            except Exception:
                pass
        candidates.append(("cpu", "int8"))

        probe = np.zeros(16_000, dtype=np.float32)
        for device, compute_type in candidates:
            try:
                model = WhisperModel(source, device=device, compute_type=compute_type)
                # Lỗi thiếu cublas64_12.dll chỉ xuất hiện khi giải mã, nên phải thử thật
                list(model.transcribe(probe, language="en", beam_size=1, without_timestamps=True)[0])
                self.model, self.device, self.compute_type = model, device, compute_type
                logger.info("✅ WhisperEngine: %s (%s/%s)", source, device, compute_type)
                return
            except Exception as exc:  # noqa: BLE001
                if device == "cuda":
                    _cuda_failed = True
                logger.warning("WhisperEngine không dùng được %s/%s: %s", device, compute_type, exc)
        raise RuntimeError("Không nạp được model Whisper trên bất kỳ thiết bị nào")

    # ------------------------------------------------------------------
    def transcribe(self, audio: np.ndarray, language: str | None = None) -> SpeechResult | None:
        if self.model is None:
            raise RuntimeError("Whisper model is not loaded")
        if audio.size == 0:
            return None
        lang = language if language in ("vi", "en") else None  # None = tự nhận

        with self._lock:
            segments, info = self.model.transcribe(
                audio,
                language=lang,
                beam_size=self.beam_size,
                temperature=0.0,
                condition_on_previous_text=False,
                repetition_penalty=1.2,
                no_repeat_ngram_size=3,
                without_timestamps=True,
                initial_prompt=VI_INITIAL_PROMPT if lang == "vi" else None,
                compression_ratio_threshold=2.4,
                log_prob_threshold=-1.0,
                no_speech_threshold=0.6,
                vad_filter=True,
                vad_parameters={
                    "threshold": 0.35,
                    "min_speech_duration_ms": 150,
                    "min_silence_duration_ms": 300,
                    "speech_pad_ms": 400,
                },
            )
            kept = [s for s in segments if s.text.strip() and getattr(s, "no_speech_prob", 0.0) < 0.65]

        if not kept:
            return None
        return SpeechResult(
            text=" ".join(s.text.strip() for s in kept),
            language=lang or getattr(info, "language", None),
            language_prob=float(getattr(info, "language_probability", 0.0) or 0.0),
            no_speech_prob=max(float(getattr(s, "no_speech_prob", 0.0)) for s in kept),
            avg_logprob=sum(float(getattr(s, "avg_logprob", 0.0)) for s in kept) / len(kept),
            duration=float(getattr(info, "duration", 0.0) or 0.0),
        )
