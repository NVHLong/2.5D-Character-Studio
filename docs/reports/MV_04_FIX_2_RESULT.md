# Báo cáo sửa lỗi MV-04 lần 2 · Kiểm định nguồn tham chiếu

- **Trạng thái:** **`CHỜ DUYỆT`**
- **Ngày hoàn tất:** 2026-12-30
- **Căn cứ:** [docs/reports/MV_04_CODEX_REVIEW_2.md](file:///d:/2.5D-Character-Studio/docs/reports/MV_04_CODEX_REVIEW_2.md) và phiếu sửa lần 2 trong [ANTIGRAVITY_TASK.md](file:///d:/2.5D-Character-Studio/ANTIGRAVITY_TASK.md)
- **Phạm vi tuân thủ:** Chỉ sửa kiểm định MV-04, CLI và kiểm thử MV-04; giữ nguyên hai sửa đổi đã đạt ở lần 1, giữ nguyên các bản giao cũ ([docs/reports/MV_04_RESULT.md](file:///d:/2.5D-Character-Studio/docs/reports/MV_04_RESULT.md), [docs/reports/MV_04_FIX_RESULT.md](file:///d:/2.5D-Character-Studio/docs/reports/MV_04_FIX_RESULT.md), `runs/mv-04/20261230-mv04-final/`, `runs/mv-04/20261230-mv04-fix/`), dữ liệu chuẩn M1, `runs/auto/latest.json`, `runs/m1/latest.json` và thư mục bằng chứng Codex (`runs/review-mv04-b67a41/`, `runs/review-mv04-fix-56ac21/`). Chưa mở MV-05 hoặc M2; không commit hay reset.

---

## 1. Các lỗi đã sửa dứt điểm ở lần 2

### 1.1. Fail-closed khi thiếu khóa bằng chứng trong `evaluate_correspondence_pair`
Trong [processing/mv04_correspondence.py](file:///d:/2.5D-Character-Studio/processing/mv04_correspondence.py):
- Định nghĩa danh sách bắt buộc `REQUIRED_OBSERVED_EVIDENCE_KEYS` cho mọi ô quan sát (không khuất): `observed_box_960x1600`, `observed_box_source_1344x756`, `box_in_source_bounds`, `fg_pixels_in_box`, `parsing_pixels_in_box`, `parsing_mask_png`, `evidence_level`, `evidence_paths`.
- **Từ chối ngay lập tức (`allowed_in_trusted = False`, `confidence = "rejected"`, `can_reference_shape = False`, `can_reference_color = False`, `can_reference_pattern = False`)** nếu thiếu bất kỳ khóa bắt buộc nào (kể cả xóa hẳn `evidence_paths` hay chỉ truyền 5 nhãn `view_id`, `part_id`, `body_side`, `visibility_level`, `visible_surface`) hoặc giá trị rỗng/sai kiểu.
- **Bỏ hoàn toàn giả định `has_parsing_mask = True`:** chỉ công nhận có mask khi `evidence_level == "mask_and_box"` và `parsing_mask_png` khác rỗng và `parsing_pixels_in_box > 0`.
- **Giữ nguyên giới hạn cũ cho ô chỉ có khung hợp lệ (`box_only_no_parsing_mask`):** khi ô có ĐỦ tất cả khóa bằng chứng bắt buộc (`fg_pixels_in_box > 0`, `box_in_source_bounds == True`, `evidence_paths` khác rỗng, `parsing_mask_png is None`, `parsing_pixels_in_box == 0`, `spatial_audit` hợp lệ), vẫn chỉ trả `confidence = "low"`, `allowed_in_trusted = False`, `can_reference_shape = True`, `can_reference_color = False`, `can_reference_pattern = False` với lý do `box_only_no_parsing_mask_limit_no_color_or_pattern`.

### 1.2. Đối chiếu vị trí khung & mask với mốc giải phẫu và lớp tách biệt (không gán cứng tọa độ)
Trong `build_part_view_matrix(...)` và `_audit_cell_spatial_alignment(...)` của [processing/mv04_correspondence.py](file:///d:/2.5D-Character-Studio/processing/mv04_correspondence.py):
- **Kiểm định 2 pha hoàn toàn theo mốc tương đối của từng góc nhìn** (không hard-code tọa độ pixel):
  1. **Gắn kết mốc neo (`PART_SPATIAL_ANCHORS`):** đo khoảng cách Euclid từ mốc quan sát được của chính bộ phận tới khung `obs_box` theo `% chiều cao thân` (dung sai `max(3.5% H, 2.5 × uncertainty_px)`).
  2. **Thứ tự dọc giải phẫu tương đối** trên cả tâm khung lẫn trọng tâm mask (`mask_centroid_xy`) so với `neck_collar`, `belt_center`, `knee`, `boot_cuff`, `wrist` (ví dụ `rear_hem`/`hem` phải nằm dưới `belt_center`, `torso` nằm giữa `neck_collar`–`belt_center`, `boot` nằm dưới `boot_cuff`).
  3. **Kiểm tra nuốt mask bởi lớp tách biệt giải phẫu (`_disjoint_parts_for`):** phát hiện khi `≥ 50%` pixel mask (hoặc `≥ 70%` foreground với ô chỉ khung) của một bộ phận rơi vào lớp thuộc vùng tách biệt đã định vị hợp lệ (ví dụ `rear_hem` bị `torso` nuốt `100.0%`), trong khi **không chặn các vùng trùng hợp lệ** (`left_bracer` ⊂ `left_forearm`, `right_bracer` ⊂ `right_forearm`, `rear_hem` ∩ `hem`, `hip_pouch` ∩ `belt`/`hem`, cánh tay ∩ thân/tà ở góc nghiêng `left_side`/`right_side`).
- Khi phát hiện sai vùng (`not spatial_audit["consistent"]`): đặt `visibility_level = "unclear"`, `confidence = "rejected"`, `evidence_level = "invalid_spatial_mismatch"`, không xuất `parsing_mask_png`, ghi nguyên nhân chi tiết vào `rejection_reason` và `spatial_audit`, và chặn cả hình dáng lẫn màu trong `evaluate_correspondence_pair` cũng như trên `mv04_tables.md`.

### 1.3. Đồng bộ UTF-8 giữa tiến trình cha và tiến trình con trên Windows
- **Nguyên nhân gây lỗi `109/110` khi chạy `-B -X utf8` không có `PYTHONUTF8=1`:** cờ `-X utf8` chỉ áp dụng cho tiến trình Python cha (khiến `subprocess.run(..., text=True)` đọc pipe theo UTF-8), nhưng KHÔNG kế thừa xuống tiến trình con. Trên Windows, tiến trình con mở `stdout`/`stderr` theo mã `cp1252`, gây `UnicodeEncodeError` khi in tiếng Việt (`Hoàn tất`, `Ma trận`) hoặc xuất byte không phải UTF-8 vào `stderr`.
- **Cách sửa đồng bộ cả 2 phía:**
  - Trong [scripts/mv04_multiview_correspondence.py](file:///d:/2.5D-Character-Studio/scripts/mv04_multiview_correspondence.py): gọi `_configure_utf8_stdio()` ngay đầu `main()` để `reconfigure(encoding="utf-8", errors="replace")` cho cả `sys.stdout` và `sys.stderr`.
  - Trong [tests/test_mv04.py](file:///d:/2.5D-Character-Studio/tests/test_mv04.py): hàm `_run_mv04_cli(...)` đọc pipe với `encoding="utf-8", errors="replace"` và giữ nguyên đầy đủ `stdout` + `stderr` để chẩn đoán; đồng thời chủ động kiểm thử cả ca gỡ `PYTHONUTF8` khỏi môi trường con (`strip_pythonutf8=True`) lẫn ca đặt `PYTHONUTF8=1`.

---

## 2. Kết quả chạy độc lập trên 3 bộ đầu vào (`runs/mv-04/20261230-mv04-fix2/`)

| Lượt chạy | Đầu vào | Phân bố `visibility` (88 ô) | Phân bố `evidence_level` | Cặp vào tập tin cậy (`allowed_in_trusted`) | Ghi chú kiểm định |
|---|---|---|---|---:|---|
| **Bản 4 góc gốc** ([audit/](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-fix2/audit/)) | `configs/mv04_visual_checkmarks.json` | `full=54, partial=17, occluded=17, unclear=0` | `mask_and_box=71, none_occluded=17, invalid=0` | **1 / 18** (`rear_hem` mặt lưng ← `back · rear_hem`) | Giữ nguyên ca hợp lệ; `71/71` ô đạt `spatial_audit`; mặt lót `rear_hem` vẫn bị chặn lấy màu/họa tiết; `mv04_tables.md` trùng SHA-256 lần 1. |
| **Ca lỗi lần 1** ([negative_check/](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-fix2/negative_check/)) | `runs/review-mv04-b67a41/negative.json` | `full=53, partial=17, occluded=17, unclear=1` | `mask_and_box=70, none_occluded=17, invalid_background_or_oob=1` | **0 / 18** | Giữ nguyên kết quả lần 1 (`front_vs_back` vượt ngưỡng `7.21% H`, `back.rear_hem` bị loại do `box_outside_source_bounds;background_only_zero_foreground`). |
| **Ca sai vùng lần 2** ([wrong_region_check/](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-fix2/wrong_region_check/)) | `runs/review-mv04-fix-56ac21/wrong_region.json` | `full=53, partial=17, occluded=17, unclear=1` | `mask_and_box=70, none_occluded=17, invalid_spatial_mismatch=1` | **0 / 18** | `back.rear_hem` (`[430,400,530,500]`) bị từ chối cả hình dáng lẫn màu (`rejected`, `Không / Không / Không`). |

### Trích nguyên văn kết quả ca sai vùng (`wrong_region_check/mv04_tables.md`)

> Trích nguyên văn từ [wrong_region_check/mv04_tables.md](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-fix2/wrong_region_check/mv04_tables.md):

- **Bảng 2 (`rear_hem` · `back`):**
  `Chưa rõ (mặt lưng · rejected · loại (landmark_hem_rear_tip_far_from_box(31.15%H);box_above_belt_landmark;mask_absorbed_by_disjoint_part:torso(100.0%)))`
- **Bảng 4 (hai truy vấn dùng nguồn `back · rear_hem`):**
  - `| rear_hem (mặt lót trong) | back · rear_hem | Có | **KHÁC** | Không | rejected | Không / Không / Không | landmark_hem_rear_tip_far_from_box(31.15%H);box_above_belt_landmark;mask_absorbed_by_disjoint_part:torso(100.0%) |`
  - `| rear_hem (mặt lưng) | back · rear_hem | Có | **KHÁC** | Không | rejected | Không / Không / Không | landmark_hem_rear_tip_far_from_box(31.15%H);box_above_belt_landmark;mask_absorbed_by_disjoint_part:torso(100.0%) |`

---

## 3. Kết quả kiểm thử tự động trên cả hai chế độ UTF-8

Trong [tests/test_mv04.py](file:///d:/2.5D-Character-Studio/tests/test_mv04.py) đã có **11 kiểm thử** phủ đầy đủ:
- Xóa hẳn khóa `evidence_paths`, chỉ truyền 5 nhãn cơ bản, xóa từng khóa bắt buộc (`parsing_mask_png`, `parsing_pixels_in_box`, `observed_box_960x1600`, `fg_pixels_in_box`, `evidence_level`) → đều bị từ chối tuyệt đối (`allowed_in_trusted=False, shape=False, color=False`).
- Ô chỉ có khung foreground hợp lệ đủ khóa nhưng thiếu mask (`box_only_no_parsing_mask`) → giữ giới hạn chỉ tham khảo hình dáng (`shape=True, color=False, pattern=False, confidence="low"`).
- Ca CLI sai vùng `runs/review-mv04-fix-56ac21/wrong_region.json` → kiểm tra cả `part_view_matrix.json`, `mv04_manifest.json` và `mv04_tables.md`.
- Ca dịch khung khác trong `test_build_part_view_matrix_spatial_alignment_disjoint_overlap_and_valid_overlaps`: dịch `back.left_boot` lên `torso`, dịch ngang `left_side.rear_hem` ra xa `hem_rear_tip` → đều bị loại; đồng thời giữ đúng các cặp chồng hợp lệ (`left_bracer` ⊂ `left_forearm`, `rear_hem` ∩ `hem`) và phân biệt `back_surface` với `inner_underside_surface`.
- Ca CLI `negative.json` chạy với `strip_pythonutf8=True` (không có `PYTHONUTF8=1` ở tiến trình con) và ca 4 góc gốc.

**Kết quả thực thi:**
1. Toàn bộ `unittest` khi tiến trình cha **chỉ bật `-B -X utf8` (gỡ `PYTHONUTF8` & `PYTHONIOENCODING`):** **`Ran 111 tests in 143.006s — OK`** (`XUTF8_EXIT=0`, log tại [unittest_xutf8_only.log](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-fix2/logs/unittest_xutf8_only.log)).
2. Bộ `tests.test_mv04` khi đặt **`PYTHONUTF8=1`:** **`Ran 11 tests in 44.903s — OK`** (`PYUTF8_EXIT=0`, log tại [unittest_mv04_pythonutf8.log](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-fix2/logs/unittest_mv04_pythonutf8.log)).
3. Kiểm tra chống ghi đè trên `runs/mv-04/20261230-mv04-fix2/audit`: **`REFUSE_EXIT=1`** ([refuse_overwrite.log](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-fix2/logs/refuse_overwrite.log)).

---

## 4. Lệnh tái lập, mã băm SHA-256 & xác nhận toàn vẹn

```powershell
# 1. Chạy lại 4 góc gốc, ca lỗi lần 1 và ca sai vùng lần 2 vào thư mục mới
.\.venv\Scripts\python.exe -B -X utf8 scripts\mv04_multiview_correspondence.py --out-dir runs\mv-04\20261230-mv04-fix2\audit
.\.venv\Scripts\python.exe -B -X utf8 scripts\mv04_multiview_correspondence.py --out-dir runs\mv-04\20261230-mv04-fix2\negative_check --checkmarks runs\review-mv04-b67a41\negative.json
.\.venv\Scripts\python.exe -B -X utf8 scripts\mv04_multiview_correspondence.py --out-dir runs\mv-04\20261230-mv04-fix2\wrong_region_check --checkmarks runs\review-mv04-fix-56ac21\wrong_region.json

# 2. Chạy toàn bộ unittest khi CHỈ bật -B -X utf8 (không đặt PYTHONUTF8)
Remove-Item Env:PYTHONUTF8 -ErrorAction SilentlyContinue
$env:ANALYSIS_DIR='runs/auto/benchmark/geometry-e4597eea'
.\.venv\Scripts\python.exe -B -X utf8 -m unittest discover -s tests -v

# 3. Chạy lại riêng MV-04 khi đặt PYTHONUTF8=1
$env:PYTHONUTF8='1'
.\.venv\Scripts\python.exe -B -m unittest tests.test_mv04 -v
```

| Tệp | SHA-256 |
|---|---|
| [processing/mv04_correspondence.py](file:///d:/2.5D-Character-Studio/processing/mv04_correspondence.py) | `e40e384cf3b5082a20d4dc9c6cdb4090d5806b676db04e7905ec882b6fac01c6` |
| [scripts/mv04_multiview_correspondence.py](file:///d:/2.5D-Character-Studio/scripts/mv04_multiview_correspondence.py) | `bf5c6759dfaab2b644c588d9e68ed21191cc0e643490ea1157cc2e84a377401d` |
| [tests/test_mv04.py](file:///d:/2.5D-Character-Studio/tests/test_mv04.py) | `e769696ccfed2dafd11ce2f577758ac098cb22b495602b7b7719addcb274097d` |
| [runs/mv-04/20261230-mv04-fix2/audit/mv04_manifest.json](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-fix2/audit/mv04_manifest.json) | `55ccabbb8fb8c747ef2442c2415e26923134296478980c2a5cc7bd857bff3c98` |
| [runs/mv-04/20261230-mv04-fix2/audit/part_view_matrix.json](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-fix2/audit/part_view_matrix.json) | `7b080206ef28bafdb9d5b2185c703aa79af27da1aa3b68bff7ac55ea0f8787e4` |
| [runs/mv-04/20261230-mv04-fix2/audit/mv04_tables.md](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-fix2/audit/mv04_tables.md) | `3ee58a620d61d037830fc94519fe40644ce725cda3445049a02f58960a96f372` |
| [runs/mv-04/20261230-mv04-fix2/negative_check/mv04_manifest.json](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-fix2/negative_check/mv04_manifest.json) | `b86213c438d23ffdd54b1e2e8250891b24dc12983940a830100443c6a3b92560` |
| [runs/mv-04/20261230-mv04-fix2/negative_check/mv04_tables.md](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-fix2/negative_check/mv04_tables.md) | `9df4cd72753c986927a4461e95e143883947639a25fc1c21bafc50b6b82f26e7` |
| [runs/mv-04/20261230-mv04-fix2/wrong_region_check/mv04_manifest.json](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-fix2/wrong_region_check/mv04_manifest.json) | `6dcfd3345e2c91a479779c2600301b0d1831476b0bb3ec072e7d2ae9eb1e07dd` |
| [runs/mv-04/20261230-mv04-fix2/wrong_region_check/part_view_matrix.json](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-fix2/wrong_region_check/part_view_matrix.json) | `e6d0316523ccdc3db8ce7f88a0ab3a209a5d24866abe15f03f563d2379e38287` |
| [runs/mv-04/20261230-mv04-fix2/wrong_region_check/mv04_tables.md](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-fix2/wrong_region_check/mv04_tables.md) | `c7f4e474d111fded09179a7245cb0d0e61cabd32d56465b1578a8c1f89d446d5` |
| [runs/mv-04/20261230-mv04-final/audit/mv04_manifest.json](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-final/audit/mv04_manifest.json) *(lượt gốc giữ nguyên)* | `90f0b02567e347ecb85bdab433b7aea5fd3676f021fcaca017b5ae69d0e47a3a` |
| [runs/mv-04/20261230-mv04-fix/audit/mv04_manifest.json](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-fix/audit/mv04_manifest.json) *(lượt sửa 1 giữ nguyên)* | `99a1a752fa8d31b5d8d9f6639e1dabb7b1a4315d644835186ff4ba9d920b6922` |
| [runs/review-mv04-b67a41/negative.json](file:///d:/2.5D-Character-Studio/runs/review-mv04-b67a41/negative.json) *(bằng chứng Codex giữ nguyên)* | `5874b63f29c0b67032a3a9745a94b3dc3f2a23f0a6a3f5041a96ce8f2eede023` |
| [runs/review-mv04-fix-56ac21/wrong_region.json](file:///d:/2.5D-Character-Studio/runs/review-mv04-fix-56ac21/wrong_region.json) *(bằng chứng Codex giữ nguyên)* | `c240ba46ee175845c0a550a791c815cdad16834e6924ea16d2dfceb2356f2f0d` |

- **Toàn vẹn dữ liệu bảo vệ:** `11/11` tệp chuẩn & con trỏ `latest` (`runs/auto/latest.json = "benchmark"`, `runs/m1/latest.json = "20261229-175700-78967"`) giữ nguyên SHA-256 trên cả 3 lượt chạy.
- **Nhật ký:** [run_base.log](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-fix2/logs/run_base.log), [run_negative.log](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-fix2/logs/run_negative.log), [run_wrong_region.log](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-fix2/logs/run_wrong_region.log), [refuse_overwrite.log](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-fix2/logs/refuse_overwrite.log), [unittest_xutf8_only.log](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-fix2/logs/unittest_xutf8_only.log), [unittest_mv04_pythonutf8.log](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-fix2/logs/unittest_mv04_pythonutf8.log).

---

## 5. Đề xuất bước tiếp theo

- Dừng tại trạng thái **`CHỜ DUYỆT`** để Codex nghiệm thu lần 2 cho MV-04 trước khi mở MV-05.
