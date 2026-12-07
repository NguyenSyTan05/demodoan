# Kế hoạch gộp code của Duyên (`DemoMidTerm-duyendang`) — 2026-12-06

- **Trạng thái:** Draft — **chưa gộp gì vào dự án**. Bạn chọn tính năng muốn gộp ở mục 4 (đánh `- [x]`), sau đó mới lập kế hoạch thực hiện chi tiết và chờ bạn cho phép làm (theo quy trình SDD trong `Spec_Driven_Dev/docs/sdd/SDD_WORKFLOW.md`).
- **Nguồn:** thư mục `D:\NCKH_DEmmm\DemoMidTerm-duyendang` (giải nén từ zip, ngày 06/12 13:48, **không có lịch sử git**, không có file `.env` hay khóa bí mật).
- **So với:** `finalDemo`, nhánh `Hoan_branch`, commit `2838b9e` (04/12).

## 1. Cách đánh giá (đã làm, đều trên bản sao trong thư mục tạm)

1. So sánh từng file, bỏ qua khác biệt ký tự xuống dòng (bản của Duyên dùng CRLF).
2. Với mỗi file khác, kiểm tra nội dung có nằm trong lịch sử git của bạn không → tách "code mới của Duyên" và "bản cũ hơn của bạn".
3. **Thử gộp thật trên một bản clone** (không phải repo của bạn): gốc chung `f929ed9` (29/11) → commit nội dung zip → gộp vào bản sao của `Hoan_branch`.
4. Chạy test backend và kiểm tra kiểu TypeScript **trên bản của Duyên** (trong bản sao).
5. Đọc DB Neon (chỉ SELECT danh sách bảng) để xem migration của Duyên đã áp chưa.

## 2. Kết quả tổng quan

| Hạng mục | Kết quả |
|---|---|
| File khác nhau (bỏ qua CRLF) | 194 sửa + 76 file chỉ Duyên có |
| Trong đó **bản cũ hơn** của bạn (đã có trong git của bạn) | 116 file → **không lấy** |
| **Code mới** của Duyên | 154 file |
| Thử gộp toàn bộ | **148 file xung đột** (88 cùng thêm file, 59 sửa nội dung, 1 sửa/xóa), khoảng 700 đoạn phải xử lý tay; 262 file tự gộp được |
| File mới hoàn toàn (gộp không xung đột) | 80 file |
| Test backend của Duyên | **~564 test đạt, 3 bỏ qua, 0 lỗi** |
| TypeScript frontend của Duyên (`tsc --noEmit`) | **0 lỗi** |
| Migration 012–018 của Duyên trên **Neon dùng chung** | **Đã áp** (cả 8 bảng mới đã có) |

**Kết luận:** code của Duyên **chất lượng ổn** (test và kiểu đều sạch), nhưng **không thể gộp nguyên cả khối**: bản zip trộn lẫn code mới với file cũ, và nhiều tính năng giao diện đụng đúng những file bạn cũng đã sửa sau ngày 29/11. Nên gộp **theo từng tính năng** dưới đây.

## 3. Rủi ro chung cần biết trước khi chọn

- [ ] **R1. Số migration bị trùng.** Kế hoạch của bạn (`docs/KE_HOACH.md`, mục 4) dành **012** cho migration quản trị tài khoản, nhưng Duyên đã dùng 012–019 **và đã áp lên Neon**. → Migration quản trị của bạn phải đổi thành **020** trở đi.
- [ ] **R2. DB Neon đã đi trước code của bạn.** Các bảng 012–018 đang có trên Neon nhưng code `finalDemo` chưa dùng. Không gây lỗi, nhưng `db.sql` của bạn đang thiếu chúng.
- [ ] **R3. Trùng tính năng với việc bạn đã làm.** Bạn đã tự làm một số mục trong `docs/Duyen_plan.md` (commit `ef2c160`, `fecf507`, `3e686bf`: tiếng Anh trong phòng giảng viên, khung câu hỏi nhanh kéo được, thu nhỏ phòng học, kênh nét bút `b7e49a4`) và phần hồ sơ/avatar của Thái (`efe7a19`). Duyên cũng làm các phần này theo cách riêng → phải **chọn một bản**, không gộp cả hai.
- [ ] **R4. Đừng chép đè thư mục.** Chép đè sẽ lùi 116 file về bản cũ, mất: module STT đã gộp và đo (`f6720b0`, `8bee0fe`), luồng gửi mã khi Abstract hết lượt (`f0a5c89`), và các bản sửa khác.
- [ ] **R5. Cách tốt nhất là có lịch sử git.** Nên nhờ Duyên đẩy repo cục bộ (có commit) lên một nhánh trên GitHub. Gộp từ nhánh có lịch sử dễ và an toàn hơn nhiều so với từ zip.

## 4. Danh sách tính năng — đánh `[x]` vào tính năng bạn muốn gộp

Mức khó: **Thấp** = chủ yếu file mới; **Vừa** = vài file xung đột; **Cao** = nhiều xung đột ở file lõi.

### Nhóm A — Tính năng mới, phần lớn là file mới (nên cân nhắc gộp trước)

- [ ] **F1. Học tập AI: từ khóa chuyên ngành, sổ tay từ vựng, sổ tay bài giảng** — Mức khó: **Vừa–Cao**
  - Backend mới: `specialized_keywords.py`, `learning_notebooks.py` (routes), `learning_content_worker.py`, `learning_content_queue.py`, `learning_notebook_worker.py`, `notebook_editions.py`, `keyword_document_index.py`, `keyword_language_models.py`, `keyword_openai_worker.py`, `live_learning_transcripts.py`, `specialized_keyword_worker.py`, `gemini_learning*.py`, `gemini_keyword_explanations.py` + 7 file test + migration 012–018 (đã trên Neon).
  - Frontend mới: `LectureNotebook.tsx`, `VocabularyNotebook.tsx`, `NotebookRichText.tsx`, `KeywordPollsPanel.tsx`, `LearningProcessingStatus.tsx`, `lectureNotebookModel.ts` + CSS.
  - Xung đột: `StudentKeywords.tsx`, `StudentMaterials.tsx`, `student_learning.py`, `lesson_materials.py`, `lecture_file_text.py`, `db.sql`, `requirements.txt` (thêm `google-genai==3.7.0`), `routes/__init__.py`.
  - Cần thêm khi chạy: **một tiến trình worker riêng** (`python backend/learning_content_worker.py`), **Qwen chạy cục bộ** (Ollama, `SUMMARY_LLM_BASE_URL`), tùy chọn **Gemini** (`GEMINI_API_KEY` và khoảng 15 biến `GEMINI_*`), LibreOffice cho file `.doc/.ppt` cũ.
  - Lưu ý: backend `import core.llm_adapter` **của ai-service** (`ai-service/core/llm_adapter.py`, file mới) → hai dịch vụ bị dính vào nhau, cần xem lại. Gemini gửi nội dung bài giảng lên Google; Duyên đã có cổng kiểm soát (`GEMINI_SOURCE_POLICY=approved`, danh sách lớp/file cho phép) nhưng cần nhóm đồng ý về quyền riêng tư.

- [ ] **F2. Tóm tắt điểm sinh viên khó hiểu cho giảng viên (confusion summary)** — Mức khó: **Vừa** — phụ thuộc F1 (dùng hạn mức Gemini, migration 019)
  - Mới: `routes/giangvien/confusion_summary.py` + test, `QuestionHeatmapDetail.tsx`, `SessionSummaryList.tsx`, trang `giangvien/summary/[list]`, CSS.
  - Xung đột: `SessionSummaryPage.tsx`, `lecturer-summary.module.css`.

- [ ] **F3. Cài đặt tài khoản & hồ sơ (giảng viên + sinh viên)** — Mức khó: **Cao** (trùng với phần hồ sơ của Thái đã gộp, R3)
  - Mới: `account_settings.py`, `account_profile.py`, `student_profile.py` + test; `components/settings/*` (hộp thoại cài đặt, âm thanh thông báo), `components/account/*`, `sinhvien/Profile.tsx`; migration tùy chọn `optional/lecturer_profile.sql`, `optional/student_account_profile.sql` (thêm cột `contact_email`, `birth_date`, `gender`).
  - Xung đột: `header.jsx`, `sidebar.jsx`, `ProfileSettingsPage.tsx`, các trang profile/settings.
  - Cần quyết định: giữ hồ sơ của Thái (đang có) hay thay bằng bản của Duyên.

- [ ] **F4. Trang `/chatbot` riêng và trang xem phản hồi của sinh viên `/sinhvien/responses`** — Mức khó: **Vừa**
  - Mới: `app/chatbot/page.tsx`, `app/sinhvien/responses/page.tsx`.
  - Xung đột: `ChatbotWidget.tsx`, `StudentCourseChat.tsx`, `ReplyNotice.tsx`, `chatbot.css`, `routes/chatbot.py`.

### Nhóm B — Sửa giao diện trên file dùng chung (nhiều xung đột, cần xem bằng mắt sau khi gộp)

