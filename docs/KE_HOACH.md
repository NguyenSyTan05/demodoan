# Kế hoạch hoàn thiện ClassBridge

File theo dõi tiến độ. **Quy ước cho người và AI:**
- Xong một việc: đổi `- [ ]` thành `- [x]` và ghi ngày cùng commit ở cuối dòng, ví dụ `(2026-12-01, abc1234)`.
- Một giai đoạn chỉ được tích ✅ ở tiêu đề khi **mọi** việc con và mục "Kiểm chứng" của nó đã tích.
- Không tích nếu test chưa chạy hoặc đang fail. Việc bị bỏ thì ghi `~~gạch~~` kèm lý do, không xóa.
- Việc mới phát sinh: thêm vào đúng giai đoạn, hoặc vào mục "Phát sinh" ở cuối file.
- Đổi API theo thứ tự backend → `frontend/src/services` → trang. Đổi schema thì thêm migration mới và cập nhật `db.sql`.

Cập nhật lần cuối: 2026-12-01

## ƯU TIÊN HIỆN TẠI (2026-12-01)
Chỉ làm hai việc dưới đây, theo thứ tự; **mọi giai đoạn và việc khác tạm hoãn** cho đến khi hai việc này xong:
1. **Số xác minh đăng ký là số nguyên 0 < n < 100** — kế hoạch ở mục "Phát sinh" bên dưới (việc nhỏ, làm trước).
2. ~~Giảng viên mời sinh viên ra khỏi buổi học (kick)~~ — **xong 2026-12-02** (`docs/KE_HOACH_KICK.md`).

3. **Giao diện danh sách người tham gia trong lớp (tên + avatar, khung và ảnh profile mặc định)** — kế hoạch ở `docs/KE_HOACH_THAM_GIA.md` (2026-12-01, mới có kế hoạch; 3 quyết định đã chốt: chỉ giảng viên thấy tên+avatar, ảnh mặc định đồng nhất trong khung tròn, chưa làm chỉnh sửa hồ sơ).

4. **Admin thêm / sửa / xóa tài khoản an toàn + đặt vai trò, kèm cập nhật DB (migration 021; 012–019 đã dùng cho phần học tập AI của Duyên)** — kế hoạch ở `docs/KE_HOACH_ADMIN.md` (2026-12-01, mới có kế hoạch; đã chốt: xóa hai bước vô hiệu hóa → xóa vĩnh viễn giải phóng email, không tự xóa mình/admin, chỉ đổi giảng viên ↔ sinh viên; thu hồi token ngay bằng `token_version`; xóa vĩnh viễn giữ nhật ký nhưng bỏ email/tên). Mọi quyết định đã chốt, chờ lệnh bắt đầu code.

Trạng thái: việc 1 đã xong (0edfb73); việc 2 đã code Bước 1–4, còn áp migration 010 và thử tay; việc 3 mới có kế hoạch, **chưa code**.

---

## Giai đoạn 0 — Đã hoàn thành ✅

- [x] Lưu câu hỏi, câu trả lời, phụ đề vào PostgreSQL qua Flask `/internal/...` (hàng đợi nền, nạp lại khi restart) (a5214d0)
- [x] Hàng đợi ưu tiên Q&A hơn phụ đề, giới hạn kích thước (M4) (a5214d0)
- [x] Hạ tầng demo: waitress, Cloudflare Tunnel, `deploy/start-all.ps1`, `deploy/check-health.ps1`, chặn `/internal` ở tunnel (e441cbf)
- [x] Gộp module STT từ bản tanDepZai: engine large-v3-turbo, bộ lọc không bỏ nhầm câu thật, ghi âm tùy chọn (`STT_SAVE_AUDIO`), `STT_MIN_LOGPROB`, `WHISPER_HF_REPO` (131006e)
- [x] Q&A: giảng viên thấy tên người hỏi, sinh viên ẩn danh, câu hỏi đại diện hiện "ID: ẩn danh" (f929ed9)
- [x] ~~Camera giảng viên~~ — nhóm quyết định bỏ tính năng camera (2026-11-29)

---

## Giai đoạn 1 — Bảo mật & cấu hình bắt buộc trước bảo vệ

