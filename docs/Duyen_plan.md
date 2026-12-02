# Kế hoạch xử lý 7 mục tô đỏ trong góp ý của Duyên

Bản chỉnh sửa được của `docs/Duyen_plan.docx` (nguồn: `Duyen_test.docx`). Quy ước tích như các kế hoạch khác: làm xong và test pass thì đổi `- [ ]` thành `- [x]` kèm ngày và mã commit.

Cập nhật: 2026-12-02 · Trạng thái: **Cả 3 nhóm (mục 3–8 và 20) đã code và commit 2026-12-02; migration 011 đã áp lên Neon; người dùng đã thử tay nhóm A + B; **test ai-service tổng đã chạy (2026-12-02): 432 pass + 2 xfail, 1 test cũ sai thứ tự đã sửa, chạy lại auth + qa: 235 pass**; còn: thử tay mục 20 (micro/phụ đề khi thu nhỏ, điện thoại)**

## Cách dùng file này
Bạn ghi thông tin vào các ô **"Trả lời / ghi chú"** ở mục 1 và dưới từng mục; mình đọc file này rồi mới bắt đầu code. Chỗ nào để trống mình sẽ dùng **mặc định** ghi bên cạnh (hoặc hỏi lại nếu là thông tin không đoán được như mục 3).

---

## 1. Ghi chú của bạn (thông tin mình cần để code)

### Q1 · Mục 3 — Room chưa vào được (bắt buộc trước khi làm mục 3)
Cần: các bước Duyên đã làm (tạo lớp → lên lịch → bắt đầu buổi → bấm gì), vai trò và tài khoản dùng, giờ xảy ra lỗi, thông báo hiển thị, ảnh chụp hoặc nội dung "kết quả test hôm trước" của Duyên. Ảnh 7 trong file gốc chỉ cho thấy màn hình "Buổi học chưa bắt đầu hoặc đã kết thúc".
- **Trả lời / ghi chú:**
Đã tìm nguyên nhân và đã fix chủ yếu ở bước tạo lịch kick chọn ofline nên không mở lớp được
### Q2 · Mục 4 — PPT
Chọn: **A** máy chủ tự đổi PPT/PPTX sang PDF khi tải lên (cần cài LibreOffice trên máy chạy dịch vụ) · **B** tạm chặn PPT và báo "hãy xuất sang PDF".
Mặc định nếu để trống: **A** (nhưng mình sẽ kiểm tra máy đã cài LibreOffice chưa, chưa có thì hỏi lại).
- **Trả lời / ghi chú:**
B
### Q3 · Mục 20 — Thu nhỏ room như Zoom
Chọn: **A** cửa sổ nhỏ nổi trong chính trang web (giữ micro, phụ đề, slide khi sang trang khác) · **B** Picture-in-Picture của trình duyệt (nhẹ hơn, chỉ phần slide).
Mặc định nếu để trống: **A**.
- **Trả lời / ghi chú:**
A
### Q4 · Mục 5 — Phóng to khi chiếu máy chiếu
Chỉ giảng viên, hay cả sinh viên? Máy chiếu của lớp thường độ phân giải bao nhiêu (nếu biết)?
Mặc định nếu để trống: cả hai vai trò; kiểm tra ở 1920×1080 và 1366×768.
- **Trả lời / ghi chú:**
Giảng viên và cả sinh viên có quyền phóng to nhưng sinh viên và giảng viên không được phép thấy sự thay đổi lẫn nhau tránh tình trạng xuly nhiều tác vụ
### Q5 · Mục 7 — Tiếng Anh trong room
Ngôn ngữ lấy theo nút VI/EN ở thanh trên (như phòng sinh viên)? Có bản dịch tiếng Anh bạn muốn dùng sẵn cho các nút (Tham gia, Chia sẻ file, Tạo câu hỏi nhanh…) không?
Mặc định nếu để trống: theo nút VI/EN; mình tự dịch, bạn xem lại sau.
- **Trả lời / ghi chú:**
Nên lấy theo thanh như sinh viên 
### Q6 · Mục 4 — Ghi nhớ file đang trình chiếu (câu hỏi mới 2026-12-02)
Để tải lại trang hoặc khởi động lại ai-service vẫn phát lại đúng file đang chiếu, cần lưu "file đang chiếu" của mỗi buổi. Chọn: **A** thêm một cột vào DB (migration mới, cột `presenting_file_id` ở bảng `sessions`; mình sẽ hỏi trước khi áp lên Neon) · **B** không đổi DB: nhớ trong ai-service, khởi động lại ai-service thì giảng viên phải chọn lại file.
Mặc định nếu để trống: **A**.
- **Trả lời / ghi chú:**
A
### Q7 · Mục 4 — Word/PPT trong danh sách học liệu
Word/PPT vẫn được **tải lên làm học liệu** (sinh viên xem/tải ở trang tài liệu) nhưng **không trình chiếu** được, đúng không? Hay chặn hẳn không cho tải Word/PPT trong phòng học?
Mặc định nếu để trống: vẫn cho tải làm học liệu, chỉ không trình chiếu.
- **Trả lời / ghi chú:**
mình đồng ý khi giảng viên muốn share định dạng khác nên đổi qua share màn hình sẽ ok hơn
### Khác (bạn muốn thêm điều gì cho các mục dưới)
- **Ghi chú:**

