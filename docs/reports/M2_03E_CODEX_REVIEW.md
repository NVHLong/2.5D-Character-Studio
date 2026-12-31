# M2-03E v1.0.0 · Nghiệm thu Codex

**Đạt theo [E01–E06](../architecture/M2_03E_ACCEPTANCE.md).** [Run Anti đã duyệt](../../runs/m2-03e/v1/run_1/m2_03e_manifest.json) SHA-256 F8B07E47F28A6348947B452831180D8E0116B9D8568D79BC5921ADDE9DBC57E1. [Run độc lập](../../runs/review-m203e-aa27/run/m2_03e_manifest.json) · [Mã đối chiếu](../../runs/review-m203e-aa27/audit.py) · [Kết quả](../../runs/review-m203e-aa27/audit.log).

| Mã | Kết quả |
|---|---|
| E01 | Kiểm nguồn thành công. 83 khóa duy nhất, giữ nhãn, đề xuất và phép đo của 7 vùng kế thừa D |
| E02 | Chạy lại Godot 4.7.2 headless với 25 tư thế và đủ đỉnh 12 mesh chính. Adapter đọc biến đổi xương, trọng số và biến đổi Polygon2D trong runtime để suy ra tọa độ sau biến dạng. Không đo pixel xuất hình |
| E03 | Kiểm lại 44.175 cặp tọa độ từ trace và đối chứng Python. Sai số lớn nhất 0,00007237 px tại left_forearm, bước 21, đỉnh 29. Ngưỡng 1 px |
| E04 | 12/12 lỗi lệch +3 px bị phát hiện. Tính lại dịch chuyển và sai số khi giữ nguyên vị trí nghỉ. 6/6 vùng tay đủ điều kiện đều bị bắt lỗi giả lập. Đùi, cẳng chân hai bên và tà trước, sau dịch chuyển dự kiến 0 px nên giữ review |
| E05 | Bộ thử đúng hash v1. [300 dòng sạch và 12 ca lệch](../../runs/review-m203e-aa27/5.log) đạt cả ba lượt. Trace, evidence, frozen_probes, region_checks_e và cấu hình trùng từng byte. [16/16 test E và D](../../runs/review-m203e-aa27/7.log), [D02 18/18](../../runs/review-m203e-aa27/6.log). [Anti báo 175/175 toàn kho](M2_03E_RESULT.md), Codex chạy lại các bộ liên quan |
| E06 | [Bảng kết quả](../../runs/review-m203e-aa27/run/m2_03e_tables.md) tách đúng 19 vùng đo, 13 đạt, 0 lỗi thật được phát hiện, 6 thiếu kích thích, 64 chưa đo. Ba vùng ngoài Character vẫn là mô phỏng |

[Log Godot Codex](../../runs/review-m203e-aa27/run/godot_headless.log) báo lỗi ghi nhật ký nội bộ user://logs. Mã thoát 0, log ngoài và trace đủ, trùng hai lượt Anti. Không ảnh hưởng kết quả đo.

## Hình minh họa và giới hạn

[GIF 25 tư thế](../../runs/review-m203e-aa27/sweep.gif) · [Khung 12](../../runs/review-m203e-aa27/pose12.png) · [Mã dựng](../../runs/review-m203e-aa27/preview.cjs). Codex dựng lại bằng tam giác và UV của A_split từ tọa độ thực đo 12 mesh, giữ lớp ngoài phạm vi ở vị trí nghỉ. Tốc độ minh họa 5 khung/giây. Không có lớp vá. Đây là bản xem thử kỹ thuật, không phải bản ghi màn hình Godot. Khung 12 thấy khe nách và viền sáng trong chân. Cần so trực tiếp với bản bật lớp vá trước khi kết luận về chất lượng xuất hình hoặc công bố.

Đề xuất bổ sung tư thế gập gối, bước chân và nâng riêng từng tà trước khi thử sửa tự động ở sáu vùng này. Giữ nguyên bộ 25 tư thế đã duyệt. Chưa giao mốc tiếp theo.
