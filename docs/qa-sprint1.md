# Kiểm thử Sprint 1 ClassBridge

Đợt kiểm thử chạy trên Windows với Python 3.12 và Node 24. Postman và demo đăng nhập dùng Flask thật trên SQLite trong bộ nhớ, với tài khoản kiểm thử tạo lại khi khởi động. Các ca ghi dữ liệu của lớp và buổi học cần PostgreSQL dành riêng cho QA.

## Chạy local

Từ thư mục gốc, tạo môi trường Python và cài công cụ.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements-dev.txt pytest-playwright
.\.venv\Scripts\python.exe -m playwright install chromium
npm.cmd ci --prefix frontend
npm.cmd install --prefix test-results/qa-tools --no-audit --no-fund jest@27.5.1 newman@6
```

Chạy các lệnh sau trong hai terminal riêng và giữ chúng mở.

```powershell
.\.venv\Scripts\python.exe backend/tests/serve_postman.py
```

```powershell
npm.cmd --prefix frontend run dev
```

Flask kiểm thử nghe trên `127.0.0.1:5501` và frontend nghe trên `localhost:4000`. Kịch bản Chromium chuyển riêng request đăng nhập đến Flask kiểm thử để bảo đảm dùng tài khoản giả. Collection có sẵn địa chỉ và dữ liệu kiểm thử. Có thể import JSON vào Postman rồi chọn **Run collection**, hoặc chạy Newman từ terminal.

```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests -q
node test-results/qa-tools/node_modules/jest/bin/jest.js --config tests/jest/jest.config.cjs --runInBand
node test-results/qa-tools/node_modules/newman/bin/newman.js run tests/postman/classbridge.collection.json

$env:REPORT_CSV='test-results/ui-login-demo.csv'
.\.venv\Scripts\python.exe -m pytest tests/test_login_demo.py -v --headed --slowmo 650 --output test-results/login-demo --tracing on --video on

