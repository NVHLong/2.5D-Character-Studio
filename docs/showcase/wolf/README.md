# Từ ảnh ghép nền đen đến nhân vật sói Chibi chớp mắt & vẫy chào trong Godot | Wolf Lab

**WOLF-01 FIX4** · [Tiếng Việt](../wolf-fix4/README.md) · [English](../wolf-fix4/SHOWCASE_EN.md)


[English](SHOWCASE_EN.md)

Một nhân vật chibi không cầm trượng, nằm trên ảnh ghép RGB nền đen (không có alpha), liệu có thể tự tách nền sạch, chia 36 lớp trang phục độc lập, phục dựng vùng bị che, nhắm mắt không lộ đồng tử và mở bàn tay vẫy chào tự nhiên ở 20 fps trên CPU offline?

Đây là kết quả **WOLF-01 (ưu tiên mẫu A quàng khăn đỏ)** trong **2.5D Character Studio · Wolf Lab**. Theo phạm vi ưu tiên, toàn bộ quy trình W01–W05 đã hoàn thiện đầy đủ cho **Mẫu A**; **Mẫu B (áo choàng lót cam)** ở trạng thái **chưa thử** (chưa tính đạt hay lỗi).

![Vòng kết hợp Idle và Vẫy chào của mẫu A — 110 khung, 5.5 giây ở 20 fps](A_combined.gif)

**Điểm đáng chú ý ở vòng lặp 5.5 giây (110 khung · 20 fps):**
- **Chớp mắt 4 pha (mở → khép nửa → nhắm hoàn toàn → mở):** dùng nền da sạch phía sau mắt + đường mi cong vẽ bổ sung theo phối cảnh 3/4, **0 pixel đồng tử lộ khi nhắm**, tóc mái trắng vẫn phủ sắc nét lên mí trên.
- **Tai sói trái/phải giật lệch nhịp** từ gốc tai (có lớp lót đỉnh đầu `head_behind_ears`), không kéo mái tóc.
- **Đuôi sói 3 đốt (`tail_root → tail_mid → tail_tip`)** biến dạng lưới mesh mềm trễ pha, nằm sau tay và áo, có lớp vá gốc đuôi `tail_root`.
- **Vẫy chào tay trái màn hình:** vai nâng → khuỷu gập → đổi sprite sang bàn tay mở trung gian rồi **bàn tay 5 ngón xòe mở đúng thiết kế găng đen hở ngón có ô khoét mu bàn tay** → cổ tay vẫy 2 nhịp → hạ tay êm về nắm tay. Không kéo theo khăn đỏ, túi hông hay đuôi. Hai đế ủng cố định (**trượt gót 0.00 px**).

---

## 1. Ảnh ghép nguồn & Tách nền 2K (W01)

Ảnh nguồn duy nhất là ảnh ghép RGB `2688 × 1512` nền đen (không alpha). Thuật toán tách nền tìm khoảng trống dọc rộng **249 px** giữa hai dáng, dùng **liên thông với biên** (không xóa toàn cục pixel đen nên giữ trọn viền tóc, găng tay đen, áo khoác và ủng đen), đồng thời tách bỏ dấu ngôi sao 4 cánh (`3.797 px`) ở góc dưới phải khỏi mask cơ thể.

![Ảnh ghép nguồn đánh dấu Mẫu A đã xử lý, Mẫu B chưa thử và dấu sao đã loại](sheet_annotated.png)

Mẫu A được cắt giữ nguyên độ phân giải gốc **`830 × 1465` (`scale = 1.0`)**, kiểm tra trên 3 nền trắng, xám và tối:

![Kiểm tra tách nền mẫu A trên nền trắng, xám và tối](A_check_3bg.png)

[Tải ảnh A dạng RGBA](A_rgba.png)

---

## 2. Đối chiếu công bằng với Chibi Lab cũ

