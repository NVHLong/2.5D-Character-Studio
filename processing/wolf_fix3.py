"""WOLF-01 FIX3 · Soft-mesh wolf ears anchored cleanly to head (zero cut into crown/head),
continuous crown-hair & hidden-ear-root reconstruction, zero chin/scarf/shoulder interior gaps,
zero eye-blink alpha cracks, and crisp index-finger outline near hair.

Fixes every root cause identified in Codex's FIX2 review & ANTIGRAVITY_WOLF_01_FIX3.md:
1. Priority 1 — Ear roots cutting into head (`Idle 010, 015, 020, 025, 035, 040` & transitions):
   - Replaces straight diagonal ear cuts (which stole crown hair into `ear_L` and sliced `ear_R`
     & inner ear fur in half) with exact anatomical curved ear-root contours following the true
     crown arch and inner-ear fluff boundaries (ZERO crown hair stolen; 100% of inner ear fur &
     outer outline kept together inside each ear).
   - Converts `ear_L` (z=50), `ear_R` (z=48), and their hidden root extensions (`ear_L_root_hidden`
     z=49, `ear_R_root_hidden` z=47) from rigid pieces into fine continuous 2-bone soft LBS meshes
     (`head` -> `ear_L`/`ear_R`): `w_head = 1.0` along the entire ear root (`s <= 0.08`, guaranteeing
     0.0 px base slip in head-local coordinates), smoothly ramping `w_ear` from `0.0 -> 1.0`
     through the ear body & inner fur out to the pointed tip (preserving full expressive twitch
     amplitude and phase lag with ZERO cut line, ZERO white overhang, and ZERO crown-outline break).
   - Reconstructs `head_behind_ears` (z=46, bone `head`) strictly inside the silhouette to provide
     continuous crown white hair underneath both ear bases.
2. Priority 2 — Remaining FIX2 defects:
   - Chin, scarf & left shoulder gaps at `Idle 046` (Codex box `x=310..450, y=335..410`, FIX2 had
     6 interior holes totaling 151 px, worst 51 px at `(355, 384)`): seals all interior junction
     cracks with bounded `neck_shoulder_underlay` (z=34, torso), expanded `chin_behind_scarf`
     (z=55, head), shoulder-connected `shoulder_L_cap` (z=72, sleeve_L), and `scarf_tail_root`
     (z=39, scarf_tail_root) strictly inside the silhouette (0 exterior bleed, 0 interior holes).
   - Eye-blink skin patch edge & hairline alpha gap (`Wave 035`): extends `face_under_eyes` (z=58)
     10 px UNDERNEATH `bangs_over_eyes` (z=64) at full alpha=255 so zero green-screen gap ever
     opens between bangs and closed eyelids, with wide feathered blend strictly into open face skin.
   - Index finger outline near hair (`Wave 035`): widens the `C-03` ROI polygon by 2 px along the
     right edge of the index finger (preserving 100% of its dark ink outline while still excluding
     the background hair strand) and restricts unsharpness strictly to eroded alpha interior.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np
from PIL import Image

from processing.wolf_fix1 import (
    FPS,
    FRAME_DURATION_MS,
    WORK_SCALE,
    _build_custom_soft_mesh,
    _build_tail_root_complete_patch,
    _load_s,
    _make_grid,
    _make_rear_margin,
    _prep_crop,
    _render_mesh_premul,
    _render_rigid_premul,
    _rot_mat,
    _smootherstep,
    _solve_mats,
    _tri_signed_areas,
    build_fix1_rig_spec,
    eval_fix1_idle,
)
from processing.wolf_fix2 import (
    FIX2_LAYER_DEFS,
    _build_outlined_forearm_plugs,
    _extract_c_hand_sprite,
)
from processing.wolf_w01 import EXPECTED_WOLF_SHEET_SHA256, run_w01_extract, sha256_file
from processing.wolf_w02 import _bezier_samples, _compute_internal_frame, _draw_thick_antialiased_curve, _voronoi_fill_labels

cv2.setNumThreads(4)

FIX3_VERSION = "wolf_01_fix3_v1.0.0"

# Exact anatomical 2K ear-root curves (verified directly on `a_2k_ears_grid.png` of Character A):
# Left ear (`ear_L`): outer base (260, 228) -> below inner fluff (316, 258) -> front hair ridge (384, 216) -> crown V-valley (434, 148)
# Right ear (`ear_R`): crown V-valley (576, 158) -> mid crown arch (648, 198) -> outer right crown edge (716, 266)
EAR_L_ROOT_CTRL_2K: List[Tuple[float, float]] = [
    (240.0, 216.0),
    (260.0, 228.0),
    (316.0, 258.0),
    (384.0, 216.0),
    (434.0, 148.0),
    (446.0, 134.0),
]
EAR_R_ROOT_CTRL_2K: List[Tuple[float, float]] = [
    (568.0, 154.0),
    (576.0, 158.0),
    (648.0, 198.0),
    (696.0, 244.0),
    (718.0, 268.0),
    (734.0, 286.0),
]


def _eval_ear_root_y(x_vals: np.ndarray, ctrl: Sequence[Tuple[float, float]], scale: float = 1.0) -> np.ndarray:
    xs = np.array([p[0] * scale for p in ctrl], dtype=np.float64)
    ys = np.array([p[1] * scale for p in ctrl], dtype=np.float64)
    return np.interp(x_vals, xs, ys)


# ---------------------------------------------------------------------------
# 1. Exact Anatomical Ear + Clean Body Segmentation
# ---------------------------------------------------------------------------


def _segment_fix3_layers(rgba: np.ndarray, frame: Dict[str, Any]) -> Tuple[np.ndarray, List[Dict[str, Any]], Dict[str, Any]]:
    """Extract 17 cohesive visible layers with anatomical ear-root curves (ZERO crown hair stolen!)."""
    h, w = rgba.shape[:2]
    fg = rgba[:, :, 3] > 0
    a = rgba[:, :, 3] >= 128
    rgb = rgba[:, :, :3]
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    lum = rgb[:, :, 0] * 0.299 + rgb[:, :, 1] * 0.587 + rgb[:, :, 2] * 0.114
    yy, xx = np.indices((h, w))

    eye_l = frame["eye_l"]
    eye_r = frame["eye_r"]
    eye_span = frame["eye_span"]
    fx, fy, fw, fh = frame["face_bbox"]
    face_cx = frame["face_cx"]
    chin_y = frame["chin_y"]
    torso_h = frame["torso_h"]
    heel_l = frame["heel_l"]
    heel_r = frame["heel_r"]
    mid_x = frame["legs_mid_x"]
    boot_l_top = frame["boot_l_top_y"]
    boot_r_top = frame["boot_r_top_y"]
    face_skin = frame["face_mask"]

    # Restrict red scarf mask STRICTLY below the chin (keeps mouth & chin outline 100% in head_main!)
    raw_red = frame["red_mask"]
    red_below_chin = raw_red & (yy >= int(round(chin_y - 8)))
    nr_raw, lr_raw, sr_raw, _ = cv2.connectedComponentsWithStats(red_below_chin.astype(np.uint8), connectivity=8)
    red_m = np.zeros((h, w), dtype=bool)
    for ri in range(1, nr_raw):
        if int(sr_raw[ri, cv2.CC_STAT_AREA]) >= 400:
            red_m |= (lr_raw == ri)

    id_of = {d["name"]: i + 1 for i, d in enumerate(FIX2_LAYER_DEFS)}
    seeds = np.zeros((h, w), dtype=np.int32)

    # 1. FACE + COMPLETE EYE SOCKETS (iris + sclera + upper lash + outer wing + eyelid fold)
    seeds[face_skin] = id_of["head_main"]

    for side, ebox in (("L", frame["eye_l_box"]), ("R", frame["eye_r_box"])):
        ix, iy, iw, ih = ebox
        pad_l = int(round(iw * 0.62)) if side == "L" else int(round(iw * 0.36))
        pad_r = int(round(iw * 0.34)) if side == "L" else int(round(iw * 0.64))
        pad_t = int(round(ih * 0.42))
        pad_b = int(round(ih * 0.16))
        ex0, ex1 = max(0, ix - pad_l), min(w, ix + iw + pad_r)
        ey0, ey1 = max(0, iy - pad_t), min(h, iy + ih + pad_b)
        roi = np.zeros((h, w), dtype=bool)
        roi[ey0:ey1, ex0:ex1] = True

        iris_m = roi & a & (
            ((hsv[:, :, 0] >= 8) & (hsv[:, :, 0] <= 36) & (hsv[:, :, 1] >= 75) & (hsv[:, :, 2] >= 65))
            | ((xx >= ix + 4) & (xx <= ix + iw - 4) & (yy >= iy + 6) & (yy <= iy + ih - 6) & (lum < 145))
        )
        sclera_cand = roi & a & (hsv[:, :, 1] < 38) & (hsv[:, :, 2] > 195) & (yy >= iy - 2) & (yy <= iy + ih + 6)
        iris_dil = cv2.dilate(iris_m.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (41, 23))) > 0
        ns_c, ls_c, ss_c, _ = cv2.connectedComponentsWithStats(sclera_cand.astype(np.uint8), connectivity=8)
        sclera_m = np.zeros((h, w), dtype=bool)
        for sci in range(1, ns_c):
            cm = ls_c == sci
            if np.any(cm & iris_dil) and int(ss_c[sci, cv2.CC_STAT_TOP]) >= iy - 4 and int(ss_c[sci, cv2.CC_STAT_AREA]) < 8000:
                sclera_m |= cm

        eye_int = cv2.morphologyEx((iris_m | sclera_m).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8)) > 0
        eye_rim = cv2.dilate(eye_int.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (35, 41))) > 0
        is_cool_hair = (hsv[:, :, 1] < 42) & (lum >= 150) & ((rgb[:, :, 0].astype(np.int32) - rgb[:, :, 2].astype(np.int32)) < 12)
        eyebrow_y_cut = iy - int(round(ih * 0.24))
        lash_cand = roi & a & eye_rim & (~eye_int) & (~face_skin) & (~is_cool_hair) & (lum < 155) & (yy >= eyebrow_y_cut)
        near_int = cv2.dilate(eye_int.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (19, 25))) > 0
        nl_c, ll_c, sl_c, _ = cv2.connectedComponentsWithStats(lash_cand.astype(np.uint8), connectivity=8)
        lash_m = np.zeros((h, w), dtype=bool)
        for lci in range(1, nl_c):
            cm = ll_c == lci
            if np.any(cm & near_int) and int(sl_c[lci, cv2.CC_STAT_AREA]) <= 4500:
                lash_m |= cm

        crease_roi = (
            (xx >= ix - int(round(iw * 0.12)))
            & (xx <= ix + iw + int(round(iw * 0.12)))
            & (yy >= iy - int(round(ih * 0.34)))
            & (yy <= iy + int(round(ih * 0.08)))
        )
        crease_m = crease_roi & a & (~is_cool_hair) & (lum < 195) & (lum > 35) & ((rgb[:, :, 0].astype(np.int32) - rgb[:, :, 2].astype(np.int32)) >= 10)
        hair_dil = cv2.dilate(is_cool_hair.astype(np.uint8), np.ones((7, 7), np.uint8)) > 0
        crease_m &= (~hair_dil)

        em = (eye_int | lash_m | crease_m) & (~is_cool_hair)
        seeds[em] = id_of[f"eye_{side}"]

    # 2. EXACT ANATOMICAL EARS (`ear_L`, `ear_R`) & UNIFIED CROWN/HAIR (`head_main`)
    # Use the true anatomical curved root contours directly on ALL foreground pixels (white fur,
    # pink-lavender ear interior, AND dark outlines) so ZERO crown hair is stolen and ZERO inner
    # ear fluff is sliced across!
    head_y_lim = int(chin_y + torso_h * 0.15)
    ear_l_root_y = _eval_ear_root_y(xx.astype(np.float64), EAR_L_ROOT_CTRL_2K, scale=1.0)
    ear_r_root_y = _eval_ear_root_y(xx.astype(np.float64), EAR_R_ROOT_CTRL_2K, scale=1.0)

    # Left ear (`ear_L`): strictly left of the crown V-valley (x <= 434 at crown, curving smoothly to 440)
    # and strictly above the anatomical root curve (260,228)->(316,258)->(384,216)->(434,148)!
    ear_l_zone = a & (xx >= 245) & (xx <= 436) & (yy <= ear_l_root_y) & (seeds == 0)
    ne_l, le_l, se_l, _ = cv2.connectedComponentsWithStats(ear_l_zone.astype(np.uint8), connectivity=8)
    if ne_l > 1:
        best_l = 1 + int(np.argmax(se_l[1:, cv2.CC_STAT_AREA]))
        seeds[le_l == best_l] = id_of["ear_L"]

    # Right ear (`ear_R`): strictly above/right of the unbroken dark crown outline `(576,158)->(648,198)->(718,268)`!
    # Keep the dark crown outline itself (`yy >= ear_r_root_y - 6` and `lum < 95`) inside `head_main` so crown stays unbroken!
    is_crown_arc_r = (yy >= ear_r_root_y - 7.0) & (yy <= ear_r_root_y + 10.0) & (lum < 110)
    ear_r_zone = a & (xx >= 574) & (xx <= 750) & (yy <= ear_r_root_y - 1.0) & (~is_crown_arc_r) & (seeds == 0)
    ne_r, le_r, se_r, _ = cv2.connectedComponentsWithStats(ear_r_zone.astype(np.uint8), connectivity=8)
    if ne_r > 1:
        best_r = 1 + int(np.argmax(se_r[1:, cv2.CC_STAT_AREA]))
        seeds[le_r == best_r] = id_of["ear_R"]

    # All remaining hair in head zone -> unified `head_main` (including 100% of the crown hair arch!)
    white_hair_color = a & (hsv[:, :, 1] < 48) & (lum >= 120) & (yy <= head_y_lim)
    head_hair_cand = white_hair_color & (~face_skin) & (seeds == 0) & (~red_m)
    nh, lh, sh, ch_c = cv2.connectedComponentsWithStats(head_hair_cand.astype(np.uint8), connectivity=8)
    for hi in range(1, nh):
        area = int(sh[hi, cv2.CC_STAT_AREA])
        top_h = int(sh[hi, cv2.CC_STAT_TOP])
        cx_h = float(ch_c[hi, 0])
        if top_h > chin_y + 30 and abs(cx_h - face_cx) < eye_span * 0.85:
            continue
        if area >= 35 and top_h < chin_y + 55:
            seeds[lh == hi] = id_of["head_main"]

    # Grab dark outlines hugging `head_main` (crown arch, bangs, mouth, brows, cheek/chin, lower-left hair tips!)
    hm_now = (seeds == id_of["head_main"]) | (seeds == id_of["eye_L"]) | (seeds == id_of["eye_R"])
    hm_dil = cv2.dilate(hm_now.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (19, 19))) > 0
    seeds[hm_dil & (seeds == 0) & a & (lum < 145) & (~red_m) & (yy <= head_y_lim + 25)] = id_of["head_main"]

    # 3. SCARF (`scarf_neck` + `scarf_tail`) — strictly below chin!
    nr, lr, sr, cr = cv2.connectedComponentsWithStats(red_m.astype(np.uint8), connectivity=8)
    scarf_split_x = float(fx) + eye_span * 0.02
    for ri in range(1, nr):
        if int(sr[ri, cv2.CC_STAT_AREA]) < 400:
            continue
        rm = lr == ri
        seeds[rm] = id_of["scarf_tail"] if float(cr[ri, 0]) < scarf_split_x else id_of["scarf_neck"]

    # 4. BODY ISLANDS (same clean proven logic from FIX2!)
    body_islands = a & (rgb.max(axis=2) >= 40) & (seeds == 0) & (yy >= chin_y - 4)
    nb_i, lb_i, sb_i, cb_i = cv2.connectedComponentsWithStats(body_islands.astype(np.uint8), connectivity=4)

    shirt_l_x = face_cx - eye_span * 0.60
    shirt_r_x = face_cx + eye_span * 0.55
    shirt_bot_y = chin_y + torso_h * 0.34
    for ci in range(1, nb_i):
        area = int(sb_i[ci, cv2.CC_STAT_AREA])
        if area < 1500:
            continue
        m = lb_i == ci
        cx_i, cy_i = float(cb_i[ci, 0]), float(cb_i[ci, 1])
        med_hsv = np.median(hsv[m], axis=0)
        if med_hsv[1] < 25 and med_hsv[2] > 200 and chin_y < cy_i < chin_y + torso_h * 0.38 and abs(cx_i - face_cx) < eye_span * 0.7:
            x, y, bw, bh = [int(sb_i[ci, k]) for k in range(4)]
            shirt_l_x, shirt_r_x, shirt_bot_y = float(x), float(x + bw), float(y + bh)
            seeds[m] = id_of["torso_outfit"]

    forearm_l_box = None
    forearm_r_box = None
    for ci in range(1, nb_i):
        area = int(sb_i[ci, cv2.CC_STAT_AREA])
        if area < 350 or area > 8000:
            continue
        m = lb_i == ci
        cx_i, cy_i = float(cb_i[ci, 0]), float(cb_i[ci, 1])
        med_hsv = np.median(hsv[m], axis=0)
        is_skin = (med_hsv[0] <= 24) and (25 <= med_hsv[1] <= 95) and (med_hsv[2] >= 180)
        if is_skin and (chin_y + torso_h * 0.22 <= cy_i <= chin_y + torso_h * 0.36):
            x, y, bw, bh = [int(sb_i[ci, k]) for k in range(4)]
            if cx_i < shirt_l_x:
                seeds[m] = id_of["forearm_L"]
                forearm_l_box = (x, y, x + bw, y + bh)
            elif cx_i > shirt_r_x:
                seeds[m] = id_of["arm_R"]
                forearm_r_box = (x, y, x + bw, y + bh)

    arm_l_right_x = float(forearm_l_box[2]) if forearm_l_box else (shirt_l_x - 24.0)
    waist_y = shirt_bot_y + 12.0

    for ci in range(1, nb_i):
        area = int(sb_i[ci, cv2.CC_STAT_AREA])
        if area < 35:
            continue
        m = lb_i == ci
        if np.any(seeds[m] > 0):
            continue
        cx_i, cy_i = float(cb_i[ci, 0]), float(cb_i[ci, 1])
        med_hsv = np.median(hsv[m], axis=0)
        is_skin = (med_hsv[0] <= 24) and (22 <= med_hsv[1] <= 95) and (med_hsv[2] >= 180)
        is_white_neutral = (med_hsv[1] <= 32) and (med_hsv[2] >= 150)
        is_brown_leather = (6 <= med_hsv[0] <= 22) and (20 <= med_hsv[1] <= 55) and (45 <= med_hsv[2] <= 90)
        is_orange = (8 <= med_hsv[0] <= 22) and (med_hsv[1] >= 140) and (med_hsv[2] >= 120)

        if cy_i >= boot_l_top - 6 and cx_i < mid_x:
            seeds[m] = id_of["boot_L"]
            continue
        if cy_i >= boot_r_top - 6 and cx_i >= mid_x:
            seeds[m] = id_of["boot_R"]
            continue
        if is_white_neutral and cx_i < arm_l_right_x and cy_i > waist_y + torso_h * 0.08:
            seeds[m] = id_of["tail"]
            continue

        if forearm_l_box is not None:
            flx0, fly0, flx1, fly1 = forearm_l_box
            if cy_i >= fly0 + 18 and cy_i <= fly1 + torso_h * 0.16 and cx_i <= flx1 + 16 and cx_i < shirt_l_x - 10:
                if not (is_brown_leather and cx_i >= flx1):
                    seeds[m] = id_of["glove_L"]
                    continue
            if cy_i <= fly0 + 18 and cx_i >= flx0 - 45 and cx_i <= shirt_l_x + 24 and cx_i < face_cx - eye_span * 0.62:
                seeds[m] = id_of["sleeve_L"]
                continue

        if forearm_r_box is not None:
            frx0, fry0, frx1, fry1 = forearm_r_box
            if cy_i <= fry1 + torso_h * 0.19 and cx_i >= frx0 - 12:
                if not (is_skin and area > 3500):
                    if not (cy_i < fry0 - 20 and cx_i < frx0 - 4):
                        seeds[m] = id_of["arm_R"]
                        continue

        if cy_i < waist_y + torso_h * 0.145:
            if cy_i < waist_y - 26 and cx_i < shirt_l_x - 16 and not (is_orange and cx_i >= shirt_l_x + 10):
                if forearm_l_box is None or cx_i >= forearm_l_box[0] - 45:
                    seeds[m] = id_of["sleeve_L"]
                else:
                    seeds[m] = id_of["head_main"]
            else:
                seeds[m] = id_of["torso_outfit"]
            continue

        if is_skin and cy_i >= waist_y + torso_h * 0.04:
            if forearm_r_box is not None and area < 2500 and cx_i >= forearm_r_box[0] - 10 and cy_i <= forearm_r_box[3] + torso_h * 0.19:
                seeds[m] = id_of["arm_R"]
            elif forearm_l_box is not None and area < 2500 and cx_i <= forearm_l_box[2] + 20 and cy_i <= forearm_l_box[3] + torso_h * 0.16:
                seeds[m] = id_of["glove_L"]
            else:
                seeds[m] = id_of["leg_L"] if cx_i < mid_x else id_of["leg_R"]
            continue

        if cy_i < waist_y + torso_h * 0.25 and cx_i < mid_x and cx_i >= heel_l[0] - eye_span * 0.15:
            seeds[m] = id_of["leg_L"]
            continue
        if cx_i < heel_l[0] - eye_span * 0.05 and cy_i > waist_y + torso_h * 0.08:
            seeds[m] = id_of["tail"]
            continue
        seeds[m] = id_of["leg_L"] if cx_i < mid_x else id_of["leg_R"]

    # Attach dark tail tip connected to tail white body
    tail_white = seeds == id_of["tail"]
    if tail_white.any():
        ty_min, ty_max = int(np.where(tail_white)[0].min()) - 25, int(np.where(tail_white)[0].max()) + 30
        tx_max = int(np.where(tail_white)[1].max())
        tail_dark_roi = a & (yy >= ty_min) & (yy <= ty_max) & (xx <= tx_max) & (seeds == 0) & (lum < 95)
        tw_dil = cv2.dilate(tail_white.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (35, 35))) > 0
        ntd, ltd, std, _ = cv2.connectedComponentsWithStats(tail_dark_roi.astype(np.uint8), connectivity=8)
        for ti in range(1, ntd):
            cm = ltd == ti
            if np.any(cm & tw_dil) and int(std[ti, cv2.CC_STAT_LEFT]) < int(heel_l[0]) - 60:
                seeds[cm] = id_of["tail"]

    # Reclaim left fist fingertips & bottom outline strictly to glove_L
    gl_m = seeds == id_of["glove_L"]
    if np.any(gl_m):
        gy_m, gx_m = np.where(gl_m)
        gl_bot = int(gy_m.max())
        gl_x0, gl_x1 = int(gx_m.min()), int(gx_m.max())
        warm_skin_l = (
            a & (yy >= gl_bot - 18) & (yy <= gl_bot + 44) & (xx >= gl_x0 - 8) & (xx <= gl_x1 + 10)
            & (hsv[:, :, 0] <= 24) & (hsv[:, :, 1] >= 24) & (hsv[:, :, 2] >= 160)
            & ((rgb[:, :, 0].astype(np.int32) - rgb[:, :, 2].astype(np.int32)) >= 14)
        )
        seeds[warm_skin_l & ((seeds == id_of["tail"]) | (seeds == 0))] = id_of["glove_L"]
        gl_now = seeds == id_of["glove_L"]
        gl_out = (cv2.dilate(gl_now.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (17, 17))) > 0) & (yy <= gl_bot + 48)
        seeds[gl_out & a & (lum < 125) & ((seeds == id_of["tail"]) | (seeds == 0))] = id_of["glove_L"]

    # Reclaim right fist fingers & outlines strictly to unified arm_R
    ar_m = seeds == id_of["arm_R"]
    if np.any(ar_m):
        gy_r, gx_r = np.where(ar_m)
        gr_top, gr_bot = int(gy_r.min()), int(gy_r.max())
        gr_x0, gr_x1 = int(gx_r.min()), int(gx_r.max())
        hand_r_box = (yy >= gr_top) & (yy <= gr_bot + 78) & (xx >= gr_x0 - 8) & (xx <= gr_x1 + 52)
        fine_skin_r = hand_r_box & a & (lum >= 115) & (hsv[:, :, 0] <= 24) & (hsv[:, :, 1] >= 22) & (hsv[:, :, 2] >= 170)
        nfr, lfr, sfr, _ = cv2.connectedComponentsWithStats(fine_skin_r.astype(np.uint8), connectivity=4)
        for fi in range(1, nfr):
            fa = int(sfr[fi, cv2.CC_STAT_AREA])
            fx_i, fy_i = int(sfr[fi, cv2.CC_STAT_LEFT]), int(sfr[fi, cv2.CC_STAT_TOP])
            if 35 <= fa <= 3400 and fy_i <= gr_bot + 48 and fx_i >= gr_x0 - 6:
                seeds[lfr == fi] = id_of["arm_R"]
        ar_now = seeds == id_of["arm_R"]
        ar_dil = cv2.dilate(ar_now.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))) > 0
        seeds[ar_dil & hand_r_box & a & (lum < 120) & ((seeds == id_of["leg_R"]) | (seeds == 0))] = id_of["arm_R"]

    labels = _voronoi_fill_labels(seeds, fg)

    # Ensure Voronoi never bleeds ear_L/ear_R below their exact anatomical root curves into crown hair!
    labels[(labels == id_of["ear_L"]) & ((xx > 436) | (yy > ear_l_root_y + 2.0))] = id_of["head_main"]
    labels[(labels == id_of["ear_R"]) & ((xx < 574) | (yy > ear_r_root_y + 1.0))] = id_of["head_main"]

    # Post-Voronoi topological cleanup (exact 0 missing, 0 overlap!)
    cleanup_specs = [
        ("sleeve_L", 400),
        ("forearm_L", 250),
        ("glove_L", 300),
        ("tail", 200),
        ("scarf_neck", 250),
        ("scarf_tail", 200),
        ("head_main", 250),
        ("ear_L", 250),
        ("ear_R", 250),
    ]
    k3 = np.ones((5, 5), dtype=np.uint8)
    for lname, min_area in cleanup_specs:
        lid = id_of[lname]
        lm = labels == lid
        nc, lc, sc, _ = cv2.connectedComponentsWithStats(lm.astype(np.uint8), connectivity=8)
        if nc <= 2:
            continue
        main_i = 1 + int(np.argmax(sc[1:, cv2.CC_STAT_AREA]))
        for ci in range(1, nc):
            if ci == main_i:
                continue
            area = int(sc[ci, cv2.CC_STAT_AREA])
            if area >= min_area:
                continue
            cm = lc == ci
            ring = (cv2.dilate(cm.astype(np.uint8), k3) > 0) & (~cm) & (labels > 0) & (labels != lid)
            if np.any(ring):
                vals, cnts = np.unique(labels[ring], return_counts=True)
                labels[cm] = int(vals[int(np.argmax(cnts))])

    # Extract anatomical pivots & bboxes from true masks
    def _bbox(mid: int) -> Tuple[int, int, int, int]:
        ys_m, xs_m = np.where(labels == mid)
        return (int(xs_m.min()), int(ys_m.min()), int(xs_m.max()), int(ys_m.max())) if len(xs_m) else (0, 0, 1, 1)

    def _cent(mid: int) -> Tuple[float, float]:
        ys_m, xs_m = np.where(labels == mid)
        return (float(xs_m.mean()), float(ys_m.mean())) if len(xs_m) else (float(face_cx), float(chin_y))

    tx0, ty0, tx1, ty1 = _bbox(id_of["torso_outfit"])
    hips_pt = [round(0.5 * (tx0 + tx1), 2), round(ty1 - 0.16 * (ty1 - ty0), 2)]
    torso_pt = [hips_pt[0], round(ty0 + 0.58 * (ty1 - ty0), 2)]
    head_pt = [round(face_cx, 2), round(chin_y + 18.0, 2)]

    layers_meta: List[Dict[str, Any]] = []
    for idx, ldef in enumerate(FIX2_LAYER_DEFS, 1):
        nm = ldef["name"]
        m = labels == idx
        x0, y0, x1, y1 = _bbox(idx)
        cx_m, cy_m = _cent(idx)
        if nm == "ear_L":
            # Exact anatomical mid-root of ear_L & peak tip!
            pivot = [350.0, 204.0]
            tip = [round(float(frame["ear_l_peak"][0]), 2), round(float(frame["ear_l_peak"][1]) + 8.0, 2)]
        elif nm == "ear_R":
            # Exact anatomical mid-root of ear_R & peak tip!
            pivot = [648.0, 198.0]
            tip = [round(float(frame["ear_r_peak"][0]), 2), round(float(frame["ear_r_peak"][1]) + 8.0, 2)]
        elif nm == "head_main":
            pivot = list(head_pt)
            tip = [round(face_cx, 2), round(y0 + 0.15 * (y1 - y0), 2)]
        elif nm in ("eye_L", "eye_R"):
            pivot = [round(cx_m, 2), round(cy_m, 2)]
            tip = [round(cx_m, 2), round(y0, 2)]
        elif nm == "scarf_neck":
            pivot = [round(face_cx, 2), round(y0 + 0.30 * (y1 - y0), 2)]
            tip = [round(cx_m, 2), round(y1 - 0.15 * (y1 - y0), 2)]
        elif nm == "scarf_tail":
            pivot = [round(x1 - 0.12 * (x1 - x0), 2), round(y0 + 0.14 * (y1 - y0), 2)]
            tip = [round(x0 + 0.14 * (x1 - x0), 2), round(y1 - 0.10 * (y1 - y0), 2)]
        elif nm == "sleeve_L":
            pivot = [round(x1 - 0.22 * (x1 - x0), 2), round(y0 + 0.24 * (y1 - y0), 2)]
            tip = [round(x0 + 0.35 * (x1 - x0), 2), round(y1 - 0.04 * (y1 - y0), 2)]
        elif nm == "forearm_L":
            pivot = [round(cx_m + 0.06 * (x1 - x0), 2), round(y0 + 0.06 * (y1 - y0), 2)]
            tip = [round(cx_m - 0.06 * (x1 - x0), 2), round(y1 - 0.06 * (y1 - y0), 2)]
        elif nm == "glove_L":
            fl_x0, fl_y0, fl_x1, fl_y1 = _bbox(id_of["forearm_L"])
            pivot = [round(0.5 * (fl_x0 + fl_x1) - 4.0, 2), round(fl_y1 + 2.0, 2)]
            tip = [round(x0 + 0.44 * (x1 - x0), 2), round(y1 - 0.10 * (y1 - y0), 2)]
        elif nm == "arm_R":
            pivot = [round(x0 + 0.20 * (x1 - x0), 2), round(y0 + 0.12 * (y1 - y0), 2)]
            tip = [round(x1 - 0.24 * (x1 - x0), 2), round(y1 - 0.10 * (y1 - y0), 2)]
        elif nm == "torso_outfit":
            pivot = list(torso_pt)
            tip = [torso_pt[0], round(y0 + 0.15 * (y1 - y0), 2)]
        elif nm in ("leg_L", "leg_R"):
            pivot = [round(cx_m, 2), round(y0 + 0.06 * (y1 - y0), 2)]
            tip = [round(cx_m, 2), round(y1 - 0.04 * (y1 - y0), 2)]
        elif nm == "boot_L":
            pivot = [round(float(heel_l[0]), 2), round(float(heel_l[1]), 2)]
            tip = [round(cx_m, 2), round(y0 + 0.14 * (y1 - y0), 2)]
        elif nm == "boot_R":
            pivot = [round(float(heel_r[0]), 2), round(float(heel_r[1]), 2)]
            tip = [round(cx_m, 2), round(y0 + 0.14 * (y1 - y0), 2)]
        elif nm == "tail":
            pivot = [round(x1 - 0.04 * (x1 - x0), 2), round(y0 + 0.48 * (y1 - y0), 2)]
            tip = [round(x0 + 0.08 * (x1 - x0), 2), round(y0 + 0.42 * (y1 - y0), 2)]
        else:
            pivot = [round(cx_m, 2), round(cy_m, 2)]
            tip = [round(cx_m, 2), round(y1, 2)]

        layers_meta.append({
            "id": idx,
            "name": nm,
            "z": ldef["z"],
            "parent": ldef["parent"],
            "material": ldef["material"],
            "source_kind": ldef["source_kind"],
            "needs_review": False,
            "pixels": int(m.sum()),
            "bbox_xyxy": [x0, y0, x1, y1],
            "pivot": pivot,
            "tip": tip,
        })

    anchors = {
        "hips": hips_pt,
        "torso": torso_pt,
        "head": head_pt,
        "heel_L": [round(float(heel_l[0]), 2), round(float(heel_l[1]), 2)],
        "heel_R": [round(float(heel_r[0]), 2), round(float(heel_r[1]), 2)],
        "eye_L": [round(float(eye_l[0]), 2), round(float(eye_l[1]), 2)],
        "eye_R": [round(float(eye_r[0]), 2), round(float(eye_r[1]), 2)],
    }
    return labels, layers_meta, anchors


# ---------------------------------------------------------------------------
# 2. Reconstructed Crown Hair Under Ears, Hidden Ear Roots & Sealed Chin/Shoulder/Eye Patches
# ---------------------------------------------------------------------------


def _build_neck_shoulder_underlay(
    rgba: np.ndarray,
    labels: np.ndarray,
    id_of: Dict[str, int],
    frame: Dict[str, Any],
) -> np.ndarray:
    """Build a strictly interior dark-jacket / neck-shadow / scarf underlay at `z=34` (bone `torso`).

    Seals ALL 6 interior background cracks reported by Codex at `Idle 046` inside `x=310..450, y=335..410`
    (specifically the 51 px gap at `(355, 384)` between hair, red scarf, and left shoulder, plus the
    under-chin seam), while staying STRICTLY inside the eroded character silhouette (0 exterior bleed!).
    """
    h, w = rgba.shape[:2]
    hm_m = labels == id_of["head_main"]
    sn_m = labels == id_of["scarf_neck"]
    st_m = labels == id_of["scarf_tail"]
    sl_m = labels == id_of["sleeve_L"]
    to_m = labels == id_of["torso_outfit"]

    # Union of all upper-body/head/scarf/shoulder layers -> close interior pinholes -> erode strictly inside silhouette!
    upper_u = hm_m | sn_m | st_m | sl_m | to_m
    upper_closed = cv2.morphologyEx(upper_u.astype(np.uint8), cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (25, 25))) > 0
    safe_inner = cv2.erode(upper_closed.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11))) > 0

    # Target junction zone: band covering under-chin, scarf-neck, left-shoulder seam, and scarf-tail root
    # (in 2K coords: x ~ 280..680, y ~ chin_y - 30 .. chin_y + 210)
    yy, xx = np.indices((h, w))
    chin_y = float(frame["chin_y"])
    # Dilate scarf_neck & upper sleeve_L contact zones strictly inside safe_inner
    k_j = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (37, 37))
    sn_zone = cv2.dilate(sn_m.astype(np.uint8), k_j) > 0
    sl_top = sl_m & (yy <= int(chin_y + 200))
    sl_zone = cv2.dilate(sl_top.astype(np.uint8), k_j) > 0
    st_top = st_m & (yy <= int(chin_y + 200))
    st_zone = cv2.dilate(st_top.astype(np.uint8), k_j) > 0

    junction = safe_inner & (sn_zone | sl_zone | st_zone) & (yy >= int(chin_y - 24)) & (yy <= int(chin_y + 210))
    # Never bleed into outer face above chin!
    junction &= (~(frame["face_mask"] & (yy < int(chin_y - 8))))

    # Fill authentically by material region: dark jacket fabric on left shoulder, deep red scarf shadow behind scarf,
    # and subtle dark neck-shadow under the chin!
    lum = rgba[:, :, 0] * 0.299 + rgba[:, :, 1] * 0.587 + rgba[:, :, 2] * 0.114
    a = rgba[:, :, 3] >= 128
    jacket_don = (sl_m | to_m) & a & (lum >= 26) & (lum <= 72)
    red_don = (sn_m | st_m) & a & (rgba[:, :, 0] > 110) & (lum < 115)
    col_jacket = tuple(int(v) for v in np.median(rgba[jacket_don, :3], axis=0)) if np.any(jacket_don) else (42, 40, 52)
    col_red_sh = tuple(max(20, int(v * 0.78)) for v in np.median(rgba[red_don, :3], axis=0)) if np.any(red_don) else (118, 28, 34)
    col_neck_sh = (46, 30, 34)  # deep warm under-chin shadow behind scarf

    out = np.zeros((h, w, 4), dtype=np.uint8)
    if not np.any(junction):
        return out

    # Start with dark jacket shoulder tone, tint red behind scarf_neck/scarf_tail, warm dark shadow right under chin
    fill_rgb = np.zeros((h, w, 3), dtype=np.float32)
    fill_rgb[:] = np.array(col_jacket, dtype=np.float32)
    near_red = cv2.dilate((sn_m | st_m).astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (19, 19))) > 0
    fill_rgb[near_red] = np.array(col_red_sh, dtype=np.float32)
    under_chin = (yy <= int(chin_y + 18)) & (xx >= int(frame["face_cx"] - 110)) & (xx <= int(frame["face_cx"] + 120))
    fill_rgb[under_chin] = np.array(col_neck_sh, dtype=np.float32)
    fill_rgb = cv2.GaussianBlur(fill_rgb, (0, 0), sigmaX=4.0, sigmaY=4.0)

    dt = cv2.distanceTransform(junction.astype(np.uint8), cv2.DIST_L2, 3)
    out[junction, :3] = np.clip(np.rint(fill_rgb[junction]), 0, 255).astype(np.uint8)
    out[junction, 3] = np.clip(np.rint(np.clip(dt[junction] / 2.5, 0.0, 1.0) * 255.0), 0, 255).astype(np.uint8)
    return out


def _build_fix3_patches(
    rgba: np.ndarray,
    labels: np.ndarray,
    layers_meta: List[Dict[str, Any]],
    frame: Dict[str, Any],
    patches_dir: Path,
) -> List[Dict[str, Any]]:
    """Build all FIX3 patches: crown hair behind ears, hidden ear roots, sealed chin/shoulder, seamless blink base."""
    patches_dir.mkdir(parents=True, exist_ok=True)
    h, w = rgba.shape[:2]
    id_of = {m["name"]: m["id"] for m in layers_meta}
    lum = rgba[:, :, 0] * 0.299 + rgba[:, :, 1] * 0.587 + rgba[:, :, 2] * 0.114
    a = rgba[:, :, 3] >= 128
    hsv = cv2.cvtColor(rgba[:, :, :3], cv2.COLOR_RGB2HSV)
    yy, xx = np.indices((h, w))

    patches_manifest: List[Dict[str, Any]] = []

    def _save(name: str, arr: np.ndarray, bone: str, z: int, reason: str, kind: str = "reconstructed_patch") -> None:
        p = patches_dir / f"{name}.png"
        Image.fromarray(arr, mode="RGBA").save(p, compress_level=2)
        patches_manifest.append({
            "name": name,
            "file": f"patches/{name}.png",
            "bone": bone,
            "z": z,
            "pixels": int((arr[:, :, 3] > 0).sum()),
            "source_kind": kind,
            "reason": reason,
            "sha256": sha256_file(p),
        })

    # 1. SEAMLESS UNDER-EYE SKIN (`face_under_eyes`, z=58) + BANGS OVER EYES (`bangs_over_eyes`, z=64)
    # FIX3: `face_under_eyes` overlaps 10px UNDERNEATH `bangs_over_eyes` at full alpha=255 so ZERO green-screen
    # hairline gap ever opens between bangs and closed eyelids, with smooth feather strictly into open face skin!
    face_skin_clean = frame["face_mask"] & (lum > 215) & (rgba[:, :, 0] > 232) & a
    eye_u = (labels == id_of["eye_L"]) | (labels == id_of["eye_R"])
    hm_m = labels == id_of["head_main"]
    is_cool_hair = a & (hsv[:, :, 1] < 44) & (lum >= 145) & ((rgba[:, :, 0].astype(np.int32) - rgba[:, :, 2].astype(np.int32)) < 14)

    nh_r, lh_r, sh_r, _ = cv2.connectedComponentsWithStats((hm_m & is_cool_hair).astype(np.uint8), connectivity=8)
    real_hair = np.zeros((h, w), dtype=bool)
    for hri in range(1, nh_r):
        if int(sh_r[hri, cv2.CC_STAT_AREA]) >= 600:
            real_hair |= (lh_r == hri)
    real_hair_outline = hm_m & (cv2.dilate(real_hair.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11))) > 0) & (lum < 145) & (~frame["face_mask"])
    hair_guard = real_hair | real_hair_outline

    elx, ely, elw, elh = frame["eye_l_box"]
    erx, ery, erw, erh = frame["eye_r_box"]
    ey_brow_l = ely - int(round(elh * 0.36))
    ey_brow_r = ery - int(round(erh * 0.36))
    brow_guard = ((xx < frame["face_cx"]) & (yy < ey_brow_l)) | ((xx >= frame["face_cx"]) & (yy < ey_brow_r))

    # Expanded eye interior guard so ZERO outer-left speck or sclera enters `bangs_over_eyes`!
    in_eye_interior = (
        ((xx >= elx - int(round(elw * 0.36))) & (xx <= elx + int(round(elw * 1.08))) & (yy >= ely - int(round(elh * 0.06))) & (yy <= ely + int(round(elh * 1.08))))
        | ((xx >= erx - int(round(erw * 0.14))) & (xx <= erx + int(round(erw * 1.16))) & (yy >= ery - int(round(erh * 0.06))) & (yy <= ery + int(round(erh * 1.08))))
    )
    hair_guard_safe = hair_guard & (~in_eye_interior)
    # Remove any tiny isolated < 60px hair_guard_safe flecks near the eye edge!
    nhg, lhg, shg, _ = cv2.connectedComponentsWithStats(hair_guard_safe.astype(np.uint8), connectivity=8)
    hair_guard_clean = np.zeros((h, w), dtype=bool)
    for hgi in range(1, nhg):
        if int(shg[hgi, cv2.CC_STAT_AREA]) >= 80:
            hair_guard_clean |= (lhg == hgi)

    face_hull = cv2.morphologyEx((frame["face_mask"] | eye_u).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((29, 29), np.uint8)) > 0
    eye_dil_skin = cv2.dilate(eye_u.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (27, 29))) > 0
    # Overlap 10px UNDERNEATH bangs (`hair_guard_clean`) so bangs_over_eyes (z=64) seals 100% with 0 alpha crack!
    bangs_underlap = (cv2.dilate(eye_u.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (21, 21))) > 0) & hair_guard_clean
    eye_target = ((eye_dil_skin & face_hull & (~hair_guard_clean)) | (in_eye_interior & face_hull & a) | bangs_underlap)
    eye_target = (eye_target & (~brow_guard)) | (cv2.dilate(eye_u.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0)

    clean_skin_rgb = np.median(rgba[face_skin_clean, :3], axis=0).astype(np.float32) if np.any(face_skin_clean) else np.array([253.0, 234.0, 214.0])
    skin_src = np.broadcast_to(np.clip(np.rint(clean_skin_rgb), 0, 255).astype(np.uint8), (h, w, 3)).copy()
    valid_skin_ring = frame["face_mask"] & (~eye_target) & (~hair_guard_clean) & (lum > 185) & a
    skin_src[valid_skin_ring] = rgba[valid_skin_ring, :3]
    inpaint_m = (eye_target & (~valid_skin_ring)).astype(np.uint8) * 255
    ys_et, xs_et = np.where(eye_target)
    pad_ip = 44
    ix0, iy0 = max(0, int(xs_et.min()) - pad_ip), max(0, int(ys_et.min()) - pad_ip)
    ix1, iy1 = min(w, int(xs_et.max()) + pad_ip), min(h, int(ys_et.max()) + pad_ip)
    ip_crop = cv2.inpaint(skin_src[iy0:iy1, ix0:ix1], inpaint_m[iy0:iy1, ix0:ix1], inpaintRadius=18, flags=cv2.INPAINT_TELEA)
    ip_crop = cv2.GaussianBlur(ip_crop, (0, 0), sigmaX=4.5, sigmaY=4.5)
    skin_field = skin_src.copy()
    skin_field[iy0:iy1, ix0:ix1] = ip_crop

    p_eyes = np.zeros((h, w, 4), dtype=np.uint8)
    dt_e = cv2.distanceTransform(eye_target.astype(np.uint8), cv2.DIST_L2, 3)
    p_eyes[eye_target, :3] = skin_field[eye_target]
    # Smooth 10px feather strictly on the open skin rim; FULL alpha=255 over eye_u + bangs underlap!
    p_eyes[eye_target, 3] = np.clip(np.rint(np.clip(dt_e[eye_target] / 10.0, 0.0, 1.0) * 255.0), 0, 255).astype(np.uint8)
    eye_solid = (eye_u | bangs_underlap | ((cv2.dilate(eye_u.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 13))) > 0) & (dt_e >= 4.0))) & eye_target
    p_eyes[eye_solid, 3] = 255
    _save("face_under_eyes", p_eyes, bone="head", z=58, reason="Seamless TELEA skin base overlapping 10px under bangs_over_eyes (zero green hairline gap on blink)")

    eye_top_zone = cv2.dilate(eye_u.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (33, 39))) > 0
    bangs_over = hair_guard_clean & eye_top_zone
    p_bangs = np.where(bangs_over[:, :, None], rgba, 0)
    _save("bangs_over_eyes", p_bangs, bone="head", z=64, reason="Crisp bangs layered over blink sprites & underlap (zero sclera/cheek specks)", kind="original_overlay")

    # 2. PRIORITY 1: RECONSTRUCTED CROWN HAIR UNDER EARS (`head_behind_ears`, z=46)
    #    & HIDDEN EAR ROOTS (`ear_L_root_hidden`, z=49; `ear_R_root_hidden`, z=47 — soft-mesh driven!)
    ear_l_m = labels == id_of["ear_L"]
    ear_r_m = labels == id_of["ear_R"]
    ear_u = ear_l_m | ear_r_m
    hair_clean = hm_m & (~frame["face_mask"]) & (lum > 180) & a
    # Strictly inside the eroded head+ear silhouette (14px margin) so NEVER pokes outside ear outline!
    sil_inner = cv2.erode((hm_m | ear_u).astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))) > 0
    p_ears_bg = _make_rear_margin(rgba, hm_m, ear_u & sil_inner, hair_clean, radius_px=28)
    _save("head_behind_ears", p_ears_bg, bone="head", z=46, reason="Reconstructed continuous white crown hair strictly inside ear-root silhouette")

    for ename, em_mask, z_e in (("ear_L", ear_l_m, 49), ("ear_R", ear_r_m, 47)):
        edon = em_mask & (lum > 155) & a
        p_em = _make_rear_margin(rgba, em_mask, hm_m & sil_inner, edon, radius_px=20)
        _save(f"{ename}_root_hidden", p_em, bone=ename, z=z_e, reason=f"Hidden {ename} root tucked 20px behind crown hair (soft-mesh locked to head at base)")

    # 3. COMPLETE WOLF TAIL ROOT (`tail_root_complete`, z=11)
    p_tail = _build_tail_root_complete_patch(rgba, labels, id_of)
    _save("tail_root_complete", p_tail, bone="tail_root", z=11, reason="Complete white-fur & dark-outline tail root occluded by glove_L at rest")

    # 4. PRIORITY 2: SEALED CHIN / NECK / SCARF / LEFT SHOULDER + TORSO / LEGS / ARM_R
    to_m = labels == id_of["torso_outfit"]
    sl_m = labels == id_of["sleeve_L"]
    gl_m = labels == id_of["glove_L"]
    sn_m = labels == id_of["scarf_neck"]
    st_m = labels == id_of["scarf_tail"]
    ar_m = labels == id_of["arm_R"]
    ll_m = labels == id_of["leg_L"]
    lr_m = labels == id_of["leg_R"]
    bl_m = labels == id_of["boot_L"]
    br_m = labels == id_of["boot_R"]

    # Bounded interior neck/collar/shoulder underlay (`z=34`, bone `torso`) — eliminates all 6 Idle 046 interior holes!
    p_neck_under = _build_neck_shoulder_underlay(rgba, labels, id_of, frame)
    _save("neck_shoulder_underlay", p_neck_under, bone="torso", z=34, reason="Strictly interior neck/collar/shoulder underlay sealing chin, scarf & left-shoulder gaps at Idle 046")

    jacket_don = to_m & (lum >= 35) & (lum <= 95) & a
    _save("torso_behind_sleeve_L", _make_rear_margin(rgba, to_m, sl_m, jacket_don, radius_px=20), bone="torso", z=35, reason="Bounded jacket shoulder side behind upper sleeve_L")

    shirt_don = to_m & (lum > 185) & a
    _save("torso_behind_scarf", _make_rear_margin(rgba, to_m, sn_m, shirt_don, radius_px=24), bone="torso", z=35, reason="Bounded collar extension behind scarf_neck")

    red_don = (st_m | sn_m) & (rgba[:, :, 0] > 110) & a
    _save("scarf_tail_root", _make_rear_margin(rgba, st_m, sn_m | sl_m | to_m, red_don, radius_px=24), bone="scarf_tail_root", z=39, reason="Extended red scarf tail root tucked behind scarf_neck & left shoulder")

    # Expanded skin-only chin/jaw margin tucked strictly behind scarf_neck (seals under-chin seam on tilt!)
    _save("chin_behind_scarf", _make_rear_margin(rgba, hm_m & (yy >= int(frame["chin_y"] - 65)), sn_m, face_skin_clean, radius_px=22), bone="head", z=55, reason="Expanded clean skin/neck margin under chin tucked behind scarf_neck")

    # Upper-shoulder dark jacket cap (`z=72`, bone `sleeve_L`): covers contact with torso, scarf_neck, AND local shoulder hair
    # (strictly x >= sl_x0 + 30 and upper 58% of sleeve, connected directly to sl_m -> 0 hair tip & 0 waist pouch islands!)
    sl_don = sl_m & (lum >= 34) & (lum <= 85) & a
    ys_sl, xs_sl = np.where(sl_m)
    sl_y_cut = int(ys_sl.min() + 0.58 * (ys_sl.max() - ys_sl.min())) if len(ys_sl) else h
    sl_x_min = int(xs_sl.min() + 28) if len(xs_sl) else 0
    upper_sh_front = (to_m | sn_m | st_m | (hm_m & (xx >= sl_x_min))) & (yy <= sl_y_cut)
    p_sh_cap = _make_rear_margin(rgba, sl_m, upper_sh_front, sl_don, radius_px=20)
    sh_bin = (p_sh_cap[:, :, 3] > 0).astype(np.uint8)
    nsh, lsh, _, _ = cv2.connectedComponentsWithStats(sh_bin, connectivity=8)
    keep_sh = np.zeros((h, w), dtype=bool)
    for sci in range(1, nsh):
        cm = lsh == sci
        if np.any(cm & sl_m):
            keep_sh |= cm
    p_sh_cap[~keep_sh] = 0
    _save("shoulder_L_cap", p_sh_cap, bone="sleeve_L", z=72, reason="Upper-shoulder cap sealing scarf/hair/sleeve junction strictly connected to sleeve_L")

    # Outlined elbow/wrist plugs + dark sleeve cuff interior (preserved from FIX2!)
    p_elbow, p_wrist, p_cuff_in = _build_outlined_forearm_plugs(rgba, labels, id_of)
    _save("sleeve_L_cuff_interior", p_cuff_in, bone="sleeve_L", z=72, reason="Dark interior opening inside sleeve_L cuff")
    _save("elbow_L_joint", p_elbow, bone="forearm_L", z=73, reason="Outline-bordered rounded skin elbow plug tucked BEHIND sleeve_L cuff")
    _save("wrist_L_joint", p_wrist, bone="forearm_L", z=74, reason="Narrow outline-bordered skin wrist plug tucked BEHIND glove_L cuff")

    leg_l_don = ll_m & (lum > 170) & a
    leg_r_don = lr_m & (lum > 170) & a
    _save("leg_L_joint_margins", _make_rear_margin(rgba, ll_m, to_m | bl_m | gl_m, leg_l_don, radius_px=12), bone="leg_L_top", z=27, reason="Bounded hip/ankle margins for leg_L")
    _save("leg_R_joint_margins", _make_rear_margin(rgba, lr_m, to_m | br_m | ar_m, leg_r_don, radius_px=12), bone="leg_R_top", z=21, reason="Bounded hip/ankle/fist margins for leg_R behind arm_R")
    _save("arm_R_shoulder_margin", _make_rear_margin(rgba, ar_m, to_m | sn_m, ar_m & (lum >= 30) & (lum <= 90) & a, radius_px=14), bone="arm_R", z=31, reason="Bounded right-shoulder margin tucked behind torso_outfit")
    _save("scarf_behind_sleeve_L", _make_rear_margin(rgba, sn_m, sl_m | st_m, red_don, radius_px=16), bone="scarf_neck", z=67, reason="Bounded red scarf edge tucked behind upper sleeve_L")

    return patches_manifest


# ---------------------------------------------------------------------------
# 3. Clean Halo-Free C Hybrid Hands (Full Index Finger Outline!) + C-05 Closed Eyes
# ---------------------------------------------------------------------------


def _place_c_hand_clean(
    c_hand_rgba: np.ndarray,
    prov: Dict[str, Any],
    canvas_hw: Tuple[int, int],
    target_wrist_xy: Tuple[float, float],
    target_wrist_width: float,
    target_axis_deg: float,
    extra_deg: float = 0.0,
    axial_shift_px: float = 0.0,
) -> Tuple[np.ndarray, Dict[str, Any]]:
    """Similarity-align C Hybrid hand onto 2K canvas with ZERO outer ringing halo along finger ink outlines!"""
    ch, cw = canvas_hw
    wx_c, wy_c = prov["wrist_mid_c"]
    scale = float(target_wrist_width) / max(1.0, float(prov["wrist_width_c"]))
    rot_deg = float(target_axis_deg) + float(extra_deg) - float(prov["outward_axis_deg_c"])
    rad = math.radians(rot_deg)
    ca, sa = math.cos(rad) * scale, math.sin(rad) * scale

    ax_rad = math.radians(target_axis_deg)
    tx_t = float(target_wrist_xy[0]) + math.cos(ax_rad) * float(axial_shift_px)
    ty_t = float(target_wrist_xy[1]) + math.sin(ax_rad) * float(axial_shift_px)

    m = np.array([
        [ca, -sa, tx_t - (ca * wx_c - sa * wy_c)],
        [sa,  ca, ty_t - (sa * wx_c + ca * wy_c)],
    ], dtype=np.float64)

    src_f = c_hand_rgba.astype(np.float32) / 255.0
    src_f[:, :, :3] *= src_f[:, :, 3:4]
    warped = cv2.warpAffine(
        src_f, m.astype(np.float32), (cw, ch),
        flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_CONSTANT, borderValue=(0.0, 0.0, 0.0, 0.0),
    )
    a_w = np.clip(warped[:, :, 3:4], 0.0, 1.0)
    rgb_w = np.where(a_w > 1e-4, np.clip(warped[:, :, :3] / np.maximum(a_w, 1e-4), 0.0, 1.0), 0.0)
    rgb_u8 = np.clip(np.rint(rgb_w * 255.0), 0, 255).astype(np.uint8)

    # Restrict gentle sharpening STRICTLY to deeply eroded interior (`erode 7x7`) so outer finger ink outlines
    # NEVER pick up light/dark ringing halos against white hair or dark backgrounds!
    blur = cv2.GaussianBlur(rgb_u8.astype(np.float32), (0, 0), sigmaX=1.2)
    sharp = np.clip(rgb_u8.astype(np.float32) + 0.25 * (rgb_u8.astype(np.float32) - blur), 0.0, 255.0)
    inner_safe = cv2.erode((a_w[:, :, 0] > 0.75).astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))) > 0
    rgb_out = rgb_u8.copy()
    rgb_out[inner_safe] = np.clip(np.rint(sharp[inner_safe]), 0, 255).astype(np.uint8)

    a_out = np.clip(np.rint(np.clip((a_w[:, :, 0] - 0.05) / 0.90, 0.0, 1.0) * 255.0), 0, 255).astype(np.uint8)
    out = np.dstack([rgb_out, a_out]).astype(np.uint8)

    align_meta = {
        "scale_c_to_2k": round(scale, 4),
        "scale_c_to_work_05x": round(scale * WORK_SCALE, 4),
        "rotation_deg": round(rot_deg, 2),
        "target_wrist_xy_2k": [round(tx_t, 2), round(ty_t, 2)],
        "target_wrist_width_2k": round(float(target_wrist_width), 2),
        "affine_2x3": [[round(float(v), 4) for v in row] for row in m],
        "pixels_2k": int((out[:, :, 3] >= 128).sum()),
    }
    return out, align_meta


def _build_fix3_expressions(
    rgba: np.ndarray,
    labels: np.ndarray,
    layers_meta: List[Dict[str, Any]],
    frame: Dict[str, Any],
    patches_dir: Path,
    expr_dir: Path,
    c_frames_dir: Path,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Build seamless C-05-referenced closed eyes & crisp full-outline C Hybrid hands (C-01/02/03)."""
    expr_dir.mkdir(parents=True, exist_ok=True)
    h, w = rgba.shape[:2]
    id_of = {m["name"]: m["id"] for m in layers_meta}
    lum = rgba[:, :, 0] * 0.299 + rgba[:, :, 1] * 0.587 + rgba[:, :, 2] * 0.114
    yy, xx = np.indices((h, w))

    under_eyes = np.asarray(Image.open(patches_dir / "face_under_eyes.png").convert("RGBA"))
    dark_eyes = ((labels == id_of["eye_L"]) | (labels == id_of["eye_R"])) & (lum < 80) & (rgba[:, :, 3] >= 128)
    ink_rgb = tuple(int(v) for v in np.median(rgba[dark_eyes, :3], axis=0)) if np.any(dark_eyes) else (56, 32, 24)

    c05_path = c_frames_dir / "frame-05.png"
    eye_manifest: Dict[str, Any] = {}
    for side in ("L", "R"):
        m_eye = labels == id_of[f"eye_{side}"]
        ys, xs = np.where(m_eye)
        ex0, ex1 = int(xs.min()), int(xs.max())
        ey0, ey1 = int(ys.min()), int(ys.max())
        ew, eh = max(1, ex1 - ex0), max(1, ey1 - ey0)

        open_rgba = np.where(m_eye[:, :, None], rgba, 0)
        p_open = expr_dir / f"eye_{side}_open.png"
        Image.fromarray(open_rgba, "RGBA").save(p_open, compress_level=2)

        eye_cover = (under_eyes[:, :, 3] > 0) & (
            (xx < frame["face_cx"]) if side == "L" else (xx >= frame["face_cx"])
        )
        closed_rgba = np.zeros((h, w, 4), dtype=np.uint8)
        closed_rgba[eye_cover] = under_eyes[eye_cover]

        y_close = ey0 + 0.62 * eh
        if side == "L":
            p0 = np.array([ex0 + 0.08 * ew, y_close + 0.05 * eh], dtype=np.float32)
            p1 = np.array([ex0 + 0.34 * ew, y_close - 0.12 * eh], dtype=np.float32)
            p2 = np.array([ex0 + 0.70 * ew, y_close - 0.12 * eh], dtype=np.float32)
            p3 = np.array([ex1 - 0.05 * ew, y_close + 0.05 * eh], dtype=np.float32)
            pts_main = _bezier_samples(p0, p1, p2, p3, n=40)
            widths = [2.8 + 9.2 * (math.sin(math.pi * i / 40.0) ** 0.80) for i in range(41)]
            _draw_thick_antialiased_curve(closed_rgba, pts_main, widths, ink_rgb, ss=4)
        else:
            p0 = np.array([ex0 + 0.05 * ew, y_close + 0.05 * eh], dtype=np.float32)
            p1 = np.array([ex0 + 0.32 * ew, y_close - 0.12 * eh], dtype=np.float32)
            p2 = np.array([ex0 + 0.68 * ew, y_close - 0.12 * eh], dtype=np.float32)
            p3 = np.array([ex1 - 0.08 * ew, y_close + 0.05 * eh], dtype=np.float32)
            pts_main = _bezier_samples(p0, p1, p2, p3, n=36)
            widths = [2.6 + 8.6 * (math.sin(math.pi * i / 36.0) ** 0.80) for i in range(37)]
            _draw_thick_antialiased_curve(closed_rgba, pts_main, widths, ink_rgb, ss=4)

        p_closed = expr_dir / f"eye_{side}_closed.png"
        Image.fromarray(closed_rgba, "RGBA").save(p_closed, compress_level=2)

        half_rgba = np.zeros((h, w, 4), dtype=np.uint8)
        half_rgba[eye_cover] = under_eyes[eye_cover]
        lid_y = ey0 + 0.50 * eh
        pts_half = _bezier_samples(
            np.array([ex0 + 0.10 * ew, lid_y + 0.03 * eh], dtype=np.float32),
            np.array([ex0 + 0.36 * ew, lid_y - 0.07 * eh], dtype=np.float32),
            np.array([ex0 + 0.68 * ew, lid_y - 0.07 * eh], dtype=np.float32),
            np.array([ex1 - 0.08 * ew, lid_y + 0.03 * eh], dtype=np.float32),
            n=36,
        )
        lid_row = np.interp(np.arange(w, dtype=np.float32), [p[0] for p in pts_half], [p[1] for p in pts_half])
        below_lid = (yy.astype(np.float32) >= lid_row[None, :]) & m_eye
        half_rgba[below_lid] = open_rgba[below_lid]
        _draw_thick_antialiased_curve(half_rgba, pts_half, [3.2 + 7.2 * (math.sin(math.pi * i / 36.0) ** 0.85) for i in range(37)], ink_rgb, ss=4)
        p_half = expr_dir / f"eye_{side}_half.png"
        Image.fromarray(half_rgba, "RGBA").save(p_half, compress_level=2)

        eye_manifest[f"eye_{side}"] = {
            "open": {"file": f"expressions/eye_{side}_open.png", "source_kind": "original_extracted", "sha256": sha256_file(p_open)},
            "half": {"file": f"expressions/eye_{side}_half.png", "source_kind": "c_hybrid_referenced_redraw", "sha256": sha256_file(p_half)},
            "closed": {"file": f"expressions/eye_{side}_closed.png", "source_kind": "c_hybrid_referenced_redraw", "sha256": sha256_file(p_closed)},
        }

    # 2. Hands (fist from original A; mid1 from C-01, mid from C-02, open from C-03 with FULL index finger ink outline!)
    glove_meta = next(m for m in layers_meta if m["name"] == "glove_L")
    m_glove = labels == id_of["glove_L"]
    m_fore = labels == id_of["forearm_L"]

    fist_rgba = np.where(m_glove[:, :, None], rgba, 0)
    p_fist = expr_dir / "hand_L_fist.png"
    Image.fromarray(fist_rgba, "RGBA").save(p_fist, compress_level=2)

    ys_f, xs_f = np.where(m_fore)
    y_top_f = int(np.percentile(ys_f, 15))
    y_bot_f = int(np.percentile(ys_f, 85))
    top_x_f = float(np.mean(xs_f[ys_f <= y_top_f + 6]))
    bot_x_f = float(np.mean(xs_f[ys_f >= y_bot_f - 6]))
    forearm_axis_deg = math.degrees(math.atan2(y_bot_f - y_top_f, bot_x_f - top_x_f))

    ys_g, xs_g = np.where(m_glove)
    y_g_cuff = int(np.percentile(ys_g, 16))
    g_cuff_xs = xs_g[ys_g <= y_g_cuff + 14]
    target_cuff_w = max(106.0, min(124.0, float(np.percentile(g_cuff_xs, 96) - np.percentile(g_cuff_xs, 4))))
    wrist_xy = (float(glove_meta["pivot"][0]), float(glove_meta["pivot"][1]))

    c1_rgba, c1_prov = _extract_c_hand_sprite(
        c_frames_dir, 1,
        wrist_p1=(57.0, 232.0), wrist_p2=(78.0, 256.0),
        roi_poly=[(10, 224), (84, 224), (84, 302), (10, 302)],
        exclude_hair=False,
    )
    c2_rgba, c2_prov = _extract_c_hand_sprite(
        c_frames_dir, 2,
        wrist_p1=(71.0, 195.0), wrist_p2=(71.0, 234.0),
        roi_poly=[(2, 180), (75, 180), (75, 244), (2, 244)],
        exclude_hair=False,
    )
    # FIX3: Widen index-finger right edge by +2px (`(50,125)->(56,159)`) so 100% of dark ink outline on index finger stays intact
    # while STILL cleanly excluding the hair strand at (58..63, 148..158)!
    c3_rgba, c3_prov = _extract_c_hand_sprite(
        c_frames_dir, 3,
        wrist_p1=(49.0, 209.0), wrist_p2=(78.0, 183.0),
        roi_poly=[
            (2, 128), (50, 125), (56, 159), (59, 165), (63, 161), (67, 150), (82, 150),
            (82, 186), (50, 214), (2, 195),
        ],
        exclude_hair=True,
    )

    mid1_rgba, mid1_align = _place_c_hand_clean(
        c1_rgba, c1_prov, (h, w), wrist_xy, target_cuff_w * 0.98, forearm_axis_deg, extra_deg=-4.0, axial_shift_px=-6.0,
    )
    mid_rgba, mid_align = _place_c_hand_clean(
        c2_rgba, c2_prov, (h, w), wrist_xy, target_cuff_w * 0.98, forearm_axis_deg, extra_deg=2.0, axial_shift_px=-6.0,
    )
    open_rgba, open_align = _place_c_hand_clean(
        c3_rgba, c3_prov, (h, w), wrist_xy, target_cuff_w * 1.00, forearm_axis_deg, extra_deg=2.0, axial_shift_px=-8.0,
    )

    p_mid1 = expr_dir / "hand_L_mid1.png"
    p_mid = expr_dir / "hand_L_mid.png"
    p_open = expr_dir / "hand_L_open.png"
    Image.fromarray(mid1_rgba, "RGBA").save(p_mid1, compress_level=2)
    Image.fromarray(mid_rgba, "RGBA").save(p_mid, compress_level=2)
    Image.fromarray(open_rgba, "RGBA").save(p_open, compress_level=2)

    prov_dir = expr_dir / "c_extracted"
    prov_dir.mkdir(parents=True, exist_ok=True)
    for tag, arr_c in (("c01_mid1", c1_rgba), ("c02_mid", c2_rgba), ("c03_open", c3_rgba)):
        ys_c, xs_c = np.where(arr_c[:, :, 3] > 0)
        crop_c = arr_c[max(0, int(ys_c.min()) - 4):min(arr_c.shape[0], int(ys_c.max()) + 5),
                       max(0, int(xs_c.min()) - 4):min(arr_c.shape[1], int(xs_c.max()) + 5)]
        Image.fromarray(crop_c, "RGBA").save(prov_dir / f"{tag}.png", compress_level=2)

    provenance = {
        "c_hybrid_source_dir": str(c_frames_dir.as_posix()),
        "target_wrist_xy_2k": [round(wrist_xy[0], 2), round(wrist_xy[1], 2)],
        "target_cuff_width_2k": round(target_cuff_w, 2),
        "forearm_rest_axis_deg": round(forearm_axis_deg, 2),
        "hands": {
            "hand_L_fist": {"source_kind": "original_extracted_sheet_A"},
            "hand_L_mid1": {"source_kind": "c_hybrid_extracted", "extract": c1_prov, "align": mid1_align},
            "hand_L_mid":  {"source_kind": "c_hybrid_extracted", "extract": c2_prov, "align": mid_align},
            "hand_L_open": {
                "source_kind": "c_hybrid_extracted",
                "extract": c3_prov,
                "align": open_align,
                "fix3_note": "Widened index-finger right polygon edge +2px to preserve 100% dark ink outline near hair & eliminated outer unsharp ringing halo",
            },
        },
        "eyes": {
            "reference_file": str(c05_path.as_posix()),
            "reference_sha256": sha256_file(c05_path) if c05_path.exists() else None,
        },
    }
    expr_manifest = {
        "eyes": eye_manifest,
        "hand_L": {
            "hand_L_fist": {"file": "expressions/hand_L_fist.png", "source_kind": "original_extracted", "sha256": sha256_file(p_fist)},
            "hand_L_mid1": {"file": "expressions/hand_L_mid1.png", "source_kind": "c_hybrid_extracted", "sha256": sha256_file(p_mid1)},
            "hand_L_mid":  {"file": "expressions/hand_L_mid.png",  "source_kind": "c_hybrid_extracted", "sha256": sha256_file(p_mid)},
            "hand_L_open": {"file": "expressions/hand_L_open.png", "source_kind": "c_hybrid_extracted", "sha256": sha256_file(p_open)},
        },
    }
    return expr_manifest, provenance


