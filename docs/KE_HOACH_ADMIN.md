# Kế hoạch: Admin thêm / sửa / xóa tài khoản và đặt vai trò (giảng viên / sinh viên)

Thuộc `docs/KE_HOACH.md` — Giai đoạn 2b. Cùng quy ước tích: xong việc (code + test pass) thì đổi `- [ ]` thành `- [x]` kèm ngày và mã commit. Việc bị bỏ thì `~~gạch~~` kèm lý do.

Cập nhật lần cuối: 2026-12-01 · Trạng thái: **mới là kế hoạch, chưa code** (2026-12-01 mở rộng thêm: thêm/sửa/xóa an toàn + cập nhật DB, mục "Bước 0")

## Mục tiêu
Admin thêm, sửa, xóa tài khoản **an toàn** và đặt/đổi vai trò cho tài khoản, tất cả trong trang quản lý tài khoản, kèm cập nhật DB cần thiết. Cụ thể về vai trò: admin đổi được vai trò của một tài khoản đã đăng ký (thường là tài khoản tự đăng ký, mặc định là sinh viên) thành giảng viên, hoặc ngược lại, ngay trong trang quản lý tài khoản. Không cần xóa rồi tạo lại.

## Hiện trạng (đã kiểm tra trong code)
- Đã có: `backend/routes/admin/admin_accounts.py` (liệt kê, tạo mới có chọn vai trò, sửa, xóa, xem hoạt động) và `frontend/src/page/admin/account.tsx` (lọc theo vai trò/trạng thái, nhập Excel).
- Đăng ký công khai (`register_account_student.py`) luôn tạo **sinh viên**, bỏ qua `role` do client gửi.
- Thiếu: `PATCH /auth/admin/accounts/<id>` không nhận `role`, nên không đổi được vai trò.
- Vai trò là **ba bảng riêng** (`admins`, `lecturers`, `students`), không phải một cột. Đổi vai trò = chuyển bản ghi sang bảng khác:
  - ID đổi (`student_id` → `lecturer_id` mới).
  - Bảng con khóa ngoại tới `students` phần lớn `ON DELETE CASCADE` (thành viên lớp, tham gia phiên, câu hỏi…); `lecturers` có `RESTRICT` (lớp đang dạy).
  - Sinh viên bắt buộc `student_code`; giảng viên có `department`.
  - JWT cũ vẫn mang vai trò cũ đến khi hết hạn.

## Quyết định thiết kế (mặc định, nhóm có thể đổi)
- Chỉ đổi giữa **giảng viên ↔ sinh viên**. Không gán/bỏ vai trò admin qua API; không đổi tài khoản admin.
- **Chặn** đổi vai trò khi tài khoản đã có dữ liệu học tập (trả 409, không âm thầm xóa dữ liệu).
- Giữ nguyên mật khẩu (`password_hash`), tên, email, SĐT, avatar, ngôn ngữ, trạng thái.
- Người được đổi vai trò phải đăng nhập lại (có hiệu lực ngay nhờ `token_version`, không còn đợi token hết hạn).
- ~~Không cần migration.~~ **Đổi 2026-12-01:** cần migration 021 (011 đã dùng cho file đang trình chiếu, mục 4 kế hoạch Duyên; 012–019 đã dùng cho phần học tập AI của Duyên, xem docs/baocao/GopCode_Duyen_2026-12-06.md; lịch sử đổi vai trò, `token_version`) — xem Bước 0.

## Bổ sung 2026-12-01: kiểm tra thêm / sửa / xóa hiện có (đã đọc `admin_accounts.py`)
Đã có và dùng được: liệt kê/lọc/sắp xếp, `POST` tạo (chọn vai trò, kiểm email/SĐT/mã), `PATCH` sửa (họ tên, email, SĐT, mã, trạng thái, đặt mật khẩu), `DELETE`.
Lỗ hổng phải vá trước khi cho dùng rộng:
- **`DELETE` là xóa cứng, không có bảo vệ nào:** admin xóa được **chính mình** hoặc **admin cuối cùng** (hệ thống không còn ai quản trị); xóa sinh viên kéo theo `ON DELETE CASCADE` xóa thành viên lớp, tham gia buổi, câu hỏi…; xóa giảng viên bị `RESTRICT` nên chỉ báo 409 chung chung.
- **Tắt tài khoản (Inactive) / xóa không có hiệu lực ngay:** JWT còn dùng được đến khi hết hạn (không có danh sách chặn token), chỉ việc đăng nhập mới kiểm `is_active`.
- **Email trùng giữa ba bảng chưa bị chặn ở DB** (`UNIQUE` chỉ trong từng bảng) nên cùng một email có thể tồn tại cả ở `lecturers` và `students`; code chỉ kiểm lúc tạo, có đua (race) khi hai request song song.
- **Không có lịch sử đổi vai trò:** vì đổi vai trò = đổi ID (chuyển sang bảng khác) và `audit_logs` chỉ khóa ngoại tới ID hiện tại, dấu vết về tài khoản cũ sẽ mất nếu không lưu riêng.
- Nhãn trong giao diện còn là `Admin / Editor / User` (xem Bước 3).

