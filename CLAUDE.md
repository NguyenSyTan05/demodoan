# ClassBridge — hướng dẫn cho Claude / agent

Hệ thống lớp học song ngữ Anh–Việt: giảng viên nói → STT → dịch → phụ đề trực tiếp; kèm chia sẻ slide và hỏi đáp ẩn danh. Chi tiết cài đặt: `README.md`. Luồng sự kiện: `docs/LuongSuKien_ClassBridge.docx`.

## Kiến trúc (3 dịch vụ)

| Khối | Thư mục | Công nghệ | Cổng |
|---|---|---|---|
| Frontend | `frontend/` | Next.js 16, React 19, TypeScript | 4000 |
| Backend tài khoản/lớp | `backend/` | Flask, JWT, SQLAlchemy, PostgreSQL (Neon) | 5000 |
| Backend AI realtime | `ai-service/` | FastAPI, faster-whisper, NLLB-200, MiniLM | 8000 |

- `session_id` (UUID bảng `sessions` ở Flask) nối hai backend. Flask biết ai thuộc lớp nào; FastAPI dùng nó để tách dữ liệu từng phòng (RAM phục vụ realtime; câu hỏi, trả lời, phụ đề, tóm tắt bài học và ghi chú sinh viên còn được ghi nền vào DB qua Flask `/internal/...` và nạp lại khi restart — xem `ai-service/README.md`; slide-event vẫn chỉ ở RAM).
- Frontend gọi Flask bằng REST + JWT, gọi FastAPI bằng REST + WebSocket (`?session=<session_id>`).
- Schema DB: `db.sql` + `backend/migrations/001…020`. Thay đổi schema = thêm migration mới, đồng thời cập nhật `db.sql`.

## Lệnh thường dùng

Windows/PowerShell, kích hoạt `.venv` trong `backend/` và `ai-service/` trước (Python **3.11**, không dùng 3.13+).

```powershell
# Flask
cd backend; python app.py
# AI
cd ai-service; python -m uvicorn main:app --host 0.0.0.0 --port 8000
cd ai-service; pytest          # test nằm trong modules/*/test_*.py
# Frontend
cd frontend; npm run dev       # :4000
cd frontend; npm run lint
cd frontend; npm run build     # dùng để kiểm tra lỗi type
```

- `backend/` có test nền trong `backend/tests/` (cài `pip install -r requirements-dev.txt`, chạy `cd backend; python -m pytest tests`; dùng SQLite, không chạm DB Neon).
- Mở giao diện bằng `http://localhost:4000`, không dùng `127.0.0.1`.
- `FRONTEND_ORIGIN` trong `backend/.env` phải là `http://localhost:4000`.

## Cấu trúc code cần biết

**frontend/src**
- `app/`: chỉ là route (App Router), nên giữ mỏng.
- `page/`: component giao diện thật của từng trang (admin, auth, giangvien, sinhvien, landing).
- `components/`: `layout/`, `room/` (Transcript, SlideViewer, QAToast…), `shell/`.
- `services/`: gọi API (`api.js`, `auth.service.js`, `student.service.js`); `lib/`: guard theo vai trò, helper AI.
- Một số file còn là `.js`/`.jsx` (`services/*`, `shell/*`, `sidebar.jsx`). Khi viết mới ưu tiên TypeScript.
- **Next.js 16 có thay đổi lớn so với kiến thức cũ.** Đọc `frontend/AGENTS.md` và `frontend/node_modules/next/dist/docs/` trước khi viết code Next.js.

**backend/routes**: chia theo vai trò: `admin/`, `giangvien/` (`classes/`, `classroom/`, `dashboard.py`), cùng các file cho sinh viên và đăng ký (`student_classes.py`, `register_account_student.py`, `login.py`, `chat.py`…). Dịch vụ dùng chung: `account_service.py`, `audit_service.py`, `verification_service.py`, `email_utils.py`.

**ai-service/modules**: `live_translate/` (STT + dịch + WebSocket), `translate/`, `qa/`, `question_clustering/`, `slides/`, `summary/` (tóm tắt bài học), `rag_chatbot/` (chatbot theo nội dung buổi học), `room_media.py`. Mỗi module có `router.py`, `schema.py` và test cạnh code. `core/`: `auth.py` (JWT, quyền phòng, xác thực WebSocket), `lifespan.py`, `batcher.py`, `governor.py`, `flask_sync.py`.

