# Báo cáo kết quả M1.5-04 · Tạo prompt và quản lý bốn góc nhìn cấp 1

- **Trạng thái:** **CHỜ DUYỆT**
- **Thời gian hoàn thành:** 2026-12-30
- **Thư mục bằng chứng M1.5-04:** `runs/m1-5-04/20261230-105035/`
- **Thư mục kiểm định M1-05 mới:** `runs/m1-05/20261230-110119/`
- **Phạm vi thực hiện:** Mở rộng Studio hiện có (`RUN_STUDIO.bat` / `godot/studio/`) thêm mục tùy chọn **4 góc nhìn** (`four_views`) cho loại tài sản `Character`, chạy hoàn toàn ngoại tuyến trên CPU. Không gọi API, không gửi ảnh, không điều khiển trình duyệt, không cài mô hình mới, không quét lại AI, không yêu cầu GPU mới, chưa mở M2.

---

## 1. Tệp thay đổi / bổ sung

| Tệp | Thay đổi |
|---|---|
| `godot/studio/four_views_workspace.gd` *(mới)* | Mô-đun `StudioFourViewsWorkspace` quản lý toàn bộ dữ liệu và nghiệp vụ ngoại tuyến của Bốn góc nhìn cấp 1 (`schema_version: "studio-four-views.v1"`): nạp ảnh PNG/JPG/JPEG/WebP có kiểm tra chữ ký định dạng & mã băm SHA-256, sinh mẫu prompt tiếng Việt cho bảng 2×2 và 4 góc riêng theo quy ước giải phẫu thống nhất, xuất TXT UTF-8, tách bảng 2×2 theo lề cắt & ánh xạ lại 4 ô, đổi chỗ/thay/gỡ liên kết (không xóa tệp gốc), đánh dấu `Đã xem xét`, chẩn đoán trùng ảnh / lệch tỷ lệ (>20%) / thiếu góc / hỏng liên kết, ghép ảnh lưới 2×2, lưu phiên bản di động bằng đường dẫn tương đối (`images/origin.png`, `images/slot_*.png`) và xác thực chặt trước khi mở lại. |
| `godot/studio/studio.gd` *(cập nhật)* | Tích hợp chế độ **4 góc nhìn** vào thanh chế độ trên (`Lớp tĩnh`, `Thử xoay`, `M1-04`, `4 góc nhìn`), bảng trái (Ảnh gốc riêng & nút chủ động `Dùng ảnh gốc làm góc Trước`, nhập bảng 2×2, đổi `Trái ↔ Phải` / `Trước ↔ Sau`, 4 ô góc nhìn kèm trạng thái & kích thước), khung xem trung tâm (`Lưới 2×2` / `Xem ô chọn` / `Gốc ↔ Ô chọn` hỗ trợ phóng to/thu nhỏ/kéo), thanh thao tác ô dưới (`Đã xem xét`, `Nhập / Thay`, `Liên kết lại`, `Gỡ liên kết`), bảng phải (`Tạo prompt ngoại tuyến`, xem trước/sửa/sao chép/xuất TXT UTF-8, ghi chú, chẩn đoán cảnh báo), hộp thoại xem trước & gán ô bảng 2×2, bảo vệ thay đổi chưa lưu hợp nhất cho cả `studio-pivot-workspace.v1` và `studio-four-views.v1` (kể cả khi cùng chưa lưu và khi đóng từ tab chưa hỗ trợ `Creature`/`Object`/`Environment`), cùng kiểm thử tự động `--check`, `--verify-four-views` và chụp ảnh thật `--capture-m1-5-04`. |
| `docs/reports/M1_5_04_RESULT.md` *(cập nhật)* | Báo cáo nghiệm thu M1.5-04. |

Không chỉnh sửa `godot/project.godot`, các trình xem cũ (`godot/m1.gd`, `godot/m1_mesh.gd`, `godot/analysis.tscn`), các mốc `runs/m1/*`, `runs/m1-04/*`, `runs/m1-05/20261230-081800/`, các thư mục `runs/review*` của Codex hay thư mục dữ liệu người dùng (`runs/studio-projects/` và `runs/studio-four-views/` đều không bị tạo hay ghi đè).

