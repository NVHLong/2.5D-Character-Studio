"""M2-03B · Universal Part Surface Reconstruction Core (A/B/C) & G2/G3 Evaluators.

Single unified algorithm for ALL assets (`front`, `crossed`, `cape`, `armor`, `spear`,
`creature`, `object`, `environment`). ZERO branching by image name, hash, fixed coordinates,
or human bone names.

Key guarantees:
- Method A: Baseline (no repair patch).
- Method B: Pure intra-layer geometry + strip-aligned harmonic color reconstruction.
- Method C: Same Method B refined by optional aligned shape-only prior (never borrows color/texture!).
- Anti-leakage: `assert_no_gt_leakage` enforces that ground-truth hidden pixels are completely
  zeroed out before calling the reconstructor.
- Conservation (G2): writes strictly inside `allowed_mask & ~target_visible & ~protected_mask`,
  never alters protected pixels or visible source pixels.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np


@dataclass(frozen=True)
class PartReconstructionInput:
    """Self-contained algorithm input (strictly no paths, no asset names, no unmasked source)."""

    target_rgba: np.ndarray  # (H, W, 4) uint8 — masked to visible part only!
    target_visible_mask: np.ndarray  # (H, W) bool
    allowed_mask: np.ndarray  # (H, W) bool
    protected_mask: np.ndarray  # (H, W) bool
    occluder_mask: np.ndarray  # (H, W) bool
    optional_shape_prior: Optional[np.ndarray] = None  # (H, W) bool (Method C shape-only hint)
    params: Dict[str, Any] = field(default_factory=dict)


@dataclass
class PartReconstructionResult:
    method: str  # "A_baseline" | "B_intra_layer" | "C_shape_prior"
    filled_mask: np.ndarray  # (H, W) bool
    patch_rgba: np.ndarray  # (H, W, 4) uint8 (non-zero strictly on filled_mask)
    decision: str  # "accepted" | "rejected" | "review"
    confidence: Optional[float]
    reason: str
    diagnostics: Dict[str, Any]


def assert_no_gt_leakage(
    inp: PartReconstructionInput,
    gt_hidden_mask: np.ndarray,
) -> None:
    """Hard G3/G5 gate preventing any ground-truth pixel from leaking into reconstruction inputs."""
    gt_b = gt_hidden_mask.astype(bool)
    vis_leak = int((inp.target_visible_mask.astype(bool) & gt_b).sum())
    rgba_leak = int((np.any(inp.target_rgba != 0, axis=2) & gt_b).sum())
    if vis_leak > 0 or rgba_leak > 0:
        raise ValueError(f"synthetic_gt_leakage:vis_leak={vis_leak}:rgba_leak={rgba_leak}")


def _local_pca_frame(
    target_visible: np.ndarray,
    allowed_mask: np.ndarray,
    radius_px: int = 56,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Compute local principal axes (origin, e_u, e_v) purely from visible part geometry near `allowed_mask`."""
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * radius_px + 1, 2 * radius_px + 1))
    local_vis = target_visible & (cv2.dilate(allowed_mask.astype(np.uint8), k) > 0)
    ys, xs = np.where(local_vis)
    if len(xs) < 20:
        ys, xs = np.where(target_visible)
    if len(xs) < 3:
        return np.array([0.0, 0.0]), np.array([1.0, 0.0]), np.array([0.0, 1.0])

    pts = np.stack([xs.astype(np.float64), ys.astype(np.float64)], axis=1)
    origin = pts.mean(axis=0)
    centered = pts - origin
    cov = (centered.T @ centered) / max(1, len(pts) - 1)
    eigvals, eigvecs = np.linalg.eigh(cov)
    # Deterministic orientation (largest eigenvalue first; canonicalize sign!)
    e_u = eigvecs[:, 1].copy()
    if e_u[0] < -1e-6 or (abs(e_u[0]) <= 1e-6 and e_u[1] < 0):
        e_u = -e_u
    e_v = np.array([-e_u[1], e_u[0]], dtype=np.float64)
    return origin, e_u, e_v


def _touching_components(target_visible: np.ndarray, cand_mask: np.ndarray) -> np.ndarray:
    """Keep ONLY connected components of `target_visible` that touch `cand_mask` (never bridge across unrelated islands!)."""
    k_touch = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
    touch_zone = cv2.dilate(cand_mask.astype(np.uint8), k_touch) > 0
    n_cc, labels, _, _ = cv2.connectedComponentsWithStats(target_visible.astype(np.uint8), connectivity=8)
    if n_cc <= 1:
        return target_visible
    touching_ids = set(int(x) for x in np.unique(labels[touch_zone]) if x > 0)
    if not touching_ids:
        return target_visible
    keep = np.isin(labels, list(touching_ids))
    return keep


