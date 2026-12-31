# Báo cáo M1-03 · Sửa kiểm tra vùng phục dựng và cải thiện đường nối

**Trạng thái:** CHỜ DUYỆT
**Mã lượt chạy:** `runs/m1-03/20261229-225200` · **Thời điểm hoàn tất:** 2026-12-29 23:05 +07:00
**Tóm tắt điều hành (13 dòng):**
1. **Bước 1 (Sửa kiểm tra trước khi tối ưu):** Đã sửa `verify_godot_branch` trong [`scripts/m1_recovery.py`](../../scripts/m1_recovery.py) để dùng **hai bản sao đối chứng trắng/đen độc lập** (`runs/m1-03/20261229-225200/sentinels/{white,black}`, mỗi bản đạt `M1_CHECK_OK 190` qua Godot 4.7.2), lấy `allowed_mask = (white != black)` hoàn toàn độc lập với nhánh cần kiểm tra; kiểm tra thêm khung tắt phục dựng, lớp trên, alpha, tư thế gốc và trả mã lỗi khác `0` khi thất bại.
2. Đối chiếu lại cả **3 nhánh M1-02** (`reflection`, `telea`, `hybrid`) bằng đối chứng trắng/đen độc lập: **đạt 3/3 (`0` vi phạm)** trên `34.396 px` (`front`) và `776 px` (`crossed`), giữ nguyên `17.321` và `789`. Đã kiểm thử tự động cố tình sửa 1 px ngoài vùng, 1 px lớp trên, 1 giá trị alpha, 1 px khung tắt phục dựng và mã thoát CLI khác `0` ([`tests/test_m1_seams.py`](../../tests/test_m1_seams.py), `4/4 OK`).
3. **Bước 2 (Sửa màu vai & đường nối — nhánh `seam_guarded`):** Phát hiện dải nâu tối ở vai đến từ viền biên/bóng tiếp xúc `2–3 px` tối trên `torso` (`dL = +19.0`, `dRGB = 34.7` so với lõi vải xanh). Triển khai cơ chế tổng quát không theo tọa độ/tên ảnh trong [`scripts/m1_seams.py`](../../scripts/m1_seams.py): cắt viền tối khỏi seed nội suy (`rim_trim = 3.5 px`) + bộ chặn kéo mép tối (`evaluate_smear_guard`) tự chuyển sang Telea cắt viền sâu hoặc phản chiếu khi nội suy lệch sáng/màu mạnh.
4. Trên lớp thật (giữ nguyên mask & alpha cũ), bộ chặn tự động kích hoạt đúng tại `front/torso<-left_upper_arm` (`556 px`), `front/torso<-belt` (`989 px`, đều chuyển sang `telea_rim_trim_guarded`) và `front/neck<-hair` (`10 px`, quay về phản chiếu); hai vai (`+9 px` trái, `-9 px` phải) và vùng trên thắt lưng (`+6°`) đã loại bỏ hoàn toàn dải nâu tối, trở về màu vải xanh lam tự nhiên.
5. **Bước 3 (10 ca che giả holdout độc lập, `HOLDOUT_SEED=20261230`, `6.450` vị trí, `0` trùng 8 ca M1-01):** `seam_guarded` không kích hoạt nhầm trên holdout, giữ nguyên `MAE 22.313` (`fill 95.8%`) so với `reflection 30.117` (`83.8%`) và `telea 23.831` (`100%`). Tuy nhiên trên giao chung `5.402 px`, **Telea thuần (`21.596`, biên `7.476`) vượt `hybrid_m102/seam_guarded` (`22.708`, biên `12.248`)** vì 7/10 ca holdout là khớp chưa có quy tắc nên vẫn giữ phản chiếu.
6. Nhánh `seam_guarded` đạt **`M1_CHECK_OK 190`** qua Godot 4.7.2, **`0` vi phạm** trước đối chứng trắng/đen độc lập, số hở gần biên giữ nguyên **`17.321` (`front`)** và **`789` (`crossed`)**.
7. Toàn bộ bộ kiểm thử dự án (`ANALYSIS_DIR=runs/auto/benchmark/geometry-e4597eea`) đạt **`66/66 tests OK`** (`44.161s`). **Giữ phản chiếu làm mặc định, dừng chờ Codex nghiệm thu, chưa mở mesh/rig hay M1-04.**
8. Bằng chứng: [`m1_03_summary.json`](../../runs/m1-03/20261229-225200/m1_03_summary.json) · [`m1_02_reverify_with_sentinels.json`](../../runs/m1-03/20261229-225200/m1_02_reverify_with_sentinels.json) · [`m1_03_closeup_light.png`](../../runs/m1-03/20261229-225200/m1_03_closeup_light.png) · [`m1_03_closeup_dark.png`](../../runs/m1-03/20261229-225200/m1_03_closeup_dark.png) · [`unittest_all.log`](../../runs/m1-03/20261229-225200/unittest_all.log).

