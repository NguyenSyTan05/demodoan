"""Tests cho phần STT sau khi gộp từ bản tanDepZai: ngưỡng giữ đoạn, giải mã PCM, ghi âm không ghi đè."""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np

from modules.live_translate import router as lt_router
from modules.live_translate.audio_utils import decode_pcm16, decode_pcm32, preprocess_audio_for_stt
from modules.live_translate.speech_engine import _keep_segment


def seg(text="hello", nsp=0.1, lp=-0.4, cr=1.2):
    return SimpleNamespace(text=text, no_speech_prob=nsp, avg_logprob=lp, compression_ratio=cr)


def test_keep_segment_thresholds(monkeypatch):
    monkeypatch.delenv("STT_MIN_LOGPROB", raising=False)
    assert _keep_segment(seg())
    assert _keep_segment(seg(lp=-0.9))          # giọng accent: trước đây (-0.78) bị loại nhầm
    assert not _keep_segment(seg(lp=-1.3))
    assert not _keep_segment(seg(text="  "))
    assert not _keep_segment(seg(cr=3.0))
    assert not _keep_segment(seg(nsp=0.9))
    assert not _keep_segment(seg(nsp=0.65, lp=-0.6))


def test_min_logprob_env_override(monkeypatch):
    monkeypatch.setenv("STT_MIN_LOGPROB", "-0.5")
    assert not _keep_segment(seg(lp=-0.6))
    monkeypatch.setenv("STT_MIN_LOGPROB", "abc")  # sai định dạng -> mặc định -1.0
    assert _keep_segment(seg(lp=-0.9))


def test_decode_pcm_handles_odd_bytes_and_nan():
    assert decode_pcm16(b"").size == 0
    assert decode_pcm16(b"\x01").size == 0
    assert decode_pcm16(b"\x00\x40\x01").shape == (1,)  # byte lẻ bị bỏ
    bad = np.array([np.nan, np.inf, 0.5], dtype=np.float32).tobytes()
    out = decode_pcm32(bad)
    assert np.isfinite(out).all() and out[2] == np.float32(0.5)


def test_preprocess_silence_and_int16():
    assert preprocess_audio_for_stt(np.empty(0)).size == 0
    out = preprocess_audio_for_stt((np.ones(16000) * 1000).astype(np.int16))
    assert out.dtype == np.float32 and np.abs(out).max() <= 1.0


def test_recording_off_by_default_and_unique_names(monkeypatch, tmp_path):
    monkeypatch.delenv("STT_SAVE_AUDIO", raising=False)
    assert not lt_router._save_audio_enabled()
    monkeypatch.setenv("STT_SAVE_AUDIO", "1")
    assert lt_router._save_audio_enabled()
    monkeypatch.setattr(lt_router, "_RECORDINGS_DIR", tmp_path)
    audio = (np.random.default_rng(1).normal(size=8000) * 0.2).astype(np.float32)
    paths = {lt_router._save_utterance_wav("room/1", audio) for _ in range(5)}
    assert None not in paths and len(paths) == 5  # mỗi câu một file, không ghi đè
    full = tmp_path / "room_1_full_lecture.pcm16"
    assert full.stat().st_size == 5 * 8000 * 2  # nối đuôi, không ghi lại cả file
