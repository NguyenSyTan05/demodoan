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


def test_lecturer_closes_shared_slide(api_client):
    sid = "55555555-5555-4555-8555-555555555501"
    assert api_client.post(f"/api/v1/slides/file?session={sid}", content=PDF, headers=HEAD).status_code == 200
    closed = api_client.delete(f"/api/v1/slides/file?session={sid}")
    assert closed.status_code == 200
    body = closed.json()
    assert body["has_file"] is False and body["version"] == 2
    assert api_client.get(f"/api/v1/slides/file?session={sid}").status_code == 404
    # đóng lần nữa (không có slide) vẫn thành công và không đổi version
    assert api_client.delete(f"/api/v1/slides/file?session={sid}").json()["version"] == 2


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
        assert ws.receive_json() == {"type": "page", "page": 3, "pen": []}

        # phiên khác không nhận gì: tin kế tiếp của nó là state của chính nó khi upload
        assert api_client.post(f"/api/v1/slides/file?session={DECK_OTHER}", content=PDF, headers=HEAD).status_code == 200
        assert other.receive_json()["type"] == "state"


def test_late_joiner_gets_current_page(api_client):
    assert api_client.post(f"/api/v1/slides/file?session={DECK_LATE}", content=PDF, headers=HEAD).status_code == 200
    assert api_client.post(f"/api/v1/slides/event?session={DECK_LATE}", json={"slide_number": 5}).status_code == 200
    with api_client.websocket_connect(f"/api/v1/ws/slides?session={DECK_LATE}") as ws:
        snap = ws.receive_json()
        assert snap["has_file"] and snap["page"] == 5


# ---- Nét bút của giảng viên (mục 6 kế hoạch Duyên) ----------------------------------------------

DECK_PEN = sid("deck-pen")
DECK_PEN_LATE = sid("deck-pen-late")
STROKE = {"color": "#2563eb", "points": "10.0,20.0 30.5,40.0 100.0,100.0"}  # đã ở dạng chuẩn hóa (1 chữ số thập phân)


def test_pen_is_broadcast_stored_per_page_and_sent_to_late_joiners(api_client):
    assert api_client.post(f"/api/v1/slides/file?session={DECK_PEN}", content=PDF, headers=HEAD).status_code == 200
    with api_client.websocket_connect(f"/api/v1/ws/slides?session={DECK_PEN}") as ws:
        assert ws.receive_json()["type"] == "state"
        r = api_client.post(f"/api/v1/slides/pen?session={DECK_PEN}", json={"page": 1, "strokes": [STROKE]})
        assert r.status_code == 200 and r.json() == {"page": 1, "strokes": 1}
        assert ws.receive_json() == {"type": "pen", "page": 1, "strokes": [STROKE]}

        # đổi sang trang 2 chưa có nét: tin "page" mang nét rỗng; quay lại trang 1 thì có lại nét cũ
        assert api_client.post(f"/api/v1/slides/event?session={DECK_PEN}", json={"slide_number": 2}).status_code == 200
        assert ws.receive_json() == {"type": "page", "page": 2, "pen": []}
        assert api_client.post(f"/api/v1/slides/event?session={DECK_PEN}", json={"slide_number": 1}).status_code == 200
        assert ws.receive_json() == {"type": "page", "page": 1, "pen": [STROKE]}

        # xóa nét
        assert api_client.post(f"/api/v1/slides/pen?session={DECK_PEN}", json={"page": 1, "strokes": []}).status_code == 200
        assert ws.receive_json() == {"type": "pen", "page": 1, "strokes": []}


def test_pen_late_joiner_state_and_reset_on_new_file(api_client):
    assert api_client.post(f"/api/v1/slides/file?session={DECK_PEN_LATE}", content=PDF, headers=HEAD).status_code == 200
    assert api_client.post(f"/api/v1/slides/pen?session={DECK_PEN_LATE}", json={"page": 1, "strokes": [STROKE]}).status_code == 200
    assert api_client.get(f"/api/v1/slides/state?session={DECK_PEN_LATE}").json()["pen"] == [STROKE]
    with api_client.websocket_connect(f"/api/v1/ws/slides?session={DECK_PEN_LATE}") as ws:
        assert ws.receive_json()["pen"] == [STROKE]
    # đổi file trình chiếu -> xóa hết nét cũ
    assert api_client.post(f"/api/v1/slides/file?session={DECK_PEN_LATE}", content=PDF + b"x", headers=HEAD).status_code == 200
    assert api_client.get(f"/api/v1/slides/state?session={DECK_PEN_LATE}").json()["pen"] == []


