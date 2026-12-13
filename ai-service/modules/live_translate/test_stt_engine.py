"""Tests cho phần STT sau khi gộp từ bản tanDepZai: ngưỡng giữ đoạn, giải mã PCM, ghi âm không ghi đè."""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest

from modules.live_translate import router as lt_router
from modules.live_translate.audio_utils import decode_pcm16, decode_pcm32, preprocess_audio_for_stt
from modules.live_translate.speech_engine import WhisperEngine, _keep_segment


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


def test_pcm16_stream_segments_like_pcm32():
    """Frontend đổi mic giảng viên từ pcm32 sang pcm16 (giống phép đổi toPcm16 trong room/page.tsx):
    sai số lượng tử 1/32768 nhỏ hơn nhiều ngưỡng nền ồn, nên segmenter phải cắt câu y như cũ, kể cả giọng nhỏ."""
    from modules.live_translate.segmenter import UtteranceSegmenter

    rng = np.random.default_rng(3)
    sr = 16_000
    t = np.arange(sr) / sr
    parts = []
    for amp in (0.2, 0.01, 0.05):  # giọng to, giọng rất nhỏ, giọng vừa; xen khoảng lặng có ồn nền nhẹ
        parts += [0.002 * rng.normal(size=sr), amp * np.sin(2 * np.pi * 180 * t) * (1 + 0.3 * np.sin(2 * np.pi * 3 * t))]
    parts.append(0.002 * rng.normal(size=sr))
    f32 = np.clip(np.concatenate(parts), -1, 1).astype(np.float32)
    i16 = np.where(f32 < 0, np.round(f32 * 32768), np.round(f32 * 32767)).astype(np.int16)

    def spans(pcm):
        seg, out = UtteranceSegmenter(), []
        for i in range(0, pcm.size, 800):  # khung 50 ms như worklet gửi
            seg.feed(pcm[i : i + 800])
            out += seg.last_spans
        return out

    a = spans(decode_pcm32(f32.tobytes()))
    b = spans(decode_pcm16(i16.tobytes()))
    assert len(a) == 3 and a == b


def test_preprocess_silence_and_int16():
    assert preprocess_audio_for_stt(np.empty(0)).size == 0
    out = preprocess_audio_for_stt((np.ones(16000) * 1000).astype(np.int16))
    assert out.dtype == np.float32 and np.abs(out).max() <= 1.0


def test_preprocess_noise_flag_matches_recomputing_on_processed_audio():
    """speech_engine dùng lại cờ nhiễu của bước tiền xử lý thay vì FFT lần hai: hai cách phải cho cùng kết quả."""
    from modules.live_translate.audio_utils import is_high_freq_noise, preprocess_audio_with_noise_flag

    rng = np.random.default_rng(7)
    t = np.arange(16_000 * 2) / 16_000
    signals = [
        0.02 * np.sin(2 * np.pi * 220 * t),                                # giọng nhỏ -> được khuếch đại
        0.3 * np.sin(2 * np.pi * 300 * t),                                 # giọng to -> không khuếch đại
        0.01 * rng.normal(size=t.size),                                    # ồn trắng nhỏ
        0.02 * np.sin(2 * np.pi * 6_000 * t),                              # tiếng rít cao tần
        0.02 * np.sin(2 * np.pi * 6_000 * t) + 0.004 * np.sin(2 * np.pi * 200 * t),
        np.zeros(t.size),
        0.001 * rng.normal(size=t.size),
    ]
    for sig in signals:
        processed, flag = preprocess_audio_with_noise_flag(sig.astype(np.float32))
        np.testing.assert_array_equal(processed, preprocess_audio_for_stt(sig.astype(np.float32)))
        if flag is not None:
            assert flag == is_high_freq_noise(processed)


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


