# Kế hoạch xử lý 7 mục tô đỏ trong góp ý của Duyên

Bản chỉnh sửa được của `docs/Duyen_plan.docx` (nguồn: `Duyen_test.docx`). Quy ước tích như các kế hoạch khác: làm xong và test pass thì đổi `- [ ]` thành `- [x]` kèm ngày và mã commit.

Cập nhật: 2026-12-02 · Trạng thái: **mới là kế hoạch, chưa code; chờ bạn điền mục "Ghi chú của bạn" bên dưới**

## Cách dùng file này
Bạn ghi thông tin vào các ô **"Trả lời / ghi chú"** ở mục 1 và dưới từng mục; mình đọc file này rồi mới bắt đầu code. Chỗ nào để trống mình sẽ dùng **mặc định** ghi bên cạnh (hoặc hỏi lại nếu là thông tin không đoán được như mục 3).

---

## 1. Ghi chú của bạn (thông tin mình cần để code)

### Q1 · Mục 3 — Room chưa vào được (bắt buộc trước khi làm mục 3)
Cần: các bước Duyên đã làm (tạo lớp → lên lịch → bắt đầu buổi → bấm gì), vai trò và tài khoản dùng, giờ xảy ra lỗi, thông báo hiển thị, ảnh chụp hoặc nội dung "kết quả test hôm trước" của Duyên. Ảnh 7 trong file gốc chỉ cho thấy màn hình "Buổi học chưa bắt đầu hoặc đã kết thúc".
- **Trả lời / ghi chú:**

### Q2 · Mục 4 — PPT
Chọn: **A** máy chủ tự đổi PPT/PPTX sang PDF khi tải lên (cần cài LibreOffice trên máy chạy dịch vụ) · **B** tạm chặn PPT và báo "hãy xuất sang PDF".
Mặc định nếu để trống: **A** (nhưng mình sẽ kiểm tra máy đã cài LibreOffice chưa, chưa có thì hỏi lại).
- **Trả lời / ghi chú:**

### Q3 · Mục 20 — Thu nhỏ room như Zoom
Chọn: **A** cửa sổ nhỏ nổi trong chính trang web (giữ micro, phụ đề, slide khi sang trang khác) · **B** Picture-in-Picture của trình duyệt (nhẹ hơn, chỉ phần slide).
Mặc định nếu để trống: **A**.
- **Trả lời / ghi chú:**

### Q4 · Mục 5 — Phóng to khi chiếu máy chiếu
Chỉ giảng viên, hay cả sinh viên? Máy chiếu của lớp thường độ phân giải bao nhiêu (nếu biết)?
Mặc định nếu để trống: cả hai vai trò; kiểm tra ở 1920×1080 và 1366×768.
- **Trả lời / ghi chú:**

### Q5 · Mục 7 — Tiếng Anh trong room
Ngôn ngữ lấy theo nút VI/EN ở thanh trên (như phòng sinh viên)? Có bản dịch tiếng Anh bạn muốn dùng sẵn cho các nút (Tham gia, Chia sẻ file, Tạo câu hỏi nhanh…) không?
Mặc định nếu để trống: theo nút VI/EN; mình tự dịch, bạn xem lại sau.
- **Trả lời / ghi chú:**

### Khác (bạn muốn thêm điều gì cho các mục dưới)
- **Ghi chú:**

---

## 2. Kế hoạch từng mục

### Nhóm A — Vào phòng và trình chiếu (làm trước)

**Mục 3 · Room chưa vào được** · cỡ M · chờ Q1
- Hiện trạng: ảnh 7 của Duyên cho thấy "Buổi học chưa bắt đầu hoặc đã kết thúc". Phòng giảng viên chỉ mở khi buổi ở trạng thái đang diễn ra; nghi ngờ buổi chưa được bắt đầu, đã tự đóng khi hết giờ, hoặc đường vào dùng nhầm mã buổi (**cần xác minh**).
- [ ] Tái hiện lỗi theo Q1; xác định nguyên nhân
- [ ] Tách rõ các trường hợp: chưa bắt đầu / đã kết thúc / bị hủy / mất kết nối / không phải giảng viên của lớp; mỗi trường hợp một thông báo có hướng dẫn và nút đúng việc (ví dụ "Bắt đầu buổi học")
- [ ] Nếu nguyên nhân là buổi tự đóng khi hết giờ: báo rõ lý do và cho tạo buổi mới
- [ ] Test backend cho từng trạng thái buổi; thử tay đủ luồng trên 2 trình duyệt

**Mục 5 · Phóng to khi chiếu máy chiếu** · cỡ M · chờ Q4
- Hiện trạng: slide hiện nhỏ giữa khung; khung phụ đề và thanh nút chiếm nhiều chỗ; chưa có nút toàn màn hình hay thu phóng (`app/room/LiveClassroomView.tsx`, `LecturerClassroomView.tsx`).
- [ ] Nút "Toàn màn hình" (Fullscreen API) và chế độ trình chiếu: ẩn khung phụ đề, thu gọn thanh nút, slide chiếm tối đa; ← → đổi trang, Esc thoát
- [ ] Thanh thu phóng (vừa khung, vừa chiều rộng, 125%, 150%…) có cuộn khi phóng to
- [ ] Dùng chung một thành phần cho phòng giảng viên và sinh viên
- [ ] Kiểm chứng: 1920×1080 và 1366×768, không cuộn ngang; `npm run audit:responsive`