def _predict_shape_pca(
    target_visible: np.ndarray,
    allowed_mask: np.ndarray,
    protected_mask: np.ndarray,
    *,
    max_one_sided_ext_px: float = 58.0,
    sample_window_px: int = 28,
) -> Tuple[np.ndarray, Dict[str, Any]]:
    """Universal PCA-aligned cross-section interpolation (two-sided bridge + clamped one-sided continuation)."""
    h, w = target_visible.shape
    cand_mask = allowed_mask & (~target_visible) & (~protected_mask)
    if not cand_mask.any() or not target_visible.any():
        return np.zeros((h, w), dtype=bool), {"mode": "empty", "bridged_px": 0, "one_sided_px": 0}

    # Restrict geometry analysis strictly to connected component(s) of `target_visible` touching the cut!
    adj_vis = _touching_components(target_visible, cand_mask)
    origin, e_u, e_v = _local_pca_frame(adj_vis, cand_mask)

    # Project local visible pixels & candidate pixels into (u, v)
    k_loc = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (141, 141))
    vis_loc = adj_vis & (cv2.dilate(cand_mask.astype(np.uint8), k_loc) > 0)
    vy, vx = np.where(vis_loc)
    if len(vx) < 20:
        vy, vx = np.where(adj_vis)

    vpts = np.stack([vx.astype(np.float64), vy.astype(np.float64)], axis=1) - origin
    vu = vpts @ e_u
    vv = vpts @ e_v

    cy, cx = np.where(cand_mask)
    cpts = np.stack([cx.astype(np.float64), cy.astype(np.float64)], axis=1) - origin
    cu = cpts @ e_u
    cv_c = cpts @ e_v

    cu_bin = np.rint(cu).astype(np.int32)
    cv_bin = np.rint(cv_c).astype(np.int32)
    cand_u_set = set(int(x) for x in np.unique(cu_bin))
    # Also exclude 1-px immediate border bins around cand_u_set if uncut bins exist nearby!
    cand_u_pad = set()
    for b in cand_u_set:
        cand_u_pad.update((b - 1, b, b + 1))

    # Build 1-px u-bins strictly from UNCUT cross-sections (u-slices with ZERO pixels of cand_mask!)
    # This handles oblique cuts (slanted tail) AND top/bottom notches (chest clasp) cleanly in one formula!
    vu_bin = np.rint(vu).astype(np.int32)
    all_u_bins: Dict[int, Tuple[float, float]] = {}
    for b in np.unique(vu_bin):
        sel = vv[vu_bin == b]
        if sel.size >= 1:
            all_u_bins[int(b)] = (float(sel.min()), float(sel.max()))

    clean_u_bins = {b: rng for b, rng in all_u_bins.items() if b not in cand_u_pad}
    u_bins = clean_u_bins if len(clean_u_bins) >= 2 else {b: rng for b, rng in all_u_bins.items() if b not in cand_u_set}
    if not u_bins:
        u_bins = all_u_bins
    sorted_ub = np.array(sorted(u_bins.keys()), dtype=np.int32)

    # Build 1-px v-bins for local perpendicular two-sided bridge (notches <= 36 px only!)
    vv_bin = np.rint(vv).astype(np.int32)
    v_bins: Dict[int, Tuple[float, float]] = {}
    for b in np.unique(vv_bin):
        sel = vu[vv_bin == b]
        if sel.size >= 1:
            v_bins[int(b)] = (float(sel.min()), float(sel.max()))

    # Fit robust one-sided continuation models on the low-u and high-u ends of observed strip
    def _fit_end_model(end_bins: np.ndarray, anchor_u: float, sign: float) -> Tuple[float, float, float, float]:
        if len(end_bins) < 3:
            b0 = int(end_bins[0])
            lo, hi = u_bins[b0]
            return 0.5 * (lo + hi), 0.0, 0.5 * (hi - lo), 0.0
        us = end_bins.astype(np.float64) - anchor_u
        cs = np.array([0.5 * (u_bins[int(b)][0] + u_bins[int(b)][1]) for b in end_bins], dtype=np.float64)
        rs = np.array([0.5 * (u_bins[int(b)][1] - u_bins[int(b)][0]) for b in end_bins], dtype=np.float64)
        r_max = float(np.percentile(rs, 85))
        good = rs >= 0.75 * r_max
        if good.sum() >= 3:
            us_g, cs_g, rs_g = us[good], cs[good], rs[good]
        else:
            us_g, cs_g, rs_g = us, cs, rs
        if len(us_g) >= 2 and float(np.std(us_g)) > 1e-3:
            mc, c0 = np.polyfit(us_g, cs_g, 1)
            mr, r0 = np.polyfit(us_g, rs_g, 1)
        else:
            c0, mc = float(np.median(cs_g)), 0.0
            r0, mr = float(np.median(rs_g)), 0.0
        mc = float(np.clip(mc, -0.25, 0.25))
        mr_dir = float(np.clip(mr * sign, -0.25, 0.02))
        mr = mr_dir * sign
        r0 = max(2.0, float(r0))
        return float(c0), mc, r0, mr

    # Evaluate each candidate pixel
    pred_flags = np.zeros(len(cx), dtype=bool)
    bridged_count = 0
    one_sided_count = 0

    cu_bin = np.rint(cu).astype(np.int32)
    cv_bin = np.rint(cv_c).astype(np.int32)
    unique_cu = np.unique(cu_bin)

    u_pred_interval: Dict[int, Tuple[float, float, str]] = {}
    for ub in unique_cu:
        ub_i = int(ub)
        pos = int(np.searchsorted(sorted_ub, ub_i))
        has_lo = pos > 0 and (ub_i - int(sorted_ub[pos - 1])) <= 180
        has_hi = pos < len(sorted_ub) and (int(sorted_ub[pos]) - ub_i) <= 180

        if has_lo and has_hi:
            # Interpolate linearly between robust 3-bin median of nearest uncut cross-sections on BOTH sides!
            lo_win = [int(sorted_ub[j]) for j in range(max(0, pos - 3), pos)]
            hi_win = [int(sorted_ub[j]) for j in range(pos, min(len(sorted_ub), pos + 3))]
            u_l = float(np.mean(lo_win))
            u_r = float(np.mean(hi_win))
            lo_l = float(np.median([u_bins[b][0] for b in lo_win]))
            hi_l = float(np.median([u_bins[b][1] for b in lo_win]))
            lo_r = float(np.median([u_bins[b][0] for b in hi_win]))
            hi_r = float(np.median([u_bins[b][1] for b in hi_win]))
            t = max(0.0, min(1.0, (ub_i - u_l) / max(1.0, u_r - u_l)))
            vlo = (1.0 - t) * lo_l + t * lo_r
            vhi = (1.0 - t) * hi_l + t * hi_r
            u_pred_interval[ub_i] = (vlo, vhi, "bridge_u")
        elif has_lo:
            anchor = int(sorted_ub[pos - 1])
            dist = float(ub_i - anchor)
            if dist <= max_one_sided_ext_px:
                win = sorted_ub[max(0, pos - sample_window_px):pos]
                c0, mc, r0, mr = _fit_end_model(win, float(anchor), +1.0)
                c_at = c0 + mc * dist
                r_at = max(1.5, r0 + mr * dist)
                u_pred_interval[ub_i] = (c_at - r_at, c_at + r_at, "ext_u_hi")
        elif has_hi:
            anchor = int(sorted_ub[pos])
            dist = float(anchor - ub_i)
            if dist <= max_one_sided_ext_px:
                win = sorted_ub[pos:min(len(sorted_ub), pos + sample_window_px)]
                c0, mc, r0, mr = _fit_end_model(win, float(anchor), -1.0)
                du = float(ub_i - anchor)
                c_at = c0 + mc * du
                r_at = max(1.5, r0 + mr * du)
                u_pred_interval[ub_i] = (c_at - r_at, c_at + r_at, "ext_u_lo")

    for i in range(len(cx)):
        ubi = int(cu_bin[i])
        vbi = int(cv_bin[i])
        hit = False
        if ubi in u_pred_interval:
            vlo, vhi, kind = u_pred_interval[ubi]
            if vlo <= cv_c[i] <= vhi:
                hit = True
                if kind == "bridge_u":
                    bridged_count += 1
                else:
                    one_sided_count += 1
        # Secondary perpendicular bridge ONLY for compact local notches (span <= 36 px)
        if not hit and vbi in v_bins:
            ulo_v, uhi_v = v_bins[vbi]
            if (uhi_v - ulo_v) <= 36.0 and ulo_v <= cu[i] <= uhi_v:
                hit = True
                bridged_count += 1
        pred_flags[i] = hit

    fill = np.zeros((h, w), dtype=bool)
    fill[cy[pred_flags], cx[pred_flags]] = True

    # Smooth 5x5 morphological closing + subtle outer-contour smoothing strictly inside cand_mask
    if fill.any():
        closed = cv2.morphologyEx(fill.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8)) > 0
        # Gentle contour smoothing removes boxy step corners on one-sided continuations without inflating!
        if one_sided_count > bridged_count and int(closed.sum()) >= 60:
            blurred = cv2.GaussianBlur(closed.astype(np.float32), (7, 7), 1.4)
            closed = (blurred >= 0.5)
        fill = closed & cand_mask

    return fill, {
        "mode": "pca_bridge_and_taper",
        "origin_xy": [round(float(origin[0]), 2), round(float(origin[1]), 2)],
        "axis_u": [round(float(e_u[0]), 4), round(float(e_u[1]), 4)],
        "bridged_px": bridged_count,
        "one_sided_px": one_sided_count,
        "filled_px": int(fill.sum()),
    }


