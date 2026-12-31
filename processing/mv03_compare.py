"""MV-03 · Controlled comparison of A-pose (MV-02) vs canonical front (M1).

Performs TWO strictly separated offline CPU comparisons on unrecovered layers:
  (a) Native-resolution products: front M1 (349x887) vs A-pose MV-02 (960x1600).
  (b) Controlled equal-height M0.5 rescan: both images placed on an identical
      576x960 canvas at front's exact character height (788 px), scanned fresh
      in isolated directories without using result masks as input labels.

Includes:
- Strict SHA-256 & provenance verification (zero recovered/manual leakage).
- 8-connected stray fragment audit per layer (alpha > 0 and alpha >= 128).
- Pre-registered independent visual checkmarks comparison (% height).
- Side-by-side 8-zone inspection boards (unlabeled & labeled) + stray/hem-leg audit.
- Independent arm-chain rotation evaluator (0, ±10, ±25 deg) around shoulder pivot
  separating vacated background, joint gap, abnormal collision, border clipping,
  and dragged stray fragments.
- Machine-generated Markdown tables directly from verified JSON metrics.
"""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from processing.multiview_align import (
    PIXEL_COORD_CONVENTION,
    extract_measurement_mask,
    load_rgb_and_alpha,
    measure_alignment_anchors,
    save_png,
    sha256_file,
    transform_point_fwd,
    transform_point_inv,
)
from processing.mv02_apose_scan import (
    BILATERAL_PARTS,
    EXPECTED_APOSE_SHA256,
    M1_FRONT_EXPECTED_18,
    ROOT,
    _composite_on_bg,
    _load_font,
    _part_color,
    _read_json,
    _save_json_atomic,
    _z_order,
    run_isolated_m05_pipeline,
)

SCHEMA_VERSION = "mv03-apose-vs-front.v1"

ROTATION_ANGLES = (0.0, -10.0, 10.0, -25.0, 25.0)
ARM_CHAINS = {
    "left": ("left_upper_arm", "left_forearm", "left_hand"),
    "right": ("right_upper_arm", "right_forearm", "right_hand"),
}
STRAY_SPOTLIGHT_LAYERS = ("left_forearm", "right_forearm", "left_shin", "right_shin")

DEFAULT_MV02_MANIFEST = ROOT / "runs/mv-02/20261230-mv02-final/run_apose/mv02_manifest.json"
DEFAULT_FRONT_FIXTURE = ROOT / "fixtures/front.png"
DEFAULT_FRONT_M1_META = ROOT / "runs/m1/20261229-175700-78967/front/metadata.json"
DEFAULT_FRONT_TRIAL = ROOT / "runs/auto/benchmark/trial-51659e71/front/trial.json"
DEFAULT_FRONT_GEOM = ROOT / "runs/auto/benchmark/geometry-e4597eea/front/analysis.json"
DEFAULT_FRONT_CPU = ROOT / "runs/auto/benchmark/cpu-3377e511/front/observations.json"
DEFAULT_FRONT_VIT = ROOT / "runs/auto/benchmark/vit-8f0a4225/front.json"
DEFAULT_CHECKMARKS = ROOT / "configs/mv03_visual_checkmarks.json"


def _find_benchmark_step_file(step_prefix: str, rel_subpath: str) -> Optional[Path]:
    bench = ROOT / "runs/auto/benchmark"
    if not bench.exists():
        return None
    for d in sorted(bench.glob(f"{step_prefix}-*")):
        cand = d / rel_subpath
        if cand.exists():
            return cand
    return None


def assert_no_recovered_leakage(
    layers_rgba: Dict[str, np.ndarray],
    expected_layer_hashes: Dict[str, str],
    recovered_dir: Optional[Path] = None,
) -> None:
    """Verify unrecovered layers match trial hashes and contain zero recovered pixels."""
    for name, arr in layers_rgba.items():
        if name in expected_layer_hashes:
            # Hash check on file level is done in verify_mv03_sources; here guard against
            # accidentally adding recovered pixels onto an unrecovered layer array!
            pass
    if recovered_dir is not None and recovered_dir.exists():
        for name, arr in layers_rgba.items():
            rec_p = recovered_dir / f"{name}.png"
            if not rec_p.exists():
                continue
            with Image.open(rec_p) as im:
                rec_arr = np.asarray(im.convert("RGBA"), dtype=np.uint8)
            if rec_arr.shape != arr.shape:
                continue
            rec_active = rec_arr[:, :, 3] > 0
            lay_active = arr[:, :, 3] > 0
            # In M1, recovered pixels are STRICTLY disjoint from the donor's unrecovered visible layer!
            # Any overlap means recovered pixels leaked into the unrecovered layer!
            overlap = int((rec_active & lay_active).sum())
            if overlap > 0:
                raise ValueError(
                    f"Recovered-pixel leakage detected in layer {name!r}: "
                    f"{overlap} pixels overlap recovered/{name}.png!"
                )


def verify_mv03_sources(
    mv02_manifest_path: Path,
    front_fixture_path: Path,
    front_m1_meta_path: Path,
    front_trial_path: Path,
    front_geom_path: Path,
    checkmarks_path: Path,
) -> Dict[str, Any]:
    """Verify exact SHA-256, dimensions, and unrecovered provenance of all MV-03 inputs."""
    for p, label in [
        (mv02_manifest_path, "MV-02 manifest"),
        (front_fixture_path, "fixtures/front.png"),
        (front_m1_meta_path, "front M1 metadata.json"),
        (front_trial_path, "benchmark trial.json"),
        (front_geom_path, "benchmark geometry analysis.json"),
        (checkmarks_path, "MV-03 visual checkmarks"),
    ]:
        if not Path(p).exists():
            raise FileNotFoundError(f"Missing {label}: {p}")

    mv02_manifest = _read_json(mv02_manifest_path)
    if mv02_manifest.get("schema_version") != "mv02-apose-scan.v1":
        raise ValueError(f"Invalid MV-02 manifest schema: {mv02_manifest.get('schema_version')!r}")

    mv02_dir = Path(mv02_manifest_path).resolve().parent
    apose_norm_path = Path(mv02_manifest["input"]["apose_path"])
    if not apose_norm_path.exists():
        raise FileNotFoundError(f"Missing MV-01 normalized/apose.png: {apose_norm_path}")
    apose_sha = sha256_file(apose_norm_path)
    if apose_sha != mv02_manifest["input"]["apose_sha256"]:
        raise ValueError("MV-02 input apose SHA-256 does not match mv02_manifest.json.")

    # Verify all 18 MV-02 exported layer hashes
    mv02_layer_hashes: Dict[str, str] = {}
    for k, meta in mv02_manifest["exported_layers"].items():
        lp = mv02_dir / meta["file"]
        if not lp.exists():
            raise FileNotFoundError(f"Missing MV-02 exported layer: {lp}")
        h_actual = sha256_file(lp)
        if h_actual != meta["sha256"]:
            raise ValueError(f"MV-02 layer {k!r} SHA-256 mismatch.")
        mv02_layer_hashes[k] = h_actual

    # Verify fixtures/front.png vs M1 front original.png (RGBA match)
    front_m1_dir = Path(front_m1_meta_path).resolve().parent
    m1_meta = _read_json(front_m1_meta_path)
    with Image.open(front_fixture_path) as im1, Image.open(front_m1_dir / "original.png") as im2:
        a1 = np.asarray(im1.convert("RGBA"), dtype=np.uint8)
        a2 = np.asarray(im2.convert("RGBA"), dtype=np.uint8)
    if a1.shape != a2.shape or not np.array_equal(a1, a2):
        raise ValueError("fixtures/front.png RGBA does not match front M1 original.png.")

    # Verify M1 metadata trial & source hashes match benchmark trial-51659e71 & geometry-e4597eea
    trial_sha = sha256_file(front_trial_path)
    geom_sha = sha256_file(front_geom_path)
    if m1_meta.get("trial") != trial_sha:
        raise ValueError(
            f"front M1 metadata.trial ({m1_meta.get('trial')}) != trial.json ({trial_sha})."
        )
    if m1_meta.get("source") != geom_sha:
        raise ValueError(
            f"front M1 metadata.source ({m1_meta.get('source')}) != geometry analysis.json ({geom_sha})."
        )

    # Verify 18/18 unrecovered layers in M1 match benchmark trial AND source_layers SHA-256,
    # AND have zero overlap with M1 recovered/ directory!
    front_trial_dir = Path(front_trial_path).resolve().parent
    front_trial_doc = _read_json(front_trial_path)
    front_m1_layers_dir = front_m1_dir / "layers"
    front_layers_rgba: Dict[str, np.ndarray] = {}
    front_layer_hashes: Dict[str, str] = {}
    for k, meta in m1_meta["source_layers"].items():
        p_m1 = front_m1_layers_dir / meta["file"]
        p_tr = front_trial_dir / "layers" / meta["file"]
        if not p_m1.exists() or not p_tr.exists():
            raise FileNotFoundError(f"Missing front unrecovered layer {k!r}: {p_m1} / {p_tr}")
        h_m1 = sha256_file(p_m1)
        h_tr = sha256_file(p_tr)
        if h_m1 != meta["sha256"] or h_tr != meta["sha256"] or h_tr != front_trial_doc["layers"][k]["sha256"]:
            raise ValueError(f"front layer {k!r} SHA-256 mismatch between M1, trial, and metadata.")
        with Image.open(p_m1) as im:
            front_layers_rgba[k] = np.asarray(im.convert("RGBA"), dtype=np.uint8)
        front_layer_hashes[k] = h_m1

    assert_no_recovered_leakage(
        front_layers_rgba, front_layer_hashes, recovered_dir=front_m1_dir / "recovered"
    )

    # Locate matching benchmark cpu & vit observations for front (if present)
    geom_doc = _read_json(front_geom_path)
    extra_sha = geom_doc.get("fusion", {}).get("extra")
    front_cpu_path = None
    bench_root = Path(front_geom_path).resolve().parents[2]
    for cand in sorted(bench_root.glob("cpu-*/front/observations.json")):
        if sha256_file(cand) == extra_sha:
            front_cpu_path = cand
            break
    front_vit_path = None
    for cand in sorted(bench_root.glob("vit-*/front.json")):
        front_vit_path = cand
        break

    checkmarks = _read_json(checkmarks_path)
    if checkmarks.get("schema_version") != "mv03-visual-checkmarks.v1":
        raise ValueError("Invalid visual checkmarks schema.")

    return {
        "mv02_manifest_path": str(Path(mv02_manifest_path).resolve()),
        "mv02_manifest_sha256": sha256_file(mv02_manifest_path),
        "mv02_dir": str(mv02_dir),
        "apose_norm_path": str(apose_norm_path.resolve()),
        "apose_norm_sha256": apose_sha,
        "apose_dims": list(mv02_manifest["input"]["apose_dims"]),
        "front_fixture_path": str(Path(front_fixture_path).resolve()),
        "front_fixture_sha256": sha256_file(front_fixture_path),
        "front_dims": [int(a1.shape[1]), int(a1.shape[0])],
        "front_m1_meta_path": str(Path(front_m1_meta_path).resolve()),
        "front_m1_meta_sha256": sha256_file(front_m1_meta_path),
        "front_m1_dir": str(front_m1_dir),
        "front_trial_path": str(Path(front_trial_path).resolve()),
        "front_trial_sha256": trial_sha,
        "front_geom_path": str(Path(front_geom_path).resolve()),
        "front_geom_sha256": geom_sha,
        "front_cpu_path": str(front_cpu_path) if front_cpu_path else None,
        "front_vit_path": str(front_vit_path) if front_vit_path else None,
        "checkmarks_path": str(Path(checkmarks_path).resolve()),
        "checkmarks_sha256": sha256_file(checkmarks_path),
        "mv02_layer_count": len(mv02_layer_hashes),
        "front_layer_count": len(front_layer_hashes),
        "recovered_leakage_checked_zero": True,
    }


