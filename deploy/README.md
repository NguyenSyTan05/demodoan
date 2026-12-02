# Triển khai demo: PC Windows + Cloudflare Tunnel (classbridgedtu.id.vn)

PC ở nhà chạy cả 3 dịch vụ; Cloudflare Tunnel đưa ra internet bằng HTTPS. Khi bảo vệ chỉ cần thiết bị có trình duyệt.

| Địa chỉ | Dịch vụ | Cổng trên PC |
|---|---|---|
| `https://app.classbridgedtu.id.vn` | Frontend (Next.js, bản build) | 4000 |
| `https://api.classbridgedtu.id.vn` | Flask | 5000 |
| `https://ai.classbridgedtu.id.vn`  | ai-service (REST + WebSocket) | 8000 |

## 1. Làm một lần

### 1.1. Đưa tên miền vào Cloudflare
1. Cloudflare → **Add a site** → nhập `classbridgedtu.id.vn` → gói **Free**.
2. Cloudflare cho 2 nameserver. Vào trang quản lý tên miền ở **inet.vn** → đổi nameserver sang 2 địa chỉ đó. Chờ từ vài phút đến vài giờ cho đến khi Cloudflare báo **Active**.

Chưa thấy **Active** thì **chưa** chạy các lệnh `tunnel route dns` ở mục 1.2: chúng cần tên miền đã nằm trong Cloudflare.

### 1.2. Cài cloudflared và tạo tunnel
Sau khi cài bằng `winget`, **đóng rồi mở lại PowerShell** để lệnh `cloudflared` nhận được (kiểm tra bằng `cloudflared --version`).
```powershell
winget install --id Cloudflare.cloudflared
cloudflared tunnel login                       # mở trình duyệt, chọn classbridgedtu.id.vn
cloudflared tunnel create classbridge          # in ra <TUNNEL_ID> và file credentials .json
cloudflared tunnel route dns classbridge app.classbridgedtu.id.vn
cloudflared tunnel route dns classbridge api.classbridgedtu.id.vn
cloudflared tunnel route dns classbridge ai.classbridgedtu.id.vn
```
Sao chép `deploy\cloudflared\config.example.yml` thành `%USERPROFILE%\.cloudflared\config.yml`, điền `<TUNNEL_ID>` và đường dẫn credentials.