- [ ] **F5. Điều hướng di động & bố cục chữ dùng chung** (thanh điều hướng navy cho cả hai vai trò, thẻ số liệu xanh trên di động, sidebar gọn, mũi tên sidebar) — Mức khó: **Vừa–Cao**
  - Mới: `MobileNavigation.tsx`, `mobile-navigation.module.css`, `workspace-typography.css`, `mobile-metrics.module.css`.
  - Xung đột: nhiều file CSS (`classroom.module.css` 30 đoạn, `lichhoc.module.css` 20, `class-roster.module.css` 18, `addclassmodal.module.css` 18…), `sidebar.jsx`, `BottomNav.jsx`, `layoutGV.jsx`, `site-shell.tsx`.

- [ ] **F6. Ngôn ngữ giao diện Việt/Anh dùng chung** (áp dụng cho phòng học, thông báo, câu hỏi nhanh) — Mức khó: **Cao** (trùng mục 7 bạn đã làm ở `fecf507`, R3)
  - Xung đột rải khắp: `lib/language.ts`, `LecturerQuickPoll.tsx`, `NotificationBell.tsx`, các trang phòng học.

- [ ] **F7. Hỏi đáp phía giảng viên: lọc thẻ số liệu Q&A/ClassBot, dịch câu hỏi và trạng thái trả lời** — Mức khó: **Vừa**
  - Xung đột: `LecturerQuestionWorkspace.tsx` (18 đoạn), `lecturer-question-workspace.module.css`, `lecturer-qna-workspace.module.css`.

- [ ] **F8. Quản lý lớp: sao chép link/QR tham gia, xóa lớp từ hộp sửa, xóa buổi học lẻ, đóng menu thêm lớp** — Mức khó: **Vừa**
  - Xung đột: `class.tsx`, `EditClassModal.tsx`, `ClassDetailModal.tsx`, `AddClassModal.tsx`, `ClassRosterManager.tsx`, `backend/routes/giangvien/classes/class.py`.

### Nhóm C — Phòng học trực tiếp (lõi realtime, rủi ro cao nhất)

- [ ] **F9. Phòng học: trạng thái phòng giảng viên, menu không gian làm việc, dịch câu hỏi trong phòng, nút thoát cho sinh viên, đồng bộ nét bút/chú thích, thu nhỏ phòng sinh viên, đóng slide chia sẻ cho mọi người** — Mức khó: **Cao** (trùng mục 6 và 20 bạn đã làm, R3)
  - Mới: `LecturerRoomStatus.tsx`, `RoomWorkspaceMenu.tsx`, `RoomQuestionTranslation.tsx`, `StudentRoomExit.tsx`, `RoomAnnotations.tsx`, `ai-service/modules/slides/test_room_annotations.py`.
  - Xung đột: `LecturerClassroomView.tsx` (**33 đoạn**), `LiveClassroomView.tsx` (21), `room/page.tsx` (13), `RoomHost.tsx`, `SlideFollower.tsx`, `PenLayer.tsx`, `ParticipantsDialog.tsx`, `PresentFilesDialog.tsx`, `useRoomMedia.ts`; ai-service `slides/router.py`, `room_media.py`, `qa/router.py`, `core/auth.py`.
  - Đề xuất: chỉ chọn từng phần nhỏ (ví dụ "đóng slide chia sẻ cho mọi người", "nút thoát cho sinh viên") thay vì gộp cả cụm.

- [ ] **F10. STT: xử lý đoạn trực tiếp, khôi phục lịch sử phụ đề khi vào lại phòng** (nhánh `fix/stt-live-segments`, `f1f1b40`) — Mức khó: **Cao**
  - Xung đột với module STT mới hơn của bạn (`f6720b0`, `8bee0fe`) đã được đo trong `Spec_Driven_Dev/docs/sdd/STT_accuracy`.
  - Đề xuất: **không lấy phần nhận dạng**; chỉ xem xét riêng phần "khôi phục lịch sử phụ đề" nếu bản của bạn chưa có, và phải qua quy trình SDD của STT_accuracy.

### Nhóm D — Công cụ, tài liệu (rủi ro thấp, giá trị thấp)

- [x] **F11. Playwright e2e + tài liệu kiểm thử Sprint 1 + cấu hình VPS** — Mức khó: **Thấp**
  - `package.json`/`playwright.config.ts` ở gốc, `e2e/example.spec.ts` (chỉ là ví dụ 18 dòng), `docs/qa-sprint1.md`, `deploy/vps/.env.example`; xung đột nhỏ ở `deploy/vps/Caddyfile`, `frontend/package.json` (Duyên bỏ `playwright-core` và 2 script audit của bạn — nên giữ của bạn).

### Không lấy

- 116 file là **bản cũ hơn** của bạn (luồng đăng ký/gửi mã, `serve.py`, `CLAUDE.md`, STT…).
- Các thay đổi nhỏ trong file cấu hình dùng chung (`.gitignore`, `.gitleaks.toml`, `.github/workflows/ci.yml`, `backend/app.py`, `audit_service.py`) chỉ lấy nếu tính năng đã chọn cần, và xem từng dòng.

## 5. F3, F6, F9: phần nào bạn ĐÃ CÓ (bỏ qua), phần nào MỚI (cần gộp)

So với `docs/Duyen_plan.md` (các mục bạn đã làm ngày 02/12) và code hiện tại của `Hoan_branch`:

| Tính năng | Phần của Duyên | Bạn đã có? | Quyết định |
|---|---|---|---|
| F9 | Nét bút trên slide theo từng trang (`RoomAnnotations` cho slide) | **Có** (`b7e49a4`, `PenLayer`, mục 6) | Bỏ qua |
| F9 | Thu nhỏ phòng **giảng viên** khi sang trang khác, menu điều hướng trong phòng (`RoomWorkspaceMenu`) | **Có** (`3e686bf`, `RoomHost` iframe + `postToHost`, mục 20) | Bỏ qua |
| F9 | Thẻ trạng thái phòng giảng viên (`LecturerRoomStatus`: chưa bắt đầu/trực tiếp/đã kết thúc) | **Có** về chức năng (`73dac02`, mục 3) — của Duyên chỉ khác giao diện | Bỏ qua (nếu thích giao diện thì lấy riêng CSS sau) |
| F9 | Màn hình khi sinh viên bị mời ra / buổi kết thúc (`StudentRoomExit`) | Có xử lý `session_kicked`/`session_closed` nhưng chưa có màn hình riêng | **Mới (nhỏ)** |
| F9 | Thu nhỏ phòng **sinh viên** (giữ kết nối khi sang trang khác; `RoomHost` nhận vai trò `student`) | **Chưa** (sinh viên đang chạy phòng trực tiếp) | **Mới** |
| F9 | Giảng viên **đóng slide chia sẻ cho cả phòng** (`DELETE /api/v1/slides/file` ở ai-service) | **Chưa** | **Mới** |
| F9 | Dịch câu hỏi trước khi gửi/hiển thị (`RoomQuestionTranslation`, dùng cả ở trang Q&A giảng viên) | **Chưa** | **Mới** → gộp cùng F7 |
| F9 | Vẽ trên **màn hình chia sẻ** (không chỉ slide) | Chưa rõ, cần thử tay | Kiểm tra khi gộp đợt 5 |
| F6 | Dịch Việt/Anh **trong phòng giảng viên**, câu hỏi nhanh, hộp thoại người tham gia/đổi file | **Có** (`fecf507`, mục 7) | Bỏ qua |
| F6 | Dịch Việt/Anh cho **phía sinh viên** (Home, Classroom, phòng sinh viên), **thông báo** (`ReplyNotice`, `QAToast`, `AiAccessNotice`), khung trang (`site-shell`), dashboard giảng viên | **Chưa** (19 file chỉ bản Duyên dùng `lib/language`) | **Mới** |
| F3 | Hồ sơ + avatar ở header | **Có** (`efe7a19`, của Thái) — nhưng **chỉ lưu ở trình duyệt** (`localStorage` trong `auth.service.js`) | Giữ giao diện của bạn |
| F3 | Lưu hồ sơ **trên máy chủ** (`PATCH /auth/student/profile`, `PATCH /auth/lecturer/profile`, thêm cột `contact_email`, `birth_date`, `gender`) | **Chưa** | **Mới** — ⚠ trùng đường dẫn với `GET` đang có trong `backend/routes/login.py`: phải **gộp vào một route**, không đăng ký hai blueprint |
| F3 | Hộp thoại **Cài đặt** (`/auth/account/settings`, âm thanh thông báo, ngôn ngữ) | **Chưa** | **Mới** → gộp cùng F6 |

## 6. Kế hoạch gộp theo đợt (thay cho kế hoạch cũ ở mục 7)

**Nguyên tắc chung**
- Làm trên nhánh riêng `merge-duyen` tạo từ `Hoan_branch`; **mỗi đợt một commit**; không gộp vào `Hoan_branch`/`master` khi chưa xong và bạn chưa duyệt.
- Với file xung đột: **lấy bản của bạn làm nền**, chỉ thêm phần mới của Duyên đã ghi ở bảng mục 5 và mục 4. Không lấy 116 file cũ.
- Không áp migration nào lên Neon khi chưa hỏi (012–018 đã có sẵn trên Neon; 019 và 2 migration tùy chọn chưa kiểm).
- **Dừng sau mỗi đợt** để bạn xem kết quả và cho phép làm đợt tiếp theo.