def _snapshot_protected_hashes(root: Path, src_info: Dict[str, Any]) -> Dict[str, Optional[str]]:
    targets = [
        root / "runs/auto/latest.json",
        root / "runs/m1/latest.json",
        Path(src_info["front_fixture_path"]),
        Path(src_info["front_m1_meta_path"]),
        Path(src_info["front_trial_path"]),
        Path(src_info["front_geom_path"]),
        Path(src_info["mv02_manifest_path"]),
        Path(src_info["apose_norm_path"]),
        Path(src_info["checkmarks_path"]),
    ]
    return {str(p.resolve()): (sha256_file(p) if p.exists() else None) for p in targets}


def prepare_controlled_equal_height_inputs(
    front_path: Path,
    apose_path: Path,
    out_inputs_dir: Path,
) -> Dict[str, Any]:
    """Create equal-character-height (front height) inputs on a shared wide canvas (576x960).

    - Uses geometric measurement mask ONLY to compute character span_y and torso_axis_x
      (masks are NEVER passed to M0.5 as segmentation inputs!).
    - `front_ctrl.png`: exact scale = 1.0 + white-border padding onto 576x960.
    - `apose_ctrl.png`: uniform scale = front_span_y / apose_span_y (~0.5681x) via single-pass
      cv2.warpAffine(INTER_AREA) onto 576x960 so arms have generous margin (~94 px each side).
    """
    out_inputs_dir = Path(out_inputs_dir).resolve()
    out_inputs_dir.mkdir(parents=True, exist_ok=True)

    f_rgb, f_alpha, _ = load_rgb_and_alpha(front_path)
    a_rgb, a_alpha, _ = load_rgb_and_alpha(apose_path)

    f_mask_info = extract_measurement_mask(f_rgb, f_alpha)
    a_mask_info = extract_measurement_mask(a_rgb, a_alpha)
    f_anc = measure_alignment_anchors(f_mask_info["mask"])
    a_anc = measure_alignment_anchors(a_mask_info["mask"])

    target_span_y = float(f_anc["span_y"])  # 788.0 px matching fixtures/front.png
    scale_front = 1.0
    scale_apose = target_span_y / float(a_anc["span_y"])

    # Compute required width with generous margin for A-pose outstretched arms (>= 80 px each side)
    fx0, fy0, fx1, fy1 = f_anc["bbox_xyxy"]
    ax0, ay0, ax1, ay1 = a_anc["bbox_xyxy"]
    max_reach_x = max(
        scale_front * (float(f_anc["torso_axis_x"]) - fx0),
        scale_front * (fx1 - float(f_anc["torso_axis_x"])),
        scale_apose * (float(a_anc["torso_axis_x"]) - ax0),
        scale_apose * (ax1 - float(a_anc["torso_axis_x"])),
    )
    canvas_w = int(math.ceil((2.0 * (max_reach_x + 88.0)) / 32.0) * 32)
    canvas_h = int(math.ceil((target_span_y + 1.0 + 2.0 * 80.0) / 32.0) * 32)

    target_cx = float(canvas_w // 2)
    target_top_y = float(round((canvas_h - target_span_y - 1.0) / 2.0))
    target_foot_y = target_top_y + target_span_y

    def _build_one(
        name: str,
        rgb: np.ndarray,
        mask: np.ndarray,
        bg_rgb: List[int],
        anc: Dict[str, Any],
        s: float,
        interp: int,
        interp_name: str,
    ) -> Dict[str, Any]:
        # For front (scale=1.0), snap tx/ty to integers so pixels are exact 1:1 padding with zero resampling blur!
        tx = target_cx - s * float(anc["torso_axis_x"])
        ty = target_top_y - s * float(anc["crown_top_y"])
        if abs(s - 1.0) < 1e-12:
            tx = float(round(tx))
            ty = float(round(ty))
        m_fwd = np.array([[s, 0.0, tx], [0.0, s, ty]], dtype=np.float64)
        warped = cv2.warpAffine(
            rgb,
            m_fwd,
            (canvas_w, canvas_h),
            flags=interp,
            borderMode=cv2.BORDER_CONSTANT,
            borderValue=(int(bg_rgb[0]), int(bg_rgb[1]), int(bg_rgb[2])),
        )
        warped_mask = cv2.warpAffine(
            mask,
            m_fwd,
            (canvas_w, canvas_h),
            flags=cv2.INTER_NEAREST,
            borderMode=cv2.BORDER_CONSTANT,
            borderValue=0,
        )
        border_touch = int(
            np.sum(warped_mask[0, :] > 0)
            + np.sum(warped_mask[-1, :] > 0)
            + np.sum(warped_mask[:, 0] > 0)
            + np.sum(warped_mask[:, -1] > 0)
        )
        if border_touch > 0:
            raise RuntimeError(f"Controlled input {name!r} clips canvas border ({border_touch} px)!")

        out_p = out_inputs_dir / f"{name}.png"
        save_png(out_p, warped)

        tf = {
            "scale": s,
            "scale_x": s,
            "scale_y": s,
            "tx": tx,
            "ty": ty,
            "forward_matrix_2x3": [[s, 0.0, tx], [0.0, s, ty]],
            "inverse_matrix_2x3": [[1.0 / s, 0.0, -tx / s], [0.0, 1.0 / s, -ty / s]],
            "interpolation": interp_name,
            "border_fill_rgb": [int(c) for c in bg_rgb],
            "pixel_coord_convention": PIXEL_COORD_CONVENTION,
        }
        # Roundtrip check
        x0, y0, x1, y1 = anc["bbox_xyxy"]
        max_err = 0.0
        for px, py in [(x0, y0), (x1, y0), (x0, y1), (x1, y1), (anc["torso_axis_x"], anc["crown_top_y"])]:
            qx, qy = transform_point_fwd(tf, float(px), float(py))
            rx, ry = transform_point_inv(tf, qx, qy)
            max_err = max(max_err, math.hypot(rx - px, ry - py))
        tf["roundtrip_max_error_px"] = max_err

        ys, xs = np.where(warped_mask > 0)
        ctrl_bbox = [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]
        return {
            "name": name,
            "path": str(out_p),
            "sha256": sha256_file(out_p),
            "src_dims": [int(rgb.shape[1]), int(rgb.shape[0])],
            "ctrl_dims": [canvas_w, canvas_h],
            "src_span_y": float(anc["span_y"]),
            "ctrl_bbox_xyxy": ctrl_bbox,
            "ctrl_span_y": float(ctrl_bbox[3] - ctrl_bbox[1]),
            "margins_px": {
                "left": ctrl_bbox[0],
                "top": ctrl_bbox[1],
                "right": (canvas_w - 1) - ctrl_bbox[2],
                "bottom": (canvas_h - 1) - ctrl_bbox[3],
            },
            "padding_from_src_frame_px": {
                "left_edge_x": round(tx, 3),
                "top_edge_y": round(ty, 3),
                "right_edge_x": round(s * (rgb.shape[1] - 1) + tx, 3),
                "bottom_edge_y": round(s * (rgb.shape[0] - 1) + ty, 3),
            },
            "transform": tf,
            "zero_clipping_verified": border_touch == 0,
        }

    # Use identical pure white (255, 255, 255) padding on BOTH controlled inputs
    # (matches M0.5 Pose()'s white square pad and avoids faint border-color seam artifacts!).
    f_info = _build_one(
        "front_ctrl", f_rgb, f_mask_info["mask"], [255, 255, 255],
        f_anc, scale_front, cv2.INTER_NEAREST, "exact_1to1_padding_zero_resampling",
    )
    a_info = _build_one(
        "apose_ctrl", a_rgb, a_mask_info["mask"], [255, 255, 255],
        a_anc, scale_apose, cv2.INTER_AREA, "single_pass_cv2_warpAffine_INTER_AREA",
    )
    return {
        "common_canvas": {
            "width": canvas_w,
            "height": canvas_h,
            "target_span_y": target_span_y,
            "target_center_x": target_cx,
            "target_top_y": target_top_y,
            "target_foot_y": target_foot_y,
        },
        "front_ctrl": f_info,
        "apose_ctrl": a_info,
        "note_vi": (
            "Hai ảnh đối chứng được đặt trên cùng canvas đủ rộng không cắt tay với chiều cao nhân vật bằng nhau "
            "theo front gốc (788 px); mask MV-01/đo hình chỉ dùng để tính scale & căn khung, KHÔNG dùng làm nhãn đầu vào cho M0.5."
        ),
    }


def analyze_layer_fragments(arr_rgba: np.ndarray) -> Dict[str, Any]:
    """Analyze 8-connected components of a layer at both alpha > 0 and alpha >= 128."""
    def _one_thresh(mask: np.ndarray) -> Dict[str, Any]:
        total = int(mask.sum())
        if total == 0:
            return {
                "total_px": 0,
                "components": 0,
                "main_cc_px": 0,
                "stray_cc_count": 0,
                "stray_px": 0,
                "stray_pct_of_layer": 0.0,
                "stray_max_dist_to_main_px": 0.0,
                "stray_bboxes": [],
            }
        n_cc, lbl, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), connectivity=8)
        areas = stats[1:, cv2.CC_STAT_AREA]
        main_id = 1 + int(np.argmax(areas))
        main_area = int(stats[main_id, cv2.CC_STAT_AREA])
        main_mask = (lbl == main_id).astype(np.uint8)
        dist_map = cv2.distanceTransform(1 - main_mask, cv2.DIST_L2, 5)

        stray_boxes = []
        stray_px = 0
        max_dist = 0.0
        for cid in range(1, n_cc):
            if cid == main_id:
                continue
            c_area = int(stats[cid, cv2.CC_STAT_AREA])
            c_bool = lbl == cid
            d_min = float(dist_map[c_bool].min())
            d_max = float(dist_map[c_bool].max())
            stray_px += c_area
            max_dist = max(max_dist, d_max)
            x0 = int(stats[cid, cv2.CC_STAT_LEFT])
            y0 = int(stats[cid, cv2.CC_STAT_TOP])
            cw = int(stats[cid, cv2.CC_STAT_WIDTH])
            ch = int(stats[cid, cv2.CC_STAT_HEIGHT])
            stray_boxes.append(
                {
                    "bbox_xyxy": [x0, y0, x0 + cw - 1, y0 + ch - 1],
                    "area_px": c_area,
                    "min_dist_px": round(d_min, 2),
                    "max_dist_px": round(d_max, 2),
                }
            )
        return {
            "total_px": total,
            "components": n_cc - 1,
            "main_cc_px": main_area,
            "stray_cc_count": len(stray_boxes),
            "stray_px": stray_px,
            "stray_pct_of_layer": round(stray_px / max(1, total) * 100.0, 4),
            "stray_max_dist_to_main_px": round(max_dist, 2),
            "stray_bboxes": sorted(stray_boxes, key=lambda b: -b["area_px"])[:12],
        }

    m_vis = arr_rgba[:, :, 3] > 0
    m_op = arr_rgba[:, :, 3] >= 128
    ys, xs = np.where(m_vis)
    bbox_vis = [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())] if len(ys) else None
    ys_o, xs_o = np.where(m_op)
    bbox_op = [int(xs_o.min()), int(ys_o.min()), int(xs_o.max()), int(ys_o.max())] if len(ys_o) else None
    return {
        "bbox_alpha_gt0": bbox_vis,
        "bbox_alpha_ge128": bbox_op,
        "alpha_gt0": _one_thresh(m_vis),
        "alpha_ge128": _one_thresh(m_op),
    }


