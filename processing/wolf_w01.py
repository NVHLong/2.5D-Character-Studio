"""WOLF-01 · W01: General multi-figure sheet splitter, border-connected matting & 3-bg QA.

Designed for high-resolution (2K+) dark-background character sheets without hardcoding
sample-specific pixel coordinates:
- Verifies source sheet SHA-256 and preserves source untouched.
- Estimates background RGB from image borders and computes border-connected outer background
  (never thresholding all dark pixels globally so dark line art, boots, gloves & hair outlines stay intact).
- Separates small detached artifacts (such as corner star watermarks) from full character silhouettes.
- Detects vertical empty gap between characters automatically and crops each figure at full native resolution.
- Refines boundary alpha (preserving dark outer outlines cleanly while removing black-fringe halo on light BGs)
  and removes large pure-background enclosed arm-torso gaps safely while preserving surrounding outlines.
- Auto-estimates foot heel baseline, eye centers, and scale ratios for alignment/QA.
"""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

EXPECTED_WOLF_SHEET_SHA256 = "9E541AC5C3D278235093AE9D9BED05F40F92A2A29FCE400592195D99E9D69F9A"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def _load_font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    candidates = (
        ["C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf"]
        if bold
        else ["C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf"]
    )
    for fp in candidates:
        if Path(fp).is_file():
            try:
                return ImageFont.truetype(fp, size)
            except Exception:
                pass
    return ImageFont.load_default()


def _estimate_border_bg(rgb: np.ndarray) -> np.ndarray:
    border = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]], axis=0).astype(np.float32)
    return np.median(border, axis=0)


def _border_connected_mask(cond: np.ndarray) -> np.ndarray:
    padded = np.pad(cond.astype(np.uint8), 1, mode="constant", constant_values=1)
    _, labels = cv2.connectedComponents(padded, connectivity=4)
    return labels[1:-1, 1:-1] == labels[0, 0]


