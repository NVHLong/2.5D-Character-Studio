"""M1-02 experimental regional recovery router, fallback handler, and evaluation runner.

Reuses verified adapters and LaMa subprocess rules from scripts/evaluate_m1_recovery.py:
  - Structural (part, occluder) routing without image-name, fixed-coordinate, or GT-color heuristics
  - Deterministic overlap resolution (no pixel blended twice)
  - Single-load batched LaMa subprocess with strict checkpoint path + SHA-256 verification
  - Automatic fallback to OpenCV Telea if LaMa checkpoint is missing, invalid, or inference fails
  - Shared M1 recovery masks and alpha preservation across reflection, telea, and hybrid branches
"""

from __future__ import annotations

import json
import math
import shutil
import sys
import time
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from scripts import evaluate_m1_recovery as ev

ROOT = ev.ROOT
DEFAULT_M1_RUN = ev.DEFAULT_M1_RUN
LAMA_CKPT_PATH = ev.LAMA_CKPT_PATH
EXPECTED_LAMA_CKPT_SHA256 = ev.EXPECTED_LAMA_CKPT_SHA256
DEFAULT_SEED = ev.DEFAULT_SEED
POSES = ev.POSES


def canonical_part(name: str) -> str:
    """Strip left_/right_ symmetry prefix for structural relation routing."""
    return name.removeprefix("left_").removeprefix("right_")


def donor_max_radius_px(donor_opaque: np.ndarray | None) -> float | None:
    if donor_opaque is None or not donor_opaque.any():
        return None
    dist = cv2.distanceTransform(donor_opaque.astype(np.uint8), cv2.DIST_L2, 5)
    return float(dist.max())


def select_hybrid_method(
    part: str,
    occluder: str,
    donor_opaque: np.ndarray | None = None,
    narrow_radius_threshold_px: float = 6.0,
) -> tuple[str, str, int]:
    """Select recovery method purely from (part, occluder) relation and donor geometry.

    NEVER inspects image filename, fixed coordinates, or pixels inside the masked region.
    Returns (method, reason, priority) where lower priority number wins on overlap.
    """
    p = canonical_part(part)
    o = canonical_part(occluder)

    if p == "belt":
        return (
            "telea",
            "Thắt lưng (belt): M1-01 xác nhận Telea ổn định hơn LaMa trên dải hẹp ít ngữ cảnh",
            10,
        )
    if (p == "thigh" and o == "shin") or (p == "shin" and o == "thigh"):
        return (
            "telea",
            "Đường nối đùi–cẳng chân: M1-01 xác nhận Telea đạt MAE thấp nhất và nhanh hơn ~17x",
            20,
        )
    if p == "rear_hem" and o == "hem":
        return (
            "telea",
            "Tà sau sát tà trước: M1-01 xác nhận Telea nhỉnh hơn LaMa ở ranh giới họa tiết tương phản cao",
            30,
        )
    if p == "torso":
        return (
            "lama",
            "Thân áo (torso): M1-01 xác nhận LaMa vượt trội trên các biên thân áo rộng có họa tiết",
            40,
        )
    if p == "thigh" and o == "hem":
        return (
            "lama",
            "Đùi sát tà trước: M1-01 xác nhận LaMa giảm mạnh sai số màu trên vùng chuyển sắc thuôn dài",
            50,
        )
    if p == "rear_hem" and o == "bag":
        return (
            "lama",
            "Tà sau sát túi: M1-01 xác nhận LaMa tái tạo nếp vải phẳng mượt nhất",
            60,
        )

    max_r = donor_max_radius_px(donor_opaque)
    if max_r is not None and max_r <= narrow_radius_threshold_px:
        return (
            "telea",
            f"Dải hẹp (bán kính lõi donor {max_r:.1f} px <= {narrow_radius_threshold_px:.1f} px): ưu tiên Telea",
            70,
        )

    return (
        "reflection",
        "Vùng chưa có bằng chứng che giả M1-01: giữ phản chiếu gốc",
        100,
    )


def resolve_disjoint_regions(
    subregions: list[dict[str, Any]], shape_hw: tuple[int, int]
) -> tuple[list[dict[str, Any]], int]:
    """Deterministically assign overlapping masks so each pixel belongs to at most one region.

    Higher priority (smaller priority integer, tie-break by occluder name) wins.
    Returns (resolved_list_with_assigned_mask, overlap_pixel_count).
    """
    ordered = sorted(subregions, key=lambda r: (int(r["priority"]), str(r["occluder"])))
    claimed = np.zeros(shape_hw, dtype=bool)
    overlap_pixels = 0
    resolved: list[dict[str, Any]] = []

    for item in ordered:
        raw_mask = item["mask"].astype(bool)
        if raw_mask.shape != shape_hw:
            raise ValueError(f"Subregion mask shape {raw_mask.shape} != {shape_hw}")
        overlap = raw_mask & claimed
        overlap_pixels += int(overlap.sum())
        assigned = raw_mask & (~claimed)
        claimed |= assigned
        entry = dict(item)
        entry["raw_pixels"] = int(raw_mask.sum())
        entry["overlap_dropped_pixels"] = int(overlap.sum())
        entry["assigned_pixels"] = int(assigned.sum())
        entry["assigned_mask"] = assigned
        resolved.append(entry)

    return resolved, overlap_pixels


def _run_lama_with_fallback(
    lama_cases: list[ev.OcclusionCase],
    work_dir: Path,
    seed: int,
    ckpt_path: Path,
) -> tuple[dict[str, np.ndarray], dict[str, Any]]:
    """Run LaMa batch once; return ({region_id: out_rgba}, meta). On error, returns empty outputs."""
    if not lama_cases:
        return {}, {
            "status": "not_needed",
            "model_load_s": 0.0,
            "peak_working_set_mib": 0.0,
            "regions": {},
        }
    meta = ev.run_lama_batch_subprocess(lama_cases, work_dir, seed=seed, ckpt_path=ckpt_path)
    if meta.get("status") != "ok":
        return {}, meta
    outputs: dict[str, np.ndarray] = {}
    for c in lama_cases:
        p = work_dir / "lama_worker" / f"{c.region_id}_out_rgba.png"
        if not p.is_file():
            meta["status"] = "error"
            meta["error"] = f"Missing LaMa output PNG: {p}"
            return {}, meta
        outputs[c.region_id] = ev.load_rgba(p)
    return outputs, meta


