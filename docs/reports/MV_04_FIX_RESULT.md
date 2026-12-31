# Báo cáo sửa lỗi MV-04 · Kiểm định nguồn tham chiếu

- **Trạng thái:** **`CHỜ DUYỆT`**
- **Ngày hoàn tất:** 2026-12-30
- **Căn cứ:** [docs/reports/MV_04_CODEX_REVIEW.md](file:///d:/2.5D-Character-Studio/docs/reports/MV_04_CODEX_REVIEW.md) và phiếu sửa MV-04 trong [ANTIGRAVITY_TASK.md](file:///d:/2.5D-Character-Studio/ANTIGRAVITY_TASK.md)
- **Phạm vi tuân thủ:** Chỉ sửa kiểm định MV-04 và kiểm thử liên quan; giữ nguyên bản giao cũ ([docs/reports/MV_04_RESULT.md](file:///d:/2.5D-Character-Studio/docs/reports/MV_04_RESULT.md) và [runs/mv-04/20261230-mv04-final/](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-final/)), dữ liệu chuẩn M1, `runs/auto/latest.json`, `runs/m1/latest.json`, Studio, mô hình, pipeline cũ và bằng chứng Codex [runs/review-mv04-b67a41/](file:///d:/2.5D-Character-Studio/runs/review-mv04-b67a41/). Chưa mở MV-05 hoặc M2; không commit hay reset.

---

## 1. Các lỗi chặn nghiệm thu đã sửa dứt điểm

### 1.1. Bỏ toàn bộ cờ & diễn giải gán cứng; tính động nhất quán hai chiều, túi hông và tỷ lệ cục bộ
Trong [processing/mv04_correspondence.py](file:///d:/2.5D-Character-Studio/processing/mv04_correspondence.py):
- **Xóa mọi gán cứng `consistent_within_1_5pct = True`, `asymmetric_pouch_consistent = True` và chuỗi `note_vi` cố định.**
- **Hàm `_eval_view_pair(...)` tính động hoàn toàn** từ tọa độ và độ bất định thực của từng mốc, với ngưỡng tường minh (`1.5% H` cho `front_vs_back` và `left_side_vs_right_side`; `4.5% H` cho các cặp chính diện ↔ góc nghiêng), báo đủ `max_dy_pct`, `combined_uncertainty_pct`, `exceeded_landmarks`, `missing_landmarks`, và 3 trạng thái tách bạch: `"passed"`, `"failed_threshold"`, `"insufficient_evidence"`. Thiếu bất kỳ mốc bắt buộc nào sẽ trả `"insufficient_evidence"` và `consistent_within_threshold = False` (không bao giờ tự cho đạt).
- **Đối chiếu đủ cả hai bên cơ thể:** Tách và kiểm định đồng thời `front_vs_back` (đủ 13 mốc cả trái/phải), `left_side_vs_right_side` (9 mốc), `front_vs_left_side` (9 mốc), `front_vs_right_side` (9 mốc), và `front_vs_sides` tổng hợp cả hai góc nghiêng. Chỉ thay đổi riêng mốc ở `right_side` sẽ lập tức kích hoạt vượt ngưỡng trên `front_vs_right_side`, `left_side_vs_right_side` và `front_vs_sides`.
- **Hàm `_audit_asymmetric_pouch(...)` kiểm chứng động túi hông phải theo cơ thể trên cả 4 góc:** kiểm tra phía trục thân (`front` phải ở `-x`, `back` phải ở `+x`), trạng thái khuất bắt buộc ở `left_side`, hiển thị bắt buộc ở `right_side`, cả mốc `asymmetric_anchors` lẫn hộp `observed_part_boxes["hip_pouch"]`, và sai lệch dọc `front` ↔ `back` (`≤ 2.5% H`).
- **Hàm `_compute_local_proportions(...)` đo 10 tỷ lệ giải phẫu cục bộ liên góc:** độ dài đoạn bắp tay, cẳng tay, cẳng chân hai bên, cổ–đai, đai–chóp tà sau theo `% H`, cộng 2 tỷ số bất biến co giãn `left/right_upper_to_forearm_ratio` (`≤ 0.15`). Dịch vai trái ở `back` xuống `100 px` không chỉ báo lệch chiều cao `7.21% H` mà còn làm `left_upper_arm_pct` lệch `6.56% H` (`> 3.0% H`) và `left_upper_to_forearm_ratio` lệch `0.487` (`> 0.15`).
- **Bảng đối chiếu hai chiều theo bộ phận, bên và bề mặt (`part_side_surface_bidirectional`):** kiểm định cả hai chiều trên từng bộ phận × cặp góc, nối trực tiếp kết quả bất nhất mốc sang cổng tin cậy của `evaluate_correspondence_pair`.

### 1.2. Chặn vùng toàn nền, tọa độ ngoài nguồn, ô bị từ chối/mâu thuẫn/thiếu bằng chứng & tách khung với mask
Trong `build_part_view_matrix(...)` và `evaluate_correspondence_pair(...)` của [processing/mv04_correspondence.py](file:///d:/2.5D-Character-Studio/processing/mv04_correspondence.py):
- **Xóa quy tắc tự nâng độ tin cậy theo tên bộ phận** (`part_id in ("hip_pouch", "left_bracer", "right_bracer", "rear_hem")`).
- **Kiểm tra đồng thời biên nguồn `1344×756` và foreground trong `build_part_view_matrix`:**
  - Nếu `box_in_source_bounds == False` (tọa độ nghịch `< 0` hoặc vượt `source_dims`) hoặc `fg_pixels_in_box == 0` (vùng toàn nền): lập tức đặt `visibility_level = "unclear"`, `confidence = "rejected"`, `evidence_level = "invalid_background_or_oob"`, `parsing_mask_png = None`, và ghi tường minh `rejection_reason` (ví dụ `box_outside_source_bounds;background_only_zero_foreground`).
  - Phân biệt tường minh **khung foreground hợp lệ nhưng thiếu mask phân lớp** (`evidence_level = "box_only_no_parsing_mask"`, `evidence_limitation = "only_foreground_box_no_parsing_mask"`, `confidence = "low"`, không tự nâng theo tên bộ phận) với **khung + mask phân lớp** (`evidence_level = "mask_and_box"`).
- **Cổng chặn cứng trong `evaluate_correspondence_pair` trước mọi quyền tham chiếu:**
  - Chặn tuyệt đối (`allowed_in_trusted = False`, `confidence = "rejected"`, `can_reference_shape/color/pattern = False`) khi: ô đã `confidence == "rejected"`, khuất/chưa rõ, thiếu `evidence_paths` hoặc thiếu `observed_box_960x1600`, `fg_pixels_in_box <= 0`, tọa độ vượt ngoài biên nguồn `source_dims`, hoặc metadata mâu thuẫn (`parsing_mask_png` không khớp `parsing_pixels_in_box`, hoặc `parsing_pixels_in_box > fg_pixels_in_box`).
  - Khi ô chỉ có khung foreground hợp lệ (`box_only_no_parsing_mask`): đặt `allowed_in_trusted = False`, `confidence = "low"`, `can_reference_color = False`, `can_reference_pattern = False`, chỉ cho `can_reference_shape = True` kèm lý do giới hạn `box_only_no_parsing_mask_limit_no_color_or_pattern`.
  - Bảng Markdown tự sinh (`mv04_tables.md`) bổ sung **Bảng 3B** (nhất quán hai chiều, túi hông, tỷ lệ cục bộ), hiển thị mức bằng chứng từng ô ở **Bảng 2**, thêm cột **`Vào tập tin cậy?`** ở **Bảng 4**, và cố định thứ tự duyệt khóa để tái sinh từ JSON trên đĩa khớp từng byte.

---

## 2. Kết quả chạy lại trên 4 góc hợp lệ & ca lỗi Codex (`negative.json`)

Thư mục mới cô lập: [runs/mv-04/20261230-mv04-fix/](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-fix/)
- **Bản 4 góc hợp lệ (`configs/mv04_visual_checkmarks.json`):** [runs/mv-04/20261230-mv04-fix/audit/](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-fix/audit/)
  - `counts_by_visibility`: `full=54, partial=17, occluded=17, unclear=0`
  - `counts_by_evidence_level`: `mask_and_box=71, box_only_no_parsing_mask=0, none_occluded=17, invalid_background_or_oob=0`
  - **Ca hợp lệ vẫn được giữ (không từ chối tất cả):** đúng **1/18** cặp (`rear_hem (mặt lưng)` ← `back · rear_hem`) đạt `allowed_in_trusted = True` (`medium`, cảnh báo `flow_pattern_drift_warning`); `front_vs_back`, `left_side_vs_right_side`, `asymmetric_pouch_audit` đều `ĐẠT`; tỷ lệ cục bộ `torso_neck_to_belt_pct` tự động phát hiện Flow tụt đai ở góc nghiêng (`4.43% H > ≤3.0% H`).
- **Ca kết hợp lỗi Codex ([runs/review-mv04-b67a41/negative.json](file:///d:/2.5D-Character-Studio/runs/review-mv04-b67a41/negative.json)):** [runs/mv-04/20261230-mv04-fix/negative_check/](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-fix/negative_check/)
  - `counts_by_visibility`: `full=53, partial=17, occluded=17, unclear=1`
  - `counts_by_evidence_level`: `mask_and_box=70, box_only_no_parsing_mask=0, none_occluded=17, invalid_background_or_oob=1`
  - Ô `matrix["rear_hem"]["back"]` (`[0, 0, 32, 32]`): `visibility_level = "unclear"`, `confidence = "rejected"`, `fg_pixels_in_box = 0`, `parsing_pixels_in_box = 0`, `box_in_source_bounds = False` (`y = -10.81`), `parsing_mask_png = null`, lý do `box_outside_source_bounds;background_only_zero_foreground`.
  - Cổng tin cậy trả **`0/18`** cặp `allowed_in_trusted = True`; cặp `rear_hem (mặt lưng) ← back · rear_hem` bị từ chối tuyệt đối (`rejected`, `Không / Không / Không`).
  - `front_vs_back`: `consistent_within_1_5pct = False`, `status = "failed_threshold"`, `left_shoulder_dy_pct = 7.21% H`; tỷ lệ cục bộ `left_upper_arm_pct` (`6.56% H > 3.0% H`) và `left_upper_to_forearm_ratio` (`0.487 > 0.15`) đều `KHÔNG ĐẠT`.

### 2.1. Bảng 3B & Bảng 4 tự sinh của bản hợp lệ (`runs/mv-04/20261230-mv04-fix/audit/mv04_tables.md`)

> Nhúng nguyên văn từ [audit/mv04_tables.md](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-fix/audit/mv04_tables.md) (đã kiểm chứng khớp từng byte với `generate_mv04_markdown_tables`).

### Bảng 3B. Kiểm định nhất quán hai chiều, túi hông bất đối xứng & tỷ lệ cục bộ (tính động từ mốc thật)

| Hạng mục kiểm định | Trạng thái | Ngưỡng | Lệch lớn nhất / Độ trải | Mốc vượt ngưỡng / Vi phạm / Thiếu | Diễn giải động |
|---|---|---:|---:|---|---|
| Chính diện ↔ Mặt lưng (`front_vs_back`) | ĐẠT | ≤1.5% H | 1.15% H | Không | front ↔ back: đạt ngưỡng ≤1.5% H trên đủ 13/13 mốc (lệch lớn nhất 1.15% H); túi hông phải nhất quán theo cơ thể. |
| Nghiêng trái ↔ Nghiêng phải (`left_side_vs_right_side`) | ĐẠT | ≤1.5% H | 0.0% H | Không | left_side ↔ right_side: đạt ngưỡng ≤1.5% H trên đủ 9/9 mốc (lệch lớn nhất 0.0% H); túi hông phải nhất quán theo cơ thể. |
| Chính diện ↔ Nghiêng trái (`front_vs_left_side`) | ĐẠT | ≤4.5% H | 3.75% H | Không | front ↔ left_side: đạt ngưỡng ≤4.5% H trên đủ 9/9 mốc (lệch lớn nhất 3.75% H). |
| Chính diện ↔ Nghiêng phải (`front_vs_right_side`) | ĐẠT | ≤4.5% H | 3.75% H | Không | front ↔ right_side: đạt ngưỡng ≤4.5% H trên đủ 9/9 mốc (lệch lớn nhất 3.75% H). |
| Chính diện ↔ Cả hai góc nghiêng (`front_vs_sides`) | ĐẠT | ≤4.5% H | 3.75% H | Không | front ↔ hai góc nghiêng (trái max=3.75% H, phải max=3.75% H): trong giới hạn tư thế/Flow drift ≤4.5% H (đai tụt 3.75%/3.75% H, cổ tay buông 2.88%/2.88% H). |
| Túi hông phải bất đối xứng (`asymmetric_pouch_audit`) | ĐẠT | ≤2.5% H + đúng bên | 0.0% H | Không | Túi hông phải nhất quán theo cơ thể: front (-x=365), back (+x=592 nếu thấy), khuất ở left_side, lộ ở right_side (lệch dọc front/back 0.0% H). |
| Tỷ lệ cục bộ `left_upper_arm_pct` | ĐẠT | ≤3.0% H | 0.15% H | Không | front:14.32%, back:14.27%, left_side:14.17% |
| Tỷ lệ cục bộ `right_upper_arm_pct` | ĐẠT | ≤3.0% H | 0.14% H | Không | front:14.32%, back:14.27%, right_side:14.18% |
| Tỷ lệ cục bộ `left_forearm_pct` | ĐẠT | ≤3.0% H | 0.52% H | Không | front:13.54%, back:13.59%, left_side:14.06% |
| Tỷ lệ cục bộ `right_forearm_pct` | ĐẠT | ≤3.0% H | 0.55% H | Không | front:13.54%, back:13.59%, right_side:14.09% |
| Tỷ lệ cục bộ `torso_neck_to_belt_pct` | **KHÔNG ĐẠT** | ≤3.0% H | 4.43% H | vượt ngưỡng (4.43% H > ≤3.0% H) | front:19.75%, back:20.91%, left_side:24.18%, right_side:24.18% |
| Tỷ lệ cục bộ `belt_to_hem_rear_pct` | ĐẠT | ≤3.5% H | 0.57% H | Không | front:23.22%, back:23.79%, left_side:23.7%, right_side:23.73% |
| Tỷ lệ cục bộ `left_shin_knee_to_boot_pct` | ĐẠT | ≤2.0% H | 0.88% H | Không | front:15.42%, back:15.28%, left_side:14.54% |
| Tỷ lệ cục bộ `right_shin_knee_to_boot_pct` | ĐẠT | ≤2.0% H | 0.88% H | Không | front:15.42%, back:15.28%, right_side:14.54% |
| Tỷ lệ cục bộ `left_upper_to_forearm_ratio` | ĐẠT | ≤0.15 | 0.05 | Không | front:1.058, back:1.05, left_side:1.008 |
| Tỷ lệ cục bộ `right_upper_to_forearm_ratio` | ĐẠT | ≤0.15 | 0.052 | Không | front:1.058, back:1.05, right_side:1.006 |

### Bảng 4. Kiểm định tự động cặp đối chiếu liên góc (bản hợp lệ)

| Bộ phận đích (`bề mặt`) | Nguồn (`góc` · `bộ phận`) | Cùng bộ phận | Cùng bề mặt | Vào tập tin cậy? | Tin cậy | Hình dáng / Màu / Họa tiết | Lý do / Trạng thái |
|---|---|---|---|---|---|---|---|
| `torso` (mặt trước) | `left_side` · `torso` | Có | **KHÁC** | Không | `low` | Có / Không / Không | lateral_surface_partial_overlap_not_same_frontal_plane |
| `torso` (mặt trước) | `right_side` · `torso` | Có | **KHÁC** | Không | `low` | Có / Không / Không | lateral_surface_partial_overlap_not_same_frontal_plane |
| `torso` (mặt trước) | `back` · `torso` | Có | **KHÁC** | Không | `rejected` | Có / Không / Không | different_surface_cannot_infer_front_from_back |
| `rear_hem` (mặt lót trong) | `back` · `rear_hem` | Có | **KHÁC** | Không | `rejected` | Có / Không / Không | different_surface_cannot_infer_front_from_back |
| `rear_hem` (mặt lưng) | `back` · `rear_hem` | Có | Có | **CÓ** | `medium` | Có / Có / Không | flow_pattern_drift_warning |
| `rear_hem` (mặt lót trong) | `left_side` · `rear_hem` | Có | **KHÁC** | Không | `low` | Có / Không / Không | lateral_surface_partial_overlap_not_same_frontal_plane |
| `rear_hem` (mặt lót trong) | `right_side` · `rear_hem` | Có | **KHÁC** | Không | `low` | Có / Không / Không | lateral_surface_partial_overlap_not_same_frontal_plane |
| `left_upper_arm` (mặt trước) | `left_side` · `left_upper_arm` | Có | **KHÁC** | Không | `medium` | Có / Có / Không | lateral_surface_partial_overlap_not_same_frontal_plane |
| `left_upper_arm` (mặt trước) | `right_side` · `left_upper_arm` | Có | **KHÁC** | Không | `rejected` | Không / Không / Không | source_part_occluded |
| `right_upper_arm` (mặt trước) | `right_side` · `right_upper_arm` | Có | **KHÁC** | Không | `medium` | Có / Có / Không | lateral_surface_partial_overlap_not_same_frontal_plane |
| `right_upper_arm` (mặt trước) | `left_side` · `right_upper_arm` | Có | **KHÁC** | Không | `rejected` | Không / Không / Không | source_part_occluded |
| `hip_pouch` (mặt trước) | `right_side` · `hip_pouch` | Có | **KHÁC** | Không | `medium` | Có / Không / Không | lateral_surface_partial_overlap_not_same_frontal_plane |
| `hip_pouch` (mặt trước) | `left_side` · `hip_pouch` | Có | **KHÁC** | Không | `rejected` | Không / Không / Không | source_part_occluded |
| `left_bracer` (mặt trước) | `left_side` · `left_bracer` | Có | **KHÁC** | Không | `medium` | Có / Không / Không | lateral_surface_partial_overlap_not_same_frontal_plane |
| `right_bracer` (mặt trước) | `right_side` · `right_bracer` | Có | **KHÁC** | Không | `medium` | Có / Không / Không | lateral_surface_partial_overlap_not_same_frontal_plane |
| `left_boot` (mặt trước) | `left_side` · `left_boot` | Có | **KHÁC** | Không | `medium` | Có / Có / Không | lateral_surface_partial_overlap_not_same_frontal_plane |
| `right_boot` (mặt trước) | `right_side` · `right_boot` | Có | **KHÁC** | Không | `medium` | Có / Có / Không | lateral_surface_partial_overlap_not_same_frontal_plane |
| `hair` (mặt trước) | `back` · `hair` | Có | **KHÁC** | Không | `rejected` | Có / Không / Không | different_surface_cannot_infer_front_from_back |

### 2.2. Trích nguyên văn các hàng thay đổi trên ca lỗi Codex (`negative_check/mv04_tables.md`)

> Trích nguyên văn từ [negative_check/mv04_tables.md](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-fix/negative_check/mv04_tables.md):

- **Bảng 2 (`rear_hem` · `back`):** `Chưa rõ (mặt lưng · rejected · loại (box_outside_source_bounds;background_only_zero_foreground))`
- **Bảng 3B (3 hàng vượt ngưỡng từ lỗi vai trái `+100 px`):**
  - `Chính diện ↔ Mặt lưng (front_vs_back)` | **KHÔNG ĐẠT** | `≤1.5% H` | `7.21% H` | `left_shoulder` | `front ↔ back: KHÔNG ĐẠT — vượt ngưỡng 1.5% H tại left_shoulder=7.21% H.`
  - `Tỷ lệ cục bộ left_upper_arm_pct` | **KHÔNG ĐẠT** | `≤3.0% H` | `6.56% H` | `vượt ngưỡng (6.56% H > ≤3.0% H)` | `front:14.32%, back:7.76%, left_side:14.17%`
  - `Tỷ lệ cục bộ left_upper_to_forearm_ratio` | **KHÔNG ĐẠT** | `≤0.15` | `0.487` | `vượt ngưỡng (0.487 > ≤0.15)` | `front:1.058, back:0.571, left_side:1.008`
- **Bảng 4 (các cặp chịu tác động):**
  - `torso (mặt trước)` ← `back · torso` | `Không` | `rejected` | `Không / Không / Không` | `different_surface_cannot_infer_front_from_back`
  - `rear_hem (mặt lót trong)` ← `back · rear_hem` | `Không` | `rejected` | `Không / Không / Không` | `box_outside_source_bounds;background_only_zero_foreground`
  - `rear_hem (mặt lưng)` ← `back · rear_hem` | `Không` | `rejected` | `Không / Không / Không` | `box_outside_source_bounds;background_only_zero_foreground`

---

## 3. Kiểm thử đơn vị, tình huống biên & hồi quy (`110/110 OK`)

Trong [tests/test_mv04.py](file:///d:/2.5D-Character-Studio/tests/test_mv04.py) đã có **10 kiểm thử** (thêm 4 kiểm thử chuyên sâu phủ toàn bộ từng lỗi độc lập + ca kết hợp CLI `negative.json` + ca hợp lệ):
1. `test_wrong_source_rejected`
2. `test_swapped_views_and_flipped_side_rejected`
3. `test_out_of_bounds_landmarks_rejected`
4. `test_trust_gate_blocks_side_swap_occluded_different_surface_and_conflicts`
5. `test_evidence_gates_block_background_oob_rejected_conflict_and_box_only_no_promotion` (chặn độc lập toàn nền, ngoài biên nguồn, `confidence=rejected`, mất `evidence_paths`, mất khung, metadata mâu thuẫn, chỉ có khung foreground không mask — và xác nhận ca hợp lệ vẫn được chấp nhận)
6. `test_build_part_view_matrix_separates_box_only_background_and_oob_no_name_promotion` (chứng minh không tự nâng `hip_pouch`/`left_bracer` lên `high` khi không có mask phân lớp; tách riêng `box_only_no_parsing_mask`, `background_only_zero_foreground`, `box_outside_source_bounds`)
7. `test_dynamic_consistency_shoulder_shift_missing_pouch_flip_and_right_side_only` (kiểm thử độc lập 4 ca: dịch vai `+100 px`, thiếu mốc, đảo túi hông, chỉ thay đổi `right_side`, cộng ca gốc hợp lệ)
8. `test_view_aware_raw_audit_catches_back_flip_and_side_hallucinations`
9. `test_cli_negative_json_end_to_end_json_and_tables` (chạy CLI thực tế với `runs/review-mv04-b67a41/negative.json`, xác minh cả `mv04_manifest.json`, `part_view_matrix.json`, và `mv04_tables.md`)
10. `test_workspace_mv04_roundtrip_matrix_and_evidence_if_present` (kiểm tra đủ 88 ô, tệp bằng chứng, ca hợp lệ vẫn vào tập tin cậy, và tái sinh `mv04_tables.md` khớp từng byte)

- **Toàn bộ bộ kiểm thử dự án:** `Ran 110 tests in 121.458s — OK` (`exit code 0`, log tại [unittest.log](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-fix/logs/unittest.log)).
- **Kiểm tra `--resume` và chống ghi đè:** `BASE_RESUME=0`, `NEG_RESUME=0`, `REFUSE_EXIT=1` ([run_base_resume.log](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-fix/logs/run_base_resume.log), [run_negative_resume.log](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-fix/logs/run_negative_resume.log), [refuse_overwrite.log](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-fix/logs/refuse_overwrite.log)).

---

## 4. Lệnh tái lập, mã băm SHA-256 & đường dẫn

```powershell
# 1. Chạy lại bản hợp lệ 4 góc vào thư mục mới
.\.venv\Scripts\python.exe scripts\mv04_multiview_correspondence.py --out-dir runs\mv-04\20261230-mv04-fix\audit

# 2. Chạy kiểm định ca lỗi kết hợp Codex qua CLI
.\.venv\Scripts\python.exe scripts\mv04_multiview_correspondence.py --out-dir runs\mv-04\20261230-mv04-fix\negative_check --checkmarks runs\review-mv04-b67a41\negative.json

# 3. Kiểm tra từ chối ghi đè (kỳ vọng mã thoát = 1)
.\.venv\Scripts\python.exe scripts\mv04_multiview_correspondence.py --out-dir runs\mv-04\20261230-mv04-fix\audit

# 4. Chạy toàn bộ bộ kiểm thử tự động (110/110 OK)
$env:ANALYSIS_DIR='runs/auto/benchmark/geometry-e4597eea'
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

| Tệp | SHA-256 |
|---|---|
| [processing/mv04_correspondence.py](file:///d:/2.5D-Character-Studio/processing/mv04_correspondence.py) | `f77b27906105596f91f09c7f95dc060e68ee7dbe9e0f17c96e623b60d9f2d2fb` |
| [tests/test_mv04.py](file:///d:/2.5D-Character-Studio/tests/test_mv04.py) | `126724baf77cb3b4bce68a022384ca645a03a57f0335be26265723a13182ffa5` |
| [runs/mv-04/20261230-mv04-fix/audit/mv04_manifest.json](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-fix/audit/mv04_manifest.json) | `99a1a752fa8d31b5d8d9f6639e1dabb7b1a4315d644835186ff4ba9d920b6922` |
| [runs/mv-04/20261230-mv04-fix/audit/part_view_matrix.json](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-fix/audit/part_view_matrix.json) | `91412d427636583c5409c0d574e522a5c87b3b8943191ba07563e4400056e4ef` |
| [runs/mv-04/20261230-mv04-fix/audit/mv04_tables.md](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-fix/audit/mv04_tables.md) | `3ee58a620d61d037830fc94519fe40644ce725cda3445049a02f58960a96f372` |
| [runs/mv-04/20261230-mv04-fix/negative_check/mv04_manifest.json](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-fix/negative_check/mv04_manifest.json) | `f00e4a1c97919a6830a3afa83696b4664b609912adfde2643cc155d279e5ec5c` |
| [runs/mv-04/20261230-mv04-fix/negative_check/part_view_matrix.json](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-fix/negative_check/part_view_matrix.json) | `4c796c24f04029c20333b47d6492525f31a1ae0e070ef72d47a6e3b70e9d17da` |
| [runs/mv-04/20261230-mv04-fix/negative_check/mv04_tables.md](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-fix/negative_check/mv04_tables.md) | `9df4cd72753c986927a4461e95e143883947639a25fc1c21bafc50b6b82f26e7` |
| [runs/mv-04/20261230-mv04-final/audit/mv04_manifest.json](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-final/audit/mv04_manifest.json) *(bản cũ giữ nguyên)* | `90f0b02567e347ecb85bdab433b7aea5fd3676f021fcaca017b5ae69d0e47a3a` |
| [runs/review-mv04-b67a41/negative.json](file:///d:/2.5D-Character-Studio/runs/review-mv04-b67a41/negative.json) *(bằng chứng Codex giữ nguyên)* | `5874b63f29c0b67032a3a9745a94b3dc3f2a23f0a6a3f5041a96ce8f2eede023` |

- **Toàn vẹn dữ liệu bảo vệ:** `11/11` tệp gốc & con trỏ `latest` (`runs/auto/latest.json = "benchmark"`, `runs/m1/latest.json = "20261229-175700-78967"`) trùng khớp SHA-256 trước và sau (`all_protected_files_unchanged = true`).
- **Nhật ký đầy đủ:** [run_base.log](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-fix/logs/run_base.log), [run_negative.log](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-fix/logs/run_negative.log), [run_base_resume.log](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-fix/logs/run_base_resume.log), [run_negative_resume.log](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-fix/logs/run_negative_resume.log), [refuse_overwrite.log](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-fix/logs/refuse_overwrite.log), [unittest.log](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-fix/logs/unittest.log).

---

## 5. Đề xuất bước tiếp theo

- Dừng tại trạng thái **`CHỜ DUYỆT`** để Codex nghiệm thu lại bản sửa MV-04 trước khi mở MV-05.
