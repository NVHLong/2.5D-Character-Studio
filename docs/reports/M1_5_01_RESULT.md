# Báo cáo kết quả M1.5-01 · Giao diện Studio trong Godot

- **Trạng thái:** `CHỜ DUYỆT` (đã hoàn tất đợt sửa thẻ kiểm định M1-05 theo review Codex — xem mục 7 bên dưới)
- **Giai đoạn:** M1.5-01 (Giao diện Studio chính thức trong Godot cho dữ liệu M1 / M1-04 / M1-05)
- **Thư mục bằng chứng M1.5-01:** `runs/m1-5-01/20261230-083130/`
- **Thư mục chạy lại hồi quy M1-05:** `runs/m1-05/20261230-083600/`
- **Môi trường chạy:** Windows 11, CPU ngoại tuyến, Godot Engine `v4.7.2.stable.official.ed1daf0bf` (`gl_compatibility`), Python `3.12.10` (`.venv`).

---

## 1. Cách mở Studio

Chạy trực tiếp file lệnh ở thư mục gốc dự án (mở cửa sổ `1280×720`, co giãn linh hoạt lên `1920×1080`):

```bat
RUN_STUDIO.bat
```

Hoặc mở trực tiếp bằng Godot CLI (không thay đổi cảnh mặc định `res://analysis.tscn` trong `godot/project.godot`):

```powershell
& "D:\Godot_v4.7.2-stable_win64_console.exe" --path godot --resolution 1280x720 res://studio/studio.tscn -- --root "D:/2.5D-Character-Studio"
```

---

## 2. Tệp đã thêm mới và phạm vi giữ nguyên

### Tệp thêm mới cho M1.5-01
1. `godot/studio/asset_types.gd` — Cấu hình độc lập 4 loại tài sản (`Character`, `Creature`, `Object`, `Environment`), tách hẳn khỏi bộ đọc `Character`. Chỉ `Character` hoạt động; 3 loại còn lại gắn nhãn `Chưa hỗ trợ`, khóa điều khiển liên quan và tuyệt đối không tự áp khớp người.
2. `godot/studio/character_loader.gd` — Bộ đọc chỉ-đọc cho `Character`:
   - Lớp tĩnh M1 (`runs/m1/20261229-175700-78967`): đọc `metadata.json`, `quality_report.json`, `original.png`, `reassembled.png`, `layers/*.png` và `layers/residual.png`; sắp xếp chặt theo `z_order` tăng dần; ghép lớp bằng `blit_rect_mask` khớp từng byte RGBA với `reassembled.png` khi khôi phục đủ lớp.
   - Chuyển động M1-04 (`runs/m1-04/20261229-231009`): xác thực chặt đúng `3` đối tượng (`front_left_arm`, `front_right_arm`, `crossed_rear_hem`) và đúng `4 + 4 + 2 = 10` kịch bản cùng khung PNG đã kết xuất (`renders/main/<subject>/<preset>/rigid_XX.png`, `soft_XX.png`), chống thiếu/trùng/lạ kịch bản.
   - Báo cáo kiểm định M1-05 (`runs/m1-05/20261230-081800/m1_05_validation.json`): hiển thị nguồn, cổng cứng, `444/444` PNG, `2.410` tư thế, `0` lật / `0` suy biến, và đầy đủ giới hạn kiểm chứng.
   - Bắt lỗi an toàn khi thiếu/hỏng/sai cấu trúc tệp, trả về đúng đường dẫn bị lỗi (`error_path`) và thông báo tiếng Việt rõ ràng.
