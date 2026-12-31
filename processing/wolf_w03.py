"""WOLF-01 · W03: Hierarchical 2D rig, soft LBS mesh deformation for cloth/hair/tail,
sprite-swap eye blink & waving open hand, 20 fps Idle / Wave / Combined renders & GIFs.

Key invariants enforced:
- Acyclic hierarchical skeleton rooted at ground baseline; both boots anchored (heel slip <= 1 px).
- Valid non-negative normalized mesh skinning weights (sum = 1.0) and strictly positive triangle areas
  (zero flipped triangles across all frames).
- Multi-segment lagged tail chain (tail_root -> tail_mid -> tail_tip) rendered strictly behind arms & outfit.
- Independent L/R wolf ear twitch from ear bases without pulling hair_front.
- Independent screen-left waving arm (shoulder raise -> elbow bend -> open 5-finger fingerless glove ->
  2 clear wrist wave cycles -> smooth return) without pulling scarf, pouch, or tail.
- 4-phase eye blink (open -> half -> closed -> open) with zero pupil bleed when closed.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw

from processing.wolf_w01 import _load_font, sha256_file

cv2.setNumThreads(4)

WORK_SCALE = 0.50  # Crisp 2K -> ~415x733 character + generous wave/tail canvas padding (680x840)
FPS = 20
FRAME_DURATION_MS = 50  # 1000 / 20 fps = 50 ms/frame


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


def _smoothstep(x: float) -> float:
    t = max(0.0, min(1.0, x))
    return t * t * (3.0 - 2.0 * t)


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
# 1. Build Acyclic Hierarchical Bone Tree + Soft Mesh Definitions
# ---------------------------------------------------------------------------


def build_wolf_rig_spec(w02_manifest: Dict[str, Any], scale: float = WORK_SCALE) -> Dict[str, Any]:
    """Construct complete hierarchical bone tree & soft-mesh chains from W02 manifest."""
    orig_w, orig_h = w02_manifest["native_size_wh"]
    sw, sh = int(round(orig_w * scale)), int(round(orig_h * scale))
    pad_l = 165  # Generous room on screen-left for waving hand & wagging tail!
    pad_r = 95
    pad_t = 64
    pad_b = 44
    canvas_w = sw + pad_l + pad_r
    canvas_h = sh + pad_t + pad_b

    anc = w02_manifest["anchors"]
    layer_by_name = {l["name"]: l for l in w02_manifest["layers_visible"]}

    def sc(pt: Sequence[float]) -> List[float]:
        return [round(float(pt[0]) * scale, 2), round(float(pt[1]) * scale, 2)]

    heel_l = sc(anc["heel_L"])
    heel_r = sc(anc["heel_R"])
    root_pt = [round(0.5 * (heel_l[0] + heel_r[0]), 2), round(0.5 * (heel_l[1] + heel_r[1]), 2)]
    hips_pt = sc(anc["hips"])
    torso_pt = sc(anc["torso"])
    head_pt = sc(anc["head"])

    # Tail 3-bone chain: root -> mid -> tip computed directly from extracted tail bbox
    tx0, ty0, tx1, ty1 = [v * scale for v in layer_by_name["tail"]["bbox_xyxy"]]
    tail_p0 = [round(tx1 - 0.06 * (tx1 - tx0), 2), round(ty0 + 0.50 * (ty1 - ty0), 2)]
    tail_p1 = [round(tx1 - 0.42 * (tx1 - tx0), 2), round(ty0 + 0.56 * (ty1 - ty0), 2)]
    tail_p2 = [round(tx1 - 0.72 * (tx1 - tx0), 2), round(ty0 + 0.52 * (ty1 - ty0), 2)]
    tail_tip = [round(tx0 + 0.05 * (tx1 - tx0), 2), round(ty0 + 0.40 * (ty1 - ty0), 2)]

    # Scarf tail 2-bone chain
    stx0, sty0, stx1, sty1 = [v * scale for v in layer_by_name["scarf_tail"]["bbox_xyxy"]]
    st_p0 = [round(stx1 - 0.10 * (stx1 - stx0), 2), round(sty0 + 0.14 * (sty1 - sty0), 2)]
    st_p1 = [round(0.5 * (stx0 + stx1), 2), round(0.52 * (sty0 + sty1), 2)]
    st_tip = [round(stx0 + 0.12 * (stx1 - stx0), 2), round(sty1 - 0.10 * (sty1 - sty0), 2)]

    # Hair back & hair sides 2-bone soft sway chains
    def _vert_chain(nm: str) -> Tuple[List[float], List[float], List[float]]:
        x0, y0, x1, y1 = [v * scale for v in layer_by_name[nm]["bbox_xyxy"]]
        cx = 0.5 * (x0 + x1)
        return (
            [round(cx, 2), round(y0 + 0.12 * (y1 - y0), 2)],
            [round(cx, 2), round(y0 + 0.56 * (y1 - y0), 2)],
            [round(cx, 2), round(y1 - 0.06 * (y1 - y0), 2)],
        )

    hb0, hb1, hbt = _vert_chain("hair_back")
    hsl0, hsl1, hslt = _vert_chain("hair_side_L")
    hsr0, hsr1, hsrt = _vert_chain("hair_side_R")
    jfl0, jfl1, jflt = _vert_chain("jacket_flap_L")
    jfr0, jfr1, jfrt = _vert_chain("jacket_flap_R")

    # Skeleton bone hierarchy (strict acyclic tree rooted at `root`)
    bones: List[Dict[str, Any]] = [
        {"name": "root", "parent": None, "pivot": root_pt, "tip": hips_pt, "kind": "structural"},
        {"name": "hips", "parent": "root", "pivot": hips_pt, "tip": torso_pt, "kind": "structural"},
        {"name": "torso", "parent": "hips", "pivot": torso_pt, "tip": head_pt, "kind": "structural"},
        {"name": "head", "parent": "torso", "pivot": head_pt, "tip": [head_pt[0], round(head_pt[1] - 110.0, 2)], "kind": "structural"},
        # Anchored boots (zero heel slip!) + soft leg connections
        {"name": "boot_L", "parent": "root", "pivot": heel_l, "tip": sc(layer_by_name["boot_L"]["tip"]), "kind": "limb_anchor"},
        {"name": "boot_R", "parent": "root", "pivot": heel_r, "tip": sc(layer_by_name["boot_R"]["tip"]), "kind": "limb_anchor"},
        {"name": "thigh_L", "parent": "hips", "pivot": sc(layer_by_name["thigh_L"]["pivot"]), "tip": sc(layer_by_name["thigh_L"]["tip"]), "kind": "limb"},
        {"name": "shin_L", "parent": "thigh_L", "pivot": sc(layer_by_name["shin_L"]["pivot"]), "tip": sc(layer_by_name["shin_L"]["tip"]), "kind": "limb"},
        {"name": "thigh_R", "parent": "hips", "pivot": sc(layer_by_name["thigh_R"]["pivot"]), "tip": sc(layer_by_name["thigh_R"]["tip"]), "kind": "limb"},
        {"name": "shin_R", "parent": "thigh_R", "pivot": sc(layer_by_name["shin_R"]["pivot"]), "tip": sc(layer_by_name["shin_R"]["tip"]), "kind": "limb"},
        # Tail 3-bone soft chain (root -> mid -> tip)
        {"name": "tail_root", "parent": "hips", "pivot": tail_p0, "tip": tail_p1, "kind": "soft_chain"},
        {"name": "tail_mid", "parent": "tail_root", "pivot": tail_p1, "tip": tail_p2, "kind": "soft_chain"},
        {"name": "tail_tip", "parent": "tail_mid", "pivot": tail_p2, "tip": tail_tip, "kind": "soft_chain"},
        # Scarf & trailing scarf soft chain
        {"name": "scarf_neck", "parent": "torso", "pivot": sc(layer_by_name["scarf_neck"]["pivot"]), "tip": sc(layer_by_name["scarf_neck"]["tip"]), "kind": "apparel"},
        {"name": "scarf_tail_root", "parent": "scarf_neck", "pivot": st_p0, "tip": st_p1, "kind": "soft_chain"},
        {"name": "scarf_tail_tip", "parent": "scarf_tail_root", "pivot": st_p1, "tip": st_tip, "kind": "soft_chain"},
        # Jacket flaps soft chains
        {"name": "jacket_flap_L_root", "parent": "torso", "pivot": jfl0, "tip": jfl1, "kind": "soft_chain"},
        {"name": "jacket_flap_L_tip", "parent": "jacket_flap_L_root", "pivot": jfl1, "tip": jflt, "kind": "soft_chain"},
        {"name": "jacket_flap_R_root", "parent": "torso", "pivot": jfr0, "tip": jfr1, "kind": "soft_chain"},
        {"name": "jacket_flap_R_tip", "parent": "jacket_flap_R_root", "pivot": jfr1, "tip": jfrt, "kind": "soft_chain"},
        # Left arm (waving arm!)
        {"name": "sleeve_L", "parent": "torso", "pivot": sc(layer_by_name["sleeve_L"]["pivot"]), "tip": sc(layer_by_name["sleeve_L"]["tip"]), "kind": "arm_wave"},
        {"name": "forearm_L", "parent": "sleeve_L", "pivot": sc(layer_by_name["forearm_L"]["pivot"]), "tip": sc(layer_by_name["forearm_L"]["tip"]), "kind": "arm_wave"},
        {"name": "glove_L", "parent": "forearm_L", "pivot": sc(layer_by_name["glove_L"]["pivot"]), "tip": sc(layer_by_name["glove_L"]["tip"]), "kind": "arm_wave"},
        # Right arm
        {"name": "sleeve_R", "parent": "torso", "pivot": sc(layer_by_name["sleeve_R"]["pivot"]), "tip": sc(layer_by_name["sleeve_R"]["tip"]), "kind": "arm"},
        {"name": "forearm_R", "parent": "sleeve_R", "pivot": sc(layer_by_name["forearm_R"]["pivot"]), "tip": sc(layer_by_name["forearm_R"]["tip"]), "kind": "arm"},
        {"name": "glove_R", "parent": "forearm_R", "pivot": sc(layer_by_name["glove_R"]["pivot"]), "tip": sc(layer_by_name["glove_R"]["tip"]), "kind": "arm"},
        # Ears (independent twitch from ear roots!)
        {"name": "ear_L", "parent": "head", "pivot": sc(layer_by_name["ear_L"]["pivot"]), "tip": sc(layer_by_name["ear_L"]["tip"]), "kind": "ear"},
        {"name": "ear_R", "parent": "head", "pivot": sc(layer_by_name["ear_R"]["pivot"]), "tip": sc(layer_by_name["ear_R"]["tip"]), "kind": "ear"},
        # Soft hair chains
        {"name": "hair_back_root", "parent": "head", "pivot": hb0, "tip": hb1, "kind": "soft_chain"},
        {"name": "hair_back_tip", "parent": "hair_back_root", "pivot": hb1, "tip": hbt, "kind": "soft_chain"},
        {"name": "hair_side_L_root", "parent": "head", "pivot": hsl0, "tip": hsl1, "kind": "soft_chain"},
        {"name": "hair_side_L_tip", "parent": "hair_side_L_root", "pivot": hsl1, "tip": hslt, "kind": "soft_chain"},
        {"name": "hair_side_R_root", "parent": "head", "pivot": hsr0, "tip": hsr1, "kind": "soft_chain"},
        {"name": "hair_side_R_tip", "parent": "hair_side_R_root", "pivot": hsr1, "tip": hsrt, "kind": "soft_chain"},
    ]

    # Verify acyclic bone tree immediately!
    bone_map = {b["name"]: b for b in bones}
    for b in bones:
        seen = set()
        cur = b["name"]
        while cur is not None:
            if cur in seen:
                raise ValueError(f"Cycle detected in wolf skeleton at bone {cur}")
            seen.add(cur)
            cur = bone_map[cur]["parent"]

    return {
        "scale": scale,
        "native_size_wh": [orig_w, orig_h],
        "work_size_wh": [sw, sh],
        "canvas_size_wh": [canvas_w, canvas_h],
        "padding_lrtb": [pad_l, pad_r, pad_t, pad_b],
        "bones": bones,
        "soft_mesh_chains": {
            "tail": ["tail_root", "tail_mid", "tail_tip"],
            "scarf_tail": ["scarf_tail_root", "scarf_tail_tip"],
            "jacket_flap_L": ["jacket_flap_L_root", "jacket_flap_L_tip"],
            "jacket_flap_R": ["jacket_flap_R_root", "jacket_flap_R_tip"],
            "hair_back": ["hair_back_root", "hair_back_tip"],
            "hair_side_L": ["hair_side_L_root", "hair_side_L_tip"],
            "hair_side_R": ["hair_side_R_root", "hair_side_R_tip"],
        },
    }


# ---------------------------------------------------------------------------
# 2. Soft LBS Mesh Builder & Premultiplied CPU Rasterizer
# ---------------------------------------------------------------------------


def _build_chain_mesh(
    rgba_scaled: np.ndarray,
    bone_names: Sequence[str],
    bone_map: Dict[str, Dict[str, Any]],
    grid_step: int = 18,
) -> Optional[Dict[str, Any]]:
    """Build a regular triangle mesh over the layer's opaque bbox with smooth normalized LBS weights along chain."""
    alpha = rgba_scaled[:, :, 3]
    ys, xs = np.where(alpha > 0)
    if len(xs) == 0:
        return None
    x0 = max(0, int(xs.min()) - 2)
    y0 = max(0, int(ys.min()) - 2)
    x1 = min(rgba_scaled.shape[1], int(xs.max()) + 3)
    y1 = min(rgba_scaled.shape[0], int(ys.max()) + 3)
    bw, bh = x1 - x0, y1 - y0

    nx = max(2, min(14, int(math.ceil(bw / float(grid_step)))))
    ny = max(2, min(14, int(math.ceil(bh / float(grid_step)))))
    u, v = np.meshgrid(np.linspace(x0, x1 - 1, nx + 1), np.linspace(y0, y1 - 1, ny + 1))
    uv = np.column_stack((u.ravel(), v.ravel())).astype(np.float64)
    ids = np.arange(len(uv)).reshape(ny + 1, nx + 1)[:-1, :-1].ravel()
    tris = np.vstack([ids[:, None] + [0, 1, nx + 2], ids[:, None] + [0, nx + 2, nx + 1]]).astype(np.int32)

    # Project vertices smoothly along chain spine (root pivot -> last tip) -> partition of unity weights >= 0, sum = 1!
    p_start = np.array(bone_map[bone_names[0]]["pivot"], dtype=np.float64)
    p_end = np.array(bone_map[bone_names[-1]]["tip"], dtype=np.float64)
    axis = p_end - p_start
    axis_len = max(1.0, float(np.linalg.norm(axis)))
    axis_u = axis / axis_len
    s = np.clip(((uv - p_start[None, :]) @ axis_u) / axis_len, 0.0, 1.0)

    weights: Dict[str, np.ndarray] = {}
    if len(bone_names) == 2:
        w1 = s * s * (3.0 - 2.0 * s)
        w0 = 1.0 - w1
        weights[bone_names[0]] = w0
        weights[bone_names[1]] = w1
    elif len(bone_names) == 3:
        # Smooth cubic B-spline-like partition of unity across root (0.0), mid (0.5), tip (1.0)
        w0 = np.clip(1.0 - 2.0 * s, 0.0, 1.0)
        w0 = w0 * w0 * (3.0 - 2.0 * w0)
        w2 = np.clip(2.0 * s - 1.0, 0.0, 1.0)
        w2 = w2 * w2 * (3.0 - 2.0 * w2)
        w1 = np.clip(1.0 - w0 - w2, 0.0, 1.0)
        tot = np.maximum(w0 + w1 + w2, 1e-8)
        weights[bone_names[0]] = w0 / tot
        weights[bone_names[1]] = w1 / tot
        weights[bone_names[2]] = w2 / tot
    else:
        weights[bone_names[0]] = np.ones(len(uv), dtype=np.float64)

    # Validate weight invariants strictly
    wsum = sum(weights.values())
    if np.any(wsum < 0.9999) or np.any(wsum > 1.0001) or any(np.any(wv < -1e-9) for wv in weights.values()):
        raise ValueError(f"Invalid LBS weights on chain {bone_names}")

    # Premultiplied cropped texture for zero-fringe bilinear sampling
    crop = rgba_scaled[y0:y1, x0:x1].astype(np.float32) / 255.0
    crop[:, :, :3] *= crop[:, :, 3:4]

    return {
        "uv": uv,
        "tris": tris,
        "base_areas": _tri_signed_areas(uv, tris),
        "weights": weights,
        "bone_names": list(bone_names),
        "origin": np.array([x0, y0], dtype=np.float32),
        "tex_premul": crop,
    }


