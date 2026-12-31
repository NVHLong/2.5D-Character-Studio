"""MV-01 · Offline CPU multi-view normalization and alignment module.

Standardizes 5 character views (apose, front, back, left_side, right_side) onto
a common canvas using uniform 2-axis scaling and translation only, preserving
A-pose detail (scale = 1.0) and single-pass resampling directly from source.

No external APIs, no AI inference, no image flipping/rotation, no depth
inference, and no pixel transfer across views.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

SCHEMA_VERSION = "mv01-multiview-align.v1"
PIXEL_COORD_CONVENTION = (
    "pixel_center_integer_index (OpenCV warpAffine: pixel (x, y) is the center "
    "of column x, row y; origin (0, 0) at top-left pixel center; +x right, +y down; "
    "forward: x_dst = s * x_src + tx, y_dst = s * y_src + ty; "
    "inverse: x_src = (x_dst - tx) / s, y_src = (y_dst - ty) / s)"
)

VIEW_ORDER = ("apose", "front", "back", "left_side", "right_side")
SLOT_ORDER = ("front", "back", "left_side", "right_side")
VIEW_LABELS_VI = {
    "apose": "A-pose (Ứng viên MV-02)",
    "front": "Trước (Flow 2×2)",
    "back": "Sau (Flow 2×2)",
    "left_side": "Nghiêng trái (thân trái)",
    "right_side": "Nghiêng phải (thân phải)",
    "ref_front": "Front gốc M1 (fixtures/front.png)",
}

LANDMARK_ORDER = (
    "neck_collar_y",
    "shoulder_y",
    "belt_waist_y",
    "skirt_hem_y",
    "hip_crotch_y",
    "knee_y",
    "boot_cuff_y",
)
LANDMARK_LABELS_VI = {
    "neck_collar_y": "Cổ áo",
    "shoulder_y": "Vai",
    "belt_waist_y": "Thắt lưng",
    "skirt_hem_y": "Mép tà áo",
    "hip_crotch_y": "Hông / đáy quần",
    "knee_y": "Gối (ước lượng)",
    "boot_cuff_y": "Cổ ủng",
}


def sha256_file(path: Path) -> str:
    """Compute exact SHA-256 hex digest of a file on disk."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_array(arr: np.ndarray) -> str:
    """Compute deterministic SHA-256 of an array's raw bytes."""
    return hashlib.sha256(np.ascontiguousarray(arr).tobytes()).hexdigest()


def load_rgb_and_alpha(path: Path) -> Tuple[np.ndarray, Optional[np.ndarray], str]:
    """Load an image via Pillow (safe for Unicode & spaces on Windows)."""
    if not path.exists() or not path.is_file():
        raise FileNotFoundError(f"Missing image file: {path}")
    with Image.open(path) as im:
        orig_mode = im.mode
        rgba = im.convert("RGBA")
        arr = np.asarray(rgba, dtype=np.uint8)
    rgb = arr[:, :, :3].copy()
    has_alpha = orig_mode in ("RGBA", "LA", "PA") or (
        orig_mode == "P" and "transparency" in getattr(im, "info", {})
    )
    alpha = arr[:, :, 3].copy() if has_alpha else None
    return rgb, alpha, orig_mode