### 1.1. Xác thực WebSocket của ai-service (rủi ro lớn nhất)
Hiện `/api/v1/ws/live-translate` tin tham số `?role=lecturer`. Sinh viên biết `session_id` có thể đẩy âm thanh, tạo phụ đề giả được lưu DB. `/ws/qa` và `/ws/slides` cũng chưa xác thực.
- [x] Đưa `verify_ws_access` từ `DemoMidTerm-tanDepZai/ai-service/core/auth.py` vào `finalDemo/ai-service/core/auth.py` — thay bằng `authenticate_ws` viết trong `core/auth.py` (tanDepZai không có hàm này) (2026-11-30, 5aa722f)
- [x] `live-translate`: vai trò giảng viên lấy từ token và quyền phòng (Flask `/auth/sessions/<id>/access`), không lấy từ `?role=` (2026-11-30, 5aa722f)
- [x] `ws/qa`, `ws/slides`: chỉ thành viên phòng được kết nối (2026-11-30, 5aa722f)
- [x] Frontend gửi JWT khi mở WebSocket (`lib/ai.ts` → `aiWsUrl`), gồm cả `QAToast`, `Message`, `Classroom`, `SlideFollower`, `room/page.tsx` — `aiWebSocket()` / `aiWsProtocols()` ở `lib/ai.ts` (2026-11-30, 5aa722f, eb79978)
- [x] Giữ `AI_AUTH_MODE=off` cho chạy local không cần token (2026-11-30)
- [ ] Kiểm chứng: test WS — không token bị đóng (1008); sinh viên gửi `role=lecturer` vẫn chỉ là viewer, âm thanh bị bỏ qua; giảng viên lớp khác bị từ chối; toàn bộ pytest ai-service pass ở cả `enforce` và `off`

### 1.2. Áp migration 005 lên Neon
- [x] Đổi `backend/.env` sang DB `ep-patient-boat` / `ClassBridge` (DB cũ `ep-holy-fog` giữ dạng chú thích trong `.env`) (2026-11-29, không commit — `.env` nằm ngoài git)
- [x] DB đang dùng (`ep-patient-boat`) đã có migration 005 — kiểm tra bằng `information_schema` (2026-11-29)
- [ ] Mỗi thành viên cập nhật `DATABASE_URL` trong `backend/.env` của mình sang DB mới
- [ ] Đổi mật khẩu role `classbridge_db_owner` (chuỗi kết nối đã bị dán vào chat), rồi cập nhật lại `.env`
- [ ] Kiểm chứng: gửi câu hỏi từ sinh viên → bảng `questions` có dòng mới; dashboard giảng viên hiện "Người hỏi: <tên>"

### 1.3. Tài khoản và bí mật
- [ ] Đặt repo GitHub ở chế độ private
- [x] Đổi mật khẩu tài khoản test đang ghi trong `README.md` (dòng ~175) hoặc xóa khỏi README — đã xóa khỏi README; **mật khẩu cũ vẫn nằm trong lịch sử git nên vẫn cần đổi mật khẩu thật của tài khoản đó** (2026-11-30, 864c11e)
- [ ] Mỗi máy dùng `SECRET_KEY` ngẫu nhiên ≥ 32 ký tự, không dùng khóa đã từng dán vào chat
- [ ] Kiểm chứng: `git grep -n "Teacher123"` không còn kết quả trên nhánh `master`

### 1.4. Tài liệu chạy STT bằng GPU
- [ ] README: cài `torch==2.14.1+cu126` (khớp driver CUDA 12.6), lệnh kiểm tra `_has_cublas12()` → `True`
- [ ] README: máy không có GPU đặt `WHISPER_HF_REPO=Systran/faster-whisper-small`
- [ ] README: lần chạy đầu tải large-v3-turbo khoảng 1,6 GB
- [ ] Kiểm chứng: một thành viên khác làm theo README, log khởi động hiện `(cuda/int8_float16)`

---

## Giai đoạn 2 — Tính năng phòng học (nhóm tự làm theo kế hoạch riêng)

