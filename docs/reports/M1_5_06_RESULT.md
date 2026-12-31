# Báo cáo kết quả M1.5-06 · Vẽ bổ sung và chỉnh mask từng lớp

- **Trạng thái:** **CHỜ DUYỆT**
- **Thời gian hoàn thành:** 2026-12-30
- **Thư mục bằng chứng M1.5-06:** `runs/m1-5-06/20261230-113954/`
- **Thư mục kiểm định M1-05 mới:** `runs/m1-05/20261230-114312/`
- **Phạm vi thực hiện:** Mở rộng Studio hiện có (`RUN_STUDIO.bat` / `godot/studio/`) thêm chế độ **Vẽ lớp** (`paint`) cho `Character`, chạy hoàn toàn ngoại tuyến trên CPU với một ảnh (bốn góc là tham chiếu tùy chọn). Chưa mở M2, chưa tự tô, chưa sinh ảnh hay hợp nhất đa góc.

---

## 1. Tệp thay đổi / bổ sung

| Tệp | Thay đổi |
|---|---|
| `godot/studio/layer_paint_workspace.gd` *(mới)* | Mô-đun `StudioLayerPaintWorkspace` (`schema_version: "studio-layer-paint.v1"`): tách hoàn toàn lớp nét vẽ bổ sung (`paint_bytes`, RGBA8) và lớp mask độ che phủ không phá hủy (`mask_bytes`, mặc định 255) khỏi ảnh nguồn chuẩn M1; hỗ trợ 4 phép biến đổi không phá hủy (`brush` RGBA Porter-Duff Source-Over kể cả ngoài alpha cũ, `eraser` chỉ tẩy nét bổ sung và giữ nguyên pixel nguồn, `mask_hide` ẩn pixel nguồn không phá hủy, `mask_reveal` khôi phục pixel nguồn nguyên vẹn); nội suy nét kéo liên tục không đứt nét, hủy nét đang kéo (`cancel_stroke`), hoàn tác/làm lại theo từng nét, đặt lại lớp đích (có hoàn tác); lưu phiên bản di động kèm PNG đường dẫn tương đối + SHA-256 và xác thực chặt trước khi nạp. |
| `godot/studio/studio_canvas.gd` *(cập nhật)* | Thêm chế độ vẽ trực tiếp trên hệ tọa độ pixel nguồn (`set_paint_state`), phát tín hiệu `paint_stroke_started`/`moved`/`ended`/`canceled` và `eyedropper_picked`; khóa vẽ tuyệt đối khi đang kéo khung nhìn (chuột giữa/phải hoặc giữ `Space`), bấm chuột phải khi đang vẽ sẽ hủy nét; hiển thị vòng cọ khớp chính xác bán kính × mức thu phóng. |
| `godot/studio/character_loader.gd` *(cập nhật)* | Khi ghép lớp có `has_paint_edits == true`, dùng `blend_rect` (hòa trộn alpha chuẩn cho nét bán trong suốt) trong khi lớp chuẩn không sửa tiếp tục dùng `blit_rect_mask` giữ khớp từng byte RGBA với M1. |
| `godot/studio/pivot_preview.gd` *(cập nhật)* | Khóa bộ nhớ đệm hình học theo phiên bản sửa (`layer_rev`) để lớp vừa vẽ/chỉnh mask luôn cập nhật ngay khi xoay, và dùng `blend_rect` cho lớp có `has_paint_edits == true` trong khi giữ nguyên `blit_rect_mask` cho ảnh chuẩn. |
| `godot/studio/studio.gd` *(cập nhật)* | Thêm chế độ **Vẽ lớp** (`paint`) vào thanh trên, lối mở trực tiếp từ kết quả **Phân tích hở** (`Vẽ sửa vùng thiếu →`) và nút quay lại kiểm tra (`Thử xoay kiểm tra →`); hiển thị rõ hệ tọa độ vẽ chuẩn `0°`, phân biệt **Lớp đích nhận nét** với **Lớp đang thử xoay**, hỗ trợ xem riêng (`Solo`), `Gốc ↔ Chỉnh`, `4 góc ↔ Chỉnh`, bật/tắt `Vùng gợi ý` (không chép màu gợi ý vào ảnh hay khi hút màu), xác nhận khi `Đặt lại lớp đích`, bật/tắt `Áp dụng bản vẽ & mask đã chỉnh` + nút `Trước ↔ Sau sửa` trong `Thử điểm xoay`, hợp nhất bảo vệ thay đổi chưa lưu cho **cả 3 loại dữ liệu** (`điểm xoay` + `bộ 4 góc/prompt` + `vẽ & chỉnh mask`), cùng bộ kiểm thử `--check`, `--verify-paint` và chụp ảnh thật `--capture-m1-5-06`. |
| `docs/reports/M1_5_06_RESULT.md` *(cập nhật)* | Báo cáo nghiệm thu M1.5-06. |