def test_pen_rejects_bad_strokes(api_client):
    bad_payloads = [
        [{"color": "red", "points": "1,1 2,2"}],                       # màu không cho phép
        [{"color": "#2563eb", "points": "1,1 javascript:alert(1)"}],   # không phải số
        [{"color": "#2563eb", "points": "1,1 2000,2"}],                # ngoài khung
        [{"color": "#2563eb", "points": ""}],
        [{"color": "#2563eb"}],
        ["not-a-dict"],
        [{"color": "#2563eb", "points": " ".join(["1,1"] * 6001)}],    # quá nhiều điểm
    ]
    for strokes in bad_payloads:
        r = api_client.post(f"/api/v1/slides/pen?session={DECK_PEN}", json={"page": 1, "strokes": strokes})
        assert r.status_code == 422, (strokes, r.status_code)
    assert api_client.post(f"/api/v1/slides/pen?session={DECK_PEN}", json={"page": 0, "strokes": []}).status_code == 422
    too_many = [STROKE] * 301
    assert api_client.post(f"/api/v1/slides/pen?session={DECK_PEN}", json={"page": 1, "strokes": too_many}).status_code == 422



# ---- Nét bút trên màn hình chia sẻ (đợt "vẽ trên màn hình chia sẻ") ---------------------------

DECK_SCREEN = sid("deck-screen")


def _start_screen_share(api_client, session):
    from modules.room_media import Stage
    from uuid import uuid4
    stage = Stage(presenter="peer-1", kind="screen", share_id=uuid4().hex)
    stages = getattr(api_client.app.state, "media_stages", None)
    if stages is None:
        stages = api_client.app.state.media_stages = {}
    stages[session] = stage
    return stage


def test_screen_pen_requires_active_screen_share(api_client):
    r = api_client.post(f"/api/v1/slides/screen-pen?session={DECK_SCREEN}", json={"strokes": [STROKE]})
    assert r.status_code == 409
    assert api_client.get(f"/api/v1/slides/screen-pen?session={DECK_SCREEN}").json() == {
        "type": "screen_pen", "share": "", "strokes": []}


def test_screen_pen_broadcast_late_joiner_and_reset_on_new_share(api_client):
    session = sid("deck-screen-flow")
    stage = _start_screen_share(api_client, session)
    with api_client.websocket_connect(f"/api/v1/ws/slides?session={session}") as ws:
        assert ws.receive_json()["type"] == "state"
        assert ws.receive_json() == {"type": "screen_pen", "share": stage.share_id, "strokes": []}
        r = api_client.post(f"/api/v1/slides/screen-pen?session={session}", json={"strokes": [STROKE]})
        assert r.status_code == 200 and r.json() == {"strokes": 1}
        assert ws.receive_json() == {"type": "screen_pen", "share": stage.share_id, "strokes": [STROKE]}

    # người vào muộn nhận lại nét đã vẽ ngay sau tin "state"
    with api_client.websocket_connect(f"/api/v1/ws/slides?session={session}") as ws:
        assert ws.receive_json()["type"] == "state"
        assert ws.receive_json()["strokes"] == [STROKE]

    # dừng chia sẻ, rồi bắt đầu lần mới: nét cũ không còn hiện
    stage.stop()
    assert api_client.get(f"/api/v1/slides/screen-pen?session={session}").json()["strokes"] == []
    _start_screen_share(api_client, session)
    assert api_client.get(f"/api/v1/slides/screen-pen?session={session}").json()["strokes"] == []


def test_screen_pen_rejects_bad_strokes(api_client):
    session = sid("deck-screen-bad")
    _start_screen_share(api_client, session)
    r = api_client.post(f"/api/v1/slides/screen-pen?session={session}",
                        json={"strokes": [{"color": "red", "points": "1,1 2,2"}]})
    assert r.status_code == 422