def _render_rigid_premul(
    canvas: np.ndarray,
    tex_premul: np.ndarray,
    origin_xy: Tuple[int, int],
    mat: np.ndarray,
    pad_l: int,
    pad_t: int,
) -> None:
    """Warp a rigid premultiplied RGBA crop cleanly via exact affine transform onto premul `canvas`."""
    ch, cw = canvas.shape[:2]
    m = mat[:2].copy().astype(np.float64)
    ox, oy = origin_xy
    m[:, 2] += m[:, :2] @ np.array([ox, oy], dtype=np.float64) + np.array([pad_l, pad_t], dtype=np.float64)
    warped = cv2.warpAffine(
        tex_premul,
        m.astype(np.float32),
        (cw, ch),
        flags=cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=(0.0, 0.0, 0.0, 0.0),
    )
    a_s = warped[:, :, 3:4]
    canvas *= (1.0 - a_s)
    canvas += warped


def _render_mesh_premul(
    canvas: np.ndarray,
    mesh: Dict[str, Any],
    transforms: Dict[str, np.ndarray],
    pad_l: int,
    pad_t: int,
) -> Tuple[int, float]:
    """Deform soft LBS mesh, verify zero flipped triangles (with safety damping), and composite onto `canvas`."""
    uv = mesh["uv"]
    tris = mesh["tris"]
    base_areas = mesh["base_areas"]
    weights = mesh["weights"]
    root_bn = mesh["bone_names"][0]

    def _xform(bn: str) -> np.ndarray:
        m = transforms[bn]
        return uv @ m[:2, :2].T + m[:2, 2]

    rigid = _xform(root_bn)
    dst = sum(_xform(bn) * wv[:, None] for bn, wv in weights.items())
    damping = 1.0
    while np.any(_tri_signed_areas(dst, tris) < 0.25 * base_areas):
        dst = 0.5 * (dst + rigid)
        damping *= 0.5
        if damping < 1e-4:
            dst = rigid
            break

    flipped = int(np.sum(_tri_signed_areas(dst, tris) <= 0.0))

    # Localized continuous UV remap (same principle as preview_mesh.py — zero seam cracks between triangles!)
    lo = np.floor(dst.min(axis=0)).astype(int) - 1
    hi = np.ceil(dst.max(axis=0)).astype(int) + 2
    mw, mh = int(hi[0] - lo[0]), int(hi[1] - lo[1])
    if mw <= 1 or mh <= 1:
        return flipped, damping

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
        M = cv2.getAffineTransform(p, src_loc[face])
        mapped = cv2.transform(coords[None], M)[0]
        yy_t = by + vv
        xx_t = bx + uu
        ok = (yy_t >= 0) & (yy_t < mh) & (xx_t >= 0) & (xx_t < mw)
        maps[yy_t[ok], xx_t[ok]] = mapped[ok]

    warped = cv2.remap(
        mesh["tex_premul"],
        maps,
        None,
        interpolation=cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=(0.0, 0.0, 0.0, 0.0),
    )

    ch, cw = canvas.shape[:2]
    ox = int(lo[0]) + pad_l
    oy = int(lo[1]) + pad_t
    sx0, sy0 = max(0, -ox), max(0, -oy)
    sx1, sy1 = min(mw, cw - ox), min(mh, ch - oy)
    if sx0 < sx1 and sy0 < sy1:
        tile = canvas[oy + sy0:oy + sy1, ox + sx0:ox + sx1]
        src = warped[sy0:sy1, sx0:sx1]
        tile *= (1.0 - src[:, :, 3:4])
        tile += src

    return flipped, damping