Không sửa mô hình, `godot/project.godot`, trình xem cũ, dữ liệu chuẩn (`runs/m1/*`, `runs/m1-04/*`, `runs/m1-05/20261230-081800/`), các thư mục `runs/review*` của Codex hay thư mục người dùng (`runs/studio-projects/`, `runs/studio-four-views/`, `runs/studio-gap-exports/`, `runs/studio-layer-paint/` đều không tồn tại).

---

## 2. Cách sử dụng

1. **Mở chế độ Vẽ lớp:**
   - Từ `Lớp tĩnh`: bấm nút chế độ **Vẽ lớp** trên thanh trên.
   - Hoặc từ `Thử xoay` sau khi phân tích vùng hở: bấm nút **Vẽ sửa vùng thiếu →** ở thẻ `PHÂN TÍCH VÙNG THIẾU KHI XOAY`. Studio tự lưu lớp phủ gợi ý M1.5-05, đưa khung xem về **hệ tọa độ ảnh nguồn chuẩn `0°`**, ghi rõ `Lớp đích nhận nét` tách biệt với `Lớp đang thử xoay`.
2. **Chọn lớp đích và kiểu xem:**
   - Nhấp chọn bất kỳ lớp nào ở cây lớp bên trái làm **Lớp đích nhận nét** (ví dụ chọn `Thân trên (torso)` nằm dưới `Bắp tay trái (left_upper_arm)` để vá khe nách mà không chạm vào lớp tay).
   - Dùng nút **Riêng** để xem riêng lớp đích; chuyển kiểu xem ở thanh trên khung xem: `Bản chỉnh (0°)`, `Gốc ↔ Chỉnh`, hoặc `4 góc ↔ Chỉnh` (nếu đã nạp ảnh tham chiếu ở mục 4 góc nhìn); bật/tắt **Vùng gợi ý**.
3. **Công cụ vẽ & chỉnh mask (cột phải):**
   - **Cọ màu:** vẽ màu RGBA (chọn màu & alpha bằng ô màu RGBA, bán kính `1..40 px`, độ đậm `5..100%`), vẽ được ra ngoài alpha cũ trong biên canvas.
   - **Hút màu:** hút màu RGBA trực tiếp từ ảnh nhân vật sạch (loại trừ hoàn toàn màu lớp phủ gợi ý) và tự chuyển về `Cọ màu`.
   - **Tẩy nét:** chỉ tẩy nét vẽ bổ sung trên `paint_img`, giữ nguyên pixel ảnh nguồn.
   - **Ẩn nguồn / Hiện nguồn:** chỉnh mask không phá hủy lên pixel ảnh nguồn; có thể hiện lại nguyên vẹn bất cứ lúc nào.
   - **Thao tác chuột & phím tắt:** Kéo chuột trái để vẽ liên tục; kéo chuột phải/giữa hoặc giữ `Space` để kéo khung nhìn (khóa vẽ); bấm chuột phải hoặc `Esc` khi đang vẽ để hủy nét; `Ctrl+Z` / `Ctrl+Shift+Z` / `Ctrl+Y` để hoàn tác/làm lại theo từng nét; bấm **Đặt lại lớp đích (có xác nhận)...** để đặt lại riêng lớp đang chọn.
