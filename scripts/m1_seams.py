"""M1-03 independent white/black sentinel verification, rim-guarded seam recovery, and holdout benchmark.

Key components:
  1. build_sentinel_branches: builds independent white/black RGB sentinel copies of M1 pilot
     (replacing RGB of positive-alpha pixels in motion/*/fixed.png and extension.png, keeping alpha)
     so verify_godot_branch uses an independent Godot-rendered allowed_mask.
  2. detect_boundary_rim & rim-trimmed deeper-interior sampling + dark-rim smear guard
     (purely from visible donor pixels, zero image-name, coordinate, or ground-truth heuristics).
  3. 10-case unseen holdout synthetic occlusion benchmark (HOLDOUT_SEED = 20261230, zero overlap
     with the 8 M1-01 cases) covering both shoulders, elbows, knees, thighs, boots, front hem, rear hem.
  4. Real M1 'seam_guarded' branch builder (keeping shared M1 masks & alpha untouched) + closeup sheets.
"""

from __future__ import annotations

import json
import math
import time
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw

from scripts import evaluate_m1_recovery as ev
from scripts import m1_recovery as mr

ROOT = ev.ROOT
DEFAULT_M1_RUN = ev.DEFAULT_M1_RUN
LAMA_CKPT_PATH = ev.LAMA_CKPT_PATH
HOLDOUT_SEED = 20261230

# Locked physics-based rim detection & smear guard thresholds (chosen prior to holdout evaluation)
RIM_TRIM_PX = 3.5
INNER_MIN_PX = 4.0
INNER_MAX_PX = 12.0
MIN_INNER_PIXELS = 64
RIM_LUMA_THRESHOLD = 12.0
RIM_RGB_THRESHOLD = 24.0
GUARD_DARKER_THRESHOLD = 15.0
GUARD_SHIFT_THRESHOLD = 28.0

# 10 UNSEEN holdout synthetic occlusion cases — 0% overlap with the 8 M1-01 (character, part, neighbor) specs.
HOLDOUT_OCCLUSION_SPECS = [
    {
        "region_id": "holdout_front_torso_left_arm",
        "character": "front",
        "part": "torso",
        "neighbor": "left_upper_arm",
        "strip_width_px": 10,
        "reflection_limit_px": 10,
        "group": "shoulder",
        "note": "Vai trái chiều thân áo sát bắp tay trái (chưa có trong 8 ca M1-01)",
    },
    {
        "region_id": "holdout_front_left_arm_torso",
        "character": "front",
        "part": "left_upper_arm",
        "neighbor": "torso",
        "strip_width_px": 8,
        "reflection_limit_px": 8,
        "group": "shoulder",
        "note": "Vai trái chiều bắp tay sát thân áo",
    },
    {
        "region_id": "holdout_front_right_arm_torso",
        "character": "front",
        "part": "right_upper_arm",
        "neighbor": "torso",
        "strip_width_px": 8,
        "reflection_limit_px": 8,
        "group": "shoulder",
        "note": "Vai phải chiều bắp tay sát thân áo",
    },
    {
        "region_id": "holdout_front_left_arm_forearm",
        "character": "front",
        "part": "left_upper_arm",
        "neighbor": "left_forearm",
        "strip_width_px": 8,
        "reflection_limit_px": 9,
        "group": "elbow",
        "note": "Khuỷu tay trái (bắp tay sát cẳng tay)",
    },
    {
        "region_id": "holdout_front_right_forearm_arm",
        "character": "front",
        "part": "right_forearm",
        "neighbor": "right_upper_arm",
        "strip_width_px": 8,
        "reflection_limit_px": 9,
        "group": "elbow",
        "note": "Khuỷu tay phải (cẳng tay sát bắp tay)",
    },
    {
        "region_id": "holdout_front_left_shin_thigh",
        "character": "front",
        "part": "left_shin",
        "neighbor": "left_thigh",
        "strip_width_px": 10,
        "reflection_limit_px": 10,
        "group": "knee",
        "note": "Khớp gối trái chiều cẳng chân sát đùi",
    },
    {
        "region_id": "holdout_front_right_thigh_hem",
        "character": "front",
        "part": "right_thigh",
        "neighbor": "hem",
        "strip_width_px": 12,
        "reflection_limit_px": 14,
        "group": "thigh_hem",
        "note": "Đùi phải sát tà trước (chưa có trong 8 ca M1-01)",
    },
    {
        "region_id": "holdout_front_left_shin_boot",
        "character": "front",
        "part": "left_shin",
        "neighbor": "left_boot",
        "strip_width_px": 8,
        "reflection_limit_px": 10,
        "group": "boot",
        "note": "Cổ ủng trái (cẳng chân sát ủng)",
    },
    {
        "region_id": "holdout_front_hem_belt",
        "character": "front",
        "part": "hem",
        "neighbor": "belt",
        "strip_width_px": 10,
        "reflection_limit_px": 10,
        "group": "belt_hem",
        "note": "Tà trước sát thắt lưng",
    },
    {
        "region_id": "holdout_crossed_rear_hem_thigh",
        "character": "crossed",
        "part": "rear_hem",
        "neighbor": "right_thigh",
        "strip_width_px": 8,
        "reflection_limit_px": 8,
        "group": "rear_hem",
        "note": "Tà sau crossed sát đùi phải (chưa có trong 8 ca M1-01)",
    },
]


# ---------------------------------------------------------------------------
# Step 1: Independent white/black sentinel builder
# ---------------------------------------------------------------------------


def build_sentinel_branches(source_m1_dir: Path, sentinel_root: Path) -> dict[str, Path]:
    """Create independent white (255,255,255) and black (0,0,0) sentinel copies of source_m1_dir.

    Replaces ONLY RGB of pixels with alpha > 0 in motion/*/fixed.png and motion/*/extension.png,
    preserving exact alpha, layers, masks, below/above, reassembled, and metadata.
    """
    sentinel_root.mkdir(parents=True, exist_ok=True)
    cases_map = json.loads((source_m1_dir / "cases.json").read_text(encoding="utf8"))
    out_paths: dict[str, Path] = {}

    for label, rgb_val in (("white", 255), ("black", 0)):
        dst = sentinel_root / label
        dst.mkdir(parents=True, exist_ok=True)
        (dst / "cases.json").write_text(
            json.dumps(cases_map, indent=2, ensure_ascii=False), encoding="utf8"
        )
        for character in ("front", "crossed"):
            src_char = source_m1_dir / character
            dst_char = dst / character
            mr._copy_immutable_case_assets(src_char, dst_char)
            for part_dir in sorted((src_char / "motion").iterdir()):
                if not part_dir.is_dir():
                    continue
                dst_part = dst_char / "motion" / part_dir.name
                dst_part.mkdir(parents=True, exist_ok=True)
                for key in ("fixed.png", "extension.png"):
                    arr = ev.load_rgba(part_dir / key)
                    pos = arr[:, :, 3] > 0
                    arr[pos, 0] = rgb_val
                    arr[pos, 1] = rgb_val
                    arr[pos, 2] = rgb_val
                    ev.save_png(dst_part / key, arr)
        out_paths[label] = dst

    return out_paths