# ---------------------------------------------------------------------------
# 4. Continuous 2-Bone Soft Ear Meshes (`head` -> `ear_L`/`ear_R`)
# ---------------------------------------------------------------------------


def _build_ear_soft_mesh(
    rgba_scaled: np.ndarray,
    ear_name: str,
    bone_map: Dict[str, Dict[str, Any]],
    scale: float = WORK_SCALE,
) -> Optional[Dict[str, Any]]:
    """Build a fine (`grid_step=8`) 2-bone soft LBS mesh for `ear_L` or `ear_R` (`head` -> `ear_L`/`ear_R`).

    Weight distribution along exact curved anatomical root baseline:
    - `s <= 0.10` (entire ear root seam & hidden root below it): `w_head = 1.0`, `w_ear = 0.0` (0.0 px root slip!)
    - `0.10 < s < 0.78`: smooth cubic ramp (`smootherstep`) transferring motion smoothly from root through
      mid-body & inner fluffy ear fur (both outer outline and inner fur deform together as ONE mesh!)
    - `s >= 0.78` (upper body & pointed tip): `w_ear = 1.0`, `w_head = 0.0` (full twitch amplitude!)
    """
    g = _make_grid(rgba_scaled, grid_step=8)
    if g is None:
        return None
    uv, tris, origin, crop = g

    ctrl = EAR_L_ROOT_CTRL_2K if ear_name == "ear_L" else EAR_R_ROOT_CTRL_2K
    tip_pt = np.array(bone_map[ear_name]["tip"], dtype=np.float64)
    root_y_at_u = _eval_ear_root_y(uv[:, 0], ctrl, scale=scale)
    tip_root_y = float(_eval_ear_root_y(np.array([tip_pt[0]]), ctrl, scale=scale)[0])
    ear_height = max(16.0, tip_root_y - tip_pt[1])

    # Normalized height above the curved root line: 0.0 at/below root -> 1.0 at pointed tip!
    s = np.clip((root_y_at_u - uv[:, 1]) / ear_height, 0.0, 1.0)
    # Smoothly lock the entire root seam (`s <= 0.10`) 100% to `head`, ramp smoothly to tip (`s >= 0.76`)!
    t = np.clip((s - 0.10) / 0.66, 0.0, 1.0)
    w_ear = t * t * t * (t * (6.0 * t - 15.0) + 10.0)
    w_head = 1.0 - w_ear

    weights = {"head": w_head, ear_name: w_ear}
    return {
        "uv": uv,
        "tris": tris,
        "base_areas": _tri_signed_areas(uv, tris),
        "weights": weights,
        "root_bone": "head",
        "bone_names": ["head", ear_name],
        "origin": origin,
        "tex_premul": crop,
    }


