# M2-03B fix4 · Nghiệm thu G5 lần 5

**Chưa đạt bảo toàn tệp riêng. Giữ M2-03C đóng.** Đồng bộ quyết định resume và verify đạt trong các ca đã thử. Còn một lỗi ở bước lập danh sách tệp được phép dọn. [Bản giao](M2_03B_RESULT.md) · [Yêu cầu lần trước](M2_03B_FIX3_CODEX_REVIEW.md).

## Lỗi chặn đã tái hiện

Trên bản sao riêng của fix4, tạo ba tệp văn bản thử, ghi SHA-256 và chạy verify thành công **trước khi làm hỏng mesh**. Đây là điểm khác với ca thử chỉ thêm ghi chú sau khi đã có lỗi. Sau đó thay bundle/meshes.json bằng {} trên bản sao và chạy resume.

| Đường dẫn | Trong danh sách ban đầu | Sau verify hợp lệ | Sau resume dựng lại |
|---|---|---|---|
| godot_g4/review/note.txt | Không | Bị nhận quản lý | Mất |
| godot_fix1_reg/poses_39/artist.txt | Không | Bị nhận quản lý | Mất |
| godot_ref_margin/personal.txt | Không | Bị nhận quản lý | Mất |

Lệnh resume trả 0, đặt prepared_awaiting_godot và 5 bước chờ. Trạng thái xử lý mesh đúng nhưng cả ba tệp đã bị xóa. Toàn bộ dữ liệu bị mất trong phép thử là tệp đánh dấu do Codex tự tạo. Không thao tác trên dự án thật của người dùng.

Trong [processing/m2_03b_pipeline.py](../../processing/m2_03b_pipeline.py) dòng 3412–3426, finalize_m2_03b_after_godot đưa mọi tệp dưới ba tiền tố Godot vào managed_verify_files. Khi cache sai, _detect_unmanaged_files tin danh sách đó và _cleanup_managed_files_only xóa theo đường dẫn. Việc chuyển từ xóa cả thư mục sang xóa từng tệp vẫn cần danh sách đầu ra chính xác.

## Phần đã đạt

4/4 bài kiểm thử chọn lọc đạt trong 124,344 giây.

- Hai đường chạy cùng gọi evaluate_godot_evidence_and_gate. Với độ trôi giả lập 9 px ở idle 60 FPS, vượt ngưỡng 0,05 px, resume hạ trạng thái, xóa kết luận cũ và yêu cầu chạy lại. Verify từ chối với clip_drift. Kiểm thử dự án bao gồm thiếu vòng, thiếu pose, thiếu bước và PNG hỏng.
- Khi cache bị hỏng cùng ba tệp ở notes/custom.txt, visuals/manual_notes.txt và bundle/custom.txt, công cụ dừng an toàn. Đường dẫn và SHA-256 của cả ba vẫn nguyên. Lượt sạch giữ trạng thái đạt.
- [So sánh riêng](../../runs/review-m203b-fix4-5c17/check.log) và [kiểm kê](../../runs/review-m203b-fix4-5c17/inventory.log) xác nhận 69/69 tệp khóa, 37 mesh, 22 xương. 534 PNG gồm bốn bảng ảnh và tệp m2_03b_tables.md trùng fix3. Đợt này dùng CLI và đầu ra Godot Anti đã bàn giao, không render lại hay chạy toàn bộ 144 bài.

## Điều kiện đóng lỗi

Dùng danh sách đường dẫn dự kiến theo từng tệp khi đăng ký và trước khi dọn, hoặc giữ nguyên run cũ rồi tạo run mới riêng. Không nhận quyền xóa chỉ theo tên thư mục. Danh sách fix4 sạch hiện có 132 PNG Godot, 5 báo cáo JSON, 4 ảnh tổng hợp và bảng Markdown. Mã nên lấy đường dẫn từ hợp đồng đầu ra, không chỉ so số lượng. Với manifest cũ đã nhận nhầm tệp, nếu không xác định được quyền quản lý, dừng an toàn và bảo toàn dữ liệu.

Thử vòng đời ghi chú → verify thành công → mesh lỗi → resume, kiểm tra đường dẫn và hash sau mỗi bước. Xác minh cả trường hợp danh sách cũ chứa tên ghi chú. Giữ các ca hiện có, tránh mở rộng sang thuật toán phục dựng.

[Mã tái hiện](../../runs/review-m203b-fix4-5c17/audit.py) · [Log CLI](../../runs/review-m203b-fix4-5c17/audit.log) · [Các bài kiểm thử đã chạy](../../runs/review-m203b-fix4-5c17/tests.log). Từ gốc dự án, chép audit.py vào thư mục thử trống mới, chỉ định src là run cần thử và chạy bằng .venv/Scripts/python.exe -B -X utf8. Chỉ sử dụng các bản sao dành riêng cho kiểm thử.
