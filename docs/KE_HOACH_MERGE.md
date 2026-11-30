# Kế hoạch gộp 3 nhánh của team vào finalDemo

Thuộc `docs/KE_HOACH.md` (Phát sinh). Cùng quy ước tích: xong việc (code + test/build pass) thì đổi `- [ ]` thành `- [x]` kèm ngày và mã commit. Việc bị bỏ thì `~~gạch~~` kèm lý do.

Cập nhật lần cuối: 2026-11-30

## Nguồn và nguyên tắc
- Nguồn: `D:\NCKH_DEmmm\DemoMidTerm-diem`, `DemoMidTerm-myduyen`, `DemoMidTerm-tanDepZai` (không có git, mỗi thư mục khoảng 260–300 file khác finalDemo, phần lớn là giao diện).
- Đích: `finalDemo` (nền). Làm trên nhánh git riêng `merge-team`, mỗi đợt một commit, không push khi chưa được yêu cầu.
- **Lấy hết tính năng và giao diện của team**, nhưng chia thành đợt nhỏ. Mỗi đợt phải qua cổng kiểm tra rồi mới sang đợt sau.
- Với mỗi file có ở nhiều nguồn: so ba bản (`diem`, `myduyen`, `tanDepZai`) trước khi chọn; ghi lại bản đã chọn và lý do ở cuối đợt.
- **Phải giữ của finalDemo** (không để bị ghi đè):
  - Q&A: giảng viên thấy tên, sinh viên ẩn danh, câu hỏi đại diện hiện "ID: ẩn danh" (`question-authors`, `/api/v1/questions/authors`). Fork `diem`/`myduyen` thay `cauhoi.tsx` bằng `LecturerQnaWorkspace`/`LecturerQuestionWorkspace`, cần kiểm tra ẩn danh còn nguyên.
  - STT: `speech_engine.py`, `segmenter.py`, `text_filters.py`, `audio_utils.py`, `live_translate/router.py` (commit 131006e). Chỉ lấy thêm phần mới nếu không làm mất các bản sửa này.
  - Lưu bền Q&A/phụ đề qua Flask `/internal` (a5214d0), `deploy/` waitress + Cloudflare (e441cbf), `docs/KE_HOACH*.md`, `CLAUDE.md`.
  - Thay đổi chưa commit của thành viên ở `frontend/src/app/room/page.tsx`: không ghi đè khi chưa hỏi.
- **Không lấy nguyên trạng** các phần có lỗi đã biết (xem từng đợt).
- Không chạy lệnh ghi vào DB Neon dùng chung khi chưa hỏi. Migration mới chỉ tạo file; áp lên DB phải hỏi người dùng.

## Lỗi đã biết ở nguồn (phải xử lý khi gộp)
- `backend/routes/password_reset.py` (cả 3 nguồn): chỉ 4 lựa chọn mà cho thử 5 lần → chiếm được tài khoản; mã chờ nằm trong RAM. Sửa trước khi đưa vào.
- WebSocket `live-translate` vẫn tin `?role=lecturer` (cả 3 nguồn); `slides` WS chưa xác thực. Chỉ `qa`/`room` ở `diem` có xác thực.
- `diem`: router `summary` và `rag_chatbot` chưa `include_router` trong `ai-service/main.py` (endpoint trả 404). `tanDepZai` có `include_router(rag_chatbot_router)`.
- Migration: `myduyen` có 001–007, 009, **thiếu 008**; các bảng `chatbot_*`, `session_chats`, `lesson_summaries*`, `class_roster_*` chỉ có trong `db.sql`. `diem`, `tanDepZai` không có thư mục migrations.
- `tanDepZai`: `CACHE_TTL_S` auth 300 s (diem 10 s); NLLB lỗi chỉ cảnh báo; `speech_engine.py` có vẻ là bản cũ chưa sửa.
- `schema_features.py` truy vấn `information_schema` mỗi request và che lỗi thiếu migration.

---

## Đợt 0 — Chuẩn bị ✅
- [x] Commit `docs/KE_HOACH.md`, `docs/KE_HOACH_ADMIN.md`, `docs/KE_HOACH_MERGE.md`, `CLAUDE.md` (không gồm `room/page.tsx`) (2026-11-30, 700a959)
- [x] Tạo nhánh `merge-team` từ `master` (2026-11-30, 700a959)
- [x] Ghi lại baseline (2026-11-30): backend 348 passed; ai-service 323 passed + 2 xfailed (`AI_AUTH_MODE=off`, Python hệ thống 3.11 vì `.venv` của ai-service đang trống, mất ~10 phút); frontend `npm run build` thành công
- [x] Làm bảng so sánh ba nguồn, lưu ở `docs/merge_notes.md` (2026-11-30)
- [x] Cổng: baseline xanh, nhánh sẵn sàng (2026-11-30)