> **Bí mật:** file `<TUNNEL_ID>.json` và `cert.pem` trong `%USERPROFILE%\.cloudflared\` cho phép điều khiển tunnel của bạn. Không commit, không dán vào chat hay gửi người khác.
> Chỉ `<TUNNEL_ID>` (chuỗi UUID) là an toàn để chia sẻ khi cần nhờ kiểm tra cấu hình.

### 1.3. Cấu hình `backend\.env` (không commit)
Giữ `DATABASE_URL`, `SMTP_*`... như hiện tại; đổi/thêm:
```
SECRET_KEY=<khóa ngẫu nhiên >= 32 ký tự, tạo bằng lệnh bên dưới>
FRONTEND_ORIGIN=https://app.classbridgedtu.id.vn
```
```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```
ai-service **không cần** file .env riêng: `start-all.ps1` tự lấy `SECRET_KEY` từ `backend\.env` để hai bên luôn trùng.

### 1.4. Cấu hình frontend `frontend\.env.production.local` (không commit; file `.env*` đã nằm trong `.gitignore`)
```
NEXT_PUBLIC_API_BASE_URL=https://api.classbridgedtu.id.vn
NEXT_PUBLIC_AI_URL=https://ai.classbridgedtu.id.vn
```
Các biến `NEXT_PUBLIC_*` được **nhúng lúc build**, nên đổi chúng thì phải build lại (không dùng `-SkipBuild`).

### 1.5. Cài thư viện
```powershell
cd backend;    python -m pip install -r requirements.txt     # có waitress, pypdf
cd ..\ai-service; python -m pip install -r requirements.txt
cd ..\frontend; npm install
```

### 1.6. Migration trên DB (Neon)
Cần cho thời khóa biểu, danh sách lớp, lưu câu hỏi/trả lời/phụ đề và câu hỏi kiểm tra: `backend\migrations` đến `011` (010 = mời sinh viên ra khỏi buổi học, 011 = file đang trình chiếu). Chạy từng file theo thứ tự trong Neon SQL Editor
(đều viết kiểu chạy lại không sao). DB `ClassBridge` hiện tại đã có đủ 005–009 (2026-11-30); **010 và 011 đã áp 2026-12-02** (010: 3 cột kick của `student_sessions`; 011: `sessions.presenting_file_id`); chỉ cần làm khi dùng một DB mới.
Chưa áp thì ứng dụng vẫn chạy: phần liên quan tự tắt và ghi cảnh báo "Thiếu ... áp dụng backend/migrations/..." trong log Flask.

### 1.7. Cài PC để chạy ổn định
- Power Options: Sleep = **Never**, tắt hibernate; màn hình tắt thì được.
- BIOS: bật **Restore on AC Power Loss**.
- Tạm hoãn Windows Update vài ngày trước buổi bảo vệ.
- Cài Chrome Remote Desktop (hoặc Tailscale + Remote Desktop) để điều khiển PC từ xa khi ở hội trường.
- Kiểm tra upload mạng nhà tối thiểu khoảng 1 Mbps.

## 2. Mỗi lần chạy
```powershell
cd <thư mục dự án>
powershell -ExecutionPolicy Bypass -File deploy\start-all.ps1      # lần đầu có build, vài phút
powershell -ExecutionPolicy Bypass -File deploy\check-health.ps1   # khi ai-service nạp xong model
```
Script mở 4 cửa sổ: Flask, AI, Frontend, Tunnel. Muốn dừng thì đóng các cửa sổ đó.

**Tự khởi động lại:** mỗi cửa sổ chạy trong vòng lặp; nếu dịch vụ dừng bất ngờ (lỗi, bị tắt) nó tự chạy lại sau 5 giây và dòng lỗi vẫn hiện ngay phía trên chữ vàng "Service stopped". Thêm `-NoRestart` để tắt hành vi này. Nếu một dịch vụ cứ dừng liên tục thì đọc lỗi phía trên, đừng chỉ chờ nó tự lên lại.

Trước giờ bảo vệ ít nhất 30 phút: chạy script, đăng nhập thử, mở một phiên và nói vài câu để **làm nóng model** (lần đầu nạp model chậm).

## 3. Kiểm tra trước ngày bảo vệ
1. `check-health.ps1` báo 6 dòng OK.
1b. Đường nội bộ phải bị chặn từ internet: `curl.exe -i https://api.classbridgedtu.id.vn/internal/sessions/x/qa` phải trả **404**. (Nếu thấy 401/403 nghĩa là Flask nhận được request, rule `path: ^/internal` trong `config.yml` chưa có hoặc đứng sau rule `api`.)
1c. Dòng `SECRET_KEY=...` trong `backend\.env` **không được có chú thích cuối dòng hoặc chữ `export`** (script lấy cả phần sau dấu `=`); nếu sai, ai-service dùng khóa khác Flask và phòng AI báo 401.
2. Từ **điện thoại dùng 4G** (không cùng mạng nhà) mở `https://app.classbridgedtu.id.vn`, đăng nhập sinh viên.
3. Laptop khác đăng nhập giảng viên, tạo phiên, bấm Mic, nói; điện thoại thấy phụ đề.
4. Gửi câu hỏi từ sinh viên, trả lời từ giảng viên; kiểm tra slide đồng bộ.
5. Thử tắt rồi chạy lại `start-all.ps1` để chắc chắn khởi động lại được.

## 4. Phương án dự phòng
- Quay sẵn video demo toàn bộ luồng.
- Cài sẵn cả hệ thống trên laptop mang theo; nếu PC nhà sự cố, chạy theo `README.md` gốc trên `localhost` và dùng hai trình duyệt khác nhau.

