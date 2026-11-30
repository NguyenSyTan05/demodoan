# Kế hoạch: giao diện co giãn (flex/responsive) theo từng màn hình và thiết bị

Thuộc `docs/KE_HOACH.md` (mục Phát sinh). Cùng quy ước tích: xong việc (đã kiểm bằng ảnh chụp/đo ở đủ cỡ màn hình, `tsc`, lint, build pass) thì đổi `- [ ]` thành `- [x]` kèm ngày và mã commit. Chưa thử bằng thiết bị hoặc trình giả lập thì **không tích**.

Cập nhật lần cuối: 2026-11-30 · Trạng thái: **mới là kế hoạch, chưa sửa CSS nào**

## 1. Hiện trạng (đã đo trong code)
- 45 file `*.module.css` + 8 file CSS thường, cộng Tailwind v4 (chủ yếu ở `app/room/*`, `components/room/*`). Hai cách viết cùng tồn tại.
- Điểm gãy (`@media`) **không thống nhất**: đang có hơn 15 giá trị `max-width` khác nhau (520, 560, 620, 640, 680, 760, 768, 840, 850, 900, 960…) và chỉ ba chỗ dùng `min-width`. Cùng một thiết bị có thể rơi vào bố cục khác nhau ở các trang khác nhau.
- File CSS lớn nhất và dễ vỡ: `dashboard_teacher.module.css` (26 KB), `class.module.css` (22 KB), `accountList.module.css` (20 KB), `tuongtac.module.css` (18 KB), `classroom.module.css` (17 KB), `studentDashboard.module.css` (16 KB), `chitiet.module.css` (15 KB), `landing.module.css` (14 KB).
- Phòng học (`app/room/LiveClassroomView.tsx`, `LecturerClassroomView.tsx`) dùng `lg:h-dvh lg:overflow-hidden` và nhiều `overflow-hidden`: khi màn hình thấp hoặc quay ngang, nội dung bị cắt thay vì cuộn.
- Lỗi người dùng đã báo (từ "Nhật ký đợt"): máy nhỏ hơn iPhone 14 Plus không vào được lớp; giao diện điện thoại bị đè nhau; không xem được phụ đề khi đang mở slide; chưa kéo chỉnh độ rộng giữa các khung; khung Question quá nhỏ.

## 2. Quyết định cần chốt trước khi sửa
1. **Cỡ màn hình nhỏ nhất phải dùng được:** đề xuất **360 px** (đa số Android), cố gắng không vỡ ở **320 px** (iPhone SE đời đầu) nhưng chấp nhận cuộn ngang nhẹ ở vài bảng.
2. **Bộ điểm gãy chuẩn** (đề xuất, mobile-first): `≥480` (điện thoại lớn), `≥768` (máy tính bảng), `≥1024` (laptop), `≥1440` (màn rộng). Mọi `@media` mới và cũ quy về bộ này.
3. **Phạm vi kéo chỉnh độ rộng khung:** chỉ máy tính (≥1024), có nhớ lựa chọn cho từng người dùng; điện thoại và máy tính bảng dùng bố cục xếp chồng/thẻ chuyển (tab), không kéo.
4. **Ưu tiên màn hình:** xem mục 4. Bạn có thể đổi thứ tự.

## 3. Ma trận thiết bị để kiểm (viewport, không cần máy thật cho lượt đầu)
| Nhóm | Kích thước (rộng × cao) | Đại diện |
|---|---|---|
| Điện thoại rất nhỏ | 320×568 | iPhone SE đời đầu |
| Điện thoại nhỏ | 360×640, 375×667 | Android phổ thông, iPhone SE 2/3 |
| Điện thoại thường | 390×844, 412×915 | iPhone 14, Pixel |
| Điện thoại lớn | 430×932 | iPhone 14 Plus (máy hiện vào được lớp) |
| Điện thoại quay ngang | 667×375, 844×390 | chiều cao thấp: dễ bị cắt nhất |
| Máy tính bảng | 768×1024, 1024×768 | iPad |
| Laptop | 1366×768, 1440×900 | máy lớp học phổ biến |
| Màn rộng / chiếu lên máy chiếu | 1920×1080 | giảng viên |

Mỗi màn hình trong mục 4 phải qua các kiểm tra: **không có cuộn ngang** (`scrollWidth ≤ innerWidth`), **không phần tử nào đè nhau/ra ngoài khung**, **nút bấm ≥ 40×40 px trên cảm ứng**, chữ ≥ 14 px, vùng cuộn dùng được bằng cảm ứng, và dùng `dvh` thay vì `vh` để thanh địa chỉ trình duyệt điện thoại không che nội dung (thêm `viewport-fit=cover` và `env(safe-area-inset-*)` cho tai thỏ).