---

## 2. Kế hoạch từng mục

### Nhóm A — Vào phòng và trình chiếu (làm trước)

**Mục 3 · Room chưa vào được** · cỡ S · Q1: nhóm đã tìm ra nguyên nhân (lúc tạo lịch chọn hình thức **trực tiếp/offline** nên không mở được phòng online) và đã xử lý
- Hiện trạng: ảnh 7 của Duyên cho thấy "Buổi học chưa bắt đầu hoặc đã kết thúc". Phòng giảng viên chỉ mở khi buổi ở trạng thái đang diễn ra; nghi ngờ buổi chưa được bắt đầu, đã tự đóng khi hết giờ, hoặc đường vào dùng nhầm mã buổi (**cần xác minh**).
- [x] (2026-12-02, nhóm tự tìm) Xác định nguyên nhân: buổi được lên lịch ở hình thức trực tiếp nên phòng online không mở
- [x] (2026-12-02, 73dac02) Phòng không mở vì buổi là trực tiếp: hiện thông báo nói rõ lý do ("Buổi này được lên lịch học trực tiếp…") và chỉ chỗ đổi hình thức, thay cho câu chung "Buổi học chưa bắt đầu hoặc đã kết thúc"
- [x] (2026-12-02, 73dac02) Tách rõ các trường hợp (đã làm: chưa bắt đầu / trực tiếp / đã kết thúc; mất kết nối và không phải giảng viên đã có thông báo riêng): chưa bắt đầu / đã kết thúc / bị hủy / mất kết nối / không phải giảng viên của lớp; mỗi trường hợp một thông báo có hướng dẫn và nút đúng việc (ví dụ "Bắt đầu buổi học")
- [ ] Nếu nguyên nhân là buổi tự đóng khi hết giờ: báo rõ lý do và cho tạo buổi mới
- [ ] Test backend cho từng trạng thái buổi; thử tay đủ luồng trên 2 trình duyệt

**Mục 5 · Phóng to khi chiếu máy chiếu** · cỡ M · Q4: cả giảng viên và sinh viên được phóng to; **mỗi người chỉ đổi trên máy của mình, không đồng bộ cho người khác**
- Hiện trạng: slide hiện nhỏ giữa khung; khung phụ đề và thanh nút chiếm nhiều chỗ; chưa có nút toàn màn hình hay thu phóng (`app/room/LiveClassroomView.tsx`, `LecturerClassroomView.tsx`).
- [x] (2026-12-02, 4a6f347 + 73dac02) Nút "Toàn màn hình" (Fullscreen API) và chế độ trình chiếu: ẩn khung phụ đề, thu gọn thanh nút, slide chiếm tối đa; ← → đổi trang, Esc thoát
- [x] (2026-12-02, 4a6f347) Thanh thu phóng (vừa khung, vừa chiều rộng, 125%, 150%…) có cuộn khi phóng to
- [x] (2026-12-02, 4a6f347) Dùng chung một thành phần cho phòng giảng viên và sinh viên; trạng thái phóng to chỉ ở trình duyệt của từng người (không gửi qua WebSocket, không lưu máy chủ)
- [ ] Kiểm chứng: 1920×1080 và 1366×768, không cuộn ngang; `npm run audit:responsive`

**Mục 4 · Chia sẻ file và đổi file trình chiếu** · cỡ M · Q2: **B** (không trình chiếu PPT/Word) · Q6: **A** (lưu file đang chiếu vào DB) · Q7: Word/PPT vẫn tải làm học liệu, muốn trình chiếu định dạng khác thì **chia sẻ màn hình** · **mở rộng 2026-12-02 theo yêu cầu người dùng**
- Lỗi người dùng báo: đang trình chiếu một PDF, bấm "Chia sẻ file" chọn file **Word** thì file được tải lên nhưng **slide không đổi**; chọn **PDF** thì slide đổi.
- Nguyên nhân (đã đọc code):
  - `LecturerClassroomView.tsx` → `shareFile()`: mọi file đều được lưu vào học liệu của buổi (`POST …/materials`), nhưng **chỉ PDF** được gửi tiếp sang ai-service (`POST /api/v1/slides/file`) để cả phòng trình chiếu. Word/PPT chỉ được lưu, thông báo "Đã lưu file vào học liệu của buổi học" dễ bị hiểu nhầm là đã chia sẻ.
  - Khung trình chiếu ưu tiên slide của ai-service; ảnh xem trước học liệu chỉ hiện khi chưa có slide nào, nên sau khi đã chiếu PDF thì file Word mới tải không hiện.
  - Trình duyệt chỉ hiển thị được PDF thành từng trang slide; Word/PPT phải đổi sang PDF trên máy chủ (cần LibreOffice, chưa cài) nên đợt này không trình chiếu được.
  - Backend chỉ trả **một** học liệu (file tải lên mới nhất, `_get_lecture_material` … `LIMIT 1`), và khi tải lại trang, phòng tự phát lại file mới nhất **nếu là PDF**. Tải một file Word sau cùng thì lần tải lại trang không phát lại PDF đang chiếu.
