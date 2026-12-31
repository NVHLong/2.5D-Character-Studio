# M2-03 · Nghiệm thu lại fix1

**Đạt phạm vi chuyển động liên tục trên front.** Thay kết luận [lượt đầu](M2_03_CODEX_REVIEW.md) đối với [fix1](../../runs/m2-03/20261230-m2-03-fix1/run_1/m2_03_manifest.json). Chuyển sang chuẩn bị M2-03B. Chưa mở M2-04.

## Tái lập độc lập

Dùng [quy trình Anti](M2_03_RESULT.md) với thư mục runs/review-m203-fix-91ab/run. Godot 4.7.2 OpenGL đã chạy suite, 39 pose + 25 khung, 4 ca khung rộng và UI. [Bảng đo lại](../../runs/review-m203-fix-91ab/run/m2_03_tables.md) · [So hash và trace](../../runs/review-m203-fix-91ab/aligned.log). Khớp 424 PNG gồm 40 bundle, 315 suite, 65 hồi quy kể cả ảnh chuẩn và 4 khung rộng. 38 tệp bảo vệ không đổi.

| Kiểm tra | Kết quả |
|---|---|
| Ba clip × hai tốc độ × 10 vòng | Trôi vị trí 0 px, phát và tua tại mốc thử khớp, reset khớp M2-02 |
| Tay phải ở bước 157 tại 60 FPS theo lịch thử cũ | Từ arm_raise về idle giảm 4,68 → 0,18 px. Từ weight_shift về idle giảm 8,49 → 1,23 px |
| Cửa sổ trở về idle trên lịch mới, lớn nhất mọi xương 30 / 60 FPS | Nâng tay 1,075 / 0,835 px. Đổi trọng tâm 4,892 / 2,329 px |
| Gối trái quanh điểm lặp 60 FPS | +6,12 / +6,12 / +10,59 / +10,59 °/s. Chuyển sang tư thế gập nhẹ, biên độ chuyển động đã thay đổi |
| Khớp và che khuất | Hở tối đa trong các mẫu cổ tay 15 pixel, gối 6 pixel. Hồi quy cùng mask khớp M2-02. Không phát hiện giao mới trong bốn mẫu nhóm được đo |
| Trượt gốc xương ủng | Tối đa 0,0025 px trong clip, 0,792 px khi chuyển. Chưa đo độ bám đế thật và biến dạng cổ ủng |

[Probe theo lịch cũ](../../runs/review-m203-fix-91ab/check.log) gọi play trước advance. [Probe căn thời điểm](../../runs/review-m203-fix-91ab/aligned.gd) gọi sau bước 0,6 và 2,6 giây như fix1. [Đối chiếu](../../runs/review-m203-fix-91ab/aligned.py) cho sai lệch vị trí 30/60 FPS ở pha chung bằng 0 trong clip riêng, tối đa 0,7255 và 1,9327 px trong hai chuỗi có blend. Chưa đồng nhất tuyệt đối khi chuyển clip. Theo dõi ở mốc sau.

[Ca âm](../../runs/review-m203-fix-91ab/fault.log) trên bản sao có 17 tam giác đảo và trượt 99 px đã bị từ chối với mã 1 và failed_validation. [Lần chạy đầu](../../runs/review-m203-fix-91ab/tests.log) dùng -X utf8 ở tiến trình cha gặp lỗi giải mã stderr của tiến trình con trên Windows. [5 bài M2-03](../../runs/review-m203-fix-91ab/utf8.log) và [128 bài toàn dự án](../../runs/review-m203-fix-91ab/full_utf8.log) đều qua khi đặt biến môi trường cho cả cây tiến trình.

```powershell
$env:PYTHONUTF8='1'
$env:ANALYSIS_DIR='runs/auto/benchmark/geometry-e4597eea'
.\.venv\Scripts\python.exe -B -m unittest discover -s tests
```

Mốc này chưa xác nhận chất lượng bề mặt dưới váy hay ủng. Viền sáng vẫn thấy trong vùng đùi. Nhánh lọc mặc định tắt. Xem [đặc tả M2-03B](../architecture/M2_03B_ACCEPTANCE.md).
