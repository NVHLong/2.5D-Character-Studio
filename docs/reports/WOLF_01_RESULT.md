# Báo cáo kiểm thử và bàn giao WOLF-01 · Chibi Lab (Ưu tiên A quàng khăn đỏ)

- **Trạng thái:** **CHỜ DUYỆT** *(không tự tuyên bố nghiệm thu; chờ Codex kiểm tra độc lập)*
- **Phiên bản:** `wolf_01_v1.0.0`
- **Phạm vi thực hiện:** Hoàn thành đầy đủ **W01–W05 cho Mẫu A (quàng khăn đỏ)** theo mục "Phạm vi ưu tiên" trong [ANTIGRAVITY_WOLF_01.md](file:///d:/2.5D-Character-Studio/ANTIGRAVITY_WOLF_01.md).
- **Trạng thái Mẫu B (áo choàng lót cam):** **chưa thử** *(bỏ chuyển trang phục và GIF hai mẫu; không tính B là lỗi hoặc đã đạt)*.
- **Nguồn mỹ thuật duy nhất:** [sheet.png](file:///d:/2.5D-Character-Studio/runs/wolf-lab/source/sheet.png) — SHA-256 `9E541AC5C3D278235093AE9D9BED05F40F92A2A29FCE400592195D99E9D69F9A` (nguyên vẹn trước và sau chạy).
- **Thư mục chạy riêng:** [runs/wolf-lab/v1/](file:///d:/2.5D-Character-Studio/runs/wolf-lab/v1/wolf_manifest.json) (hỗ trợ `--resume` từ checkpoint hợp lệ).

---

## Liên kết xem nhanh bàn giao chính

- **GIF chính (kết hợp Idle + Wave · 110 khung · 5.5s · 20 fps):** [A_combined.gif](file:///d:/2.5D-Character-Studio/docs/showcase/wolf/A_combined.gif)
- **GIF riêng lẻ & cận cảnh (20 fps):** [A_idle.gif](file:///d:/2.5D-Character-Studio/docs/showcase/wolf/A_idle.gif) · [A_wave.gif](file:///d:/2.5D-Character-Studio/docs/showcase/wolf/A_wave.gif) · [A_closeup_eyes_ears.gif](file:///d:/2.5D-Character-Studio/docs/showcase/wolf/A_closeup_eyes_ears.gif) · [A_closeup_hand_coat.gif](file:///d:/2.5D-Character-Studio/docs/showcase/wolf/A_closeup_hand_coat.gif) · [A_closeup_tail.gif](file:///d:/2.5D-Character-Studio/docs/showcase/wolf/A_closeup_tail.gif)
- **Ảnh lớp (36 lớp nhìn thấy + so sánh trước/sau hiệu chỉnh):** [layers-board.png](file:///d:/2.5D-Character-Studio/docs/showcase/wolf/layers-board.png) · [before_after_layers.png](file:///d:/2.5D-Character-Studio/docs/showcase/wolf/before_after_layers.png) · [patches-board.png](file:///d:/2.5D-Character-Studio/docs/showcase/wolf/patches-board.png) · [expressions-preview.png](file:///d:/2.5D-Character-Studio/docs/showcase/wolf/expressions-preview.png)
- **Ảnh sơ đồ xương (34 xương theo rig thật):** [rig-board.png](file:///d:/2.5D-Character-Studio/docs/showcase/wolf/rig-board.png)
- **Ảnh giao diện Studio Wolf Lab thật:** [studio.png](file:///d:/2.5D-Character-Studio/docs/showcase/wolf/studio.png)
- **Kiểm tra 2 nền & 3 nền:** [A_check_3bg.png](file:///d:/2.5D-Character-Studio/docs/showcase/wolf/A_check_3bg.png) · [keyframes_2bg.png](file:///d:/2.5D-Character-Studio/docs/showcase/wolf/keyframes_2bg.png)
- **Bài Showcase song ngữ:** [README.md (VI)](file:///d:/2.5D-Character-Studio/docs/showcase/wolf/README.md) · [SHOWCASE_EN.md (EN)](file:///d:/2.5D-Character-Studio/docs/showcase/wolf/SHOWCASE_EN.md)
- **Gói ZIP công khai (56 tệp, 0 đường dẫn máy cá nhân):** [Wolf-Lab.zip](file:///d:/2.5D-Character-Studio/docs/showcase/Wolf-Lab.zip)

---

## 1. Bảng kết quả kiểm thử từng mục (PASS / FAIL)

| Mục | Nội dung kiểm tra | Kết quả | Số liệu đo & bằng chứng |
|---|---|---|---|
| **W01** | Tìm khoảng trống giữa A/B, tách nền liên thông biên, tinh chỉnh alpha, loại dấu hình sao, giữ độ phân giải gốc 2K, kiểm 3 nền | **PASS** | Khoảng trống `249 px` (`x=1161..1410`); dấu sao `(2386,1210,101,101)` (`3.797 px`) bị loại sạch; `A_rgba.png` kích thước gốc `830×1465` (`scale=1.0`), `617.205 px` foreground, `1` ô đen kín giữa khuỷu-eo (`271 px`) được tách gọn, viền tóc/găng/ủng/áo giữ nguyên. Bằng chứng: [w01_metadata.json](file:///d:/2.5D-Character-Studio/runs/wolf-lab/v1/w01/w01_metadata.json), [A_check_3bg.png](file:///d:/2.5D-Character-Studio/runs/wolf-lab/v1/w01/A_check_3bg.png) |
| **Baseline cũ** | Chạy lại Chibi Lab cũ trên `A_rgba.png` sau tiền xử lý để đối chiếu công bằng | **PASS (ghi lỗi thật)** | `processing/preview_chibi.py` trả mã thoát `1`, `error.txt = pose` (do bộ cũ tìm cán trượng dài bên phải ảnh). Không có chuỗi chuyển động cũ; dùng ảnh tĩnh có nhãn [baseline_old_chibi.png](file:///d:/2.5D-Character-Studio/docs/showcase/wolf/baseline_old_chibi.png). |
| **W02 · auto_v0** | Lưu lần tách tự động đầu tiên trước hiệu chỉnh | **PASS** | `11` lớp thô trong [auto_v0_manifest.json](file:///d:/2.5D-Character-Studio/runs/wolf-lab/v1/A/auto_v0/auto_v0_manifest.json) và [auto_v0_board.png](file:///d:/2.5D-Character-Studio/runs/wolf-lab/v1/A/auto_v0/auto_v0_board.png) |
| **W02 · layers_visible** | Tách chi tiết cấu trúc thật A; đo pixel thiếu/trùng/màu/alpha so với `A_rgba.png` (không tính patch/biểu cảm) | **PASS** | **`36` lớp nhìn thấy** (`missing_px = 0`, `extra_px = 0`, `overlap_px = 0`, `rgb_diff_px = 0`, `alpha_diff_px = 0`). Đủ tai L/R, tóc sau/mai L/R/mái trước, nền mặt, mày L/R, mi & mống mắt L/R, miệng, khăn cổ, đuôi khăn, 2 vạt áo khoác, áo trong, thắt lưng, túi, quần short, dây đùi, 2 tay áo/cẳng tay/găng, 2 đùi/cẳng chân/ủng, đuôi. Cổ bị khăn che hoàn toàn nên đặt trong `patches/neck_behind_scarf.png`. |
| **W02 · patches & expressions** | Phục dựng vùng bị che có giới hạn; vẽ bổ sung mắt nhắm & bàn tay mở vẫy chào | **PASS** | `11` patch riêng trong `patches/`, `6` sprite vẽ bổ sung 4× SSAA trong `expressions/` (`eye_L/R_half`, `eye_L/R_closed` với **`0` pixel đồng tử vàng khi nhắm**; `hand_L_mid`, `hand_L_open` đúng găng đen hở ngón có ô khoét mu tay của A). Ghi rõ phân loại tự động / hiệu chỉnh / vẽ bổ sung tại [corrections_manifest.json](file:///d:/2.5D-Character-Studio/runs/wolf-lab/v1/A/corrections/corrections_manifest.json). |
| **W03 · Rig & Mesh** | Cây xương phân cấp không chu trình, trọng số hợp lệ, 0 tam giác lật, trượt gót `<= 1 px` | **PASS** | `34` xương không chu trình, `7` lưới LBS mềm (đuôi 3 đốt, đuôi khăn 2 đốt, 2 vạt áo khoác, tóc sau, 2 tóc mai). Toàn bộ 230 khung: **`flipped_triangles_total = 0`**, **`max_heel_slip_px = 0.0000 px`**. |
| **W03 · Hoạt ảnh 20 fps** | Chớp mắt 4 pha, tai giật lệch nhịp không kéo mái, đuôi 3 đốt sau áo/tay, vẫy tay mở 2 nhịp không kéo khăn/túi/đuôi, Idle/Wave/Combined 5–6s @ 20 fps | **PASS** | `Idle` 60f (3.0s), `Wave` 60f (3.0s), `Combined` 110f (5.5s) ở `20 fps` (`50 ms/khung`, `loop=0`). Chênh đường nối vòng lặp trung bình: `1.73` (Idle), `1.70` (Wave), `1.91` (Combined). |
| **W04 · Kiểm mắt 2 vòng** | Xem ảnh trực tiếp ít nhất 2 vòng trên 2 nền (tối & sáng), sửa hết khuyết điểm phát hiện ở vòng 1 | **PASS** | Vòng 1 phát hiện và sửa triệt để: tách đầu ngón tay nắm trái/phải khỏi đuôi & đùi phải, thu gọn `torso_behind_arm_L` khỏi khe eo, nới góc tay vẫy thoáng ra ngoài tóc mai, thêm cầu nối vi mô dưới ranh giới tóc/gối, làm sạch `face_under_eyes` không bóng xám. Vòng 2 xác nhận sạch đẹp trên cả 2 nền: [A_keyframes_2bg_qa.png](file:///d:/2.5D-Character-Studio/runs/wolf-lab/v1/A/checks/A_keyframes_2bg_qa.png). |
| **W04 · Studio Wolf Lab** | Nhập sheet, mặc định A, chọn lớp theo manifest động, bật xương, xem Idle/Wave/Combined, ẩn nút A/B khi mới có A, chụp UI thật | **PASS** | [check_wolf_studio.gd](file:///d:/2.5D-Character-Studio/scripts/check_wolf_studio.gd) trả `exit 0` (`WOLF_STUDIO_OK layers=36 clips=combined(110)/idle(60)/wave(60) ab_hidden=true`). Chụp UI thật: [studio_wolf_A.png](file:///d:/2.5D-Character-Studio/runs/wolf-lab/v1/A/checks/studio_wolf_A.png). Hình thức phát ghi rõ trên UI: *dựng sẵn trên CPU từ rig & mesh mềm*. |
| **W04 · Hồi quy Chibi cũ & Front** | Giữ nguyên đường chạy Chibi Lab cũ và Front demo không vỡ | **PASS** | `check_preview_studio.gd --auto --chibi` → **`exit 0`** (`STUDIO_AUTO_OK`, `STUDIO_PREVIEW_OK`); `check_preview_studio.gd --check-exports` → **`exit 0`** (`EXPORT_OK`, `STUDIO_PREVIEW_OK`). |
| **W04 · Unit test & Resume** | Bộ test tự động W01–W05 và chạy tiếp từ checkpoint `--resume` | **PASS** | `scripts/wolf_lab.py --resume` hoàn tất trong `0.02s`; `tests/test_wolf_01.py` đạt **`4/4 OK`** (`exit 0`). |
| **W05 · Showcase & ZIP** | `README.md`, `SHOWCASE_EN.md`, kiểm liên kết, kiểm 6 GIF 20 fps, đóng gói `Wolf-Lab.zip` sạch không lộ đường dẫn cá nhân | **PASS** | `link_errors = []`, `personal_path_hits = []`, `56` tệp trong `docs/showcase/Wolf-Lab.zip` (`32.66 MB`, SHA-256 `BA4AAE98...`). Không đụng `docs/showcase/chibi/`. |

---

## 2. Lệnh chạy lại & Mã thoát thực tế

Chạy từ gốc workspace `d:\2.5D-Character-Studio` với `$env:PYTHONUTF8='1'`:

| STT | Lệnh | Mã thoát | Kết quả |
|---:|---|---:|---|
| 1 | `.\.venv\Scripts\python.exe -B scripts/wolf_lab.py --sheet runs/wolf-lab/source/sheet.png --out-dir runs/wolf-lab/v1 --verify-sha` | **`0`** | `WOLF_LAB_OK \| wolf_01_v1.0.0 \| A layers=36 patches=11 bones=34 B=chưa thử elapsed=152.13s` |
| 2 | `.\.venv\Scripts\python.exe -B scripts/wolf_lab.py --sheet runs/wolf-lab/source/sheet.png --out-dir runs/wolf-lab/v1 --resume --verify-sha` | **`0`** | `WOLF_LAB_OK \| ... elapsed=0.02s` (tái dùng checkpoint hợp lệ) |
| 3 | `.\.venv\Scripts\python.exe -B processing/preview_chibi.py runs/wolf-lab/v1/w01/A_rgba.png runs/wolf-lab/v1/baseline_chibi_old_A` | **`1`** | Lỗi thật dự kiến: `error.txt = pose` (so sánh công bằng baseline cũ) |
| 4 | `& "D:\Godot_v4.7.2-stable_win64_console.exe" --path godot --script ../scripts/check_wolf_studio.gd -- "D:\2.5D-Character-Studio\runs\wolf-lab\v1\A\checks\studio_wolf_A.png"` | **`0`** | `WOLF_STUDIO_CAPTURE_OK ...`, `WOLF_STUDIO_OK layers=36 clips=combined(110)/idle(60)/wave(60) ab_hidden=true` |
| 5 | `& "D:\Godot_v4.7.2-stable_win64_console.exe" --headless --path godot --script ../scripts/check_preview_studio.gd -- --auto --chibi` | **`0`** | `STUDIO_AUTO_OK`, `STUDIO_PREVIEW_OK` (hồi quy Chibi Lab cũ) |
| 6 | `& "D:\Godot_v4.7.2-stable_win64_console.exe" --headless --path godot --script ../scripts/check_preview_studio.gd -- --check-exports` | **`0`** | `EXPORT_OK PNG + demo before/after`, `STUDIO_PREVIEW_OK` (hồi quy Front) |
| 7 | `.\.venv\Scripts\python.exe -B scripts/showcase_wolf.py` | **`0`** | Xuất `docs/showcase/wolf/` + `docs/showcase/Wolf-Lab.zip` (`56` tệp, `0` lỗi liên kết, `0` đường dẫn cá nhân) |
| 8 | `.\.venv\Scripts\python.exe -B -m unittest tests.test_wolf_01 -v` | **`0`** | `Ran 4 tests — OK` |

---

## 3. Mã nguồn mới & cập nhật + SHA-256 kiểm chứng

| Tệp | Vai trò | SHA-256 |
|---|---|---|
| [processing/wolf_w01.py](file:///d:/2.5D-Character-Studio/processing/wolf_w01.py) | W01 tách khoảng trống A/B, tách nền liên thông biên, loại dấu sao, kiểm 3 nền | `CA8073FE70EC35BAE5F30D35814F62245843F0DCE5F2AE88F3BCDAC3DC275BB5` |
| [processing/wolf_w02.py](file:///d:/2.5D-Character-Studio/processing/wolf_w02.py) | W02 `auto_v0` + 36 lớp tinh chỉnh, 11 patch phục dựng, 6 biểu cảm 4× SSAA | `B2093E680C4DB7913F41600E38A32373929681F82B3EC9605E099BD2CA5ACF47` |
| [processing/wolf_w03.py](file:///d:/2.5D-Character-Studio/processing/wolf_w03.py) | W03 rig 34 xương, 7 lưới LBS mềm, render 20 fps Idle/Wave/Combined & 6 GIF | `A5427B2AA443EBE850BA96CEE289A49EC1ECCF110698A85D60EC72F9DD974378` |
| [scripts/wolf_lab.py](file:///d:/2.5D-Character-Studio/scripts/wolf_lab.py) | CLI & worker Studio có hỗ trợ `--resume` checkpoint | `5F4B5E8D482F954389E4D39A09919ED0EF455DC47B09F613E5BA8D21556DF5A8` |
| [scripts/check_wolf_studio.gd](file:///d:/2.5D-Character-Studio/scripts/check_wolf_studio.gd) | Kiểm thử chế độ Wolf Lab trong Godot Studio & chụp giao diện thật | — |
| [scripts/showcase_wolf.py](file:///d:/2.5D-Character-Studio/scripts/showcase_wolf.py) | Dựng `docs/showcase/wolf/` song ngữ, kiểm liên kết/GIF & đóng gói `Wolf-Lab.zip` | `4239DC17CFBEDBAC43F3AFFCEF8F0666E12F1777E9E1A706B23008CE0D97E775` |
| [godot/studio/surface_preview.gd](file:///d:/2.5D-Character-Studio/godot/studio/surface_preview.gd) | Tích hợp chế độ Wolf Lab (manifest động, clip Idle/Wave/Combined, ẩn A/B khi mới có A) | — |
| [tests/test_wolf_01.py](file:///d:/2.5D-Character-Studio/tests/test_wolf_01.py) | Kiểm thử tự động W01–W05 (nguồn, coverage 0 thiếu/0 trùng, mắt nhắm, rig/mesh/GIF, ZIP) | — |
| [docs/showcase/Wolf-Lab.zip](file:///d:/2.5D-Character-Studio/docs/showcase/Wolf-Lab.zip) | Gói showcase công khai (`56` tệp, `32.66 MB`) | `BA4AAE983F47B6DCA2582E5BEE215649339E0B612647C4A0DDE9AA429F54993B` |

---

## 4. Danh sách phần cần Codex duyệt

1. **Chất lượng tách nền W01 & đối chứng baseline cũ:** xem [A_check_3bg.png](file:///d:/2.5D-Character-Studio/docs/showcase/wolf/A_check_3bg.png) và [baseline_old_chibi.png](file:///d:/2.5D-Character-Studio/docs/showcase/wolf/baseline_old_chibi.png).
2. **Tách 36 lớp nhìn thấy, 11 patch và 6 biểu cảm vẽ bổ sung (W02):** xem [layers-board.png](file:///d:/2.5D-Character-Studio/docs/showcase/wolf/layers-board.png), [before_after_layers.png](file:///d:/2.5D-Character-Studio/docs/showcase/wolf/before_after_layers.png), [patches-board.png](file:///d:/2.5D-Character-Studio/docs/showcase/wolf/patches-board.png), [expressions-preview.png](file:///d:/2.5D-Character-Studio/docs/showcase/wolf/expressions-preview.png) — đặc biệt kiểm tra mi mắt nhắm vẽ thêm và bàn tay mở 5 ngón vẽ thêm đúng màu găng A.
3. **Chất lượng chuyển động tự nhiên 20 fps (W03):** xem [A_combined.gif](file:///d:/2.5D-Character-Studio/docs/showcase/wolf/A_combined.gif), [A_idle.gif](file:///d:/2.5D-Character-Studio/docs/showcase/wolf/A_idle.gif), [A_wave.gif](file:///d:/2.5D-Character-Studio/docs/showcase/wolf/A_wave.gif), 3 GIF cận cảnh, [rig-board.png](file:///d:/2.5D-Character-Studio/docs/showcase/wolf/rig-board.png) và [keyframes_2bg.png](file:///d:/2.5D-Character-Studio/docs/showcase/wolf/keyframes_2bg.png).
4. **Tích hợp Godot Studio Wolf Lab & hồi quy (W04):** xem [studio.png](file:///d:/2.5D-Character-Studio/docs/showcase/wolf/studio.png) và chạy lại `check_wolf_studio.gd` + `check_preview_studio.gd` (`--auto --chibi` và `--check-exports`).
5. **Showcase song ngữ & gói ZIP sạch (W05):** xem [README.md](file:///d:/2.5D-Character-Studio/docs/showcase/wolf/README.md), [SHOWCASE_EN.md](file:///d:/2.5D-Character-Studio/docs/showcase/wolf/SHOWCASE_EN.md) và [Wolf-Lab.zip](file:///d:/2.5D-Character-Studio/docs/showcase/Wolf-Lab.zip).
6. **Quyết định mở rộng sang Mẫu B (áo choàng lót cam):** hiện ghi nhận **chưa thử** theo phạm vi ưu tiên A trước; nếu Codex duyệt A và yêu cầu mở tiếp B sẽ triển khai ở bước kế tiếp.
