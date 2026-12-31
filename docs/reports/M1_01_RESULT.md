# Báo cáo M1-01 · Kiểm chứng chất lượng phục dựng

**Trạng thái:** CHỜ DUYỆT
**Mã lượt đánh giá:** `runs/m1-eval/20261229-222200` · **Thời điểm hoàn tất:** 2026-12-29 22:28 +07:00
**Tóm tắt điều hành (12 dòng):**
1. Đã tính lại độc lập số pixel hở từ toàn bộ PNG kiểm tra của Godot tại `runs/m1/20261229-175700-78967` (4 tư thế × 19 lớp, ngưỡng alpha `128`, vùng gần lớp tĩnh `<= 10 px`): **khớp 100% (`0` sai lệch)** với `summary.json` và `quality_report.json` — `front` gần biên `42.470 → 17.321`, `crossed` tà sau `1.462 → 789`.
2. Xây dựng bộ **8 dải che giả** xác định theo `seed = 20261229` trên phần còn nhìn thấy của `front` (`torso`, `belt`, `left_thigh`, `right_thigh`) và `crossed` (`rear_hem`), phủ cả vùng màu phẳng (`flat`, 3 vùng, `3.142 px`) và vùng họa tiết (`textured`, 5 vùng, `4.338 px`); tổng `7.480 px` che, giao chung 3 phương pháp `5.709 px`.
3. Chạy CPU ngoại tuyến trên **cùng ảnh RGBA đã xóa vùng che, cùng mask và canvas** cho cả 3 phương pháp (LaMa chạy qua tiến trình con `runs/m1-tools/lama/.venv/Scripts/python.exe`, đã xác minh SHA-256 checkpoint `fccb7adffd53...5d423` trước khi nạp).
4. Trên giao chung `5.709 px`: **LaMa** đạt sai số thấp nhất tổng thể (`MAE 17.428`, `PSNR 19.492 dB`, `ΔE 9.311`, `seam_grad_err 8.188`), **OpenCV Telea** đứng thứ hai (`MAE 19.327`, `PSNR 18.590 dB`, `ΔE 9.624`, `seam_grad_err 9.800`), **Phản chiếu M1** kém nhất (`MAE 28.590`, `PSNR 15.587 dB`, `ΔE 14.435`, `seam_grad_err 19.323`) và bỏ trống **`23.7%` (`1.771 px`)** trong khi Telea & LaMa lấp **`100%`**.
5. Phân tầng theo vùng: **LaMa** vượt rõ trên mảng phẳng thuôn/rộng và thân áo có họa tiết (`MAE 9.811` nhóm `flat`, `21.11 / 24.32` trên `torso`), nhưng tốn `0.659s` nạp + `3.5–4.1s/vùng` (`29.16s` tổng) và Peak RAM `1,445.20 MiB`; **OpenCV Telea** ổn định và nhỉnh hơn LaMa trên dải hẹp ít ngữ cảnh (`belt`: `22.28 / 24.11` vs `23.87 / 25.16`) và mảng phẳng rất đồng nhất (`right_thigh_shin`: `3.925` vs `4.476`), nhanh gấp ~17× (`1.666s` tổng, Peak RAM `131.08 MiB`).
6. Kiểm tra tự động đạt **`56/56 tests OK`** (`16.513s`, gồm 50 test nền + 6 test M1-01 mới): xác nhận chống rò đáp án ở cả 4 mép ảnh, `0` pixel RGBA thay đổi ngoài mask, bảo toàn canvas và từ chối checkpoint tùy ý.
7. Chưa tự chọn phương pháp mặc định, chưa sửa mã sản xuất hay tệp nguồn; phép che giả chỉ đánh giá nội suy từ phần nhìn thấy, **không chứng minh giải phẫu ẩn**. **Dừng tại đây chờ Codex nghiệm thu.**
8. Bằng chứng chính: [`evaluation.json`](../../runs/m1-eval/20261229-222200/evaluation.json) · [`comparison_light.png`](../../runs/m1-eval/20261229-222200/comparison_light.png) · [`comparison_dark.png`](../../runs/m1-eval/20261229-222200/comparison_dark.png) · [`unittest_all.log`](../../runs/m1-eval/20261229-222200/unittest_all.log).

---

