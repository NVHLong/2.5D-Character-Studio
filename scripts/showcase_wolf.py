"""WOLF-01 · W05: Assemble bilingual showcase (`docs/showcase/wolf/`), verify links/GIFs,
strip any local machine paths, and package `docs/showcase/Wolf-Lab.zip`.
"""

from __future__ import annotations

import json
import re
import shutil
import zipfile
from pathlib import Path
from typing import Dict, List

from PIL import Image, ImageDraw

import sys
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from processing.wolf_w01 import _load_font, sha256_file

RUN_DIR = ROOT / "runs/wolf-lab/v1"
SHOWCASE_DIR = ROOT / "docs/showcase/wolf"
ZIP_PATH = ROOT / "docs/showcase/Wolf-Lab.zip"


def _make_annotated_sheet(src_sheet: Path, out_path: Path) -> None:
    im = Image.open(src_sheet).convert("RGB")
    tw = 1344
    th = int(round(im.height * tw / float(im.width)))
    im = im.resize((tw, th), Image.Resampling.LANCZOS)
    hdr = 54
    card = Image.new("RGB", (tw, th + hdr), (11, 19, 32))
    card.paste(im, (0, hdr))
    dr = ImageDraw.Draw(card)
    f_t = _load_font(22, bold=True)
    f_b = _load_font(18, bold=True)
    f_s = _load_font(15, bold=True)

    dr.text((18, 14), "Ảnh ghép nguồn (2688 × 1512 RGB nền đen) · Phạm vi ưu tiên WOLF-01", fill=(113, 239, 204), font=f_t)
    sx = tw / 2688.0
    sy = th / 1512.0

    # Box A (processed)
    ax0, ay0, ax1, ay1 = int(348 * sx), hdr + int(33 * sy), int((348 + 830) * sx), hdr + int((33 + 1465) * sy)
    dr.rectangle((ax0, ay0, ax1, ay1), outline=(113, 239, 204), width=3)
    dr.rectangle((ax0, ay0, ax0 + 290, ay0 + 34), fill=(20, 56, 54))
    dr.text((ax0 + 10, ay0 + 6), "MẪU A · ĐÃ XỬ LÝ (W01–W05)", fill=(113, 239, 204), font=f_b)

    # Box B (not attempted per priority scope)
    bx0, by0, bx1, by1 = int(1400 * sx), hdr + int(33 * sy), int(2220 * sx), hdr + int(1495 * sy)
    dr.rectangle((bx0, by0, bx1, by1), outline=(160, 176, 198), width=2)
    dr.rectangle((bx0, by0, bx0 + 250, by0 + 34), fill=(36, 44, 58))
    dr.text((bx0 + 10, by0 + 6), "MẪU B · CHƯA THỬ", fill=(206, 218, 234), font=f_b)

    # Box corner star mark (excluded)
    wx0, wy0, wx1, wy1 = int(2376 * sx), hdr + int(1200 * sy), int(2496 * sx), hdr + int(1320 * sy)
    dr.rectangle((wx0, wy0, wx1, wy1), outline=(255, 194, 118), width=2)
    dr.text((wx0 - 150, wy0 - 24), "Dấu sao ngoài (đã tách bỏ)", fill=(255, 194, 118), font=f_s)

    card.save(out_path, format="PNG")


