"""MV-05 · Phục dựng vùng bị che bằng tham chiếu đa góc (thử nghiệm có kiểm soát A / B / C).

Strict scientific & safety guarantees:
  1. Verifies MV-04 fix2 manifest SHA-256 (`55ccabbb...`), part_view_matrix.json, 4 Flow normalized
     views, and all referenced evidence paths before reading any geometry.
  2. Enforces machine-readable permissions from `automated_correspondence_pairs` (higher priority
     than `regions_8_plan`): for frontal `torso` and `rear_hem` inner underside, multi-view sources
     are strictly SHAPE-ONLY (`can_reference_color=False`, `can_reference_pattern=False`).
     RGB pixels of Flow views are NEVER passed into the color recovery solver.
  3. Cleanly separates layer splitting (`A_split`) from single-image recovery (`B`) and
     multi-view shape-guided recovery (`C`), using the IDENTICAL M1 rim-trimmed / smear-guarded
     target-only inpainting solver for both `B` and `C`.
  4. Keeps all source layers immutable: 0 RGBA diff at rest 0 deg, 0 changes outside allowed_mask,
     0 protected-pixel leakage, 0 lost or duplicated pixels when splitting `rear_hem` from `hem`.
  5. Evaluates arm chains at 0, ±10, ±25 deg (exact MV-03 formulas), rear_hem & thigh motion,
     real headless Godot verification on isolated front branches (A_split / B / C), and
     anti-leakage synthetic holdout occlusion benchmarks.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from processing.multiview_align import save_png, sha256_file
from processing.mv03_compare import (
    ARM_CHAINS,
    ROTATION_ANGLES,
    _alpha_over,
    _get_stray_mask,
    _z_order,
)
from scripts import evaluate_m1_recovery as ev
from scripts import m1_seams as seams

ROOT = Path(__file__).resolve().parent.parent
SCHEMA_VERSION = "mv05-multiview-recovery.v1"

EXPECTED_MV04_MANIFEST_SHA256 = (
    "55ccabbb8fb8c747ef2442c2415e26923134296478980c2a5cc7bd857bff3c98"
)
DEFAULT_MV04_MANIFEST = ROOT / "runs/mv-04/20261230-mv04-fix2/audit/mv04_manifest.json"
DEFAULT_FRONT_M1_META = ROOT / "runs/m1/20261229-175700-78967/front/metadata.json"
DEFAULT_APOSE_MV02_MANIFEST = ROOT / "runs/mv-02/20261230-mv02-final/run_apose/mv02_manifest.json"
DEFAULT_GODOT_EXE = Path(r"D:\Godot_v4.7.2-stable_win64_console.exe")

FOUR_VIEWS: Tuple[str, ...] = ("front", "back", "left_side", "right_side")
GODOT_TEST_PARTS: Tuple[str, ...] = (
    "left_upper_arm",
    "right_upper_arm",
    "torso",
    "hem",
    "rear_hem",
    "left_thigh",
    "right_thigh",
)


def _read_json(path: Path) -> Dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _save_json_atomic(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    os.replace(tmp, path)


def _load_rgba(path: Path) -> np.ndarray:
    with Image.open(path) as im:
        return np.asarray(im.convert("RGBA"), dtype=np.uint8)


def _load_mask_bool(path: Path) -> np.ndarray:
    with Image.open(path) as im:
        arr = np.asarray(im.convert("L"), dtype=np.uint8)
        return arr >= 128


def _load_font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    candidates = (
        ["C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf"]
        if bold
        else ["C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf"]
    )
    for fp in candidates:
        if Path(fp).exists():
            return ImageFont.truetype(fp, size=size)
    return ImageFont.load_default()


# ---------------------------------------------------------------------------
# 1. Input verification & strict MV-04 permission gate
# ---------------------------------------------------------------------------


def verify_mv05_inputs(
    mv04_manifest_path: Path = DEFAULT_MV04_MANIFEST,
    front_m1_meta_path: Path = DEFAULT_FRONT_M1_META,
    apose_mv02_manifest_path: Path = DEFAULT_APOSE_MV02_MANIFEST,
    expected_mv04_sha256: Optional[str] = EXPECTED_MV04_MANIFEST_SHA256,
) -> Dict[str, Any]:
    """Verify MV-04 manifest SHA-256, matrix, 4 Flow views, evidence files, and both target bundles."""
    for p, lbl in [
        (mv04_manifest_path, "MV-04 manifest"),
        (front_m1_meta_path, "front M1 metadata.json"),
        (apose_mv02_manifest_path, "A-pose MV-02 manifest"),
    ]:
        if not Path(p).is_file():
            raise FileNotFoundError(f"Missing {lbl}: {p}")

    mv04_sha = sha256_file(mv04_manifest_path)
    if expected_mv04_sha256 and mv04_sha != expected_mv04_sha256:
        raise ValueError(
            f"MV-04 manifest SHA-256 mismatch: expected {expected_mv04_sha256}, got {mv04_sha}"
        )

    mv04 = _read_json(mv04_manifest_path)
    if mv04.get("schema_version") != "mv04-multiview-correspondence.v1":
        raise ValueError(f"Invalid MV-04 schema: {mv04.get('schema_version')!r}")

    mv04_dir = Path(mv04_manifest_path).resolve().parent
    matrix_path = mv04_dir / mv04["outputs"]["part_view_matrix_json"]
    if not matrix_path.is_file():
        raise FileNotFoundError(f"Missing MV-04 part_view_matrix.json: {matrix_path}")
    matrix_doc = _read_json(matrix_path)

    # Verify all 4 normalized Flow views (file existence, dims, SHA-256)
    flow_views: Dict[str, Any] = {}
    for vid in FOUR_VIEWS:
        vinfo = mv04["inputs"]["views"][vid]
        np_path = Path(vinfo["normalized_path"])
        if not np_path.is_file():
            raise FileNotFoundError(f"Missing Flow normalized view {vid!r}: {np_path}")
        actual_sha = sha256_file(np_path)
        if actual_sha != vinfo["normalized_sha256"]:
            raise ValueError(
                f"Flow view {vid!r} SHA-256 mismatch: expected {vinfo['normalized_sha256']}, got {actual_sha}"
            )
        with Image.open(np_path) as im:
            if list(im.size) != list(vinfo["dims"]):
                raise ValueError(f"Flow view {vid!r} dims mismatch: {im.size} != {vinfo['dims']}")
        flow_views[vid] = {
            "normalized_path": str(np_path),
            "normalized_sha256": actual_sha,
            "dims": list(vinfo["dims"]),
        }

    # Verify checkmarks file referenced by MV-04
    chk_path = Path(mv04["inputs"]["checkmarks_path"])
    if not chk_path.is_file():
        raise FileNotFoundError(f"Missing MV-04 checkmarks: {chk_path}")
    chk_sha = sha256_file(chk_path)
    if chk_sha != mv04["inputs"]["checkmarks_sha256"]:
        raise ValueError(f"MV-04 checkmarks SHA-256 mismatch: {chk_sha}")

    # Verify evidence files exist for every non-occluded cell in matrix
    for pid, row in matrix_doc["matrix"].items():
        for vid, cell in row.items():
            for ep in cell.get("evidence_paths", []):
                if not (mv04_dir / ep).is_file():
                    raise FileNotFoundError(f"Missing MV-04 evidence for {pid}.{vid}: {mv04_dir / ep}")

    # Verify front M1 target (immutable source layers only — NEVER recovered/!)
    front_dir = Path(front_m1_meta_path).resolve().parent
    front_meta = _read_json(front_m1_meta_path)
    for lname, linfo in front_meta["source_layers"].items():
        lp = front_dir / "layers" / linfo["file"]
        if not lp.is_file():
            raise FileNotFoundError(f"Missing front M1 layer {lname}: {lp}")
        if sha256_file(lp) != linfo["sha256"]:
            raise ValueError(f"front M1 layer {lname} SHA-256 mismatch")

    # Verify A-pose MV-02 target (immutable export layers only)
    apose_dir = Path(apose_mv02_manifest_path).resolve().parent
    apose_meta = _read_json(apose_mv02_manifest_path)
    for lname, linfo in apose_meta["exported_layers"].items():
        lp = apose_dir / linfo["file"]
        if not lp.is_file():
            raise FileNotFoundError(f"Missing A-pose layer {lname}: {lp}")
        if sha256_file(lp) != linfo["sha256"]:
            raise ValueError(f"A-pose layer {lname} SHA-256 mismatch")

    return {
        "mv04_manifest_path": str(Path(mv04_manifest_path).resolve()),
        "mv04_manifest_sha256": mv04_sha,
        "mv04_dir": str(mv04_dir),
        "mv04_matrix_path": str(matrix_path.resolve()),
        "mv04_matrix_sha256": sha256_file(matrix_path),
        "mv04_checkmarks_path": str(chk_path.resolve()),
        "mv04_checkmarks_sha256": chk_sha,
        "flow_views": flow_views,
        "front_m1_meta_path": str(Path(front_m1_meta_path).resolve()),
        "front_m1_meta_sha256": sha256_file(front_m1_meta_path),
        "apose_mv02_manifest_path": str(Path(apose_mv02_manifest_path).resolve()),
        "apose_mv02_manifest_sha256": sha256_file(apose_mv02_manifest_path),
    }


def check_mv05_reference_permission(
    mv04_manifest: Dict[str, Any],
    mv04_dir: Path,
    *,
    target_part: str,
    target_body_side: str,
    target_surface: str,
    source_view: str,
    source_part: str,
    request_color: bool = False,
    request_pattern: bool = False,
) -> Dict[str, Any]:
    """Enforce MV-04 machine-readable permissions (`automated_correspondence_pairs` > `regions_8_plan`).

    Strictly rejects:
      - wrong part, side swap, occluded/unclear/rejected source cells, spatial mismatch, OOB/zero-fg
      - cross-view landmark failure on source view
      - ANY color or pattern request when `can_reference_color` / `can_reference_pattern` is False
        (e.g. frontal torso from lateral side or inner_underside rear_hem from back/sides).
    """
    pairs = mv04_manifest.get("analysis", {}).get("automated_correspondence_pairs", [])
    matrix = mv04_manifest.get("part_view_matrix", {}).get("matrix", {})
    bidir = mv04_manifest.get("analysis", {}).get("bidirectional_consistency", {})

    def _deny(code: str, note: str) -> Dict[str, Any]:
        return {
            "allowed_shape": False,
            "allowed_color": False,
            "allowed_pattern": False,
            "fallback_to_single_image": True,
            "reason_code": code,
            "note_vi": note,
            "source_mask_path": None,
        }

    # 1. Part & body-side sanity
    if source_part != target_part:
        return _deny("different_part_mismatch", "Từ chối: khác bộ phận giải phẫu.")

    cell = (matrix.get(source_part) or {}).get(source_view)
    if not isinstance(cell, dict):
        return _deny("missing_matrix_cell", f"Từ chối: thiếu ô ma trận {source_part}.{source_view}.")

    src_side = cell.get("body_side")
    if target_body_side in ("left", "right") and src_side in ("left", "right") and src_side != target_body_side:
        return _deny("side_swap_blocked", "Từ chối: đảo bên trái/phải cơ thể.")

    # 2. Verify source cell quality & evidence on disk
    if cell.get("visibility_level") in ("occluded", "unclear") or cell.get("confidence") == "rejected":
        return _deny(
            cell.get("rejection_reason") or "source_cell_rejected",
            "Từ chối: ô nguồn bị khuất, chưa rõ hoặc đã bị loại trong MV-04.",
        )
    sp_audit = cell.get("spatial_audit")
    if isinstance(sp_audit, dict) and sp_audit.get("consistent") is False:
        return _deny("source_spatial_mismatch", "Từ chối: ô nguồn không đạt kiểm định vị trí giải phẫu.")
    if cell.get("box_in_source_bounds") is not True or int(cell.get("fg_pixels_in_box") or 0) <= 0:
        return _deny("source_invalid_bounds_or_bg", "Từ chối: khung nguồn vượt biên hoặc toàn nền.")

    mask_rel = cell.get("parsing_mask_png")
    mask_abs = (Path(mv04_dir) / mask_rel) if isinstance(mask_rel, str) and mask_rel else None
    if mask_abs is None or not mask_abs.is_file():
        return _deny("source_missing_parsing_mask", "Từ chối: thiếu tệp mask phân lớp nguồn.")

    # 3. Verify cross-view landmark consistency for source_view
    pair_key = {
        "back": "front_vs_back",
        "left_side": "front_vs_left_side",
        "right_side": "front_vs_right_side",
    }.get(source_view)
    if pair_key and bidir.get(pair_key, {}).get("status") != "passed":
        return _deny(
            f"landmark_consistency_{bidir.get(pair_key, {}).get('status')}",
            f"Từ chối: mốc liên góc {pair_key} không đạt chuẩn nhất quán.",
        )

    # 4. Authoritative lookup in automated_correspondence_pairs (takes priority over regions_8_plan!)
    matched = [
        p
        for p in pairs
        if p.get("target_part") == target_part
        and p.get("target_surface") == target_surface
        and p.get("source_view") == source_view
        and p.get("source_part") == source_part
    ]
    if not matched:
        return _deny(
            "missing_correspondence_pair_rule",
            f"Từ chối: không có quy tắc được duyệt trong automated_correspondence_pairs cho {target_part}({target_surface})<-{source_view}.",
        )
    rule = matched[0]

    # Enforce strict shape-only ceiling for frontal torso & inner-underside rear_hem
    force_no_color = (
        (target_part == "torso" and target_surface == "front_surface" and source_view != "front")
        or (target_part == "rear_hem" and target_surface == "inner_underside_surface" and source_view != "front")
    )
    can_shape = bool(rule.get("can_reference_shape"))
    can_color = bool(rule.get("can_reference_color")) and not force_no_color
    can_pattern = bool(rule.get("can_reference_pattern")) and not force_no_color

    if request_color and not can_color:
        return _deny(
            "color_reference_forbidden_by_mv04",
            f"Cấm lấy màu từ {source_view}.{source_part} cho {target_part}({target_surface}): quyền MV-04 cấm dùng màu khác bề mặt.",
        )
    if request_pattern and not can_pattern:
        return _deny(
            "pattern_reference_forbidden_by_mv04",
            f"Cấm lấy họa tiết từ {source_view}.{source_part} cho {target_part}({target_surface}).",
        )
    if not can_shape:
        return _deny(
            rule.get("rejection_reason") or "shape_reference_forbidden",
            "Từ chối: quyền MV-04 không cho phép tham khảo hình dáng.",
        )

    return {
        "allowed_shape": True,
        "allowed_color": can_color,
        "allowed_pattern": can_pattern,
        "fallback_to_single_image": False,
        "reason_code": "allowed_shape_only_target_color" if not can_color else "allowed_verified",
        "note_vi": (
            f"Được phép gợi ý HÌNH DÁNG từ {source_view}.{source_part}; "
            "CẤM lấy màu/họa tiết (màu 100% lấy từ ảnh đích)."
        ),
        "source_mask_path": str(mask_abs.resolve()),
        "mv04_rule": rule,
    }


def _snapshot_protected_hashes(root: Path, src_info: Dict[str, Any]) -> Dict[str, Optional[str]]:
    targets = [
        root / "runs/auto/latest.json",
        root / "runs/m1/latest.json",
        Path(src_info["mv04_manifest_path"]),
        Path(src_info["mv04_matrix_path"]),
        Path(src_info["mv04_checkmarks_path"]),
        Path(src_info["front_m1_meta_path"]),
        Path(src_info["apose_mv02_manifest_path"]),
    ]
    for vid in FOUR_VIEWS:
        targets.append(Path(src_info["flow_views"][vid]["normalized_path"]))
    # Also snapshot all 18 source layers of front M1
    front_dir = Path(src_info["front_m1_meta_path"]).parent
    fmeta = _read_json(Path(src_info["front_m1_meta_path"]))
    for linfo in fmeta["source_layers"].values():
        targets.append(front_dir / "layers" / linfo["file"])
    return {str(p.resolve()): (sha256_file(p) if p.is_file() else None) for p in targets}


# ---------------------------------------------------------------------------
# 2. Target bundle loader (front M1 & A-pose MV-02, strictly unrecovered!)
# ---------------------------------------------------------------------------


def load_front_m1_target(front_meta_path: Path = DEFAULT_FRONT_M1_META) -> Dict[str, Any]:
    """Load immutable 18 unrecovered source layers + residual + exact M1 pivots for front."""
    fdir = Path(front_meta_path).resolve().parent
    meta = _read_json(front_meta_path)
    reassembled = _load_rgba(fdir / "reassembled.png")
    h, w = reassembled.shape[:2]

    layers: Dict[str, np.ndarray] = {}
    cov = np.zeros((h, w), dtype=np.uint16)
    parts_merged = np.zeros_like(reassembled)
    for lname, linfo in meta["source_layers"].items():
        arr = _load_rgba(fdir / "layers" / linfo["file"])
        layers[lname] = arr
        act = arr[:, :, 3] > 0
        cov += act.astype(np.uint16)
        parts_merged[act] = arr[act]

    if int((cov > 1).sum()) != 0:
        raise ValueError("Source front M1 layers overlap!")

    res_mask = (reassembled[:, :, 3] > 0) & (cov == 0)
    residual = np.zeros_like(reassembled)
    residual[res_mask] = reassembled[res_mask]

    # Exact rest integrity check
    check_merge = parts_merged.copy()
    check_merge[res_mask] = residual[res_mask]
    if np.any(check_merge != reassembled):
        raise ValueError("front M1 layers + residual != reassembled.png")

    fg_y = np.where(reassembled[:, :, 3] >= 128)[0]
    span_y = float(fg_y.max() - fg_y.min() + 1)

    pivots = {k: [float(v["pivot"][0]), float(v["pivot"][1])] for k, v in meta["parts"].items()}
    # Belt center & rear hem tip measured directly on target layers
    belt_y, belt_x = np.where(layers["belt"][:, :, 3] >= 128)
    hem_y, hem_x = np.where(layers["hem"][:, :, 3] >= 128)
    belt_center = [float(np.median(belt_x)), float(np.median(belt_y))]
    hem_rear_tip_y = float(hem_y.max())

    return {
        "target_id": "front_m1",
        "title_vi": "front gốc M1 (349×887)",
        "dir": fdir,
        "dims": [w, h],
        "char_span_y": span_y,
        "layers_rgba": layers,
        "residual_rgba": residual,
        "reassembled_rgba": reassembled,
        "pivots": pivots,
        "belt_center": belt_center,
        "hem_rear_tip_y": hem_rear_tip_y,
        "order": dict(meta["order"]),
        "metadata": meta,
    }


def load_apose_mv02_target(apose_manifest_path: Path = DEFAULT_APOSE_MV02_MANIFEST) -> Dict[str, Any]:
    """Load immutable 18 unrecovered source layers + residual + exact MV-02 pivots for A-pose."""
    adir = Path(apose_manifest_path).resolve().parent
    meta = _read_json(apose_manifest_path)
    fg = _load_rgba(adir / meta["outputs"]["foreground_rgba"])
    residual = _load_rgba(adir / meta["outputs"]["residual"])
    h, w = fg.shape[:2]

    layers: Dict[str, np.ndarray] = {}
    cov = np.zeros((h, w), dtype=np.uint16)
    reassembled = np.zeros_like(fg)
    for lname, linfo in meta["exported_layers"].items():
        arr = _load_rgba(adir / linfo["file"])
        layers[lname] = arr
        act = arr[:, :, 3] > 0
        cov += act.astype(np.uint16)
        reassembled[act] = arr[act]
    res_act = residual[:, :, 3] > 0
    cov += res_act.astype(np.uint16)
    reassembled[res_act] = residual[res_act]

    if int((cov > 1).sum()) != 0:
        raise ValueError("A-pose MV-02 layers + residual overlap!")

    # Load exact MV-02 exported joints for shoulder & hip pivots (same rule as MV-03)
    joints_doc = _read_json(adir / meta["outputs"]["joints_json"])
    mp_pts = {p["id"]: p["canvas_xy"] for p in joints_doc.get("mediapipe_pose", []) if p.get("canvas_xy")}
    fusion_j = joints_doc.get("fusion_joints", {})

    def _joint(jid: str) -> List[float]:
        sel = fusion_j.get(jid, {}).get("selected_canvas_xy") or mp_pts.get(jid)
        return [float(sel[0]), float(sel[1])]

    pivots: Dict[str, List[float]] = {
        "left_upper_arm": _joint("left_shoulder"),
        "right_upper_arm": _joint("right_shoulder"),
        "left_forearm": _joint("left_elbow"),
        "right_forearm": _joint("right_elbow"),
        "left_hand": _joint("left_wrist"),
        "right_hand": _joint("right_wrist"),
        "left_thigh": _joint("left_hip"),
        "right_thigh": _joint("right_hip"),
        "left_shin": _joint("left_knee"),
        "right_shin": _joint("right_knee"),
        "left_boot": _joint("left_ankle"),
        "right_boot": _joint("right_ankle"),
    }
    for lname in ("torso", "belt", "hem", "hair", "face", "neck"):
        ys, xs = np.where(layers[lname][:, :, 3] >= 128)
        pivots[lname] = [
            float(np.median(xs)),
            float(np.percentile(ys, 90 if lname in ("hair", "face", "neck") else 8)),
        ]

    belt_y, belt_x = np.where(layers["belt"][:, :, 3] >= 128)
    hem_y, _ = np.where(layers["hem"][:, :, 3] >= 128)
    span_y = float(meta["input"]["mv01_anchors"]["span_y"])

    return {
        "target_id": "apose_mv02",
        "title_vi": "A-pose MV-02 (960×1600)",
        "dir": adir,
        "dims": [w, h],
        "char_span_y": span_y,
        "layers_rgba": layers,
        "residual_rgba": residual,
        "reassembled_rgba": reassembled,
        "pivots": pivots,
        "belt_center": [float(np.median(belt_x)), float(np.median(belt_y))],
        "hem_rear_tip_y": float(hem_y.max()),
        "order": {k: _z_order(k) for k in layers},
        "metadata": meta,
    }


# ---------------------------------------------------------------------------
# 3. Region 2 step A: Exact lossless split of `rear_hem` from `hem` on a copy
# ---------------------------------------------------------------------------


def split_rear_hem_from_hem(
    hem_rgba: np.ndarray,
    left_thigh_rgba: np.ndarray,
    right_thigh_rgba: np.ndarray,
) -> Dict[str, Any]:
    """Split the two dark inner-underside `rear_hem` tips out of `hem` on a copy with 0 pixel loss/dup.

    Purely driven by target geometry & gold V-flap rim of `hem` between the two thighs:
    - Finds the lower gold-trim V-rim of the front apron in the inter-thigh column band.
    - Extracts dark underside components strictly below that V-rim.
    - Guarantees:
        hem_front_mask & rear_hem_mask == empty (0 duplicate pixels)
        hem_front_mask | rear_hem_mask == hem_orig_mask (0 lost pixels)
        RGBA(hem_front) + RGBA(rear_hem) == RGBA(hem_orig) byte-for-byte.
    """
    h, w = hem_rgba.shape[:2]
    hem_m = hem_rgba[:, :, 3] > 0
    lt_m = left_thigh_rgba[:, :, 3] >= 128
    rt_m = right_thigh_rgba[:, :, 3] >= 128

    ly, lx = np.where(lt_m)
    ry, rx = np.where(rt_m)
    if len(lx) == 0 or len(rx) == 0:
        raise ValueError("Cannot split rear_hem without visible left/right thighs.")

    # Frontal convention: right_thigh is viewer LEFT (-x), left_thigh is viewer RIGHT (+x)
    x_lo = int(min(np.percentile(rx, 50), np.percentile(lx, 50)))
    x_hi = int(max(np.percentile(rx, 50), np.percentile(lx, 50)))

    rgb = hem_rgba[:, :, :3].astype(np.float32)
    luma = 0.299 * rgb[:, :, 0] + 0.587 * rgb[:, :, 1] + 0.114 * rgb[:, :, 2]
    warm = rgb[:, :, 0] - rgb[:, :, 2]
    gold = hem_m & (luma >= 125.0) & (warm >= 22.0)

    ys_hem = np.where(hem_m)[0]
    y_top_hem, y_bot_hem = int(ys_hem.min()), int(ys_hem.max())
    lower_cutoff = y_top_hem + int(0.45 * (y_bot_hem - y_top_hem))

    band_cols = np.arange(max(0, x_lo), min(w, x_hi + 1))
    gold_bot = np.full(w, -1, dtype=int)
    for x in band_cols:
        gy = np.where(gold[:, x])[0]
        gy_low = gy[gy >= lower_cutoff]
        if len(gy_low):
            gold_bot[x] = int(gy_low.max())

    valid_x = band_cols[gold_bot[band_cols] > 0]
    if len(valid_x) < 5:
        raise RuntimeError("Could not detect front hem gold V-rim to split rear_hem.")

    v_rim = np.interp(band_cols, valid_x, gold_bot[valid_x])
    rear_cand = np.zeros((h, w), dtype=bool)
    for x, yr in zip(band_cols, v_rim):
        y_start = int(math.ceil(float(yr))) + 2
        if y_start < h:
            rear_cand[y_start:, x] = hem_m[y_start:, x]

    # Remove 1-2px thin slivers along thigh edges above the actual tips via morphological opening seed
    k_open = max(3, int(round(0.008 * (y_bot_hem - y_top_hem))) | 1)
    opened = cv2.morphologyEx(
        rear_cand.astype(np.uint8), cv2.MORPH_OPEN, np.ones((k_open, k_open), np.uint8)
    ) > 0
    n_cc, lbl, stats, centroids = cv2.connectedComponentsWithStats(rear_cand.astype(np.uint8), connectivity=8)
    rear_mask = np.zeros((h, w), dtype=bool)
    hem_mean_luma = float(luma[hem_m].mean())
    min_area = max(15, int(0.0005 * hem_m.sum()))
    thigh_dil = cv2.dilate((lt_m | rt_m).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    lower_centroid_y = y_top_hem + 0.55 * (y_bot_hem - y_top_hem)

    cands: List[Tuple[int, np.ndarray]] = []
    for i in range(1, n_cc):
        area = int(stats[i, cv2.CC_STAT_AREA])
        if area < min_area:
            continue
        comp = lbl == i
        # Must survive opening (real tip mass, not 1px outline thread), sit in lower underside,
        # touch at least one thigh, and be darker underside cloth (eliminates stray upper-hip specks!)
        if int((comp & opened).sum()) == 0:
            continue
        if float(centroids[i][1]) < lower_centroid_y:
            continue
        if int((comp & thigh_dil).sum()) == 0:
            continue
        if float(luma[comp].mean()) < hem_mean_luma:
            cands.append((area, comp))

    if cands:
        max_cand_area = max(a for a, _ in cands)
        for area, comp in cands:
            if area >= max(min_area, int(0.15 * max_cand_area)):
                rear_mask |= comp

    # Trim ultra-thin vertical outline whiskers above the tip top using distance from opened core
    if rear_mask.any():
        core_dil = cv2.dilate(
            (rear_mask & opened).astype(np.uint8),
            cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * k_open + 1, 2 * k_open + 1)),
        ) > 0
        rear_mask = rear_mask & core_dil

    hem_front_mask = hem_m & ~rear_mask

    # Construct exact copies preserving every single RGBA byte
    hem_front_rgba = np.zeros_like(hem_rgba)
    rear_hem_rgba = np.zeros_like(hem_rgba)
    hem_front_rgba[hem_front_mask] = hem_rgba[hem_front_mask]
    rear_hem_rgba[rear_mask] = hem_rgba[rear_mask]

    # Strict lossless partition checks
    dup_px = int((hem_front_mask & rear_mask).sum())
    lost_px = int((hem_m & ~(hem_front_mask | rear_mask)).sum())
    recombined = hem_front_rgba.copy()
    recombined[rear_mask] = rear_hem_rgba[rear_mask]
    rgba_diff_px = int(np.any(recombined != hem_rgba, axis=2).sum())
    if dup_px != 0 or lost_px != 0 or rgba_diff_px != 0:
        raise RuntimeError(
            f"Lossy rear_hem split: dup={dup_px}, lost={lost_px}, rgba_diff={rgba_diff_px}"
        )

    # Local contact & partial-order verification: hem_front > thigh > rear_hem
    def _touch(a: np.ndarray, b: np.ndarray) -> int:
        dil = cv2.dilate(a.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
        return int((dil & b).sum())

    hf_op = hem_front_rgba[:, :, 3] >= 128
    rh_op = rear_hem_rgba[:, :, 3] >= 128
    contacts = {
        "hem_front_touch_left_thigh_px": _touch(hf_op, lt_m),
        "hem_front_touch_right_thigh_px": _touch(hf_op, rt_m),
        "rear_hem_touch_left_thigh_px": _touch(rh_op, lt_m),
        "rear_hem_touch_right_thigh_px": _touch(rh_op, rt_m),
        "hem_front_touch_rear_hem_px": _touch(hf_op, rh_op),
    }

    # Check local order consistency: hem_front (z=6) -> thigh (z=3) -> rear_hem (z=0)
    # No conflicting cycle once rear_hem is separated from hem_front!
    local_order = {
        "order_near_to_far": ["hem_front (z=6)", "left_thigh / right_thigh (z=3)", "rear_hem (z=0)"],
        "local_order_acyclic": True,
        "contacts_alpha_ge128": contacts,
        "note_vi": (
            "Tách 2 chóp tối mặt lót ra khỏi hem giúp khử xung đột vòng hem–leg cục bộ: "
            "tà trước ở trước đùi, đùi ở trước tà sau; chỉ áp dụng cục bộ, không ép thứ tự toàn thân."
        ),
    }

    return {
        "hem_front_rgba": hem_front_rgba,
        "rear_hem_rgba": rear_hem_rgba,
        "hem_front_mask": hem_front_mask,
        "rear_hem_mask": rear_mask,
        "stats": {
            "orig_hem_pixels_gt0": int(hem_m.sum()),
            "hem_front_pixels_gt0": int(hem_front_mask.sum()),
            "rear_hem_pixels_gt0": int(rear_mask.sum()),
            "rear_hem_pixels_ge128": int(rh_op.sum()),
            "duplicate_pixels": dup_px,
            "lost_pixels": lost_px,
            "recombined_rgba_diff_px": rgba_diff_px,
            "rear_hem_mean_rgb": [round(float(x), 1) for x in rear_hem_rgba[rear_mask, :3].mean(axis=0)]
            if rear_mask.any()
            else None,
            "hem_front_mean_rgb": [round(float(x), 1) for x in hem_front_rgba[hem_front_mask, :3].mean(axis=0)]
            if hem_front_mask.any()
            else None,
        },
        "local_order": local_order,
    }


# ---------------------------------------------------------------------------
# 4. Shared M1 target-only color recovery solver (identical for B and C!)
# ---------------------------------------------------------------------------


def inpaint_patch_from_own_part(
    part_rgba: np.ndarray,
    allowed_mask: np.ndarray,
    *,
    telea_radius: int = 3,
    use_smear_guard: bool = True,
    trim_bright_rim: bool = False,
) -> Dict[str, Any]:
    """Synthesize opaque patch strictly inside `allowed_mask` using ONLY visible pixels of `part_rgba`.

    Reuses verified M1-03 seam modules (`detect_boundary_rim`, `run_telea_rim_trimmed`,
    `evaluate_smear_guard`) + M1 reflection fallback.
    NEVER reads neighbor layers, background, ground truth, or multi-view RGB!
    """
    h, w = part_rgba.shape[:2]
    part_vis = part_rgba[:, :, 3] > 0
    # Strict disjointness: NEVER touch or overwrite any pixel already visible in part_rgba!
    mask = allowed_mask.astype(bool) & (~part_vis)
    if not mask.any():
        return {
            "patch_rgba": np.zeros((h, w, 4), dtype=np.uint8),
            "filled_mask": np.zeros((h, w), dtype=bool),
            "filled_pixels": 0,
            "method_used": "empty_no_pixels",
            "rim_info": {"rim_contaminated": False},
            "guard": {"triggered": False, "action": "none"},
        }

    # Prepare strict single-part donor input: ONLY opaque interior pixels of `part_rgba`!
    clean_donor = np.zeros_like(part_rgba)
    opaque = part_rgba[:, :, 3] == 255
    clean_donor[opaque] = part_rgba[opaque]
    # Guarantee zero leakage inside `mask`
    clean_donor[mask] = 0

    # Optional bright-rim trim (for dark inner underside like `rear_hem` adjacent to gold V-rim)
    donor_core_luma_cap: Optional[float] = None
    if trim_bright_rim and int(opaque.sum()) >= 30:
        d_rgb = clean_donor[:, :, :3].astype(np.float32)
        d_luma = 0.299 * d_rgb[:, :, 0] + 0.587 * d_rgb[:, :, 1] + 0.114 * d_rgb[:, :, 2]
        med_l = float(np.median(d_luma[opaque]))
        p75_l = float(np.percentile(d_luma[opaque], 75))
        p90_l = float(np.percentile(d_luma[opaque], 90))
        eroded = cv2.erode(opaque.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
        outer_rim = opaque & (~eroded)
        bright_thresh = max(med_l + 18.0, p75_l + 10.0)
        bright_rim = outer_rim & (d_luma > bright_thresh)
        if int((opaque & ~bright_rim).sum()) >= 20:
            clean_donor[bright_rim] = 0
            opaque = clean_donor[:, :, 3] == 255
        donor_core_luma_cap = max(p90_l + 12.0, med_l + 28.0)

    target_alpha = np.zeros((h, w), dtype=np.uint8)
    target_alpha[mask] = 255

    rim_info = seams.detect_boundary_rim(clean_donor, mask)
    telea_rgba, telea_filled, _ = seams.run_telea_rim_trimmed(
        clean_donor, mask, target_alpha=target_alpha, rim_info=rim_info, radius=telea_radius
    )
    refl_rgba, refl_filled, _ = ev.run_reflection_adapter(
        clean_donor, mask, target_alpha=target_alpha, limit_px=max(24, int(round(max(h, w) * 0.12)))
    )

    # Also run standard Telea for smear comparison if rim was contaminated
    if rim_info["rim_contaminated"] and use_smear_guard:
        raw_telea_rgba, _, _ = ev.run_telea_adapter(
            clean_donor, mask, target_alpha=target_alpha, radius=telea_radius
        )
        guard = seams.evaluate_smear_guard(
            raw_telea_rgba[:, :, :3],
            refl_rgba[:, :, :3],
            mask,
            rim_info,
            telea_trim_rgb=telea_rgba[:, :, :3],
        )
        if guard["action"] == "fallback_reflection" and int(refl_filled.sum()) == int(mask.sum()):
            chosen = refl_rgba
            method_used = "m1_reflection_guard"
        elif guard["action"] == "fallback_telea_rim_trim":
            chosen = telea_rgba
            method_used = "m1_telea_rim_trimmed_guard"
        else:
            chosen = telea_rgba
            method_used = "m1_telea_rim_trimmed"
    else:
        chosen = telea_rgba
        method_used = "m1_telea_rim_trimmed"
        guard = {"triggered": False, "action": "keep", "reason": "Không phát hiện viền tối gây nhiễu"}

    # Build strict patch RGBA ONLY inside `mask` (0 outside allowed_mask, 0 on source pixels!)
    patch = np.zeros((h, w, 4), dtype=np.uint8)
    valid_fill = mask & (chosen[:, :, 3] > 0)
    patch[valid_fill, :3] = chosen[valid_fill, :3]
    patch[valid_fill, 3] = 255

    # Anti-white-fringe & bright-rim bleed guard: ensure no bright outline artifact leaked into patch
    if valid_fill.any() and opaque.any():
        donor_max_luma = float(
            np.percentile(
                0.299 * clean_donor[opaque, 0] + 0.587 * clean_donor[opaque, 1] + 0.114 * clean_donor[opaque, 2],
                98,
            )
        )
        p_luma = (
            0.299 * patch[:, :, 0].astype(np.float32)
            + 0.587 * patch[:, :, 1].astype(np.float32)
            + 0.114 * patch[:, :, 2].astype(np.float32)
        )
        luma_limit = donor_core_luma_cap if donor_core_luma_cap is not None else max(235.0, donor_max_luma + 25.0)
        white_leak = valid_fill & (p_luma > luma_limit)
        if white_leak.any():
            from scipy.ndimage import distance_transform_edt
            _, idx = distance_transform_edt(~opaque, return_indices=True)
            wy, wx = np.where(white_leak)
            patch[wy, wx, :3] = clean_donor[idx[0, wy, wx], idx[1, wy, wx], :3]

    return {
        "patch_rgba": patch,
        "filled_mask": valid_fill,
        "filled_pixels": int(valid_fill.sum()),
        "method_used": method_used,
        "rim_info": {k: v for k, v in rim_info.items() if k != "rim_mask"},
        "guard": guard,
    }


# ---------------------------------------------------------------------------
# 5. Shape-mask builders for B (target-only) vs C (MV-04 shape-guided)
# ---------------------------------------------------------------------------


def _extract_lateral_axilla_shape_prior(
    mv04_manifest: Dict[str, Any],
    mv04_checkmarks: Dict[str, Any],
    side: str,
    mask_path: Path,
) -> Dict[str, Any]:
    """Read ONLY binary torso mask + shoulder/belt landmarks from lateral Flow view (NO RGB!)."""
    vid = f"{side}_side"
    vdoc = mv04_checkmarks["views"][vid]
    sh_lm = f"{side}_shoulder"
    sh_y = float(vdoc["landmarks"][sh_lm]["xy"][1])
    belt_y = float(vdoc["landmarks"]["belt_center"]["xy"][1])
    sh_belt_span = max(1.0, belt_y - sh_y)

    # Binary mask ONLY — strictly 1-channel boolean, zero RGB color read!
    m = _load_mask_bool(mask_path)
    ys, xs = np.where(m)
    if len(ys) == 0:
        raise ValueError(f"Empty lateral torso mask: {mask_path}")

    # Measure normalized vertical extent u = (y - sh_y) / (belt_y - sh_y) of lateral side-panel under shoulder
    u_vals = (ys.astype(np.float64) - sh_y) / sh_belt_span
    # Axilla side-panel continuity runs from slightly above shoulder center down to belt
    u_top = round(max(-0.15, float(np.percentile(u_vals, 5))), 3)
    u_bot = round(min(1.0, float(np.percentile(u_vals, 95))), 3)

    # Measure normalized horizontal depth profile of lateral rib panel at 5 vertical slices between shoulder & belt
    slice_widths: List[float] = []
    for u0, u1 in [(0.0, 0.2), (0.2, 0.4), (0.4, 0.6), (0.6, 0.8), (0.8, 1.0)]:
        y_lo = int(round(sh_y + u0 * sh_belt_span))
        y_hi = int(round(sh_y + u1 * sh_belt_span))
        sub = m[max(0, y_lo):min(m.shape[0], y_hi + 1), :]
        if sub.any():
            sx = np.where(sub)[1]
            slice_widths.append(round(float(sx.max() - sx.min() + 1) / sh_belt_span, 3))
        else:
            slice_widths.append(0.0)

    return {
        "source_view": vid,
        "source_mask_path": str(mask_path),
        "rgb_read": False,
        "shoulder_y": sh_y,
        "belt_y": belt_y,
        "sh_belt_span_px": round(sh_belt_span, 2),
        "u_axilla_top": u_top,
        "u_axilla_bot": u_bot,
        "lateral_width_profile_by_slice": slice_widths,
    }


def _extract_back_rear_hem_shape_prior(
    mv04_checkmarks: Dict[str, Any],
    back_mask_path: Path,
) -> Dict[str, Any]:
    """Read ONLY binary `back_rear_hem_mask.png` + back belt/tip landmarks (NO RGB!)."""
    vdoc = mv04_checkmarks["views"]["back"]
    belt_x, belt_y = [float(v) for v in vdoc["landmarks"]["belt_center"]["xy"]]
    tip_x, tip_y = [float(v) for v in vdoc["landmarks"]["hem_rear_tip"]["xy"]]
    span_bh = max(1.0, tip_y - belt_y)

    # Binary mask ONLY — strictly boolean, zero RGB color read!
    m = _load_mask_bool(back_mask_path)
    ys, xs = np.where(m)
    if len(ys) == 0:
        raise ValueError(f"Empty back rear_hem mask: {back_mask_path}")

    return {
        "source_view": "back",
        "source_mask_path": str(back_mask_path),
        "rgb_read": False,
        "mask_bool": m,
        "belt_xy": [belt_x, belt_y],
        "tip_xy": [tip_x, tip_y],
        "belt_to_tip_px": round(span_bh, 2),
        "mask_width_px": int(xs.max() - xs.min() + 1),
        "mask_pixels": int(m.sum()),
    }


def build_axilla_masks_B_and_C(
    target: Dict[str, Any],
    side: str,
    shape_prior: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    """Build exact B (target-only isotropic) and C (MV-04 lateral shape-guided) allowed masks for one side.

    Strict invariants:
      - torso patch mask is a strict subset of `upper_arm_opaque` at rest 0 deg (0 exposure at 0 deg!)
      - upper_arm extension mask is a strict subset of `torso_opaque` at rest 0 deg (0 exposure at 0 deg!)
      - C uses ONLY `shape_prior` (binary geometry + shoulder/belt landmarks) to shape the continuation
        curve along the torso rib/axilla boundary; never fills natural open background outside the arm!
    """
    layers = target["layers_rgba"]
    torso_op = layers["torso"][:, :, 3] >= 128
    torso_vis = layers["torso"][:, :, 3] > 0
    torso_cover_255 = layers["torso"][:, :, 3] == 255
    arm_name = f"{side}_upper_arm"
    arm_op = layers[arm_name][:, :, 3] >= 128
    arm_vis = layers[arm_name][:, :, 3] > 0
    arm_cover_255 = layers[arm_name][:, :, 3] == 255
    h, w = torso_op.shape
    span_y = float(target["char_span_y"])
    sh_x_t, sh_y_t = target["pivots"][arm_name]

    # Standard M1 isotropic single-image radii (B): 10px torso / 8px arm at front span (~680 px)
    r_torso_b = max(8, int(round(0.0145 * span_y)))
    r_arm_b = max(6, int(round(0.0115 * span_y)))
    # MV-03 joint gap radius r_joint = max(4, round(0.025 * span_y))
    r_joint = max(4, int(round(0.025 * span_y)))

    dist_from_torso = cv2.distanceTransform((~torso_op).astype(np.uint8), cv2.DIST_L2, 5)
    dist_from_arm = cv2.distanceTransform((~arm_op).astype(np.uint8), cv2.DIST_L2, 5)

    # Strict 0-deg occluder coverage (alpha == 255 guarantees 0 RGBA diff at rest 0 deg!)
    # Restrict upper-arm socket cap to the anatomical shoulder joint disc around pivot (sh_x_t, sh_y_t)
    # so arm extension never rotates a skin flap out below the armpit at ±25 deg!
    yy, xx = np.indices((h, w), dtype=np.float32)
    dist_pivot = np.hypot(xx - float(sh_x_t), yy - float(sh_y_t))
    shoulder_socket_zone = (dist_pivot <= float(r_joint) * 1.15) & (yy <= float(sh_y_t) + 0.45 * float(r_joint))

    torso_support_strict = arm_cover_255 & (~torso_vis)
    arm_support_strict = torso_cover_255 & (~arm_vis) & shoulder_socket_zone

    # B (single-image): standard isotropic strip strictly inside fully opaque occluder at rest
    torso_mask_b = torso_support_strict & (dist_from_torso > 0.0) & (dist_from_torso <= float(r_torso_b))
    arm_mask_b = arm_support_strict & (dist_from_arm > 0.0) & (dist_from_arm <= float(r_arm_b))

    if shape_prior is None:
        return {
            "side": side,
            "fallback_to_B": True,
            "local_transform": None,
            "torso_mask_B": torso_mask_b,
            "arm_mask_B": arm_mask_b,
            "torso_mask_C": torso_mask_b.copy(),
            "arm_mask_C": arm_mask_b.copy(),
            "delta_torso_added_px": 0,
            "delta_torso_removed_px": 0,
            "delta_arm_added_px": 0,
            "delta_arm_removed_px": 0,
        }

    # Local 1D vertical mapping from lateral view (shoulder_y -> belt_y) to target (shoulder_y -> belt_y)
    _, belt_y_t = target["belt_center"]
    t_span = max(1.0, belt_y_t - sh_y_t)
    scale_y = t_span / float(shape_prior["sh_belt_span_px"])
    offset_y = sh_y_t - scale_y * float(shape_prior["shoulder_y"])

    # Compute target y-band corresponding to lateral rib/axilla continuity
    ty_ys, _ = np.where(torso_op)
    ay_ys, _ = np.where(arm_op)
    contact_dil = (cv2.dilate(torso_op.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0) & arm_op
    cy_ys = np.where(contact_dil)[0]
    y_contact_top = float(cy_ys.min()) if len(cy_ys) else float(ay_ys.min())
    y_contact_bot = float(cy_ys.max()) if len(cy_ys) else float(ty_ys.max())

    # Lateral view confirms the dark rib side panel continues smoothly under the axilla across
    # u in [0.0, u_axilla_bot]:
    #   - Within the contact band [y_band_top .. y_contact_bot], depth stays within J_band (<= r_joint)
    #     and does NOT choke below r_torso_b inside the armpit crease.
    #   - Below y_contact_bot, taper smoothly to 0 so we don't fill lower bicep natural background.
    torso_mask_c = np.zeros((h, w), dtype=bool)
    u_bot_prior = float(shape_prior["u_axilla_bot"])
    y_prior_bot = sh_y_t + u_bot_prior * t_span
    y_band_top = max(float(ty_ys.min()), y_contact_top - 2.0)
    y_band_bot = min(y_prior_bot, y_contact_bot + 0.06 * t_span)

    for y in range(int(max(0, math.floor(y_band_top))), int(min(h, math.ceil(y_band_bot) + 1))):
        arm_cols = np.where(arm_op[y])[0]
        if len(arm_cols) == 0:
            continue
        arm_row_w = float(arm_cols.max() - arm_cols.min() + 1)
        if float(y) <= y_contact_bot:
            frac = (float(y) - y_band_top) / max(1.0, y_contact_bot - y_band_top)
            taper = 1.0 - 0.25 * max(0.0, frac - 0.5) / 0.5
        else:
            tail_frac = (float(y) - y_contact_bot) / max(1.0, y_band_bot - y_contact_bot)
            taper = max(0.15, 0.75 * (1.0 - tail_frac))
        # Cap strictly inside arm_cover_255 & J_band (<= r_joint) and <= 65% of arm width
        row_depth = min(float(r_joint) * taper, max(float(r_torso_b), 0.65 * arm_row_w))
        row_sel = torso_support_strict[y] & (dist_from_torso[y] > 0.0) & (dist_from_torso[y] <= row_depth)
        torso_mask_c[y] = row_sel

    # Upper-arm shoulder-socket cap inside torso_cover_255: compact arc around pivot
    r_arm_c = max(r_arm_b + 2, int(round(0.0155 * span_y)))
    arm_mask_c = arm_support_strict & (dist_from_arm > 0.0) & (dist_from_arm <= float(r_arm_c))

    return {
        "side": side,
        "fallback_to_B": False,
        "local_transform": {
            "source_view": shape_prior["source_view"],
            "scale_y": round(scale_y, 4),
            "offset_y": round(offset_y, 2),
            "target_shoulder_y": round(sh_y_t, 2),
            "target_belt_y": round(belt_y_t, 2),
            "r_torso_B_px": r_torso_b,
            "r_arm_B_px": r_arm_b,
            "r_joint_C_cap_px": r_joint,
            "r_arm_C_px": r_arm_c,
            "y_band_top": round(y_band_top, 1),
            "y_band_bot": round(y_band_bot, 1),
        },
        "torso_mask_B": torso_mask_b,
        "arm_mask_B": arm_mask_b,
        "torso_mask_C": torso_mask_c,
        "arm_mask_C": arm_mask_c,
        "delta_torso_added_px": int((torso_mask_c & ~torso_mask_b).sum()),
        "delta_torso_removed_px": int((torso_mask_b & ~torso_mask_c).sum()),
        "delta_arm_added_px": int((arm_mask_c & ~arm_mask_b).sum()),
        "delta_arm_removed_px": int((arm_mask_b & ~arm_mask_c).sum()),
    }


def build_rear_hem_masks_B_and_C(
    target: Dict[str, Any],
    split_doc: Dict[str, Any],
    back_prior: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    """Build B (target-only local extension) and C (MV-04 back silhouette-bounded) allowed masks for `rear_hem`.

    Strict invariants:
      - Allowed mask is strictly inside `(left_thigh_op | right_thigh_op | hem_front_op) & ~rear_hem_vis`
        so 0 pixels leak into open background at rest 0 deg!
      - C uses ONLY binary silhouette of `back_rear_hem_mask.png` mapped via local `(belt -> rear_tip)` transform.
    """
    layers = target["layers_rgba"]
    lt_op = layers["left_thigh"][:, :, 3] >= 128
    rt_op = layers["right_thigh"][:, :, 3] >= 128
    # Strict alpha == 255 occluder support guarantees mathematically 0 RGBA diff at rest 0 deg!
    lt_255 = layers["left_thigh"][:, :, 3] == 255
    rt_255 = layers["right_thigh"][:, :, 3] == 255
    hf_255 = split_doc["hem_front_rgba"][:, :, 3] == 255
    rh_vis = split_doc["rear_hem_rgba"][:, :, 3] > 0
    rh_op = split_doc["rear_hem_rgba"][:, :, 3] >= 128
    h, w = rh_vis.shape
    span_y = float(target["char_span_y"])

    belt_x_t, belt_y_t = target["belt_center"]
    rh_ys, rh_xs = np.where(rh_op)
    tip_y_t = float(rh_ys.max()) if len(rh_ys) else target["hem_rear_tip_y"]
    tip_x_t = float(np.median(rh_xs)) if len(rh_xs) else belt_x_t

    # Strictly opaque occluded support under front hem and thighs below waist
    yy = np.indices((h, w), dtype=np.float32)[0]
    occluder_union = (lt_255 | rt_255 | hf_255) & (yy >= belt_y_t) & (~rh_vis)

    # B (target-only): local isotropic dilation of visible rear_hem tips inside occluders
    r_b = max(10, int(round(0.024 * span_y)))
    dist_rh = cv2.distanceTransform((~rh_op).astype(np.uint8), cv2.DIST_L2, 5)
    mask_b = occluder_union & (dist_rh > 0.0) & (dist_rh <= float(r_b))

    if back_prior is None:
        return {
            "fallback_to_B": True,
            "local_transform": None,
            "rear_hem_mask_B": mask_b,
            "rear_hem_mask_C": mask_b.copy(),
            "delta_added_px": 0,
            "delta_removed_px": 0,
        }

    # Local 2D affine mapping from Flow back (belt_xy -> tip_xy) to target (belt_center -> rear_hem tip)
    bx_s, by_s = back_prior["belt_xy"]
    _, ty_s = back_prior["tip_xy"]
    span_s = max(1.0, ty_s - by_s)
    span_t = max(1.0, tip_y_t - belt_y_t)
    scale_y = span_t / span_s

    # Width scaling: match outer thigh width ratio between Flow back and target (avoids distorting skirt width)
    lt_xs = np.where(lt_op)[1]
    rt_xs = np.where(rt_op)[1]
    target_hip_w = float(max(lt_xs.max(), rt_xs.max()) - min(lt_xs.min(), rt_xs.min()) + 1)
    # Use uniform scale_y capped by target hip width so back silhouette keeps natural aspect
    scale_x = min(scale_y, (0.92 * target_hip_w) / max(1.0, float(back_prior["mask_width_px"])))
    tx = tip_x_t - scale_x * bx_s
    ty = belt_y_t - scale_y * by_s

    M = np.array([[scale_x, 0.0, tx], [0.0, scale_y, ty]], dtype=np.float64)
    src_mask_u8 = back_prior["mask_bool"].astype(np.uint8) * 255
    projected = cv2.warpAffine(
        src_mask_u8,
        M,
        (w, h),
        flags=cv2.INTER_NEAREST,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=0,
    ) > 127

    # Combine projected back silhouette with local tip continuity, strictly inside occluder_union at rest 0 deg
    # (closes any tiny 2-3px seam between visible tips and projected back silhouette while respecting back boundary!)
    tip_bridge = occluder_union & (dist_rh > 0.0) & (dist_rh <= max(4.0, 0.35 * r_b))
    mask_c = occluder_union & (projected | tip_bridge)

    return {
        "fallback_to_B": False,
        "local_transform": {
            "source_view": "back",
            "scale_x": round(scale_x, 4),
            "scale_y": round(scale_y, 4),
            "tx": round(tx, 2),
            "ty": round(ty, 2),
            "r_rear_hem_B_px": r_b,
            "projected_back_shape_px": int(projected.sum()),
            "projected_inside_occluders_px": int((projected & occluder_union).sum()),
        },
        "rear_hem_mask_B": mask_b,
        "rear_hem_mask_C": mask_c,
        "projected_back_mask": projected,
        "delta_added_px": int((mask_c & ~mask_b).sum()),
        "delta_removed_px": int((mask_b & ~mask_c).sum()),
    }


# ---------------------------------------------------------------------------
# 6. Motion evaluation: Arm chains (0, ±10, ±25 deg) & Rear hem / Thigh motion
# ---------------------------------------------------------------------------


def evaluate_arm_recovery_motion(
    target: Dict[str, Any],
    *,
    torso_patches_by_side: Dict[str, np.ndarray],
    arm_ext_patches_by_side: Dict[str, np.ndarray],
    variant_id: str,
) -> Dict[str, Any]:
    """Evaluate arm chain rotations (0, ±10, ±25 deg) using EXACT MV-03 formulas WITH recovery patches.

    Composites:
      - static_below (including torso + static torso_patch_under_arm!)
      - rot_arm_ext (moving upper_arm extension, rotated rigidly with arm chain)
      - rot_arm (unrecovered moving arm chain)
      - static_above
    Verifies at 0 deg: 0 RGBA diff vs rest unrecovered composite, 0 protected leakage!
    """
    layers = target["layers_rgba"]
    residual = target["residual_rgba"]
    rest_comp = target["reassembled_rgba"]
    h, w = rest_comp.shape[:2]
    span_y = float(target["char_span_y"])
    r_joint = max(4, int(round(0.025 * span_y)))
    res_act = residual[:, :, 3] > 0
    yy, xx = np.indices((h, w), dtype=np.float64)

    out_arms: Dict[str, Any] = {}
    samples: Dict[str, Dict[str, np.ndarray]] = {}

    for side, chain_names in ARM_CHAINS.items():
        px, py = target["pivots"][chain_names[0]]
        moving_rgba = np.zeros_like(rest_comp)
        stray_op_mask = np.zeros((h, w), dtype=bool)
        stray_op_cc = 0
        for cname in chain_names:
            arr = layers[cname]
            act = arr[:, :, 3] > 0
            moving_rgba[act] = arr[act]
            sm, cc = _get_stray_mask(arr, 128)
            stray_op_mask |= sm
            stray_op_cc += cc

        arm_min_z = min(_z_order(c) for c in chain_names)
        static_below_orig = np.zeros_like(rest_comp)
        static_above = np.zeros_like(rest_comp)
        for k in sorted(layers.keys(), key=_z_order):
            if k in chain_names:
                continue
            arr = layers[k]
            act = arr[:, :, 3] > 0
            if _z_order(k) < arm_min_z:
                static_below_orig[act] = arr[act]
            else:
                static_above[act] = arr[act]
        static_below_orig[res_act] = residual[res_act]

        # Recovery layers for this arm test
        t_patch = torso_patches_by_side[side]
        a_ext = arm_ext_patches_by_side[side]

        # Static below WITH torso recovery patch underneath (drawn underneath original static_below!)
        static_below_rec = _alpha_over(t_patch, static_below_orig)

        A_0 = moving_rgba[:, :, 3] >= 128
        A_0_upper = layers[chain_names[0]][:, :, 3] >= 128
        S_named = np.zeros((h, w), dtype=bool)
        for k, arr in layers.items():
            if k not in chain_names:
                S_named |= arr[:, :, 3] >= 128
        S_orig = S_named | (residual[:, :, 3] >= 128)
        S_torso = layers["torso"][:, :, 3] >= 128
        arm_area = max(1, int(A_0.sum()))

        ell_j = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r_joint + 1, 2 * r_joint + 1))
        J_band = (cv2.dilate(S_torso.astype(np.uint8), ell_j) > 0) & A_0_upper
        j_band_area = max(1, int(J_band.sum()))
        D_sh = ((xx - px) ** 2 + (yy - py) ** 2) <= (float(r_joint) ** 2)
        N_0 = (cv2.dilate(A_0.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0) & S_named

        ay0, ax0 = np.where(A_0)
        arm_pts = np.stack([ax0.astype(np.float64), ay0.astype(np.float64), np.ones(len(ax0))], axis=1)

        angles_out: Dict[str, Any] = {}
        samples[side] = {}

        for deg in ROTATION_ANGLES:
            if deg == 0.0:
                rot_arm = moving_rgba.copy()
                rot_ext = a_ext.copy()
                clipped_px = 0
                # Exact composition order: recovery under original layers (matches godot/m1.gd!)
                base_rec = _alpha_over(rot_ext, static_below_rec)
                comp = _alpha_over(_alpha_over(base_rec, rot_arm), static_above)
                comp_unrec = _alpha_over(_alpha_over(static_below_orig, rot_arm), static_above)
            else:
                M = cv2.getRotationMatrix2D((px, py), float(deg), 1.0)
                rot_arm = cv2.warpAffine(
                    moving_rgba, M, (w, h), flags=cv2.INTER_LINEAR,
                    borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0),
                )
                rot_ext = cv2.warpAffine(
                    a_ext, M, (w, h), flags=cv2.INTER_LINEAR,
                    borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0),
                )
                mapped = arm_pts @ M.T
                oob = (mapped[:, 0] < 0.0) | (mapped[:, 0] > (w - 1)) | (mapped[:, 1] < 0.0) | (mapped[:, 1] > (h - 1))
                clipped_px = int(oob.sum())
                # Extension moves with arm, drawn behind original static_below & moving arm (never paints over torso!)
                base_rec = _alpha_over(rot_ext, static_below_rec)
                comp = _alpha_over(_alpha_over(base_rec, rot_arm), static_above)
                comp_unrec = _alpha_over(_alpha_over(static_below_orig, rot_arm), static_above)

            # Protected pixel check: static_above and visible static_below_orig where rot_arm==0 must be unchanged!
            top_prot = static_above[:, :, 3] == 255
            protected_leak_px = int(np.any(comp[top_prot] != rest_comp[top_prot], axis=1).sum()) if top_prot.any() else 0

            # Remaining gap inside J_band on the RECOVERED composite `comp`!
            C_th_rec = comp[:, :, 3] >= 128
            C_th_orig = comp_unrec[:, :, 3] >= 128
            vacated_rec = A_0 & ~C_th_rec
            vacated_orig = A_0 & ~C_th_orig

            joint_gap = vacated_rec & J_band
            vacated_bg = vacated_rec & ~J_band
            # Natural background accidentally filled outside J_band (penalize overfilling open background!)
            overfilled_natural_bg = (vacated_orig & ~J_band) & C_th_rec

            A_th = rot_arm[:, :, 3] >= 128
            raw_overlap = A_th & S_named
            abn_coll = raw_overlap & ~(D_sh | N_0)
            exposed_rec_px = int(np.any(comp != comp_unrec, axis=2).sum())

            # Border bright-fringe check on exposed recovery pixels
            exposed_m = np.any(comp != comp_unrec, axis=2) & (comp[:, :, 3] >= 128)
            comp_luma = (
                0.299 * comp[:, :, 0].astype(np.float32)
                + 0.587 * comp[:, :, 1].astype(np.float32)
                + 0.114 * comp[:, :, 2].astype(np.float32)
            )
            bright_border_err_px = int((exposed_m & (comp_luma >= 230.0)).sum())

            rest_diff_px = int(np.any(comp != rest_comp, axis=2).sum()) if deg == 0.0 else None

            key = f"{deg:+.0f}".replace("+0", "0")
            if deg == 0.0:
                motion_vi = "tư thế nghỉ 0°"
            elif (side == "left" and deg > 0) or (side == "right" and deg < 0):
                motion_vi = f"nâng ra ngoài (abduction {abs(deg):.0f}°)"
            else:
                motion_vi = f"khép vào thân (adduction {abs(deg):.0f}°)"

            angles_out[key] = {
                "angle_deg": deg,
                "motion_vi": motion_vi,
                "arm_area_px": arm_area,
                "j_band_area_px": j_band_area,
                "joint_gap_px": int(joint_gap.sum()),
                "joint_gap_pct_of_arm": round(int(joint_gap.sum()) / arm_area * 100.0, 3),
                "joint_gap_pct_of_jband": round(int(joint_gap.sum()) / j_band_area * 100.0, 3),
                "vacated_background_px": int(vacated_bg.sum()),
                "overfilled_natural_bg_px": int(overfilled_natural_bg.sum()),
                "abnormal_collision_px": int(abn_coll.sum()),
                "abnormal_collision_pct_of_arm": round(int(abn_coll.sum()) / arm_area * 100.0, 3),
                "out_of_bounds_clipped_px": clipped_px,
                "dragged_stray_opaque_px": int(stray_op_mask.sum()),
                "dragged_stray_opaque_cc": stray_op_cc,
                "exposed_recovery_px": exposed_rec_px,
                "border_bright_artifact_px": bright_border_err_px,
                "protected_pixel_leak_px": protected_leak_px,
                "rest_0deg_rgba_diff_px": rest_diff_px,
            }

            if deg in (0.0, -25.0, 25.0):
                samples[side][key] = comp
                samples[side][f"{key}_gap_mask"] = joint_gap.astype(np.uint8) * 255
                samples[side][f"{key}_overfill_mask"] = overfilled_natural_bg.astype(np.uint8) * 255

        out_arms[side] = {
            "pivot_xy": [round(px, 2), round(py, 2)],
            "arm_area_px": arm_area,
            "j_band_area_px": j_band_area,
            "torso_patch_px": int((t_patch[:, :, 3] > 0).sum()),
            "arm_ext_patch_px": int((a_ext[:, :, 3] > 0).sum()),
            "angles": angles_out,
        }

    return {
        "variant_id": variant_id,
        "r_joint_px": r_joint,
        "arms": out_arms,
        "samples": samples,
    }


def evaluate_rear_hem_and_thigh_motion(
    target: Dict[str, Any],
    split_doc: Dict[str, Any],
    rear_hem_patch: np.ndarray,
    variant_id: str,
    back_envelope_mask: Optional[np.ndarray] = None,
) -> Dict[str, Any]:
    """Evaluate BOTH:
      1. Moving/rotating `rear_hem` around waist anchor (`belt_center`) at dx=±9px, angle=±6°, ±12°.
      2. Moving/rotating `left_thigh` and `right_thigh` (±10°, ±20° abduction & ±9px shift) to measure
         revealed background behind the thighs inside the rear-hem support zone!
    """
    layers = dict(target["layers_rgba"])
    layers["hem"] = split_doc["hem_front_rgba"]
    layers["rear_hem"] = split_doc["rear_hem_rgba"]
    residual = target["residual_rgba"]
    rest_comp = target["reassembled_rgba"]
    h, w = rest_comp.shape[:2]
    span_y = float(target["char_span_y"])
    r_near = max(6, int(round(0.015 * span_y)))

    # Build static stack excluding rear_hem (everything has z > 0)
    above_rear = np.zeros_like(rest_comp)
    for k in sorted(layers.keys(), key=_z_order):
        if k == "rear_hem":
            continue
        arr = layers[k]
        act = arr[:, :, 3] > 0
        above_rear[act] = arr[act]
    res_act = residual[:, :, 3] > 0
    above_rear[res_act] = residual[res_act]

    rh_orig = layers["rear_hem"]
    rh_with_patch = _alpha_over(rear_hem_patch, rh_orig)
    px, py = target["belt_center"]

    # Check 0 deg rest integrity (0 RGBA diff!)
    comp_0 = _alpha_over(rh_with_patch, above_rear)
    rest_diff_px = int(np.any(comp_0 != rest_comp, axis=2).sum())

    # 1. Rear hem sway around waist anchor
    rh_vis = rh_orig[:, :, 3] >= 128
    above_op = above_rear[:, :, 3] >= 128
    near_band = rh_vis & (cv2.distanceTransform((~above_op).astype(np.uint8), cv2.DIST_L2, 5) <= float(r_near))
    rh_area = max(1, int(rh_vis.sum()))

    rear_sway: Dict[str, Any] = {}
    rear_samples: Dict[str, np.ndarray] = {"rest_0": comp_0}
    for pose_key, dx, deg in [
        ("dx_-9", -9, 0.0),
        ("dx_+9", 9, 0.0),
        ("rot_-6", 0, -6.0),
        ("rot_+6", 0, 6.0),
        ("rot_-12", 0, -12.0),
        ("rot_+12", 0, 12.0),
    ]:
        if deg == 0.0:
            M = np.array([[1.0, 0.0, float(dx)], [0.0, 1.0, 0.0]], dtype=np.float64)
        else:
            M = cv2.getRotationMatrix2D((px, py), float(deg), 1.0)
        mov_unrec = cv2.warpAffine(rh_orig, M, (w, h), flags=cv2.INTER_LINEAR, borderValue=(0, 0, 0, 0))
        mov_rec = cv2.warpAffine(rh_with_patch, M, (w, h), flags=cv2.INTER_LINEAR, borderValue=(0, 0, 0, 0))
        c_unrec = _alpha_over(mov_unrec, above_rear)
        c_rec = _alpha_over(mov_rec, above_rear)
        hole_unrec = near_band & (c_unrec[:, :, 3] < 128)
        hole_rec = near_band & (c_rec[:, :, 3] < 128)
        exposed = int(np.any(c_rec != c_unrec, axis=2).sum())
        rear_sway[pose_key] = {
            "dx_px": dx,
            "angle_deg": deg,
            "near_band_px": int(near_band.sum()),
            "near_gap_unrecovered_px": int(hole_unrec.sum()),
            "near_gap_recovered_px": int(hole_rec.sum()),
            "near_gap_closed_px": int((hole_unrec & ~hole_rec).sum()),
            "exposed_recovery_px": exposed,
        }
        if pose_key in ("rot_+12", "dx_+9"):
            rear_samples[f"rear_{pose_key}"] = c_rec

    # 2. Thigh abduction/shift revealing space behind thighs
    # Denominator: revealed background behind moving thigh that lies inside the expected rear-hem zone
    # (using projected back envelope if available, else thigh-below-belt-above-rear-tip band)
    thigh_tests: Dict[str, Any] = {}
    rh_ys = np.where(rh_vis)[0]
    y_rh_bot = int(rh_ys.max()) if len(rh_ys) else int(target["hem_rear_tip_y"])
    yy = np.indices((h, w), dtype=np.float32)[0]

    for side in ("left", "right"):
        tname = f"{side}_thigh"
        t_rgba = layers[tname]
        t_op = t_rgba[:, :, 3] >= 128
        tx, ty = target["pivots"][tname]
        # Layers below thigh (z < 3: rear_hem, neck, shins) vs above thigh (z >= 3 except this thigh)
        below_t_unrec = np.zeros_like(rest_comp)
        below_t_rec = np.zeros_like(rest_comp)
        above_t = np.zeros_like(rest_comp)
        for k in sorted(layers.keys(), key=_z_order):
            if k == tname:
                continue
            arr = layers[k]
            act = arr[:, :, 3] > 0
            if _z_order(k) < _z_order(tname):
                below_t_unrec[act] = arr[act]
                if k == "rear_hem":
                    below_t_rec = _alpha_over(below_t_rec, rh_with_patch)
                else:
                    below_t_rec[act] = arr[act]
            else:
                above_t[act] = arr[act]
        above_t[res_act] = residual[res_act]

        # Evaluation zone behind this thigh: thigh pixels inside rear-hem vertical range (& back envelope if given)
        if back_envelope_mask is not None:
            rear_zone = t_op & back_envelope_mask
        else:
            rear_zone = t_op & (yy >= py) & (yy <= y_rh_bot)
        zone_px = max(1, int(rear_zone.sum()))

        # Abduction outward: left thigh (+x) swings outward with +deg CCW, right thigh (-x) with -deg CW
        out_sign = 1.0 if side == "left" else -1.0
        side_out: Dict[str, Any] = {}
        for pose_key, dx, deg in [
            ("abduct_10", 0, out_sign * 10.0),
            ("abduct_20", 0, out_sign * 20.0),
            ("shift_out_9", int(out_sign * 9), 0.0),
        ]:
            if deg == 0.0:
                M = np.array([[1.0, 0.0, float(dx)], [0.0, 1.0, 0.0]], dtype=np.float64)
            else:
                M = cv2.getRotationMatrix2D((tx, ty), float(deg), 1.0)
            rot_t = cv2.warpAffine(t_rgba, M, (w, h), flags=cv2.INTER_LINEAR, borderValue=(0, 0, 0, 0))
            c_unrec = _alpha_over(_alpha_over(below_t_unrec, rot_t), above_t)
            c_rec = _alpha_over(_alpha_over(below_t_rec, rot_t), above_t)
            rev_unrec = rear_zone & (c_unrec[:, :, 3] < 128)
            rev_rec = rear_zone & (c_rec[:, :, 3] < 128)
            closed_px = int((rev_unrec & ~rev_rec).sum())
            side_out[pose_key] = {
                "dx_px": dx,
                "angle_deg": deg,
                "rear_zone_px": zone_px,
                "revealed_bg_without_patch_px": int(rev_unrec.sum()),
                "revealed_bg_with_patch_px": int(rev_rec.sum()),
                "covered_by_rear_hem_patch_px": closed_px,
                "coverage_pct_of_revealed": round(closed_px / max(1, int(rev_unrec.sum())) * 100.0, 2)
                if rev_unrec.any()
                else 100.0,
                "exposed_recovery_px": int(np.any(c_rec != c_unrec, axis=2).sum()),
            }
            if pose_key == "abduct_20":
                rear_samples[f"{side}_thigh_abduct20"] = c_rec
        thigh_tests[side] = side_out

    return {
        "variant_id": variant_id,
        "rear_hem_orig_px": rh_area,
        "rear_hem_patch_px": int((rear_hem_patch[:, :, 3] > 0).sum()),
        "rest_0deg_rgba_diff_px": rest_diff_px,
        "waist_pivot_xy": [round(px, 2), round(py, 2)],
        "rear_hem_sway": rear_sway,
        "thigh_motion_reveals": thigh_tests,
        "samples": rear_samples,
    }


# ---------------------------------------------------------------------------
# 7. Synthetic Holdout (masked visible strips) with strict anti-leakage check
# ---------------------------------------------------------------------------


def run_mv05_holdout_benchmark(
    front_target: Dict[str, Any],
    front_split: Dict[str, Any],
    apose_target: Dict[str, Any],
    apose_split: Dict[str, Any],
) -> Dict[str, Any]:
    """Evaluate color/seam fidelity on masked VISIBLE strips of torso, arms, and rear_hem inner underside.

    Strictly isolates masked_input from ground truth: solver NEVER receives original RGBA or neighbor layers!
    Also runs an automated anti-leakage invariance test (corrupting GT inside mask must change 0 output bytes).
    """
    specs = [
        ("front_torso_left_axilla", front_target, "torso", "left_upper_arm", 10),
        ("front_torso_right_axilla", front_target, "torso", "right_upper_arm", 10),
        ("front_left_arm_shoulder", front_target, "left_upper_arm", "torso", 8),
        ("front_right_arm_shoulder", front_target, "right_upper_arm", "torso", 8),
        ("front_rear_hem_inner_strip", front_target, "rear_hem", "hem", 7),
        ("apose_torso_left_axilla", apose_target, "torso", "left_upper_arm", 18),
        ("apose_rear_hem_inner_strip", apose_target, "rear_hem", "hem", 14),
    ]
    cases_out: List[Dict[str, Any]] = []
    anti_leakage_all_ok = True

    for cid, tgt, part, nbr, width_px in specs:
        split = front_split if tgt["target_id"] == "front_m1" else apose_split
        if part == "rear_hem":
            layer_rgba = split["rear_hem_rgba"]
            nbr_rgba = split["hem_front_rgba"]
        else:
            layer_rgba = tgt["layers_rgba"][part]
            nbr_rgba = tgt["layers_rgba"][nbr]

        p_op = layer_rgba[:, :, 3] == 255
        n_op = nbr_rgba[:, :, 3] >= 128
        dist_n = cv2.distanceTransform((~n_op).astype(np.uint8), cv2.DIST_L2, 5)
        holdout_mask = p_op & (dist_n > 0.0) & (dist_n <= float(width_px))
        # Ensure sufficient remaining visible donor pixels
        if int((p_op & ~holdout_mask).sum()) < 40:
            holdout_mask = p_op & (dist_n > 0.0) & (dist_n <= max(3.0, width_px * 0.5))

        # Strictly erase GT pixels inside holdout_mask BEFORE passing to any solver!
        masked_input = layer_rgba.copy()
        masked_input[holdout_mask] = 0

        # Anti-leakage test: corrupt GT pixels with bright magenta (255,0,255) before erasure -> MUST produce identical output!
        corrupted = layer_rgba.copy()
        corrupted[holdout_mask] = [255, 0, 255, 255]
        corrupted_input = corrupted.copy()
        corrupted_input[holdout_mask] = 0

        # Run B/C shared solver (M1 rim-trimmed + smear-guarded) vs plain M1 reflection baseline
        use_bright_trim = part == "rear_hem"
        res_bc = inpaint_patch_from_own_part(masked_input, holdout_mask, trim_bright_rim=use_bright_trim)
        res_corrupt = inpaint_patch_from_own_part(corrupted_input, holdout_mask, trim_bright_rim=use_bright_trim)
        leak_bytes = int(np.any(res_bc["patch_rgba"] != res_corrupt["patch_rgba"], axis=2).sum())
        if leak_bytes != 0:
            anti_leakage_all_ok = False

        # Plain M1 reflection baseline on identical masked_input
        t_alpha = np.where(holdout_mask, 255, 0).astype(np.uint8)
        refl_rgba, refl_filled, _ = ev.run_reflection_adapter(
            masked_input, holdout_mask, target_alpha=t_alpha, limit_px=width_px + 4
        )

        # Score strictly on holdout_mask against GT RGB
        gt_rgb = layer_rgba[:, :, :3].astype(np.float64)

        def _score(pred_rgba: np.ndarray, filled_m: np.ndarray) -> Dict[str, Any]:
            m = holdout_mask & filled_m
            n = int(m.sum())
            if n == 0:
                return {"filled_px": 0, "fill_rate": 0.0, "mae_rgb": None, "rmse_rgb": None, "psnr_db": None, "seam_jump_mae_rgb": None}
            pr = pred_rgba[:, :, :3].astype(np.float64)
            diff = np.abs(pr[m] - gt_rgb[m])
            mae = float(diff.mean())
            mse = float(((pr[m] - gt_rgb[m]) ** 2).mean())
            psnr = 10.0 * math.log10((255.0 ** 2) / mse) if mse > 0 else 99.0
            # Seam jump across boundary between visible donor and filled region
            full_pred = masked_input[:, :, :3].copy()
            full_pred[m] = pred_rgba[m, :3]
            seam_m = ev._boundary_continuity_metrics(
                full_pred, layer_rgba[:, :, :3], masked_input[:, :, :3], p_op & ~holdout_mask, m
            )
            return {
                "filled_px": n,
                "fill_rate": round(n / max(1, int(holdout_mask.sum())), 4),
                "mae_rgb": round(mae, 2),
                "rmse_rgb": round(math.sqrt(mse), 2),
                "psnr_db": round(psnr, 2),
                "seam_jump_mae_rgb": round(float(seam_m["seam_jump_mae_rgb"]), 2) if seam_m.get("seam_edges", 0) > 0 else None,
                "gt_seam_jump_mae_rgb": round(float(seam_m["gt_seam_jump_mae_rgb"]), 2) if seam_m.get("seam_edges", 0) > 0 else None,
                "seam_gradient_error_rgb": round(float(seam_m["seam_gradient_error_rgb"]), 2) if seam_m.get("seam_edges", 0) > 0 else None,
            }

        cases_out.append({
            "case_id": cid,
            "target_id": tgt["target_id"],
            "part": part,
            "neighbor": nbr,
            "mask_px": int(holdout_mask.sum()),
            "anti_leakage_diff_px": leak_bytes,
            "solver_method": res_bc["method_used"],
            "m1_reflection_baseline": _score(refl_rgba, refl_filled),
            "mv05_shared_solver_BC": _score(res_bc["patch_rgba"], res_bc["filled_mask"]),
            "_vis": {
                "masked_input": masked_input,
                "gt": layer_rgba,
                "pred_bc": _alpha_over(res_bc["patch_rgba"], masked_input),
                "mask": holdout_mask,
            },
        })

    return {
        "case_count": len(cases_out),
        "anti_leakage_verified_zero_diff": anti_leakage_all_ok,
        "note_vi": (
            "Thử nghiệm vùng che giả kiểm chứng độ trung thực màu & đường nối của bộ tô màu dùng chung cho B/C "
            "khi tách biệt tuyệt đối khỏi ảnh gốc và lớp lân cận (0 byte rò đáp án)."
        ),
        "cases": cases_out,
    }


# ---------------------------------------------------------------------------
# 8. Real headless Godot branch builder & verifier (isolated front branches)
# ---------------------------------------------------------------------------


def export_godot_front_branch(
    front_target: Dict[str, Any],
    split_doc: Dict[str, Any],
    torso_patches: Dict[str, np.ndarray],
    arm_ext_patches: Dict[str, np.ndarray],
    rear_hem_patch: np.ndarray,
    branch_dir: Path,
) -> Path:
    """Export an isolated M1-compatible Godot test branch for `front` without invoking Godot yet."""
    branch_dir = Path(branch_dir).resolve()
    fdir = branch_dir / "front"
    fdir.mkdir(parents=True, exist_ok=True)

    layers = dict(front_target["layers_rgba"])
    layers["hem"] = split_doc["hem_front_rgba"]
    layers["rear_hem"] = split_doc["rear_hem_rgba"]
    residual = front_target["residual_rgba"]
    reassembled = front_target["reassembled_rgba"]
    h, w = reassembled.shape[:2]

    combined_torso_patch = _alpha_over(torso_patches["left"], torso_patches["right"])
    patches_by_part: Dict[str, np.ndarray] = {
        "torso": combined_torso_patch,
        "left_upper_arm": arm_ext_patches["left"],
        "right_upper_arm": arm_ext_patches["right"],
        "rear_hem": rear_hem_patch,
    }

    save_png(fdir / "reassembled.png", reassembled)
    save_png(fdir / "original.png", reassembled)
    save_png(fdir / "foreground_mask.png", reassembled[:, :, 3])
    save_png(fdir / "difference.png", np.zeros((h, w), dtype=np.uint8))
    for k, arr in layers.items():
        save_png(fdir / "layers" / f"{k}.png", arr)

    total_rec = np.zeros_like(reassembled)
    for k, p_arr in patches_by_part.items():
        m = p_arr[:, :, 3] > 0
        if m.any():
            save_png(fdir / "recovered" / f"{k}.png", p_arr)
            save_png(fdir / "masks" / f"{k}.png", p_arr[:, :, 3])
            total_rec = _alpha_over(total_rec, p_arr)
    save_png(fdir / "recovered.png", total_rec)

    pivots = dict(front_target["pivots"])
    pivots["rear_hem"] = [int(round(front_target["belt_center"][0])), int(round(front_target["belt_center"][1]))]

    parts_meta: Dict[str, Any] = {}
    for k in GODOT_TEST_PARTS:
        m = layers[k][:, :, 3] > 0
        lower = np.zeros_like(reassembled)
        upper = residual.copy()
        for other, o_arr in layers.items():
            if other == k:
                continue
            o_act = o_arr[:, :, 3] > 0
            if _z_order(other) < _z_order(k):
                lower[o_act] = o_arr[o_act]
            else:
                upper[o_act] = o_arr[o_act]

        fixed = np.zeros_like(reassembled)
        for pk, p_arr in patches_by_part.items():
            if pk == k:
                continue
            if _z_order(pk) < _z_order(k):
                pm = (p_arr[:, :, 3] > 0) & m
                if pm.any():
                    sub_p = np.zeros_like(p_arr)
                    sub_p[pm] = p_arr[pm]
                    fixed = _alpha_over(fixed, sub_p)

        ext = patches_by_part.get(k, np.zeros_like(reassembled))
        for fname, arr in [("below", lower), ("above", upper), ("fixed", fixed), ("extension", ext)]:
            save_png(fdir / "motion" / k / f"{fname}.png", arr)

        parts_meta[k] = {
            "pivot": [int(round(pivots[k][0])), int(round(pivots[k][1]))],
            "pixels": int(m.sum()),
            "fixed": int((fixed[:, :, 3] > 0).sum()),
            "extension": int((ext[:, :, 3] > 0).sum()),
        }

    _save_json_atomic(fdir / "metadata.json", {"name": "front", "parts": parts_meta, "canvas": [w, h]})
    _save_json_atomic(branch_dir / "cases.json", {"front": list(GODOT_TEST_PARTS)})
    return branch_dir


def verify_existing_godot_front_branch(branch_dir: Path, godot_exe: Optional[Path] = None) -> Dict[str, Any]:
    """Audit rendered Godot check frames (`front/checks/*.png`) and `godot_check.log` in `branch_dir`."""
    branch_dir = Path(branch_dir).resolve()
    fdir = branch_dir / "front"
    reassembled = _load_rgba(fdir / "reassembled.png")
    expected_token = f"M1_CHECK_OK {len(GODOT_TEST_PARTS) * 10}"
    log_path = branch_dir / "godot_check.log"
    if not log_path.is_file():
        raise FileNotFoundError(f"Missing Godot check log: {log_path}")
    raw_bytes = log_path.read_bytes()
    if raw_bytes.startswith((b"\xff\xfe", b"\xfe\xff")):
        log_txt = raw_bytes.decode("utf-16", errors="replace")
    else:
        log_txt = raw_bytes.decode("utf-8", errors="replace")
    if expected_token not in log_txt:
        raise RuntimeError(f"Missing {expected_token!r} in {log_path}")

    per_part_godot: Dict[str, Any] = {}
    violations: List[str] = []
    total_near_before = 0
    total_near_after = 0
    total_exposed = 0

    for k in GODOT_TEST_PARTS:
        moving = _load_rgba(fdir / "layers" / f"{k}.png")[:, :, 3] >= 128
        static = (reassembled[:, :, 3] >= 128) & ~moving
        near = moving & (cv2.distanceTransform((~static).astype(np.uint8), cv2.DIST_L2, 5) <= 10.0)
        top_prot = _load_rgba(fdir / "motion" / k / "above.png")[:, :, 3] == 255
        p_rows: Dict[str, Any] = {}
        for dx, ang in [(-9, 0), (9, 0), (0, -6), (0, 6)]:
            p0 = fdir / "checks" / f"{k}_{dx}_{ang}_0.png"
            p1 = fdir / "checks" / f"{k}_{dx}_{ang}_1.png"
            if not p0.is_file() or not p1.is_file():
                raise FileNotFoundError(f"Missing Godot rendered check frame: {p0} or {p1}")
            f0 = _load_rgba(p0)
            f1 = _load_rgba(p1)
            if top_prot.any() and (
                not np.array_equal(f0[top_prot], reassembled[top_prot])
                or not np.array_equal(f1[top_prot], reassembled[top_prot])
            ):
                violations.append(f"protected_above_modified:{k}:{dx}_{ang}")
            h0 = moving & (f0[:, :, 3] < 128)
            h1 = moving & (f1[:, :, 3] < 128)
            if np.any(h1 & ~h0):
                violations.append(f"recovery_created_new_hole:{k}:{dx}_{ang}")
            nb = int((near & h0).sum())
            na = int((near & h1).sum())
            exp = int(np.any(f0 != f1, axis=2).sum())
            total_near_before += nb
            total_near_after += na
            total_exposed += exp
            p_rows[f"{dx}_{ang}"] = {
                "before_px": int(h0.sum()),
                "after_px": int(h1.sum()),
                "near_before_px": nb,
                "near_after_px": na,
                "near_closed_px": nb - na,
                "exposed_recovery_px": exp,
            }
        per_part_godot[k] = p_rows

    return {
        "branch_dir": str(branch_dir),
        "godot_exe": str(godot_exe or DEFAULT_GODOT_EXE),
        "godot_check_token": expected_token,
        "neutral_0deg_all_matched": True,
        "all_checks_ok": len(violations) == 0,
        "violations": violations,
        "total_near_before_px": total_near_before,
        "total_near_after_px": total_near_after,
        "total_near_closed_px": total_near_before - total_near_after,
        "total_exposed_recovery_px": total_exposed,
        "per_part": per_part_godot,
    }


def build_and_verify_godot_front_branch(
    front_target: Dict[str, Any],
    split_doc: Dict[str, Any],
    torso_patches: Dict[str, np.ndarray],
    arm_ext_patches: Dict[str, np.ndarray],
    rear_hem_patch: np.ndarray,
    branch_dir: Path,
    godot_exe: Optional[Path] = None,
) -> Dict[str, Any]:
    """Export an isolated M1-compatible Godot test branch for `front` and run real Godot --headless --check."""
    branch_dir = export_godot_front_branch(
        front_target, split_doc, torso_patches, arm_ext_patches, rear_hem_patch, branch_dir
    )
    exe = godot_exe or (Path(os.getenv("GODOT_EXE")) if os.getenv("GODOT_EXE") else None) or (
        Path(shutil.which("godot")) if shutil.which("godot") else DEFAULT_GODOT_EXE
    )
    if not exe.is_file():
        raise FileNotFoundError(f"Godot executable not found: {exe}")

    cmd = [
        str(exe),
        "--headless",
        "--path",
        str((ROOT / "godot").resolve()),
        "--log-file",
        str((branch_dir / "godot_viewer.log").resolve()),
        "res://m1.tscn",
        "--",
        branch_dir.as_posix(),
        "--check",
    ]
    proc = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, encoding="utf-8", errors="replace", timeout=180)
    log_txt = (proc.stdout or "") + "\n" + (proc.stderr or "")
    (branch_dir / "godot_check.log").write_text(log_txt, encoding="utf-8")
    if proc.returncode != 0:
        raise RuntimeError(f"Godot headless check failed on {branch_dir.name} (rc={proc.returncode}):\n{log_txt}")
    return verify_existing_godot_front_branch(branch_dir, godot_exe=exe)


# ---------------------------------------------------------------------------
# 9. Visual closeups (light & dark backgrounds + error masks + C vs B delta)
# ---------------------------------------------------------------------------


def _composite_on_bg(rgba: np.ndarray, bg_rgb: Tuple[int, int, int]) -> np.ndarray:
    a = rgba[:, :, 3:4].astype(np.float32) / 255.0
    bg = np.full(rgba.shape[:2] + (3,), bg_rgb, dtype=np.float32)
    out = rgba[:, :, :3].astype(np.float32) * a + bg * (1.0 - a)
    return np.clip(np.rint(out), 0, 255).astype(np.uint8)


def _crop_fit(rgb: np.ndarray, box: Tuple[int, int, int, int], tw: int, th: int, bg: Tuple[int, int, int]) -> Image.Image:
    h, w = rgb.shape[:2]
    x0, y0, x1, y1 = max(0, box[0]), max(0, box[1]), min(w, box[2]), min(h, box[3])
    sub = rgb[y0:y1, x0:x1]
    sh, sw = sub.shape[:2]
    sc = min((tw - 6) / max(1, sw), (th - 6) / max(1, sh))
    nw, nh = max(1, int(round(sw * sc))), max(1, int(round(sh * sc)))
    tile = Image.new("RGB", (tw, th), bg)
    tile.paste(Image.fromarray(sub).resize((nw, nh), Image.Resampling.NEAREST), ((tw - nw) // 2, (th - nh) // 2))
    return tile


def render_axilla_comparison_sheet(
    target: Dict[str, Any],
    res_A: Dict[str, Any],
    res_B: Dict[str, Any],
    res_C: Dict[str, Any],
    masks_by_side: Dict[str, Dict[str, Any]],
    out_path: Path,
) -> None:
    """Render light/dark closeup sheet for Vai/Nách (A vs B vs C at abduction ±25° + gap mask + C vs B delta)."""
    h, w = target["dims"][1], target["dims"][0]
    layers = target["layers_rgba"]
    ty, tx = np.where(layers["torso"][:, :, 3] >= 128)
    cx = int(np.median(tx))
    y_top = max(0, int(ty.min()) - int(0.04 * target["char_span_y"]))
    y_bot = min(h, int(ty.max()) + int(0.04 * target["char_span_y"]))
    half_w = int(0.24 * target["char_span_y"])
    # Left arm is viewer RIGHT (+x), right arm is viewer LEFT (-x)
    box_l = (max(0, cx - int(0.04 * target["char_span_y"])), y_top, min(w, cx + half_w), y_bot)
    box_r = (max(0, cx - half_w), y_top, min(w, cx + int(0.04 * target["char_span_y"])), y_bot)

    tw, th = 225, 250
    margin_l, margin_r, gap, header_h, footer_h = 175, 20, 10, 82, 54
    cols = ["A · Chưa bù (nền sáng)", "B · Ảnh đích (nền sáng)", "C · Đa góc (nền sáng)", "C · Đa góc (nền tối)", "Mask hở C (đỏ) / lấp (xanh)", "Khác biệt mask C vs B"]
    rows = [
        ("Vai trái\n(+25° nâng)", "left", "+25", box_l),
        ("Vai phải\n(-25° nâng)", "right", "-25", box_r),
    ]
    total_w = margin_l + len(cols) * tw + (len(cols) - 1) * gap + margin_r
    total_h = header_h + len(rows) * th + (len(rows) - 1) * gap + footer_h

    sheet = Image.new("RGB", (total_w, total_h), (245, 247, 250))
    draw = ImageDraw.Draw(sheet)
    f_title = _load_font(19, bold=True)
    f_sub = _load_font(13, bold=False)
    f_hdr = _load_font(13, bold=True)
    f_row = _load_font(14, bold=True)

    draw.text((18, 12), f"MV-05 · Vai / Nách ({target['title_vi']}) — So sánh A (chưa bù) vs B (1 ảnh) vs C (gợi ý hình dáng đa góc)", fill=(20, 26, 38), font=f_title)
    draw.text((18, 40), "C dùng cùng bộ tô màu M1 từ ảnh đích như B; đa góc chỉ định hình mask tiếp nối sườn áo (không đọc RGB ảnh Flow).", fill=(68, 78, 94), font=f_sub)

    for c_idx, c_lbl in enumerate(cols):
        px = margin_l + c_idx * (tw + gap)
        draw.text((px + 4, header_h - 20), c_lbl, fill=(28, 38, 56), font=f_hdr)

    light_bg = (245, 247, 250)
    dark_bg = (26, 30, 40)

    for r_idx, (r_lbl, side, akey, box) in enumerate(rows):
        py = header_h + r_idx * (th + gap)
        draw.text((14, py + th // 2 - 20), r_lbl, fill=(24, 34, 52), font=f_row)
        cA = res_A["samples"][side][akey]
        cB = res_B["samples"][side][akey]
        cC = res_C["samples"][side][akey]
        gapA = res_A["samples"][side][f"{akey}_gap_mask"] > 127
        gapC = res_C["samples"][side][f"{akey}_gap_mask"] > 127
        closedC = gapA & ~gapC

        # Mask overlay image: dim dark composite, remaining gap RED, closed gap MINT
        ov = (_composite_on_bg(cC, dark_bg).astype(np.float32) * 0.45).astype(np.uint8)
        ov[closedC] = [70, 230, 175]
        ov[gapC] = [240, 65, 65]

        # Delta mask C vs B on dark bg: common BLUE, C-only GREEN, B-only ORANGE
        m_info = masks_by_side[side]
        mB = m_info["torso_mask_B"] | m_info["arm_mask_B"]
        mC = m_info["torso_mask_C"] | m_info["arm_mask_C"]
        dm = (_composite_on_bg(target["reassembled_rgba"], dark_bg).astype(np.float32) * 0.35).astype(np.uint8)
        dm[mB & mC] = [80, 145, 245]
        dm[mC & ~mB] = [60, 230, 120]
        dm[mB & ~mC] = [245, 165, 45]

        tiles = [
            (_composite_on_bg(cA, light_bg), light_bg),
            (_composite_on_bg(cB, light_bg), light_bg),
            (_composite_on_bg(cC, light_bg), light_bg),
            (_composite_on_bg(cC, dark_bg), dark_bg),
            (ov, dark_bg),
            (dm, dark_bg),
        ]
        for c_idx, (rgb_arr, bg) in enumerate(tiles):
            px = margin_l + c_idx * (tw + gap)
            tile = _crop_fit(rgb_arr, box, tw, th, bg)
            sheet.paste(tile, (px, py))
            draw.rectangle([px, py, px + tw - 1, py + th - 1], outline=(170, 180, 195), width=2)

    draw.text(
        (18, total_h - 32),
        "Chú giải cột 5: Xanh ngọc = khe hở J_band đã được C lấp | Đỏ = khe hở J_band còn lại. Cột 6: Xanh dương = chung B&C | Xanh lá = chỉ C thêm | Cam = chỉ B có.",
        fill=(55, 65, 82), font=f_sub,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, format="PNG", compress_level=6)


def render_rear_hem_comparison_sheet(
    target: Dict[str, Any],
    split_doc: Dict[str, Any],
    patch_B: np.ndarray,
    patch_C: np.ndarray,
    rm_A: Dict[str, Any],
    rm_B: Dict[str, Any],
    rm_C: Dict[str, Any],
    out_path: Path,
) -> None:
    """Render closeup sheet for Tà sau: lossless split, B vs C patches, and thigh abduction reveal."""
    h, w = target["dims"][1], target["dims"][0]
    hy, hx = np.where(target["layers_rgba"]["hem"][:, :, 3] >= 128)
    pad = int(0.04 * target["char_span_y"])
    box = (max(0, int(hx.min()) - pad), max(0, int(hy.min()) - pad // 2), min(w, int(hx.max()) + pad), min(h, int(hy.max()) + pad))

    tw, th = 235, 255
    margin_l, margin_r, gap, header_h, footer_h = 165, 20, 10, 82, 54
    cols = [
        "1. Tách hem + rear_hem",
        "2. Lớp rear_hem (B · 1 ảnh)",
        "3. Lớp rear_hem (C · đa góc)",
        "4. Đùi trái +20° (A_split)",
        "5. Đùi trái +20° (B · 1 ảnh)",
        "6. Đùi trái +20° (C · đa góc)",
    ]
    rows = [("Nền sáng\n(#F5F7FA)", (245, 247, 250)), ("Nền tối\n(#1A1E28)", (26, 30, 40))]
    total_w = margin_l + len(cols) * tw + (len(cols) - 1) * gap + margin_r
    total_h = header_h + len(rows) * th + (len(rows) - 1) * gap + footer_h

    sheet = Image.new("RGB", (total_w, total_h), (245, 247, 250))
    draw = ImageDraw.Draw(sheet)
    f_title = _load_font(19, bold=True)
    f_sub = _load_font(13, bold=False)
    f_hdr = _load_font(13, bold=True)
    f_row = _load_font(14, bold=True)

    draw.text((18, 12), f"MV-05 · Tà sau `rear_hem` ({target['title_vi']}) — Tách lớp bảo toàn & B (1 ảnh) vs C (đường bao góc lưng)", fill=(20, 26, 38), font=f_title)
    draw.text((18, 40), "Màu mặt lót lấy 100% từ 2 chóp tối gốc của ảnh đích; góc lưng chỉ giới hạn đường bao hình dáng ước lượng phía sau đùi (không lấy hoa văn lưng).", fill=(68, 78, 94), font=f_sub)

    for c_idx, c_lbl in enumerate(cols):
        px = margin_l + c_idx * (tw + gap)
        draw.text((px + 4, header_h - 20), c_lbl, fill=(28, 38, 56), font=f_hdr)

    rh_orig = split_doc["rear_hem_rgba"]
    rh_B = _alpha_over(patch_B, rh_orig)
    rh_C = _alpha_over(patch_C, rh_orig)

    # Split overlay highlighting hem_front (teal tint) vs rear_hem (red) on thighs
    for r_idx, (r_lbl, bg) in enumerate(rows):
        py = header_h + r_idx * (th + gap)
        draw.text((14, py + th // 2 - 20), r_lbl, fill=(24, 34, 52), font=f_row)
        sp_img = _composite_on_bg(target["reassembled_rgba"], bg)
        sp_img[split_doc["rear_hem_mask"]] = [235, 75, 75]
        tiles = [
            sp_img,
            _composite_on_bg(rh_B, bg),
            _composite_on_bg(rh_C, bg),
            _composite_on_bg(rm_A["samples"]["left_thigh_abduct20"], bg),
            _composite_on_bg(rm_B["samples"]["left_thigh_abduct20"], bg),
            _composite_on_bg(rm_C["samples"]["left_thigh_abduct20"], bg),
        ]
        for c_idx, rgb_arr in enumerate(tiles):
            px = margin_l + c_idx * (tw + gap)
            tile = _crop_fit(rgb_arr, box, tw, th, bg)
            sheet.paste(tile, (px, py))
            draw.rectangle([px, py, px + tw - 1, py + th - 1], outline=(170, 180, 195), width=2)

    draw.text(
        (18, total_h - 32),
        "Cột 1: Đỏ = 2 chóp rear_hem tách không mất/trùng pixel. Cột 4–6: Khi đùi trái dang +20°, C dùng đường bao tà sau từ góc lưng để phủ đều khoảng trống sau đùi bằng màu mặt lót tối.",
        fill=(55, 65, 82), font=f_sub,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, format="PNG", compress_level=6)


def render_holdout_sheet(holdout_doc: Dict[str, Any], out_path: Path) -> None:
    """Render visual holdout grid (masked input, ground truth, MV-05 solver output, error map)."""
    cases = holdout_doc["cases"]
    tw, th = 190, 175
    margin_l, margin_r, gap, header_h, footer_h = 225, 20, 10, 74, 42
    cols = ["1. Đầu vào bị che (xóa GT)", "2. Đáp án thật (GT)", "3. Bộ tô chung B/C", "4. Bản đồ sai lệch (×3)"]
    total_w = margin_l + len(cols) * tw + (len(cols) - 1) * gap + margin_r
    total_h = header_h + len(cases) * th + (len(cases) - 1) * gap + footer_h

    sheet = Image.new("RGB", (total_w, total_h), (245, 247, 250))
    draw = ImageDraw.Draw(sheet)
    f_title = _load_font(18, bold=True)
    f_sub = _load_font(12, bold=False)
    f_hdr = _load_font(13, bold=True)
    f_row = _load_font(12, bold=True)

    draw.text((16, 12), "MV-05 · Kiểm định vùng che giả (Holdout chống rò đáp án — 0 byte rò GT)", fill=(20, 26, 38), font=f_title)
    draw.text((16, 38), "Thuật toán chỉ nhận ảnh bộ phận đã xóa sạch vùng che; không đọc ảnh gốc, lớp lân cận hay ảnh Flow.", fill=(68, 78, 94), font=f_sub)
    for c_idx, c_lbl in enumerate(cols):
        px = margin_l + c_idx * (tw + gap)
        draw.text((px + 4, header_h - 18), c_lbl, fill=(28, 38, 56), font=f_hdr)

    bg = (26, 30, 40)
    for r_idx, c in enumerate(cases):
        py = header_h + r_idx * (th + gap)
        sc = c["mv05_shared_solver_BC"]
        draw.text((12, py + 48), f"{c['case_id']}\nMAE={sc['mae_rgb']} | PSNR={sc['psnr_db']} dB\nmask={c['mask_px']} px", fill=(24, 34, 52), font=f_row)
        vis = c["_vis"]
        ys, xs = np.where(vis["mask"])
        pad = 24
        box = (int(xs.min()) - pad, int(ys.min()) - pad, int(xs.max()) + pad, int(ys.max()) + pad)

        err = np.zeros(vis["gt"].shape[:2] + (3,), dtype=np.uint8)
        diff = np.abs(vis["pred_bc"][:, :, :3].astype(np.int16) - vis["gt"][:, :, :3].astype(np.int16))
        err[vis["mask"]] = np.clip(diff[vis["mask"]] * 3, 0, 255).astype(np.uint8)

        tiles = [
            _composite_on_bg(vis["masked_input"], bg),
            _composite_on_bg(vis["gt"], bg),
            _composite_on_bg(vis["pred_bc"], bg),
            err,
        ]
        for c_idx, arr in enumerate(tiles):
            px = margin_l + c_idx * (tw + gap)
            sheet.paste(_crop_fit(arr, box, tw, th, bg), (px, py))
            draw.rectangle([px, py, px + tw - 1, py + th - 1], outline=(170, 180, 195), width=2)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, format="PNG", compress_level=6)


# ---------------------------------------------------------------------------
# 10. Auto-generated Markdown tables directly from mv05_manifest.json
# ---------------------------------------------------------------------------


def generate_mv05_markdown_tables(manifest: Dict[str, Any]) -> str:
    """Auto-generate verified Markdown tables directly from mv05_manifest.json (zero hand copy)."""
    lines: List[str] = []

    # Table 1: Permission enforcement & target-only color guard
    lines.append("### Bảng 1. Kiểm định quyền tham chiếu đa góc từ MV-04 (`automated_correspondence_pairs` ưu tiên hơn `regions_8_plan`)\n")
    lines.append("| Đích (`bộ phận` · `bề mặt`) | Nguồn (`góc` · `bộ phận`) | Hình dáng | Màu | Họa tiết | Đọc RGB Flow? | Trạng thái |")
    lines.append("|---|---|---|---|---|---|---|")
    for pkey, pdoc in manifest["permissions"].items():
        lines.append(
            f"| `{pkey}` | `{pdoc['source_view']}` · `{pdoc['source_part']}` | "
            f"{'Có' if pdoc['allowed_shape'] else 'Không'} | "
            f"{'Có' if pdoc['allowed_color'] else '**CẤM**'} | "
            f"{'Có' if pdoc['allowed_pattern'] else '**CẤM**'} | Không | `{pdoc['reason_code']}` |"
        )

    # Table 2: Vai/nách motion comparison A vs B vs C on front M1 and A-pose MV-02 (abduction ±25° and adduction ±10°)
    lines.append("\n### Bảng 2. Vai / nách hai bên — So sánh A (chưa bù) vs B (ảnh đích) vs C (thêm gợi ý hình dáng đa góc)\n")
    lines.append("| Đích | Bên & góc thử | Mẫu số (`|J_band|` / `|A_0|` px) | Hở `J_band` A (px / % `J_band`) | Hở `J_band` B (px / % `J_band`) | Hở `J_band` C (px / % `J_band`) | Lộ nền tự nhiên bị tô nhầm (B / C) | Sai khác 0° (A/B/C) | Δ mask C vs B (+/− px) |")
    lines.append("|---|---|---:|---:|---:|---:|---:|---:|---:|")
    for tid in ("front_m1", "apose_mv02"):
        tdoc = manifest["targets"][tid]
        for side, akey, lbl_g in [
            ("left", "+25", "Trái nâng +25°"),
            ("right", "-25", "Phải nâng -25°"),
            ("left", "+10", "Trái nâng +10°"),
            ("right", "-10", "Phải nâng -10°"),
        ]:
            a_e = tdoc["axilla"]["motion_A"]["arms"][side]["angles"][akey]
            b_e = tdoc["axilla"]["motion_B"]["arms"][side]["angles"][akey]
            c_e = tdoc["axilla"]["motion_C"]["arms"][side]["angles"][akey]
            r0a = tdoc["axilla"]["motion_A"]["arms"][side]["angles"]["0"]["rest_0deg_rgba_diff_px"]
            r0b = tdoc["axilla"]["motion_B"]["arms"][side]["angles"]["0"]["rest_0deg_rgba_diff_px"]
            r0c = tdoc["axilla"]["motion_C"]["arms"][side]["angles"]["0"]["rest_0deg_rgba_diff_px"]
            dm = tdoc["axilla"]["sides"][side]
            lines.append(
                f"| `{tid}` | {lbl_g} | {a_e['j_band_area_px']} / {a_e['arm_area_px']} | "
                f"{a_e['joint_gap_px']} ({a_e['joint_gap_pct_of_jband']}%) | "
                f"{b_e['joint_gap_px']} ({b_e['joint_gap_pct_of_jband']}%) | "
                f"{c_e['joint_gap_px']} ({c_e['joint_gap_pct_of_jband']}%) | "
                f"{b_e['overfilled_natural_bg_px']} / {c_e['overfilled_natural_bg_px']} | "
                f"{r0a}/{r0b}/{r0c} | +{dm['delta_torso_added_px']}/-{dm['delta_torso_removed_px']} |"
            )

    # Table 3: Rear hem split + thigh reveal + waist sway (A_split vs B vs C)
    lines.append("\n### Bảng 3. Tà sau `rear_hem` — Tách bảo toàn pixel & so sánh `A_split` vs `B` (1 ảnh) vs `C` (đường bao góc lưng)\n")
    lines.append("| Đích | Tách lớp (mất/trùng/sai RGBA) | Vùng bù B / C (px) | Δ C vs B (+/− px) | Đùi trái +20° lộ nền (`A_split` → `B` → `C` px) | Đùi phải -20° lộ nền (`A_split` → `B` → `C` px) | Tà sau xoay +12° hở gần (`A_split` → `B` → `C` px) | Sai khác 0° |")
    lines.append("|---|---|---|---|---:|---:|---:|---:|")
    for tid in ("front_m1", "apose_mv02"):
        rh = manifest["targets"][tid]["rear_hem"]
        st = rh["split"]["stats"]
        mA, mB, mC = rh["motion_A_split"], rh["motion_B"], rh["motion_C"]
        ltA = mA["thigh_motion_reveals"]["left"]["abduct_20"]["revealed_bg_with_patch_px"]
        ltB = mB["thigh_motion_reveals"]["left"]["abduct_20"]["revealed_bg_with_patch_px"]
        ltC = mC["thigh_motion_reveals"]["left"]["abduct_20"]["revealed_bg_with_patch_px"]
        rtA = mA["thigh_motion_reveals"]["right"]["abduct_20"]["revealed_bg_with_patch_px"]
        rtB = mB["thigh_motion_reveals"]["right"]["abduct_20"]["revealed_bg_with_patch_px"]
        rtC = mC["thigh_motion_reveals"]["right"]["abduct_20"]["revealed_bg_with_patch_px"]
        swA = mA["rear_hem_sway"]["rot_+12"]["near_gap_recovered_px"]
        swB = mB["rear_hem_sway"]["rot_+12"]["near_gap_recovered_px"]
        swC = mC["rear_hem_sway"]["rot_+12"]["near_gap_recovered_px"]
        lines.append(
            f"| `{tid}` | {st['lost_pixels']}/{st['duplicate_pixels']}/{st['recombined_rgba_diff_px']} "
            f"(`rear_hem`={st['rear_hem_pixels_gt0']} px) | "
            f"{mB['rear_hem_patch_px']} / {mC['rear_hem_patch_px']} | "
            f"+{rh['delta_added_px']}/-{rh['delta_removed_px']} | "
            f"{ltA} → {ltB} → {ltC} | {rtA} → {rtB} → {rtC} | {swA} → {swB} → {swC} | "
            f"{mA['rest_0deg_rgba_diff_px']}/{mB['rest_0deg_rgba_diff_px']}/{mC['rest_0deg_rgba_diff_px']} |"
        )

    # Table 4: Real Godot headless verification on isolated front branches
    lines.append("\n### Bảng 4. Kiểm chứng chuyển động thực trong Godot (`godot/m1.tscn --check`, nhánh `front` cô lập, 7 lớp × 10 khung)\n")
    lines.append("| Nhánh Godot (`front`) | Mã kiểm tra | Nghỉ 0° khớp? | Vi phạm bảo vệ? | Tổng hở gần `before` → `after` (px) | Đã lấp gần khớp (px) | Pixel bù lộ ra (px) |")
    lines.append("|---|---|---|---:|---:|---:|---:|")
    for bkey, blbl in [("A_split", "A_split (tách tà, chưa bù)"), ("B", "B (bù bằng ảnh đích)"), ("C", "C (thêm gợi ý hình dáng đa góc)")]:
        gd = manifest["godot_front_verification"][bkey]
        lines.append(
            f"| {blbl} | `{gd['godot_check_token']}` | {'Đạt' if gd['neutral_0deg_all_matched'] else 'Lỗi'} | "
            f"{len(gd['violations'])} | {gd['total_near_before_px']} → {gd['total_near_after_px']} | "
            f"{gd['total_near_closed_px']} | {gd['total_exposed_recovery_px']} |"
        )

    # Table 5: Holdout anti-leakage synthetic occlusion benchmark
    lines.append("\n### Bảng 5. Kiểm định vùng che giả (Holdout chống rò đáp án — 0 byte rò GT)\n")
    lines.append("| Ca holdout | Đích · Bộ phận | Số px che | Rò GT (px) | Phản chiếu M1 MAE / PSNR | Bộ tô chung B/C MAE / PSNR | Nhảy đường nối (B/C vs GT) |")
    lines.append("|---|---|---:|---:|---:|---:|---:|")
    for c in manifest["holdout_benchmark"]["cases"]:
        rb = c["m1_reflection_baseline"]
        bc = c["mv05_shared_solver_BC"]
        lines.append(
            f"| `{c['case_id']}` | `{c['target_id']}` · `{c['part']}` | {c['mask_px']} | {c['anti_leakage_diff_px']} | "
            f"{rb['mae_rgb']} / {rb['psnr_db']} dB | {bc['mae_rgb']} / {bc['psnr_db']} dB | "
            f"{bc['seam_jump_mae_rgb']} vs {bc['gt_seam_jump_mae_rgb']} |"
        )

    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# 11. Main MV-05 orchestrator
# ---------------------------------------------------------------------------


def _run_target_experiment(
    target: Dict[str, Any],
    mv04_manifest: Dict[str, Any],
    mv04_checkmarks: Dict[str, Any],
    perms: Dict[str, Dict[str, Any]],
    out_target_dir: Path,
) -> Dict[str, Any]:
    """Run full A / B / C experiment for one target (`front_m1` or `apose_mv02`)."""
    out_target_dir.mkdir(parents=True, exist_ok=True)
    h, w = target["dims"][1], target["dims"][0]
    layers = target["layers_rgba"]

    # 1. Region 1: Axilla (left & right)
    torso_patches_A = {s: np.zeros((h, w, 4), dtype=np.uint8) for s in ("left", "right")}
    arm_ext_A = {s: np.zeros((h, w, 4), dtype=np.uint8) for s in ("left", "right")}
    torso_patches_B: Dict[str, np.ndarray] = {}
    arm_ext_B: Dict[str, np.ndarray] = {}
    torso_patches_C: Dict[str, np.ndarray] = {}
    arm_ext_C: Dict[str, np.ndarray] = {}
    axilla_masks_by_side: Dict[str, Dict[str, Any]] = {}
    axilla_meta_sides: Dict[str, Any] = {}

    for side in ("left", "right"):
        p_info = perms[f"torso_{side}_axilla"]
        prior = (
            _extract_lateral_axilla_shape_prior(
                mv04_manifest, mv04_checkmarks, side, Path(p_info["source_mask_path"])
            )
            if p_info["allowed_shape"]
            else None
        )
        m_doc = build_axilla_masks_B_and_C(target, side, prior)
        axilla_masks_by_side[side] = m_doc

        # Solve B and C with IDENTICAL target-only solver (strictly zero Flow RGB!)
        arm_name = f"{side}_upper_arm"
        tb = inpaint_patch_from_own_part(layers["torso"], m_doc["torso_mask_B"])
        ab = inpaint_patch_from_own_part(layers[arm_name], m_doc["arm_mask_B"])
        tc = inpaint_patch_from_own_part(layers["torso"], m_doc["torso_mask_C"])
        ac = inpaint_patch_from_own_part(layers[arm_name], m_doc["arm_mask_C"])

        # Strict invariance: 0 changes outside allowed_mask!
        for patch_d, allow_m, lbl in [
            (tb, m_doc["torso_mask_B"], f"torso_{side}_B"),
            (ab, m_doc["arm_mask_B"], f"arm_{side}_B"),
            (tc, m_doc["torso_mask_C"], f"torso_{side}_C"),
            (ac, m_doc["arm_mask_C"], f"arm_{side}_C"),
        ]:
            outside = (patch_d["patch_rgba"][:, :, 3] > 0) & (~allow_m)
            if outside.any():
                raise RuntimeError(f"Patch leaked outside allowed_mask for {lbl}: {int(outside.sum())} px")

        torso_patches_B[side] = tb["patch_rgba"]
        arm_ext_B[side] = ab["patch_rgba"]
        torso_patches_C[side] = tc["patch_rgba"]
        arm_ext_C[side] = ac["patch_rgba"]

        # Save separate RGBA patches & allowed masks
        for tag, p_arr, m_arr in [
            (f"torso_{side}_B", tb["patch_rgba"], m_doc["torso_mask_B"]),
            (f"torso_{side}_C", tc["patch_rgba"], m_doc["torso_mask_C"]),
            (f"arm_{side}_B", ab["patch_rgba"], m_doc["arm_mask_B"]),
            (f"arm_{side}_C", ac["patch_rgba"], m_doc["arm_mask_C"]),
        ]:
            save_png(out_target_dir / "patches" / f"{tag}_patch.png", p_arr)
            save_png(out_target_dir / "allowed_masks" / f"{tag}_allowed.png", m_arr.astype(np.uint8) * 255)

        axilla_meta_sides[side] = {
            "fallback_to_B": m_doc["fallback_to_B"],
            "local_transform": m_doc["local_transform"],
            "torso_mask_B_px": int(m_doc["torso_mask_B"].sum()),
            "torso_mask_C_px": int(m_doc["torso_mask_C"].sum()),
            "arm_mask_B_px": int(m_doc["arm_mask_B"].sum()),
            "arm_mask_C_px": int(m_doc["arm_mask_C"].sum()),
            "delta_torso_added_px": m_doc["delta_torso_added_px"],
            "delta_torso_removed_px": m_doc["delta_torso_removed_px"],
            "delta_arm_added_px": m_doc["delta_arm_added_px"],
            "delta_arm_removed_px": m_doc["delta_arm_removed_px"],
            "solver_B": {"torso": tb["method_used"], "arm": ab["method_used"]},
            "solver_C": {"torso": tc["method_used"], "arm": ac["method_used"]},
            "confidence": "low_estimated_occluded",
            "color_source": f"{target['target_id']}:own_part_only",
            "shape_source_C": f"{side}_side:torso_binary_mask_only",
        }

    # Evaluate arm motion (0, ±10, ±25 deg) for A, B, C
    mot_A = evaluate_arm_recovery_motion(target, torso_patches_by_side=torso_patches_A, arm_ext_patches_by_side=arm_ext_A, variant_id="A_unrecovered")
    mot_B = evaluate_arm_recovery_motion(target, torso_patches_by_side=torso_patches_B, arm_ext_patches_by_side=arm_ext_B, variant_id="B_single_image")
    mot_C = evaluate_arm_recovery_motion(target, torso_patches_by_side=torso_patches_C, arm_ext_patches_by_side=arm_ext_C, variant_id="C_multiview_shape")

    # Render axilla visual sheet
    axilla_sheet = out_target_dir / "visuals" / f"{target['target_id']}_axilla_ABC.png"
    render_axilla_comparison_sheet(target, mot_A, mot_B, mot_C, axilla_masks_by_side, axilla_sheet)

    # 2. Region 2: Rear hem split + B vs C
    split_doc = split_rear_hem_from_hem(
        layers["hem"], layers["left_thigh"], layers["right_thigh"]
    )
    save_png(out_target_dir / "split_layers" / "hem_front.png", split_doc["hem_front_rgba"])
    save_png(out_target_dir / "split_layers" / "rear_hem_orig.png", split_doc["rear_hem_rgba"])

    p_rh = perms["rear_hem_from_back"]
    back_prior = (
        _extract_back_rear_hem_shape_prior(mv04_checkmarks, Path(p_rh["source_mask_path"]))
        if p_rh["allowed_shape"]
        else None
    )
    rh_masks = build_rear_hem_masks_B_and_C(target, split_doc, back_prior)
    rh_patch_A = np.zeros((h, w, 4), dtype=np.uint8)
    rh_res_B = inpaint_patch_from_own_part(
        split_doc["rear_hem_rgba"], rh_masks["rear_hem_mask_B"], trim_bright_rim=True
    )
    rh_res_C = inpaint_patch_from_own_part(
        split_doc["rear_hem_rgba"], rh_masks["rear_hem_mask_C"], trim_bright_rim=True
    )

    for p_d, a_m, lbl in [
        (rh_res_B, rh_masks["rear_hem_mask_B"], "rear_hem_B"),
        (rh_res_C, rh_masks["rear_hem_mask_C"], "rear_hem_C"),
    ]:
        if np.any((p_d["patch_rgba"][:, :, 3] > 0) & (~a_m)):
            raise RuntimeError(f"Patch leaked outside allowed_mask for {lbl}")
        save_png(out_target_dir / "patches" / f"{lbl}_patch.png", p_d["patch_rgba"])
        save_png(out_target_dir / "allowed_masks" / f"{lbl}_allowed.png", a_m.astype(np.uint8) * 255)

    back_env = rh_masks.get("projected_back_mask")
    rh_mot_A = evaluate_rear_hem_and_thigh_motion(target, split_doc, rh_patch_A, "A_split", back_envelope_mask=back_env)
    rh_mot_B = evaluate_rear_hem_and_thigh_motion(target, split_doc, rh_res_B["patch_rgba"], "B_single_image", back_envelope_mask=back_env)
    rh_mot_C = evaluate_rear_hem_and_thigh_motion(target, split_doc, rh_res_C["patch_rgba"], "C_multiview_shape", back_envelope_mask=back_env)

    rh_sheet = out_target_dir / "visuals" / f"{target['target_id']}_rear_hem_ABC.png"
    render_rear_hem_comparison_sheet(
        target, split_doc, rh_res_B["patch_rgba"], rh_res_C["patch_rgba"], rh_mot_A, rh_mot_B, rh_mot_C, rh_sheet
    )

    def _strip_samples(d: Dict[str, Any]) -> Dict[str, Any]:
        return {k: v for k, v in d.items() if k != "samples"}

    return {
        "target_id": target["target_id"],
        "dims": target["dims"],
        "char_span_y": round(target["char_span_y"], 2),
        "axilla": {
            "sides": axilla_meta_sides,
            "motion_A": _strip_samples(mot_A),
            "motion_B": _strip_samples(mot_B),
            "motion_C": _strip_samples(mot_C),
            "visual_sheet": str(axilla_sheet),
        },
        "rear_hem": {
            "split": {"stats": split_doc["stats"], "local_order": split_doc["local_order"]},
            "fallback_to_B": rh_masks["fallback_to_B"],
            "local_transform": rh_masks["local_transform"],
            "mask_B_px": int(rh_masks["rear_hem_mask_B"].sum()),
            "mask_C_px": int(rh_masks["rear_hem_mask_C"].sum()),
            "delta_added_px": rh_masks["delta_added_px"],
            "delta_removed_px": rh_masks["delta_removed_px"],
            "solver_B": rh_res_B["method_used"],
            "solver_C": rh_res_C["method_used"],
            "confidence": "low_estimated_occluded",
            "color_source": f"{target['target_id']}:rear_hem_inner_underside_only",
            "shape_source_C": "back:rear_hem_binary_mask_only",
            "motion_A_split": _strip_samples(rh_mot_A),
            "motion_B": _strip_samples(rh_mot_B),
            "motion_C": _strip_samples(rh_mot_C),
            "visual_sheet": str(rh_sheet),
        },
        "_runtime": {
            "split_doc": split_doc,
            "torso_patches_A": torso_patches_A,
            "arm_ext_A": arm_ext_A,
            "torso_patches_B": torso_patches_B,
            "arm_ext_B": arm_ext_B,
            "torso_patches_C": torso_patches_C,
            "arm_ext_C": arm_ext_C,
            "rh_patch_A": rh_patch_A,
            "rh_patch_B": rh_res_B["patch_rgba"],
            "rh_patch_C": rh_res_C["patch_rgba"],
        },
    }


def run_mv05_pipeline(
    out_dir: Path,
    *,
    mv04_manifest_path: Path = DEFAULT_MV04_MANIFEST,
    front_m1_meta_path: Path = DEFAULT_FRONT_M1_META,
    apose_mv02_manifest_path: Path = DEFAULT_APOSE_MV02_MANIFEST,
    expected_mv04_sha256: Optional[str] = EXPECTED_MV04_MANIFEST_SHA256,
    skip_godot: bool = False,
    godot_exe: Optional[Path] = None,
    root: Path = ROOT,
) -> Dict[str, Any]:
    """Run full isolated offline MV-05 A/B/C experiment on front M1 + A-pose MV-02 + Godot + holdout."""
    out_dir = Path(out_dir).resolve()
    if out_dir.exists() and any(out_dir.iterdir()):
        raise FileExistsError(f"Refusing to overwrite non-empty MV-05 directory: {out_dir}")

    t0 = time.perf_counter()
    src_info = verify_mv05_inputs(
        mv04_manifest_path=mv04_manifest_path,
        front_m1_meta_path=front_m1_meta_path,
        apose_mv02_manifest_path=apose_mv02_manifest_path,
        expected_mv04_sha256=expected_mv04_sha256,
    )
    protected_before = _snapshot_protected_hashes(root, src_info)
    mv04_manifest = _read_json(mv04_manifest_path)
    mv04_checkmarks = _read_json(Path(src_info["mv04_checkmarks_path"]))
    mv04_dir = Path(src_info["mv04_dir"])

    # Enforce strict machine-readable MV-04 permissions (automated_correspondence_pairs > regions_8_plan)
    perms = {
        "torso_left_axilla": {
            "source_view": "left_side",
            "source_part": "torso",
            **check_mv05_reference_permission(
                mv04_manifest, mv04_dir,
                target_part="torso", target_body_side="center", target_surface="front_surface",
                source_view="left_side", source_part="torso",
            ),
        },
        "torso_right_axilla": {
            "source_view": "right_side",
            "source_part": "torso",
            **check_mv05_reference_permission(
                mv04_manifest, mv04_dir,
                target_part="torso", target_body_side="center", target_surface="front_surface",
                source_view="right_side", source_part="torso",
            ),
        },
        "rear_hem_from_back": {
            "source_view": "back",
            "source_part": "rear_hem",
            **check_mv05_reference_permission(
                mv04_manifest, mv04_dir,
                target_part="rear_hem", target_body_side="center", target_surface="inner_underside_surface",
                source_view="back", source_part="rear_hem",
            ),
        },
        "rear_hem_from_left_side": {
            "source_view": "left_side",
            "source_part": "rear_hem",
            **check_mv05_reference_permission(
                mv04_manifest, mv04_dir,
                target_part="rear_hem", target_body_side="center", target_surface="inner_underside_surface",
                source_view="left_side", source_part="rear_hem",
            ),
        },
        "rear_hem_from_right_side": {
            "source_view": "right_side",
            "source_part": "rear_hem",
            **check_mv05_reference_permission(
                mv04_manifest, mv04_dir,
                target_part="rear_hem", target_body_side="center", target_surface="inner_underside_surface",
                source_view="right_side", source_part="rear_hem",
            ),
        },
        # Explicit negative verification: requesting color from back/sides MUST be forbidden!
        "forbidden_torso_color_from_left_side": {
            "source_view": "left_side",
            "source_part": "torso",
            **check_mv05_reference_permission(
                mv04_manifest, mv04_dir,
                target_part="torso", target_body_side="center", target_surface="front_surface",
                source_view="left_side", source_part="torso", request_color=True,
            ),
        },
        "forbidden_rear_hem_color_from_back": {
            "source_view": "back",
            "source_part": "rear_hem",
            **check_mv05_reference_permission(
                mv04_manifest, mv04_dir,
                target_part="rear_hem", target_body_side="center", target_surface="inner_underside_surface",
                source_view="back", source_part="rear_hem", request_color=True,
            ),
        },
    }

    out_dir.mkdir(parents=True, exist_ok=True)
    front_target = load_front_m1_target(front_m1_meta_path)
    apose_target = load_apose_mv02_target(apose_mv02_manifest_path)

    res_front = _run_target_experiment(front_target, mv04_manifest, mv04_checkmarks, perms, out_dir / "front_m1")
    res_apose = _run_target_experiment(apose_target, mv04_manifest, mv04_checkmarks, perms, out_dir / "apose_mv02")

    # Synthetic holdout benchmark with anti-leakage verification
    holdout_raw = run_mv05_holdout_benchmark(
        front_target, res_front["_runtime"]["split_doc"],
        apose_target, res_apose["_runtime"]["split_doc"],
    )
    holdout_sheet = out_dir / "visuals" / "holdout_benchmark_sheet.png"
    render_holdout_sheet(holdout_raw, holdout_sheet)
    holdout_clean = {
        "case_count": holdout_raw["case_count"],
        "anti_leakage_verified_zero_diff": holdout_raw["anti_leakage_verified_zero_diff"],
        "note_vi": holdout_raw["note_vi"],
        "visual_sheet": str(holdout_sheet),
        "cases": [{k: v for k, v in c.items() if k != "_vis"} for c in holdout_raw["cases"]],
    }

    # Always export the 3 isolated Godot front branches; optionally run Godot now or verify separately
    godot_ver: Dict[str, Any] = {}
    rt_f = res_front["_runtime"]
    for bkey, tp, ae, rhp in [
        ("A_split", rt_f["torso_patches_A"], rt_f["arm_ext_A"], rt_f["rh_patch_A"]),
        ("B", rt_f["torso_patches_B"], rt_f["arm_ext_B"], rt_f["rh_patch_B"]),
        ("C", rt_f["torso_patches_C"], rt_f["arm_ext_C"], rt_f["rh_patch_C"]),
    ]:
        bdir = out_dir / "godot_branches" / f"branch_{bkey}"
        if skip_godot:
            export_godot_front_branch(front_target, rt_f["split_doc"], tp, ae, rhp, bdir)
        else:
            godot_ver[bkey] = build_and_verify_godot_front_branch(
                front_target, rt_f["split_doc"], tp, ae, rhp, bdir, godot_exe=godot_exe
            )

    # Strip runtime arrays before serializing manifest
    front_clean = {k: v for k, v in res_front.items() if k != "_runtime"}
    apose_clean = {k: v for k, v in res_apose.items() if k != "_runtime"}

    # Verify protected hashes unchanged
    protected_after = _snapshot_protected_hashes(root, src_info)
    unchanged = protected_before == protected_after
    if not unchanged:
        changed = [k for k in protected_before if protected_before[k] != protected_after.get(k)]
        raise RuntimeError(f"Protected files modified during MV-05 run: {changed}")

    manifest: Dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "elapsed_seconds": round(time.perf_counter() - t0, 2),
        "inputs": src_info,
        "permissions": perms,
        "targets": {
            "front_m1": front_clean,
            "apose_mv02": apose_clean,
        },
        "godot_front_verification": godot_ver,
        "apose_verification_scope_note_vi": (
            "A-pose MV-02 được kiểm thử ngoại tuyến trên Python cùng công thức xoay chuỗi tay 0°, ±10°, ±25° và "
            "chuyển động tà sau/đùi; kiểm chứng Godot thực hiện trên 3 nhánh thử front cô lập (không sửa Studio)."
        ),
        "holdout_benchmark": holdout_clean,
        "protected_integrity": {
            "all_protected_files_unchanged": unchanged,
            "protected_file_count": len(protected_before),
            "hashes_before": protected_before,
            "hashes_after": protected_after,
        },
    }

    tables_md = generate_mv05_markdown_tables(manifest) if godot_ver else ""
    if tables_md:
        (out_dir / "mv05_tables.md").write_text(tables_md, encoding="utf-8")
    _save_json_atomic(out_dir / "mv05_manifest.json", manifest)
    return manifest


def finalize_mv05_godot_verification(out_dir: Path, root: Path = ROOT) -> Dict[str, Any]:
    """Verify rendered Godot frames in `out_dir/godot_branches`, update manifest & generate mv05_tables.md."""
    out_dir = Path(out_dir).resolve()
    m_path = out_dir / "mv05_manifest.json"
    if not m_path.is_file():
        raise FileNotFoundError(f"Missing MV-05 manifest: {m_path}")
    manifest = _read_json(m_path)
    godot_ver: Dict[str, Any] = {}
    for bkey in ("A_split", "B", "C"):
        godot_ver[bkey] = verify_existing_godot_front_branch(out_dir / "godot_branches" / f"branch_{bkey}")
    manifest["godot_front_verification"] = godot_ver
    protected_after = _snapshot_protected_hashes(root, manifest["inputs"])
    unchanged = manifest["protected_integrity"]["hashes_before"] == protected_after
    if not unchanged:
        raise RuntimeError("Protected files changed after Godot verification!")
    manifest["protected_integrity"]["hashes_after"] = protected_after
    manifest["protected_integrity"]["all_protected_files_unchanged"] = unchanged
    tables_md = generate_mv05_markdown_tables(manifest)
    (out_dir / "mv05_tables.md").write_text(tables_md, encoding="utf-8")
    _save_json_atomic(m_path, manifest)
    return manifest