## 4. Màn hình ưu tiên và việc cần làm
**Nhóm A — phòng học (ảnh hưởng demo, làm đầu tiên)**
- [x] A1. Phòng sinh viên (`LiveClassroomView`): điện thoại dọc xếp chồng slide → phụ đề → hỏi đáp, có thanh chuyển phần; **phụ đề luôn thấy được khi đang mở slide** (cố định dưới slide hoặc nổi); quay ngang dùng hai cột; bỏ `overflow-hidden` ở chỗ làm cắt nội dung. **Đã làm (2026-11-30, đo bằng Chrome giả lập 11 cỡ màn hình, chưa thử máy thật):** slide thấp hơn trên điện thoại, khung phụ đề dính đáy nên luôn thấy cùng slide; quay ngang dùng hai cột (slide trái, phụ đề phải); nút ≥36 px.
- [x] A2. Phòng giảng viên (`LecturerClassroomView`): thanh điều khiển dưới (mic, chat, bút…) gói gọn trên điện thoại (nút chính + menu "thêm"); khung phụ đề/chat không che slide. **Đã làm (2026-11-30, chưa thử máy thật):** thanh nút dưới không còn bị nén còn ~15 px mà cuộn ngang được với nút giữ 36 px; phần giữa cuộn trong khung (không bị cắt); quay ngang hai cột; sửa lỗi các phần tử ẩn (`sr-only`) làm trang cuộn ngang 561 px.
- [ ] A3. Vào lớp trên máy nhỏ: tái hiện lỗi "máy nhỏ hơn iPhone 14 Plus không vào được lớp" ở 320/360/375 (kiểm form nhập mã lớp, `ClassQrScanner`, nút Tham gia), tìm nguyên nhân gốc rồi sửa. **Làm một phần (2026-11-30), CHƯA TÍCH vì chưa xác định được nguyên nhân gốc:** (1) đã đo luồng Nhập mã / Quét QR → hộp thoại, Vào phòng học trong lớp, và vào `/room` của sinh viên ở 11 cỡ màn hình (320–1920) bằng Chrome giả lập: **không tái hiện được lỗi do bố cục** (mọi nút thấy được, bấm trúng, không bị che; lúc đầu báo "bị che" ở 320 px là báo oan do cách cuộn của script). (2) Giả thuyết còn lại là trình duyệt cũ trên điện thoại đời cũ: mã dùng `Array.at()` (chạy ở mỗi lần vẽ phòng sinh viên), `AbortSignal.timeout`, `<dialog>.showModal()` (hộp thoại nhập mã lớp) — thiếu ở Safari < 15.4 / Chrome < 103, gây trang trắng hoặc hộp thoại không mở. Đã thêm `lib/compat.ts` và thay các chỗ đó, chưa kiểm trên máy cũ thật. (3) Nút chạm nhỏ (EN/VI ~28×26, ô nhập mã ~21 px, nút đóng 31 px, "Xem chi tiết" 28 px…) đã nâng lên ≥40 px cho màn hình cảm ứng. **Cần thêm từ người dùng: mẫu điện thoại, phiên bản iOS/Android, trình duyệt và thông báo lỗi/ảnh chụp khi không vào được lớp.**
- [ ] A4. Khung Question/Hỏi đáp đủ lớn để đọc và trả lời (chiều cao tối thiểu, cuộn trong khung).
- [ ] A5. Kéo chỉnh độ rộng giữa slide / phụ đề / chat (chỉ ≥1024, lưu `localStorage`, có nút đặt lại).

**Nhóm B — vào hệ thống**
- [ ] B1. Landing, đăng nhập, đăng ký, quên mật khẩu (`landing.module.css`, `login.module.css`, `register.module.css`): form một cột trên điện thoại, không tràn ở 320.
- [ ] B2. Header/footer/sidebar chung (`components/shell/*`, `sidebar.module.css`): menu thu gọn trên điện thoại, không đè nội dung.

**Nhóm C — sinh viên**
- [ ] C1. Trang chủ/Dashboard sinh viên, Lớp của tôi, Hỏi đáp (`studentDashboard`, `studentClasses`, `studentQA`), Tài liệu, Lịch học: thẻ một cột, bảng chuyển dạng danh sách.

**Nhóm D — giảng viên và quản trị (chủ yếu dùng máy tính, làm sau)**
- [ ] D1. Dashboard giảng viên, Lớp học, Chi tiết lớp, Thời khóa biểu, Phiên học (`dashboard_teacher`, `class`, `chitiet`, `classroom`, `lichhoc`): bảng rộng cuộn ngang có chủ đích trong khung riêng; modal thêm/sửa lớp vừa màn hình nhỏ.
- [ ] D2. Trang quản trị (`accountList`, `tuongtac`, `dashboard`, `lop`): bảng cuộn ngang trong khung, bộ lọc xếp dọc trên điện thoại.

