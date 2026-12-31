# Báo cáo kết quả M1.5-03 · Xem thử chuyển động quanh điểm xoay đã chỉnh

- **Trạng thái:** `CHỜ DUYỆT`
- **Giai đoạn:** M1.5-03 (Sửa lưu/đóng từ tab chưa hỗ trợ và thêm chế độ `Thử điểm xoay` quay cứng 1 lớp trực tiếp trên Studio)
- **Thư mục bằng chứng M1.5-03:** `runs/m1-5-03/20261230-101309/` (tách hoàn toàn khỏi thư mục người dùng `runs/studio-projects/`)
- **Thư mục hồi quy M1-05 mới:** `runs/m1-05/20261230-101900/`
- **Môi trường:** Windows 11, CPU ngoại tuyến, Godot Engine `v4.7.2.stable.official.ed1daf0bf` (`gl_compatibility`), Python `3.12.10` (`.venv`).

---

## 1. Cách sử dụng M1.5-03 trong Studio

1. **Mở Studio:** Chạy `RUN_STUDIO.bat` (giữ nguyên cảnh mặc định `res://analysis.tscn` và đủ 4 loại tài sản).
2. **Đóng Studio an toàn từ mọi tab (kể cả tab chưa hỗ trợ):**
   - Khi có thay đổi chưa lưu ở phiên `Character` rồi chuyển sang `Creature`, `Object` hoặc `Environment`, đóng cửa sổ vẫn hiện hộp thoại `Lưu tất cả & đóng`, lưu đúng phiên `Character` theo `asset_type: "character"` của chính phiên đang sửa (không gán dữ liệu `Character` cho tab chưa hỗ trợ), và báo rõ lỗi + giữ nguyên phiên nếu gặp lỗi ghi.
3. **Chế độ `Thử điểm xoay` (quay cứng 1 lớp trực tiếp trên ảnh tĩnh):**
   - Chỉnh điểm xoay ở chế độ `Lớp tĩnh` (hoặc mở lại bản làm việc đã lưu qua `Mở bản đã lưu`), sau đó bấm **`Thử điểm xoay`** trên thanh chế độ (tách biệt hoàn toàn với `Lớp tĩnh` và `Chuyển động M1-04`).
   - Hỗ trợ đủ **18 lớp** của `front` và chỉ duy nhất **`rear_hem`** của `crossed` (21 lớp tĩnh khác của `crossed` khóa nút xoay và báo rõ phạm vi).
   - Dùng thanh kéo góc hai chiều (`-60° .. +60°`), ô nhập số độ `Góc (°)`, nút **`Về 0°`**, **`Phát thử`** (dao động qua lại) và **`Dừng`**.
   - Dùng hộp chọn **`Tâm đã chỉnh`** ↔ **`Tâm gốc chuẩn`** để so sánh trực tiếp A/B ở **cùng góc xoay, cùng mức zoom và cùng vị trí kéo ảnh**.
   - Hoạt động đồng thời với zoom/pan, ẩn/hiện lớp, `Riêng` (solo), nền sáng/tối và công tắc **`Lớp phủ`** (tắt `Lớp phủ` ở `0°` cho ảnh khớp từng byte RGBA với ảnh ghép tĩnh). Khi hình quay vượt khỏi khung canvas nguồn, Studio báo rõ số điểm biên vượt biên (`⚠ VƯỢT BIÊN`).
   - Góc thử và phát/dừng được giữ hoàn toàn độc lập: không làm thay đổi tọa độ điểm xoay, lịch sử hoàn tác, cờ chưa lưu hay định dạng `studio-pivot-workspace.v1`. Khi đổi mẫu, lớp, chế độ hoặc loại tài sản, Studio tự dừng phát và đặt góc về `0°`.

---

## 2. Tệp đã thêm mới / cập nhật & bảo toàn dữ liệu cũ

