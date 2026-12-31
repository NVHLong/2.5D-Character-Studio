# M0.5 · Kiểm tra tách lớp và che khuất

**Đề xuất bắt đầu M1 thử nghiệm có giới hạn với front.** Tập trung phục dựng phần bị che và kiểm tra khi dịch lớp. Chưa chuyển toàn bộ quy trình tự động, chưa gắn xương. Bản [geometry-04](M0_5_GEOMETRY.md) được giữ nguyên, đầu ra nằm riêng trong runs/trial-02.

[So sánh 5 ảnh](../../runs/trial-02/comparison.png) · [Số đo](../../runs/trial-02/report.json) · [Kiểm tra khớp](../../runs/stability-01.json) · [Ví dụ từng lớp](../../runs/trial-02/front/layers)

## Đối chiếu

| Mẫu | Chưa gán trước → sau | Mốc có biên trước → sau | Dự đoán hướng đúng / tổng mốc | Lớp PNG | Pixel dư alpha > 0 |
|---|---:|---:|---:|---:|---:|
| front | 683 → 290 | 9 → 9 | 9/9 | 18 | 343 |
| armor | 3.969 → 3.367 | 17 → 17 | 17/18 | 22 | 4.056 |
| crossed | 6.889 → 2.978 | 13 → 13 | 13/16 | 22 | 3.777 |
| spear | 13.148 → 6.911 | 8 → 9 | 9/11 | 19 | 8.041 |
| cape | 15.720 → 3.868 | 14 → 14 | 13/15 | 12 | 4.581 |
| Tổng | 40.409 → 17.414 | 61 → 62 | 61/69 | 93 | 20.798 |

Trong miền cố định 841.363 pixel, độ phủ một chủ tăng từ 95,20% lên 97,93%. Thêm 22.995 pixel nhờ vùng cổ dưới mặt, vạt tay áo dài nối với cánh tay, vùng quần và ủng lân cận, lỗ nhỏ có biên cùng nhãn. Giữ nguyên các pixel đã gán và 32 pixel còn tranh chấp. Độ phủ không đo đúng sai từng nhãn. Chưa có nhãn riêng cho cổ và vạt tay áo.

IoU trung bình thân, giáp và tà tăng 82,50% → 82,59%, tay 82,25% → 82,38%, áo choàng 81,97% → 82,12%. Vẫn có suy giảm cục bộ. IoU tay crossed giảm từ 82,97% xuống 82,59%, spear từ 87,95% xuống 87,71%. Giữ cùng quy ước chấm như geometry-04, chỉ chấm thân trên ở spear. Giữ nguyên alpha, mặt nạ vũ khí và khớp đã chọn.

## Hướng che tự động

Gộp hai mảnh tà trước khi dự đoán hướng để tránh dùng trực tiếp nhãn trước và sau đã tách theo mốc tay. Cặp tà và chân có thể đổi chiều ở giữa đùi. Dùng quy tắc theo bộ phận cho 295 đoạn, vị trí cho 18 đoạn và chênh lệch trung vị độ sâu cục bộ cho 44 đoạn. Trong 401 đoạn dài từ sáu cạnh, 357 có dự đoán, 44 chưa rõ. Không coi tất cả tiếp xúc là che khuất thực.

So khớp mốc sau khi cố định dự đoán. 61 hướng có câu trả lời đều trùng mốc cũ. Một mốc thiếu bằng chứng hướng, hai mốc biên quá ngắn, năm mốc thiếu tiếp xúc. 61/69 là tỷ lệ bao phủ đúng trên bộ phát triển. Mốc cũ 61/69 của geometry-04 đo sự có mặt của biên và dùng hướng đánh dấu tay. Hai số này đo hai việc khác nhau. Bộ ảnh đã dùng để thiết kế quy tắc, các mặt nạ đầu vào có lịch sử hiệu chỉnh bằng mốc tay. Chưa đo khả năng khái quát.

Không có chu trình trong cùng hộp tiếp xúc. Nếu gộp các vùng theo nhãn, tà và chân ở front, crossed cùng áo choàng và chân ở spear có hướng trái nhau tại các vị trí khác nhau. Chưa có thứ tự toàn cục đáng tin cho mọi lớp. Các PNG chỉ gồm phần nhìn thấy nên ghép tĩnh không kiểm chứng được thứ tự sâu.

