# M2-03G · Kết quả xử lý bề mặt front_fix1

[GIF nền tối](../../runs/m2-03g/v1/run_2/comparison_dark.gif) · [GIF nền sáng](../../runs/m2-03g/v1/run_2/comparison_light.gif) · [Bước 6](../../runs/m2-03g/v1/run_2/dark_06.png) · [Bước 18](../../runs/m2-03g/v1/run_2/dark_18.png) · [Bước 30](../../runs/m2-03g/v1/run_2/light_30.png) · [Bước 42](../../runs/m2-03g/v1/run_2/light_42.png) · [Nhiều pixel sáng nhất](../../runs/m2-03g/v1/run_2/dark_00.png)

**Codex tiếp quản và triển khai v1. Chờ duyệt hình ảnh.** [Đặc tả](../architecture/M2_03G_ACCEPTANCE.md) · [Mã](../../processing/surface_g.py) · [Manifest](../../runs/m2-03g/v1/run_2/manifest.json) · [Bảng kiểm độc lập](../../runs/m2-03g/v1/audit.log).

## Phạm vi

- G01. Giữ rig sạch và 34 lớp của F fix1, kiểm nguồn và đo tọa độ bằng Godot 4.7.2 headless. Dựng lại 48 tư thế bằng tam giác UV trên CPU. GIF là bản dựng từ trace, chưa tích hợp thay đổi vào Studio. Nhật ký nội bộ Godot user://logs bị từ chối ghi, [log ngoài](../../runs/m2-03g/v1/run_2/godot.log) và trace vẫn đủ.
- G02. Tái sử dụng lớp bù B đã gắn xương. Tìm khe mỏng giữa lớp gốc và lớp bù cùng vật liệu bằng hai mẫu đối diện cách tối đa 2 px. Lấy màu từ vùng lân cận cùng vật liệu. Số pixel thiếu cộng dồn trong miền này giảm từ 188 xuống 0 (đùi trái 30, phải 78, tà sau 80). Cẳng chân không có khe thỏa điều kiện. Chưa xác nhận hình dạng ở những phần hoàn toàn khuất hoặc thiếu mảng lớn.
- G03. Lấy mẫu UV từ texture đầy đủ với alpha nhân trước để tránh đường lưới tại biên tam giác. Bù màu nền trắng trong dải biên từ màu bên trong chính lớp đó. Đếm trên nền tối, theo mask mặt trong đùi và mép tà có độ chênh kênh thấp. Lượt pixel sáng qua 48 khung từ 43.129 xuống 0 (15.107 trái, 12.832 phải, 15.190 tà sau). Không suy rộng ra toàn bộ ảnh.
- G04. Làm liền đường nối bằng tích chập chuẩn hóa hai phía cùng vật liệu. Chỉ số bên trong ủng đo trên lớp cẳng chân tách riêng. [Đồ thị](../../runs/m2-03g/v1/seams.svg) dùng điểm trống khi không có giao tuyến. Các cặp cách đường nối 2 px được khóa theo hình học trước chấm. Trung bình có trọng số 13,34 xuống 4,72. Khung chẵn 12,94 xuống 4,68, khung lẻ 13,75 xuống 4,76. Cùng thuật toán cố định cho mọi khung. Có xem khung lẻ khi kiểm thử nên đây không phải đánh giá trên bộ dữ liệu độc lập.
- G05. [Ảnh ghép 48 khung](../../runs/m2-03g/v1/qa/motion.png). Mỗi GIF 4,8 giây, 10 hình/giây. Vẫn thấy răng cưa nhỏ ở mép tà khi phóng to. Lớp vá bề mặt lưu trong atlas và từng thư mục frames. Ghép patch.png theo apply.png lên before.png, tắt bằng cách dùng lại before.png. Không thay đổi tệp nguồn.
- G06. Lượt 1 dùng để khảo sát, lượt 2 và 3 là bản cuối. [Kiểm tra tái lập](../../runs/m2-03g/v1/audit.py) xác nhận trùng byte các thư mục khung, trace, chỉ số, cấu hình và hai GIF. Kiểm tra lặp tư thế đối xứng cho ảnh giống nhau và phát lại bản vá chính xác cả 48 bước.

| Vùng | Cặp mẫu | Trung bình trước → sau | P95 trước → sau | Bước xấu nhất sau |
|---|---:|---:|---:|---:|
| Đùi trái | 1.416 | 8,80 → 4,57 | 22,91 → 15,21 | 26 |
| Đùi phải | 1.285 | 15,84 → 6,24 | 41,03 → 14,31 | 28 |
| Cẳng chân trái | 1.563 | 6,41 → 2,32 | 24,96 → 6,29 | 5 |
| Cẳng chân phải | 1.686 | 7,15 → 2,50 | 23,08 → 6,71 | 18 |
| Tà sau | 1.846 | 26,62 → 7,84 | 147,49 → 42,22 | 25 |

Bốn phép che giả 11 × 11 px trên [lớp nguồn](../../runs/m2-03g/v1/run_2/atlas/) đạt độ phủ 100%. Sai số màu trung bình RGB của điểm gần nhất so với phục dựng lần lượt là 2,07 → 1,68 và 2,28 → 1,93 ở hai đùi, 2,98 → 2,25 và 3,15 → 2,36 ở hai cẳng chân. Bộ phục dựng chỉ nhận màu đã che và mask điểm cho phép.

## Tái lập

Chạy từ gốc với hai thư mục mới. Lượt đã ghi dùng run_2 và run_3. Các lệnh sau trả 0. [Bộ kiểm ảnh](../../runs/m2-03g/v1/verify3.log) · [Kiểm thử G](../../runs/m2-03g/v1/gtests.log) · [F01](../../runs/m2-03g/v1/fsteps.log).

```powershell
$env:PYTHONUTF8='1'
$env:ANALYSIS_DIR='runs/auto/benchmark/geometry-e4597eea'
.\.venv\Scripts\python.exe -B scripts/accept_m203g.py --self-test
foreach ($run in 'repro_1','repro_2') {
    .\.venv\Scripts\python.exe -B scripts/m2_03g_surface.py --out-dir "runs/m2-03g/v1/$run"
    .\.venv\Scripts\python.exe -B scripts/accept_m203g.py "runs/m2-03g/v1/$run"
}
.\.venv\Scripts\python.exe -B scripts/accept_m203f_steps.py
.\.venv\Scripts\python.exe -B scripts/accept_m203f.py runs/m2-03f/fix1/run_1
.\.venv\Scripts\python.exe -B -m unittest tests.test_m2_03g -v
.\.venv\Scripts\python.exe -B -m unittest discover -s tests
```

[Hồi quy](../../runs/m2-03g/v1/regression.log) 182/182 bài cũ đạt. Đã khởi chạy bộ này trước khi thêm test G, sau đó chạy riêng 6/6 bài G đạt.
