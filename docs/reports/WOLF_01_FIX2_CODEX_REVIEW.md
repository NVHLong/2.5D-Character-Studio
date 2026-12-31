# WOLF-01 FIX2 · Nghiệm thu độc lập

Đạt kiểm thử kỹ thuật. Chưa duyệt bản hình ảnh cuối. [GIF ba cột](../../runs/wolf-lab/fix2/comparison/wave_FIX1_FIX2_C.gif).

- Godot 4.7.2 headless nạp đúng fix2, 17 lớp, ba clip 110/60/60. 15 kiểm thử Python đạt. Đã giải mã sáu GIF, kiểm SHA-256 và lặp 50 ms/khung.
- Kiểm 230 PNG FIX2 với alpha ≥128 và liên thông 8 hướng. Khung có pixel tách khỏi khối chính giảm từ 143 xuống 24, diện tích ngoài khối chính cao nhất giảm từ 78 xuống 2 px. Không dùng số đo này để suy ra không còn lỗ bên trong.
- Wave 035 và 044 đã cải thiện cổ tay, găng và tay áo. Idle 046 hết mảnh tóc lớn. Wave 035 còn mép vá da gần tóc và mắt. Kiểm tra lại đường viền ngón tay sát tóc.
- Idle 046 trên trắng vẫn có khe dưới cằm và dọc vai trái màn hình. Trong vùng x=310–450, y=335–410, đếm thành phần nền alpha <128 theo góc trên trái, diện tích >3 px. FIX1 có 1 vùng 31 px, FIX2 có 6 vùng tổng 151 px. Điểm rõ nhất tại x=355 y=384, hộp 25×14, diện tích 51 px. Kiểm tra chồng lớp khăn, cổ và vai và giữ nét tóc. Cần xem lại đoạn lân cận trên trắng và tối trước khi công bố.
