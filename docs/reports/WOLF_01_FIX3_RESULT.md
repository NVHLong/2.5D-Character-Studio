# Báo cáo kết quả WOLF-01 FIX3 · Gốc tai mềm và đường nối

- **Trạng thái đề xuất:** `CHỜ DUYỆT` (sẵn sàng để Codex nghiệm thu độc lập)
- **Phạm vi:** Nhân vật **A (Khăn đỏ)** — giữ nguyên `runs/wolf-lab/fix2/` (cùng `fix1/`, `v1/`, `asf-wolf/`, `docs/showcase/*`) làm mốc bất biến, xuất riêng vào `runs/wolf-lab/fix3/`. Không làm nhân vật B, chưa đăng GitHub.
- **Phiên bản manifest:** `wolf_01_fix3_v1.0.0` ([wolf_manifest.json](file:///d:/2.5D-Character-Studio/runs/wolf-lab/fix3/wolf_manifest.json))
- **SHA-256 ảnh nguồn (`runs/wolf-lab/source/sheet.png`):** `9E541AC5C3D278235093AE9D9BED05F40F92A2A29FCE400592195D99E9D69F9A` (bảo toàn 100%)

---

## 1. GIF đồng bộ `FIX2 | FIX3` & ảnh kiểm chứng trên 3 nền (trắng, tối, xanh tương phản)

Toàn bộ 5 GIF nằm tại `runs/wolf-lab/fix3/comparison/`, đều đã giải mã kiểm chứng: `20 fps` (`50 ms/khung`), `loop = 0`, nhãn nằm ngoài vùng nhân vật:

1. **Cận cảnh hai tai (`FIX2 Dark | FIX3 Dark | FIX3 Green`, 60 khung Idle = 3.0s, gắn dấu `*` tại `010, 015, 020, 025, 035, 040`):**
   - [ears_FIX2_FIX3.gif](file:///d:/2.5D-Character-Studio/runs/wolf-lab/fix3/comparison/ears_FIX2_FIX3.gif) — `1088×290`, `6,259,466 bytes`, SHA-256 `81C33E59F8CA8695A92FEF8B855E3055E3C2EBF403B3059122FD4AD7905D3278`
2. **Cận cảnh cằm – khăn – vai trái – mắt chớp – ngón tay (`FIX2 Light | FIX3 Light | FIX3 Dark | FIX3 Green`, 40 khung quét trực tiếp qua `Idle 046` & `Wave 035`):**
   - [chin_shoulder_FIX2_FIX3.gif](file:///d:/2.5D-Character-Studio/runs/wolf-lab/fix3/comparison/chin_shoulder_FIX2_FIX3.gif) — `1132×300`, `5,118,070 bytes`, SHA-256 `F226F32D37B2075A89F7FDA69E8952DAECB2F7051A235E4A766534F40301E55D`
3. **Toàn thân Idle đồng bộ (`FIX2 Light | FIX3 Light | FIX3 Dark`, 60 khung = 3.0s):**
   - [idle_FIX2_FIX3_full.gif](file:///d:/2.5D-Character-Studio/runs/wolf-lab/fix3/comparison/idle_FIX2_FIX3_full.gif) — `1046×564`, `9,039,137 bytes`, SHA-256 `733D8BC4561FEE167E111DCCECBB6B2FA9B4418BB66091DDD4A40049416FEF06`
4. **Toàn thân Wave đồng bộ (`FIX2 Light | FIX3 Light | FIX3 Dark`, 60 khung = 3.0s):**
   - [wave_FIX2_FIX3_full.gif](file:///d:/2.5D-Character-Studio/runs/wolf-lab/fix3/comparison/wave_FIX2_FIX3_full.gif) — `1046×564`, `9,047,042 bytes`, SHA-256 `0D794272C62F5CCA32181AE82B8FC28BB66B9294673714478BC405FA5394138E`
5. **GIF riêng `FIX3 Combined` (110 khung = 5.5s):**
   - [FIX3_combined.gif](file:///d:/2.5D-Character-Studio/runs/wolf-lab/fix3/comparison/FIX3_combined.gif) — `380×615`, `7,318,393 bytes`, SHA-256 `B0EB40BB6F39A370A22F27481D5D4408AE97D1D0B666C58CF89BFD586B1C1160`

**Ảnh tĩnh kiểm chứng 2× trên 3 nền (trắng, tối, xanh tương phản `#00FF6E`):**
- Đối chiếu hai tai tại các cực trị `Idle 015, 020, 038, 040`: [ears_keyframes_FIX2_vs_FIX3.png](file:///d:/2.5D-Character-Studio/runs/wolf-lab/fix3/comparison/ears_keyframes_FIX2_vs_FIX3.png)
- Đối chiếu cằm/khăn/vai `Idle 046` & mắt/ngón tay `Wave 035`: [chin_eyes_FIX2_vs_FIX3.png](file:///d:/2.5D-Character-Studio/runs/wolf-lab/fix3/comparison/chin_eyes_FIX2_vs_FIX3.png)
- Tách từng lớp 2K gốc tai (`ear_L`, `ear_R`, `head_main`, `head_behind_ears`, `ear_L_root_hidden`, `ear_R_root_hidden`): [fix3_ear_layers_2k.png](file:///d:/2.5D-Character-Studio/runs/wolf-lab/fix3/ear_tests/fix3_ear_layers_2k.png)
- Kiểm thử độc lập từng tai (`earL_only ±16.5°`, `earR_only ±16.5°`, `both_ears_head_tilt`): [isolated_ear_tests_2x.png](file:///d:/2.5D-Character-Studio/runs/wolf-lab/fix3/ear_tests/isolated_ear_tests_2x.png)
- Ảnh chụp thật trong Godot Wolf Lab Studio (`FIX3`): [studio_wolf_fix3_A.png](file:///d:/2.5D-Character-Studio/runs/wolf-lab/fix3/A/checks/studio_wolf_fix3_A.png)

---

## 2. Nguyên nhân gốc & giải pháp FIX3

### Ưu tiên 1 · Sửa dứt điểm lỗi tai vẫy cắt vào đầu (`Idle 010, 015, 020, 025, 035, 040`)
- **Nguyên nhân gốc ở FIX2 (đã xác nhận từ từng lớp 2K và `runs/wolf-lab/codex-fix2-ears.gif`):**
  1. FIX2 cắt `ear_L` và `ear_R` bằng đường thẳng chéo: `ear_L` cướp nửa vòng cung nét đỉnh đầu (`head_main`) và cắt ngang phần lông trắng trong tai; `ear_R` bị đường thẳng cắt ngang qua giữa thân tai khiến 40% dưới của tai phải dính chết vào `head_main`.
  2. FIX2 gắn `ear_L` và `ear_R` dưới dạng **khối cứng (`rigid`)** xoay quanh điểm trục nên khi vẫy `±13°`, mép chân tai trượt tới `14.11 px` (`ear_L` tại `Idle 015`) và `6.08 px` (`ear_R` tại `Idle 035`), tạo vệt trắng nhô ra bên trái, đứt nét đỉnh đầu và vệt cắt ngang ở tai phải.
- **Giải pháp trong `processing/wolf_fix3.py`:**
  1. **Tách theo đúng đường cong giải phẫu gốc tai:**
     - `ear_L`: bám đường cong `(260, 228) → (316, 258) → (384, 216) → (434, 148)` (2K), giữ trọn 100% nét ngoài + lông trắng trong tai, **0 pixel tóc đỉnh đầu bị kéo sang `ear_L`**.
     - `ear_R`: bám đúng vòm đỉnh đầu `(576, 158) → (648, 198) → (718, 268)` (2K), giữ nguyên vòm nét đỉnh đầu liền mạch trong `head_main` phía trước (`z=56`), còn toàn bộ thân & lông trong tai phải nằm trọn trong `ear_R` (`z=48`).
  2. **Mesh mềm LBS 2 xương mịn (`grid_step = 8`, `head → ear_L / ear_R`) cho cả lớp tai và chân tai ẩn (`ear_L/R_root_hidden`):**
     - Khóa cứng toàn bộ đường gốc tai (`s ≤ 0.10`): `w_head = 1.0`, `w_ear = 0.0` → **độ trượt chân tai trong hệ quy chiếu đầu = `0.00 px`**.
     - Tăng dần mượt bằng đa thức `smootherstep` qua thân tai & cụm lông trong (`s ∈ (0.10, 0.76)`), đạt `w_ear = 1.0` ở phần ngọn (`s ≥ 0.76`) → nét ngoài và lông trong cùng uốn liền một khối, tuyệt đối không lộ mép cắt ngang.
     - Phục dựng tóc đỉnh đầu liên tục dưới gốc tai (`head_behind_ears`, `z=46`) và phần chân tai ẩn (`ear_L/R_root_hidden`, `z=49/47`) nằm gọn bên trong silhouette đã co (`erode 15×15`).
  3. **Không khóa tai hay giảm biên độ:** Điều chỉnh biên độ góc xương tai lên `16.5°` (giữ nguyên chu kỳ và độ trễ pha của FIX2) để biên độ quét của ngọn tai trong hệ quy chiếu đầu thậm chí sinh động hơn FIX2.

### Ưu tiên 2 · Sửa dứt điểm các lỗi còn lại của FIX2
1. **Khe hở cằm, khăn và vai trái (`Idle 046`, vùng kiểm tra Codex `x=310..450, y=335..410`):**
   - Bổ sung lớp lót nội bộ `neck_shoulder_underlay` (`z=34`, xương `torso`) nằm chặt trong silhouette đã co (0 lem ra nền ngoài), mở rộng `chin_behind_scarf` (`z=55`), `scarf_tail_root` (`z=39`), và nối `shoulder_L_cap` (`z=72`) vào đúng vùng tiếp giáp vai trên (chỉ giữ thành phần liên thông với `sleeve_L` để không tạo mảnh rời).
2. **Mép da gần mắt và khe alpha quanh tóc mái khi chớp (`Wave 035`):**
   - Cho `face_under_eyes` (`z=58`) luồn sâu thêm `10 px` **phía sau** `bangs_over_eyes` (`z=64`) với `alpha = 255` (chỉ feather mượt `10 px` ở phần rìa da hở), đảm bảo `eye_target` luôn bao trùm trọn 100% `eye_u` (`(eye_target & ~brow_guard) | dilate(eye_u, 5×5)`) → **0 lỗ xanh quanh mắt**.
3. **Viền ngón trỏ sát tóc (`Wave 035`):**
   - Mở rộng +2 px mép phải ngón trỏ trong đa giác tách `C-03` (`(50,125) → (56,159)`), khôi phục 100% nét mực tối dọc cạnh phải ngón trỏ (vẫn loại sạch sợi tóc nền phía sau) và giới hạn làm nét nhẹ strictly trong vùng lõi alpha đã co (`erode 7×7`) để không tạo viền sáng quanh ngón tay.

---

## 3. Bảng số liệu đo đạc `FIX2` vs `FIX3` (từ [audit_fix2_vs_fix3.json](file:///d:/2.5D-Character-Studio/runs/wolf-lab/fix3/comparison/audit_fix2_vs_fix3.json))

### A. Biên độ ngọn tai & độ trượt chân tai trong hệ quy chiếu đầu (Idle 60 khung)

| Tai | Chỉ số (hệ quy chiếu đầu `head`) | FIX2 (khối cứng) | FIX3 (mesh mềm 2 xương) | Kết luận |
|---|---|---:|---:|---|
| **`ear_L`** | Biên độ dịch chuyển ngọn tai (`tip_amp_px`) | `14.47 px` | **`20.90 px`** | Tăng +44%, không giảm biên độ để che lỗi |
| **`ear_L`** | Độ trượt chân tai cực đại (`root_slip_px`) | `14.11 px` (tệ nhất f015) | **`0.00 px`** | **Khóa gốc tuyệt đối (`-100%`)** |
| **`ear_R`** | Biên độ dịch chuyển ngọn tai (`tip_amp_px`) | `8.29 px` | **`14.46 px`** | Tăng +74%, không giảm biên độ để che lỗi |
| **`ear_R`** | Độ trượt chân tai cực đại (`root_slip_px`) | `6.08 px` (tệ nhất f035) | **`0.00 px`** | **Khóa gốc tuyệt đối (`-100%`)** |

### B. Kiểm toán toàn bộ 230 khung PNG (khe alpha cằm/vai/mắt, đảo rời, tam giác lật, bám gót)

| Chỉ số kiểm toán | FIX2 | FIX3 | Thay đổi |
|---|---:|---:|---|
| **Vùng cằm/khăn/vai `Idle 046` (`x=310..450, y=335..410`, `alpha<128`, `area>3 px`)** | `7` lỗ · **`204 px`** (lỗ `51 px` tại `(355,384)`) | **`0` lỗ · `0 px`** | **Triệt tiêu 100%** |
| **Tổng khung có lỗ vùng cằm/khăn/vai trên toàn bộ 230 PNG** | `227 / 230` (max `212 px`) | **`0 / 230` (`0 px`)** | **Triệt tiêu 100%** |
| **Vùng mắt chớp `Wave 035` (`x=320..515, y=225..360`, `alpha<128`, `area>=2 px`)** | `13` lỗ · **`58 px`** | **`0` lỗ · `0 px`** | **Triệt tiêu 100%** |
| **Tam giác lật (`max_flipped_tris`, 230 khung + 5 ca thử tai độc lập)** | `0` | **`0`** | Giữ vững 0 |
| **Trượt gót `boot_L` / `boot_R` & đáy chân `foot_bottom_y`** | `0.0 px` · `786..786` | **`0.0 px` · `786..786`** | Giữ nguyên tuyệt đối |
| **Diện tích đảo rời cực đại (230 khung, `alpha >= 128`)** | `2 px` (`24/230` khung) | **`2 px`** (`46/230` khung, toàn bộ là điểm rìa subpixel `1–2 px`) | Không còn bất kỳ mảnh > 2 px |
| **Phân hoạch `layers_visible` (17 lớp)** | `0` thiếu / `0` chồng | **`0` thiếu / `0` chồng** | Bảo toàn 100% |

---

## 4. Lệnh tái lập & kết quả kiểm thử (Godot Studio + 21 Unit Tests)

```powershell
# 1. Kiểm thử độc lập từng tai, xuất từng lớp gốc tai & cổng 2x trên 3 nền (trắng/tối/xanh)
.venv\Scripts\python.exe scripts/wolf_fix3.py --mode gate

# 2. Dựng đủ 230 khung PNG FIX3, rig.json & wolf_manifest.json
.venv\Scripts\python.exe scripts/wolf_fix3.py --mode full

# 3. Kiểm toán FIX2 vs FIX3 & xuất toàn bộ 5 GIF đồng bộ + ảnh đối chiếu 3 nền
.venv\Scripts\python.exe scripts/showcase_wolf_fix3.py

# 4. Kiểm thử Wolf Lab Studio trên đúng thư mục fix3 trong Godot 4.7.2 & chụp ảnh kiểm chứng
& "D:\Godot_v4.7.2-stable_win64_console.exe" --path godot --script res://../scripts/check_wolf_studio.gd -- --wolf-dir=D:\2.5D-Character-Studio\runs\wolf-lab\fix3 D:\2.5D-Character-Studio\runs\wolf-lab\fix3\A\checks\studio_wolf_fix3_A.png

# 5. Chạy toàn bộ bộ kiểm thử hồi quy Python & Godot Studio
.venv\Scripts\python.exe -m unittest tests/test_wolf_fix3.py tests/test_wolf_fix2.py tests/test_wolf_fix1.py tests/test_wolf_01.py -v
& "D:\Godot_v4.7.2-stable_win64_console.exe" --headless --path godot --script res://../scripts/check_preview_studio.gd -- --auto --chibi
& "D:\Godot_v4.7.2-stable_win64_console.exe" --headless --path godot --script res://../scripts/check_preview_studio.gd -- --check-exports
```

### Log xác minh thực tế
- **Godot Wolf Lab Studio (`FIX3`):**
  ```text
  WOLF_STUDIO_CAPTURE_OK D:\2.5D-Character-Studio\runs\wolf-lab\fix3\A\checks\studio_wolf_fix3_A.png
  WOLF_STUDIO_OK dir=D:\2.5D-Character-Studio\runs\wolf-lab\fix3 version=wolf_01_fix3_v1.0.0 layers=17 clips=combined(110)/idle(60)/wave(60) ab_hidden=true
  ```
- **Python regressions (`test_wolf_fix3 + fix2 + fix1 + wolf_01`):** `Ran 21 tests in 4.319s — OK`
- **Godot Chibi Lab & Export regressions:** `STUDIO_AUTO_OK`, `EXPORT_OK PNG + demo before/after`, `STUDIO_PREVIEW_OK`

---

## 5. Ghi nhận khung xấu nhất & điểm nhỏ còn lại

- **Khung xấu nhất theo chỉ số mảnh rời 8-connected (`alpha >= 128`):** `Idle 031` (`2 px` tại `(351, 498)`), `Wave 028` (`2 px`), `Combined 023` (`2 px`) — chỉ là 1–2 pixel rìa chống răng cưa chạm ngưỡng `alpha = 128` ở mép dưới túi áo/tay áo, không tạo vật thể tách rời trên cả 3 nền.
- **Khung xấu nhất theo khe alpha nội bộ vùng cằm/khăn/vai và mắt:** **`0 px`** trên toàn bộ 230 khung hình.
- Chưa đăng GitHub, chưa ghi đè `docs/showcase/*` — chờ Codex xem trực tiếp các GIF đồng bộ và nghiệm thu.
