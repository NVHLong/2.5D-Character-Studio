# MV-03 · Nghiệm thu độc lập của Codex

**Đạt phạm vi so sánh thử nghiệm. Mở MV-04 để đối chiếu bộ phận.** Giữ fixtures/front.png làm chuẩn M1. Chưa có kết luận A-pose tốt hơn toàn diện. [Báo cáo Anti](MV_03_RESULT.md) · [Dữ liệu](../../runs/mv-03/20261230-mv03-final/compare/mv03_manifest.json) · [Ảnh đối chứng](../../runs/mv-03/20261230-mv03-final/compare/visuals/rotation_ctrl_compare.png).

## Kiểm tra lại

- [100/100 unittest đạt](../../runs/review-mv03-8a24bc/tests.log). Chạy từ gốc bằng `.\.venv\Scripts\python.exe -B -X utf8 -m unittest discover -s tests` với ANALYSIS_DIR=runs/auto/benchmark/geometry-e4597eea.
- [Mã kiểm tra](../../runs/review-mv03-8a24bc/audit.py) và [log](../../runs/review-mv03-8a24bc/audit.log). Tái lập bằng `.\.venv\Scripts\python.exe -B -X utf8 runs/review-mv03-8a24bc/audit.py`. Đọc trực tiếp PNG và JSON đã bàn giao, không chạy lại hai lượt suy luận CPU. Khớp 9 hash bảo vệ, các lớp gốc và phép biến đổi hai ảnh đối chứng. Bốn bộ đều có 18 lớp, không chồng lấn và ghép thêm phần dư khớp RGBA.
- Tính lại 4 bộ × 2 tay × 5 góc từ alpha và pivot. Khớp số pixel hở, chồng lấn ngoài vùng miễn trừ và cắt biên ở cả 40 trường hợp. Đã kiểm riêng 8 phép xoay 0° qua warpAffine với foreground nguồn vì mã Anti sao chép ảnh nghỉ ở 0°. Đã đối chiếu vùng hở và va chạm trong 16 mask ±25° ngoài pixel bị màu mảnh rời ghi đè.

## Kết luận và đính chính

| Đo ở độ phân giải gốc | front | A-pose |
|---|---:|---:|
| Dư / foreground | 343 / 113.128 | 1.344 / 339.941 |
| Chồng lấn ngoài vùng miễn trừ khi khép 10°, % diện tích tay | 5,977–9,873 | 2,211–2,789 |
| Hở vùng vai khi nâng 25°, % diện tích tay | 8,852–10,433 | 9,434–10,945 |
| Khoảng cách cổ tay tới mốc quan sát, % chiều cao | 0,846–0,849 | 0,149–0,159 |

Chỉ số chồng lấn là phép đo hình học 2D. Một số chồng lấn có thể hợp lý khi tay đi trước thân. Khác biệt lề ảnh ảnh hưởng cắt biên. Mốc quan sát có sai số, chưa có nhãn giải phẫu chuẩn. Hai ảnh khác cả nét vẽ và độ phân giải. Tà sau vẫn chung với tà trước.

**Loại chuyển động ctrl_front khỏi so sánh theo hướng.** Đầu vào cùng chiều cao 788 px trên canvas 576×960 là hợp lệ nhưng kết quả front đảo tay và kéo cả ngực. Tên nâng/khép trên bảng và hình của riêng bản này bị đảo theo. Chỉ xem là ca lỗi pipeline. Phần dư front tăng lên 6.752 px, A-pose đối chứng còn 393 px. Sai số cổ tay trái 34,744% thuộc điểm hợp nhất, riêng MediaPipe là 28,853%. Chưa đủ bằng chứng kết luận ưu thế tư thế từ cặp này.

Cột mảnh rời đếm pixel nguồn trước xoay, không đo diện tích còn thấy sau biến đổi. Ví dụ tay trái A-pose có 5 pixel nguồn, mask +25° có 6 và −25° có 4 do lấy mẫu. Không dùng cột này để xếp hạng theo góc. Không đưa nhãn ctrl_front hoặc thứ tự hem–leg chưa giải quyết sang MV-04.