### Tệp thêm mới / sửa (chỉ trong `godot/studio/` và báo cáo)
1. `godot/studio/pivot_preview.gd` *(mới)* — Bộ quay cứng 1 lớp (`StudioPivotPreview`) trong hệ tọa độ ảnh nguồn (`+X` phải, `+Y` xuống, góc dương thuận chiều kim đồng hồ). Tiền tách `below` và `above` (gồm `residual.png`) để giữ nguyên thứ tự ghép `z_order`, alpha và các lớp khác; ở `0°` trả lại trực tiếp lớp gốc không nội suy lại; tính chính xác điểm biên vượt khung.
2. `godot/studio/pivot_workspace.gd` *(sửa)* — Lưu trường `asset_type` gắn vào từng phiên khi khởi tạo (`init_sample`) và dùng `asset_type` của chính phiên trong `save_all_dirty_versions()` / `save_new_version()`, độc lập với tab giao diện đang xem.
3. `godot/studio/studio_canvas.gd` *(sửa)* — Cập nhật texture tại chỗ (`left_tex.update(img)`) giảm cấp phát bộ nhớ khi phát thử trên CPU, và thêm lớp phủ tia góc + cung góc quay quanh tâm đang thử (`set_preview_angle_overlay`, tắt sạch khi bỏ `Lớp phủ`).
4. `godot/studio/studio.gd` *(sửa)* — Sửa `save_all_dirty_workspaces()` không còn chặn khi đóng từ tab chưa hỗ trợ và luôn báo lỗi khi ghi thất bại; bổ sung chế độ `Thử điểm xoay`, thanh điều khiển góc/phát thử/so sánh tâm gốc–tâm chỉnh, hiển thị cảnh báo phân biệt rõ bản thử trực tiếp với M1-04 & M1-05, cùng bộ kiểm thử tự động M1.5-03 và `--capture-m1-5-03`.
5. `docs/reports/M1_5_03_RESULT.md` *(mới)* — Báo cáo này.

### Bảo toàn nguồn & tệp cũ (100% không đổi)
- `godot/project.godot` (`9452e53ef304064f`), `godot/analysis.tscn` (`4ef6e4dbce93fa74`), `godot/m1.gd` (`88945cd1eb0a3b20`), `godot/m1_mesh.gd` (`bdc84378233c331e`), `runs/m1/latest.json` (`44614e814becf82b`).
- `runs/m1/20261229-175700-78967/front/metadata.json` (`59fe427310fdc39f`), `crossed/metadata.json` (`33b8052f262e9683`), `runs/m1-05/20261230-081800/m1_05_validation.json` (`dba81d80a99d4398`).
- `runs/studio-projects/` không bị ghi bởi các lượt kiểm thử (`exists=False`); không ghi vào thư mục review của Codex.

---

## 3. Lệnh tái lập kiểm thử

```powershell
# 1. Kiểm thử tự động Godot headless (--check gồm M1.5-01 + M1.5-02 + M1.5-03 + CPU benchmark)
& "D:\Godot_v4.7.2-stable_win64_console.exe" --path godot --log-file "D:\2.5D-Character-Studio\runs\m1-5-03\20261230-101309\logs\clean_check_engine.log" --headless res://studio/studio.tscn -- --root "D:/2.5D-Character-Studio" --check "D:/2.5D-Character-Studio/runs/m1-5-03/20261230-101309" --corrupt-m1 "D:/2.5D-Character-Studio/runs/m1-5-03/20261230-101309/corrupt_copies/corrupt_m1" --corrupt-m1-04 "D:/2.5D-Character-Studio/runs/m1-5-03/20261230-101309/corrupt_copies/corrupt_m1_04"

# 2. Tái lập đúng kịch bản other_tab.gd của Codex (trên --projects-dir riêng)
& "D:\Godot_v4.7.2-stable_win64_console.exe" --path godot --headless --script "D:\2.5D-Character-Studio\runs\review-pivot-7601ae45\other_tab.gd" -- --root "D:/2.5D-Character-Studio" --projects-dir "D:/2.5D-Character-Studio/runs/m1-5-03/20261230-101309/other_tab_repro"

# 3. Chụp ảnh giao diện thật ở 1280x720 và 1920x1080 (M1.5-03 + hồi quy M1.5-02 & M1.5-01)
& "D:\Godot_v4.7.2-stable_win64_console.exe" --path godot --resolution 1280x720 res://studio/studio.tscn -- --root "D:/2.5D-Character-Studio" --capture-m1-5-03 "D:/2.5D-Character-Studio/runs/m1-5-03/20261230-101309/screenshots_m1_5_03"
& "D:\Godot_v4.7.2-stable_win64_console.exe" --path godot --resolution 1280x720 res://studio/studio.tscn -- --root "D:/2.5D-Character-Studio" --capture-m1-5-02 "D:/2.5D-Character-Studio/runs/m1-5-03/20261230-101309/screenshots_m1_5_02"
& "D:\Godot_v4.7.2-stable_win64_console.exe" --path godot --resolution 1280x720 res://studio/studio.tscn -- --root "D:/2.5D-Character-Studio" --capture "D:/2.5D-Character-Studio/runs/m1-5-03/20261230-101309/screenshots_m1_5_01" --corrupt-m1 "D:/2.5D-Character-Studio/runs/m1-5-03/20261230-101309/corrupt_copies/corrupt_m1"

# 4. Kiểm thử RUN_STUDIO.bat, 3 tệp lỗi Codex cũ, unittest & RUN_M1_VALIDATION.bat
$env:SCAN_NO_PAUSE='1'; cmd /c "RUN_STUDIO.bat --check D:/2.5D-Character-Studio/runs/m1-5-03/20261230-101309/bat_check --corrupt-m1 D:/2.5D-Character-Studio/runs/m1-5-03/20261230-101309/corrupt_copies/corrupt_m1 --corrupt-m1-04 D:/2.5D-Character-Studio/runs/m1-5-03/20261230-101309/corrupt_copies/corrupt_m1_04"
& "D:\Godot_v4.7.2-stable_win64_console.exe" --path godot --headless res://studio/studio.tscn -- --root "D:/2.5D-Character-Studio" --m1-05-json "D:/2.5D-Character-Studio/runs/review-studio-2ccc5a77/no-total.json" --check "D:/2.5D-Character-Studio/runs/m1-5-03/20261230-101309/codex_cases/no-total"
& "D:\Godot_v4.7.2-stable_win64_console.exe" --path godot --headless res://studio/studio.tscn -- --root "D:/2.5D-Character-Studio" --m1-05-json "D:/2.5D-Character-Studio/runs/review-studio-2ccc5a77/no-flips.json" --check "D:/2.5D-Character-Studio/runs/m1-5-03/20261230-101309/codex_cases/no-flips"
& "D:\Godot_v4.7.2-stable_win64_console.exe" --path godot --headless res://studio/studio.tscn -- --root "D:/2.5D-Character-Studio" --m1-05-json "D:/2.5D-Character-Studio/runs/review-studio-2ccc5a77/incomplete.json" --check "D:/2.5D-Character-Studio/runs/m1-5-03/20261230-101309/codex_cases/incomplete"
$env:ANALYSIS_DIR='runs/auto/benchmark/geometry-e4597eea'; & .\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests -v
$env:SCAN_NO_PAUSE='1'; cmd /c "RUN_M1_VALIDATION.bat --out-dir runs\m1-05\20261230-101900"
```

