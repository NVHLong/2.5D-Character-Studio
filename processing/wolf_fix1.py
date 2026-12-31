"""WOLF-01 FIX1 · Structurally unified character A rig, outline-preserving occlusion patches,
z-safe outward waving arm, natural fingerless glove sprites, and zero-crack premul renderer.

Fixes every root cause identified in F1:
1. Eliminates head/hair/face/chin/mouth/right-hand/knee fragmentation by keeping continuous
   anatomical units together (16 clean visible layers instead of 36 fragmented shards) and
   using smooth soft LBS meshes where gentle secondary sway is needed (lower hair tips,
   legs bridging hips->planted boots, scarf tail, 3-bone tail).
2. Fixes arm_L vs hair z-order permanently (NO abrupt z-swap): arm_L (`sleeve_L`, `forearm_L`,
   `glove_L`) sits cleanly above `head_main` in z-order, lifts OUTWARD past the head silhouette
   before bending at the elbow so shoulder -> elbow -> wrist -> open hand stays 100% continuous.
3. Reconstructs `tail_root` WITH matching dark ink top outline and clean white fur tucked behind
   hip/shorts/thigh (ZERO glove color bleed!), anchored to `hips` at root while mid/tip wag smoothly.
4. Adds bounded same-material rear seam margins (4-6 px tucked strictly behind overlapping foreground
   parts, never outside the outer silhouette) so identity-transform rendering through the motion
   pipeline achieves near-zero error vs scaled `A_rgba.png` with ZERO hairline alpha cracks.
5. Fixes GIF header layout so title and frame counter badge NEVER overlap.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw

from processing.wolf_w01 import EXPECTED_WOLF_SHEET_SHA256, _load_font, run_w01_extract, sha256_file
from processing.wolf_w02 import _bezier_samples, _compute_internal_frame, _draw_thick_antialiased_curve, _voronoi_fill_labels

cv2.setNumThreads(4)

FIX1_VERSION = "wolf_01_fix1_v1.0.0"
WORK_SCALE = 0.50
FPS = 20
FRAME_DURATION_MS = 50


def _rot_mat(pivot: Sequence[float], deg: float, tx: float = 0.0, ty: float = 0.0) -> np.ndarray:
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    px, py = float(pivot[0]), float(pivot[1])
    return np.array(
        [
            [c, -s, px - c * px + s * py + tx],
            [s, c, py - s * px - c * py + ty],
            [0.0, 0.0, 1.0],
        ],
        dtype=np.float64,
    )


def _smootherstep(x: float) -> float:
    t = max(0.0, min(1.0, x))
    return t * t * t * (t * (6.0 * t - 15.0) + 10.0)


def _tri_signed_areas(pts: np.ndarray, tris: np.ndarray) -> np.ndarray:
    a = pts[tris[:, 0]]
    b = pts[tris[:, 1]]
    c = pts[tris[:, 2]]
    u = b - a
    v = c - a
    return u[:, 0] * v[:, 1] - v[:, 0] * u[:, 1]


# ---------------------------------------------------------------------------
# 1. Clean 16-Layer Anatomical Segmentation (No Artificial Cuts!)
# ---------------------------------------------------------------------------


FIX1_LAYER_DEFS: List[Dict[str, Any]] = [
    # Back -> front in exact fixed z-order (ZERO abrupt z-swaps during animation!)
    {"name": "tail",          "z": 10, "parent": "hips",       "material": "fur",          "source_kind": "auto"},
    {"name": "leg_R",         "z": 22, "parent": "hips",       "material": "skin",         "source_kind": "refined_boundary"},
    {"name": "boot_R",        "z": 24, "parent": "root",       "material": "leather",      "source_kind": "auto"},
    {"name": "leg_L",         "z": 28, "parent": "hips",       "material": "skin",         "source_kind": "refined_boundary"},
    {"name": "boot_L",        "z": 30, "parent": "root",       "material": "leather",      "source_kind": "auto"},
    # Right arm sits cleanly IN FRONT OF leg_R (so right fist overlaps outer thigh cleanly, never covered by leg_R!)
    {"name": "arm_R",         "z": 32, "parent": "torso",      "material": "apparel_limb", "source_kind": "refined_boundary"},
    {"name": "torso_outfit",  "z": 36, "parent": "torso",      "material": "apparel_dark", "source_kind": "refined_boundary"},
    {"name": "scarf_tail",    "z": 40, "parent": "scarf_neck", "material": "cloth_soft",   "source_kind": "auto"},
    {"name": "ear_R",         "z": 48, "parent": "head",       "material": "fur",          "source_kind": "refined_boundary"},
    {"name": "ear_L",         "z": 50, "parent": "head",       "material": "fur",          "source_kind": "refined_boundary"},
    {"name": "head_main",     "z": 56, "parent": "head",       "material": "head_unified", "source_kind": "refined_boundary"},
    {"name": "eye_L",         "z": 60, "parent": "head",       "material": "eye",          "source_kind": "refined_boundary"},
    {"name": "eye_R",         "z": 62, "parent": "head",       "material": "eye",          "source_kind": "refined_boundary"},
    {"name": "scarf_neck",    "z": 68, "parent": "torso",      "material": "cloth_soft",   "source_kind": "auto"},
    # Waving left arm sits cleanly above head_main & scarf_neck so shoulder->elbow->wrist->hand NEVER gets sliced by hair!
    {"name": "sleeve_L",      "z": 74, "parent": "torso",      "material": "cloth_soft",   "source_kind": "refined_boundary"},
    {"name": "forearm_L",     "z": 76, "parent": "sleeve_L",   "material": "skin",         "source_kind": "auto"},
    {"name": "glove_L",       "z": 78, "parent": "forearm_L",  "material": "leather",      "source_kind": "refined_boundary"},
]


def _segment_fix1_layers(rgba: np.ndarray, frame: Dict[str, Any]) -> Tuple[np.ndarray, List[Dict[str, Any]], Dict[str, Any]]:
    """Extract 17 cohesive, zero-fragmentation visible layers for Character A.

    Key structural improvements over v1:
    - `head_main` keeps face, cheeks, chin, mouth, brows, bangs, side hair, and back hair UNIFIED
      (ZERO vertical hair cuts, ZERO chin cracks, ZERO mouth cracks).
    - `arm_R` keeps right sleeve, forearm, glove, and fist fingers UNIFIED (ZERO fist cracks).
    - `leg_L` & `leg_R` keep thigh+strap+shin UNIFIED (ZERO knee horizontal cuts).
    - `torso_outfit` keeps jacket flaps, inner shirt, belt, pouch, and shorts UNIFIED (ZERO waist cracks).
    - `tail`, `scarf_tail`, `scarf_neck`, `ear_L`, `ear_R`, `eye_L`, `eye_R`, `sleeve_L`, `forearm_L`,
      `glove_L`, `boot_L`, `boot_R` remain cleanly independent for expressive animation!
    """
    h, w = rgba.shape[:2]
    fg = rgba[:, :, 3] > 0
    a = rgba[:, :, 3] >= 128
    rgb = rgba[:, :, :3]
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    lum = rgb[:, :, 0] * 0.299 + rgb[:, :, 1] * 0.587 + rgb[:, :, 2] * 0.114
    yy, xx = np.indices((h, w))

    eye_l = frame["eye_l"]
    eye_r = frame["eye_r"]
    eye_mid = frame["eye_mid"]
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
    red_m = frame["red_mask"]
    face_skin = frame["face_mask"]

    id_of = {d["name"]: i + 1 for i, d in enumerate(FIX1_LAYER_DEFS)}
    seeds = np.zeros((h, w), dtype=np.int32)

    # 1. HEAD_MAIN (unified face + hair) + EARS + EYES
    seeds[face_skin] = id_of["head_main"]

    # Detect exact eye sockets (iris + sclera + lashes) for sprite swap; keep bangs over eyes crisp!
    eye_masks: Dict[str, np.ndarray] = {}
    for side, ebox in (("L", frame["eye_l_box"]), ("R", frame["eye_r_box"])):
        ix, iy, iw, ih = ebox
        pad_l = int(round(iw * 0.48)) if side == "L" else int(round(iw * 0.34))
        pad_r = int(round(iw * 0.34)) if side == "L" else int(round(iw * 0.56))
        pad_t = int(round(ih * 0.24))
        pad_b = int(round(ih * 0.16))
        ex0, ex1 = max(0, ix - pad_l), min(w, ix + iw + pad_r)
        ey0, ey1 = max(0, iy - pad_t), min(h, iy + ih + pad_b)
        roi = np.zeros((h, w), dtype=bool)
        roi[ey0:ey1, ex0:ex1] = True

        iris_m = roi & a & (
            ((hsv[:, :, 0] >= 8) & (hsv[:, :, 0] <= 36) & (hsv[:, :, 1] >= 75) & (hsv[:, :, 2] >= 65))
            | ((xx >= ix + 4) & (xx <= ix + iw - 4) & (yy >= iy + 6) & (yy <= iy + ih - 6) & (lum < 145))
        )
        sclera_cand = roi & a & (hsv[:, :, 1] < 34) & (hsv[:, :, 2] > 200) & (yy >= iy) & (yy <= iy + ih + 2)
        iris_dil = cv2.dilate(iris_m.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (33, 19))) > 0
        ns_c, ls_c, ss_c, _ = cv2.connectedComponentsWithStats(sclera_cand.astype(np.uint8), connectivity=8)
        sclera_m = np.zeros((h, w), dtype=bool)
        for sci in range(1, ns_c):
            cm = ls_c == sci
            if np.any(cm & iris_dil) and int(ss_c[sci, cv2.CC_STAT_TOP]) >= iy - 2:
                sclera_m |= cm

        eye_int = cv2.morphologyEx((iris_m | sclera_m).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8)) > 0
        eye_rim = cv2.dilate(eye_int.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (23, 27))) > 0
        lash_m = roi & a & eye_rim & (~eye_int) & (lum < 125) & (~face_skin)
        em = eye_int | lash_m
        eye_masks[side] = em
        seeds[em] = id_of[f"eye_{side}"]

    # All white/silver hair in head zone (strictly above scarf/shirt)
    white_hair_color = a & (hsv[:, :, 1] < 48) & (lum >= 120)
    head_y_lim = int(chin_y + torso_h * 0.14)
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

    # Rest of hair -> head_main (unified!) + grab dark outlines hugging hair tips BEFORE body pass!
    rem_hair = hair_all & (seeds == 0)
    seeds[rem_hair] = id_of["head_main"]
    # Grab mouth, brows, cheek/chin outline, and hair outlines into head_main cleanly
    hm_now = (seeds == id_of["head_main"]) | (seeds == id_of["eye_L"]) | (seeds == id_of["eye_R"])
    hm_dil = cv2.dilate(hm_now.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))) > 0
    seeds[hm_dil & (seeds == 0) & a & (lum < 135) & (~red_m) & (yy <= head_y_lim)] = id_of["head_main"]
    for ename in ("ear_L", "ear_R"):
        em = seeds == id_of[ename]
        ed = cv2.dilate(em.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11))) > 0
        seeds[ed & (seeds == 0) & a & (lum < 135)] = id_of[ename]

    # 2. SCARF (scarf_neck + scarf_tail)
    nr, lr, sr, cr = cv2.connectedComponentsWithStats(red_m.astype(np.uint8), connectivity=8)
    scarf_split_x = float(fx) + eye_span * 0.02
    for ri in range(1, nr):
        if int(sr[ri, cv2.CC_STAT_AREA]) < 40:
            continue
        rm = lr == ri
        seeds[rm] = id_of["scarf_tail"] if float(cr[ri, 0]) < scarf_split_x else id_of["scarf_neck"]

    # 3. BODY ISLANDS (torso_outfit, sleeve_L, forearm_L, glove_L, arm_R, leg_L, leg_R, boot_L, boot_R, tail)
    body_islands = a & (rgb.max(axis=2) >= 40) & (seeds == 0) & (yy >= chin_y - 8)
    nb_i, lb_i, sb_i, cb_i = cv2.connectedComponentsWithStats(body_islands.astype(np.uint8), connectivity=4)

    # Locate white inner shirt & left/right forearms first to anchor body geometry dynamically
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
    arm_r_left_x = float(forearm_r_box[0]) if forearm_r_box else (shirt_r_x + 6.0)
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

        # Boots
        if cy_i >= boot_l_top - 6 and cx_i < mid_x:
            seeds[m] = id_of["boot_L"]
            continue
        if cy_i >= boot_r_top - 6 and cx_i >= mid_x:
            seeds[m] = id_of["boot_R"]
            continue

        # White tail body
        if is_white_neutral and cx_i < arm_l_right_x and cy_i > waist_y + torso_h * 0.08:
            seeds[m] = id_of["tail"]
            continue

        # Left waving arm (sleeve_L & glove_L)
        if forearm_l_box is not None:
            flx0, fly0, flx1, fly1 = forearm_l_box
            if cy_i >= fly0 + 18 and cy_i <= fly1 + torso_h * 0.16 and cx_i <= flx1 + 16 and cx_i < shirt_l_x - 10:
                if not (is_brown_leather and cx_i >= flx1):
                    seeds[m] = id_of["glove_L"]
                    continue
            if cy_i <= fly0 + 18 and cx_i <= shirt_l_x + 24 and cx_i < face_cx - eye_span * 0.62:
                seeds[m] = id_of["sleeve_L"]
                continue

        # Unified right arm (`arm_R`: sleeve_R + forearm_R + glove_R + fist!)
        if forearm_r_box is not None:
            frx0, fry0, frx1, fry1 = forearm_r_box
            if cy_i <= fry1 + torso_h * 0.19 and cx_i >= frx0 - 12:
                if not (is_skin and area > 3500):
                    # Don't grab jacket right-flap orange strip inside torso
                    if not (cy_i < fry0 - 20 and cx_i < frx0 - 4):
                        seeds[m] = id_of["arm_R"]
                        continue

        # Upper torso / jacket / belt / pouch / shorts -> unified torso_outfit
        if cy_i < waist_y + torso_h * 0.145:
            if cy_i < waist_y - 26 and cx_i < shirt_l_x - 16 and not (is_orange and cx_i >= shirt_l_x + 10):
                seeds[m] = id_of["sleeve_L"]
            else:
                seeds[m] = id_of["torso_outfit"]
            continue

        # Legs (including thigh_strap_L cleanly unified on leg_L!)
        if is_skin and cy_i >= waist_y + torso_h * 0.04:
            if forearm_r_box is not None and area < 2500 and cx_i >= forearm_r_box[0] - 10 and cy_i <= forearm_r_box[3] + torso_h * 0.19:
                seeds[m] = id_of["arm_R"]
            elif forearm_l_box is not None and area < 2500 and cx_i <= forearm_l_box[2] + 20 and cy_i <= forearm_l_box[3] + torso_h * 0.16:
                seeds[m] = id_of["glove_L"]
            else:
                seeds[m] = id_of["leg_L"] if cx_i < mid_x else id_of["leg_R"]
            continue

        # Thigh strap on left leg
        if cy_i < waist_y + torso_h * 0.25 and cx_i < mid_x and cx_i >= heel_l[0] - eye_span * 0.15:
            seeds[m] = id_of["leg_L"]
            continue

        # Dark tail tip on far left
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

    # Reclaim left fist fingertips + their bottom ink outline strictly to glove_L (keeps tail clean!)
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

    # Reclaim ALL right fist fingers + their outlines strictly to unified arm_R (ZERO right-glove cracks!)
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
        # Grab dark knuckle/finger outlines belonging strictly to the right fist
        ar_now = seeds == id_of["arm_R"]
        ar_dil = cv2.dilate(ar_now.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))) > 0
        seeds[ar_dil & hand_r_box & a & (lum < 120) & ((seeds == id_of["leg_R"]) | (seeds == 0))] = id_of["arm_R"]

    labels = _voronoi_fill_labels(seeds, fg)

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
    for idx, ldef in enumerate(FIX1_LAYER_DEFS, 1):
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
            # Exact shoulder joint center at upper-right of sleeve_L
            pivot = [round(x1 - 0.22 * (x1 - x0), 2), round(y0 + 0.24 * (y1 - y0), 2)]
            tip = [round(x0 + 0.35 * (x1 - x0), 2), round(y1 - 0.04 * (y1 - y0), 2)]
        elif nm == "forearm_L":
            # Exact elbow joint center at top center of forearm_L
            pivot = [round(cx_m + 0.08 * (x1 - x0), 2), round(y0 + 0.12 * (y1 - y0), 2)]
            tip = [round(cx_m - 0.06 * (x1 - x0), 2), round(y1 - 0.08 * (y1 - y0), 2)]
        elif nm == "glove_L":
            # Exact wrist joint center aligned directly to bottom of forearm_L!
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
# 2. Outline-Preserving Occlusion Patches + Rear Seam Margins (Zero Cracks!)
# ---------------------------------------------------------------------------


def _make_rear_margin(
    rgba: np.ndarray,
    rear_mask: np.ndarray,
    front_mask: np.ndarray,
    donor_mask: np.ndarray,
    radius_px: int = 10,
) -> np.ndarray:
    """Extend a rear layer by `radius_px` strictly UNDER an adjacent front layer (NEVER outside silhouette!).

    Uses full opacity right along the rear-front boundary (zero 1px bilinear alpha drop!) and
    feathers smoothly only at the deep inner tip tucked under the front layer.
    """
    h, w = rgba.shape[:2]
    out = np.zeros((h, w, 4), dtype=np.uint8)
    if not np.any(donor_mask) or not np.any(front_mask):
        return out
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * radius_px + 1, 2 * radius_px + 1))
    # Include a 2px anchor overlap into `rear_mask` so downscaling NEVER creates a seam gap between rear & margin!
    rear_edge = rear_mask & (cv2.dilate(front_mask.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0)
    target = ((cv2.dilate(rear_mask.astype(np.uint8), k) > 0) & front_mask) | rear_edge
    if not np.any(target):
        return out
    _, idx = cv2.distanceTransformWithLabels((~donor_mask).astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
    filled = rgba[donor_mask, :3][idx - 1].astype(np.float32)
    smooth = cv2.GaussianBlur(filled, (0, 0), sigmaX=2.0, sigmaY=2.0)
    # Distance from rear_mask: 0..radius-3 -> alpha=255, outer 3px deep under front -> smooth fade to 0
    dist_from_rear = cv2.distanceTransform((~rear_mask).astype(np.uint8), cv2.DIST_L2, 3)
    alpha = np.clip((radius_px - dist_from_rear) / 3.0, 0.0, 1.0) * 255.0
    out[target, :3] = np.clip(np.rint(smooth[target]), 0, 255).astype(np.uint8)
    out[target, 3] = np.clip(np.rint(alpha[target]), 0, 255).astype(np.uint8)
    return out


def _build_tail_root_complete_patch(
    rgba: np.ndarray,
    labels: np.ndarray,
    id_of: Dict[str, int],
) -> np.ndarray:
    """Reconstruct the occluded upper-root section of the wolf tail WITH a crisp dark ink contour!

    When `glove_L` lifts away from the hip during Wave, this patch completes the smooth curved upper
    fur contour from the visible tail body right into the hip/shorts/thigh behind `torso_outfit` & `leg_L`,
    strictly using clean white tail fur + authentic dark tail outline (ZERO black glove bleed!).
    """
    h, w = rgba.shape[:2]
    out = np.zeros((h, w, 4), dtype=np.uint8)
    tail_m = labels == id_of["tail"]
    ys_t, xs_t = np.where(tail_m)
    if len(xs_t) == 0:
        return out

    tx0, tx1 = int(xs_t.min()), int(xs_t.max())
    ty0, ty1 = int(ys_t.min()), int(ys_t.max())
    lum = rgba[:, :, 0] * 0.299 + rgba[:, :, 1] * 0.587 + rgba[:, :, 2] * 0.114
    a = rgba[:, :, 3] >= 128

    # Sample authentic white tail fur color + soft underside shadow + authentic dark ink outline color!
    white_fur = tail_m & a & (lum >= 210)
    shade_fur = tail_m & a & (lum >= 150) & (lum <= 195)
    dark_ink = tail_m & a & (lum < 45)
    col_fur = tuple(int(v) for v in np.median(rgba[white_fur, :3], axis=0)) if np.any(white_fur) else (244, 245, 248)
    col_shade = tuple(int(v) for v in np.median(rgba[shade_fur, :3], axis=0)) if np.any(shade_fur) else (196, 198, 210)
    col_ink = tuple(int(v) for v in np.median(rgba[dark_ink, :3], axis=0)) if np.any(dark_ink) else (32, 22, 26)

    # Locate the exact visible tail upper-edge anchor point just to the left of glove_L (`x_anchor`),
    # and connect it via a smooth convex fur arch into the hip/thigh behind `torso_outfit` (`x_hip`)!
    gl_m = labels == id_of["glove_L"]
    ys_g, xs_g = np.where(gl_m)
    gl_x0 = int(xs_g.min()) if len(xs_g) else (tx0 + int(0.55 * (tx1 - tx0)))
    gl_y1 = int(ys_g.max()) if len(xs_g) else (ty0 + 40)

    # Find top Y of tail just left of glove_L (where the authentic dark top outline ends cleanly!)
    probe_x = max(tx0 + 20, gl_x0 - 18)
    col_ys = np.where(tail_m[:, max(0, probe_x - 8):min(w, probe_x + 8)])[0]
    y_top_left = int(col_ys.min()) if len(col_ys) else ty0 + 20
    y_bot_right = int(np.percentile(ys_t[xs_t >= tx1 - 35], 88)) if np.any(xs_t >= tx1 - 35) else ty1

    # Hip tuck anchor point inside left leg / shorts behind `leg_L` (`z=28 > tail z=10`)
    leg_l_m = labels == id_of["leg_L"]
    ys_l, xs_l = np.where(leg_l_m)
    x_tuck = min(w - 10, int(np.percentile(xs_l, 55))) if len(xs_l) else (tx1 + 55)
    y_tuck_top = max(0, y_top_left - 42)
    y_tuck_bot = min(h - 10, y_bot_right - 12)

    # Build smooth 4x supersampled filled white-fur arch + crisp dark upper contour!
    ss = 2
    bx0, by0 = max(0, probe_x - 36), max(0, y_tuck_top - 24)
    bx1, by1 = min(w, x_tuck + 30), min(h, y_bot_right + 30)
    bw, bh = bx1 - bx0, by1 - by0
    hi = np.zeros((bh * ss, bw * ss, 4), dtype=np.uint8)

    def P(x: float, y: float) -> Tuple[int, int]:
        return int(round((x - bx0) * ss)), int(round((y - by0) * ss))

    # Smooth cubic Bezier for upper contour from visible tail edge smoothly up-right into hip!
    p0 = np.array([float(probe_x - 14), float(y_top_left + 12)], dtype=np.float32)
    p1 = np.array([float(probe_x + 0.35 * (x_tuck - probe_x)), float(y_top_left - 24)], dtype=np.float32)
    p2 = np.array([float(probe_x + 0.72 * (x_tuck - probe_x)), float(y_tuck_top - 6)], dtype=np.float32)
    p3 = np.array([float(x_tuck + 10), float(y_tuck_top + 10)], dtype=np.float32)
    top_curve = _bezier_samples(p0, p1, p2, p3, n=36)

    # Lower contour merges softly inside the already-visible white tail body
    q0 = np.array([float(x_tuck + 10), float(y_tuck_bot)], dtype=np.float32)
    q1 = np.array([float(tx1), float(y_bot_right - 22)], dtype=np.float32)
    q2 = np.array([float(probe_x + 30), float(y_top_left + 76)], dtype=np.float32)
    q3 = np.array([float(probe_x - 14), float(y_top_left + 44)], dtype=np.float32)
    bot_curve = _bezier_samples(q0, q1, q2, q3, n=24)

    poly = np.array([P(x, y) for x, y in (top_curve + bot_curve)], dtype=np.int32)
    cv2.fillPoly(hi, [poly], (*col_fur, 255), lineType=cv2.LINE_AA)

    # Soft cool underside shading along bottom of reconstructed tail root for volume
    shade_poly = np.array([
        P(x, y + 36) for x, y in top_curve[8:]
    ] + [P(x, y) for x, y in bot_curve], dtype=np.int32)
    if len(shade_poly) >= 3:
        cv2.fillPoly(hi, [shade_poly], (*col_shade, 140), lineType=cv2.LINE_AA)

    # Crisp dark ink top outline matching the exact ~6 px stroke thickness at 2K resolution!
    top_px = np.array([P(x, y) for x, y in top_curve], dtype=np.int32)
    cv2.polylines(hi, [top_px], False, (*col_ink, 255), thickness=int(round(6.2 * ss)), lineType=cv2.LINE_AA)

    # Premul downsample cleanly
    hi_f = hi.astype(np.float32)
    hi_f[:, :, :3] *= hi_f[:, :, 3:4] / 255.0
    lo_f = cv2.resize(hi_f, (bw, bh), interpolation=cv2.INTER_AREA)
    lo_a = np.clip(lo_f[:, :, 3:4], 0.0, 255.0)
    lo_rgb = np.where(lo_a > 1e-3, lo_f[:, :, :3] / np.maximum(lo_a / 255.0, 1e-4), 0.0)
    out[by0:by1, bx0:bx1] = np.dstack([np.clip(np.rint(lo_rgb), 0, 255), np.clip(np.rint(lo_a), 0, 255)]).astype(np.uint8)
    return out


def _build_fix1_patches(
    rgba: np.ndarray,
    labels: np.ndarray,
    layers_meta: List[Dict[str, Any]],
    frame: Dict[str, Any],
    patches_dir: Path,
) -> List[Dict[str, Any]]:
    """Build all bounded occlusion patches & rear seam margins (zero cracks, zero outline loss!)."""
    patches_dir.mkdir(parents=True, exist_ok=True)
    h, w = rgba.shape[:2]
    id_of = {m["name"]: m["id"] for m in layers_meta}
    lum = rgba[:, :, 0] * 0.299 + rgba[:, :, 1] * 0.587 + rgba[:, :, 2] * 0.114
    a = rgba[:, :, 3] >= 128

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
    face_skin_clean = frame["face_mask"] & (lum > 222) & (rgba[:, :, 0] > 235) & a
    eye_u = (labels == id_of["eye_L"]) | (labels == id_of["eye_R"])
    eye_target = cv2.dilate(eye_u.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))) > 0
    face_hull = cv2.morphologyEx((frame["face_mask"] | eye_u).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((25, 25), np.uint8)) > 0
    eye_target &= face_hull
    clean_skin_rgb = np.median(rgba[face_skin_clean, :3], axis=0).astype(np.float32) if np.any(face_skin_clean) else np.array([253.0, 234.0, 214.0])
    p_eyes = np.zeros((h, w, 4), dtype=np.uint8)
    dt_e = cv2.distanceTransform(eye_target.astype(np.uint8), cv2.DIST_L2, 3)
    p_eyes[eye_target, :3] = np.clip(np.rint(clean_skin_rgb), 0, 255).astype(np.uint8)
    p_eyes[eye_target, 3] = np.clip(np.rint(np.clip(dt_e[eye_target] / 2.2, 0.0, 1.0) * 255.0), 0, 255).astype(np.uint8)
    p_eyes[eye_u, 3] = 255
    _save("face_under_eyes", p_eyes, bone="head", z=58, reason="Spotless face skin behind eyes for blink replacement")

    # 2. Bangs tips overlapping upper eye sockets (`bangs_over_eyes`, z=64 strictly ABOVE eyes 60/62, SAME `head` bone!)
    # Ensures bangs stay razor-sharp over eyelids during half/closed blink without splitting head_main!
    eye_top_zone = cv2.dilate(eye_u.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (23, 27))) > 0
    bangs_over = (labels == id_of["head_main"]) & (~frame["face_mask"]) & eye_top_zone
    p_bangs = np.where(bangs_over[:, :, None], rgba, 0)
    _save("bangs_over_eyes", p_bangs, bone="head", z=64, reason="Crisp bangs tips layered over blink sprites (same head transform)", kind="original_overlay")

    # 3. Crown hair + dark contour behind ear roots (`head_behind_ears`, z=46 behind ear_R 48 & ear_L 50)
    hm_m = labels == id_of["head_main"]
    ear_u = (labels == id_of["ear_L"]) | (labels == id_of["ear_R"])
    hair_clean = hm_m & (~frame["face_mask"]) & (lum > 180) & a
    p_ears_bg = _make_rear_margin(rgba, hm_m, ear_u, hair_clean, radius_px=26)
    _save("head_behind_ears", p_ears_bg, bone="head", z=46, reason="Bounded crown hair fill behind ear roots (prevents gap on ear twitch)")

    # Also extend ear bases 10 px downward strictly BEHIND head_main (`ear_L/R_root_margin`) so ear base NEVER shows a hairline seam!
    for ename, z_e in (("ear_L", 49), ("ear_R", 47)):
        em = labels == id_of[ename]
        edon = em & (lum > 165) & a
        p_em = _make_rear_margin(rgba, em, hm_m, edon, radius_px=12)
        _save(f"{ename}_root_margin", p_em, bone=ename, z=z_e, reason=f"Bounded {ename} root margin tucked behind crown hair")

    # 4. Complete outline-preserving wolf tail root (`tail_root_complete`, z=11 seamlessly overlapping old chopped top edge!)
    p_tail = _build_tail_root_complete_patch(rgba, labels, id_of)
    _save("tail_root_complete", p_tail, bone="tail_root", z=11, reason="Complete white-fur & dark-outline tail root occluded by glove_L at rest")
    # Clean any tiny stray 1-2px dust flecks left just above tail contour in visible tail mask?
    # Note: NEVER alter layers_visible (keep 0 missing/0 overlap exact!); instead thicken tail_root_complete outline 1px cleanly.

    # 5. Torso/jacket/pouch/thigh rear margins occluded behind left arm (`sleeve_L`, `forearm_L`, `glove_L`)
    # Strictly bounded to the real overlap contact zones (NEVER bleeds into waist empty pocket!)
    to_m = labels == id_of["torso_outfit"]
    sl_m = labels == id_of["sleeve_L"]
    fl_m = labels == id_of["forearm_L"]
    gl_m = labels == id_of["glove_L"]
    sn_m = labels == id_of["scarf_neck"]
    st_m = labels == id_of["scarf_tail"]
    ar_m = labels == id_of["arm_R"]
    ll_m = labels == id_of["leg_L"]
    lr_m = labels == id_of["leg_R"]
    bl_m = labels == id_of["boot_L"]
    br_m = labels == id_of["boot_R"]

    # Jacket shoulder side behind upper sleeve_L (strictly inside upper sleeve_L touching torso_outfit!)
    jacket_don = to_m & (lum >= 35) & (lum <= 95) & a
    p_torso_arm = _make_rear_margin(rgba, to_m, sl_m, jacket_don, radius_px=18)
    _save("torso_behind_sleeve_L", p_torso_arm, bone="torso", z=35, reason="Bounded jacket shoulder side behind upper sleeve_L")

    # Inner collar & neck behind scarf_neck
    shirt_don = to_m & (lum > 185) & a
    p_torso_scarf = _make_rear_margin(rgba, to_m, sn_m, shirt_don, radius_px=20)
    _save("torso_behind_scarf", p_torso_scarf, bone="torso", z=35, reason="Bounded collar extension behind scarf_neck")

    # Scarf tail root margin tucked behind scarf_neck & sleeve_L
    red_don = (st_m | sn_m) & (rgba[:, :, 0] > 110) & a
    p_st_root = _make_rear_margin(rgba, st_m, sn_m | sl_m, red_don, radius_px=16)
    _save("scarf_tail_root", p_st_root, bone="scarf_tail_root", z=39, reason="Bounded red scarf tail root tucked behind scarf_neck & shoulder")

    # Head/chin lower margin tucked behind scarf_neck (prevents chin/neck seam during head tilt!)
    p_head_scarf = _make_rear_margin(rgba, hm_m, sn_m, frame["face_mask"] & (lum > 180) & a, radius_px=14)
    _save("chin_behind_scarf", p_head_scarf, bone="head", z=55, reason="Bounded lower chin/neck margin tucked behind scarf_neck")

    # Rounded dark shoulder cap on top of sleeve_L so raising the arm +70..+85 deg keeps shoulder round & sealed!
    sl_ys, sl_xs = np.where(sl_m)
    sl_don = sl_m & (lum >= 34) & (lum <= 85) & a
    p_sh_cap = _make_rear_margin(rgba, sl_m, to_m | sn_m | hm_m, sl_don, radius_px=16)
    _save("shoulder_L_cap", p_sh_cap, bone="sleeve_L", z=73, reason="Rounded sleeve shoulder cap keeping shoulder sealed when waving")

    # Elbow & wrist skin cushions tucked inside sleeve_L cuff & glove_L cuff (connects elbow & wrist seamlessly!)
    fl_don = fl_m & (lum > 175) & a
    p_elbow = _make_rear_margin(rgba, fl_m, sl_m, fl_don, radius_px=22)
    _save("elbow_L_cap", p_elbow, bone="forearm_L", z=75, reason="Rounded elbow skin cap tucked inside sleeve_L cuff")
    p_wrist = _make_rear_margin(rgba, fl_m, gl_m, fl_don, radius_px=22)
    _save("wrist_L_cap", p_wrist, bone="forearm_L", z=75, reason="Rounded wrist skin cap tucked inside glove_L cuff")

    # Rear margins at leg-to-shorts, leg-to-boot, and arm_R-to-torso junctions (eliminates ALL 1px rest/motion seams!)
    leg_l_don = ll_m & (lum > 170) & a
    leg_r_don = lr_m & (lum > 170) & a
    p_leg_l_ends = _make_rear_margin(rgba, ll_m, to_m | bl_m | gl_m, leg_l_don, radius_px=12)
    _save("leg_L_joint_margins", p_leg_l_ends, bone="leg_L_top", z=27, reason="Bounded hip/ankle margins for leg_L tucked under shorts & boot_L")
    p_leg_r_ends = _make_rear_margin(rgba, lr_m, to_m | br_m | ar_m, leg_r_don, radius_px=12)
    _save("leg_R_joint_margins", p_leg_r_ends, bone="leg_R_top", z=21, reason="Bounded hip/ankle/fist margins for leg_R strictly BEHIND arm_R, shorts & boot_R")
    p_arm_r_sh = _make_rear_margin(rgba, ar_m, to_m | sn_m | hm_m, ar_m & (lum >= 30) & (lum <= 90) & a, radius_px=14)
    _save("arm_R_shoulder_margin", p_arm_r_sh, bone="arm_R", z=31, reason="Bounded right-shoulder margin tucked behind torso_outfit")

    # Small rear margin on scarf_neck strictly behind sleeve_L shoulder & torso_outfit behind leg_L/R boots
    p_sn_arm = _make_rear_margin(rgba, sn_m, sl_m, red_don, radius_px=12)
    _save("scarf_behind_sleeve_L", p_sn_arm, bone="scarf_neck", z=67, reason="Bounded red scarf edge tucked behind upper sleeve_L")

    return patches_manifest


# ---------------------------------------------------------------------------
# 3. Refined Blink & Natural Anatomical Open/Mid Waving Hand (4x SSAA)
# ---------------------------------------------------------------------------


def _build_fix1_expressions(
    rgba: np.ndarray,
    labels: np.ndarray,
    layers_meta: List[Dict[str, Any]],
    frame: Dict[str, Any],
    patches_dir: Path,
    expr_dir: Path,
) -> Dict[str, Any]:
    """Build open/half/closed eyes + natural anatomically-proportioned fingerless waving hand (fist/mid/open)."""
    expr_dir.mkdir(parents=True, exist_ok=True)
    h, w = rgba.shape[:2]
    id_of = {m["name"]: m["id"] for m in layers_meta}
    under_eyes = np.asarray(Image.open(patches_dir / "face_under_eyes.png"))
    yy, xx = np.indices((h, w))

    # 1. Eyes (open / half / closed)
    lum = rgba[:, :, 0] * 0.299 + rgba[:, :, 1] * 0.587 + rgba[:, :, 2] * 0.114
    eye_u = (labels == id_of["eye_L"]) | (labels == id_of["eye_R"])
    lash_dark = eye_u & (lum < 95)
    ink_rgb = tuple(int(v) for v in np.percentile(rgba[lash_dark, :3], 25, axis=0)) if np.any(lash_dark) else (46, 26, 26)
    crease_rgb = tuple(int(v) for v in np.clip(frame["face_skin_rgb"] * 0.74, 0, 255))

    eye_manifest: Dict[str, Any] = {}
    for side in ("L", "R"):
        m_eye = labels == id_of[f"eye_{side}"]
        ys_e, xs_e = np.where(m_eye)
        ex0, ex1 = float(xs_e.min()), float(xs_e.max())
        ey0, ey1 = float(ys_e.min()), float(ys_e.max())
        ew, eh = max(12.0, ex1 - ex0), max(12.0, ey1 - ey0)

        open_rgba = np.where(m_eye[:, :, None], rgba, 0)
        p_open = expr_dir / f"eye_{side}_open.png"
        Image.fromarray(open_rgba, "RGBA").save(p_open, compress_level=2)

        eye_cover = cv2.dilate(m_eye.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))) > 0
        # Closed eye: clean under-eye skin + crisp perspective curved lash (ZERO iris!)
        closed_rgba = np.zeros((h, w, 4), dtype=np.uint8)
        closed_rgba[eye_cover] = under_eyes[eye_cover]
        y_close = ey0 + 0.64 * eh
        if side == "L":
            p0 = np.array([ex0 + 0.05 * ew, y_close - 0.05 * eh], dtype=np.float32)
            p1 = np.array([ex0 + 0.32 * ew, y_close + 0.13 * eh], dtype=np.float32)
            p2 = np.array([ex0 + 0.72 * ew, y_close + 0.12 * eh], dtype=np.float32)
            p3 = np.array([ex1 - 0.04 * ew, y_close - 0.03 * eh], dtype=np.float32)
            pts_main = _bezier_samples(p0, p1, p2, p3, n=36)
            _draw_thick_antialiased_curve(closed_rgba, pts_main, [3.6 + 4.8 * math.sin(math.pi * i / 36.0) for i in range(37)], ink_rgb, ss=4)
            _draw_thick_antialiased_curve(closed_rgba, [(ex0 - 0.02 * ew, y_close - 0.12 * eh), (ex0 + 0.08 * ew, y_close - 0.03 * eh)], [2.4, 4.4], ink_rgb, ss=4)
            c_pts = _bezier_samples(p0 + [0.10 * ew, -0.22 * eh], p1 + [0, -0.26 * eh], p2 + [0, -0.25 * eh], p3 + [-0.08 * ew, -0.20 * eh], n=20)
            _draw_thick_antialiased_curve(closed_rgba, c_pts, [1.5] * 21, crease_rgb, ss=4)
        else:
            p0 = np.array([ex0 + 0.05 * ew, y_close - 0.02 * eh], dtype=np.float32)
            p1 = np.array([ex0 + 0.34 * ew, y_close + 0.13 * eh], dtype=np.float32)
            p2 = np.array([ex0 + 0.72 * ew, y_close + 0.11 * eh], dtype=np.float32)
            p3 = np.array([ex1 - 0.04 * ew, y_close - 0.06 * eh], dtype=np.float32)
            pts_main = _bezier_samples(p0, p1, p2, p3, n=32)
            _draw_thick_antialiased_curve(closed_rgba, pts_main, [3.3 + 4.4 * math.sin(math.pi * i / 32.0) for i in range(33)], ink_rgb, ss=4)
            c_pts = _bezier_samples(p0 + [0.08 * ew, -0.20 * eh], p1 + [0, -0.24 * eh], p2 + [0, -0.24 * eh], p3 + [-0.06 * ew, -0.18 * eh], n=20)
            _draw_thick_antialiased_curve(closed_rgba, c_pts, [1.4] * 21, crease_rgb, ss=4)
        p_closed = expr_dir / f"eye_{side}_closed.png"
        Image.fromarray(closed_rgba, "RGBA").save(p_closed, compress_level=2)

        # Half-closed eye
        half_rgba = np.zeros((h, w, 4), dtype=np.uint8)
        half_rgba[eye_cover] = under_eyes[eye_cover]
        lid_y = ey0 + 0.44 * eh
        pts_half = _bezier_samples(
            np.array([ex0 + 0.02 * ew, lid_y + 0.04 * eh], dtype=np.float32),
            np.array([ex0 + 0.34 * ew, lid_y - 0.08 * eh], dtype=np.float32),
            np.array([ex0 + 0.68 * ew, lid_y - 0.07 * eh], dtype=np.float32),
            np.array([ex1 - 0.02 * ew, lid_y + 0.03 * eh], dtype=np.float32),
            n=36,
        )
        lid_row = np.interp(np.arange(w, dtype=np.float32), [p[0] for p in pts_half], [p[1] for p in pts_half])
        below_lid = (yy.astype(np.float32) >= lid_row[None, :]) & m_eye
        half_rgba[below_lid] = open_rgba[below_lid]
        _draw_thick_antialiased_curve(half_rgba, pts_half, [4.0 + 5.8 * math.sin(math.pi * i / 36.0) for i in range(37)], ink_rgb, ss=4)
        p_half = expr_dir / f"eye_{side}_half.png"
        Image.fromarray(half_rgba, "RGBA").save(p_half, compress_level=2)

        eye_manifest[f"eye_{side}"] = {
            "open": {"file": f"expressions/eye_{side}_open.png", "source_kind": "original_extracted", "sha256": sha256_file(p_open)},
            "half": {"file": f"expressions/eye_{side}_half.png", "source_kind": "drawn_extension", "sha256": sha256_file(p_half)},
            "closed": {"file": f"expressions/eye_{side}_closed.png", "source_kind": "drawn_extension", "sha256": sha256_file(p_closed)},
        }

    # 2. Natural Anatomical Fingerless Glove Waving Hand (fist / mid / open)
    glove_meta = next(m for m in layers_meta if m["name"] == "glove_L")
    fore_meta = next(m for m in layers_meta if m["name"] == "forearm_L")
    m_glove = labels == id_of["glove_L"]
    m_fore = labels == id_of["forearm_L"]
    a = rgba[:, :, 3] >= 128

    fist_rgba = np.where(m_glove[:, :, None], rgba, 0)
    p_fist = expr_dir / "hand_L_fist.png"
    Image.fromarray(fist_rgba, "RGBA").save(p_fist, compress_level=2)

    # Sample authentic palette directly from A's glove_L & forearm_L
    g_dark = m_glove & a & (lum >= 35) & (lum <= 72)
    g_strap = m_glove & a & (lum >= 82) & (lum <= 135)
    f_skin = m_fore & a & (lum >= 180)
    g_out = m_glove & a & (lum < 32)
    col_glove = tuple(int(v) for v in np.median(rgba[g_dark, :3], axis=0)) if np.any(g_dark) else (45, 43, 57)
    col_strap = tuple(int(v) for v in np.median(rgba[g_strap, :3], axis=0)) if np.any(g_strap) else (102, 99, 106)
    col_skin = tuple(int(v) for v in np.median(rgba[f_skin, :3], axis=0)) if np.any(f_skin) else (252, 231, 208)
    col_outline = tuple(int(v) for v in np.median(rgba[g_out, :3], axis=0)) if np.any(g_out) else (28, 18, 24)
    palette = {
        "glove": col_glove,
        "glove_hi": tuple(min(255, int(c + 16)) for c in col_glove),
        "glove_sh": tuple(max(0, int(c - 14)) for c in col_glove),
        "strap": col_strap,
        "skin": col_skin,
        "skin_sh": tuple(max(0, int(c * 0.87)) for c in col_skin),
        "outline": col_outline,
    }

    # Align wrist cuff width & angle directly to forearm_L bottom!
    fl_x0, fl_y0, fl_x1, fl_y1 = fore_meta["bbox_xyxy"]
    wrist_w = max(72.0, float(fl_x1 - fl_x0) * 0.92)
    hand_scale = max(112.0, wrist_w * 1.38)
    wrist_xy = (float(glove_meta["pivot"][0]), float(glove_meta["pivot"][1]))

    def _render_natural_hand(openness: float) -> np.ndarray:
        ss = 4
        r_box = int(math.ceil(hand_scale * 1.55))
        wx, wy = wrist_xy
        x0, y0 = max(0, int(math.floor(wx - r_box))), max(0, int(math.floor(wy - r_box)))
        x1, y1 = min(w, int(math.ceil(wx + r_box))), min(h, int(math.ceil(wy + r_box)))
        bw, bh = x1 - x0, y1 - y0
        hi = np.zeros((bh * ss, bw * ss, 4), dtype=np.uint8)

        # Rotate local hand frame slightly (+12 deg) so it aligns collinearly with forearm_L rest tilt!
        ang_r = math.radians(12.0)
        ca, sa = math.cos(ang_r), math.sin(ang_r)

        def P(u: float, v: float) -> Tuple[int, int]:
            rx = u * ca - v * sa
            ry = u * sa + v * ca
            return int(round((wx + rx * hand_scale - x0) * ss)), int(round((wy + ry * hand_scale - y0) * ss))

        def R(val: float) -> int:
            return max(1, int(round(val * hand_scale * ss)))

        ow = 0.034
        sp = float(openness)

        # Anatomically proportioned chibi fingers (natural arch + shorter inward-angled thumb + delicate pinky!)
        # In wave pose (rotated ~+148 deg CW), +u points toward viewer-LEFT (outer), -u points toward HEAD (inner)!
        # WAIT: Let's verify thumb side when raised!
        # At rest, forearm points down-left; thumb on the original left fist is on the INNER/RIGHT side (+u).
        # After rotating ~+148 deg CW (arm raised up-left), +u rotates to point DOWN-LEFT? Let's check:
        # rot(+148 deg) * (+1, 0) = (cos 148, sin 148) = (-0.85, +0.53) -> outer-left!
        # rot(+148 deg) * (-1, 0) = (+0.85, -0.53) -> inner (toward face/head)!
        # Wait: when YOU raise YOUR right hand (character's right hand = viewer's left!) with PALM facing viewer to wave,
        # YOUR THUMB IS ON THE INNER SIDE (pointing TOWARD YOUR FACE, i.e., -u in local rest coords before +148 deg rotation)!
        # Checking exact math:
        #   In rest coords: +v points DOWN (0, +1). After +148 deg CW: (-0.53, -0.85) -> UP-LEFT!
        #   Thumb toward FACE (+X right in wave pose) requires local vector (-u, +v):
        #   rot(+148) * (-0.35, +0.35) = (-0.35*-0.85 - 0.35*0.53, -0.35*0.53 + 0.35*-0.85) = (+0.11, -0.48) -> UP-RIGHT toward face! YES!!
        #   Pinky away from face (-X left in wave pose) requires local vector (+u, +v):
        #   rot(+148) * (+0.30, +0.65) = (+0.30*-0.85 - 0.65*0.53, +0.30*0.53 + 0.65*-0.85) = (-0.60, -0.39) -> UP-LEFT outer! YES!!
        # THANK GOODNESS WE CHECKED THE 2D ROTATION MATH — v1 had the thumb on the WRONG (outer) side!!
        f_len = 0.25 + 0.13 * sp
        fingers = [
            # (base_u, base_v, mid_u, mid_v, tip_u, tip_v, rad)
            # Thumb on INNER side (-u) -> points naturally toward the character's face when waving!
            (-0.24, 0.23, -0.36 - 0.05 * sp, 0.33 + 0.04 * sp, -0.40 - 0.09 * sp, 0.45 + 0.07 * sp, 0.062),
            # Index (-u inner-next-to-thumb)
            (-0.15, 0.43, -0.18 - 0.04 * sp, 0.43 + f_len * 0.52, -0.21 - 0.06 * sp, 0.43 + f_len * 0.92, 0.058),
            # Middle (longest, gently curved)
            (-0.02, 0.45, -0.02 - 0.01 * sp, 0.45 + f_len * 0.55, -0.02 - 0.01 * sp, 0.45 + f_len * 1.02, 0.060),
            # Ring
            (0.11, 0.44, 0.13 + 0.03 * sp, 0.44 + f_len * 0.52, 0.16 + 0.05 * sp, 0.44 + f_len * 0.90, 0.056),
            # Pinky (outer +u, shorter & cute!)
            (0.22, 0.39, 0.26 + 0.05 * sp, 0.39 + f_len * 0.46, 0.31 + 0.08 * sp, 0.39 + f_len * 0.72, 0.050),
        ]

        # Outline pass for fingers (curved 2-segment joints for natural softness!)
        for bu, bv, mu, mv, tu, tv, rad in fingers:
            cv2.line(hi, P(bu, bv), P(mu, mv), (*palette["outline"], 255), thickness=R(rad + ow) * 2, lineType=cv2.LINE_AA)
            cv2.line(hi, P(mu, mv), P(tu, tv), (*palette["outline"], 255), thickness=R(rad * 0.94 + ow) * 2, lineType=cv2.LINE_AA)
        # Skin fill pass + subtle knuckle shade
        for bu, bv, mu, mv, tu, tv, rad in fingers:
            cv2.line(hi, P(bu, bv), P(mu, mv), (*palette["skin_sh"], 255), thickness=R(rad) * 2, lineType=cv2.LINE_AA)
            cv2.line(hi, P(mu, mv), P(tu, tv), (*palette["skin"], 255), thickness=R(rad * 0.94) * 2, lineType=cv2.LINE_AA)
            cv2.line(hi, P(bu + 0.01, bv + 0.04), P(mu, mv), (*palette["skin"], 255), thickness=R(rad * 0.80) * 2, lineType=cv2.LINE_AA)

        # Fingerless glove palm matching original A's silhouette & cuff width
        palm = [
            (-0.27, -0.02), (0.27, -0.02),
            (0.31, 0.20), (0.27, 0.44),
            (0.02, 0.49), (-0.23, 0.45),
            (-0.31, 0.22),
        ]
        pts_p = np.array([P(u, v) for u, v in palm], dtype=np.int32)
        cv2.fillPoly(hi, [pts_p], (*palette["glove"], 255), lineType=cv2.LINE_AA)
        # Subtle fold crease & highlight matching A's glove shading
        hi_p = np.array([P(u, v) for u, v in [(-0.24, 0.14), (-0.06, 0.14), (-0.08, 0.43), (-0.21, 0.41)]], dtype=np.int32)
        cv2.fillPoly(hi, [hi_p], (*palette["glove_hi"], 255), lineType=cv2.LINE_AA)
        sh_p = np.array([P(u, v) for u, v in [(0.10, 0.14), (0.27, 0.19), (0.24, 0.42), (0.09, 0.45)]], dtype=np.int32)
        cv2.fillPoly(hi, [sh_p], (*palette["glove_sh"], 255), lineType=cv2.LINE_AA)
        # Gentle palm crease line
        cv2.line(hi, P(-0.18, 0.39), P(0.16, 0.40), (*palette["outline"], 200), thickness=max(2, R(ow * 0.45)), lineType=cv2.LINE_AA)
        cv2.polylines(hi, [pts_p], True, (*palette["outline"], 255), thickness=max(2, R(ow)), lineType=cv2.LINE_AA)

        # Signature skin cutout window on back/mid of fingerless glove (slightly softer rounded edges)
        cut = np.array([P(u, v) for u, v in [(-0.15, 0.21), (0.14, 0.21), (0.15, 0.33), (-0.15, 0.33)]], dtype=np.int32)
        cv2.fillPoly(hi, [cut], (*palette["skin"], 255), lineType=cv2.LINE_AA)
        cv2.polylines(hi, [cut], True, (*palette["outline"], 255), thickness=max(2, R(ow * 0.7)), lineType=cv2.LINE_AA)

        # Steel-gray wrist cuff strap matching A's glove_L cuff!
        cuff = np.array([P(u, v) for u, v in [(-0.30, -0.07), (0.29, -0.07), (0.30, 0.11), (-0.31, 0.11)]], dtype=np.int32)
        cv2.fillPoly(hi, [cuff], (*palette["glove"], 255), lineType=cv2.LINE_AA)
        cv2.polylines(hi, [cuff], True, (*palette["outline"], 255), thickness=max(2, R(ow)), lineType=cv2.LINE_AA)
        strap = np.array([P(u, v) for u, v in [(-0.27, -0.02), (0.17, -0.02), (0.17, 0.08), (-0.28, 0.08)]], dtype=np.int32)
        cv2.fillPoly(hi, [strap], (*palette["strap"], 255), lineType=cv2.LINE_AA)
        cv2.polylines(hi, [strap], True, (*palette["outline"], 255), thickness=max(2, R(ow * 0.72)), lineType=cv2.LINE_AA)

        hi_f = hi.astype(np.float32)
        hi_f[:, :, :3] *= hi_f[:, :, 3:4] / 255.0
        lo_f = cv2.resize(hi_f, (bw, bh), interpolation=cv2.INTER_AREA)
        lo_a = np.clip(lo_f[:, :, 3:4], 0.0, 255.0)
        lo_rgb = np.where(lo_a > 1e-3, lo_f[:, :, :3] / np.maximum(lo_a / 255.0, 1e-4), 0.0)
        out = np.zeros((h, w, 4), dtype=np.uint8)
        out[y0:y1, x0:x1] = np.dstack([np.clip(np.rint(lo_rgb), 0, 255), np.clip(np.rint(lo_a), 0, 255)]).astype(np.uint8)
        return out

    mid_rgba = _render_natural_hand(0.45)
    open_rgba = _render_natural_hand(1.0)
    p_mid = expr_dir / "hand_L_mid.png"
    p_open = expr_dir / "hand_L_open.png"
    Image.fromarray(mid_rgba, "RGBA").save(p_mid, compress_level=2)
    Image.fromarray(open_rgba, "RGBA").save(p_open, compress_level=2)

    return {
        "eyes": eye_manifest,
        "hand_L": {
            "palette": palette,
            "thumb_side_note": "Thumb on anatomical inner side (-u -> faces character when raised to wave!)",
            "hand_L_fist": {"file": "expressions/hand_L_fist.png", "source_kind": "original_extracted", "sha256": sha256_file(p_fist)},
            "hand_L_mid": {"file": "expressions/hand_L_mid.png", "source_kind": "drawn_extension", "sha256": sha256_file(p_mid)},
            "hand_L_open": {"file": "expressions/hand_L_open.png", "source_kind": "drawn_extension", "sha256": sha256_file(p_open)},
        },
    }


# ---------------------------------------------------------------------------
# 4. Hierarchical Rig, Continuous Soft Meshes & Outward Z-Safe Wave Kinematics
# ---------------------------------------------------------------------------


def build_fix1_rig_spec(w02_meta: Dict[str, Any], scale: float = WORK_SCALE) -> Dict[str, Any]:
    """Build cohesive acyclic bone tree with continuous leg/torso/hair/tail soft meshes."""
    orig_w, orig_h = w02_meta["native_size_wh"]
    sw, sh = int(round(orig_w * scale)), int(round(orig_h * scale))
    # Keep EXACT SAME canvas size & padding as v1 (675x840) so v1 vs FIX1 comparison uses 100% locked camera!
    pad_l, pad_r, pad_t, pad_b = 165, 95, 64, 44
    canvas_w, canvas_h = sw + pad_l + pad_r, sh + pad_t + pad_b

    anc = w02_meta["anchors"]
    lm_by_name = {l["name"]: l for l in w02_meta["layers_visible"]}

    def sc(pt: Sequence[float]) -> List[float]:
        return [round(float(pt[0]) * scale, 2), round(float(pt[1]) * scale, 2)]

    heel_l, heel_r = sc(anc["heel_L"]), sc(anc["heel_R"])
    root_pt = [round(0.5 * (heel_l[0] + heel_r[0]), 2), round(0.5 * (heel_l[1] + heel_r[1]), 2)]
    hips_pt, torso_pt, head_pt = sc(anc["hips"]), sc(anc["torso"]), sc(anc["head"])

    # Tail 3-bone chain (tail_root anchored firmly at hip -> mid -> tip!)
    tx0, ty0, tx1, ty1 = [v * scale for v in lm_by_name["tail"]["bbox_xyxy"]]
    tail_p0 = [round(tx1 + 10.0, 2), round(ty0 + 0.36 * (ty1 - ty0), 2)]
    tail_p1 = [round(tx1 - 0.38 * (tx1 - tx0), 2), round(ty0 + 0.56 * (ty1 - ty0), 2)]
    tail_p2 = [round(tx1 - 0.72 * (tx1 - tx0), 2), round(ty0 + 0.52 * (ty1 - ty0), 2)]
    tail_tip = [round(tx0 + 0.05 * (tx1 - tx0), 2), round(ty0 + 0.40 * (ty1 - ty0), 2)]

    # Scarf tail 2-bone chain
    stx0, sty0, stx1, sty1 = [v * scale for v in lm_by_name["scarf_tail"]["bbox_xyxy"]]
    st_p0 = [round(stx1 - 0.10 * (stx1 - stx0), 2), round(sty0 + 0.14 * (sty1 - sty0), 2)]
    st_p1 = [round(0.5 * (stx0 + stx1), 2), round(0.52 * (sty0 + sty1), 2)]
    st_tip = [round(stx0 + 0.12 * (stx1 - stx0), 2), round(sty1 - 0.10 * (sty1 - sty0), 2)]

    # Lower hair sway sub-bones (attached to head, affecting ONLY lower hair tips below chin!)
    hx0, hy0, hx1, hy1 = [v * scale for v in lm_by_name["head_main"]["bbox_xyxy"]]
    hair_sway_l_p = [round(hx0 + 0.20 * (hx1 - hx0), 2), round(hy0 + 0.62 * (hy1 - hy0), 2)]
    hair_sway_l_t = [round(hx0 + 0.12 * (hx1 - hx0), 2), round(hy1 - 0.04 * (hy1 - hy0), 2)]
    hair_sway_r_p = [round(hx1 - 0.16 * (hx1 - hx0), 2), round(hy0 + 0.65 * (hy1 - hy0), 2)]
    hair_sway_r_t = [round(hx1 - 0.12 * (hx1 - hx0), 2), round(hy1 - 0.04 * (hy1 - hy0), 2)]

    bones: List[Dict[str, Any]] = [
        {"name": "root", "parent": None, "pivot": root_pt, "tip": hips_pt, "kind": "struct"},
        {"name": "hips", "parent": "root", "pivot": hips_pt, "tip": torso_pt, "kind": "struct"},
        {"name": "torso", "parent": "hips", "pivot": torso_pt, "tip": head_pt, "kind": "struct"},
        {"name": "head", "parent": "torso", "pivot": head_pt, "tip": [head_pt[0], round(head_pt[1] - 110.0, 2)], "kind": "struct"},
        # Planted boots (0.0 px heel slip!) + leg upper/lower blend anchors
        {"name": "boot_L", "parent": "root", "pivot": heel_l, "tip": sc(lm_by_name["boot_L"]["tip"]), "kind": "anchor"},
        {"name": "boot_R", "parent": "root", "pivot": heel_r, "tip": sc(lm_by_name["boot_R"]["tip"]), "kind": "anchor"},
        {"name": "leg_L_top", "parent": "hips", "pivot": sc(lm_by_name["leg_L"]["pivot"]), "tip": sc(lm_by_name["leg_L"]["tip"]), "kind": "limb"},
        {"name": "leg_R_top", "parent": "hips", "pivot": sc(lm_by_name["leg_R"]["pivot"]), "tip": sc(lm_by_name["leg_R"]["tip"]), "kind": "limb"},
        # Tail 3-bone chain (tail_root anchored at hip, mid & tip wag with lag!)
        {"name": "tail_root", "parent": "hips", "pivot": tail_p0, "tip": tail_p1, "kind": "soft_mesh"},
        {"name": "tail_mid", "parent": "tail_root", "pivot": tail_p1, "tip": tail_p2, "kind": "soft_mesh"},
        {"name": "tail_tip", "parent": "tail_mid", "pivot": tail_p2, "tip": tail_tip, "kind": "soft_mesh"},
        # Scarf & trailing scarf chain
        {"name": "scarf_neck", "parent": "torso", "pivot": sc(lm_by_name["scarf_neck"]["pivot"]), "tip": sc(lm_by_name["scarf_neck"]["tip"]), "kind": "apparel"},
        {"name": "scarf_tail_root", "parent": "scarf_neck", "pivot": st_p0, "tip": st_p1, "kind": "soft_mesh"},
        {"name": "scarf_tail_tip", "parent": "scarf_tail_root", "pivot": st_p1, "tip": st_tip, "kind": "soft_mesh"},
        # Unified right arm (counter-balance)
        {"name": "arm_R", "parent": "torso", "pivot": sc(lm_by_name["arm_R"]["pivot"]), "tip": sc(lm_by_name["arm_R"]["tip"]), "kind": "arm"},
        # Screen-left waving arm chain (z-safe above hair, outward raise -> elbow bend -> wrist wave!)
        {"name": "sleeve_L", "parent": "torso", "pivot": sc(lm_by_name["sleeve_L"]["pivot"]), "tip": sc(lm_by_name["sleeve_L"]["tip"]), "kind": "arm_wave"},
        {"name": "forearm_L", "parent": "sleeve_L", "pivot": sc(lm_by_name["forearm_L"]["pivot"]), "tip": sc(lm_by_name["forearm_L"]["tip"]), "kind": "arm_wave"},
        {"name": "glove_L", "parent": "forearm_L", "pivot": sc(lm_by_name["glove_L"]["pivot"]), "tip": sc(lm_by_name["glove_L"]["tip"]), "kind": "arm_wave"},
        # Independent L/R wolf ears
        {"name": "ear_L", "parent": "head", "pivot": sc(lm_by_name["ear_L"]["pivot"]), "tip": sc(lm_by_name["ear_L"]["tip"]), "kind": "ear"},
        {"name": "ear_R", "parent": "head", "pivot": sc(lm_by_name["ear_R"]["pivot"]), "tip": sc(lm_by_name["ear_R"]["tip"]), "kind": "ear"},
        # Secondary lower hair tip sway (drives ONLY lower hair tips outside face!)
        {"name": "hair_sway_L", "parent": "head", "pivot": hair_sway_l_p, "tip": hair_sway_l_t, "kind": "soft_mesh"},
        {"name": "hair_sway_R", "parent": "head", "pivot": hair_sway_r_p, "tip": hair_sway_r_t, "kind": "soft_mesh"},
    ]

    bmap = {b["name"]: b for b in bones}
    for b in bones:
        seen = set()
        cur = b["name"]
        while cur is not None:
            if cur in seen:
                raise ValueError(f"Cycle in FIX1 skeleton at {cur}")
            seen.add(cur)
            cur = bmap[cur]["parent"]

    return {
        "scale": scale,
        "native_size_wh": [orig_w, orig_h],
        "work_size_wh": [sw, sh],
        "canvas_size_wh": [canvas_w, canvas_h],
        "padding_lrtb": [pad_l, pad_r, pad_t, pad_b],
        "bones": bones,
    }


def _make_grid(rgba: np.ndarray, grid_step: int = 16) -> Optional[Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]]:
    ys, xs = np.where(rgba[:, :, 3] > 0)
    if len(xs) == 0:
        return None
    x0, y0 = max(0, int(xs.min()) - 2), max(0, int(ys.min()) - 2)
    x1, y1 = min(rgba.shape[1], int(xs.max()) + 3), min(rgba.shape[0], int(ys.max()) + 3)
    bw, bh = x1 - x0, y1 - y0
    nx = max(2, min(16, int(math.ceil(bw / float(grid_step)))))
    ny = max(2, min(16, int(math.ceil(bh / float(grid_step)))))
    u, v = np.meshgrid(np.linspace(x0, x1 - 1, nx + 1), np.linspace(y0, y1 - 1, ny + 1))
    uv = np.column_stack((u.ravel(), v.ravel())).astype(np.float64)
    ids = np.arange(len(uv)).reshape(ny + 1, nx + 1)[:-1, :-1].ravel()
    tris = np.vstack([ids[:, None] + [0, 1, nx + 2], ids[:, None] + [0, nx + 2, nx + 1]]).astype(np.int32)
    crop = rgba[y0:y1, x0:x1].astype(np.float32) / 255.0
    crop[:, :, :3] *= crop[:, :, 3:4]
    return uv, tris, np.array([x0, y0], dtype=np.float32), crop


def _build_custom_soft_mesh(
    rgba_scaled: np.ndarray,
    kind: str,
    bone_map: Dict[str, Dict[str, Any]],
    face_box_scaled: Tuple[float, float, float, float],
) -> Optional[Dict[str, Any]]:
    g = _make_grid(rgba_scaled, grid_step=16)
    if g is None:
        return None
    uv, tris, origin, crop = g
    weights: Dict[str, np.ndarray] = {}

    if kind == "tail":
        # Anchor right-most root smoothly to `hips` -> `tail_root` -> `tail_mid` -> `tail_tip`!
        p0 = np.array(bone_map["tail_root"]["pivot"], dtype=np.float64)
        p1 = np.array(bone_map["tail_tip"]["tip"], dtype=np.float64)
        ax = p1 - p0
        al = max(1.0, float(np.linalg.norm(ax)))
        s = np.clip(((uv - p0[None, :]) @ (ax / al)) / al, 0.0, 1.0)
        # s in [0..0.18]: anchored to hips/tail_root; s in [0.18..1.0]: smooth wave across mid & tip!
        w_root = np.clip(1.0 - 2.2 * s, 0.0, 1.0)
        w_root = w_root * w_root * (3.0 - 2.0 * w_root)
        w_tip = np.clip(2.0 * s - 0.95, 0.0, 1.0)
        w_tip = w_tip * w_tip * (3.0 - 2.0 * w_tip)
        w_mid = np.clip(1.0 - w_root - w_tip, 0.0, 1.0)
        tot = np.maximum(w_root + w_mid + w_tip, 1e-8)
        weights = {"tail_root": w_root / tot, "tail_mid": w_mid / tot, "tail_tip": w_tip / tot}
        root_bn = "tail_root"
    elif kind == "scarf_tail":
        p0 = np.array(bone_map["scarf_tail_root"]["pivot"], dtype=np.float64)
        p1 = np.array(bone_map["scarf_tail_tip"]["tip"], dtype=np.float64)
        ax = p1 - p0
        al = max(1.0, float(np.linalg.norm(ax)))
        s = np.clip(((uv - p0[None, :]) @ (ax / al)) / al, 0.0, 1.0)
        w1 = s * s * (3.0 - 2.0 * s)
        weights = {"scarf_tail_root": 1.0 - w1, "scarf_tail_tip": w1}
        root_bn = "scarf_tail_root"
    elif kind in ("leg_L", "leg_R"):
        top_bn = f"{kind}_top"
        bot_bn = "boot_L" if kind == "leg_L" else "boot_R"
        y_top = float(uv[:, 1].min())
        y_bot = float(uv[:, 1].max())
        s = np.clip((uv[:, 1] - y_top) / max(1.0, y_bot - y_top), 0.0, 1.0)
        w_bot = s * s * (3.0 - 2.0 * s)
        weights = {top_bn: 1.0 - w_bot, bot_bn: w_bot}
        root_bn = top_bn
    elif kind == "torso_outfit":
        y_top = float(uv[:, 1].min())
        y_bot = float(uv[:, 1].max())
        s = np.clip((uv[:, 1] - y_top) / max(1.0, y_bot - y_top), 0.0, 1.0)
        # Upper jacket/chest follows torso, waist/belt/pouch/shorts follow hips continuously (ZERO waist crack!)
        w_hips = np.clip((s - 0.35) / 0.45, 0.0, 1.0)
        w_hips = w_hips * w_hips * (3.0 - 2.0 * w_hips)
        weights = {"torso": 1.0 - w_hips, "hips": w_hips}
        root_bn = "torso"
    elif kind == "head_main":
        # 100% rigid `head` on face, eyes, forehead, crown; gentle hair_sway_L/R ONLY on lower outer hair tips!
        fx0, fy0, fx1, fy1 = face_box_scaled
        # Weight rises smoothly ONLY below eye mid-level AND strictly outside face box left/right!
        y_start = fy0 + 0.58 * (fy1 - fy0)
        y_end = float(uv[:, 1].max())
        sy = np.clip((uv[:, 1] - y_start) / max(10.0, y_end - y_start), 0.0, 1.0)
        sy = sy * sy * (3.0 - 2.0 * sy)
        sx_l = np.clip((fx0 - 6.0 - uv[:, 0]) / 26.0, 0.0, 1.0)
        sx_r = np.clip((uv[:, 0] - (fx1 + 4.0)) / 22.0, 0.0, 1.0)
        wl = 0.85 * sy * sx_l
        wr = 0.85 * sy * sx_r
        wh = np.clip(1.0 - wl - wr, 0.0, 1.0)
        tot = np.maximum(wh + wl + wr, 1e-8)
        weights = {"head": wh / tot, "hair_sway_L": wl / tot, "hair_sway_R": wr / tot}
        root_bn = "head"
    else:
        raise ValueError(f"Unknown soft mesh kind {kind}")

    wsum = sum(weights.values())
    if np.any(wsum < 0.9999) or np.any(wsum > 1.0001) or any(np.any(wv < -1e-9) for wv in weights.values()):
        raise ValueError(f"Invalid weights for mesh {kind}")

    return {
        "uv": uv,
        "tris": tris,
        "base_areas": _tri_signed_areas(uv, tris),
        "weights": weights,
        "root_bone": root_bn,
        "bone_names": list(weights.keys()),
        "origin": origin,
        "tex_premul": crop,
    }


def _render_rigid_premul(canvas: np.ndarray, tex: np.ndarray, origin: Tuple[int, int], mat: np.ndarray, pad_l: int, pad_t: int) -> None:
    ch, cw = canvas.shape[:2]
    # Exact fast integer blit when transform is exact identity (zero unnecessary resampling blur at rest!)
    if np.allclose(mat, np.eye(3), atol=1e-9):
        ox, oy = int(origin[0]) + pad_l, int(origin[1]) + pad_t
        th, tw = tex.shape[:2]
        x0, y0 = max(0, ox), max(0, oy)
        x1, y1 = min(cw, ox + tw), min(ch, oy + th)
        if x0 < x1 and y0 < y1:
            src = tex[y0 - oy:y1 - oy, x0 - ox:x1 - ox]
            tile = canvas[y0:y1, x0:x1]
            tile *= (1.0 - src[:, :, 3:4])
            tile += src
        return

    m = mat[:2].copy().astype(np.float64)
    ox, oy = origin
    m[:, 2] += m[:, :2] @ np.array([ox, oy], dtype=np.float64) + np.array([pad_l, pad_t], dtype=np.float64)
    warped = cv2.warpAffine(
        tex, m.astype(np.float32), (cw, ch),
        flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0.0, 0.0, 0.0, 0.0),
    )
    canvas *= (1.0 - warped[:, :, 3:4])
    canvas += warped


def _render_mesh_premul(canvas: np.ndarray, mesh: Dict[str, Any], mats: Dict[str, np.ndarray], pad_l: int, pad_t: int) -> int:
    # Fast exact path if all driving bones are exact identity
    if all(np.allclose(mats[bn], np.eye(3), atol=1e-9) for bn in mesh["bone_names"]):
        _render_rigid_premul(canvas, mesh["tex_premul"], (int(mesh["origin"][0]), int(mesh["origin"][1])), np.eye(3), pad_l, pad_t)
        return 0

    uv = mesh["uv"]
    tris = mesh["tris"]
    base_areas = mesh["base_areas"]
    weights = mesh["weights"]
    root_bn = mesh["root_bone"]

    def _xf(bn: str) -> np.ndarray:
        m = mats[bn]
        return uv @ m[:2, :2].T + m[:2, 2]

    rigid = _xf(root_bn)
    dst = sum(_xf(bn) * wv[:, None] for bn, wv in weights.items())
    damp = 1.0
    while np.any(_tri_signed_areas(dst, tris) < 0.25 * base_areas):
        dst = 0.5 * (dst + rigid)
        damp *= 0.5
        if damp < 1e-4:
            dst = rigid
            break
    flipped = int(np.sum(_tri_signed_areas(dst, tris) <= 0.0))

    lo = np.floor(dst.min(axis=0)).astype(int) - 1
    hi = np.ceil(dst.max(axis=0)).astype(int) + 2
    mw, mh = int(hi[0] - lo[0]), int(hi[1] - lo[1])
    if mw <= 1 or mh <= 1:
        return flipped

    dst_loc = (dst - lo).astype(np.float32)
    src_loc = (uv - mesh["origin"]).astype(np.float32)
    maps = np.full((mh, mw, 2), -10.0, dtype=np.float32)
    for face in tris:
        p = dst_loc[face]
        bx, by, bw, bh = cv2.boundingRect(p)
        if bw <= 0 or bh <= 0:
            continue
        box = np.rint((p - np.array([bx, by], dtype=np.float32)) * 256.0).astype(np.int32)
        reg = cv2.fillConvexPoly(np.zeros((bh + 1, bw + 1), dtype=np.uint8), box, 1, shift=8)
        vv, uu = np.where(reg)
        if len(uu) == 0:
            continue
        coords = np.stack([bx + uu, by + vv], axis=1).astype(np.float32)
        mapped = cv2.transform(coords[None], cv2.getAffineTransform(p, src_loc[face]))[0]
        yy_t, xx_t = by + vv, bx + uu
        ok = (yy_t >= 0) & (yy_t < mh) & (xx_t >= 0) & (xx_t < mw)
        maps[yy_t[ok], xx_t[ok]] = mapped[ok]

    warped = cv2.remap(
        mesh["tex_premul"], maps, None,
        interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0.0, 0.0, 0.0, 0.0),
    )
    ch, cw = canvas.shape[:2]
    ox, oy = int(lo[0]) + pad_l, int(lo[1]) + pad_t
    sx0, sy0 = max(0, -ox), max(0, -oy)
    sx1, sy1 = min(mw, cw - ox), min(mh, ch - oy)
    if sx0 < sx1 and sy0 < sy1:
        tile = canvas[oy + sy0:oy + sy1, ox + sx0:ox + sx1]
        src = warped[sy0:sy1, sx0:sx1]
        tile *= (1.0 - src[:, :, 3:4])
        tile += src
    return flipped


# ---------------------------------------------------------------------------
# 5. Natural Animation Curves (Outward Z-Safe Wave + Expressive Idle/Combined)
# ---------------------------------------------------------------------------


def eval_fix1_idle(frame_idx: int, total_frames: int = 60) -> Dict[str, Any]:
    u = frame_idx / float(total_frames)
    ph = 2.0 * math.pi * u
    br = math.sin(ph)
    br_l1 = math.sin(ph - 0.55)
    br_l2 = math.sin(ph - 1.10)

    def _twitch(u_now: float, center: float, width: float = 0.085, amp: float = 12.0) -> float:
        d = (u_now - center) / width
        if abs(d) >= 1.0:
            return 0.0
        return amp * math.sin(math.pi * (d + 1.0)) * (1.0 - abs(d))

    t_ph = 2.0 * math.pi * (2.0 * u)
    # Keep tail_root subtle (anchored to hip!), drive expressive wag through mid & tip!
    tail_r = 3.5 * math.sin(t_ph)
    tail_m = 10.5 * math.sin(t_ph - 0.65)
    tail_t = 13.5 * math.sin(t_ph - 1.35)

    if frame_idx in (24, 30):
        eye_st = "half"
    elif frame_idx in (25, 26, 27, 28, 29):
        eye_st = "closed"
    else:
        eye_st = "open"

    return {
        "angles": {
            "root": 0.0,
            "hips": 0.4 * br,
            "torso": 1.1 * br,
            "head": -2.4 * math.sin(ph - 0.25),
            "boot_L": 0.0,
            "boot_R": 0.0,
            "leg_L_top": 0.0,
            "leg_R_top": 0.0,
            "tail_root": tail_r,
            "tail_mid": tail_m,
            "tail_tip": tail_t,
            "scarf_neck": -0.7 * br_l1,
            "scarf_tail_root": 4.0 * br_l1,
            "scarf_tail_tip": 6.5 * br_l2,
            "arm_R": -2.2 * br_l1,
            "sleeve_L": 2.2 * br_l1,
            "forearm_L": 1.4 * br_l2,
            "glove_L": 1.0 * br_l2,
            "ear_L": -_twitch(u, 0.22, 0.085, 13.0) + 1.5 * br_l1,
            "ear_R": _twitch(u, 0.62, 0.085, 13.0) - 1.5 * br_l1,
            "hair_sway_L": 3.8 * br_l2,
            "hair_sway_R": -3.8 * br_l2,
        },
        "trans": {
            "hips": (0.0, -1.8 * br),
            "torso": (0.0, -2.0 * br),
        },
        "eye_state": eye_st,
        "hand_L_state": "fist",
    }


def eval_fix1_wave(frame_idx: int, total_frames: int = 60) -> Dict[str, Any]:
    """Outward shoulder raise -> natural elbow bend -> 2 open-palm wave cycles -> smooth return.

    Shoulder raises OUTWARD (+68 deg, clear of head silhouette!) while elbow bends strongly (+80 deg)
    so forearm + open 5-finger palm sit cleanly outside & in front of the left side hair, with
    shoulder->elbow->wrist->hand 100% connected on every single frame!
    """
    pose = eval_fix1_idle(frame_idx, total_frames=total_frames)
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

    # Stagger elbow bend slightly behind shoulder raise for organic human-like wave arc!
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
        wave_osc = math.sin(2.0 * math.pi * 2.0 * wu) * env  # 2 complete cheerful cycles!
    else:
        wave_osc = 0.0

    # Outward shoulder (+72 deg) + upward elbow bend (+78 deg) -> total +150 deg (straight up-left outside hair!)
    ang["sleeve_L"] = 72.0 * lift + 3.5 * wave_osc
    ang["forearm_L"] = 78.0 * bend + 9.0 * wave_osc
    ang["glove_L"] = 22.0 * wave_osc

    ang["head"] += -3.8 * lift + 1.2 * wave_osc
    ang["torso"] += 1.4 * lift
    ang["arm_R"] += -2.8 * lift

    if bend < 0.38:
        hand_st = "fist"
    elif bend < 0.76:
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


def eval_fix1_combined(frame_idx: int, total_frames: int = 110) -> Dict[str, Any]:
    if frame_idx < 50:
        return eval_fix1_idle(frame_idx, total_frames=50)
    return eval_fix1_wave(frame_idx - 50, total_frames=60)


def _solve_mats(bones: Sequence[Dict[str, Any]], pose: Dict[str, Any]) -> Dict[str, np.ndarray]:
    angles = pose["angles"]
    trans = pose.get("trans", {})
    mats: Dict[str, np.ndarray] = {}
    for b in bones:
        nm = b["name"]
        pm = mats[b["parent"]] if b["parent"] is not None else np.eye(3, dtype=np.float64)
        tx, ty = trans.get(nm, (0.0, 0.0))
        mats[nm] = pm @ _rot_mat(b["pivot"], float(angles.get(nm, 0.0)), tx=tx, ty=ty)
    return mats


# ---------------------------------------------------------------------------
# 6. Build Complete Render Scene & Non-Overlapping GIF Assembler
# ---------------------------------------------------------------------------


def _prep_crop(rgba: np.ndarray) -> Optional[Tuple[np.ndarray, Tuple[int, int]]]:
    ys, xs = np.where(rgba[:, :, 3] > 0)
    if len(xs) == 0:
        return None
    x0, y0 = max(0, int(xs.min()) - 1), max(0, int(ys.min()) - 1)
    x1, y1 = min(rgba.shape[1], int(xs.max()) + 2), min(rgba.shape[0], int(ys.max()) + 2)
    c = rgba[y0:y1, x0:x1].astype(np.float32) / 255.0
    c[:, :, :3] *= c[:, :, 3:4]
    return c, (x0, y0)


def _load_s(path: Path, wh: Tuple[int, int]) -> np.ndarray:
    """Premultiplied INTER_AREA downscale (zero negative Lanczos ringing & exact linear alpha conservation!)."""
    raw = np.asarray(Image.open(path).convert("RGBA")).astype(np.float32)
    raw[:, :, :3] *= raw[:, :, 3:4] / 255.0
    lo = cv2.resize(raw, wh, interpolation=cv2.INTER_AREA)
    a = np.clip(lo[:, :, 3:4], 0.0, 255.0)
    rgb = np.where(a > 1e-3, np.clip(lo[:, :, :3] / np.maximum(a / 255.0, 1e-4), 0.0, 255.0), 0.0)
    return np.dstack([np.clip(np.rint(rgb), 0, 255), np.clip(np.rint(a), 0, 255)]).astype(np.uint8)


def _prepare_fix1_scene(char_dir: Path, w02_meta: Dict[str, Any], rig_spec: Dict[str, Any]) -> Dict[str, Any]:
    sw, sh = rig_spec["work_size_wh"]
    bone_map = {b["name"]: b for b in rig_spec["bones"]}
    # Scaled face box for head_main lower hair sway weights
    anc = w02_meta["anchors"]
    elx, ely = anc["eye_L"][0] * WORK_SCALE, anc["eye_L"][1] * WORK_SCALE
    erx, ery = anc["eye_R"][0] * WORK_SCALE, anc["eye_R"][1] * WORK_SCALE
    esp = max(20.0, erx - elx)
    face_box_s = (elx - 0.55 * esp, ely - 0.65 * esp, erx + 0.45 * esp, max(ely, ery) + 0.72 * esp)

    items: List[Dict[str, Any]] = []
    mesh_stats: Dict[str, Any] = {}

    # 1. Patches (note: `tail_root_complete` uses the same soft tail mesh so it follows tail_root smoothly!)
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

    # 2. Visible layers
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

    items.sort(key=lambda r: (r["z"], r["name"]))

    # 3. Eye & hand expression sprites
    eye_sprites: Dict[str, Dict[str, Tuple[np.ndarray, Tuple[int, int]]]] = {"L": {}, "R": {}}
    for side in ("L", "R"):
        for st in ("open", "half", "closed"):
            prep = _prep_crop(_load_s(char_dir / f"expressions/eye_{side}_{st}.png", (sw, sh)))
            assert prep is not None
            eye_sprites[side][st] = prep

    hand_sprites: Dict[str, Tuple[np.ndarray, Tuple[int, int]]] = {}
    for st in ("fist", "mid", "open"):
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


def save_clean_header_gif(
    frames_pil: Sequence[Image.Image],
    out_gif: Path,
    *,
    title: str,
    counter_labels: Sequence[str],
    accent_rgb: Tuple[int, int, int] = (113, 239, 204),
) -> Dict[str, Any]:
    """Assemble 20 fps GIF with strictly non-overlapping title & right-aligned counter pill (F2.4)."""
    hdr_h = 40
    f_t = _load_font(15, bold=True)
    f_c = _load_font(13, bold=True)
    out_frames: List[Image.Image] = []
    for im, clbl in zip(frames_pil, counter_labels):
        w, h = im.size
        card = Image.new("RGB", (w, h + hdr_h), (13, 18, 28))
        card.paste(im, (0, hdr_h))
        dr = ImageDraw.Draw(card)
        dr.rectangle((0, 0, w, hdr_h), fill=(13, 18, 28))
        dr.rectangle((0, hdr_h - 2, w, hdr_h), fill=accent_rgb)
        # Measure right counter badge precisely so title NEVER collides with it!
        cb = dr.textbbox((0, 0), clbl, font=f_c)
        cw_badge = (cb[2] - cb[0]) + 18
        bx0 = w - cw_badge - 10
        dr.rounded_rectangle((bx0, 7, w - 10, hdr_h - 9), radius=5, fill=(24, 36, 54), outline=accent_rgb, width=1)
        dr.text((bx0 + 9, 11), clbl, fill=(232, 240, 250), font=f_c)
        # Clip title cleanly if ever needed
        max_tw = bx0 - 20
        t_show = title
        while dr.textbbox((0, 0), t_show, font=f_t)[2] > max_tw and len(t_show) > 8:
            t_show = t_show[:-2] + "…"
        dr.text((12, 10), t_show, fill=accent_rgb, font=f_t)
        out_frames.append(card.convert("P", palette=Image.Palette.ADAPTIVE, colors=256))

    out_gif.parent.mkdir(parents=True, exist_ok=True)
    out_frames[0].save(
        out_gif, format="GIF", save_all=True, append_images=out_frames[1:],
        duration=FRAME_DURATION_MS, loop=0, optimize=False, disposal=2,
    )
    return {
        "file": str(out_gif.name),
        "n_frames": len(out_frames),
        "duration_ms": FRAME_DURATION_MS,
        "fps": FPS,
        "size_bytes": out_gif.stat().st_size,
        "sha256": sha256_file(out_gif),
    }


# ---------------------------------------------------------------------------
# 7. Public Pipeline Entrypoints (Stage 1: 5-frame Wave Gate, Stage 2: Full Run)
# ---------------------------------------------------------------------------


def prepare_fix1_assets(sheet_path: Path, fix1_root: Path) -> Dict[str, Any]:
    """Run W01 (or reuse verified) + FIX1 W02 layers/patches/expressions into `runs/wolf-lab/fix1/`."""
    fix1_root = Path(fix1_root).resolve()
    w01_dir = fix1_root / "w01"
    a_dir = fix1_root / "A"
    a_dir.mkdir(parents=True, exist_ok=True)

    w01_meta = run_w01_extract(sheet_path, w01_dir, extract_b=False, expected_sha256=EXPECTED_WOLF_SHEET_SHA256)
    rgba = np.asarray(Image.open(w01_dir / "A_rgba.png").convert("RGBA"))
    frame = _compute_internal_frame(rgba, w01_meta["figures"]["A"])

    # Segment 17 cohesive visible layers & verify 100% exclusive coverage
    labels, layers_meta, anchors = _segment_fix1_layers(rgba, frame)
    vis_dir = a_dir / "layers_visible"
    vis_dir.mkdir(parents=True, exist_ok=True)

    accum = np.zeros_like(rgba, dtype=np.int32)
    overlap = np.zeros(rgba.shape[:2], dtype=np.int32)
    for lm in layers_meta:
        m = labels == lm["id"]
        tex = np.where(m[:, :, None], rgba, 0)
        lp = vis_dir / f"{lm['name']}.png"
        Image.fromarray(tex, "RGBA").save(lp, compress_level=2)
        lm["file"] = f"layers_visible/{lm['name']}.png"
        lm["sha256"] = sha256_file(lp)
        accum += tex.astype(np.int32)
        overlap += (tex[:, :, 3] > 0).astype(np.int32)

    fg_orig = rgba[:, :, 3] > 0
    fg_sum = overlap > 0
    cov = {
        "missing_px": int((fg_orig & (~fg_sum)).sum()),
        "extra_px": int((fg_sum & (~fg_orig)).sum()),
        "overlap_px": int((overlap > 1).sum()),
        "rgb_diff_px": int(np.any(accum[:, :, :3] != rgba[:, :, :3], axis=2).sum()),
        "alpha_diff_px": int((accum[:, :, 3] != rgba[:, :, 3]).sum()),
        "exact_100pct_match": True,
    }
    if any(cov[k] != 0 for k in ("missing_px", "extra_px", "overlap_px", "rgb_diff_px", "alpha_diff_px")):
        raise RuntimeError(f"FIX1 visible coverage violation: {cov}")

    patches_meta = _build_fix1_patches(rgba, labels, layers_meta, frame, a_dir / "patches")
    expr_meta = _build_fix1_expressions(rgba, labels, layers_meta, frame, a_dir / "patches", a_dir / "expressions")

    w02_meta = {
        "stage": "FIX1_W02",
        "version": FIX1_VERSION,
        "native_size_wh": [int(rgba.shape[1]), int(rgba.shape[0])],
        "coverage_verification": cov,
        "anchors": anchors,
        "visible_layer_count": len(layers_meta),
        "patch_count": len(patches_meta),
        "layers_visible": layers_meta,
        "patches": patches_meta,
        "expressions": expr_meta,
    }
    (a_dir / "w02_manifest.json").write_text(json.dumps(w02_meta, indent=2, ensure_ascii=False), encoding="utf-8")

    # Save scaled rest.png & Studio padded layers
    rig_spec = build_fix1_rig_spec(w02_meta, scale=WORK_SCALE)
    sw, sh = rig_spec["work_size_wh"]
    cw, ch = rig_spec["canvas_size_wh"]
    pad_l, _, pad_t, _ = rig_spec["padding_lrtb"]

    src_s = Image.fromarray(_load_s(w01_dir / "A_rgba.png", (sw, sh)), mode="RGBA")
    rest_c = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    rest_c.paste(src_s, (pad_l, pad_t))
    rest_c.save(a_dir / "rest.png", format="PNG")

    st_layers = a_dir / "layers"
    st_layers.mkdir(parents=True, exist_ok=True)
    for lm in layers_meta:
        im_l = Image.fromarray(_load_s(a_dir / lm["file"], (sw, sh)), mode="RGBA")
        pl = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
        pl.paste(im_l, (pad_l, pad_t))
        pl.save(st_layers / f"{lm['name']}.png", compress_level=2)

    return {"w01": w01_meta, "w02": w02_meta, "rig_spec": rig_spec}


def run_fix1_5frame_gate(fix1_root: Path, v1_root: Path) -> Dict[str, Any]:
    """F3 Gate Step 1: Render ONLY identity + 5 Wave frames (000, 015, 025, 035, 055) + v1 vs FIX1 sheets for visual inspection!"""
    a_dir = fix1_root / "A"
    w02_meta = json.loads((a_dir / "w02_manifest.json").read_text(encoding="utf-8"))
    rig_spec = build_fix1_rig_spec(w02_meta, scale=WORK_SCALE)
    scene = _prepare_fix1_scene(a_dir, w02_meta, rig_spec)

    gate_dir = fix1_root / "gate_5frames"
    gate_dir.mkdir(parents=True, exist_ok=True)

    # 1. Identity render via EXACT motion pipeline (no original image substitution!)
    id_rgba, _, id_flips, _ = _render_single_frame(eval_fix1_wave(0, 60), rig_spec, scene, identity_override=True)
    Image.fromarray(id_rgba, "RGBA").save(gate_dir / "fix1_identity_render.png")
    orig_rest = np.asarray(Image.open(a_dir / "rest.png").convert("RGBA"))
    diff = np.abs(id_rgba.astype(np.int32) - orig_rest.astype(np.int32))
    fg_orig = orig_rest[:, :, 3] >= 128
    id_holes = fg_orig & (id_rgba[:, :, 3] < 200)
    id_metrics = {
        "mae_rgba_all": round(float(diff.mean()), 4),
        "mae_rgb_fg": round(float(diff[fg_orig, :3].mean()), 4),
        "max_alpha_diff": int(diff[:, :, 3].max()),
        "px_diff_gt15": int((diff.max(axis=2) > 15).sum()),
        "identity_interior_alpha_drop_px": int(id_holes.sum()),
        "identity_flipped_tris": id_flips,
    }

    # 2. Render 5 mandatory Wave frames (000, 015, 025, 035, 055)
    f5_dir = gate_dir / "frames_wave"
    f5_dir.mkdir(parents=True, exist_ok=True)
    for fi in (0, 15, 25, 35, 55):
        out_rgba, _, fl, _ = _render_single_frame(eval_fix1_wave(fi, 60), rig_spec, scene)
        Image.fromarray(out_rgba, "RGBA").save(f5_dir / f"{fi:03d}.png")

    # 3. Render side-by-side v1 vs FIX1 comparison on WHITE and DARK backgrounds!
    from scripts.wolf_f1_diagnose import LOCKED_CROPS, _composite_bg, render_4_region_closeups, render_5_frames_3bg
    render_5_frames_3bg(f5_dir, "FIX1 · frames_wave (000, 015, 025, 035, 055) trên 3 nền", gate_dir / "fix1_wave_5frames_3bg.png")
    render_4_region_closeups(f5_dir, 25, "FIX1 · Cận cảnh 4 vùng kiểm tra tại wave/025", gate_dir / "fix1_wave025_4regions.png")
    render_4_region_closeups(f5_dir, 15, "FIX1 · Cận cảnh 4 vùng kiểm tra tại wave/015", gate_dir / "fix1_wave015_4regions.png")

    # Direct v1 vs FIX1 side-by-side at wave/025 on white & dark!
    v1_25 = np.asarray(Image.open(v1_root / "A/frames_wave/025.png").convert("RGBA"))
    fx_25 = np.asarray(Image.open(f5_dir / "025.png").convert("RGBA"))
    cx0, cy0, cx1, cy1 = LOCKED_CROPS["full"]
    tw, th = 310, 415
    cmp_w = 16 + 4 * (tw + 12)
    cmp_h = 54 + th + 32
    cmp = Image.new("RGB", (cmp_w, cmp_h), (11, 19, 32))
    dr = ImageDraw.Draw(cmp)
    ft = _load_font(18, bold=True)
    fs = _load_font(13, bold=True)
    dr.text((16, 12), "Đối chiếu trực tiếp v1 vs FIX1 tại wave/025 (cùng camera · nền trắng & nền tối)", fill=(113, 239, 204), font=ft)
    cols_spec = [
        (v1_25, (255, 255, 255), "v1 · Nền trắng"),
        (fx_25, (255, 255, 255), "FIX1 · Nền trắng"),
        (v1_25, (22, 26, 36), "v1 · Nền tối"),
        (fx_25, (22, 26, 36), "FIX1 · Nền tối"),
    ]
    for ci, (arr, bgc, lbl) in enumerate(cols_spec):
        x0 = 16 + ci * (tw + 12)
        dr.text((x0 + 4, 48), lbl, fill=(255, 194, 118) if "v1" in lbl else (113, 239, 204), font=fs)
        panel = _composite_bg(arr[cy0:cy1, cx0:cx1], bgc).resize((tw, th), Image.Resampling.LANCZOS)
        cmp.paste(panel, (x0, 70))
        dr.rectangle((x0, 70, x0 + tw, 70 + th), outline=(60, 78, 104), width=1)
    cmp.save(gate_dir / "v1_vs_fix1_wave025.png")

    res = {"identity_metrics": id_metrics, "visible_layers": w02_meta["visible_layer_count"], "patches": w02_meta["patch_count"], "meshes": scene["mesh_stats"]}
    (gate_dir / "gate_5frames_report.json").write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
    return res
