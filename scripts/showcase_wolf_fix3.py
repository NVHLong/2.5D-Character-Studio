"""Audit FIX2 vs FIX3 (ears, head-local tip/root kinematics, chin/shoulder alpha holes, eye holes, 230 PNGs)
and export all synchronized FIX2 | FIX3 comparison GIFs and 2x 3-background verification sheets.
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

from processing.wolf_fix1 import WORK_SCALE, _solve_mats, build_fix1_rig_spec, eval_fix1_idle
from processing.wolf_fix3 import (
    EAR_L_ROOT_CTRL_2K,
    EAR_R_ROOT_CTRL_2K,
    _count_interior_alpha_holes,
    _eval_ear_root_y,
    eval_fix3_idle,
)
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

# Close-up crop strictly around BOTH ears + crown hair
EARS_CROP = (232, 48, 536, 256)      # 304x208
EARS_TILE = (360, 246)

# Close-up crop covering chin, scarf, left shoulder, eyes & waving hand near hair
CHIN_CROP = (180, 175, 530, 495)     # 350x320
CHIN_TILE = (280, 256)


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


def _compute_fix2_ear_head_local(fix2_a: Path) -> Dict[str, Any]:
    """Measure FIX2's rigid ear tip displacement & ear-root slip in head-local coordinates across Idle (60f)."""
    w02 = json.loads((fix2_a / "w02_manifest.json").read_text(encoding="utf-8"))
    rig_spec = build_fix1_rig_spec(w02, scale=WORK_SCALE)
    bones = rig_spec["bones"]
    bmap = {b["name"]: b for b in bones}
    res: Dict[str, Any] = {}
    for ename in ("ear_L", "ear_R"):
        # Load FIX2 ear mask at work scale (0.5x) to measure real root-edge pixels vs tip pixels!
        sw, sh = rig_spec["work_size_wh"]
        arr = np.asarray(Image.open(fix2_a / f"layers_visible/{ename}.png").convert("RGBA"))
        a_s = cv2.resize(arr[:, :, 3], (sw, sh), interpolation=cv2.INTER_AREA)
        ys, xs = np.where(a_s >= 128)
        pts = np.column_stack([xs.astype(np.float64), ys.astype(np.float64)])
        # Root pixels = bottom 15% of ear pixels in FIX2; tip pixel = bone tip
        y_cut = np.percentile(ys, 85)
        root_pts = pts[ys >= y_cut]
        tip_pt = np.array(bmap[ename]["tip"], dtype=np.float64)

        max_tip_disp = 0.0
        max_root_slip = 0.0
        worst_root_frame = 0
        for fi in range(60):
            mats = _solve_mats(bones, eval_fix1_idle(fi, 60))
            m_rel = np.linalg.inv(mats["head"]) @ mats[ename]
            tip_now = (m_rel @ np.array([tip_pt[0], tip_pt[1], 1.0]))[:2]
            max_tip_disp = max(max_tip_disp, float(np.linalg.norm(tip_now - tip_pt)))
            root_now = root_pts @ m_rel[:2, :2].T + m_rel[:2, 2]
            r_slip = float(np.linalg.norm(root_now - root_pts, axis=1).max())
            if r_slip > max_root_slip:
                max_root_slip = r_slip
                worst_root_frame = fi
        res[ename] = {
            "head_local_tip_amp_px": round(max_tip_disp, 2),
            "head_local_root_slip_px": round(max_root_slip, 2),
            "worst_root_slip_frame": worst_root_frame,
        }
    return res


