# M2-PREVIEW 0.2.0 · Windows x64

[ZIP Windows](../../releases/M2-PREVIEW-0.2.0/StudioPreview-0.2.0-windows-x64.zip) · [SHA-256](../../releases/M2-PREVIEW-0.2.0/StudioPreview-0.2.0-windows-x64.zip.sha256) · [Ghi chú phát hành](../../releases/M2-PREVIEW-0.2.0/RELEASE.md)

237.993.757 byte. Bản chưa ký số, chưa đăng GitHub. Giữ nguyên bản 0.1.0.
Đính kèm ZIP và SHA-256 trong GitHub Releases khi chủ dự án quyết định phát hành.

![Studio chạy thử Front từ ảnh nhập riêng](../../releases/M2-PREVIEW-0.2.0/autorig.png)

## Luồng xử lý

Studio và EXE dùng chung surface_preview.gd. Nút Gắn xương gọi tiến trình nền
preview_autorig.py. DWPose ước lượng khớp, MediaPipe Pose hỗ trợ mặt nạ.
Nền trong suốt được ưu tiên. Với nền phẳng, thuật toán loại màu nền từ biên.
Phân chia pixel dựa trên khoảng cách đến đoạn xương, bán kính và vùng liên thông.
Mỗi lớp nhận một phép biến đổi theo chuỗi xương cha. Xem trước thêm phần chồng
nhỏ tại khớp. Bốn đoạn 12 khung ở 10 fps gồm thở, hai tay riêng và hai chân.

Mỗi lượt tạo một thư mục AutoRig riêng trong user://. Các lớp PNG có kích thước
source_size. Trong rig.json, pivot và tip tính trên ảnh đã cắt. Cộng padding cho
cả hai trục để đặt lên rest.png. lines lưu đoạn xương từng khung đã cộng lề.
Khung tĩnh, ảnh lớp và hoạt ảnh ở lại máy cho tới khi người dùng xóa.

## Kết quả

- Đã kiểm tra Studio bằng Godot 4.7.2 ở 1280 × 720, Intel Iris Xe. Nạp Front,
  chọn lớp, giữ khung 19 khi tệp tiếp theo bị lỗi, trở về mẫu và đóng Preview.
- Đã kiểm tra 48 cặp mẫu M2-03G, phát lặp và alpha. EXE từ ZIP giải nén
  chạy worker kèm theo, đọc 14 lớp và 48 khung của một PNG trong suốt.
- 8 đầu vào đạt kiểm tra cấu trúc và chuyển động gồm 5 PNG front, armor,
  cape, crossed, spear, hai bản Front JPEG và WebP có tên tiếng Việt, cùng
  PNG alpha. 14 lớp ghép lại đúng từng pixel nhìn thấy của ảnh sau tách nền,
  không trùng quyền sở hữu. Mỗi đoạn có ít nhất 5 hình khác nhau và khung
  xương thay đổi. Tệp gốc giữ nguyên. Từ chối đúng ảnh trắng và ảnh rộng 8193 px.
- Chưa đo độ chính xác theo nhãn thủ công. Cape và crossed bật cảnh báo.
  Có thể hở vai, nhầm lớp áo, vũ khí hoặc chân. Chưa có mesh mềm, phục dựng
  M2-03G tự động trên ảnh riêng hay rig sinh vật. Chưa thử trên máy Windows sạch.

## Tái kiểm tra từ thư mục gốc

Dùng thư mục đầu ra mới mỗi lần đóng gói. Cần môi trường phát triển của dự án,
hai mô hình đã kiểm tra và template Windows 4.7.2.

```powershell
.\.venv\Scripts\python.exe -B scripts/build_preview_windows.py --out runs/m2-preview/rig-candidate2
.\.venv\Scripts\python.exe -B scripts/check_preview_autorig.py "runs/m2-preview/rig-candidate2/Offline Test/StudioPreview-0.2.0-windows-x64"
```

Nhật ký bản này ở runs/m2-preview/rig-candidate1/logs và runs/m2-preview/build/rigcapture.log.
