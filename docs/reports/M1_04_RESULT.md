# Báo cáo kết quả M1-04 · Thử lưới biến dạng cho tay front và tà sau crossed

**Trạng thái:** CHỜ DUYỆT

## Tóm tắt (≤ 15 dòng)

1. Đã hoàn thành M1-04 hoàn toàn trên CPU ngoại tuyến từ đầu vào chỉ đọc `runs/m1/20261229-175700-78967` và `runs/m1-03/20261229-225200/branches/seam_guarded`, giữ nguyên phản chiếu mặc định, dữ liệu nguồn, lệnh cũ và `latest.json`.
2. Đối chứng M1-03 đạt `4/4` test (`m1_03_baseline.log`); số liệu chuyển động đơn lớp `±9 px / ±6°` được tách riêng khỏi chuỗi tay và sóng vải mới (`front` 6 lớp tay: `6.190 -> 3.285`; `crossed` `rear_hem`: `1.462 -> 789`).
3. Đã dựng lưới tam giác 2D và trọng số chuyển tiếp cục bộ tại vai–khuỷu–cổ tay cho 2 tay `front` (`211`/`209` đỉnh, `330`/`326` tam giác) và lưới vải neo mép treo cho tà sau `crossed` (`299` đỉnh, `510` tam giác), giữ nguyên thân tĩnh, tay và vũ khí `crossed`.
4. Trình xem `godot/m1_mesh.tscn` (`godot/m1_mesh.gd`, `RUN_M1_MESH.bat`) hiển thị Cứng và Mềm cạnh nhau, chọn nhân vật/khớp, phát/dừng, kéo thời gian, bật/tắt lưới và điểm neo, trở về gốc; kiểm thử headless dùng chung đúng bộ biến dạng CPU với trình xem.
5. Godot headless kết xuất `148` khung chính + `296` khung đối chứng trắng/đen độc lập theo từng tư thế mới + `--check-ui` trong tổng `11.36s` wall-time (`M1_MESH_CHECK_OK 148`, `M1_MESH_UI_OK`).
6. Nghiệm thu đạt `0` vi phạm trên `148/148` khung: `0` sai khác RGBA tư thế gốc, `0` tam giác lật, `0` tam giác suy biến, `0` thay đổi lớp trên được bảo vệ, `0` thay đổi ngoài mặt nạ đối chứng độc lập, khép chu kỳ `0 px`.
7. Trên chuỗi phối hợp 11 khung động, Mềm giảm khe hở gần khớp so với Cứng ở cả 2 tay (`tay trái`: `526 -> 245 px`, `-53.4%`; `tay phải`: `586 -> 267 px`, `-54.4%`) và xóa hoàn toàn hở gốc tà sau (`damped_sway`: `39 -> 0 px`, `steady_wave`: `14 -> 0 px`).
8. Các điểm Mềm tệ hơn Cứng được ghi nhận rõ: biến dạng diện tích cục bộ tới `37.6%` ở khớp tay và `4.9%` ở tà sau (Cứng `0%`), trượt neo/sai lệch chiều dài nội suy tam giác dưới `0.32 px` / `0.26%`, tốc độ kết xuất CPU chậm hơn ~3.3× và `max_step_l1` ở `wrist_only` nhỉnh hơn `+0.003`.
9. Toàn bộ bộ kiểm thử dự án đạt `71/71` test trong `41.654s` (`OK`, gồm `5` kiểm thử mới trong `tests/test_m1_mesh.py` có cố tình gây lỗi 1 pixel và lật/suy biến tam giác).
10. Tất cả đầu ra lưu tại `runs/m1-04/20261229-231009/`. Dừng lại ở `CHỜ DUYỆT` chờ Codex nghiệm thu.

---

## 1. Đối chứng M1-03 và tách riêng số liệu đơn lớp cũ

- Chạy lại `tests.test_m1_seams` trước khi triển khai: đạt `4/4` test trong `8.341s` ([m1_03_baseline.log](../../runs/m1-04/20261229-231009/logs/m1_03_baseline.log)).
- Kiểm tra toàn vẹn đầu vào chỉ đọc (`runs/m1/20261229-175700-78967`, `runs/m1-03/20261229-225200/branches/seam_guarded`, `godot/m1.gd`, `godot/m1.tscn`, `scripts/m1.py`, `scripts/m1_seams.py`): SHA-256 trước và sau khớp `100%` (`source_integrity_ok: true`).
- Tái lập tư thế gốc (`reassembled.png`) khớp từng byte giữa nhánh `seam_guarded` và mốc `m1` trên cả `front` và `crossed`.
- Số liệu đối chứng chuyển động đơn lớp `±9 px / ±6°` (tách riêng trong khóa `baseline_single_layer` của [m1_04_summary.json](../../runs/m1-04/20261229-231009/m1_04_summary.json), **không trộn** với chuỗi tay/tà mới):

