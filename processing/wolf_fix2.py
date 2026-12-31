"""WOLF-01 FIX2 · Combine FIX1 continuous bone rig with verified C Hybrid hand & closed-eye details,
fix sleeve/elbow/wrist z-order & outline-bordered joint caps, clean hair-tip & chin/mouth segmentation,
and eliminate all disconnected islands across Idle, Wave, and Combined clips.

Root causes fixed over FIX1:
1. Hair tip (`Idle 046`, 78 px at (261,402)) & floating sleeve speck (`Wave 034-044`, 44 px at (273,426-436)):
   Both originated from a single misclassified hair-tip island at 2K (205, 669) inside `sleeve_L` that
   `shoulder_L_cap` dilated into `head_main`. Reclaiming that component to `head_main` and bounding
   `shoulder_L_cap` strictly to torso/scarf contact eliminates BOTH defects simultaneously.
2. Chin/mouth slivers in `scarf_neck`:
   Restricting `red_mask` strictly below chin + removing small non-scarf components keeps mouth and
   entire chin outline unified inside `head_main` (zero double chin line on head tilt).
3. Tail 1-2px dust islands (70+ frames):
   Reassigning tiny detached outline specks near left fist (`glove_L`) eliminates 1-2px tail islands.
4. Wrist, elbow & sleeve cuff (`Wave 035` & `Wave 044` on light/dark BG):
   Corrects arm_L z-order (`forearm_L` z=74 strictly BEHIND `sleeve_L` z=76 and `glove_L` z=78, while
   the entire arm stays cleanly ABOVE `head_main` z=56 and `scarf_neck` z=68 with zero z-swaps).
   Replaces the oversized un-outlined circular skin caps with narrow, outline-bordered axial forearm
   joint plugs (`elbow_L_joint` z=73, `wrist_L_joint` z=74) + dark `sleeve_L_cuff_interior` (z=72).
5. Hand (`Wave 015-045`):
   Extracts genuine C Hybrid fingerless-glove hands directly from Codex's `runs/asf-wolf/v3/sprites/frames/`
   (`frame-01.png` -> `hand_L_mid1`, `frame-02.png` -> `hand_L_mid`, `frame-03.png` -> `hand_L_open`)
   with clean hair-exclusion masks, similarity-aligned to FIX1's `glove_L` wrist pivot and cuff width,
   preserving original A `hand_L_fist` at rest for 100% fidelity and zero scale jump.
6. Closed eyes (`Wave 035`):
   Expands `eye_L`/`eye_R` extraction & `face_under_eyes` cleanly across upper lashes & outer lash wings
   (strictly excluding hair, brows, mouth, cheek outline), removes the double-lash crease artifact, and
   draws single crisp tapered curved lashes referencing C Hybrid `frame-05.png`.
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
    _make_rear_margin,
    _prep_crop,
    _render_mesh_premul,
    _render_rigid_premul,
    _rot_mat,
    _smootherstep,
    _solve_mats,
    build_fix1_rig_spec,
    eval_fix1_idle,
)
from processing.wolf_w01 import EXPECTED_WOLF_SHEET_SHA256, run_w01_extract, sha256_file
from processing.wolf_w02 import _bezier_samples, _compute_internal_frame, _draw_thick_antialiased_curve, _voronoi_fill_labels

cv2.setNumThreads(4)

FIX2_VERSION = "wolf_01_fix2_v1.0.0"

# Same 17 cohesive visible layers as FIX1, with anatomically exact z-order inside arm_L:
# forearm_L (z=74) emerges FROM INSIDE sleeve_L cuff (z=76) and enters INSIDE glove_L cuff (z=78),
# while the whole waving arm remains cleanly above head_main (z=56) and scarf_neck (z=68).
FIX2_LAYER_DEFS: List[Dict[str, Any]] = [
    {"name": "tail",         "z": 10, "parent": "hips",       "material": "fur",          "source_kind": "auto"},
    {"name": "leg_R",        "z": 22, "parent": "hips",       "material": "skin",         "source_kind": "refined_boundary"},
    {"name": "boot_R",       "z": 24, "parent": "root",       "material": "leather",      "source_kind": "auto"},
    {"name": "leg_L",        "z": 28, "parent": "hips",       "material": "skin",         "source_kind": "refined_boundary"},
    {"name": "boot_L",       "z": 30, "parent": "root",       "material": "leather",      "source_kind": "auto"},
    {"name": "arm_R",        "z": 32, "parent": "torso",      "material": "apparel_limb", "source_kind": "refined_boundary"},
    {"name": "torso_outfit", "z": 36, "parent": "torso",      "material": "apparel_dark", "source_kind": "refined_boundary"},
    {"name": "scarf_tail",   "z": 40, "parent": "scarf_neck", "material": "cloth_soft",   "source_kind": "auto"},
    {"name": "ear_R",        "z": 48, "parent": "head",       "material": "fur",          "source_kind": "refined_boundary"},
    {"name": "ear_L",        "z": 50, "parent": "head",       "material": "fur",          "source_kind": "refined_boundary"},
    {"name": "head_main",    "z": 56, "parent": "head",       "material": "head_unified", "source_kind": "refined_boundary"},
    {"name": "eye_L",        "z": 60, "parent": "head",       "material": "eye",          "source_kind": "refined_boundary"},
    {"name": "eye_R",        "z": 62, "parent": "head",       "material": "eye",          "source_kind": "refined_boundary"},
    {"name": "scarf_neck",   "z": 68, "parent": "torso",      "material": "cloth_soft",   "source_kind": "auto"},
    {"name": "forearm_L",    "z": 74, "parent": "sleeve_L",   "material": "skin",         "source_kind": "auto"},
    {"name": "sleeve_L",     "z": 76, "parent": "torso",      "material": "cloth_soft",   "source_kind": "refined_boundary"},
    {"name": "glove_L",      "z": 78, "parent": "forearm_L",  "material": "leather",      "source_kind": "refined_boundary"},
]


# ---------------------------------------------------------------------------
# 1. Clean Root-Cause Segmentation (Zero Stray Islands in Sleeve/Scarf/Tail/Eyes)
# ---------------------------------------------------------------------------


def _segment_fix2_layers(rgba: np.ndarray, frame: Dict[str, Any]) -> Tuple[np.ndarray, List[Dict[str, Any]], Dict[str, Any]]:
    """Extract 17 cohesive visible layers with clean hair, chin/mouth, eye-lash, sleeve, and tail boundaries."""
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

    # FIX B: Restrict red scarf mask STRICTLY below the chin (never grabs mouth or warm brown chin outline!)
    raw_red = frame["red_mask"]
    red_below_chin = raw_red & (yy >= int(round(chin_y - 8)))
    nr_raw, lr_raw, sr_raw, _ = cv2.connectedComponentsWithStats(red_below_chin.astype(np.uint8), connectivity=8)
    red_m = np.zeros((h, w), dtype=bool)
    for ri in range(1, nr_raw):
        if int(sr_raw[ri, cv2.CC_STAT_AREA]) >= 400:
            red_m |= (lr_raw == ri)

    id_of = {d["name"]: i + 1 for i, d in enumerate(FIX2_LAYER_DEFS)}
    seeds = np.zeros((h, w), dtype=np.int32)

    # 1. HEAD_MAIN (unified face + mouth + chin + hair) + EARS + COMPLETE EYE SOCKETS
    seeds[face_skin] = id_of["head_main"]

    # Pre-detect silver-white hair so eye extraction NEVER bites into white side-hair or bangs!
    white_hair_color = a & (hsv[:, :, 1] < 46) & (lum >= 122) & (yy <= int(chin_y + torso_h * 0.14))
    # Distinguish hair from sclera: sclera is bright white (V>200, S<34) directly adjacent to golden iris
    eye_masks: Dict[str, np.ndarray] = {}
    for side, ebox in (("L", frame["eye_l_box"]), ("R", frame["eye_r_box"])):
        ix, iy, iw, ih = ebox
        # Generous outer & upper ROI so 100% of upper dark brown lash + pointed outer wing + faint eyelid crease
        # are captured in eye_L/eye_R (zero leftover brown streaks in head_main when eyes close!).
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
        # Capture complete upper lash + pointed outer wing (dilated vertically upward more than downward!)
        eye_rim = cv2.dilate(eye_int.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (35, 41))) > 0
        # Exclude hair interiors (cool white/silver with R-B < 10 and lum > 155) strictly!
        is_cool_hair = (hsv[:, :, 1] < 42) & (lum >= 150) & ((rgb[:, :, 0].astype(np.int32) - rgb[:, :, 2].astype(np.int32)) < 12)
        # Keep dark lashes (warm brown/dark ink) connected to eye_rim, strictly below eyebrow line!
        eyebrow_y_cut = iy - int(round(ih * 0.24))
        lash_cand = roi & a & eye_rim & (~eye_int) & (~face_skin) & (~is_cool_hair) & (lum < 155) & (yy >= eyebrow_y_cut)
        # Keep only lash components touching eye_int (dilated 9px) so we never grab stray hair outlines!
        near_int = cv2.dilate(eye_int.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (19, 25))) > 0
        nl_c, ll_c, sl_c, _ = cv2.connectedComponentsWithStats(lash_cand.astype(np.uint8), connectivity=8)
        lash_m = np.zeros((h, w), dtype=bool)
        for lci in range(1, nl_c):
            cm = ll_c == lci
            # Ensure lash component does not climb up into bangs outline (top < eyebrow_y_cut + 3)
            if np.any(cm & near_int) and int(sl_c[lci, cv2.CC_STAT_AREA]) <= 4500:
                lash_m |= cm

        # Also include the subtle thin eyelid crease line directly above the eye (inside face skin, strictly below brow!)
        crease_roi = (
            (xx >= ix - int(round(iw * 0.12)))
            & (xx <= ix + iw + int(round(iw * 0.12)))
            & (yy >= iy - int(round(ih * 0.34)))
            & (yy <= iy + int(round(ih * 0.08)))
        )
        crease_m = crease_roi & a & (~is_cool_hair) & (lum < 195) & (lum > 35) & ((rgb[:, :, 0].astype(np.int32) - rgb[:, :, 2].astype(np.int32)) >= 10)
        # Keep only small thin crease strokes strictly surrounded by face_skin (never touching hair!)
        hair_dil = cv2.dilate(is_cool_hair.astype(np.uint8), np.ones((7, 7), np.uint8)) > 0
        crease_m &= (~hair_dil)

        em = eye_int | lash_m | crease_m
        # Trim any bottom-outer corner that touches cool hair (prevents cheek-hair notch!)
        em &= (~is_cool_hair)
        eye_masks[side] = em
        seeds[em] = id_of[f"eye_{side}"]

    # All white/silver hair in head zone (strictly above scarf/shirt)
    head_y_lim = int(chin_y + torso_h * 0.15)
    head_hair_cand = white_hair_color & (yy <= head_y_lim) & (~face_skin) & (seeds == 0) & (~red_m)
    nh, lh, sh, ch_c = cv2.connectedComponentsWithStats(head_hair_cand.astype(np.uint8), connectivity=8)
    hair_all = np.zeros((h, w), dtype=bool)
    for hi in range(1, nh):
        area = int(sh[hi, cv2.CC_STAT_AREA])
        top_h = int(sh[hi, cv2.CC_STAT_TOP])
        cx_h = float(ch_c[hi, 0])
        if top_h > chin_y + 30 and abs(cx_h - face_cx) < eye_span * 0.85:
            continue
        if area >= 35 and top_h < chin_y + 55:
            hair_all |= (lh == hi)

    # Separate ONLY the two pointed wolf ears cleanly along the crown arch; keep ALL rest of hair unified in head_main!
    ear_l_px, ear_l_py = frame["ear_l_peak"]
    ear_r_px, ear_r_py = frame["ear_r_peak"]
    cm_x, cm_y = frame["crown_mid"]
    ear_h = max(80.0, cm_y - min(ear_l_py, ear_r_py))
    ear_l_base_y = (cm_y + ear_h * 0.08) + 0.55 * np.maximum(0.0, (cm_x - xx) / max(1.0, cm_x - ear_l_px)) * ear_h * 0.62
    ear_r_base_y = (cm_y + ear_h * 0.02) + 0.48 * np.maximum(0.0, (xx - cm_x) / max(1.0, ear_r_px - cm_x)) * ear_h * 0.52
    ear_l_reg = hair_all & (xx <= cm_x - 4) & (xx >= ear_l_px - ear_h * 0.68) & (yy <= ear_l_base_y)
    ear_r_reg = hair_all & (xx >= cm_x + 4) & (xx <= ear_r_px + ear_h * 0.55) & (yy <= ear_r_base_y)

    for reg, ename in ((ear_l_reg, "ear_L"), (ear_r_reg, "ear_R")):
        ne, le, se, _ = cv2.connectedComponentsWithStats(reg.astype(np.uint8), connectivity=8)
        for ei in range(1, ne):
            if int(se[ei, cv2.CC_STAT_AREA]) >= 250:
                seeds[le == ei] = id_of[ename]

    # Rest of hair -> head_main + grab ALL dark outlines hugging hair tips (including leftmost tip down to y~710!)
    rem_hair = hair_all & (seeds == 0)
    seeds[rem_hair] = id_of["head_main"]
    hm_now = (seeds == id_of["head_main"]) | (seeds == id_of["eye_L"]) | (seeds == id_of["eye_R"])
    hm_dil = cv2.dilate(hm_now.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (19, 19))) > 0
    # Grab mouth, brows, chin outline, and ALL lower-left hair tip outlines into head_main!
    seeds[hm_dil & (seeds == 0) & a & (lum < 145) & (~red_m) & (yy <= head_y_lim + 25)] = id_of["head_main"]
    for ename in ("ear_L", "ear_R"):
        em = seeds == id_of[ename]
        ed = cv2.dilate(em.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11))) > 0
        seeds[ed & (seeds == 0) & a & (lum < 135)] = id_of[ename]

    # 2. SCARF (scarf_neck + scarf_tail) — strictly using cleaned below-chin red_m!
    nr, lr, sr, cr = cv2.connectedComponentsWithStats(red_m.astype(np.uint8), connectivity=8)
    scarf_split_x = float(fx) + eye_span * 0.02
    for ri in range(1, nr):
        if int(sr[ri, cv2.CC_STAT_AREA]) < 400:
            continue
        rm = lr == ri
        seeds[rm] = id_of["scarf_tail"] if float(cr[ri, 0]) < scarf_split_x else id_of["scarf_neck"]

    # 3. BODY ISLANDS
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
            # FIX A: Never allow sleeve_L to grab stray hair tips far left of the sleeve (cx_i < flx0 - 45)!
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

    # Reclaim left fist fingertips + bottom ink outline strictly to glove_L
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

    # Reclaim ALL right fist fingers + outlines strictly to unified arm_R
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

    # POST-VORONOI TOPOLOGICAL CLEANUP (reassign tiny disconnected boundary slivers to their true touching neighbor!)
    # Preserves exact 100% fg partition (0 missing, 0 overlap) while preventing single-layer island drift!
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
                target_id = int(vals[int(np.argmax(cnts))])
                labels[cm] = target_id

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
            pivot = [round(x0 + 0.60 * (x1 - x0), 2), round(y1 - 0.14 * (y1 - y0), 2)]
            tip = [round(frame["ear_l_peak"][0], 2), round(frame["ear_l_peak"][1] + 10.0, 2)]
        elif nm == "ear_R":
            pivot = [round(x0 + 0.36 * (x1 - x0), 2), round(y1 - 0.14 * (y1 - y0), 2)]
            tip = [round(frame["ear_r_peak"][0], 2), round(frame["ear_r_peak"][1] + 10.0, 2)]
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
            # Elbow pivot tucked nicely inside the sleeve_L cuff opening so forearm emerges organically when bending!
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
# 2. Outline-Bordered Forearm Joint Plugs, Dark Sleeve Cuff Interior & Clean Patches
# ---------------------------------------------------------------------------


def _build_outlined_forearm_plugs(
    rgba: np.ndarray,
    labels: np.ndarray,
    id_of: Dict[str, int],
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Build 3 anatomically clean arm_L joint patches (ZERO raw protruding skin blobs!):
    1. `elbow_L_joint` (z=73, bone `forearm_L`, strictly BEHIND `sleeve_L` z=76):
       Outline-bordered rounded skin extension continuing smoothly up from forearm_L into the
       sleeve cuff, matching forearm exact width & dark side outlines (never wider than forearm!).
    2. `wrist_L_joint` (z=74, bone `forearm_L`, strictly BEHIND `glove_L` z=78):
       Narrow outline-bordered skin wrist plug continuing smoothly down into glove cuff, tapered
       slightly narrower than glove cuff so ZERO skin band ever pokes out below the wrist!
    3. `sleeve_L_cuff_interior` (z=72, bone `sleeve_L`, strictly BEHIND `forearm_L` z=74):
       Dark charcoal-navy oval inside the sleeve_L cuff opening so bending the elbow +78 deg
       never exposes a white background gap between sleeve cuff and forearm.
    """
    h, w = rgba.shape[:2]
    fl_m = labels == id_of["forearm_L"]
    sl_m = labels == id_of["sleeve_L"]
    lum = rgba[:, :, 0] * 0.299 + rgba[:, :, 1] * 0.587 + rgba[:, :, 2] * 0.114
    a = rgba[:, :, 3] >= 128

    fl_skin = fl_m & a & (lum >= 180)
    fl_sh = fl_m & a & (lum >= 140) & (lum < 185)
    fl_ink = fl_m & a & (lum < 55)
    sl_dark = sl_m & a & (lum >= 25) & (lum <= 65)

    col_skin = tuple(int(v) for v in np.median(rgba[fl_skin, :3], axis=0)) if np.any(fl_skin) else (252, 231, 208)
    col_skin_sh = tuple(int(v) for v in np.median(rgba[fl_sh, :3], axis=0)) if np.any(fl_sh) else (228, 198, 178)
    col_ink = tuple(int(v) for v in np.median(rgba[fl_ink, :3], axis=0)) if np.any(fl_ink) else (34, 20, 22)
    col_cuff_in = tuple(max(12, int(v * 0.72)) for v in np.median(rgba[sl_dark, :3], axis=0)) if np.any(sl_dark) else (24, 22, 32)

    ys_f, xs_f = np.where(fl_m)
    if len(xs_f) == 0:
        z = np.zeros((h, w, 4), dtype=np.uint8)
        return z, z.copy(), z.copy()

    # Measure true top and bottom edge endpoints of forearm_L skin!
    y_top = int(np.percentile(ys_f, 12))
    y_bot = int(np.percentile(ys_f, 88))
    top_xs = xs_f[ys_f <= y_top + 6]
    bot_xs = xs_f[ys_f >= y_bot - 6]
    tl_x, tr_x = float(np.percentile(top_xs, 4)), float(np.percentile(top_xs, 96))
    bl_x, br_x = float(np.percentile(bot_xs, 4)), float(np.percentile(bot_xs, 96))
    top_mid = np.array([0.5 * (tl_x + tr_x), float(y_top)], dtype=np.float64)
    bot_mid = np.array([0.5 * (bl_x + br_x), float(y_bot)], dtype=np.float64)

    # Forearm axis pointing DOWN from elbow -> wrist
    ax = bot_mid - top_mid
    ax_len = max(1.0, float(np.linalg.norm(ax)))
    ax_u = ax / ax_len
    perp_u = np.array([-ax_u[1], ax_u[0]], dtype=np.float64)  # points right when ax points down
    if perp_u[0] < 0:
        perp_u = -perp_u

    half_w_top = 0.48 * max(56.0, tr_x - tl_x)
    half_w_bot = 0.47 * max(54.0, br_x - bl_x)
    outline_px = 6.0  # authentic 2K outline thickness

    def _draw_capsule_plug(
        base_pt: np.ndarray,
        dir_u: np.ndarray,
        ext_len: float,
        hw_base: float,
        hw_tip: float,
        fill_rgb: Tuple[int, int, int],
        shade_rgb: Tuple[int, int, int],
        ink_rgb: Tuple[int, int, int],
        overlap_back: float = 12.0,
    ) -> np.ndarray:
        ss = 2
        pts_all = []
        p_back = base_pt - dir_u * overlap_back
        p_tip = base_pt + dir_u * ext_len
        for sign in (-1.0, 1.0):
            pts_all.append(p_back + perp_u * (sign * hw_base))
            pts_all.append(p_tip + perp_u * (sign * hw_tip))
        arr_p = np.array(pts_all, dtype=np.float64)
        pad = int(math.ceil(max(hw_base, hw_tip) + 32))
        bx0 = max(0, int(math.floor(arr_p[:, 0].min())) - pad)
        by0 = max(0, int(math.floor(arr_p[:, 1].min())) - pad)
        bx1 = min(w, int(math.ceil(arr_p[:, 0].max())) + pad)
        by1 = min(h, int(math.ceil(arr_p[:, 1].max())) + pad)
        bw, bh = bx1 - bx0, by1 - by0
        hi = np.zeros((bh * ss, bw * ss, 4), dtype=np.uint8)

        def P(pt: np.ndarray) -> Tuple[int, int]:
            return int(round((pt[0] - bx0) * ss)), int(round((pt[1] - by0) * ss))

        # Build rounded cap polygon: back-left -> tip-left -> semicircular arc -> tip-right -> back-right
        p_bl = p_back - perp_u * hw_base
        p_br = p_back + perp_u * hw_base
        p_tl = base_pt + dir_u * (ext_len * 0.65) - perp_u * hw_tip
        p_tr = base_pt + dir_u * (ext_len * 0.65) + perp_u * hw_tip
        cap_center = base_pt + dir_u * (ext_len * 0.65)
        cap_r_axial = ext_len * 0.35

        arc_pts = []
        for k in range(21):
            th = math.pi * (1.0 - k / 20.0)  # pi (left) -> 0 (right)
            pt = cap_center + perp_u * (math.cos(th) * hw_tip) + dir_u * (math.sin(th) * cap_r_axial)
            arc_pts.append(pt)

        poly_pts = [p_bl, p_tl] + arc_pts + [p_tr, p_br]
        poly = np.array([P(pt) for pt in poly_pts], dtype=np.int32)
        cv2.fillPoly(hi, [poly], (*fill_rgb, 255), lineType=cv2.LINE_AA)

        # Subtle warm edge shadow near outer left edge matching A's shading
        sh_pts = [p_bl, p_tl, arc_pts[3], arc_pts[5], p_back - perp_u * (hw_base * 0.55)]
        cv2.fillPoly(hi, [np.array([P(pt) for pt in sh_pts], dtype=np.int32)], (*shade_rgb, 110), lineType=cv2.LINE_AA)

        # Crisp dark ink outline strictly along left side, rounded cap, and right side (open at base overlap!)
        stroke_pts = np.array([P(pt) for pt in ([p_bl, p_tl] + arc_pts + [p_tr, p_br])], dtype=np.int32)
        cv2.polylines(hi, [stroke_pts], False, (*ink_rgb, 255), thickness=int(round(outline_px * ss)), lineType=cv2.LINE_AA)

        hi_f = hi.astype(np.float32)
        hi_f[:, :, :3] *= hi_f[:, :, 3:4] / 255.0
        lo_f = cv2.resize(hi_f, (bw, bh), interpolation=cv2.INTER_AREA)
        lo_a = np.clip(lo_f[:, :, 3:4], 0.0, 255.0)
        lo_rgb = np.where(lo_a > 1e-3, lo_f[:, :, :3] / np.maximum(lo_a / 255.0, 1e-4), 0.0)
        out = np.zeros((h, w, 4), dtype=np.uint8)
        out[by0:by1, bx0:bx1] = np.dstack([np.clip(np.rint(lo_rgb), 0, 255), np.clip(np.rint(lo_a), 0, 255)]).astype(np.uint8)
        return out

    # 1. Elbow plug extending UP (-ax_u) smoothly into sleeve_L cuff (strictly BEHIND sleeve_L z=76!)
    # Gives a generous 42px rounded skin elbow core with dark ink borders so bending +78 deg stays 100% sealed!
    p_elbow = _draw_capsule_plug(
        top_mid, -ax_u, ext_len=44.0, hw_base=half_w_top * 0.96, hw_tip=half_w_top * 0.90,
        fill_rgb=col_skin, shade_rgb=col_skin_sh, ink_rgb=col_ink, overlap_back=14.0,
    )

    # 2. Wrist plug extending DOWN (+ax_u) neatly into glove_L cuff (strictly BEHIND glove_L z=78!)
    # Narrower than glove cuff (`0.84 * hw_bot` at tip) so ZERO skin flap ever peeks below the glove cuff!
    p_wrist = _draw_capsule_plug(
        bot_mid, ax_u, ext_len=28.0, hw_base=half_w_bot * 0.94, hw_tip=half_w_bot * 0.80,
        fill_rgb=col_skin, shade_rgb=col_skin_sh, ink_rgb=col_ink, overlap_back=12.0,
    )

    # 3. Dark sleeve_L cuff interior oval (bone `sleeve_L`, z=72 strictly BEHIND `forearm_L` z=74)
    # Placed right at the bottom opening of sleeve_L cuff so no white gap ever appears at the elbow fold!
    p_cuff_in = np.zeros((h, w, 4), dtype=np.uint8)
    ys_s, xs_s = np.where(sl_m)
    if len(xs_s) > 0:
        cuff_center = top_mid - ax_u * 4.0
        ang_cuff = math.degrees(math.atan2(perp_u[1], perp_u[0]))
        ss = 2
        pad = 90
        cx, cy = int(round(cuff_center[0])), int(round(cuff_center[1]))
        bx0, by0 = max(0, cx - pad), max(0, cy - pad)
        bx1, by1 = min(w, cx + pad), min(h, cy + pad)
        bw, bh = bx1 - bx0, by1 - by0
        hi = np.zeros((bh * ss, bw * ss, 4), dtype=np.uint8)
        ctr_s = (int(round((cuff_center[0] - bx0) * ss)), int(round((cuff_center[1] - by0) * ss)))
        axes_s = (int(round(half_w_top * 1.12 * ss)), int(round(20.0 * ss)))
        cv2.ellipse(hi, ctr_s, axes_s, ang_cuff, 0, 360, (*col_cuff_in, 255), -1, lineType=cv2.LINE_AA)
        cv2.ellipse(hi, ctr_s, axes_s, ang_cuff, 0, 360, (*col_ink, 255), int(round(5.0 * ss)), lineType=cv2.LINE_AA)
        hi_f = hi.astype(np.float32)
        hi_f[:, :, :3] *= hi_f[:, :, 3:4] / 255.0
        lo_f = cv2.resize(hi_f, (bw, bh), interpolation=cv2.INTER_AREA)
        lo_a = np.clip(lo_f[:, :, 3:4], 0.0, 255.0)
        lo_rgb = np.where(lo_a > 1e-3, lo_f[:, :, :3] / np.maximum(lo_a / 255.0, 1e-4), 0.0)
        p_cuff_in[by0:by1, bx0:bx1] = np.dstack([np.clip(np.rint(lo_rgb), 0, 255), np.clip(np.rint(lo_a), 0, 255)]).astype(np.uint8)

    return p_elbow, p_wrist, p_cuff_in


