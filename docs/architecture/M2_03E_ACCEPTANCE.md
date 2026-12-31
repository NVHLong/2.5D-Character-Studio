# M2-03E v1 · Mở rộng kiểm tra chuyển động trên front

**[Đã nghiệm thu](../reports/M2_03E_CODEX_REVIEW.md).** Tận dụng [D đã duyệt](../reports/M2_03D_CODEX_REVIEW.md) và [bundle B fix5](../../runs/m2-03b/20261230-m2-03b-fix5/run_1/bundle/). Mục tiêu phát hiện vùng đứng yên hoặc đi sai xương khi phát lại các tư thế có sẵn. Chưa sửa tự động, đổi trọng số, hình ảnh, clip hay Studio.

| ID | Điều kiện nghiệm thu |
|---|---|
| E01 | Khóa nguồn trước khi chạy. Manifest D run_1 SHA-256 bcc1d8030c2f6097618bde0882e5471ebfb171e1e934509d1b1fbd41e5ce45a8. Dùng [hash dữ liệu D](../../runs/review-m203d-12bc/audit.log) và kiểm bundle theo khóa B fix5. Dùng bản sao cô lập, giữ 83 khóa, nhãn và bằng chứng D |
| E02 | Chạy Godot headless ngoại tuyến với 25 tư thế codex_sweep_poses.json theo thứ tự. Xuất tọa độ biến dạng của hai cánh tay trên, hai cẳng tay, hai bàn tay, hai đùi, hai cẳng chân, tà trước và tà sau. Ghi ID mesh, đỉnh và pose. Dùng tất cả đỉnh hữu hạn của 12 mesh chính. Tách patch và residual. Không lấy tọa độ nghỉ thay tọa độ biến dạng |
| E03 | Tính tọa độ kỳ vọng độc lập bằng Python từ pose, bind pose, cây xương và trọng số đã duyệt. So trong cùng hệ tọa độ canvas px. Với Godot, lấy phép biến đổi xương thực tế và trọng số thực tế từ runtime để tính đỉnh nếu không đọc được đỉnh sau skinning. Ghi rõ cách đo. Không dùng lại kết quả Python làm dữ liệu thực đo. Mỗi dòng lấy cực đại khoảng cách Euclid, trên 1 px là fail. Báo trung thực sai lệch sạch kèm đỉnh và khung xấu nhất |
| E04 | Chèn lệch +3 px theo x vào mọi đỉnh thực đo từng vùng riêng ở bước 12 sau đo, giữ nguyên kỳ vọng. Phát hiện đúng 12/12. Thử thêm giữ vùng ở tư thế nghỉ tại bước dịch chuyển lớn nhất nếu dự kiến vượt 2 px, phải phát hiện tất cả ca đủ điều kiện. Vùng thiếu kích thích ghi review về khả năng bám chuyển động. Không suy ra pass động từ rest |
| E05 | [Bộ kiểm độc lập](../../scripts/accept_m203e.py) SHA-256 686D7B6C96094EC7F3BB724939E6AC878315E961CB7F4566616194CBABD1CBC8 kiểm 300 dòng sạch và 12 dòng chèn lệch. Kiểm riêng độ đầy đủ đỉnh theo mesh, khung, khóa trùng, số không hữu hạn và hash sai. Từ chối dữ liệu hỏng và thư mục không trống. Hai lượt cùng cấu hình có cùng quyết định và số đo sai khác tối đa 0,001 px |
| E06 | Bảng 83 vùng tách số vùng đo, số pass, fail, review và nguồn kế thừa hoặc mô phỏng. Tối đa 19 vùng có số đo khi đủ dữ liệu. Lưu lịch sử, log Godot, manifest, cấu hình, trace gốc, kết quả đối chiếu, ca lỗi và lệnh tái lập. Chạy hồi quy D02, test D và toàn kho |

## Giao diện kiểm thử

Xuất evidence.json là mảng các dòng gồm case (clean hoặc offset), region_id (reg_ + tên mesh + _main), step (0–24), pose_id, vertices, max_error_px, status (pass hoặc fail). Mỗi đỉnh có index nguyên không âm, actual_xy và expected_xy là cặp số. Dùng số chưa làm tròn khi so ngưỡng. Tách ca đứng yên sang tệp khác. Bộ kiểm chỉ xác minh tính nhất quán, cần trace và mã tính độc lập để nghiệm thu.

Phân biệt kết quả bộ dò với chất lượng rig. Nếu có lỗi thật đã tái hiện trên mẫu sạch, báo riêng và giữ nguyên mẫu để Codex xem xét. Không coi lỗi rig là lỗi bộ dò khi bằng chứng độc lập xác nhận. Không cấp trạng thái đã xác minh cho dữ liệu tự tạo thay thế Godot.