**Mục 4 · Chia sẻ PPT không hiện** · cỡ M–L · chờ Q2
- Hiện trạng: ô chọn file và backend đã nhận `.ppt/.pptx` (`routes/giangvien/classroom/chitiet.py`), nhưng ghi chú của Duyên nói hiện chỉ hiển thị Word và PDF (**cần xác minh** phần hiển thị).
- [ ] Phương án A: đổi PPT/PPTX sang PDF khi tải lên bằng LibreOffice chạy ngầm, dùng lại đường PDF có sẵn; giới hạn dung lượng và thời gian; lỗi đổi file phải báo rõ, không treo màn hình
- [ ] Phương án B: chặn chọn PPT và báo cách xuất PDF
- [ ] Kiểm chứng: 3 file PPTX thật (có ảnh, biểu đồ, 30+ trang)

**Mục 6 · Bút không hiện bên sinh viên** · cỡ M–L
- Hiện trạng: phòng sinh viên có lớp vẽ riêng (`SlideAnnotation`) cho chính sinh viên; chưa thấy nét vẽ của giảng viên được gửi đi (**cần xác minh**).
- [ ] Gửi nét vẽ của giảng viên qua kênh slide của ai-service: tọa độ chuẩn hóa theo kích thước slide, theo từng trang; sinh viên chỉ xem
- [ ] Nút xóa nét; tự xóa khi đổi trang; giới hạn số nét; sinh viên vào muộn nhận lại nét của trang hiện tại
- [ ] Chỉ giảng viên của buổi được gửi nét (kiểm quyền phòng); test quyền cho ai-service
- [ ] Kiểm chứng: hai trình duyệt, sinh viên thấy trong dưới 1 giây

### Nhóm B — Giao diện trong room

**Mục 7 · Room và câu hỏi nhanh chưa có tiếng Anh** · cỡ M · chờ Q5
- Hiện trạng: thanh nút, hộp "Phát câu hỏi nhanh", danh sách người tham gia và "Mời ra" đều là chữ cố định tiếng Việt; phòng sinh viên đã dùng hàm `t(vi, en)`.
- [ ] Dùng chung cơ chế dịch (`lib/language.ts`, hàm `t`) cho `LecturerClassroomView`, `LecturerQuickPoll`, `ParticipantsDialog` và thông báo lỗi
- [ ] Kiểm tra chữ tiếng Anh dài không làm vỡ nút trên điện thoại
- [ ] Test tự động đếm chuỗi tiếng Việt còn sót; `npm run audit:responsive`

**Mục 8 · Khung câu hỏi nhanh di chuyển được** · cỡ M
- Hiện trạng: khung "CÂU HỎI NHANH" (`LecturerPollStage` trong `app/room/LecturerQuickPoll.tsx`) nổi cố định, che giữa slide.
- [ ] Kéo bằng chuột và cảm ứng (kéo ở thanh tiêu đề), nhớ vị trí, không kéo ra ngoài màn hình
- [ ] Nút "Đưa về vị trí mặc định" và nút thu nhỏ; hỗ trợ phím mũi tên
- [ ] Khi đổi cỡ hoặc xoay màn hình, tự kéo khung trở lại vùng nhìn
- [ ] Kiểm chứng: chuột, cảm ứng, xoay màn hình; audit 11 cỡ

### Nhóm C — Thu nhỏ room

**Mục 20 · Thu nhỏ room như Zoom** · cỡ L (rủi ro cao nhất, làm sau cùng) · chờ Q3
- Hiện trạng: room là trang riêng (`/room`); rời trang là mất kết nối micro, phụ đề và kênh slide.
- [ ] Nâng trạng thái room (WebSocket, micro, phụ đề) lên mức toàn ứng dụng; sang trang khác thì room thu thành cửa sổ nhỏ nổi (slide, trạng thái micro, nút Mở lại / Thoát), kéo được như mục 8
- [ ] Chỉ một room tại một thời điểm; cảnh báo khi đóng tab lúc đang có buổi; có cờ cấu hình để tắt
- [ ] Kiểm chứng: rời room, đi qua 3 trang khác, quay lại; micro và phụ đề không đứt

---

## 3. Thứ tự làm đề xuất
1. Mục 3 (tái hiện rồi sửa) — cần Q1
2. Mục 5 (phóng to, chế độ trình chiếu)
3. Mục 4 (PPT) — cần Q2
4. Mục 6 (bút) — sau mục 5 vì dùng chung khung slide
5. Mục 7 rồi mục 8
6. Mục 20 — sau cùng

## 4. Rủi ro
- Mục 3 và 6 chưa rõ nguyên nhân gốc: cần thông tin tái hiện, không sửa dựa trên đoán.
- Mục 4 phương án A cần LibreOffice trên máy chạy dịch vụ.
- Mục 20 dễ gây lỗi dây chuyền (micro, phụ đề, kênh slide): làm riêng, có cờ tắt.
- Mục 5, 6, 8 dùng chung khung slide: làm đúng thứ tự trên để tránh sửa trùng.
- Thử tay trên iPhone, Android và máy chiếu cần nhờ nhóm.

## 5. Tạm hoãn (không tô đỏ trong file của Duyên)
Mục 1, 2, 9–19: sao chép link, nút "Vào lớp", hồ sơ cá nhân (giảng viên và sinh viên), logo về trang chủ, lớp đang diễn ra nổi bật, khung phản hồi sinh viên, hiện mật khẩu ở đăng nhập, nội dung địa chỉ, xóa chữ ClassBridge ở menu, trang Cài đặt. Danh sách đầy đủ trong `Duyen_test.docx`.
