import pytest

from modules.live_translate.text_filters import decide_language


@pytest.mark.parametrize(
    "text, whisper, expected",
    [
        ("Do it now", "en", "en"),
        ("Do it now", None, "en"),
        ("We will do the exercise next", None, "en"),
        ("Ban can read this", None, "en"),
        ("Thank you", None, "en"),
        ("Hôm nay chúng ta học bài mới", None, "vi"),
        ("xin chao cac ban", None, "vi"),
        ("toi khong biet", "en", "vi"),
    ],
)
def test_decide_language(text, whisper, expected):
    assert decide_language(text, whisper) == expected
