# Phối hợp Codex và Antigravity

Áp dụng từ lần sửa 5 của M2-03B. Trạng thái duy nhất để nhận việc nằm ở phần đầu [ANTIGRAVITY_TASK.md](../ANTIGRAVITY_TASK.md). Tài liệu thiết kế mốc sau chưa phải lệnh triển khai.

## Trách nhiệm mỗi mốc

| Khi nào | Codex | Antigravity |
|---|---|---|
| Trước khi làm | Chọn chuẩn đã duyệt, phạm vi, dữ liệu, kiến trúc, mã ca, ngưỡng và lệnh kiểm tra phiên bản v1 | Đọc phiếu, chỉ ra điểm chưa khả thi trước khi sửa mã |
| Đang làm | Giữ bộ kiểm thử độc lập và chỉ sửa tài liệu quản lý | Ghi ĐANG LÀM, triển khai mã sản phẩm, thêm test đơn vị và ca lỗi liên quan. Không ghi đè lượt đã duyệt |
| Bàn giao | Kiểm tra phiên bản bộ thử và dữ liệu đầu vào | Chạy bộ cố định, hồi quy toàn kho, tự kiểm tra lỗi và phục hồi. Ghi CHỜ DUYỆT hoặc BỊ CHẶN cùng bằng chứng |
| Nghiệm thu | Chạy lại độc lập trên bản sao, so với chuẩn, đọc mã liên quan. Ghi quyết định và chỉ mở mốc kế nếu đạt | Dừng ở mốc được giao, không tự thay ngưỡng hay cập nhật chuẩn |

Codex quản lý HANDOFF, PROJECT_STATUS, NEXT_TASKS, phiếu, đặc tả và scripts/accept_*.py. Anti quản lý mã sản phẩm, tests, báo cáo RESULT và đầu ra chạy riêng. Nếu đang cùng thao tác một tệp, đọc lại thay đổi trước khi ghi. Không tự commit.

## Quyết định và giới hạn phạm vi

| Mức | Ý nghĩa | Xử lý |
|---|---|---|
| P0 | Mất dữ liệu, ghi đè tệp riêng, làm hỏng bản chuẩn | Chặn, giữ bằng chứng và vô hiệu hóa đường xử lý gây mất dữ liệu |
| P1 | Kết quả sai ở chức năng chính, duyệt nhầm, mất khả năng tái hiện, lỗi hồi quy bắt buộc | Chặn, giao một phiếu tổng hợp kèm cách tái hiện |
| P2 | Khuyết điểm cục bộ chưa làm sai chức năng chính, thẩm mỹ hoặc hiệu năng trong giới hạn | Ghi [danh sách tồn](BACKLOG.md), tiếp tục mốc |
| P3 | Tiện ích hoặc cải tiến tùy chọn | Đề xuất sau, không chặn |

Trước khi giao, khóa phiên bản hợp đồng, ca thử và ngưỡng. Khi sửa, chạy lại toàn bộ ca cố định của mốc và test liên quan. Không tăng ngưỡng, thêm tính năng hoặc biến P2/P3 thành điều kiện nghiệm thu giữa mốc. Nếu phát hiện P0/P1 ngoài danh sách, Codex phải chứng minh bằng ca tái hiện trên bản sao, nêu tác động đến yêu cầu đã giao, thêm một ca hồi quy có phiên bản và ghi lý do thay đổi. Thu thập các lỗi trong cùng đợt trước khi giao lại. Lỗi môi trường hoặc thiếu bằng chứng ghi BỊ CHẶN, không ghi đạt. Nếu lỗi do bộ thử, Codex sửa tại bộ thử, công bố thay đổi và chạy lại.

## Mẫu bàn giao tối thiểu

Mỗi RESULT ghi phiên bản, run, nguồn chuẩn, thay đổi mã, lệnh chạy và mã thoát, SHA-256 bộ thử, kết quả theo ID, ảnh hoặc trace xấu nhất, lỗi còn lại, giới hạn và đường dẫn tái hiện. Phân biệt kết quả đo, khai báo thủ công và suy luận. Không dùng chính đáp án làm đầu vào. Cấm sửa nguồn, benchmark, latest hoặc file người dùng để đạt.

Môi trường chung từ gốc workspace

```powershell
$env:PYTHONUTF8='1'
$env:ANALYSIS_DIR='runs/auto/benchmark/geometry-e4597eea'
.\.venv\Scripts\python.exe -B -m unittest discover -s tests
```

Anti chạy toàn kho trước bàn giao. Codex ưu tiên test độc lập, các lỗi từng xảy ra và phần bị thay đổi, ghi rõ phạm vi thực chạy. Tiết kiệm hạn mức bằng cách dùng báo cáo máy và chỉ xem ảnh cần thiết. Kết quả chỉ được duyệt khi các ca bắt buộc có bằng chứng và không còn P0/P1.

[Phiếu kiểm G5](architecture/M2_03B_G5_V1.md) · [M2-03C](architecture/M2_03C_ACCEPTANCE.md)
