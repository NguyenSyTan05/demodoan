# Fine-tune STT vòng 10–14 — 12–13/12/2026 (chưa đo bo_do)

Báo cáo này ghi lại vòng huấn luyện 10 của model nhận dạng giọng nói (STT) ClassBridge. Mọi số liệu là số đo thật trên các tập ghi rõ bên dưới; không phải cam kết độ chính xác ngoài lớp học. Ngưỡng chấp nhận WER/CER/độ trễ vẫn chờ Mentor duyệt (tài liệu thiết kế C1SE.38 không thay đổi).

## 1. Mục tiêu và cách làm

- Model đang chạy: `whisper-large-v3-turbo` + LoRA **vòng 6** (r=32, decoder + 4 lớp encoder cuối), CT2 `int8_float16`, sha256 `82f796087d1c129d…`.
- Vòng 1–9 chỉ học giọng bản tin, sách nói và 582 câu "giảng đường" do máy đọc (MMS-VITS TTS); bộ chấm `heldout_benchmark_v1` cũng không có giọng lớp thật.
- Vòng 10 **train tiếp từ LoRA vòng 6** (không train lại từ đầu), lần đầu có giọng lớp thật, các nhóm dữ liệu được **trộn đều** trong lúc học.
- Script: `stt_finetune_workspace/train_round10_local.py` (dùng lại vòng lặp huấn luyện, merge, CT2 của `overnight_classroom_finetune.py`). Tốc độ học 1,75e-5 (≈ ½ vòng 6), 1 epoch, batch 2 × tích lũy 8.

## 2. Dữ liệu

| Nhóm | Nguồn | Học | Đánh giá | Giấy phép |
|---|---|---|---|---|
| Giọng lớp (nhóm tự thu, đã nghe soát lời) | `Giong_Noi_cuoi` (VI, EN, chêm EN) | 308 đoạn, 41,7 phút (lặp ×3) | 50 đoạn, 7,1 phút | dữ liệu nội bộ, không công bố |
| Tiếng Việt 3 miền | ViMD (`nguyendv02/ViMD_Dataset`) — Yên Bái, Hà Nội, Hà Tĩnh, Đà Nẵng / Huế, Kiên Giang, Tây Ninh | 4 tỉnh | 3 tỉnh | CC BY-NC-ND 4.0 |
| Tiếng Anh giọng Việt | L2-ARCTIC v5.0 — HQTV, PNV, THV, TLV | 4 người, ~33 phút | — | CC BY-NC 4.0 |
| Tiếng Anh 5 giọng khác | L2-ARCTIC v5.0 — Ả Rập, Trung, Hindi, Hàn, Tây Ban Nha | 5 người nam | 5 người nữ | CC BY-NC 4.0 |
| Tiếng Anh Mỹ | FLEURS `en_us` (`google/fleurs`) | ~10 phút | ~5 phút | CC BY 4.0 |
| Ôn lại dữ liệu cũ (~30%) | ViMD, VLSP 2020, FPT FOSD, LibriSpeech — đọc từ vị trí vòng 1–9 chưa dùng | ~1.100 câu | — | theo từng bộ |
| Câu máy đọc (TTS) | bộ 582 câu cũ | ≤10% tập học | không dùng để chấm | — |
| Mẫu nhiễu/im lặng | sinh tự động | 140 | (trong heldout_v1) | — |

Giọng công khai: 681 đoạn học (70,3 phút), 182 đoạn đánh giá (27,0 phút). ViMD và L2-ARCTIC chỉ được dùng phi thương mại; FLEURS phải ghi nguồn.

Trích dẫn: Dinh et al., *Multi-Dialect Vietnamese: Task, Dataset, Baseline Models and Challenges*, EMNLP 2024; Zhao et al., *L2-ARCTIC: A Non-native English Speech Corpus*, Interspeech 2018; Conneau et al., *FLEURS*, 2022.

## 3. Tách học / đánh giá (AC-90)

