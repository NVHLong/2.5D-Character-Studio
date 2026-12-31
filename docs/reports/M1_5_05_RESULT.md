# Báo cáo kết quả M1.5-05 · Phát hiện vùng có thể thiếu khi xoay lớp

- **Trạng thái:** **CHỜ DUYỆT**
- **Thời gian hoàn thành:** 2026-12-30
- **Thư mục bằng chứng M1.5-05:** `runs/m1-5-05/20261230-112050/`
- **Thư mục kiểm định M1-05 mới:** `runs/m1-05/20261230-112606/`
- **Phạm vi thực hiện:**
  1. Sửa triệt để lỗi mất bản nháp prompt chỉnh tay trong mục Bốn góc nhìn (đổi mẫu prompt & nút `Tạo lại mẫu`), giữ tương thích `studio-four-views.v1`.
  2. Bổ sung mô-đun phân tích vùng có thể thiếu khi xoay cứng một lớp ngay trong chế độ `Thử điểm xoay` (`pivot_test`), chạy hoàn toàn ngoại tuyến trên CPU với dữ liệu một ảnh (không yêu cầu bộ bốn góc nhìn).
  3. Cung cấp lớp phủ bật/tắt, chú giải màu và chữ, chọn vùng phóng tới, so sánh cùng góc giữa tâm gốc và tâm chỉnh, cảnh báo thiếu ngữ cảnh khi ẩn lớp/xem riêng, và xuất bằng chứng mask PNG đúng kích thước nguồn + JSON chi tiết (không ghi đè, không tự tô, không sửa mask gốc hay lịch sử điểm xoay).

---

## 1. Tệp thay đổi / bổ sung

| Tệp | Thay đổi |
|---|---|
| `godot/studio/four_views_workspace.gd` *(cập nhật)* | Bổ sung bản nháp theo từng mẫu prompt (`prompt_drafts: Dictionary`), đưa vào `_compute_fingerprint` và snapshot hoàn tác để cờ `is_dirty` luôn giữ đúng khi chuyển mẫu; lưu/đọc tùy chọn `prompt_drafts` nhưng vẫn tương thích hoàn toàn ngược với tệp `studio-four-views.v1` cũ không có khóa này; thêm `has_custom_prompt()`. |
| `godot/studio/rotation_gap_analyzer.gd` *(mới)* | Mô-đun `StudioRotationGapAnalyzer` (`schema_version: "studio-rotation-gap-analysis.v1"`): so sánh ảnh ghép 0° với ảnh ghép sau xoay trong tọa độ ảnh nguồn (quy ước `alpha > 0` là có nội dung, `alpha == 0` là nền trong suốt); tách biên tiếp giáp thực (`O && !A0`) thành biên khớp chính gần tâm xoay và biên lớp kề xa tâm; phân biệt 4 nhóm vùng hiển thị (`possible_missing_joint_gap`, `needs_review`, `newly_exposed_background`, `out_of_bounds_edge`) cùng thống kê tách riêng `occluded_by_other_layer_px` và `preexisting_transparent_px`; xuất `gap_mask.png` + `gap_analysis.json` vào thư mục phiên bản mới (không ghi đè). |
| `godot/studio/studio_canvas.gd` *(cập nhật)* | Bổ sung lớp phủ phân tích độc lập `set_analysis_overlay()` (không biến đổi ảnh gốc `pt_last_render.image`), khung đánh dấu vùng đang chọn, và `focus_on_rect()` để phóng tới & căn giữa vùng người dùng chọn. |
| `godot/studio/studio.gd` *(cập nhật)* | Thêm hộp thoại xác nhận khi bấm `Tạo lại mẫu` (`fv_regen_btn`) trên prompt chỉnh tay (Hủy giữ nguyên văn bản, mẫu chọn và cờ chưa lưu); tích hợp nút bật/tắt `Phân tích hở`, thẻ `PHÂN TÍCH VÙNG THIẾU KHI XOAY` (chú giải màu/chữ, thống kê & thời gian CPU, nút `So sánh 2 tâm`, nút `Xuất mask & JSON`, danh sách vùng bấm phóng tới, cảnh báo ngữ cảnh khi ẩn lớp/xem riêng); cập nhật/xóa kết quả cũ khi đổi góc, lớp, mẫu, tâm, trạng thái hiển thị; bổ sung bộ kiểm thử M1.5-05 trong `--check` và chụp ảnh giao diện thật `--capture-m1-5-05`. |
| `docs/reports/M1_5_05_RESULT.md` *(cập nhật)* | Báo cáo nghiệm thu M1.5-05. |

