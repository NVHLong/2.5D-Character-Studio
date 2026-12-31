"""Audit all 230 PNG frames (FIX1 vs FIX2) and export the 6 mandatory WOLF-01 FIX2 comparison GIFs."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageSequence

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from processing.wolf_w01 import _load_font, sha256_file

FPS = 20
DURATION_MS = 50
DARK_BG = (36, 49, 71)       # Exact #243147 matching runs/asf-wolf/v3/C.gif!
WHITE_BG = (255, 255, 255)
HDR_BG = (14, 20, 32)
HDR_H = 44

# Exact locked crop from scripts/compare_wolf_fix1_c.py matching C.gif (346x520)!
FULL_CROP = (104, 28, 634, 825)
FULL_SIZE = (346, 520)

# Close-up crop for waving hand + wrist + sleeve (FIX1/FIX2 vs matching C.gif crop)
HAND_CROP_FX = (135, 215, 445, 535)   # 310x320
HAND_CROP_C = (20, 122, 224, 332)     # 204x210 (exact same scale ratio!)
HAND_TILE_SZ = (260, 268)

# Close-up crop for eyes, ears, chin, and left hair tips (Idle 046 + Wave 035)
EYES_CROP_FX = (205, 88, 555, 458)    # 350x370
EYES_TILE_SZ = (320, 338)


def _comp_bg(rgba_path: Path, bg: Tuple[int, int, int], crop: Tuple[int, int, int, int], size: Tuple[int, int]) -> Image.Image:
    im = Image.open(rgba_path).convert("RGBA").crop(crop)
    bg_im = Image.new("RGBA", im.size, (*bg, 255))
    comp = Image.alpha_composite(bg_im, im).convert("RGB")
    return comp.resize(size, Image.Resampling.LANCZOS)


def _load_c_gif_frames(c_gif: Path) -> List[Image.Image]:
    im = Image.open(c_gif)
    frames = [f.convert("RGB").copy() for f in ImageSequence.Iterator(im)]
    return frames


def _audit_clip_pngs(frames_dir: Path) -> Dict[str, Any]:
    """Exact same 8-connected alpha>=128 audit metric as scripts/compare_wolf_fix1_c.py."""
    files = sorted(frames_dir.glob("*.png"))
    worst = None
    frames_with_islands = 0
    foot_bottoms: List[int] = []
    island_frames: List[Dict[str, Any]] = []

    for i, p in enumerate(files):
        arr = np.asarray(Image.open(p).convert("RGBA"))
        a = arr[:, :, 3]
        fg = (a >= 128).astype(np.uint8)
        ys = np.where(fg)[0]
        foot_y = int(ys.max()) if len(ys) else -1
        foot_bottoms.append(foot_y)

        n, _, stats, _ = cv2.connectedComponentsWithStats(fg, connectivity=8)
        if n > 2:
            areas = stats[1:, cv2.CC_STAT_AREA]
            main_i = 1 + int(np.argmax(areas))
            others = [stats[k] for k in range(1, n) if k != main_i]
            off_area = int(sum(int(o[cv2.CC_STAT_AREA]) for o in others))
            if off_area > 0:
                frames_with_islands += 1
                biggest = max(others, key=lambda o: int(o[cv2.CC_STAT_AREA]))
                rec = {
                    "frame": i,
                    "off_area_px": off_area,
                    "island_count": len(others),
                    "biggest_xywha": [int(v) for v in biggest],
                    "foot_y": foot_y,
                }
                island_frames.append(rec)
                if worst is None or off_area > worst["off_area_px"]:
                    worst = rec

    return {
        "frames": len(files),
        "frames_with_islands": frames_with_islands,
        "worst": worst,
        "foot_bottom_range": [min(foot_bottoms), max(foot_bottoms)] if foot_bottoms else [0, 0],
        "island_frames_sample": island_frames[:10],
    }


def _draw_header_bar(
    card: Image.Image,
    col_labels: Sequence[Tuple[int, int, str, Tuple[int, int, int]]],
    right_badge: str,
    accent_rgb: Tuple[int, int, int] = (113, 239, 204),
) -> None:
    w = card.size[0]
    dr = ImageDraw.Draw(card)
    dr.rectangle((0, 0, w, HDR_H), fill=HDR_BG)
    dr.rectangle((0, HDR_H - 2, w, HDR_H), fill=accent_rgb)
    f_col = _load_font(15, bold=True)
    f_b = _load_font(13, bold=True)

    # Right-aligned badge strictly inside header (never collides with column labels!)
    bb = dr.textbbox((0, 0), right_badge, font=f_b)
    bw = (bb[2] - bb[0]) + 16
    bx0 = w - bw - 8
    dr.rounded_rectangle((bx0, 8, w - 8, HDR_H - 10), radius=5, fill=(24, 38, 58), outline=accent_rgb, width=1)
    dr.text((bx0 + 8, 12), right_badge, fill=(238, 245, 255), font=f_b)

    for x0, col_w, txt, col_rgb in col_labels:
        tb = dr.textbbox((0, 0), txt, font=f_col)
        tw = tb[2] - tb[0]
        tx = x0 + max(6, (col_w - tw) // 2)
        # Ensure rightmost column title never collides with badge
        if tx + tw > bx0 - 8:
            tx = max(x0 + 4, bx0 - tw - 10)
        dr.text((tx, 11), txt, fill=col_rgb, font=f_col)


def _save_gif_verified(frames_rgb: Sequence[Image.Image], out_path: Path) -> Dict[str, Any]:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    pal = [im.convert("P", palette=Image.Palette.ADAPTIVE, colors=256) for im in frames_rgb]
    pal[0].save(
        out_path,
        format="GIF",
        save_all=True,
        append_images=pal[1:],
        duration=DURATION_MS,
        loop=0,
        optimize=False,
        disposal=2,
    )
    # Decode & verify every saved GIF!
    with Image.open(out_path) as check:
        n_dec = 0
        durs = set()
        for fr in ImageSequence.Iterator(check):
            n_dec += 1
            durs.add(int(fr.info.get("duration", -1)))
        loop_val = int(check.info.get("loop", -1))
        wh = list(check.size)
    if n_dec != len(frames_rgb) or durs != {DURATION_MS} or loop_val != 0:
        raise RuntimeError(f"GIF verify failed for {out_path}: n={n_dec}/{len(frames_rgb)}, durs={durs}, loop={loop_val}")
    return {
        "file": str(out_path.as_posix()),
        "size_wh": wh,
        "frames": n_dec,
        "duration_ms": DURATION_MS,
        "fps": FPS,
        "loop": loop_val,
        "bytes": out_path.stat().st_size,
        "sha256": sha256_file(out_path),
    }


def _build_panel_frame(
    tiles: Sequence[Image.Image],
    titles: Sequence[Tuple[str, Tuple[int, int, int]]],
    right_badge: str,
    div_rgb: Tuple[int, int, int] = (54, 72, 98),
) -> Image.Image:
    gap = 4
    tw = sum(t.size[0] for t in tiles) + gap * (len(tiles) - 1)
    th = max(t.size[1] for t in tiles)
    card = Image.new("RGB", (tw, HDR_H + th), div_rgb)
    col_specs: List[Tuple[int, int, str, Tuple[int, int, int]]] = []
    x = 0
    for t, (lbl, col_rgb) in zip(tiles, titles):
        card.paste(t, (x, HDR_H))
        col_specs.append((x, t.size[0], lbl, col_rgb))
        x += t.size[0] + gap
    _draw_header_bar(card, col_specs, right_badge)
    return card


def main() -> int:
    fix1_a = ROOT / "runs" / "wolf-lab" / "fix1" / "A"
    fix2_a = ROOT / "runs" / "wolf-lab" / "fix2" / "A"
    c_gif_path = ROOT / "runs" / "asf-wolf" / "v3" / "C.gif"
    out_dir = ROOT / "runs" / "wolf-lab" / "fix2" / "comparison"
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Full 230-PNG Audit comparing FIX1 vs FIX2!
    audit: Dict[str, Any] = {"FIX1": {}, "FIX2": {}}
    for tag, base in (("FIX1", fix1_a), ("FIX2", fix2_a)):
        tot_f = 0
        tot_isl = 0
        max_area = 0
        for clip in ("frames_idle", "frames_wave", "frames_combined"):
            rep = _audit_clip_pngs(base / clip)
            audit[tag][clip] = rep
            tot_f += rep["frames"]
            tot_isl += rep["frames_with_islands"]
            if rep["worst"]:
                max_area = max(max_area, rep["worst"]["off_area_px"])
        audit[tag]["total_230"] = {
            "frames": tot_f,
            "frames_with_islands": tot_isl,
            "max_off_area_px": max_area,
        }

    (out_dir / "audit_fix1_vs_fix2.json").write_text(json.dumps(audit, indent=2, ensure_ascii=False), encoding="utf-8")
    print("=== 230-PNG AUDIT (FIX1 vs FIX2) ===")
    print(json.dumps({"FIX1": audit["FIX1"]["total_230"], "FIX2": audit["FIX2"]["total_230"]}, indent=2))
    for clip in ("frames_idle", "frames_wave", "frames_combined"):
        print(f"  {clip:16s}: FIX1 islands={audit['FIX1'][clip]['frames_with_islands']}/{audit['FIX1'][clip]['frames']} (worst={audit['FIX1'][clip]['worst']}) | FIX2 islands={audit['FIX2'][clip]['frames_with_islands']}/{audit['FIX2'][clip]['frames']} (worst={audit['FIX2'][clip]['worst']})")

    # Load C Hybrid 60 frames (exact 346x520 dark BG, untouched!)
    c_frames = _load_c_gif_frames(c_gif_path)
    if len(c_frames) != 60:
        raise RuntimeError(f"Expected 60 frames in C.gif, got {len(c_frames)}")

    gif_manifest: Dict[str, Any] = {}

    # 2. GIF 1: wave_FIX1_FIX2_C.gif (3 columns left->right: FIX1 | FIX2 | C Hybrid, 60f x 50ms)
    f_3col: List[Image.Image] = []
    for i in range(60):
        t1 = _comp_bg(fix1_a / "frames_wave" / f"{i:03d}.png", DARK_BG, FULL_CROP, FULL_SIZE)
        t2 = _comp_bg(fix2_a / "frames_wave" / f"{i:03d}.png", DARK_BG, FULL_CROP, FULL_SIZE)
        t3 = c_frames[i].resize(FULL_SIZE, Image.Resampling.LANCZOS) if c_frames[i].size != FULL_SIZE else c_frames[i]
        f_3col.append(_build_panel_frame(
            [t1, t2, t3],
            [("FIX1", (255, 198, 122)), ("FIX2", (113, 239, 204)), ("C Hybrid", (162, 206, 255))],
            f"Wave {i:02d}/59",
        ))
    gif_manifest["wave_FIX1_FIX2_C.gif"] = _save_gif_verified(f_3col, out_dir / "wave_FIX1_FIX2_C.gif")

    # 3. GIF 2: wave_FIX1_FIX2_light.gif (white BG full body, 60f x 50ms)
    f_light: List[Image.Image] = []
    for i in range(60):
        t1 = _comp_bg(fix1_a / "frames_wave" / f"{i:03d}.png", WHITE_BG, FULL_CROP, FULL_SIZE)
        t2 = _comp_bg(fix2_a / "frames_wave" / f"{i:03d}.png", WHITE_BG, FULL_CROP, FULL_SIZE)
        f_light.append(_build_panel_frame(
            [t1, t2],
            [("FIX1 · White BG", (255, 198, 122)), ("FIX2 · White BG", (113, 239, 204))],
            f"Wave {i:02d}/59",
            div_rgb=(205, 212, 224),
        ))
    gif_manifest["wave_FIX1_FIX2_light.gif"] = _save_gif_verified(f_light, out_dir / "wave_FIX1_FIX2_light.gif")

    # 4. GIF 3: wave_FIX1_FIX2_dark.gif (dark BG full body, 60f x 50ms)
    f_dark: List[Image.Image] = []
    for i in range(60):
        t1 = _comp_bg(fix1_a / "frames_wave" / f"{i:03d}.png", DARK_BG, FULL_CROP, FULL_SIZE)
        t2 = _comp_bg(fix2_a / "frames_wave" / f"{i:03d}.png", DARK_BG, FULL_CROP, FULL_SIZE)
        f_dark.append(_build_panel_frame(
            [t1, t2],
            [("FIX1 · Dark BG", (255, 198, 122)), ("FIX2 · Dark BG", (113, 239, 204))],
            f"Wave {i:02d}/59",
        ))
    gif_manifest["wave_FIX1_FIX2_dark.gif"] = _save_gif_verified(f_dark, out_dir / "wave_FIX1_FIX2_dark.gif")

    # 5. GIF 4: hand_wrist_sleeve.gif (close-up hand/wrist/sleeve: FIX1 White | FIX2 White | FIX2 Dark | C Hybrid Dark, 60f x 50ms)
    f_hand: List[Image.Image] = []
    for i in range(60):
        t1 = _comp_bg(fix1_a / "frames_wave" / f"{i:03d}.png", WHITE_BG, HAND_CROP_FX, HAND_TILE_SZ)
        t2 = _comp_bg(fix2_a / "frames_wave" / f"{i:03d}.png", WHITE_BG, HAND_CROP_FX, HAND_TILE_SZ)
        t3 = _comp_bg(fix2_a / "frames_wave" / f"{i:03d}.png", DARK_BG, HAND_CROP_FX, HAND_TILE_SZ)
        t4 = c_frames[i].crop(HAND_CROP_C).resize(HAND_TILE_SZ, Image.Resampling.LANCZOS)
        f_hand.append(_build_panel_frame(
            [t1, t2, t3, t4],
            [
                ("FIX1 (Light)", (255, 198, 122)),
                ("FIX2 (Light)", (113, 239, 204)),
                ("FIX2 (Dark)", (113, 239, 204)),
                ("C Hybrid", (162, 206, 255)),
            ],
            f"Wave {i:02d}/59",
        ))
    gif_manifest["hand_wrist_sleeve.gif"] = _save_gif_verified(f_hand, out_dir / "hand_wrist_sleeve.gif")

    # 6. GIF 5: eyes_hair.gif (close-up eyes/ears/hair covering BOTH Idle 046 and Wave 035 with explicit clip & frame labels!)
    # Clean continuous 40-frame sequence (20 fps, 50ms/frame uniformly): Idle 034..053 (20f) + Wave 026..045 (20f)
    eyes_seq: List[Tuple[str, int, str]] = []
    for i in range(34, 54):
        eyes_seq.append(("frames_idle", i, f"Idle {i:03d}" + (" *" if i == 46 else "")))
    for i in range(26, 46):
        eyes_seq.append(("frames_wave", i, f"Wave {i:03d}" + (" *" if i == 35 else "")))

    f_eyes: List[Image.Image] = []
    for clip_dir, fi, badge in eyes_seq:
        t1 = _comp_bg(fix1_a / clip_dir / f"{fi:03d}.png", WHITE_BG, EYES_CROP_FX, EYES_TILE_SZ)
        t2 = _comp_bg(fix2_a / clip_dir / f"{fi:03d}.png", WHITE_BG, EYES_CROP_FX, EYES_TILE_SZ)
        t3 = _comp_bg(fix2_a / clip_dir / f"{fi:03d}.png", DARK_BG, EYES_CROP_FX, EYES_TILE_SZ)
        f_eyes.append(_build_panel_frame(
            [t1, t2, t3],
            [("FIX1 (Light)", (255, 198, 122)), ("FIX2 (Light)", (113, 239, 204)), ("FIX2 (Dark)", (113, 239, 204))],
            badge,
        ))
    gif_manifest["eyes_hair.gif"] = _save_gif_verified(f_eyes, out_dir / "eyes_hair.gif")

    # 7. GIF 6: FIX2_combined.gif (standalone FIX2, 110 frames x 50ms = 5.5s!)
    f_comb: List[Image.Image] = []
    comb_sz = (380, 571)
    for i in range(110):
        t = _comp_bg(fix2_a / "frames_combined" / f"{i:03d}.png", DARK_BG, FULL_CROP, comb_sz)
        phase = "Idle" if i < 50 else "Wave"
        f_comb.append(_build_panel_frame(
            [t],
            [(f"WOLF-01 FIX2 · {phase}", (113, 239, 204))],
            f"{i:03d}/109",
        ))
    gif_manifest["FIX2_combined.gif"] = _save_gif_verified(f_comb, out_dir / "FIX2_combined.gif")

    # 8. Save high-res static worst-frame comparison sheet (Idle 046, Wave 035, Wave 044: FIX1 vs FIX2 on White & Dark)
    rows: List[Image.Image] = []
    for label, clip_dir, fi, crop_box in [
        ("Idle 046", "frames_idle", 46, (200, 140, 540, 480)),
        ("Wave 035", "frames_wave", 35, (140, 140, 540, 500)),
        ("Wave 044", "frames_wave", 44, (140, 180, 540, 520)),
    ]:
        t1w = _comp_bg(fix1_a / clip_dir / f"{fi:03d}.png", WHITE_BG, crop_box, (320, 300))
        t2w = _comp_bg(fix2_a / clip_dir / f"{fi:03d}.png", WHITE_BG, crop_box, (320, 300))
        t2d = _comp_bg(fix2_a / clip_dir / f"{fi:03d}.png", DARK_BG, crop_box, (320, 300))
        rows.append(_build_panel_frame([t1w, t2w, t2d], [("FIX1 (White)", (255, 198, 122)), ("FIX2 (White)", (113, 239, 204)), ("FIX2 (Dark)", (113, 239, 204))], label))
    sheet = Image.new("RGB", (rows[0].size[0], sum(r.size[1] for r in rows)), HDR_BG)
    y = 0
    for r in rows:
        sheet.paste(r, (0, y))
        y += r.size[1]
    sheet.save(out_dir / "worst_frames_FIX1_vs_FIX2.png")

    (out_dir / "gifs_manifest.json").write_text(json.dumps(gif_manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print("\n=== ALL 6 MANDATORY GIFS VERIFIED ===")
    for k, v in gif_manifest.items():
        print(f"  {k:28s}: {v['size_wh']} frames={v['frames']} dur={v['duration_ms']}ms loop={v['loop']} bytes={v['bytes']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
