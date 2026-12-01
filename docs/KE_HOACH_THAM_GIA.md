# Kế hoạch: giao diện danh sách người tham gia trong lớp (tên + avatar)

Thuộc `docs/KE_HOACH.md` (mục "ƯU TIÊN HIỆN TẠI", việc 3). Quy ước tích như các kế hoạch khác. Cập nhật: 2026-12-01 · Trạng thái: **mới là kế hoạch, chưa code**.

Yêu cầu: danh sách sinh viên trong buổi học hiển thị **tên + avatar**; khi chưa có ảnh thì dùng **khung avatar mặc định chứa ảnh profile mặc định**.

## Hiện trạng (đã đọc code)
- Đã có bản đầu ở phòng giảng viên: `frontend/src/app/room/ParticipantsDialog.tsx` (làm cho tính năng kick) hiện tên, mã SV, chấm trạng thái, avatar là **chữ cái đầu** khi không có ảnh; làm mới 5 giây; có "Mời ra" / "Cho vào lại". API `GET /auth/lecturer/sessions/<sid>/participants` đã trả `avatarUrl`.
- Cột `students.avatar_url` và `lecturers.avatar_url` đã có trong `db.sql`, nhưng **chưa có chức năng nào cho người dùng đặt ảnh** (trang hồ sơ `ProfileSettingsPage.tsx` chỉ hiện chữ cái đầu; admin chỉ đọc). Nên hiện tại gần như mọi người sẽ dùng ảnh mặc định.
- `components/room/UserParticipant/UserParticipant.tsx` là bản mock cũ (Mute/Camera/Remove giả), không được import ở đâu: không dùng lại, chỉ dọn khi được đồng ý.
- Quy tắc ẩn danh của dự án: giảng viên thấy tên; sinh viên **không** thấy ai gửi câu hỏi.

## Quyết định (người dùng đã chốt 2026-12-01)
1. **Chỉ giảng viên thấy tên + avatar.** Sinh viên chỉ thấy **số lượng** người trong phòng (đúng nguyên tắc ẩn danh). Không làm API danh sách cho sinh viên.
2. **Ảnh profile mặc định:** một hình người (silhouette) **đồng nhất** cho mọi người, đặt trong khung tròn; **một bảng màu duy nhất** dùng chung cho cả danh sách (khung, nhãn trạng thái, nút) lấy từ các biến màu của giao diện hiện có, không mỗi chỗ một màu.
3. **Chưa làm chức năng chỉnh sửa hồ sơ / tải ảnh đại diện.** Chỉ hiển thị `avatar_url` nếu đã có sẵn trong DB, ngược lại dùng ảnh mặc định.

## Bước 1 — Thành phần Avatar dùng chung
- [ ] `frontend/src/components/room/Avatar.tsx`: props `name`, `src?`, `size`, `status?` (`in-room` | `left` | `kicked`); khung tròn, viền màu theo trạng thái lấy từ cùng một bộ biến màu; ảnh mặc định là SVG `frontend/public/avatars/default-profile.svg` (tự vẽ, không dùng ảnh bên ngoài)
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

## Bước 4 — Phía sinh viên (đã chốt: không làm danh sách)
- [ ] Hộp thoại/phần hiển thị phía sinh viên chỉ có **con số** "N bạn đang trong phòng"; kiểm tra không có tên/avatar/mã SV của người khác trong bất kỳ phản hồi API nào dành cho sinh viên

## Bước 5 — Thử tay
- [ ] Giảng viên mở danh sách khi có sinh viên có ảnh, không ảnh, ảnh hỏng; kiểm tra hiển thị trên điện thoại thật (Safari iPhone, Chrome Android)
- [ ] Sinh viên rời/bị mời ra → trạng thái đổi trong ≤ 5 giây

## Ngoài phạm vi (ghi lại để làm sau)
- Chỉnh sửa hồ sơ và tải ảnh đại diện lên (hồ sơ sinh viên/giảng viên), cắt/nén ảnh, lưu trữ file — đã chốt để sau.
- Hiện avatar ở các nơi khác (Q&A, chat) — Q&A phải giữ ẩn danh với sinh viên.
- Dọn `UserParticipant.tsx` (mock cũ) khi nhóm đồng ý.
