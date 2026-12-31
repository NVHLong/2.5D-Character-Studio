# M2-03B fix5 · Nghiệm thu theo G5 v1

**Đạt G5-01 đến G5-06. Đóng lỗi bảo toàn tệp của fix4 và giao M2-03C.** Lấy [manifest fix5](../../runs/m2-03b/20261230-m2-03b-fix5/run_1/m2_03b_manifest.json) làm chuẩn đầu vào. [Bộ tiêu chí khóa](../architecture/M2_03B_G5_V1.md) · [Báo cáo Anti](M2_03B_RESULT.md).

## Đối chiếu độc lập

Đã kiểm tra hash bộ thử, đọc mã thay đổi và chạy CLI trên bản sao. SHA-256 của scripts/accept_m203b_g5.py khớp v1, `D7127EE818A9A75477B4F5FF19BECF1F7A25B8E01505704597D8B566D99456A0`. [Log unittest](../../runs/review-m203b-fix5-481a/tests.log) đạt 17/17 trong 294,401 giây, không bỏ qua ca nào. [Bộ thử Codex](../../runs/qa-m203b-8_pu4b2x/report.json) trả mã 0 và passed=true. [Báo cáo Anti](../../runs/qa-m203b-4f7x1ssi/report.json) cùng hash nguồn và cùng kết quả. Anti báo toàn kho 145/145. Lượt này Codex tập trung vào G5 và so sánh dữ liệu Godot đã bàn giao, không tự render lại hoặc chạy lại toàn kho.

| ID | Kiểm tra | Kết quả |
|---|---|---|
| G5-01 | Resume và verify sạch | Đạt. Giữ trạng thái duyệt. 534/534 PNG và bảng số liệu trùng SHA-256 với fix4 |
| G5-02 | Trôi 9 px, thiếu vòng, thiếu pose hoặc bước, PNG hỏng | Đạt. Không tái sử dụng kết luận đạt khi bằng chứng sai |
| G5-03 | Mesh rỗng, tham chiếu sai, mất đồ thị, mask trùng đáp án, thay cấu hình | Đạt. Bắt lỗi, không dùng lại cache sai |
| G5-04 | Thư mục lạ, thiếu hoặc hỏng manifest, tệp riêng ở gốc và thư mục con | Đạt. Giữ dữ liệu riêng và dừng khi không thể dựng lại an toàn |
| G5-05 | Thêm ba ghi chú trước verify sạch rồi làm hỏng mesh | Đạt. Không nhận nhầm quyền quản lý. Cả ba đường dẫn và hash giữ nguyên sau từng bước |
| G5-06 | Danh sách cũ đã ghi nhầm ba tệp | Đạt. Không xóa hay ghi đè. Không giữ trạng thái đạt của mesh hỏng |

Trong hai ca cuối, resume trả mã 1 và failed_validation đúng như yêu cầu khi có mesh hỏng và tệp riêng. Đây là kết quả mong đợi của ca âm. Trên [fix4](../../runs/qa-m203b-ri35vv4t/report.json) cả hai ca đều mất tệp.

## Review mã và dữ liệu

[compute_expected_managed_files](../../processing/m2_03b_pipeline.py) cấp danh sách tệp theo hợp đồng cho cả đăng ký và dọn lại. _detect_unmanaged_files và _cleanup_managed_files_only tính lại danh sách, không nhận quyền xóa từ managed_verify_files cũ. Khi không xác định đủ danh sách, công cụ dừng. Hai đường resume và verify tiếp tục dùng chung evaluate_godot_evidence_and_gate.

[Mã kiểm tra](../../runs/review-m203b-fix5-481a/check.py) · [Log đối chiếu](../../runs/review-m203b-fix5-481a/check.log). Danh sách hợp lệ khớp cả 562 tệp trong run sạch. 69 đầu vào khớp khóa, 37 mesh, 22 xương, 132 ảnh Godot được kiểm tra. [41 tệp bảo vệ không thay đổi](../../runs/review-m203b-fix5-481a/inputs.log). Các chỉ số vùng bị che và hồi quy không thay đổi. Đạt thử nghiệm trên dữ liệu đã định, chưa khẳng định độ chính xác trên mọi ảnh.

## Bàn giao

[Kiểm kê đầu vào](../../runs/review-m203b-fix5-481a/inputs.json) dùng cho [M2-03C](../architecture/M2_03C_ACCEPTANCE.md) gồm 9 đồ thị, 81 bộ phận, 83 vùng. Ba mẫu ngoài Character là tổng hợp. Self-test của scripts/accept_m203c.py xác nhận bộ thử có 15 ca, chưa có kết luận về sản phẩm M2-03C. Giữ các cải tiến P2/P3 ở [danh sách tồn](../BACKLOG.md).