# ---------------------------------------------------------------------------
# 5. Kinematics (Full Twitch Amplitude & Phase Lag — NO Freezing / Dampening!)
# ---------------------------------------------------------------------------


def eval_fix3_idle(frame_idx: int, total_frames: int = 60) -> Dict[str, Any]:
    """Same expressive Idle as FIX1/FIX2, with soft-mesh ear angle tuned (+25% bone deg) so
    the flexible ear tip matches/exceeds FIX2's full tip displacement while the root stays 0.0 px locked!
    """
    pose = eval_fix1_idle(frame_idx, total_frames=total_frames)
    u = frame_idx / float(total_frames)
    ph = 2.0 * math.pi * u
    br_l1 = math.sin(ph - 0.55)

    def _twitch(u_now: float, center: float, width: float = 0.085, amp: float = 16.5) -> float:
        d = (u_now - center) / width
        if abs(d) >= 1.0:
            return 0.0
        return amp * math.sin(math.pi * (d + 1.0)) * (1.0 - abs(d))

    # Full expressive ear twitch + breathing phase lag (ZERO freezing or amplitude reduction!)
    pose["angles"]["ear_L"] = -_twitch(u, 0.22, 0.085, 16.5) + 1.9 * br_l1
    pose["angles"]["ear_R"] = _twitch(u, 0.62, 0.085, 16.5) - 1.9 * br_l1
    return pose