- [ ] Danh sách người tham gia: tên + avatar (hiện `users` trong `room/page.tsx` luôn rỗng)
- [ ] End call: kết thúc phiên, sinh viên thấy "Buổi học đã kết thúc"
- [ ] Invite: mã lớp, link, QR
- [ ] Xử lý các nút không còn tác dụng: Cam, Stop All Cameras, Mute All, menu từng người
- [x] Giảng viên mời sinh viên ra khỏi buổi học (kick) — `docs/KE_HOACH_KICK.md` (2026-12-02: xong, migration 010 đã áp, người dùng thử tay OK; commit a78834d, 2fd7ad0, 4411b16, 6e3e46a)
- [ ] Kiểm chứng: test backend cho endpoint mới (đúng giảng viên của lớp, sai vai trò bị từ chối); `npm run build` pass

---

## Giai đoạn 2b — Admin gán vai trò cho tài khoản

Kế hoạch chi tiết và các ô tích ở `docs/KE_HOACH_ADMIN.md`. Tích mục dưới khi mọi bước trong file đó đã xong.
- [ ] Admin đổi được vai trò giảng viên ↔ sinh viên trong trang quản lý tài khoản (xem `docs/KE_HOACH_ADMIN.md`)

---

## Giai đoạn 3 — Chất lượng demo

### 3.1. Câu bị cắt vụn khi nói chậm
- [x] Thêm `STT_SILENCE_MS` (mặc định 400, như cũ) và `STT_MAX_UTTERANCE_S` (mặc định 4.0, trước cố định 7.5 gây trễ ~6 s) vào `segmenter.py` (2026-11-30)
- [x] Ghi vào `ai-service/.env.example` (2026-11-30)
- [ ] Kiểm chứng: test segmenter với khoảng nghỉ 500 ms không cắt câu; thử giọng thật, log không còn đoạn 1 giây bị VAD bỏ hẳn

### 3.2. Tiêu đề phòng giảng viên
- [x] `frontend/src/app/room/page.tsx` dòng ~46 đang viết cứng "Phân tích Kiến trúc Hệ thống Phân tán & AI" → lấy tên lớp và phiên từ API chi tiết phiên — bản `diem` không còn tiêu đề cứng; đã kiểm bằng grep, chưa mở hai phiên để xem (2026-11-30, eb79978)
- [ ] Kiểm chứng: mở hai phiên khác nhau, tiêu đề đúng từng phiên

### 3.3. Dọn `localStorage` `room_questions`
- [ ] Bỏ đọc và ghi `room_questions` ở `room/page.tsx`, `page/sinhvien/Classroom.tsx`, `app/dashboard/teacher/page.tsx` (nguồn thật đã là server)
- [ ] Kiểm chứng: đổi phiên trên cùng trình duyệt không lẫn câu hỏi cũ; `tsc` pass

### 3.4. Thử nghiệm thật trước bảo vệ
- [ ] Đo độ trễ STT với large-v3-turbo trên GPU (đọc dòng `🎙️ STT [..] x.xxs`), ghi kết quả vào đây
- [ ] Đo trên 10–20 câu ghi âm thật rồi chỉnh `STT_MIN_LOGPROB` nếu cần
- [ ] Chạy qua tên miền `classbridgedtu.id.vn` từ điện thoại 4G (theo `deploy/README.md` mục 3)
- [ ] Quay video demo dự phòng

---

## Giai đoạn 4 — Sửa lỗi nhỏ và bảo trì

- [ ] `session_id` không ở dạng UUID chuẩn: sửa `core/auth.require_room_access` dùng session đã chuẩn hóa; gỡ `xfail` ở `ai-service/modules/test_core_auth.py:538`
- [ ] Câu hỏi đã xóa có thể hồi sinh khi hydrate gặp race
- [ ] Câu hỏi do giảng viên tự gửi không được lưu DB (quyết định: giữ hay lưu)
- [ ] `left_at` của sinh viên bị đặt lại khi ai-service lưu câu hỏi
- [ ] `start-all.ps1`: đọc `SECRET_KEY` chịu được chú thích cuối dòng và chữ `export`
- [ ] `check-health.ps1`: thêm kiểm tra CORS preflight
- [ ] `backend/routes/internal_sync.py`: thống nhất cuối dòng (đang lẫn LF và CRLF)
- [ ] Chạy lại toàn bộ test ai-service ở `AI_AUTH_MODE=off` sau các thay đổi STT
- [ ] Thêm CI (`.github/workflows`): pytest backend, pytest ai-service (`enforce` và `off`), `tsc` + lint frontend — **đã viết `.github/workflows/ci.yml` (864c11e) nhưng chưa chạy trên GitHub**, chưa tích

