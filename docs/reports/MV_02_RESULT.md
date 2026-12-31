# MV-02 · Quét và tách lớp A-pose

**Trạng thái:** `CHỜ DUYỆT`

## 1. Tóm tắt bàn giao và phạm vi

Đã kiểm kê 8 mô hình CPU ngoại tuyến sẵn có, xây dựng trình chạy MV-02 cô lập tái sử dụng nguyên vẹn 16 bước M0.5 (`processing.*` & `scripts.*`) trên `normalized/apose.png` (`960×1600`), xuất đầy đủ 18 lớp RGBA cùng mask, phần dư, vùng chưa phân định, bản đồ phân lớp, dữ liệu khớp (cả hệ tọa độ `960×1600` lẫn ánh xạ ngược về ảnh nguồn `2688×1512`), bản đồ sai khác trước/sau ghép phần dư, đánh giá tách nền sáng/tối và bộ ảnh cận cảnh 8 vùng cục bộ (không nhãn và có nhãn).

**Tệp đã thêm mới / cập nhật (đúng phạm vi MV-02):**
- `processing/mv02_apose_scan.py` — thư viện kiểm kê mô hình CPU, kiểm tra đầu vào MV-01, điều phối 16 bước M0.5 cô lập có checkpoint/resume & đo đỉnh RAM tiến trình, xuất lớp RGBA, kiểm tra toàn vẹn ghép, kiểm tra tách nền sáng/tối và dựng bộ ảnh toàn thân + 8 vùng cận cảnh.
- `scripts/mv02_scan_apose.py` — CLI ngoại tuyến (`--out-dir`, `--mv01-manifest`, `--expected-sha256`, `--resume`, `--stop-after`).
- `tests/test_mv02.py` — 5 nhóm kiểm thử đơn vị và ca biên MV-02.
- `docs/reports/MV_02_RESULT.md` — báo cáo kết quả này.
- Toàn bộ sản phẩm, checkpoint, log, manifest và ảnh kiểm tra lưu cô lập trong `runs/mv-02/20261230-mv02-final/`.

**Tuân thủ ràng buộc không xâm phạm:** Không sửa `scripts/scan.py` hay pipeline cũ, không chạy `--benchmark`, không ghi vào `runs/auto/` hay sửa `runs/auto/latest.json` (`"benchmark"`) và `runs/m1/latest.json` (`"20261229-175700-78967"`), không sửa Studio, dữ liệu chuẩn M1, `fixtures/front.png`, bộ MV-01 hay dự án người dùng; không cài thêm mô hình, không gọi dịch vụ ngoài, không tự vẽ phần khuất, không nội suy 360°/RIFE, không `git commit`/`reset`.

---

## 2. Lệnh tái lập