3. `godot/studio/studio_canvas.gd` — Vùng xem trung tâm hỗ trợ phóng to/thu nhỏ (bánh xe chuột hoặc nút `+`/`−`/`100%`), kéo bằng chuột trái/giữa, `Vừa khung`, chuyển `Nền tối` / `Nền sáng` dạng ca-rô, hiển thị 1 khung hoặc 2 khung song song (`Gốc ↔ Ghép`, `Cứng ↔ Mềm`), và khung thông báo rõ ràng khi chưa hỗ trợ / gặp lỗi dữ liệu.
4. `godot/studio/studio.gd` và `godot/studio/studio.tscn` — Cửa sổ Studio tiếng Việt responsive:
   - Thanh trên 2 hàng gọn: chọn 4 loại tài sản, chọn mẫu (`Front · 18 lớp đầy đủ` / `Crossed · Phạm vi tà sau`), tách biệt rõ chế độ `Lớp tĩnh (M1)` và `Chuyển động (Khung đã dựng M1-04)`, và hiển thị đường dẫn nguồn hiện tại.
   - Cột trái: cây lớp theo thứ tự ghép trên → dưới (`z_order`) có ẩn/hiện, `Riêng` (solo), `Khôi phục hết`, `Bỏ xem riêng` ở chế độ Lớp tĩnh; hoặc chọn riêng từng bộ phận (`Front · Tay trái`, `Front · Tay phải`, `Crossed · Tà sau`) và kịch bản ở chế độ Chuyển động. Xóa sạch toàn bộ trạng thái, cache và ảnh cũ khi đổi mẫu.
   - Cột giữa: thanh công cụ vùng xem + canvas tương tác + thanh điều khiển phát (`Phát`, `Dừng`, `Về gốc`, thanh kéo khung, so sánh `Cứng ↔ Mềm` / `Chỉ Cứng` / `Chỉ Mềm`, chỉ báo `Khung XX / YY (τ = ...)`).
   - Cột phải: thông tin lớp/kịch bản đang chọn, phạm vi mẫu & loại tài sản (nêu rõ `crossed` chỉ thử `rear_hem`), và thẻ kiểm định M1-05 bản `081800`.
   - Tích hợp sẵn hai chế độ kiểm thử tự động: `--check <out_dir>` (Godot headless, mã thoát `0`/`1`) và `--capture <out_dir>` (chụp GUI thật ở `1280×720` và `1920×1080` kèm kiểm tra tự động chồng lấn / tràn khung `PanelContainer`, `BaseButton`, `HSlider`).
5. `RUN_STUDIO.bat` — Lệnh khởi chạy Studio bằng Godot hiện có, hỗ trợ truyền thêm cờ CLI nếu cần (`--check`, `--capture`, `--m1-dir`, ...).
6. `docs/reports/M1_5_01_RESULT.md` — Báo cáo này.

### Tệp và bằng chứng cũ giữ nguyên 100%
- Không sửa `godot/project.godot` (sha256: `9452e53ef304064f`), `godot/analysis.tscn` (`4ef6e4dbce93fa74`), `godot/m1.gd` (`88945cd1eb0a3b20`), `godot/m1.tscn` (`1b16ccbe4be6d0a9`), `godot/m1_mesh.gd` (`bdc84378233c331e`), `godot/m1_mesh.tscn` (`6d750bbc2ffd92e6`).
- Không sửa các script Python, bộ test cũ, file `.bat` cũ, `runs/m1/latest.json` (`44614e814becf82b`), hay bất kỳ thư mục chạy cũ nào (`runs/m1/20261229-175700-78967`, `runs/m1-04/20261229-231009`, `runs/m1-05/20261230-081800`, các thư mục `runs/review*`).
- Không chạy lại AI, không thay đổi thuật toán phản chiếu mặc định, không cài thêm công cụ, không tự commit git.

---

## 3. Lệnh tái lập kiểm thử

### 3.1. Kiểm thử Godot headless (`--check`, gồm bản sao lỗi M1 và M1-04)
```powershell
& "D:\Godot_v4.7.2-stable_win64_console.exe" --path godot --log-file "D:\2.5D-Character-Studio\runs\m1-5-01\20261230-083130\logs\godot_studio_check_engine.log" --headless res://studio/studio.tscn -- --root "D:/2.5D-Character-Studio" --check "D:/2.5D-Character-Studio/runs/m1-5-01/20261230-083130" --corrupt-m1 "D:/2.5D-Character-Studio/runs/m1-5-01/20261230-083130/corrupt_copies/corrupt_m1" --corrupt-m1-04 "D:/2.5D-Character-Studio/runs/m1-5-01/20261230-083130/corrupt_copies/corrupt_m1_04"
```

