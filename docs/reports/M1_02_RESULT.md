# Báo cáo M1-02 · Phục dựng trên lớp thật và kiểm tra chuyển động

**Trạng thái:** CHỜ DUYỆT
**Mã lượt chạy:** `runs/m1-02/20261229-223500` · **Thời điểm hoàn tất:** 2026-12-29 22:43 +07:00
**Tóm tắt điều hành (13 dòng):**
1. Đã thêm mô-đun phục dựng theo vùng [`scripts/m1_recovery.py`](../../scripts/m1_recovery.py) và tùy chọn `--m1-02` vào [`scripts/m1.py`](../../scripts/m1.py); **giữ nguyên hành vi mặc định (phản chiếu)** của lệnh M1 cũ và không sửa `latest.json`, mốc cũ hay trình xem Godot.
2. Phương án kết hợp (`hybrid`) định tuyến thuần theo quan hệ `(bộ phận, vùng che)` và bán kính lõi donor (không dò tên ảnh, tọa độ cố định hay màu trong mask): **LaMa** cho thân áo, đùi sát tà, tà sau sát túi; **Telea** cho thắt lưng, dải hẹp (`neck`), đường nối đùi–cẳng chân, tà sau sát tà trước; **Phản chiếu** cho các vùng chưa có bằng chứng. Chống trộn trùng xác định và tự động chuyển về Telea khi LaMa lỗi/sai SHA-256.
3. Chạy lại **8 ca che giả** (`seed=20261229`): phương án **kết hợp** vượt cả 3 phương pháp đơn lẻ — trên `7.480` lượt đạt `MAE 17.501` (`Telea 20.011`, `LaMa thuần M1-01 18.447`, `Phản chiếu 28.590` trên `5.709` lượt), trên **`7.063` vị trí duy nhất** đạt **`MAE 17.409`** (`Telea 20.037`, `LaMa thuần 18.274`), tỷ lệ lấp `100%`, giảm nửa số lượt gọi LaMa (`4` thay vì `8`).
4. Áp dụng trên mặt nạ phục dựng thật chung của `runs/m1/20261229-175700-78967` (`15.485 px` `front`, `1.236 px` `crossed`): trên nhánh `hybrid`, `front` dùng `8.458 px` LaMa / `2.068 px` Telea / `4.959 px` Phản chiếu; `crossed` dùng `500 px` LaMa / `586 px` Telea / `150 px` Phản chiếu; ghi rõ `belt` có `0` pixel mặt nạ trong mốc M1 nên không áp dụng trên lớp thật.
5. Kiểm tra **Godot 4.7.2** không giao diện đủ **`190 khung × 3 phương án` (`570` khung)**: cả 3 nhánh đều đạt `M1_CHECK_OK 190`, tư thế gốc khớp từng pixel, `0` vi phạm lớp trên/vũ khí, `0` thay đổi ngoài vùng phục dựng lộ ra; số hở gần biên giữ nguyên chính xác **`17.321` (`front`)** và **`789` (`crossed`)** (không suy diễn giảm lỗ hở từ MAE).
6. Ảnh cận cảnh nền sáng/tối cho thấy `hybrid` cải thiện rõ vết nối ở đùi sát tà, khớp gối, thắt lưng trên thân áo và hai biên tà sau `crossed`, nhưng **bộc lộ 1 lỗi màu thực tế mới** ở `front/left_upper_arm (+9 px)` (Telea & LaMa kéo viền nâu tối sát mép `torso` ra sau cánh tay, trong khi phản chiếu ăn sâu vào vải xanh) và vẫn giữ viền sáng mảnh trên nền tối do alpha mép lớp gốc.
7. Toàn bộ bộ kiểm thử dự án (`ANALYSIS_DIR=runs/auto/benchmark/geometry-e4597eea`) đạt **`62/62 tests OK`** (`33.556s`, gồm 50 nền + 6 M1-01 + 6 M1-02 hồi quy/dự phòng/chồng lấn). **Dừng tại đây chờ Codex nghiệm thu, chưa đổi mặc định hay mở M1-03.**
8. Bằng chứng: [`m1_02_summary.json`](../../runs/m1-02/20261229-223500/m1_02_summary.json) · [`motion_closeup_light.png`](../../runs/m1-02/20261229-223500/motion_closeup_light.png) · [`motion_closeup_dark.png`](../../runs/m1-02/20261229-223500/motion_closeup_dark.png) · [`unittest_all.log`](../../runs/m1-02/20261229-223500/unittest_all.log).

