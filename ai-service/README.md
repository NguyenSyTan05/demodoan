# ClassBridge AI service (FastAPI, cổng 8000)

Bản sao của `FinalNCKH/be`, bổ sung **phòng theo phiên học** và **bộ STT mới**. Bản gốc không bị sửa.

## Chạy
```
cd finalDemo/ai-service
python -m uvicorn main:app --host 0.0.0.0 --port 8000
python -m pytest -q                              # mặc định enforce
$env:AI_AUTH_MODE="off"; python -m pytest -q    # chạy lại ở chế độ off
```
Lần đầu cần có model Whisper small (Systran) và NLLB-200 trong cache Hugging Face.

## Phiên học (`?session=<session_id của Flask>`)
Mọi endpoint nhận `?session=`; không truyền thì dùng phòng mặc định chung (hành vi cũ — chỉ còn với
`AI_AUTH_MODE=off` và WebSocket; REST theo phòng ở `enforce` trả 422).
Kho câu hỏi, câu trả lời, slide và WebSocket Q&A được tách theo phiên (`core/session_scope.py`).
`session` sai định dạng (`^[A-Za-z0-9_-]{1,64}$`) bị từ chối (REST 422, WebSocket đóng 1008).

## Xác thực REST và WebSocket (`core/auth.py`)
| Biến môi trường | Mặc định | Ý nghĩa |
|---|---|---|
| `AI_AUTH_MODE` | `enforce` | `enforce`: bắt buộc JWT; `off`: bỏ qua mọi kiểm tra (chỉ dev/test, log cảnh báo khi khởi động) |
| `SECRET_KEY` | — | trùng `SECRET_KEY` của Flask, ≥ 32 ký tự khi `enforce` (thiếu/ngắn → không khởi động) |
| `FLASK_API_URL` | `http://127.0.0.1:5000` | Flask để hỏi quyền vào phòng |
| `AI_ALLOWED_ORIGINS` | `http://localhost:4000,http://127.0.0.1:4000` | CORS, phân tách bằng dấu phẩy |

ai-service không tự đọc file `.env`; đặt biến trong shell (xem `.env.example`).

- Header `Authorization: Bearer <token Flask>`. Token kiểm cục bộ bằng PyJWT: HS256, bắt buộc `exp`,
  `type == "access"`, `role` ∈ admin/giang_vien/sinh_vien. Sai → 401.
- Quyền vào phòng: `GET {FLASK_API_URL}/auth/sessions/<session>/access` một lần cho mỗi (token, phiên),
  nhớ 5 phút (từ chối/không có phiên nhớ 30 giây, không quá hạn token). Flask lỗi/không trả lời → 503.
- Ở `enforce`, route theo phòng mà không có `?session=` → 422.

| Route | Quyền |
|---|---|
| `POST /api/v1/questions` | sinh viên hoặc giảng viên của phiên |
| `GET /api/v1/questions`, `GET /api/v1/answers`, `GET /api/v1/slides/engagement\|file\|state` | mọi thành viên phiên (lecturer/student/admin) |
| `DELETE /api/v1/questions/{id}`, `POST /api/v1/answers`, `DELETE /api/v1/answers/{id}`, `POST /api/v1/slides/file`, `POST /api/v1/slides/event` | chỉ giảng viên của phiên |
| `POST /api/v1/translate`, `POST /api/v1/questions/aggregate` | token hợp lệ bất kỳ (không kiểm phòng) |
| `/healthz` | không kiểm tra |
| `WS /api/v1/ws/qa`, `/ws/slides`, `/ws/live-translate` | token + là thành viên phiên (xem bên dưới) |

**WebSocket (enforce)**: trình duyệt không gắn được header, nên token JWT đi trong subprotocol:
`new WebSocket(url, ["classbridge.ws.v1", "classbridge.bearer.<jwt>"])` (frontend dùng `aiWebSocket()` ở `lib/ai.ts`).
Token **không** đặt trong URL. Server kiểm token và quyền phòng (Flask, có cache) **trước khi accept**; sai/thiếu thì đóng 1008.
`session` phải là UUID. Ở `live-translate`, vai trò giảng viên lấy từ quyền phòng: `?role=lecturer` chỉ là yêu cầu,
sinh viên hoặc admin khai `role=lecturer` bị đóng 1008, nên không đẩy được âm thanh hay tạo phụ đề giả.
Token chỉ được kiểm lúc kết nối; kết nối đang mở không bị ngắt khi token hết hạn (đóng tab/kết nối lại sẽ kiểm lại).
`AI_AUTH_MODE=off` giữ hành vi cũ không kiểm gì.