### 3.2. Kiểm thử trực tiếp `RUN_STUDIO.bat`
```powershell
$env:SCAN_NO_PAUSE='1'; cmd /c "RUN_STUDIO.bat --check D:/2.5D-Character-Studio/runs/m1-5-01/20261230-083130/bat_check --corrupt-m1 D:/2.5D-Character-Studio/runs/m1-5-01/20261230-083130/corrupt_copies/corrupt_m1 --corrupt-m1-04 D:/2.5D-Character-Studio/runs/m1-5-01/20261230-083130/corrupt_copies/corrupt_m1_04"
```

### 3.3. Chụp giao diện thật & kiểm tra bố cục ở `1280×720` và `1920×1080`
```powershell
& "D:\Godot_v4.7.2-stable_win64_console.exe" --path godot --log-file "D:\2.5D-Character-Studio\runs\m1-5-01\20261230-083130\logs\godot_studio_capture_engine.log" --resolution 1280x720 res://studio/studio.tscn -- --root "D:/2.5D-Character-Studio" --capture "D:/2.5D-Character-Studio/runs/m1-5-01/20261230-083130/screenshots" --corrupt-m1 "D:/2.5D-Character-Studio/runs/m1-5-01/20261230-083130/corrupt_copies/corrupt_m1"
```

### 3.4. Kiểm thử hồi quy `unittest` toàn dự án
```powershell
$env:ANALYSIS_DIR='runs/auto/benchmark/geometry-e4597eea'; & .\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests -v
```

### 3.5. Chạy lại `RUN_M1_VALIDATION.bat` vào thư mục mới
```powershell
$env:SCAN_NO_PAUSE='1'; cmd /c "RUN_M1_VALIDATION.bat --out-dir runs\m1-05\20261230-083600"
```

---

## 4. Kết quả thực tế

### 4.1. Kiểm thử Godot headless `--check` và `RUN_STUDIO.bat`
- **Mã thoát:** `0` (`M1_5_01_STUDIO_CHECK_OK`), `0` lỗi / `0` cảnh báo GDScript.
- **Tất cả 7/7 nhóm kiểm tra đều `true`:**
  1. `m1_05_loaded`: đọc đúng JSON bản `081800` (`444/444` PNG, `2.410` tư thế).
  2. `front_18_layers_and_restore_rgba_exact`: đọc đủ `18` lớp `front`, ẩn lớp `hair` làm thay đổi ảnh, xem riêng `left_upper_arm` làm thay đổi ảnh, `Khôi phục hết` khớp từng byte RGBA với `reassembled.png`, bật/tắt đối chiếu `Gốc ↔ Ghép` ổn định.
  3. `crossed_scope_and_rgba_exact`: đổi `front → crossed → front` xóa sạch trạng thái cũ, nêu rõ phạm vi `rear_hem`, ảnh ghép `crossed` (22 lớp + residual) khớp từng byte RGBA với `reassembled.png`.
  4. `motion_10_presets_compare_scrub_reset`: kiểm tra đủ `10/10` kịch bản (`4` tay trái `front` + `4` tay phải `front` + `2` tà sau `crossed`), tua tới khung giữa, chuyển qua lại `Cứng ↔ Mềm` / `Chỉ Cứng` / `Chỉ Mềm`, bấm `Về gốc` quay đúng khung `0` với `rigid_00.png == soft_00.png`.
  5. `unsupported_3_asset_types_and_recovery`: cả 3 mục `Creature`, `Object`, `Environment` hiển thị thông báo `CHƯA HỖ TRỢ`, vô hiệu hóa nút dữ liệu `Character`, không áp khớp người, và quay lại `Character` bình thường.
  6. `corrupt_static_detected_and_recovered`: bản sao `corrupt_m1` thiếu `front/layers/hair.png` báo đúng đường dẫn lỗi, vô hiệu hóa nút thao tác lớp, vẫn giữ dropdown mẫu hoạt động và phục hồi sạch khi đổi lại mẫu hợp lệ.
  7. `corrupt_motion_detected_and_recovered`: bản sao `corrupt_m1_04` hỏng `bundle/manifest.json` báo đúng đường dẫn lỗi, khóa thanh phát chuyển động và phục hồi sạch khi nạp lại dữ liệu hợp lệ.