---

## 1. Quy tắc định tuyến kết hợp, xử lý trùng và nhánh dự phòng LaMa

- **Hàm định tuyến `select_hybrid_method(part, occluder, donor_opaque)`** trong [`scripts/m1_recovery.py`](../../scripts/m1_recovery.py): chuẩn hóa bỏ tiền tố `left_`/`right_`, chỉ đọc quan hệ `(part, occluder)` và bán kính khoảng cách Euclid của mặt nạ donor (tuyệt đối không đọc tên ảnh, tọa độ cố định hay màu bên trong vùng che):
  1. `part == "belt"` → `telea` (ưu tiên `10`)
  2. `(thigh, shin)` hoặc `(shin, thigh)` → `telea` (ưu tiên `20`)
  3. `(rear_hem, hem)` → `telea` (ưu tiên `30`)
  4. `part == "torso"` → `lama` (ưu tiên `40`)
  5. `(thigh, hem)` → `lama` (ưu tiên `50`)
  6. `(rear_hem, bag)` → `lama` (ưu tiên `60`)
  7. Dải hẹp theo hình học donor (`max_radius <= 6.0 px`, khớp `front/neck`) → `telea` (ưu tiên `70`)
  8. Mọi quan hệ chưa có bằng chứng M1-01 (`face`, `hem`, `upper_arm`, `forearm`, `hand`, `boot`, `shin<-boot`, `rear_hem<-thigh`) → `reflection` (ưu tiên `100`).
- **Chống trộn trùng (`resolve_disjoint_regions`):** Sắp xếp theo `(priority, occluder)` và cấp phát mặt nạ rời nhau tuyệt đối (`assigned = raw & ~claimed`), bảo đảm không pixel nào bị trộn hai lần.
- **Tái sử dụng quy định LaMa & nhánh dự phòng:** Gọi tiến trình con riêng `runs/m1-tools/lama/.venv/Scripts/python.exe` **nạp một lần cho cả lô**, xác minh cứng đường dẫn và SHA-256 `fccb7adffd53ec0974ee5503c3731c2c2f1e7e07856fd9228cdcc0b46fd5d423` ở cả tiến trình cha và con. Khi thiếu tệp, sai mã băm hoặc tiến trình lỗi, không nạp trọng số sai, ghi lỗi vào manifest và tự động chuyển toàn bộ vùng yêu cầu LaMa sang `telea` (đã kiểm thử tự động trên cả lớp thật và 8 ca che giả trong `test_lama_fallback_to_telea_on_invalid_checkpoint_real_and_synthetic`).

---

## 2. Kết quả 8 ca che giả với phương án kết hợp (lượt và 7.063 vị trí duy nhất)

### 2.1 Tổng hợp theo lượt (`7.480` lượt / `5.709` giao chung) và theo `7.063` vị trí duy nhất

Khi nhiều mask phủ cùng `(nhân vật, lớp, y, x)` (`417` lượt trùng trên tổng `7.480` lượt → `7.063` vị trí duy nhất; trên vùng phản chiếu lấp được là `165` lượt trùng → `5.544` vị trí duy nhất), thuật toán lấy trung bình sai số các lượt tại từng tọa độ trước rồi mới tính trung bình toàn cục.

