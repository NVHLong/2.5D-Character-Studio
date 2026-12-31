# MV-02 · Nghiệm thu độc lập của Codex

**ĐẠT cho quét và tách lớp tĩnh, mở MV-03 để so sánh.** Chưa xác minh độ chính xác giải phẫu hay mức sẵn sàng gắn xương. Giữ nguyên [bản giao Anti](MV_02_RESULT.md) và dùng [manifest](../../runs/mv-02/20261230-mv02-final/run_apose/mv02_manifest.json) cùng [số đo trực tiếp](../../runs/review-mv02-71ad52/audit.log) thay bảng chép tay khi có khác biệt.

## Kiểm chứng

- Quét lại A-pose MV-01 đã xác thực SHA-256, dừng sau base rồi tiếp tục cả quy trình 16 bước bằng CPU. [Log chạy tiếp](../../runs/review-mv02-71ad52/resume.log) ghi 137,98 giây. SHA-256 trùng 55/55 tệp trong export và visuals, gồm cả JSON khớp và quan hệ lớp. Bảy tệp được bảo vệ khớp hash ban đầu, gồm hai latest. [Unittest](../../runs/review-mv02-71ad52/tests.log) đạt 94/94.
- Đọc PNG độc lập. 18 lớp không rỗng và 18 mask đúng alpha trên 960×1600, đúng bên ở 6 cặp chi. 338.597 pixel thuộc lớp, 1.344 pixel dư trên 339.941 pixel foreground (0,395%). Không trùng. Trước cộng dư lệch 1.344 pixel, sau cộng dư lệch 0 trên cả RGBA. RGB hiển thị khớp ảnh nguồn chuẩn hóa. Cả 1.220 pixel pending và 14 pixel disputed nằm trong phần dư, unknown bằng 0. Kiểm tra 73 cặp tọa độ từ các nguồn ước lượng, sai số ánh xạ dưới 10⁻⁹ px.
- Đối chiếu [ảnh có nhãn](../../runs/mv-02/20261230-mv02-final/run_apose/visuals/local_crops_labeled.png) và [ảnh nền tối](../../runs/mv-02/20261230-mv02-final/run_apose/visuals/local_crops_unlabeled.png). Khe tay–tà rõ, giáp và bàn tay chia gần mép cổ tay. Viền sáng thấy ở tóc và ngón. Hông khuất vẫn là ước lượng dù hệ thống ghi 0 khớp ẩn. Tà sau chung hem, còn vòng hem–leg. Túi chung belt. Chưa có căn cứ xác nhận từng ngón hoặc từng nhãn đúng tuyệt đối.

## Đính chính báo cáo Anti

Bảng bbox mục 4 sai ở nhiều dòng. Toàn bộ bbox trong manifest khớp PNG khi lấy alpha > 0, tính cả hai đầu. Ví dụ left_shin là [553,1071,656,1491], right_forearm là [141,561,321,838]. Tiếp xúc bắp tay phải với thân theo manifest là 123 px, báo cáo ghi 118. Chỉ 702/1.344 pixel dư có y < 360. Không quy toàn bộ dư cho tóc–cổ.

Kiểm tra liên thông 8 hướng cho thấy 88/16 pixel ngoài mảng chính của cẳng chân trái/phải và 27/12 ở cẳng tay trái/phải. Có pixel alpha ≥128. Đây là nguy cơ kéo theo mảnh rời khi xoay. Không tự động xóa hoặc kết luận tất cả là lỗi. Các sai lệch mô tả trên không làm thay đổi tệp kết quả. MV-03 phải đo trực tiếp.

## Chuẩn đối chiếu và tái lập

fixtures/front.png trùng RGBA với original.png của front M1. Hash trial.json tại runs/auto/benchmark/trial-51659e71/front khớp metadata.trial của M1 và 18/18 lớp ở cả hai thư mục khớp source_layers. So sánh trước phục dựng.

Chạy từ gốc dự án với thư mục mới. [Mã đối chiếu](../../runs/review-mv02-71ad52/audit.py) đọc bản Anti và lượt chạy mới.

```powershell
$out = "runs/review-mv02-$([guid]::NewGuid())"
$py = '.\.venv\Scripts\python.exe'
& $py -B -X utf8 scripts/mv02_scan_apose.py --out-dir $out --stop-after base
& $py -B -X utf8 scripts/mv02_scan_apose.py --out-dir $out --resume
& $py -B -X utf8 runs/review-mv02-71ad52/audit.py $out
$env:ANALYSIS_DIR='runs/auto/benchmark/geometry-e4597eea'
& $py -B -X utf8 -m unittest discover -s tests
```