def save_png(path: Path, arr: np.ndarray) -> None:
    """Save a uint8 RGB or grayscale numpy array deterministically as PNG."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if arr.ndim == 2:
        im = Image.fromarray(arr.astype(np.uint8), mode="L")
    elif arr.ndim == 3 and arr.shape[2] == 3:
        im = Image.fromarray(arr.astype(np.uint8), mode="RGB")
    elif arr.ndim == 3 and arr.shape[2] == 4:
        im = Image.fromarray(arr.astype(np.uint8), mode="RGBA")
    else:
        raise ValueError(f"Unsupported array shape for PNG: {arr.shape}")
    im.save(path, format="PNG", compress_level=6)


def _load_font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    """Load a Vietnamese-capable TrueType font on Windows with safe fallback."""
    font_dir = Path("C:/Windows/Fonts")
    candidates = (
        ["segoeuib.ttf", "arialbd.ttf", "tahomabd.ttf"]
        if bold
        else ["segoeui.ttf", "arial.ttf", "tahoma.ttf"]
    )
    for fname in candidates:
        fp = font_dir / fname
        if fp.exists():
            try:
                return ImageFont.truetype(str(fp), size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def extract_measurement_mask(
    rgb: np.ndarray,
    alpha: Optional[np.ndarray] = None,
    bg_tol: int = 14,
    inner_gap_tol: int = 8,
    inner_gap_min_area: int = 12,
    keep_near_dist_px: float = 16.0,
    keep_near_min_diff: int = 20,
    min_fg_pixels: int = 400,
) -> Dict[str, Any]:
    """Build a separate binary measurement mask excluding background & watermarks.

    - Uses border-seeded flood-fill from image edges so fine hair tips, fingers,
      boot heels, and skirt hems are never eroded.
    - Preserves enclosed natural background gaps (e.g. between arm and torso)
      where pure background color appears with area >= inner_gap_min_area.
    - Removes distant external marks/watermarks and faint border smudges via
      connected-component distance + contrast filtering.
    """
    h, w = rgb.shape[:2]
    if h < 16 or w < 16:
        raise ValueError(f"Image too small for measurement mask: {w}x{h}")

    border = max(1, min(4, h // 10, w // 10))
    border_mask = np.zeros((h, w), dtype=bool)
    border_mask[:border, :] = True
    border_mask[-border:, :] = True
    border_mask[:, :border] = True
    border_mask[:, -border:] = True

    if alpha is not None and np.any(alpha < 128):
        opaque_border = border_mask & (alpha >= 128)
        if np.any(opaque_border):
            bg_rgb = np.median(rgb[opaque_border], axis=0).astype(np.int16)
        else:
            bg_rgb = np.array([255, 255, 255], dtype=np.int16)
    else:
        bg_rgb = np.median(rgb[border_mask], axis=0).astype(np.int16)

    diff = np.max(np.abs(rgb.astype(np.int16) - bg_rgb.reshape(1, 1, 3)), axis=2)
    bg_cand = diff <= bg_tol
    if alpha is not None:
        bg_cand = bg_cand | (alpha < 128)

    # Border-seeded flood fill to label exterior background
    flood_img = bg_cand.astype(np.uint8)
    visited = np.zeros((h + 2, w + 2), dtype=np.uint8)
    seeds: List[Tuple[int, int]] = []
    for x in range(w):
        if flood_img[0, x] == 1:
            seeds.append((x, 0))
        if flood_img[h - 1, x] == 1:
            seeds.append((x, h - 1))
    for y in range(1, h - 1):
        if flood_img[y, 0] == 1:
            seeds.append((0, y))
        if flood_img[y, w - 1] == 1:
            seeds.append((w - 1, y))

    for sx, sy in seeds:
        if visited[sy + 1, sx + 1] == 0:
            cv2.floodFill(flood_img, visited, (sx, sy), 2, flags=4)

    exterior_bg = flood_img == 2
    fg_raw = ~exterior_bg
    if alpha is not None:
        fg_raw = fg_raw & (alpha >= 128)

    # Preserve genuine enclosed natural background gaps (e.g., closed arm/waist loop)
    enclosed_gap_pixels = 0
    if np.all(bg_rgb >= 240):
        inner_bg_cand = fg_raw & (diff <= inner_gap_tol) & np.all(rgb >= 245, axis=2)
    else:
        inner_bg_cand = fg_raw & (diff <= inner_gap_tol)
    if np.any(inner_bg_cand):
        n_gap, gap_lbl, gap_stats, _ = cv2.connectedComponentsWithStats(
            inner_bg_cand.astype(np.uint8), connectivity=4
        )
        for gid in range(1, n_gap):
            area = int(gap_stats[gid, cv2.CC_STAT_AREA])
            if area >= inner_gap_min_area:
                fg_raw[gap_lbl == gid] = False
                enclosed_gap_pixels += area

    n_lbl, lbl, stats, _ = cv2.connectedComponentsWithStats(
        fg_raw.astype(np.uint8), connectivity=8
    )
    if n_lbl <= 1:
        raise ValueError("Blank or empty image: no foreground character pixels detected.")

    areas = stats[1:, cv2.CC_STAT_AREA]
    main_id = 1 + int(np.argmax(areas))
    main_area = int(stats[main_id, cv2.CC_STAT_AREA])
    if main_area < min_fg_pixels:
        raise ValueError(
            f"Blank or near-empty image: largest foreground component is only "
            f"{main_area} px (< {min_fg_pixels} px)."
        )

    main_mask = (lbl == main_id).astype(np.uint8)
    dist_to_main = cv2.distanceTransform(1 - main_mask, cv2.DIST_L2, 5)

    clean_mask = main_mask.copy()
    removed_boxes: List[Dict[str, Any]] = []
    removed_pixels = 0
    kept_aux_components = 0

    for cid in range(1, n_lbl):
        if cid == main_id:
            continue
        comp_area = int(stats[cid, cv2.CC_STAT_AREA])
        comp_bool = lbl == cid
        min_d = float(dist_to_main[comp_bool].min())
        max_df = int(diff[comp_bool].max())
        if min_d <= keep_near_dist_px and max_df >= keep_near_min_diff:
            clean_mask[comp_bool] = 1
            kept_aux_components += 1
        else:
            x0 = int(stats[cid, cv2.CC_STAT_LEFT])
            y0 = int(stats[cid, cv2.CC_STAT_TOP])
            cw = int(stats[cid, cv2.CC_STAT_WIDTH])
            ch = int(stats[cid, cv2.CC_STAT_HEIGHT])
            removed_pixels += comp_area
            removed_boxes.append(
                {
                    "bbox_xywh": [x0, y0, cw, ch],
                    "area_px": comp_area,
                    "min_dist_to_main_px": round(min_d, 2),
                    "max_bg_diff": max_df,
                }
            )

    # Also detect faint sub-threshold external marks/watermarks (diff in [4..bg_tol])
    # purely for audit logging so external watermarks are documented transparently.
    faint_external = exterior_bg & (diff >= 4)
    faint_watermark_pixels = int(np.sum(faint_external))

    return {
        "mask": (clean_mask * 255).astype(np.uint8),
        "bg_rgb": [int(bg_rgb[0]), int(bg_rgb[1]), int(bg_rgb[2])],
        "fg_pixels": int(np.sum(clean_mask)),
        "main_component_pixels": main_area,
        "kept_near_components": kept_aux_components,
        "enclosed_gap_pixels": enclosed_gap_pixels,
        "removed_noise_components": len(removed_boxes),
        "removed_noise_pixels": removed_pixels,
        "removed_noise_boxes": removed_boxes,
        "faint_exterior_watermark_pixels": faint_watermark_pixels,
    }


def _row_runs(row_bool: np.ndarray) -> List[Tuple[int, int]]:
    """Return inclusive (x_start, x_end) foreground runs in a boolean 1D row."""
    idx = np.where(row_bool)[0]
    if len(idx) == 0:
        return []
    breaks = np.where(np.diff(idx) > 1)[0]
    starts = np.concatenate(([idx[0]], idx[breaks + 1]))
    ends = np.concatenate((idx[breaks], [idx[-1]]))
    return [(int(s), int(e)) for s, e in zip(starts, ends)]


def measure_alignment_anchors(mask: np.ndarray) -> Dict[str, Any]:
    """Measure bbox, crown_top_y, foot_bottom_y, and stable torso_axis_x.

    torso_axis_x is derived strictly from the central head/neck band (6%..14%)
    and central torso/waist run (28%..45%, choosing the central torso run rather
    than arm spans), NEVER from hand/arm midpoint.
    """
    m = mask > 0
    ys, xs = np.where(m)
    if len(ys) == 0:
        raise ValueError("Measurement mask is empty.")

    x_min, x_max = int(xs.min()), int(xs.max())
    y_min, y_max = int(ys.min()), int(ys.max())
    width = x_max - x_min + 1
    height = y_max - y_min + 1
    span_y = float(y_max - y_min)
    if span_y < 20.0:
        raise ValueError(f"Character silhouette height too small: {span_y} px")

    # 1. Head/neck band (6%..14% height): pick longest run per row
    head_centers: List[float] = []
    for y in range(y_min + int(round(0.06 * span_y)), y_min + int(round(0.14 * span_y)) + 1):
        runs = _row_runs(m[y])
        if runs:
            best = max(runs, key=lambda r: r[1] - r[0])
            head_centers.append(0.5 * (best[0] + best[1]))
    if not head_centers:
        head_centers.append(0.5 * (x_min + x_max))
    head_axis_x = float(np.median(head_centers))

    # 2. Core torso/waist band (28%..45% height): pick widest run closest to head_axis_x
    # so detached arms/hands on A-pose or asymmetric poses never pull the axis!
    waist_centers: List[float] = []
    for y in range(y_min + int(round(0.28 * span_y)), y_min + int(round(0.45 * span_y)) + 1):
        runs = _row_runs(m[y])
        if not runs:
            continue
        if len(runs) == 1:
            r = runs[0]
            waist_centers.append(0.5 * (r[0] + r[1]))
        else:
            # Prefer a run that brackets head_axis_x, else closest wide run to head_axis_x
            covering = [r for r in runs if r[0] <= head_axis_x <= r[1]]
            if covering:
                r = max(covering, key=lambda r: r[1] - r[0])
            else:
                r = min(runs, key=lambda r: abs(0.5 * (r[0] + r[1]) - head_axis_x))
            waist_centers.append(0.5 * (r[0] + r[1]))
    if not waist_centers:
        waist_centers.append(head_axis_x)
    waist_axis_x = float(np.median(waist_centers))

    torso_axis_x = 0.5 * (head_axis_x + waist_axis_x)

    return {
        "bbox_xyxy": [x_min, y_min, x_max, y_max],
        "bbox_xywh": [x_min, y_min, width, height],
        "crown_top_y": float(y_min),
        "foot_bottom_y": float(y_max),
        "span_y": span_y,
        "char_width_px": width,
        "char_height_px": height,
        "head_axis_x": round(head_axis_x, 3),
        "waist_axis_x": round(waist_axis_x, 3),
        "torso_axis_x": round(torso_axis_x, 3),
        "bbox_center_x": round(0.5 * (x_min + x_max), 3),
        "axis_method": "mean(median_head_neck_6_14pct, median_central_torso_run_28_45pct)",
    }


def check_view_orientation(
    view_id: str, mask: np.ndarray, anchors: Dict[str, Any]
) -> Dict[str, Any]:
    """Verify anatomical side-view facing orientation without flipping images.

    Convention (`character_body_visible_side`):
    - `left_side`: character's LEFT body side is visible -> character faces viewer LEFT (-X)
      (nose, chest, and boot toes protrude toward -X).
    - `right_side`: character's RIGHT body side is visible -> character faces viewer RIGHT (+X)
      (nose, chest, and boot toes protrude toward +X).
    - `apose`, `front`, `back`, `ref_front`: frontal/rear orthographic views.
    """
    m = mask > 0
    y0 = int(anchors["crown_top_y"])
    span = float(anchors["span_y"])
    axis = float(anchors["torso_axis_x"])

    # Compute ankle/lower-shin center (82%..88%) as stable local reference for boot toe direction
    ankle_cs: List[float] = []
    for y in range(y0 + int(round(0.82 * span)), min(m.shape[0], y0 + int(round(0.88 * span)) + 1)):
        xs = np.where(m[y])[0]
        if len(xs):
            ankle_cs.append(0.5 * (float(xs[0]) + float(xs[-1])))
    ankle_x = float(np.median(ankle_cs)) if ankle_cs else axis

    # Boot toe box (96%..99.5%): toes protrude strongly in facing direction relative to ankle_x
    toe_l_vals: List[float] = []
    toe_r_vals: List[float] = []
    for y in range(y0 + int(round(0.96 * span)), min(m.shape[0], y0 + int(round(0.995 * span)) + 1)):
        xs = np.where(m[y])[0]
        if len(xs):
            toe_l_vals.append(ankle_x - float(xs[0]))
            toe_r_vals.append(float(xs[-1]) - ankle_x)
    toe_l = float(np.max(toe_l_vals)) if toe_l_vals else 0.0
    toe_r = float(np.max(toe_r_vals)) if toe_r_vals else 0.0
    toe_asym = toe_r - toe_l  # > 0 means toes point viewer-right (+X); < 0 means viewer-left (-X)

    # Upper chest/bust band (22%..30%) relative to waist/torso axis
    ch_l_vals: List[float] = []
    ch_r_vals: List[float] = []
    for y in range(y0 + int(round(0.22 * span)), min(m.shape[0], y0 + int(round(0.30 * span)) + 1)):
        xs = np.where(m[y])[0]
        if len(xs):
            ch_l_vals.append(axis - float(xs[0]))
            ch_r_vals.append(float(xs[-1]) - axis)
    ch_l = float(np.median(ch_l_vals)) if ch_l_vals else 0.0
    ch_r = float(np.median(ch_r_vals)) if ch_r_vals else 0.0
    chest_asym = ch_r - ch_l  # > 0 means chest faces viewer-right (+X); < 0 means viewer-left (-X)

    combined = 0.65 * toe_asym + 0.35 * chest_asym
    threshold = max(2.0, 0.006 * span)

    if combined > threshold:
        detected = "viewer_right"
    elif combined < -threshold:
        detected = "viewer_left"
    else:
        detected = "centered_frontal_or_back"

    if view_id == "left_side":
        expected = "viewer_left"
        consistent = detected == "viewer_left"
    elif view_id == "right_side":
        expected = "viewer_right"
        consistent = detected == "viewer_right"
    else:
        expected = "centered_frontal_or_back"
        consistent = True  # frontal/back views can have mild asymmetric hair/pose

    return {
        "view_id": view_id,
        "convention": "character_body_visible_side",
        "expected_facing": expected,
        "detected_facing": detected,
        "consistent": bool(consistent),
        "toe_asym_px": round(toe_asym, 2),
        "chest_asym_px": round(chest_asym, 2),
        "combined_asym_px": round(combined, 2),
        "flipped": False,
    }


def validate_and_load_inputs(
    apose_path: Path,
    bundle_json_path: Path,
    sheet_path: Optional[Path] = None,
    ref_front_path: Optional[Path] = None,
    strict_sheet_match: bool = True,
) -> Dict[str, Any]:
    """Validate file integrity, SHA-256, dims, slot mapping, and 2x2 quadrant match."""
    apose_path = Path(apose_path)
    bundle_json_path = Path(bundle_json_path)
    sheet_path = Path(sheet_path) if sheet_path is not None else None
    ref_front_path = Path(ref_front_path) if ref_front_path is not None else None

    if not apose_path.exists():
        raise FileNotFoundError(f"Missing A-pose file: {apose_path}")
    if not bundle_json_path.exists():
        raise FileNotFoundError(f"Missing four_views.json: {bundle_json_path}")

    with open(bundle_json_path, "r", encoding="utf-8") as f:
        bundle = json.load(f)

    if bundle.get("schema_version") != "studio-four-views.v1":
        raise ValueError(
            f"Unsupported bundle schema_version: {bundle.get('schema_version')!r}"
        )
    if bundle.get("left_right_convention") != "character_body_visible_side":
        raise ValueError(
            f"Unsupported left_right_convention: {bundle.get('left_right_convention')!r}"
        )

    bundle_dir = bundle_json_path.parent
    slots_by_id: Dict[str, Dict[str, Any]] = {}
    for s in bundle.get("slots", []):
        sid = s.get("slot_id")
        if sid in slots_by_id:
            raise ValueError(f"Duplicate slot_id in four_views.json: {sid}")
        slots_by_id[sid] = s

    missing_slots = [sid for sid in SLOT_ORDER if sid not in slots_by_id]
    if missing_slots:
        raise ValueError(f"Missing required slots in four_views.json: {missing_slots}")

    images: Dict[str, Dict[str, Any]] = {}
    source_hashes: Dict[str, str] = {}

    # Load A-pose
    ap_rgb, ap_alpha, ap_mode = load_rgb_and_alpha(apose_path)
    ap_sha = sha256_file(apose_path)
    source_hashes[str(apose_path)] = ap_sha
    images["apose"] = {
        "path": str(apose_path),
        "file_sha256": ap_sha,
        "rgb_sha256": sha256_array(ap_rgb),
        "dims": [int(ap_rgb.shape[1]), int(ap_rgb.shape[0])],
        "orig_mode": ap_mode,
        "rgb": ap_rgb,
        "alpha": ap_alpha,
    }

    # Load 4 turnaround slots from bundle
    for sid in SLOT_ORDER:
        slot = slots_by_id[sid]
        if slot.get("status") != "assigned":
            raise ValueError(f"Slot {sid!r} is not assigned (status={slot.get('status')!r}).")
        rel_path = slot.get("rel_path")
        if not rel_path:
            raise ValueError(f"Slot {sid!r} has empty rel_path.")
        sp = bundle_dir / rel_path
        if not sp.exists():
            raise FileNotFoundError(f"Slot {sid!r} image not found: {sp}")
        s_rgb, s_alpha, s_mode = load_rgb_and_alpha(sp)
        s_sha = sha256_file(sp)
        expected_sha = slot.get("file_sha256")
        if expected_sha and s_sha != expected_sha:
            raise ValueError(
                f"SHA-256 mismatch for slot {sid!r} ({sp}): expected {expected_sha}, got {s_sha}."
            )
        expected_dims = slot.get("dims")
        actual_dims = [int(s_rgb.shape[1]), int(s_rgb.shape[0])]
        if expected_dims and list(expected_dims) != actual_dims:
            raise ValueError(
                f"Dimension mismatch for slot {sid!r}: expected {expected_dims}, got {actual_dims}."
            )
        source_hashes[str(sp)] = s_sha
        images[sid] = {
            "path": str(sp),
            "rel_path": rel_path,
            "file_sha256": s_sha,
            "rgb_sha256": sha256_array(s_rgb),
            "bundle_content_sha256": slot.get("content_sha256"),
            "dims": actual_dims,
            "orig_mode": s_mode,
            "rgb": s_rgb,
            "alpha": s_alpha,
        }

    source_hashes[str(bundle_json_path)] = sha256_file(bundle_json_path)

    # Cross-check 4 slots against 2x2 source sheet if supplied
    sheet_check: Dict[str, Any] = {"checked": False}
    if sheet_path is not None:
        if not sheet_path.exists():
            raise FileNotFoundError(f"Missing 2x2 sheet file: {sheet_path}")
        sh_rgb, _, sh_mode = load_rgb_and_alpha(sheet_path)
        sh_sha = sha256_file(sheet_path)
        source_hashes[str(sheet_path)] = sh_sha
        sh_h, sh_w = sh_rgb.shape[:2]
        if sh_w % 2 != 0 or sh_h % 2 != 0:
            raise ValueError(f"2x2 sheet dimensions must be even, got {sh_w}x{sh_h}.")
        qw, qh = sh_w // 2, sh_h // 2
        quads = {
            "front": sh_rgb[0:qh, 0:qw],
            "back": sh_rgb[0:qh, qw:sh_w],
            "left_side": sh_rgb[qh:sh_h, 0:qw],
            "right_side": sh_rgb[qh:sh_h, qw:sh_w],
        }
        quad_matches: Dict[str, Any] = {}
        for sid in SLOT_ORDER:
            slot_rgb = images[sid]["rgb"]
            expected_q = quads[sid]
            if slot_rgb.shape != expected_q.shape:
                raise ValueError(
                    f"Slot {sid!r} shape {slot_rgb.shape[:2]} does not match "
                    f"sheet quadrant shape {expected_q.shape[:2]}."
                )
            diff_px = int(np.sum(np.any(slot_rgb != expected_q, axis=2)))
            exact = diff_px == 0
            matched_other = None
            if not exact:
                for other_sid, other_q in quads.items():
                    if other_sid != sid and np.array_equal(slot_rgb, other_q):
                        matched_other = other_sid
                        break
                if strict_sheet_match:
                    hint = (
                        f" (matches quadrant {matched_other!r} instead — swapped slot files!)"
                        if matched_other
                        else ""
                    )
                    raise ValueError(
                        f"Slot {sid!r} RGB pixels do not match its 2x2 sheet quadrant "
                        f"({diff_px} differing pixels){hint}."
                    )
            quad_matches[sid] = {
                "exact_rgb_match": exact,
                "differing_pixels": diff_px,
                "matched_other_quadrant": matched_other,
            }
        sheet_check = {
            "checked": True,
            "path": str(sheet_path),
            "file_sha256": sh_sha,
            "dims": [sh_w, sh_h],
            "orig_mode": sh_mode,
            "quadrant_matches": quad_matches,
        }

    # Optional canonical reference front (separate, NEVER replaces Flow front)
    ref_front_info: Optional[Dict[str, Any]] = None
    if ref_front_path is not None:
        if not ref_front_path.exists():
            raise FileNotFoundError(f"Missing reference front file: {ref_front_path}")
        rf_rgb, rf_alpha, rf_mode = load_rgb_and_alpha(ref_front_path)
        rf_sha = sha256_file(ref_front_path)
        source_hashes[str(ref_front_path)] = rf_sha
        ref_front_info = {
            "path": str(ref_front_path),
            "file_sha256": rf_sha,
            "rgb_sha256": sha256_array(rf_rgb),
            "dims": [int(rf_rgb.shape[1]), int(rf_rgb.shape[0])],
            "orig_mode": rf_mode,
            "rgb": rf_rgb,
            "alpha": rf_alpha,
        }

    return {
        "bundle_path": str(bundle_json_path),
        "bundle_version_id": bundle.get("version_id"),
        "left_right_convention": bundle.get("left_right_convention"),
        "views": images,
        "sheet_check": sheet_check,
        "ref_front": ref_front_info,
        "source_hashes_before": source_hashes,
    }


def transform_point_fwd(tf: Dict[str, Any], x: float, y: float) -> Tuple[float, float]:
    """Map source pixel-center (x, y) to common-canvas pixel-center (x', y')."""
    s = float(tf["scale"])
    tx = float(tf["tx"])
    ty = float(tf["ty"])
    return (s * x + tx, s * y + ty)


def transform_point_inv(tf: Dict[str, Any], x_dst: float, y_dst: float) -> Tuple[float, float]:
    """Map common-canvas pixel-center (x', y') back to source pixel-center (x, y)."""
    s = float(tf["scale"])
    tx = float(tf["tx"])
    ty = float(tf["ty"])
    return ((x_dst - tx) / s, (y_dst - ty) / s)


def compute_common_canvas_and_transforms(
    view_anchors: Dict[str, Dict[str, Any]],
    anchor_view: str = "apose",
    min_margin_x: int = 128,
    min_margin_y: int = 96,
) -> Tuple[Dict[str, Any], Dict[str, Dict[str, Any]]]:
    """Compute common canvas and uniform similarity transforms for all views.

    - Prioritizes preserving `anchor_view` (apose) detail at exact scale = 1.0.
    - Only uniform 2-axis scaling + translation (no rotation, no flip, no stretch).
    """
    target_span_y = float(view_anchors[anchor_view]["span_y"])

    # Preliminary scales to compute generous margins around widest pose (A-pose)
    scales: Dict[str, float] = {}
    max_left = 0.0
    max_right = 0.0
    for vid, anc in view_anchors.items():
        s = 1.0 if vid == anchor_view else (target_span_y / float(anc["span_y"]))
        scales[vid] = s
        x0, _, x1, _ = anc["bbox_xyxy"]
        axis = float(anc["torso_axis_x"])
        max_left = max(max_left, s * (axis - x0))
        max_right = max(max_right, s * (x1 - axis))

    half_req_w = math.ceil(max(max_left, max_right) + min_margin_x)
    raw_w = 2 * half_req_w
    raw_h = math.ceil(target_span_y + 1.0 + 2 * min_margin_y)

    # Round canvas up to clean multiple of 64 (gives 1024x1600 for standard 2688x1512 A-pose)
    canvas_w = int(math.ceil(raw_w / 64.0) * 64)
    canvas_h = int(math.ceil(raw_h / 64.0) * 64)

    target_center_x = float(canvas_w // 2)
    target_top_y = float(round((canvas_h - target_span_y - 1.0) / 2.0))
    target_foot_y = target_top_y + target_span_y

    canvas = {
        "width": canvas_w,
        "height": canvas_h,
        "anchor_view": anchor_view,
        "target_center_x": target_center_x,
        "target_top_y": target_top_y,
        "target_foot_y": target_foot_y,
        "target_span_y": target_span_y,
        "pixel_coord_convention": PIXEL_COORD_CONVENTION,
    }

    transforms: Dict[str, Dict[str, Any]] = {}
    for vid, anc in view_anchors.items():
        s = scales[vid]
        tx = target_center_x - s * float(anc["torso_axis_x"])
        ty = target_top_y - s * float(anc["crown_top_y"])

        x0, y0, x1, y1 = anc["bbox_xyxy"]
        dx0 = s * x0 + tx
        dy0 = s * y0 + ty
        dx1 = s * x1 + tx
        dy1 = s * y1 + ty

        margins = {
            "left_px": round(dx0, 3),
            "top_px": round(dy0, 3),
            "right_px": round((canvas_w - 1) - dx1, 3),
            "bottom_px": round((canvas_h - 1) - dy1, 3),
        }
        clipped = any(v < 0.0 for v in margins.values())

        tf: Dict[str, Any] = {
            "scale": s,
            "scale_x": s,
            "scale_y": s,
            "tx": tx,
            "ty": ty,
            "rotation_deg": 0.0,
            "flipped": False,
            "uniform_scale": True,
            "upscaled": bool(s > 1.001),
            "downscaled": bool(s < 0.999),
            "resampling_mode": "single_pass_cv2_warpAffine_INTER_LANCZOS4",
            "mask_resampling_mode": "single_pass_cv2_warpAffine_INTER_NEAREST",
            "forward_matrix_2x3": [[s, 0.0, tx], [0.0, s, ty]],
            "inverse_matrix_2x3": [[1.0 / s, 0.0, -tx / s], [0.0, 1.0 / s, -ty / s]],
            "projected_bbox_xyxy": [round(dx0, 3), round(dy0, 3), round(dx1, 3), round(dy1, 3)],
            "margins_px": margins,
            "clipped": clipped,
        }

        # Verify exact forward/inverse roundtrip on 7 test points
        test_pts = [
            (float(x0), float(y0)),
            (float(x1), float(y0)),
            (float(x0), float(y1)),
            (float(x1), float(y1)),
            (float(anc["torso_axis_x"]), float(anc["crown_top_y"])),
            (float(anc["torso_axis_x"]), float(anc["foot_bottom_y"])),
            (float(anc["torso_axis_x"]), 0.5 * (float(y0) + float(y1))),
        ]
        max_err = 0.0
        for px, py in test_pts:
            qx, qy = transform_point_fwd(tf, px, py)
            rx, ry = transform_point_inv(tf, qx, qy)
            max_err = max(max_err, math.hypot(rx - px, ry - py))
        tf["roundtrip_max_error_px"] = max_err
        transforms[vid] = tf

    return canvas, transforms


def resample_view_single_pass(
    rgb: np.ndarray,
    mask: np.ndarray,
    bg_rgb: Sequence[int],
    tf: Dict[str, Any],
    canvas: Dict[str, Any],
) -> Tuple[np.ndarray, np.ndarray, Dict[str, Any]]:
    """Resample RGB image and binary mask in a single pass directly from source."""
    cw, ch = int(canvas["width"]), int(canvas["height"])
    m_fwd = np.array(tf["forward_matrix_2x3"], dtype=np.float64)
    bg_tuple = (int(bg_rgb[0]), int(bg_rgb[1]), int(bg_rgb[2]))

    aligned_rgb = cv2.warpAffine(
        rgb,
        m_fwd,
        (cw, ch),
        flags=cv2.INTER_LANCZOS4,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=bg_tuple,
    )
    aligned_mask = cv2.warpAffine(
        mask,
        m_fwd,
        (cw, ch),
        flags=cv2.INTER_NEAREST,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=0,
    )
    aligned_mask = np.where(aligned_mask > 127, 255, 0).astype(np.uint8)

    border_touch = int(
        np.sum(aligned_mask[0, :] > 0)
        + np.sum(aligned_mask[-1, :] > 0)
        + np.sum(aligned_mask[:, 0] > 0)
        + np.sum(aligned_mask[:, -1] > 0)
    )
    ys, xs = np.where(aligned_mask > 0)
    actual_bbox = (
        [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]
        if len(ys) > 0
        else None
    )

    stats = {
        "aligned_bbox_xyxy": actual_bbox,
        "border_touch_pixels": border_touch,
        "zero_clipping_verified": bool(border_touch == 0 and not tf["clipped"]),
        "aligned_fg_pixels": int(np.sum(aligned_mask > 0)),
    }
    return aligned_rgb, aligned_mask, stats


def _detect_color_masks(rgb: np.ndarray, mask: np.ndarray) -> Dict[str, np.ndarray]:
    """Compute HSV color bands for character garments (teal tunic, brown leather, gold trim)."""
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    H, S, V = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]
    fg = mask > 0

    # Teal/jade fabric tunic
    teal = fg & (H >= 75) & (H <= 112) & (S >= 30) & (V >= 35)
    # Warm brown leather (belt & boots)
    brown = fg & (H >= 6) & (H <= 26) & (S >= 40) & (V >= 35) & (V <= 185)
    # Gold/ochre embroidery & buckle trim
    gold = fg & (H >= 15) & (H <= 36) & (S >= 50) & (V >= 110)
    return {"teal": teal, "brown": brown, "gold": gold}


def measure_independent_landmarks(
    view_id: str,
    rgb: np.ndarray,
    mask: np.ndarray,
    anchors: Dict[str, Any],
    manual_overrides: Optional[Dict[str, float]] = None,
) -> Dict[str, Any]:
    """Measure independent anatomical/garment landmarks (distinct from alignment anchors).

    Explicitly tags each landmark with status:
    - `measured`: directly detected from silhouette/garment edge
    - `estimated`: heuristic silhouette estimate (e.g. knee in dark uniform tights)
    - `manual_annotated`: provided via external landmarks config
    - `not_measurable_occluded`: occluded in this view (e.g. crotch in side/back views)
    """
    m = mask > 0
    y0 = int(anchors["crown_top_y"])
    span = float(anchors["span_y"])
    axis = float(anchors["torso_axis_x"])
    h_img, w_img = m.shape[:2]

    colors = _detect_color_masks(rgb, mask)
    teal = colors["teal"]
    brown = colors["brown"]
    gold = colors["gold"]

    # Central torso column mask (around torso_axis_x) to avoid arm sleeves/bracers
    col_half_w = max(8, int(round(0.11 * span)))
    cx0 = max(0, int(round(axis - col_half_w)))
    cx1 = min(w_img, int(round(axis + col_half_w)) + 1)
    central_col = np.zeros_like(m)
    central_col[:, cx0:cx1] = True

    def _entry(
        y_val: Optional[float],
        status: str,
        method: str,
        note_vi: str,
    ) -> Dict[str, Any]:
        if y_val is None:
            return {
                "y_src": None,
                "pct_height": None,
                "status": status,
                "method": method,
                "note_vi": note_vi,
            }
        pct = ((y_val - y0) / span) * 100.0
        return {
            "y_src": round(float(y_val), 3),
            "pct_height": round(float(pct), 3),
            "status": status,
            "method": method,
            "note_vi": note_vi,
        }

    landmarks: Dict[str, Dict[str, Any]] = {}

    # 1. neck_collar_y (measured from top edge of teal tunic collar in central band 8%..23%)
    ry0 = max(0, y0 + int(round(0.08 * span)))
    ry1 = min(h_img, y0 + int(round(0.23 * span)))
    ys_collar = np.where(teal[ry0:ry1] & central_col[ry0:ry1])[0]
    if len(ys_collar) >= 10:
        y_collar = float(ry0 + np.percentile(ys_collar, 3))
        landmarks["neck_collar_y"] = _entry(
            y_collar,
            "measured",
            "color_band_teal_collar_top_p3",
            "Đo trực tiếp từ mép trên cổ áo xanh ngọc vùng trục giữa.",
        )
    else:
        landmarks["neck_collar_y"] = _entry(
            None,
            "not_measurable_occluded",
            "color_band_teal_collar_top_p3",
            "Không đủ pixel cổ áo xanh ngọc trong vùng cổ.",
        )

    # 2. shoulder_y
    if view_id in ("left_side", "right_side"):
        # In side profile, arms hang flush along the torso; lateral shoulder step is not visible.
        # Estimate shoulder cap top from top of outer sleeve / collar-to-shoulder transition.
        sy0 = max(0, y0 + int(round(0.14 * span)))
        sy1 = min(h_img, y0 + int(round(0.22 * span)))
        ys_sh = np.where(teal[sy0:sy1])[0]
        if len(ys_sh) >= 15:
            y_sh = float(sy0 + np.percentile(ys_sh, 18))
            landmarks["shoulder_y"] = _entry(
                y_sh,
                "estimated",
                "profile_upper_sleeve_teal_p18",
                "Ước lượng đỉnh vai trên góc nghiêng (không có bước nhảy bề rộng vai ngang như góc chính diện).",
            )
        else:
            landmarks["shoulder_y"] = _entry(
                None,
                "not_measurable_occluded",
                "profile_upper_sleeve_teal_p18",
                "Đỉnh vai bị che/không phân tách rõ ở góc nghiêng.",
            )
    else:
        # Frontal / back: find neck narrowest row (11%..17%), then first row below where
        # silhouette width expands past 1.45 * neck_min_w (or max positive width slope).
        ny0 = max(0, y0 + int(round(0.11 * span)))
        ny1 = min(h_img, y0 + int(round(0.175 * span)))
        neck_widths = []
        for y in range(ny0, ny1):
            xs = np.where(m[y])[0]
            if len(xs):
                neck_widths.append((y, int(xs[-1] - xs[0] + 1)))
        if neck_widths:
            neck_y, neck_w = min(neck_widths, key=lambda t: t[1])
            sy_end = min(h_img, y0 + int(round(0.24 * span)))
            y_sh_found = None
            for y in range(neck_y + 1, sy_end):
                xs = np.where(m[y])[0]
                if len(xs) and (xs[-1] - xs[0] + 1) >= neck_w * 1.75:
                    y_sh_found = float(y)
                    break
            if y_sh_found is not None:
                landmarks["shoulder_y"] = _entry(
                    y_sh_found,
                    "measured",
                    "silhouette_width_jump_1.75x_neck",
                    "Đo từ hàng đường bao đầu tiên mở rộng ≥1,75× bề rộng cổ ngay dưới eo cổ.",
                )
            else:
                landmarks["shoulder_y"] = _entry(
                    None,
                    "not_measurable_occluded",
                    "silhouette_width_jump_1.75x_neck",
                    "Không phát hiện bước mở rộng vai rõ rệt.",
                )
        else:
            landmarks["shoulder_y"] = _entry(
                None,
                "not_measurable_occluded",
                "silhouette_width_jump_1.48x_neck",
                "Không xác định được eo cổ.",
            )

    # 3. belt_waist_y (measured from warm brown leather belt in central torso 30%..46%)
    by0 = max(0, y0 + int(round(0.30 * span)))
    by1 = min(h_img, y0 + int(round(0.46 * span)))
    ys_belt = np.where(brown[by0:by1] & central_col[by0:by1])[0]
    belt_thickness_px = None
    if len(ys_belt) >= 15:
        y_belt = float(by0 + np.median(ys_belt))
        belt_thickness_px = float(np.percentile(ys_belt, 90) - np.percentile(ys_belt, 10))
        landmarks["belt_waist_y"] = _entry(
            y_belt,
            "measured",
            "color_band_brown_belt_median",
            "Đo trực tiếp từ trung vị dải thắt lưng da nâu trên trục thân giữa.",
        )
    else:
        landmarks["belt_waist_y"] = _entry(
            None,
            "not_measurable_occluded",
            "color_band_brown_belt_median",
            "Không đủ pixel thắt lưng da nâu vùng eo.",
        )

    # 4. skirt_hem_y (measured from bottom edge of teal tunic hem 46%..65%)
    hy0 = max(0, y0 + int(round(0.46 * span)))
    hy1 = min(h_img, y0 + int(round(0.65 * span)))
    ys_hem = np.where(teal[hy0:hy1] & central_col[hy0:hy1])[0]
    if len(ys_hem) < 15:
        ys_hem = np.where(teal[hy0:hy1])[0]
    if len(ys_hem) >= 15:
        y_hem = float(hy0 + np.percentile(ys_hem, 96))
        landmarks["skirt_hem_y"] = _entry(
            y_hem,
            "measured",
            "color_band_teal_hem_p96",
            "Đo trực tiếp từ mép dưới (p96) tà áo xanh ngọc.",
        )
    else:
        landmarks["skirt_hem_y"] = _entry(
            None,
            "not_measurable_occluded",
            "color_band_teal_hem_p96",
            "Không phát hiện rõ mép dưới tà áo xanh ngọc.",
        )

    # 5. hip_crotch_y
    if view_id in ("left_side", "right_side"):
        landmarks["hip_crotch_y"] = _entry(
            None,
            "not_measurable_occluded",
            "inner_thigh_split",
            "Chưa đo được (bị che): hai chân chồng lên nhau ở góc nhìn nghiêng.",
        )
    elif view_id == "back":
        landmarks["hip_crotch_y"] = _entry(
            None,
            "not_measurable_occluded",
            "inner_thigh_split",
            "Chưa đo được (bị che): tà áo sau che kín vị trí tách hai đùi.",
        )
    else:
        cy0 = max(0, y0 + int(round(0.48 * span)))
        cy1 = min(h_img, y0 + int(round(0.67 * span)))
        mid_c0 = max(0, int(round(axis - 0.04 * span)))
        mid_c1 = min(w_img - 1, int(round(axis + 0.04 * span)))
        y_crotch = None
        for y in range(cy0, cy1):
            # Require a genuine background gap strictly inside the central midline band
            mid_gaps = np.where(~m[y, mid_c0 : mid_c1 + 1])[0] + mid_c0
            if len(mid_gaps) == 0:
                continue
            gx = float(np.median(mid_gaps))
            runs = _row_runs(m[y])
            leg_runs = [r for r in runs if (r[1] - r[0] + 1) >= max(4, int(0.015 * span))]
            has_left_leg = any(
                r[1] <= gx and r[1] >= axis - 0.14 * span for r in leg_runs
            )
            has_right_leg = any(
                r[0] >= gx and r[0] <= axis + 0.14 * span for r in leg_runs
            )
            if has_left_leg and has_right_leg:
                y_crotch = float(y)
                break
        if y_crotch is not None:
            landmarks["hip_crotch_y"] = _entry(
                y_crotch,
                "measured",
                "silhouette_inner_thigh_split",
                "Đo trực tiếp từ hàng đầu tiên tách khe giữa hai đùi quanh trục thân.",
            )
        else:
            landmarks["hip_crotch_y"] = _entry(
                None,
                "not_measurable_occluded",
                "silhouette_inner_thigh_split",
                "Không thấy khe tách hai đùi (bị tà áo che hoặc hai chân khép sát).",
            )

    # 6. knee_y
    if view_id in ("left_side", "right_side"):
        landmarks["knee_y"] = _entry(
            None,
            "not_measurable_occluded",
            "single_leg_width_taper",
            "Chưa đo được (bị che): quần tối màu đồng nhất và hai chân chồng nhau ở góc nghiêng.",
        )
    else:
        ky0 = max(0, y0 + int(round(0.63 * span)))
        ky1 = min(h_img, y0 + int(round(0.75 * span)))
        leg_widths: List[Tuple[int, float]] = []
        for y in range(ky0, ky1):
            runs = [r for r in _row_runs(m[y]) if (r[1] - r[0] + 1) >= max(4, int(0.015 * span))]
            if len(runs) >= 2:
                # Average width of the two legs
                avg_w = 0.5 * ((runs[0][1] - runs[0][0] + 1) + (runs[-1][1] - runs[-1][0] + 1))
                leg_widths.append((y, avg_w))
        if len(leg_widths) >= 5:
            # Smooth leg width profile with edge padding (avoid zero-padding boundary drop)
            wy = np.array([t[0] for t in leg_widths], dtype=np.float64)
            ww = np.array([t[1] for t in leg_widths], dtype=np.float64)
            k = min(9, len(ww) | 1)
            pad_k = k // 2
            kernel = np.ones(k) / k
            ww_smooth = np.convolve(np.pad(ww, pad_k, mode="edge"), kernel, mode="valid")
            idx_min = int(np.argmin(ww_smooth))
            y_knee = float(wy[idx_min])
            landmarks["knee_y"] = _entry(
                y_knee,
                "estimated",
                "single_leg_width_taper_63_75pct",
                "Ước lượng vị trí gối từ điểm thắt mảnh ống chân (63%–75% chiều cao; quần tối màu không có ranh giới màu khớp gối).",
            )
        else:
            landmarks["knee_y"] = _entry(
                None,
                "not_measurable_occluded",
                "single_leg_width_taper_63_75pct",
                "Không tách được hai ống chân ở vùng gối.",
            )

    # 7. boot_cuff_y (measured from top edge of warm brown boots 75%..89%)
    ay0 = max(0, y0 + int(round(0.75 * span)))
    ay1 = min(h_img, y0 + int(round(0.89 * span)))
    ys_boot = np.where(brown[ay0:ay1])[0]
    if len(ys_boot) >= 15:
        y_boot = float(ay0 + np.percentile(ys_boot, 3))
        landmarks["boot_cuff_y"] = _entry(
            y_boot,
            "measured",
            "color_band_brown_boot_top_p3",
            "Đo trực tiếp từ mép trên (p3) cổ ủng da nâu.",
        )
    else:
        landmarks["boot_cuff_y"] = _entry(
            None,
            "not_measurable_occluded",
            "color_band_brown_boot_top_p3",
            "Không phát hiện rõ mép trên cổ ủng da nâu.",
        )

    # Apply optional manual landmark overrides
    if manual_overrides:
        for lm_name, lm_y in manual_overrides.items():
            if lm_name in LANDMARK_ORDER and lm_y is not None:
                landmarks[lm_name] = _entry(
                    float(lm_y),
                    "manual_annotated",
                    "external_landmarks_config",
                    "Mốc đánh dấu thủ công từ tệp cấu hình (--landmarks-config).",
                )

    # Supplementary silhouette & garment descriptors (for reference comparison)
    def _band_width_pct(f0: float, f1: float, central_only: bool = False) -> Optional[float]:
        ws: List[int] = []
        for y in range(max(0, y0 + int(round(f0 * span))), min(h_img, y0 + int(round(f1 * span)) + 1)):
            runs = _row_runs(m[y])
            if not runs:
                continue
            if central_only and len(runs) > 1:
                covering = [r for r in runs if r[0] <= axis <= r[1]]
                r = max(covering, key=lambda r: r[1] - r[0]) if covering else runs[0]
                ws.append(r[1] - r[0] + 1)
            else:
                ws.append(runs[-1][1] - runs[0][0] + 1)
        if not ws:
            return None
        return round(float(np.median(ws)) / span * 100.0, 2)

    tunic_zone = np.zeros_like(m)
    tz0 = max(0, y0 + int(round(0.16 * span)))
    tz1 = min(h_img, y0 + int(round(0.60 * span)))
    tunic_zone[tz0:tz1, :] = True
    tunic_teal_px = int(np.sum(teal & tunic_zone))
    tunic_gold_px = int(np.sum(gold & tunic_zone))
    tunic_fg_px = max(1, int(np.sum(m & tunic_zone)))
    teal_rgb_median = (
        [int(v) for v in np.median(rgb[teal & tunic_zone], axis=0)]
        if tunic_teal_px > 20
        else None
    )

    descriptors = {
        "overall_width_to_height_pct": round(float(anchors["char_width_px"]) / span * 100.0, 2),
        "head_width_pct_height": _band_width_pct(0.06, 0.12),
        "shoulder_span_pct_height": _band_width_pct(0.18, 0.21),
        "waist_torso_width_pct_height": _band_width_pct(0.35, 0.40, central_only=True),
        "belt_thickness_pct_height": (
            round(belt_thickness_px / span * 100.0, 2) if belt_thickness_px is not None else None
        ),
        "tunic_teal_rgb_median": teal_rgb_median,
        "tunic_gold_coverage_pct_of_tunic_zone": round(tunic_gold_px / tunic_fg_px * 100.0, 2),
    }

    return {"landmarks": landmarks, "descriptors": descriptors}


def compute_before_after_deviations(
    view_records: Dict[str, Dict[str, Any]],
    canvas: Dict[str, Any],
    ref_record: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Compute before/after alignment deviations on anchors and independent landmarks."""
    target_span = float(canvas["target_span_y"])

    # 1. Anchor alignment check (crown_top_y, foot_bottom_y, torso_axis_x, span_y)
    anchor_keys = ("crown_top_y", "foot_bottom_y", "torso_axis_x", "span_y")
    anchor_check: Dict[str, Any] = {}
    for k in anchor_keys:
        raw_vals = {vid: float(view_records[vid]["anchors"][k]) for vid in VIEW_ORDER}
        if k == "crown_top_y":
            aligned_vals = {
                vid: transform_point_fwd(view_records[vid]["transform"], 0.0, raw_vals[vid])[1]
                for vid in VIEW_ORDER
            }
        elif k == "foot_bottom_y":
            aligned_vals = {
                vid: transform_point_fwd(view_records[vid]["transform"], 0.0, raw_vals[vid])[1]
                for vid in VIEW_ORDER
            }
        elif k == "torso_axis_x":
            aligned_vals = {
                vid: transform_point_fwd(view_records[vid]["transform"], raw_vals[vid], 0.0)[0]
                for vid in VIEW_ORDER
            }
        else:
            aligned_vals = {
                vid: raw_vals[vid] * float(view_records[vid]["transform"]["scale"])
                for vid in VIEW_ORDER
            }
        raw_spread = max(raw_vals.values()) - min(raw_vals.values())
        aligned_spread = max(aligned_vals.values()) - min(aligned_vals.values())
        anchor_check[k] = {
            "before_raw_px": {vid: round(v, 3) for vid, v in raw_vals.items()},
            "before_spread_px": round(raw_spread, 3),
            "after_canvas_px": {vid: round(v, 6) for vid, v in aligned_vals.items()},
            "after_spread_px": round(aligned_spread, 6),
            "after_spread_pct_height": round(aligned_spread / target_span * 100.0, 6),
        }

    # 2. Independent landmark deviations (before raw px vs after common-canvas px & % height)
    lm_summary: Dict[str, Any] = {}
    for lm in LANDMARK_ORDER:
        per_view: Dict[str, Any] = {}
        raw_valid: Dict[str, float] = {}
        aligned_valid: Dict[str, float] = {}
        measured_only_aligned: Dict[str, float] = {}
        occluded_views: List[str] = []
        statuses: Dict[str, str] = {}

        for vid in VIEW_ORDER:
            entry = view_records[vid]["landmarks"][lm]
            st = entry["status"]
            statuses[vid] = st
            y_src = entry["y_src"]
            if y_src is None or st == "not_measurable_occluded":
                occluded_views.append(vid)
                per_view[vid] = {
                    "status": st,
                    "y_src_px": None,
                    "y_aligned_px": None,
                    "pct_height": None,
                    "note_vi": entry["note_vi"],
                }
            else:
                y_dst = transform_point_fwd(view_records[vid]["transform"], 0.0, float(y_src))[1]
                raw_valid[vid] = float(y_src)
                aligned_valid[vid] = float(y_dst)
                if st in ("measured", "manual_annotated"):
                    measured_only_aligned[vid] = float(y_dst)
                per_view[vid] = {
                    "status": st,
                    "y_src_px": round(float(y_src), 3),
                    "y_aligned_px": round(float(y_dst), 3),
                    "pct_height": entry["pct_height"],
                    "note_vi": entry["note_vi"],
                }

        def _pair(a: str, b: str) -> Optional[Dict[str, Any]]:
            if a not in raw_valid or b not in raw_valid:
                return None
            before_d = abs(raw_valid[a] - raw_valid[b])
            after_signed = aligned_valid[a] - aligned_valid[b]
            after_d = abs(after_signed)
            return {
                "before_raw_abs_px": round(before_d, 2),
                "after_canvas_signed_px": round(after_signed, 2),
                "after_canvas_abs_px": round(after_d, 2),
                "after_pct_height": round(after_d / target_span * 100.0, 2),
            }

        spread_before_px = (
            round(max(raw_valid.values()) - min(raw_valid.values()), 2)
            if len(raw_valid) >= 2
            else None
        )
        spread_after_px = (
            round(max(aligned_valid.values()) - min(aligned_valid.values()), 2)
            if len(aligned_valid) >= 2
            else None
        )
        spread_after_pct = (
            round(spread_after_px / target_span * 100.0, 2)
            if spread_after_px is not None
            else None
        )
        measured_spread_px = (
            round(max(measured_only_aligned.values()) - min(measured_only_aligned.values()), 2)
            if len(measured_only_aligned) >= 2
            else None
        )
        measured_spread_pct = (
            round(measured_spread_px / target_span * 100.0, 2)
            if measured_spread_px is not None
            else None
        )

        lm_summary[lm] = {
            "label_vi": LANDMARK_LABELS_VI[lm],
            "per_view": per_view,
            "occluded_views": occluded_views,
            "all_valid_before_spread_px": spread_before_px,
            "all_valid_after_spread_px": spread_after_px,
            "all_valid_after_spread_pct_height": spread_after_pct,
            "measured_only_after_spread_px": measured_spread_px,
            "measured_only_after_spread_pct_height": measured_spread_pct,
            "pairs": {
                "apose_minus_front": _pair("apose", "front"),
                "front_minus_back": _pair("front", "back"),
                "left_side_minus_right_side": _pair("left_side", "right_side"),
            },
        }

    # 3. Separate reference comparison against fixtures/front.png
    ref_comparison: Optional[Dict[str, Any]] = None
    if ref_record is not None:
        ref_lm = ref_record["landmarks"]
        ref_anc = ref_record["anchors"]
        ref_scale = target_span / float(ref_anc["span_y"])
        ref_tx = float(canvas["target_center_x"]) - ref_scale * float(ref_anc["torso_axis_x"])
        ref_ty = float(canvas["target_top_y"]) - ref_scale * float(ref_anc["crown_top_y"])
        ref_tf = {"scale": ref_scale, "tx": ref_tx, "ty": ref_ty}

        lm_vs_ref: Dict[str, Any] = {}
        for lm in LANDMARK_ORDER:
            r_entry = ref_lm[lm]
            r_y = r_entry["y_src"]
            if r_y is None:
                continue
            r_dst = transform_point_fwd(ref_tf, 0.0, float(r_y))[1]
            row_cmp: Dict[str, Any] = {
                "ref_status": r_entry["status"],
                "ref_pct_height": r_entry["pct_height"],
                "ref_common_y_px": round(r_dst, 2),
            }
            for target_vid in ("front", "apose"):
                t_entry = view_records[target_vid]["landmarks"][lm]
                if t_entry["y_src"] is not None:
                    t_dst = transform_point_fwd(
                        view_records[target_vid]["transform"], 0.0, float(t_entry["y_src"])
                    )[1]
                    diff_px = t_dst - r_dst
                    row_cmp[f"{target_vid}_minus_ref_px"] = round(diff_px, 2)
                    row_cmp[f"{target_vid}_minus_ref_pct_height"] = round(
                        diff_px / target_span * 100.0, 2
                    )
                else:
                    row_cmp[f"{target_vid}_minus_ref_px"] = None
                    row_cmp[f"{target_vid}_minus_ref_pct_height"] = None
            lm_vs_ref[lm] = row_cmp

        ref_comparison = {
            "reference_role": "canonical_identity_and_proportion_reference_only_not_replacing_flow_front",
            "ref_path": ref_record["path"],
            "ref_file_sha256": ref_record["file_sha256"],
            "ref_dims": ref_record["dims"],
            "ref_scale_to_common_height": round(ref_scale, 4),
            "ref_upscaled_for_visual_only": bool(ref_scale > 1.001),
            "ref_descriptors": ref_record["descriptors"],
            "flow_front_descriptors": view_records["front"]["descriptors"],
            "flow_apose_descriptors": view_records["apose"]["descriptors"],
            "landmarks_vs_ref": lm_vs_ref,
        }

    return {
        "alignment_anchors_sanity_check": anchor_check,
        "independent_landmarks": lm_summary,
        "reference_comparison": ref_comparison,
    }


