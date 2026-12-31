"""Render Walk + Wave ("Đi bộ vẫy tay") for the red-scarf WOLF-01 FIX4 rig (v2 upgraded gait).

Upgrades in v2 (preserving 100% of existing FIX4 Wave/Idle/Combined/Walk outputs untouched):
1. Custom right-facing left boot (`expressions/boot_L_walk_custom.png`) fitted seamlessly over `leg_L`.
2. Narrowed stance width from 187 px -> 147 px (+20 px on boot_L, -20 px on boot_R in work coords).
3. Shortened stride (+/-17.5 px) + 2.5D depth motion (perspective scale & 3/4 ground-plane parallax).
4. Center-of-mass weight shift squarely onto the true stance foot (+dx when boot_R supports, -dx when boot_L supports).
5. Physical heel-strike landing (-12.5 deg pivoted on heel) & toe-off push-off (+15.0 deg pivoted on toe/ball).
6. Reduced knee bend (lower swing lift & gentler thigh angle) + livelier body bounce (~13.6 px p2p hips bounce).
7. Fixed 20 FPS (50 ms/frame, 72 frames = 3.60 s, 3 exact seamless 24-frame walk cycles) for fair comparison.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageSequence

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from processing.wolf_fix1 import (
    WORK_SCALE,
    _build_custom_soft_mesh,
    _make_rear_margin,
    _prep_crop,
    _render_mesh_premul,
    _render_rigid_premul,
)
from processing.wolf_fix3 import _count_interior_alpha_holes, eval_fix3_wave
from processing.wolf_fix4 import _prepare_fix4_scene
from processing.wolf_w01 import _load_font, sha256_file

FPS = 20
DURATION_MS = 50
WALK_CYCLES = 3
FRAMES_PER_CYCLE = 24
TOTAL_FRAMES = WALK_CYCLES * FRAMES_PER_CYCLE  # 72 frames = 3.60s exact seamless loop @ 20 FPS

# Exact stance narrowing: rest distance = 353.5 - 166.5 = 187.0 px -> 147.0 px (-40 px total)
STANCE_NARROW_HALF = 20.0
STRIDE_AMP_X = 17.5

# Contact anchor points in work coordinates (0.5x of 830x1465) for physical heel-strike & toe-off
BOOT_CONTACTS = {
    "L": {"pivot": (166.5, 721.0), "heel": (138.0, 721.0), "toe": (224.0, 721.0)},
    "R": {"pivot": (353.5, 717.5), "heel": (302.0, 717.5), "toe": (388.0, 717.5)},
}

DARK_BG = (36, 49, 71)
WHITE_BG = (255, 255, 255)
GREEN_BG = (0, 255, 110)
HDR_BG = (14, 20, 32)
HDR_H = 44
FULL_CROP = (104, 28, 634, 825)


def _smootherstep(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return x * x * x * (x * (x * 6.0 - 15.0) + 10.0)


def _rot_scale_mat(
    pivot: Sequence[float],
    deg: float,
    tx: float = 0.0,
    ty: float = 0.0,
    sx: float = 1.0,
    sy: float = 1.0,
) -> np.ndarray:
    px, py = float(pivot[0]), float(pivot[1])
    rad = math.radians(deg)
    c, s = math.cos(rad), math.sin(rad)
    t1 = np.array([[1.0, 0.0, -px], [0.0, 1.0, -py], [0.0, 0.0, 1.0]], dtype=np.float64)
    sc = np.array([[sx, 0.0, 0.0], [0.0, sy, 0.0], [0.0, 0.0, 1.0]], dtype=np.float64)
    rt = np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]], dtype=np.float64)
    t2 = np.array([[1.0, 0.0, px + tx], [0.0, 1.0, py + ty], [0.0, 0.0, 1.0]], dtype=np.float64)
    return t2 @ rt @ sc @ t1


def _solve_mats_with_depth(bones: Sequence[Dict[str, Any]], pose: Dict[str, Any]) -> Dict[str, np.ndarray]:
    angles = pose["angles"]
    trans = pose.get("trans", {})
    scales = pose.get("scales", {})
    mats: Dict[str, np.ndarray] = {}
    for b in bones:
        nm = b["name"]
        pm = mats[b["parent"]] if b["parent"] is not None else np.eye(3, dtype=np.float64)
        tx, ty = trans.get(nm, (0.0, 0.0))
        sc = scales.get(nm, 1.0)
        sx, sy = (float(sc[0]), float(sc[1])) if isinstance(sc, (tuple, list)) else (float(sc), float(sc))
        mats[nm] = pm @ _rot_scale_mat(b["pivot"], float(angles.get(nm, 0.0)), tx=tx, ty=ty, sx=sx, sy=sy)
    return mats


def _render_frame_with_depth(
    pose: Dict[str, Any],
    rig_spec: Dict[str, Any],
    scene: Dict[str, Any],
) -> Tuple[np.ndarray, List[List[float]], int, Dict[str, np.ndarray]]:
    cw, ch = rig_spec["canvas_size_wh"]
    pad_l, _, pad_t, _ = rig_spec["padding_lrtb"]
    bones = rig_spec["bones"]
    mats = _solve_mats_with_depth(bones, pose)

    segs: List[List[float]] = []
    for b in bones:
        m = mats[b["name"]]
        p0 = (m @ np.array([b["pivot"][0], b["pivot"][1], 1.0]))[:2] + np.array([pad_l, pad_t])
        p1 = (m @ np.array([b["tip"][0], b["tip"][1], 1.0]))[:2] + np.array([pad_l, pad_t])
        segs.append([round(float(p0[0]), 2), round(float(p0[1]), 2), round(float(p1[0]), 2), round(float(p1[1]), 2)])

    canvas = np.zeros((ch, cw, 4), dtype=np.float32)
    eye_st = pose["eye_state"]
    hand_st = pose["hand_L_state"]
    flips = 0
    for it in scene["items"]:
        k = it["kind"]
        if k == "eye_slot":
            tex, org = scene["eye_sprites"][it["side"]][eye_st]
            _render_rigid_premul(canvas, tex, org, mats["head"], pad_l, pad_t)
        elif k == "hand_L_slot":
            tex, org = scene["hand_sprites"][hand_st]
            _render_rigid_premul(canvas, tex, org, mats["glove_L"], pad_l, pad_t)
        elif k == "soft_mesh":
            flips += _render_mesh_premul(canvas, it["mesh"], mats, pad_l, pad_t)
        else:
            _render_rigid_premul(canvas, it["tex"], it["origin"], mats[it["bone"]], pad_l, pad_t)

    a_c = np.clip(canvas[:, :, 3:4], 0.0, 1.0)
    rgb_c = np.where(a_c > 1e-5, np.clip(canvas[:, :, :3] / np.maximum(a_c, 1e-5), 0.0, 1.0), 0.0)
    out = np.dstack([np.clip(np.rint(rgb_c * 255.0), 0, 255).astype(np.uint8), np.clip(np.rint(a_c * 255.0), 0, 255).astype(np.uint8)])
    return out, segs, flips, mats


def _pivot_comp_for_contact(pivot: Tuple[float, float], contact: Tuple[float, float], deg: float) -> Tuple[float, float]:
    """Compute bone pivot translation (dx, dy) so rotating by `deg` around `pivot` keeps `contact` fixed."""
    rad = math.radians(deg)
    c, s = math.cos(rad), math.sin(rad)
    vx = contact[0] - pivot[0]
    vy = contact[1] - pivot[1]
    rx = c * vx - s * vy
    ry = s * vx + c * vy
    return (vx - rx, vy - ry)


def _eval_foot_gait(p: float, side: str) -> Tuple[float, float, float, float, float]:
    """Evaluate biomechanically grounded gait for one foot at phase p in [0, 1).

    Phases (character walking toward +x right):
      - [0.00, 0.14): Heel-strike -> foot-flat (toe angled UP -12.5 deg -> 0 deg around HEEL).
      - [0.14, 0.36): Mid-stance (flat sole on ground, gliding backward smoothly).
      - [0.36, 0.54): Heel-off -> toe-off (heel peels UP 0 deg -> +15.0 deg around TOE/BALL).
      - [0.54, 1.00): Swing phase (low smooth ground clearance -14.5 px, gentle ankle roll +15 -> -12.5 deg).

    Returns: (stride_dx, total_dy, boot_deg, swing_lift_norm, depth_signal)
    """
    p = p % 1.0
    cfg = BOOT_CONTACTS[side]
    piv, heel, toe = cfg["pivot"], cfg["heel"], cfg["toe"]

    if p < 0.54:
        # Stance phase: foot travels smoothly backward from +STRIDE_AMP_X to -STRIDE_AMP_X
        st_u = p / 0.54
        stride_dx = STRIDE_AMP_X * (1.0 - 2.0 * st_u)
        lift_norm = 0.0
        if p < 0.14:
            # Heel-strike landing: heel stays locked on ground while toe rolls smoothly flat
            t = _smootherstep(p / 0.14)
            boot_deg = -12.5 * (1.0 - t)
            cx, cy = _pivot_comp_for_contact(piv, heel, boot_deg)
        elif p < 0.36:
            # Flat stance support
            boot_deg = 0.0
            cx, cy = 0.0, 0.0
        else:
            # Toe-off push-off: toe stays planted on ground while heel lifts & drives forward
            t = _smootherstep((p - 0.36) / 0.18)
            boot_deg = 15.0 * t
            cx, cy = _pivot_comp_for_contact(piv, toe, boot_deg)
        lift_dy = 0.0
    else:
        # Swing phase: smooth S-curve advance from -STRIDE_AMP_X to +STRIDE_AMP_X
        sw_u = (p - 0.54) / 0.46
        stride_dx = STRIDE_AMP_X * (-1.0 + 2.0 * _smootherstep(sw_u))
        # Lower swing lift -> straighter knee, crisp ground clearance
        lift_norm = math.sin(math.pi * sw_u) ** 1.25
        lift_dy = -14.5 * lift_norm
        # Smooth ankle pitch from trailing toe-off (+15) -> neutral passing -> heel-strike prep (-12.5)
        if sw_u < 0.50:
            t = _smootherstep(sw_u / 0.50)
            boot_deg = 15.0 * (1.0 - t)
            # Smoothly blend out toe-pivot compensation into airborne swing
            cx_t, cy_t = _pivot_comp_for_contact(piv, toe, boot_deg)
            cx, cy = cx_t * (1.0 - t), cy_t * (1.0 - t)
        else:
            t = _smootherstep((sw_u - 0.50) / 0.50)
            boot_deg = -12.5 * t
            # Smoothly blend in heel-pivot compensation right before heel-strike
            cx_h, cy_h = _pivot_comp_for_contact(piv, heel, boot_deg)
            cx, cy = cx_h * t, cy_h * t

    # 2.5D depth signal in [-1, +1]: slightly closer/larger as foot swings forward & passes
    depth_sig = math.cos(math.tau * (p - 0.15))
    return (stride_dx + cx, cy + lift_dy, boot_deg, lift_norm, depth_sig)


def eval_fix4_walk_wave(frame_idx: int, total_frames: int = TOTAL_FRAMES) -> Dict[str, Any]:
    """Upgraded Walk + Wave combining biomechanically refined gait with FIX4's full waving choreography."""
    u = (frame_idx % total_frames) / float(total_frames)
    u_cyc = (WALK_CYCLES * u) % 1.0
    tw = math.tau * u_cyc
    sw = math.sin(tw)
    cw = math.cos(tw)

    pose = eval_fix3_wave(frame_idx % total_frames, total_frames=total_frames)
    a = pose["angles"]
    d = pose["trans"]
    sc: Dict[str, float] = {}
    pose["scales"] = sc

    # Exact lift/bend/wave_osc matching FIX4 Wave
    if u < 0.04 or u > 0.96:
        lift = 0.0
    elif u < 0.24:
        lift = _smootherstep((u - 0.04) / 0.20)
    elif u <= 0.76:
        lift = 1.0
    else:
        lift = 1.0 - _smootherstep((u - 0.76) / 0.20)

    if u < 0.07 or u > 0.93:
        bend = 0.0
    elif u < 0.27:
        bend = _smootherstep((u - 0.07) / 0.20)
    elif u <= 0.73:
        bend = 1.0
    else:
        bend = 1.0 - _smootherstep((u - 0.73) / 0.20)

    if 0.22 <= u <= 0.78:
        wu = (u - 0.22) / 0.56
        env = math.sin(math.pi * wu) ** 0.75
        wave_osc = math.sin(math.tau * 2.0 * wu) * env
    else:
        wave_osc = 0.0

    # Cheerful blink right in the middle of the wave
    blink_start = int(round(0.565 * total_frames))
    if frame_idx in (blink_start, blink_start + 6):
        pose["eye_state"] = "half"
    elif blink_start + 1 <= frame_idx <= blink_start + 5:
        pose["eye_state"] = "closed"
    else:
        pose["eye_state"] = "open"

    # 1. Weight shift squarely onto the TRUE stance foot + livelier vertical body bounce!
    #    u_cyc in [0.0, 0.5]: boot_R (RIGHT, +x) is stance -> hips shift RIGHT (+dx)!
    #    u_cyc in [0.5, 1.0]: boot_L (LEFT, -x) is stance  -> hips shift LEFT  (-dx)!
    #    Vertical bounce: lowest ("Down" cushioning) at u_cyc ~ 0.10 & 0.60 right after each heel-strike,
    #    highest ("Passing / Up") at u_cyc ~ 0.35 & 0.85 rising over the straight stance leg (~13.6 px p2p)!
    weight_shift_x = 8.5 * math.sin(tw)
    bounce_down = math.cos(2.0 * tw - 0.62)  # +1 at Down (u_cyc=0.10, 0.60), -1 at Up/Passing (0.35, 0.85)
    hips_dy = 6.8 * bounce_down - 2.6
    d["hips"] = (weight_shift_x, hips_dy)
    d["torso"] = (0.0, 1.8 * math.cos(2.0 * tw - 1.05))
    # Subtle 2.5D depth breathing on upper body
    sc["hips"] = 1.0 + 0.008 * math.cos(2.0 * tw - 0.62)

    # Pelvic tilt into stance leg + torso counter-balance
    a["hips"] = -1.5 * sw
    a["torso"] = 2.2 * sw + 1.4 * lift

    # 2. Narrowed stance (187 -> 147 px), shortened stride (+/-17.5 px), heel-strike & toe-off,
    #    reduced knee bend, and 2.5D depth motion!
    #    p_R = u_cyc (stance 0..0.54, swing 0.54..1.0), p_L = (u_cyc + 0.5) % 1.0
    for side, p_foot, neutral_x, base_depth_y, base_scale in (
        ("L", (u_cyc + 0.50) % 1.0, +STANCE_NARROW_HALF, +2.0, 1.010),
        ("R", u_cyc,                -STANCE_NARROW_HALF, -2.0, 0.985),
    ):
        fdx, fdy, b_deg, lift_norm, depth_sig = _eval_foot_gait(p_foot, side)
        # Subtle 3/4 depth ground parallax (+y slightly closer/lower, -y slightly further/higher)
        depth_y = base_depth_y + 1.6 * depth_sig
        d[f"boot_{side}"] = (neutral_x + fdx, fdy + depth_y)
        a[f"boot_{side}"] = b_deg
        sc[f"boot_{side}"] = base_scale + 0.024 * depth_sig
        sc[f"leg_{side}_top"] = 1.0 + 0.012 * depth_sig
        # Reduced knee bend: gentle thigh angle keeping leg straighter and cleaner
        a[f"leg_{side}_top"] = -0.075 * fdx - 2.0 * lift_norm

    # 3. Left arm: smooth blend from walk arm swing into exact FIX4 waving + lively walk-bounce coupling
    #    When boot_L steps forward (p_L near 0 -> u_cyc near 0.5, cw = -1), arm_L swings back (+deg)
    walk_sl = -7.5 * cw
    walk_fa = -2.4 * cw - 1.5
    walk_gl = -1.2 * cw
    b_arm = math.sin(2.0 * tw - 0.80)
    wave_sl = 76.0 * lift + 3.5 * wave_osc + 2.4 * lift * b_arm
    wave_fa = 82.0 * bend + 9.0 * wave_osc + 3.2 * lift * math.sin(2.0 * tw - 1.15)
    wave_gl = 18.0 * wave_osc + 2.2 * lift * math.sin(2.0 * tw - 1.40)
    a["sleeve_L"] = (1.0 - lift) * walk_sl + lift * wave_sl
    a["forearm_L"] = (1.0 - lift) * walk_fa + lift * wave_fa
    a["glove_L"] = (1.0 - lift) * walk_gl + lift * wave_gl

    # 4. Right arm: opposite-phase walk swing + subtle 2.5D depth scale
    #    When boot_R is forward (p_R=0, cw=+1), arm_R swings back (+deg, slightly smaller/further in depth)
    arm_r_swing = 7.5 * cw
    a["arm_R"] = arm_r_swing - 2.6 * lift
    sc["arm_R"] = 1.0 - 0.022 * cw

    # 5. Head, soft-mesh ears, hair, scarf & tail secondary bounce (amplified cleanly for livelier body bounce!)
    a["head"] = -1.8 * sw - 3.6 * lift + 1.2 * wave_osc + 1.5 * math.sin(2.0 * tw - 0.95)
    a["ear_L"] += 3.2 * math.sin(2.0 * tw - 0.95)
    a["ear_R"] -= 3.2 * math.sin(2.0 * tw - 0.95)
    a["hair_sway_L"] = 5.5 * math.sin(2.0 * tw - 1.05) + 1.8 * sw
    a["hair_sway_R"] = -5.5 * math.sin(2.0 * tw - 1.05) + 1.8 * sw

    a["scarf_neck"] = -1.1 * math.sin(2.0 * tw - 0.75)
    a["scarf_tail_root"] = 5.0 * math.sin(tw - 0.55) + 3.0 * math.sin(2.0 * tw - 0.95)
    a["scarf_tail_tip"] = 7.8 * math.sin(tw - 1.15) + 4.2 * math.sin(2.0 * tw - 1.40)

    a["tail_root"] = 4.6 * sw + 1.8 * math.sin(tw - 0.40)
    a["tail_mid"] = 11.5 * math.sin(tw - 0.65)
    a["tail_tip"] = 15.5 * math.sin(tw - 1.30)

    return pose