## 1. Đối chiếu số liệu pixel hở từ PNG kiểm tra của Godot

Nguồn chỉ đọc: `runs/m1/20261229-175700-78967`. Định nghĩa kiểm toán: `moving = (layer_alpha >= 128)`, `static = (reassembled_alpha >= 128) & ~moving`, `near = moving & (distance_L2(~static) <= 10 px)`, `hole = moving & (frame_alpha < 128)`. **Kết quả đối chiếu:** `exact_match = true`, **`0` sai lệch** trên toàn bộ `19 lớp × 4 tư thế` so với `summary.json` và `quality_report.json`.

### 1.1 Tổng hợp theo nhân vật và hướng chuyển động (4 tư thế)

| Nhân vật | Tư thế (`dx_angle`) | Tổng hở trước | Tổng hở sau | Hở gần biên trước | Hở gần biên sau | Pixel phục dựng lộ ra (`exposed_recovery`) | Sai lệch vs `summary.json` |
|---|---|---:|---:|---:|---:|---:|---:|
| `front` (18 lớp) | `-9_0` (dịch trái 9 px) | 21.846 | 14.578 | 10.576 | 3.359 | 9.588 | 0 |
| `front` (18 lớp) | `9_0` (dịch phải 9 px) | 21.846 | 14.542 | 13.910 | 6.674 | 9.591 | 0 |
| `front` (18 lớp) | `0_-6` (xoay -6°) | 16.478 | 10.759 | 10.696 | 5.251 | 7.696 | 0 |
| `front` (18 lớp) | `0_6` (xoay +6°) | 16.473 | 10.951 | 7.288 | 2.037 | 7.521 | 0 |
| **`front` tổng 4 tư thế** | **Tất cả** | **76.643** | **50.830** | **42.470** | **17.321** | **34.396** | **0** |
| `crossed` (`rear_hem`) | `-9_0` (dịch trái 9 px) | 2.385 | 1.997 | 551 | 163 | 453 | 0 |
| `crossed` (`rear_hem`) | `9_0` (dịch phải 9 px) | 2.385 | 2.324 | 383 | 322 | 61 | 0 |
| `crossed` (`rear_hem`) | `0_-6` (xoay -6°) | 3.202 | 3.131 | 300 | 229 | 92 | 0 |
| `crossed` (`rear_hem`) | `0_6` (xoay +6°) | 3.205 | 3.052 | 228 | 75 | 170 | 0 |
| **`crossed` tổng 4 tư thế** | **Tất cả** | **11.177** | **10.504** | **1.462** | **789** | **776** | **0** |

### 1.2 Phân tách theo từng lớp (cộng gộp 4 tư thế; chi tiết từng hướng trong `evaluation.json`)

| Nhân vật | Lớp | Tổng hở trước | Tổng hở sau | Hở gần biên trước | Hở gần biên sau | Phục dựng lộ ra |
|---|---|---:|---:|---:|---:|---:|
| `front` | `hair` | 4.292 | 3.259 | 1.999 | 966 | 1.286 |
| `front` | `face` | 1.575 | 336 | 1.575 | 336 | 1.487 |
| `front` | `left_upper_arm` | 3.142 | 2.221 | 1.575 | 654 | 1.400 |
| `front` | `left_forearm` | 3.724 | 3.305 | 1.589 | 1.170 | 896 |
| `front` | `right_upper_arm` | 3.381 | 2.495 | 1.264 | 378 | 1.378 |
| `front` | `right_forearm` | 3.443 | 3.024 | 1.121 | 702 | 914 |
| `front` | `left_boot` | 3.895 | 3.622 | 1.203 | 930 | 453 |
| `front` | `right_boot` | 4.007 | 3.739 | 923 | 655 | 441 |
| `front` | `left_thigh` | 6.999 | 3.791 | 4.984 | 1.776 | 4.196 |
| `front` | `left_shin` | 4.491 | 3.893 | 2.816 | 2.218 | 1.263 |
| `front` | `right_thigh` | 6.589 | 3.402 | 4.750 | 1.563 | 4.250 |
| `front` | `right_shin` | 4.855 | 4.268 | 1.690 | 1.103 | 1.284 |
| `front` | `belt` | 2.518 | 1.286 | 2.516 | 1.284 | 1.542 |
| `front` | `left_hand` | 2.325 | 2.197 | 312 | 184 | 247 |
| `front` | `right_hand` | 2.328 | 2.196 | 329 | 197 | 256 |
| `front` | `torso` | 5.052 | 3.097 | 3.985 | 2.030 | 2.911 |
| `front` | `hem` | 13.460 | 4.522 | 9.272 | 998 | 9.586 |
| `front` | `neck` | 567 | 177 | 567 | 177 | 606 |
| `crossed` | `rear_hem` | 11.177 | 10.504 | 1.462 | 789 | 776 |