$env:REPORT_CSV='test-results/ui-class-demo.csv'
.\.venv\Scripts\python.exe -m pytest tests/test_class_list_demo.py -v --headed --slowmo 350 --output test-results/class-demo --tracing on --video on --junitxml test-results/ui-class.xml
```

Dùng `python -m playwright show-trace <trace.zip>` với trace trong thư mục output để tua từng bước và xem request. Bộ UI cũ nằm ở `tests/test.py`. Các ca cũ có thể sử dụng tài khoản và thay đổi dữ liệu đã cấu hình, nên trỏ `FE_URL` và `API_URL` đến hệ QA trước khi chạy toàn bộ.

Để kiểm thử tích hợp đầy đủ, tạo PostgreSQL riêng cho QA và áp dụng schema, sau đó đối chiếu các migration `001` đến `005` với schema đã nạp. Dùng hướng dẫn chạy ba dịch vụ trong [README](../README.md). Cấu hình `DATABASE_URL`, `SECRET_KEY`, `FRONTEND_ORIGIN` ở backend. AI service cần cùng `SECRET_KEY` khi bật xác thực. Các biến `NEXT_PUBLIC_*` dành cho URL công khai. Ba tệp môi trường được Git theo dõi đều là `.env.example`.

## Ma trận testcase

| Mã | Hạng mục và thao tác | Kết quả mong đợi | Tình trạng |
| --- | --- | --- | --- |
| SET-01 | Kiểm tra dependency frontend và chạy audit production | Cài được từ lockfile, ghi nhận advisory | Cài đạt. Audit báo một dependency mức cao là `xlsx` |
| SET-02 | Tạo môi trường theo mục Chạy local | Flask fixture và frontend khởi động, collection chạy được | Đã chạy trên máy hiện tại |
| SET-03 | Kiểm tra tệp môi trường được track và cấu hình thiếu hoặc sai | Chỉ track tệp mẫu, backend từ chối cấu hình bắt buộc không hợp lệ | Đạt trong phạm vi Git hiện tại và PyTest config |
| SET-04 | Làm lại từ checkout sạch trên máy thứ hai | Cài và chạy được ba dịch vụ | Chờ máy thứ hai |
| SET-05 | Đối chiếu checklist và migration trước demo | Hướng dẫn liệt kê đủ bước và dữ liệu QA | Đã rà soát. README chính còn ghi đến migration 004 |
| AUTH-01 | Đăng nhập đúng, sai mật khẩu và thiếu JWT | Trả 200 kèm role, hoặc 401 tương ứng | Đạt với Newman và PyTest |
| AUTH-02 | Dùng JWT quá hạn và kiểm tra phiên frontend khi hết hạn | Backend trả 401, frontend xóa phiên khi dọn storage | Đạt với PyTest và Jest |
| AUTH-03 | Sinh viên gọi API giảng viên | Trả 403 | Đạt với Newman và PyTest |
| AUTH-04 | Mở form ở ba viewport, nhập sai mật khẩu, bấm hiện/ẩn | Form vừa khung, báo lỗi rõ, nút đổi kiểu input | Responsive và lỗi đăng nhập đạt. TC058 thất bại do nút không hiển thị với Playwright |
| AUTH-05 | Sau lỗi 401, gửi lại đúng mật khẩu | Trả 200 và chuyển về `/sinhvien` | Đạt trên Chromium có video |
| CLS-01 | Giảng viên tạo, đọc, sửa và xóa lớp thử qua API | Dữ liệu đọc lại đúng sau mỗi thao tác | Chờ PostgreSQL QA |
| CLS-02 | Giảng viên B sửa hoặc xóa lớp A, sinh viên gọi endpoint quản trị lớp | Từ chối thao tác, dữ liệu lớp A giữ nguyên | Role guard đạt. Ownership CRUD chờ PostgreSQL |
| CLS-03 | Gửi form tạo và sửa lớp rồi tải lại trang | Dữ liệu đã lưu xuất hiện trong danh sách | Chờ môi trường tích hợp |
| CLS-04 | Giữ request danh sách lớp rồi trả danh sách rỗng hoặc 503 | Đang tải trong lúc chờ, rồi hiện đúng trạng thái và bỏ thông báo tải | Đạt hai ca Chromium với API mô phỏng |
| CLS-05 | Tạo → sửa → xóa lớp trong cùng luồng UI | Danh sách phản ánh từng thay đổi | Chờ môi trường tích hợp |
| SES-01 | Tạo lớp có lịch và lấy danh sách buổi theo lớp | Sinh buổi `SCHEDULED` với mã riêng | Chờ PostgreSQL. Code hiện sinh buổi khi tạo lớp |
| SES-02 | Gọi start rồi end, thử join trước và sau | `SCHEDULED → LIVE → ENDED`, join trước live trả 409 và khi đóng trả 403 | Kiểm tra từ chối join đạt với PyTest. Chuyển trạng thái thật chờ PostgreSQL |
| SES-03 | Dùng session thuộc lớp khác và tài khoản không phải thành viên | Không được cấp quyền vào buổi | Đạt với PyTest fixture cho API quyền truy cập |
| SES-04 | Mở trang quản lý, bắt đầu và kết thúc buổi | UI cập nhật trạng thái, tải lại vẫn đúng | Chờ môi trường tích hợp |
| SES-05 | Mở hai vai trò và thử join xuyên suốt vòng đời | Sinh viên chỉ vào được khi đủ điều kiện | Kiểm tra trạng thái đóng đã chạy. Luồng hai trình duyệt chờ môi trường tích hợp |
| JOIN-01 | Tạo lớp rồi kiểm tra mã buổi và QR | Mã buổi duy nhất, QR chứa đích có thể quét | Code sinh mã buổi. Luồng quét QR sinh viên hiện hiển thị thông báo sẽ bổ sung |
| JOIN-02 | Dùng mã đúng, mã sai, mã vừa hết hạn | Chỉ cho qua mã hợp lệ trong thời hạn | Chưa thấy expiry hoặc route join buổi bằng mã. API join buổi hiện nhận ID |
| JOIN-03 | Sinh viên nhập mã lớp rồi mở buổi đang diễn ra | Vào lớp thành công và điều hướng đúng buổi | Chờ môi trường tích hợp |
| JOIN-04 | Dùng UUID sai định dạng, UUID không tồn tại, buổi đóng | Trả 400, 404 hoặc 403 theo trường hợp | Đạt với Newman và PyTest |
| JOIN-05 | Giảng viên mở buổi, sinh viên vào, giảng viên đóng buổi | Luồng chạy được xuyên vai trò trên trình duyệt | Chờ môi trường tích hợp |
| WS-01 | Phát phụ đề tại phòng A, theo dõi phòng A và B, kết nối muộn | Chỉ phòng A nhận sự kiện và người vào muộn có lịch sử | Xem kết quả WebSocket bên dưới |
| WS-02 | Chia sẻ slide và đổi trang qua WebSocket | Thành viên nhận trạng thái đầu và trang mới | Xem kết quả WebSocket bên dưới |
| WS-03 | Gửi câu hỏi và câu trả lời ở hai buổi | Broadcast và snapshot đúng phạm vi buổi | Xem kết quả WebSocket bên dưới |

## Kết quả đợt chạy

- Backend đạt 346 ca trong virtualenv mới cài từ `backend/requirements-dev.txt`, kèm 62 cảnh báo deprecation của SQLite.
- Newman đạt 7 request và 14 assertion. Jest đạt 6 ca.
- Chromium đạt 7 lượt chạy và thất bại 1 lượt ở TC058. Ba lượt responsive dùng cùng mã testcase. Bộ demo bổ sung có video và trace riêng trong `test-results/login-demo` và `test-results/class-demo`.
- Cài frontend bằng `npm ci` trong thư mục sạch trên cùng máy thành công. Kết quả `npm audit --omit=dev` nằm ở `test-results/frontend-npm-audit.json`. Một package `xlsx` được xếp mức cao với hai advisory.
- WebSocket đạt 18 ca với FastAPI 0.115.14, Starlette 0.46.2, httpx 0.28.1 và httpx2 2.16.2. Lần chạy đầu với FastAPI 0.165.0 gặp lỗi import trong môi trường kiểm thử. Dependency của repository giữ nguyên.

Các bộ WebSocket dùng FastAPI TestClient với fixture mô phỏng dịch vụ xác thực hoặc model tùy module. Chạy từ `ai-service` sau khi cài dependency trong `requirements-dev.txt`. Để tái hiện tổ hợp đã qua kiểm thử, cài các phiên bản sau trong virtualenv riêng cho AI.

```powershell
python -m pip install fastapi==0.115.14 starlette==0.46.2 httpx==0.28.1 httpx2==2.16.2
python -m pytest modules/live_translate/test_rooms_ws.py modules/slides/test_slide_sharing.py modules/qa/test_session_scoping.py -q
```
