# Báo cáo kết quả M1-05 · Kiểm định tổng thể và đề xuất quyết định chuyển mốc

**Trạng thái:** CHỜ DUYỆT

## Tóm tắt (≤ 15 dòng)

1. Đã khắc phục dứt điểm lỗi chặn nghiệm thu tự động trong `runs/review M1-05 89752561/CODEX_REVIEW.md` và chạy lại kiểm định tổng thể M1 (`M0.5 → M1-04`) trên lượt sạch mới `runs/m1-05/20261230-000223/`, giữ nguyên phản chiếu mặc định, dữ liệu nguồn, các lượt cũ và `latest.json`; chưa mở M1.5 hay M2.
2. Trong `scripts/validate_m1.py`, đã hợp nhất toàn bộ cổng kiểm định cứng vào hàm dùng chung `evaluate_hard_gates()` (gồm cả `dyn0_zero` ở nhánh động `τ=0` và `protected_above_violations`), sinh toàn bộ chuỗi `evidence` và `verdict` từ số liệu thực tế, đồng thời tách rõ `blocker_for_narrow_m2_pilot` với `blocker_for_full_body_rig`.
3. Đã bổ sung kiểm thử tiêm lỗi 1 pixel lần lượt ở nhánh cứng và mềm tại `τ=0`, cùng ca vi phạm riêng `protected_above_violations = 1` (khi `outside = 0`): cả `hard_gates_passed` lẫn `ready_for_controlled_m2_pilot` đều chuyển `false`, `evidence`/`verdict` phản ánh đúng lỗi và CLI trả mã thoát khác 0.
4. Sửa giới hạn trong `scripts/m1_mesh.py` (không đổi biến dạng): chuẩn hóa `--out-dir` tương đối/tuyệt đối/có dấu cách, bỏ `shutil.rmtree`, từ chối ghi đè thư mục cũ (bảo toàn tệp đánh dấu), hỗ trợ `--eval-out-dir` đọc chỉ đọc.
5. Kiểm định lớp gốc xác nhận `front` (`18` lớp, `343` px dư, `15.485` px phục dựng) và `crossed` (`22` lớp nhưng chỉ thử riêng `rear_hem`, `3.774` px dư, `1.236` px phục dựng, thiếu `left_hand`/`right_hand` và 2 cổ tay bị che) đều đạt `0` lỗi rỗng/trùng/chồng lấn/RGBA gốc.
6. Tái lập Godot mới đạt **`444/444` PNG khớp SHA-256 từng byte** với M1-04 (`148` chính + `296` đối chứng trắng/đen) và `M1_MESH_UI_OK` trong `12.33s`; khớp theo từng khớp và hai nửa chu kỳ `+`/`-`, `0` vi phạm lớp trên, vũ khí, thân tĩnh hay ngoài vùng cho phép.
7. Lấy mẫu dày đặc **`241` thời điểm/kịch bản (`2.410` tư thế)**: `0` tam giác lật, `0` suy biến; tách tam giác nhìn thấy vs đệm trong suốt cho thấy khuỷu/cổ tay nhìn thấy chỉ trong `[0.744, 1.232]`, cực trị thực sự nằm ở vùng nách (`tri=79/75`, `0.624/0.628`). Nhánh động ép `τ=0` sai `0 px` cả Cứng lẫn Mềm.
8. Hiệu năng (`n = 54` tư thế động): Godot GDScript (`godot/m1_mesh.gd` giữ nguyên) đạt `pair_render_ms` `p50 = 76.20 ms`, `p95 = 93.21 ms`; đo tách riêng CPU Python cho `load = 90.22 ms`, Cứng `p50 = 31.69 ms`, Mềm `p50 = 44.25 ms`, Cặp `p50 = 72.85 ms` (tỷ lệ `p50` Mềm/Cứng `1.397×`, RAM đỉnh `106.04 MiB`).
9. Toàn bộ bộ kiểm thử dự án (`ANALYSIS_DIR='runs/auto/benchmark/geometry-e4597eea'`) đạt **`76/76` test trong `56.202s` (`OK`)**, đối chiếu `18/18` SHA-256 tệp nguồn nguyên vẹn.
10. **Đề xuất:** Đạt đủ cổng cứng cho thử nghiệm phạm vi hẹp (hoặc chuyển tiếp theo lộ trình người dùng/Codex duyệt); **chưa đủ điều kiện rig toàn thân**. Dừng tại `CHỜ DUYỆT` chờ Codex nghiệm thu.

---

## 0. Khắc phục lỗi chặn nghiệm thu từ Codex (`runs/review M1-05 89752561/CODEX_REVIEW.md`)

- **Hợp nhất nguồn sự thật cổng kiểm định cứng (`evaluate_hard_gates`):** Dùng chung 1 tập cờ (`neutral_and_dyn0`, `protected_and_sentinel`, `dense_geometry`, `repro_layer_and_source`, `fault_detection`) cho bảng `decision_matrix`, cờ `hard_gates_passed`, kết luận `m2_recommendation` (`verdict`, `ready_for_controlled_m2_pilot`, `ready_for_full_body_production_rig`) và điều kiện ném lỗi/trả mã thoát `!= 0` trong `run_audit`/`main`.
- **Khắc phục bỏ sót `dyn0_zero` và `protected_above_violations`:**
  - `neutral_and_dyn0` yêu cầu đồng thời `neutral_rgba_mismatches == 0`, `dyn0_rigid_diff_px == 0` và `dyn0_soft_diff_px == 0`.
  - `protected_and_sentinel` yêu cầu đồng thời `protected_above_violations == 0` và `outside_influence_violations == 0` (đều chặn cả `blocker_for_narrow_m2_pilot` và `blocker_for_full_body_rig`).