---

## 1. Sửa `verify_godot_branch` bằng đối chứng trắng/đen độc lập và kiểm chứng lại M1-02

### 1.1 Sửa lỗi tự suy vùng cho phép
- **Lỗi cũ ở M1-02:** `exposed_area = (f0 != f1) | (f0 != ref_f1)` tự bao gồm mọi pixel sai lệch trong chính `f1` cần kiểm tra, nên một pixel bị hỏng ngoài vùng phục dựng thật có thể tự lọt vào `exposed_area`.
- **Cơ chế mới (`build_sentinel_branches` + `verify_godot_branch`):**
  1. Dựng hai bản sao độc lập `sentinels/white` và `sentinels/black` từ `runs/m1/20261229-175700-78967`, thay riêng RGB của các pixel có `alpha > 0` trong `motion/*/fixed.png` và `motion/*/extension.png` lần lượt bằng `(255,255,255)` và `(0,0,0)`, giữ nguyên tuyệt đối alpha, lớp gốc, `below`/`above`, `reassembled` và tâm xoay.
  2. Kết xuất cả hai bản sao qua Godot 4.7.2 (`M1_CHECK_OK 190` cho cả `white` và `black`).
  3. Tính `allowed_mask = np.any(f_white != f_black, axis=2)` hoàn toàn độc lập với nhánh cần nghiệm thu. Bắt buộc truyền `sentinel_dir` (thiếu → ném `ValueError`).
  4. Kiểm tra đồng thời: (a) khung tắt phục dựng `f0 == ref_f0` từng byte, (b) lớp trên/vũ khí `above` bất biến, (c) kênh alpha `f1[:,:,3] == ref_f1[:,:,3]` từng byte, (d) tư thế gốc khớp `reassembled.png`, (e) `0` pixel thay đổi ngoài `allowed_mask`, (f) trả mã thoát khác `0` trên CLI (`scripts/m1.py`) khi bất kỳ kiểm tra nào thất bại.

### 1.2 Đối chứng lại 3 nhánh M1-02 bằng oracle độc lập (cổng Bước 1)

| Nhánh M1-02 | `M1_CHECK_OK 190` | Vùng cho phép oracle (`front` / `crossed`) | Ngoài vùng cho phép | Lớp trên / vũ khí | Sai lệch alpha | Khung tắt phục dựng (`f0`) | Hở gần biên (`front` / `crossed`) | Trạng thái |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| `reflection` | Đạt | 34.396 / 776 px | 0 | 0 | 0 | 0 | 17.321 / 789 | **ĐẠT** |
| `telea` | Đạt | 34.396 / 776 px | 0 | 0 | 0 | 0 | 17.321 / 789 | **ĐẠT** |
| `hybrid` | Đạt | 34.396 / 776 px | 0 | 0 | 0 | 0 | 17.321 / 789 | **ĐẠT** |

### 1.3 Kiểm thử cố tình sửa lỗi 1 pixel (`tests/test_m1_seams.py`)
- Sửa **1 pixel RGB ngoài `allowed_mask`** → bị bắt với `scope="outside_allowed_change"`, `px=1`, `all_checks_ok=False`.
- Sửa **1 pixel trên lớp trên (`above.png`)** → bị bắt với `scope="protected_foreground"`, `all_checks_ok=False`.
- Sửa **1 giá trị alpha trong `allowed_mask`** → bị bắt với `scope="alpha_mismatch"`, `px=1`, `all_checks_ok=False`.
- Sửa **1 pixel trên khung tắt phục dựng `f0`** → bị bắt với `scope="off_frame_mismatch"`, `px=1`.
- Gọi CLI `python -m scripts.m1 --m1-03 --verify-godot-only` trên nhánh lỗi → trả mã thoát **khác `0`**.

---

## 2. Sửa màu vai và đường nối (nhánh `seam_guarded`, giữ nguyên mask & alpha cũ)