- **Số đo thời gian phản hồi (CPU ngoại tuyến, không khóa giao diện):**

| Chế độ chạy | Thời gian mở (`open_ms`) | Đổi `front → crossed` | Đổi `crossed → front` | Ghép 18 lớp `front` |
|---|---:|---:|---:|---:|
| Godot headless `--check` | `84.80 ms` | `46.99 ms` | `41.59 ms` | `20.08 ms` |
| `RUN_STUDIO.bat` (GUI OpenGL) | `111.89 ms` | `64.55 ms` | `51.29 ms` | `25.81 ms` |

### 4.2. Kiểm tra ảnh chụp GUI thật ở `1280×720` và `1920×1080`
- Đã chụp và kiểm tra trực quan toàn bộ **9/9 ảnh PNG** (`M1_5_01_STUDIO_CAPTURE_OK 9`, mã thoát `0`).
- Trong lần chụp đầu tiên, kiểm tra trực quan phát hiện 4 lỗi hiển thị nhỏ ở `1280×720` (cột inspector phải bị đẩy sát/cắt ~40px do `mode_badge_label` không co giãn, tiêu đề khung trái `crossed_motion` bị cắt 3 chữ cuối, khung thông báo `Creature` hơi sát viền dưới, và tiêu đề cột trái còn sót chữ `Creature` khi chuyển thẳng sang bản sao lỗi `front`). **Đã sửa dứt điểm cả 4 lỗi**, bổ sung kiểm tra biên cho cả `PanelContainer`, chụp lại và xác minh trực quan toàn bộ 9 ảnh: **0 nút chồng nhau, 0 phần tử vượt biên, 0 cắt chữ, 0 hiển thị nhầm mẫu.**

| Ảnh chụp | Kích thước thực | Kiểm tra bố cục | Nội dung đã xác minh trực quan |
|---|---:|---|---|
| `1280x720_front_static.png` | `1280×720` | Đạt (77 controls, 0 lỗi) | 18 lớp `front`, 4 loại tài sản, cột phải hiển thị trọn vẹn + thanh cuộn |
| `1280x720_front_motion_pair.png` | `1280×720` | Đạt (32 controls, 0 lỗi) | `Front · Tay trái · Phối hợp cả chuỗi`, khung `03/12`, so sánh `Cứng ↔ Mềm` |
| `1280x720_crossed_static.png` | `1280×720` | Đạt (89 controls, 0 lỗi) | 22 lớp `crossed`, ghi rõ phạm vi `rear_hem`, sai khác RGBA `0 px` |
| `1280x720_crossed_motion.png` | `1280×720` | Đạt (29 controls, 0 lỗi) | `Crossed · Tà sau · Đung đưa trễ & giảm chấn`, khung `03/12`, không cắt tiêu đề |
| `1280x720_creature_unsupported.png` | `1280×720` | Đạt (21 controls, 0 lỗi) | Thông báo `Creature · CHƯA HỖ TRỢ`, khóa điều khiển Character, không áp khớp người |
| `1280x720_corrupt_error_banner.png` | `1280×720` | Đạt (24 controls, 0 lỗi) | Thanh báo lỗi đỏ nêu rõ đường dẫn `hair.png`, cột trái cập nhật `Lỗi dữ liệu (front)` |
| `1920x1080_front_static.png` | `1920×1080` | Đạt (77 controls, 0 lỗi) | Bố cục 3 cột cân đối ở Full HD, zoom tự động `99%` |
| `1920x1080_front_motion_pair.png` | `1920×1080` | Đạt (32 controls, 0 lỗi) | Cặp `Cứng ↔ Mềm` sắc nét ở `1920×1080`, thanh phát và thẻ M1-05 trọn vẹn |
| `1920x1080_crossed_motion.png` | `1920×1080` | Đạt (29 controls, 0 lỗi) | Chế độ nền sáng ca-rô trên `crossed` `rear_hem`, dễ đọc cả 2 tiêu đề |