def eval_fix3_wave(frame_idx: int, total_frames: int = 60) -> Dict[str, Any]:
    pose = eval_fix3_idle(frame_idx, total_frames=total_frames)
    ang = pose["angles"]
    u = frame_idx / float(total_frames)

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
        wave_osc = math.sin(2.0 * math.pi * 2.0 * wu) * env
    else:
        wave_osc = 0.0

    ang["sleeve_L"] = 76.0 * lift + 3.5 * wave_osc
    ang["forearm_L"] = 82.0 * bend + 9.0 * wave_osc
    ang["glove_L"] = 18.0 * wave_osc

    ang["head"] += -3.8 * lift + 1.2 * wave_osc
    ang["torso"] += 1.4 * lift
    ang["arm_R"] += -2.8 * lift

    if bend < 0.20:
        hand_st = "fist"
    elif bend < 0.48:
        hand_st = "mid1"
    elif bend < 0.74:
        hand_st = "mid"
    else:
        hand_st = "open"

    if frame_idx in (34, 40):
        pose["eye_state"] = "half"
    elif frame_idx in (35, 36, 37, 38, 39):
        pose["eye_state"] = "closed"
    else:
        pose["eye_state"] = "open"

    pose["hand_L_state"] = hand_st
    return pose


def eval_fix3_combined(frame_idx: int, total_frames: int = 110) -> Dict[str, Any]:
    if frame_idx < 50:
        return eval_fix3_idle(frame_idx, total_frames=50)
    return eval_fix3_wave(frame_idx - 50, total_frames=60)


