# Kế hoạch: giao diện danh sách người tham gia trong lớp (tên + avatar)

Thuộc `docs/KE_HOACH.md` (mục "ƯU TIÊN HIỆN TẠI", việc 3). Quy ước tích như các kế hoạch khác. Cập nhật: 2026-12-01 · Trạng thái: **mới là kế hoạch, chưa code**.

Yêu cầu: danh sách sinh viên trong buổi học hiển thị **tên + avatar**; khi chưa có ảnh thì dùng **khung avatar mặc định chứa ảnh profile mặc định**.

## Hiện trạng (đã đọc code)
- Đã có bản đầu ở phòng giảng viên: `frontend/src/app/room/ParticipantsDialog.tsx` (làm cho tính năng kick) hiện tên, mã SV, chấm trạng thái, avatar là **chữ cái đầu** khi không có ảnh; làm mới 5 giây; có "Mời ra" / "Cho vào lại". API `GET /auth/lecturer/sessions/<sid>/participants` đã trả `avatarUrl`.
- Cột `students.avatar_url` và `lecturers.avatar_url` đã có trong `db.sql`, nhưng **chưa có chức năng nào cho người dùng đặt ảnh** (trang hồ sơ `ProfileSettingsPage.tsx` chỉ hiện chữ cái đầu; admin chỉ đọc). Nên hiện tại gần như mọi người sẽ dùng ảnh mặc định.
- `components/room/UserParticipant/UserParticipant.tsx` là bản mock cũ (Mute/Camera/Remove giả), không được import ở đâu: không dùng lại, chỉ dọn khi được đồng ý.
- Quy tắc ẩn danh của dự án: giảng viên thấy tên; sinh viên **không** thấy ai gửi câu hỏi.

## Quyết định cần bạn xác nhận (đề xuất mặc định ở đầu mỗi mục)
1. **Ai xem được danh sách có tên + avatar?** Đề xuất: **chỉ giảng viên**. Sinh viên chỉ thấy số lượng ("24 bạn đang trong phòng") để không phá nguyên tắc ẩn danh. Phương án khác: sinh viên cũng thấy tên + avatar của nhau (kiểu lớp học trực tuyến thông thường) — cần sửa quy tắc ẩn danh và thêm API cho sinh viên.
2. **Ảnh profile mặc định:** đề xuất một hình **người (silhouette) đồng nhất** trong khung tròn, màu khung theo trạng thái (xanh: trong phòng, xám: đã rời, đỏ: bị mời ra). Phương án khác: chữ cái đầu như hiện tại, hoặc màu nền sinh theo tên.
3. **Có làm chức năng tải ảnh đại diện lên không?** Đề xuất: **chưa** trong đợt này (cần lưu trữ file, kiểm tra loại/kích thước, quyền riêng tư). Đợt này chỉ hiển thị đúng `avatar_url` nếu đã có và dùng ảnh mặc định khi không có/lỗi. Tải ảnh lên ghi vào mục "Ngoài phạm vi".

## Bước 1 — Thành phần Avatar dùng chung
- [ ] `frontend/src/components/room/Avatar.tsx`: props `name`, `src?`, `size`, `status?` (`in-room` | `left` | `kicked`); khung tròn có viền màu theo trạng thái; ảnh mặc định là SVG `frontend/public/avatars/default-profile.svg` (tự vẽ, không dùng ảnh bên ngoài)
- [ ] Ảnh lỗi/không tải được (`onError`) tự đổi sang ảnh mặc định; `alt` là tên người; trạng thái luôn có **chữ** đi kèm (không chỉ dựa vào màu)
- [ ] Dùng thẻ `<img>` với `referrerPolicy="no-referrer"`, `loading="lazy"`, `decoding="async"`, kích thước cố định (không nhảy bố cục)
- [ ] Kiểm chứng: `tsc`, lint

## Bước 2 — Backend: làm sạch `avatarUrl`
- [ ] Trong `routes/giangvien/classroom/participants.py`: chỉ trả `avatarUrl` nếu là `https://` (hoặc đường dẫn nội bộ `/avatars/...`) và dài ≤ 500 ký tự; ngược lại trả `null` (chặn `javascript:`, `data:`, URL kỳ lạ)
- [ ] Test: URL hợp lệ giữ nguyên, `javascript:`/`data:`/quá dài/chuỗi rỗng → `null`; vẫn không trả email

## Bước 3 — Giao diện danh sách (phòng giảng viên)
- [ ] `ParticipantsDialog.tsx` dùng `Avatar`; hàng hiển thị: avatar + tên + mã SV + nhãn trạng thái bằng chữ
- [ ] Sắp xếp: đang trong phòng → đã rời → đã bị mời ra; trong cùng nhóm theo tên (tiếng Việt, `localeCompare("vi")`)
- [ ] Đầu hộp thoại có đếm: "Trong phòng N · Đã rời M · Đã mời ra K"
- [ ] Lớp lớn (≥ 20 người): ô tìm theo tên/mã SV; danh sách cuộn trong hộp thoại (không làm tràn màn hình); từ ~200 người mới cần ảo hóa danh sách (chưa làm trừ khi đo thấy chậm)
- [ ] Trạng thái rỗng, đang tải, lỗi giữ nguyên như bản hiện tại
- [ ] Kiểm chứng: `tsc`, lint, build; `npm run audit:responsive` với mock 100 sinh viên (có người không ảnh, có URL ảnh hỏng) ở 11 cỡ màn hình

## Bước 4 — (Chỉ khi chọn phương án sinh viên cũng thấy danh sách) phía sinh viên
- [ ] API cho sinh viên trong buổi (kiểm vai trò + là thành viên buổi), chỉ trả tên hiển thị + `avatarUrl`, không mã SV, không email
- [ ] Hộp thoại phía sinh viên dùng `Avatar`; bản mặc định (phương án 1) chỉ hiện số lượng và không cần bước này
- [ ] Cập nhật quy tắc ẩn danh trong `CLAUDE.md` nếu đổi

## Bước 5 — Thử tay
- [ ] Giảng viên mở danh sách khi có sinh viên có ảnh, không ảnh, ảnh hỏng; kiểm tra hiển thị trên điện thoại thật (Safari iPhone, Chrome Android)
- [ ] Sinh viên rời/bị mời ra → trạng thái đổi trong ≤ 5 giây

## Ngoài phạm vi (ghi lại để làm sau)
- Tải ảnh đại diện lên (hồ sơ sinh viên/giảng viên), cắt/nén ảnh, lưu trữ file.
- Hiện avatar ở các nơi khác (Q&A, chat) — Q&A phải giữ ẩn danh với sinh viên.
- Dọn `UserParticipant.tsx` (mock cũ) khi nhóm đồng ý.
