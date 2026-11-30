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
- [x] Viết lại `password_reset.py`: mã 6 chữ số chỉ gửi qua email (API không trả mã hay đáp án), tối đa 5 lần thử, dùng một lần, TTL 10 phút, giới hạn theo email chứ không chỉ IP, trả lời giống nhau dù email có tồn tại hay không; 30 test gồm brute-force. Challenge nằm trong RAM của một tiến trình (restart phải xin mã lại) (2026-11-30, 6c0e558; `routes/__init__.py` đăng ký ở cùng commit)
- [x] Xác thực WebSocket `qa` bằng subprotocol `classbridge.bearer.<jwt>` (`authenticate_ws` trong `core/auth.py`); `room_media`, `reply_events`, `room_audio` của `diem` có xác thực riêng cùng giao thức, đã được bộ quét `test_route_auth_coverage.py` xác nhận từ chối khi không token (2026-11-30, 5aa722f, 484f49d)
- [x] `live-translate` và `slides` WS: xác thực token + quyền phòng trước khi accept; vai trò giảng viên lấy từ quyền phòng, sinh viên/admin khai `?role=lecturer` bị đóng 1008; frontend gửi token qua `aiWebSocket()` (2026-11-30, 5aa722f)
- [x] Chốt `CACHE_TTL_S` = 10 s (2026-11-30, 5aa722f)
- [x] Cổng: test WS (không token bị đóng 1008; sinh viên gửi `role=lecturer` bị đóng, không đẩy được âm thanh; giảng viên lớp khác bị từ chối), pytest ai-service pass ở `enforce` (385 pass, 2 xfail) và `off` (339 pass, 57 skip vì test enforce-only, 2 xfail; 1 test thời gian `test_submitting_thousands_of_ops_is_instant_and_bounded` fail khi máy đang tải nặng và pass khi chạy riêng); test brute-force reset mật khẩu pass (2026-11-30)

## Đợt 2 — Schema và migration
- [x] Lấy migration `myduyen` 006, 007, 009 (2026-11-30)
- [x] Viết **008** (`008_class_roster.sql`): `class_roster_fields`, `class_roster_students` — đây là migration bị thiếu. Chatbot, `session_chats`, `lesson_summaries*` đã có sẵn trong `db.sql` gốc nên không cần migration mới. `db.sql` lấy bản của `diem` (superset của ba nguồn) (2026-11-30)
- [x] Phát sinh: `db.sql` của finalDemo thiếu cột của migration 001 (`lecturers.lecturer_code`) và 002 (`audit_logs.actor_email/entity_name/session_id/status`) → DB tạo mới từ `db.sql` sẽ hỏng ghi nhật ký. Đã bổ sung vào `db.sql` (2026-11-30)
- [x] Lấy `schema_features.py` và viết lại: dùng inspector (chạy cả SQLite), nhớ kết quả "không có" 30 giây, cảnh báo một lần kèm tên migration cần áp dụng, `missing_migrations()` (2026-11-30)
- [ ] Hỏi người dùng trước khi áp migration 006–009 lên Neon (DB `ep-patient-boat` mới có tới 005) — **chưa áp**
- [x] Cổng (2026-11-30): máy này không có PostgreSQL nên kiểm tĩnh bằng `backend/tests/test_schema_migrations.py` (số migration liên tục, migration idempotent, mọi bảng/cột/index của migration đều có trong `db.sql`); backend 402 test pass. Chưa thử thật trên PostgreSQL trống — nên làm khi có DB thử

