2.5D CHARACTER STUDIO   /   COMMUNITY PREVIEW 0.3.0
Windows x64   •   Godot 4.7.2   •   Offline CPU   •   VI / EN

TIẾNG VIỆT
Giải nén toàn bộ ZIP vào đường dẫn ngắn. Giữ engine, frames và PCK cạnh
StudioPreview.exe. Mở EXE và chọn VI. Bản thử chưa ký số. Chỉ chạy tệp
từ nguồn tin cậy sau khi đối chiếu SHA-256. Không cần cài Godot hay Python.
Nếu bộ xử lý không chạy, kiểm tra Microsoft Visual C++ Redistributable x64.

1. Bấm Gắn xương và chọn PNG, JPEG hoặc WebP tĩnh, tối đa 20 MB,
   16.777.216 pixel, mỗi cạnh từ 64 đến 8192 pixel. Nên dùng một người
   toàn thân nhìn thẳng, tay chân tách nhau, nền trong suốt hoặc đơn sắc.
2. Đợi máy dựng 48 khung. So sánh với ảnh đã tách nền. Chọn từng lớp ở
   bên trái, bật/tắt Khung xương ở bên phải. Bốn nút nhảy đến tư thế giữa
   từng đoạn. Space phát/dừng, ← → từng khung, cuộn để phóng to, kéo để
   di chuyển, nhấp đúp để vừa khung.
3. Mở thư mục kết quả để lấy layers (14 PNG), rig.json, rest.png và frames.
   Dữ liệu được giữ tại %APPDATA%\Godot\app_userdata\StudioPreview\AutoRig.
   Mỗi lượt tạo thư mục riêng. Tự xóa khi không cần. Xuất PNG lưu khung
   bên phải khi so sánh, không kèm xương. Chọn Ảnh tĩnh để xuất bên trái.
4. Mẫu Front dùng dữ liệu phục dựng sẵn M2-03G. Sửa viền chỉ xử lý PNG
   trong suốt tối đa 2048 × 2048. Ảnh riêng dùng mesh tam giác và lớp bù, thu
   gọn tối đa 600 × 720 trước khi thêm lề. Có thể hở khớp, mất chi tiết,
   nhầm tay bắt chéo, váy, áo choàng và vũ khí. Xem patches để kiểm tra vùng bù.
   Màu được ước lượng từ cùng lớp, không khôi phục được hoa văn bị che.
   Không sửa tệp gốc hay gửi ảnh đi. Khi báo lỗi hãy ghi phiên bản Windows,
   định dạng, tư thế và số khung. Chỉ chia sẻ ảnh bạn được phép công bố.

ENGLISH
Extract everything to a short path. Keep engine, frames and the PCK beside
StudioPreview.exe. Verify the SHA-256 from a trusted source. This build is
unsigned. No separate Godot or Python install required. If the engine fails,
check the Microsoft Visual C++ x64 Redistributable.

1. Open StudioPreview.exe and choose Auto rig. Pick a still PNG, JPEG or
   WebP up to 20 MB, 16,777,216 pixels, 64–8192 pixels per side. Use one
   upright front-facing person with limbs apart on transparent or plain ground.
2. Wait for 48 frames. Compare the cutout or individual layers on the left
   with motion on the right. Toggle Skeleton. Space plays or pauses, arrows
   step, wheel zooms, drag pans, double-click fits. Segment buttons seek.
3. Show output folder opens 14 PNG layers, rig.json, rest.png and frames in
   %APPDATA%\Godot\app_userdata\StudioPreview\AutoRig. Each run stays there
   until manually removed. Export PNG saves the right frame in Compare,
   without bones. Choose Still for the left image. Files stay local and your
   original is unchanged.
4. Front demo uses precomputed M2-03G frames. Edges handles transparent PNG
   up to 2048 × 2048. Your rig uses weighted triangles at up to 600 × 720 plus
   margins. Expect gaps and errors with crossed limbs, garments and weapons.
   See patches for inferred fills from nearby colors. Hidden patterns may be lost. Report Windows version, file format,
   pose and frame number. Only share images you have permission to publish.

Notices / Giấy phép
THIRD_PARTY_NOTICES.txt, engine/LICENSE.txt, engine/licenses,
engine/packages/onnxruntime, engine/packages/cv2 and engine/models.
