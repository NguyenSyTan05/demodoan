"""
speech_engine.py (modules/live_translate)
===========================================
STT qua `faster-whisper` / CTranslate2, dùng chung cho mic trực tiếp và file âm thanh.
- Đoạn ngắn dùng một lượt encoder, có thể giải mã lại khi độ tin cậy thấp.
- Silero VAD loại khoảng lặng trước nhận dạng; nhánh giải mã chuẩn có lần thử lại không VAD.
- Hỗ trợ model local, GPU và dự phòng CPU khi không nạp được GPU.
"""

from __future__ import annotations

import gc
import logging
import os
import re
import threading
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import numpy as np

from modules.live_translate.audio_utils import is_high_freq_noise, preprocess_audio_with_noise_flag
from modules.live_translate.term_fixes import fix_terms
from modules.live_translate.text_filters import _VI_DIACRITICS, forced_language_mismatch

logger = logging.getLogger("classbridge.speech_engine")

_cuda_failed = False
_fast_path_warned = False
_AI_SERVICE_ROOT = Path(__file__).resolve().parents[2]


def _min_logprob(default: float = -1.0) -> float:
    try:
        return float(os.getenv("STT_MIN_LOGPROB", str(default)))
    except ValueError:
        return default


# Gợi ý từ vựng chuyên ngành cho Whisper (đưa vào prompt của decoder). Giảng viên Việt hay chêm thuật ngữ tiếng Anh;
# không có gợi ý, Whisper phiên âm thành chữ Việt vô nghĩa ("backend" -> "backhand", "Redis" -> "ri đít").
# Mặc định TẮT (xem _domain_prompt): đo thấy prompt chèn từ khoá vào câu thật. Bật: STT_DOMAIN_PROMPT=1.
# Đổi nội dung: STT_DOMAIN_PROMPT_VI / STT_DOMAIN_PROMPT_EN.
# CHỈ là danh sách từ, không có câu dẫn: đo trên ghi âm thật, câu dẫn kiểu "Bài giảng công nghệ thông tin..." bị Whisper
# chép nguyên vào cuối phụ đề khi câu kết thúc bằng khoảng lặng. _strip_prompt_echo() cắt phần chép lại còn sót.
_DEFAULT_DOMAIN_PROMPT = {
    "vi": (
        "backend, frontend, API, request, response, server, client, database, Redis, cache, query, React, "
        "Next.js, component, state, props, hook, Flask, FastAPI, JWT, token, deploy, Docker, Git, GitHub, commit, "
        "branch, merge, framework, module, function, class, object, interface, router, endpoint, WebSocket, JSON, "
        "slide, trình chiếu slide, PowerPoint."
    ),
    "en": (
        "backend, frontend, API, request, response, server, client, database, Redis, cache, query, React, "
        "Next.js, component, state, props, hooks, Flask, FastAPI, JWT, token, deploy, Docker, Git, GitHub, commit, "
        "branch, merge, framework, module, function, class, interface, router, endpoint, WebSocket, JSON, mutex, "
        "slide, slideshow, PowerPoint."
    ),
}


def _norm_words(text: str) -> list[str]:
    return re.sub(r"[^\w\s]", " ", text.casefold()).split()


def _strip_prompt_echo(text: str, prompt: str | None) -> str:
    """Bỏ các vế câu mà Whisper chép nguyên văn từ prompt (>= 3 từ liên tiếp nằm trong prompt).
    Vế ngắn hơn (vd. "Redis.") vẫn giữ: đó thường là lời nói thật."""
    if not text or not prompt:
        return text
    hay = " " + " ".join(_norm_words(prompt)) + " "
    kept = []
    for part in re.split(r"(?<=[.!?])\s+", text.strip()):
        words = _norm_words(part)
        if len(words) >= 3 and (" " + " ".join(words) + " ") in hay:
            continue
        kept.append(part)
    return " ".join(kept).strip()


def _domain_prompt(lang: str | None) -> str | None:
    """MẶC ĐỊNH TẮT. Đo trên 160 đoạn ghi âm thật (09/12/2026): prompt đổi 74% số câu, CHÈN từ khoá vào câu không nói tới
    ("cảm ơn" -> "JSON, mutex.", "nếu là" -> "chiếu là"), làm mất 5 câu và bịa 4 câu. Thuật ngữ do bảng sửa (term_fixes)
    lo, chỉ thay cụm sai đã biết. Bật lại (chấp nhận rủi ro trên): STT_DOMAIN_PROMPT=1."""
    if os.getenv("STT_DOMAIN_PROMPT", "0").strip().lower() not in ("1", "true", "yes"):
        return None
    key = lang if lang in ("vi", "en") else "vi"
    return os.getenv(f"STT_DOMAIN_PROMPT_{key.upper()}", "").strip() or _DEFAULT_DOMAIN_PROMPT[key]


def _quality_ok(text: str, avg_lp: float, nsp: float, cr: float) -> bool:
    """Cổng chất lượng của đường giải mã nhanh (giữ nguyên điều kiện cũ).
    Khi tiếng ồn cực lớn, Whisper thường trả nsp=0.00 nhưng avg_lp rất thấp (-0.95..-1.30) kèm câu chào/câu mẫu bịa."""
    if not text:
        return False
    return not (nsp >= 0.85 or cr > 2.5 or avg_lp < _min_logprob(-0.92) or (nsp >= 0.55 and avg_lp < -0.60))


