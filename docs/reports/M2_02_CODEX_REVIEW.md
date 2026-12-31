# M2-02 · Nghiệm thu độc lập của Codex

**Đạt trong phạm vi cải thiện rig front. Mở M2-03 thử chuyển động liên tục.** Ưu tiên B ở vai kết hợp C ở tà sau, giữ B_full làm đối chứng. [Báo cáo Anti](M2_02_RESULT.md) · [Bảng đo lại](../../runs/review-m202-719c/run/m2_02_tables.md) · [Kiểm tra độc lập](../../runs/review-m202-719c/check.py) · [Kết quả](../../runs/review-m202-719c/check.log).

## Kiểm thử Godot

Dựng lại từ nguồn, chạy Godot 4.7.2 OpenGL. [117 ảnh tư thế](../../runs/review-m202-719c/run/export.log) từ 39 tư thế × 3 cấu hình, [50 ảnh nâng hạ tay](../../runs/review-m202-719c/run/sweep.log) trên 2 cấu hình, [7 ảnh khung lớn](../../runs/review-m202-719c/run/margin.log) và [kiểm tra giao diện](../../runs/review-m202-719c/run/ui.log) đều đạt. 217/217 PNG trong lượt chuẩn khớp SHA-256 bản giao, toàn bộ mục evaluation trùng, 40 hash bảo vệ không đổi. [123/123 unittest đạt](../../runs/review-m202-719c/tests.log).

Đã kiểm tổng trọng số 31 mesh, 6 bản vá đúng mask, không đảo mặt, suy biến, đỉnh mất trọng số hay biến đổi kép trong trace. Ảnh nghỉ, ảnh sau chu kỳ và ảnh chuẩn render khớp nhau. Các khung đối xứng khi nâng hạ tay khớp. Đây là thử từng tư thế, chưa đo phát liên tục qua AnimationPlayer.

**Kiểm tra bổ sung.** [64 ảnh tham chiếu](../../runs/review-m202-719c/extra.log) trên bản sao B+C, gồm toàn bộ 39 tư thế và 25 khung nâng hạ tay. Khung 808×1063 không có pixel alpha > 0 ngoài vùng 680×935. Sai khác nội vùng tối đa 6 pixel khi đổi viewport, không phải cắt ảnh. Khung mở rộng giữ tới 8.635 pixel alpha ≥128 bên ngoài khung cũ ở một khung hình. [Ảnh minh họa](../../runs/review-m202-719c/run/visuals/m2_02_expanded_frame_and_clip_rescue.png).

## Đường nối và viền

Tính lại bằng PNG Godot với mask M2-01, cùng ngưỡng alpha 128, khung cắt 349×887 tại (158,24). Số dưới đây chỉ cộng hai bên ở góc chung, không cộng các góc mới.

| Khớp | Trái trước → sau | Phải trước → sau | Tổng giảm | Hở lớn nhất ở dải di chuyển trong bộ góc mới |
|---|---:|---:|---:|---:|
| Khuỷu 25° | 35 → 23 | 44 → 28 | 35,4% | 5 px |
| Cổ tay 20° | 55 → 44 | 45 → 36 | 20% | 15 px |
| Gối 18° | 64 → 14 | 36 → 19 | 67% | 3 px |

[Dải kiểm tra khớp](../../runs/review-m202-719c/run/visuals/m2_02_joints_before_after_M201_vs_M202.png) được ước lượng theo trung bình biến đổi hai xương. Không kết luận kín hoàn toàn từ chú thích ảnh. Còn hở cổ tay, mảng xám ở nách. Dịch tà sau 9 px vẫn hở 45 px ở B+C so với 43 px ở B_full.

[Viền trên nền tối](../../runs/review-m202-719c/run/visuals/m2_02_residual_and_rear_hem_closeups.png). 232/343 pixel dư được gán lại, 111 pixel chưa đủ căn cứ được giữ riêng. Ghép lớp không mất, không trùng pixel. Tổng pixel mảnh rời theo chỉ số trên 25 pose chung B+C giảm 295 → 54. Vùng đùi trái dang 20° còn 2/54 vị trí có alpha, bên phải còn 19/32. Chỉ số này bao gồm cả lớp khác che vào, không xác định chính xác số vệt đứng yên. Dải sáng thuộc chính lớp đùi vẫn di chuyển cùng chân và còn thấy trên nền tối.

## Tái lập

Chạy lệnh trong [báo cáo Anti](M2_02_RESULT.md) với thư mục mới thay run_1, sau đó kiểm tra mở rộng bằng bản sao bundle. Dùng cùng thứ tự thư mục như [lượt Codex](../../runs/review-m202-719c/run/m2_02_manifest.json). Đặt biến $d là đường dẫn tuyệt đối thư mục cha của run.

```powershell
Copy-Item "$d/run/bundle" "$d/ref_bundle" -Recurse
$q = Get-Content "$d/ref_bundle/poses.json" -Raw -Encoding utf8 | ConvertFrom-Json
$s = Get-Content "$d/ref_bundle/codex_sweep_poses.json" -Raw -Encoding utf8 | ConvertFrom-Json
foreach ($pose in $s.poses) { $pose.id = 'extra_' + $pose.id }
$q.poses += $s.poses
[IO.File]::WriteAllText("$d/ref_bundle/extreme_ref_poses.json", ($q | ConvertTo-Json -Depth 30))
& 'D:\Godot_v4.7.2-stable_win64_console.exe' --path godot --windowed --resolution 240x240 res://m2_02_rig_front.tscn -- "$d/ref_bundle" --verify-ref-margin "$d/extra"
Copy-Item runs/review-m202-719c/check.py $d
.\.venv\Scripts\python.exe -B -X utf8 "$d/check.py"
```