- **Sinh mô tả và kết luận từ số liệu thực tế:** Xóa bỏ hoàn toàn các chuỗi cứng `"0 pixel"`, `"0/148"`, `"5/5"` và `verdict` cố định; mọi dòng `evidence` và `verdict` đều dựng trực tiếp từ bộ đếm thực tế.
- **Tách rõ chặn thử nghiệm hẹp với chặn rig toàn thân:** Mỗi hàng của `decision_matrix` ghi rõ cả hai cờ `blocker_for_narrow_m2_pilot` và `blocker_for_full_body_rig`.
- **Kiểm thử hồi quy mới trong [tests/test_m1_validation.py](../../tests/test_m1_validation.py):**
  - `test_dyn0_1px_injection_rigid_and_soft_fails_gates_and_cli`: tiêm `1 px` lần lượt ở `rigid` và `soft` tại `τ=0` (không ghi vào dữ liệu M1-05), xác nhận `hard_gates_passed == False`, `ready_for_controlled_m2_pilot == False`, `status == "CẦN SỬA"`, `evidence` hiển thị `1 px`, `verdict` chứa `"KHÔNG ĐẠT"` và CLI trả mã thoát khác 0.
  - `test_protected_above_only_violation_blocks_pilot_and_cli`: tiêm riêng `protected_above_violations = 1` (khi `outside_influence_violations = 0`), xác nhận chặn cả 2 cờ và CLI trả mã thoát khác 0.

---

## 1. Tái lập an toàn và bảo toàn đầu vào

- **Sửa giới hạn trong [scripts/m1_mesh.py](../../scripts/m1_mesh.py)** (không thay đổi công thức biến dạng, trọng số hay phép đo gốc): chuẩn hóa đường dẫn bằng `.resolve()` + `_display_path()`, bỏ hoàn toàn `shutil.rmtree`, chặn ghi đè thư mục không rỗng (bảo toàn tệp đánh dấu), bổ sung `--eval-out-dir` cho đánh giá lại chỉ đọc.
- **Đối chiếu SHA-256 trước/sau (`18/18` tệp trọng yếu của `m1`, `m1-eval`, `m1-02`, `m1-03`, `m1-04`, `godot/m1*.gd`, `scripts/m1*.py`, `latest.json`):** Khớp 100% (`source_integrity.passed = true`).

---

## 2. Kiểm định lớp, giới hạn dữ liệu M0.5 và tách biệt che giả với ảnh thật

### 2.1. Kiểm định từng lớp ở tư thế gốc (`runs/m1/20261229-175700-78967`)

| Nhân vật | Phạm vi đã thử trong M1 | Canvas | Số lớp | Rỗng / Trùng / Chồng | Sai khác RGBA / Alpha gốc | Alpha bán phần | Vùng dư (`residual.png`) | Phục dựng (`recovered`) | Thiếu nhãn / Cổ tay bị che (M0.5) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| `front` | Đủ 18 lớp (M1 pilot); 6 lớp 2 tay (M1-04) | `349 × 887` | `18` | `0 / 0 / 0` | `0 / 0` | `26.462` | `343` | `15.485` | Không thiếu nhãn; 2 cổ tay đều nhìn thấy (`abstained = []`); `anatomy_verified = false`. |
| `crossed` | **Chỉ thử riêng `rear_hem`**; 21 lớp khác giữ tĩnh | `329 × 887` | `22` | `0 / 0 / 0` | `0 / 0` | `39.735` | `3.774` | `1.236` | **Thiếu `left_hand`, `right_hand`**; M0.5 bỏ phiếu cả `left_wrist`, `right_wrist` (bị che dưới tay khoanh); `anatomy_verified = false`. |

- **Giới hạn dữ liệu cũ:** Chỉ 2 nhân vật `front`, `crossed` qua M1; 3 mẫu M0.5 khác (`armor`, `cape`, `spear`) chưa kiểm chứng qua M1/mesh; cả 5 ảnh thuộc bộ phát triển thuật toán nên chưa đo khả năng khái quát sang ảnh mới.

### 2.2. Tổng hợp riêng kết quả che giả (synthetic) và ảnh thật (real)

- **Phép che giả (chỉ đo nội suy trên vùng nhìn thấy; KHÔNG suy chất lượng vùng khuất thật từ tỷ lệ lấp):**
  - M1-01 (8 ca, `5.709` lượt chung): MAE RGB phản chiếu `28,590` (`76,32%`), Telea `19,327` (`100%`), LaMa `17,428` (`100%`).
  - M1-02 (8 ca, `7.063` vị trí duy nhất): MAE RGB phản chiếu `28,590` (`76,32%`), Telea `19,865` (`100%`), kết hợp `17,409` (`94,43%`).
  - M1-03 (10 ca holdout mới, `5.402` vị trí chung): MAE RGB Telea `21,596` (`100%`, grad `7,476`), phản chiếu `30,117` (`83,75%`, grad `16,646`), `hybrid_m102` và `seam_guarded` cùng `22,708` (`95,84%`, grad `10,165`).
- **Kết quả ảnh thật qua Godot (tách riêng):**
  - Đơn lớp cứng 190 khung (M1/M1-02/M1-03): hở gần biên giữ nguyên `42.470 → 17.321` (`front`) và `1.462 → 789` (`crossed / rear_hem`); `seam_guarded` giảm dải nâu tối 2 vai nhưng giữ nguyên mask/alpha.
  - Chuỗi biến dạng 148 khung (M1-04 & tái lập sạch M1-05): giảm khe hở gần khớp tay trái `526 → 245 px`, tay phải `586 → 267 px`, gốc tà sau `39 → 0 px` và `14 → 0 px`.

---

## 3. Tái lập Godot, hình học 241 mốc, biên chu kỳ và ảnh cận cảnh