**Quy trình kiểm thử sau mỗi đợt (dùng agent trong `.claude/agents`)**
1. `coder`: gộp code của đợt, xử lý xung đột theo nguyên tắc trên.
2. `tester`: chạy `cd backend; python -m pytest tests` (hiện 680 test), `cd ai-service; pytest` (cần cài đủ venv ở đợt 0), `npx tsc --noEmit`, `npm run lint`, `npm run build`; viết thêm test cho phần mới (đúng / lỗi / không đủ quyền). Báo số liệu thật.
3. `reviewer`: đọc `git diff` của đợt — phân quyền JWT/vai trò, hợp đồng API backend ↔ `services/`, migration ↔ `db.sql`, trùng route.
4. **Bạn thử tay** theo danh sách của đợt (ghi ở từng đợt bên dưới).
5. Ghi kết quả + mã commit vào file này.

| Đợt | Làm cùng nhau | Vì sao gộp chung | Kiểm thử riêng của đợt |
|---|---|---|---|
| **0. Chuẩn bị** | Tạo nhánh `merge-duyen`; cài đủ thư viện cho `ai-service/.venv` (hiện thiếu numpy/fastapi/torch); cập nhật `db.sql` cho bảng 012–019; đổi số migration quản trị trong `KE_HOACH.md` thành **020**; sửa `tester.md` (đang ghi "backend chưa có test" — đã sai) | Mọi đợt sau cần chạy được test ai-service và `db.sql` đúng | Chạy toàn bộ test **trước khi gộp** để có mốc so sánh (backend 680 đạt; ai-service chưa có số) |
| **1. Backend học tập AI** (F1 phần backend) | Các file backend mới của F1, 7 file test, migration 012–018 vào repo, `google-genai` vào `requirements.txt`, đăng ký blueprint trong `routes/__init__.py`, sửa `student_learning.py`, `lesson_materials.py`, `lecture_file_text.py`; xem lại việc backend `import core.llm_adapter` của ai-service | Chỉ backend, không đụng giao diện → dễ kiểm bằng test; là nền cho đợt 2 | Test của Duyên + 680 test cũ; `test_route_auth_coverage.py` phải bao các route mới; chạy worker trên DB tạm (không Neon) với Qwen tắt → phải báo lỗi rõ, không treo |
| **2. Giao diện học tập + tóm tắt điểm khó hiểu** (F1 frontend + F2) | Sổ tay bài giảng, sổ tay từ vựng, từ khóa chuyên ngành (`StudentKeywords.tsx`, `StudentMaterials.tsx`), `confusion_summary.py` + migration 019, trang tóm tắt giảng viên | F2 dùng chung hạn mức Gemini và dữ liệu với F1 | Bạn thử: sinh viên mở sổ tay/từ vựng của một buổi; giảng viên xem tóm tắt điểm khó hiểu; tắt Gemini thì giao diện vẫn chạy |
| **3. Hồ sơ trên máy chủ + Cài đặt + ngôn ngữ dùng chung** (F3 phần mới + F6 phần mới) | `PATCH` hồ sơ gộp vào route `GET` sẵn có trong `login.py`; 2 migration tùy chọn (thêm cột); `SettingsDialog`/`AccountSettings`; chuyển hồ sơ từ `localStorage` lên máy chủ (giữ giao diện của Thái); áp `lib/language` cho phía sinh viên, thông báo, khung trang | Ngôn ngữ được chọn trong hộp thoại Cài đặt; cả hai đều đụng `header.jsx`, `sidebar.jsx`, `site-shell.tsx` → làm một lần đỡ xung đột lặp | Test quyền: sinh viên không sửa được hồ sơ người khác; đăng nhập trên 2 trình duyệt thấy cùng hồ sơ; đổi ngôn ngữ → trang sinh viên và thông báo đổi theo; `npm run check:i18n` |
| **4. Hỏi đáp: giảng viên + chatbot + dịch câu hỏi** (F7 + F4 + `RoomQuestionTranslation` của F9) | Lọc thẻ số liệu Q&A/ClassBot, dịch câu hỏi và trạng thái, trang `/chatbot`, trang `/sinhvien/responses`, `ChatbotWidget`, `StudentCourseChat`, `ReplyNotice` | Cùng xoay quanh câu hỏi/câu trả lời; `RoomQuestionTranslation` được dùng ở cả trang Q&A giảng viên lẫn phòng học | Bạn thử: sinh viên hỏi → giảng viên lọc/dịch/trả lời → sinh viên thấy ở `/sinhvien/responses` |
| **5. Phòng học — phần mới** (F9 phần mới) | Thu nhỏ phòng sinh viên (`RoomHost` cho vai trò `student`), đóng slide chia sẻ cho cả phòng (`DELETE /api/v1/slides/file` + nút), màn hình `StudentRoomExit`; kiểm vẽ trên màn hình chia sẻ | Đều chạm phòng realtime (`LiveClassroomView`, `RoomHost`, ai-service `slides/router.py`) → kiểm chung trên 2 trình duyệt | ai-service: `test_room_annotations.py`, `test_slide_sharing.py`, `test_route_auth_coverage.py` (route DELETE mới phải chỉ cho giảng viên); thử tay 2 trình duyệt: giảng viên đóng slide → sinh viên mất slide; sinh viên thu nhỏ phòng vẫn nhận phụ đề |
| **6. Giao diện di động + quản lý lớp** (F5 + F8) | Thanh điều hướng di động, `workspace-typography.css`, thẻ số liệu, sidebar; sao chép link/QR, xóa lớp, xóa buổi lẻ | Chủ yếu CSS và trang giảng viên; làm cuối để không phải sửa CSS nhiều lần | `npm run audit:responsive` (11 cỡ màn hình); test backend cho xóa lớp/xóa buổi (đúng / không phải lớp của mình) |
| **7. (Tùy chọn) Công cụ** (F11) | Playwright, `docs/qa-sprint1.md`, cấu hình VPS | Không ảnh hưởng tính năng | Chạy được `e2e/example.spec.ts` |

### Kết quả đợt 0 (2026-12-06) — xong, chờ bạn duyệt để sang đợt 1

Nhánh: `merge-duyen` (từ `Hoan_branch` `2838b9e`).

- [x] **Nhánh `merge-duyen`** đã tạo.
- [x] **Migration 012–019 chép vào `backend/migrations/`** (8 file, nguyên văn của Duyên, đổi CRLF→LF). 2 migration tùy chọn về hồ sơ (`optional/*.sql`) **chưa chép**, để đợt 3.
- [x] **`db.sql` gộp** (3-way từ gốc `f929ed9`): thêm 336 dòng, chỉ gồm bảng/chỉ mục/hàm/trigger của 012–019. **Cố ý bỏ** 3 cột hồ sơ `contact_email`, `birth_date`, `gender` ở `lecturers`/`students` (thuộc F3, đợt 3). Lưu ý: file trên đĩa của bạn dùng CRLF còn bản Duyên dùng LF, nên lần đầu so sánh trực tiếp ra "xung đột cả file"; sau khi chuẩn hóa chỉ còn 2 xung đột nhỏ đã xử lý.
- [x] **Đổi số migration quản trị 012 → 020** trong `docs/KE_HOACH.md` và `docs/KE_HOACH_ADMIN.md` (3 chỗ).
- [x] **Sửa tài liệu cũ**: `CLAUDE.md` (`001…009` → `001…019`), `README.md` mục 4.1 (`001 → 004` → `001 → 019`).
- [x] **Sửa `.claude/agents/tester.md`**: bỏ câu "backend chưa có test", thêm quy tắc chỉ chạy test liên quan, dùng Python hệ thống cho ai-service.
- [x] **Venv ai-service: không cần cài.** ai-service đang chạy bằng **Python 3.11 hệ thống**, đã có torch 2.14 (CUDA), fastapi, pytest 8.4.2. `ai-service/.venv` (chỉ 16 gói) bị `deploy/start-all.ps1` bỏ qua tự động. Không cài gì thêm.
- [ ] **Mốc test ai-service: chưa lấy** — theo yêu cầu của bạn, không chạy cả bộ test. Ở các đợt sau chỉ chạy test của phần vừa đổi.

**Kiểm thử đã chạy (chỉ phần liên quan, trên PostgreSQL tạm cổng 55432, không phải Neon):**

| Kiểm tra | Kết quả |
|---|---|
| `db.sql` mới nạp vào DB trống | thành công, không lỗi |
| `db.sql` **cũ** (HEAD) + migration 012 → 019 lần lượt | cả 8 migration chạy không lỗi |
| So sánh hai DB trên | **giống hệt**: 51 bảng, 13 trigger, cùng danh sách cột và kiểu |
| `pytest backend/tests/test_schema_migrations.py` | **44 đạt** (kiểm tĩnh: số thứ tự liên tục, chạy lại được, đủ trong `db.sql`) |

**Chưa kiểm:** các migration chưa được thử trên dữ liệu thật (DB tạm trống); Neon đã có sẵn 012–018, riêng **019 chưa biết** đã áp chưa (không kiểm vì chưa cần) — hỏi bạn trước khi áp.

### Kết quả đợt 1 (2026-12-06) — xong, chờ bạn duyệt để sang đợt 2

