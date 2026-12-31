# Báo cáo kết quả WOLF-01 FIX4 · Giữ đường bao túi và xóa mảng bù thừa dưới cánh tay

- **Trạng thái đề xuất:** `CHỜ DUYỆT` (sẵn sàng để Codex nghiệm thu độc lập)
- **Phạm vi:** Nhân vật **A (Khăn đỏ)** — giữ nguyên `runs/wolf-lab/fix3/` (cùng `fix2/`, `fix1/`, `v1/`, `asf-wolf/`, `docs/showcase/*`) làm mốc bất biến, xuất riêng vào `runs/wolf-lab/fix4/`. Không làm nhân vật B, chưa đăng GitHub.
- **Phiên bản manifest:** `wolf_01_fix4_v1.0.0` ([wolf_manifest.json](file:///d:/2.5D-Character-Studio/runs/wolf-lab/fix4/wolf_manifest.json))
- **SHA-256 ảnh nguồn (`runs/wolf-lab/source/sheet.png`):** `9E541AC5C3D278235093AE9D9BED05F40F92A2A29FCE400592195D99E9D69F9A` (bảo toàn 100%)

---

## 1. GIF đồng bộ `FIX3 | FIX4` & bảng 8 khung túi (`20 fps`, `50 ms/khung`, `loop=0`)

Toàn bộ GIF nằm trong `runs/wolf-lab/fix4/comparison/`, cùng camera và tỉ lệ, đã giải mã kiểm chứng đủ số khung, `duration = 50 ms`, `loop = 0`:

1. **Cận cảnh toàn bộ các túi suốt 60 khung Wave (`FIX3 Light | FIX4 Light | FIX4 Dark | FIX4 Green`):**
   - [pockets_FIX3_FIX4.gif](file:///d:/2.5D-Character-Studio/runs/wolf-lab/fix4/comparison/pockets_FIX3_FIX4.gif) — `1092×318`, `8,312,301 bytes`, SHA-256 `7C3E03259F49E21832E2F1BBFFC2B8EEAC316323D8044A61FB72D86CC91AD870`
2. **Cận cảnh vai, khăn & khoảng trống dưới cánh tay suốt 60 khung Wave (`FIX3 Light | FIX4 Light | FIX4 Green`):**
   - [shoulder_FIX3_FIX4.gif](file:///d:/2.5D-Character-Studio/runs/wolf-lab/fix4/comparison/shoulder_FIX3_FIX4.gif) — `998×318`, `7,628,104 bytes`, SHA-256 `AEA8AB4D51C768C497834D77519D51AE488B704E2C55179B5A203CEC570C985C`
3. **Toàn thân Wave đồng bộ (`FIX3 Light | FIX4 Light | FIX4 Dark`, 60 khung = 3.0s):**
   - [wave_FIX3_FIX4_full.gif](file:///d:/2.5D-Character-Studio/runs/wolf-lab/fix4/comparison/wave_FIX3_FIX4_full.gif) — `1046×564`, `8,899,692 bytes`, SHA-256 `A8CA0F91A3D4623CB373B01DBE512F7307F9E734B119CB338412C7F8106CEE84`
4. **GIF riêng `FIX4 Combined` (110 khung = 5.5s):**
   - [FIX4_combined.gif](file:///d:/2.5D-Character-Studio/runs/wolf-lab/fix4/comparison/FIX4_combined.gif) — `380×615`, `7,302,307 bytes`, SHA-256 `967A155361AFC2839AEEF2F290472E60AE3658FE87344BA30FACB946839A665F`

**Ảnh bảng 8 khung túi (`Wave 000, 009, 015, 023` / `035, 044, 051, 055`) & ảnh chẩn đoán 3 nền:**
- Bảng 8 khung túi FIX4 (nền trắng & nền xanh tương phản): [pockets_8frames_FIX4_light.png](file:///d:/2.5D-Character-Studio/runs/wolf-lab/fix4/comparison/pockets_8frames_FIX4_light.png) · [pockets_8frames_FIX4_green.png](file:///d:/2.5D-Character-Studio/runs/wolf-lab/fix4/comparison/pockets_8frames_FIX4_green.png)
- Đối chiếu trực tiếp `Wave 023, 035, 044` & `Idle 046` (`FIX3` vs `FIX4` trên trắng, tối, xanh): [key_frames_FIX3_vs_FIX4.png](file:///d:/2.5D-Character-Studio/runs/wolf-lab/fix4/comparison/key_frames_FIX3_vs_FIX4.png)
- Ảnh chẩn đoán trước tách / khi ẩn tay 2K (`A_rgba`, `torso_outfit`, lớp che `glove`/`sleeve` & 7 patch vai FIX3): [diag_pouch_and_jacket_2k.png](file:///d:/2.5D-Character-Studio/runs/wolf-lab/fix4/diagnostics/diag_pouch_and_jacket_2k.png) · [diag_chest_and_sleeve_2k.png](file:///d:/2.5D-Character-Studio/runs/wolf-lab/fix4/diagnostics/diag_chest_and_sleeve_2k.png) · [diag_fix3_shoulder_patches.png](file:///d:/2.5D-Character-Studio/runs/wolf-lab/fix4/diagnostics/diag_fix3_shoulder_patches.png)
- Ảnh chụp thật trong Godot Wolf Lab Studio (`FIX4`): [studio_wolf_fix4_A.png](file:///d:/2.5D-Character-Studio/runs/wolf-lab/fix4/A/checks/studio_wolf_fix4_A.png)

---

## 2. Chẩn đoán & xử lý từng khu vực lỗi

### Phần 1 · 4 vùng túi / vạt áo khi tay rời thân
1. **Túi thắt lưng (`belt_pouch` — xác nhận có lỗi ở FIX3, ĐÃ SỬA):**
   - **Nguyên nhân:** Ở tư thế nghỉ (`Wave 000`), bàn tay găng `glove_L` (`z=78`) che mất cạnh trái dưới và góc dưới-trái túi thắt lưng (2K `x=371..396, y=886..958`) trong ảnh gốc `sheet.png` — phần bị che chưa có lớp phục dựng nên khi nâng tay (`Wave 009–051`) túi bị khoét lõm theo dáng găng.
   - **Cách sửa:** Tạo lớp vẽ bổ sung lưu tách riêng tại [belt_pouch_occluded_corner.png](file:///d:/2.5D-Character-Studio/runs/wolf-lab/fix4/A/patches/belt_pouch_occluded_corner.png) (`z=37`, gắn vào cùng mesh `torso_outfit` theo đúng trọng số vùng `hips`, nằm hoàn toàn **phía sau** `glove_L` `z=78`). Đường cong nối liền từ mép nắp trên `(376.5, 870)` qua cạnh trái `(372, 918)` xuống góc bo tròn tự nhiên `(376.5, 949)` và hòa vào đáy túi `(406, 958)`, lấy màu da nâu, bóng vát đáy và viền tối `~6.5 px` trực tiếp từ thân túi (không lấy màu găng, không làm hộp vuông giả). Khi hạ tay (`Wave 000 / 055`), găng che lại tự nhiên (`223 px` găng phủ trên góc phục dựng, không vẽ túi đè lên găng).
2. **Góc vạt áo trái có viền cam (`jacket_left_hem` — xác nhận có lỗi ở FIX3, ĐÃ SỬA):**
   - **Nguyên nhân:** `torso_behind_sleeve_L` của FIX3 không có đường viền khép và lấy nhầm sắc cam-nâu ở giữa mép áo trái.
   - **Cách sửa:** Thay bằng lớp phục dựng lưu riêng [jacket_left_hem_corner.png](file:///d:/2.5D-Character-Studio/runs/wolf-lab/fix4/A/patches/jacket_left_hem_corner.png) (`z=35`, gắn cùng mesh `torso_outfit`, nằm sau `sleeve_L` `z=76`), lấy mẫu duy nhất vải tối (`S < 55`, sạch 100% sắc cam thừa) kèm nét viền khép góc vạt `(392, 816) → (418, 823.5)`.
3. **Túi ngực / vạt áo phải (`chest_flap` — xác nhận KHÔNG có lỗi gốc):**
   - Kiểm tra 2K ([diag_chest_and_sleeve_2k.png](file:///d:/2.5D-Character-Studio/runs/wolf-lab/fix4/diagnostics/diag_chest_and_sleeve_2k.png)) xác nhận nguyên vẹn 100%, không bị cánh tay trái che ở mọi khung hình — giữ nguyên không vẽ đè.
4. **Túi trên tay áo (`sleeve_pocket` — xác nhận lớp gốc nguyên vẹn, chỉ bị `shoulder_L_cap` bao mờ ở FIX3, ĐÃ SỬA):**
   - Lớp gốc `sleeve_L.png` giữ đủ nắp, khóa bạc, dải cam và viền tối. Thu gọn `shoulder_L_cap` chỉ còn chỏm vai trên (`36%` chiều cao ống tay áo, nằm hẳn phía trên túi tay áo) giúp túi trên tay áo sắc nét tuyệt đối suốt 60 khung Wave.

### Phần 2 · Vai, khăn và mảng tối thừa dưới cánh tay (`Wave 023, 035, 044`, `Combined 073` & `Idle 046`)
- **Kết quả kiểm thử bật/tắt (ablation) các lớp vá FIX3 tại `Wave 035` ROI `x=[280,365), y=[425,483)`:**
  - `FIX3 full`: `1,690 px` nền FIX2 chuyển thành tiền cảnh (mảng tối ngang dưới nách).
  - Tắt `neck_shoulder_underlay`: giảm mạnh `1,690 → 341 px` (thủ phạm chính: `1,349 px`).
  - Tắt thêm `scarf_tail_root`: giảm `341 → 111 px` (dải khăn đỏ mờ thừa cạnh đuôi khăn: `230 px`).
  - Tắt thêm `shoulder_L_cap`: giảm `111 → 49 px` (vành than mờ dưới ống tay áo: `62 px`).
- **Giải pháp giới hạn chặt theo mặt tiếp xúc thực tế:**
  - `neck_shoulder_underlay` (`z=34`, xương `torso`): giới hạn chặt ở dải cổ–vai trên (`yy <= chin_y + 122`, tức `y <= 411` trên canvas — nằm hẳn phía trên khoảng trống dưới nách `y = 425..483`).
  - `scarf_tail_root` (`z=39`): giới hạn chặt tại chỗ nhét đuôi khăn vào cổ khăn và `44%` vai trên (`yy <= chin_y + 142`), xóa sạch dải đỏ mờ treo dọc theo đuôi khăn.
  - `shoulder_L_cap` (`z=72`): giới hạn chặt tại chỏm vai trên (`36%` chiều cao tay áo, `radius = 12`), xóa sạch vành than mờ khi nâng tay.

---

## 3. Bảng số liệu kiểm toán `FIX3` vs `FIX4` & kiểm thử từng túi (60 khung Wave)

### A. Diện tích thừa dưới cánh tay (`x=[280,365), y=[425,483)`) & khe alpha nội bộ (`Idle 046`, `Wave 035`)

| Chỉ số (từ [audit_fix3_vs_fix4.json](file:///d:/2.5D-Character-Studio/runs/wolf-lab/fix4/comparison/audit_fix3_vs_fix4.json)) | FIX3 | FIX4 | Thay đổi |
|---|---:|---:|---|
| **`Wave 023` pixel chuyển nền→tiền cảnh trong ROI dưới tay** | `1,758 px` | **`1 px`** | **-99.94%** |
| **`Wave 035` pixel chuyển nền→tiền cảnh trong ROI dưới tay** | `1,690 px` | **`4 px`** | **-99.76%** |
| **`Wave 044` pixel chuyển nền→tiền cảnh trong ROI dưới tay** | `1,572 px` | **`5 px`** | **-99.68%** |
| **`Combined 073` pixel chuyển nền→tiền cảnh trong ROI dưới tay** | `1,758 px` | **`1 px`** | **-99.94%** |
| **Khe alpha vùng cằm–khăn–vai `Idle 046` (`x=310..450, y=335..410`)** | `0` lỗ (`0 px`) | **`0` lỗ (`0 px`)** | Giữ kín tuyệt đối |
| **Tổng khung có lỗ vùng cằm–khăn–vai trên 230 PNG** | `0 / 230` | **`0 / 230`** | Giữ kín 100% |
| **Khe alpha vùng mắt chớp `Wave 035` (`x=320..515, y=225..360`)** | `0` lỗ (`0 px`) | **`0` lỗ (`0 px`)** | Giữ nguyên |
| **Tai mềm hệ quy chiếu đầu (`tip_amp` / `root_slip` trái & phải)** | `20.90/0.0` · `14.46/0.0` | **`20.90/0.0` · `14.46/0.0`** | Bảo toàn 100% FIX3 |
| **Đảo rời 230 khung (`alpha >= 128`)** | `46/230` (max `2 px`) | **`37/230` (max `2 px`)** | Cải thiện thêm (`Idle` max `1 px`) |
| **Tam giác lật / trượt gót / đáy chân `foot_bottom_y`** | `0` / `0.0 px` / `786..786` | **`0` / `0.0 px` / `786..786`** | Bảo toàn 100% |

### B. Kiểm thử từng túi trong hệ tọa độ điểm neo trên đủ 60 khung Wave ([pocket_anchor_audit_60frames.json](file:///d:/2.5D-Character-Studio/runs/wolf-lab/fix4/pocket_tests/pocket_anchor_audit_60frames.json))

| Túi / Vạt | Xương neo | Khác biệt hiện tay vs ẩn tay ngoài vùng che (max 60f) | Khung xấu nhất khi Nâng (`0–15`) | Khung xấu nhất khi Giữ (`16–44`) | Khung xấu nhất khi Hạ (`45–59`) | Ghi chú |
|---|---|---:|---|---|---|---|
| **`belt_pouch`** | `hips` | **`0 px`** | f007 (`3 px` rìa warp) | f042 (`19 px` rìa warp) | f045 (`19 px` rìa warp) | Phục dựng đủ góc & viền; `Wave 000` găng phủ `223 px` đúng thứ tự z |
| **`jacket_left_hem`** | `torso` | **`0 px`** | f001 (`1 px`) | f041 (`2 px`) | f055 (`3 px`) | Góc vạt trái khép nét sạch, không kéo theo tay |
| **`chest_flap`** | `torso` | **`0 px`** | f014 (`99 px` biến dạng mềm vùng eo) | f025 (`112 px` biến dạng mềm vùng eo) | f045 (`24 px`) | `0 px` sai khác hiện/ẩn tay; độ lệch nhỏ hoàn toàn do độ cong mềm `torso↔hips` |
| **`sleeve_pocket`** | `sleeve_L` | **`0 px`** | f009 (`6 px` rìa xoay) | f043 (`6 px` rìa xoay) | f051 (`6 px` rìa xoay) | Đi liền theo `sleeve_L`, không biến dạng góc |

---

## 4. Lệnh tái lập & kết quả kiểm thử (Godot Studio + 27 Unit Tests)

```powershell
# 1. Cổng kiểm tra 8 khung túi, đo diện tích thừa dưới tay & khe alpha Idle 046
.venv\Scripts\python.exe scripts/wolf_fix4.py --mode gate

# 2. Dựng đủ 230 khung PNG FIX4, kiểm toán 60 khung túi theo điểm neo, rig.json & wolf_manifest.json
.venv\Scripts\python.exe scripts/wolf_fix4.py --mode full

# 3. Kiểm toán FIX3 vs FIX4 & xuất 4 GIF so sánh + bảng 8 khung túi + ảnh đối chiếu 3 nền
.venv\Scripts\python.exe scripts/showcase_wolf_fix4.py

# 4. Kiểm thử Godot Wolf Lab Studio trỏ đúng thư mục fix4 & chụp ảnh kiểm chứng
& "D:\Godot_v4.7.2-stable_win64_console.exe" --path godot --script res://../scripts/check_wolf_studio.gd -- --wolf-dir=D:\2.5D-Character-Studio\runs\wolf-lab\fix4 D:\2.5D-Character-Studio\runs\wolf-lab\fix4\A\checks\studio_wolf_fix4_A.png

# 5. Chạy toàn bộ 27 kiểm thử hồi quy Python & 2 kiểm thử hồi quy Godot Studio
.venv\Scripts\python.exe -m unittest tests/test_wolf_fix4.py tests/test_wolf_fix3.py tests/test_wolf_fix2.py tests/test_wolf_fix1.py tests/test_wolf_01.py -v
& "D:\Godot_v4.7.2-stable_win64_console.exe" --headless --path godot --script res://../scripts/check_preview_studio.gd -- --auto --chibi
& "D:\Godot_v4.7.2-stable_win64_console.exe" --headless --path godot --script res://../scripts/check_preview_studio.gd -- --check-exports
```

### Log kiểm thử thực tế
- **Godot Wolf Lab Studio (`FIX4`):**
  ```text
  WOLF_STUDIO_CAPTURE_OK D:\2.5D-Character-Studio\runs\wolf-lab\fix4\A\checks\studio_wolf_fix4_A.png
  WOLF_STUDIO_OK dir=D:\2.5D-Character-Studio\runs\wolf-lab\fix4 version=wolf_01_fix4_v1.0.0 layers=17 clips=combined(110)/idle(60)/wave(60) ab_hidden=true
  ```
- **Python unit tests (`fix4 + fix3 + fix2 + fix1 + wolf_01`):** `Ran 27 tests in 5.546s — OK`
- **Godot Chibi Lab & Export regressions:** `STUDIO_AUTO_OK`, `EXPORT_OK PNG + demo before/after`, `STUDIO_PREVIEW_OK`
- **Trạng thái:** Không còn túi khuyết góc và không còn mảng bù tối lộ ra nền dưới cánh tay — chuyển `CHỜ DUYỆT` để Codex nghiệm thu trước khi công bố.