| Nhân vật | Nhóm lớp liên quan (đơn lớp `±9 px / ±6°`) | Hở toàn vùng (trước → sau) | Hở gần biên ≤10 px (trước → sau) | Pixel phục dựng lộ | Lớp trên bảo toàn |
|---|---|---:|---:|---:|---|
| `front` | 6 lớp tay (`left/right_{upper_arm,forearm,hand}`) | `18.343 → 15.438` | `6.190 → 3.285` | `5.091` | 100% khớp |
| `crossed` | `rear_hem` | `11.177 → 10.504` | `1.462 → 789` | `776` | 100% khớp |

---

## 2. Thiết kế lưới 2D, điều chỉnh tâm xoay và quy ước so sánh

Cả hai chế độ **Cứng (Rigid)** và **Mềm (Soft Mesh)** dùng cùng nguồn lớp `runs/m1-03/20261229-225200/branches/seam_guarded`, cùng màu phục dựng, cùng mask, cùng điểm neo/tâm khớp, cùng góc mục tiêu theo thời gian `τ ∈ [0, 1]` và cùng thứ tự vẽ. Không dùng bất kỳ ca che giả nào để điều khiển lưới.

### 2.1. Điều chỉnh tâm thử có sẵn (dùng chung cho cả Cứng và Mềm)

| Đối tượng | Khớp | Tâm gốc `metadata.json` | Tâm sử dụng M1-04 | Độ lệch (dx, dy) | Lý do ghi nhận |
|---|---|---:|---:|---:|---|
| `front_left_arm` | Vai (`shoulder`) | `[245, 203]` | `[245, 203]` | `(0, 0)` | Giữ nguyên tâm gốc trong bắp tay (`x ∈ [235..262]`). |
| `front_left_arm` | Khuỷu (`elbow`) | `[256, 306]` | `[271, 303]` | `(+15, -3)` | Tâm gốc nằm sát mép trong cẳng tay (`x ∈ [255..295]`); dịch vào trung điểm đường nối bắp tay–cẳng tay để tránh lệch khớp cho cả Cứng và Mềm. |
| `front_left_arm` | Cổ tay (`wrist`) | `[316, 412]` | `[316, 412]` | `(0, 0)` | Giữ nguyên tâm gốc trong cổ tay (`x ∈ [310..331]`). |
| `front_right_arm` | Vai (`shoulder`) | `[122, 208]` | `[122, 208]` | `(0, 0)` | Giữ nguyên tâm gốc trong bắp tay (`x ∈ [100..129]`). |
| `front_right_arm` | Khuỷu (`elbow`) | `[107, 315]` | `[88, 308]` | `(-19, -7)` | Tâm gốc nằm ngoài mask cẳng tay `2 px` (`x ∈ [63..105]`); dịch vào trung điểm đường nối bắp tay–cẳng tay. |
| `front_right_arm` | Cổ tay (`wrist`) | `[44, 411]` | `[44, 411]` | `(0, 0)` | Giữ nguyên tâm gốc trong cổ tay (`x ∈ [30..50]`). |
| `crossed_rear_hem` | Gốc neo (`anchor`) | `[113, 470]` | `[113, 470]` | `(0, 0)` | Giữ nguyên tâm gốc; neo mép treo theo đường tiếp giáp túi & tà trước `(70,468) → (113,470) → (148,492)`. |

### 2.2. Cấu trúc lưới và chuyển động