def _draw_dashed_line(
    draw: ImageDraw.ImageDraw,
    p0: Tuple[int, int],
    p1: Tuple[int, int],
    color: Tuple[int, int, int],
    dash: int = 12,
    gap: int = 8,
    width: int = 2,
) -> None:
    x0, y0 = p0
    x1, y1 = p1
    length = math.hypot(x1 - x0, y1 - y0)
    if length < 1:
        return
    dx = (x1 - x0) / length
    dy = (y1 - y0) / length
    pos = 0.0
    while pos < length:
        end = min(length, pos + dash)
        draw.line(
            [
                (int(round(x0 + dx * pos)), int(round(y0 + dy * pos))),
                (int(round(x0 + dx * end)), int(round(y0 + dy * end))),
            ],
            fill=color,
            width=width,
        )
        pos += dash + gap


def render_comparison_sheet(
    aligned_images: Dict[str, np.ndarray],
    view_records: Dict[str, Dict[str, Any]],
    canvas: Dict[str, Any],
    out_path: Path,
) -> None:
    """Render 5 aligned views side-by-side at identical scale with guide lines."""
    cw, ch = int(canvas["width"]), int(canvas["height"])
    # Display at 0.5x scale for crisp readable sheet (512x800 per panel -> ~2660x960)
    disp_scale = 0.5
    pw = int(round(cw * disp_scale))
    ph = int(round(ch * disp_scale))
    header_h = 92
    footer_h = 74
    margin_l = 175
    margin_r = 24
    gap_x = 12

    total_w = margin_l + len(VIEW_ORDER) * pw + (len(VIEW_ORDER) - 1) * gap_x + margin_r
    total_h = header_h + ph + footer_h

    sheet = Image.new("RGB", (total_w, total_h), (246, 247, 250))
    draw = ImageDraw.Draw(sheet)
    f_title = _load_font(22, bold=True)
    f_sub = _load_font(15, bold=False)
    f_badge = _load_font(14, bold=True)
    f_lbl = _load_font(13, bold=True)
    f_small = _load_font(13, bold=False)

    draw.text(
        (24, 14),
        "MV-01 · Bảng đối chiếu 5 góc chuẩn hóa cùng tỷ lệ (giữ chi tiết A-pose 1,00× · nội suy một lần)",
        fill=(22, 28, 40),
        font=f_title,
    )
    draw.text(
        (24, 44),
        f"Canvas chung: {cw}×{ch} px | Đỉnh tóc y={canvas['target_top_y']:.0f}, Đường chân y={canvas['target_foot_y']:.0f}, Trục thân x={canvas['target_center_x']:.0f} | Chỉ tịnh tiến + co giãn đồng nhất, không lật/xoay",
        fill=(75, 85, 100),
        font=f_sub,
    )

    # Paste 5 panels
    panel_xs: Dict[str, int] = {}
    for idx, vid in enumerate(VIEW_ORDER):
        px = margin_l + idx * (pw + gap_x)
        panel_xs[vid] = px
        panel_img = Image.fromarray(aligned_images[vid], mode="RGB").resize(
            (pw, ph), Image.Resampling.LANCZOS
        )
        sheet.paste(panel_img, (px, header_h))
        draw.rectangle([px, header_h, px + pw - 1, header_h + ph - 1], outline=(185, 192, 205), width=2)

        # Vertical torso axis
        axis_x = px + int(round(canvas["target_center_x"] * disp_scale))
        _draw_dashed_line(
            draw, (axis_x, header_h), (axis_x, header_h + ph - 1), color=(65, 130, 225), dash=8, gap=6, width=1
        )

        # Header badge per view
        tf = view_records[vid]["transform"]
        s = float(tf["scale"])
        badge_txt = f"{VIEW_LABELS_VI[vid]} [{s:.2f}×]" + (" [PHÓNG LỚN]" if tf["upscaled"] else " [GỐC 1:1]")
        badge_color = (180, 90, 15) if tf["upscaled"] else (20, 125, 65)
        draw.text((px + 6, header_h - 24), badge_txt, fill=badge_color, font=f_badge)

    # Horizontal anchor guide lines across all panels
    anchor_guides = [
        ("Đỉnh tóc (neo)", float(canvas["target_top_y"]), (35, 135, 70)),
        ("Đường chân (neo)", float(canvas["target_foot_y"]), (35, 135, 70)),
    ]
    x_line_start = margin_l - 8
    x_line_end = total_w - margin_r
    for label, cy, col in anchor_guides:
        sy = header_h + int(round(cy * disp_scale))
        _draw_dashed_line(draw, (x_line_start, sy), (x_line_end, sy), color=col, dash=10, gap=6, width=2)
        draw.text((14, sy - 9), label, fill=col, font=f_lbl)

    # Independent landmark reference lines (drawn from apose baseline + per-panel markers)
    guide_specs = [
        ("neck_collar_y", "Cổ áo", (145, 75, 185), -14),
        ("shoulder_y", "Vai", (35, 110, 200), 2),
        ("belt_waist_y", "Thắt lưng", (210, 85, 25), -8),
        ("hip_crotch_y", "Hông/đáy quần", (195, 45, 95), -14),
        ("skirt_hem_y", "Mép tà áo", (15, 145, 140), 2),
        ("boot_cuff_y", "Cổ ủng", (145, 90, 40), -8),
    ]
    for lm_key, lm_vi, col, y_lbl_off in guide_specs:
        ap_y_src = view_records["apose"]["landmarks"][lm_key]["y_src"]
        if ap_y_src is not None:
            ap_y_dst = transform_point_fwd(view_records["apose"]["transform"], 0.0, float(ap_y_src))[1]
            sy_ref = header_h + int(round(ap_y_dst * disp_scale))
            _draw_dashed_line(draw, (x_line_start, sy_ref), (x_line_end, sy_ref), color=col, dash=4, gap=8, width=1)
            draw.text((14, sy_ref + y_lbl_off), f"{lm_vi} (độc lập)", fill=col, font=f_lbl)

        for vid in VIEW_ORDER:
            entry = view_records[vid]["landmarks"][lm_key]
            px = panel_xs[vid]
            if entry["y_src"] is not None:
                yd = transform_point_fwd(view_records[vid]["transform"], 0.0, float(entry["y_src"]))[1]
                sy = header_h + int(round(yd * disp_scale))
                w_line = 3 if entry["status"] == "measured" else 2
                draw.line([(px + 12, sy), (px + pw - 12, sy)], fill=col, width=w_line)
                tag = f"{entry['pct_height']:.1f}%" + ("*" if entry["status"] == "estimated" else "")
                # Place Cổ áo & Hông tags on the left edge, Vai & Mép tà on the right edge so close tags never collide!
                if lm_key in ("neck_collar_y", "hip_crotch_y"):
                    draw.rectangle([px + 8, sy - 15, px + 62, sy - 1], fill=(255, 255, 255))
                    draw.text((px + 12, sy - 15), tag, fill=col, font=f_small)
                else:
                    draw.rectangle([px + pw - 62, sy - 15, px + pw - 6, sy - 1], fill=(255, 255, 255))
                    draw.text((px + pw - 58, sy - 15), tag, fill=col, font=f_small)

    draw.text(
        (24, header_h + ph + 16),
        "Ghi chú: Nét đậm trong từng khung = mốc độc lập đo được trên chính góc đó (% chiều cao). Dấu (*) = ước lượng. Mốc bị che (VD: hông/đáy quần trên Sau & Nghiêng) không vẽ.",
        fill=(60, 70, 85),
        font=f_small,
    )
    draw.text(
        (24, header_h + ph + 40),
        "Đường đứt dọc xanh dương = trục thân ổn định (torso_axis_x). Đường đứt ngang mảnh = vị trí mốc A-pose để soi sai lệch giữa các góc.",
        fill=(60, 70, 85),
        font=f_small,
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, format="PNG", compress_level=6)