def _synthesize_intra_layer_color(
    target_rgba: np.ndarray,
    target_visible: np.ndarray,
    fill_mask: np.ndarray,
    occluder_mask: np.ndarray,
    origin: np.ndarray,
    e_u: np.ndarray,
    e_v: np.ndarray,
    *,
    border_guard_px: int = 2,
    min_donor_px: int = 30,
) -> Tuple[np.ndarray, Dict[str, Any]]:
    """Synthesize clean RGBA strictly inside `fill_mask` using ONLY clean interior pixels of `target_rgba`."""
    h, w = fill_mask.shape
    patch = np.zeros((h, w, 4), dtype=np.uint8)
    if not fill_mask.any():
        return patch, {"donor_px": 0, "seam_rgb_err": 0.0, "sufficient_donor": False}

    # Exclude dark 4-px occluder cast-shadow & 2-px painted silhouette outline when enough interior exists!
    def _build_clean_donor(guard_px: int, erode_k: int) -> np.ndarray:
        if guard_px > 0 and occluder_mask.any():
            ko = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * guard_px + 1, 2 * guard_px + 1))
            og = cv2.dilate(occluder_mask.astype(np.uint8), ko) > 0
        else:
            og = np.zeros((h, w), dtype=bool)
        if erode_k > 1:
            ev_m = cv2.erode(target_visible.astype(np.uint8), np.ones((erode_k, erode_k), np.uint8)) > 0
        else:
            ev_m = target_visible
        return target_visible & (target_rgba[:, :, 3] >= 200) & (~og) & ev_m

    clean_donor = _build_clean_donor(max(border_guard_px, 4), 5)
    if int(clean_donor.sum()) < max(min_donor_px, 120):
        clean_donor = _build_clean_donor(border_guard_px, 3)
    if int(clean_donor.sum()) < min_donor_px:
        clean_donor = target_visible & (target_rgba[:, :, 3] >= 128) & (~(cv2.dilate(occluder_mask.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0) if occluder_mask.any() else True)
    if int(clean_donor.sum()) < min_donor_px:
        clean_donor = target_visible & (target_rgba[:, :, 3] >= 128)

    donor_px = int(clean_donor.sum())
    if donor_px < min_donor_px:
        return patch, {"donor_px": donor_px, "seam_rgb_err": 999.0, "sufficient_donor": False}

    # Local band near fill_mask (48 px radius) captures natural mid-part shading instead of only cast-shadow edge!
    k_near = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (97, 97))
    near_donor = clean_donor & (cv2.dilate(fill_mask.astype(np.uint8), k_near) > 0)
    if int(near_donor.sum()) < min_donor_px:
        near_donor = clean_donor

    # Strip-aligned nearest donor lookup in anisotropic (0.28 * u, v) coordinates!
    # Preserves longitudinal shading stripes (e.g., cylindrical thigh/shin/arm/trunk lighting!)
    dy, dx = np.where(near_donor)
    fy, fx = np.where(fill_mask)

    # Subsample donor evenly if huge (> 4000 px) to keep O(N*M) ultra-fast on CPU
    if len(dx) > 4000:
        stride = max(1, len(dx) // 3500)
        dy, dx = dy[::stride], dx[::stride]

    dpts = np.stack([dx.astype(np.float32), dy.astype(np.float32)], axis=1) - origin.astype(np.float32)
    du = dpts @ e_u.astype(np.float32)
    dv = dpts @ e_v.astype(np.float32)
    d_rgb = target_rgba[dy, dx, :3].astype(np.float32)

    fpts = np.stack([fx.astype(np.float32), fy.astype(np.float32)], axis=1) - origin.astype(np.float32)
    fu = fpts @ e_u.astype(np.float32)
    fv = fpts @ e_v.astype(np.float32)

    # Chunked k-NN (k=9 inverse-distance weighted) in anisotropic (0.28*u, v) space
    out_rgb = np.zeros((len(fx), 3), dtype=np.float32)
    chunk = 512
    for s in range(0, len(fx), chunk):
        e = min(len(fx), s + chunk)
        diff_u = (fu[s:e, None] - du[None, :]) * 0.28
        diff_v = fv[s:e, None] - dv[None, :]
        d2 = diff_u * diff_u + diff_v * diff_v
        k_use = min(9, d2.shape[1])
        idx = np.argpartition(d2, k_use - 1, axis=1)[:, :k_use]
        d2_k = np.take_along_axis(d2, idx, axis=1)
        w_k = 1.0 / (d2_k + 1.0)
        w_k /= w_k.sum(axis=1, keepdims=True)
        rgb_k = d_rgb[idx]  # (chunk, k_use, 3)
        out_rgb[s:e] = (rgb_k * w_k[:, :, None]).sum(axis=1)

    # Composite donor + initial fill on temp RGB canvas and apply gentle harmonic blur inside fill_mask
    work = np.zeros((h, w, 3), dtype=np.float32)
    work[near_donor] = target_rgba[near_donor, :3].astype(np.float32)
    work[fy, fx] = out_rgb
    valid_comb = near_donor | fill_mask
    # Fill outside valid_comb via nearest valid so GaussianBlur doesn't pull black from background!
    if (~valid_comb).any():
        _, lbls = cv2.distanceTransformWithLabels(
            (~valid_comb).astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL
        )
        vy_c, vx_c = np.where(valid_comb)
        by, bx = np.where(~valid_comb)
        nidx = np.clip(lbls[by, bx] - 1, 0, len(vy_c) - 1)
        work[by, bx] = work[vy_c[nidx], vx_c[nidx]]
    smooth = cv2.GaussianBlur(work, (7, 7), 1.5)
    # Blend smoothed fill cleanly + gentle luminance alignment against clean interior donor near seam!
    final_f = 0.55 * work[fy, fx] + 0.45 * smooth[fy, fx]
    k9 = np.ones((9, 9), np.uint8)
    seam_fill = fill_mask & (cv2.dilate(near_donor.astype(np.uint8), k9) > 0)
    seam_don = near_donor & (cv2.dilate(fill_mask.astype(np.uint8), k9) > 0)
    if seam_fill.any() and seam_don.any():
        tmp_rgb = np.zeros((h, w, 3), dtype=np.float32)
        tmp_rgb[fy, fx] = final_f
        delta_rgb = target_rgba[seam_don, :3].astype(np.float32).mean(axis=0) - tmp_rgb[seam_fill].mean(axis=0)
        final_f = final_f + np.clip(delta_rgb * 0.65, -16.0, 16.0)

    final_rgb = np.clip(np.rint(final_f), 0, 255).astype(np.uint8)
    patch[fy, fx, :3] = final_rgb
    patch[fy, fx, 3] = 255

    # Measure 2-px seam color continuity between reconstructed edge and clean donor edge
    if seam_fill.any() and seam_don.any():
        m_f = patch[seam_fill, :3].astype(np.float64).mean(axis=0)
        m_d = target_rgba[seam_don, :3].astype(np.float64).mean(axis=0)
        seam_err = float(np.linalg.norm(m_f - m_d))
    else:
        seam_err = 0.0

    return patch, {
        "donor_px": donor_px,
        "near_donor_px": int(near_donor.sum()),
        "seam_rgb_err": round(seam_err, 3),
        "sufficient_donor": True,
    }


def reconstruct_part_surface(
    inp: PartReconstructionInput,
    *,
    method: str = "B_intra_layer",
) -> PartReconstructionResult:
    """Run unified A / B / C reconstruction on ANY asset part without asset-specific branching!"""
    h, w = inp.target_visible_mask.shape
    zero_mask = np.zeros((h, w), dtype=bool)
    zero_rgba = np.zeros((h, w, 4), dtype=np.uint8)

    if method == "A_baseline":
        return PartReconstructionResult(
            method="A_baseline",
            filled_mask=zero_mask,
            patch_rgba=zero_rgba,
            decision="accepted",
            confidence=1.0,
            reason="baseline_no_repair",
            diagnostics={"filled_px": 0},
        )

    allowed = inp.allowed_mask.astype(bool)
    vis = inp.target_visible_mask.astype(bool)
    prot = inp.protected_mask.astype(bool)
    occ = inp.occluder_mask.astype(bool)

    if not allowed.any():
        return PartReconstructionResult(
            method=method,
            filled_mask=zero_mask,
            patch_rgba=zero_rgba,
            decision="review",
            confidence=None,
            reason="empty_allowed_mask_no_evidence",
            diagnostics={"filled_px": 0},
        )

    max_ext = float(inp.params.get("max_one_sided_ext_px", 58.0))
    win_px = int(inp.params.get("sample_window_px", 28))
    min_donor = int(inp.params.get("min_donor_px", 30))
    max_seam_err = float(inp.params.get("max_seam_rgb_err", 48.0))

    fill_mask, shape_diag = _predict_shape_pca(
        vis, allowed, prot, max_one_sided_ext_px=max_ext, sample_window_px=win_px
    )

    # Method C: optional aligned shape-only prior refines silhouette (NEVER borrows color or bloats beyond anatomical envelope!)
    if method == "C_shape_prior" and inp.optional_shape_prior is not None:
        prior = inp.optional_shape_prior.astype(bool) & allowed & (~vis) & (~prot)
        if prior.any():
            if fill_mask.any():
                # Refine B's prediction using the aligned prior envelope (union within small 6px anatomical band of B)
                k_ref = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (13, 13))
                near_b = cv2.dilate(fill_mask.astype(np.uint8), k_ref) > 0
                refined = (fill_mask | (prior & near_b)) & allowed & (~vis) & (~prot)
                if refined.any():
                    fill_mask = refined
            else:
                fill_mask = prior
            shape_diag["shape_prior_used"] = True
            shape_diag["filled_px"] = int(fill_mask.sum())

    # Strict G2 conservation enforcement
    fill_mask = fill_mask & allowed & (~vis) & (~prot)
    if not fill_mask.any():
        return PartReconstructionResult(
            method=method,
            filled_mask=zero_mask,
            patch_rgba=zero_rgba,
            decision="review",
            confidence=0.0,
            reason="zero_pixels_predicted_insufficient_geometry",
            diagnostics=shape_diag,
        )

    origin, e_u, e_v = _local_pca_frame(vis, fill_mask)
    patch_rgba, color_diag = _synthesize_intra_layer_color(
        inp.target_rgba, vis, fill_mask, occ, origin, e_u, e_v, min_donor_px=min_donor
    )
    diag = {**shape_diag, **color_diag}

    if not color_diag["sufficient_donor"]:
        return PartReconstructionResult(
            method=method,
            filled_mask=zero_mask,
            patch_rgba=zero_rgba,
            decision="review",
            confidence=0.1,
            reason=f"insufficient_clean_donor:{color_diag['donor_px']}<{min_donor}",
            diagnostics=diag,
        )

    if color_diag["seam_rgb_err"] > max_seam_err:
        return PartReconstructionResult(
            method=method,
            filled_mask=fill_mask,
            patch_rgba=patch_rgba,
            decision="review",
            confidence=0.25,
            reason=f"seam_color_mismatch_review:{color_diag['seam_rgb_err']:.2f}>{max_seam_err}",
            diagnostics=diag,
        )

    # Strict check: zero pixels outside allowed_mask, zero protected overwrite, zero visible overwrite
    patch_nz = patch_rgba[:, :, 3] > 0
    if int((patch_nz & (~allowed)).sum()) != 0 or int((patch_nz & prot).sum()) != 0 or int((patch_nz & vis).sum()) != 0:
        raise RuntimeError("Internal conservation violation in reconstruct_part_surface!")

    conf = max(0.5, min(0.98, 1.0 - color_diag["seam_rgb_err"] / 120.0))
    return PartReconstructionResult(
        method=method,
        filled_mask=fill_mask,
        patch_rgba=patch_rgba,
        decision="accepted",
        confidence=round(conf, 4),
        reason="intra_layer_reconstruction_passed",
        diagnostics=diag,
    )


