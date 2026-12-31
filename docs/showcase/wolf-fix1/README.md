# WOLF-01 FIX1 · Sửa vỡ hình, giữ nguyên đường nét và sự liền mạch | Mẫu A

[English](SHOWCASE_EN.md)

Bản **WOLF-01 FIX1** giải quyết triệt để tình trạng phân mảnh ở v1 trên **Mẫu A (quàng khăn đỏ)**: hợp nhất các cụm giải phẫu không cần cắt vụn (`36 → 17` lớp liền mạch), sửa z-order cố định cho cánh tay vẫy chào nằm trước tóc (0 lần đổi z đột ngột), phục dựng gốc đuôi có đủ đường viền nét vẽ đen nối vào hông, gộp găng tay phải nguyên khối, thêm mép khuất cùng vật liệu phía sau (alpha nhân trước `INTER_AREA`) và sửa lỗi tiêu đề GIF đè bộ đếm.

## 1. So sánh trực tiếp v1 vs FIX1 trên nền tối và nền trắng (110 khung · 5.5s · 20 fps)

| Nền tối (22, 26, 36) | Nền trắng (255, 255, 255) |
|---|---|
| ![So sánh v1 vs FIX1 nền tối](v1_vs_fix1_combined_dark.gif) | ![So sánh v1 vs FIX1 nền trắng](v1_vs_fix1_combined_light.gif) |

### Vòng Vẫy chào v1 vs FIX1 (60 khung · 3.0s · 20 fps)

| Nền tối | Nền trắng |
|---|---|
| ![Vẫy chào v1 vs FIX1 nền tối](v1_vs_fix1_wave_dark.gif) | ![Vẫy chào v1 vs FIX1 nền trắng](v1_vs_fix1_wave_light.gif) |

### Ba GIF cận cảnh đồng bộ v1 vs FIX1 (nền trắng)

| Vai–Tay đưa lên (không còn bị tóc cắt!) | Mặt–Cằm–Khăn–Mắt (không còn đường sọc đầu/cằm!) | Gốc đuôi–Hông (đủ nét viền đen, không lem găng!) |
|---|---|---|
| ![Cận vai tay](v1_vs_fix1_closeup_arm.gif) | ![Cận mặt khăn](v1_vs_fix1_closeup_face_scarf.gif) | ![Cận đuôi hông](v1_vs_fix1_closeup_tail_hip.gif) |

---

## 2. Chẩn đoán F1 trên v1 & Đối chứng 4 vùng tại `wave/025`

![Chẩn đoán cấu trúc v1](v1_structural_diagnosis.png)

![Đối chiếu trực tiếp v1 vs FIX1 tại wave/025](v1_vs_fix1_wave025.png)

| v1 tại `wave/025` (4 vùng lỗi) | FIX1 tại `wave/025` (4 vùng đã sửa liền mạch) |
|---|---|
| ![v1 4 vùng](v1_wave025_4regions.png) | ![FIX1 4 vùng](fix1_wave025_4regions.png) |

![5 khung Wave FIX1 trên 3 nền trắng, xám, tối](fix1_wave_5frames_3bg.png)

---

## 3. Cấu trúc 17 lớp liền mạch, 17 vùng bù phía sau & 22 xương phân cấp

Thay vì chia vụn thành 36 mảnh rời gây ra **2193 pixel** tụt alpha ở tư thế nghỉ trên v1, FIX1 giữ **17 lớp nhìn thấy có ý nghĩa chuyển động thực** (`0` thiếu, `0` trùng, `0` sai màu/alpha so với `A_rgba.png`) kết hợp **6 lưới mesh LBS mềm** và **17 vùng bù / mép khuất phía sau** (giảm lỗi tụt alpha trong lõi đục ở dựng đơn vị từ `1.021 px` xuống **`45 px`**!).

![Bảng 17 lớp nhìn thấy FIX1](layers-board.png)

[Xem 17 tệp lớp PNG](layers/) · [Xem rig.json](rig.json)

