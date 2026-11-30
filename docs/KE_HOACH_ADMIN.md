# Kế hoạch: Admin gán vai trò cho tài khoản (giảng viên / sinh viên)

Thuộc `docs/KE_HOACH.md` — Giai đoạn 2b. Cùng quy ước tích: xong việc (code + test pass) thì đổi `- [ ]` thành `- [x]` kèm ngày và mã commit. Việc bị bỏ thì `~~gạch~~` kèm lý do.

Cập nhật lần cuối: 2026-11-29

## Mục tiêu
Admin đổi được vai trò của một tài khoản đã đăng ký (thường là tài khoản tự đăng ký, mặc định là sinh viên) thành giảng viên, hoặc ngược lại, ngay trong trang quản lý tài khoản. Không cần xóa rồi tạo lại.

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
- Người được đổi vai trò phải đăng nhập lại.
- Không cần migration.

---

## Bước 1 — Backend: endpoint đổi vai trò
- [ ] `POST /auth/admin/accounts/<id>/role`, chỉ admin (`role_required(ADMIN_ROLE)`), body `{"role": "lecturer" | "student", "studentCode"?: "<11 chữ số>"}`
- [ ] Từ chối: tài khoản admin; vai trò đích = vai trò hiện tại; vai trò đích không hợp lệ; thiếu/sai `studentCode` khi chuyển sang sinh viên (400)
- [ ] Kiểm tra dữ liệu phụ thuộc, có thì 409 "Tài khoản đã có dữ liệu học tập, không thể đổi vai trò":
  - Sinh viên: `class_members`, `student_sessions`, `questions` (qua `student_sessions`), chatbot, tài liệu đã tải, …
  - Giảng viên: `classes`, `sessions`, các bảng `RESTRICT`
- [ ] Kiểm tra email/SĐT/`student_code` không trùng ở bảng đích (409)
- [ ] Trong **một transaction**: chèn bản ghi mới vào bảng đích, xóa bản ghi cũ; lỗi ở bất kỳ bước nào thì rollback
- [ ] Ghi nhật ký qua `audit_service` (ai đổi, đổi từ gì sang gì, tài khoản nào)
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
- Thu hồi JWT ngay khi đổi vai trò (hiện chỉ dựa vào token hết hạn / đăng nhập lại).
- Đổi vai trò cho tài khoản đã có dữ liệu (cần chuyển hoặc lưu trữ dữ liệu cũ).
