# Kế hoạch: lấy module STT và mô hình fine-tune của Tân

Nguồn: nhánh `origin/tanDepZai` (tip `ba0bc55`). Trạng thái: **chỉ là kế hoạch, chưa làm gì vào code.**

## 1. Hai việc tách riêng

### A. Module STT (code)
Lấy từ `tanDepZai` bằng `git checkout origin/tanDepZai -- <file>` (không merge nhánh):

| Nhóm | File |
|---|---|
| ai-service STT | `modules/live_translate/*` (router, rooms, segmenter, speech_engine, text_filters, audio_utils, tools/ai_service.py và 5 file test; xóa `live_translate/ai_service.py` cũ, `tools/test_youtube.py`), `stt_main.py`, `main.py` (metric STT), `core/ai.py` (đường import mới), `.env.example`, `README.md` |
| Trình duyệt | `frontend/public/pcm-processor.js` (lọc Butterworth, flush), `frontend/scripts/pcm-lifecycle.test.mjs`, `app/room/page.tsx`, `app/room/LiveClassroomView.tsx`, `page/sinhvien/StudentMaterials.tsx` (ràng buộc mic) |
| Triển khai | `deploy/start-all.ps1` (chọn venv CUDA) |
| Tài liệu | `docs/STT_DANH_GIA_2026-12-02.md` |

**Không lấy:** `backend/request_limits.py` (tắt giới hạn tần suất), xóa 16 file frontend (tóm tắt bài học…), `core/pg_stores.py` và `lifespan.py` (không thuộc STT), việc xóa test `test_student_cannot_delete_someone_elses_question` (giữ test).

**Sửa khi lấy:** dòng log `STT [...] <nội dung>` ở mức INFO chuyển nội dung xuống DEBUG (riêng tư).

**Kiểm tra sau khi lấy:** `pytest` cho `live_translate`, `test_core_auth`, `test_route_auth_coverage`; sau đó chạy toàn bộ ai-service (khoảng 20 phút, chạy một tiến trình); `tsc`, `eslint`, `node scripts/pcm-lifecycle.test.mjs`, `npm run build`, `npm run check:i18n`; thử mic thật (giảng viên và mic sinh viên) sau khi khởi động lại dịch vụ.

Rủi ro: `room/page.tsx` của Tân được viết trên nền `Hoan_branch` nên cầu nối RoomHost vẫn còn (đã kiểm tra `postToHost`, `isEmbeddedRoom`), nhưng phải thử lại thu nhỏ phòng học sau khi lấy.

### B. Mô hình fine-tune (trọng số)
Phát hiện quan trọng khi rà nhánh:

1. Mô hình **đang dùng thật** của Tân là vòng 6 (SHA256 `82f79608...cec5`, WER tổng 19,5% → 14,0%). File `model.bin` của nó **không được commit**: thư mục `whisper-large-v3-turbo-ct2` trong nhánh chỉ có cấu hình và token.
2. File duy nhất có trong nhánh là **vòng 10 (candidate), 814 MB, Git LFS**. Chính báo cáo của Tân đã **loại** candidate này: WER test mới 13,785% (model đang dùng) so với 17,003% (candidate); tiếng Việt kém hơn 5,8 điểm.
3. Adapter LoRA vòng 6 (`stt_finetune_workspace/checkpoints/best_turbo_lora/adapter_model.safetensors`, 28,8 MB) **có trên máy chủ LFS**: mình đã thử tải, đúng kích thước và mã hash.

**Cập nhật 03/12 (sau commit `b4493ff` của Tân):** `whisper-large-v3-turbo-ct2/model.bin` đã được commit qua LFS, mã trỏ `sha256:82f79608...cec5`, 814.054.531 byte, **trùng đúng SHA256 của mô hình production trong báo cáo**. Vậy cách B1 đã giải quyết xong; chỉ còn việc tải về (`git lfs fetch --include=...`), kiểm hash sau khi tải, rồi để ngoài Git.

=> Không nên dùng `model.bin` vòng 10. Hai cách có được mô hình vòng 6:

| Cách | Việc làm | Ưu | Nhược |
|---|---|---|---|
| **B1. Xin file từ Tân (khuyên dùng)** | Tân gửi thư mục `whisper-large-v3-turbo-ct2` (model.bin khoảng 800 MB) qua Drive; kiểm SHA256 `82f79608...cec5` | Đúng bản đã đo, không phải dựng lại | Phụ thuộc Tân |
| **B2. Tự dựng từ LoRA** | Tải adapter vòng 6 từ LFS, tải `openai/whisper-large-v3-turbo` (khoảng 1,6 GB từ Hugging Face), gộp LoRA, đổi sang CT2 `int8_float16` bằng `ct2-transformers-converter`, rồi đo lại | Không cần chờ | Cần thư viện `peft`, `transformers`, `ctranslate2` (chưa kiểm tra máy có chưa); kết quả **không trùng hash** nên phải đo lại để chắc chắn tương đương |

Triển khai mô hình (dù B1 hay B2):
- Để trong `ai-service/trained_models/stt/whisper-large-v3-turbo-ct2/`, **ngoài Git**; thêm `ai-service/trained_models/` vào `.gitignore` của nhánh mình.
- Trỏ bằng `WHISPER_MODEL_PATH` trong `ai-service/.env` (không commit). Máy không có mô hình tự dùng `large-v3-turbo` gốc.
- Đo lại bằng `stt_finetune_workspace/audit_20261202/benchmark_audit.py` trên holdout đã khóa, so với model gốc, trước khi bật làm mặc định.
- Lưu ý đã biết: tiếng Anh kém đi nhẹ (3,8% → 4,5% ở lần đo đầu); bộ đo là giọng tổng hợp và LibriSpeech, chưa có giọng giảng viên thật.

### C. Không đưa vào repo
`stt_finetune_workspace/` (1.130 file: audio, hf_cache, checkpoints, bản sao mã), cả hai file LFS, `.bin`. Nếu cần giữ tài liệu: chỉ `audit_20261202/README.md` và các `manifest.json`.

## 2. Thứ tự làm đề xuất
1. Lấy module STT (A), sửa log, chạy test ngắn rồi test đầy đủ.
2. Commit riêng một commit "STT của Tân".
3. Có mô hình (B1 hoặc B2), đặt `WHISPER_MODEL_PATH`, đo benchmark.
4. Khởi động lại ai-service và thử mic thật trước khi push.

## 3. Cần bạn quyết
- [ ] Mô hình: B1 (xin Tân) hay B2 (mình tự dựng từ LoRA vòng 6)?
- [ ] Nếu B2: cho phép tải khoảng 1,6 GB model gốc từ Hugging Face và cài `peft`/`transformers`/`ctranslate2` vào môi trường ai-service?
- [ ] Đồng ý không lấy `request_limits.py` (tắt rate limit) và việc xóa tính năng tóm tắt bài học?
- [ ] Có làm riêng một việc "lấy IP thật qua tunnel (CF-Connecting-IP)" để giải quyết lý do Tân tắt rate limit không?