# ---------------------------------------------------------------------------
# Step 2: General dark-rim detection, deeper-interior rim trimming, smear guard
# ---------------------------------------------------------------------------


def detect_boundary_rim(
    masked_rgba: np.ndarray,
    eval_mask: np.ndarray,
    rim_px: float = RIM_TRIM_PX,
    inner_min_px: float = INNER_MIN_PX,
    inner_max_px: float = INNER_MAX_PX,
    min_inner_px: int = MIN_INNER_PIXELS,
) -> dict[str, Any]:
    """Detect dark/outline contact-shadow rim strictly from visible donor pixels adjacent to eval_mask.

    NEVER inspects pixels inside eval_mask.
    """
    clean = ev.prepare_masked_input(masked_rgba, eval_mask)
    vis = (clean[:, :, 3] == 255) & (~eval_mask.astype(bool))
    if not vis.any() or not eval_mask.any():
        return {
            "rim_contaminated": False,
            "rim_mask": np.zeros(eval_mask.shape, dtype=bool),
            "inner_pixels": 0,
            "rim_pixels": 0,
            "delta_luma": 0.0,
            "delta_rgb": 0.0,
            "inner_mean_rgb": None,
            "rim_mean_rgb": None,
        }

    dist = cv2.distanceTransform((~eval_mask.astype(bool)).astype(np.uint8), cv2.DIST_L2, 5)
    rim_mask = vis & (dist > 0.0) & (dist <= float(rim_px))
    inner_mask = vis & (dist > float(inner_min_px)) & (dist <= float(inner_max_px))
    n_rim = int(rim_mask.sum())
    n_inner = int(inner_mask.sum())

    if n_rim == 0 or n_inner < min_inner_px:
        return {
            "rim_contaminated": False,
            "rim_mask": np.zeros(eval_mask.shape, dtype=bool),
            "inner_pixels": n_inner,
            "rim_pixels": n_rim,
            "delta_luma": 0.0,
            "delta_rgb": 0.0,
            "inner_mean_rgb": None,
            "rim_mean_rgb": None,
        }

    gray = cv2.cvtColor(clean[:, :, :3], cv2.COLOR_RGB2GRAY).astype(np.float64)
    rim_rgb = clean[rim_mask, :3].astype(np.float64).mean(axis=0)
    inn_rgb = clean[inner_mask, :3].astype(np.float64).mean(axis=0)
    rim_luma = float(gray[rim_mask].mean())
    inn_luma = float(gray[inner_mask].mean())
    delta_luma = inn_luma - rim_luma
    delta_rgb = float(np.linalg.norm(inn_rgb - rim_rgb))

    # Dark/off-hue outline rim contamination (only when deeper interior is brighter or strongly shifted)
    contaminated = (delta_luma >= RIM_LUMA_THRESHOLD) or (
        delta_rgb >= RIM_RGB_THRESHOLD and delta_luma > 4.0
    )

    return {
        "rim_contaminated": bool(contaminated),
        "rim_mask": rim_mask if contaminated else np.zeros(eval_mask.shape, dtype=bool),
        "inner_pixels": n_inner,
        "rim_pixels": n_rim,
        "rim_luma": round(rim_luma, 2),
        "inner_luma": round(inn_luma, 2),
        "delta_luma": round(delta_luma, 2),
        "delta_rgb": round(delta_rgb, 2),
        "rim_mean_rgb": [round(float(x), 1) for x in rim_rgb],
        "inner_mean_rgb": [round(float(x), 1) for x in inn_rgb],
    }


def make_rim_trimmed_donor(masked_rgba: np.ndarray, eval_mask: np.ndarray, rim_info: dict[str, Any]) -> np.ndarray:
    """Return a copy of masked_rgba with contaminated boundary rim pixels zeroed for inpainting seed only."""
    seed_rgba = ev.prepare_masked_input(masked_rgba, eval_mask)
    if rim_info["rim_contaminated"]:
        seed_rgba[rim_info["rim_mask"]] = 0
    return seed_rgba


def run_telea_rim_trimmed(
    masked_rgba: np.ndarray,
    eval_mask: np.ndarray,
    target_alpha: np.ndarray,
    rim_info: dict[str, Any],
    radius: int = 3,
) -> tuple[np.ndarray, np.ndarray, float]:
    """Run OpenCV Telea from deeper interior (excluding dark rim seed), compositing ONLY inside eval_mask."""
    t0 = time.perf_counter()
    clean_orig = ev.prepare_masked_input(masked_rgba, eval_mask)
    seed_rgba = make_rim_trimmed_donor(clean_orig, eval_mask, rim_info)
    pred_rgba, filled, _ = ev.run_telea_adapter(seed_rgba, eval_mask, target_alpha=target_alpha, radius=radius)

    # Strictly restore original visible pixels outside eval_mask (including the untouched rim!)
    out_rgba = clean_orig.copy()
    m_bool = eval_mask.astype(bool)
    out_rgba[m_bool, :3] = pred_rgba[m_bool, :3]
    out_rgba[m_bool, 3] = target_alpha[m_bool]
    return out_rgba, filled, time.perf_counter() - t0