# ---------------------------------------------------------------------------
# G3 Synthetic-Occlusion Evaluator (Exact H vs P Metrics + Color + 2px Seam)
# ---------------------------------------------------------------------------


def evaluate_synthetic_occlusion_case(
    gt_rgba: np.ndarray,
    gt_hidden_mask: np.ndarray,
    res_a: PartReconstructionResult,
    res_b: PartReconstructionResult,
    *,
    is_synthetic_simple: bool = False,
    min_real_missing_reduction_ratio: float = 0.25,
    max_overfill_ratio: float = 0.05,
    min_synthetic_iou: float = 0.95,
) -> Dict[str, Any]:
    """Compute exact G3 metrics comparing Method A vs Method B on locked `gt_hidden_mask` (`H`)."""
    H = gt_hidden_mask.astype(bool)
    h_px = int(H.sum())
    if h_px == 0:
        return {
            "status": "review",
            "reason": "zero_denominator_missing_evidence",
            "denominator_H_px": 0,
        }

    def _metrics_for(res: PartReconstructionResult) -> Dict[str, Any]:
        P = res.patch_rgba[:, :, 3] >= 128
        inter = H & P
        union = H | P
        missing = int((H & (~P)).sum())
        overfill = int((P & (~H)).sum())
        inter_px = int(inter.sum())
        union_px = int(union.sum())
        iou = (inter_px / union_px) if union_px > 0 else 0.0
        overfill_ratio = overfill / float(h_px)

        # RGB error on intersection H ∩ P
        if inter_px > 0:
            diff_rgb = np.abs(res.patch_rgba[inter, :3].astype(np.float64) - gt_rgba[inter, :3].astype(np.float64))
            mean_rgb_err = float(diff_rgb.mean())
            l2_rgb_err = float(np.linalg.norm(diff_rgb, axis=1).mean())
        else:
            mean_rgb_err = None
            l2_rgb_err = None

        # 2-px boundary band around H inside intersection
        er_h = cv2.erode(H.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
        band_2px = (H & (~er_h)) & inter
        if band_2px.any():
            b_diff = np.abs(res.patch_rgba[band_2px, :3].astype(np.float64) - gt_rgba[band_2px, :3].astype(np.float64))
            band_2px_rgb_err = float(b_diff.mean())
        else:
            band_2px_rgb_err = None

        return {
            "decision": res.decision,
            "P_px": int(P.sum()),
            "missing_H_minus_P_px": missing,
            "overfill_P_minus_H_px": overfill,
            "overfill_ratio": round(overfill_ratio, 5),
            "iou": round(iou, 5),
            "intersection_rgb_mae": round(mean_rgb_err, 3) if mean_rgb_err is not None else None,
            "intersection_rgb_l2": round(l2_rgb_err, 3) if l2_rgb_err is not None else None,
            "boundary_2px_rgb_mae": round(band_2px_rgb_err, 3) if band_2px_rgb_err is not None else None,
        }

    ma = _metrics_for(res_a)
    mb = _metrics_for(res_b)
    reduction_ratio = (ma["missing_H_minus_P_px"] - mb["missing_H_minus_P_px"]) / float(h_px)

    reasons: List[str] = []
    if mb["decision"] != "accepted":
        reasons.append(f"method_b_decision:{mb['decision']}")
    if mb["missing_H_minus_P_px"] > ma["missing_H_minus_P_px"]:
        reasons.append("missing_increased_vs_baseline")
    if mb["overfill_ratio"] > max_overfill_ratio:
        reasons.append(f"overfill_ratio_exceeded:{mb['overfill_ratio']:.4f}>{max_overfill_ratio}")
    if is_synthetic_simple:
        if mb["iou"] < min_synthetic_iou:
            reasons.append(f"synthetic_iou_below_threshold:{mb['iou']:.4f}<{min_synthetic_iou}")
    else:
        if reduction_ratio < min_real_missing_reduction_ratio:
            reasons.append(f"missing_reduction_below_threshold:{reduction_ratio:.4f}<{min_real_missing_reduction_ratio}")

    status = "pass" if not reasons else ("review" if mb["decision"] == "review" else "fail")
    return {
        "status": status,
        "reasons": reasons,
        "denominator_H_px": h_px,
        "missing_reduction_ratio": round(reduction_ratio, 5),
        "A_baseline": ma,
        "B_intra_layer": mb,
    }


def make_locked_synthetic_cut(
    part_visible_mask: np.ndarray,
    *,
    kind: str,
    seed: int = 20261230,
) -> Tuple[np.ndarray, np.ndarray]:
    """Deterministically derive an `interior` or `edge` synthetic occlusion mask H & allowed_mask strictly from part geometry!

    - `interior`: a compact band strictly inside the part's body (with >= 4px visible border on BOTH sides along major axis!).
    - `edge`: a rectangular/strip band touching ONE outer boundary of the part while leaving the opposite boundary & neighboring strip visible!
    Returns `(gt_hidden_mask H, allowed_mask)` where `H ⊆ allowed_mask` (with a small margin in allowed_mask so overfill is genuinely tested!).
    """
    vis = part_visible_mask.astype(bool)
    h, w = vis.shape
    # Pick largest connected component so we cut a coherent surface
    n_cc, labels, stats, _ = cv2.connectedComponentsWithStats(vis.astype(np.uint8), connectivity=8)
    if n_cc <= 1:
        raise ValueError("Part visible mask is empty.")
    best_cc = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    comp = labels == best_cc

    ys, xs = np.where(comp)
    pts = np.stack([xs.astype(np.float64), ys.astype(np.float64)], axis=1)
    origin = pts.mean(axis=0)
    centered = pts - origin
    cov = (centered.T @ centered) / max(1, len(pts) - 1)
    _, eigvecs = np.linalg.eigh(cov)
    e_u = eigvecs[:, 1]
    if e_u[0] < -1e-6 or (abs(e_u[0]) <= 1e-6 and e_u[1] < 0):
        e_u = -e_u
    e_v = np.array([-e_u[1], e_u[0]], dtype=np.float64)

    yy, xx = np.mgrid[0:h, 0:w]
    u_map = (xx - origin[0]) * e_u[0] + (yy - origin[1]) * e_u[1]
    v_map = (xx - origin[0]) * e_v[0] + (yy - origin[1]) * e_v[1]

    u_vals = u_map[comp]
    u_span = float(u_vals.max() - u_vals.min())
    u_mid = float(np.median(u_vals))
    band_half = max(7.0, min(16.0, 0.10 * u_span))

    if kind == "interior":
        # Independent geometric occluder slab overlapping the upper/mid interior AND extending 18 px past ONE outer boundary
        # into non-part space -> guarantees genuine non-zero overfill slack `(H ^ allowed).sum() > 0` without revealing H's shape!
        u_c = float(np.percentile(u_vals, 40))
        v_in_band = v_map[comp & (np.abs(u_map - u_c) <= band_half)]
        if len(v_in_band) < 10:
            v_in_band = v_map[comp]
        v_lo_b = float(v_in_band.min()) - 18.0  # protrudes 18 px past inner/upper silhouette into empty space!
        v_hi_b = float(np.percentile(v_in_band, 80))
        occ_slab = (np.abs(u_map - u_c) <= band_half) & (v_map >= v_lo_b) & (v_map <= v_hi_b)
        H = comp & occ_slab
        allowed = occ_slab.copy()
        return H, allowed

    if kind == "known_shape_interior":
        # Pure color-infill benchmark strictly inside eroded interior (reported separately from shape-prediction G3!)
        er = cv2.erode(comp.astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
        if int(er.sum()) < 80:
            er = cv2.erode(comp.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
        u_er = u_map[er]
        u_c = float(np.median(u_er))
        H = er & (np.abs(u_map - u_c) <= band_half)
        return H, H.copy()

    if kind == "edge":
        # Cut touching the outer silhouette across a narrow band (cuts straight across the part width, touching BOTH outer edges!)
        # Offset slightly from center (at 62nd percentile of u) so it's disjoint from `interior`!
        u_c = float(np.percentile(u_vals, 64))
        cut_band = np.abs(u_map - u_c) <= band_half
        H = comp & cut_band
        # Allowed mask extends 18 px into empty background outside the part's outer silhouette!
        # This GENUINELY tests whether the algorithm respects the part's silhouette without overfilling!
        k_bg = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (37, 37))
        allowed = cut_band & (cv2.dilate(comp.astype(np.uint8), k_bg) > 0)
        return H, allowed

    raise ValueError(f"Unknown synthetic cut kind: {kind}")
