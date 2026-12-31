# M2-03F v1.0.0 · Nghiệm thu Codex

**Chưa đạt F01, P1 duyệt nhầm bước trùng.** Chưa mở M2-03G. [Hợp đồng](../architecture/M2_03F_ACCEPTANCE.md) · [Bàn giao](M2_03F_RESULT.md) · [Run độc lập](../../runs/review-m203f-3c21/run/m2_03f_manifest.json).

[GIF so sánh](../../runs/m2-03f/v1/run_1/comparison.gif) · [Trước](../../runs/m2-03f/v1/run_1/before.gif) · [Sau](../../runs/m2-03f/v1/run_1/after.gif) · [Bốn khung kiểm tra](../../runs/review-m203f-3c21/check.png). Đây là các lỗi giả lập. Bản sạch không phát hiện lỗi rig theo chỉ số F. Viền sáng mặt trong đùi và dưới tà vẫn thấy, thuộc B01.

| Mục | Kết quả trên dữ liệu hợp lệ |
|---|---|
| F01 | Nguồn khóa và chống ghi đè đạt. Chặn vì thiếu xác minh danh tính bước ở trace 48 khung |
| F02 | Chạy lại Godot 4.7.2 headless. Cả sáu vùng và hai ủng dịch chuyển trên 2 px, trôi phía đối diện 0 px. Sai số sạch so FK tối đa 0,000148 px |
| F03 | Bộ sửa dùng hình học, neo và khung chẵn. [Đối chiếu](../../runs/review-m203f-3c21/audit.log) sửa 31 đỉnh cẳng chân trái, 95 đỉnh phải và hai neo tà, khớp bản gốc |
| F04 | [Bốn ca](../../runs/review-m203f-3c21/5.log) giảm từ 114,051 / 68,250 / 5,850 / 5,850 px xuống 0 px trên bộ đo. Vùng khác không trôi. [Ứng viên gây hại](../../runs/review-m203f-3c21/run/rejected_candidate_proof.json) bị loại, hash khôi phục đúng |
| F05 | Đạt. Ba GIF 48 khung, 100 ms mỗi khung và lặp. Xem khung 6, 18, 30, 42 có nhãn, ảnh cận và tà sau tách lớp. Ảnh dựng từ tọa độ Godot |
| F06 | 13 tệp giống từng byte giữa hai lượt Anti và lượt Codex. Hồi quy E 25 tư thế sai số tối đa 0,0000724 px. D02 đạt 18/18, [22/22 test D–F](../../runs/review-m203f-3c21/7.log) đạt, Anti báo 181/181 toàn kho. Trace tạm bị xóa sau chạy, comparison.json không lưu ID bước để xác minh lại F01 |

Godot trong môi trường Codex báo lỗi ghi user://logs. Log ngoài và đầu ra đầy đủ, không có sai khác trong 13 tệp đối chiếu.

## Ca tái hiện F01 v1

[Bộ kiểm bước](../../scripts/accept_m203f_steps.py) chạy pipeline thật, chỉ thay dữ liệu trả về ở lần đọc trace Godot thứ hai bằng bản sao có khung 6 lặp ở vị trí 7. Nguồn và mã sản phẩm giữ nguyên. [Log](../../runs/review-m203f-3c21/steps.log) · [Manifest duyệt nhầm](../../runs/qa-f01-22syx6ht/run/m2_03f_manifest.json) · [Kiểm lại số liệu](../../runs/review-m203f-3c21/audit.py).

Chỉ còn 47 ID duy nhất trong 48 dòng. [Bộ nhập](../../processing/motion_repair_f.py#L233) đọc rồi trả trace, [bộ chấm](../../processing/motion_repair_f.py#L1318) phân chẵn lẻ theo vị trí. Bước tối ưu 6 lọt vào tập độc lập, sai số cực đại lẻ đổi từ 106,520885 thành 114,151629 px. Trạng thái vẫn completed_verified. [Bộ kiểm GIF cũ](../../runs/review-m203f-3c21/bad.log) chỉ có mảng tọa độ nên không phát hiện được. Ca bổ sung thực thi điều kiện từ chối bước thiếu hoặc trùng đã khóa trong F01, không đổi tiêu chí số hoặc hình ảnh.
