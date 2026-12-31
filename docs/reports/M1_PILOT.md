# M1 thử nghiệm · front và tà sau crossed

[Ảnh so sánh](../../runs/m1/20261229-175700-78967/preview.png) · [Số liệu](../../runs/m1/20261229-175700-78967/summary.json) · [18 lớp front](../../runs/m1/20261229-175700-78967/front/quality_report.json) · [Tà sau](../../runs/m1/20261229-175700-78967/crossed/quality_report.json)

Chạy RUN_M1_GODOT.bat để xem hai khung đồng thời. Chọn nhân vật, lớp và bật hoặc tắt xoay. Tắt phát để kéo thanh trượt. Nút về tư thế gốc đưa lớp về vị trí ban đầu. Có thêm các chế độ xem lớp, vùng phục dựng, ảnh gốc, ghép và sai khác. RUN_M1.bat tạo thư mục mới, kiểm tra Godot rồi cập nhật runs/m1/latest.json khi đạt.

Đầu vào là geometry-e4597eea và trial-51659e71 đã kiểm tra mã băm. Giữ canvas, alpha và lớp gốc, ghép kèm phần dư. Không phát hiện lớp rỗng, trùng, chồng pixel hay sai khác RGBA khi về tư thế gốc. Mặt nạ trong masks và màu phục dựng trong recovered nằm riêng. Mở rộng bề mặt lân cận bằng cách lấy mẫu phản chiếu từ vùng bên trong cùng bộ phận, giới hạn 6–14 px theo cặp. Chỉ dùng dưới vùng che hoàn toàn. Độ tin cậy thấp, chưa chứng minh giải phẫu hoặc họa tiết thật.

Godot 4.7.2 chạy không giao diện, kiểm tra cả điều khiển và ảnh kết xuất CPU. Mỗi lớp có 5 tư thế gồm gốc, dịch ngang ±9 px và xoay ±6°, mỗi tư thế có hai chế độ phục dựng. Tổng 190 khung. Các ảnh chuyển động nằm trong checks. Các bộ phận khác đứng yên. Tà sau quay quanh điểm thử (113, 470), nằm sau túi, chân và vũ khí. Ảnh dịch phải 9 px chưa phục dựng khớp lượng pixel hở của M0.5 cho cả 19 lớp thử.

| Mẫu | Pixel phục dựng dự trữ | Hở gần lớp khác trước → sau | Tổng hở trên diện tích cũ trước → sau |
|---|---:|---:|---:|
| front | 15.485 | 42.470 → 17.321 | 76.643 → 50.830 |
| crossed, tà sau | 1.236 | 1.462 → 789 | 11.177 → 10.504 |

Các cột vùng hở cộng từng lần thử ở bốn tư thế khác gốc, không phải số pixel duy nhất. Ngưỡng alpha 128. Vùng gần lớp khác nằm cách phần đứng yên tối đa 10 px. Tổng hở gồm nền lộ ra tự nhiên khi phần ngoài đổi vị trí. Giảm vùng hở không đo tính chân thực của màu và cấu trúc.

Ở front, biên vai và tà trước kín hơn. Còn vết đứt khi dịch bắp tay riêng khỏi cẳng tay, khe ở đai và viền trắng trên nền tối. Việc xoay dùng lấy mẫu gần nhất. Thứ tự xếp lớp và tâm xoay chỉ phục vụ thử từng lớp. Ở crossed chưa suy ra hai bàn tay riêng. Tà chuyển động như một mảnh cứng, chưa có mô phỏng vải. Tiếp tục M1, chưa gắn xương toàn bộ.
