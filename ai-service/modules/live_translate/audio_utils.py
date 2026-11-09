import io

import numpy as np
import static_ffmpeg

static_ffmpeg.add_paths()

from pydub import AudioSegment
from pydub.exceptions import CouldntDecodeError


# Browser chunks are short WebM/Opus recordings. Bound input before ffmpeg
# expands it into PCM so a malformed upload cannot exhaust process memory.
MAX_AUDIO_BYTES = 8 * 1024 * 1024
MAX_DURATION_SECONDS = 15.0
TARGET_SAMPLE_RATE = 16_000

def xuly_am_thanh(file_bytes: bytes) -> np.ndarray:
    """Decode a browser WebM chunk into contiguous 16 kHz mono float32 PCM."""
    if not file_bytes:
        return np.empty(0, dtype=np.float32)
    if len(file_bytes) > MAX_AUDIO_BYTES:
        raise ValueError(f"Audio chunk exceeds {MAX_AUDIO_BYTES} bytes")

    source = io.BytesIO(file_bytes)
    try:
        audio = AudioSegment.from_file(source, format="webm")
    except CouldntDecodeError:
        source.seek(0)
        try:
            audio = AudioSegment.from_file(source)
        except CouldntDecodeError as exc:
            raise ValueError("Unable to decode audio chunk") from exc

    if audio.duration_seconds > MAX_DURATION_SECONDS:
        raise ValueError(f"Audio chunk exceeds {MAX_DURATION_SECONDS} seconds")

    audio = audio.set_frame_rate(TARGET_SAMPLE_RATE).set_channels(1)
    if audio.sample_width <= 0:
        return np.empty(0, dtype=np.float32)

    samples = np.asarray(audio.get_array_of_samples(), dtype=np.float32)
    scale = float(1 << (8 * audio.sample_width - 1))
    samples = np.clip(samples / scale, -1.0, 1.0)
    samples = np.nan_to_num(samples, nan=0.0, posinf=0.0, neginf=0.0)
    return np.ascontiguousarray(samples, dtype=np.float32)