def _make_baseline_note_card(a_rgba_path: Path, out_path: Path) -> None:
    """Create a clearly labeled static baseline comparison image explaining legacy Chibi Lab `pose` error."""
    im_a = Image.open(a_rgba_path).convert("RGBA")
    cw, ch = 960, 440
    card = Image.new("RGB", (cw, ch), (14, 20, 32))
    dr = ImageDraw.Draw(card)
    f_t = _load_font(20, bold=True)
    f_h = _load_font(16, bold=True)
    f_b = _load_font(14, bold=False)

    dr.rectangle((0, 0, cw, 52), fill=(22, 32, 48))
    dr.rectangle((0, 50, cw, 52), fill=(255, 194, 118))
    dr.text((20, 14), "ĐỐI CHIẾU BASELINE · Chibi Lab cũ (chưa có chuyển động trên mẫu Wolf A)", fill=(255, 194, 118), font=f_t)

    # Left: extracted A_rgba static image
    scale = min(230.0 / im_a.width, 330.0 / im_a.height)
    nw, nh = int(round(im_a.width * scale)), int(round(im_a.height * scale))
    a_s = im_a.resize((nw, nh), Image.Resampling.LANCZOS)
    dr.rectangle((24, 72, 280, 416), fill=(26, 32, 44), outline=(58, 74, 96), width=1)
    card.paste(a_s, (24 + (256 - nw) // 2, 72 + (344 - nh) // 2), a_s)
    dr.text((34, 80), "Đầu vào PNG đã tách nền (A)", fill=(175, 195, 221), font=f_b)

    # Right: factual baseline test results
    rx = 310
    dr.rectangle((rx, 72, cw - 24, 416), fill=(22, 31, 46), outline=(58, 74, 96), width=1)
    lines = [
        ("1. Chạy Chibi Lab cũ trên sheet gốc (2688×1512 RGB):", (240, 246, 252), f_h),
        ("   → Mã thoát: 1 · error.txt = 'pose' (do đầu vào là sheet ghép 2 nhân vật, nền đen không alpha).", (186, 204, 226), f_b),
        ("2. Chạy lại Chibi Lab cũ trên A_rgba.png sau W01 (830×1465 RGBA):", (240, 246, 252), f_h),
        ("   → Mã thoát: 1 · error.txt = 'pose' (lỗi thật: preview_chibi.py đòi hỏi cán trượng dài bên phải ảnh).", (255, 194, 118), f_b),
        ("3. Kết luận đối chứng công bằng:", (113, 239, 204), f_h),
        ("   → Không có chuỗi chuyển động từ bản cũ. Dùng ảnh tĩnh có nhãn này để đối chứng.", (210, 226, 242), f_b),
        ("   → Wolf Lab mới (W01–W03) tách 36 lớp, 11 patch, 6 biểu cảm, 34 xương, 7 mesh mềm,", (210, 226, 242), f_b),
        ("      dựng 20 fps Idle (60f), Wave (60f) và Combined (110f · 5.5s) trên CPU offline.", (210, 226, 242), f_b),
    ]
    y = 94
    for txt, col, fn in lines:
        dr.text((rx + 18, y), txt, fill=col, font=fn)
        y += 38

    card.save(out_path, format="PNG")


def build_showcase() -> Dict[str, object]:
    if SHOWCASE_DIR.exists():
        shutil.rmtree(SHOWCASE_DIR)
    SHOWCASE_DIR.mkdir(parents=True, exist_ok=True)
    (SHOWCASE_DIR / "layers").mkdir()

    a_dir = RUN_DIR / "A"
    w01_dir = RUN_DIR / "w01"
    w01 = json.loads((w01_dir / "w01_metadata.json").read_text(encoding="utf-8"))
    w02 = json.loads((a_dir / "w02_manifest.json").read_text(encoding="utf-8"))
    rig = json.loads((a_dir / "rig.json").read_text(encoding="utf-8"))

    # Copy GIFs
    gif_names = [
        "A_combined.gif",
        "A_idle.gif",
        "A_wave.gif",
        "A_closeup_eyes_ears.gif",
        "A_closeup_hand_coat.gif",
        "A_closeup_tail.gif",
    ]
    for g in gif_names:
        shutil.copyfile(a_dir / "gifs" / g, SHOWCASE_DIR / g)

    # Copy & generate visual boards
    _make_annotated_sheet(ROOT / "runs/wolf-lab/source/sheet.png", SHOWCASE_DIR / "sheet_annotated.png")
    _make_baseline_note_card(w01_dir / "A_rgba.png", SHOWCASE_DIR / "baseline_old_chibi.png")
    shutil.copyfile(w01_dir / "A_rgba.png", SHOWCASE_DIR / "A_rgba.png")
    shutil.copyfile(w01_dir / "A_check_3bg.png", SHOWCASE_DIR / "A_check_3bg.png")
    shutil.copyfile(a_dir / "layers_visible_board.png", SHOWCASE_DIR / "layers-board.png")
    shutil.copyfile(a_dir / "patches/patches_board.png", SHOWCASE_DIR / "patches-board.png")
    shutil.copyfile(a_dir / "expressions/expressions_preview.png", SHOWCASE_DIR / "expressions-preview.png")
    shutil.copyfile(a_dir / "rig-board.png", SHOWCASE_DIR / "rig-board.png")
    shutil.copyfile(a_dir / "checks/studio_wolf_A.png", SHOWCASE_DIR / "studio.png")
    shutil.copyfile(a_dir / "checks/A_keyframes_2bg_qa.png", SHOWCASE_DIR / "keyframes_2bg.png")
    shutil.copyfile(a_dir / "corrections/before_after_layers.png", SHOWCASE_DIR / "before_after_layers.png")

    # Copy 36 visible layers (scaled Studio-resolution clean PNGs so ZIP stays lightweight & crisp!)
    for lm in w02["layers_visible"]:
        shutil.copyfile(a_dir / "layers" / f"{lm['name']}.png", SHOWCASE_DIR / "layers" / f"{lm['name']}.png")

    # Write sanitized public rig.json (zero personal machine paths!)
    public_rig = {
        "profile": rig["profile"],
        "version": rig["version"],
        "character": rig["character"],
        "playback_mode": rig["playback_mode"],
        "fps": rig["fps"],
        "frame_duration_ms": rig["frame_duration_ms"],
        "source_size": rig["source_size"],
        "canvas_size": rig["canvas_size"],
        "visible_layer_count": len(rig["bones"]),
        "skeleton_bone_count": len(rig["skeleton_bones"]),
        "soft_meshes": rig["soft_meshes"],
        "bones": rig["bones"],
        "skeleton_bones": rig["skeleton_bones"],
        "metrics": rig["metrics"],
    }
    (SHOWCASE_DIR / "rig.json").write_text(json.dumps(public_rig, indent=2, ensure_ascii=False), encoding="utf-8")

    # Build Markdown layer table rows
    layer_rows_vi = []
    layer_rows_en = []
    for idx, lm in enumerate(w02["layers_visible"], 1):
        layer_rows_vi.append(
            f"| {idx:02d} | `{lm['name']}` | `{lm['parent']}` | `{lm['material']}` | {lm['z']} | {lm['pixels']:,} | `{lm['source_kind']}` |"
        )
        layer_rows_en.append(
            f"| {idx:02d} | `{lm['name']}` | `{lm['parent']}` | `{lm['material']}` | {lm['z']} | {lm['pixels']:,} | `{lm['source_kind']}` |"
        )

    readme_vi = f"""# Từ ảnh ghép nền đen đến nhân vật sói Chibi chớp mắt & vẫy chào trong Godot | Wolf Lab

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
{chr(10).join(layer_rows_vi)}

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
"""

    readme_en = f"""# From a Dark-Background Sheet to Blinking & Waving Chibi Wolf in Godot | Wolf Lab

[Tiếng Việt](README.md)

Can a staff-free chibi character on a black-background RGB sheet (no alpha channel) be automatically matted cleanly, split into 36 independent anatomical & outfit layers, patched in occluded areas, and animated at 20 fps offline on CPU with clean eye blinks and an open 5-finger waving hand?

This showcase presents **WOLF-01 (prioritizing Character A — Red Scarf)** in **2.5D Character Studio · Wolf Lab**. Following the priority scope, W01–W05 are completed in full for **Character A**; **Character B (orange-lined cloak)** is marked **not attempted** (neither failed nor claimed passed).

![Character A Combined Idle + Wave loop — 110 frames, 5.5s at 20 fps](A_combined.gif)

**Highlights of the 5.5-second loop (110 frames · 20 fps):**
- **4-phase blink (open → half → closed → open):** clean reconstructed under-eye skin plus 4× SSAA drawn curved lashes matching each eye's 3/4 perspective, **zero iris/pupil pixels visible when closed**, with crisp white bangs remaining layered cleanly over the upper lids.
- **Staggered L/R wolf ear twitches** rotating from ear bases (backed by `head_behind_ears`) without pulling the front hair.
- **3-bone soft-mesh wolf tail (`tail_root → tail_mid → tail_tip`)** wagging with phase lag strictly behind the arm and outfit.
- **Screen-left arm wave:** shoulder raises → elbow bends → swaps from original fist to mid-open and **drawn 5-finger open hand matching A's black fingerless glove with knuckle cutout** → 2 clear wrist wave cycles → smooth return to rest. Never pulls the red scarf, hip pouch, or tail. Both boots stay firmly planted (**0.00 px heel slip**).

---

## 1. Source Sheet & Native 2K Matting (W01)

The sole art input is the `2688 × 1512` black-background RGB sheet (no alpha). W01 automatically locates the **249 px** vertical gap between the two poses, extracts the silhouette via **border-connected matting** (never thresholding black globally so dark outlines, boots, gloves, and jacket remain intact), and removes the detached 4-point corner star (`3,797 px`) from the character mask.

![Annotated source sheet showing Character A processed, Character B not attempted, and star watermark excluded](sheet_annotated.png)

Character A is cropped at full native **`830 × 1465` (`scale = 1.0`)** resolution and verified on white, gray, and dark backgrounds:

![3-background matting QA for Character A](A_check_3bg.png)

[Download Character A RGBA](A_rgba.png)

---

## 2. Fair Baseline Comparison with Legacy Chibi Lab

Legacy Chibi Lab (`processing/preview_chibi.py`) returned `pose` on the raw multi-figure sheet. Re-running it fairly on the matted single-character `A_rgba.png` also fails with `pose` because the legacy detector searches for a long staff on screen-right. Since legacy Chibi Lab produces no motion on Character A, this labeled static card serves as the baseline comparison:

![Legacy Chibi Lab baseline card](baseline_old_chibi.png)

---

## 3. 36 Visible Layers, 11 Occlusion Patches & 6 Drawn Expressions (W02)

The first automatic pass (`auto_v0`) splits 11 coarse regions. Structured refinement from internal anatomical landmarks (without hardcoding sample coordinates into shared rules) produces **36 disjoint visible layers** reconstructing `A_rgba.png` with **0 missing pixels, 0 overlapping pixels, and 0 RGB/alpha difference**.

![Before/after refinement comparison: 11 coarse auto_v0 layers vs 36 refined layers](before_after_layers.png)

![All 36 extracted visible PNG layers for Character A](layers-board.png)

[Browse 36 layer PNGs](layers/) · [Inspect rig.json](rig.json)

<details>
<summary>Full table of 36 visible layers (name, parent, material, z-order, pixels, provenance)</summary>

| # | Layer | Parent | Material | Z | Pixels (2K) | Source |
|---:|---|---|---|---:|---:|---|
{chr(10).join(layer_rows_en)}

</details>

- **11 bounded occlusion patches (`patches/`):** `face_under_eyes`, `head_behind_ears`, `face_behind_hair`, `neck_behind_scarf` (the neck is fully occluded by the red scarf in the source art, so it is stored as a patch rather than fabricating visible pixels), `torso_behind_arm_L`, `torso_behind_scarf`, `tail_root`, `elbow_L_cushion`, `wrist_L_cushion`, `hair_seam_bridge`, and `knee_seam_bridge`.
- **6 drawn 4× SSAA replacement sprites (`expressions/`):** `eye_L_half`, `eye_L_closed`, `eye_R_half`, `eye_R_closed` (drawn curved closed/half eyelids), and `hand_L_mid`, `hand_L_open` (drawn fingerless glove + 5-finger waving hand sampled from A's own palette).

![11 bounded occlusion patches](patches-board.png)

![Blink states and drawn waving-hand replacement sprites](expressions-preview.png)

---

## 4. 34-Bone Hierarchical Rig, 7 Soft Meshes & 20 fps Animations (W03)

![34-bone hierarchical rig diagram generated from rig.json](rig-board.png)

| Idle (60 frames · 3.0s · 20 fps) | Wave (60 frames · 3.0s · 20 fps) |
|---|---|
| ![Character A Idle](A_idle.gif) | ![Character A Wave](A_wave.gif) |

### Focused Close-Up Loops (20 fps)

| Blink & Staggered Ear Twitch | Open-Hand Wave & Jacket / Scarf | 3-Bone Lagged Tail Behind Outfit |
|---|---|---|
| ![Close-up eyes and ears](A_closeup_eyes_ears.gif) | ![Close-up waving hand and coat](A_closeup_hand_coat.gif) | ![Close-up tail](A_closeup_tail.gif) |

### Keyframe Verification on Dark & Light Backgrounds

![Keyframes on dark and light backgrounds](keyframes_2bg.png)

---

## 5. Godot Studio · Wolf Lab Mode (W04)

**Wolf Lab** mode is integrated into `godot/studio/surface_preview.gd` in the development workspace: import a sheet, default to Character A, inspect any of the 36 manifest-driven layers, toggle the 34-bone skeleton overlay, switch between **Combined (110f) / Idle (60f) / Wave (60f)** at 20 fps, and scrub frame by frame. The **A / B** toggle stays hidden automatically while only A is present. **Playback mode:** frames are pre-rendered on CPU from the hierarchical rig and soft LBS meshes and played back in Godot with real-time skeleton overlay.

![Real Godot Studio Wolf Lab UI capture at Wave frame 26/60 with skeleton enabled](studio.png)

---

## 6. Measured Counts & Limitations

- **Measured counts (Character A):** `36` visible layers (`0` missing, `0` overlapping, `0` RGB/alpha diff), `11` bounded occlusion patches, `6` drawn expression/hand sprites, `34` acyclic bones, `7` soft LBS meshes (`0` flipped triangles across all 230 rendered frames, `0.00 px` heel slip).
- **Clips & GIFs:** `Idle` 60f (3.0s), `Wave` 60f (3.0s), `Combined` 110f (5.5s) — all at **20 fps (`50 ms/frame`, `loop=0`)**.
- **Scope & limitations:**
  - **Character B (orange-lined cloak):** not attempted under the A-first priority scope; no outfit swap or synchronized A/B GIF yet.
  - Closed/half eyes and open/mid waving hands are **drawn extensions** synthesized at 4× SSAA from A's extracted colors.
  - Occluded behind-ear, behind-scarf neck, behind-arm shoulder, and tail-root patches are bounded local reconstructions, not back-view ground truth.
  - Studio Wolf Lab plays pre-rendered CPU frames with live skeleton overlay rather than interactive viewport bone dragging.
"""

    (SHOWCASE_DIR / "README.md").write_text(readme_vi, encoding="utf-8")
    (SHOWCASE_DIR / "SHOWCASE_EN.md").write_text(readme_en, encoding="utf-8")

    # ---- Verify all Markdown links, GIF frame counts/durations, and ZERO personal paths ----
    link_errors: List[str] = []
    personal_path_hits: List[str] = []
    pat_link = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
    pat_personal = re.compile(r"(?i)(?:[A-Z]:\\|/Users/|C:/Users|D:/2\.5D-Character-Studio)")

    for md_name in ("README.md", "SHOWCASE_EN.md"):
        txt = (SHOWCASE_DIR / md_name).read_text(encoding="utf-8")
        if pat_personal.search(txt):
            personal_path_hits.append(md_name)
        for m in pat_link.finditer(txt):
            target = m.group(1).strip()
            if target.startswith(("http://", "https://", "#")):
                continue
            resolved = SHOWCASE_DIR / target
            if not resolved.exists():
                link_errors.append(f"{md_name} -> missing {target}")

    rig_txt = (SHOWCASE_DIR / "rig.json").read_text(encoding="utf-8")
    if pat_personal.search(rig_txt):
        personal_path_hits.append("rig.json")

    if link_errors:
        raise RuntimeError(f"Broken showcase links: {link_errors}")
    if personal_path_hits:
        raise RuntimeError(f"Personal machine paths leaked in public showcase: {personal_path_hits}")

    gif_checks: Dict[str, Dict[str, int]] = {}
    for g in gif_names:
        with Image.open(SHOWCASE_DIR / g) as im:
            im.seek(0)
            gif_checks[g] = {
                "frames": int(im.n_frames),
                "duration_ms": int(im.info.get("duration", 0)),
                "loop": int(im.info.get("loop", -1)),
                "size_bytes": (SHOWCASE_DIR / g).stat().st_size,
            }
            assert im.format == "GIF" and im.info.get("loop") == 0 and im.info.get("duration") == 50, f"Bad GIF {g}"

    # Package clean ZIP (`docs/showcase/Wolf-Lab.zip`) containing relative `wolf/...` paths only
    if ZIP_PATH.exists():
        ZIP_PATH.unlink()
    file_count = 0
    with zipfile.ZipFile(ZIP_PATH, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for fp in sorted(SHOWCASE_DIR.rglob("*")):
            if fp.is_file():
                arcname = Path("wolf") / fp.relative_to(SHOWCASE_DIR)
                zf.write(fp, arcname.as_posix())
                file_count += 1

    return {
        "showcase_dir": "docs/showcase/wolf",
        "zip_path": "docs/showcase/Wolf-Lab.zip",
        "zip_files_count": file_count,
        "zip_size_bytes": ZIP_PATH.stat().st_size,
        "zip_sha256": sha256_file(ZIP_PATH),
        "gif_checks": gif_checks,
        "link_errors": link_errors,
        "personal_path_hits": personal_path_hits,
    }


if __name__ == "__main__":
    res = build_showcase()
    print(json.dumps(res, indent=2, ensure_ascii=False))