- [x] **25 file mới**: 13 module học tập (`gemini_*`, `keyword_*`, `learning_*`, `notebook_editions`, `specialized_keyword_worker`, `live_learning_transcripts`), 2 route (`learning_notebooks.py`, `specialized_keywords.py`), 2 tài liệu, 7 file test, và `ai-service/core/llm_adapter.py`.
- [x] **File có sẵn, chỉ thêm phần F1**: `routes/__init__.py` (gắn 2 route mới), `class.py` và `chitiet.py` (gọi `index_uploaded_document` khi tải bài giảng), `lecture_file_text.py`, `lesson_materials.py`, `requirements.txt` (`google-genai==3.7.0`), `.env.example` (khối `GEMINI_*`, mặc định `LEARNING_AI_PROVIDER=qwen`, Gemini tắt).
- [x] **Giữ bản của bạn** ở các chỗ Duyên đang thiếu (do bản của cô ấy cũ hơn): trình chiếu file (migration 011) trong `chitiet.py`, kiểm tra sinh viên bị mời ra khi bình chọn, và `timetable_conflicts`.
- [x] **Bỏ route `/keywords` cũ** (trong `student_learning.py` và `lesson_materials.py`), vì route mới của Duyên thay thế (có phân trang và trạng thái xử lý). Đã xác nhận mỗi URL chỉ còn một nơi định nghĩa.
- [x] **Sửa 1 dòng trong code của Duyên**: `keyword_language_models.py` import `AiService` từ `modules.live_translate.tools.ai_service` (nơi nó nằm sau lần gộp STT của Tân). **Module STT không bị đổi.**

**Kiểm thử (chỉ phần liên quan): 184 đạt, 3 bỏ qua.**
7 file test F1 mới, `test_route_auth_coverage` (route mới đều đòi đăng nhập), `test_class_material_upload`, `test_session_presenting`, `test_class_detail`, `test_session_summaries`, `test_session_kick`, `test_internal_sync`, `test_schema_migrations`.
3 test bỏ qua vì chưa cài `google-genai` (test gọi Gemini thật cần gói này); **chưa cài**, chờ bạn cho phép.

**Chưa kiểm / lưu ý để sang đợt 2:**
- Chưa chạy worker học tập trên PostgreSQL thật (test dùng SQLite; nhiều truy vấn dùng `jsonb`, `FILTER`, hàm SQL của migration 012–019). Nên thử trên PostgreSQL tạm trước khi áp lên Neon.
- Frontend hiện tại gọi `/learning/keywords` chỉ lấy `items`; response mới có thêm `total`, `page`, `processing`. Giao diện sẽ cập nhật ở đợt 2.
- Backend nhập `core.llm_adapter` của ai-service qua đường dẫn thư mục (hai dịch vụ gắn với nhau); cần giữ cả hai thư mục khi triển khai.
- Chưa chạy review bằng agent `reviewer`; mình đã tự đọc diff. Có thể chạy thêm nếu bạn muốn.

### Kết quả đợt 2 (2026-12-06) — xong, chờ bạn duyệt để sang đợt 3

**F1 giao diện (sinh viên):**
- [x] `StudentKeywords.tsx` **thay bằng bản của Duyên** (phân trang, tìm kiếm, sổ tay, bình chọn). Bản cũ của bạn là bảng từ khóa đơn giản (121 dòng); bản mới là bản viết lại đầy đủ, vẫn dùng `openDialog` của `lib/compat` và nhận `language` như cũ nên `StudentDashboard` không phải sửa.
- [x] 9 file mới: `LectureNotebook`, `VocabularyNotebook`, `KeywordPollsPanel`, `LearningProcessingStatus`, `NotebookRichText`, `lectureNotebookModel.ts` và 3 file CSS module.
- [x] 1 chỗ sửa theo quy ước của bạn: `.at(-1)` → `last()` (`lib/compat`) trong `LectureNotebook.tsx`.

**F2 điểm khó hiểu (giảng viên):**
- [x] Backend: `routes/giangvien/confusion_summary.py` (3 route dưới `/giang-vien/dashboard/confusion`: `/questions`, `/question-ids`, `/recommendations`), đăng ký trong `routes/__init__.py`, kèm `tests/test_confusion_summary.py`.
- [x] Giao diện: trang mới `ConfusionSummaryPage` tại **`/giangvien/summary/confusion`**, kèm `confusion-summary.module.css` và `mobile-metrics.module.css` (55 dòng, thuộc F5 nhưng trang này cần).
- **Khác kế hoạch ban đầu (quyết định của mình, cần bạn xác nhận):** Duyên **thay hẳn** `/giangvien/summary` (bản đồ nhiệt) bằng trang điểm khó hiểu, rồi dời bản đồ nhiệt xuống `/giangvien/summary/[list]` + `QuestionHeatmapDetail`, và hai trang đó cần thêm route `/students`, `/question-groups/<id>` trong `dashboard.py` (thuộc F7, đợt 4). Làm theo cách của Duyên ngay bây giờ thì bản đồ nhiệt của bạn sẽ mất đến đợt 4. Vì vậy mình **giữ nguyên trang bản đồ nhiệt ở `/giangvien/summary`**, đặt trang mới ở `/giangvien/summary/confusion` và thêm một liên kết "Xem điểm khó hiểu của buổi học →" ở đầu trang cũ. Ở đợt 4 có thể chuyển sang cách bố trí của Duyên nếu bạn muốn.

**Cố ý không gộp (thuộc đợt khác):** `StudentMaterials` (bản bạn có ràng buộc micro và `last` riêng; phần của Duyên chỉ là kiểu chữ F5), `StudentDashboard`, `Home`, `ClassDetailModal`, `class-timetable.service` (F6/F5/F8), `LecturerQuestionWorkspace`, `SessionSummaryList`, `QuestionHeatmapDetail` (F7).

**Kiểm thử (chỉ phần liên quan):**
| Kiểm tra | Kết quả |
|---|---|
| `test_confusion_summary` + `test_route_auth_coverage` | **112 đạt** (route mới đều đòi đăng nhập và đúng vai trò giảng viên) |
| `npx tsc --noEmit` | 0 lỗi |
| `eslint` trên 10 file đã đổi | 0 lỗi, 0 cảnh báo |
| Đối chiếu tên class CSS với file CSS | đủ (40 class của `StudentKeywords`, 35 của `LectureNotebook`, 25 của trang mới) |

**Chưa kiểm:**
- Chưa chạy giao diện thật: chưa `npm run build`, chưa mở trình duyệt, chưa thử với dữ liệu thật. Cần bạn thử tay: sinh viên mở `/sinhvien/keywords` (sổ tay, từ vựng, bình chọn); giảng viên mở `/giangvien/summary` → liên kết → trang điểm khó hiểu.
- Trang điểm khó hiểu có liên kết sang `/giangvien/qna?status=…&topic=…`; bộ lọc theo các tham số này chỉ hoạt động sau khi gộp F7 (đợt 4), hiện trang Q&A bỏ qua các tham số đó.
- Gợi ý của AI ở trang điểm khó hiểu gọi Gemini (`gemini_learning`); khi chưa cấu hình `GEMINI_*` cần xem trang báo gì (chưa thử).
- Truy vấn của `confusion_summary` chưa chạy trên PostgreSQL thật (test dùng SQLite).

### Kết quả đợt 3 (2026-12-06) — xong, chờ bạn duyệt để sang đợt 4

**F3, backend (hồ sơ và cài đặt lưu trên máy chủ):**
- [x] `GET/PATCH /auth/lecturer/profile` và `/auth/student/profile` gộp vào blueprint mới, **thay hai route `GET` cũ trong `login.py`** (đã xóa 22 dòng). Vẫn trả `lecturer_code` / `student_code` / `full_name` / `email` để giao diện cũ không hỏng (bản Duyên bỏ `lecturer_code`, mình thêm lại).
- [x] `GET/PATCH /auth/account/settings` (ngôn ngữ lưu ở cột `preferred_language`, có sẵn) và `PUT /auth/account/password` (đổi mật khẩu khi đã đăng nhập: có giới hạn 10 lần/15 phút, kiểm tra mật khẩu hiện tại, chính sách mật khẩu như quên mật khẩu).
- [x] **Migration 020** `020_account_profile_fields.sql` (cột `contact_email`, `birth_date`, `gender` cho `lecturers`, `students`), đã cập nhật `db.sql` và `OPTIONAL_SCHEMA`. Không áp lên Neon. **Migration quản trị tài khoản trong kế hoạch đổi 020 → 021.**
- [x] **KHÔNG lấy `password_reset.py` của Duyên.** Bản của cô ấy là bản cũ "chọn 1 trong 4 số" (lỗi bảo mật mục 3b trong báo cáo đánh giá). Mình chỉ thêm hàm `password_validation_error` vào bản của bạn (và cho chính route đặt lại mật khẩu dùng hàm đó, hành vi không đổi). Đã kiểm: phản hồi quên mật khẩu không trả `choices` hay mã.
- [x] Sửa 1 lỗi trong code của Duyên do test tìm ra: `ZoneInfo("Asia/Ho_Chi_Minh")` không tìm thấy múi giờ trên máy Windows này (thiếu `tzdata`) nên gửi `birthDate` sẽ lỗi 500. Đổi sang múi giờ cố định UTC+7 như mọi module khác của bạn.
- [x] Viết **test mới** `test_account_profile.py` (5 test; Duyên không có test cho route hồ sơ).