---

## Phát sinh

- [ ] Gộp 3 nhánh của team vào finalDemo — xem `docs/KE_HOACH_MERGE.md` (2026-12-01: Đợt 0–9 xong, đã merge vào `master` và push; Đợt 10 còn mục thử tay đủ luồng và "Cổng"; CI trên GitHub chưa xem kết quả)

- [ ] Giao diện co giãn theo từng màn hình và thiết bị (flex/responsive): xem `docs/KE_HOACH_GIAO_DIEN.md` (2026-11-30, mới có kế hoạch, chưa sửa CSS)

- [x] Giảng viên mời sinh viên ra khỏi buổi học (kick): xem `docs/KE_HOACH_KICK.md` (2026-12-02: xong và thử tay OK)

### Số xác minh đăng ký là số nguyên 0 < n < 100 (yêu cầu 2026-12-01)
Hiện trạng: số đúng và 3 số nhiễu lấy trong khoảng **-100..100** (có số âm và 0); đoạn tạo số lặp lại ở `backend/routes/send_verification.py` (gửi mã) và `backend/routes/verify_verification.py` (chọn sai thì tạo mã mới).
- [x] Hàm dùng chung trong `backend/verification_service.py`: trả số đúng + 4 lựa chọn **khác nhau**, tất cả là số nguyên **1..99** (2026-12-01, 0edfb73)
- [x] Thay hai đoạn tạo số ở `send_verification.py` và `verify_verification.py` bằng hàm đó (giao diện `RegisterPage.tsx` không cần sửa) (2026-12-01, 0edfb73)
- [x] Test: hàm (2000 lần) và API gửi mã đều cho số trong 1..99, 4 số khác nhau, có số đúng; toàn bộ backend 652 pass (2026-12-01, 0edfb73)
- [ ] Khởi động lại Flask trên máy đang deploy
- Ghi chú: đoán bừa vẫn đúng 1/4 mỗi lần; hướng an toàn hơn (chưa làm) là đổi sang mã 6 chữ số nhập tay như quên mật khẩu, cần sửa cả giao diện đăng ký.

### Triển khai trên tên miền classbridgedtu.id.vn (theo dõi sau khi deploy 2026-11-30)
- [ ] Cloudflare: bật **SSL/TLS → Edge Certificates → Always Use HTTPS** (hiện `http://app…` trả 200; frontend đã tự chuyển sang https từ commit 2e72f5a nhưng nên chặn ở Cloudflare)
- [ ] Xác nhận lỗi "Không kết nối được máy chủ" trên Safari iPhone đã hết: người bị lỗi mở `https://app.classbridgedtu.id.vn/diagnose`, gửi ảnh chụp (dòng Origin, giao thức, kết quả AI GET và WebSocket)
- [ ] Nếu vẫn lỗi: kiểm tra Cloudflare **Security → Events**, tắt **Bot Fight Mode**, thử tắt **HTTP/3 (QUIC)**
- [ ] `EMAIL_VALIDATION_API_KEY` đã hết hạn mức (API trả 422): đổi khóa còn hạn mức, hoặc chấp nhận bỏ qua kiểm tra (đã có bộ ngắt nên không còn chậm)
- [ ] Đổi mật khẩu tài khoản test cũ (còn trong lịch sử git) và giữ repo GitHub ở chế độ riêng tư
- [ ] Xem kết quả CI lần đầu trên GitHub (tab Actions); sửa job đỏ nếu có (gitleaks có thể báo do lịch sử git)
- [ ] Chạy lại `deploy\start-all.ps1` từ đầu để cả 4 cửa sổ có chế độ tự khởi động lại (commit 0d45b19)
- [ ] (Tùy chọn) Chạy dịch vụ ngầm khi Windows khởi động bằng Task Scheduler để không phải giữ cửa sổ mở (cần quyền quản trị, chưa làm)
- [ ] Mỗi thành viên kéo `master` mới: cài lại thư viện; Flask cần commit a58c432 (ép driver psycopg2) nếu không sẽ lỗi `No module named 'psycopg'`