---

## 4. Kết quả thực tế

### 4.1. Sửa đóng từ tab chưa hỗ trợ
- **Tái lập đúng `other_tab.gd` của Codex:** `tab=creature dirty=true` → `prompt=true` → `after save: dirty=false error=`, sinh tệp `20261230-101710-front-v001/workspace.json` với đúng `asset_type="character"`, `sample_id="front"`, mã thoát `0`.
- **Kiểm thử đủ cả 3 tab chưa hỗ trợ (`creature`, `object`, `environment`) + lỗi ghi từ `creature`:** cả 3 tab lưu đúng `asset_type="character"`, `dirty=false` và cho thoát; ca lỗi ghi báo rõ lỗi trên giao diện, chặn thoát và giữ nguyên `front` chưa lưu (`unsupported_tabs_close_save_and_error=true`).

### 4.2. Kiểm chứng toán học độc lập & chế độ `Thử điểm xoay` (`--check`)
- **Mã thoát:** `0`, **10/10** nhóm kiểm tra đạt, **0** lỗi GDScript trên cả 8 engine log:
  - **`front.left_upper_arm` (`(245, 203)` vs `(261, 191)`):** kiểm tra `0°`, `-25°`, `+25°`; điểm kiểm tra trong vùng đặc khớp công thức quay độc lập `P + R(θ)(S - P)`, tâm đứng yên (`dist < 0.0001`), chiều quay `+25°` thuận kim đồng hồ / `-25°` ngược kim đồng hồ, `0` pixel khác biệt ngoài vùng bắp tay trái trên 17 lớp còn lại, `0°` tắt lớp phủ khớp từng byte RGBA ở cả 3 trạng thái (đủ 18 lớp, ẩn `hair`, xem riêng `left_upper_arm`); chuyển A/B `Tâm gốc ↔ Tâm đã chỉnh` giữ nguyên góc `+25°`, `zoom=1.45` và `pan=(28, -19)` nhưng ảnh khác biệt rõ ràng.
  - **`crossed.rear_hem` (`(113, 470)` vs `(125, 458)`):** kiểm tra `0°`, `+20°` sau khi mở lại bản lưu `crossed`, khớp công thức quay độc lập, khác biệt rõ giữa tâm gốc và tâm chỉnh, `0°` khớp RGBA tĩnh, và xác nhận `torso` bị khóa điều khiển xoay.
  - **Tách biệt trạng thái, phát hiện vượt biên & mở lại bản lưu:** góc thử và phát/dừng không đổi tọa độ, lịch sử hoàn tác hay cờ chưa lưu; đổi lớp/mẫu/chế độ tự dừng phát và về `0°`; phát hiện chính xác vượt biên (`out_of_bounds=true`, `clipped_boundary_points > 0`); nạp lại bản lưu `front (261, 191)` và quay `+25°` cho kết quả khớp từng byte với bản chỉnh trực tiếp.