## Đợt 1 — Bảo mật nền (làm trước mọi tính năng)
- [ ] Viết lại `password_reset.py`: không trả đáp án đúng cho người chưa xác thực, giới hạn thử ≤ số đáp án sai, lưu challenge vào DB hoặc có TTL, rate-limit không dựa vào IP chung; thêm test brute-force (myduyen chưa có)
- [ ] Lấy cơ chế xác thực WebSocket của `diem` (`core/auth.py`, `test_websocket_auth.py`, subprotocol `classbridge.*`) cho `qa`, `room_media`
- [ ] `live-translate` và `slides` WS: xác thực bằng token và quyền phòng, vai trò không lấy từ `?role=` (KE_HOACH mục 1.1)
- [ ] Chốt `CACHE_TTL_S` (đề xuất 10 s)
- [ ] Cổng: test WS (không token bị đóng 1008; sinh viên gửi `role=lecturer` chỉ là người xem), pytest ai-service pass ở `enforce` và `off`; test brute-force reset mật khẩu pass

## Đợt 2 — Schema và migration
- [ ] Lấy migration `myduyen` 006, 007, 009
- [ ] Viết **008** cho các bảng chỉ có trong `db.sql` (chatbot, `session_chats`, `lesson_summaries*`, `class_roster_*`); cập nhật `db.sql` cho khớp
- [ ] Lấy `schema_features.py`, sửa để báo rõ khi thiếu migration thay vì che lỗi, cache cả kết quả False có hạn
- [ ] Hỏi người dùng trước khi áp migration lên Neon
- [ ] Cổng: tạo DB trống từ `db.sql` và từ chuỗi migration cho kết quả schema giống nhau; backend test pass

## Đợt 3 — Backend Flask: route và dịch vụ mới
- [ ] Thời khóa biểu: `timetable_service.py`, `timetable_conflicts.py`, `routes/giangvien/classes/timetable.py`, `lichhoc.py`
- [ ] Danh sách lớp: `classes/roster.py`; `session_expiry.py`
- [ ] Thông báo, tìm kiếm: `notifications.py`, `search.py`, `user_lookup.py`
- [ ] Tài liệu, ghi chú, học tập: `lesson_materials.py`, `lesson_notes.py`, `lecture_file_text.py`, `student_learning.py`
- [ ] Chatbot và chat môn: `chatbot.py`, `chatbot_service.py`, `course_chat.py`, `chat_reply_events.py`
- [ ] Quên mật khẩu (bản đã sửa ở Đợt 1)
- [ ] Hợp nhất `internal_sync.py`, `config.py`, `verification_service.py`, `routes/__init__.py`, `app.py` (CORS động, `/health`, `/ready` của tanDepZai) mà vẫn giữ `question-authors`
- [ ] Mỗi route mới có `jwt_required` và kiểm tra vai trò (xác nhận bằng test)
- [ ] Lấy test backend của `myduyen` (class detail/edit, timetable, registration, jwt expiry, student QA, session summaries…), sửa cho khớp
- [ ] Cổng: `cd backend; python -m pytest tests` pass toàn bộ; test `question-authors` của finalDemo vẫn pass

## Đợt 4 — ai-service
- [ ] Hạ tầng: `core/batcher.py`, `governor.py`, `guardrails.py`, `pii_masker.py`, `pg_stores.py`, `stt_main.py`, `lifespan.py` (NLLB lỗi phải dừng hoặc báo rõ, không im lặng)
- [ ] Q&A: `reply_events.py`, `room_audio.py`, `room_media.py`; hợp nhất `qa/router.py`, `qa_broadcast.py`, `schema.py`, `flask_sync.py` **giữ** `question_authors` và `/api/v1/questions/authors`
- [ ] `modules/summary/` và `modules/rag_chatbot/`: đăng ký router trong `main.py`; kiểm tra phụ thuộc Qdrant, ghi vào `requirements.txt` và `.env.example`
- [ ] `slides/pdf_extractor.py`, `translate/*`, `question_clustering/*`
- [ ] `live_translate/*`: so từng dòng; giữ bản sửa STT của finalDemo, chỉ thêm phần mới không phá chúng (`ai_service.py`, `tools/`)
- [ ] Lấy test ai-service của các nguồn (nếu mới hơn)
- [ ] Cổng: `cd ai-service; pytest` pass ở `AI_AUTH_MODE=enforce` và `off`; `test_stt_engine.py`, `test_text_filters.py` vẫn pass; `GET /docs` thấy endpoint `summaries` và `chatbot`