# ---------------------------------------------------------------------------
# 3. Procedural Natural Animation Curves (Idle, Wave, Combined 5.5s @ 20 fps)
# ---------------------------------------------------------------------------


def _eval_pose_idle(frame_idx: int, total_frames: int = 60) -> Dict[str, Any]:
    """Natural breathing Idle (3.0s @ 20 fps): breathe, head tilt, blink, staggered L/R ear twitch,
    lagged hair/scarf/jacket sway, 3-segment tail wag, planted boots (0 px heel slip).
    """
    u = frame_idx / float(total_frames)  # 0..1 exact periodic cycle
    ph = 2.0 * math.pi * u
    breathe = math.sin(ph)
    breathe_lag1 = math.sin(ph - 0.55)
    breathe_lag2 = math.sin(ph - 1.10)

    # Staggered wolf ear twitches (left ear around u=0.20, right ear around u=0.60!)
    def _ear_twitch(u_now: float, center: float, width: float = 0.075, amp: float = 11.0) -> float:
        d = (u_now - center) / width
        if abs(d) >= 1.0:
            return 0.0
        # Quick crisp flick & bounce-back (very expressive wolf ear!)
        return amp * math.sin(math.pi * (d + 1.0)) * (1.0 - abs(d))

    ear_l_ang = -_ear_twitch(u, 0.22, 0.085, 13.0) + 1.6 * breathe_lag1
    ear_r_ang = _ear_twitch(u, 0.62, 0.085, 13.0) - 1.6 * breathe_lag1

    # 3-segment lagged tail wag (2 smooth beats per 3s cycle!)
    t_ph = 2.0 * math.pi * (2.0 * u)
    tail_r = 9.5 * math.sin(t_ph)
    tail_m = 11.0 * math.sin(t_ph - 0.72)
    tail_t = 13.0 * math.sin(t_ph - 1.42)

    # Smooth 4-phase blink around frames 24..31 (open -> half -> closed -> half -> open)
    if frame_idx in (24, 30):
        eye_state = "half"
    elif frame_idx in (25, 26, 27, 28, 29):
        eye_state = "closed"
    else:
        eye_state = "open"

    return {
        "angles": {
            "root": 0.0,
            "hips": 0.5 * breathe,
            "torso": 1.3 * breathe,
            "head": -2.6 * math.sin(ph - 0.25),
            "boot_L": 0.0,
            "boot_R": 0.0,
            "thigh_L": -0.6 * breathe,
            "shin_L": 0.6 * breathe,
            "thigh_R": 0.6 * breathe,
            "shin_R": -0.6 * breathe,
            "tail_root": tail_r,
            "tail_mid": tail_m,
            "tail_tip": tail_t,
            "scarf_neck": -0.8 * breathe_lag1,
            "scarf_tail_root": 4.2 * breathe_lag1,
            "scarf_tail_tip": 6.8 * breathe_lag2,
            "jacket_flap_L_root": 1.4 * breathe_lag1,
            "jacket_flap_L_tip": 2.4 * breathe_lag2,
            "jacket_flap_R_root": -1.4 * breathe_lag1,
            "jacket_flap_R_tip": -2.4 * breathe_lag2,
            "sleeve_L": 2.6 * breathe_lag1,
            "forearm_L": 1.8 * breathe_lag2,
            "glove_L": 1.2 * breathe_lag2,
            "sleeve_R": -2.6 * breathe_lag1,
            "forearm_R": -1.6 * breathe_lag2,
            "glove_R": -1.0 * breathe_lag2,
            "ear_L": ear_l_ang,
            "ear_R": ear_r_ang,
            "hair_back_root": 1.8 * breathe_lag1,
            "hair_back_tip": 3.4 * breathe_lag2,
            "hair_side_L_root": 2.2 * breathe_lag1,
            "hair_side_L_tip": 4.2 * breathe_lag2,
            "hair_side_R_root": -2.2 * breathe_lag1,
            "hair_side_R_tip": -4.2 * breathe_lag2,
        },
        "trans": {
            "hips": (0.0, -2.0 * breathe),
            "torso": (0.0, -2.4 * breathe),
        },
        "eye_state": eye_state,
        "hand_L_state": "fist",
    }