## Đợt 3 — Backend Flask: route và dịch vụ mới
- [x] Thời khóa biểu: `timetable_service.py`, `timetable_conflicts.py`, `routes/giangvien/classes/timetable.py`, `lichhoc.py`
- [x] Danh sách lớp: `classes/roster.py`; `session_expiry.py`
- [x] Thông báo, tìm kiếm: `notifications.py`, `search.py`, `user_lookup.py`
- [x] Tài liệu, ghi chú, học tập: `lesson_materials.py`, `lesson_notes.py`, `lecture_file_text.py`, `student_learning.py`
- [x] Chatbot và chat môn: `chatbot.py`, `chatbot_service.py`, `course_chat.py`, `chat_reply_events.py`
- [x] Quên mật khẩu (bản đã sửa ở Đợt 1; `routes/__init__.py` đăng ký blueprint)
- [x] Hợp nhất `internal_sync.py`, `config.py`, `verification_service.py`, `routes/__init__.py`, `app.py` (CORS động, `/health`, `/ready` của tanDepZai) mà vẫn giữ `question-authors`
- [x] Mỗi route mới có `jwt_required` và kiểm tra vai trò — thêm `tests/test_route_auth_coverage.py` quét toàn bộ `url_map`, chỉ cho phép danh sách công khai có chủ đích; phát hiện và sửa `/auth/admin/logs` trả 503 thay vì 401 khi không có token
- [x] Lấy test backend (bản của `diem`, mới nhất, là superset của `myduyen`; giữ `test_password_reset.py` của mình) (class detail/edit, timetable, registration, jwt expiry, student QA, session summaries…), sửa cho khớp
- [x] Cổng: `cd backend; python -m pytest tests` → 633 passed; test `question-authors` vẫn pass

**Ghi chú Đợt 3**
- Nguồn: toàn bộ file backend lấy từ `diem` (superset của finalDemo ở backend); riêng `password_reset.py` và `schema_features.py` là bản của mình, `app.py` và `audit_service.py` thêm phần của `tanDepZai` (`/health`, `/ready`, CORS phụ, cắt `action` 100 ký tự).
- CORS phụ (`ALLOW_LAN_ORIGINS`, `ALLOW_CLOUD_PREVIEW_ORIGINS`) **mặc định tắt**; bản của nhóm bật LAN mặc định. Bật bằng `.env` khi cần thử bằng điện thoại.
- `internal_sync.py`: bản của `diem` có đổi hành vi vào phiên (`student_sessions` chèn `is_active=FALSE`, `DO NOTHING`, có `confirm`) — đi cùng frontend mới của họ; cần kiểm tra tay ở Đợt 8. Viết lại `_attach_group_members` thành bốn câu SQL tĩnh vì test dự án cấm f-string trong `text()`.
- Test của nhóm đã cập nhật cho khớp code: `test_class_detail` (thêm `quickQuestions`, 10 truy vấn), `test_internal_sync_adversarial` (thêm `question_group_members`, `answer_recipients`).
- `verification_service.py` dùng bản của nhóm (email tiếng Anh, có test `test_verification_delivery`); mã đặt lại mật khẩu 6 chữ số gửi qua `send_password_reset_email`.
- Cần cài thêm `pypdf` (đã vào `requirements.txt`); cấu hình AI tạo câu hỏi `SUMMARY_LLM_*` và `AI_SERVICE_URL` ở `backend/.env.example`.

## Đợt 4 — ai-service
- [x] Hạ tầng: `core/batcher.py`, `governor.py`, `guardrails.py`, `pii_masker.py`, `pg_stores.py`, `stt_main.py`, `lifespan.py` (NLLB lỗi phải dừng hoặc báo rõ, không im lặng)
- [x] Q&A: `reply_events.py`, `room_audio.py`, `room_media.py`; hợp nhất `qa/router.py`, `qa_broadcast.py`, `schema.py`, `flask_sync.py` **giữ** `question_authors` và `/api/v1/questions/authors`
- [x] `modules/summary/` và `modules/rag_chatbot/`: đăng ký router trong `main.py`; kiểm tra phụ thuộc Qdrant, ghi vào `requirements.txt` và `.env.example`
- [x] `slides/pdf_extractor.py`, `translate/*`, `question_clustering/*`
- [x] `live_translate/*`: so từng dòng; giữ bản sửa STT của finalDemo, chỉ thêm phần mới không phá chúng (`ai_service.py`, `tools/`)
- [x] Lấy test ai-service của các nguồn (qa: `diem`; thêm `test_route_auth_coverage.py`, test `allow_closed`)
- [x] Cổng (2026-11-30): ai-service `enforce` 385 pass, `off` 339 pass + 57 skip (một test thời gian chập chờn khi máy tải, pass khi chạy riêng); backend 645 pass; `GET /docs` có endpoint `summaries`, `chatbot` (bộ quét route `test_route_auth_coverage.py` thấy cả hai)

