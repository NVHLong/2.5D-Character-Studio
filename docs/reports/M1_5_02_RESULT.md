# Báo cáo kết quả M1.5-02 · Chỉnh điểm xoay và lưu bản làm việc trong Studio

- **Trạng thái:** `CHỜ DUYỆT` (đã hoàn tất đợt sửa 2 lỗi hộp thoại bảo vệ thay đổi chưa lưu theo review Codex `review-pivot-ad960360` — xem mục 7 bên dưới)
- **Giai đoạn:** M1.5-02 (Chọn lớp trên ảnh, chỉnh điểm xoay thử, hoàn tác/làm lại, lưu phiên bản riêng và mở lại đúng vị trí trong Godot Studio)
- **Thư mục bằng chứng M1.5-02:** `runs/m1-5-02/20261230-091938/` (tách hoàn toàn khỏi thư mục làm việc người dùng `runs/studio-projects/`)
- **Thư mục hồi quy M1-05 mới:** `runs/m1-05/20261230-092600/`
- **Môi trường:** Windows 11, CPU ngoại tuyến, Godot Engine `v4.7.2.stable.official.ed1daf0bf` (`gl_compatibility`), Python `3.12.10` (`.venv`).

---

## 1. Cách sử dụng M1.5-02 trong Studio

1. **Mở Studio:** Chạy `RUN_STUDIO.bat` (giữ nguyên cảnh mặc định `res://analysis.tscn` trong `godot/project.godot`, giữ đủ 4 loại tài sản trong đó chỉ `Character` có dữ liệu).
2. **Chọn lớp trực tiếp trên ảnh (Lớp tĩnh, chế độ 1 khung):**
   - Nhấp chuột trái (`< 5 px`) vào pixel nhìn thấy trên nhân vật để chọn lớp trên cùng theo thứ tự ghép `z_order` và kênh `alpha`; cây lớp bên trái tự đồng bộ, đường biên lớp được đánh dấu viền xanh ngọc và cột phải hiện tên lớp cùng tọa độ pixel nguồn vừa nhấp.
   - Tôn trọng trạng thái ẩn/hiện và xem riêng (`Riêng`). Nhấp vào nền trong suốt hoặc vùng dư (`residual.png`) sẽ báo rõ ở cột phải và giữ nguyên lớp đang chọn.
   - Kéo chuột trái `≥ 5 px` (khi không bấm trúng tâm xoay) hoặc kéo chuột giữa/phải để di chuyển ảnh; lăn bánh xe hoặc bấm `+`/`−`/`100%`/`Vừa khung` để phóng to/thu nhỏ; bật/tắt `Lớp phủ` để đối chiếu ảnh ghép thuần RGBA không có lớp phủ.
3. **Chỉnh điểm xoay thử:**
   - Với `front`: chỉnh được đủ **18 điểm xoay** đọc từ `parts` trong `metadata.json`.
   - Với `crossed`: chỉ chỉnh được duy nhất **`rear_hem`**; 21 lớp tĩnh khác khóa nhập số và thông báo rõ phạm vi.
   - Kéo trực tiếp tâm xoay màu xanh ngọc (bán kính bắt `11 px`) hoặc nhập trực tiếp tọa độ nguyên `X`, `Y` trong biên canvas nguồn (`0..348 × 0..886` với `front`, `0..328 × 0..886` với `crossed`); không ép tâm phải nằm trong vùng alpha của lớp.
   - Thẻ `CHỈNH ĐIỂM XOAY THỬ` hiển thị tâm gốc, tâm đang chỉnh, độ lệch `(Δx, Δy)`, nút `Hoàn tác` (`Ctrl+Z`), `Làm lại` (`Ctrl+Y` / `Ctrl+Shift+Z`), `Đặt lại điểm` và `Đặt lại cả mẫu`. Mỗi lần kéo chuột là đúng 1 bước hoàn tác. Dữ liệu `front` và `crossed` được lưu độc lập theo từng mẫu.