### Lỗi nhóm đã báo còn mở (chi tiết ở `docs/KE_HOACH_MERGE.md` mục "Nhật ký đợt")
- [ ] STT nhận sai từ khóa/địa danh ("Bà Nà Hills", "and" → "amen"): cần gợi ý từ vựng cho Whisper và ghi âm thật để đo
- [ ] Câu hỏi nhanh / poll: sinh viên không thấy câu hỏi giảng viên tạo (backend có route, cần thử trên phiên thật để tìm nguyên nhân)
- [ ] Giao diện trong lớp chưa chuyển được sang tiếng Anh
- [ ] Kéo chỉnh độ rộng giữa các khung (A5 trong `docs/KE_HOACH_GIAO_DIEN.md`); khung Question quá nhỏ (A4)
- [ ] Máy nhỏ không vào được lớp (A3): chưa tìm ra nguyên nhân gốc, cần mẫu máy, phiên bản iOS/Android, trình duyệt và ảnh lỗi
- [ ] Giao diện giảng viên mới chưa có nút xóa câu hỏi (backend đã cho phép)
- [ ] Danh sách người tham gia trong lớp (tên + avatar) — điều kiện trước của tính năng kick
- [ ] Mute sinh viên (sau kick, dùng chung cơ chế đóng kết nối theo người dùng)

### Rủi ro từ review (chưa sửa)
- [ ] WebSocket `qa`, `slides`, `live-translate` chỉ kiểm quyền lúc kết nối, không kiểm lại khi token hết hạn hoặc người dùng bị gỡ khỏi lớp
- [ ] Câu hỏi qua `/api/v1/questions` không che MSSV/email trước khi hiện trong tóm tắt cho cả lớp
- [ ] Tóm tắt AI và ngân sách token chatbot chưa giới hạn theo từng người dùng; Qdrant chưa có API key
- [ ] `backend/routes/student_learning.py` và `lesson_materials.py` cùng đăng ký `GET /learning/keywords` (bản trong `student_learning.py` không bao giờ chạy)
- [ ] Đọc PDF/DOCX/PPTX ngay trong yêu cầu chat của sinh viên (rủi ro file nén độc làm treo máy chủ): chuyển sang lúc tải lên hoặc chạy nền
- [ ] OTP đăng ký vẫn dùng cơ chế "chọn 1 trong 4 số" (xem mục số xác minh ở trên)

- [ ] Xử lý 7 mục tô đỏ trong góp ý của Duyên (room không vào được, PPT, phóng to, bút, tiếng Anh trong room, kéo khung câu hỏi nhanh, thu nhỏ room): `docs/Duyen_plan.md` (bản chỉnh sửa được; có bản `docs/Duyen_plan.docx`) — 2026-12-02, chờ người dùng điền mục "Ghi chú của bạn"

