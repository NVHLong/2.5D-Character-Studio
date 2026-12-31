# M2-03B fix3 · Nghiệm thu G5 lần 4

**Chưa mở M2-03C.** Xác minh mesh đạt trong các ca đã thử. Hai ca còn lỗi là giữ kết luận khi báo cáo chuyển động đã đổi và xóa tệp ngoài danh sách trong thư mục con khi dựng lại.

## Phạm vi và bằng chứng

Đọc [bản giao](M2_03B_RESULT.md), chạy [bốn test nhắm vào fix3](../../runs/review-m203b-fix3-52cf/tests.log) và [CLI bổ sung trên bản sao](../../runs/review-m203b-fix3-52cf/fault.py). [Log từng lệnh](../../runs/review-m203b-fix3-52cf/fault.log) ghi trạng thái ngay khi lệnh kết thúc. Hai ca lỗi bổ sung chỉ dùng số liệu và tệp đánh dấu tạo riêng. Thư mục gốc của Anti không bị thay đổi.

[Đối chiếu](../../runs/review-m203b-fix3-52cf/check.py) và [kết quả](../../runs/review-m203b-fix3-52cf/check.log) cho thấy 69/69 tệp đầu vào khớp khóa, 37 mesh và 22 xương. 530/530 PNG ngoài visuals trùng fix2, chỉ số phục dựng, chuyển động và hồi quy trùng. Tập trung vào G5 trên dữ liệu Godot đã bàn giao. Lượt này Codex không dựng lại cảnh hoặc chạy toàn bộ 142 bài của Anti.

## Kết quả đã đạt

4/4 bài nhắm vào fix3 đạt trong 111,17 giây. Trên bản sao sạch, cả resume và verify trả 0 và giữ trạng thái đạt.

- Mesh rỗng trong bản sao khiến verify trả 1 và failed_validation. Resume từ chối cache, tạo lại đủ 37 mesh, xóa kết luận G4 và để prepared_awaiting_godot với 5 bước chờ. Không tái dùng ảnh cũ.
- Thiếu hem_front_sway_+10.png hoặc thiếu stance_1 đều hạ trạng thái, ghi lý do và yêu cầu dựng lại. Test dự án kiểm tra thêm PNG hỏng, tham chiếu xương và texture.
- Các thư mục thử thiếu manifest, JSON hỏng hoặc thuộc pipeline khác được từ chối. Tệp đánh dấu ở gốc và trong thư mục notes riêng được giữ.

## Hai lỗi cần sửa

### 1. Resume giữ trạng thái đạt khi vượt giới hạn trôi

Trong bản sao drift, chỉ sửa clips.idle.fps_60.max_loop1_vs_loop10_bone_drift_px của godot_fix1_reg/fix1_regression_report.json thành 9 px. Giới hạn đã khóa là 0,05 px. Đây là dữ liệu giả lập. Resume trả 0, giữ completed_godot_verified, còn G4 cũ và 0 bước chờ. Verify ngay sau đó với cùng dữ liệu trả 1 và failed_validation, lý do g4_fix1_reg:clip_drift:idle:fps_60.

Trong [mã xử lý](../../processing/m2_03b_pipeline.py), _verify_existing_godot_evidence_on_disk kiểm tra tam giác và trượt chân nhưng bỏ qua một số điều kiện của finalize_m2_03b_after_godot như số vòng và độ trôi. Dùng chung kiểm tra đầy đủ hoặc hạ trạng thái nếu bằng chứng không còn khớp với lần xác minh thành công. Không chỉ thêm ngoại lệ cho idle. Nếu hạ trạng thái, phải bỏ kết luận cũ và ghi rõ bước cần chạy.

### 2. Tệp riêng trong thư mục con bị xóa

Cùng ca mesh rỗng trên bản sao, đặt ba tệp văn bản thử nghiệm trước verify và resume. notes/custom.txt còn nguyên, còn visuals/manual_notes.txt và bundle/custom.txt đều biến mất. Không có tệp thật của người dùng trong phép thử. _cleanup_managed_m2_03b_entries gọi shutil.rmtree trên toàn bộ thư mục được đặt tên trước. Tên thư mục chưa xác nhận quyền quản lý từng tệp bên trong.

Ưu tiên dựng sang thư mục chạy mới khi phát hiện tệp lạ, hoặc từ chối an toàn trước mọi thao tác dọn. Nếu dọn tại chỗ, chỉ thay tệp đã xác định là sản phẩm của lần chạy. Kiểm tra cả đường dẫn tương đối và nội dung tệp sau thao tác. Không áp dụng xóa đệ quy cho thư mục chưa xác định đầy đủ.

## Tái lập

Từ gốc dự án bật PYTHONUTF8=1, ANALYSIS_DIR=runs/auto/benchmark/geometry-e4597eea. Chép fault.py vào thư mục thử trống mới, chạy bằng .venv/Scripts/python.exe -B -X utf8. Script tạo bản sao riêng từng ca. Khi thử phiên bản mới, đổi src sang run mới và kiểm tra cách đọc kết quả nếu CLI từ chối an toàn hoặc tạo run mới. Giữ nguyên các bản sao và log lần này.