def _extract_matte_for_crop(rgb: np.ndarray, bg_rgb: np.ndarray) -> Tuple[np.ndarray, Dict[str, Any]]:
    """Compute high-precision straight-alpha RGBA from an RGB crop on uniform dark background.

    Preserves dark line art, boots, gloves, and clothing strictly by using border connectivity,
    keeps small near-boundary antialiased strokes attached, removes enclosed pure-background
    arm/leg pockets with soft border feathering, and eliminates black-halo bleed on white backgrounds.
    """
    h, w = rgb.shape[:2]
    rgb_f = rgb.astype(np.float32)
    dist_bg = np.max(np.abs(rgb_f - bg_rgb[None, None, :]), axis=2)

    # 1. Core outer background connected to border with a tight threshold so dark outlines survive.
    outer_bg_tight = _border_connected_mask(dist_bg <= 6.0)
    fg_raw = (~outer_bg_tight).astype(np.uint8)

    # Keep only the main character silhouette (+ tiny outline anti-alias flecks within 4 px of main body)
    # so detached marks (e.g. corner stars) are excluded completely.
    n_c, lbl_c, stats_c, _ = cv2.connectedComponentsWithStats(fg_raw, connectivity=8)
    if n_c <= 1:
        raise ValueError("No foreground figure found in crop.")
    main_id = 1 + int(np.argmax(stats_c[1:, cv2.CC_STAT_AREA]))
    main_mask = lbl_c == main_id

    # Attach tiny dark outline fragments that sit within 4 px of the main silhouette
    # (caused by sub-pixel dark anti-aliasing around black boot soles).
    near_main = cv2.dilate(main_mask.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))) > 0
    fg_mask = main_mask.copy()
    detached_removed = 0
    for cid in range(1, n_c):
        if cid == main_id:
            continue
        area = int(stats_c[cid, cv2.CC_STAT_AREA])
        cmask = lbl_c == cid
        if area <= 260 and np.any(cmask & near_main):
            fg_mask |= cmask
        else:
            detached_removed += area

    # 2. Close tiny 1-2 px notches along the silhouette boundary without bloating the shape.
    fg_closed = cv2.morphologyEx(
        fg_mask.astype(np.uint8),
        cv2.MORPH_CLOSE,
        cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)),
    ) > 0
    fg_mask = fg_mask | (fg_closed & (dist_bg > 2.0))

    # 3. Detect enclosed pure-background pockets (such as the gap between bent elbow and torso).
    # Criteria: strictly near-pure background (dist <= 3), surrounded by a crisp dark outline,
    # area >= 280 px, and interior distance >= 3 px (so thin dark line art is NEVER removed!).
    pure_bg_inside = fg_mask & (dist_bg <= 3.0)
    n_pk, lbl_pk, stats_pk, _ = cv2.connectedComponentsWithStats(pure_bg_inside.astype(np.uint8), connectivity=4)
    pockets_removed_px = 0
    pockets_count = 0
    pocket_mask = np.zeros((h, w), dtype=bool)
    for pid in range(1, n_pk):
        area = int(stats_pk[pid, cv2.CC_STAT_AREA])
        if area < 280:
            continue
        pm = lbl_pk == pid
        # Measure interior thickness: true empty gap between limbs has distance transform >= 4 px,
        # whereas dark linework is narrow (1-3 px) or has non-zero color.
        dt_pm = cv2.distanceTransform(pm.astype(np.uint8), cv2.DIST_L2, 3)
        if float(dt_pm.max()) >= 4.0:
            # Shrink pocket by 1 px so the surrounding dark lineart edge stays intact
            pm_core = dt_pm > 1.0
            pocket_mask |= pm_core
            pockets_removed_px += int(pm_core.sum())
            pockets_count += 1

    fg_clean = fg_mask & (~pocket_mask)

    # 4. Refine outer boundary alpha smoothly (1-2 px transition band only) so white/gray/dark BGs all look crisp.
    # Identify outer 2 px silhouette rim touching background (either outer_bg or removed pocket)
    bg_all = ~fg_clean
    dist_from_bg = cv2.distanceTransform(fg_clean.astype(np.uint8), cv2.DIST_L2, 3)

    alpha = np.zeros((h, w), dtype=np.float32)
    alpha[fg_clean] = 255.0

    # Soft anti-aliased edge ramp ONLY on pixels right at the 1.5 px outer rim whose brightness is close to bg
    # (this eliminates jagged dark-fringe stair-stepping on white backgrounds without eating real dark outlines!).
    rim = fg_clean & (dist_from_bg <= 1.8)
    # Dark line art typically has dist_bg ~ 18..45; true anti-aliased background transition has dist_bg < 22
    soft_rim = rim & (dist_bg < 22.0)
    alpha[soft_rim] = np.clip((dist_bg[soft_rim] - 4.0) / 18.0, 0.0, 1.0) * 255.0

    # Also include 1 px outside rim where dist_bg in (3..6] for smooth sub-pixel anti-aliasing
    outer_rim = bg_all & (cv2.dilate(fg_clean.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0) & (dist_bg > 2.5)
    alpha[outer_rim] = np.clip((dist_bg[outer_rim] - 2.5) / 16.0, 0.0, 0.75) * 255.0

    # Decontaminate RGB on semi-transparent boundary pixels (0 < alpha < 245) from dark bg_rgb -> nearest opaque interior color
    opaque = alpha >= 245.0
    semi = (alpha > 0.0) & (~opaque)
    rgb_out = rgb.copy()
    if np.any(semi) and np.any(opaque):
        _, nearest_idx = cv2.distanceTransformWithLabels((~opaque).astype(np.uint8), cv2.DIST_L2, 3, labelType=cv2.DIST_LABEL_PIXEL)
        donor_rgb = rgb[opaque][nearest_idx - 1]
        # Only pull color toward opaque donor if semi pixel is darker than donor (black halo decontamination)
        a_norm = alpha[semi, None] / 255.0
        unpremul = np.clip((rgb_f[semi] - bg_rgb[None, :] * (1.0 - a_norm)) / np.maximum(a_norm, 0.12), 0.0, 255.0)
        blended = 0.55 * unpremul + 0.45 * donor_rgb[semi].astype(np.float32)
        rgb_out[semi] = np.clip(np.rint(blended), 0, 255).astype(np.uint8)

    alpha_u8 = np.clip(np.rint(alpha), 0, 255).astype(np.uint8)
    rgb_out[alpha_u8 == 0] = 0
    rgba = np.dstack([rgb_out, alpha_u8])
    stats = {
        "foreground_px": int((alpha_u8 > 0).sum()),
        "opaque_px": int((alpha_u8 >= 128).sum()),
        "semi_alpha_px": int(((alpha_u8 > 0) & (alpha_u8 < 245)).sum()),
        "detached_artifact_removed_px": int(detached_removed),
        "enclosed_pockets_removed_count": int(pockets_count),
        "enclosed_pockets_removed_px": int(pockets_removed_px),
    }
    return rgba, stats


def _detect_eyes_and_heels(rgba: np.ndarray) -> Dict[str, Any]:
    """Automatically locate left/right eyes and left/right boot heel baselines from a cropped figure RGBA."""
    h, w = rgba.shape[:2]
    a = rgba[:, :, 3] >= 128
    rgb = rgba[:, :, :3].astype(np.float32)
    hsv = cv2.cvtColor(rgba[:, :, :3], cv2.COLOR_RGB2HSV)

    # 1. Foot/heel baseline from lowest opaque pixels split into left/right halves around horizontal center
    ys, xs = np.where(a)
    foot_y_max = int(ys.max())
    cx_body = float(np.median(xs))
    # Search bottom 15% of silhouette for two separate boot footprints
    bot_band = a & (np.arange(h)[:, None] >= int(h * 0.85))
    n_b, lbl_b, st_b, ct_b = cv2.connectedComponentsWithStats(bot_band.astype(np.uint8), connectivity=8)
    boots = sorted(
        [(int(st_b[i, cv2.CC_STAT_AREA]), i) for i in range(1, n_b) if int(st_b[i, cv2.CC_STAT_AREA]) >= 400],
        reverse=True,
    )[:2]
    heels: Dict[str, List[float]] = {}
    if len(boots) == 2:
        boots_lr = sorted(boots, key=lambda t: float(ct_b[t[1], 0]))
        for side, (_, bid) in zip(("left", "right"), boots_lr):
            by, bx = np.where(lbl_b == bid)
            y_heel = float(np.percentile(by, 98.5))
            x_heel = float(np.median(bx[by >= y_heel - 10]))
            heels[side] = [round(x_heel, 2), round(y_heel, 2)]
    else:
        heels["left"] = [round(cx_body - w * 0.18, 2), float(foot_y_max)]
        heels["right"] = [round(cx_body + w * 0.18, 2), float(foot_y_max)]
    heel_baseline_y = round(0.5 * (heels["left"][1] + heels["right"][1]), 2)

    # 2. Eyes: saturated warm/golden-amber or high-contrast iris islands inside upper-mid face zone (y in 20%..44% of H)
    face_zone = np.zeros((h, w), dtype=bool)
    face_zone[int(h * 0.22):int(h * 0.44), int(w * 0.18):int(w * 0.86)] = True
    # Warm saturated iris pixels (gold/amber/orange/colored irises, distinct from white hair & pale skin)
    sat = hsv[:, :, 1].astype(np.float32)
    val = hsv[:, :, 2].astype(np.float32)
    hue = hsv[:, :, 0].astype(np.float32)
    iris_cand = a & face_zone & (sat >= 95.0) & (val >= 90.0) & (hue >= 10.0) & (hue <= 36.0)
    iris_cand = cv2.morphologyEx(iris_cand.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8)) > 0
    n_e, lbl_e, st_e, ct_e = cv2.connectedComponentsWithStats(iris_cand.astype(np.uint8), connectivity=8)
    eye_comps = sorted(
        [(int(st_e[i, cv2.CC_STAT_AREA]), i) for i in range(1, n_e) if int(st_e[i, cv2.CC_STAT_AREA]) >= 200],
        reverse=True,
    )[:2]
    eyes: Dict[str, Any] = {}
    if len(eye_comps) == 2:
        eyes_lr = sorted(eye_comps, key=lambda t: float(ct_e[t[1], 0]))
        for side, (area, eid) in zip(("left", "right"), eyes_lr):
            ex, ey, ew, eh = [int(st_e[eid, k]) for k in range(4)]
            eyes[side] = {
                "center_xy": [round(float(ct_e[eid, 0]), 2), round(float(ct_e[eid, 1]), 2)],
                "iris_bbox": [ex, ey, ew, eh],
                "iris_area_px": area,
            }
    else:
        eyes["left"] = {"center_xy": [round(w * 0.48, 2), round(h * 0.34, 2)], "iris_bbox": [0, 0, 0, 0], "iris_area_px": 0}
        eyes["right"] = {"center_xy": [round(w * 0.68, 2), round(h * 0.34, 2)], "iris_bbox": [0, 0, 0, 0], "iris_area_px": 0}

    eye_mid_y = round(0.5 * (eyes["left"]["center_xy"][1] + eyes["right"]["center_xy"][1]), 2)
    eye_to_heel_px = round(heel_baseline_y - eye_mid_y, 2)

    return {
        "heels": heels,
        "heel_baseline_y": heel_baseline_y,
        "eyes": eyes,
        "eye_mid_y": eye_mid_y,
        "eye_to_heel_px": eye_to_heel_px,
        "aspect_ratio_w_over_h": round(w / max(1, h), 5),
    }