def _keep_segment(s, max_no_speech: float = 0.85) -> bool:
    if not (getattr(s, "text", "") or "").strip():
        return False
    nsp = float(getattr(s, "no_speech_prob", 0.0) or 0.0)
    lp = float(getattr(s, "avg_logprob", 0.0) or 0.0)
    cr = float(getattr(s, "compression_ratio", 0.0) or 0.0)
    if nsp >= max_no_speech:
        return False
    if cr > 2.4:
        return False
    if lp < _min_logprob(-1.0):
        return False
    if nsp >= 0.60 and lp < -0.55:
        return False
    return True


@dataclass
class SpeechResult:
    text: str
    language: str | None
    language_prob: float
    no_speech_prob: float
    avg_logprob: float
    duration: float
    # Chế độ EN mà lần giải mã đầu RÕ là câu tiếng Việt ("vi"): chữ hiện ra đã giải mã lại không dấu,
    # cờ này để router gắn language_mismatch -> giao diện giảng viên nhắc đổi nút.
    language_mismatch: str | None = None


# Byte đầu UTF-8 của mọi chữ có dấu tiếng Việt: C3-C6 (à â ă đ ĩ ơ ư...), E1 (U+1000-1FFF: ạ ả ấ ờ ữ...),
# CC-CD (dấu kết hợp U+0300-036F: "a" + dấu sắc rời). Cấm token chứa các byte này thì model không viết được chữ Việt
# (cũng mất é/ñ trong tên nước ngoài: chấp nhận ở chế độ EN).
_VI_LEAD_BYTES = frozenset({0xC3, 0xC4, 0xC5, 0xC6, 0xCC, 0xCD, 0xE1})


def _gpt2_byte_decoder() -> dict[str, int]:
    """Ký tự trong từ điển BPE byte-level của Whisper (GPT-2 bytes_to_unicode) -> byte gốc."""
    bs = [*range(ord("!"), ord("~") + 1), *range(ord("¡"), ord("¬") + 1), *range(ord("®"), ord("ÿ") + 1)]
    cs = bs[:]
    extra = 0
    for b in range(256):
        if b not in bs:
            bs.append(b)
            cs.append(256 + extra)
            extra += 1
    return {chr(c): b for b, c in zip(bs, cs)}


def _vi_letter_token_ids(hf_tokenizer) -> list[int]:
    """Mã các token viết ra (một phần) chữ có dấu; token đặc biệt <|...|> không đổi được ra byte nên bỏ qua."""
    decoder = _gpt2_byte_decoder()
    ids = []
    for piece, token_id in hf_tokenizer.get_vocab().items():
        raw = [decoder.get(ch) for ch in piece]
        if None not in raw and _VI_LEAD_BYTES.intersection(raw):
            ids.append(int(token_id))
    return sorted(ids)


# Câu tiếng Việt thật khi quên đổi nút (đo 13/12/2026, 18 câu) dài 9-53 từ; cụm ngắn như "Cờ lắp" (nói "class")
# tuy có 2 chữ dấu riêng tiếng Việt vẫn là nghe nhầm từ tiếng Anh: không gắn cờ nhắc đổi nút.
_CLEAR_VI_MIN_WORDS = 4


def _english_mode_check(text: str) -> tuple[bool, str | None]:
    """Chế độ EN (người dùng chốt 13/12/2026: cột tiếng Anh KHÔNG được ra chữ Việt).
    Trả (cần giải mã lại cấm chữ có dấu?, "vi" nếu lần đầu RÕ là câu tiếng Việt để giao diện nhắc đổi nút)."""
    fixed = fix_terms(unicodedata.normalize("NFC", text))  # NFC: "a" + dấu rời cũng bị nhận ra là chữ có dấu
    if not _VI_DIACRITICS.search(fixed):
        return False, None
    words = re.findall(r"[^\W\d_]+", fixed)
    clear_vi = len(words) >= _CLEAR_VI_MIN_WORDS and forced_language_mismatch(fixed, "en") == "vi"
    return True, ("vi" if clear_vi else None)


def _strip_vietnamese_marks(text: str) -> str:
    """Lớp chặn cuối của chế độ EN: bỏ dấu mọi chữ (NFD, bỏ dấu kết hợp; đ -> d). Bình thường không dùng tới vì
    lượt giải mã lại đã cấm token chữ có dấu."""
    plain = "".join(ch for ch in unicodedata.normalize("NFD", text) if not unicodedata.combining(ch))
    return unicodedata.normalize("NFC", plain.replace("đ", "d").replace("Đ", "D"))


class SpeechEngine(Protocol):
    name: str

    def load(self) -> None: ...

    def transcribe(self, audio: np.ndarray, language: str | None = None) -> SpeechResult | None: ...


