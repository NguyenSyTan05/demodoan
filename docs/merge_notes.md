# Ghi chú so sánh ba nguồn (phục vụ `KE_HOACH_MERGE.md`)

Cập nhật: 2026-11-30. Mốc sửa file mới nhất mỗi nguồn (thư mục không có git nên dùng mtime):

| Nguồn | Mới nhất | Ghi chú |
|---|---|---|
| `DemoMidTerm-diem` | 2026-11-30 12:43 | Mới nhất. Có WS auth Q&A/phòng, summary, roster, session_expiry, deploy/vps. Không có `backend/migrations/` |
| `DemoMidTerm-tanDepZai` | 2026-11-30 12:26 | Lệch `diem` ~30 file. Có CI, gitleaks, batcher, README_STT, báo cáo. Không có test/migrations |
| `DemoMidTerm-myduyen` | 2026-11-30 02:12 | Cũ nhất. Có migration 001–007, 009 và nhiều test backend (~3500 dòng). Thiếu 008 |

## Quy tắc chọn khi một file có ở nhiều nguồn
- **Frontend và ai-service (mới)**: ưu tiên `diem`, đối chiếu `tanDepZai` cho các file hai bên khác nhau (`admin/account.tsx`, `lib/ai.ts`, `useStudentSession.ts`, `ClassRosterManager.tsx`, `api.js`, `app.py`, `audit_service.py`).
- **Migration và test backend**: lấy từ `myduyen`, chạy lại với code đã gộp.
- **Không đè** các file STT, `question-authors`, `deploy/`, `docs/KE_HOACH*.md`, `CLAUDE.md` của finalDemo.

## Baseline trước khi gộp (nhánh `merge-team`, 2026-11-30)
- Backend: `python -m pytest tests` → 348 passed.
- Frontend: `npm run build` → build thành công.
- ai-service: chạy bằng Python hệ thống 3.11 (`.venv` của `ai-service` đang trống, thiếu numpy/torch) — xem kết quả ở `KE_HOACH_MERGE.md` Đợt 0.
