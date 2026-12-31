# M2-03E v1 · Báo cáo kết quả — Đo chuyển động tay, chân và tà áo trong Godot

- **Trạng thái:** **`CHỜ DUYỆT`**
- **Phiên bản:** `m2_03e_v1.0.0`
- **Ngày hoàn thành:** `2026-12-31`
- **Phiếu nhiệm vụ:** [ANTIGRAVITY_TASK.md](file:///d:/2.5D-Character-Studio/ANTIGRAVITY_TASK.md)
- **Đặc tả nghiệm thu:** [M2_03E_ACCEPTANCE.md](file:///d:/2.5D-Character-Studio/docs/architecture/M2_03E_ACCEPTANCE.md)
- **Nguồn khóa (chỉ đọc, đã xác thực SHA-256 trước khi chạy Godot):**
  - [m2_03d_manifest.json](file:///d:/2.5D-Character-Studio/runs/m2-03d/v1/run_1/m2_03d_manifest.json) (`SHA-256: BCC1D8030C2F6097618BDE0882E5471EBFB171E1E934509D1B1FBD41E5CE45A8`)
  - [audit.log](file:///d:/2.5D-Character-Studio/runs/review-m203d-12bc/audit.log) (`SHA-256: 9AAA5AD5FA7F09140338040B0494887A102A711F61463317406536C9682A4034`)
  - [inputs.json](file:///d:/2.5D-Character-Studio/runs/review-m203b-fix5-481a/inputs.json) (`SHA-256: E8F6A61B541521FF09855B346B1A9D1839E4905A6E07096823CD598A82CFCC36`)
  - [bundle_input_lock.json](file:///d:/2.5D-Character-Studio/runs/m2-03b/20261230-m2-03b-fix5/run_1/bundle_input_lock.json) (`SHA-256: 9EAD307BF34EA0EA15230D8003D5E3C3AC77BC251790B327B5E1BF7ECF66850D`)
- **Hai lượt chạy cô lập (khớp từng byte cho toàn bộ tệp dữ liệu):**
  - Lượt 1: [m2_03e_manifest.json](file:///d:/2.5D-Character-Studio/runs/m2-03e/v1/run_1/m2_03e_manifest.json) · [evidence.json](file:///d:/2.5D-Character-Studio/runs/m2-03e/v1/run_1/evidence.json) · [godot_raw_trace.json](file:///d:/2.5D-Character-Studio/runs/m2-03e/v1/run_1/godot_raw_trace.json) · [godot_headless.log](file:///d:/2.5D-Character-Studio/runs/m2-03e/v1/run_1/godot_headless.log)
  - Lượt 2: [m2_03e_manifest.json](file:///d:/2.5D-Character-Studio/runs/m2-03e/v1/run_2/m2_03e_manifest.json) · [evidence.json](file:///d:/2.5D-Character-Studio/runs/m2-03e/v1/run_2/evidence.json) · [godot_raw_trace.json](file:///d:/2.5D-Character-Studio/runs/m2-03e/v1/run_2/godot_raw_trace.json) · [godot_headless.log](file:///d:/2.5D-Character-Studio/runs/m2-03e/v1/run_2/godot_headless.log)

---

## 1. Phương pháp đo runtime Godot & các tệp tạo mới

- **Cách đo thực tế trong Godot headless (`godot/m2_03e_motion_probe.gd`, Godot `4.7.2.stable.official`, `display_driver = "headless"`):**
  - Nạp bản sao cô lập (tạm thời) của `rig_spec.json`, `meshes.json` và `codex_sweep_poses.json` từ bundle `front_fix1` sau khi đã xác thực khóa nguồn.
  - Dựng cây `Skeleton2D` + 22 nút `Bone2D` và 12 nút `Polygon2D` **chỉ dành cho 12 mesh chính** (`left/right` × `upper_arm`, `forearm`, `hand`, `thigh`, `shin` + `hem_front`, `rear_hem`; tổng cộng `1.767` đỉnh/khung × `25` khung = `44.175` quan sát đỉnh), loại bỏ hoàn toàn mọi `patch_*` và `residual`.
  - Với từng tư thế `0..24` của `codex_sweep_poses.json`, gán góc quay/tịnh tiến lên các `Bone2D`, chờ `await process_frame` để Godot cập nhật `global_transform` thực tế, rồi đọc trực tiếp `Bone2D.global_transform`, `Polygon2D.global_transform`, `Polygon2D.polygon` và trọng số runtime (`get_bone_count`, `get_bone_path`, `get_bone_weights`) để tính tọa độ biến dạng từng đỉnh trong hệ `canvas_px`. Không dùng lại kết quả Python làm dữ liệu thực đo và không dùng tọa độ nghỉ thay tọa độ biến dạng.
- **Đối chứng độc lập bằng Python (`processing/motion_checks_e.py`):** tự tính 2D forward kinematics & skinning thuần Python (float64) từ `rig_spec.json`, `meshes.json`, `codex_sweep_poses.json` trong cùng hệ tọa độ `canvas_px`, so khoảng cách Euclid chưa làm tròn với ngưỡng `> 1.0 px -> fail`.
- **Bảo toàn tệp nguồn & hiện vật cũ:** `42/42` tệp bảo vệ (nguồn D, nguồn B fix5, bundle, 5 bộ thử Codex, Studio, benchmark, `latest.json`) giữ nguyên SHA-256 (`0` chỉnh sửa).

| Tệp | Vai trò | SHA-256 |
|---|---|---|
| [godot/m2_03e_motion_probe.gd](file:///d:/2.5D-Character-Studio/godot/m2_03e_motion_probe.gd) | Adapter Godot headless đo tọa độ biến dạng runtime 12 mesh chính trên 25 tư thế | `D5F6F8B585DB90DDAD531A6F6021CB9D23331717453623B16FE4CE4594D3220B` |
| [processing/motion_checks_e.py](file:///d:/2.5D-Character-Studio/processing/motion_checks_e.py) | Xác thực nguồn khóa D + B fix5, chạy Godot headless trên bản sao cô lập, tính đối chứng FK/LBS độc lập Python, tạo `evidence.json`, `frozen_probes.json`, `region_checks_e.json` | `81C7935B2105F9383D87E29E07E99915DA74CDF817CD16CAA7D80E87DA74476F` |
| [scripts/m2_03e_checks.py](file:///d:/2.5D-Character-Studio/scripts/m2_03e_checks.py) | CLI chạy vào thư mục `--out-dir` mới/cô lập, từ chối ghi đè và fail-closed | `36E7B0AA76FB71EDEAF28216C31D2CF4D5C653CC5139B6727472166003CD726D` |
| [tests/test_m2_03e.py](file:///d:/2.5D-Character-Studio/tests/test_m2_03e.py) | 7 phương thức kiểm thử độc lập phủ E01–E06 (FK/LBS, kiểm trace thiếu đỉnh/khung/trùng/NaN, offset & frozen probes, lặp lại, 4 ca âm khóa nguồn) | `FECC8C442F4FCB1F555BC78A756DEBD650C192E3F79EDCC22429F9CAE6963680` |
| [scripts/accept_m203e.py](file:///d:/2.5D-Character-Studio/scripts/accept_m203e.py) | Bộ kiểm tra độc lập E05 của Codex (**nguyên bản**) | `686D7B6C96094EC7F3BB724939E6AC878315E961CB7F4566616194CBABD1CBC8` |
| [scripts/accept_m203d.py](file:///d:/2.5D-Character-Studio/scripts/accept_m203d.py) | Bộ kiểm tra D02 của Codex (**nguyên bản**) | `D0B06E378360A61847FBA8C646F837C25191834685FF568462534B8D24C11F6B` |

### Các hiện vật chính thức & xác minh lặp lại (`run_1` = `run_2`)

| Hiện vật | Đường dẫn (`run_1`) | SHA-256 (`run_1` = `run_2`) |
|---|---|---|
| Cấu hình khóa | [config_locked.json](file:///d:/2.5D-Character-Studio/runs/m2-03e/v1/run_1/config_locked.json) | `C438C11C7ED406DA4778A900604E7D7CF86B1D205947F64FCB254F53DADF6B82` *(trùng `run_2`)* |
| Trace gốc từ Godot headless | [godot_raw_trace.json](file:///d:/2.5D-Character-Studio/runs/m2-03e/v1/run_1/godot_raw_trace.json) | `587B99D60E6B7E5BAEBEEADF90BC86842C03EA17519E2C9C3D2489FEBF613EC8` *(trùng `run_2`)* |
| Bằng chứng 312 dòng (300 sạch + 12 lệch) | [evidence.json](file:///d:/2.5D-Character-Studio/runs/m2-03e/v1/run_1/evidence.json) | `EF388839433EDB413583D05897B2F59D6E4BCCDC347A01B58D5F96182A2C0525` *(trùng `run_2`)* |
| Ca thử đứng yên (tách riêng) | [frozen_probes.json](file:///d:/2.5D-Character-Studio/runs/m2-03e/v1/run_1/frozen_probes.json) | `19FB6BEBC5B98D14ACB7F9CF0B7729366D775ABB3356C2365D05E941FF9AD415` *(trùng `run_2`)* |
| Bảng hợp nhất 83 vùng | [region_checks_e.json](file:///d:/2.5D-Character-Studio/runs/m2-03e/v1/run_1/region_checks_e.json) | `266A85A720D7B7D1D4186AEC1F8B2BF732621329D58C398235DEE2FF1A06DA35` *(trùng `run_2`)* |
| Bảng Markdown tự sinh | [m2_03e_tables.md](file:///d:/2.5D-Character-Studio/runs/m2-03e/v1/run_1/m2_03e_tables.md) | `F94DDE6B207119D55335F676969258238A9A90F89D1E7D743C98A6BCE5FE3AD2` *(trùng `run_2`)* |
| Manifest `run_1` / `run_2` | [run_1](file:///d:/2.5D-Character-Studio/runs/m2-03e/v1/run_1/m2_03e_manifest.json) · [run_2](file:///d:/2.5D-Character-Studio/runs/m2-03e/v1/run_2/m2_03e_manifest.json) | `F8B07E47...` / `3D671000...` |

---

## 2. Lệnh bàn giao đã chạy & mã thoát (Exit Codes)

Toàn bộ lệnh được chạy từ gốc dự án với `$env:PYTHONUTF8='1'` và `$env:ANALYSIS_DIR='runs/auto/benchmark/geometry-e4597eea'`:

| STT | Lệnh đã chạy | Mã thoát | Kết quả ghi nhận |
|---:|---|---:|---|
| 1 | `.\.venv\Scripts\python.exe -B scripts/accept_m203e.py --self-test` | **`0`** | `CHECKER_ONLY 312 rows and invalid verdict. No product verdict.` |
| 2 | `.\.venv\Scripts\python.exe -B scripts/m2_03e_checks.py --out-dir runs/m2-03e/v1/run_1` | **`0`** | `status=completed_verified`, `83` vùng (`19` đã đo: `13 pass`, `0 fail`, `6 review` thiếu kích thích; `64` chưa đo), `offset=12/12`, `frozen=6/6`, `real_defects=0`, `protected_ok=True` |
| 3 | `.\.venv\Scripts\python.exe -B scripts/accept_m203e.py runs/m2-03e/v1/run_1/evidence.json` | **`0`** | **`E evidence 300 frames by region + 12 probes OK`** |
| 4 | `.\.venv\Scripts\python.exe -B scripts/m2_03e_checks.py --out-dir runs/m2-03e/v1/run_2` | **`0`** | Trùng từng byte với `run_1` (`0.000000 px <= 0.001 px`) |
| 5 | `.\.venv\Scripts\python.exe -B scripts/accept_m203e.py runs/m2-03e/v1/run_2/evidence.json` | **`0`** | **`E evidence 300 frames by region + 12 probes OK`** |
| 6 | `.\.venv\Scripts\python.exe -B scripts/accept_m203d.py` | **`0`** | **`D02 18/18`** |
| 7 | `.\.venv\Scripts\python.exe -B -m unittest tests.test_m2_03d -v` | **`0`** | `Ran 9 tests in 4.930s — OK` |
| 8 | `.\.venv\Scripts\python.exe -B -m unittest tests.test_m2_03e -v` | **`0`** | `Ran 7 tests in 3.874s — OK` |
| 9 | `.\.venv\Scripts\python.exe -B -m unittest discover -s tests` | **`0`** | **`Ran 175 tests in 474.802s — OK`** (168 kiểm thử cũ + 7 kiểm thử mới M2-03E) |

---

## 3. Ma trận đối chiếu nghiệm thu E01–E06

| Tiêu chí | Yêu cầu cốt lõi (`M2_03E_ACCEPTANCE.md`) | Kết quả thực tế & Bằng chứng | Đánh giá |
|---|---|---|---|
| **E01** | Khóa nguồn trước khi chạy: manifest D `run_1` (`bcc1d803...`), 5 tệp dữ liệu D theo `audit.log`, bundle theo `bundle_input_lock.json` của B fix5; bản sao cô lập; giữ đủ 83 khóa, nhãn & bằng chứng D | `load_and_verify_m2_03e_inputs` xác thực đủ toàn bộ SHA-256 trước khi gọi Godot; dựng bản sao cô lập tạm cho Godot headless; bảo toàn nguyên vẹn `7` vùng đo từ D, nhãn thủ công và đề xuất ẩn nhãn trong `region_checks_e.json`; `42/42` tệp bảo vệ nguyên vẹn | **ĐẠT** |
| **E02** | Chạy Godot headless ngoại tuyến với 25 tư thế `codex_sweep_poses.json`; xuất tọa độ biến dạng 12 mesh chính (tất cả đỉnh hữu hạn, loại `patch_*` & `residual`); không lấy tọa độ nghỉ thay tọa độ biến dạng | Godot `4.7.2` headless chạy `godot/m2_03e_motion_probe.gd` (`M2_03E_GODOT_OK poses=25 meshes=12 driver=headless`), xuất đủ `44.175` quan sát đỉnh (`1.767` đỉnh × `25` bước) trong `godot_raw_trace.json`, 0 `patch`, 0 `residual`, 0 tọa độ không hữu hạn | **ĐẠT** |
| **E03** | Tính tọa độ kỳ vọng độc lập bằng Python từ pose, bind pose, cây xương & trọng số; so trong hệ `canvas_px` không làm tròn; ngưỡng `> 1 px -> fail`; ghi rõ cách đo & sai lệch sạch lớn nhất kèm đỉnh và khung xấu nhất | Sai lệch sạch thực tế giữa Godot float32 runtime và Python float64 FK/LBS trên toàn bộ 300 dòng sạch tối đa là **`0.000072 px`** (`reg_left_forearm_main`, `step 3`, `frame_03`, `v=29`), thấp hơn rất xa ngưỡng `1.0 px` (`0` lỗi rig thật trên 12 vùng) | **ĐẠT** |
| **E04** | Chèn lệch `+3 px` theo x vào mọi đỉnh thực đo ở bước 12 sau đo (`12/12` phát hiện); thử giữ vùng ở tư thế nghỉ tại bước dịch chuyển lớn nhất nếu dự kiến `> 2 px` (tách riêng tệp); vùng thiếu kích thích ghi `review`, không suy ra `pass` động từ rest | **`12/12` ca chèn lệch `+3 px`** bị phát hiện (`3.000 px > 1.0 px -> fail` trong `evidence.json`); trong `frozen_probes.json`, **`6/6` vùng tay có kích thích `> 2 px`** (`41.3–193.7 px` tại bước `12`) đều bị phát hiện **`fail`** khi đứng yên; **`6/6` vùng chân & tà áo** có dịch chuyển dự kiến `0.000 px <= 2.0 px` trong `codex_sweep_poses.json` được ghi trung thực **`review`** (không suy ra `pass` động từ rest) | **ĐẠT** |
| **E05** | `scripts/accept_m203e.py` đạt trên cả 2 lượt (`300` sạch + `12` lệch); kiểm thiếu đỉnh, thiếu khung, khóa trùng, NaN, sai hash, từ chối thư mục không trống; sai khác giữa 2 lượt `<= 0,001 px` | `accept_m203e.py --self-test` (`exit 0`), `accept_m203e.py` đạt cả `run_1` và `run_2` (`exit 0`); `run_1` và `run_2` trùng từng byte (`0.000000 px <= 0.001 px`); `tests/test_m2_03e.py` kiểm đầy đủ các ca âm fail-closed | **ĐẠT** |
| **E06** | Bảng 83 vùng tách số vùng đo (`<= 19`), `pass`, `fail`, `review`, nguồn kế thừa/mô phỏng; lưu đủ hiện vật & log Godot; chạy hồi quy D02, `test_m2_03d` và toàn kho | Bảng 83 vùng ghi rõ **`19/83` vùng đo** (`7` kế thừa D + `12` đo mới E) với **`13 pass`**, **`0 fail`**, **`70 review`** (`6` đã đo thiếu kích thích + `64` chưa có phép đo); D02 `18/18`, `test_m2_03d` `9/9`, toàn kho **`175/175` OK** | **ĐẠT** |

---

## 4. Bảng tổng hợp 83 vùng & chi tiết 12 vùng mới đo (tự sinh từ `m2_03e_manifest.json`)

*(Trích nguyên văn từ [m2_03e_tables.md](file:///d:/2.5D-Character-Studio/runs/m2-03e/v1/run_1/m2_03e_tables.md))*

### Bảng 1 (E06). Tổng hợp 83 vùng theo pipeline (nguồn đo kế thừa D, đo Godot mới E & vùng thiếu đo)

| Pipeline | Nguồn bằng chứng | Tổng vùng | Vùng có số đo | `pass` | `fail` | `review` (đã đo thiếu kích thích / chưa có phép đo) |
|---|---|---:|---:|---:|---:|---|
| `character` | `4` ủng kế thừa D (`godot_saved_trace`) + `12` vùng mới E (`godot_headless_sweep`) | **75** | **16** | **10** | 0 | **65** (`6` thiếu kích thích / `59` chưa đo) |
| `creature` | `1` đuôi kế thừa D (`synthetic_simulation`) | **3** | **1** | **1** | 0 | **2** (`0` thiếu kích thích / `2` chưa đo) |
| `object` | `1` nắp rương kế thừa D (`synthetic_simulation`) | **2** | **1** | **1** | 0 | **1** (`0` thiếu kích thích / `1` chưa đo) |
| `environment` | `1` mặt đất kế thừa D (`synthetic_simulation`) | **3** | **1** | **1** | 0 | **2** (`0` thiếu kích thích / `2` chưa đo) |
| **Tổng cộng** | `9` đồ thị · `7` kế thừa D + `12` đo mới E = **`19` vùng đo** | **83** | **19** | **13** | 0 | **70** (`6` thiếu kích thích / `64` chưa đo) |

### Bảng 2 (E02/E03/E04). Chi tiết 12 vùng mới đo bằng Godot headless trên 25 tư thế `codex_sweep_poses.json`

| Vùng (`region_id`) | Mesh | Số đỉnh | Sai lệch sạch lớn nhất (px) | Khung / Đỉnh xấu nhất | Dịch chuyển dự kiến max (px) | Chèn lệch `+3 px` (bước 12) | Thử đứng yên (đỉnh dịch) | Kết luận bám chuyển động |
|---|---|---:|---:|---|---:|---|---|---|
| `reg_left_upper_arm_main` | `left_upper_arm` | 112 | `0.000066` | `step 7` (`frame_07`, `v=89`) | `41.319` | `3.000 px` → **`fail`** | `41.319 px` (bước `12`) → **`fail`** | **`pass`** |
| `reg_left_forearm_main` | `left_forearm` | 139 | `0.000072` | `step 3` (`frame_03`, `v=29`) | `133.584` | `3.000 px` → **`fail`** | `133.584 px` (bước `12`) → **`fail`** | **`pass`** |
| `reg_left_hand_main` | `left_hand` | 35 | `0.000057` | `step 4` (`frame_04`, `v=23`) | `193.685` | `3.000 px` → **`fail`** | `193.685 px` (bước `12`) → **`fail`** | **`pass`** |
| `reg_left_thigh_main` | `left_thigh` | 224 | `0.000068` | `step 0` (`rest_0`, `v=189`) | `0.000` | `3.000 px` → **`fail`** | Thiếu kích thích (`0.000 px <= 2.0`) | **`review`** |
| `reg_left_shin_main` | `left_shin` | 186 | `0.000061` | `step 0` (`rest_0`, `v=27`) | `0.000` | `3.000 px` → **`fail`** | Thiếu kích thích (`0.000 px <= 2.0`) | **`review`** |
| `reg_right_upper_arm_main` | `right_upper_arm` | 125 | `0.000052` | `step 11` (`frame_11`, `v=118`) | `44.035` | `3.000 px` → **`fail`** | `44.035 px` (bước `12`) → **`fail`** | **`pass`** |
| `reg_right_forearm_main` | `right_forearm` | 128 | `0.000053` | `step 11` (`frame_11`, `v=18`) | `142.765` | `3.000 px` → **`fail`** | `142.765 px` (bước `12`) → **`fail`** | **`pass`** |
| `reg_right_hand_main` | `right_hand` | 39 | `0.000043` | `step 9` (`frame_09`, `v=19`) | `191.352` | `3.000 px` → **`fail`** | `191.352 px` (bước `12`) → **`fail`** | **`pass`** |
| `reg_right_thigh_main` | `right_thigh` | 223 | `0.000061` | `step 0` (`rest_0`, `v=181`) | `0.000` | `3.000 px` → **`fail`** | Thiếu kích thích (`0.000 px <= 2.0`) | **`review`** |
| `reg_right_shin_main` | `right_shin` | 186 | `0.000061` | `step 0` (`rest_0`, `v=24`) | `0.000` | `3.000 px` → **`fail`** | Thiếu kích thích (`0.000 px <= 2.0`) | **`review`** |
| `reg_hem_front_main` | `hem_front` | 317 | `0.000015` | `step 0` (`rest_0`, `v=121`) | `0.000` | `3.000 px` → **`fail`** | Thiếu kích thích (`0.000 px <= 2.0`) | **`review`** |
| `reg_rear_hem_main` | `rear_hem` | 53 | `0.000000` | `step 0` (`rest_0`, `v=0`) | `0.000` | `3.000 px` → **`fail`** | Thiếu kích thích (`0.000 px <= 2.0`) | **`review`** |

---

## 5. Ghi nhận trung thực & Cách tái lập

- **Sai lệch sạch xấu nhất toàn bộ 12 vùng:** **`0.000072 px`** tại `reg_left_forearm_main`, `step 3` (`frame_03`), đỉnh `v=29` (sai số làm tròn float32 trong Godot vs float64 trong Python; `0` lỗi rig thật trên 12 vùng).
- **Giới hạn kích thích của `codex_sweep_poses.json`:** bộ 25 tư thế khóa hiện tại chỉ xoay 6 xương tay (`left/right` × `upper_arm`, `forearm`, `hand`), nên 6 vùng đùi, cẳng chân và tà áo có dịch chuyển dự kiến `0.000 px`. Theo đúng E04, cả 6 vùng này được ghi nhận đã đo trong Godot (phát hiện được chèn lệch `+3 px`), nhưng giữ trạng thái **`review`** về khả năng bám chuyển động động chứ không suy ra `pass` từ tư thế nghỉ.

```powershell
$env:PYTHONUTF8='1'
$env:ANALYSIS_DIR='runs/auto/benchmark/geometry-e4597eea'
.\.venv\Scripts\python.exe -B scripts/accept_m203e.py --self-test
foreach ($run in 'run_repro_1','run_repro_2') {
    .\.venv\Scripts\python.exe -B scripts/m2_03e_checks.py --out-dir "runs/m2-03e/v1/$run"
    .\.venv\Scripts\python.exe -B scripts/accept_m203e.py "runs/m2-03e/v1/$run/evidence.json"
}
.\.venv\Scripts\python.exe -B scripts/accept_m203d.py
.\.venv\Scripts\python.exe -B -m unittest tests.test_m2_03d -v
.\.venv\Scripts\python.exe -B -m unittest discover -s tests
```

**Kết luận bàn giao:** Hoàn thành đầy đủ M2-03E v1 (E01–E06): `accept_m203e.py` đạt trên cả 2 lượt `run_1`/`run_2` (trùng từng byte), D02 `18/18`, `test_m2_03d` `9/9`, `test_m2_03e` `7/7` và toàn kho **`175/175` OK**. Dừng ở trạng thái **`CHỜ DUYỆT`**; không tự commit và chưa mở mốc tiếp theo.