- **Tay `front` (`front_left_arm`, `front_right_arm`):**
  - Lưới tam giác đều `cell = 10 px` phủ kín 100% mask tay (`upper_arm ∪ forearm ∪ hand ∪ ext_shoulder`, kiểm tra 0 pixel lộ ngoài lưới ở tư thế nghỉ).
  - Trọng số LBS 4 xương `(w_root, w_0, w_1, w_2)` với 3 vùng chuyển tiếp cục bộ `smoothstep` rời nhau tại vai (`R=34 px` tính từ đường tiếp giáp thân áo, tự tắt trước khuỷu), khuỷu (`±22 px`) và cổ tay (`±14 px`). Thân áo (`torso`), thắt lưng, tà trước, tóc và tay đối diện nằm ngoài lưới và giữ đứng yên 100%.
  - 4 kịch bản chuyển động 2 hướng khép chu kỳ (`τ ∈ [0, 1]`): `shoulder_only` (`±10°`), `elbow_only` (`±18°`), `wrist_only` (`±16°`) và `full_chain` (phối hợp cả chuỗi 13 khung với độ trễ pha khuỷu/cổ tay).
- **Tà sau `crossed` (`crossed_rear_hem`):**
  - Lưới `cell = 10 px` phủ kín `rear_hem ∪ extension` (`299` đỉnh, `510` tam giác), luôn vẽ ở lớp đáy `z = 0` phía sau hoàn toàn `above.png` (chân, túi, tà trước, tay và vũ khí `crossed` không bao giờ dịch chuyển).
  - Tham số khoảng cách chuẩn hóa `u ∈ [0, 1]` bằng `0` trên toàn bộ mép treo sát túi và tà trước (`y <= y_anchor(x)`), tăng dần về gấu (`tip = [76, 732]`).
  - Sóng đung đưa có độ trễ pha theo `u` (`φ = 0.80 rad`) và giảm chấn theo thời gian (`exp(-0.55 τ)`) trong chu kỳ 2 hướng `damped_sway` (13 khung) và `steady_wave` (5 khung). Chế độ Cứng xoay quanh `[113, 470]` theo đúng góc đầu gấu `α(u=1, τ)` để bảo đảm **cùng biên độ đầu ra** tại mọi khung.

---

## 3. Kết quả định lượng Cứng vs Mềm

Định nghĩa vùng đánh giá chung (loại phần nền lộ tự nhiên):
- **Khe hở vai (`front`)**: pixel thuộc `upper_arm` gốc nằm cách `torso` tĩnh `≤ 10 px` bị hở (`alpha < 128`); bằng `0` ở tư thế gốc và bằng `0` khi khớp vai không quay.
- **Khe hở khuỷu / cổ tay (`front`)**: pixel rãnh hở (`morph_close(disk 10) & ~opaque`) đo trên mask tay cô lập (từ đối chứng trắng/đen) bên trong cùng đĩa tâm khớp `R = 22 px` (khuỷu) và `R = 16 px` (cổ tay), loại bỏ lớp tĩnh `below`/`above` để không đếm nhầm khoảng không giữa tay và tà áo.
- **Khe hở gốc tà (`crossed`)**: pixel thuộc `rear_hem` gốc nằm trong dải mép treo sát `bag ∪ hem` (`≤ 8 px`, `y ≤ 495`, tổng `638 px`) bị tách hở khi đung đưa, loại bỏ khoảng không phần gấu tự do phía dưới.

