# M2-03D v1 · Báo cáo kết quả — Kiểm tra chuyển động tự động theo vùng

- **Trạng thái:** **`CHỜ DUYỆT`**
- **Phiên bản:** `m2_03d_v1.0.0`
- **Ngày hoàn thành:** `2026-12-31`
- **Phiếu nhiệm vụ:** [ANTIGRAVITY_TASK.md](file:///d:/2.5D-Character-Studio/ANTIGRAVITY_TASK.md)
- **Đặc tả nghiệm thu:** [M2_03D_ACCEPTANCE.md](file:///d:/2.5D-Character-Studio/docs/architecture/M2_03D_ACCEPTANCE.md)
- **Nguồn khóa (chỉ đọc):**
  - [m2_03c_manifest.json](file:///d:/2.5D-Character-Studio/runs/m2-03c/20261231-m2-03c-fix1/run_1/m2_03c_manifest.json) (`SHA-256: 54CAFA58E01AF9490102F65BB97021072EC4B07191016FF911A674CEACEDAE5D`)
  - [inputs.json](file:///d:/2.5D-Character-Studio/runs/review-m203b-fix5-481a/inputs.json) (`SHA-256: E8F6A61B541521FF09855B346B1A9D1839E4905A6E07096823CD598A82CFCC36`)
  - [summary.log](file:///d:/2.5D-Character-Studio/runs/review-m203c-fix1-9abc/summary.log) (`SHA-256: D1670A9C8F8C1DD1E0E625454A4B9347CE788701ECFD17D042ADFE2BB576DE1B`)
- **Hai lượt chạy cô lập (khớp từng byte cho toàn bộ tệp dữ liệu):**
  - Lượt 1: [runs/m2-03d/v1/run_1/m2_03d_manifest.json](file:///d:/2.5D-Character-Studio/runs/m2-03d/v1/run_1/m2_03d_manifest.json) · [m2_03d.log](file:///d:/2.5D-Character-Studio/runs/m2-03d/v1/run_1/m2_03d.log)
  - Lượt 2: [runs/m2-03d/v1/run_2/m2_03d_manifest.json](file:///d:/2.5D-Character-Studio/runs/m2-03d/v1/run_2/m2_03d_manifest.json) · [m2_03d.log](file:///d:/2.5D-Character-Studio/runs/m2-03d/v1/run_2/m2_03d.log)

---

## 1. Tóm tắt kiến trúc & các tệp tạo mới

Tách rạch ròi **luật theo pha** (`evaluate_metric`), **bộ đánh giá tọa độ/quét** (`evaluate_godot_trace`, `run_in_memory_fault_probes`, `evaluate_anchor_sweep`), **bộ nhập xác thực khóa nguồn** (`load_and_verify_m2_03d_inputs`) và **báo cáo/điều phối** (`run_m2_03d_pipeline`). Chỉ bộ nhập biết tên tài sản và đường dẫn tương đối; không sửa ảnh, rig, trọng số, Studio, benchmark, `latest.json`, run cũ hay bất kỳ bộ thử nào của Codex (`37/37` tệp bảo vệ nguyên vẹn).

| Tệp | Vai trò | SHA-256 |
|---|---|---|
| [processing/motion_checks.py](file:///d:/2.5D-Character-Studio/processing/motion_checks.py) | Lõi `evaluate_metric(data)`, tính lại chỉ số từ tọa độ 25 bước trace Godot, 9 ca chèn lỗi bộ nhớ, quét 5 bước trên 3 mẫu tổng hợp, bộ xác thực SHA-256 nguồn khóa và điều phối M2-03D | `0F9F7FE7473B51A0029C63E6097E6FEA00F34F4032D7454DDA07480B56CC92F0` |
| [scripts/m2_03d_checks.py](file:///d:/2.5D-Character-Studio/scripts/m2_03d_checks.py) | CLI chạy vào `--out-dir` mới/cô lập (hỗ trợ bản sao nguyên vẹn ở đường dẫn khác, từ chối ghi đè và thoát mã `1` khi sai nguồn) | `42F73E44C9EF8378D8DEA6A8135282A74ADA8DCD0520F122D04C2738923F7ADA` |
| [tests/test_m2_03d.py](file:///d:/2.5D-Character-Studio/tests/test_m2_03d.py) | 9 phương thức kiểm thử độc lập phủ D01–D06 (không import `accept_m203d.py`), gồm đầu độc trường tính sẵn để chứng minh tính lại từ tọa độ và 6 ca âm fail-closed | `B24D04979763EFBC68112428A6CD50F0E924447BF60198B583DA6C13C7465642` |
| [docs/reports/M2_03D_RESULT.md](file:///d:/2.5D-Character-Studio/docs/reports/M2_03D_RESULT.md) | Báo cáo nghiệm thu M2-03D v1 (tệp này) | *(báo cáo này)* |
| [scripts/accept_m203d.py](file:///d:/2.5D-Character-Studio/scripts/accept_m203d.py) | Bộ kiểm tra D02 Codex (**nguyên bản**) | `D0B06E378360A61847FBA8C646F837C25191834685FF568462534B8D24C11F6B` |
| [scripts/accept_m203c.py](file:///d:/2.5D-Character-Studio/scripts/accept_m203c.py) | Bộ kiểm tra C02 Codex (**nguyên bản**) | `5BEEE15022D0D5CB0EE5C29CF7458E3B1F3D4F0AE91B4BA64186681C6FEB10CD` |
| [scripts/accept_m203c_inputs.py](file:///d:/2.5D-Character-Studio/scripts/accept_m203c_inputs.py) | Bộ kiểm tra C05 Codex (**nguyên bản**) | `0B0EA2F3E793CA9DC9018E502830738CF650D3F05852CDAB4881AE454CC09434` |

### Các hiện vật chính thức & xác minh lặp lại (`run_1` = `run_2`)

| Hiện vật | Đường dẫn (`run_1`) | SHA-256 (`run_1` = `run_2`) |
|---|---|---|
| Cấu hình khóa | [config_locked.json](file:///d:/2.5D-Character-Studio/runs/m2-03d/v1/run_1/config_locked.json) | `7DC08DC5505DA62A68FE1C016A3720CC44ED82D4CEFD580F96CD69CB949C1455` *(trùng `run_2`)* |
| Chi tiết 83 vùng | [region_checks.json](file:///d:/2.5D-Character-Studio/runs/m2-03d/v1/run_1/region_checks.json) | `61B234C78F05780C4F464B754F2DC4EF0BEC43FAAB74425CA8CE90ED310C807D` *(trùng `run_2`)* |
| Đánh giá 2 trace Godot | [trace_evaluations.json](file:///d:/2.5D-Character-Studio/runs/m2-03d/v1/run_1/trace_evaluations.json) | `FB48FB21FA5B88C0B348E07CD542DAF0494B9DEAD67A2F3E5D83141808B844B9` *(trùng `run_2`)* |
| Quét 5 bước 3 mẫu tổng hợp | [synthetic_sweeps.json](file:///d:/2.5D-Character-Studio/runs/m2-03d/v1/run_1/synthetic_sweeps.json) | `FAF94099F4AAB46AA9A311EBEF2498B15DD0B6B784D2AF2ED08B4693B69A48B5` *(trùng `run_2`)* |
| 9 ca chèn lỗi bộ nhớ | [fault_probes.json](file:///d:/2.5D-Character-Studio/runs/m2-03d/v1/run_1/fault_probes.json) | `865FA0451C5B87A19DEB7AE3959B73DA8C21D37DC26C193F69D9ACE9C5650BF9` *(trùng `run_2`)* |
| Bảng tự sinh | [m2_03d_tables.md](file:///d:/2.5D-Character-Studio/runs/m2-03d/v1/run_1/m2_03d_tables.md) | `5267BE3A1230424E3BEF1E744402A0437BAD3E0ED84EB1CA75860D2B98CB980F` *(trùng `run_2`)* |
| Manifest `run_1` / `run_2` | [run_1](file:///d:/2.5D-Character-Studio/runs/m2-03d/v1/run_1/m2_03d_manifest.json) · [run_2](file:///d:/2.5D-Character-Studio/runs/m2-03d/v1/run_2/m2_03d_manifest.json) | `BCC1D803...` / `C77757DC...` *(khớp 100% sau bỏ thời gian & đường dẫn)* |
| Hồi quy C02 & C05 | [rules.json](file:///d:/2.5D-Character-Studio/runs/qa-m203c-9mhv_4hp/rules.json) · [accept_m203c_inputs.log](file:///d:/2.5D-Character-Studio/runs/m2-03d/v1/accept_m203c_inputs.log) | `A0A8BED8...` · `5AA958BD...` |

---

## 2. Lệnh bàn giao đã chạy & mã thoát (Exit Codes)

Toàn bộ lệnh được chạy từ gốc dự án với `$env:PYTHONUTF8='1'` và `$env:ANALYSIS_DIR='runs/auto/benchmark/geometry-e4597eea'` sau lần sửa mã cuối cùng:

| STT | Lệnh đã chạy | Mã thoát | Kết quả ghi nhận |
|---:|---|---:|---|
| 1 | `.\.venv\Scripts\python.exe -B scripts/accept_m203d.py --self-test` | **`0`** | `CHECKER_ONLY 18 cases. No product verdict.` |
| 2 | `.\.venv\Scripts\python.exe -B scripts/accept_m203d.py` | **`0`** | **`D02 18/18`** |
| 3 | `.\.venv\Scripts\python.exe -B scripts/m2_03d_checks.py --out-dir runs/m2-03d/v1/run_1` | **`0`** | `status=completed_verified`, `83` vùng (`7` đã đo `pass`, `76` `review`), `weighted=pass`, `rigid_neg=fail`, `probes_ok=True`, `d04_ok=True`, `protected_ok=True` |
| 4 | `.\.venv\Scripts\python.exe -B scripts/m2_03d_checks.py --out-dir runs/m2-03d/v1/run_2` | **`0`** | Trùng từng byte toàn bộ tệp dữ liệu với `run_1`, manifest chuẩn hóa khớp 100% |
| 5 | `.\.venv\Scripts\python.exe -B scripts/m2_03d_checks.py --out-dir runs/m2-03d/v1/run_1` *(thử ghi đè)* | **`1`** | `FileExistsError: Refusing to overwrite non-empty M2-03D output directory` |
| 6 | `.\.venv\Scripts\python.exe -B scripts/accept_m203c.py` | **`0`** | `D:\2.5D-Character-Studio\runs\qa-m203c-9mhv_4hp 0 failures` ([rules.json](file:///d:/2.5D-Character-Studio/runs/qa-m203c-9mhv_4hp/rules.json)) |
| 7 | `.\.venv\Scripts\python.exe -B -X utf8 scripts/accept_m203c_inputs.py` | **`0`** | **`5/5 PASS`** (`runs/qa-c05-h5cx94ny`, [accept_m203c_inputs.log](file:///d:/2.5D-Character-Studio/runs/m2-03d/v1/accept_m203c_inputs.log)) |
| 8 | `.\.venv\Scripts\python.exe -B -m unittest tests.test_m2_03d -v` | **`0`** | `Ran 9 tests in 4.974s — OK` |
| 9 | `.\.venv\Scripts\python.exe -B -m unittest discover -s tests` | **`0`** | **`Ran 168 tests in 500.476s — OK`** (159 kiểm thử cũ + 9 kiểm thử mới M2-03D) |

---

## 3. Ma trận nghiệm thu D01–D06

| Tiêu chí | Yêu cầu cốt lõi (`M2_03D_ACCEPTANCE.md`) | Kết quả thực tế & Bằng chứng | Đánh giá |
|---|---|---|---|
| **D01** | Kiểm hash nguồn khóa trước phân tích (`m2_03c_manifest`, `profiles`, `profiles_blinded`, `config_locked`, `m2_03b_manifest`, 9 đồ thị, 2 trace Godot); khớp đủ 83 khóa vùng duy nhất; thiếu phép đo thì `review`, ngoài phạm vi thì `not_applicable`; không biến `unknown` thành `pass` | `load_and_verify_m2_03d_inputs` xác thực toàn bộ SHA-256 theo `inputs.json` và `summary.log` trước khi đánh giá; đối chiếu đủ `83` khóa vùng duy nhất giữa 9 đồ thị và 2 tệp profiles; `7/83` vùng đã đo (`pass`), **`76/83` vùng thiếu phép đo đi vào `review`** (0 vùng tự nâng lên `pass`); bảo toàn nhãn thủ công tách riêng đề xuất ẩn nhãn | **ĐẠT** |
| **D02** | `evaluate_metric(data)` đạt `18/18` ca trong `scripts/accept_m203d.py`; ổn định khi đảo thứ tự khóa; không sửa input; không import bộ thử | `scripts/accept_m203d.py --self-test` (`exit 0`) & `scripts/accept_m203d.py` → **`D02 18/18`** (`exit 0`); kiểm thử thêm trong `TestM203DRuleEngine` | **ĐẠT** |
| **D03** | Đọc đủ 25 bước mỗi trace (2 bên), tính lại độ trượt từ tọa độ gót/giữa đế/mũi so với `rest_0`, sai số cổ từ `cuff_xy` vs `shin_ref_xy`, nâng gót từ chênh lệch `y`, độ gập từ `opaque_cuff_max_disp_px`; weighted đạt 2 bên; rigid negative bắt lỗi cả 2 cổ (`cuff_error` & `cuff_flex`); không báo trượt khi nhấc gót hợp lệ; kiểm `mesh_health` (`flipped`, `degenerate`, `unbound`, `double_transform` == 0) từng bước; chèn riêng từng lỗi trong bộ nhớ định vị đúng bước | Tính lại khớp 3 chữ số thập phân với `summary.log` (đã test đầu độc trường tính sẵn -> vẫn tính đúng từ tọa độ); `three_phase_weighted` đạt 2 bên (`heel_lift.sole_slip = not_applicable`); `three_phase_rigid_negative` bắt lỗi cả 2 cổ (`left`: `7.517px` & `0.000px` tại bước `9`; `right`: `6.674px` & `0.000px` tại bước `10`), 2 đế đạt; `mesh_health = 0` đủ 25 bước; **`9/9` ca chèn lỗi bộ nhớ** phát hiện và định vị đúng bước (`8, 17, 18, 9, 10, 12, 13, 14, 15`) | **ĐẠT** |
| **D04** | Ba mẫu tổng hợp (`creature` đuôi `<= 2`, `object` nắp rương `<= 1.5`, `environment` nền `<= 0.05`): quét 5 bước sạch + bản lệch `3, 2, 1 px` tại bước giữa (`step 2`), nguồn neo rõ ràng | **`3/3` sạch đạt** (`0.000 px`), **`3/3` bản lệch bắt lỗi đúng vùng và đúng bước `2`** (`3.000 px`, `2.000 px`, `1.000 px`); neo `creature` & `object` lấy trực tiếp từ `part_graph.json`, neo `environment` lấy tâm mặt nạ `mask_ground` có ghi rõ nguồn | **ĐẠT** |
| **D05** | Hai lượt riêng đồng nhất sau bỏ thời gian & đường dẫn; từ chối nguồn sai hash, thiếu bước, khóa lặp, ghi đè thư mục; bảo toàn nguồn & tệp riêng; chạy lại C02, C05 & toàn kho | `run_1` và `run_2` trùng từng byte 6/6 tệp dữ liệu + khớp 100% manifest chuẩn hóa; bản sao sạch ở đường dẫn khác đạt (`exit 0`, trùng `region_checks.json`); 6 ca âm (`profiles` lặp khóa, `c_manifest` sai hash, trace thiếu bước, đồ thị sai hash, PNG hỏng, ghi đè thư mục) đều trả mã `1` & không sinh `completed_verified`; C02 `15/15`, C05 `5/5`, toàn kho **`168/168` OK** | **ĐẠT** |
| **D06** | Xuất manifest, cấu hình, log, bảng theo pipeline và chi tiết theo vùng, chỉ số, ngưỡng, đơn vị, pha, bước xấu nhất, lý do, nguồn; nêu rõ mẫu số kiểm được vs thiếu dữ liệu; phân biệt bằng chứng thật và mô phỏng | Đầy đủ hiện vật trong `runs/m2-03d/v1/run_1` và `run_2`; báo cáo rõ `7/83` vùng đã đo (`4` từ trace Godot thật `godot_saved_trace` + `3` từ mô phỏng tổng hợp `synthetic_simulation`) và `76/83` vùng thiếu phép đo (`review`); tách biệt kết luận mẫu lỗi (`rigid_negative = fail`) với trạng thái chạy pipeline (`completed_verified`) | **ĐẠT** |

---

## 4. Bảng kết quả chi tiết & bước xấu nhất (tự sinh từ `m2_03d_manifest.json`)

*(Trích nguyên văn từ [m2_03d_tables.md](file:///d:/2.5D-Character-Studio/runs/m2-03d/v1/run_1/m2_03d_tables.md))*

### Bảng 1 (D01/D06). Thống kê kiểm tra chuyển động theo pipeline (mẫu số kiểm được & vùng thiếu phép đo)

| Pipeline | Loại bằng chứng | Tổng vùng | Vùng đã đo (`pass` / `fail`) | Vùng thiếu phép đo (`review`) | Vùng `not_applicable` | Mẫu lỗi phát hiện (âm tính / lệch) |
|---|---|---:|---:|---:|---:|---|
| `character` | Trace Godot thật (`front_fix1` ủng) · 71 vùng chưa có trace | **75** | **4** (`4` / `0`) | 71 | 0 | `rigid_negative`: 2/2 cổ ủng bị bắt lỗi; 9/9 lỗi chèn bộ nhớ đúng bước |
| `creature` | Mô phỏng tổng hợp 5 bước (`part_tail`) · 2 vùng chưa đo | **3** | **1** (`1` / `0`) | 2 | 0 | Lệch `+3.0 px` tại bước `2` → **ĐÃ BẮT LỖI** |
| `object` | Mô phỏng tổng hợp 5 bước (`part_chest_lid`) · 1 vùng chưa đo | **2** | **1** (`1` / `0`) | 1 | 0 | Lệch `+2.0 px` tại bước `2` → **ĐÃ BẮT LỖI** |
| `environment` | Mô phỏng tổng hợp 5 bước (`part_ground`) · 2 vùng chưa đo | **3** | **1** (`1` / `0`) | 2 | 0 | Lệch `+1.0 px` tại bước `2` → **ĐÃ BẮT LỖI** |
| **Tổng cộng** | `9` đồ thị · `83` vùng | **83** | **7** (`7` / `0`) | 76 | 0 | `rigid_negative` + 3 mẫu lệch + 9 probe bộ nhớ đều bị phát hiện |

### Bảng 2 (D03/D06). Chi tiết đối chiếu hai trace Godot đã lưu của `front_fix1` (25 bước · 2 bên · nguồn thật `godot_saved_trace`)

| Trace | Bên / Vùng | Pha | Chỉ số | Giá trị đo | Ngưỡng | Đơn vị | Bước xấu nhất | Trạng thái | Lý do |
|---|---|---|---|---:|---:|---|---:|---|---|
| `three_phase_weighted` | `left_cuff` | `stance_load` | `cuff_error` | `0.000` | `<= 2.0` | `px` | `3` (`stance_1`) | **`pass`** | `character.stance_load.cuff_error=0px (<= 2px) -> pass` |
| `three_phase_weighted` | `left_cuff` | `stance_load` | `cuff_flex` | `11.272` | `>= 4.0` | `px` | `9` (`stance_7`) | **`pass`** | `character.stance_load.cuff_flex=11.27px (>= 4px) -> pass` |
| `three_phase_weighted` | `left_sole` | `stance_load` | `sole_slip` | `0.000` | `<= 1.5` | `px` | `3` (`stance_1`) | **`pass`** | `character.stance_load.sole_slip=0px (<= 1.5px) -> pass` |
| `three_phase_weighted` | `left_sole` | `heel_lift` | `toe_slip` | `0.000` | `<= 1.5` | `px` | `11` (`heel_lift_1`) | **`pass`** | `character.heel_lift.toe_slip=0px (<= 1.5px) -> pass` |
| `three_phase_weighted` | `left_sole` | `heel_lift` | `heel_rise` | `5.282` | `>= 3.0` | `px` | `18` (`heel_lift_8`) | **`pass`** | `character.heel_lift.heel_rise=5.282px (>= 3px) -> pass` |
| `three_phase_weighted` | `left_sole` | `heel_lift` | `sole_slip` | `5.300` | `—` | `px` | `18` (`heel_lift_8`) | **`not_applicable`** | `character.heel_lift.sole_slip: not_applicable (heel_lift_allows_valid_heel_elevation_do_not_lock_full_sole)` |
| `three_phase_weighted` | `right_cuff` | `stance_load` | `cuff_error` | `0.000` | `<= 2.0` | `px` | `3` (`stance_1`) | **`pass`** | `character.stance_load.cuff_error=0px (<= 2px) -> pass` |
| `three_phase_weighted` | `right_cuff` | `stance_load` | `cuff_flex` | `10.888` | `>= 4.0` | `px` | `10` (`stance_8`) | **`pass`** | `character.stance_load.cuff_flex=10.89px (>= 4px) -> pass` |
| `three_phase_weighted` | `right_sole` | `stance_load` | `sole_slip` | `0.001` | `<= 1.5` | `px` | `4` (`stance_2`) | **`pass`** | `character.stance_load.sole_slip=0.001px (<= 1.5px) -> pass` |
| `three_phase_weighted` | `right_sole` | `heel_lift` | `toe_slip` | `0.000` | `<= 1.5` | `px` | `11` (`heel_lift_1`) | **`pass`** | `character.heel_lift.toe_slip=0px (<= 1.5px) -> pass` |
| `three_phase_weighted` | `right_sole` | `heel_lift` | `heel_rise` | `6.602` | `>= 3.0` | `px` | `18` (`heel_lift_8`) | **`pass`** | `character.heel_lift.heel_rise=6.602px (>= 3px) -> pass` |
| `three_phase_weighted` | `right_sole` | `heel_lift` | `sole_slip` | `6.625` | `—` | `px` | `18` (`heel_lift_8`) | **`not_applicable`** | `character.heel_lift.sole_slip: not_applicable (heel_lift_allows_valid_heel_elevation_do_not_lock_full_sole)` |
| `three_phase_rigid_negative` | `left_cuff` | `stance_load` | `cuff_error` | `7.517` | `<= 2.0` | `px` | `9` (`stance_7`) | **`fail`** | `character.stance_load.cuff_error=7.517px (<= 2px) -> fail` |
| `three_phase_rigid_negative` | `left_cuff` | `stance_load` | `cuff_flex` | `0.000` | `>= 4.0` | `px` | `9` (`stance_7`) | **`fail`** | `character.stance_load.cuff_flex=0px (>= 4px) -> fail` |
| `three_phase_rigid_negative` | `left_sole` | `stance_load` | `sole_slip` | `0.000` | `<= 1.5` | `px` | `3` (`stance_1`) | **`pass`** | `character.stance_load.sole_slip=0px (<= 1.5px) -> pass` |
| `three_phase_rigid_negative` | `left_sole` | `heel_lift` | `toe_slip` | `0.000` | `<= 1.5` | `px` | `11` (`heel_lift_1`) | **`pass`** | `character.heel_lift.toe_slip=0px (<= 1.5px) -> pass` |
| `three_phase_rigid_negative` | `left_sole` | `heel_lift` | `heel_rise` | `5.282` | `>= 3.0` | `px` | `18` (`heel_lift_8`) | **`pass`** | `character.heel_lift.heel_rise=5.282px (>= 3px) -> pass` |
| `three_phase_rigid_negative` | `left_sole` | `heel_lift` | `sole_slip` | `5.300` | `—` | `px` | `18` (`heel_lift_8`) | **`not_applicable`** | `character.heel_lift.sole_slip: not_applicable (heel_lift_allows_valid_heel_elevation_do_not_lock_full_sole)` |
| `three_phase_rigid_negative` | `right_cuff` | `stance_load` | `cuff_error` | `6.674` | `<= 2.0` | `px` | `10` (`stance_8`) | **`fail`** | `character.stance_load.cuff_error=6.674px (<= 2px) -> fail` |
| `three_phase_rigid_negative` | `right_cuff` | `stance_load` | `cuff_flex` | `0.000` | `>= 4.0` | `px` | `10` (`stance_8`) | **`fail`** | `character.stance_load.cuff_flex=0px (>= 4px) -> fail` |
| `three_phase_rigid_negative` | `right_sole` | `stance_load` | `sole_slip` | `0.001` | `<= 1.5` | `px` | `4` (`stance_2`) | **`pass`** | `character.stance_load.sole_slip=0.001px (<= 1.5px) -> pass` |
| `three_phase_rigid_negative` | `right_sole` | `heel_lift` | `toe_slip` | `0.000` | `<= 1.5` | `px` | `11` (`heel_lift_1`) | **`pass`** | `character.heel_lift.toe_slip=0px (<= 1.5px) -> pass` |
| `three_phase_rigid_negative` | `right_sole` | `heel_lift` | `heel_rise` | `6.602` | `>= 3.0` | `px` | `18` (`heel_lift_8`) | **`pass`** | `character.heel_lift.heel_rise=6.602px (>= 3px) -> pass` |
| `three_phase_rigid_negative` | `right_sole` | `heel_lift` | `sole_slip` | `6.625` | `—` | `px` | `18` (`heel_lift_8`) | **`not_applicable`** | `character.heel_lift.sole_slip: not_applicable (heel_lift_allows_valid_heel_elevation_do_not_lock_full_sole)` |

### Bảng 3 (D04/D06). Kiểm tra quét 5 bước trên 3 mẫu tổng hợp (`synthetic_simulation` — ngưỡng dành cho mẫu thử)

| Pipeline | Tài sản / Vùng | Chỉ số | Nguồn neo | Bản sạch (max / ngưỡng) | Bản lệch giữa bước 2 (max / ngưỡng / bước) | Trạng thái D04 |
|---|---|---|---|---|---|---|
| `creature` | `synthetic_creature_tail` / `reg_tail` | `anchor_error` | `part_graph:synthetic_creature_tail/part_tail/anc_tail_base` | `0.000 px` (`<= 2.0`) → **`pass`** | `3.000 px` (`<= 2.0`, bước `2`) → **`fail`** | **ĐẠT** |
| `object` | `synthetic_object_chest_boneless` / `reg_lid` | `pivot_error` | `part_graph:synthetic_object_chest_boneless/part_chest_lid/anc_lid_hinge` | `0.000 px` (`<= 1.5`) → **`pass`** | `2.000 px` (`<= 1.5`, bước `2`) → **`fail`** | **ĐẠT** |
| `environment` | `synthetic_environment_tree_canopy` / `reg_ground` | `base_drift` | `derived_mask_centroid:synthetic_environment_tree_canopy/part_ground/mask_ground` | `0.000 px` (`<= 0.05`) → **`pass`** | `1.000 px` (`<= 0.05`, bước `2`) → **`fail`** | **ĐẠT** |

### Bảng 4 (D03). Định vị lỗi chèn riêng từng mục trong bộ nhớ sau khi kiểm hash (9/9 ca)

| Mã thử | Mô tả lỗi chèn | Mục tiêu | Bước chèn | Bước định vị | Phát hiện | Trạng thái |
|---|---|---|---:|---:|---|---|
| `fault_stance_sole_slip` | Trượt đế trái khi chịu lực (+2.5 px ở bước 8) | `reg_left_boot_sole:stance_load.sole_slip` | `8` | `8` | `có` | **ĐẠT** |
| `fault_heel_lift_toe_slip` | Trượt mũi phải khi nhấc gót (+2.2 px ở bước 17) | `reg_right_boot_sole:heel_lift.toe_slip` | `17` | `17` | `có` | **ĐẠT** |
| `fault_heel_lift_insufficient_rise` | Nhấc gót trái không đủ (tối đa 1.5 px tại bước 18) | `reg_left_boot_sole:heel_lift.heel_rise` | `18` | `18` | `có` | **ĐẠT** |
| `fault_cuff_tracking_error` | Cổ ủng trái tách khỏi ống chân (+3.5 px ở bước 9) | `reg_left_boot_cuff:stance_load.cuff_error` | `9` | `9` | `có` | **ĐẠT** |
| `fault_cuff_no_flex` | Cổ ủng phải đứng yên không gập (0.0 px tại bước đỉnh tải 10) | `reg_right_boot_cuff:stance_load.cuff_flex` | `10` | `10` | `có` | **ĐẠT** |
| `fault_mesh_flipped` | Tam giác lật (flipped=1 ở bước 12) | `mesh_health.flipped` | `12` | `12` | `có` | **ĐẠT** |
| `fault_mesh_degenerate` | Tam giác suy biến (degenerate=2 ở bước 13) | `mesh_health.degenerate` | `13` | `13` | `có` | **ĐẠT** |
| `fault_mesh_unbound` | Đỉnh không gắn xương (unbound=1 ở bước 14) | `mesh_health.unbound` | `14` | `14` | `có` | **ĐẠT** |
| `fault_mesh_double_transform` | Biến đổi kép (double_transform=1 ở bước 15) | `mesh_health.double_transform` | `15` | `15` | `có` | **ĐẠT** |

---

## 5. Giới hạn trung thực & phân biệt bằng chứng

- **Bằng chứng thật (`godot_saved_trace`):** Hiện chỉ có `4/83` vùng ủng của `front_fix1` (`reg_left_boot_cuff`, `reg_right_boot_cuff`, `reg_left_boot_sole`, `reg_right_boot_sole`) có chuỗi tọa độ 25 bước ghi từ Godot (`three_phase_weighted` & `three_phase_rigid_negative`).
- **Bằng chứng mô phỏng (`synthetic_simulation`):** `3/83` vùng thuộc 3 mẫu tổng hợp (`synthetic_creature_tail/reg_tail`, `synthetic_object_chest_boneless/reg_lid`, `synthetic_environment_tree_canopy/reg_ground`) được kiểm bằng phép quét 5 bước (ngưỡng `2.0 / 1.5 / 0.05 px` áp dụng cho mẫu thử tổng hợp, chưa có ảnh/trace thật trên 3 pipeline này).
- **Vùng chưa có phép đo (`76/83` vùng):** Gồm `17` vùng ngoài ủng của `front_fix1`, `54` vùng thuộc 5 ảnh Character 2D chưa có rig/trace, và `5` vùng còn lại của 3 mẫu tổng hợp. Toàn bộ `76` vùng này được ghi tường minh trạng thái **`review`** (`evidence_kind = "missing_measurement"`), không có bất kỳ vùng thiếu dữ liệu nào bị nâng thành `pass`.

---

**Kết luận bàn giao:** Hoàn thành đầy đủ M2-03D v1 (D01–D06): `accept_m203d.py` đạt **`18/18`**, hai lượt tích hợp `run_1`/`run_2` đồng nhất byte-to-byte, hồi quy `accept_m203c.py` (`15/15`), `accept_m203c_inputs.py` (`5/5`) và toàn kho (`168/168`) đều đạt mã thoát `0`. Dừng ở trạng thái **`CHỜ DUYỆT`**; không tự commit và chưa mở mốc tiếp theo.
