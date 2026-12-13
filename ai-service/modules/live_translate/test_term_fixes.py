"""Tests cho bảng sửa thuật ngữ IT sau STT (term_fixes)."""

from __future__ import annotations

import json

import pytest

from modules.live_translate import term_fixes
from modules.live_translate.term_fixes import fix_terms


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("STT_TERM_FIXES", raising=False)
    monkeypatch.delenv("STT_TERM_FIXES_FILE", raising=False)
    term_fixes._compiled.cache_clear()


@pytest.mark.parametrize("raw,expected", [
    ("Theo cái follow của bạn là người bạn gửi yêu cầu lên backhand",
     "Theo cái follow của bạn là người bạn gửi yêu cầu lên backend"),
    ("Nó có ri đít đó bởi không biết đọc gì vào trong ri đích nha",
     "Nó có Redis đó bởi không biết đọc gì vào trong Redis nha"),
    ("Frontend gửi ri quét lên Back-End", "Frontend gửi request lên Backend"),  # giữ chữ hoa của người nói
    ("Gọi ÂY PI AI rồi nhận giây sơn", "Gọi API rồi nhận JSON"),
])
def test_fixes_common_mishearings(raw, expected):
    assert fix_terms(raw) == expected


@pytest.mark.parametrize("text", [
    "Giám đốc cơ sở hai sẽ phát biểu",       # không được thành "Docker"
    "Hôm nay trời đẹp, các bạn ngồi xuống",
    "Students compare distributed systems with local database transactions.",
    "ri đítx không phải từ trong bảng",       # không khớp nửa từ
])
def test_leaves_normal_text_untouched(text):
    assert fix_terms(text) == text


@pytest.mark.parametrize("raw,expected", [
    ("Cờ lách", "Class"),                    # thử trực tiếp 13/12/2026: nói "class" ở chế độ EN
    ("Cờ lát bình", "ClassBridge"),          # nói "ClassBridge"
    ("Welcome to class bridge", "Welcome to ClassBridge"),
    ("hôm nay cờ lách mình có sờ tiu đần mới", "hôm nay class mình có student mới"),
    ("nộp bài trước đét lai nha", "nộp bài trước deadline nha"),
    ("sờ cun của mình gọi ê bi ai lên xơ vơ", "school của mình gọi API lên server"),
    ("Tick choo.", "Teacher."),              # thử trực tiếp lần 2: nói "teacher" ở chế độ EN
    ("Ticture", "Teacher"),
    ("Scool", "School"),
    ("Tick yo.", "Teacher."),               # thử trực tiếp lần 3
    ("Ticto", "Teacher"),
    ("So cool.", "School."),                # đứng riêng cả câu: nói "school"
    ("so cool", "school"),
    ("Good luck.", "Class."),               # đứng riêng cả câu: nói "class"
])
def test_demo_words(raw, expected):
    assert fix_terms(raw) == expected


@pytest.mark.parametrize("text", [
    "Lá cờ lát nữa sẽ được kéo lên",  # "cờ lát" thật: KHÔNG được thành "class"
    "That demo was so cool",          # cụm tiếng Anh thật: không đổi thành "school"
    "So cool, right?",                # không đứng riêng cả câu
    "Open the notebook in Google Colab and good luck",
    "Cột cờ lắp đặt năm ngoái",
    "Bạn sơ cứu cho người bị thương",
    "Cái bình này của lớp",
])
def test_demo_words_leave_real_vietnamese(text):
    assert fix_terms(text) == text


def test_switch_off(monkeypatch):
    monkeypatch.setenv("STT_TERM_FIXES", "0")
    assert fix_terms("lên backhand") == "lên backhand"


