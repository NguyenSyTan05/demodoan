"""
segmenter.py (modules/live_translate)
=======================================
Cắt luồng PCM 16 kHz thành CÂU NÓI (utterance) theo khung 50 ms:
- Giữ pre-roll 300 ms bảo toàn phụ âm đầu câu.
- Mặc định: cắt sau 250 ms lặng, hoặc nhịp nghỉ 200 ms sau 2.4 s; nói liền tối đa 3.2 s
  (theo tài liệu C1SE.38, Bảng 107 trang 126: "default maximum utterance 3.2 s"; đổi lại 10/12/2026).
  Ghi chú đo cũ: 6 s cho WER thấp hơn trên câu giảng dài (dưới đây); muốn dùng: STT_MAX_UTTERANCE_S=6.
  (Bản cũ 150 ms sau 1.8 s / tối đa 3.2 s chẻ câu tiếng Việt dài thành mảnh 2-3 từ, NLLB dịch từng mảnh
  không ngữ cảnh nên sai trật tự câu. 4.5 s vẫn chặt đôi câu giảng thật dài 6-7 s ("hiển | thị" -> "hiện tại.
  Thị"): đo 10 câu giảng thật có chữ chuẩn, WER 3.07% ở 4.5 s -> 0.61% ở 6 s (8 s không tốt hơn). Câu có ngắt
  nghỉ vẫn hiện ~0.25 s sau khi nói xong; chỉ khi nói liền > 4.5 s không ngắt hơi chữ đầu mới chậm thêm ~1.5 s.)
- Đặt STT_SILENCE_MS để chọn khoảng nghỉ cố định và tắt nhánh cắt sớm.
- KHÔNG MẤT TỪ ở chỗ nối hai câu:
  * câu sau được mồi pre-roll bằng phần đuôi LẶNG của câu trước (phụ âm đầu nhẹ s/x/ph/th nằm trong khoảng
    lặng đó không bị rơi mất);
  * chạm giới hạn: cắt ở GIỮA khoảng lặng dài nhất trong 1.8 s cuối thay vì một khung nhỏ nhất bất kỳ
    (khung đó có thể nằm giữa một từ).
- `last_span` = (mẫu đầu, mẫu cuối) của câu vừa xuất; `last_spans` = vị trí từng câu của lần feed() gần nhất
  (một gói lớn có thể xuất nhiều câu), để đo/chấm vị trí cắt.
- Tự học nền ồn thích nghi bằng thống kê phân vị (p10; p25 cũ coi tiếng nói liền mạch là "ồn" nên cắt/bỏ âm cuối câu) tới mức ồn cao (RMS ≤ 0.085) để không bị kẹt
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
_PLATEAU_SPREAD = 1.25  # ồn đều: khung nhỏ nhất dao động trong khoảng +25%
_PLATEAU_SHARE = 0.12   # và chiếm >= 12% cửa sổ 2.5 s (một khoảng nghỉ ~0.3 s giữa hai câu)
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
    return _env_float("STT_MAX_UTTERANCE_S", 3.2, 1.5, 15.0)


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
        self._pos = 0          # vị trí (mẫu) của khung kế tiếp trong luồng
        self._utt_start = 0    # vị trí (mẫu) của self._frames[0]
        self.last_span: tuple[int, int] | None = None
        self.last_spans: list[tuple[int, int]] = []  # vị trí từng câu của lần feed() gần nhất (cùng thứ tự)
        # True = câu bị CẮT CƯỠNG BỨC vì chạm max_utterance_s (người nói chưa ngắt hơi, câu còn tiếp);
        # False = câu kết thúc theo khoảng lặng / flush. Cùng thứ tự với last_spans. Router dùng để nối câu.
        self.last_forced: bool = False
        self.last_forced_flags: list[bool] = []

    @property
    def stream_samples(self) -> int:
        """Tổng số mẫu đã nạp vào (kể cả phần lẻ chưa đủ một khung): so với last_span[1] để biết câu kết thúc bao lâu trước."""
        return self._pos + self._carry.size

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
        self.last_spans = []
        self.last_forced_flags = []
        for start in range(0, usable, FRAME_SAMPLES):
            utt = self._step(buf[start : start + FRAME_SAMPLES])
            if utt is not None:
                out.append(utt)
                self.last_spans.append(self.last_span)
                self.last_forced_flags.append(self.last_forced)
        return out

    def flush(self) -> np.ndarray | None:
        """Trả nốt câu đang dở (khi tắt mic / kết thúc phiên)."""
        if self._carry.size:
            rms = self._frame_rms(self._carry)
            if not self._frames:
                self._utt_start = self._pos
            self._pos += self._carry.size
            self._frames.append(self._carry)
            self._energies.append(rms)
            if rms >= max(0.005, self._noise_floor * 1.15):
                self._speech += 1
            self._carry = np.empty(0, dtype=np.float32)
        if self._speech < 1 or self._is_stationary_noise():
            self._reset()
            # Mẩu vừa bỏ nằm GIỮA pre-roll cũ và khung kế tiếp: pre-roll cũ không còn liền kề nên phải bỏ,
            # nếu không câu sau ghép thiếu mẩu đó và last_span lệch (router gọi flush khi đổi ngôn ngữ giữa buổi).
            self._pre_roll = []
            return None
        return self._emit_all()

    # ------------------------------------------------------------------
    def _emit_all(self) -> np.ndarray | None:
        self.last_forced = False
        audio = np.concatenate(self._frames) if self._frames else None
        if audio is not None:
            self.last_span = (self._utt_start, self._utt_start + len(audio))
        self._seed_pre_roll()
        self._reset()
        if audio is None or len(audio) < self.min_samples:
            return None
        return audio

    def _seed_pre_roll(self) -> None:
        """Mồi pre-roll cho câu sau bằng các khung LẶNG ở đuôi câu vừa đóng (liền kề khung kế tiếp).
        Âm đầu nhẹ của câu sau thường bắt đầu ngay trong khoảng lặng đó; không mồi thì phần đó bị mất."""
        n = min(self.pre_roll_frames, self._silence, len(self._frames))
        self._pre_roll = (
            [(f, e) for f, e in zip(self._frames[-n:], self._energies[-n:])] if n > 0 else []
        )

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

    def _noise_plateau(self, p10: float) -> bool:
        """True nếu >= _PLATEAU_SHARE số khung trong cửa sổ nằm sát mức p10 (<= p10 * _PLATEAU_SPREAD)."""
        if p10 <= 0.0:
            return False
        near = sum(1 for e in self._rms_window if e <= p10 * _PLATEAU_SPREAD)
        return near >= _PLATEAU_SHARE * len(self._rms_window)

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
        frame_start = self._pos
        self._pos += len(frame)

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
            self._utt_start = frame_start - sum(len(f) for f, _ in self._pre_roll)
            self._frames = [f for f, _ in self._pre_roll] + [frame.copy()]
            self._energies = [e for _, e in self._pre_roll] + [rms]
            self._pre_roll = []
            self._speech, self._silence = 1, 0
            return None

        # Đang gom câu: cập nhật nền ồn thích nghi theo phân vị p10 (khóa nhanh trong ~0.6s khi phòng đột ngột ồn cao).
        # p10 chứ không p25: nói liền 2.5 s thì 25% khung nhỏ nhất vẫn là tiếng nói -> nền ồn bị đẩy lên ngang lời nói,
        # âm cuối nhỏ dần bị coi là lặng -> cắt giữa câu / bỏ mất đoạn. Ồn đều thật thì p10 ~ p25 nên vẫn học đúng.
        if rms < self._noise_floor:
            self._noise_floor = max(_NOISE_FLOOR_MIN, 0.95 * self._noise_floor + 0.05 * rms)
        elif len(self._rms_window) >= 8:
            p10 = self._window_percentile(0.10)
            # Chỉ nâng nền ồn khi các khung nhỏ nhất dồn thành một MẶT PHẲNG (ồn đều trong các khoảng nghỉ).
            # Nói liền thì mọi khung đều có lời, khung nhỏ nhất vẫn lên xuống -> không coi là ồn
            # (nếu không, giọng nhỏ trong phòng ồn bị bỏ cả câu).
            if self._noise_plateau(p10) and self._noise_floor < p10 <= _NOISE_FLOOR_MAX:
                self._noise_floor = min(_NOISE_FLOOR_MAX, 0.75 * self._noise_floor + 0.25 * p10)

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
        # (Đã thử: "sắp chạm giới hạn thì nhịp nghỉ 100 ms là đủ để cắt" -> cắt cả trong cụm từ trước phụ âm tắc
        #  p/t/k, Whisper tự đoán nốt từ rồi đoạn sau lặp lại; giọng thật WER 3.07% -> 3.68%. Đã bỏ.)
        # Nói liên tục >= max_utterance_s -> cắt ở giữa khoảng lặng dài nhất gần cuối (hoặc bỏ nếu chỉ là ồn đều)
        if total >= self.max_samples:
            if self._is_stationary_noise():
                return self._drop()
            return self._split_at_dip()
        return None

    def _drop(self) -> None:
        self._reset()
        return None

    def _best_cut(self, sustain_th: float) -> int:
        """Chỉ số khung để cắt trong 1.8 s cuối (giữ >= 1 s ở phần đầu):
        1) giữa khoảng lặng (dưới ngưỡng nói) DÀI nhất, hoà thì lấy khoảng muộn hơn;
        2) không có khoảng lặng: giữa đoạn 3 khung có năng lượng thấp nhất (khe giữa hai âm tiết),
           không lấy một khung đơn lẻ vì dễ rơi vào giữa một từ."""
        energies = self._energies
        n = len(energies)
        lo = max(min(20, n - 3), n - 36, 2)
        hi = max(lo + 1, n - 2)
        best_len, best_cut = 0, -1
        run_start = None
        for i in range(lo, hi + 1):
            quiet = i < hi and energies[i] < sustain_th
            if quiet and run_start is None:
                run_start = i
            elif not quiet and run_start is not None:
                length = i - run_start
                if length >= best_len:
                    best_len, best_cut = length, run_start + length // 2
                run_start = None
        if best_cut > 0:
            return best_cut
        if hi - lo < 3:
            return min(range(lo, hi), key=lambda i: energies[i], default=n)
        center = min(range(lo + 1, hi - 1), key=lambda i: energies[i - 1] + energies[i] + energies[i + 1])
        return center

    def _split_at_dip(self) -> np.ndarray | None:
        frames = self._frames
        energies = self._energies
        sustain_th = max(0.005, self._noise_floor * 1.15)
        cut = self._best_cut(sustain_th)
        head = frames[:cut]
        head_len = sum(len(f) for f in head)
        self.last_forced = True
        self.last_span = (self._utt_start, self._utt_start + head_len)
        self._utt_start += head_len
        self._frames = frames[cut:]
        self._energies = energies[cut:]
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