def test_student_mic_transcribe_blocks_youtube_and_noise_greetings():
    """Mic sinh viên (/api/v1/transcribe) phải chặn 'Hãy subscribe cho kênh La La School...' và câu chào ảo giác khi ồn."""
    class DummyEngine:
        name = "dummy"

        def __init__(self, reply_text: str, nsp: float = 0.0, lp: float = -0.2):
            self.reply = SimpleNamespace(
                text=reply_text, language="vi", language_prob=0.95,
                no_speech_prob=nsp, avg_logprob=lp, duration=2.0,
            )

        def load(self) -> None:
            pass

        def transcribe(self, audio: np.ndarray, language: str | None = None):
            return self.reply

    loud_audio = np.ones(16_000 * 2, dtype=np.float32) * 0.1
    quiet_audio = np.ones(16_000 * 2, dtype=np.float32) * 0.005

    # 1) Ảo giác YouTube cổ điển trên mic sinh viên -> rỗng tuyệt đối
    yt_eng = DummyEngine("Hãy subscribe cho kênh La La School Để không bỏ lỡ những video hấp dẫn")
    assert lt_router._transcribe_student_recording_sync(yt_eng, loud_audio) == ""

    # 2) Câu chào mẫu do nhiễu ('Chào giáo viên!', 'Hello các em!') khi âm nhỏ hoặc logprob thấp -> rỗng
    greet_low_lp = DummyEngine("Chào giáo viên!", nsp=0.0, lp=-0.95)
    assert lt_router._transcribe_student_recording_sync(greet_low_lp, loud_audio) == ""
    greet_quiet = DummyEngine("Chào giáo viên!", nsp=0.05, lp=-0.25)
    assert lt_router._transcribe_student_recording_sync(greet_quiet, quiet_audio) == ""

    # 3) Câu hỏi thật của sinh viên -> giữ nguyên đầy đủ
    real_q = DummyEngine("Thưa thầy em muốn hỏi sự khác nhau giữa mutex và semaphore ạ", nsp=0.02, lp=-0.22)
    out = lt_router._transcribe_student_recording_sync(real_q, loud_audio)
    assert "mutex" in out.lower() and "semaphore" in out.lower()


def test_lecturer_verified_text_blocks_consecutive_duplicate_on_noise():
    audio = np.ones(16_000 * 2, dtype=np.float32) * 0.12
    res = SimpleNamespace(
        text="Chào giáo viên!", language="vi", language_prob=0.9, no_speech_prob=0.05, avg_logprob=-0.25
    )
    # Lần 1 nói rõ ràng -> cho qua; lần 2 lặp lại ngay sau đó trên nền ồn -> chặn
    first = lt_router._clean_verified_stt_text(res, audio, recent_texts=[])
    assert first == "Chào giáo viên!"
    second = lt_router._clean_verified_stt_text(res, audio, recent_texts=[first])
    assert second == ""


@pytest.mark.parametrize("score", [-6.0, -0.4, None])
def test_fast_decoder_preserves_confidence_and_rejects_uncertain_output(monkeypatch, score):
    """CT2 scores are length-normalized; long weak output must never become confident."""
    monkeypatch.delenv("STT_MIN_LOGPROB", raising=False)
    engine = WhisperEngine(device="cpu")
    token_ids = list(range(100))
    generated = SimpleNamespace(
        sequences_ids=[token_ids], scores=[] if score is None else [score], no_speech_prob=0.01,
    )
    text = "Students compare distributed systems with local database transactions."
    active_model = SimpleNamespace(
        feature_extractor=lambda audio: np.zeros((80, 12), dtype=np.float32),
        encode=lambda features: object(),
        hf_tokenizer=object(),
        model=SimpleNamespace(generate=lambda *args, **kwargs: [generated]),
    )
    tokenizer = SimpleNamespace(eot=50_257, decode=lambda tokens: text)
    monkeypatch.setattr(engine, "_get_cached_decoder_setup", lambda *args: (tokenizer, [50_258], []))
    monkeypatch.setattr(engine, "_pre_vad_enabled", lambda: False)
    engine.model = active_model
    audio = (0.1 * np.sin(np.arange(16_000) * 2 * np.pi * 220 / 16_000)).astype(np.float32)

    result = engine.transcribe(audio, language="en")

    if score == -0.4:
        assert result is not None and result.text == text
        assert result.avg_logprob == pytest.approx(score * len(token_ids) / (len(token_ids) + 1))
    else:
        assert result is None