- Dev giọng lớp tách theo **khối thời gian liền**: cả bản ghi `20-34-19` và 15% cuối bản ghi `13-10-38` (từ giây 5.843).
- Kiểm tra trùng bằng hash âm thanh (PCM) và (bản ghi, mốc thời gian): **0 đoạn trùng** giữa học và đánh giá.
- 17 đoạn ViMD Hải Phòng (đã có trong vòng 2) bị loại khỏi bộ dữ liệu trước khi tách.
- Lọc nhãn: loại 1 đoạn lời dài bất thường (`38_0116`, 12,6 từ/giây); khi học bỏ câu lời > 180 token (`21_0137`) vì nhãn sẽ bị cắt.
- `bo_do` (bộ lời chuẩn đã soát): **chưa có trong lần chạy này** (thư mục không còn ở vị trí cũ) — xem mục 5.

## 4. Mốc vòng 6 (đo lại 12/12/2026, cùng code với vòng 10)

| Tập | Số câu | Số từ | WER vòng 6 |
|---|---|---|---|
| Dev giọng lớp | 50 | 1.291 | 19,3% (câu chêm EN 20,3%) |
| Dev công khai | 182 | 4.558 | 19,1% |
| — ViMD Huế / Kiên Giang / Tây Ninh | 17 / 18 / 20 | 955 / 982 / 1.033 | 31,3% / 20,5% / 18,6% |
| — FLEURS en_us | 30 | 633 | 15,6% |
| — L2-ARCTIC 5 giọng khác | 97 | 955 | 8,4% |
| heldout_benchmark_v1 | 140 | — | wer_all 13,99; vi_dialect 18,56; en_lecture 4,51; academic_cs 13,26; ảo 0% |

Độ trễ (một câu, RTX 3050 Laptop): p50 551 ms, p95 1.119 ms trên các tập dev.

Số heldout_v1 đo lại (13,99) khác số ghi ngày 02/12/2026 (16,22) với cùng model vì code xử lý trong `ai-service/modules/live_translate` đã thay đổi; chỉ so các model khi đo cùng lúc, cùng code.

## 5. Kết quả vòng 10 (chạy 12/12/2026 20:30–21:10)

Huấn luyện: 3.144 câu (giọng lớp 308 × 3, công khai 680, ôn lại 1.100, TTS 300, nhiễu 140), 21,1 phút, loss trung bình 0,6708, VRAM đỉnh 2.115 MiB. LoRA: `stt_finetune_workspace/checkpoints/round_10_lora`; CT2 ứng viên: `checkpoints/cand_ct2_round_10`. Số liệu gốc: `stt_finetune_workspace/round10/ket_qua.json`.

| Tập | Số câu / từ | WER vòng 6 | WER vòng 10 | Chênh | CI 95% của chênh |
|---|---|---|---|---|---|
| Dev giọng lớp | 50 / 1.291 | 19,29% | **17,74%** | −1,55 | [−3,55; +0,34] |
| — câu chêm EN | 39 / 1.195 | 20,25% | 18,66% | −1,59 | — |
| — tiếng Việt | 11 / 96 | 7,29% | 6,25% | −1,04 | — |
| Dev công khai | 182 / 4.558 | 19,11% | **17,99%** | −1,12 | [−4,06; +0,69] |
| — ViMD Huế | 17 / 955 | 31,31% | 27,33% | −3,98 | — |
| — ViMD Kiên Giang | 18 / 982 | 20,47% | 19,76% | −0,71 | — |
| — ViMD Tây Ninh | 20 / 1.033 | 18,59% | 19,36% | +0,77 | — |
| — FLEURS en_us | 30 / 633 | 15,64% | 14,69% | −0,95 | — |
| — L2-ARCTIC 5 giọng khác | 97 / 955 | 8,38% | 7,54% | −0,84 | — |

| heldout_benchmark_v1 | Vòng 6 | Vòng 10 |
|---|---|---|
| wer_all | 13,99 | 14,27 |
| vi_dialect | 18,56 | 18,65 |
| en_lecture | 4,51 | 4,06 |
| academic_cs (giọng máy đọc TTS) | 13,26 | **14,18** (+0,92) |
| Chữ ảo trên mẫu nhiễu | 0% | 0% |

Độ trễ trên các tập dev: p50 554 → 529 ms, p95 1.091 → 1.115 ms (không đổi đáng kể; cấu trúc model giữ nguyên).