# ---------------------------------------------------------------------------
# Part A: Re-run the 8 synthetic occlusion cases with Hybrid + unique-7063 stats
# ---------------------------------------------------------------------------


def _aggregate_visits_and_unique(
    per_case_data: list[dict[str, Any]], method: str
) -> dict[str, Any]:
    """Compute visit-weighted totals AND unique-(character, part, y, x) deduplicated totals.

    When multiple masks cover the same (character, part, y, x), average per-visit errors at that
    coordinate first, then average across all unique positions (7,063 on the 8-case suite).
    """
    visit_err_sum = 0.0
    visit_sq_sum = 0.0
    visit_count = 0
    pos_abs: dict[tuple[str, str, int, int], list[float]] = {}
    pos_sq: dict[tuple[str, str, int, int], list[float]] = {}

    common_visit_err_sum = 0.0
    common_visit_sq_sum = 0.0
    common_visit_count = 0
    common_pos_abs: dict[tuple[str, str, int, int], list[float]] = {}
    common_pos_sq: dict[tuple[str, str, int, int], list[float]] = {}

    total_mask_px = 0
    total_filled_px = 0
    total_unfilled_px = 0
    total_inf_s = 0.0
    seam_edges_tot = 0
    seam_jump_sum = 0.0
    gt_jump_sum = 0.0
    seam_grad_sum = 0.0

    for item in per_case_data:
        ch = item["character"]
        part = item["part"]
        mask = item["mask"]
        common_mask = item["common_mask"]
        gt = item["gt_rgb"].astype(np.float64)
        pred = item["preds"][method].astype(np.float64)
        filled = item["filled"][method]
        bc = item["boundary_common"][method]

        n_m = int(mask.sum())
        n_f = int(filled.sum())
        total_mask_px += n_m
        total_filled_px += n_f
        total_unfilled_px += n_m - n_f
        total_inf_s += item["infer_s"][method]

        if bc["seam_edges"] > 0:
            seam_edges_tot += bc["seam_edges"]
            seam_jump_sum += bc["seam_jump_mae_rgb"] * bc["seam_edges"]
            gt_jump_sum += bc["gt_seam_jump_mae_rgb"] * bc["seam_edges"]
            seam_grad_sum += bc["seam_gradient_error_rgb"] * bc["seam_edges"]

        # Own filled mask (full 7,480 visits for Telea/LaMa/Hybrid; 5,709 for Reflection)
        ys, xs = np.where(filled)
        diff = np.abs(pred[ys, xs] - gt[ys, xs])
        abs_e = diff.mean(axis=-1)
        sq_e = ((pred[ys, xs] - gt[ys, xs]) ** 2).mean(axis=-1)
        visit_err_sum += float(abs_e.sum())
        visit_sq_sum += float(sq_e.sum())
        visit_count += len(ys)
        for y, x, ea, es in zip(ys.tolist(), xs.tolist(), abs_e.tolist(), sq_e.tolist()):
            key = (ch, part, y, x)
            pos_abs.setdefault(key, []).append(ea)
            pos_sq.setdefault(key, []).append(es)

        # Common intersection (5,709 visits)
        cys, cxs = np.where(common_mask)
        cdiff = np.abs(pred[cys, cxs] - gt[cys, cxs])
        cabs_e = cdiff.mean(axis=-1)
        csq_e = ((pred[cys, cxs] - gt[cys, cxs]) ** 2).mean(axis=-1)
        common_visit_err_sum += float(cabs_e.sum())
        common_visit_sq_sum += float(csq_e.sum())
        common_visit_count += len(cys)
        for y, x, ea, es in zip(cys.tolist(), cxs.tolist(), cabs_e.tolist(), csq_e.tolist()):
            key = (ch, part, y, x)
            common_pos_abs.setdefault(key, []).append(ea)
            common_pos_sq.setdefault(key, []).append(es)

    def _finish(err_sum: float, sq_sum: float, n: int) -> dict[str, Any]:
        if n == 0:
            return {"count": 0, "mae_rgb": None, "rmse_rgb": None, "psnr_db": None}
        mae = err_sum / n
        mse = sq_sum / n
        psnr = 10.0 * math.log10((255.0**2) / mse) if mse > 0 else float("inf")
        return {
            "count": n,
            "mae_rgb": round(mae, 3),
            "rmse_rgb": round(math.sqrt(mse), 3),
            "psnr_db": round(psnr, 3) if math.isfinite(psnr) else None,
        }

    def _finish_unique(
        pa: dict[tuple[str, str, int, int], list[float]],
        ps: dict[tuple[str, str, int, int], list[float]],
    ) -> dict[str, Any]:
        n = len(pa)
        if n == 0:
            return {"unique_positions": 0, "mae_rgb": None, "rmse_rgb": None, "psnr_db": None}
        mae = float(np.mean([float(np.mean(v)) for v in pa.values()]))
        mse = float(np.mean([float(np.mean(v)) for v in ps.values()]))
        psnr = 10.0 * math.log10((255.0**2) / mse) if mse > 0 else float("inf")
        return {
            "unique_positions": n,
            "mae_rgb": round(mae, 3),
            "rmse_rgb": round(math.sqrt(mse), 3),
            "psnr_db": round(psnr, 3) if math.isfinite(psnr) else None,
        }

    return {
        "total_mask_visits": total_mask_px,
        "filled_visits": total_filled_px,
        "unfilled_visits": total_unfilled_px,
        "fill_rate": round(total_filled_px / total_mask_px, 4) if total_mask_px else 0.0,
        "duplicate_filled_visits": visit_count - len(pos_abs),
        "own_filled_by_visit": _finish(visit_err_sum, visit_sq_sum, visit_count),
        "own_filled_by_unique_position": _finish_unique(pos_abs, pos_sq),
        "common_by_visit": _finish(common_visit_err_sum, common_visit_sq_sum, common_visit_count),
        "common_by_unique_position": _finish_unique(common_pos_abs, common_pos_sq),
        "boundary_common": {
            "seam_edges": seam_edges_tot,
            "seam_jump_mae_rgb": round(seam_jump_sum / seam_edges_tot, 3) if seam_edges_tot else None,
            "gt_seam_jump_mae_rgb": round(gt_jump_sum / seam_edges_tot, 3) if seam_edges_tot else None,
            "seam_gradient_error_rgb": round(seam_grad_sum / seam_edges_tot, 3) if seam_edges_tot else None,
        },
        "total_inference_s": round(total_inf_s, 4),
    }


