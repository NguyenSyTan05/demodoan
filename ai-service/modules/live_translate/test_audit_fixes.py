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
    forced_language_mismatch,
    remove_repeated_phrases,
    should_drop_filler,
    verify_and_clean_stt,
)
from modules.live_translate.tools.ai_service import AiService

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
    with pytest.raises(RuntimeError):
        AiService().transcript_text("Xin chào", "vi", "en")


# --- Lỗi 9: quá tải phải báo giảng viên -----------------------------------------------------------
def test_overload_drop_notifies_lecturer(ws_env, monkeypatch):
    client, app, _ = ws_env
    monkeypatch.setattr(lt_router, "MAX_QUEUE", 1)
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


# --- Lỗi 7: cắt câu quá ngắn ----------------------------------------------------------------------
def test_default_segment_length_allows_longer_sentences(monkeypatch):
    monkeypatch.delenv("STT_MAX_UTTERANCE_S", raising=False)
    assert UtteranceSegmenter().max_utterance_s == 4.5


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