def _eval_pose_wave(frame_idx: int, total_frames: int = 60) -> Dict[str, Any]:
    """Friendly screen-left arm wave (3.0s @ 20 fps): shoulder raises -> elbow bends ->
    hand opens (fist -> mid -> open) -> 2 clear wrist wave cycles -> smooth return.
    Never drags scarf, pouch, or tail!
    """
    pose = _eval_pose_idle(frame_idx, total_frames=total_frames)
    ang = pose["angles"]
    u = frame_idx / float(total_frames)

    # Smooth raise (u: 0.05..0.24), hold & wave (0.24..0.76), smooth lower (0.76..0.95)
    if u < 0.05 or u > 0.95:
        lift = 0.0
    elif u < 0.24:
        lift = _smootherstep((u - 0.05) / 0.19)
    elif u <= 0.76:
        lift = 1.0
    else:
        lift = 1.0 - _smootherstep((u - 0.76) / 0.19)

    # 2 full cheerful wrist wave beats during the raised window [0.22..0.78]
    if 0.22 <= u <= 0.78:
        wu = (u - 0.22) / 0.56  # 0..1
        env = math.sin(math.pi * wu) ** 0.75
        wave_osc = math.sin(2.0 * math.pi * 2.0 * wu) * env  # 2 complete left-right cycles!
    else:
        wave_osc = 0.0

    # Screen-left arm kinematics (Y-down: +deg = clockwise = raising left arm outward & UP!)
    # Shoulder raises +96 deg (arm extends cleanly out-left clear of hair!)
    # Elbow bends +48 deg (forearm points up-left with open 5-finger palm fully clear of side hair!)
    # Wrist waves +-24 deg cleanly on open 5-finger palm!
    ang["sleeve_L"] = 96.0 * lift + 4.5 * wave_osc
    ang["forearm_L"] = 48.0 * lift + 9.0 * wave_osc
    ang["glove_L"] = 24.0 * wave_osc

    # Subtle friendly head tilt & slight right-arm counter-balance while waving
    ang["head"] += -4.5 * lift + 1.4 * wave_osc
    ang["torso"] += 1.6 * lift
    ang["sleeve_R"] += -3.5 * lift

    # Hand sprite swap state: fist -> mid -> open (during wave!) -> mid -> fist
    if lift < 0.35:
        hand_state = "fist"
    elif lift < 0.78:
        hand_state = "mid"
    else:
        hand_state = "open"

    # Expressive blink during wave around frames 34..40
    if frame_idx in (34, 40):
        pose["eye_state"] = "half"
    elif frame_idx in (35, 36, 37, 38, 39):
        pose["eye_state"] = "closed"
    else:
        pose["eye_state"] = "open"

    pose["hand_L_state"] = hand_state
    return pose


def _eval_pose_combined(frame_idx: int, total_frames: int = 110) -> Dict[str, Any]:
    """Combined 5.5-second loop at 20 fps (110 frames): 50 frames Idle -> 60 frames Wave, seamless loop!"""
    if frame_idx < 50:
        return _eval_pose_idle(frame_idx, total_frames=50)
    return _eval_pose_wave(frame_idx - 50, total_frames=60)


def _solve_bone_transforms(bones: Sequence[Dict[str, Any]], pose: Dict[str, Any]) -> Dict[str, np.ndarray]:
    angles = pose["angles"]
    trans = pose.get("trans", {})
    mats: Dict[str, np.ndarray] = {}
    for b in bones:
        nm = b["name"]
        parent = b["parent"]
        p_mat = mats[parent] if parent is not None else np.eye(3, dtype=np.float64)
        tx, ty = trans.get(nm, (0.0, 0.0))
        local = _rot_mat(b["pivot"], float(angles.get(nm, 0.0)), tx=tx, ty=ty)
        mats[nm] = p_mat @ local
    return mats


# ---------------------------------------------------------------------------
# 4. Complete Scene Renderer (36 Visible Layers + 9 Patches + Sprite Swaps)
# ---------------------------------------------------------------------------


def _prep_premul_crop(im_rgba: np.ndarray) -> Optional[Tuple[np.ndarray, Tuple[int, int]]]:
    ys, xs = np.where(im_rgba[:, :, 3] > 0)
    if len(xs) == 0:
        return None
    x0, y0 = max(0, int(xs.min()) - 1), max(0, int(ys.min()) - 1)
    x1, y1 = min(im_rgba.shape[1], int(xs.max()) + 2), min(im_rgba.shape[0], int(ys.max()) + 2)
    crop = im_rgba[y0:y1, x0:x1].astype(np.float32) / 255.0
    crop[:, :, :3] *= crop[:, :, 3:4]
    return crop, (x0, y0)