**Ghi chú Đợt 4**
- Module `summary` và `rag_chatbot` của `diem` chưa từng chạy được: gọi `require_room_access(..., allow_closed=True)` và `app.state.summary_stores` nhưng cả hai chưa tồn tại, router chưa đăng ký. Đã thêm `allow_closed` (Flask `GET /auth/sessions/<id>/access?allow_closed=1` và ai-service, có test), `SessionScoped(pass_key=True)`, `summary_stores`, batcher, RAG trong `core/lifespan.py`.
- NLLB lỗi: mặc định dừng khởi động; `AI_REQUIRE_NLLB=0` chạy chỉ STT và đặt `app.state.nllb_ready=False`.
- Cổng proxy Flask (`core/flask_proxy.py`) và CORS phụ mặc định TẮT (bản của nhóm bật sẵn); proxy không tin `X-Forwarded-For` của client trừ `AI_TRUST_PROXY_HEADERS=1`, không proxy `/internal/*`.
- `AI_STORAGE_BACKEND=postgres/hybrid` (pg_stores) cho ai-service nối thẳng DB — không khuyến nghị, mặc định `memory`.
- File STT của `diem` (engine, filters, ai_service) đã giống hệt finalDemo, không cần ghép.
- Cần cài lại phụ thuộc ai-service nếu thiếu (`pypdf`... xem `requirements.txt`).

## Đợt 5 — Frontend nền
- [x] `package.json` (thêm `jsqr`, `tesseract.js`), `eslint.config.mjs` (bản `tanDepZai`, tắt một số rule ồn), `globals.css`, `app/layout.tsx` — bỏ `maximumScale/userScalable` của nhóm vì chặn người dùng phóng to (2026-11-30)
- [x] `lib/ai.ts` (bản `diem` có tham số `session`, thêm `aiWsProtocols`; giữ `aiWebSocket` của Đợt 1), `lib/*` mới (class-join, language, ocr-image, search-pages, timetable-parser, guards, session), `services/*` (9 file mới + `auth.service.js`, `student.service.js`). Không lấy `ai.ts` của `tanDepZai` vì cứng địa chỉ một Cloudflare Tunnel cụ thể (2026-11-30)
- [x] Component dùng chung: `components/shell/*` (header, footer, layout, HeaderSearch, NotificationBell, site-shell), `components/chatbot/*`, `components/learning/*`, `components/room/RoomDrawer.tsx` (+ `page/chat.tsx` mà RoomDrawer cần) (2026-11-30)
- [x] Cổng: `tsc --noEmit` sạch, `npm run build` thành công, lint 0 lỗi sau Đợt 7 (2026-11-30). Trước đó còn 4 lỗi (28 trước đó) nằm trong `page/giangvien/dashboard/dashboard.tsx` (dấu `"` chưa escape; lỗi `prefer-const` ở `account.tsx` đã sửa ở Đợt 6) — file này được thay ở Đợt 7 nên sẽ xét lại ở đó; chưa thử trên trình duyệt

**Ghi chú Đợt 5**
- `RoomDrawer` import `@/app/room/page.module.css` của trang phòng học: các class `drawer`, `tabs`, `qa` chỉ có sau khi lấy `room/page.module.css` ở Đợt 8, nên `RoomDrawer` chưa dùng được trước đó.
- Header/footer mới thay giao diện của `thai_branch` đã gộp trước đó (theo yêu cầu lấy giao diện của team); cần xem bằng mắt ở Đợt 6.

## Đợt 6 — Frontend: đăng nhập, đăng ký, admin
- [x] `login`, `register`, `landing`, `forgot-password` (trang `diem` = `tanDepZai`). **Sửa trang quên mật khẩu** cho khớp API mới: thay 4 nút số bằng ô nhập mã 6 chữ số, `auth.service.js` gửi `code` thay vì `selectedNumber` (2026-11-30)
- [x] `app/admin/*` và `page/admin/*`: ba nguồn giống finalDemo (khác nhau chỉ ở CRLF); chỉ lấy một dòng `prefer-const` của `tanDepZai` trong `account.tsx`. Nút đổi vai trò vẫn thuộc `docs/KE_HOACH_ADMIN.md` (2026-11-30)
- [ ] Cổng: `tsc` sạch, `npm run build` thành công, có `/forgot-password` (2026-11-30). **Chưa thử tay** đăng nhập từng vai trò, quên mật khẩu với email thật, và xem header/footer mới trên trình duyệt

