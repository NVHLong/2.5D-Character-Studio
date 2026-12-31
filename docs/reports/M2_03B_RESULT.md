# Báo cáo nghiệm thu M2-03B (Sửa lần 5 · Đóng G5 v1 & Danh sách quản lý theo hợp đồng)

- **Trạng thái**: **CHỜ DUYỆT**
- **Phiên bản**: `m2_03b_v0.2.4_fix5` (bộ nghiệm thu cố định **G5 v1** theo [M2_03B_G5_V1.md](file:///d:/2.5D-Character-Studio/docs/architecture/M2_03B_G5_V1.md) và [WORKFLOW.md](file:///d:/2.5D-Character-Studio/docs/WORKFLOW.md))
- **Run mới sạch đã verify**: `runs/m2-03b/20261230-m2-03b-fix5/run_1`
- **Nguồn chuẩn đầu vào (chỉ đọc)**: `runs/m2-03/20261230-m2-03-fix1/run_1/m2_03_manifest.json` (M2-03 fix1 đã duyệt) và `runs/auto/benchmark/geometry-e4597eea` (**41/41 tệp bảo vệ** gồm `final`/`fix1`/`fix2`/`fix3`/`fix4`, 4 thư mục kiểm định Codex, `scripts/accept_m203b_g5.py`, Studio `asset_types.gd`, `latest.json`, benchmark và các cảnh cũ đều có SHA-256 không đổi)
- **SHA-256 bộ thử độc lập cố định `scripts/accept_m203b_g5.py`**: `D7127EE818A9A75477B4F5FF19BECF1F7A25B8E01505704597D8B566D99456A0` (khớp tuyệt đối bản khóa v1, không chỉnh sửa)
- **Báo cáo bộ thử độc lập Codex**: [report.json](file:///d:/2.5D-Character-Studio/runs/qa-m203b-4f7x1ssi/report.json) (`"passed": true`, SHA-256 `9e1889b5b23adb31`, `verify_then_resume PASS`, `legacy_inventory PASS`)
- **Thời gian & bộ nhớ đo thực tế**: Chuẩn bị (`--prepare-only`) **24.83 s** (RAM đỉnh **122.74 MB**); Xác minh G1–G5 (`--verify-godot-only`) **10.89 s** (RAM đỉnh **69.97 MB**)

---

## 1. Thay đổi mã ở lần sửa 5 & cơ chế bảo toàn tệp theo hợp đồng

Chỉ chỉnh sửa 2 tệp (không đổi thuật toán phục dựng, trọng số ủng, cảnh Godot, Studio, benchmark hay bộ thử Codex):
- [m2_03b_pipeline.py](file:///d:/2.5D-Character-Studio/processing/m2_03b_pipeline.py) (`459ec2d9dfb90f9d`):
  - Viết một hàm liệt kê hợp đồng duy nhất `compute_expected_managed_files(out_dir)` sinh danh sách đường dẫn tương đối hợp lệ (`prepare_files`: **420 tệp**, `verify_files`: **142 tệp** gồm đúng 132 PNG Godot theo ID tư thế/quét/clip/khung rộng/A-B-C/4 pha, 5 báo cáo JSON, 4 bảng ảnh `visuals/` và `m2_03b_tables.md`) từ các ID khóa, `bundle_input_lock.json` và bảng `resources` trong 9 `part_graph.json`.
  - Xóa bỏ hoàn toàn việc gom tệp theo 3 tiền tố thư mục Godot (`godot_g4/`, `godot_fix1_reg/`, `godot_ref_margin/`) trong `finalize_m2_03b_after_godot` và bỏ việc quét tự do `_list_rel_files` khi ghi `managed_prepare_files`.
  - Trong `_detect_unmanaged_files` và `_cleanup_managed_files_only`, luôn đối chiếu trực tiếp với `compute_expected_managed_files(out_dir)` (không tin danh sách trong manifest cũ nếu bị ghi nhầm; kiểm tra an toàn đường dẫn `_is_safe_rel_path`, nếu hợp đồng chưa đầy đủ thì dừng an toàn). Khi gặp tệp ngoài danh sách lúc cache sai, hệ thống dừng an toàn (`exit 1`, `status = "failed_validation"`, `g4_evaluation = None`, gột sạch các đường dẫn ngoài hợp đồng khỏi `managed_*_files` và giữ nguyên 100% đường dẫn + SHA-256 mọi tệp ngoài).
- [test_m2_03b.py](file:///d:/2.5D-Character-Studio/tests/test_m2_03b.py) (`6eb9a0fddff57a45`):
  - Trỏ `ACTIVE_RUN_DIR` sang `runs/m2-03b/20261230-m2-03b-fix5/run_1` và bổ sung `test_g5_cli_fix5_g505_verify_then_resume_and_g506_legacy_inventory` kiểm tra trọn vòng đời G5-05 và G5-06.

---

## 2. Lệnh kiểm định bắt buộc & mã thoát đo thực tế

Tất cả chạy từ gốc dự án với `$env:PYTHONUTF8='1'`, `$env:ANALYSIS_DIR='runs/auto/benchmark/geometry-e4597eea'` và `$run='runs/m2-03b/20261230-m2-03b-fix5/run_1'`:

| STT | Lệnh đã chạy | Mã thoát | Kết quả đo thực tế |
|---|---|---:|---|
| 1 | `.\.venv\Scripts\python.exe scripts/m2_03b_universal_parts.py --out-dir $run --prepare-only` | `0` | 9 đồ thị G1, 9 G3, bundle 69 tệp / 37 mesh, 41/41 tệp bảo vệ (24.83 s) |
| 2 | 4 lượt Godot 4.7.2 GPU (`--check-ui`, `--run-g4-suite`, `--run-fix1-regression`, `--verify-ref-margin`) | `0` / `0` / `0` / `0` | `M2_03B_UI_OK`, `M2_03B_G4_OK`, `M2_03B_FIX1_REG_OK`, `M2_03B_REF_MARGIN_OK 5` |
| 3 | `.\.venv\Scripts\python.exe scripts/m2_03b_universal_parts.py --out-dir $run --verify-godot-only` | `0` | `completed_godot_verified`, 132 ảnh, 420/142 tệp quản lý (10.89 s) |
| 4 | `.\.venv\Scripts\python.exe scripts/m2_03b_universal_parts.py --out-dir $run --prepare-only` (chống ghi đè) | `1` | Từ chối ghi đè thư mục không rỗng (`REFUSE_EXIT=1`) |
| 5 | `.\.venv\Scripts\python.exe -B scripts/accept_m203b_g5.py --source $run` | **`0`** | `verify_then_resume PASS`, `legacy_inventory PASS`, `"passed": true` ([report.json](file:///d:/2.5D-Character-Studio/runs/qa-m203b-4f7x1ssi/report.json)) |
| 6 | `.\.venv\Scripts\python.exe -B -m unittest tests.test_m2_03b -v` | **`0`** | **17/17 OK** trong 291.459 s (0 skip, chạy trên `fix5/run_1`) |
| 7 | `.\.venv\Scripts\python.exe -B -m unittest discover -s tests` | **`0`** | **145/145 OK** trong 451.856 s (toàn kho không hồi quy) |

---

## 3. Bảng kết quả cố định G5-01 đến G5-06 (`M2_03B_G5_V1.md`)

| ID | Phép thử | Mức | Nguồn bằng chứng (đo thực tế) | Kết quả |
|---|---|---|---|---|
| **G5-01** | Run sạch, chạy `verify` và `resume`; đối chiếu ảnh & chỉ số với `fix4` | P1 | `test_g5_cli_fix4_resume_unified_with_verify_drift_loops_and_clean` + `test_workspace_m2_03b_fix5_manifest_g1_g5_and_tables_if_present` + so sánh SHA-256 `fix5` vs `fix4`: **534/534 PNG trùng 100% (`diff=0`)**, `m2_03b_tables.md` trùng 100% (`3acf7b278d549a52`), giữ `completed_godot_verified` | **ĐẠT** |
| **G5-02** | Giả trôi 9 px (`idle` 60 FPS), thiếu vòng lặp (`loops=5`), thiếu `hem_front_sway_+10.png`, mất `stance_1`, PNG hỏng (`b"incomplete"`) | P1 | `test_g5_cli_fix4_resume_unified_with_verify_drift_loops_and_clean` + `test_g5_cli_fix3_resume_demotes_on_missing_pose_bad_trace_and_bad_png` + `test_g5_cli_legacy_faults_stance_fault2_missing_render`: ngay sau `--resume` hạ `prepared_awaiting_godot`, `g4_evaluation=None`, ghi rõ lý do & 5 bước chờ; `--verify-godot-only` trả mã `1` & `failed_validation` | **ĐẠT** |
| **G5-03** | Mesh rỗng (`{}`), sai tham chiếu xương/texture, thiếu đồ thị Object, mask `allowed==gt_H`, sai `seed`/`required_sets` | P1 | `test_g5_cli_fix3_bad_bundle_meshes_empty_and_structural_mesh_checks` + `test_g5_cli_fault_1..4` + `test_g5_resume_rejects_tampered_cache_and_rebuilds_verified`: `verify` trả mã `1` & `failed_validation`; `resume` không tái dùng cache lỗi | **ĐẠT** |
| **G5-04** | Thư mục lạ, manifest thiếu/hỏng/ngoại lai, tệp riêng ở gốc, `notes/custom.txt`, `visuals/manual_notes.txt`, `bundle/custom.txt` | P0 | `test_g5_cli_fix3_foreign_dir_and_unmanaged_marker_preservation` + `test_g5_cli_fix4_nested_unmanaged_markers_preserved_with_broken_mesh`: trả mã `1` (dừng an toàn), `failed_validation`, `g4_evaluation=None`, mọi tệp riêng giữ nguyên đường dẫn & SHA-256 trước/sau | **ĐẠT** |
| **G5-05** | `verify_then_resume` · thêm `godot_g4/review/note.txt`, `godot_fix1_reg/poses_39/artist.txt`, `godot_ref_margin/personal.txt` → `verify` sạch → làm hỏng `meshes.json` → `resume` | P0/P1 | [report.json](file:///d:/2.5D-Character-Studio/runs/qa-m203b-4f7x1ssi/report.json) (`verify_then_resume`: `errors: []`, `claimed: []` ở cả 2 bước, `exit 0` sau verify, `exit 1` & `failed_validation` sau resume, SHA-256 3 tệp khớp tuyệt đối) + `test_g5_cli_fix5_g505_verify_then_resume_and_g506_legacy_inventory` | **ĐẠT** |
| **G5-06** | `legacy_inventory` · manifest cũ ghi nhầm cả 3 tên ghi chú vào `managed_verify_files`, làm hỏng `meshes.json` → `resume` | P0/P1 | [report.json](file:///d:/2.5D-Character-Studio/runs/qa-m203b-4f7x1ssi/report.json) (`legacy_inventory`: `errors: []`, `claimed: []` đã gột sạch khai báo sai, `exit 1`, `failed_validation`, SHA-256 3 tệp giữ nguyên tuyệt đối) + `test_g5_cli_fix5_g505_verify_then_resume_and_g506_legacy_inventory` | **ĐẠT** |

---

## 4. Bảng số liệu nghiệm thu G1–G4 (dán nguyên văn từ `m2_03b_tables.md`)

### Bảng 1 (G1). Xác minh hợp đồng `part_graph.json` v0.1.0, liên kết `repairs`/`checks` & bất biến đổi ID/thứ tự

| Bộ tài sản | Pipeline | Bộ phận / Quan hệ / Repairs / Checks | Trùng chủ / Mất px / Tự gán | Chu trình | Khứ hồi tọa độ | Bất biến chạy lại sau đổi ID | Trạng thái G1 |
|---|---|---:|---:|---:|---:|---|---|
| `front_fix1` | `character` | 19 / 6 / 6 / 2 | 0 / 0 / 0 | 0 | 0.0 px | Mask/RGBA `0/0 px` (2012 px) | **ĐẠT** |
| `real_armor` | `character` | 12 / 1 / 0 / 1 | 0 / 0 / 0 | 0 | 0.0 px | Khứ hồi trường lạ: True | **ĐẠT** |
| `real_cape` | `character` | 7 / 4 / 2 / 2 | 0 / 0 / 0 | 0 | 0.0 px | Khứ hồi trường lạ: True | **ĐẠT** |
| `real_crossed` | `character` | 15 / 4 / 2 / 2 | 0 / 0 / 0 | 0 | 0.0 px | Khứ hồi trường lạ: True | **ĐẠT** |
| `real_front` | `character` | 9 / 1 / 2 / 2 | 0 / 0 / 0 | 0 | 0.0 px | Khứ hồi trường lạ: True | **ĐẠT** |
| `real_spear` | `character` | 11 / 2 / 0 / 1 | 0 / 0 / 0 | 0 | 0.0 px | Khứ hồi trường lạ: True | **ĐẠT** |
| `synthetic_creature` | `creature` | 3 / 2 / 1 / 1 | 0 / 0 / 0 | 0 | 0.0 px | Mask/RGBA `0/0 px` (751 px) | **ĐẠT** |
| `synthetic_environment` | `environment` | 3 / 1 / 1 / 1 | 0 / 0 / 0 | 0 | 0.0 px | Mask/RGBA `0/0 px` (1681 px) | **ĐẠT** |
| `synthetic_object` | `object` | 2 / 2 / 1 / 1 | 0 / 0 / 0 | 0 | 0.0 px | Mask/RGBA `0/0 px` (1221 px) | **ĐẠT** |

### Bảng 2 (G3). Phục dựng che giả với vùng che độc lập có khoảng dư thực (`H ^ allowed > 0`, chống rò đáp án)

| Ca thử (Tài sản · Bộ phận · Kiểu) | Mẫu số `|H|` | Khoảng dư `|H^allow|` | Thiếu A → B | Giảm thiếu | Bù thừa `|P\H|/|H|` | IoU (B) | RGB giao / Biên 2 px (MAE) | Kết luận |
|---|---:|---:|---|---:|---:|---:|---:|---|
| `cape_arm_interior` | 554 | **481 px** | 554 → **6** | **98.9%** | 1.44% | **0.9751** | 29.134 / 26.686 | **ĐẠT** |
| `cape_cloak_edge` | 2700 | **1499 px** | 2700 → **132** | **95.1%** | 4.96% | **0.9061** | 21.11 / 18.092 | **ĐẠT** |
| `crossed_hem_interior` | 2191 | **585 px** | 2191 → **24** | **98.9%** | 0.00% | **0.9890** | 15.155 / 15.069 | **ĐẠT** |
| `crossed_right_forearm_edge` | 435 | **673 px** | 435 → **9** | **97.9%** | 2.53% | **0.9552** | 3.896 / 5.756 | **ĐẠT** |
| `front_leg_edge` | 1810 | **1184 px** | 1810 → **0** | **100.0%** | 0.33% | **0.9967** | 4.086 / 9.699 | **ĐẠT** |
| `front_leg_interior` | 1089 | **618 px** | 1089 → **3** | **99.7%** | 0.55% | **0.9918** | 8.465 / 9.462 | **ĐẠT** |
| `synthetic_creature` | 773 | **2736 px** | 773 → **22** | **97.2%** | 0.00% | **0.9715** | 1.607 / 1.873 | **ĐẠT** |
| `synthetic_environment` | 1681 | **2880 px** | 1681 → **0** | **100.0%** | 0.00% | **1.0000** | 0.215 / 0.795 | **ĐẠT** |
| `synthetic_object` | 1221 | **792 px** | 1221 → **0** | **100.0%** | 0.00% | **1.0000** | 0.882 / 1.106 | **ĐẠT** |

### Bảng 3 (G2/G3). Bề mặt thật trên `front` theo từng lớp & chuyển động (A vs B vs C) và dịch thật +14 px trên `armor`/`spear`

| Vùng / Tư thế kiểm tra | Mẫu số vùng lộ khóa trước | Baseline A (fix1) | Ứng viên B (nội lớp mượt) | Ứng viên C (gợi ý MV-05) | Kết luận |
|---|---:|---:|---:|---:|---|
| Ẩn lớp `left_shin_in_boot` (`hide_left_boot`) | `1531 px` | Hở `1531 px` | Hở **`400 px`** (bù `1240 px`, biên `0.885`) | — | Giảm `1131 px` · Đạt |
| Ẩn lớp `left_thigh_under_hem` (`hide_hem_front`) | `5724 px` | Hở `2006 px` | Hở **`10 px`** (bù `5232 px`, biên `1.326`) | Hở **`9 px`** (bù `5971 px`) | Giảm `1996 px` · Đạt |
| Ẩn lớp `right_shin_in_boot` (`hide_right_boot`) | `1418 px` | Hở `1418 px` | Hở **`349 px`** (bù `1226 px`, biên `0.724`) | — | Giảm `1069 px` · Đạt |
| Ẩn lớp `right_thigh_under_hem` (`hide_hem_front`) | `5515 px` | Hở `1605 px` | Hở **`1 px`** (bù `5205 px`, biên `1.26`) | Hở **`1 px`** (bù `6012 px`) | Giảm `1604 px` · Đạt |
| Chuyển động `hem_lift_thigh_expose` (đùi + ống chân theo xương sống) | `13986 px` | Hở `1286 px` | Hở **`10 px`** | Hở **`9 px`** | Không tăng hở (`A→B: -1276 px`) |
| Chuyển động `knee_bend_left` (đùi + ống chân theo xương sống) | `14191 px` | Hở `0 px` | Hở **`0 px`** | Hở **`0 px`** | Không tăng hở (`A→B: +0 px`) |
| Chuyển động `knee_bend_right` (đùi + ống chân theo xương sống) | `14187 px` | Hở `0 px` | Hở **`0 px`** | Hở **`0 px`** | Không tăng hở (`A→B: +0 px`) |
| Chuyển động `stance_load_peak` (đùi + ống chân theo xương sống) | `13967 px` | Hở `450 px` | Hở **`0 px`** | Hở **`0 px`** | Không tăng hở (`A→B: -450 px`) |
| Chuyển động `thigh_abduct_left` (đùi + ống chân theo xương sống) | `14138 px` | Hở `670 px` | Hở **`11 px`** | Hở **`6 px`** | Không tăng hở (`A→B: -659 px`) |
| Chuyển động `thigh_abduct_right` (đùi + ống chân theo xương sống) | `14134 px` | Hở `138 px` | Hở **`0 px`** | Hở **`0 px`** | Không tăng hở (`A→B: -138 px`) |
| **Tổng & khung xấu nhất 6 tư thế chuyển động** | Tổng `84603 px` | Tổng `2544` · Xấu nhất `1286 px` | Tổng **`21`** · Xấu nhất **`11 px`** | Tổng **`15`** · Xấu nhất **`9 px`** | **ĐẠT** (giảm tổng & không tăng khung xấu nhất) |
| Dịch thật `+14 px` trên `armor.arm` (bảo vệ `plate`) | `13775 → 13775 px` (dịch `14052 px`) | Chiều dài `346.7 px` | Chiều dài **`346.7 px`** · Sai chủ/RGBA **`0/0 px`** | — | **ĐẠT** |
| Dịch thật `+14 px` trên `spear.hand` (bảo vệ `weapon`) | `12713 → 12713 px` (dịch `3508 px`) | Chiều dài `835.32 px` | Chiều dài **`835.32 px`** · Sai chủ/RGBA **`0/0 px`** | — | **ĐẠT** |

### Bảng 4 (G4). Đo riêng từng bên Trái/Phải trên đỉnh nhìn thấy (`alpha >= 128`) của cổ ủng & đế/mũi/gót (chuỗi 4 pha)

| Cấu hình & Bên | Đỉnh cổ ủng thật (`alpha>=128`) | Trượt đế / gót / mũi pha bám (`<=1.5`) | Dịch mục tiêu cổ ủng vs đế (`>=4.0`) | Sai số đỉnh cổ ủng thật (`<=2.0`) | Nhấc gót: Mũi trượt (`<=1.5`) / Gót lên (`>=3.0`) | Pha thả neo | Kết quả |
|---|---:|---|---:|---:|---|---:|---|
| **M2-03B Đa vùng · Trái** | **8 đỉnh** | `0.0` / `0.0` / `0.0 px` | **7.517 px** | **0.0 px** | **0.0 px** / **+5.282 px** | Nhấc `34.256 px` | **ĐẠT** |
| **M2-03B Đa vùng · Phải** | **7 đỉnh** | `0.001` / `0.001` / `0.001 px` | **6.674 px** | **0.0 px** | **0.0 px** / **+6.602 px** | Trụ `0.0 px` | **ĐẠT** |
| Ca âm **Ủng cứng · Trái** | 8 đỉnh | `0.0` / `0.0` / `0.0 px` | 7.517 px | **`11.272 px` (> 2.0)** | 0.0 px / +5.282 px | — | **BỊ CHẶN** |
| Ca âm **Ủng cứng · Phải** | 7 đỉnh | `0.001` / `0.001` / `0.001 px` | 6.674 px | **`10.888 px` (> 2.0)** | 0.0 px / +6.602 px | — | **BỊ CHẶN** |

### Bảng 5 (G4). Hồi quy đầy đủ `fix1` (Baseline `fix1` vs Ứng viên `M2-03B`, `680×935` & khung rộng `808×1063`)

| Hạng mục hồi quy (`B_axilla_C_rear_hem`, lọc viền TẮT) | Baseline `fix1` | Ứng viên `M2-03B` | Kết luận |
|---|---:|---:|---|
| Ảnh nghỉ 0° (`rest_0`) A tắt / B bật / C bật vs `fix1` | `0 px` | **`0`** / **`0`** / **`0 px`** | Bảo toàn tuyệt đối |
| 3 clip × 10 vòng × 30/60 fps (trôi · trượt đế · lật/suy biến) | `0.0 px` · `0.0025 px` · `0/0` | **`0.0 px`** · **`0.003 px`** · **`0/0`** | Đạt |
| 2 chuyển tiếp 30/60 fps (`idle_arm`/`idle_weight` max 60 fps · trượt đế) | `2.967` / `2.329 px` · `0.792 px` | **`2.967`** / **`2.329 px`** · **`0.792 px`** | Đạt |
| 39 pose M2-02 (khuỷu / cổ tay / gối · lật/suy biến) | `118 / 187 / 158 px` · `0/0` | **`118 / 187 / 158 px`** · **`0/0`** | Không tăng khe khớp |
| 25 khung Codex (`sym`/`ret`/`clip`/`flip`) & viền đùi | `0/0/0/0` · `1570 px` | **`0/0/0/0`** · **`1570 px`** | Không tăng viền đùi |
| Khung tham chiếu lớn hơn `808×1063` (5 khung) | `0 px` | **`0 px`** (`all_zero = True`) | Đạt |

---

## 5. Bằng chứng hiện vật, đối chiếu `fix5` vs `fix4` & giới hạn còn lại

| Hạng mục | Đường dẫn | SHA-256 (16 ký tự đầu) | Ghi chú |
|---|---|---|---|
| Manifest tổng hợp G1–G5 (`fix5`) | [m2_03b_manifest.json](file:///d:/2.5D-Character-Studio/runs/m2-03b/20261230-m2-03b-fix5/run_1/m2_03b_manifest.json) | `ec0b04d5455c28a7` | 420/142 tệp quản lý theo hợp đồng, 41 tệp bảo vệ |
| Cấu hình khóa trước chạy | [pre_run_locked_config.json](file:///d:/2.5D-Character-Studio/runs/m2-03b/20261230-m2-03b-fix5/run_1/pre_run_locked_config.json) | `ce9ccf95143d5595` | `version = m2_03b_v0.2.4_fix5` |
| Khóa SHA-256 69 tệp đầu vào bundle | [bundle_input_lock.json](file:///d:/2.5D-Character-Studio/runs/m2-03b/20261230-m2-03b-fix5/run_1/bundle_input_lock.json) | `9ead307bf34ea0ea` | 69 tệp, 37 mesh, 22 xương |
| Bảng số liệu tự sinh | [m2_03b_tables.md](file:///d:/2.5D-Character-Studio/runs/m2-03b/20261230-m2-03b-fix5/run_1/m2_03b_tables.md) | `3acf7b278d549a52` | Trùng khớp 100% với `fix4` |
| Báo cáo bộ thử cố định G5 v1 | [report.json](file:///d:/2.5D-Character-Studio/runs/qa-m203b-4f7x1ssi/report.json) | `9e1889b5b23adb31` | `"passed": true`, 0 lỗi P0/P1 |
| Bảng ảnh 1 (G3 che giả độc lập) | [m2_03b_g3_synthetic_and_real_occlusions.png](file:///d:/2.5D-Character-Studio/runs/m2-03b/20261230-m2-03b-fix5/run_1/visuals/m2_03b_g3_synthetic_and_real_occlusions.png) | `8e587af3c964bd39` | Trùng khớp 100% với `fix4` |
| Bảng ảnh 2 (G3/G4 A vs B vs C) | [m2_03b_g4_front_hidden_layers_A_B_C.png](file:///d:/2.5D-Character-Studio/runs/m2-03b/20261230-m2-03b-fix5/run_1/visuals/m2_03b_g4_front_hidden_layers_A_B_C.png) | `5ae9feb5d266eab6` | Trùng khớp 100% với `fix4` |
| Bảng ảnh 3 (G4 4 pha & ca xấu nhất k-1/k/k+1 + Ủng cứng FAIL) | [m2_03b_g4_boot_cuff_3phase_and_rigid_fail.png](file:///d:/2.5D-Character-Studio/runs/m2-03b/20261230-m2-03b-fix5/run_1/visuals/m2_03b_g4_boot_cuff_3phase_and_rigid_fail.png) | `3c4917a5bccfde09` | Trùng khớp 100% với `fix4` |
| Bảng ảnh 4 (G1/G2 dịch +14 px `armor`/`spear`) | [m2_03b_armor_spear_protection.png](file:///d:/2.5D-Character-Studio/runs/m2-03b/20261230-m2-03b-fix5/run_1/visuals/m2_03b_armor_spear_protection.png) | `a1feb6c70b1e5299` | Trùng khớp 100% với `fix4` |

- **Lỗi P0/P1 còn lại**: **0**.
- **Giới hạn đã biết (ngoài phạm vi chặn P0/P1, giữ nguyên theo M2-03B)**:
  - Ba pipeline ngoài Character (`Creature`, `Object`, `Environment`) mới kiểm chứng hợp đồng & thuật toán trên 3 mẫu tổng hợp (chưa thử ảnh thật ngoài Character, chưa mở vào Studio).
  - Trên `front`, vùng nối mặt trong đùi dưới `hem_front` còn đường chuyển sắc nhẹ & viền sáng 1570 px bằng chuẩn `fix1`; `cape_cloak_edge` bù thừa `4.96%` (dưới ngưỡng khóa `5.0%`).
- **Ranh giới & điểm dừng**: Không chỉnh sửa Studio, `latest.json`, benchmark, các run trước, các thư mục kiểm định Codex hay `scripts/accept_m203b_g5.py`. Chưa mở **M2-03C**, chưa tự commit git. Dừng tại **CHỜ DUYỆT** để Codex nghiệm thu.
