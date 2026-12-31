# Báo cáo kết quả WOLF-01 FIX2 · Kết hợp rig FIX1 và chi tiết C Hybrid

- **Trạng thái đề xuất:** `CHỜ DUYỆT` (sẵn sàng để Codex nghiệm thu độc lập)
- **Phạm vi:** Nhân vật **A (Khăn đỏ)** — giữ nguyên hệ thống xương mềm, chuyển động liên tục, thứ tự lớp và bám gót `0.0 px` của FIX1, kết hợp chi tiết bàn tay và tham chiếu mắt nhắm từ bộ tài sản **C Hybrid** (`runs/asf-wolf/v3/`). Không làm nhân vật B, không ghi đè `v1`/`fix1`/`asf-wolf`/`docs/showcase/*`, chưa đăng GitHub.
- **Phiên bản manifest:** `wolf_01_fix2_v1.0.0` ([wolf_manifest.json](file:///d:/2.5D-Character-Studio/runs/wolf-lab/fix2/wolf_manifest.json))
- **SHA-256 ảnh nguồn (`runs/wolf-lab/source/sheet.png`):** `9E541AC5C3D278235093AE9D9BED05F40F92A2A29FCE400592195D99E9D69F9A` (bảo toàn 100%)

---

## 1. GIF đối chiếu bắt buộc (gửi ưu tiên GIF 3 cột `FIX1 | FIX2 | C Hybrid`)

Toàn bộ 6 GIF nằm trong `runs/wolf-lab/fix2/comparison/`, đều đã giải mã kiểm chứng: `20 fps` (`duration = 50 ms/khung`), `loop = 0`, cùng tỷ lệ khung hình/camera, thanh tiêu đề đặt ngoài vùng nhân vật (không đè lên tai, tóc, tay hay giày), và giữ nguyên nền tối `#243147` gốc của `C.gif` (không cắt nền giả tạo sang trắng, không ép đồng bộ chớp mắt của C).

1. **GIF 3 cột `FIX1 | FIX2 | C Hybrid` (60 khung × 50 ms = 3.0s):**
   - [wave_FIX1_FIX2_C.gif](file:///d:/2.5D-Character-Studio/runs/wolf-lab/fix2/comparison/wave_FIX1_FIX2_C.gif) — `1046×564`, `9,724,297 bytes`, SHA-256 `7A490608F3DA4E5069C17C6971684A270F0F72A6C2C0B9ACF924DB5056931B22`
2. **GIF cận cảnh bàn tay – cổ tay – cổ tay áo (60 khung × 50 ms = 3.0s, 4 cột: `FIX1 Light | FIX2 Light | FIX2 Dark | C Hybrid`):**
   - [hand_wrist_sleeve.gif](file:///d:/2.5D-Character-Studio/runs/wolf-lab/fix2/comparison/hand_wrist_sleeve.gif) — `1052×312`, `6,886,995 bytes`, SHA-256 `213B9F170055A784738D32DF7CB87DD0D6A354BA1D740CABCB3FD691E084B446`
3. **GIF cận cảnh mắt – tai – tóc (40 khung × 50 ms = 2.0s, quét trực tiếp qua `Idle 046` và `Wave 035` có nhãn clip/frame ngoài vùng nhân vật):**
   - [eyes_hair.gif](file:///d:/2.5D-Character-Studio/runs/wolf-lab/fix2/comparison/eyes_hair.gif) — `968×382`, `6,087,466 bytes`, SHA-256 `215E6167DBA828A01ED6FC8AE5077FFBD89264E8D90A01A21EBB47BE044F2C1E`
4. **GIF toàn thân `FIX1 | FIX2` trên nền trắng (60 khung × 50 ms = 3.0s):**
   - [wave_FIX1_FIX2_light.gif](file:///d:/2.5D-Character-Studio/runs/wolf-lab/fix2/comparison/wave_FIX1_FIX2_light.gif) — `696×564`, `6,411,430 bytes`, SHA-256 `49611877E1142B21E0609EB1B456155A6338D44981C1352A651DE6EDA0EB9E9E`
5. **GIF toàn thân `FIX1 | FIX2` trên nền tối (60 khung × 50 ms = 3.0s):**
   - [wave_FIX1_FIX2_dark.gif](file:///d:/2.5D-Character-Studio/runs/wolf-lab/fix2/comparison/wave_FIX1_FIX2_dark.gif) — `696×564`, `6,177,453 bytes`, SHA-256 `F8E52918BA10E7FACE0B7A4B002614F9148555FDAC7EF0DD2D4AD9AE0E2D05F0`
6. **GIF riêng `FIX2 Combined` (110 khung × 50 ms = 5.5s):**
   - [FIX2_combined.gif](file:///d:/2.5D-Character-Studio/runs/wolf-lab/fix2/comparison/FIX2_combined.gif) — `380×615`, `7,301,506 bytes`, SHA-256 `1D7249F5392FEFAD0F0B18715938E1C5757E8C02EC7B1D450F1DE894ECDFEE9C`

**Ảnh đối chiếu trực tiếp 3 khung tệ nhất của FIX1 (`Idle 046`, `Wave 035`, `Wave 044`) trên nền trắng & tối:**
- [worst_frames_FIX1_vs_FIX2.png](file:///d:/2.5D-Character-Studio/runs/wolf-lab/fix2/comparison/worst_frames_FIX1_vs_FIX2.png)

**Ảnh chụp thật trong Godot Wolf Lab Studio (`FIX2`):**
- [studio_wolf_fix2_A.png](file:///d:/2.5D-Character-Studio/runs/wolf-lab/fix2/A/checks/studio_wolf_fix2_A.png)

---

## 2. Nguồn gốc chi tiết lấy từ C Hybrid, cách cắt mask, căn khớp & vẽ bổ sung

Toàn bộ nguồn gốc, SHA-256, đa giác mask và ma trận biến đổi đồng dạng được ghi đầy đủ trong [c_hybrid_provenance.json](file:///d:/2.5D-Character-Studio/runs/wolf-lab/fix2/A/c_hybrid_provenance.json); các sprite tay tách thô được lưu kiểm chứng tại `runs/wolf-lab/fix2/A/expressions/c_extracted/`.

| Thành phần FIX2 | Nguồn sử dụng | SHA-256 nguồn | Cách cắt mask & căn khớp vào rig FIX1 | Phần vẽ/xử lý bổ sung |
|---|---|---|---|---|
| `hand_L_fist` (nghỉ) | Gốc nhân vật A (`sheet.png`) | `9E541AC5...69F9A` | Giữ nguyên bàn tay nắm gốc của A (đã làm sạch mẩu viền đuôi bám ở mép dưới) để khung nghỉ khớp 100% ảnh gốc. | Không. |
| `hand_L_mid1` (mở dần) | `runs/asf-wolf/v3/sprites/frames/frame-01.png` (`C-01`) | `74FC662F...B6F8` | Cắt theo đường cổ tay `(57, 232)–(78, 256)` trong ROI `[(10,224)..(84,302)]` (không chạm tóc); căn đồng dạng (`scale_2k = 3.3804`, `scale_05x = 1.6902`, `rot = -88.07°`) vào tâm cổ tay `glove_L` `(322.54, 875.10)`, rộng cổ găng `107.8 px` (2K). | Chỉ lấp lỗ specular nội bộ (`floodFill`), giữ nguyên nét & khe hở găng C-01. |
| `hand_L_mid` (bán mở) | `runs/asf-wolf/v3/sprites/frames/frame-02.png` (`C-02`) | `8B623B79...7EA4` | Cắt theo đường cổ tay `(71, 195)–(71, 234)` trong ROI `[(2,180)..(75,244)]` (hoàn toàn ngoài tóc); căn đồng dạng (`scale_2k = 2.7641`, `scale_05x = 1.3821`, `rot = -123.26°`) vào tâm cổ tay `(322.54, 875.10)`, rộng cổ găng `107.8 px`. | Chỉ lấp lỗ specular nội bộ (`floodFill`). |
| `hand_L_open` (vẫy 5 ngón) | `runs/asf-wolf/v3/sprites/frames/frame-03.png` (`C-03`) | `8F7D14D7...D49F` | Cắt theo đường cổ tay `(49, 209)–(78, 183)` bằng đa giác ôm sát kẽ ngón trỏ–ngón cái `(54,159)-(58,166)-(63,162)-(67,150)` kết hợp lọc loại trừ nền tóc bạc (`exclude_hair = true`) nên **0 pixel tóc hay mặt dính vào găng**; căn đồng dạng (`scale_2k = 2.8241`, `scale_05x = 1.4121`, `rot = +188.62°`) vào tâm `(321.38, 873.47)`, rộng cổ găng `110.0 px` (khớp 1:1 cổ tay A, không giật cỡ). | Tăng sắc nét nhẹ có mask ở vùng `alpha > 0.45` sau khi phóng `INTER_CUBIC` premultiplied để đồng bộ độ dày viền với nhân vật A. |
| `eye_L_closed`, `eye_R_closed`, `eye_L_half`, `eye_R_half` | Tham chiếu `runs/asf-wolf/v3/sprites/frames/frame-05.png` (`C-05`) | `316DD966...A684` | Mở rộng tách `eye_L`/`eye_R` gom trọn mí trên + đuôi mi + tròng trắng; tạo `face_under_eyes` (`z=58`) bằng `cv2.inpaint(..., INPAINT_TELEA)` theo sắc da thực xung quanh, khóa chặt ngoài tóc thật và dưới lông mày; bỏ hoàn toàn nét `crease_rgb` gây hai vệt nâu của FIX1. | Vẽ lại đúng **1 đường mi cong gọn, sắc, thuôn hai đầu** theo tinh thần sạch sẽ của `C-05` trên nền da sạch, giữ nguyên 100% lông mày, mái tóc, miệng và cằm gốc của A. |

---

## 3. Khắc phục tận gốc 4 nhóm lỗi trực quan từ FIX1

1. **Đốm tóc rời `Idle 046` (`78 px` tại `(261, 402)`) & mẩu đen rời dưới tay áo `Wave 034–044` (`44 px` tại `(273, 426..436)`):**
   - **Nguyên nhân gốc phát hiện được:** Cả hai lỗi phát sinh từ: (a) một mẩu đầu ngọn tóc trái ở tọa độ 2K `(205, 669)` bị phân nhầm vào `sleeve_L` rồi bị `shoulder_L_cap` phóng rộng vào `head_main`; và (b) `shoulder_L_cap` nhảy qua khe trống `10 px` ở đáy ống tay áo bám nhầm sang túi hông `torso_outfit` (`(379, 847)`, `177 px` ở 2K = `44 px` ở 0.5x).
   - **Cách sửa trong `processing/wolf_fix2.py`:** Thu hồi toàn bộ ngọn tóc trái về `head_main`, làm sạch liên thông hậu-Voronoi bảo toàn `0 missing / 0 overlap`, giới hạn `shoulder_L_cap` chỉ thuộc vùng vai trên và chỉ giữ thành phần liên thông trực tiếp với `sleeve_L`.
2. **Dải màu da thừa lồi dưới cổ tay & cổ tay áo (`Wave 035`, `Wave 044` trên nền trắng):**
   - **Nguyên nhân gốc:** FIX1 đặt `elbow_L_cap` (`z=75`) và `forearm_L` (`z=76`) **đè lên trên** `sleeve_L` (`z=74`) bằng 2 khối giãn tròn `radius = 22 px` không có viền tối, làm dải da lồi ra ngoài ống tay áo và cổ găng.
   - **Cách sửa:** Đưa thứ tự z trong cánh tay trái về đúng giải phẫu: `sleeve_L_cuff_interior` (`z=72`, lòng ống tay áo tối) → `elbow_L_joint` (`z=73`, khớp khuỷu bo tròn **có viền tối**, nằm sau cổ tay áo) → `forearm_L` (`z=74`) + `wrist_L_joint` (`z=74`, lõi cổ tay hẹp hơn cổ găng, **có viền tối**) → `sleeve_L` (`z=76`) → `glove_L` (`z=78`). Toàn bộ cánh tay vẫn nằm hẳn phía trên `head_main` (`z=56`) và `scarf_neck` (`z=68`), không có đảo z đột ngột.
3. **Mắt nhắm dư hai vệt nâu & đường cằm nhân đôi (`Wave 035`):**
   - **Nguyên nhân gốc:** (a) Miệng và vài lát viền cằm nâu đỏ bị khớp nhầm vào `red_mask` của `scarf_neck`; (b) phần mí trên & tròng trắng sót lại trong `head_main` lọt vào `bangs_over_eyes` (`z=64`) đè lên mắt nhắm; (c) FIX1 vẽ thêm đường `crease_rgb` phía trên lông mi.
   - **Cách sửa:** Khóa `red_mask` chặt phía dưới đường cằm (`area >= 400`), đưa miệng và viền cằm 100% về `head_main`, chặn hoàn toàn tròng trắng không vào `bangs_over_eyes`, phục dựng nền da `face_under_eyes` bằng `INPAINT_TELEA`, và vẽ đơn nét mi cong gọn theo `C-05`.
4. **Hạt bụi `1–2 px` dọc rìa đuôi (70+ khung ở FIX1):**
   - Làm sạch ranh giới `tail` vs `glove_L` bằng bước gom mảnh nhỏ liên thông hậu-Voronoi, giảm mạnh tổng số khung có đảo điểm ảnh rời từ `143/230` xuống `24/230` và không còn bất kỳ mảnh tách rời nào lớn hơn `2 px`.

---

## 4. Số liệu kiểm toán toàn bộ 230 khung PNG (`FIX1` vs `FIX2`)

Áp dụng đúng công thức kiểm toán độc lập của `scripts/compare_wolf_fix1_c.py` (`alpha >= 128`, 8-connected components, tổng diện tích các thành phần ngoài thân chính, phạm vi `foot_bottom_y`):

| Chỉ số (230 PNG: Idle 60 + Wave 60 + Combined 110) | FIX1 | FIX2 | Thay đổi |
|---|---:|---:|---|
| **Tổng khung có đảo điểm ảnh rời (`alpha >= 128`)** | **143 / 230** | **24 / 230** | **-83.2%** |
| **Diện tích đảo rời cực đại toàn bộ 230 khung** | **78 px** | **2 px** | **-97.4%** |
| `Idle` (60 khung) — khung có đảo rời / cực đại | 26 / 60 · `78 px` (f046 `[261,402]`) | **9 / 60 · `2 px`** (f031 `[351,498]`) | Triệt tiêu hoàn toàn mảnh tóc `78 px` |
| `Wave` (60 khung) — khung có đảo rời / cực đại | 49 / 60 · `46 px` (f034/f044 `[273,426..436]`) | **2 / 60 · `1 px`** (f004 `[351,495]`) | Triệt tiêu hoàn toàn mảnh tay áo `44 px` |
| `Combined` (110 khung) — khung có đảo rời / cực đại | 68 / 110 · `77 px` (f038 `[261,402]`) | **13 / 110 · `2 px`** (f023 `[350,496]`) | Triệt tiêu hoàn toàn mọi mảnh > 2 px |
| `max_flipped_tris` (toàn bộ 230 khung) | `0` | **`0`** | Giữ nguyên tuyệt đối |
| Trượt gót `boot_L` / `boot_R` (`max_heel_slip_px`) | `0.0 px` / `0.0 px` | **`0.0 px` / `0.0 px`** | Giữ nguyên tuyệt đối |
| Biên độ đáy chân (`foot_bottom_y`) | `786..786` (`0 px`) | **`786..786` (`0 px`)** | Khóa mặt đất tuyệt đối |
| Lớp hiển thị / Thiếu pixel / Chồng pixel | `17` / `0` / `0` | **`17` / `0` / `0`** | Bảo toàn phân hoạch 100% |

**Cổng kiểm tra trực quan 7 khung bắt buộc (+ 2 khung chuyển tiếp `Wave 010/012`) phóng đại 2× nền trắng & tối:**
- Toàn bộ `Wave 000, 010, 012, 015, 025, 035, 044, 055` và `Idle 046` đều đạt **`0` đảo rời (`0 px`)** và **`0` tam giác lật** ([gate_report.json](file:///d:/2.5D-Character-Studio/runs/wolf-lab/fix2/gate_7frames/gate_report.json)).

---

## 5. Lệnh tái lập & kết quả kiểm thử (Godot Studio + Hồi quy)

### Lệnh tái lập toàn bộ FIX2 & 6 GIF so sánh
```powershell
# 1. Cổng kiểm tra trực quan 7 khung bắt buộc (2x nền trắng & tối)
.venv\Scripts\python.exe scripts/wolf_fix2.py --mode gate

# 2. Dựng đủ 230 khung PNG (Idle 60 / Wave 60 / Combined 110), rig.json & wolf_manifest.json
.venv\Scripts\python.exe scripts/wolf_fix2.py --mode full

# 3. Kiểm toán 230 khung FIX1 vs FIX2 & xuất đủ 6 GIF so sánh bắt buộc
.venv\Scripts\python.exe scripts/showcase_wolf_fix2.py

# 4. Kiểm thử Wolf Lab Studio trên FIX2 trong Godot 4.7.2 & chụp ảnh kiểm chứng
& "D:\Godot_v4.7.2-stable_win64_console.exe" --path godot --script res://../scripts/check_wolf_studio.gd -- --wolf-dir=D:\2.5D-Character-Studio\runs\wolf-lab\fix2 D:\2.5D-Character-Studio\runs\wolf-lab\fix2\A\checks\studio_wolf_fix2_A.png

# 5. Chạy toàn bộ kiểm thử hồi quy Python & Godot Studio
.venv\Scripts\python.exe -m unittest tests/test_wolf_fix2.py tests/test_wolf_fix1.py tests/test_wolf_01.py -v
& "D:\Godot_v4.7.2-stable_win64_console.exe" --headless --path godot --script res://../scripts/check_preview_studio.gd -- --auto --chibi
& "D:\Godot_v4.7.2-stable_win64_console.exe" --headless --path godot --script res://../scripts/check_preview_studio.gd -- --check-exports
```

### Log kiểm thử thực tế
- **Godot Wolf Lab Studio (`FIX2`):**
  ```text
  WOLF_STUDIO_CAPTURE_OK D:\2.5D-Character-Studio\runs\wolf-lab\fix2\A\checks\studio_wolf_fix2_A.png
  WOLF_STUDIO_OK dir=D:\2.5D-Character-Studio\runs\wolf-lab\fix2 version=wolf_01_fix2_v1.0.0 layers=17 clips=combined(110)/idle(60)/wave(60) ab_hidden=true
  ```
- **Python unit tests (`tests/test_wolf_fix2.py`, `tests/test_wolf_fix1.py`, `tests/test_wolf_01.py`):** `Ran 15 tests in 3.075s — OK`
- **Godot Chibi Lab & Export regressions:** `STUDIO_AUTO_OK`, `EXPORT_OK PNG + demo before/after`, `STUDIO_PREVIEW_OK` (mọi pipeline cũ giữ nguyên 100%).

---

## 6. Ghi nhận điểm nhỏ còn lại (trung thực để Codex kiểm tra)

- Ở `24/230` khung (9 khung `Idle`, 2 khung `Wave`, 13 khung `Combined`), vẫn còn đúng `1` điểm ảnh rời cực nhỏ kích thước **`1–2 px`** tại vùng `(350..351, 495..498)` (đầu góc nhọn viền dưới tay áo/túi áo chạm ngưỡng nhị phân `alpha = 128` khi xoay subpixel). Chúng tôi chủ động **không** xóa mù các thành phần nhỏ toàn cục hay làm mờ ảnh để che số liệu; kích thước `1–2 px` này không tạo vật thể tách rời nhìn thấy được trên cả nền trắng lẫn nền tối.
- Chưa phát hành lên `docs/showcase/*` hay GitHub — chờ Codex xem trực tiếp 6 GIF, ảnh Studio và nghiệm thu.
