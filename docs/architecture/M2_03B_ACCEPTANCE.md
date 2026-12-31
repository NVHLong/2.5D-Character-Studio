# M2-03B · Đặc tả nghiệm thu thử nghiệm

[Thiết kế](UNIVERSAL_PART_SYSTEM.md) · [Kiểm kê](../reports/M2_03B_TOOL_INVENTORY.md) · [Baseline fix1](../../runs/m2-03/20261230-m2-03-fix1/run_1/m2_03_tables.md)

**Mục tiêu** Chứng minh cùng một thuật toán có thể phục dựng bề mặt bị che trên nhiều tài sản, kiểm tra bằng chuyển động, từ chối kết quả thiếu bằng chứng. Các ngưỡng dưới đây là đề xuất cho thử nghiệm đầu, chốt trong cấu hình trước khi đo. Không dùng kết quả của ảnh thử để thay ngưỡng sau khi chạy.

## 1. Phạm vi và đối chứng

| Bộ thử | Bắt buộc | Phạm vi kết luận |
|---|---|---|
| front fix1 | Đùi và quần dưới tà, tà sau, ống chân trong ủng, biến dạng cổ ủng hai bên | Đầu cuối trên rig hiện có |
| crossed và cape | Ít nhất một vùng tay bị che và một vùng vải nhiều lớp. Thử che giả trên phần nhìn thấy của từng ảnh | Khả năng tái sử dụng ngoài front, chưa cần rig hoàn chỉnh |
| armor và spear | Đọc đồ thị, kiểm tra vùng giáp hoặc vũ khí, giữ chi tiết cứng và chủ pixel khi lớp khác dịch chuyển | Bảo vệ phụ kiện, không tính là benchmark Object độc lập |
| creature, object, environment | Mỗi loại một mẫu tổng hợp có đáp án, lần lượt đuôi sau chân, thân rương sau nắp xoay, nền sau tán cây dịch. Có ít nhất một mẫu không xương | Hợp đồng, phục dựng và quan hệ lớp trên mẫu tổng hợp. Chưa đủ để bật hỗ trợ ảnh thật |

Dùng cùng đường chạy cho mọi mẫu. Cấm rẽ nhánh thuật toán theo tên ảnh, hash ảnh, tọa độ cố định hoặc tên xương người. Adapter và cấu hình có thể ánh xạ nhãn, mặt nạ, vùng kiểm tra và điểm neo có xuất xứ. Ghi riêng mọi thao tác thủ công. Đổi ID và thứ tự nhập phải giữ nguyên kết quả hình học sau ánh xạ ngược.

## 2. Các điều kiện đạt

**G1 · Dữ liệu.** Nộp JSON Schema và validator độc lập theo thiết kế. Kiểm tra cả năm analysis.json và ba mẫu tổng hợp. Không trùng chủ nguồn, không đánh mất pixel, không tự gán unresolved. Quan hệ đảo chiều ở hai miền rời nhau phải qua. Chu trình cùng vùng cùng thời điểm phải bị cô lập. Vòng chuyển đổi canvas ↔ viewport sai tối đa 0,01 px trên các điểm thử.

**G2 · Bảo toàn.** Bản sao A giữ nguyên fix1. B dùng hình học và màu nội lớp. C thêm tham chiếu khi hợp lệ. So A/B trên mọi ca phục dựng, C trên front có tham chiếu. LaMa tùy chọn. Tắt bản vá phải khớp RGBA nguồn. Bật bản vá và ghép ở tư thế nghỉ phải khớp render đối chứng cùng cấu hình. Không ghi ngoài mask được phép, không đổi pixel bảo vệ của lớp đích, không làm mất hoa văn, giáp hay vũ khí. Lưu ảnh từng lớp trước và sau.

**G3 · Đo phục dựng.** Trước khi chạy, lưu riêng mask đáp án và hash, khóa ít nhất hai vùng che giả khác nhau trên mỗi ảnh front, crossed, cape. Loại đáp án khỏi dữ liệu thuật toán, kể cả cache và ảnh gốc chưa che. Một vùng sát biên và một vùng bên trong. Đặt H là vùng cần phục dựng trong miền thử cố định, P là vùng bù có alpha ≥128. Báo số thiếu |H trừ P|, bù thừa |P trừ H|, IoU, sai số màu RGB trên giao và dải biên 2 px. Mẫu số 0 là thiếu bằng chứng. So cùng vùng và cùng alpha.

