"""Tests cho segmenter.py — cắt câu nói theo khoảng lặng bằng âm thanh tổng hợp."""

from __future__ import annotations

import numpy as np

from modules.live_translate.segmenter import FRAME_SAMPLES, SAMPLE_RATE, UtteranceSegmenter, iter_utterances

RNG = np.random.default_rng(0)


def speech(seconds: float, amp: float = 0.2) -> np.ndarray:
    return (RNG.normal(size=int(SAMPLE_RATE * seconds)) * amp).astype(np.float32)


def silence(seconds: float) -> np.ndarray:
    return np.zeros(int(SAMPLE_RATE * seconds), dtype=np.float32)


def feed_all(seg: UtteranceSegmenter, audio: np.ndarray, chunk: int = FRAME_SAMPLES) -> list[np.ndarray]:
    out: list[np.ndarray] = []
    for i in range(0, len(audio), chunk):
        out.extend(seg.feed(audio[i : i + chunk]))
    return out


class TestSegmenter:
    def test_one_sentence_cut_after_pause(self):
        seg = UtteranceSegmenter()
        out = feed_all(seg, np.concatenate([silence(0.5), speech(1.2), silence(1.0)]))
        assert len(out) == 1
        assert 1.2 <= len(out[0]) / SAMPLE_RATE <= 2.4  # có pre-roll + đuôi lặng

    def test_two_sentences(self):
        seg = UtteranceSegmenter()
        audio = np.concatenate([silence(0.5), speech(1.0), silence(1.0), speech(0.8), silence(1.0)])
        assert len(feed_all(seg, audio)) == 2

    def test_pure_silence_or_low_noise_yields_nothing(self):
        seg = UtteranceSegmenter()
        assert feed_all(seg, silence(3.0)) == []
        assert feed_all(seg, speech(2.0, amp=0.003)) == []

    def test_chunk_size_independent(self):
        audio = np.concatenate([silence(0.5), speech(1.0), silence(1.0)])
        a = feed_all(UtteranceSegmenter(), audio, chunk=FRAME_SAMPLES)
        b = feed_all(UtteranceSegmenter(), audio, chunk=700)   # gói lẻ, không chia hết 100 ms
        assert len(a) == len(b) == 1

    def test_long_speech_split_without_overlap(self):
        seg = UtteranceSegmenter(max_utterance_s=3.0)
        audio = np.concatenate([silence(0.3), speech(8.0), silence(1.0)])
        out = feed_all(seg, audio)
        assert len(out) >= 2
        total = sum(len(u) for u in out)
        # không gối: tổng mẫu ra không vượt quá mẫu vào (nếu gối thì sẽ dư)
        assert total <= len(audio)

    def test_flush_returns_unfinished_sentence(self):
        seg = UtteranceSegmenter()
        feed_all(seg, np.concatenate([silence(0.3), speech(1.0)]))
        tail = seg.flush()
        assert tail is not None and len(tail) >= SAMPLE_RATE * 0.9
        assert seg.flush() is None