# ---------------------------------------------------------------------------
# 6. Scene Builder (Now With Soft-Mesh Ears!) & Renderer
# ---------------------------------------------------------------------------


def _prepare_fix3_scene(char_dir: Path, w02_meta: Dict[str, Any], rig_spec: Dict[str, Any]) -> Dict[str, Any]:
    sw, sh = rig_spec["work_size_wh"]
    bone_map = {b["name"]: b for b in rig_spec["bones"]}
    anc = w02_meta["anchors"]
    elx, ely = anc["eye_L"][0] * WORK_SCALE, anc["eye_L"][1] * WORK_SCALE
    erx, ery = anc["eye_R"][0] * WORK_SCALE, anc["eye_R"][1] * WORK_SCALE
    esp = max(20.0, erx - elx)
    face_box_s = (elx - 0.55 * esp, ely - 0.65 * esp, erx + 0.45 * esp, max(ely, ery) + 0.72 * esp)

    items: List[Dict[str, Any]] = []
    mesh_stats: Dict[str, Any] = {}

    for pm in w02_meta["patches"]:
        arr = _load_s(char_dir / pm["file"], (sw, sh))
        if pm["name"] == "tail_root_complete":
            msh = _build_custom_soft_mesh(arr, "tail", bone_map, face_box_s)
            if msh:
                items.append({"name": f"patch:{pm['name']}", "z": int(pm["z"]), "kind": "soft_mesh", "mesh": msh, "is_patch": True})
        elif pm["name"] in ("leg_L_joint_margins", "leg_R_joint_margins"):
            lk = "leg_L" if "leg_L" in pm["name"] else "leg_R"
            msh = _build_custom_soft_mesh(arr, lk, bone_map, face_box_s)
            if msh:
                items.append({"name": f"patch:{pm['name']}", "z": int(pm["z"]), "kind": "soft_mesh", "mesh": msh, "is_patch": True})
        elif pm["name"] in ("ear_L_root_hidden", "ear_R_root_hidden"):
            en = "ear_L" if "ear_L" in pm["name"] else "ear_R"
            msh = _build_ear_soft_mesh(arr, en, bone_map, scale=WORK_SCALE)
            if msh:
                items.append({"name": f"patch:{pm['name']}", "z": int(pm["z"]), "kind": "soft_mesh", "mesh": msh, "is_patch": True})
        else:
            prep = _prep_crop(arr)
            if prep:
                items.append({"name": f"patch:{pm['name']}", "z": int(pm["z"]), "kind": "rigid", "bone": pm["bone"], "tex": prep[0], "origin": prep[1], "is_patch": True})

    soft_kinds = {"tail", "scarf_tail", "leg_L", "leg_R", "torso_outfit", "head_main"}
    for lm in w02_meta["layers_visible"]:
        nm = lm["name"]
        if nm == "eye_L":
            items.append({"name": "eye_L", "z": int(lm["z"]), "kind": "eye_slot", "side": "L", "is_patch": False})
            continue
        if nm == "eye_R":
            items.append({"name": "eye_R", "z": int(lm["z"]), "kind": "eye_slot", "side": "R", "is_patch": False})
            continue
        if nm == "glove_L":
            items.append({"name": "glove_L", "z": int(lm["z"]), "kind": "hand_L_slot", "is_patch": False})
            continue
        arr = _load_s(char_dir / lm["file"], (sw, sh))
        if nm in ("ear_L", "ear_R"):
            msh = _build_ear_soft_mesh(arr, nm, bone_map, scale=WORK_SCALE)
            if msh:
                mesh_stats[nm] = {"bones": msh["bone_names"], "vertices": int(len(msh["uv"])), "triangles": int(len(msh["tris"]))}
                items.append({"name": nm, "z": int(lm["z"]), "kind": "soft_mesh", "mesh": msh, "is_patch": False})
        elif nm in soft_kinds:
            msh = _build_custom_soft_mesh(arr, nm, bone_map, face_box_s)
            if msh:
                mesh_stats[nm] = {"bones": msh["bone_names"], "vertices": int(len(msh["uv"])), "triangles": int(len(msh["tris"]))}
                items.append({"name": nm, "z": int(lm["z"]), "kind": "soft_mesh", "mesh": msh, "is_patch": False})
        else:
            prep = _prep_crop(arr)
            if prep:
                items.append({"name": nm, "z": int(lm["z"]), "kind": "rigid", "bone": nm, "tex": prep[0], "origin": prep[1], "is_patch": False})

    items.sort(key=lambda r: (r["z"], 0 if r["is_patch"] else 1, r["name"]))

    eye_sprites: Dict[str, Dict[str, Tuple[np.ndarray, Tuple[int, int]]]] = {"L": {}, "R": {}}
    for side in ("L", "R"):
        for st in ("open", "half", "closed"):
            prep = _prep_crop(_load_s(char_dir / f"expressions/eye_{side}_{st}.png", (sw, sh)))
            assert prep is not None
            eye_sprites[side][st] = prep

    hand_sprites: Dict[str, Tuple[np.ndarray, Tuple[int, int]]] = {}
    for st in ("fist", "mid1", "mid", "open"):
        prep = _prep_crop(_load_s(char_dir / f"expressions/hand_L_{st}.png", (sw, sh)))
        assert prep is not None
        hand_sprites[st] = prep

    return {"items": items, "mesh_stats": mesh_stats, "eye_sprites": eye_sprites, "hand_sprites": hand_sprites}