## Quy ước

- Tên tiếng Việt không dấu xuất hiện nhiều trong route và file: `giangvien` = giảng viên, `sinhvien` = sinh viên, `cauhoi` = câu hỏi, `chitiet` = chi tiết, `lop` = lớp, `tuongtac` = tương tác, `ghilog` = nhật ký. Giữ nguyên tên hiện có, không tự đổi tên.
- Giao diện và thông báo cho người dùng viết bằng tiếng Việt.
- Ba vai trò: sinh viên, giảng viên, quản trị. Mọi endpoint mới phải kiểm tra JWT và vai trò. Đừng chỉ ẩn ở frontend.
- Thay đổi API: sửa backend, rồi `services/` ở frontend, rồi trang dùng nó. Không đổi hợp đồng API một phía.
- WebSocket tới ai-service: mở bằng `aiWebSocket()` / `aiWsProtocols()` (`frontend/src/lib/ai.ts`) để gửi JWT qua subprotocol `classbridge.bearer.<jwt>`, không đặt token trong URL; vai trò giảng viên của live-translate lấy từ quyền phòng, không từ `?role=`. Test từ chối truy cập chỉ chạy ở `AI_AUTH_MODE=enforce` (ở `off` tự bỏ qua).
- Route Flask mới phải qua `backend/tests/test_route_auth_coverage.py` (mọi route từ chối request không token, trừ danh sách công khai có chủ đích); route ai-service qua `ai-service/modules/test_route_auth_coverage.py`.
- Phòng học của **giảng viên** chạy trong một iframe ở layout gốc (`components/room/RoomHost.tsx`, địa chỉ `/room?session=<id>&embed=1`) để giữ micro/phụ đề/slide khi sang trang khác; trang `/room` của trang chính không vẽ gì. Trong phòng, mọi điều hướng ra ngoài phải đi qua `postToHost` (`lib/room-bridge.ts`), đừng `router.push` trực tiếp. Sinh viên cũng chạy trong khung này (`RoomHost` nhận vai trò `student`, nút Thu nhỏ ở đầu phòng; rời buổi gọi `leaveSession`). Tắt bằng `NEXT_PUBLIC_ROOM_MINIMIZE=0`.
- Mã đặt lại mật khẩu là 6 chữ số chỉ gửi qua email (`backend/routes/password_reset.py`), API không trả mã hay đáp án.

## Không được làm

- Không commit hoặc in ra `.env`, `DATABASE_URL`, mật khẩu SMTP, API key. Chỉ sửa `.env.example`.
- Không đụng `frontend_vite_backup/`, `frontend/.next/`, `node_modules/` (đã trong `.gitignore`).
- Không dùng driver `postgresql+asyncpg://` cho Flask (phải là `postgresql://` hoặc `postgresql+psycopg2://`).
- Không chạy lệnh ghi vào DB dùng chung của nhóm (Neon) khi chưa hỏi người dùng.
- Không `git push --force`, không push khi chưa được yêu cầu. Nhánh mặc định là `master`.

## Kế hoạch & tiến độ

- Kế hoạch chung ở `docs/KE_HOACH.md`. Trước khi làm, đọc file này để biết việc nào còn mở.
- Làm xong một việc (code + test đã chạy pass) thì tích `- [x]` kèm ngày và mã commit, theo quy ước ở đầu file. Việc mới phát sinh thì thêm vào mục "Phát sinh".

## Việc tồn đọng đã biết

- README không còn mật khẩu tài khoản test nhưng mật khẩu cũ vẫn nằm trong lịch sử git và README còn email thành viên: giữ repo private và đổi mật khẩu tài khoản test.
- Nhánh `merge-team` đã gộp ba nhánh của team (xem `docs/KE_HOACH_MERGE.md`); migration 006–011 đã áp lên DB Neon dùng chung (010 và 011 ngày 2026-12-02); migration mới vẫn phải hỏi người dùng trước khi áp.
- Test backend phủ đăng nhập, phân quyền, quên mật khẩu, schema/migration, thời khóa biểu, Q&A...; chưa có test cho frontend. CI (`.github/workflows/ci.yml`) mới viết, chưa chạy trên GitHub.