```powershell
# 1. Chạy thử tạm dừng sau bước 1 (base) để xác nhận checkpoint
.\.venv\Scripts\python.exe scripts\mv02_scan_apose.py --out-dir runs\mv-02\20261230-mv02-final\run_apose --stop-after base

# 2. Xác nhận từ chối ghi đè khi chạy lại không có --resume (phải thoát mã 1 với FileExistsError)
.\.venv\Scripts\python.exe scripts\mv02_scan_apose.py --out-dir runs\mv-02\20261230-mv02-final\run_apose

# 3. Chạy tiếp sau gián đoạn (--resume: bỏ qua bước base đã hoàn tất, chạy tiếp bước 2..16 + xuất báo cáo)
.\.venv\Scripts\python.exe scripts\mv02_scan_apose.py --out-dir runs\mv-02\20261230-mv02-final\run_apose --resume

# 4. Xác nhận lượt đã hoàn tất cũng từ chối ghi đè kể cả khi truyền --resume (phải thoát mã 1)
.\.venv\Scripts\python.exe scripts\mv02_scan_apose.py --out-dir runs\mv-02\20261230-mv02-final\run_apose --resume

# 5. Chạy toàn bộ bộ kiểm thử Python (82 cũ + 7 MV-01 + 5 MV-02 = 94 ca)
$env:ANALYSIS_DIR='runs/auto/benchmark/geometry-e4597eea'
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

---

## 3. Kiểm kê đầu vào, mô hình CPU và phép đổi tỷ lệ/padding nội bộ

### Đầu vào & phép đổi tọa độ MV-01
- **Ảnh quét duy nhất:** `runs/mv-01/20261230-mv01-final/run_1/normalized/apose.png`, kích thước `960×1600` (RGB), SHA-256 xác thực trước khi chạy khớp `7721e284a05d4cd457e0b6631ff36b074731c0b1048338f31d23b6351e52f48c`.
- **Ánh xạ tọa độ qua lại với ảnh nguồn `front_apose.png` (`2688×1512`, SHA-256 `56b0f588c2fd...`):** giữ nguyên phép biến đổi đồng nhất từ MV-01 (`scale = 1,0`, `tx = -862,5`, `ty = +33,0`; `x_src = x_canvas + 862,5`, `y_src = y_canvas - 33,0`), sai số khứ hồi đo được `< 10⁻¹⁵ px` (`0,0`). Mọi tọa độ khớp trong [joints.json](../../runs/mv-02/20261230-mv02-final/run_apose/export/joints.json) đều lưu song song `canvas_xy` (`960×1600`) và `source_2688x1512_xy` (`2688×1512`).
- **Tính bất biến dữ liệu chuẩn và con trỏ `latest`:** Đã kiểm tra SHA-256 trước và sau khi chạy trên cả 7 tệp bảo vệ (`runs/auto/latest.json`, `runs/m1/latest.json`, `fixtures/front.png`, `runs/m1/20261229-175700-78967/front/metadata.json`, `mv01_manifest.json`, `normalized/apose.png`, `front_apose.png`): `all_protected_files_unchanged = true`.

### Kiểm kê 8 mô hình CPU ngoại tuyến & biến đổi kích thước nội bộ
Tất cả 8 checkpoint cục bộ đều được xác thực SHA-256 và chạy ở chế độ ngoại tuyến (`HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`):

| Mô hình | Checkpoint cục bộ (SHA-256 đầu) | Kích thước suy luận nội bộ | Padding / co giãn nội bộ & chiếu ngược về `960×1600` |
|---|---|---|---|
| MediaPipe Pose | `models/pose.onnx` (`9d89c599319a`) | `256×256` | Pad trắng thành vuông `1792×1792` (`side_scale=1,12`, `pad_left=416`, `pad_top=96`), giảm `INTER_AREA` (`0,142857×`), chiếu ngược tọa độ & cắt bỏ pad. |
| Grounding DINO Tiny | `models/dino/model.safetensors` (`4b41e53c...`) | Cạnh ngắn `800`, tối đa `1333` | Giữ tỷ lệ, không pad; chiếu box về `(960, 1600)`. |
| SAM 2.1 Hiera Tiny | `models/sam/model.safetensors` (`54d11590...`) | `1024×1024` | Co giãn vuông `Sam2Processor`; nội suy song tuyến mask logit về `(960, 1600)`. |
| Depth Anything V2 Small | `models/depth/model.safetensors` (`...`) | Cạnh ngắn `518` (bội `14`) | Giữ tỷ lệ; `cv2.resize(INTER_CUBIC)` về `(960, 1600)` dạng `uint16` nghịch đảo tương đối. |
| DWPose (`dw-ll_ucoco_384`) | `models/cpu-extra/dwpose/model.onnx` (`724f4ff2439e`) | `288×384` (SimCC `576×768`) | Cắt affine quanh khung `person` (`scale = min(288/bw, 384/bh)/1,25`), chiếu ngược bằng `invertAffineTransform`. |
| SegFormer B2 Clothes | `models/cpu-extra/parsing/model.onnx` (`a93a8dac171b`) | `512×512` | Resize song tuyến trực tiếp `960×1600 → 512×512` (không giữ tỷ lệ khi suy luận), resize 18 kênh logit về `(960, 1600)` rồi `argmax`. |
| MODNet Matting | `models/cpu-extra/matting/model.onnx` (`07c308cf0fc7`) | `512×864` | Co giãn bội 32 (`scale = 0,533333`), resize alpha về `(960, 1600)` `uint8`. |
| ViTPose+ Small | `models/vitpose/model.safetensors` (`f7bad8ed09ee`) | `192×256` | Cắt affine quanh khung `person` (`VitPoseImageProcessor`), chiếu ngược tọa độ về `(960, 1600)`. |

---

## 4. Thời gian chạy, bộ nhớ đỉnh và đối chiếu 18 lớp front M1

### Thời gian & đỉnh bộ nhớ (Windows Job Object `PeakJobMemoryUsed`)
- **Tổng thời gian 16 bước M0.5 CPU:** **`121,06 giây`** (bước nặng nhất: `01_base` = `23,72s` / **`3.277,26 MB`**; `08_proposals` = `11,04s` / `1.907,78 MB`; `10_cpu` = `4,29s` / `1.834,40 MB`; `02_arms` = `9,60s` / `1.508,21 MB`; `06_core` = `10,21s` / `1.447,39 MB`; `14_stability` = `8,40s` / `1.261,86 MB`; `11_vit` = `8,90s` / `1.029,38 MB`; các bước còn lại `1,96s–8,46s`, `366–827 MB`).

### Đối chiếu với danh sách 18 lớp `front` M1 (không ép lớp rỗng)
- **Số lớp xuất:** **`18/18` lớp khớp danh sách `front` M1** — không thiếu lớp nào, không tạo lớp rỗng (`empty_layers = []`), không trùng lặp (`duplicate_layer_groups = []`), không phát sinh lớp thêm (`extra_layers = []`).
- **Quy ước trái/phải theo cơ thể nhân vật (`character_body_visible_side`):** Cả **6/6 cặp chi đối xứng** đều đúng hướng chính diện (trái nhân vật nằm bên phải khung hình `+x`, phải nhân vật nằm bên trái khung hình `-x`):
  - `left_upper_arm` (`cx=624,57`) vs `right_upper_arm` (`cx=334,65`)
  - `left_forearm` (`cx=709,31`) vs `right_forearm` (`cx=248,42`)
  - `left_hand` (`cx=783,67`) vs `right_hand` (`cx=177,55`)
  - `left_thigh` (`cx=579,02`) vs `right_thigh` (`cx=384,33`)
  - `left_shin` (`cx=609,90`) vs `right_shin` (`cx=354,29`)
  - `left_boot` (`cx=637,70`) vs `right_boot` (`cx=324,38`)
- **Các chi tiết nhập chung / chưa tách riêng (quan sát trực tiếp trên ảnh cận cảnh, không che giấu):**
  - **Túi da hông phải (`bag`):** Không tách thành lớp riêng; hiện **nhập chung trong lớp `belt`** (`14.052 px`).
  - **Tà sau (`rear_hem`):** Không tách khỏi `hem` (`61.905 px`) vì bước `separate_tail` của M0.5 chỉ kích hoạt khi tà áo vượt dưới đầu gối (`> 5%` diện tích dưới `knee_y`), trong khi hai chóp tà sau của nhân vật dừng ở giữa đùi (`y ≈ 905–950`, phía trên `knee ≈ 1065`). Hệ quả là đồ thị che khuất vẫn còn đúng **1 cặp vòng lặp `['hem', 'leg']`** (phía trên `y=740..905`: `hem` trước `leg`; hai chóp tà sau `y=905..950`: `leg` trước `hem` với `depth_delta = -0,0939` và `-0,065`).

| Lớp xuất (thứ tự ghép cục bộ) | Pixel hiển thị (`alpha > 0`) | Pixel đục (`alpha >= 128`) | Bbox `[x0, y0, x1, y1]` | Ghi chú đối chiếu M1 18 lớp |
|---|---:|---:|---|---|
| `neck` | `1.034` | `1.034` | `[449, 291, 515, 323]` | Khớp (cổ giữa cằm và cổ áo đứng) |
| `left_shin` / `right_shin` | `15.573` / `17.169` | `14.557` / `16.017` | `[578..653, 1072..1273]` / `[305..385, 1054..1276]` | Khớp (`left_knee` hơi thấp hơn `right_knee` ~18 px) |
| `left_thigh` / `right_thigh` | `24.910` / `23.196` | `23.816` / `22.257` | `[514..638, 740..1074]` / `[325..449, 750..1056]` | Khớp |
| `left_boot` / `right_boot` | `17.445` / `17.487` | `16.434` / `16.517` | `[584..695, 1255..1494]` / `[267..377, 1255..1494]` | Khớp |
| `torso` | `53.304` | `52.531` | `[376..589, 315..642]` | Khớp |
| `hem` | `61.905` | `60.207` | `[309..647, 628..950]` | Khớp **nhưng chứa cả 2 chóp tà sau chưa tách `rear_hem`** |
| `belt` | `14.052` | `13.666` | `[334..606, 600..741]` | Khớp **và gộp cả túi da hông phải** |
| `face` | `8.947` | `8.947` | `[428..536, 176..317]` | Khớp |
| `left_upper_arm` / `right_upper_arm` | `11.448` / `12.467` | `10.506` / `11.500` | `[584..691, 362..588]` / `[268..379, 362..595]` | Khớp |
| `left_forearm` / `right_forearm` | `11.977` / `11.112` | `10.892` / `10.056` | `[642..783, 560..757]` / `[179..319, 567..758]` | Khớp (bao trọn giáp da cổ tay) |
| `left_hand` / `right_hand` | `5.507` / `5.447` | `4.643` / `4.611` | `[746..825, 738..878]` / `[137..216, 738..878]` | Khớp (đủ các ngón tay, không dính tà) |
| `hair` | `25.617` | `20.534` | `[371..594, 102..314]` | Khớp (vùng lọn tóc ngoài có alpha bán trong suốt) |

---

## 5. Toàn vẹn ghép lớp, phần dư, vùng bất định và tách nền sáng/tối

### Phân tách minh bạch: Toàn vẹn ảnh ghép ≠ Độ đúng giải phẫu của nhãn
- **Foreground đã xác định (`fusion_alpha.png`):** `339.941 px` hiển thị (`alpha > 0`), `319.121 px` đục (`alpha >= 128`), `43.400 px` bán trong suốt (`1..254`, chiếm `12,77%`).
- **Phủ của 18 lớp đặt tên:** `338.597 px`, **trùng lặp giữa các lớp = `0 px`**, **trùng lặp với phần dư = `0 px`**.
- **Phần dư (`residual.png`, tách riêng):** `1.344 px` hiển thị (`0,40%` foreground), trong đó `756 px` đục (`alpha >= 128`), tập trung chủ yếu ở khe tóc–cổ hai bên và vài sợi tóc mảnh ngoài rìa.
- **Vùng chưa phân định & tranh chấp:** `pending = 1.220 px`, `disputed = 14 px` (toàn bộ nằm sát biên tóc mái–má `[429..532, 208..261]`), `unknown = 0 px`.
- **Sai khác RGBA so với `foreground_rgba.png`:**
  - **Trước khi cộng phần dư (`parts_only.png` vs `foreground_rgba.png`):** lệch đúng **`1.344 px`** (khớp chính xác diện tích phần dư).
  - **Sau khi cộng phần dư (`reassembled.png` vs `foreground_rgba.png`):** lệch **`0 px`** (`max_channel_abs_diff = 0`, `reassembly_integrity_ok = True`).
  - `semantic_label_accuracy_verified = False`: tính toàn vẹn 0 px chỉ chứng minh không thất thoát/chồng lặp pixel khi ghép lại, **không** thay thế việc kiểm tra nhãn giải phẫu ở mục 6.

### Đánh giá tách nền độc lập (nền sáng `#F5F7FA` / nền tối `#1A1E28` và đối chiếu mask MV-01)
- **Đối chiếu hình học với mask MV-01 (`322.984 px`, chỉ là mask nhị phân đối chiếu):** `opaque IoU (alpha >= 128) = 0,98513`, `visible IoU (alpha > 0) = 0,95007`; chỉ có `8 px` thuộc mask MV-01 bị `alpha == 0` (cực thấp, không cắt mất ngón tay/tóc/gót giày).
- **Kiểm tra nền tối (`#1A1E28`):** Có **`19.202 px`** biên bán trong suốt mang độ sáng cao (`luma >= 220`, trong đó `17.725 px` có `min(R,G,B) >= 235`), tập trung quanh các sợi tóc mảnh và rìa da/ngón tay do nguồn A-pose vẽ trên nền trắng thuần (gây viền sáng nhẹ kiểu anti-aliasing khi đặt trên nền tối — thấy rõ ở nửa nền tối của bảng cận cảnh). Có `3` điểm ảnh đục rời rạc (`3 px` ở đầu sợi tóc).