def test_extra_file(monkeypatch, tmp_path):
    path = tmp_path / "fixes.json"
    path.write_text(json.dumps({"cu bơ nét": "Kubernetes"}, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setenv("STT_TERM_FIXES_FILE", str(path))
    assert fix_terms("triển khai lên cu bơ nét") == "triển khai lên Kubernetes"
    assert fix_terms("lên backhand") == "lên backend"  # bảng mặc định vẫn còn


def test_bad_extra_file_falls_back(monkeypatch, tmp_path):
    monkeypatch.setenv("STT_TERM_FIXES_FILE", str(tmp_path / "missing.json"))
    assert fix_terms("lên backhand") == "lên backend"


def test_slide_presentation_mishearings():
    """Ghi âm thật: "trình chiếu slide" bị nghe thành "Tinh chiều cho ai" -> dịch ra "Who is it to?"."""
    assert fix_terms("Tinh chiều cho ai") == "Trình chiếu cho ai"
    assert fix_terms("Bây giờ mình trình chiều xờ lai nhé") == "Bây giờ mình trình chiếu slide nhé"
    assert fix_terms("Buổi chiều nay tình cảm") == "Buổi chiều nay tình cảm"  # "chiều", "tình" đứng riêng: giữ
    assert fix_terms("Các em nhìn lên sở lại số ba.") == "Các em nhìn lên slide số ba."
    assert fix_terms("Xây cơ sở lại từ đầu") == "Xây cơ sở lại từ đầu"  # "cơ sở" là từ phổ thông
    assert fix_terms("Về trụ sở lại họp") == "Về trụ sở lại họp"
    assert fix_terms("Sờ lại vết thương") == "Sờ lại vết thương"


def test_domain_prompt_switch(monkeypatch):
    from modules.live_translate import speech_engine as se
    monkeypatch.delenv("STT_DOMAIN_PROMPT", raising=False)
    monkeypatch.delenv("STT_DOMAIN_PROMPT_VI", raising=False)
    assert se._domain_prompt("vi") is None  # mặc định TẮT: prompt chèn từ khoá vào câu thật (đo 09/12/2026)
    monkeypatch.setenv("STT_DOMAIN_PROMPT", "1")
    assert "trình chiếu slide" in se._domain_prompt("vi")
    monkeypatch.setenv("STT_DOMAIN_PROMPT_VI", "router, switch")
    assert se._domain_prompt("vi") == "router, switch"
    monkeypatch.setenv("STT_DOMAIN_PROMPT", "0")
    assert se._domain_prompt("vi") is None


def test_prompt_echo_is_stripped():
    """Đo trên ghi âm thật: Whisper chép nguyên đoạn prompt vào cuối phụ đề khi câu kết thúc bằng khoảng lặng."""
    from modules.live_translate.speech_engine import _strip_prompt_echo
    prompt = "backend, frontend, API, request, response, server, client, database, Redis."
    assert _strip_prompt_echo("Nó phù hợp. Request, response, server.", prompt) == "Nó phù hợp."
    assert _strip_prompt_echo("Backend, frontend, API, request.", prompt) == ""
    # vế ngắn (< 3 từ) là lời nói thật, và câu có từ trong prompt nhưng không chép nguyên văn: giữ
    assert _strip_prompt_echo("Đọc dữ liệu từ Redis.", prompt) == "Đọc dữ liệu từ Redis."
    assert _strip_prompt_echo("Gửi request lên backend. Redis.", prompt) == "Gửi request lên backend. Redis."
    assert _strip_prompt_echo("giữ nguyên", None) == "giữ nguyên"


def test_fast_decoder_handles_empty_generation(monkeypatch):
    """CT2 có thể không sinh token nào (vd. max_length chạm độ dài prompt): không được IndexError."""
    from types import SimpleNamespace
    import numpy as np
    from modules.live_translate.speech_engine import WhisperEngine
    engine = WhisperEngine(device="cpu")
    generated = SimpleNamespace(sequences_ids=[[]], scores=[], no_speech_prob=0.0)
    seen = {}

    def generate(*args, **kwargs):
        seen["max_length"] = kwargs["max_length"]
        return [generated]

    active_model = SimpleNamespace(
        feature_extractor=lambda audio: np.zeros((80, 12), dtype=np.float32),
        encode=lambda features: object(), hf_tokenizer=object(),
        model=SimpleNamespace(generate=generate),
    )
    tokenizer = SimpleNamespace(eot=50_257, decode=lambda tokens: "")
    prompt = list(range(120))  # prompt dài như khi có gợi ý từ vựng
    monkeypatch.setattr(engine, "_get_cached_decoder_setup", lambda *args: (tokenizer, prompt, []))
    monkeypatch.setattr(engine, "_pre_vad_enabled", lambda: False)
    engine.model = active_model
    audio = (0.1 * np.sin(np.arange(16_000) * 2 * np.pi * 220 / 16_000)).astype(np.float32)
    assert engine.transcribe(audio, language="en") is None
    assert seen["max_length"] > len(prompt)  # chỗ cho lời nói = độ dài prompt + phần câu, không bị prompt ăn mất
