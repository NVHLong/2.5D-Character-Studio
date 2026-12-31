# WOLF-01 FIX1 · Codex review · NEEDS_FIX

Anti đã bàn giao. Đạt kiểm thử kỹ thuật, chưa duyệt hình ảnh công khai. Chỉ đánh giá nhân vật A khăn đỏ.

[Wave FIX1 và C](../../runs/asf-wolf/fix1-review/FIX1-vs-C.gif) · [Cận cảnh](../../runs/asf-wolf/fix1-review/detail.gif) · [Khung 035](../../runs/asf-wolf/fix1-review/detail035.png) · [Số đo](../../runs/asf-wolf/fix1-review/audit.json)

- Chạy lại 9 kiểm thử Python thành công. Godot 4.7.2 headless nạp đúng fix1, 17 lớp, 110/60/60. ZIP có 42 tệp khớp bản showcase.
- scripts/compare_wolf_fix1_c.py kiểm tra 230 PNG mỗi bản theo liên thông 8 hướng trên alpha ≥128. Diện tích ngoài khối chính lớn nhất giảm từ 9782 xuống 78 pixel. 143/230 khung FIX1 vẫn có ít nhất một đảo nhỏ. Đây là tín hiệu để kiểm tra, không phải 143 lỗi thị giác. Đáy khối chính cố định tại biên y=787.
- Wave 035 và 044 nền trắng còn dải màu da thừa dưới cổ tay, kẽ trắng và mảnh đen tách khỏi tay áo. Wave 035 còn dấu mắt mở trên mí đã khép. Idle 046 có mảnh viền tóc bên trái tách hẳn. Kiểm thêm viền dưới cằm. Yêu cầu sửa mask và lớp bù đúng vùng, không xóa bừa mọi thành phần nhỏ. Giữ thay đổi thứ tự lớp tay và phục dựng gốc đuôi.
- So sánh theo thời gian, 60 khung 50 ms. FIX1 dùng PNG gốc, C dùng GIF ASF v3 đã lượng tử màu. Không đồng bộ cưỡng bức pha chớp mắt. Cận cảnh dùng nền sáng bên FIX1 để lộ đường cắt. C là bản AI vẽ lại có rig tinh chỉnh thủ công, không phải thử nghiệm cùng texture.