---

## 2. Cách sử dụng mục Bốn góc nhìn trong Studio

1. Chạy `RUN_STUDIO.bat` → chọn loại tài sản **Character** → chọn mẫu `Front` hoặc `Crossed` → bấm nút chế độ **4 góc nhìn** ở hàng 2 thanh trên.
2. **Ảnh gốc (cột trái, mục 1):** Mặc định nạp ảnh gốc chuẩn `original.png` của mẫu và giữ riêng, nguyên vẹn. Có thể bấm **Nhập ảnh gốc...** để dùng tệp cục bộ PNG/JPG/JPEG/WebP hoặc bấm **Gốc M1** để quay lại ảnh chuẩn. Studio **không** mặc định ảnh gốc là chính diện; chỉ khi người dùng chủ động bấm **Dùng ảnh gốc làm góc Trước**, một bản sao của ảnh gốc mới được gán vào ô `Trước`.
3. **Tạo prompt ngoại tuyến (cột phải):**
   - Chọn mẫu prompt: `Bảng 2×2 (đủ 4 góc)` hoặc từng góc riêng (`Trước`, `Sau`, `Nghiêng trái`, `Nghiêng phải`).
   - Điền **Đặc điểm cần giữ**, xem trước và chỉnh sửa trực tiếp văn bản prompt (bấm **Tạo lại mẫu** nếu muốn dựng lại từ mẫu chuẩn).
   - Bấm **Sao chép prompt** để đưa vào bảng tạm hoặc **Xuất TXT UTF-8** để lưu tệp văn bản. Người dùng tự đính kèm ảnh gốc cùng prompt này vào Google Flow hoặc công cụ ngoài.
4. **Nhập & quản lý 4 góc nhìn:**
   - **Quy ước trái/phải thống nhất** (hiển thị cả trên giao diện và trong mọi prompt): **Nghiêng trái = phía thân trái của nhân vật**, **Nghiêng phải = phía thân phải của nhân vật**.
   - Nhập từng ô: chọn ô bên trái (`Trước`, `Sau`, `Nghiêng trái`, `Nghiêng phải`) → bấm **Nhập / Thay** ở thanh dưới (hỗ trợ PNG, JPG/JPEG, WebP).
   - Nhập bảng 2×2: bấm **Nhập bảng 2×2 (xem trước & gán)...** → chỉnh lề cắt (px), kiểm tra ảnh xem trước 4 ô, gán lại đích từng ô (chặn trùng ô đích) rồi bấm **Áp dụng vào 4 ô** (bấm **Hủy** giữ nguyên dữ liệu cũ).
   - Đổi chỗ: bấm **Đổi Trái ↔ Phải** hoặc **Đổi Trước ↔ Sau**.
   - Kiểm tra & so sánh: chọn kiểu xem ở thanh công cụ khung xem (`Lưới 2×2`, `Xem ô chọn`, `Gốc ↔ Ô chọn`), phóng to/thu nhỏ (`Vừa khung`, `−`, `100%`, `+`), tích **Đã xem xét** cho từng ô, bấm **Gỡ liên kết** (chỉ gỡ khỏi Studio, không xóa tệp trên đĩa).
   - Xem cảnh báo ở thẻ **TRẠNG THÁI & CẢNH BÁO 4 GÓC**: tiến độ `0–4`, số ô đã xem xét, cảnh báo ảnh trùng nội dung (SHA-256), lệch tỷ lệ khung hình (>20%), thiếu góc hoặc thiếu/hỏng tệp liên kết.
