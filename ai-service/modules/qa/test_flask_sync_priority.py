"""Ưu tiên Q&A hơn phụ đề trong hàng đợi ghi nền của core/flask_sync.py (M4)."""

from __future__ import annotations

import asyncio

from conftest import _real_httpx
from modules.qa.test_persistence import ROOM


def _kinds(flask):
    out = []
    for c in flask.writes():
        out.append("transcript" if c["path"].endswith("/transcripts") else c["method"] + ":" + c["path"].rsplit("/", 1)[-1])
    return out


def test_question_overtakes_pending_transcripts_when_flask_is_slow(make_sync, internal_flask):
    async def scenario():
        async def slow(request):
            await asyncio.sleep(0.005)
            return internal_flask.handler(request)

        sync = make_sync()
        sync.transport = _real_httpx.MockTransport(slow)
        sync.transcript_queue_size = 600
        await sync.start()
        for i in range(500):
            sync.save_transcript(ROOM, {"chunk_index": i})
        await asyncio.sleep(0.05)  # worker đã gửi vài phụ đề đầu
        assert sync.save_question(ROOM, "q1", "t", "ts", "e", "student") is True
        await sync.flush(timeout=30)
        await sync.stop()

    asyncio.run(scenario())
    kinds = _kinds(internal_flask)
    pos = kinds.index("POST:questions")
    assert pos < 40 and kinds.count("transcript") == 500  # q đi ngay sau phụ đề đang gửi dở, không đợi ~500


def test_full_transcript_queue_drops_subtitles_not_qa(make_sync, internal_flask):
    async def scenario():
        sync = make_sync(queue_size=10, transcript_queue_size=5)
        await sync.start()
        sync._worker.cancel()  # giữ worker đứng để quan sát hàng đợi
        try:
            await sync._worker
        except asyncio.CancelledError:
            pass
        results = [sync.save_transcript(ROOM, {"chunk_index": i}) for i in range(20)]
        qa = [sync.save_question(ROOM, f"q{i}", "t", "ts", "e", "student") for i in range(10)]
        extra = sync.save_question(ROOM, "q-over", "t", "ts", "e", "student")
        return sync, results, qa, extra

    sync, results, qa, extra = asyncio.run(scenario())
    assert all(results) and all(qa)  # phụ đề mới luôn được nhận (bỏ cái cũ nhất)
    assert sync._tqueue.qsize() == 5 and [o.json["chunk_index"] for o in list(sync._tqueue._queue)] == [15, 16, 17, 18, 19]
    assert sync.dropped == 15 + 1 and extra is False  # chỉ khi chính Q&A đầy mới bỏ Q&A
    assert sync._queue.qsize() == 10


def test_question_always_reaches_flask_before_its_answer(make_sync, internal_flask):
    async def scenario():
        sync = make_sync()
        await sync.start()
        for i in range(30):
            sync.save_transcript(ROOM, {"chunk_index": i})
            sync.save_question(ROOM, f"q{i}", "t", "ts", "e", "student")
            sync.save_answer(ROOM, f"q{i}", "r", 1, "a")
            sync.delete_question(ROOM, f"q{i}")
        await sync.flush(timeout=30)
        await sync.stop()

    asyncio.run(scenario())
    for i in range(30):
        post = next(n for n, c in enumerate(internal_flask.writes()) if c["method"] == "POST" and (c["json"] or {}).get("client_id") == f"q{i}")
        put = next(n for n, c in enumerate(internal_flask.writes()) if c["method"] == "PUT" and c["path"].endswith(f"/answers/q{i}"))
        dele = next(n for n, c in enumerate(internal_flask.writes()) if c["method"] == "DELETE" and c["path"].endswith(f"/questions/q{i}"))
        assert post < put and post < dele


def test_transcript_5xx_sent_at_most_twice_qa_three_times(make_sync, internal_flask):
    internal_flask.responses[("POST", "/transcripts")] = (503, {"code": "x"})
    internal_flask.responses[("POST", "/questions")] = (503, {"code": "x"})

    async def scenario():
        sync = make_sync()
        await sync.start()
        sync.save_transcript(ROOM, {"chunk_index": 1})
        sync.save_question(ROOM, "q", "t", "ts", "e", "student")
        await sync.flush()
        await sync.stop()
        return sync

    sync = asyncio.run(scenario())
    kinds = _kinds(internal_flask)
    assert kinds.count("transcript") == 2 and kinds.count("POST:questions") == 3
    assert sync.failed == 2 and sync.sent == 0


def test_stop_drains_qa_before_transcripts(make_sync, internal_flask):
    async def scenario():
        async def slow(request):
            await asyncio.sleep(0.05)
            return internal_flask.handler(request)

        sync = make_sync()
        sync.transport = _real_httpx.MockTransport(slow)
        await sync.start()
        for i in range(20):
            sync.save_transcript(ROOM, {"chunk_index": i})
        await asyncio.sleep(0.01)  # phụ đề đầu đang gửi
        for i in range(3):
            sync.save_question(ROOM, f"q{i}", "t", "ts", "e", "student")
        await sync.stop(drain_timeout=0.5)  # không đủ thời gian xả hết 20 phụ đề

    asyncio.run(scenario())
    kinds = _kinds(internal_flask)
    assert kinds.count("POST:questions") == 3 and kinds.count("transcript") < 20
