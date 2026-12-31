"""WOLF-01 · W02: Anatomy-guided layer extraction (auto_v0 + refined layers_visible),
bounded occlusion patches, and supersampled blink & waving-hand expressions.

All geometric boundaries are derived strictly from automatic per-character internal landmarks
(eye centers, largest skin face region, heel baseline, hair/apparel color clusters, and dark
lineart-bounded color islands) — NO sample-specific hardcoded pixel coordinates in shared logic.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from processing.wolf_w01 import _load_font, sha256_file


# ---------------------------------------------------------------------------
# 1. Internal Landmarks & Color-Island Utilities (Fully Normalized / General)
# ---------------------------------------------------------------------------


def _compute_internal_frame(rgba: np.ndarray, w01_fig_meta: Dict[str, Any]) -> Dict[str, Any]:
    """Derive normalized body frame directly from character RGBA and W01 landmarks."""
    h, w = rgba.shape[:2]
    a = rgba[:, :, 3] >= 128
    rgb = rgba[:, :, :3]
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    lum = rgb[:, :, 0] * 0.299 + rgb[:, :, 1] * 0.587 + rgb[:, :, 2] * 0.114

    lm = w01_fig_meta["landmarks"]
    eye_l = np.array(lm["eyes"]["left"]["center_xy"], dtype=np.float32)
    eye_r = np.array(lm["eyes"]["right"]["center_xy"], dtype=np.float32)
    eye_l_box = lm["eyes"]["left"]["iris_bbox"]
    eye_r_box = lm["eyes"]["right"]["iris_bbox"]
    heel_l = np.array(lm["heels"]["left"], dtype=np.float32)
    heel_r = np.array(lm["heels"]["right"], dtype=np.float32)

    ys_fg, xs_fg = np.where(a)
    top_y = float(ys_fg.min())
    bot_y = float(ys_fg.max())
    body_h = max(1.0, bot_y - top_y)
    eye_mid = 0.5 * (eye_l + eye_r)
    eye_span = max(20.0, float(eye_r[0] - eye_l[0]))

    # Find largest warm skin island near eye_mid -> exact face bounds (chin_y, face_l, face_r, face_t)
    skin_cand = a & (hsv[:, :, 0] <= 24) & (hsv[:, :, 1] >= 22) & (hsv[:, :, 1] <= 115) & (hsv[:, :, 2] >= 175) & (lum >= 140)
    upper_half = np.zeros((h, w), dtype=bool)
    upper_half[int(eye_mid[1] - eye_span * 1.1):int(eye_mid[1] + eye_span * 1.1), :] = True
    n_s, lbl_s, st_s, ct_s = cv2.connectedComponentsWithStats((skin_cand & upper_half).astype(np.uint8), connectivity=4)
    face_id = 1 + int(np.argmax(st_s[1:, cv2.CC_STAT_AREA])) if n_s > 1 else 0
    if face_id > 0:
        fx, fy, fw, fh = [int(st_s[face_id, k]) for k in range(4)]
        face_mask = lbl_s == face_id
        face_skin_rgb = np.median(rgb[face_mask], axis=0).astype(np.float32)
    else:
        fx, fy, fw, fh = int(eye_mid[0] - eye_span), int(eye_mid[1] - eye_span * 0.6), int(eye_span * 2), int(eye_span * 1.2)
        face_mask = np.zeros((h, w), dtype=bool)
        face_skin_rgb = np.array([250.0, 232.0, 212.0], dtype=np.float32)

    chin_y = float(fy + fh)
    face_cx = float(fx + fw * 0.5)
    heel_y = float(lm["heel_baseline_y"])
    legs_mid_x = 0.5 * (float(heel_l[0]) + float(heel_r[0]))
    torso_h = max(1.0, heel_y - chin_y)

    # Detect top-silhouette ear valleys automatically using vertical profile above eye line
    # (general geometry: two pointed ears produce two peaks separated by crown valley, flanked by outer ear bases)
    crown_y_profile = np.full(w, h, dtype=np.float32)
    for x in range(w):
        col = np.flatnonzero(a[:int(eye_mid[1]), x])
        if len(col):
            crown_y_profile[x] = float(col[0])

    # Find left ear peak (x < face_cx) and right ear peak (x > face_cx)
    x_valid = np.where(crown_y_profile < eye_mid[1] - eye_span * 0.5)[0]
    lx_min = int(x_valid.min()) if len(x_valid) else int(face_cx - eye_span * 1.5)
    rx_max = int(x_valid.max()) if len(x_valid) else int(face_cx + eye_span * 1.5)
    split_crown_x = int(round(face_cx))
    ear_l_peak_x = lx_min + int(np.argmin(crown_y_profile[lx_min:split_crown_x]))
    ear_r_peak_x = split_crown_x + int(np.argmin(crown_y_profile[split_crown_x:rx_max + 1]))
    # Crown saddle (valley) between the two ear peaks
    crown_mid_x = ear_l_peak_x + int(np.argmax(crown_y_profile[ear_l_peak_x:ear_r_peak_x + 1]))
    crown_mid_y = float(crown_y_profile[crown_mid_x])

    # Detect red scarf bounding box automatically via saturated red HSV in neck-torso region
    red_mask = a & ((hsv[:, :, 0] <= 10) | (hsv[:, :, 0] >= 165)) & (hsv[:, :, 1] >= 100) & (hsv[:, :, 2] >= 70)
    red_mask[:int(eye_mid[1] + eye_span * 0.25), :] = False
    red_mask[int(chin_y + torso_h * 0.45):, :] = False

    # Detect boot top Y automatically from lowest dark-gray boot blocks on left and right legs
    boot_cand = a & (np.arange(h)[:, None] >= int(chin_y + torso_h * 0.68)) & (lum < 95)
    by_l = np.where(boot_cand[:, :int(legs_mid_x)])[0]
    by_r = np.where(boot_cand[:, int(legs_mid_x):])[0]
    boot_l_top_y = float(np.percentile(by_l, 1.0)) if len(by_l) else float(chin_y + torso_h * 0.72)
    boot_r_top_y = float(np.percentile(by_r, 1.0)) if len(by_r) else float(chin_y + torso_h * 0.72)

    return {
        "w": w,
        "h": h,
        "top_y": top_y,
        "bot_y": bot_y,
        "body_h": body_h,
        "eye_l": eye_l,
        "eye_r": eye_r,
        "eye_l_box": eye_l_box,
        "eye_r_box": eye_r_box,
        "eye_mid": eye_mid,
        "eye_span": eye_span,
        "face_bbox": (fx, fy, fw, fh),
        "face_mask": face_mask,
        "face_cx": face_cx,
        "face_skin_rgb": face_skin_rgb,
        "chin_y": chin_y,
        "heel_l": heel_l,
        "heel_r": heel_r,
        "heel_y": heel_y,
        "legs_mid_x": legs_mid_x,
        "torso_h": torso_h,
        "ear_l_peak": (ear_l_peak_x, float(crown_y_profile[ear_l_peak_x])),
        "ear_r_peak": (ear_r_peak_x, float(crown_y_profile[ear_r_peak_x])),
        "crown_mid": (crown_mid_x, crown_mid_y),
        "crown_y_profile": crown_y_profile,
        "red_mask": red_mask,
        "boot_l_top_y": boot_l_top_y,
        "boot_r_top_y": boot_r_top_y,
    }


def _voronoi_fill_labels(seed_labels: np.ndarray, fg_mask: np.ndarray) -> np.ndarray:
    """Assign every foreground pixel (including dark outlines and AA rim) to its nearest seed label."""
    hit = (seed_labels > 0) & fg_mask
    if not np.any(hit):
        raise ValueError("Empty seed_labels in _voronoi_fill_labels")
    _, nearest = cv2.distanceTransformWithLabels(
        (~hit).astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL
    )
    out = np.zeros_like(seed_labels)
    out[fg_mask] = seed_labels[hit][nearest[fg_mask] - 1]
    return out


def _clean_tiny_islands(labels: np.ndarray, fg_mask: np.ndarray, min_area: int = 24, protect_ids: Sequence[int] = ()) -> np.ndarray:
    """Remove tiny isolated noise specks and reassign them to adjacent labels cleanly."""
    out = labels.copy()
    prot = set(protect_ids)
    for lid in np.unique(labels):
        if lid == 0 or int(lid) in prot:
            continue
        m = out == lid
        n, cc, st, _ = cv2.connectedComponentsWithStats(m.astype(np.uint8), connectivity=8)
        if n <= 2:
            continue
        max_a = int(st[1:, cv2.CC_STAT_AREA].max())
        for ci in range(1, n):
            ca = int(st[ci, cv2.CC_STAT_AREA])
            if ca < min_area and ca < max_a * 0.25:
                out[cc == ci] = 0
    return _voronoi_fill_labels(out, fg_mask)


# ---------------------------------------------------------------------------
# 2. Stage 2A: First Automatic Pass (auto_v0) BEFORE Refinement
# ---------------------------------------------------------------------------


AUTO_V0_NAMES: List[str] = [
    "head_hair_raw",
    "face_raw",
    "scarf_raw",
    "torso_raw",
    "arm_L_raw",
    "arm_R_raw",
    "leg_L_raw",
    "leg_R_raw",
    "boot_L_raw",
    "boot_R_raw",
    "tail_raw",
]


def run_auto_v0_segmentation(rgba: np.ndarray, frame: Dict[str, Any], out_dir: Path) -> Dict[str, Any]:
    """First-pass fully automatic coarse segmentation BEFORE anatomical refinement (W02 baseline)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    layers_dir = out_dir / "layers"
    layers_dir.mkdir(parents=True, exist_ok=True)

    h, w = rgba.shape[:2]
    fg = rgba[:, :, 3] > 0
    a = rgba[:, :, 3] >= 128
    rgb = rgba[:, :, :3]
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    lum = rgb[:, :, 0] * 0.299 + rgb[:, :, 1] * 0.587 + rgb[:, :, 2] * 0.114
    yy, xx = np.indices((h, w))

    chin_y = frame["chin_y"]
    torso_h = frame["torso_h"]
    mid_x = frame["legs_mid_x"]
    face_cx = frame["face_cx"]
    eye_span = frame["eye_span"]
    boot_y = min(frame["boot_l_top_y"], frame["boot_r_top_y"])

    # Coarse islands (no ear cutting, no hair sub-split, no eye/lash/brow split, no jacket/pouch/strap split)
    islands = a & (rgb.max(axis=2) >= 42)
    n, lbl, st, ct = cv2.connectedComponentsWithStats(islands.astype(np.uint8), connectivity=4)
    seeds = np.zeros((h, w), dtype=np.int32)
    name_to_id = {nm: idx + 1 for idx, nm in enumerate(AUTO_V0_NAMES)}

    # Seed face skin + eyes inside face bbox
    fx, fy, fw, fh = frame["face_bbox"]
    face_box_m = (xx >= fx) & (xx <= fx + fw) & (yy >= fy) & (yy <= fy + fh) & a
    seeds[frame["face_mask"]] = name_to_id["face_raw"]
    seeds[frame["red_mask"]] = name_to_id["scarf_raw"]

    for cid in range(1, n):
        area = int(st[cid, cv2.CC_STAT_AREA])
        if area < 60:
            continue
        m = lbl == cid
        if np.any(seeds[m] > 0):
            continue
        cx_i, cy_i = float(ct[cid, 0]), float(ct[cid, 1])
        med_rgb = np.median(rgb[m], axis=0)
        med_hsv = np.median(hsv[m], axis=0)

        if cy_i < chin_y + torso_h * 0.04:
            if np.mean(face_box_m[m]) > 0.65 and med_hsv[1] > 40:
                seeds[m] = name_to_id["face_raw"]
            else:
                seeds[m] = name_to_id["head_hair_raw"]
        elif cy_i >= boot_y - 10:
            seeds[m] = name_to_id["boot_L_raw"] if cx_i < mid_x else name_to_id["boot_R_raw"]
        elif cy_i >= chin_y + torso_h * 0.42:
            # Tail vs legs
            if cx_i < frame["heel_l"][0] - eye_span * 0.35 and (med_hsv[1] < 35):
                seeds[m] = name_to_id["tail_raw"]
            else:
                seeds[m] = name_to_id["leg_L_raw"] if cx_i < mid_x else name_to_id["leg_R_raw"]
        else:
            # Upper body: coarse left arm / right arm / torso split by X offset from face_cx
            if cx_i < face_cx - eye_span * 0.72:
                seeds[m] = name_to_id["arm_L_raw"]
            elif cx_i > face_cx + eye_span * 0.58:
                seeds[m] = name_to_id["arm_R_raw"]
            else:
                seeds[m] = name_to_id["torso_raw"]

    # Tail dark tip connected to tail white body
    tail_seed = seeds == name_to_id["tail_raw"]
    if tail_seed.any():
        tail_box = (xx < frame["heel_l"][0] - eye_span * 0.1) & (yy > chin_y + torso_h * 0.40) & (yy < boot_y)
        seeds[tail_box & a & (seeds == 0) & (lum < 85)] = name_to_id["tail_raw"]

    labels = _voronoi_fill_labels(seeds, fg)
    layer_info: List[Dict[str, Any]] = []
    for idx, nm in enumerate(AUTO_V0_NAMES, 1):
        m = labels == idx
        tex = np.where(m[:, :, None], rgba, 0)
        Image.fromarray(tex, mode="RGBA").save(layers_dir / f"{nm}.png", compress_level=2)
        layer_info.append({"name": nm, "pixels": int(m.sum()), "source_kind": "auto_v0"})

    # Save auto_v0 visual board
    _render_layers_board(
        rgba,
        [(info["name"], layers_dir / f"{info['name']}.png", info["pixels"], "auto") for info in layer_info],
        out_dir / "auto_v0_board.png",
        title="W02 · Lần tách tự động đầu tiên (auto_v0 · 11 lớp thô trước hiệu chỉnh)",
        cols=6,
    )
    meta = {
        "stage": "W02_auto_v0",
        "layer_count": len(layer_info),
        "layers": layer_info,
        "limitations": [
            "Tai sói chưa tách khỏi đỉnh đầu và tóc chưa chia mái trước / tóc mai / tóc sau",
            "Mắt, mi, mày và miệng gộp chung trong face_raw, chưa hỗ trợ chớp mắt độc lập",
            "Khăn cổ và đuôi khăn gộp chung; vạt áo khoác, áo trong, thắt lưng, túi, quần short và dây đùi chưa tách riêng",
            "Cánh tay chưa tách tay áo / cẳng tay / găng tay; đùi và cẳng chân chưa tách khớp gối",
        ],
    }
    (out_dir / "auto_v0_manifest.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    return meta


# ---------------------------------------------------------------------------
# 3. Stage 2B: Refined Detailed Layer Extraction (36 Visible Layers for A)
# ---------------------------------------------------------------------------


def _build_refined_layers_A(rgba: np.ndarray, frame: Dict[str, Any]) -> Tuple[np.ndarray, List[Dict[str, Any]], Dict[str, Any]]:
    """Anatomically structured segmentation of Wolf character A into detailed visible layers.

    Uses lineart-bounded color islands + normalized landmark rules (eyes, face box, chin,
    crown ear valleys, red scarf, dark-blue jacket + orange trim, brown pouch, gray buckle,
    skin limbs, dark boots, white+dark tail). Produces exact exclusive 100% coverage of `rgba`.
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

    # Layer catalog: exact structural order (z_index ascending: back -> front)
    layer_defs: List[Dict[str, Any]] = [
        # Back-most hair, tail & rear scarf tail
        {"name": "hair_back",     "z": 5,  "parent": "head",      "material": "hair",         "source_kind": "refined_boundary", "review": False},
        {"name": "tail",          "z": 8,  "parent": "hips",      "material": "fur",          "source_kind": "auto",             "review": False},
        {"name": "scarf_tail",    "z": 12, "parent": "scarf_neck","material": "cloth_soft",   "source_kind": "auto",             "review": False},
        # Rear/right arm behind torso
        {"name": "sleeve_R",      "z": 16, "parent": "torso",     "material": "cloth_soft",   "source_kind": "auto",             "review": False},
        {"name": "forearm_R",     "z": 18, "parent": "sleeve_R",  "material": "skin",         "source_kind": "auto",             "review": False},
        {"name": "glove_R",       "z": 20, "parent": "forearm_R", "material": "leather",      "source_kind": "auto",             "review": False},
        # Legs & boots
        {"name": "thigh_R",       "z": 24, "parent": "hips",      "material": "skin",         "source_kind": "refined_boundary", "review": False},
        {"name": "shin_R",        "z": 26, "parent": "thigh_R",   "material": "skin",         "source_kind": "refined_boundary", "review": False},
        {"name": "boot_R",        "z": 28, "parent": "shin_R",    "material": "leather",      "source_kind": "auto",             "review": False},
        {"name": "thigh_L",       "z": 30, "parent": "hips",      "material": "skin",         "source_kind": "refined_boundary", "review": False},
        {"name": "thigh_strap_L", "z": 32, "parent": "thigh_L",   "material": "leather",      "source_kind": "auto",             "review": False},
        {"name": "shin_L",        "z": 34, "parent": "thigh_L",   "material": "skin",         "source_kind": "refined_boundary", "review": False},
        {"name": "boot_L",        "z": 36, "parent": "shin_L",    "material": "leather",      "source_kind": "auto",             "review": False},
        # Torso & lower outfit
        {"name": "shorts",        "z": 40, "parent": "hips",      "material": "apparel_dark", "source_kind": "auto",             "review": False},
        {"name": "shirt_inner",   "z": 44, "parent": "torso",     "material": "cloth_soft",   "source_kind": "auto",             "review": False},
        {"name": "belt",          "z": 48, "parent": "hips",      "material": "metal_rigid",  "source_kind": "auto",             "review": False},
        {"name": "jacket_flap_R", "z": 52, "parent": "torso",     "material": "cloth_soft",   "source_kind": "auto",             "review": False},
        {"name": "jacket_flap_L", "z": 54, "parent": "torso",     "material": "cloth_soft",   "source_kind": "auto",             "review": False},
        {"name": "pouch",         "z": 58, "parent": "hips",      "material": "leather",      "source_kind": "auto",             "review": False},
        # Front/left arm (the waving arm — sits cleanly in front of jacket & pouch!)
        {"name": "sleeve_L",      "z": 62, "parent": "torso",     "material": "cloth_soft",   "source_kind": "refined_boundary", "review": False},
        {"name": "forearm_L",     "z": 64, "parent": "sleeve_L",  "material": "skin",         "source_kind": "auto",             "review": False},
        {"name": "glove_L",       "z": 66, "parent": "forearm_L", "material": "leather",      "source_kind": "auto",             "review": False},
        # Scarf around neck
        {"name": "scarf_neck",    "z": 70, "parent": "torso",     "material": "cloth_soft",   "source_kind": "auto",             "review": False},
        # Ears behind crown front hair (rotates freely from ear base!)
        {"name": "ear_R",         "z": 74, "parent": "head",      "material": "fur",          "source_kind": "refined_boundary", "review": False},
        {"name": "ear_L",         "z": 76, "parent": "head",      "material": "fur",          "source_kind": "refined_boundary", "review": False},
        # Face & facial features
        {"name": "face_base",     "z": 80, "parent": "head",      "material": "skin",         "source_kind": "refined_boundary", "review": False},
        {"name": "mouth",         "z": 82, "parent": "head",      "material": "skin",         "source_kind": "auto",             "review": False},
        {"name": "eye_L_iris",    "z": 84, "parent": "head",      "material": "eye",          "source_kind": "auto",             "review": False},
        {"name": "eye_L_lash",    "z": 86, "parent": "head",      "material": "eye",          "source_kind": "refined_boundary", "review": False},
        {"name": "eye_R_iris",    "z": 88, "parent": "head",      "material": "eye",          "source_kind": "auto",             "review": False},
        {"name": "eye_R_lash",    "z": 90, "parent": "head",      "material": "eye",          "source_kind": "refined_boundary", "review": False},
        {"name": "brow_L",        "z": 92, "parent": "head",      "material": "hair",         "source_kind": "refined_boundary", "review": False},
        {"name": "brow_R",        "z": 94, "parent": "head",      "material": "hair",         "source_kind": "refined_boundary", "review": False},
        # Side & front hair locks over face
        {"name": "hair_side_R",   "z": 96, "parent": "head",      "material": "hair",         "source_kind": "refined_boundary", "review": False},
        {"name": "hair_side_L",   "z": 98, "parent": "head",      "material": "hair",         "source_kind": "refined_boundary", "review": False},
        {"name": "hair_front",    "z": 100,"parent": "head",      "material": "hair",         "source_kind": "refined_boundary", "review": False},
    ]
    name_to_id = {d["name"]: i + 1 for i, d in enumerate(layer_defs)}
    seeds = np.zeros((h, w), dtype=np.int32)

    # ---- A. FACE, EYES, BROWS, MOUTH ----
    face_skin = frame["face_mask"]
    seeds[face_skin] = name_to_id["face_base"]

    # Mouth: isolated dark stroke strictly inside closed face_skin hull (away from chin outline!)
    face_hull_closed = cv2.morphologyEx(face_skin.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((25, 25), np.uint8)) > 0
    face_inner = cv2.erode(face_hull_closed.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (23, 23))) > 0
    mouth_zone = (
        face_inner
        & (yy >= int(eye_mid[1] + eye_span * 0.34))
        & (yy <= int(chin_y - 12))
        & (xx >= int(eye_l[0] + eye_span * 0.15))
        & (xx <= int(eye_r[0] - eye_span * 0.05))
        & a
        & (lum < 155)
    )
    nm, lm_cc, sm_cc, _ = cv2.connectedComponentsWithStats(mouth_zone.astype(np.uint8), connectivity=8)
    if nm > 1:
        mid_c = 1 + int(np.argmax(sm_cc[1:, cv2.CC_STAT_AREA]))
        mouth_m = cv2.dilate((lm_cc == mid_c).astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
        seeds[mouth_m & a] = name_to_id["mouth"]

    # Eyes: iris + sclera inside each eye ellipse, dark lashes forming upper/lower rim
    eye_boxes_full: Dict[str, Tuple[int, int, int, int]] = {}
    for side, ebox, ec in (("L", frame["eye_l_box"], eye_l), ("R", frame["eye_r_box"], eye_r)):
        ix, iy, iw, ih = ebox
        pad_l = int(round(iw * 0.48)) if side == "L" else int(round(iw * 0.34))
        pad_r = int(round(iw * 0.34)) if side == "L" else int(round(iw * 0.56))
        pad_t = int(round(ih * 0.24))
        pad_b = int(round(ih * 0.16))
        ex0 = max(0, ix - pad_l)
        ex1 = min(w, ix + iw + pad_r)
        ey0 = max(0, iy - pad_t)
        ey1 = min(h, iy + ih + pad_b)
        eye_boxes_full[side] = (ex0, ey0, ex1, ey1)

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

        eye_interior = cv2.morphologyEx((iris_m | sclera_m).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8)) > 0
        eye_rim_zone = cv2.dilate(eye_interior.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (23, 27))) > 0
        lash_m = roi & a & eye_rim_zone & (~eye_interior) & (lum < 125) & (~face_skin)

        seeds[eye_interior] = name_to_id[f"eye_{side}_iris"]
        seeds[lash_m] = name_to_id[f"eye_{side}_lash"]

        # Eyebrow: thin horizontal dark stroke strictly in brow band above eye (away from upper lid!)
        brow_roi = np.zeros((h, w), dtype=bool)
        by0 = max(0, iy - int(round(ih * 0.72)))
        by1 = max(by0 + 1, iy - int(round(ih * 0.26)))
        bx0 = max(0, ex0 + int(round((ex1 - ex0) * 0.16)))
        bx1 = min(w, ex1 - int(round((ex1 - ex0) * 0.06)))
        brow_roi[by0:by1, bx0:bx1] = True
        dark_b = brow_roi & a & (lum < 145) & (seeds == 0)
        k_len = 11 if side == "L" else 6
        horiz_b = cv2.morphologyEx(dark_b.astype(np.uint8), cv2.MORPH_OPEN, np.ones((1, k_len), np.uint8)) > 0
        brow_m = (cv2.dilate(horiz_b.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0) & dark_b
        if np.any(brow_m):
            seeds[brow_m] = name_to_id[f"brow_{side}"]

    # ---- B. HEAD HAIR & TWO WOLF EARS ----
    # Head mask = foreground above chin_y + small hair overhang around cheeks/neck (excluding scarf & dark jacket)
    red_m = frame["red_mask"]
    white_hair_color = a & (hsv[:, :, 1] < 48) & (lum >= 120)
    head_y_lim = int(chin_y + torso_h * 0.14)
    head_hair_cand = white_hair_color & (yy <= head_y_lim) & (~face_skin) & (seeds == 0) & (~red_m)
    # Exclude white inner shirt below scarf!
    # Keep only hair islands connected above chin_y + 15 or directly touching upper head hair mass
    nh, lh, sh, ch_c = cv2.connectedComponentsWithStats(head_hair_cand.astype(np.uint8), connectivity=8)
    hair_all = np.zeros((h, w), dtype=bool)
    for hi in range(1, nh):
        area = int(sh[hi, cv2.CC_STAT_AREA])
        top_h = int(sh[hi, cv2.CC_STAT_TOP])
        bot_h = top_h + int(sh[hi, cv2.CC_STAT_HEIGHT])
        cx_h = float(ch_c[hi, 0])
        # Reject white inner shirt (starts below chin_y + 40 near torso center)
        if top_h > chin_y + 30 and abs(cx_h - face_cx) < eye_span * 0.85:
            continue
        if area >= 40 and top_h < chin_y + 55:
            hair_all |= (lh == hi)

    # Split two pointed wolf ears from hair crown using automatic crown valley geometry!
    ear_l_px, ear_l_py = frame["ear_l_peak"]
    ear_r_px, ear_r_py = frame["ear_r_peak"]
    cm_x, cm_y = frame["crown_mid"]
    # Ear base curve: parabolic arch from outer ear notch to crown_mid valley
    # Automatically measure ear height from peak to crown valley
    ear_h = max(80.0, cm_y - min(ear_l_py, ear_r_py))
    # Left ear sits over x in [ear_l_px - 0.65*ear_h .. cm_x], above sloping base line
    ear_l_base_y = (cm_y + ear_h * 0.08) + 0.55 * np.maximum(0.0, (cm_x - xx) / max(1.0, cm_x - ear_l_px)) * ear_h * 0.62
    ear_l_region = (
        hair_all
        & (xx <= cm_x - 4)
        & (xx >= ear_l_px - ear_h * 0.68)
        & (yy <= ear_l_base_y)
    )
    # Right ear: already forms crisp islands above right crown slope!
    ear_r_base_y = (cm_y + ear_h * 0.02) + 0.48 * np.maximum(0.0, (xx - cm_x) / max(1.0, ear_r_px - cm_x)) * ear_h * 0.52
    ear_r_region = (
        hair_all
        & (xx >= cm_x + 4)
        & (xx <= ear_r_px + ear_h * 0.55)
        & (yy <= ear_r_base_y)
    )
    # Keep main ear connected components
    for er_reg, ename in ((ear_l_region, "ear_L"), (ear_r_region, "ear_R")):
        ne, le, se, _ = cv2.connectedComponentsWithStats(er_reg.astype(np.uint8), connectivity=8)
        if ne > 1:
            # Keep components with area >= 300 touching ear zone
            keep_e = np.zeros((h, w), dtype=bool)
            for ei in range(1, ne):
                if int(se[ei, cv2.CC_STAT_AREA]) >= 250:
                    keep_e |= (le == ei)
            seeds[keep_e] = name_to_id[ename]

    # Remaining head hair -> hair_front (crown + bangs over forehead), hair_side_L, hair_side_R, hair_back
    rem_hair = hair_all & (seeds == 0)
    # Hair back: outer swept back-hair wing on screen-left below ear level and behind side lock,
    # plus shaded lower back-hair tips behind right cheek/neck
    # Use both geometry relative to face_bbox and cool shadow brightness (back hair is shaded gray-lavender!)
    face_l_x = float(fx)
    face_r_x = float(fx + fw)
    hair_side_l_m = (
        rem_hair
        & (xx <= face_l_x + eye_span * 0.25)
        & (xx >= face_l_x - eye_span * 0.72)
        & (yy >= eye_mid[1] - eye_span * 0.35)
    )
    hair_side_r_m = (
        rem_hair
        & (xx >= face_r_x - eye_span * 0.38)
        & (yy >= eye_mid[1] - eye_span * 0.30)
    )
    hair_back_m = (
        rem_hair
        & (~hair_side_l_m)
        & (~hair_side_r_m)
        & (
            ((xx < face_l_x - eye_span * 0.72) & (yy >= ear_l_py + ear_h * 1.15))
            | ((xx > face_r_x + eye_span * 0.28) & (yy >= eye_mid[1] - eye_span * 0.10))
            | ((yy >= chin_y - 12) & (hsv[:, :, 2] < 205))
        )
    )
    # Also move the lower shadowed tips behind right cheek (shaded lavender V < 202, y > chin_y - 25) to hair_back
    back_tips_r = hair_side_r_m & (yy >= chin_y - 22) & (hsv[:, :, 2] < 202)
    hair_side_r_m &= ~back_tips_r
    hair_back_m |= back_tips_r

    hair_front_m = rem_hair & (~hair_side_l_m) & (~hair_side_r_m) & (~hair_back_m)

    seeds[hair_back_m] = name_to_id["hair_back"]
    seeds[hair_side_l_m] = name_to_id["hair_side_L"]
    seeds[hair_side_r_m] = name_to_id["hair_side_R"]
    seeds[hair_front_m] = name_to_id["hair_front"]

    # Attach dark outline strokes hugging lower hair locks strictly to their hair part BEFORE body pass
    # so sleeve_L / sleeve_R / jacket_flap_R never steal stray hair-tip outlines!
    for hname in ("hair_back", "hair_side_L", "hair_side_R", "hair_front"):
        hid = name_to_id[hname]
        hm = seeds == hid
        if np.any(hm):
            hdil = cv2.dilate(hm.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11))) > 0
            hair_ink = hdil & (seeds == 0) & a & (lum < 95) & (~red_m) & (yy <= int(chin_y + torso_h * 0.14))
            seeds[hair_ink] = hid

    # ---- C. SCARF (NECK WRAP + TRAILING TAIL) ----
    # Red scarf components split cleanly into trailing tail (left of left shoulder / chin-left) vs neck wrap
    nr, lr, sr, cr = cv2.connectedComponentsWithStats(red_m.astype(np.uint8), connectivity=8)
    scarf_split_x = face_l_x + eye_span * 0.02
    for ri in range(1, nr):
        area = int(sr[ri, cv2.CC_STAT_AREA])
        if area < 40:
            continue
        rm = lr == ri
        if float(cr[ri, 0]) < scarf_split_x:
            seeds[rm] = name_to_id["scarf_tail"]
        else:
            seeds[rm] = name_to_id["scarf_neck"]

    # ---- D. BODY, APPAREL A, ARMS, LEGS, BOOTS, TAIL (LINEART ISLAND CLASSIFICATION) ----
    body_islands = a & (rgb.max(axis=2) >= 40) & (seeds == 0) & (yy >= chin_y - 8)
    nb_i, lb_i, sb_i, cb_i = cv2.connectedComponentsWithStats(body_islands.astype(np.uint8), connectivity=4)

    # Locate key torso/arm landmarks dynamically from skin & shirt islands
    # 1. White inner shirt (bright neutral island in chest zone)
    shirt_cx = face_cx
    shirt_top_y = chin_y + torso_h * 0.08
    shirt_bot_y = chin_y + torso_h * 0.34
    shirt_l_x = face_cx - eye_span * 0.60
    shirt_r_x = face_cx + eye_span * 0.55

    # Find white inner shirt island first to anchor torso left/right bounds
    for ci in range(1, nb_i):
        area = int(sb_i[ci, cv2.CC_STAT_AREA])
        if area < 1500:
            continue
        m = lb_i == ci
        cx_i, cy_i = float(cb_i[ci, 0]), float(cb_i[ci, 1])
        med_hsv = np.median(hsv[m], axis=0)
        if med_hsv[1] < 25 and med_hsv[2] > 200 and chin_y < cy_i < chin_y + torso_h * 0.38 and abs(cx_i - face_cx) < eye_span * 0.7:
            x, y, bw, bh = [int(sb_i[ci, k]) for k in range(4)]
            shirt_l_x = float(x)
            shirt_r_x = float(x + bw)
            shirt_top_y = float(y)
            shirt_bot_y = float(y + bh)
            shirt_cx = cx_i
            seeds[m] = name_to_id["shirt_inner"]

    # Detect forearm skin islands (left & right forearms between sleeve cuff and glove cuff)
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
                seeds[m] = name_to_id["forearm_L"]
                forearm_l_box = (x, y, x + bw, y + bh)
            elif cx_i > shirt_r_x:
                seeds[m] = name_to_id["forearm_R"]
                forearm_r_box = (x, y, x + bw, y + bh)

    # Detect hip pouch (warm brownish-gray leather rectangle on left hip just below jacket hem, right of forearm_L)
    # and belt (gray metallic buckle + warm-brown strap across waist)
    arm_l_right_x = float(forearm_l_box[2]) if forearm_l_box else (shirt_l_x - 24.0)
    arm_r_left_x = float(forearm_r_box[0]) if forearm_r_box else (shirt_r_x + 6.0)
    waist_y = shirt_bot_y + 12.0

    # Classify all remaining body islands cleanly using material color + relative anatomical zone
    for ci in range(1, nb_i):
        area = int(sb_i[ci, cv2.CC_STAT_AREA])
        if area < 35:
            continue
        m = lb_i == ci
        if np.any(seeds[m] > 0):
            continue
        x, y, bw, bh = [int(sb_i[ci, k]) for k in range(4)]
        cx_i, cy_i = float(cb_i[ci, 0]), float(cb_i[ci, 1])
        med_rgb = np.median(rgb[m], axis=0)
        med_hsv = np.median(hsv[m], axis=0)

        is_skin = (med_hsv[0] <= 24) and (22 <= med_hsv[1] <= 95) and (med_hsv[2] >= 180)
        is_orange = (8 <= med_hsv[0] <= 22) and (med_hsv[1] >= 140) and (med_hsv[2] >= 120)
        is_white_neutral = (med_hsv[1] <= 32) and (med_hsv[2] >= 150)
        is_brown_leather = (6 <= med_hsv[0] <= 22) and (20 <= med_hsv[1] <= 55) and (45 <= med_hsv[2] <= 90)
        is_buckle_gray = (med_hsv[1] <= 24) and (95 <= med_hsv[2] <= 165)

        # 1. Boots (lowest dark blocks)
        if cy_i >= boot_l_top - 6 and cx_i < mid_x:
            seeds[m] = name_to_id["boot_L"]
            continue
        if cy_i >= boot_r_top - 6 and cx_i >= mid_x:
            seeds[m] = name_to_id["boot_R"]
            continue

        # 2. Tail (white/silver fluffy tail on far screen-left below glove_L)
        if is_white_neutral and cx_i < arm_l_right_x and cy_i > waist_y + torso_h * 0.08:
            seeds[m] = name_to_id["tail"]
            continue

        # 3. Left arm (sleeve_L above forearm_L, glove_L below forearm_L; don't steal lower thigh_strap_L!)
        if forearm_l_box is not None:
            flx0, fly0, flx1, fly1 = forearm_l_box
            if cy_i >= fly0 + 18 and cy_i <= fly1 + torso_h * 0.16 and cx_i <= flx1 + 16 and cx_i < shirt_l_x - 10:
                if not (is_brown_leather and cx_i >= flx1):
                    seeds[m] = name_to_id["glove_L"]
                    continue
            if cy_i <= fly0 + 18 and cx_i <= shirt_l_x + 24 and cx_i < face_cx - eye_span * 0.62:
                seeds[m] = name_to_id["sleeve_L"]
                continue

        # 4. Right arm (sleeve_R above forearm_R, glove_R below forearm_R including skin fist fingers!)
        if forearm_r_box is not None:
            frx0, fry0, frx1, fry1 = forearm_r_box
            if cy_i >= fry0 + 6 and cy_i <= fry1 + torso_h * 0.19 and cx_i >= frx0 - 8:
                # Never grab the big right thigh skin island (area > 4000)
                if not (is_skin and area > 3500):
                    seeds[m] = name_to_id["glove_R"]
                    continue
            if cy_i <= fry0 + 10 and cx_i >= frx0 - 12:
                seeds[m] = name_to_id["sleeve_R"]
                continue

        # 5. Upper torso zone (jacket_flap_L, jacket_flap_R, shirt_inner)
        if cy_i < waist_y - 26:
            if is_white_neutral and shirt_l_x - 10 <= cx_i <= shirt_r_x + 15:
                seeds[m] = name_to_id["shirt_inner"]
            elif cx_i < shirt_cx:
                # Distinguish left sleeve vs left jacket flap (flap sits right beside white shirt)
                if cx_i >= shirt_l_x - 16 or (is_orange and cx_i >= shirt_l_x + 10):
                    seeds[m] = name_to_id["jacket_flap_L"]
                else:
                    seeds[m] = name_to_id["sleeve_L"]
            else:
                if cx_i <= arm_r_left_x - 6 or is_orange:
                    seeds[m] = name_to_id["jacket_flap_R"]
                else:
                    seeds[m] = name_to_id["sleeve_R"]
            continue

        # 6. Waist zone (pouch, belt, lower shirt hem)
        if waist_y - 26 <= cy_i <= waist_y + torso_h * 0.10:
            if is_white_neutral and cx_i >= shirt_cx:
                seeds[m] = name_to_id["shirt_inner"]
                continue
            # Pouch sits on screen-left hip (between arm_l_right_x and shirt_cx - 40)
            if cx_i < shirt_cx - eye_span * 0.36 and (is_brown_leather or is_buckle_gray) and cx_i >= arm_l_right_x - 4:
                seeds[m] = name_to_id["pouch"]
                continue
            if is_brown_leather or is_buckle_gray:
                seeds[m] = name_to_id["belt"]
                continue

        # 7. Hip / shorts / thigh strap / legs (exclude small fist fingers right below gloves!)
        if is_skin and cy_i >= waist_y + torso_h * 0.04:
            if forearm_r_box is not None and area < 2500 and cx_i >= forearm_r_box[0] - 10 and cy_i <= forearm_r_box[3] + torso_h * 0.19:
                seeds[m] = name_to_id["glove_R"]
                continue
            if forearm_l_box is not None and area < 2500 and cx_i <= forearm_l_box[2] + 20 and cy_i <= forearm_l_box[3] + torso_h * 0.19:
                seeds[m] = name_to_id["glove_L"]
                continue
            knee_l_y = waist_y + torso_h * 0.10 + 0.50 * (boot_l_top - (waist_y + torso_h * 0.10))
            knee_r_y = waist_y + torso_h * 0.10 + 0.50 * (boot_r_top - (waist_y + torso_h * 0.10))
            if cx_i < mid_x:
                seeds[m & (yy < knee_l_y)] = name_to_id["thigh_L"]
                seeds[m & (yy >= knee_l_y)] = name_to_id["shin_L"]
            else:
                seeds[m & (yy < knee_r_y)] = name_to_id["thigh_R"]
                seeds[m & (yy >= knee_r_y)] = name_to_id["shin_R"]
            continue

        # Dark apparel in hip / upper thigh zone -> shorts vs thigh_strap_L
        if cy_i < waist_y + torso_h * 0.145:
            if cx_i < shirt_cx - eye_span * 0.36 and cy_i < waist_y + torso_h * 0.115 and is_brown_leather:
                seeds[m] = name_to_id["pouch"]
            else:
                seeds[m] = name_to_id["shorts"]
            continue

        if cy_i < waist_y + torso_h * 0.25 and cx_i < mid_x and cx_i >= heel_l[0] - eye_span * 0.15:
            seeds[m] = name_to_id["thigh_strap_L"]
            continue

        # Remaining dark pixels on far left (tail tip!)
        if cx_i < heel_l[0] - eye_span * 0.05 and cy_i > waist_y + torso_h * 0.08:
            seeds[m] = name_to_id["tail"]
            continue

        # Fallback by anatomical zone
        if cy_i < waist_y + torso_h * 0.15:
            seeds[m] = name_to_id["shorts"]
        elif cx_i < mid_x:
            seeds[m] = name_to_id["thigh_L"]
        else:
            seeds[m] = name_to_id["thigh_R"]

    # Explicitly seed dark tail tip connected directly to white tail body
    tail_white = seeds == name_to_id["tail"]
    if tail_white.any():
        ty_min = int(np.where(tail_white)[0].min()) - 25
        ty_max = int(np.where(tail_white)[0].max()) + 30
        tx_max = int(np.where(tail_white)[1].max())
        tail_dark_roi = a & (yy >= ty_min) & (yy <= ty_max) & (xx <= tx_max) & (seeds == 0) & (lum < 95)
        # Keep dark tail tip connected to dilated tail_white
        tw_dil = cv2.dilate(tail_white.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (35, 35))) > 0
        ntd, ltd, std, _ = cv2.connectedComponentsWithStats(tail_dark_roi.astype(np.uint8), connectivity=8)
        for ti in range(1, ntd):
            cm = ltd == ti
            if np.any(cm & tw_dil) and int(std[ti, cv2.CC_STAT_LEFT]) < int(heel_l[0]) - 60:
                seeds[cm] = name_to_id["tail"]

    # Refine hand fingertips strictly via higher-contrast skin-island separation (separates fist fingers cleanly from tail & thigh_R!)
    # 1. Left fist fingertips & their bottom ink outline touching top edge of white tail -> reclaim to glove_L!
    gl_m = seeds == name_to_id["glove_L"]
    if np.any(gl_m):
        gy_m, gx_m = np.where(gl_m)
        gl_bot = int(gy_m.max())
        gl_x0, gl_x1 = int(gx_m.min()), int(gx_m.max())
        warm_skin_l = (
            a
            & (yy >= gl_bot - 18)
            & (yy <= gl_bot + 44)
            & (xx >= gl_x0 - 8)
            & (xx <= gl_x1 + 10)
            & (hsv[:, :, 0] <= 24)
            & (hsv[:, :, 1] >= 24)
            & (hsv[:, :, 2] >= 160)
            & ((rgb[:, :, 0].astype(np.int32) - rgb[:, :, 2].astype(np.int32)) >= 14)
        )
        seeds[warm_skin_l & (seeds == name_to_id["tail"])] = name_to_id["glove_L"]
        seeds[warm_skin_l & (seeds == 0)] = name_to_id["glove_L"]
        # Reclaim dark bottom fingertip outlines directly touching glove_L so tail top edge stays smooth!
        gl_now = seeds == name_to_id["glove_L"]
        gl_outline_zone = (cv2.dilate(gl_now.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (17, 17))) > 0) & (yy <= gl_bot + 48)
        seeds[gl_outline_zone & a & (lum < 125) & ((seeds == name_to_id["tail"]) | (seeds == 0))] = name_to_id["glove_L"]

    # 2. Right fist fingers touching right_thigh: separate skin islands using dark-brown outline threshold (lum < 115)
    gr_m = seeds == name_to_id["glove_R"]
    if np.any(gr_m):
        gy_r, gx_r = np.where(gr_m)
        gr_top, gr_bot = int(gy_r.min()), int(gy_r.max())
        gr_x0, gr_x1 = int(gx_r.min()), int(gx_r.max())
        hand_r_box = (
            (yy >= gr_top)
            & (yy <= gr_bot + 72)
            & (xx >= gr_x0 - 6)
            & (xx <= gr_x1 + 45)
        )
        # Fine skin islands inside right-hand zone separated by dark brown outline (lum >= 115)
        fine_skin_r = hand_r_box & a & (lum >= 115) & (hsv[:, :, 0] <= 24) & (hsv[:, :, 1] >= 22) & (hsv[:, :, 2] >= 170)
        nfr, lfr, sfr, cfr = cv2.connectedComponentsWithStats(fine_skin_r.astype(np.uint8), connectivity=4)
        for fi in range(1, nfr):
            fa = int(sfr[fi, cv2.CC_STAT_AREA])
            fx_i = int(sfr[fi, cv2.CC_STAT_LEFT])
            fy_i = int(sfr[fi, cv2.CC_STAT_TOP])
            # Fist fingers are small distinct skin cushions (< 3200 px) sitting right below glove_R cuff!
            if 40 <= fa <= 3200 and fy_i <= gr_bot + 42 and fx_i >= gr_x0 - 4:
                seeds[lfr == fi] = name_to_id["glove_R"]

    # Fill all dark outlines & anti-aliased boundary pixels via exact Voronoi on fg
    labels = _voronoi_fill_labels(seeds, fg)

    # Protect small crisp facial features from noise cleanup
    small_protect = [
        name_to_id[nm]
        for nm in ("mouth", "brow_L", "brow_R", "eye_L_lash", "eye_R_lash", "eye_L_iris", "eye_R_iris")
    ]
    labels = _clean_tiny_islands(labels, fg, min_area=30, protect_ids=small_protect)

    # Compute anatomical pivots & tips from the actual extracted masks (NO hardcoded coordinates!)
    def _mask_centroid(mid: int) -> Tuple[float, float]:
        ys_m, xs_m = np.where(labels == mid)
        if len(xs_m) == 0:
            return float(face_cx), float(chin_y)
        return float(xs_m.mean()), float(ys_m.mean())

    def _mask_bbox(mid: int) -> Tuple[int, int, int, int]:
        ys_m, xs_m = np.where(labels == mid)
        if len(xs_m) == 0:
            return 0, 0, 1, 1
        return int(xs_m.min()), int(ys_m.min()), int(xs_m.max()), int(ys_m.max())

    # Virtual skeletal anchor points computed from actual masks
    sh_x0, sh_y0, sh_x1, sh_y1 = _mask_bbox(name_to_id["shorts"])
    hips_pivot = [round(0.5 * (sh_x0 + sh_x1), 2), round(sh_y0 + 0.35 * (sh_y1 - sh_y0), 2)]
    torso_pivot = [hips_pivot[0], round(sh_y0 - 8.0, 2)]
    head_pivot = [round(face_cx, 2), round(chin_y + 16.0, 2)]

    # Compute per-layer pivot & tip geometrically from each layer's true mask
    layers_meta: List[Dict[str, Any]] = []
    for idx, ldef in enumerate(layer_defs, 1):
        nm = ldef["name"]
        m = labels == idx
        px_count = int(m.sum())
        x0, y0, x1, y1 = _mask_bbox(idx)
        cx_m, cy_m = _mask_centroid(idx)

        # Anatomically meaningful pivot placement per part type
        if nm == "ear_L":
            # Ear root at inner-bottom base of ear
            pivot = [round(x0 + 0.60 * (x1 - x0), 2), round(y1 - 0.14 * (y1 - y0), 2)]
            tip = [round(frame["ear_l_peak"][0], 2), round(frame["ear_l_peak"][1] + 10.0, 2)]
        elif nm == "ear_R":
            pivot = [round(x0 + 0.36 * (x1 - x0), 2), round(y1 - 0.14 * (y1 - y0), 2)]
            tip = [round(frame["ear_r_peak"][0], 2), round(frame["ear_r_peak"][1] + 10.0, 2)]
        elif nm in ("hair_front", "hair_back", "hair_side_L", "hair_side_R"):
            pivot = [round(cx_m, 2), round(y0 + 0.12 * (y1 - y0), 2)]
            tip = [round(cx_m, 2), round(y1 - 0.08 * (y1 - y0), 2)]
        elif nm in ("face_base", "mouth", "eye_L_iris", "eye_L_lash", "eye_R_iris", "eye_R_lash", "brow_L", "brow_R"):
            pivot = list(head_pivot) if nm == "face_base" else [round(cx_m, 2), round(cy_m, 2)]
            tip = [round(cx_m, 2), round(y0 + 0.20 * (y1 - y0), 2)] if nm == "face_base" else [round(cx_m, 2), round(y0, 2)]
        elif nm == "scarf_neck":
            pivot = [round(face_cx, 2), round(y0 + 0.30 * (y1 - y0), 2)]
            tip = [round(cx_m, 2), round(y1 - 0.15 * (y1 - y0), 2)]
        elif nm == "scarf_tail":
            # Attached at top-right root behind neck scarf, flows down-left
            pivot = [round(x1 - 0.12 * (x1 - x0), 2), round(y0 + 0.14 * (y1 - y0), 2)]
            tip = [round(x0 + 0.15 * (x1 - x0), 2), round(y1 - 0.12 * (y1 - y0), 2)]
        elif nm == "sleeve_L":
            # Shoulder pivot at top-right corner of left sleeve!
            pivot = [round(x1 - 0.18 * (x1 - x0), 2), round(y0 + 0.22 * (y1 - y0), 2)]
            tip = [round(x0 + 0.35 * (x1 - x0), 2), round(y1 - 0.05 * (y1 - y0), 2)]
        elif nm == "forearm_L":
            # Elbow pivot at top center of left forearm!
            pivot = [round(cx_m + 0.08 * (x1 - x0), 2), round(y0 + 0.08 * (y1 - y0), 2)]
            tip = [round(cx_m - 0.08 * (x1 - x0), 2), round(y1 - 0.06 * (y1 - y0), 2)]
        elif nm == "glove_L":
            # Wrist pivot at top center of left glove!
            pivot = [round(x0 + 0.56 * (x1 - x0), 2), round(y0 + 0.10 * (y1 - y0), 2)]
            tip = [round(x0 + 0.42 * (x1 - x0), 2), round(y1 - 0.10 * (y1 - y0), 2)]
        elif nm == "sleeve_R":
            pivot = [round(x0 + 0.22 * (x1 - x0), 2), round(y0 + 0.20 * (y1 - y0), 2)]
            tip = [round(x1 - 0.25 * (x1 - x0), 2), round(y1 - 0.08 * (y1 - y0), 2)]
        elif nm == "forearm_R":
            pivot = [round(cx_m, 2), round(y0 + 0.10 * (y1 - y0), 2)]
            tip = [round(cx_m, 2), round(y1 - 0.08 * (y1 - y0), 2)]
        elif nm == "glove_R":
            pivot = [round(x0 + 0.38 * (x1 - x0), 2), round(y0 + 0.12 * (y1 - y0), 2)]
            tip = [round(x1 - 0.22 * (x1 - x0), 2), round(y1 - 0.12 * (y1 - y0), 2)]
        elif nm in ("jacket_flap_L", "jacket_flap_R"):
            pivot = [round(cx_m, 2), round(y0 + 0.10 * (y1 - y0), 2)]
            tip = [round(cx_m, 2), round(y1 - 0.08 * (y1 - y0), 2)]
        elif nm in ("shirt_inner", "shorts", "belt", "pouch"):
            pivot = list(torso_pivot) if nm == "shirt_inner" else list(hips_pivot)
            tip = [round(cx_m, 2), round(y0 + 0.25 * (y1 - y0), 2)]
        elif nm in ("thigh_L", "thigh_R", "thigh_strap_L"):
            pivot = [round(cx_m, 2), round(y0 + 0.08 * (y1 - y0), 2)]
            tip = [round(cx_m, 2), round(y1 - 0.06 * (y1 - y0), 2)]
        elif nm in ("shin_L", "shin_R"):
            pivot = [round(cx_m, 2), round(y0 + 0.06 * (y1 - y0), 2)]
            tip = [round(cx_m, 2), round(y1 - 0.05 * (y1 - y0), 2)]
        elif nm == "boot_L":
            pivot = [round(float(heel_l[0]), 2), round(float(heel_l[1]), 2)]
            tip = [round(cx_m, 2), round(y0 + 0.15 * (y1 - y0), 2)]
        elif nm == "boot_R":
            pivot = [round(float(heel_r[0]), 2), round(float(heel_r[1]), 2)]
            tip = [round(cx_m, 2), round(y0 + 0.15 * (y1 - y0), 2)]
        elif nm == "tail":
            # Root at rightmost edge of tail (tucked behind hip/thigh), tip at far-left dark tip!
            pivot = [round(x1 - 0.06 * (x1 - x0), 2), round(y0 + 0.48 * (y1 - y0), 2)]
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
            "needs_review": bool(ldef["review"] or px_count < 30),
            "pixels": px_count,
            "bbox_xyxy": [x0, y0, x1, y1],
            "pivot": pivot,
            "tip": tip,
        })

    anchors = {
        "hips": hips_pivot,
        "torso": torso_pivot,
        "head": head_pivot,
        "eye_boxes_full": eye_boxes_full,
    }
    return labels, layers_meta, anchors


# ---------------------------------------------------------------------------
# 4. Bounded Occlusion Patches (Behind Ears, Eyes, Hair, Left Arm, Scarf, Tail)
# ---------------------------------------------------------------------------


def _inpaint_region_clean(
    base_rgba: np.ndarray,
    donor_mask: np.ndarray,
    target_mask: np.ndarray,
    feather_px: float = 3.0,
) -> np.ndarray:
    """Fill `target_mask` smoothly from nearby `donor_mask` pixels without bleeding external colors."""
    h, w = base_rgba.shape[:2]
    out = np.zeros((h, w, 4), dtype=np.uint8)
    if not np.any(donor_mask) or not np.any(target_mask):
        return out
    _, idx = cv2.distanceTransformWithLabels(
        (~donor_mask).astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL
    )
    filled = base_rgba[donor_mask, :3][idx - 1].astype(np.float32)
    # Smooth color field inside target area only
    smooth = cv2.GaussianBlur(filled, (0, 0), sigmaX=5.0, sigmaY=5.0)
    # Blend smoothly across donor->target boundary
    dt_t = cv2.distanceTransform(target_mask.astype(np.uint8), cv2.DIST_L2, 3)
    alpha = np.clip(dt_t / max(1.0, feather_px), 0.0, 1.0) * 255.0
    out[target_mask, :3] = np.clip(np.rint(smooth[target_mask]), 0, 255).astype(np.uint8)
    out[target_mask, 3] = np.clip(np.rint(alpha[target_mask]), 0, 255).astype(np.uint8)
    return out


def _build_occlusion_patches_A(
    rgba: np.ndarray,
    labels: np.ndarray,
    layers_meta: List[Dict[str, Any]],
    frame: Dict[str, Any],
    anchors: Dict[str, Any],
    patches_dir: Path,
) -> List[Dict[str, Any]]:
    """Build bounded occlusion patches behind ears, eyes, hair, waving arm, scarf & tail root."""
    patches_dir.mkdir(parents=True, exist_ok=True)
    h, w = rgba.shape[:2]
    id_of = {m["name"]: m["id"] for m in layers_meta}
    lum = rgba[:, :, 0] * 0.299 + rgba[:, :, 1] * 0.587 + rgba[:, :, 2] * 0.114
    a = rgba[:, :, 3] >= 128
    yy, xx = np.indices((h, w))

    patches_manifest: List[Dict[str, Any]] = []

    def _save_patch(name: str, patch_rgba: np.ndarray, attached_to: str, z: int, reason: str, source_kind: str = "reconstructed_patch") -> None:
        p = patches_dir / f"{name}.png"
        Image.fromarray(patch_rgba, mode="RGBA").save(p, compress_level=2)
        patches_manifest.append({
            "name": name,
            "file": f"patches/{name}.png",
            "attached_to": attached_to,
            "z": z,
            "pixels": int((patch_rgba[:, :, 3] > 0).sum()),
            "source_kind": source_kind,
            "reason": reason,
            "sha256": sha256_file(p),
        })

    # 1. Clean face skin patch behind both eyes (`face_under_eyes`) — essential for clean closed-eye blink!
    # Sample ONLY bright unshadowed cheek/mid-face skin (lum > 225, below bangs shadow) so upper eyelid is spotless!
    face_skin_clean = (labels == id_of["face_base"]) & (lum > 222) & (rgba[:, :, 0] > 235) & a
    if int(face_skin_clean.sum()) < 200:
        face_skin_clean = (labels == id_of["face_base"]) & (lum > 180) & a
    eye_cover = np.zeros((h, w), dtype=bool)
    for nm in ("eye_L_iris", "eye_L_lash", "eye_R_iris", "eye_R_lash"):
        eye_cover |= (labels == id_of[nm])
    eye_target = cv2.dilate(eye_cover.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))) > 0
    face_hull = cv2.morphologyEx((face_skin_clean | eye_cover | (labels == id_of["face_base"])).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((25, 25), np.uint8)) > 0
    eye_target &= face_hull
    # Smooth linear-gradient skin synthesis across eye sockets (zero gray bangs-shadow blotches!)
    patch_under_eyes = np.zeros((h, w, 4), dtype=np.uint8)
    clean_rgb = np.median(rgba[face_skin_clean, :3], axis=0).astype(np.float32)
    # Subtle warm blush near lower cheek, spotless pale peach across upper lid
    patch_under_eyes[eye_target, :3] = np.clip(np.rint(clean_rgb), 0, 255).astype(np.uint8)
    dt_e = cv2.distanceTransform(eye_target.astype(np.uint8), cv2.DIST_L2, 3)
    patch_under_eyes[eye_target, 3] = np.clip(np.rint(np.clip(dt_e[eye_target] / 2.5, 0.0, 1.0) * 255.0), 0, 255).astype(np.uint8)
    patch_under_eyes[eye_cover, 3] = 255
    _save_patch(
        "face_under_eyes",
        patch_under_eyes,
        attached_to="face_base",
        z=81,
        reason="Spotless unshadowed skin base behind both eyes for half/closed blink states (zero pupil bleed)",
    )

    # 2. Crown hair patch behind left & right ear roots (`head_behind_ears`)
    hair_front_clean = (labels == id_of["hair_front"]) & (lum > 165) & a
    ear_union = (labels == id_of["ear_L"]) | (labels == id_of["ear_R"])
    # Bounded 36 px band up into the ear bases from the crown hair line
    hf_dil = cv2.dilate((labels == id_of["hair_front"]).astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (75, 75))) > 0
    behind_ears_target = ear_union & hf_dil
    patch_behind_ears = _inpaint_region_clean(rgba, hair_front_clean, behind_ears_target, feather_px=4.0)
    _save_patch(
        "head_behind_ears",
        patch_behind_ears,
        attached_to="hair_front",
        z=73,
        reason="Bounded crown hair fill behind ear roots so ear twitch never opens gaps",
    )

    # 3. Cheek & forehead skin behind hair_front / hair_side locks (`face_behind_hair`)
    hair_sides = (labels == id_of["hair_front"]) | (labels == id_of["hair_side_L"]) | (labels == id_of["hair_side_R"])
    face_dil = cv2.dilate(face_skin_clean.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (45, 45))) > 0
    behind_hair_target = hair_sides & face_dil & (yy >= int(frame["eye_mid"][1] - frame["eye_span"] * 0.75)) & (yy <= int(frame["chin_y"] + 8))
    patch_behind_hair = _inpaint_region_clean(rgba, face_skin_clean, behind_hair_target, feather_px=5.0)
    _save_patch(
        "face_behind_hair",
        patch_behind_hair,
        attached_to="face_base",
        z=79,
        reason="Bounded face skin margin behind bangs and side locks during head tilt & hair sway",
    )

    # 4. Neck behind red scarf (`neck_behind_scarf`)
    scarf_m = labels == id_of["scarf_neck"]
    fx, fy, fw, fh = frame["face_bbox"]
    neck_w = int(round(fw * 0.28))
    neck_cx = int(round(frame["face_cx"] - fw * 0.04))
    neck_box = (
        (xx >= neck_cx - neck_w // 2)
        & (xx <= neck_cx + neck_w // 2)
        & (yy >= int(frame["chin_y"] - 14))
        & (yy <= int(frame["chin_y"] + frame["torso_h"] * 0.14))
    )
    neck_target = neck_box & (scarf_m | (labels == id_of["face_base"]))
    patch_neck = _inpaint_region_clean(rgba, face_skin_clean & (yy >= int(frame["chin_y"] - 45)), neck_target, feather_px=3.0)
    # Apply subtle chin shadow on neck for natural 2.5D depth
    nz_n = patch_neck[:, :, 3] > 0
    patch_neck[nz_n, :3] = np.clip(patch_neck[nz_n, :3].astype(np.float32) * 0.88, 0, 255).astype(np.uint8)
    _save_patch(
        "neck_behind_scarf",
        patch_neck,
        attached_to="torso",
        z=68,
        reason="Bounded anatomical neck hidden behind scarf_neck in rest pose (revealed softly on head tilt)",
    )

    # 5. Torso & jacket shoulder side strictly behind upper sleeve_L (`torso_behind_arm_L`)
    # Strictly bounded to the upper jacket shoulder seam (NEVER extends down along forearm/waist gap!)
    sl_m = labels == id_of["sleeve_L"]
    jfl_m = labels == id_of["jacket_flap_L"]
    jfl_ys = np.where(jfl_m)[0]
    jfl_bot = int(jfl_ys.max()) if len(jfl_ys) else int(frame["chin_y"] + frame["torso_h"] * 0.30)
    jfl_dil = cv2.dilate(jfl_m.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (33, 33))) > 0
    behind_arm_target = sl_m & jfl_dil & (yy <= jfl_bot - 8)
    donor_jacket = jfl_m & (lum > 36) & (lum < 85) & a
    patch_behind_arm = _inpaint_region_clean(rgba, donor_jacket, behind_arm_target, feather_px=4.0)
    _save_patch(
        "torso_behind_arm_L",
        patch_behind_arm,
        attached_to="jacket_flap_L",
        z=53,
        reason="Bounded jacket shoulder side behind upper sleeve_L (strictly above waist gap)",
    )

    # 6. Shoulder & upper chest behind scarf (`torso_behind_scarf`)
    shirt_clean = (labels == id_of["shirt_inner"]) & (lum > 185) & a
    shirt_dil = cv2.dilate(shirt_clean.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (55, 55))) > 0
    behind_scarf_target = scarf_m & shirt_dil
    patch_behind_scarf = _inpaint_region_clean(rgba, shirt_clean, behind_scarf_target, feather_px=4.0)
    _save_patch(
        "torso_behind_scarf",
        patch_behind_scarf,
        attached_to="shirt_inner",
        z=43,
        reason="Bounded inner-shirt collar extension behind scarf_neck during breathing & scarf lag",
    )

    # 7. Tail root tucked behind left hip / thigh (`tail_root`)
    tail_m = labels == id_of["tail"]
    tail_white_clean = tail_m & (lum > 185) & (rgba[:, :, 2] > 185) & a
    tail_dil = cv2.dilate(tail_m.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (85, 65))) > 0
    behind_hip_m = (labels == id_of["thigh_L"]) | (labels == id_of["thigh_strap_L"]) | (labels == id_of["shorts"])
    tail_root_target = behind_hip_m & tail_dil
    patch_tail_root = _inpaint_region_clean(rgba, tail_white_clean, tail_root_target, feather_px=4.0)
    _save_patch(
        "tail_root",
        patch_tail_root,
        attached_to="tail",
        z=7,
        reason="Bounded white-fur tail root extension tucked behind left thigh/shorts for smooth tail wagging",
    )

    # 8. Elbow & wrist joint cushions on waving left arm (`elbow_L_cushion`, `wrist_L_cushion`)
    forearm_clean = (labels == id_of["forearm_L"]) & (lum > 175) & a
    fl_dil = cv2.dilate((labels == id_of["forearm_L"]).astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (45, 45))) > 0
    elbow_target = (labels == id_of["sleeve_L"]) & fl_dil
    patch_elbow = _inpaint_region_clean(rgba, forearm_clean, elbow_target, feather_px=3.0)
    _save_patch(
        "elbow_L_cushion",
        patch_elbow,
        attached_to="forearm_L",
        z=61,
        reason="Skin arm extension tucked inside left sleeve cuff so elbow bend reveals zero gap",
    )

    wrist_target = (labels == id_of["glove_L"]) & fl_dil
    patch_wrist = _inpaint_region_clean(rgba, forearm_clean, wrist_target, feather_px=3.0)
    _save_patch(
        "wrist_L_cushion",
        patch_wrist,
        attached_to="forearm_L",
        z=63,
        reason="Skin wrist extension tucked inside left glove cuff so wrist wave reveals zero gap",
    )

    # 9. Seamless micro-bridges under hair & knee split boundaries (keeps layers_visible 100% disjoint, zero 1px seams in motion!)
    hair_all_m = (labels == id_of["hair_back"]) | (labels == id_of["hair_side_L"]) | (labels == id_of["hair_side_R"]) | (labels == id_of["hair_front"])
    hb_m = labels == id_of["hair_back"]
    hs_m = (labels == id_of["hair_side_L"]) | (labels == id_of["hair_side_R"]) | (labels == id_of["hair_front"])
    hair_seam_band = (
        (cv2.dilate(hb_m.astype(np.uint8), np.ones((15, 15), np.uint8)) > 0)
        & (cv2.dilate(hs_m.astype(np.uint8), np.ones((15, 15), np.uint8)) > 0)
        & hair_all_m
    )
    patch_hair_seam = _inpaint_region_clean(rgba, hair_all_m & (lum > 155) & a, hair_seam_band, feather_px=3.0)
    _save_patch(
        "hair_seam_bridge",
        patch_hair_seam,
        attached_to="head",
        z=4,
        reason="Bounded under-hair seam cushion preventing 1px subpixel hairline crack between hair_back and hair_side",
    )

    knee_band = np.zeros((h, w), dtype=bool)
    for t_nm, s_nm in (("thigh_L", "shin_L"), ("thigh_R", "shin_R")):
        tm = labels == id_of[t_nm]
        sm = labels == id_of[s_nm]
        kb = (cv2.dilate(tm.astype(np.uint8), np.ones((15, 15), np.uint8)) > 0) & (cv2.dilate(sm.astype(np.uint8), np.ones((15, 15), np.uint8)) > 0) & (tm | sm)
        knee_band |= kb
    leg_skin = ((labels == id_of["thigh_L"]) | (labels == id_of["shin_L"]) | (labels == id_of["thigh_R"]) | (labels == id_of["shin_R"])) & (lum > 175) & a
    patch_knee_seam = _inpaint_region_clean(rgba, leg_skin, knee_band, feather_px=2.5)
    _save_patch(
        "knee_seam_bridge",
        patch_knee_seam,
        attached_to="hips",
        z=23,
        reason="Bounded skin knee cushion preventing 1px subpixel hairline crack between thigh and shin",
    )

    return patches_manifest


# ---------------------------------------------------------------------------
# 5. Drawn Expressions: Blink (Half & Closed) and Waving Open/Mid Hand (4x SSAA)
# ---------------------------------------------------------------------------


def _draw_thick_antialiased_curve(
    canvas_rgba: np.ndarray,
    pts: Sequence[Tuple[float, float]],
    thickness_profile: Sequence[float],
    color_rgb: Tuple[int, int, int],
    ss: int = 4,
) -> None:
    """Draw a variable-width tapered anime eyelash curve onto `canvas_rgba` using 4x supersampling."""
    h, w = canvas_rgba.shape[:2]
    # Compute tight bounding box for fast high-res supersampling
    arr_p = np.asarray(pts, dtype=np.float32)
    max_t = float(max(thickness_profile)) + 4.0
    x0 = max(0, int(math.floor(arr_p[:, 0].min() - max_t)))
    y0 = max(0, int(math.floor(arr_p[:, 1].min() - max_t)))
    x1 = min(w, int(math.ceil(arr_p[:, 0].max() + max_t)))
    y1 = min(h, int(math.ceil(arr_p[:, 1].max() + max_t)))
    bw, bh = x1 - x0, y1 - y0
    if bw <= 0 or bh <= 0:
        return

    hi_a = np.zeros((bh * ss, bw * ss), dtype=np.uint8)
    for k in range(len(pts) - 1):
        p0 = pts[k]
        p1 = pts[k + 1]
        t0 = thickness_profile[k]
        t1 = thickness_profile[k + 1]
        steps = max(4, int(math.hypot(p1[0] - p0[0], p1[1] - p0[1]) * 2))
        for s in range(steps + 1):
            u = s / float(steps)
            cx = (p0[0] + (p1[0] - p0[0]) * u - x0) * ss
            cy = (p0[1] + (p1[1] - p0[1]) * u - y0) * ss
            rad = max(1, int(round(0.5 * (t0 + (t1 - t0) * u) * ss)))
            cv2.circle(hi_a, (int(round(cx)), int(round(cy))), rad, 255, -1, lineType=cv2.LINE_AA)

    alpha_down = cv2.resize(hi_a, (bw, bh), interpolation=cv2.INTER_AREA).astype(np.float32) / 255.0
    nz = alpha_down > 1e-3
    if not np.any(nz):
        return
    patch = canvas_rgba[y0:y1, x0:x1].astype(np.float32)
    as_ = alpha_down[nz, None]
    ad_ = patch[nz, 3:4] / 255.0
    out_a = as_ + ad_ * (1.0 - as_)
    col = np.array(color_rgb, dtype=np.float32)[None, :]
    out_rgb = (col * as_ + patch[nz, :3] * ad_ * (1.0 - as_)) / np.maximum(out_a, 1e-6)
    patch[nz, :3] = out_rgb
    patch[nz, 3:4] = out_a * 255.0
    canvas_rgba[y0:y1, x0:x1] = np.clip(np.rint(patch), 0, 255).astype(np.uint8)


def _bezier_samples(p0: np.ndarray, p1: np.ndarray, p2: np.ndarray, p3: np.ndarray, n: int = 32) -> List[Tuple[float, float]]:
    out: List[Tuple[float, float]] = []
    for i in range(n + 1):
        t = i / float(n)
        mt = 1.0 - t
        pt = (mt ** 3) * p0 + 3 * (mt ** 2) * t * p1 + 3 * mt * (t ** 2) * p2 + (t ** 3) * p3
        out.append((float(pt[0]), float(pt[1])))
    return out


def _build_eye_expressions(
    rgba: np.ndarray,
    labels: np.ndarray,
    layers_meta: List[Dict[str, Any]],
    frame: Dict[str, Any],
    patches_dir: Path,
    expr_dir: Path,
) -> Dict[str, Any]:
    """Generate open, half-closed, and fully-closed eye replacement sprites for L & R eyes.

    Closed eye has ZERO pupil/iris pixels, uses clean skin under-eye canvas + perspective-matched
    curved upper lash stroke sampled from the original character's ink color.
    """
    expr_dir.mkdir(parents=True, exist_ok=True)
    h, w = rgba.shape[:2]
    id_of = {m["name"]: m["id"] for m in layers_meta}
    under_eyes = np.asarray(Image.open(patches_dir / "face_under_eyes.png"))
    yy, xx = np.indices((h, w))

    # Extract true eyelash ink color from original lashes
    lash_all = (labels == id_of["eye_L_lash"]) | (labels == id_of["eye_R_lash"])
    if np.any(lash_all):
        ink_rgb = tuple(int(v) for v in np.percentile(rgba[lash_all, :3], 25, axis=0))
    else:
        ink_rgb = (46, 26, 26)
    crease_rgb = tuple(int(v) for v in np.clip(frame["face_skin_rgb"] * 0.72, 0, 255))

    eye_manifest: Dict[str, Any] = {}
    for side in ("L", "R"):
        m_iris = labels == id_of[f"eye_{side}_iris"]
        m_lash = labels == id_of[f"eye_{side}_lash"]
        m_eye = m_iris | m_lash
        ys_e, xs_e = np.where(m_eye)
        ex0, ex1 = float(xs_e.min()), float(xs_e.max())
        ey0, ey1 = float(ys_e.min()), float(ys_e.max())
        ew = max(12.0, ex1 - ex0)
        eh = max(12.0, ey1 - ey0)

        # 1. OPEN sprite: exact original eye (iris + lash)
        open_rgba = np.where(m_eye[:, :, None], rgba, 0)
        p_open = expr_dir / f"eye_{side}_open.png"
        Image.fromarray(open_rgba, mode="RGBA").save(p_open, compress_level=2)

        # 2. CLOSED sprite (drawn_extension): clean skin base covering full eye + curved perspective lash!
        # Gentle downward smile/relaxed blink curve matching 3/4 perspective of each eye:
        # Left eye (larger, closer to viewer): gently curved across [ex0+4 .. ex1-4]
        # Right eye (foreshortened, slightly tilted up on far right): shorter arc matching 3/4 angle
        closed_rgba = np.zeros((h, w, 4), dtype=np.uint8)
        # Copy clean under-eye skin strictly inside dilated eye cover so original open eye is 100% hidden
        eye_cover = cv2.dilate(m_eye.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))) > 0
        closed_rgba[eye_cover] = under_eyes[eye_cover]

        y_close = ey0 + 0.64 * eh
        if side == "L":
            p0 = np.array([ex0 + 0.05 * ew, y_close - 0.05 * eh], dtype=np.float32)
            p1 = np.array([ex0 + 0.32 * ew, y_close + 0.13 * eh], dtype=np.float32)
            p2 = np.array([ex0 + 0.72 * ew, y_close + 0.12 * eh], dtype=np.float32)
            p3 = np.array([ex1 - 0.04 * ew, y_close - 0.03 * eh], dtype=np.float32)
            # Subtle outer wing flick on screen-left corner matching original anime eye style
            w0 = np.array([ex0 - 0.02 * ew, y_close - 0.12 * eh], dtype=np.float32)
            w1 = np.array([ex0 + 0.08 * ew, y_close - 0.03 * eh], dtype=np.float32)
            pts_main = _bezier_samples(p0, p1, p2, p3, n=36)
            thick_main = [3.5 + 4.8 * math.sin(math.pi * i / 36.0) for i in range(37)]
            _draw_thick_antialiased_curve(closed_rgba, pts_main, thick_main, ink_rgb, ss=4)
            _draw_thick_antialiased_curve(closed_rgba, [tuple(w0), tuple(w1)], [2.4, 4.4], ink_rgb, ss=4)
            # Soft upper eyelid crease slightly above closed lash
            c_pts = _bezier_samples(
                p0 + [0.10 * ew, -0.22 * eh],
                p1 + [0.0, -0.26 * eh],
                p2 + [0.0, -0.25 * eh],
                p3 + [-0.08 * ew, -0.20 * eh],
                n=20,
            )
            _draw_thick_antialiased_curve(closed_rgba, c_pts, [1.6] * 21, crease_rgb, ss=4)
        else:
            p0 = np.array([ex0 + 0.05 * ew, y_close - 0.02 * eh], dtype=np.float32)
            p1 = np.array([ex0 + 0.34 * ew, y_close + 0.13 * eh], dtype=np.float32)
            p2 = np.array([ex0 + 0.72 * ew, y_close + 0.11 * eh], dtype=np.float32)
            p3 = np.array([ex1 - 0.04 * ew, y_close - 0.06 * eh], dtype=np.float32)
            pts_main = _bezier_samples(p0, p1, p2, p3, n=32)
            thick_main = [3.2 + 4.4 * math.sin(math.pi * i / 32.0) for i in range(33)]
            _draw_thick_antialiased_curve(closed_rgba, pts_main, thick_main, ink_rgb, ss=4)
            c_pts = _bezier_samples(
                p0 + [0.08 * ew, -0.20 * eh],
                p1 + [0.0, -0.24 * eh],
                p2 + [0.0, -0.24 * eh],
                p3 + [-0.06 * ew, -0.18 * eh],
                n=20,
            )
            _draw_thick_antialiased_curve(closed_rgba, c_pts, [1.5] * 21, crease_rgb, ss=4)

        p_closed = expr_dir / f"eye_{side}_closed.png"
        Image.fromarray(closed_rgba, mode="RGBA").save(p_closed, compress_level=2)

        # 3. HALF-CLOSED sprite (drawn_extension): upper lid lowered ~46% over iris with crisp curved lash!
        half_rgba = np.zeros((h, w, 4), dtype=np.uint8)
        half_rgba[eye_cover] = under_eyes[eye_cover]
        lid_y = ey0 + 0.44 * eh
        # Curve defining the lowered upper lid boundary
        lp0 = np.array([ex0 + 0.02 * ew, lid_y + 0.04 * eh], dtype=np.float32)
        lp1 = np.array([ex0 + 0.34 * ew, lid_y - 0.08 * eh], dtype=np.float32)
        lp2 = np.array([ex0 + 0.68 * ew, lid_y - 0.07 * eh], dtype=np.float32)
        lp3 = np.array([ex1 - 0.02 * ew, lid_y + 0.03 * eh], dtype=np.float32)
        pts_half = _bezier_samples(lp0, lp1, lp2, lp3, n=36)

        # Build mask strictly below the lowered eyelid curve to keep lower half of real open eye!
        lid_y_by_x = np.full(w, lid_y, dtype=np.float32)
        for px_f, py_f in pts_half:
            xi = int(np.clip(round(px_f), 0, w - 1))
            lid_y_by_x[xi] = py_f
        # Interpolate smoothly across ex0..ex1
        xs_k = np.array([p[0] for p in pts_half], dtype=np.float32)
        ys_k = np.array([p[1] for p in pts_half], dtype=np.float32)
        lid_curve_row = np.interp(np.arange(w, dtype=np.float32), xs_k, ys_k)
        below_lid = (yy.astype(np.float32) >= lid_curve_row[None, :]) & m_eye
        half_rgba[below_lid] = open_rgba[below_lid]
        # Draw crisp lowered upper lash along the lid curve
        thick_half = [4.0 + 6.0 * math.sin(math.pi * i / 36.0) for i in range(37)]
        _draw_thick_antialiased_curve(half_rgba, pts_half, thick_half, ink_rgb, ss=4)

        p_half = expr_dir / f"eye_{side}_half.png"
        Image.fromarray(half_rgba, mode="RGBA").save(p_half, compress_level=2)

        eye_manifest[f"eye_{side}"] = {
            "open": {"file": f"expressions/eye_{side}_open.png", "source_kind": "original_extracted", "sha256": sha256_file(p_open)},
            "half": {"file": f"expressions/eye_{side}_half.png", "source_kind": "drawn_extension", "sha256": sha256_file(p_half)},
            "closed": {"file": f"expressions/eye_{side}_closed.png", "source_kind": "drawn_extension", "sha256": sha256_file(p_closed)},
        }

    return eye_manifest


def _draw_fingerless_waving_hand(
    canvas_shape: Tuple[int, int],
    wrist_xy: Tuple[float, float],
    hand_scale: float,
    palette: Dict[str, Tuple[int, int, int]],
    openness: float,
) -> np.ndarray:
    """Render a crisp 4x-supersampled anime chibi fingerless-glove hand (openness=0.55 mid, 1.0 open wave).

    Colors (dark slate-blue glove, steel-gray cuff strap, warm skin fingers, thick dark-plum outline)
    are sampled directly from the character's actual `glove_L` and `forearm_L` pixels!
    Hand is drawn in local upright-wave orientation anchored cleanly at `wrist_xy` (matches glove_L pivot)
    so when the left arm raises and bends at elbow, the open palm faces the viewer naturally!
    """
    h, w = canvas_shape
    ss = 4
    # Local drawing box centered around wrist_xy (size ~ 2.5 * hand_scale)
    r_box = int(math.ceil(hand_scale * 1.65))
    wx, wy = float(wrist_xy[0]), float(wrist_xy[1])
    x0 = max(0, int(math.floor(wx - r_box)))
    y0 = max(0, int(math.floor(wy - r_box)))
    x1 = min(w, int(math.ceil(wx + r_box)))
    y1 = min(h, int(math.ceil(wy + r_box)))
    bw, bh = x1 - x0, y1 - y0

    hi = np.zeros((bh * ss, bw * ss, 4), dtype=np.uint8)
    # Local coordinate helper: u right (+X), v down (+Y) from wrist center in units of hand_scale
    # Note: In rest pose, forearm points down-left, so hand grows downward (+v) from wrist!
    # When shoulder rotates clockwise/up (+125 deg) & elbow bends, +v rotates to point UPWARD for waving!
    def P(u: float, v: float) -> Tuple[int, int]:
        px = (wx + u * hand_scale - x0) * ss
        py = (wy + v * hand_scale - y0) * ss
        return int(round(px)), int(round(py))

    def R(val: float) -> int:
        return max(1, int(round(val * hand_scale * ss)))

    def fill_capsule(p0: Tuple[float, float], p1: Tuple[float, float], rad: float, fill_rgb: Tuple[int, int, int], outline_rgb: Tuple[int, int, int], outline_w: float) -> None:
        a_pt = P(*p0)
        b_pt = P(*p1)
        r_out = R(rad + outline_w)
        r_in = R(rad)
        cv2.line(hi, a_pt, b_pt, (*outline_rgb, 255), thickness=r_out * 2, lineType=cv2.LINE_AA)
        cv2.line(hi, a_pt, b_pt, (*fill_rgb, 255), thickness=r_in * 2, lineType=cv2.LINE_AA)

    def fill_poly(pts_uv: Sequence[Tuple[float, float]], fill_rgb: Tuple[int, int, int], outline_rgb: Tuple[int, int, int], outline_w: float) -> None:
        pts_px = np.array([P(u, v) for u, v in pts_uv], dtype=np.int32)
        cv2.fillPoly(hi, [pts_px], (*fill_rgb, 255), lineType=cv2.LINE_AA)
        cv2.polylines(hi, [pts_px], True, (*outline_rgb, 255), thickness=max(2, R(outline_w)), lineType=cv2.LINE_AA)

    col_outline = palette["outline"]
    col_glove = palette["glove"]
    col_glove_hi = palette["glove_hi"]
    col_glove_sh = palette["glove_sh"]
    col_strap = palette["strap"]
    col_skin = palette["skin"]
    col_skin_sh = palette["skin_sh"]
    ow = 0.036  # ~4.5 px outline at 2K scale matching character lineart!

    # Spread factor smoothly scales between mid (0.55) and open wave (1.0)
    sp = float(openness)
    f_len = 0.30 + 0.14 * sp  # chibi proportional fingers (cute, sturdy, never spindly!)

    # 1. Draw 5 fingers (skin) extending outward from palm knuckle line (+v direction)
    # Thumb on inner (right, +u) side, index -> pinky spreading left (-u)
    fingers_spec = [
        # (base_u, base_v, tip_u, tip_v, radius)
        (0.26, 0.24, 0.44 + 0.14 * sp, 0.40 + 0.12 * sp, 0.072),                   # thumb
        (0.17, 0.46, 0.24 + 0.10 * sp, 0.46 + f_len * 0.92, 0.068),                # index
        (0.03, 0.49, 0.04 + 0.02 * sp, 0.49 + f_len * 1.02, 0.070),                # middle
        (-0.11, 0.47, -0.14 - 0.07 * sp, 0.47 + f_len * 0.94, 0.067),              # ring
        (-0.23, 0.42, -0.31 - 0.12 * sp, 0.42 + f_len * 0.78, 0.060),              # pinky
    ]
    # Draw outline pass first for all fingers so fingers merge cleanly without double inner borders
    for bu, bv, tu, tv, rad in fingers_spec:
        cv2.line(hi, P(bu, bv), P(tu, tv), (*col_outline, 255), thickness=R(rad + ow) * 2, lineType=cv2.LINE_AA)
    # Draw skin fill + subtle knuckle shade
    for bu, bv, tu, tv, rad in fingers_spec:
        cv2.line(hi, P(bu, bv), P(tu, tv), (*col_skin, 255), thickness=R(rad) * 2, lineType=cv2.LINE_AA)
        # Subtle warm shadow at finger base near glove opening
        mu = bu + 0.28 * (tu - bu)
        mv = bv + 0.28 * (tv - bv)
        cv2.line(hi, P(bu, bv), P(mu, mv), (*col_skin_sh, 255), thickness=R(rad * 0.85) * 2, lineType=cv2.LINE_AA)
        # Crisp line separating adjacent fingers at base
        cv2.line(hi, P(bu, bv), P(tu, tv), (*col_skin, 255), thickness=R(rad * 0.72) * 2, lineType=cv2.LINE_AA)

    # 2. Fingerless glove palm body (covers wrist to mid-knuckle, matches A's dark slate-blue glove!)
    palm_pts = [
        (-0.30, -0.02),
        (0.28, -0.02),
        (0.35, 0.22),
        (0.28, 0.48),
        (0.02, 0.53),
        (-0.26, 0.48),
        (-0.33, 0.24),
    ]
    fill_poly(palm_pts, col_glove, col_outline, ow)

    # Subtle highlight on left/outer side of glove + darker shade on right/inner side
    hi_pts = [(-0.27, 0.14), (-0.06, 0.14), (-0.08, 0.46), (-0.23, 0.43)]
    cv2.fillPoly(hi, [np.array([P(u, v) for u, v in hi_pts], dtype=np.int32)], (*col_glove_hi, 255), lineType=cv2.LINE_AA)
    sh_pts = [(0.12, 0.14), (0.30, 0.20), (0.25, 0.44), (0.10, 0.47)]
    cv2.fillPoly(hi, [np.array([P(u, v) for u, v in sh_pts], dtype=np.int32)], (*col_glove_sh, 255), lineType=cv2.LINE_AA)

    # Re-stroke palm contour crisply
    cv2.polylines(hi, [np.array([P(u, v) for u, v in palm_pts], dtype=np.int32)], True, (*col_outline, 255), thickness=max(2, R(ow)), lineType=cv2.LINE_AA)

    # 3. Steel-gray wrist cuff strap + metallic buckle detail matching original `glove_L`!
    cuff_pts = [(-0.32, -0.06), (0.30, -0.06), (0.32, 0.12), (-0.34, 0.12)]
    fill_poly(cuff_pts, col_glove, col_outline, ow)
    strap_pts = [(-0.31, -0.01), (0.18, -0.01), (0.18, 0.09), (-0.32, 0.09)]
    fill_poly(strap_pts, col_strap, col_outline, ow * 0.75)

    # Distinctive open-knuckle skin cutout window on back of A's fingerless glove!
    cut_pts = [(-0.18, 0.22), (0.14, 0.22), (0.16, 0.36), (-0.18, 0.36)]
    fill_poly(cut_pts, col_skin, col_outline, ow * 0.72)

    # Downsample 4x cleanly using premultiplied alpha so edges have zero dark fringing!
    hi_f = hi.astype(np.float32)
    hi_f[:, :, :3] *= hi_f[:, :, 3:4] / 255.0
    lo_f = cv2.resize(hi_f, (bw, bh), interpolation=cv2.INTER_AREA)
    lo_a = np.clip(lo_f[:, :, 3:4], 0.0, 255.0)
    lo_rgb = np.where(lo_a > 1e-3, lo_f[:, :, :3] / np.maximum(lo_a / 255.0, 1e-4), 0.0)
    lo = np.dstack([np.clip(np.rint(lo_rgb), 0, 255), np.clip(np.rint(lo_a), 0, 255)]).astype(np.uint8)

    out = np.zeros((h, w, 4), dtype=np.uint8)
    out[y0:y1, x0:x1] = lo
    return out


def _build_hand_expressions(
    rgba: np.ndarray,
    labels: np.ndarray,
    layers_meta: List[Dict[str, Any]],
    expr_dir: Path,
) -> Dict[str, Any]:
    """Build fist (original), mid-open (drawn), and open waving hand (drawn) sprites for glove_L."""
    expr_dir.mkdir(parents=True, exist_ok=True)
    h, w = rgba.shape[:2]
    id_of = {m["name"]: m["id"] for m in layers_meta}
    glove_meta = next(m for m in layers_meta if m["name"] == "glove_L")
    m_glove = labels == id_of["glove_L"]
    m_fore = labels == id_of["forearm_L"]

    # 1. Fist = exact original glove_L
    fist_rgba = np.where(m_glove[:, :, None], rgba, 0)
    p_fist = expr_dir / "hand_L_fist.png"
    Image.fromarray(fist_rgba, mode="RGBA").save(p_fist, compress_level=2)

    # Sample authentic palette directly from character A's own glove_L & forearm_L!
    lum = rgba[:, :, 0] * 0.299 + rgba[:, :, 1] * 0.587 + rgba[:, :, 2] * 0.114
    a = rgba[:, :, 3] >= 128
    glove_dark = m_glove & a & (lum >= 35) & (lum <= 72)
    glove_strap = m_glove & a & (lum >= 82) & (lum <= 135)
    skin_px = m_fore & a & (lum >= 180)
    outline_px = m_glove & a & (lum < 32)

    col_glove = tuple(int(v) for v in np.median(rgba[glove_dark, :3], axis=0)) if np.any(glove_dark) else (45, 43, 57)
    col_strap = tuple(int(v) for v in np.median(rgba[glove_strap, :3], axis=0)) if np.any(glove_strap) else (102, 99, 106)
    col_skin = tuple(int(v) for v in np.median(rgba[skin_px, :3], axis=0)) if np.any(skin_px) else (252, 231, 208)
    col_outline = tuple(int(v) for v in np.median(rgba[outline_px, :3], axis=0)) if np.any(outline_px) else (28, 18, 24)

    palette = {
        "glove": col_glove,
        "glove_hi": tuple(min(255, int(c + 16)) for c in col_glove),
        "glove_sh": tuple(max(0, int(c - 14)) for c in col_glove),
        "strap": col_strap,
        "skin": col_skin,
        "skin_sh": tuple(max(0, int(c * 0.88)) for c in col_skin),
        "outline": col_outline,
    }

    gx0, gy0, gx1, gy1 = glove_meta["bbox_xyxy"]
    hand_scale = max(85.0, float(max(gx1 - gx0, gy1 - gy0)) * 0.96)
    wrist_xy = (float(glove_meta["pivot"][0]), float(glove_meta["pivot"][1]))

    mid_rgba = _draw_fingerless_waving_hand((h, w), wrist_xy, hand_scale, palette, openness=0.52)
    open_rgba = _draw_fingerless_waving_hand((h, w), wrist_xy, hand_scale, palette, openness=1.0)

    p_mid = expr_dir / "hand_L_mid.png"
    p_open = expr_dir / "hand_L_open.png"
    Image.fromarray(mid_rgba, mode="RGBA").save(p_mid, compress_level=2)
    Image.fromarray(open_rgba, mode="RGBA").save(p_open, compress_level=2)

    return {
        "palette_sampled_from_A": palette,
        "wrist_pivot_xy": list(wrist_xy),
        "hand_scale_px": round(hand_scale, 2),
        "hand_L_fist": {"file": "expressions/hand_L_fist.png", "source_kind": "original_extracted", "sha256": sha256_file(p_fist)},
        "hand_L_mid": {"file": "expressions/hand_L_mid.png", "source_kind": "drawn_extension", "sha256": sha256_file(p_mid)},
        "hand_L_open": {"file": "expressions/hand_L_open.png", "source_kind": "drawn_extension", "sha256": sha256_file(p_open)},
    }


# ---------------------------------------------------------------------------
# 6. Visual Inspection Boards (Layers Board, Expressions Preview, Patches Preview)
# ---------------------------------------------------------------------------


def _render_layers_board(
    rgba_full: np.ndarray,
    items: Sequence[Tuple[str, Path, int, str]],
    out_path: Path,
    *,
    title: str,
    cols: int = 6,
) -> None:
    n = len(items)
    rows = max(1, math.ceil(n / float(cols)))
    tile_w, tile_h = 210, 250
    gap = 12
    pad = 24
    hdr = 66
    cw = pad * 2 + cols * tile_w + (cols - 1) * gap
    ch = hdr + rows * tile_h + (rows - 1) * gap + pad
    board = Image.new("RGB", (cw, ch), (11, 19, 32))
    draw = ImageDraw.Draw(board)
    f_title = _load_font(24, bold=True)
    f_idx = _load_font(14, bold=True)
    f_name = _load_font(15, bold=True)
    f_sub = _load_font(13, bold=False)

    draw.text((pad, 18), title, fill=(113, 239, 204), font=f_title)

    for i, (nm, fpath, px_count, src_kind) in enumerate(items):
        r, c = divmod(i, cols)
        x0 = pad + c * (tile_w + gap)
        y0 = hdr + r * (tile_h + gap)
        draw.rectangle((x0, y0, x0 + tile_w, y0 + tile_h), fill=(25, 38, 56), outline=(48, 66, 91), width=1)
        draw.text((x0 + 10, y0 + 8), f"{i + 1:02d}", fill=(113, 239, 204), font=f_idx)
        tag_col = (255, 194, 118) if "refined" in src_kind or "drawn" in src_kind else (150, 178, 210)
        draw.text((x0 + tile_w - 78, y0 + 8), src_kind[:10], fill=tag_col, font=f_sub)

        im_l = Image.open(fpath).convert("RGBA")
        bbox = im_l.getbbox()
        if bbox:
            crop = im_l.crop(bbox)
            # Fit inside 184x156 box
            scale = min(184.0 / max(1, crop.width), 156.0 / max(1, crop.height))
            nw = max(1, int(round(crop.width * scale)))
            nh = max(1, int(round(crop.height * scale)))
            resized = crop.resize((nw, nh), Image.Resampling.LANCZOS)
            px = x0 + (tile_w - nw) // 2
            py = y0 + 30 + (156 - nh) // 2
            board.paste(resized, (px, py), resized)

        draw.text((x0 + 10, y0 + 198), nm, fill=(242, 246, 252), font=f_name)
        draw.text((x0 + 10, y0 + 221), f"{px_count:,} px", fill=(170, 190, 214), font=f_sub)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    board.save(out_path, format="PNG")


def _render_expressions_preview(
    rgba: np.ndarray,
    labels: np.ndarray,
    layers_meta: List[Dict[str, Any]],
    frame: Dict[str, Any],
    expr_dir: Path,
    out_path: Path,
) -> None:
    """Create a crystal-clear close-up QA board showing blink states (open/half/closed) and hand states (fist/mid/open)."""
    id_of = {m["name"]: m["id"] for m in layers_meta}
    # Base face without eyes AND without hair_front/brows so hair_front renders cleanly OVER eyes (exact z-order!)
    eye_ids = {id_of["eye_L_iris"], id_of["eye_L_lash"], id_of["eye_R_iris"], id_of["eye_R_lash"]}
    over_eye_ids = {id_of["hair_front"], id_of["hair_side_L"], id_of["hair_side_R"], id_of["brow_L"], id_of["brow_R"]}
    base_under = rgba.copy()
    for eid in eye_ids | over_eye_ids:
        base_under[labels == eid] = 0
    over_layer = np.zeros_like(rgba)
    for oid in over_eye_ids:
        over_layer[labels == oid] = rgba[labels == oid]
    fx, fy, fw, fh = frame["face_bbox"]
    face_crop = (max(0, fx - 55), max(0, fy - 45), min(rgba.shape[1], fx + fw + 55), min(rgba.shape[0], fy + fh + 35))

    def _comp_face(state: str) -> Image.Image:
        base = Image.new("RGBA", (rgba.shape[1], rgba.shape[0]), (26, 32, 44, 255))
        base.alpha_composite(Image.fromarray(base_under, "RGBA"))
        for side in ("L", "R"):
            ex = Image.open(expr_dir / f"eye_{side}_{state}.png").convert("RGBA")
            base.alpha_composite(ex)
        base.alpha_composite(Image.fromarray(over_layer, "RGBA"))
        return base.crop(face_crop).convert("RGB").resize((300, 250), Image.Resampling.LANCZOS)

    # Hand close-up (glove_L + forearm_L context)
    g_meta = next(m for m in layers_meta if m["name"] == "glove_L")
    gx0, gy0, gx1, gy1 = g_meta["bbox_xyxy"]
    hand_crop = (max(0, gx0 - 65), max(0, gy0 - 55), min(rgba.shape[1], gx1 + 65), min(rgba.shape[0], gy1 + 85))
    arm_ctx = np.where((labels == id_of["forearm_L"])[:, :, None] | (labels == id_of["sleeve_L"])[:, :, None], rgba, 0)

    def _comp_hand(state: str) -> Image.Image:
        base = Image.new("RGBA", (rgba.shape[1], rgba.shape[0]), (26, 32, 44, 255))
        base.alpha_composite(Image.fromarray(arm_ctx, "RGBA"))
        hx = Image.open(expr_dir / f"hand_L_{state}.png").convert("RGBA")
        base.alpha_composite(hx)
        return base.crop(hand_crop).convert("RGB").resize((300, 300), Image.Resampling.LANCZOS)

    cw, ch = 980, 670
    sheet = Image.new("RGB", (cw, ch), (11, 19, 32))
    draw = ImageDraw.Draw(sheet)
    f_title = _load_font(22, bold=True)
    f_sub = _load_font(15, bold=True)
    draw.text((20, 14), "W02 · Kiểm tra biểu cảm mắt (chớp) và bàn tay vẫy chào (vẽ bổ sung 4x SSAA)", fill=(113, 239, 204), font=f_title)

    for i, (st, lbl) in enumerate([("open", "Mắt mở (gốc)"), ("half", "Khép nửa (vẽ bổ sung)"), ("closed", "Nhắm hoàn toàn (vẽ bổ sung)")]):
        x0 = 20 + i * 320
        draw.text((x0, 56), lbl, fill=(235, 242, 250), font=f_sub)
        sheet.paste(_comp_face(st), (x0, 82))
        draw.rectangle((x0, 82, x0 + 300, 332), outline=(64, 84, 112), width=1)

    for i, (st, lbl) in enumerate([("fist", "Nắm tay (gốc)"), ("mid", "Mở trung gian (vẽ bổ sung)"), ("open", "Xòe vẫy chào (vẽ bổ sung)")]):
        x0 = 20 + i * 320
        draw.text((x0, 344), lbl, fill=(255, 194, 118) if st != "fist" else (235, 242, 250), font=f_sub)
        sheet.paste(_comp_hand(st), (x0, 368))
        draw.rectangle((x0, 368, x0 + 300, 668), outline=(64, 84, 112), width=1)

    sheet.save(out_path, format="PNG")


# ---------------------------------------------------------------------------
# 7. Public Entrypoint: Run Full W02 on Character A
# ---------------------------------------------------------------------------


def run_w02_layers_and_patches(
    rgba_path: Path,
    w01_fig_meta: Dict[str, Any],
    char_out_dir: Path,
) -> Dict[str, Any]:
    """Run complete W02 pipeline for a character: auto_v0 -> refined layers_visible -> patches -> expressions."""
    char_out_dir = Path(char_out_dir).resolve()
    char_out_dir.mkdir(parents=True, exist_ok=True)

    rgba = np.asarray(Image.open(rgba_path).convert("RGBA"))
    frame = _compute_internal_frame(rgba, w01_fig_meta)

    # 1. Save first automatic pass BEFORE refinement
    auto_v0_meta = run_auto_v0_segmentation(rgba, frame, char_out_dir / "auto_v0")

    # 2. Refined detailed layer segmentation
    labels, layers_meta, anchors = _build_refined_layers_A(rgba, frame)
    vis_dir = char_out_dir / "layers_visible"
    vis_dir.mkdir(parents=True, exist_ok=True)

    # Save each visible layer PNG + verify 100% exclusive pixel coverage & zero color/alpha drift!
    accum_rgba = np.zeros_like(rgba, dtype=np.int32)
    overlap_cnt = np.zeros(rgba.shape[:2], dtype=np.int32)
    board_items: List[Tuple[str, Path, int, str]] = []

    for m_info in layers_meta:
        lid = m_info["id"]
        nm = m_info["name"]
        mask = labels == lid
        tex = np.where(mask[:, :, None], rgba, 0)
        lp = vis_dir / f"{nm}.png"
        Image.fromarray(tex, mode="RGBA").save(lp, compress_level=2)
        m_info["file"] = f"layers_visible/{nm}.png"
        m_info["sha256"] = sha256_file(lp)

        accum_rgba += tex.astype(np.int32)
        overlap_cnt += (tex[:, :, 3] > 0).astype(np.int32)
        board_items.append((nm, lp, m_info["pixels"], m_info["source_kind"]))

    fg_orig = rgba[:, :, 3] > 0
    fg_sum = overlap_cnt > 0
    missing_px = int((fg_orig & (~fg_sum)).sum())
    extra_px = int((fg_sum & (~fg_orig)).sum())
    overlap_px = int((overlap_cnt > 1).sum())
    rgb_diff_px = int(np.any(accum_rgba[:, :, :3] != rgba[:, :, :3], axis=2).sum())
    alpha_diff_px = int((accum_rgba[:, :, 3] != rgba[:, :, 3]).sum())
    if missing_px != 0 or extra_px != 0 or overlap_px != 0 or rgb_diff_px != 0 or alpha_diff_px != 0:
        raise RuntimeError(
            f"W02 visible layers coverage violation: missing={missing_px} extra={extra_px} "
            f"overlap={overlap_px} rgb_diff={rgb_diff_px} alpha_diff={alpha_diff_px}"
        )

    _render_layers_board(
        rgba,
        board_items,
        char_out_dir / "layers_visible_board.png",
        title=f"W02 · {len(layers_meta)} lớp nhìn thấy chi tiết mẫu A (0 thiếu · 0 trùng · gốc 2K)",
        cols=6,
    )

    # 3. Bounded occlusion patches
    patches_dir = char_out_dir / "patches"
    patches_meta = _build_occlusion_patches_A(rgba, labels, layers_meta, frame, anchors, patches_dir)
    _render_layers_board(
        rgba,
        [(pm["name"], char_out_dir / pm["file"], pm["pixels"], pm["source_kind"]) for pm in patches_meta],
        patches_dir / "patches_board.png",
        title=f"W02 · {len(patches_meta)} lớp phục dựng vùng bị che có giới hạn (tách riêng trong patches/)",
        cols=5,
    )

    # 4. Blink & waving-hand expressions
    expr_dir = char_out_dir / "expressions"
    eye_expr = _build_eye_expressions(rgba, labels, layers_meta, frame, patches_dir, expr_dir)
    hand_expr = _build_hand_expressions(rgba, labels, layers_meta, expr_dir)
    _render_expressions_preview(rgba, labels, layers_meta, frame, expr_dir, expr_dir / "expressions_preview.png")

    # 5. Corrections & provenance log (auto vs refined_boundary vs drawn_extension)
    corr_dir = char_out_dir / "corrections"
    corr_dir.mkdir(parents=True, exist_ok=True)
    corrections_doc = {
        "auto_v0_layer_count": auto_v0_meta["layer_count"],
        "refined_visible_layer_count": len(layers_meta),
        "auto_extracted_layers": [m["name"] for m in layers_meta if m["source_kind"] == "auto"],
        "refined_boundary_layers": [m["name"] for m in layers_meta if m["source_kind"] == "refined_boundary"],
        "reconstructed_occlusion_patches": [p["name"] for p in patches_meta],
        "drawn_extensions": [
            "expressions/eye_L_half.png",
            "expressions/eye_L_closed.png",
            "expressions/eye_R_half.png",
            "expressions/eye_R_closed.png",
            "expressions/hand_L_mid.png",
            "expressions/hand_L_open.png",
        ],
        "cross_AB_used": False,
        "notes_vi": [
            "Toàn bộ đường cắt được dẫn xuất từ mốc nội tại tự động (mắt, mặt, cằm, thung lũng đỉnh đầu, gót ủng, màu HSV và đảo nét vẽ) — không mã hóa cứng tọa độ mẫu.",
            "Cổ (neck) bị khăn đỏ che hoàn toàn ở tư thế nghỉ nên không tạo pixel nhìn thấy giả trong layers_visible/, mà được phục dựng riêng trong patches/neck_behind_scarf.png.",
            "Mắt nhắm/khép nửa và bàn tay vẫy mở/trung gian được vẽ bổ sung ở siêu lấy mẫu 4x SSAA đúng bảng màu trích từ chính ảnh A.",
        ],
    }
    (corr_dir / "corrections_manifest.json").write_text(json.dumps(corrections_doc, indent=2, ensure_ascii=False), encoding="utf-8")

    # Side-by-side comparison board: auto_v0 (11 coarse layers) vs refined (36 detailed layers)
    im_v0 = Image.open(char_out_dir / "auto_v0/auto_v0_board.png").convert("RGB")
    im_ref = Image.open(char_out_dir / "layers_visible_board.png").convert("RGB")
    tw_cmp = 960
    r0 = im_v0.resize((tw_cmp, int(round(im_v0.height * tw_cmp / im_v0.width))), Image.Resampling.LANCZOS)
    r1 = im_ref.resize((tw_cmp, int(round(im_ref.height * tw_cmp / im_ref.width))), Image.Resampling.LANCZOS)
    cmp_h = max(r0.height, r1.height) + 64
    cmp_img = Image.new("RGB", (tw_cmp * 2 + 24, cmp_h), (11, 19, 32))
    dr = ImageDraw.Draw(cmp_img)
    ft = _load_font(22, bold=True)
    dr.text((12, 16), "TRƯỚC HIỆU CHỈNH · Tự động lần 1 (auto_v0 · 11 lớp thô)", fill=(255, 194, 118), font=ft)
    dr.text((tw_cmp + 24, 16), f"SAU HIỆU CHỈNH · Phân tách chi tiết ({len(layers_meta)} lớp + 9 patch + 6 biểu cảm)", fill=(113, 239, 204), font=ft)
    cmp_img.paste(r0, (8, 56))
    cmp_img.paste(r1, (tw_cmp + 16, 56))
    cmp_img.save(corr_dir / "before_after_layers.png", format="PNG")

    w02_manifest = {
        "stage": "W02",
        "native_size_wh": [int(rgba.shape[1]), int(rgba.shape[0])],
        "coverage_verification": {
            "missing_px": missing_px,
            "extra_px": extra_px,
            "overlap_px": overlap_px,
            "rgb_diff_px": rgb_diff_px,
            "alpha_diff_px": alpha_diff_px,
            "exact_100pct_match": True,
        },
        "anchors": {
            "hips": anchors["hips"],
            "torso": anchors["torso"],
            "head": anchors["head"],
            "heel_L": [round(float(frame["heel_l"][0]), 2), round(float(frame["heel_l"][1]), 2)],
            "heel_R": [round(float(frame["heel_r"][0]), 2), round(float(frame["heel_r"][1]), 2)],
            "eye_L": [round(float(frame["eye_l"][0]), 2), round(float(frame["eye_l"][1]), 2)],
            "eye_R": [round(float(frame["eye_r"][0]), 2), round(float(frame["eye_r"][1]), 2)],
        },
        "auto_v0_layer_count": auto_v0_meta["layer_count"],
        "visible_layer_count": len(layers_meta),
        "patch_count": len(patches_meta),
        "layers_visible": layers_meta,
        "patches": patches_meta,
        "expressions": {
            "eyes": eye_expr,
            "hand_L": hand_expr,
        },
        "corrections": corrections_doc,
    }
    (char_out_dir / "w02_manifest.json").write_text(json.dumps(w02_manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    return w02_manifest
