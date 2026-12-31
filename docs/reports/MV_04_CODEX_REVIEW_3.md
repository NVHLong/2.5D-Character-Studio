# MV-04 · Codex nghiệm thu lần 3

**Đạt phạm vi đối chiếu đa góc và kiểm định nguồn. Mở MV-05 thử nghiệm.** Giữ front gốc làm chuẩn. [Bản sửa lần 2](MV_04_FIX_2_RESULT.md) · [Manifest đã duyệt](../../runs/mv-04/20261230-mv04-fix2/audit/mv04_manifest.json) · [Ảnh ưu tiên](../../runs/mv-04/20261230-mv04-fix2/audit/visuals/priority_axilla_and_rear_hem.png).

## Kết quả độc lập

- Quét lại bốn ảnh CPU. [Lượt chuẩn](../../runs/review-mv04-r3-f621/base/mv04_manifest.json) trùng 83 PNG, ma trận và bảng Markdown theo SHA-256. Nội dung analysis trùng Anti. Ma trận 88 ô gồm 54 đầy đủ, 17 một phần, 17 khuất. Kiểm tra các đường dẫn bằng chứng, số pixel mask, 11 hash bảo vệ và bốn cặp ảnh nguồn/chuẩn hóa.
- [Chạy tiếp từ dự đoán CPU độc lập](../../runs/review-mv04-r3-f621/replay.py) trên bản sao, chỉ thay đổi mốc và khung. Hai ca âm cũ khớp từng bộ 82 PNG, ma trận, bảng và analysis của Anti. Vai lệch 7,21% H bị đánh trượt. Vùng trắng bị từ chối. Khung tà sau trùng thân áo 100% bị loại vì nằm trên đai, xa chóp tà và trùng lớp khác. Ca bổ sung [đổi vị trí ủng trái sang ủng phải](../../runs/review-mv04-r3-f621/swap/part_view_matrix.json) cũng bị loại, lệch mốc cổ ủng 24,66% H.
- [Kiểm tra độc lập](../../runs/review-mv04-r3-f621/check.py) và [log](../../runs/review-mv04-r3-f621/check.log). Thử xóa lần lượt 8 khóa bằng chứng, danh sách rỗng và chỉ còn 5 nhãn. Không trường hợp nào được tin cậy hoặc được lấy hình dáng, màu. Ô đủ bằng chứng chỉ có khung được phép gợi ý hình dáng. Ca hợp lệ vẫn được nhận.
- [Hồi quy toàn bộ](../../runs/review-mv04-r3-f621/tests.log) với -X utf8, không đặt PYTHONUTF8, đạt 111/111. [Riêng MV-04](../../runs/review-mv04-r3-f621/utf8.log) với PYTHONUTF8=1 đạt 11/11. Hai ca CLI bao gồm kiểm tra cả bảng và JSON.

## Giới hạn chuyển tiếp

Chỉ 1/18 truy vấn vào nhóm tin cậy, mặt ngoài tà sau đối chiếu với chính mặt ngoài, cấm sao chép họa tiết. Không có nguồn tin cậy trực tiếp cho mặt lót. Với torso chính diện, mô tả vùng gợi ý màu sườn nhưng quyền máy đọc được cấm dùng màu này. Áp dụng quyền chặt hơn cho MV-05. Dùng đa góc để hướng dẫn hình dáng, lấy màu từ đích. Chưa chứng minh độ chính xác pixel ẩn hay mức cải thiện chuyển động.

## Tái lập từ gốc dự án

```powershell
$py = '.\.venv\Scripts\python.exe'
$env:ANALYSIS_DIR='runs/auto/benchmark/geometry-e4597eea'
$env:PYTHONUTF8=$null
& $py -B -X utf8 -m unittest discover -s tests
$out = 'runs/review-mv04-' + [guid]::NewGuid()
& $py -B -X utf8 scripts/mv04_multiview_correspondence.py --out-dir "$out/base"
Copy-Item runs/review-mv04-r3-f621/replay.py,runs/review-mv04-r3-f621/check.py -Destination $out
& $py -B -X utf8 "$out/replay.py"
& $py -B -X utf8 "$out/check.py"
$env:PYTHONUTF8='1'
& $py -B -m unittest discover -s tests -p test_mv04.py -v
```