**Quyết định: CHƯA QUA CỔNG — giữ vòng 6 làm model đang chạy.** Lý do:
1. Chưa có `bo_do` để đo trên lời chuẩn đã soát.
2. heldout_v1 `academic_cs` xấu hơn 0,92 điểm (> 0,5). Phần này là giọng máy đọc; vòng 10 giảm tỉ trọng TTS xuống ≤10% nên kết quả này phù hợp dự đoán, nhưng vẫn là điều kiện của cổng.

Nhận xét: vòng 10 giảm WER ở hầu hết tập giọng thật (rõ nhất Huế −4 điểm, câu chêm EN −1,6 điểm), nhưng tập dev nhỏ (50 câu giọng lớp) nên CI 95% của chênh lệch còn chạm 0 — chưa thể khẳng định chắc chắn là tốt hơn.

### 5b. Vòng 11 (chạy 12/12/2026 21:25–22:08)

Cùng cách làm vòng 10, **train lại từ LoRA vòng 6** (không nối tiếp vòng 10), chỉ đổi tỉ lệ câu máy đọc tối đa 20% để giữ phần `academic_cs`. Tập học 3.370 câu (TTS 526 ≈ 16%), 23,5 phút, loss 0,6271, VRAM đỉnh 2.117 MiB. LoRA: `checkpoints/round_11_lora`; CT2: `checkpoints/cand_ct2_round_11`; số liệu: `round10/ket_qua_vong11.json`.

| Tập (WER %) | Vòng 6 | Vòng 10 | Vòng 11 |
|---|---|---|---|
| Dev giọng lớp | 19,29 | **17,74** | 18,44 |
| — câu chêm EN | 20,25 | **18,66** | 19,41 |
| — tiếng Việt | 7,29 | 6,25 | 6,25 |
| Dev công khai | 19,11 | **17,99** | 18,25 |
| — Huế | 31,31 | **27,33** | 27,43 |
| — Kiên Giang | 20,47 | **19,76** | 20,37 |
| — Tây Ninh | **18,59** | 19,36 | 19,85 |
| — FLEURS en_us | 15,64 | 14,69 | 14,69 |
| — L2-ARCTIC 5 giọng khác | 8,38 | 7,54 | 7,54 |
| heldout_v1 wer_all | **13,99** | 14,27 | 14,16 |
| heldout_v1 vi_dialect | **18,56** | 18,65 | 18,85 |
| heldout_v1 en_lecture | 4,51 | **4,06** | **4,06** |
| heldout_v1 academic_cs (TTS) | **13,26** | 14,18 | 13,63 |
| Chữ ảo trên mẫu nhiễu | 0% | 0% | 0% |
| Độ trễ p50 / p95 (ms) | 554 / 1.091 | 529 / 1.115 | 540 / 1.225 |

- Vòng 11 so với vòng 6: dev giọng lớp −0,85 (CI 95% [−2,87; +1,09]), dev công khai −0,86 (CI [−3,69; +0,90]); `academic_cs` +0,37 (trong giới hạn 0,5).
- Vòng 11 so với vòng 10: dev giọng lớp +0,70 (CI [−0,43; +2,00]), dev công khai +0,26 (CI [−0,12; +0,68]) — chênh lệch không có ý nghĩa thống kê.
- **Quyết định: vòng 11 CHƯA QUA CỔNG chỉ vì thiếu `bo_do`**; mọi điều kiện còn lại đều đạt. Vòng 10 tốt hơn một chút trên giọng thật nhưng không đạt điều kiện `academic_cs`. Giữ vòng 6 cho tới khi đo `bo_do`.

### 5c. Thử trên `bo_do_moi` (55 đoạn, lời CHƯA nghe soát — chỉ tham khảo)

`bo_do` gốc không còn trên máy. Tạo `Giong_noi_doan_chuan/bo_do_moi`: 55 đoạn tiếng Việt từ `2_ko_dat_chuan/VI` (bản ghi 20-34-19 và đuôi bản ghi 13-10-38), không trùng thời gian với đoạn nào đã học hay đã chấm. Lời là lời máy, chưa soát.

| | Vòng 6 | Vòng 10 | Vòng 11 |
|---|---|---|---|
| WER 55 đoạn (1.190 từ) | 20,92% | 20,59% | 21,60% |
| Gộp với 50 đoạn dev đã soát (105 đoạn) | 20,07% | 19,11% | 19,95% |