def _comp_bg(im_rgba: Image.Image, bg: Tuple[int, int, int], crop: Tuple[int, int, int, int], size: Tuple[int, int]) -> Image.Image:
    im = im_rgba.crop(crop)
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


def _prepare_walk_scene(a_dir: Path, w02: Dict[str, Any], spec: Dict[str, Any]) -> Dict[str, Any]:
    scene = _prepare_fix4_scene(a_dir, w02, spec)
    sw, sh = spec["work_size_wh"]
    bone_map = {b["name"]: b for b in spec["bones"]}
    anc = w02["anchors"]
    elx, ely = anc["eye_L"][0] * WORK_SCALE, anc["eye_L"][1] * WORK_SCALE
    erx, ery = anc["eye_R"][0] * WORK_SCALE, anc["eye_R"][1] * WORK_SCALE
    esp = max(20.0, erx - elx)
    face_box_s = (elx - 0.55 * esp, ely - 0.65 * esp, erx + 0.45 * esp, max(ely, ery) + 0.72 * esp)

    def _downscale_rgba(arr_2k: np.ndarray) -> np.ndarray:
        return np.asarray(Image.fromarray(arr_2k, "RGBA").resize((sw, sh), Image.Resampling.LANCZOS))

    rgba_2k = np.asarray(Image.open(ROOT / "runs/wolf-lab/fix4/w01/A_rgba.png").convert("RGBA"))
    lum_2k = rgba_2k[:, :, 0] * 0.299 + rgba_2k[:, :, 1] * 0.587 + rgba_2k[:, :, 2] * 0.114
    a_2k = rgba_2k[:, :, 3] >= 128

    def _load_2k(rel: str) -> np.ndarray:
        return np.asarray(Image.open(a_dir / rel).convert("RGBA"))

    to_m = _load_2k("layers_visible/torso_outfit.png")[:, :, 3] > 0
    leg_l_2k = _load_2k("layers_visible/leg_L.png").copy()
    # Trim the tiny 19px stray old-boot cuff rim hook at bottom-left of leg_L (y>=1204, x<289)
    yy_2k, xx_2k = np.indices(leg_l_2k.shape[:2])
    leg_l_2k[(yy_2k >= 1204) & (xx_2k < 289)] = 0
    ll_m = leg_l_2k[:, :, 3] > 0
    lr_m = _load_2k("layers_visible/leg_R.png")[:, :, 3] > 0
    br_m = _load_2k("layers_visible/boot_R.png")[:, :, 3] > 0

    custom_boot_path = a_dir / "expressions" / "boot_L_walk_custom.png"
    if custom_boot_path.exists():
        boot_l_2k = np.asarray(Image.open(custom_boot_path).convert("RGBA"))
    else:
        boot_l_2k = _load_2k("layers_visible/boot_L.png")
    bl_m = boot_l_2k[:, :, 3] > 0

    # Clean vertical-only leg joint margins (tucked strictly into shorts & boot cuff — zero arm/glove sideways cloud!)
    leg_l_clean = _make_rear_margin(rgba_2k, ll_m, to_m | bl_m, ll_m & (lum_2k > 170) & a_2k, radius_px=24)
    leg_r_clean = _make_rear_margin(rgba_2k, lr_m, to_m | br_m, lr_m & (lum_2k > 170) & a_2k, radius_px=16)
    k_v = cv2.getStructuringElement(cv2.MORPH_RECT, (1, 45))
    for arr_m, leg_mask in ((leg_l_clean, ll_m), (leg_r_clean, lr_m)):
        vert_band = cv2.dilate(leg_mask.astype(np.uint8), k_v) > 0
        arr_m[~vert_band] = 0

    for it in scene["items"]:
        if it["name"] == "boot_L":
            prep = _prep_crop(_downscale_rgba(boot_l_2k))
            if prep:
                it["tex"], it["origin"] = prep
        elif it["name"] == "leg_L":
            msh = _build_custom_soft_mesh(_downscale_rgba(leg_l_2k), "leg_L", bone_map, face_box_s)
            if msh:
                it["mesh"] = msh
        elif it["name"] == "patch:leg_L_joint_margins":
            msh = _build_custom_soft_mesh(_downscale_rgba(leg_l_clean), "leg_L", bone_map, face_box_s)
            if msh:
                it["mesh"] = msh
        elif it["name"] == "patch:leg_R_joint_margins":
            msh = _build_custom_soft_mesh(_downscale_rgba(leg_r_clean), "leg_R", bone_map, face_box_s)
            if msh:
                it["mesh"] = msh

    return scene