**F3, giao diện:**
- [x] `AccountSettings` (provider bọc toàn app trong `layout.tsx`), `SettingsDialog` (ngôn ngữ, sáng/tối, thông báo, âm thanh, đổi mật khẩu), `AccountProfile` (ảnh, họ tên, email liên hệ, ngày sinh, giới tính).
- [x] `header.jsx`: mục "Hồ sơ cá nhân" và "Cài đặt" của cả giảng viên và sinh viên mở hộp thoại mới; nút VI/EN ở header giờ **lưu ngôn ngữ lên máy chủ**; chuông thông báo ẩn khi tắt thông báo. Thêm hiển thị **mã giảng viên** trong hồ sơ mới (bản Duyên chỉ có mã sinh viên).
- [x] `/giangvien/settings`, `/sinhvien/settings` (mở hộp thoại rồi quay về trang chính), `/giangvien/profile` (giữ khung có sidebar), `/sinhvien/profile` dùng hồ sơ mới.
- [x] Chuông thông báo, chatbot, `ReplyNotice` lấy bản Duyên (chỉ khác đúng phần cài đặt/âm thanh/dịch).
- [ ] **Hai modal hồ sơ cũ** (`LecturerProfileModal`, `StudentProfileModal`) và hai trang cũ (`StudentAccountPage`, `ProfileSettingsPage`) **giờ không còn được dùng** nhưng mình chưa xóa. Bạn muốn xóa thì báo.

**F6, ngôn ngữ phía sinh viên:**
- [x] `Classroom.tsx` (phòng sinh viên): dịch toàn bộ chữ, **giữ `aiWebSocket` của bạn** (bản Duyên dùng `WebSocket` thường nên sẽ làm mất tính năng "giảng viên mời sinh viên ra khỏi buổi").
- [x] Lỗi tham gia lớp ở `Home.tsx` (dịch theo mã trạng thái), `QAToast`, `AiAccessNotice` (cách mới: `lib/ai.ts` trả mã lỗi, `AiAccessNotice` dịch theo ngôn ngữ đang chọn), `lib/language.ts` thêm `LocalizedMessage`.

**Cố ý không lấy:**
- `app/layout.tsx` của Duyên: **cũ hơn bản bạn**, mất đoạn chuyển http→https và tắt zoom của người dùng (`userScalable: false`). Chỉ thêm `<AccountSettings>` vào bản của bạn.
- `site-shell.tsx` (bản viết gọn tương đương, không thêm chức năng), `StudentMaterials`, `StudentDashboard`, `class-timetable.service` (đợt 4/6), `app/dashboard/teacher/page.tsx` (thiết kế lại cả trang, cần RoomQuestionTranslation của F9), `SlideFollower` và `app/room/page.tsx` (F9, đợt 5).
- Chế độ tối của Duyên rất nhẹ: chỉ đặt `color-scheme`, nên chuyển sáng/tối chủ yếu đổi màu thanh cuộn và ô nhập, chưa phải giao diện tối toàn bộ.

**Kiểm thử (đã chạy):**
| Kiểm tra | Kết quả |
|---|---|
| Backend nhóm đợt 3 (hồ sơ, cài đặt, đăng nhập, quên mật khẩu, xác thực, schema, quyền route…) | **257 đạt** |
| `tsc --noEmit` | 0 lỗi |
| `eslint` trên các file đã đổi | 0 lỗi (còn 2 cảnh báo cũ ở `Classroom.tsx` đã có trong báo cáo đánh giá) |
| **PostgreSQL thật (tạm, không phải Neon):** `db.sql` mới = `db.sql` cũ + migration 020 (521 cột giống hệt), chạy lại 020 không lỗi | đạt |
| **PostgreSQL thật:** Flask thật, đăng nhập thật, `PATCH` hồ sơ (cột `DATE`), đổi ngôn ngữ, đổi mật khẩu, quyền sai vai trò, không token, người khác không bị đổi | **21/21 đạt** |

**Chưa kiểm:**
- Chưa chạy `npm run build` và chưa mở trình duyệt: `build` ghi đè `frontend/.next` mà bản đang chạy có thể đang dùng. Chưa thử bằng mắt: hộp thoại Cài đặt, hồ sơ, nút VI/EN lưu lên máy chủ, hiển thị trên điện thoại.
- Chưa áp migration 020 lên Neon (khi chưa áp: sửa họ tên/ảnh vẫn được, gửi email liên hệ/ngày sinh/giới tính trả 409 và giao diện hiện thông báo "sẽ mở khi cơ sở dữ liệu được cập nhật").
- Một điểm mình thấy ở bài kiểm tra PostgreSQL (không phải lỗi của đợt này): xóa tài khoản đã có nhật ký bị `audit_logs_check` chặn. Liên quan kế hoạch quản trị tài khoản (`KE_HOACH_ADMIN`), nên xem lại khi làm bước xóa vĩnh viễn.

### Kết quả đợt 4 (2026-12-06) — xong, chờ bạn duyệt để sang đợt 5

**F4 (trang `/chatbot` và trang phản hồi của sinh viên):**
- [x] Thêm `app/chatbot/page.tsx` (giảng viên bọc trong `LecturerLayout`, sinh viên có nút "Về trang chủ") và `app/sinhvien/responses/page.tsx`.
- [x] `StudentDashboard`: thêm cờ `showResponses`, trang "Phản hồi" riêng; trên trang chủ phản hồi thành thẻ xem trước, bấm sẽ mở `/sinhvien/chat?classId=…&tab=answered`. Giữ nguyên phần còn lại của bạn (chuông thông báo, cài đặt, đa ngôn ngữ). Không lấy `MobileNavigation`/`metricStyles` (thuộc F5, đợt 6).
- [x] `StudentQA` + `app/sinhvien/chat/page.tsx`: nhận `tab=answered` và `classId`. Không lấy phần Duyên đổi `canAsk`/`submitStudentQuestion`/`AbortSignal.timeout` (thuộc F9 hoặc trái quy ước `lib/compat`).
- [x] Backend: `/student/dashboard` trả thêm `classId` cho phản hồi; `student_classes.py` chỉ lấy 2 sửa nhỏ này (từ khóa lớp lọc `term_key IS NULL` để không lẫn từ khóa đợt 1). `chatbot.py` `/inbox` trả thêm `classId`, `classCode`.
- [x] `StudentCourseChat`: lỗi lưu theo mã (`load`/`send`) nên đổi ngôn ngữ vẫn đúng. `chatbot.css`: lấy màu `light-dark()` của Duyên, **giữ nguyên hai sửa riêng của bạn** (bong bóng tròn `!important`, nút `.cbot-icon-btn` 30px tròn).
- Không lấy: link tham gia lớp bằng URL trong `student_classes.py` và `room_state` (thuộc F8/F9).

**F7 + dịch câu hỏi:**
- [x] `LecturerQuestionWorkspace.tsx` lấy nguyên bản Duyên (bản của bạn chỉ là bản cũ từ commit gộp nhóm 572a616, chưa sửa riêng): thẻ số liệu bấm để lọc Q&A/ClassBot, lọc theo lớp/chủ đề (nhận `status`, `topic` từ trang "Điểm khó hiểu" của đợt 2), tiếng Việt/Anh, dịch câu trả lời. Hai file CSS tương ứng cũng lấy bản Duyên.
- [x] Thêm `app/room/RoomQuestionTranslation.tsx` (dùng `/api/v1/translate` có sẵn). Hai phòng học chưa dùng, sẽ gắn ở đợt 5 (F9).
- Backend không cần đổi (`/auth/lecturer/classes/questions` và `/learning/sessions` đã đủ trường).

**Chưa lấy (chuyển sang đợt 5 / 6):** `SessionSummaryList`, `QuestionHeatmapDetail`, route `giangvien/summary/[list]` và 2 route `dashboard.py` (`/students`, `/question-groups/<id>`) vì sát với heatmap bạn đang giữ ở `/giangvien/summary`; cần bạn quyết định.

**Test (nhóm liên quan):** `tsc --noEmit` 0 lỗi; eslint các file đổi 0 lỗi; backend `test_route_auth_coverage`, `test_lecturer_dashboard_counts`, `test_header_features`, `test_internal_sync*`, `test_session_closed`, `test_student_qa`: **459 passed**. Chưa có test tự động cho giao diện nên phần bấm tay ở dưới là cần thiết.

**Bạn nên tự thử:** (1) sinh viên có phản hồi → `/sinhvien` thấy thẻ "Phản hồi", bấm → mở tab "Đã phản hồi" đúng lớp; `/sinhvien/responses` hiện danh sách; chuông → bấm thông báo phản hồi nhảy đúng chỗ. (2) `/chatbot` mở cả hai vai trò, bong bóng ẩn ở trang này. (3) Giảng viên `/giangvien/qna`: bấm 3 thẻ số liệu lọc đúng; từ "Điểm khó hiểu" bấm sang Q&A có lọc; nút dịch câu trả lời.

### Kết quả đợt 5 (2026-12-06) — xong, chờ bạn duyệt để sang đợt 6

**Phạm vi:** chỉ phần MỚI của F9 theo bảng mục 5. **Không lấy** bản đồng bộ nét bút/chú thích của Duyên (`RoomAnnotations`, `PUT /slides/annotations`, `SlideFollower` mới): bạn đã có `PenLayer` (`b7e49a4`) và bản của Duyên thay cả giao thức WebSocket nên rủi ro cao.