Không chỉnh sửa mô hình, `godot/project.godot`, trình xem cũ, dữ liệu chuẩn (`runs/m1/*`, `runs/m1-04/*`, `runs/m1-05/20261230-081800/`), các thư mục `runs/review*` của Codex hay thư mục dữ liệu người dùng (`runs/studio-projects/`, `runs/studio-four-views/`, `runs/studio-gap-exports/` đều không tồn tại).

---

## 2. Cách sử dụng

### 2.1. Bảo vệ bản nháp prompt chỉnh tay (Bốn góc nhìn)
- Trong chế độ **4 góc nhìn**, chỉnh sửa trực tiếp văn bản trong ô prompt (ví dụ ở mẫu `Bảng 2×2`).
- Khi đổi sang mẫu khác (ví dụ `Riêng góc Trước`) rồi quay lại `Bảng 2×2`, bản chỉnh tay của từng mẫu được tự động lưu nháp theo mẫu và giữ nguyên cờ chưa lưu (`CHƯA LƯU *`); khi bấm **Lưu bản mới** và mở lại, toàn bộ các bản nháp đã chỉnh đều được khôi phục.
- Khi bấm **Tạo lại mẫu** trên một prompt đang có nội dung chỉnh tay, Studio hỏi xác nhận: bấm **Hủy** giữ nguyên văn bản, mẫu chọn và trạng thái chưa lưu; bấm **Thay bằng mẫu chuẩn** để thay có chủ đích.

### 2.2. Lớp phủ phân tích vùng có thể thiếu & xuất bằng chứng (Thử điểm xoay)
1. Mở `RUN_STUDIO.bat` → chọn **Character** → chọn mẫu `Front` hoặc `Crossed` → chuyển chế độ **Thử xoay**.
2. Chọn lớp có tâm xoay ở cây lớp bên trái và xoay góc khác `0°` (kéo thanh trượt, nhập số độ hoặc bấm `Phát thử`).
3. Bật/tắt nút **Phân tích hở** ở thanh công cụ khung xem:
   - **BẬT:** hiển thị lớp phủ bán trong suốt theo 4 màu chú giải ở thẻ phải **PHÂN TÍCH VÙNG THIẾU KHI XOAY** (Đỏ cam `#ff4060`: Nghi thiếu ở chỗ nối; Vàng `#ffc76b`: Cần xem xét; Xanh lam `#4cc9f0`: Vùng vừa lộ nền tự nhiên; Tím `#d966ff`: Vùng vượt biên ảnh), tách riêng số pixel `Lớp khác đã che kín` và `Vốn trong suốt`.
   - **TẮT:** tắt hoàn toàn lớp phủ và bỏ qua bước phân tích mỗi khung để trả lại ảnh RGBA khớp từng byte với M1.5-03 cùng tốc độ dựng thô CPU.
4. Bấm vào từng dòng trong **Danh sách vùng** ở cột phải để phóng tới đúng vùng trên khung xem, xem diện tích pixel, khung tọa độ, tâm vùng và lý do đánh dấu.
5. Bấm **So sánh 2 tâm** để đối chiếu trực tiếp số đo cùng góc giữa tâm gốc chuẩn và tâm đã chỉnh; đổi qua lại hai tâm bằng ô chọn `Tâm đã chỉnh / Tâm gốc chuẩn` ở thanh dưới (giữ nguyên góc, zoom, vị trí).
6. Bấm **Xuất mask & JSON** để ghi ra thư mục phiên bản mới trong `runs/studio-gap-exports/<export_id>/` gồm `gap_mask.png` (đúng kích thước ảnh nguồn) và `gap_analysis.json` (không ghi đè tệp cũ).

---

## 3. Kết quả kiểm thử và đối chiếu

### 3.1. Sửa bảo vệ bản nháp prompt chỉnh tay
- Chạy lại trực tiếp kịch bản của Codex `runs/review-views-95020e1b/prompts.gd` (chế độ `fresh`):
  - `edited=true dirty=true`
  - `after return: retained=true dialog=false dirty=true undo=true` (khắc phục hoàn toàn lỗi cũ `retained=false dirty=false`).