4. **Lưu bản mới, mở lại và bảo vệ dữ liệu chưa lưu:**
   - Bấm `Lưu bản mới` (`Ctrl+S`) để ghi JSON phiên bản hóa vào `runs/studio-projects/<YYYYMMDD-HHMMSS>-<sample>-vNNN/workspace.json` (tuyệt đối không ghi đè nguồn M1 hay phiên bản đã lưu trước).
   - Bấm `Mở bản đã lưu` để nạp lại JSON sau khi kiểm tra đủ lược đồ, loại tài sản, mẫu, ID nguồn, mã băm `metadata.json`, kích thước canvas, danh sách lớp (chặn thiếu/trùng/lạ) và tọa độ trong ảnh; nếu tệp lỗi, báo rõ tệp & trường lỗi và giữ nguyên phiên đang làm.
   - Khi còn thay đổi chưa lưu (`*`), chuyển mẫu, mở bản khác hoặc đóng cửa sổ đều mở hộp thoại cảnh báo (`Lưu bản mới & tiếp tục` / `Tiếp tục không lưu` / `Hủy`).
5. **Phân biệt bản chỉnh với bản chuẩn:**
   - Khi mẫu có điểm xoay lệch chuẩn (kể cả đã lưu), thẻ M1-05 và chế độ Chuyển động M1-04 đều gắn cảnh báo vàng rõ ràng: **bản điểm xoay đang chỉnh chưa được kiểm chứng; ảnh chuyển động M1-04 và kết quả M1-05 chỉ áp dụng cho bản chuẩn gốc.**

---

## 2. Tệp thay đổi & bảo toàn dữ liệu cũ

### Tệp mới / đã sửa (chỉ trong `godot/studio/` và báo cáo)
1. `godot/studio/pivot_workspace.gd` *(mới)* — Quản lý phiên điểm xoay độc lập cho từng mẫu, hoàn tác/làm lại nguyên tử theo từng lần kéo, đặt lại điểm/toàn mẫu, lưu phiên bản không ghi đè (`studio-pivot-workspace.v1`), xác thực chặt khi mở lại.
2. `godot/studio/character_loader.gd` *(sửa)* — Bổ sung `source_id`, `metadata_sha256`, `pick_layer_at_pixel` (chọn theo `z_order` & `alpha`, tách `layer`/`residual`/`transparent`) và `build_layer_outline_image` (tạo ảnh viền lớp chọn).
3. `godot/studio/studio_canvas.gd` *(sửa)* — Bổ sung chuyển đổi tọa độ `image_pixel_to_screen` / `screen_to_image_pixel` chính xác ở mọi mức zoom/pan, tách biệt cử chỉ nhấp/kéo ảnh/kéo điểm xoay, vẽ viền lớp chọn, tâm gốc (vàng), tâm đang chỉnh (xanh ngọc), đường nối độ lệch và nhãn tọa độ, tắt sạch khi bỏ `Lớp phủ`.
4. `godot/studio/studio.gd` *(sửa)* — Tích hợp thẻ chỉnh điểm xoay, nút `Lưu bản mới` / `Mở bản đã lưu`, công tắc `Lớp phủ`, `FileDialog`, hộp thoại cảnh báo chưa lưu + chặn đóng cửa sổ khi chưa lưu, phím tắt `Ctrl+Z/Y/S`, cảnh báo phân biệt bản chỉnh với chuẩn trên thẻ M1-05 & M1-04, và bộ kiểm thử tự động M1.5-02 (`--check`, `--load-project`, `--verify-pivot`, `--capture-m1-5-02`).
5. `docs/reports/M1_5_02_RESULT.md` *(mới)* — Báo cáo này.