---

## 6. Kiểm tra cục bộ 8 vùng (áp dụng phương pháp soi cận cảnh từ báo cáo Codex)

Đã xuất đầy đủ hai bộ ảnh cận cảnh 8 vùng **không nhãn** ([local_crops_unlabeled.png](../../runs/mv-02/20261230-mv02-final/run_apose/visuals/local_crops_unlabeled.png)) và **có nhãn + khớp** ([local_crops_labeled.png](../../runs/mv-02/20261230-mv02-final/run_apose/visuals/local_crops_labeled.png)), kèm bảng toàn thân ([fullbody_overview.png](../../runs/mv-02/20261230-mv02-final/run_apose/visuals/fullbody_overview.png)) và bảng ghép lớp trước/sau ([reassembly_and_diff.png](../../runs/mv-02/20261230-mv02-final/run_apose/visuals/reassembly_and_diff.png)):

1. **Tóc – cổ (`hair_neck`) — *Quan sát trực tiếp*:** Biên `hair` / `face` / `neck` / `torso` tách rõ. Tuy nhiên phần lớn pixel `residual` (`1.344 px`) tập trung ở hai khe tối dưới hàm (giữa đuôi tóc, cổ và cổ áo) cùng `14 px` `disputed` dọc tóc mái–má; trên nền tối thấy viền sáng nhẹ quanh lọn tóc mảnh.
2. **Vai / nách trái nhân vật (`left_shoulder_axilla`, `+x`) & 3. Vai / nách phải (`right_shoulder_axilla`, `-x`) — *Quan sát trực tiếp*:** Ranh giới `upper_arm` – `torso` cắt rất gọn đúng theo đường khoét nách áo sát nách xanh ngọc (`touch = 114 px` trái / `118 px` phải đúng tại khớp vai). **Không xuất hiện hiện tượng tay dính áo** hay bắc cầu qua khe nách.
4. **Khuỷu tay (`elbows`) — *Ước lượng khớp + quan sát biên*:** Hai chấm khớp khuỷu nằm đúng nếp gấp khuỷu tay; mặt cắt thẳng chia `upper_arm` và `forearm` sạch, ngay phía trên mép trên giáp da cẳng tay.
5. **Giáp tay – cổ tay (`bracer_wrist`) — *Ước lượng đồng thuận + quan sát biên*:** Hai khớp cổ tay đạt trạng thái đồng thuận `consensus` giữa MediaPipe, DWPose và ViTPose (`separation = 8,35 px` trái, `4,72 px` phải; `vit_score = 0,966–0,975`). Mặt cắt `forearm` – `hand` nằm gọn ngay mép dưới bao cổ tay da, không cắt lẹm vào giáp tay.
6. **Bàn tay – ngón tay (`fingers`) — *Quan sát trực tiếp*:** Đủ 5 ngón mỗi bàn tay tách sạch khỏi nền trắng và nền tối, `0 px` dính vào tà áo hay đùi (`left_hand_touch_hem_or_thigh = 0`, `right_hand_touch_hem_or_thigh = 0`). Có viền sáng mảnh ~1 px quanh đầu ngón trên nền tối do matting từ nền trắng.
7. **Đai – tà trước / tà sau (`belt_hem`) — *Quan sát trực tiếp + phát hiện lỗi cấu trúc*:**
   - Đường biên `torso` – `belt` – `hem` sắc nét, không có tình trạng `forearm` dính `belt`/`hem` (`0 px`).
   - **Hai điểm cần lưu ý (chưa tách sâu):** (a) túi da hông phải nằm gộp trong `belt`, và (b) **hai chóp tà sau (`y ≈ 905–950`) vẫn gộp trong `hem`**, gây ra vòng lặp che khuất duy nhất `['hem', 'leg']` dù M0.5 đã đo được đảo ngược độ sâu (`depth_delta = -0,0939` và `-0,065`).
   - Hai khớp hông (`left_hip`, `right_hip`) bị tà áo che khuất — hoàn toàn là **ước lượng** (`estimated`), chưa có nhãn kiểm chứng giải phẫu.