def run_synthetic_hybrid_benchmark(
    m1_run_dir: Path,
    out_dir: Path,
    seed: int = DEFAULT_SEED,
    lama_ckpt_path: Path = LAMA_CKPT_PATH,
) -> dict[str, Any]:
    """Re-run the 8 synthetic occlusion cases comparing reflection, telea, lama, and hybrid.

    Hybrid routes strictly by select_hybrid_method(part, neighbor, visible_donor) without reading
    any masked pixels. Falls back to Telea if LaMa checkpoint/inference fails.
    """
    bench_dir = out_dir / "synthetic_benchmark"
    bench_dir.mkdir(parents=True, exist_ok=True)
    cases = ev.build_occlusion_cases(m1_run_dir, seed=seed)

    # Determine hybrid routing BEFORE running solvers (purely from part, neighbor, visible donor)
    routing: dict[str, dict[str, Any]] = {}
    lama_hybrid_cases: list[ev.OcclusionCase] = []
    for c in cases:
        visible_donor = (c.masked_input_rgba[:, :, 3] == 255) & (~c.mask)
        req_method, reason, prio = select_hybrid_method(c.part, c.neighbor, visible_donor)
        routing[c.region_id] = {
            "requested_method": req_method,
            "reason": reason,
            "priority": prio,
        }
        if req_method == "lama":
            lama_hybrid_cases.append(c)

    # Run Reflection and Telea on all 8 cases in parent process
    refl_res: dict[str, tuple[np.ndarray, np.ndarray, float]] = {}
    telea_res: dict[str, tuple[np.ndarray, np.ndarray, float]] = {}
    for c in cases:
        refl_res[c.region_id] = ev.run_reflection_adapter(
            c.masked_input_rgba, c.mask, c.reflection_limit_px, c.orig_alpha
        )
        telea_res[c.region_id] = ev.run_telea_adapter(
            c.masked_input_rgba, c.mask, c.orig_alpha, radius=3
        )
    parent_peak_mib = ev.get_peak_working_set_mib()

    # Run LaMa once for the hybrid-selected subset (batch load once)
    lama_outputs, lama_meta = _run_lama_with_fallback(
        lama_hybrid_cases, bench_dir / "hybrid_lama", seed=seed, ckpt_path=lama_ckpt_path
    )
    lama_ok = lama_meta.get("status") in ("ok", "not_needed")
    fallback_triggered = not lama_ok

    per_case_records: list[dict[str, Any]] = []
    per_case_eval_arrays: list[dict[str, Any]] = []

    for c in cases:
        rid = c.region_id
        out_r, fill_r, dt_r = refl_res[rid]
        out_t, fill_t, dt_t = telea_res[rid]
        route = routing[rid]
        req = route["requested_method"]

        if req == "lama":
            if lama_ok and rid in lama_outputs:
                out_h = lama_outputs[rid]
                fill_h = c.mask.copy()
                dt_h = float(lama_meta["regions"][rid]["inference_s"])
                applied = "lama"
                fb_reason = None
            else:
                out_h, fill_h, dt_h = out_t, fill_t, dt_t
                applied = "telea"
                fb_reason = lama_meta.get("error", "LaMa subprocess failed")
        elif req == "telea":
            out_h, fill_h, dt_h = out_t, fill_t, dt_t
            applied = "telea"
            fb_reason = None
        else:
            out_h, fill_h, dt_h = out_r, fill_r, dt_r
            applied = "reflection"
            fb_reason = None

        common_mask = fill_r & fill_t & fill_h
        visible_donor = (c.masked_input_rgba[:, :, 3] == 255) & (~c.mask)
        vis_rgb = c.masked_input_rgba[:, :, :3]
        gt_rgb = c.gt_rgb_only

        methods_out = {
            "reflection": (out_r, fill_r, dt_r),
            "telea": (out_t, fill_t, dt_t),
            "hybrid": (out_h, fill_h, dt_h),
        }
        rec_methods: dict[str, Any] = {}
        bc_map: dict[str, Any] = {}
        for mname, (o_rgba, fl, dt) in methods_out.items():
            integrity = ev.check_outside_mask_and_canvas(o_rgba, c.orig_rgba_for_scoring, c.mask)
            if not integrity["integrity_ok"]:
                raise RuntimeError(f"Synthetic benchmark integrity failed on {rid}/{mname}: {integrity}")
            bc = ev._boundary_continuity_metrics(o_rgba[:, :, :3], gt_rgb, vis_rgb, visible_donor, common_mask)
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
                "region_id": rid,
                "character": c.character,
                "part": c.part,
                "neighbor": c.neighbor,
                "texture_class": c.texture_class,
                "mask_pixels": int(c.mask.sum()),
                "common_pixels": int(common_mask.sum()),
                "hybrid_routing": {
                    "requested_method": req,
                    "applied_method": applied,
                    "reason": route["reason"],
                    "fallback_reason": fb_reason,
                },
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
                "preds": {
                    "reflection": out_r[:, :, :3],
                    "telea": out_t[:, :, :3],
                    "hybrid": out_h[:, :, :3],
                },
                "filled": {"reflection": fill_r, "telea": fill_t, "hybrid": fill_h},
                "boundary_common": bc_map,
                "infer_s": {"reflection": dt_r, "telea": dt_t, "hybrid": dt_h},
            }
        )

    aggregates = {
        m: _aggregate_visits_and_unique(per_case_eval_arrays, m)
        for m in ("reflection", "telea", "hybrid")
    }

    result = {
        "seed": seed,
        "case_count": len(cases),
        "fallback_triggered": fallback_triggered,
        "process_resources": {
            "parent_peak_working_set_mib": parent_peak_mib,
            "hybrid_lama_subprocess": {k: v for k, v in lama_meta.items() if k != "regions"},
        },
        "aggregates": aggregates,
        "cases": per_case_records,
    }
    (bench_dir / "synthetic_hybrid_results.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False), encoding="utf8"
    )
    return result


# ---------------------------------------------------------------------------
# Part B: Real M1 pilot branch builder (reflection / telea / hybrid)
# ---------------------------------------------------------------------------


