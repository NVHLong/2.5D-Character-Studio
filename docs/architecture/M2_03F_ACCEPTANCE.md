# M2-03F v1 · Kiểm thử và sửa trọng số, điểm neo trên front

**[Đã nghiệm thu](../reports/M2_03F_FIX1_CODEX_REVIEW.md).** [M2-03E](../reports/M2_03E_CODEX_REVIEW.md) đo được sáu vùng chân và tà nhưng tư thế cũ chưa làm chúng chuyển động. Mục tiêu là thử động, sửa trên bản sao và xuất hình để người dùng duyệt. Đây là thử nghiệm trên rig front_fix1. Giữ nguyên ảnh, cấu hình đã duyệt, Studio và benchmark.

## F01 · Nguồn và cách ly

Xác minh [manifest E](../../runs/m2-03e/v1/run_1/m2_03e_manifest.json) SHA-256 F8B07E47F28A6348947B452831180D8E0116B9D8568D79BC5921ADDE9DBC57E1 và [hash các đầu ra](../../runs/review-m203e-aa27/audit.log). Dùng lại bộ nhập kiểm chứng [bundle B fix5](../../runs/m2-03b/20261230-m2-03b-fix5/run_1/bundle/) và nguồn D của E. Khóa cấu hình, hash và tư thế trước chạy. Chỉ ghi vào run mới. Từ chối hash sai, thiếu dữ liệu, số không hữu hạn, đỉnh hoặc bước thiếu, trùng và đích không rỗng.

## F02 · Quét 48 khung hình Godot

Giữ nguyên 25 tư thế E để hồi quy. Tạo chuỗi thử riêng 48 khung, đánh số từ 0. Với mỗi đoạn 12 khung dùng biên độ sin²(π × chỉ số nội đoạn / 12), đầu đoạn ở nghỉ. Góc dưới đây là độ quay tương đối với tư thế nghỉ trong hệ trục Godot. Cố định gốc và thân.

| Khung | Chuyển động tại đỉnh biên độ |
|---|---|
| 0–11 | Đùi trái −15°, cẳng chân trái +25°, ủng trái −10° |
| 12–23 | Đùi phải +15°, cẳng chân phải −25°, ủng phải +10° |
| 24–35 | Tà trước +14°, giữ tà sau |
| 36–47 | Tà sau −14°, giữ tà trước |

Đây là bài thử gập gối và xoay tà độc lập. Không áp khóa sàn cho chân đang nâng. Lấy đỉnh từ runtime Godot theo phương pháp E và kiểm bằng FK Python độc lập, sai số sạch ≤ 1 px. Đo cả hai đùi, hai cẳng chân và hai tà, mỗi vùng phải dịch chuyển trên 2 px. Trong đoạn riêng, vùng đối diện giữ yên trong 1 px. Theo dõi cả cổ, đế ủng so với chuyển động xương và trọng số đã duyệt để phát hiện chân đi mà giày đứng lại. Lưu trace, tư thế và bước xấu nhất.

## F03 · Phát hiện và sửa tự động

Chạy trước trên bản nguyên vẹn. Tách lỗi quan sát thật khỏi bốn ca đối chứng độc lập, mỗi ca chỉ làm hỏng một bản sao trước khi nạp Godot.

- Hai ca trọng số, lần lượt từng mesh left_shin và right_shin. Với đỉnh có trọng số xương cẳng chân ≥ 0,8 và nằm trong nửa dưới miền UV theo y, chuyển ảnh hưởng cẳng chân sang đùi cùng bên, bảo toàn tổng.
- Hai ca điểm neo, lần lượt hem_front và rear_hem. Dịch tâm quay trong không gian nghỉ canvas theo x lần lượt +24 và −24 px, tính lại liên kết nghỉ để giữ hình khi đứng yên. Không dịch cả texture.

