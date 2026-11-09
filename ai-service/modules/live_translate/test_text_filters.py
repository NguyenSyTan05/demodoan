"""Tests cho text_filters.py — làm sạch văn bản và lọc ảo giác."""

from __future__ import annotations

from modules.live_translate.text_filters import (
    clean_transcript_text,
    decide_language,
    finalize_text,
    is_hallucination,
    remove_repeated_phrases,
)


class TestCleaning:
    def test_spacing_and_capitalisation(self):
        assert clean_transcript_text("xin chào , các bạn . hôm nay học bài") == "Xin chào, các bạn. Hôm nay học bài"

    def test_repeated_single_word_removed_only_from_three(self):
        assert remove_repeated_phrases("rất rất tốt") == "rất rất tốt"          # từ láy giữ nguyên
        assert remove_repeated_phrases("live live live stream") == "live stream"  # lặp >= 3 thì gộp

    def test_repeated_phrase_removed(self):
        assert remove_repeated_phrases("we test it we test it now") == "we test it now"

    def test_finalize_empty(self):
        assert finalize_text("   ") == ""


class TestHallucination:
    def test_empty_and_symbols(self):
        assert is_hallucination("")
        assert is_hallucination("...")
        assert is_hallucination("♪♪")

    def test_foreign_scripts_blocked(self):
        assert is_hallucination("그 메뉴 기회니까")
        assert is_hallucination("hello 你好")

    def test_youtube_artifacts_blocked(self):
        assert is_hallucination("Please subscribe to my channel")
        assert is_hallucination("Hẹn gặp lại các bạn")

    def test_word_loops_blocked(self):
        assert is_hallucination("trực trực trực")
        assert is_hallucination("aaaaaaaa")

    def test_short_phrase_kept_when_confident(self):
        # câu trả lời ngắn thật của sinh viên không được bị chặn
        assert not is_hallucination("Yes", no_speech_prob=0.05, avg_logprob=-0.3)
        assert not is_hallucination("Thank you", no_speech_prob=0.1, avg_logprob=-0.4)
        assert not is_hallucination("Dạ", no_speech_prob=0.05, avg_logprob=-0.2)

    def test_short_phrase_blocked_when_low_confidence(self):
        assert is_hallucination("Thank you", no_speech_prob=0.7, avg_logprob=-0.4)
        assert is_hallucination("Thank you", no_speech_prob=0.1, avg_logprob=-1.5)

    def test_normal_sentence_kept(self):
        assert not is_hallucination("Regression testing ensures that new changes do not break existing functionality.")
        assert not is_hallucination("Deadlock là gì ạ?")


class TestLanguage:
    def test_vietnamese_diacritics_win(self):
        assert decide_language("Hôm nay chúng ta học", "en", 0.9) == "vi"

    def test_trust_whisper_for_plain_text(self):
        assert decide_language("Hello everyone", "en", 0.99) == "en"
        assert decide_language("Hello everyone", "vi", 0.6) == "vi"

    def test_unaccented_vietnamese_fallback(self):
        assert decide_language("xin chao cac ban", "ko", 0.2) == "vi"
        assert decide_language("good morning", None, 0.0) == "en"