- Trong `--check` (`m1_5_05.subchecks.prompt_draft_protection = true`): kiểm chứng đủ luồng sửa `sheet_2x2` → đổi `single_front` (giữ `dirty=true`) → sửa nháp `single_front` → quay lại `sheet_2x2` (khôi phục bản sửa) → bấm `Tạo lại mẫu` rồi **Hủy** (giữ nguyên nội dung, mẫu chọn và `dirty=true`) → lưu và nạp lại (giữ cả 2 nháp) → bấm `Tạo lại mẫu` rồi **Xác nhận** (thay có chủ đích) → nạp tệp `studio-four-views.v1` cũ không có trường `prompt_drafts` vẫn hợp lệ 100%.

### 3.2. Sai số trên 5 ca thử tổng hợp có đáp án độc lập (Ground Truth)
Dùng bộ ảnh tổng hợp `120 × 140` biết trước đáp án giải tích độc lập (`m1_5_05.synthetic_ground_truth`, đạt **5/5**):

| Ca thử tổng hợp | Kết quả đo | Đánh giá so với đáp án độc lập |
|---|---|---|
| **Ca 2A · Khe hở tại khớp + khoảng trống tự nhiên + nền vốn trong suốt** (Thân `[30..89, 20..59]`, Tay `[45..74, 60..124]`, tâm `(60, 60)`, `+25°`) | **Đúng (TP) = 47 px**, **Báo nhầm (FP) = 0 px**, **Bỏ sót (FN) = 1 px** (`Precision = 1.0000`, `Recall = 0.9792`); khoảng trống tự nhiên nhận đúng **873 / 873 px (100%)**; nền vốn trong suốt báo nhầm **0 px** | Đạt; tách chính xác nêm hở tại khớp khỏi khoảng nền lộ tự nhiên dọc thân tay (1 px FN nằm đúng biên lượng tử hóa điểm tròn) |
| **Ca 2B · Lớp che kín** (Thêm phần phục dựng thân nằm sau vai `[45..74, 60..75]`, `+25°`) | `possible_missing_joint_gap_px = 0`, `occluded_by_other_layer_px = 82` | Đạt; lớp phía sau che kín nên không báo nhầm vùng thiếu |
| **Ca 2C · Vượt biên ảnh** (Chi sát mép trái `[2..31, 40..104]`, tâm `(16, 40)`, `+35°`) | `oob_clipped_opaque_px = 1.050 px`, `out_of_bounds_edge_px = 52 px` | Đạt; ghi nhận đầy đủ pixel opaque vượt biên và đánh dấu mép biên ảnh |
| **Ca 2D · Thiếu ngữ cảnh (ẩn lớp thân trên Ca 2A)** | `context_limited = true`, `possible_missing_joint_gap_px = 0`, `needs_review_px = 222 px` | Đạt; không kết luận chắc chắn thiếu khi ẩn lớp kề, chuyển sang `Cần xem xét` kèm cảnh báo |
| **Ca 2E · Góc `0°` & tắt lớp phủ** | `regions = 0`, `total_newly_exposed_px = 0`; ảnh tắt lớp phủ khớp từng byte RGBA với M1.5-03 | Đạt |

### 3.3. Nhận xét riêng trên ảnh nhân vật thật (`front` & `crossed`)
*(Lưu ý trung thực: ảnh thật chưa có nhãn giải phẫu vùng thiếu, các số đo dưới đây là quan sát hình học 2D của phép quay cứng 1 lớp trên ảnh ghép M1, không suy diễn thành độ chính xác giải phẫu.)*