def _load_scaled_rgba(path: Path, target_wh: Tuple[int, int]) -> np.ndarray:
    im = Image.open(path).convert("RGBA").resize(target_wh, Image.Resampling.LANCZOS)
    return np.asarray(im)


def _render_clip(
    clip_name: str,
    n_frames: int,
    eval_fn,
    rig_spec: Dict[str, Any],
    render_items: List[Dict[str, Any]],
    eye_sprites: Dict[str, Dict[str, Tuple[np.ndarray, Tuple[int, int]]]],
    hand_sprites: Dict[str, Tuple[np.ndarray, Tuple[int, int]]],
    out_frames_dir: Path,
) -> Dict[str, Any]:
    out_frames_dir.mkdir(parents=True, exist_ok=True)
    cw, ch = rig_spec["canvas_size_wh"]
    pad_l, _, pad_t, _ = rig_spec["padding_lrtb"]
    bones = rig_spec["bones"]

    skeleton_lines: List[List[List[float]]] = []
    frame_meta: List[Dict[str, Any]] = []
    total_flipped = 0
    max_heel_slip_px = 0.0
    heel_rest: Dict[str, np.ndarray] = {}

    for i in range(n_frames):
        pose = eval_fn(i, n_frames)
        mats = _solve_bone_transforms(bones, pose)

        # Record skeleton lines for Studio overlay + check heel slip on both boots!
        segs: List[List[float]] = []
        for b in bones:
            m = mats[b["name"]]
            p0 = (m @ np.array([b["pivot"][0], b["pivot"][1], 1.0]))[:2] + np.array([pad_l, pad_t])
            p1 = (m @ np.array([b["tip"][0], b["tip"][1], 1.0]))[:2] + np.array([pad_l, pad_t])
            segs.append([round(float(p0[0]), 2), round(float(p0[1]), 2), round(float(p1[0]), 2), round(float(p1[1]), 2)])
            if b["name"] in ("boot_L", "boot_R"):
                if i == 0:
                    heel_rest[b["name"]] = p0.copy()
                else:
                    slip = float(np.linalg.norm(p0 - heel_rest[b["name"]]))
                    if slip > max_heel_slip_px:
                        max_heel_slip_px = slip
        skeleton_lines.append(segs)

        canvas = np.zeros((ch, cw, 4), dtype=np.float32)
        eye_st = pose["eye_state"]
        hand_st = pose["hand_L_state"]
        frame_flipped = 0

        for item in render_items:
            kind = item["kind"]
            if kind == "eye_slot":
                side = item["side"]
                tex, org = eye_sprites[side][eye_st]
                _render_rigid_premul(canvas, tex, org, mats["head"], pad_l, pad_t)
            elif kind == "hand_L_slot":
                tex, org = hand_sprites[hand_st]
                _render_rigid_premul(canvas, tex, org, mats["glove_L"], pad_l, pad_t)
            elif kind == "soft_mesh":
                fl, _ = _render_mesh_premul(canvas, item["mesh"], mats, pad_l, pad_t)
                frame_flipped += fl
            else:
                _render_rigid_premul(canvas, item["tex"], item["origin"], mats[item["bone"]], pad_l, pad_t)

        total_flipped += frame_flipped

        # Unpremultiply cleanly to straight RGBA8
        a_ch = np.clip(canvas[:, :, 3:4], 0.0, 1.0)
        rgb_ch = np.where(a_ch > 1e-5, np.clip(canvas[:, :, :3] / np.maximum(a_ch, 1e-5), 0.0, 1.0), 0.0)
        out_rgba = np.dstack([
            np.clip(np.rint(rgb_ch * 255.0), 0, 255).astype(np.uint8),
            np.clip(np.rint(a_ch * 255.0), 0, 255).astype(np.uint8),
        ])
        Image.fromarray(out_rgba, mode="RGBA").save(out_frames_dir / f"{i:03d}.png", compress_level=1)
        frame_meta.append({
            "frame": i,
            "eye_state": eye_st,
            "hand_L_state": hand_st,
            "flipped_triangles": frame_flipped,
        })

    # Loop seam check: compare last frame vs frame 0
    f0 = np.asarray(Image.open(out_frames_dir / "000.png")).astype(np.float32)
    flast = np.asarray(Image.open(out_frames_dir / f"{n_frames - 1:03d}.png")).astype(np.float32)
    loop_mean_diff = float(np.mean(np.abs(f0 - flast)))

    return {
        "clip": clip_name,
        "frames_count": n_frames,
        "fps": FPS,
        "duration_sec": round(n_frames / float(FPS), 2),
        "flipped_triangles_total": total_flipped,
        "max_heel_slip_px": round(max_heel_slip_px, 4),
        "loop_seam_mean_abs_diff": round(loop_mean_diff, 3),
        "lines": skeleton_lines,
        "frame_states": frame_meta,
    }


def _save_gif_from_frames(
    frames_dir: Path,
    n_frames: int,
    out_gif: Path,
    *,
    bg_rgb: Tuple[int, int, int] = (20, 26, 38),
    crop_box: Optional[Tuple[int, int, int, int]] = None,
    resize_wh: Optional[Tuple[int, int]] = None,
    header_text: Optional[str] = None,
    accent_rgb: Tuple[int, int, int] = (113, 239, 204),
    frame_labels: Optional[Sequence[str]] = None,
) -> Dict[str, Any]:
    """Assemble crisp 20 fps GIF (50 ms/frame, loop=0) from rendered straight-RGBA frames."""
    pil_frames: List[Image.Image] = []
    f_hdr = _load_font(16, bold=True)
    f_sub = _load_font(13, bold=False)
    hdr_h = 38 if header_text else 0

    for i in range(n_frames):
        im = Image.open(frames_dir / f"{i:03d}.png").convert("RGBA")
        if crop_box is not None:
            im = im.crop(crop_box)
        if resize_wh is not None:
            im = im.resize(resize_wh, Image.Resampling.LANCZOS)
        w, h = im.size
        card = Image.new("RGB", (w, h + hdr_h), bg_rgb)
        card.paste(im, (0, hdr_h), im)
        if header_text:
            dr = ImageDraw.Draw(card)
            dr.rectangle((0, 0, w, hdr_h), fill=(13, 18, 28))
            dr.rectangle((0, hdr_h - 2, w, hdr_h), fill=accent_rgb)
            dr.text((12, 9), header_text, fill=accent_rgb, font=f_hdr)
            if frame_labels:
                dr.text((w - 130, 11), frame_labels[i], fill=(190, 206, 226), font=f_sub)
        pil_frames.append(card.convert("P", palette=Image.Palette.ADAPTIVE, colors=256))

    out_gif.parent.mkdir(parents=True, exist_ok=True)
    pil_frames[0].save(
        out_gif,
        format="GIF",
        save_all=True,
        append_images=pil_frames[1:],
        duration=FRAME_DURATION_MS,
        loop=0,
        optimize=False,
        disposal=2,
    )
    return {
        "file": str(out_gif.name),
        "n_frames": n_frames,
        "duration_ms": FRAME_DURATION_MS,
        "fps": FPS,
        "size_bytes": out_gif.stat().st_size,
        "sha256": sha256_file(out_gif),
    }


