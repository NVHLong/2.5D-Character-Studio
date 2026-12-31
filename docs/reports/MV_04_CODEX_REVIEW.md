# MV-04 · Nghiệm thu lần 1 của Codex

**Chưa đạt.** Giữ bản giao để đối chiếu. Chưa dùng nhóm nguồn tin cậy để phục dựng MV-05.

## Kết quả chạy độc lập

[Chạy CPU](../../runs/review-mv04-b67a41/rerun.log) trên bốn ảnh và cấu hình gốc. [Kiểm tra](../../runs/review-mv04-b67a41/check.py) và [log](../../runs/review-mv04-b67a41/check.log) xác nhận 83/83 PNG trùng SHA-256, ma trận và mục analysis trùng bản Anti. 22 × 4 ô gồm 54 đầy đủ, 17 một phần, 17 khuất. 71 mask có số pixel khớp, ô khuất không có mask. 11 hash bảo vệ và bốn tệp nguồn slot khớp. [Unittest](../../runs/review-mv04-b67a41/tests.log) đạt 106/106. Mask phân tích nằm trong khung quan sát, chưa xác minh độ chính xác giải phẫu từng pixel.

[Ảnh soi vai và tà](../../runs/mv-04/20261230-mv04-final/audit/visuals/priority_axilla_and_rear_hem.png) cho thấy góc nghiêng lộ một phần vải sườn, mặt ngoài tà sau có thêu khác hai chóp tối nhìn từ trước. Giữ quy tắc không chép hoa văn mặt lưng lên mặt lót. Cặp duy nhất được tin cậy trong 18 truy vấn là mặt lưng tà sau với chính mặt lưng. Chưa có cặp tin cậy trực tiếp cho mặt lót.

## Hai lỗi chặn nghiệm thu

Đã chạy lại CLI bằng [bản sao cấu hình thử lỗi](../../runs/review-mv04-b67a41/negative.json), chỉ dịch mốc vai trái ở back xuống 100 px và đặt khung rear_hem của back vào [0,0,32,32]. Không sửa ảnh hoặc cấu hình dự án. CLI thoát 0. Xem [manifest](../../runs/review-mv04-b67a41/negative/mv04_manifest.json) và [ma trận](../../runs/review-mv04-b67a41/negative/part_view_matrix.json).

1. Trong processing/mv04_correspondence.py, analyze_8_regions_and_mv05_recommendations gán sẵn consistent_within_1_5pct và asymmetric_pouch_consistent bằng True. Vai lệch 7,21% H vẫn báo đạt 1,5% và ghi ≤0,6%. front_vs_sides chỉ tính bên trái. Độ lệch dọc tuyệt đối chưa kiểm chứng ánh xạ hai chiều hay tỷ lệ cục bộ.
2. build_part_view_matrix cho ô tà sau full/high dù fg_pixels_in_box và parsing_pixels_in_box bằng 0, không có mask, tọa độ ngược y = −10,81. evaluate_correspondence_pair vẫn cho allowed_in_trusted và can_reference_color bằng true. [Thử riêng trong bộ nhớ](../../runs/review-mv04-b67a41/check.log) còn cho thấy bỏ hết bằng chứng và đặt confidence=rejected vẫn được chấp nhận. Đây là lỗi kiểm định trên dữ liệu thử, không phải kết luận ảnh tà sau thật bị trắng.

## Tái lập từ thư mục gốc

```powershell
$py = '.\.venv\Scripts\python.exe'
$out = 'runs/review-mv04-' + [guid]::NewGuid()
& $py -B -X utf8 scripts/mv04_multiview_correspondence.py --out-dir "$out/base"
& $py -B -X utf8 scripts/mv04_multiview_correspondence.py --out-dir "$out/negative" --checkmarks runs/review-mv04-b67a41/negative.json
$env:ANALYSIS_DIR='runs/auto/benchmark/geometry-e4597eea'
& $py -B -X utf8 -m unittest discover -s tests
```