def main() -> int:
    a_dir = ROOT / "runs" / "wolf-lab" / "fix4" / "A"
    out_dir = a_dir / "frames_walk_wave"
    cmp_dir = ROOT / "runs" / "wolf-lab" / "fix4" / "comparison"
    out_dir.mkdir(parents=True, exist_ok=True)
    cmp_dir.mkdir(parents=True, exist_ok=True)

    rig = json.loads((a_dir / "rig.json").read_text(encoding="utf-8"))
    spec = rig["rig_spec"]
    w02 = json.loads((a_dir / "w02_manifest.json").read_text(encoding="utf-8"))
    scene = _prepare_walk_scene(a_dir, w02, spec)

    ear_meshes = {it["name"]: it["mesh"] for it in scene["items"] if it["name"] in ("ear_L", "ear_R")}

    def _measure_ear(ear_name: str, mats: Dict[str, np.ndarray]) -> Tuple[float, float]:
        msh = ear_meshes[ear_name]
        uv = msh["uv"]
        weights = msh["weights"]
        m_rel_ear = np.linalg.inv(mats["head"]) @ mats[ear_name]
        dst_hl = uv * weights["head"][:, None] + (uv @ m_rel_ear[:2, :2].T + m_rel_ear[:2, 2]) * weights[ear_name][:, None]
        disp = np.linalg.norm(dst_hl - uv, axis=1)
        root_mask = weights[ear_name] <= 1e-6
        tip_mask = weights[ear_name] >= 0.95
        return (
            float(disp[tip_mask].max()) if np.any(tip_mask) else float(disp.max()),
            float(disp[root_mask].max()) if np.any(root_mask) else 0.0,
        )

    for old in out_dir.glob("*.png"):
        old.unlink()

    lines: List[List[List[float]]] = []
    gif_frames: List[Image.Image] = []
    rgba_cache: Dict[int, Image.Image] = {}

    max_flips = 0
    isl_f, worst_isl, worst_isl_f = 0, 0, -1
    el_t, el_r, er_t, er_r = 0.0, 0.0, 0.0, 0.0
    foot_ys: List[int] = []
    hips_ys: List[float] = []
    hips_xs: List[float] = []
    stance_dists: List[float] = []

    for i in range(TOTAL_FRAMES):
        pose = eval_fix4_walk_wave(i, TOTAL_FRAMES)
        rgba_arr, seg, flips, mats = _render_frame_with_depth(pose, spec, scene)
        im = Image.fromarray(rgba_arr, "RGBA")
        im.save(out_dir / f"{i:03d}.png", compress_level=2)
        lines.append(seg)
        max_flips = max(max_flips, int(flips))

        hips_xs.append(float(pose["trans"]["hips"][0]))
        hips_ys.append(float(pose["trans"]["hips"][1]))
        bl_x = float((mats["boot_L"] @ np.array([166.5, 721.0, 1.0]))[0])
        br_x = float((mats["boot_R"] @ np.array([353.5, 717.5, 1.0]))[0])
        stance_dists.append(br_x - bl_x)

        lt, lr = _measure_ear("ear_L", mats)
        rt, rr = _measure_ear("ear_R", mats)
        el_t, el_r = max(el_t, lt), max(el_r, lr)
        er_t, er_r = max(er_t, rt), max(er_r, rr)

        fg = (rgba_arr[:, :, 3] >= 128).astype(np.uint8)
        ys_fg = np.where(fg)[0]
        if len(ys_fg):
            foot_ys.append(int(ys_fg.max()))
        nc, _, stats, _ = cv2.connectedComponentsWithStats(fg, connectivity=8)
        if nc > 2:
            main_i = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
            off_px = int(sum(int(stats[k, cv2.CC_STAT_AREA]) for k in range(1, nc) if k != main_i))
            if off_px > 0:
                isl_f += 1
                if off_px > worst_isl:
                    worst_isl = off_px
                    worst_isl_f = i

        if i in (0, 2, 6, 9, 12, 14, 18, 21, 24, 30, 36, 42, 48, 54, 60, 66):
            rgba_cache[i] = im

        tile = _comp_bg(im, DARK_BG, FULL_CROP, (380, 571))
        u = i / float(TOTAL_FRAMES)
        phase = "Walk + Wave" if 0.10 <= u <= 0.90 else "Walk"
        gif_frames.append(_build_panel_frame([tile], [(f"WOLF-01 FIX4 · {phase}", (113, 239, 204))], f"{i:02d}/{TOTAL_FRAMES - 1:02d}"))

    clip = {
        "label_vi": "Đi bộ vẫy tay",
        "label_en": "Walk & Wave",
        "dir": out_dir.name,
        "frames_dir": out_dir.name,
        "frames": TOTAL_FRAMES,
        "fps": FPS,
        "frame_duration_ms": DURATION_MS,
        "duration_sec": round(TOTAL_FRAMES / float(FPS), 2),
        "lines": lines,
    }
    (out_dir / "clip.json").write_text(json.dumps(clip, ensure_ascii=False), encoding="utf-8")

    gif_meta = _save_gif_verified(gif_frames, cmp_dir / "FIX4_walk_wave.gif")

    # Gait phase inspection sheet (1 full 24f stride during Wave: frames 24, 26, 30, 33, 36, 38, 42, 45)
    # Wait: use exact cached key gait frames (0=R heel-strike, 2=Down/flat, 6=R mid-stance+L swing,
    # 9=R toe-off, 12=L heel-strike, 14=Down/flat, 18=L mid-stance+R swing, 21=L toe-off)!
    gait_picks = [
        (0, "00 R Heel-Strike"),
        (2, "02 Cushion Down"),
        (6, "06 R Stance / L Swing"),
        (9, "09 R Toe-Off"),
        (12, "12 L Heel-Strike"),
        (14, "14 Cushion Down"),
        (18, "18 L Stance / R Swing"),
        (21, "21 L Toe-Off"),
    ]
    g_rows = []
    for start in (0, 4):
        sub = gait_picks[start : start + 4]
        tiles = [_comp_bg(rgba_cache[idx], DARK_BG, FULL_CROP, (240, 360)) for idx, _ in sub]
        g_rows.append(_build_panel_frame(tiles, [(lbl, (113, 239, 204)) for _, lbl in sub], f"Gait Cycle R{start//4+1}"))
    sheet_gait = Image.new("RGB", (g_rows[0].size[0], sum(r.size[1] for r in g_rows)), HDR_BG)
    y = 0
    for r in g_rows:
        sheet_gait.paste(r, (0, y))
        y += r.size[1]
    sheet_gait.save(cmp_dir / "walk_wave_gait_phases.png")

    # 3-BG inspection of key Walk + Wave frames (18, 36, 42, 48)
    rows_3bg = []
    for idx in (18, 36, 42, 48):
        im = rgba_cache[idx]
        t_l = _comp_bg(im, WHITE_BG, FULL_CROP, (250, 376))
        t_d = _comp_bg(im, DARK_BG, FULL_CROP, (250, 376))
        t_g = _comp_bg(im, GREEN_BG, FULL_CROP, (250, 376))
        rows_3bg.append(_build_panel_frame(
            [t_l, t_d, t_g],
            [("Light BG", (255, 198, 122)), ("Dark BG", (113, 239, 204)), ("Green BG", (160, 255, 180))],
            f"Frame {idx:02d}/71",
        ))
    sheet_3bg = Image.new("RGB", (rows_3bg[0].size[0], sum(r.size[1] for r in rows_3bg)), HDR_BG)
    y = 0
    for r in rows_3bg:
        sheet_3bg.paste(r, (0, y))
        y += r.size[1]
    sheet_3bg.save(cmp_dir / "FIX4_walk_wave_3bg.png")

    # Close-up lower-body boot & ankle zoom on Green BG across heel-strike, toe-off, swing!
    boot_crop = (240, 560, 580, 815)
    z_tiles = []
    for idx, lbl in [(0, "F00 R Heel"), (9, "F09 R ToeOff"), (12, "F12 L Heel"), (21, "F21 L ToeOff")]:
        z_tiles.append((_comp_bg(rgba_cache[idx], GREEN_BG, boot_crop, (272, 204)), lbl))
    z_card = _build_panel_frame([t for t, _ in z_tiles], [(l, (160, 255, 180)) for _, l in z_tiles], "Boots 2x")
    z_card.save(cmp_dir / "walk_wave_boots_zoom.png")

    audit = {
        "frames": TOTAL_FRAMES,
        "walk_cycles": WALK_CYCLES,
        "frames_per_cycle": FRAMES_PER_CYCLE,
        "fps": FPS,
        "neutral_stance_width_px": round(353.5 - 166.5 - 2.0 * STANCE_NARROW_HALF, 2),
        "mean_stance_width_px": round(float(np.mean(stance_dists)), 2),
        "stance_width_range_px": [round(float(min(stance_dists)), 2), round(float(max(stance_dists)), 2)],
        "stride_amp_x_px": STRIDE_AMP_X,
        "hips_weight_shift_x_range_px": [round(min(hips_xs), 2), round(max(hips_xs), 2)],
        "hips_bounce_y_p2p_px": round(max(hips_ys) - min(hips_ys), 2),
        "max_flipped_tris": max_flips,
        "frames_with_islands": isl_f,
        "worst_island_px": worst_isl,
        "worst_island_frame": worst_isl_f,
        "foot_bottom_y_range": [min(foot_ys), max(foot_ys)] if foot_ys else [0, 0],
        "ear_L_head_local_tip_amp_px": round(el_t, 2),
        "ear_L_head_local_root_slip_px": round(el_r, 4),
        "ear_R_head_local_tip_amp_px": round(er_t, 2),
        "ear_R_head_local_root_slip_px": round(er_r, 4),
        "gif": gif_meta,
    }
    (cmp_dir / "walk_wave_audit.json").write_text(json.dumps(audit, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(audit, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
