# Báo cáo hoàn thành M2-03 · Sửa chuyển tiếp, Cổng chặn nghiệm thu & Hồi quy chạy thật trên `front` (Godot 4.7.2)

- **Trạng thái:** `CHỜ DUYỆT`
- **Ngày cập nhật:** 2026-12-30
- **Phiên bản đầu ra mới (tách biệt hoàn toàn khỏi lần chạy trước):** [runs/m2-03/20261230-m2-03-fix1/run_1](file:///d:/2.5D-Character-Studio/runs/m2-03/20261230-m2-03-fix1/run_1)
- **Phiên bản trước (giữ nguyên bất biến để đối chứng):** [runs/m2-03/20261230-m2-03-final/run_1](file:///d:/2.5D-Character-Studio/runs/m2-03/20261230-m2-03-final/run_1)
- **Nguồn đầu vào bất biến:**
  - Manifest M2-02: [m2_02_manifest.json](file:///d:/2.5D-Character-Studio/runs/m2-02/20261230-m2-02-final/run_1/m2_02_manifest.json) (`SHA-256 = ec29dbacdd425ee48f8e13c4db32d732822f97ef0228050b56777c998b984ec1`)
  - Môi trường dựng GPU thật: **Godot Engine v4.7.2.stable.official** (`OpenGL API 3.3.0 - Compatibility - Intel(R) Iris(R) Xe Graphics`), khung mở rộng tỷ lệ `1:1` **`680×935`** (`rig_origin_offset = (158, 24)`), khung tham chiếu lớn hơn **`808×1063`**.

---

## 1. Tóm tắt 4 hạng mục sửa lỗi theo phiếu review M2-03 của Codex

1. **Triệt tiêu hoàn toàn cú giật tay phải khi chuyển tiếp về `idle` & làm mượt điểm nối gối `weight_shift`:**
   - **Nguyên nhân gốc đã khắc phục:** Ở bản `run_1`, 3 clip `idle`, `arm_raise`, `weight_shift` có tập track xương khác nhau (`idle` thiếu `pelvis:position`, `hand` và 6 track chân; `arm_raise`/`weight_shift` thiếu `right_shoulder`, `right_forearm`...). Trong `AnimationMixer` của Godot 4, `AnimationPlayer.play(next, 0.25)` chỉ crossfade các track có mặt ở **cả hai clip**; track nào chỉ có ở clip đích sẽ nhảy tức thời ở bước đầu (`step 79` @30fps / `step 157` @60fps), gây cú giật `right_hand` tới `9.748 px` @30fps và `8.491 px` @60fps.
   - **Sửa triệt để:** Thống nhất chính xác **cùng một bộ 21 track cục bộ (`UNIFIED_21_TRACKS`)** trên cả 3 clip trong [m2_03_anim.py](file:///d:/2.5D-Character-Studio/processing/m2_03_anim.py) (giữ giá trị nghỉ chính xác cho xương không chuyển động trong clip đó) và kiểm tra tính đồng nhất 21 track ngay từ lúc `validate_animation_specs`.
   - **Làm mượt điểm nối gối `weight_shift`:** Thay công thức `dy` cũ chạm kỳ dị chân thẳng `dy=0` + khúc gãy `blend = min(1, hypot/0.8)` bằng thế chùng gối mềm liên tục $C^\infty$ (`dy = 1.4 + 2.0*(0.5 - 0.5*cos(2w))`, `dx = 4.5*sin(w)`), đồng thời xoay đối trọng hai cánh tay theo chiều mở nhẹ ra ngoài để triệt tiêu **0 px** tay chạm mép thân.
   - **Kết quả đo thực tế (30 & 60 fps, `AnimationPlayer.play(clip, 0.25)` thật, đồng bộ mốc thời gian `t=0.60s` và `t=2.60s`, đầy đủ trace từng bước và bộ 3 khung `k-1, k, k+1`):**
     - `idle → arm_raise → idle`: cửa sổ quay về `idle` giảm từ **`4.678 px`** (`run_1` 60fps, `right_hand`) xuống **`0.835 px`** @60fps (`1.075 px` @30fps); trace `right_hand` quanh `step 155..161` liên tục `[0.229, 0.229, 0.229, 0.182, 0.171, 0.523, 0.453] px` (hết hẳn giật ngược chiều).
     - `idle → weight_shift → idle`: max toàn chuỗi giảm từ **`9.748 px`** (`run_1` 30fps) / **`8.491 px`** (`run_1` 60fps) xuống **`4.892 px`** @30fps / **`2.329 px`** @60fps (`right_shin` duỗi mượt trong blend 0.25s; trace `right_hand` quanh `step 155..161` liên tục `[0.212, 0.212, 0.311, 1.506, 1.442, 1.445, 1.363] px`).
     - Điểm nối vòng `weight_shift` đo **vận tốc có dấu 4 bước** quanh điểm nối (60 fps): từ `[+10.05, +10.05, +41.41, +41.41] °/s` (giật `4.1×`) thành `left_shin: [+6.12, +6.12, +10.59, +10.59] °/s` và `right_shin: [+10.65, +10.65, +6.15, +6.15] °/s`, trượt chân 10 vòng **`0.0025 px`**.

2. **Chặn nghiệm thu fail-closed khi có bất kỳ lỗi nào & không giữ trạng thái cũ trên đĩa:**
   - Mở rộng `validate_runtime_animation_report` kiểm tra chặt cả 3 clip 30/60 fps, vận tốc có dấu 4 bước, và **toàn bộ `transitions`** (cả chỉ số tổng ở tầng gốc lẫn nhánh `fps_30`/`fps_60`, bước nhảy xương, trượt chân, tam giác lật/suy biến, trace từng bước).
   - Bổ sung cổng nghiệm thu tổng `validate_m2_03_complete_evaluation` kiểm tra toàn bộ: `manual_reset_diff == 0`, ảnh lặp vòng 1→10 / phát vs tua / 30 vs 60 fps `== 0`, `max_expanded_border_clip == 0`, khung lớn hơn `808×1063` `0 px`, đủ PNG & bộ ba khung xấu nhất `k-1, k, k+1` (báo `missing_transition_pngs` rõ ràng, không văng `IndexError`), đủ ca âm, hồi quy 39+25 đạt, chất lượng động trực tiếp đạt, và toàn bộ 38 tệp bảo vệ không đổi hash.
   - Khi bất kỳ bước nào thất bại, `finalize_m2_03_after_godot` **ghi đè ngay `status = "failed_validation"` cùng `validation_errors` xuống `m2_03_manifest.json`** trước khi ném lỗi, và CLI [m2_03_anim_front.py](file:///d:/2.5D-Character-Studio/scripts/m2_03_anim_front.py) thoát mã khác `0` (`exit 1`).
   - Đã thêm unit test + test CLI trực tiếp trong [test_m2_03.py](file:///d:/2.5D-Character-Studio/tests/test_m2_03.py) tái hiện đúng **`fault2.py` của Codex** (`transitions.idle_weight_idle.total_flipped_triangles = 17, max_foot_slip_px = 99.0`) và ca **thiếu ảnh chuyển tiếp**: cả hai đều thoát khác 0, in rõ nguyên nhân lên `stderr`, không `IndexError`, và cập nhật manifest thành `failed_validation`.

3. **Chạy thật lại hồi quy M2-02 (39 pose + 25 khung Codex) trên bản sao M2-03 & đo trực tiếp chất lượng động:**
   - Thêm chế độ `--run-m202-regression` trong [m2_03_anim_front.gd](file:///d:/2.5D-Character-Studio/godot/m2_03_anim_front.gd) kết xuất thực **64 khung GPU** (`39` pose M2-02 + `25` khung quét hai tay Codex trên `B_axilla_C_rear_hem`, nhánh lọc viền đùi TẮT mặc định) trực tiếp trên bundle sao chép của M2-03 và đo lại bằng **đúng cùng mask & mẫu số** với M2-02 (tách rõ cột **số đo mới M2-03** và **số kế thừa M2-02** trong Bảng 4: khớp `0 px` sai lệch trên mọi nhóm khớp và 25 khung quét).
   - Bổ sung đo trực tiếp trong khi hoạt ảnh đang chạy (Bảng 3):
     - **Hở đường ghép khớp đang di chuyển** (dùng `Transform2D` sống từ Godot trên toàn bộ 25 khung vòng lặp): `arm_raise` cổ tay trái max `15 px` / phải `9 px`, khuỷu trái `6 px` / phải `5 px`; `weight_shift` gối trái `6 px` / phải `5 px`, cổ tay `1 px`.
     - **Xuyên lớp GPU (`group_occlusion`):** tách từng nhóm `left_arm`, `right_arm`, `torso`, `left_leg`, `right_leg` ở 4 khung đỉnh (`idle_mid`, `arm_raise_peak`, `weight_shift_left`, `weight_shift_right`) → **`+0 px`** tay–thân ngoài hốc vai và **`+0 px`** giao hai chân trên cả 4 khung.
     - **Vùng bảo vệ theo xương chuyển động:** lõi `face` di chuyển theo `head` (~`1740–1747 px`) và vùng hoa văn ngực `torso` di chuyển theo `torso` (~`7854–7880 px`) đều có **`0 px` bị ghi đè** trên cả 4 khung đỉnh.

4. **Biện pháp giữ bất biến & kiểm định toàn bộ kho:**
   - Toàn bộ **38/38 tệp nguồn, cảnh cũ (`m1`, `m1_mesh`, `m2_rig_front`, `m2_02_rig_front`, `studio`), `latest.json`, `mv-05`, `m2-01`, `m2-02`, và bản `runs/m2-03/20261230-m2-03-final/run_1` trước đó** đều không thay đổi (`all_protected_files_unchanged = true`).
   - Chưa mở M2-04, chưa commit.

---

## 2. Số liệu định lượng tự động sinh từ `m2_03_manifest.json` (nguyên văn từ `m2_03_tables.md`)

### Bảng 1. Chạy liên tục 10 vòng bằng `AnimationPlayer` (không reset giữa vòng, 30 & 60 fps, vận tốc có dấu 4 bước quanh điểm nối)

| Clip (thời lượng) | Vòng 30/60 | Trôi vòng 1→10 (xương 30/60 · RGBA) | Phát vs Tua (xương · RGBA) | 30 vs 60 fps (xương · RGBA) | Trượt chân max (30/60) | Vận tốc CÓ DẤU 4 bước quanh điểm nối 60 fps (`°/s`) | Lật / Suy biến / Cắt |
|---|---:|---|---:|---:|---:|---|---:|
| `idle` (2.4s) | 10 / 10 | 0.0/0.0 px · 0 px | 0.0 px · 0 px | 0.0 px · 0 px | 0.0 / 0.0 px | `torso`: `[+1.83, +1.83, +1.83, +1.83]` (Mượt) | 0 / 0 / 0 |
| `arm_raise` (2.0s) | 10 / 10 | 0.0/0.0 px · 0 px | 0.0 px · 0 px | 0.0 px · 0 px | 0.0 / 0.0 px | `left_upper_arm`: `[+2.46, +2.46, -2.46, -2.46]` (Mượt) | 0 / 0 / 0 |
| `weight_shift` (2.4s) | 10 / 10 | 0.0/0.0 px · 0 px | 0.0 px · 0 px | 0.0 px · 0 px | 0.0025 / 0.0025 px | `left_shin`: `[+6.12, +6.12, +10.59, +10.59]` · `right_shin`: `[+10.65, +10.65, +6.15, +6.15]` (Mượt) | 0 / 0 / 0 |

### Bảng 2. Chuyển tiếp `AnimationPlayer` (`blend = 0.25s`, 30 & 60 fps — Trước vs Sau sửa 21 track thống nhất), Đặt lại thủ công & Đối chứng `B_full`

| Kịch bản | Trước sửa (`run_1`) | Sau sửa · Max toàn chuỗi 30 / 60 fps | Sau sửa · Max cửa sổ về `idle` 30 / 60 fps (`t`, xương) | Trượt chân max | Lật / Suy biến / Cắt | Bộ 3 khung xấu nhất (`k-1,k,k+1`) |
|---|---:|---:|---|---:|---:|---|
| `idle → arm_raise → idle` | `30fps`: 5.931 px · `60fps`: 4.678 px | **5.93 / 2.967 px** (`left_hand`) | **1.075 / 0.835 px** (`t=2.85s`, `left_hand`) | 0.0 px | 0 / 0 / 0 | Đủ 30 & 60 fps (`step 33` / `64`) |
| `idle → weight_shift → idle` | `30fps`: 9.748 px · `60fps`: 8.491 px | **4.892 / 2.329 px** (`right_shin`) | **4.892 / 2.329 px** (`t=2.6333s`, `right_shin`) | 0.792 px | 0 / 0 / 0 | Đủ 30 & 60 fps (`step 80` / `158`) |
| Đặt lại thủ công (`Manual Reset`) | 0 px | 0.0 / 0.0 px | Khớp byte-for-byte `M2-02 rest_0.png`: **`0 px`** | 0.0 px | 0 / 0 / 0 | — |
| Đối chứng `B_full` vs `B_axilla_C_rear_hem` | — | Khác biệt giữa vòng (`idle`/`arm`/`weight`): `163` / `0` / `507 px` | Giữ cấu hình cố định, không đổi biến thể khi chạy | — | 0 / 0 / 0 | — |

### Bảng 3. Đo chất lượng động trực tiếp trong M2-03 (Hở khớp di chuyển, Xuyên lớp GPU, Vùng bảo vệ theo xương)

| Hạng mục đo trực tiếp | Khung / Chuỗi đo | Chỉ số đo được | Ngưỡng & Kết luận |
|---|---|---|---|
| Hở đường ghép khớp ĐANG DI CHUYỂN (`arm_raise`) | Toàn bộ 25 khung vòng lặp (dùng `Transform2D` sống từ Godot) | `left_elbow` max `6 px` (mẫu `202 px`, `t=1.1667s`), `left_wrist` max `15 px` (mẫu `210 px`, `t=1.0s`), `right_elbow` max `5 px` (mẫu `224 px`, `t=1.1667s`), `right_wrist` max `9 px` (mẫu `200 px`, `t=1.0833s`) | Đạt (cổ tay `<= 20 px`, khuỷu/gối `<= 35 px`) |
| Hở đường ghép khớp ĐANG DI CHUYỂN (`weight_shift`) | Toàn bộ 25 khung vòng lặp (dùng `Transform2D` sống từ Godot) | `left_knee` max `6 px` (mẫu `376 px`, `t=1.1s`), `left_wrist` max `1 px` (mẫu `213 px`, `t=0.7s`), `right_knee` max `5 px` (mẫu `344 px`, `t=1.0s`), `right_wrist` max `1 px` (mẫu `201 px`, `t=1.7s`) | Đạt (cổ tay `<= 20 px`, khuỷu/gối `<= 35 px`) |
| Xuyên lớp GPU (`idle_mid`) | Tách nhóm `left_arm`, `right_arm`, `torso`, `left_leg`, `right_leg` | Tay–thân ngoài hốc vai (trái/phải): `0/0 px` (phát sinh mới so với nghỉ: **`+0 px`**) · Giao hai chân: `0 px` (mới: **`+0 px`**) | Đạt (`<= 25 px` mới) |
| Xuyên lớp GPU (`arm_raise_peak`) | Tách nhóm `left_arm`, `right_arm`, `torso`, `left_leg`, `right_leg` | Tay–thân ngoài hốc vai (trái/phải): `0/0 px` (phát sinh mới so với nghỉ: **`+0 px`**) · Giao hai chân: `0 px` (mới: **`+0 px`**) | Đạt (`<= 25 px` mới) |
| Xuyên lớp GPU (`weight_shift_left`) | Tách nhóm `left_arm`, `right_arm`, `torso`, `left_leg`, `right_leg` | Tay–thân ngoài hốc vai (trái/phải): `0/0 px` (phát sinh mới so với nghỉ: **`+0 px`**) · Giao hai chân: `0 px` (mới: **`+0 px`**) | Đạt (`<= 25 px` mới) |
| Xuyên lớp GPU (`weight_shift_right`) | Tách nhóm `left_arm`, `right_arm`, `torso`, `left_leg`, `right_leg` | Tay–thân ngoài hốc vai (trái/phải): `0/0 px` (phát sinh mới so với nghỉ: **`+0 px`**) · Giao hai chân: `0 px` (mới: **`+0 px`**) | Đạt (`<= 25 px` mới) |
| Vùng bảo vệ THEO XƯƠNG (`idle_mid`) | Lõi `face` theo `head` & hoa văn ngực `torso` theo `torso` | Mặt: ghi đè **`0 / 1747 px`** · Hoa văn ngực: ghi đè **`0 / 7880 px`** | Đạt (`0 px` ghi đè) |
| Vùng bảo vệ THEO XƯƠNG (`arm_raise_peak`) | Lõi `face` theo `head` & hoa văn ngực `torso` theo `torso` | Mặt: ghi đè **`0 / 1743 px`** · Hoa văn ngực: ghi đè **`0 / 7868 px`** | Đạt (`0 px` ghi đè) |
| Vùng bảo vệ THEO XƯƠNG (`weight_shift_left`) | Lõi `face` theo `head` & hoa văn ngực `torso` theo `torso` | Mặt: ghi đè **`0 / 1741 px`** · Hoa văn ngực: ghi đè **`0 / 7854 px`** | Đạt (`0 px` ghi đè) |
| Vùng bảo vệ THEO XƯƠNG (`weight_shift_right`) | Lõi `face` theo `head` & hoa văn ngực `torso` theo `torso` | Mặt: ghi đè **`0 / 1740 px`** · Hoa văn ngực: ghi đè **`0 / 7860 px`** | Đạt (`0 px` ghi đè) |

### Bảng 4. Hồi quy chạy thật trên bản sao M2-03 (39 pose + 25 khung Codex) so với số kế thừa M2-02 (cùng mask & mẫu số)

| Hạng mục hồi quy (`B_axilla_C_rear_hem`, lọc viền TẮT) | Số đo MỚI chạy trên bản sao M2-03 | Số kế thừa tham chiếu từ M2-02 | Sai khác & Trạng thái |
|---|---:|---:|---|
| Nhóm khuỷu (6 pose) · Tổng dải cũ / Tổng đường ghép sống | `118 px` / `18 px` (khớp M2-01: `51 px`) | `118 px` / `18 px` (khớp M2-01: `51 px`) | Chênh `+0 px` · Đạt |
| Nhóm cổ tay (6 pose) · Tổng dải cũ / Tổng đường ghép sống | `187 px` / `68 px` (khớp M2-01: `80 px`) | `187 px` / `68 px` (khớp M2-01: `80 px`) | Chênh `+0 px` · Đạt |
| Nhóm gối (6 pose) · Tổng dải cũ / Tổng đường ghép sống | `158 px` / `15 px` (khớp M2-01: `33 px`) | `158 px` / `15 px` (khớp M2-01: `33 px`) | Chênh `+0 px` · Đạt |
| `dual_arm_combo` · Tổng 4 khớp / Cổ tay sống (trái·phải) | `695 px` / `14·8 px` | `695 px` / `14·8 px` | Khớp hoàn toàn · Đạt |
| Quét 25 khung Codex (`sym` / `peak vs combo` / `return` / `clip` / `lật`) | `0` / `0` / `0` / `0` / `0` | `0` / `0` / `0` / `0` / `0` | Pixel cứu ngoài khung cũ: `5763 px` · Đạt |
| Toàn vẹn ảnh nghỉ & lưới 39 pose (M2-03 chạy mới) | Sai opaque `0 px`, trôi chu trình `0 px`, lật/suy biến/cắt `0/0/0`, rò tóc–mặt `0 px` | `0 px`, `0 px`, `0/0/0`, `0 px` | `all_passed = True` |

### Bảng 5. Tách viền di chuyển vs vệt đứng yên, Nhánh lọc viền tùy chọn, Khung lớn hơn & Ca âm bắt lỗi

| Hạng mục kiểm định | Đo lường cụ thể | Kết quả |
|---|---|---|
| Tách vệt đứng yên vs viền sáng di chuyển | `residual_uncertain` đứng yên vs viền sáng vùng đùi trên nền tối | Đứng yên: `111 px` (bất định gốc) · Viền sáng di chuyển vùng đùi (Mặc định → Bật nhánh lọc tùy chọn): `weight_shift` `1666→1107 px`, `thigh_abduct` `1570→1058 px` (mặc định nghỉ 0° sai `0 px`) |
| Khung tham chiếu lớn hơn `808×1063` (tỷ lệ `1:1`) | 4 khung đỉnh clip | Pixel lọt ngoài khung `680×935`: **`0 px`** (`all_zero = True`) |
| Ca âm tự động trong Godot & Validator | Thiếu track, sai đường dẫn xương, clip rỗng, nhảy điểm lặp | Bắt đủ **4/4**: `neg_empty_clip` (`empty_clip:idle`), `neg_invalid_bone_path` (`invalid_bone_path:root/pelvis/nonexistent_bone`), `neg_loop_jump` (`loop_jump_rot:arm_raise`), `neg_missing_track` (`missing_required_track:arm_raise:left_hand`) |

---

## 3. Bằng chứng trực quan, trace từng bước & bộ ba khung xấu nhất

- **4 bảng ảnh đối chứng tỷ lệ `1:1` (đã tự kiểm định thị giác):**
  1. Dải một vòng lặp đầy đủ (`idle`, `arm_raise`, `weight_shift`): [m2_03_clips_full_loop_contact_sheet.png](file:///d:/2.5D-Character-Studio/runs/m2-03/20261230-m2-03-fix1/run_1/visuals/m2_03_clips_full_loop_contact_sheet.png)
  2. Chuyển tiếp `blend = 0.25s` & đối chứng `B_full` vs `B_axilla_C_rear_hem`: [m2_03_transitions_and_B_vs_BC_sheet.png](file:///d:/2.5D-Character-Studio/runs/m2-03/20261230-m2-03-fix1/run_1/visuals/m2_03_transitions_and_B_vs_BC_sheet.png)
  3. Cận cảnh cổ tay động, tách `111 px` residual đứng yên vs viền sáng đùi (nhánh tắt/bật) & đế ủng bám sàn: [m2_03_wrist_thigh_fringe_and_worst_cases.png](file:///d:/2.5D-Character-Studio/runs/m2-03/20261230-m2-03-fix1/run_1/visuals/m2_03_wrist_thigh_fringe_and_worst_cases.png)
  4. **Bộ ba khung bước lớn nhất `(k-1, k, k+1)` & cửa sổ quay về `idle` `(r-1, r, r+1)` ở 60 fps:** [m2_03_transition_worst_step_triplets.png](file:///d:/2.5D-Character-Studio/runs/m2-03/20261230-m2-03-fix1/run_1/visuals/m2_03_transition_worst_step_triplets.png)
- **5 ảnh động GIF xem nhanh:**
  - [preview_idle.gif](file:///d:/2.5D-Character-Studio/runs/m2-03/20261230-m2-03-fix1/run_1/visuals/preview_idle.gif) · [preview_arm_raise.gif](file:///d:/2.5D-Character-Studio/runs/m2-03/20261230-m2-03-fix1/run_1/visuals/preview_arm_raise.gif) · [preview_weight_shift.gif](file:///d:/2.5D-Character-Studio/runs/m2-03/20261230-m2-03-fix1/run_1/visuals/preview_weight_shift.gif) · [preview_trans_idle_arm_idle.gif](file:///d:/2.5D-Character-Studio/runs/m2-03/20261230-m2-03-fix1/run_1/visuals/preview_trans_idle_arm_idle.gif) · [preview_trans_idle_weight_idle.gif](file:///d:/2.5D-Character-Studio/runs/m2-03/20261230-m2-03-fix1/run_1/visuals/preview_trans_idle_weight_idle.gif)
- **Trace từng bước chuyển tiếp 30 & 60 fps + ảnh `worst_prev/step/next.png` & `return_worst_prev/step/next.png`:**
  - `idle → arm_raise → idle`: [fps_30/transition_step_trace.json](file:///d:/2.5D-Character-Studio/runs/m2-03/20261230-m2-03-fix1/run_1/godot_anim/transitions/idle_arm_idle/fps_30/transition_step_trace.json) · [fps_60/transition_step_trace.json](file:///d:/2.5D-Character-Studio/runs/m2-03/20261230-m2-03-fix1/run_1/godot_anim/transitions/idle_arm_idle/fps_60/transition_step_trace.json)
  - `idle → weight_shift → idle`: [fps_30/transition_step_trace.json](file:///d:/2.5D-Character-Studio/runs/m2-03/20261230-m2-03-fix1/run_1/godot_anim/transitions/idle_weight_idle/fps_30/transition_step_trace.json) · [fps_60/transition_step_trace.json](file:///d:/2.5D-Character-Studio/runs/m2-03/20261230-m2-03-fix1/run_1/godot_anim/transitions/idle_weight_idle/fps_60/transition_step_trace.json)

---

## 4. Lệnh kiểm chứng thực tế & kết quả

| Bước kiểm chứng | Lệnh thực thi | Kết quả |
|---|---|---|
| 1. Dựng bundle 21 track | `.venv\Scripts\python.exe scripts/m2_03_anim_front.py --out-dir runs/m2-03/20261230-m2-03-fix1/run_1 --prepare-only` | `exit 0` (3 clip × 21 track, bảo vệ 38 tệp: `True`) |
| 2. Chạy bộ hoạt ảnh GPU Godot | `D:\Godot_v4.7.2-stable_win64_console.exe --path d:\2.5D-Character-Studio\godot --rendering-driver opengl3 res://m2_03_anim_front.tscn -- ...\run_1\bundle --run-anim-suite ...\godot_anim` | `exit 0` · `M2_03_ANIM_OK` (0 cảnh báo/rò rỉ) |
| 3. Hồi quy chạy thật 39+25 Godot | `... res://m2_03_anim_front.tscn -- ...\run_1\bundle --run-m202-regression ...\godot_regression` | `exit 0` · `M2_03_REGRESSION_OK 64` |
| 4. Khung tham chiếu lớn `808×1063` | `... res://m2_03_anim_front.tscn -- ...\run_1\bundle --verify-ref-margin ...\godot_ref_margin` | `exit 0` · `M2_03_REF_MARGIN_OK 4` |
| 5. Kiểm tra UI cảnh M2-03 | `... res://m2_03_anim_front.tscn -- ...\run_1\bundle --check-ui` | `exit 0` · `M2_03_UI_OK` |
| 6. Đối soát cổng nghiệm thu | `.venv\Scripts\python.exe scripts/m2_03_anim_front.py --out-dir runs/m2-03/20261230-m2-03-fix1/run_1 --verify-godot-only` | `exit 0` · `status = completed_godot_verified` |
| 7. Chống ghi đè thư mục | Chạy lại `--prepare-only` vào `runs/m2-03/20261230-m2-03-fix1/run_1` | `REFUSE_EXIT=1` (từ chối ghi đè) |
| 8. Unit + CLI fault2 test M2-03 | `$env:PYTHONUTF8="1"; .venv\Scripts\python.exe -m unittest tests.test_m2_03 -v` | **`5/5 OK`** (`6.96s`, gồm `fault2` & thiếu ảnh) |
| 9. Toàn bộ `unittest` kho | `$env:ANALYSIS_DIR="runs/auto/benchmark/geometry-e4597eea"; .venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py"` | **`128/128 OK`** (`168.82s`, không cần `PYTHONUTF8=1`) |

---

## 5. Kiểm kê tệp bàn giao & mã băm SHA-256

| Tệp bàn giao | SHA-256 |
|---|---|
| [processing/m2_03_anim.py](file:///d:/2.5D-Character-Studio/processing/m2_03_anim.py) | `15A32DCD2F8F1DE28741FD943C08CFD740AE1F90C42146C6243322C0C4C218A6` |
| [scripts/m2_03_anim_front.py](file:///d:/2.5D-Character-Studio/scripts/m2_03_anim_front.py) | `FA2ED4253BBEDEE030984C636AA984929D2A8366C921987462CC2D903FBB9453` |
| [godot/m2_03_anim_front.gd](file:///d:/2.5D-Character-Studio/godot/m2_03_anim_front.gd) | `E6962C6714B9F80105448DB2466E4710C1AA9078EBE148A705D7BEDD93178AE1` |
| [godot/m2_03_anim_front.tscn](file:///d:/2.5D-Character-Studio/godot/m2_03_anim_front.tscn) | `CD3F15A1438D9F2ED3CA2A566558A5D8B15711D5785F455624FA3746993E540B` |
| [tests/test_m2_03.py](file:///d:/2.5D-Character-Studio/tests/test_m2_03.py) | `E0C0A4F183F16A820162A4A24071334890D9F4AEBA52424AB83FF2AE4B876A4A` |
| [runs/m2-03/20261230-m2-03-fix1/run_1/m2_03_manifest.json](file:///d:/2.5D-Character-Studio/runs/m2-03/20261230-m2-03-fix1/run_1/m2_03_manifest.json) | `AC69447CF4740B49033ADC46669878B1D9CECAC304154D6C4EA01E58DFAB25C1` |
| [runs/m2-03/20261230-m2-03-fix1/run_1/m2_03_tables.md](file:///d:/2.5D-Character-Studio/runs/m2-03/20261230-m2-03-fix1/run_1/m2_03_tables.md) | `7172A7EF6765115BAEAF5C02706DED3BDAFB513CE7691F4A96F87EDD3BEAE03C` |
| [runs/m2-03/20261230-m2-03-fix1/run_1/bundle/m2_03_animations.tres](file:///d:/2.5D-Character-Studio/runs/m2-03/20261230-m2-03-fix1/run_1/bundle/m2_03_animations.tres) | `B83D986C0C0FF93F0ACAFAD256CD0AA81D080802B0C58950071E0ADE5C52CC02` |
| [runs/m2-03/20261230-m2-03-fix1/run_1/bundle/anim_clips.json](file:///d:/2.5D-Character-Studio/runs/m2-03/20261230-m2-03-fix1/run_1/bundle/anim_clips.json) | `F9426B56EFE363C5F5FCEDA5DD61B6B71EB7ED3F540029E7E9CA55B9C6B3E57D` |
| [m2_03_clips_full_loop_contact_sheet.png](file:///d:/2.5D-Character-Studio/runs/m2-03/20261230-m2-03-fix1/run_1/visuals/m2_03_clips_full_loop_contact_sheet.png) | `9483AD5B0D2D14C31F877C4CAE375CF2D945E514DFDE9BBE61F30573898F844B` |
| [m2_03_transitions_and_B_vs_BC_sheet.png](file:///d:/2.5D-Character-Studio/runs/m2-03/20261230-m2-03-fix1/run_1/visuals/m2_03_transitions_and_B_vs_BC_sheet.png) | `66B65A01A96CE66B7B14530C021F375785F918C7565EB2B3B99785D11C118A20` |
| [m2_03_wrist_thigh_fringe_and_worst_cases.png](file:///d:/2.5D-Character-Studio/runs/m2-03/20261230-m2-03-fix1/run_1/visuals/m2_03_wrist_thigh_fringe_and_worst_cases.png) | `A83F2218A6F4655D1B6890BF1079A40B6471A32B806F442670DFEB98B6508E0E` |
| [m2_03_transition_worst_step_triplets.png](file:///d:/2.5D-Character-Studio/runs/m2-03/20261230-m2-03-fix1/run_1/visuals/m2_03_transition_worst_step_triplets.png) | `A2D4213A8EA976B2D94A60C2D3296D341AEC8964A5903FCFC041E754C356D50C` |