---

## 2. Thiết kế phép thử che giả và giao thức chống rò đáp án

- **Seed cố định:** `20261229`. Mỗi dải che giả lấy trực tiếp trên phần còn nhìn thấy (`alpha == 255`) của từng lớp, sát biên bộ phận lân cận thực tế theo khoảng cách Euclid (`0 < dist_L2(neighbor) <= strip_width_px`).
- **Tách riêng đầu vào & đáp án:** `masks/<id>.png` lưu mask nhị phân; `inputs/<id>.png` lưu ảnh RGBA đã xóa sạch vùng che (`RGBA = 0`) trước mọi bước xử lý; `ground_truth/<id>.png` lưu riêng màu gốc trong mask và **không bao giờ được truyền cho thuật toán hay tiến trình con LaMa**.
- **Giao thức `donor_only` công bằng trên lớp cô lập:** Cả 3 phương pháp nhận **cùng `masked_input_rgba` (canvas gốc `887×349` trên `front`, `887×329` trên `crossed`) và cùng `eval_mask`**. Vì trên lớp tách lẻ, phần nền ngoài bộ phận là trong suốt (`alpha = 0`), Telea và LaMa đánh dấu mọi pixel `alpha < 255` là vùng chưa biết (`inpaint_mask = ~visible_donor`) để ngoại suy thuần từ donor hiện hữu — tránh chảy màu đen `(0,0,0)` từ nền trong suốt và không đọc pixel từ bộ phận che (đúng giả thiết thực tế của M1). Kết quả chỉ ghép RGB trong `eval_mask`, giữ nguyên alpha gốc và **0 pixel RGBA thay đổi ngoài `eval_mask`**.
- **Ghi chú kỹ thuật cho `belt`:** Trong `scripts/m1.py`, `belt` chưa có quy tắc donor trong `families('front')`; để đo công bằng năng lực toán tử phản chiếu trên đai, bộ chuyển đổi thử nghiệm trong `scripts/evaluate_m1_recovery.py` áp dụng đúng thuật toán phản chiếu (`erode 5×5` + `distance <= limit + 2`) với `reflection_limit_px = 8` (khớp bề rộng dải che `8 px`), không sửa `scripts/m1.py`.

| Mã vùng (`region_id`) | Nhân vật / Lớp ← Biên lân cận | Bề rộng / Giới hạn phản chiếu (px) | Loại vùng | Trung vị Sobel / Độ lệch RGB | Số pixel che (`mask`) | Giao chung 3 PP (`common`) | Tọa độ `bbox_xyxy` |
|---|---|---:|---|---:|---:|---:|---|
| `front_torso_belt` | `front` / `torso` ← `belt` | 10 / 12 | `textured` | 106.71 / 38.03 | 799 | 775 (97.0%) | `[138, 301, 221, 329]` |
| `front_torso_right_arm` | `front` / `torso` ← `right_upper_arm` | 10 / 10 | `textured` | 97.74 / 27.84 | 583 | 576 (98.8%) | `[128, 191, 139, 253]` |
| `front_belt_torso` | `front` / `belt` ← `torso` | 8 / 8 | `textured` | 110.49 / 39.57 | 1.002 | 689 (68.8%) | `[131, 311, 225, 337]` |
| `front_belt_hem` | `front` / `belt` ← `hem` | 8 / 8 | `textured` | 114.19 / 36.86 | 1.420 | 753 (53.0%) | `[122, 322, 242, 352]` |
| `front_left_thigh_hem` | `front` / `left_thigh` ← `hem` | 12 / 14 | `flat` | 17.15 / 32.63 | 2.324 | 1.615 (69.5%) | `[202, 394, 271, 517]` |
| `front_right_thigh_shin` | `front` / `right_thigh` ← `right_shin` | 10 / 10 | `flat` | 19.24 / 11.06 | 388 | 371 (95.6%) | `[92, 560, 131, 576]` |
| `crossed_rear_hem_bag` | `crossed` / `rear_hem` ← `bag` | 10 / 12 | `flat` | 28.05 / 16.30 | 430 | 419 (97.4%) | `[77, 467, 117, 484]` |
| `crossed_rear_hem_hem` | `crossed` / `rear_hem` ← `hem` | 10 / 12 | `textured` | 86.71 / 55.11 | 534 | 511 (95.7%) | `[107, 467, 144, 504]` |

