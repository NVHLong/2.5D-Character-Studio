# M2-03B fix2 · Kiểm tra G5 lần 3

**Chưa đạt. Giữ M2-03C đóng.** Đã sửa bốn ca của [lần trước](M2_03B_FIX1_CODEX_REVIEW.md) khi xác minh trực tiếp. Còn hai đường duyệt nhầm trên bản sao và một rủi ro mất dữ liệu khi tiếp tục. Không thay đổi kết quả gốc của Anti.

## Lượt sạch

Đã dựng mới tại runs/review-m203b-fix2-b951/run theo [lệnh của Anti](M2_03B_RESULT.md). Godot 4.7.2 OpenGL chạy [UI](../../runs/review-m203b-fix2-b951/run/check-ui.log), [G4](../../runs/review-m203b-fix2-b951/run/run-g4-suite.log), [hồi quy](../../runs/review-m203b-fix2-b951/run/run-fix1-regression.log) và [khung rộng](../../runs/review-m203b-fix2-b951/run/verify-ref-margin.log). CLI sạch xác nhận 132 ảnh bắt buộc gồm 39 pose và 25 khung quét, bảo toàn 34 tệp. [Đối chiếu độc lập](../../runs/review-m203b-fix2-b951/check.log) xác nhận 530/530 PNG ngoài thư mục visuals trùng SHA-256 cả fix1 và fix2, chỉ số phục dựng, chuyển động và hồi quy giữ nguyên. Đạt 11/11 [kiểm thử riêng M2-03B](../../runs/review-m203b-fix2-b951/tests.log).

## Kết quả thử lỗi độc lập

[Mã tạo bản sao và chạy CLI](../../runs/review-m203b-fix2-b951/fault.py) · [Log ngay sau từng lệnh](../../runs/review-m203b-fix2-b951/fault.log). Mỗi dòng dùng một bản sao riêng từ fix2. Cột tiếp tục được ghi trước khi gọi xác minh trên cùng bản sao.

| Thay đổi | --resume | --verify-godot-only |
|---|---|---|
| Mask allowed trùng đáp án | Bộ test dự án kiểm tra dựng lại | Từ chối |
| Thiếu đồ thị Object | Chưa thử riêng | Từ chối |
| Thiếu hem_front_sway_+10.png | **Giữ trạng thái đạt** | Từ chối |
| Đổi seed sau khóa | Bộ test dự án kiểm tra dựng lại | Từ chối |
| Bỏ stance_1 | **Giữ trạng thái đạt** | Từ chối |
| PNG không giải mã được | Chưa thử riêng | Từ chối |
| Thay bundle/meshes.json bằng {} | **Giữ trạng thái đạt** | **Vẫn duyệt** |

Từ chối nghĩa là mã 1 và failed_validation. Các ca duyệt nhầm trả 0 và completed_godot_verified. Với pose và trace, lệnh verify sau đó đã đổi trạng thái sang thất bại. Log giữ lại trạng thái trung gian.

## Nguyên nhân và phạm vi sửa

1. processing/m2_03b_pipeline.py, prepare_m2_03b_run khoảng dòng 1066–1072. Khi cache chuẩn bị hợp lệ, hàm trả nguyên manifest đã duyệt dù bằng chứng render không còn đủ. Có thể tiếp tục phần chuẩn bị nếu hợp lệ, nhưng phải hạ trạng thái, vô hiệu hóa kết quả G4/G5 cũ hoặc kiểm tra lại trước khi giữ trạng thái đạt.
2. verify_m2_03b_on_disk_prepare_state khoảng dòng 1837 chỉ kiểm tra sự tồn tại của meshes.json. Bản sạch có 37 mesh, [bản thử](../../runs/review-m203b-fix2-b951/bad_bundle/bundle/meshes.json) không có mesh nào. Ảnh cũ và báo cáo cũ vẫn được chấp nhận. Khóa hash đầu vào thực sau bước dựng bundle, kiểm tra cấu trúc và đối chiếu trước resume và verify. Không ghi cứng 37 thành quy tắc cho mọi tài sản.
3. Đọc mã phát hiện shutil.rmtree(out_dir) ở dòng 1078 kể cả khi thiếu manifest hoặc thư mục không phải run của công cụ. Không thử xóa dữ liệu người dùng. Chỉ tiếp tục trong run đã nhận diện, giữ nguyên thư mục lạ và tệp không do công cụ tạo. Ưu tiên dựng lại ở thư mục mới.

## Tái hiện

Từ gốc dự án đặt PYTHONUTF8=1 và ANALYSIS_DIR=runs/auto/benchmark/geometry-e4597eea. Chép fault.py vào một thư mục thử trống mới rồi chạy bằng .venv/Scripts/python.exe -B. Script tự sao chép fix2 trước khi thay đổi từng ca. Dùng bản sao mới để bảo toàn bằng chứng. [Mã so PNG và chỉ số](../../runs/review-m203b-fix2-b951/check.py).