### 4.3. Hồi quy `unittest` và `RUN_M1_VALIDATION.bat`
- **`unittest discover -s tests -v`** (với `ANALYSIS_DIR=runs/auto/benchmark/geometry-e4597eea`): **82/82 đạt** trong `92.390s` (`exit code 0`).
- **`RUN_M1_VALIDATION.bat --out-dir runs\m1-05\20261230-083600`** (`exit code 0`):
  - `hard_gates_passed`: `true` (`5/5` cổng cứng đạt).
  - PNG đối chứng khớp từng byte: **`444 / 444`** (`148` khung chính + `296` khung đối chứng).
  - Hình học dày đặc: **`2.410`** tư thế (`10` kịch bản × `241` mẫu), **`0`** tam giác lật, **`0`** tam giác suy biến.
  - Tư thế gốc & vùng bảo vệ: **`0`** sai pixel gốc (`neutral_rgba_mismatches = 0`, `dyn0_rigid_diff_px = 0`, `dyn0_soft_diff_px = 0`), **`0`** vi phạm vùng bảo vệ trên (`protected_above_violations = 0`), **`0`** vi phạm ngoài vùng ảnh hưởng (`outside_influence_violations = 0`).
  - Tiêm lỗi: **`5 / 5`** ca lỗi bị chặn đúng.

---

## 5. Giới hạn giữ nguyên theo phạm vi M1.5-01

- Chỉ `Character` có dữ liệu hoạt động; `Creature`, `Object`, `Environment` ở trạng thái `Chưa hỗ trợ` và không tự áp khớp người.
- Chế độ chuyển động chỉ phát lại các khung PNG đã kết xuất từ M1-04 (chưa dựng thời gian thực, chưa chạy lại AI, chưa phát đồng thời hai tay `front`).
- Với mẫu `crossed`, chỉ thử chuyển động riêng lớp tà sau (`rear_hem`); 21 lớp khác giữ tĩnh, thiếu nhãn bàn tay và 2 cổ tay bị che khuất.
- Chưa có chỉnh xương, chỉnh trọng số, hay xuất rig; chưa mở M2 hay rig toàn thân; vẫn còn răng cưa nearest-neighbor, co cục bộ vùng nách và giới hạn hiệu năng CPU như đã ghi nhận ở M1-05 bản `081800`.

---

## 6. Đường dẫn bằng chứng

- Kiểm thử headless Studio: `runs/m1-5-01/20261230-083130/studio_check.json`
- Kiểm thử `RUN_STUDIO.bat`: `runs/m1-5-01/20261230-083130/bat_check/studio_check.json`
- Báo cáo chụp & kiểm tra bố cục GUI: `runs/m1-5-01/20261230-083130/screenshots/capture_report.json`
- 9 ảnh chụp giao diện `1280×720` và `1920×1080`: `runs/m1-5-01/20261230-083130/screenshots/`
- Bản sao lỗi dùng để kiểm thử & phục hồi: `runs/m1-5-01/20261230-083130/corrupt_copies/`
- Log tổng hợp & engine logs:
  - `runs/m1-5-01/20261230-083130/logs/m1_5_01_verification_summary.log`
  - `runs/m1-5-01/20261230-083130/logs/godot_studio_check_engine.log`
  - `runs/m1-5-01/20261230-083130/logs/godot_studio_capture_engine.log`
  - `runs/m1-5-01/20261230-083130/logs/unittest_full.log`