Chibi Lab cũ (`processing/preview_chibi.py`) báo lỗi `pose` khi đọc nguyên sheet gốc (do ảnh ghép 2 nhân vật, không có alpha). Sau khi tiền xử lý W01 ra `A_rgba.png`, chạy lại bản cũ trên riêng ảnh A vẫn báo lỗi thật **`pose`** vì bộ cũ tìm cán trượng dài ở bên phải ảnh. Do bản cũ không tạo được chuyển động, ảnh tĩnh có nhãn dưới đây được dùng làm mốc đối chứng:

![Đối chiếu baseline Chibi Lab cũ](baseline_old_chibi.png)

---

## 3. Tách 36 lớp nhìn thấy, 11 lớp phục dựng vùng che & 6 biểu cảm (W02)

### So sánh trước và sau hiệu chỉnh (`auto_v0` → bản hoàn thiện)

Lần tự động đầu tiên (`auto_v0`) chỉ tách được **11 lớp thô** (gộp tai/tóc, gộp mắt vào mặt, gộp khăn, chưa tách tay áo/cẳng tay/găng). Sau bước tinh chỉnh giải phẫu có cấu trúc từ các mốc nội tại (không mã hóa cứng tọa độ mẫu), nhân vật A được tách thành **36 lớp nhìn thấy độc lập** — khi ghép lại khớp **100%** với `A_rgba.png` (**0 pixel thiếu, 0 pixel trùng, 0 sai lệch màu và alpha**).

![So sánh lần tách tự động đầu tiên và bản hoàn thiện 36 lớp](before_after_layers.png)

![Bảng 36 lớp nhìn thấy chi tiết của mẫu A kèm tên và số pixel](layers-board.png)

[Mở thư mục 36 lớp PNG](layers/) · [Xem dữ liệu rig.json](rig.json)

<details>
<summary>Xem bảng chi tiết 36 lớp nhìn thấy (tên, cha, vật liệu, thứ tự che, số pixel, nguồn tạo)</summary>

| STT | Tên lớp | Cha | Vật liệu | Thứ tự che (z) | Số pixel (2K) | Nguồn tạo |
|---:|---|---|---|---:|---:|---|
| 01 | `hair_back` | `head` | `hair` | 5 | 44,395 | `refined_boundary` |
| 02 | `tail` | `hips` | `fur` | 8 | 38,160 | `auto` |
| 03 | `scarf_tail` | `scarf_neck` | `cloth_soft` | 12 | 8,348 | `auto` |
| 04 | `sleeve_R` | `torso` | `cloth_soft` | 16 | 5,080 | `auto` |
| 05 | `forearm_R` | `sleeve_R` | `skin` | 18 | 1,320 | `auto` |
| 06 | `glove_R` | `forearm_R` | `leather` | 20 | 9,341 | `auto` |
| 07 | `thigh_R` | `hips` | `skin` | 24 | 13,596 | `refined_boundary` |
| 08 | `shin_R` | `thigh_R` | `skin` | 26 | 17,068 | `refined_boundary` |
| 09 | `boot_R` | `shin_R` | `leather` | 28 | 39,933 | `auto` |
| 10 | `thigh_L` | `hips` | `skin` | 30 | 4,916 | `refined_boundary` |
| 11 | `thigh_strap_L` | `thigh_L` | `leather` | 32 | 4,714 | `auto` |
| 12 | `shin_L` | `thigh_L` | `skin` | 34 | 18,936 | `refined_boundary` |
| 13 | `boot_L` | `shin_L` | `leather` | 36 | 38,824 | `auto` |
| 14 | `shorts` | `hips` | `apparel_dark` | 40 | 16,498 | `auto` |
| 15 | `shirt_inner` | `torso` | `cloth_soft` | 44 | 16,736 | `auto` |
| 16 | `belt` | `hips` | `metal_rigid` | 48 | 5,235 | `auto` |
| 17 | `jacket_flap_R` | `torso` | `cloth_soft` | 52 | 8,828 | `auto` |
| 18 | `jacket_flap_L` | `torso` | `cloth_soft` | 54 | 10,153 | `auto` |
| 19 | `pouch` | `hips` | `leather` | 58 | 8,635 | `auto` |
| 20 | `sleeve_L` | `torso` | `cloth_soft` | 62 | 21,211 | `refined_boundary` |
| 21 | `forearm_L` | `sleeve_L` | `skin` | 64 | 3,393 | `auto` |
| 22 | `glove_L` | `forearm_L` | `leather` | 66 | 20,756 | `auto` |
| 23 | `scarf_neck` | `torso` | `cloth_soft` | 70 | 18,594 | `auto` |
| 24 | `ear_R` | `head` | `fur` | 74 | 11,501 | `refined_boundary` |
| 25 | `ear_L` | `head` | `fur` | 76 | 26,950 | `refined_boundary` |
| 26 | `face_base` | `head` | `skin` | 80 | 25,298 | `refined_boundary` |
| 27 | `mouth` | `head` | `skin` | 82 | 86 | `auto` |
| 28 | `eye_L_iris` | `head` | `eye` | 84 | 7,507 | `auto` |
| 29 | `eye_L_lash` | `head` | `eye` | 86 | 2,626 | `refined_boundary` |
| 30 | `eye_R_iris` | `head` | `eye` | 88 | 4,114 | `auto` |
| 31 | `eye_R_lash` | `head` | `eye` | 90 | 2,106 | `refined_boundary` |
| 32 | `brow_L` | `head` | `hair` | 92 | 132 | `refined_boundary` |
| 33 | `brow_R` | `head` | `hair` | 94 | 417 | `refined_boundary` |
| 34 | `hair_side_R` | `head` | `hair` | 96 | 10,317 | `refined_boundary` |
| 35 | `hair_side_L` | `head` | `hair` | 98 | 29,386 | `refined_boundary` |
| 36 | `hair_front` | `head` | `hair` | 100 | 122,095 | `refined_boundary` |