| Trường hợp thử | Tâm | Góc | Nghi thiếu chỗ nối (px) | Cần xem xét (px) | Vừa lộ nền (px) | Vượt biên (px) | Số vùng | Thời gian phân tích (ms) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| `front.left_upper_arm` (gốc) | `(245, 203)` | `-25°` | 753 | 95 | 1.258 | 0 | 11 | 11,94 |
| `front.left_upper_arm` (chỉnh) | `(261, 191)` | `-25°` | 1.104 | 89 | 1.257 | 0 | 6 | 14,48 |
| `front.left_upper_arm` (gốc) | `(245, 203)` | `+25°` | 47 | 78 | 1.978 | 0 | 5 | 14,51 |
| `front.left_upper_arm` (chỉnh) | `(261, 191)` | `+25°` | 0 | 126 | 2.326 | 0 | 4 | 15,61 |
| `crossed.rear_hem` (gốc) | `(113, 470)` | `-20°` | 343 | 66 | 8.435 | 0 | 6 | 41,35 |
| `crossed.rear_hem` (chỉnh) | `(125, 458)` | `-20°` | 580 | 63 | 9.038 | 0 | 5 | 56,12 |
| `crossed.rear_hem` (gốc) | `(113, 470)` | `+20°` | 821 | 10 | 8.003 | 572 (biên 87) | 9 | 46,31 |
| `crossed.rear_hem` (chỉnh) | `(125, 458)` | `+20°` | 970 | 23 | 8.684 | 897 (biên 122) | 10 | 45,05 |

- **Quan sát trực quan:** Ở `front.left_upper_arm` góc `-25°`, lớp phủ tách rõ khe hở vùng nách/vai (đỏ cam), chỗ tách với cẳng tay tĩnh xa tâm (vàng — `Cần xem xét`) và phần nền trống bên ngoài bắp tay (xanh lam). Ở góc `+25°` với tâm chỉnh `(261, 191)`, cánh tay xoay ép vào thân trên nên khe nách không lộ (`0 px`), phần tách khuỷu tay báo `Cần xem xét` (`126 px`). Ở `crossed.rear_hem` góc `+20°`, tà sau chạm và vượt mép trái khung ảnh (`572 px` với tâm gốc, `897 px` với tâm chỉnh), đồng thời lộ khe hở sát hông/eo (đỏ cam) và dải quét tà tự nhiên bên dưới (xanh lam).
- **Đối chiếu độc lập bằng Python Pillow giữa PNG xuất và JSON:** Khớp **100%** kích thước ảnh nguồn (`349×887` cho `front`, `329×887` cho `crossed`), **0** pixel màu lạ, và khớp chính xác từng pixel giữa 4 màu của `gap_mask.png`, `counts.*` và tổng `area_px` các vùng trong `gap_analysis.json`. Thử xuất lần 2 tạo riêng thư mục `v002`, không ghi đè `v001`.
- **Thời gian cập nhật CPU (30 khung liên tiếp trên `front.left_upper_arm`):**
  - **Tắt lớp phủ:** trung bình **8,04 ms**, p95 **11,26 ms**.
  - **Bật lớp phủ:** trung bình **21,10 ms**, p95 **27,92 ms**.

### 3.4. Giao diện thực tế & hồi quy toàn hệ thống
| Bài kiểm tra | Kết quả |
|---|---|
| Godot headless `--check` | **ĐẠT 12/12** nhóm kiểm định (`0` `SCRIPT ERROR`, `0` `Parse Error`) |
| Giao diện thật M1.5-05 (`1280×720` & `1920×1080`) | **ĐẠT 8/8 ảnh** (`0` chồng lấn, `0` tràn khung, kiểm tra trực quan đầy đủ) |
| Hồi quy giao diện M1.5-01 / M1.5-02 / M1.5-03 / M1.5-04 | **ĐẠT 9/9, 9/9, 10/10, 6/6** (`CAP_EXITS=0,0,0,0`) |
| `RUN_STUDIO.bat --check` | **ĐẠT** (mã thoát `0`) |
| 3 tệp lỗi Codex (`no-total`, `no-flips`, `incomplete`) | **3/3 trả mã thoát `1`** |
| Python `unittest` (`ANALYSIS_DIR=runs/auto/benchmark/geometry-e4597eea`) | **82/82 ĐẠT** (`102,606s`) |
| `RUN_M1_VALIDATION.bat --out-dir runs\m1-05\20261230-112606` | **ĐẠT** (`hard_gates_passed: true`, **444/444 PNG** khớp từng byte, **2.410** tư thế, **0** lật, **0** suy biến, `faults_caught: true`) |
| Độ sạch thư mục người dùng | `runs/studio-projects`: `False`, `runs/studio-four-views`: `False`, `runs/studio-gap-exports`: `False` |

---

## 4. Lệnh tái lập

