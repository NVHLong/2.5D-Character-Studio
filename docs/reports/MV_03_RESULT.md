# MV-03 · So sánh A-pose với front gốc

**Trạng thái:** `CHỜ DUYỆT`

## 1. Câu trả lời ngắn gọn cho câu hỏi trọng tâm

> **A-pose có giúp giảm lỗi tách lớp và khe hở khi chuyển động so với `front` gốc không?**

- **KHÔNG giảm khe hở tại khớp vai khi nâng tay ra ngoài trên lớp chưa phục dựng**, **KHÔNG giải quyết vòng che khuất `hem–leg` (tà sau ngắn chưa tách `rear_hem`)**, và ở độ phân giải gốc `960×1600` **còn phát sinh thêm mảnh rời đục ở cẳng tay/cẳng chân** so với `front` gốc `349×887`.
- **CÓ cải thiện rõ ở một số vùng cụ thể:** (1) **giảm ~3× va chạm bất thường khi khép tay vào thân `±10°`** (`2,21%–2,79%` vs `5,98%–9,87%` trên `front` gốc) và giảm ~9–12 điểm % ở `±25°`; (2) **giảm mạnh cắt biên khi nâng tay ra ngoài** (`0 px` ở `±10°` vs `826–1.647 px` trên `front` gốc); (3) **độ chính xác cổ tay gần mốc trực quan độc lập hơn** (`0,15%–0,16% H` vs `0,85% H`); (4) **giảm gần một nửa tỷ lệ viền sáng nền tối trong khe chân** (`5,65%` vs `11,33%` ở độ phân giải gốc); và (5) **ổn định trước thay đổi khung/padding trong M0.5** (trong khi `front_ctrl` trên khung rộng `576×960` bộc lộ lỗi MediaPipe Pose đảo trái/phải cánh tay).
- **Đề xuất:** **GIỮ `fixtures/front.png` (`front` M1) LÀM CHUẨN ĐỘC LẬP HIỆN TẠI (CHƯA THAY CHUẨN).** Giữ A-pose làm nhánh đối chứng/thử nghiệm phụ. Lưu ý không quy 100% khác biệt cho tư thế vì Google Flow cũng thay đổi nét vẽ, độ dày hoa văn và tỷ lệ đầu–thân–chân so với `fixtures/front.png`.

---

## 2. Phạm vi, tệp thay đổi và lệnh tái lập

**Tệp đã thêm mới / cập nhật (đúng phạm vi MV-03):**
- `configs/mv03_visual_checkmarks.json` — mốc kiểm tra trực quan độc lập đặt trên lưới tọa độ ảnh nguồn **trước khi** đối chiếu dự đoán mô hình, có mức bất định `±px`/`±% H` và phân loại hiển thị (`visible_visual_feature`, `occluded_by_skirt`, `low_contrast_dark_tights`, `occluded_by_boot`).
- `processing/mv03_compare.py` — thư viện xác minh SHA-256 & chống rò lớp `recovered/`, dựng cặp ảnh đối chứng cùng chiều cao, chạy quét M0.5 cô lập có checkpoint/resume, tính toàn bộ chỉ số từ PNG & JSON (gồm mảnh rời 8-liên thông), đánh giá xoay chuỗi cánh tay `0°, ±10°, ±25°`, xuất ảnh cận cảnh 8 vùng + mặt nạ lỗi và tự sinh bảng Markdown từ `mv03_manifest.json`.
- `scripts/mv03_compare_apose_front.py` — CLI ngoại tuyến (`--out-dir`, `--resume`, `--stop-after`).
- `tests/test_mv03.py` — 6 nhóm kiểm thử MV-03 (sai nguồn, rò lớp phục dựng, cân bằng chiều cao & khứ hồi tọa độ, đảo trái/phải & không cộng trùng mask, xoay `0°` khớp RGBA + mảnh rời + tách khe hở giả, kiểm tra nguồn thật).
- `docs/reports/MV_03_RESULT.md` — báo cáo này (toàn bộ 4 bảng số liệu ở mục 5–7 được sinh tự động từ `mv03_manifest.json` thông qua `mv03_tables.md`, không chép tay).

