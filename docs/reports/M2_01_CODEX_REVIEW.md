# M2-01 · Nghiệm thu độc lập của Codex

**Đạt phần gắn xương thử nghiệm front. Mở M2-02 để xử lý đường nối và khung hình.** Chưa đạt mức xuất hoạt ảnh hoàn chỉnh. [Bản giao](M2_01_RESULT.md) · [Bảng chạy lại](../../runs/review-m201-c83a/run/m2_01_tables.md) · [Ảnh toàn thân](../../runs/review-m201-c83a/run/visuals/m2_01_skeleton_and_poses_overview.png).

## Kiểm chứng

- Dựng lại từ nguồn trên bản sao. Chạy [Godot 4.7.2 OpenGL](../../runs/review-m201-c83a/run/export.log) thật, 25 tư thế × 3 cấu hình. [Kiểm tra UI](../../runs/review-m201-c83a/run/ui.log) tự động đổi cấu hình, chọn tư thế, đổi nền, hiện mesh và đặt lại. 105/105 PNG trong lượt chuẩn trùng hash Anti, toàn bộ evaluation trùng. 36 hash bảo vệ giữ nguyên.
- [Mã tính độc lập](../../runs/review-m201-c83a/check.py) và [log](../../runs/review-m201-c83a/check.log). Dựng lại biến đổi từ cha tới con theo lệnh góc và dịch, đối chiếu từng xương với trace. Sai lệch vị trí lớn nhất 0,000633 px nếu làm tròn lên. 22 xương, 25 mesh gồm 17 gắn Skeleton2D và 8 gắn cứng. 2.439 đỉnh, 544 đỉnh chịu ảnh hưởng nhiều xương, 3.594 tam giác trong toàn bộ danh mục kể cả hai bản vá thay thế. Tổng trọng số từng đỉnh bằng 1 trong dung sai 0,00001. Tỷ số diện tích có dấu sau/trước ở các mesh hoạt động từ 0,686 đến 1,293. Không lật, suy biến, mất trọng số hay biến đổi kép.
- Thêm [chuỗi 25 khung](../../runs/review-m201-c83a/sweep/poses.json) trên bản sao, nội suy tuyến tính từ nghỉ lên dual_arm_combo theo 12 bước rồi hạ xuống, [75 ảnh Godot](../../runs/review-m201-c83a/sweep.log) trên ba cấu hình. 11 cặp góc trung gian trùng ảnh trên đường về ở mỗi cấu hình, đỉnh khớp pose chuẩn và nghỉ cuối khớp nghỉ đầu. Cảnh đặt lại biến đổi trước mỗi pose. Kết quả xác nhận khả năng tái tạo tư thế, chưa đánh giá trôi tích lũy của AnimationPlayer khi phát dài.
- [Unittest](../../runs/review-m201-c83a/tests.log) đạt 120/120.

## Quyết định cho M2-02

Dùng B ở vai kết hợp C ở tà sau làm ứng viên chính, giữ B_full đối chứng. Khi dang hai đùi riêng 20°, hở trong vùng đo sau đùi cộng hai bên là 2.470 / 754 / 0 px theo A / B / B+C. Cả hai cấu hình có bù còn 779 px hở vai khi nâng riêng 25° cộng hai bên, so với 770 px B ngoại tuyến MV-05. Khi dịch tà +9 px, B còn 43 px, B+C còn 45 px. Không suy rộng 0 px sau đùi thành không còn khe hở trên nhân vật.

[Ảnh tay](../../runs/review-m201-c83a/run/visuals/m2_01_axilla_and_arm_closeups.png) và [ảnh chân](../../runs/review-m201-c83a/run/visuals/m2_01_thigh_hem_and_knee_closeups.png) cho thấy hở khuỷu 35–44 px, cổ tay 45–55 px, gối 36–64 px theo vùng đo, vệt viền đứng yên, mảng xám dưới nách và khung cắt mất bàn tay hoặc chân. Chỉ số cắt biên hiện đếm điểm chạm mép 1 px, không đo số pixel bị mất ngoài khung. Vùng bảo vệ khi chuyển động chỉ kiểm tra tóc và mặt đục. Cần tách rõ nguồn viền trước khi thay đổi residual.

## Tái lập trên thư mục mới từ gốc dự án

```powershell
$env:ANALYSIS_DIR='runs/auto/benchmark/geometry-e4597eea'
$env:PYTHONUTF8='1'
$py='.\.venv\Scripts\python.exe'
$g='D:\Godot_v4.7.2-stable_win64_console.exe'
$d=Join-Path (Get-Location) ('runs/review-m201-'+[guid]::NewGuid())
& $py -B scripts/m2_01_rig_front.py --out-dir "$d/run" --prepare-only
& $g --path godot --windowed --resolution 240x240 res://m2_rig_front.tscn -- "$d/run/bundle" --export-check "$d/run/godot_renders"
& $g --path godot --windowed --resolution 1100x900 res://m2_rig_front.tscn -- "$d/run/bundle" --check-ui
& $py -B scripts/m2_01_rig_front.py --out-dir "$d/run" --verify-godot-only
Copy-Item "$d/run/bundle" "$d/sweep" -Recurse
Copy-Item runs/review-m201-c83a/sweep/poses.json "$d/sweep/poses.json"
& $g --path godot --windowed --resolution 240x240 res://m2_rig_front.tscn -- "$d/sweep" --export-check "$d/sweep_frames"
Copy-Item runs/review-m201-c83a/check.py $d
& $py -B "$d/check.py"
& $py -B -m unittest discover -s tests
```