- [x] **Đóng slide chia sẻ cho cả phòng.** ai-service: `DELETE /api/v1/slides/file` (chỉ giảng viên; xóa file + nét bút, tăng version, phát trạng thái mới cho cả phòng; gọi lại khi không có slide vẫn 200). Frontend: nút X "Đóng slide" trên sân khấu giảng viên (`LecturerClassroomView`), gọi DELETE rồi `setPresentingFile(sid, null)`; có cờ `slideClosed` để học liệu cũ không tự chiếu lại sau 30 giây. `SlideFollower` (sinh viên): khi nhận `has_file=false` thì bỏ slide cũ, về màn hình chờ.
- [x] **Thu nhỏ phòng sinh viên.** `RoomHost` nhận vai trò `student` (`open(sessionId, role)`); đóng phòng ở thanh nhỏ thì hỏi rồi gọi `leaveSession`; ẩn biểu tượng mic STT với sinh viên. `app/room/page.tsx`: sinh viên cũng mở qua khung ở layout gốc; `LiveClassroomView` có nút "Thu nhỏ phòng học" (khi embed). Tắt được bằng `NEXT_PUBLIC_ROOM_MINIMIZE=0` như cũ.
- [x] **Màn hình kết thúc / bị mời ra** (`StudentRoomExit`, của Duyên): "Buổi học đã kết thúc" (có nút mở Hỏi đáp đúng buổi/lớp) và "Bạn đã được giảng viên mời ra" (kèm lý do). Cần backend: `GET /auth/student/sessions/<id>?room_state=1` trả thêm `status` + `classId` khi phiên đã đóng, và ưu tiên báo bị mời ra hơn báo kết thúc. Gọi không có `room_state` thì giữ nguyên như cũ.
- [x] `useStudentSession`: thêm `ended` và `leave()`; **giữ** `subscribeKicked` (phát hiện bị mời ra qua WebSocket) và chu kỳ hỏi 5 giây của bạn — bản Duyên bỏ hai thứ này nên không lấy nguyên.
- [x] **Dịch câu hỏi/câu trả lời trong phòng** (`RoomQuestionTranslation`): sinh viên dịch Việt→Anh câu hỏi trước khi gửi; giảng viên dịch hai chiều câu trả lời nhóm.
- [x] `CLAUDE.md` cập nhật mô tả phòng sinh viên.

**Chưa làm / cần bạn quyết định:**
- **Vẽ trên màn hình chia sẻ:** bút của bạn chỉ vẽ lên slide (`pen && !media.stream`). Vẽ lên màn hình chia sẻ cần đúng phần `RoomAnnotations` + API chú thích của Duyên (đã bỏ ở trên). Nếu cần, nên làm thành một đợt riêng sau khi bạn thử tay.
- Không lấy trong `LiveClassroomView`/`LecturerClassroomView`: `submitStudentQuestion`, `canAsk` cho buổi đã kết thúc, `getUserMedia({audio:true})` (bản Duyên bỏ cấu hình lọc ồn của bạn), `LecturerRoomStatus`, `RoomWorkspaceMenu` (bạn đã có chức năng tương đương).

**Test (nhóm liên quan):** ai-service `test_slide_sharing` (thêm 1 test đóng slide), `test_core_auth` (thêm 2 ca bị cấm: sinh viên và admin gọi DELETE), `test_route_auth_coverage`: **173 passed, 2 xfailed**; backend `test_session_closed` (thêm 1 test `room_state`) và `test_session_kick`: **79 passed**; `tsc --noEmit` 0 lỗi; eslint file đổi 0 lỗi (1 cảnh báo cũ ở `LecturerClassroomView.tsx:81`). Không chạy `npm run build` (sẽ ghi đè bản `.next` đang phục vụ).

**Bạn nên tự thử (phòng học, cần 2 trình duyệt, giảng viên + sinh viên):**
1. Sinh viên vào phòng đang LIVE → bấm "Thu nhỏ phòng học" → sang `/sinhvien/my-class`: cửa sổ nhỏ vẫn chạy phụ đề/slide; mở lại phòng không bị vào hai lần; đóng cửa sổ nhỏ hỏi xác nhận và sinh viên hiện "đã rời" trong danh sách tham gia.
2. Giảng viên chiếu một PDF → bấm X "Đóng slide": cả giảng viên và sinh viên về màn hình chờ; chiếu file khác lại hiện bình thường.
3. Giảng viên bấm Kết thúc buổi: sinh viên (đang xem hoặc đang thu nhỏ) thấy "Buổi học đã kết thúc" và nút Hỏi đáp; mời sinh viên ra: sinh viên thấy màn hình "bị mời ra" kèm lý do.
4. Nút "Dịch Việt → Anh" ở ô hỏi của sinh viên; chọn chiều dịch ở ô trả lời nhóm của giảng viên.

### Kết quả đợt 6 (2026-12-06) — xong, chờ bạn duyệt

**F8 — quản lý lớp:**
- [x] `ClassDetailModal`: nút **sao chép mã lớp** và **sao chép liên kết tham gia** (có thông báo thành công/lỗi). Không lấy phần Duyên đổi cách vào phòng (bỏ nhánh "không LIVE thì vào trang chi tiết buổi"), vì bạn đang giữ luồng đó.
- [x] `EditClassModal`: nút **xóa buổi học lẻ** (có hỏi xác nhận; buổi đã có trong cơ sở dữ liệu thì chuyển `active=false`, buổi mới thêm thì bỏ khỏi danh sách), ô tích **"Hiện buổi đã hủy"**.
- [x] `class.tsx`: menu **Thêm lớp** tự đóng khi bấm ra ngoài hoặc nhấn Esc. (Phần "xóa lớp từ hộp sửa": bản Duyên chỉ đổi `handleDeleteClass` trả về true/false, chưa thấy có nút mới nên mình **không lấy**; nếu bạn thấy Duyên có nút xóa lớp trong hộp sửa thì báo mình.)
- [x] Backend `POST /auth/student/classes/join` nhận cả **liên kết tham gia** (`…?join=MÃ`, `code`, `classCode`), mã tra không phân biệt khoảng trắng đầu/cuối. Test mới `test_join_by_link.py` (6 ca: liên kết không có mã, mã quá dài, thiếu mã, không token…).

**F6 còn lại — thông báo trùng lịch song ngữ:**
- [x] `timetable_conflicts.find_conflicting_schedule` trả `{code: "schedule_conflict", message, message_en}` (trước là chuỗi); `class.py`, `timetable.py` trả thẳng object đó với HTTP 409 (`message` tiếng Việt vẫn giữ nên giao diện cũ không hỏng). `localizedTimetableError` ở `class-timetable.service`; `AddClassModal` và `EditClassModal` hiện lỗi theo ngôn ngữ đang chọn. 3 file test của Duyên (`test_timetable*.py`) cập nhật theo.

**F5 — giao diện di động:**
- [x] File mới: `MobileNavigation.tsx` + `mobile-navigation.module.css` (thanh dưới màu navy, nút "Thêm" mở menu, đóng bằng Esc/bấm ngoài/chọn mục), `workspace-typography.css` (cỡ chữ thống nhất, bật bằng thuộc tính `data-workspace-typography`).
- [x] **Sinh viên** (`StudentDashboard`): dùng `MobileNavigation`; nút Cài đặt mở hộp Cài đặt chung của đợt 3 (bỏ hộp thoại ngôn ngữ cũ); thẻ "Tổng số lớp" dùng `mobile-metrics`. **Giảng viên**: `BottomNav` thay bằng bản dùng `MobileNavigation` (4 mục chính + "Thêm" chứa toàn bộ menu), `layoutGV` bỏ trạng thái mở menu cũ; `components/shell/layout.jsx` bật kiểu chữ chung cho giảng viên.
- [x] **CSS lấy nguyên bản Duyên (11 file):** `learning`, `notification-bell`, `addclassmodal`, `class-roster`, `edit-class-modal`, `lecturer-summary`, `lecturerMaterials`, `lichhoc`, `studentClasses`, `studentLearning`, `studentQA`; `class-detail` lấy bản Duyên + giữ lớp `copyButton`. Điều kiện an toàn: file đó bạn chưa sửa riêng sau lần gộp nhóm, và mọi class mà TSX của bạn đang dùng đều còn trong CSS mới (đã kiểm tự động, 13/13 file).
- **Cố ý KHÔNG lấy:** `studentDashboard.module.css` (có sửa riêng của bạn: nút chuông `!important`, tiêu đề sidebar thu gọn, vùng bấm cảm ứng); `classroom.module.css` (30 đoạn xung đột) và `chitiet.module.css` (12) — trang phòng giảng viên bạn đã chỉnh; `sidebar.module.css`, `header.css`, `class.module.css`, `login`/`landing`/`home.module.css` (xung đột; sidebar bạn có nút thu gọn riêng). `StudentMaterials`, `app/dashboard/teacher/page.tsx`, `SlideFollower` kiểu F6 cũng không lấy (xem mục dưới).