</details>

### Phục dựng vùng bị che có giới hạn (`patches/`) & Vẽ bổ sung biểu cảm (`expressions/`)

- **11 lớp phục dựng có giới hạn (`patches/`):** nền da sạch sau mắt (`face_under_eyes`), đỉnh tóc sau gốc tai (`head_behind_ears`), má sau tóc mai (`face_behind_hair`), cổ sau khăn đỏ (`neck_behind_scarf` — cổ bị khăn che hoàn toàn ở ảnh gốc nên không tạo pixel giả trong `layers_visible/`), vai áo khoác sau tay trái (`torso_behind_arm_L`), cổ áo trong sau khăn (`torso_behind_scarf`), gốc đuôi sau hông (`tail_root`), đệm khớp khuỷu & cổ tay trái (`elbow_L_cushion`, `wrist_L_cushion`), và hai cầu nối vi mô chống khe 1 px ở đường chia tóc & gối (`hair_seam_bridge`, `knee_seam_bridge`).
- **6 sprite vẽ bổ sung (siêu lấy mẫu 4× SSAA, lấy bảng màu trực tiếp từ ảnh A):**
  - Mắt khép nửa & nhắm hoàn toàn (`eye_L_half`, `eye_L_closed`, `eye_R_half`, `eye_R_closed`) — **vẽ bổ sung mi cong & mí trên**.
  - Bàn tay mở trung gian & bàn tay 5 ngón xòe vẫy chào (`hand_L_mid`, `hand_L_open`) — **vẽ bổ sung đúng găng tay đen hở ngón có ô khoét mu bàn tay của mẫu A**.

![11 lớp phục dựng vùng bị che có giới hạn](patches-board.png)

![Cận cảnh 3 pha chớp mắt và 3 trạng thái bàn tay vẫy chào](expressions-preview.png)

---

## 4. Hệ xương 34 đốt, 7 lưới mesh mềm & hoạt ảnh 20 fps (W03)