- **Tái lập lượt sạch `runs/m1-05/20261230-000223/repro_m1_04/`:** **`444/444` PNG khớp SHA-256 từng byte** với M1-04 (`148` khung chính + `296` khung trắng/đen) + `M1_MESH_UI_OK`; khớp `10/10` kịch bản theo từng khớp và hai nửa chu kỳ `+`/`-`, `0` vi phạm lớp trên (`above`), vũ khí, thân tĩnh hay ngoài mặt nạ trắng/đen độc lập.

| Đối tượng (Tổng / Nhìn thấy / Đệm) | Kịch bản | Lật / Suy biến | Tỷ lệ diện tích **nhìn thấy** `[min, p05, p50, p95, max]` | Tỷ lệ diện tích **đệm/khuất** `[min, max]` | Tam giác nhìn thấy xấu nhất (`id`, tâm `(x,y)`, vùng, `τ`, tỷ lệ) | Trượt neo max | Sai số chiều dài max |
|---|---|---:|---|---|---|---:|---:|
| `front_left_arm` (`330 / 231 / 99`) | `shoulder_only` | `0 / 0` | `[0.624, 0.922, 1.000, 1.072, 1.365]` | `[0.821, 1.195]` | `tri=79`, `(253.3, 256.7)`, nách/vai, `τ=0.25`, `0.624` | `0.198 px` | `0.145 px` (`0.140%`) |
| `front_left_arm` | `elbow_only` | `0 / 0` | `[0.761, 0.983, 1.000, 1.011, 1.201]` | `[0.661, 1.311]` | `tri=129`, `(253.3, 306.7)`, khuỷu, `τ=0.25`, `0.761` | `0.248 px` | `0.073 px` (`0.070%`) |
| `front_left_arm` | `wrist_only` | `0 / 0` | `[0.744, 0.998, 1.000, 1.002, 1.232]` | `[0.627, 1.365]` | `tri=259`, `(303.3, 416.7)`, cổ tay, `τ=0.25`, `0.744` | `0.312 px` | `0.183 px` (`0.262%`) |
| `front_left_arm` | `full_chain` | `0 / 0` | `[0.624, 0.911, 1.000, 1.086, 1.365]` | `[0.763, 1.254]` | `tri=79`, `(253.3, 256.7)`, nách/vai, `τ=0.25`, `0.624` | `0.215 px` | `0.137 px` (`0.170%`) |
| `front_right_arm` (`326 / 239 / 87`) | `shoulder_only` | `0 / 0` | `[0.628, 0.932, 1.000, 1.066, 1.357]` | `[0.755, 1.222]` | `tri=75`, `(113.3, 256.7)`, nách/vai, `τ=0.75`, `0.628` | `0.059 px` | `0.059 px` (`0.056%`) |
| `front_right_arm` | `elbow_only` | `0 / 0` | `[0.752, 0.978, 1.000, 1.020, 1.209]` | `[0.671, 1.268]` | `tri=148`, `(106.7, 313.3)`, khuỷu, `τ=0.75`, `0.752` | `0.137 px` | `0.134 px` (`0.124%`) |
| `front_right_arm` | `wrist_only` | `0 / 0` | `[0.765, 1.000, 1.000, 1.000, 1.186]` | `[0.651, 1.296]` | `tri=258`, `(56.7, 413.3)`, cổ tay, `τ=0.75`, `0.765` | `0.097 px` | `0.023 px` (`0.030%`) |
| `front_right_arm` | `full_chain` | `0 / 0` | `[0.628, 0.920, 1.000, 1.078, 1.357]` | `[0.755, 1.222]` | `tri=75`, `(113.3, 256.7)`, nách/vai, `τ=0.75`, `0.628` | `0.092 px` | `0.129 px` (`0.122%`) |
| `crossed_rear_hem` (`510 / 403 / 107`) | `damped_sway` | `0 / 0` | `[0.958, 0.979, 1.000, 1.016, 1.041]` | `[0.951, 1.036]` | `tri=443`, `(53.3, 676.7)`, gấu dưới, `τ=0.4125`, `0.958` | `0.000 px` | `0.005 px` (`0.002%`) |
| `crossed_rear_hem` | `steady_wave` | `0 / 0` | `[0.957, 0.978, 1.000, 1.019, 1.042]` | `[0.950, 1.036]` | `tri=443`, `(53.3, 676.7)`, gấu dưới, `τ=0.4083`, `0.957` | `0.000 px` | `0.006 px` (`0.002%`) |

- **Biên chu kỳ & nhánh động `τ=0`:** Ép `τ=0` qua nhánh động cho `0 px` sai khác trên cả 3 đối tượng (cả Cứng và Mềm). Kiểm tra 2 phía `τ = ±1/240` và sát 2 đầu khung (`00→01`, `01→02`, `N-2→N-1`, `N-2→01`) xác nhận liên tục êm (riêng `rear_hem` Mềm khởi động êm hơn Cứng ~`4.2×`).
- **Ảnh cận cảnh nền sáng/tối ([closeup_audit_light.png](../../runs/m1-05/20261230-000223/closeup_audit_light.png), [closeup_audit_dark.png](../../runs/m1-05/20261230-000223/closeup_audit_dark.png)):** Mềm nối kín vết khuyết khuỷu/cổ tay và ghim chặt gốc tà sau; các nhược điểm còn lại là co lõm nhẹ nách (`tri=79/75`), răng cưa nearest-neighbor ở cạnh chéo cổ tay/tua rua, viền sáng mảnh trên nền tối và 2–3 chấm `residual.png` tĩnh sót lại khi tay rời vị trí nghỉ.

---

## 4. Hiệu năng, cố tình gây lỗi và kiểm thử hồi quy (`20261230-000223`)