def _copy_immutable_case_assets(src_char: Path, dst_char: Path) -> None:
    """Copy read-only layers, masks, base images, metadata, and motion below/above."""
    dst_char.mkdir(parents=True, exist_ok=True)
    for fname in ("original.png", "foreground_mask.png", "reassembled.png", "difference.png", "metadata.json"):
        shutil.copyfile(src_char / fname, dst_char / fname)
    for sub in ("layers", "masks"):
        shutil.copytree(src_char / sub, dst_char / sub, dirs_exist_ok=True)
    for part_dir in sorted((src_char / "motion").iterdir()):
        if not part_dir.is_dir():
            continue
        dst_part = dst_char / "motion" / part_dir.name
        dst_part.mkdir(parents=True, exist_ok=True)
        for key in ("below.png", "above.png"):
            shutil.copyfile(part_dir / key, dst_part / key)


def build_real_pilot_branch(
    source_m1_dir: Path,
    branch_dir: Path,
    mode: str,
    seed: int = DEFAULT_SEED,
    lama_ckpt_path: Path = LAMA_CKPT_PATH,
) -> dict[str, Any]:
    """Build a Godot-ready M1 bundle in branch_dir using shared masks from source_m1_dir.

    mode: 'reflection' | 'telea' | 'hybrid'
    NEVER modifies source_m1_dir, original layers, residual, masks, or pivots.
    """
    if mode not in ("reflection", "telea", "hybrid"):
        raise ValueError(f"Unsupported recovery mode: {mode}")

    t_branch = time.perf_counter()
    branch_dir.mkdir(parents=True, exist_ok=True)
    cases_map = json.loads((source_m1_dir / "cases.json").read_text(encoding="utf8"))
    (branch_dir / "cases.json").write_text(
        json.dumps(cases_map, indent=2, ensure_ascii=False), encoding="utf8"
    )

    # Phase 1: Prepare per-character layer/mask inventories and collect all LaMa jobs in one batch
    char_plans: dict[str, Any] = {}
    lama_batch_cases: list[ev.OcclusionCase] = []

    for character in ("front", "crossed"):
        src_char = source_m1_dir / character
        dst_char = branch_dir / character
        _copy_immutable_case_assets(src_char, dst_char)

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
        not_applicable: list[dict[str, Any]] = []

        # Explicitly note belt on front (0 recovery mask pixels in M1 pilot)
        for candidate_part in sorted(layers):
            if candidate_part not in masks or not (masks[candidate_part] > 0).any():
                if canonical_part(candidate_part) in ("belt", "torso", "thigh", "rear_hem"):
                    not_applicable.append(
                        {
                            "part": candidate_part,
                            "reason": "Không có mặt nạ phục dựng trong mốc M1 (không phải donor trong families của scripts/m1.py)",
                        }
                    )

        for part, mask_u8 in sorted(masks.items()):
            mask_bool = mask_u8 > 0
            if not mask_bool.any():
                continue
            donor_rgba = layers[part]
            donor_opaque = donor_rgba[:, :, 3] == 255
            h, w = mask_u8.shape

            # Partition existing M1 mask by occluder layer (each pixel belongs to one occluder)
            raw_subregions: list[dict[str, Any]] = []
            for occ_name, occ_rgba in sorted(layers.items()):
                if occ_name == part:
                    continue
                sub = mask_bool & (occ_rgba[:, :, 3] > 0)
                if not sub.any():
                    continue
                if mode == "reflection":
                    req, reason, prio = ("reflection", "Phương án đối chứng phản chiếu gốc M1", 100)
                elif mode == "telea":
                    req, reason, prio = ("telea", "Phương án toàn bộ OpenCV Telea trên mặt nạ M1 chung", 50)
                else:
                    req, reason, prio = select_hybrid_method(part, occ_name, donor_opaque)
                raw_subregions.append(
                    {
                        "occluder": occ_name,
                        "mask": sub,
                        "requested_method": req,
                        "reason": reason,
                        "priority": prio,
                    }
                )

            resolved, overlap_px = resolve_disjoint_regions(raw_subregions, (h, w))
            assigned_union = np.zeros((h, w), dtype=bool)
            for r in resolved:
                assigned_union |= r["assigned_mask"]
            if not np.array_equal(assigned_union, mask_bool):
                raise RuntimeError(
                    f"Mask partition mismatch on {character}/{part}: "
                    f"unexplained={int((mask_bool & ~assigned_union).sum())}"
                )

            needs_lama = any(r["requested_method"] == "lama" and r["assigned_pixels"] > 0 for r in resolved)
            job_id = f"{character}__{part}"
            if needs_lama:
                # Donor layer is strictly separate from occluders; mask is strictly outside donor
                masked_input = ev.prepare_masked_input(donor_rgba, mask_bool)
                # Build OcclusionCase passing ONLY donor_rgba (zero occluder RGB!)
                lama_batch_cases.append(
                    ev.OcclusionCase(
                        region_id=job_id,
                        character=character,
                        part=part,
                        neighbor="multi",
                        strip_width_px=0,
                        reflection_limit_px=0,
                        texture_class="real_m1_mask",
                        note=f"Real M1 hidden mask for {character}/{part}",
                        seed=seed,
                        canvas_hw=(h, w),
                        mask=mask_bool,
                        masked_input_rgba=masked_input,
                        orig_alpha=mask_u8.copy(),
                        gt_rgb_only=np.zeros((h, w, 3), dtype=np.uint8),
                        orig_rgba_for_scoring=donor_rgba,
                        metadata={},
                    )
                )

            part_plans[part] = {
                "job_id": job_id,
                "mask_u8": mask_u8,
                "mask_bool": mask_bool,
                "donor_rgba": donor_rgba,
                "base_recovered": base_recovered[part],
                "subregions": resolved,
                "overlap_resolved_pixels": overlap_px,
            }

        char_plans[character] = {
            "layers": layers,
            "part_plans": part_plans,
            "not_applicable": not_applicable,
        }

    # Phase 2: Execute single batched LaMa subprocess for all LaMa-routed real masks
    lama_outputs, lama_meta = _run_lama_with_fallback(
        lama_batch_cases, branch_dir / "_lama_batch", seed=seed, ckpt_path=lama_ckpt_path
    )
    lama_ok = lama_meta.get("status") in ("ok", "not_needed")
    fallback_triggered = bool(lama_batch_cases) and (not lama_ok)

    # Phase 3: Materialize recovered/<part>.png, recovered.png, motion/<part>/{fixed,extension}.png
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
        method_pixel_totals = {"reflection": 0, "telea": 0, "lama": 0}
        total_telea_s = 0.0
        total_refl_s = 0.0
        total_lama_s = 0.0

        for part, pp in plan["part_plans"].items():
            mask_u8 = pp["mask_u8"]
            mask_bool = pp["mask_bool"]
            donor_rgba = pp["donor_rgba"]
            base_rec = pp["base_recovered"]
            job_id = pp["job_id"]

            # Compute Telea once per part if any subregion needs Telea (or fallback from LaMa)
            needs_telea = any(
                (r["requested_method"] == "telea")
                or (r["requested_method"] == "lama" and (not lama_ok or job_id not in lama_outputs))
                for r in pp["subregions"]
                if r["assigned_pixels"] > 0
            )
            telea_rgba = None
            telea_dt = 0.0
            if needs_telea:
                # Strict donor-only input: donor_rgba has alpha=0 inside mask_bool (mask is under occluder)
                telea_rgba, _, telea_dt = ev.run_telea_adapter(
                    ev.prepare_masked_input(donor_rgba, mask_bool),
                    mask_bool,
                    target_alpha=mask_u8,
                    radius=3,
                )
                total_telea_s += telea_dt

            lama_rgba = lama_outputs.get(job_id) if lama_ok else None
            lama_dt = (
                float(lama_meta["regions"][job_id]["inference_s"])
                if (lama_ok and job_id in lama_meta.get("regions", {}))
                else 0.0
            )
            total_lama_s += lama_dt

            patch = np.zeros_like(target)
            sub_records: list[dict[str, Any]] = []
            written = np.zeros(mask_bool.shape, dtype=bool)

            for r in pp["subregions"]:
                amask = r["assigned_mask"]
                apx = r["assigned_pixels"]
                if apx == 0:
                    continue
                if np.any(written & amask):
                    raise RuntimeError(f"Double write attempted on {character}/{part}/{r['occluder']}")

                req = r["requested_method"]
                fb_reason = None
                if req == "lama":
                    if lama_rgba is not None:
                        patch[amask, :3] = lama_rgba[amask, :3]
                        applied = "lama"
                    else:
                        assert telea_rgba is not None
                        patch[amask, :3] = telea_rgba[amask, :3]
                        applied = "telea"
                        fb_reason = lama_meta.get("error", "LaMa subprocess failed")
                elif req == "telea":
                    assert telea_rgba is not None
                    patch[amask, :3] = telea_rgba[amask, :3]
                    applied = "telea"
                else:
                    t_r0 = time.perf_counter()
                    patch[amask, :3] = base_rec[amask, :3]
                    total_refl_s += time.perf_counter() - t_r0
                    applied = "reflection"

                # Preserve exact alpha from shared M1 recovery mask
                patch[amask, 3] = mask_u8[amask]
                written |= amask
                method_pixel_totals[applied] += apx
                sub_records.append(
                    {
                        "occluder": r["occluder"],
                        "pixels": apx,
                        "overlap_dropped_pixels": r["overlap_dropped_pixels"],
                        "requested_method": req,
                        "applied_method": applied,
                        "reason": r["reason"],
                        "fallback_reason": fb_reason,
                        "confidence": "low",
                    }
                )

            # Strict mask & alpha integrity assertions
            if not np.array_equal(patch[:, :, 3], mask_u8):
                raise RuntimeError(f"Alpha mismatch on {character}/{part}")
            if np.any(patch[~mask_bool] != 0):
                raise RuntimeError(f"Non-zero pixels outside allowed mask on {character}/{part}")
            if np.any((patch[:, :, 3] > 0) & ((target[:, :, 3] != 255) | (donor_rgba[:, :, 3] > 0) | (total_recovered[:, :, 3] > 0))):
                raise RuntimeError(f"Invalid hidden support on {character}/{part}")

            total_recovered[mask_bool] = patch[mask_bool]
            patches[part] = patch
            ev.save_png(dst_char / "recovered" / f"{part}.png", patch)

            # Diff count vs baseline reflection RGB inside mask
            rgb_changed_vs_refl = int(np.any(patch[mask_bool, :3] != base_rec[mask_bool, :3], axis=-1).sum())
            manifest_parts[part] = {
                "mask_pixels": int(mask_bool.sum()),
                "overlap_resolved_pixels": pp["overlap_resolved_pixels"],
                "rgb_changed_vs_reflection_pixels": rgb_changed_vs_refl,
                "telea_inference_s": round(telea_dt, 4),
                "lama_inference_s": round(lama_dt, 4),
                "confidence": "low",
                "anatomy_verified": False,
                "subregions": sub_records,
            }

        ev.save_png(dst_char / "recovered.png", total_recovered)

        # Rebuild motion/<part>/{fixed,extension}.png identically to scripts/m1.py
        for k in cases_map[character]:
            m_layer = layers[k][:, :, 3] > 0
            fixed = total_recovered.copy()
            fixed[~m_layer] = 0
            extension = patches.get(k, np.zeros_like(target))
            ev.save_png(dst_char / "motion" / k / "fixed.png", fixed)
            ev.save_png(dst_char / "motion" / k / "extension.png", extension)

        # Copy quality_report base (motion metrics filled after Godot check)
        base_qr = json.loads((src_char / "quality_report.json").read_text(encoding="utf8"))
        base_qr["recovery_mode"] = mode
        base_qr["confidence"] = "low"
        base_qr["anatomy_verified"] = False
        (dst_char / "quality_report.json").write_text(
            json.dumps(base_qr, indent=2, ensure_ascii=False), encoding="utf8"
        )

        char_manifest = {
            "character": character,
            "mode": mode,
            "confidence": "low",
            "anatomy_verified": False,
            "total_recovered_pixels": int((total_recovered[:, :, 3] > 0).sum()),
            "pixels_by_applied_method": method_pixel_totals,
            "timings_s": {
                "reflection_copy_s": round(total_refl_s, 4),
                "telea_inference_s": round(total_telea_s, 4),
                "lama_inference_s": round(total_lama_s, 4),
            },
            "not_applicable_regions": plan["not_applicable"],
            "parts": manifest_parts,
        }
        (dst_char / "recovery_manifest.json").write_text(
            json.dumps(char_manifest, indent=2, ensure_ascii=False), encoding="utf8"
        )
        char_manifests[character] = char_manifest

    parent_peak_mib = ev.get_peak_working_set_mib()
    branch_summary = {
        "mode": mode,
        "branch_dir": branch_dir.relative_to(ROOT).as_posix()
        if branch_dir.is_relative_to(ROOT)
        else str(branch_dir),
        "source_m1_dir": source_m1_dir.relative_to(ROOT).as_posix()
        if source_m1_dir.is_relative_to(ROOT)
        else str(source_m1_dir),
        "fallback_triggered": fallback_triggered,
        "build_elapsed_s": round(time.perf_counter() - t_branch, 4),
        "process_resources": {
            "parent_peak_working_set_mib": parent_peak_mib,
            "lama_subprocess": {k: v for k, v in lama_meta.items() if k != "regions"},
        },
        "characters": char_manifests,
    }
    (branch_dir / "branch_manifest.json").write_text(
        json.dumps(branch_summary, indent=2, ensure_ascii=False), encoding="utf8"
    )
    return branch_summary