### 2.1 Nguyên nhân định lượng & cơ chế tổng quát (không mã hóa tọa độ hay tên ảnh)
Đo trên phần nhìn thấy của `front/torso` trước khi nội suy cho thấy lớp minh họa có viền biên/bóng tiếp xúc tối dày ~`2–3 px` dọc ranh giới bộ phận che:
- `torso <- left_upper_arm`: viền `<= 2.5 px` có `RGB [86.3, 84.1, 82.1]` (nâu xám, `luma 84.5`) vs lõi vải `4.5–12 px` có `RGB [92.8, 111.6, 110.6]` (xanh lam, `luma 103.5`, `dL = +19.0`, `dRGB = 34.7`).
- `torso <- right_upper_arm`: viền `RGB [70.9, 74.5, 73.9]` vs lõi `RGB [82.4, 99.8, 99.3]` (`dL = +17.0`, `dRGB = 30.9`).
- `torso <- belt`: viền `RGB [65.9, 77.2, 79.3]` vs lõi `RGB [95.8, 113.2, 114.2]` (`dL = +25.1`, `dRGB = 44.6`).

Cơ chế hai tầng tổng quát trong [`scripts/m1_seams.py`](../../scripts/m1_seams.py) (chỉ đọc pixel donor nhìn thấy, tuyệt đối không đọc đáp án, tọa độ hay tên ảnh; chốt tham số trước khi chạy holdout):
1. **Cắt viền tối khỏi seed nội suy (`detect_boundary_rim` + `make_rim_trimmed_donor`):** Khi `inner (4..12 px) >= 64 px` và `dL >= 12.0` (hoặc `dRGB >= 24.0` với `dL > 4.0`), tạm loại dải viền `<= 3.5 px` khỏi seed của LaMa/Telea để lấy mẫu sâu hơn trong cùng chất liệu. Khi ghép kết quả vẫn chỉ ghi trong `eval_mask` (`0` pixel đổi ngoài mask, giữ nguyên dải viền gốc nhìn thấy).
2. **Bộ chặn kéo mép tối (`evaluate_smear_guard`):** So màu trung bình vừa nội suy với vùng lõi nhìn thấy `inner`. Nếu vẫn bị kéo tối (`lệch sáng >= 15.0`) hoặc lệch màu mạnh (`dRGB >= 28.0` và lớn hơn `1.25×` phản chiếu), tự động chuyển sang **Telea cắt viền sâu** (nếu trung thực với `inner`) hoặc **quay về phản chiếu trong lõi**.

### 2.2 Kích hoạt thực tế trên lớp M1 (`runs/m1-03/20261229-225200/branches/seam_guarded`)
- **Phân bổ `front` (`15.485 px`):** `lama_rim_trim` `6.773 px` (`left/right_thigh<-hem`, `torso<-right_upper_arm`), `reflection` `4.959 px`, `telea` `1.789 px`, `telea_rim_trim_guarded` `1.545 px`, `telea_rim_trim` `269 px` (`neck<-face`), `lama` `140 px` (`torso<-neck`), `reflection_guarded` `10 px` (`neck<-hair`).
- **Phân bổ `crossed` (`1.236 px`):** `telea` `586 px` (`rear_hem<-hem`), `lama` `500 px` (`rear_hem<-bag`), `reflection` `150 px` (`rear_hem<-right_thigh`).
- **3 điểm tự động kích hoạt bộ chặn kéo mép tối:**
  1. `front / torso <- left_upper_arm` (`556 px`): LaMa cắt viền vẫn tối đi `-29.1` (`dRGB 48.1`) → tự chuyển sang `telea_rim_trim_guarded` (lệch sáng còn `-9.1`, `dRGB 18.2`, khôi phục màu vải xanh lam).
  2. `front / torso <- belt` (`989 px`): LaMa cắt viền tối đi `-35.5` (`dRGB 60.0`) → tự chuyển sang `telea_rim_trim_guarded` (lệch sáng còn `-6.5`, `dRGB 11.0`).
  3. `front / neck <- hair` (`10 px`): Telea cắt viền tối đi `-19.5` (`dRGB 32.7`) → tự quay về `reflection_guarded` (`dRGB 9.6`).
