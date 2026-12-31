# M2-03C sửa lần 1 · Báo cáo kết quả — Xác minh nguồn fix5 (C05)

- **Trạng thái:** **`CHỜ DUYỆT`**
- **Phiên bản:** `m2_03c_v1.0.1_fix1`
- **Ngày hoàn thành:** `2026-12-31`
- **Phiếu nhiệm vụ:** [ANTIGRAVITY_TASK.md](file:///d:/2.5D-Character-Studio/ANTIGRAVITY_TASK.md)
- **Nghiệm thu trước đó:** [M2_03C_CODEX_REVIEW.md](file:///d:/2.5D-Character-Studio/docs/reports/M2_03C_CODEX_REVIEW.md)
- **Kiểm kê nguồn độc lập (chỉ đọc):** [inputs.json](file:///d:/2.5D-Character-Studio/runs/review-m203b-fix5-481a/inputs.json) (`SHA-256: E8F6A61B541521FF09855B346B1A9D1839E4905A6E07096823CD598A82CFCC36`)
- **Thư mục chạy tích hợp mới (2 lượt cô lập):**
  - Lượt 1: [runs/m2-03c/20261231-m2-03c-fix1/run_1/m2_03c_manifest.json](file:///d:/2.5D-Character-Studio/runs/m2-03c/20261231-m2-03c-fix1/run_1/m2_03c_manifest.json)
  - Lượt 2: [runs/m2-03c/20261231-m2-03c-fix1/run_2/m2_03c_manifest.json](file:///d:/2.5D-Character-Studio/runs/m2-03c/20261231-m2-03c-fix1/run_2/m2_03c_manifest.json)
- **Log bộ hồi quy đầu vào C05 (`accept_m203c_inputs.py`):** [accept_inputs.log](file:///d:/2.5D-Character-Studio/runs/m2-03c/20261231-m2-03c-fix1/accept_inputs.log) · bản sao kiểm thử [runs/qa-c05-_emqv76j/](file:///d:/2.5D-Character-Studio/runs/qa-c05-_emqv76j/clean/out/m2_03c_manifest.json) (`5/5 PASS`)
- **Kết quả kiểm tra quy tắc C02 (`accept_m203c.py`):** [rules.json](file:///d:/2.5D-Character-Studio/runs/qa-m203c-h_vjmsxz/rules.json) (`15/15` ca đạt cả 2 thứ tự, `0` lỗi)

---

## 1. Tóm tắt thay đổi để khắc phục P1 (C05)

Giữ nguyên toàn bộ nguồn `fix5`, các run cũ (`20261231-m2-03c-v1`), benchmark, `latest.json`, Studio, hai bộ thử khóa của Codex và toàn bộ luật/ngưỡng phân loại `classify_region` + `extract_region_evidence_blinded`.

1. **Xác thực nguồn độc lập trước khi trích xuất ([processing/part_profiles.py](file:///d:/2.5D-Character-Studio/processing/part_profiles.py)):**
   - Bổ sung `_verify_source_against_inventory(...)` đối chiếu trực tiếp từ đĩa trước khi đọc/trích xuất bất kỳ vùng nào:
     - Xác thực SHA-256 của `m2_03b_manifest.json` khớp với `manifest_sha256` trong [runs/review-m203b-fix5-481a/inputs.json](file:///d:/2.5D-Character-Studio/runs/review-m203b-fix5-481a/inputs.json).
     - Đối chiếu chính xác tập đường dẫn đồ thị tương đối khai báo trong `g1_part_graphs` với tập `graphs[*].path` trong `inputs.json` (không viết cứng số lượng `9`, phát hiện cả thiếu lẫn thừa đồ thị).
     - Xác thực từng tệp `part_graph.json` tại `source_run_dir / g["path"]` khớp đúng SHA-256 trong `inputs.json` — cho phép chạy trên **bản sao nguyên vẹn ở thư mục khác** (ví dụ `runs/qa-c05-*/clean`), đồng thời từ chối mọi sửa đổi trước lượt chạy (đổi `material`, đổi `region_id`, xóa vùng, xóa đồ thị).
   - **Không tự hạ chế độ khi thiếu đồ thị:** bỏ hoàn toàn cơ chế tự động tắt cổng khi thiếu pipeline. Tách rõ 2 chế độ đầu vào:
     - `verified_inventory` *(mặc định)*: bắt buộc xác thực theo kiểm kê độc lập + siết đủ cổng C01–C05, chỉ ghi `status = "completed_verified"` khi mọi kiểm tra đều đạt. Sai nguồn ném lỗi rõ nguyên nhân trước khi tạo thư mục kết quả, thoát mã `1`, tuyệt đối không ghi `completed_verified`.
     - `custom_unverified` *(chỉ kích hoạt tường minh qua `--allow-custom-inputs`, cấm kết hợp với `--source-inventory`)*: dùng riêng cho ca dữ liệu tùy chỉnh hợp lệ thiếu tín hiệu; vẫn chạy đủ `validate_part_graph`, kiểm SHA-256 tài nguyên nội bộ, mặt nạ, khóa vùng, bảo vệ tệp và bất biến C03; xuất `status = "completed_custom_unverified"` (không bao giờ đánh dấu `completed_verified`).
   - Giữ nguyên bước kiểm tra `validate_part_graph` (phát hiện hỏng tài nguyên PNG ngay cả khi JSON giữ nguyên), phép bảo vệ tệp (`29/29` tệp bảo vệ nguyên vẹn gồm cả `accept_m203c_inputs.py` và `inputs.json`) và phép đổi ID + đảo thứ tự trong bộ nhớ C03 sau bước xác thực nguồn.
2. **CLI & Kiểm thử hồi quy:**
   - [scripts/m2_03c_profiles.py](file:///d:/2.5D-Character-Studio/scripts/m2_03c_profiles.py): bổ sung `--source-inventory` và `--allow-custom-inputs` (chặn kết hợp mâu thuẫn), mặc định khóa `verified_inventory`.
   - [tests/test_m2_03c.py](file:///d:/2.5D-Character-Studio/tests/test_m2_03c.py): bổ sung lớp `TestM203CSourceInventoryRegression` (nâng tổng lên `14` ca cho M2-03C) kiểm tra bản sao nguyên vẹn ở đường dẫn khác, từ chối mọi biến thể sai (`material`, `changed_key`, `missing_region`, `missing_graph`, hỏng PNG nội bộ, manifest tùy chỉnh không cờ tường minh, cờ mâu thuẫn), giữ ca hợp lệ thiếu tín hiệu đi vào `review`, và khẳng định đề xuất khớp 100% với `v1.0.0`.

---

## 2. Lệnh kiểm định đã chạy & mã thoát (Exit Codes)

Toàn bộ lệnh được chạy từ gốc dự án với `$env:PYTHONUTF8='1'` và `$env:ANALYSIS_DIR='runs/auto/benchmark/geometry-e4597eea'` sau lần sửa mã cuối cùng:

| STT | Lệnh đã chạy | Mã thoát | Kết quả ghi nhận |
|---:|---|---:|---|
| 1 | `.\.venv\Scripts\python.exe -B scripts/m2_03c_profiles.py --out-dir runs/m2-03c/20261231-m2-03c-fix1/run_1` | **`0`** | `mode=verified_inventory`, `status=completed_verified`, `9` đồ thị, `81` bộ phận, `83` vùng, `37/37` khớp, `c03_inv=True`, `c04_ok=True`, `protected_ok=True` |
| 2 | `.\.venv\Scripts\python.exe -B scripts/m2_03c_profiles.py --out-dir runs/m2-03c/20261231-m2-03c-fix1/run_2` | **`0`** | Khớp từng byte với `run_1` (`profiles.json` và `profiles_blinded.json` trùng SHA-256) |
| 3 | `.\.venv\Scripts\python.exe -B scripts/accept_m203c.py --self-test` | **`0`** | `CHECKER_ONLY 15 cases. No product verdict.` |
| 4 | `.\.venv\Scripts\python.exe -B scripts/accept_m203c.py` | **`0`** | `D:\2.5D-Character-Studio\runs\qa-m203c-h_vjmsxz 0 failures` ([rules.json](file:///d:/2.5D-Character-Studio/runs/qa-m203c-h_vjmsxz/rules.json)) |
| 5 | `.\.venv\Scripts\python.exe -B -X utf8 scripts/accept_m203c_inputs.py` | **`0`** | **`5/5 PASS`** — xem chi tiết Bảng C05 bên dưới ([accept_inputs.log](file:///d:/2.5D-Character-Studio/runs/m2-03c/20261231-m2-03c-fix1/accept_inputs.log)) |
| 6 | `.\.venv\Scripts\python.exe -B -m unittest tests.test_m2_03c -v` | **`0`** | `Ran 14 tests in 12.117s — OK` |
| 7 | `.\.venv\Scripts\python.exe -B -m unittest discover -s tests` | **`0`** | **`Ran 159 tests in 752.739s — OK`** (145 kiểm thử cũ + 14 kiểm thử M2-03C) |

---

## 3. Kết quả chi tiết bộ hồi quy đầu vào C05 (`accept_m203c_inputs.py`)

- **Đường dẫn log:** [runs/m2-03c/20261231-m2-03c-fix1/accept_inputs.log](file:///d:/2.5D-Character-Studio/runs/m2-03c/20261231-m2-03c-fix1/accept_inputs.log)
- **Thư mục chạy thử sinh bởi bộ kiểm tra:** `runs/qa-c05-_emqv76j`
- **Mã thoát tổng:** **`0`** (`5/5 PASS`)

| Ca thử (`accept_m203c_inputs.py`) | Mã thoát CLI | `status` manifest | Nguyên nhân ghi nhận | Kết quả |
|---|---:|---|---|---|
| `clean` *(bản sao nguyên vẹn ở đường dẫn khác)* | **`0`** | `completed_verified` | Xác thực đủ `manifest_sha256` & 9/9 `part_graph.json`, `83` vùng, khớp từng byte với `fix1/run_1` & `run_2` | **PASS** |
| `material` *(đổi `reg_belt_main` sang `metal`)* | **`1`** | `None` *(không ghi `completed_verified`)* | `graph_sha256_mismatch:part_graphs/front_fix1/part_graph.json` (`expected=f15bdedb...`, `got=67722c38...`) | **PASS** |
| `missing_region` *(xóa `reg_left_boot_sole`)* | **`1`** | `None` *(không ghi `completed_verified`)* | `graph_sha256_mismatch:part_graphs/front_fix1/part_graph.json` (`expected=f15bdedb...`, `got=e7798d4b...`) | **PASS** |
| `changed_key` *(đổi `reg_belt_main` thành `reg_replaced`)* | **`1`** | `None` *(không ghi `completed_verified`)* | `graph_sha256_mismatch:part_graphs/front_fix1/part_graph.json` (`expected=f15bdedb...`, `got=a9f63cfe...`) | **PASS** |
| `missing_graph` *(bỏ `real_crossed` khỏi `g1_part_graphs`)* | **`1`** | `None` *(không ghi `completed_verified`)* | `manifest_sha256_mismatch` (`expected=ec0b04d5...`, `got=8948228f...`) & `missing_inventory_graphs:['part_graphs/real_crossed/part_graph.json']` | **PASS** |

---

## 4. So sánh kết quả bản sạch với `v1.0.0` & Bảng SHA-256

### So sánh `m2_03c_v1.0.1_fix1` (`fix1/run_1`, `fix1/run_2`, `qa-c05-_emqv76j/clean/out`) với `m2_03c_v1.0.0` (`v1/run_2`)

| Hạng mục đối chiếu | `v1.0.0` (`v1/run_2`) | `fix1` (`run_1` / `run_2` / `clean`) | Sai lệch |
|---|---|---|---|
| Toàn bộ 83 dòng `profiles` trong `profiles.json` (`preserve_approved`) | 83 vùng, 0 auto, 83 review | 83 vùng, 0 auto, 83 review | **`0/83` (khớp 100%, `COMPARE_PROFILES_EQ=True`)** |
| Toàn bộ 83 dòng `profiles` trong `profiles_blinded.json` (`independent_blinded`) | 37/37 đề xuất chuyển động khớp, 12/12 mốc C04, 0/83 bất biến | 37/37 đề xuất chuyển động khớp, 12/12 mốc C04, 0/83 bất biến | **`0/83` (khớp 100%, `COMPARE_BLINDED_EQ=True`)** |
| Công thức & ngưỡng `formulas_and_thresholds` (`config_locked.json`) | Bản khóa v1 | Bản khóa v1 | **`0` thay đổi (`COMPARE_THRESHOLDS_EQ=True`)** |
| Tính lặp lại byte-to-byte giữa 3 lượt sạch `fix1` (`run_1`, `run_2`, bản sao `qa-c05/clean`) | — | Trùng hoàn toàn SHA-256 cho cả `profiles.json` và `profiles_blinded.json` | **`0` byte khác biệt** |
| Khác biệt có chủ đích duy nhất giữa tệp `v1.0.0` và `fix1` | `"version": "m2_03c_v1.0.0"` | `"version": "m2_03c_v1.0.1_fix1"`, bổ sung `input_mode` và `inventory_verification` trong manifest | Chỉ siêu dữ liệu phiên bản & bằng chứng xác thực nguồn |

### Bảng SHA-256 xác minh toàn vẹn

| Tệp | Vai trò | SHA-256 |
|---|---|---|
| [scripts/accept_m203c.py](file:///d:/2.5D-Character-Studio/scripts/accept_m203c.py) | Bộ kiểm tra luật C02 Codex (**nguyên bản**) | `5BEEE15022D0D5CB0EE5C29CF7458E3B1F3D4F0AE91B4BA64186681C6FEB10CD` |
| [scripts/accept_m203c_inputs.py](file:///d:/2.5D-Character-Studio/scripts/accept_m203c_inputs.py) | Bộ kiểm tra đầu vào C05 Codex (**nguyên bản**) | `0B0EA2F3E793CA9DC9018E502830738CF650D3F05852CDAB4881AE454CC09434` |
| [runs/review-m203b-fix5-481a/inputs.json](file:///d:/2.5D-Character-Studio/runs/review-m203b-fix5-481a/inputs.json) | Kiểm kê nguồn fix5 độc lập (**nguyên bản**) | `E8F6A61B541521FF09855B346B1A9D1839E4905A6E07096823CD598A82CFCC36` |
| [runs/m2-03b/20261230-m2-03b-fix5/run_1/m2_03b_manifest.json](file:///d:/2.5D-Character-Studio/runs/m2-03b/20261230-m2-03b-fix5/run_1/m2_03b_manifest.json) | Manifest nguồn fix5 (**nguyên bản**) | `EC0B04D5455C28A75B641D932D491B2F4DA9E48EB4EDECC5AE0319D1CF247D13` |
| [processing/part_profiles.py](file:///d:/2.5D-Character-Studio/processing/part_profiles.py) | Lõi phân loại & xác thực nguồn fix1 | `A8883104E1D48C86E27D26BAC1C8C16F152F32C5B4EDBF6B96E50668058AE0AA` |
| [scripts/m2_03c_profiles.py](file:///d:/2.5D-Character-Studio/scripts/m2_03c_profiles.py) | CLI M2-03C fix1 | `73AA267C5140D11B9E21FC16D9021EA144E8AFA8A36D2E993AC345B5B5E6A67D` |
| [tests/test_m2_03c.py](file:///d:/2.5D-Character-Studio/tests/test_m2_03c.py) | 14 ca kiểm thử M2-03C (C01–C05 + hồi quy nguồn) | `EAA3BFE7348CE6EE73C6640AC4583D2CC37BB79E731CE8995A1332663E1B9023` |
| [runs/qa-m203c-h_vjmsxz/rules.json](file:///d:/2.5D-Character-Studio/runs/qa-m203c-h_vjmsxz/rules.json) | Kết quả 15/15 ca luật C02 | `A0A8BED8A66F5C24AEC02DEE447BF3EB91BC16F47911AC2A99D398885CD50021` |
| [runs/m2-03c/20261231-m2-03c-fix1/accept_inputs.log](file:///d:/2.5D-Character-Studio/runs/m2-03c/20261231-m2-03c-fix1/accept_inputs.log) | Log 5/5 ca C05 (`accept_m203c_inputs.py`) | `05848F59842819B37CBE24DA987968FB0E1FE79EA77E2A6A91C2E56B77252036` |
| `profiles.json` (`fix1/run_1` = `fix1/run_2` = `qa-c05-_emqv76j/clean/out`) | Kết quả `preserve_approved` (3 lượt trùng khớp) | `38064ED98B35C2D53552C60A6A6851BADF6D417F35E7EFD9AF82E0EB21EE826F` |
| `profiles_blinded.json` (`fix1/run_1` = `fix1/run_2` = `qa-c05-_emqv76j/clean/out`) | Kết quả `independent_blinded` (3 lượt trùng khớp) | `D4E53127B201ECF7E0274F67BA8CF0FC85CFA777DE2521D51B67E53E55E93D9B` |
| [runs/m2-03c/20261231-m2-03c-fix1/run_1/config_locked.json](file:///d:/2.5D-Character-Studio/runs/m2-03c/20261231-m2-03c-fix1/run_1/config_locked.json) | Cấu hình khóa fix1 | `3EC0366FB99535F6C7AED1C9F91F8D2316884E0B2949D69058836E6A91A36518` |
| [runs/m2-03c/20261231-m2-03c-fix1/run_1/m2_03c_manifest.json](file:///d:/2.5D-Character-Studio/runs/m2-03c/20261231-m2-03c-fix1/run_1/m2_03c_manifest.json) | Manifest lượt 1 | `54CAFA58E01AF9490102F65BB97021072EC4B07191016FF911A674CEACEDAE5D` |
| [runs/m2-03c/20261231-m2-03c-fix1/run_2/m2_03c_manifest.json](file:///d:/2.5D-Character-Studio/runs/m2-03c/20261231-m2-03c-fix1/run_2/m2_03c_manifest.json) | Manifest lượt 2 | `3DAEEE0163E84453304E5B47AC578FE3D684A4070D0BDC6483596973F0728A46` |

---

## 5. Bảng tổng hợp từ lượt chạy sạch (`fix1/run_1`)

*(Trích nguyên văn từ [m2_03c_tables.md](file:///d:/2.5D-Character-Studio/runs/m2-03c/20261231-m2-03c-fix1/run_1/m2_03c_tables.md); giữ nguyên phạm vi trung thực: 3 pipeline ngoài Character chỉ chạy trên mẫu tổng hợp, trục vật liệu ảnh thật chưa hiệu chuẩn giữ `unknown` / `review`)*

### Bảng 1 (C01/C03). Thống kê đề xuất theo từng pipeline (chế độ ẩn nhãn `independent_blinded`)

| Pipeline | Phạm vi dữ liệu | Số đồ thị | Tổng vùng | Vùng `auto` | Vùng `review` | Chuyển động có căn cứ | Chuyển động `unknown` | Vật liệu `unknown` | Khớp chuyển động tham chiếu (trên vùng có đề xuất) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `character` | 5 ảnh thật + `front_fix1` (có rig) | 6 | **75** | 0 | 75 | **30** | 45 | 75 | `30/30` |
| `creature` | Mẫu tổng hợp (chưa có ảnh thật) | 1 | **3** | 0 | 3 | **2** | 1 | 3 | `2/2` |
| `object` | Mẫu tổng hợp không xương (chưa có ảnh thật) | 1 | **2** | 0 | 2 | **2** | 0 | 2 | `2/2` |
| `environment` | Mẫu tổng hợp (chưa có ảnh thật) | 1 | **3** | 0 | 3 | **3** | 0 | 3 | `3/3` |
| **Tổng cộng** | 9 đồ thị · 81 bộ phận | **9** | **83** | 0 | 83 | **37** | 46 | 83 | **`37/37`** |

### Bảng 2 (C04). Đối chiếu chuyển động các vùng mốc ở chế độ ẩn nhãn (không đọc nhãn/ID/tên tệp)

| Vùng mốc | Tài sản / Vùng | Pipeline | Kỳ vọng C04 | Suy luận ẩn nhãn | Dấu hiệu (`evidence`) | Nguồn suy luận | Trạng thái |
|---|---|---|---|---|---|---|---|
| Cổ ủng trái (front_fix1) | `front_fix1` / `reg_left_boot_cuff` | `character` | `weighted` | **`weighted`** | `flex_joint` | `kinematic:multi_region_parent_bone_coupling` | **ĐẠT** |
| Cổ ủng phải (front_fix1) | `front_fix1` / `reg_right_boot_cuff` | `character` | `weighted` | **`weighted`** | `flex_joint` | `kinematic:multi_region_parent_bone_coupling` | **ĐẠT** |
| Đế ủng trái (front_fix1) | `front_fix1` / `reg_left_boot_sole` | `character` | `rigid` | **`rigid`** | `ground_contact`, `rigid_span` | `geometry:foreground_bottom_contact_band`, `kinematic:multi_region_single_bone_rigid_base` | **ĐẠT** |
| Đế ủng phải (front_fix1) | `front_fix1` / `reg_right_boot_sole` | `character` | `rigid` | **`rigid`** | `ground_contact`, `rigid_span` | `geometry:foreground_bottom_contact_band`, `kinematic:multi_region_single_bone_rigid_base` | **ĐẠT** |
| Tà trước tự do (front_fix1) | `front_fix1` / `reg_hem_front_main` | `character` | `cloth` | **`cloth`** | `free_panel` | `topology_and_image:leaf_drapery_multi_occlusion_vertical_folds` | **ĐẠT** |
| Tà sau tự do (front_fix1) | `front_fix1` / `reg_rear_hem_main` | `character` | `cloth` | **`cloth`** | `free_panel` | `topology_and_image:leaf_drapery_multi_occlusion_vertical_folds` | **ĐẠT** |
| Giáp cứng (armor) | `armor` / `reg_plate_main` | `character` | `rigid` | **`rigid`** | `rigid_span` | `geometry:protected_elongated_rigid_span` | **ĐẠT** |
| Giáo cứng (spear) | `spear` / `reg_weapon_main` | `character` | `rigid` | **`rigid`** | `ground_contact`, `rigid_span` | `geometry:foreground_bottom_contact_band`, `geometry:protected_elongated_rigid_span` | **ĐẠT** |
| Áo choàng tự do (cape) | `cape` / `reg_cloak_main` | `character` | `cloth` | **`cloth`** | `free_panel`, `ground_contact` | `geometry:foreground_bottom_contact_band`, `image_and_geometry:large_vertical_fold_drapery_panel` | **ĐẠT** |
| Đuôi sinh vật (mẫu tổng hợp Creature) | `synthetic_creature_tail` / `reg_tail` | `creature` | `chain` | **`chain`** | `serial_anchors` | `topology:cantilevered_elongated_child_appendage` | **ĐẠT** |
| Nắp rương bản lề (mẫu tổng hợp Object) | `synthetic_object_chest_boneless` / `reg_lid` | `object` | `rigid` | **`rigid`** | `hinge` | `topology:shared_pivot_attaches_relation` | **ĐẠT** |
| Mặt đất tĩnh (mẫu tổng hợp Environment) | `synthetic_environment_tree_canopy` / `reg_ground` | `environment` | `static` | **`static`** | `fixed_base` | `geometry:unanchored_grounded_environment_base` | **ĐẠT** |

### Bảng 3 (C01/C03). Xác minh 9 đồ thị đầu vào, bảo toàn nhãn đã duyệt & bất biến đổi ID/đảo thứ tự

| Đồ thị (`asset_id`) | Pipeline | Bộ phận / Vùng | Bảo toàn nhãn duyệt | Sai lệch đổi ID + đảo thứ tự | Trạng thái |
|---|---|---:|---|---:|---|
| `front_fix1` | `character` | 19 / 21 | Nguyên vẹn (0 sửa) | **`0/21`** | **ĐẠT** |
| `armor` | `character` | 12 / 12 | Nguyên vẹn (0 sửa) | **`0/12`** | **ĐẠT** |
| `cape` | `character` | 7 / 7 | Nguyên vẹn (0 sửa) | **`0/7`** | **ĐẠT** |
| `crossed` | `character` | 15 / 15 | Nguyên vẹn (0 sửa) | **`0/15`** | **ĐẠT** |
| `front` | `character` | 9 / 9 | Nguyên vẹn (0 sửa) | **`0/9`** | **ĐẠT** |
| `spear` | `character` | 11 / 11 | Nguyên vẹn (0 sửa) | **`0/11`** | **ĐẠT** |
| `synthetic_creature_tail` | `creature` | 3 / 3 | Nguyên vẹn (0 sửa) | **`0/3`** | **ĐẠT** |
| `synthetic_environment_tree_canopy` | `environment` | 3 / 3 | Nguyên vẹn (0 sửa) | **`0/3`** | **ĐẠT** |
| `synthetic_object_chest_boneless` | `object` | 2 / 2 | Nguyên vẹn (0 sửa) | **`0/2`** | **ĐẠT** |

---

**Kết luận bàn giao:** Đã khắc phục triệt để lỗi C05 duyệt nhầm nguồn (`accept_m203c_inputs.py` đạt **`5/5`**, `accept_m203c.py` đạt **`15/15`**, toàn kho đạt **`159/159`**, bản sạch trùng khớp 100% đề xuất với `v1.0.0`). Dừng ở trạng thái **`CHỜ DUYỆT`**; không tự commit và chưa mở M2-03D.