| Phép đo | Số mẫu (`n`) | Thời gian nạp | `p50` | `p95` | Trung bình | Min / Max | RAM đỉnh / Ghi chú |
|---|---:|---:|---:|---:|---:|---:|---|
| Godot GDScript · Cả cặp (khung động) | `54` | — | `76.20 ms` | `93.21 ms` | `73.10 ms` | `41.49 / 97.62 ms` | `wall_total = 12.33s` (4 tiến trình song song). `Godot_*_console.exe` là stub bọc (`~7.0 MiB`), không phải RAM engine con. Không suy tỷ lệ Cứng/Mềm từ `godot/m1_mesh.gd`. |
| Python CPU đo tách riêng · **Cứng** | `54` | `90.22 ms` | `31.69 ms` | `37.49 ms` | `27.60 ms` | `9.05 / 41.74 ms` | `PeakWorkingSetSize` tiến trình Python: `106.04 MiB`. |
| Python CPU đo tách riêng · **Mềm** | `54` | `90.22 ms` | `44.25 ms` | `48.61 ms` | `44.28 ms` | `37.84 / 49.59 ms` | Tỷ lệ `p50` Mềm / Cứng đo thực tế trên Python CPU: **`1.397×`**. |
| Python CPU đo tách riêng · **Cả cặp** | `54` | `90.22 ms` | `72.85 ms` | `83.99 ms` | `71.88 ms` | `53.86 / 85.95 ms` | Tổng `rigid + soft` mỗi tư thế. |

- **Kiểm thử tự động (`ANALYSIS_DIR='runs/auto/benchmark/geometry-e4597eea'`):** **`76/76` test đạt trong `56.202s` (`OK`)** ([unittest_full.log](../../runs/m1-05/20261230-000223/logs/unittest_full.log)).

---

## 5. Bảng quyết định chuyển mốc (ĐẠT / CẦN SỬA / CHƯA KIỂM CHỨNG)

| Tiêu chí kiểm định | Trạng thái | Chặn thử nghiệm hẹp? | Chặn rig toàn thân? | Bằng chứng thực tế (`20261230-000223`) |
|---|---|:---:|:---:|---|
| Khớp RGBA tư thế gốc và nhánh động tại `τ=0` (`0` pixel sai khác) | **ĐẠT** | Không | Không | Tư thế gốc sai `0 px`; nhánh động tại `τ=0` sai `0 px` (Cứng) và `0 px` (Mềm) trên 3 đối tượng. |
| Bảo toàn lớp trên (`above`), vũ khí, thân tĩnh và mặt nạ đối chứng độc lập | **ĐẠT** | Không | Không | Trên `148` khung: vi phạm lớp trên = `0 px`, vi phạm ngoài mặt nạ trắng/đen độc lập = `0 px`. |
| Toàn vẹn hình học lưới (`0` lật, `0` suy biến ở `>= 241` mốc/kịch bản) | **ĐẠT** | Không | Không | Lật = `0`, suy biến = `0` trên `2.410` tư thế dày đặc (`241` mốc/kịch bản). |
| Tái lập Godot từng byte, toàn vẹn lớp gốc & không đổi nguồn / `latest.json` | **ĐẠT** | Không | Không | `444/444` PNG khớp SHA-256 từng byte với M1-04; kiểm định lớp = `ĐẠT`; `18/18` SHA-256 nguồn khớp. |
| Phát hiện lỗi cố tình (1 pixel, 1 neo, 1 tam giác) & bảo vệ ghi đè đường dẫn | **ĐẠT** | Không | Không | Bắt `5/5` ca cố tình gây lỗi (trượt neo tiêm `5.0 px`) + 3 ca tiêm cổng cứng (`dyn0` cứng/mềm, `above`), CLI trả mã khác 0. |
| Biến dạng diện tích cục bộ LBS & răng cưa lấy mẫu gần nhất (tay `front`) | **CẦN SỬA** | Không | Không | Tam giác nhìn thấy tay `front` biến dạng tối đa `37.6%` (vùng nách); răng cưa nhẹ ở cạnh chéo và 2–3 chấm `residual` tĩnh. |
| Hiệu năng kết xuất CPU GDScript cho tương tác thời gian thực | **CẦN SỬA** | Không | Không | `p50 = 76.20 ms/cặp` vượt 16.7 ms (60 FPS); cần tối ưu hoặc dùng GPU Polygon2D/Skeleton2D khi mở rộng nhiều chi. |
| Bộ phận còn lại (chân, ủng, thân, thắt lưng, tà trước) & chuyển động đa chi đồng thời | **CHƯA KIỂM CHỨNG** | Không | **CÓ** | M1-04 mới thử riêng từng tay `front` và tà sau `crossed`, chưa rig/kiểm định toàn thân đồng thời. |
| Tay & bàn tay `crossed` (2 cổ tay bị che khuất) và ảnh ngoài bộ mẫu cũ | **CHƯA KIỂM CHỨNG** | Không | **CÓ** | `crossed` thiếu `left_hand`/`right_hand`, bỏ phiếu 2 cổ tay; `armor`/`cape`/`spear` và ảnh mới chưa qua M1. |
| Độ chân thực giải phẫu vùng khuất thật (`anatomy_verified = false`) | **CHƯA KIỂM CHỨNG** | Không | Không | `confidence = low`; benchmark che giả không chứng minh giải phẫu ẩn, giữ phản chiếu làm mặc định. |

- **Kết luận tự động (`m2_recommendation`):** `ready_for_controlled_m2_pilot = true`, `ready_for_full_body_production_rig = false`, `failed_hard_gates = []`. **Chưa tự mở M1.5 hay M2** — dừng tại `CHỜ DUYỆT` chờ Codex nghiệm thu bản sửa lỗi này và cập nhật phiếu nhiệm vụ mới.