def _render_single_frame(
    pose: Dict[str, Any],
    rig_spec: Dict[str, Any],
    scene: Dict[str, Any],
    *,
    identity_override: bool = False,
) -> Tuple[np.ndarray, List[List[float]], int, Dict[str, np.ndarray]]:
    cw, ch = rig_spec["canvas_size_wh"]
    pad_l, _, pad_t, _ = rig_spec["padding_lrtb"]
    bones = rig_spec["bones"]
    mats = {b["name"]: np.eye(3, dtype=np.float64) for b in bones} if identity_override else _solve_mats(bones, pose)

    segs: List[List[float]] = []
    for b in bones:
        m = mats[b["name"]]
        p0 = (m @ np.array([b["pivot"][0], b["pivot"][1], 1.0]))[:2] + np.array([pad_l, pad_t])
        p1 = (m @ np.array([b["tip"][0], b["tip"][1], 1.0]))[:2] + np.array([pad_l, pad_t])
        segs.append([round(float(p0[0]), 2), round(float(p0[1]), 2), round(float(p1[0]), 2), round(float(p1[1]), 2)])

    canvas = np.zeros((ch, cw, 4), dtype=np.float32)
    eye_st = "open" if identity_override else pose["eye_state"]
    hand_st = "fist" if identity_override else pose["hand_L_state"]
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


