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
    """Độ trễ phụ đề: nói liền hơi dài không còn phải đợi ~6 s mới thấy chữ."""

    def test_default_max_utterance_is_short(self):
        assert UtteranceSegmenter().max_utterance_s <= 4.5

    def test_continuous_speech_emits_within_default_limit(self):
        seg = UtteranceSegmenter()
        emitted_at = None
        chunk = FRAME_SAMPLES
        audio = np.concatenate([silence(0.3), speech(10.0)])
        for i in range(0, len(audio), chunk):
            if seg.feed(audio[i : i + chunk]):
                emitted_at = (i + chunk) / SAMPLE_RATE
                break
        assert emitted_at is not None and emitted_at <= 5.0, emitted_at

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
        audio = np.concatenate([silence(0.3), speech(1.0), silence(0.5), speech(1.0), silence(1.2)])
        assert len(feed_all(UtteranceSegmenter(), audio)) == 1
        monkeypatch.setenv("STT_SILENCE_MS", "400")
        assert len(feed_all(UtteranceSegmenter(), audio)) == 2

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
