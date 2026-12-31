# M2-03G v1 · Phục dựng vùng che và làm sạch đường nối khi chuyển động

**[Đã triển khai, chờ duyệt hình ảnh](../reports/M2_03G_RESULT.md).** Xử lý B01/B02 trên front_fix1, CPU ngoại tuyến. [Nguồn F sửa lần 1](../../runs/m2-03f/fix1/run_1/m2_03f_manifest.json) SHA-256 8ffd59c069264bdfad69010f9e3b8e5cbc061cbd433b1ae2d2b9a3e8aaa5815d. [Kiểm kê Codex](../../runs/review-m203f-fix1-a12c/audit.log). Giữ nguyên rig, trọng số, neo, thứ tự lớp, ảnh gốc và Studio.

## G01 · Đối chứng

Xác minh nguồn F và bundle B fix5 trước chạy. Dùng rig sạch, không dùng bốn lỗi giả lập. Tái sử dụng kiểm tra bước F01. Khóa 48 tư thế, khung nhìn, vị trí, độ phân giải gốc và cùng phép dựng RGBA trước/sau. Trước là B_axilla_C_rear_hem với lớp vá hiện tại của F. Ghi hash cấu hình, mask và dữ liệu đo trước khi chọn phương án. Dùng khung chẵn để tinh chỉnh, chấm cả chuỗi và báo riêng khung lẻ.

## G02 · Vùng bị che

Theo dõi vùng lộ trên hai đùi dưới tà, mặt trong tà sau và hai cẳng chân trong ủng. Tính miền cần bù từ mask, thứ tự che và chuyển động. Loại nền thật giữa hai chân. Xuất riêng vùng đã có lớp vá và phần còn hở. Tái sử dụng lớp vá B và ảnh tham chiếu đã căn chỉnh khi phù hợp. Tạo lớp bù riêng gắn với bộ phận, có thể tắt. Dữ liệu không đủ đưa vào review. Không tô đè toàn cảnh.

Thử hai vùng che giả có đáp án trên đùi và cẳng chân, khóa mask trước, cách ly đáp án và bản sao chưa che khỏi thuật toán. So với lấp màu lân cận gần nhất trên cùng mask. Độ phủ alpha trên vùng đích ít nhất 95%, sai số màu RGB trung bình không tăng so với đối chứng. Với vùng che thật, báo số pixel lộ thiếu trước/sau từng bên và từng khung. Không tăng ở bất cứ khung nào, giảm tổng nếu có thiếu. Không coi phép đo che giả là đáp án cho vùng khuất thật.

## G03 · Viền trắng

Khóa vùng kiểm tra từ hình học trước sửa. Dùng dải biên rộng tối đa 5 px quanh mặt trong hai đùi và mép dưới tà, loại họa tiết sáng và đường viền thiết kế. Ghi rõ nguồn từng mask. Khử nhiễm màu nền tại biên theo alpha và màu lân cận cùng vật liệu. Không tối hóa toàn ảnh, cắt dáng hoặc làm mờ chi tiết. Theo phép đo B trên nền (26,30,40), pixel có 0,299R + 0,587G + 0,114B > 180 trong vùng kiểm là ứng viên viền. Tổng 48 khung giảm ít nhất 50%, không khung nào tăng. Đây là mục tiêu v1 trên front. Báo số đo riêng hai đùi và tà, so trực quan trên cả hai nền.

## G04 · Đường nối và độ ổn định

Khóa các cặp mẫu hai phía đường nối cùng vật liệu dưới tà và trong cổ ủng, cách đường nối 2 px mỗi bên. Loại biên thiết kế và biên giữa vật liệu khác nhau. Đo trung bình trị tuyệt đối chênh lệch độ sáng theo từng vùng, báo cả P95, số mẫu, khung xấu nhất và đồ thị theo thời gian. Trung bình mỗi nhóm không tăng, tổng có trọng số theo số mẫu phải giảm khi có đường nối lỗi. Không phát sinh khe mới, nhấp nháy, lem màu, trôi hoa văn hoặc viền tối. Kiểm bằng mắt cả 48 khung. Báo review nếu thiếu mẫu, không ghi đạt bằng mẫu số 0.

## G05 · Bằng chứng hình ảnh

Xuất frames/00 đến frames/47. Mỗi thư mục có before.png, after.png dạng RGBA alpha thẳng cùng kích thước, fringe.png, editable.png, protected.png dạng L 8 bit, giá trị khác 0 là trong mask. editable chỉ gồm dải biên, đường nối, vùng bù cho phép. protected gồm mặt, tóc, da và chi tiết trang phục ngoài vùng xử lý. Giữ nguyên từng pixel được bảo vệ và ngoài editable, không giảm alpha từ ≥128 xuống <128. Lưu mask nguồn và lớp vá riêng.

Xuất comparison_dark.gif và comparison_light.gif có nhãn Trước/Sau, cùng camera và bố cục, 48 khung mỗi GIF, 100 ms/khung, lặp vô hạn. Nền tối (26,30,40) và sáng (245,245,245). Hiện toàn thân và ô phóng to vùng đang sửa. PNG cận cảnh tại bước 6, 18, 30, 42 và khung xấu nhất. Liên kết trực tiếp đầu RESULT. Ghi rõ cách dựng từ dữ liệu Godot.

## G06 · Tái lập và an toàn

[Bộ kiểm v1](../../scripts/accept_m203g.py) SHA-256 8AD80393146FFC138BFD939D18C272C1A41635913D62DB6B877519F28B5DA74C kiểm cặp ảnh, vùng bảo vệ, viền và GIF. Codex kiểm riêng mask, che giả, đường nối và hình ảnh. Hai lượt độc lập cho cùng kết quả số và quyết định. Tắt vá phải khôi phục đúng hash ảnh trước. Kiểm thử âm mask sai cỡ, sửa vùng bảo vệ, bước trùng và sai hash. Từ chối đầu ra không trống. Lưu manifest, log và bằng chứng từng bước theo [quy trình](../WORKFLOW.md).