## Module từ nhánh nhóm (Đợt 4 gộp)
| Module | Nội dung |
|---|---|
| `modules/summary/` | Tóm tắt bài học (luật hoặc LLM `SUMMARY_LLM_*`), ghi chú sinh viên; lưu vào DB qua Flask (`lesson_summaries`, `lesson_summary_versions`, `student_notes`), file JSON theo phiên chỉ là bộ đệm. Xem lại được sau khi phiên kết thúc (`allow_closed`) |
| `modules/rag_chatbot/` | Chatbot hỏi đáp theo nội dung buổi học (RAG); Qdrant tuỳ chọn (`QDRANT_URL`); guardrail, PII masker, governor (ngân sách token, `AI_KILL_SWITCH`) |
| `modules/room_media.py`, `modules/qa/reply_events.py`, `modules/qa/room_audio.py` | WebSocket báo trả lời, âm thanh phòng, signaling presenter; cùng cơ chế token qua subprotocol |
| `core/batcher.py` | Gom lô khi encode câu hỏi; `/api/v1/metrics` (cần token) đọc số liệu governor và STT trực tiếp |
| `core/flask_proxy.py` | Proxy Flask qua ai-service, **mặc định tắt** (`AI_FLASK_PROXY=1`) |
| `POST /api/v1/transcribe`, `POST /api/v1/live-captions` | Phiên âm bản ghi ngắn cho ghi chú; giảng viên đẩy phụ đề thủ công |

`allow_closed`: `require_room_access(..., allow_closed=True)` gọi Flask `GET /auth/sessions/<id>/access?allow_closed=1`;
thành viên của phiên đã kết thúc vẫn được vào (dùng cho tóm tắt, chatbot). Các route khác vẫn trả 403 `session_closed`.

## Lưu bền qua Flask (`core/flask_sync.py`)
RAM vẫn phục vụ realtime; câu hỏi, câu trả lời, phụ đề (+ bản dịch), tóm tắt bài học (+ mỗi lần lưu là một phiên bản)
và ghi chú của sinh viên còn được ghi nền vào PostgreSQL **qua Flask**
(`/internal/...` trong `backend/routes/internal_sync.py`). ai-service không có `DATABASE_URL`.
- Xác thực: ai-service tự ký JWT 5 phút bằng `SECRET_KEY` (`role="service"`, `type="internal"`); Flask chỉ nhận token này ở `/internal`
  và từ chối nó ở mọi route khác; token người dùng bị 403 ở `/internal`. Không có bí mật mới.
- Ghi nền: hàng đợi 1000 thao tác, một worker gửi theo thứ tự, thử lại tối đa 3 lần (lỗi mạng/5xx), bỏ khi 4xx hoặc hàng đợi đầy
  (có log). Flask lỗi không làm hỏng REST/WebSocket. Idempotent: gửi lại không tạo bản trùng.
- Nạp lại: lần đầu một phòng được truy cập sau khi khởi động, kéo câu hỏi/trả lời (`GET /internal/sessions/<id>/qa`) và
  `seq` + 50 dòng phụ đề gần nhất (`.../transcripts`) từ Flask. Flask lỗi -> dùng RAM trống, 30 giây sau thử lại.
  Tóm tắt và ghi chú: lần đầu mở sau khởi động, nếu máy không có bản cục bộ thì nạp `GET /internal/sessions/<id>/summary`.
- Tóm tắt: `PUT .../summary` cập nhật một hàng AI trong `lesson_summaries` (không đụng hàng "trọng tâm" giảng viên nhập tay,
  `model_name='lecturer-focus'`) và thêm một hàng `lesson_summary_versions` (số phiên bản do DB cấp).