---

## 6. Lệnh tái lập, danh sách tệp thay đổi và liên kết bằng chứng

```powershell
# 1. Chạy kiểm định tổng thể M1-05 vào thư mục mới (không ghi đè lượt cũ)
.\RUN_M1_VALIDATION.bat --out-dir runs\m1-05\recheck_new

# 2. Chạy toàn bộ bộ kiểm thử dự án như M1-00
$env:ANALYSIS_DIR='runs/auto/benchmark/geometry-e4597eea'
& .\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests -v
```

- **Tệp thêm/sửa trong phạm vi M1-05:** [scripts/validate_m1.py](../../scripts/validate_m1.py), [tests/test_m1_validation.py](../../tests/test_m1_validation.py), [RUN_M1_VALIDATION.bat](../../RUN_M1_VALIDATION.bat), [scripts/m1_mesh.py](../../scripts/m1_mesh.py) (sửa giới hạn), [docs/reports/M1_05_RESULT.md](../../docs/reports/M1_05_RESULT.md), và lượt sạch `runs/m1-05/20261230-000223/` (lượt trước `runs/m1-05/20261229-234854/` giữ nguyên không ghi đè).
- **Bằng chứng lượt sạch `runs/m1-05/20261230-000223/`:**
  - JSON: [m1_05_validation.json](../../runs/m1-05/20261230-000223/m1_05_validation.json), [repro_m1_04/m1_04_summary.json](../../runs/m1-05/20261230-000223/repro_m1_04/m1_04_summary.json), [repro_m1_04/renders/main/render_params.json](../../runs/m1-05/20261230-000223/repro_m1_04/renders/main/render_params.json)
  - Ảnh cận cảnh: [closeup_audit_light.png](../../runs/m1-05/20261230-000223/closeup_audit_light.png), [closeup_audit_dark.png](../../runs/m1-05/20261230-000223/closeup_audit_dark.png), [repro_m1_04/comparison_light.png](../../runs/m1-05/20261230-000223/repro_m1_04/comparison_light.png), [repro_m1_04/comparison_dark.png](../../runs/m1-05/20261230-000223/repro_m1_04/comparison_dark.png)
  - Logs: [unittest_full.log](../../runs/m1-05/20261230-000223/logs/unittest_full.log), [godot_check_main.log](../../runs/m1-05/20261230-000223/repro_m1_04/logs/godot_check_main.log), [godot_check_white.log](../../runs/m1-05/20261230-000223/repro_m1_04/logs/godot_check_white.log), [godot_check_black.log](../../runs/m1-05/20261230-000223/repro_m1_04/logs/godot_check_black.log), [godot_check_ui.log](../../runs/m1-05/20261230-000223/repro_m1_04/logs/godot_check_ui.log)


---

## Bổ sung · Sửa lỗi thiếu dữ liệu nghiệm thu trước M1.5 (CHỜ DUYỆT)

### Tóm tắt đợt sửa (lượt sạch `runs/m1-05/20261230-080100/`)

1. Đã tái hiện đúng lỗi thiếu khóa `front_left_arm` bằng ca hồi quy TDD trước khi sửa (`FAILED (failures=4, errors=1)` trên bản cũ của `scripts/validate_m1.py`).
2. Đã chốt tập bắt buộc `REQUIRED_SUBJECTS = ("front_left_arm", "front_right_arm", "crossed_rear_hem")` và `REQUIRED_BRANCHES = ("rigid", "soft")` trong [scripts/validate_m1.py](../../scripts/validate_m1.py) (không bao giờ suy danh sách kỳ vọng từ khóa còn lại trong dict và không mặc định dữ liệu thiếu thành `0`).
3. Bổ sung `_validate_nonneg_int()` từ chối `bool`, `float`, `str`, `None`, dict rỗng và số pixel âm trên cả nhánh động `τ=0` lẫn bộ đếm bảo vệ/hình học/tái lập; mọi chuỗi `evidence`, cờ chặn và `verdict` dùng chung từ `evaluate_hard_gates()` và không bao giờ ghi `0 px` khi dữ liệu thiếu hoặc sai kiểu.
4. Đã kiểm thử độc lập `1` ca sạch + `16` ca lỗi trong bộ nhớ qua cả `evaluate_hard_gates`/`build_decision_matrix`/`build_recommendation`, đường gọi `run_audit` và CLI (`validate_m1.main`) — `16/16` ca lỗi trả `hard_gates_passed=false`, `ready_narrow=false`, `ready_full_rig=false`, tiêu chí liên quan chặn, kết luận `KHÔNG ĐẠT`, `run_audit` ném `RuntimeError` và CLI trả mã `1` (`!= 0`).
5. Đã chạy trực tiếp `RUN_M1_VALIDATION.bat --out-dir runs\m1-05\20261230-080100`: mã thoát `0`, đủ `3/3` đối tượng bắt buộc, `444/444` PNG khớp từng byte với M1-04, `M1_MESH_UI_OK`, `2.410` tư thế dày đặc (`0` lật, `0` suy biến), `0 px` sai tư thế gốc/nhánh động `τ=0`, `0` vi phạm vùng bảo vệ, `18/18` SHA-256 nguồn & `latest.json` nguyên vẹn, hai lượt cũ `20261229-234854` và `20261230-000223` không bị ghi đè.
6. Toàn bộ bộ kiểm thử dự án (`ANALYSIS_DIR='runs/auto/benchmark/geometry-e4597eea'`) đạt **`80/80` test trong `72.621s` (`OK`)**. Kết quả sạch chỉ xác nhận phạm vi đã thử, không tự cấp quyền chuyển mốc; chưa triển khai M1.5 hay M2. Dừng tại **CHỜ DUYỆT**.

