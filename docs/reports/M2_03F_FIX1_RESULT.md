# Báo cáo kết quả M2-03F sửa lần 1 · Xác minh bước Godot (F01)

- **Trạng thái:** **CHỜ DUYỆT**
- **Phiên bản:** `m2_03f_v1.0.1_fix1`
- **Phiếu nhiệm vụ:** [ANTIGRAVITY_TASK.md](file:///d:/2.5D-Character-Studio/ANTIGRAVITY_TASK.md)
- **Đánh giá Codex trước đó:** [M2_03F_CODEX_REVIEW.md](file:///d:/2.5D-Character-Studio/docs/reports/M2_03F_CODEX_REVIEW.md)
- **Đặc tả nghiệm thu:** [M2_03F_ACCEPTANCE.md](file:///d:/2.5D-Character-Studio/docs/architecture/M2_03F_ACCEPTANCE.md)

---

## Liên kết xem trực tiếp GIF và 4 ảnh PNG cận cảnh (`fix1/run_1`)

- **GIF so sánh cạnh nhau (trước / sau sửa):** [comparison.gif](file:///d:/2.5D-Character-Studio/runs/m2-03f/fix1/run_1/comparison.gif)
- **GIF trước sửa:** [before.gif](file:///d:/2.5D-Character-Studio/runs/m2-03f/fix1/run_1/before.gif)
- **GIF sau sửa:** [after.gif](file:///d:/2.5D-Character-Studio/runs/m2-03f/fix1/run_1/after.gif)
- **4 ảnh PNG cận cảnh (trùng khớp tuyệt đối từng byte với `v1/run_1`):**
  - Khung 06 (gập chân trái — `left_shin`): [compare_frame_06.png](file:///d:/2.5D-Character-Studio/runs/m2-03f/fix1/run_1/compare_frame_06.png)
  - Khung 18 (gập chân phải — `right_shin`): [compare_frame_18.png](file:///d:/2.5D-Character-Studio/runs/m2-03f/fix1/run_1/compare_frame_18.png)
  - Khung 30 (xoay tà trước — `hem_front`): [compare_frame_30.png](file:///d:/2.5D-Character-Studio/runs/m2-03f/fix1/run_1/compare_frame_30.png)
  - Khung 42 (xoay tà sau — `rear_hem`): [compare_frame_42.png](file:///d:/2.5D-Character-Studio/runs/m2-03f/fix1/run_1/compare_frame_42.png)

**Bằng chứng F01 mới:**
- Log bộ kiểm bước Codex: [accept_m203f_steps.log](file:///d:/2.5D-Character-Studio/runs/m2-03f/fix1/accept_m203f_steps.log)
- Bảng kiểm chứng toàn bộ 10 lượt trace Godot (`run_1` / `run_2` giống hệt từng byte): [trace_verification.json (run_1)](file:///d:/2.5D-Character-Studio/runs/m2-03f/fix1/run_1/trace_verification.json) · [trace_verification.json (run_2)](file:///d:/2.5D-Character-Studio/runs/m2-03f/fix1/run_2/trace_verification.json)
- Manifest hai lượt chạy độc lập: [m2_03f_manifest.json (run_1)](file:///d:/2.5D-Character-Studio/runs/m2-03f/fix1/run_1/m2_03f_manifest.json) · [m2_03f_manifest.json (run_2)](file:///d:/2.5D-Character-Studio/runs/m2-03f/fix1/run_2/m2_03f_manifest.json)
- Đối chiếu kết quả và log Godot: [comparison.json (run_1)](file:///d:/2.5D-Character-Studio/runs/m2-03f/fix1/run_1/comparison.json) · [godot_headless.log (run_1)](file:///d:/2.5D-Character-Studio/runs/m2-03f/fix1/run_1/godot_headless.log)

---

## 1. Tóm tắt thay đổi sửa lỗi F01

1. **Xác minh chặt `trace_48.json` ngay sau `_read_json(out_p)`** trong [processing/motion_repair_f.py](file:///d:/2.5D-Character-Studio/processing/motion_repair_f.py):
   - Bổ sung `_expected_f48_mesh_vertex_counts(meshes_doc)` và `validate_f48_godot_trace(trace, meshes_doc, poses_doc, label=...)`.
   - Gọi `validate_f48_godot_trace(...)` **ngay sau** `trace = _read_json(out_p)` bên trong `run_godot_f48_probe(...)` (giữ nguyên giao diện gọi `_read_json`), trước mọi bước tách bước chẵn/lẻ, chấm điểm hay dựng GIF.
   - Áp dụng đồng nhất cho toàn bộ **10 lượt chạy Godot 48 khung**: `clean`, 4 lượt `probe_before:*` (`left_shin`, `right_shin`, `hem_front`, `rear_hem`), 4 lượt `probe_after:*`, và `harmful_candidate`.
   - Kiểm tra đầy đủ theo F01:
     - Đúng 48 khung (`len(frames) == 48`), đúng kiểu nguyên (`int` và không phải `bool`), duy nhất và đúng thứ tự `0..47` (phát hiện bước thiếu, bước trùng, bước đảo thứ tự, kiểu không nguyên).
     - `pose_id` duy nhất và khớp chính xác với `poses_48.json` đã khóa ở từng bước.
     - Đủ tập mesh hiển thị (`34` mesh) và đủ số đỉnh từng mesh theo `meshes.json`.
     - Mọi tọa độ đỉnh là cặp `[x, y]` số hữu hạn (`math.isfinite`, từ chối `NaN`/`Inf`/`bool`).
     - `mesh_health` có đủ 4 trường `degenerate`, `flipped`, `unbound`, `double_transform` kiểu số nguyên không âm.
   - Mọi sai lệch đều ném `ValueError` nêu rõ nhãn trace, vị trí/step/pose và nguyên nhân; CLI dừng với mã thoát khác `0` và không ghi `completed_verified`.
2. **Lưu bảng kiểm chứng `trace_verification.json` và tích hợp manifest**:
   - Lưu đầy đủ 10 bản ghi trace trong `<out_dir>/trace_verification.json`, gồm: `label`, `trace_sha256`, `trace_file_sha256`, `meshes_verified_count` (`34`), `mesh_health_summary`, và đủ 48 cặp `(step, pose_id)` theo đúng thứ tự `0..47`.
   - Cập nhật `m2_03f_manifest.json` ghi `f01_all_traces_verified: true`, `f01_trace_verifications_count: 10`, cùng `trace_verification_json` và `trace_verification_json_sha256`.
   - Bổ sung `scripts/accept_m203f_steps.py` vào danh sách tệp được bảo vệ (`40/40` tệp không thay đổi trong quá trình chạy).
3. **Bổ sung 9 kiểm thử đơn vị âm cho F01** trong [tests/test_m2_03f.py](file:///d:/2.5D-Character-Studio/tests/test_m2_03f.py) (`TestM203FTraceStepValidationNegative`):
   - Thiếu bước (`missing_step`), trùng bước (`duplicate_step`), đảo thứ tự bước (`swapped_steps`), bước không phải số nguyên (`non_int_step` / `bool`), sai `pose_id` (`wrong_pose_id`), thiếu mesh (`missing_mesh`), thiếu đỉnh (`missing_vertex`), tọa độ `NaN` (`nan_vertex_coord`), `mesh_health` âm (`negative_mesh_health`).
   - Cập nhật `TestM203FCanonicalRunsAndGifs` xác nhận hai lượt `fix1/run_1` và `fix1/run_2` giống hệt từng byte trên toàn bộ artifact đầu ra và khớp tuyệt đối từng byte với `v1/run_1` về `comparison.json`, 3 GIF và 4 ảnh PNG cận cảnh.
4. **Phạm vi giữ nguyên**: Không thay đổi bộ sửa trọng số/điểm neo, ngưỡng đánh giá, bộ xuất GIF, dữ liệu nguồn, các run cũ (`runs/m2-03f/v1/`), Studio, benchmark, `latest.json` hay bất kỳ bộ thử nào của Codex.

---

## 2. Kết quả chạy lệnh kiểm tra và mã thoát

Toàn bộ lệnh chạy từ gốc dự án `d:\2.5D-Character-Studio` với `$env:PYTHONUTF8='1'`, `$env:ANALYSIS_DIR='runs/auto/benchmark/geometry-e4597eea'`:

| STT | Lệnh thực thi | Mã thoát | Kết quả / Tóm tắt log |
|---:|---|---:|---|
| 1 | `.\.venv\Scripts\python.exe -B -X utf8 scripts/accept_m203f_steps.py` | **`0`** | Từ chối ngay bước trùng ở trace thứ 2 (`left_shin before: replacing step 7 with step 6`): `REJECTED Invalid F48 Godot trace [probe_before:left_shin] at position 7 (expected step=7, pose_id='f48_07_left_leg_bend'): duplicate step 6 (frame pose_id='f48_06_left_leg_bend').` Log: [accept_m203f_steps.log](file:///d:/2.5D-Character-Studio/runs/m2-03f/fix1/accept_m203f_steps.log) |
| 2 | `.\.venv\Scripts\python.exe -B scripts/m2_03f_repair.py --out-dir runs/m2-03f/fix1/run_1` | **`0`** | `m2_03f_v1.0.1_fix1 \| status=completed_verified \| f02_ok=True clean_real_defects=0 \| f03_f04_ok=True harmful_rejected=True e25_reg=True protected_ok=True` (`10/10` trace xác minh sạch) |
| 3 | `.\.venv\Scripts\python.exe -B scripts/m2_03f_repair.py --out-dir runs/m2-03f/fix1/run_2` | **`0`** | `m2_03f_v1.0.1_fix1 \| status=completed_verified \| f02_ok=True clean_real_defects=0 \| f03_f04_ok=True harmful_rejected=True e25_reg=True protected_ok=True` (`10/10` trace xác minh sạch) |
| 4 | `.\.venv\Scripts\python.exe -B scripts/accept_m203f.py --self-test` | **`0`** | `CHECKER_ONLY. No product verdict.` |
| 5 | `.\.venv\Scripts\python.exe -B scripts/accept_m203f.py runs/m2-03f/fix1/run_1` | **`0`** | `F evidence OK. Review Godot provenance, patch scope and visuals separately.` |
| 6 | `.\.venv\Scripts\python.exe -B scripts/accept_m203f.py runs/m2-03f/fix1/run_2` | **`0`** | `F evidence OK. Review Godot provenance, patch scope and visuals separately.` |
| 7 | `.\.venv\Scripts\python.exe -B scripts/accept_m203d.py` | **`0`** | `D02 18/18` |
| 8 | `.\.venv\Scripts\python.exe -B -m unittest tests.test_m2_03d tests.test_m2_03e tests.test_m2_03f -v` | **`0`** | `Ran 23 tests — OK` (9 D + 7 E + 7 F, gồm toàn bộ 9 ca âm F01 mới) |
| 9 | `.\.venv\Scripts\python.exe -B -m unittest discover -s tests` | **`0`** | `Ran 182 tests in 525.990s — OK` |

---

## 3. Đối chiếu với `v1.0.0` sạch và bảng F01–F06

### 3.1. Kết quả đo và sửa trên `fix1/run_1` và `fix1/run_2` (trùng khớp tuyệt đối với `v1.0.0`)

- **Bản sạch `front_fix1` (48 khung Godot):** `0` lỗi thật (`real_rig_defects_detected = 0`), sai số FK lớn nhất toàn 8 vùng kiểm chứng là `0.000148 px` (`right_shin` tại bước 14), `opposite_max_drift_px = 0.0`, `mesh_health = 0/0/0/0` trên toàn bộ 48 khung.
- **4 ca giả lập sửa cục bộ (tối ưu trên bước chẵn, kiểm chứng trên bước lẻ chưa dùng tối ưu):**

| Ca giả lập | Loại lỗi | Sai số trước sửa (chẵn / lẻ, px) | Sai số sau sửa (chẵn / lẻ, px) | Số mục vá | Khôi phục hash gốc |
|---|---|---:|---:|---:|:---:|
| `left_shin` | Chuyển trọng số nửa dưới cẳng chân sang đùi | `114.0511 / 106.5209` | `0.000000 / 0.000000` | `31` trọng số | Đạt |
| `right_shin` | Chuyển trọng số nửa dưới cẳng chân sang đùi | `68.2496 / 63.7433` | `0.000000 / 0.000000` | `95` trọng số | Đạt |
| `hem_front` | Lệch điểm neo trục X tà trước | `5.8497 / 5.4596` | `0.000000 / 0.000000` | `1` điểm neo | Đạt |
| `rear_hem` | Lệch điểm neo trục X tà sau | `5.8498 / 5.4597` | `0.000000 / 0.000000` | `1` điểm neo | Đạt |

- **Ứng viên sửa xấu (`harmful_candidate`):** Tự động từ chối (`candidate_score_px = 4.3873 > baseline 0.0`) và hoàn tác đúng hash SHA-256 gốc (`exact_hash_restored = true`).
- **Hồi quy bộ 25 tư thế E (`f06_e25_regression`):** Đạt (`max_error_px = 7.2365e-05 px`, `12` mesh, `25` tư thế).
- **Bảo toàn tệp nguồn (`protected_integrity`):** `40/40` tệp không thay đổi.

### 3.2. Bảng tiêu chí F01–F06

| Mã | Nội dung | Trạng thái | Ghi chú bằng chứng |
|---|---|---|---|
| **F01** | Xác minh đầy đủ 48 bước duy nhất, đúng thứ tự, đúng `pose_id`, đủ mesh/đỉnh hữu hạn, `mesh_health` ngay sau `_read_json` | **Đạt** | `accept_m203f_steps.py` mã `0`; `trace_verification.json` xác minh `10/10` lượt Godot; 9 test âm F01 đạt |
| **F02** | Đánh giá bản sạch 48 khung không lỗi thật, ủng theo chân, tà xoay độc lập | **Đạt** | `clean_real_defects = 0`, FK max `0.000148 px`, `mesh_health = 0` |
| **F03** | Tự phát hiện & sửa cục bộ 2 cẳng chân + 2 tà, xác nhận trên bước lẻ độc lập | **Đạt** | Cả 4 ca giảm về `0.000000 px`, `non_target_max_error_px = 0.0` |
| **F04** | Tự loại ứng viên sửa xấu, lưu bản vá hoàn tác chính xác | **Đạt** | `rejected_and_rolled_back`, hash khôi phục khớp tuyệt đối |
| **F05** | Xuất đủ 3 GIF (`before`, `after`, `comparison`) và 4 PNG cận cảnh | **Đạt** | Trùng khớp từng byte giữa `fix1/run_1`, `fix1/run_2` và `v1/run_1` |
| **F06** | Bảo toàn dữ liệu, hồi quy E25, D02, toàn bộ bộ test kho | **Đạt** | `40/40` tệp nguyên vẹn, `accept_m203d` `18/18`, `unittest` `182/182 OK` |

---

## 4. Bảng mã băm SHA-256 kiểm chứng và so sánh với `v1.0.0`

| Tệp | SHA-256 | Đối chiếu `v1.0.0` / Codex |
|---|---|---|
| [scripts/accept_m203f_steps.py](file:///d:/2.5D-Character-Studio/scripts/accept_m203f_steps.py) | `1EDCB9C21018770B8C15AF22A80E226B1AD6762A3EE10AF9B5EB013B1560337F` | Khớp nguyên bản Codex v1 |
| [scripts/accept_m203f.py](file:///d:/2.5D-Character-Studio/scripts/accept_m203f.py) | `407809414A0594AD2F85CDE5260306799A662A995AF0A09C27543A4DD630E6B2` | Khớp nguyên bản Codex v1 |
| [scripts/accept_m203d.py](file:///d:/2.5D-Character-Studio/scripts/accept_m203d.py) | `D0B06E378360A61847FBA8C646F837C25191834685FF568462534B8D24C11F6B` | Khớp nguyên bản Codex v1 |
| [processing/motion_repair_f.py](file:///d:/2.5D-Character-Studio/processing/motion_repair_f.py) | `26ABD5D17AA24A4E8C14C406BA061A540E1BEAEBFE9B9B2FFE4ED6A4F9BD3651` | Bản sửa `m2_03f_v1.0.1_fix1` |
| [tests/test_m2_03f.py](file:///d:/2.5D-Character-Studio/tests/test_m2_03f.py) | `B12BE25CD4C4CCCBC29434EFF0C87E8C507D0EB2953DA2CFC16A0BFBF875ECF5` | Bổ sung 9 test âm F01 + kiểm tra `fix1` |
| [runs/m2-03f/fix1/accept_m203f_steps.log](file:///d:/2.5D-Character-Studio/runs/m2-03f/fix1/accept_m203f_steps.log) | `5E0211F1D0278D5217854B89880597FEC3E6ECF5E586042D1B3EA7E0B069A812` | Log xác nhận từ chối bước trùng |
| `trace_verification.json` (`fix1/run_1` == `fix1/run_2`) | `2DB1286DB09AFF4920287DDFA3777193CE8ADF05C24942C88C03DC18D60C2EF1` | Mới (10/10 trace, trùng khớp giữa 2 lượt) |
| `comparison.json` (`fix1/run_1` == `fix1/run_2`) | `1628DF69E9D4FC303C30B2B47B2A23DDFABFA7A2164102B7CADD5F1134338E5F` | **Trùng khớp từng byte với `v1/run_1`** |
| `before.gif` (`fix1/run_1` == `fix1/run_2`) | `FC0B82C51E5449253B42E6779C757E859749A126FCBE7771A8AE62154BF4DCC4` | **Trùng khớp từng byte với `v1/run_1`** |
| `after.gif` (`fix1/run_1` == `fix1/run_2`) | `87E7684EDDB22EF393009F34B80629BF6E17ABB8763A933680F6362CC37C74D0` | **Trùng khớp từng byte với `v1/run_1`** |
| `comparison.gif` (`fix1/run_1` == `fix1/run_2`) | `D18C62D830C74314AD9D18D3E30F7AD3A502B4D0A2E253302AF39FE9C62EFF99` | **Trùng khớp từng byte với `v1/run_1`** |
| `compare_frame_06.png` (`fix1/run_1` == `fix1/run_2`) | `46F1D3D7C8D72B6DE715CC0E42DA2A439146DE7884DD3809DA4733F3A57748A2` | **Trùng khớp từng byte với `v1/run_1`** |
| `compare_frame_18.png` (`fix1/run_1` == `fix1/run_2`) | `F98E94D70150F4E16E62CF45F1E3693DB71FFEAA78FFE50035C06EDA75BF450F` | **Trùng khớp từng byte với `v1/run_1`** |
| `compare_frame_30.png` (`fix1/run_1` == `fix1/run_2`) | `C6FFFD55A541873313F8195D594DDBEA2B3EEBFAA130ADD4921A6803778BA199` | **Trùng khớp từng byte với `v1/run_1`** |
| `compare_frame_42.png` (`fix1/run_1` == `fix1/run_2`) | `70018DF35093D18FA4705C5C9661E389C618863F9AFE695174FEC0D4B5A8007D` | **Trùng khớp từng byte với `v1/run_1`** |
| `runs/m2-03f/fix1/run_1/m2_03f_manifest.json` | `8FFD59C069264BDFAD69010F9E3B8E5CBC061CBD433B1AE2D2B9A3E8AAA5815D` | Đã xác minh (`status=completed_verified`) |
| `runs/m2-03f/fix1/run_2/m2_03f_manifest.json` | `2FE18C24A743C20BF5D788529459C10060F9D76A916DE5481FCE155C3F1BB644` | Đã xác minh (`status=completed_verified`) |

---

## 5. Phạm vi còn lại & trạng thái bàn giao

- **Phạm vi sửa:** Chỉ bổ sung kiểm định F01 trên đầu ra trace Godot trong `processing/motion_repair_f.py` và bổ sung test hồi quy âm/tích hợp trong `tests/test_m2_03f.py`.
- **Lỗi còn lại:** Không có lỗi chặn P0/P1.
- **Trạng thái hiện tại:** **CHỜ DUYỆT** (đã dừng theo đúng quy trình; không tự chuyển sang M2-03G, không commit và không đăng GitHub).