| Đối tượng | Preset (số khung động) | Khe hở gần khớp Cứng → Mềm (Δ) | Chi tiết theo khớp (Cứng / Mềm) | Tỷ lệ diện tích Mềm `[min, max]` | Trượt neo max Mềm (px) | Sai lệch chiều dài max Mềm | Nhảy khung L1 TB/Max (Cứng → Mềm) | Khép chu kỳ (Cứng / Mềm) |
|---|---|---:|---|---:|---:|---:|---|---:|
| `front_left_arm` | `shoulder_only` (3) | `109 → 57` (`-52`) | vai `65/13`, khuỷu `17/17`, cổ tay `27/27` | `[0.624, 1.365]` | `0.198` | `0.145 px` (`0.140%`) | `6.382/6.701 → 6.221/6.556` | `0 / 0` |
| `front_left_arm` | `elbow_only` (3) | `49 → 46` (`-3`) | vai `0/0`, khuỷu `27/24`, cổ tay `22/22` | `[0.661, 1.311]` | `0.248` | `0.073 px` (`0.070%`) | `3.963/4.270 → 3.949/4.252` | `0 / 0` |
| `front_left_arm` | `wrist_only` (3) | `48 → 40` (`-8`) | vai `0/0`, khuỷu `3/3`, cổ tay `45/37` | `[0.627, 1.365]` | `0.312` | `0.183 px` (`0.262%`) | `1.105/1.197 → 1.108/1.200` | `0 / 0` |
| `front_left_arm` | `full_chain` (11) | `526 → 245` (`-281`) | vai `287/51`, khuỷu `130/96`, cổ tay `109/98` | `[0.624, 1.365]` | `0.209` | `0.137 px` (`0.164%`) | `3.256/5.357 → 3.184/5.246` | `0 / 0` |
| `front_right_arm` | `shoulder_only` (3) | `139 → 83` (`-56`) | vai `65/9`, khuỷu `16/16`, cổ tay `58/58` | `[0.628, 1.357]` | `0.059` | `0.059 px` (`0.056%`) | `6.696/6.802 → 6.514/6.641` | `0 / 0` |
| `front_right_arm` | `elbow_only` (3) | `138 → 118` (`-20`) | vai `0/0`, khuỷu `35/15`, cổ tay `103/103` | `[0.671, 1.268]` | `0.137` | `0.134 px` (`0.124%`) | `4.188/4.349 → 4.169/4.327` | `0 / 0` |
| `front_right_arm` | `wrist_only` (3) | `41 → 40` (`-1`) | vai `0/0`, khuỷu `3/3`, cổ tay `38/37` | `[0.651, 1.296]` | `0.097` | `0.023 px` (`0.030%`) | `1.263/1.276 → 1.268/1.279` | `0 / 0` |
| `front_right_arm` | `full_chain` (11) | `586 → 267` (`-319`) | vai `305/31`, khuỷu `141/103`, cổ tay `140/133` | `[0.628, 1.357]` | `0.091` | `0.128 px` (`0.121%`) | `3.541/5.835 → 3.455/5.726` | `0 / 0` |
| `crossed_rear_hem` | `damped_sway` (11) | `39 → 0` (`-39`) | gốc neo `39 / 0` | `[0.951, 1.040]` | `0.000` | `0.005 px` (`0.002%`) | `2.924/3.964 → 1.785/2.526` | `0 / 0` |
| `crossed_rear_hem` | `steady_wave` (3) | `14 → 0` (`-14`) | gốc neo `14 / 0` | `[0.959, 1.032]` | `0.000` | `0.005 px` (`0.002%`) | `4.171/6.928 → 3.257/4.142` | `0 / 0` |

- **Tam giác lật / suy biến:** `0 / 0` trên toàn bộ `148` khung kết xuất và toàn bộ lưới kiểm thử dày đặc `25` bước/preset trong `tests/test_m1_mesh.py`.
- **Đối chứng độc lập cho chuyển động mới:** Kết xuất 2 bản sao trắng `(255,255,255)` và đen `(0,0,0)` của riêng các lớp động qua chính Godot ở từng tư thế mới để tạo `allowed_mask(τ) = (white_rest != black_rest) | (white_pose != black_pose)`. Xác nhận `0` pixel đổi ngoài `allowed_mask(τ)` và `0` pixel đổi trên `above.png` ở cả `148/148` khung.

---

## 4. Trường hợp Mềm tệ hơn Cứng và giới hạn

1. **Biến dạng diện tích cục bộ (tệ hơn Cứng trên toàn bộ 10 preset):** Cứng bảo toàn diện tích tuyệt đối (`1.000`, sai lệch `0%`), trong khi Mềm tạo nén/giãn cục bộ tại vùng chuyển tiếp khớp tay (`ratio ∈ [0.624, 1.365]`, lệch tối đa `37.6%` ở nách/khuỷu/cổ tay) và sóng vải tà sau (`ratio ∈ [0.951, 1.040]`, lệch tối đa `4.9%`). Nếu tăng góc gập vượt `±20°`, LBS tuyến tính có nguy cơ co bóp thể tích mặt trong khớp.
2. **Trượt neo và sai lệch chiều dài chi do nội suy tam giác (tệ hơn Cứng):** Cứng có sai lệch `0.000 px`, còn Mềm có sai lệch nội suy barycentric dưới nửa pixel (`0.059–0.312 px` trượt neo, `0.023–0.183 px` / `0.03–0.26%` chiều dài xương ở tay `front`; `0.000 px` trượt neo và `0.005 px` / `0.002%` chiều dài ở tà sau).
3. **Biên độ nhảy hình cực đại ở `wrist_only`:** Mềm có `max_step_l1_rgba` nhỉnh hơn Cứng (`1.200` vs `1.197` ở tay trái, `1.279` vs `1.276` ở tay phải) do dải cổ tay da bị lấy mẫu lại cục bộ qua nhiều tam giác.
4. **Chi phí CPU:** Bộ rasterize tam giác CPU bằng GDScript tốn trung bình `61.88 ms/cặp khung` (trong đó biến đổi Cứng mẫu tốn `14.26 ms`, tức Mềm chậm hơn ~`3.3×` trên CPU thuần).
5. **Giới hạn mẫu lấy mẫu & phạm vi:** Dùng lấy mẫu nearest-neighbor đồng nhất giữa Cứng và Mềm (giữ alpha sắc và tương thích quy ước M1, nhưng đường viền nghiêng có răng cưa nhẹ ở góc lớn). Chưa mở rộng sang rig toàn thân, chân/tà trước hay các thành phần khác của M1-05.