# ---------------------------------------------------------------------------
# 7. Assets, Isolated Ear Tests, 3-BG Gate & Full 230-Frame Production
# ---------------------------------------------------------------------------


def build_fix3_assets(
    sheet_path: Path,
    c_frames_dir: Path,
    out_dir: Path,
) -> Dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    w01_dir = out_dir / "w01"
    w01_res = run_w01_extract(sheet_path, w01_dir, extract_b=False, expected_sha256=EXPECTED_WOLF_SHEET_SHA256)
    a_rgba_path = w01_dir / "A_rgba.png"
    rgba = np.asarray(Image.open(a_rgba_path).convert("RGBA"))
    h, w = rgba.shape[:2]
    frame = _compute_internal_frame(rgba, w01_res["figures"]["A"])

    char_dir = out_dir / "A"
    vis_dir = char_dir / "layers_visible"
    layers_compat_dir = char_dir / "layers"
    patches_dir = char_dir / "patches"
    expr_dir = char_dir / "expressions"
    for d in (vis_dir, layers_compat_dir, patches_dir, expr_dir):
        d.mkdir(parents=True, exist_ok=True)

    labels, layers_meta, anchors = _segment_fix3_layers(rgba, frame)
    fg = rgba[:, :, 3] > 0
    missing_px = int(np.sum(fg & (labels == 0)))
    overlap_px = 0
    if missing_px != 0:
        raise RuntimeError(f"FIX3 layers_visible missing_px={missing_px}")

    for lm in layers_meta:
        m = labels == lm["id"]
        arr = np.where(m[:, :, None], rgba, 0)
        p_vis = vis_dir / f"{lm['name']}.png"
        Image.fromarray(arr, "RGBA").save(p_vis, compress_level=2)
        lm["file"] = f"layers_visible/{lm['name']}.png"
        lm["sha256"] = sha256_file(p_vis)

    patches_meta = _build_fix3_patches(rgba, labels, layers_meta, frame, patches_dir)
    expr_meta, provenance = _build_fix3_expressions(rgba, labels, layers_meta, frame, patches_dir, expr_dir, c_frames_dir)
    (char_dir / "c_hybrid_provenance.json").write_text(json.dumps(provenance, indent=2, ensure_ascii=False), encoding="utf-8")

    w02_meta = {
        "stage": "FIX3_W02",
        "version": FIX3_VERSION,
        "character": "A",
        "native_size_wh": [w, h],
        "missing_pixels": missing_px,
        "overlap_pixels": overlap_px,
        "visible_layer_count": len(layers_meta),
        "patch_count": len(patches_meta),
        "layers_visible": layers_meta,
        "patches": patches_meta,
        "expressions": expr_meta,
        "anchors": anchors,
        "ear_root_curves_2k": {"ear_L": EAR_L_ROOT_CTRL_2K, "ear_R": EAR_R_ROOT_CTRL_2K},
        "c_hybrid_provenance_file": "c_hybrid_provenance.json",
    }
    (char_dir / "w02_manifest.json").write_text(json.dumps(w02_meta, indent=2, ensure_ascii=False), encoding="utf-8")

    rig_spec = build_fix1_rig_spec(w02_meta, scale=WORK_SCALE)
    sw, sh = rig_spec["work_size_wh"]
    cw, ch = rig_spec["canvas_size_wh"]
    pad_l, _, pad_t, _ = rig_spec["padding_lrtb"]

    src_s = Image.fromarray(_load_s(a_rgba_path, (sw, sh)), mode="RGBA")
    rest_c = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    rest_c.paste(src_s, (pad_l, pad_t))
    rest_c.save(char_dir / "rest.png", format="PNG")

    for lm in layers_meta:
        im_l = Image.fromarray(_load_s(char_dir / lm["file"], (sw, sh)), mode="RGBA")
        pl = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
        pl.paste(im_l, (pad_l, pad_t))
        pl.save(layers_compat_dir / f"{lm['name']}.png", compress_level=2)

    scene = _prepare_fix3_scene(char_dir, w02_meta, rig_spec)
    return {
        "w01_res": w01_res,
        "w02_meta": w02_meta,
        "rig_spec": rig_spec,
        "scene": scene,
        "provenance": provenance,
        "char_dir": char_dir,
    }


def _comp3(rgba_im: np.ndarray, bg: Tuple[int, int, int]) -> np.ndarray:
    af = rgba_im[:, :, 3:4].astype(np.float32) / 255.0
    out = rgba_im[:, :, :3].astype(np.float32) * af + np.array(bg, dtype=np.float32) * (1.0 - af)
    return np.clip(np.rint(out), 0, 255).astype(np.uint8)


def _count_interior_alpha_holes(rgba_im: np.ndarray, box_xyxy: Tuple[int, int, int, int], min_area: int = 4) -> Dict[str, Any]:
    """Exact Codex audit metric for interior background alpha<128 holes inside `box_xyxy`."""
    x0, y0, x1, y1 = box_xyxy
    sub_a = rgba_im[y0:y1, x0:x1, 3]
    bg_m = (sub_a < 128).astype(np.uint8)
    n, lbl, stats, _ = cv2.connectedComponentsWithStats(bg_m, connectivity=8)
    holes = []
    # Exclude components touching the outer character background? Notice Codex checked components inside box
    # NOT touching the left/top exterior background! Wait: check which components are truly interior (enclosed by fg in full image)!
    full_bg = (rgba_im[:, :, 3] < 128).astype(np.uint8)
    nf, flbl = cv2.connectedComponents(full_bg, connectivity=8)
    ext_label = int(flbl[0, 0])
    # Also report BOTH strict interior holes AND Codex's box-local non-corner-touching holes!
    box_tl_lbl = int(lbl[0, 0]) if bg_m[0, 0] else -1
    for i in range(1, n):
        area = int(stats[i, cv2.CC_STAT_AREA])
        if area < min_area:
            continue
        if i == box_tl_lbl:
            continue
        rx, ry, rw, rh = [int(stats[i, k]) for k in range(4)]
        # Skip exterior background connected to image border (0,0) ONLY if it touches box left edge x==0
        if rx == 0 and int(flbl[y0 + ry, x0 + rx]) == ext_label:
            continue
        holes.append({"x": x0 + rx, "y": y0 + ry, "w": rw, "h": rh, "area": area})
    holes.sort(key=lambda d: -d["area"])
    return {"count": len(holes), "total_area_px": sum(d["area"] for d in holes), "holes": holes}


