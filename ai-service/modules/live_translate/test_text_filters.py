"""Tests cho text_filters.py — làm sạch văn bản và lọc ảo giác."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from modules.live_translate.text_filters import (
    clean_transcript_text,
    decide_language,
    finalize_text,
    is_hallucination,
    remove_repeated_phrases,
    verify_and_clean_stt,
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

    def test_cough_onomatopoeia_blocked_without_harming_real_words(self):
        assert is_hallucination("Cơ cơ")
        assert is_hallucination("Cơ cơ cơn")
        assert is_hallucination("Khụ khụ")
        assert not is_hallucination("Cơ sở dữ liệu phân tán")
        assert not is_hallucination("Từ từ thôi các bạn")
        assert not is_hallucination("Luôn luôn kiểm tra điều kiện biên")

    def test_short_phrase_kept_when_confident(self):
        # câu trả lời ngắn thật của sinh viên không được bị chặn
        assert not is_hallucination("Yes", no_speech_prob=0.05, avg_logprob=-0.3)
        assert not is_hallucination("Thank you", no_speech_prob=0.1, avg_logprob=-0.4)
        assert not is_hallucination("Dạ", no_speech_prob=0.05, avg_logprob=-0.2)

    def test_short_phrase_blocked_when_low_confidence(self):
        assert is_hallucination("Thank you", no_speech_prob=0.7, avg_logprob=-0.4)
        assert is_hallucination("Thank you", no_speech_prob=0.1, avg_logprob=-1.5)

    @pytest.mark.parametrize("text", [
        "Laughing", "Cheering", "Noise", "Background noise", "Inaudible",
        "Sighing", "Clapping", "Breathing", "Static", "Tiếng cười", "Tiếng ồn",
        "Tiếng vỗ tay", "Im lặng", "Không nghe rõ",
    ])
    def test_standalone_sound_event_labels_are_removed(self, text):
        result = SimpleNamespace(
            text=text, language="en", language_prob=0.99, no_speech_prob=0.01, avg_logprob=-0.1,
        )
        assert is_hallucination(text, no_speech_prob=0.01, avg_logprob=-0.1)
        assert verify_and_clean_stt(result, rms=0.1) == ""

    def test_sound_event_words_inside_real_sentences_are_kept(self):
        for text in (
            "Background noise can reduce speech recognition accuracy.",
            "The audience was laughing during the lecture.",
        ):
            result = SimpleNamespace(
                text=text, language="en", language_prob=0.99, no_speech_prob=0.01, avg_logprob=-0.1,
            )
            assert verify_and_clean_stt(result, rms=0.1) == text

    def test_normal_sentence_kept(self):
        assert not is_hallucination("Regression testing ensures that new changes do not break existing functionality.")
        assert not is_hallucination("Deadlock là gì ạ?")


class TestLanguage:
    def test_vietnamese_diacritics_win(self):
        assert decide_language("Hôm nay chúng ta học", "en", 0.9) == "vi"

    def test_trust_whisper_for_plain_text(self):
        assert decide_language("Hello everyone", "en", 0.99) == "en"
        # Từ vựng tiếng Anh rõ ràng thắng nhãn sai của Whisper; câu không có từ nhận diện thì tin Whisper
        assert decide_language("Hello everyone", "vi", 0.6) == "en"
        assert decide_language("Okay", "vi", 0.6) == "vi"

    def test_unaccented_vietnamese_fallback(self):
        assert decide_language("xin chao cac ban", "ko", 0.2) == "vi"
        assert decide_language("good morning", None, 0.0) == "en"


class TestRegressionFalsePositives:
    """Các câu thật từng bị bộ lọc loại nhầm (review module STT)."""

    def test_sentences_containing_media_words_kept(self):
        for t in (
            "Today we process an image with a CNN.",
            "In this video lecture we cover deadlock.",
            "Hãy xem video này để hiểu rõ hơn.",
            "Ảnh đầu vào là một picture 28 nhân 28.",
        ):
            assert not is_hallucination(t, no_speech_prob=0.1, avg_logprob=-0.4), t

    @pytest.mark.parametrize("text", [
        "Today we discuss publisher-subscriber architecture.",
        "The observable calls subscribe to register an observer.",
        "Please subscribe to the observable before publishing events.",
    ])
    def test_subscribe_programming_terms_survive_full_pipeline(self, text):
        result = SimpleNamespace(
            text=text, language="en", language_prob=0.99, no_speech_prob=0.01, avg_logprob=-0.1,
        )
        assert verify_and_clean_stt(result, rms=0.1) == text

    @pytest.mark.parametrize("text", [
        "Please subscribe to my channel!", "Subscribe to our channel.",
        "Don't forget to subscribe.", "Subscribe.", "Like and subscribe!",
        "Hãy subscribe cho kênh La La School để không bỏ lỡ những video hấp dẫn.",
    ])
    def test_subscribe_channel_spam_still_blocked(self, text):
        result = SimpleNamespace(
            text=text, language="en", language_prob=0.99, no_speech_prob=0.01, avg_logprob=-0.1,
        )
        assert verify_and_clean_stt(result, rms=0.1) == ""

    def test_bare_media_word_still_blocked(self):
        for t in ("Picture.", "Video", "image"):
            assert is_hallucination(t, no_speech_prob=0.1, avg_logprob=-0.2), t

    def test_greetings_kept_when_confident(self):
        for t in ("Xin chào các bạn.", "Cảm ơn các bạn.", "Thank you.", "Tạm biệt các bạn.", "Hello"):
            assert not is_hallucination(t, no_speech_prob=0.05, avg_logprob=-0.3), t

    def test_greetings_blocked_when_low_confidence(self):
        for t in ("Xin chào các bạn.", "Thank you.", "Cảm ơn các bạn."):
            assert is_hallucination(t, no_speech_prob=0.7, avg_logprob=-0.3), t
            assert is_hallucination(t, no_speech_prob=0.05, avg_logprob=-1.2), t

    def test_finalize_keeps_trailing_media_word_of_real_sentence(self):
        assert finalize_text("We process an image").lower().endswith("image")
        assert finalize_text("Explain the cloud architecture. Picture.") == "Explain the cloud architecture."

    def test_finalize_removes_trailing_sound_event_caption(self):
        assert finalize_text("We can begin the lesson. Laughter.") == "We can begin the lesson."
        assert finalize_text("Chúng ta bắt đầu bài học. Tiếng ồn.") == "Chúng ta bắt đầu bài học."


class TestFillerOnNoise:
    """"thank you"/"cảm ơn" nhảy liên tục trên nền ồn (lỗi báo từ lớp học thật)."""

    from modules.live_translate.text_filters import should_drop_filler

    _drop = staticmethod(should_drop_filler)

    @pytest.mark.parametrize("text", [
        "Thank you.", "thank you", "Cảm ơn.", "Cảm ơn các bạn.", "Bye bye!",
        "Chào giáo viên!", "Hello teacher!", "Hello các em!", "Hey, you guys!",
    ])
    def test_quiet_audio_drops_filler(self, text):
        assert self._drop(text, rms=0.003)

    def test_repeat_of_recent_filler_dropped_even_if_loud(self):
        assert self._drop("Thank you.", rms=0.2, recent_texts=["Hello class", "thank you"])
        assert self._drop("Chào giáo viên!", rms=0.25, recent_texts=["Chào giáo viên!"])
        assert self._drop("Hello teacher!", rms=0.25, recent_texts=["Hello teacher!"])

    def test_classroom_greeting_noise_hallucinations_blocked_when_low_confidence(self):
        for phrase in ("Chào giáo viên!", "Hello teacher!", "Hello các em!", "Hey, you guys!"):
            assert is_hallucination(phrase, no_speech_prob=0.55, avg_logprob=-0.4), phrase
            assert is_hallucination(phrase, no_speech_prob=0.01, avg_logprob=-0.90), phrase
            # Nhưng giảng viên chào thật rõ ràng lần đầu ở đầu buổi thì vẫn giữ nguyên
            assert not is_hallucination(phrase, no_speech_prob=0.05, avg_logprob=-0.25), phrase

    def test_first_filler_on_normal_audio_kept(self):
        assert not self._drop("Thank you.", rms=0.2, recent_texts=["Today we cover deadlocks"])

    @pytest.mark.parametrize("text", [
        "Cảm ơn em đã hỏi về deadlock", "Thank you for the question about mutexes",
        "Today we study the Bà Nà Hills dataset", "Cảm ơn các bạn đã nộp bài tập tuần trước",
    ])
    def test_real_sentences_never_dropped(self, text):
        assert not self._drop(text, rms=0.001, recent_texts=[text])


# --- Kiểm tra sâu theo ngữ cảnh (2026-12-09) ---------------------------------------------------------------
from types import SimpleNamespace as _NS

import pytest as _pytest

from modules.live_translate.text_filters import decide_language as _decide, verify_and_clean_stt as _verify


@_pytest.mark.parametrize("text", [
    "A binary search tree keeps its keys in sorted order.",
    "Normalization reduces redundancy in a relational database.",
    "I live in a nice city",
    "So I keep moving forward",
])
def test_unaccented_english_without_stopwords_is_english_even_if_whisper_says_vi(text):
    assert _decide(text, "vi", 0.95) == "en"


@_pytest.mark.parametrize("text, whisper", [
    ("Hôm nay mình sẽ deploy cái backend lên server nhé.", "en"),
    ("Mình dùng Redis để cache dữ liệu cho nhanh hơn.", "en"),
    ("Backend, frontend, API, request, response.", "vi"),   # danh sách thuật ngữ: theo Whisper
    ("Ok các em, next slide.", "en"),
])
def test_mixed_and_term_lists_keep_vietnamese_context(text, whisper):
    assert _decide(text, whisper, 0.9) == ("vi" if whisper == "vi" or "các em" in text or "mình" in text.lower() else "en")


def _res(text, nsp=0.02, lp=-0.2, lang="vi"):
    return _NS(text=text, no_speech_prob=nsp, avg_logprob=lp, language=lang, language_prob=0.95)


def test_lecturer_farewell_to_class_is_kept_when_confident():
    assert _verify(_res("Hẹn gặp lại các em buổi sau."), rms=0.05)
    assert _verify(_res("Hẹn gặp lại cả lớp."), rms=0.05)
    assert _verify(_res("Hẹn gặp lại các em, nhớ xem lại bài nhé."), rms=0.05)


@_pytest.mark.parametrize("text", [
    "Hẹn gặp lại các bạn trong video tiếp theo.",
    "Hẹn gặp lại các em trong video tiếp theo nhé.",   # nhắc video => câu rác YouTube
    "Xin chào và hẹn gặp lại.",
])
def test_youtube_style_farewell_is_still_blocked(text):
    assert _verify(_res(text), rms=0.05) == ""


def test_low_confidence_classroom_farewell_still_blocked():
    assert _verify(_res("Hẹn gặp lại các em.", nsp=0.6, lp=-1.2), rms=0.05) == ""