def _audit_dir_full(base_a: Path) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    tot_f, tot_isl, max_isl_px = 0, 0, 0
    tot_cs_frames, max_cs_px = 0, 0
    for clip in ("frames_idle", "frames_wave", "frames_combined"):
        files = sorted((base_a / clip).glob("*.png"))
        isl_f, worst_isl = 0, None
        cs_f, worst_cs = 0, None
        foot_ys = []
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
        out[clip] = {
            "frames": len(files),
            "frames_with_islands": isl_f,
            "worst_island": worst_isl,
            "chin_shoulder_hole_frames": cs_f,
            "chin_shoulder_worst": worst_cs,
            "foot_bottom_range": [min(foot_ys), max(foot_ys)] if foot_ys else [0, 0],
        }
        tot_f += len(files)
        tot_isl += isl_f
        if worst_isl:
            max_isl_px = max(max_isl_px, worst_isl["off_area_px"])
        tot_cs_frames += cs_f
        if worst_cs:
            max_cs_px = max(max_cs_px, worst_cs["total_area_px"])

    # Targeted keyframe checks: Idle 046 chin/shoulder box & Wave 035 eye box
    i46 = np.asarray(Image.open(base_a / "frames_idle/046.png").convert("RGBA"))
    w35 = np.asarray(Image.open(base_a / "frames_wave/035.png").convert("RGBA"))
    out["key_checks"] = {
        "idle_046_chin_shoulder_310_335_450_410": _count_interior_alpha_holes(i46, (310, 335, 450, 410), min_area=4),
        "wave_035_eye_box_320_225_515_360": _count_interior_alpha_holes(w35, (320, 225, 515, 360), min_area=2),
    }
    out["total_230"] = {
        "frames": tot_f,
        "frames_with_islands": tot_isl,
        "max_off_area_px": max_isl_px,
        "chin_shoulder_hole_frames": tot_cs_frames,
        "chin_shoulder_max_hole_px": max_cs_px,
    }
    return out