Không dùng được để chọn model: 41/55 đoạn cả ba model cùng lệch ≥2 từ, và đọc lại thì phần lớn là **lời máy sai** (ví dụ lời ghi "con tạc", "sát sinh", "xeo mặt cái pin", "lít đờ" trong khi model ghi "context", "session", "sell marketing", "leader"). Lời tham chiếu sai ở đúng chỗ chêm tiếng Anh làm số đo thiệt cho các vòng mới. Cần nghe sửa 55 đoạn này rồi đo lại.

Cổng chọn model: WER `bo_do` giảm rõ (CI 95% của chênh lệch < 0), WER dev giọng lớp giảm, không nhóm nào trên heldout_v1 xấu hơn quá 0,5 điểm, ảo trên mẫu nhiễu 0%. Không đạt thì giữ vòng 6. Thay model đang chạy là bước riêng, cần người dùng duyệt.

### 5d. Vòng 12: nhấn tiếng Việt, thêm ~25 giờ dữ liệu công khai (chạy 13/12/2026 02:25–05:40)

Train tiếp từ LoRA vòng 6, cùng phương pháp (LoRA r32/alpha 64, lr 1,75e-5, 1 epoch, gộp rồi đổi CT2 int8). Script `stt_finetune_workspace/train_round12_vi.py`. Âm thanh lưu int16 trên ổ đĩa (memmap) nên không tốn RAM. LoRA: `checkpoints/round_12_lora`; CT2: `checkpoints/cand_ct2_round_12` (sha256 bắt đầu `115a108de0597d39`); số liệu: `round12/ket_qua_vong12.json`. Model đang chạy theo tài liệu (vòng 6, sha256 bắt đầu `82f796087d1c129d`) không bị ghi đè.

Tập học 14.530 câu: tiếng Việt 11.893 (82%), tiếng Anh 2.337, TTS 526 (3,6%, chỉ ôn lại ngân hàng cũ của vòng 6, không có câu soạn mới), mẫu nhiễu 300. Train mất 99,4 phút, loss 0,4919, VRAM đỉnh 2.117 MiB.

| Nguồn học mới | Câu | Phút | Ghi chú |
|---|---|---|---|
| GigaSpeech2-vi, phần validation | 4.500 | 400 | Nói tự nhiên (YouTube); dev/test do người ghi lời chuyên nghiệp. Chỉ dùng phi thương mại, nghiên cứu/giáo dục |
| LSVSC, phần train | 3.000 | 318 | Nhiều chủ đề, vùng miền (CC BY 4.0) |
| VLSP2020 vinai 100h | 1.500 | 164 | Bỏ 200 dòng đầu, vì heldout_v1 dùng các dòng đầu |
| ViMD, phần train | 1.200 | 294 | Bỏ 601 câu của 3 tỉnh dùng để chấm (Huế, Kiên Giang, Tây Ninh) |
| FPT FOSD | 400 | 25 | |
| LibriSpeech train-clean-100 / other-500 | 900 / 600 | 196 / 119 | Ôn tiếng Anh |
| Giọng lớp (×3) và giọng công khai trong `Giong_Noi_cuoi` | 308×3 / 680 | | Như vòng 10–11 |

Thêm 2 tập chấm tiếng Việt độc lập, lấy từ phần **test chính thức**: GigaSpeech2-vi test (300 câu, 45 phút) và LSVSC test (300 câu, 31,5 phút). Kiểm tra AC-90: 0 đoạn trùng âm thanh (sha1) và 0 câu trùng lời (≥ 4 từ) giữa tập học và mọi tập chấm.