## Đợt 7 — Frontend giảng viên
- [x] `app/giangvien/*`: dashboard, classes, lichhoc, qna, question, clusters, summary, lesson-summaries, sessions, profile, settings, answers (từ `diem`; `tanDepZai` chỉ khác vài dòng chữ, `diem` mới hơn) (2026-11-30)
- [x] `page/giangvien/*`: sidebar, ClassRosterManager, chitiet, SessionToolsPage, LecturerInbox, AddClassModal, EditClassModal, ClassDetailModal, lichhoc, tóm tắt buổi học (2026-11-30)
- [x] `app/dashboard/teacher`: bản `diem` vẫn có "Người hỏi: <tên>" và "ID: ẩn danh" (cùng 11 chỗ nhắc tới tên/ẩn danh như bản finalDemo) (2026-11-30)
- [ ] Cổng: `tsc` sạch, lint 0 lỗi, `npm run build` thành công (32 trang). **Chưa thử tay**: tạo lớp, thời khóa biểu, bắt đầu phiên, dashboard hiện tên người hỏi

**Ghi chú Đợt 7**
- Giao diện mới bắt đầu phiên bằng hình thức **đã lưu** trong lịch (`chitiet.tsx` gửi `session.deliveryMode`, không còn hai nút Online/Offline); hình thức đặt khi tạo/sửa lịch (`AddClassModal`/`EditClassModal`, mặc định OFFLINE). Bản sửa "Buổi học chưa có hình thức" ở backend vẫn cần cho dữ liệu cũ.
- Còn nguyên các file chỉ có ở finalDemo, `diem` đã bỏ: `app/giangvien/[section]`, `app/giangvien/classroom/[sessionId]/cauhoi` và `page/giangvien/classroom/cauhoi.tsx`, `SectionPlaceholder.tsx`. Chưa xóa; xem xét sau khi thử tay xem còn link nào trỏ tới không.

## Đợt 8 — Frontend sinh viên và phòng học
- [x] `app/sinhvien/*`: chat, keywords, materials, schedule, my-class, tai-lieu, classroom/[sessionId] (từ `diem`) (2026-11-30)
- [x] `page/sinhvien/*` (kể cả `useStudentSession.ts`: bản `diem` poll cả khi LIVE để thấy buổi học kết thúc; `tanDepZai` chỉ poll lúc SCHEDULED) (2026-11-30)
- [x] `app/room/*`: `LecturerClassroomView`, `LiveClassroomView`, `LecturerQuickPoll`, `useRoomMedia`, `classroomLogic`; `components/room/*` (QAToast, Message, Transcript, SlideViewer, SlideFollower, `useRoomAudio`) (2026-11-30)
- [x] `room/page.tsx`: thay đổi dở của thành viên đã được hoàn theo yêu cầu (patch lưu ở scratchpad) rồi thay bằng bản `diem` (2026-11-30)
- [ ] Cổng: `tsc` sạch, lint 0 lỗi, `npm run build` thành công (38 trang) (2026-11-30). "ID: ẩn danh" còn nguyên ở `Meesage.tsx`, `QAToast.tsx`, `Classroom.tsx`; tiêu đề cứng "Phân tích Kiến trúc…" đã hết. **Chưa thử tay**: sinh viên gửi câu hỏi ẩn danh, phụ đề chạy, danh sách người tham gia có tên và avatar, vào phòng khi `AI_AUTH_MODE=enforce`

**Ghi chú Đợt 8**
- WebSocket: `diem` chỉ gửi token cho `qa` và `room-media`. Mình vá thêm `aiWebSocket()` cho live-translate (giảng viên và sinh viên) và slides, vì ai-service giờ đòi token. `room-audio` và `/ws/chat-replies` xác thực bằng khung văn bản đầu tiên (không qua subprotocol) nên không đổi.
- Còn mở: `room_questions` ở `localStorage` vẫn được đọc/ghi trong `app/dashboard/teacher/page.tsx` và `page/sinhvien/Classroom.tsx` (KE_HOACH mục 3.3).

