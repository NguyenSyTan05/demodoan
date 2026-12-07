import pytest

from modules.live_translate.text_filters import (
    finalize_text,
    is_hallucination,
    repair_homoglyphs,
    verify_and_clean_stt,
)


class _Result:
    def __init__(self, text, nsp=0.0, lp=-0.05, language="vi"):
        self.text = text
        self.no_speech_prob = nsp
        self.avg_logprob = lp
        self.language = language
        self.language_prob = 1.0


def test_long_confident_sentence_with_goodbye_phrase_is_kept():
    text = (
        "cảm ơn sự quan tâm theo dõi của quý vị và các bạn xin chào và hẹn gặp lại "
        "trong những chương trình tiếp theo"
    )
    assert not is_hallucination(text, no_speech_prob=0.0, avg_logprob=-0.02)
    assert verify_and_clean_stt(_Result(text), rms=0.09)


@pytest.mark.parametrize(
    "text",
    [
        "Hẹn gặp lại các bạn",
        "Hãy subscribe cho kênh La La School Để không bỏ lỡ những video hấp dẫn",
        "Cảm ơn các bạn đã theo dõi",
    ],
)
def test_outro_spam_still_blocked(text):
    assert is_hallucination(text)


def test_goodbye_phrase_with_low_confidence_blocked_even_in_long_sentence():
    text = "hôm nay chúng ta học về mạng máy tính và các giao thức xin chào và hẹn gặp lại các bạn"
    assert is_hallucination(text, no_speech_prob=0.5, avg_logprob=-0.9)


def test_cyrillic_glitch_inside_word_is_repaired_not_dropped():
    raw = "đã tìm tòi học hỏi để mong tìм lại được hương vị truyền thống"
    assert repair_homoglyphs(raw) == raw.replace("м", "m")
    assert verify_and_clean_stt(_Result(raw), rms=0.09)
    assert "м" not in finalize_text(raw)


@pytest.mark.parametrize("text", ["Привет всем", "hello 你好", "그 메뉴 기회니까"])
def test_real_foreign_script_still_blocked(text):
    assert is_hallucination(finalize_text(text))


@pytest.mark.parametrize(
    "text",
    [
        "Today we study the Schrödinger equation and its applications in detail.",
        "This is a naïve Bayes classifier used for spam detection in email.",
        "Hôm nay ta học mô hình Müller trong bài thị giác máy tính.",
    ],
)
def test_proper_nouns_with_diacritics_are_kept(text):
    assert not is_hallucination(text, no_speech_prob=0.0, avg_logprob=-0.1)


def test_dense_foreign_diacritics_still_blocked():
    assert is_hallucination("Hej där, vi älskar öl och smörgåsar")


def test_end_of_lecture_sentence_with_goodbye_is_kept():
    text = "Hôm nay chúng ta dừng ở đây, hẹn gặp lại các bạn vào buổi học sau để làm bài tập về mạng nơ-ron."
    assert not is_hallucination(text, no_speech_prob=0.0, avg_logprob=-0.2)