8. **Khe chân – gối – ủng (`leg_gap_boots`) — *Quan sát trực tiếp + ước lượng khớp gối*:** Khe hở tự nhiên giữa hai chân sạch hoàn toàn, không bị lấp. Biên `shin` – `boot` bám sát mép cổ ủng da nâu. Tuy nhiên đường cắt ngang gối (chia `thigh`/`shin`) dùng khớp MediaPipe có **độ lệch chiều cao nhẹ giữa hai bên** (`left_knee y = 1074,95` thấp hơn `right_knee y = 1056,41` khoảng `18,5 px`; trong khi DWPose/ViTPose ước lượng hai gối cân bằng hơn quanh `1046–1059`). Không có khớp nào bị đánh dấu `hidden_stability` (`0` khớp ẩn), nhưng khớp hông và khớp gối trên quần tối màu vẫn chỉ là **ước lượng chưa kiểm chứng ground truth**.

---

## 7. Kiểm thử biên, chống ghi đè, chạy tiếp và `unittest`

- **Kiểm thử thực tế trên `run_apose`:**
  - Tạm dừng sau bước 1 (`base`): [part1_pause_after_base.log](../../runs/mv-02/20261230-mv02-final/logs/part1_pause_after_base.log) — tạo checkpoint `state.json` hợp lệ.
  - Chạy đè không có `--resume`: [part2_refuse_overwrite.log](../../runs/mv-02/20261230-mv02-final/logs/part2_refuse_overwrite.log) — từ chối với `FileExistsError` (`EXIT=1`).
  - Chạy tiếp `--resume`: [part3_resume_complete.log](../../runs/mv-02/20261230-mv02-final/logs/part3_resume_complete.log) — bỏ qua `base` (`RESUME OK base`), chạy tiếp bước `2..16` tới hoàn tất.
  - Chạy `--resume` trên lượt đã hoàn tất: [part5_refuse_completed_resume.log](../../runs/mv-02/20261230-mv02-final/logs/part5_refuse_completed_resume.log) — từ chối ghi đè (`EXIT=1`).