## Quyết định thiết kế bổ sung
**Người dùng đã chốt cả 6 mục (2026-12-01 mục 1, 3, 4; 2026-12-02 mục 2 chọn cách A và mục 6 chọn phương án 1).**

1. **Xóa hai bước (đã chốt):**
   - **Bước 1 — bấm "Xóa" ở tài khoản đang hoạt động:** hộp thoại **hiện trước dữ liệu của tài khoản**, ví dụ giảng viên: "Giảng viên này hiện đã có 3 lớp học, 12 buổi học, 5 tài liệu"; sinh viên: "đang ở 2 lớp, đã tham gia 7 buổi học, đã gửi 15 câu hỏi". Nếu đồng ý thì tài khoản bị **vô hiệu hóa** (không đăng nhập được, dữ liệu vẫn giữ nguyên, khôi phục được bằng "Kích hoạt lại").
   - **Bước 2 — bấm "Xóa" lần nữa ở tài khoản đã vô hiệu hóa (nằm trong mục/cột "Đã vô hiệu hóa"):** **xóa vĩnh viễn toàn bộ dữ liệu của tài khoản đó trong hệ thống** và **giải phóng email** (cùng số điện thoại, mã sinh viên/giảng viên) để có thể tạo tài khoản mới bằng email đó. Không hoàn tác được nên cần xác nhận mạnh (gõ lại email của tài khoản).
2. **Hiệu lực ngay khi vô hiệu hóa (đã chốt: cách A):** thêm cột `token_version` ở ba bảng, đưa vào JWT lúc đăng nhập và kiểm ở mỗi request. Đổi vai trò, đổi mật khẩu, vô hiệu hóa → tăng `token_version`, mọi phiên cũ bị 401. (Phương án nhẹ hơn: chỉ kiểm `is_active`, chấp nhận token cũ còn sống tới khi hết hạn.)
3. **Quy tắc bắt buộc (đã chốt):** không cho **tự xóa / vô hiệu hóa / hạ vai trò chính mình**; không cho xóa hoặc vô hiệu hóa **admin** qua chức năng này và luôn còn ít nhất một admin hoạt động.
4. **Vai trò (đã chốt):** chỉ đổi giữa **giảng viên ↔ sinh viên**. Không gán/bỏ vai trò admin qua giao diện; admin mới tạo bằng "Thêm tài khoản" như hiện tại.
5. Email là duy nhất **trên cả ba bảng** (kiểm trong cùng transaction, khóa tư vấn theo email để tránh đua).
6. **Nhật ký (`audit_logs`) khi xóa vĩnh viễn (đã chốt: phương án 1):** **giữ** các dòng nhật ký (khóa ngoại tự về NULL) nhưng **xóa email/tên khỏi `actor_email`, `entity_name`, `details`** của những dòng liên quan tài khoản đó, và ghi một dòng "xóa vĩnh viễn tài khoản <mã ẩn>" do admin thực hiện.

## Bước 0 — Cập nhật DB (migration 021) — làm đầu tiên
- [ ] `backend/migrations/021_account_admin.sql` (cập nhật cả `db.sql`, `schema_features.OPTIONAL_SCHEMA`):
  - bảng **`account_role_changes`**: `change_id`, `old_role`, `new_role`, `old_account_id UUID`, `new_account_id UUID`, `email`, `full_name`, `changed_by_admin_id` (FK `ON DELETE SET NULL`), `reason`, `created_at`; chỉ thêm, không sửa
  - cột **`token_version INTEGER NOT NULL DEFAULT 0`** ở `admins`, `lecturers`, `students` (nếu chọn quyết định bổ sung số 2)
  - cột **`deactivated_at TIMESTAMPTZ`** và **`deactivated_by_admin_id UUID`** (FK `ON DELETE SET NULL`) ở ba bảng: hiện "vô hiệu hóa lúc nào, bởi ai" trong mục Đã vô hiệu hóa; kích hoạt lại thì đặt về NULL
  - (tùy chọn) chỉ mục `lower(email)` trên từng bảng để kiểm trùng email nhanh
- [ ] Mã chạy được khi chưa áp migration (kiểm bằng `schema_features`): đổi vai trò / xóa an toàn trả 503 `account_admin_unavailable`, các chức năng cũ vẫn chạy
- [ ] Kiểm chứng: `test_schema_migrations.py` pass trên SQLite; **áp lên DB Neon dùng chung chỉ sau khi hỏi người dùng** (migration 010 cũng đang chờ áp)