### Xác nhận bảo toàn mã băm nguồn & tệp cũ (100% không đổi)
- `godot/project.godot` (`sha256:9452e53ef304064f`), `godot/analysis.tscn` (`4ef6e4dbce93fa74`), `godot/m1.gd` (`88945cd1eb0a3b20`), `godot/m1_mesh.gd` (`bdc84378233c331e`).
- `runs/m1/latest.json` (`44614e814becf82b`).
- `runs/m1/20261229-175700-78967/front/metadata.json` (`59fe427310fdc39ff06cb9e4a9fe0e24d1aab6514946b26c056581b48ed2b758`).
- `runs/m1/20261229-175700-78967/crossed/metadata.json` (`33b8052f262e9683ded5f4660779dac499543b9a6f6d7f927a9e6873143cc120`).
- `runs/m1-05/20261230-081800/m1_05_validation.json` (`dba81d80a99d4398`).
- Thư mục `runs/studio-projects/` không bị ghi bởi các lượt kiểm thử tự động (`exists=False`).

---

## 3. Lệnh tái lập kiểm thử

```powershell
# 1. Kiểm thử tự động Godot headless (--check gồm cả M1.5-01 & M1.5-02)
& "D:\Godot_v4.7.2-stable_win64_console.exe" --path godot --log-file "D:\2.5D-Character-Studio\runs\m1-5-02\20261230-091938\logs\clean_check_engine.log" --headless res://studio/studio.tscn -- --root "D:/2.5D-Character-Studio" --check "D:/2.5D-Character-Studio/runs/m1-5-02/20261230-091938" --corrupt-m1 "D:/2.5D-Character-Studio/runs/m1-5-02/20261230-091938/corrupt_copies/corrupt_m1" --corrupt-m1-04 "D:/2.5D-Character-Studio/runs/m1-5-02/20261230-091938/corrupt_copies/corrupt_m1_04"

# 2. Xác minh mở lại sau khi khởi động lại tiến trình Godot mới (front & crossed)
& "D:\Godot_v4.7.2-stable_win64_console.exe" --path godot --headless res://studio/studio.tscn -- --root "D:/2.5D-Character-Studio" --sample front --load-project "D:/2.5D-Character-Studio/runs/m1-5-02/20261230-091938/tmp_projects/20261230-092314-front-v001/workspace.json" --verify-pivot front:left_upper_arm:261:191 --verify-out "D:/2.5D-Character-Studio/runs/m1-5-02/20261230-091938/restart_verify/front_verify.json"
& "D:\Godot_v4.7.2-stable_win64_console.exe" --path godot --headless res://studio/studio.tscn -- --root "D:/2.5D-Character-Studio" --sample crossed --load-project "D:/2.5D-Character-Studio/runs/m1-5-02/20261230-091938/tmp_projects/20261230-092314-crossed-v001/workspace.json" --verify-pivot crossed:rear_hem:125:458 --verify-out "D:/2.5D-Character-Studio/runs/m1-5-02/20261230-091938/restart_verify/crossed_verify.json"

# 3. Chụp ảnh trước/sau bằng thao tác chuột thật ở 1280x720 và 1920x1080
& "D:\Godot_v4.7.2-stable_win64_console.exe" --path godot --resolution 1280x720 res://studio/studio.tscn -- --root "D:/2.5D-Character-Studio" --capture-m1-5-02 "D:/2.5D-Character-Studio/runs/m1-5-02/20261230-091938/screenshots_m1_5_02"
& "D:\Godot_v4.7.2-stable_win64_console.exe" --path godot --resolution 1280x720 res://studio/studio.tscn -- --root "D:/2.5D-Character-Studio" --capture "D:/2.5D-Character-Studio/runs/m1-5-02/20261230-091938/screenshots_m1_5_01" --corrupt-m1 "D:/2.5D-Character-Studio/runs/m1-5-02/20261230-091938/corrupt_copies/corrupt_m1"

# 4. Hồi quy 3 tệp lỗi Codex M1.5-01, RUN_STUDIO.bat, unittest & RUN_M1_VALIDATION.bat
& "D:\Godot_v4.7.2-stable_win64_console.exe" --path godot --headless res://studio/studio.tscn -- --root "D:/2.5D-Character-Studio" --m1-05-json "D:/2.5D-Character-Studio/runs/review-studio-2ccc5a77/no-total.json" --check "D:/2.5D-Character-Studio/runs/m1-5-02/20261230-091938/codex_cases/no-total"
& "D:\Godot_v4.7.2-stable_win64_console.exe" --path godot --headless res://studio/studio.tscn -- --root "D:/2.5D-Character-Studio" --m1-05-json "D:/2.5D-Character-Studio/runs/review-studio-2ccc5a77/no-flips.json" --check "D:/2.5D-Character-Studio/runs/m1-5-02/20261230-091938/codex_cases/no-flips"
& "D:\Godot_v4.7.2-stable_win64_console.exe" --path godot --headless res://studio/studio.tscn -- --root "D:/2.5D-Character-Studio" --m1-05-json "D:/2.5D-Character-Studio/runs/review-studio-2ccc5a77/incomplete.json" --check "D:/2.5D-Character-Studio/runs/m1-5-02/20261230-091938/codex_cases/incomplete"
$env:SCAN_NO_PAUSE='1'; cmd /c "RUN_STUDIO.bat --check D:/2.5D-Character-Studio/runs/m1-5-02/20261230-091938/bat_check --corrupt-m1 D:/2.5D-Character-Studio/runs/m1-5-02/20261230-091938/corrupt_copies/corrupt_m1 --corrupt-m1-04 D:/2.5D-Character-Studio/runs/m1-5-02/20261230-091938/corrupt_copies/corrupt_m1_04"
$env:ANALYSIS_DIR='runs/auto/benchmark/geometry-e4597eea'; & .\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests -v
$env:SCAN_NO_PAUSE='1'; cmd /c "RUN_M1_VALIDATION.bat --out-dir runs\m1-05\20261230-092600"
```

