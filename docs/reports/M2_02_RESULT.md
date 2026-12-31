# Báo cáo M2-02 · Sửa đường nối khớp, viền dư và cắt khung trong Godot 4.7.2

- **Trạng thái:** **CHỜ DUYỆT**
- **Thời điểm hoàn tất:** 2026-12-30
- **Cảnh Godot thử nghiệm cô lập M2-02:** [`godot/m2_02_rig_front.tscn`](file:///d:/2.5D-Character-Studio/godot/m2_02_rig_front.tscn) + [`godot/m2_02_rig_front.gd`](file:///d:/2.5D-Character-Studio/godot/m2_02_rig_front.gd)
- **Thư mục chạy chính thức:** [`runs/m2-02/20261230-m2-02-final/run_1`](file:///d:/2.5D-Character-Studio/runs/m2-02/20261230-m2-02-final/run_1)
- **Môi trường thực thi:** CPU ngoại tuyến + Godot 4.7.2 (`OpenGL 3.3 Compatibility · Intel Iris Xe Graphics`), tiếp tục trên bản sao rig `front` 22 xương từ M2-01, giữ `B_full` đối chứng và thử `B_axilla_C_rear_hem` làm cấu hình chính (cùng `A_split` cho nền hình học), không đổi bản vá theo góc, không trộn A-pose, không sửa Studio / cảnh cũ (`m1.tscn`, `m1_mesh.tscn`, `m2_rig_front.tscn`, `studio.tscn`) / `latest.json` / dữ liệu chuẩn, chưa mở M2-03 hay commit.

---

## 1. Xác minh nguồn đầu vào & 3 nâng cấp kỹ thuật chính của M2-02

- **Xác thực nguồn & bảo toàn `40/40` tệp bảo vệ:** Khớp SHA-256 [`m2_01_manifest.json`](file:///d:/2.5D-Character-Studio/runs/m2-01/20261230-m2-01-final/run_1/m2_01_manifest.json) (`87741c5f8763d298f1448af0c5376c6444a9e2ec2cfb8eec2ad289fbf6402841`), [`mv05_manifest.json`](file:///d:/2.5D-Character-Studio/runs/mv-05/20261230-mv05-final/run_1/mv05_manifest.json) (`1b334f33c1fff67fbcb5afabaefe51ff9bb2fb4d9c7f137ef1a65f41767b9d68`), [`front/metadata.json`](file:///d:/2.5D-Character-Studio/runs/m1/20261229-175700-78967/front/metadata.json), chuỗi nâng hạ hai tay của Codex [`runs/review-m201-c83a/sweep/poses.json`](file:///d:/2.5D-Character-Studio/runs/review-m201-c83a/sweep/poses.json), cùng toàn bộ 40 tệp nguồn, cảnh cũ và `latest.json` (`all_protected_files_unchanged = True`).

### 1.1. Đủ khung chuyển động (`1:1`, không thu nhỏ nhân vật)
- Tính biên hình học AABB trực tiếp trên toàn bộ đỉnh mesh đã biến dạng qua **64 tư thế** (25 pose M2-01 + 14 pose gập/duỗi trung gian + 25 khung sweep của Codex): `min_x = -133.32` (tại `right_thigh_abduct_-20`), `max_x = 497.89` (tại `dual_arm_combo`), `min_y = 0.0`, `max_y = 887.0`.
- Cộng lề an toàn `24 px` bốn phía → **`SubViewport` mở rộng `1:1` kích thước `680 × 935`**, `RigOrigin` đặt tại **`offset = (158, 24)`**, tỷ lệ **`(1.0, 1.0)`**.
- **Phép đổi hai chiều & khung cắt chuẩn `349×887`:**
  - `canonical → expanded`: `(x_exp, y_exp) = (x_canon + 158, y_canon + 24)`
  - `expanded → canonical`: `(x_canon, y_canon) = (x_exp - 158, y_exp - 24)`
  - Khung cắt chuẩn bên trong ảnh mở rộng: `crop_rect = [158, 24, 349, 887]`.
- **Chứng minh 0 cắt hình bằng khung tham chiếu lớn hơn (`808 × 1063`, thêm `+64 px`/cạnh):** Trên cả 7 pose biên cực đại (`left/right_shoulder_±25`, `left/right_thigh_±20`, `left/right_knee_±25`, `dual_arm_combo`), số pixel lọt ra ngoài khung mở rộng `680×935` là **`0 px` trên 7/7 pose**. Sai khác bên trong tối đa `0–6 px` trên `635.800` pixel (`≤ 0.0009%`, do làm tròn float32 NDC của OpenGL khi chia cho `808` vs `680`, không có cắt hình).
- **Số pixel hợp lệ cứu được ngoài khung cũ `349×887`:** tới **`8.635 px`** (`left_thigh_abduct_+20`), **`7.376 px`** (`right_thigh_abduct_-20`), **`5.763 px`** (`dual_arm_combo`), **`4.657 px`** (`left_knee_+25`), **`3.226 px`** (`left_shoulder_+25`) — tất cả trước đây bị cắt cụt ở M2-01.

### 1.2. Đường nối khớp Khuỷu · Cổ tay · Gối (trọng số $C^1$ liên tục + 6 nắp khớp cục bộ chủ quản)
- **Căn lưới toàn cục `8 px` & trường trọng số liên tục $C^1$ qua đường nối khớp:** M2-01 có bước nhảy trọng số `0.30` ở khuỷu, `0.28` ở gối và `0.40` trọng số bàn tay tràn lên giáp cẳng tay. M2-02 căn lưới `8 px` toàn cục sao cho đỉnh biên lớp cha–con trùng tọa độ `(x, y)` tuyệt đối và dùng chung hàm trọng số $C^1$ qua mặt cắt khớp (khuỷu nằm hoàn toàn trong vùng da trần `s ∈ [-18, +18] px`, trên mép giáp da `y ≥ 336/340`; gối trên `s ∈ [-20, +20] px`). Sau chỉnh sửa:
  - Bước nhảy trọng số tại đường nối khuỷu trái/phải và gối trái/phải giảm từ `0.30 / 0.28` → **`0.0000`**!
  - Trọng số phi-cẳng-tay trên toàn bộ vùng giáp da cẳng tay trái/phải giảm từ `0.40` → **`0.0000`** (giáp tay cứng hoàn toàn, 0 méo, 0 lem da sang vải).
- **6 nắp khớp cục bộ theo lớp chủ quản (`allowed_masks/` + `patches/`):** `left/right_upper_arm_elbow` (nằm kín sau `forearm[α=255]` trên mép giáp `y ≤ 330/334`, màu 100% da bắp tay), `left/right_hand_wrist` (gắn cứng xương bàn tay, nằm kín sau ống giáp `forearm[α=255]` tại `z=95 < 100`, màu 100% da bàn tay), và `left/right_shin_knee` (nằm kín sau `thigh[α=255]` tại `z=22 < 30`, màu 100% vải vớ cẳng chân). Tất cả ẩn tuyệt đối khi nghỉ `0°` (`0 px` lộ).

### 1.3. Phân biệt viền trong lớp gốc với `residual` thật & gán không mất pixel
- **Phân biệt rõ hai nguồn viền:**
  1. **Viền sáng nằm ngay trong các lớp gốc (`in_layer_bright_fringe`):** `left_thigh` có `394` pixel bán trong suốt + `306` pixel đục sáng; `right_thigh` có `384` + `237`; `hair` có `2.590`; `left/right_boot` có `1.075 / 1.121`. Các pixel này thuộc lớp gốc, **di chuyển cùng đùi/tóc/ủng** và **KHÔNG bị xóa hàng loạt** (bảo toàn 0 pixel mất khi nghỉ).
  2. **Phần dư `residual` thật (`343 px` gốc):** Gán **`232 px`** có bằng chứng đơn nghĩa (`dist_1 ≤ 2.5 px` và khoảng cách đến lớp thứ hai cách ít nhất `1.5 px`: `hair 71`, `torso 38`, `left_shin 32`, `right_thigh 21`, `left_thigh 20`, `left_forearm 11`, `right_shin 10`, `right_boot 7`, `hem_front 6`, `right_forearm 4`, `neck 3`, `right_hand 3`, `left_boot 2`, `face/rear_hem/left_upper_arm/left_hand 1`) vào bản sao lớp chuyển động chủ quản; giữ nguyên **`111 px` bất định** (`110` điểm hòa tại biên tiếp xúc hai lớp như `hair↔torso/face/neck`, `hem↔thigh`, `boot↔shin`, cộng `1` pixel `α=1` cách `2.8 px`) trong `residual_uncertain` neo tại `root`. Bảo toàn tuyệt đối: `232 + 111 = 343`, **`0` mất, `0` trùng, `0` sai RGBA khi nghỉ**.

---

## 2. Kết quả định lượng tự sinh từ `m2_02_manifest.json` (174 khung hình Godot 4.7.2 GPU thật)

Toàn bộ 5 bảng bên dưới được trích nguyên văn từ tệp tự sinh [`m2_02_tables.md`](file:///d:/2.5D-Character-Studio/runs/m2-02/20261230-m2-02-final/run_1/m2_02_tables.md) (SHA-256 `ae28620f7597f79a4b0348b0c1d3e9cf59b7b78a6d8fecce04784ee49e45db41`, khớp byte-for-byte với `generate_m2_02_markdown_tables(m2_02_manifest.json)`).

### Bảng 1. Toàn vẹn tư thế nghỉ `0°`, khung mở rộng `1:1` và sức khỏe lưới xương M2-02 (Godot GPU thật)

| Cấu hình | Sai đục `α=255` vs gốc | Sai vs `SubViewport(reassembled)` | Pixel ngoài khung `349×887` lúc nghỉ | Trôi sau chu kỳ (px / xương) | Tam giác lật / suy biến / mất trọng số / biến đổi kép | Con theo cha / Bên kia yên |
|---|---:|---:|---:|---|---:|---|
| `A_split` | 0 | 0 | 0 | 0 px / 0.0 px | 0 / 0 / 0 / 0 | Đạt / Đạt |
| `B_full` | 0 | 0 | 0 | 0 px / 0.0 px | 0 / 0 / 0 / 0 | Đạt / Đạt |
| `B_axilla_C_rear_hem` | 0 | 0 | 0 | 0 px / 0.0 px | 0 / 0 / 0 / 0 | Đạt / Đạt |

### Bảng 2. Đường nối khớp Khuỷu · Cổ tay · Gối — Đối chứng M2-01 vs M2-02 (`B_axilla_C_rear_hem` & `B_full` khớp nhau)

| Pose khớp | Mẫu số cũ (px) | Hở vùng cũ M2-01 (px) | Hở vùng cũ M2-02 (px) | Hở đường nối sống đã di chuyển (`live_seam` / mẫu số) | Pixel hợp lệ cứu ngoài khung cũ | Cắt mép khung mở rộng |
|---|---:|---:|---:|---:|---:|---:|
| `left_elbow_+12` (Khuỷu trái gập nhẹ +12°) | 658 | — | 11 | 1 / 204 | 847 | 0 |
| `left_elbow_-12` (Khuỷu trái duỗi -12°) | 658 | — | 21 | 5 / 204 | 0 | 0 |
| `left_elbow_+25` (Khuỷu trái gập +25°) | 658 | 35 | 23 | 4 / 196 | 1824 | 0 |
| `right_elbow_-12` (Khuỷu phải gập nhẹ -12°) | 703 | — | 14 | 1 / 225 | 432 | 0 |
| `right_elbow_+12` (Khuỷu phải duỗi +12°) | 703 | — | 21 | 5 / 224 | 0 | 0 |
| `right_elbow_-25` (Khuỷu phải gập -25°) | 703 | 44 | 28 | 2 / 216 | 1275 | 0 |
| `left_wrist_+10` (Cổ tay trái gập +10°) | 525 | — | 24 | 9 / 210 | 55 | 0 |
| `left_wrist_-15` (Cổ tay trái duỗi -15°) | 525 | — | 32 | 14 / 209 | 0 | 0 |
| `left_wrist_+20` (Cổ tay trái gập +20°) | 525 | 55 | 44 | 15 / 206 | 315 | 0 |
| `right_wrist_-10` (Cổ tay phải gập -10°) | 494 | — | 20 | 8 / 199 | 0 | 0 |
| `right_wrist_+15` (Cổ tay phải duỗi +15°) | 494 | — | 31 | 11 / 198 | 0 | 0 |
| `right_wrist_-20` (Cổ tay phải gập -20°) | 494 | 45 | 36 | 11 / 195 | 47 | 0 |
| `left_knee_+10` (Gối trái gập nhẹ +10°) | 1321 | — | 8 | 1 / 378 | 995 | 0 |
| `left_knee_-10` (Gối trái duỗi -10°) | 1321 | — | 33 | 3 / 379 | 0 | 0 |
| `left_knee_+18` (Gối trái gập +18°) | 1321 | 64 | 14 | 2 / 372 | 3457 | 0 |
| `left_knee_+25` (Gối trái gập mạnh +25°) | 1321 | — | 19 | 3 / 363 | 4657 | 0 |
| `right_knee_-10` (Gối phải gập nhẹ -10°) | 1252 | — | 14 | 1 / 350 | 337 | 0 |
| `right_knee_+10` (Gối phải duỗi +10°) | 1252 | — | 24 | 2 / 352 | 0 | 0 |
| `right_knee_-18` (Gối phải gập -18°) | 1252 | 36 | 19 | 2 / 345 | 2194 | 0 |
| `right_knee_-25` (Gối phải gập mạnh -25°) | 1252 | — | 27 | 1 / 338 | 3806 | 0 |

### Bảng 3. Tổng hợp xấu nhất & tổng khe hở theo nhóm khớp (`A_split` vs `B_full` vs `B_axilla_C_rear_hem`)

| Nhóm khớp | Số pose | Tổng M2-01 (các pose trùng) | Tổng M2-02 `A_split` / `B_full` / `B+C` (vùng cũ) | Xấu nhất M2-02 `B+C` (vùng cũ) | Tổng / Xấu nhất đường nối sống (`live_seam` `B+C`) |
|---|---:|---:|---|---:|---:|
| Khuỷu (2 bên) | 6 | 79 → **51** | 118 / 118 / 118 | 28 (`right_elbow_-25`) | 18 / 5 |
| Cổ tay (2 bên) | 6 | 100 → **80** | 234 / 187 / 187 | 44 (`left_wrist_+20`) | 68 / 15 |
| Gối (2 bên) | 8 | 100 → **33** | 158 / 158 / 158 | 33 (`left_knee_-10`) | 15 / 3 |

### Bảng 4. Vai/Nách, Đùi, Tà trước/sau (gồm dịch tà `+9 px`) & Phối hợp hai tay (`B_full` vs `B_axilla_C_rear_hem`)

| Pose | Mẫu số (px) | `A_split` | `B_full` | `B_vai+C_ta` | M2-01 `B+C` | Pixel cứu ngoài khung `349×887` | Cắt khung mở rộng |
|---|---:|---:|---:|---:|---:|---:|---:|
| `left_shoulder_+10` (Vai trái nâng +10°) | 1486 | 433 | 205 | 205 | 205 | 1619 | 0 |
| `left_shoulder_+25` (Vai trái nâng +25°) | 1486 | 821 | 412 | 412 | 412 | 3226 | 0 |
| `right_shoulder_-10` (Vai phải nâng -10°) | 1472 | 374 | 197 | 197 | 197 | 811 | 0 |
| `right_shoulder_-25` (Vai phải nâng -25°) | 1472 | 703 | 366 | 366 | 367 | 2547 | 0 |
| `left_thigh_abduct_+20` (Đùi trái dang +20°) | 1004 | 973 | 322 | 0 | 0 | 8635 | 0 |
| `right_thigh_abduct_-20` (Đùi phải dang -20°) | 1735 | 1497 | 432 | 0 | 0 | 7376 | 0 |
| `hem_front_sway_+10` (Tà trước lắc +10°) | 3473 | 15 | 15 | 15 | 15 | 0 | 0 |
| `rear_hem_sway_+12` (Tà sau xoay riêng +12°) | 1168 | 768 | 382 | 304 | 304 | 0 | 0 |
| `rear_hem_sway_-12` (Tà sau xoay riêng -12°) | 1168 | 767 | 460 | 379 | 379 | 0 | 0 |
| `rear_hem_shift_+9` (Tà sau dịch riêng +9 px) | 1168 | 497 | 43 | 45 | 45 | 0 | 0 |
| `dual_arm_combo` (Phối hợp hai tay (vai±20° · khuỷu±18° · cổ tay±12°)) | 2 vai + 2 khuỷu | 1375 | 695 | 695 | 722 | 5763 | 0 |

### Bảng 5. Chứng minh không cắt hình bằng khung tham chiếu lớn hơn (`+64 px`/cạnh) & Chuỗi 25 khung Codex

| Kiểm định | Thông số chính | Kết quả |
|---|---|---|
| Khung mở rộng `680×935` vs tham chiếu `808×1063` (7 pose biên cực đại) | Offset `(158, 24)`, tỷ lệ `1:1` | Pixel lọt ra ngoài khung mở rộng: **`0`**, sai khớp bên trong: **`6`** |
| Chuỗi nâng hạ 25 khung Codex (`B_full`) | 11 cặp đối xứng · đỉnh · về nghỉ · lật/suy biến | Max lệch đối xứng: `0 px` · lệch đỉnh: `0 px` · trôi nghỉ: `0 px` · cứu ngoài khung cũ: `5763 px` · cắt khung mới: `0 px` |
| Chuỗi nâng hạ 25 khung Codex (`B_axilla_C_rear_hem`) | 11 cặp đối xứng · đỉnh · về nghỉ · lật/suy biến | Max lệch đối xứng: `0 px` · lệch đỉnh: `0 px` · trôi nghỉ: `0 px` · cứu ngoài khung cũ: `5763 px` · cắt khung mới: `0 px` |
| Phân loại `residual` (`343 px` gốc) | Gán lớp chuyển động / Bất định / Mất / Trùng | `232 px` gán · `111 px` bất định · `0/0` mất/trùng · vệt residual chân trái/phải sau dang 20°: `54→2` / `32→19 px` |

---

## 3. Kiểm tra trực quan 4 bảng ảnh & các đánh đổi / ca chưa đạt ghi nhận trung thực

- **4 bảng ảnh chụp trực tiếp từ `SubViewport` Godot 4.7.2 GPU (nền sáng `#F5F7FA` & nền tối `#1A1E28`):**
  1. Khung mở rộng `680×935` (`1:1`) & khung đỏ chuẩn `349×887` cũ: [`m2_02_expanded_frame_and_clip_rescue.png`](file:///d:/2.5D-Character-Studio/runs/m2-02/20261230-m2-02-final/run_1/visuals/m2_02_expanded_frame_and_clip_rescue.png)
  2. Đối chứng đường nối Khuỷu · Cổ tay · Gối (M2-01 trước vs M2-02 sau + bản đồ lấp xanh): [`m2_02_joints_before_after_M201_vs_M202.png`](file:///d:/2.5D-Character-Studio/runs/m2-02/20261230-m2-02-final/run_1/visuals/m2_02_joints_before_after_M201_vs_M202.png)
  3. Phân loại `residual`, xóa vệt chấm đứng yên sau chân & đối chứng tà sau (`B_full` vs `B+C`, gồm dịch `+9 px`): [`m2_02_residual_and_rear_hem_closeups.png`](file:///d:/2.5D-Character-Studio/runs/m2-02/20261230-m2-02-final/run_1/visuals/m2_02_residual_and_rear_hem_closeups.png)
  4. Chuỗi nâng hạ hai tay 25 khung của Codex: [`m2_02_codex_sweep_and_combo_sheet.png`](file:///d:/2.5D-Character-Studio/runs/m2-02/20261230-m2-02-final/run_1/visuals/m2_02_codex_sweep_and_combo_sheet.png)
- **Các giới hạn & ca chưa đạt ghi nhận trung thực (không tuyên bố hết hở toàn khớp):**
  1. **Cổ tay vẫn còn hở nhẹ đường nối sống (`8–15 px` ở `±10°..±20°`):** Do giữ giáp da cẳng tay cứng hoàn toàn (`0%` biến dạng giáp) và chỉ dùng nắp khớp cổ tay cục bộ sau ống giáp (`B/B+C` giảm tổng vùng cũ từ `234 → 187 px`, và so M2-01 từ `100 → 80 px`), mặt ngoài góc cổ tay vẫn còn một khe nhỏ `8–15 px` dọc mép ống giáp khi gập mạnh `±20°` (đánh đổi có chủ đích để bảo vệ mép giáp tay và tránh lem da sang da thuộc).
  2. **Vùng vai/nách & dịch tà sau `+9 px`:** Vai/nách dùng bản vá cố định `B` nên vẫn giữ `412 / 366 px` ở `±25°` (cộng `dual_arm_combo` giảm từ `722 → 695 px` nhờ khuỷu đã kín); dịch tà sau `+9 px` vẫn giữ chênh `2 px` nghiêng về `B_full` (`43 px` vs `45 px` của `B_axilla_C_rear_hem`), trong khi `B_axilla_C_rear_hem` vượt trội rõ rệt ở dang đùi (`0 vs 322/432 px`) và xoay tà sau (`304/379 vs 382/460 px`).
  3. **Viền sáng trong lớp đùi gốc (`left_thigh` / `right_thigh`) trên nền tối:** Như đã phân tách ở mục 1.3, vệt chấm đứng yên của `residual` sau đùi/gối đã được loại bỏ (`54→2` trên đùi trái dang 20°, các pixel còn lại thuộc lớp đang che chứ không phải vệt đứng yên), nhưng dải viền sáng sát mép trong đùi thuộc chính lớp `left_thigh.png`/`right_thigh.png` gốc vẫn hiện rõ trên nền tối khi đùi di chuyển (giữ nguyên để không phá bất biến 0 mất pixel gốc).
  4. **Sai khác OpenGL float32 NDC `0–6 px` giữa khung `680×935` và khung tham chiếu `808×1063`:** Không phải cắt hình (`0 px` lọt ngoài khung mở rộng trên 7/7 pose), chỉ là sai khác làm tròn subpixel biên trên lưới tam giác xoay khi đổi chiều viewport OpenGL.

---

## 4. Cách xem lại, lệnh tái lập, kiểm thử tự động & bảng SHA-256

### 4.1. Mở cảnh xem tương tác M2-02 (hiển thị khung mở rộng 1:1 + viền đỏ khung chuẩn `349×887`)
```powershell
D:\Godot_v4.7.2-stable_win64_console.exe --path godot res://m2_02_rig_front.tscn -- D:\2.5D-Character-Studio\runs\m2-02\20261230-m2-02-final\run_1\bundle
```

### 4.2. Lệnh tái lập toàn bộ M2-02 (CPU ngoại tuyến + Godot 4.7.2)
```powershell
# 1. Dựng bundle M2-02 (phân loại residual, 6 nắp khớp, trọng số C1, tính khung 1:1 680x935)
.\.venv\Scripts\python.exe -B -X utf8 scripts\m2_02_rig_polish.py --out-dir runs\m2-02\20261230-m2-02-final\run_1 --prepare-only

# 2. Godot GPU thật: 3 cấu hình x 39 pose = 117 ảnh + trace (M2_02_RIG_OK 117)
D:\Godot_v4.7.2-stable_win64_console.exe --path godot --windowed --resolution 240x240 --position -3000,-3000 res://m2_02_rig_front.tscn -- D:\2.5D-Character-Studio\runs\m2-02\20261230-m2-02-final\run_1\bundle --export-check D:\2.5D-Character-Studio\runs\m2-02\20261230-m2-02-final\run_1\godot_renders

# 3. Godot GPU thật: Chuỗi 25 khung nâng hạ hai tay của Codex (M2_02_SWEEP_OK 50)
D:\Godot_v4.7.2-stable_win64_console.exe --path godot --windowed --resolution 240x240 --position -3000,-3000 res://m2_02_rig_front.tscn -- D:\2.5D-Character-Studio\runs\m2-02\20261230-m2-02-final\run_1\bundle --export-sweep D:\2.5D-Character-Studio\runs\m2-02\20261230-m2-02-final\run_1\bundle\codex_sweep_poses.json D:\2.5D-Character-Studio\runs\m2-02\20261230-m2-02-final\run_1\godot_sweep

# 4. Godot GPU thật: Khung tham chiếu lớn hơn 808x1063 chứng minh 0 cắt hình (M2_02_REF_MARGIN_OK 7)
D:\Godot_v4.7.2-stable_win64_console.exe --path godot --windowed --resolution 240x240 --position -3000,-3000 res://m2_02_rig_front.tscn -- D:\2.5D-Character-Studio\runs\m2-02\20261230-m2-02-final\run_1\bundle --verify-ref-margin D:\2.5D-Character-Studio\runs\m2-02\20261230-m2-02-final\run_1\godot_ref_margin

# 5. Godot UI tự động (M2_02_UI_OK)
D:\Godot_v4.7.2-stable_win64_console.exe --path godot --windowed --resolution 1100x900 --position -3000,-3000 res://m2_02_rig_front.tscn -- D:\2.5D-Character-Studio\runs\m2-02\20261230-m2-02-final\run_1\bundle --check-ui

# 6. Đối soát 174 ảnh Godot, sinh 4 bảng ảnh đối chứng và m2_02_tables.md
.\.venv\Scripts\python.exe -B -X utf8 scripts\m2_02_rig_polish.py --out-dir runs\m2-02\20261230-m2-02-final\run_1 --verify-godot-only

# 7. Chạy toàn bộ 123 bài unittest
Remove-Item Env:PYTHONUTF8 -ErrorAction SilentlyContinue
$env:ANALYSIS_DIR='runs/auto/benchmark/geometry-e4597eea'
.\.venv\Scripts\python.exe -B -X utf8 -m unittest discover -s tests -v
```

### 4.3. Kết quả kiểm thử
- **4 lượt Godot GPU thật (0 cảnh báo rò tài nguyên):** [`godot_export_check.log`](file:///d:/2.5D-Character-Studio/runs/m2-02/20261230-m2-02-final/logs/godot_export_check.log) (`M2_02_RIG_OK 117`), [`godot_sweep.log`](file:///d:/2.5D-Character-Studio/runs/m2-02/20261230-m2-02-final/logs/godot_sweep.log) (`M2_02_SWEEP_OK 50`), [`godot_ref_margin.log`](file:///d:/2.5D-Character-Studio/runs/m2-02/20261230-m2-02-final/logs/godot_ref_margin.log) (`M2_02_REF_MARGIN_OK 7`), [`godot_ui_check.log`](file:///d:/2.5D-Character-Studio/runs/m2-02/20261230-m2-02-final/logs/godot_ui_check.log) (`M2_02_UI_OK`).
- **Kiểm thử đơn vị M2-02 ([`tests/test_m2_02.py`](file:///d:/2.5D-Character-Studio/tests/test_m2_02.py)):** 3/3 ĐẠT với `PYTHONUTF8=1` (`17.119s`, `M202_UTF8_EXIT=0`) gồm: kiểm tra bảo toàn `residual` & khứ hồi tọa độ hai chiều, tiêm lỗi sai offset, khung quá nhỏ cắt mesh, nhảy trọng số đường nối khớp, hồi quy độ cứng giáp tay, mất/trùng pixel `residual`, và hậu kiểm toàn bộ `m2_02_manifest.json` + `m2_02_tables.md`.
- **Chống ghi đè:** [`refuse_overwrite.log`](file:///d:/2.5D-Character-Studio/runs/m2-02/20261230-m2-02-final/logs/refuse_overwrite.log) (`FileExistsError`, `REFUSE_EXIT=1`).
- **Toàn bộ `unittest` (`ANALYSIS_DIR=runs/auto/benchmark/geometry-e4597eea`, không đặt `PYTHONUTF8`):** **`Ran 123 tests in 257.245s — OK` (`UNITTEST_EXIT=0`)**, log lưu tại [`unittest.log`](file:///d:/2.5D-Character-Studio/runs/m2-02/20261230-m2-02-final/logs/unittest.log).

### 4.4. Bảng chữ ký SHA-256 đầu ra & tệp bảo vệ

| Tệp | SHA-256 |
|---|---|
| [`processing/m2_02_rig_polish.py`](file:///d:/2.5D-Character-Studio/processing/m2_02_rig_polish.py) | `f5614810fd0daaa23a0bf596ccb90bf9cbdff199ce00d705f29b1f0f588d41f9` |
| [`scripts/m2_02_rig_polish.py`](file:///d:/2.5D-Character-Studio/scripts/m2_02_rig_polish.py) | `53fb5d976a256fb0d256585b25663cd2bff2eda83db6d588a3ee6c956eea09e4` |
| [`godot/m2_02_rig_front.tscn`](file:///d:/2.5D-Character-Studio/godot/m2_02_rig_front.tscn) | `72cc27729b757a56f544def7d4824941dd8a4d978c2016424e678d0f15b683b0` |
| [`godot/m2_02_rig_front.gd`](file:///d:/2.5D-Character-Studio/godot/m2_02_rig_front.gd) | `645f57bee808f7ccb4896dc29baaf90009b080e1e7e76456b7838bcc315d8b10` |
| [`tests/test_m2_02.py`](file:///d:/2.5D-Character-Studio/tests/test_m2_02.py) | `2ba79a084b900e5de93ac413f75406294efb22ba5c4d99df3a29c8d72ca504ea` |
| [`m2_02_manifest.json`](file:///d:/2.5D-Character-Studio/runs/m2-02/20261230-m2-02-final/run_1/m2_02_manifest.json) | `ec29dbacdd425ee48f8e13c4db32d732822f97ef0228050b56777c998b984ec1` |
| [`m2_02_tables.md`](file:///d:/2.5D-Character-Studio/runs/m2-02/20261230-m2-02-final/run_1/m2_02_tables.md) | `ae28620f7597f79a4b0348b0c1d3e9cf59b7b78a6d8fecce04784ee49e45db41` |
| [`rig_spec.json`](file:///d:/2.5D-Character-Studio/runs/m2-02/20261230-m2-02-final/run_1/bundle/rig_spec.json) | `2dd1158cf1b100e11d8162da04ca984cf602fc56ae6fd17221655eaccd445544` |
| [`meshes.json`](file:///d:/2.5D-Character-Studio/runs/m2-02/20261230-m2-02-final/run_1/bundle/meshes.json) | `4c1e5c4f7348735e8418421c77b3de4f8cc6c3f2a4da2aa8abf428a72860ab5b` |
| [`m2_02_expanded_frame_and_clip_rescue.png`](file:///d:/2.5D-Character-Studio/runs/m2-02/20261230-m2-02-final/run_1/visuals/m2_02_expanded_frame_and_clip_rescue.png) | `052592c5121258d6f07ae995722432d9c1f93e36e6717fecee45a5d5db11bfb7` |
| [`m2_02_joints_before_after_M201_vs_M202.png`](file:///d:/2.5D-Character-Studio/runs/m2-02/20261230-m2-02-final/run_1/visuals/m2_02_joints_before_after_M201_vs_M202.png) | `3ef6b1842305ed6197a29d1ffc0fd2badb870f0616d216c82aebdf0262e00ce1` |
| [`m2_02_residual_and_rear_hem_closeups.png`](file:///d:/2.5D-Character-Studio/runs/m2-02/20261230-m2-02-final/run_1/visuals/m2_02_residual_and_rear_hem_closeups.png) | `cbe3d112d3fb23efb1c03ed2e8e3995898223f230542032dfaf05c057065a618` |
| [`m2_02_codex_sweep_and_combo_sheet.png`](file:///d:/2.5D-Character-Studio/runs/m2-02/20261230-m2-02-final/run_1/visuals/m2_02_codex_sweep_and_combo_sheet.png) | `0a750c772bf42804cf3c1d579c7f473be040b8416dab6806c4e06e26849cce28` |
| [`m2_01_manifest.json` (bảo vệ, không đổi)](file:///d:/2.5D-Character-Studio/runs/m2-01/20261230-m2-01-final/run_1/m2_01_manifest.json) | `87741c5f8763d298f1448af0c5376c6444a9e2ec2cfb8eec2ad289fbf6402841` |
| [`mv05_manifest.json` (bảo vệ, không đổi)](file:///d:/2.5D-Character-Studio/runs/mv-05/20261230-mv05-final/run_1/mv05_manifest.json) | `1b334f33c1fff67fbcb5afabaefe51ff9bb2fb4d9c7f137ef1a65f41767b9d68` |
| [`runs/auto/latest.json` (bảo vệ, không đổi)](file:///d:/2.5D-Character-Studio/runs/auto/latest.json) | `7f466e0ffd69778ab788a556354063bf41871a438c516944c85b806d713a9615` |
| [`runs/m1/latest.json` (bảo vệ, không đổi)](file:///d:/2.5D-Character-Studio/runs/m1/latest.json) | `44614e814becf82bcd4cbc8c36e04fb5ce248163f6ffba1f77c119fa91ccf085` |

---

**KẾT LUẬN TRẠNG THÁI:** **CHỜ DUYỆT** — Đã hoàn tất M2-02 (khung chuyển động `1:1` `680×935` không cắt hình, trọng số $C^1$ & 6 nắp khớp chủ quản giảm rõ hở khuỷu/cổ tay/gối, phân loại & gán `residual` bảo toàn pixel, kiểm chứng 174 khung hình Godot 4.7.2 GPU thật gồm cả chuỗi 25 khung Codex, và 123/123 bài `unittest`), dừng chờ Codex nghiệm thu. Chưa mở M2-03 hay commit.