5. **Lưu & mở lại phiên bản di động:**
   - Bấm **Lưu bản mới** (hoặc `Ctrl+S`) để lưu phiên bản mới vào `runs/studio-four-views/<version_id>/four_views.json` cùng thư mục `images/` bằng đường dẫn tương đối (`images/origin.png`, `images/slot_*.png`). Cho phép lưu cả bộ dở dang `0–3` góc.
   - Bấm **Mở bản đã lưu** để nạp lại; Studio xác thực toàn bộ lược đồ, mẫu, mã băm nguồn và ảnh trước khi thay phiên hiện tại. Nếu bản lưu chỉ bị thiếu/hỏng tệp ảnh ở một số ô, Studio báo chính xác ô và đường dẫn thiếu (giữ nguyên phiên cũ) và cung cấp nút **Mở bộ thiếu & liên kết lại** + nút **Liên kết lại** để khôi phục.
   - Khi đổi mẫu, mở phiên khác hoặc đóng ứng dụng (kể cả đang đứng ở tab `Creature`/`Object`/`Environment`), hộp thoại bảo vệ sẽ báo đầy đủ cả thay đổi **điểm xoay** và **bộ 4 góc nhìn** chưa lưu, lưu tách biệt hai lược đồ `studio-pivot-workspace.v1` và `studio-four-views.v1`, và chặn thoát nếu gặp lỗi ghi.

---

## 3. Kết quả kiểm thử và đối chiếu

### 3.1. Kiểm thử tự động Godot headless (M1.5-04 + hồi quy M1.5-01/02/03)
- **Kết quả:** Đạt **11/11** nhóm kiểm định (`passed: true`, `failures: []`, `0` `SCRIPT ERROR`, `0` `Parse Error`).
- **Tất cả 7/7 nhóm kiểm thử M1.5-04 đều ĐẠT** (dùng dữ liệu thử cục bộ có nhãn phân biệt 4 ô `TRƯỚC`, `SAU`, `NGHIÊNG TRÁI`, `NGHIÊNG PHẢI`, định dạng PNG/JPG/WebP, bảng 2×2, ảnh lệch tỷ lệ, ảnh hỏng và tệp `.txt` sai định dạng — không dùng ảnh lật):
  1. `single_image_and_origin`: chế độ một ảnh (`Lớp tĩnh`, `Thử xoay`, `M1-04`) chạy độc lập khi có 0 góc bổ sung; ảnh gốc giữ riêng; không tự gán ảnh gốc làm góc Trước; nhập ảnh gốc cục bộ & phục hồi `Gốc M1`; gán ảnh gốc làm góc Trước chỉ khi người dùng chủ động gọi.
  2. `offline_prompts_and_utf8_export`: kiểm tra đủ 5 mẫu prompt (`sheet_2x2`, `single_front`, `single_back`, `single_left_side`, `single_right_side`) có hướng dẫn đính kèm ảnh gốc, quy ước trái/phải giải phẫu, đặc điểm cần giữ, bố cục bảng 2×2 (thứ tự ô, khoảng trống, không chữ, không cắt), cảnh báo trung thực (không khẳng định bảo toàn 100%); xuất 5 tệp TXT UTF-8 và đọc lại khớp từng byte tiếng Việt có dấu; sao chép prompt chỉnh tay.
  3. `partial_and_full_4views_diagnostics`: lưu bộ dở dang 2 góc với đường dẫn tương đối; phát hiện cảnh báo ảnh trùng nội dung (SHA-256) và lệch tỷ lệ (>20%); nhập đủ 4 góc hỗn hợp PNG/JPG/WebP sạch cảnh báo thiếu góc/trùng ảnh.
  4. `sheet_2x2_split_remap_and_cancel`: xem trước tách 4 ô bảng 2×2; từ chối trùng ô đích trên cả UI và logic; bấm Hủy giữ nguyên 4 ô cũ; áp dụng ánh xạ lại tùy chỉnh (`Q0→Sau, Q1→Trước, Q2→Nghiêng phải, Q3→Nghiêng trái`) khớp đúng từng SHA-256.
  5. `swap_replace_unlink_and_error_preserve`: đổi `Nghiêng trái ↔ Nghiêng phải`; đánh dấu `Đã xem xét`; thử nhập tệp `.txt` sai định dạng, tệp `.png` hỏng và tệp không tồn tại đều bị chặn và giữ nguyên ô cũ; gỡ liên kết không xóa tệp nguồn trên đĩa.
  6. `missing_relink_and_structural_reject`: phát hiện chính xác ô `Sau` bị thiếu tệp `images/slot_back.png` khi mở bản hỏng (giữ nguyên phiên đang làm, hiện nút `Mở bộ thiếu & liên kết lại`); mở chế độ liên kết lại và khôi phục ô `Sau` về 4/4 sạch lỗi; từ chối tuyệt đối tệp sai cấu trúc / path traversal (`../escape.png`).
  7. `simultaneous_pivot_and_fv_guard`: sửa đồng thời điểm xoay (`front/left_upper_arm`) và bộ 4 góc nhìn; đổi mẫu báo đủ cả hai phần và Hủy giữ nguyên cả hai; chuyển sang tab `Creature` rồi đóng khi gặp lỗi ghi `four_views_dir` chặn thoát và bảo toàn dữ liệu chưa lưu; khắc phục đường dẫn và bấm `Lưu tất cả & đóng` từ tab `Creature` lưu đủ 2 bản riêng (`studio-pivot-workspace.v1` và `studio-four-views.v1`) rồi thoát sạch.
