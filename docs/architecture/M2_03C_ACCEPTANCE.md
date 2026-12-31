# M2-03C v1 · Vật liệu và kiểu biến dạng theo vùng

**[Đã nghiệm thu sau lần sửa 1](../reports/M2_03C_FIX1_CODEX_REVIEW.md).** Dùng bản sao [M2-03B fix5 đã duyệt](../reports/M2_03B_FIX5_CODEX_REVIEW.md). [Kiến trúc chung](UNIVERSAL_PART_SYSTEM.md) · [Lược đồ hiện tại](part_graph.schema.json) · [Quy trình](../WORKFLOW.md).

## Phạm vi kỹ thuật

Đề xuất cho từng vùng một vật liệu và kiểu biến dạng có căn cứ. Thử CPU ngoại tuyến trên chín đồ thị đã duyệt. Giữ nguyên ảnh, mesh, trọng số, quan hệ lớp và Studio. Chưa tự tạo hoạt ảnh, cài mô hình, đổi schema gốc hay mở hỗ trợ ảnh thật cho ba pipeline mới.

1. Bộ nhập kiểm tra hash và hợp đồng đồ thị. Tạo bản sao đọc. Chạy chế độ có nhãn để kiểm tra giữ cấu hình thủ công. Chạy chế độ đánh giá độc lập sau khi ẩn material, motion và các nhãn đáp án tương đương. Không đưa tên ảnh, tên tệp, ID vùng, đáp án hay bảng kỳ vọng cho bộ phân loại. Có thể dùng mask, hình học, đặc trưng hình ảnh và quan hệ đã kiểm chứng. Ghi nguồn của từng dấu hiệu, tách gợi ý thủ công khỏi suy luận tự động.
2. Bộ trích xuất tạo evidence cho từng vùng. Ví dụ vùng nối linh hoạt dựa trên ảnh hưởng từ nhiều xương hoặc biến đổi tương đối của các neo. Đế giữ hình dạng dựa trên độ dài ổn định khi chịu lực. Tiếp xúc mặt đất chỉ là ràng buộc theo pha. Ghi công thức, ngưỡng và đơn vị vào cấu hình trước khi chạy. Không ép chọn vật liệu theo màu hoặc vị trí trên ảnh.
3. Hàm thuần `processing.part_profiles.classify_region(data)` nhận dict gồm pipeline và evidence là danh sách chuỗi. Trả dict gồm material, motion, state, used và reason. used là danh sách dấu hiệu đã xem xét, gồm cả bằng chứng mâu thuẫn. reason giải thích ngắn, ổn định khi đảo thứ tự. Không sửa đầu vào. Kiểu motion thuộc enum của schema. Thiếu hoặc mâu thuẫn ở trục nào thì trục đó unknown, giữ kết luận có căn cứ ở trục còn lại, state=review. Đủ cả hai trục thì state=auto.
4. Lập bảng luật theo hai trục độc lập. leather_grain, metal_surface, woven_folds, fur_surface, thin_sheet, wood_grain, soil_surface lần lượt gợi ý leather, metal, fabric, fur, membrane, wood, terrain. flex_joint → weighted, rigid_span hoặc hinge → rigid, free_panel → cloth, serial_anchors → chain, boundary_anchors → membrane, fixed_base → static. ground_contact chỉ dùng cho tiếp xúc. Mức đàn hồi là tham số riêng. Không dùng tên nhân vật làm luật.
5. Lưu profiles.json bên cạnh manifest trong runs/m2-03c/<id mới>. Mỗi dòng có asset_id, part_id, region_id, pipeline, source_hash, evidence kèm nguồn, đề xuất, lý do, trạng thái và giá trị thủ công được bảo vệ nếu có. Kết quả tự động không thay dữ liệu đã duyệt. Độ tin cậy chưa hiệu chuẩn để null. Báo số vùng auto, review, thiếu dữ liệu, sai trên tập có đáp án và mẫu số theo pipeline.

## Ma trận nghiệm thu v1

| ID | Điều kiện | Mức |
|---|---|---|
| C01 | Đủ chín đồ thị, mỗi vùng đúng một kết quả, không thiếu hay lặp khóa. Không thay đầu vào hoặc chỉnh sửa đã duyệt | P0 nếu ghi đè, P1 nếu sai hợp đồng |
| C02 | 15/15 ca luật, cả hai thứ tự bằng chứng. Đúng vật liệu, chuyển động, lý do và trạng thái review khi thiếu hoặc xung đột | P1 |
| C03 | Chạy ca ẩn nhãn và đổi ID, đảo thứ tự. Sau ánh xạ ngược giữ quyết định. Không đọc đáp án trong chế độ ẩn nhãn. Phải có ít nhất một đề xuất chuyển động có căn cứ mỗi pipeline, không chấp nhận tất cả unknown | P1 |
| C04 | Đối chiếu chuyển động hai cổ ủng weighted và đế rigid trên front, giáp và giáo rigid, tà vải tự do cloth. Đuôi chain, nắp rương rigid, nền static trên mẫu tổng hợp. Báo nguồn suy luận từng ca, không tính đầu vào khai báo là nhận diện ảnh | P1 |
| C05 | Lặp lại cùng cấu hình cho kết quả ổn định. Tệp hỏng, hash sai, thiếu vùng phải bị từ chối. Dữ liệu hợp lệ nhưng thiếu tín hiệu phải vào review. Có log và test từng tình huống. Chạy hồi quy toàn kho | P1 |
| C06 | Đề xuất tinh chỉnh màu, viền, bố cục hoặc tốc độ ngoài điều kiện trên | P2/P3 theo danh sách tồn |

## Chạy bộ luật

```powershell
.\.venv\Scripts\python.exe -B scripts/accept_m203c.py --self-test
.\.venv\Scripts\python.exe -B scripts/accept_m203c.py
```

[Bộ thử Codex](../../scripts/accept_m203c.py) v1, SHA-256 `5BEEE15022D0D5CB0EE5C29CF7458E3B1F3D4F0AE91B4BA64186681C6FEB10CD`. Self-test chỉ kiểm tra chính bộ thử. Lệnh thứ hai trả 2 nếu thiếu module, 1 nếu ca luật lỗi, 0 nếu đạt C02. Cấm import bộ thử từ mã sản phẩm. 15 ca tín hiệu khai báo đo logic luật, không đo độ chính xác thị giác. Các điều kiện khác cần kiểm tra tích hợp riêng. Báo cáo docs/reports/M2_03C_RESULT.md kèm bảng kết quả và giới hạn. Chưa đặt ngưỡng nhận dạng vật liệu trên ảnh thật khi chưa có tập nhãn độc lập.