class TestLatencyKnobs:
    """Độ trễ phụ đề: nói liền không ngắt hơi vẫn thấy chữ trong ~3.7 s
    (giới hạn câu 3.2 s theo tài liệu C1SE.38, Bảng 107 trang 126 và bảng biến môi trường trang 199)."""

    def test_default_max_utterance_is_short(self, monkeypatch):
        monkeypatch.delenv("STT_MAX_UTTERANCE_S", raising=False)
        assert UtteranceSegmenter().max_utterance_s == 3.2

    def test_continuous_speech_emits_within_default_limit(self, monkeypatch):
        monkeypatch.delenv("STT_MAX_UTTERANCE_S", raising=False)
        seg = UtteranceSegmenter()
        emitted_at = None
        chunk = FRAME_SAMPLES
        audio = np.concatenate([silence(0.3), speech(10.0)])
        for i in range(0, len(audio), chunk):
            if seg.feed(audio[i : i + chunk]):
                emitted_at = (i + chunk) / SAMPLE_RATE
                break
        assert emitted_at is not None and emitted_at <= 3.7, emitted_at

    def test_env_overrides_and_is_clamped(self, monkeypatch):
        monkeypatch.setenv("STT_MAX_UTTERANCE_S", "2.5")
        monkeypatch.setenv("STT_SILENCE_MS", "700")
        seg = UtteranceSegmenter()
        assert seg.max_utterance_s == 2.5 and seg.silence_frames == 7
        monkeypatch.setenv("STT_MAX_UTTERANCE_S", "999")
        monkeypatch.setenv("STT_SILENCE_MS", "abc")
        seg = UtteranceSegmenter()
        assert seg.max_utterance_s == 15.0 and seg.silence_frames == 4

    def test_longer_silence_setting_keeps_slow_speech_in_one_sentence(self, monkeypatch):
        monkeypatch.setenv("STT_SILENCE_MS", "800")
        # Chỉ kiểm khoảng lặng: cố định giới hạn câu 8 s (mặc định 3.2 s sẽ cắt cưỡng bức câu 3.3 s này).
        audio = np.concatenate([silence(0.3), speech(1.0), silence(0.5), speech(1.0), silence(1.2)])
        assert len(feed_all(UtteranceSegmenter(max_utterance_s=8.0), audio)) == 1
        monkeypatch.setenv("STT_SILENCE_MS", "400")
        assert len(feed_all(UtteranceSegmenter(max_utterance_s=8.0), audio)) == 2

    def test_explicit_silence_keeps_short_pause_inside_technical_phrase(self, monkeypatch):
        monkeypatch.setenv("STT_SILENCE_MS", "400")
        audio = np.concatenate([silence(0.3), speech(1.6), silence(0.15), speech(0.8), silence(0.7)])
        out = feed_all(UtteranceSegmenter(max_utterance_s=8.0), audio)
        assert len(out) == 1
        assert len(out[0]) / SAMPLE_RATE >= 3.0

    def test_default_and_explicit_silence_modes_have_documented_boundaries(self, monkeypatch):
        monkeypatch.delenv("STT_SILENCE_MS", raising=False)
        audio = np.concatenate([silence(0.3), speech(1.0), silence(0.3), speech(0.6), silence(0.8)])
        default = feed_all(UtteranceSegmenter(max_utterance_s=8.0), audio)
        monkeypatch.setenv("STT_SILENCE_MS", "400")
        configured = feed_all(UtteranceSegmenter(max_utterance_s=8.0), audio)
        assert len(default) == 2
        assert len(configured) == 1


def test_recording_iterator_keeps_last_unfinished_sentence():
    audio = np.concatenate([silence(0.3), speech(1.0), silence(0.8), speech(0.8)])
    utterances = list(iter_utterances(audio))
    assert len(utterances) == 2
    assert len(utterances[-1]) >= SAMPLE_RATE * 0.8


def test_recording_iterator_handles_empty_and_unsegmented_input():
    assert list(iter_utterances(np.empty(0, dtype=np.float32))) == []
    audio = silence(1.0)
    utterances = list(iter_utterances(audio))
    # Giữ nguyên fallback của CLI/mic sinh viên để engine tự hậu kiểm.
    assert len(utterances) == 1 and utterances[0] is audio


class TestHighNoiseResilience:
    """Chống kẹt khi ồn nền cao (RMS 0.02..0.08) nhưng vẫn bắt trọn lời nói thật."""

    def test_high_steady_ambient_noise_does_not_spam_utterances(self):
        rng = np.random.default_rng(7)
        for bg_rms in (0.020, 0.040, 0.070):
            seg = UtteranceSegmenter()
            noise = (rng.normal(size=SAMPLE_RATE * 10) * bg_rms).astype(np.float32)
            out = feed_all(seg, noise)
            tail = seg.flush()
            if tail is not None:
                out.append(tail)
            # Nền ồn đều tự thích nghi, không xả 100% thời lượng thành các câu giả
            total_s = sum(len(u) for u in out) / SAMPLE_RATE
            assert total_s < 2.0, f"bg_rms={bg_rms} leaked {total_s:.2f}s"
            assert seg._noise_floor >= bg_rms * 0.65

    def test_speech_over_high_background_noise_still_segments(self):
        rng = np.random.default_rng(11)
        bg = (rng.normal(size=SAMPLE_RATE * 5) * 0.025).astype(np.float32)
        audio = bg.copy()
        # Nói ở giây 1.5..2.7 với biên độ 0.14 trên nền ồn 0.025
        audio[int(SAMPLE_RATE * 1.5) : int(SAMPLE_RATE * 2.7)] += (
            rng.normal(size=int(SAMPLE_RATE * 1.2)) * 0.14
        ).astype(np.float32)
        seg = UtteranceSegmenter()
        out = feed_all(seg, audio)
        assert len(out) == 1
        assert 1.0 <= len(out[0]) / SAMPLE_RATE <= 2.4