---

## 3. So sánh ba phương pháp: Phản chiếu hiện tại vs OpenCV Telea vs LaMa

### 3.1 Tổng hợp toàn cục và theo loại vùng (có trọng số pixel trên giao chung)

| Nhóm đánh giá | Phương pháp | Tỷ lệ lấp | Bỏ trống (px) | MAE RGB (giao chung) | RMSE RGB (giao chung) | PSNR (dB) | ΔE Lab | Bước nhảy biên (`pred` vs `GT`) | Sai số gradient biên | Tổng thời gian suy luận | Thời gian nạp + RAM đỉnh |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| **Toàn cục (8 vùng, 7.480 px, giao 5.709 px)** | **Phản chiếu** | 76.3% | 1.771 | 28.590 | 42.385 | 15.587 | 14.435 | 18.644 vs 8.816 | 19.323 | **0.117s** | Nạp `0.000s` · Peak `131.08 MiB` |
| | **OpenCV Telea** | **100.0%** | **0** | 19.327 | 29.995 | 18.590 | 9.624 | **7.387** vs 8.816 | 9.800 | 1.666s | Nạp `0.000s` · Peak `131.08 MiB` |
| | **LaMa (`big-lama`)** | **100.0%** | **0** | **17.428** | **27.036** | **19.492** | **9.311** | 8.212 vs 8.816 | **8.188** | 29.159s | Nạp **`0.659s`** · Peak `1,445.20 MiB` |
| **Màu phẳng (`flat`, 3 vùng, giao 2.405 px)** | Phản chiếu | 76.5% | 737 | 23.953 | 38.978 | 16.314 | 11.469 | 11.179 vs 3.199 | 12.352 | 0.042s | — |
| | OpenCV Telea | 100.0% | 0 | 13.085 | 24.366 | 20.395 | 6.327 | **3.472** vs 3.199 | 4.295 | 0.617s | — |
| | **LaMa** | 100.0% | 0 | **9.811** | **14.393** | **24.968** | **5.392** | 3.851 vs 3.199 | **3.965** | 10.653s | — |
| **Có họa tiết (`textured`, 5 vùng, giao 3.304 px)** | Phản chiếu | 76.2% | 1.034 | 31.966 | 44.702 | 15.124 | 16.594 | 23.003 vs 12.096 | 23.394 | 0.074s | — |
| | OpenCV Telea | 100.0% | 0 | 23.871 | 33.502 | 17.629 | **12.024** | 9.674 vs 12.096 | 13.015 | 1.049s | — |
| | **LaMa** | 100.0% | 0 | **22.972** | **33.350** | **17.669** | 12.163 | **10.759** vs 12.096 | **10.654** | 18.506s | — |

### 3.2 Kết quả chi tiết từng vùng riêng (8 vùng)

Mọi lượt chạy (24/24) đều đạt `canvas_match = true` và `outside_mask_changed_rgba_pixels = 0`. Với LaMa, thời gian nạp mô hình tách riêng là `0.6594s` (`rss_before = 206.16 MiB` → `rss_after_load = 884.18 MiB`); cột thời gian bên dưới là **thời gian suy luận thuần cho từng vùng** trên toàn canvas đệm bội số 8 (`888×352` trên `front`, `888×336` trên `crossed`).

