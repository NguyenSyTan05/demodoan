"""Giải mã WebM/Opus (đường mặc định fmt=webm của MediaRecorder) qua ffmpeg thật."""

from __future__ import annotations

import shutil
import subprocess

import numpy as np
import pytest

from modules.live_translate import audio_utils
from modules.live_translate.audio_utils import TARGET_SAMPLE_RATE, load_audio_file, xuly_am_thanh

pytestmark = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="cần ffmpeg (static-ffmpeg)")


def _encode(tmp_path, seconds: float, codec_args: list[str], ext: str, rate: int = 48_000) -> bytes:
    out = tmp_path / f"clip.{ext}"
    subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", f"sine=frequency=440:sample_rate={rate}:duration={seconds}",
         "-ac", "2", *codec_args, str(out)],
        check=True,
    )
    return out.read_bytes()


def test_webm_opus_chunk_decodes_to_16k_mono_float32(tmp_path):
    data = _encode(tmp_path, 1.0, ["-c:a", "libopus", "-b:a", "32k"], "webm")
    pcm = xuly_am_thanh(data)
    assert pcm.dtype == np.float32 and pcm.ndim == 1 and pcm.flags["C_CONTIGUOUS"]
    assert abs(pcm.size / TARGET_SAMPLE_RATE - 1.0) < 0.08  # Opus có độ trễ/đệm mã hoá vài chục ms
    assert 0.05 < float(np.abs(pcm).max()) <= 1.0  # sine của lavfi có biên độ mặc định 1/8
    # Đúng 440 Hz sau khi đổi tần số mẫu (không méo / sai tốc độ)
    spectrum = np.abs(np.fft.rfft(pcm[: TARGET_SAMPLE_RATE // 2]))
    peak_hz = np.argmax(spectrum) * TARGET_SAMPLE_RATE / (TARGET_SAMPLE_RATE // 2)
    assert abs(peak_hz - 440) < 10


def test_non_webm_container_falls_back_to_autodetect(tmp_path):
    data = _encode(tmp_path, 0.5, ["-c:a", "pcm_s16le"], "wav", rate=22_050)
    pcm = xuly_am_thanh(data)
    assert abs(pcm.size - TARGET_SAMPLE_RATE // 2) <= 160


def test_empty_garbage_oversized_and_too_long_inputs():
    assert xuly_am_thanh(b"").size == 0
    with pytest.raises(ValueError, match="decode"):
        xuly_am_thanh(b"this is not audio at all" * 50)
    with pytest.raises(ValueError, match="bytes"):
        xuly_am_thanh(b"\0" * (audio_utils.MAX_AUDIO_BYTES + 1))


def test_chunk_longer_than_limit_is_rejected(tmp_path):
    data = _encode(tmp_path, audio_utils.MAX_DURATION_SECONDS + 1, ["-c:a", "libopus", "-b:a", "16k"], "webm")
    with pytest.raises(ValueError, match="seconds"):
        xuly_am_thanh(data)


def test_load_audio_file_reads_compressed_file(tmp_path):
    _encode(tmp_path, 0.8, ["-c:a", "libopus", "-b:a", "32k"], "webm")
    pcm = load_audio_file(str(tmp_path / "clip.webm"))
    assert pcm.dtype == np.float32 and abs(pcm.size / TARGET_SAMPLE_RATE - 0.8) < 0.08