## 5. Lưu ý bảo mật
- Đặt repo GitHub **private**, đổi mật khẩu tài khoản test trong README.
- `SECRET_KEY` dùng khóa ngẫu nhiên mới, không dùng khóa đã dán vào chat.
- WebSocket của ai-service chưa xác thực: ai biết `session_id` của phiên đang diễn ra có thể nghe phụ đề, và nay còn có thể đẩy phụ đề giả được **lưu vào DB**. Không đăng `session_id` công khai.
- Đường `/internal/*` của Flask (ai-service ghi DB) bị chặn ở tunnel; ai-service gọi thẳng `127.0.0.1:5000`.
- Hàng đợi ghi DB của ai-service có giới hạn: nếu Flask/Neon chết nhiều phút giữa buổi, câu hỏi và phụ đề trong thời gian đó có thể không được lưu (phòng học vẫn chạy bình thường).
- Cloudflare ngắt WebSocket im lặng quá khoảng 100 giây; khi demo cứ để phiên có hoạt động (nói/gửi câu hỏi).
- `TRUST_PROXY=1` chỉ được bật vì Flask chỉ nghe `127.0.0.1` và nhận request qua tunnel.

## 6. Xử lý sự cố
| Triệu chứng | Cách xử lý |
|---|---|
| Đăng nhập báo lỗi CORS | `FRONTEND_ORIGIN` trong `backend\.env` phải đúng `https://app.classbridgedtu.id.vn` (không dấu `/` cuối); chạy lại Flask. |
| Phòng AI báo lỗi 401/phiên hết hạn | `SECRET_KEY` đổi sau khi đăng nhập: đăng nhập lại. |
| Phụ đề không hiện, WebSocket lỗi | Kiểm tra `NEXT_PUBLIC_AI_URL` là `https://ai...` rồi **build lại** frontend; kiểm tra tunnel còn chạy. |
| Trang trắng hoặc nút không phản hồi | Đang chạy `npm run dev` thay vì `npm start`. Dùng `start-all.ps1`. |
| Cloudflare báo 502/1033 | Tunnel đang chạy nhưng dịch vụ phía sau chưa lên hoặc đã chết: xem cửa sổ tương ứng. |
| Bấm Mic không có tiếng | Trình duyệt phải mở bằng `https://app...` và được cấp quyền micro. |

## Triển khai bằng Docker trên VPS (`deploy/vps/`, chưa thử trên máy thật)
- `compose.yaml` chạy Flask, ai-service, frontend và Caddy (HTTPS tự động); Caddy chặn `/internal/*` ở cả `api.` và `ai.`.
- Cần `deploy/vps/.env` có `APP_DOMAIN`, và `backend/.env` có `SECRET_KEY`, `DATABASE_URL`...
- Chạy: `docker compose -f deploy/vps/compose.yaml --env-file deploy/vps/.env up -d --build`.
- Chưa build thử image (máy phát triển không có Docker): thử trên một VPS trống trước khi dùng thật.

## Qdrant cho chatbot RAG (tuỳ chọn)
`docker compose -f deploy/qdrant/docker-compose.yml up -d`, rồi đặt `QDRANT_URL=http://127.0.0.1:6333` trong `ai-service/.env`.
Cổng chỉ mở trên `127.0.0.1` vì Qdrant mặc định không có xác thực.

## 7. Frontend chạy ở đâu (đã chọn: ngay trên PC, qua Cloudflare Tunnel)
Cả ba dịch vụ chạy trên PC (mục 1–3). Lý do: Flask và ai-service buộc phải ở PC (ai-service cần GPU và WebSocket lâu; Flask giữ mã xác minh email,
mã đặt lại mật khẩu và giới hạn tần suất trong RAM nên không chạy được kiểu serverless). PC tắt thì backend cũng tắt, nên đặt frontend ở nơi khác
không làm hệ thống bền hơn. Đổi lại, trang tải qua đường upload mạng nhà (mục 1.7).

Nếu sau này muốn đưa frontend ra dịch vụ ngoài (Netlify, Render, Vercel…):
- Đặt thư mục gốc là `frontend`, lệnh build `npm run build`, biến `NEXT_PUBLIC_API_BASE_URL` và `NEXT_PUBLIC_AI_URL` như mục 1.4 (nhúng lúc build).
- Gắn `app.classbridgedtu.id.vn` bằng CNAME ở Cloudflare (**DNS only**), xóa bản ghi `app` trỏ về tunnel và bỏ rule `app` trong `config.yml`.
- Chạy PC bằng `deploy\start-all.ps1 -NoFrontend` và `deploy\check-health.ps1 -NoFrontend`.
- `backend\.env` giữ `FRONTEND_ORIGIN=https://app.classbridgedtu.id.vn`.
