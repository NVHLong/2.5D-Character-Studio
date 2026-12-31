# M2-PREVIEW 0.1.0 · Windows x64

**Đã tạo bản thử, chưa đăng GitHub.** [Thư mục phát hành](../../releases/M2-PREVIEW-0.1.0/) · [Ghi chú song ngữ](../preview/RELEASE.md) · [Hướng dẫn](../preview/README.txt) · [Ảnh chụp](../../releases/M2-PREVIEW-0.1.0/StudioPreview.png).

## Phạm vi

Trong RUN_STUDIO.bat chọn M2 · Preview. Màn hình dùng chung [surface_preview.gd](../../godot/studio/surface_preview.gd) với bản chạy độc lập. Đóng bằng Trở về hoặc Esc để quay lại cùng phiên Studio. Bản ZIP chỉ mở màn hình thử, không chứa trình chỉnh sửa M1.5, mô hình AI hoặc Python. 48 cặp RGBA lấy từ [M2-03G lượt 2](M2_03G_RESULT.md), giữ nguyên từng byte. Nút Trước và Sau chuyển cặp ảnh kết quả đã dựng. Không tính lại mô phỏng tại thời điểm phát.

Mở PNG là bộ thử viền ảnh tĩnh riêng. Giữ alpha, tìm màu đục gần nhất theo bốn hướng trong phạm vi 4 px cho pixel sáng bán trong suốt. Có thể ảnh hưởng điểm sáng có chủ ý. Không tự tách lớp, gắn xương hay sinh clip cho ảnh riêng. Xuất bản Sau khi đang so sánh, bản Trước khi đang xem trước. Chưa kiểm thử trên máy Windows thứ hai.

## Kiểm chứng

- [Kiểm thử tích hợp](../../scripts/check_preview_studio.gd) mở bảng, chuyển khung, chọn phân đoạn, phát, đổi nền, zoom, nhập PNG, về mẫu, đóng và giữ chế độ làm việc. [Log xuất](../../runs/m2-preview/build/studio.log) xác nhận alpha và hash hai PNG khớp. Kiểm tra có ghi ảnh tạo ba PNG thử trong user://Exports của Studio phát triển.
- [Kiểm thử EXE giải nén](../../runs/m2-preview/candidate1/logs/unpacked.log) đọc 48 cặp ảnh, lặp và thử xử lý alpha. [GPU thực](../../runs/m2-preview/build/win-gui.log) khởi động OpenGL 3.3 Intel Iris Xe ở 1280 × 720. Kiểm thử tập trung phần Preview, chưa chạy lại toàn bộ kho trong mốc này.
- [Đóng gói](../../scripts/build_preview_windows.py) dùng danh sách cho phép gồm 100 tệp, kiểm CRC, so SHA-256 sau giải nén vào đường dẫn có khoảng trắng. Không kèm log, nguồn riêng, đường dẫn tuyệt đối của dự án hoặc tài khoản người dùng. Godot báo lỗi ghi thiết lập editor ngoài sandbox khi tạo PCK. Tệp xuất qua kiểm thử cả trước và sau nén.
- EXE chưa ký. Dùng template chính thức [Godot 4.7.2 stable](https://github.com/godotengine/godot-builds/releases/tag/4.7.2-stable), mục templates/windows_release_x86_64.exe trong gói export_templates.tpz. Đã đối chiếu kích thước và CRC với mục lục ZIP, khóa SHA-256 cục bộ trong script. [Thông báo phần mềm đi kèm](../../scripts/preview_notices.gd) lấy từ Engine.

## Tạo lại và chia sẻ

Từ gốc dùng thư mục mới. Nếu chuyển máy, truyền thêm --godot và --template trỏ đến hai tệp thực thi nêu trên. Cần kết quả G đã kiểm trong runs để đóng gói.

```powershell
.\.venv\Scripts\python.exe -B scripts/build_preview_windows.py --out runs/m2-preview/rebuild01
```

Trước khi công bố, xác nhận quyền chia sẻ hình nhân vật Front và bản phái sinh. Chọn GitHub Releases, đánh dấu pre-release và đặt tag v0.1.0-preview.1. Dán RELEASE.md, kéo ảnh minh họa vào mô tả. Đính kèm ZIP cùng tệp .sha256. Không cần công khai toàn bộ workspace. Chưa cấp giấy phép nguồn mở cho dự án hoặc tài sản mẫu.

SHA-256 của ZIP 66.006.077 byte là `bf8b8993a9927724829deacbf8b37ed9532cd3a8d75961b1a4db4f2d10f5327f`.