- Kết quả hồi quy M1-05 mới (không ghi đè bản cũ): `runs/m1-05/20261230-083600/m1_05_validation.json`

---

## 7. Đợt bổ sung sửa thẻ kiểm định M1-05 (theo review Codex `review-studio-2ccc5a77`)

- **Thư mục bằng chứng đợt sửa:** `runs/m1-5-01/20261230-085953/`
- **Thư mục hồi quy M1-05 mới:** `runs/m1-05/20261230-090300/`
- **Phạm vi sửa tệp:** Chỉ sửa `godot/studio/character_loader.gd`, `godot/studio/studio.gd` và bổ sung mục 7 vào `docs/reports/M1_5_01_RESULT.md`. Không ghi vào `runs/review-studio-2ccc5a77/`, không ghi đè lượt `20261230-083130` hay bất kỳ dữ liệu/mốc cũ nào.

### 7.1. Nội dung đã sửa
1. **`godot/studio/character_loader.gd` (`validate_m1_05_dict` và `load_m1_05_report`):**
   - Xác thực chặt toàn bộ trường bắt buộc (`run_id`, `hard_gates_passed`, `godot_repro_audit.{passed, byte_exact_matches, total_pngs_compared}`, `dense_geometry_audit.{passed, total_poses_evaluated, total_flipped_triangles, total_degenerate_triangles}`, `m2_recommendation.{verdict, ready_for_controlled_m2_pilot, ready_for_full_body_production_rig}` và `expected_total_poses` nếu có).
   - Kiểm tra chặt kiểu dữ liệu (từ chối chuỗi thay số, bool thay số, số thực thập phân như `2410.5`, chuỗi thay bool, chuỗi rỗng) và số nguyên không âm (từ chối `-1`). Tuyệt đối không thay giá trị thiếu bằng `0` hay `-1`.
   - Kiểm tra tính nhất quán số liệu (`byte_exact_matches <= total_pngs_compared`, `godot_repro_audit.passed` khớp `matched == total > 0`, `dense_geometry_audit.passed` khớp `poses > 0`, `poses >= expected_total_poses`, `flipped == 0`, `degenerate == 0`, `hard_gates_passed` không mâu thuẫn với mục con hoặc cờ sẵn sàng, `ready_full_rig` không thể `true` khi `ready_narrow == false`).
   - Tách rạch ròi 3 trạng thái: `valid_passed` (`ok=true, hard_gates_passed=true`), `valid_failed` (`ok=true, hard_gates_passed=false`, báo cáo hợp lệ nhưng kết quả không đạt), và `invalid` (`ok=false`, báo cáo hỏng kèm danh sách đủ `error_fields` và `error_path`).
2. **`godot/studio/studio.gd`:**
   - Tiêu đề thẻ, phiên bản (`run_id`) và đường dẫn nguồn được lấy trực tiếp từ tệp đang đọc (bỏ hoàn toàn tiêu đề và đường dẫn cứng `081800`).
   - Dùng chung một hàm đánh giá `_evaluate_m1_05_state()` cho cả thẻ kiểm định bên phải và chế độ `--check`.
   - Khi báo cáo hỏng (`ok=false`): thẻ chuyển viền đỏ `KIỂM ĐỊNH M1-05 · BÁO CÁO HỎNG`, nêu rõ tệp đang đọc và đầy đủ các trường lỗi, **ẩn hoàn toàn** kết luận, số liệu kiểm định và cờ sẵn sàng; giữ chức năng xem lớp tĩnh và chuyển động hoạt động độc lập; hiển thị nút **`Trở về báo cáo chuẩn`** (`reset_m1_05_to_default()`). Bổ sung thêm nút `Trở về dữ liệu chuẩn` trên thanh báo lỗi tĩnh/động khi nguồn M1/M1-04 lệch chuẩn.
   - Khi báo cáo hợp lệ nhưng kết quả không đạt (`valid_failed`): thẻ hiển thị viền vàng `KIỂM ĐỊNH M1-05 · BẢN <run_id> (KHÔNG ĐẠT)` với đầy đủ số liệu thật, phân biệt rõ với báo cáo hỏng.
   - Bổ sung bộ kiểm thử hồi quy tích hợp **20/20 ca** (`_run_m1_05_regressions`) kiểm tra thiếu trường, sai kiểu, số âm, số liệu mâu thuẫn, tách `valid_failed` khỏi `invalid`, và kiểm tra ẩn kết luận + phục hồi bằng `reset_m1_05_to_default()`.