| Vùng (`region_id`) | Phương pháp | Tỷ lệ lấp / Bỏ trống | MAE giao chung | PSNR giao chung | ΔE Lab | MAE vùng tự lấp | Biên `seam` / `GT` / `grad_err` | Thời gian suy luận | RSS / Peak RAM |
|---|---|---:|---:|---:|---:|---:|---|---:|---:|
| `front_torso_belt` (`textured`) | Phản chiếu | 97.0% / 24 px | 27.576 | 16.811 | 14.032 | 27.576 | 16.84 / 8.98 / 18.23 | 0.0148s | 100.2 / 131.1 MiB |
| | Telea | 100.0% / 0 px | 23.774 | 18.248 | 11.300 | 24.555 | 7.11 / 8.98 / 10.61 | 0.2074s | 101.1 / 131.1 MiB |
| | **LaMa** | 100.0% / 0 px | **21.114** | **19.377** | **10.591** | **22.259** | 7.67 / 8.98 / **8.56** | 4.0676s | 1213.1 / 1217.3 MiB |
| `front_torso_right_arm` (`textured`) | Phản chiếu | 98.8% / 7 px | 39.655 | 13.602 | 20.810 | 39.655 | 27.79 / 19.13 / 25.87 | 0.0144s | 103.5 / 131.1 MiB |
| | Telea | 100.0% / 0 px | 29.561 | 16.153 | 15.772 | 29.785 | 8.31 / 19.13 / 18.80 | 0.2097s | 104.1 / 131.1 MiB |
| | **LaMa** | 100.0% / 0 px | **24.318** | **18.129** | **14.292** | **24.393** | 13.02 / 19.13 / **15.17** | 3.7092s | 1430.3 / 1437.4 MiB |
| `front_belt_torso` (`textured`, hẹp) | Phản chiếu | 68.8% / 313 px | 30.906 | 15.178 | 15.466 | 30.906 | 25.19 / 11.23 / 26.48 | 0.0155s | 106.6 / 131.1 MiB |
| | **Telea** | 100.0% / 0 px | **22.283** | **17.637** | **10.612** | **21.872** | 10.56 / 11.23 / 12.91 | 0.2106s | 106.8 / 131.1 MiB |
| | LaMa | 100.0% / 0 px | 23.868 | 16.490 | 11.796 | 22.737 | 11.50 / 11.23 / **11.09** | 3.5317s | 1426.1 / 1440.1 MiB |
| `front_belt_hem` (`textured`, hẹp) | Phản chiếu | 53.0% / 667 px | 32.269 | 15.107 | 17.021 | 32.269 | 24.35 / 10.29 / 24.34 | 0.0152s | 109.5 / 131.1 MiB |
| | **Telea** | 100.0% / 0 px | **24.106** | **17.238** | **12.493** | **23.662** | 10.23 / 10.29 / 11.18 | 0.2138s | 109.7 / 131.1 MiB |
| | LaMa | 100.0% / 0 px | 25.158 | 16.816 | 13.330 | 27.615 | 10.75 / 10.29 / **9.65** | 3.6650s | 1430.2 / 1440.2 MiB |
| `front_left_thigh_hem` (`flat`) | Phản chiếu | 69.5% / 709 px | 26.241 | 15.770 | 11.846 | 26.241 | 11.34 / 3.63 / 12.79 | 0.0139s | 112.5 / 131.1 MiB |
| | Telea | 100.0% / 0 px | 16.242 | 18.900 | 7.512 | 17.686 | 3.85 / 3.63 / 4.86 | 0.2147s | 112.7 / 131.1 MiB |
| | **LaMa** | 100.0% / 0 px | **11.813** | **23.692** | **6.062** | **12.204** | 4.17 / 3.63 / **4.43** | 3.5119s | 1436.7 / 1443.8 MiB |
| `front_right_thigh_shin` (`flat`) | Phản chiếu | 95.6% / 17 px | 6.801 | 29.881 | 3.438 | 6.801 | 3.76 / 1.64 / 4.12 | 0.0151s | 115.4 / 131.1 MiB |
| | **Telea** | 100.0% / 0 px | **3.925** | **34.093** | **2.174** | **3.953** | 2.05 / 1.64 / **2.20** | 0.2096s | 115.7 / 131.1 MiB |
| | LaMa | 100.0% / 0 px | 4.476 | 32.617 | 2.821 | 4.546 | 1.88 / 1.64 / **2.20** | 3.6434s | 1415.0 / 1443.9 MiB |
| `crossed_rear_hem_bag` (`flat`) | Phản chiếu | 97.4% / 11 px | 30.321 | 15.072 | 17.126 | 30.321 | 17.31 / 3.01 / 18.17 | 0.0134s | 118.2 / 131.1 MiB |
| | Telea | 100.0% / 0 px | 9.025 | 26.190 | 5.437 | 9.387 | 3.36 / 3.01 / 4.09 | 0.1928s | 118.7 / 131.1 MiB |
| | **LaMa** | 100.0% / 0 px | **6.820** | **28.769** | **5.088** | **6.938** | 4.44 / 3.01 / **3.83** | 3.4976s | 1428.2 / 1443.9 MiB |
| `crossed_rear_hem_hem` (`textured`) | Phản chiếu | 95.7% / 23 px | 30.938 | 15.012 | 16.616 | 30.938 | 19.37 / 14.07 / 19.85 | 0.0143s | 121.1 / 131.1 MiB |
| | **Telea** | 100.0% / 0 px | **19.401** | **19.787** | **10.109** | **19.679** | 11.73 / 14.07 / 13.90 | 0.2074s | 121.6 / 131.1 MiB |
| | LaMa | 100.0% / 0 px | 19.841 | 18.293 | 10.923 | 20.355 | 11.08 / 14.07 / **9.81** | 3.5324s | 1432.9 / 1445.2 MiB |

