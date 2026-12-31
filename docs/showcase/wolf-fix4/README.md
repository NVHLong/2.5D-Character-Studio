# WOLF-01 FIX4 · Khi chiếc găng rời khỏi túi

[English](SHOWCASE_EN.md) · [PNG](A_rgba.png) · [Rig JSON](rig.json)

Ở tư thế nghỉ, chiếc găng che một góc túi bên hông. Khi nhân vật sói khăn đỏ vẫy tay, Studio phải hiện lại góc túi mà vẫn để lộ nền giữa cánh tay và áo.

![FIX4 · Idle + Wave](FIX4_combined.gif)

## FIX3 → FIX4

![FIX3 vs FIX4 · Wave](wave_FIX3_FIX4_full.gif)

Nhìn ngay dưới tay áo khi bàn tay lên cao. Ở FIX3 có một mảng tối hình chữ nhật và góc túi bị khuyết. FIX4 thu gọn phần bù dưới tay và dựng lại góc túi cùng gấu áo. Mép túi và nách vẫn hơi gồ khi phóng lớn.

![FIX3 vs FIX4 · Hip pouch](pockets_FIX3_FIX4.gif)

[GIF cận vai](shoulder_FIX3_FIX4.gif) · [Đối chiếu trên ba màu nền](key_frames_FIX3_vs_FIX4.png)

## 17 lớp và 20 miếng phục dựng

Mỗi ô được phóng riêng cho dễ xem. Ô cuối là ảnh đầu vào. Tay vẫy có ba lớp riêng cho tay áo, cẳng tay và găng.

![Layers](layers-board.png)

[Layers PNG](layers/) · [Patches PNG](patches/)

## 22 xương ở tư thế nghỉ

Chấm vàng đánh dấu tâm xoay. Đuôi có ba xương nối tiếp để phần ngọn chuyển động theo phần gốc. Trong JSON, xem rig_spec.bones để lấy cây xương trên khung 415 × 732.

![Rig](rig-board.png)

## Godot · Wolf Lab

![Studio · Wave](studio_wolf_fix4_A.png)

Bản phát triển hiển thị ảnh tĩnh và chuyển động kèm xương. CPU dựng trước từ hệ xương và mesh mềm, Godot phát lại ở 20 khung/giây. GIF chính dài 5,5 giây với 110 khung. Đây là mẫu A có chỉnh mask thủ công và dùng hình tham chiếu bổ sung cho mắt, tay. Kết quả chưa chứng minh khả năng tự động trên ảnh khác. ZIP Windows 0.3.0 chưa có FIX4.
