# Báo cáo M2-01 · Gắn xương thử nghiệm (`Skeleton2D` / `Bone2D` / `Polygon2D`) cho `front` trong Godot 4.7.2

- **Trạng thái:** **CHỜ DUYỆT**
- **Thời điểm hoàn tất:** 2026-12-30
- **Cảnh Godot thử nghiệm cô lập:** [`godot/m2_rig_front.tscn`](file:///d:/2.5D-Character-Studio/godot/m2_rig_front.tscn) + [`godot/m2_rig_front.gd`](file:///d:/2.5D-Character-Studio/godot/m2_rig_front.gd)
- **Thư mục chạy chính thức:** [`runs/m2-01/20261230-m2-01-final/run_1`](file:///d:/2.5D-Character-Studio/runs/m2-01/20261230-m2-01-final/run_1)
- **Môi trường thực thi:** CPU ngoại tuyến + Godot 4.7.2 (`OpenGL 3.3 Compatibility · Intel Iris Xe Graphics`), không cài thêm gói, không sửa Studio / benchmark / cảnh cũ (`m1.tscn`, `m1_mesh.tscn`, `studio.tscn`) / `latest.json` / dữ liệu chuẩn, chưa mở M2-02 hay commit.

---

## 1. Xác minh nguồn đầu vào, quy ước tọa độ & bảo toàn dữ liệu

Quy trình tự động kiểm tra tồn tại, kích thước ảnh (`349×887`), quy ước trái/phải theo cơ thể (`+x` bên phải ảnh = bên **trái** cơ thể, `-x` bên trái ảnh = bên **phải** cơ thể; từ chối `ctrl_front`) và SHA-256 trước khi dựng rig:

- **Chuẩn `front M1` (bất biến):** [`runs/m1/20261229-175700-78967/front/metadata.json`](file:///d:/2.5D-Character-Studio/runs/m1/20261229-175700-78967/front/metadata.json) (`SHA-256: 59fe427310fdc39ff06cb9e4a9fe0e24d1aab6514946b26c056581b48ed2b758`, xác thực 18/18 `layers/*.png` và `reassembled.png`).
- **Tách tà & bản vá cố định từ MV-05:** [`runs/mv-05/20261230-mv05-final/run_1/mv05_manifest.json`](file:///d:/2.5D-Character-Studio/runs/mv-05/20261230-mv05-final/run_1/mv05_manifest.json) (`SHA-256: 1b334f33c1fff67fbcb5afabaefe51ff9bb2fb4d9c7f137ef1a65f41767b9d68`), dùng `hem_front.png` + `rear_hem_orig.png` (`0` mất / `0` trùng / `0` sai RGBA so với `hem.png`) và các bản vá `torso_*_B`, `arm_*_B`, `rear_hem_B`, `rear_hem_C` trên bản sao. Không dùng A-pose vào rig này (giữ A-pose làm đối chứng riêng), không đọc hay chép màu từ Flow.
- **Phép đổi tọa độ pixel → Godot 2D (ghi rõ trong [`rig_spec.json`](file:///d:/2.5D-Character-Studio/runs/m2-01/20261230-m2-01-final/run_1/bundle/rig_spec.json), phiên bản `m2_01_rig_v1`):**
  - Vị trí: `(x_godot, y_godot) = (x_pixel, y_pixel)` (tỷ lệ `1:1`, gốc góc trên-trái `(0, 0)`, `+x` sang phải = bên trái cơ thể, `+y` xuống dưới).
  - Góc xoay: `godot_rotation_deg = -opencv_ccw_deg` (vì Godot 2D góc dương xoay theo chiều kim đồng hồ trong hệ `y`-down, ngược dấu với `cv2.getRotationMatrix2D` trong MV-05).
- **Bảo toàn tệp nguồn & cảnh cũ:** `36/36` tệp bảo vệ (18 lớp gốc `front`, 8 tệp MV-05, `m1.tscn`/`m1.gd`, `m1_mesh.tscn`/`m1_mesh.gd`, `studio.tscn`/`studio.gd`, `runs/auto/latest.json`, `runs/m1/latest.json`) có SHA-256 trước và sau chạy **giống hệt 100%** (`all_protected_files_unchanged = True`).

---

## 2. Kiến trúc `Skeleton2D` thật, ánh xạ 19 lớp + phần dư & 3 cấu hình cố định

- **Cây xương `Skeleton2D` thật (22 `Bone2D`):** `root` → `pelvis` → (`torso` → `neck` → `head`; `torso` → `left_shoulder` → `left_upper_arm` → `left_forearm` → `left_hand`; `torso` → `right_shoulder` → `right_upper_arm` → `right_forearm` → `right_hand`; `pelvis` → `belt_anchor` → `hem_front` và `rear_hem` riêng; `pelvis` → `left_thigh` → `left_shin` → `left_boot`; `pelvis` → `right_thigh` → `right_shin` → `right_boot`). Đầy đủ căn cứ khớp và mức bất định cho các khớp bị che (`pelvis ±14 px`, `left/right_thigh ±12 px`, `left/right_shoulder ±10 px`, `rear_hem ±10 px`, `left/right_boot ±8 px`) nằm trong Bảng 4 và [`rig_spec.json`](file:///d:/2.5D-Character-Studio/runs/m2-01/20261230-m2-01-final/run_1/bundle/rig_spec.json).
- **Ánh xạ đủ 19 lớp có tên + `residual` + bản vá chủ quản (25 mesh trong [`meshes.json`](file:///d:/2.5D-Character-Studio/runs/m2-01/20261230-m2-01-final/run_1/bundle/meshes.json)):**
  - **12 lớp biến dạng + 5 bản vá (`skeleton_weighted_polygon`):** `torso`, `neck`, `hem_front`, `rear_hem`, `left/right_upper_arm`, `left/right_forearm`, `left/right_thigh`, `left/right_shin`, cùng `patch_torso`, `patch_left/right_upper_arm`, `patch_rear_hem_B/C`. Tất cả là con của node ngang hàng `SkinnedMeshes` (KHÔNG phải con của `Bone2D`) và gắn `Polygon2D.skeleton -> Skeleton2D` với trọng số chuẩn hóa tổng bằng `1.000000` tại từng đỉnh → **`0` đỉnh mất trọng số, `0` biến đổi kép**.
  - **7 phụ kiện cứng + `residual` (`rigid_bone_attachment`):** `hair` & `face` → `head`, `belt` → `belt_anchor`, `left/right_hand` → `left/right_hand`, `left/right_boot` → `left/right_boot`, `residual` → `root`; tất cả đặt `Polygon2D.skeleton = ""` và `z_as_relative = false` → **`0` biến đổi kép**.
  - **Thứ tự cục bộ bất biến không vòng lặp:** `hem_front (z=60) → left_thigh / right_thigh (z=30) → rear_hem (z=10) → patch_rear_hem (z=0)`.
- **3 cấu hình cố định (không đổi bản vá theo góc):**
  1. `A_split`: 19 lớp tách tà chưa bù + `residual` (kiểm tra hình học nền).
  2. `B_full`: đối chứng cố định B toàn thân (`torso_B`, `arm_left/right_B`, `rear_hem_B`).
  3. `B_axilla_C_rear_hem`: B ở vai kết hợp C ở tà sau (`torso_B`, `arm_left/right_B`, `rear_hem_C`).

---

## 3. Kết quả định lượng từ cảnh Godot chạy thật (tự sinh từ `m2_01_manifest.json`)

Toàn bộ 4 bảng dưới đây được trích nguyên văn từ tệp tự sinh [`m2_01_tables.md`](file:///d:/2.5D-Character-Studio/runs/m2-01/20261230-m2-01-final/run_1/m2_01_tables.md) (SHA-256 `23575fa596461c3c25bc9ca72ed65ff0f286ee53352d05c932c9c467dedfb794`, khớp byte-for-byte với `generate_m2_01_markdown_tables(m2_01_manifest.json)`). Toàn bộ `75` ảnh (`3` biến thể × `25` pose) được chụp trực tiếp từ `SubViewport` OpenGL 3.3 của cảnh [`godot/m2_rig_front.tscn`](file:///d:/2.5D-Character-Studio/godot/m2_rig_front.tscn) (`M2_01_RIG_OK 75`, `0` cảnh báo rò RID/ObjectDB).

### Bảng 1. Toàn vẹn tư thế nghỉ `0°`, tách sai khác raster hóa và sức khỏe lưới xương (Godot 4.7.2 thật)

| Cấu hình | Sai RGBA logic 0° | Sai pixel đục (`α=255`) vs gốc | Sai vs `SubViewport(reassembled)` | Sai số premul bán trong suốt (max/255) | Trôi sau chu kỳ (px / xương) | Tam giác lật / suy biến / mất trọng số / biến đổi kép | Con theo cha / Bên kia yên |
|---|---:|---:|---:|---:|---|---:|---|
| `A_split` | 0 | 0 | 0 | 0 (α diff=0) | 0 px / 0.0 px | 0 / 0 / 0 / 0 | Đạt / Đạt |
| `B_full` | 0 | 0 | 0 | 0 (α diff=0) | 0 px / 0.0 px | 0 / 0 / 0 / 0 | Đạt / Đạt |
| `B_axilla_C_rear_hem` | 0 | 0 | 0 | 0 (α diff=0) | 0 px / 0.0 px | 0 / 0 / 0 / 0 | Đạt / Đạt |

### Bảng 2. Đối chiếu trực tiếp Godot `Skeleton2D` (M2-01) với MV-05 trên cùng pose (`front M1`)

| Nhóm & pose | Mẫu số (px) | `A_split` M2-01 (MV-05) | `B_full` M2-01 (MV-05) | `B_vai+C_ta` M2-01 (MV-05) | Bảo vệ đầu/mặt rò | Cắt biên mới |
|---|---:|---:|---:|---:|---:|---:|
| `left_shoulder_+10` (Vai trái nâng +10°) | 1486 | 433 (425) | 205 (204) | 205 (204) | 0 | 53 |
| `left_shoulder_+25` (Vai trái nâng +25°) | 1486 | 821 (812) | 412 (409) | 412 (409) | 0 | 41 |
| `right_shoulder_-10` (Vai phải nâng -10°) | 1472 | 374 (370) | 197 (198) | 197 (198) | 0 | 35 |
| `right_shoulder_-25` (Vai phải nâng -25°) | 1472 | 704 (696) | 367 (361) | 367 (361) | 0 | 36 |
| `left_thigh_abduct_+20` (Đùi trái dang +20°) | 1004 | 973 (913) | 322 (319) | 0 (0) | 0 | 79 |
| `right_thigh_abduct_-20` (Đùi phải dang -20°) | 1735 | 1497 (1460) | 432 (428) | 0 (0) | 0 | 80 |
| `left_thigh_shift_+9` (Đùi trái dịch +9 px) | 1004 | 627 (570) | 242 (242) | 0 (0) | 0 | 0 |
| `right_thigh_shift_-9` (Đùi phải dịch -9 px) | 1735 | 1029 (999) | 452 (452) | 0 (0) | 0 | 0 |
| `rear_hem_sway_+12` (Tà sau xoay riêng +12°) | 1168 | 768 (781) | 382 (395) | 304 (311) | 0 | 0 |
| `rear_hem_sway_-12` (Tà sau xoay riêng -12°) | 1168 | 767 (788) | 460 (485) | 379 (404) | 0 | 0 |
| `rear_hem_shift_+9` (Tà sau dịch riêng +9 px) | 1168 | 497 (513) | 43 (59) | 45 (61) | 0 | 0 |

### Bảng 3. Chuyển động các khớp mở rộng & chuỗi phối hợp hai tay (`Skeleton2D` thật trong Godot)

| Pose | Mẫu số (px) | Hở `A_split` (px) | Hở `B_full` (px) | Hở `B_vai+C_ta` (px) | Tam giác lật/suy biến | Con theo cha / Bên kia yên |
|---|---:|---:|---:|---:|---:|---|
| `left_shoulder_-10` (Vai trái khép -10°) | 1486 | 15 | 3 | 3 | 0 / 0 | Đạt / Đạt |
| `left_shoulder_-25` (Vai trái khép -25°) | 1486 | 430 | 394 | 394 | 0 / 0 | Đạt / Đạt |
| `right_shoulder_+10` (Vai phải khép +10°) | 1472 | 27 | 4 | 4 | 0 / 0 | Đạt / Đạt |
| `right_shoulder_+25` (Vai phải khép +25°) | 1472 | 265 | 202 | 202 | 0 / 0 | Đạt / Đạt |
| `left_elbow_+25` (Khuỷu trái gập +25°) | 658 | 35 | 35 | 35 | 0 / 0 | Đạt / Đạt |
| `right_elbow_-25` (Khuỷu phải gập -25°) | 703 | 44 | 44 | 44 | 0 / 0 | Đạt / Đạt |
| `left_wrist_+20` (Cổ tay trái gập +20°) | 525 | 55 | 55 | 55 | 0 / 0 | Đạt / Đạt |
| `right_wrist_-20` (Cổ tay phải gập -20°) | 494 | 45 | 45 | 45 | 0 / 0 | Đạt / Đạt |
| `left_knee_+18` (Gối trái gập +18°) | 1321 | 64 | 64 | 64 | 0 / 0 | Đạt / Đạt |
| `right_knee_-18` (Gối phải gập -18°) | 1252 | 36 | 36 | 36 | 0 / 0 | Đạt / Đạt |
| `hem_front_sway_+10` (Tà trước lắc +10°) | 3473 | 15 | 15 | 15 | 0 / 0 | Đạt / Đạt |
| `dual_arm_combo` (Phối hợp 2 tay: vai±20° · khuỷu±18° · cổ tay±12°) | 2 vai + 2 khuỷu | 1402 (vai 719+618, khuỷu 31+34) | 722 (vai 344+313, khuỷu 31+34) | 722 (vai 344+313, khuỷu 31+34) | 0 / 0 | Đạt / Đạt |

### Bảng 4. Danh mục cây xương `Skeleton2D` (22 `Bone2D`, tư thế nghỉ, căn cứ & độ bất định)

| Xương (`id`) | Cha (`parent`) | Bên | Gốc `(x, y)` px | Đuôi `(x, y)` px | Dài (px) | Quan sát / Bất định (`±px`) |
|---|---|---|---:|---:|---:|---|
| `root` | `—` | `center` | `(181.0, 844.0)` | `(181.0, 780.0)` | 64.0 | `observed_ground_anchor` (`±2` px) |
| `pelvis` | `root` | `center` | `(181.0, 365.0)` | `(181.0, 324.0)` | 41.0 | `occluded_estimated` (`±14` px) |
| `torso` | `pelvis` | `center` | `(181.5, 324.0)` | `(181.5, 169.0)` | 155.0 | `observed` (`±4` px) |
| `neck` | `torso` | `center` | `(181.5, 169.0)` | `(181.5, 151.0)` | 18.0 | `observed` (`±3` px) |
| `head` | `neck` | `center` | `(181.5, 151.0)` | `(181.5, 65.0)` | 86.0 | `observed` (`±4` px) |
| `left_shoulder` | `torso` | `left` | `(212.0, 200.0)` | `(245.0, 203.0)` | 33.1 | `occluded_estimated` (`±10` px) |
| `left_upper_arm` | `left_shoulder` | `left` | `(245.0, 203.0)` | `(271.0, 303.0)` | 103.3 | `observed` (`±4` px) |
| `left_forearm` | `left_upper_arm` | `left` | `(271.0, 303.0)` | `(316.0, 412.0)` | 117.9 | `observed` (`±4` px) |
| `left_hand` | `left_forearm` | `left` | `(316.0, 412.0)` | `(332.0, 480.0)` | 69.9 | `observed` (`±3` px) |
| `right_shoulder` | `torso` | `right` | `(152.0, 203.0)` | `(122.0, 208.0)` | 30.4 | `occluded_estimated` (`±10` px) |
| `right_upper_arm` | `right_shoulder` | `right` | `(122.0, 208.0)` | `(88.0, 308.0)` | 105.6 | `observed` (`±4` px) |
| `right_forearm` | `right_upper_arm` | `right` | `(88.0, 308.0)` | `(44.0, 411.0)` | 112.0 | `observed` (`±4` px) |
| `right_hand` | `right_forearm` | `right` | `(44.0, 411.0)` | `(28.0, 480.0)` | 70.8 | `observed` (`±3` px) |
| `belt_anchor` | `pelvis` | `center` | `(181.0, 330.0)` | `(181.0, 355.0)` | 25.0 | `observed` (`±3` px) |
| `hem_front` | `belt_anchor` | `center` | `(181.0, 338.0)` | `(181.0, 476.0)` | 138.0 | `observed` (`±4` px) |
| `rear_hem` | `belt_anchor` | `center` | `(181.0, 330.0)` | `(181.0, 512.0)` | 182.0 | `occluded_estimated` (`±10` px) |
| `left_thigh` | `pelvis` | `left` | `(223.0, 399.0)` | `(260.0, 579.0)` | 183.8 | `occluded_estimated` (`±12` px) |
| `left_shin` | `left_thigh` | `left` | `(260.0, 579.0)` | `(292.0, 746.0)` | 170.0 | `observed` (`±5` px) |
| `left_boot` | `left_shin` | `left` | `(292.0, 746.0)` | `(308.0, 840.0)` | 95.4 | `occluded_estimated` (`±8` px) |
| `right_thigh` | `pelvis` | `right` | `(146.0, 400.0)` | `(113.0, 573.0)` | 176.1 | `occluded_estimated` (`±12` px) |
| `right_shin` | `right_thigh` | `right` | `(113.0, 573.0)` | `(78.0, 742.0)` | 172.6 | `observed` (`±5` px) |
| `right_boot` | `right_shin` | `right` | `(78.0, 742.0)` | `(62.0, 840.0)` | 99.3 | `occluded_estimated` (`±8` px) |

---

## 4. Phân tích đối chiếu `B_full` vs `B_axilla_C_rear_hem`, tách sai khác raster hóa & kiểm tra trực quan

- **Tách sai khác raster hóa khỏi lỗi hình học (Bảng 1):**
  - Ở tư thế nghỉ `0°`, ghép logic của cả 3 biến thể đạt `0 px` sai RGBA so với `reassembled.png`; trong Godot GPU `SubViewport`, tất cả `86.666` pixel đục (`α=255`) đạt `0 px` sai lệch, đối chiếu với `SubViewport(reassembled.png)` đạt `0 px` trên toàn bộ `309.563` pixel, và chênh lệch giữa 3 biến thể (`A_split` vs `B_full` vs `B_axilla_C_rear_hem`) là **`0 / 0 px`** (chứng minh bản vá không hề lộ khi nghỉ).
  - Sự khác biệt duy nhất giữa ảnh xuất thẳng từ `SubViewport` OpenGL (nền trong suốt) và `reassembled.png` (straight alpha) là quá trình nhân trước alpha (`premultiplied alpha`) của OpenGL trên `26.462` pixel viền bán trong suốt (`0 < α < 255`); sau đối chiếu theo `premul_rgb`, sai số tối đa là **`0/255`** (`α diff = 0`), hoàn toàn tách bạch khỏi lỗi hình học (`0 px`).
  - Sai khác nhỏ `1–9 px` ở các góc vai giữa M2-01 và MV-05 (ví dụ `left_shoulder_+25`: `412` vs `409 px`) đến từ phép raster hóa tam giác GPU `NEAREST` trên `Polygon2D` so với `cv2.warpAffine(..., INTER_LINEAR)` của MV-05, không phải sai tâm xoay hay sai chuỗi xương.
- **So sánh trung thực `B_full` vs `B_axilla_C_rear_hem`:**
  - **Vùng vai & chuỗi hai tay (`dual_arm_combo`):** Hai cấu hình dùng chung bản vá `B` cố định nên kết quả khớp nhau tuyệt đối (`left_shoulder_+25 = 412 px`, `right_shoulder_-25 = 367 px`, `dual_arm_combo = 722 px` so với `1402 px` của `A_split`).
  - **Vùng đùi & tà sau (đo riêng cả xoay lẫn dịch):**
    - Khi dang đùi `±20°` hoặc dịch đùi `±9 px`, `B_axilla_C_rear_hem` đưa nền lộ sau đùi về **`0 px`** trên cả 4 ca (so với `322 / 432 / 242 / 452 px` của `B_full`).
    - Khi **xoay riêng tà sau** quanh neo đai bằng trọng số vải mềm (`belt_anchor → rear_hem`): ở `+12°`, `B_axilla_C_rear_hem` (`304 px`) tốt hơn `B_full` (`382 px`); ở `-12°`, `B_axilla_C_rear_hem` (`379 px`) tốt hơn `B_full` (`460 px`).
    - Tuy nhiên khi **dịch ngang riêng tà sau `+9 px`**, `B_full` (`43 px`) nhỉnh hơn nhẹ `B_axilla_C_rear_hem` (`45 px`, chênh `2 px`, khớp xu hướng `59 vs 61 px` của MV-05). Do đó, trong rig `Skeleton2D` thực của Godot 4.7.2, `B_axilla_C_rear_hem` thể hiện ưu thế áp đảo ở dang/dịch đùi và xoay tà sau có trọng số, chỉ kém `2 px` ở dịch ngang thuần túy của tà sau — giữ cả hai cấu hình cố định để Codex nghiệm thu và quyết định.
- **Ảnh trực quan chụp trực tiếp từ Godot 4.7.2 GPU (nền sáng `#F5F7FA` & nền tối `#1A1E28`):**
  - Toàn thân cây xương 22 `Bone2D`, lưới tam giác `Polygon2D` và chuỗi pose chính: [`m2_01_skeleton_and_poses_overview.png`](file:///d:/2.5D-Character-Studio/runs/m2-01/20261230-m2-01-final/run_1/visuals/m2_01_skeleton_and_poses_overview.png)
  - Cận cảnh vai/nách, khuỷu mềm và chuỗi phối hợp hai tay: [`m2_01_axilla_and_arm_closeups.png`](file:///d:/2.5D-Character-Studio/runs/m2-01/20261230-m2-01-final/run_1/visuals/m2_01_axilla_and_arm_closeups.png)
  - Cận cảnh dang đùi `±20°`, tà sau xoay riêng `+12°` và gập gối `+18°`: [`m2_01_thigh_hem_and_knee_closeups.png`](file:///d:/2.5D-Character-Studio/runs/m2-01/20261230-m2-01-final/run_1/visuals/m2_01_thigh_hem_and_knee_closeups.png)

---

## 5. Giới hạn & các ca chưa đạt (ghi nhận trung thực)

1. **Vệt mờ mảnh từ lớp `residual` gốc `front M1` khi chân/gối chuyển động:** Vì `residual` (`front M1`) chứa viền halo sáng mảnh nằm giữa khe trong hai đùi và được neo tĩnh vào `root` để bảo toàn `0` mất pixel ở `0°`, khi đùi dang `±20°` hoặc gối gập `±18°`, viền mảnh này hiện rõ trên nền tối `#1A1E28` và để lại một đường chấm mảnh đứng yên phía sau chân đang di chuyển (thấy rõ ở cột 4–5 hàng 1–4 của [`m2_01_thigh_hem_and_knee_closeups.png`](file:///d:/2.5D-Character-Studio/runs/m2-01/20261230-m2-01-final/run_1/visuals/m2_01_thigh_hem_and_knee_closeups.png)). Cần xử lý làm sạch/phân bổ viền `residual` ở bước tinh chỉnh sau nếu muốn nền tối sạch hoàn toàn.
2. **Khe hở mảnh tại các khớp chưa có bản vá riêng (khuỷu, cổ tay, gối, tà trước):** Do M2-01 cố ý chỉ tái dùng 4 bản vá đã duyệt từ MV-05 (vai/thân và tà sau) mà không tự bịa thêm bản vá mới, các khớp gập lớn còn vết hở mảnh (`khuỷu: 35–44 px`, `cổ tay: 45–55 px`, `gối: 36–64 px`, `tà trước: 15 px`).
3. **Cắt biên khung canvas `349×887` ở các góc dang lớn:** Vì giữ nguyên kích thước canvas chuẩn `front M1` (`349×887`) để đối chiếu `1:1` với MV-05, khi nâng vai `±10°/±25°` hoặc dang đùi `±20°`, bàn tay và ống chân chạm ra ngoài mép trái/phải của canvas `349 px` (`35–80 px` cắt biên mới ghi rõ ở Bảng 2). Trong cảnh xem tương tác hoặc khi đóng gói hoạt ảnh ở M2-02 cần mở rộng biên `SubViewport`/canvas có lề.
4. **Dải màu xám nhỏ ở rìa bản vá nách khi nâng vai `±25°`:** Bản vá vai `B` vẫn giữ nguyên giới hạn đã nêu trong MV-05 (còn `412 / 367 px` hở ở phần đáy vòm nách và phần khép tay `±25°` chưa che hết khi xoay cứng quanh pivot vai).

---

## 6. Cách xem lại, lệnh tái lập, kiểm thử tự động & bảng SHA-256

### 6.1. Cách mở cảnh xem tương tác trong Godot 4.7.2
```powershell
# Mở giao diện xem lại Skeleton2D tương tác (chọn A_split / B_full / B_axilla_C_rear_hem, 25 pose, kéo thanh trượt khớp, bật/tắt xương & lưới, đổi nền sáng/tối)
D:\Godot_v4.7.2-stable_win64_console.exe --path godot res://m2_rig_front.tscn -- D:\2.5D-Character-Studio\runs\m2-01\20261230-m2-01-final\run_1\bundle
```

### 6.2. Lệnh tái lập kiểm thử tự động đầy đủ (CPU ngoại tuyến + Godot 4.7.2)
```powershell
# 1. Chuẩn bị bundle rig (22 Bone2D, 25 mesh, 25 pose) — từ chối ghi đè nếu thư mục đã có dữ liệu
.\.venv\Scripts\python.exe -B -X utf8 scripts\m2_01_rig_front.py --out-dir runs\m2-01\20261230-m2-01-final\run_1 --prepare-only

# 2. Chạy kiểm thử Godot GPU thật xuất 75 khung hình SubViewport + trace xương/lưới (M2_01_RIG_OK 75)
D:\Godot_v4.7.2-stable_win64_console.exe --path godot --windowed --resolution 240x240 --position -3000,-3000 res://m2_rig_front.tscn -- D:\2.5D-Character-Studio\runs\m2-01\20261230-m2-01-final\run_1\bundle --export-check D:\2.5D-Character-Studio\runs\m2-01\20261230-m2-01-final\run_1\godot_renders

# 3. Chạy kiểm thử UI tự động của cảnh xem lại (M2_01_UI_OK)
D:\Godot_v4.7.2-stable_win64_console.exe --path godot --windowed --resolution 1100x900 --position -3000,-3000 res://m2_rig_front.tscn -- D:\2.5D-Character-Studio\runs\m2-01\20261230-m2-01-final\run_1\bundle --check-ui

# 4. Đối soát 75 ảnh Godot, tách sai khác raster hóa, sinh ảnh cận cảnh và m2_01_tables.md
.\.venv\Scripts\python.exe -B -X utf8 scripts\m2_01_rig_front.py --out-dir runs\m2-01\20261230-m2-01-final\run_1 --verify-godot-only

# 5. Chạy toàn bộ 120 bài unittest
Remove-Item Env:PYTHONUTF8 -ErrorAction SilentlyContinue
$env:ANALYSIS_DIR='runs/auto/benchmark/geometry-e4597eea'
.\.venv\Scripts\python.exe -B -X utf8 -m unittest discover -s tests -v
```

### 6.3. Kết quả kiểm thử
- **Godot GPU thật:** [`godot_export_check.log`](file:///d:/2.5D-Character-Studio/runs/m2-01/20261230-m2-01-final/logs/godot_export_check.log) (`M2_01_RIG_OK 75`, `exit 0`, 0 cảnh báo rò tài nguyên); [`godot_ui_check.log`](file:///d:/2.5D-Character-Studio/runs/m2-01/20261230-m2-01-final/logs/godot_ui_check.log) (`M2_01_UI_OK`, `exit 0`).
- **Kiểm thử đơn vị M2-01 ([`tests/test_m2_01.py`](file:///d:/2.5D-Character-Studio/tests/test_m2_01.py)):** 4/4 ĐẠT với `PYTHONUTF8=1` (`4.809s`, `M201_UTF8_EXIT=0`) gồm: từ chối thiếu/sai SHA-256/`ctrl_front`, kiểm chứng rig 22 xương & 19 lớp + `residual`, tiêm lỗi cây xương vòng lặp/mồ côi, đảo bên trái/phải, pivot vượt biên, trọng số lỗi/mất trọng số, biến đổi kép, và hậu kiểm toàn bộ `m2_01_manifest.json` + `m2_01_tables.md`.
- **Chống ghi đè:** [`refuse_overwrite.log`](file:///d:/2.5D-Character-Studio/runs/m2-01/20261230-m2-01-final/logs/refuse_overwrite.log) (`FileExistsError`, `REFUSE_EXIT=1`).
- **Toàn bộ `unittest` (`ANALYSIS_DIR=runs/auto/benchmark/geometry-e4597eea`, không đặt `PYTHONUTF8`):** **`Ran 120 tests in 238.110s — OK` (`UNITTEST_EXIT=0`)**, log lưu tại [`unittest.log`](file:///d:/2.5D-Character-Studio/runs/m2-01/20261230-m2-01-final/logs/unittest.log).

### 6.4. Bảng chữ ký SHA-256 đầu ra & tệp bảo vệ

| Tệp | SHA-256 |
|---|---|
| [`processing/m2_01_rig.py`](file:///d:/2.5D-Character-Studio/processing/m2_01_rig.py) | `ec792d82980bdb1b6fc881b45cbe8f80887a512ab947ffe7603199594d645a5b` |
| [`scripts/m2_01_rig_front.py`](file:///d:/2.5D-Character-Studio/scripts/m2_01_rig_front.py) | `d5c8fb9a0f09241dcc8f358565df9c649e7f6fb073a9ca4494e5c96719ce9958` |
| [`godot/m2_rig_front.tscn`](file:///d:/2.5D-Character-Studio/godot/m2_rig_front.tscn) | `86102e8165aa51f7fd6ee2bf11b4bac254da02e5b49a367de2e7b60269e9931a` |
| [`godot/m2_rig_front.gd`](file:///d:/2.5D-Character-Studio/godot/m2_rig_front.gd) | `1c4c4d8f15ab7ace12e92c8f16479a755b2c7df1ec07227aea74d4ae012c4d2d` |
| [`tests/test_m2_01.py`](file:///d:/2.5D-Character-Studio/tests/test_m2_01.py) | `bccdaf6547219db245b69c60f56ad24e1cf49f0987d59facec26ade60677fe63` |
| [`m2_01_manifest.json`](file:///d:/2.5D-Character-Studio/runs/m2-01/20261230-m2-01-final/run_1/m2_01_manifest.json) | `87741c5f8763d298f1448af0c5376c6444a9e2ec2cfb8eec2ad289fbf6402841` |
| [`m2_01_tables.md`](file:///d:/2.5D-Character-Studio/runs/m2-01/20261230-m2-01-final/run_1/m2_01_tables.md) | `23575fa596461c3c25bc9ca72ed65ff0f286ee53352d05c932c9c467dedfb794` |
| [`rig_spec.json`](file:///d:/2.5D-Character-Studio/runs/m2-01/20261230-m2-01-final/run_1/bundle/rig_spec.json) | `ba95635e496df86912f1455ccf3b8e55ed2839e8eb8fd5385cb270e954ece772` |
| [`meshes.json`](file:///d:/2.5D-Character-Studio/runs/m2-01/20261230-m2-01-final/run_1/bundle/meshes.json) | `85f05b9ccaeb5994ed165a641b214de936201479233950fe3162548b37f41513` |
| [`m2_01_skeleton_and_poses_overview.png`](file:///d:/2.5D-Character-Studio/runs/m2-01/20261230-m2-01-final/run_1/visuals/m2_01_skeleton_and_poses_overview.png) | `521c99d3b86425e2d854b2c38cdc05bf577173badffb4c0e00c11972de38b726` |
| [`m2_01_axilla_and_arm_closeups.png`](file:///d:/2.5D-Character-Studio/runs/m2-01/20261230-m2-01-final/run_1/visuals/m2_01_axilla_and_arm_closeups.png) | `5f1046b23546e941106ad3e2ac356daaa8f492c917d598a603c467f566f825fd` |
| [`m2_01_thigh_hem_and_knee_closeups.png`](file:///d:/2.5D-Character-Studio/runs/m2-01/20261230-m2-01-final/run_1/visuals/m2_01_thigh_hem_and_knee_closeups.png) | `3e68790e77523d6c191a2eb8be25465f94d37be685f9304231e2b4a1f1913ed5` |
| [`mv05_manifest.json` (nguồn, không đổi)](file:///d:/2.5D-Character-Studio/runs/mv-05/20261230-mv05-final/run_1/mv05_manifest.json) | `1b334f33c1fff67fbcb5afabaefe51ff9bb2fb4d9c7f137ef1a65f41767b9d68` |
| [`front/metadata.json` (nguồn, không đổi)](file:///d:/2.5D-Character-Studio/runs/m1/20261229-175700-78967/front/metadata.json) | `59fe427310fdc39ff06cb9e4a9fe0e24d1aab6514946b26c056581b48ed2b758` |
| [`runs/auto/latest.json` (bảo vệ, không đổi)](file:///d:/2.5D-Character-Studio/runs/auto/latest.json) | `7f466e0ffd69778ab788a556354063bf41871a438c516944c85b806d713a9615` |
| [`runs/m1/latest.json` (bảo vệ, không đổi)](file:///d:/2.5D-Character-Studio/runs/m1/latest.json) | `44614e814becf82bcd4cbc8c36e04fb5ce248163f6ffba1f77c119fa91ccf085` |

---

**KẾT LUẬN TRẠNG THÁI:** **CHỜ DUYỆT** — Đã hoàn tất triển khai cảnh `Skeleton2D` / `Bone2D` / `Polygon2D` chạy thật trong Godot 4.7.2 cho `front`, đối chứng 3 cấu hình cố định (`A_split`, `B_full`, `B_axilla_C_rear_hem`) trên 25 pose, kiểm chứng 120/120 bài `unittest` và dừng chờ Codex nghiệm thu. Chưa mở M2-02 hay commit.
