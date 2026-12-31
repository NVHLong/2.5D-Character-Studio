# MV-01 · Chuẩn hóa và căn chỉnh bốn góc cùng A-pose

**Trạng thái:** `CHỜ DUYỆT`

## 1. Tóm tắt bàn giao và phạm vi

Đã triển khai công cụ Python ngoại tuyến chạy hoàn toàn trên CPU với thư viện sẵn có trong `.venv` (`numpy`, `opencv-python`, `Pillow`) để kiểm tra tính toàn vẹn, tạo mask đo hình riêng, căn chỉnh đồng nhất 5 góc nhìn (`apose`, `front`, `back`, `left_side`, `right_side`) lên canvas chung, đo sai lệch trước/sau tại các mốc giải phẫu độc lập và đối chiếu riêng với `fixtures/front.png`.

**Tệp đã thêm mới / cập nhật (đúng phạm vi MV-01):**
- `processing/multiview_align.py` — thư viện xử lý lõi (kiểm tra nguồn & SHA-256 & bảng 2×2, tạo mask đo loại dấu mờ/nhiễu ngoài biên, đo mốc neo và trục thân ổn định, tính canvas chung & phép biến đổi đồng nhất thuận/nghịch, nội suy một lần từ nguồn, đo mốc độc lập & so sánh `fixtures/front.png`, xuất bảng đối chiếu và ảnh chồng bán trong suốt).
- `scripts/mv01_normalize.py` — giao diện dòng lệnh CLI ngoại tuyến, từ chối ghi đè thư mục đích đã tồn tại và hỗ trợ `--landmarks-config` tùy chọn cho mốc đánh dấu thủ công.
- `tests/test_mv01.py` — 7 nhóm kiểm thử đơn vị và ca biên MV-01.
- `docs/reports/MV_01_RESULT.md` — báo cáo kết quả này.
- Toàn bộ sản phẩm, ảnh chuẩn hóa, mask đo, ảnh minh họa, manifest và log lưu riêng trong `runs/mv-01/20261230-mv01-final/`.

**Tuân thủ ràng buộc không xâm phạm:** Không sửa `godot/studio/`, dữ liệu chuẩn M1/M1-04/M1-05, bộ bốn góc nguồn `runs/front-flow-review-f3ac1f/`, `fixtures/front.png` hay dự án người dùng; không gọi dịch vụ ngoài/AI, không cài thêm thư viện, không tách bộ phận/hợp nhất góc/gắn xương/suy luận độ sâu, không `git commit`/`reset`.

---

## 2. Lệnh tái lập

