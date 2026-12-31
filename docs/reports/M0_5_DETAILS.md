# M0.5 · Tay bắt chéo, áo choàng và vũ khí

[Ảnh đối chiếu](../../runs/details-3/comparison.png) · [Số đo](../../runs/details-3/comparison.json) · [Thử nghiệm tay trước đó](M0_5_ARMS.md) · [Bộ chuẩn](M0_5_MODEL_BENCHMARK.md)

Tiếp tục M0.5. Kết quả dưới đây dùng lại năm ảnh cùng sheet để phát triển và đánh giá. Các đa giác gần đúng do người đánh giá đặt theo ảnh gốc sau khi đã xem kết quả chuẩn. Chỉ scripts/evaluate_details.py đọc nhãn. Chưa có tập kiểm tra độc lập. Không dùng mask gộp làm lớp cắt hay suy ra thứ tự vẽ.

## So sánh vùng nhìn thấy

| Vùng | IoU trước → sau | F biên 3 px trước → sau |
|---|---|---|
| Hai tay, crossed | 0,6590 → 0,8294 | 0,5069 → 0,5788 |
| Áo choàng đỏ, cape | 0,2853 → 0,8192 | 0,2725 → 0,4819 |
| Áo choàng xanh, spear | 0,4927 → 0,7742 | 0,4164 → 0,5889 |

**Tay.** Dùng lại cách chấm và đa giác arms-04. IoU trung bình trên năm ảnh tăng từ 0,7761 lên 0,8101. Bốn ca còn lại giữ nguyên. Khi thứ tự ngang của hai cổ tay ngược với khuỷu và mask tay có vùng ngang đủ rộng, SAM nhận các khung và điểm dương, âm riêng trên ảnh cắt cục bộ. Đưa kết quả về canvas gốc. Giữ thêm đề xuất bàn tay yếu gần vùng giao để kiểm tra ngón tay. Hai mask cẳng tay cần nằm gần nhau và ít trùng nhau.

Ở crossed, IoU phần da nhìn thấy bên phải nhân vật đạt 0,9058 và bên trái 0,9023, giao nhau 0 pixel. Nhóm ngón tay đạt 0,7278. Đây là các phép đo mới theo scripts/detail_marks.py. Bản cũ chỉ có vùng gộp. Không suy ra cổ tay bị che từ đầu mút mask. Giữ cả hai trạng thái từ chối và front bằng null. Không chấm thêm cổ tay hay độ chính xác trước/sau.

**Áo choàng.** So sánh với hợp các đề xuất cape từ runs/review. Khi mask trùng toàn thân trên 90% IoU, lấy mẫu màu từ phần ngoài hai bên phía dưới và kiểm tra độ tương phản với vùng giữa. Với mask cục bộ, dùng màu của đề xuất làm mẫu. Lọc theo sắc độ và độ bão hòa, loại tóc, mặt, bàn tay, vũ khí, lấp khoảng nhỏ khép kín. Ở front, bỏ đề xuất ngắn gán nhầm vạt áo, từ 33.746 pixel về 0. Quy tắc chiều cao có thể bỏ sót áo choàng ngắn. Không chấm vùng vải mơ hồ ở armor hoặc crossed.

Ở cape, số pixel ngoài nhãn giảm từ 172.759 xuống 1.626 nhưng độ phủ vùng tham chiếu giảm từ 97,78% xuống 83,79%, còn thiếu viền trang trí. Ở spear, độ phủ tăng từ 50,68% lên 85,34% nhưng độ chính xác theo pixel giảm từ 94,66% xuống 89,29%. Màu gần giống nhau giữa thân và áo hoặc nền không đồng nhất có thể gây nhầm.

## Bảo toàn vũ khí

| Ca | Pixel đề xuất nằm ngoài đường bao người | Độ phủ nhãn vũ khí của đường bao người → tiền cảnh mở rộng | IoU mask riêng trước và sau |
|---|---:|---:|---:|
| Giáo, spear | 12.565 / 12.954 | 1,65% → 92,84% | 0,8778 |
| Kiếm, crossed | 3.770 / 3.961 | 10,64% → 89,50% | 0,7515 |

Bộ chuẩn đã lưu đề xuất riêng với nhãn ghép sword spear. Nay weapon.png giữ toàn bộ pixel đề xuất và foreground_with_weapon.png lấy hợp với silhouette. Độ phủ bằng số pixel nhãn nằm trong mask chia diện tích nhãn. Phép này đo khả năng giữ trang bị trong tiền cảnh. Độ chính xác nhận dạng vũ khí riêng không thay đổi. Phần dưới ảnh so sánh mô phỏng hậu quả nếu cắt theo silhouette. Ba ca còn lại không phát sinh đề xuất vũ khí. Chưa đánh giá khôi phục phần bị tay che.

## Chạy lại

Dùng bộ 0.5.0 đã kiểm tra và đầu ra processing.refine tương ứng. Giữ nguyên hai thư mục đầu vào. Chỉ chấm năm ảnh cố định.

```powershell
$python = '.\.venv\Scripts\python.exe'
$out = 'runs/details-' + (Get-Date -Format yyyyMMdd-HHmmss)
& $python -m unittest discover -s tests -v
& $python -m processing.details runs/review runs/arms-04 --out $out
& $python -m scripts.evaluate_details runs/review runs/arms-04 $out
```

Thử nghiệm chạy offline. details.json chứa hash đầu vào, mã xử lý, trọng số, điểm gợi ý, khung, thông số màu, trạng thái từ chối và thời gian. Mask theo từng ca là PNG nhị phân cùng canvas. Godot vẫn đọc analysis.json gốc. Ở details-3, crossed tốn thêm 2,425 giây CPU, các ca khác 32–64 ms mỗi ảnh, không gồm khởi tạo SAM. Vẫn có cảnh báo cấu hình sam2_video. Hai lượt chạy cho 25 PNG giống nhau từng byte và JSON từng ca chỉ khác thời gian. 11 kiểm thử đạt.