---

## 4. Kết quả thực tế

### 4.1. Kiểm thử tự động M1.5-02 + M1.5-01 (`--check`)
- **Mã thoát:** `0` (`M1_5_01_STUDIO_CHECK_OK`), **9/9 nhóm kiểm tra đạt**, **20/20 ca hồi quy M1-05 đạt**, **6/6 nhóm con M1.5-02 đạt**, **0 lỗi GDScript** trên tất cả 8 engine log:
  1. `alpha_picking`: chọn đúng lớp trên ảnh thật `front` (`hair`, `left_upper_arm`), tôn trọng ẩn/hiện & xem riêng, giữ nguyên lựa chọn khi nhấp nền trong suốt `(0, 0)` và vùng dư `residual.png`, và kiểm chứng đúng thứ tự che khuất `z=9` trên `z=1`.
  2. `coord_zoom_pan_roundtrip`: chuyển đổi tọa độ 2 chiều chính xác tuyệt đối ở `0.5×`, `1.0×`, `2.25×` với 3 mức pan khác nhau.
  3. `front_drag_input_undo_redo_reset`: phân biệt kéo ảnh (pan không đổi lớp/tâm), kéo tâm xoay `left_upper_arm` từ chuẩn **`(245, 203)` → `(261, 191)`** (`Δ+16, -12`) trong đúng **1 bước hoàn tác**, nhập số ngoài vùng alpha `(10, 10)` vẫn hợp lệ trong canvas, kiểm thử hoàn tác/làm lại/đặt lại điểm/đặt lại cả mẫu đều khớp.
  4. `edited_disclaimer_and_overlay_off_rgba`: khi có chỉnh sửa, thẻ M1-05 hiện rõ `"CHƯA ĐƯỢC KIỂM CHỨNG"` và `"CHỈ áp dụng cho bản chuẩn"`; khi tắt `Lớp phủ`, ảnh ghép khớp từng byte RGBA với `reassembled.png`.
  5. `crossed_rear_hem_and_isolation`: hộp thoại cảnh báo chưa lưu bật đúng khi đổi mẫu đang dở; `crossed` chỉ cho sửa duy nhất `rear_hem` từ chuẩn **`(113, 470)` → `(125, 458)`** (`Δ+12, -12`), khóa `torso`/`weapon`; chuyển qua lại `front ↔ crossed` giữ riêng hoàn toàn tọa độ từng mẫu.
  6. `save_reload_and_invalid_reject`: lưu 2 phiên bản liên tiếp tạo 2 thư mục riêng (`v001`, `v002`) không ghi đè; từ chối đúng **7/7 tệp lỗi** (`wrong_source`, `wrong_sample`, `wrong_sha`, `wrong_type`, `missing_layer`, `duplicate_layer`, `out_of_bounds`) đồng thời giữ nguyên phiên `(261, 191)` đang làm; nạp lại tệp hợp lệ khôi phục đúng `(261, 191)`.