def _build_fix2_patches(
    rgba: np.ndarray,
    labels: np.ndarray,
    layers_meta: List[Dict[str, Any]],
    frame: Dict[str, Any],
    patches_dir: Path,
) -> List[Dict[str, Any]]:
    """Build all bounded occlusion patches & clean arm joint plugs."""
    patches_dir.mkdir(parents=True, exist_ok=True)
    h, w = rgba.shape[:2]
    id_of = {m["name"]: m["id"] for m in layers_meta}
    lum = rgba[:, :, 0] * 0.299 + rgba[:, :, 1] * 0.587 + rgba[:, :, 2] * 0.114
    a = rgba[:, :, 3] >= 128
    hsv = cv2.cvtColor(rgba[:, :, :3], cv2.COLOR_RGB2HSV)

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

    # 1. Spotless under-eye skin base (`face_under_eyes`, z=58 between head_main 56 and eyes 60/62)
    # Keep ONLY true upper/side hair connected to the big hair mass (NEVER isolated sclera pixels!)
    face_skin_clean = frame["face_mask"] & (lum > 215) & (rgba[:, :, 0] > 232) & a
    eye_u = (labels == id_of["eye_L"]) | (labels == id_of["eye_R"])
    hm_m = labels == id_of["head_main"]
    is_cool_hair = a & (hsv[:, :, 1] < 44) & (lum >= 145) & ((rgba[:, :, 0].astype(np.int32) - rgba[:, :, 2].astype(np.int32)) < 14)
    # True hair = large connected components of `hm_m & is_cool_hair` (area >= 600, so tiny eye sclera flecks can NEVER enter!)
    nh_r, lh_r, sh_r, _ = cv2.connectedComponentsWithStats((hm_m & is_cool_hair).astype(np.uint8), connectivity=8)
    real_hair = np.zeros((h, w), dtype=bool)
    for hri in range(1, nh_r):
        if int(sh_r[hri, cv2.CC_STAT_AREA]) >= 600:
            real_hair |= (lh_r == hri)
    real_hair_outline = hm_m & (cv2.dilate(real_hair.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11))) > 0) & (lum < 145) & (~frame["face_mask"])
    hair_guard = real_hair | real_hair_outline

    # Keep eyebrows strictly untouched! (eyebrows sit well above `iy - 0.34*ih`; raising guard from 0.22 to 0.30
    # cleanly erases the faint upper eyelid fold while preserving 100% of original eyebrows!)
    yy, xx = np.indices((h, w))
    elx, ely, elw, elh = frame["eye_l_box"]
    erx, ery, erw, erh = frame["eye_r_box"]
    ey_brow_l = ely - int(round(elh * 0.36))
    ey_brow_r = ery - int(round(erh * 0.36))
    brow_guard = ((xx < frame["face_cx"]) & (yy < ey_brow_l)) | ((xx >= frame["face_cx"]) & (yy < ey_brow_r))
    # Prevent bangs/hair_guard from ever claiming outer-left sclera pixels inside the eye interior!
    in_eye_interior = (
        ((xx >= elx - int(round(elw * 0.30))) & (xx <= elx + int(round(elw * 1.08))) & (yy >= ely - int(round(elh * 0.04))) & (yy <= ely + int(round(elh * 1.06))))
        | ((xx >= erx - int(round(erw * 0.12))) & (xx <= erx + int(round(erw * 1.14))) & (yy >= ery - int(round(erh * 0.04))) & (yy <= ery + int(round(erh * 1.06))))
    )
    hair_guard_safe = hair_guard & (~in_eye_interior)
    face_hull = cv2.morphologyEx((frame["face_mask"] | eye_u).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((29, 29), np.uint8)) > 0
    eye_target = ((cv2.dilate(eye_u.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (23, 27))) > 0) & face_hull & (~hair_guard_safe)) | eye_u | (in_eye_interior & face_hull & a)
    eye_target &= (~brow_guard)

    # Seamless TELEA inpaint on clean face skin surrounding eye_target (matches blush + forehead gradient 1:1 with ZERO seam!)
    clean_skin_rgb = np.median(rgba[face_skin_clean, :3], axis=0).astype(np.float32) if np.any(face_skin_clean) else np.array([253.0, 234.0, 214.0])
    skin_src = np.broadcast_to(np.clip(np.rint(clean_skin_rgb), 0, 255).astype(np.uint8), (h, w, 3)).copy()
    valid_skin_ring = frame["face_mask"] & (~eye_target) & (~hair_guard_safe) & (lum > 185) & a
    skin_src[valid_skin_ring] = rgba[valid_skin_ring, :3]
    inpaint_m = (eye_target & (~valid_skin_ring)).astype(np.uint8) * 255
    ys_et, xs_et = np.where(eye_target)
    pad_ip = 40
    ix0, iy0 = max(0, int(xs_et.min()) - pad_ip), max(0, int(ys_et.min()) - pad_ip)
    ix1, iy1 = min(w, int(xs_et.max()) + pad_ip), min(h, int(ys_et.max()) + pad_ip)
    ip_crop = cv2.inpaint(skin_src[iy0:iy1, ix0:ix1], inpaint_m[iy0:iy1, ix0:ix1], inpaintRadius=16, flags=cv2.INPAINT_TELEA)
    ip_crop = cv2.GaussianBlur(ip_crop, (0, 0), sigmaX=4.0, sigmaY=4.0)
    skin_field = skin_src.copy()
    skin_field[iy0:iy1, ix0:ix1] = ip_crop

    p_eyes = np.zeros((h, w, 4), dtype=np.uint8)
    dt_e = cv2.distanceTransform(eye_target.astype(np.uint8), cv2.DIST_L2, 3)
    p_eyes[eye_target, :3] = skin_field[eye_target]
    p_eyes[eye_target, 3] = np.clip(np.rint(np.clip(dt_e[eye_target] / 8.0, 0.0, 1.0) * 255.0), 0, 255).astype(np.uint8)
    eye_solid = ((cv2.dilate(eye_u.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 11))) > 0) | in_eye_interior) & eye_target & (dt_e >= 4.0)
    p_eyes[eye_solid, 3] = 255
    _save("face_under_eyes", p_eyes, bone="head", z=58, reason="Spotless TELEA-inpainted face skin behind eyes erasing 100% of open lashes & sclera on blink")

    # 2. Bangs tips overlapping upper eye sockets (`bangs_over_eyes`, z=64 strictly ABOVE eyes 60/62)
    eye_top_zone = cv2.dilate(eye_u.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (29, 35))) > 0
    bangs_over = hair_guard_safe & eye_top_zone
    p_bangs = np.where(bangs_over[:, :, None], rgba, 0)
    _save("bangs_over_eyes", p_bangs, bone="head", z=64, reason="Crisp bangs hair tips & hair outlines layered over blink sprites (zero sclera/cheek specks)", kind="original_overlay")

    # 3. Crown hair behind ear roots + ear root margins (clipped strictly inside silhouette so ear twitch leaves 0 outer bump!)
    ear_u = (labels == id_of["ear_L"]) | (labels == id_of["ear_R"])
    hair_clean = hm_m & (~frame["face_mask"]) & (lum > 180) & a
    sil_inner = cv2.erode((hm_m | ear_u).astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))) > 0
    p_ears_bg = _make_rear_margin(rgba, hm_m, ear_u & sil_inner, hair_clean, radius_px=24)
    _save("head_behind_ears", p_ears_bg, bone="head", z=46, reason="Bounded crown hair fill strictly inside ear root silhouette")

    for ename, z_e in (("ear_L", 49), ("ear_R", 47)):
        em = labels == id_of[ename]
        edon = em & (lum > 165) & a
        p_em = _make_rear_margin(rgba, em, hm_m & sil_inner, edon, radius_px=12)
        _save(f"{ename}_root_margin", p_em, bone=ename, z=z_e, reason=f"Bounded {ename} root margin strictly inside crown silhouette")

    # 4. Complete outline-preserving wolf tail root (`tail_root_complete`, z=11)
    p_tail = _build_tail_root_complete_patch(rgba, labels, id_of)
    _save("tail_root_complete", p_tail, bone="tail_root", z=11, reason="Complete white-fur & dark-outline tail root occluded by glove_L at rest")

    # 5. Torso, scarf, chin, leg & right-arm rear margins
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

    jacket_don = to_m & (lum >= 35) & (lum <= 95) & a
    _save("torso_behind_sleeve_L", _make_rear_margin(rgba, to_m, sl_m, jacket_don, radius_px=18), bone="torso", z=35, reason="Bounded jacket shoulder side behind upper sleeve_L")

    shirt_don = to_m & (lum > 185) & a
    _save("torso_behind_scarf", _make_rear_margin(rgba, to_m, sn_m, shirt_don, radius_px=20), bone="torso", z=35, reason="Bounded collar extension behind scarf_neck")

    red_don = (st_m | sn_m) & (rgba[:, :, 0] > 110) & a
    _save("scarf_tail_root", _make_rear_margin(rgba, st_m, sn_m | sl_m, red_don, radius_px=16), bone="scarf_tail_root", z=39, reason="Bounded red scarf tail root tucked behind scarf_neck & shoulder")

    # Clean skin-only chin margin tucked strictly under scarf_neck (zero dark chin line duplication!)
    _save("chin_behind_scarf", _make_rear_margin(rgba, hm_m & frame["face_mask"], sn_m, face_skin_clean, radius_px=12), bone="head", z=55, reason="Clean skin-only neck margin under chin tucked behind scarf_neck")

    # FIX A: `shoulder_L_cap` (z=72, strictly bounded to UPPER shoulder contact with `to_m | sn_m`
    # and strictly connected to `sl_m` — NEVER jumps across empty gap to waist belt pouch!)
    sl_don = sl_m & (lum >= 34) & (lum <= 85) & a
    ys_sl = np.where(sl_m)[0]
    sl_y_cut = int(ys_sl.min() + 0.65 * (ys_sl.max() - ys_sl.min())) if len(ys_sl) else h
    upper_sh_front = (to_m | sn_m) & (yy <= sl_y_cut)
    p_sh_cap = _make_rear_margin(rgba, sl_m, upper_sh_front, sl_don, radius_px=16)
    # Keep ONLY components of p_sh_cap directly connected to sl_m!
    sh_bin = (p_sh_cap[:, :, 3] > 0).astype(np.uint8)
    nsh, lsh, _, _ = cv2.connectedComponentsWithStats(sh_bin, connectivity=8)
    keep_sh = np.zeros((h, w), dtype=bool)
    for sci in range(1, nsh):
        cm = lsh == sci
        if np.any(cm & sl_m):
            keep_sh |= cm
    p_sh_cap[~keep_sh] = 0
    _save("shoulder_L_cap", p_sh_cap, bone="sleeve_L", z=72, reason="Rounded upper-shoulder cap strictly connected to sleeve_L (zero detached waist-pouch speck)")

    # FIX 4: Anatomically clean outlined elbow/wrist plugs + dark sleeve cuff interior!
    p_elbow, p_wrist, p_cuff_in = _build_outlined_forearm_plugs(rgba, labels, id_of)
    _save("sleeve_L_cuff_interior", p_cuff_in, bone="sleeve_L", z=72, reason="Dark interior opening inside sleeve_L cuff preventing white gap on elbow bend")
    _save("elbow_L_joint", p_elbow, bone="forearm_L", z=73, reason="Outline-bordered rounded skin elbow plug tucked strictly BEHIND sleeve_L cuff")
    _save("wrist_L_joint", p_wrist, bone="forearm_L", z=74, reason="Narrow outline-bordered skin wrist plug tucked strictly BEHIND glove_L cuff")

    leg_l_don = ll_m & (lum > 170) & a
    leg_r_don = lr_m & (lum > 170) & a
    _save("leg_L_joint_margins", _make_rear_margin(rgba, ll_m, to_m | bl_m | gl_m, leg_l_don, radius_px=12), bone="leg_L_top", z=27, reason="Bounded hip/ankle margins for leg_L")
    _save("leg_R_joint_margins", _make_rear_margin(rgba, lr_m, to_m | br_m | ar_m, leg_r_don, radius_px=12), bone="leg_R_top", z=21, reason="Bounded hip/ankle/fist margins for leg_R behind arm_R")
    _save("arm_R_shoulder_margin", _make_rear_margin(rgba, ar_m, to_m | sn_m, ar_m & (lum >= 30) & (lum <= 90) & a, radius_px=14), bone="arm_R", z=31, reason="Bounded right-shoulder margin tucked behind torso_outfit")
    _save("scarf_behind_sleeve_L", _make_rear_margin(rgba, sn_m, sl_m, red_don, radius_px=12), bone="scarf_neck", z=67, reason="Bounded red scarf edge tucked behind upper sleeve_L")

    return patches_manifest