def test_fast_decoder_does_not_repeat_identical_other_language_decode(monkeypatch):
    """Bước chống lật ngôn ngữ đã thử EN beam 4 và bị loại; bước 'thử ngôn ngữ còn lại' cần đúng EN beam 4
    -> dùng lại kết quả, không gọi decoder lần nữa (2 lượt thay vì 3), và kết quả cuối không đổi."""
    for name in ("STT_MIN_LOGPROB", "STT_ACCURACY_RESCUE", "STT_RETRY_OTHER_LANG"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("WHISPER_BEAM_SIZE", "4")  # mặc định là 1 (tài liệu); kịch bản trùng lặp cần beam 4
    engine = WhisperEngine(device="cpu")
    engine.device = "cuda"  # các bước cứu hộ chỉ chạy trên GPU
    n_tokens = 99  # avg_logprob = score * 99 / 100
    target_lp = {"vi": -0.93, "en": -0.90}  # VI rớt cổng chất lượng (< -0.92); EN qua cổng nhưng không hơn VI đủ 0.06
    texts = {"vi": "chữ vô nghĩa", "en": "Students compare distributed systems."}
    calls: list[tuple[str, int]] = []

    def generate(enc_out, prompts, *, beam_size, **kwargs):
        lang = "vi" if prompts[0] == [1] else "en"
        calls.append((lang, beam_size))
        return [SimpleNamespace(sequences_ids=[list(range(n_tokens))],
                                scores=[target_lp[lang] * (n_tokens + 1) / n_tokens], no_speech_prob=0.02)]

    tokenizers = {lang: SimpleNamespace(eot=50_257, decode=lambda tokens, t=texts[lang]: t) for lang in texts}
    monkeypatch.setattr(
        engine, "_get_cached_decoder_setup",
        lambda model, lang: (tokenizers[lang], [1] if lang == "vi" else [2], []),
    )
    monkeypatch.setattr(engine, "_pre_vad_enabled", lambda: False)
    engine.model = SimpleNamespace(
        feature_extractor=lambda audio: np.zeros((80, 12), dtype=np.float32),
        encode=lambda features: object(),
        hf_tokenizer=object(),
        model=SimpleNamespace(
            generate=generate,
            detect_language=lambda enc: [[("<|vi|>", 0.60), ("<|en|>", 0.35)]],
        ),
    )
    audio = (0.1 * np.sin(np.arange(16_000) * 2 * np.pi * 220 / 16_000)).astype(np.float32)

    result = engine.transcribe(audio)

    assert calls == [("vi", 4), ("en", 4)]
    assert result is not None and result.language == "en" and result.text == texts["en"]


# --- Chế độ EN không hiện chữ Việt (13/12/2026): "class" giọng Việt từng ra "Cờ lách" ở cột tiếng Anh --------------------

def _byte_level(raw: bytes) -> str:
    """Chuỗi byte -> dạng chữ trong từ điển BPE byte-level của Whisper."""
    from modules.live_translate.speech_engine import _gpt2_byte_decoder
    enc = {b: ch for ch, b in _gpt2_byte_decoder().items()}
    return "".join(enc[b] for b in raw)


def test_vi_letter_token_ids_cover_vietnamese_letters_only():
    from modules.live_translate.speech_engine import _vi_letter_token_ids
    vocab = {
        _byte_level(b" class"): 1, _byte_level("Cờ".encode()): 2, _byte_level("á".encode()): 3,
        _byte_level(" lách".encode()): 4, _byte_level("đ".encode()): 5, _byte_level(b" flag"): 6, "<|en|>": 7,
        _byte_level("ư".encode()): 8, _byte_level("“".encode()): 9, _byte_level(bytes([0xE1])): 10,
        _byte_level(bytes([0xBB, 0x9D])): 11,  # chỉ byte đuôi: không tự viết ra chữ nào khi thiếu byte đầu
        _byte_level("́".encode()): 12,     # dấu sắc rời (kết hợp): "a" + dấu cũng thành chữ có dấu
    }
    assert _vi_letter_token_ids(SimpleNamespace(get_vocab=lambda: vocab)) == [2, 3, 4, 5, 8, 10, 12]


def _english_mode_engine(monkeypatch, first: str, blocked: str):
    """Engine giả: lần giải mã thường ra `first`, lần cấm chữ có dấu (có mã 77 trong suppress_tokens) ra `blocked`."""
    for name in ("STT_MIN_LOGPROB", "STT_ACCURACY_RESCUE", "STT_RETRY_OTHER_LANG"):
        monkeypatch.delenv(name, raising=False)
    engine = WhisperEngine(device="cpu")
    calls: list[bool] = []
    state = {"text": ""}

    def generate(enc_out, prompts, *, suppress_tokens, **kwargs):
        calls.append(77 in suppress_tokens)
        state["text"] = blocked if calls[-1] else first
        return [SimpleNamespace(sequences_ids=[list(range(10))], scores=[-0.2], no_speech_prob=0.01)]

    tokenizer = SimpleNamespace(eot=50_257, decode=lambda tokens: state["text"])
    monkeypatch.setattr(engine, "_get_cached_decoder_setup", lambda *args: (tokenizer, [50_258], [5]))
    monkeypatch.setattr(engine, "_pre_vad_enabled", lambda: False)
    engine.model = SimpleNamespace(
        feature_extractor=lambda audio: np.zeros((80, 12), dtype=np.float32),
        encode=lambda features: object(),
        hf_tokenizer=SimpleNamespace(get_vocab=lambda: {_byte_level("ờ".encode()): 77, _byte_level(b"class"): 78}),
        model=SimpleNamespace(generate=generate, detect_language=lambda enc: [[("<|vi|>", 0.9), ("<|en|>", 0.1)]]),
    )
    return engine, calls


_TONE = (0.1 * np.sin(np.arange(16_000) * 2 * np.pi * 220 / 16_000)).astype(np.float32)


@pytest.mark.parametrize("first", ["Liện the sea.", "Chưa lies in.", "The flag cờ",
                                   "Cờ lắp"])  # thử trực tiếp: nói "class"; 2 chữ dấu riêng nhưng chỉ 2 từ -> vẫn giải lại
def test_english_mode_redecodes_short_vietnamese_looking_output(monkeypatch, first):
    engine, calls = _english_mode_engine(monkeypatch, first, "Lies in the sea.")
    result = engine.transcribe(_TONE, language="en")
    assert calls == [False, True]
    assert result is not None and result.text == "Lies in the sea." and result.language_mismatch is None


@pytest.mark.parametrize("first", ["Hôm nay chúng ta học bài mới", "Các em ngồi xuống"])
def test_english_mode_never_shows_clear_vietnamese_but_flags_it(monkeypatch, first):
    """Người dùng chốt 13/12/2026: cột tiếng Anh KHÔNG ra chữ Việt, kể cả khi giảng viên quên đổi nút.
    Câu rõ tiếng Việt (>= 4 từ) vẫn giải mã lại không dấu, kèm cờ "vi" để giao diện nhắc đổi nút."""
    engine, calls = _english_mode_engine(monkeypatch, first, "Home nay chung ta hoc bai moi")
    result = engine.transcribe(_TONE, language="en")
    assert calls == [False, True]
    assert result is not None and result.text == "Home nay chung ta hoc bai moi" and result.language_mismatch == "vi"


def test_english_mode_last_guard_strips_marks_if_redecode_still_has_them(monkeypatch):
    """Lớp chặn cuối: dù lượt cấm dấu vẫn trả chữ có dấu (không được xảy ra), cột tiếng Anh cũng chỉ nhận chữ không dấu."""
    engine, calls = _english_mode_engine(monkeypatch, "Cờ lắp", "Cờ lắp đặt")
    result = engine.transcribe(_TONE, language="en")
    assert calls == [False, True]
    assert result is not None and result.text == "Co lap dat"


def test_english_mode_detects_decomposed_marks(monkeypatch):
    """Chữ có dấu viết dạng rời (NFD: "o" + dấu) cũng phải bị nhận ra và giải mã lại."""
    import unicodedata
    engine, calls = _english_mode_engine(monkeypatch, unicodedata.normalize("NFD", "Liện"), "Lean.")
    result = engine.transcribe(_TONE, language="en")
    assert calls == [False, True]
    assert result is not None and result.text == "Lean."


@pytest.mark.parametrize("first,expected", [("Cờ lách", "Class"), ("Cờ lát bình", "ClassBridge")])
def test_english_mode_uses_term_table_before_redecode(monkeypatch, first, expected):
    """Bảng term_fixes sửa được thì dùng luôn (thử trực tiếp: nói "class" ra "Cờ lách"), không cần giải mã lại."""
    monkeypatch.delenv("STT_TERM_FIXES", raising=False)
    monkeypatch.delenv("STT_TERM_FIXES_FILE", raising=False)
    engine, calls = _english_mode_engine(monkeypatch, first, "SHOULD NOT APPEAR")
    result = engine.transcribe(_TONE, language="en")
    assert calls == [False]
    assert result is not None and result.text == expected


@pytest.mark.parametrize("language,text", [
    ("en", "Hold on a second."),
    ("vi", "Lá cờ bay"),                      # chế độ tiếng Việt không bị ảnh hưởng
    (None, "Hôm nay chúng ta học bài mới"),   # chế độ tự động (ALL) không bị ảnh hưởng
])
def test_no_redecode_for_english_text_or_other_modes(monkeypatch, language, text):
    engine, calls = _english_mode_engine(monkeypatch, text, "SHOULD NOT APPEAR")
    result = engine.transcribe(_TONE, language=language)
    assert calls == [False]
    assert result is not None and result.text == text and result.language_mismatch is None


# --- Cổng chất lượng và công tắc thử lại ngôn ngữ còn lại (PO duyệt 04/12/2026) ------------------------------------------

def test_quality_gate_matches_previous_behaviour(monkeypatch):
    from modules.live_translate.speech_engine import _quality_ok
    monkeypatch.delenv("STT_MIN_LOGPROB", raising=False)
    assert _quality_ok("hello there", -0.4, 0.1, 1.2)
    assert not _quality_ok("", -0.1, 0.0, 1.0)                 # rỗng
    assert not _quality_ok("x", -0.1, 0.9, 1.0)                # nsp cao
    assert not _quality_ok("x", -0.1, 0.1, 2.6)                # nén quá cao (lặp)
    assert not _quality_ok("đi chân ạ", -1.5, 0.0, 1.0)        # điểm tin cậy quá thấp: đúng ca nhận sai ngôn ngữ
    assert not _quality_ok("x", -0.7, 0.6, 1.0)                # nsp vừa + logprob thấp


@pytest.mark.parametrize("value,expected", [(None, True), ("1", True), ("0", False), ("false", False), ("no", False)])
def test_retry_other_language_switch(monkeypatch, value, expected):
    if value is None:
        monkeypatch.delenv("STT_RETRY_OTHER_LANG", raising=False)
    else:
        monkeypatch.setenv("STT_RETRY_OTHER_LANG", value)
    assert WhisperEngine._retry_other_lang_enabled() is expected


def test_fast_path_failure_warns_once_then_falls_back(caplog, monkeypatch):
    import logging
    import numpy as np
    from modules.live_translate import speech_engine as se

    class _Seg:
        text = "xin chào các bạn"
        no_speech_prob = 0.0
        avg_logprob = -0.1
        compression_ratio = 1.0

    class _Model:
        encode = feature_extractor = hf_tokenizer = object()

        def transcribe(self, *a, **k):
            return [_Seg()], type("I", (), {"language": "vi", "language_probability": 1.0, "duration": 1.0})()

    engine = se.WhisperEngine()
    engine.model = _Model()
    engine.device = "cpu"
    monkeypatch.setattr(se, "_fast_path_warned", False)
    monkeypatch.setattr(se.WhisperEngine, "_fast_single_pass_decode", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    monkeypatch.setattr(se.WhisperEngine, "_pre_vad_enabled", staticmethod(lambda: False))
    audio = (np.sin(np.linspace(0, 2000, 16_000)) * 0.2).astype("float32")
    with caplog.at_level(logging.DEBUG, logger="classbridge.speech_engine"):
        assert engine.transcribe(audio, "vi").text == "xin chào các bạn"
        assert engine.transcribe(audio, "vi").text == "xin chào các bạn"
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING and "giải mã nhanh" in r.getMessage()]
    assert len(warnings) == 1


# ---- Thứ tự chọn model theo tài liệu C1SE.38 (mục 10.7.1, Bảng 210) ----
def _fake_ct2(folder, size):
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / "model.bin", "wb") as fh:
        fh.truncate(size)
    return folder