4. **Kiểm tra sau sửa & lưu phiên bản:**
   - Bấm **Thử xoay kiểm tra →** để quay lại `Thử điểm xoay` ở đúng lớp xoay, góc và tâm trước đó; bật/tắt ô **Áp dụng bản vẽ & mask đã chỉnh** (tắt sẽ khớp từng byte RGBA với bản chuẩn trước sửa); bấm **Trước ↔ Sau sửa** để xem riêng số pixel `Nghi thiếu`, `Cần xem xét`, `Vừa lộ nền` và `Vượt biên` trước/sau.
   - Bấm **Lưu bản mới** (`Ctrl+S`) để ghi phiên bản mới tách riêng trong `runs/studio-layer-paint/<version_id>/layer_paint.json` kèm `layers/*_paint.png`, `*_mask.png` (đường dẫn tương đối). Khi đổi mẫu, mở tệp khác hoặc đóng Studio (kể cả từ tab `Creature`/`Object`/`Environment`), hộp thoại bảo vệ đồng thời cả 3 loại thay đổi: điểm xoay, bộ 4 góc/prompt và vẽ & chỉnh mask.

---

## 3. Kết quả kiểm thử và đối chiếu

### 3.1. Hình thử tổng hợp có đáp án (`synthetic_ground_truth_paint_mask = true`)
Đã kiểm chứng trên ảnh tổng hợp `64×64` gồm 2 lớp (`lower` dưới, `upper` trên) đối chiếu từng byte RGBA & SHA-256:
- **Vẽ ngoài alpha cũ (`1a`):** vẽ RGBA `(200, 50, 80, 255)` lên vùng trong suốt `(50, 50)` của `lower` khớp chính xác pixel đích, **0** pixel thay đổi ngoài phạm vi cọ, và SHA-256 lớp `upper` giữ nguyên tuyệt đối.
- **Alpha bán trong suốt (`1b`):** vẽ bán trong suốt `50%` màu `(240, 20, 20, 255)` lên pixel nguồn `(40, 120, 180, 255)` cho kết quả hòa trộn Porter-Duff đúng chuẩn (`~140, 70, 100, 255`).
- **Phân biệt Tẩy nét với Ẩn nguồn (`1c`, `1d`):** dùng `eraser` xóa sạch nét vẽ tại `(15, 15)` trả về đúng pixel nguồn `(40, 120, 180, 255)`; dùng `mask_hide` hạ alpha về `0` rồi `mask_reveal` khôi phục lại đúng `(40, 120, 180, 255)` từng byte.
- **Tô sát biên & thứ tự z-order lớp nằm dưới (`1e`):** nét tại góc `(0, 0)` khớp đúng trong biên canvas; nét vẽ lên `lower` ở vùng nằm dưới `upper` `(25, 20)` vẫn bị `upper` `(220, 160, 60, 255)` che đúng thứ tự ghép.
- **Hủy nét, Hoàn tác, Làm lại, Đặt lại lớp (`1f`):** hủy nét giữ nguyên SHA-256 trước nét; hoàn tác hết trả lại chính xác SHA-256 lớp nguồn gốc; làm lại khôi phục nét; đặt lại lớp đưa về sạch và vẫn hoàn tác được.

### 3.2. Kiểm thử chuột thật, ảnh nhân vật thật (`front` & `crossed`) & mở lại tiến trình mới
- **`front.left_upper_arm` (`-25°`, tâm chỉnh `(261, 191)`):**
  - Mở từ `Phân tích hở` → chọn lớp đích `Thân trên (torso)` (tách biệt với lớp xoay `left_upper_arm`), phóng to `2.2×` và kéo khung nhìn `(24, -32)`:
  - Hút màu ngay vùng có lớp phủ gợi ý lấy đúng màu áo sạch (`#717b76`), không chép màu đỏ `#ff4060` của lớp phủ.
  - Kéo chuột phải pan khung nhìn: **0** pixel bị vẽ nhầm.
  - Kéo nét chuột trái liên tục trên `torso` (`1.993 px` painted, `left_upper_arm` giữ nguyên `0` sửa đổi, tổng thời gian xử lý trọn thao tác kéo nét + dựng lại giao diện `479,38 ms` trên CPU headless).
  - Quay lại `Thử điểm xoay` (`-25°`): số pixel nghi thiếu chỗ nối giảm từ **1.104 px → 278 px** (`1.029 px` được lớp `torso` mới vẽ che kín); tắt ô `Áp dụng bản vẽ & mask đã chỉnh` khớp từng byte RGBA với ảnh trước sửa; hoàn tác nét làm mới ngay số liệu về đúng `1.104 px`.
  - *(Lưu ý: đây chỉ là số đo hình học 2D trước/sau sửa, không tự suy diễn đẹp hơn chỉ vì số pixel giảm.)*