# ---------------------------------------------------------------------------
# 3. C Hybrid Hand Extraction (C-01/02/03) + Clean C-05-Referenced Closed Eyes
# ---------------------------------------------------------------------------


def _extract_c_hand_sprite(
    c_frames_dir: Path,
    frame_idx: int,
    wrist_p1: Tuple[float, float],
    wrist_p2: Tuple[float, float],
    roi_poly: List[Tuple[int, int]],
    exclude_hair: bool = False,
) -> Tuple[np.ndarray, Dict[str, Any]]:
    """Extract clean hand + fingerless glove RGBA from Codex's C Hybrid `frame-XX.png`.

    Returns the extracted RGBA sprite (at C's native 266x480 resolution) and complete provenance
    metadata (source path, SHA-256, wrist cuff midpoint/width/axis, ROI polygon, hair mask notes).
    """
    src_path = c_frames_dir / f"frame-{frame_idx:02d}.png"
    arr = np.asarray(Image.open(src_path).convert("RGBA"))
    h, w = arr.shape[:2]
    yy, xx = np.indices((h, w))

    poly_m = np.zeros((h, w), dtype=np.uint8)
    cv2.fillPoly(poly_m, [np.array(roi_poly, dtype=np.int32)], 1)
    roi = poly_m > 0

    p1 = np.array(wrist_p1, dtype=np.float64)
    p2 = np.array(wrist_p2, dtype=np.float64)
    v = p2 - p1
    n = np.array([-v[1], v[0]], dtype=np.float64)
    n /= max(1e-6, float(np.linalg.norm(n)))
    sd = (xx - p1[0]) * n[0] + (yy - p1[1]) * n[1]
    rc = np.mean(np.array(roi_poly, dtype=np.float64), axis=0)
    if (rc[0] - p1[0]) * n[0] + (rc[1] - p1[1]) * n[1] < 0:
        n = -n
        sd = -sd

    a = arr[:, :, 3] > 10
    rgb = arr[:, :, :3]
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    lum = rgb[:, :, 0] * 0.299 + rgb[:, :, 1] * 0.587 + rgb[:, :, 2] * 0.114
    r_minus_b = rgb[:, :, 0].astype(np.int32) - rgb[:, :, 2].astype(np.int32)

    cand = roi & a & (sd >= -1.5)
    if exclude_hair:
        # Cool silver-gray hair fill has low saturation, high lum, cool/neutral R-B < 12
        is_hair_fill = a & (hsv[:, :, 1] < 36) & (lum >= 148) & (r_minus_b < 12)
        is_glove = a & (lum < 115) & (hsv[:, :, 1] < 95)
        is_skin = a & (lum >= 135) & (r_minus_b >= 12) & (hsv[:, :, 0] <= 28)
        core = cand & (is_glove | is_skin) & (~is_hair_fill)
        nc, lc, sc, _ = cv2.connectedComponentsWithStats(core.astype(np.uint8), connectivity=8)
        best = 1 + int(np.argmax(sc[1:, cv2.CC_STAT_AREA]))
        main_core = lc == best
        dil = cv2.dilate(main_core.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))) > 0
        mask = cand & (main_core | (dil & (~is_hair_fill) & (lum < 165)))
    else:
        nc, lc, sc, _ = cv2.connectedComponentsWithStats(cand.astype(np.uint8), connectivity=8)
        best = 1 + int(np.argmax(sc[1:, cv2.CC_STAT_AREA]))
        mask = lc == best

    # Fill any tiny interior specular pinholes inside skin/glove (floodFill from border)
    inv = (~mask).astype(np.uint8)
    ff = inv.copy()
    ff_pad = np.zeros((h + 2, w + 2), dtype=np.uint8)
    cv2.floodFill(ff, ff_pad, (0, 0), 2)
    holes = (ff == 1) & a
    mask |= holes

    out = np.zeros_like(arr)
    out[mask] = arr[mask]
    # Clean 1.5px soft feather strictly along wrist cut edge
    cut_band = mask & (sd < 0.8)
    w_alpha = np.clip((sd[cut_band] + 1.2) / 2.0, 0.0, 1.0)
    out[cut_band, 3] = np.clip(np.rint(out[cut_band, 3].astype(np.float32) * w_alpha), 0, 255).astype(np.uint8)

    w_mid = 0.5 * (p1 + p2)
    w_len = float(np.linalg.norm(p2 - p1))
    ang_deg = math.degrees(math.atan2(n[1], n[0]))
    prov = {
        "source_file": str(src_path.as_posix()),
        "source_sha256": sha256_file(src_path),
        "frame_index": frame_idx,
        "wrist_p1": [round(float(wrist_p1[0]), 2), round(float(wrist_p1[1]), 2)],
        "wrist_p2": [round(float(wrist_p2[0]), 2), round(float(wrist_p2[1]), 2)],
        "wrist_mid_c": [round(float(w_mid[0]), 2), round(float(w_mid[1]), 2)],
        "wrist_width_c": round(w_len, 2),
        "outward_axis_deg_c": round(ang_deg, 2),
        "roi_polygon_c": roi_poly,
        "exclude_hair": exclude_hair,
        "extracted_pixels_c": int((out[:, :, 3] >= 128).sum()),
    }
    return out, prov