def _register_cuda_dll_paths() -> None:
    """Bổ sung thư mục torch/lib (chứa cublas64_12.dll, cudnn_ops64_9.dll) vào PATH/DLL search trên Windows."""
    if os.name != "nt":
        return
    import sys

    candidates: list[Path] = [
        Path(sys.prefix) / "Lib" / "site-packages" / "torch" / "lib",
        _AI_SERVICE_ROOT / ".venv" / "Lib" / "site-packages" / "torch" / "lib",
        _AI_SERVICE_ROOT.parent / ".venv" / "Lib" / "site-packages" / "torch" / "lib",
        _AI_SERVICE_ROOT.parents[1] / ".venv" / "Lib" / "site-packages" / "torch" / "lib",
    ]
    custom_torch_lib = os.getenv("CLASSBRIDGE_TORCH_LIB_DIR", "").strip()
    if custom_torch_lib:
        candidates.insert(0, Path(custom_torch_lib))
    current_path = os.environ.get("PATH", "")
    for d in candidates:
        if d.is_dir():
            s = str(d)
            if s.lower() not in current_path.lower():
                os.environ["PATH"] = s + os.pathsep + os.environ.get("PATH", "")
                current_path = os.environ["PATH"]
            try:
                os.add_dll_directory(s)
            except Exception:
                pass


def _has_cublas12() -> bool:
    import ctypes.util

    _register_cuda_dll_paths()
    return bool(ctypes.util.find_library("cublas64_12"))