<details>
<summary>Bảng chi tiết 17 lớp nhìn thấy FIX1</summary>

| STT | Tên lớp | Cha | Vật liệu | Z | Pixel (2K) | Nguồn tạo |
|---:|---|---|---|---:|---:|---|
| 01 | `tail` | `hips` | `fur` | 10 | 38,218 | `auto` |
| 02 | `leg_R` | `hips` | `skin` | 22 | 28,719 | `refined_boundary` |
| 03 | `boot_R` | `root` | `leather` | 24 | 39,933 | `auto` |
| 04 | `leg_L` | `hips` | `skin` | 28 | 26,370 | `refined_boundary` |
| 05 | `boot_L` | `root` | `leather` | 30 | 38,824 | `auto` |
| 06 | `arm_R` | `torso` | `apparel_limb` | 32 | 18,438 | `refined_boundary` |
| 07 | `torso_outfit` | `torso` | `apparel_dark` | 36 | 66,584 | `refined_boundary` |
| 08 | `scarf_tail` | `scarf_neck` | `cloth_soft` | 40 | 8,287 | `auto` |
| 09 | `ear_R` | `head` | `fur` | 48 | 11,485 | `refined_boundary` |
| 10 | `ear_L` | `head` | `fur` | 50 | 26,994 | `refined_boundary` |
| 11 | `head_main` | `head` | `head_unified` | 56 | 233,997 | `refined_boundary` |
| 12 | `eye_L` | `head` | `eye` | 60 | 9,925 | `refined_boundary` |
| 13 | `eye_R` | `head` | `eye` | 62 | 6,156 | `refined_boundary` |
| 14 | `scarf_neck` | `torso` | `cloth_soft` | 68 | 18,261 | `auto` |
| 15 | `sleeve_L` | `torso` | `cloth_soft` | 74 | 20,920 | `refined_boundary` |
| 16 | `forearm_L` | `sleeve_L` | `skin` | 76 | 3,396 | `auto` |
| 17 | `glove_L` | `forearm_L` | `leather` | 78 | 20,698 | `refined_boundary` |

</details>

![17 vùng bù và mép khuất phía sau](patches-board.png)

![Biểu cảm chớp mắt và bàn tay mở có ngón cái đúng chiều giải phẫu](expressions-preview.png)

![Sơ đồ 22 xương phân cấp FIX1](rig-board.png)

---

## 4. Giao diện Godot Studio chạy trực tiếp trên `runs/wolf-lab/fix1`

![Godot Studio Wolf Lab FIX1 ở khung 26/60 đang vẫy chào có bật khung xương](studio.png)

### Số liệu kiểm định F3 (báo cả khung xấu nhất)

- **Dựng đơn vị (không thay bằng ảnh gốc):** pixel tụt alpha lõi đục (`orig>=245 & id<200`) giảm từ `1.021 px` (v1) → **`45 px`** (FIX1); `0` tam giác lật.
- **Tay trái bị tóc che (`arm_occluded_by_hair_max_px`):** giảm từ `8.955 px` (v1 tại `wave/035`) → **`0 px`** (FIX1 trên toàn bộ 60 khung!).
- **Idle (60f @ 20 fps):** `0` tam giác lật · trượt gót tối đa `0.0 px` · lỗ hở bất thường tối đa `355 px` (khung xấu nhất `32`) · nối vòng lặp MAE `1.128`.
- **Wave (60f @ 20 fps):** `0` tam giác lật · trượt gót tối đa `0.0 px` · lỗ hở bất thường tối đa `190 px` (khung xấu nhất `55`) · nối vòng lặp MAE `1.097`.
- **Combined (110f · 5.5s @ 20 fps):** `0` tam giác lật · trượt gót tối đa `0.0 px` · lỗ hở bất thường tối đa `337 px` (khung xấu nhất `27`) · nối vòng lặp MAE `1.325`.
- **Mẫu B:** `chưa thử` (tạm dừng để hoàn thiện chất lượng mẫu A trước).