def evaluate_smear_guard(
    pred_rgb: np.ndarray,
    refl_rgb: np.ndarray,
    eval_mask: np.ndarray,
    rim_info: dict[str, Any],
    telea_trim_rgb: np.ndarray | None = None,
) -> dict[str, Any]:
    """Check if candidate RGB inside eval_mask dragged a dark/off-hue rim relative to visible interior.

    Uses ONLY visible interior stats (rim_info) and candidate predictions; NEVER reads ground truth.
    Returns decision dict: selected in {'keep', 'fallback_telea_rim_trim', 'fallback_reflection'}.
    """
    if not rim_info["rim_contaminated"] or rim_info["inner_mean_rgb"] is None or not eval_mask.any():
        return {"triggered": False, "action": "keep", "reason": "Không phát hiện viền tối gây nhiễu"}

    inn_rgb = np.array(rim_info["inner_mean_rgb"], dtype=np.float64)
    inn_luma = float(rim_info["inner_luma"])

    def _stats(rgb_arr: np.ndarray) -> tuple[float, float, list[float]]:
        sub = rgb_arr[eval_mask].astype(np.float64)
        mean_rgb = sub.mean(axis=0)
        luma = float(0.299 * mean_rgb[0] + 0.587 * mean_rgb[1] + 0.114 * mean_rgb[2])
        darker = inn_luma - luma
        shift = float(np.linalg.norm(mean_rgb - inn_rgb))
        return darker, shift, [round(float(x), 1) for x in mean_rgb]

    p_dark, p_shift, p_mean = _stats(pred_rgb)
    r_dark, r_shift, r_mean = _stats(refl_rgb)

    smear_detected = (p_dark >= GUARD_DARKER_THRESHOLD) or (
        p_shift >= GUARD_SHIFT_THRESHOLD and p_shift > r_shift * 1.25
    )
    if not smear_detected:
        return {
            "triggered": False,
            "action": "keep",
            "pred_darker_luma": round(p_dark, 2),
            "pred_shift_rgb": round(p_shift, 2),
            "pred_mean_rgb": p_mean,
            "reason": "Màu nội suy giữ ổn định so với vùng chất liệu sâu bên trong",
        }

    # Smear detected: prefer deeper-interior rim-trimmed Telea if faithful to interior; else Reflection
    if telea_trim_rgb is not None:
        t_dark, t_shift, t_mean = _stats(telea_trim_rgb)
        if t_dark < GUARD_DARKER_THRESHOLD and t_shift < p_shift and t_shift <= max(GUARD_SHIFT_THRESHOLD, r_shift * 1.35):
            return {
                "triggered": True,
                "action": "fallback_telea_rim_trim",
                "pred_darker_luma": round(p_dark, 2),
                "pred_shift_rgb": round(p_shift, 2),
                "telea_trim_darker_luma": round(t_dark, 2),
                "telea_trim_shift_rgb": round(t_shift, 2),
                "pred_mean_rgb": p_mean,
                "selected_mean_rgb": t_mean,
                "reason": (
                    f"Phát hiện kéo mép tối (lệch sáng -{p_dark:.1f}, lệch RGB {p_shift:.1f}); "
                    f"chuyển sang Telea cắt viền sâu (lệch sáng -{t_dark:.1f}, lệch RGB {t_shift:.1f})"
                ),
            }

    return {
        "triggered": True,
        "action": "fallback_reflection",
        "pred_darker_luma": round(p_dark, 2),
        "pred_shift_rgb": round(p_shift, 2),
        "refl_darker_luma": round(r_dark, 2),
        "refl_shift_rgb": round(r_shift, 2),
        "pred_mean_rgb": p_mean,
        "selected_mean_rgb": r_mean,
        "reason": (
            f"Phát hiện kéo mép tối kéo dài (lệch sáng -{p_dark:.1f}, lệch RGB {p_shift:.1f}); "
            f"quay về phản chiếu trong lõi (lệch RGB {r_shift:.1f})"
        ),
    }


# ---------------------------------------------------------------------------
# Step 3a: Build & run 10-case unseen holdout synthetic occlusion benchmark
# ---------------------------------------------------------------------------


def build_holdout_occlusion_cases(
    m1_run_dir: Path = DEFAULT_M1_RUN, seed: int = HOLDOUT_SEED
) -> list[ev.OcclusionCase]:
    """Build 10 unseen holdout occlusion cases strictly disjoint from the 8 M1-01 cases."""
    old_pairs = {(s["character"], s["part"], s["neighbor"]) for s in ev.OCCLUSION_SPECS}
    _ = np.random.default_rng(seed)
    cases: list[ev.OcclusionCase] = []

    for spec in HOLDOUT_OCCLUSION_SPECS:
        key = (spec["character"], spec["part"], spec["neighbor"])
        if key in old_pairs:
            raise ValueError(f"Holdout case overlaps with M1-01 selection set: {key}")

        char_dir = m1_run_dir / spec["character"]
        layer_rgba = ev.load_rgba(char_dir / "layers" / f"{spec['part']}.png")
        nbr_rgba = ev.load_rgba(char_dir / "layers" / f"{spec['neighbor']}.png")

        part_opaque = layer_rgba[:, :, 3] == 255
        nbr_opaque = nbr_rgba[:, :, 3] == 255
        dist_from_nbr = cv2.distanceTransform((~nbr_opaque).astype(np.uint8), cv2.DIST_L2, 5)
        mask = part_opaque & (dist_from_nbr > 0.0) & (dist_from_nbr <= float(spec["strip_width_px"]))
        if not mask.any():
            raise RuntimeError(f"Empty holdout mask for {spec['region_id']}")

        gray = cv2.cvtColor(layer_rgba[:, :, :3], cv2.COLOR_RGB2GRAY).astype(np.float32)
        grad = np.hypot(cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3), cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3))
        ys, xs = np.where(mask)

        masked_input = ev.prepare_masked_input(layer_rgba, mask)
        gt_rgb_only = np.zeros_like(layer_rgba[:, :, :3])
        gt_rgb_only[mask] = layer_rgba[mask, :3]

        meta = {
            "region_id": spec["region_id"],
            "character": spec["character"],
            "part": spec["part"],
            "neighbor": spec["neighbor"],
            "group": spec["group"],
            "strip_width_px": spec["strip_width_px"],
            "reflection_limit_px": spec["reflection_limit_px"],
            "note": spec["note"],
            "seed": seed,
            "canvas_hw": [int(layer_rgba.shape[0]), int(layer_rgba.shape[1])],
            "mask_pixels": int(mask.sum()),
            "bbox_xyxy": [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())],
            "grad_median": round(float(np.median(grad[mask])), 2),
            "rgb_std": round(float(layer_rgba[mask, :3].std()), 2),
        }

        cases.append(
            ev.OcclusionCase(
                region_id=spec["region_id"],
                character=spec["character"],
                part=spec["part"],
                neighbor=spec["neighbor"],
                strip_width_px=spec["strip_width_px"],
                reflection_limit_px=spec["reflection_limit_px"],
                texture_class=spec["group"],
                note=spec["note"],
                seed=seed,
                canvas_hw=(int(layer_rgba.shape[0]), int(layer_rgba.shape[1])),
                mask=mask,
                masked_input_rgba=masked_input,
                orig_alpha=layer_rgba[:, :, 3].copy(),
                gt_rgb_only=gt_rgb_only,
                orig_rgba_for_scoring=layer_rgba,
                metadata=meta,
            )
        )
    return cases


