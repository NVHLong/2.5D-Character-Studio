# M0.5 · Thứ tự che khuất, ranh giới tóc và khớp khuất

[Thứ tự cục bộ](../../runs/vis-6/order.png) · [Tóc và cổ tay](../../runs/vis-6/comparison.png) · [Số đo](../../runs/vis-6/comparison.json) · [Mốc details-3](M0_5_DETAILS.md)

Giữ M0.5. Năm ảnh cùng sheet, các mốc quan sát gần đúng và hai dạng che nhân tạo đều được dùng khi phát triển. Không có tập kiểm tra độc lập. Các phép chấm mới được áp dụng cho cả kết quả cũ và mới.

## Thứ tự tại chỗ tiếp xúc

Trong tám tiếp xúc chọn trước ở scripts/visibility_marks.py, kết quả cũ có một câu trả lời đúng (áo choàng trước tóc) và bảy trường hợp thiếu kết luận. Bản mới đưa ra tám giả thuyết khớp tám mốc. Cách cũ dùng các cạnh theo nhãn trong analysis.json vì details-3 chưa xuất thứ tự cho hai cẳng tay. Việc không có cặp tương ứng được tính là chưa trả lời. Tám mốc này khác 38 cặp chồng lấn thô của benchmark, vốn có cả nhãn trùng và nhãn sai.

| Ảnh | Phần ở trước theo giả thuyết |
|---|---|
| front, armor | Mái tóc phủ phần trán |
| cape | Áo choàng và bàn tay phủ tóc ở hai vùng tiếp xúc được chấm |
| spear | Các ngón tay trước cán giáo tại chỗ nắm |
| crossed | Cẳng tay phải trước cẳng tay trái, ngón tay trước tay áo bên phải, tay áo trước tóc |

Dùng tiếp xúc giữa mask, quy tắc theo loại bộ phận, sự liên tục của cán giáo hai phía bàn tay và độ thuôn của hai cẳng tay. Một đường viền kết thúc thành nêm gợi ý phần tay đi khuất. Tên bên theo nhân vật. Bản mới phát ra 12 giả thuyết, 4 giả thuyết ngoài danh sách chưa chấm. Không suy rộng 8/8 thành độ chính xác toàn hệ thống. Thứ tự có thể đảo giữa các vùng, nhất là khi bàn tay ôm vũ khí. Chưa tạo thứ tự vẽ toàn cục.

## Phân biệt tóc với áo

Lấy mask tóc gốc và hợp vùng áo choàng, tay từ details-3 sau khi loại bàn tay. Dùng màu Lab và vị trí của bảy pixel lân cận trong các vùng rõ nhãn để phân xử phần trùng và lấp khoảng hở sát biên. Ưu tiên tóc khi đề xuất tay rộng lấn sang tóc. Lưu riêng hair.png, apparel_contact.png và unknown.png. Mask tiếp xúc có thể chứa da cánh tay và chỉ dùng để xem vùng gần tóc.

Tại 13.752 pixel cách bốn đường biên đánh dấu 3–11 px ở cape và crossed, tỷ lệ nhận đúng một nhãn tăng từ 90,25% lên 93,35%. Tại cape tăng từ 89,70% lên 93,04%, tại crossed từ 95,92% lên 96,57%. Số pixel mang đồng thời hai nhãn giảm từ 394 xuống 0 do quy tắc loại trừ. Số pixel thiếu cả hai nhãn giảm từ 834 xuống 680. Chưa chấm toàn bộ tóc. Vẫn có chi tiết trang trí sát cổ bị nhận thành tóc và độ phủ tóc riêng ở cape giảm nhẹ từ 95,88% xuống 95,82%.

## Khớp khuất

Chạy lại bốn mô hình và arms-04 từ đầu trên các bản sao che tám cổ tay đã có mốc, không tái dùng mask ảnh sạch. Vị trí mốc chỉ dùng để tạo vùng che và tính sai số. Vùng che lệch tâm ngẫu nhiên trong khoảng ±10 px. Kết quả trước là điểm arms-04 hoặc Pose khi không hiệu chỉnh được. Cách mới cũng dùng Pose làm dự phòng khi chấm. Khi còn một phần bàn tay, thử dùng mép gần khuỷu hoặc ước lượng theo hướng cẳng tay gần bàn tay và tỷ lệ khung ảnh. Các ước lượng bổ sung có độ tin cậy thấp.

| Điều kiện | Trung vị cũ → mới (px) | Lệch tối đa cũ → mới (px) | Số điểm ≤ 20 px |
|---|---|---|---|
| Ảnh gốc | 4,22 → 4,22 | 19,10 → 19,10 | 8/8 → 8/8 |
| Chữ nhật 41 × 33 | 18,79 → 13,56 | 196,03 → 17,51 | 5/8 → 8/8 |
| Bầu dục 49 × 45 | 22,65 → 5,14 | 31,46 → 30,17 | 2/8 → 6/8 |

Bản đầu trên hình bầu dục chỉ đạt 2/8. Đã dùng kết quả đó để điều chỉnh cách xử lý bàn tay ngắn. Hai điểm vẫn lệch trên 20 px là bên trái front (21,68 → 22,98 px) và bên phải cape (31,46 → 30,17 px). Sai số trung vị thấp hơn trên hình bầu dục không chứng minh vùng che lớn dễ hơn. Hình dạng, màu và tâm đều thay đổi.

Không có tọa độ chuẩn cho cổ tay crossed hoặc đầu gối, mắt cá bị váy che ở cape. Lưu riêng giới hạn nhìn thấy của cẳng tay, không biến giới hạn này thành cổ tay. Bỏ trống xy khi độ hiển thị khớp chân thấp, giữ điểm gốc trong raw. Chưa xác minh được giải phẫu khuất thật.

## Tái lập

Dùng các thư mục đã kiểm tra ở gốc dự án. Lệnh tạo bộ che bên dưới chỉ dùng khi chưa có bộ đó. Thư mục đích triển khai suy luận phải mới. Giữ nguyên runs/review, runs/arms-04 và runs/details-3.

```powershell
$python = '.\.venv\Scripts\python.exe'
& $python -m unittest discover -s tests -v
& $python -m scripts.occluded_inputs runs/hidden-input
& $python -m scripts.occluded_inputs runs/oval-input --second
foreach ($kind in 'hidden','oval') {
    & $python -m processing.analyze (Get-ChildItem "runs/$kind-input/*.png").FullName --out "runs/$kind-base"
    & $python -m processing.refine "runs/$kind-base" --out "runs/$kind-arms"
}
```

Với dữ liệu hiện có, chỉ cần chạy phần sau.

```powershell
$python = '.\.venv\Scripts\python.exe'
$id = Get-Date -Format yyyyMMdd-HHmmss
& $python -m processing.visibility runs/review runs/arms-04 --details runs/details-3 --out "runs/vis-$id"
foreach ($kind in 'hidden','oval') {
    & $python -m processing.visibility "runs/$kind-base" "runs/$kind-arms" --out "runs/$kind-$id"
}
& $python -m scripts.evaluate_visibility "runs/vis-$id" "runs/hidden-$id" --oval "runs/oval-$id"
```

15 kiểm thử đạt. Chạy lặp riêng bước visibility với đầu vào lưu sẵn cho 15 PNG giống từng byte và 13 JSON giống nhau sau khi bỏ thời gian. Bước mới chạy CPU cục bộ, không thay đổi schema 0.5.0 hay trình xem Godot. Cảnh báo cấu hình sam2_video vẫn xuất hiện ở bước tạo dữ liệu thử.