**Chưa làm / ghi nhận:**
- `npm run audit:responsive` (11 cỡ màn hình) **chưa chạy**: cần bản build mới đang chạy ở `localhost:4000` và trình duyệt Playwright; chạy sau khi bạn build.
- `app/dashboard/teacher/page.tsx` (Duyên thiết kế lại cả trang) và các CSS có xung đột nêu trên: chỉ nên lấy khi bạn muốn đổi giao diện các trang đó; để quyết định riêng.
- Các file trang giảng viên/sinh viên cũ không còn dùng sau đợt 3 (`bottomnav.module.css` cũng vậy) vẫn chưa xóa.

**Test (nhóm liên quan):** backend `test_timetable`, `test_timetable_conflicts`, `test_class_edit`, `test_join_by_link` (mới), `test_route_auth_coverage`, `test_session_closed`, `test_class_detail`, `test_lecturer_dashboard_counts`: **254 passed**; `tsc --noEmit` 0 lỗi; `eslint src` 0 lỗi (7 cảnh báo cũ, không thêm).

**Không làm:** F10 (STT của Duyên — giữ module STT của bạn), và các phần F3/F6/F9 ghi "Bỏ qua" ở mục 5.

### Kết quả đợt 7 (2026-12-07) — xong (chưa commit)

- [x] Lấy từ bản Duyên: `package.json` + `package-lock.json` (gốc repo, chỉ có `@playwright/test`, `@types/node`), `playwright.config.ts`, `e2e/example.spec.ts`, `docs/qa-sprint1.md`, `deploy/vps/.env.example` (`APP_DOMAIN`).
- [x] **Giữ bản của bạn:** `deploy/vps/Caddyfile` (bản của bạn chặn thêm `/internal` ở `ai.` — bản Duyên thiếu) và `frontend/package.json` (không đụng).
- [x] `.gitignore` thêm `/playwright-report/`, `/test-results/`, `/blob-report/`.
- [x] Chạy thật: `npx playwright test --project=chromium` → **2 passed** (ví dụ này mở playwright.dev, cần Internet; firefox/webkit chưa cài nên chưa chạy).
- Lưu ý: `docs/qa-sprint1.md` nhắc `tests/` (Jest, Postman, `test_login_demo.py`) (`backend/tests/serve_postman.py` thì có); các file `tests/…` **không có** ở cả hai repo nên tài liệu chỉ để tham khảo.

## 7. Kế hoạch cũ (đã được thay bằng mục 6)

1. **Chuẩn bị:** xin Duyên đẩy repo có lịch sử lên GitHub (R5). Nếu không được, dùng bản zip như đã thử.
2. **Tạo nhánh riêng** từ `Hoan_branch`, ví dụ `merge-duyen`; không gộp thẳng vào `Hoan_branch`/`master`.
3. **Gộp từng tính năng đã chọn**, mỗi tính năng **một commit**, theo thứ tự: Nhóm A (F1 → F2 → F4) → Nhóm B → Nhóm C. Với file xung đột: giữ phần của bạn làm nền, thêm phần của Duyên.
4. **Sau mỗi tính năng:** chạy `pytest` backend, `pytest` ai-service (cần cài đủ venv trước), `tsc --noEmit`, `eslint`, rồi mở giao diện kiểm tra bằng mắt.
5. **Migration:** cập nhật `db.sql` cho các bảng 012–019; đổi số migration quản trị của bạn thành 020+ (R1). Không áp gì lên Neon khi chưa hỏi.
6. **Cấu hình:** thêm các biến mới vào `.env.example` (không ghi khóa thật); quyết định có bật Gemini/worker hay không.
7. **Ghi kết quả** vào file này (commit nào, test nào đạt) trước khi gộp nhánh `merge-duyen` vào `Hoan_branch`.

## 8. Việc chờ bạn quyết định

- [ ] Chọn các đợt muốn làm ở mục 6 (đợt 0 bắt buộc nếu làm bất kỳ đợt nào).
- [x] F3, F6, F9: phần trùng với việc bạn đã làm thì bỏ qua, chỉ gộp phần mới (mục 5) — theo yêu cầu của bạn 2026-12-06.
- [ ] F1: có dùng Gemini (gửi dữ liệu bài giảng lên Google) hay chỉ dùng Qwen cục bộ?
- [ ] Có nhờ Duyên đẩy repo có lịch sử lên GitHub không (R5)?

## 9. Danh sách bạn cần tự kiểm tra bằng tay (sau khi xong các đợt)

> Mình đã chạy hết phần tự động cho đợt 0–5 (2026-12-06): backend **757 passed, 3 skipped**; `tsc` 0 lỗi; `eslint` 0 lỗi (7 cảnh báo cũ); ai-service phần đã đụng **173 passed, 2 xfailed**. Mọi thứ dưới đây là phần **máy không thử được** (giao diện, realtime, hai người dùng cùng lúc, dữ liệu thật). Đánh `[x]` khi thử xong; ghi lỗi ngay bên cạnh dòng đó.
> Đợt 6 (F5/F8/F6 còn lại) và đợt 7 (nếu làm) sẽ được **thêm vào cuối mục này** khi xong.

### 9.0 Chuẩn bị (làm một lần trước khi thử)

- [ ] **Build và chạy lại cả ba dịch vụ** (các dịch vụ đang chạy vẫn là code cũ): `cd frontend; npm run build`, rồi `deploy/start-all.ps1` (hoặc dừng và chạy lại Flask, ai-service, `next start`). Build báo lỗi ở đâu thì ghi lại ngay, vì `tsc` chỉ kiểm kiểu chứ không kiểm toàn bộ build.
- [ ] **Hai trình duyệt khác nhau** (hoặc một cửa sổ ẩn danh): một đăng nhập **giảng viên**, một đăng nhập **sinh viên** đã vào cùng một lớp. Dùng `http://localhost:4000`, không dùng `127.0.0.1`.
- [ ] **Migration trên Neon:** 012–018 đã có. **019 và 020 chưa áp**; mình sẽ không áp khi chưa hỏi bạn. Làm các mục thử theo thứ tự "chưa áp" trước (xem ghi chú từng mục), sau đó nếu muốn dùng đủ thì báo mình áp 019/020.
- [ ] Muốn thử Gemini (gợi ý AI, từ khóa) thì phải đặt `GEMINI_*` trong `backend/.env` và cài `google-genai` (hiện chưa cài, 3 test bị bỏ qua vì thế). Không có thì chỉ cần xem trang báo gì (mục 9.2).
- [ ] Mở thêm một cửa sổ DevTools (F12, tab Console và Network) khi thử; có lỗi đỏ nào thì chụp lại.

### 9.1 Đợt 0 — nền (migration, tài liệu)

- [ ] Backend và ai-service khởi động không báo lỗi (nhất là `import` mới của đợt 1: `core.llm_adapter`, `google-genai` không bắt buộc).
- [ ] Đăng nhập, mở lớp, mở một buổi học như bình thường: không có gì thay đổi so với trước khi gộp.
- [ ] (Chỉ khi bạn cho áp) `019` chạy trên Neon không lỗi; sau đó `/learning/...` vẫn trả dữ liệu.

### 9.2 Đợt 1 + 2 — Học tập AI (sinh viên) và điểm khó hiểu (giảng viên)

- [ ] **Sinh viên** → `/sinhvien/keywords`: trang mở được, có tìm kiếm, phân trang, thẻ trạng thái xử lý (đang xử lý / xong), **sổ tay bài giảng** và **sổ từ vựng** mở được; thêm một từ vào sổ rồi tải lại trang vẫn còn.
- [ ] Bình chọn từ khóa (khi giảng viên mở bình chọn): sinh viên bình chọn được, bị mời ra khỏi buổi thì bình chọn bị từ chối.
- [ ] Giảng viên **tải một PDF/PPTX bài giảng lên lớp**: sau ít phút, sinh viên thấy từ khóa chuyên ngành từ file đó (nếu worker chạy). Nếu không thấy: ghi lại, kiểm tra nhật ký Flask.
- [ ] **Giảng viên** → `/giangvien/summary`: bản đồ nhiệt của bạn **vẫn còn** và có liên kết sang `/giangvien/summary/confusion`.
- [ ] `/giangvien/summary/confusion`: thấy danh sách câu hỏi theo chủ đề, bộ lọc lớp/buổi, và phần gợi ý AI. **Khi chưa cấu hình Gemini** trang phải báo lỗi gọn (không trắng trang).
- [ ] Từ trang điểm khó hiểu bấm sang Q&A: mở `/giangvien/qna?status=…&topic=…` và danh sách **được lọc đúng** (đợt 4).
- [ ] Không thấy `/keywords` cũ gọi lỗi 404 trong tab Network (mình đã gỡ route cũ).

### 9.3 Đợt 3 — Hồ sơ, Cài đặt, ngôn ngữ (cả hai vai trò)

