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

### 1.2. Cài cloudflared và tạo tunnel
```powershell
winget install --id Cloudflare.cloudflared
cloudflared tunnel login                       # mở trình duyệt, chọn classbridgedtu.id.vn
cloudflared tunnel create classbridge          # in ra <TUNNEL_ID> và file credentials .json
cloudflared tunnel route dns classbridge app.classbridgedtu.id.vn
cloudflared tunnel route dns classbridge api.classbridgedtu.id.vn
cloudflared tunnel route dns classbridge ai.classbridgedtu.id.vn
```
Sao chép `deploy\cloudflared\config.example.yml` thành `%USERPROFILE%\.cloudflared\config.yml`, điền `<TUNNEL_ID>` và đường dẫn credentials.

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
cd backend;    python -m pip install -r requirements.txt     # có thêm waitress
cd ..\ai-service; python -m pip install -r requirements.txt
cd ..\frontend; npm install
```

### 1.6. Áp migration 005 lên DB (cần cho tính năng lưu câu hỏi/trả lời/phụ đề)
Mở file `backend\migrations\005_persist_realtime_qa.sql`, chạy trong Neon SQL Editor. Chưa áp thì demo vẫn chạy, chỉ không lưu được dữ liệu vào DB.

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

## 4. Cách B: frontend trên Vercel, Flask và ai-service trên PC (khuyến nghị cho tên miền thật)

Vercel chỉ phục vụ giao diện (`app.classbridgedtu.id.vn`). **Flask và ai-service vẫn ở PC** qua Cloudflare Tunnel (`api.` và `ai.`):
ai-service cần GPU và WebSocket lâu; Flask giữ trạng thái trong RAM (mã xác minh email, mã đặt lại mật khẩu, giới hạn tần suất) nên không chạy được kiểu serverless.

### 4.1. Tạo project trên Vercel
1. Đẩy code lên GitHub (nhánh `master`). Vercel → **Add New → Project** → chọn repo.
2. **Root Directory = `frontend`**. Framework tự nhận Next.js. Không đổi lệnh build mặc định (`npm run build`).
3. **Environment Variables** (môi trường Production): 
   ```
   NEXT_PUBLIC_API_BASE_URL=https://api.classbridgedtu.id.vn
   NEXT_PUBLIC_AI_URL=https://ai.classbridgedtu.id.vn
   ```
   Các biến `NEXT_PUBLIC_*` nhúng lúc build: đổi chúng thì phải **Redeploy**.
4. Deploy. Mỗi lần đẩy lên `master` Vercel tự deploy lại.

### 4.2. Gắn tên miền `app.classbridgedtu.id.vn`
1. Vercel → Project → **Settings → Domains** → thêm `app.classbridgedtu.id.vn`; Vercel hiện bản ghi DNS cần tạo.
2. Cloudflare → **DNS**: nếu đã có bản ghi `app` trỏ về tunnel (do lệnh `cloudflared tunnel route dns ... app...`) thì **xóa** nó. Tạo `CNAME  app  →  cname.vercel-dns.com` với trạng thái **DNS only (mây xám)**, không bật proxy cam.
3. Trong `%USERPROFILE%\.cloudflared\config.yml` bỏ rule `app.classbridgedtu.id.vn` (chỉ còn `api` và `ai`).

### 4.3. Cấu hình PC
- `backend\.env`: `FRONTEND_ORIGIN=https://app.classbridgedtu.id.vn` (đúng từng ký tự, không dấu `/` cuối).
- Không cần `frontend\.env.production.local` trên PC.
- Chạy: `powershell -ExecutionPolicy Bypass -File deploy\start-all.ps1 -NoFrontend`, rồi `deploy\check-health.ps1 -NoFrontend`.
- Bản xem trước của Vercel (`*.vercel.app`) bị CORS chặn theo mặc định. Chỉ khi cần thử: đặt `ALLOW_CLOUD_PREVIEW_ORIGINS=1` trong `backend\.env` và `AI_ALLOW_CLOUD_PREVIEW_ORIGINS=1` cho ai-service.

### 4.4. Kiểm tra
1. Mở `https://app.classbridgedtu.id.vn` từ điện thoại 4G; DevTools → Network: các lệnh gọi tới `api.` và `ai.` không báo lỗi CORS.
2. `curl.exe -i https://api.classbridgedtu.id.vn/internal/sessions/x/qa` phải trả **404** (đường nội bộ bị chặn).
3. Đăng nhập, mở một phiên, bấm Mic; phụ đề phải về qua `wss://ai.classbridgedtu.id.vn`.
4. PC tắt hoặc mất mạng thì trang vẫn mở được nhưng không đăng nhập và không có phụ đề: chuẩn bị PC chạy ổn định (mục 1.7).