## Sáu khớp ẩn

Mỗi khớp có 10 quan sát từ DWPose và ViTPose. Dùng hai hộp lệch và co giãn, sau đó lật ngang với ba hộp và đổi lại trái phải. Đo khoảng cách tới điểm ước lượng geometry-04 theo pixel. P90 là phân vị 90. Đây là độ ổn định, chưa có tọa độ chuẩn bên dưới quần áo hoặc tay bắt chéo.

| Khớp theo phía nhân vật | Trung vị | P90 | Nhận xét |
|---|---:|---:|---|
| Cổ tay trái crossed | 10,11 | 13,47 | Cách mặt nạ cẳng tay 8,60 px |
| Cổ tay phải crossed | 4,61 | 7,59 | Cẳng tay dài gấp 1,64 lần bắp tay trong hình chiếu, cần xem lại khuỷu |
| Gối trái cape | 24,88 | 60,51 | Bị váy che |
| Gối phải cape | 24,20 | 59,05 | Bị váy che |
| Mắt cá trái cape | 35,97 | 79,06 | Dao động lớn nhất |
| Mắt cá phải cape | 35,10 | 50,04 | Dao động lớn |

Hai chuỗi chân nằm trong vùng váy với tỷ lệ cẳng chân trên đùi 1,12 và 1,13. Dữ liệu chưa đủ xác nhận bất kỳ điểm nào làm tâm xoay. Giữ cả sáu ở trạng thái đề xuất.

## Thử tách và dịch từng lớp

Xuất PNG RGBA nguyên khung theo nhãn, chia hai bên theo chuỗi xương gần nhất và chia tay chân tại khuỷu, gối. Ranh giới này chỉ xấp xỉ. Không tự tạo nhãn cho bộ phận thiếu, chẳng hạn một số ủng còn dính vào cẳng chân. Giữ nguyên các mặt nạ cơ sở trong geometry-04.

Ngoài miền chấm cũ, nối thêm 91.183 pixel alpha dương gần lớp đã biết, giới hạn 5 px hoặc 12 px quanh tóc. 93 lớp có tên giữ 97,78% của 935.927 pixel alpha dương. Trong 20.798 pixel còn thiếu, 18.124 pixel có alpha từ 128. Phần dư còn chứa chi tiết như ống tên ở spear. Vẫn thấy viền trắng giữa chân front và cạnh tà armor.

- layers/ chứa các phần độc lập. parts_only.png ghép các lớp có tên. residual.png giữ phần dư. reassembled.png ghép cả hai. Mỗi trial.json chứa mã băm, điểm đo, kết quả từng khớp và từng đoạn tiếp xúc.
- Đọc lại và ghép theo chiều ngược cũng cho đúng ảnh parts_only. Thêm phần dư cho kết quả RGBA khớp hoàn toàn với ảnh gốc dùng alpha geometry-04 sau khi đặt RGB bằng 0 tại pixel trong suốt. Kết quả không chứng minh đã phục dựng phần bị che.
- Thử dịch riêng từng lớp sang phải 9 px, ngưỡng alpha 128. Cẳng tay phải crossed bỏ trống 342 pixel và chồng 313 pixel. Pixel rời vị trí cũ có thể nằm ở đường bao hoặc trong nhân vật. Đây là phép thử hình học. Chưa tạo chuyển động, chưa tổng hợp nội dung bị khuất.

## Xem và tái lập

Godot tự nạp trial-02 khi mở geometry-04 khớp mã băm. Mục Thử tách lớp cho phép xem lớp riêng, dịch thử, ghép có và không có phần dư, kiểm tra khớp và xem từng hướng tự động. Các mục cũ vẫn mô tả geometry-04. Đã kiểm tra 43 bài thử Python và 2.159 lượt chọn Godot trên 30 gói.

```powershell
$py = '.\.venv\Scripts\python.exe'
$id = Get-Date -Format yyyyMMdd-HHmmss
$s = "runs/stability-$id.json"
$o = "runs/trial-$id"
& $py -m scripts.check_hidden_stability runs/geometry-04 $s
& $py -m processing.trial runs/geometry-04 runs/cpu-extra-01 $s --out $o
& $py -m scripts.evaluate_trial runs/geometry-04 $o
$env:ANALYSIS_DIR = 'runs/geometry-04'
& $py -m unittest discover -s tests
```