def main() -> int:
    fix2_a = ROOT / "runs" / "wolf-lab" / "fix2" / "A"
    fix3_a = ROOT / "runs" / "wolf-lab" / "fix3" / "A"
    out_dir = ROOT / "runs" / "wolf-lab" / "fix3" / "comparison"
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Full Audit FIX2 vs FIX3 (including head-local ear tip amplitude & root slip!)
    fix2_ears_hl = _compute_fix2_ear_head_local(fix2_a)
    fix3_rig = json.loads((fix3_a / "rig.json").read_text(encoding="utf-8"))
    fix3_ears_hl = {
        "ear_L": {
            "head_local_tip_amp_px": fix3_rig["metrics"]["idle"]["ear_L_head_local_tip_amp_px"],
            "head_local_root_slip_px": fix3_rig["metrics"]["idle"]["ear_L_head_local_root_slip_px"],
        },
        "ear_R": {
            "head_local_tip_amp_px": fix3_rig["metrics"]["idle"]["ear_R_head_local_tip_amp_px"],
            "head_local_root_slip_px": fix3_rig["metrics"]["idle"]["ear_R_head_local_root_slip_px"],
        },
    }

    audit = {
        "ear_head_local_kinematics_idle": {"FIX2": fix2_ears_hl, "FIX3": fix3_ears_hl},
        "FIX2": _audit_dir_full(fix2_a),
        "FIX3": _audit_dir_full(fix3_a),
    }
    (out_dir / "audit_fix2_vs_fix3.json").write_text(json.dumps(audit, indent=2, ensure_ascii=False), encoding="utf-8")
    print("=== EAR HEAD-LOCAL KINEMATICS (FIX2 rigid vs FIX3 soft-mesh) ===")
    print(json.dumps(audit["ear_head_local_kinematics_idle"], indent=2))
    print("=== 230-PNG & CHIN/EYE AUDIT SUMMARY ===")
    print(json.dumps({
        "FIX2_total": audit["FIX2"]["total_230"],
        "FIX3_total": audit["FIX3"]["total_230"],
        "FIX2_keys": audit["FIX2"]["key_checks"],
        "FIX3_keys": audit["FIX3"]["key_checks"],
    }, indent=2))

    gifs_manifest: Dict[str, Any] = {}

    # 2. GIF 1: ears_FIX2_FIX3.gif (synchronized close-up BOTH ears across all 60 Idle frames: FIX2 Dark | FIX3 Dark | FIX3 Green)
    f_ears: List[Image.Image] = []
    for i in range(60):
        t1 = _comp_bg(fix2_a / "frames_idle" / f"{i:03d}.png", DARK_BG, EARS_CROP, EARS_TILE)
        t2 = _comp_bg(fix3_a / "frames_idle" / f"{i:03d}.png", DARK_BG, EARS_CROP, EARS_TILE)
        t3 = _comp_bg(fix3_a / "frames_idle" / f"{i:03d}.png", GREEN_BG, EARS_CROP, EARS_TILE)
        star = " *" if i in (10, 15, 20, 25, 35, 40) else ""
        f_ears.append(_build_panel_frame(
            [t1, t2, t3],
            [("FIX2 · Ears", (255, 198, 122)), ("FIX3 · Ears (Dark)", (113, 239, 204)), ("FIX3 · Ears (Green)", (160, 255, 180))],
            f"Idle {i:03d}/059{star}",
        ))
    gifs_manifest["ears_FIX2_FIX3.gif"] = _save_gif_verified(f_ears, out_dir / "ears_FIX2_FIX3.gif")

    # 3. GIF 2: chin_shoulder_FIX2_FIX3.gif (40 frames: Idle 036..055 covering Idle 046 + Wave 026..045 covering Wave 035!)
    cs_seq = [("frames_idle", i, f"Idle {i:03d}" + (" *" if i == 46 else "")) for i in range(36, 56)] + [
        ("frames_wave", i, f"Wave {i:03d}" + (" *" if i == 35 else "")) for i in range(26, 46)
    ]
    f_cs: List[Image.Image] = []
    for clip_dir, fi, badge in cs_seq:
        t1 = _comp_bg(fix2_a / clip_dir / f"{fi:03d}.png", WHITE_BG, CHIN_CROP, CHIN_TILE)
        t2 = _comp_bg(fix3_a / clip_dir / f"{fi:03d}.png", WHITE_BG, CHIN_CROP, CHIN_TILE)
        t3 = _comp_bg(fix3_a / clip_dir / f"{fi:03d}.png", DARK_BG, CHIN_CROP, CHIN_TILE)
        t4 = _comp_bg(fix3_a / clip_dir / f"{fi:03d}.png", GREEN_BG, CHIN_CROP, CHIN_TILE)
        f_cs.append(_build_panel_frame(
            [t1, t2, t3, t4],
            [
                ("FIX2 (Light)", (255, 198, 122)),
                ("FIX3 (Light)", (113, 239, 204)),
                ("FIX3 (Dark)", (113, 239, 204)),
                ("FIX3 (Green)", (160, 255, 180)),
            ],
            badge,
        ))
    gifs_manifest["chin_shoulder_FIX2_FIX3.gif"] = _save_gif_verified(f_cs, out_dir / "chin_shoulder_FIX2_FIX3.gif")

    # 4. GIF 3: idle_FIX2_FIX3_full.gif (60 frames synchronized full-body Idle: FIX2 White | FIX3 White | FIX3 Dark)
    f_idle: List[Image.Image] = []
    for i in range(60):
        t1 = _comp_bg(fix2_a / "frames_idle" / f"{i:03d}.png", WHITE_BG, FULL_CROP, FULL_SIZE)
        t2 = _comp_bg(fix3_a / "frames_idle" / f"{i:03d}.png", WHITE_BG, FULL_CROP, FULL_SIZE)
        t3 = _comp_bg(fix3_a / "frames_idle" / f"{i:03d}.png", DARK_BG, FULL_CROP, FULL_SIZE)
        f_idle.append(_build_panel_frame(
            [t1, t2, t3],
            [("FIX2 Idle (Light)", (255, 198, 122)), ("FIX3 Idle (Light)", (113, 239, 204)), ("FIX3 Idle (Dark)", (113, 239, 204))],
            f"Idle {i:02d}/59",
        ))
    gifs_manifest["idle_FIX2_FIX3_full.gif"] = _save_gif_verified(f_idle, out_dir / "idle_FIX2_FIX3_full.gif")

    # 5. GIF 4: wave_FIX2_FIX3_full.gif (60 frames synchronized full-body Wave: FIX2 White | FIX3 White | FIX3 Dark)
    f_wave: List[Image.Image] = []
    for i in range(60):
        t1 = _comp_bg(fix2_a / "frames_wave" / f"{i:03d}.png", WHITE_BG, FULL_CROP, FULL_SIZE)
        t2 = _comp_bg(fix3_a / "frames_wave" / f"{i:03d}.png", WHITE_BG, FULL_CROP, FULL_SIZE)
        t3 = _comp_bg(fix3_a / "frames_wave" / f"{i:03d}.png", DARK_BG, FULL_CROP, FULL_SIZE)
        f_wave.append(_build_panel_frame(
            [t1, t2, t3],
            [("FIX2 Wave (Light)", (255, 198, 122)), ("FIX3 Wave (Light)", (113, 239, 204)), ("FIX3 Wave (Dark)", (113, 239, 204))],
            f"Wave {i:02d}/59",
        ))
    gifs_manifest["wave_FIX2_FIX3_full.gif"] = _save_gif_verified(f_wave, out_dir / "wave_FIX2_FIX3_full.gif")

    # 6. GIF 5: FIX3_combined.gif (110 frames standalone FIX3 Combined @ 20fps = 5.5s)
    f_comb: List[Image.Image] = []
    for i in range(110):
        t = _comp_bg(fix3_a / "frames_combined" / f"{i:03d}.png", DARK_BG, FULL_CROP, (380, 571))
        phase = "Idle" if i < 50 else "Wave"
        f_comb.append(_build_panel_frame([t], [(f"WOLF-01 FIX3 · {phase}", (113, 239, 204))], f"{i:03d}/109"))
    gifs_manifest["FIX3_combined.gif"] = _save_gif_verified(f_comb, out_dir / "FIX3_combined.gif")

    # 7. High-res 2x static comparison sheets (FIX2 vs FIX3 on White, Dark, Green!)
    ear_rows = []
    for fi in (15, 20, 38, 40):
        t1 = _comp_bg(fix2_a / "frames_idle" / f"{fi:03d}.png", DARK_BG, EARS_CROP, EARS_TILE)
        t2 = _comp_bg(fix3_a / "frames_idle" / f"{fi:03d}.png", WHITE_BG, EARS_CROP, EARS_TILE)
        t3 = _comp_bg(fix3_a / "frames_idle" / f"{fi:03d}.png", DARK_BG, EARS_CROP, EARS_TILE)
        t4 = _comp_bg(fix3_a / "frames_idle" / f"{fi:03d}.png", GREEN_BG, EARS_CROP, EARS_TILE)
        ear_rows.append(_build_panel_frame(
            [t1, t2, t3, t4],
            [("FIX2 (Dark)", (255, 198, 122)), ("FIX3 (White)", (113, 239, 204)), ("FIX3 (Dark)", (113, 239, 204)), ("FIX3 (Green)", (160, 255, 180))],
            f"Idle {fi:03d}",
        ))
    ear_sheet = Image.new("RGB", (ear_rows[0].size[0], sum(r.size[1] for r in ear_rows)), HDR_BG)
    y = 0
    for r in ear_rows:
        ear_sheet.paste(r, (0, y))
        y += r.size[1]
    ear_sheet.save(out_dir / "ears_keyframes_FIX2_vs_FIX3.png")

    p2_rows = []
    for tag, clip_dir, fi in [("Idle 046", "frames_idle", 46), ("Wave 035", "frames_wave", 35)]:
        t1 = _comp_bg(fix2_a / clip_dir / f"{fi:03d}.png", GREEN_BG, CHIN_CROP, CHIN_TILE)
        t2 = _comp_bg(fix3_a / clip_dir / f"{fi:03d}.png", WHITE_BG, CHIN_CROP, CHIN_TILE)
        t3 = _comp_bg(fix3_a / clip_dir / f"{fi:03d}.png", DARK_BG, CHIN_CROP, CHIN_TILE)
        t4 = _comp_bg(fix3_a / clip_dir / f"{fi:03d}.png", GREEN_BG, CHIN_CROP, CHIN_TILE)
        p2_rows.append(_build_panel_frame(
            [t1, t2, t3, t4],
            [("FIX2 (Green)", (255, 198, 122)), ("FIX3 (White)", (113, 239, 204)), ("FIX3 (Dark)", (113, 239, 204)), ("FIX3 (Green)", (160, 255, 180))],
            tag,
        ))
    p2_sheet = Image.new("RGB", (p2_rows[0].size[0], sum(r.size[1] for r in p2_rows)), HDR_BG)
    y = 0
    for r in p2_rows:
        p2_sheet.paste(r, (0, y))
        y += r.size[1]
    p2_sheet.save(out_dir / "chin_eyes_FIX2_vs_FIX3.png")

    (out_dir / "gifs_manifest.json").write_text(json.dumps(gifs_manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print("\n=== ALL 5 FIX3 COMPARISON GIFS VERIFIED ===")
    for k, v in gifs_manifest.items():
        print(f"  {k:30s}: {v['size_wh']} frames={v['frames']} dur={v['duration_ms']}ms loop={v['loop']} bytes={v['bytes']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