- Cách làm: **tách hai việc "Lưu học liệu" và "Trình chiếu"**
  - [x] (2026-12-02, 73dac02) Nút **"Tải học liệu"**: nhận PDF, Word, PPT, ODT, ODP (≤ 20 MB) như hiện tại, chỉ lưu vào học liệu của buổi, thông báo rõ "Đã lưu vào học liệu (không thay đổi slide đang chiếu)"
  - [x] (2026-12-02, 73dac02 + 20af784) Nút **"Đổi file trình chiếu"**: mở danh sách các file của buổi (tên, loại, giờ tải, nhãn "Đang chiếu"); chọn một **PDF** để chiếu cho cả phòng mà không phải tải lại; có ô "Tải PDF mới và chiếu ngay"
  - [x] (2026-12-02, 73dac02) Chọn Word/PPT trong danh sách: nút chiếu bị khóa, kèm hướng dẫn "Chỉ trình chiếu được PDF. Muốn trình chiếu file này, hãy **chia sẻ màn hình** (mở file trên máy rồi bấm Chia sẻ màn hình) hoặc xuất sang PDF rồi tải lên" và **nút mở Chia sẻ màn hình ngay** (Q2 = B, Q7)
  - [x] (2026-12-02, 73dac02 + b7e49a4) Khi đổi file: về trang 1, xóa nét bút của file cũ (mục 6), sinh viên tự chuyển theo qua kênh slide có sẵn; thông báo "Đang chiếu: <tên file>"
  - [x] (2026-12-02, 20af784) Backend: `GET …/sessions/<sid>/materials?all=1` — làm thành `GET …/materials/files` và `PUT …/presenting`; chiếu file đã lưu do trình duyệt lấy PDF từ Flask rồi gửi sang ai-service trả **danh sách** file của buổi (chỉ giảng viên của buổi); API "chiếu file đã có" lấy file PDF đã lưu rồi gửi sang ai-service, không bắt tải lại từ máy giảng viên
  - [x] (2026-12-02, 20af784) Ghi nhớ **file đang chiếu** (Q6 = A) — **migration 011 đã áp lên Neon 2026-12-02 theo yêu cầu của người dùng** (kiểm lại: cột `sessions.presenting_file_id` kiểu uuid, 0 buổi đang có file chiếu): migration mới thêm `sessions.presenting_file_id` (FK `lecture_files`, `ON DELETE SET NULL`), cập nhật `db.sql` và `schema_features`; mã vẫn chạy khi chưa áp (khi đó quay về cách cũ: phát lại PDF mới nhất). **Hỏi người dùng trước khi áp lên Neon.** Tải lại trang hoặc khởi động lại ai-service thì phát lại đúng file này
  - [ ] Kiểm chứng: đang chiếu PDF A → tải Word: slide vẫn là A và thông báo rõ; chọn PDF B trong danh sách → cả phòng (2 trình duyệt) chuyển sang B, về trang 1; tải lại trang giảng viên → vẫn là B; test backend cho danh sách và quyền; audit hộp thoại danh sách ở 11 cỡ màn hình

**Mục 6 · Bút không hiện bên sinh viên** · cỡ M–L
- Hiện trạng: phòng sinh viên có lớp vẽ riêng (`SlideAnnotation`) cho chính sinh viên; chưa thấy nét vẽ của giảng viên được gửi đi (**cần xác minh**).
- [x] (2026-12-02, b7e49a4 + 4a6f347 + 73dac02) Gửi nét vẽ của giảng viên qua kênh slide của ai-service: tọa độ chuẩn hóa theo kích thước slide, theo từng trang; sinh viên chỉ xem
- [x] (2026-12-02, b7e49a4 + 4a6f347 + 73dac02) Nút xóa nét; tự xóa khi đổi trang — đổi thiết kế: nét lưu **theo từng trang** (quay lại trang cũ vẫn thấy), xóa tay bằng nút xóa, đổi file thì xóa hết; giới hạn số nét; sinh viên vào muộn nhận lại nét của trang hiện tại
- [x] (2026-12-02, b7e49a4) Chỉ giảng viên của buổi được gửi nét (kiểm quyền phòng); test quyền cho ai-service
- [ ] Kiểm chứng: hai trình duyệt, sinh viên thấy trong dưới 1 giây

