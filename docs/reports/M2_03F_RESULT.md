# M2-03F v1 · Báo cáo kết quả — Sửa trọng số và điểm neo, xuất GIF so sánh

- **Trạng thái:** **`CHỜ DUYỆT`**
- **Phiên bản:** `m2_03f_v1.0.0`
- **Ngày hoàn thành:** `2026-12-31`
- **Phiếu nhiệm vụ:** [ANTIGRAVITY_TASK.md](file:///d:/2.5D-Character-Studio/ANTIGRAVITY_TASK.md) · **Đặc tả:** [M2_03F_ACCEPTANCE.md](file:///d:/2.5D-Character-Studio/docs/architecture/M2_03F_ACCEPTANCE.md)

## Xem trực tiếp GIF & ảnh cận cảnh (Lỗi giả lập · Trước sửa vs Sau sửa)

- **GIF so sánh cạnh nhau (`48 khung · 100 ms/khung · lặp vô hạn`):** [comparison.gif](file:///d:/2.5D-Character-Studio/runs/m2-03f/v1/run_1/comparison.gif)
- **GIF trước sửa (`Lỗi giả lập`):** [before.gif](file:///d:/2.5D-Character-Studio/runs/m2-03f/v1/run_1/before.gif)
- **GIF sau sửa (`Đã vá cục bộ`):** [after.gif](file:///d:/2.5D-Character-Studio/runs/m2-03f/v1/run_1/after.gif)
- **4 ảnh PNG cận cảnh tại đỉnh 4 đoạn:**
  - Khung 6 — Chân trái (`left_shin`, `114.05 px → 0.00 px`): [compare_frame_06.png](file:///d:/2.5D-Character-Studio/runs/m2-03f/v1/run_1/compare_frame_06.png)
  - Khung 18 — Chân phải (`right_shin`, `68.25 px → 0.00 px`): [compare_frame_18.png](file:///d:/2.5D-Character-Studio/runs/m2-03f/v1/run_1/compare_frame_18.png)
  - Khung 30 — Tà trước (`hem_front`, `5.85 px → 0.00 px`): [compare_frame_30.png](file:///d:/2.5D-Character-Studio/runs/m2-03f/v1/run_1/compare_frame_30.png)
  - Khung 42 — Tà sau (`rear_hem`, `5.85 px → 0.00 px`, kèm ô tách lớp phóng to): [compare_frame_42.png](file:///d:/2.5D-Character-Studio/runs/m2-03f/v1/run_1/compare_frame_42.png)

> **Phương pháp dựng hình & kiểm tra bằng mắt (F05):** Cả 3 GIF và 4 ảnh PNG đều dựng trực tiếp từ **cùng chuỗi tọa độ đỉnh thực đo trong Godot headless** (`godot/m2_03f_motion_probe.gd`) bằng phép biến đổi affine từng tam giác trên toàn bộ **34 lớp & lớp vá đã duyệt** của biến thể `B_axilla_C_rear_hem` (giữ đúng thứ tự `z_index`, đủ toàn thân và bàn chân, hai bên cùng tư thế/camera/tỷ lệ/nền, ghi rõ **TRƯỚC SỬA · Lỗi giả lập** vs **SAU SỬA · Đã vá cục bộ**, kèm ô tách lớp `rear_hem` ở đoạn 36–47). Không dùng ảnh tạo sinh hay chỉnh tay. Đã kiểm tra bằng mắt cả 4 PNG cận cảnh: khung 6 & 18 thấy rõ phần cẳng chân dưới bị xé rời khỏi cổ ủng trước sửa và khớp liền mạch vào cổ ủng sau sửa; khung 30 & 42 thấy rõ tâm xoay neo đỏ bị lệch ngang khỏi khóa đai và được cân lại giữa đai (xanh) sau sửa. Lưu ý trung thực: viền sáng mảnh ở mép đùi trong và đáy tà sau là viền nguyên bản của ảnh lớp `fix5` đã khóa (M2-03F không chỉnh ảnh nguồn).

---

## 1. Phạm vi sửa, các tệp tạo mới & kiểm toàn vẹn

- **Phân biệt lỗi thật vs 4 ca giả lập (F03/F04):** Trên bản `front_fix1` nguyên vẹn quét 48 khung Godot headless, sai số sạch so với FK Python độc lập tối đa chỉ **`0.000148 px`** (`<= 1.0 px`), `mesh_health = 0` trên đủ 48 khung, cả hai ủng đi theo chân mượt mà và bộ sửa ẩn nhãn phát hiện **`0` lỗi thật** (giữ nguyên bản sạch, `clean_rig_untouched = True`). Cả 4 ca sửa cục bộ trong báo cáo đều là **4 ca lỗi giả lập đối chứng độc lập** (`left_shin`, `right_shin`, `hem_front`, `rear_hem`).
- **Tính độc lập của bộ sửa (`propose_blinded_local_repair`):** chỉ nhận rig/mesh hiện tại, neo giải phẫu đã kiểm chứng trong `part_graph.json`, hình học đoạn xương và chuỗi đo Godot tại **các bước chẵn (`step % 2 == 0`)**; tuyệt đối không nhận bản sạch, tên ca, mức chèn lỗi, danh sách đỉnh đã đổi hay các bước lẻ. Bản vá được đóng băng trước khi chấm trên bước lẻ, có thể hoàn tác nguyên vẹn từng byte.
- **Bảo toàn nguồn & hiện vật cũ:** `39/39` tệp bảo vệ (nguồn E, D, B fix5, bundle, 5 bộ thử Codex, Studio, benchmark, `latest.json`) giữ nguyên SHA-256 (`0` chỉnh sửa).

| Tệp | Vai trò | SHA-256 |
|---|---|---|
| [godot/m2_03f_motion_probe.gd](file:///d:/2.5D-Character-Studio/godot/m2_03f_motion_probe.gd) | Adapter Godot headless đo 48 khung (toàn bộ 34 lớp `B_axilla_C_rear_hem`, `mesh_health` từng khung & vị trí xương) | `6BC355A76289C7DDF1027DE64B8A40772CBD0C4D940A09240E2FB6C9E2826064` |
| [processing/motion_repair_f.py](file:///d:/2.5D-Character-Studio/processing/motion_repair_f.py) | Xác thực nguồn E+D+B, sinh 48 tư thế, chèn 4 lỗi cô lập, bộ sửa cục bộ ẩn nhãn trên bước chẵn, hoàn tác, loại ứng viên làm xấu, hồi quy E-25 và dựng 3 GIF + 4 PNG | `A5126CEF0B232788108AA83DF9B113881C9FA9FE3591CE0C4FBE3E8FB990E8DF` |
| [scripts/m2_03f_repair.py](file:///d:/2.5D-Character-Studio/scripts/m2_03f_repair.py) | CLI chạy vào `--out-dir` mới/cô lập, từ chối ghi đè và fail-closed | `D50709FC37DEFA49798BE0D3485439F3BC8B068C4D4CA9F411A59A2FFCB56FF6` |
| [tests/test_m2_03f.py](file:///d:/2.5D-Character-Studio/tests/test_m2_03f.py) | 6 phương thức kiểm thử độc lập phủ F01–F06 (công thức 48 khung, bộ sửa ẩn nhãn bước chẵn & hoàn tác, GIF/PNG, 4 ca âm khóa nguồn) | `90496221B272BB1D3580B4E74A2C526D1353C0066D6E63DF2266C3699E554AC0` |
| [scripts/accept_m203f.py](file:///d:/2.5D-Character-Studio/scripts/accept_m203f.py) | Bộ kiểm tra F06 Codex (**nguyên bản**) | `407809414A0594AD2F85CDE5260306799A662A995AF0A09C27543A4DD630E6B2` |
| [scripts/accept_m203e.py](file:///d:/2.5D-Character-Studio/scripts/accept_m203e.py) | Bộ kiểm tra E05 Codex (**nguyên bản**) | `686D7B6C96094EC7F3BB724939E6AC878315E961CB7F4566616194CBABD1CBC8` |
| [scripts/accept_m203d.py](file:///d:/2.5D-Character-Studio/scripts/accept_m203d.py) | Bộ kiểm tra D02 Codex (**nguyên bản**) | `D0B06E378360A61847FBA8C646F837C25191834685FF568462534B8D24C11F6B` |

### Các hiện vật chính thức & xác minh lặp lại (`run_1` = `run_2`, khớp từng byte 13/13 tệp)

| Hiện vật | Đường dẫn (`run_1`) | SHA-256 (`run_1` = `run_2`) |
|---|---|---|
| Cấu hình khóa | [config_locked.json](file:///d:/2.5D-Character-Studio/runs/m2-03f/v1/run_1/config_locked.json) | `1F75BDEFA3415A019928F5DF68998C23AB2A3A6E8B84FE602AC7E17796634B19` *(trùng `run_2`)* |
| Chuỗi 48 tư thế đã khóa | [poses_48.json](file:///d:/2.5D-Character-Studio/runs/m2-03f/v1/run_1/poses_48.json) | `B7C7BDB397EAF08C63443251AD8E5CADFA2E7F177DB2A2B356194EF7A7E65B9F` *(trùng `run_2`)* |
| Dữ liệu so sánh (clean + 4 probes) | [comparison.json](file:///d:/2.5D-Character-Studio/runs/m2-03f/v1/run_1/comparison.json) | `1628DF69E9D4FC303C30B2B47B2A23DDFABFA7A2164102B7CADD5F1134338E5F` *(trùng `run_2`)* |
| Bản vá cục bộ có hoàn tác | [patches.json](file:///d:/2.5D-Character-Studio/runs/m2-03f/v1/run_1/patches.json) | `EFA2D13C5110DDD7514BB0BF15F00ECC7F0B931AA030179BE77FF3790D9AD726` *(trùng `run_2`)* |
| Bằng chứng tự loại ứng viên làm xấu | [rejected_candidate_proof.json](file:///d:/2.5D-Character-Studio/runs/m2-03f/v1/run_1/rejected_candidate_proof.json) | `E97D101206A3C702D685144163DC84A65052F9187DF116D3FB95DE156E0B2386` *(trùng `run_2`)* |
| `before.gif` / `after.gif` / `comparison.gif` | [before.gif](file:///d:/2.5D-Character-Studio/runs/m2-03f/v1/run_1/before.gif) · [after.gif](file:///d:/2.5D-Character-Studio/runs/m2-03f/v1/run_1/after.gif) · [comparison.gif](file:///d:/2.5D-Character-Studio/runs/m2-03f/v1/run_1/comparison.gif) | `FC0B82C5...` / `87E7684E...` / `D18C62D8...` *(trùng `run_2`)* |
| 4 PNG cận cảnh (6 / 18 / 30 / 42) | [06](file:///d:/2.5D-Character-Studio/runs/m2-03f/v1/run_1/compare_frame_06.png) · [18](file:///d:/2.5D-Character-Studio/runs/m2-03f/v1/run_1/compare_frame_18.png) · [30](file:///d:/2.5D-Character-Studio/runs/m2-03f/v1/run_1/compare_frame_30.png) · [42](file:///d:/2.5D-Character-Studio/runs/m2-03f/v1/run_1/compare_frame_42.png) | `46F1D3D7...` / `F98E94D7...` / `C6FFFD55...` / `70018DF3...` *(trùng `run_2`)* |
| Manifest & Log `run_1` / `run_2` | [run_1](file:///d:/2.5D-Character-Studio/runs/m2-03f/v1/run_1/m2_03f_manifest.json) ([m2_03f.log](file:///d:/2.5D-Character-Studio/runs/m2-03f/v1/run_1/m2_03f.log), [godot_headless.log](file:///d:/2.5D-Character-Studio/runs/m2-03f/v1/run_1/godot_headless.log)) · [run_2](file:///d:/2.5D-Character-Studio/runs/m2-03f/v1/run_2/m2_03f_manifest.json) | `3DB6D49B...` / `D40E6ACC...` |

---

## 2. Lệnh bàn giao đã chạy & mã thoát (Exit Codes)

Toàn bộ lệnh được chạy từ gốc dự án với `$env:PYTHONUTF8='1'` và `$env:ANALYSIS_DIR='runs/auto/benchmark/geometry-e4597eea'`:

| STT | Lệnh đã chạy | Mã thoát | Kết quả ghi nhận |
|---:|---|---:|---|
| 1 | `.\.venv\Scripts\python.exe -B scripts/accept_m203f.py --self-test` | **`0`** | `CHECKER_ONLY. No product verdict.` |
| 2 | `.\.venv\Scripts\python.exe -B scripts/m2_03f_repair.py --out-dir runs/m2-03f/v1/run_1` | **`0`** | `status=completed_verified`, `f02_ok=True`, `clean_real_defects=0`, `f03_f04_ok=True`, `harmful_rejected=True`, `e25_reg=True` (`max_err=0.000072 px`), `protected_ok=True` |
| 3 | `.\.venv\Scripts\python.exe -B scripts/accept_m203f.py runs/m2-03f/v1/run_1` | **`0`** | **`F evidence OK. Review Godot provenance, patch scope and visuals separately.`** |
| 4 | `.\.venv\Scripts\python.exe -B scripts/m2_03f_repair.py --out-dir runs/m2-03f/v1/run_2` | **`0`** | Trùng từng byte 13/13 tệp dữ liệu & hình ảnh với `run_1` (`0.000000 px <= 0.001 px`) |
| 5 | `.\.venv\Scripts\python.exe -B scripts/accept_m203f.py runs/m2-03f/v1/run_2` | **`0`** | **`F evidence OK. Review Godot provenance, patch scope and visuals separately.`** |
| 6 | `.\.venv\Scripts\python.exe -B scripts/accept_m203d.py` | **`0`** | **`D02 18/18`** |
| 7 | `.\.venv\Scripts\python.exe -B -m unittest tests.test_m2_03d tests.test_m2_03e -v` | **`0`** | `Ran 16 tests — OK` |
| 8 | `.\.venv\Scripts\python.exe -B -m unittest tests.test_m2_03f -v` | **`0`** | `Ran 6 tests in 3.991s — OK` |
| 9 | `.\.venv\Scripts\python.exe -B -m unittest discover -s tests` | **`0`** | **`Ran 181 tests in 496.158s — OK`** (175 kiểm thử cũ + 6 kiểm thử mới M2-03F) |

---

## 3. Ma trận nghiệm thu F01–F06

| Tiêu chí | Yêu cầu cốt lõi (`M2_03F_ACCEPTANCE.md`) | Kết quả thực tế & Bằng chứng | Đánh giá |
|---|---|---|---|
| **F01** | Khóa nguồn trước khi chạy (`m2_03e_manifest` `F8B07E47...`, 5 đầu ra E theo `audit.log`, nguồn D & `bundle_input_lock.json` B fix5); khóa cấu hình/tư thế; chỉ ghi run mới; fail-closed | Xác thực đủ SHA-256 trước khi gọi Godot; khóa `config_locked.json` và `poses_48.json`; `TestM203FNegativeFailClosed` chứng minh từ chối thư mục không trống và mọi sai hash E/D/bundle trước khi chạy Godot; `39/39` tệp bảo vệ nguyên vẹn | **ĐẠT** |
| **F02** | Quét 48 khung Godot headless (`sin²(π·k/12)` cho 4 đoạn 12 khung); kiểm FK Python độc lập `<= 1 px`; 6 vùng dịch chuyển `> 2 px`, vùng đối diện `<= 1 px`; hai ủng đi theo chân | Sai số sạch vs FK Python tối đa **`0.000148 px`** (`right_shin`, `step 14`, `v=39`); cả 6 vùng dịch chuyển `43.9–48.8 px > 2 px`; đối diện `0.000000 px <= 1 px`; hai ủng dịch chuyển `29.93` & `25.54 px` khớp FK (`<= 0.000122 px`) | **ĐẠT** |
| **F03** | Tách lỗi thật khỏi 4 ca giả lập (`left_shin`, `right_shin`, `hem_front`, `rear_hem`); bộ sửa ẩn nhãn chỉ dùng rig hiện tại, neo `part_graph.json`, hình học xương và **chỉ bước chẵn**; đóng băng trước chấm bước lẻ | Bản sạch có `0` lỗi thật (`0` chỉnh sửa); trên 4 bản hỏng cô lập, bộ sửa ẩn nhãn phát hiện và tạo bản vá cục bộ hoàn toàn chỉ từ bước chẵn (không truyền bản sạch/tên ca/mức lỗi/đỉnh đổi) | **ĐẠT** |
| **F04** | Chạy lại Godot sau sửa; 4/4 ca trước sửa `> 2 px` (chẵn & lẻ), sau sửa `<= 1 px` (chẵn & lẻ); vùng khác `<= 1 px`; `mesh_health = 0`; trọng số hợp lệ; bản vá tắt được; tự loại ứng viên làm xấu & khôi phục đúng hash | **`4/4` ca đạt**: trước sửa `5.46–114.05 px`, sau sửa **`0.000000 px`** trên cả bước chẵn & lẻ; vùng khác `0.000000 px`; `mesh_health = 0`; trọng số hữu hạn không âm tổng `1.0`; hoàn tác khớp hash 100%; ứng viên làm xấu (`hem_front +18 px`) làm tăng điểm lỗi từ `0.0` lên `4.3873 px` → **tự động loại & khôi phục đúng SHA-256** ([rejected_candidate_proof.json](file:///d:/2.5D-Character-Studio/runs/m2-03f/v1/run_1/rejected_candidate_proof.json)) | **ĐẠT** |
| **F05** | `before.gif`, `after.gif`, `comparison.gif` (`48 khung, 100 ms, loop=0`), đủ người & bàn chân, lớp phục dựng duyệt, ghi rõ Trước/Sau & **Lỗi giả lập**, ô tách lớp `rear_hem`, 4 PNG khung 6/18/30/42, kiểm tra bằng mắt & link đầu báo cáo | Cả 3 GIF đạt chuẩn `48f / 100ms / loop=0` (`accept_m203f.py` xác nhận); đủ 4 PNG cận cảnh đã kiểm tra bằng mắt và đặt link trực tiếp ở đầu báo cáo | **ĐẠT** |
| **F06** | `accept_m203f.py` đạt cả 2 lượt cô lập (`<= 0,001 px`); hồi quy E (25 tư thế) trên bản sửa, D02, `test_m2_03d`, `test_m2_03e` và toàn kho | `accept_m203f.py` đạt `run_1` & `run_2` (`0.000000 px` khác biệt); hồi quy E-25 trên bản sửa đạt `max_err = 0.000072 px <= 1.0 px`; D02 `18/18`; `test_m2_03d + test_m2_03e` `16/16`; toàn kho **`181/181` OK** | **ĐẠT** |

---

## 4. Bảng kết quả chi tiết (tự sinh từ `m2_03f_manifest.json`)

*(Trích nguyên văn từ [m2_03f_tables.md](file:///d:/2.5D-Character-Studio/runs/m2-03f/v1/run_1/m2_03f_tables.md))*

### Bảng 1 (F02). Kiểm tra bản sạch `front_fix1` trên 48 khung Godot headless (độc lập với đối chứng FK Python)

| Vùng / Mesh | Sai số sạch vs FK Python (px) | Khung / Đỉnh xấu nhất | Dịch chuyển tối đa đoạn chủ động (px) | Trôi tối đa đoạn đối diện (px) | Trạng thái sạch |
|---|---:|---|---:|---:|---|
| `left_thigh` | `0.000131` | `step 3` (`v=186`) | `48.772` | `0.000000` | **`pass`** |
| `left_shin` | `0.000122` | `step 6` (`v=28`) | `48.772` | `0.000000` | **`pass`** |
| `right_thigh` | `0.000096` | `step 14` (`v=218`) | `46.673` | `0.000000` | **`pass`** |
| `right_shin` | `0.000148` | `step 14` (`v=39`) | `46.673` | `0.000000` | **`pass`** |
| `hem_front` | `0.000068` | `step 28` (`v=160`) | `43.930` | `0.000000` | **`pass`** |
| `rear_hem` | `0.000059` | `step 39` (`v=51`) | `46.847` | `0.000000` | **`pass`** |
| `left_boot` | `0.000111` | `step 4` (`v=50`) | `29.930` | `0.000000` | **`pass`** |
| `right_boot` | `0.000122` | `step 14` (`v=40`) | `25.538` | `0.000000` | **`pass`** |

### Bảng 2 (F03/F04). Đối chiếu 4 ca lỗi giả lập độc lập — Trước sửa vs Sau sửa (tối ưu trên bước chẵn, chấm độc lập bước lẻ)

| Ca lỗi giả lập | Loại lỗi | Trước sửa (chẵn / lẻ, px) | Sau sửa (chẵn / lẻ, px) | Vùng khác lệch max (px) | Mesh health sau sửa | Hoàn tác khớp hash | Quyết định |
|---|---|---:|---:|---:|---|---|---|
| `left_shin` | `shin_lower_half_weight_transfer_to_thigh` | `114.051` / `106.521` | **`0.000000`** / **`0.000000`** | `0.000000` | `0 lỗi` | `khớp` | **ĐẠT (GIỮ VÁ)** |
| `right_shin` | `shin_lower_half_weight_transfer_to_thigh` | `68.250` / `63.743` | **`0.000000`** / **`0.000000`** | `0.000000` | `0 lỗi` | `khớp` | **ĐẠT (GIỮ VÁ)** |
| `hem_front` | `hem_rest_pivot_x_shift` | `5.850` / `5.460` | **`0.000000`** / **`0.000000`** | `0.000000` | `0 lỗi` | `khớp` | **ĐẠT (GIỮ VÁ)** |
| `rear_hem` | `hem_rest_pivot_x_shift` | `5.850` / `5.460` | **`0.000000`** / **`0.000000`** | `0.000000` | `0 lỗi` | `khớp` | **ĐẠT (GIỮ VÁ)** |

---

## 5. Giới hạn còn lại & Cách tái lập

- **Phạm vi & lỗi còn lại:** Thử nghiệm mới thực hiện trên rig `front_fix1` (Character) với 4 ca lỗi giả lập trọng số/điểm neo; chưa áp dụng lên 5 ảnh Character 2D chưa có rig hoặc 3 pipeline ngoài Character (hiện chỉ có mẫu tổng hợp). Viền sáng mảnh mép trong đùi thuộc lớp ảnh gốc `fix5` nên chưa can thiệp ở M2-03F.
- **Lệnh tái lập đầy đủ (kèm hồi quy E trên bản sửa tích hợp bên trong `m2_03f_repair.py`):**

```powershell
$env:PYTHONUTF8='1'
$env:ANALYSIS_DIR='runs/auto/benchmark/geometry-e4597eea'
.\.venv\Scripts\python.exe -B scripts/accept_m203f.py --self-test
foreach ($run in 'run_repro_1','run_repro_2') {
    .\.venv\Scripts\python.exe -B scripts/m2_03f_repair.py --out-dir "runs/m2-03f/v1/$run"
    .\.venv\Scripts\python.exe -B scripts/accept_m203f.py "runs/m2-03f/v1/$run"
}
.\.venv\Scripts\python.exe -B scripts/accept_m203d.py
.\.venv\Scripts\python.exe -B -m unittest tests.test_m2_03d tests.test_m2_03e tests.test_m2_03f -v
.\.venv\Scripts\python.exe -B -m unittest discover -s tests
```

**Kết luận bàn giao:** Hoàn thành đầy đủ M2-03F v1 (F01–F06), `accept_m203f.py` đạt trên cả 2 lượt cô lập (trùng từng byte 13/13 tệp), toàn kho đạt **`181/181` OK**. Dừng ở trạng thái **`CHỜ DUYỆT`**; không tự commit, không đăng GitHub và chưa mở mốc tiếp theo.
