# M2-03B · Nghiệm thu độc lập lần 1

**Cần sửa. Chưa mở M2-03C.** Đối chiếu [G1–G5](../architecture/M2_03B_ACCEPTANCE.md) với [bản giao](M2_03B_RESULT.md). Giữ M2-03 fix1 làm chuẩn.

## Bằng chứng tái lập

Dựng lại trong runs/review-m203b-46ad/run theo lệnh trong bản giao. Godot 4.7.2 OpenGL chạy [G4](../../runs/review-m203b-46ad/run/run-g4-suite.log), [hồi quy](../../runs/review-m203b-46ad/run/run-fix1-regression.log), [khung rộng](../../runs/review-m203b-46ad/run/verify-ref-margin.log), [UI](../../runs/review-m203b-46ad/run/check-ui.log). CLI chuẩn báo đạt, 133/133 kiểm thử qua trong 204,709 giây. [Bảng](../../runs/review-m203b-46ad/run/m2_03b_tables.md) · [Kiểm thử](../../runs/review-m203b-46ad/tests.log) · [Mã đối chiếu](../../runs/review-m203b-46ad/audit.py) · [Kết quả](../../runs/review-m203b-46ad/audit.log).

452/452 PNG cùng SHA-256 trong bảy thư mục đã so, gồm 52 bundle, 233 đồ thị, 78 hồi quy, 36 G4, 5 khung rộng, 36 phục dựng và 12 mask che giả. 30 hash bảo vệ giữ nguyên. Tư thế nghỉ bật và tắt bản vá khớp fix1. Trôi 0 px sau 10 vòng, khe khuỷu/cổ tay/gối cộng theo dải cũ 118/187/158 pixel. Quét 25 khung đối xứng và về nghỉ đúng. Viền đùi 1.570 pixel, bằng chuẩn.

## Biến dạng cổ ủng đạt về cơ chế

[Ảnh bốn pha](../../runs/review-m203b-46ad/run/visuals/m2_03b_g4_boot_cuff_3phase_and_rigid_fail.png). Trượt đế lớn nhất khi chịu lực 0,001 px. Hai gót lên 6,602 px, mũi trượt 0 px theo trace. Khi thả neo chân trái được phép dịch chuyển.

Hai điểm đo cổ ủng chính ở (288,712) và (72,704) đều có alpha 0 trong lớp ủng, cách pixel alpha ≥128 gần nhất 2 và 8,94 px. Đỉnh lưới vẫn hợp lệ về toán học nhưng thiếu bằng chứng trên mép thật. [Probe bổ sung](../../runs/review-m203b-46ad/opaque.gd) chạy cùng scene ở chế độ headless, lấy mọi đỉnh alpha ≥128 trong 16 px trên cùng, so với biến đổi cẳng chân khi chịu lực. [Log](../../runs/review-m203b-46ad/opaque.log) xác nhận 8 đỉnh trái và 7 đỉnh phải đi theo chân, sai số tối đa 0 px. Bản cứng sai 11,27 và 10,89 px. Giữ giải pháp trọng số, bổ sung phép đo này vào kiểm thử hai bên.

## Bề mặt bị che còn thiếu bằng chứng

[Ảnh A/B](../../runs/review-m203b-46ad/run/visuals/m2_03b_g4_front_hidden_layers_A_vs_B.png). Tự đếm alpha <128 trên cùng vùng đã giao.

| Khi ẩn lớp | A thiếu | B thiếu | Giảm |
|---|---:|---:|---:|
| Đùi trái + phải | 4.174 | 2.764 | 33,8% |
| Ống chân trái + phải | 2.949 | 739 | 74,9% |

Đây là pixel thiếu trên ảnh ghép tại tư thế ẩn lớp. Vẫn thấy mảng đùi vuông, lệch màu và biên gãy khi nâng tà. processing/m2_03b_pipeline.py phần reveal_specs chỉ chấm ba ảnh ẩn lớp, chưa đo khung xấu nhất lúc dang đùi, nâng tà và gập gối. Mask kỳ vọng thật được tạo trong hàm dựng bản vá, chưa khóa trước cùng cấu hình. C chỉ ghi số pixel ứng viên đùi, thiếu lớp C và ảnh đối chứng cùng tư thế. Chưa chứng minh hoàn chỉnh quần dưới tà.

## Các lỗi chặn

1. **G3** · processing/universal_part_reconstruct.py trong make_locked_synthetic_cut gán allowed = H.copy() cho ba ca interior. Đầu vào nhận chính hình dạng đáp án ở cả allowed_mask và occluder_mask dù màu gốc đã xóa. Với Object, clasp_roi trùng H cả 1.188 pixel. Các ca này có thể kiểm tra tô màu trong vùng biết trước. Không đủ để chứng minh tự tìm hình dạng hay kiểm tra bù thừa. Ca sát biên có khoảng dư thực, IoU front 0,9967, crossed 0,9552, cape 0,9061. Mẫu Creature 0,9715 và Environment 1,0. Không áp ngưỡng tổng hợp cho ca ảnh thật.
2. **G1/G2** · check_id_and_order_invariance chỉ đọc lại mask của phần tử đầu tiên sau đổi ID. evaluate_accessory_protection chưa dịch lớp lân cận 14 px như chú thích, chép lại vùng bảo vệ trước so và tính chiều dài một lần. Kiểm tra patch không lấn vẫn có giá trị. Cần chạy thực phép đổi thứ tự và chuyển động, đo cả hai đầu ra. Cả 9 đồ thị có repairs và checks rỗng, bổ sung liên kết đến kết quả sau chạy.
3. **G5** · [Ca lỗi CLI](../../runs/review-m203b-46ad/fault.py) trên bản sao rút riêng stance_1 khỏi trace 25 bước. [CLI](../../runs/review-m203b-46ad/fault.log) trả 0 và completed_godot_verified. validate_g4_three_phase_trace chỉ chặn dưới 10 bước, gộp cực đại hai bên. [Ba phép thử độc lập](../../runs/review-m203b-46ad/audit.log) lần lượt bỏ một đồ thị, một ca phụ kiện hoặc một ca phục dựng khỏi manifest trong bộ nhớ đều được validate_m2_03b_complete chấp nhận. Phải so tập ID bắt buộc với cấu hình đã khóa, kiểm tra đủ bước, pha, từng bên, mẫu số và dấu vết trước khi ghi đạt.

## Tái hiện

Từ gốc bật PYTHONUTF8=1 và ANALYSIS_DIR=runs/auto/benchmark/geometry-e4597eea. Chạy .venv/Scripts/python.exe -B runs/review-m203b-46ad/audit.py. Chạy fault.py ở thư mục đánh giá mới có bản sao run, tránh ghi đè fault đã lưu. Với probe dùng lệnh sau.

```powershell
$d=(Resolve-Path runs/review-m203b-46ad).Path
& D:\Godot_v4.7.2-stable_win64_console.exe --headless --path godot --log-file "$d/opaque-repeat.log" --quit-after 4 --script "$d/opaque.gd" -- "$d/run/bundle"
```

Phạm vi ba pipeline ngoài Character vẫn là mẫu tổng hợp. Không yêu cầu ảnh thật mới hoặc mở tính năng Studio cho lần sửa này.