- **Mở lại sau khi khởi động lại tiến trình Godot mới (`--load-project` + `--verify-pivot`):**
  - `front`: `left_upper_arm` nạp lại đúng `(261, 191)`, `disclaimer_shown=true`, mã thoát `0`.
  - `crossed`: `rear_hem` nạp lại đúng `(125, 458)`, `disclaimer_shown=true`, mã thoát `0`.
- **Thời gian phản hồi:** Headless `--check`: mở `146.35 ms`, đổi mẫu `43.87–50.86 ms`, ghép 18 lớp `22.37 ms`. `RUN_STUDIO.bat --check` (GUI OpenGL): mã thoát `0`, mở `124.92 ms`, đổi mẫu `42.34–50.24 ms`, ghép 18 lớp `21.32 ms`.

### 4.2. Ảnh chụp GUI thật bằng thao tác chuột ở `1280×720` và `1920×1080`
- **Bộ ảnh M1.5-02 trước/sau (`screenshots_m1_5_02/`, 9 ảnh):** mã thoát `0`, `0` chồng lấn / `0` vượt biên; đã kiểm tra trực quan toàn bộ 9 ảnh:
  - `front`: trước (`1280x720_front_before_pivot.png`, `1920x1080_front_before_pivot.png` tại `(245, 203)`), sau kéo chuột (`1280x720_front_after_pivot_drag.png`, `1920x1080_front_after_pivot_drag.png` tại `(261, 191) Δ+16,-12` kèm đường nối tâm gốc–tâm mới và cảnh báo `CHƯA ĐƯỢC KIỂM CHỨNG`), và tắt lớp phủ (`1280x720_front_overlays_off.png`).
  - `crossed`: trước (`1280x720_crossed_before_rear_hem.png`, `1920x1080_crossed_before_rear_hem.png` tại `(113, 470)`), sau kéo chuột & lưu (`1280x720_crossed_after_rear_hem_edit.png`, `1920x1080_crossed_after_rear_hem_edit.png` tại `(125, 458) Δ+12,-12`).
- **Bộ ảnh hồi quy M1.5-01 (`screenshots_m1_5_01/`, 9 ảnh):** mã thoát `0`, `0` chồng lấn / `0` vượt biên ở cả `1280×720` và `1920×1080`.

### 4.3. Hồi quy 3 tệp lỗi Codex cũ, `unittest` và `RUN_M1_VALIDATION.bat`
- **3 tệp lỗi Codex (`runs/review-studio-2ccc5a77/`):** `no-total.json`, `no-flips.json`, `incomplete.json` đều trả mã **`1`**, `passed=false`, `m1_05_loaded=false`, `0` lỗi GDScript.
- **`unittest discover -s tests -v`** (`ANALYSIS_DIR=runs/auto/benchmark/geometry-e4597eea`): **82/82 đạt** trong `101.192s` (`exit code 0`).
- **`RUN_M1_VALIDATION.bat --out-dir runs\m1-05\20261230-092600`:** mã thoát `0`, `hard_gates_passed=true`, **`444/444` PNG**, **`2.410` tư thế**, **`0`** lật / **`0`** suy biến, **`0`** sai pixel gốc / vùng bảo vệ, **`5/5`** ca tiêm lỗi bị chặn.

---

## 5. Giới hạn giữ nguyên theo phạm vi M1.5-02