### Nhóm B — Giao diện trong room

**Mục 7 · Room và câu hỏi nhanh chưa có tiếng Anh** · cỡ M · Q5: ngôn ngữ theo nút VI/EN ở thanh trên, như phòng sinh viên
- Hiện trạng: thanh nút, hộp "Phát câu hỏi nhanh", danh sách người tham gia và "Mời ra" đều là chữ cố định tiếng Việt; phòng sinh viên đã dùng hàm `t(vi, en)`.
- [x] (2026-12-02, fecf507) Dùng chung cơ chế dịch (`lib/language.ts`, hàm `t`) — đã dịch LecturerClassroomView, LecturerQuickPoll, ParticipantsDialog, PresentFilesDialog và màn hình dự phòng của /room cho `LecturerClassroomView`, `LecturerQuickPoll`, `ParticipantsDialog` và thông báo lỗi
- [x] (2026-12-02, fecf507) Kiểm tra chữ tiếng Anh dài không làm vỡ nút trên điện thoại — audit 11 cỡ màn hình đạt
- [x] (2026-12-02, fecf507) Test tự động đếm chuỗi tiếng Việt còn sót; `npm run audit:responsive` — `npm run check:i18n` (script scripts/check-room-i18n.mjs) và audit

**Mục 8 · Khung câu hỏi nhanh di chuyển được** · cỡ M
- Hiện trạng: khung "CÂU HỎI NHANH" (`LecturerPollStage` trong `app/room/LecturerQuickPoll.tsx`) nổi cố định, che giữa slide.
- [x] (2026-12-02, fecf507) Kéo bằng chuột và cảm ứng (kéo ở thanh tiêu đề), nhớ vị trí, không kéo ra ngoài màn hình — làm thành FloatingPanel dùng chung
- [x] (2026-12-02, fecf507) Nút "Đưa về vị trí mặc định" và nút thu nhỏ; hỗ trợ phím mũi tên
- [x] (2026-12-02, fecf507) Khi đổi cỡ hoặc xoay màn hình, tự kéo khung trở lại vùng nhìn
- [x] (2026-12-02, fecf507) Kiểm chứng: chuột, cảm ứng, xoay màn hình; audit 11 cỡ — đã kiểm bằng trình duyệt thật: kéo, giữ trong khung, phím mũi tên, nhớ sau khi tải lại, đưa về mặc định; chưa thử cảm ứng thật trên điện thoại

### Nhóm C — Thu nhỏ room

**Mục 20 · Thu nhỏ room như Zoom** · cỡ L (rủi ro cao nhất, làm sau cùng) · Q3: chọn **A** (cửa sổ nhỏ nổi trong trang web)
- Hiện trạng: room là trang riêng (`/room`); rời trang là mất kết nối micro, phụ đề và kênh slide.
- [x] (2026-12-02, 3e686bf) Giữ room sống khi sang trang khác — **làm bằng iframe ở layout gốc** thay vì nâng trạng thái lên toàn ứng dụng (ít rủi ro hơn, không viết lại phòng): đang ở /room khung phủ kín; ở trang khác thu thành cửa sổ nhỏ nổi (xem trước slide, trạng thái mic, nút Mở lại / Thoát), kéo được, nhớ vị trí
- [x] (2026-12-02, 3e686bf) Chỉ một room tại một thời điểm (vào buổi khác thì hỏi xác nhận); cảnh báo khi đóng tab/tải lại lúc đang có buổi; buổi kết thúc thì tự đóng; cờ tắt `NEXT_PUBLIC_ROOM_MINIMIZE=0`
- [ ] Kiểm chứng: đã kiểm bằng trình duyệt thật (vào phòng → bấm liên kết sang trang khác → thu nhỏ, **cùng một tài liệu iframe, không tải lại**, hộp thoại vẫn mở khi mở lại; kéo; mở lại; thoát; đổi buổi có xác nhận; buổi kết thúc tự đóng). **Chưa thử micro/phụ đề thật khi đang thu nhỏ và trên iPhone/Android — người dùng cần thử tay**

---

## 3. Thứ tự làm đề xuất
1. Mục 5 (phóng to, chế độ trình chiếu) — riêng từng người
2. Mục 4 (tách "Tải học liệu" và "Đổi file trình chiếu", có migration mới) và mục 3 (thông báo rõ khi buổi là trực tiếp)
3. (bỏ — đã gộp vào bước 2)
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