- [ ] **Header → Hồ sơ cá nhân** (giảng viên và sinh viên): hộp thoại mở, sửa họ tên và ảnh → Lưu → tải lại trang vẫn giữ; mã giảng viên/mã sinh viên hiển thị đúng.
- [ ] Email liên hệ, ngày sinh, giới tính: **khi 020 chưa áp** phải hiện thông báo "sẽ mở khi cơ sở dữ liệu được cập nhật" (không lỗi 500). Sau khi áp 020: lưu được và còn sau khi tải lại.
- [ ] **Header → Cài đặt:** đổi ngôn ngữ Việt/Anh, sáng/tối, tắt/bật thông báo, âm thanh; tắt thông báo thì chuông biến mất; đăng nhập trên trình duyệt khác thì ngôn ngữ **giữ theo tài khoản**.
- [ ] Nút **VI/EN** ở header: bấm đổi toàn bộ chữ (kể cả phòng học sinh viên, thông báo nổi, báo lỗi tham gia lớp). Thử nhập **sai mã lớp** rồi đổi ngôn ngữ: thông báo lỗi đổi theo.
- [ ] **Đổi mật khẩu** trong Cài đặt: nhập sai mật khẩu hiện tại bị từ chối; mật khẩu mới yếu bị từ chối; đổi đúng thì đăng nhập lại bằng mật khẩu mới được. (**Nhớ đổi lại** nếu dùng tài khoản test chung.)
- [ ] **Quên mật khẩu** vẫn dùng mã 6 chữ số gửi qua email như trước (mình không lấy bản "chọn 1 trong 4 số" của Duyên).
- [ ] Phòng sinh viên: giảng viên **mời sinh viên ra** thì sinh viên vẫn bị đẩy ra (kiểm tra mình giữ đúng `aiWebSocket`).
- [ ] `/giangvien/profile`, `/sinhvien/profile`, `/giangvien/settings`, `/sinhvien/settings` mở được (không 404, không trắng).

### 9.4 Đợt 4 — Hỏi đáp, chatbot, trang phản hồi

- [ ] **Sinh viên có phản hồi từ giảng viên:** `/sinhvien` hiện thẻ "Phản hồi"; bấm vào mở `/sinhvien/chat` ở tab **"Đã phản hồi"** đúng lớp. `/sinhvien/responses` liệt kê đủ phản hồi. Chuông thông báo: bấm thông báo phản hồi nhảy đúng chỗ.
- [ ] **`/chatbot`** mở được ở **cả hai** vai trò (giảng viên có khung sidebar, sinh viên có nút "Về trang chủ"); bong bóng chat nổi **ẩn** ở trang này, **hiện** ở trang khác; nút "mở rộng" trong khung popup chuyển sang `/chatbot`.
- [ ] Chatbot theo lớp (`StudentCourseChat`): gửi câu hỏi, tắt mạng rồi gửi → báo lỗi gửi; đổi VI/EN lúc đang báo lỗi → thông báo đổi theo ngôn ngữ. Bong bóng chatbot vẫn **tròn** (sửa riêng của bạn còn nguyên), chế độ tối đọc được.
- [ ] **Giảng viên `/giangvien/qna`:** bấm 3 thẻ số liệu (tất cả / chờ trả lời / đã trả lời, ClassBot) → danh sách lọc đúng; lọc theo lớp/buổi; trả lời một câu hỏi; trả lời một phiếu ClassBot (`/chatbot/inbox`) và xem sinh viên nhận được.
- [ ] Nút **Dịch** ở ô trả lời của giảng viên (xem thêm 9.5 mục dịch).

### 9.5 Đợt 5 — Phòng học trực tiếp (cần hai trình duyệt)

- [ ] **Thu nhỏ phòng sinh viên:** sinh viên vào phòng đang LIVE → "Thu nhỏ phòng học" → sang `/sinhvien/my-class` (hoặc trang khác): cửa sổ nhỏ vẫn chạy phụ đề và slide, kéo thả được. Bấm mở lại → về phòng đầy đủ **không bị vào hai lần**. Đóng cửa sổ nhỏ: hỏi xác nhận, và bên giảng viên sinh viên chuyển sang "đã rời".
- [ ] **Giảng viên vẫn thu nhỏ được** như trước (sang trang khác, mic STT vẫn hoạt động; biểu tượng mic chỉ hiện với giảng viên).
- [ ] **Đóng slide:** giảng viên chiếu một PDF → bấm X "Đóng slide" → cả hai phía về màn hình chờ; đợi >30 giây slide **không tự chiếu lại**; chọn "Trình chiếu" file khác thì hiện bình thường. Sinh viên (không phải giảng viên) **không** thấy nút này. Thử cả khi giảng viên đang chia sẻ màn hình (nút phải ẩn).
- [ ] **Kết thúc buổi:** giảng viên bấm Kết thúc → sinh viên (đang xem **và** đang thu nhỏ) thấy "Buổi học đã kết thúc" và nút "Mở Hỏi đáp buổi học" mở đúng buổi/lớp.
- [ ] **Mời ra khỏi buổi:** sinh viên thấy màn hình "bị mời ra" kèm lý do; sinh viên bị mời ra **không vào lại được** (kể cả bằng cách tải lại trang).
- [ ] **Dịch trong phòng:** sinh viên gõ câu hỏi tiếng Việt → "Dịch Việt → Anh" thay nội dung bằng bản tiếng Anh, "Dùng bản tiếng Việt" khôi phục; dịch xong vẫn gửi được. Giảng viên: chọn chiều dịch ở ô trả lời nhóm, "Khôi phục bản gốc". Tắt ai-service rồi bấm dịch: báo lỗi và **giữ nguyên nội dung đã nhập**.
- [ ] **Không bị hỏng so với trước:** bút vẽ trên slide (giảng viên vẽ, sinh viên thấy), chia sẻ màn hình, bình chọn nhanh, phụ đề EN/VI, STT của Tân, đẩy slide đổi trang.
- [ ] **Mở ghi nhận:** bút **chưa vẽ được** lên màn hình chia sẻ (không phải lỗi; xem mục 8 quyết định).

### 9.7 Đợt 6 — Quản lý lớp, điều hướng di động, lỗi trùng lịch

- [ ] **Giảng viên → Lớp học → mở chi tiết một lớp:** nút sao chép **mã lớp** và **liên kết tham gia** hoạt động (dán ra nơi khác kiểm tra), có thông báo "Đã sao chép…". Thử trên http thường (không phải https/localhost): thông báo lỗi sao chép hiện đúng.
- [ ] **Sinh viên dán liên kết tham gia** (hoặc mã) ở nút "Tham gia lớp": liên kết dạng `…/sinhvien?join=MÃ` vào đúng lớp; dán linh tinh báo "Mã lớp không hợp lệ".
- [ ] **Sửa lớp:** xóa một buổi học đã có (hỏi xác nhận → Lưu → buổi đó không còn/chuyển "đã hủy"); tích "Hiện buổi đã hủy" thì thấy lại; buổi đã diễn ra/đang diễn ra không bị xóa/đổi giờ được; buổi mới thêm bấm thùng rác thì bỏ ngay.
- [ ] **Trùng lịch:** tạo hoặc sửa lớp để trùng giờ với lớp khác của cùng giảng viên → thông báo đúng tiếng Việt, đổi sang tiếng Anh thì thông báo tiếng Anh ("Overlaps with class …").
- [ ] **Menu "Thêm lớp"** (trang Lớp học): bấm ra ngoài hoặc Esc thì đóng.
- [ ] **Điện thoại (DevTools hoặc máy thật):** thanh dưới của **sinh viên** và **giảng viên** màu navy, nút "Thêm" mở danh sách còn lại, chọn một mục thì đóng; Esc đóng và trả focus; mục hiện tại sáng lên. Giảng viên không còn nút 3 gạch mở sidebar (đã thay bằng "Thêm"); thử mọi trang giảng viên vẫn vào được từ "Thêm".
- [ ] Sinh viên: nút **Cài đặt** trong menu mở đúng hộp Cài đặt chung (đợt 3), không còn hộp "Ngôn ngữ" nhỏ cũ.
- [ ] Giao diện không vỡ sau khi đổi 11 file CSS: xem nhanh **Lịch học** (`/giangvien/schedule`, `/sinhvien/schedule`), **Lớp học của tôi** (sinh viên), **Từ khóa/Học liệu** (sinh viên), **Hỏi đáp** (sinh viên), **Học liệu** (giảng viên), **tóm tắt buổi học** (giảng viên) — ở cả máy tính và điện thoại, sáng và tối.
- [ ] Chạy `cd frontend; npm run audit:responsive` (cần server đã build, `localhost:4000`) và gửi mình kết quả nếu có cỡ màn hình nào lỗi.

### 9.6 Kiểm tra chung (sau khi thử xong các mục trên)

- [ ] Thử nhanh trên **điện thoại** (hoặc DevTools chế độ điện thoại): trang chủ sinh viên, phòng sinh viên, `/chatbot`, hộp Cài đặt không vỡ bố cục. (Giao diện di động đầy đủ của F5 nằm ở đợt 6.)
- [ ] Console trình duyệt không có lỗi đỏ lặp lại; tab Network không có yêu cầu 404/500 bất thường khi dùng các trang trên.
- [ ] Đăng xuất rồi đăng nhập lại ở cả hai vai trò: không bị kẹt ở trang trắng.
- [ ] Việc **cần bạn quyết định sau khi thử:** xóa 4 file hồ sơ cũ không còn dùng (`LecturerProfileModal`, `StudentProfileModal`, `StudentAccountPage`, `ProfileSettingsPage`); áp 019/020 lên Neon; có làm đợt "vẽ trên màn hình chia sẻ" và nhóm `SessionSummaryList`/`QuestionHeatmapDetail` không.