- Chỉ chỉnh điểm xoay thử trên lớp tĩnh cho `Character` (`front` 18 lớp, `crossed` duy nhất `rear_hem`); 3 loại tài sản `Creature`, `Object`, `Environment` vẫn `Chưa hỗ trợ`.
- Chưa gắn xương, chưa dựng chuyển động thời gian thực theo tâm xoay mới, chưa thay đổi ảnh nguồn hay chạy lại AI; ảnh M1-04 và kết quả M1-05 chỉ đại diện cho bản chuẩn gốc.
- Chưa mở M2 hay rig toàn thân.

---

## 6. Liên kết bằng chứng

- Tổng hợp kiểm thử & mã thoát: `runs/m1-5-02/20261230-091938/logs/m1_5_02_verification_summary.log`
- Kiểm thử tự động Studio (`--check`) & `RUN_STUDIO.bat`: `runs/m1-5-02/20261230-091938/studio_check.json`, `runs/m1-5-02/20261230-091938/bat_check/studio_check.json`
- Xác minh mở lại sau khởi động lại: `runs/m1-5-02/20261230-091938/restart_verify/front_verify.json`, `runs/m1-5-02/20261230-091938/restart_verify/crossed_verify.json`
- Ảnh chụp trước/sau M1.5-02 (`1280×720` & `1920×1080`): `runs/m1-5-02/20261230-091938/screenshots_m1_5_02/` (`m1_5_02_capture_report.json` + 9 PNG)
- Ảnh hồi quy M1.5-01 (`1280×720` & `1920×1080`): `runs/m1-5-02/20261230-091938/screenshots_m1_5_01/` (`capture_report.json` + 9 PNG)
- Hồi quy 3 tệp lỗi Codex: `runs/m1-5-02/20261230-091938/codex_cases/` (`no-total/`, `no-flips/`, `incomplete/`)
- Bản lưu thử & 7 tệp dự án lỗi kiểm thử: `runs/m1-5-02/20261230-091938/tmp_projects/`
- Log `unittest` và 8 engine logs: `runs/m1-5-02/20261230-091938/logs/`
- Hồi quy M1-05 mới: `runs/m1-05/20261230-092600/m1_05_validation.json`

---

## 7. Đợt bổ sung sửa bảo vệ thay đổi chưa lưu (theo review Codex `review-pivot-ad960360`)

- **Thư mục bằng chứng đợt sửa:** `runs/m1-5-02/20261230-094121/` (tách hoàn toàn khỏi `runs/studio-projects/`, `runs/m1-5-02/20261230-091938/` và không ghi vào `runs/review-pivot-ad960360/`)
- **Thư mục hồi quy M1-05 mới:** `runs/m1-05/20261230-094700/`
- **Tệp đã sửa:** `godot/studio/pivot_workspace.gd`, `godot/studio/studio.gd` và bổ sung mục 7 vào `docs/reports/M1_5_02_RESULT.md`.

### 7.1. Nguyên nhân và nội dung đã sửa
1. **Lỗi 1 — Mở tệp lỗi hoặc hủy hộp chọn tệp làm mất phiên đang làm:**
   - **Nguyên nhân:** `_on_unsaved_dialog_custom_action` trước đó gọi `discard_unsaved_changes(current_sample_id)` ngay khi chọn `"discard"` ở luồng `open_dialog` trước cả lúc chọn tệp và xác thực tệp.
   - **Đã sửa:** Bỏ hoàn toàn việc xóa phiên trước khi mở hộp chọn tệp. Nút tùy chọn trong ngữ cảnh mở tệp ghi rõ **`Mở tệp không lưu trước`** — chỉ mở `FileDialog`, giữ nguyên 100% tọa độ, lịch sử hoàn tác/làm lại, cờ chưa lưu và hiển thị UI. Phiên chỉ được thay thế **sau khi người dùng chọn tệp hợp lệ và `load_project_file` thành công**; nếu hủy `FileDialog` hoặc chọn tệp lỗi (`wrong_sha.json`...), toàn bộ phiên đang làm vẫn nguyên vẹn.