- **Tài nguyên dựng nhánh `seam_guarded`:** Tổng `30.75s` (tiến trình con LaMa nạp 1 lần `0.813s`, Peak RAM `1,440.16 MiB`; tiến trình cha Peak RAM `483.46 MiB`, `fallback_triggered = false`).
- **Không mở rộng mask trong M1-03:** Tập trung nhánh sửa màu thuần trên mask & alpha cũ để tách sạch chất lượng màu khỏi diện tích, tuyệt đối không lấp nền tự nhiên.

---

## 3. Đánh giá độc lập: 10 ca che giả holdout và 190 khung Godot

### 3.1 Bộ 10 ca che giả holdout (`HOLDOUT_SEED = 20261230`, `0` trùng 8 ca M1-01)

| Tổng hợp 10 ca holdout (`6.450` vị trí duy nhất, `0` trùng lặp) | Tỷ lệ lấp | Bỏ trống (px) | MAE trên vùng tự lấp | PSNR tự lấp (dB) | MAE trên giao chung (`5.402 px`) | Sai số gradient biên (giao chung) | Thời gian suy luận |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Phản chiếu** | 83.8% | 1.048 | 30.117 | 14.936 | 30.117 | 16.646 | `0.141s` |
| **OpenCV Telea** | **100.0%** | **0** | 23.831 | 16.663 | **21.596** | **7.476** | `2.242s` |
| **Kết hợp M1-02 (`hybrid_m102`)** | 95.8% | 268 | **22.313** | **16.670** | 22.708 | 12.248 | `8.518s` |
| **Sửa đường nối M1-03 (`seam_guarded`)** | 95.8% | 268 | **22.313** | **16.670** | 22.708 | 12.248 | `8.518s` |

#### Chi tiết từng vùng holdout (10 ca)

| Ca holdout (`region_id`) | Nhóm khớp | Mask / Giao (px) | Áp dụng `seam_guarded` | Refl (lấp% / MAE chung / biên) | Telea (MAE chung / toàn mask / biên) | Hybrid M1-02 = Seam-Guarded (MAE chung / tự lấp / biên) |
|---|---|---:|---|---|---|---|
| `holdout_front_torso_left_arm` | Vai trái (thân áo) | 588 / 580 | `lama` | 98.6% / 41.041 / 26.71 | 27.493 / 27.736 / 12.10 | **23.350 / 23.935 / 10.57** |
| `holdout_front_left_arm_torso` | Vai trái (bắp tay) | 453 / 433 | `reflection` | 95.6% / 30.168 / 13.41 | **25.282 / 24.996 / 6.14** | 30.168 / 30.168 / 13.41 |
| `holdout_front_right_arm_torso` | Vai phải (bắp tay) | 438 / 426 | `reflection` | 97.3% / 37.437 / 17.24 | **32.326 / 33.883 / 8.74** | 37.437 / 37.437 / 17.24 |
| `holdout_front_left_arm_forearm` | Khuỷu trái | 163 / 163 | `reflection` | 100.0% / 12.873 / 8.59 | **5.881 / 5.881 / 2.33** | 12.873 / 12.873 / 8.59 |
| `holdout_front_right_forearm_arm` | Khuỷu phải | 183 / 183 | `reflection` | 100.0% / 9.934 / 6.11 | **6.102 / 6.102 / 2.67** | 9.934 / 9.934 / 6.11 |
| `holdout_front_left_shin_thigh` | Gối trái | 420 / 380 | `telea` | 90.5% / 18.221 / 5.82 | **16.623 / 22.473 / 2.73** | **16.623 / 22.473 / 2.73** |
| `holdout_front_right_thigh_hem` | Đùi phải sát tà | 2.370 / 1.638 | `lama` | 69.1% / 27.368 / 13.18 | 17.319 / 20.856 / 5.52 | **9.570 / 11.515 / 3.70** |
| `holdout_front_left_shin_boot` | Cổ ủng trái | 256 / 253 | `reflection` | 98.8% / 8.818 / 4.48 | **7.403 / 7.501 / 2.23** | 8.818 / 8.818 / 4.48 |
| `holdout_front_hem_belt` | Tà trước sát đai | 1.422 / 1.197 | `reflection` | 84.2% / 38.462 / 22.58 | **29.317 / 32.241 / 11.70** | 38.462 / 38.462 / 22.58 |
| `holdout_crossed_rear_hem_thigh` | Tà sau sát đùi | 157 / 149 | `reflection` | 94.9% / 39.843 / 37.76 | **15.264 / 16.115 / 9.07** | 39.843 / 39.843 / 37.76 |