def _render_3bg_qa_sheet(rgba: np.ndarray, title: str, out_path: Path) -> None:
    """Render side-by-side white, neutral gray, and dark background QA check image."""
    h, w = rgba.shape[:2]
    target_h = 880
    scale = target_h / float(h)
    tw = max(1, int(round(w * scale)))
    im_small = Image.fromarray(rgba, mode="RGBA").resize((tw, target_h), Image.Resampling.LANCZOS)

    bgs = [
        ("Nền trắng (255,255,255)", (255, 255, 255), (30, 36, 48)),
        ("Nền xám (128,132,140)", (128, 132, 140), (245, 248, 252)),
        ("Nền tối (22,26,36)", (22, 26, 36), (226, 234, 246)),
    ]
    pad = 16
    hdr = 52
    sub_h = 30
    cw = pad + len(bgs) * (tw + pad)
    ch = hdr + sub_h + target_h + pad
    sheet = Image.new("RGB", (cw, ch), (14, 18, 28))
    draw = ImageDraw.Draw(sheet)
    f_title = _load_font(20, bold=True)
    f_sub = _load_font(15, bold=True)
    draw.text((pad, 14), title, fill=(112, 238, 200), font=f_title)

    for idx, (lbl, bg_col, txt_col) in enumerate(bgs):
        x0 = pad + idx * (tw + pad)
        y0 = hdr
        draw.rectangle((x0, y0, x0 + tw, y0 + sub_h), fill=(26, 34, 48))
        draw.text((x0 + 10, y0 + 6), lbl, fill=(230, 238, 248), font=f_sub)
        panel = Image.new("RGB", (tw, target_h), bg_col)
        panel.paste(im_small, (0, 0), im_small)
        sheet.paste(panel, (x0, y0 + sub_h))
        draw.rectangle((x0, y0, x0 + tw, y0 + sub_h + target_h), outline=(62, 76, 98), width=1)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, format="PNG")


