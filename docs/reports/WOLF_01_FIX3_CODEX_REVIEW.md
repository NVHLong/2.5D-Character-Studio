# WOLF-01 FIX3 · Codex review

Đạt phần tai và kiểm tra khe cằm ở Idle. Chưa duyệt toàn bản vì lộ mảng bù vai khi nâng tay. [Ảnh Wave 035, FIX2 trái và FIX3 phải](../../runs/wolf-lab/codex-fix3-wave035.png).

Godot 4.7.2 headless nạp đúng wolf_01_fix3_v1.0.0, 17 lớp, 110/60/60. 21 kiểm thử Python đạt. Đã đối chiếu SHA-256, giải mã và kiểm thời lượng 50 ms mỗi khung, lặp vô hạn cho 5 GIF. Cận tai 015,020,038,040 liền nét. Theo audit của Anti, trượt gốc trong hệ đầu về 0 px, biên độ ngọn trái/phải 20,90 và 14,46 px.

Kiểm độc lập 230 PNG ở alpha 128. Không còn lỗ nền khép kín từ 4 px có góc trên trái trong x=(310,450), y=(335,410). Có 46 khung chứa đảo rất nhỏ, tổng diện tích ngoài khối chính tối đa 2 px/khung. Chỉ số lỗ không phát hiện được tô dư. Trong ROI x=[280,365), y=[425,483), Wave 035 có 1690 pixel chuyển từ nền FIX2 thành tiền cảnh FIX3. Đây là diện tích thay đổi, không phải số pixel lỗi chính xác. Đỉnh 1758 tại Wave 023 và Combined 073. Trên PNG gốc có mảng tối cạnh ngang và viền tràn trên vai.

Giữ sửa tai và cằm. Kiểm thử bật/tắt neck_shoulder_underlay trong processing/wolf_fix3.py, kiểm thêm lớp bù khăn. Giới hạn phần bù vào tiếp xúc thực mỗi tư thế thay vì toàn bộ bóng tay áo nghỉ gắn với thân. Kiểm Wave 023,035,044 và Combined 073 trên trắng và xanh; so sánh cả phần nền bị che thêm và khe hở. Không duyệt công bố trước khi sửa.