| Tập (WER %) | Câu | Vòng 6 | Vòng 12 | Chênh, CI 95% |
|---|---|---|---|---|
| **Tiếng Việt mới, gộp** | 600 | 14,64 | **12,98** | **[−2,78; −0,68]** |
| — GigaSpeech2 test (nói tự nhiên) | 300 | 16,87 | **14,63** | **[−4,09; −0,64]** |
| — LSVSC test | 300 | 11,56 | 10,71 | [−1,72; +0,01] |
| — câu ngắn ≤ 3,5 s | 47 | 9,05 | 8,85 | [−1,14; +0,65] |
| Dev giọng lớp | 50 | 19,29 | 19,21 | [−1,42; +1,40] |
| — tiếng Việt / câu chêm EN | 11 / 39 | 7,29 / 20,25 | 6,25 / 20,25 | |
| Dev công khai | 182 | 19,11 | 18,58 | [−3,64; +1,31] |
| — Huế / Kiên Giang / Tây Ninh | | 31,31 / 20,47 / 18,59 | 28,06 / 20,67 / 19,65 | |
| — FLEURS en_us / L2-ARCTIC 5 giọng khác | | 15,64 / 8,38 | 15,64 / 7,75 | |
| Tiếng Anh gộp (dev) | 127 | 11,27 | 10,89 | [−1,20; +0,48] |
| heldout_v1 wer_all | 175 | **13,99** | 14,25 | |
| heldout_v1 vi_dialect / en_lecture | | 18,56 / 4,51 | 18,61 / 4,29 | |
| heldout_v1 academic_cs (TTS) | | **13,26** | 14,06 | |
| Chữ ảo trên mẫu nhiễu | | 0% | 0% | |
| Nhận nhầm ngôn ngữ trên 600 câu tiếng Việt | | 0 | 0 | |
| Độ trễ p50 / p95 (ms) | | 554 / 1.091 | 530 / 1.150 | |

- Tiếng Việt **giảm rõ có ý nghĩa thống kê** trên 600 câu độc lập (−1,66 điểm, khoảng 11% số lỗi), mạnh nhất ở tiếng nói tự nhiên. Tiếng Anh và câu chêm không xấu đi.
- Câu ngắn (≤ 3,5 s, giống đoạn phát trực tiếp) chưa thấy khác biệt; mẫu chỉ có 47 câu.
- **Quyết định: CHƯA QUA CỔNG** vì `academic_cs` (giọng máy đọc) xấu thêm 0,80 điểm, vượt giới hạn 0,5; ngoài ra vẫn thiếu `bo_do`. Tài liệu C1SE.38 ghi vòng 6, nên vòng 6 vẫn là model chính thức. Vòng 12 chỉ chạy thử cục bộ qua biến môi trường (`round12/mo_ai_vong12.cmd`); `round12/mo_ai_vong6.cmd` trả về cấu hình tài liệu.
- Chưa đo vòng 12 trên giọng test trực tiếp đã lưu: lần chạy so sánh bị hệ thống dừng vì máy thiếu RAM.
- Test trực tiếp 13/12 (người dùng, giọng Bắc Trung Bộ, micro laptop): giọng phát thanh qua loa ra khá đúng, còn tiếng Việt của người dùng vẫn sai cả cụm cơ bản. Lỗi đổi âm có quy luật (ch→tr, gi→d, ao→au, oa→oai, ội→âu). Âm thanh hôm đó ồn hơn đêm trước: tiếng nói cao hơn tiếng nền 12,4 dB, so với 21,6 dB đêm 12/12 và 24–30 dB ở GigaSpeech2/LSVSC.

### 5e. Vòng 13: giọng Bắc Trung Bộ (chạy 13/12/2026 12:09–13:35)

Train tiếp từ LoRA vòng 12. Script `stt_finetune_workspace/train_round13_btb.py`. LoRA: `checkpoints/round_13_lora`; CT2: `checkpoints/cand_ct2_round_13` (sha256 bắt đầu `23db1c859d759c37`); số liệu: `round13/ket_qua_vong13.json`.

- Dữ liệu mới: ViMD 5 tỉnh Thanh Hóa, Nghệ An, Hà Tĩnh, Quảng Bình, Quảng Trị, lấy từ phần train + valid. Có 1.227 câu, 358 phút, câu dài tới 29,5 s, lặp ×2. Loại người nói có mặt trong phần test. Huế không đưa vào học.
- Ôn lại 4.300 câu từ cache vòng 12; thêm giọng lớp ×2, giọng công khai `Giong_Noi_cuoi`, TTS 335 câu và 300 mẫu nhiễu. Tổng 8.585 câu. Train 60,4 phút, loss 0,5529.
- Tập chấm mới: ViMD **test** của 6 tỉnh, kể cả Huế. Có 185 câu (57 phút). Kiểm tra trùng giữa học và chấm: 0 câu trùng âm thanh, 0 người nói trùng.
- Người dùng chọn không ghi âm/sửa lời giọng mình. Vòng này không có giọng người dùng; `STT_SAVE_AUDIO` đã tắt lại.

