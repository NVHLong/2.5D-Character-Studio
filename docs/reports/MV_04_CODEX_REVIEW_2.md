# MV-04 · Codex nghiệm thu lần 2

**Chưa đạt kiểm định nguồn tham chiếu. Chưa mở MV-05.** Hai lỗi ở lần đầu đã được sửa trên đúng ca tái lập. Hai ca bổ sung cho thấy bộ lọc còn cho phép tham chiếu sai. Các ca dùng bản sao, không thay đổi ảnh và cấu hình gốc.

## Bằng chứng độc lập

- [Lượt chuẩn](../../runs/review-mv04-fix-56ac21/base/mv04_manifest.json) trùng bản Anti 83 PNG, ma trận 22 × 4, bảng Markdown và nội dung analysis. Đã kiểm tra hash 11 tệp bảo vệ cùng 4 ảnh nguồn và 4 ảnh chuẩn hóa. Quyền tham chiếu mặt ngoài tà sau không áp dụng cho mặt lót.
- [Lượt lỗi lần 1](../../runs/review-mv04-fix-56ac21/negative/mv04_manifest.json) trùng bản sửa 82 PNG, ma trận, bảng và analysis. Mốc vai lệch 7,21% bị đánh trượt và vùng trắng 0 pixel bị từ chối cả hình dáng lẫn màu. 
- [Mã kiểm tra](../../runs/review-mv04-fix-56ac21/check.py) và [số đo](../../runs/review-mv04-fix-56ac21/check.log) lưu tại thư mục nghiệm thu. Chạy từ gốc bằng `.\.venv\Scripts\python.exe -B -X utf8 runs/review-mv04-fix-56ac21/check.py` để đọc lại ba lượt đã lưu và thử trực tiếp hàm kiểm định.

## Hai lỗi cần sửa

1. **Trường bằng chứng vắng mặt vẫn được duyệt.** Trong processing/mv04_correspondence.py, evaluate_correspondence_pair chỉ kiểm tra trường khi có khóa và mặc định has_parsing_mask bằng True. Dùng ô rear_hem/back chuẩn, đặt evidence_paths=[] bị chặn, nhưng xóa hẳn khóa trả về allowed_in_trusted, can_reference_shape và can_reference_color đều True. Chỉ giữ năm nhãn view_id, part_id, body_side, visibility_level, visible_surface cũng được duyệt. Đây là thử nghiệm trực tiếp hàm trên dữ liệu thiếu.
2. **Vùng thân áo được duyệt làm tà sau.** [Cấu hình thử](../../runs/review-mv04-fix-56ac21/wrong_region.json) chỉ đổi observed_part_boxes.rear_hem ở back thành [430,400,530,500]. Vùng này nằm trên đai y=602, cách xa chóp tà y=932. Toàn bộ 10.201 pixel mask trùng torso. [Ma trận](../../runs/review-mv04-fix-56ac21/wrong_region/part_view_matrix.json) vẫn đánh full/high. [Manifest](../../runs/review-mv04-fix-56ac21/wrong_region/mv04_manifest.json) cho phép cả hình dáng và màu. Đây là lỗi qua CLI với thông tin vùng và mốc mâu thuẫn, không phải khẳng định khung gốc của Anti sai.

## Tái lập ca sai vùng

```powershell
$out = 'runs/review-mv04-wrong-' + [guid]::NewGuid()
.\.venv\Scripts\python.exe -B -X utf8 scripts/mv04_multiview_correspondence.py --out-dir $out --checkmarks runs/review-mv04-fix-56ac21/wrong_region.json
```

## Hồi quy Windows

[Lượt toàn bộ](../../runs/review-mv04-fix-56ac21/tests.log) với ANALYSIS_DIR=runs/auto/benchmark/geometry-e4597eea và python -B -X utf8 -m unittest discover -s tests đạt 109/110. Ca test_cli_negative_json_end_to_end_json_and_tables trả mã 1, luồng đọc stderr gặp UnicodeDecodeError. Chạy lại [riêng MV-04](../../runs/review-mv04-fix-56ac21/utf8.log) với PYTHONUTF8=1 kế thừa xuống tiến trình con đạt 10/10. CLI chạy trực tiếp với -X utf8 đạt cả hai ca chuẩn và âm. Kiểm tra mã hóa hai tiến trình trước khi kết luận nguyên nhân chi tiết.
