# MV-05 · Nghiệm thu độc lập của Codex

**Đạt phạm vi thử nghiệm A/B/C. Mở M2-01 gắn xương front.** Chưa thay chuẩn M1. Dùng B ở vai làm đối chứng chính. Giữ C để thử tà sau cùng B. Chưa xác nhận cấu hình kết hợp tốt hơn trên mọi chuyển động.

## Tái lập

[Đầu ra chạy lại](../../runs/review-mv05-87ca/run/mv05_manifest.json) · [Mã kiểm tra](../../runs/review-mv05-87ca/check.py) · [Log đo lại](../../runs/review-mv05-87ca/check.log) · [116/116 unittest](../../runs/review-mv05-87ca/tests.log) · [Báo cáo Anti](MV_05_RESULT.md).

Chạy lại CPU từ đầu, sau đó Godot 4.7.2 headless trên ba thư mục riêng. 389/389 PNG trùng SHA-256. 29 tệp bảo vệ khớp hash. Tách 1.585 pixel tà sau front và 5.055 pixel A-pose, ghép lại đúng RGBA, không trùng. 20 bản vá khớp mask được phép. Godot kiểm tra 7 lớp × 5 tư thế × 2 chế độ × 3 nhánh, 210/210 đạt gồm 42 ảnh nghỉ kiểm trong bộ nhớ và 168 ảnh động lưu đĩa. Không đổi pixel bảo vệ, không tạo thêm lỗ trong vùng đo.

## So sánh

Số pixel hở cộng theo khung, càng thấp càng tốt. A tách tà chưa bù, B bù một ảnh, C thêm tham chiếu hình dáng. Mỗi dòng dùng vùng đo riêng.

| Phép thử | A | B | C |
|---|---:|---:|---:|
| Godot front, 7 lớp, dịch ±9 px và xoay ±6° | 26.940 | 18.630 | 16.032 |
| Trong đó hai bắp tay | 2.839 | 1.465 | 1.527 |
| Trong đó xoay/dịch riêng tà sau | 2.376 | 298 | 517 |
| Hai vai front nâng 10° ngoại tuyến | 795 | 402 | 443 |
| Hai vai front nâng 25° ngoại tuyến | 1.508 | 770 | 676 |
| Hai vai A-pose nâng 10° ngoại tuyến | 2.730 | 1.031 | 1.195 |
| Hai vai A-pose nâng 25° ngoại tuyến | 5.299 | 2.288 | 1.895 |
| Sau đùi front dang 20°, hai bên ngoại tuyến | 2.373 | 747 | 0 |

C giảm 40,5% so với A và 13,9% so với B trong tổng Godot, chủ yếu nhờ chuyển động tà trước và đùi. Đừng suy ra mọi lớp đều tốt hơn. A-pose chỉ kiểm tra ngoại tuyến. Godot m1.gd ghép ảnh bằng CPU trên từng lớp riêng, chưa kiểm tra chuỗi xương hay biến dạng có trọng số.

## Đính chính về tác dụng của tham chiếu

- [Vai và nách](../../runs/mv-05/20261230-mv05-final/run_1/front_m1/visuals/front_m1_axilla_ABC.png). Thay tham số góc nghiêng bằng giới hạn trung tính u_bot=1, không dùng biên dạng nguồn, vẫn tái tạo đúng 8/8 mask C trên hai đích. Giới hạn vùng tiếp xúc ảnh đích đã chặn trước giới hạn từ góc nghiêng. Độ rộng từng lát được tính nhưng không tham gia đặt độ sâu. Khác biệt B/C ở vai có thể tái tạo bằng thay đổi quy tắc kích thước trên ảnh đích. Chưa chứng minh lợi ích của ảnh nghiêng cho vai.
- [Tà sau](../../runs/mv-05/20261230-mv05-final/run_1/front_m1/visuals/front_m1_rear_hem_ABC.png). Dịch thử mask lưng 10 px trong bộ nhớ làm thay đổi 1.738 pixel mask C trên front và 4.971 trên A-pose. Có ảnh hưởng thực từ hình dáng lưng. Hai góc nghiêng chưa trực tiếp định hình tà. Vùng thật bị che không có đáp án. Còn mép xám ở nách và khoảng trống khi dang đùi, dù vùng đo hẹp có thể về 0. Bảy ca che giả kiểm tra bộ tô chung B/C, không xếp hạng riêng chất lượng màu C. Sai số màu A-pose ở dải tà sau còn cao.
- Không chép màu từ lưng lên mặt lót. Không đổi bản vá đột ngột theo góc. Mọi thử nghiệm gắn xương phải đo lại chuyển động phối hợp.

## Lệnh tái lập tại thư mục gốc

```powershell
$env:PYTHONUTF8='1'
$env:ANALYSIS_DIR='runs/auto/benchmark/geometry-e4597eea'
$py='.\.venv\Scripts\python.exe'
$dir=Join-Path (Get-Location) ('runs/review-mv05-'+[guid]::NewGuid())
$out=Join-Path $dir 'run'
& $py -B scripts/mv05_multiview_recovery.py --out-dir $out --skip-godot
foreach ($name in 'A_split','B','C') {
  $b=Join-Path $out "godot_branches/branch_$name"
  & 'D:\Godot_v4.7.2-stable_win64_console.exe' --headless --path godot --log-file "$b/godot_viewer.log" res://m1.tscn -- $b --check *> "$b/godot_check.log"
  if ($LASTEXITCODE -ne 0) { throw $name }
}
& $py -B scripts/mv05_multiview_recovery.py --out-dir $out --verify-godot-only
Copy-Item runs/review-mv05-87ca/check.py -Destination $dir
& $py -B "$dir/check.py"
& $py -B -m unittest discover -s tests
```