- **Mở lại trên tiến trình Godot mới sau khi di chuyển thư mục bản lưu:** Đã di chuyển vật lý thư mục `20261230-105348-front-4v-v001` sang đường dẫn mới `runs/m1-5-04/20261230-105035/moved_portable_test/relocated_bundle/` (thư mục cũ không còn tồn tại), chạy tiến trình Godot mới với `--load-four-views` + `--verify-four-views` → **`passed: true`, `diffs: []`**, khớp hoàn toàn `version_id`, `origin_content_sha256`, `content_sha256` & `file_sha256` của cả 4 ô, cờ `reviewed`, ghi chú tiếng Việt và toàn văn 1.347 ký tự prompt đã chỉnh.

### 3.2. Kiểm thử giao diện thực tế ở 1280×720 và 1920×1080
- **M1.5-04 (`--capture-m1-5-04`):** Đạt **6/6 ảnh** (`passed: true`, `47` điều khiển kiểm tra mỗi khung, `0` chồng lấn, `0` kích thước bằng 0, `0` tràn khung, xác nhận đọc lại bảng tạm Windows `clipboard_verified: true` khớp nguyên văn prompt tiếng Việt). Đã kiểm tra trực quan toàn bộ 6 ảnh: lưới 2×2 4 góc có nhãn, so sánh `Gốc ↔ Ô chọn`, hộp thoại xem trước & gán ô bảng 2×2, và trạng thái bộ dở dang 1/4 góc trên `crossed`.
- **Hồi quy giao diện các mốc trước:**
  - M1.5-01 (`--capture`): **9/9 ảnh ĐẠT** (mã thoát `0`).
  - M1.5-02 (`--capture-m1-5-02`): **9/9 ảnh ĐẠT** (mã thoát `0`).
  - M1.5-03 (`--capture-m1-5-03`): **10/10 ảnh ĐẠT** (mã thoát `0`).

### 3.3. Hồi quy hệ thống & đối chiếu mốc M1-05
| Bài kiểm tra | Kết quả | Đối chiếu mốc M1-05 / yêu cầu |
|---|---|---|
| `RUN_STUDIO.bat --check` | **ĐẠT** (mã thoát `0`, 11/11 checks) | Giữ nguyên toàn bộ bài thử Studio cũ + M1.5-04 |
| 3 tệp lỗi Codex (`no-total.json`, `no-flips.json`, `incomplete.json`) | **3/3 trả mã thoát `1`** | Chặn hoàn toàn báo cáo M1-05 hỏng |
| `unittest` với `ANALYSIS_DIR=runs/auto/benchmark/geometry-e4597eea` | **82/82 ĐẠT** (`94.035s`) | Khớp mốc nghiệm thu `82/82` |
| `RUN_M1_VALIDATION.bat --out-dir runs\m1-05\20261230-110119` | **ĐẠT** (`hard_gates_passed: true`) | Khớp **444/444 PNG** từng byte, đủ **2.410 tư thế**, **0** lật, **0** suy biến, `faults_caught: true`, khớp tuyệt đối mốc `runs/m1-05/20261230-081800/` |
| Độ sạch thư mục người dùng & mã băm nguồn | `runs/studio-projects`: `False`, `runs/studio-four-views`: `False` | `original.png` & `metadata.json` của `front`/`crossed` giữ nguyên SHA-256 gốc |

---

## 4. Lệnh tái lập

