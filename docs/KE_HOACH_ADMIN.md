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
- ~~Không cần migration.~~ **Đổi 2026-12-01:** cần migration 011 (lịch sử đổi vai trò, `token_version`) — xem Bước 0.

## Bổ sung 2026-12-01: kiểm tra thêm / sửa / xóa hiện có (đã đọc `admin_accounts.py`)
Đã có và dùng được: liệt kê/lọc/sắp xếp, `POST` tạo (chọn vai trò, kiểm email/SĐT/mã), `PATCH` sửa (họ tên, email, SĐT, mã, trạng thái, đặt mật khẩu), `DELETE`.
Lỗ hổng phải vá trước khi cho dùng rộng:
- **`DELETE` là xóa cứng, không có bảo vệ nào:** admin xóa được **chính mình** hoặc **admin cuối cùng** (hệ thống không còn ai quản trị); xóa sinh viên kéo theo `ON DELETE CASCADE` xóa thành viên lớp, tham gia buổi, câu hỏi…; xóa giảng viên bị `RESTRICT` nên chỉ báo 409 chung chung.
- **Tắt tài khoản (Inactive) / xóa không có hiệu lực ngay:** JWT còn dùng được đến khi hết hạn (không có danh sách chặn token), chỉ việc đăng nhập mới kiểm `is_active`.
- **Email trùng giữa ba bảng chưa bị chặn ở DB** (`UNIQUE` chỉ trong từng bảng) nên cùng một email có thể tồn tại cả ở `lecturers` và `students`; code chỉ kiểm lúc tạo, có đua (race) khi hai request song song.
- **Không có lịch sử đổi vai trò:** vì đổi vai trò = đổi ID (chuyển sang bảng khác) và `audit_logs` chỉ khóa ngoại tới ID hiện tại, dấu vết về tài khoản cũ sẽ mất nếu không lưu riêng.
- Nhãn trong giao diện còn là `Admin / Editor / User` (xem Bước 3).

## Quyết định thiết kế bổ sung (mặc định, cần nhóm xác nhận)
1. **Xóa:** chỉ xóa cứng khi tài khoản **chưa có dữ liệu** (và không phải chính mình / admin cuối cùng). Có dữ liệu → từ chối 409 kèm lý do và gợi ý **"Vô hiệu hóa"**. (Phương án khác: xóa mềm bằng cột `deleted_at` — phức tạp hơn vì ba bảng và các truy vấn danh sách.)
2. **Vô hiệu hóa / xóa có hiệu lực ngay:** thêm cột `token_version` ở ba bảng, đưa vào JWT lúc đăng nhập và kiểm ở mỗi request (hoặc kiểm `is_active` + `token_version` trong một truy vấn cache vài giây). Đổi vai trò, đổi mật khẩu, vô hiệu hóa → tăng `token_version`, mọi phiên cũ bị 401. (Phương án nhẹ hơn: chỉ kiểm `is_active`, chấp nhận token cũ còn sống tới khi hết hạn.)
3. **Quy tắc bắt buộc:** không xóa/vô hiệu hóa/hạ vai trò **chính mình**; không để hệ thống **không còn admin hoạt động**.
4. **Gán vai trò admin cho người khác:** mặc định **không** làm qua giao diện (rủi ro leo thang quyền); chỉ giảng viên ↔ sinh viên. Nếu cần admin mới thì tạo bằng chức năng "Thêm tài khoản" (có mật khẩu) như hiện tại.
5. Email là duy nhất **trên cả ba bảng** (kiểm trong cùng transaction, khóa tư vấn theo email để tránh đua).

## Bước 0 — Cập nhật DB (migration 011) — làm đầu tiên
- [ ] `backend/migrations/011_account_admin.sql` (cập nhật cả `db.sql`, `schema_features.OPTIONAL_SCHEMA`):
  - bảng **`account_role_changes`**: `change_id`, `old_role`, `new_role`, `old_account_id UUID`, `new_account_id UUID`, `email`, `full_name`, `changed_by_admin_id` (FK `ON DELETE SET NULL`), `reason`, `created_at`; chỉ thêm, không sửa
  - cột **`token_version INTEGER NOT NULL DEFAULT 0`** ở `admins`, `lecturers`, `students` (nếu chọn quyết định bổ sung số 2)
  - (tùy chọn) chỉ mục `lower(email)` trên từng bảng để kiểm trùng email nhanh
- [ ] Mã chạy được khi chưa áp migration (kiểm bằng `schema_features`): đổi vai trò / xóa an toàn trả 503 `account_admin_unavailable`, các chức năng cũ vẫn chạy
- [ ] Kiểm chứng: `test_schema_migrations.py` pass trên SQLite; **áp lên DB Neon dùng chung chỉ sau khi hỏi người dùng** (migration 010 cũng đang chờ áp)

## Bước 0b — Vá thêm / sửa / xóa hiện có
- [ ] `DELETE`: chặn xóa chính mình và admin hoạt động cuối cùng (409/403 có mã lỗi rõ); chặn khi có dữ liệu (liệt kê loại dữ liệu: lớp, thành viên lớp, buổi học…) và gợi ý vô hiệu hóa; ghi nhật ký
- [ ] `PATCH`/`POST`: kiểm email duy nhất trên cả ba bảng trong transaction (khóa tư vấn theo email); ghi nhật ký mọi thay đổi trạng thái/mật khẩu/email
- [ ] Vô hiệu hóa / đặt lại mật khẩu → tăng `token_version`; `get_jwt` kiểm `token_version` (và `is_active`) → 401 `session_revoked`; ai-service vẫn dựa vào `/auth/sessions/<sid>/access` nên cũng bị chặn
- [ ] Test: không tự xóa mình; không xóa admin cuối; xóa tài khoản có dữ liệu → 409; vô hiệu hóa → token cũ bị 401; email trùng chéo bảng → 409; `test_route_auth_coverage.py` pass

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