def syllables(seconds: float, rng: np.random.Generator, gap_s: float = 0.0) -> np.ndarray:
    """Lời nói liền mạch giả lập: âm tiết 180 ms to, xen khe 50 ms nhỏ dần (không có khoảng lặng thật trừ gap_s)."""
    out: list[np.ndarray] = []
    n = int(seconds / 0.23)
    for i in range(n):
        out.append((rng.normal(size=int(SAMPLE_RATE * 0.18)) * 0.18).astype(np.float32))
        out.append((rng.normal(size=int(SAMPLE_RATE * 0.05)) * 0.04).astype(np.float32))
    return np.concatenate(out)


class TestNoWordLoss:
    """Nối câu không mất từ: vị trí cắt, mồi pre-roll, nền ồn không bị lời nói đẩy lên."""

    def test_last_span_matches_emitted_audio(self):
        rng = np.random.default_rng(3)
        audio = np.concatenate([silence(0.4), syllables(2.0, rng), silence(0.4), syllables(6.0, rng), silence(0.8)])
        seg = UtteranceSegmenter()
        n = 0
        for i in range(0, len(audio), 1_600):
            for u in seg.feed(audio[i : i + 1_600]):
                s, e = seg.last_span
                assert np.array_equal(audio[s:e], u)
                n += 1
        assert n >= 2

    def test_next_sentence_keeps_soft_onset_right_after_cut(self):
        """Câu sau bắt đầu ngay khi câu trước vừa đủ lặng để cắt: phần âm đầu nhẹ nằm trong khoảng lặng đó
        phải có mặt trong câu sau."""
        quiet_onset = (RNG.normal(size=int(SAMPLE_RATE * 0.15)) * 0.004).astype(np.float32)
        first = np.concatenate([silence(0.3), speech(1.2)])
        audio = np.concatenate([first, silence(0.1), quiet_onset, speech(1.0), silence(1.0)])
        onset_at = len(first) + int(SAMPLE_RATE * 0.1)
        seg = UtteranceSegmenter()
        spans = []
        for i in range(0, len(audio), FRAME_SAMPLES):
            if seg.feed(audio[i : i + FRAME_SAMPLES]):
                spans.append(seg.last_span)
        assert len(spans) == 2
        assert spans[1][0] <= onset_at, (spans, onset_at)

    def test_continuous_speech_is_never_dropped_and_rarely_cut_mid_syllable(self):
        rng = np.random.default_rng(5)
        # 12 s nói liền, chỉ có 2 nhịp nghỉ ngắn 120 ms (giữa cụm từ)
        parts = [silence(0.3), syllables(3.6, rng), silence(0.12), syllables(3.6, rng), silence(0.12),
                 syllables(4.0, rng), silence(1.0)]
        audio = np.concatenate(parts)
        seg = UtteranceSegmenter()
        covered = np.zeros(len(audio), dtype=bool)
        for i in range(0, len(audio), 1_600):
            for _ in seg.feed(audio[i : i + 1_600]):
                s, e = seg.last_span
                covered[s:e] = True
        loud = np.abs(audio) > 0.25  # mẫu chắc chắn là lời nói
        assert covered[loud].mean() == 1.0  # không mất mẫu lời nói nào
        assert seg._noise_floor < 0.03     # nói liền không đẩy nền ồn lên ngang lời nói

    def test_near_limit_cut_lands_in_short_pause(self):
        rng = np.random.default_rng(9)
        head = np.concatenate([silence(0.3), syllables(3.8, rng)])
        audio = np.concatenate([head, silence(0.12), syllables(3.0, rng), silence(1.0)])
        seg = UtteranceSegmenter(max_utterance_s=4.5)  # nhịp nghỉ ở ~4.1 s nằm trong 1.8 s cuối trước giới hạn
        first = None
        for i in range(0, len(audio), 1_600):
            if seg.feed(audio[i : i + 1_600]) and first is None:
                first = seg.last_span
        assert first is not None
        pause = (len(head), len(head) + int(SAMPLE_RATE * 0.12))
        assert pause[0] - FRAME_SAMPLES <= first[1] <= pause[1] + 2 * FRAME_SAMPLES, (first, pause)

    def test_noisy_room_starting_with_speech_still_cuts_fast(self):
        """Phòng ồn đều (RMS 0.02) mà buổi học bắt đầu NGAY bằng lời nói: nền ồn vẫn học được từ các khoảng nghỉ,
        câu sau khoảng nghỉ 0.4 s được cắt nhanh chứ không đợi tới giới hạn độ dài câu."""
        rng = np.random.default_rng(21)
        body = np.concatenate([syllables(1.6, rng), silence(0.4), syllables(1.6, rng), silence(0.4),
                               syllables(1.6, rng), silence(0.4), syllables(1.4, rng), silence(0.6)])
        audio = body + (rng.normal(size=body.size) * 0.02).astype(np.float32)
        seg = UtteranceSegmenter()
        cuts = []
        for i in range(0, len(audio), FRAME_SAMPLES):
            if seg.feed(audio[i : i + FRAME_SAMPLES]):
                cuts.append(seg.last_span)
        assert len(cuts) >= 3, cuts
        assert all((e - s) / SAMPLE_RATE < 3.0 for s, e in cuts), cuts

    def test_quiet_voice_in_loud_room_is_not_learned_as_noise(self):
        """Giọng nhỏ (gấp ~3 lần tiếng ồn) nói liền trong phòng ồn: không được coi lời nói là nền ồn rồi bỏ cả câu."""
        rng = np.random.default_rng(23)
        voice = np.concatenate([syllables(4.0, rng) * (0.10 / 0.18), silence(1.0)])
        audio = voice + (rng.normal(size=voice.size) * 0.03).astype(np.float32)
        seg = UtteranceSegmenter()
        got = sum(len(u) for i in range(0, len(audio), 1_600) for u in seg.feed(audio[i : i + 1_600]))
        tail = seg.flush()
        got += len(tail) if tail is not None else 0
        assert got / SAMPLE_RATE >= 3.5, got / SAMPLE_RATE


