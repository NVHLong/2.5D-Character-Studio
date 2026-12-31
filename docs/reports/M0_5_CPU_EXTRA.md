# M0.5 · DWPose, Human Parsing và Matting trên CPU

**Tiếp tục M0.5.** Giữ [surfaces-05](M0_5_SURFACES.md) làm kết quả chính. Các mô hình mới chỉ tạo đầu ra riêng. Xem [ảnh so sánh](../../runs/cpu-extra-01/comparison.png) và [số đo](../../runs/cpu-extra-01/report.json). Các ảnh thử đều từ cùng một bảng.

## Môi trường và kiểm tra

ONNX Runtime 1.32.0 đã có sẵn. Chỉ dùng CPUExecutionProvider, bốn luồng nội bộ. Ba tệp ONNX tổng cộng 270.327.046 byte được tải vào models/cpu-extra, ghim phiên bản và kiểm tra SHA-256 trong scripts/cpu_models.py. Không gửi ảnh ra ngoài. Chưa xác minh quyền phân phối các trọng số kèm sản phẩm. Trang [SegFormer Clothes](https://huggingface.co/mattmdjaga/segformer_b2_clothes) ghi giấy phép “other”.

| Mô hình | Thời gian trung bình mỗi ảnh | Đầu ra trong mỗi thư mục |
|---|---:|---|
| [DWPose](https://huggingface.co/yzd-v/DWPose) | 96,4 ms | observations.json gồm 133 điểm dự đoán |
| SegFormer B2 Clothes | 905,4 ms | labels.png gồm mã lớp 0–17 |
| [MODNet](https://huggingface.co/Xenova/modnet) | 677,4 ms | alpha.png gồm độ đục 0–255 |

Tổng 1,68 giây/ảnh của ba bước bổ sung ở lượt đầu, gồm tiền xử lý và hậu xử lý. Không tính nạp mô hình, đọc ghi, kiểm tra tệp và thời gian tạo surfaces-05. Chạy lại trong runs/cpu-extra-repeat cho cùng tọa độ, điểm số và mã băm của cả 10 ảnh kết quả gốc. 32 kiểm thử Python đạt. pip check không báo thiếu hay xung đột phụ thuộc.

## Cổ tay

Cùng tám cổ tay có nhãn. DWPose dùng hộp nhân vật có sẵn, một lượt 288 × 384. Không chấm hai cổ tay crossed hoặc các khớp ẩn chưa có tọa độ chuẩn.

| Phương pháp | Trung vị px | Trung bình px | Lớn nhất px |
|---|---:|---:|---:|
| MediaPipe gốc | 53,49 | 60,24 | 165,53 |
| ViTPose+ Small | 18,85 | 17,05 | 43,30 |
| DWPose | 12,06 | 32,71 | 184,00 |
| Hiệu chỉnh hiện tại | 4,22 | 6,91 | 19,10 |

DWPose đặt cổ tay trái cape gần vai. Chỉ dùng làm nguồn đối chiếu. Chưa có nhãn để đánh giá đầy đủ ngón tay hay khớp bị che.

## Phân vùng thân, giáp, tà áo

IoU với các đa giác cũ, riêng spear chỉ chấm đến hàng 320. SegFormer gộp nhãn áo, chân váy và váy liền. Các nhãn này không phân biệt riêng giáp, vạt sau, tay áo và áo choàng. Cột cuối chỉ thử thêm vào vùng chưa gán sau khi loại biên chưa rõ và pixel tranh chấp.

| Ảnh | surfaces-05 | SegFormer | Thử bổ sung |
|---|---:|---:|---:|
| front | 90,87% | 88,30% | 91,36% |
| armor | 78,63% | 55,44% | 78,30% |
| cape | 84,96% | 51,85% | 75,22% |
| spear | 71,71% | 54,04% | 81,62% |
| crossed | 67,45% | 42,30% | 68,75% |
| Trung bình | 78,72% | 58,39% | 79,05% |

Độ đúng trên dải tóc và trang phục ở cape giảm từ 92,70% xuống 53,55%, crossed tăng từ 96,57% lên 97,22%. Không tự động lấp vùng trống bằng nhãn trang phục chung.

## Đường viền và vũ khí

Bộ cũ thiếu nhãn alpha chuẩn. Đối chiếu mặt nạ ở ngưỡng alpha ≥ 128 với vùng có ít nhất một kênh RGB dưới 235 trên nền trắng theo scripts/evaluate.py. F đường biên dùng dung sai 3 px. Phép đo chỉ phản ánh đường bao nhị phân. Độ giữ vũ khí đo riêng trên đa giác tham chiếu, gồm cả pixel tiền cảnh thuộc bộ phận khác.

| Phép đo | Tiền cảnh cũ gồm vũ khí | MODNet | MODNet giữ mặt nạ vũ khí cũ |
|---|---:|---:|---:|
| IoU đường bao | 96,06% | 95,21% | 96,06% |
| F đường biên | 83,76% | 89,93% | 91,67% |
| Giữ vùng giáo | 92,84% | 38,67% | 93,63% |
| Giữ vùng kiếm | 89,50% | 93,65% | 94,33% |

Bản alpha_protected.png đặt độ đục của vùng weapon gốc thành 255 và giữ nguyên MODNet ở ngoài. Dùng thử cho viền tóc và phụ kiện. MODNet vẫn lấp khoảng trống giữa chân ở front và armor. F đường biên của hai ảnh này giảm từ 99,55% và 86,47% xuống 94,85% và 82,23%.

## Quyết định và cách chạy

Chưa đủ căn cứ chuyển M1. Độ phủ một chủ của gói chính vẫn 90,10%, còn 83.256 pixel chưa gán, sáu khớp chưa rõ và 205 đoạn đủ dài thiếu xác minh hướng che. Ba mô hình mới không tự xác minh thứ tự lớp. Ưu tiên kiểm tra khoảng trống giữa chân, vai áo và các điểm tiếp xúc tay bắt chéo trước khi cắt lớp.

Tại thư mục gốc, máy hiện tại đã có các phụ thuộc và trọng số. Khi dựng máy mới, cài requirements-cpu-extra.txt và chạy `python -m scripts.cpu_models` một lần bằng Python của dự án khi có mạng. Mang theo runs/surfaces-05, runs/vitpose-01 và fixtures để tái hiện đúng bộ chấm. Các lệnh sau chạy offline.

```powershell
$py = '.\.venv\Scripts\python.exe'
$out = 'runs/cpu-extra-' + (Get-Date -Format yyyyMMdd-HHmmss)
& $py -m processing.cpu_extra runs/surfaces-05 --out $out
& $py -m scripts.evaluate_cpu_extra runs/surfaces-05 $out runs/vitpose-01
$env:ANALYSIS_DIR = 'runs/surfaces-05'
& $py -m unittest discover -s tests
```