## Bước 0b — Vá thêm / sửa và luồng xóa hai bước (backend)
- [ ] `GET /auth/admin/accounts/<id>/deletion-preview` (chỉ admin): trả **số lượng dữ liệu** của tài khoản — giảng viên: lớp học, buổi học, tài liệu, câu hỏi nhanh, tóm tắt…; sinh viên: lớp đang tham gia, buổi đã tham gia, câu hỏi đã gửi, tin nhắn chatbot, tài liệu đã tải… (chỉ đếm, không trả nội dung/email người khác)
- [ ] `POST /auth/admin/accounts/<id>/deactivate` và `/reactivate`: đặt `is_active`, `deactivated_at/by`, tăng `token_version`; từ chối tài khoản admin và chính mình (409 `cannot_modify_self_or_admin`); ghi nhật ký
- [ ] `DELETE /auth/admin/accounts/<id>` đổi thành **xóa vĩnh viễn chỉ khi tài khoản đã vô hiệu hóa** (đang hoạt động → 409 `must_deactivate_first`); body phải có `confirmEmail` trùng email tài khoản
- [ ] Xóa vĩnh viễn chạy trong **một transaction**, theo thứ tự đúng với khóa ngoại: dữ liệu phụ thuộc → tài khoản (giảng viên: lớp → buổi học → câu hỏi/tài liệu/tóm tắt… vì nhiều bảng `ON DELETE RESTRICT`); xóa các bản ghi gắn với email (`otp_verifications`, mã đặt lại mật khẩu); xử lý nhật ký theo quyết định 6; lỗi ở bất kỳ bước nào → rollback, không mất dở dang
- [ ] Sau commit, **best-effort** dọn dữ liệu ngoài DB: file bài giảng trên đĩa, chỉ mục RAG/Qdrant, dữ liệu phòng trong RAM của ai-service (lỗi chỉ ghi log, không làm hỏng thao tác)
- [ ] Sau khi xóa vĩnh viễn: email/SĐT/mã đó đăng ký hoặc tạo mới lại được ngay (có test)
- [ ] `PATCH`/`POST`: kiểm email duy nhất trên cả ba bảng trong transaction (khóa tư vấn theo email); ghi nhật ký thay đổi trạng thái/mật khẩu/email
- [ ] Mọi request có JWT kiểm `token_version` và `is_active` → 401 `session_revoked` khi đã bị vô hiệu hóa/đổi vai trò; ai-service vẫn dựa vào `/auth/sessions/<sid>/access` nên cũng bị chặn
- [ ] **Bộ test bắt buộc:** không tự xóa/vô hiệu hóa mình; không động tới admin; xóa khi chưa vô hiệu hóa → 409; `confirmEmail` sai → 400; xóa vĩnh viễn giảng viên có lớp + buổi + dữ liệu → hết sạch và email tạo lại được; xóa sinh viên có câu hỏi/tham gia buổi → hết sạch; token cũ sau vô hiệu hóa → 401; **test tự động duyệt mọi khóa ngoại trỏ tới `students`/`lecturers` trong `db.sql` và đảm bảo luồng xóa vĩnh viễn đã xử lý bảng đó** (thêm bảng mới mà quên xử lý thì test đỏ); `test_route_auth_coverage.py` pass

## Bước 0c — Giao diện xóa hai bước (`page/admin/account.tsx`)
- [ ] Bấm "Xóa" ở tài khoản đang hoạt động → gọi `deletion-preview`, hiện hộp thoại tiếng Việt nêu rõ dữ liệu (ví dụ "Giảng viên này hiện đã có N lớp học…") và nút **"Vô hiệu hóa tài khoản"** / Hủy; không có nút xóa thẳng
- [ ] Thêm mục/cột **"Đã vô hiệu hóa"** (bộ lọc trạng thái hiện có hoặc tab riêng): hiện thời điểm vô hiệu hóa, nút **"Kích hoạt lại"** và **"Xóa vĩnh viễn"**
- [ ] "Xóa vĩnh viễn": hộp thoại cảnh báo màu đỏ ("Xóa toàn bộ dữ liệu của tài khoản này khỏi hệ thống, không thể hoàn tác; email … sẽ được giải phóng để tạo tài khoản mới"), buộc gõ lại email; hiện lỗi 409/400 từ backend bằng tiếng Việt
- [ ] Ẩn/khóa các nút trên chính tài khoản đang đăng nhập và trên tài khoản admin (kèm lời giải thích)
- [ ] Kiểm chứng: `tsc`, lint, build, `npm run audit:responsive` cho các hộp thoại mới; thử tay vô hiệu hóa → đăng nhập bị chặn → kích hoạt lại → vô hiệu hóa → xóa vĩnh viễn → tạo lại tài khoản bằng cùng email