def render_overlay_front_vs_apose(
    aligned_front: np.ndarray,
    aligned_apose: np.ndarray,
    view_records: Dict[str, Dict[str, Any]],
    deviations: Dict[str, Any],
    canvas: Dict[str, Any],
    out_path: Path,
) -> None:
    """Render semi-transparent overlay of aligned Flow front vs A-pose."""
    cw, ch = int(canvas["width"]), int(canvas["height"])
    disp_scale = 0.6
    pw = int(round(cw * disp_scale))
    ph = int(round(ch * disp_scale))

    # Panel 1: 50/50 semi-transparent blend
    blend_50 = (0.5 * aligned_front.astype(np.float32) + 0.5 * aligned_apose.astype(np.float32)).astype(np.uint8)

    # Panel 2: Color-coded tint overlay (Flow front = Red/Magenta, A-pose = Cyan/Teal, overlap = gray/natural)
    gf = cv2.cvtColor(aligned_front, cv2.COLOR_RGB2GRAY).astype(np.float32)
    ga = cv2.cvtColor(aligned_apose, cv2.COLOR_RGB2GRAY).astype(np.float32)
    tint = np.zeros_like(aligned_front, dtype=np.uint8)
    # White stays white; dark in front only -> cyan tint removed -> reddish; dark in apose only -> cyan
    tint[:, :, 0] = np.clip(ga * 0.85 + 255 * 0.15, 0, 255).astype(np.uint8)  # front darker -> lower G/B -> warm red
    tint[:, :, 1] = np.clip(gf * 0.85 + 255 * 0.15, 0, 255).astype(np.uint8)  # apose darker -> lower R -> cyan
    tint[:, :, 2] = np.clip(0.5 * (gf + ga) * 0.85 + 255 * 0.15, 0, 255).astype(np.uint8)
    # Actually cleaner standard anaglyph: R = apose_gray, G = front_gray, B = front_gray
    # Where both white -> (255,255,255); where both dark -> dark gray;
    # Where ONLY front is dark (apose white) -> R=255, G=dark, B=dark -> RED (Flow front)!
    # Where ONLY apose is dark (front white) -> R=dark, G=255, B=255 -> CYAN (A-pose)!
    tint[:, :, 0] = ga.astype(np.uint8)
    tint[:, :, 1] = gf.astype(np.uint8)
    tint[:, :, 2] = gf.astype(np.uint8)

    header_h = 84
    footer_h = 96
    gap_x = 18
    pad = 24
    total_w = pad * 2 + pw * 2 + gap_x
    total_h = header_h + ph + footer_h

    out = Image.new("RGB", (total_w, total_h), (246, 247, 250))
    draw = ImageDraw.Draw(out)
    f_title = _load_font(20, bold=True)
    f_sub = _load_font(14, bold=False)
    f_badge = _load_font(15, bold=True)
    f_small = _load_font(13, bold=True)

    draw.text(
        (pad, 14),
        "MV-01 · Ảnh chồng bán trong suốt: Flow chính diện (front) vs A-pose (cùng canvas chung)",
        fill=(22, 28, 40),
        font=f_title,
    )
    draw.text(
        (pad, 42),
        "Chú ý: Không ép khớp hai tư thế; cánh tay A-pose mở rộng tự nhiên, thân và chân đối chiếu theo trục thân + đỉnh tóc + đường chân.",
        fill=(75, 85, 100),
        font=f_sub,
    )

    p1_x = pad
    p2_x = pad + pw + gap_x
    out.paste(Image.fromarray(blend_50).resize((pw, ph), Image.Resampling.LANCZOS), (p1_x, header_h))
    out.paste(Image.fromarray(tint).resize((pw, ph), Image.Resampling.LANCZOS), (p2_x, header_h))
    draw.rectangle([p1_x, header_h, p1_x + pw - 1, header_h + ph - 1], outline=(180, 188, 200), width=2)
    draw.rectangle([p2_x, header_h, p2_x + pw - 1, header_h + ph - 1], outline=(180, 188, 200), width=2)

    draw.text((p1_x + 8, header_h - 24), "Chồng bán trong suốt 50% / 50%", fill=(35, 45, 65), font=f_badge)
    draw.text(
        (p2_x + 8, header_h - 24),
        "Tách màu sai lệch: Đỏ = Flow front · Xanh lơ = A-pose · Xám đậm = trùng khớp",
        fill=(35, 45, 65),
        font=f_badge,
    )

    # Draw torso axis and key landmark lines with delta labels on Panel 1
    axis_x1 = p1_x + int(round(canvas["target_center_x"] * disp_scale))
    axis_x2 = p2_x + int(round(canvas["target_center_x"] * disp_scale))
    _draw_dashed_line(draw, (axis_x1, header_h), (axis_x1, header_h + ph - 1), (65, 130, 225), 8, 6, 1)
    _draw_dashed_line(draw, (axis_x2, header_h), (axis_x2, header_h + ph - 1), (65, 130, 225), 8, 6, 1)

    key_lms = [
        ("shoulder_y", "Vai", (35, 110, 200)),
        ("belt_waist_y", "Thắt lưng", (215, 80, 20)),
        ("skirt_hem_y", "Mép tà", (15, 145, 140)),
        ("hip_crotch_y", "Hông/đáy", (195, 45, 95)),
        ("boot_cuff_y", "Cổ ủng", (145, 90, 40)),
    ]
    summary_parts: List[str] = []
    for lm_key, lm_vi, col in key_lms:
        pair = deviations["independent_landmarks"][lm_key]["pairs"]["apose_minus_front"]
        ap_src = view_records["apose"]["landmarks"][lm_key]["y_src"]
        fr_src = view_records["front"]["landmarks"][lm_key]["y_src"]
        if ap_src is not None and fr_src is not None and pair is not None:
            ya = transform_point_fwd(view_records["apose"]["transform"], 0.0, float(ap_src))[1]
            yf = transform_point_fwd(view_records["front"]["transform"], 0.0, float(fr_src))[1]
            sya = header_h + int(round(ya * disp_scale))
            syf = header_h + int(round(yf * disp_scale))
            draw.line([(p1_x + 12, sya), (p1_x + 110, sya)], fill=(0, 155, 175), width=2)
            draw.line([(p1_x + pw - 110, syf), (p1_x + pw - 12, syf)], fill=(205, 45, 45), width=2)
            txt = f"{lm_vi}: Δ={pair['after_canvas_signed_px']:+.1f} px ({pair['after_pct_height']:.2f}%)"
            draw.rectangle([p1_x + 10, sya - 17, p1_x + 215, sya - 1], fill=(255, 255, 255))
            draw.text((p1_x + 14, sya - 16), txt, fill=col, font=f_small)
            summary_parts.append(f"{lm_vi}: {pair['after_canvas_abs_px']:.1f}px ({pair['after_pct_height']:.2f}%)")

    draw.text(
        (pad, header_h + ph + 16),
        "Sai lệch sau căn chỉnh (A-pose trừ Flow front, dấu + = mốc A-pose thấp hơn): " + " | ".join(summary_parts[:3]),
        fill=(45, 55, 70),
        font=f_sub,
    )
    if len(summary_parts) > 3:
        draw.text(
            (pad, header_h + ph + 42),
            "Tiếp: " + " | ".join(summary_parts[3:]) + "  (Đỉnh tóc & đường chân đã căn về cùng khung; tỷ lệ thân trên A-pose hơi thấp hơn ~2,5% chiều cao.)",
            fill=(45, 55, 70),
            font=f_sub,
        )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out.save(out_path, format="PNG", compress_level=6)