| Phương án | Tỷ lệ lấp | Bỏ trống (lượt) | MAE toàn mask theo lượt (`7.480` / `5.709`) | MAE toàn mask theo vị trí duy nhất (`7.063` / `5.544`) | PSNR duy nhất (dB) | MAE giao chung theo lượt (`5.709`) | MAE giao chung duy nhất (`5.544`) | Lỗi gradient biên (giao chung) | Thời gian nạp + suy luận & RAM tiến trình |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| **Phản chiếu** | 76.3% | 1.771 | 28.590 (`5.709`) | 28.432 (`5.544`) | 15.644 | 28.590 | 28.432 | 19.323 | Cha: nạp `0s`, suy luận `0.122s`, Peak `379.21 MiB` |
| **OpenCV Telea** | **100.0%** | **0** | 20.011 (`7.480`) | 20.037 (`7.063`) | 18.557 | 19.327 | 19.480 | 9.800 | Cha: nạp `0s`, suy luận `1.818s`, Peak `379.21 MiB` |
| *LaMa thuần (tham chiếu M1-01)* | *100.0%* | *0* | *18.447 (`7.480`)* | *18.274 (`7.063`)* | *—* | *17.428* | *—* | *8.188* | *Con LaMa M1-01: nạp `0.659s`, suy luận `29.159s` (8 ca), Peak `1,445.20 MiB`* |
| **Kết hợp (`hybrid`)** | **100.0%** | **0** | **17.501** (`7.480`) | **17.409** (`7.063`) | **19.866** | **17.022** | **17.127** | **9.110** | Cha: `0.908s` (4 ca Telea), Peak `379.21 MiB` · Con LaMa: nạp `0.741s`, suy luận `12.820s` (4 ca LaMa), Peak `1,439.77 MiB` |

### 2.2 Chi tiết theo từng ca che giả (8 ca)

| Ca che giả (`region_id`) | Loại | Lựa chọn kết hợp | Mask / Giao chung (px) | Refl (lấp% / MAE chung / biên) | Telea (MAE chung / toàn mask / biên) | Hybrid (MAE chung / toàn mask / biên / thời gian) |
|---|---|---|---:|---|---|---|
| `front_torso_belt` | `textured` | `lama` | 799 / 775 | 97.0% / 27.576 / 18.232 | 23.774 / 24.555 / 10.612 | **21.114 / 22.259 / 8.562** / `3.434s` |
| `front_torso_right_arm` | `textured` | `lama` | 583 / 576 | 98.8% / 39.655 / 25.870 | 29.561 / 29.785 / 18.796 | **24.318 / 24.393 / 15.171** / `3.222s` |
| `front_belt_torso` | `textured` | `telea` | 1.002 / 689 | 68.8% / 30.906 / 26.481 | **22.283 / 21.872 / 12.911** | **22.283 / 21.872 / 12.911** / `0.219s` |
| `front_belt_hem` | `textured` | `telea` | 1.420 / 753 | 53.0% / 32.269 / 24.341 | **24.106 / 23.662 / 11.177** | **24.106 / 23.662 / 11.177** / `0.225s` |
| `front_left_thigh_hem` | `flat` | `lama` | 2.324 / 1.615 | 69.5% / 26.241 / 12.789 | 16.242 / 17.686 / 4.860 | **11.813 / 12.204 / 4.430** / `3.156s` |
| `front_right_thigh_shin` | `flat` | `telea` | 388 / 371 | 95.6% / 6.801 / 4.121 | **3.925 / 3.953 / 2.199** | **3.925 / 3.953 / 2.199** / `0.217s` |
| `crossed_rear_hem_bag` | `flat` | `lama` | 430 / 419 | 97.4% / 30.321 / 18.167 | 9.025 / 9.387 / 4.090 | **6.820 / 6.938 / 3.833** / `3.009s` |
| `crossed_rear_hem_hem` | `textured` | `telea` | 534 / 511 | 95.7% / 30.938 / 19.845 | **19.401 / 19.679 / 13.903** | **19.401 / 19.679 / 13.903** / `0.247s` |