2. **Lỗi 2 — Đóng Studio khi nhiều mẫu (hoặc mẫu khác) chưa lưu chỉ lưu mẫu đang xem:**
   - **Nguyên nhân:** `NOTIFICATION_WM_CLOSE_REQUEST` kiểm tra `has_any_dirty()`, nhưng `_on_unsaved_dialog_save_and_continue()` chỉ gọi `save_current_workspace()` (lưu mẫu đang mở) rồi thoát.
   - **Đã sửa trong `pivot_workspace.gd` và `studio.gd`:**
     - Thêm `get_dirty_sample_ids()`, `save_all_dirty_versions()` và `discard_all_dirty_changes()` trong `pivot_workspace.gd` (kèm kiểm tra trước đường dẫn trỏ tới tệp thay vì thư mục để báo lỗi ghi sạch sẽ).
     - Chuyển mẫu: nút ghi rõ **`Giữ tạm & chuyển mẫu`** (giữ nguyên thay đổi của mẫu cũ trong bộ nhớ theo phạm vi từng mẫu); thanh trạng thái hiển thị thêm `Mẫu khác chưa lưu: <tên>` khi có mẫu nền chưa lưu.
     - Đóng cửa sổ (`NOTIFICATION_WM_CLOSE_REQUEST`): liệt kê đầy đủ mọi mẫu chưa lưu (ví dụ `front (1 điểm lệch chuẩn), crossed (1 điểm lệch chuẩn)`). Chọn **`Lưu tất cả & đóng`** gọi `save_all_dirty_workspaces()` lưu toàn bộ mẫu chưa lưu rồi mới thoát; nếu ghi lỗi hoặc người dùng bấm **`Hủy`**, **không thoát** và giữ nguyên toàn bộ thay đổi chưa ghi. Chỉ bỏ thay đổi khi người dùng chọn rõ **`Bỏ tất cả thay đổi & đóng`**.

### 7.2. Kết quả kiểm thử qua tín hiệu giao diện & hồi quy đợt sửa

| Ca kiểm thử | Cơ chế kích hoạt | Kết quả thực tế |
|---|---|---|
| Hủy ở hộp chọn tệp (`cancel_file_chooser`) | `open_project_btn.pressed` → `discard` → `open_file_dialog.canceled` | Đạt: giữ nguyên `(261, 191)`, `dirty=true`, `undo=true`, SpinBox & canvas không đổi |
| Mở tệp sai mã băm qua UI (`open_wrong_sha_via_ui`) | `open_project_btn.pressed` → `discard` → `file_selected(wrong_sha.json)` | Đạt: báo lỗi `metadata_sha256`, giữ nguyên `(261, 191)`, `dirty=true`, `undo=true` |
| Mở tệp hợp lệ qua UI (`open_valid_via_ui`) | `open_project_btn.pressed` → `discard` → `file_selected(valid)` | Đạt: nạp sạch `(261, 191)`, `dirty=false`, SpinBox = `261` |
| Hủy đóng cửa sổ (`cancel_close_keeps_dirty`) | `NOTIFICATION_WM_CLOSE_REQUEST` → `unsaved_dialog.canceled` | Đạt: không thoát, giữ nguyên `(263, 189)` và `dirty=true` |
| Chỉ mẫu khác chưa lưu (`close_other_sample_only_dirty`) | `front` chưa lưu, đang xem `crossed` sạch → Đóng → `confirmed` | Đạt: hộp thoại chỉ nêu `front`, lưu đúng 1 phiên bản `front`, `front_dirty=false`, `crossed_dirty=false` |
| Lỗi ghi khi đóng (`close_write_error_blocks_quit`) | `projects_dir` trỏ vào tệp chặn → Đóng → `confirmed` | Đạt: báo lỗi đường dẫn, **không thoát**, giữ nguyên cả `front (261,191)` & `crossed (125,458)` đều `dirty=true` |
| Hai mẫu chưa lưu khi đóng (`close_saves_both_dirty_samples`) | `front (261,191)` & `crossed (125,458)` chưa lưu → Đóng → `confirmed` | Đạt: lưu đủ **2 tệp** (`front` + `crossed`), `front_dirty=false`, `crossed_dirty=false` rồi thoát |
| Bỏ tất cả thay đổi & đóng (`close_discard_all_explicit`) | Hai mẫu chưa lưu → Đóng → `custom_action("discard")` | Đạt: bỏ đúng cả hai mẫu chưa lưu rồi thoát |
| Chạy lại đúng kịch bản `dialog.gd` của Codex (trên `--projects-dir` riêng) | `runs/review-pivot-ad960360/dialog.gd` | Đạt: `after failed open (261, 191) dirty=true undo=true`; đóng lưu cả `front` & `crossed` (`front_dirty=false crossed_dirty=false`) |

