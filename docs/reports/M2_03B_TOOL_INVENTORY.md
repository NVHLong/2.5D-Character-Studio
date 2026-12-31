# M2-03B · Kiểm kê công cụ tại workspace

[Chương trình kiểm kê](../../runs/review-m203-fix-91ab/inventory.py) · [Phiên bản, SHA-256 và kết quả](../../runs/review-m203-fix-91ab/inventory.log) · [Thử nghiệm ngoại tuyến M1-00](M1_00_RESULT.md)

**Quyết định đề xuất** Giữ nguyên môi trường cho M2-03B. Chưa có lý do cài thêm mô hình. Rủi ro chính là xác định nhầm vùng cần bù, trộn màu của lớp che và đánh giá đạt khi thiếu dữ liệu.

| Nhóm | Hiện có và mức xác minh lần này | Dùng vào đâu |
|---|---|---|
| Nền | Python 3.12.10, NumPy 2.5.5, Pillow 13, OpenCV 5.1, jsonschema 4.25.1 đều import được | Mask, RGBA, phép biến đổi, kiểm tra hợp đồng |
| Hình học | SciPy 1.16.3, scikit-image 0.25.2, PyMaxflow 1.3.2 import được khi thêm models/vitpose-deps và models/geometry-deps | Khoảng cách, liên thông, đường cắt, biên |
| CPU | PyTorch 2.9.1+cpu, torchvision 0.24.1+cpu, Transformers 4.57.3, ONNX Runtime 1.32.0 | Chạy ngoại tuyến, xử lý lần lượt |
| ONNX | MediaPipe Pose, DWPose, SegFormer B2 Clothes, MODNet khớp bốn hash đã ghim, mở được cả bốn phiên CPU | Khớp người, trang phục và alpha. Chặn mô hình người trên lớp tài sản khác nếu chưa chứng minh phù hợp |
| Safetensors | Đọc được chỉ mục SAM 2.1 Hiera Tiny, Depth Anything V2 Small, Grounding DINO Tiny và ViTPose+ Small. ViTPose khớp hash ghim | Đề xuất vùng, độ sâu tương đối, khớp. Chưa chạy lại suy luận hoặc xác nhận nguồn hash ba bộ đầu |
| Phục dựng | Có best.ckpt của Big-LaMa, đã băm tệp và import torch, OmegaConf trong venv riêng. M1-00 có phép thử trước đây | Ứng viên tùy chọn sau khi biết hình dạng. Cần chạy thử riêng trước khi dùng, giới hạn ghi đúng mask |
| Rig | Import được rigger2d.backends.fallback của 2DAutoRigger bằng venv riêng và repo/python | Đối chiếu lõi, chưa xác nhận backend ML. Tiếp tục dùng rig Godot đã duyệt |
| Quan sát | psutil 7.2.2, ImageHash 5.0.3 trong venv riêng, ffmpeg và ffprobe 9.0.2 chạy được | Đo RSS, xem nhanh. So chính xác bằng RGBA và SHA-256 |
| Hiển thị | [Godot 4.7.2 OpenGL](../../runs/review-m203-fix-91ab/run/run-anim-suite.log) chạy trên Intel Iris Xe | Render thật dùng đồ họa tích hợp. Phần suy luận CPU không đòi CUDA |

Mỗi công cụ phụ chạy bằng runs/m1-tools/<tên>/.venv/Scripts/python.exe. Không trộn các venv. Chạy kiểm kê từ gốc với `.venv\Scripts\python.exe -B -X utf8 runs/review-m203-fix-91ab/inventory.py`. Kiểm kê không chứng nhận chất lượng suy luận.

## Phần đã có thể tái sử dụng

- [Hợp nhất quan sát](../../processing/unify.py), [quyền sở hữu](../../processing/ownership.py), [hình học](../../processing/geometry.py), [bù đa góc](../../processing/mv05_multiview_recovery.py) và [kiểm tra chuyển động](../../processing/m2_03_anim.py).
- Studio có [quản lý góc nhìn](../../godot/studio/four_views_workspace.gd), [chỉnh lớp](../../godot/studio/layer_paint_workspace.gd) và [phát hiện hở khi xoay](../../godot/studio/rotation_gap_analyzer.gd). [Danh mục](../../godot/studio/asset_types.gd) mới bật Character.
- Đã đọc analysis.json của front, crossed, cape, armor, spear trong [benchmark](../../runs/auto/benchmark/geometry-e4597eea). sheet.png là ảnh bổ sung trong fixtures. Chưa có benchmark riêng cho Creature, Object, Environment. Ảnh người cầm giáo chỉ kiểm tra được bảo vệ phụ kiện.

Nếu nội suy, đối xứng và đa góc đều thất bại trên cùng vùng che giả, thử LaMa trong nhánh riêng. Ghi thời gian, RAM, sai số và ảnh biên. Chỉ đề xuất tải thêm sau khi xác định thiếu năng lực cụ thể. Không gửi ảnh ra ngoài.