Sơ đồ bên dưới dựng trực tiếp từ `rig.json` thật: **34 xương phân cấp** (cây không chu trình gắn gốc tại đường đế giày), **7 lưới tam giác LBS mềm** (đuôi 3 đốt, đuôi khăn 2 đốt, 2 vạt áo khoác, tóc sau, 2 tóc mai; **0 tam giác lật** trên toàn bộ 230 khung hình), kết hợp **sprite thay thế** cho mắt và bàn tay vẫy chào.

![Sơ đồ 34 xương phân cấp và quan hệ cha-con của mẫu A](rig-board.png)

### Các vòng chuyển động riêng lẻ (20 fps · 50 ms/khung)

| Idle (60 khung · 3.0s · 20 fps) | Vẫy chào (60 khung · 3.0s · 20 fps) |
|---|---|
| ![Idle mẫu A](A_idle.gif) | ![Wave mẫu A](A_wave.gif) |

### Cận cảnh kiểm tra từng chi tiết (20 fps)

| Chớp mắt & giật tai lệch nhịp | Vẫy bàn tay mở & áo khoác / khăn | Đuôi 3 đốt trễ pha sau áo & tay |
|---|---|---|
| ![Cận mắt và tai](A_closeup_eyes_ears.gif) | ![Cận tay và áo](A_closeup_hand_coat.gif) | ![Cận đuôi](A_closeup_tail.gif) |

### Kiểm tra khung then chốt trên hai nền tối và sáng

![Kiểm tra 6 khung then chốt trên nền tối và nền sáng](keyframes_2bg.png)

---

## 5. Xem trong Godot Studio · Chế độ Wolf Lab (W04)

Chế độ **Wolf Lab** đã được tích hợp vào `godot/studio/surface_preview.gd` trong bản phát triển: hỗ trợ nhập `sheet.png`, mặc định hiển thị A, chọn từng lớp trong 36 lớp theo manifest động, bật/tắt khung xương, chuyển giữa **Kết hợp (110f) / Idle (60f) / Vẫy chào (60f)** ở 20 fps và tua từng khung. Nút chuyển **A / B** tự động ẩn vì mới triển khai A. **Hình thức phát:** khung hình được dựng sẵn trên CPU từ hệ xương phân cấp và lưới mesh mềm rồi phát trực tiếp trong Godot cùng lớp khung xương overlay.

![Giao diện Godot Studio chế độ Wolf Lab ở khung 26/60 đang vẫy chào có bật khung xương](studio.png)

---

## 6. Số liệu thực đo & Giới hạn

- **Số lớp & xương thực đo (Mẫu A):** `36` lớp nhìn thấy (`0` thiếu, `0` trùng, `0` sai màu/alpha), `11` lớp phục dựng vùng che, `6` sprite biểu cảm/tay vẽ bổ sung, `34` xương phân cấp, `7` lưới mesh mềm.
- **Số khung & chất lượng:** `Idle` 60 khung (3.0s), `Wave` 60 khung (3.0s), `Combined` 110 khung (5.5s), tất cả ở **20 fps (`50 ms/khung`, lặp vô hạn)**; `0` tam giác lật; trượt gót **`0.00 px`**; chênh lệch đường nối vòng lặp trung bình `< 2.0/255`.
- **Phạm vi & giới hạn:**
  - **Mẫu B (áo choàng lót cam):** `chưa thử` theo phạm vi ưu tiên A trước; chưa có chuyển trang phục hay GIF hai mẫu đồng bộ.
  - Mắt nhắm/khép nửa và bàn tay mở/trung gian là **phần vẽ bổ sung** bằng thuật toán vector 4× SSAA theo bảng màu trích từ mẫu A.
  - Khu vực sau gốc tai, cổ sau khăn, vai áo sau tay trái và gốc đuôi là phục dựng nội suy có giới hạn từ chất liệu lân cận, không có ảnh mặt sau thật.
  - Studio Wolf Lab phát các khung đã dựng sẵn trên CPU cùng xương overlay, chưa điều khiển kéo xương tương tác thời gian thực trong viewport.