class WhisperEngine:
    name = "faster-whisper"

    def __init__(
        self,
        model_path: str | None = None,
        en_model_path: str | None = None,
        beam_size: int | None = None,
        device: str = "auto",
    ) -> None:
        self._explicit_init_path = model_path
        self.model_path = (
            model_path
            or os.getenv("WHISPER_VI_MODEL_PATH")
            or os.getenv("WHISPER_MODEL_PATH")
            or None
        )
        self.en_model_path = en_model_path or os.getenv("WHISPER_EN_MODEL_PATH") or None
        # Beam mặc định 1 theo tài liệu C1SE.38 (Bảng 107 trang 126: "Beam size 1 (WHISPER_BEAM_SIZE)"; đổi lại 10/12/2026).
        # Câu tin cậy thấp vẫn được cứu bằng beam 4 trên GPU (STT_ACCURACY_RESCUE). Beam 4 cho mọi câu chính xác hơn
        # với giọng nặng/từ chuyên ngành, tốn thêm phần decoder: WHISPER_BEAM_SIZE=4. CPU bị chặn tối đa 2 ở transcribe().
        try:
            env_beam = int(os.getenv("WHISPER_BEAM_SIZE", "1"))
        except ValueError:
            env_beam = 1
        self.beam_size = max(1, beam_size if beam_size is not None else env_beam)
        self.requested_device = os.getenv("WHISPER_DEVICE", device).lower()
        self.device = "cpu"
        self.compute_type = "int8"
        self.model = None
        self.en_model = None
        self._vi_source: str | None = None
        self._tok_cache: dict[tuple[int, str], tuple[object, list[int], list[int]]] = {}
        self._vi_block_cache: dict[int, list[int]] = {}
        self._lock = threading.Lock()

    # ------------------------------------------------------------------
    @staticmethod
    def _has_real_model(folder: str | Path) -> bool:
        """model.bin thật, không phải con trỏ Git LFS (~134 byte) khi clone mà chưa `git lfs pull`."""
        try:
            return os.path.getsize(os.path.join(str(folder), "model.bin")) >= 1_000_000
        except OSError:
            return False

    @classmethod
    def _first_existing_dir(cls, candidates: list[str | Path | None]) -> str | None:
        for raw in candidates:
            if not raw:
                continue
            path = str(raw)
            if not os.path.isabs(path):
                rel_candidate = _AI_SERVICE_ROOT / path
                if rel_candidate.is_dir() and cls._has_real_model(rel_candidate):
                    return str(rel_candidate)
            if os.path.isdir(path) and cls._has_real_model(path):
                return path
            if os.path.isfile(os.path.join(path, "model.bin")) or (
                not os.path.isabs(path) and (_AI_SERVICE_ROOT / path / "model.bin").is_file()
            ):
                logger.warning("Bỏ qua %s: model.bin là con trỏ Git LFS chưa tải (chạy git lfs pull).", path)
        return None

    def _resolve_source(self) -> str:
        # Máy yếu: WHISPER_HF_REPO=Systran/faster-whisper-small (tài liệu mục 10.7.1). Bản whisper-small-classroom
        # của nhóm không còn trọng số (chỉ còn con trỏ LFS) nên đã bỏ nhánh WHISPER_FAST_MODEL (12/12/2026).
        local_turbo = self._first_existing_dir([
            _AI_SERVICE_ROOT / "trained_models" / "stt" / "whisper-large-v3-turbo-ct2",
        ])
        has_local_turbo = bool(local_turbo and os.path.isfile(os.path.join(local_turbo, "model.bin")))

        is_legacy_env_ct2 = (
            self._explicit_init_path is None
            and self.model_path is not None
            and any(k in self.model_path.replace("\\", "/").lower() for k in ("model_vi_ct2", "decoder-micro1"))
            and os.getenv("WHISPER_FORCE_LEGACY_CT2") != "1"
        )
        # Thứ tự theo tài liệu C1SE.38 (mục 10.7.1, Bảng 210): 1) WHISPER_MODEL_PATH nếu đặt và tồn tại;
        # WHISPER_HF_REPO đặt tường minh (vd. Systran/faster-whisper-small cho máy yếu) là lựa chọn của người chạy nên
        # được dùng cả khi có thư mục turbo; 2) thư mục turbo cục bộ; 3) các repo Hugging Face mặc định.
        hf_override = os.getenv("WHISPER_HF_REPO", "").strip()
        use_model_path = bool(self.model_path) and not (has_local_turbo and is_legacy_env_ct2)
        if use_model_path:
            explicit = self._first_existing_dir([self.model_path])
            if explicit:
                return explicit
            if "/" in str(self.model_path):
                try:
                    from huggingface_hub import snapshot_download

                    return snapshot_download(self.model_path, local_files_only=True)
                except Exception:
                    pass
            logger.warning("WHISPER_MODEL_PATH không tồn tại (%s), chuyển sang model chuẩn.", self.model_path)

        if hf_override:
            try:
                from huggingface_hub import snapshot_download

                return snapshot_download(hf_override, local_files_only=True)
            except Exception:
                logger.info("WHISPER_HF_REPO=%s chưa có trong cache, faster-whisper sẽ tải lần đầu.", hf_override)
                return hf_override

        if has_local_turbo:
            return str(local_turbo)

        for hf_repo in (
            "deepdml/faster-whisper-large-v3-turbo-ct2",
            "mobiuslabsgmbh/faster-whisper-large-v3-turbo",
            "Systran/faster-whisper-small",
        ):
            try:
                from huggingface_hub import snapshot_download

                return snapshot_download(hf_repo, local_files_only=True)
            except Exception:
                continue

        local_fallback = self._first_existing_dir([os.getenv("WHISPER_FALLBACK_MODEL_DIR")])
        if local_fallback:
            return local_fallback
        return hf_override or "deepdml/faster-whisper-large-v3-turbo-ct2"

    def _resolve_en_source(self) -> str | None:
        if self._vi_source and "large-v3-turbo" in self._vi_source.lower() and os.getenv("WHISPER_FORCE_LEGACY_CT2") != "1":
            return None
        if not self.en_model_path:
            return None
        return self._first_existing_dir([self.en_model_path])

    def _device_candidates(self, source: str = "") -> list[tuple[str, str]]:
        global _cuda_failed
        candidates: list[tuple[str, str]] = []
        if self.requested_device in ("auto", "cuda") and not _cuda_failed:
            try:
                import ctranslate2

                if ctranslate2.get_cuda_device_count() > 0 and _has_cublas12():
                    forced_ct = os.getenv("WHISPER_COMPUTE_TYPE", "").strip().lower()
                    if forced_ct in ("float16", "int8_float16", "int8"):
                        candidates.append(("cuda", forced_ct))
                    # Benchmark thực tế trên RTX 3050: whisper-small chạy float16 (~230ms) nhanh hơn
                    # int8_float16 (~272ms); còn large-v3-turbo chạy int8_float16 (~468ms) nhanh và nhẹ VRAM hơn.
                    if "small" in source.lower():
                        order = [("cuda", "float16"), ("cuda", "int8_float16")]
                    else:
                        order = [("cuda", "int8_float16"), ("cuda", "float16")]
                    for pair in order:
                        if pair not in candidates:
                            candidates.append(pair)
            except Exception:
                pass
        candidates.append(("cpu", "int8"))
        return candidates

    def _load_ct2_model(self, source: str, probe_lang: str):
        from faster_whisper import WhisperModel

        global _cuda_failed
        cpu_threads = min(4, os.cpu_count() or 4)
        probe = np.zeros(16_000, dtype=np.float32)

        for device, compute_type in self._device_candidates(source):
            model = None
            try:
                model = WhisperModel(
                    source,
                    device=device,
                    compute_type=compute_type,
                    cpu_threads=cpu_threads,
                    num_workers=1,
                )
                if device == "cuda":
                    list(model.transcribe(probe, language=probe_lang, beam_size=1, without_timestamps=True)[0])
                return model, device, compute_type
            except Exception as exc:  # noqa: BLE001
                del model
                gc.collect()
                if device == "cuda" and compute_type == "float16":
                    _cuda_failed = True
                logger.warning("WhisperEngine không dùng được %s/%s cho %s: %s", device, compute_type, source, exc)
        raise RuntimeError(f"Không nạp được model Whisper ({source}) trên bất kỳ thiết bị nào")

    def _enough_free_ram_for_second_model(self) -> bool:
        default_min = "300" if self.device == "cuda" else "700"
        min_free_mb = int(os.getenv("WHISPER_EN_MIN_FREE_MB", default_min))
        try:
            import psutil

            free_mb = psutil.virtual_memory().available // (1024 * 1024)
        except Exception:
            return True
        if free_mb < min_free_mb:
            logger.warning(
                "RAM trống %d MB < %d MB: tạm dùng model chính cho tiếng Anh.",
                free_mb, min_free_mb,
            )
            return False
        return True

    def _ensure_en_model(self):
        if self.en_model is not None:
            return self.en_model
        en_source = self._resolve_en_source()
        vi_source = self._vi_source or self._resolve_source()
        if en_source and os.path.abspath(en_source) != os.path.abspath(vi_source):
            if not self._enough_free_ram_for_second_model():
                return self.model
            try:
                en_model, en_dev, en_ct = self._load_ct2_model(en_source, probe_lang="en")
                self.en_model = en_model
                logger.info("✅ WhisperEngine (EN): %s (%s/%s)", en_source, en_dev, en_ct)
                return self.en_model
            except Exception as exc:  # noqa: BLE001
                logger.warning("Không nạp được model EN riêng (%s), dùng chung model chính: %s", en_source, exc)
        self.en_model = self.model
        return self.en_model

    @staticmethod
    def _pre_vad_enabled() -> bool:
        return os.getenv("STT_PRE_VAD", "1").strip().lower() not in ("0", "false", "no")

    @staticmethod
    def _has_speech_vad(raw_audio: np.ndarray, processed: np.ndarray) -> bool:
        """Cổng Silero VAD siêu nhẹ (~5 ms CPU) chặn xung nhiễu ồn cao trước khi tốn ~380 ms GPU Encoder.
        Không chặn đoạn siêu ngắn (< 0.22 s) để bảo toàn từ phản hồi ngắn ("Dạ", "OK", "Yes").
        Với tín hiệu đã đủ lớn (raw_rms >= 0.015), chấm trên audio gốc để tránh xung lọc thông cao đầu đoạn."""
        if processed.size < 3_520:
            return True
        try:
            from faster_whisper.vad import VadOptions, get_speech_timestamps

            raw_f32 = np.asarray(raw_audio, dtype=np.float32).ravel()
            if raw_f32.size == processed.size and np.all(np.isfinite(raw_f32)):
                raw_rms = float(np.sqrt(np.mean(raw_f32 * raw_f32)))
                vad_in = np.ascontiguousarray(np.clip(raw_f32, -1.0, 1.0), dtype=np.float32) if raw_rms >= 0.015 else processed
            else:
                vad_in = processed
            opts = VadOptions(
                threshold=0.28,
                min_speech_duration_ms=120,
                min_silence_duration_ms=250,
                speech_pad_ms=250,
            )
            stamps = get_speech_timestamps(vad_in, opts)
            if not stamps:
                return False
            if vad_in.size >= 16_000:
                voiced = sum(int(t["end"]) - int(t["start"]) for t in stamps)
                if voiced < 2_400:  # < 150 ms giọng thật trên đoạn >= 1s -> chỉ là tiếng gõ/va đập ngắn
                    return False
            return True
        except Exception:
            return True

    def load(self, preload_en: bool = False) -> None:
        vi_source = self._resolve_source()
        vi_model, device, compute_type = self._load_ct2_model(vi_source, probe_lang="vi")
        self.model, self.device, self.compute_type = vi_model, device, compute_type
        self._vi_source = vi_source
        logger.info("✅ WhisperEngine (VI/Auto): %s (%s/%s, beam=%d)", vi_source, device, compute_type, self.beam_size)

        if self._pre_vad_enabled():
            # Khởi động ấm Silero VAD ONNX ngay lúc nạp model để câu đầu tiên không bị trễ
            zero = np.zeros(16_000, dtype=np.float32)
            self._has_speech_vad(zero, zero)

        should_preload_en = (
            preload_en
            or self.device == "cuda"
            or os.getenv("WHISPER_PRELOAD_EN") == "1"
        ) and os.getenv("WHISPER_PRELOAD_EN") != "0"
        if should_preload_en:
            self._ensure_en_model()

    def _decode_once(
        self,
        active_model,
        processed: np.ndarray,
        lang: str | None,
        effective_beam: int,
        *,
        use_vad: bool = True,
        max_no_speech: float = 0.90,
        block_vi: bool = False,
    ) -> tuple[list, object]:
        vad_opts = {
            "threshold": 0.22,
            "min_speech_duration_ms": 80,
            "min_silence_duration_ms": 250,
            "speech_pad_ms": 350,
        }
        segments, info = active_model.transcribe(
            processed,
            language=lang,
            beam_size=effective_beam,
            best_of=1,
            temperature=0.0,
            condition_on_previous_text=False,
            repetition_penalty=1.08,
            no_repeat_ngram_size=3,
            without_timestamps=True,
            initial_prompt=_domain_prompt(lang),
            hotwords=None,
            compression_ratio_threshold=2.6,
            log_prob_threshold=None,
            no_speech_threshold=0.92,
            vad_filter=use_vad,
            vad_parameters=vad_opts if use_vad else None,
            suppress_tokens=[-1, *self._vi_block_ids(active_model)] if block_vi else [-1],
        )
        kept = [s for s in segments if _keep_segment(s, max_no_speech=max_no_speech)]
        return kept, info

    def _decode_with_vad_rescue(
        self,
        active_model,
        processed: np.ndarray,
        lang: str | None,
        effective_beam: int,
        rms: float,
        *,
        max_no_speech: float = 0.90,
        block_vi: bool = False,
    ) -> tuple[list, object]:
        kept, info = self._decode_once(
            active_model, processed, lang, effective_beam, use_vad=True, max_no_speech=max_no_speech,
            block_vi=block_vi,
        )
        if not kept and processed.size >= 4_000 and rms >= 0.015:
            kept, info = self._decode_once(
                active_model, processed, lang, effective_beam, use_vad=False, max_no_speech=max_no_speech,
                block_vi=block_vi,
            )
        return kept, info

    def _vi_block_ids(self, active_model) -> list[int]:
        """Danh sách token chữ có dấu của model này (tính một lần, ~2.600 mã)."""
        key = id(active_model)
        ids = self._vi_block_cache.get(key)
        if ids is None:
            ids = self._vi_block_cache[key] = _vi_letter_token_ids(active_model.hf_tokenizer)
        return ids

    def _get_cached_decoder_setup(self, active_model, det_lang: str):
        hint = _domain_prompt(det_lang)
        # Khoá cache gồm cả gợi ý: đổi STT_DOMAIN_PROMPT_* lúc chạy (test, đánh giá) không dùng nhầm prompt cũ.
        key = (id(active_model), det_lang, hint or "")
        cached = self._tok_cache.get(key)
        if cached is not None:
            return cached
        from faster_whisper.transcribe import Tokenizer, get_suppressed_tokens

        tok = Tokenizer(active_model.hf_tokenizer, True, task="transcribe", language=det_lang)
        previous = tok.encode(" " + hint) if hint else []
        prompt = list(active_model.get_prompt(tok, previous, without_timestamps=True))
        suppressed = list(get_suppressed_tokens(tok, (-1,)))
        if len(self._tok_cache) >= 64:  # nhiều phòng, mỗi phòng một danh sách: không để cache phình vô hạn
            self._tok_cache.clear()
        self._tok_cache[key] = (tok, prompt, suppressed)
        return tok, prompt, suppressed

    def _fast_single_pass_decode(
        self,
        active_model,
        processed: np.ndarray,
        lang: str | None,
        effective_beam: int,
    ) -> SpeechResult | None:
        from faster_whisper.transcribe import get_compression_ratio, pad_or_trim

        feats = active_model.feature_extractor(processed)[..., :-1]
        if feats.shape[-1] <= 0:
            return None
        seg_feat = pad_or_trim(feats)
        enc_out = active_model.encode(seg_feat)

        ambiguous_lang = False
        if lang in ("vi", "en"):
            det_lang = lang
            det_prob = 1.0
        else:
            lang_res = active_model.model.detect_language(enc_out)[0]
            probs = {tok[2:-2]: float(p) for tok, p in lang_res}
            top_tok, top_prob = lang_res[0]
            top_code = top_tok[2:-2]
            p_vi = probs.get("vi", 0.0)
            p_en = probs.get("en", 0.0)
            bi_sum = p_vi + p_en
            if top_code not in ("vi", "en") and bi_sum < 0.05 and float(top_prob) >= 0.78:
                del enc_out
                return None
            det_lang = "en" if (top_code == "en" or p_en > p_vi * 1.10) else "vi"
            det_prob = (p_en if det_lang == "en" else p_vi) / bi_sum if bi_sum > 1e-6 else float(top_prob)
            if max(p_vi, p_en) < 0.65 or det_prob < 0.75:
                ambiguous_lang = True

        duration_s = processed.size / 16_000.0
        # Tiếng Việt UTF-8 BPE tốn ~18-22 token/giây khi nói nhanh; giới hạn 288 tránh cắt cụt cuối câu dài
        dyn_max_len = min(288, max(36, int(duration_s * 22.0) + 16))

        # Decode tất định (temperature 0): cùng (ngôn ngữ, beam) trên cùng enc_out luôn ra cùng kết quả.
        # Nhớ lại để lượt "thử ngôn ngữ còn lại" không decode lại đúng thứ bước chống lật ngôn ngữ đã thử.
        decoded: dict[tuple[str, int, bool], tuple[str, float, float, float]] = {}

        def _decode_from_enc(lang_code: str, beam: int, block_vi: bool = False) -> tuple[str, float, float, float]:
            key = (lang_code, beam, block_vi)
            if key not in decoded:
                decoded[key] = _decode_uncached(lang_code, beam, block_vi)
            return decoded[key]

        def _decode_uncached(lang_code: str, beam: int, block_vi: bool) -> tuple[str, float, float, float]:
            tok_l, prompt_l, supp_l = self._get_cached_decoder_setup(active_model, lang_code)
            if block_vi:
                supp_l = [*supp_l, *self._vi_block_ids(active_model)]
            gen_l = active_model.model.generate(
                enc_out,
                [prompt_l],
                beam_size=beam,
                patience=1.2 if beam > 1 else 1.0,
                length_penalty=1.0,
                # max_length của CT2 tính CẢ token prompt: phải cộng độ dài prompt (gợi ý từ vựng ~100 token),
                # nếu không câu bị cụt ("How do we detect and"). Whisper tối đa 448 vị trí.
                max_length=min(448, len(prompt_l) + dyn_max_len),
                repetition_penalty=1.08,
                no_repeat_ngram_size=3,
                suppress_blank=True,
                suppress_tokens=supp_l,
                return_scores=True,
                return_no_speech_prob=True,
            )[0]
            if not gen_l.sequences_ids or not gen_l.sequences_ids[0]:
                return "", float("-inf"), 1.0, 99.0  # không sinh được token nào: coi như không có lời
            raw_toks = [t for t in gen_l.sequences_ids[0] if t < tok_l.eot]
            s_len = len(gen_l.sequences_ids[0])
            # CT2 đã chuẩn hoá score theo độ dài (length_penalty=1).
            # Khôi phục avg_logprob như faster-whisper, gồm token kết thúc câu.
            lp = float(gen_l.scores[0]) * s_len / (s_len + 1) if gen_l.scores else float("-inf")
            nsp_l = float(getattr(gen_l, "no_speech_prob", 0.0) or 0.0)
            txt_l = tok_l.decode(raw_toks).strip()
            cr_l = float(get_compression_ratio(txt_l)) if txt_l else 99.0
            del gen_l
            return txt_l, lp, nsp_l, cr_l

        text, avg_lp, nsp, cr = _decode_from_enc(det_lang, effective_beam)

        rescue_enabled = os.getenv("STT_ACCURACY_RESCUE", "1").strip().lower() not in ("0", "false", "no")
        # Không chạy cứu hộ khi lượt đầu là nhiễu thuần (nsp >= 0.55 hoặc avg_lp < -0.95) để tránh ép bịa câu chào mẫu
        plausible_speech = nsp < 0.55 and (not text or avg_lp >= -0.95)
        if rescue_enabled and self.device == "cuda" and plausible_speech:
            rescue_beam = max(4, effective_beam)
            # 1) Cứu hộ Beam-4 ngay trên enc_out sẵn có (0ms tốn thêm Encoder!) khi câu ồn/giọng nặng có độ tự tin thấp
            if effective_beam < rescue_beam and (not text or avg_lp < -0.32 or cr > 2.05):
                txt_b, lp_b, nsp_b, cr_b = _decode_from_enc(det_lang, rescue_beam)
                if txt_b and cr_b <= 2.5 and nsp_b < 0.70 and (not text or lp_b > avg_lp - 0.04):
                    text, avg_lp, nsp, cr = txt_b, lp_b, nsp_b, cr_b

            # 2) Chống lật ngôn ngữ VI <-> EN khi giọng đặc trưng (Ấn, Scotland, Việt nói Anh...) đi kèm tiếng ồn lớn
            if lang is None and nsp < 0.55 and avg_lp >= -0.95 and (ambiguous_lang or avg_lp < -0.52):
                alt_lang = "en" if det_lang == "vi" else "vi"
                txt_a, lp_a, nsp_a, cr_a = _decode_from_enc(alt_lang, rescue_beam)
                if txt_a and cr_a <= 2.4 and nsp_a < 0.75 and lp_a > avg_lp + 0.06:
                    text, avg_lp, nsp, cr = txt_a, lp_a, nsp_a, cr_a
                    det_lang = alt_lang
                    det_prob = max(det_prob, 0.75)

        # Đoạn ngắn hay bị nhận sai ngôn ngữ (vd. tiếng Anh giọng Việt bị nhận là tiếng Việt) -> ra chữ vô nghĩa, điểm tin cậy rất thấp,
        # bị cổng chất lượng loại và mất cả đoạn. Khi tự nhận ngôn ngữ mà lần giải mã bị loại, thử giải mã lại bằng ngôn ngữ còn lại,
        # DÙNG LẠI đầu ra encoder (chỉ tốn thêm phần decoder). Vẫn qua đúng cổng chất lượng. Tắt: STT_RETRY_OTHER_LANG=0.
        if lang is None and self._retry_other_lang_enabled() and not _quality_ok(text, avg_lp, nsp, cr):
            alt_lang = "en" if det_lang == "vi" else "vi"
            txt_r, lp_r, nsp_r, cr_r = _decode_from_enc(alt_lang, effective_beam)
            if _quality_ok(txt_r, lp_r, nsp_r, cr_r):
                logger.debug("Đoạn bị loại khi nhận %s, cứu bằng %s (logprob %.2f)", det_lang, alt_lang, lp_r)
                text, avg_lp, nsp, cr = txt_r, lp_r, nsp_r, cr_r
                det_lang = alt_lang
                det_prob = max(det_prob, 0.75)

        # Giảng viên chọn EN mà ra chữ Việt: bảng term_fixes sửa trước ("Cờ lách" -> "Class", chạy lại trong
        # transcribe()); còn chữ Việt thì giải mã lại trên enc_out sẵn có, cấm token chữ có dấu (cùng beam).
        # Câu RÕ là tiếng Việt (quên đổi nút) cũng giải mã lại, nhưng gắn cờ để giao diện nhắc đổi nút. Đo 13/12/2026 trên
        # 18 câu như vậy: 14 câu không qua cổng chất lượng sau khi cấm dấu -> không hiện gì (và không có lời nhắc).
        mismatch = None
        if lang == "en" and text:
            redo, mismatch = _english_mode_check(text)
            if redo:
                text, avg_lp, nsp, cr = _decode_from_enc("en", effective_beam, True)

        del enc_out

        if not _quality_ok(text, avg_lp, nsp, cr):
            return None

        return SpeechResult(
            text=text,
            language=det_lang,
            language_prob=det_prob,
            no_speech_prob=nsp,
            avg_logprob=avg_lp,
            duration=round(processed.size / 16_000.0, 3),
            language_mismatch=mismatch,
        )

    # ------------------------------------------------------------------
    @staticmethod
    def _retry_other_lang_enabled() -> bool:
        """Bật mặc định (PO duyệt 04/12/2026, xem docs SDD STT_accuracy 07-findings). Tắt: STT_RETRY_OTHER_LANG=0."""
        return os.getenv("STT_RETRY_OTHER_LANG", "1").strip().lower() not in ("0", "false", "no")

    def transcribe(self, audio: np.ndarray, language: str | None = None) -> SpeechResult | None:
        """Nhận dạng rồi sửa các thuật ngữ IT bị phiên âm sai (term_fixes) trước khi chuyển sang dịch."""
        result = self._transcribe_raw(audio, language)
        if result is not None and result.text:
            result.text = fix_terms(_strip_prompt_echo(result.text, _domain_prompt(result.language)))
            if language == "en" and _VI_DIACRITICS.search(unicodedata.normalize("NFC", result.text)):
                # Lớp chặn cuối: cột tiếng Anh không bao giờ ra chữ Việt, kể cả đường giải mã nào chưa lường tới.
                logger.warning("Chế độ EN vẫn còn chữ có dấu sau giải mã lại: bỏ dấu")
                result.text = _strip_vietnamese_marks(result.text)
            if not result.text:
                return None  # cả câu chỉ là chép lại prompt: coi như không có lời
        return result

    def _transcribe_raw(self, audio: np.ndarray, language: str | None = None) -> SpeechResult | None:
        if self.model is None:
            raise RuntimeError("Whisper model is not loaded")
        if audio.size == 0:
            return None

        processed, noise = preprocess_audio_with_noise_flag(audio)
        rms = float(np.sqrt(np.mean(processed * processed)))
        peak = float(np.max(np.abs(processed)))
        if (rms < 0.004 and peak < 0.012) or (noise if noise is not None else is_high_freq_noise(processed)):
            return None
        if self._pre_vad_enabled() and not self._has_speech_vad(audio, processed):
            return None

        lang = language if language in ("vi", "en") else None
        effective_beam = self.beam_size if self.device == "cuda" else max(1, min(2, self.beam_size))

        with self._lock:
            active_model = self._ensure_en_model() if lang == "en" else self.model
            if active_model is None:
                raise RuntimeError("Whisper model is not loaded")

            if (
                processed.size <= 16_000 * 28
                and hasattr(active_model, "encode")
                and hasattr(active_model, "feature_extractor")
                and hasattr(active_model, "hf_tokenizer")
            ):
                try:
                    return self._fast_single_pass_decode(active_model, processed, lang, effective_beam)
                except Exception:
                    # Nhánh nhanh dùng hàm nội bộ của faster-whisper nên có thể hỏng sau khi nâng phiên bản:
                    # báo WARNING đầy đủ một lần, các lần sau chỉ ghi DEBUG để không làm ngập log.
                    global _fast_path_warned
                    if not _fast_path_warned:
                        _fast_path_warned = True
                        logger.warning(
                            "Nhánh giải mã nhanh lỗi, chuyển sang transcribe chuẩn (chậm hơn). "
                            "Kiểm tra phiên bản faster-whisper.", exc_info=True,
                        )
                    else:
                        logger.debug("Fallback sang transcribe chuẩn", exc_info=True)

            kept, info = self._decode_with_vad_rescue(
                active_model, processed, lang, effective_beam, rms
            )
            # Như nhánh nhanh: chọn EN mà ra chữ Việt -> giải mã lại, cấm chữ có dấu; câu rõ tiếng Việt thì gắn cờ.
            mismatch = None
            if lang == "en":
                redo, mismatch = _english_mode_check(" ".join(s.text.strip() for s in kept))
                if redo:
                    kept, info = self._decode_with_vad_rescue(
                        active_model, processed, lang, effective_beam, rms, block_vi=True
                    )
            det_lang = lang or getattr(info, "language", None)
            det_prob = 1.0 if lang else float(getattr(info, "language_probability", 0.0) or 0.0)

            if lang is None and det_lang not in ("vi", "en"):
                if det_prob >= 0.78:
                    return None
                kept, info = self._decode_with_vad_rescue(
                    self.model, processed, "vi", effective_beam, rms, max_no_speech=0.75
                )
                det_lang = "vi"

        if not kept:
            return None
        return SpeechResult(
            text=" ".join(s.text.strip() for s in kept),
            language=det_lang,
            language_prob=det_prob,
            no_speech_prob=max(float(getattr(s, "no_speech_prob", 0.0)) for s in kept),
            avg_logprob=sum(float(getattr(s, "avg_logprob", 0.0)) for s in kept) / len(kept),
            duration=float(getattr(info, "duration", 0.0) or 0.0),
            language_mismatch=mismatch,
        )