### 3.3 Kiểm chứng tuân thủ Quy định chạy LaMa
- Gọi tiến trình riêng qua `runs/m1-tools/lama/.venv/Scripts/python.exe` (`torch 2.9.1+cpu`, `cuda_available = false`).
- Xác minh cứng đường dẫn và SHA-256 checkpoint `runs/m1-tools/lama/weights/big-lama/models/best.ckpt` == `fccb7adffd53ec0974ee5503c3731c2c2f1e7e07856fd9228cdcc0b46fd5d423` ở cả tiến trình cha và tiến trình con; từ chối checkpoint tùy ý (đã kiểm thử tự động).
- Xóa sạch RGB/alpha vùng che trước khi đệm bội số 8, cắt về đúng canvas gốc, ghép RGB trong mask và giữ nguyên alpha gốc; toàn bộ 8 vùng đều có `0` pixel RGBA sai khác ngoài mask.
- Kiểm thử đổi màu đáp án bên trong mask (`(255,0,255)` vs `(0,255,0)`) trên canvas lẻ `37×29` có mask chạm sát **cả mép trên-trái và dưới-phải** cho `input_tensor_sha256` và đầu ra LaMa end-to-end **trùng khớp từng bit**.

---

## 4. Đề xuất theo loại vùng và giới hạn

*Lưu ý: Chưa chọn phương pháp mới làm mặc định và chưa tích hợp vào `scripts/m1.py`; phần dưới là đề xuất kỹ thuật chờ Codex duyệt phạm vi bước tiếp theo.*

- **Vùng mảng phẳng chuyển sắc hoặc đầu thuôn dài (`front_left_thigh_hem`, `crossed_rear_hem_bag`) và lớp rộng có họa tiết/nếp vải (`front_torso_*`):** Đề xuất cân nhắc **LaMa** làm ứng viên ưu tiên về chất lượng (`MAE 9.811` trên nhóm `flat`, `21.11 / 24.32` trên `torso`, giảm lỗi biên tốt nhất) nếu chấp nhận chi phí CPU `~3.5–4.1s/vùng` (khi chạy toàn canvas) và `~1.45 GiB RAM`. Nếu triển khai ở mốc sau, có thể nghiên cứu cắt ROI có đệm quanh bộ phận để giảm chi phí CPU/RAM (cần benchmark lại riêng).
- **Vùng dải hẹp ít ngữ cảnh donor (`front_belt_*`), mảng phẳng rất đồng nhất (`front_right_thigh_shin`), hoặc chế độ nhanh gọn nhẹ không cần PyTorch:** Đề xuất cân nhắc **OpenCV Telea (giao thức `donor_only`)**. Telea đạt `100%` độ phủ, nhanh hơn LaMa ~17× (`~0.21s/vùng`), chỉ dùng `~131 MiB RAM`, không sinh mảng tối ở nhánh đai hẹp (`front_belt_hem` `own_MAE 23.66` so với LaMa `27.62`) và vượt xa Phản chiếu hiện tại ở mọi vùng.
- **Phản chiếu hiện tại (`scripts/m1.py`):** Nhanh nhất (`~0.015s/vùng`), nhưng `erode(5×5)` bỏ trống tới `47.0%` trên `belt` và `30.5%` trên đầu đùi `left_thigh`, đồng thời phản chiếu họa tiết/viền sáng gây bước nhảy biên cao (`18.64` vs `8.82` tự nhiên).
- **Giới hạn cần ghi nhớ:**
  1. Phép che giả chỉ đo khả năng nội suy từ phần còn nhìn thấy của cùng lớp, **không chứng minh giải phẫu ẩn, hình khối khớp hay họa tiết thật bị che khuất** (nhìn rõ ở `crossed_rear_hem_hem`, nơi cả Telea lẫn LaMa đều không thể tái tạo chính xác hoa văn viền vàng bị che kín).
  2. Ảnh đánh giá là lớp RGBA tách lẻ; việc dùng `inpaint_mask = ~visible_donor` tránh chảy nền đen nhưng giả định vùng ngoài lớp là trong suốt không cung cấp ngữ cảnh màu.
  3. Thời gian LaMa đo trên toàn canvas gốc (`888×352` / `888×336`) chạy 4 luồng CPU; chưa thử tối ưu kích thước ROI.

