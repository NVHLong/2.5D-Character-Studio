# M2-03D v1.0.0 · Nghiệm thu Codex

**Đạt D01–D06 theo [hợp đồng v1](../architecture/M2_03D_ACCEPTANCE.md).** Chọn [run_1](../../runs/m2-03d/v1/run_1/m2_03d_manifest.json) làm đầu vào M2-03E. Kiểm chứng trên dữ liệu Godot đã lưu và mẫu tổng hợp, chưa chạy lại trình dựng Godot.

| Tiêu chí | Bằng chứng |
|---|---|
| D01 | [Đối chiếu độc lập](../../runs/review-m203d-12bc/audit.log) đủ 83 khóa và giữ nguyên nhãn thủ công cùng đề xuất ẩn nhãn. 4 vùng ủng có trace, 3 vùng đo mô phỏng, 76 vùng review |
| D02 | SHA-256 đúng bản khóa. [18/18 ca](../../runs/review-m203d-12bc/2.log) đạt |
| D03 | Tính lại các cực trị theo pha và vị trí bước trên hai trace 25 bước. Cổ ủng weighted sai số 0 px, độ gập trái/phải 11,272 và 10,888 px. Mẫu rigid sai 7,517 px bước 9 và 6,674 px bước 10, độ gập đều 0. Cả hai đế đạt khi nhấc gót. [9/9 ca chèn lỗi](../../runs/review-m203d-12bc/run1/fault_probes.json) định vị đúng. Codex chèn riêng bốn lỗi mesh tại từng bước, phát hiện đúng 100/100 |
| D04 | Tính lại khoảng cách từ tọa độ từng bước. Ba mẫu sạch không báo sai. Đuôi, nắp rương, nền lệch lần lượt 3, 2 và 1 px đều bị phát hiện đúng bước 2 |
| D05 | Hai lượt Codex và hai lượt Anti trùng từng byte trên 5 tệp dữ liệu JSON ngoài manifest. [9/9 test chuyên biệt](../../runs/review-m203d-12bc/5.log), [C02](../../runs/review-m203d-12bc/6.log) và [C05](../../runs/review-m203d-12bc/7.log) đều đạt. [Anti báo 168/168 toàn kho](M2_03D_RESULT.md). Codex chạy lại các bộ liên quan |
| D06 | [Bảng kết quả](../../runs/review-m203d-12bc/run1/m2_03d_tables.md) tách nguồn và mẫu số. Phân biệt lỗi mẫu đối chứng với trạng thái chạy. Có chỉ số, ngưỡng, bước và nguồn trong các tệp chi tiết |

[Tái kiểm tra số liệu](../../runs/review-m203d-12bc/audit.py) từ gốc bằng Python trong .venv. Độ phủ 7/83 (8,4%) chỉ phản ánh phép đo hiện có. Kết quả chưa xác nhận được chuyển động toàn thân, chất lượng đường nối hoặc ảnh thật ở ba pipeline còn lại.