Bộ sửa nhận rig hiện tại, quan hệ, mask, hình học và các ràng buộc chuyển động. Dùng dấu hiệu sai bám, lệch neo, khoảng cách đến xương và liên kết lân cận để đề xuất điều chỉnh cục bộ. Cho phép dùng mốc giải phẫu và neo cha đã kiểm chứng. Không truyền bản sạch, tên ca, mức chèn lỗi, danh sách đỉnh đã đổi hay đáp án vào bộ sửa. Không khôi phục bằng chép rig gốc, trừ khi hoàn tác. Tách bộ chấm khỏi bộ sửa. Chỉ dùng bước chẵn để tối ưu. Đóng băng bản sửa trước khi chấm bước lẻ.

## F04 · Điều kiện giữ bản sửa

Chạy lại Godot trên rig đã sửa. Với mỗi ca, đo khoảng cách Euclid tới đỉnh tương ứng bản sạch. Cực đại trước sửa phải trên 2 px ở cả tập chẵn và lẻ. Sau sửa cả hai ≤ 1 px. Cần đủ 4/4 ca. Kiểm riêng từng vùng khác không lệch quá 1 px so với sạch, không phát sinh mesh lật, suy biến, mất liên kết hay biến đổi kép. Trọng số hữu hạn, không âm, tổng mỗi đỉnh bằng 1 trong sai số 0,0001. Bản sạch không có lỗi phải giữ nguyên. Nếu có lỗi thật, lưu riêng để duyệt và nêu rõ căn cứ.

Xuất bản vá có thể tắt, ghi vùng, giá trị cũ/mới, lý do, chỉ số và quyết định. Chạy thử một ứng viên làm xấu kết quả để chứng minh tự loại và khôi phục đúng hash. Không ghi đè nguồn. Khi thiếu căn cứ, trả review. Ca thử bắt buộc chưa đạt phải báo rõ.

## F05 · GIF cho người dùng

Xuất before.gif, after.gif và comparison.gif tại gốc run. Mỗi tệp 48 khung, 100 ms/khung, lặp vô hạn. Hai bên cùng tư thế, camera, tỷ lệ, nền, thứ tự lớp và lớp vá. Hiển thị đủ người và bàn chân. Dùng bản có đủ lớp phục dựng đã duyệt. Bản cạnh nhau ghi rõ Trước sửa và Sau sửa, đánh dấu chân trái, chân phải, tà trước và tà sau theo đoạn. Bổ sung ô phóng to hoặc tách lớp để nhìn được tà sau bị che, không thay hình chính. Kèm PNG so sánh tại khung 6, 18, 30, 42.

Dùng cặp trước/sau của ca tương ứng cho từng đoạn, ghi rõ **Lỗi giả lập** trên GIF. Nếu có sửa lỗi thật, xuất thêm cặp riêng và ghi nguồn. Dựng từ cùng trace đo hoặc ghi hình Godot, nêu rõ phương pháp. Không dùng ảnh tạo sinh hoặc chỉnh tay để mô phỏng hiệu quả. Kiểm tra bằng mắt và dẫn link GIF trực tiếp ở đầu RESULT.

## F06 · Bằng chứng và hồi quy

[Bộ kiểm Codex](../../scripts/accept_m203f.py) v1 SHA-256 407809414A0594AD2F85CDE5260306799A662A995AF0A09C27543A4DD630E6B2 kiểm comparison.json và ba GIF. Trường clean là dict theo tên mesh left_thigh, left_shin, right_thigh, right_shin, hem_front, rear_hem. Trường probes có bốn khóa left_shin, right_shin, hem_front, rear_hem, mỗi khóa chứa before và after. Mỗi chuỗi là 48 mảng đỉnh đầy đủ theo chỉ số gốc, mỗi đỉnh là [x,y] thực đo trong canvas px. Dữ liệu đối chiếu sạch thuộc bộ chấm. Kiểm riêng tính độc lập và chất lượng hình bằng mã, trace và ảnh.

Chạy hai lượt cô lập, cùng quyết định, sai khác phép đo ≤ 0,001 px. Hồi quy E trên bộ tư thế cũ và D trên các pha ủng. Lưu cấu hình, log, manifest, hash trước/sau, test âm, kết quả đầy đủ và báo cáo theo [quy trình](../WORKFLOW.md). Không thay ngưỡng hoặc tự chuyển mốc.