---

## 3. Triển khai 3 nhánh thật trên lớp M1 và kiểm chứng 190 khung Godot

Cả 3 nhánh (`reflection`, `telea`, `hybrid`) dùng chung đúng bộ `layers/`, `masks/`, `reassembled.png`, phần dư `residual.png`, `metadata.json` (tâm xoay, z-order) từ `runs/m1/20261229-175700-78967`, giữ `confidence = "low"`, `anatomy_verified = false`, chỉ ghi RGB vào vùng mask cho phép và giữ nguyên alpha của mask.

### 3.1 Phân bổ pixel, thời gian và RAM trên lớp thật

| Nhánh thật | `front` (`15.485 px`) phân bổ theo phương pháp | `crossed` (`1.236 px`) phân bổ theo phương pháp | Thời gian dựng & tách tiến trình | RAM đỉnh (Cha / Con LaMa) | Vùng không áp dụng được trên lớp thật |
|---|---|---|---|---|---|
| **`reflection`** | Refl `15.485` | Refl `1.236` | Tổng `0.965s` (copy `0.035s`) | `449.13 MiB` / `0 MiB` | `front/belt` (`0` mask px); trên `crossed` chỉ có `rear_hem` là donor |
| **`telea`** | Telea `15.485` | Telea `1.236` | Tổng `4.698s` (Telea `3.511s` front + `0.196s` crossed) | `454.85 MiB` / `0 MiB` | Như trên |
| **`hybrid`** | **LaMa `8.458`** (`torso` 2.217, `left_thigh<-hem` 3.072, `right_thigh<-hem` 3.169) · **Telea `2.068`** (`left/right_thigh<-shin` 759, `left/right_shin<-thigh` 790, `neck` dải hẹp 519) · **Refl `4.959`** (9 lớp chưa có bằng chứng) | **LaMa `500`** (`rear_hem<-bag`) · **Telea `586`** (`rear_hem<-hem`) · **Refl `150`** (`rear_hem<-right_thigh`) | Tổng `22.882s` — Cha Telea `1.287s`; Con LaMa nạp 1 lần **`0.794s`**, suy luận **`12.787s`** (`9.846s` front 3 lớp + `2.941s` crossed 1 lớp), `fallback = false` | `467.35 MiB` / **`1,440.37 MiB`** (`rss_before 206.08` → `after_load 883.92 MiB`) | **`front/belt`** không có mặt nạ phục dựng trong mốc M1 (không phải donor trong `families('front')`); `crossed` chỉ kiểm thử `rear_hem` |

### 3.2 Kết quả kiểm tra Godot 4.7.2 không giao diện (`190 khung` mỗi nhánh)

| Nhánh | Log Godot (`M1_CHECK_OK 190`) | Tư thế gốc khớp từng pixel | Vi phạm lớp trên / vũ khí (`above`) | Thay đổi ngoài vùng lộ phục dựng | Lỗ hở phát sinh thêm | Hở gần biên `front` (4 tư thế) | Hở gần biên `crossed` (4 tư thế) | Số pixel đổi màu trên khung động so với `reflection` (`front` / `crossed`) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| **`reflection`** | **ĐẠT (`190`)** | Khớp 100% | 0 | 0 | 0 | **42.470 → 17.321** | **1.462 → 789** | 0 / 0 |
| **`telea`** | **ĐẠT (`190`)** | Khớp 100% | 0 | 0 | 0 | **42.470 → 17.321** | **1.462 → 789** | 32.535 / 727 |
| **`hybrid`** | **ĐẠT (`190`)** | Khớp 100% | 0 | 0 | 0 | **42.470 → 17.321** | **1.462 → 789** | 21.491 / 509 |

