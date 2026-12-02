# Kế hoạch: giảng viên mời sinh viên ra khỏi buổi học (kick)

Thuộc `docs/KE_HOACH.md` (Giai đoạn 2 — tính năng phòng học). Cùng quy ước tích: xong việc (code + test pass) thì đổi `- [ ]` thành `- [x]` kèm ngày và mã commit. Chưa thử tay trên phòng học thật thì không tích mục "Kiểm chứng".

Cập nhật lần cuối: 2026-12-01 · Trạng thái: **Bước 1–4 đã code và commit (a78834d, 2fd7ad0, 4411b16, 6e3e46a); còn: chạy xong test ai-service, áp migration 010 lên Neon (người dùng tự chạy), thử tay (Bước 5)**

## Hiện trạng (đã đọc code)
- Phòng giảng viên (`frontend/src/app/room/LecturerClassroomView.tsx`) có nút "Tham gia (n)" mở hộp thoại **chỉ hiện số người**, không có danh sách tên → chưa có chỗ để chọn ai mà mời ra. Việc "danh sách người tham gia: tên + avatar" của Giai đoạn 2 vì vậy là điều kiện trước.
- Sinh viên vào buổi: `POST /auth/student/sessions/<id>/join` tạo/cập nhật dòng `student_sessions` (`is_active`, `left_at`); rời: `/leave`.
- Quyền vào phòng: Flask `GET /auth/sessions/<id>/access` chỉ xét thành viên lớp và trạng thái phiên; **chưa có khái niệm "bị mời ra"**.
- ai-service nhớ quyền phòng 10 giây (`core/auth.py`, `CACHE_TTL_S`). WebSocket `qa`, `slides`, `live-translate` chỉ kiểm quyền **lúc kết nối**; `room_media` và `room_audio` có kiểm lại định kỳ. `room_media` đã biết mỗi kết nối thuộc người nào (`user.sub`).
- ai-service chưa nhận lệnh nào từ Flask (chiều ngược lại `ai-service → Flask /internal` thì đã có).

## Quyết định thiết kế (người dùng đã xác nhận cả 4 mục 1–4, 2026-12-01)
1. **Phạm vi:** chỉ mời ra khỏi **buổi học đang diễn ra**; sinh viên **vẫn là thành viên lớp** và vào được các buổi sau. Xóa khỏi lớp là chức năng khác (danh sách lớp), ngoài phạm vi.
2. **Không cho vào lại buổi đó** cho đến khi giảng viên bấm "Cho vào lại".
3. **Lý do** (tùy chọn, tối đa 200 ký tự) hiện cho sinh viên bị mời ra; không hiện cho sinh viên khác.
4. **Hiệu lực ngay** (vài giây): màn hình sinh viên đó báo "Bạn đã được giảng viên mời ra khỏi buổi học" rồi về danh sách lớp; mọi kết nối phụ đề, hỏi đáp, slide, âm thanh của người đó bị đóng.
5. **Ẩn danh giữ nguyên:** câu hỏi cũ của sinh viên đó vẫn ẩn danh với các sinh viên khác; không xóa câu hỏi.
6. Chỉ **giảng viên phụ trách lớp** của buổi đó được mời ra / cho vào lại; admin chỉ xem. Mọi thao tác ghi nhật ký (`audit_service`).

---

## Bước 1 — DB (migration 010)
- [x] (2026-12-01, a78834d) `student_sessions` thêm `kicked_at TIMESTAMPTZ NULL`, `kicked_by_lecturer_id UUID NULL REFERENCES lecturers(lecturer_id) ON DELETE SET NULL`, `kick_reason VARCHAR(200) NULL`
- [x] (2026-12-01, a78834d) Cập nhật `db.sql`; `schema_features.OPTIONAL_SCHEMA` thêm cột này (code vẫn chạy khi chưa áp migration, tính năng tự ẩn)
- [x] Kiểm chứng: `test_schema_migrations.py` pass (a78834d). **Chưa áp migration 010 lên Neon — cần hỏi người dùng trước; tới khi áp thì nút "Mời ra" tự tắt (API trả 503 `kick_unavailable`, không chặn ai).**