---

## 5. Lệnh tái lập, kết quả kiểm thử và danh sách tệp thay đổi

### 5.1 Lệnh tái lập (CPU ngoại tuyến, PowerShell tại thư mục gốc)
```powershell
# 1. Chạy đánh giá đầy đủ (tạo thư mục mới hoặc chỉ định --out)
& .\.venv\Scripts\python.exe -X utf8 -m scripts.evaluate_m1_recovery --out runs/m1-eval/20261229-222200

# 2. Chạy kiểm thử tự động M1-01 riêng
& .\.venv\Scripts\python.exe -X utf8 -m unittest tests/test_m1_recovery.py -v

# 3. Chạy toàn bộ bộ kiểm thử dự án (50 nền + 6 M1-01 = 56 tests)
$env:ANALYSIS_DIR='runs/auto/benchmark/geometry-e4597eea'
& .\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests
```

### 5.2 Kết quả kiểm thử & đối chiếu toàn vẹn
- `tests/test_m1_recovery.py`: **6/6 tests OK (`10.161s`)** — gồm kiểm tra khớp Godot (`42.470→17.321`, `1.462→789`), tái lập mask, chống rò đáp án cho Phản chiếu/Telea/tiền xử lý LaMa ở cả 4 mép ảnh, `0` sai khác RGBA ngoài mask, từ chối checkpoint tùy ý và kiểm thử tiến trình con LaMa end-to-end.
- Toàn bộ bộ kiểm thử dự án (`unittest discover -s tests`): **56/56 tests OK (`16.513s`)** ([`unittest_all.log`](../../runs/m1-eval/20261229-222200/unittest_all.log)).
- Đối chiếu mã băm toàn vẹn với `inventory_before.json` (trừ `ANTIGRAVITY_TASK.md` do Codex cập nhật): **`0` tệp nền bị thay đổi** (`runs/m1/20261229-175700-78967`, `runs/auto/`, `latest.json`, `fixtures/`, `models/`, `.venv/`, `scripts/m1.py`, `godot/m1.gd` nguyên vẹn).

### 5.3 Danh sách tệp thay đổi (đúng 4 vị trí được phép của M1-01)
1. [`scripts/evaluate_m1_recovery.py`](../../scripts/evaluate_m1_recovery.py) (tạo mới)
2. [`tests/test_m1_recovery.py`](../../tests/test_m1_recovery.py) (tạo mới)
3. [`docs/reports/M1_01_RESULT.md`](M1_01_RESULT.md) (tạo mới báo cáo này)
4. `runs/m1-eval/20261229-222200/` (tạo mới: `evaluation.json`, `comparison_light.png`, `comparison_dark.png`, `eval.log`, `unittest_all.log`, `masks/`, `inputs/`, `ground_truth/`, `outputs/`, `lama_worker/`).

**Dừng tại đây chờ Codex nghiệm thu M1-01; chưa tích hợp vào mã sản xuất và chưa bắt đầu M1-02.**