- **Bộ `unittest` toàn dự án (`ANALYSIS_DIR=runs/auto/benchmark/geometry-e4597eea`):** **94/94 ca ĐẠT** trong `99,274s` (82 ca nền cũ + 7 ca MV-01 + 5 ca MV-02 mới trong `tests/test_mv02.py` kiểm tra đầu vào sai/thiếu/lệch SHA-256, khứ hồi tọa độ `960×1600 ↔ 2688×1512`, tạm dừng/chạy tiếp/chống ghi đè/không sửa `latest.json`, hạch toán pixel & quy ước trái/phải & tách nền sáng/tối, kiểm kê 8 mô hình CPU). Log đầy đủ: [unittest.log](../../runs/mv-02/20261230-mv02-final/logs/unittest.log).

---

## 8. Bằng chứng trong `runs/mv-02/20261230-mv02-final/`

- **Manifest tổng hợp:** [mv02_manifest.json](../../runs/mv-02/20261230-mv02-final/run_apose/mv02_manifest.json)
- **Ảnh minh họa & cận cảnh:**
  - Toàn thân 4 khung (khớp, sáng, tối, phân lớp): [fullbody_overview.png](../../runs/mv-02/20261230-mv02-final/run_apose/visuals/fullbody_overview.png)
  - Cận cảnh 8 vùng **không nhãn**: [local_crops_unlabeled.png](../../runs/mv-02/20261230-mv02-final/run_apose/visuals/local_crops_unlabeled.png)
  - Cận cảnh 8 vùng **có nhãn & khớp**: [local_crops_labeled.png](../../runs/mv-02/20261230-mv02-final/run_apose/visuals/local_crops_labeled.png)
  - Đối chiếu ghép lớp trước/sau cộng phần dư: [reassembly_and_diff.png](../../runs/mv-02/20261230-mv02-final/run_apose/visuals/reassembly_and_diff.png)