def run_holdout_benchmark(
    m1_run_dir: Path,
    out_dir: Path,
    seed: int = HOLDOUT_SEED,
    lama_ckpt_path: Path = LAMA_CKPT_PATH,
) -> dict[str, Any]:
    """Evaluate reflection, telea, hybrid_m102, and seam_guarded on the 10 unseen holdout cases."""
    hdir = out_dir / "holdout_benchmark"
    hdir.mkdir(parents=True, exist_ok=True)
    cases = build_holdout_occlusion_cases(m1_run_dir, seed=seed)

    # Save holdout masks, masked inputs, and separated GT answers
    for c in cases:
        ev.save_png(hdir / "masks" / f"{c.region_id}.png", c.mask.astype(np.uint8) * 255)
        ev.save_png(hdir / "inputs" / f"{c.region_id}.png", c.masked_input_rgba)
        ev.save_png(hdir / "ground_truth" / f"{c.region_id}.png", c.gt_rgb_only)

    # Determine routing & visible-donor rim diagnostics BEFORE running solvers
    routing: dict[str, dict[str, Any]] = {}
    rim_infos: dict[str, dict[str, Any]] = {}
    lama_jobs: list[ev.OcclusionCase] = []

    for c in cases:
        vis = (c.masked_input_rgba[:, :, 3] == 255) & (~c.mask)
        req, reason, prio = mr.select_hybrid_method(c.part, c.neighbor, vis)
        rinfo = detect_boundary_rim(c.masked_input_rgba, c.mask)
        routing[c.region_id] = {"requested_method": req, "reason": reason, "priority": prio}
        rim_infos[c.region_id] = rinfo

        if req == "lama":
            # Raw LaMa job for hybrid_m102
            lama_jobs.append(c)
            # Rim-trimmed LaMa job for seam_guarded (if rim contaminated)
            if rinfo["rim_contaminated"]:
                trimmed_rgba = make_rim_trimmed_donor(c.masked_input_rgba, c.mask, rinfo)
                lama_jobs.append(
                    ev.OcclusionCase(
                        region_id=f"{c.region_id}__trimmed",
                        character=c.character,
                        part=c.part,
                        neighbor=c.neighbor,
                        strip_width_px=c.strip_width_px,
                        reflection_limit_px=c.reflection_limit_px,
                        texture_class=c.texture_class,
                        note=c.note,
                        seed=seed,
                        canvas_hw=c.canvas_hw,
                        mask=c.mask,
                        masked_input_rgba=trimmed_rgba,
                        orig_alpha=c.orig_alpha,
                        gt_rgb_only=c.gt_rgb_only,
                        orig_rgba_for_scoring=c.orig_rgba_for_scoring,
                        metadata={},
                    )
                )

    # Run Reflection, Telea, and Rim-Trimmed Telea in parent process
    refl_res: dict[str, tuple[np.ndarray, np.ndarray, float]] = {}
    telea_res: dict[str, tuple[np.ndarray, np.ndarray, float]] = {}
    telea_trim_res: dict[str, tuple[np.ndarray, np.ndarray, float]] = {}
    for c in cases:
        rid = c.region_id
        refl_res[rid] = ev.run_reflection_adapter(
            c.masked_input_rgba, c.mask, c.reflection_limit_px, c.orig_alpha
        )
        telea_res[rid] = ev.run_telea_adapter(
            c.masked_input_rgba, c.mask, c.orig_alpha, radius=3
        )
        telea_trim_res[rid] = run_telea_rim_trimmed(
            c.masked_input_rgba, c.mask, c.orig_alpha, rim_infos[rid], radius=3
        )

    # Single batched LaMa subprocess for all LaMa holdout jobs
    lama_outputs, lama_meta = mr._run_lama_with_fallback(
        lama_jobs, hdir / "lama_batch", seed=seed, ckpt_path=lama_ckpt_path
    )
    lama_ok = lama_meta.get("status") in ("ok", "not_needed")

    per_case_records: list[dict[str, Any]] = []
    per_case_eval_arrays: list[dict[str, Any]] = []

    for c in cases:
        rid = c.region_id
        out_r, fill_r, dt_r = refl_res[rid]
        out_t, fill_t, dt_t = telea_res[rid]
        out_tt, fill_tt, dt_tt = telea_trim_res[rid]
        req = routing[rid]["requested_method"]
        rinfo = rim_infos[rid]

        # 1. hybrid_m102 (old M1-02 routing without rim guard)
        if req == "lama":
            if lama_ok and rid in lama_outputs:
                out_h0 = lama_outputs[rid]
                fill_h0 = c.mask.copy()
                dt_h0 = float(lama_meta["regions"][rid]["inference_s"])
                h0_applied = "lama"
            else:
                out_h0, fill_h0, dt_h0, h0_applied = out_t, fill_t, dt_t, "telea_fallback"
        elif req == "telea":
            out_h0, fill_h0, dt_h0, h0_applied = out_t, fill_t, dt_t, "telea"
        else:
            out_h0, fill_h0, dt_h0, h0_applied = out_r, fill_r, dt_r, "reflection"

        # 2. seam_guarded (M1-03 rim-trimmed + dark-rim smear guard)
        guard_info: dict[str, Any] = {"triggered": False, "action": "keep"}
        if req == "lama":
            trim_id = f"{rid}__trimmed"
            if lama_ok and rinfo["rim_contaminated"] and trim_id in lama_outputs:
                # Composite trimmed LaMa strictly inside eval_mask, preserving untouched rim outside
                cand_raw = lama_outputs[trim_id]
                cand = c.masked_input_rgba.copy()
                cand[c.mask, :3] = cand_raw[c.mask, :3]
                cand[c.mask, 3] = c.orig_alpha[c.mask]
                cand_dt = float(lama_meta["regions"][trim_id]["inference_s"])
                cand_name = "lama_rim_trim"
            elif lama_ok and rid in lama_outputs:
                cand = lama_outputs[rid]
                cand_dt = float(lama_meta["regions"][rid]["inference_s"])
                cand_name = "lama"
            else:
                cand, cand_dt, cand_name = out_tt, dt_tt, "telea_rim_trim_fallback"

            guard_info = evaluate_smear_guard(
                cand[:, :, :3], out_r[:, :, :3], c.mask, rinfo, telea_trim_rgb=out_tt[:, :, :3]
            )
            if guard_info["action"] == "fallback_telea_rim_trim":
                out_sg, fill_sg, dt_sg, sg_applied = out_tt, fill_tt, cand_dt + dt_tt, "telea_rim_trim_guarded"
            elif guard_info["action"] == "fallback_reflection":
                out_sg, fill_sg, dt_sg, sg_applied = out_r, fill_r, cand_dt + dt_r, "reflection_guarded"
            else:
                out_sg, fill_sg, dt_sg, sg_applied = cand, c.mask.copy(), cand_dt, cand_name
        elif req == "telea":
            cand = out_tt if rinfo["rim_contaminated"] else out_t
            cand_dt = dt_tt if rinfo["rim_contaminated"] else dt_t
            cand_name = "telea_rim_trim" if rinfo["rim_contaminated"] else "telea"
            guard_info = evaluate_smear_guard(cand[:, :, :3], out_r[:, :, :3], c.mask, rinfo, telea_trim_rgb=None)
            if guard_info["action"] == "fallback_reflection":
                out_sg, fill_sg, dt_sg, sg_applied = out_r, fill_r, cand_dt + dt_r, "reflection_guarded"
            else:
                out_sg, fill_sg, dt_sg, sg_applied = cand, c.mask.copy(), cand_dt, cand_name
        else:
            out_sg, fill_sg, dt_sg, sg_applied = out_r, fill_r, dt_r, "reflection"

        common_mask = fill_r & fill_t & fill_h0 & fill_sg
        vis_donor = (c.masked_input_rgba[:, :, 3] == 255) & (~c.mask)
        vis_rgb = c.masked_input_rgba[:, :, :3]
        gt_rgb = c.gt_rgb_only

        methods_out = {
            "reflection": (out_r, fill_r, dt_r),
            "telea": (out_t, fill_t, dt_t),
            "hybrid_m102": (out_h0, fill_h0, dt_h0),
            "seam_guarded": (out_sg, fill_sg, dt_sg),
        }
        rec_methods: dict[str, Any] = {}
        bc_map: dict[str, Any] = {}
        for mname, (o_rgba, fl, dt) in methods_out.items():
            integrity = ev.check_outside_mask_and_canvas(o_rgba, c.orig_rgba_for_scoring, c.mask)
            if not integrity["integrity_ok"]:
                raise RuntimeError(f"Holdout integrity failure on {rid}/{mname}: {integrity}")
            bc = ev._boundary_continuity_metrics(o_rgba[:, :, :3], gt_rgb, vis_rgb, vis_donor, common_mask)
            bc_map[mname] = bc
            n_m = int(c.mask.sum())
            n_f = int(fl.sum())
            rec_methods[mname] = {
                "filled_pixels": n_f,
                "unfilled_pixels": n_m - n_f,
                "fill_rate": round(n_f / n_m, 4),
                "common_metrics": ev._color_metrics(o_rgba[:, :, :3], gt_rgb, common_mask),
                "own_filled_metrics": ev._color_metrics(o_rgba[:, :, :3], gt_rgb, fl),
                "boundary_common": bc,
                "inference_s": round(dt, 4),
                "integrity": integrity,
            }

        per_case_records.append(
            {
                **c.metadata,
                "common_pixels": int(common_mask.sum()),
                "rim_diagnostics": {k: v for k, v in rinfo.items() if k != "rim_mask"},
                "hybrid_m102_applied": h0_applied,
                "seam_guarded_applied": sg_applied,
                "smear_guard": guard_info,
                "methods": rec_methods,
            }
        )
        per_case_eval_arrays.append(
            {
                "character": c.character,
                "part": c.part,
                "mask": c.mask,
                "common_mask": common_mask,
                "gt_rgb": gt_rgb,
                "preds": {k: v[0][:, :, :3] for k, v in methods_out.items()},
                "filled": {k: v[1] for k, v in methods_out.items()},
                "boundary_common": bc_map,
                "infer_s": {k: v[2] for k, v in methods_out.items()},
            }
        )

    aggregates = {
        m: mr._aggregate_visits_and_unique(per_case_eval_arrays, m)
        for m in ("reflection", "telea", "hybrid_m102", "seam_guarded")
    }
    res = {
        "seed": seed,
        "case_count": len(cases),
        "disjoint_from_m1_01_verified": True,
        "locked_parameters": {
            "rim_trim_px": RIM_TRIM_PX,
            "inner_range_px": [INNER_MIN_PX, INNER_MAX_PX],
            "min_inner_pixels": MIN_INNER_PIXELS,
            "rim_luma_threshold": RIM_LUMA_THRESHOLD,
            "rim_rgb_threshold": RIM_RGB_THRESHOLD,
            "guard_darker_threshold": GUARD_DARKER_THRESHOLD,
            "guard_shift_threshold": GUARD_SHIFT_THRESHOLD,
        },
        "lama_subprocess": {k: v for k, v in lama_meta.items() if k != "regions"},
        "aggregates": aggregates,
        "cases": per_case_records,
    }
    (hdir / "holdout_results.json").write_text(
        json.dumps(res, indent=2, ensure_ascii=False), encoding="utf8"
    )
    return res