### Bảng ca sạch và từng ca lỗi độc lập (`runs/m1-05/20261230-080100/logs/fault_matrix_results.json`)

| Ca kiểm thử | `hard_gates_passed` | `ready_narrow` / `ready_full_rig` | Tiêu chí & cờ chặn (`narrow`/`full`) | Bằng chứng sinh thực tế | `run_audit` ném lỗi | Mã thoát CLI (thực tế / kỳ vọng) |
|---|:---:|:---:|:---:|---|:---:|:---:|
| `clean_all_3_subjects` | `true` | `true` / `false` | `ĐẠT` (`false`/`false`) | Tư thế gốc sai 0 px; nhánh động tại τ=0 đo đủ 3/3 đối tượng bắt buộc (`front_left_arm`, `front_right_arm`, `crossed_rear_hem`) sai 0 px (Cứng) và 0 px (Mềm). | `false` | `0` / `0` |
| `missing_subject:front_left_arm` | `false` | `false` / `false` | `CẦN SỬA` (`true`/`true`) | Dữ liệu chưa đủ hoặc không hợp lệ: thiếu đối tượng bắt buộc `front_left_arm`. | `true` | `1` / `!=0` |
| `missing_subject:front_right_arm` | `false` | `false` / `false` | `CẦN SỬA` (`true`/`true`) | Dữ liệu chưa đủ hoặc không hợp lệ: thiếu đối tượng bắt buộc `front_right_arm`. | `true` | `1` / `!=0` |
| `missing_subject:crossed_rear_hem` | `false` | `false` / `false` | `CẦN SỬA` (`true`/`true`) | Dữ liệu chưa đủ hoặc không hợp lệ: thiếu đối tượng bắt buộc `crossed_rear_hem`. | `true` | `1` / `!=0` |
| `missing_branch:front_left_arm.rigid` | `false` | `false` / `false` | `CẦN SỬA` (`true`/`true`) | Dữ liệu chưa đủ hoặc không hợp lệ: `front_left_arm.rigid`: thiếu nhánh đo tại τ=0. | `true` | `1` / `!=0` |
| `missing_branch:front_right_arm.soft` | `false` | `false` / `false` | `CẦN SỬA` (`true`/`true`) | Dữ liệu chưa đủ hoặc không hợp lệ: `front_right_arm.soft`: thiếu nhánh đo tại τ=0. | `true` | `1` / `!=0` |
| `foreign_key_len_3` | `false` | `false` / `false` | `CẦN SỬA` (`true`/`true`) | Dữ liệu chưa đủ hoặc không hợp lệ: chứa khóa lạ ngoài phạm vi: `foreign_unapproved_part`; thiếu đối tượng bắt buộc `crossed_rear_hem`. | `true` | `1` / `!=0` |
| `empty_boundary_dict` | `false` | `false` / `false` | `CẦN SỬA` (`true`/`true`) | Dữ liệu chưa đủ hoặc không hợp lệ: thiếu đối tượng bắt buộc `front_left_arm`; `front_right_arm`; `crossed_rear_hem`. | `true` | `1` / `!=0` |
| `wrong_type_root_None` | `false` | `false` / `false` | `CẦN SỬA` (`true`/`true`) | Dữ liệu chưa đủ hoặc không hợp lệ: `cycle_boundary_and_near_neutral_audit` không hợp lệ (kiểu `NoneType`). | `true` | `1` / `!=0` |
| `wrong_type_str:front_left_arm.soft` | `false` | `false` / `false` | `CẦN SỬA` (`true`/`true`) | Dữ liệu chưa đủ hoặc không hợp lệ: `front_left_arm.soft`: sai kiểu (`str='0'`). | `true` | `1` / `!=0` |
| `wrong_type_bool:front_left_arm.soft` | `false` | `false` / `false` | `CẦN SỬA` (`true`/`true`) | Dữ liệu chưa đủ hoặc không hợp lệ: `front_left_arm.soft`: sai kiểu (`bool=False`). | `true` | `1` / `!=0` |
| `wrong_type_None:front_left_arm.soft` | `false` | `false` / `false` | `CẦN SỬA` (`true`/`true`) | Dữ liệu chưa đủ hoặc không hợp lệ: `front_left_arm.soft`: sai kiểu (`NoneType=None`). | `true` | `1` / `!=0` |
| `negative_int:front_left_arm.soft` | `false` | `false` / `false` | `CẦN SỬA` (`true`/`true`) | Dữ liệu chưa đủ hoặc không hợp lệ: `front_left_arm.soft`: giá trị âm (`-1`). | `true` | `1` / `!=0` |
| `diff_1px:front_left_arm.rigid` | `false` | `false` / `false` | `CẦN SỬA` (`true`/`true`) | Tư thế gốc sai 0 px; nhánh động tại τ=0 sai 1 px (Cứng) và 0 px (Mềm) [`front_left_arm.rigid = 1 px`]. | `true` | `1` / `!=0` |
| `diff_1px:front_left_arm.soft` | `false` | `false` / `false` | `CẦN SỬA` (`true`/`true`) | Tư thế gốc sai 0 px; nhánh động tại τ=0 sai 0 px (Cứng) và 1 px (Mềm) [`front_left_arm.soft = 1 px`]. | `true` | `1` / `!=0` |
| `protected_above_only_1px` | `false` | `false` / `false` | `CẦN SỬA` (`true`/`true`) | Trên 148 khung: vi phạm lớp trên (`above`) = 1 px, vi phạm ngoài mặt nạ trắng/đen độc lập = 0 px. | `true` | `1` / `!=0` |
| `outside_influence_only_1px` | `false` | `false` / `false` | `CẦN SỬA` (`true`/`true`) | Trên 148 khung: vi phạm lớp trên (`above`) = 0 px, vi phạm ngoài mặt nạ trắng/đen độc lập = 1 px. | `true` | `1` / `!=0` |