## Đợt 9 — Hạ tầng và tài liệu
- [x] `.github/workflows/ci.yml` viết mới (không dùng bản `tanDepZai` chỉ chạy `compileall`): gitleaks, pytest backend, pytest ai-service ở `enforce` và `off`, `tsc` + lint + build frontend. `.gitleaks.toml` giữ luật mặc định + luật riêng, bỏ qua test/tài liệu; thử luật trên toàn bộ file đang theo dõi: 0 kết quả. **Chưa chạy trên GitHub** (chưa push). **Không lấy `playwright.yml`, `e2e/`, `playwright.config.ts`, `package.json` gốc**: chỉ là mẫu sinh sẵn (`example.spec.ts`, `testDir` trỏ `./tests` không tồn tại, `npm ci` ở thư mục gốc không có lock) nên CI sẽ luôn đỏ; thêm lại khi có test thật (2026-11-30)
- [x] `deploy/vps/` (Caddy, Dockerfile, compose) + `.dockerignore`; Caddy chặn thêm `/internal/*` ở tên miền `ai.`; `docker-compose.yml` của `tanDepZai` (Qdrant) chuyển thành `deploy/qdrant/docker-compose.yml` và chỉ mở cổng ở `127.0.0.1` (bản gốc mở `0.0.0.0` mà Qdrant không có xác thực). Không lấy `start-all.ps1`, `deploy-cloud.ps1` của `tanDepZai` (finalDemo đã có `deploy/start-all.ps1`; script kia gắn với địa chỉ tunnel cứng). **Chưa build thử Docker** (không có Docker trên máy) (2026-11-30)
- [x] `README_STT.md` và ba báo cáo chuyển vào `docs/baocao/` kèm ghi chú "mô tả nhánh `tanDepZai`, có thể lỗi thời" (không có bí mật trong đó; chưa đối chiếu từng câu với code đã gộp). README: bỏ mật khẩu test; `git grep Teacher123` trên cây hiện tại không còn kết quả, nhưng vẫn nằm trong lịch sử git (2026-11-30)
- [x] Không lấy `trained_models/` (bản `tanDepZai` chỉ có file cấu hình, không có `model.bin`; finalDemo dùng large-v3-turbo qua Hugging Face và `WHISPER_HF_REPO`) (2026-11-30)
- [ ] Cổng: CI chạy xanh trên nhánh `merge-team` — **chưa đạt**: cần push nhánh và xem GitHub Actions; yêu cầu bạn cho phép push

## Đợt 10 — Kiểm thử tổng và review
- [x] Chạy toàn bộ: pytest backend 645 pass, ai-service `enforce` và `off` như trên, `npm run lint` 0 lỗi, `npm run build` 40 trang (2026-11-30)
- [ ] Chạy 3 dịch vụ cùng lúc, đi hết luồng: đăng ký → admin gán vai trò → giảng viên tạo lớp và phiên → sinh viên vào → nói và có phụ đề → hỏi đáp ẩn danh → kết thúc phiên — **người dùng báo đã tự test (2026-11-30), chưa ghi kết quả chi tiết**; lỗi gặp được ghi ở "Nhật ký đợt"
- [x] Agent review (đọc-only) trên diff: bảo mật backend, ai-service, hợp đồng frontend ↔ backend; kết quả ở "Nhật ký đợt" (2026-11-30)
- [x] Cập nhật `docs/KE_HOACH.md` và `CLAUDE.md` (2026-11-30, 4a76f59)
- [ ] Cổng: mọi mục trên pass; người dùng đồng ý trước khi merge vào `master` và push

---

## Nhật ký đợt (ghi lại khi làm)
_(Mỗi đợt xong: ngày, commit, file chọn từ nguồn nào, vấn đề phát sinh.)_