- **`crossed.rear_hem` (`+20°`, tâm chỉnh `(125, 458)`):** vẽ bổ sung lên `rear_hem` → số pixel nghi thiếu chỗ nối cập nhật từ **970 px → 838 px**, lớp chuẩn trên đĩa giữ nguyên mã băm.
- **Lưu không ghi đè, từ chối tệp hỏng & mở lại trên tiến trình Godot mới sau khi di chuyển thư mục:**
  - Lưu 2 lần tạo riêng `v001` và `v002`; nạp tệp bị sửa `paint_sha256` bị từ chối và giữ nguyên phiên đang làm (`1.993 px`).
  - Di chuyển vật lý thư mục `20261230-114108-front-paint-v001` sang `runs/m1-5-06/20261230-113954/moved_paint_test/relocated_paint/` (xóa đường dẫn cũ) và chạy tiến trình Godot mới với `--load-paint` + `--verify-paint` → **`M1_5_06_VERIFY_PAINT_OK` (`passed: true`, `diffs: []`, khớp SHA-256 `2d47c5f960...` và `1.993 px`)**.
- **Bảo vệ đồng thời cả 3 loại dữ liệu chưa lưu (`simultaneous_3way_unsaved_guard = true`):**
  - Chỉnh đồng thời điểm xoay (`front/left_upper_arm`), prompt (`four_views`), và nét vẽ (`torso`) → chuyển sang tab chưa hỗ trợ `Creature` → đóng với lỗi ghi `paint_dir` chặn thoát và giữ nguyên dữ liệu chưa lưu → khôi phục thư mục ghi và bấm `Lưu tất cả & đóng` từ tab `Creature` ghi đủ 3 bản riêng biệt (`pivot`, `four_views`, `layer_paint`) rồi thoát sạch.

### 3.3. Giao diện thực tế & hồi quy toàn hệ thống
| Bài kiểm tra | Kết quả |
|---|---|
| Godot headless `--check` | **ĐẠT 13/13** nhóm kiểm định (`0` `SCRIPT ERROR`, `0` `Parse Error`) |
| Giao diện thật M1.5-06 (`1280×720` & `1920×1080`) | **ĐẠT 6/6 ảnh** (`0` chồng lấn, `0` tràn khung, kiểm tra trực quan đầy đủ) |
| Hồi quy giao diện M1.5-01 / 02 / 03 / 04 / 05 | **ĐẠT 9/9, 9/9, 10/10, 6/6, 8/8** (`CAP_EXITS=0,0,0,0,0`) |
| Kịch bản bảo vệ prompt Codex (`prompts.gd`) | **ĐẠT** (`retained=true dirty=true`) |
| `RUN_STUDIO.bat --check` | **ĐẠT** (mã thoát `0`) |
| 3 tệp lỗi Codex (`no-total`, `no-flips`, `incomplete`) | **3/3 trả mã thoát `1`** |
| Python `unittest` (`ANALYSIS_DIR=runs/auto/benchmark/geometry-e4597eea`) | **82/82 ĐẠT** (`152,110s`) |
| `RUN_M1_VALIDATION.bat --out-dir runs\m1-05\20261230-114312` | **ĐẠT** (`hard_gates_passed: true`, **444/444 PNG** khớp từng byte, **2.410** tư thế, **0** lật, **0** suy biến, `faults_caught: true`) |
| Độ sạch thư mục người dùng & mã băm nguồn | `studio-projects`, `studio-four-views`, `studio-gap-exports`, `studio-layer-paint` đều `False`; 4 tệp nguồn `original.png`/`metadata.json` giữ nguyên SHA-256 gốc |

---