# ---------------------------------------------------------------------------
# Step 3b: Build real M1 'seam_guarded' branch (shared masks & alpha untouched)
# ---------------------------------------------------------------------------


def build_seam_guarded_branch(
    source_m1_dir: Path,
    branch_dir: Path,
    seed: int = ev.DEFAULT_SEED,
    lama_ckpt_path: Path = LAMA_CKPT_PATH,
) -> dict[str, Any]:
    """Build real M1 'seam_guarded' branch on the exact shared masks & alpha of source_m1_dir.

    Applies per-subregion visible-donor rim trimming + dark-rim smear guard without changing
    any mask area, alpha, original layer, or residual.
    """
    t0 = time.perf_counter()
    branch_dir.mkdir(parents=True, exist_ok=True)
    cases_map = json.loads((source_m1_dir / "cases.json").read_text(encoding="utf8"))
    (branch_dir / "cases.json").write_text(
        json.dumps(cases_map, indent=2, ensure_ascii=False), encoding="utf8"
    )

    char_plans: dict[str, Any] = {}
    lama_batch_cases: list[ev.OcclusionCase] = []

    for character in ("front", "crossed"):
        src_char = source_m1_dir / character
        dst_char = branch_dir / character
        mr._copy_immutable_case_assets(src_char, dst_char)

        layers = {
            p.stem: ev.load_rgba(p)
            for p in sorted((src_char / "layers").glob("*.png"))
            if p.stem != "residual"
        }
        masks = {
            p.stem: np.array(Image.open(p).convert("L"))
            for p in sorted((src_char / "masks").glob("*.png"))
        }
        base_recovered = {
            p.stem: ev.load_rgba(p)
            for p in sorted((src_char / "recovered").glob("*.png"))
        }

        part_plans: dict[str, Any] = {}
        for part, mask_u8 in sorted(masks.items()):
            mask_bool = mask_u8 > 0
            if not mask_bool.any():
                continue
            donor_rgba = layers[part]
            donor_opaque = donor_rgba[:, :, 3] == 255
            h, w = mask_u8.shape

            raw_subregions: list[dict[str, Any]] = []
            for occ_name, occ_rgba in sorted(layers.items()):
                if occ_name == part:
                    continue
                sub = mask_bool & (occ_rgba[:, :, 3] > 0)
                if not sub.any():
                    continue
                req, reason, prio = mr.select_hybrid_method(part, occ_name, donor_opaque)
                raw_subregions.append(
                    {
                        "occluder": occ_name,
                        "mask": sub,
                        "requested_method": req,
                        "reason": reason,
                        "priority": prio,
                    }
                )
            resolved, overlap_px = mr.resolve_disjoint_regions(raw_subregions, (h, w))

            # Analyze dark-rim per subregion strictly on visible donor
            combined_lama_rim = np.zeros((h, w), dtype=bool)
            needs_lama_raw = False
            needs_lama_trim = False
            for r in resolved:
                if r["assigned_pixels"] == 0:
                    continue
                rinfo = detect_boundary_rim(donor_rgba, r["assigned_mask"])
                r["rim_info"] = rinfo
                if r["requested_method"] == "lama":
                    if rinfo["rim_contaminated"]:
                        needs_lama_trim = True
                        combined_lama_rim |= rinfo["rim_mask"]
                    else:
                        needs_lama_raw = True

            job_raw = f"{character}__{part}__raw"
            job_trim = f"{character}__{part}__trim"
            if needs_lama_raw:
                lama_batch_cases.append(
                    ev.OcclusionCase(
                        region_id=job_raw,
                        character=character,
                        part=part,
                        neighbor="multi",
                        strip_width_px=0,
                        reflection_limit_px=0,
                        texture_class="real_m1_mask",
                        note="",
                        seed=seed,
                        canvas_hw=(h, w),
                        mask=mask_bool,
                        masked_input_rgba=ev.prepare_masked_input(donor_rgba, mask_bool),
                        orig_alpha=mask_u8.copy(),
                        gt_rgb_only=np.zeros((h, w, 3), dtype=np.uint8),
                        orig_rgba_for_scoring=donor_rgba,
                        metadata={},
                    )
                )
            if needs_lama_trim:
                trimmed_donor = ev.prepare_masked_input(donor_rgba, mask_bool)
                trimmed_donor[combined_lama_rim] = 0
                lama_batch_cases.append(
                    ev.OcclusionCase(
                        region_id=job_trim,
                        character=character,
                        part=part,
                        neighbor="multi",
                        strip_width_px=0,
                        reflection_limit_px=0,
                        texture_class="real_m1_mask_trimmed",
                        note="",
                        seed=seed,
                        canvas_hw=(h, w),
                        mask=mask_bool,
                        masked_input_rgba=trimmed_donor,
                        orig_alpha=mask_u8.copy(),
                        gt_rgb_only=np.zeros((h, w, 3), dtype=np.uint8),
                        orig_rgba_for_scoring=donor_rgba,
                        metadata={},
                    )
                )

            part_plans[part] = {
                "job_raw": job_raw,
                "job_trim": job_trim,
                "mask_u8": mask_u8,
                "mask_bool": mask_bool,
                "donor_rgba": donor_rgba,
                "base_recovered": base_recovered[part],
                "subregions": resolved,
                "overlap_resolved_pixels": overlap_px,
            }

        char_plans[character] = {"layers": layers, "part_plans": part_plans}

    # Single batched LaMa subprocess load for all real seam_guarded LaMa jobs
    lama_outputs, lama_meta = mr._run_lama_with_fallback(
        lama_batch_cases, branch_dir / "_lama_batch", seed=seed, ckpt_path=lama_ckpt_path
    )
    lama_ok = lama_meta.get("status") in ("ok", "not_needed")
    fallback_triggered = bool(lama_batch_cases) and (not lama_ok)

    char_manifests: dict[str, Any] = {}
    for character in ("front", "crossed"):
        src_char = source_m1_dir / character
        dst_char = branch_dir / character
        target = ev.load_rgba(src_char / "reassembled.png")
        plan = char_plans[character]
        layers = plan["layers"]
        total_recovered = np.zeros_like(target)
        patches: dict[str, np.ndarray] = {}
        manifest_parts: dict[str, Any] = {}
        method_totals: dict[str, int] = {}
        guard_triggers: list[dict[str, Any]] = []

        for part, pp in plan["part_plans"].items():
            mask_u8 = pp["mask_u8"]
            mask_bool = pp["mask_bool"]
            donor_rgba = pp["donor_rgba"]
            base_rec = pp["base_recovered"]
            patch = np.zeros_like(target)
            sub_records: list[dict[str, Any]] = []

            for r in pp["subregions"]:
                apx = r["assigned_pixels"]
                if apx == 0:
                    continue
                amask = r["assigned_mask"]
                req = r["requested_method"]
                rinfo = r["rim_info"]
                guard_info: dict[str, Any] = {"triggered": False, "action": "keep"}

                if req == "lama":
                    jid = pp["job_trim"] if rinfo["rim_contaminated"] else pp["job_raw"]
                    # Compute rim-trimmed Telea candidate for this subregion if rim contaminated or LaMa failed
                    tt_rgba = None
                    if rinfo["rim_contaminated"] or (not lama_ok or jid not in lama_outputs):
                        tt_rgba, _, _ = run_telea_rim_trimmed(donor_rgba, amask, mask_u8, rinfo, radius=3)

                    if lama_ok and jid in lama_outputs:
                        cand_rgba = lama_outputs[jid]
                        cand_name = "lama_rim_trim" if rinfo["rim_contaminated"] else "lama"
                        guard_info = evaluate_smear_guard(
                            cand_rgba[:, :, :3],
                            base_rec[:, :, :3],
                            amask,
                            rinfo,
                            telea_trim_rgb=tt_rgba[:, :, :3] if tt_rgba is not None else None,
                        )
                        if guard_info["action"] == "fallback_telea_rim_trim" and tt_rgba is not None:
                            patch[amask, :3] = tt_rgba[amask, :3]
                            applied = "telea_rim_trim_guarded"
                        elif guard_info["action"] == "fallback_reflection":
                            patch[amask, :3] = base_rec[amask, :3]
                            applied = "reflection_guarded"
                        else:
                            patch[amask, :3] = cand_rgba[amask, :3]
                            applied = cand_name
                    else:
                        assert tt_rgba is not None
                        patch[amask, :3] = tt_rgba[amask, :3]
                        applied = "telea_fallback"
                elif req == "telea":
                    if rinfo["rim_contaminated"]:
                        t_rgba, _, _ = run_telea_rim_trimmed(donor_rgba, amask, mask_u8, rinfo, radius=3)
                        cand_name = "telea_rim_trim"
                    else:
                        t_rgba, _, _ = ev.run_telea_adapter(
                            ev.prepare_masked_input(donor_rgba, amask), amask, target_alpha=mask_u8, radius=3
                        )
                        cand_name = "telea"
                    guard_info = evaluate_smear_guard(
                        t_rgba[:, :, :3], base_rec[:, :, :3], amask, rinfo, telea_trim_rgb=None
                    )
                    if guard_info["action"] == "fallback_reflection":
                        patch[amask, :3] = base_rec[amask, :3]
                        applied = "reflection_guarded"
                    else:
                        patch[amask, :3] = t_rgba[amask, :3]
                        applied = cand_name
                else:
                    patch[amask, :3] = base_rec[amask, :3]
                    applied = "reflection"

                patch[amask, 3] = mask_u8[amask]
                method_totals[applied] = method_totals.get(applied, 0) + apx
                if guard_info.get("triggered"):
                    guard_triggers.append(
                        {
                            "character": character,
                            "part": part,
                            "occluder": r["occluder"],
                            "pixels": apx,
                            "applied": applied,
                            "guard": guard_info,
                        }
                    )
                sub_records.append(
                    {
                        "occluder": r["occluder"],
                        "pixels": apx,
                        "requested_method": req,
                        "applied_method": applied,
                        "rim_diagnostics": {k: v for k, v in rinfo.items() if k != "rim_mask"},
                        "smear_guard": guard_info,
                        "confidence": "low",
                    }
                )

            if not np.array_equal(patch[:, :, 3], mask_u8):
                raise RuntimeError(f"Alpha mismatch on {character}/{part}")
            if np.any(patch[~mask_bool] != 0):
                raise RuntimeError(f"Non-zero pixel outside allowed mask on {character}/{part}")

            total_recovered[mask_bool] = patch[mask_bool]
            patches[part] = patch
            ev.save_png(dst_char / "recovered" / f"{part}.png", patch)
            manifest_parts[part] = {
                "mask_pixels": int(mask_bool.sum()),
                "subregions": sub_records,
            }

        ev.save_png(dst_char / "recovered.png", total_recovered)
        for k in cases_map[character]:
            m_layer = layers[k][:, :, 3] > 0
            fixed = total_recovered.copy()
            fixed[~m_layer] = 0
            extension = patches.get(k, np.zeros_like(target))
            ev.save_png(dst_char / "motion" / k / "fixed.png", fixed)
            ev.save_png(dst_char / "motion" / k / "extension.png", extension)

        char_manifest = {
            "character": character,
            "mode": "seam_guarded",
            "confidence": "low",
            "anatomy_verified": False,
            "total_recovered_pixels": int((total_recovered[:, :, 3] > 0).sum()),
            "pixels_by_applied_method": method_totals,
            "smear_guard_triggers": guard_triggers,
            "parts": manifest_parts,
        }
        (dst_char / "recovery_manifest.json").write_text(
            json.dumps(char_manifest, indent=2, ensure_ascii=False), encoding="utf8"
        )
        char_manifests[character] = char_manifest

    summary = {
        "mode": "seam_guarded",
        "branch_dir": branch_dir.relative_to(ROOT).as_posix()
        if branch_dir.is_relative_to(ROOT)
        else str(branch_dir),
        "fallback_triggered": fallback_triggered,
        "build_elapsed_s": round(time.perf_counter() - t0, 4),
        "process_resources": {
            "parent_peak_working_set_mib": ev.get_peak_working_set_mib(),
            "lama_subprocess": {k: v for k, v in lama_meta.items() if k != "regions"},
        },
        "characters": char_manifests,
    }
    (branch_dir / "branch_manifest.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf8"
    )
    return summary