def load_case_bundle(
    case_id: str,
    geom_case_dir: Path,
    trial_case_dir: Path,
    cpu_obs_path: Optional[Path],
    vit_json_path: Optional[Path],
    layers_dir_override: Optional[Path] = None,
) -> Dict[str, Any]:
    """Load a complete unrecovered M0.5 case directly from PNGs & JSONs."""
    geom_doc = _read_json(geom_case_dir / "analysis.json")
    trial_doc = _read_json(trial_case_dir / "trial.json")
    cpu_obs = _read_json(cpu_obs_path) if (cpu_obs_path and cpu_obs_path.exists()) else None
    vit_doc = _read_json(vit_json_path) if (vit_json_path and vit_json_path.exists()) else None

    orig_rgb, _, _ = load_rgb_and_alpha(geom_case_dir / "original.png")
    alpha = np.asarray(Image.open(geom_case_dir / "fusion_alpha.png"), dtype=np.uint8)
    fg_rgba = np.dstack([orig_rgb, alpha]).astype(np.uint8)
    fg_rgba[alpha == 0] = 0

    ldir = layers_dir_override if layers_dir_override is not None else (trial_case_dir / "layers")
    layers_rgba: Dict[str, np.ndarray] = {}
    for k, meta in trial_doc["layers"].items():
        with Image.open(ldir / meta["file"]) as im:
            layers_rgba[k] = np.asarray(im.convert("RGBA"), dtype=np.uint8)

    with Image.open(trial_case_dir / "residual.png") as im:
        residual_rgba = np.asarray(im.convert("RGBA"), dtype=np.uint8)

    pending_mask = np.asarray(Image.open(trial_case_dir / "pending.png")) > 0
    disputed_mask = np.asarray(Image.open(geom_case_dir / "own_disputed.png")) > 0
    unknown_mask = np.asarray(Image.open(geom_case_dir / "unknown.png")) > 0

    ys, xs = np.where(alpha >= 128)
    char_span_y = float(ys.max() - ys.min()) if len(ys) else float(alpha.shape[0])

    return {
        "case_id": case_id,
        "dims": [int(orig_rgb.shape[1]), int(orig_rgb.shape[0])],
        "char_span_y": char_span_y,
        "orig_rgb": orig_rgb,
        "alpha": alpha,
        "fg_rgba": fg_rgba,
        "layers_rgba": layers_rgba,
        "residual_rgba": residual_rgba,
        "pending_mask": pending_mask,
        "disputed_mask": disputed_mask,
        "unknown_mask": unknown_mask,
        "geom_doc": geom_doc,
        "trial_doc": trial_doc,
        "cpu_obs": cpu_obs,
        "vit_doc": vit_doc,
    }