## Bước 2 — Flask
- [x] (2026-12-01, a78834d) `GET /auth/lecturer/sessions/<sid>/participants`: danh sách sinh viên của buổi (họ tên, mã SV, avatar, vào lúc, đang online, bị mời ra lúc/lý do). Chỉ giảng viên sở hữu buổi
- [x] (2026-12-01, a78834d) `POST /auth/lecturer/sessions/<sid>/participants/<student_id>/kick` `{reason?}` và `.../readmit`
- [x] (2026-12-01, a78834d) `POST /auth/student/sessions/<sid>/join` và `GET /auth/sessions/<sid>/access`: sinh viên bị mời ra → **403 `{"code": "session_kicked", "reason": ...}`**; các route sinh viên trong buổi (câu hỏi nhanh, chat buổi học…) cũng từ chối
- [x] (2026-12-01, a78834d) Sau khi mời ra: gọi ai-service `POST /internal/sessions/<sid>/kick` (token dịch vụ ký bằng `SECRET_KEY`, chạy nền, lỗi không chặn thao tác)
- [x] (2026-12-01, a78834d) Ghi nhật ký kick/readmit
- [x] Kiểm chứng (backend 666 pass, `test_session_kick.py` 9 test): test quyền (giảng viên lớp khác, sinh viên, không token → 401/403), kick rồi join/access → 403 `session_kicked`, readmit → vào lại được, `test_route_auth_coverage.py` pass

## Bước 3 — ai-service
- [x] (2026-12-01, 4411b16) `POST /internal/sessions/<sid>/kick {sub}`: chỉ nhận token dịch vụ; xóa cache quyền của người đó cho phiên đó
- [x] (2026-12-01, 4411b16) Ghi nhớ `sub` của từng WebSocket (`qa`, `slides`, `live-translate`, `room_media`, `room_audio`) và **đóng các kết nối của người bị mời ra với mã 4003** (`kicked`); `room_media` cập nhật số người
- [x] (2026-12-01, 4411b16) `authenticate_ws` / REST: Flask trả `session_kicked` → đóng 4003 / trả 403 `session_kicked` (không phải 1008 chung chung)
- [ ] Kiểm chứng (test_session_kick của ai-service pass 2026-12-01 khi chạy riêng; đang chạy lại cùng test_core_auth): test internal endpoint từ chối khi không phải token dịch vụ; sau kick kết nối của đúng người đó bị đóng, người khác không bị ảnh hưởng; pytest `enforce` và `off`

## Bước 4 — Frontend
- [x] (2026-12-01, 2fd7ad0) `services`: hàm lấy danh sách, mời ra, cho vào lại (theo đúng thứ tự backend → services → trang)
- [x] (2026-12-01, 2fd7ad0) Phòng giảng viên: hộp thoại "Sinh viên tham gia" hiện danh sách (tên, mã SV, avatar, chấm online), nút **"Mời ra"** (hỏi xác nhận + ô lý do) và **"Cho vào lại"** với người đã bị mời ra; cập nhật mỗi vài giây
- [x] (2026-12-01, 2fd7ad0) Phòng sinh viên: nhận 403 `session_kicked` hoặc WebSocket đóng 4003 → hiện thông báo (kèm lý do) và về danh sách lớp; **không tự kết nối lại** liên tục
- [x] (2026-12-01, 2fd7ad0: tsc/lint/build sạch; audit 11/11) Kiểm chứng: `tsc`, lint, build; `npm run audit:responsive` cho hộp thoại danh sách ở điện thoại

## Bước 5 — Thử tay và review
- [ ] Hai trình duyệt: giảng viên mời một sinh viên ra → trong vài giây màn hình sinh viên đó báo và thoát; sinh viên khác vẫn có phụ đề; sinh viên bị mời ra mở lại link → bị chặn; giảng viên "Cho vào lại" → vào được
- [ ] Agent review (đọc-only) phần phân quyền và đóng kết nối

## Ngoài phạm vi (ghi lại để làm sau)
- Mute sinh viên (tắt mic/âm thanh `room_audio` của một người) — dùng chung cơ chế "biết `sub` của từng kết nối" ở Bước 3, nên làm ngay sau.
- Xóa sinh viên khỏi lớp, cấm vĩnh viễn.
- Thu hồi JWT.