def render_compare_vs_ref_front(
    ref_record: Dict[str, Any],
    aligned_front: np.ndarray,
    aligned_apose: np.ndarray,
    view_records: Dict[str, Dict[str, Any]],
    deviations: Dict[str, Any],
    canvas: Dict[str, Any],
    out_path: Path,
) -> None:
    """Render 3-way comparison at identical character height: ref_front vs Flow front vs Flow A-pose."""
    cw, ch = int(canvas["width"]), int(canvas["height"])
    target_span = float(canvas["target_span_y"])

    # Resample ref_front onto identical common canvas purely for side-by-side proportion review
    ref_anc = ref_record["anchors"]
    ref_s = target_span / float(ref_anc["span_y"])
    ref_tx = float(canvas["target_center_x"]) - ref_s * float(ref_anc["torso_axis_x"])
    ref_ty = float(canvas["target_top_y"]) - ref_s * float(ref_anc["crown_top_y"])
    ref_tf = {
        "scale": ref_s,
        "tx": ref_tx,
        "ty": ref_ty,
        "forward_matrix_2x3": [[ref_s, 0.0, ref_tx], [0.0, ref_s, ref_ty]],
        "clipped": False,
    }
    aligned_ref, _, _ = resample_view_single_pass(
        ref_record["rgb"], ref_record["mask"], ref_record["bg_rgb"], ref_tf, canvas
    )

    disp_scale = 0.52
    pw = int(round(cw * disp_scale))
    ph = int(round(ch * disp_scale))
    header_h = 92
    footer_h = 104
    margin_l = 165
    margin_r = 24
    gap_x = 16

    panels = [
        ("ref_front", f"Front gốc M1 (chuẩn đối chiếu · {ref_s:.2f}× phóng xem)", aligned_ref, ref_record, ref_tf),
        ("front", f"Flow front (ô chính diện · {view_records['front']['transform']['scale']:.2f}×)", aligned_front, view_records["front"], view_records["front"]["transform"]),
        ("apose", f"Flow A-pose (ứng viên MV-02 · {view_records['apose']['transform']['scale']:.2f}× gốc)", aligned_apose, view_records["apose"], view_records["apose"]["transform"]),
    ]

    total_w = margin_l + len(panels) * pw + (len(panels) - 1) * gap_x + margin_r
    total_h = header_h + ph + footer_h

    sheet = Image.new("RGB", (total_w, total_h), (246, 247, 250))
    draw = ImageDraw.Draw(sheet)
    f_title = _load_font(21, bold=True)
    f_sub = _load_font(14, bold=False)
    f_badge = _load_font(14, bold=True)
    f_lbl = _load_font(13, bold=True)
    f_small = _load_font(13, bold=False)

    draw.text(
        (24, 14),
        "MV-01 · Đối chiếu nhận dạng & tỷ lệ với front gốc M1 (fixtures/front.png)",
        fill=(22, 28, 40),
        font=f_title,
    )
    draw.text(
        (24, 44),
        "Lưu ý: fixtures/front.png (349×887) chỉ dùng làm chuẩn đối chiếu nhận dạng & tỷ lệ, KHÔNG thay thế ảnh chính diện Flow trong bộ 5 góc.",
        fill=(75, 85, 100),
        font=f_sub,
    )

    panel_xs: List[int] = []
    for idx, (pid, title_txt, arr, rec, tf) in enumerate(panels):
        px = margin_l + idx * (pw + gap_x)
        panel_xs.append(px)
        sheet.paste(Image.fromarray(arr).resize((pw, ph), Image.Resampling.LANCZOS), (px, header_h))
        draw.rectangle([px, header_h, px + pw - 1, header_h + ph - 1], outline=(180, 188, 200), width=2)
        col = (30, 95, 175) if pid == "ref_front" else ((180, 90, 15) if pid == "front" else (20, 125, 65))
        draw.text((px + 6, header_h - 24), title_txt, fill=col, font=f_badge)
        axis_x = px + int(round(canvas["target_center_x"] * disp_scale))
        _draw_dashed_line(draw, (axis_x, header_h), (axis_x, header_h + ph - 1), (65, 130, 225), 8, 6, 1)

    # Guide lines based on ref_front
    ref_guides = [
        ("neck_collar_y", "Cổ áo", (145, 75, 185), -14),
        ("shoulder_y", "Vai", (35, 110, 200), 2),
        ("belt_waist_y", "Thắt lưng", (210, 85, 25), -8),
        ("hip_crotch_y", "Hông/đáy", (195, 45, 95), -14),
        ("skirt_hem_y", "Mép tà áo", (15, 145, 140), 2),
        ("boot_cuff_y", "Cổ ủng", (145, 90, 40), -8),
    ]
    for lm_key, lm_vi, col, y_lbl_off in ref_guides:
        r_src = ref_record["landmarks"][lm_key]["y_src"]
        if r_src is not None:
            r_dst = transform_point_fwd(ref_tf, 0.0, float(r_src))[1]
            sy_ref = header_h + int(round(r_dst * disp_scale))
            _draw_dashed_line(draw, (margin_l - 8, sy_ref), (total_w - margin_r, sy_ref), col, 5, 6, 1)
            draw.text((14, sy_ref + y_lbl_off), f"{lm_vi} (gốc)", fill=col, font=f_lbl)

        for idx, (pid, _, _, rec, tf) in enumerate(panels):
            px = panel_xs[idx]
            entry = rec["landmarks"][lm_key]
            if entry["y_src"] is not None:
                yd = transform_point_fwd(tf, 0.0, float(entry["y_src"]))[1]
                sy = header_h + int(round(yd * disp_scale))
                draw.line([(px + 14, sy), (px + pw - 14, sy)], fill=col, width=2)
                tag = f"{entry['pct_height']:.1f}%"
                if lm_key in ("neck_collar_y", "hip_crotch_y"):
                    draw.rectangle([px + 10, sy - 15, px + 60, sy - 1], fill=(255, 255, 255))
                    draw.text((px + 13, sy - 15), tag, fill=col, font=f_small)
                else:
                    draw.rectangle([px + pw - 60, sy - 15, px + pw - 8, sy - 1], fill=(255, 255, 255))
                    draw.text((px + pw - 56, sy - 15), tag, fill=col, font=f_small)

    rc = deviations["reference_comparison"]
    rf_d = rc["ref_descriptors"]
    ff_d = rc["flow_front_descriptors"]
    fa_d = rc["flow_apose_descriptors"]
    draw.text(
        (24, header_h + ph + 16),
        (
            f"Tỷ lệ bề rộng/chiều cao: Gốc={rf_d['overall_width_to_height_pct']}% | "
            f"Flow front={ff_d['overall_width_to_height_pct']}% | "
            f"Flow A-pose={fa_d['overall_width_to_height_pct']}% (hai tay mở rộng)"
        ),
        fill=(45, 55, 70),
        font=f_sub,
    )
    draw.text(
        (24, header_h + ph + 42),
        (
            f"Độ phủ hoa văn vàng trên vùng thân áo: Gốc={rf_d['tunic_gold_coverage_pct_of_tunic_zone']}% | "
            f"Flow front={ff_d['tunic_gold_coverage_pct_of_tunic_zone']}% | "
            f"Flow A-pose={fa_d['tunic_gold_coverage_pct_of_tunic_zone']}%  |  "
            f"Độ dày đai (% chiều cao): Gốc={rf_d['belt_thickness_pct_height']}% · Front={ff_d['belt_thickness_pct_height']}% · A-pose={fa_d['belt_thickness_pct_height']}%"
        ),
        fill=(45, 55, 70),
        font=f_sub,
    )
    draw.text(
        (24, header_h + ph + 68),
        "Đường đứt ngang = mốc của front gốc M1 để quan sát độ dịch dọc của cổ áo, vai, thắt lưng, mép tà và cổ ủng trên bộ Google Flow.",
        fill=(75, 85, 100),
        font=f_small,
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, format="PNG", compress_level=6)


