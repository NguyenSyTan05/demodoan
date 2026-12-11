"""Cấu hình chung cho test live_translate."""

import pytest


@pytest.fixture(autouse=True)
def _no_short_piece_hold(monkeypatch):
    """Phần lớn test gửi một câu ngắn (~1.2 s) rồi kiểm phụ đề / lưu DB / phân quyền ngay.
    Giữ mảnh ngắn để nối câu (STT_JOIN_SHORT_S, mặc định 2 s) sẽ hoãn câu đó tới mảnh sau hoặc tới lúc người nói
    dừng hẳn, nên tắt ở đây; hành vi giữ mảnh ngắn có test riêng (đặt lại STT_JOIN_SHORT_S trong test đó)."""
    monkeypatch.setenv("STT_JOIN_SHORT_S", "0")
