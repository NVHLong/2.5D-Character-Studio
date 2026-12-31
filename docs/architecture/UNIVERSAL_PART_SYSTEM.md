# Hệ thống bộ phận dùng chung cho 2.5D Character Studio

**Thiết kế v0.1** · [Kiểm kê](../reports/M2_03B_TOOL_INVENTORY.md) · [Đặc tả nghiệm thu](M2_03B_ACCEPTANCE.md)

Mỗi tài sản có một đồ thị bộ phận độc lập với bộ xương. Một bộ phận có thể gồm nhiều vùng nhận biến đổi khác nhau. Một điểm tiếp xúc chỉ ràng buộc vùng đang tiếp xúc trong khoảng thời gian xác định. Nhờ vậy, đế ủng có thể bám sàn trong khi cổ ủng đi theo cẳng chân.

## Phân công giữa các pipeline

Giữ nguyên ID trong [StudioAssetTypes](../../godot/studio/asset_types.gd). Adapter của từng pipeline đề xuất nhãn, khớp, vật liệu và chuyển động thử. Lõi chỉ nhận mask, quan hệ cục bộ và ràng buộc. Tên ảnh chỉ xuất hiện ở bộ nhập, cấu hình thử và báo cáo.

| Pipeline | Cấu trúc và liên kết | Phục dựng và phép thử |
|---|---|---|
| character | Người, NPC, quái vật. Cho phép số chi tùy ý, trang phục nhiều lớp, phụ kiện gắn vào điểm cầm | Dời tà áo, kiểm tra bề mặt quần phía dưới. Gập chân, giữ đế và đo cổ ủng |
| creature | Thân, nhiều chuỗi chi, đuôi, cánh. Màng có thể neo vào nhiều xương | Xoay chi gần, kiểm tra chi xa và màng. Đổi chân trụ theo pha |
| object | Vật cứng hoặc nhiều mảnh có bản lề, trục trượt, điểm cầm. Cho phép không xương | Mở cửa rương, kiểm tra bề mặt sau nắp. Kiếm giữ chiều dài khi đổi điểm cầm |
| environment | Nhiều gốc độc lập, lớp tĩnh, cành và lá, mặt đất, mặt phẳng thị sai | Dịch camera hoặc đung đưa tán, kiểm tra nền và thân cây phía sau. Khóa gốc |

Không suy ra số chân từ ID. Không tạo khớp người để lấp trường trống. Một vật có thể được gắn vào tài sản khác bằng cặp điểm neo và ID tài sản, vẫn giữ chủ sở hữu pixel riêng.

## Hợp đồng dữ liệu đề xuất

Lưu part_graph.json cạnh các tài nguyên trong thư mục chạy mới. Phiên bản đầu dùng schema_version 0.1.0. Từ chối phiên bản chính chưa hỗ trợ. Trường tùy chọn chưa biết giữ nguyên khi đọc và ghi lại. Lược đồ JSON kiểm tra kiểu và miền giá trị. Trình kiểm tra ngữ nghĩa xác minh liên kết, mask, ảnh, trọng số và chu trình.

| Trường | Nội dung bắt buộc |
|---|---|
| asset | id, pipeline, source_sha256, canvas_px [w,h], pixel_to_viewport và phép nghịch đảo. Gốc trên trái, x phải, y xuống, tâm pixel (x+0.5,y+0.5), hộp XYXY nửa mở |
| resources | Map ID → đường dẫn tương đối nội bộ, SHA-256, loại, kích thước, hệ tọa độ. Cấm thoát thư mục và ID trùng. Mỗi góc nhìn có biến đổi và sai số căn riêng |
| parts | ID ổn định, role, parent_id hoặc null, visible_mask, protected_mask, regions, anchors, evidence, confidence và review_state. Mỗi vùng có mask, material, motion và bindings. Cho phép unknown |
| relations | ID, kind, from, to, roi_mask, view_id, khoảng thời gian, evidence và confidence. occludes đi từ trước ra sau, attaches nối điểm neo, contact mô tả hai bề mặt cùng pha, unknown giữ hai đầu chưa định hướng |
| repairs | ID, part_id đích, vùng cho phép, vùng dự kiến cần lộ, mask đã bù, RGBA riêng, phương pháp, nguồn, tham số, confidence, quyết định và lý do. Lưu cả ứng viên bị loại |
| checks | Mã phép thử, trạng thái pass/fail/review/not_applicable, lý do, đơn vị, mẫu số, ngưỡng, thời điểm, căn cứ, liên kết ảnh và trace. Lưu phiên bản công cụ, cấu hình và hash đầu vào |

