# M0.5 · Bộ phân tích hợp nhất và đánh giá chuyển mốc

**Khuyến nghị tiếp tục M0.5.** Đã kiểm chứng việc chuyển kết quả từ Python sang Godot, phát hiện mâu thuẫn và bảo toàn dữ liệu trên năm ảnh. Việc hợp nhất không chạy lại mô hình, không tăng độ chính xác phân vùng và không sinh lớp cắt.

[Chỉ mục cảnh báo](../../runs/unified-01/audit.json) · [Mẫu crossed](../../runs/unified-01/crossed/analysis.json) · [Hợp đồng 0.5.1](../architecture/IMAGE_ANALYSIS_SCHEMA.md) · [Đo lường trước hợp nhất](M0_5_VISIBILITY.md)

## Kết quả

| Mẫu | Mask | Giả thuyết cục bộ | Chưa giải quyết | Cần kiểm tra | Đã bảo toàn |
|---|---:|---:|---:|---:|---:|
| front | 31 | 1 | 0 | 1 | 0 |
| armor | 28 | 1 | 0 | 5 | 0 |
| cape | 21 | 4 | 5 | 5 | 0 |
| crossed | 31 | 4 | 3 | 1 | 1 |
| spear | 31 | 2 | 1 | 0 | 1 |
| Tổng | 142 | 12 | 9 | 12 | 2 |

Các mask gồm cả đề xuất gốc, vùng tổng hợp và đề xuất bị loại được lưu để đối chiếu. Một cảnh báo có thể liên quan nhiều vùng. Số cảnh báo không phải tỷ lệ lỗi.

- Sáu khớp chưa có tọa độ đủ tin cậy gồm hai cổ tay crossed, hai đầu gối và hai mắt cá cape. Ba mục ranh giới chưa rõ gồm 259 pixel ở cape, 28 ở crossed và 19 ở spear. Đây là 306 pixel trong unknown.png trên toàn canvas. Con số 680 trong đánh giá trước đếm các điểm không được gán ở dải chấm, gồm cả vùng ngoài mask.
- Cần kiểm tra bốn cổ tay có chênh lệch lớn với Pose, bốn cặp vùng trùng, ba đề xuất gần toàn thân và một trường hợp loại áo choàng ở front. Độ dịch chuyển không phải sai số đo với nhãn.
- Giữ 12.565 pixel giáo và 3.770 pixel kiếm ngoài đường bao người. Bộ kiểm tra không thấy vòng thứ tự tại các khung tiếp xúc chung. Chưa kiểm chứng mọi cặp. Không có vòng không đảm bảo tồn tại một thứ tự vẽ đúng toàn ảnh.

## Kiểm tra trong Godot

Mở [project.godot](../../godot/project.godot), chạy scene chính. Mẫu mặc định là crossed khi có runs/unified-01. Chọn nhân vật ở danh sách đầu. Chọn chế độ và vùng ở các danh sách tiếp theo. Phân tích cũ mở lại điều khiển 0.5.0. Ảnh gốc tắt toàn bộ lớp phủ.

| Mẫu và chế độ | Nội dung cần quan sát |
|---|---|
| [Cape · Tổng quan](../../runs/viewer-1798511613/cape.png) | Tóc xanh ngọc, áo choàng tím, tay cam và ranh giới hồng |
| [Crossed · Thứ tự che khuất](../../runs/viewer-1798511613/crossed.png) | Cẳng tay phải có thể ở trước tại khung vàng |
| [Armor · Khớp](../../runs/viewer-1798511613/armor.png) | Cổ tay trái hiệu chỉnh dịch 167,3 px so với Pose |
| [Spear · Xung đột](../../runs/viewer-1798511613/spear.png) | Đề xuất vũ khí được giữ ngoài đường bao |

19 kiểm thử Python đạt, gồm dựng lại và xác thực cả năm bộ, tệp bị thay đổi, trộn nguồn, đường dẫn ngoài thư mục, vòng thứ tự, mất vũ khí và vùng trùng. Godot 4.7.2 Compatibility chạy trên Intel Iris Xe đã duyệt 256 lượt chọn qua tín hiệu giao diện trên 10 bộ cũ và mới, đồng thời lưu bốn ảnh từ viewport. Đây là kiểm thử tự động, chưa kiểm tra thao tác chuột vật lý và hộp thoại hệ thống.

## Quyết định về M1

Năm mẫu cùng sheet được dùng để điều chỉnh thuật toán. Trên bộ đó, IoU vùng tay trung bình 81,01%, độ đúng tại biên tóc và vải 93,35%, tám trong 12 giả thuyết được chấm đều khớp. Sáu khớp khuất thật chưa có nhãn xác minh. Mốc 20 px trong thử nghiệm cổ tay và các ngưỡng cảnh báo chỉ dùng chẩn đoán. Chưa có ngưỡng nghiệm thu do người dùng chốt.

Đề xuất kiểm chứng tiếp khả năng tách vùng sở hữu duy nhất ở vai giáp, mép tóc, tay áo và chỗ cầm vũ khí. Chấm thêm bốn quan hệ chưa được kiểm tra và đối chiếu ảnh độc lập trước khi kết luận tổng quát. Khi được duyệt M1, dùng front cho thử nghiệm đầu và crossed làm ca khó. Thiết kế dự kiến đọc bộ 0.5.1 qua adapter, giữ tọa độ và pixel gốc, tách riêng phần phục hồi có độ tin cậy thấp rồi đo sai khác sau ghép. Chưa triển khai M1.

## Tái lập

Chạy PowerShell ở gốc dự án với bốn thư mục đầu vào có sẵn. Dùng tên đầu ra mới. Mở tệp của lượt mới bằng đối số đường dẫn tuyệt đối.

```powershell
$python = '.\.venv\Scripts\python.exe'
$out = 'runs/unified-' + (Get-Date -Format yyyyMMdd-HHmmss)
& $python -m processing.unify runs/review runs/arms-04 runs/details-3 runs/vis-6 --out $out
$env:ANALYSIS_DIR = $out
& $python -m unittest discover -s tests -v
$godot = 'godot'
& $godot --headless --path godot --log-file "$PWD/view-check.log" -- "$PWD/$out/crossed/analysis.json" --check
& $godot --path godot -- "$PWD/$out/crossed/analysis.json"
```

Đặt biến godot theo đường dẫn cài đặt nếu cần. Để kiểm thử hai phiên bản với runs/review và runs/unified-01, dùng `& $godot --path godot --script res://check_viewer.gd`. Thêm --headless nếu không cần ảnh kết xuất.