## 5. Cách làm (để mỗi bước kiểm được)
1. **Chuẩn hóa nền (một lần):** tạo `docs`/ghi chú quy ước điểm gãy; thêm biến cỡ chữ/khoảng cách dùng chung (`clamp()`); đặt `viewport-fit=cover`; rà `globals.css` (hiện đang có `overflow` toàn cục?).
2. **Công cụ đo tự động:** viết một script Playwright (cài ở `frontend`, không ở thư mục gốc) mở từng route ở từng viewport của mục 3, đặt token đăng nhập vào `localStorage`, chụp ảnh và in danh sách trang có cuộn ngang hoặc phần tử tràn khung. Ảnh lưu ngoài git (`frontend/.responsive-shots/`, thêm vào `.gitignore`). Chạy script **trước** khi sửa để có số liệu gốc, và **sau** mỗi nhóm.
3. **Sửa theo nhóm A → B → C → D**, mỗi nhóm một commit, mỗi commit đính kèm bảng "trước/sau" số trang tràn.
4. **Nguyên tắc sửa:** ưu tiên `flex-wrap`, `min-w-0`, `grid-template-columns: repeat(auto-fit, minmax(…))`, `clamp()`, `dvh`; tránh chiều rộng/chiều cao cố định bằng px; không dùng `overflow: hidden` để che lỗi; không đổi tên class hay cấu trúc ngoài phạm vi cần thiết (quy ước tên tiếng Việt trong `CLAUDE.md`).
5. **Thử trên thiết bị thật** ít nhất: một iPhone, một Android, một iPad hoặc máy tính bảng Android, một laptop 1366×768. Trình giả lập không bắt được hết lỗi thanh địa chỉ, bàn phím ảo, tai thỏ.

## 5b. Công cụ đo và kết quả nhóm A (2026-11-30)
- `npm run audit:responsive` (cần `npm run dev` đang chạy): mở trang xem trước `/dev-preview?view=student|lecturer` (dữ liệu giả, 404 khi build production) ở 11 viewport bằng Chrome/Edge có sẵn; giả lập API nên không chạm backend/DB. Thêm `--shots` để lưu ảnh vào `frontend/.responsive-shots/` (đã ignore), `--only student|lecturer` để chọn trang.
- Báo: cuộn ngang, phần tử tràn khung, vùng bị `overflow:hidden` cắt, nút/ô nhỏ hơn 32 px (không tính chân trang dùng chung thuộc nhóm B và công cụ dev của Next).
- Số liệu gốc (trước khi sửa): **0/22** cấu hình đạt (phòng sinh viên 11–12 nút nhỏ; phòng giảng viên 17–21 nút nhỏ và vùng bị cắt). Sau nhóm A: **22/22** đạt.
- Đã mở rộng đo thêm luồng sinh viên (`student-join-code`, `student-join-scan`, `student-classes`, `student-enter-room`): hiện **66/66** cấu hình đạt; script kiểm cả "phần tử thấy được, trong khung nhìn và bấm trúng".
- Giới hạn: đo trên dữ liệu giả và Chrome giả lập, chưa phát hiện được lỗi thanh địa chỉ/bàn phím ảo/tai thỏ của máy thật; chỉ đo hai màn phòng học (A3, A4, A5 và nhóm B–D chưa đo).

## 6. Cổng nghiệm thu
- [ ] Script đo: 0 trang ở nhóm A–C bị cuộn ngang hoặc tràn khung ở mọi viewport trong mục 3 (nhóm D chấp nhận bảng cuộn ngang có chủ đích).
- [ ] Người dùng thử tay phòng học trên điện thoại nhỏ và máy tính bảng: vào lớp được, xem được phụ đề khi mở slide, gửi và xóa câu hỏi được.
- [ ] `npm run lint`, `npx tsc --noEmit`, `npm run build` pass.

## 7. Rủi ro và ngoài phạm vi
- Sửa CSS cho 45 file một lúc dễ gây lỗi lan rộng: vì vậy làm theo nhóm, đo trước/sau, mỗi nhóm một commit.
- Chưa có test giao diện tự động nào trong dự án; script đo ở mục 5 là bước đầu, không thay thế thử tay.
- Ngoài phạm vi: thiết kế lại giao diện (màu, logo), chế độ tối/sáng, đa ngôn ngữ trong lớp, tính năng mới (danh sách người trong lớp, kick/mute).