**Phân tích trung thực kết quả holdout & mọi suy giảm/giới hạn:**
1. Trên **3 ca đã có quy tắc từ M1-02** (`torso<-left_upper_arm`, `right_thigh<-hem`, `left_shin<-left_thigh`), quy tắc khái quát hóa tốt sang nửa đối xứng chưa từng thấy (`MAE 23.350`, `9.570`, `16.623`).
2. Trên **7 ca khớp chưa có quy tắc** (bắp tay–thân áo, khuỷu, cổ ủng, tà trước–đai, tà sau–đùi), vì `hybrid_m102 / seam_guarded` bảo thủ giữ `reflection`, **OpenCV Telea vượt phản chiếu ở cả 7/7 ca**, kéo MAE giao chung của Telea (`21.596`, biên `7.476`) thấp hơn `hybrid_m102 / seam_guarded` (`22.708`, biên `12.248`). Đây là bằng chứng định lượng cho thấy các đường nối khuỷu, cổ ủng, tà trước–đai và tà sau–đùi là ứng viên rất mạnh cho Telea (có kèm bộ chặn viền tối) ở mốc sau nếu Codex duyệt.
3. Trên 9/10 ca che giả holdout, vì dải che giả lấy bên trong phần nhìn thấy nên bản thân dải che đã bóc mất viền tối ngoài cùng (`rim_contaminated = False`) — do đó `seam_guarded` không gây suy giảm trên holdout, còn tác dụng sửa màu của nó thể hiện trực tiếp trên **mặt nạ khuất thật** vốn tiếp giáp thẳng với đường viền tối của lớp.

### 3.2 Kết quả Godot 190 khung & đánh giá ảnh cận cảnh nền sáng/tối (`seam_guarded`)
- **Kiểm tra Godot 4.7.2 bằng đối chứng trắng/đen độc lập:** `M1_CHECK_OK 190`, `all_checks_ok = true`, `violations = []` (`outside_allowed_changes = 0`, `foreground_violations = 0`, `alpha_violations = 0`, `off_frame_violations = 0`, `introduced_holes = 0`, tư thế gốc khớp từng pixel).
- **Số hở gần biên giữ nguyên tuyệt đối:** `front` **`42.470 → 17.321`**, `crossed` (`rear_hem`) **`1.462 → 789`** (giữ nguyên toàn bộ số liệu theo lớp vì không thay đổi mask và alpha).
- **Đánh giá trực quan trên [`m1_03_closeup_light.png`](../../runs/m1-03/20261229-225200/m1_03_closeup_light.png) & [`m1_03_closeup_dark.png`](../../runs/m1-03/20261229-225200/m1_03_closeup_dark.png):**
  - **Hai vai (`front/left_upper_arm +9 px`, `front/right_upper_arm -9 px`):** Dải nâu tối dọc phía sau cả hai cánh tay ở M1-02 đã bị **loại bỏ hoàn toàn**, thay bằng vải xanh lam khớp tông với thân áo và đối xứng hai bên.
  - **Thắt lưng (`front/belt +6°`):** Vệt sẫm màu nâu phía trên bên phải đai ở M1-02 được thay bằng màu vải xanh lam sạch hơn.
  - **Khuỷu, gối, cổ ủng, tà trước/đùi, tà sau `crossed`:** Không có suy giảm; khớp gối và hai biên tà sau giữ độ mượt của Telea/LaMa, đùi dưới tà trước giữ chuyển sắc mịn (`lama_rim_trim`), thứ tự lớp và vũ khí không bị che lấn (`0` vi phạm).
  - **Lỗi tồn đọng chưa thuộc phạm vi sửa màu phục dựng:** Viền sáng mảnh trên nền tối tại mép lớp chuyển động (`hem`, `left_shin`) vẫn còn giống nhau ở mọi phương án do alpha bán trong suốt của lớp gốc.

---

## 4. Kiểm thử, lệnh tái lập và danh sách tệp thay đổi

### 4.1 Kết quả kiểm thử & toàn vẹn nền
- `tests/test_m1_seams.py`: **4/4 OK (`12.552s`)** ([`test_m1_seams.log`](../../runs/m1-03/20261229-225200/test_m1_seams.log)).
- Toàn bộ bộ kiểm thử dự án (`$env:ANALYSIS_DIR='runs/auto/benchmark/geometry-e4597eea'`): **66/66 tests OK (`44.161s`)** ([`unittest_all.log`](../../runs/m1-03/20261229-225200/unittest_all.log)).
- Đối chiếu mã băm toàn bộ tệp nền (trừ `ANTIGRAVITY_TASK.md`): **`0` sai khác**; `latest.json`, `godot/m1.gd`, `runs/m1/20261229-175700-78967`, `runs/m1-02/20261229-223500` và `runs/review-m1-02-223500` nguyên vẹn.