def run_w01_extract(
    sheet_path: Path,
    out_dir: Path,
    *,
    extract_b: bool = False,
    expected_sha256: Optional[str] = EXPECTED_WOLF_SHEET_SHA256,
) -> Dict[str, Any]:
    """Run W01 on `sheet.png`: split characters via empty gap, border-connected matte, QA sheets & metadata."""
    sheet_path = Path(sheet_path).resolve()
    out_dir = Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    got_sha = sha256_file(sheet_path)
    if expected_sha256 and got_sha != expected_sha256.upper():
        raise ValueError(f"Source sheet SHA-256 mismatch: expected {expected_sha256}, got {got_sha}")

    with Image.open(sheet_path) as raw:
        src_mode = raw.mode
        src_w, src_h = raw.size
        rgb = np.asarray(raw.convert("RGB"))

    bg_rgb = _estimate_border_bg(rgb)
    dist_bg = np.max(np.abs(rgb.astype(np.float32) - bg_rgb[None, None, :]), axis=2)
    outer_bg = _border_connected_mask(dist_bg <= 10.0)
    fg = (~outer_bg).astype(np.uint8)

    n_c, lbl_c, stats_c, _ = cv2.connectedComponentsWithStats(fg, connectivity=8)
    # Identify full character figures (area >= 4% of full sheet area) vs detached marks (star watermark, etc.)
    min_char_area = int(src_w * src_h * 0.04)
    char_comps = [
        (int(stats_c[i, cv2.CC_STAT_LEFT]), int(stats_c[i, cv2.CC_STAT_TOP]),
         int(stats_c[i, cv2.CC_STAT_WIDTH]), int(stats_c[i, cv2.CC_STAT_HEIGHT]),
         int(stats_c[i, cv2.CC_STAT_AREA]), i)
        for i in range(1, n_c)
        if int(stats_c[i, cv2.CC_STAT_AREA]) >= min_char_area
    ]
    char_comps.sort(key=lambda t: t[0])
    if len(char_comps) < 1:
        raise ValueError("Could not detect character figure on sheet.")

    # Record detached non-character marks (e.g. corner 4-point star)
    detached_marks: List[Dict[str, Any]] = []
    for i in range(1, n_c):
        area = int(stats_c[i, cv2.CC_STAT_AREA])
        if 400 <= area < min_char_area:
            detached_marks.append({
                "bbox_xywh": [int(stats_c[i, k]) for k in range(4)],
                "area_px": area,
                "excluded_from_body": True,
            })

    gap_info: Optional[Dict[str, int]] = None
    split_x = src_w
    if len(char_comps) >= 2:
        ax, ay, aw, ah, _, _ = char_comps[0]
        bx, by, bw, bh, _, _ = char_comps[1]
        gap_left = ax + aw
        gap_right = bx
        if gap_right <= gap_left:
            raise ValueError(f"Expected clear empty gap between A and B, got overlap {gap_left} >= {gap_right}")
        split_x = (gap_left + gap_right) // 2
        gap_info = {
            "gap_left_x": int(gap_left),
            "gap_right_x": int(gap_right),
            "gap_width_px": int(gap_right - gap_left),
            "split_x": int(split_x),
        }

    # Build figure A (and optionally B) at full native 2K crop resolution with clean margin
    margin = 24
    targets = [("A", char_comps[0], 0, split_x)]
    if extract_b and len(char_comps) >= 2:
        targets.append(("B", char_comps[1], split_x, src_w))

    figures_meta: Dict[str, Any] = {}
    for code, (cx, cy, cw, ch, area, _), lim_l, lim_r in targets:
        x0 = max(lim_l, cx - margin)
        y0 = max(0, cy - margin)
        x1 = min(lim_r, cx + cw + margin)
        y1 = min(src_h, cy + ch + margin)
        crop_rgb = rgb[y0:y1, x0:x1]
        rgba, matte_stats = _extract_matte_for_crop(crop_rgb, bg_rgb)

        # Tighten crop to exact non-zero alpha + 16 px clean padding (native 1:1 resolution preserved!)
        ay_nz, ax_nz = np.where(rgba[:, :, 3] > 0)
        tx0 = max(0, int(ax_nz.min()) - 16)
        ty0 = max(0, int(ay_nz.min()) - 16)
        tx1 = min(rgba.shape[1], int(ax_nz.max()) + 17)
        ty1 = min(rgba.shape[0], int(ay_nz.max()) + 17)
        rgba_tight = rgba[ty0:ty1, tx0:tx1]
        abs_crop = [int(x0 + tx0), int(y0 + ty0), int(tx1 - tx0), int(ty1 - ty0)]

        out_rgba = out_dir / f"{code}_rgba.png"
        Image.fromarray(rgba_tight, mode="RGBA").save(out_rgba, format="PNG")

        landmarks = _detect_eyes_and_heels(rgba_tight)
        qa_path = out_dir / f"{code}_check_3bg.png"
        _render_3bg_qa_sheet(
            rgba_tight,
            f"W01 · Kiểm tra tách nền mẫu {code} ({rgba_tight.shape[1]}×{rgba_tight.shape[0]} gốc 2K)",
            qa_path,
        )

        # Also save individual white / gray / dark check PNGs for direct inspection
        for bg_name, bg_col in (("white", (255, 255, 255)), ("gray", (128, 132, 140)), ("dark", (22, 26, 36))):
            im_bg = Image.new("RGB", (rgba_tight.shape[1], rgba_tight.shape[0]), bg_col)
            im_rgba = Image.fromarray(rgba_tight, mode="RGBA")
            im_bg.paste(im_rgba, (0, 0), im_rgba)
            im_bg.save(out_dir / f"{code}_bg_{bg_name}.png", format="PNG")

        figures_meta[code] = {
            "rgba_path": str(out_rgba.name),
            "rgba_sha256": sha256_file(out_rgba),
            "qa_3bg_path": str(qa_path.name),
            "crop_in_sheet_xywh": abs_crop,
            "native_size_wh": [int(rgba_tight.shape[1]), int(rgba_tight.shape[0])],
            "scale_vs_source": 1.0,
            "matte_stats": matte_stats,
            "landmarks": landmarks,
        }

    metadata = {
        "stage": "W01",
        "source_sheet_sha256": got_sha,
        "source_mode": src_mode,
        "source_size_wh": [int(src_w), int(src_h)],
        "estimated_bg_rgb": [round(float(v), 2) for v in bg_rgb.tolist()],
        "gap_between_figures": gap_info,
        "detached_marks_excluded": detached_marks,
        "figures_extracted": list(figures_meta.keys()),
        "B_status": "extracted" if "B" in figures_meta else "chưa thử",
        "figures": figures_meta,
    }
    meta_path = out_dir / "w01_metadata.json"
    meta_path.write_text(json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8")
    return metadata
