"""POST /auth/student/classes/join nhận cả liên kết tham gia (…?join=MÃ), không chỉ mã lớp.

Chỉ kiểm phần đọc/kiểm tra đầu vào (không cần truy vấn PostgreSQL): liên kết không
có mã, liên kết có mã quá dài, và giữ nguyên lỗi khi thiếu mã.
"""
import pytest

SV = ("sinh_vien", "sv@example.com")


def join(client, make_token, code):
    return client.post("/auth/student/classes/join", json={"code": code}, headers=make_token(*SV))


@pytest.mark.parametrize("code", [
    "https://classbridge.example/sinhvien?foo=1",   # liên kết không có join/code/classCode
    "https://classbridge.example/sinhvien",         # không có query
    "/sinhvien?join=",                              # join rỗng
    "https://classbridge.example/?join=" + "A" * 200,  # mã quá dài
])
def test_link_without_valid_code_is_rejected(client, make_token, code):
    response = join(client, make_token, code)
    assert response.status_code == 400
    assert response.get_json()["message"] == "Mã lớp không hợp lệ."


def test_missing_code_message_unchanged(client, make_token):
    response = join(client, make_token, "   ")
    assert response.status_code == 400
    assert response.get_json()["message"] == "Vui lòng nhập mã lớp."


def test_requires_token(client):
    assert client.post("/auth/student/classes/join", json={"code": "ABC"}).status_code in (401, 422)