# ---------------------------------------------------------------------------
# Part C: Verify Godot 190-frame renders & generate close-up light/dark sheets
# ---------------------------------------------------------------------------


def verify_godot_branch(
    branch_dir: Path,
    baseline_dir: Path = DEFAULT_M1_RUN,
    sentinel_dir: Path | None = None,
    expect_unchanged_alpha: bool = True,
    expect_unchanged_near: bool = True,
) -> dict[str, Any]:
    """Verify Godot 190-frame renders using an INDEPENDENT white/black sentinel oracle.

    The allowed recovery-exposed region is computed strictly from two independent sentinel renders
    (sentinel_dir/white and sentinel_dir/black where positive-alpha pixels of motion/*/fixed.png
    and extension.png are filled with RGB 255 and RGB 0 while keeping alpha):
        allowed_mask = np.any(f_white != f_black, axis=2)
    Never derives allowed_mask from the branch under test.
    """
    if sentinel_dir is None:
        raise ValueError(
            "verify_godot_branch requires sentinel_dir containing independent white/ and black/ Godot renders"
        )
    white_dir = sentinel_dir / "white"
    black_dir = sentinel_dir / "black"
    if not white_dir.is_dir() or not black_dir.is_dir():
        raise FileNotFoundError(f"Missing sentinel white/ or black/ directories under {sentinel_dir}")

    def _read_log(p: Path) -> str:
        if not p.is_file():
            return ""
        raw = p.read_bytes()
        if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
            return raw.decode("utf-16", errors="replace")
        return raw.decode("utf8", errors="replace")

    check_text = _read_log(branch_dir / "check.log")
    godot_190_ok = ("M1_CHECK_OK 190" in check_text) and ("ERROR:" not in check_text)
    white_ok = ("M1_CHECK_OK 190" in _read_log(white_dir / "check.log")) and ("ERROR:" not in _read_log(white_dir / "check.log"))
    black_ok = ("M1_CHECK_OK 190" in _read_log(black_dir / "check.log")) and ("ERROR:" not in _read_log(black_dir / "check.log"))

    cases_map = json.loads((branch_dir / "cases.json").read_text(encoding="utf8"))
    characters_out: dict[str, Any] = {}
    violations: list[dict[str, Any]] = []
    if not godot_190_ok:
        violations.append({"scope": "godot_check_log", "branch": str(branch_dir)})
    if not (white_ok and black_ok):
        violations.append({"scope": "sentinel_check_log", "white_ok": white_ok, "black_ok": black_ok})

    for character, parts in cases_map.items():
        b_char = branch_dir / character
        ref_char = baseline_dir / character
        w_char = white_dir / character
        k_char = black_dir / character

        target = ev.load_rgba(b_char / "reassembled.png")
        ref_target = ev.load_rgba(ref_char / "reassembled.png")
        neutral_exact = bool(np.array_equal(target, ref_target))
        if not neutral_exact:
            violations.append({"scope": "neutral_reassembled", "character": character})

        pose_keys = [f"{dx}_{angle}" for dx, angle in POSES]
        metric_keys = ("before", "after", "near_before", "near_after", "exposed_recovery")
        per_pose = {pk: {mk: 0 for mk in metric_keys} for pk in pose_keys}
        per_layer: dict[str, Any] = {}
        foreground_violations = 0
        off_frame_violations = 0
        alpha_violations = 0
        introduced_holes_total = 0
        changed_vs_baseline_frames_px = 0
        outside_allowed_changes = 0
        total_allowed_oracle_px = 0

        for k in parts:
            moving = ev.load_rgba(b_char / "layers" / f"{k}.png")[:, :, 3] >= 128
            static = (target[:, :, 3] >= 128) & (~moving)
            near = moving & (cv2.distanceTransform((~static).astype(np.uint8), cv2.DIST_L2, 5) <= 10.0)
            top = ev.load_rgba(ref_char / "motion" / k / "above.png")[:, :, 3] == 255
            per_layer[k] = {}

            for dx, angle in POSES:
                pk = f"{dx}_{angle}"
                f0 = ev.load_rgba(b_char / "checks" / f"{k}_{dx}_{angle}_0.png")
                f1 = ev.load_rgba(b_char / "checks" / f"{k}_{dx}_{angle}_1.png")
                ref_f0 = ev.load_rgba(ref_char / "checks" / f"{k}_{dx}_{angle}_0.png")
                ref_f1 = ev.load_rgba(ref_char / "checks" / f"{k}_{dx}_{angle}_1.png")
                f_white = ev.load_rgba(w_char / "checks" / f"{k}_{dx}_{angle}_1.png")
                f_black = ev.load_rgba(k_char / "checks" / f"{k}_{dx}_{angle}_1.png")

                # 1. Independent allowed recovery region strictly from white vs black sentinel renders
                allowed_mask = np.any(f_white != f_black, axis=2)
                total_allowed_oracle_px += int(allowed_mask.sum())

                # 2. Recovery-OFF frame must match baseline recovery-OFF frame byte-for-byte
                off_diff_px = int(np.any(f0 != ref_f0, axis=2).sum())
                if off_diff_px > 0:
                    off_frame_violations += off_diff_px
                    violations.append(
                        {"scope": "off_frame_mismatch", "character": character, "part": k, "pose": pk, "px": off_diff_px}
                    )

                # 3. Upper layers (including weapons) must remain 100% untouched vs baseline target
                top_bad_0 = int(np.any(f0[top] != ref_target[top], axis=-1).sum())
                top_bad_1 = int(np.any(f1[top] != ref_target[top], axis=-1).sum())
                if top_bad_0 > 0 or top_bad_1 > 0:
                    foreground_violations += top_bad_0 + top_bad_1
                    violations.append(
                        {
                            "scope": "protected_foreground",
                            "character": character,
                            "part": k,
                            "pose": pk,
                            "px_off": top_bad_0,
                            "px_on": top_bad_1,
                        }
                    )

                # 4. Alpha channel must match baseline alpha byte-for-byte (when mask/alpha unchanged)
                alpha_diff_px = int((f1[:, :, 3] != ref_f1[:, :, 3]).sum())
                if expect_unchanged_alpha and alpha_diff_px > 0:
                    alpha_violations += alpha_diff_px
                    violations.append(
                        {"scope": "alpha_mismatch", "character": character, "part": k, "pose": pk, "px": alpha_diff_px}
                    )

                # 5. Strictly 0 pixel changes outside the independent sentinel allowed_mask
                diff_vs_ref = np.any(f1 != ref_f1, axis=2)
                bad_outside = int((diff_vs_ref & (~allowed_mask)).sum())
                outside_allowed_changes += bad_outside
                if bad_outside > 0:
                    violations.append(
                        {"scope": "outside_allowed_change", "character": character, "part": k, "pose": pk, "px": bad_outside}
                    )
                changed_vs_baseline_frames_px += int(diff_vs_ref.sum())

                # 6. Hole counts & regression check
                h0 = moving & (f0[:, :, 3] < 128)
                h1 = moving & (f1[:, :, 3] < 128)
                intro = int((h1 & (~h0)).sum())
                introduced_holes_total += intro
                if intro > 0:
                    violations.append({"scope": "introduced_holes", "character": character, "part": k, "pose": pk, "px": intro})

                row = {
                    "before": int(h0.sum()),
                    "after": int(h1.sum()),
                    "near_before": int((near & h0).sum()),
                    "near_after": int((near & h1).sum()),
                    "exposed_recovery": int(np.any(f0 != f1, axis=2).sum()),
                    "sentinel_allowed_px": int(allowed_mask.sum()),
                    "diff_px_vs_reflection_frame": int(diff_vs_ref.sum()),
                }
                per_layer[k][pk] = row
                for mk in metric_keys:
                    per_pose[pk][mk] += row[mk]

        grand = {mk: sum(per_pose[pk][mk] for pk in pose_keys) for mk in metric_keys}
        characters_out[character] = {
            "neutral_exact_match": neutral_exact,
            "off_frame_violations": off_frame_violations,
            "foreground_violations": foreground_violations,
            "alpha_violations": alpha_violations,
            "introduced_holes": introduced_holes_total,
            "outside_allowed_changes": outside_allowed_changes,
            "total_sentinel_allowed_px": total_allowed_oracle_px,
            "total_changed_pixels_vs_reflection_frames": changed_vs_baseline_frames_px,
            "per_pose": per_pose,
            "grand_totals": grand,
            "per_layer": per_layer,
        }

    front_near = characters_out["front"]["grand_totals"]["near_after"]
    crossed_near = characters_out["crossed"]["grand_totals"]["near_after"]
    expected_near_match = (front_near == 17321) and (crossed_near == 789)
    if expect_unchanged_near and not expected_near_match:
        violations.append(
            {"scope": "near_after_mismatch", "front_near_after": front_near, "crossed_near_after": crossed_near}
        )

    return {
        "branch_dir": branch_dir.relative_to(ROOT).as_posix()
        if branch_dir.is_relative_to(ROOT)
        else str(branch_dir),
        "sentinel_dir": sentinel_dir.relative_to(ROOT).as_posix()
        if sentinel_dir.is_relative_to(ROOT)
        else str(sentinel_dir),
        "godot_190_ok": godot_190_ok,
        "sentinel_190_ok": white_ok and black_ok,
        "expected_near_match": expected_near_match,
        "front_near_after": front_near,
        "crossed_near_after": crossed_near,
        "violations": violations,
        "all_checks_ok": godot_190_ok and white_ok and black_ok and (not expect_unchanged_near or expected_near_match) and len(violations) == 0,
        "characters": characters_out,
    }