confidence thuộc [0,1] hoặc null. Ghi cách tính và bằng chứng cho từng nhận định. Điểm chưa hiệu chuẩn chỉ dùng xếp hạng. Không đồng nhất unknown với nền hoặc khớp ở (0,0).

### Các quan hệ độc lập

1. Quan hệ cha con tạo rừng không chu trình. Liên kết cơ học có thể có nhiều neo. Đính kèm không quyết định lớp trước sau.
2. Mỗi pixel nguồn trong miền tài sản có đúng một chủ hiển thị hoặc unresolved. Mask quan sát được phép giao nhau. Bản vá ẩn có thể nằm sau chủ hiển thị và không chiếm quyền nguồn. Lưu alpha gốc kể cả biên bán trong suốt.
3. Tách quan hệ che theo vùng tiếp xúc, góc và thời gian. Kiểm tra chu trình trên phần giao đồng thời. Hai hướng ngược nhau ở hai vùng rời nhau hợp lệ. Nếu xung đột cùng vùng, chia mask hoặc chuyển review. Khi xuất Godot có thể cần tách mảnh vẽ với thứ tự khác nhau.
4. Mỗi vùng chọn rigid, weighted, chain, cloth, membrane hoặc static. Độ đàn hồi là tham số tùy chọn. Vật liệu chỉ gợi ý cấu hình. Với weighted, mỗi đỉnh có tổng trọng số 1 trong sai số 1e-5, không âm và không nhận biến đổi kép. Contact đặt riêng theo pha. Khi nhấc gót, chuyển ràng buộc về mũi hoặc bỏ neo nếu chân rời sàn.

## Từ ảnh đến kết quả có thể kiểm tra

- Nhập [analysis 0.5.1](IMAGE_ANALYSIS_SCHEMA.md) sau validate. Giữ evidence từ visibility.relations, ownership, geometry.hidden và conflicts. Đối chiếu mặt nạ với lớp render qua bảng ánh xạ có nguồn. Dùng rig_spec.bones, viewport_spec và meshes khi có. Dữ liệu thiếu chỉ cho phép kiểm tra phần có bằng chứng.
- Đánh dấu bề mặt cần phục dựng theo chuyển động dự kiến. Ở từng mẫu t, dự báo phần bề mặt đáng lẽ lộ ra, trừ che khuất hợp lệ, trừ vùng đã có của chính bộ phận, đưa phần thiếu về không gian nghỉ rồi hợp qua các t. Giới hạn trong mask cho phép và loại vùng bảo vệ của đích. Không tự tô mọi lỗ alpha.
- Thử nối biên nội lớp, đối xứng có kiểm tra bất đối xứng, hình dáng đa góc đã căn và tùy chọn LaMa. Ảnh nghiêng có thể gợi ý đường biên. Không sao chép hoa văn từ góc khác khi thiếu đối sánh. Giữ baseline không bù. Ưu tiên bảo toàn ảnh gốc, sau đó xét khe hở, màu biên và độ ổn định qua thời gian.
- Ghi kết quả ra lớp phụ có thể tắt. Khi độ tin cậy thấp, xuất vùng nghi vấn cho Studio hoặc prompt tùy chọn để người dùng duyệt. Mọi sửa thủ công có lịch sử riêng. Chạy lại phép thử liên quan khi mask, neo hoặc thứ tự đổi.
- Khóa cache theo hash nguồn, cấu hình, phiên bản và phụ thuộc. Chỉ resume khi đủ kết quả và hash khớp. Ghi tạm rồi đổi tên sau kiểm tra. Phân biệt hoàn tất xử lý với đạt nghiệm thu.

## Phạm vi triển khai

M2-03B thử luồng đọc, phục dựng và kiểm chứng đầu cuối với các ràng buộc khai báo. Chưa tự nhận biết mọi vật liệu, chưa bật ba mục còn thiếu trong Studio. Những mốc tiếp theo có thể mở rộng phân loại, tự gán trọng số, kiểm tra chuyển động và thử nghiệm trên ảnh độc lập cho từng pipeline.
