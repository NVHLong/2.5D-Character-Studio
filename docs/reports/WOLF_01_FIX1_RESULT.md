# Báo cáo kết quả WOLF-01 FIX1 · Sửa vỡ hình, giữ nguyên đường nét và sự liền mạch (Mẫu A)

- **Trạng thái:** **CHỜ DUYỆT** *(chưa đăng GitHub; giữ nguyên `runs/wolf-lab/v1`, `docs/showcase/wolf/` và ảnh nguồn làm mốc đối chiếu)*
- **Phiên bản:** `wolf_01_fix1_v1.0.0`
- **Phiếu nhiệm vụ:** [ANTIGRAVITY_WOLF_01_FIX1.md](file:///d:/2.5D-Character-Studio/ANTIGRAVITY_WOLF_01_FIX1.md)
- **Nguồn mỹ thuật:** [sheet.png](file:///d:/2.5D-Character-Studio/runs/wolf-lab/source/sheet.png) (`SHA-256: 9E541AC5C3D278235093AE9D9BED05F40F92A2A29FCE400592195D99E9D69F9A`, nguyên vẹn)
- **Thư mục chạy riêng:** [runs/wolf-lab/fix1/](file:///d:/2.5D-Character-Studio/runs/wolf-lab/fix1/wolf_manifest.json)
- **Showcase mới riêng biệt:** [docs/showcase/wolf-fix1/](file:///d:/2.5D-Character-Studio/docs/showcase/wolf-fix1/README.md) · [SHOWCASE_EN.md](file:///d:/2.5D-Character-Studio/docs/showcase/wolf-fix1/SHOWCASE_EN.md) · [Wolf-Lab-FIX1.zip](file:///d:/2.5D-Character-Studio/docs/showcase/Wolf-Lab-FIX1.zip)
- **Mẫu B (áo choàng lót cam):** **chưa thử** *(tạm dừng để hoàn thiện chất lượng Mẫu A trước)*.

---

## Liên kết xem trực tiếp GIF so sánh v1 vs FIX1 (Nền tối & Nền trắng · 20 fps)

- **Toàn thân · Kết hợp Idle + Wave (110 khung · 5.5s · 20 fps):**
  - Nền tối `(22, 26, 36)`: [v1_vs_fix1_combined_dark.gif](file:///d:/2.5D-Character-Studio/docs/showcase/wolf-fix1/v1_vs_fix1_combined_dark.gif)
  - Nền trắng `(255, 255, 255)`: [v1_vs_fix1_combined_light.gif](file:///d:/2.5D-Character-Studio/docs/showcase/wolf-fix1/v1_vs_fix1_combined_light.gif)
- **Toàn thân · Vẫy chào Wave (60 khung · 3.0s · 20 fps):**
  - Nền tối: [v1_vs_fix1_wave_dark.gif](file:///d:/2.5D-Character-Studio/docs/showcase/wolf-fix1/v1_vs_fix1_wave_dark.gif)
  - Nền trắng: [v1_vs_fix1_wave_light.gif](file:///d:/2.5D-Character-Studio/docs/showcase/wolf-fix1/v1_vs_fix1_wave_light.gif)
- **Ba GIF cận cảnh đồng bộ v1 vs FIX1 (nền trắng · cùng camera):**
  - Vai–Tay đưa lên: [v1_vs_fix1_closeup_arm.gif](file:///d:/2.5D-Character-Studio/docs/showcase/wolf-fix1/v1_vs_fix1_closeup_arm.gif)
  - Mặt–Cằm–Khăn–Mắt: [v1_vs_fix1_closeup_face_scarf.gif](file:///d:/2.5D-Character-Studio/docs/showcase/wolf-fix1/v1_vs_fix1_closeup_face_scarf.gif)
  - Gốc đuôi–Hông: [v1_vs_fix1_closeup_tail_hip.gif](file:///d:/2.5D-Character-Studio/docs/showcase/wolf-fix1/v1_vs_fix1_closeup_tail_hip.gif)
- **Ảnh tĩnh đối chiếu (cùng camera) & Studio `fix1` thật:**
  - Chẩn đoán v1 (F1): [v1_structural_diagnosis.png](file:///d:/2.5D-Character-Studio/runs/wolf-lab/fix1/f1_diagnosis/v1_structural_diagnosis.png) · [v1_wave025_4regions.png](file:///d:/2.5D-Character-Studio/runs/wolf-lab/fix1/f1_diagnosis/v1_wave025_4regions.png) · [v1_wave_5frames_3bg.png](file:///d:/2.5D-Character-Studio/runs/wolf-lab/fix1/f1_diagnosis/v1_wave_5frames_3bg.png)
  - Cổng 5 khung FIX1 (F3): [v1_vs_fix1_wave025.png](file:///d:/2.5D-Character-Studio/runs/wolf-lab/fix1/gate_5frames/v1_vs_fix1_wave025.png) · [fix1_wave025_4regions.png](file:///d:/2.5D-Character-Studio/runs/wolf-lab/fix1/gate_5frames/fix1_wave025_4regions.png) · [fix1_wave_5frames_3bg.png](file:///d:/2.5D-Character-Studio/runs/wolf-lab/fix1/gate_5frames/fix1_wave_5frames_3bg.png)
  - Bảng lớp, vùng bù, biểu cảm & xương FIX1: [layers-board.png](file:///d:/2.5D-Character-Studio/docs/showcase/wolf-fix1/layers-board.png) · [patches-board.png](file:///d:/2.5D-Character-Studio/docs/showcase/wolf-fix1/patches-board.png) · [expressions-preview.png](file:///d:/2.5D-Character-Studio/docs/showcase/wolf-fix1/expressions-preview.png) · [rig-board.png](file:///d:/2.5D-Character-Studio/docs/showcase/wolf-fix1/rig-board.png)
  - Chụp giao diện Studio chạy trực tiếp trên `runs/wolf-lab/fix1`: [studio.png](file:///d:/2.5D-Character-Studio/docs/showcase/wolf-fix1/studio.png)

---

## 1. Tóm tắt chẩn đoán F1 trên v1 & Khắc phục tận gốc trong FIX1 (F2)

| Vùng lỗi trên v1 | Nguyên nhân gốc phát hiện ở F1 | Cách sửa cấu trúc ở FIX1 (F2) | Kết quả đo v1 → FIX1 |
|---|---|---|---|
| **Cánh tay vẫy chào bị tóc cắt ngang & bàn tay lơ lửng** (`wave/015, 025, 035`) | `sleeve_L`/`forearm_L`/`glove_L` ở `z=62/64/66` nằm dưới `hair_side_L` (`98`) & `hair_front` (`100`), cắt mất tới **`8.955 px`** cánh tay ở `wave/035`. Bàn tay vẽ v1 đặt ngón cái ở phía ngoài thay vì phía trong! | Đặt cố định `sleeve_L` (`74`) → `forearm_L` (`76`) → `glove_L` (`78`) **trước** `head_main` (`56`) suốt toàn bộ clip (**0 lần đổi z đột ngột**). Thiết kế đường nâng vai **vươn ra ngoài silhouette đầu (`+72°`) rồi gập khuỷu (`+78°`)**. Lót nắp tròn `shoulder_L_cap`, `elbow_L_cap`, `wrist_L_cap`. Vẽ lại `hand_L_mid`/`hand_L_open` có **ngón cái đúng chiều giải phẫu hướng về mặt**, nếp găng nhất quán. | Tay bị tóc che: **`8.955 px` → `0 px`** (toàn bộ 60 khung Wave); lệch neo vai/khuỷu/cổ tay: **`0.0000 px`** |
| **Gốc đuôi khuyết, mất nét viền đen khi tay rời hông** (`wave/015, 025, 035`) | `tail` ở tư thế nghỉ bị `glove_L` đè lên cạnh trên; patch v1 không vẽ lại nét viền đen bao quanh đuôi. | Tạo `patches/tail_root_complete.png` phục dựng đầy đủ phần lông trắng + **đường viền nét vẽ đen dày khớp ảnh gốc** uốn cong nối kín vào hông sau `leg_L`/`torso_outfit` (0% lem màu găng), neo cứng gốc vào `hips`, uốn lượn qua `tail_mid → tail_tip`. | Đuôi liền nét viền đen 100%, lệch neo gốc đuôi–hông: **`0.0000 px`** |
| **Đầu, tóc, má, cằm, miệng, gối & găng phải bị đường sọc / khe trắng** (`wave/000..055`) | Chia vụn quá mức thành 36 mảnh rời bằng đường cắt X/Y thẳng + hạ tỉ lệ bằng `LANCZOS` (có lobe âm) → ngay ở dựng đơn vị (`I`) đã tụt alpha lõi đục **`1.021 px`** (`2.193 px` trên toàn fg)! `leg_R` và `glove_R` bị cắt rời làm nứt nắm tay phải. | Gộp đúng cấu trúc không cần cắt vụn xuống **17 lớp liền mạch** (`head_main` liền khối + lưới mesh mềm chỉ ở đuôi tóc dưới cằm; `arm_R` liền khối trước `leg_R`; `leg_L`/`leg_R` mỗi chân 1 lưới mesh liền nối `hips → boot`; `torso_outfit` 1 lưới mesh nối `torso → hips`). Dùng `INTER_AREA` premul + **17 vùng bù/mép khuất phía sau** có lõi `alpha=255` tại ranh giới. Không dùng ảnh gốc lót toàn thân hay đóng băng chuyển động! | Dựng đơn vị tụt alpha lõi đục (`orig>=245 & id<200`): **`1.021 px` → `45 px`** (giảm **95.6%**); 0 vết cắt dọc tóc, 0 vỡ cằm/miệng, 0 rách găng phải, 0 vạch ngang gối |
| **Tiêu đề GIF đè lên bộ đếm khung** | Header 440 px vẽ chuỗi dài không đo `textbbox`. | Tách hẳn khung badge đếm khung canh phải và đo độ rộng chữ bằng `textbbox` cho mọi GIF. | **0% chồng chữ** trên cả 11 GIF |

---

## 2. Kết quả kiểm định F3 trên toàn bộ chuỗi (kèm khung xấu nhất)

| Chuỗi (20 fps · 50 ms) | Số khung | Tam giác lật | Trượt gót max (khung xấu nhất) | Lệch neo max 6 khớp | Nối vòng lặp MAE / P99.5 | Khoảng kín nhỏ `<180px` (ghi chú tách khoảng âm hợp lệ) |
|---|---:|---:|---|---:|---:|---|
| **Idle** (`3.0s`) | `60` | **`0`** | **`0.0000 px`** (`f00`) | **`0.0000 px`** | `1.128` / `47.0` | Max `355 px` tại `f32` *(đã kiểm mắt trực tiếp [frames_idle/032.png](file:///d:/2.5D-Character-Studio/runs/wolf-lab/fix1/A/frames_idle/032.png): hoàn toàn là ô nền âm hợp lệ giữa khuỷu tay trái–eo/túi & kẽ nắm tay phải, 0 khe vỡ hình!)* |
| **Wave** (`3.0s`) | `60` | **`0`** | **`0.0000 px`** (`f00`) | **`0.0000 px`** | `1.097` / `46.0` | Max `190 px` tại `f55` *(chỉ là ô nền âm hợp lệ khi tay hạ về cạnh eo, 0 khe vỡ hình!)* |
| **Combined** (`5.5s`) | `110` | **`0`** | **`0.0000 px`** (`f00`) | **`0.0000 px`** | `1.325` / `52.0` | Max `337 px` tại `f27` *(ô nền âm hợp lệ khi tay ở tư thế Idle, 0 khe vỡ hình!)* |

- **Kiểm tra ghép 17 lớp nhìn thấy (`layers_visible/`):** `missing_px = 0`, `extra_px = 0`, `overlap_px = 0`, `rgb_diff_px = 0`, `alpha_diff_px = 0`.
- **Kiểm tra mắt nhắm hoàn toàn (`eye_L_closed`, `eye_R_closed`):** **`0` pixel** mống mắt vàng lộ.

---

## 3. Lệnh chạy lại, kiểm thử Studio `fix1` & Hồi quy

| STT | Lệnh thực thi từ gốc `d:\2.5D-Character-Studio` | Mã thoát | Kết quả |
|---:|---|---:|---|
| 1 | `.\.venv\Scripts\python.exe -B scripts/wolf_f1_diagnose.py` | **`0`** | Xuất đầy đủ bằng chứng F1 vào `runs/wolf-lab/fix1/f1_diagnosis/` |
| 2 | `.\.venv\Scripts\python.exe -B scripts/wolf_fix1.py` | **`0`** | Dựng `runs/wolf-lab/fix1` (17 lớp, 17 patch, 22 xương, 6 mesh mềm, 230 khung, 11 GIF v1-vs-FIX1) trong `184.28s` |
| 3 | `& "D:\Godot_v4.7.2-stable_win64_console.exe" --path godot --script ../scripts/check_wolf_studio.gd -- "--wolf-dir=D:\2.5D-Character-Studio\runs\wolf-lab\fix1" "D:\2.5D-Character-Studio\runs\wolf-lab\fix1\A\checks\studio_wolf_fix1_A.png"` | **`0`** | `WOLF_STUDIO_OK dir=...fix1 version=wolf_01_fix1_v1.0.0 layers=17 clips=combined(110)/idle(60)/wave(60) ab_hidden=true` |
| 4 | `& "D:\Godot_v4.7.2-stable_win64_console.exe" --headless --path godot --script ../scripts/check_preview_studio.gd -- --auto --chibi` | **`0`** | `STUDIO_AUTO_OK`, `STUDIO_PREVIEW_OK` (hồi quy Chibi Lab cũ) |
| 5 | `& "D:\Godot_v4.7.2-stable_win64_console.exe" --headless --path godot --script ../scripts/check_preview_studio.gd -- --check-exports` | **`0`** | `EXPORT_OK PNG + demo before/after`, `STUDIO_PREVIEW_OK` (hồi quy Front) |
| 6 | `.\.venv\Scripts\python.exe -B scripts/showcase_wolf_fix1.py` | **`0`** | Xuất `docs/showcase/wolf-fix1/` + `docs/showcase/Wolf-Lab-FIX1.zip` (`42` tệp, SHA-256 `9F8F7846...`, `0` lỗi liên kết, `0` đường dẫn cá nhân) |
| 7 | `.\.venv\Scripts\python.exe -B -m unittest tests.test_wolf_fix1 tests.test_wolf_01 -v` | **`0`** | `Ran 9 tests — OK` (cả FIX1 và bảo toàn v1) |

Đã dừng tại **CHỜ DUYỆT** để Codex nghiệm thu độc lập (không tự đăng GitHub, không đóng gói EXE).
