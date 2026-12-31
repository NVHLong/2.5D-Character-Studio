# Nghiệm thu M2-03 · Cần sửa trước M2-04

Đã kiểm tra [bản Anti](../../runs/m2-03/20261230-m2-03-final/run_1/m2_03_tables.md) và chạy lại trên [bản sao độc lập](../../runs/review-m203-f472/run/m2_03_tables.md). Giữ M2-02 là mốc đã duyệt.

## Kết quả tái lập

Godot 4.7.2 OpenGL Intel Iris Xe, AnimationPlayer trên 22 xương và 31 mesh. Đã dựng lại bundle, chạy --run-anim-suite, --verify-ref-margin, --check-ui và --verify-godot-only theo [hướng dẫn Anti](M2_03_RESULT.md) với thư mục runs/review-m203-f472/run. [126 kiểm thử đạt](../../runs/review-m203-f472/tests.log). SHA-256 khớp 40 PNG bundle, 177 PNG suite và 4 PNG khung rộng. 37 tệp bảo vệ giữ nguyên.

Ba clip chạy 10 vòng mỗi tốc độ 30 và 60 FPS. Trôi vị trí giữa vòng 1 và 10 bằng 0 px. Ảnh giữa vòng, phát so với tua ở mốc thử và reset so với M2-02 đều khớp từng pixel trong cặp tương ứng. Dịch gốc xương ủng tối đa 0,1772 px. Không thấy đảo hoặc suy biến tam giác tại các mẫu kiểm tra, không thấy cắt khung ở bốn mẫu khung rộng. [Ảnh chuyển tiếp](../../runs/m2-03/20261230-m2-03-final/run_1/visuals/m2_03_transitions_and_B_vs_BC_sheet.png) còn viền sáng mặt trong đùi trên nền tối.

## Lỗi cần sửa

1. **Tay phải giật khi trở về idle.** Đo trực tiếp cả 22 xương mỗi bước bằng [probe.gd](../../runs/review-m203-f472/probe.gd) với cùng lịch gọi play trước advance như suite. Ở 60 FPS, khoảng dịch chuyển tay phải trước, trong và sau bước 157 lần lượt xấp xỉ 0,30 → 8,49 → 1,19 px với weight_shift và 0,23 → 4,68 → 0,23 px với arm_raise. Tay đảo chiều ngay sau cú nhảy ở arm_raise. Ở 30 FPS bước 79 của weight_shift đạt 9,748 px. Ảnh mỗi ba bước bỏ qua đúng bước này. Kiểm tra các track khác nhau giữa clip, nhất là vai, thân và pelvis. Chưa kết luận nguyên nhân. [Số liệu từng bước](../../runs/review-m203-f472/check.log).
2. **Duyệt nhầm báo cáo lỗi.** [Thử nghiệm cô lập](../../runs/review-m203-f472/fault2.py) giữ đủ PNG, thay riêng chỉ số idle_weight_idle thành 17 tam giác đảo và trượt 99 px. [CLI vẫn trả 0 và completed_godot_verified](../../runs/review-m203-f472/fault2.log). Đây là lỗi giả lập. validate_runtime_animation_report chỉ xét clips. finalize_m2_03_after_godot ghi thành công sau khi tính các chỉ số ảnh mà chưa chặn vi phạm. Khi rút toàn bộ ảnh chuyển tiếp trong ca thử riêng, bước tạo ảnh tổng hợp văng IndexError.
3. **Thiếu đối chứng tại khớp.** processing/m2_03_anim.py đoạn 666–705 đo biên, mảnh rời và ủng đứng yên. Đoạn 781 trở đi lấy tổng từ manifest cũ. Chưa chứng minh khe cổ tay ≤15 px khi chuyển động, chưa có bảng hồi quy mới 39 pose và 25 khung trên bản sao, hoặc phép đo xuyên lớp và vùng bảo vệ bám theo xương.
4. **Điểm nối gối cần phân loại lại.** Ở 60 FPS vận tốc có dấu left_shin là +10,05 → +10,05 → +41,41 °/s. Phép so vận tốc giữa với cực đại hai bên trong godot/m2_03_anim_front.gd bỏ lọt thay đổi ngay sau điểm nối. Vị trí vẫn lặp đúng. Tách đánh giá vận tốc khỏi độ trôi.

## Tái lập phép đo bổ sung

Từ gốc dự án dùng PowerShell sau khi đã dựng bundle. Probe chạy hai vòng và hai chuyển tiếp ở mỗi tốc độ, bổ sung cho suite 10 vòng. So sánh các pha chung cho sai số vị trí bằng 0 ở các clip riêng. Lịch đổi clip trước advance lệch một phần bước giữa hai tốc độ nên cần căn thời điểm trước khi quy sai khác chuyển tiếp cho Godot.

```powershell
$d = (Resolve-Path runs/review-m203-f472).Path
& D:\Godot_v4.7.2-stable_win64_console.exe --headless --path godot --log-file "$d/probe.log" --quit-after 4 --script "$d/probe.gd" -- "$d/run/bundle" "$d/trace.jsonl"
.\.venv\Scripts\python.exe -B -X utf8 "$d/check.py"
```

[Trace gốc](../../runs/review-m203-f472/trace.jsonl) và [mã đối chiếu](../../runs/review-m203-f472/check.py). Khi thử lại fault2.py dùng đích mới thay badmetrics để giữ bằng chứng cũ.
