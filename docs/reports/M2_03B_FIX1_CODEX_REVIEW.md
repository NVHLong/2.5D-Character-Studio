# M2-03B fix1 · Nghiệm thu độc lập lần 2

**Chưa đạt G5. Chưa giao M2-03C.** Giữ giải pháp phục dựng và ủng của fix1 làm ứng viên. M2-03 fix1 vẫn là chuẩn được duyệt. [Đặc tả](../architecture/M2_03B_ACCEPTANCE.md) · [Lần trước](M2_03B_CODEX_REVIEW.md) · [Bản giao](M2_03B_RESULT.md).

## Chạy lại độc lập

Chạy theo lệnh trong bản giao với thư mục mới runs/review-m203b-fix-805c/run. Godot 4.7.2 OpenGL chạy [UI](../../runs/review-m203b-fix-805c/run/check-ui.log), [G4](../../runs/review-m203b-fix-805c/run/run-g4-suite.log), [hồi quy](../../runs/review-m203b-fix-805c/run/run-fix1-regression.log) và [khung rộng](../../runs/review-m203b-fix-805c/run/verify-ref-margin.log). 134/134 kiểm thử đạt trong 232,338 giây. Tám nhóm có 530/530 PNG cùng SHA-256 với bản giao, 32 hash bảo vệ giữ nguyên. [Bảng đo](../../runs/review-m203b-fix-805c/run/m2_03b_tables.md) · [Đo lại](../../runs/review-m203b-fix-805c/audit.py) · [Log](../../runs/review-m203b-fix-805c/audit.log) · [Unittest](../../runs/review-m203b-fix-805c/tests.log).

## Vùng bị che và chuyển động

[A/B/C cùng tư thế](../../runs/review-m203b-fix-805c/run/visuals/m2_03b_g4_front_hidden_layers_A_B_C.png). A là chuẩn trước khi bù, B nối màu nội lớp, C dùng gợi ý hình dạng MV-05. Tự tính lại biến đổi xương và đếm pixel alpha dưới 128 trong vùng dự kiến.

| Phép đo | A | B | C |
|---|---:|---:|---:|
| Ẩn tà trước, hai đùi, mask mới | 3.611 | 11 | 10 |
| Ẩn tà trước, cùng mask lần trước | 4.174 | 297 | 296 |
| Ẩn ủng hai bên, cùng mask lần trước | 2.949 | 749 | 749 |
| Tổng qua 6 tư thế | 2.544 | 21 | 15 |
| Tư thế hở nhiều nhất | 1.286 | 11 | 9 |

Trên mask cũ, B giảm từ 2.764 xuống 297 pixel hở ở đùi. Trong ủng còn 749 so với 739 ở bản giao trước, vẫn giảm 74,6% so với A. Không so trực tiếp 2.764 với 11 do đổi vùng đo. C tốt hơn B 6 pixel cộng qua sáu tư thế. Phép đo dùng alpha trên ảnh ghép nên chỉ phản ánh hở, chưa xác nhận màu và hình dạng đúng. Đường nối tối và viền trắng vẫn thấy ở mặt trong đùi, chỉ số viền 1.570 pixel bằng chuẩn. Chưa tự đổi sang C mặc định.

Cổ ủng có 8 và 7 đỉnh nhìn thấy, sai số bám 0 px. Đế trượt tối đa 0,001 px khi chịu lực. Hai gót lên 5,282 và 6,602 px. Bản cứng bị chặn ở cả hai bên. Ảnh nghỉ A/B/C khớp chuẩn. Không trôi qua 10 vòng mỗi clip ở 30 và 60 FPS. 39 tư thế và 25 khung quét có đủ trên lượt sạch.

## Phạm vi bốn pipeline

- Character có năm ảnh thật và rig front. Sáu ca che giả có khoảng dư, IoU 0,9061–0,9967. Cape sát biên bù thừa 4,96%, gần ngưỡng 5%. Ảnh sau dịch lớp lân cận thay đổi 29.428 và 6.245 pixel, riêng vùng giáp và giáo giữ nguyên RGBA.
- [Ba mẫu tổng hợp](../../runs/review-m203b-fix-805c/run/visuals/m2_03b_g3_synthetic_and_real_occlusions.png) đạt IoU 0,9715 ở Creature và 1,0 ở Object cùng Environment. Vùng được tô của Object có 792 pixel dư so với đáp án. Bản sạch đủ chín đồ thị có liên kết kiểm tra. Phạm vi này chứng minh hợp đồng và thuật toán trên mẫu tổng hợp, chưa đủ xác nhận chất lượng ảnh thật ngoài Character.

## G5 · Bốn trường hợp duyệt nhầm

Các lỗi sau chỉ được đưa vào bản sao riêng sau khi hoàn tất lượt sạch. Mỗi lần chạy lại --verify-godot-only đều trả mã 0 và completed_godot_verified.

| Bản sao | Thay đổi độc lập | Hệ quả |
|---|---|---|
| mask | Chép front_leg_interior_gt_H.png vào front_leg_interior_allowed.png | Khoảng dư thực giảm từ 618 xuống 0, cổng vẫn tin thống kê cũ |
| graph | Cất part_graphs/synthetic/synthetic_object/part_graph.json ra khỏi đường dẫn | Thiếu đồ thị bắt buộc của Object |
| pose | Cất godot_fix1_reg/poses_39/hem_front_sway_+10.png | Chỉ còn 38 ảnh đúng tên |
| lock | Tăng seed trong pre_run_locked_config.json lên 1 | Hash tệp khác config_sha256 của manifest |

[Mã thử mask và graph](../../runs/review-m203b-fix-805c/fault.py) · [Log](../../runs/review-m203b-fix-805c/fault.log) · [Mã thử pose và lock](../../runs/review-m203b-fix-805c/more.py) · [Log](../../runs/review-m203b-fix-805c/more.log). Để tái hiện, sao chép hai script vào thư mục thử mới cạnh run sạch, chạy từng script bằng .venv/Scripts/python.exe -B -X utf8 từ gốc dự án. Mỗi script tạo bản sao mới.

[Kiểm tra trace](../../runs/review-m203b-fix-805c/trace.log) đã chặn trùng ID, sai pha, mất một bên, mất đỉnh, trượt hoặc sai cổ ủng. CLI chặn thiếu stance_1 và ca 17 tam giác đảo kèm trượt 99 px. Bỏ mục bắt buộc trong manifest đã bị chặn. Vấn đề còn lại nằm ở việc đối soát tệp thực với số liệu đã lưu tại finalize_m2_03b_after_godot và validate_m2_03b_complete trong processing/m2_03b_pipeline.py. Cần kiểm tra trước khi ghi đạt, kể cả khi chạy lại và resume.
