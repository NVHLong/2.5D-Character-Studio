# M2-03D v1 · Kiểm tra chuyển động tự động theo vùng

**[Đã nghiệm thu](../reports/M2_03D_CODEX_REVIEW.md).** Dùng CPU ngoại tuyến và [kiến trúc chung](UNIVERSAL_PART_SYSTEM.md). Đọc lại dữ liệu Godot đã ghi. Không sửa ảnh, rig, trọng số, Studio hay tạo clip mới. Tách kết quả phát hiện lỗi của mẫu khỏi trạng thái chạy bộ thử.

## Nguồn khóa và phạm vi

- [Manifest C fix1](../../runs/m2-03c/20261231-m2-03c-fix1/run_1/m2_03c_manifest.json) SHA-256 54CAFA58E01AF9490102F65BB97021072EC4B07191016FF911A674CEACEDAE5D. Dùng hai profiles và config có hash trong [kiểm kê Codex](../../runs/review-m203c-fix1-9abc/summary.log). Bảo toàn nhãn thủ công và tách riêng đề xuất.
- [Đồ thị nguồn B fix5](../../runs/review-m203b-fix5-481a/inputs.json) và hai trace three_phase_trace.json trong [godot_g4](../../runs/m2-03b/20261230-m2-03b-fix5/run_1/godot_g4/). Hash hai trace trong cùng kiểm kê Codex. Kiểm tra dữ liệu trên bản sao với đường dẫn tương đối. Chỉ bộ nhập biết tên tài sản. Không dùng tên mẫu, kết quả tổng hợp hoặc đáp án để quyết định.
- [Bộ thử D02](../../scripts/accept_m203d.py) v1 SHA-256 D0B06E378360A61847FBA8C646F837C25191834685FF568462534B8D24C11F6B. Hàm thuần processing.motion_checks.evaluate_metric(data) nhận pipeline, phase, metric, value_px. Trả dict có status và reason ổn định khi đảo thứ tự khóa. Không sửa đầu vào, không import bộ thử từ sản phẩm.

## Điều kiện nghiệm thu cố định

| ID | Điều kiện |
|---|---|
| D01 | Kiểm hash nguồn trước phân tích, đối chiếu đủ 83 khóa vùng duy nhất với 9 đồ thị. Mỗi vùng có trạng thái và nguồn bằng chứng. Thiếu phép đo cần thiết thì review, ngoài phạm vi ràng buộc thì not_applicable. Không biến unknown thành pass hoặc tự ghi đè cấu hình |
| D02 | 18/18 ca luật. Đơn vị px. Dùng cực đại theo pha và từng bên. stance_load yêu cầu sole_slip ≤ 1,5, cuff_error ≤ 2 và cuff_flex ≥ 4. heel_lift yêu cầu toe_slip ≤ 1,5 và heel_rise ≥ 3, không khóa toàn đế. Dùng ngưỡng D04 cho sweep |
| D03 | Đọc đủ 25 bước mỗi trace, cả hai bên. Tính lại độ trượt từ tọa độ gót, giữa đế và mũi so với rest đầu, sai số cổ từ khoảng cách cuff_xy đến shin_ref_xy, độ nâng gót từ chênh lệch y. Dùng opaque_cuff_max_disp_px cho độ gập khi chịu lực. Weighted đạt hai bên. Rigid negative phải phát hiện cả hai cổ sai bám và thiếu gập. Không báo trượt do nhấc gót hợp lệ. Kiểm từng bước mesh_health, flipped, degenerate, unbound, double_transform đều phải bằng 0. Thử chèn riêng từng lỗi trên dữ liệu trong bộ nhớ sau kiểm hash và định vị đúng bước |
| D04 | Ba mẫu tổng hợp lấy neo từ đồ thị hoặc khai báo neo thử riêng có nguồn. Dùng khoảng cách Euclid tới neo mục tiêu. Đuôi Creature anchor_error ≤ 2, bản lề rương Object pivot_error ≤ 1,5, nền Environment base_drift ≤ 0,05. Mỗi mẫu có quét 5 bước sạch và một bản lệch lần lượt 3, 2 và 1 px tại bước giữa. Cần 3/3 sạch và 3/3 phát hiện đúng vùng, bước. Các ngưỡng này dành cho mẫu thử |
| D05 | Hai lượt riêng có cùng kết quả sau bỏ thời gian và đường dẫn. Từ chối nguồn sai hash, thiếu bước, khóa lặp và ghi đè thư mục có dữ liệu. Kiểm tra lỗi nội dung trên bản sao trong bộ nhớ. Bảo toàn nguồn và tệp riêng. Chạy lại C02, C05 và hồi quy toàn kho |
| D06 | Xuất manifest, cấu hình, log, bảng theo pipeline và chi tiết theo vùng, chỉ số, ngưỡng, đơn vị, pha, bước xấu nhất, lý do và nguồn. Báo cả mẫu số kiểm được và số thiếu dữ liệu. Phân biệt bằng chứng thật và mô phỏng |

Sai dữ liệu hoặc duyệt nhầm áp dụng [quy trình](../WORKFLOW.md). Không yêu cầu kiểm tra thẩm mỹ, sinh thêm ảnh, hay hỗ trợ ảnh thật trên ba pipeline tổng hợp.
