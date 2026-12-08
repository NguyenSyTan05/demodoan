"""
segmenter.py (modules/live_translate)
=======================================
Cắt luồng PCM 16 kHz thành CÂU NÓI (utterance) theo khung 50 ms:
- Giữ pre-roll 300 ms bảo toàn phụ âm đầu câu.
- Mặc định: cắt sau 250 ms lặng, hoặc nhịp nghỉ 200 ms sau 2.4 s; nói liền tối đa 4.5 s.
  (Bản cũ 150 ms sau 1.8 s / tối đa 3.2 s chẻ câu tiếng Việt dài thành mảnh 2-3 từ, NLLB dịch từng mảnh
  không ngữ cảnh nên sai trật tự câu; 4.5 s vẫn giữ độ trễ chữ đầu tiên <= 5 s.)
- Đặt STT_SILENCE_MS để chọn khoảng nghỉ cố định và tắt nhánh cắt sớm.
- Tự học nền ồn thích nghi bằng thống kê phân vị (p25) tới mức ồn cao (RMS ≤ 0.085) để không bị kẹt
  bắn tiếng ồn rỗng lên GPU và giữ nguyên khả năng cắt câu khi phòng giảng ồn.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Iterator
import os

import numpy as np

try:
    from scipy.signal import butter, sosfilt

    _SEG_HP_SOS: np.ndarray | None = np.asarray(
        butter(4, 100.0, btype="highpass", fs=16_000, output="sos"),
        dtype=np.float64,
    )
except Exception:
    _SEG_HP_SOS = None
    sosfilt = None

SAMPLE_RATE = 16_000
FRAME_SAMPLES = 800  # 50 ms / khung
_NOISE_FLOOR_MIN = 0.003
_NOISE_FLOOR_MAX = 0.085
_RMS_WINDOW_FRAMES = 50  # 2.5s cửa sổ trượt ước lượng nền ồn thích nghi


def _env_float(name: str, default: float, low: float, high: float) -> float:
    raw = os.getenv(name)
    if raw is None:
        return default
    try:
        return min(high, max(low, float(raw)))
    except ValueError:
        return default


def default_max_utterance_s() -> float:
    return _env_float("STT_MAX_UTTERANCE_S", 4.5, 1.5, 15.0)


def default_silence_frames() -> int:
    """Đơn vị 100 ms tương thích biến môi trường STT_SILENCE_MS (mặc định 400 -> 4)."""
    return int(round(_env_float("STT_SILENCE_MS", 400.0, 200.0, 1500.0) / 100.0))


class UtteranceSegmenter:
    def __init__(
        self,
        max_utterance_s: float | None = None,
        pre_roll_frames: int = 6,   # 300 ms pre-roll (6 khung * 50 ms)
        min_samples: int = 2_400,   # giữ cả từ ngắn >= 0.15 s
        silence_frames: int | None = None,
    ) -> None:
        if max_utterance_s is None:
            max_utterance_s = default_max_utterance_s()
        self._explicit_silence_env = silence_frames is not None or ("STT_SILENCE_MS" in os.environ)
        self.silence_frames = silence_frames if silence_frames is not None else default_silence_frames()
        # Giữ mặc định đã benchmark; cấu hình tường minh dùng đơn vị 100 ms.
        self._silence_steps = max(4, self.silence_frames * 2) if self._explicit_silence_env else 5
        self.max_utterance_s = max_utterance_s
        self.max_samples = int(SAMPLE_RATE * max_utterance_s)
        self.pre_roll_frames = pre_roll_frames
        self.min_samples = min_samples
        self._carry = np.empty(0, dtype=np.float32)
        self._pre_roll: list[tuple[np.ndarray, float]] = []
        self._frames: list[np.ndarray] = []
        self._energies: list[float] = []
        self._speech = 0
        self._silence = 0
        self._noise_floor = 0.0035
        self._rms_window: deque[float] = deque(maxlen=_RMS_WINDOW_FRAMES)
        self._hp_zi = (
            np.zeros((_SEG_HP_SOS.shape[0], 2), dtype=np.float64)
            if _SEG_HP_SOS is not None
            else None
        )

    # ------------------------------------------------------------------
    def feed(self, samples: np.ndarray) -> list[np.ndarray]:
        """Nạp PCM float32 16 kHz; trả về danh sách câu nói đã hoàn thành (có thể rỗng)."""
        if samples.size == 0:
            return []
        sample_f32 = samples.astype(np.float32, copy=False)
        buf = np.concatenate([self._carry, sample_f32]) if self._carry.size else sample_f32
        usable = (len(buf) // FRAME_SAMPLES) * FRAME_SAMPLES
        self._carry = buf[usable:].copy() if usable < len(buf) else np.empty(0, dtype=np.float32)
        out: list[np.ndarray] = []
        for start in range(0, usable, FRAME_SAMPLES):
            utt = self._step(buf[start : start + FRAME_SAMPLES])
            if utt is not None:
                out.append(utt)
        return out

    def flush(self) -> np.ndarray | None:
        """Trả nốt câu đang dở (khi tắt mic / kết thúc phiên)."""
        if self._carry.size:
            rms = self._frame_rms(self._carry)
            self._frames.append(self._carry)
            self._energies.append(rms)
            if rms >= max(0.005, self._noise_floor * 1.15):
                self._speech += 1
            self._carry = np.empty(0, dtype=np.float32)
        if self._speech < 1 or self._is_stationary_noise():
            self._reset()
            return None
        return self._emit_all()

    # ------------------------------------------------------------------
    def _emit_all(self) -> np.ndarray | None:
        audio = np.concatenate(self._frames) if self._frames else None
        self._reset()
        if audio is None or len(audio) < self.min_samples:
            return None
        return audio

    def _reset(self) -> None:
        self._frames = []
        self._energies = []
        self._speech = 0
        self._silence = 0

    def _frame_rms(self, frame: np.ndarray) -> float:
        """Đo RMS sau khử DC và lọc thông cao bậc 4 (100 Hz) để bỏ tiếng ù quạt/điều hoà."""
        if frame.size == 0:
            return 0.0
        centered = frame.astype(np.float64) - float(np.mean(frame))
        if _SEG_HP_SOS is not None and sosfilt is not None and self._hp_zi is not None:
            filtered, self._hp_zi = sosfilt(_SEG_HP_SOS, centered, zi=self._hp_zi)
            if not np.all(np.isfinite(self._hp_zi)):
                self._hp_zi.fill(0.0)
                return float(np.sqrt(np.mean(centered * centered)))
            return float(np.sqrt(np.mean(filtered * filtered)))
        return float(np.sqrt(np.mean(centered * centered)))

    def _window_percentile(self, q: float) -> float:
        if not self._rms_window:
            return self._noise_floor
        ordered = sorted(self._rms_window)
        idx = min(len(ordered) - 1, max(0, int(q * (len(ordered) - 1))))
        return ordered[idx]

    def _is_stationary_noise(self) -> bool:
        """True nếu đoạn đang gom có năng lượng phẳng (nhiễu nền đều, không có đỉnh lời nói)."""
        if not self._energies or self._noise_floor < 0.012:
            return False
        ordered = sorted(self._energies)
        p90 = ordered[min(len(ordered) - 1, int(0.90 * (len(ordered) - 1)))]
        return p90 < max(0.009, self._noise_floor * 1.38)

    def _step(self, frame: np.ndarray) -> np.ndarray | None:
        rms = self._frame_rms(frame)
        self._rms_window.append(rms)

        # Trạng thái nghỉ: theo dõi nền ồn thích nghi (lên tới _NOISE_FLOOR_MAX), giữ 300 ms pre-roll
        if not self._frames:
            if rms < self._noise_floor:
                alpha = 0.06
            else:
                alpha = 0.12 if rms < max(0.012, self._noise_floor * 1.8) else 0.04
            self._noise_floor = min(
                _NOISE_FLOOR_MAX,
                max(_NOISE_FLOOR_MIN, (1.0 - alpha) * self._noise_floor + alpha * rms),
            )
            start_th = max(0.0075, self._noise_floor * 1.55)
            if rms < start_th:
                self._pre_roll.append((frame.copy(), rms))
                if len(self._pre_roll) > self.pre_roll_frames:
                    self._pre_roll.pop(0)
                return None
            self._frames = [f for f, _ in self._pre_roll] + [frame.copy()]
            self._energies = [e for _, e in self._pre_roll] + [rms]
            self._pre_roll = []
            self._speech, self._silence = 1, 0
            return None

        # Đang gom câu: cập nhật nền ồn thích nghi theo phân vị p25 (khóa nhanh trong ~0.6s khi phòng đột ngột ồn cao)
        if rms < self._noise_floor:
            self._noise_floor = max(_NOISE_FLOOR_MIN, 0.95 * self._noise_floor + 0.05 * rms)
        elif len(self._rms_window) >= 8:
            p25 = self._window_percentile(0.25)
            if self._noise_floor < p25 <= _NOISE_FLOOR_MAX:
                self._noise_floor = min(_NOISE_FLOOR_MAX, 0.75 * self._noise_floor + 0.25 * p25)

        self._frames.append(frame.copy())
        self._energies.append(rms)
        sustain_th = max(0.005, self._noise_floor * 1.15)
        if rms >= sustain_th:
            self._speech += 1
            self._silence = 0
        else:
            self._silence += 1

        total = len(self._frames) * FRAME_SAMPLES
        req = self._silence_steps
        if not self._explicit_silence_env and total >= int(SAMPLE_RATE * 2.4) and self._speech >= 6 and self._silence >= 4:
            return self._drop() if self._is_stationary_noise() else self._emit_all()
        # Câu thông thường (>= 200ms tiếng nói) + nghỉ đủ ngưỡng -> xuất câu.
        if self._speech >= 4 and self._silence >= req:
            return self._drop() if self._is_stationary_noise() else self._emit_all()
        # Từ ngắn ("Dạ", "Vâng", "OK" >= 100ms) + nghỉ thêm 50ms -> không bỏ sót từ ngắn
        if self._speech >= 2 and self._silence >= req + 1:
            return self._drop() if self._is_stationary_noise() else self._emit_all()
        # Nghỉ lâu hơn: xuất nếu có tiếng nói, ngược lại bỏ xung tạp âm ngắn
        if self._silence >= req + 3:
            return (self._drop() if self._is_stationary_noise() else self._emit_all()) if self._speech >= 2 else self._drop()
        # Nói liên tục >= max_utterance_s -> cắt tại khe năng lượng thấp nhất (hoặc bỏ nếu chỉ là ồn đều)
        if total >= self.max_samples:
            if self._is_stationary_noise():
                return self._drop()
            return self._split_at_dip()
        return None

    def _drop(self) -> None:
        self._reset()
        return None

    def _split_at_dip(self) -> np.ndarray | None:
        frames = self._frames
        energies = self._energies
        lo, hi = max(2, len(frames) - 18), max(3, len(frames) - 2)
        cut = min(range(lo, hi), key=lambda i: energies[i], default=len(frames))
        head = frames[:cut]
        self._frames = frames[cut:]
        self._energies = energies[cut:]
        sustain_th = max(0.005, self._noise_floor * 1.15)
        speech_flags = [e >= sustain_th for e in self._energies]
        self._speech = sum(1 for ok in speech_flags if ok)
        trailing_silence = 0
        for ok in reversed(speech_flags):
            if ok:
                break
            trailing_silence += 1
        self._silence = trailing_silence
        audio = np.concatenate(head) if head else None
        if audio is None or len(audio) < self.min_samples:
            return None
        return audio


def iter_utterances(audio: np.ndarray) -> Iterator[np.ndarray]:
    """Cắt một bản ghi PCM, giữ đuôi và thử nguyên bản khi không tách được câu.

    Dùng chung cho CLI và bản ghi mic sinh viên. Luồng mic trực tiếp vẫn giữ một
    UtteranceSegmenter cho suốt kết nối để nền ồn và âm đầu câu liên tục giữa các gói.
    """
    if audio.size == 0:
        return
    segmenter = UtteranceSegmenter()
    emitted = False
    for utterance in segmenter.feed(audio):
        emitted = True
        yield utterance
    tail = segmenter.flush()
    if tail is not None:
        emitted = True
        yield tail
    if not emitted:
        yield audio
