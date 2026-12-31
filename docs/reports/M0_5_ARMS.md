# M0.5 · Phân vùng tay và ước lượng cổ tay

[Ảnh so sánh](../../runs/arms-04/comparison.png) · [Số liệu](../../runs/arms-04/comparison.json) · [Benchmark ban đầu](M0_5_MODEL_BENCHMARK.md)

Giữ M0.5. Thử nghiệm dùng lại cả năm ảnh để phát triển và chấm điểm. Các số dưới đây mô tả bộ ảnh này. Chưa có tập kiểm tra độc lập.

## Kết quả

| Ảnh | IoU tay cũ → mới | F biên cũ → mới | Sai số trái / phải cũ (px) | Sai số mới (px) |
|---|---|---|---|---|
| front | 0,8027 → 0,9194 | 0,9274 → 0,9916 | 25,7 / 14,9 | 3,1 / 4,1 |
| armor | 0,1603 → 0,7859 | 0,3304 → 0,6526 | 165,5 / 48,1 | 2,6 / 2,8 |
| cape | 0,3707 → 0,6350 | 0,5164 → 0,5223 | 81,3 / 71,6 | 4,4 / 13,9 |
| spear | 0,7163 → 0,8809 | 0,7807 → 0,8671 | 16,0 / 58,8 | 5,3 / 19,1 |
| crossed | 0,2672 → 0,6590 | 0,2370 → 0,5069 | Không chấm | Từ chối cả hai |

Trung vị sai số 8 cổ tay giảm từ 53,49 xuống 4,22 px. Báo cáo trước tính 53,45 px từ số đã làm tròn từng điểm. Lần này tính trực tiếp bằng tọa độ gốc và cùng mốc trong scripts/evaluate.py. Với dung sai 20 px trên ảnh cao 887 px, PCK tăng từ 2/8 lên 8/8. Có 8/10 cổ tay nhận ước lượng mới. Khi từ chối, phép chấm giữ điểm Pose cũ nếu có mốc đối chiếu. Hai cổ tay crossed vốn không có mốc.

| Các bước cộng dồn | IoU trung bình | F biên trung bình |
|---|---|---|
| Các đề xuất arm và hand trong runs/review | 0,4634 | 0,5584 |
| Thêm SAM với khung tay và điểm hướng dẫn | 0,6351 | 0,6404 |
| Thêm vùng bảo vệ cẳng tay | 0,6678 | 0,6589 |
| Thêm vùng bắp tay và tay áo | 0,7761 | 0,7081 |

Đây là phép đo mới cho vùng tay. Mức 0,9408 ở báo cáo cũ đo toàn thân. Mỗi ảnh có trọng số bằng nhau. Để chấm, lấy hợp các mask của hai tay, gồm bàn tay và phần trang phục bám theo tay. Các đa giác trong scripts/arm_marks.py đánh dấu gần đúng theo ảnh gốc sau khi đã xem kết quả cũ, loại giáp vai và vải rủ dài. Chúng chỉ dùng khi chấm. IoU bằng diện tích giao chia diện tích hợp. F biên là trung bình điều hòa của hai tỷ lệ điểm biên có điểm đối ứng cách tối đa 3 px theo khoảng cách Euclid. Biên trong lấy bằng phép co 3 × 3. Chỉ số gộp không kiểm tra được nhầm bên, tách ngón hoặc thứ tự che khuất.

## Cách chạy

Từ gốc dự án với các bộ 0.5.0 cục bộ đã kiểm tra và trọng số SAM cũ. Dùng thư mục mới mỗi lần.

```powershell
$python = '.\.venv\Scripts\python.exe'
$out = 'runs/arms-' + (Get-Date -Format yyyyMMdd-HHmmss)
& $python -m unittest discover -s tests -v
& $python -m processing.refine runs/review --out $out
& $python -m scripts.evaluate_arms runs/review $out
```

Bước refine chạy offline, dùng lại DINO và Pose đã lưu. SAM chạy CPU 4 luồng, OpenCV 1 luồng, seed 0. Trung bình thêm 2,49 giây/ảnh ở arms-04, gồm đọc dữ liệu và ghi mask, chưa tính khởi tạo model. Cảnh báo cấu hình sam2_video khi nạp Sam2Model vẫn xuất hiện. Chỉ chạy evaluate_arms trên đúng năm mẫu cũ.

Mỗi refinement.json lưu hash, khung, điểm dương và âm, mask riêng, điểm SAM, thời gian và cổ tay từ chối. Trường raw là điểm Pose gốc, seed là điểm tạm để gợi ý SAM và xy là ước lượng mới theo pixel. Các tệp này phục vụ nghiên cứu riêng. Viewer Godot vẫn mở analysis.json gốc.

1. Ghép hai mask hand khác nhau với hai bên theo khoảng cách đến cổ tay và khuỷu. Bỏ qua khi độ hiển thị thấp, hai cách ghép quá sát nhau hoặc khoảng cách quá lớn.
2. Xét cả khung arm dưới ngưỡng tạo mask 0,30 có chứa tâm bàn tay. Đặt điểm dương gần khuỷu và cẳng tay, điểm âm trong lòng bàn tay. Với mask cánh tay mới, tìm tâm vùng lân cận ngoài bàn tay trong bán kính 1,5 lần kích thước lớn nhất của bàn tay. Ước lượng cổ tay bằng trung bình 7% pixel bàn tay gần tâm đó nhất.
3. Thử khung hẹp cho bảo vệ cẳng tay và khung vai–khuỷu khi DINO bỏ sót bắp tay. Lưu đề xuất riêng, chỉ gộp để đo và hiển thị so sánh. Các ngưỡng trong processing/refine.py là tham số thử nghiệm.

## Hạn chế

- Armor còn lẫn giáp vai và có lỗ ở phần bắp tay. Thêm vùng bắp tay giúp IoU nhưng F biên giảm từ 0,6763 ở bước cẳng tay xuống 0,6526.
- Cape lẫn tóc và vải gần tay đưa ra. Sai số tay cầm giáo ở spear vẫn gần ngưỡng 20 px.
- Crossed còn thiếu một phần tay áo. Không có đủ bằng chứng xác định cổ tay và thứ tự hai tay.
- Chưa xử lý lỗi áo choàng trùng toàn thân hay xác minh phân vùng vũ khí. Không dùng các mask này để cắt lớp hoặc các điểm này để gắn xương tự động.
