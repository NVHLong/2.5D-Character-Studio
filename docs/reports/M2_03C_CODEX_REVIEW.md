# M2-03C v1.0.0 · Nghiệm thu Codex

**Chưa đạt C05, P1 duyệt nhầm đầu vào.** Giữ chuẩn M2-03B fix5, chưa giao M2-03D. [Hợp đồng](../architecture/M2_03C_ACCEPTANCE.md) · [Bàn giao](M2_03C_RESULT.md) · [Kết quả Codex](../../runs/review-m203c-70d1/run/m2_03c_manifest.json).

| Ca | Kết quả | Kiểm chứng |
|---|---|---|
| C01 | Đạt trên bản chuẩn | Đối chiếu SHA-256 manifest và 9 đồ thị với [kiểm kê](../../runs/review-m203b-fix5-481a/inputs.json). 81 phần, 83 khóa duy nhất ở mỗi chế độ. Vật liệu và biến dạng thủ công giữ nguyên. Lỗi chấp nhận bản sai ghi tại C05 |
| C02 | Đạt | SHA-256 bộ luật đúng v1, self-test đạt, [15/15 ca cả hai thứ tự](../../runs/qa-m203c-68fn6e9s/rules.json) |
| C03 | Đạt | Bộ trích xuất dùng mask, ảnh, neo, liên kết và hình học ẩn danh. Đổi ID và đảo thứ tự không đổi quyết định. Có đề xuất ở cả bốn pipeline |
| C04 | Đạt | [12/12 mốc](../../runs/review-m203c-70d1/review.log). Hai cổ ủng weighted, hai đế, giáp, giáo và nắp rương rigid, tà trước, tà sau và áo choàng cloth, đuôi chain, nền static |
| C05 | Chưa đạt | Hai tệp profiles và cấu hình trùng từng byte giữa hai lượt Anti và lượt Codex. [12/12 test chuyên biệt](../../runs/review-m203c-70d1/tests.log) đạt. Anti báo 157/157 toàn kho. Codex phát hiện ba ca duyệt nhầm ở dưới |
| C06 | Không chặn | [B05](../BACKLOG.md) ghi giới hạn độ phủ. Không đổi ngưỡng v1 |

## Độ phủ khi ẩn nhãn

| Pipeline | Khớp / đề xuất | Chưa rõ biến dạng | Vật liệu chưa rõ |
|---|---:|---:|---:|
| Character | 30/30 | 45 | 75 |
| Creature | 2/2 | 1 | 3 |
| Object | 2/2 | 0 | 2 |
| Environment | 3/3 | 0 | 3 |

Đề xuất biến dạng cho 37/83 vùng (44,6%). So với nhãn đồ thị, chưa có kiểm định ngoài tập. Ba pipeline cuối chỉ có mẫu tổng hợp. Luật vật liệu nhận tín hiệu khai báo. Bộ trích xuất chưa cung cấp tín hiệu bề mặt đủ căn cứ nên 83/83 vùng review, 0 auto. Chưa đo được độ chính xác vật liệu từ ảnh.

## C05 · Đầu vào đã thay đổi trước lần chạy

[Bộ hồi quy đầu vào v1](../../scripts/accept_m203c_inputs.py) mở rộng kiểm chứng điều kiện hash và đủ vùng có sẵn, giữ nguyên 15 ca C02. [Log chính thức](../../runs/review-m203c-70d1/inputs.log) · [Bản sao kiểm thử](../../runs/qa-c05-5m0b9rcs/). Chạy từ gốc bằng ` .\.venv\Scripts\python.exe -B -X utf8 scripts/accept_m203c_inputs.py`. Mã thoát 1.

| Biến thể độc lập | CLI | Kết luận |
|---|---|---|
| Sao nguyên manifest, bundle và part_graphs | 0, 83 vùng | Đúng |
| Đổi reg_belt_main từ surface sang metal | 0, completed_verified | Sai, nhận metal là nhãn đã bảo vệ |
| Bỏ reg_left_boot_sole | 1, failed_validation | Từ chối nhờ C04 |
| Thay reg_belt_main bằng reg_replaced | 0, completed_verified | Sai dù vẫn đủ 83 dòng |
| Bỏ real_crossed khỏi g1_part_graphs | 0, completed_verified | Sai, chỉ còn 8 đồ thị, 66 phần, 68 vùng |

[Hàm nhập](../../processing/part_profiles.py#L981) duyệt theo manifest được cấp và kiểm hash tài nguyên nội bộ. [Luồng chạy](../../processing/part_profiles.py#L1135) tin trường status rồi chụp hash hiện tại. So trước và sau chỉ phát hiện thay đổi trong lượt chạy. Cần đối chiếu với kiểm kê độc lập trước khi tin dữ liệu. Đổi ID trong phép thử C03 vẫn hợp lệ sau bước xác minh nguồn. Không phát hiện ghi đè bản chuẩn.