def _engine_with_root(monkeypatch, tmp_path):
    import modules.live_translate.speech_engine as se

    for name in ("WHISPER_MODEL_PATH", "WHISPER_VI_MODEL_PATH", "WHISPER_HF_REPO", "WHISPER_FAST_MODEL",
                 "WHISPER_FALLBACK_MODEL_DIR", "WHISPER_FORCE_LEGACY_CT2"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(se, "_AI_SERVICE_ROOT", tmp_path)
    return se


def test_model_source_prefers_local_turbo_by_default(monkeypatch, tmp_path):
    se = _engine_with_root(monkeypatch, tmp_path)
    turbo = _fake_ct2(tmp_path / "trained_models" / "stt" / "whisper-large-v3-turbo-ct2", 2_000_000)
    assert se.WhisperEngine(device="cpu")._resolve_source() == str(turbo)


def test_model_source_skips_git_lfs_pointer(monkeypatch, tmp_path):
    se = _engine_with_root(monkeypatch, tmp_path)
    _fake_ct2(tmp_path / "trained_models" / "stt" / "whisper-large-v3-turbo-ct2", 134)  # con trỏ LFS
    _fake_ct2(tmp_path / "trained_models" / "stt" / "model_vi_ct2", 134)
    monkeypatch.setattr("huggingface_hub.snapshot_download", lambda *a, **k: (_ for _ in ()).throw(OSError("offline")))
    src = se.WhisperEngine(device="cpu")._resolve_source()
    assert "model_vi_ct2" not in src and "whisper-large-v3-turbo-ct2" in src  # repo HF mặc định, không phải thư mục rỗng


def test_explicit_model_path_comes_first(monkeypatch, tmp_path):
    se = _engine_with_root(monkeypatch, tmp_path)
    _fake_ct2(tmp_path / "trained_models" / "stt" / "whisper-large-v3-turbo-ct2", 2_000_000)
    mine = _fake_ct2(tmp_path / "my_ct2", 2_000_000)
    monkeypatch.setenv("WHISPER_MODEL_PATH", str(mine))
    assert se.WhisperEngine(device="cpu")._resolve_source() == str(mine)


def test_hf_repo_switch_overrides_local_turbo(monkeypatch, tmp_path):
    """Bảng 210: 'Use a lightweight STT model: WHISPER_HF_REPO=Systran/faster-whisper-small'."""
    se = _engine_with_root(monkeypatch, tmp_path)
    _fake_ct2(tmp_path / "trained_models" / "stt" / "whisper-large-v3-turbo-ct2", 2_000_000)
    monkeypatch.setenv("WHISPER_HF_REPO", "Systran/faster-whisper-small")
    monkeypatch.setattr("huggingface_hub.snapshot_download", lambda *a, **k: (_ for _ in ()).throw(OSError("not cached")))
    assert se.WhisperEngine(device="cpu")._resolve_source() == "Systran/faster-whisper-small"