def run_mv01_pipeline(
    apose_path: Path,
    bundle_json_path: Path,
    out_dir: Path,
    sheet_path: Optional[Path] = None,
    ref_front_path: Optional[Path] = None,
    landmarks_config_path: Optional[Path] = None,
    strict_sheet_match: bool = True,
    strict_orientation: bool = True,
) -> Dict[str, Any]:
    """Run the full deterministic MV-01 normalization & measurement pipeline.

    Refuses to overwrite an existing non-empty `out_dir`.
    """
    out_dir = Path(out_dir)
    if out_dir.exists() and any(out_dir.iterdir()):
        raise FileExistsError(
            f"Refusing to overwrite non-empty output directory: {out_dir}"
        )

    manual_config: Dict[str, Dict[str, float]] = {}
    if landmarks_config_path is not None:
        lcp = Path(landmarks_config_path)
        if not lcp.exists():
            raise FileNotFoundError(f"Missing landmarks config: {lcp}")
        with open(lcp, "r", encoding="utf-8") as f:
            manual_config = json.load(f)

    # 1. Validate & load all inputs (pre-run hashes captured)
    loaded = validate_and_load_inputs(
        apose_path=apose_path,
        bundle_json_path=bundle_json_path,
        sheet_path=sheet_path,
        ref_front_path=ref_front_path,
        strict_sheet_match=strict_sheet_match,
    )

    warnings: List[str] = []
    view_records: Dict[str, Dict[str, Any]] = {}
    view_anchors: Dict[str, Dict[str, Any]] = {}
    raw_masks: Dict[str, np.ndarray] = {}

    # 2. Extract separate measurement masks, anchors, orientation & independent landmarks
    for vid in VIEW_ORDER:
        vinfo = loaded["views"][vid]
        mask_info = extract_measurement_mask(vinfo["rgb"], vinfo["alpha"])
        mask = mask_info["mask"]
        raw_masks[vid] = mask

        anchors = measure_alignment_anchors(mask)
        orient = check_view_orientation(vid, mask, anchors)
        if not orient["consistent"]:
            msg = (
                f"Orientation mismatch for {vid!r}: expected {orient['expected_facing']!r} "
                f"(under character_body_visible_side), detected {orient['detected_facing']!r} "
                f"(toe_asym={orient['toe_asym_px']}px, chest_asym={orient['chest_asym_px']}px)."
            )
            if strict_orientation:
                raise ValueError(msg)
            warnings.append(msg)

        lm_pack = measure_independent_landmarks(
            vid,
            vinfo["rgb"],
            mask,
            anchors,
            manual_overrides=manual_config.get(vid),
        )

        if mask_info["removed_noise_components"] > 0 or mask_info["faint_exterior_watermark_pixels"] > 0:
            warnings.append(
                f"{vid}: Đã loại bỏ nhiễu/dấu mờ ngoài nhân vật khỏi mask đo "
                f"(thành phần rời={mask_info['removed_noise_components']}, "
                f"{mask_info['removed_noise_pixels']} px; dấu mờ yếu vùng nền={mask_info['faint_exterior_watermark_pixels']} px)."
            )

        view_anchors[vid] = anchors
        view_records[vid] = {
            "view_id": vid,
            "label_vi": VIEW_LABELS_VI[vid],
            "path": vinfo["path"],
            "file_sha256": vinfo["file_sha256"],
            "rgb_sha256": vinfo["rgb_sha256"],
            "dims": vinfo["dims"],
            "orig_mode": vinfo["orig_mode"],
            "bg_rgb": mask_info["bg_rgb"],
            "mask_stats": {k: v for k, v in mask_info.items() if k != "mask"},
            "anchors": anchors,
            "orientation": orient,
            "landmarks": lm_pack["landmarks"],
            "descriptors": lm_pack["descriptors"],
        }

    # Optional reference front (separate, never replaces Flow front)
    ref_record: Optional[Dict[str, Any]] = None
    if loaded["ref_front"] is not None:
        rf = loaded["ref_front"]
        rf_mask_info = extract_measurement_mask(rf["rgb"], rf["alpha"])
        rf_anchors = measure_alignment_anchors(rf_mask_info["mask"])
        rf_lm = measure_independent_landmarks(
            "ref_front",
            rf["rgb"],
            rf_mask_info["mask"],
            rf_anchors,
            manual_overrides=manual_config.get("ref_front"),
        )
        ref_record = {
            "view_id": "ref_front",
            "path": rf["path"],
            "file_sha256": rf["file_sha256"],
            "rgb_sha256": rf["rgb_sha256"],
            "dims": rf["dims"],
            "bg_rgb": rf_mask_info["bg_rgb"],
            "rgb": rf["rgb"],
            "mask": rf_mask_info["mask"],
            "mask_stats": {k: v for k, v in rf_mask_info.items() if k != "mask"},
            "anchors": rf_anchors,
            "landmarks": rf_lm["landmarks"],
            "descriptors": rf_lm["descriptors"],
        }

    # 3. Common canvas & uniform similarity transforms (A-pose scale = 1.0)
    canvas, transforms = compute_common_canvas_and_transforms(view_anchors, anchor_view="apose")
    for vid in VIEW_ORDER:
        tf = transforms[vid]
        view_records[vid]["transform"] = tf
        if tf["upscaled"]:
            warnings.append(
                f"{vid}: Ảnh nguồn ({view_records[vid]['dims'][0]}×{view_records[vid]['dims'][1]}) "
                f"được phóng lớn đồng nhất {tf['scale']:.4f}× để khớp chiều cao chi tiết gốc của A-pose "
                f"(không giảm phân giải A-pose)."
            )

    # 4. Single-pass resampling & writing outputs
    out_dir.mkdir(parents=True, exist_ok=True)
    norm_dir = out_dir / "normalized"
    mask_dir = out_dir / "masks"
    src_mask_dir = out_dir / "masks_source"
    vis_dir = out_dir / "visuals"

    aligned_images: Dict[str, np.ndarray] = {}
    output_files: Dict[str, str] = {}

    for vid in VIEW_ORDER:
        vinfo = loaded["views"][vid]
        rec = view_records[vid]
        al_rgb, al_mask, al_stats = resample_view_single_pass(
            vinfo["rgb"], raw_masks[vid], rec["bg_rgb"], rec["transform"], canvas
        )
        if not al_stats["zero_clipping_verified"]:
            raise RuntimeError(
                f"Clipping detected after alignment on {vid!r}: {al_stats}"
            )
        aligned_images[vid] = al_rgb
        rec["aligned_stats"] = al_stats

        p_img = norm_dir / f"{vid}.png"
        p_msk = mask_dir / f"{vid}_mask.png"
        p_smsk = src_mask_dir / f"{vid}_src_mask.png"
        save_png(p_img, al_rgb)
        save_png(p_msk, al_mask)
        save_png(p_smsk, raw_masks[vid])

        rec["outputs"] = {
            "normalized_png": str(p_img.relative_to(out_dir)).replace("\\", "/"),
            "normalized_sha256": sha256_file(p_img),
            "aligned_mask_png": str(p_msk.relative_to(out_dir)).replace("\\", "/"),
            "aligned_mask_sha256": sha256_file(p_msk),
            "source_mask_png": str(p_smsk.relative_to(out_dir)).replace("\\", "/"),
            "source_mask_sha256": sha256_file(p_smsk),
        }
        output_files[f"normalized_{vid}"] = rec["outputs"]["normalized_png"]
        output_files[f"mask_{vid}"] = rec["outputs"]["aligned_mask_png"]

    # 5. Before/after deviations & reference comparison
    deviations = compute_before_after_deviations(view_records, canvas, ref_record=ref_record)

    # 6. Visual artifacts
    p_sheet = vis_dir / "comparison_sheet_5views.png"
    p_overlay = vis_dir / "overlay_front_vs_apose.png"
    render_comparison_sheet(aligned_images, view_records, canvas, p_sheet)
    render_overlay_front_vs_apose(
        aligned_images["front"], aligned_images["apose"], view_records, deviations, canvas, p_overlay
    )
    output_files["comparison_sheet_5views"] = str(p_sheet.relative_to(out_dir)).replace("\\", "/")
    output_files["overlay_front_vs_apose"] = str(p_overlay.relative_to(out_dir)).replace("\\", "/")

    if ref_record is not None:
        p_ref_cmp = vis_dir / "compare_vs_ref_front.png"
        render_compare_vs_ref_front(
            ref_record,
            aligned_images["front"],
            aligned_images["apose"],
            view_records,
            deviations,
            canvas,
            p_ref_cmp,
        )
        output_files["compare_vs_ref_front"] = str(p_ref_cmp.relative_to(out_dir)).replace("\\", "/")

    if landmarks_config_path is not None:
        p_cfg = out_dir / "landmarks_config_used.json"
        with open(p_cfg, "w", encoding="utf-8") as f:
            json.dump(manual_config, f, indent=2, ensure_ascii=False, sort_keys=True)
        output_files["landmarks_config_used"] = "landmarks_config_used.json"

    # 7. Verify all source SHA-256 unchanged after run
    source_hashes_after: Dict[str, str] = {}
    source_hashes_unchanged = True
    for sp_str, before_sha in loaded["source_hashes_before"].items():
        after_sha = sha256_file(Path(sp_str))
        source_hashes_after[sp_str] = after_sha
        if after_sha != before_sha:
            source_hashes_unchanged = False
            raise RuntimeError(f"Source file SHA-256 changed during run: {sp_str}")

    manifest: Dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "bundle_path": loaded["bundle_path"],
        "bundle_version_id": loaded["bundle_version_id"],
        "left_right_convention": loaded["left_right_convention"],
        "sheet_check": loaded["sheet_check"],
        "common_canvas": canvas,
        "views": view_records,
        "deviations": deviations,
        "warnings": warnings,
        "output_files": output_files,
        "source_integrity": {
            "all_sources_unchanged": source_hashes_unchanged,
            "source_sha256_before": loaded["source_hashes_before"],
            "source_sha256_after": source_hashes_after,
        },
    }

    manifest_path = out_dir / "mv01_manifest.json"
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False, sort_keys=True)

    return manifest