```powershell
# 1. Kiểm thử Godot headless toàn diện (kèm dữ liệu thử cục bộ có nhãn 4 ô)
& 'D:\Godot_v4.7.2-stable_win64_console.exe' --headless --path 'd:\2.5D-Character-Studio\godot' 'res://studio/studio.tscn' -- --root 'd:\2.5D-Character-Studio' --check 'd:\2.5D-Character-Studio\runs\m1-5-04\20261230-105035\check' --corrupt-m1 'd:\2.5D-Character-Studio\runs\m1-5-04\20261230-105035\corrupt_m1' --corrupt-m1-04 'd:\2.5D-Character-Studio\runs\m1-5-04\20261230-105035\corrupt_m1_04' --fv-test-inputs 'd:\2.5D-Character-Studio\runs\m1-5-04\20261230-105035\test_inputs' --projects-dir 'd:\2.5D-Character-Studio\runs\m1-5-04\20261230-105035\check\tmp_projects' --four-views-dir 'd:\2.5D-Character-Studio\runs\m1-5-04\20261230-105035\check\tmp_four_views'

# 2. Mở lại bộ bốn góc nhìn trong tiến trình Godot mới sau khi di chuyển thư mục bản lưu
& 'D:\Godot_v4.7.2-stable_win64_console.exe' --headless --path 'd:\2.5D-Character-Studio\godot' 'res://studio/studio.tscn' -- --root 'd:\2.5D-Character-Studio' --sample front --load-four-views 'd:\2.5D-Character-Studio\runs\m1-5-04\20261230-105035\moved_portable_test\relocated_bundle\four_views.json' --verify-four-views 'd:\2.5D-Character-Studio\runs\m1-5-04\20261230-105035\check\tmp_four_views\portable_expected.json' --verify-out 'd:\2.5D-Character-Studio\runs\m1-5-04\20261230-105035\moved_portable_test\portable_reload_verify.json'

# 3. Chụp ảnh giao diện thật M1.5-04 ở 1280x720 và 1920x1080
& 'D:\Godot_v4.7.2-stable_win64_console.exe' --path 'd:\2.5D-Character-Studio\godot' 'res://studio/studio.tscn' -- --root 'd:\2.5D-Character-Studio' --capture-m1-5-04 'd:\2.5D-Character-Studio\runs\m1-5-04\20261230-105035\screenshots_m1_5_04' --fv-test-inputs 'd:\2.5D-Character-Studio\runs\m1-5-04\20261230-105035\test_inputs'

# 4. Hồi quy RUN_STUDIO.bat, 3 tệp lỗi Codex, Python unittest và M1-05
$env:SCAN_NO_PAUSE='1'; .\RUN_STUDIO.bat --check 'd:\2.5D-Character-Studio\runs\m1-5-04\20261230-105035\bat_check'
$env:ANALYSIS_DIR='runs/auto/benchmark/geometry-e4597eea'; .\.venv\Scripts\python.exe -m unittest discover -s tests -v
$env:SCAN_NO_PAUSE='1'; .\RUN_M1_VALIDATION.bat --out-dir runs\m1-05\20261230-110119
```

---

## 5. Phạm vi giới hạn cấp 1

- Chỉ hoạt động cho loại tài sản **Character**; `Creature`, `Object`, `Environment` tiếp tục hiển thị `Chưa hỗ trợ`.
- Studio chỉ tạo văn bản hướng dẫn/prompt ngoại tuyến và quản lý bộ ảnh tham chiếu; không gọi API, không gửi ảnh, không mở trình duyệt và không tự đánh giá chất lượng ảnh sinh từ dịch vụ ngoài.
- Các ảnh bổ sung ở mục Bốn góc nhìn chỉ là **tham chiếu**: không tự động tách lớp, không sửa lớp tĩnh M1, không đổi tọa độ điểm xoay (`studio-pivot-workspace.v1`), không làm thay đổi khung chuyển động M1-04 hay kết quả kiểm định M1-05.
- Tách bảng 2×2 cấp 1 chia đều lưới 2×2 có tùy chọn cắt lề đối xứng theo pixel và cho gán lại 4 ô trước khi áp dụng; chưa tự phát hiện đường kẻ không đều hoặc tự cắt nhân vật bằng AI.
- Không cam kết công cụ tạo ảnh bên ngoài sẽ bảo toàn tuyệt đối thiết kế gốc; người dùng đối chiếu trực quan và tự đánh dấu `Đã xem xét`.

