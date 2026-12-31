# M0.5 · Tà sau, tiếp xúc và khớp ẩn

Đã dùng RUN_BENCHMARK.bat trên bộ 5 ảnh. Tái sử dụng 13 bước qua geometry đã đối chiếu SHA-256, chạy lại kiểm tra khớp, tách và chấm. [Trạng thái trước](../../runs/auto/benchmark/before-rear.json) · [Kết quả lượt này](../../runs/auto/benchmark/score-5e81e7a3/summary.txt) · [Chi tiết](../../runs/auto/benchmark/score-5e81e7a3/review.json).

| Chỉ số | trial-02 | Tự động cũ | Mới |
|---|---:|---:|---:|
| Lớp | 93 | 92 | 93 |
| Pixel chưa gán | 17.414 | 17.411 | 17.411 |
| Dư alpha | 20.798 | 20.795 | 20.795 |
| Đoạn có hướng trên 401 | 357 | 357 | 378 |
| Mốc hướng đúng trên 69 | 61 | 61 | 62 |
| Trung vị sai số 8 cổ tay hiện rõ | 3,58 px | 3,58 px | 3,58 px |

## Tà sau

Tại crossed, dùng biên tà và chân có đảo dấu độ sâu, độ dài tà qua gối và đường cắt theo màu Lab. [Lớp PNG](../../runs/auto/benchmark/trial-51659e71/crossed/layers/rear_hem.png) có 17.862 pixel hiện rõ kể cả mép ngoài. Trong miền phân vùng có 15.158 pixel tà sau, IoU 99,8615% so với trial-02, khác 21 pixel. Mặt nạ cũ chỉ được đọc khi chấm. Đây là mức đồng thuận với mốc cũ trên cùng ảnh.

Sau khi tách, tính lại biên thực giữa các mảnh. Túi, tà trước và chân đều nằm trước tà sau theo độ sâu tại các biên. Đồ thị crossed hết chu trình. Khi dịch sang phải 9 px còn 2.385 pixel hở và 509 pixel trùng theo ngưỡng alpha 128. Ghép lại ở tư thế gốc kèm phần dư khớp từng pixel trên 5 ảnh.

## 44 tiếp xúc

Giữ nguyên 357 hướng cũ. Tính chênh lệch độ sâu trung vị hai bên biên ở bán kính 3, 6 và 10 px. Cần ít nhất hai dải đạt 0,025 và các dải đo được đồng dấu. Có 3 hướng theo độ sâu và 18 hướng theo giả định trang phục, cần kiểm tra riêng. Còn 16 đường nối tay với bàn tay hoặc thân với tà, cùng 7 ranh giới cánh tay thiếu bằng chứng.

Để so sánh cùng 401 đoạn, chấm hướng trước khi chia tà. Đồ thị lớp sau tách dùng tiếp xúc thực riêng. 62 mốc khớp biên đều đúng, 7 mốc chưa khớp. Chỉ 1 trong 21 dự đoán mới được mốc kiểm tra trực tiếp, tại tóc và thân ở cape. Đã xem mốc khi phân tích lỗi nên không coi đây là tập đánh giá độc lập. Còn đảo hướng theo vị trí ở front (tà và chân), spear (áo choàng và chân), cape (tóc và thân, mới xuất hiện). Không có chu trình cục bộ theo kiểm tra vùng chồng nhau.

## Khớp bị che

Mỗi khớp có 22 dự đoán từ DWPose và ViTPose trên 11 biến thể gồm lật ảnh, dịch và đổi kích thước hộp, chuyển thang xám. P90 là phân vị 90 của khoảng cách đến đề xuất hiện tại. Ngưỡng sàng lọc thử nghiệm cho khoảng cách hai trung vị, P90 và khoảng cách đến vùng hỗ trợ lần lượt là 2%, 2,5% và 1,5% chiều cao nhân vật. Tỷ lệ chiều dài hai đoạn chi chấp nhận từ 0,65 đến 1,35.

| Khớp | Lệch hai mô hình (px) | P90 (px) | Đánh giá |
|---|---:|---:|---|
| crossed cổ tay trái | 4,0 | 14,7 | Ổn định |
| crossed cổ tay phải | 2,9 | 7,8 | Tỷ lệ 1,64 cần xem lại |
| cape gối trái | 62,0 | 75,8 | Bất đồng |
| cape gối phải | 53,1 | 70,5 | Bất đồng |
| cape mắt cá trái | 89,6 | 97,3 | Bất đồng |
| cape mắt cá phải | 99,2 | 116,4 | Bất đồng |

Chưa có vị trí thật để xác minh. Giữ 6 điểm dưới dạng đề xuất. Đã kiểm tra 48 bài thử Python và 11 mục Godot trên từng ảnh. Đề xuất thử M1 với front và kiểm tra chuyển động tà của crossed trước khi cân nhắc gắn xương cả bộ.
