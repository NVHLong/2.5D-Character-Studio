# WOLF-01 FIX4 · Nghiệm thu độc lập

Đạt hai mục tiêu sửa cho nhân vật A khăn đỏ. Chấp nhận làm mẫu showcase. Chưa đánh giá khả năng tự động áp dụng cho ảnh khác.

- Godot 4.7.2 headless nạp đúng fix4, phiên bản wolf_01_fix4_v1.0.0, 17 lớp, ba clip 110/60/60. Nhật ký runs/wolf-lab/codex-fix4.log. 27 kiểm thử Python từ v1 đến FIX4 đạt.
- Đọc đủ 230 PNG mỗi phiên bản FIX2, FIX3 và FIX4. Dùng alpha ≥128. Trong vùng dưới tay x=[280,365), y=[425,483), đếm pixel tiền cảnh ở nơi FIX2 là nền. Wave 023 từ 1758 xuống 1, 035 từ 1690 xuống 4, 044 từ 1572 xuống 5. Tối đa trong Wave từ 1758 xuống 7. Đây là chênh lệch đường bao, không phải nhãn lỗi thủ công.
- Góc túi bên trái màn hình liền lại qua các pha nâng, giữ, hạ. Trong vùng túi x=[346,396), y=[486,548), Wave 023 bổ sung 244 pixel tiền cảnh, không mất pixel nào so với FIX3. Khung 000 và 059 chỉ thêm 4 và 7 pixel khi găng che túi. Mép trên túi và nách còn hơi gồ ở cận cảnh. Không thấy khối tối chữ nhật cũ.
- Mặt nạ nhị phân 185 hàng đầu vùng tai trùng FIX3 trên 230 khung. Không phát hiện lỗ nền khép kín từ 4 pixel có góc trên trái trong vùng kiểm cổ vai cũ. Không đồng nghĩa mọi chi tiết đều hoàn hảo.
- Đã giải mã 4 GIF và kiểm SHA-256 theo manifest, lặp vô hạn, 50 ms mỗi khung. [Túi](../../runs/wolf-lab/fix4/comparison/pockets_FIX3_FIX4.gif) · [Vai](../../runs/wolf-lab/fix4/comparison/shoulder_FIX3_FIX4.gif) · [Toàn thân](../../runs/wolf-lab/fix4/comparison/wave_FIX3_FIX4_full.gif)