# ---------------------------------------------------------------------------
# Close-up comparison sheets covering shoulders + belt, elbow, knee, boot, hems
# ---------------------------------------------------------------------------

M103_CLOSEUPS = [
    ("front", "left_upper_arm", 9, 0, "Vai trái (+9 px) → sửa dải nâu tối ở biên thân áo"),
    ("front", "right_upper_arm", -9, 0, "Vai phải (-9 px) → kiểm tra đối xứng hai vai"),
    ("front", "belt", 0, 6, "Thắt lưng (+6°) → lộ thân áo & tà trước"),
    ("front", "left_forearm", 9, 0, "Khuỷu tay trái (+9 px) → đường nối bắp–cẳng tay"),
    ("front", "left_shin", 9, 0, "Khớp gối trái (+9 px) → đường nối đùi–cẳng chân"),
    ("front", "left_boot", 9, 0, "Cổ ủng trái (+9 px) → đường nối cẳng chân–ủng"),
    ("front", "hem", 9, 0, "Tà trước (+9 px) → lộ đùi trái/phải"),
    ("crossed", "rear_hem", -9, 0, "Tà sau crossed (-9 px) → biên sát túi & vũ khí"),
    ("crossed", "rear_hem", 0, 6, "Tà sau crossed (+6°) → biên sát tà trước"),
]


