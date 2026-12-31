# M0.5 · Hợp nhất mô hình trên CPU

**Giữ M0.5.** Dùng fusion-02 làm bản xem thử trong Godot. Giữ [surfaces-05](M0_5_SURFACES.md) làm chuẩn so sánh. Đọc lại đầu ra [ba mô hình CPU](M0_5_CPU_EXTRA.md) và ViTPose đã lưu. Không tải lại trọng số hay huấn luyện. Năm ảnh cùng một bảng đã được dùng để chọn quy tắc. Chưa có bộ kiểm định độc lập.

[Đối chiếu trực quan](../../runs/fusion-02/comparison.png) · [Số đo](../../runs/fusion-02/report.json) · [Dữ liệu crossed](../../runs/fusion-02/crossed/analysis.json)

## Cách chọn

- Giữ nguyên mọi pixel đã có chủ của surfaces-05. Chỉ bổ sung khi SegFormer cho nhãn phù hợp, MODNet có alpha từ 128, vị trí gần vùng đã biết và thỏa điều kiện hình học theo vai và hông. Loại biên chưa rõ và tranh chấp. Ở lượt đầu, IoU cape giảm từ 84,96% xuống 83,65% vì tay áo lấn vào thân. Lượt 02 giữ nguyên thân và tà nếu có giáp vai hoặc không thấy vùng chân riêng. Không dùng tên ảnh để chọn quy tắc. Các điểm tiếp xúc đánh dấu tay chỉ được đưa vào sau khi đã chốt mặt nạ.
- Bổ sung 7.405 pixel chân, 5.287 tà, 2.148 thân, 1.972 tóc và 262 ủng. Giữ giáp, áo choàng, tay và vũ khí. Các nhãn bổ sung chưa có đủ đa giác độc lập để xác nhận từng pixel.
- Giữ cổ tay hiệu chỉnh khi bất đồng. Khi ba vị trí cách nhau từng đôi tối đa 1,5% chiều cao ảnh, lấy 70% điểm cũ, 15% DWPose và 15% ViTPose. Áp dụng cho hai cổ tay front và cổ tay trái spear. Hai cổ tay crossed và bốn khớp chân cape chỉ hiện đề xuất. Khớp bị che không tự trở thành điểm xoay.
- Dùng MODNet trong dải sát đường bao SAM và quanh tóc. Giữ phần còn lại của tiền cảnh cũ, đặt độ đục vùng vũ khí bằng 255. Alpha toàn nhân vật tách riêng khỏi quyền sở hữu từng pixel. Trên nền tối vẫn thấy viền sáng ở một số mép tóc và vải.

## Đo cùng miền 841.363 pixel

| Ảnh | Chưa gán cũ → mới | IoU thân, giáp và tà cũ → mới | Điểm tiếp xúc khớp cũ → mới |
|---|---:|---:|---:|
| front | 1.745 → 832 | 90,87% → 91,25% | 7 → 9 / 9 |
| armor | 6.474 → 6.280 | 78,63% → 78,63% | 15 → 15 / 18 |
| cape | 23.062 → 21.953 | 84,96% → 84,96% | 13 → 14 / 15 |
| spear | 28.315 → 21.076 | 71,71% → 81,92% | 8 → 8 / 11 |
| crossed | 23.660 → 16.041 | 67,45% → 67,79% | 9 → 12 / 16 |

Độ phủ tăng từ 90,10% lên 92,13%. Vẫn có 123 pixel tranh chấp trong 66.182 pixel chưa gán. IoU gộp trung bình tăng từ 78,72% lên 80,91%, so với 79,05% khi lấp chỗ trống đơn giản bằng SegFormer. Giữ nguyên quy ước chỉ chấm thân trên spear đến hàng 320. Trên tám cổ tay có nhãn, sai số trung vị giảm từ 4,22 xuống 3,58 px, trung bình từ 6,91 xuống 6,32 px. Sai số lớn nhất vẫn 19,10 px.

So với vùng xấp xỉ trên nền trắng, IoU đường bao tăng từ 96,06% lên 98,59%, F đường biên dung sai 3 px từ 83,76% lên 92,76%. Lượt MODNet giữ vũ khí trước đó đạt F 91,67%. Riêng front giảm từ 99,55% xuống 97,43%. Không có alpha chuẩn để chấm độ trong suốt. Độ phủ đa giác giáo tăng từ 92,84% lên 93,63%, kiếm từ 89,50% lên 94,33%. Đó là diện tích tiền cảnh trong đa giác. Mặt nạ chủ vũ khí giữ nguyên.

## Đánh giá M1

58/69 điểm khớp thay cho 52/69. Ba điểm chỉ có biên ngắn và tám điểm thiếu tiếp xúc. Hướng che vẫn do đánh dấu thủ công. Hợp nhất tạo thêm tiếp xúc. Có 54/299 đoạn đủ dài được đánh dấu, so với 51/256 trước đây. Còn 245 đoạn chưa được kiểm chứng, có thể bao gồm đường nối và nhiễu. Không có chu trình cục bộ. Trên crossed, tà che chân gần (153,465) nhưng chân che tà gần (149,518). Cần tách hai vùng theo vị trí trước khi dùng thứ tự lớp cố định.

Ưu tiên xử lý đảo thứ tự trên crossed, xác minh khớp bị che và kiểm tra các biên mới. Chưa cắt lớp hay gắn xương. Godot mở spear trong mục Hợp nhất mô hình. Chọn từng bộ phận, pixel bổ sung, kênh alpha, nền tối hoặc khớp để xem các nguồn. Mục Khớp giữ quan sát gốc để đối chiếu.

## Tái lập offline

```powershell
$py = '.\.venv\Scripts\python.exe'
$out = 'runs/fusion-' + (Get-Date -Format yyyyMMdd-HHmmss)
& $py -m processing.fusion runs/surfaces-05 runs/cpu-extra-01 runs/vitpose-01 --out $out
& $py -m scripts.evaluate_fusion runs/surfaces-05 $out
$env:ANALYSIS_DIR = $out
& $py -m unittest discover -s tests
& 'D:\Godot_v4.7.2-stable_win64_console.exe' --path godot -- "$PWD/$out/spear/analysis.json"
```

Đã chạy 35 kiểm thử Python. Godot kiểm tra 10 mục mặc định không giao diện và 1.150 lựa chọn trên 25 gói với OpenGL.
