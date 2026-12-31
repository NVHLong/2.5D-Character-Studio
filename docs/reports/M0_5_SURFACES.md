# M0.5 · Thân trên, giáp, tà áo và tiếp xúc

**Tiếp tục M0.5.** Từ [ownership-05](M0_5_OWNERSHIP.md) đến surfaces-05, có thêm 122.006 pixel được gán trên miền cố định 841.363 pixel. Độ phủ một chủ tăng từ 75,60% lên 90,10%. Còn 83.256 pixel chưa gán, trong đó vẫn có 123 pixel tranh chấp. Giữ nguyên các mặt nạ chủ sở hữu ngoài nhóm trang phục cũ, kể cả tay, tóc, áo choàng và vũ khí. Không phục dựng phần bị che.

[Ảnh đối chiếu](../../runs/surfaces-05/comparison.png) · [Điểm từng phần](../../runs/surfaces-05/comparison.json) · [Từng đoạn tiếp xúc](../../runs/surfaces-05/audit.json)

| Ảnh | Chưa gán cũ → mới | IoU gộp cũ → mới | Điểm khớp cũ → mới | Điểm đánh dấu |
|---|---:|---:|---:|---:|
| front | 18.539 → 1.745 | 43,85% → 90,87% | 5 → 7 | 9 |
| armor | 86.981 → 6.474 | 21,27% → 78,63% | 2 → 15 | 18 |
| crossed | 39.881 → 23.660 | 26,43% → 67,45% | 9 → 9 | 16 |
| spear | 31.607 → 28.315 | 52,75% → 71,71% | 8 → 8 | 11 |
| cape | 28.254 → 23.062 | 84,90% → 84,96% | 10 → 13 | 15 |

## Cách đo

Vì bản cũ chỉ có garment, so sánh nó với hợp của thân trên, giáp vai, giáp hông, tà trước và vạt sau. Đa giác xấp xỉ mới trong scripts/panel_marks.py được vẽ theo ảnh gốc. Riêng spear chỉ chấm vùng trên đến hàng 320 vì thiếu nhãn vạt dưới. IoU trung bình đều theo ảnh tăng từ 45,84% lên 78,72%. Điểm gộp vẫn có thể cao khi nhầm hai phần bên trong. Cả năm ảnh cùng một bảng và đã tham gia tinh chỉnh. Không dùng các số này để dự đoán chất lượng trên ảnh độc lập.

| Ảnh | Thân trên | Giáp vai | Giáp hông | Tà và vạt |
|---|---:|---:|---:|---:|
| front | 93,60% | — | — | 88,84% |
| armor | 80,23% | 71,09% | 61,84% | 83,17% |
| crossed | 71,64% | — | — | 64,98% |
| spear | 70,43% | — | — | — |
| cape | 62,82% | — | — | 85,66% |

SAM nhận hộp và điểm theo vai, hông. Các quy tắc lọc theo độ tin cậy, phần trùng với vùng có thể gán và hình học tư thế. Tận dụng đối xứng gần vùng giáp hông đã thấy khi vai gần ngang và hông gần giữa. Với váy dài, tránh dùng đề xuất tà bên dễ lẫn tay áo. Với armor, tách vạt sau khỏi tà trước vì thứ tự với chân đổi theo vị trí. Thân trên gồm cả phần giáp ngực nếu có. Mặt nạ tay cũ vẫn giữ một phần giáp vai phải trên ảnh. Vùng đùi ở spear còn trống nhiều.

## Thứ tự lớp

Mỗi đoạn là một thành phần liên thông 8 hướng của các pixel thuộc hai mặt nạ chung cạnh ngang hoặc dọc. Xét toàn bộ 772 đoạn trên năm ảnh. Có 256 đoạn dài ít nhất sáu cạnh. Các đoạn ngắn vẫn lưu trong dữ liệu. Đây là tiếp xúc hình học trên bản đồ phân vùng, có thể gồm nhiễu và đường nối cùng bề mặt.

Đánh dấu thủ công 69 vị trí cùng hướng che trên ảnh gốc trong scripts/contact_marks.json, khóa theo mã băm ảnh. Chỉ đối chiếu sau phân vùng. Tìm đoạn đúng cặp, dài ít nhất sáu cạnh và cách mốc không quá 10 pixel. Đây là tham số thử nghiệm. Khi chấm bản cũ, quy các phần mới về garment. Trong ảnh so sánh, xanh lá là khớp, cam là biên quá ngắn, hồng là thiếu tiếp xúc.

- Bản cũ khớp 34 mốc trên 33 đoạn. Bản mới khớp 52 mốc trên 51 đoạn. Có 5 mốc chỉ chạm đoạn ngắn, gồm hai cẳng tay bắt chéo, và 12 mốc thiếu tiếp xúc. Số mốc khớp phản ánh khả năng tìm được biên tại vị trí đánh dấu. Hướng che do người đánh dấu cung cấp. Chưa đo độ chính xác dự đoán tự động hướng che.
- Chỉ áp dụng hướng đã đánh dấu trong cửa sổ cục bộ. 205 đoạn đủ dài còn lại chưa có hướng xác minh. Không phát hiện chu trình cục bộ hay toàn ảnh trên tập đã đối chiếu. Không ảnh nào có thứ tự duy nhất. Giữ riêng 12 giả thuyết cũ và bất đồng 556 pixel giữa tay và tóc ở cape.
- Trước khi chuyển mốc, cần xử lý phần giáp lẫn tay, đùi và vạt áo còn thiếu, xác minh thêm các tiếp xúc bị đứt, đánh giá dự đoán hướng độc lập với nhãn và xử lý sáu khớp chưa rõ. Chưa triển khai M1.

## Tái lập

Dùng PowerShell từ gốc dự án. Có thể dùng lại runs/panels-01 thay cho chạy SAM. Godot mặc định mở surfaces-05/armor. Mục Điểm tiếp xúc cho xem từng mốc, hai vùng và kết quả đối chiếu. Bỏ tùy chọn --review để chạy phân vùng mà không cấp hướng thủ công.

```powershell
$py = '.\.venv\Scripts\python.exe'
$id = Get-Date -Format yyyyMMdd-HHmmss
$p = "runs/panels-$id"
$o = "runs/surfaces-$id"
& $py -m processing.core_proposals runs/ownership-05 --panels --out $p
& $py -m processing.panels runs/ownership-05 $p --review scripts/contact_marks.json --out $o
& $py -m scripts.evaluate_panels runs/ownership-05 $o
$env:ANALYSIS_DIR = $o
& $py -m unittest discover -s tests
& 'D:\Godot_v4.7.2-stable_win64_console.exe' --path godot -- "$PWD/$o/armor/analysis.json"
```

Đã chạy 29 kiểm thử Python, kiểm tra 9 mục mặc định ở Godot không giao diện và 757 lựa chọn trên 20 gói ở chế độ OpenGL. Transformers vẫn cảnh báo khi dùng trọng số sam2_video với lớp sam2. Bộ đề xuất đã chạy xong trên CPU.