- Ghi chú: `PUT/DELETE .../notes/<note_id>` vào `student_notes`; ghi chú của giảng viên chỉ ở ai-service (bảng cần `student_id`).
- `AI_PERSIST_MODE=off` tắt hẳn (test mặc định tắt). Thiếu/ngắn `SECRET_KEY` -> tự tắt kèm cảnh báo.
- Chỉ lưu khi `session` là UUID; câu hỏi của giảng viên/quản trị chỉ ở RAM (bảng `questions` cần `student_session_id`).
- Phụ đề: chỉ giảng viên của phiên (đã xác thực WebSocket) mới tạo được phụ đề để ghi; Flask chỉ nhận khi phiên tồn tại và chưa ENDED/CANCELLED.
- Chưa lưu: sự kiện chuyển slide (lượt sau).

## Dịch trực tiếp: `WS /api/v1/ws/live-translate`
| Tham số | Ý nghĩa |
|---|---|
| `session` | phòng |
| `role=lecturer` | gửi âm thanh (mặc định `viewer` khi có `session`) |
| `fmt=pcm32\|pcm16\|webm` | PCM float32/int16 16 kHz (nên dùng, qua AudioWorklet) hoặc WebM của MediaRecorder (cũ) |
| `lang=auto\|vi\|en` | ép ngôn ngữ để bỏ bước nhận diện ngôn ngữ (nhanh hơn) |
| `progressive=1` | `final` (lời gốc) gửi ngay, `translation` gửi sau; mặc định một tin gộp `result` |

Điều khiển từ giảng viên: `{"action":"set_language","language":"vi"}`, `{"action":"end"}`, `{"action":"ping"}`.
Người vào muộn (progressive) nhận `{"type":"history","items":[...]}` (50 dòng gần nhất).

## STT (`modules/live_translate`)
- `speech_engine.py`: `WhisperEngine` (faster-whisper). Chọn GPU bằng ctranslate2 và chạy thử thật; thiếu
  cuBLAS/cuDNN thì tự dùng CPU int8. Dùng model fine-tuned: đặt `WHISPER_MODEL_PATH=<thư mục CT2 có model.bin>`.
- STT có một slot xử lý chung giữa các phòng, chờ bất đồng bộ để không làm nghẽn thread pool. Slot này giữ tính ổn định; model vẫn nhận dạng tuần tự, hàng chờ tổng chưa được stress-test nhiều phòng.
- `segmenter.py`: cắt câu theo khoảng lặng (ý tưởng từ tan-main), không gối đoạn nên không lặp từ.
- `text_filters.py`: làm sạch và lọc ảo giác. Câu ngắn ("yes", "thank you"...) chỉ bị chặn khi độ tin cậy thấp.
- Đánh giá model, lần fine-tune vòng 10 bị loại theo WER và các lần thử code ngày 02/12/2026: [báo cáo STT](../docs/STT_DANH_GIA_2026-12-02.md).

## Nguồn gốc (theo CLAUDE.md)
- Có sẵn: faster-whisper, NLLB-200, FastAPI; ý tưởng cắt câu theo ồn nền và bộ lọc ký tự lạ từ tan-main.
- Do nhóm điều chỉnh: phòng theo phiên, giao thức progressive, chọn thiết bị có kiểm tra thật, không gối đoạn.
- Đã đo WER/độ trễ trên tập đọc công khai và câu học thuật tổng hợp; **chưa có bằng chứng** về độ chính xác, tải đồng thời hoặc p95 đầu-cuối trên giọng lớp học thật. Ngưỡng RMS của segmenter chưa hiệu chỉnh bằng ghi âm giảng viên.

## Giới hạn đã biết
- Quyền phòng được nhớ tối đa 10 giây (`CACHE_TTL_S`): token bị thu hồi / sinh viên bị gỡ khỏi lớp vẫn còn quyền đến khi hết hạn cache.
- Kho dữ liệu là in-memory (nguồn phục vụ realtime); bản lưu bền nằm trong DB qua Flask, nạp lại khi phòng được truy cập lần đầu. Slide-event vẫn chỉ ở RAM.
- Lần kiểm tra 02/12/2026 đã chạy được STT trên RTX 3050 (`cuda/int8_float16`). Máy khác vẫn cần cuBLAS/cuDNN phù hợp hoặc dùng CPU.
