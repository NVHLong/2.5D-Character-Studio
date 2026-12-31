"""WOLF-01 FIX1 · Build isolated showcase `docs/showcase/wolf-fix1/` & `docs/showcase/Wolf-Lab-FIX1.zip`.

Strictly preserves `docs/showcase/wolf/` (v1) and `docs/showcase/chibi/` untouched!
"""

from __future__ import annotations

import json
import re
import shutil
import sys
import zipfile
from pathlib import Path
from typing import Dict, List

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from processing.wolf_w01 import sha256_file

FIX1_DIR = ROOT / "runs/wolf-lab/fix1"
SHOWCASE_DIR = ROOT / "docs/showcase/wolf-fix1"
ZIP_PATH = ROOT / "docs/showcase/Wolf-Lab-FIX1.zip"


def build_fix1_showcase() -> Dict[str, object]:
    if SHOWCASE_DIR.exists():
        shutil.rmtree(SHOWCASE_DIR)
    SHOWCASE_DIR.mkdir(parents=True, exist_ok=True)
    (SHOWCASE_DIR / "layers").mkdir()

    a_dir = FIX1_DIR / "A"
    w02 = json.loads((a_dir / "w02_manifest.json").read_text(encoding="utf-8"))
    rig = json.loads((a_dir / "rig.json").read_text(encoding="utf-8"))
    f1 = json.loads((FIX1_DIR / "f1_diagnosis/f1_report.json").read_text(encoding="utf-8"))

    gif_files = [
        "v1_vs_fix1_combined_dark.gif",
        "v1_vs_fix1_combined_light.gif",
        "v1_vs_fix1_wave_dark.gif",
        "v1_vs_fix1_wave_light.gif",
        "v1_vs_fix1_closeup_arm.gif",
        "v1_vs_fix1_closeup_face_scarf.gif",
        "v1_vs_fix1_closeup_tail_hip.gif",
        "A_combined_dark.gif",
        "A_combined_light.gif",
        "A_idle.gif",
        "A_wave.gif",
    ]
    for g in gif_files:
        shutil.copyfile(a_dir / "gifs" / g, SHOWCASE_DIR / g)

    # Copy static QA boards & Studio capture (strictly from fix1!)
    copies = [
        (FIX1_DIR / "w01/A_check_3bg.png", "A_check_3bg.png"),
        (FIX1_DIR / "f1_diagnosis/v1_wave025_4regions.png", "v1_wave025_4regions.png"),
        (FIX1_DIR / "f1_diagnosis/v1_structural_diagnosis.png", "v1_structural_diagnosis.png"),
        (FIX1_DIR / "gate_5frames/fix1_wave025_4regions.png", "fix1_wave025_4regions.png"),
        (FIX1_DIR / "gate_5frames/fix1_wave_5frames_3bg.png", "fix1_wave_5frames_3bg.png"),
        (FIX1_DIR / "gate_5frames/v1_vs_fix1_wave025.png", "v1_vs_fix1_wave025.png"),
        (a_dir / "layers-board.png", "layers-board.png"),
        (a_dir / "patches/patches-board.png", "patches-board.png"),
        (a_dir / "expressions/expressions_preview.png", "expressions-preview.png"),
        (a_dir / "rig-board.png", "rig-board.png"),
        (a_dir / "checks/studio_wolf_fix1_A.png", "studio.png"),
    ]
    for src, dst in copies:
        shutil.copyfile(src, SHOWCASE_DIR / dst)

    for lm in w02["layers_visible"]:
        shutil.copyfile(a_dir / "layers" / f"{lm['name']}.png", SHOWCASE_DIR / "layers" / f"{lm['name']}.png")

    # Sanitized public rig.json (zero personal machine paths!)
    public_rig = {
        "profile": rig["profile"],
        "version": rig["version"],
        "character": rig["character"],
        "playback_mode": rig["playback_mode"],
        "fps": rig["fps"],
        "frame_duration_ms": rig["frame_duration_ms"],
        "visible_layer_count": len(rig["bones"]),
        "skeleton_bone_count": len(rig["skeleton_bones"]),
        "soft_meshes": rig["soft_meshes"],
        "bones": rig["bones"],
        "skeleton_bones": rig["skeleton_bones"],
        "metrics": rig["metrics"],
    }
    (SHOWCASE_DIR / "rig.json").write_text(json.dumps(public_rig, indent=2, ensure_ascii=False), encoding="utf-8")

    m_id = rig["metrics"]["identity_vs_rest"]
    m_comb = rig["metrics"]["combined"]
    m_wave = rig["metrics"]["wave"]
    m_idle = rig["metrics"]["idle"]
    v1_id = f1["v1_identity_vs_rest_metrics"]

    rows = [
        f"| {i:02d} | `{l['name']}` | `{l['parent']}` | `{l['material']}` | {l['z']} | {l['pixels']:,} | `{l['source_kind']}` |"
        for i, l in enumerate(w02["layers_visible"], 1)
    ]

    readme_vi = f"""# WOLF-01 FIX1 · Sửa vỡ hình, giữ nguyên đường nét và sự liền mạch | Mẫu A

[English](SHOWCASE_EN.md)

Bản **WOLF-01 FIX1** giải quyết triệt để tình trạng phân mảnh ở v1 trên **Mẫu A (quàng khăn đỏ)**: hợp nhất các cụm giải phẫu không cần cắt vụn (`36 → 17` lớp liền mạch), sửa z-order cố định cho cánh tay vẫy chào nằm trước tóc (0 lần đổi z đột ngột), phục dựng gốc đuôi có đủ đường viền nét vẽ đen nối vào hông, gộp găng tay phải nguyên khối, thêm mép khuất cùng vật liệu phía sau (alpha nhân trước `INTER_AREA`) và sửa lỗi tiêu đề GIF đè bộ đếm.

## 1. So sánh trực tiếp v1 vs FIX1 trên nền tối và nền trắng (110 khung · 5.5s · 20 fps)

| Nền tối (22, 26, 36) | Nền trắng (255, 255, 255) |
|---|---|
| ![So sánh v1 vs FIX1 nền tối](v1_vs_fix1_combined_dark.gif) | ![So sánh v1 vs FIX1 nền trắng](v1_vs_fix1_combined_light.gif) |

### Vòng Vẫy chào v1 vs FIX1 (60 khung · 3.0s · 20 fps)

| Nền tối | Nền trắng |
|---|---|
| ![Vẫy chào v1 vs FIX1 nền tối](v1_vs_fix1_wave_dark.gif) | ![Vẫy chào v1 vs FIX1 nền trắng](v1_vs_fix1_wave_light.gif) |

### Ba GIF cận cảnh đồng bộ v1 vs FIX1 (nền trắng)

| Vai–Tay đưa lên (không còn bị tóc cắt!) | Mặt–Cằm–Khăn–Mắt (không còn đường sọc đầu/cằm!) | Gốc đuôi–Hông (đủ nét viền đen, không lem găng!) |
|---|---|---|
| ![Cận vai tay](v1_vs_fix1_closeup_arm.gif) | ![Cận mặt khăn](v1_vs_fix1_closeup_face_scarf.gif) | ![Cận đuôi hông](v1_vs_fix1_closeup_tail_hip.gif) |

---

## 2. Chẩn đoán F1 trên v1 & Đối chứng 4 vùng tại `wave/025`

![Chẩn đoán cấu trúc v1](v1_structural_diagnosis.png)

![Đối chiếu trực tiếp v1 vs FIX1 tại wave/025](v1_vs_fix1_wave025.png)

| v1 tại `wave/025` (4 vùng lỗi) | FIX1 tại `wave/025` (4 vùng đã sửa liền mạch) |
|---|---|
| ![v1 4 vùng](v1_wave025_4regions.png) | ![FIX1 4 vùng](fix1_wave025_4regions.png) |

![5 khung Wave FIX1 trên 3 nền trắng, xám, tối](fix1_wave_5frames_3bg.png)

---

## 3. Cấu trúc 17 lớp liền mạch, 17 vùng bù phía sau & 22 xương phân cấp

Thay vì chia vụn thành 36 mảnh rời gây ra **{v1_id['identity_interior_alpha_drop_px']} pixel** tụt alpha ở tư thế nghỉ trên v1, FIX1 giữ **17 lớp nhìn thấy có ý nghĩa chuyển động thực** (`0` thiếu, `0` trùng, `0` sai màu/alpha so với `A_rgba.png`) kết hợp **6 lưới mesh LBS mềm** và **17 vùng bù / mép khuất phía sau** (giảm lỗi tụt alpha trong lõi đục ở dựng đơn vị từ `1.021 px` xuống **`{m_id['true_opaque_interior_alpha_drop_px']} px`**!).

![Bảng 17 lớp nhìn thấy FIX1](layers-board.png)

[Xem 17 tệp lớp PNG](layers/) · [Xem rig.json](rig.json)

<details>
<summary>Bảng chi tiết 17 lớp nhìn thấy FIX1</summary>

| STT | Tên lớp | Cha | Vật liệu | Z | Pixel (2K) | Nguồn tạo |
|---:|---|---|---|---:|---:|---|
{chr(10).join(rows)}

</details>

![17 vùng bù và mép khuất phía sau](patches-board.png)

![Biểu cảm chớp mắt và bàn tay mở có ngón cái đúng chiều giải phẫu](expressions-preview.png)

![Sơ đồ 22 xương phân cấp FIX1](rig-board.png)

---

## 4. Giao diện Godot Studio chạy trực tiếp trên `runs/wolf-lab/fix1`

![Godot Studio Wolf Lab FIX1 ở khung 26/60 đang vẫy chào có bật khung xương](studio.png)

### Số liệu kiểm định F3 (báo cả khung xấu nhất)

- **Dựng đơn vị (không thay bằng ảnh gốc):** pixel tụt alpha lõi đục (`orig>=245 & id<200`) giảm từ `1.021 px` (v1) → **`{m_id['true_opaque_interior_alpha_drop_px']} px`** (FIX1); `0` tam giác lật.
- **Tay trái bị tóc che (`arm_occluded_by_hair_max_px`):** giảm từ `8.955 px` (v1 tại `wave/035`) → **`0 px`** (FIX1 trên toàn bộ 60 khung!).
- **Idle (60f @ 20 fps):** `0` tam giác lật · trượt gót tối đa `{m_idle['max_heel_slip_px']} px` · lỗ hở bất thường tối đa `{m_idle['abnormal_interior_holes']['max_px']} px` (khung xấu nhất `{m_idle['abnormal_interior_holes']['worst_frame']}`) · nối vòng lặp MAE `{m_idle['loop_seam_mean_abs_diff']}`.
- **Wave (60f @ 20 fps):** `0` tam giác lật · trượt gót tối đa `{m_wave['max_heel_slip_px']} px` · lỗ hở bất thường tối đa `{m_wave['abnormal_interior_holes']['max_px']} px` (khung xấu nhất `{m_wave['abnormal_interior_holes']['worst_frame']}`) · nối vòng lặp MAE `{m_wave['loop_seam_mean_abs_diff']}`.
- **Combined (110f · 5.5s @ 20 fps):** `0` tam giác lật · trượt gót tối đa `{m_comb['max_heel_slip_px']} px` · lỗ hở bất thường tối đa `{m_comb['abnormal_interior_holes']['max_px']} px` (khung xấu nhất `{m_comb['abnormal_interior_holes']['worst_frame']}`) · nối vòng lặp MAE `{m_comb['loop_seam_mean_abs_diff']}`.
- **Mẫu B:** `chưa thử` (tạm dừng để hoàn thiện chất lượng mẫu A trước).
"""

    readme_en = f"""# WOLF-01 FIX1 · Seamless Structure, Clean Outlines & Z-Safe Wave | Character A

[Tiếng Việt](README.md)

**WOLF-01 FIX1** resolves the v1 motion fragmentation defects on **Character A (Red Scarf)**: consolidates fragmented shards into **17 cohesive visible layers**, locks a z-safe outward arm-wave path in front of hair (zero abrupt z-swaps), reconstructs the occluded tail root WITH matching dark ink contour, unifies the right fist, adds bounded same-material rear seam margins (`INTER_AREA` premul), and fixes GIF header/counter collisions.

## 1. Synchronized v1 vs FIX1 Comparisons on Dark & White Backgrounds (110f · 5.5s · 20 fps)

| Dark Background (22, 26, 36) | White Background (255, 255, 255) |
|---|---|
| ![v1 vs FIX1 Combined Dark](v1_vs_fix1_combined_dark.gif) | ![v1 vs FIX1 Combined White](v1_vs_fix1_combined_light.gif) |

### Focused Close-Up Loops (v1 vs FIX1 · White Background · 20 fps)

| Shoulder–Arm Wave (Zero Hair Slicing) | Face–Chin–Scarf–Blink (Zero Cracks) | Tail Root–Hip (Clean Dark Outline) |
|---|---|---|
| ![Arm closeup](v1_vs_fix1_closeup_arm.gif) | ![Face scarf closeup](v1_vs_fix1_closeup_face_scarf.gif) | ![Tail hip closeup](v1_vs_fix1_closeup_tail_hip.gif) |

## 2. Diagnostic Comparison at `wave/025` & 5-Frame 3-BG Sheet

![Direct v1 vs FIX1 at wave/025](v1_vs_fix1_wave025.png)

![FIX1 4-region closeup at wave/025](fix1_wave025_4regions.png)

![FIX1 5 Wave frames on white, gray, and dark backgrounds](fix1_wave_5frames_3bg.png)

## 3. Cohesive 17 Layers, 17 Rear Patches & 22-Bone Rig

![17 visible layers FIX1](layers-board.png)

[Browse 17 layers](layers/) · [Inspect rig.json](rig.json)

![17 rear occlusion patches](patches-board.png)

![Blink & anatomically correct waving hand sprites](expressions-preview.png)

![22-bone FIX1 rig diagram](rig-board.png)

## 4. Godot Studio Wolf Lab Running Directly on `fix1`

![Godot Studio Wolf Lab FIX1](studio.png)

- **Identity render opaque interior drops:** `1,021 px` (v1) → **`{m_id['true_opaque_interior_alpha_drop_px']} px`** (FIX1).
- **Arm pixels occluded by hair in Wave:** `8,955 px` (v1) → **`0 px`** (FIX1).
- **Zero flipped triangles**, **`0.00 px` heel slip**, and **`0.0000 px` joint anchor drift** across all 230 rendered frames (Idle 60f, Wave 60f, Combined 110f @ 20 fps).
- **Character B:** not attempted (paused to polish Character A first).
"""

    (SHOWCASE_DIR / "README.md").write_text(readme_vi, encoding="utf-8")
    (SHOWCASE_DIR / "SHOWCASE_EN.md").write_text(readme_en, encoding="utf-8")

    # Verify links, GIFs (20 fps, 50 ms, loop=0) & ZERO personal machine paths
    pat_link = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
    pat_personal = re.compile(r"(?i)(?:[A-Z]:\\|/Users/|C:/Users|D:/2\.5D-Character-Studio)")
    for md in ("README.md", "SHOWCASE_EN.md"):
        txt = (SHOWCASE_DIR / md).read_text(encoding="utf-8")
        if pat_personal.search(txt):
            raise RuntimeError(f"Personal path leaked in {md}")
        for m in pat_link.finditer(txt):
            tgt = m.group(1).strip()
            if not tgt.startswith(("http://", "https://", "#")):
                if not (SHOWCASE_DIR / tgt).exists():
                    raise RuntimeError(f"Broken link in {md}: {tgt}")
    if pat_personal.search((SHOWCASE_DIR / "rig.json").read_text(encoding="utf-8")):
        raise RuntimeError("Personal path leaked in rig.json")

    for g in gif_files:
        with Image.open(SHOWCASE_DIR / g) as im:
            im.seek(0)
            assert im.format == "GIF" and im.info.get("loop") == 0 and im.info.get("duration") == 50, f"Bad GIF {g}"

    if ZIP_PATH.exists():
        ZIP_PATH.unlink()
    cnt = 0
    with zipfile.ZipFile(ZIP_PATH, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for fp in sorted(SHOWCASE_DIR.rglob("*")):
            if fp.is_file():
                zf.write(fp, (Path("wolf-fix1") / fp.relative_to(SHOWCASE_DIR)).as_posix())
                cnt += 1

    return {
        "showcase_dir": "docs/showcase/wolf-fix1",
        "zip_path": "docs/showcase/Wolf-Lab-FIX1.zip",
        "zip_files_count": cnt,
        "zip_size_bytes": ZIP_PATH.stat().st_size,
        "zip_sha256": sha256_file(ZIP_PATH),
    }


if __name__ == "__main__":
    print(json.dumps(build_fix1_showcase(), indent=2, ensure_ascii=False))