---

## 6. Liên kết bằng chứng

- **Báo cáo kiểm thử Godot headless:** [studio_check.json](../../runs/m1-5-04/20261230-105035/check/studio_check.json) | [headless_check.log](../../runs/m1-5-04/20261230-105035/logs/headless_check.log)
- **Kiểm chứng di chuyển thư mục & mở lại tiến trình mới:** [portable_reload_verify.json](../../runs/m1-5-04/20261230-105035/moved_portable_test/portable_reload_verify.json) | [relocated four_views.json](../../runs/m1-5-04/20261230-105035/moved_portable_test/relocated_bundle/four_views.json) | [portable_reload.log](../../runs/m1-5-04/20261230-105035/logs/portable_reload.log)
- **Prompt mẫu đã xuất (UTF-8 TXT):**
  - [prompt_front_sheet_2x2.txt](../../runs/m1-5-04/20261230-105035/check/tmp_four_views/exported_prompts/prompt_front_sheet_2x2.txt)
  - [prompt_front_single_front.txt](../../runs/m1-5-04/20261230-105035/check/tmp_four_views/exported_prompts/prompt_front_single_front.txt)
  - [prompt_front_single_back.txt](../../runs/m1-5-04/20261230-105035/check/tmp_four_views/exported_prompts/prompt_front_single_back.txt)
  - [prompt_front_single_left_side.txt](../../runs/m1-5-04/20261230-105035/check/tmp_four_views/exported_prompts/prompt_front_single_left_side.txt)
  - [prompt_front_single_right_side.txt](../../runs/m1-5-04/20261230-105035/check/tmp_four_views/exported_prompts/prompt_front_single_right_side.txt)
- **Ảnh chụp giao diện thực tế M1.5-04 (1280×720 & 1920×1080):** [m1_5_04_capture_report.json](../../runs/m1-5-04/20261230-105035/screenshots_m1_5_04/m1_5_04_capture_report.json)
  - [1280x720_front_fv_grid_4views.png](../../runs/m1-5-04/20261230-105035/screenshots_m1_5_04/1280x720_front_fv_grid_4views.png)
  - [1280x720_front_fv_compare_origin.png](../../runs/m1-5-04/20261230-105035/screenshots_m1_5_04/1280x720_front_fv_compare_origin.png)
  - [1280x720_front_fv_sheet_dialog.png](../../runs/m1-5-04/20261230-105035/screenshots_m1_5_04/1280x720_front_fv_sheet_dialog.png)
  - [1280x720_crossed_fv_partial.png](../../runs/m1-5-04/20261230-105035/screenshots_m1_5_04/1280x720_crossed_fv_partial.png)
  - [1920x1080_front_fv_grid_4views.png](../../runs/m1-5-04/20261230-105035/screenshots_m1_5_04/1920x1080_front_fv_grid_4views.png)
  - [1920x1080_front_fv_compare_origin.png](../../runs/m1-5-04/20261230-105035/screenshots_m1_5_04/1920x1080_front_fv_compare_origin.png)
- **Hồi quy & kiểm định hệ thống:**
  - [run_studio_bat_check.log](../../runs/m1-5-04/20261230-105035/logs/run_studio_bat_check.log)
  - [codex_3_fixtures.log](../../runs/m1-5-04/20261230-105035/logs/codex_3_fixtures.log)
  - [reg_cap_01.log](../../runs/m1-5-04/20261230-105035/logs/reg_cap_01.log) | [reg_cap_02.log](../../runs/m1-5-04/20261230-105035/logs/reg_cap_02.log) | [reg_cap_03.log](../../runs/m1-5-04/20261230-105035/logs/reg_cap_03.log)
  - [unittest.log](../../runs/m1-5-04/20261230-105035/logs/unittest.log)
  - [m1_05_validation.json](../../runs/m1-05/20261230-110119/m1_05_validation.json) | [m1_05_validation.log](../../runs/m1-5-04/20261230-105035/logs/m1_05_validation.log)