- **Mở lại cả 2 tệp lưu lúc đóng bằng 2 tiến trình Godot mới sau khởi động lại:**
  - `front`: `left_upper_arm` = `(261, 191)`, `disclaimer_shown=true`, mã thoát `0` (`restart_verify/close_front_verify.json`).
  - `crossed`: `rear_hem` = `(125, 458)`, `disclaimer_shown=true`, mã thoát `0` (`restart_verify/close_crossed_verify.json`).
- **Kiểm thử sạch & `RUN_STUDIO.bat`:**
  - Headless `--check`: mã thoát `0`, `9/9` nhóm đạt, `20/20` M1-05 regressions, `7/7` M1.5-02 subchecks, `8/8` ca dialog guard, mở `118.38 ms`, đổi mẫu `41.64–47.32 ms`, ghép 18 lớp `21.32 ms`.
  - `RUN_STUDIO.bat --check`: mã thoát `0`, mở `126.56 ms`, đổi mẫu `45.60–49.91 ms`.
- **Chụp ảnh & hồi quy đầy đủ:**
  - 9 ảnh M1.5-02 (`screenshots_m1_5_02/`) + 9 ảnh M1.5-01 (`screenshots_m1_5_01/`) ở `1280×720` và `1920×1080`: mã thoát `0`, `0` chồng lấn / `0` vượt biên / `0` lỗi GDScript trên toàn bộ 9 engine log.
  - 3 tệp lỗi Codex cũ (`no-total.json`, `no-flips.json`, `incomplete.json`): đều mã thoát `1`, `passed=false`, `m1_05_loaded=false`.
  - `unittest`: **82/82 đạt** trong `93.072s` (`exit code 0`).
  - `RUN_M1_VALIDATION.bat --out-dir runs\m1-05\20261230-094700`: mã thoát `0`, `hard_gates_passed=true`, **`444/444` PNG**, **`2.410` tư thế**, `0` lật / `0` suy biến, `0` sai pixel gốc / vùng bảo vệ, `5/5` ca tiêm lỗi bị chặn.

### 7.3. Bằng chứng đợt sửa (`runs/m1-5-02/20261230-094121/`)
- Tổng hợp kiểm thử & mã thoát: `runs/m1-5-02/20261230-094121/logs/m1_5_02_fix_verification_summary.log`
- Kiểm thử sạch & `RUN_STUDIO.bat`: `runs/m1-5-02/20261230-094121/studio_check.json`, `runs/m1-5-02/20261230-094121/bat_check/studio_check.json`
- Tái lập `dialog.gd` (không ghi vào thư mục Codex): `runs/m1-5-02/20261230-094121/codex_dialog_repro/` và `logs/codex_dialog_repro_engine.log`
- Xác minh mở lại qua tiến trình mới: `runs/m1-5-02/20261230-094121/restart_verify/close_front_verify.json`, `close_crossed_verify.json`
- Ảnh chụp GUI mới: `runs/m1-5-02/20261230-094121/screenshots_m1_5_02/`, `screenshots_m1_5_01/`
- Hồi quy 3 tệp Codex cũ, `unittest` & 9 engine logs (`0` lỗi GDScript): `runs/m1-5-02/20261230-094121/codex_cases/`, `logs/`
- Hồi quy M1-05 mới: `runs/m1-05/20261230-094700/m1_05_validation.json`