def test_flush_mid_stream_keeps_spans_contiguous():
    """Đổi ngôn ngữ giữa buổi -> router gọi flush() khi còn mẩu lẻ (< 50 ms) không phải lời nói.
    Câu tiếp theo vẫn phải khớp đúng vị trí trong luồng (không ghép thiếu mẩu bị bỏ)."""
    rng = np.random.default_rng(31)
    audio = np.concatenate([silence(0.6), syllables(1.5, rng), silence(0.8)])
    audio += (rng.normal(size=audio.size) * 0.001).astype(np.float32)  # ồn nền nhẹ: các mẩu lặng khác nhau
    seg = UtteranceSegmenter()
    pos = 0
    first = audio[:5_150]  # dừng lẻ giữa khung, phần lẻ đang nằm trong carry, trước khi có lời
    seg.feed(first)
    pos += len(first)
    assert seg.flush() is None
    for i in range(pos, len(audio), 1_600):
        for u, (s, e) in zip(seg.feed(audio[i : i + 1_600]), seg.last_spans):
            assert np.array_equal(audio[s:e], u)
    assert seg.last_span is not None


def test_forced_cut_flags_follow_last_spans():
    """Nói liền 10 s: các câu cắt vì chạm giới hạn mang cờ True; câu kết thúc bằng khoảng lặng mang cờ False."""
    seg = UtteranceSegmenter(max_utterance_s=3.2)
    audio = np.concatenate([silence(0.3), speech(10.0), silence(1.0)])
    flags: list[bool] = []
    for i in range(0, len(audio), 1_600):
        out = seg.feed(audio[i : i + 1_600])
        assert len(out) == len(seg.last_forced_flags) == len(seg.last_spans)
        flags += seg.last_forced_flags
    assert flags and all(flags[:-1]) and flags[-1] is False