---

## Bước 1 — Backend: endpoint đổi vai trò
- [ ] `POST /auth/admin/accounts/<id>/role`, chỉ admin (`role_required(ADMIN_ROLE)`), body `{"role": "lecturer" | "student", "studentCode"?: "<11 chữ số>"}`
- [ ] Từ chối: tài khoản admin; vai trò đích = vai trò hiện tại; vai trò đích không hợp lệ; thiếu/sai `studentCode` khi chuyển sang sinh viên (400)
- [ ] Kiểm tra dữ liệu phụ thuộc, có thì 409 "Tài khoản đã có dữ liệu học tập, không thể đổi vai trò":
  - Sinh viên: `class_members`, `student_sessions`, `questions` (qua `student_sessions`), chatbot, tài liệu đã tải, …
  - Giảng viên: `classes`, `sessions`, các bảng `RESTRICT`
- [ ] Kiểm tra email/SĐT/`student_code` không trùng ở bảng đích (409)
- [ ] Trong **một transaction**: chèn bản ghi mới vào bảng đích, xóa bản ghi cũ; lỗi ở bất kỳ bước nào thì rollback
- [ ] Ghi nhật ký qua `audit_service` **và** một dòng `account_role_changes` (ID cũ → ID mới, email, người đổi); tăng `token_version` của tài khoản mới để mọi phiên cũ hết hiệu lực
- [ ] Trả về tài khoản mới theo định dạng `_serialize_account` (ID mới)
- [ ] Kiểm chứng: test ở mục Bước 4 pass

## Bước 2 — Frontend services
- [ ] Thêm hàm `changeAccountRole(id, role, studentCode?)` trong `frontend/src/services` (cạnh các hàm admin hiện có)
- [ ] Kiểm chứng: `tsc --noEmit` pass

## Bước 3 — Frontend trang quản lý tài khoản (`page/admin/account.tsx`)
- [ ] Nút "Đổi vai trò" ở mỗi dòng tài khoản (ẩn với tài khoản admin)
- [ ] Hộp xác nhận: chọn vai trò đích; ô nhập mã sinh viên khi chuyển sang sinh viên; ghi rõ "Người dùng sẽ phải đăng nhập lại"
- [ ] Hiện lỗi từ backend (409 có dữ liệu học tập, trùng email/mã) bằng tiếng Việt
- [ ] Sau khi đổi: tải lại danh sách (ID đã đổi)
- [ ] Bộ lọc "Mới đăng ký (7 ngày)" để admin tìm nhanh tài khoản mới
- [ ] Đổi **nhãn hiển thị** Admin / Editor / User → Quản trị / Giảng viên / Sinh viên (chỉ hiển thị, giá trị gửi API giữ nguyên)
- [ ] Kiểm chứng: `npm run lint`, `npm run build` pass; thử tay đổi một tài khoản sinh viên mới thành giảng viên rồi đăng nhập lại, vào được trang giảng viên

## Bước 4 — Test backend (`backend/tests/`)
- [ ] Sinh viên chưa có dữ liệu → giảng viên: 200, bản ghi nằm ở `lecturers`, không còn ở `students`
- [ ] Giảng viên chưa có lớp → sinh viên (có `studentCode`): 200
- [ ] Đăng nhập bằng mật khẩu cũ sau khi đổi: thành công, JWT mang vai trò mới
- [ ] Sinh viên đã vào lớp / giảng viên đã có lớp: 409, dữ liệu không đổi
- [ ] Không phải admin (giảng viên, sinh viên, không token): 401/403
- [ ] Đổi tài khoản admin hoặc sang vai trò admin: 400/403
- [ ] Email hoặc mã sinh viên trùng ở bảng đích: 409
- [ ] Lỗi giữa chừng → rollback, không mất tài khoản
- [ ] Kiểm chứng: `cd backend; python -m pytest tests` pass toàn bộ

## Bước 5 — Review
- [ ] Chạy agent `reviewer` trên diff: phân quyền, transaction, hợp đồng API frontend ↔ backend
- [ ] Sửa các vấn đề reviewer nêu, chạy lại test

---

## Ngoài phạm vi (ghi lại để cân nhắc sau)
- Hàng đợi duyệt tài khoản mới (khóa đến khi admin duyệt và chọn vai trò).
- Gộp ba bảng thành một bảng `accounts` có cột `role`.
- ~~Thu hồi JWT ngay khi đổi vai trò~~ → đã đưa vào Bước 0 (`token_version`).
- Đổi vai trò cho tài khoản đã có dữ liệu (cần chuyển hoặc lưu trữ dữ liệu cũ).