def _render_rig_board(
    rest_rgba_path: Path,
    rig_spec: Dict[str, Any],
    w02_manifest: Dict[str, Any],
    out_path: Path,
) -> None:
    """Render an ultra-clear Godot-style skeleton & parent-hierarchy board matching docs/showcase/chibi/rig-board.png."""
    rest = Image.open(rest_rgba_path).convert("RGBA")
    cw, ch = 1520, 960
    board = Image.new("RGB", (cw, ch), (11, 19, 32))
    draw = ImageDraw.Draw(board)
    f_brand = _load_font(18, bold=True)
    f_title = _load_font(34, bold=True)
    f_hdr = _load_font(15, bold=True)
    f_row = _load_font(14, bold=False)

    MINT = (113, 239, 204)
    GOLD = (255, 194, 118)
    MUTED = (175, 195, 221)
    CARD = (25, 38, 56)

    draw.text((36, 26), "2.5D   /   CHARACTER STUDIO", fill=MINT, font=f_brand)
    draw.text((1260, 26), "WOLF LAB   /   RIG A", fill=MUTED, font=f_brand)
    draw.text((36, 62), f"Sơ đồ xương phân cấp ({len(rig_spec['bones'])} xương · {w02_manifest['visible_layer_count']} lớp)", fill=(255, 255, 255), font=f_title)

    # Left card: character + real rig bones & parent links
    card_box = (36, 122, 690, 916)
    draw.rectangle(card_box, fill=CARD, outline=(48, 66, 91), width=1)
    box_w, box_h = card_box[2] - card_box[0] - 24, card_box[3] - card_box[1] - 24
    sf = min(box_w / float(rest.width), box_h / float(rest.height))
    rw, rh = int(round(rest.width * sf)), int(round(rest.height * sf))
    ox = card_box[0] + (card_box[2] - card_box[0] - rw) // 2
    oy = card_box[1] + (card_box[3] - card_box[1] - rh) // 2
    rest_s = rest.resize((rw, rh), Image.Resampling.LANCZOS)
    board.paste(rest_s, (ox, oy), rest_s)

    pad_l, _, pad_t, _ = rig_spec["padding_lrtb"]
    bone_map = {b["name"]: b for b in rig_spec["bones"]}

    def pt_scr(p: Sequence[float]) -> Tuple[int, int]:
        return (
            int(round(ox + (float(p[0]) + pad_l) * sf)),
            int(round(oy + (float(p[1]) + pad_t) * sf)),
        )

    # Parent dashed links
    for b in rig_spec["bones"]:
        if b["parent"] is not None:
            p_a = pt_scr(bone_map[b["parent"]]["pivot"])
            p_b = pt_scr(b["pivot"])
            draw.line((p_a, p_b), fill=(180, 210, 240), width=1)

    # Bone lines + pivot dots
    for b in rig_spec["bones"]:
        p_a = pt_scr(b["pivot"])
        p_b = pt_scr(b["tip"])
        col_b = GOLD if b["kind"] == "arm_wave" else (MINT if b["kind"] != "soft_chain" else (120, 200, 255))
        draw.line((p_a, p_b), fill=(11, 19, 32), width=6)
        draw.line((p_a, p_b), fill=col_b, width=3)
    for b in rig_spec["bones"]:
        p_a = pt_scr(b["pivot"])
        draw.ellipse((p_a[0] - 5, p_a[1] - 5, p_a[0] + 5, p_a[1] + 5), fill=(11, 19, 32))
        draw.ellipse((p_a[0] - 3, p_a[1] - 3, p_a[0] + 3, p_a[1] + 3), fill=GOLD)

    # Right table: two columns listing all bones + parent + role
    tx_base = 720
    col_w = 380
    for ci in range(2):
        cx0 = tx_base + ci * (col_w + 16)
        draw.text((cx0 + 8, 126), "XƯƠNG", fill=MUTED, font=f_hdr)
        draw.text((cx0 + 185, 126), "CHA", fill=MUTED, font=f_hdr)
        draw.text((cx0 + 300, 126), "LOẠI", fill=MUTED, font=f_hdr)

    half = math.ceil(len(rig_spec["bones"]) / 2.0)
    for idx, b in enumerate(rig_spec["bones"]):
        ci = 0 if idx < half else 1
        ri = idx if idx < half else idx - half
        cx0 = tx_base + ci * (col_w + 16)
        cy0 = 156 + ri * 38
        if ri % 2 == 0:
            draw.rectangle((cx0, cy0 - 4, cx0 + col_w, cy0 + 28), fill=CARD)
        draw.text((cx0 + 8, cy0 + 2), b["name"], fill=(242, 246, 252), font=f_row)
        p_txt = b["parent"] if b["parent"] else "root"
        draw.text((cx0 + 185, cy0 + 2), p_txt, fill=MINT if b["parent"] else GOLD, font=f_row)
        kind_short = {
            "structural": "struct",
            "limb_anchor": "anchor",
            "limb": "limb",
            "soft_chain": "soft_mesh",
            "apparel": "apparel",
            "arm_wave": "arm_wave",
            "arm": "arm",
            "ear": "ear",
        }.get(b["kind"], b["kind"][:9])
        draw.text((cx0 + 300, cy0 + 2), kind_short, fill=MUTED, font=f_row)

    draw.text((720, 882), "Chấm cam: Pivot  ·  Nét xanh ngọc: Xương chính  ·  Xanh lam: Chuỗi mesh mềm  ·  Vàng: Tay vẫy chào", fill=MUTED, font=f_hdr)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    board.save(out_path, format="PNG")


# ---------------------------------------------------------------------------
# 5. Public Entrypoint: Run Complete W03 for Character A
# ---------------------------------------------------------------------------