| Tập (WER %) | Câu | Vòng 6 | Vòng 12 | Vòng 13 | v13 − v6, CI 95% |
|---|---|---|---|---|---|
| **Bắc Trung Bộ, người nói mới** | 185 | 22,89 | 24,33 | **21,36** | **[−2,51; −0,77]** |
| — Hà Tĩnh / Nghệ An / Quảng Bình | 30/40/31 | 27,36 / 18,72 / 30,08 | 33,87 / 18,55 / 30,38 | 25,75 / 16,92 / 27,45 | |
| — Quảng Trị / Thanh Hóa / Huế | 27/25/32 | 20,31 / 14,07 / 25,19 | 20,37 / 15,74 / 25,91 | 18,04 / 15,00 / 23,86 | |
| Tiếng Việt 600 câu độc lập | 600 | 14,64 | 12,98 | **12,91** | [−2,82; −0,80] |
| Giọng thầy tiếng Việt (dev) | 11 | 7,29 | 6,25 | 7,29 | [−2,91; +3,23] |
| Xen kẽ Anh–Việt (dev) | 39 | 20,25 | 20,25 | 19,25 | [−3,37; +1,00] |
| ViMD Huế/Kiên Giang/Tây Ninh (dev) | 55 | 23,30 | 22,69 | 21,48 | [−6,93; +1,09] |
| Tiếng Anh (dev) | 127 | 11,27 | 10,89 | **10,08** | [−1,99; −0,48] |
| heldout_v1 wer_all / vi_dialect / en_lecture | 175 | 13,99 / 18,56 / 4,51 | 14,25 / 18,61 / 4,29 | 14,29 / 18,32 / 4,18 | |
| heldout_v1 academic_cs (TTS) | 55 | **13,26** | 14,06 | 14,61 | |
| Chữ ảo trên mẫu nhiễu | | 0% | 0% | 0% | |
| Độ trễ p50 / p95 (ms) | | 554 / 1.091 | 530 / 1.150 | 528 / 1.138 | |

- Vòng 12 **xấu đi trên giọng Bắc Trung Bộ** so với vòng 6 (+1,44 điểm; Hà Tĩnh +6,5). Học nhiều giọng phổ thông làm kém giọng vùng.
- Vòng 13 tốt nhất trên **mọi tập giọng người thật**. Giảm rõ có ý nghĩa thống kê so với vòng 6 ở Bắc Trung Bộ, tiếng Việt 600 câu và tiếng Anh. Riêng Thanh Hóa và giọng thầy (11 câu) không khác rõ.
- **Quyết định: CHƯA QUA CỔNG** vì `academic_cs` (giọng máy đọc câu học thuật) xấu thêm 1,35 điểm so với vòng 6. Vòng 6 vẫn là model chính thức theo tài liệu. Vòng 13 chỉ chạy thử cục bộ qua biến môi trường, file `round12/mo_ai_vong13.cmd`, không lưu âm.

### 5f. Vòng 14: thêm Huế, giọng miền Trung LSVSC, ôn câu học thuật ×2 (chạy 13/12/2026 13:55–15:41)

Train tiếp từ LoRA vòng 13. Script `stt_finetune_workspace/train_round14.py`, chạy tự động bằng `round14/chuoi_tu_dong.ps1`. LoRA: `checkpoints/round_14_lora`; CT2: `checkpoints/cand_ct2_round_14` (sha256 bắt đầu `f962c2e299f90e52`); số liệu: `round14/ket_qua_vong14.json`.

- Dữ liệu mới:
  - ViMD Huế phần train + valid: 206 câu, 63 phút. Bỏ người nói có trong phần test, và 17 câu trùng lời với tập dev.
  - LSVSC train giọng miền Trung: chỉ có 717 câu, 81 phút, trên toàn bộ tập.
  - Ôn câu học thuật TTS 526 × 2, khoảng 11%.