- Mỗi ảnh thật phải giảm tổng thiếu ít nhất 25% so với A trên che giả, không tăng tổng thiếu ở bất kỳ ca nào, tỷ lệ bù thừa trên |H| tối đa 5%. Mẫu tổng hợp hình học đơn giản yêu cầu IoU ≥0,95 từng mẫu. Báo sai số màu riêng và duyệt ảnh nền sáng/tối. Bù sai vật liệu hoặc dán hoa văn lớp che thì trả về review.
- Vùng thật bị che không có đáp án. Đánh dấu trước vùng bắt buộc lộ theo chuyển động bằng mốc giải phẫu và ảnh tham chiếu, lưu độc lập với mask đầu ra. So cùng khung với A. Yêu cầu giảm tổng hở ở từng nhóm đùi và ống chân có hở, không tăng hở ở khung xấu nhất. Nếu A không hở, xác nhận bằng ảnh ẩn lớp và giữ 0. Thiếu căn cứ thì ghi review, chưa duyệt nhóm đó.

**G4 · Thử trong Godot.** Giữ 680×935, offset (158,24), 1:1 và đối chứng khung rộng. Chụp hai bên khi ẩn từng tà, ẩn từng ủng, ghép lại, dang đùi, gập gối, chuyển trọng tâm và nhấc gót. Dùng một chuỗi thử bổ sung có ít nhất 3 pha nghỉ, chịu lực, nhả neo. Không cần tạo hoạt ảnh sản phẩm mới.

- Đặt mốc theo đặc trưng thực trên mỗi bên trước chạy. Đo điểm đế từ đỉnh mesh đã biến dạng, không dùng gốc xương thay thế. Pha bám cho phép trượt tối đa 1,5 px. Pha nhấc gót giữ mũi trong 1,5 px, gót lên ít nhất 3 px. Pha thả không phạt dịch chuyển có chủ ý.
- Đo sai số giữa mốc mép cổ ủng và điểm tương ứng trên cẳng chân sau biến đổi với độ lệch nghỉ đã hiệu chỉnh. Tối đa 2 px ở pha gập có dịch chuyển mục tiêu ít nhất 4 px so với đế. Khóa cứng cả ủng phải làm ca này thất bại. Chụp khung xấu nhất và hai khung liền kề. Báo khe, xuyên lớp và viền sáng riêng. Không dùng bước thử gần như đứng im để đạt.
- Chạy lại ba clip, hai đường chuyển tiếp và 10 vòng 30/60 FPS, 39 pose, 25 khung, khung rộng và UI theo fix1. Giữ các cổng fix1, không tăng khe cổ tay, gối, không tăng viền đùi ở cùng tư thế, không đảo hoặc suy biến tam giác. Tách kết quả baseline và ứng viên.

**G5 · Kiểm thử lỗi.** Mỗi lỗi có test riêng. Bao gồm thiếu tệp, sai hash, ID trùng, quan hệ vòng cùng vùng, bù ngoài mask, trùng chủ, ảnh che giả rò đáp án, đổi pixel bảo vệ, ủng cứng, trượt đế, thiếu trace và ca 17 tam giác đảo hoặc trượt 99 px. Ca bắt buộc lỗi phải trả mã khác 0, ghi nguyên nhân, xóa trạng thái đạt cũ trong kết quả mới. Ca không chắc chắn phải dừng ở review. Kiểm tra resume sau gián đoạn và đổi hash đầu vào.

## 3. Bàn giao

- Thư mục mới runs/m2-03b/<id>/ có manifest, phiên bản, seed, hash trước và sau, cấu hình, lệnh tái lập, đồ thị, mask, ảnh A/B/C, trace từng bước, số đo từng vùng, thời gian CPU, RAM và log. Không thay nguồn, Studio, benchmark, latest hoặc run đã duyệt.
- Từ gốc dự án bật PYTHONUTF8=1 và ANALYSIS_DIR=runs/auto/benchmark/geometry-e4597eea, chạy .venv/Scripts/python.exe -B -m unittest discover -s tests. Dùng cùng UTF-8 cho tiến trình con. Giữ test ca âm thật.
- Ghi docs/reports/M2_03B_RESULT.md bằng tiếng Việt. Chỉ CHỜ DUYỆT khi đủ G1–G5 và đính kèm ca xấu nhất. Nếu thiếu, ghi BỊ CHẶN và phạm vi đã kiểm chứng. Codex duyệt độc lập trước khi mở mốc tiếp.