def run_w03_rig_and_animate(
    char_dir: Path,
    w02_manifest: Dict[str, Any],
) -> Dict[str, Any]:
    """Build rig + soft meshes, render Idle (60f), Wave (60f), Combined (110f) at 20 fps, and export GIFs + boards."""
    char_dir = Path(char_dir).resolve()
    rig_spec = build_wolf_rig_spec(w02_manifest, scale=WORK_SCALE)
    sw, sh = rig_spec["work_size_wh"]
    cw, ch = rig_spec["canvas_size_wh"]
    pad_l, _, pad_t, _ = rig_spec["padding_lrtb"]
    bone_map = {b["name"]: b for b in rig_spec["bones"]}
    soft_chains = rig_spec["soft_mesh_chains"]

    # Map every visible layer -> driving bone (either exact bone name or parent structural bone)
    layer_bone_override = {
        "face_base": "head",
        "mouth": "head",
        "brow_L": "head",
        "brow_R": "head",
        "hair_front": "head",
        "shirt_inner": "torso",
        "shorts": "hips",
        "belt": "hips",
        "pouch": "hips",
        "thigh_strap_L": "thigh_L",
    }

    # Build ordered render items (visible layers + bounded occlusion patches + sprite slots)
    render_items: List[Dict[str, Any]] = []

    # 1. Load occlusion patches at their exact behind-layer z_index
    patch_bone_map = {
        "face_under_eyes": "head",
        "head_behind_ears": "head",
        "face_behind_hair": "head",
        "neck_behind_scarf": "torso",
        "torso_behind_arm_L": "torso",
        "torso_behind_scarf": "torso",
        "tail_root": "tail_root",
        "elbow_L_cushion": "forearm_L",
        "wrist_L_cushion": "forearm_L",
        "hair_seam_bridge": "head",
        "knee_seam_bridge": "hips",
    }
    for pm in w02_manifest["patches"]:
        arr = _load_scaled_rgba(char_dir / pm["file"], (sw, sh))
        prep = _prep_premul_crop(arr)
        if prep is None:
            continue
        tex, org = prep
        render_items.append({
            "name": f"patch:{pm['name']}",
            "z": int(pm["z"]),
            "kind": "rigid",
            "bone": patch_bone_map.get(pm["name"], "torso"),
            "tex": tex,
            "origin": org,
        })

    # 2. Load visible layers (skipping eye_L/R & glove_L which are driven via sprite-swap slots!)
    eye_skip = {"eye_L_iris", "eye_L_lash", "eye_R_iris", "eye_R_lash"}
    mesh_stats: Dict[str, Any] = {}

    for lm in w02_manifest["layers_visible"]:
        nm = lm["name"]
        if nm in eye_skip:
            continue
        if nm == "glove_L":
            render_items.append({"name": "glove_L", "z": int(lm["z"]), "kind": "hand_L_slot"})
            continue
        arr = _load_scaled_rgba(char_dir / lm["file"], (sw, sh))
        if nm in soft_chains:
            mesh = _build_chain_mesh(arr, soft_chains[nm], bone_map)
            if mesh is not None:
                mesh_stats[nm] = {
                    "bones": list(soft_chains[nm]),
                    "vertices": int(len(mesh["uv"])),
                    "triangles": int(len(mesh["tris"])),
                }
                render_items.append({
                    "name": nm,
                    "z": int(lm["z"]),
                    "kind": "soft_mesh",
                    "mesh": mesh,
                })
        else:
            prep = _prep_premul_crop(arr)
            if prep is None:
                continue
            tex, org = prep
            render_items.append({
                "name": nm,
                "z": int(lm["z"]),
                "kind": "rigid",
                "bone": layer_bone_override.get(nm, nm),
                "tex": tex,
                "origin": org,
            })

    # Add L & R eye sprite-swap slots at exact z_index between face_base (80) and hair_front (100)!
    render_items.append({"name": "eye_L_slot", "z": 86, "kind": "eye_slot", "side": "L"})
    render_items.append({"name": "eye_R_slot", "z": 90, "kind": "eye_slot", "side": "R"})
    render_items.sort(key=lambda r: (r["z"], r["name"]))

    # 3. Load eye & hand expression sprites at work scale
    eye_sprites: Dict[str, Dict[str, Tuple[np.ndarray, Tuple[int, int]]]] = {"L": {}, "R": {}}
    for side in ("L", "R"):
        for st in ("open", "half", "closed"):
            arr = _load_scaled_rgba(char_dir / f"expressions/eye_{side}_{st}.png", (sw, sh))
            prep = _prep_premul_crop(arr)
            assert prep is not None, f"Empty eye sprite {side}_{st}"
            eye_sprites[side][st] = prep

    hand_sprites: Dict[str, Tuple[np.ndarray, Tuple[int, int]]] = {}
    for st in ("fist", "mid", "open"):
        arr = _load_scaled_rgba(char_dir / f"expressions/hand_L_{st}.png", (sw, sh))
        prep = _prep_premul_crop(arr)
        assert prep is not None, f"Empty hand sprite {st}"
        hand_sprites[st] = prep

    # 4. Save padded rest pose PNG (for Studio Still panel & rig board)
    src_rgba_s = Image.open(char_dir.parent / "w01/A_rgba.png").convert("RGBA").resize((sw, sh), Image.Resampling.LANCZOS)
    rest_canvas = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    rest_canvas.paste(src_rgba_s, (pad_l, pad_t))
    rest_path = char_dir / "rest.png"
    rest_canvas.save(rest_path, format="PNG")

    # 5. Also save Studio-ready scaled layers (for fast crisp layer inspection in Godot Studio!)
    studio_layers_dir = char_dir / "layers"
    studio_layers_dir.mkdir(parents=True, exist_ok=True)
    for lm in w02_manifest["layers_visible"]:
        im_l = Image.open(char_dir / lm["file"]).convert("RGBA").resize((sw, sh), Image.Resampling.LANCZOS)
        padded_l = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
        padded_l.paste(im_l, (pad_l, pad_t))
        padded_l.save(studio_layers_dir / f"{lm['name']}.png", compress_level=2)

    # 6. Render all 3 clips: Idle (60f), Wave (60f), Combined (110f = 5.5s @ 20 fps)
    idle_res = _render_clip("idle", 60, _eval_pose_idle, rig_spec, render_items, eye_sprites, hand_sprites, char_dir / "frames_idle")
    wave_res = _render_clip("wave", 60, _eval_pose_wave, rig_spec, render_items, eye_sprites, hand_sprites, char_dir / "frames_wave")
    comb_res = _render_clip("combined", 110, _eval_pose_combined, rig_spec, render_items, eye_sprites, hand_sprites, char_dir / "frames_combined")

    # 7. Export all required 20 fps GIFs (full body + focused close-ups!)
    gifs_dir = char_dir / "gifs"
    gifs_dir.mkdir(parents=True, exist_ok=True)

    full_crop = (40, 20, cw - 30, ch - 10)
    full_sz = (440, 580)
    gif_info: Dict[str, Any] = {}
    gif_info["idle"] = _save_gif_from_frames(
        char_dir / "frames_idle", 60, gifs_dir / "A_idle.gif",
        crop_box=full_crop, resize_wh=full_sz,
        header_text="WOLF A · Idle (3.0s · 20 fps · 60 khung)",
        frame_labels=[f"Khung {i + 1:02d}/60" for i in range(60)],
    )
    gif_info["wave"] = _save_gif_from_frames(
        char_dir / "frames_wave", 60, gifs_dir / "A_wave.gif",
        crop_box=full_crop, resize_wh=full_sz,
        header_text="WOLF A · Vẫy chào (3.0s · 20 fps · 60 khung)",
        accent_rgb=(255, 194, 118),
        frame_labels=[f"Khung {i + 1:02d}/60" for i in range(60)],
    )
    gif_info["combined"] = _save_gif_from_frames(
        char_dir / "frames_combined", 110, gifs_dir / "A_combined.gif",
        crop_box=full_crop, resize_wh=full_sz,
        header_text="WOLF A · Idle + Vẫy chào (5.5s · 20 fps · 110 khung)",
        frame_labels=[f"{'Idle' if i < 50 else 'Wave'}  {i + 1:03d}/110" for i in range(110)],
    )

    # Focused close-up GIFs for W05 showcase (eyes & ears, waving hand & coat, wagging tail!)
    # Compute crop boxes directly from scaled landmarks (no hardcoded magic!)
    ex_mid = int(round(pad_l + 0.5 * (w02_manifest["anchors"]["eye_L"][0] + w02_manifest["anchors"]["eye_R"][0]) * WORK_SCALE))
    ey_mid = int(round(pad_t + 0.5 * (w02_manifest["anchors"]["eye_L"][1] + w02_manifest["anchors"]["eye_R"][1]) * WORK_SCALE))
    eye_ear_crop = (max(0, ex_mid - 200), max(0, ey_mid - 250), min(cw, ex_mid + 180), min(ch, ey_mid + 110))
    gif_info["closeup_eyes_ears"] = _save_gif_from_frames(
        char_dir / "frames_idle", 60, gifs_dir / "A_closeup_eyes_ears.gif",
        crop_box=eye_ear_crop, resize_wh=(400, 380),
        header_text="Cận cảnh · Chớp mắt & giật tai lệch nhịp",
    )

    sh_x = int(round(pad_l + bone_map["sleeve_L"]["pivot"][0]))
    sh_y = int(round(pad_t + bone_map["sleeve_L"]["pivot"][1]))
    hand_crop = (max(0, sh_x - 260), max(0, sh_y - 210), min(cw, sh_x + 170), min(ch, sh_y + 220))
    gif_info["closeup_hand_coat"] = _save_gif_from_frames(
        char_dir / "frames_wave", 60, gifs_dir / "A_closeup_hand_coat.gif",
        crop_box=hand_crop, resize_wh=(400, 400),
        header_text="Cận cảnh · Vẫy bàn tay mở & áo khoác / khăn",
        accent_rgb=(255, 194, 118),
    )

    tl_x = int(round(pad_l + bone_map["tail_mid"]["pivot"][0]))
    tl_y = int(round(pad_t + bone_map["tail_mid"]["pivot"][1]))
    tail_crop = (max(0, tl_x - 180), max(0, tl_y - 160), min(cw, tl_x + 210), min(ch, tl_y + 180))
    gif_info["closeup_tail"] = _save_gif_from_frames(
        char_dir / "frames_idle", 60, gifs_dir / "A_closeup_tail.gif",
        crop_box=tail_crop, resize_wh=(400, 350),
        header_text="Cận cảnh · Đuôi 3 đốt trễ pha sau áo & tay",
    )

    # 8. Render rig-board.png from actual rig data
    _render_rig_board(rest_path, rig_spec, w02_manifest, char_dir / "rig-board.png")

    # 9. Write Studio-compatible rig.json (supports dynamic bone/layer count & multi-clip playback!)
    studio_bones_list: List[Dict[str, Any]] = []
    for lm in w02_manifest["layers_visible"]:
        studio_bones_list.append({
            "name": lm["name"],
            "parent": lm["parent"],
            "pixels": lm["pixels"],
            "z": lm["z"],
            "material": lm["material"],
            "source_kind": lm["source_kind"],
            "needs_review": lm["needs_review"],
            "pivot": [round(float(lm["pivot"][0]) * WORK_SCALE, 2), round(float(lm["pivot"][1]) * WORK_SCALE, 2)],
            "tip": [round(float(lm["tip"][0]) * WORK_SCALE, 2), round(float(lm["tip"][1]) * WORK_SCALE, 2)],
            "layer_file": f"layers/{lm['name']}.png",
        })

    rig_json = {
        "profile": "wolf_lab",
        "version": "wolf_01_v1",
        "character": "A",
        "playback_mode": "pre_rendered_cpu_from_hierarchical_rig_and_soft_mesh",
        "fps": FPS,
        "frame_duration_ms": FRAME_DURATION_MS,
        "frames": comb_res["frames_count"],
        "source_size": rig_spec["work_size_wh"],
        "canvas_size": rig_spec["canvas_size_wh"],
        "padding": 0,
        "padding_lrtb": rig_spec["padding_lrtb"],
        "review": False,
        "bones": studio_bones_list,
        "skeleton_bones": rig_spec["bones"],
        "soft_meshes": mesh_stats,
        "lines": comb_res["lines"],
        "default_clip": "combined",
        "clips": {
            "combined": {
                "label_vi": "Kết hợp",
                "label_en": "Combined",
                "dir": "frames_combined",
                "frames": comb_res["frames_count"],
                "fps": FPS,
                "lines": comb_res["lines"],
            },
            "idle": {
                "label_vi": "Idle",
                "label_en": "Idle",
                "dir": "frames_idle",
                "frames": idle_res["frames_count"],
                "fps": FPS,
                "lines": idle_res["lines"],
            },
            "wave": {
                "label_vi": "Vẫy chào",
                "label_en": "Wave",
                "dir": "frames_wave",
                "frames": wave_res["frames_count"],
                "fps": FPS,
                "lines": wave_res["lines"],
            },
        },
        "metrics": {
            "idle": {k: v for k, v in idle_res.items() if k not in ("lines", "frame_states")},
            "wave": {k: v for k, v in wave_res.items() if k not in ("lines", "frame_states")},
            "combined": {k: v for k, v in comb_res.items() if k not in ("lines", "frame_states")},
        },
        "gifs": gif_info,
    }
    (char_dir / "rig.json").write_text(json.dumps(rig_json, indent=2, ensure_ascii=False), encoding="utf-8")

    # 10. Generate 2-background visual QA contact sheets (dark + light) across key frames
    # (closed eyes, ear twitch, waving open hand peak, tail extremes, scarf lag!)
    _render_2bg_keyframe_qa(char_dir, char_dir / "checks/A_keyframes_2bg_qa.png")

    return {
        "stage": "W03",
        "skeleton_bone_count": len(rig_spec["bones"]),
        "visible_layer_count": len(studio_bones_list),
        "soft_mesh_count": len(mesh_stats),
        "metrics": rig_json["metrics"],
        "gifs": gif_info,
    }