def render_m103_closeup_sheets(
    refl_dir: Path,
    hybrid_m102_dir: Path,
    seam_guarded_dir: Path,
    out_dir: Path,
) -> dict[str, str]:
    out_paths: dict[str, str] = {}
    configs = [
        (
            "m1_03_closeup_light.png",
            "#eef2f6",
            "#15202b",
            "#0d6e6e",
            "#ffffff",
            "M1-03 Đối chiếu cận cảnh hai vai & các đường nối (Nền sáng) · Phản chiếu vs Hybrid M1-02 vs Seam-Guarded M1-03",
        ),
        (
            "m1_03_closeup_dark.png",
            "#0f1722",
            "#eef4fa",
            "#67ecd1",
            "#1d2838",
            "M1-03 Đối chiếu cận cảnh hai vai & các đường nối (Nền tối) · Phản chiếu vs Hybrid M1-02 vs Seam-Guarded M1-03",
        ),
    ]
    col_titles = [
        "Không phục dựng",
        "Phản chiếu (M1)",
        "Kết hợp M1-02",
        "Sửa đường nối M1-03",
        "Đổi màu M1-03 vs M1-02",
    ]
    f_title = ev._load_font(17)
    f_hdr = ev._load_font(13)
    f_lbl = ev._load_font(12)

    for fname, bg_hex, fg_hex, acc_hex, card_hex, title in configs:
        left_w = 270
        cell_w, cell_h, pad, hdr_h = 192, 176, 10, 68
        w_tot = left_w + len(col_titles) * (cell_w + pad) + pad
        h_tot = hdr_h + len(M103_CLOSEUPS) * (cell_h + pad) + pad
        sheet = Image.new("RGB", (w_tot, h_tot), bg_hex)
        draw = ImageDraw.Draw(sheet)
        draw.text((16, 12), title, fill=fg_hex, font=f_title)
        for ci, ct in enumerate(col_titles):
            cx = left_w + ci * (cell_w + pad) + cell_w // 2
            draw.text((cx, 44), ct, fill=acc_hex, font=f_hdr, anchor="mt")

        for ri, (who, part, dx, angle, desc) in enumerate(M103_CLOSEUPS):
            top = hdr_h + ri * (cell_h + pad)
            f0 = ev.load_rgba(refl_dir / who / "checks" / f"{part}_{dx}_{angle}_0.png")
            f_ref = ev.load_rgba(refl_dir / who / "checks" / f"{part}_{dx}_{angle}_1.png")
            f_h0 = ev.load_rgba(hybrid_m102_dir / who / "checks" / f"{part}_{dx}_{angle}_1.png")
            f_sg = ev.load_rgba(seam_guarded_dir / who / "checks" / f"{part}_{dx}_{angle}_1.png")

            exposed = np.any(f0 != f_ref, axis=2) | np.any(f0 != f_sg, axis=2)
            diff_new = np.any(f_sg != f_h0, axis=2)
            ys, xs = np.where(exposed)
            if len(ys) == 0:
                m_l = ev.load_rgba(refl_dir / who / "layers" / f"{part}.png")[:, :, 3] >= 128
                ys, xs = np.where(m_l)
            h_im, w_im = f0.shape[:2]
            margin = 20
            box = (
                max(0, int(xs.min()) - margin),
                max(0, int(ys.min()) - margin),
                min(w_im, int(xs.max()) + 1 + margin),
                min(h_im, int(ys.max()) + 1 + margin),
            )

            diag = f_sg.copy()
            diag[:, :, :3] = (diag[:, :, :3].astype(np.uint16) // 2).astype(np.uint8)
            diag[exposed & (~diff_new)] = [95, 195, 175, 255]
            diag[diff_new] = [255, 175, 64, 255]

            draw.rectangle((10, top, left_w - 10, top + cell_h), fill=card_hex)
            draw.text((16, top + 10), f"{who} / {part} ({dx:+d}px, {angle:+d}°)", fill=acc_hex, font=f_lbl)
            words = desc.split()
            lines, cur = [], ""
            for wd in words:
                if len(cur) + len(wd) + 1 <= 35:
                    cur = (cur + " " + wd).strip()
                else:
                    lines.append(cur)
                    cur = wd
            if cur:
                lines.append(cur)
            for li, ln in enumerate(lines[:3]):
                draw.text((16, top + 34 + li * 18), ln, fill=fg_hex, font=f_lbl)
            draw.text((16, top + 102), f"Lộ phục dựng: {int(exposed.sum())} px", fill=fg_hex, font=f_lbl)
            draw.text((16, top + 122), f"Đổi màu M1-03 vs M1-02: {int(diff_new.sum())} px", fill=fg_hex, font=f_lbl)
            draw.text((16, top + 144), "Cam = đổi màu mới · Xanh = giữ M1-02", fill=acc_hex, font=f_lbl)

            for ci, arr in enumerate((f0, f_ref, f_h0, f_sg, diag)):
                left = left_w + ci * (cell_w + pad)
                draw.rectangle((left, top, left + cell_w, top + cell_h), fill=card_hex)
                crop = Image.fromarray(arr, mode="RGBA").crop(box)
                scale = min((cell_w - 10) / max(1, crop.width), (cell_h - 10) / max(1, crop.height))
                nw, nh = max(1, round(crop.width * scale)), max(1, round(crop.height * scale))
                resized = crop.resize((nw, nh), Image.Resampling.NEAREST)
                sheet.paste(resized, (left + (cell_w - nw) // 2, top + (cell_h - nh) // 2), resized)

        p_out = out_dir / fname
        sheet.save(p_out)
        out_paths[fname] = p_out.relative_to(ROOT).as_posix()
    return out_paths