*(Ghi chú: Trong `tests/test_m1_validation.py` còn kiểm tra bổ sung `float_zero` (`0.0`) và các ca `neutral_rgba_mismatches` âm / `bool` / `None` qua cùng đường gọi `run_audit` và CLI.)*

### Lệnh tái lập, tệp thay đổi và bằng chứng lượt mới (`runs/m1-05/20261230-080100/`)

```powershell
# 1. Chạy lại toàn bộ unittest với ANALYSIS_DIR như M1-00
$env:ANALYSIS_DIR='runs/auto/benchmark/geometry-e4597eea'
& .\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests -v

# 2. Chạy RUN_M1_VALIDATION.bat vào thư mục mới (không ghi đè lượt cũ)
$env:SCAN_NO_PAUSE='1'
cmd /c "RUN_M1_VALIDATION.bat --out-dir runs\m1-05\recheck_clean"
```

- **Tệp thay đổi trong đợt sửa lỗi này (đúng phạm vi mục 5 của phiếu):**
  - [scripts/validate_m1.py](../../scripts/validate_m1.py)
  - [tests/test_m1_validation.py](../../tests/test_m1_validation.py)
  - [docs/reports/M1_05_RESULT.md](../../docs/reports/M1_05_RESULT.md)
  - Thư mục bằng chứng mới `runs/m1-05/20261230-080100/` (bảo toàn nguyên vẹn `runs/m1-05/20261229-234854/` SHA-256 `49d8e6ac...` và `runs/m1-05/20261230-000223/` SHA-256 `581f9ca9...`).
- **Liên kết JSON & logs lượt mới (`runs/m1-05/20261230-080100/`):**
  - [m1_05_validation.json](../../runs/m1-05/20261230-080100/m1_05_validation.json)
  - [fault_matrix_results.json](../../runs/m1-05/20261230-080100/logs/fault_matrix_results.json)
  - [run_m1_validation_bat.log](../../runs/m1-05/20261230-080100/logs/run_m1_validation_bat.log)
  - [unittest_full.log](../../runs/m1-05/20261230-080100/logs/unittest_full.log) (`80/80 OK` trong `72.621s`)
  - [closeup_audit_light.png](../../runs/m1-05/20261230-080100/closeup_audit_light.png), [closeup_audit_dark.png](../../runs/m1-05/20261230-080100/closeup_audit_dark.png)



---

## Bổ sung đợt 2 · Khóa danh sách 10 kịch bản và nhất quán 148 khung / 444 PNG (CHỜ DUYỆT)

### Tóm tắt đợt sửa 2 (lượt sạch `runs/m1-05/20261230-081800/`)

1. Đã tái hiện đúng lỗi CLI thật trên bản sao `repro_m1_04` (bỏ `shoulder_only` trong `bundle/manifest.json` trước khi sửa: `--audit` cũ trả `rc=0` với `dense_poses: 2169`, và ca giả lập `0` tư thế trả `hard_gates_passed=True`).
2. Đã khóa phạm vi chuẩn độc lập trong [scripts/validate_m1.py](../../scripts/validate_m1.py): `REQUIRED_PRESETS` (`front_left_arm` & `front_right_arm`: `shoulder_only`, `elbow_only`, `wrist_only`, `full_chain`; `crossed_rear_hem`: `damped_sway`, `steady_wave` — tổng đúng `10` kịch bản), `REQUIRED_MIN_SAMPLES_PER_PRESET = 241`, `REQUIRED_MAIN_FRAMES = 148`, `REQUIRED_TOTAL_PNGS = 444`.
3. Đối chiếu độc lập cả 4 tầng (`bundle/manifest.json`, `dense_geometry_audit`, `cycle_boundary_and_near_neutral_audit`, `godot_repro_audit.per_direction_breakdown`), bắt đủ thiếu kịch bản, trùng kịch bản và đổi tên/khóa lạ ngay cả khi tổng số vẫn là `10`; đồng thời kiểm tra chặt `total_poses_evaluated == 10 × samples_per_preset`, `total_frames_checked == 148` và `byte_exact_matches == total_pngs_compared == 444` ngay tại bước kết luận `evaluate_hard_gates()`.
4. Đã kiểm thử tách biệt **3 ca CLI thật trên bản sao không mock** (`missing_preset`, `duplicate_preset`, `renamed_preset`) với **3 ca giả lập trung gian** (`0` tư thế với `passed=True`, `1/1` PNG với `passed=True`, `138 != 148` khung): cả `6/6` ca đều chặn đủ 3 cờ (`hard_gates_passed=false`, `ready_narrow=false`, `ready_full_rig=false`), nêu rõ phần thiếu/sai trong JSON và bảng tiêu chí, trả mã thoát CLI `1` (`!= 0`).
5. Đã chạy lại trực tiếp `RUN_M1_VALIDATION.bat --out-dir runs\m1-05\20261230-081800` (trả mã `0` trong `38s`: `444/444` PNG khớp từng byte, `M1_MESH_UI_OK`, `2.410` tư thế dày đặc `0` lật/suy biến, `10/10` kịch bản, `148` khung chính, `18/18` SHA-256 nguồn & `latest.json` khớp) và chạy lại toàn bộ `unittest discover -s tests` với `ANALYSIS_DIR='runs/auto/benchmark/geometry-e4597eea'` đạt **`82/82` test trong `114.985s` (`OK`)**.
6. Toàn bộ lượt cũ (`20261229-234854`, `20261230-000223`, `20261230-080100`) và bằng chứng của Codex (`runs/review M1-05 b0ef63fa/missing-preset/m1_05_validation.json`) được bảo toàn nguyên vẹn. Chưa mở M1.5 hay M2; dừng tại **CHỜ DUYỆT**.

