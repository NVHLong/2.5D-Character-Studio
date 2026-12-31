"""Audit FIX3 vs FIX4 (pockets, under-arm excess px at Wave 023/035/044 & Combined 073, Idle 046 holes,
ears, eyes, 230 PNGs) and export all required FIX4 comparison GIFs and 8-frame pocket sheets.
"""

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

from processing.wolf_fix3 import _count_interior_alpha_holes
from processing.wolf_w01 import _load_font, sha256_file

FPS = 20
DURATION_MS = 50
DARK_BG = (36, 49, 71)
WHITE_BG = (255, 255, 255)
GREEN_BG = (0, 255, 110)
HDR_BG = (14, 20, 32)
HDR_H = 44

FULL_CROP = (104, 28, 634, 825)
FULL_SIZE = (346, 520)

# Close-up covering belt pouch, jacket left hem, chest flap & sleeve pocket throughout 60f Wave!
POCKET_CROP = (255, 340, 480, 568)   # 225x228
POCKET_TILE = (270, 274)

# Close-up covering shoulder, scarf, under-arm void & upper jacket!
SHOULDER_CROP = (230, 320, 465, 515) # 235x195
SHOULDER_TILE = (330, 274)


def _comp_bg(rgba_path: Path, bg: Tuple[int, int, int], crop: Tuple[int, int, int, int], size: Tuple[int, int]) -> Image.Image:
    im = Image.open(rgba_path).convert("RGBA").crop(crop)
    bg_im = Image.new("RGBA", im.size, (*bg, 255))
    comp = Image.alpha_composite(bg_im, im).convert("RGB")
    return comp.resize(size, Image.Resampling.LANCZOS)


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

    bb = dr.textbbox((0, 0), right_badge, font=f_b)
    bw = (bb[2] - bb[0]) + 16
    bx0 = w - bw - 8
    dr.rounded_rectangle((bx0, 8, w - 8, HDR_H - 10), radius=5, fill=(24, 38, 58), outline=accent_rgb, width=1)
    dr.text((bx0 + 8, 12), right_badge, fill=(238, 245, 255), font=f_b)

    for x0, col_w, txt, col_rgb in col_labels:
        tb = dr.textbbox((0, 0), txt, font=f_col)
        tw = tb[2] - tb[0]
        tx = x0 + max(6, (col_w - tw) // 2)
        if tx + tw > bx0 - 8:
            tx = max(x0 + 4, bx0 - tw - 10)
        dr.text((tx, 11), txt, fill=col_rgb, font=f_col)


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


def _save_gif_verified(frames_rgb: Sequence[Image.Image], out_path: Path) -> Dict[str, Any]:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    pal = [im.convert("P", palette=Image.Palette.ADAPTIVE, colors=256) for im in frames_rgb]
    pal[0].save(
        out_path, format="GIF", save_all=True, append_images=pal[1:],
        duration=DURATION_MS, loop=0, optimize=False, disposal=2,
    )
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


def _under_arm_extra_vs_fix2(base_a: Path, fix2_a: Path, clip: str, fi: int) -> int:
    """Codex exact ROI x=[280,365), y=[425,483): background in FIX2 (<128) -> foreground in candidate (>=128)."""
    im_c = np.asarray(Image.open(base_a / clip / f"{fi:03d}.png").convert("RGBA"))
    im_2 = np.asarray(Image.open(fix2_a / clip / f"{fi:03d}.png").convert("RGBA"))
    return int(np.sum((im_2[425:483, 280:365, 3] < 128) & (im_c[425:483, 280:365, 3] >= 128)))


def _audit_230(base_a: Path, fix2_a: Path) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    tot_f, tot_isl, max_isl = 0, 0, 0
    tot_cs_f, max_cs_px = 0, 0
    for clip in ("frames_idle", "frames_wave", "frames_combined"):
        files = sorted((base_a / clip).glob("*.png"))
        isl_f, worst_isl = 0, None
        cs_f, worst_cs = 0, None
        foot_ys = []
        max_ua_extra = 0
        worst_ua_f = -1
        for i, p in enumerate(files):
            arr = np.asarray(Image.open(p).convert("RGBA"))
            fg = (arr[:, :, 3] >= 128).astype(np.uint8)
            ys = np.where(fg)[0]
            if len(ys):
                foot_ys.append(int(ys.max()))
            n, _, stats, _ = cv2.connectedComponentsWithStats(fg, connectivity=8)
            if n > 2:
                main_i = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
                off = int(sum(int(stats[k, cv2.CC_STAT_AREA]) for k in range(1, n) if k != main_i))
                if off > 0:
                    isl_f += 1
                    if worst_isl is None or off > worst_isl["off_area_px"]:
                        worst_isl = {"frame": i, "off_area_px": off}
            cb = _count_interior_alpha_holes(arr, (310, 335, 450, 410), min_area=4)
            if cb["total_area_px"] > 0:
                cs_f += 1
                if worst_cs is None or cb["total_area_px"] > worst_cs["total_area_px"]:
                    worst_cs = {"frame": i, **cb}
            if clip in ("frames_wave", "frames_combined"):
                ua = _under_arm_extra_vs_fix2(base_a, fix2_a, clip, i)
                if ua > max_ua_extra:
                    max_ua_extra = ua
                    worst_ua_f = i
        out[clip] = {
            "frames": len(files),
            "frames_with_islands": isl_f,
            "worst_island": worst_isl,
            "chin_shoulder_hole_frames": cs_f,
            "chin_shoulder_worst": worst_cs,
            "under_arm_roi_max_extra_vs_fix2_px": max_ua_extra,
            "under_arm_roi_worst_frame": worst_ua_f,
            "foot_bottom_range": [min(foot_ys), max(foot_ys)] if foot_ys else [0, 0],
        }
        tot_f += len(files)
        tot_isl += isl_f
        if worst_isl:
            max_isl = max(max_isl, worst_isl["off_area_px"])
        tot_cs_f += cs_f
        if worst_cs:
            max_cs_px = max(max_cs_px, worst_cs["total_area_px"])

    i46 = np.asarray(Image.open(base_a / "frames_idle/046.png").convert("RGBA"))
    w35 = np.asarray(Image.open(base_a / "frames_wave/035.png").convert("RGBA"))
    out["key_checks"] = {
        "wave_023_under_arm_extra_vs_fix2_px": _under_arm_extra_vs_fix2(base_a, fix2_a, "frames_wave", 23),
        "wave_035_under_arm_extra_vs_fix2_px": _under_arm_extra_vs_fix2(base_a, fix2_a, "frames_wave", 35),
        "wave_044_under_arm_extra_vs_fix2_px": _under_arm_extra_vs_fix2(base_a, fix2_a, "frames_wave", 44),
        "combined_073_under_arm_extra_vs_fix2_px": _under_arm_extra_vs_fix2(base_a, fix2_a, "frames_combined", 73),
        "idle_046_chin_shoulder_holes": _count_interior_alpha_holes(i46, (310, 335, 450, 410), min_area=4),
        "wave_035_eye_holes": _count_interior_alpha_holes(w35, (320, 225, 515, 360), min_area=2),
    }
    out["total_230"] = {
        "frames": tot_f,
        "frames_with_islands": tot_isl,
        "max_off_area_px": max_isl,
        "chin_shoulder_hole_frames": tot_cs_f,
        "chin_shoulder_max_hole_px": max_cs_px,
    }
    return out


def main() -> int:
    fix2_a = ROOT / "runs" / "wolf-lab" / "fix2" / "A"
    fix3_a = ROOT / "runs" / "wolf-lab" / "fix3" / "A"
    fix4_a = ROOT / "runs" / "wolf-lab" / "fix4" / "A"
    out_dir = ROOT / "runs" / "wolf-lab" / "fix4" / "comparison"
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Full 230-PNG + under-arm ROI + chin/shoulder + eye + ear audit (FIX3 vs FIX4)
    audit = {
        "FIX3": _audit_230(fix3_a, fix2_a),
        "FIX4": _audit_230(fix4_a, fix2_a),
    }
    (out_dir / "audit_fix3_vs_fix4.json").write_text(json.dumps(audit, indent=2, ensure_ascii=False), encoding="utf-8")
    print("=== FIX3 vs FIX4 KEY CHECKS ===")
    print(json.dumps({"FIX3": audit["FIX3"]["key_checks"], "FIX4": audit["FIX4"]["key_checks"]}, indent=2))
    print("=== FIX3 vs FIX4 230-FRAME TOTALS ===")
    print(json.dumps({"FIX3": audit["FIX3"]["total_230"], "FIX4": audit["FIX4"]["total_230"]}, indent=2))

    gifs: Dict[str, Any] = {}

    # 2. GIF 1: pockets_FIX3_FIX4.gif (close-up ALL pockets across all 60 Wave frames: FIX3 Light | FIX4 Light | FIX4 Dark | FIX4 Green)
    f_pock: List[Image.Image] = []
    for i in range(60):
        t1 = _comp_bg(fix3_a / "frames_wave" / f"{i:03d}.png", WHITE_BG, POCKET_CROP, POCKET_TILE)
        t2 = _comp_bg(fix4_a / "frames_wave" / f"{i:03d}.png", WHITE_BG, POCKET_CROP, POCKET_TILE)
        t3 = _comp_bg(fix4_a / "frames_wave" / f"{i:03d}.png", DARK_BG, POCKET_CROP, POCKET_TILE)
        t4 = _comp_bg(fix4_a / "frames_wave" / f"{i:03d}.png", GREEN_BG, POCKET_CROP, POCKET_TILE)
        star = " *" if i in (0, 9, 15, 23, 35, 44, 51, 55) else ""
        f_pock.append(_build_panel_frame(
            [t1, t2, t3, t4],
            [
                ("FIX3 (Light)", (255, 198, 122)),
                ("FIX4 (Light)", (113, 239, 204)),
                ("FIX4 (Dark)", (113, 239, 204)),
                ("FIX4 (Green)", (160, 255, 180)),
            ],
            f"Wave {i:02d}/59{star}",
        ))
    gifs["pockets_FIX3_FIX4.gif"] = _save_gif_verified(f_pock, out_dir / "pockets_FIX3_FIX4.gif")

    # 3. GIF 2: shoulder_FIX3_FIX4.gif (close-up shoulder, scarf & under-arm across 60 Wave frames: FIX3 Light | FIX4 Light | FIX4 Green)
    f_sh: List[Image.Image] = []
    for i in range(60):
        t1 = _comp_bg(fix3_a / "frames_wave" / f"{i:03d}.png", WHITE_BG, SHOULDER_CROP, SHOULDER_TILE)
        t2 = _comp_bg(fix4_a / "frames_wave" / f"{i:03d}.png", WHITE_BG, SHOULDER_CROP, SHOULDER_TILE)
        t3 = _comp_bg(fix4_a / "frames_wave" / f"{i:03d}.png", GREEN_BG, SHOULDER_CROP, SHOULDER_TILE)
        star = " *" if i in (23, 35, 44) else ""
        f_sh.append(_build_panel_frame(
            [t1, t2, t3],
            [("FIX3 Shoulder (Light)", (255, 198, 122)), ("FIX4 Shoulder (Light)", (113, 239, 204)), ("FIX4 Shoulder (Green)", (160, 255, 180))],
            f"Wave {i:02d}/59{star}",
        ))
    gifs["shoulder_FIX3_FIX4.gif"] = _save_gif_verified(f_sh, out_dir / "shoulder_FIX3_FIX4.gif")

    # 4. GIF 3: wave_FIX3_FIX4_full.gif (full-body synchronized FIX3 Light | FIX4 Light | FIX4 Dark, 60f)
    f_full: List[Image.Image] = []
    for i in range(60):
        t1 = _comp_bg(fix3_a / "frames_wave" / f"{i:03d}.png", WHITE_BG, FULL_CROP, FULL_SIZE)
        t2 = _comp_bg(fix4_a / "frames_wave" / f"{i:03d}.png", WHITE_BG, FULL_CROP, FULL_SIZE)
        t3 = _comp_bg(fix4_a / "frames_wave" / f"{i:03d}.png", DARK_BG, FULL_CROP, FULL_SIZE)
        f_full.append(_build_panel_frame(
            [t1, t2, t3],
            [("FIX3 Wave (Light)", (255, 198, 122)), ("FIX4 Wave (Light)", (113, 239, 204)), ("FIX4 Wave (Dark)", (113, 239, 204))],
            f"Wave {i:02d}/59",
        ))
    gifs["wave_FIX3_FIX4_full.gif"] = _save_gif_verified(f_full, out_dir / "wave_FIX3_FIX4_full.gif")

    # 5. GIF 4: FIX4_combined.gif (standalone FIX4 Combined, 110f x 50ms = 5.5s)
    f_comb: List[Image.Image] = []
    for i in range(110):
        t = _comp_bg(fix4_a / "frames_combined" / f"{i:03d}.png", DARK_BG, FULL_CROP, (380, 571))
        phase = "Idle" if i < 50 else "Wave"
        f_comb.append(_build_panel_frame([t], [(f"WOLF-01 FIX4 · {phase}", (113, 239, 204))], f"{i:03d}/109"))
    gifs["FIX4_combined.gif"] = _save_gif_verified(f_comb, out_dir / "FIX4_combined.gif")

    # 6. Exact 8-frame pocket table matching Codex's `codex-fix3-pockets.png` (Wave 000,009,015,023 / 035,044,051,055)!
    f8 = [0, 9, 15, 23, 35, 44, 51, 55]
    p8_crop = (255, 342, 468, 565)
    p8_sz = (240, 252)
    for tag, bg, out_name in [
        ("White BG", WHITE_BG, "pockets_8frames_FIX4_light.png"),
        ("Green BG", GREEN_BG, "pockets_8frames_FIX4_green.png"),
    ]:
        r1 = _build_panel_frame(
            [_comp_bg(fix4_a / f"frames_wave/{fi:03d}.png", bg, p8_crop, p8_sz) for fi in f8[:4]],
            [(f"Wave {fi:03d}", (113, 239, 204)) for fi in f8[:4]],
            f"FIX4 · {tag}",
        )
        r2 = _build_panel_frame(
            [_comp_bg(fix4_a / f"frames_wave/{fi:03d}.png", bg, p8_crop, p8_sz) for fi in f8[4:8]],
            [(f"Wave {fi:03d}", (113, 239, 204)) for fi in f8[4:8]],
            "Row 2",
        )
        sheet = Image.new("RGB", (r1.size[0], r1.size[1] + r2.size[1]), HDR_BG)
        sheet.paste(r1, (0, 0))
        sheet.paste(r2, (0, r1.size[1]))
        sheet.save(out_dir / out_name)

    # 7. Side-by-side Wave 023, 035, 044 & Idle 046 sheet (`FIX3` vs `FIX4` on White, Dark, Green!)
    cmp_rows = []
    for lbl, clip, fi, crop_b in [
        ("Wave 023", "frames_wave", 23, POCKET_CROP),
        ("Wave 035", "frames_wave", 35, POCKET_CROP),
        ("Wave 044", "frames_wave", 44, POCKET_CROP),
        ("Idle 046", "frames_idle", 46, SHOULDER_CROP),
    ]:
        sz = POCKET_TILE if clip == "frames_wave" else (270, 224)
        t1 = _comp_bg(fix3_a / clip / f"{fi:03d}.png", WHITE_BG, crop_b, sz)
        t2 = _comp_bg(fix4_a / clip / f"{fi:03d}.png", WHITE_BG, crop_b, sz)
        t3 = _comp_bg(fix4_a / clip / f"{fi:03d}.png", DARK_BG, crop_b, sz)
        t4 = _comp_bg(fix4_a / clip / f"{fi:03d}.png", GREEN_BG, crop_b, sz)
        cmp_rows.append(_build_panel_frame(
            [t1, t2, t3, t4],
            [("FIX3 (Light)", (255, 198, 122)), ("FIX4 (Light)", (113, 239, 204)), ("FIX4 (Dark)", (113, 239, 204)), ("FIX4 (Green)", (160, 255, 180))],
            lbl,
        ))
    cmp_sheet = Image.new("RGB", (cmp_rows[0].size[0], sum(r.size[1] for r in cmp_rows)), HDR_BG)
    y = 0
    for r in cmp_rows:
        cmp_sheet.paste(r, (0, y))
        y += r.size[1]
    cmp_sheet.save(out_dir / "key_frames_FIX3_vs_FIX4.png")

    (out_dir / "gifs_manifest.json").write_text(json.dumps(gifs, indent=2, ensure_ascii=False), encoding="utf-8")
    print("\n=== ALL 4 FIX4 COMPARISON GIFS VERIFIED ===")
    for k, v in gifs.items():
        print(f"  {k:28s}: {v['size_wh']} frames={v['frames']} dur={v['duration_ms']}ms loop={v['loop']} bytes={v['bytes']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