| Đợt | Ngày | Commit | Nguồn chính | Vấn đề phát sinh |
|---|---|---|---|---|
| 0 | 2026-11-30 | 700a959, 69491f3 | — | `.venv` của ai-service trống nên test chạy bằng Python hệ thống; pytest ai-service mất ~10 phút |
| 1 | 2026-11-30 | 5aa722f (+ 6c0e558, 4971b28) | tự viết | Test từ chối truy cập chỉ có nghĩa ở `enforce`, ở `off` bị treo → thêm skip; `password_reset` thiết kế lại (mã 6 số qua email) |
| 2 | 2026-11-30 | 1dc4af2 | `diem` (db.sql), `myduyen` (006, 007, 009) | 008 bị thiếu = bảng roster; `db.sql` của finalDemo thiếu cột migration 001, 002 |
| 3 | 2026-11-30 | 6c0e558 | `diem` | Test cũ của team lệch code mới; `/auth/admin/logs` trả 503 khi không token; `_attach_group_members` phải dùng SQL tĩnh |
| 4 | 2026-11-30 | 484f49d, 122b1db | `diem`, `tanDepZai` (proxy) | `summary`/`rag_chatbot` của team gọi `allow_closed` và `summary_stores` chưa tồn tại → tự bổ sung; proxy phải chặn `..` |
| 5 | 2026-11-30 | a79467e | `diem`, `tanDepZai` (eslint) | `RoomDrawer` cần `page/chat.tsx`; không lấy `ai.ts` của `tanDepZai` (cứng địa chỉ tunnel) |
| 6 | 2026-11-30 | f52b2ea | `diem` | Trang quên mật khẩu phải sửa theo API mới; lỡ commit `room/page.tsx` của thành viên rồi đã gỡ ngay |
| 7 | 2026-11-30 | 572a616 | `diem` | Giao diện mới bắt đầu phiên bằng hình thức đã lưu, lỗi "Buổi học chưa có hình thức" ở d3a515c |
| 8 | 2026-11-30 | eb79978 | `diem` | `diem` chỉ gửi token cho `qa`, `room-media` → vá live-translate, slides |
| 9 | 2026-11-30 | 864c11e | `diem`, `tanDepZai` | Playwright chỉ là mẫu; Qdrant của `tanDepZai` mở `0.0.0.0`; chưa chạy CI, chưa build Docker |
| 10 | 2026-11-30 | (đang làm) | — | Ba agent review xong (xem mục dưới); chưa chạy 3 dịch vụ cùng lúc vì ghi vào Neon cần đồng ý |

**Kết quả review Đợt 10 (đọc code, chưa chạy):**
- Hợp đồng frontend ↔ backend: không lệch làm hỏng chức năng chính; hộp chatbot chung của sinh viên không gửi `classId`.
- Backend: route `/learning/keywords` đăng ký trùng (bản trong `student_learning.py` không chạy); parse PDF/DOCX/PPTX ngay trong request chat của sinh viên (rủi ro zip bomb); sinh viên đã rời lớp vẫn thấy câu trả lời cũ.
- ai-service (đã sửa): proxy chặn `..`, `/transcribe` giữ slot trước khi đọc body. **Chưa sửa:** WebSocket không kiểm lại quyền/hạn token sau khi kết nối; câu hỏi qua `/api/v1/questions` không che MSSV/email; tóm tắt AI và ngân sách token chatbot không giới hạn theo người dùng; Qdrant không có API key.