### Bảng phân biệt ca CLI thật trên bản sao vs ca giả lập trung gian (`preset_and_consistency_faults.json`)

#### A. Ca CLI thật trên bản sao `repro_m1_04` (chạy `validate_m1.main --audit` thật, không mock)

| Ca CLI thật trên bản sao | `hard_gates_passed` | `ready_narrow` / `ready_full_rig` | Cổng bị chặn | Trạng thái & bằng chứng thực tế trong JSON | Mã thoát CLI (thực tế / kỳ vọng) |
|---|:---:|:---:|---|---|---:|
| `missing_preset:front_left_arm.shoulder_only` (bỏ `shoulder_only` sau render) | `false` | `false` / `false` | `neutral_and_dyn0`, `protected_and_sentinel`, `dense_geometry`, `repro_layer_and_source` | `CẦN SỬA`: `manifest thiếu kịch bản bắt buộc front_left_arm.shoulder_only; dense_geometry_audit.front_left_arm thiếu kịch bản bắt buộc shoulder_only; total_poses_evaluated = 2169 (yêu cầu 10 × 241 = 2410).` | `1` / `!=0` |
| `duplicate_preset:front_left_arm.elbow_only` (trùng, tổng vẫn 10) | `false` | `false` / `false` | `neutral_and_dyn0`, `dense_geometry` | `CẦN SỬA`: `manifest trùng kịch bản front_left_arm.elbow_only; manifest thiếu kịch bản bắt buộc front_left_arm.shoulder_only; dense_geometry_audit.front_left_arm thiếu kịch bản bắt buộc shoulder_only; total_poses_evaluated = 2169 (yêu cầu 10 × 241 = 2410).` | `1` / `!=0` |
| `renamed_preset:shoulder_only->shoulder_custom` (đổi tên, tổng vẫn 10) | `false` | `false` / `false` | `neutral_and_dyn0`, `dense_geometry` | `CẦN SỬA`: `manifest chứa kịch bản lạ/đổi tên front_left_arm.shoulder_custom; manifest thiếu kịch bản bắt buộc front_left_arm.shoulder_only; dense_geometry_audit.front_left_arm chứa kịch bản lạ/đổi tên shoulder_custom; thiếu shoulder_only.` | `1` / `!=0` |

#### B. Ca giả lập riêng kết quả trung gian tại bước kết luận (phân biệt rõ với lỗi CLI thật ở mục A)

| Ca giả lập trung gian | `hard_gates_passed` | `ready_narrow` / `ready_full_rig` | Cổng bị chặn | Trạng thái & bằng chứng thực tế | Mã thoát CLI (thực tế / kỳ vọng) |
|---|:---:|:---:|---|---|---:|
| `sim_0_poses_with_passed_true` (`total_poses_evaluated=0`, `passed=true`) | `false` | `false` / `false` | `dense_geometry` | `CẦN SỬA`: `total_poses_evaluated = 0 (yêu cầu 10 × 241 = 2410).` | `1` / `!=0` |
| `sim_1_of_1_png_with_passed_true` (`1/1` PNG, `passed=true`) | `false` | `false` / `false` | `repro_layer_and_source` | `CẦN SỬA`: `total_pngs_compared = 1 (yêu cầu đúng 444 PNG); byte_exact_matches = 1 (yêu cầu đúng 444/444 PNG).` | `1` / `!=0` |
| `sim_138_main_frames_not_148` (`total_frames_checked=138`) | `false` | `false` / `false` | `protected_and_sentinel` | `CẦN SỬA`: `total_frames_checked = 138 (yêu cầu đúng 148 khung chính).` | `1` / `!=0` |

### Lệnh tái lập, tệp thay đổi và bằng chứng lượt sạch mới (`runs/m1-05/20261230-081800/`)

```powershell
# 1. Toàn bộ unittest dự án (82/82 OK)
$env:ANALYSIS_DIR='runs/auto/benchmark/geometry-e4597eea'
& .\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests -v

# 2. Chạy đối chứng sạch RUN_M1_VALIDATION.bat vào thư mục mới
$env:SCAN_NO_PAUSE='1'
cmd /c "RUN_M1_VALIDATION.bat --out-dir runs\m1-05\recheck_clean_2"
```

- **Tệp thay đổi (đúng phạm vi):** [scripts/validate_m1.py](../../scripts/validate_m1.py), [tests/test_m1_validation.py](../../tests/test_m1_validation.py), [docs/reports/M1_05_RESULT.md](../../docs/reports/M1_05_RESULT.md) và thư mục mới `runs/m1-05/20261230-081800/`.
- **Bảo toàn SHA-256 các lượt trước & bằng chứng Codex:** `20261229-234854` (`49d8e6ac...`), `20261230-000223` (`581f9ca9...`), `20261230-080100` (`adad9c69...`), `runs/review M1-05 b0ef63fa/missing-preset/m1_05_validation.json` (`cd647008...`).
- **Liên kết JSON & logs (`runs/m1-05/20261230-081800/`):**
  - [m1_05_validation.json](../../runs/m1-05/20261230-081800/m1_05_validation.json)
  - [preset_and_consistency_faults.json](../../runs/m1-05/20261230-081800/logs/preset_and_consistency_faults.json)
  - [run_m1_validation_bat.log](../../runs/m1-05/20261230-081800/logs/run_m1_validation_bat.log)
  - [unittest_full.log](../../runs/m1-05/20261230-081800/logs/unittest_full.log) (`82/82 OK` trong `114.985s`)

