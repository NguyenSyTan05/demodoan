"""Tests cho chuẩn hoá từ địa phương trước khi dịch (dialect.py)."""

from __future__ import annotations

import pytest

from modules.live_translate.dialect import normalize_dialect


@pytest.fixture(autouse=True)
def _on(monkeypatch):
    monkeypatch.delenv("STT_DIALECT_NORMALIZE", raising=False)


@pytest.mark.parametrize("raw,expected", [
    ("Răng rứa các em?", "Sao vậy các em?"),
    ("Cái hàm ni trả về chi rứa?", "Cái hàm này trả về gì vậy?"),
    ("Biến đó nằm ở mô trong bộ nhớ", "Biến đó nằm ở đâu trong bộ nhớ"),
    ("Bây chừ mình mần bài tập", "Bây giờ mình làm bài tập"),
    ("Các em hổng biết thì hỏi nghen", "Các em không biết thì hỏi nhé"),
    ("Hiểu hông? Vô đây mình làm vầy nè", "Hiểu không? Vào đây mình làm vậy nè"),
    ("Các em coi như xong rồi, các em coi lại đi", "Các em coi như xong rồi, các em xem lại đi"),  # chặn theo từng từ
    ("Mấy bạn coi lại cái bữa nay mình xài", "Mấy bạn xem lại cái hôm nay mình dùng"),
    ("Nỏ biết tại răng lỗi", "Không biết tại sao lỗi"),
    ("Bây trừ mình mần bài tập.", "Bây giờ mình làm bài tập."),  # cách Whisper thực tế nghe "bây chừ"
    ("Tại răng chương trình ni chạy chậm rứa?", "Tại sao chương trình này chạy chậm vậy?"),
    ("Cái mô hình ni rất quan trọng.", "Cái mô hình này rất quan trọng."),
    ("Cái này dễ ẹc, làm chút xíu là xong, tụi em làm lẹ lên.", "Cái này rất dễ, làm một chút là xong, các em làm nhanh lên."),
])
def test_normalizes_regional_words(raw, expected):
    assert normalize_dialect(raw) == expected


@pytest.mark.parametrize("text", [
    "Mô hình MVC mô tả cách mô phỏng hệ thống",   # "mô" phổ thông
    "Lỗ hổng bảo mật trong hệ thống",              # "hổng" phổ thông
    "Chi phí và chi tiết của dự án",               # "chi" phổ thông
    "Khử răng cưa cho hình ảnh",                   # "răng" phổ thông
    "Tập vô hạn và vô hướng",                      # "vô" phổ thông
    "Coi như bài này đã xong, coi chừng lỗi",      # "coi" phổ thông
    "Tay bị tê liệt",                               # "tê" phổ thông
    "Hôm nay chúng ta học về cơ sở dữ liệu",
    # Sửa nhầm THẬT tìm được khi chạy trên phụ đề đã lưu của các buổi học:
    "Cái quan trọng đấy, cái mô hình các bạn ước đến là như thế nào?",
    "Ta biết cậu không muốn hủy bỏ vô ước này.",
    # Cùng kiểu: cụm địa phương khớp vào đầu một từ ghép phổ thông
    "Ở mô hình này, khi mô tả cái chi tiết và là chi phí",
    "Các em coi như xong, thêm vô số lỗi, đi vô định",
    "Chỗ tê liệt, cái ni lông, làm răng giả",
    "Túi ni lông và vị ni sư trong ni viện",
])
def test_leaves_standard_vietnamese_untouched(text):
    assert normalize_dialect(text) == text


def test_switch_off(monkeypatch):
    monkeypatch.setenv("STT_DIALECT_NORMALIZE", "0")
    assert normalize_dialect("răng rứa") == "răng rứa"