## 4. Lệnh tái lập

```powershell
# 1. Kiểm thử Godot headless toàn diện (13/13 bao gồm M1.5-06)
& 'D:\Godot_v4.7.2-stable_win64_console.exe' --headless --path 'd:\2.5D-Character-Studio\godot' 'res://studio/studio.tscn' -- --root 'd:\2.5D-Character-Studio' --check 'd:\2.5D-Character-Studio\runs\m1-5-06\20261230-113954\check' --corrupt-m1 'd:\2.5D-Character-Studio\runs\m1-5-06\20261230-113954\corrupt_m1' --corrupt-m1-04 'd:\2.5D-Character-Studio\runs\m1-5-06\20261230-113954\corrupt_m1_04' --projects-dir 'd:\2.5D-Character-Studio\runs\m1-5-06\20261230-113954\check\tmp_projects' --four-views-dir 'd:\2.5D-Character-Studio\runs\m1-5-06\20261230-113954\check\tmp_four_views' --gap-export-dir 'd:\2.5D-Character-Studio\runs\m1-5-06\20261230-113954\check\tmp_gap_exports' --paint-dir 'd:\2.5D-Character-Studio\runs\m1-5-06\20261230-113954\check\tmp_layer_paint'

# 2. Mở lại bản vẽ lớp trên tiến trình Godot mới sau khi di chuyển thư mục
& 'D:\Godot_v4.7.2-stable_win64_console.exe' --headless --path 'd:\2.5D-Character-Studio\godot' 'res://studio/studio.tscn' -- --root 'd:\2.5D-Character-Studio' --sample front --load-paint 'd:\2.5D-Character-Studio\runs\m1-5-06\20261230-113954\moved_paint_test\relocated_paint\layer_paint.json' --verify-paint 'd:\2.5D-Character-Studio\runs\m1-5-06\20261230-113954\check\tmp_layer_paint\paint_expected.json' --verify-out 'd:\2.5D-Character-Studio\runs\m1-5-06\20261230-113954\moved_paint_test\paint_reload_verify.json'

# 3. Chụp ảnh giao diện thật M1.5-06 ở 1280x720 và 1920x1080
& 'D:\Godot_v4.7.2-stable_win64_console.exe' --path 'd:\2.5D-Character-Studio\godot' 'res://studio/studio.tscn' -- --root 'd:\2.5D-Character-Studio' --capture-m1-5-06 'd:\2.5D-Character-Studio\runs\m1-5-06\20261230-113954\screenshots_m1_5_06' --paint-dir 'd:\2.5D-Character-Studio\runs\m1-5-06\20261230-113954\screenshots_m1_5_06\tmp_layer_paint'

# 4. Hồi quy RUN_STUDIO.bat, kịch bản prompt, Python unittest và M1-05
$env:SCAN_NO_PAUSE='1'; .\RUN_STUDIO.bat --check 'd:\2.5D-Character-Studio\runs\m1-5-06\20261230-113954\bat_check'
& 'D:\Godot_v4.7.2-stable_win64_console.exe' --headless --path 'd:\2.5D-Character-Studio\godot' -s 'd:\2.5D-Character-Studio\runs\review-views-95020e1b\prompts.gd' -- fresh
$env:ANALYSIS_DIR='runs/auto/benchmark/geometry-e4597eea'; .\.venv\Scripts\python.exe -m unittest discover -s tests -v
$env:SCAN_NO_PAUSE='1'; .\RUN_M1_VALIDATION.bat --out-dir runs\m1-05\20261230-114312
```

---

## 5. Giới hạn

- Việc vẽ bổ sung và chỉnh mask thực hiện trực tiếp trong **hệ tọa độ ảnh nguồn chuẩn `0°`** (hệ `+X` phải, `+Y` xuống) để đảm bảo chính xác từng pixel không bị nhòe nội suy; khi mở từ tư thế đang xoay, Studio đưa về `0°` kèm lớp phủ vùng gợi ý và hiển thị rõ tên lớp đích tách biệt với lớp đang xoay.
- Cọ vẽ mức cơ bản (đầu cọ tròn cứng có độ đậm alpha, chưa có độ mềm biên/feathering, lực nhấn bảng vẽ hay đối xứng tự động).
- Lịch sử hoàn tác tối đa `30` nét gần nhất trên mỗi mẫu nhằm giữ bộ nhớ CPU gọn nhẹ.
- Kết quả phân tích trước/sau sửa chỉ phản ánh số pixel hình học 2D trong phép quay cứng 1 lớp, không tự kết luận chất lượng mỹ thuật. M1-04 và M1-05 chỉ áp dụng cho ảnh chuẩn gốc, chưa áp dụng cho bản vẽ chỉnh và chưa mở M2.