## Đợt 5 — Frontend nền
- [ ] `package.json` (gộp phụ thuộc: QR scanner, OCR…), `eslint.config.mjs`, `globals.css`, `app/layout.tsx`
- [ ] `lib/ai.ts` (gửi JWT khi mở WebSocket, khớp Đợt 1), `services/*` (gồm `api.js`)
- [ ] Component dùng chung: `HeaderSearch`, `NotificationBell`, `RoomDrawer`, `components/chatbot/*`, `components/learning/*`
- [ ] Cổng: `npm run lint` và `npm run build` pass

## Đợt 6 — Frontend: đăng nhập, đăng ký, admin
- [ ] `login`, `register`, `forgot-password`
- [ ] `app/admin/*` và `page/admin/*`; giữ chỗ cho `docs/KE_HOACH_ADMIN.md` (nút đổi vai trò) và so với bản `account.tsx` của tanDepZai
- [ ] Cổng: build pass; thử tay đăng nhập từng vai trò và vào đúng trang

## Đợt 7 — Frontend giảng viên
- [ ] `app/giangvien/*`: dashboard, classes, lichhoc, qna, question, clusters, summary, lesson-summaries, sessions, profile, settings, answers
- [ ] `page/giangvien/*`: sidebar, ClassRosterManager, chitiet, SessionToolsPage, LecturerInbox
- [ ] `app/dashboard/teacher`: **giữ hiển thị "Người hỏi: <tên>"**
- [ ] Cổng: build pass; thử tay tạo lớp, thời khóa biểu, bắt đầu phiên; dashboard giảng viên vẫn hiện tên người hỏi

## Đợt 8 — Frontend sinh viên và phòng học
- [ ] `app/sinhvien/*`: chat, keywords, materials, schedule, my-class, tai-lieu, classroom/[sessionId]
- [ ] `page/sinhvien/*` (kể cả `useStudentSession.ts`)
- [ ] `app/room/*`: `LecturerClassroomView`, `LiveClassroomView`, `LecturerQuickPoll`, `useRoomMedia`, `classroomLogic`; `components/room/*` (QAToast, Message, Transcript, SlideViewer)
- [ ] `room/page.tsx`: hỏi người dùng về thay đổi chưa commit trước khi gộp
- [ ] Cổng: build pass; thử tay: sinh viên gửi câu hỏi ẩn danh; câu hỏi đại diện hiện "ID: ẩn danh"; phụ đề chạy; danh sách người tham gia có tên và avatar

## Đợt 9 — Hạ tầng và tài liệu
- [ ] `.github/workflows/ci.yml` (sửa để chạy pytest backend và ai-service), `playwright.yml` (sửa thư mục `npm ci`), `.gitleaks.toml` (mở rộng ngoài chuỗi Postgres)
- [ ] `deploy/vps/` (Caddy, Dockerfile, compose), `docker-compose.yml`, `.dockerignore`, `e2e/`, `playwright.config.ts`
- [ ] `ai-service/README_STT.md`, các báo cáo `1_/2_/3_BAOCAO_*.md` (xem lại cho đúng sự thật), README (xóa mật khẩu test, KE_HOACH mục 1.3)
- [ ] Không lấy `trained_models/` nặng nếu không cần (kiểm tra kích thước, dùng `WHISPER_HF_REPO`)
- [ ] Cổng: CI chạy xanh trên nhánh `merge-team`

## Đợt 10 — Kiểm thử tổng và review
- [ ] Chạy toàn bộ: pytest backend, pytest ai-service (enforce + off), `npm run lint`, `npm run build`
- [ ] Chạy 3 dịch vụ cùng lúc, đi hết luồng: đăng ký → admin gán vai trò → giảng viên tạo lớp và phiên → sinh viên vào → nói và có phụ đề → hỏi đáp ẩn danh → kết thúc phiên
- [ ] Agent review (đọc-only) trên diff theo từng đợt: phân quyền, SQL, secret, hợp đồng API
- [ ] Cập nhật `docs/KE_HOACH.md` (tích các mục đã được phủ: 1.1, 1.3, 2, 3.2, 3.3, 4 nếu đã xong) và `CLAUDE.md`
- [ ] Cổng: mọi mục trên pass; người dùng đồng ý trước khi merge vào `master` và push

---

## Nhật ký đợt (ghi lại khi làm)
_(Mỗi đợt xong: ngày, commit, file chọn từ nguồn nào, vấn đề phát sinh.)_