**Xử lý danh sách lỗi bên dưới (cập nhật 2026-11-30):**
- Đã làm: mục "Chính sách bảo mật chưa có nội dung" — thêm trang `/privacy` và `/terms` (bản nháp, cần nhóm duyệt), liên kết từ trang đăng ký.
- Đã xác minh bằng đọc code, chưa tái hiện: "Không xóa được câu hỏi" — giao diện Q&A mới của `diem` (`LecturerQnaWorkspace`, `LecturerClassroomView`, `StudentQA`) **không có nút xóa**; chỉ trang cũ `app/dashboard/teacher` còn xóa chủ đề. Backend `DELETE /api/v1/questions/{id}` chỉ cho giảng viên; sinh viên xóa câu hỏi của mình **chưa có endpoint**. Cần quyết định nghiệp vụ.
- Đã xác minh bằng đọc code, chưa tái hiện: "Poll sinh viên không xem được" — route `GET /auth/student/sessions/<id>/quick-questions` có, đã đăng ký, chỉ cần sinh viên là thành viên lớp và phiên LIVE; giảng viên đăng qua `LecturerQuickPoll`. Nguyên nhân còn nằm ở runtime (trạng thái phiên, thành viên lớp, hoặc `isLive` ở `LiveClassroomView`), cần thử trên môi trường chạy thật.
- Đã làm một phần: **"thank you"/"cảm ơn" nhảy liên tục trên nền ồn** — thêm `should_drop_filler` (text_filters.py): cụm xã giao bị bỏ khi đoạn âm thanh quá nhỏ (RMS dưới `STT_FILLER_MIN_RMS`, mặc định 0.02) hoặc vừa lặp lại trong 4 câu gần nhất; câu thật dài chứa "cảm ơn" không bị ảnh hưởng (có test). **Ngưỡng chưa được hiệu chỉnh bằng ghi âm thật**; cần thử ở lớp có tiếng ồn rồi chỉnh.
- Đã làm một phần: **OTP đăng ký chậm khi nhiều người cùng lúc** — mỗi lần gửi giữ một luồng waitress cho cuộc gọi kiểm tra email + SMTP (tối đa vài chục giây) mà chỉ có 8 luồng. Tăng mặc định lên 24, chỉnh bằng `WAITRESS_THREADS`. Chưa đo lại với nhiều người thật. Hướng triệt để hơn (chưa làm): gửi email ở luồng nền và đổi OTP đăng ký sang mã 6 chữ số qua email như quên mật khẩu (cơ chế "chọn số" hiện trả `choices` cho client, yếu hơn); cần sửa `RegisterPage.tsx` và các test `test_registration`, `test_verification_delivery` của team.
- Đã làm: **sinh viên xóa câu hỏi của chính mình** (theo yêu cầu: chỉ câu mình gửi) — `DELETE /api/v1/questions/{id}` nay cho sinh viên nếu là chủ câu hỏi (RAM; sau khi khởi động lại tra email từ DB qua Flask `question-authors?include=email`, không trả email ra ngoài), thêm `GET /api/v1/questions/mine`, nút "Xóa câu hỏi của tôi" ở `RoomDrawer`; giảng viên vẫn xóa được mọi câu. 7 test ai-service + 1 test Flask. **Chưa làm** nút ở `StudentQA` (trang tổng hợp nhiều lớp, dữ liệu qua Flask) và giao diện giảng viên mới chưa có nút xóa.
- Chưa xử lý: nhận sai từ khóa địa điểm ("Bà Nà Hills") và "and" → "amen" (cần gợi ý từ vựng / `initial_prompt` cho Whisper và đo trên ghi âm thật), giao diện điện thoại nhỏ, kéo chỉnh độ rộng khung, đa ngôn ngữ trong lớp, nút xóa câu hỏi, poll sinh viên không thấy, danh sách người trong lớp, kick/mute.

Danh sách lỗi gọn để copy gửi team:
1. AI Speech-to-Text
 * Tự động nhảy chữ "thank you" / "cảm ơn" liên tục khi có tiếng ồn nền.
 * Nhận diện sai từ khóa địa điểm và từ tiếng Anh (ví dụ: "Bà Nà Hills" bị đổi thành từ khác, "and" thành "amen").
2. Slide & Giao diện Mobile
 * Điện thoại màn hình nhỏ không vào được lớp (iPhone 14 Plus vào được nhưng các máy nhỏ hơn bị lỗi).
 * Giao diện điện thoại bị đè/trùng nhau, không xem được phụ đề lời nói trực tiếp khi đang mở slide.
 * Chưa hỗ trợ kéo chỉnh độ rộng linh hoạt giữa các khung/mục trên giao diện.
3. Q&A, Câu hỏi nhanh & Ngôn ngữ
 * Không thể xóa câu hỏi (cả giảng viên lẫn sinh viên đều không xóa được).
 * Khung Question quá nhỏ, khó đọc và thao tác trả lời.
 * Câu hỏi nhanh (Quick Quiz/Poll) giảng viên tạo nhưng sinh viên không xem được.
 * Giao diện bên trong lớp học chưa chuyển được sang tiếng Anh (chỉ hiển thị bản tiếng Việt).
4. Đăng ký & Xác thực
 * Gửi mã OTP chậm và hay bị lỗi khi có nhiều người thao tác cùng lúc.
 * Mục Chính sách bảo mật ở trang đăng ký chưa có nội dung.

 giảng viên có biết ai ở trong lớp ko
 Có thể kick sinh viên đối với role giảng viên hoặc mute           