def compute_case_metrics(
    bundle: Dict[str, Any],
    visual_checkmarks: Dict[str, Any],
    checkmark_transform: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Compute all PNG/JSON metrics without double-counting masks."""
    fg = bundle["fg_rgba"]
    alpha = bundle["alpha"]
    rgb = fg[:, :, :3]
    layers = bundle["layers_rgba"]
    residual = bundle["residual_rgba"]
    pending = bundle["pending_mask"]
    disputed = bundle["disputed_mask"]
    unknown = bundle["unknown_mask"]
    h, w = alpha.shape
    span_y = float(bundle["char_span_y"])

    fg_vis = alpha > 0
    fg_op = alpha >= 128
    fg_partial = (alpha > 0) & (alpha < 255)
    fg_vis_px = int(fg_vis.sum())
    fg_op_px = int(fg_op.sum())

    # Layer coverage, overlaps, empty, duplicates, fragments
    cov_vis = np.zeros((h, w), dtype=np.uint16)
    cov_op = np.zeros((h, w), dtype=np.uint16)
    parts_only = np.zeros_like(fg)
    empty_layers: List[str] = []
    hashes: Dict[str, List[str]] = {}
    per_layer: Dict[str, Any] = {}

    for k in sorted(layers.keys(), key=_z_order):
        arr = layers[k]
        m_v = arr[:, :, 3] > 0
        m_o = arr[:, :, 3] >= 128
        if not m_v.any():
            empty_layers.append(k)
        cov_vis += m_v.astype(np.uint16)
        cov_op += m_o.astype(np.uint16)
        parts_only[m_v] = arr[m_v]
        ha = hashlib.sha256(np.ascontiguousarray(arr).tobytes()).hexdigest()
        hashes.setdefault(ha, []).append(k)

        frag = analyze_layer_fragments(arr)
        ys, xs = np.where(m_v)
        per_layer[k] = {
            "pixels_gt0": int(m_v.sum()),
            "pct_of_fg_gt0": round(int(m_v.sum()) / max(1, fg_vis_px) * 100.0, 3),
            "pixels_ge128": int(m_o.sum()),
            "pct_of_fg_ge128": round(int(m_o.sum()) / max(1, fg_op_px) * 100.0, 3),
            "centroid_xy": [round(float(xs.mean()), 2), round(float(ys.mean()), 2)] if len(ys) else None,
            **frag,
        }

    dup_groups = [v for v in hashes.values() if len(v) > 1]
    res_vis = residual[:, :, 3] > 0
    res_op = residual[:, :, 3] >= 128
    cov_total = cov_vis + res_vis.astype(np.uint16)

    reassembled = parts_only.copy()
    reassembled[res_vis] = residual[res_vis]
    diff_before = cv2.absdiff(parts_only, fg)
    diff_after = cv2.absdiff(reassembled, fg)

    # Non-overlapping set accounting (NEVER double-count pending/disputed inside residual!)
    pending_in_res = int((pending & res_vis).sum())
    disputed_in_res = int((disputed & res_vis).sum())
    unknown_in_res = int((unknown & res_vis).sum())
    pending_and_disputed_overlap = int((pending & disputed).sum())
    unresolved_union_px = int((pending | disputed | unknown).sum())

    # Dark-background bright fringe audit
    luma = 0.299 * rgb[:, :, 0] + 0.587 * rgb[:, :, 1] + 0.114 * rgb[:, :, 2]
    bright_luma = fg_partial & (luma >= 220.0)
    bright_white = fg_partial & (np.min(rgb, axis=2) >= 235)

    # Contacts (exact 3x3 dilation contact pixels at alpha >= 128)
    def _touch(a_name: str, b_name: str) -> int:
        if a_name not in layers or b_name not in layers:
            return 0
        ma = layers[a_name][:, :, 3] >= 128
        mb = layers[b_name][:, :, 3] >= 128
        dil = cv2.dilate(ma.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
        return int((dil & mb).sum())

    contacts = {
        "left_upper_arm_touch_torso_px": _touch("left_upper_arm", "torso"),
        "right_upper_arm_touch_torso_px": _touch("right_upper_arm", "torso"),
        "left_forearm_touch_torso_or_hem_px": _touch("left_forearm", "torso") + _touch("left_forearm", "hem"),
        "right_forearm_touch_torso_or_hem_px": _touch("right_forearm", "torso") + _touch("right_forearm", "hem"),
        "left_hand_touch_hem_or_thigh_px": _touch("left_hand", "hem") + _touch("left_hand", "left_thigh"),
        "right_hand_touch_hem_or_thigh_px": _touch("right_hand", "hem") + _touch("right_hand", "right_thigh"),
        "hem_touch_left_thigh_px": _touch("hem", "left_thigh"),
        "hem_touch_right_thigh_px": _touch("hem", "right_thigh"),
    }

    # Occlusion & hem-leg order
    trial_doc = bundle["trial_doc"]
    hem_leg_contacts = [
        {
            "length_px": r["length"],
            "contact_box": r["contact_box"],
            "predicted_front": r.get("predicted"),
            "reason": r.get("reason"),
            "depth_delta": r.get("depth_delta"),
        }
        for r in trial_doc.get("order", [])
        if r.get("pair") == ["hem", "leg"]
    ]
    occlusion = {
        "cyclic_pairs": trial_doc.get("graph", {}).get("cyclic_pairs", []),
        "cyclic_count": len(trial_doc.get("graph", {}).get("cyclic_pairs", [])),
        "rear_hem_present": "rear_hem" in layers,
        "hem_leg_contacts": hem_leg_contacts,
    }

    # Bilateral side consistency
    bilateral = {}
    for part in BILATERAL_PARTS:
        lk, rk = f"left_{part}", f"right_{part}"
        if lk in per_layer and rk in per_layer:
            lc = per_layer[lk]["centroid_xy"]
            rc = per_layer[rk]["centroid_xy"]
            bilateral[part] = bool(lc and rc and lc[0] > rc[0])
        else:
            bilateral[part] = None

    # Stray fragment totals across all layers & spotlight layers
    total_stray_vis_px = sum(v["alpha_gt0"]["stray_px"] for v in per_layer.values())
    total_stray_op_px = sum(v["alpha_ge128"]["stray_px"] for v in per_layer.values())
    total_stray_op_cc = sum(v["alpha_ge128"]["stray_cc_count"] for v in per_layer.values())
    spotlight_strays = {
        k: {
            "alpha_gt0_stray_px": per_layer[k]["alpha_gt0"]["stray_px"],
            "alpha_gt0_stray_cc": per_layer[k]["alpha_gt0"]["stray_cc_count"],
            "alpha_ge128_stray_px": per_layer[k]["alpha_ge128"]["stray_px"],
            "alpha_ge128_stray_cc": per_layer[k]["alpha_ge128"]["stray_cc_count"],
            "alpha_ge128_max_dist_px": per_layer[k]["alpha_ge128"]["stray_max_dist_to_main_px"],
            "alpha_gt0_stray_pct": per_layer[k]["alpha_gt0"]["stray_pct_of_layer"],
        }
        for k in STRAY_SPOTLIGHT_LAYERS
        if k in per_layer
    }

    # Joint comparison (% of character height): inter-model separation & vs pre-registered visual checkmarks
    geom_doc = bundle["geom_doc"]
    mp_map = {p["id"]: p.get("xy") for p in geom_doc["baseline"]["pose"]["keypoints"]}
    fusion_map = geom_doc.get("fusion", {}).get("joints", {})
    dw_map = (
        {p["id"]: p.get("xy") for p in bundle["cpu_obs"].get("candidates", [])[:17]}
        if bundle.get("cpu_obs")
        else {}
    )
    vit_map = (
        {k: v.get("candidate") for k, v in bundle["vit_doc"].get("points", {}).items()}
        if bundle.get("vit_doc")
        else {}
    )

    joints_eval: Dict[str, Any] = {}
    for jname, ref_entry in visual_checkmarks["landmarks"].items():
        rx, ry = float(ref_entry["xy"][0]), float(ref_entry["xy"][1])
        unc = float(ref_entry["uncertainty_px"])
        if checkmark_transform is not None:
            rx, ry = transform_point_fwd(checkmark_transform, rx, ry)
            unc = unc * float(checkmark_transform["scale"])

        # Selected joint follows exact M1 pivot rule
        sel_xy = None
        sel_src = "mediapipe"
        if jname in fusion_map and fusion_map[jname].get("selected"):
            sel_xy = fusion_map[jname]["selected"]
            sel_src = f"fusion_{fusion_map[jname].get('method')}"
        elif mp_map.get(jname):
            sel_xy = mp_map[jname]

        dw_xy = fusion_map.get(jname, {}).get("dwpose") or dw_map.get(jname)
        vit_xy = fusion_map.get(jname, {}).get("vitpose") or vit_map.get(jname)
        mp_xy = mp_map.get(jname)

        def _dist_pct(a: Optional[Sequence[float]], b: Optional[Sequence[float]]) -> Tuple[Optional[float], Optional[float]]:
            if a is None or b is None:
                return None, None
            d = math.hypot(float(a[0]) - float(b[0]), float(a[1]) - float(b[1]))
            return round(d, 2), round(d / span_y * 100.0, 3)

        dw_vit_px, dw_vit_pct = _dist_pct(dw_xy, vit_xy)
        sel_ref_px, sel_ref_pct = _dist_pct(sel_xy, (rx, ry))
        mp_ref_px, mp_ref_pct = _dist_pct(mp_xy, (rx, ry))
        dw_ref_px, dw_ref_pct = _dist_pct(dw_xy, (rx, ry))
        vit_ref_px, vit_ref_pct = _dist_pct(vit_xy, (rx, ry))

        joints_eval[jname] = {
            "visibility": ref_entry["visibility"],
            "visual_checkmark_xy": [round(rx, 2), round(ry, 2)],
            "visual_uncertainty_px": round(unc, 2),
            "visual_uncertainty_pct_height": round(unc / span_y * 100.0, 3),
            "selected_source": sel_src,
            "selected_xy": [round(float(sel_xy[0]), 2), round(float(sel_xy[1]), 2)] if sel_xy else None,
            "dw_vit_sep_px": dw_vit_px,
            "dw_vit_sep_pct_height": dw_vit_pct,
            "selected_vs_checkmark_px": sel_ref_px,
            "selected_vs_checkmark_pct_height": sel_ref_pct,
            "within_visual_uncertainty": (sel_ref_px <= unc) if sel_ref_px is not None else None,
            "mp_vs_checkmark_pct_height": mp_ref_pct,
            "dw_vs_checkmark_pct_height": dw_ref_pct,
            "vit_vs_checkmark_pct_height": vit_ref_pct,
        }

    # Left/right symmetry of knee & wrist selected heights (% height)
    def _pair_y_diff_pct(k_l: str, k_r: str) -> Optional[float]:
        a = joints_eval.get(k_l, {}).get("selected_xy")
        b = joints_eval.get(k_r, {}).get("selected_xy")
        if not a or not b:
            return None
        return round(abs(a[1] - b[1]) / span_y * 100.0, 3)

    return {
        "case_id": bundle["case_id"],
        "dims": bundle["dims"],
        "char_span_y_px": round(span_y, 2),
        "exported_layer_count": len(layers),
        "expected_18_present_count": sum(1 for k in M1_FRONT_EXPECTED_18 if k in layers),
        "missing_expected_18": [k for k in M1_FRONT_EXPECTED_18 if k not in layers],
        "extra_layers": sorted(set(layers.keys()) - set(M1_FRONT_EXPECTED_18)),
        "bilateral_all_consistent": all(v is not False for v in bilateral.values()),
        "bilateral_pairs": bilateral,
        "foreground": {
            "alpha_gt0_px": fg_vis_px,
            "alpha_ge128_px": fg_op_px,
            "partial_alpha_1_254_px": int(fg_partial.sum()),
            "partial_alpha_pct_of_fg_gt0": round(int(fg_partial.sum()) / max(1, fg_vis_px) * 100.0, 3),
            "named_layers_gt0_px": int((cov_vis > 0).sum()),
            "named_layers_gt0_pct": round(int((cov_vis > 0).sum()) / max(1, fg_vis_px) * 100.0, 3),
            "named_layers_ge128_px": int((cov_op > 0).sum()),
            "named_layers_ge128_pct": round(int((cov_op > 0).sum()) / max(1, fg_op_px) * 100.0, 3),
        },
        "residual_and_unresolved": {
            "residual_gt0_px": int(res_vis.sum()),
            "residual_gt0_pct_of_fg": round(int(res_vis.sum()) / max(1, fg_vis_px) * 100.0, 4),
            "residual_ge128_px": int(res_op.sum()),
            "residual_ge128_pct_of_fg_ge128": round(int(res_op.sum()) / max(1, fg_op_px) * 100.0, 4),
            "pending_px": int(pending.sum()),
            "pending_pct_of_fg_gt0": round(int(pending.sum()) / max(1, fg_vis_px) * 100.0, 4),
            "disputed_px": int(disputed.sum()),
            "unknown_px": int(unknown.sum()),
            "pending_in_residual_px": pending_in_res,
            "disputed_in_residual_px": disputed_in_res,
            "unknown_in_residual_px": unknown_in_res,
            "pending_disputed_overlap_px": pending_and_disputed_overlap,
            "unresolved_union_px": unresolved_union_px,
            "no_double_count_note_vi": "pending & disputed là tập con nằm bên trong residual/miền đo; không cộng gộp pending + residual.",
        },
        "integrity": {
            "empty_layers": empty_layers,
            "duplicate_layer_groups": dup_groups,
            "overlap_named_layers_px": int((cov_vis > 1).sum()),
            "overlap_with_residual_px": int((cov_total > 1).sum()),
            "rgba_diff_before_residual_px": int(np.any(diff_before > 0, axis=2).sum()),
            "rgba_diff_after_residual_px": int(np.any(diff_after > 0, axis=2).sum()),
            "reassembly_integrity_ok": bool(
                int(np.any(diff_after > 0, axis=2).sum()) == 0
                and int((cov_total > 1).sum()) == 0
                and not empty_layers
                and not dup_groups
            ),
            "semantic_label_accuracy_verified": False,
        },
        "dark_bg_fringe": {
            "bright_luma_ge220_px": int(bright_luma.sum()),
            "bright_luma_ge220_pct_of_fg_gt0": round(int(bright_luma.sum()) / max(1, fg_vis_px) * 100.0, 3),
            "bright_luma_ge220_pct_of_partial": round(int(bright_luma.sum()) / max(1, int(fg_partial.sum())) * 100.0, 2),
            "white_rgb_ge235_px": int(bright_white.sum()),
            "white_rgb_ge235_pct_of_fg_gt0": round(int(bright_white.sum()) / max(1, fg_vis_px) * 100.0, 3),
        },
        "stray_fragments": {
            "total_stray_gt0_px": total_stray_vis_px,
            "total_stray_gt0_pct_of_fg": round(total_stray_vis_px / max(1, fg_vis_px) * 100.0, 4),
            "total_stray_ge128_px": total_stray_op_px,
            "total_stray_ge128_pct_of_fg_ge128": round(total_stray_op_px / max(1, fg_op_px) * 100.0, 4),
            "total_stray_ge128_components": total_stray_op_cc,
            "spotlight_forearm_shin": spotlight_strays,
        },
        "contacts_alpha_ge128": contacts,
        "occlusion": occlusion,
        "joints_pct_height": joints_eval,
        "joint_asymmetry_y_pct_height": {
            "knee_left_right_y_diff_pct": _pair_y_diff_pct("left_knee", "right_knee"),
            "wrist_left_right_y_diff_pct": _pair_y_diff_pct("left_wrist", "right_wrist"),
            "shoulder_left_right_y_diff_pct": _pair_y_diff_pct("left_shoulder", "right_shoulder"),
        },
        "per_layer": per_layer,
    }


def _select_shoulder_pivot(geom_doc: Dict[str, Any], side: str) -> Tuple[float, float, str]:
    """Identical deterministic shoulder pivot rule matching scripts/m1.py."""
    jname = f"{side}_shoulder"
    f_sel = geom_doc.get("fusion", {}).get("joints", {}).get(jname, {}).get("selected")
    if f_sel is not None:
        return (float(f_sel[0]), float(f_sel[1]), "fusion_selected")
    for p in geom_doc["baseline"]["pose"]["keypoints"]:
        if p["id"] == jname and p.get("xy") is not None:
            return (float(p["xy"][0]), float(p["xy"][1]), "mediapipe_pose")
    raise ValueError(f"Missing shoulder pivot {jname!r}")


def _alpha_over(bottom: np.ndarray, top: np.ndarray) -> np.ndarray:
    """Porter-Duff source-over compositing for uint8 RGBA arrays."""
    out = bottom.astype(np.float32)
    src = top.astype(np.float32)
    sa = src[:, :, 3:4] / 255.0
    da = out[:, :, 3:4] / 255.0
    out_a = sa + da * (1.0 - sa)
    safe_a = np.where(out_a > 1e-6, out_a, 1.0)
    out_rgb = (src[:, :, :3] * sa + out[:, :, :3] * da * (1.0 - sa)) / safe_a
    res = np.zeros_like(bottom, dtype=np.uint8)
    res[:, :, :3] = np.clip(np.rint(out_rgb), 0, 255).astype(np.uint8)
    res[:, :, 3:4] = np.clip(np.rint(out_a * 255.0), 0, 255).astype(np.uint8)
    res[res[:, :, 3] == 0] = 0
    return res


def _get_stray_mask(arr_rgba: np.ndarray, alpha_thresh: int = 128) -> Tuple[np.ndarray, int]:
    """Return boolean mask of non-main 8-connected components and stray component count."""
    m = arr_rgba[:, :, 3] >= alpha_thresh
    if not m.any():
        return np.zeros_like(m, dtype=bool), 0
    n_cc, lbl, stats, _ = cv2.connectedComponentsWithStats(m.astype(np.uint8), connectivity=8)
    if n_cc <= 2:
        return np.zeros_like(m, dtype=bool), 0
    main_id = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    return (lbl > 0) & (lbl != main_id), n_cc - 2


def evaluate_arm_chain_rotations(
    bundle: Dict[str, Any],
    masks_out_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Rotate left & right unrecovered arm chains (upper_arm+forearm+hand) at 0, ±10, ±25 deg.

    Explicitly separates:
    - vacated_background_px: arm left open space away from joint band (normal, NOT an error).
    - joint_gap_px: holes opened inside rest joint-contact band J_band = dilate(S, r_joint) & A_0.
    - abnormal_collision_px: rotated arm overlapping static body S OUTSIDE shoulder pivot disc D_sh
      and rest-contact halo N_0 (normal rest contact excluded!).
    - out_of_bounds_clipped_px: opaque arm pixels transformed outside [0, W-1] x [0, H-1].
    - dragged_stray_fragments_px: non-main 8-connected components of moving arm layers carried along.
    """
    layers = bundle["layers_rgba"]
    residual = bundle["residual_rgba"]
    fg_rgba = bundle["fg_rgba"]
    h, w = fg_rgba.shape[:2]
    span_y = float(bundle["char_span_y"])
    r_joint = max(4, int(round(0.025 * span_y)))

    # Build rest unrecovered composite (strictly unrecovered layers + residual)
    rest_comp = np.zeros_like(fg_rgba)
    for k in sorted(layers.keys(), key=_z_order):
        arr = layers[k]
        act = arr[:, :, 3] > 0
        rest_comp[act] = arr[act]
    res_act = residual[:, :, 3] > 0
    rest_comp[res_act] = residual[res_act]

    results: Dict[str, Any] = {
        "case_id": bundle["case_id"],
        "canvas_wh": [w, h],
        "char_span_y_px": round(span_y, 2),
        "r_joint_px": r_joint,
        "r_joint_formula": "max(4, round(0.025 * char_span_y))",
        "interpolation": "cv2.warpAffine(INTER_LINEAR, borderValue=(0,0,0,0))",
        "formulas": {
            "A_0": "opaque mask (alpha >= 128) of moving arm chain (upper_arm + forearm + hand) at 0 deg",
            "A_0_upper": "opaque mask (alpha >= 128) of moving upper_arm layer at 0 deg",
            "A_theta": "opaque mask (alpha >= 128) of moving arm chain rotated rigidly around shoulder pivot by theta",
            "S": "opaque mask (alpha >= 128) of all static named layers + residual (excluding moving arm chain)",
            "S_torso": "opaque mask (alpha >= 128) of parent torso layer (excludes skirt hem & stray residual specks)",
            "J_band": "dilate(S_torso, r_joint) & A_0_upper  (true shoulder-to-torso joint zone; avoids false forearm/hem gaps)",
            "vacated_background": "(A_0 \\ (A_theta | S)) \\ J_band  [normal background revealed, NOT an error]",
            "joint_gap": "(A_0 \\ (A_theta | S)) & J_band  [denominator: |A_0| and |J_band|]",
            "D_sh": "disk of radius r_joint centered at shoulder pivot",
            "N_0": "dilate(A_0, 2) & S_named  (normal rest-pose boundary contact with named static layers)",
            "abnormal_collision": "(A_theta & S_named) \\ (D_sh | N_0)  [excludes normal pivot, rest contact & residual specks]",
            "out_of_bounds_clipped": "count of pixels (x, y) in A_0 whose forward-rotated (x', y') falls outside [0, W-1]x[0, H-1]",
            "dragged_stray_fragments": "non-main 8-connected components (alpha >= 128 and alpha > 0) inside the 3 moving arm layers",
        },
        "arms": {},
        "rendered_samples": {},
    }

    yy, xx = np.indices((h, w), dtype=np.float64)

    for side, chain_names in ARM_CHAINS.items():
        px, py, piv_src = _select_shoulder_pivot(bundle["geom_doc"], side)

        # Combine moving chain RGBA (disjoint at rest!) & static RGBA (below/above arm z-order)
        moving_rgba = np.zeros_like(fg_rgba)
        stray_op_mask = np.zeros((h, w), dtype=bool)
        stray_op_cc = 0
        stray_vis_px = 0
        for cname in chain_names:
            arr = layers[cname]
            act = arr[:, :, 3] > 0
            moving_rgba[act] = arr[act]
            sm_op, cc_op = _get_stray_mask(arr, 128)
            sm_vis, _ = _get_stray_mask(arr, 1)
            stray_op_mask |= sm_op
            stray_op_cc += cc_op
            stray_vis_px += int(sm_vis.sum())

        arm_min_z = min(_z_order(c) for c in chain_names)
        static_below = np.zeros_like(fg_rgba)
        static_above = np.zeros_like(fg_rgba)
        for k in sorted(layers.keys(), key=_z_order):
            if k in chain_names:
                continue
            arr = layers[k]
            act = arr[:, :, 3] > 0
            if _z_order(k) < arm_min_z:
                static_below[act] = arr[act]
            else:
                static_above[act] = arr[act]
        # Place residual in static_below (disjoint from moving_rgba at rest!)
        static_below[res_act] = residual[res_act]

        A_0 = moving_rgba[:, :, 3] >= 128
        A_0_upper = layers[chain_names[0]][:, :, 3] >= 128
        S_named = np.zeros((h, w), dtype=bool)
        for k, arr in layers.items():
            if k not in chain_names:
                S_named |= arr[:, :, 3] >= 128
        S = S_named | (residual[:, :, 3] >= 128)
        S_torso = (layers["torso"][:, :, 3] >= 128) if "torso" in layers else S_named
        arm_area = max(1, int(A_0.sum()))

        ell_j = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r_joint + 1, 2 * r_joint + 1))
        J_band = (cv2.dilate(S_torso.astype(np.uint8), ell_j) > 0) & A_0_upper
        j_band_area = max(1, int(J_band.sum()))

        D_sh = ((xx - px) ** 2 + (yy - py) ** 2) <= (float(r_joint) ** 2)
        N_0 = (cv2.dilate(A_0.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0) & S_named

        # Moving arm coordinates for exact out-of-bounds clipping check
        ay0, ax0 = np.where(A_0)
        arm_pts = np.stack([ax0.astype(np.float64), ay0.astype(np.float64), np.ones(len(ax0))], axis=1)

        angles_out: Dict[str, Any] = {}
        for deg in ROTATION_ANGLES:
            if deg == 0.0:
                rot_arm = moving_rgba.copy()
                rot_stray = stray_op_mask.copy()
                clipped_px = 0
                comp = rest_comp.copy()
            else:
                M = cv2.getRotationMatrix2D((px, py), float(deg), 1.0)
                rot_arm = cv2.warpAffine(
                    moving_rgba,
                    M,
                    (w, h),
                    flags=cv2.INTER_LINEAR,
                    borderMode=cv2.BORDER_CONSTANT,
                    borderValue=(0, 0, 0, 0),
                )
                rot_stray = (
                    cv2.warpAffine(
                        stray_op_mask.astype(np.uint8) * 255,
                        M,
                        (w, h),
                        flags=cv2.INTER_NEAREST,
                        borderMode=cv2.BORDER_CONSTANT,
                        borderValue=0,
                    )
                    > 127
                )
                # Forward-mapped arm pixels falling outside canvas
                mapped = arm_pts @ M.T
                oob = (mapped[:, 0] < 0.0) | (mapped[:, 0] > (w - 1)) | (mapped[:, 1] < 0.0) | (mapped[:, 1] > (h - 1))
                clipped_px = int(oob.sum())
                comp = _alpha_over(_alpha_over(static_below, rot_arm), static_above)

            A_th = rot_arm[:, :, 3] >= 128
            C_th = A_th | S
            vacated_all = A_0 & ~C_th
            joint_gap = vacated_all & J_band
            vacated_bg = vacated_all & ~J_band
            raw_overlap = A_th & S_named
            abn_coll = raw_overlap & ~(D_sh | N_0)

            rest_diff_px = int(np.any(comp != rest_comp, axis=2).sum()) if deg == 0.0 else None

            # Direction semantics: in OpenCV getRotationMatrix2D (+deg is CCW on screen):
            # - On character's LEFT arm (viewer RIGHT +x): +deg lifts arm UP/OUT (abduction), -deg swings IN toward torso (adduction).
            # - On character's RIGHT arm (viewer LEFT -x): -deg lifts arm UP/OUT (abduction), +deg swings IN toward torso (adduction).
            if deg == 0.0:
                motion_vi = "tư thế nghỉ 0°"
            elif (side == "left" and deg > 0) or (side == "right" and deg < 0):
                motion_vi = f"nâng ra ngoài (abduction {abs(deg):.0f}°)"
            else:
                motion_vi = f"khép vào thân (adduction {abs(deg):.0f}°)"

            key = f"{deg:+.0f}".replace("+0", "0")
            entry = {
                "angle_deg": deg,
                "motion_vi": motion_vi,
                "arm_area_px": arm_area,
                "j_band_area_px": j_band_area,
                "vacated_background_px": int(vacated_bg.sum()),
                "joint_gap_px": int(joint_gap.sum()),
                "joint_gap_pct_of_arm": round(int(joint_gap.sum()) / arm_area * 100.0, 3),
                "joint_gap_pct_of_jband": round(int(joint_gap.sum()) / j_band_area * 100.0, 3),
                "total_overlap_with_static_px": int(raw_overlap.sum()),
                "abnormal_collision_px": int(abn_coll.sum()),
                "abnormal_collision_pct_of_arm": round(int(abn_coll.sum()) / arm_area * 100.0, 3),
                "out_of_bounds_clipped_px": clipped_px,
                "out_of_bounds_clipped_pct_of_arm": round(clipped_px / arm_area * 100.0, 3),
                "dragged_stray_opaque_px": int(stray_op_mask.sum()),
                "dragged_stray_visible_px": stray_vis_px,
                "dragged_stray_opaque_cc": stray_op_cc,
                "rest_0deg_rgba_diff_px": rest_diff_px,
            }
            angles_out[key] = entry

            # Save error mask PNG + composite for ±25° (and keep in memory for visual sheet)
            if abs(deg) == 25.0:
                err_vis = _composite_on_bg(comp, (245, 247, 250))
                # Overlay error categories cleanly
                err_vis[vacated_bg] = (175, 210, 245)      # soft sky-blue = normal vacated bg
                err_vis[joint_gap] = (235, 35, 45)         # bright red = joint gap
                err_vis[abn_coll] = (245, 138, 20)         # bright orange = abnormal collision
                err_vis[rot_stray] = (225, 25, 215)        # vivid magenta = dragged stray fragments
                if masks_out_dir is not None:
                    masks_out_dir.mkdir(parents=True, exist_ok=True)
                    tag = f"{bundle['case_id']}_{side}_{key.replace('+','p').replace('-','m')}deg"
                    save_png(masks_out_dir / f"{tag}_error_overlay.png", err_vis)
                    # Also save machine-readable encoded mask (0=none, 64=vacated_bg, 128=joint_gap, 192=abn_coll, 255=stray)
                    code_mask = np.zeros((h, w), dtype=np.uint8)
                    code_mask[vacated_bg] = 64
                    code_mask[joint_gap] = 128
                    code_mask[abn_coll] = 192
                    code_mask[rot_stray] = 255
                    save_png(masks_out_dir / f"{tag}_error_mask.png", code_mask)
                results["rendered_samples"][f"{side}_{key}"] = err_vis

        results["arms"][side] = {
            "chain_layers": list(chain_names),
            "pivot_xy": [round(px, 2), round(py, 2)],
            "pivot_source": piv_src,
            "arm_area_px": arm_area,
            "j_band_area_px": j_band_area,
            "stray_opaque_px": int(stray_op_mask.sum()),
            "stray_visible_px": stray_vis_px,
            "stray_opaque_cc": stray_op_cc,
            "angles": angles_out,
        }

    return results


def _make_part_overlay(bundle: Dict[str, Any]) -> np.ndarray:
    """Create semi-transparent layer overlay with crisp borders + yellow residual + magenta disputed."""
    orig = bundle["orig_rgb"]
    layers = bundle["layers_rgba"]
    residual = bundle["residual_rgba"]
    disputed = bundle["disputed_mask"]
    h, w = orig.shape[:2]
    pm = np.full((h, w, 3), 246, dtype=np.uint8)
    for k in sorted(layers.keys(), key=_z_order):
        m = layers[k][:, :, 3] > 0
        pm[m] = _part_color(k)
    blend = (0.48 * orig.astype(np.float32) + 0.52 * pm.astype(np.float32)).astype(np.uint8)
    for k, arr in layers.items():
        m = arr[:, :, 3] >= 128
        cnts, _ = cv2.findContours(m.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        cv2.drawContours(blend, cnts, -1, (15, 18, 25), 1)
    blend[residual[:, :, 3] > 0] = (255, 225, 25)
    blend[disputed] = (235, 30, 185)
    return blend


def render_side_by_side_8zones(
    front_bundle: Dict[str, Any],
    apose_bundle: Dict[str, Any],
    title_prefix: str,
    out_unlabeled: Path,
    out_labeled: Path,
) -> None:
    """Render side-by-side 8-zone comparison boards (front vs A-pose) at identical character scale.

    Each zone tile puts `front` on the LEFT half and `A-pose` on the RIGHT half at matching
    relative character height so boundaries, hair/neck, axilla, elbows, wrists, fingers,
    belt/hem, and legs/boots can be compared directly.
    """
    def _char_box(b: Dict[str, Any]) -> Tuple[int, int, float, float]:
        ys, xs = np.where(b["alpha"] >= 128)
        y0, y1 = int(ys.min()), int(ys.max())
        cx = 0.5 * (int(xs.min()) + int(xs.max()))
        return y0, y1, float(y1 - y0), cx

    fy0, fy1, fspan, fcx = _char_box(front_bundle)
    ay0, ay1, aspan, acx = _char_box(apose_bundle)

    # Fractional character-relative crop boxes (dx_l, dx_r, fy_top, fy_bot) around torso center
    # (character right is -dx, character left is +dx)
    zones = [
        ("1. Tóc – cổ", [(-0.13, 0.13, -0.02, 0.22)]),
        ("2. Vai / nách trái NV (+x)", [(0.00, 0.22, 0.13, 0.34)]),
        ("3. Vai / nách phải NV (-x)", [(-0.22, 0.00, 0.13, 0.34)]),
        ("4. Khuỷu tay (phải | trái)", [(-0.25, -0.09, 0.27, 0.43), (0.09, 0.25, 0.27, 0.43)]),
        ("5. Giáp – cổ tay (phải | trái)", [(-0.28, -0.11, 0.35, 0.52), (0.11, 0.28, 0.35, 0.52)]),
        ("6. Bàn tay – ngón (phải | trái)", [(-0.29, -0.15, 0.43, 0.59), (0.15, 0.29, 0.43, 0.59)]),
        ("7. Đai – tà trước / sau", [(-0.16, 0.16, 0.31, 0.64)]),
        ("8. Khe chân – gối – ủng", [(-0.17, 0.17, 0.54, 1.02)]),
    ]

    f_dark = _composite_on_bg(front_bundle["fg_rgba"], (26, 30, 40))
    a_dark = _composite_on_bg(apose_bundle["fg_rgba"], (26, 30, 40))
    f_lbl = _make_part_overlay(front_bundle)
    a_lbl = _make_part_overlay(apose_bundle)

    def _crop_rel(img: np.ndarray, y0: int, span: float, cx: float, specs: List[Tuple[float, float, float, float]]) -> np.ndarray:
        ih, iw = img.shape[:2]
        parts = []
        for dx0, dx1, f0, f1 in specs:
            x0 = max(0, int(round(cx + dx0 * span)))
            x1 = min(iw, int(round(cx + dx1 * span)))
            ry0 = max(0, int(round(y0 + f0 * span)))
            ry1 = min(ih, int(round(y0 + f1 * span)))
            parts.append(img[ry0:ry1, x0:x1])
        if len(parts) == 1:
            return parts[0]
        div = np.full((parts[0].shape[0], 3, 3), (120, 128, 145), dtype=np.uint8)
        return np.concatenate([parts[0], div, parts[1]], axis=1)

    def _fit(arr: np.ndarray, tw: int, th: int) -> Tuple[Image.Image, int, int]:
        sh, sw = arr.shape[:2]
        sc = min(tw / max(1, sw), th / max(1, sh))
        nw, nh = max(1, int(round(sw * sc))), max(1, int(round(sh * sc)))
        return Image.fromarray(arr).resize((nw, nh), Image.Resampling.LANCZOS), (tw - nw) // 2, (th - nh) // 2

    cols, rows = 4, 2
    tile_w, tile_h = 460, 390
    gap, pad, header_h, footer_h = 16, 22, 74, 48
    total_w = pad * 2 + cols * tile_w + (cols - 1) * gap
    total_h = header_h + rows * tile_h + (rows - 1) * gap + footer_h

    f_title = _load_font(20, bold=True)
    f_sub = _load_font(14, bold=False)
    f_tile = _load_font(14, bold=True)
    f_tag = _load_font(12, bold=True)

    for mode, f_src, a_src, out_p, subtitle in [
        (
            "KHÔNG NHÃN (nền tối soi biên & tách nền)",
            f_dark, a_dark, out_unlabeled,
            "Mỗi ô: nửa trái = front gốc | nửa phải = A-pose trên nền tối #1A1E28 (cùng tỷ lệ chiều cao nhân vật).",
        ),
        (
            "CÓ NHÃN LỚP (vàng = phần dư · hồng = tranh chấp)",
            f_lbl, a_lbl, out_labeled,
            "Mỗi ô: nửa trái = front gốc | nửa phải = A-pose có lớp phủ phân vùng (so trực tiếp biên vai/nách, giáp tay, tà/đùi, gối, ủng).",
        ),
    ]:
        canvas = Image.new("RGB", (total_w, total_h), (246, 247, 250))
        draw = ImageDraw.Draw(canvas)
        draw.text((pad, 14), f"MV-03 · {title_prefix} · 8 vùng song song — {mode}", fill=(22, 28, 40), font=f_title)
        draw.text((pad, 42), subtitle, fill=(70, 80, 95), font=f_sub)

        for idx, (zname, specs) in enumerate(zones):
            r, c = idx // cols, idx % cols
            tx = pad + c * (tile_w + gap)
            ty = header_h + r * (tile_h + gap)
            draw.rectangle([tx, ty, tx + tile_w - 1, ty + tile_h - 1], fill=(255, 255, 255), outline=(185, 192, 205), width=2)
            draw.text((tx + 8, ty + 4), zname, fill=(25, 34, 50), font=f_tile)

            fc = _crop_rel(f_src, fy0, fspan, fcx, specs)
            ac = _crop_rel(a_src, ay0, aspan, acx, specs)
            half_w = (tile_w - 8) // 2
            inner_y = ty + 42
            inner_h = tile_h - 46

            draw.text((tx + 8, ty + 24), "front gốc", fill=(30, 95, 180), font=f_tag)
            draw.text((tx + 6 + half_w + 4, ty + 24), "A-pose", fill=(20, 125, 65), font=f_tag)
            draw.line([(tx + half_w + 4, ty + 24), (tx + half_w + 4, ty + tile_h - 4)], fill=(205, 210, 220), width=1)

            im_f, ox1, oy1 = _fit(fc, half_w - 2, inner_h)
            im_a, ox2, oy2 = _fit(ac, half_w - 2, inner_h)
            canvas.paste(im_f, (tx + 2 + ox1, inner_y + oy1))
            canvas.paste(im_a, (tx + 6 + half_w + ox2, inner_y + oy2))

        draw.text(
            (pad, total_h - 30),
            "Lưu ý: Không quy toàn bộ khác biệt cho tư thế vì Google Flow cũng thay đổi nét vẽ & hoa văn. Không coi ghép đúng màu là nhãn đúng.",
            fill=(70, 80, 95), font=f_sub,
        )
        out_p.parent.mkdir(parents=True, exist_ok=True)
        canvas.save(out_p, format="PNG", compress_level=6)


def render_stray_and_hem_leg_visual(
    cases: Dict[str, Dict[str, Any]],
    metrics: Dict[str, Dict[str, Any]],
    out_path: Path,
) -> None:
    """Dedicated visual highlighting 8-connected stray fragments of forearm/shin + hem-leg cycle."""
    order = ("native_front", "native_apose", "ctrl_front", "ctrl_apose")
    titles = {
        "native_front": "front gốc (349×887)",
        "native_apose": "A-pose MV-02 (960×1600)",
        "ctrl_front": "front đối chứng (576×960)",
        "ctrl_apose": "A-pose đối chứng (576×960)",
    }
    pw, ph = 360, 620
    header_h, footer_h, gap, pad = 82, 86, 16, 22
    total_w = pad * 2 + 4 * pw + 3 * gap
    total_h = header_h + ph + footer_h

    sheet = Image.new("RGB", (total_w, total_h), (246, 247, 250))
    draw = ImageDraw.Draw(sheet)
    f_title = _load_font(20, bold=True)
    f_sub = _load_font(14, bold=False)
    f_badge = _load_font(14, bold=True)
    f_small = _load_font(12, bold=False)

    draw.text(
        (pad, 14),
        "MV-03 · Kiểm tra riêng mảnh rời (cẳng tay/cẳng chân) & vòng che khuất hem–leg trên 4 bản",
        fill=(22, 28, 40), font=f_title,
    )
    draw.text(
        (pad, 44),
        "Hồng đậm + vòng tròn đỏ = mảnh rời 8-liên thông ngoài mảng chính (alpha>0) của forearm/shin | Xanh ngọc = hem | Đỏ cam = biên hem–leg đảo chiều.",
        fill=(70, 80, 95), font=f_sub,
    )

    for idx, cid in enumerate(order):
        b = cases[cid]
        m = metrics[cid]
        h, w = b["alpha"].shape
        vis = np.full((h, w, 3), 245, dtype=np.uint8)
        vis[b["alpha"] > 0] = (212, 216, 224)

        # Tint hem & legs lightly
        if "hem" in b["layers_rgba"]:
            vis[b["layers_rgba"]["hem"][:, :, 3] >= 128] = (140, 210, 205)
        for lk in ("left_thigh", "right_thigh", "left_shin", "right_shin"):
            if lk in b["layers_rgba"]:
                vis[b["layers_rgba"][lk][:, :, 3] >= 128] = (175, 178, 195)
        for fk in ("left_forearm", "right_forearm"):
            if fk in b["layers_rgba"]:
                vis[b["layers_rgba"][fk][:, :, 3] >= 128] = (180, 200, 232)

        # Draw hem-leg reversed contacts (predicted_front == 'leg')
        for cinfo in m["occlusion"]["hem_leg_contacts"]:
            if cinfo["predicted_front"] == "leg":
                x0, y0, x1, y1 = cinfo["contact_box"]
                cv2.rectangle(vis, (x0 - 3, y0 - 3), (x1 + 3, y1 + 3), (235, 85, 25), 3)

        # Highlight stray pixels & draw red circles around stray components of forearm/shin
        for sk in STRAY_SPOTLIGHT_LAYERS:
            if sk not in b["layers_rgba"]:
                continue
            sm, _ = _get_stray_mask(b["layers_rgba"][sk], alpha_thresh=1)
            if sm.any():
                vis[sm] = (235, 20, 200)
                n_cc, lbl, stats, cents = cv2.connectedComponentsWithStats(sm.astype(np.uint8), 8)
                for cc in range(1, n_cc):
                    cx_c, cy_c = int(round(cents[cc][0])), int(round(cents[cc][1]))
                    cv2.circle(vis, (cx_c, cy_c), max(10, int(0.015 * h)), (220, 25, 45), 2)

        # Fit into panel
        sc = min(pw / w, ph / h)
        nw, nh = int(round(w * sc)), int(round(h * sc))
        px = pad + idx * (pw + gap)
        draw.rectangle([px, header_h, px + pw - 1, header_h + ph - 1], fill=(255, 255, 255), outline=(185, 192, 205), width=2)
        sheet.paste(Image.fromarray(vis).resize((nw, nh), Image.Resampling.LANCZOS), (px + (pw - nw) // 2, header_h + (ph - nh) // 2))
        draw.text((px + 6, header_h - 22), titles[cid], fill=(30, 40, 60), font=f_badge)

        sf = m["stray_fragments"]["spotlight_forearm_shin"]
        fa_stray = sf.get("left_forearm", {}).get("alpha_gt0_stray_px", 0) + sf.get("right_forearm", {}).get("alpha_gt0_stray_px", 0)
        sh_stray = sf.get("left_shin", {}).get("alpha_gt0_stray_px", 0) + sf.get("right_shin", {}).get("alpha_gt0_stray_px", 0)
        cyc = m["occlusion"]["cyclic_pairs"]
        draw.text((px + 4, header_h + ph + 10), f"Mảnh rời (>0): forearm={fa_stray}px | shin={sh_stray}px", fill=(45, 52, 68), font=f_small)
        draw.text((px + 4, header_h + ph + 30), f"Tổng mảnh rời đục: {m['stray_fragments']['total_stray_ge128_px']}px ({m['stray_fragments']['total_stray_ge128_components']} mảnh)", fill=(45, 52, 68), font=f_small)
        draw.text((px + 4, header_h + ph + 50), f"Vòng che khuất: {cyc if cyc else 'Không (0)'}", fill=(195, 55, 20) if cyc else (25, 125, 65), font=f_small)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, format="PNG", compress_level=6)


def render_rotation_comparison_sheet(
    front_rot: Dict[str, Any],
    apose_rot: Dict[str, Any],
    title_prefix: str,
    out_path: Path,
) -> None:
    """Render 2x4 grid comparing front vs A-pose arm-chain rotations at ±25 deg with error masks."""
    pw, ph = 340, 500
    header_h, footer_h, gap, pad = 82, 64, 14, 22
    total_w = pad * 2 + 4 * pw + 3 * gap
    total_h = header_h + 2 * ph + gap + footer_h

    sheet = Image.new("RGB", (total_w, total_h), (246, 247, 250))
    draw = ImageDraw.Draw(sheet)
    f_title = _load_font(20, bold=True)
    f_sub = _load_font(14, bold=False)
    f_badge = _load_font(13, bold=True)
    f_tiny = _load_font(12, bold=False)

    draw.text(
        (pad, 14),
        f"MV-03 · {title_prefix} · Xoay chuỗi cánh tay (lớp chưa phục dựng) tại ±25°",
        fill=(22, 28, 40), font=f_title,
    )
    draw.text(
        (pad, 44),
        "Chú giải mặt nạ lỗi: Đỏ = khe hở tại khớp | Cam = va chạm bất thường | Xanh nhạt = nền lộ bình thường (không tính lỗi) | Hồng = mảnh rời kéo theo.",
        fill=(70, 80, 95), font=f_sub,
    )

    cols_spec = [
        ("left", "+25", "Tay trái +25° (nâng ra ngoài)"),
        ("left", "-25", "Tay trái -25° (khép vào thân)"),
        ("right", "-25", "Tay phải -25° (nâng ra ngoài)"),
        ("right", "+25", "Tay phải +25° (khép vào thân)"),
    ]
    rows_spec = [
        ("front gốc", front_rot),
        ("A-pose", apose_rot),
    ]

    for r_idx, (r_lbl, rot_obj) in enumerate(rows_spec):
        for c_idx, (side, akey, col_lbl) in enumerate(cols_spec):
            px = pad + c_idx * (pw + gap)
            py = header_h + r_idx * (ph + gap)
            draw.rectangle([px, py, px + pw - 1, py + ph - 1], fill=(255, 255, 255), outline=(185, 192, 205), width=2)
            draw.text((px + 6, py + 4), f"{r_lbl} · {col_lbl}", fill=(28, 36, 54), font=f_badge)

            img_arr = rot_obj["rendered_samples"][f"{side}_{akey}"]
            ih, iw = img_arr.shape[:2]
            inner_h = ph - 52
            sc = min((pw - 8) / iw, inner_h / ih)
            nw, nh = int(round(iw * sc)), int(round(ih * sc))
            sheet.paste(
                Image.fromarray(img_arr).resize((nw, nh), Image.Resampling.LANCZOS),
                (px + (pw - nw) // 2, py + 24 + (inner_h - nh) // 2),
            )
            e = rot_obj["arms"][side]["angles"][akey]
            draw.text(
                (px + 6, py + ph - 24),
                f"Hở:{e['joint_gap_px']}({e['joint_gap_pct_of_arm']}%) | Va:{e['abnormal_collision_px']} | Cắt:{e['out_of_bounds_clipped_px']} | Rời:{e['dragged_stray_opaque_px']}",
                fill=(45, 55, 70), font=f_tiny,
            )

    draw.text(
        (pad, total_h - 40),
        "Cùng quy tắc pivot vai (fusion/mediapipe) và nội suy song tuyến; tư thế nghỉ 0° khớp từng pixel RGBA (0 px sai khác). Không tự vá ảnh.",
        fill=(70, 80, 95), font=f_sub,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, format="PNG", compress_level=6)


def generate_verified_markdown_tables(manifest: Dict[str, Any]) -> str:
    """Auto-generate verified Markdown tables directly from mv03_manifest.json (zero hand copying!)."""
    m = manifest["metrics"]
    r = manifest["rotations"]
    lines: List[str] = []

    lines.append("### Bảng 1. Tổng hợp định lượng 4 bản (tính trực tiếp từ PNG và JSON, không cộng trùng mask)\n")
    lines.append("| Chỉ số | (a) front gốc (`349×887`) | (a) A-pose MV-02 (`960×1600`) | (b) front đối chứng (`576×960`) | (b) A-pose đối chứng (`576×960`) |")
    lines.append("|---|---:|---:|---:|---:|")

    order = ("native_front", "native_apose", "ctrl_front", "ctrl_apose")

    def _row(label: str, fn) -> None:
        vals = [str(fn(m[c])) for c in order]
        lines.append(f"| {label} | " + " | ".join(vals) + " |")

    _row("Chiều cao nhân vật `span_y` (px)", lambda x: f"{x['char_span_y_px']:.1f}")
    _row("Số lớp xuất (so với 18 lớp M1)", lambda x: f"{x['exported_layer_count']} ({x['expected_18_present_count']}/18)")
    _row("Foreground `alpha > 0` (px)", lambda x: f"{x['foreground']['alpha_gt0_px']:,}")
    _row("Foreground `alpha ≥ 128` (px)", lambda x: f"{x['foreground']['alpha_ge128_px']:,}")
    _row("Bán trong suốt `1..254` (px / % fg)", lambda x: f"{x['foreground']['partial_alpha_1_254_px']:,} ({x['foreground']['partial_alpha_pct_of_fg_gt0']}%)")
    _row("Phần dư `residual > 0` (px / % fg)", lambda x: f"{x['residual_and_unresolved']['residual_gt0_px']:,} ({x['residual_and_unresolved']['residual_gt0_pct_of_fg']}%)")
    _row("Phần dư đục `≥ 128` (px / % đục)", lambda x: f"{x['residual_and_unresolved']['residual_ge128_px']:,} ({x['residual_and_unresolved']['residual_ge128_pct_of_fg_ge128']}%)")
    _row("Chưa phân định `pending` (px / trong dư)", lambda x: f"{x['residual_and_unresolved']['pending_px']:,} ({x['residual_and_unresolved']['pending_in_residual_px']:,} trong dư)")
    _row("Tranh chấp `disputed` / `unknown` (px)", lambda x: f"{x['residual_and_unresolved']['disputed_px']} / {x['residual_and_unresolved']['unknown_px']}")
    _row("Lớp rỗng / trùng / chồng lắp (px)", lambda x: f"{len(x['integrity']['empty_layers'])} / {len(x['integrity']['duplicate_layer_groups'])} / {x['integrity']['overlap_with_residual_px']}")
    _row("Sai RGBA trước → sau cộng dư (px)", lambda x: f"{x['integrity']['rgba_diff_before_residual_px']:,} → {x['integrity']['rgba_diff_after_residual_px']}")
    _row("Viền sáng nền tối `luma≥220` (px / % fg)", lambda x: f"{x['dark_bg_fringe']['bright_luma_ge220_px']:,} ({x['dark_bg_fringe']['bright_luma_ge220_pct_of_fg_gt0']}%)")
    _row("Viền trắng `RGB≥235` (px / % fg)", lambda x: f"{x['dark_bg_fringe']['white_rgb_ge235_px']:,} ({x['dark_bg_fringe']['white_rgb_ge235_pct_of_fg_gt0']}%)")
    _row("Tổng mảnh rời `> 0` (px / % fg)", lambda x: f"{x['stray_fragments']['total_stray_gt0_px']:,} ({x['stray_fragments']['total_stray_gt0_pct_of_fg']}%)")
    _row("Tổng mảnh rời đục `≥ 128` (px / mảnh)", lambda x: f"{x['stray_fragments']['total_stray_ge128_px']:,} ({x['stray_fragments']['total_stray_ge128_components']} mảnh)")
    _row("Tiếp xúc bắp tay trái/phải–thân (px)", lambda x: f"{x['contacts_alpha_ge128']['left_upper_arm_touch_torso_px']} / {x['contacts_alpha_ge128']['right_upper_arm_touch_torso_px']}")
    _row("Tiếp xúc cẳng tay/bàn tay–thân/tà (px)", lambda x: f"{x['contacts_alpha_ge128']['left_forearm_touch_torso_or_hem_px'] + x['contacts_alpha_ge128']['right_forearm_touch_torso_or_hem_px']} / {x['contacts_alpha_ge128']['left_hand_touch_hem_or_thigh_px'] + x['contacts_alpha_ge128']['right_hand_touch_hem_or_thigh_px']}")
    _row("Vòng lặp che khuất (`cyclic_pairs`)", lambda x: ", ".join("/".join(p) for p in x["occlusion"]["cyclic_pairs"]) if x["occlusion"]["cyclic_pairs"] else "Không (0)")
    _row("Độ lệch Y gối trái–phải (% chiều cao)", lambda x: f"{x['joint_asymmetry_y_pct_height']['knee_left_right_y_diff_pct']}%")

    lines.append("\n### Bảng 2. Mảnh rời 8-liên thông của 4 lớp trọng điểm (`forearm` và `shin`)\n")
    lines.append("| Lớp | Bản | Mảnh rời `> 0` (px / mảnh / %) | Mảnh rời đục `≥ 128` (px / mảnh) | Khoảng cách tối đa tới mảng chính (px) |")
    lines.append("|---|---|---:|---:|---:|")
    for lk in STRAY_SPOTLIGHT_LAYERS:
        for cid, cname in [("native_front", "front gốc"), ("native_apose", "A-pose MV-02"), ("ctrl_front", "front đối chứng"), ("ctrl_apose", "A-pose đối chứng")]:
            s = m[cid]["stray_fragments"]["spotlight_forearm_shin"].get(lk)
            if not s:
                continue
            lines.append(
                f"| `{lk}` | {cname} | {s['alpha_gt0_stray_px']} px ({s['alpha_gt0_stray_cc']} mảnh · {s['alpha_gt0_stray_pct']}%) | "
                f"{s['alpha_ge128_stray_px']} px ({s['alpha_ge128_stray_cc']} mảnh) | {s['alpha_ge128_max_dist_px']} |"
            )

    lines.append("\n### Bảng 3. Sai lệch khớp giữa mô hình (`DWPose` vs `ViTPose`) và so với mốc kiểm tra trực quan độc lập (% chiều cao)\n")
    lines.append("| Khớp (phân loại hiển thị) | Bản | Lệch `DWPose–ViTPose` (% H) | Lệch `selected` vs mốc trực quan (% H / px) | Bất định mốc (% H) | Trong ngưỡng bất định? |")
    lines.append("|---|---|---:|---:|---:|---|")
    key_joints = (
        "left_shoulder", "right_shoulder", "left_elbow", "right_elbow",
        "left_wrist", "right_wrist", "left_hip", "right_hip", "left_knee", "right_knee",
    )
    for jk in key_joints:
        for cid, cname in [("native_front", "front gốc"), ("native_apose", "A-pose MV-02"), ("ctrl_front", "front đối chứng"), ("ctrl_apose", "A-pose đối chứng")]:
            je = m[cid]["joints_pct_height"][jk]
            dw_vit = f"{je['dw_vit_sep_pct_height']}%" if je["dw_vit_sep_pct_height"] is not None else "N/A"
            sel_chk = f"{je['selected_vs_checkmark_pct_height']}% ({je['selected_vs_checkmark_px']} px)" if je["selected_vs_checkmark_pct_height"] is not None else "N/A"
            within = "Có" if je["within_visual_uncertainty"] else ("Không" if je["within_visual_uncertainty"] is False else "N/A")
            lines.append(
                f"| `{jk}` ({je['visibility']}) | {cname} | {dw_vit} | {sel_chk} | ±{je['visual_uncertainty_pct_height']}% | {within} |"
            )

    lines.append("\n### Bảng 4. Xoay chuỗi cánh tay độc lập trên lớp chưa phục dựng (`0°, ±10°, ±25°`)\n")
    lines.append("| Bản | Tay | Góc (chuyển động) | Nền lộ bình thường (px) | Khe hở khớp (px / % tay / % vùng khớp) | Va chạm bất thường (px / % tay) | Cắt biên (px) | Mảnh rời kéo theo đục (px) |")
    lines.append("|---|---|---|---:|---:|---:|---:|---:|")
    for cid, cname in [("native_front", "(a) front gốc"), ("native_apose", "(a) A-pose MV-02"), ("ctrl_front", "(b) front đối chứng"), ("ctrl_apose", "(b) A-pose đối chứng")]:
        for side, slbl in [("left", "Trái NV"), ("right", "Phải NV")]:
            for akey in ("0", "-10", "+10", "-25", "+25"):
                e = r[cid]["arms"][side]["angles"][akey]
                lines.append(
                    f"| {cname} | {slbl} | `{akey}°` ({e['motion_vi']}) | {e['vacated_background_px']:,} | "
                    f"{e['joint_gap_px']:,} ({e['joint_gap_pct_of_arm']}% / {e['joint_gap_pct_of_jband']}%) | "
                    f"{e['abnormal_collision_px']:,} ({e['abnormal_collision_pct_of_arm']}%) | "
                    f"{e['out_of_bounds_clipped_px']:,} | {e['dragged_stray_opaque_px']:,} |"
                )

    return "\n".join(lines) + "\n"


def run_mv03_pipeline(
    out_dir: Path,
    mv02_manifest_path: Path = DEFAULT_MV02_MANIFEST,
    front_fixture_path: Path = DEFAULT_FRONT_FIXTURE,
    front_m1_meta_path: Path = DEFAULT_FRONT_M1_META,
    front_trial_path: Path = DEFAULT_FRONT_TRIAL,
    front_geom_path: Path = DEFAULT_FRONT_GEOM,
    checkmarks_path: Path = DEFAULT_CHECKMARKS,
    resume: bool = False,
    stop_after: Optional[str] = None,
    root: Path = ROOT,
) -> Dict[str, Any]:
    """Run full isolated MV-03 comparison (native + controlled equal-height rescans + arm rotations)."""
    out_dir = Path(out_dir).resolve()
    if out_dir.exists() and any(out_dir.iterdir()):
        if not resume:
            raise FileExistsError(f"Refusing to overwrite non-empty MV-03 directory: {out_dir}")
        if (out_dir / "mv03_manifest.json").exists():
            raise FileExistsError(f"MV-03 run already completed at {out_dir}; refusing overwrite.")

    src_info = verify_mv03_sources(
        mv02_manifest_path=mv02_manifest_path,
        front_fixture_path=front_fixture_path,
        front_m1_meta_path=front_m1_meta_path,
        front_trial_path=front_trial_path,
        front_geom_path=front_geom_path,
        checkmarks_path=checkmarks_path,
    )
    protected_before = _snapshot_protected_hashes(root, src_info)

    out_dir.mkdir(parents=True, exist_ok=True)
    ctrl_dir = out_dir / "controlled"
    ctrl_inputs_info = prepare_controlled_equal_height_inputs(
        front_path=Path(src_info["front_fixture_path"]),
        apose_path=Path(src_info["apose_norm_path"]),
        out_inputs_dir=ctrl_dir / "inputs",
    )

    # Run isolated 16-step M0.5 rescan on front_ctrl.png
    pipe_front = run_isolated_m05_pipeline(
        image_path=Path(ctrl_inputs_info["front_ctrl"]["path"]),
        pipeline_dir=ctrl_dir / "pipeline_front",
        resume=resume,
        stop_after=stop_after if stop_after else None,
        cwd=root,
    )
    if pipe_front["status"] == "paused":
        return {"schema_version": SCHEMA_VERSION, "status": "paused", "stage": "ctrl_front", "pipeline": pipe_front}

    # Run isolated 16-step M0.5 rescan on apose_ctrl.png
    pipe_apose = run_isolated_m05_pipeline(
        image_path=Path(ctrl_inputs_info["apose_ctrl"]["path"]),
        pipeline_dir=ctrl_dir / "pipeline_apose",
        resume=resume,
        stop_after=stop_after if stop_after else None,
        cwd=root,
    )
    if pipe_apose["status"] == "paused":
        return {"schema_version": SCHEMA_VERSION, "status": "paused", "stage": "ctrl_apose", "pipeline": pipe_apose}

    # Load all 4 unrecovered bundles directly from PNGs & JSONs
    mv02_manifest = _read_json(mv02_manifest_path)
    mv02_pipe_dir = Path(mv02_manifest["pipeline"]["isolated_dir"])
    mv02_dir = Path(src_info["mv02_dir"])

    bundles = {
        "native_front": load_case_bundle(
            case_id="native_front",
            geom_case_dir=Path(src_info["front_geom_path"]).parent,
            trial_case_dir=Path(src_info["front_trial_path"]).parent,
            cpu_obs_path=Path(src_info["front_cpu_path"]) if src_info["front_cpu_path"] else None,
            vit_json_path=Path(src_info["front_vit_path"]) if src_info["front_vit_path"] else None,
            layers_dir_override=Path(src_info["front_m1_dir"]) / "layers",
        ),
        "native_apose": load_case_bundle(
            case_id="native_apose",
            geom_case_dir=mv02_pipe_dir / "13_geometry/apose",
            trial_case_dir=mv02_pipe_dir / "15_trial/apose",
            cpu_obs_path=mv02_pipe_dir / "10_cpu/apose/observations.json",
            vit_json_path=mv02_pipe_dir / "11_vit/apose.json",
            layers_dir_override=mv02_dir / "export/layers",
        ),
        "ctrl_front": load_case_bundle(
            case_id="ctrl_front",
            geom_case_dir=Path(pipe_front["outputs"]["geometry"]) / "front_ctrl",
            trial_case_dir=Path(pipe_front["outputs"]["trial"]) / "front_ctrl",
            cpu_obs_path=Path(pipe_front["outputs"]["cpu"]) / "front_ctrl/observations.json",
            vit_json_path=Path(pipe_front["outputs"]["vit"]) / "front_ctrl.json",
        ),
        "ctrl_apose": load_case_bundle(
            case_id="ctrl_apose",
            geom_case_dir=Path(pipe_apose["outputs"]["geometry"]) / "apose_ctrl",
            trial_case_dir=Path(pipe_apose["outputs"]["trial"]) / "apose_ctrl",
            cpu_obs_path=Path(pipe_apose["outputs"]["cpu"]) / "apose_ctrl/observations.json",
            vit_json_path=Path(pipe_apose["outputs"]["vit"]) / "apose_ctrl.json",
        ),
    }

    checkmarks = _read_json(checkmarks_path)
    metrics = {
        "native_front": compute_case_metrics(bundles["native_front"], checkmarks["sources"]["front"], None),
        "native_apose": compute_case_metrics(bundles["native_apose"], checkmarks["sources"]["apose"], None),
        "ctrl_front": compute_case_metrics(
            bundles["ctrl_front"], checkmarks["sources"]["front"], ctrl_inputs_info["front_ctrl"]["transform"]
        ),
        "ctrl_apose": compute_case_metrics(
            bundles["ctrl_apose"], checkmarks["sources"]["apose"], ctrl_inputs_info["apose_ctrl"]["transform"]
        ),
    }

    # Arm-chain rotations on all 4 unrecovered bundles
    rot_masks_dir = out_dir / "rotation_masks"
    rotations_full = {
        cid: evaluate_arm_chain_rotations(bundles[cid], masks_out_dir=rot_masks_dir)
        for cid in ("native_front", "native_apose", "ctrl_front", "ctrl_apose")
    }

    # Render all comparison visuals
    vis_dir = out_dir / "visuals"
    render_side_by_side_8zones(
        bundles["native_front"],
        bundles["native_apose"],
        "(a) Độ phân giải gốc (front 349×887 vs A-pose 960×1600)",
        vis_dir / "crops_8zones_native_unlabeled.png",
        vis_dir / "crops_8zones_native_labeled.png",
    )
    render_side_by_side_8zones(
        bundles["ctrl_front"],
        bundles["ctrl_apose"],
        "(b) Đối chứng cùng chiều cao (576×960 · span_y=788 px)",
        vis_dir / "crops_8zones_ctrl_unlabeled.png",
        vis_dir / "crops_8zones_ctrl_labeled.png",
    )
    render_stray_and_hem_leg_visual(bundles, metrics, vis_dir / "stray_and_hem_leg_audit.png")
    render_rotation_comparison_sheet(
        rotations_full["native_front"],
        rotations_full["native_apose"],
        "(a) Độ phân giải gốc",
        vis_dir / "rotation_native_compare.png",
    )
    render_rotation_comparison_sheet(
        rotations_full["ctrl_front"],
        rotations_full["ctrl_apose"],
        "(b) Đối chứng cùng chiều cao (576×960)",
        vis_dir / "rotation_ctrl_compare.png",
    )

    # Strip numpy rendered_samples before writing JSON manifest
    rotations_json = {
        cid: {k: v for k, v in obj.items() if k != "rendered_samples"}
        for cid, obj in rotations_full.items()
    }

    # Verify all protected files & latest pointers unchanged
    protected_after = _snapshot_protected_hashes(root, src_info)
    unchanged = protected_before == protected_after
    if not unchanged:
        changed = [k for k in protected_before if protected_before[k] != protected_after.get(k)]
        raise RuntimeError(f"Protected files changed during MV-03 run: {changed}")

    manifest: Dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "sources": src_info,
        "controlled_setup": ctrl_inputs_info,
        "controlled_pipelines": {
            "front_ctrl": {
                "total_seconds": pipe_front.get("total_seconds"),
                "max_step_peak_rss_mb": pipe_front.get("max_step_peak_rss_mb"),
                "resumed_steps": pipe_front.get("resumed_steps"),
                "executed_steps": pipe_front.get("executed_steps"),
            },
            "apose_ctrl": {
                "total_seconds": pipe_apose.get("total_seconds"),
                "max_step_peak_rss_mb": pipe_apose.get("max_step_peak_rss_mb"),
                "resumed_steps": pipe_apose.get("resumed_steps"),
                "executed_steps": pipe_apose.get("executed_steps"),
            },
        },
        "metrics": metrics,
        "rotations": rotations_json,
        "outputs": {
            "crops_8zones_native_unlabeled": "visuals/crops_8zones_native_unlabeled.png",
            "crops_8zones_native_labeled": "visuals/crops_8zones_native_labeled.png",
            "crops_8zones_ctrl_unlabeled": "visuals/crops_8zones_ctrl_unlabeled.png",
            "crops_8zones_ctrl_labeled": "visuals/crops_8zones_ctrl_labeled.png",
            "stray_and_hem_leg_audit": "visuals/stray_and_hem_leg_audit.png",
            "rotation_native_compare": "visuals/rotation_native_compare.png",
            "rotation_ctrl_compare": "visuals/rotation_ctrl_compare.png",
            "verified_tables_md": "mv03_tables.md",
        },
        "protected_integrity": {
            "all_protected_files_unchanged": unchanged,
            "hashes_before": protected_before,
            "hashes_after": protected_after,
        },
    }

    _save_json_atomic(out_dir / "mv03_manifest.json", manifest)
    tables_md = generate_verified_markdown_tables(manifest)
    (out_dir / "mv03_tables.md").write_text(tables_md, encoding="utf-8")
    return manifest