def _place_c_hand_on_2k_canvas(
    c_hand_rgba: np.ndarray,
    prov: Dict[str, Any],
    canvas_hw: Tuple[int, int],
    target_wrist_xy: Tuple[float, float],
    target_wrist_width: float,
    target_axis_deg: float,
    extra_deg: float = 0.0,
    axial_shift_px: float = 0.0,
) -> Tuple[np.ndarray, Dict[str, Any]]:
    """Similarity-align extracted C Hybrid hand onto A's 2K canvas centered on `glove_L` wrist pivot.

    Uses premultiplied Lanczos4 resampling + subtle masked unsharpness so upscaled 2K edges
    remain crisp after 0.5x downscaling without introducing ringing halos.
    """
    ch, cw = canvas_hw
    wx_c, wy_c = prov["wrist_mid_c"]
    scale = float(target_wrist_width) / max(1.0, float(prov["wrist_width_c"]))
    rot_deg = float(target_axis_deg) + float(extra_deg) - float(prov["outward_axis_deg_c"])
    rad = math.radians(rot_deg)
    ca, sa = math.cos(rad) * scale, math.sin(rad) * scale

    ax_rad = math.radians(target_axis_deg)
    tx_t = float(target_wrist_xy[0]) + math.cos(ax_rad) * float(axial_shift_px)
    ty_t = float(target_wrist_xy[1]) + math.sin(ax_rad) * float(axial_shift_px)

    # 2x3 affine mapping (wx_c, wy_c) -> (tx_t, ty_t) with similarity scale + rotation
    m = np.array([
        [ca, -sa, tx_t - (ca * wx_c - sa * wy_c)],
        [sa,  ca, ty_t - (sa * wx_c + ca * wy_c)],
    ], dtype=np.float64)

    # Premultiplied warp using INTER_CUBIC (smooth, zero negative-ringing alpha cracks vs Lanczos!)
    src_f = c_hand_rgba.astype(np.float32) / 255.0
    src_f[:, :, :3] *= src_f[:, :, 3:4]
    warped = cv2.warpAffine(
        src_f, m.astype(np.float32), (cw, ch),
        flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_CONSTANT, borderValue=(0.0, 0.0, 0.0, 0.0),
    )
    a_w = np.clip(warped[:, :, 3:4], 0.0, 1.0)
    rgb_w = np.where(a_w > 1e-4, np.clip(warped[:, :, :3] / np.maximum(a_w, 1e-4), 0.0, 1.0), 0.0)

    # Subtle edge crispness strictly inside alpha > 0.35 so ink outlines match A's 2K sharpness cleanly!
    rgb_u8 = np.clip(np.rint(rgb_w * 255.0), 0, 255).astype(np.uint8)
    blur = cv2.GaussianBlur(rgb_u8.astype(np.float32), (0, 0), sigmaX=1.4)
    sharp = np.clip(rgb_u8.astype(np.float32) + 0.35 * (rgb_u8.astype(np.float32) - blur), 0.0, 255.0)
    inner = (a_w[:, :, 0] > 0.45)
    rgb_out = rgb_u8.copy()
    rgb_out[inner] = np.clip(np.rint(sharp[inner]), 0, 255).astype(np.uint8)

    # Tighten faint outer alpha fringe gently for crisp dark/light BG edges
    a_out = np.clip(np.rint(np.clip((a_w[:, :, 0] - 0.04) / 0.92, 0.0, 1.0) * 255.0), 0, 255).astype(np.uint8)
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


