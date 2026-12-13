"""
Test hồi quy cho đợt rà soát luồng EN/VI (12/2026): mỗi test gắn với một lỗi đã tìm thấy.
Không nạp Whisper/NLLB thật (FakeEngine + dịch giả lập), không chạm DB.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from conftest import sid
from modules.live_translate import router as lt_router
from modules.live_translate.rooms import RoomRegistry
from modules.live_translate.segmenter import UtteranceSegmenter
from modules.live_translate.speech_engine import SpeechResult
from modules.live_translate.test_rooms_ws import FakeEngine, say_one_sentence
from modules.live_translate.text_filters import (
    clean_transcript_text,
    decide_language,
    forced_language_mismatch,
    remove_repeated_phrases,
    should_drop_filler,
    verify_and_clean_stt,
)
from modules.live_translate.tools.ai_service import AiService, TranslationUnavailable

pytestmark = pytest.mark.usefixtures("auth_off")

URL = "/api/v1/ws/live-translate"


def _confident(text, language="en"):
    return SimpleNamespace(text=text, language=language, language_prob=0.95, no_speech_prob=0.02, avg_logprob=-0.2)


# --- Lỗi 3: câu thật bị chặn tuyệt đối dù Whisper rất chắc chắn ----------------------------------
@pytest.mark.parametrize("text,lang", [
    ("Welcome back.", "en"), ("The end.", "en"), ("I'm not.", "en"),
    ("Không rõ.", "vi"), ("Ừ.", "vi"), ("3 × 4 bằng 12", "vi"), ("10 ÷ 2 bằng 5", "vi"),
])
def test_real_short_sentences_kept_when_confident(text, lang):
    assert verify_and_clean_stt(_confident(text, lang), rms=0.05)


@pytest.mark.parametrize("text", ["Welcome back.", "The end.", "Không rõ.", "Ừ."])
def test_same_phrases_still_blocked_when_low_confidence(text):
    weak = SimpleNamespace(text=text, language="en", language_prob=0.9, no_speech_prob=0.6, avg_logprob=-0.9)
    assert verify_and_clean_stt(weak, rms=0.05) == ""


# --- Lỗi 4: mic nhỏ / câu đáp lặp lại -----------------------------------------------------------
def test_quiet_laptop_mic_greeting_kept_with_default_threshold():
    assert verify_and_clean_stt(_confident("Xin chào các bạn.", "vi"), rms=0.015, min_filler_rms=lt_router._filler_min_rms())
    assert verify_and_clean_stt(_confident("Thank you."), rms=0.015, min_filler_rms=lt_router._filler_min_rms())


def test_near_silent_filler_still_dropped():
    assert verify_and_clean_stt(_confident("Thank you."), rms=0.003, min_filler_rms=lt_router._filler_min_rms()) == ""


def test_confident_repeated_acknowledgement_kept_but_repeated_thanks_dropped():
    assert verify_and_clean_stt(_confident("Okay."), rms=0.05, recent_texts=["Okay."])
    assert verify_and_clean_stt(_confident("Vâng.", "vi"), rms=0.05, recent_texts=["Vâng."])
    # "thank you" lặp liên tục trên nền ồn vẫn là ảo giác điển hình
    assert verify_and_clean_stt(_confident("Thank you."), rms=0.05, recent_texts=["thank you"]) == ""
    # Không truyền độ tin cậy -> giữ hành vi cũ (chặn lặp)
    assert should_drop_filler("Okay.", rms=0.2, recent_texts=["okay"])


# --- Lỗi 5: định dạng làm hỏng thuật ngữ ----------------------------------------------------------
@pytest.mark.parametrize("raw,expected", [
    ("Chúng ta dùng Node.JS và U.S.A", "Chúng ta dùng Node.JS và U.S.A"),
    ("mở file main.Py nhé", "Mở file main.Py nhé"),
    ("dùng ASP.Net core", "Dùng ASP.Net core"),
    ("câu một.Câu hai", "Câu một. Câu hai"),
    ("ví dụ.ở đây", "Ví dụ. Ở đây"),
    ("lúc 10:30 nhé", "Lúc 10:30 nhé"),
    ("vào trang www.Google.com nhé", "Vào trang www.Google.com nhé"),
    ("Lưu ý:Hôm nay nghỉ", "Lưu ý: Hôm nay nghỉ"),
])
def test_sentence_split_keeps_technical_terms(raw, expected):
    assert clean_transcript_text(raw) == expected


# --- Lỗi 11: từ nhấn mạnh lặp 3 lần ---------------------------------------------------------------
def test_emphasis_triple_kept_but_decoder_loops_removed():
    assert remove_repeated_phrases("rất rất rất quan trọng") == "rất rất rất quan trọng"
    assert verify_and_clean_stt(_confident("Rất rất rất quan trọng nhé", "vi"), rms=0.05) == "Rất rất rất quan trọng nhé"
    assert remove_repeated_phrases("live live live stream") == "live stream"
    assert verify_and_clean_stt(_confident("rất rất rất rất quan trọng", "vi"), rms=0.05) == ""


# --- Lỗi 8: chọn nhầm nút ngôn ngữ ----------------------------------------------------------------
@pytest.mark.parametrize("text,forced,expected", [
    ("hello everyone welcome to the class", "vi", "en"),
    ("Hôm nay chúng ta học về mạng máy tính", "en", "vi"),
    ("Today we study the Bà Nà Hills dataset", "en", None),   # tên riêng tiếng Việt không đủ
    ("Deadlock là gì", "vi", None),
    ("Node.js", "vi", None),                                  # quá ngắn, không chắc
    ("hello everyone welcome to the class", None, None),      # chế độ ALL tự nhận, không cảnh báo
])
def test_forced_language_mismatch(text, forced, expected):
    assert forced_language_mismatch(text, forced) == expected


@pytest.fixture()
def ws_env(monkeypatch):
    monkeypatch.setattr(lt_router.ai_service, "transcript_text", lambda text, src, tgt: "xin chào cả lớp")
    app = FastAPI()
    app.include_router(lt_router.router)
    app.state.speech_engine = FakeEngine()
    app.state.live_rooms = RoomRegistry()
    with TestClient(app) as client:
        yield client, app, monkeypatch


def test_mismatch_is_flagged_but_chosen_language_kept(ws_env):
    client, _, _ = ws_env
    with client.websocket_connect(f"{URL}?session=33333333-mm&role=lecturer&fmt=pcm16&progressive=1&lang=vi") as lecturer:
        say_one_sentence(lecturer)
        final = lecturer.receive_json()
    assert final["type"] == "final" and final["source_lang"] == "vi"   # quyết định commit 2a602ab: giữ lựa chọn
    assert final["language_mismatch"] == "en"


def test_matching_language_has_no_mismatch_flag(ws_env):
    client, _, _ = ws_env
    with client.websocket_connect(f"{URL}?session=33333333-ok&role=lecturer&fmt=pcm16&progressive=1&lang=en") as lecturer:
        say_one_sentence(lecturer)
        final = lecturer.receive_json()
    assert "language_mismatch" not in final


def test_engine_mismatch_flag_reaches_lecturer(ws_env):
    """Chế độ EN, nói rõ tiếng Việt: engine trả chữ đã bỏ dấu kèm cờ "vi" -> giao diện giảng viên vẫn nhắc đổi nút."""
    client, app, _ = ws_env

    class VietnameseInEnglishMode(FakeEngine):
        def transcribe(self, audio, language=None):
            return SpeechResult(text="Home nay chung ta hoc bai moi", language="en", language_prob=1.0,
                                no_speech_prob=0.01, avg_logprob=-0.2, duration=1.0, language_mismatch="vi")

    app.state.speech_engine = VietnameseInEnglishMode()
    with client.websocket_connect(f"{URL}?session=33333333-vn&role=lecturer&fmt=pcm16&progressive=1&lang=en") as lecturer:
        say_one_sentence(lecturer)
        final = lecturer.receive_json()
    assert final["type"] == "final" and final["source_lang"] == "en"
    assert final["language_mismatch"] == "vi"


# --- Lỗi 12 (rà lần 2): chế độ ALL, câu tiếng Anh có tên riêng tiếng Việt bị coi là tiếng Việt ---------
@pytest.mark.parametrize("text,expected", [
    ("Today Mr. Nguyễn will present the project", "en"),
    ("Please send it to Trần Thị Hương before Friday", "en"),
    ("We will visit Đà Nẵng next week", "en"),
    ("Hôm nay học về deadlock", "vi"),
    ("Thầy Nguyễn giảng bài", "vi"),
    ("Bây giờ mình sẽ implement cái function này", "vi"),   # chêm tiếng Anh nhưng vẫn là câu tiếng Việt
    ("Hôm nay chúng ta học bài mới", "vi"),
])
@pytest.mark.parametrize("whisper", ["en", "vi", None])
def test_decide_language_with_vietnamese_names(text, expected, whisper):
    from modules.live_translate.text_filters import decide_language
    assert decide_language(text, whisper) == expected


# --- Lỗi 2: dịch lỗi phải báo rõ, không treo "…" --------------------------------------------------
def test_translation_failure_is_flagged(ws_env):
    client, _, monkeypatch = ws_env

    def broken(*_):
        raise RuntimeError("nllb exploded")

    monkeypatch.setattr(lt_router.ai_service, "transcript_text", broken)
    url = f"{URL}?session=44444444-err&fmt=pcm16"
    with client.websocket_connect(url + "&role=viewer&progressive=1") as viewer, \
            client.websocket_connect(url + "&role=viewer") as combined, \
            client.websocket_connect(url + "&role=lecturer&progressive=1") as lecturer:
        say_one_sentence(lecturer)
        assert viewer.receive_json()["type"] == "final"
        translation = viewer.receive_json()
        result = combined.receive_json()
    assert translation["type"] == "translation" and translation["translation_error"] is True
    assert translation["translated_text"] == ""
    assert result["type"] == "result" and result["translation_error"] is True


def test_successful_translation_has_no_error_flag(ws_env):
    client, _, _ = ws_env
    with client.websocket_connect(f"{URL}?session=44444444-ok&fmt=pcm16&role=lecturer&progressive=1") as lecturer:
        say_one_sentence(lecturer)
        lecturer.receive_json()
        translation = lecturer.receive_json()
    assert translation["translated_text"] == "xin chào cả lớp" and "translation_error" not in translation


def test_unloaded_translation_model_raises_instead_of_empty_success():
    with pytest.raises(TranslationUnavailable):
        AiService().transcript_text("Xin chào", "vi", "en")


# --- Lỗi 9: quá tải phải báo giảng viên -----------------------------------------------------------
def test_overload_drop_notifies_lecturer(ws_env, monkeypatch):
    client, app, _ = ws_env
    monkeypatch.setattr(lt_router, "MAX_QUEUE", 1)
    monkeypatch.setattr(lt_router, "MERGE_MAX_S", 0.1)  # tắt gộp câu: kiểm tra nhánh vẫn phải bỏ câu
    gate = __import__("threading").Event()

    class SlowEngine(FakeEngine):
        def transcribe(self, audio, language=None):
            gate.wait(5)
            return SpeechResult(text="hello everyone welcome to the class", language="en", language_prob=0.99,
                                no_speech_prob=0.01, avg_logprob=-0.2, duration=1.0)

    app.state.speech_engine = SlowEngine()
    try:
        with client.websocket_connect(f"{URL}?session=55555555-ovl&role=lecturer&fmt=pcm16&progressive=1") as lecturer:
            for _ in range(4):  # câu 1 chiếm worker, câu 2 nằm hàng đợi (1 chỗ), câu 3-4 đẩy câu cũ ra
                say_one_sentence(lecturer)
            notice = lecturer.receive_json()
            assert notice["type"] == "overload" and notice["dropped"] >= 1
            gate.set()
    finally:
        gate.set()
    assert app.state.live_rooms.audio_queue_dropped_total >= 1


# --- Lỗi 7: độ dài câu mặc định ------------------------------------------------------------------
# Theo tài liệu C1SE.38 (Bảng 107 trang 126): "default maximum utterance 3.2 s". Câu dài hơn: STT_MAX_UTTERANCE_S.
def test_default_segment_length_matches_design_document(monkeypatch):
    monkeypatch.delenv("STT_MAX_UTTERANCE_S", raising=False)
    assert UtteranceSegmenter().max_utterance_s == 3.2


# --- Lỗi 10: Flask lỗi lúc đầu buổi -> phụ đề phải được ghi bù --------------------------------------
@pytest.fixture()
def persist_env(monkeypatch, make_sync, internal_flask):
    from contextlib import asynccontextmanager

    monkeypatch.setattr(lt_router.ai_service, "transcript_text", lambda text, src, tgt: "xin chào cả lớp")
    sync = make_sync()

    @asynccontextmanager
    async def lifespan(app):
        await sync.start()
        yield
        await sync.stop()

    app = FastAPI(lifespan=lifespan)
    app.include_router(lt_router.router)
    app.state.speech_engine = FakeEngine()
    app.state.live_rooms = RoomRegistry()
    app.state.flask_sync = sync
    with TestClient(app) as client:
        yield client, app, sync, internal_flask


def _say(client, room):
    with client.websocket_connect(f"{URL}?session={room}&role=lecturer&fmt=pcm16&progressive=1") as lecturer:
        say_one_sentence(lecturer)
        lecturer.receive_json()
        lecturer.receive_json()


def test_transcripts_spoken_while_flask_down_are_saved_after_recovery(persist_env, monkeypatch):
    client, app, sync, flask = persist_env
    room = sid("live-pending-room")
    monkeypatch.setattr("core.flask_sync.HYDRATE_RETRY_AFTER_S", 0.0)
    flask.network_down = True
    _say(client, room)
    client.portal.call(sync.flush)
    assert flask.writes() == []
    assert len(app.state.live_rooms.room(room).pending_persist) == 1

    flask.network_down = False
    flask.responses[("GET", "/transcripts")] = (200, {"status": "LIVE", "max_chunk_index": 7, "items": []})
    _say(client, room)
    client.portal.call(sync.flush)
    writes = [c["json"] for c in flask.writes()]
    # Cả câu lúc Flask sập lẫn câu sau đều được lưu, chunk_index cấp ngay sau số đã có (7), theo ĐÚNG thứ tự nói
    # (Flask/tóm tắt sắp phụ đề theo chunk_index): câu cũ (ghi bù) số nhỏ hơn câu mới.
    assert [w["chunk_index"] for w in writes] == [8, 9]
    assert writes[0]["start_seconds"] <= writes[1]["start_seconds"]
    assert not app.state.live_rooms.room(room).pending_persist


# === Đợt sửa sau review 451064f ====================================================================

# --- R1: câu tiếng Việt có "to", "do", "in", "a" bị nhận thành tiếng Anh --------------------------
@pytest.mark.parametrize("text", [
    "Con mèo to do em nuôi", "Do em in to quá", "Em làm bài tập to do list in Python",
    "Hàm này return a value to caller",
])
@pytest.mark.parametrize("whisper", ["vi", "en", None])
def test_vietnamese_with_english_like_words_stays_vietnamese(text, whisper):
    assert decide_language(text, whisper, 0.9) == "vi"


@pytest.mark.parametrize("text", [
    "Today Mr. Nguyễn will present the project", "Please send it to Mr. Trần before next week",
])
def test_english_with_vietnamese_names_still_english(text):
    assert decide_language(text, "vi", 0.9) == "en"


# --- R4: câu dính dấu chấm trước chữ hoa đơn / từ toàn hoa ----------------------------------------
@pytest.mark.parametrize("raw,expected", [
    ("Bước một.A là biến", "Bước một. A là biến"),
    ("Xong rồi.OK chưa", "Xong rồi. OK chưa"),
    ("That is done.I think so", "That is done. I think so"),
    ("Node.JS là framework", "Node.JS là framework"),
    ("Dùng ASP.NET core", "Dùng ASP.NET core"),
    ("Nước U.S.A", "Nước U.S.A"),
    ("Mở file config.JSON", "Mở file config.JSON"),
])
def test_sentence_split_single_capital_and_all_caps(raw, expected):
    assert clean_transcript_text(raw) == expected


# --- R7: ngưỡng mặc định của should_drop_filler khớp 0.01 ----------------------------------------
def test_should_drop_filler_default_threshold_keeps_quiet_greeting():
    assert not should_drop_filler("Xin chào", rms=0.015)
    assert should_drop_filler("Xin chào", rms=0.005)


# --- R3: chế độ chỉ STT (NLLB chưa nạp) không làm hỏng phụ đề gõ tay ------------------------------
def test_manual_caption_works_without_translation_model(ws_env):
    client, _, monkeypatch = ws_env

    def unavailable(text, src, tgt):
        raise TranslationUnavailable("Translation model is not loaded")

    monkeypatch.setattr(lt_router.ai_service, "transcript_text", unavailable)
    res = client.post(f"/api/v1/live-captions?session={sid('captions-only')}", json={"text": "Xin chào cả lớp"})
    assert res.status_code == 200, res.text
    assert res.json()["original_text"] == "Xin chào cả lớp" and res.json()["translated_text"] == ""


# --- R2: chunk_index lưu DB phải trùng segment_id hiển thị ----------------------------------------
def test_chunk_index_equals_segment_id_when_flask_healthy(persist_env):
    client, app, sync, flask = persist_env
    room = sid("live-chunk-equals-segment")
    flask.responses[("GET", "/transcripts")] = (200, {"status": "LIVE", "max_chunk_index": 3, "items": []})
    _say(client, room)
    res = client.post(f"/api/v1/live-captions?session={room}", json={"text": "Hello everyone"})
    assert res.status_code == 200, res.text
    _say(client, room)
    client.portal.call(sync.flush)
    writes = [c["json"] for c in flask.writes()]
    assert [w["chunk_index"] for w in writes] == [4, 5, 6]
    assert writes[1]["original_text"] == "Hello everyone"
    assert res.json()["segment_id"] == 5


def test_late_translation_of_pre_hydrate_segment_gets_fresh_index(persist_env):
    """Câu phát lúc Flask lỗi nhưng dịch xong sau khi hydrate: không được ghi bằng segment_id cũ (đụng số đã lưu)."""
    from modules.live_translate.router import _persist_transcript

    client, app, sync, flask = persist_env
    room_id = sid("live-late-translation")
    room = app.state.live_rooms.room(room_id)
    old_segment = room.next_segment_id()  # = 1, phát trước khi hydrate
    flask.responses[("GET", "/transcripts")] = (200, {"status": "LIVE", "max_chunk_index": 7, "items": []})
    client.portal.call(sync.hydrate_room, room, 50)
    assert room.hydrated and room.persist_floor == 8
    _persist_transcript(app.state, room, old_segment, "câu cũ", "vi", "en", "old",
                        audio_seconds=1.0, wall_end=1000.0, processing_ms=10)
    client.portal.call(sync.flush)
    assert [c["json"]["chunk_index"] for c in flask.writes()] == [8]
    assert room.seq == 8  # câu nói sau sẽ là 9, không trùng


# --- R5: phòng không gắn buổi học không xếp hàng ghi bù -------------------------------------------
def test_non_uuid_room_does_not_queue_pending_persist(persist_env):
    client, app, sync, flask = persist_env
    flask.network_down = True
    _say(client, "not-a-session")
    assert not app.state.live_rooms.room("not-a-session").pending_persist


# === Đợt sửa 3 mục còn mở sau review ================================================================

# --- O1: mọi phụ đề mang epoch của phòng; phòng mới (restart / dọn RAM) có epoch khác ------------------
def test_captions_and_history_carry_room_epoch(ws_env):
    client, app, _ = ws_env
    room_id = sid("live-epoch")
    with client.websocket_connect(f"{URL}?session={room_id}&role=lecturer&fmt=pcm16&progressive=1") as lecturer:
        say_one_sentence(lecturer)
        final, translation = lecturer.receive_json(), lecturer.receive_json()
    epoch = app.state.live_rooms.room(room_id).epoch
    assert final["epoch"] == translation["epoch"] == epoch
    with client.websocket_connect(f"{URL}?session={room_id}&role=viewer&progressive=1") as viewer:
        history = viewer.receive_json()
    assert history["type"] == "history" and history["epoch"] == epoch
    assert history["items"][0]["epoch"] == epoch
    assert RoomRegistry().room(room_id).epoch != epoch  # registry mới = ai-service khởi động lại


# --- O2: hàng đợi ghi bù tự thử lại, không cần câu nói mới -------------------------------------------
def test_pending_persist_retried_in_background_without_new_speech(persist_env, monkeypatch):
    import time as _time

    client, app, sync, flask = persist_env
    room_id = sid("live-retry-room")
    monkeypatch.setattr("core.flask_sync.HYDRATE_RETRY_AFTER_S", 0.0)
    monkeypatch.setattr(lt_router, "PERSIST_RETRY_MIN_S", 0.05)
    flask.network_down = True
    _say(client, room_id)
    room = app.state.live_rooms.room(room_id)
    assert len(room.pending_persist) == 1 and room.persist_retry is not None

    flask.network_down = False
    flask.responses[("GET", "/transcripts")] = (200, {"status": "LIVE", "max_chunk_index": 2, "items": []})
    deadline = _time.monotonic() + 5
    while room.pending_persist and _time.monotonic() < deadline:
        _time.sleep(0.05)
    client.portal.call(sync.flush)
    assert not room.pending_persist
    assert [c["json"]["chunk_index"] for c in flask.writes()] == [3]


def test_pending_persist_given_up_after_max_time(persist_env, monkeypatch):
    import time as _time

    client, app, sync, flask = persist_env
    room_id = sid("live-retry-giveup")
    monkeypatch.setattr("core.flask_sync.HYDRATE_RETRY_AFTER_S", 0.0)
    monkeypatch.setattr(lt_router, "PERSIST_RETRY_MIN_S", 0.05)
    monkeypatch.setattr(lt_router, "PERSIST_RETRY_MAX_S", 0.2)
    flask.network_down = True
    _say(client, room_id)
    room = app.state.live_rooms.room(room_id)
    deadline = _time.monotonic() + 5
    while not room.persist_retry.done() and _time.monotonic() < deadline:
        _time.sleep(0.05)
    assert room.persist_retry.done() and not room.pending_persist


# --- O3: không gửi chồng hai tin lên cùng một socket ----------------------------------------------------
def test_sends_to_one_socket_are_serialized():
    import asyncio

    class SlowSocket:
        def __init__(self):
            self.active = 0
            self.max_active = 0
            self.sent = []

        async def send_json(self, message):
            self.active += 1
            self.max_active = max(self.max_active, self.active)
            await asyncio.sleep(0.01)
            self.sent.append(message)
            self.active -= 1

    async def scenario():
        rooms = RoomRegistry()
        ws = SlowSocket()
        rooms.join("s", ws, progressive=True)
        await asyncio.gather(
            rooms.publish_final("s", {"type": "final", "segment_id": 1}),
            rooms.send_to("s", ws, {"type": "overload", "dropped": 1}),
            rooms.send_to("s", ws, {"type": "pong"}, strict=True),
            rooms.publish_translation("s", {"type": "translation", "segment_id": 1}, {"type": "result", "segment_id": 1}),
        )
        return ws

    ws = asyncio.run(scenario())
    assert len(ws.sent) == 4 and ws.max_active == 1