**Lệnh tái lập (PowerShell 5.1, CPU ngoại tuyến):**
```powershell
# 1. Kiểm tra tạm dừng sau bước base và từ chối ghi đè
.\.venv\Scripts\python.exe scripts\mv03_compare_apose_front.py --out-dir runs\mv-03\20261230-mv03-final\compare --stop-after base
.\.venv\Scripts\python.exe scripts\mv03_compare_apose_front.py --out-dir runs\mv-03\20261230-mv03-final\compare

# 2. Chạy tiếp hoàn chỉnh cả hai lượt đối chứng M0.5 + so sánh + xoay chuỗi cánh tay
.\.venv\Scripts\python.exe scripts\mv03_compare_apose_front.py --out-dir runs\mv-03\20261230-mv03-final\compare --resume

# 3. Bộ kiểm thử Python toàn dự án (82 cũ + 7 MV-01 + 5 MV-02 + 6 MV-03 = 100 ca)
$env:ANALYSIS_DIR='runs/auto/benchmark/geometry-e4597eea'
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

---

## 3. Xác minh nguồn, tính bất biến và thiết kế hai phép so sánh

### Xác minh nguồn & chống rò lớp phục dựng
- **MV-02 A-pose:** `runs/mv-02/20261230-mv02-final/run_apose/mv02_manifest.json` (`3757c7b97fdd...`), đầu vào `normalized/apose.png` (`960×1600`, `7721e284a05d...`), khớp 18/18 lớp xuất `export/layers/*.png`.
- **`front` gốc & M1:** `fixtures/front.png` (`349×887`, `6bac7d0ed2de...`) khớp từng pixel RGBA với `runs/m1/20261229-175700-78967/front/original.png`. `metadata.trial` khớp `runs/auto/benchmark/trial-51659e71/front/trial.json` (`65bd1d70a40f...`); `metadata.source` khớp `runs/auto/benchmark/geometry-e4597eea/front/analysis.json` (`953cb5b06c5e...`). Cả 18/18 lớp trong `runs/m1/.../front/layers/` khớp từng byte SHA-256 với `trial-51659e71/front/layers/` và `source_layers`, đồng thời được kiểm tra **`0 px` chồng lấn với `recovered/`** (`recovered_leakage_checked_zero = true`). Không dùng chính diện Flow thay cho `front` gốc.
- **Bảo toàn nguồn, chuẩn và con trỏ `latest`:** Toàn bộ 9 tệp bảo vệ (gồm `runs/auto/latest.json = "benchmark"` và `runs/m1/latest.json = "20261229-175700-78967"`) khớp SHA-256 100% trước và sau khi chạy (`all_protected_files_unchanged = true`).

### Thiết kế hai phép so sánh độc lập
- **(a) Độ phân giải gốc:** `front` M1 (`349×887`, `span_y = 787 px`) vs `A-pose` MV-02 (`960×1600`, `span_y = 1385 px`). Mọi chỉ số được chuẩn hóa theo `%` foreground / `%` chiều cao; không đo IoU trực tiếp giữa hai tư thế.
- **(b) Đối chứng cùng chiều cao M0.5 (`576×960`, `target_span_y = 788,0 px`, `target_center_x = 288,0`, đệm trắng thuần `[255, 255, 255]`):**
  - `front_ctrl.png` (`25f49d15f926...`): `scale = 1,000000×` (đệm 1:1 chính xác, không nội suy lại; `tx = +106,0`, `ty = +29,0`, lề trái/phải/trên/dưới `123 / 128 / 86 / 85 px`, sai số khứ hồi `0,0 px`). Quét 16 bước cô lập trong `107,63s`, đỉnh RAM `3.244,46 MB`.
  - `apose_ctrl.png` (`03a54306299b...`): co giãn đồng nhất `scale = 0,568133×` (`INTER_AREA` một lần từ `normalized/apose.png`; `tx = +15,154`, `ty = +25,778`, lề trái/phải/trên/dưới `94 / 93 / 86 / 85 px`, sai số khứ hồi `0,0 px`). Quét 16 bước cô lập trong `106,33s`, đỉnh RAM `3.244,86 MB`.
  - Không dùng mask MV-01 hay mask kết quả làm nhãn đầu vào cho M0.5.

---

## 4. Phát hiện quan trọng ở phép đối chứng (b): độ nhạy của MediaPipe Pose trên `front_ctrl`

Trong phép đối chứng cùng canvas `576×960`, dù cả hai ảnh dùng cùng chiều cao nhân vật (`786 px`) và cùng đệm trắng thuần `(255, 255, 255)`:
- **`apose_ctrl` ổn định hoàn toàn:** `18/18` lớp đúng bên trái/phải, `residual = 393 px (0,354%)`, mảnh rời đục giảm mạnh xuống `40 px`, cổ tay lệch mốc trực quan chỉ `0,16%–0,17% H`.
- **`front_ctrl` bộc lộ lỗi đảo trái/phải của MediaPipe Pose (`models/pose.onnx`) trong M0.5:** Khi `fixtures/front.png` được đặt lên khung rộng `576×960` căn thẳng đỉnh tóc `y = 86`, riêng MediaPipe Pose đảo vai–khuỷu–cổ tay trái/phải (`left_wrist` lệch `34,74% H = 273 px`, trong khi `DWPose` và `ViTPose` vẫn đúng hoàn toàn với độ lệch giữa hai mô hình chỉ `0,05%–0,38% H`!). Hệ quả dây chuyền là lớp `left_upper_arm` ăn vào nửa ngực, hai cánh tay bị hoán nhãn trái/phải và `residual` vọt lên `6.752 px (6,36%)`.
- **Nguyên tắc trung thực:** Không chỉnh vị trí/tỷ lệ khung để che lỗi này và cũng không sửa pipeline M0.5; ghi nhận rõ đây là **điểm dễ vỡ của MediaPipe Pose trên tư thế buông tay hẹp khi thay đổi biên canvas**, do đó mọi kết luận so sánh chuyển động tay chủ yếu dựa trên cặp hợp lệ **(a) độ phân giải gốc** (cả hai bản đều đúng hướng trái/phải) và đối chiếu thêm với **`apose_ctrl`** để kiểm chứng ảnh hưởng độ phân giải.

---

## 5. Số liệu định lượng tự sinh từ PNG & JSON (không chép tay, không cộng trùng mask)

*(Trích nguyên văn từ [mv03_tables.md](../../runs/mv-03/20261230-mv03-final/compare/mv03_tables.md), sinh trực tiếp từ [mv03_manifest.json](../../runs/mv-03/20261230-mv03-final/compare/mv03_manifest.json).)*

### Bảng 1. Tổng hợp định lượng 4 bản (tính trực tiếp từ PNG và JSON, không cộng trùng mask)

| Chỉ số | (a) front gốc (`349×887`) | (a) A-pose MV-02 (`960×1600`) | (b) front đối chứng (`576×960`) | (b) A-pose đối chứng (`576×960`) |
|---|---:|---:|---:|---:|
| Chiều cao nhân vật `span_y` (px) | 787.0 | 1385.0 | 786.0 | 786.0 |
| Số lớp xuất (so với 18 lớp M1) | 18 (18/18) | 18 (18/18) | 18 (18/18) | 18 (18/18) |
| Foreground `alpha > 0` (px) | 113,128 | 339,941 | 106,136 | 110,952 |
| Foreground `alpha ≥ 128` (px) | 99,884 | 319,121 | 98,185 | 103,156 |
| Bán trong suốt `1..254` (px / % fg) | 26,462 (23.391%) | 43,400 (12.767%) | 16,489 (15.536%) | 16,002 (14.422%) |
| Phần dư `residual > 0` (px / % fg) | 343 (0.3032%) | 1,344 (0.3954%) | 6,752 (6.3616%) | 393 (0.3542%) |
| Phần dư đục `≥ 128` (px / % đục) | 239 (0.2393%) | 756 (0.2369%) | 6,208 (6.3228%) | 226 (0.2191%) |
| Chưa phân định `pending` (px / trong dư) | 290 (290 trong dư) | 1,220 (1,220 trong dư) | 6,284 (6,284 trong dư) | 392 (392 trong dư) |
| Tranh chấp `disputed` / `unknown` (px) | 1 / 0 | 14 / 0 | 3 / 0 | 2 / 0 |
| Lớp rỗng / trùng / chồng lắp (px) | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 |
| Sai RGBA trước → sau cộng dư (px) | 343 → 0 | 1,344 → 0 | 6,752 → 0 | 393 → 0 |
| Viền sáng nền tối `luma≥220` (px / % fg) | 12,813 (11.326%) | 19,202 (5.649%) | 6,715 (6.327%) | 7,013 (6.321%) |
| Viền trắng `RGB≥235` (px / % fg) | 12,221 (10.803%) | 17,725 (5.214%) | 6,088 (5.736%) | 6,397 (5.766%) |
| Tổng mảnh rời `> 0` (px / % fg) | 292 (0.2581%) | 374 (0.11%) | 530 (0.4994%) | 82 (0.0739%) |
| Tổng mảnh rời đục `≥ 128` (px / mảnh) | 188 (16 mảnh) | 258 (29 mảnh) | 423 (36 mảnh) | 40 (16 mảnh) |
| Tiếp xúc bắp tay trái/phải–thân (px) | 66 / 65 | 114 / 123 | 303 / 141 | 70 / 68 |
| Tiếp xúc cẳng tay/bàn tay–thân/tà (px) | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| Vòng lặp che khuất (`cyclic_pairs`) | hem/leg | hem/leg | hem/leg | hem/leg |
| Độ lệch Y gối trái–phải (% chiều cao) | 0.751% | 1.339% | 1.889% | 2.006% |

### Bảng 2. Mảnh rời 8-liên thông của 4 lớp trọng điểm (`forearm` và `shin`)

| Lớp | Bản | Mảnh rời `> 0` (px / mảnh / %) | Mảnh rời đục `≥ 128` (px / mảnh) | Khoảng cách tối đa tới mảng chính (px) |
|---|---|---:|---:|---:|
| `left_forearm` | front gốc | 10 px (2 mảnh · 0.2362%) | 0 px (0 mảnh) | 0.0 |
| `left_forearm` | A-pose MV-02 | 27 px (4 mảnh · 0.2254%) | 5 px (4 mảnh) | 44.98 |
| `left_forearm` | front đối chứng | 43 px (4 mảnh · 1.012%) | 6 px (4 mảnh) | 33.56 |
| `left_forearm` | A-pose đối chứng | 0 px (0 mảnh · 0.0%) | 0 px (0 mảnh) | 0.0 |
| `right_forearm` | front gốc | 6 px (1 mảnh · 0.1513%) | 0 px (0 mảnh) | 0.0 |
| `right_forearm` | A-pose MV-02 | 12 px (2 mảnh · 0.108%) | 1 px (1 mảnh) | 39.18 |
| `right_forearm` | front đối chứng | 74 px (8 mảnh · 2.5403%) | 2 px (2 mảnh) | 67.72 |
| `right_forearm` | A-pose đối chứng | 11 px (2 mảnh · 0.3138%) | 2 px (2 mảnh) | 27.76 |
| `left_shin` | front gốc | 4 px (1 mảnh · 0.0591%) | 4 px (2 mảnh) | 116.2 |
| `left_shin` | A-pose MV-02 | 88 px (5 mảnh · 0.5651%) | 17 px (6 mảnh) | 217.39 |
| `left_shin` | front đối chứng | 0 px (0 mảnh · 0.0%) | 0 px (0 mảnh) | 0.0 |
| `left_shin` | A-pose đối chứng | 13 px (2 mảnh · 0.2477%) | 3 px (2 mảnh) | 46.0 |
| `right_shin` | front gốc | 0 px (0 mảnh · 0.0%) | 0 px (0 mảnh) | 0.0 |
| `right_shin` | A-pose MV-02 | 16 px (2 mảnh · 0.0932%) | 6 px (2 mảnh) | 193.15 |
| `right_shin` | front đối chứng | 0 px (0 mảnh · 0.0%) | 0 px (0 mảnh) | 0.0 |
| `right_shin` | A-pose đối chứng | 17 px (3 mảnh · 0.2791%) | 3 px (3 mảnh) | 52.36 |

### Bảng 3. Sai lệch khớp giữa mô hình (`DWPose` vs `ViTPose`) và so với mốc kiểm tra trực quan độc lập (% chiều cao)

| Khớp (phân loại hiển thị) | Bản | Lệch `DWPose–ViTPose` (% H) | Lệch `selected` vs mốc trực quan (% H / px) | Bất định mốc (% H) | Trong ngưỡng bất định? |
|---|---|---:|---:|---:|---|
| `left_shoulder` (visible_visual_feature) | front gốc | 0.057% | 0.699% (5.5 px) | ±0.762% | Có |
| `left_shoulder` (visible_visual_feature) | A-pose MV-02 | 0.217% | 1.208% (16.73 px) | ±0.722% | Không |
| `left_shoulder` (visible_visual_feature) | front đối chứng | 0.05% | 10.868% (85.43 px) | ±0.763% | Không |
| `left_shoulder` (visible_visual_feature) | A-pose đối chứng | 0.405% | 1.507% (11.85 px) | ±0.723% | Không |
| `right_shoulder` (visible_visual_feature) | front gốc | 0.203% | 0.493% (3.88 px) | ±0.762% | Có |
| `right_shoulder` (visible_visual_feature) | A-pose MV-02 | 0.401% | 0.986% (13.65 px) | ±0.722% | Không |
| `right_shoulder` (visible_visual_feature) | front đối chứng | 0.036% | 11.243% (88.37 px) | ±0.763% | Không |
| `right_shoulder` (visible_visual_feature) | A-pose đối chứng | 0.33% | 0.947% (7.44 px) | ±0.723% | Không |
| `left_elbow` (visible_visual_feature) | front gốc | 0.43% | 3.134% (24.67 px) | ±0.762% | Không |
| `left_elbow` (visible_visual_feature) | A-pose MV-02 | 0.797% | 2.81% (38.92 px) | ±0.722% | Không |
| `left_elbow` (visible_visual_feature) | front đối chứng | 0.369% | 20.459% (160.81 px) | ±0.763% | Không |
| `left_elbow` (visible_visual_feature) | A-pose đối chứng | 0.706% | 2.489% (19.56 px) | ±0.723% | Không |
| `right_elbow` (visible_visual_feature) | front gốc | 0.256% | 2.97% (23.37 px) | ±0.762% | Không |
| `right_elbow` (visible_visual_feature) | A-pose MV-02 | 0.149% | 2.565% (35.53 px) | ±0.722% | Không |
| `right_elbow` (visible_visual_feature) | front đối chứng | 0.253% | 19.797% (155.6 px) | ±0.763% | Không |
| `right_elbow` (visible_visual_feature) | A-pose đối chứng | 0.323% | 2.129% (16.73 px) | ±0.723% | Không |
| `left_wrist` (visible_visual_feature) | front gốc | 0.589% | 0.849% (6.68 px) | ±0.572% | Không |
| `left_wrist` (visible_visual_feature) | A-pose MV-02 | 0.603% | 0.159% (2.21 px) | ±0.505% | Có |
| `left_wrist` (visible_visual_feature) | front đối chứng | 0.384% | 34.744% (273.08 px) | ±0.573% | Không |
| `left_wrist` (visible_visual_feature) | A-pose đối chứng | 0.674% | 0.172% (1.35 px) | ±0.506% | Có |
| `right_wrist` (visible_visual_feature) | front gốc | 0.627% | 0.846% (6.66 px) | ±0.572% | Không |
| `right_wrist` (visible_visual_feature) | A-pose MV-02 | 0.341% | 0.149% (2.07 px) | ±0.505% | Có |
| `right_wrist` (visible_visual_feature) | front đối chứng | 0.306% | 34.381% (270.23 px) | ±0.573% | Không |
| `right_wrist` (visible_visual_feature) | A-pose đối chứng | 0.26% | 0.161% (1.26 px) | ±0.506% | Có |
| `left_hip` (occluded_by_skirt) | front gốc | 1.238% | 3.412% (26.85 px) | ±2.033% | Không |
| `left_hip` (occluded_by_skirt) | A-pose MV-02 | 0.173% | 3.326% (46.06 px) | ±2.022% | Không |
| `left_hip` (occluded_by_skirt) | front đối chứng | 0.736% | 5.66% (44.48 px) | ±2.036% | Không |
| `left_hip` (occluded_by_skirt) | A-pose đối chứng | 0.2% | 4.59% (36.08 px) | ±2.024% | Không |
| `right_hip` (occluded_by_skirt) | front gốc | 1.834% | 3.23% (25.42 px) | ±2.033% | Không |
| `right_hip` (occluded_by_skirt) | A-pose MV-02 | 1.073% | 3.42% (47.37 px) | ±2.022% | Không |
| `right_hip` (occluded_by_skirt) | front đối chứng | 1.373% | 6.736% (52.94 px) | ±2.036% | Không |
| `right_hip` (occluded_by_skirt) | A-pose đối chứng | 1.017% | 4.597% (36.13 px) | ±2.024% | Không |
| `left_knee` (low_contrast_dark_tights) | front gốc | 0.089% | 1.908% (15.01 px) | ±1.271% | Không |
| `left_knee` (low_contrast_dark_tights) | A-pose MV-02 | 0.448% | 1.796% (24.88 px) | ±1.155% | Không |
| `left_knee` (low_contrast_dark_tights) | front đối chứng | 0.255% | 2.43% (19.1 px) | ±1.272% | Không |
| `left_knee` (low_contrast_dark_tights) | A-pose đối chứng | 0.425% | 1.569% (12.33 px) | ±1.157% | Không |
| `right_knee` (low_contrast_dark_tights) | front gốc | 0.629% | 1.908% (15.02 px) | ±1.271% | Không |
| `right_knee` (low_contrast_dark_tights) | A-pose MV-02 | 0.619% | 0.371% (5.14 px) | ±1.155% | Có |
| `right_knee` (low_contrast_dark_tights) | front đối chứng | 0.81% | 3.426% (26.93 px) | ±1.272% | Không |
| `right_knee` (low_contrast_dark_tights) | A-pose đối chứng | 0.338% | 1.134% (8.91 px) | ±1.157% | Có |

---

## 6. Xoay chuỗi cánh tay độc lập trên lớp chưa phục dựng (`0°, ±10°, ±25°`)

### Công thức, mẫu số và giới hạn
- **Chuỗi xoay:** Xoay cứng riêng từng chuỗi tay (`upper_arm + forearm + hand`, **chưa phục dựng**, không tự vá ảnh) quanh tâm vai `p_sh` lấy cùng quy tắc M1 (`fusion.joints[side+'_shoulder'].selected`, nếu không có lấy `mediapipe`), dùng `cv2.warpAffine(..., INTER_LINEAR, borderValue=(0,0,0,0))`. Tư thế nghỉ `0°` được kiểm tra khớp `0 px` sai khác RGBA so với ảnh ghép lớp chưa phục dựng.
- **Định nghĩa tách bạch khe hở khớp và nền lộ bình thường:**
  - $A_0$: mask đục (`alpha ≥ 128`) của chuỗi cánh tay ở `0°`; $A_{0,\text{upper}}$: mask đục bắp tay ở `0°`; $S_{\text{torso}}$: mask đục thân `torso`; $S_{\text{named}}$: mask đục các lớp tĩnh đặt tên (trừ cánh tay đang xoay).
  - Bán kính vùng khớp chuẩn hóa theo chiều cao nhân vật: $r_{\text{joint}} = \max(4, \text{round}(0{,}025 \cdot H))$ (`20 px` ở `H ≈ 787`, `35 px` ở `H = 1385`).
  - Vùng khớp vai $J_{\text{band}} = \text{dilate}(S_{\text{torso}}, r_{\text{joint}}) \cap A_{0,\text{upper}}$ (chỉ tính theo thân `torso`, tránh chấm `residual` lẻ hay tà áo gần cẳng tay tạo khe hở giả).
  - **Khe hở khớp:** $G_{\text{joint}} = (A_0 \setminus (A_\theta \cup S)) \cap J_{\text{band}}$ (báo px, `%` theo $|A_0|$ và `%` theo $|J_{\text{band}}|$).
  - **Nền lộ bình thường (không tính lỗi):** $V_{\text{bg}} = (A_0 \setminus (A_\theta \cup S)) \setminus J_{\text{band}}$.
  - **Va chạm bất thường (loại tiếp xúc nghỉ & đĩa tâm vai):** $K_{\text{abnormal}} = (A_\theta \cap S_{\text{named}}) \setminus (D_{\text{sh}} \cup N_0)$, với $D_{\text{sh}}$ là đĩa bán kính $r_{\text{joint}}$ tại tâm vai và $N_0 = \text{dilate}(A_0, 2) \cap S_{\text{named}}$.
  - **Cắt biên:** số pixel trong $A_0$ có ảnh xoay $(x', y')$ rơi ngoài $[0, W-1] \times [0, H-1]$.
  - **Mảnh rời kéo theo:** tổng pixel đục thuộc các thành phần 8-liên thông ngoài mảng chính của 3 lớp cánh tay di chuyển.
- **Giới hạn phép đo:** Đây là phép quay cứng một chuỗi quanh tâm vai để đo hành vi hình học của lớp tĩnh chưa phục dựng; không mô phỏng biến dạng mềm (skinning) hay gập khuỷu độc lập.

### Bảng 4. Xoay chuỗi cánh tay độc lập trên lớp chưa phục dựng (`0°, ±10°, ±25°`)

| Bản | Tay | Góc (chuyển động) | Nền lộ bình thường (px) | Khe hở khớp (px / % tay / % vùng khớp) | Va chạm bất thường (px / % tay) | Cắt biên (px) | Mảnh rời kéo theo đục (px) |
|---|---|---|---:|---:|---:|---:|---:|
| (a) front gốc | Trái NV | `0°` (tư thế nghỉ 0°) | 0 | 0 (0.0% / 0.0%) | 0 (0.0%) | 0 | 0 |
| (a) front gốc | Trái NV | `-10°` (khép vào thân (adduction 10°)) | 5,206 | 13 (0.165% / 0.875%) | 776 (9.873%) | 0 | 0 |
| (a) front gốc | Trái NV | `+10°` (nâng ra ngoài (abduction 10°)) | 4,792 | 431 (5.483% / 29.004%) | 0 (0.0%) | 1,647 | 0 |
| (a) front gốc | Trái NV | `-25°` (khép vào thân (adduction 25°)) | 6,371 | 422 (5.369% / 28.398%) | 5,577 (70.954%) | 0 | 0 |
| (a) front gốc | Trái NV | `+25°` (nâng ra ngoài (abduction 25°)) | 5,973 | 820 (10.433% / 55.182%) | 0 (0.0%) | 3,243 | 0 |
| (a) front gốc | Phải NV | `0°` (tư thế nghỉ 0°) | 0 | 0 (0.0% / 0.0%) | 0 (0.0%) | 0 | 0 |
| (a) front gốc | Phải NV | `-10°` (nâng ra ngoài (abduction 10°)) | 4,710 | 372 (4.691% / 25.272%) | 1 (0.013%) | 826 | 0 |
| (a) front gốc | Phải NV | `+10°` (khép vào thân (adduction 10°)) | 5,047 | 28 (0.353% / 1.902%) | 474 (5.977%) | 0 | 0 |
| (a) front gốc | Phải NV | `-25°` (nâng ra ngoài (abduction 25°)) | 5,927 | 702 (8.852% / 47.69%) | 1 (0.013%) | 2,558 | 0 |
| (a) front gốc | Phải NV | `+25°` (khép vào thân (adduction 25°)) | 6,367 | 260 (3.279% / 17.663%) | 5,263 (66.368%) | 0 | 0 |
| (a) A-pose MV-02 | Trái NV | `0°` (tư thế nghỉ 0°) | 0 | 0 (0.0% / 0.0%) | 0 (0.0%) | 0 | 5 |
| (a) A-pose MV-02 | Trái NV | `-10°` (khép vào thân (adduction 10°)) | 16,527 | 20 (0.077% / 0.423%) | 723 (2.789%) | 0 | 5 |
| (a) A-pose MV-02 | Trái NV | `+10°` (nâng ra ngoài (abduction 10°)) | 15,088 | 1,441 (5.559% / 30.51%) | 0 (0.0%) | 0 | 5 |
| (a) A-pose MV-02 | Trái NV | `-25°` (khép vào thân (adduction 25°)) | 21,101 | 1,028 (3.966% / 21.766%) | 15,277 (58.939%) | 0 | 5 |
| (a) A-pose MV-02 | Trái NV | `+25°` (nâng ra ngoài (abduction 25°)) | 19,296 | 2,837 (10.945% / 60.068%) | 0 (0.0%) | 1,498 | 5 |
| (a) A-pose MV-02 | Phải NV | `0°` (tư thế nghỉ 0°) | 0 | 0 (0.0% / 0.0%) | 0 (0.0%) | 0 | 1 |
| (a) A-pose MV-02 | Phải NV | `-10°` (nâng ra ngoài (abduction 10°)) | 15,047 | 1,289 (4.939% / 27.661%) | 0 (0.0%) | 0 | 1 |
| (a) A-pose MV-02 | Phải NV | `+10°` (khép vào thân (adduction 10°)) | 16,275 | 49 (0.188% / 1.052%) | 577 (2.211%) | 0 | 1 |
| (a) A-pose MV-02 | Phải NV | `-25°` (nâng ra ngoài (abduction 25°)) | 19,341 | 2,462 (9.434% / 52.833%) | 0 (0.0%) | 1,256 | 1 |
| (a) A-pose MV-02 | Phải NV | `+25°` (khép vào thân (adduction 25°)) | 21,125 | 683 (2.617% / 14.657%) | 15,021 (57.556%) | 0 | 1 |
| (b) front đối chứng *(lỗi đảo trái/phải MediaPipe)* | Trái NV | `0°` (tư thế nghỉ 0°) | 0 | 0 (0.0% / 0.0%) | 0 (0.0%) | 0 | 11 |
| (b) front đối chứng | Trái NV | `-10°` (khép vào thân (adduction 10°)) | 5,562 | 1,340 (10.259% / 38.728%) | 13 (0.1%) | 0 | 11 |
| (b) front đối chứng | Trái NV | `+10°` (nâng ra ngoài (abduction 10°)) | 6,268 | 631 (4.831% / 18.237%) | 1,145 (8.766%) | 0 | 11 |
| (b) front đối chứng | Trái NV | `-25°` (khép vào thân (adduction 25°)) | 5,803 | 2,430 (18.604% / 70.231%) | 0 (0.0%) | 0 | 11 |
| (b) front đối chứng | Trái NV | `+25°` (nâng ra ngoài (abduction 25°)) | 7,559 | 688 (5.267% / 19.884%) | 6,994 (53.545%) | 0 | 11 |
| (b) front đối chứng | Phải NV | `0°` (tư thế nghỉ 0°) | 0 | 0 (0.0% / 0.0%) | 0 (0.0%) | 0 | 81 |
| (b) front đối chứng | Phải NV | `-10°` (nâng ra ngoài (abduction 10°)) | 5,176 | 224 (2.856% / 15.29%) | 286 (3.647%) | 0 | 81 |
| (b) front đối chứng | Phải NV | `+10°` (khép vào thân (adduction 10°)) | 4,912 | 474 (6.044% / 32.355%) | 86 (1.097%) | 0 | 81 |
| (b) front đối chứng | Phải NV | `-25°` (nâng ra ngoài (abduction 25°)) | 6,345 | 556 (7.09% / 37.952%) | 4,929 (62.854%) | 0 | 81 |
| (b) front đối chứng | Phải NV | `+25°` (khép vào thân (adduction 25°)) | 6,028 | 872 (11.12% / 59.522%) | 133 (1.696%) | 0 | 81 |
| (b) A-pose đối chứng | Trái NV | `0°` (tư thế nghỉ 0°) | 0 | 0 (0.0% / 0.0%) | 0 (0.0%) | 0 | 0 |
| (b) A-pose đối chứng | Trái NV | `-10°` (khép vào thân (adduction 10°)) | 5,399 | 6 (0.071% / 0.39%) | 224 (2.663%) | 0 | 0 |
| (b) A-pose đối chứng | Trái NV | `+10°` (nâng ra ngoài (abduction 10°)) | 4,913 | 504 (5.991% / 32.749%) | 0 (0.0%) | 0 | 0 |
| (b) A-pose đối chứng | Trái NV | `-25°` (khép vào thân (adduction 25°)) | 6,856 | 373 (4.434% / 24.237%) | 5,132 (61.001%) | 0 | 0 |
| (b) A-pose đối chứng | Trái NV | `+25°` (nâng ra ngoài (abduction 25°)) | 6,279 | 954 (11.34% / 61.988%) | 0 (0.0%) | 161 | 0 |
| (b) A-pose đối chứng | Phải NV | `0°` (tư thế nghỉ 0°) | 0 | 0 (0.0% / 0.0%) | 0 (0.0%) | 0 | 2 |
| (b) A-pose đối chứng | Phải NV | `-10°` (nâng ra ngoài (abduction 10°)) | 4,860 | 433 (5.114% / 28.393%) | 0 (0.0%) | 0 | 2 |
| (b) A-pose đối chứng | Phải NV | `+10°` (khép vào thân (adduction 10°)) | 5,290 | 13 (0.154% / 0.852%) | 168 (1.984%) | 0 | 2 |
| (b) A-pose đối chứng | Phải NV | `-25°` (nâng ra ngoài (abduction 25°)) | 6,259 | 837 (9.885% / 54.885%) | 0 (0.0%) | 88 | 2 |
| (b) A-pose đối chứng | Phải NV | `+25°` (khép vào thân (adduction 25°)) | 6,860 | 238 (2.811% / 15.607%) | 4,886 (57.706%) | 0 | 2 |

---

## 7. Kết luận từng vùng và đề xuất quyết định

| Vùng kiểm tra | Đánh giá trực quan & định lượng (`front` gốc vs `A-pose`) | Lợi thế thuộc về |
|---|---|---|
| **1. Tóc – cổ** | Cả hai tách sạch `hair`/`face`/`neck`/`torso`; `front` có `disputed = 1 px`, `A-pose` có `14 px` và phần dư khe tóc–cổ nhiều hơn theo tỷ lệ (`0,395%` vs `0,303%`), nhưng viền trắng quanh tóc trên nền tối tương đương/nhẹ hơn. | **Ngang nhau** (`front` ít `disputed` hơn) |
| **2. & 3. Vai / nách hai bên** | Tách đường may nách tốt ngang nhau ở trạng thái tĩnh. Khi nâng tay `±25°`, khe hở khớp vai **gần bằng nhau** (`9,4%–10,9%` vs `8,9%–10,4%`). Khi khép tay `±10°–25°`, A-pose giảm rõ rệt va chạm bất thường (`2,2%–2,8%` vs `6,0%–9,9%` ở `±10°`) và không bị cắt biên ở `±10°`. | **A-pose lợi thế ở va chạm khép tay & lề khung; ngang nhau ở khe hở nâng vai** |
| **4. Khuỷu tay** | Lệch khớp khuỷu so với mốc trực quan tương đương (`2,6%–2,8% H` vs `3,0%–3,1% H`). | **Ngang nhau** |
| **5. Giáp – cổ tay** | Cổ tay A-pose bám rất sát mốc trực quan (`0,15%–0,16% H`, trong ngưỡng bất định) so với `front` gốc (`0,85% H`). Tuy nhiên `A-pose MV-02` có mảnh rời đục ở cẳng tay (`5 px` trái, `1 px` phải) kéo theo khi xoay, còn `front` gốc có `0 px` đục (`apose_ctrl` giảm xuống `0 / 2 px`). | **Hỗn hợp** (`A-pose` tốt hơn về vị trí khớp cổ tay; `front` gốc sạch mảnh rời đục cẳng tay hơn) |
| **6. Bàn tay – ngón tay** | Cả hai đều `0 px` dính vào tà áo/đùi ở trạng thái tĩnh; trên nền tối A-pose nét ngón rõ hơn nhưng vẫn có viền sáng mảnh ~1 px. | **A-pose nhỉnh nhẹ** (cùng ảnh hưởng từ độ phân giải & nét vẽ Flow) |
| **7. Đai – tà trước / sau** | **Cả 4/4 bản đều gộp túi hông vào `belt`, gộp 2 chóp tà sau vào `hem` và còn vòng lặp `['hem', 'leg']`.** A-pose không giải quyết được lỗi này. | **Chưa bản nào giải quyết** (cần sửa quy tắc tách `rear_hem` ngắn) |
| **8. Khe chân – gối – ủng** | Trên nền tối, `A-pose` sạch hoàn toàn viền trắng dày trong khe giữa hai đùi (`5,65%` vs `11,33%` của `front` gốc). Ngược lại, `front` gốc có khớp gối cân xứng hơn (`0,75% H` vs `1,34% H`) và cẳng chân sạch mảnh rời đục hơn (`4 / 0 px` vs `17 / 6 px` của `A-pose MV-02`). | **Hỗn hợp** (`A-pose` thắng về tách nền khe chân; `front` gốc thắng về cân xứng gối & ít mảnh rời cẳng chân) |

**Đề xuất cuối cùng:** **GIỮ `front` M1 (`fixtures/front.png`) LÀM CHUẨN HIỆN TẠI (CHƯA THAY CHUẨN).** Không đủ căn cứ để thay chuẩn toàn bộ sang A-pose vì khe hở khớp vai khi nâng tay vẫn tương đương (phụ thuộc phục dựng vùng nách), vòng `hem–leg` vẫn tồn tại và xuất hiện mảnh rời đục ở `forearm`/`shin` ở `960×1600`. Nếu tiếp tục cải thiện ở giai đoạn sau, nên ưu tiên 3 điểm độc lập với tư thế đã lộ rõ trong MV-03: (1) khắc phục lỗi MediaPipe Pose đảo trái/phải khi đệm khung (đối chiếu DWPose/ViTPose), (2) tách `rear_hem` ngắn phía trên gối để xóa vòng `hem–leg`, và (3) lọc mảnh rời nhỏ ở `forearm`/`shin` trước khi xoay lớp.

---

## 8. Bằng chứng, ảnh kiểm tra và kết quả kiểm thử

- **Kiểm thử Python toàn dự án (`ANALYSIS_DIR=runs/auto/benchmark/geometry-e4597eea`):** **100/100 ca ĐẠT** trong `102,009s` (82 nền cũ + 7 MV-01 + 5 MV-02 + 6 MV-03). Log: [unittest.log](../../runs/mv-03/20261230-mv03-final/logs/unittest.log).
- **Kiểm thử tạm dừng, chống ghi đè và chạy tiếp thực tế:** [part1_pause.log](../../runs/mv-03/20261230-mv03-final/logs/part1_pause.log), [part2_refuse_overwrite.log](../../runs/mv-03/20261230-mv03-final/logs/part2_refuse_overwrite.log) (`REFUSE_EXIT=1`), [part3_resume_complete.log](../../runs/mv-03/20261230-mv03-final/logs/part3_resume_complete.log), [part4_clean_white_ctrl_resume.log](../../runs/mv-03/20261230-mv03-final/logs/part4_clean_white_ctrl_resume.log).
- **Dữ liệu máy đọc được & bảng tự sinh:**
  - [mv03_manifest.json](../../runs/mv-03/20261230-mv03-final/compare/mv03_manifest.json)
  - [mv03_tables.md](../../runs/mv-03/20261230-mv03-final/compare/mv03_tables.md)
  - [mv03_visual_checkmarks.json](../../configs/mv03_visual_checkmarks.json)
- **7 ảnh kiểm tra trực quan và thư mục mặt nạ lỗi xoay:**
  - 8 vùng song song độ phân giải gốc (không nhãn / có nhãn): [crops_8zones_native_unlabeled.png](../../runs/mv-03/20261230-mv03-final/compare/visuals/crops_8zones_native_unlabeled.png) · [crops_8zones_native_labeled.png](../../runs/mv-03/20261230-mv03-final/compare/visuals/crops_8zones_native_labeled.png)
  - 8 vùng song song đối chứng cùng chiều cao (không nhãn / có nhãn): [crops_8zones_ctrl_unlabeled.png](../../runs/mv-03/20261230-mv03-final/compare/visuals/crops_8zones_ctrl_unlabeled.png) · [crops_8zones_ctrl_labeled.png](../../runs/mv-03/20261230-mv03-final/compare/visuals/crops_8zones_ctrl_labeled.png)
  - Kiểm tra riêng mảnh rời `forearm`/`shin` & vòng `hem–leg`: [stray_and_hem_leg_audit.png](../../runs/mv-03/20261230-mv03-final/compare/visuals/stray_and_hem_leg_audit.png)
  - So sánh xoay chuỗi cánh tay `±25°` kèm mặt nạ lỗi (độ phân giải gốc / đối chứng): [rotation_native_compare.png](../../runs/mv-03/20261230-mv03-final/compare/visuals/rotation_native_compare.png) · [rotation_ctrl_compare.png](../../runs/mv-03/20261230-mv03-final/compare/visuals/rotation_ctrl_compare.png)
  - Mặt nạ lỗi mã hóa máy đọc được (`*_error_mask.png` và `*_error_overlay.png`): `runs/mv-03/20261230-mv03-final/compare/rotation_masks/`