---

## 5. Tài nguyên, kiểm thử và lệnh tái lập

- **Thời gian & RAM:**
  - Godot headless 4 lượt song song (`main`, `white`, `black`, `ui`): tổng wall-time **`11.36s`** (`main`: `11.07s`, `white`: `11.35s`, `black`: `11.36s`, `ui`: `2.09s`).
  - Đánh giá định lượng + kiểm tra mặt nạ độc lập + xuất ảnh so sánh (`--evaluate`): **`8.761s`**, RAM đỉnh tiến trình Python **`106.441 MiB`**.
- **Kiểm thử tự động:** `71/71` test đạt (`OK` trong `41.654s`, gồm `5` test mới trong `tests/test_m1_mesh.py` kiểm tra cấu trúc lưới, động học, thích nghi mặt nạ đối chứng theo tư thế, cố tình sửa 1 pixel tư thế gốc / 1 pixel lớp trên bảo vệ / 1 pixel ngoài vùng ảnh hưởng và cố tình làm lật/suy biến tam giác).
- **Lệnh tái lập:**
  ```powershell
  # 1. Chạy đầy đủ M1-04 (chuẩn bị + Godot headless + đánh giá + xuất ảnh)
  & .\.venv\Scripts\python.exe -X utf8 -m scripts.m1_mesh --run-id 20261229-231009 --all

  # 2. Mở trình xem tương tác Godot (Cứng và Mềm cạnh nhau)
  .\RUN_M1_MESH.bat runs\m1-04\20261229-231009

  # 3. Chạy toàn bộ kiểm thử dự án như M1-00
  $env:ANALYSIS_DIR='runs/auto/benchmark/geometry-e4597eea'
  & .\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests -v
  ```

---

## 6. Danh sách tệp thêm mới và bằng chứng

Chỉ thêm đúng các tệp thuộc phạm vi M1-04 (không sửa tệp sản xuất, kịch bản Godot M1 cũ, dữ liệu nguồn hay `latest.json`):

- Mã nguồn & trình xem:
  - [scripts/m1_mesh.py](../../scripts/m1_mesh.py)
  - [godot/m1_mesh.gd](../../godot/m1_mesh.gd)
  - [godot/m1_mesh.tscn](../../godot/m1_mesh.tscn)
  - [tests/test_m1_mesh.py](../../tests/test_m1_mesh.py)
  - [RUN_M1_MESH.bat](../../RUN_M1_MESH.bat)
- Báo cáo & dữ liệu lượt chạy `runs/m1-04/20261229-231009/`:
  - [m1_04_summary.json](../../runs/m1-04/20261229-231009/m1_04_summary.json)
  - [bundle/manifest.json](../../runs/m1-04/20261229-231009/bundle/manifest.json)
  - [renders/main/render_params.json](../../runs/m1-04/20261229-231009/renders/main/render_params.json)
  - [comparison_light.png](../../runs/m1-04/20261229-231009/comparison_light.png)
  - [comparison_dark.png](../../runs/m1-04/20261229-231009/comparison_dark.png)
  - Logs: [m1_03_baseline.log](../../runs/m1-04/20261229-231009/logs/m1_03_baseline.log), [godot_check_main.log](../../runs/m1-04/20261229-231009/logs/godot_check_main.log), [godot_check_white.log](../../runs/m1-04/20261229-231009/logs/godot_check_white.log), [godot_check_black.log](../../runs/m1-04/20261229-231009/logs/godot_check_black.log), [godot_check_ui.log](../../runs/m1-04/20261229-231009/logs/godot_check_ui.log), [unittest_full.log](../../runs/m1-04/20261229-231009/logs/unittest_full.log)