def _render_2bg_keyframe_qa(char_dir: Path, out_path: Path) -> None:
    """Render key motion frames on both dark and light backgrounds for visual QA (W04)."""
    picks = [
        ("frames_idle", 0, "Idle f00 (Nghỉ)"),
        ("frames_idle", 13, "Idle f13 (Giật tai L)"),
        ("frames_idle", 27, "Idle f27 (Nhắm mắt)"),
        ("frames_wave", 12, "Wave f12 (Tay mở giữa)"),
        ("frames_wave", 25, "Wave f25 (Vẫy tay mở 1)"),
        ("frames_wave", 37, "Wave f37 (Vẫy + nhắm mắt)"),
    ]
    tw, th = 220, 290
    pad = 12
    hdr = 52
    cw = pad + len(picks) * (tw + pad)
    ch = hdr + 2 * (th + 28) + pad
    sheet = Image.new("RGB", (cw, ch), (11, 19, 32))
    dr = ImageDraw.Draw(sheet)
    f_title = _load_font(20, bold=True)
    fs = _load_font(12, bold=True)
    dr.text((pad, 14), "W03/W04 · Kiểm tra khung then chốt trên 2 nền (Tối & Sáng) — Mắt nhắm, tai, vẫy tay, khăn, đuôi", fill=(113, 239, 204), font=f_title)

    for row_i, (bg_col, bg_tag) in enumerate([((22, 26, 36), "Nền tối"), ((245, 245, 245), "Nền sáng")]):
        y0 = hdr + row_i * (th + 28)
        for ci, (fdir, fidx, lbl) in enumerate(picks):
            x0 = pad + ci * (tw + pad)
            im = Image.open(char_dir / fdir / f"{fidx:03d}.png").convert("RGBA")
            # Crop cleanly around character
            im = im.crop((40, 20, im.width - 30, im.height - 10)).resize((tw, th), Image.Resampling.LANCZOS)
            panel = Image.new("RGB", (tw, th), bg_col)
            panel.paste(im, (0, 0), im)
            dr.text((x0 + 4, y0), f"{lbl} · {bg_tag}", fill=(225, 234, 246), font=fs)
            sheet.paste(panel, (x0, y0 + 20))
            dr.rectangle((x0, y0 + 20, x0 + tw, y0 + 20 + th), outline=(64, 82, 108), width=1)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, format="PNG")
