# Kiểm tra STT và fine-tune — 02/12/2026

## Model đã được fine-tune chưa?

Có bằng chứng đã fine-tune `openai/whisper-large-v3-turbo` bằng LoRA, rồi merge và chuyển sang CTranslate2 `int8_float16`:

- Có adapter các vòng 1–9; SHA256 của `best_turbo_lora/adapter_model.safetensors` trùng vòng 6.
- Log ghi đã đưa vòng 6 vào thư mục model dùng trong ứng dụng lúc 04:47 ngày 02/12/2026; các vòng 7–9 bị loại vì kém hơn.
- File `model.bin` đang dùng khác bản gốc được sao lưu. Chưa có manifest mật mã liên kết trực tiếp adapter với model CT2, nên xác nhận nguồn gốc dựa trên cả log, thời điểm file và hash adapter.
- LoRA: rank 32, alpha 64, dropout 0.05; decoder và 4 tầng encoder cuối. Cấu hình cũ dùng 2.667 mẫu/vòng.

## Cách hiểu tỷ lệ

WER = (số từ thay sai + từ bị thiếu + từ thêm sai) / số từ trong bản chép chuẩn. Càng thấp càng tốt. Không gọi `100 − WER` là tỷ lệ câu đúng hoặc tỷ lệ thành công.

Phép đo này chuyển chữ thường, bỏ dấu câu và tách token theo khoảng trắng; tiếng Việt theo đơn vị này thường gần âm tiết. Vì vậy chỉ so các lần chạy với cùng cách chuẩn hóa.

