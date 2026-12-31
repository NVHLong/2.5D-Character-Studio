# M2-03C v1 · Báo cáo kết quả — Vật liệu và kiểu biến dạng theo vùng

- **Trạng thái:** **`CHỜ DUYỆT`**
- **Phiên bản:** `m2_03c_v1.0.0`
- **Ngày hoàn thành:** `2026-12-31`
- **Nguồn đồ thị đầu vào đã khóa (chỉ đọc):** [m2_03b_manifest.json](file:///d:/2.5D-Character-Studio/runs/m2-03b/20261230-m2-03b-fix5/run_1/m2_03b_manifest.json) (`SHA-256: EC0B04D5455C28A75B641D932D491B2F4DA9E48EB4EDECC5AE0319D1CF247D13`, gồm 9 `part_graph.json`, 81 bộ phận, 83 vùng hợp lệ)
- **Thư mục chạy chính thức (cô lập):** [runs/m2-03c/20261231-m2-03c-v1/run_2](file:///d:/2.5D-Character-Studio/runs/m2-03c/20261231-m2-03c-v1/run_2/m2_03c_manifest.json) (đối chiếu lặp lại khớp từng byte với `run_1`)
- **Kết quả kiểm tra quy tắc đã khóa (Codex):** [rules.json](file:///d:/2.5D-Character-Studio/runs/qa-m203c-intq5boi/rules.json) (`15/15` ca đạt cả 2 chiều thứ tự dấu hiệu, `0` lỗi)
- **Đặc tả nghiệm thu:** [M2_03C_ACCEPTANCE.md](file:///d:/2.5D-Character-Studio/docs/architecture/M2_03C_ACCEPTANCE.md) · [ANTIGRAVITY_TASK.md](file:///d:/2.5D-Character-Studio/ANTIGRAVITY_TASK.md)

---

## 1. Tóm tắt triển khai & các tệp đã tạo/sửa

Không chỉnh sửa bất kỳ tệp nguồn, ảnh, mesh, trọng số rig, benchmark, `latest.json`, giao diện Studio hay thư mục chạy cũ nào (`27/27` tệp được bảo vệ giữ nguyên SHA-256). Không sửa và không nhập khẩu `scripts/accept_m203c.py` trong mã sản phẩm.

| Tệp | Vai trò | SHA-256 |
|---|---|---|
| [processing/part_profiles.py](file:///d:/2.5D-Character-Studio/processing/part_profiles.py) | Lõi phân loại độc lập 2 trục `classify_region(data)`, bộ lọc ẩn nhãn `build_blinded_graph_payload`, trích xuất bằng chứng hình học/cấu trúc/động học `extract_region_evidence_blinded`, kiểm định bất biến đổi ID & đảo thứ tự, và điều phối pipeline 2 chế độ (`preserve_approved` & `independent_blinded`) | `27586F91C55287BF9952845EDD88872F737033C413DBCC7EEF22715E2D40EB2F` |
| [scripts/m2_03c_profiles.py](file:///d:/2.5D-Character-Studio/scripts/m2_03c_profiles.py) | CLI chạy M2-03C vào thư mục `--out-dir` mới/cô lập, từ chối ghi đè và thoát mã lỗi `1` (fail-closed) khi gặp đầu vào lỗi | `36723BDB6251CBD685656E44EC477A5D234E17D86072B8BEE0CD1FF9291760F2` |
| [tests/test_m2_03c.py](file:///d:/2.5D-Character-Studio/tests/test_m2_03c.py) | 12 ca kiểm thử đơn vị & tích hợp độc lập phủ C01–C05 (không nhập khẩu `accept_m203c.py`) | `9F06CCDE9929023F7AC5398081C75AB6FEB820429A50CEF92473FF1300026EC0` |
| [docs/reports/M2_03C_RESULT.md](file:///d:/2.5D-Character-Studio/docs/reports/M2_03C_RESULT.md) | Báo cáo nghiệm thu M2-03C v1 (bản hiện tại) | *(báo cáo này)* |
| [scripts/accept_m203c.py](file:///d:/2.5D-Character-Studio/scripts/accept_m203c.py) | Bộ kiểm tra quy tắc khóa của Codex (**KHÔNG SỬA**, khớp nguyên bản 100%) | `5BEEE15022D0D5CB0EE5C29CF7458E3B1F3D4F0AE91B4BA64186681C6FEB10CD` |

### Các hiện vật chính thức trong thư mục chạy

| Hiện vật | Đường dẫn | SHA-256 |
|---|---|---|
| Manifest tổng hợp | [m2_03c_manifest.json](file:///d:/2.5D-Character-Studio/runs/m2-03c/20261231-m2-03c-v1/run_2/m2_03c_manifest.json) | `73DF8634821FF3F415938FE3269AB89D91A50F92C12FC87DB35CAFA27CCFD25D` |
| Cấu hình & ngưỡng đã khóa trước khi chạy | [config_locked.json](file:///d:/2.5D-Character-Studio/runs/m2-03c/20261231-m2-03c-v1/run_2/config_locked.json) | `2701BDE7B88D9E7D2F38BAECB20F44F835B3FCBB30C70B281FF71635DA232CCC` |
| Kết quả chế độ giữ nhãn duyệt (`preserve_approved`) | [profiles.json](file:///d:/2.5D-Character-Studio/runs/m2-03c/20261231-m2-03c-v1/run_2/profiles.json) | `E58CFFF5F25FA383EB353815E199FAB5D18A74B1632EB61C74BB9A7EB5A0293F` |
| Kết quả chế độ ẩn nhãn độc lập (`independent_blinded`) | [profiles_blinded.json](file:///d:/2.5D-Character-Studio/runs/m2-03c/20261231-m2-03c-v1/run_2/profiles_blinded.json) | `A9945B18E3B1CD7FE0784EA1C38C231CA51733A67A8189793F12E07EF30BE296` |
| Bảng tổng hợp tự sinh từ manifest | [m2_03c_tables.md](file:///d:/2.5D-Character-Studio/runs/m2-03c/20261231-m2-03c-v1/run_2/m2_03c_tables.md) | khớp nguyên văn với Mục 4 bên dưới |
| Nhật ký chạy | [m2_03c.log](file:///d:/2.5D-Character-Studio/runs/m2-03c/20261231-m2-03c-v1/run_2/m2_03c.log) | 9 đồ thị, thời gian chạy `~6.9s` trên CPU offline |
| Kiểm tra quy tắc đã khóa (Codex) | [rules.json](file:///d:/2.5D-Character-Studio/runs/qa-m203c-intq5boi/rules.json) | `A0A8BED8A66F5C24AEC02DEE447BF3EB91BC16F47911AC2A99D398885CD50021` |

---

## 2. Lệnh kiểm định đã chạy & mã thoát (Exit Codes)

Toàn bộ lệnh bàn giao bắt buộc được chạy sau lần sửa mã cuối cùng, trên CPU offline với `$env:PYTHONUTF8='1'` và `$env:ANALYSIS_DIR='runs/auto/benchmark/geometry-e4597eea'`:

| STT | Lệnh đã chạy | Mã thoát | Kết quả ghi nhận |
|---:|---|---:|---|
| 1 | `.\.venv\Scripts\python.exe -B scripts/m2_03c_profiles.py --out-dir runs/m2-03c/20261231-m2-03c-v1/run_2` | **`0`** | `status=completed_verified`, `9` đồ thị, `81` bộ phận, `83` vùng, `37/37` đề xuất chuyển động khớp, `protected_ok=True`, `c03_inv=True`, `c04_ok=True` |
| 2 | `.\.venv\Scripts\python.exe -B scripts/m2_03c_profiles.py --out-dir runs/m2-03c/20261231-m2-03c-v1/run_1` *(thử ghi đè thư mục đã tồn tại)* | **`1`** | `FileExistsError: Refusing to overwrite non-empty M2-03C output directory` (fail-closed) |
| 3 | `.\.venv\Scripts\python.exe -B scripts/accept_m203c.py --self-test` | **`0`** | `CHECKER_ONLY 15 cases. No product verdict.` |
| 4 | `.\.venv\Scripts\python.exe -B scripts/accept_m203c.py` | **`0`** | `D:\2.5D-Character-Studio\runs\qa-m203c-intq5boi 0 failures` (`15/15` ca quy tắc đạt cả 2 thứ tự dấu hiệu) |
| 5 | `.\.venv\Scripts\python.exe -B -m unittest tests.test_m2_03c -v` | **`0`** | `Ran 12 tests in 2.406s — OK` |
| 6 | `.\.venv\Scripts\python.exe -B -m unittest discover -s tests` | **`0`** | **`Ran 157 tests in 459.357s — OK`** (toàn bộ 145 kiểm thử cũ + 12 kiểm thử mới của M2-03C) |

---

## 3. Ma trận đối chiếu tiêu chí nghiệm thu C01–C06

| Tiêu chí | Yêu cầu cốt lõi (`M2_03C_ACCEPTANCE.md`) | Kết quả thực tế & Bằng chứng | Đánh giá |
|---|---|---|---|
| **C01** | Đọc đúng 9 `part_graph.json` đã duyệt từ `fix5`; mỗi `(asset_id, part_id, region_id)` có đúng 1 đề xuất (`83` khóa duy nhất); không sửa tệp gốc/nhãn thủ công; chỉ ghi vào thư mục chạy riêng | Đọc đủ `9` đồ thị (`81` bộ phận, `83` khóa vùng duy nhất) không hardcode số lượng trong thuật toán; `preserve_approved` bảo toàn `83/83` nhãn `material`/`motion` gốc trong `protected_manual_values`; `27/27` tệp bảo vệ nguyên vẹn (`0` thay đổi); `m2_03c_tables.md` sinh trực tiếp từ `m2_03c_manifest.json` | **ĐẠT** |
| **C02** | `classify_region(data)` vượt qua đủ 15/15 ca trong `scripts/accept_m203c.py` ở cả 2 thứ tự dấu hiệu; độc lập 2 trục; `ground_contact` không tự bầu nhãn; không sửa input; `motion` đúng enum schema | `scripts/accept_m203c.py --self-test` (`exit 0`) và `scripts/accept_m203c.py` (`exit 0`, `0 failures`, [rules.json](file:///d:/2.5D-Character-Studio/runs/qa-m203c-intq5boi/rules.json)); kiểm thử bổ sung trong `TestM203CClassifierRules` | **ĐẠT** |
| **C03** | Tách 2 chế độ (`preserve_approved` vs `independent_blinded`); chế độ ẩn nhãn không đọc ID/role/tên tệp/nhãn sẵn; bất biến khi đổi ID + đảo thứ tự (`0/83` sai lệch); mỗi pipeline có `>= 1` đề xuất chuyển động có căn cứ | `build_blinded_graph_payload` loại bỏ hoàn toàn ID/role/tên tệp/`material`/`motion`/`evidence`/`checks` trước khi trích xuất; kết nối ngữ cảnh rig qua kiểm tra cấu trúc (kích thước canvas + xương binding + chồng lấp mặt nạ), không so khớp chuỗi tên đồ thị; sai lệch đổi ID + đảo thứ tự + đầu độc nhãn ẩn là **`0/83`** trên cả 9 đồ thị; cả 4 pipeline đều có đề xuất chuyển động có căn cứ (`character: 30`, `creature: 2`, `object: 2`, `environment: 3`) | **ĐẠT** |
| **C04** | Kiểm chứng chuyển động ở chế độ ẩn nhãn trên 12 vùng mốc (`front_fix1` cổ ủng `weighted` / đế ủng `rigid` / tà `cloth`, `armor` giáp `rigid`, `spear` giáo `rigid`, `cape` áo choàng `cloth`, mẫu tổng hợp đuôi `chain`, nắp rương `rigid`, mặt đất `static`); nêu rõ nguồn suy luận & giới hạn mẫu tổng hợp | **`12/12` vùng mốc khớp chính xác** ở chế độ ẩn nhãn, ghi rõ từng nguồn suy luận (`kinematic`, `topology`, `geometry`, `image_and_geometry`) trong Bảng 2; ghi rõ 3 pipeline ngoài Character hiện mới chạy trên mẫu tổng hợp | **ĐẠT** |
| **C05** | Lặp lại đồng nhất cùng cấu hình; kiểm thử âm fail-closed (JSON hỏng, lệch SHA-256, thiếu mặt nạ/vùng rỗng, trùng khóa vùng, ghi đè thư mục); vùng hợp lệ nhưng thiếu tín hiệu đi vào `review`; vượt qua toàn bộ `unittest` toàn kho | `run_1` và `run_2` khớp byte-to-byte cho cả `profiles.json` (`E58CFFF5...`) và `profiles_blinded.json` (`A9945B18...`); `TestM203CDeterminismAndNegativeFailClosed` chứng minh đủ 5 ca âm trả mã lỗi khác `0` và ca hợp lệ thiếu tín hiệu trả `material=unknown`, `motion=unknown`, `state=review`, `confidence=null`; toàn kho **`157/157` tests OK** | **ĐẠT** |
| **C06** | Không tự mở rộng phạm vi (thẩm mỹ, tốc độ, đoán vật liệu từ màu); ghi hạng mục ngoài phạm vi (nếu có) vào backlog | Giữ chặt phạm vi M2-03C v1, không chỉnh ảnh/mesh/rig/Studio; chưa cần thêm thay đổi cấu trúc ngoài phạm vi | **ĐẠT** |

---

## 4. Bảng tổng hợp kết quả (tự sinh từ `m2_03c_manifest.json`)

*(Trích nguyên văn từ [m2_03c_tables.md](file:///d:/2.5D-Character-Studio/runs/m2-03c/20261231-m2-03c-v1/run_2/m2_03c_tables.md))*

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

## 5. Ca sai, ca `review` & Giới hạn trung thực của bản v1

1. **Ca sai trên các vùng có đề xuất chuyển động (`wrong_motion_cases`):** **`0/37`** (không có đề xuất chuyển động nào lệch so với nhãn tham chiếu).
2. **Ca `review` (`83/83` vùng) và lý do trung thực:**
   - **Trục vật liệu (`material`):** Trên tập ảnh thật hiện chưa có bộ nhãn vật liệu độc lập và tín hiệu bề mặt đã hiệu chuẩn, nên theo đúng nguyên tắc trong `M2_03C_ACCEPTANCE.md` (*không tự đoán vật liệu từ màu sắc hay vị trí trên ảnh, không gắn điểm `confidence` chưa hiệu chuẩn*), chế độ `independent_blinded` giữ `material = "unknown"`, `confidence = null` và đưa vùng vào trạng thái `review` (trong khi chế độ `preserve_approved` vẫn bảo toàn nguyên vẹn toàn bộ nhãn vật liệu đã được duyệt thủ công trước đó). Quy tắc phân loại vật liệu 2 trục vẫn được khóa và kiểm định đầy đủ 15/15 ca qua `classify_region` + `scripts/accept_m203c.py`.
   - **Trục chuyển động (`motion`):** Có **`37/83`** vùng có tín hiệu vật lý/cấu trúc/động học rõ ràng và cho đề xuất chuyển động có căn cứ (`37/37` khớp); **`46/83`** vùng còn lại (`45` vùng thuộc 5 ảnh Character 2D chưa có rig/trọng số xương và `1` vùng `part_body` gốc của mẫu tổng hợp Creature) chưa đủ tín hiệu để kết luận kiểu biến dạng nên chủ động xuất `motion = "unknown"` và đi vào `review`.
3. **Giới hạn dữ liệu ngoài Character (nêu rõ theo C04):**
   - Pipeline `character` đã chạy trên **5 ảnh thật** (`front`, `crossed`, `cape`, `armor`, `spear`) cùng **`front_fix1`** (có mesh & trọng số xương).
   - Ba pipeline **`creature`**, **`object`**, và **`environment`** hiện **chỉ mới có dữ liệu mẫu tổng hợp** (`synthetic_creature_tail`, `synthetic_object_chest_boneless`, `synthetic_environment_tree_canopy`) — chưa có tập ảnh thật để kiểm chứng độ tổng quát trên ảnh chụp/vẽ thực tế.

---

## 6. Cách tái lập

```powershell
$env:PYTHONUTF8='1'
$env:ANALYSIS_DIR='runs/auto/benchmark/geometry-e4597eea'

# 1. Chạy pipeline M2-03C vào thư mục cô lập mới
.\.venv\Scripts\python.exe -B scripts/m2_03c_profiles.py --out-dir runs/m2-03c/20261231-m2-03c-v1/run_repro

# 2. Chạy bộ kiểm tra quy tắc đã khóa của Codex
.\.venv\Scripts\python.exe -B scripts/accept_m203c.py --self-test
.\.venv\Scripts\python.exe -B scripts/accept_m203c.py

# 3. Chạy kiểm thử M2-03C và toàn bộ kho
.\.venv\Scripts\python.exe -B -m unittest tests.test_m2_03c -v
.\.venv\Scripts\python.exe -B -m unittest discover -s tests
```

---

**Kết luận bàn giao:** Đã hoàn thành đầy đủ M2-03C v1 (C01–C06), toàn bộ kiểm thử quy tắc (`15/15`) và kiểm thử toàn kho (`157/157`) đều đạt với mã thoát `0`. Dừng lại ở trạng thái **`CHỜ DUYỆT`** để Codex nghiệm thu; chưa mở mốc tiếp theo.
