# MV-01 · Nghiệm thu và đối chiếu Sleepy Character Lab

**Đạt để thử tách lớp A-pose riêng ở MV-02.** [Báo cáo Anti](MV_01_RESULT.md) · [Bảng năm ảnh](../../runs/review-mv01-824637cc/run%201/visuals/comparison_sheet_5views.png) · [Manifest kiểm tra](../../runs/review-mv01-824637cc/run%201/mv01_manifest.json).

## Kết quả chạy độc lập

- Hai thư mục mới có dấu cách, mỗi lượt 18 PNG. Mã băm toàn bộ PNG và số đo deviations giống cả hai lượt Anti. Chạy lại trên thư mục đã có kết quả trả mã 1. [Python 89/89](../../runs/review-mv01-824637cc/tests.log) gồm 7 ca MV-01.
- Kiểm tra SHA-256 của 8 tệp nguồn, đối chiếu trực tiếp từng ô với bảng 2×2. Dựng lại năm ảnh và năm mask bằng ma trận manifest, so với đầu ra được 0 pixel khác. Mọi điểm mask nguồn nằm trong khung, sai số khứ hồi tọa độ dưới 10⁻⁶ px.
- Canvas 960×1600. A-pose giữ tỷ lệ 1×, tịnh tiến (−862,5, +33) px, có nội suy nửa pixel theo X. Bốn góc được phóng khoảng 2×. Biên mask tóc và đế giày dao động 1 px quanh y=106 và y=1493 do lấy mẫu. Không thấy cắt tay, chân hoặc lật hướng. Mask đo dùng cho hình học, chưa phải alpha tách nền đã nghiệm thu.
- So với chính diện Flow, A-pose có vai thấp hơn 15,83 px, đai thấp hơn 34,47 px, mép tà thấp hơn 33,97 px, cổ ủng cao hơn 5,83 px. Đây là mốc hình ảnh. Đường tách hai chân không xác định chính xác khớp hông. Không sao chép nhãn hay pixel giữa các góc.

## Bài học từ thư mục research

[Sleepy Character Lab](https://github.com/sleepy-zone/sleepy-character-lab/tree/main/research) tách riêng các thử nghiệm. Các thông số dưới đây do tác giả công bố. Codex đọc tài liệu và mã nguồn công khai, chưa chạy lại demo.

- [Ivory V4-A.6](https://github.com/sleepy-zone/sleepy-character-lab/blob/main/research/ivory-360-v4a/README.md) là chuỗi 2D quay ngang dựng trước. Họ căn 16 hướng cách 22,5°, dùng [RIFE qua ONNX Runtime trên CPU](https://github.com/sleepy-zone/sleepy-character-lab/blob/main/research/ivory-360-v4a/interpolate.py) tạo 192 khung, sau đó nội suy hai chiều thành 384 khung. Theo [tổng quan](https://github.com/sleepy-zone/sleepy-character-lab/blob/main/research/README.md), nguyên liệu gốc của thí nghiệm không phát hành cùng kho.
- Điều đáng áp dụng ngay là kiểm tra từng vùng nhỏ. Họ [xử lý riêng chân trước và chân sau](https://github.com/sleepy-zone/sleepy-character-lab/blob/main/research/ivory-360-v4a/layers42.py) và [đo độ ổn định của đường bao](https://github.com/sleepy-zone/sleepy-character-lab/blob/main/research/ivory-360-v4a/check.mjs). Với A-pose, ưu tiên cận cảnh tóc–cổ, nách, giáp–cổ tay, đai–tà, khe chân và ủng. Theo dõi từng lỗi thay vì chỉ đo ảnh ghép cuối.
- [Ivory 3D V3.9](https://github.com/sleepy-zone/sleepy-character-lab/blob/main/research/ivory-3d/README.md) có sẵn mô hình GLB, quy trình tinh chỉnh cần lưới đầu vào. Không có căn cứ từ demo đó để kết luận năm ảnh này đủ cho dựng lưới hay gắn xương tự động.
- Bốn hướng của ta cách nhau khoảng 90°. A-pose là tư thế khác ở chính diện. Hoãn nội suy 360° và nghiên cứu vật liệu đến sau khi xác minh tách lớp. Nếu thử riêng sau này, cần các góc trung gian cùng tư thế, đối chiếu che khuất và kiểm tra điểm nối vòng. Không đưa tài sản hoặc mô hình của dự án ngoài vào benchmark.