---

## 6. Liên kết bằng chứng

- **Báo cáo kiểm thử headless (13/13):** [studio_check.json](../../runs/m1-5-06/20261230-113954/check/studio_check.json) | [headless_check.log](../../runs/m1-5-06/20261230-113954/logs/headless_check.log)
- **Kiểm chứng di chuyển thư mục & mở lại tiến trình mới:** [paint_reload_verify.json](../../runs/m1-5-06/20261230-113954/moved_paint_test/paint_reload_verify.json) | [relocated layer_paint.json](../../runs/m1-5-06/20261230-113954/moved_paint_test/relocated_paint/layer_paint.json) | [torso_paint.png](../../runs/m1-5-06/20261230-113954/moved_paint_test/relocated_paint/layers/torso_paint.png) | [paint_portable_reload.log](../../runs/m1-5-06/20261230-113954/logs/paint_portable_reload.log)
- **Ảnh chụp giao diện thực tế M1.5-06 (1280×720 & 1920×1080):** [m1_5_06_capture_report.json](../../runs/m1-5-06/20261230-113954/screenshots_m1_5_06/m1_5_06_capture_report.json)
  - [1280x720_front_paint_torso_with_hint.png](../../runs/m1-5-06/20261230-113954/screenshots_m1_5_06/1280x720_front_paint_torso_with_hint.png)
  - [1280x720_front_after_paint_neg25.png](../../runs/m1-5-06/20261230-113954/screenshots_m1_5_06/1280x720_front_after_paint_neg25.png)
  - [1280x720_front_paint_compare_orig.png](../../runs/m1-5-06/20261230-113954/screenshots_m1_5_06/1280x720_front_paint_compare_orig.png)
  - [1280x720_crossed_after_paint_pos20.png](../../runs/m1-5-06/20261230-113954/screenshots_m1_5_06/1280x720_crossed_after_paint_pos20.png)
  - [1920x1080_front_paint_torso_with_hint.png](../../runs/m1-5-06/20261230-113954/screenshots_m1_5_06/1920x1080_front_paint_torso_with_hint.png)
  - [1920x1080_front_after_paint_neg25.png](../../runs/m1-5-06/20261230-113954/screenshots_m1_5_06/1920x1080_front_after_paint_neg25.png)
- **Hồi quy & kiểm định hệ thống:**
  - [run_studio_bat_check.log](../../runs/m1-5-06/20261230-113954/logs/run_studio_bat_check.log)
  - [codex_prompts_repro_fresh.log](../../runs/m1-5-06/20261230-113954/logs/codex_prompts_repro_fresh.log)
  - [codex_3_fixtures.log](../../runs/m1-5-06/20261230-113954/logs/codex_3_fixtures.log)
  - [reg_cap_01.log](../../runs/m1-5-06/20261230-113954/logs/reg_cap_01.log) | [reg_cap_02.log](../../runs/m1-5-06/20261230-113954/logs/reg_cap_02.log) | [reg_cap_03.log](../../runs/m1-5-06/20261230-113954/logs/reg_cap_03.log) | [reg_cap_04.log](../../runs/m1-5-06/20261230-113954/logs/reg_cap_04.log) | [reg_cap_05.log](../../runs/m1-5-06/20261230-113954/logs/reg_cap_05.log)
  - [unittest.log](../../runs/m1-5-06/20261230-113954/logs/unittest.log)
  - [m1_05_validation.json](../../runs/m1-05/20261230-114312/m1_05_validation.json) | [m1_05_validation.log](../../runs/m1-5-06/20261230-113954/logs/m1_05_validation.log)