*Khẳng định quan trọng:* Do giữ nguyên mặt nạ và alpha phục dựng chung, **số pixel hở gần biên giữ nguyên đúng `17.321` (`front`) và `789` (`crossed`) ở cả 3 nhánh** — M1-02 chỉ thay đổi chất lượng màu và vết nối bên trong vùng phục dựng, không tuyên bố giảm số lượng lỗ hở từ việc giảm MAE.

### 3.3 Đánh giá trực quan từ ảnh cận cảnh nền sáng và tối & lỗi còn lại

Quan sát trực tiếp trên [`motion_closeup_light.png`](../../runs/m1-02/20261229-223500/motion_closeup_light.png) và [`motion_closeup_dark.png`](../../runs/m1-02/20261229-223500/motion_closeup_dark.png):
- **Các điểm cải thiện rõ rệt của `hybrid`:**
  1. `front / hem (+9 px)` (lộ đùi trái/phải, LaMa): màu quần nâu tối đều mượt, xóa hẳn vệt phản chiếu sáng/lệch tông dưới mép tà.
  2. `front / left_shin (+9 px)` (khớp gối đùi–cẳng chân, Telea): xóa sạch đường cắt ngang sáng màu mà phản chiếu gốc tạo ra ở khớp gối.
  3. `front / belt (+6°)` (lộ thân áo dưới đai, LaMa): mảng vải xanh đậm phía trên đai liền mạch hơn, không bị nhân đôi viền.
  4. `crossed / rear_hem (-9 px & +6°)` (biên sát túi = LaMa, biên sát tà trước = Telea): nếp áo đỏ sẫm tiếp nối tự nhiên hơn, bỏ vệt răng cưa nhân đôi của phản chiếu.
- **Lỗi và hạn chế thực tế còn lại cần ghi nhận cho bước sau:**
  1. **Dải nâu tối lộ ra ở `front / left_upper_arm (+9 px)` (lỗi màu trên lớp thật):** Mép ngoài cùng của `torso` sát vai có dải viền/bóng nâu rất tối. Phản chiếu gốc dùng `erode(5×5)` bỏ qua 2 px viền ngoài nên lấy màu vải xanh lam bên trong; ngược lại, cả **Telea lẫn LaMa** đều ngoại suy trực tiếp từ dải viền nâu tối sát mép, tạo thành một vệt dọc sẫm màu phía sau cánh tay sáng. (Khắc phục khả dĩ ở mốc sau: xói nhẹ 1–2 px viền biên màu tối trước khi đưa vào Telea/LaMa cho các bộ phận có đường viền đậm — chưa tự ý áp dụng trong M1-02.)
  2. **Viền trắng mảnh trên nền tối** tại mép lớp chuyển động (`hem`, `left_shin`): xuất hiện giống hệt nhau ở cả 3 phương án vì đến từ pixel bán trong suốt ở biên lớp gốc, không do thuật toán phục dựng.
  3. **Phạm vi bằng chứng:** `4.959 px` trên `front` và `150 px` trên `crossed` giữ phản chiếu vì chưa có kiểm chứng che giả ở M1-01; chi phí LaMa toàn canvas hiện ~`3.0–3.5s/lớp` + `~1.44 GiB RAM`.

---

## 4. Kiểm thử, lệnh tái lập và danh sách tệp thay đổi

### 4.1 Kết quả kiểm thử
- `tests/test_m1_integration.py`: **6/6 tests OK (`19.515s`)** ([`test_m1_integration.log`](../../runs/m1-02/20261229-223500/test_m1_integration.log)) — gồm hồi quy `m1.reconstruct` khớp từng byte với mốc M1 gốc, định tuyến thuần cấu trúc, ưu tiên vùng chồng lấn không trộn hai lần, công thức khử trùng lặp 7.063 vị trí, chống rò màu từ bộ phận che `bag`, và dự phòng LaMa lỗi/sai SHA-256 chuyển về Telea.
- Toàn bộ bộ kiểm thử dự án (`$env:ANALYSIS_DIR='runs/auto/benchmark/geometry-e4597eea'`): **62/62 tests OK (`33.556s`)** ([`unittest_all.log`](../../runs/m1-02/20261229-223500/unittest_all.log)).
- Toàn vẹn tệp nền (đối chiếu với `inventory_before.json`, trừ `ANTIGRAVITY_TASK.md` do Codex sửa): **`0` sai khác**.