### 7.2. Bảng kết quả kiểm thử CLI & GUI đợt sửa

| Ca kiểm thử | Tệp đầu vào (`--m1-05-json`) | Mã thoát | `passed` | `m1_05_loaded` | `report_status` | Lỗi GDScript | Xem lớp & chuyển động độc lập |
|---|---|---:|---|---|---|---|---|
| Sạch chuẩn | `runs/m1-05/20261230-081800/m1_05_validation.json` | `0` | `true` | `true` | `valid_passed` | `0` | Đạt (18 lớp, 10 kịch bản) |
| Codex `no-total` | `runs/review-studio-2ccc5a77/no-total.json` | `1` | `false` | `false` | `invalid` (`total_pngs_compared`) | `0` | Đạt (`card_safe=true`) |
| Codex `no-flips` | `runs/review-studio-2ccc5a77/no-flips.json` | `1` | `false` | `false` | `invalid` (`total_flipped_triangles`) | `0` | Đạt (`card_safe=true`) |
| Codex `incomplete` | `runs/review-studio-2ccc5a77/incomplete.json` | `1` | `false` | `false` | `invalid` (cả 2 trường) | `0` | Đạt (`card_safe=true`) |
| Sai kiểu + số âm | `.../m1_05_extra/wrong_type_and_neg.json` | `1` | `false` | `false` | `invalid` (String & `-1`) | `0` | Đạt (`card_safe=true`) |
| Số liệu mâu thuẫn | `.../m1_05_extra/contradiction.json` | `1` | `false` | `false` | `invalid` (3 mâu thuẫn) | `0` | Đạt (`card_safe=true`) |
| Hợp lệ · Không đạt | `runs/review M1-05 d1401699/missing-preset/m1_05_validation.json` | `0` | `true` | `true` | `valid_failed` (`hard_gates=false`) | `0` | Đạt (`2169` tư thế, `Không/Không`) |

- **Bộ hồi quy tích hợp trong `--check`:** `20/20` ca đạt trên mọi lượt chạy.
- **Số đo thời gian (lượt sạch mới `20261230-085953`):**
  - Headless `--check`: mở `105.41 ms`, đổi `front → crossed` `48.58 ms`, `crossed → front` `43.01 ms`, ghép 18 lớp `22.22 ms`.
  - `RUN_STUDIO.bat --check` (GUI OpenGL): mã thoát `0`, mở `112.13 ms`, đổi mẫu `49.44–61.02 ms`, ghép 18 lớp `24.76 ms`.
- **Chụp và kiểm tra trực quan giao diện (`1280×720` và `1920×1080`):**
  - Lượt sạch (`screenshots_clean`, 9 ảnh): mã thoát `0`, `0` chồng lấn / `0` vượt biên; thẻ M1-05 hiện đúng `BẢN 20261230-081800 (ĐẠT)` và đường dẫn nguồn thực tế.
  - Lượt Codex `incomplete.json` (`screenshots_invalid`, 8 ảnh): mã thoát `0`, `0` chồng lấn / `0` vượt biên; thẻ đỏ `BÁO CÁO HỎNG` nêu đúng tệp `incomplete.json` và 2 trường thiếu, ẩn hoàn toàn `ĐẠT`/`444/0`/`-1`/cờ sẵn sàng, có nút `Trở về báo cáo chuẩn`, xem lớp và chuyển động vẫn hoạt động bình thường.
  - Lượt `valid_failed` (`screenshots_valid_failed`, 8 ảnh): mã thoát `0`, `0` chồng lấn / `0` vượt biên; thẻ vàng `BẢN missing-preset (KHÔNG ĐẠT)` tách biệt rõ với báo cáo hỏng.