### 4.2 Lệnh tái lập (PowerShell tại thư mục gốc)
```powershell
# 1. Dựng sentinel trắng/đen, chạy 10 ca holdout và dựng nhánh seam_guarded
& .\.venv\Scripts\python.exe -X utf8 -m scripts.m1 --m1-03 --skip-godot --out runs/m1-03/20261229-225200

# 2. Kết xuất Godot 4.7.2 không giao diện 190 khung cho 2 sentinel và nhánh seam_guarded
$godot = 'D:\Godot_v4.7.2-stable_win64_console.exe'
foreach ($rel in @('sentinels/white','sentinels/black','branches/seam_guarded')) {
  $b = (Resolve-Path "runs/m1-03/20261229-225200/$rel").Path
  & $godot --path godot --log-file "$b\viewer.log" --headless res://m1.tscn -- ($b.Replace('\','/')) --check 2>&1 | Tee-Object -FilePath "$b\check.log"
}

# 3. Đối chứng nhánh seam_guarded bằng oracle trắng/đen và xuất ảnh cận cảnh sáng/tối
& .\.venv\Scripts\python.exe -X utf8 -m scripts.m1 --m1-03 --verify-godot-only --out runs/m1-03/20261229-225200

# 4. Chạy toàn bộ bộ kiểm thử dự án (66 tests)
$env:ANALYSIS_DIR='runs/auto/benchmark/geometry-e4597eea'
& .\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests
```

### 4.3 Danh sách tệp thay đổi & bằng chứng (đúng phạm vi M1-03)
1. [`scripts/m1_recovery.py`](../../scripts/m1_recovery.py) (sửa `verify_godot_branch` dùng oracle trắng/đen độc lập, kiểm tra thêm `f0`, `above`, `alpha`)
2. [`scripts/m1.py`](../../scripts/m1.py) (thêm tùy chọn `--m1-03`, `--sentinel-dir`, trả mã lỗi khác `0` khi xác minh thất bại; giữ nguyên mặc định phản chiếu và chế độ M1-02)
3. [`scripts/m1_seams.py`](../../scripts/m1_seams.py) (tạo mới: dựng sentinel trắng/đen, phát hiện/cắt viền tối, bộ chặn kéo mép tối, 10 ca holdout, dựng nhánh `seam_guarded` và ảnh cận cảnh sáng/tối)
4. [`tests/test_m1_seams.py`](../../tests/test_m1_seams.py) (tạo mới: 4 bộ kiểm thử lỗi 1 pixel, mã thoát CLI, holdout tách rời, bộ chặn kéo mép tối)
5. [`docs/reports/M1_03_RESULT.md`](M1_03_RESULT.md) (tạo mới báo cáo này)
6. `runs/m1-03/20261229-225200/` (tạo mới: [`m1_03_summary.json`](../../runs/m1-03/20261229-225200/m1_03_summary.json), [`m1_02_reverify_with_sentinels.json`](../../runs/m1-03/20261229-225200/m1_02_reverify_with_sentinels.json), [`holdout_results.json`](../../runs/m1-03/20261229-225200/holdout_benchmark/holdout_results.json), [`m1_03_closeup_light.png`](../../runs/m1-03/20261229-225200/m1_03_closeup_light.png), [`m1_03_closeup_dark.png`](../../runs/m1-03/20261229-225200/m1_03_closeup_dark.png), [`m1_03_build.log`](../../runs/m1-03/20261229-225200/m1_03_build.log), [`m1_03_godot_verify.log`](../../runs/m1-03/20261229-225200/m1_03_godot_verify.log), [`test_m1_seams.log`](../../runs/m1-03/20261229-225200/test_m1_seams.log), [`unittest_all.log`](../../runs/m1-03/20261229-225200/unittest_all.log), `sentinels/{white,black}/` và `branches/seam_guarded/`).

**Dừng tại đây chờ Codex nghiệm thu M1-03; giữ phản chiếu làm mặc định, chưa triển khai mesh, rig hay mở M1-04.**