```powershell
# 1. Kiểm thử Godot headless toàn diện (bao gồm M1.5-05: prompt guard, 5 ca đáp án độc lập, front/crossed, xuất PNG/JSON, benchmark CPU)
& 'D:\Godot_v4.7.2-stable_win64_console.exe' --headless --path 'd:\2.5D-Character-Studio\godot' 'res://studio/studio.tscn' -- --root 'd:\2.5D-Character-Studio' --check 'd:\2.5D-Character-Studio\runs\m1-5-05\20261230-112050\check' --corrupt-m1 'd:\2.5D-Character-Studio\runs\m1-5-05\20261230-112050\corrupt_m1' --corrupt-m1-04 'd:\2.5D-Character-Studio\runs\m1-5-05\20261230-112050\corrupt_m1_04' --projects-dir 'd:\2.5D-Character-Studio\runs\m1-5-05\20261230-112050\check\tmp_projects' --four-views-dir 'd:\2.5D-Character-Studio\runs\m1-5-05\20261230-112050\check\tmp_four_views' --gap-export-dir 'd:\2.5D-Character-Studio\runs\m1-5-05\20261230-112050\check\tmp_gap_exports'

# 2. Chạy lại kịch bản kiểm thử bản nháp prompt của Codex
& 'D:\Godot_v4.7.2-stable_win64_console.exe' --headless --path 'd:\2.5D-Character-Studio\godot' -s 'd:\2.5D-Character-Studio\runs\review-views-95020e1b\prompts.gd' -- fresh

# 3. Chụp ảnh giao diện thật M1.5-05 ở 1280x720 và 1920x1080
& 'D:\Godot_v4.7.2-stable_win64_console.exe' --path 'd:\2.5D-Character-Studio\godot' 'res://studio/studio.tscn' -- --root 'd:\2.5D-Character-Studio' --capture-m1-5-05 'd:\2.5D-Character-Studio\runs\m1-5-05\20261230-112050\screenshots_m1_5_05' --gap-export-dir 'd:\2.5D-Character-Studio\runs\m1-5-05\20261230-112050\screenshots_m1_5_05\tmp_gap_exports'

# 4. Hồi quy RUN_STUDIO.bat, Python unittest và M1-05
$env:SCAN_NO_PAUSE='1'; .\RUN_STUDIO.bat --check 'd:\2.5D-Character-Studio\runs\m1-5-05\20261230-112050\bat_check'
$env:ANALYSIS_DIR='runs/auto/benchmark/geometry-e4597eea'; .\.venv\Scripts\python.exe -m unittest discover -s tests -v
$env:SCAN_NO_PAUSE='1'; .\RUN_M1_VALIDATION.bat --out-dir runs\m1-05\20261230-112606
```

---

## 5. Giới hạn

- Phân tích dựa trên hình học 2D của phép quay cứng từng lớp đơn lẻ trong `pivot_preview.gd` (so sánh ảnh ghép 0° và ảnh ghép sau xoay); không mô phỏng chuỗi xương đa khớp, biến dạng lưới mềm hay ngữ nghĩa giải phẫu.
- Khi quay lớp cha (ví dụ `left_upper_arm`), lớp con (`left_forearm`) giữ tĩnh nên chỗ tách ở đầu xa tâm chỉ được đánh dấu `Cần xem xét` để người dùng đánh giá, không quy kết là thiếu hình.
- Khi người dùng ẩn bớt lớp hoặc bật xem riêng (`Solo`), thiếu ngữ cảnh lớp kề nên vùng gần tâm xoay chỉ đánh dấu `Cần xem xét` kèm cảnh báo rõ.
- Trên lớp diện tích lớn như `crossed.rear_hem`, thời gian phân tích CPU khi bật lớp phủ vào khoảng ~41–56 ms/khung; tắt lớp phủ trả lại tốc độ dựng gốc (~8 ms/khung).
- Chức năng xuất chỉ ghi bằng chứng mask PNG + JSON; không tự tô, không sửa mask nguồn, không gửi dữ liệu ra ngoài, không hợp nhất đa góc và chưa mở M2.

---

## 6. Liên kết bằng chứng