- **Hiệu năng và độ mượt trên CPU (60 khung liên tiếp: 30 khung `front.left_upper_arm` + 30 khung `crossed.rear_hem`):**
  - Trung bình: **`9.71 ms`** (~**`103.0 FPS`** ước tính) · `p50 = 13.64 ms` · `p95 = 15.28 ms` · `max = 16.05 ms` (nằm dưới ngưỡng `16.67 ms` của 60 FPS).
  - Mở Studio: `125.28 ms` (headless) / `127.95 ms` (`RUN_STUDIO.bat`); đổi mẫu: `41.89–55.32 ms`.

### 4.3. Ảnh chụp giao diện thật (`1280×720` & `1920×1080`) & hồi quy toàn dự án
- **Ảnh chụp M1.5-03 (`screenshots_m1_5_03/`, 10 ảnh):** mã thoát `0`, `0` chồng lấn / `0` vượt biên; đã kiểm tra trực quan toàn bộ 10 ảnh (`front` ở `0°`, `+25°` tâm chỉnh, `+25°` tâm gốc, `-25°` tâm chỉnh; `crossed.rear_hem` ở `+20°` tâm chỉnh & tâm gốc kèm cảnh báo vượt biên `122` / `92` điểm biên).
- **Ảnh chụp hồi quy M1.5-02 (9 ảnh) & M1.5-01 (9 ảnh):** đều mã thoát `0`, `0` chồng lấn / `0` vượt biên.
- **3 tệp lỗi Codex cũ (`no-total.json`, `no-flips.json`, `incomplete.json`):** đều trả mã **`1`**, `passed=false`, `m1_05_loaded=false`, `0` lỗi GDScript.
- **`unittest` (`ANALYSIS_DIR=runs/auto/benchmark/geometry-e4597eea`):** **82/82 đạt** trong `107.374s` (`exit code 0`).
- **`RUN_M1_VALIDATION.bat --out-dir runs\m1-05\20261230-101900`:** mã thoát `0`, `hard_gates_passed=true`, **`444/444` PNG**, **`2.410` tư thế**, `0` lật / `0` suy biến, `0` sai pixel gốc / vùng bảo vệ, `5/5` ca tiêm lỗi bị chặn.

---

## 5. Giới hạn giữ nguyên theo phạm vi M1.5-03

- Phép thử điểm xoay chỉ quay cứng 1 lớp độc lập quanh tâm đang chọn (không kéo theo lớp con/chuỗi xương, không mô phỏng vải mềm, không tự lấp khe hở).
- Chỉ `Character` có dữ liệu hoạt động (`front` 18 lớp, `crossed` duy nhất `rear_hem`); 3 loại tài sản còn lại giữ trạng thái `Chưa hỗ trợ`.
- Chế độ thử điểm xoay trực tiếp chưa được kiểm định như bản chuẩn; khung dựng sẵn M1-04 và báo cáo M1-05 chỉ áp dụng cho bản chuẩn gốc. Chưa mở M2 hay rig toàn thân.

---

## 6. Liên kết bằng chứng

- Tổng hợp kiểm thử & mã thoát: `runs/m1-5-03/20261230-101309/logs/m1_5_03_verification_summary.log`
- Kiểm thử tự động Studio (`--check`) & `RUN_STUDIO.bat`: `runs/m1-5-03/20261230-101309/studio_check.json`, `runs/m1-5-03/20261230-101309/bat_check/studio_check.json`
- Tái lập `other_tab.gd` của Codex: `runs/m1-5-03/20261230-101309/other_tab_repro/`, `logs/other_tab_repro_engine.log`
- Ảnh chụp GUI M1.5-03 (`1280×720` & `1920×1080`): `runs/m1-5-03/20261230-101309/screenshots_m1_5_03/` (`m1_5_03_capture_report.json` + 10 PNG)
- Ảnh hồi quy M1.5-02 & M1.5-01: `runs/m1-5-03/20261230-101309/screenshots_m1_5_02/`, `screenshots_m1_5_01/`
- Hồi quy 3 tệp lỗi Codex cũ, `unittest` & 8 engine logs (`0` lỗi GDScript): `runs/m1-5-03/20261230-101309/codex_cases/`, `logs/`
- Hồi quy M1-05 mới: `runs/m1-05/20261230-101900/m1_05_validation.json`
