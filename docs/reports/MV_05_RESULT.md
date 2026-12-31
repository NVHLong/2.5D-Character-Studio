# Báo cáo MV-05 · Phục dựng vùng bị che bằng tham chiếu đa góc (Thử nghiệm có đối chứng A/B/C)

- **Trạng thái:** **CHỜ DUYỆT**
- **Thời điểm hoàn tất:** 2026-12-30
- **Thư mục chạy chính thức:** [`runs/mv-05/20261230-mv05-final/run_1`](file:///d:/2.5D-Character-Studio/runs/mv-05/20261230-mv05-final/run_1)
- **Môi trường thực thi:** CPU ngoại tuyến (`.venv\Scripts\python.exe`), không cài thêm gói, không gọi dịch vụ ngoài, không sửa Studio, không sửa pipeline cũ, không thay đổi `latest.json` chuẩn, chưa mở M2 hay commit.

---

## 1. Xác minh nguồn đầu vào, bất biến dữ liệu & quyền tham chiếu MV-04

Trước khi chạy phục dựng, quy trình tự động kiểm tra tồn tại, kích thước ảnh và chữ ký SHA-256 của toàn bộ nguồn chuẩn:

- **Manifest MV-04 fix2 (bắt buộc):** [`runs/mv-04/20261230-mv04-fix2/audit/mv04_manifest.json`](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-fix2/audit/mv04_manifest.json)
  - SHA-256 xác thực khớp 100%: `55ccabbb8fb8c747ef2442c2415e26923134296478980c2a5cc7bd857bff3c98`
- **Ma trận đối chiếu & mốc kiểm chứng MV-04:** [`part_view_matrix.json`](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-fix2/audit/part_view_matrix.json), [`checkmarks.json`](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-fix2/audit/checkmarks.json) và 4 ảnh Flow MV-01 chuẩn hóa (`front`, `back`, `left_side`, `right_side`).
- **Đích chuẩn ưu tiên (`front_m1`):** [`runs/m1/20261229-175700-78967/front/metadata.json`](file:///d:/2.5D-Character-Studio/runs/m1/20261229-175700-78967/front/metadata.json) (`349×887`, 18 lớp `layers/*.png` nguyên bản chưa bù + phần dư `residual`).
- **Đích đối chứng (`apose_mv02`):** [`runs/mv-02/20261230-mv02-final/run_apose/mv02_manifest.json`](file:///d:/2.5D-Character-Studio/runs/mv-02/20261230-mv02-final/run_apose/mv02_manifest.json) (`960×1600`, 18 lớp `export/layers/*.png` nguyên bản chưa bù + `export/residual.png`).
  - **Phạm vi đối chứng A-pose:** `apose_mv02` chỉ kiểm thử chuyển động ngoại tuyến bằng bộ xoay/ghép chuẩn hóa theo MV-03 (`0°, ±10°, ±25°`, xoay/dịch `rear_hem` và dang đùi `±10°, ±20°`); **chỉ nhánh `front_m1` được chạy kiểm chứng trực tiếp bằng Godot headless (`godot/m1.tscn --check`)** trên 3 nhánh cô lập (`A_split`, `B`, `C`), không sửa Studio.
- **Bảo toàn tệp nguồn & con trỏ `latest.json`:** `29/29` tệp bảo vệ (manifest MV-04, 4 ảnh Flow, 18 lớp gốc `front M1`, manifest `A-pose MV-02`, [`runs/auto/latest.json`](file:///d:/2.5D-Character-Studio/runs/auto/latest.json), [`runs/m1/latest.json`](file:///d:/2.5D-Character-Studio/runs/m1/latest.json)) có SHA-256 trước và sau chạy **giống hệt 100%** (`all_protected_files_unchanged = True`).
- **Cơ chế khóa quyền MV-04 (`automated_correspondence_pairs` > `regions_8_plan`):**
  - Với cả 2 vùng thử (`torso` chính diện từ `left_side`/`right_side` và mặt lót `rear_hem` từ `back`/`left_side`/`right_side`), mã nguồn **chỉ đọc mask nhị phân (1 kênh) và tọa độ mốc** để gợi ý hình dáng; **tuyệt đối không đọc kênh RGB ảnh Flow** (`rgb_read = False`).
  - 100% màu, ánh sáng và chất liệu của bản vá được tổng hợp từ chính bộ phận tương ứng trên ảnh đích thông qua cùng một bộ tô M1 (tái dùng `detect_boundary_rim`, `run_telea_rim_trimmed`, `evaluate_smear_guard`, `run_reflection_adapter` của M1-03; với `rear_hem` bật thêm cắt viền sáng mặt cắt `trim_bright_rim=True` giống hệt cho cả B và C để tránh lem viền vàng chữ V vào mặt lót tối).

---

## 2. Kết quả định lượng tự sinh từ `mv05_manifest.json`

Toàn bộ 5 bảng bên dưới được trích nguyên văn từ tệp tự sinh [`mv05_tables.md`](file:///d:/2.5D-Character-Studio/runs/mv-05/20261230-mv05-final/run_1/mv05_tables.md) (SHA-256 `d745bfa20ec71ba0a8486ba9911376848c2ca5a696031289aa31475d270666e1`, khớp byte-for-byte với `generate_mv05_markdown_tables(mv05_manifest.json)`).

### Bảng 1. Kiểm định quyền tham chiếu đa góc từ MV-04 (`automated_correspondence_pairs` ưu tiên hơn `regions_8_plan`)

| Đích (`bộ phận` · `bề mặt`) | Nguồn (`góc` · `bộ phận`) | Hình dáng | Màu | Họa tiết | Đọc RGB Flow? | Trạng thái |
|---|---|---|---|---|---|---|
| `forbidden_rear_hem_color_from_back` | `back` · `rear_hem` | Không | **CẤM** | **CẤM** | Không | `color_reference_forbidden_by_mv04` |
| `forbidden_torso_color_from_left_side` | `left_side` · `torso` | Không | **CẤM** | **CẤM** | Không | `color_reference_forbidden_by_mv04` |
| `rear_hem_from_back` | `back` · `rear_hem` | Có | **CẤM** | **CẤM** | Không | `allowed_shape_only_target_color` |
| `rear_hem_from_left_side` | `left_side` · `rear_hem` | Có | **CẤM** | **CẤM** | Không | `allowed_shape_only_target_color` |
| `rear_hem_from_right_side` | `right_side` · `rear_hem` | Có | **CẤM** | **CẤM** | Không | `allowed_shape_only_target_color` |
| `torso_left_axilla` | `left_side` · `torso` | Có | **CẤM** | **CẤM** | Không | `allowed_shape_only_target_color` |
| `torso_right_axilla` | `right_side` · `torso` | Có | **CẤM** | **CẤM** | Không | `allowed_shape_only_target_color` |

### Bảng 2. Vai / nách hai bên — So sánh A (chưa bù) vs B (ảnh đích) vs C (thêm gợi ý hình dáng đa góc)

| Đích | Bên & góc thử | Mẫu số (`|J_band|` / `|A_0|` px) | Hở `J_band` A (px / % `J_band`) | Hở `J_band` B (px / % `J_band`) | Hở `J_band` C (px / % `J_band`) | Lộ nền tự nhiên bị tô nhầm (B / C) | Sai khác 0° (A/B/C) | Δ mask C vs B (+/− px) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| `front_m1` | Trái nâng +25° | 1486 / 7860 | 812 (54.643%) | 409 (27.524%) | 343 (23.082%) | 0 / 0 | 0/0/0 | +273/-18 |
| `front_m1` | Phải nâng -25° | 1472 / 7930 | 696 (47.283%) | 361 (24.524%) | 333 (22.622%) | 0 / 0 | 0/0/0 | +291/-23 |
| `front_m1` | Trái nâng +10° | 1486 / 7860 | 425 (28.6%) | 204 (13.728%) | 222 (14.939%) | 0 / 0 | 0/0/0 | +273/-18 |
| `front_m1` | Phải nâng -10° | 1472 / 7930 | 370 (25.136%) | 198 (13.451%) | 221 (15.014%) | 0 / 0 | 0/0/0 | +291/-23 |
| `apose_mv02` | Trái nâng +25° | 4723 / 25920 | 2837 (60.068%) | 1200 (25.408%) | 955 (20.22%) | 0 / 0 | 0/0/0 | +1028/-75 |
| `apose_mv02` | Phải nâng -25° | 4660 / 26098 | 2462 (52.833%) | 1088 (23.348%) | 940 (20.172%) | 0 / 0 | 0/0/0 | +1035/-89 |
| `apose_mv02` | Trái nâng +10° | 4723 / 25920 | 1441 (30.51%) | 507 (10.735%) | 582 (12.323%) | 0 / 0 | 0/0/0 | +1028/-75 |
| `apose_mv02` | Phải nâng -10° | 4660 / 26098 | 1289 (27.661%) | 524 (11.245%) | 613 (13.155%) | 0 / 0 | 0/0/0 | +1035/-89 |

### Bảng 3. Tà sau `rear_hem` — Tách bảo toàn pixel & so sánh `A_split` vs `B` (1 ảnh) vs `C` (đường bao góc lưng)

| Đích | Tách lớp (mất/trùng/sai RGBA) | Vùng bù B / C (px) | Δ C vs B (+/− px) | Đùi trái +20° lộ nền (`A_split` → `B` → `C` px) | Đùi phải -20° lộ nền (`A_split` → `B` → `C` px) | Tà sau xoay +12° hở gần (`A_split` → `B` → `C` px) | Sai khác 0° |
|---|---|---|---|---:|---:|---:|---:|
| `front_m1` | 0/0/0 (`rear_hem`=1585 px) | 3944 / 13729 | +10460/-675 | 913 → 319 → 0 | 1460 → 428 → 0 | 781 → 395 → 311 | 0/0/0 |
| `apose_mv02` | 0/0/0 (`rear_hem`=5055 px) | 20309 / 43038 | +27337/-4608 | 5707 → 1092 → 16 | 2660 → 77 → 4 | 2845 → 1706 → 1916 | 0/0/0 |

### Bảng 4. Kiểm chứng chuyển động thực trong Godot (`godot/m1.tscn --check`, nhánh `front` cô lập, 7 lớp × 10 khung)

| Nhánh Godot (`front`) | Mã kiểm tra | Nghỉ 0° khớp? | Vi phạm bảo vệ? | Tổng hở gần `before` → `after` (px) | Đã lấp gần khớp (px) | Pixel bù lộ ra (px) |
|---|---|---|---:|---:|---:|---:|
| A_split (tách tà, chưa bù) | `M1_CHECK_OK 70` | Đạt | 0 | 26940 → 26940 | 0 | 0 |
| B (bù bằng ảnh đích) | `M1_CHECK_OK 70` | Đạt | 0 | 26940 → 18630 | 8310 | 10181 |
| C (thêm gợi ý hình dáng đa góc) | `M1_CHECK_OK 70` | Đạt | 0 | 26940 → 16032 | 10908 | 12326 |

### Bảng 5. Kiểm định vùng che giả (Holdout chống rò đáp án — 0 byte rò GT)

| Ca holdout | Đích · Bộ phận | Số px che | Rò GT (px) | Phản chiếu M1 MAE / PSNR | Bộ tô chung B/C MAE / PSNR | Nhảy đường nối (B/C vs GT) |
|---|---|---:|---:|---:|---:|---:|
| `front_torso_left_axilla` | `front_m1` · `torso` | 601 | 0 | 40.92 / 13.45 dB | 27.51 / 16.61 dB | 6.59 vs 11.73 |
| `front_torso_right_axilla` | `front_m1` · `torso` | 599 | 0 | 39.52 / 13.65 dB | 29.35 / 16.19 dB | 7.96 vs 19.71 |
| `front_left_arm_shoulder` | `front_m1` · `left_upper_arm` | 464 | 0 | 30.51 / 15.1 dB | 25.92 / 16.15 dB | 2.75 vs 4.42 |
| `front_right_arm_shoulder` | `front_m1` · `right_upper_arm` | 448 | 0 | 39.25 / 13.31 dB | 34.32 / 14.13 dB | 3.08 vs 6.56 |
| `front_rear_hem_inner_strip` | `front_m1` · `rear_hem` | 364 | 0 | 46.96 / 9.99 dB | 31.97 / 13.17 dB | 22.12 vs 6.16 |
| `apose_torso_left_axilla` | `apose_mv02` · `torso` | 2158 | 0 | 41.1 / 13.29 dB | 32.23 / 15.25 dB | 7.6 vs 11.94 |
| `apose_rear_hem_inner_strip` | `apose_mv02` · `rear_hem` | 1333 | 0 | 14.94 / 19.05 dB | 28.45 / 14.53 dB | 2.54 vs 2.54 |

---

## 3. Phân tích phép biến đổi cục bộ, thứ tự lớp cục bộ & kiểm tra trực quan

### 3.1. Phép biến đổi cục bộ và `Δ mask` thực sự do tham chiếu đa góc
- **Vùng 1 — Vai / nách hai bên (góc nghiêng cùng bên `left_side`/`right_side` -> ảnh đích):**
  - `front_m1`: trục dọc vai–đai có `scale_y = 0.5000` (trái, `offset_y = +7.00`, băng `y ∈ [187.0, 258.6]`) và `scale_y = 0.4803` (phải, `offset_y = +19.72`, băng `y ∈ [186.0, 256.3]`); bán kính bù đồng hướng B `r_torso_B = 11 px`, nắp khớp tay `r_arm_B = 9 px`; trần hình dáng C `r_joint_C_cap = 20 px`, `r_arm_C = 12 px`. Khác biệt mask thân C so với B: **`+273 / -18 px`** (trái) và **`+291 / -23 px`** (phải).
  - `apose_mv02`: `scale_y = 1.0335` (trái, `y ∈ [358.0, 491.8]`) và `scale_y = 1.0029` (phải, `y ∈ [358.0, 488.3]`); `r_torso_B = 20 px`, `r_joint_C_cap = 35 px`. Khác biệt mask thân C so với B: **`+1028 / -75 px`** (trái) và **`+1035 / -89 px`** (phải).
  - Toàn bộ nắp khớp tay `arm_mask_B/C` được giới hạn trong đĩa khớp vai quanh pivot vai (`dist_pivot <= 1.15 * r_joint`, `y <= sh_y + 0.45 * r_joint`) và nằm hoàn toàn bên trong pixel `alpha == 255` của `torso`, ngăn triệt để hiện tượng mẩu da thò ra dưới nách khi nâng tay `±25°` và giữ **`0 px` sai khác ở tư thế nghỉ `0°`**.
- **Vùng 2 — Tà sau `rear_hem` (tách khỏi `hem` trên bản sao + đường bao từ góc lưng `back`):**
  - Tách lớp bảo toàn tuyệt đối (`lost = 0`, `duplicate = 0`, `recombined_rgba_diff = 0`): `front_m1` tách `1585 px` (2 chóp tối sạch, không có mảnh rơi trên hông, tiếp xúc đùi trái `44 px`, đùi phải `68 px`, tà trước `93 px`); `apose_mv02` tách `5055 px` (`4523 px` `alpha >= 128`, tiếp xúc đùi trái `181 px`, đùi phải `166 px`, tà trước `292 px`).
  - Thứ tự cục bộ không vòng lặp: `hem_front (z=6) → left_thigh / right_thigh (z=3) → rear_hem (z=0)` (chỉ áp dụng cục bộ cho nhóm tà–đùi, không ép thứ tự toàn thân).
  - Biến đổi 2D cục bộ từ góc lưng (`belt_center → hem_rear_tip`): `front_m1` có `scale_x = scale_y = 0.5515, tx = -85.73, ty = -2.01` chiếu `15480 px` (`13642 px` nằm trong vùng che đục `alpha == 255`, tạo `Δ = +10460 / -675 px` so với B); `apose_mv02` có `scale_x = scale_y = 0.9758, tx = +21.64, ty = +54.59` chiếu `48673 px` (`42419 px` trong vùng che đục, tạo `Δ = +27337 / -4608 px` so với B).

### 3.2. Kiểm tra trực quan 5 bảng ảnh cận cảnh nền sáng / tối và bản đồ lỗi
- [`front_m1_axilla_ABC.png`](file:///d:/2.5D-Character-Studio/runs/mv-05/20261230-mv05-final/run_1/front_m1/visuals/front_m1_axilla_ABC.png) và [`apose_mv02_axilla_ABC.png`](file:///d:/2.5D-Character-Studio/runs/mv-05/20261230-mv05-final/run_1/apose_mv02/visuals/apose_mv02_axilla_ABC.png):
  - Không có lem da sang vải, không có mẩu da thò dưới nách, không có viền trắng trên cả nền sáng (`#F5F7FA`) lẫn nền tối (`#1A1E28`), không làm biến đổi họa tiết thêu vàng trên ngực, và `0 px` tô nhầm nền tự nhiên.
  - Ở `±25°`, C lấp đầy đặn hơn B dọc vòm nách nhưng vẫn còn phần rìa dưới nách mở tự nhiên (giới hạn hình học của lớp phẳng 2D xoay cứng không biến dạng mesh ngực).
- [`front_m1_rear_hem_ABC.png`](file:///d:/2.5D-Character-Studio/runs/mv-05/20261230-mv05-final/run_1/front_m1/visuals/front_m1_rear_hem_ABC.png) và [`apose_mv02_rear_hem_ABC.png`](file:///d:/2.5D-Character-Studio/runs/mv-05/20261230-mv05-final/run_1/apose_mv02/visuals/apose_mv02_rear_hem_ABC.png):
  - Cột 1 xác nhận 2 chóp tối tách sạch không mất/trùng pixel; cột 2–3 xác nhận màu mặt lót tối đồng đều, sạch không lem vệt sáng từ viền vàng chữ V và **0% hoa văn mặt lưng**.
  - Cột 4 → 5 → 6 cho thấy rõ tác dụng vượt trội của C khi đùi trái dang `+20°`: nền trắng/đen lộ hở phía sau đùi ở `A_split` (`913 px` / `5707 px`) và mới lấp một phần ở `B` (`319 px` / `1092 px`) được `C` phủ kín gần như hoàn toàn (`0 px` trên `front_m1` và `16 px` trên `apose_mv02`).
- [`holdout_benchmark_sheet.png`](file:///d:/2.5D-Character-Studio/runs/mv-05/20261230-mv05-final/run_1/visuals/holdout_benchmark_sheet.png):
  - Cả 7 ca đều đạt `0 px` rò đáp án GT. Bộ tô chung B/C tốt hơn phản chiếu M1 trên `6/7` ca; riêng ca `apose_rear_hem_inner_strip` có MAE lớn hơn (`28.45` vs `14.94`, dù nhảy đường nối bằng nhau `2.54 vs 2.54`) do dải holdout chứa phần rìa sáng sát đường cắt đùi trong khi chế độ cắt viền sáng chủ động thay bằng màu mặt lót tối để giữ sạch vùng khuất thật.

---

## 4. Đánh giá trung thực & khuyến nghị theo từng vùng

1. **Vùng 2 — Tà sau (`rear_hem`): ĐỀ XUẤT DÙNG `C` (tách lớp bảo toàn + đường bao hình dáng góc lưng + màu mặt lót 100% từ ảnh đích).**
   - **Cơ sở định lượng:** Giữ nguyên toàn bộ bất biến (`0/0/0` tách lớp, `0/0/0` sai khác nghỉ `0°`, `0` vi phạm bảo vệ trong Godot, không đọc RGB góc lưng), giảm triệt để nền lộ sau đùi khi dang `±20°` (`front_m1`: `913 → 319 → 0 px` trái và `1460 → 428 → 0 px` phải; `apose_mv02`: `5707 → 1092 → 16 px` và `2660 → 77 → 4 px`), giảm hở xoay tà sau `+12°` trên `front_m1` (`781 → 395 → 311 px`) và tăng lượng khe hở được lấp trong Godot thực (`8310 → 10908 px`, tức `+2598 px` so với `B`).
   - **Điểm trừ ghi nhận trung thực:** Trên `apose_mv02` khi xoay riêng tà sau `+12°`, `C` (`1916 px`) hở hơn `B` (`1706 px`) do đường bao góc lưng hẹp hơn phần mở rộng tròn của `B` ở rìa ngoài hông (`-4608 px`), nhưng tổng lợi ích trên chuyển động đùi thực tế áp đảo.
2. **Vùng 1 — Vai / nách hai bên: CHƯA ĐỀ XUẤT THAY MẶC ĐỊNH BẰNG `C` TRÊN MỌI GÓC — CHỈ DÙNG `C` CÓ ĐIỀU KIỆN CHO GÓC NÂNG LỚN (`±25°`), HOẶC GIỮ `B` LÀM ĐƯỜNG CƠ SỞ AN TOÀN.**
   - **Cơ sở trung thực:** Dù `C` thắng rõ `B` ở góc nâng lớn `±25°` trên cả 2 đích (`front_m1`: `409 → 343 px` trái, `361 → 333 px` phải; `apose_mv02`: `1200 → 955 px` trái, `1088 → 940 px` phải) với `0 px` tô nhầm nền tự nhiên và `0 px` sai khác `0°`, nhưng ở góc nâng nhỏ `±10°`, `C` lại hở nhiều hơn `B` nhẹ (`204 → 222`, `198 → 221` trên `front_m1`; `507 → 582`, `524 → 613` trên `apose_mv02`) do phần thon dưới nách cắt bỏ `-18 / -23 / -75 / -89 px` dọc mép dưới bắp tay so với `B`.
   - Do không thắng tuyệt đối trên mọi góc thử, MV-05 báo cáo trung thực sự đánh đổi này để Codex xem xét thay vì ép chọn `C` đại trà.

---

## 5. Kiểm thử tự động, lệnh chạy lại & bảng SHA-256

### 5.1. Kết quả kiểm thử
- **Bộ test đơn vị MV-05 ([`tests/test_mv05.py`](file:///d:/2.5D-Character-Studio/tests/test_mv05.py)):** 5/5 ĐẠT cả khi bật `PYTHONUTF8=1` (`0.455s`, `MV05_UTF8_EXIT=0`) lẫn khi chỉ dùng `-X utf8` không đặt `PYTHONUTF8`. Các ca kiểm tra gồm: thiếu/sai SHA-256 nguồn MV-04, cấm lấy màu/họa tiết, đảo bên trái/phải, ô khuất/sai vị trí/lỗi mốc liên góc tự lùi về 1 ảnh, chống rò đáp án GT (`0 byte`) và không vượt `allowed_mask`, tách `rear_hem` bảo toàn pixel không mảnh rơi (`<= 2` thành phần), và hậu kiểm toàn bộ `mv05_manifest.json` (`0 px` nghỉ `0°`, Godot 3 nhánh 0 vi phạm, tái sinh bảng khớp byte-for-byte).
- **Toàn bộ `unittest` (`ANALYSIS_DIR=runs/auto/benchmark/geometry-e4597eea`, không đặt `PYTHONUTF8`):** **`Ran 116 tests in 146.353s — OK` (`UNITTEST_EXIT=0`)**, log lưu tại [`unittest.log`](file:///d:/2.5D-Character-Studio/runs/mv-05/20261230-mv05-final/logs/unittest.log).
- **Chống ghi đè thư mục cũ:** Chạy lại vào `run_1` từ chối ghi đè đúng chuẩn (`FileExistsError`, `REFUSE_EXIT=1`, log tại [`refuse_overwrite.log`](file:///d:/2.5D-Character-Studio/runs/mv-05/20261230-mv05-final/logs/refuse_overwrite.log)).

### 5.2. Lệnh chạy lại đầy đủ (CPU ngoại tuyến, PowerShell 5.1)
```powershell
# 1. Chạy quy trình phục dựng MV-05 (tạo bản vá, tách lớp, đo A/B/C, holdout, xuất 3 nhánh Godot front cô lập)
.\.venv\Scripts\python.exe -B -X utf8 scripts\mv05_multiview_recovery.py --out-dir runs\mv-05\20261230-mv05-final\run_1 --skip-godot

# 2. Chạy kiểm chứng Godot headless thực trên 3 nhánh front cô lập (A_split, B, C)
D:\Godot_v4.7.2-stable_win64_console.exe --headless --path godot res://m1.tscn -- D:\2.5D-Character-Studio\runs\mv-05\20261230-mv05-final\run_1\godot_branches\branch_A_split --check
D:\Godot_v4.7.2-stable_win64_console.exe --headless --path godot res://m1.tscn -- D:\2.5D-Character-Studio\runs\mv-05\20261230-mv05-final\run_1\godot_branches\branch_B --check
D:\Godot_v4.7.2-stable_win64_console.exe --headless --path godot res://m1.tscn -- D:\2.5D-Character-Studio\runs\mv-05\20261230-mv05-final\run_1\godot_branches\branch_C --check

# 3. Đối soát 70 khung hình Godot mỗi nhánh, cập nhật manifest & tự sinh mv05_tables.md
.\.venv\Scripts\python.exe -B -X utf8 scripts\mv05_multiview_recovery.py --out-dir runs\mv-05\20261230-mv05-final\run_1 --verify-godot-only

# 4. Chạy toàn bộ 116 bài unittest
Remove-Item Env:PYTHONUTF8 -ErrorAction SilentlyContinue
$env:ANALYSIS_DIR='runs/auto/benchmark/geometry-e4597eea'
.\.venv\Scripts\python.exe -B -X utf8 -m unittest discover -s tests -v
```

### 5.3. Bảng chữ ký SHA-256 đầu ra & tệp bảo vệ

| Tệp | SHA-256 |
|---|---|
| [`processing/mv05_multiview_recovery.py`](file:///d:/2.5D-Character-Studio/processing/mv05_multiview_recovery.py) | `4b16677c88f0b491cf4ad98f3bcc7e4d3667fa85f0497134474b30f2297ad96c` |
| [`scripts/mv05_multiview_recovery.py`](file:///d:/2.5D-Character-Studio/scripts/mv05_multiview_recovery.py) | `e22ed7937bc9fd3cc8d3c61c9d8aea7c9691fd69a98af607d52f9d672d6171bb` |
| [`tests/test_mv05.py`](file:///d:/2.5D-Character-Studio/tests/test_mv05.py) | `3e49cf014ae02d47ef2b38928448bcdc7d38e042499fa8bf5040e6dace647cd5` |
| [`mv05_manifest.json`](file:///d:/2.5D-Character-Studio/runs/mv-05/20261230-mv05-final/run_1/mv05_manifest.json) | `1b334f33c1fff67fbcb5afabaefe51ff9bb2fb4d9c7f137ef1a65f41767b9d68` |
| [`mv05_tables.md`](file:///d:/2.5D-Character-Studio/runs/mv-05/20261230-mv05-final/run_1/mv05_tables.md) | `d745bfa20ec71ba0a8486ba9911376848c2ca5a696031289aa31475d270666e1` |
| [`front_m1_axilla_ABC.png`](file:///d:/2.5D-Character-Studio/runs/mv-05/20261230-mv05-final/run_1/front_m1/visuals/front_m1_axilla_ABC.png) | `7ecf281c63fdc743415ec5df0199266fae15e69680b013ce4878870c91b17c4d` |
| [`front_m1_rear_hem_ABC.png`](file:///d:/2.5D-Character-Studio/runs/mv-05/20261230-mv05-final/run_1/front_m1/visuals/front_m1_rear_hem_ABC.png) | `09fd2096124a916412a984df3b7651020d82a301c09fa6c39d6de616962c8d4a` |
| [`apose_mv02_axilla_ABC.png`](file:///d:/2.5D-Character-Studio/runs/mv-05/20261230-mv05-final/run_1/apose_mv02/visuals/apose_mv02_axilla_ABC.png) | `7f215365f495033bc86449bc33d731d147b317278c3d4566b3e6ddd9e4932349` |
| [`apose_mv02_rear_hem_ABC.png`](file:///d:/2.5D-Character-Studio/runs/mv-05/20261230-mv05-final/run_1/apose_mv02/visuals/apose_mv02_rear_hem_ABC.png) | `a68ef9d4faba01a90eaf086656d6b67d5c78109a901b436c3494aa2168a4cd99` |
| [`holdout_benchmark_sheet.png`](file:///d:/2.5D-Character-Studio/runs/mv-05/20261230-mv05-final/run_1/visuals/holdout_benchmark_sheet.png) | `ca69ffa9cf23867e5b88b0b9a8ed8595a01c703a2a971e7c68b615574c507f5e` |
| [`mv04_manifest.json` (nguồn, không đổi)](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-fix2/audit/mv04_manifest.json) | `55ccabbb8fb8c747ef2442c2415e26923134296478980c2a5cc7bd857bff3c98` |
| [`runs/auto/latest.json` (bảo vệ, không đổi)](file:///d:/2.5D-Character-Studio/runs/auto/latest.json) | `7f466e0ffd69778ab788a556354063bf41871a438c516944c85b806d713a9615` |
| [`runs/m1/latest.json` (bảo vệ, không đổi)](file:///d:/2.5D-Character-Studio/runs/m1/latest.json) | `44614e814becf82bcd4cbc8c36e04fb5ce248163f6ffba1f77c119fa91ccf085` |

---

**KẾT LUẬN TRẠNG THÁI:** **CHỜ DUYỆT** — Đã hoàn tất triển khai, kiểm chứng Godot thực trên 3 nhánh cô lập, kiểm định holdout chống rò đáp án, đối soát toàn bộ 116 bài `unittest` và dừng chờ Codex nghiệm thu.