### 4.2 Lệnh tái lập (PowerShell tại thư mục gốc)
```powershell
# 1. Dựng 3 nhánh thật + benchmark 8 ca che giả (chạy CPU ngoại tuyến; bỏ --skip-godot để chạy kèm Godot)
& .\.venv\Scripts\python.exe -X utf8 -m scripts.m1 --m1-02 --skip-godot --out runs/m1-02/20261229-223500

# 2. Chạy Godot 4.7.2 không giao diện 190 khung cho từng nhánh
$godot = 'D:\Godot_v4.7.2-stable_win64_console.exe'
foreach ($m in @('reflection','telea','hybrid')) {
  $b = (Resolve-Path "runs/m1-02/20261229-223500/branches/$m").Path
  & $godot --path godot --log-file "$b\viewer.log" --headless res://m1.tscn -- ($b.Replace('\','/')) --check 2>&1 | Tee-Object -FilePath "$b\check.log"
}

# 3. Kiểm tra 190 khung, tính lại số hở và xuất ảnh cận cảnh sáng/tối
& .\.venv\Scripts\python.exe -X utf8 -m scripts.m1 --m1-02 --verify-godot-only --out runs/m1-02/20261229-223500

# 4. Chạy toàn bộ bộ kiểm thử dự án (62 tests)
$env:ANALYSIS_DIR='runs/auto/benchmark/geometry-e4597eea'
& .\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests
```

### 4.3 Danh sách tệp thay đổi & liên kết bằng chứng (đúng phạm vi M1-02)
1. [`scripts/m1.py`](../../scripts/m1.py) (chỉnh sửa tối thiểu thêm tùy chọn `--m1-02`, giữ nguyên hành vi mặc định cũ)
2. [`scripts/m1_recovery.py`](../../scripts/m1_recovery.py) (tạo mới mô-đun định tuyến vùng, dự phòng LaMa, benchmark 7.063 vị trí và kiểm tra Godot)
3. [`tests/test_m1_integration.py`](../../tests/test_m1_integration.py) (tạo mới 6 kiểm thử hồi quy & tích hợp)
4. [`docs/reports/M1_02_RESULT.md`](M1_02_RESULT.md) (tạo mới báo cáo này)
5. `runs/m1-02/20261229-223500/` (tạo mới: [`m1_02_summary.json`](../../runs/m1-02/20261229-223500/m1_02_summary.json), [`synthetic_hybrid_results.json`](../../runs/m1-02/20261229-223500/synthetic_benchmark/synthetic_hybrid_results.json), [`motion_closeup_light.png`](../../runs/m1-02/20261229-223500/motion_closeup_light.png), [`motion_closeup_dark.png`](../../runs/m1-02/20261229-223500/motion_closeup_dark.png), [`m1_02_build.log`](../../runs/m1-02/20261229-223500/m1_02_build.log), [`m1_02_godot_verify.log`](../../runs/m1-02/20261229-223500/m1_02_godot_verify.log), [`test_m1_integration.log`](../../runs/m1-02/20261229-223500/test_m1_integration.log), [`unittest_all.log`](../../runs/m1-02/20261229-223500/unittest_all.log), và 3 nhánh `branches/{reflection,telea,hybrid}/` kèm `check.log`, `recovery_manifest.json`, `checks/*.png`).

**Dừng tại đây chờ Codex nghiệm thu M1-02; chưa đổi mặc định phản chiếu, chưa dựng rig và chưa mở M1-03.**
