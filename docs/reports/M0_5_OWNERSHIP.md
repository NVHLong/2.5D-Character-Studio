# M0.5 · Quyền sở hữu pixel và thứ tự lớp

**Tiếp tục M0.5.** Năm ảnh cắt từ cùng một bảng đã được dùng để điều chỉnh quy tắc. Mức tăng độ phủ trên bộ này chưa chứng minh khả năng tự động tách lớp trên ảnh độc lập.

[Ảnh đối chiếu](../../runs/ownership-05/comparison.png) · [Điểm từng ảnh](../../runs/ownership-05/comparison.json) · [Kiểm tra thứ tự](../../runs/ownership-05/audit.json) · [Mốc trước](M0_5_UNIFIED.md)

## Phạm vi và kết quả

Mốc unified-01 chưa có bản đồ chủ sở hữu. Để so trên cùng miền, gộp các đề xuất cùng nhãn, tách bàn tay và các vùng con khỏi tay tổng hợp, tính nhãn ghép chân và ủng vào chân, bỏ các mặt nạ toàn thân và đề xuất đã loại. Miền đánh giá gồm tiền cảnh có vũ khí cộng 12.854 pixel do các bộ phận đề xuất bên ngoài đường bao đó. Giữ cố định miền này cho cả hai lượt. Số liệu đếm pixel trên toàn bộ năm ảnh.

| Ảnh | Tổng | Một nhãn cũ | Trùng cũ | Một chủ mới | Chưa gán | Trong đó còn tranh chấp |
|---|---:|---:|---:|---:|---:|---:|
| armor | 191.658 | 76.945 | 4.879 | 104.677 | 86.981 | 2 |
| cape | 252.171 | 119.160 | 993 | 223.917 | 28.254 | 74 |
| crossed | 130.376 | 71.100 | 7.713 | 90.495 | 39.881 | 1 |
| front | 97.625 | 55.235 | 9.002 | 79.086 | 18.539 | 7 |
| spear | 169.533 | 126.501 | 393 | 137.926 | 31.607 | 39 |
| **Tổng** | **841.363** | **448.941** | **22.980** | **636.101** | **205.262** | **123** |

Độ phủ một nhãn tăng từ 53,36% lên 75,60%. Riêng trong đường bao cũ, 623.266/828.509 pixel được gán. Mỗi pixel trong miền có đúng một chủ hoặc nằm trong vùng chưa gán. Màu hồng ở ảnh cũ đánh dấu trùng, xám là chưa gán, vàng là phần còn tranh chấp.

- Quy tắc cục bộ đưa số pixel có một chủ lên 471.317. Ưu tiên ủng cụ thể khi trùng chân và tóc khi trùng mặt nạ tay rộng. Không ép gán vùng biên chưa rõ. Trong 22.857 pixel trùng được gán, 21.544 thuộc cặp chân và ủng. Ngoài cặp này, gán được 1.313/1.436 pixel. Có 19 pixel từng có một nhãn được giữ lại để kiểm tra.
- So sánh màu Lab và vị trí với năm điểm gần nhất mỗi bên gán thêm 462 pixel. Chỉ dùng vùng có một nhãn gốc làm mẫu, yêu cầu khoảng cách trung bình dưới 30 và dưới 65% khoảng cách phía kia.
- SAM bổ sung 164.322 pixel trang phục vào chỗ trống. Điểm gợi ý lấy từ tư thế. Lọc theo IoU dự đoán từ 0,55, ít nhất 72% diện tích trong hộp và diện tích dưới 70% tiền cảnh. Đây là quy tắc thử nghiệm. Chưa có nhãn chuẩn cho phần bổ sung này.

## Đối chiếu nhãn cũ

IoU trung bình theo ảnh có đa giác tham chiếu. Gộp các vùng con của tay khi chấm. Các mốc tham chiếu chỉ đi vào chương trình đánh giá.

| Vùng | Số ảnh | Trước | Sau |
|---|---:|---:|---:|
| Tay | 5 | 81,01% | 82,21% |
| Áo choàng | 2 | 79,67% | 79,65% |
| Vũ khí | 2 | 81,46% | 82,11% |

Tay ở cape tăng từ 63,50% lên 69,60%, tay ở spear giảm từ 88,09% xuống 87,97%. Trên dải biên tóc và trang phục, cape giảm từ 93,04% xuống 92,70% với 42 điểm thiếu thêm, crossed giữ 96,57%. Phép đo biên dùng áo choàng, tay tổng hợp còn lại và tay áo, loại phần trang phục mới. Ở spear, bàn tay nhận 241 pixel trên cán. Vũ khí nhìn thấy còn 12.713/12.954 pixel đề xuất. Mặt nạ vũ khí gốc vẫn nguyên vẹn.

## Kiểm tra thứ tự và quyết định

Cả 12 giả thuyết cũ còn tiếp xúc trong vùng kiểm tra. Chỉ 7 có pixel chung ban đầu trong hộp để đối chiếu trực tiếp với chủ sở hữu. Trên cape, 556 pixel được gán cho tóc dù giả thuyết cũ đặt tay phía trước. Đây là bất đồng riêng, bên ngoài 123 pixel chưa phân định. Cần kiểm tra lại biên tay áo ở vai trước khi sử dụng thứ tự này.

Không thấy chu trình trong vùng tiếp xúc chung hoặc trong đồ thị toàn ảnh. Không ảnh nào có thứ tự duy nhất. Số cặp gần nhau có ràng buộc giữ ở 12, tổng số cặp tăng từ 39 lên 57 khi thêm và điều chỉnh các vùng. Phép đếm yêu cầu ít nhất tám pixel mỗi bên trong phạm vi hai pixel theo từng trục. Hai vùng gần nhau có thể chỉ tiếp giáp. Quan hệ bắc cầu toàn ảnh chỉ dùng để kiểm tra khả năng sắp lớp chung.

**Chưa chuyển sang M1.** Ưu tiên kiểm tra 86.981 pixel chưa gán của armor, đánh dấu phần thân và tà áo để chấm độc lập với độ phủ, phân xử vùng vai cape và xác minh hướng che tại các tiếp xúc thực. Sáu khớp bị che vẫn chưa có tọa độ đáng tin. Chưa tạo lớp cắt hay phục dựng phần bị che.

## Chạy lại

Dùng PowerShell ở thư mục gốc. Có thể dùng lại runs/core-02 để bỏ qua bước chạy SAM. Godot mặc định mở crossed của ownership-05. Chọn Quyền sở hữu pixel để xem từng mặt nạ. Mục Xung đột vẫn mô tả dữ liệu gốc.

```powershell
$python = '.\.venv\Scripts\python.exe'
$id = Get-Date -Format yyyyMMdd-HHmmss
$core = "runs/core-$id"
$out = "runs/ownership-$id"
& $python -m processing.core_proposals runs/unified-01 --out $core
& $python -m processing.ownership runs/unified-01 $core --out $out
& $python -m scripts.evaluate_ownership $out
$env:ANALYSIS_DIR = $out
& $python -m unittest discover -s tests -v
& 'D:\Godot_v4.7.2-stable_win64_console.exe' --path godot -- "$PWD/$out/cape/analysis.json"
```

Đã chạy 25 kiểm thử Python và 468 lượt chọn trong Godot trên 15 gói ở cả chế độ không giao diện và OpenGL. Mã băm của 157 tệp kế thừa khớp bản gốc. Cả 71 mặt nạ mới khớp lượt 04 khi bổ sung kiểm tra bất đồng ở lượt 05. Hai lượt dùng cùng đề xuất SAM.