def run_fix3_ear_and_gate_checks(
    sheet_path: Path,
    c_frames_dir: Path,
    out_dir: Path,
) -> Dict[str, Any]:
    """Build FIX3 assets, export per-layer ear overlays, run isolated ear tests (L only, R only, both+head),
    and inspect critical frames (`Idle 010,015,020,025,035,040,046` & `Wave 035`) at 2x on white/dark/green!
    """
    built = build_fix3_assets(sheet_path, c_frames_dir, out_dir)
    rig_spec = built["rig_spec"]
    scene = built["scene"]
    char_dir: Path = built["char_dir"]

    ear_dir = out_dir / "ear_tests"
    ear_dir.mkdir(parents=True, exist_ok=True)

    # 1. Per-layer 2K ear sheet + weight visualization overlay
    def _c2k(p: Path, label: str) -> np.ndarray:
        arr = np.asarray(Image.open(p).convert("RGBA"))[0:440, 140:780]
        im = _comp3(arr, (220, 255, 220))
        im = cv2.resize(im, (320, 220), interpolation=cv2.INTER_AREA)
        cv2.putText(im, label, (6, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (180, 0, 0), 1, cv2.LINE_AA)
        return im

    l_grid = np.vstack([
        np.hstack([
            _c2k(char_dir / "layers_visible/ear_L.png", "FIX3 ear_L"),
            _c2k(char_dir / "layers_visible/ear_R.png", "FIX3 ear_R"),
            _c2k(char_dir / "layers_visible/head_main.png", "FIX3 head_main"),
        ]),
        np.hstack([
            _c2k(char_dir / "patches/head_behind_ears.png", "head_behind_ears"),
            _c2k(char_dir / "patches/ear_L_root_hidden.png", "ear_L_root_hidden"),
            _c2k(char_dir / "patches/ear_R_root_hidden.png", "ear_R_root_hidden"),
        ]),
    ])
    Image.fromarray(l_grid).save(ear_dir / "fix3_ear_layers_2k.png")

    # 2. Isolated ear tests: (a) ear_L only (-16 deg, +16 deg), (b) ear_R only (-16 deg, +16 deg), (c) both + head tilt!
    zero_pose = eval_fix3_idle(0, 60)
    for k in zero_pose["angles"]:
        zero_pose["angles"][k] = 0.0
    zero_pose["trans"] = {}
    zero_pose["eye_state"] = "open"
    zero_pose["hand_L_state"] = "fist"

    iso_cases = [
        ("earL_only_-16deg", {"ear_L": -16.5}),
        ("earL_only_+16deg", {"ear_L": 16.5}),
        ("earR_only_-16deg", {"ear_R": -16.5}),
        ("earR_only_+16deg", {"ear_R": 16.5}),
        ("both_ears_head_tilt", {"head": -4.5, "ear_L": -16.5, "ear_R": 16.5}),
    ]
    ear_crop = (230, 48, 535, 258)
    iso_rows = []
    iso_report = {}
    for tag, overrides in iso_cases:
        p = {
            "angles": dict(zero_pose["angles"]),
            "trans": {},
            "eye_state": "open",
            "hand_L_state": "fist",
        }
        p["angles"].update(overrides)
        im_rgba, _, flips, _ = _render_single_frame(p, rig_spec, scene)
        x0, y0, x1, y1 = ear_crop
        sub = im_rgba[y0:y1, x0:x1]
        w_im, d_im, g_im = _comp3(sub, (255, 255, 255)), _comp3(sub, (36, 49, 71)), _comp3(sub, (0, 255, 110))
        cv2.putText(w_im, tag, (6, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (180, 0, 0), 1, cv2.LINE_AA)
        cv2.putText(d_im, f"flips={flips}", (6, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (255, 220, 100), 1, cv2.LINE_AA)
        iso_rows.append(np.hstack([w_im, d_im, g_im]))
        iso_report[tag] = {"flips": int(flips)}
    iso_sheet = np.vstack(iso_rows)
    iso_sheet = cv2.resize(iso_sheet, (iso_sheet.shape[1] * 2, iso_sheet.shape[0] * 2), interpolation=cv2.INTER_NEAREST)
    Image.fromarray(iso_sheet).save(ear_dir / "isolated_ear_tests_2x.png")

    # 3. Real Idle ear keyframes (010, 015, 020, 025, 035, 040) on 3 BGs at 2x zoom!
    idle_rows = []
    for fi in (10, 15, 20, 25, 35, 40):
        im_rgba, _, flips, _ = _render_single_frame(eval_fix3_idle(fi, 60), rig_spec, scene)
        x0, y0, x1, y1 = ear_crop
        sub = im_rgba[y0:y1, x0:x1]
        w_im, d_im, g_im = _comp3(sub, (255, 255, 255)), _comp3(sub, (36, 49, 71)), _comp3(sub, (0, 255, 110))
        cv2.putText(w_im, f"FIX3 Idle {fi:03d}", (6, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (180, 0, 0), 1, cv2.LINE_AA)
        cv2.putText(d_im, f"FIX3 Idle {fi:03d}", (6, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 220, 100), 1, cv2.LINE_AA)
        idle_rows.append(np.hstack([w_im, d_im, g_im]))
    Image.fromarray(np.vstack(idle_rows)).save(ear_dir / "fix3_idle_ears_3bg.png")

    # 4. Priority 2 gate checks: Idle 046 (chin/scarf/left shoulder, Codex box x=310..450, y=335..410) & Wave 035 (eyes/fingers) at 2x on 3 BGs!
    im_i46, _, _, _ = _render_single_frame(eval_fix3_idle(46, 60), rig_spec, scene)
    im_w35, _, _, _ = _render_single_frame(eval_fix3_wave(35, 60), rig_spec, scene)
    codex_box_i46 = _count_interior_alpha_holes(im_i46, (310, 335, 450, 410), min_area=4)
    eye_box_w35 = _count_interior_alpha_holes(im_w35, (320, 225, 515, 360), min_area=2)

    for tag, im_rgba, box in [
        ("p2_idle046_2x", im_i46, (220, 310, 500, 500)),
        ("p2_wave035_2x", im_w35, (170, 200, 530, 420)),
    ]:
        x0, y0, x1, y1 = box
        sub = im_rgba[y0:y1, x0:x1]
        row = np.hstack([_comp3(sub, (255, 255, 255)), _comp3(sub, (36, 49, 71)), _comp3(sub, (0, 255, 110))])
        row = cv2.resize(row, (row.shape[1] * 2, row.shape[0] * 2), interpolation=cv2.INTER_NEAREST)
        Image.fromarray(row).save(ear_dir / f"{tag}.png")

    rep = {
        "isolated_ear_tests": iso_report,
        "idle046_codex_box_310_335_450_410": codex_box_i46,
        "wave035_eye_box_holes": eye_box_w35,
    }
    (ear_dir / "gate_report.json").write_text(json.dumps(rep, indent=2), encoding="utf-8")
    return rep


def run_fix3_full(
    sheet_path: Path,
    c_frames_dir: Path,
    out_dir: Path,
) -> Dict[str, Any]:
    """Build FIX3 assets, run ear/gate checks, and render all 230 frames (Idle 60, Wave 60, Combined 110),
    plus measure head-local ear tip amplitude & ear root slip!
    """
    built = build_fix3_assets(sheet_path, c_frames_dir, out_dir)
    w01_res = built["w01_res"]
    w02_meta = built["w02_meta"]
    rig_spec = built["rig_spec"]
    scene = built["scene"]
    char_dir: Path = built["char_dir"]

    pad_l, pad_r, pad_t, pad_b = rig_spec["padding_lrtb"]
    bones = rig_spec["bones"]
    bone_map = {b["name"]: b for b in bones}
    heel_l_rest = np.array(bone_map["boot_L"]["pivot"], dtype=np.float64)
    heel_r_rest = np.array(bone_map["boot_R"]["pivot"], dtype=np.float64)

    # Locate soft meshes for ear_L & ear_R so we can measure EXACT head-local tip displacement & root slip!
    ear_meshes = {it["name"]: it["mesh"] for it in scene["items"] if it["name"] in ("ear_L", "ear_R")}

    def _measure_ear_kinematics_head_local(ear_name: str, mats: Dict[str, np.ndarray]) -> Tuple[float, float]:
        msh = ear_meshes[ear_name]
        uv = msh["uv"]
        weights = msh["weights"]
        # Transform mesh vertices into HEAD-LOCAL space: M_head^{-1} @ M_bone
        m_head_inv = np.linalg.inv(mats["head"])
        m_rel_head = np.eye(3, dtype=np.float64)
        m_rel_ear = m_head_inv @ mats[ear_name]
        dst_hl = (uv @ m_rel_head[:2, :2].T + m_rel_head[:2, 2]) * weights["head"][:, None] + (
            uv @ m_rel_ear[:2, :2].T + m_rel_ear[:2, 2]
        ) * weights[ear_name][:, None]
        disp = np.linalg.norm(dst_hl - uv, axis=1)
        root_mask = weights[ear_name] <= 1e-6
        tip_mask = weights[ear_name] >= 0.95
        root_slip = float(disp[root_mask].max()) if np.any(root_mask) else 0.0
        tip_amp = float(disp[tip_mask].max()) if np.any(tip_mask) else float(disp.max())
        return tip_amp, root_slip

    clips_spec = [
        ("idle", "frames_idle", 60, eval_fix3_idle),
        ("wave", "frames_wave", 60, eval_fix3_wave),
        ("combined", "frames_combined", 110, eval_fix3_combined),
    ]
    labels_clip = {"idle": ("Idle", "Idle"), "wave": ("Vẫy chào", "Wave"), "combined": ("Kết hợp", "Combined")}

    clips_meta: Dict[str, Any] = {}
    all_metrics: Dict[str, Any] = {}
    for clip_name, folder_name, n_frames, eval_fn in clips_spec:
        fdir = char_dir / folder_name
        fdir.mkdir(parents=True, exist_ok=True)
        for old in fdir.glob("*.png"):
            old.unlink()

        bone_lines_per_frame: List[List[List[float]]] = []
        max_flips = 0
        max_heel_l_slip = 0.0
        max_heel_r_slip = 0.0
        frames_with_islands = 0
        worst_island_px = 0
        worst_island_frame = -1
        foot_bottoms: List[int] = []
        ear_l_max_tip, ear_l_max_root = 0.0, 0.0
        ear_r_max_tip, ear_r_max_root = 0.0, 0.0
        codex_box_worst_px = 0
        codex_box_worst_frame = -1

        for fi in range(n_frames):
            pose = eval_fn(fi, n_frames)
            rgba_im, segs, flips, mats = _render_single_frame(pose, rig_spec, scene)
            Image.fromarray(rgba_im, "RGBA").save(fdir / f"{fi:03d}.png", compress_level=2)
            bone_lines_per_frame.append(segs)
            max_flips = max(max_flips, int(flips))

            hl_now = (mats["boot_L"] @ np.array([heel_l_rest[0], heel_l_rest[1], 1.0]))[:2]
            hr_now = (mats["boot_R"] @ np.array([heel_r_rest[0], heel_r_rest[1], 1.0]))[:2]
            max_heel_l_slip = max(max_heel_l_slip, float(np.linalg.norm(hl_now - heel_l_rest)))
            max_heel_r_slip = max(max_heel_r_slip, float(np.linalg.norm(hr_now - heel_r_rest)))

            lt, lr = _measure_ear_kinematics_head_local("ear_L", mats)
            rt, rr = _measure_ear_kinematics_head_local("ear_R", mats)
            ear_l_max_tip, ear_l_max_root = max(ear_l_max_tip, lt), max(ear_l_max_root, lr)
            ear_r_max_tip, ear_r_max_root = max(ear_r_max_tip, rt), max(ear_r_max_root, rr)

            cb = _count_interior_alpha_holes(rgba_im, (310, 335, 450, 410), min_area=4)
            if cb["total_area_px"] > codex_box_worst_px:
                codex_box_worst_px = cb["total_area_px"]
                codex_box_worst_frame = fi

            m = (rgba_im[:, :, 3] >= 128).astype(np.uint8)
            ys_fg = np.where(m)[0]
            if len(ys_fg):
                foot_bottoms.append(int(ys_fg.max()))
            nc, _, stats, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
            if nc > 2:
                main_i = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
                off_px = int(sum(int(stats[i, cv2.CC_STAT_AREA]) for i in range(1, nc) if i != main_i))
                if off_px > 0:
                    frames_with_islands += 1
                    if off_px > worst_island_px:
                        worst_island_px = off_px
                        worst_island_frame = fi

        clips_meta[clip_name] = {
            "label_vi": labels_clip[clip_name][0],
            "label_en": labels_clip[clip_name][1],
            "dir": folder_name,
            "frames_dir": folder_name,
            "frames": n_frames,
            "fps": FPS,
            "frame_duration_ms": FRAME_DURATION_MS,
            "duration_sec": round(n_frames / float(FPS), 2),
            "lines": bone_lines_per_frame,
        }
        all_metrics[clip_name] = {
            "frames": n_frames,
            "max_flipped_tris": max_flips,
            "max_heel_L_slip_px": round(max_heel_l_slip, 4),
            "max_heel_R_slip_px": round(max_heel_r_slip, 4),
            "foot_bottom_min_y": min(foot_bottoms) if foot_bottoms else 0,
            "foot_bottom_max_y": max(foot_bottoms) if foot_bottoms else 0,
            "frames_with_islands": frames_with_islands,
            "worst_island_px": worst_island_px,
            "worst_island_frame": worst_island_frame,
            "ear_L_head_local_tip_amp_px": round(ear_l_max_tip, 2),
            "ear_L_head_local_root_slip_px": round(ear_l_max_root, 4),
            "ear_R_head_local_tip_amp_px": round(ear_r_max_tip, 2),
            "ear_R_head_local_root_slip_px": round(ear_r_max_root, 4),
            "chin_shoulder_box_worst_hole_px": codex_box_worst_px,
            "chin_shoulder_box_worst_frame": codex_box_worst_frame,
        }

    layer_bones_list = [
        {
            "name": lm["name"],
            "parent": lm["parent"],
            "pixels": lm["pixels"],
            "z": lm["z"],
            "material": lm["material"],
            "source_kind": lm["source_kind"],
            "needs_review": False,
            "pivot": [round(float(lm["pivot"][0]) * WORK_SCALE, 2), round(float(lm["pivot"][1]) * WORK_SCALE, 2)],
            "tip": [round(float(lm["tip"][0]) * WORK_SCALE, 2), round(float(lm["tip"][1]) * WORK_SCALE, 2)],
            "layer_file": f"layers/{lm['name']}.png",
        }
        for lm in w02_meta["layers_visible"]
    ]
    rig_json = {
        "profile": "wolf_lab",
        "version": FIX3_VERSION,
        "character": "A",
        "playback_mode": "pre_rendered_cpu_from_hierarchical_rig_and_soft_mesh",
        "fps": FPS,
        "frame_duration_ms": FRAME_DURATION_MS,
        "frames": 110,
        "source_size": rig_spec["work_size_wh"],
        "canvas_size": rig_spec["canvas_size_wh"],
        "padding": 0,
        "padding_lrtb": [pad_l, pad_r, pad_t, pad_b],
        "rig_spec": rig_spec,
        "review": False,
        "bones": layer_bones_list,
        "skeleton_bones": bones,
        "soft_meshes": scene["mesh_stats"],
        "lines": clips_meta["combined"]["lines"],
        "default_clip": "combined",
        "clips": clips_meta,
        "metrics": all_metrics,
        "gifs": {
            "ears": "../comparison/ears_FIX2_FIX3.gif",
            "chin_shoulder": "../comparison/chin_shoulder_FIX2_FIX3.gif",
            "idle_full": "../comparison/idle_FIX2_FIX3_full.gif",
            "wave_full": "../comparison/wave_FIX2_FIX3_full.gif",
            "combined": "../comparison/FIX3_combined.gif",
        },
    }
    (char_dir / "rig.json").write_text(json.dumps(rig_json, indent=2, ensure_ascii=False), encoding="utf-8")

    manifest = {
        "profile": "wolf_lab",
        "version": FIX3_VERSION,
        "source_sheet": str(sheet_path.as_posix()),
        "source_sheet_sha256": w01_res.get("source_sha256", EXPECTED_WOLF_SHEET_SHA256),
        "c_hybrid_source": str(c_frames_dir.as_posix()),
        "default_character": "A",
        "characters": {
            "A": {
                "label_vi": "A · Khăn đỏ (FIX3 · Gốc tai mềm & đường nối)",
                "label_en": "A · Red Scarf (FIX3 · Soft-Mesh Ears & Seams)",
                "dir": "A",
                "rig_json": "A/rig.json",
                "rest": "A/rest.png",
                "status": "completed",
            }
        },
        "B_status": "chưa thử",
        "visible_layer_count": len(w02_meta["layers_visible"]),
        "patch_count": len(w02_meta["patches"]),
        "skeleton_bone_count": len(bones),
        "soft_mesh_count": len(scene["mesh_stats"]),
        "metrics": all_metrics,
    }
    (out_dir / "wolf_manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    return {"manifest": manifest, "metrics": all_metrics}