- **Dữ liệu xuất lõi (`export/`):**
  - `foreground_rgba.png`, `alpha.png`, `matting_alpha_raw.png`, `part_map.png`, `unresolved_regions.png`, `residual.png`, `parts_only.png`, `reassembled.png`, `diff_parts_only_vs_fg.png`, `diff_reassembled_vs_fg.png`, `pending_mask.png`, `disputed_mask.png`, `unknown_mask.png`
  - [joints.json](../../runs/mv-02/20261230-mv02-final/run_apose/export/joints.json), [occlusion_and_order.json](../../runs/mv-02/20261230-mv02-final/run_apose/export/occlusion_and_order.json)
  - 18 lớp RGBA (`export/layers/<name>.png`) và 18 mask alpha (`export/layer_masks/<name>_mask.png`)
- **Trạng thái & log cô lập:** `run_apose/pipeline/state.json`, `run_apose/pipeline/01_base.log` .. `16_score.log` và thư mục `logs/`.

---

## 9. Giới hạn hiện tại

1. **Tà sau chưa tách thành `rear_hem` và còn 1 cặp vòng lặp `['hem', 'leg']`:** Vì tà sau ngắn (dừng trên gối), logic `separate_tail` của M0.5 không tách `rear_hem`; nếu xoay đùi về trước/sau sẽ cần xử lý tách `rear_hem` ở bước sau hoặc chỉnh mask trong Studio.
2. **Viền sáng mỏng trên nền tối (white-matte fringe):** `19.202 px` bán trong suốt có `luma >= 220` quanh tóc mảnh và mép da vì nguồn A-pose nằm trên nền trắng; chưa khử màu viền (defringe/color decontamination) trong phạm vi MV-02.
3. **Lệch chiều cao khớp gối trái/phải ~18,5 px trong đường cắt `thigh`/`shin`:** Bước `trial.py` đang dùng trực tiếp khớp gối MediaPipe (`1075` vs `1056`), trong khi DWPose/ViTPose đồng thuận sát hơn quanh `1046–1059`.
4. **Chưa có ground truth giải phẫu cho A-pose:** Toàn bộ kiểm tra ở MV-02 chứng minh tính toàn vẹn ghép lớp (`0 px` sai khác sau cộng phần dư) và quan sát trực quan 8 vùng cận cảnh, không phải điểm IoU giải phẫu đã gán nhãn thủ công.