CLOSEUP_SAMPLES = [
    ("front", "belt", 0, 6, "Thắt lưng (+6°) → lộ thân áo (LaMa) & tà trước"),
    ("front", "left_upper_arm", 9, 0, "Bắp tay trái (+9 px) → lộ thân áo (LaMa)"),
    ("front", "hem", 9, 0, "Tà trước (+9 px) → lộ đùi trái/phải (LaMa)"),
    ("front", "left_shin", 9, 0, "Cẳng chân trái (+9 px) → khớp gối đùi–cẳng chân (Telea)"),
    ("crossed", "rear_hem", -9, 0, "Tà sau crossed (-9 px) → biên sát túi (LaMa)"),
    ("crossed", "rear_hem", 0, 6, "Tà sau crossed (+6°) → biên sát tà trước (Telea)"),
]


def render_motion_closeup_sheets(
    branches: dict[str, Path],
    out_dir: Path,
) -> dict[str, str]:
    """Render side-by-side Godot dynamic frame closeups on light & dark backgrounds."""
    out_paths: dict[str, str] = {}
    configs = [
        (
            "motion_closeup_light.png",
            "#eef2f6",
            "#15202b",
            "#0d6e6e",
            "#ffffff",
            "M1-02 Cận cảnh khung chuyển động Godot (Nền sáng) · Không phục dựng vs Phản chiếu vs Telea vs Kết hợp",
        ),
        (
            "motion_closeup_dark.png",
            "#0f1722",
            "#eef4fa",
            "#67ecd1",
            "#1d2838",
            "M1-02 Cận cảnh khung chuyển động Godot (Nền tối) · Không phục dựng vs Phản chiếu vs Telea vs Kết hợp",
        ),
    ]
    col_titles = [
        "Không phục dựng",
        "Phản chiếu (M1)",
        "OpenCV Telea",
        "Kết hợp (Hybrid)",
        "Vùng thay đổi (Hybrid vs Refl)",
    ]
    f_title = ev._load_font(18)
    f_hdr = ev._load_font(14)
    f_lbl = ev._load_font(12)

    for fname, bg_hex, fg_hex, acc_hex, card_hex, title in configs:
        left_w = 260
        cell_w, cell_h, pad, hdr_h = 200, 190, 12, 72
        n_rows = len(CLOSEUP_SAMPLES)
        w_tot = left_w + len(col_titles) * (cell_w + pad) + pad
        h_tot = hdr_h + n_rows * (cell_h + pad) + pad
        sheet = Image.new("RGB", (w_tot, h_tot), bg_hex)
        draw = ImageDraw.Draw(sheet)
        draw.text((16, 14), title, fill=fg_hex, font=f_title)
        for ci, ct in enumerate(col_titles):
            cx = left_w + ci * (cell_w + pad) + cell_w // 2
            draw.text((cx, 46), ct, fill=acc_hex, font=f_hdr, anchor="mt")

        for ri, (who, part, dx, angle, desc) in enumerate(CLOSEUP_SAMPLES):
            top = hdr_h + ri * (cell_h + pad)
            f0 = ev.load_rgba(branches["reflection"] / who / "checks" / f"{part}_{dx}_{angle}_0.png")
            f_ref = ev.load_rgba(branches["reflection"] / who / "checks" / f"{part}_{dx}_{angle}_1.png")
            f_tel = ev.load_rgba(branches["telea"] / who / "checks" / f"{part}_{dx}_{angle}_1.png")
            f_hyb = ev.load_rgba(branches["hybrid"] / who / "checks" / f"{part}_{dx}_{angle}_1.png")

            exposed = np.any(f0 != f_ref, axis=2) | np.any(f0 != f_hyb, axis=2)
            diff_hr = np.any(f_hyb != f_ref, axis=2)
            ys, xs = np.where(exposed)
            if len(ys) == 0:
                m_l = ev.load_rgba(branches["reflection"] / who / "layers" / f"{part}.png")[:, :, 3] >= 128
                ys, xs = np.where(m_l)
            h_im, w_im = f0.shape[:2]
            margin = 22
            box = (
                max(0, int(xs.min()) - margin),
                max(0, int(ys.min()) - margin),
                min(w_im, int(xs.max()) + 1 + margin),
                min(h_im, int(ys.max()) + 1 + margin),
            )

            # Diagnostic heatmap highlighting where Hybrid differs from Reflection
            diag = f_hyb.copy()
            diag[:, :, :3] = (diag[:, :, :3].astype(np.uint16) // 2).astype(np.uint8)
            diag[exposed & (~diff_hr)] = [95, 195, 175, 255]
            diag[diff_hr] = [255, 175, 64, 255]

            draw.rectangle((10, top, left_w - 10, top + cell_h), fill=card_hex)
            draw.text((18, top + 12), f"{who} / {part} ({dx:+d}px, {angle:+d}°)", fill=acc_hex, font=f_lbl)
            # Wrap description cleanly
            words = desc.split()
            lines, cur = [], ""
            for wd in words:
                if len(cur) + len(wd) + 1 <= 34:
                    cur = (cur + " " + wd).strip()
                else:
                    lines.append(cur)
                    cur = wd
            if cur:
                lines.append(cur)
            for li, ln in enumerate(lines[:4]):
                draw.text((18, top + 36 + li * 18), ln, fill=fg_hex, font=f_lbl)
            draw.text((18, top + 122), f"Lộ phục dựng: {int(exposed.sum())} px", fill=fg_hex, font=f_lbl)
            draw.text((18, top + 142), f"Đổi màu Hybrid/Refl: {int(diff_hr.sum())} px", fill=fg_hex, font=f_lbl)
            draw.text((18, top + 162), "Cam = đổi màu · Xanh = giữ nguyên", fill=acc_hex, font=f_lbl)

            for ci, arr in enumerate((f0, f_ref, f_tel, f_hyb, diag)):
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


def run_m1_02_pipeline(
    source_m1_dir: Path,
    out_dir: Path,
    seed: int = DEFAULT_SEED,
    lama_ckpt_path: Path = LAMA_CKPT_PATH,
    godot_runner=None,
    skip_godot: bool = False,
) -> dict[str, Any]:
    """Run complete M1-02 evaluation: synthetic hybrid benchmark + 3 real branches + optional Godot."""
    t0 = time.perf_counter()
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Re-run 8 synthetic occlusion cases with hybrid selection & 7,063 unique-position aggregation
    synthetic_bench = run_synthetic_hybrid_benchmark(
        source_m1_dir, out_dir, seed=seed, lama_ckpt_path=lama_ckpt_path
    )

    # 2. Build all 3 real M1 branches on shared masks
    branches_dir = out_dir / "branches"
    branch_paths = {m: branches_dir / m for m in ("reflection", "telea", "hybrid")}
    branch_builds = {
        m: build_real_pilot_branch(
            source_m1_dir, branch_paths[m], mode=m, seed=seed, lama_ckpt_path=lama_ckpt_path
        )
        for m in ("reflection", "telea", "hybrid")
    }

    # 3. Run Godot headless 190-frame checks on independent white/black sentinels + all 3 branches
    godot_results: dict[str, Any] = {}
    closeup_sheets: dict[str, str] = {}
    if not skip_godot and godot_runner is not None:
        from scripts import m1_seams
        sentinel_dir = out_dir / "sentinels"
        sentinels = m1_seams.build_sentinel_branches(source_m1_dir, sentinel_dir)
        for s_path in sentinels.values():
            godot_runner(s_path, True)
        for m in ("reflection", "telea", "hybrid"):
            godot_runner(branch_paths[m], True)
            godot_results[m] = verify_godot_branch(branch_paths[m], source_m1_dir, sentinel_dir=sentinel_dir)
        closeup_sheets = render_motion_closeup_sheets(branch_paths, out_dir)
    elif skip_godot:
        godot_results = {"status": "skipped"}

    summary = {
        "run_id": out_dir.name,
        "seed": seed,
        "source_m1_dir": source_m1_dir.relative_to(ROOT).as_posix()
        if source_m1_dir.is_relative_to(ROOT)
        else str(source_m1_dir),
        "total_elapsed_s": round(time.perf_counter() - t0, 4),
        "synthetic_hybrid_benchmark": synthetic_bench,
        "real_branches": branch_builds,
        "godot_verification": godot_results,
        "closeup_sheets": closeup_sheets,
    }
    (out_dir / "m1_02_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf8"
    )
    return summary
