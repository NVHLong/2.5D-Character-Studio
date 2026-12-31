# M0.5 · Vùng trống, khớp ẩn và thứ tự tà áo

**Tiếp tục M0.5.** Bản geometry-04 chạy offline trên CPU từ [fusion-02](M0_5_FUSION.md). Đã giữ nguyên các đầu vào. Năm ảnh cùng một bảng đã dùng để điều chỉnh quy tắc. Chưa có kiểm định độc lập.

[Ảnh so sánh](../../runs/geometry-04/comparison.png) · [Số đo từng ảnh](../../runs/geometry-04/report.json) · [Kiểm thử che nhân tạo](../../runs/geometry-04/geometry_scores.json) · [Mẫu crossed](../../runs/geometry-04/crossed/analysis.json)

## Kết quả cùng miền 841.363 pixel

| Ảnh | Chưa gán trước → sau | Còn tranh chấp | IoU thân, giáp và tà trước → sau | Mốc khớp trước → sau |
|---|---:|---:|---:|---:|
| front | 832 → 683 | 1 | 91,25% → 91,35% | 9 → 9 / 9 |
| armor | 6.280 → 3.969 | 1 | 78,63% → 79,03% | 15 → 17 / 18 |
| cape | 21.953 → 15.720 | 21 | 84,96% → 84,96% | 14 → 14 / 15 |
| spear | 21.076 → 13.148 | 9 | 81,92% → 83,80% | 8 → 8 / 11 |
| crossed | 16.041 → 6.889 | 0 | 67,79% → 73,36% | 12 → 13 / 16 |
| Tổng hoặc trung bình theo ảnh | 66.182 → 40.409 | 32 | 80,91% → 82,50% | 58 → 61 / 69 |

- PyMaxflow gán 91/123 pixel tranh chấp có hỗ trợ hai phía và ổn định ở ba thang màu. Kiểm tra đổi phía nguồn và đích ở thang giữa. Sự ổn định chưa chứng minh nhãn đúng.
- scikit-image tìm đường biên và thành phần liên thông. SciPy tìm bốn điểm biên gần nhất theo màu Lab và vị trí. Chỉ nhận vùng nối với bộ phận cùng nhãn, có SegFormer hỗ trợ và alpha từ 128, loại biên chưa rõ. Bổ sung 25.682 pixel ngoài vùng tranh chấp. Lượt đầu cho phép lan vùng trang phục quá rộng nên làm giảm IoU ở cape. Lượt cuối bảo vệ thân và tà khi không thấy chân riêng, hạn chế lan áo choàng gần quần.
- Độ phủ tăng từ 92,13% lên 95,20%. IoU tay tăng từ 82,21% lên 82,25%, áo choàng từ 79,65% lên 81,97%. Giữ nguyên alpha và tám cổ tay có nhãn, trung vị 3,58 px. Phép đo phần thân gộp cả hai tà, chỉ chấm phần trên của spear theo benchmark cũ. Chưa có nhãn đầy đủ cho chân và ủng.

## Đảo thứ tự theo vị trí

Ở crossed, lan vùng ban đầu nối hai đoạn trái hướng thành một biên. Dùng cả hai đánh dấu đã có làm ràng buộc cứng cho Graph Cut trên tà, tính chi phí cắt theo màu và khoảng cách. Đổi nhãn mốc theo mảnh gần nhất rồi kiểm tra lại. Tà trước che chân gần (153,465), chân che tà sau gần (149,518). Mảnh sau có 15.129 pixel. Hai mảnh rời nhau, giữ toàn bộ vùng tà cũ. Không phát hiện chu trình cục bộ hay toàn ảnh trên các quan hệ được kiểm tra. Chưa có nhãn độc lập cho đường cắt. Chỉ xử lý trường hợp đảo chiều tà và chân có hai hướng đã đánh dấu.

61 mốc khớp 57 đoạn. Trong 339 đoạn đủ dài còn 282 đoạn chưa xác minh, tăng từ 245 do phân vùng tạo thêm biên. Hai mốc quá ngắn và sáu mốc thiếu tiếp xúc. Chưa tự động suy ra hướng che.

## Khớp ẩn

SciPy least_squares với hàm mất mát soft_l1 kết hợp đầu mút nhìn thấy, DWPose, ViTPose và chiều dài cẳng tay. Với chân, dùng ba nguồn pose và ràng buộc mềm về độ dài hai bên, hướng và thứ tự hông, gối, mắt cá. Trong geometry.hidden, spread_px là khoảng cách lớn nhất tới ba dự đoán, không phải sai số thực. Hai cổ tay crossed có độ lệch tối đa 9,43 và 26,12 px. Bốn điểm chân cape có độ lệch 43,36–72,84 px. Cả sáu vẫn chưa được chọn làm điểm xoay.

Chạy lại DWPose và ViTPose trên hai bộ ảnh che nhân tạo có sẵn, mỗi bộ tám cổ tay của bốn ảnh. So với bộ ước lượng cũ hidden-6 và oval-6 vì fusion-02 chưa có lượt che nhân tạo tương ứng. Cổ tay che một phần có thể dùng điểm từ bàn tay còn thấy, trong khi crossed chỉ có đầu mút. Không dùng phép thử này để khẳng định độ chính xác của sáu khớp ẩn.

| Dạng che | Trung bình trước → sau (px) | Trung vị trước → sau (px) |
|---|---:|---:|
| Chữ nhật | 12,79 → 10,54 | 13,56 → 10,01 |
| Bầu dục | 11,48 → 10,22 | 5,14 → 6,97 |
| Gộp | 12,13 → 10,38 | 11,58 → 7,93 |

Sai số lớn nhất vẫn 30,17 px. Trước M1 cần xác minh điểm xoay, kiểm tra các đường cắt và hướng che trên dữ liệu độc lập. Chưa xuất lớp chuyển động hoặc gắn xương.

## Tái lập

Godot mở geometry-04/crossed. Trong Hợp nhất mô hình chọn Tà trước và sau chân hoặc chọn khớp. Vàng trên khớp biểu thị đề xuất. Phụ thuộc tùy chọn trong models/geometry-deps và models/vitpose-deps. Giữ PyMaxflow trong thử nghiệm riêng. Chạy ở gốc dự án, dùng tệp ứng viên cũ hoặc tạo lại bằng lệnh dưới.

```powershell
$py = '.\.venv\Scripts\python.exe'
$id = Get-Date -Format yyyyMMdd-HHmmss
$o = "runs/geometry-$id"
$c = "runs/hidden-$id.json"
& $py -m scripts.hidden_candidates $c
& $py -m processing.geometry runs/fusion-02 runs/cpu-extra-01 --out $o
& $py -m scripts.evaluate_fusion runs/fusion-02 $o
& $py -m scripts.evaluate_geometry runs/fusion-02 $o $c
$env:ANALYSIS_DIR = $o
& $py -m unittest discover -s tests
```

Đã chạy 39 kiểm thử Python, nạp 10 mục mặc định Godot không giao diện và 1.546 lượt chọn trên 30 gói với OpenGL.
