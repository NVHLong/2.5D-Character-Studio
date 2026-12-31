# Báo cáo MV-04 · Đối chiếu bộ phận giữa bốn góc nhìn

- **Trạng thái:** **`CHỜ DUYỆT`**
- **Ngày hoàn tất:** 2026-12-30
- **Phạm vi thực hiện:** Xác định bằng chứng bộ phận nào có thể tham chiếu từ góc nào trong 4 góc nhìn chuẩn hóa Google Flow (`front`, `back`, `left_side`, `right_side`) để chuẩn bị cho bước phục dựng MV-05; tách biệt dự đoán CPU thô và kiểm định theo từng góc; xuất ma trận 22 bộ phận × 4 góc, ảnh đối chiếu trực quan toàn thân & 8 vùng (có nhãn và không nhãn), bảng soi ưu tiên **vai/nách** và **hai chóp tà sau**, cùng kiểm thử đơn vị và tình huống biên.
- **Ranh giới an toàn đã tuân thủ:** Không ghép pixel, không tự vẽ/inpaint, không lật ảnh để ép khớp, không suy màu/họa tiết mặt trước từ mặt lưng, không lấy `ctrl_front` (MediaPipe đảo tay) hay thứ tự `hem–leg` chưa khép làm chuẩn tin cậy, không sửa Studio, mô hình, pipeline cũ, dữ liệu gốc M1, `runs/auto/latest.json`, `runs/m1/latest.json` hay đầu ra MV-01/MV-02/MV-03; không commit/reset và chưa mở MV-05 hay M2.

---

## 1. Mã nguồn & đầu ra đã tạo