- **Báo cáo kiểm thử headless (12/12):** [studio_check.json](../../runs/m1-5-05/20261230-112050/check/studio_check.json) | [headless_check.log](../../runs/m1-5-05/20261230-112050/logs/headless_check.log)
- **Kiểm chứng kịch bản prompt Codex:** [codex_prompts_repro_fresh.log](../../runs/m1-5-05/20261230-112050/logs/codex_prompts_repro_fresh.log)
- **Bằng chứng xuất PNG & JSON (đã đối chiếu độc lập từng pixel):**
  - Front `left_upper_arm` (`+25°`, tâm chỉnh): [gap_analysis.json](../../runs/m1-5-05/20261230-112050/check/tmp_gap_exports/20261230-112329-front-left_upper_arm-edited-pos25p0-v001/gap_analysis.json) | [gap_mask.png](../../runs/m1-5-05/20261230-112050/check/tmp_gap_exports/20261230-112329-front-left_upper_arm-edited-pos25p0-v001/gap_mask.png)
  - Crossed `rear_hem` (`+20°`, tâm chỉnh): [gap_analysis.json](../../runs/m1-5-05/20261230-112050/check/tmp_gap_exports/20261230-112331-crossed-rear_hem-edited-pos20p0-v001/gap_analysis.json) | [gap_mask.png](../../runs/m1-5-05/20261230-112050/check/tmp_gap_exports/20261230-112331-crossed-rear_hem-edited-pos20p0-v001/gap_mask.png)
- **Ảnh chụp giao diện thực tế M1.5-05 (1280×720 & 1920×1080):** [m1_5_05_capture_report.json](../../runs/m1-5-05/20261230-112050/screenshots_m1_5_05/m1_5_05_capture_report.json)
  - [1280x720_front_arm_edited_pos25_overlay.png](../../runs/m1-5-05/20261230-112050/screenshots_m1_5_05/1280x720_front_arm_edited_pos25_overlay.png)
  - [1280x720_front_arm_edited_neg25_region_zoom.png](../../runs/m1-5-05/20261230-112050/screenshots_m1_5_05/1280x720_front_arm_edited_neg25_region_zoom.png)
  - [1280x720_crossed_hem_edited_pos20_overlay.png](../../runs/m1-5-05/20261230-112050/screenshots_m1_5_05/1280x720_crossed_hem_edited_pos20_overlay.png)
  - [1280x720_front_arm_hidden_torso_context.png](../../runs/m1-5-05/20261230-112050/screenshots_m1_5_05/1280x720_front_arm_hidden_torso_context.png)
  - [1280x720_front_arm_overlay_off.png](../../runs/m1-5-05/20261230-112050/screenshots_m1_5_05/1280x720_front_arm_overlay_off.png)
  - [1920x1080_front_arm_edited_pos25_overlay.png](../../runs/m1-5-05/20261230-112050/screenshots_m1_5_05/1920x1080_front_arm_edited_pos25_overlay.png)
  - [1920x1080_front_arm_edited_neg25_region_zoom.png](../../runs/m1-5-05/20261230-112050/screenshots_m1_5_05/1920x1080_front_arm_edited_neg25_region_zoom.png)
  - [1920x1080_crossed_hem_edited_pos20_overlay.png](../../runs/m1-5-05/20261230-112050/screenshots_m1_5_05/1920x1080_crossed_hem_edited_pos20_overlay.png)
- **Hồi quy & kiểm định hệ thống:**
  - [run_studio_bat_check.log](../../runs/m1-5-05/20261230-112050/logs/run_studio_bat_check.log)
  - [codex_3_fixtures.log](../../runs/m1-5-05/20261230-112050/logs/codex_3_fixtures.log)
  - [reg_cap_01.log](../../runs/m1-5-05/20261230-112050/logs/reg_cap_01.log) | [reg_cap_02.log](../../runs/m1-5-05/20261230-112050/logs/reg_cap_02.log) | [reg_cap_03.log](../../runs/m1-5-05/20261230-112050/logs/reg_cap_03.log) | [reg_cap_04.log](../../runs/m1-5-05/20261230-112050/logs/reg_cap_04.log)
  - [unittest.log](../../runs/m1-5-05/20261230-112050/logs/unittest.log)
  - [m1_05_validation.json](../../runs/m1-05/20261230-112606/m1_05_validation.json) | [m1_05_validation.log](../../runs/m1-5-05/20261230-112050/logs/m1_05_validation.log)
