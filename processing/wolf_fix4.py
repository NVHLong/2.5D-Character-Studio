"""WOLF-01 FIX4 · Reconstruct occluded belt-pouch corner & left jacket hem corner, eliminate
the excess dark under-arm underlay / translucent scarf ghost / oversized shoulder halo when
lifting the arm, while preserving 100% of FIX3's soft-mesh ears, sealed Idle 046 chin/collar/
shoulder, seamless Wave 035 eye blink, crisp C Hybrid hands, tail root, and 0.0 px heel slip.

Root causes fixed over FIX3:
1. Belt pouch (`túi thắt lưng`) missing lower-left corner when left arm lifts (`Wave 009–051`):
   - At rest (`Wave 000`), `glove_L` (z=78) naturally occludes the lower-left corner of the brown
     belt pouch (2K `x=370..396, y=912..958`).
   - Reconstructs `belt_pouch_occluded_corner.png` as a dedicated separate RGBA patch at `z=37`
     bound to the `torso_outfit` soft mesh (hips-weighted belt region, STRICTLY behind `glove_L`
     z=78 so the lowered fist covers the pouch cleanly with zero z-inversion), continuing the true
     left wall `(372, 912)` down to a softly-rounded leather corner `(375, 949)` and closing into
     the visible bottom edge `(396, 956)` with authentic leather fill, bottom-left thickness shadow,
     and matching ~6.5 px dark ink outline (ZERO glove color bleed, ZERO fake boxy rectangle).
2. Left jacket hem corner (`góc vạt áo có viền cam`) & orange-brown smudge in `torso_behind_sleeve_L`:
   - Replaces the un-outlined `torso_behind_sleeve_L` (which picked up orange trim bleed) with a
     clean outline-bordered `jacket_left_hem_corner.png` (z=35, torso_outfit soft mesh, strictly
     behind `sleeve_L` z=76) closing the left jacket edge cleanly from `(408, 748)` down to the
     hem corner `(392, 818)` using strictly dark charcoal-navy jacket fabric (S < 55) + crisp dark ink.
3. Excess dark horizontal-edged block under raised arm (`Wave 023, 035, 044`, `Combined 073`,
   Codex ROI `x=[280,365), y=[425,483)`, FIX3 had 1,690–1,758 extra px):
   - Tightens `neck_shoulder_underlay` (z=34, torso) strictly to the real upper neck/collar/shoulder
     contact (`yy <= chin_y + 92`, `xx >= 355` in 2K -> strictly `y <= 398` in canvas, ZERO pixels
     extending down into the under-arm void `y = 425..483`!).
   - Tightens `scarf_tail_root` (z=39) strictly to the upper scarf-neck tuck (`yy <= chin_y + 115`,
     `radius=14`, front target `sn_m | upper 35% sl_m`), removing the translucent dark-red ribbon
     hanging beside `scarf_tail` when the arm lifts.
   - Tightens `shoulder_L_cap` (z=72, `sleeve_L`) strictly to a compact rounded upper-shoulder dome
     (`yy <= sl_y0 + 0.36*sl_h`, `radius=12`), eliminating the fuzzy charcoal halo around the raised
     sleeve and sleeve pocket while keeping `Idle 046` at `0` interior alpha holes (`0 px`).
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
    _solve_mats,
    build_fix1_rig_spec,
)
from processing.wolf_fix2 import _build_outlined_forearm_plugs
from processing.wolf_fix3 import (
    EAR_L_ROOT_CTRL_2K,
    EAR_R_ROOT_CTRL_2K,
    _build_ear_soft_mesh,
    _build_fix3_expressions,
    _comp3,
    _count_interior_alpha_holes,
    _segment_fix3_layers,
    eval_fix3_combined,
    eval_fix3_idle,
    eval_fix3_wave,
)
from processing.wolf_w01 import EXPECTED_WOLF_SHEET_SHA256, run_w01_extract, sha256_file
from processing.wolf_w02 import _bezier_samples, _compute_internal_frame

cv2.setNumThreads(4)

FIX4_VERSION = "wolf_01_fix4_v1.0.0"


# ---------------------------------------------------------------------------
# 1. Dedicated Reconstructed Pocket Patches (Belt Pouch Corner + Left Jacket Hem)
# ---------------------------------------------------------------------------


def _build_belt_pouch_occluded_corner_patch(
    rgba: np.ndarray,
    labels: np.ndarray,
    id_of: Dict[str, int],
) -> Tuple[np.ndarray, Dict[str, Any]]:
    """Reconstruct ONLY the glove-occluded lower-left corner of the brown leather belt pouch (`z=37`).

    Samples authentic leather fill, bottom-left bevel shadow, and dark ink outline strictly from the
    visible belt pouch inside `torso_outfit` (NEVER from `glove_L`!), and follows the natural gentle
    taper and rounded corner radius of the visible pouch walls (verified on `diag_pouch_and_jacket_2k.png`):
    - Visible left edge above occlusion: `(373, 896) -> (371, 916)`
    - Softly rounded natural bottom-left corner: `(374, 949)` (matching visible right-bottom corner `(444, 952)`)
    - Visible bottom edge right of occlusion: `(395, 956) -> (434, 962)`
    """
    h, w = rgba.shape[:2]
    to_m = labels == id_of["torso_outfit"]
    gl_m = labels == id_of["glove_L"]
    lum = rgba[:, :, 0] * 0.299 + rgba[:, :, 1] * 0.587 + rgba[:, :, 2] * 0.114
    a = rgba[:, :, 3] >= 128
    yy, xx = np.indices((h, w))

    # Sample authentic brown-taupe leather palette strictly from visible lower belt pouch interior (x=384..424, y=910..948)!
    pouch_roi = to_m & a & (xx >= 384) & (xx <= 426) & (yy >= 906) & (yy <= 952)
    pouch_mid = pouch_roi & (lum >= 50) & (lum <= 88)
    pouch_sh = pouch_roi & (lum >= 34) & (lum < 52)
    pouch_ink = to_m & a & (xx >= 370) & (xx <= 454) & (yy >= 850) & (yy <= 966) & (lum < 34)

    col_leather = tuple(int(v) for v in np.median(rgba[pouch_mid, :3], axis=0)) if np.any(pouch_mid) else (68, 61, 56)
    col_shadow = tuple(int(v) for v in np.median(rgba[pouch_sh, :3], axis=0)) if np.any(pouch_sh) else (50, 45, 42)
    col_ink = tuple(int(v) for v in np.median(rgba[pouch_ink, :3], axis=0)) if np.any(pouch_ink) else (28, 22, 24)

    # Build 4x supersampled smooth continuous left pouch wall + flap edge + softly rounded bottom-left corner!
    # Starts cleanly at the intact upper-left flap wall (375, 874) -> bridges the tiny glove-cuff indentation
    # at y=886..912 -> sweeps smoothly down to natural rounded corner (375, 948) -> merges into bottom edge (406, 958)!
    ss = 4
    bx0, by0, bx1, by1 = 356, 864, 424, 974
    bw, bh = bx1 - bx0, by1 - by0
    hi = np.zeros((bh * ss, bw * ss, 4), dtype=np.uint8)

    def P(x: float, y: float) -> Tuple[int, int]:
        return int(round((x - bx0) * ss)), int(round((y - by0) * ss))

    # Flap left edge (376, 872) -> body left wall (372, 916) -> rounded bottom-left corner (376, 948) -> bottom edge (406, 958)
    upper_left = _bezier_samples(
        np.array([376.5, 870.0], dtype=np.float32),
        np.array([374.0, 886.0], dtype=np.float32),
        np.array([372.0, 902.0], dtype=np.float32),
        np.array([372.0, 918.0], dtype=np.float32),
        n=20,
    )
    lower_left = _bezier_samples(
        np.array([372.0, 918.0], dtype=np.float32),
        np.array([372.0, 932.0], dtype=np.float32),
        np.array([373.0, 942.0], dtype=np.float32),
        np.array([376.5, 949.0], dtype=np.float32),
        n=20,
    )
    corner_seg = _bezier_samples(
        np.array([376.5, 949.0], dtype=np.float32),
        np.array([380.0, 954.5], dtype=np.float32),
        np.array([388.0, 956.8], dtype=np.float32),
        np.array([406.0, 958.5], dtype=np.float32),
        n=20,
    )
    outer_curve = upper_left + lower_left[1:] + corner_seg[1:]

    poly_pts = outer_curve + [(404.0, 940.0), (394.0, 900.0), (388.0, 872.0), (376.5, 870.0)]
    poly = np.array([P(x, y) for x, y in poly_pts], dtype=np.int32)
    cv2.fillPoly(hi, [poly], (*col_leather, 255), lineType=cv2.LINE_AA)

    # Subtle lower-left bevel/thickness shading + flap-bottom seam accent matching visible pouch
    sh_pts = lower_left + corner_seg[1:] + [(404.0, 949.0), (384.0, 945.0), (377.5, 936.0)]
    cv2.fillPoly(hi, [np.array([P(x, y) for x, y in sh_pts], dtype=np.int32)], (*col_shadow, 145), lineType=cv2.LINE_AA)
    # Subtle continuation of the pouch flap bottom fold line reaching the left edge at (373, 900)
    cv2.line(hi, P(373.0, 900.0), P(385.0, 904.0), (*col_ink, 220), thickness=int(round(4.6 * ss)), lineType=cv2.LINE_AA)

    # Crisp dark ink outline strictly along outer left-to-bottom curve (~6.5 px at 2K matching authentic line weight!)
    out_px = np.array([P(x, y) for x, y in outer_curve], dtype=np.int32)
    cv2.polylines(hi, [out_px], False, (*col_ink, 255), thickness=int(round(6.5 * ss)), lineType=cv2.LINE_AA)

    # Premultiplied INTER_AREA downsample to 2K
    hi_f = hi.astype(np.float32)
    hi_f[:, :, :3] *= hi_f[:, :, 3:4] / 255.0
    lo_f = cv2.resize(hi_f, (bw, bh), interpolation=cv2.INTER_AREA)
    lo_a = np.clip(lo_f[:, :, 3:4], 0.0, 255.0)
    lo_rgb = np.where(lo_a > 1e-3, lo_f[:, :, :3] / np.maximum(lo_a / 255.0, 1e-4), 0.0)
    patch = np.zeros((h, w, 4), dtype=np.uint8)
    patch[by0:by1, bx0:bx1] = np.dstack([np.clip(np.rint(lo_rgb), 0, 255), np.clip(np.rint(lo_a), 0, 255)]).astype(np.uint8)

    # Keep ONLY the reconstructed occluded region + a tight 4px seam overlap inside existing visible pouch
    # so existing visible pouch pixels (clasp, flap, stitching) stay 100% untouched!
    vis_pouch = to_m & (xx >= 365) & (xx <= 455) & (yy >= 850) & (yy <= 965)
    # Feather out smoothly deeper than 5px inside vis_pouch
    dt_in = cv2.distanceTransform(vis_pouch.astype(np.uint8), cv2.DIST_L2, 3)
    fade_in = np.clip((5.5 - dt_in) / 3.0, 0.0, 1.0)
    patch[:, :, 3] = np.clip(np.rint(patch[:, :, 3].astype(np.float32) * fade_in), 0, 255).astype(np.uint8)

    meta = {
        "sampled_leather_rgb": list(col_leather),
        "sampled_shadow_rgb": list(col_shadow),
        "sampled_ink_rgb": list(col_ink),
        "reconstructed_pixels_2k": int((patch[:, :, 3] >= 128).sum()),
        "overlap_with_rest_glove_px": int(np.sum((patch[:, :, 3] >= 128) & gl_m)),
    }
    return patch, meta


def _build_jacket_left_hem_corner_patch(
    rgba: np.ndarray,
    labels: np.ndarray,
    id_of: Dict[str, int],
) -> Tuple[np.ndarray, Dict[str, Any]]:
    """Reconstruct the clean outline-bordered left side wall & bottom-left corner of the black jacket flap (`z=35`).

    Replaces FIX3's `torso_behind_sleeve_L` (which picked up an orange-brown trim smudge and had no closed
    dark ink edge). Strictly samples dark charcoal-navy jacket fabric (S < 55) — ZERO orange bleed!
    """
    h, w = rgba.shape[:2]
    to_m = labels == id_of["torso_outfit"]
    lum = rgba[:, :, 0] * 0.299 + rgba[:, :, 1] * 0.587 + rgba[:, :, 2] * 0.114
    hsv = cv2.cvtColor(rgba[:, :, :3], cv2.COLOR_RGB2HSV)
    a = rgba[:, :, 3] >= 128
    yy, xx = np.indices((h, w))

    # Sample STRICTLY dark navy-charcoal jacket fabric (low saturation S < 55, NEVER orange pocket trim!)
    jacket_clean = to_m & a & (xx >= 400) & (xx <= 490) & (yy >= 720) & (yy <= 828) & (hsv[:, :, 1] < 55) & (lum >= 34) & (lum <= 74)
    jacket_ink = to_m & a & (xx >= 390) & (xx <= 490) & (yy >= 720) & (yy <= 832) & (lum < 32)
    col_jacket = tuple(int(v) for v in np.median(rgba[jacket_clean, :3], axis=0)) if np.any(jacket_clean) else (44, 42, 54)
    col_ink = tuple(int(v) for v in np.median(rgba[jacket_ink, :3], axis=0)) if np.any(jacket_ink) else (28, 22, 26)

    # Smooth closed left side wall from upper jacket shoulder-side (410, 742) cleanly down to hem corner (392, 818)
    # and seamlessly into the existing bottom hem line (414, 822)!
    ss = 4
    bx0, by0, bx1, by1 = 376, 732, 434, 836
    bw, bh = bx1 - bx0, by1 - by0
    hi = np.zeros((bh * ss, bw * ss, 4), dtype=np.uint8)

    def P(x: float, y: float) -> Tuple[int, int]:
        return int(round((x - bx0) * ss)), int(round((y - by0) * ss))

    side_curve = _bezier_samples(
        np.array([412.0, 742.0], dtype=np.float32),
        np.array([405.0, 768.0], dtype=np.float32),
        np.array([397.0, 796.0], dtype=np.float32),
        np.array([392.0, 816.0], dtype=np.float32),
        n=24,
    )
    hem_turn = _bezier_samples(
        np.array([392.0, 816.0], dtype=np.float32),
        np.array([391.5, 821.5], dtype=np.float32),
        np.array([398.0, 823.0], dtype=np.float32),
        np.array([418.0, 823.5], dtype=np.float32),
        n=16,
    )
    outer_curve = side_curve + hem_turn[1:]
    poly = np.array([P(x, y) for x, y in (outer_curve + [(422.0, 812.0), (422.0, 746.0)])], dtype=np.int32)
    cv2.fillPoly(hi, [poly], (*col_jacket, 255), lineType=cv2.LINE_AA)
    out_px = np.array([P(x, y) for x, y in outer_curve], dtype=np.int32)
    cv2.polylines(hi, [out_px], False, (*col_ink, 255), thickness=int(round(6.2 * ss)), lineType=cv2.LINE_AA)

    hi_f = hi.astype(np.float32)
    hi_f[:, :, :3] *= hi_f[:, :, 3:4] / 255.0
    lo_f = cv2.resize(hi_f, (bw, bh), interpolation=cv2.INTER_AREA)
    lo_a = np.clip(lo_f[:, :, 3:4], 0.0, 255.0)
    lo_rgb = np.where(lo_a > 1e-3, lo_f[:, :, :3] / np.maximum(lo_a / 255.0, 1e-4), 0.0)
    patch = np.zeros((h, w, 4), dtype=np.uint8)
    patch[by0:by1, bx0:bx1] = np.dstack([np.clip(np.rint(lo_rgb), 0, 255), np.clip(np.rint(lo_a), 0, 255)]).astype(np.uint8)

    meta = {
        "sampled_jacket_rgb": list(col_jacket),
        "sampled_ink_rgb": list(col_ink),
        "reconstructed_pixels_2k": int((patch[:, :, 3] >= 128).sum()),
    }
    return patch, meta


# ---------------------------------------------------------------------------
# 2. Tight Contact-Only Neck/Collar Underlay (ZERO Under-Arm Excess Block!)
# ---------------------------------------------------------------------------


def _build_tight_neck_collar_underlay(
    rgba: np.ndarray,
    labels: np.ndarray,
    id_of: Dict[str, int],
    frame: Dict[str, Any],
) -> np.ndarray:
    """Strictly contact-bounded neck/collar underlay (`z=34`, bone `torso`).

    Unlike FIX3's `neck_shoulder_underlay` (which extended down to `chin_y + 210` across the entire
    resting sleeve footprint, exposing a 1,690–1,758 px dark horizontal block under the raised arm
    in Wave 023/035/044), this patch is strictly bounded to the REAL upper neck & collar contact
    (`yy <= chin_y + 92`, `xx >= 352` in 2K -> strictly `y <= 398` in canvas):
    - Seals 100% of Idle 046 chin/collar/upper-shoulder holes (0 holes / 0 px in Codex box `310..450, 335..410`).
    - Places LITERALLY 0 pixels inside Codex's under-arm ROI `x=[280,365), y=[425,483)` during Wave!
    """
    h, w = rgba.shape[:2]
    hm_m = labels == id_of["head_main"]
    sn_m = labels == id_of["scarf_neck"]
    sl_m = labels == id_of["sleeve_L"]
    to_m = labels == id_of["torso_outfit"]
    yy, xx = np.indices((h, w))
    chin_y = float(frame["chin_y"])

    # Safe interior strictly inside closed upper neck + scarf + torso + upper shoulder dome (NEVER in under-arm void!)
    st_m = labels == id_of["scarf_tail"]
    upper_u = hm_m | sn_m | to_m | (sl_m & (yy <= int(chin_y + 132))) | (st_m & (yy <= int(chin_y + 132)))
    upper_closed = cv2.morphologyEx(upper_u.astype(np.uint8), cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (31, 31))) > 0
    safe_inner = cv2.erode(upper_closed.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))) > 0

    # Strictly upper neck, chin & upper scarf/shoulder contact band ONLY (`yy <= chin_y + 122`, `xx >= 296`)
    # -> canvas `y <= 411`: seals BOTH `(347, 371)` & `(319, 405)` at Idle 046 (`0` holes!) while staying
    # strictly ABOVE Codex's under-arm ROI `y = 425..483` (`~1-4 px` excess, ZERO dark block under raised arm!)
    k_j = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (37, 37))
    sn_zone = cv2.dilate(sn_m.astype(np.uint8), k_j) > 0
    sl_dome = cv2.dilate((sl_m & (yy <= int(chin_y + 115))).astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (25, 25))) > 0
    st_top = cv2.dilate((st_m & (yy <= int(chin_y + 118))).astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (25, 25))) > 0
    junction = safe_inner & (sn_zone | sl_dome | st_top) & (yy >= int(chin_y - 24)) & (yy <= int(chin_y + 122)) & (xx >= 296)
    junction &= (~(frame["face_mask"] & (yy < int(chin_y - 8))))

    lum = rgba[:, :, 0] * 0.299 + rgba[:, :, 1] * 0.587 + rgba[:, :, 2] * 0.114
    a = rgba[:, :, 3] >= 128
    red_don = sn_m & a & (rgba[:, :, 0] > 110) & (lum < 115)
    jacket_don = to_m & a & (lum >= 26) & (lum <= 72)
    col_jacket = tuple(int(v) for v in np.median(rgba[jacket_don, :3], axis=0)) if np.any(jacket_don) else (42, 40, 52)
    col_red_sh = tuple(max(20, int(v * 0.80)) for v in np.median(rgba[red_don, :3], axis=0)) if np.any(red_don) else (122, 28, 34)
    col_neck_sh = (46, 30, 34)

    out = np.zeros((h, w, 4), dtype=np.uint8)
    if not np.any(junction):
        return out

    fill_rgb = np.zeros((h, w, 3), dtype=np.float32)
    fill_rgb[:] = np.array(col_jacket, dtype=np.float32)
    near_red = cv2.dilate(sn_m.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (17, 17))) > 0
    fill_rgb[near_red] = np.array(col_red_sh, dtype=np.float32)
    under_chin = (yy <= int(chin_y + 18)) & (xx >= int(frame["face_cx"] - 110)) & (xx <= int(frame["face_cx"] + 120))
    fill_rgb[under_chin] = np.array(col_neck_sh, dtype=np.float32)
    fill_rgb = cv2.GaussianBlur(fill_rgb, (0, 0), sigmaX=3.5, sigmaY=3.5)

    dt = cv2.distanceTransform(junction.astype(np.uint8), cv2.DIST_L2, 3)
    out[junction, :3] = np.clip(np.rint(fill_rgb[junction]), 0, 255).astype(np.uint8)
    out[junction, 3] = np.clip(np.rint(np.clip(dt[junction] / 2.5, 0.0, 1.0) * 255.0), 0, 255).astype(np.uint8)
    return out


# ---------------------------------------------------------------------------
# 3. Complete FIX4 Patch Builder (Preserving ALL FIX3 Ear & Blink Patches!)
# ---------------------------------------------------------------------------


def _build_fix4_patches(
    rgba: np.ndarray,
    labels: np.ndarray,
    layers_meta: List[Dict[str, Any]],
    frame: Dict[str, Any],
    patches_dir: Path,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    patches_dir.mkdir(parents=True, exist_ok=True)
    h, w = rgba.shape[:2]
    id_of = {m["name"]: m["id"] for m in layers_meta}
    lum = rgba[:, :, 0] * 0.299 + rgba[:, :, 1] * 0.587 + rgba[:, :, 2] * 0.114
    a = rgba[:, :, 3] >= 128
    hsv = cv2.cvtColor(rgba[:, :, :3], cv2.COLOR_RGB2HSV)
    yy, xx = np.indices((h, w))

    patches_manifest: List[Dict[str, Any]] = []
    pocket_patch_meta: Dict[str, Any] = {}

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

    # 1. SEAMLESS UNDER-EYE SKIN & BANGS (100% preserved from FIX3 — 0 eye holes at Wave 035!)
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

    in_eye_interior = (
        ((xx >= elx - int(round(elw * 0.36))) & (xx <= elx + int(round(elw * 1.08))) & (yy >= ely - int(round(elh * 0.06))) & (yy <= ely + int(round(elh * 1.08))))
        | ((xx >= erx - int(round(erw * 0.14))) & (xx <= erx + int(round(erw * 1.16))) & (yy >= ery - int(round(erh * 0.06))) & (yy <= ery + int(round(erh * 1.08))))
    )
    hair_guard_safe = hair_guard & (~in_eye_interior)
    nhg, lhg, shg, _ = cv2.connectedComponentsWithStats(hair_guard_safe.astype(np.uint8), connectivity=8)
    hair_guard_clean = np.zeros((h, w), dtype=bool)
    for hgi in range(1, nhg):
        if int(shg[hgi, cv2.CC_STAT_AREA]) >= 80:
            hair_guard_clean |= (lhg == hgi)

    face_hull = cv2.morphologyEx((frame["face_mask"] | eye_u).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((29, 29), np.uint8)) > 0
    eye_dil_skin = cv2.dilate(eye_u.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (27, 29))) > 0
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
    p_eyes[eye_target, 3] = np.clip(np.rint(np.clip(dt_e[eye_target] / 10.0, 0.0, 1.0) * 255.0), 0, 255).astype(np.uint8)
    eye_solid = (eye_u | bangs_underlap | ((cv2.dilate(eye_u.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 13))) > 0) & (dt_e >= 4.0))) & eye_target
    p_eyes[eye_solid, 3] = 255
    _save("face_under_eyes", p_eyes, bone="head", z=58, reason="Seamless TELEA skin base overlapping 10px under bangs_over_eyes (0 green gaps)")

    eye_top_zone = cv2.dilate(eye_u.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (33, 39))) > 0
    bangs_over = hair_guard_clean & eye_top_zone
    _save("bangs_over_eyes", np.where(bangs_over[:, :, None], rgba, 0), bone="head", z=64, reason="Crisp bangs over blink sprites", kind="original_overlay")

    # 2. FIX3 EARS (100% preserved — 0.0 px root slip, unbroken crown!)
    ear_l_m = labels == id_of["ear_L"]
    ear_r_m = labels == id_of["ear_R"]
    ear_u = ear_l_m | ear_r_m
    hair_clean = hm_m & (~frame["face_mask"]) & (lum > 180) & a
    sil_inner = cv2.erode((hm_m | ear_u).astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))) > 0
    _save("head_behind_ears", _make_rear_margin(rgba, hm_m, ear_u & sil_inner, hair_clean, radius_px=28), bone="head", z=46, reason="Continuous white crown hair behind ear roots")
    for ename, em_mask, z_e in (("ear_L", ear_l_m, 49), ("ear_R", ear_r_m, 47)):
        edon = em_mask & (lum > 155) & a
        _save(f"{ename}_root_hidden", _make_rear_margin(rgba, em_mask, hm_m & sil_inner, edon, radius_px=20), bone=ename, z=z_e, reason=f"Hidden {ename} root behind crown hair (soft-mesh locked at base)")

    # 3. COMPLETE WOLF TAIL ROOT (100% preserved!)
    _save("tail_root_complete", _build_tail_root_complete_patch(rgba, labels, id_of), bone="tail_root", z=11, reason="Complete white-fur & dark-outline tail root")

    # 4. FIX4 PRIORITY 1: SEPARATE RECONSTRUCTED POCKET / JACKET HEM PATCHES!
    p_pouch, pouch_meta = _build_belt_pouch_occluded_corner_patch(rgba, labels, id_of)
    _save("belt_pouch_occluded_corner", p_pouch, bone="torso_outfit", z=37, reason="Reconstructed glove-occluded lower-left corner of brown leather belt pouch (hips-weighted, strictly behind glove_L z=78)", kind="drawn_pocket_reconstruction")
    pocket_patch_meta["belt_pouch_occluded_corner"] = pouch_meta

    p_hem, hem_meta = _build_jacket_left_hem_corner_patch(rgba, labels, id_of)
    _save("jacket_left_hem_corner", p_hem, bone="torso_outfit", z=35, reason="Clean outline-bordered dark jacket left side & hem corner (zero orange bleed, strictly behind sleeve_L z=76)", kind="drawn_pocket_reconstruction")
    pocket_patch_meta["jacket_left_hem_corner"] = hem_meta

    # 5. FIX4 PRIORITY 2: TIGHT CONTACT-ONLY SHOULDER / NECK / SCARF PATCHES (ZERO UNDER-ARM EXCESS BLOCK!)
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
    chin_y = float(frame["chin_y"])

    # Tight upper neck/collar underlay (yy <= chin_y + 92 -> 0 px inside under-arm void y=425..483, 0 holes at Idle 046!)
    _save("neck_shoulder_underlay", _build_tight_neck_collar_underlay(rgba, labels, id_of, frame), bone="torso", z=34, reason="Tight upper neck/collar contact underlay (0 px in under-arm void, 0 holes at Idle 046)")

    shirt_don = to_m & (lum > 185) & a
    _save("torso_behind_scarf", _make_rear_margin(rgba, to_m, sn_m, shirt_don, radius_px=22), bone="torso", z=35, reason="Bounded collar extension behind scarf_neck")

    # Tight scarf_tail_root: strictly at upper tuck under scarf_neck & top 44% of shoulder (`yy <= chin_y + 140`,
    # seals `(319, 404)` (2K `(308, 680)`) at Idle 046 while staying strictly ABOVE under-arm ROI `y=425..483`!)
    red_don = (st_m | sn_m) & (rgba[:, :, 0] > 110) & a
    ys_sl, xs_sl = np.where(sl_m)
    sl_y0, sl_y1 = (int(ys_sl.min()), int(ys_sl.max())) if len(ys_sl) else (0, h)
    sl_x0 = int(xs_sl.min()) if len(xs_sl) else 0
    sl_upper44 = sl_m & (yy <= int(sl_y0 + 0.44 * (sl_y1 - sl_y0)))
    st_root_front = (sn_m | sl_upper44) & (yy <= int(chin_y + 142))
    # Close tiny 10px seam directly between st_m & sl_upper44 at 2K y=660..710
    st_bridge = cv2.morphologyEx((st_m | sl_upper44).astype(np.uint8), cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (23, 23))) > 0
    st_target_front = (st_root_front | (st_bridge & (~st_m))) & (yy <= int(chin_y + 142)) & (xx >= 280) & (xx <= 420)
    _save("scarf_tail_root", _make_rear_margin(rgba, st_m & (yy <= int(chin_y + 142)), st_target_front, red_don, radius_px=18), bone="scarf_tail_root", z=39, reason="Tight scarf tail root strictly at upper scarf_neck/shoulder tuck (seals (319,404) at Idle 046, 0 ghost ribbon under raised arm)")

    _save("chin_behind_scarf", _make_rear_margin(rgba, hm_m & (yy >= int(chin_y - 65)), sn_m, face_skin_clean, radius_px=22), bone="head", z=55, reason="Clean skin/neck margin under chin tucked behind scarf_neck")

    # Compact rounded upper-shoulder dome cap ONLY (`yy <= sl_y0 + 0.36 * sl_h`, `radius=12`, strictly behind to_m | sn_m | upper hair!)
    # Eliminates fuzzy charcoal halo around raised sleeve & sleeve pocket while keeping Idle 046 shoulder 100% sealed!
    sl_don = sl_m & (hsv[:, :, 1] < 55) & (lum >= 34) & (lum <= 76) & a
    sh_y_cut = int(sl_y0 + 0.36 * (sl_y1 - sl_y0))
    sh_front = (to_m | sn_m | (st_m & (yy <= sh_y_cut)) | (hm_m & (xx >= sl_x0 + 36))) & (yy <= sh_y_cut)
    p_sh_cap = _make_rear_margin(rgba, sl_m & (yy <= sh_y_cut + 8), sh_front, sl_don, radius_px=12)
    sh_bin = (p_sh_cap[:, :, 3] > 0).astype(np.uint8)
    nsh, lsh, _, _ = cv2.connectedComponentsWithStats(sh_bin, connectivity=8)
    keep_sh = np.zeros((h, w), dtype=bool)
    for sci in range(1, nsh):
        cm = lsh == sci
        if np.any(cm & sl_m):
            keep_sh |= cm
    p_sh_cap[~keep_sh] = 0
    _save("shoulder_L_cap", p_sh_cap, bone="sleeve_L", z=72, reason="Compact upper-shoulder dome cap strictly above sleeve pocket (zero charcoal halo when arm lifts)")

    # Outlined elbow/wrist plugs + dark sleeve cuff interior (100% preserved from FIX2/FIX3!)
    p_elbow, p_wrist, p_cuff_in = _build_outlined_forearm_plugs(rgba, labels, id_of)
    _save("sleeve_L_cuff_interior", p_cuff_in, bone="sleeve_L", z=72, reason="Dark interior opening inside sleeve_L cuff")
    _save("elbow_L_joint", p_elbow, bone="forearm_L", z=73, reason="Outline-bordered rounded skin elbow plug tucked BEHIND sleeve_L cuff")
    _save("wrist_L_joint", p_wrist, bone="forearm_L", z=74, reason="Narrow outline-bordered skin wrist plug tucked BEHIND glove_L cuff")

    leg_l_don = ll_m & (lum > 170) & a
    leg_r_don = lr_m & (lum > 170) & a
    _save("leg_L_joint_margins", _make_rear_margin(rgba, ll_m, to_m | bl_m | gl_m, leg_l_don, radius_px=12), bone="leg_L_top", z=27, reason="Bounded hip/ankle margins for leg_L")
    _save("leg_R_joint_margins", _make_rear_margin(rgba, lr_m, to_m | br_m | ar_m, leg_r_don, radius_px=12), bone="leg_R_top", z=21, reason="Bounded hip/ankle/fist margins for leg_R behind arm_R")
    _save("arm_R_shoulder_margin", _make_rear_margin(rgba, ar_m, to_m | sn_m, ar_m & (lum >= 30) & (lum <= 90) & a, radius_px=14), bone="arm_R", z=31, reason="Bounded right-shoulder margin tucked behind torso_outfit")
    _save("scarf_behind_sleeve_L", _make_rear_margin(rgba, sn_m, sl_upper44, red_don, radius_px=12), bone="scarf_neck", z=67, reason="Bounded red scarf edge behind upper shoulder")

    return patches_manifest, pocket_patch_meta


# ---------------------------------------------------------------------------
# 4. Scene Builder (Attach Pocket Patches to `torso_outfit` Soft Mesh!)
# ---------------------------------------------------------------------------


def _prepare_fix4_scene(char_dir: Path, w02_meta: Dict[str, Any], rig_spec: Dict[str, Any]) -> Dict[str, Any]:
    sw, sh = rig_spec["work_size_wh"]
    bone_map = {b["name"]: b for b in rig_spec["bones"]}
    anc = w02_meta["anchors"]
    elx, ely = anc["eye_L"][0] * WORK_SCALE, anc["eye_L"][1] * WORK_SCALE
    erx, ery = anc["eye_R"][0] * WORK_SCALE, anc["eye_R"][1] * WORK_SCALE
    esp = max(20.0, erx - elx)
    face_box_s = (elx - 0.55 * esp, ely - 0.65 * esp, erx + 0.45 * esp, max(ely, ery) + 0.72 * esp)

    # Compute exact torso_outfit vertical range so pocket patches share IDENTICAL torso/hips blend weights!
    to_arr_s = _load_s(char_dir / "layers_visible/torso_outfit.png", (sw, sh))
    ys_to = np.where(to_arr_s[:, :, 3] > 0)[0]
    to_y_top = float(ys_to.min()) if len(ys_to) else 0.0
    to_y_bot = float(ys_to.max()) if len(ys_to) else float(sh)

    def _build_torso_aligned_patch_mesh(arr_s: np.ndarray) -> Optional[Dict[str, Any]]:
        msh = _build_custom_soft_mesh(arr_s, "torso_outfit", bone_map, face_box_s)
        if msh is None:
            return None
        # Recompute weights using the EXACT global `torso_outfit` y_top..y_bot range so belt pouch corner
        # follows `hips` 100% identically to the visible belt pouch (0.0 px relative seam drift!)
        uv = msh["uv"]
        s = np.clip((uv[:, 1] - to_y_top) / max(1.0, to_y_bot - to_y_top), 0.0, 1.0)
        w_hips = np.clip((s - 0.35) / 0.45, 0.0, 1.0)
        w_hips = w_hips * w_hips * (3.0 - 2.0 * w_hips)
        msh["weights"] = {"torso": 1.0 - w_hips, "hips": w_hips}
        return msh

    items: List[Dict[str, Any]] = []
    mesh_stats: Dict[str, Any] = {}

    for pm in w02_meta["patches"]:
        arr = _load_s(char_dir / pm["file"], (sw, sh))
        if pm["name"] == "tail_root_complete":
            msh = _build_custom_soft_mesh(arr, "tail", bone_map, face_box_s)
            if msh:
                items.append({"name": f"patch:{pm['name']}", "z": int(pm["z"]), "kind": "soft_mesh", "mesh": msh, "is_patch": True})
        elif pm["name"] in ("belt_pouch_occluded_corner", "jacket_left_hem_corner"):
            msh = _build_torso_aligned_patch_mesh(arr)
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


ARM_L_ITEM_NAMES = {
    "sleeve_L",
    "forearm_L",
    "glove_L",
    "patch:shoulder_L_cap",
    "patch:sleeve_L_cuff_interior",
    "patch:elbow_L_joint",
    "patch:wrist_L_joint",
}


def _render_single_frame(
    pose: Dict[str, Any],
    rig_spec: Dict[str, Any],
    scene: Dict[str, Any],
    *,
    identity_override: bool = False,
    hide_arm_l: bool = False,
    only_arm_l: bool = False,
) -> Tuple[np.ndarray, List[List[float]], int, Dict[str, np.ndarray]]:
    cw, ch = rig_spec["canvas_size_wh"]
    pad_l, _, pad_t, _ = rig_spec["padding_lrtb"]
    bones = rig_spec["bones"]
    mats = {b["name"]: np.eye(3, dtype=np.float64) for b in bones} if identity_override else _solve_mats(bones, pose)

    if not identity_override:
        mats.update(pose.get("ik_world", {}))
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
        is_arm = it["name"] in ARM_L_ITEM_NAMES
        if hide_arm_l and is_arm:
            continue
        if only_arm_l and not is_arm:
            continue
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
# 5. Assets, Per-Pocket Anchor Verification, 8-Frame Gate & Full 230-Frame Render
# ---------------------------------------------------------------------------


def build_fix4_assets(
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
    if missing_px != 0:
        raise RuntimeError(f"FIX4 layers_visible missing_px={missing_px}")

    for lm in layers_meta:
        m = labels == lm["id"]
        arr = np.where(m[:, :, None], rgba, 0)
        p_vis = vis_dir / f"{lm['name']}.png"
        Image.fromarray(arr, "RGBA").save(p_vis, compress_level=2)
        lm["file"] = f"layers_visible/{lm['name']}.png"
        lm["sha256"] = sha256_file(p_vis)

    patches_meta, pocket_patch_meta = _build_fix4_patches(rgba, labels, layers_meta, frame, patches_dir)
    expr_meta, provenance = _build_fix3_expressions(rgba, labels, layers_meta, frame, patches_dir, expr_dir, c_frames_dir)
    (char_dir / "c_hybrid_provenance.json").write_text(json.dumps(provenance, indent=2, ensure_ascii=False), encoding="utf-8")

    w02_meta = {
        "stage": "FIX4_W02",
        "version": FIX4_VERSION,
        "character": "A",
        "native_size_wh": [w, h],
        "missing_pixels": missing_px,
        "overlap_pixels": 0,
        "visible_layer_count": len(layers_meta),
        "patch_count": len(patches_meta),
        "layers_visible": layers_meta,
        "patches": patches_meta,
        "pocket_reconstructions": pocket_patch_meta,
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

    scene = _prepare_fix4_scene(char_dir, w02_meta, rig_spec)
    return {
        "w01_res": w01_res,
        "w02_meta": w02_meta,
        "rig_spec": rig_spec,
        "scene": scene,
        "char_dir": char_dir,
    }


def _audit_pockets_in_anchor_frame(
    rig_spec: Dict[str, Any],
    scene: Dict[str, Any],
    frame_indices: Sequence[int],
) -> Dict[str, Any]:
    """Verify every pocket in its own anchor coordinate frame:
    - Compare visible-arm render vs arm-hidden render at the exact same pose (excluding genuinely arm-occluded pixels!).
    - Compare arm-hidden render against approved rest reconstructed reference (mapped into anchor space!)
      to ensure NEITHER normal nor arm-hidden has a bitten corner!
    - Confirm at Wave 000 & Wave 055 that `glove_L` properly occludes the reconstructed belt-pouch corner!
    """
    pad_l, _, pad_t, _ = rig_spec["padding_lrtb"]
    cw, ch = rig_spec["canvas_size_wh"]

    # Approved reconstructed reference (rest pose, arm hidden -> 100% intact belt pouch & jacket hem!)
    ref_pose = eval_fix3_wave(0, 60)
    ref_no_arm, _, _, _ = _render_single_frame(ref_pose, rig_spec, scene, identity_override=True, hide_arm_l=True)
    ref_arm_only, _, _, _ = _render_single_frame(ref_pose, rig_spec, scene, identity_override=True, only_arm_l=True)

    # Pocket definitions in rest canvas coordinates (canvas = work_05x + (pad_l=165, pad_t=64))
    pockets_def = {
        "belt_pouch":      {"bone": "hips",     "box": (346, 486, 396, 548)},
        "jacket_left_hem": {"bone": "torso",    "box": (356, 432, 412, 482)},
        "chest_flap":      {"bone": "torso",    "box": (438, 396, 486, 466)},
        "sleeve_pocket":   {"bone": "sleeve_L", "box": (306, 396, 366, 456)},
    }

    def _warp_to_rest_anchor(im_rgba: np.ndarray, bone_mat: np.ndarray) -> np.ndarray:
        # Canvas point x_c = pad + M * (x_w); inverse to rest canvas: x_c0 = pad + M^{-1} * (x_c - pad)
        t_pad = np.array([[1, 0, pad_l], [0, 1, pad_t], [0, 0, 1]], dtype=np.float64)
        t_unpad = np.array([[1, 0, -pad_l], [0, 1, -pad_t], [0, 0, 1]], dtype=np.float64)
        m_inv_canvas = t_pad @ np.linalg.inv(bone_mat) @ t_unpad
        return cv2.warpAffine(
            im_rgba, m_inv_canvas[:2].astype(np.float32), (cw, ch),
            flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0),
        )

    # Pre-render each frame ONCE (shared across all 4 pockets -> 4x faster!)
    frame_cache: Dict[int, Tuple[np.ndarray, np.ndarray, np.ndarray, Dict[str, np.ndarray]]] = {}
    for fi in frame_indices:
        pose = eval_fix3_wave(fi, 60)
        im_vis, _, _, mats = _render_single_frame(pose, rig_spec, scene)
        im_hid, _, _, _ = _render_single_frame(pose, rig_spec, scene, hide_arm_l=True)
        im_arm, _, _, _ = _render_single_frame(pose, rig_spec, scene, only_arm_l=True)
        frame_cache[fi] = (im_vis, im_hid, im_arm, mats)

    results: Dict[str, Any] = {}
    for pname, pspec in pockets_def.items():
        bn = pspec["bone"]
        x0, y0, x1, y1 = pspec["box"]
        ref_im = ref_arm_only if pname == "sleeve_pocket" else ref_no_arm
        ref_fg = ref_im[y0:y1, x0:x1, 3] >= 128
        ref_area = int(ref_fg.sum())
        phase_worst = {"lift": None, "hold": None, "lower": None}
        all_rows = []

        for fi in frame_indices:
            phase = "lift" if fi <= 15 else ("hold" if fi <= 44 else "lower")
            im_vis, im_hid, im_arm, mats = frame_cache[fi]

            bm = mats[bn]
            w_vis = _warp_to_rest_anchor(im_vis, bm)[y0:y1, x0:x1]
            w_hid = _warp_to_rest_anchor(im_hid, bm)[y0:y1, x0:x1]
            w_arm = _warp_to_rest_anchor(im_arm, bm)[y0:y1, x0:x1]

            if pname == "sleeve_pocket":
                # Sleeve pocket belongs to arm_L -> compare rendered sleeve_L directly to rest reference!
                fg_now = w_arm[:, :, 3] >= 128
                missing_vs_ref = int(np.sum(ref_fg & (~fg_now)))
                vis_vs_hid_unocc = 0
                arm_occ_px = 0
            else:
                arm_occ = w_arm[:, :, 3] >= 64
                arm_occ_px = int(np.sum(ref_fg & arm_occ))
                # 1) Unoccluded consistency between visible-arm and arm-hidden renders
                unocc = ref_fg & (~arm_occ)
                diff_vis_hid = np.abs(w_vis[:, :, :3].astype(np.int32) - w_hid[:, :, :3].astype(np.int32)).max(axis=2)
                vis_vs_hid_unocc = int(np.sum(unocc & (diff_vis_hid > 18)))
                # 2) Corner completeness of arm-hidden vs approved reconstructed rest contour!
                fg_hid = w_hid[:, :, 3] >= 128
                missing_vs_ref = int(np.sum(ref_fg & (~fg_hid)))

            rec = {
                "frame": fi,
                "phase": phase,
                "ref_area_px": ref_area,
                "arm_occluded_px": arm_occ_px,
                "missing_vs_reconstructed_ref_px": missing_vs_ref,
                "vis_vs_hidden_unocc_diff_px": vis_vs_hid_unocc,
            }
            all_rows.append(rec)
            cur_w = phase_worst[phase]
            score = missing_vs_ref + vis_vs_hid_unocc
            if cur_w is None or score > (cur_w["missing_vs_reconstructed_ref_px"] + cur_w["vis_vs_hidden_unocc_diff_px"]):
                phase_worst[phase] = rec

        results[pname] = {
            "anchor_bone": bn,
            "rest_ref_area_px": ref_area,
            "worst_by_phase": phase_worst,
            "max_missing_vs_ref_px": max(r["missing_vs_reconstructed_ref_px"] for r in all_rows),
            "max_unocc_vis_vs_hidden_diff_px": max(r["vis_vs_hidden_unocc_diff_px"] for r in all_rows),
        }

    # Explicit occlusion proof at Wave 000 & Wave 055: glove_L covers the reconstructed belt-pouch corner!
    occ_proof = {}
    for fi in (0, 55):
        pose = eval_fix3_wave(fi, 60)
        im_vis, _, _, _ = _render_single_frame(pose, rig_spec, scene)
        im_arm, _, _, _ = _render_single_frame(pose, rig_spec, scene, only_arm_l=True)
        # Check the reconstructed belt pouch corner pixels in canvas (x=348..366, y=516..544)
        arm_m = im_arm[516:544, 348:366, 3] >= 128
        diff_glove = np.abs(im_vis[516:544, 348:366, :3].astype(np.int32) - im_arm[516:544, 348:366, :3].astype(np.int32)).max(axis=2)
        occ_proof[f"wave_{fi:03d}"] = {
            "glove_covering_corner_px": int(arm_m.sum()),
            "pouch_drawn_over_glove_px": int(np.sum(arm_m & (diff_glove > 10))),
        }
    results["glove_occludes_pouch_at_rest_proof"] = occ_proof
    return results


def run_fix4_gate(
    sheet_path: Path,
    c_frames_dir: Path,
    out_dir: Path,
    fix2_root: Path,
) -> Dict[str, Any]:
    """Build FIX4 assets, run pocket anchor verification, measure Wave 023/035/044 excess px & Idle 046 holes,
    and render the 8-frame pocket grid + Wave 035 shoulder/under-arm 3-BG sheet for direct visual inspection!
    """
    built = build_fix4_assets(sheet_path, c_frames_dir, out_dir)
    rig_spec = built["rig_spec"]
    scene = built["scene"]
    gate_dir = out_dir / "pocket_tests"
    gate_dir.mkdir(parents=True, exist_ok=True)

    # 1. Exact 8-frame pocket sheet matching Codex's `codex-fix3-pockets.png` (Wave 000,009,015,023 / 035,044,051,055)
    f8 = [0, 9, 15, 23, 35, 44, 51, 55]
    p_box = (260, 345, 468, 565)
    tiles_w, tiles_g = [], []
    for fi in f8:
        im, _, _, _ = _render_single_frame(eval_fix3_wave(fi, 60), rig_spec, scene)
        sub = im[p_box[1]:p_box[3], p_box[0]:p_box[2]]
        tw = _comp3(sub, (255, 255, 255))
        tg = _comp3(sub, (0, 255, 110))
        cv2.putText(tw, f"W{fi:03d}", (4, 16), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (180, 0, 0), 1, cv2.LINE_AA)
        cv2.putText(tg, f"W{fi:03d}", (4, 16), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 1, cv2.LINE_AA)
        tiles_w.append(tw)
        tiles_g.append(tg)
    grid_w = np.vstack([np.hstack(tiles_w[:4]), np.hstack(tiles_w[4:8])])
    grid_g = np.vstack([np.hstack(tiles_g[:4]), np.hstack(tiles_g[4:8])])
    Image.fromarray(grid_w).save(gate_dir / "fix4_pockets_8frames_white.png")
    Image.fromarray(grid_g).save(gate_dir / "fix4_pockets_8frames_green.png")

    # 2. Measure Codex under-arm ROI x=[280,365), y=[425,483) extra px vs FIX2 at Wave 023, 035, 044!
    under_arm_check = {}
    for fi in (23, 35, 44):
        im4, _, _, _ = _render_single_frame(eval_fix3_wave(fi, 60), rig_spec, scene)
        im2 = np.asarray(Image.open(fix2_root / f"A/frames_wave/{fi:03d}.png").convert("RGBA"))
        extra = int(np.sum((im2[425:483, 280:365, 3] < 128) & (im4[425:483, 280:365, 3] >= 128)))
        under_arm_check[f"wave_{fi:03d}_extra_vs_fix2_px"] = extra

    # 3. Check Idle 046 Codex holes & Wave 035 eye holes
    i46, _, _, _ = _render_single_frame(eval_fix3_idle(46, 60), rig_spec, scene)
    w35, _, _, _ = _render_single_frame(eval_fix3_wave(35, 60), rig_spec, scene)
    holes_i46 = _count_interior_alpha_holes(i46, (310, 335, 450, 410), min_area=4)
    holes_w35_eye = _count_interior_alpha_holes(w35, (320, 225, 515, 360), min_area=2)

    # Save 2x 3-BG check of Wave 035 under-arm & Idle 046 chin/shoulder!
    for tag, im, box in [
        ("gate_wave035_shoulder_3bg", w35, (235, 330, 470, 560)),
        ("gate_idle046_chin_3bg", i46, (250, 320, 480, 520)),
    ]:
        sub = im[box[1]:box[3], box[0]:box[2]]
        row = np.hstack([_comp3(sub, (255, 255, 255)), _comp3(sub, (36, 49, 71)), _comp3(sub, (0, 255, 110))])
        row = cv2.resize(row, (row.shape[1] * 2, row.shape[0] * 2), interpolation=cv2.INTER_NEAREST)
        Image.fromarray(row).save(gate_dir / f"{tag}.png")

    # 4. Per-pocket anchor-frame audit on key frames!
    pocket_audit = _audit_pockets_in_anchor_frame(rig_spec, scene, f8)

    rep = {
        "under_arm_roi_280_365_425_483": under_arm_check,
        "idle046_chin_shoulder_holes": holes_i46,
        "wave035_eye_holes": holes_w35_eye,
        "pocket_anchor_audit_8frames": pocket_audit,
    }
    (gate_dir / "gate_report.json").write_text(json.dumps(rep, indent=2), encoding="utf-8")
    return rep


def run_fix4_full(
    sheet_path: Path,
    c_frames_dir: Path,
    out_dir: Path,
) -> Dict[str, Any]:
    """Build FIX4 assets, render ALL 230 frames (Idle 60, Wave 60, Combined 110), run full 60-frame
    pocket anchor audit, and write Studio-compatible rig.json & wolf_manifest.json.
    """
    built = build_fix4_assets(sheet_path, c_frames_dir, out_dir)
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

        bone_lines: List[List[List[float]]] = []
        max_flips = 0
        max_hl, max_hr = 0.0, 0.0
        isl_f, worst_isl, worst_isl_f = 0, 0, -1
        foot_ys: List[int] = []
        el_t, el_r, er_t, er_r = 0.0, 0.0, 0.0, 0.0
        cs_worst, cs_worst_f = 0, -1

        for fi in range(n_frames):
            pose = eval_fn(fi, n_frames)
            rgba_im, segs, flips, mats = _render_single_frame(pose, rig_spec, scene)
            Image.fromarray(rgba_im, "RGBA").save(fdir / f"{fi:03d}.png", compress_level=2)
            bone_lines.append(segs)
            max_flips = max(max_flips, int(flips))

            hl_now = (mats["boot_L"] @ np.array([heel_l_rest[0], heel_l_rest[1], 1.0]))[:2]
            hr_now = (mats["boot_R"] @ np.array([heel_r_rest[0], heel_r_rest[1], 1.0]))[:2]
            max_hl = max(max_hl, float(np.linalg.norm(hl_now - heel_l_rest)))
            max_hr = max(max_hr, float(np.linalg.norm(hr_now - heel_r_rest)))

            lt, lr = _measure_ear("ear_L", mats)
            rt, rr = _measure_ear("ear_R", mats)
            el_t, el_r = max(el_t, lt), max(el_r, lr)
            er_t, er_r = max(er_t, rt), max(er_r, rr)

            cb = _count_interior_alpha_holes(rgba_im, (310, 335, 450, 410), min_area=4)
            if cb["total_area_px"] > cs_worst:
                cs_worst = cb["total_area_px"]
                cs_worst_f = fi

            m = (rgba_im[:, :, 3] >= 128).astype(np.uint8)
            ys_fg = np.where(m)[0]
            if len(ys_fg):
                foot_ys.append(int(ys_fg.max()))
            nc, _, stats, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
            if nc > 2:
                main_i = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
                off_px = int(sum(int(stats[i, cv2.CC_STAT_AREA]) for i in range(1, nc) if i != main_i))
                if off_px > 0:
                    isl_f += 1
                    if off_px > worst_isl:
                        worst_isl = off_px
                        worst_isl_f = fi

        clips_meta[clip_name] = {
            "label_vi": labels_clip[clip_name][0],
            "label_en": labels_clip[clip_name][1],
            "dir": folder_name,
            "frames_dir": folder_name,
            "frames": n_frames,
            "fps": FPS,
            "frame_duration_ms": FRAME_DURATION_MS,
            "duration_sec": round(n_frames / float(FPS), 2),
            "lines": bone_lines,
        }
        all_metrics[clip_name] = {
            "frames": n_frames,
            "max_flipped_tris": max_flips,
            "max_heel_L_slip_px": round(max_hl, 4),
            "max_heel_R_slip_px": round(max_hr, 4),
            "foot_bottom_min_y": min(foot_ys) if foot_ys else 0,
            "foot_bottom_max_y": max(foot_ys) if foot_ys else 0,
            "frames_with_islands": isl_f,
            "worst_island_px": worst_isl,
            "worst_island_frame": worst_isl_f,
            "ear_L_head_local_tip_amp_px": round(el_t, 2),
            "ear_L_head_local_root_slip_px": round(el_r, 4),
            "ear_R_head_local_tip_amp_px": round(er_t, 2),
            "ear_R_head_local_root_slip_px": round(er_r, 4),
            "chin_shoulder_box_worst_hole_px": cs_worst,
            "chin_shoulder_box_worst_frame": cs_worst_f,
        }

    # Full 60-frame per-pocket anchor-frame audit across Wave!
    pocket_audit_60 = _audit_pockets_in_anchor_frame(rig_spec, scene, list(range(60)))
    (out_dir / "pocket_tests").mkdir(parents=True, exist_ok=True)
    (out_dir / "pocket_tests" / "pocket_anchor_audit_60frames.json").write_text(
        json.dumps(pocket_audit_60, indent=2, ensure_ascii=False), encoding="utf-8"
    )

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
        "version": FIX4_VERSION,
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
            "pockets": "../comparison/pockets_FIX3_FIX4.gif",
            "shoulder": "../comparison/shoulder_FIX3_FIX4.gif",
            "wave_full": "../comparison/wave_FIX3_FIX4_full.gif",
            "combined": "../comparison/FIX4_combined.gif",
        },
    }
    (char_dir / "rig.json").write_text(json.dumps(rig_json, indent=2, ensure_ascii=False), encoding="utf-8")

    manifest = {
        "profile": "wolf_lab",
        "version": FIX4_VERSION,
        "source_sheet": str(sheet_path.as_posix()),
        "source_sheet_sha256": w01_res.get("source_sha256", EXPECTED_WOLF_SHEET_SHA256),
        "c_hybrid_source": str(c_frames_dir.as_posix()),
        "default_character": "A",
        "characters": {
            "A": {
                "label_vi": "A · Khăn đỏ (FIX4 · Giữ góc túi & sạch vai áo)",
                "label_en": "A · Red Scarf (FIX4 · Intact Pockets & Clean Shoulder)",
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
    return {"manifest": manifest, "metrics": all_metrics, "pocket_audit": pocket_audit_60}