- Tập học 9.281 câu. Train 66,4 phút, loss 0,5220.
- Kiểm tra trùng giữa học và chấm: 0 câu trùng âm thanh, 0 người nói Huế trùng giữa học và chấm.
- Lưu ý: các đoạn Huế trong dev_public lấy từ ViMD train/valid. Đã bỏ các câu trùng lời, nhưng có thể còn trùng người nói, nên con số dev Huế của vòng 14 có thể đẹp hơn thực tế. Tập chấm ViMD test thì không trùng người nói.

| Tập (WER %) | Câu | Vòng 6 | Vòng 13 | Vòng 14 | v14 − v13, CI 95% |
|---|---|---|---|---|---|
| Bắc Trung Bộ, người nói mới | 185 | 22,89 | 21,36 | **20,77** | [−1,46; +0,76] |
| — Huế / Quảng Bình | 32 / 31 | 25,19 / 30,08 | 23,86 / 27,45 | **21,65** / **25,99** | [−3,27; −1,20] / [−2,94; −0,24] |
| — Hà Tĩnh | 30 | 27,36 | 25,75 | 28,31 | [−1,52; +9,59] |
| Tiếng Việt 600 câu độc lập | 600 | 14,64 | **12,91** | 13,26 | [−0,09; +0,99] |
| Xen kẽ Anh–Việt (dev) | 39 | 20,25 | **19,25** | 20,17 | [−0,17; +2,19] |
| Tiếng Anh (dev) | 127 | 11,27 | 10,08 | **9,89** | [−0,69; +0,26] |
| heldout_v1 wer_all / academic_cs (TTS) | 175 / 55 | **13,99 / 13,26** | 14,29 / 14,61 | 14,40 / 14,43 | |
| Chữ ảo trên mẫu nhiễu; độ trễ p50/p95 (ms) | | 0%; 554 / 1.091 | 0%; 528 / 1.138 | 0%; 527 / 1.140 | |

- Vòng 14 khá hơn ở Huế và Quảng Bình. Gộp cả vùng Bắc Trung Bộ, vòng 14 nhỉnh hơn vòng 13 nhưng **không có ý nghĩa thống kê**. Tiếng Việt phổ thông và câu chêm hơi kém đi, cũng không có ý nghĩa thống kê.
- Ôn câu học thuật ×2 **không kéo được** `academic_cs` về mức vòng 6: 14,61 → 14,43, còn cách vòng 6 1,17 điểm.
- **Chọn model để test: vòng 13**, theo quy tắc đặt trước trong `round14/chon_model.py`. Quy tắc yêu cầu vòng 14 tốt hơn ở Bắc Trung Bộ và không kém quá 0,3 điểm ở tiếng Việt 600 câu; vòng 14 kém 0,35 điểm. Vòng 14 vẫn chạy được bằng `round12/mo_ai_vong14.cmd`.
- **CHƯA QUA CỔNG** (academic_cs). Vòng 6 vẫn là model chính thức theo tài liệu.

## 6. Giới hạn

- Giọng lớp chỉ ~49 phút, một giảng viên; chưa thử với micro lớp thật và nhiều người nói.
- Phần "giảng đường" của heldout_v1 là giọng máy đọc, không phải giọng thật.
- Lời ViMD có chỗ sai và viết số bằng chữ; nhãn tỉnh theo đài phát.
- L2-ARCTIC là câu đọc theo kịch bản, không phải nói tự nhiên.
- Huấn luyện không làm model nhanh hơn: cấu trúc và kích thước model giữ nguyên.

## 6. Đổi model mặc định sang vòng 13 (13/12/2026, người dùng quyết định)

- `ai-service/trained_models/stt/whisper-large-v3-turbo-ct2` nay là **vòng 13** (`model.bin` sha256 bắt đầu `23db1c859d759c37`).
- Vòng 6 được giữ nguyên ở `ai-service/trained_models/stt/whisper-large-v3-turbo-ct2_vong6_backup` (sha256 bắt đầu `82f796087d1c129d`). Muốn quay lại thì đổi tên hai thư mục ngược lại.
- Tài liệu C1SE.38 (Bảng 111) vẫn ghi vòng 6. Số đo so sánh (mục 5f): tiếng Việt chung 14,64 → 12,91 % WER; Bắc Trung Bộ 22,89 → 21,36; tiếng Anh 11,27 → 10,08; xen Anh–Việt 20,25 → 19,25; heldout academic_cs 13,26 → 14,61 (kém hơn).
- Beam vẫn 1.