Nguồn định nghĩa: [Hugging Face — Evaluation metrics for ASR](https://huggingface.co/learn/audio-course/en/chapter5/evaluation), [Google — Measure and improve accuracy](https://docs.cloud.google.com/speech-to-text/docs/v1/measure-accuracy).

## Đo lại model gốc và model đã fine-tune

Cùng mã nguồn trước sửa, cùng 175 mẫu cache, cùng GPU RTX 3050; dùng chế độ tự nhận ngôn ngữ, beam 1. Đây là phép đo nguyên câu, chưa mô phỏng toàn bộ mic/WebSocket/dịch.

| Nhóm | Số mẫu | Model gốc WER | Model vòng 6 WER |
|---|---:|---:|---:|
| Tiếng Việt người thật | 55 | 25,143% | 18,559% |
| Tiếng Anh LibriSpeech | 45 | 3,837% | 4,515% |
| Câu học thuật tổng hợp VI/EN | 55 | 20,810% | 13,198% |
| Tổng có lời nói | 155 | 19,519% | 13,967% |

Tổng số token chuẩn: 4.611. Fine-tune giảm 5,552 điểm phần trăm WER, tương đương giảm khoảng 28,44% lỗi tương đối. Tiếng Anh có suy giảm nhẹ; không kết luận mọi ngôn ngữ đều tốt hơn.

Có thêm 20 mẫu nhiễu tổng hợp: không có chữ được giữ lại ở cả hai model. Quan sát 0/20 không chứng minh không bao giờ có ảo giác trong phòng thật.

Số liệu cũ 20,21% → 16,22% dùng phiên bản pipeline cũ; không trộn với lần đo lại trên đây.

## Thử nghiệm code và phần giữ lại

- Sửa điểm tin cậy của decoder CT2 theo đúng cách tính của faster-whisper; điểm cực thấp không bị chia lần nữa thành điểm cao.
- Giữ câu giảng có `publisher-subscriber` hoặc `subscribe to the observable`, vẫn chặn các câu mời đăng ký kênh.
- Giới hạn tác vụ dịch đang chờ; chờ khóa bằng async trước khi chiếm thread; giữ thứ tự bản dịch và để thread phục vụ STT.
- Giữ ngôn ngữ của mỗi đoạn tại lúc xếp hàng, tránh đổi ngôn ngữ mới tác động các đoạn cũ đang chờ.
- Bỏ qua JSON điều khiển sai kiểu và giới hạn gói PCM trước khi giải mã.
- Khi tắt mic hoặc rời trang, gửi phần PCM còn lại trước tín hiệu kết thúc và đóng socket; chặn phiên khởi tạo mic cũ bật lại sau khi đã dừng.
- Gộp vòng lặp cắt bản ghi của CLI và mic sinh viên vào `iter_utterances`; bỏ wrapper giải mã trùng và demo YouTube cũ không có xác thực. Giữ nhánh CPU, giải mã chuẩn và nạp model dự phòng vì vẫn có đường gọi hợp lệ.

Thử thay mặc định cắt câu sang 400 ms: trên cùng 12 file học thuật, WER luồng cắt đoạn tăng từ 21,019% lên 22,611%. Thay đổi đó đã bị loại; giữ thời gian cắt mặc định cũ và sửa tài liệu cho đúng. Không gán cải thiện độ chính xác cho một thử nghiệm có WER tăng.

## Giới hạn và mục tiêu kiểm chứng

- Bộ 175 mẫu đã được dùng nhiều lần để chọn checkpoint: đây là validation, không phải bộ test cuối hoàn toàn độc lập.
- Tiếng Anh là đọc văn bản LibriSpeech; 55 câu học thuật là giọng tổng hợp. Chưa thay cho giảng viên thật, giọng miền Trung, mic xa và lớp đông.
- Pipeline cũ không lưu đầy đủ ID/speaker cho train và validation tiếng Việt; chưa chứng minh được tách người nói.
- Bộ test tiếng Việt mới không có speaker ID; 40 mẫu tiếng Anh đến từ 3 speaker. Bootstrap theo clip vì vậy đánh giá thấp mức tương quan giữa clip, khoảng tin cậy chỉ tham khảo.
- Độ trễ inference loại trừ chờ cắt câu, truyền mạng, thu mic và dịch. Không dùng nó làm độ trễ phụ đề từ đầu đến cuối.
- STT dùng một slot bất đồng bộ chung trước thread pool và bản dịch có một slot chung để model không chiếm nhiều thread khi chờ khóa. Hàng đợi âm thanh vẫn giới hạn theo từng WebSocket; tổng số kết nối/tác vụ đang chờ chưa có giới hạn cứng. Chưa xác nhận chịu tải nhiều giảng viên đồng thời.

Mục tiêu đề xuất cho dự án, không phải chứng nhận chung: đo riêng tiếng Việt/Anh/thuật ngữ, WER không tăng so với model đang dùng trên bộ test mới; không tăng chữ ảo trên nhiễu; không mất câu cuối khi tắt mic; đo p95 từ hết lời nói đến phụ đề trên giảng viên và thiết bị thực tế. Chỉ chọn model mới khi qua tiêu chí đã chốt trước khi đánh giá.

## Dữ liệu và cách chạy lại

Artifact nằm tại `D:\DemoMidTerm-master\stt_finetune_workspace\audit_20261202`:

- `provenance.json`: bằng chứng checkpoint, hash, giới hạn nguồn gốc.
- `environment.json`: phiên bản thư viện.
- `before_original.json`, `before_finetuned.json`: kết quả từng mẫu và thống kê.
- `after_finetuned.json`: thử nghiệm sửa code kèm cấu hình cắt 400 ms đã bị loại.
- `benchmark_audit.py`: chạy offline từ model và cache sẵn có, không huấn luyện.

```powershell
D:\DemoMidTerm-master\.venv\Scripts\python.exe `
  D:\DemoMidTerm-master\stt_finetune_workspace\audit_20261202\benchmark_audit.py `
  --source D:\DemoMidTerm-master\DemoMidTerm-master\ai-service `
  --model D:\DemoMidTerm-master\DemoMidTerm-master\ai-service\trained_models\stt\whisper-large-v3-turbo-ct2 `
  --out D:\DemoMidTerm-master\stt_finetune_workspace\audit_20261202\rerun.json `
  --segment-subset
```

## Vòng fine-tune bổ sung ngày 02/12/2026

Đã huấn luyện một candidate riêng, tiếp tục từ best LoRA vòng 6, không ghi đè checkpoint gốc:

- 632 mẫu: 200 Việt người thật, 200 Anh người thật, 100 câu học thuật Việt tổng hợp, 100 Anh tổng hợp, 32 nhiễu.
- LR `1e-5`, 1 epoch, batch 2, tích lũy gradient 8; giữ toàn bộ nhãn, loại mẫu vượt giới hạn token thay vì gắn nhãn bị cắt cho âm thanh đầy đủ.
- 316 batch, 39 lần optimizer cập nhật trên 40 lần dự kiến; 1 lần GradScaler bỏ qua cập nhật do overflow, không có batch loss vô hạn/NaN. Loss trung bình `0.249878`; đây là loss train, không phải độ chính xác test.
- Thời gian train khoảng 4,41 phút; VRAM PyTorch cấp phát cao nhất khoảng 2.115 MiB. Đã merge và xuất candidate CT2 `int8_float16`.
- Không trùng transcript chuẩn hóa hoặc hash PCM giữa train mới, validation cũ và test mới; không trùng speaker có ID giữa train mới/test mới. VLSP thiếu speaker ID nên kiểm tra này chưa chứng minh độc lập người nói cho tiếng Việt.

Bộ test mới cố định trước khi train và trước khi xem dự đoán: 40 Việt VLSP ở hai vùng dòng 30.000/35.000, 20 LibriSpeech test-clean, 20 test-other và 20 nhiễu, tổng khoảng 11,22 phút. API ViMD test/first-rows đều vượt giới hạn quét Parquet 300 MB; đã thay nguồn trước khi chốt bộ test. Các vùng VLSP xa offset train cũ trong log nhưng thiếu ID lịch sử đầy đủ nên chưa chứng minh tách tuyệt đối khỏi mọi vòng trước. 40 đoạn tiếng Anh mới chỉ bao phủ 3 speaker; bộ test chưa thay thế kiểm thử trực tiếp trong lớp học.

Tiêu chí chọn đã đặt trước: WER người thật mới giảm; mỗi ngôn ngữ không tăng quá 0,5 điểm phần trăm; chữ trên nhiễu không tăng; WER validation cũ không tăng quá 0,5 điểm; WER 12 mẫu cắt đoạn không tăng quá 1 điểm.

### Kết quả đối chiếu cùng bộ dữ liệu

| Tập đo | Model đang dùng | Candidate vòng 10 | Nhận xét |
|---|---:|---:|---|
| Test mới tổng (80 câu người thật, 2.082 từ) | **13,785%** | 17,003% | Candidate xấu hơn 3,218 điểm phần trăm |
| Tiếng Việt VLSP (40 câu, 1.199 từ) | 22,018% | 27,773% | Candidate xấu hơn 5,755 điểm |
| Tiếng Anh LibriSpeech (40 câu, 883 từ) | 2,605% | 2,378% | Candidate tốt hơn 0,227 điểm; chỉ 3 speaker |
| Chữ giữ lại trên nhiễu tổng hợp | 0/20 | 0/20 | Tập nhỏ, không đại diện nhiễu lớp thật |
| Validation cũ tổng (155 câu) | 13,988% | 14,205% | Candidate xấu hơn 0,217 điểm, vẫn trong ngưỡng cũ 0,5 |
| Pipeline cắt đoạn trên 12 mẫu học thuật | 21,338% | 20,064% | Candidate tốt hơn 1,274 điểm trên mẫu nhỏ này |

Bootstrap ghép cặp 5.000 lần theo clip ước tính thay đổi WER (baseline trừ candidate) là `-3,218` điểm; khoảng phần vị 95% `[-10,726; +0,589]` có chứa 0. Không có bằng chứng candidate cải thiện độ chính xác; test mới và từng ngôn ngữ không đạt cổng chọn. **Loại candidate và giữ nguyên model đang triển khai** (SHA256 model production vẫn `82f796087d1c129d6141e1faa1cf2ab4f4d81b3079adc3b718bb56be03c3cec5`). Candidate CT2 riêng có SHA256 `7ddd9918f747606892894b42c7acbf495838ccdeca78ef04597f94bbce5ea654`; không đưa vào sản phẩm.

Các artifact bổ sung:

- `fresh_holdout/manifest.json`, `samples.pkl`, `build_fresh_cached.py`: bộ test đã cố định và cách lấy dữ liệu.
- `round10_candidate/train_candidate.py`, `train_manifest.json`, `training_result.json`, `dataset_overlap_audit.json`: cấu hình, nguồn mẫu, hash và kết quả train.
- ~~`round10_candidate/lora/`, `ct2/`: adapter và model candidate, tách khỏi production.~~ Đã xoá ngày 12/12/2026 vì candidate bị loại; SHA256 candidate ở trên và các file JSON kết quả vẫn giữ để đối chiếu. Cùng ngày xoá adapter vòng 1–5, 7–9, `hf_cache` và `academic_audio_cache`; còn giữ `checkpoints/round_06_lora`, `best_turbo_lora`, `heldout_benchmark_v1.pkl`, `coordinator_state.json`, script train và `fresh_holdout`.
- `round10_candidate/evaluate_pair.py`, `comparison.json`, `baseline_fresh.json`, `candidate_fresh.json`, `baseline_old.json`, `candidate_old.json`: kết quả ghép cặp chi tiết. Lệnh so sánh xác nhận hash model production trước khi đo; không thay model production.

## Chạy lại production trên holdout mới với pipeline hiện tại

Ngày 02/12/2026, chạy lại model production trên đúng 100 mẫu của `round11_candidate/fresh_holdout/samples.pkl` với phiên bản source STT hiện tại. Đây là cùng bộ dữ liệu đã khóa trước khi fine-tune vòng 11; kết quả không được dùng để chọn checkpoint. Kết quả khác phép đo cũ ở trên vì source pipeline đã thay đổi; không coi chênh lệch này là so sánh trước/sau model.

| Tập đo | Số mẫu | WER | CER |
|---|---:|---:|---:|
| Tiếng nói tổng | 80 | 7,842% | 3,640% |
| Tiếng Việt VLSP distant | 40 | 14,678% | 8,132% |
| Tiếng Anh test-clean + test-other | 40 | 2,402% | 0,825% |
| Nhiễu tổng hợp có chữ giữ lại | 0/20 | — | — |

Ở lần chạy lại gần nhất trên RTX 3050 Laptop GPU, độ trễ nhận dạng nguyên câu p50 580,77 ms, p95 781,35 ms, trung bình 598,30 ms; real-time factor 0,0941. Một lần lặp khác có p95 2.983 ms, cho thấy độ trễ biến động theo lần chạy/tải máy; đây không phải SLA. Các phép đo không gồm thời gian chờ cắt câu, mạng, trình duyệt và dịch. Bộ test chỉ có 3 speaker tiếng Anh, VLSP thiếu speaker ID, và không có giọng giảng viên thu trong phòng học. Kết quả này không phải tỷ lệ câu đúng và chưa đủ để cam kết độ chính xác ngoài môi trường test.

Artifact chạy lại đầy đủ: `round11_candidate/current_pipeline_segmented.json`. Model SHA256 vẫn `82f796087d1c129d6141e1faa1cf2ab4f4d81b3079adc3b718bb56be03c3cec5`; benchmark SHA256 `6994d87fc023dba00e37272db4e53451f25e06b98c342f009e5c498b200a6b92`. Artifact ghi source hash từng file để tái lập.

### Thử cắt câu trên 12 mẫu trong holdout mới

Benchmark `--segment-subset` chọn 6 mẫu tiếng Việt và 6 mẫu tiếng Anh phân bố đều theo tập speech hiện có (không giả định holdout phải có miền học thuật). Cùng 12 mẫu đó, xử lý nguyên câu đạt WER 8,097%; pipeline cắt câu đạt WER 10,121%. Riêng tiếng Việt, WER lần lượt là 17,544% và 14,912%; tiếng Anh là 0,000% và 6,015%. Trên 12 mẫu, cắt câu tốt hơn cho Việt nhưng kém hơn cho Anh; mẫu nhỏ không đủ để đổi cấu hình mặc định hoặc kết luận chung. Thời gian xử lý cắt câu p95 2.945 ms, chưa gồm chờ ngắt câu, mạng, dịch và trình duyệt. Artifact: `round11_candidate/current_pipeline_segmented.json`.

## Kiểm chứng code

- 152 test STT/WebSocket/phân quyền pass với `AI_AUTH_MODE=enforce`; model nặng được thay trong unit test, nhận dạng GPU được đo riêng qua benchmark. Có regression test xác nhận phòng khác chờ STT mà không chiếm thêm thread executor. Báo cáo JUnit trước đó: `stt_regression_tests_final.xml`.
- 93 test live-translate ở chế độ auth off đã pass; sau đó kiểm tra lại 28 test segmenter/rooms khi khôi phục thời gian cắt mặc định.
- 7 test lifecycle PCM frontend pass; TypeScript và eslint các file liên quan pass.
- Lần chạy rộng ai-service không nạp model nặng: 449 pass, 2 xfail, 2 test API dịch thất bại vì NLLB không được nạp. Không coi đây là toàn bộ suite đã xanh hoặc xác nhận chất lượng dịch thật.
- Sau thay đổi theo dõi queue/STT phía dưới, chạy lại toàn suite bằng `.venv` gốc ngày 02/12/2026: **453 passed, 2 xfailed**, 12m43s. Hai xfail là kiểm thử đã khai báo expected-failure; suite dùng môi trường cục bộ và không chứng minh chạy nhiều giờ hoặc chất lượng dịch với model ngoài.

## Theo dõi queue realtime khi quá tải

Queue audio vẫn giữ giới hạn 20 câu và chính sách bỏ câu cũ nhất khi đầy để giữ phụ đề mới. Mỗi lần bỏ hiện được ghi vào `live_translate.audio_queue_dropped_total` tại endpoint `/api/v1/metrics`; log cảnh báo tổng hợp được giới hạn tần suất tối đa một lần mỗi 30 giây. Snapshot còn có số phòng/kết nối đang hoạt động, số lượt STT, số kết quả được giữ sau bộ lọc và p50/p95/p99 độ trễ STT trong tối đa 1.000 lượt gần nhất. Các số này theo process, reset khi khởi động lại; endpoint cần đăng nhập và không ghi session ID vào metric.

Việc thêm metric làm quá tải nhìn thấy được, không loại bỏ hiện tượng mất đoạn khi tải vượt khả năng xử lý. Chưa chạy soak test nhiều giờ hoặc kiểm thử nhiều phòng trên hệ thống đang triển khai; cần đo trend queue drops, RAM/VRAM và độ trễ đầu-cuối trước khi cam kết vận hành liên tục.
