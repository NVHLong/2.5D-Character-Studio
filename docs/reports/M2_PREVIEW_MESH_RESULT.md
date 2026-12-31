# M2-PREVIEW 0.3.0 · Mesh và vùng bị che

[Windows x64](../../releases/M2-PREVIEW-0.3.0/StudioPreview-0.3.0-windows-x64.zip) · [GIF chi tiết](../../releases/M2-PREVIEW-0.3.0/details.gif) · [Số đo](../../releases/M2-PREVIEW-0.3.0/metrics.json)

Đã tích hợp cho ảnh nhập qua Gắn xương. Giữ luồng 14 lớp của 0.2.0, chuyển nguyên lý lấy màu cùng lớp, lấy mẫu UV liên tục với alpha nhân trước và bù khe của M2-03G sang processing/preview_mesh.py. Mesh tự sinh và trọng số chuyển tiếp theo khớp thay cho bộ 34 lớp riêng của Front. Trọng số vùng đầu gối trải dọc đường gập để hạn chế rách tà áo. Lớp bù nằm sau ảnh gốc, chỉ mở rộng bên trong vùng khớp có lớp kề. Không suy diễn được hoa văn hoàn toàn khuất. Studio phát 48 ảnh đã dựng bằng CPU, chưa có trình sửa mesh trực tiếp.

Bản ghi rig.json phiên bản 2 chứa UV, tam giác, trọng số của từng lớp có pixel và thống kê surface từng khung. patches/ chứa vùng bù tách biệt với layers/. Dùng OpenCV 5.1.0.95 trong bộ xử lý portable. Có tệp giấy phép trong engine/packages/cv2.

## Đối chiếu với 0.2.0

Hai worker Windows chạy trên 5 PNG của fixtures. Mỗi cặp có cùng ảnh nghỉ, 14 PNG gốc và tọa độ xương cả 48 khung. 240 cặp tư thế. Không có tam giác đảo hướng, tỉ lệ diện tích nhỏ nhất 81,78% so với khi nghỉ. Trọng số không âm, tổng bằng 1. Kiểm tra Godot trên bản giải nén đạt RIG_OK và PREVIEW_OK. Bản thử chưa ký số, chưa đăng GitHub.

| GIF | Tam giác | Lượt pixel bù hiện ra | Lượt pixel trong lỗ nhỏ 0.2 → 0.3 |
|---|---:|---:|---:|
| [Front](../../releases/M2-PREVIEW-0.3.0/front.gif) | 1286 | 7403 | 127 → 102 |
| [Armor](../../releases/M2-PREVIEW-0.3.0/armor.gif) | 1792 | 13394 | 115 → 232 |
| [Cape](../../releases/M2-PREVIEW-0.3.0/cape.gif) | 2250 | 6600 | 89799 → 89796 |
| [Crossed](../../releases/M2-PREVIEW-0.3.0/crossed.gif) | 1446 | 3327 | 14701 → 15093 |
| [Spear](../../releases/M2-PREVIEW-0.3.0/spear.gif) | 1730 | 13908 | 3043 → 1172 |

Lượt pixel bù tính khi phần alpha đóng góp vượt 0,5. Lỗ nhỏ là miền liên thông alpha dưới 128, tối đa 256 pixel, không chạm biên canvas, cộng qua 48 khung. Có thể bao gồm khoảng trống hợp lệ của trang phục. Chỉ số này bỏ qua khe thông ra nền và không đánh giá độ đúng của màu bù. Armor và Crossed tăng, Cape gần như không đổi. Cần xem lại mask và thứ tự lớp ở tiếp xúc phức tạp trước khi phát hành ổn định.

![Khung 44 trên Armor](../../releases/M2-PREVIEW-0.3.0/knee.png)

Ví dụ kiểm tra sau khi xem hình, không phải kiểm định độc lập. Trên Armor khung 44, đường dọc cách tâm ảnh 122 px về phải, từ y tâm +108 đến +144, có 8 pixel alpha dưới 128 ở bản cũ và 0 ở bản mới. Đây là khe thông ra mép ngoài của vải.

## Tái kiểm tra

Dùng .venv/Scripts/python.exe -B scripts/build_preview_windows.py --out với thư mục mới. Bản đã kiểm tra ở runs/m2-preview/mesh-candidate2. Dùng engine/python.exe -B engine/worker.py với ba tham số là ảnh, thư mục đích mới và engine/models/pose.onnx của từng bản. Đặt kết quả theo tên ảnh không đuôi trong runs/m2-preview/rig-baseline và runs/m2-preview/mesh-v3. Chạy scripts/compare_preview_mesh.py bằng Python dự án để kiểm tra và dựng lại GIF trong mesh-v3-comparison.