```powershell
# 1. Chạy MV-01 hai lượt mới độc lập (PowerShell 5.1)
.\.venv\Scripts\python.exe scripts\mv01_normalize.py --out-dir runs\mv-01\20261230-mv01-final\run_1
.\.venv\Scripts\python.exe scripts\mv01_normalize.py --out-dir runs\mv-01\20261230-mv01-final\run_2

# 2. Kiểm tra từ chối ghi đè thư mục đích đã có dữ liệu (phải thoát mã lỗi 1 với FileExistsError)
.\.venv\Scripts\python.exe scripts\mv01_normalize.py --out-dir runs\mv-01\20261230-mv01-final\run_1

# 3. Kiểm tra toàn bộ bộ kiểm thử Python (82 ca cũ + 7 ca MV-01 mới)
$env:ANALYSIS_DIR='runs/auto/benchmark/geometry-e4597eea'
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

*(Tùy chọn: có thể truyền `--landmarks-config <duong_dan_json>` để cung cấp mốc đánh dấu thủ công; công cụ sẽ ghi trạng thái `manual_annotated` và sao lưu cấu hình vào `landmarks_config_used.json` trong thư mục xuất.)*

---

## 3. Kiểm tra đầu vào, toàn vẹn SHA-256 và hướng nhìn

- **Đối chiếu 4 ô với bảng nguồn 2×2** (`runs/front-flow-review-f3ac1f/front_turnaround_4views.png`, `2688×1512`, SHA-256 `5e6466883bda...`): cả 4 ô (`front`, `back`, `left_side`, `right_side`, mỗi ô `1344×756`) khớp **0 pixel sai khác** theo đúng thứ tự trên-trái, trên-phải, dưới-trái, dưới-phải và khớp `file_sha256` trong `four_views.json` (`schema_version = studio-four-views.v1`, `left_right_convention = character_body_visible_side`).
- **Kiểm tra hướng nhìn (không lật ảnh):**
  - `left_side` (nhìn phía thân trái nhân vật): mũi giày và đường ngực quay về **trái khung hình (`viewer_left`)** (`toe_asym = -55,0 px`, `chest_asym = -6,5 px`, `combined = -38,02 px`, `consistent = True`, `flipped = False`).
  - `right_side` (nhìn phía thân phải nhân vật, lộ đúng túi da hông phải): mũi giày và đường ngực quay về **phải khung hình (`viewer_right`)** (`toe_asym = +56,0 px`, `chest_asym = +7,5 px`, `combined = +39,02 px`, `consistent = True`, `flipped = False`).
- **Mã băm SHA-256 nguồn trước và sau khi chạy:** Khớp 100% trên cả 8 tệp đầu vào (`all_sources_unchanged = true`, xem mục `source_integrity` trong [mv01_manifest.json](../../runs/mv-01/20261230-mv01-final/run_1/mv01_manifest.json)).

| Góc nhìn | Nguồn (chỉ đọc) | Kích thước | SHA-256 nguồn (12 ký tự đầu) | Thành phần nhiễu loại khỏi mask | Dấu mờ yếu vùng nền (px) |
|---|---|---:|---|---:|---:|
| `apose` | `front_apose.png` | `2688×1512` | `56b0f588c2fd` | 74 thành phần (93 px) | 50.256 |
| `front` | `images/slot_front.png` | `1344×756` | `9d8608ca9c82` | 9 thành phần (10 px) | 19.001 |
| `back` | `images/slot_back.png` | `1344×756` | `3b2eb22aeacd` | 11 thành phần (12 px) | 18.040 |
| `left_side` | `images/slot_left_side.png` | `1344×756` | `164f4d6c5a30` | 8 thành phần (8 px) | 8.479 |
| `right_side` | `images/slot_right_side.png` | `1344×756` | `2f3d875949ea` | 33 thành phần (54 px) | 9.539 |
| `ref_front` *(đối chiếu riêng)* | `fixtures/front.png` | `349×887` | `6bac7d0ed2de` | 0 | 0 |

*(Ghi chú: cả `front_apose.png` và `slot_right_side.png` đều chứa dấu sao mờ Gemini ở góc dưới phải; thuật toán flood-fill từ biên + lọc thành phần liên thông theo khoảng cách và tương phản đã loại sạch dấu mờ khỏi mask đo mà không làm mòn sợi tóc mảnh, đầu ngón tay, mũi/gót ủng hay chóp tà áo, đồng thời giữ nguyên khe hở tự nhiên dưới tay và giữa hai chân.)*

---

## 4. Canvas chung, phép biến đổi đồng nhất và quy ước tọa độ

- **Canvas chung:** `960 × 1600 px` (lề rộng thoải mái cho A-pose mở tay: trái `139,5 px`, phải `136,5 px`, trên `106,0 px`, dưới `106,0 px`).
- **Mốc căn chỉnh (neo):**
  - `crown_top_y → 106,0` (đỉnh tóc cao nhất)
  - `foot_bottom_y → 1493,0` (đường đế giày thấp nhất; chiều cao chuẩn `target_span_y = 1387,0 px`, giữ đúng `1,0000×` của A-pose)
  - `torso_axis_x → 480,0` (tính từ trung bình trung vị dải đầu/cổ `6%–14%` và dải thân giữa `28%–45%` chọn đoạn liên thông trung tâm — hoàn toàn không dùng trung điểm hai bàn tay)
- **Quy ước tọa độ pixel:** `pixel_center_integer_index` theo đúng chuẩn `cv2.warpAffine`: pixel `(x, y)` là tâm cột `x`, hàng `y`; gốc `(0, 0)` ở tâm pixel góc trên trái; `+x` sang phải, `+y` xuống dưới.
  - Phép biến đổi thuận: `x_dst = s * x_src + tx`, `y_dst = s * y_src + ty`
  - Phép biến đổi nghịch: `x_src = (x_dst - tx) / s`, `y_src = (y_dst - ty) / s`
- **Chính sách nội suy:** Nội suy **một lần trực tiếp từ ảnh nguồn** (`INTER_LANCZOS4` cho RGB, `INTER_NEAREST` cho mask nhị phân); chỉ tịnh tiến và co giãn đồng nhất 2 trục (`scale_x == scale_y`, `rotation_deg = 0,0`, `flipped = False`), không ép khớp tư thế.

| Góc nhìn | Bbox nguồn `[x, y, w, h]` | `torso_axis_x` nguồn | Hệ số `scale` | Cảnh báo phóng lớn | `tx`, `ty` | Bbox sau căn `[x0, y0, x1, y1]` | Sai số khứ hồi | Chạm biên (`clip`) |
|---|---|---:|---:|---|---|---|---:|---|
| `apose` | `[1002, 73, 684, 1388]` | `1342,50` | **`1,0000×`** | Không (giữ gốc 1:1) | `-862,50`, `+33,00` | `[139, 106, 822, 1493]` | `0,00e+00 px` | 0 px (Không cắt) |
| `front` | `[523, 43, 293, 691]` | `670,75` | `2,0101×` | **Có (phóng lớn ~2,01×)** | `-868,30`, `+19,56` | `[182, 105, 770, 1494]` | `0,00e+00 px` | 0 px (Không cắt) |
| `back` | `[526, 42, 293, 692]` | `671,75` | `2,0072×` | **Có (phóng lớn ~2,01×)** | `-868,36`, `+21,70` | `[187, 105, 774, 1494]` | `0,00e+00 px` | 0 px (Không cắt) |
| `left_side` | `[617, 37, 128, 697]` | `676,75` | `1,9928×` | **Có (phóng lớn ~1,99×)** | `-868,64`, `+32,27` | `[360, 106, 615, 1493]` | `0,00e+00 px` | 0 px (Không cắt) |
| `right_side` | `[599, 37, 129, 697]` | `666,25` | `1,9928×` | **Có (phóng lớn ~1,99×)** | `-847,71`, `+32,27` | `[345, 106, 602, 1493]` | `0,00e+00 px` | 0 px (Không cắt) |

---

## 5. Sai lệch trước / sau ở mốc độc lập với mốc căn chỉnh

Trước khi xem mốc độc lập, kiểm tra nhanh mốc neo cho thấy độ trải giữa 5 góc đã giảm từ:
- `crown_top_y`: `36,0 px → 0,0 px` (`0,00%`)
- `foot_bottom_y`: `727,0 px → 0,0 px` (`0,00%`)
- `span_y`: `697,0 px → 0,0 px` (`0,00%`)
- `torso_axis_x`: `676,25 px → 0,0 px` (`0,00%`)

### Bảng mốc độc lập trên 5 góc (chiều cao chuẩn `1387,0 px`)

Chú giải phân loại: **`đo`** (`measured`, đo trực tiếp từ ranh giới màu/đường bao), **`ước lượng`** (`estimated`, suy ra từ hình học đường bao do không có biên màu rõ), **`bị che`** (`not_measurable_occluded`, ghi nhận chưa đo được).

| Mốc độc lập | Độ trải trước căn (raw px) | Độ trải sau căn trên canvas chung (`px` / `%` chiều cao) | A-pose − Front Flow (`px` / `%`) | Front − Back (`px` / `%`) | Nghiêng trái − phải (`px` / `%`) | Tỷ lệ `%` chiều cao & trạng thái từng góc |
|---|---:|---:|---:|---:|---:|---|
| **Cổ áo** (`neck_collar_y`) | `156,0 px` | `18,26 px` (`1,32%`) | `+8,34 px` (`0,60%`) | `+9,93 px` (`0,72%`) | `0,00 px` (`0,00%`) | apose `16,08%` (đo) · front `15,48%` (đo) · back `14,76%` (đo) · left `14,80%` (đo) · right `14,80%` (đo) |
| **Vai** (`shoulder_y`) | `173,0 px` | Tất cả: `27,79 px` (`2,00%`)<br>Chỉ mốc đo: `15,83 px` (`1,14%`) | `+15,83 px` (`1,14%`) | `-1,67 px` (`0,12%`) | `0,00 px` (`0,00%`) | apose `17,81%` (đo) · front `16,67%` (đo) · back `16,79%` (đo) · left `15,81%` (ước lượng) · right `15,81%` (ước lượng) |
| **Thắt lưng** (`belt_waist_y`) | `316,0 px` | `57,46 px` (`4,14%`) | `+34,47 px` (`2,49%`) | `-3,29 px` (`0,24%`) | `-5,98 px` (`0,43%`) | apose `38,57%` (đo) · front `36,09%` (đo) · back `36,32%` (đo) · left `39,80%` (đo) · right `40,23%` (đo) |
| **Hông / đáy quần** (`hip_crotch_y`) | `448,0 px` | `36,17 px` (`2,61%`) | `+36,17 px` (`2,61%`) | *bị che* | *bị che* | apose `57,39%` (đo) · front `54,78%` (đo) · back/left/right: **chưa đo được (bị che)** |
| **Mép tà áo** (`skirt_hem_y`) | `478,0 px` | `54,80 px` (`3,95%`) | `+33,97 px` (`2,45%`) | `+5,17 px` (`0,37%`) | `-5,98 px` (`0,43%`) | apose `59,99%` (đo) · front `57,54%` (đo) · back `57,16%` (đo) · left `56,03%` (đo) · right `56,47%` (đo) |
| **Gối** (`knee_y`) | `529,0 px` | `14,13 px` (`1,02%`) *(chỉ ước lượng)* | `+14,13 px` (`1,02%`) | `-4,63 px` (`0,33%`) | *bị che* | apose `70,58%` (ước lượng) · front `69,57%` (ước lượng) · back `69,90%` (ước lượng) · left/right: **chưa đo được (bị che)** |
| **Cổ ủng** (`boot_cuff_y`) | `609,0 px` | `5,98 px` (`0,43%`) | `-5,83 px` (`0,42%`) | `+1,67 px` (`0,12%`) | `+1,22 px` (`0,09%`) | apose `82,91%` (đo) · front `83,33%` (đo) · back `83,21%` (đo) · left `82,99%` (đo) · right `82,90%` (đo) |

**Nhận xét chính từ số đo độc lập:**
1. Phép chuẩn hóa đã loại bỏ hoàn toàn chênh lệch tỷ lệ độ phân giải (`2688×1512` vs `1344×756`) và độ dịch khung ban đầu (`156–609 px` giảm còn `6–57 px`), **không làm méo tỷ lệ gốc của từng ảnh**.
2. Các cặp đối xứng trong bảng 2×2 khớp rất sát nhau: `front` vs `back` chỉ lệch `0,12%–0,72%`; `left_side` vs `right_side` chỉ lệch `0,00%–0,43%`.
3. Phần sai lệch còn lại sau căn chỉnh là **khác biệt giải phẫu/tỷ lệ thực sự do mô hình sinh ảnh tạo ra**:
   - Thân trên và tà áo của `apose` hạ thấp hơn `front` khoảng **`+2,45% – +2,61%` chiều cao** (`~34–36 px` tại thắt lưng, hông và mép tà), nhưng cổ ủng hội tụ rất sát (`-5,83 px` / `0,42%`).
   - Thắt lưng trên hai góc nghiêng (`left_side`, `right_side`: `39,8%–40,2%`) nằm thấp hơn `front`/`back` (`36,1%–36,3%`) khoảng `3,7%–4,1%`, gần với vị trí đai của `apose` (`38,6%`).

---

## 6. Đánh giá so với `fixtures/front.png` (chuẩn nhận dạng & tỷ lệ gốc M1)

`fixtures/front.png` (`349×887`, SHA-256 `6bac7d0ed2de...`) được giữ riêng làm chuẩn đối chiếu, **không thay thế** ô chính diện Flow trong bộ 5 góc.

| Tiêu chí / Mốc đo | `fixtures/front.png` (Gốc M1) | `Flow front` (Ô 2×2) | `Flow A-pose` (Ứng viên MV-02) |
|---|---:|---:|---:|
| Cổ áo (`measured`) | `14,98%` | `15,48%` (`+0,50%` / `+7,0 px`) | `16,08%` (`+1,10%` / `+15,3 px`) |
| Vai (`measured`) | `16,12%` | `16,67%` (`+0,55%` / `+7,6 px`) | `17,81%` (`+1,69%` / `+23,5 px`) |
| Thắt lưng (`measured`) | `35,15%` | `36,09%` (`+0,93%` / `+13,0 px`) | `38,57%` (`+3,42%` / `+47,4 px`) |
| Hông / đáy quần (`measured`) | `53,68%` | `54,78%` (`+1,10%` / `+15,3 px`) | `57,39%` (`+3,71%` / `+51,5 px`) |
| Mép tà áo (`measured`) | `56,22%` | `57,54%` (`+1,32%` / `+18,3 px`) | `59,99%` (`+3,77%` / `+52,3 px`) |
| Gối (`estimated`) | `68,40%` | `69,57%` (`+1,16%` / `+16,2 px`) | `70,58%` (`+2,18%` / `+30,3 px`) |
| Cổ ủng (`measured`) | `82,74%` | `83,33%` (`+0,59%` / `+8,2 px`) | `82,91%` (`+0,17%` / `+2,4 px`) |
| Tỷ lệ rộng/cao toàn thân | `41,24%` | `42,46%` | `49,32%` *(hai tay mở rộng)* |
| Bề rộng đầu / chiều cao | `13,32%` | `14,06%` | `14,64%` *(đầu hơi lớn hơn gốc)* |
| Độ dày thắt lưng / chiều cao | `6,35%` | `7,97%` *(đai đôi dày hơn)* | `6,27%` *(rất sát gốc)* |
| Màu áo xanh ngọc (trung vị RGB) | `[78, 113, 118]` | `[78, 111, 115]` | `[78, 111, 116]` |
| Tỷ lệ phủ hoa văn vàng vùng thân áo | `4,32%` | `2,40%` *(đơn giản hơn gốc)* | `5,48%` *(đậm và rõ hơn gốc)* |

**Tổng hợp khác biệt nhận dạng, tư thế, đai, hoa văn và tỷ lệ:**
- **Tư thế & thế đứng:** `Flow front` rất sát tư thế `fixtures/front.png` (hai tay buông gần hông, chân mở vừa). `Flow A-pose` mở hai tay rộng và tách sạch khỏi thân/tà áo (rất thuận lợi cho tách lớp cánh tay), nhưng **thế đứng hai chân lại hẹp/thẳng hơn** đáng kể so với cả `fixtures/front.png` và `Flow front` (thấy rất rõ trên ảnh chồng tách màu đỏ/xanh lơ).
- **Thắt lưng, khóa & túi hông:** Cả ba giữ đúng đai da nâu đôi có khóa chữ nhật ở giữa và túi da nhỏ bên hông phải (bên trái ảnh nhìn vào). Tuy nhiên `Flow front` có đai dày hơn (`7,97%` vs `6,35%` gốc), còn `Flow A-pose` giữ độ dày đai sát gốc (`6,27%`) nhưng đặt thấp hơn `+3,42%`.
- **Hoa văn & bảng màu:** Tông màu xanh ngọc gần như trùng khớp tuyệt đối (`RGB [78, 111..113, 115..118]`). Hoa văn thêu vàng trên `Flow front` giản lược hơn gốc (`2,40%` vs `4,32%`), trong khi `Flow A-pose` sắc nét và dày hoa văn hơn (`5,48%`), vạt tà giữa dài hơn (`60,0%` vs `56,2%` gốc).
- **Tỷ lệ:** `Flow front` bám cực sát tỷ lệ dọc của `fixtures/front.png` (lệch chỉ `0,50%–1,32%`). `Flow A-pose` có đầu hơi lớn hơn (`14,64%` vs `13,32%`) và thân trên/tà dài xuống thêm `3,4%–3,8%` so với `fixtures/front.png`, bù lại phần cẳng chân từ gối tới ủng hơi ngắn hơn nhẹ nên đường cổ ủng trùng gần tuyệt đối (`82,91%` vs `82,74%`).

---

## 7. Kết quả kiểm thử và tính tái lập

- **Kiểm tra nhất quán 2 lượt mới (`run_1` vs `run_2`):** Toàn bộ **19/19 tệp** (5 ảnh chuẩn hóa, 5 mask căn chỉnh, 5 mask nguồn, 3 ảnh minh họa, `mv01_manifest.json`) khớp **từng byte SHA-256** và khớp 100% số đo giữa hai lượt chạy mới độc lập ([determinism_check.log](../../runs/mv-01/20261230-mv01-final/logs/determinism_check.log)).
- **Kiểm tra từ chối ghi đè CLI:** Chạy lại vào `run_1` bị từ chối với `FileExistsError` và mã thoát `1` ([refuse_overwrite.log](../../runs/mv-01/20261230-mv01-final/logs/refuse_overwrite.log)).
- **Bộ `unittest` toàn dự án với `ANALYSIS_DIR=runs/auto/benchmark/geometry-e4597eea`:** **89/89 ca ĐẠT** trong `96,909s` (82 ca nền cũ + 7 ca MV-01 mới trong `tests/test_mv01.py`, gồm: ảnh trống, loại dấu mờ/nhiễu biên mà vẫn giữ khe tự nhiên giữa chân và vòng tay–thân kín, trục thân không bị lệch khi tay bất đối xứng, thiếu tệp, đổi nhầm ô `left_side`/`right_side` bị chặn bởi cả đối chiếu bảng 2×2 lẫn kiểm tra hướng nhìn, đường dẫn có khoảng trắng, từ chối ghi đè, khứ hồi tọa độ `< 1e-9 px`, mốc thủ công `--landmarks-config`, tái lập 2 lượt mới và kiểm tra bộ ảnh Google Flow thật). Xem log đầy đủ: [unittest.log](../../runs/mv-01/20261230-mv01-final/logs/unittest.log).

---

## 8. Bằng chứng và sản phẩm trong `runs/mv-01/20261230-mv01-final/`

- **Manifest đầy đủ (nguồn, SHA-256, kích thước, phép biến đổi thuận/nghịch, mốc, sai lệch, cảnh báo):**
  - [mv01_manifest.json](../../runs/mv-01/20261230-mv01-final/run_1/mv01_manifest.json)
- **Ảnh minh họa đối chiếu:**
  - Bảng đối chiếu 5 góc cùng tỷ lệ có đường chuẩn & trục thân: [comparison_sheet_5views.png](../../runs/mv-01/20261230-mv01-final/run_1/visuals/comparison_sheet_5views.png)
  - Ảnh chồng bán trong suốt + tách màu `Flow front` vs `A-pose`: [overlay_front_vs_apose.png](../../runs/mv-01/20261230-mv01-final/run_1/visuals/overlay_front_vs_apose.png)
  - Bảng so sánh 3 chiều với `fixtures/front.png`: [compare_vs_ref_front.png](../../runs/mv-01/20261230-mv01-final/run_1/visuals/compare_vs_ref_front.png)
- **5 ảnh chuẩn hóa (`960×1600`, nội suy một lần):**
  - [apose.png](../../runs/mv-01/20261230-mv01-final/run_1/normalized/apose.png), [front.png](../../runs/mv-01/20261230-mv01-final/run_1/normalized/front.png), [back.png](../../runs/mv-01/20261230-mv01-final/run_1/normalized/back.png), [left_side.png](../../runs/mv-01/20261230-mv01-final/run_1/normalized/left_side.png), [right_side.png](../../runs/mv-01/20261230-mv01-final/run_1/normalized/right_side.png)
- **5 mask đo đã căn chỉnh & 5 mask nguồn:**
  - `runs/mv-01/20261230-mv01-final/run_1/masks/{apose,front,back,left_side,right_side}_mask.png`
  - `runs/mv-01/20261230-mv01-final/run_1/masks_source/{apose,front,back,left_side,right_side}_src_mask.png`
- **Log xác nhận:**
  - [run_1.log](../../runs/mv-01/20261230-mv01-final/logs/run_1.log), [run_2.log](../../runs/mv-01/20261230-mv01-final/logs/run_2.log), [determinism_check.log](../../runs/mv-01/20261230-mv01-final/logs/determinism_check.log), [refuse_overwrite.log](../../runs/mv-01/20261230-mv01-final/logs/refuse_overwrite.log), [unittest.log](../../runs/mv-01/20261230-mv01-final/logs/unittest.log)

---

## 9. Giới hạn hiện tại

1. **Phóng lớn 4 góc turnaround (~2×):** Vì ưu tiên giữ nguyên chi tiết gốc `1,00×` của A-pose (`2688×1512`), 4 ô turnaround (`1344×756`) được phóng lớn đồng nhất `1,99×–2,01×` (đã gắn cờ `upscaled: true` và cảnh báo rõ); độ sắc nét chi tiết thực của 4 góc này không thể tăng thêm qua nội suy.
2. **Mốc bị che và mốc ước lượng:** Trên quần bó tối màu không có ranh giới màu khớp gối, vị trí `knee_y` chỉ là **ước lượng đường bao** (`estimated`) trên các góc trước/sau và **bị che** (`not_measurable_occluded`) trên hai góc nghiêng; `hip_crotch_y` bị che trên `back` (do tà sau phủ xuống), `left_side` và `right_side` (hai chân chồng nhau); `shoulder_y` trên hai góc nghiêng chỉ ở mức `estimated`. Nếu cần độ chính xác giải phẫu cấp khớp xương cho các bước sau, nên bổ sung mốc thủ công qua `--landmarks-config`.
3. **Không căn chỉnh phi tuyến giữa các góc:** Do chỉ dùng tịnh tiến + co giãn đồng nhất, chênh lệch tỷ lệ nội tại của mô hình sinh ảnh (đai/tà `apose` thấp hơn `front` ~2,5%, đai góc nghiêng thấp hơn `front`/`back` ~3,7–4,1%, chân `apose` khép hơn `front`) được **giữ nguyên và báo cáo minh bạch**, không ép bóp hình hay chuyển pixel giữa các góc.
4. **Dải màu đo mốc tự động gắn với bảng màu nhân vật hiện tại:** Các bộ phát hiện màu cổ áo xanh ngọc, đai/ủng da nâu hoạt động chính xác trên bộ nhân vật này; với nhân vật bảng màu khác cần cấu hình lại ngưỡng màu hoặc dùng `--landmarks-config`.

---

## 10. Đề xuất cho MV-02: Có nên thử tách lớp A-pose?

**Đề xuất: CÓ — nên thử nghiệm tách lớp A-pose ở MV-02 trên nhánh dữ liệu riêng biệt (không thay thế bộ chuẩn M1 từ `fixtures/front.png`).**

**Lý do ủng hộ:**
1. **Độ phân giải và độ sắc nét vượt trội:** `front_apose.png` đạt chiều cao nhân vật `1388 px` nguyên bản (`scale = 1,00×`, gần gấp 2× `fixtures/front.png` `789 px` và 2× các ô turnaround `690 px`), biên tóc, ngón tay, khóa đai, hoa văn và cổ ủng đều rất sạch, mask đo không cắt xén chi tiết nào.
2. **Hình học tư thế cực kỳ thuận lợi cho tách lớp 2.5D:** Hai cánh tay mở rộng rõ ràng (tỷ lệ bề rộng `49,3%`), tách biệt hoàn toàn khỏi eo, túi hông và hai vạt tà áo; khoảng trống giữa hai đùi cũng sạch và mở rõ từ `57,4%` trở xuống — giảm mạnh rủi ro dính mask tay–hông hay lộ lỗ hổng lớn khi xoay cánh tay so với tư thế buông tay sát hông của `front`.
3. **Nhận dạng và bảng màu nhất quán:** Màu áo xanh ngọc (`[78, 111, 116]`), đai đôi + túi hông phải (`6,27%`), ủng nâu (`82,91%`) và gương mặt/kiểu tóc đều thống nhất cao với nhân vật mẫu.

**Điều kiện và lưu ý bắt buộc nếu mở MV-02 trên A-pose:**
- **Tách hoàn toàn khỏi benchmark M1 chuẩn:** Do `A-pose` lệch tỷ lệ thân trên `+3,4%–3,8%` so với `fixtures/front.png` (và `+2,5%` so với `Flow front`), đứng khép chân hơn và có hoa văn thêu vàng dày hơn (`5,48%` vs `4,32%`), **không được trộn pixel trực tiếp từ `Flow front` hay `fixtures/front.png` sang `A-pose` mà không ghi nhận độ lệch tỷ lệ**.
- **Dùng 4 góc turnaround chỉ làm tham chiếu kiểm tra hình thái/mặt khuất** (ví dụ: xem cấu trúc tà sau, lưng đai, túi hông phải khi xoay lớp hoặc vẽ bổ sung), không ánh xạ 1:1 tọa độ thắt lưng giữa `front`/`back` (`36,1%–36,3%`) và `A-pose` (`38,6%`) hay góc nghiêng (`39,8%–40,2%`).
- Nếu Codex chốt tiếp **MV-02**, nên ưu tiên chạy thử tách lớp trên `normalized/apose.png` (hoặc bản gốc `front_apose.png` qua phép biến đổi nghịch đã lưu) để kiểm chứng chất lượng biên nách/vai/tà trước khi bàn tới bất kỳ bước đa góc nào sâu hơn.
