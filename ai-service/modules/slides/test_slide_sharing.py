"""
Tests cho chia sẻ slide: giảng viên upload PDF theo phiên, sinh viên tải về và theo số trang
qua /api/v1/ws/slides. (Nội dung PDF là giả — chỉ kiểm tra lưu/phát, không render.)
"""

from __future__ import annotations

from urllib.parse import quote

from conftest import sid

# Enforce mode only accepts UUID session ids on room routes -> deterministic UUIDs.
DECK_1 = sid("deck-1")
DECK_A = sid("deck-a")
DECK_B = sid("deck-b")
DECK_X = sid("deck-x")
DECK_WS = sid("deck-ws")
DECK_OTHER = sid("deck-other")
DECK_LATE = sid("deck-late")

PDF = b"%PDF-1.4\n% test deck\n"
HEAD = {"Content-Type": "application/pdf", "X-Filename": quote("Bài giảng 1.pdf")}


def test_upload_download_and_state(api_client):
    r = api_client.post(f"/api/v1/slides/file?session={DECK_1}", content=PDF, headers=HEAD)
    assert r.status_code == 200
    body = r.json()
    assert body["has_file"] and body["filename"] == "Bài giảng 1.pdf" and body["version"] == 1 and body["page"] == 1

    got = api_client.get(f"/api/v1/slides/file?session={DECK_1}")
    assert got.status_code == 200 and got.content == PDF
    assert got.headers["content-type"] == "application/pdf"

    # upload lại -> version tăng
    again = api_client.post(f"/api/v1/slides/file?session={DECK_1}", content=PDF + b"x", headers=HEAD).json()
    assert again["version"] == 2


def test_sessions_are_isolated(api_client):
    assert api_client.post(f"/api/v1/slides/file?session={DECK_A}", content=PDF, headers=HEAD).status_code == 200
    assert api_client.get(f"/api/v1/slides/file?session={DECK_A}").status_code == 200
    assert api_client.get(f"/api/v1/slides/file?session={DECK_B}").status_code == 404
    assert api_client.get(f"/api/v1/slides/state?session={DECK_B}").json()["has_file"] is False


def test_rejects_non_pdf_and_oversize(api_client):
    bad = api_client.post(f"/api/v1/slides/file?session={DECK_X}", content=b"not a pdf", headers=HEAD)
    assert bad.status_code == 415
    big = api_client.post(
        f"/api/v1/slides/file?session={DECK_X}", content=b"%PDF-" + b"0" * (20 * 1024 * 1024), headers=HEAD
    )
    assert big.status_code == 413


def test_ws_receives_state_upload_and_page(api_client):
    with api_client.websocket_connect(f"/api/v1/ws/slides?session={DECK_WS}") as ws, \
         api_client.websocket_connect(f"/api/v1/ws/slides?session={DECK_OTHER}") as other:
        first = ws.receive_json()
        assert first["type"] == "state" and first["has_file"] is False
        assert other.receive_json()["type"] == "state"

        assert api_client.post(f"/api/v1/slides/file?session={DECK_WS}", content=PDF, headers=HEAD).status_code == 200
        state = ws.receive_json()
        assert state["type"] == "state" and state["has_file"] and state["version"] == 1

        assert api_client.post(f"/api/v1/slides/event?session={DECK_WS}", json={"slide_number": 3}).status_code == 200
        assert ws.receive_json() == {"type": "page", "page": 3}

        # phiên khác không nhận gì: tin kế tiếp của nó là state của chính nó khi upload
        assert api_client.post(f"/api/v1/slides/file?session={DECK_OTHER}", content=PDF, headers=HEAD).status_code == 200
        assert other.receive_json()["type"] == "state"


def test_late_joiner_gets_current_page(api_client):
    assert api_client.post(f"/api/v1/slides/file?session={DECK_LATE}", content=PDF, headers=HEAD).status_code == 200
    assert api_client.post(f"/api/v1/slides/event?session={DECK_LATE}", json={"slide_number": 5}).status_code == 200
    with api_client.websocket_connect(f"/api/v1/ws/slides?session={DECK_LATE}") as ws:
        snap = ws.receive_json()
        assert snap["has_file"] and snap["page"] == 5