### Rà soát luồng phụ đề EN/VI (2026-12-08, Claude rà theo yêu cầu) — xong 2026-12-08, commit 451064f
Test hồi quy: `ai-service/modules/live_translate/test_audit_fixes.py`.
- [x] 1. Phụ đề sinh viên ghi nhãn cố định "Giảng viên (EN)/Phụ đề (VI)" → nhãn theo ngôn ngữ + dấu "Gốc" từng câu (2026-12-08, 451064f)
- [x] 2. Dịch lỗi / NLLB chưa nạp làm phụ đề treo "…" mãi → cờ `translation_error`, giao diện hiện "Không dịch được" (2026-12-08, 451064f)
- [x] 3. Câu thật bị chặn tuyệt đối ("Welcome back.", "The end.", "Không rõ.", "Ừ.", "3 × 4 bằng 12") → chỉ chặn khi độ tin cậy thấp (2026-12-08, 451064f)
- [x] 4. Mic nhỏ mất lời chào thật (ngưỡng RMS 0.02 → 0.01); "Okay"/"Vâng" lặp lại rõ ràng không còn bị bỏ (2026-12-08, 451064f)
- [x] 5. Định dạng tách "Node.JS" → "Node. JS", "U.S.A" → "U. S. A" → chỉ tách khi sau dấu là từ viết hoa chữ đầu (2026-12-08, 451064f)
- [x] 6. Hàng phụ đề chỉ có một cột bị đẩy xuống cuối → xếp theo số thứ tự câu (2026-12-08, 451064f)
- [x] 7. Câu bị chẻ quá ngắn khi dịch → mặc định tối đa 4.5 s (cũ 3.2 s), cắt sớm 200 ms sau 2.4 s (cũ 150 ms sau 1.8 s) (2026-12-08, 451064f)
- [x] 8. Chọn VI/EN nhưng nói ngôn ngữ kia → giữ lựa chọn (quyết định 2a602ab), cờ `language_mismatch` nhắc giảng viên đổi nút (2026-12-08, 451064f)
- [x] 9. Quá tải âm thầm bỏ câu → gửi `{"type":"overload"}` cho giảng viên (tối đa 1 lần/10 s), giao diện cảnh báo (2026-12-08, 451064f)
- [x] 10. Flask lỗi đầu buổi thì phụ đề không bao giờ vào DB → hàng đợi ghi bù `pending_persist`, cấp chunk_index mới sau khi nạp phòng (2026-12-08, 451064f)
- [x] 11. "Rất rất rất" bị rút còn "Rất"; nhãn cột giảng viên đổi theo chế độ hiện tại làm sai nhãn câu cũ (2026-12-08, 451064f)
- Review lại 451064f (2026-12-08) tìm thêm 7 lỗi, đã sửa, test hồi quy cuối `test_audit_fixes.py`:
  - [x] R1. Câu tiếng Việt có "to/do/in/a" bị nhận là tiếng Anh ở chế độ ALL (2026-12-08, 593153c)
  - [x] R2. chunk_index lưu DB lệch segment_id → lịch sử sau restart đè nhầm câu (2026-12-08, 593153c)
  - [x] R3. AI_REQUIRE_NLLB=0: phụ đề gõ tay trả 503, mỗi câu in traceback (2026-12-08, 593153c)
  - [x] R4. "rồi.OK", "done.I" không còn được tách câu (2026-12-08, 593153c)
  - [x] R5. Hàng đợi ghi bù nhận cả phòng không có session_id, đầy thì bỏ câu không log (2026-12-08, 593153c)
  - [x] R6. Cảnh báo quá tải gửi chặn vòng nhận audio, không giới hạn thời gian (2026-12-08, 593153c)
  - [x] R7. should_drop_filler mặc định vẫn 0.02 (2026-12-08, 593153c)
  - [x] O1. Lịch sử sau khi ai-service khởi động lại đè câu cùng số ở máy khách → epoch phòng (2026-12-09, ee0840a)
  - [x] O2. Hàng đợi ghi bù chỉ chạy khi có câu mới → tác vụ nền tự thử, tối đa 30 phút (2026-12-09, ee0840a)
  - [x] O3. Hai tin gửi chồng lên một socket → khóa gửi từng kết nối (2026-12-09, ee0840a)
- Còn mở (chưa sửa được triệt để): chế độ ALL với tiếng Anh giọng Việt vẫn có thể bị Whisper nhận thành tiếng Việt; một lượt STT + một lượt dịch dùng chung cho cả server (nhiều lớp cùng lúc vẫn chậm, nay chỉ được báo)

_(Thêm việc mới ở đây, kèm ngày và người phát hiện.)_

### STT (nhánh fix/stt-hardening, 2026-12-11)
- [x] Đưa ngưỡng cắt câu về 3.2 s theo Bảng 107 tài liệu C1SE.38; theo dõi dialect.py/term_fixes.py (2026-12-11, cd030aa)
- [x] Nối câu: mảnh tạm hiện ngay, nghe lại cả câu rồi thay bằng bản cuối; WER bộ 95 clip 22.5% → 9.4%, xen kẽ Anh–Việt 36% → 16% (2026-12-11, 1d33ce2)
- [x] Test giải mã WebM, dịch NLLB, nạp Whisper; cảnh báo NLLB chạy CPU khi Whisper chạy GPU (2026-12-11, d224acf)
- [ ] Sức chứa: 1–3 phòng ổn trên RTX 3050 (venv torch CUDA); 4 phòng quá tải (bản dịch p50 ~15 s) — cần giới hạn số phòng hoặc gộp lô dịch
- [ ] Đo lại WER trên FLEURS / L2-ARCTIC (bộ hiện tại nhỏ, nhãn sinh từ cùng model)
- [x] Tóm tắt bài học, phiên bản và ghi chú sinh viên lưu vào DB qua Flask `/internal` đúng tài liệu (lesson_summaries, lesson_summary_versions, student_notes); bỏ đọc `transcripts/*.jsonl` (2026-12-12, dc34183, 5aa4a0b)