---

## 10. Đề xuất cho MV-03: Khả năng so sánh với `front` M1

**Đề xuất: ĐỦ ĐIỀU KIỆN mở MV-03 để so sánh có kiểm soát giữa bộ 18 lớp A-pose (MV-02) và bộ 18 lớp `front` M1 chuẩn (`runs/m1/20261229-175700-78967/front`).**

**Căn cứ cụ thể:**
1. **Cấu trúc 18/18 lớp tương thích 1–1 về tên lớp và quy ước trái/phải:** Cả `A-pose` và `front` M1 đều xuất đúng cùng tập 18 lớp giải phẫu, ghép toàn vẹn `0 px` sai khác sau cộng phần dư, tạo nền so sánh song song công bằng theo từng nhóm bộ phận (đầu/tóc, thân/đai/tà, hai cánh tay, hai chân/ủng).
2. **Tư thế A-pose cho thấy ưu thế rõ rệt ở vùng nách, cẳng tay và ngón tay** (`0 px` tay dính áo/tà, tách nách sạch ngay trên đường may áo sát nách, tỷ lệ phần dư rất thấp `0,40%`), rất đáng đem đặt cạnh `front` M1 tại MV-03 để định lượng xem khi thử xoay cánh tay (±25°) A-pose giảm bao nhiêu khe hở/dính biên so với `front`.
3. **Các điểm phải tách bạch khi so sánh ở MV-03 (không được đánh đồng):**
   - So sánh trên **tỷ lệ chuẩn hóa theo từng bộ phận / phần trăm diện tích** thay vì so pixel chồng trực tiếp, vì MV-01 đã xác nhận A-pose có độ phân giải gốc gấp ~2× và thân trên thấp hơn `fixtures/front.png` `3,4%–3,8%`.
   - Ghi nhận rõ hai lỗi cục bộ đã biết của A-pose từ MV-02 (`rear_hem` chưa tách gây vòng lặp `['hem', 'leg']`, lệch nhẹ đường cắt gối trái/phải ~18,5 px và viền sáng tóc trên nền tối) để đánh giá khách quan ưu/nhược điểm với `front` M1 — chưa hợp nhất đa góc và chưa mở M2.