- **Cấu hình mốc kiểm tra trực quan độc lập (lập trước khi so CPU):** [configs/mv04_visual_checkmarks.json](file:///d:/2.5D-Character-Studio/configs/mv04_visual_checkmarks.json)
- **Thư viện đối chiếu đa góc & cổng tin cậy tự động:** [processing/mv04_correspondence.py](file:///d:/2.5D-Character-Studio/processing/mv04_correspondence.py)
- **Công cụ CLI ngoại tuyến (chặn ghi đè, hỗ trợ `--resume`):** [scripts/mv04_multiview_correspondence.py](file:///d:/2.5D-Character-Studio/scripts/mv04_multiview_correspondence.py)
- **Bộ kiểm thử đơn vị & tình huống biên (6 kiểm thử):** [tests/test_mv04.py](file:///d:/2.5D-Character-Studio/tests/test_mv04.py)
- **Thư mục chạy cô lập MV-04:** [runs/mv-04/20261230-mv04-final/audit/](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-final/audit/)
  - Manifest tổng hợp: [mv04_manifest.json](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-final/audit/mv04_manifest.json)
  - Ma trận 22 bộ phận × 4 góc: [part_view_matrix.json](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-final/audit/part_view_matrix.json)
  - Bảng Markdown tự sinh trực tiếp từ manifest: [mv04_tables.md](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-final/audit/mv04_tables.md)
  - Dự đoán CPU thô giữ nguyên không chỉnh sửa (4 góc): `cpu_predictions/raw_{front,back,left_side,right_side}.json`, `parsing_*.png`, `alpha_*.png`
  - Mặt nạ quan sát từng bộ phận (đúng **71** ô có quan sát thực tế; **17** ô khuất đặt `null`, không ép sinh mặt nạ): `part_masks/*.png`
  - 4 ảnh đối chiếu trực quan:
    - Toàn thân 4 góc nối mốc & vùng loại/khuất: [fullbody_4views_correspondence.png](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-final/audit/visuals/fullbody_4views_correspondence.png)
    - Cận cảnh 8 vùng × 4 góc (không nhãn): [regional_8zones_unlabeled.png](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-final/audit/visuals/regional_8zones_unlabeled.png)
    - Cận cảnh 8 vùng × 4 góc (có nhãn, mốc & vùng loại): [regional_8zones_labeled.png](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-final/audit/visuals/regional_8zones_labeled.png)
    - Soi ưu tiên **vai/nách** và **hai chóp tà sau** trên 6 góc nhìn: [priority_axilla_and_rear_hem.png](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-final/audit/visuals/priority_axilla_and_rear_hem.png)
- **Nhật ký thực thi & kiểm thử:**
  - Chạy đầy đủ lần đầu: [run_mv04.log](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-final/logs/run_mv04.log)
  - Kiểm thử chạy tiếp `--resume`: [run_mv04_resume.log](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-final/logs/run_mv04_resume.log)
  - Kiểm thử từ chối ghi đè: [refuse_overwrite.log](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-final/logs/refuse_overwrite.log)
  - Bộ kiểm thử tự động `unittest` (106/106 OK): [unittest.log](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-final/logs/unittest.log)

---

## 2. Nguồn dữ liệu, xác minh hệ tọa độ & toàn vẹn bảo vệ

- **Nguồn chính MV-04 (chỉ đọc):** [runs/mv-01/20261230-mv01-final/run_1/mv01_manifest.json](file:///d:/2.5D-Character-Studio/runs/mv-01/20261230-mv01-final/run_1/mv01_manifest.json) cùng 4 ảnh chuẩn hóa `960×1600` (`front.png`, `back.png`, `left_side.png`, `right_side.png`).
- **Nguồn đối chiếu phụ (tách biệt rõ trong manifest):** [runs/mv-02/20261230-mv02-final/run_apose/mv02_manifest.json](file:///d:/2.5D-Character-Studio/runs/mv-02/20261230-mv02-final/run_apose/mv02_manifest.json), ảnh chuẩn [fixtures/front.png](file:///d:/2.5D-Character-Studio/fixtures/front.png) và [runs/m1/20261229-175700-78967/front/metadata.json](file:///d:/2.5D-Character-Studio/runs/m1/20261229-175700-78967/front/metadata.json).
- **Quy ước hướng & tọa độ:** Trái/phải luôn tính theo **cơ thể nhân vật** (không lật ảnh); sai số khứ hồi tọa độ giữa khung `960×1600` và khung nguồn `1344×756` qua phép biến đổi nghịch MV-01 đạt **`0.0 px`** trên cả 4 góc (`front`, `back`, `left_side`, `right_side`).
- **Mốc bất đối xứng xác nhận đúng hướng:** Túi da hông phải (`hip_pouch_right`) xuất hiện phía trái ảnh (`-x`) trên `front`, phía phải ảnh (`+x`) trên `back`, khuất 100% trên `left_side`, và lộ đầy đủ trên `right_side`.
- **Toàn vẹn bảo vệ:** Cả **11/11** tệp nguồn & con trỏ `latest` (`runs/auto/latest.json = "benchmark"`, `runs/m1/latest.json = "20261229-175700-78967"`, MV-01, MV-02, canonical M1) có SHA-256 trước và sau khi chạy trùng khớp hoàn toàn (`all_protected_files_unchanged = true`).

---

## 3. Lệnh tái lập

```powershell
# 1. Chạy đầy đủ MV-04 ngoại tuyến trên CPU vào thư mục mới
.\.venv\Scripts\python.exe scripts\mv04_multiview_correspondence.py --out-dir runs\mv-04\20261230-mv04-final\audit

# 2. Kiểm tra chế độ chạy tiếp (--resume) tái dùng cpu_predictions đã có
.\.venv\Scripts\python.exe scripts\mv04_multiview_correspondence.py --out-dir runs\mv-04\20261230-mv04-final\audit --resume

# 3. Kiểm tra tự từ chối ghi đè khi thư mục đã có kết quả (kỳ vọng mã thoát = 1)
.\.venv\Scripts\python.exe scripts\mv04_multiview_correspondence.py --out-dir runs\mv-04\20261230-mv04-final\audit

# 4. Chạy toàn bộ bộ kiểm thử đơn vị (106/106 OK)
$env:ANALYSIS_DIR='runs/auto/benchmark/geometry-e4597eea'
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

---

## 4. Kết quả kiểm định & bảng số liệu (nhúng nguyên văn từ `mv04_tables.md`)

> Tất cả 4 bảng dưới đây được sinh tự động trực tiếp từ [mv04_manifest.json](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-final/audit/mv04_manifest.json) vào [mv04_tables.md](file:///d:/2.5D-Character-Studio/runs/mv-04/20261230-mv04-final/audit/mv04_tables.md) và nhúng nguyên văn (không chép tay số liệu).

### Bảng 1. Kiểm tra dự đoán CPU thô trên 4 góc Flow (giữ nguyên thô, tách riêng kiểm định)

| Góc nhìn | Mô hình | Đảo bên? | Nhầm trước/sau? | Chi xa khuất bị đoán cao (`≥0,5`) | Lệch TB mốc thấy (% H) | Cờ cảnh báo |
|---|---|---|---:|---:|---:|---|
| `front` | `mediapipe` | Không | Không | 0 | 6.166% | Không |
| `front` | `dwpose` | Không | Không | 0 | 1.134% | Không |
| `front` | `vitpose` | Không | Không | 0 | 1.058% | Không |
| `back` | `mediapipe` | Không | **CÓ** | 0 | 1.245% | high_conf_nose_on_back_view (1.00) |
| `back` | `dwpose` | Không | Không | 0 | 0.765% | Không |
| `back` | `vitpose` | Không | Không | 0 | 1.02% | Không |
| `left_side` | `mediapipe` | Không | Không | 5 | 2.026% | far_occluded_right_limbs_predicted_high_conf (5) |
| `left_side` | `dwpose` | Không | Không | 4 | 0.768% | far_occluded_right_limbs_predicted_high_conf (4) |
| `left_side` | `vitpose` | Không | Không | 5 | 0.753% | far_occluded_right_limbs_predicted_high_conf (5) |
| `right_side` | `mediapipe` | Không | Không | 5 | 1.39% | far_occluded_left_limbs_predicted_high_conf (5) |
| `right_side` | `dwpose` | Không | Không | 4 | 0.859% | far_occluded_left_limbs_predicted_high_conf (4) |
| `right_side` | `vitpose` | Không | Không | 5 | 0.777% | far_occluded_left_limbs_predicted_high_conf (5) |

**Phát hiện quan trọng từ kiểm định CPU thô (bao gồm `SegFormer B2 Clothes`):**
1. **`MediaPipe Pose` trên `back`:** Dự đoán điểm `nose` với độ tin cậy **`1.00`** ngay giữa mảng tóc sau gáy dù khuôn mặt bị che khuất 100% (`front_back_confused = True`); ngược lại `DWPose` và `ViTPose+` không bị nhầm trước/sau và giữ đúng bên trái/phải cơ thể.
2. **`SegFormer B2 Clothes` trên `back` (`segformer_side_audit`):** Trên `front`, nhãn cánh tay khớp đúng bên cơ thể (`cls14` mean_x = `668.5` bên phải ảnh = tay trái NV, `cls15` mean_x = `293.8` bên trái ảnh = tay phải NV, `arm_side_swapped_vs_body = False`). Tuy nhiên trên `back`, SegFormer vẫn gán `cls14` ở bên phải ảnh (`mean_x = 669.0`) và `cls15` ở bên trái ảnh (`mean_x = 291.4`) → **`arm_side_swapped_vs_body = True`**, chứng minh SegFormer gán trái/phải theo hệ tọa độ ảnh chính diện chứ không theo giải phẫu 3D khi quay lưng.
3. **Ảo giác chi xa trên `left_side` & `right_side`:** Cả 3 mô hình pose đều sinh `4–5` khớp chi xa bị che khuất hoàn toàn với độ tin cậy `≥ 0,5`. Trong MV-04, toàn bộ dự đoán thô được lưu nguyên vẹn để kiểm tra nhưng tự động bỏ qua khỏi các ô khuất.

### Bảng 2. Ma trận 22 bộ phận × 4 góc Flow (18 lớp MV-02 + `rear_hem`, `hip_pouch`, `left/right_bracer`)

| Bộ phận (`part_id`) | Bên cơ thể | `front` (tới camera) | `back` (quay lưng) | `left_side` (thân trái) | `right_side` (thân phải) |
|---|---|---|---|---|---|
| `hair` (Tóc) | `center` | Đủ (mặt trước · `high` · có mask) | Đủ (mặt lưng · `high` · có mask) | Đủ (mặt bên trái · `high` · có mask) | Đủ (mặt bên phải · `high` · có mask) |
| `face` (Khuôn mặt) | `center` | Đủ (mặt trước · `high` · có mask) | Khuất (— · `rejected`) | Một phần (mặt bên trái · `medium` · có mask) | Một phần (mặt bên phải · `medium` · có mask) |
| `neck` (Cổ) | `center` | Đủ (mặt trước · `high` · có mask) | Khuất (— · `rejected`) | Một phần (mặt bên trái · `medium` · có mask) | Một phần (mặt bên phải · `medium` · có mask) |
| `torso` (Thân áo) | `center` | Đủ (mặt trước · `high` · có mask) | Đủ (mặt lưng · `high` · có mask) | Một phần (mặt bên trái · `medium` · có mask) | Một phần (mặt bên phải · `medium` · có mask) |
| `belt` (Thắt lưng) | `center` | Đủ (mặt trước · `high` · có mask) | Đủ (mặt lưng · `high` · có mask) | Một phần (mặt bên trái · `medium` · có mask) | Một phần (mặt bên phải · `medium` · có mask) |
| `hip_pouch` (Túi da hông phải (theo dõi nhập chung)) | `right` | Đủ (mặt trước · `high` · có mask) | Một phần (mặt lưng · `medium` · có mask) | Khuất (— · `rejected`) | Đủ (mặt bên phải · `high` · có mask) |
| `hem` (Tà áo trước/hông) | `center` | Đủ (mặt trước · `high` · có mask) | Một phần (mặt lưng · `medium` · có mask) | Một phần (mặt bên trái · `medium` · có mask) | Một phần (mặt bên phải · `medium` · có mask) |
| `rear_hem` (Tà sau (theo dõi nhập chung)) | `center` | Một phần (mặt lót trong · `medium` · có mask) | Đủ (mặt lưng · `high` · có mask) | Một phần (mặt bên trái · `medium` · có mask) | Một phần (mặt bên phải · `medium` · có mask) |
| `left_upper_arm` (Bắp tay trái NV) | `left` | Đủ (mặt trước · `high` · có mask) | Đủ (mặt lưng · `high` · có mask) | Đủ (mặt bên trái · `high` · có mask) | Khuất (— · `rejected`) |
| `right_upper_arm` (Bắp tay phải NV) | `right` | Đủ (mặt trước · `high` · có mask) | Đủ (mặt lưng · `high` · có mask) | Khuất (— · `rejected`) | Đủ (mặt bên phải · `high` · có mask) |
| `left_forearm` (Cẳng tay trái NV) | `left` | Đủ (mặt trước · `high` · có mask) | Đủ (mặt lưng · `high` · có mask) | Đủ (mặt bên trái · `high` · có mask) | Khuất (— · `rejected`) |
| `right_forearm` (Cẳng tay phải NV) | `right` | Đủ (mặt trước · `high` · có mask) | Đủ (mặt lưng · `high` · có mask) | Khuất (— · `rejected`) | Đủ (mặt bên phải · `high` · có mask) |
| `left_bracer` (Giáp cổ tay trái NV (theo dõi nhập chung)) | `left` | Đủ (mặt trước · `high` · có mask) | Đủ (mặt lưng · `high` · có mask) | Đủ (mặt bên trái · `high` · có mask) | Khuất (— · `rejected`) |
| `right_bracer` (Giáp cổ tay phải NV (theo dõi nhập chung)) | `right` | Đủ (mặt trước · `high` · có mask) | Đủ (mặt lưng · `high` · có mask) | Khuất (— · `rejected`) | Đủ (mặt bên phải · `high` · có mask) |
| `left_hand` (Bàn tay / ngón trái NV) | `left` | Đủ (mặt trước · `high` · có mask) | Đủ (mặt lưng · `high` · có mask) | Đủ (mặt bên trái · `high` · có mask) | Khuất (— · `rejected`) |
| `right_hand` (Bàn tay / ngón phải NV) | `right` | Đủ (mặt trước · `high` · có mask) | Đủ (mặt lưng · `high` · có mask) | Khuất (— · `rejected`) | Đủ (mặt bên phải · `high` · có mask) |
| `left_thigh` (Đùi trái NV) | `left` | Đủ (mặt trước · `high` · có mask) | Một phần (mặt lưng · `medium` · có mask) | Đủ (mặt bên trái · `high` · có mask) | Khuất (— · `rejected`) |
| `right_thigh` (Đùi phải NV) | `right` | Đủ (mặt trước · `high` · có mask) | Một phần (mặt lưng · `medium` · có mask) | Khuất (— · `rejected`) | Đủ (mặt bên phải · `high` · có mask) |
| `left_shin` (Cẳng chân trái NV) | `left` | Đủ (mặt trước · `high` · có mask) | Đủ (mặt lưng · `high` · có mask) | Đủ (mặt bên trái · `high` · có mask) | Khuất (— · `rejected`) |
| `right_shin` (Cẳng chân phải NV) | `right` | Đủ (mặt trước · `high` · có mask) | Đủ (mặt lưng · `high` · có mask) | Khuất (— · `rejected`) | Đủ (mặt bên phải · `high` · có mask) |
| `left_boot` (Ủng trái NV) | `left` | Đủ (mặt trước · `high` · có mask) | Đủ (mặt lưng · `high` · có mask) | Đủ (mặt bên trái · `high` · có mask) | Khuất (— · `rejected`) |
| `right_boot` (Ủng phải NV) | `right` | Đủ (mặt trước · `high` · có mask) | Đủ (mặt lưng · `high` · có mask) | Khuất (— · `rejected`) | Đủ (mặt bên phải · `high` · có mask) |

- Tổng cộng **88 ô**: `54` thấy đủ (`full`), `17` thấy một phần (`partial`), `17` khuất (`occluded`), `0` chưa rõ (`unclear`). Toàn bộ 71 ô quan sát được đều lưu khung tọa độ trên cả `960×1600` lẫn `1344×756` và tệp mặt nạ tương ứng trong `part_masks/`; 17 ô khuất để `null`.

### Bảng 3. Sai lệch chiều cao mốc kiểm tra trực quan giữa 4 góc Flow (% chiều cao `1387 px`)

| Mốc | `front` (% H) | `back` (% H) | `left_side` (% H) | `right_side` (% H) | Độ trải (`% H` / `px`) |
|---|---:|---:|---:|---:|---:|
| `neck_collar` | 15.43% | 14.85% | 14.85% | 14.85% | 0.58% (8.0 px) |
| `left_shoulder` | 19.18% | 19.18% | 20.62% | Khuất | 1.44% (20.0 px) |
| `right_shoulder` | 19.18% | 19.18% | Khuất | 20.62% | 1.44% (20.0 px) |
| `left_elbow` | 32.73% | 32.73% | 34.75% | Khuất | 2.02% (28.0 px) |
| `right_elbow` | 32.73% | 32.73% | Khuất | 34.75% | 2.02% (28.0 px) |
| `left_wrist` | 45.57% | 45.57% | 48.45% | Khuất | 2.88% (39.9 px) |
| `right_wrist` | 45.57% | 45.57% | Khuất | 48.45% | 2.88% (39.9 px) |
| `belt_center` | 35.18% | 35.76% | 38.93% | 38.93% | 3.75% (52.0 px) |
| `hem_front_tip` | 54.94% | Khuất | 57.1% | 57.1% | 2.16% (30.0 px) |
| `hem_rear_tip` | 58.4% | 59.55% | 59.99% | 59.99% | 1.59% (22.1 px) |
| `left_knee` | 68.42% | 68.42% | 68.64% | Khuất | 0.22% (3.1 px) |
| `right_knee` | 68.42% | 68.42% | Khuất | 68.64% | 0.22% (3.1 px) |
| `left_boot_cuff` | 83.35% | 83.2% | 83.06% | Khuất | 0.29% (4.0 px) |
| `right_boot_cuff` | 83.35% | 83.2% | Khuất | 83.06% | 0.29% (4.0 px) |

**Nhất quán hai chiều & trôi thiết kế của Flow:**
- `front` ↔ `back`: khớp chiều cao rất sát (lệch `≤ 0,58% H` ở cổ, vai, thắt lưng, cổ ủng), nhưng **khác bề mặt nhìn thấy** và `back` có dây đai đan chéo không quan sát được từ `front gốc`.
- `left_side` ↔ `right_side`: đối xứng gần tuyệt đối về độ cao mốc (`0,0% H`) và bảo toàn đúng bất đối xứng túi da hông phải.
- `front` ↔ hai góc nghiêng (`left_side` / `right_side`): tư thế tay buông thẳng áp sát thân làm cổ tay thấp hơn `2,88% H` (`39,9 px`), còn **trôi thiết kế Flow** làm thắt lưng ở hai góc nghiêng tụt thấp hơn `3,75% H` (`52,0 px`) và đầu tà trước thấp hơn `2,16% H` (`30,0 px`). Vì vậy **cấm ánh xạ tọa độ Y 1:1** giữa góc nghiêng và chính diện.

### Bảng 4. Kiểm định tự động cặp đối chiếu liên góc (chặn đảo bên, khuất & khác bề mặt)

| Bộ phận đích (`bề mặt`) | Nguồn (`góc` · `bộ phận`) | Cùng bộ phận | Cùng bề mặt | Tin cậy? | Hình dáng / Màu / Họa tiết | Lý do / Trạng thái |
|---|---|---|---|---|---|---|
| `torso` (mặt trước) | `left_side` · `torso` | Có | **KHÁC** | `low` | Có / Không / Không | lateral_surface_partial_overlap_not_same_frontal_plane |
| `torso` (mặt trước) | `right_side` · `torso` | Có | **KHÁC** | `low` | Có / Không / Không | lateral_surface_partial_overlap_not_same_frontal_plane |
| `torso` (mặt trước) | `back` · `torso` | Có | **KHÁC** | `rejected` | Có / Không / Không | different_surface_cannot_infer_front_from_back |
| `rear_hem` (mặt lót trong) | `back` · `rear_hem` | Có | **KHÁC** | `rejected` | Có / Không / Không | different_surface_cannot_infer_front_from_back |
| `rear_hem` (mặt lưng) | `back` · `rear_hem` | Có | Có | `medium` | Có / Có / Không | flow_pattern_drift_warning |
| `rear_hem` (mặt lót trong) | `left_side` · `rear_hem` | Có | **KHÁC** | `low` | Có / Không / Không | lateral_surface_partial_overlap_not_same_frontal_plane |
| `rear_hem` (mặt lót trong) | `right_side` · `rear_hem` | Có | **KHÁC** | `low` | Có / Không / Không | lateral_surface_partial_overlap_not_same_frontal_plane |
| `left_upper_arm` (mặt trước) | `left_side` · `left_upper_arm` | Có | **KHÁC** | `medium` | Có / Có / Không | lateral_surface_partial_overlap_not_same_frontal_plane |
| `left_upper_arm` (mặt trước) | `right_side` · `left_upper_arm` | Có | **KHÁC** | `rejected` | Không / Không / Không | source_part_occluded |
| `right_upper_arm` (mặt trước) | `right_side` · `right_upper_arm` | Có | **KHÁC** | `medium` | Có / Có / Không | lateral_surface_partial_overlap_not_same_frontal_plane |
| `right_upper_arm` (mặt trước) | `left_side` · `right_upper_arm` | Có | **KHÁC** | `rejected` | Không / Không / Không | source_part_occluded |
| `hip_pouch` (mặt trước) | `right_side` · `hip_pouch` | Có | **KHÁC** | `medium` | Có / Không / Không | lateral_surface_partial_overlap_not_same_frontal_plane |
| `hip_pouch` (mặt trước) | `left_side` · `hip_pouch` | Có | **KHÁC** | `rejected` | Không / Không / Không | source_part_occluded |
| `left_bracer` (mặt trước) | `left_side` · `left_bracer` | Có | **KHÁC** | `medium` | Có / Không / Không | lateral_surface_partial_overlap_not_same_frontal_plane |
| `right_bracer` (mặt trước) | `right_side` · `right_bracer` | Có | **KHÁC** | `medium` | Có / Không / Không | lateral_surface_partial_overlap_not_same_frontal_plane |
| `left_boot` (mặt trước) | `left_side` · `left_boot` | Có | **KHÁC** | `medium` | Có / Có / Không | lateral_surface_partial_overlap_not_same_frontal_plane |
| `right_boot` (mặt trước) | `right_side` · `right_boot` | Có | **KHÁC** | `medium` | Có / Có / Không | lateral_surface_partial_overlap_not_same_frontal_plane |
| `hair` (mặt trước) | `back` · `hair` | Có | **KHÁC** | `rejected` | Có / Không / Không | different_surface_cannot_infer_front_from_back |

- Cổng tin cậy tự động chỉ chấp nhận `1/18` cặp vào nhóm `allowed_in_trusted = true` (`rear_hem (mặt lưng)` ← `back · rear_hem`, kèm cảnh báo `flow_pattern_drift_warning`); toàn bộ `17/18` cặp còn lại bị chặn hoặc hạ cấp tùy theo khác bề mặt / khuất / đảo bên.

---

## 5. Khuyến nghị nguồn tham chiếu cho MV-05 (tách riêng `front gốc` và `A-pose`)

> **Lưu ý nguyên tắc:** MV-04 chỉ xác lập **bằng chứng & ranh giới tham chiếu**, chưa thực hiện phục dựng và **không tuyên bố MV-05 chắc chắn sẽ phục dựng đạt**.

| Vùng đối chiếu | Mức tham chiếu đa góc | Khuyến nghị cho **`front gốc` (M1)** | Khuyến nghị cho **`A-pose` (MV-02)** |
|---|---|---|---|
| **1. Tóc – cổ** | Chỉ **hình dáng** từ hai góc nghiêng; **không** dùng màu từ `back` | Dùng chính `front gốc` cho màu da/cổ dưới mái tóc; `left_side`/`right_side` chỉ đối chiếu hình dáng cổ áo đứng & gáy; loại `back`. | Tương tự `front gốc`; xử lý `1.220 px` vùng pending/residual khe tóc–cổ cục bộ trên chính `A-pose`. |
| **2. Vai / nách (ƯU TIÊN #1)** | **Hình dáng + định hướng màu mảng biên sườn tối** từ `left_side`/`right_side` (**không** họa tiết trước, **không** chép pixel 1:1) | `left_side` (nách trái NV) và `right_side` (nách phải NV) lộ rõ mảng sườn vải xám-than và đường cong viền vàng quanh khoét nách ngay dưới vai — xác nhận dải màu tối bên sườn dưới nách của `front gốc`. Tuy nhiên bắp tay buông thẳng vẫn che một phần sau nách và khác mặt phẳng chiếu nên chỉ dùng dẫn hướng ngữ cảnh, chưa đủ bằng chứng để chép trực tiếp pixel ở MV-05. Loại `back`. | `A-pose` vốn dang tay nên vùng khoét nách thoáng hơn `front gốc`; `left_side`/`right_side` củng cố bằng chứng mảng sườn tối dưới nách. Vẫn cần phục dựng cục bộ phần thân bị che dưới vai khi xoay tay `±25°` (MV-03 đo khe hở vai vẫn còn `9,4%–10,9%`). |
| **3. Khuỷu tay** | **Chưa đủ lợi ích liên góc** (tự ảnh nguồn đã đủ) | Dùng trực tiếp tông da trơn trên chính `front gốc`; không mượn từ góc khác để tránh lệch ánh sáng Flow. | `A-pose` có độ phân giải gốc `960×1600` rõ hơn ô 2×2 Flow; dùng trực tiếp trên chính `A-pose`. |
| **4. Giáp – cổ tay** | Chỉ **hình dáng** từ góc nghiêng cùng bên | Giữ ranh giới giáp da & cổ tay từ `front gốc`; `left_side`/`right_side` chỉ đối chiếu dáng bo cổ tay cùng bên (không lấy họa tiết khắc da Flow do bị làm mượt). | Độ chính xác cổ tay `A-pose` đã rất cao (`0,15%–0,16% H`); ưu tiên làm sạch `1–5 px` mảnh rời đục của `forearm` trên chính `A-pose`. |
| **5. Bàn tay – ngón tay** | **Chưa đủ bằng chứng** từ góc khác | Góc nghiêng có ngón khép chồng lên tà váy, chi xa khuất 100%; giữ nguyên `front gốc`. | `A-pose` tách rõ 5 ngón mỗi bên hơn cả 4 góc Flow; không mượn từ góc khác. |
| **6. Đai – túi hông phải** | **Hình dáng & cấu trúc** túi hông phải từ `right_side`; loại `back` & `left_side` | Dùng `front gốc` cho khóa đai & mặt trước; `right_side` xác nhận hình khối/nắp túi hông phải nếu cần tách `hip_pouch` khỏi `belt`, nhưng **cấm** dùng độ cao Y của `right_side` (tụt `3,7%–4,6% H`) hay dây đan chéo của `back`. | Độ cao đai `A-pose` (`38,6% H`) gần `right_side` (`38,9%–40,2% H`), thuận lợi để đối chiếu cấu trúc túi hông phải hơn `front gốc`, nhưng vẫn không chép pixel trực tiếp. |
| **7. Tà trước/sau – đùi (ƯU TIÊN #2)** | **CHỈ hình dáng & độ tách lớp** từ `back` + hai góc nghiêng; **CẤM lấy màu/hoa văn mặt lưng từ `back`** | Trên `front gốc`, hai chóp tà sau lộ giữa khe đùi là **mặt lót trong tối màu (`inner_underside_surface`)**, còn `Flow back` là **mặt lưng ngoài có viền thêu vàng (`back_surface`)**. Chỉ dùng `back` & `left_side`/`right_side` để ước lượng dáng liên tục và khe tách lớp khi tách riêng `rear_hem` khỏi `hem` (gỡ vòng `hem–leg`); **màu/ánh sáng mặt lót bắt buộc lấy từ chính 2 chóp tối của `front gốc`**. | Tà trước `A-pose` dài hơn `Flow back` (`~2,8% H`), nên **tuyệt đối không ánh xạ tọa độ 1:1** từ `back`; chỉ dùng `back` & góc nghiêng làm gợi ý cấu trúc để tách `rear_hem` khỏi `hem` và giữ nguyên màu mặt lót tối trên `A-pose`. |
| **8. Gối – ủng** | Chỉ **kiểm tra độ cao cổ ủng**; **chưa đủ bằng chứng** họa tiết gối | Cổ ủng hội tụ sát trên cả 4 góc (`83,06%–83,35% H`); quần bó tối màu không có ranh giới màu khớp gối trên mọi góc → dùng chính `front gốc`. | Giữ nguyên `A-pose`; ưu tiên dọn `17/6 px` mảnh rời đục của `left/right_shin` trên chính `A-pose`. |

---

## 6. Kiểm thử tự động & ranh giới còn tồn tại

- **Kết quả kiểm thử `tests/test_mv04.py` (6/6 OK) & toàn dự án (`106/106 OK` trong `117.027s`):**
  1. `test_wrong_source_rejected`: chặn manifest thiếu hoặc sai SHA-256.
  2. `test_swapped_views_and_flipped_side_rejected`: chặn tráo góc (`front` ↔ `back`) và lật trái/phải túi hông bất đối xứng.
  3. `test_out_of_bounds_landmarks_rejected`: chặn mốc kiểm tra ngoài khung `960×1600`.
  4. `test_view_aware_raw_audit_catches_back_flip_and_side_hallucinations`: xác nhận bộ kiểm định bắt được đảo bên trên `back`, nhầm `nose` trên `back`, đảo tay SegFormer trên `back`, và ảo giác chi xa khuất trên `left_side`/`right_side` trong khi vẫn giữ nguyên dự đoán thô.
  5. `test_trust_gate_blocks_side_swap_occluded_different_surface_and_conflicts`: xác nhận cổng tin cậy tự động chặn cặp đảo bên, cặp khuất, cặp khác bộ phận, và cặp ngược bề mặt (`back_surface` → `front_surface` / `inner_underside_surface`) không lọt vào tập tin cậy.
  6. `test_workspace_mv04_roundtrip_matrix_and_evidence_if_present`: xác nhận dữ liệu thực tế `runs/mv-04/20261230-mv04-final/audit` có roundtrip `0.0 px`, đủ `88/88` ô, mọi đường dẫn bằng chứng đều tồn tại trên đĩa, không có cặp bị chặn nào lọt vào `allowed_in_trusted`, và `11/11` tệp bảo vệ không thay đổi.
- **Hạn chế trung thực cần lưu ý trước MV-05:**
  - Mốc trực quan 4 góc vẫn mang độ bất định đo thủ công (`±6–12 px`, ghi rõ theo từng mốc trong `mv04_visual_checkmarks.json`).
  - Hai góc nghiêng Flow có tay buông thẳng nên vẫn che một phần sau khoét nách và giữa tà bên, đồng thời có trôi chiều cao thắt lưng (`3,75% H`) và giản lược họa tiết so với `front gốc`.
  - Hai chóp tà sau thấy từ phía trước là mặt lót trong (`inner_underside_surface`) không xuất hiện đầy đủ trên góc nào khác; do đó MV-05 nếu phục dựng phần khuất của `rear_hem` phía sau hai đùi vẫn phải dựa trên màu mặt lót cục bộ của ảnh chính diện kết hợp hình dáng biên, không thể sao chép kết cấu từ `back`.

---

## 7. Đề xuất bước tiếp theo

- Dừng tại trạng thái **`CHỜ DUYỆT`** để Codex nghiệm thu kết quả MV-04 trước khi mở MV-05.