- **Hồi quy toàn dự án sau sửa:**
  - `unittest discover -s tests -v` (`ANALYSIS_DIR=runs/auto/benchmark/geometry-e4597eea`): **82/82 đạt** trong `98.861s` (`exit code 0`).
  - `RUN_M1_VALIDATION.bat --out-dir runs\m1-05\20261230-090300`: mã thoát `0`, `hard_gates_passed=true`, **`444/444` PNG**, **`2.410` tư thế**, **`0`** lật / **`0`** suy biến, **`0`** sai pixel gốc / vùng bảo vệ, **`5/5`** ca tiêm lỗi bị chặn.

### 7.3. Lệnh tái lập và bằng chứng đợt sửa
```powershell
# Kiểm thử 3 tệp Codex (không ghi vào thư mục Codex)
& "D:\Godot_v4.7.2-stable_win64_console.exe" --path godot --headless res://studio/studio.tscn -- --root "D:/2.5D-Character-Studio" --m1-05-json "D:/2.5D-Character-Studio/runs/review-studio-2ccc5a77/no-total.json" --check "D:/2.5D-Character-Studio/runs/m1-5-01/20261230-085953/codex_cases/no-total"
& "D:\Godot_v4.7.2-stable_win64_console.exe" --path godot --headless res://studio/studio.tscn -- --root "D:/2.5D-Character-Studio" --m1-05-json "D:/2.5D-Character-Studio/runs/review-studio-2ccc5a77/no-flips.json" --check "D:/2.5D-Character-Studio/runs/m1-5-01/20261230-085953/codex_cases/no-flips"
& "D:\Godot_v4.7.2-stable_win64_console.exe" --path godot --headless res://studio/studio.tscn -- --root "D:/2.5D-Character-Studio" --m1-05-json "D:/2.5D-Character-Studio/runs/review-studio-2ccc5a77/incomplete.json" --check "D:/2.5D-Character-Studio/runs/m1-5-01/20261230-085953/codex_cases/incomplete"

# Chụp GUI thật với incomplete.json
& "D:\Godot_v4.7.2-stable_win64_console.exe" --path godot --resolution 1280x720 res://studio/studio.tscn -- --root "D:/2.5D-Character-Studio" --m1-05-json "D:/2.5D-Character-Studio/runs/review-studio-2ccc5a77/incomplete.json" --capture "D:/2.5D-Character-Studio/runs/m1-5-01/20261230-085953/screenshots_invalid"
```
- Tổng hợp kiểm thử & mã thoát: `runs/m1-5-01/20261230-085953/logs/m1_5_01_fix_verification_summary.log`
- Kiểm thử sạch & `RUN_STUDIO.bat`: `runs/m1-5-01/20261230-085953/studio_check.json`, `runs/m1-5-01/20261230-085953/bat_check/studio_check.json`
- Kết quả 3 tệp Codex & ca mở rộng: `runs/m1-5-01/20261230-085953/codex_cases/` (`no-total/`, `no-flips/`, `incomplete/`, `wrong-type/`, `contradiction/`, `valid-failed/`)
- Ảnh chụp GUI mới (`1280×720` & `1920×1080`):
  - `runs/m1-5-01/20261230-085953/screenshots_clean/` (`capture_report.json` + 9 PNG)
  - `runs/m1-5-01/20261230-085953/screenshots_invalid/` (`capture_report.json` + 8 PNG với `incomplete.json`)
  - `runs/m1-5-01/20261230-085953/screenshots_valid_failed/` (`capture_report.json` + 8 PNG với `missing-preset`)
- Log `unittest` và engine logs (10/10 file có `0` lỗi GDScript): `runs/m1-5-01/20261230-085953/logs/`
- Hồi quy M1-05 mới: `runs/m1-05/20261230-090300/m1_05_validation.json`
