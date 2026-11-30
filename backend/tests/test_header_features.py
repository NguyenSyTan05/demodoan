"""Thông báo, tìm kiếm, chatbot: kiểm tra phân quyền (đường bị từ chối) và logic chatbot không cần DB."""
import pytest

import chatbot_service


@pytest.mark.parametrize("method,url", [
    ("GET", "/notifications"),
    ("GET", "/search?q=abc"),
    ("POST", "/chatbot/message"),
    ("GET", "/chatbot/suggestions"),
])
def test_no_token_401(client, method, url):
    assert client.open(url, method=method).status_code == 401


def test_notifications_reject_admin(client, make_token):
    assert client.get("/notifications", headers=make_token("admin")).status_code == 403


def test_search_rejects_unknown_role(client, make_token):
    assert client.get("/search?q=abc", headers=make_token("khach")).status_code == 403


def test_search_empty_query_returns_no_results(client, make_token):
    r = client.get("/search?q=%20", headers=make_token("admin"))
    assert r.status_code == 200 and r.get_json() == {"results": []}


def test_chatbot_rejects_admin(client, make_token):
    r = client.post("/chatbot/message", json={"message": "xin chào"}, headers=make_token("admin"))
    assert r.status_code == 403


@pytest.mark.parametrize("body", [{}, {"message": "   "}, {"message": 5}, {"message": "x" * 501}])
def test_chatbot_validates_message(client, make_token, body):
    r = client.post("/chatbot/message", json=body, headers=make_token("giang_vien"))
    assert r.status_code == 400


def test_chatbot_answers_by_role(client, make_token):
    lecturer = client.post(
        "/chatbot/message", json={"message": "Làm sao tạo lớp mới?"}, headers=make_token("giang_vien")
    ).get_json()
    assert any(a["href"] == "/giangvien/classes" for a in lecturer["actions"])

    student = client.post(
        "/chatbot/message",
        json={"message": "How do I join a class?", "language": "en"},
        headers=make_token("sinh_vien"),
    ).get_json()
    assert "class code" in student["reply"].lower()


def test_chatbot_fallback_and_normalization():
    assert chatbot_service.normalize("Đăng NHẬP!") == "dang nhap"
    result = chatbot_service.reply("zzzz qqqq", chatbot_service.STUDENT, "en")
    assert result["actions"] == [] and result["suggestions"]


SCHEDULE_ENDPOINTS = [
    ("GET", "/auth/lecturer/schedule?start=2026-11-23T00:00:00&end=2026-11-30T00:00:00"),
]


@pytest.mark.parametrize("method,url", SCHEDULE_ENDPOINTS)
def test_schedule_endpoints_require_lecturer(client, make_token, method, url):
    assert client.open(url, method=method).status_code == 401
    for role in ("sinh_vien", "admin"):
        assert client.open(url, method=method, headers=make_token(role)).status_code == 403


@pytest.mark.parametrize("query", [
    "",
    "?start=bad&end=bad",
    "?start=2026-11-30T00:00:00&end=2026-11-23T00:00:00",
    "?start=2026-01-01T00:00:00&end=2026-12-31T00:00:00",
    "?start=2026-11-23T00:00:00&end=2026-11-30T00:00:00&types=FOO",
])
def test_schedule_rejects_bad_query(client, make_token, query):
    r = client.get("/auth/lecturer/schedule" + query, headers=make_token("giang_vien"))
    assert r.status_code == 400