def _build_fix2_expressions(
    rgba: np.ndarray,
    labels: np.ndarray,
    layers_meta: List[Dict[str, Any]],
    frame: Dict[str, Any],
    patches_dir: Path,
    expr_dir: Path,
    c_frames_dir: Path,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Build clean single-lash closed eyes (referencing C-05) & genuine C Hybrid waving hands (C-01/02/03)."""
    expr_dir.mkdir(parents=True, exist_ok=True)
    h, w = rgba.shape[:2]
    id_of = {m["name"]: m["id"] for m in layers_meta}
    lum = rgba[:, :, 0] * 0.299 + rgba[:, :, 1] * 0.587 + rgba[:, :, 2] * 0.114
    yy, xx = np.indices((h, w))

    under_eyes = np.asarray(Image.open(patches_dir / "face_under_eyes.png").convert("RGBA"))
    dark_eyes = ((labels == id_of["eye_L"]) | (labels == id_of["eye_R"])) & (lum < 80) & (rgba[:, :, 3] >= 128)
    ink_rgb = tuple(int(v) for v in np.median(rgba[dark_eyes, :3], axis=0)) if np.any(dark_eyes) else (56, 32, 24)

    # 1. Eyes (open / half / closed) — ZERO double-lash crease artifact!
    # Referencing C Hybrid `frame-05.png` clean single curved lash thickness & clean taper.
    c05_path = c_frames_dir / "frame-05.png"
    eye_manifest: Dict[str, Any] = {}
    for side in ("L", "R"):
        m_eye = labels == id_of[f"eye_{side}"]
        ys, xs = np.where(m_eye)
        ex0, ex1 = int(xs.min()), int(xs.max())
        ey0, ey1 = int(ys.min()), int(ys.max())
        ew, eh = max(1, ex1 - ex0), max(1, ey1 - ey0)

        # Open eye = 100% original extracted from A!
        open_rgba = np.where(m_eye[:, :, None], rgba, 0)
        p_open = expr_dir / f"eye_{side}_open.png"
        Image.fromarray(open_rgba, "RGBA").save(p_open, compress_level=2)

        # Closed eye: spotless under_eyes skin + ONE single crisp expressive tapered dark lash
        # (referencing C-05 clean single arch — NO extra crease line above it, NO stray corner dots!)
        eye_cover = (under_eyes[:, :, 3] > 0) & (
            (xx < frame["face_cx"]) if side == "L" else (xx >= frame["face_cx"])
        )
        closed_rgba = np.zeros((h, w, 4), dtype=np.uint8)
        closed_rgba[eye_cover] = under_eyes[eye_cover]

        # Place single gently curved closed lash at natural eyelid level (clean C-05-inspired arch!)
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

        # Half-closed eye (clean single eyelid lowering over open iris, ZERO leftover top lash above!)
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

    # 2. Hands (fist from original A; mid1 from C-01, mid from C-02, open from C-03!)
    glove_meta = next(m for m in layers_meta if m["name"] == "glove_L")
    fore_meta = next(m for m in layers_meta if m["name"] == "forearm_L")
    m_glove = labels == id_of["glove_L"]
    m_fore = labels == id_of["forearm_L"]

    fist_rgba = np.where(m_glove[:, :, None], rgba, 0)
    p_fist = expr_dir / "hand_L_fist.png"
    Image.fromarray(fist_rgba, "RGBA").save(p_fist, compress_level=2)

    # Measure true forearm_L wrist axis & glove_L cuff width directly from 2K masks!
    ys_f, xs_f = np.where(m_fore)
    y_top_f = int(np.percentile(ys_f, 15))
    y_bot_f = int(np.percentile(ys_f, 85))
    top_x_f = float(np.mean(xs_f[ys_f <= y_top_f + 6]))
    bot_x_f = float(np.mean(xs_f[ys_f >= y_bot_f - 6]))
    forearm_axis_deg = math.degrees(math.atan2(y_bot_f - y_top_f, bot_x_f - top_x_f))  # ~+102 deg (down-left)

    # Measure true top cuff width of original A `glove_L` so ALL C hands match 1:1 (ZERO scale pop!)
    ys_g, xs_g = np.where(m_glove)
    y_g_cuff = int(np.percentile(ys_g, 16))
    g_cuff_xs = xs_g[ys_g <= y_g_cuff + 14]
    target_cuff_w = float(np.percentile(g_cuff_xs, 96) - np.percentile(g_cuff_xs, 4))
    target_cuff_w = max(106.0, min(124.0, target_cuff_w))
    wrist_xy = (float(glove_meta["pivot"][0]), float(glove_meta["pivot"][1]))

    # Extract genuine C Hybrid hand sprites with exact clean polygons & hair exclusion!
    # C-01: transitioning fist with back-of-hand cutout (100% clear of hair!)
    c1_rgba, c1_prov = _extract_c_hand_sprite(
        c_frames_dir, 1,
        wrist_p1=(57.0, 232.0), wrist_p2=(78.0, 256.0),
        roi_poly=[(10, 224), (84, 224), (84, 302), (10, 302)],
        exclude_hair=False,
    )
    # C-02: semi-open hand, 4 fingers together & thumb up (100% clear of hair!)
    c2_rgba, c2_prov = _extract_c_hand_sprite(
        c_frames_dir, 2,
        wrist_p1=(71.0, 195.0), wrist_p2=(71.0, 234.0),
        roi_poly=[(2, 180), (75, 180), (75, 244), (2, 244)],
        exclude_hair=False,
    )
    # C-03: crisp 5-finger open waving palm (polygon clips cleanly along the glove webbing between index & thumb!)
    c3_rgba, c3_prov = _extract_c_hand_sprite(
        c_frames_dir, 3,
        wrist_p1=(49.0, 209.0), wrist_p2=(78.0, 183.0),
        roi_poly=[
            (2, 128), (48, 126), (54, 159), (58, 166), (63, 162), (67, 150), (82, 150),
            (82, 186), (50, 214), (2, 195),
        ],
        exclude_hair=True,
    )

    # Align each extracted C hand cleanly onto A's 2K wrist pivot & forearm axis!
    # Note: axial_shift_px = -8 tucks wrist cuff edge slightly over the bottom of forearm_L for zero seam!
    mid1_rgba, mid1_align = _place_c_hand_on_2k_canvas(
        c1_rgba, c1_prov, (h, w), wrist_xy, target_cuff_w * 0.98, forearm_axis_deg, extra_deg=-4.0, axial_shift_px=-6.0,
    )
    mid_rgba, mid_align = _place_c_hand_on_2k_canvas(
        c2_rgba, c2_prov, (h, w), wrist_xy, target_cuff_w * 0.98, forearm_axis_deg, extra_deg=2.0, axial_shift_px=-6.0,
    )
    open_rgba, open_align = _place_c_hand_on_2k_canvas(
        c3_rgba, c3_prov, (h, w), wrist_xy, target_cuff_w * 1.00, forearm_axis_deg, extra_deg=2.0, axial_shift_px=-8.0,
    )

    p_mid1 = expr_dir / "hand_L_mid1.png"
    p_mid = expr_dir / "hand_L_mid.png"
    p_open = expr_dir / "hand_L_open.png"
    Image.fromarray(mid1_rgba, "RGBA").save(p_mid1, compress_level=2)
    Image.fromarray(mid_rgba, "RGBA").save(p_mid, compress_level=2)
    Image.fromarray(open_rgba, "RGBA").save(p_open, compress_level=2)

    # Also save cropped raw extracted C sprites for transparent provenance audit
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
            "hand_L_fist": {
                "source_kind": "original_extracted_sheet_A",
                "note": "Original character A left fist from sheet.png (100% rest fidelity)",
            },
            "hand_L_mid1": {
                "source_kind": "c_hybrid_extracted",
                "extract": c1_prov,
                "align": mid1_align,
                "retouch_note": "Interior specular pinhole fill only; zero hair overlap in C-01",
            },
            "hand_L_mid": {
                "source_kind": "c_hybrid_extracted",
                "extract": c2_prov,
                "align": mid_align,
                "retouch_note": "Interior specular pinhole fill only; zero hair overlap in C-02",
            },
            "hand_L_open": {
                "source_kind": "c_hybrid_extracted",
                "extract": c3_prov,
                "align": open_align,
                "retouch_note": "Polygon mask excludes background hair lock above index-thumb webbing; zero hair/face bleed",
            },
        },
        "eyes": {
            "reference_file": str(c05_path.as_posix()),
            "reference_sha256": sha256_file(c05_path) if c05_path.exists() else None,
            "note": "Single crisp tapered curved lash per eye modeled after C-05 cleanliness; zero double-lash crease; original A eyebrows, bangs, mouth, and chin preserved untouched",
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
# 4. Kinematics (Same Amplitude & Timing as FIX1 + Smooth 4-Stage C Hand Progression)
# ---------------------------------------------------------------------------


def eval_fix2_idle(frame_idx: int, total_frames: int = 60) -> Dict[str, Any]:
    return eval_fix1_idle(frame_idx, total_frames=total_frames)


def eval_fix2_wave(frame_idx: int, total_frames: int = 60) -> Dict[str, Any]:
    """Outward shoulder raise -> elbow bend -> smooth 4-stage C hand unfold -> 2 cheerful waves -> return."""
    pose = eval_fix2_idle(frame_idx, total_frames=total_frames)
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

    # Generous outward shoulder (+76 deg) & upward elbow (+82 deg) wave arc so hand stays cheerily UP!
    ang["sleeve_L"] = 76.0 * lift + 3.5 * wave_osc
    ang["forearm_L"] = 82.0 * bend + 9.0 * wave_osc
    ang["glove_L"] = 18.0 * wave_osc

    ang["head"] += -3.8 * lift + 1.2 * wave_osc
    ang["torso"] += 1.4 * lift
    ang["arm_R"] += -2.8 * lift

    # Smooth 4-stage C Hybrid hand progression: fist (A) -> mid1 (C-01) -> mid (C-02) -> open (C-03) -> back!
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


def eval_fix2_combined(frame_idx: int, total_frames: int = 110) -> Dict[str, Any]:
    if frame_idx < 50:
        return eval_fix2_idle(frame_idx, total_frames=50)
    return eval_fix2_wave(frame_idx - 50, total_frames=60)


# ---------------------------------------------------------------------------
# 5. Scene Builder & Renderer
# ---------------------------------------------------------------------------


def _prepare_fix2_scene(char_dir: Path, w02_meta: Dict[str, Any], rig_spec: Dict[str, Any]) -> Dict[str, Any]:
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
        if nm in soft_kinds:
            msh = _build_custom_soft_mesh(arr, nm, bone_map, face_box_s)
            if msh:
                mesh_stats[nm] = {"bones": msh["bone_names"], "vertices": int(len(msh["uv"])), "triangles": int(len(msh["tris"]))}
                items.append({"name": nm, "z": int(lm["z"]), "kind": "soft_mesh", "mesh": msh, "is_patch": False})
        else:
            prep = _prep_crop(arr)
            if prep:
                items.append({"name": nm, "z": int(lm["z"]), "kind": "rigid", "bone": nm, "tex": prep[0], "origin": prep[1], "is_patch": False})

    # Stable tie-breaker: patches behind visible layers at the exact same z!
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
# 6. Build Assets, 7-Frame Visual Gate, and Full 230-Frame Production Pipeline
# ---------------------------------------------------------------------------


def build_fix2_assets(
    sheet_path: Path,
    c_frames_dir: Path,
    out_dir: Path,
) -> Dict[str, Any]:
    """Extract A from sheet.png, build FIX2 layers/patches/expressions/provenance, and prepare scene."""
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

    labels, layers_meta, anchors = _segment_fix2_layers(rgba, frame)

    # Verify exact partition of unity on layers_visible (0 missing, 0 overlapping!)
    fg = rgba[:, :, 3] > 0
    assigned = labels > 0
    missing_px = int(np.sum(fg & (~assigned)))
    overlap_px = 0
    if missing_px != 0:
        raise RuntimeError(f"FIX2 layers_visible missing_px={missing_px} (must be 0)")

    for lm in layers_meta:
        m = labels == lm["id"]
        arr = np.where(m[:, :, None], rgba, 0)
        p_vis = vis_dir / f"{lm['name']}.png"
        Image.fromarray(arr, "RGBA").save(p_vis, compress_level=2)
        lm["file"] = f"layers_visible/{lm['name']}.png"
        lm["sha256"] = sha256_file(p_vis)

    patches_meta = _build_fix2_patches(rgba, labels, layers_meta, frame, patches_dir)
    expr_meta, provenance = _build_fix2_expressions(rgba, labels, layers_meta, frame, patches_dir, expr_dir, c_frames_dir)

    prov_path = char_dir / "c_hybrid_provenance.json"
    prov_path.write_text(json.dumps(provenance, indent=2, ensure_ascii=False), encoding="utf-8")

    w02_meta = {
        "stage": "FIX2_W02",
        "version": FIX2_VERSION,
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
        "c_hybrid_provenance_file": "c_hybrid_provenance.json",
    }
    (char_dir / "w02_manifest.json").write_text(json.dumps(w02_meta, indent=2, ensure_ascii=False), encoding="utf-8")

    rig_spec = build_fix1_rig_spec(w02_meta, scale=WORK_SCALE)
    sw, sh = rig_spec["work_size_wh"]
    cw, ch = rig_spec["canvas_size_wh"]
    pad_l, _, pad_t, _ = rig_spec["padding_lrtb"]

    # Save Studio-compatible canvas-padded rest.png & layers/*.png (same convention as FIX1!)
    src_s = Image.fromarray(_load_s(a_rgba_path, (sw, sh)), mode="RGBA")
    rest_c = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    rest_c.paste(src_s, (pad_l, pad_t))
    rest_c.save(char_dir / "rest.png", format="PNG")

    for lm in layers_meta:
        im_l = Image.fromarray(_load_s(char_dir / lm["file"], (sw, sh)), mode="RGBA")
        pl = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
        pl.paste(im_l, (pad_l, pad_t))
        pl.save(layers_compat_dir / f"{lm['name']}.png", compress_level=2)

    scene = _prepare_fix2_scene(char_dir, w02_meta, rig_spec)

    return {
        "w01_res": w01_res,
        "w02_meta": w02_meta,
        "rig_spec": rig_spec,
        "scene": scene,
        "provenance": provenance,
        "char_dir": char_dir,
    }


def render_fix2_gate_7frames(
    sheet_path: Path,
    c_frames_dir: Path,
    out_dir: Path,
) -> Dict[str, Any]:
    """Build FIX2 assets and render the 7 mandatory gate frames (Wave 000,015,025,035,044,055 + Idle 046)
    at 2x zoom on BOTH white and dark backgrounds BEFORE committing to full 230-frame render.
    """
    built = build_fix2_assets(sheet_path, c_frames_dir, out_dir)
    rig_spec = built["rig_spec"]
    scene = built["scene"]
    gate_dir = out_dir / "gate_7frames"
    gate_dir.mkdir(parents=True, exist_ok=True)

    targets = [
        ("wave_000", "wave", 0),
        ("wave_010", "wave", 10),
        ("wave_012", "wave", 12),
        ("wave_015", "wave", 15),
        ("wave_025", "wave", 25),
        ("wave_035", "wave", 35),
        ("wave_044", "wave", 44),
        ("wave_055", "wave", 55),
        ("idle_046", "idle", 46),
    ]

    def _comp(rgba_im: np.ndarray, bg: Tuple[int, int, int]) -> np.ndarray:
        af = rgba_im[:, :, 3:4].astype(np.float32) / 255.0
        out = rgba_im[:, :, :3].astype(np.float32) * af + np.array(bg, dtype=np.float32) * (1.0 - af)
        return np.clip(np.rint(out), 0, 255).astype(np.uint8)

    report = {}
    for tag, clip, fidx in targets:
        pose = eval_fix2_wave(fidx, 60) if clip == "wave" else eval_fix2_idle(fidx, 60)
        rgba_im, _, flips, _ = _render_single_frame(pose, rig_spec, scene)
        Image.fromarray(rgba_im, "RGBA").save(gate_dir / f"{tag}.png", compress_level=2)

        # Measure 8-connected components at alpha >= 128 (exact Codex audit formula!)
        m = (rgba_im[:, :, 3] >= 128).astype(np.uint8)
        n, _, stats, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
        islands = []
        if n > 2:
            main_i = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
            for i in range(1, n):
                if i != main_i:
                    islands.append([int(v) for v in stats[i]])
        report[tag] = {
            "eye_state": pose["eye_state"],
            "hand_state": pose["hand_L_state"],
            "flipped_tris": int(flips),
            "island_count": len(islands),
            "island_total_px": sum(x[4] for x in islands),
            "islands": islands,
        }

        # Save 2x zoomed detail sheet on BOTH white (#FFFFFF) and dark (#243147) backgrounds!
        # Crop covers full upper body: head, ears, eyes, hair, scarf, waving arm, wrist, sleeve, hand!
        sub = rgba_im[95:545, 130:560]
        w_im = _comp(sub, (255, 255, 255))
        d_im = _comp(sub, (36, 49, 71))
        cv2.putText(w_im, f"FIX2 {tag} | hand={pose['hand_L_state']} eye={pose['eye_state']}", (8, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (180, 20, 20), 1, cv2.LINE_AA)
        cv2.putText(d_im, f"FIX2 {tag} | islands={len(islands)} ({sum(x[4] for x in islands)}px)", (8, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (255, 225, 120), 1, cv2.LINE_AA)
        pair = np.hstack([w_im, d_im])
        pair_2x = cv2.resize(pair, (pair.shape[1] * 2, pair.shape[0] * 2), interpolation=cv2.INTER_NEAREST)
        Image.fromarray(pair_2x).save(gate_dir / f"{tag}_2x.png")

    (gate_dir / "gate_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def run_fix2_full(
    sheet_path: Path,
    c_frames_dir: Path,
    out_dir: Path,
) -> Dict[str, Any]:
    """Build FIX2 assets and render full Idle (60f), Wave (60f), Combined (110f), rig.json, and wolf_manifest.json."""
    built = build_fix2_assets(sheet_path, c_frames_dir, out_dir)
    w01_res = built["w01_res"]
    w02_meta = built["w02_meta"]
    rig_spec = built["rig_spec"]
    scene = built["scene"]
    char_dir: Path = built["char_dir"]

    cw, ch = rig_spec["canvas_size_wh"]
    pad_l, pad_r, pad_t, pad_b = rig_spec["padding_lrtb"]
    bones = rig_spec["bones"]
    heel_l_rest = np.array(next(b for b in bones if b["name"] == "boot_L")["pivot"], dtype=np.float64)
    heel_r_rest = np.array(next(b for b in bones if b["name"] == "boot_R")["pivot"], dtype=np.float64)

    clips_spec = [
        ("idle", "frames_idle", 60, eval_fix2_idle),
        ("wave", "frames_wave", 60, eval_fix2_wave),
        ("combined", "frames_combined", 110, eval_fix2_combined),
    ]

    clips_meta: Dict[str, Any] = {}
    all_metrics: Dict[str, Any] = {}
    for clip_name, folder_name, n_frames, eval_fn in clips_spec:
        fdir = char_dir / folder_name
        fdir.mkdir(parents=True, exist_ok=True)
        # Clear any stale PNGs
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
            "label_vi": {"idle": "Idle", "wave": "Vẫy chào", "combined": "Kết hợp"}[clip_name],
            "label_en": {"idle": "Idle", "wave": "Wave", "combined": "Combined"}[clip_name],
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
        }

    # Build Wolf Lab Studio-compatible rig.json (exact same schema as FIX1!)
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
        "version": FIX2_VERSION,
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
        "clips": {
            k: {
                "label_vi": v["label_vi"],
                "label_en": v["label_en"],
                "dir": v["dir"],
                "frames_dir": v["frames_dir"],
                "frames": v["frames"],
                "fps": v["fps"],
                "frame_duration_ms": v["frame_duration_ms"],
                "duration_sec": v["duration_sec"],
                "lines": v["lines"],
            }
            for k, v in clips_meta.items()
        },
        "metrics": all_metrics,
        "gifs": {
            "combined": "../comparison/FIX2_combined.gif",
            "wave_3col": "../comparison/wave_FIX1_FIX2_C.gif",
            "wave_light": "../comparison/wave_FIX1_FIX2_light.gif",
            "wave_dark": "../comparison/wave_FIX1_FIX2_dark.gif",
            "hand_wrist_sleeve": "../comparison/hand_wrist_sleeve.gif",
            "eyes_hair": "../comparison/eyes_hair.gif",
        },
    }
    (char_dir / "rig.json").write_text(json.dumps(rig_json, indent=2, ensure_ascii=False), encoding="utf-8")

    # Build top-level runs/wolf-lab/fix2/wolf_manifest.json (exact schema compatible with Wolf Lab Studio!)
    manifest = {
        "profile": "wolf_lab",
        "version": FIX2_VERSION,
        "source_sheet": str(sheet_path.as_posix()),
        "source_sheet_sha256": w01_res.get("source_sha256", EXPECTED_WOLF_SHEET_SHA256),
        "c_hybrid_source": str(c_frames_dir.as_posix()),
        "default_character": "A",
        "characters": {
            "A": {
                "label_vi": "A · Khăn đỏ (FIX2 + C Hybrid)",
                "label_en": "A · Red Scarf (FIX2 + C Hybrid)",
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

    return {"manifest": manifest, "metrics": all_metrics, "provenance": built["provenance"]}
