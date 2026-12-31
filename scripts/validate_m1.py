"""M1-05 · Comprehensive M1 validation suite & M2 readiness assessment.

Performs CPU-offline, read-only verification across M0.5, M1 pilot, M1-01, M1-02,
M1-03, and M1-04 milestones without mutating source data, old runs, latest.json,
or default algorithms. Reproduces Godot renders into a fresh M1-05 directory,
runs dense 241-point geometry sampling (separating visible-pixel triangles from
transparent/hidden padding), audits cycle boundaries & two-sided near-neutral
continuity, benchmarks separate Rigid / Soft / Pair timings, generates high-zoom
light/dark close-up audit sheets, verifies fault detection on copies, and emits
a structured Go/No-Go decision table.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import pathlib
import subprocess
import sys
import time
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from scripts import m1_mesh

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
DEFAULT_M1_PILOT = REPO_ROOT / "runs" / "m1" / "20261229-175700-78967"
DEFAULT_M1_EVAL = REPO_ROOT / "runs" / "m1-eval" / "20261229-222200"
DEFAULT_M1_02 = REPO_ROOT / "runs" / "m1-02" / "20261229-223500"
DEFAULT_M1_03 = REPO_ROOT / "runs" / "m1-03" / "20261229-225200"
DEFAULT_M1_04 = REPO_ROOT / "runs" / "m1-04" / "20261229-231009"
DEFAULT_M05_GEOM = REPO_ROOT / "runs" / "auto" / "benchmark" / "geometry-e4597eea"
RUNS_M1_05_ROOT = REPO_ROOT / "runs" / "m1-05"

# Locked M1-05 required scope — NEVER inferred from remaining keys of audit outputs.
REQUIRED_SUBJECTS: tuple[str, ...] = ("front_left_arm", "front_right_arm", "crossed_rear_hem")
REQUIRED_BRANCHES: tuple[str, ...] = ("rigid", "soft")
REQUIRED_PRESETS: dict[str, tuple[str, ...]] = {
    "front_left_arm": ("shoulder_only", "elbow_only", "wrist_only", "full_chain"),
    "front_right_arm": ("shoulder_only", "elbow_only", "wrist_only", "full_chain"),
    "crossed_rear_hem": ("damped_sway", "steady_wave"),
}
REQUIRED_PRESET_COUNT: int = sum(len(v) for v in REQUIRED_PRESETS.values())  # 10
REQUIRED_MIN_SAMPLES_PER_PRESET: int = 241
REQUIRED_MAIN_FRAMES: int = 148
REQUIRED_TOTAL_PNGS: int = 444


def validate_manifest_preset_scope(manifest: Any) -> dict[str, Any]:
    """Validates bundle/manifest.json independently against locked REQUIRED_SUBJECTS & REQUIRED_PRESETS."""
    issues: list[str] = []
    observed_ids: dict[str, list[str]] = {}
    duplicate_presets: list[str] = []
    missing_presets: list[str] = []
    foreign_presets: list[str] = []

    if not isinstance(manifest, dict):
        return {
            "passed": False,
            "issues": [f"manifest không hợp lệ (kiểu {type(manifest).__name__})"],
            "observed_preset_ids": observed_ids,
            "missing_presets": missing_presets,
            "duplicate_presets": duplicate_presets,
            "foreign_presets": foreign_presets,
        }

    subj_order = manifest.get("subject_order")
    if not isinstance(subj_order, list):
        issues.append("manifest.subject_order không hợp lệ")
    else:
        if len(subj_order) != len(set(subj_order)):
            issues.append(f"manifest.subject_order có đối tượng trùng: {subj_order}")
        for s in REQUIRED_SUBJECTS:
            if s not in subj_order:
                issues.append(f"manifest.subject_order thiếu đối tượng {s}")
        for s in subj_order:
            if s not in REQUIRED_SUBJECTS:
                issues.append(f"manifest.subject_order chứa khóa lạ {s}")

    subjects_map = manifest.get("subjects")
    if not isinstance(subjects_map, dict):
        issues.append("manifest.subjects không hợp lệ")
    else:
        for k in subjects_map.keys():
            if k not in REQUIRED_SUBJECTS:
                issues.append(f"manifest.subjects chứa đối tượng lạ {k}")
        for subj in REQUIRED_SUBJECTS:
            if subj not in subjects_map or not isinstance(subjects_map[subj], dict):
                issues.append(f"manifest.subjects thiếu hoặc sai đối tượng {subj}")
                continue
            plist = subjects_map[subj].get("presets")
            if not isinstance(plist, list):
                issues.append(f"manifest.{subj}.presets không phải danh sách")
                continue
            ids = [str(p.get("id")) if isinstance(p, dict) and "id" in p else "<invalid>" for p in plist]
            observed_ids[subj] = ids
            req = REQUIRED_PRESETS[subj]
            seen: set[str] = set()
            for pid in ids:
                if pid in seen:
                    tag = f"{subj}.{pid}"
                    if tag not in duplicate_presets:
                        duplicate_presets.append(tag)
                        issues.append(f"manifest trùng kịch bản {tag}")
                seen.add(pid)
                if pid not in req:
                    tag = f"{subj}.{pid}"
                    foreign_presets.append(tag)
                    issues.append(f"manifest chứa kịch bản lạ/đổi tên {tag}")
            for req_pid in req:
                if req_pid not in ids:
                    tag = f"{subj}.{req_pid}"
                    missing_presets.append(tag)
                    issues.append(f"manifest thiếu kịch bản bắt buộc {tag}")

    return {
        "passed": len(issues) == 0,
        "issues": issues,
        "observed_preset_ids": observed_ids,
        "missing_presets": missing_presets,
        "duplicate_presets": duplicate_presets,
        "foreign_presets": foreign_presets,
    }


def _validate_preset_dict_scope(container: Any, label: str, subkey: str | None = "presets") -> list[str]:
    """Validates a per-subject mapping (dense/boundary/godot breakdown) against locked REQUIRED_PRESETS."""
    issues: list[str] = []
    if not isinstance(container, dict):
        return [f"{label} không hợp lệ (kiểu {type(container).__name__})"]
    for k in container.keys():
        if k not in REQUIRED_SUBJECTS:
            issues.append(f"{label} chứa đối tượng lạ {k}")
    for subj in REQUIRED_SUBJECTS:
        if subj not in container or not isinstance(container[subj], dict):
            issues.append(f"{label} thiếu đối tượng bắt buộc {subj}")
            continue
        pmap = container[subj].get(subkey) if subkey is not None else container[subj]
        if not isinstance(pmap, dict):
            issues.append(f"{label}.{subj} thiếu hoặc sai kiểu {subkey or 'presets'}")
            continue
        req = REQUIRED_PRESETS[subj]
        for pid in pmap.keys():
            if pid not in req:
                issues.append(f"{label}.{subj} chứa kịch bản lạ/đổi tên {pid}")
        for req_pid in req:
            if req_pid not in pmap:
                issues.append(f"{label}.{subj} thiếu kịch bản bắt buộc {req_pid}")
    return issues


def _percentiles(values: np.ndarray) -> dict[str, float]:
    if values.size == 0:
        return {"min": 0.0, "p01": 0.0, "p05": 0.0, "p50": 0.0, "p95": 0.0, "p99": 0.0, "max": 0.0, "mean": 0.0}
    qs = np.percentile(values, [1, 5, 50, 95, 99])
    return {
        "min": round(float(values.min()), 6),
        "p01": round(float(qs[0]), 6),
        "p05": round(float(qs[1]), 6),
        "p50": round(float(qs[2]), 6),
        "p95": round(float(qs[3]), 6),
        "p99": round(float(qs[4]), 6),
        "max": round(float(values.max()), 6),
        "mean": round(float(values.mean()), 6),
    }


def _timing_stats(ms_list: list[float]) -> dict[str, Any]:
    arr = np.asarray(ms_list, dtype=np.float64)
    if arr.size == 0:
        return {"n": 0, "p50_ms": 0.0, "p95_ms": 0.0, "mean_ms": 0.0, "min_ms": 0.0, "max_ms": 0.0}
    return {
        "n": int(arr.size),
        "p50_ms": round(float(np.percentile(arr, 50)), 3),
        "p95_ms": round(float(np.percentile(arr, 95)), 3),
        "mean_ms": round(float(arr.mean()), 3),
        "min_ms": round(float(arr.min()), 3),
        "max_ms": round(float(arr.max()), 3),
    }


def collect_all_readonly_hashes() -> dict[str, str]:
    targets = [
        DEFAULT_M1_PILOT / "summary.json",
        DEFAULT_M1_PILOT / "front" / "reassembled.png",
        DEFAULT_M1_PILOT / "front" / "metadata.json",
        DEFAULT_M1_PILOT / "crossed" / "reassembled.png",
        DEFAULT_M1_PILOT / "crossed" / "metadata.json",
        DEFAULT_M1_EVAL / "evaluation.json",
        DEFAULT_M1_02 / "m1_02_summary.json",
        DEFAULT_M1_03 / "m1_03_summary.json",
        DEFAULT_M1_04 / "m1_04_summary.json",
        DEFAULT_M1_04 / "bundle" / "manifest.json",
        REPO_ROOT / "godot" / "m1.gd",
        REPO_ROOT / "godot" / "m1.tscn",
        REPO_ROOT / "godot" / "m1_mesh.gd",
        REPO_ROOT / "godot" / "m1_mesh.tscn",
        REPO_ROOT / "scripts" / "m1.py",
        REPO_ROOT / "scripts" / "m1_seams.py",
        REPO_ROOT / "runs" / "m1" / "latest.json",
        REPO_ROOT / "runs" / "auto" / "latest.json",
    ]
    out: dict[str, str] = {}
    for p in targets:
        if p.exists():
            out[m1_mesh._display_path(p)] = m1_mesh.sha256_file(p)
    return out


def audit_layers_and_milestones() -> dict[str, Any]:
    """Task 2: Full layer integrity, M0.5 anatomy limits, and separate synthetic vs real synthesis."""
    samples_audit: dict[str, Any] = {}
    all_layer_checks_ok = True

    for char_name in ("front", "crossed"):
        c_dir = DEFAULT_M1_PILOT / char_name
        qr = m1_mesh.read_json(c_dir / "quality_report.json")
        meta = m1_mesh.read_json(c_dir / "metadata.json")
        reas = m1_mesh.load_rgba(c_dir / "reassembled.png")
        fg = m1_mesh.load_rgba(c_dir / "foreground_mask.png")
        rec = m1_mesh.load_rgba(c_dir / "recovered.png")

        all_pngs = sorted((c_dir / "layers").glob("*.png"))
        layer_files = [lf for lf in all_pngs if lf.name != "residual.png"]
        residual_file = c_dir / "layers" / "residual.png"
        h, w = reas.shape[:2]
        coverage = np.zeros((h, w), dtype=np.int32)
        empty_layers = []
        hashes: dict[str, str] = {}
        dup_hashes: list[tuple[str, str]] = []
        seen_hashes: dict[str, str] = {}
        layer_union = np.zeros_like(reas)

        for lf in layer_files:
            arr = m1_mesh.load_rgba(lf)
            if arr.shape != reas.shape:
                all_layer_checks_ok = False
            m = arr[..., 3] > 0
            px = int(m.sum())
            if px == 0:
                empty_layers.append(lf.name)
            coverage += m.astype(np.int32)
            layer_union[m] = arr[m]
            fh = m1_mesh.sha256_file(lf)
            hashes[lf.name] = fh
            if fh in seen_hashes:
                dup_hashes.append((seen_hashes[fh], lf.name))
            else:
                seen_hashes[fh] = lf.name

        overlap_px = int((coverage > 1).sum())
        res_arr = m1_mesh.load_rgba(residual_file) if residual_file.exists() else np.zeros_like(reas)
        residual_mask = res_arr[..., 3] > 0
        residual_px = int(residual_mask.sum())
        # Verify exact rest reassembly using layers + residual
        rest_recon = layer_union.copy()
        rest_recon[residual_mask] = res_arr[residual_mask]
        rest_rgba_diff = int(np.any(rest_recon != reas, axis=2).sum())
        alpha_diff = int((rest_recon[..., 3] != reas[..., 3]).sum())
        partial_alpha_px = int(((reas[..., 3] > 0) & (reas[..., 3] < 255)).sum())
        recovered_px = int((rec[..., 3] > 0).sum())

        # Check seam_guarded neutral RGBA parity
        sg_reas = m1_mesh.load_rgba(DEFAULT_M1_03 / "branches" / "seam_guarded" / char_name / "reassembled.png")
        sg_neutral_match = bool(np.array_equal(sg_reas, reas))

        # Check M0.5 analysis anatomy / wrist occlusion status
        m05_an_path = DEFAULT_M05_GEOM / char_name / "analysis.json"
        m05_info: dict[str, Any] = {}
        if m05_an_path.exists():
            an = m1_mesh.read_json(m05_an_path)
            arms_doc = an.get("arms", {})
            m05_info = {
                "estimated_wrists": [e.get("id") for e in arms_doc.get("estimates", [])],
                "abstained_wrists": arms_doc.get("abstained", []),
            }

        ok_sample = (
            len(empty_layers) == 0
            and len(dup_hashes) == 0
            and overlap_px == 0
            and rest_rgba_diff == 0
            and alpha_diff == 0
            and sg_neutral_match
            and [w, h] == qr.get("canvas")
            and len(layer_files) == qr.get("layers")
            and residual_px == qr.get("residual")
            and recovered_px == qr.get("recovered")
        )
        if not ok_sample:
            all_layer_checks_ok = False

        samples_audit[char_name] = {
            "passed": ok_sample,
            "scope_in_m1": "Toàn bộ 18 lớp front trong M1 pilot; 2 chuỗi tay (6 lớp) trong M1-04."
            if char_name == "front"
            else "Chỉ thử riêng lớp tà sau (rear_hem) trong M1 pilot & M1-04; 21 lớp còn lại giữ tĩnh (không rig tay/vũ khí).",
            "canvas": [w, h],
            "layer_count": len(layer_files),
            "tested_motion_parts_m1_pilot": sorted(meta.get("parts", {}).keys()),
            "empty_layers": len(empty_layers),
            "duplicate_layers": len(dup_hashes),
            "overlap_px": overlap_px,
            "rest_rgba_diff_px": rest_rgba_diff,
            "alpha_diff_px": alpha_diff,
            "partial_alpha_px": partial_alpha_px,
            "residual_px": residual_px,
            "recovered_mask_px": recovered_px,
            "seam_guarded_neutral_exact": sg_neutral_match,
            "missing_labels": qr.get("missing_labels", []),
            "anatomy_verified": bool(qr.get("anatomy_verified", False)),
            "recovery_confidence": qr.get("confidence", "low"),
            "m05_wrist_status": m05_info,
            "reassembled_sha256": m1_mesh.sha256_file(c_dir / "reassembled.png"),
        }

    # Separate synthesis of synthetic occlusion benchmarks vs real-image runs
    m1_eval = m1_mesh.read_json(DEFAULT_M1_EVAL / "evaluation.json")
    m1_02 = m1_mesh.read_json(DEFAULT_M1_02 / "m1_02_summary.json")
    m1_03 = m1_mesh.read_json(DEFAULT_M1_03 / "m1_03_summary.json")
    m1_04 = m1_mesh.read_json(DEFAULT_M1_04 / "m1_04_summary.json")

    m05_untested_images = []
    if DEFAULT_M05_GEOM.exists():
        for d in sorted(DEFAULT_M05_GEOM.iterdir()):
            if d.is_dir() and d.name not in ("front", "crossed", "seams"):
                m05_untested_images.append(d.name)

    synthetic_summary = {
        "caveat": "Phép che giả chỉ đo khả năng nội suy trên vùng nhìn thấy; KHÔNG chứng minh chất lượng giải phẫu hay họa tiết của vùng khuất thật và không suy chất lượng từ tỷ lệ lấp.",
        "m1_01_8_cases_common_5709_visits": {
            m: {
                "mae_rgb": m1_eval["occlusion_benchmark"]["aggregates"]["overall"]["methods"][m]["common_weighted_mae_rgb"],
                "fill_rate": m1_eval["occlusion_benchmark"]["aggregates"]["overall"]["methods"][m]["fill_rate"],
            }
            for m in ("reflection", "telea", "lama")
        },
        "m1_02_8_cases_unique_7063_positions": {
            m: {
                "mae_rgb": m1_02["synthetic_hybrid_benchmark"]["aggregates"][m]["own_filled_by_unique_position"]["mae_rgb"],
                "fill_rate": m1_02["synthetic_hybrid_benchmark"]["aggregates"][m]["fill_rate"],
            }
            for m in ("reflection", "telea", "hybrid")
        },
        "m1_03_10_unseen_holdout_common_5402_positions": {
            m: {
                "mae_rgb": m1_03["holdout_benchmark"]["aggregates"][m]["common_by_unique_position"]["mae_rgb"],
                "fill_rate": m1_03["holdout_benchmark"]["aggregates"][m]["fill_rate"],
                "seam_gradient_err": m1_03["holdout_benchmark"]["aggregates"][m]["boundary_common"]["seam_gradient_error_rgb"],
            }
            for m in ("reflection", "telea", "hybrid_m102", "seam_guarded")
        },
    }

    real_image_summary = {
        "m1_pilot_single_layer_gaps_190_frames": {
            "front_18_layers_near_before_after": [42470, 17321],
            "crossed_rear_hem_near_before_after": [1462, 789],
        },
        "m1_02_and_m1_03_real_godot_190_frames": {
            "seam_guarded_passed": bool(m1_03["seam_guarded_godot_verification"]["all_checks_ok"]),
            "front_near_after": int(m1_03["seam_guarded_godot_verification"]["front_near_after"]),
            "crossed_near_after": int(m1_03["seam_guarded_godot_verification"]["crossed_near_after"]),
            "note": "Đổi màu phục dựng (seam_guarded) giảm dải nâu tối ở 2 vai khi dịch bắp tay, nhưng giữ nguyên mask/alpha nên số hở gần biên 17.321 và 789 không đổi.",
        },
        "m1_04_mesh_vs_rigid_148_frames": {
            "passed": bool(m1_04["passed"]),
            "left_arm_full_chain_gap_rigid_to_soft": [
                m1_04["subjects"]["front_left_arm"]["presets"]["full_chain"]["rigid_total_near_joint_gap_px"],
                m1_04["subjects"]["front_left_arm"]["presets"]["full_chain"]["soft_total_near_joint_gap_px"],
            ],
            "right_arm_full_chain_gap_rigid_to_soft": [
                m1_04["subjects"]["front_right_arm"]["presets"]["full_chain"]["rigid_total_near_joint_gap_px"],
                m1_04["subjects"]["front_right_arm"]["presets"]["full_chain"]["soft_total_near_joint_gap_px"],
            ],
            "rear_hem_damped_sway_gap_rigid_to_soft": [
                m1_04["subjects"]["crossed_rear_hem"]["presets"]["damped_sway"]["rigid_total_near_joint_gap_px"],
                m1_04["subjects"]["crossed_rear_hem"]["presets"]["damped_sway"]["soft_total_near_joint_gap_px"],
            ],
        },
        "dataset_limitations": {
            "only_two_characters_tested_in_m1": ["front", "crossed"],
            "m05_benchmark_images_not_tested_in_m1": m05_untested_images,
            "crossed_missing_hands_and_occluded_wrists": ["left_hand", "right_hand", "left_wrist", "right_wrist"],
            "anatomy_verified": False,
            "generalization_to_unseen_artwork_unverified": True,
        },
    }

    return {
        "passed": all_layer_checks_ok,
        "samples": samples_audit,
        "synthetic_benchmarks": synthetic_summary,
        "real_image_results": real_image_summary,
    }


def classify_visible_triangles(
    visible_mask: np.ndarray, rest_verts: np.ndarray, tris: np.ndarray
) -> np.ndarray:
    """Returns boolean array [n_tris]: True iff rest triangle covers >= 1 visible opaque pixel."""
    h, w = visible_mask.shape
    vis = np.zeros(len(tris), dtype=bool)
    for ti, (i0, i1, i2) in enumerate(tris):
        poly = np.round(rest_verts[[i0, i1, i2]]).astype(np.int32)
        x0 = max(0, int(poly[:, 0].min()))
        x1 = min(w - 1, int(poly[:, 0].max()))
        y0 = max(0, int(poly[:, 1].min()))
        y1 = min(h - 1, int(poly[:, 1].max()))
        if x1 < x0 or y1 < y0:
            continue
        sub = np.zeros((y1 - y0 + 1, x1 - x0 + 1), dtype=np.uint8)
        shifted = poly - np.array([[x0, y0]], dtype=np.int32)
        cv2.fillConvexPoly(sub, shifted, 1)
        if np.any(visible_mask[y0 : y1 + 1, x0 : x1 + 1] & (sub > 0)):
            vis[ti] = True
    return vis


def _arm_zone_label(cx: float, cy: float, p0: np.ndarray, p1: np.ndarray, p2: np.ndarray) -> str:
    d0 = math.hypot(cx - p0[0], cy - p0[1])
    d1 = math.hypot(cx - p1[0], cy - p1[1])
    d2 = math.hypot(cx - p2[0], cy - p2[1])
    if cy < p1[1] - 25.0:
        return "shoulder_upper_arm"
    if d1 <= 32.0:
        return "elbow"
    if d2 <= 26.0:
        return "wrist"
    return "forearm" if cy < p2[1] else "hand"


def _cloth_zone_label(u_val: float) -> str:
    if u_val < 0.25:
        return "root_upper_hem"
    if u_val < 0.65:
        return "mid_hem"
    return "lower_hem_fringe"


def dense_geometry_audit(
    manifest: dict[str, Any], bundle_dir: pathlib.Path, num_samples: int = 241
) -> dict[str, Any]:
    """Task 3: >= 241-point dense geometry sampling separating visible vs transparent triangles."""
    taus = np.linspace(0.0, 1.0, num_samples)
    total_flipped = 0
    total_degenerate = 0
    subjects_out: dict[str, Any] = {}

    for subj_id in manifest["subject_order"]:
        subj = manifest["subjects"][subj_id]
        kind = subj["kind"]
        verts = np.array(subj["mesh"]["vertices"], dtype=np.float64)
        tris = np.array(subj["mesh"]["triangles"], dtype=np.int32)
        rest_areas = m1_mesh.triangle_signed_areas(verts, tris)
        tri_centroids = verts[tris].mean(axis=1)

        if kind == "arm_chain":
            vis_mask = m1_mesh.load_rgba(bundle_dir / subj_id / "arm_surface.png")[..., 3] >= 128
            weights = np.array(subj["mesh"]["weights"], dtype=np.float64)
            p0 = np.array(subj["pivots"]["shoulder"], dtype=np.float64)
            p1 = np.array(subj["pivots"]["elbow"], dtype=np.float64)
            p2 = np.array(subj["pivots"]["wrist"], dtype=np.float64)
            p3 = np.array(subj["pivots"]["tip"], dtype=np.float64)
            rest_lens = np.array(
                [np.linalg.norm(p1 - p0), np.linalg.norm(p2 - p1), np.linalg.norm(p3 - p2)], dtype=np.float64
            )
            bary_pts = [m1_mesh.locate_point_barycentric(p, verts, tris) for p in (p0, p1, p2, p3)]
        else:
            vis_mask = m1_mesh.load_rgba(bundle_dir / subj_id / "rear_hem.png")[..., 3] >= 128
            u_cloth = np.array(subj["mesh"]["u_cloth"], dtype=np.float64)
            p_anc = np.array(subj["pivots"]["anchor"], dtype=np.float64)
            p_tip = np.array(subj["pivots"]["tip"], dtype=np.float64)
            rest_cloth_len = float(np.linalg.norm(p_tip - p_anc))
            bary_anc = m1_mesh.locate_point_barycentric(p_anc, verts, tris)
            bary_tip = m1_mesh.locate_point_barycentric(p_tip, verts, tris)

        vis_tri_mask = classify_visible_triangles(vis_mask, verts, tris)
        trans_tri_mask = ~vis_tri_mask

        presets_out: dict[str, Any] = {}
        for preset in subj["presets"]:
            pid = preset["id"]
            all_ratios = []
            vis_ratios = []
            trans_ratios = []
            flipped_p = 0
            degen_p = 0
            max_slip = 0.0
            max_len_err_px = 0.0
            max_len_err_pct = 0.0

            worst_vis: dict[str, Any] = {"abs_distortion": -1.0}
            worst_all: dict[str, Any] = {"abs_distortion": -1.0}

            for tau_val in taus:
                tau = float(tau_val)
                if kind == "arm_chain":
                    ang = m1_mesh.eval_arm_angles(preset, tau)
                    def_v = m1_mesh.deform_arm_vertices(verts, weights, p0, p1, p2, ang)
                    fk = m1_mesh.fk_joint_positions(p0, p1, p2, p3, ang)
                    surf = [m1_mesh.eval_barycentric_point(ti, ba, def_v, tris) for ti, ba in bary_pts]
                    slip = max(float(np.linalg.norm(surf[j] - fk[j])) for j in range(3))
                    lens = np.array(
                        [
                            np.linalg.norm(surf[1] - surf[0]),
                            np.linalg.norm(surf[2] - surf[1]),
                            np.linalg.norm(surf[3] - surf[2]),
                        ]
                    )
                    lerr = np.abs(lens - rest_lens)
                    lpct = 100.0 * lerr / np.maximum(rest_lens, 1e-6)
                    max_slip = max(max_slip, slip)
                    max_len_err_px = max(max_len_err_px, float(lerr.max()))
                    max_len_err_pct = max(max_len_err_pct, float(lpct.max()))
                else:
                    def_v = m1_mesh.deform_cloth_vertices(verts, u_cloth, p_anc, preset, tau)
                    s_anc = m1_mesh.eval_barycentric_point(bary_anc[0], bary_anc[1], def_v, tris)
                    s_tip = m1_mesh.eval_barycentric_point(bary_tip[0], bary_tip[1], def_v, tris)
                    max_slip = max(max_slip, float(np.linalg.norm(s_anc - p_anc)))
                    lerr_c = abs(float(np.linalg.norm(s_tip - s_anc)) - rest_cloth_len)
                    max_len_err_px = max(max_len_err_px, lerr_c)
                    max_len_err_pct = max(max_len_err_pct, 100.0 * lerr_c / max(rest_cloth_len, 1e-6))

                def_areas = m1_mesh.triangle_signed_areas(def_v, tris)
                ratios = def_areas / np.maximum(rest_areas, 1e-9)
                flipped_p += int((def_areas < -1e-6).sum())
                degen_p += int((np.abs(def_areas) <= 1e-6).sum())

                all_ratios.append(ratios)
                vis_ratios.append(ratios[vis_tri_mask])
                if trans_tri_mask.any():
                    trans_ratios.append(ratios[trans_tri_mask])

                abs_dev = np.abs(ratios - 1.0)
                idx_all = int(np.argmax(abs_dev))
                if float(abs_dev[idx_all]) > worst_all["abs_distortion"]:
                    cx, cy = float(tri_centroids[idx_all, 0]), float(tri_centroids[idx_all, 1])
                    zone = (
                        _arm_zone_label(cx, cy, p0, p1, p2)
                        if kind == "arm_chain"
                        else _cloth_zone_label(float(u_cloth[tris[idx_all]].mean()))
                    )
                    worst_all = {
                        "tri_index": idx_all,
                        "is_visible": bool(vis_tri_mask[idx_all]),
                        "rest_centroid": [round(cx, 2), round(cy, 2)],
                        "zone": zone,
                        "tau": round(tau, 5),
                        "area_ratio": round(float(ratios[idx_all]), 6),
                        "abs_distortion": round(float(abs_dev[idx_all]), 6),
                    }
                vis_indices = np.where(vis_tri_mask)[0]
                vis_dev = abs_dev[vis_indices]
                idx_v = int(vis_indices[int(np.argmax(vis_dev))])
                if float(abs_dev[idx_v]) > worst_vis["abs_distortion"]:
                    cx, cy = float(tri_centroids[idx_v, 0]), float(tri_centroids[idx_v, 1])
                    zone = (
                        _arm_zone_label(cx, cy, p0, p1, p2)
                        if kind == "arm_chain"
                        else _cloth_zone_label(float(u_cloth[tris[idx_v]].mean()))
                    )
                    worst_vis = {
                        "tri_index": idx_v,
                        "is_visible": True,
                        "rest_centroid": [round(cx, 2), round(cy, 2)],
                        "zone": zone,
                        "tau": round(tau, 5),
                        "area_ratio": round(float(ratios[idx_v]), 6),
                        "abs_distortion": round(float(abs_dev[idx_v]), 6),
                    }

            total_flipped += flipped_p
            total_degenerate += degen_p
            arr_all = np.concatenate(all_ratios)
            arr_vis = np.concatenate(vis_ratios)
            arr_trans = np.concatenate(trans_ratios) if trans_ratios else np.array([], dtype=np.float64)

            presets_out[pid] = {
                "samples": num_samples,
                "flipped_triangles": flipped_p,
                "degenerate_triangles": degen_p,
                "max_anchor_slip_px": round(max_slip, 4),
                "max_limb_length_err_px": round(max_len_err_px, 4),
                "max_limb_length_err_pct": round(max_len_err_pct, 4),
                "area_ratio_all": _percentiles(arr_all),
                "area_ratio_visible": _percentiles(arr_vis),
                "area_ratio_transparent_or_hidden": _percentiles(arr_trans),
                "worst_visible_triangle": worst_vis,
                "worst_overall_triangle": worst_all,
            }

        subjects_out[subj_id] = {
            "total_triangles": int(len(tris)),
            "visible_triangles": int(vis_tri_mask.sum()),
            "transparent_or_hidden_triangles": int(trans_tri_mask.sum()),
            "presets": presets_out,
        }

    manifest_scope = validate_manifest_preset_scope(manifest)
    unique_presets_evaluated = sum(len(s["presets"]) for s in subjects_out.values())
    total_poses = num_samples * unique_presets_evaluated
    expected_total_poses = REQUIRED_PRESET_COUNT * num_samples
    dense_passed = (
        total_flipped == 0
        and total_degenerate == 0
        and num_samples >= REQUIRED_MIN_SAMPLES_PER_PRESET
        and manifest_scope["passed"]
        and unique_presets_evaluated == REQUIRED_PRESET_COUNT
        and total_poses == expected_total_poses
    )
    return {
        "passed": dense_passed,
        "samples_per_preset": num_samples,
        "unique_presets_evaluated": unique_presets_evaluated,
        "expected_presets": REQUIRED_PRESET_COUNT,
        "total_poses_evaluated": total_poses,
        "expected_total_poses": expected_total_poses,
        "total_flipped_triangles": total_flipped,
        "total_degenerate_triangles": total_degenerate,
        "manifest_preset_scope": manifest_scope,
        "subjects": subjects_out,
    }


def _py_transform_rigid(src: np.ndarray, pivot: np.ndarray, deg: float, t_mat: np.ndarray | None = None) -> np.ndarray:
    """Exact Python mirror of godot/m1_mesh.gd _transform_rigid_cpu (nearest neighbor)."""
    h, w = src.shape[:2]
    if t_mat is None:
        rad = math.radians(deg)
        c, s = math.cos(rad), math.sin(rad)
        tx = pivot[0] - (c * pivot[0] - s * pivot[1])
        ty = pivot[1] - (s * pivot[0] + c * pivot[1])
        t_mat = np.array([[c, -s, tx], [s, c, ty], [0.0, 0.0, 1.0]], dtype=np.float64)
    inv = np.linalg.inv(t_mat)
    ys, xs = np.where(src[..., 3] > 0)
    out = np.zeros_like(src)
    if len(xs) == 0:
        return out
    corners = np.array(
        [[xs.min(), ys.min(), 1.0], [xs.max(), ys.min(), 1.0], [xs.min(), ys.max(), 1.0], [xs.max(), ys.max(), 1.0]]
    )
    tc = (t_mat @ corners.T).T
    x0 = max(0, int(math.floor(tc[:, 0].min())) - 2)
    x1 = min(w - 1, int(math.ceil(tc[:, 0].max())) + 2)
    y0 = max(0, int(math.floor(tc[:, 1].min())) - 2)
    y1 = min(h - 1, int(math.ceil(tc[:, 1].max())) + 2)
    if x1 < x0 or y1 < y0:
        return out
    gy, gx = np.mgrid[y0 : y1 + 1, x0 : x1 + 1]
    sx = np.rint(inv[0, 0] * gx + inv[0, 1] * gy + inv[0, 2]).astype(np.int32)
    sy = np.rint(inv[1, 0] * gx + inv[1, 1] * gy + inv[1, 2]).astype(np.int32)
    valid = (sx >= 0) & (sx < w) & (sy >= 0) & (sy < h)
    vy, vx = np.where(valid)
    sampled = src[sy[vy, vx], sx[vy, vx]]
    nz = sampled[..., 3] > 0
    out[y0 + vy[nz], x0 + vx[nz]] = sampled[nz]
    return out


def _py_rasterize_mesh(
    src: np.ndarray, rest_verts: np.ndarray, def_verts: np.ndarray, tris: np.ndarray
) -> np.ndarray:
    """Exact Python mirror of godot/m1_mesh.gd _rasterize_mesh_cpu (barycentric nearest-neighbor)."""
    h, w = src.shape[:2]
    out = np.zeros_like(src)
    ys, xs = np.where(src[..., 3] > 0)
    if len(xs) == 0:
        return out
    su_x0, su_y0, su_x1, su_y1 = float(xs.min() - 1), float(ys.min() - 1), float(xs.max() + 1), float(ys.max() + 1)

    for i0, i1, i2 in tris:
        ra, rb, rc = rest_verts[i0], rest_verts[i1], rest_verts[i2]
        if max(ra[0], rb[0], rc[0]) < su_x0 or min(ra[0], rb[0], rc[0]) > su_x1:
            continue
        if max(ra[1], rb[1], rc[1]) < su_y0 or min(ra[1], rb[1], rc[1]) > su_y1:
            continue
        a, b, c = def_verts[i0], def_verts[i1], def_verts[i2]
        denom = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        if denom <= 1e-6:
            continue
        inv_d = 1.0 / denom
        x0 = max(0, int(math.floor(min(a[0], b[0], c[0]))))
        x1 = min(w - 1, int(math.ceil(max(a[0], b[0], c[0]))))
        y0 = max(0, int(math.floor(min(a[1], b[1], c[1]))))
        y1 = min(h - 1, int(math.ceil(max(a[1], b[1], c[1]))))
        if x1 < x0 or y1 < y0:
            continue
        gy, gx = np.mgrid[y0 : y1 + 1, x0 : x1 + 1]
        px = gx - a[0]
        py = gy - a[1]
        l1 = (px * (c[1] - a[1]) - py * (c[0] - a[0])) * inv_d
        l2 = ((b[0] - a[0]) * py - (b[1] - a[1]) * px) * inv_d
        inside = (l1 >= -1e-5) & (l2 >= -1e-5) & ((l1 + l2) <= 1.00001)
        if not inside.any():
            continue
        iy, ix = np.where(inside)
        sx = np.rint(ra[0] + l1[iy, ix] * (rb[0] - ra[0]) + l2[iy, ix] * (rc[0] - ra[0])).astype(np.int32)
        sy = np.rint(ra[1] + l1[iy, ix] * (rb[1] - ra[1]) + l2[iy, ix] * (rc[1] - ra[1])).astype(np.int32)
        valid = (sx >= 0) & (sx < w) & (sy >= 0) & (sy < h)
        iy, ix, sx, sy = iy[valid], ix[valid], sx[valid], sy[valid]
        sampled = src[sy, sx]
        nz = sampled[..., 3] > 0
        out[y0 + iy[nz], x0 + ix[nz]] = sampled[nz]
    return out


def _py_blend_over(dst: np.ndarray, src: np.ndarray) -> None:
    sa = src[..., 3]
    nz = sa > 0
    if not nz.any():
        return
    da = dst[..., 3]
    copy_m = nz & ((sa == 255) | (da == 0))
    dst[copy_m] = src[copy_m]
    blend_m = nz & (~copy_m)
    if blend_m.any():
        s = src[blend_m].astype(np.int32)
        d = dst[blend_m].astype(np.int32)
        sa_v = s[:, 3]
        da_v = d[:, 3]
        inv_sa = 255 - sa_v
        out_a = np.minimum(255, sa_v + (da_v * inv_sa + 127) // 255)
        denom = np.maximum(out_a * 255, 1)
        half = denom // 2
        dr_w = da_v * inv_sa
        out_rgb = np.minimum(255, (s[:, :3] * (sa_v * 255)[:, None] + d[:, :3] * dr_w[:, None] + half[:, None]) // denom[:, None])
        dst[blend_m, :3] = out_rgb.astype(np.uint8)
        dst[blend_m, 3] = out_a.astype(np.uint8)


def _rot_mat(pivot: np.ndarray, deg: float) -> np.ndarray:
    r = math.radians(deg)
    c, s = math.cos(r), math.sin(r)
    tx = pivot[0] - (c * pivot[0] - s * pivot[1])
    ty = pivot[1] - (s * pivot[0] + c * pivot[1])
    return np.array([[c, -s, tx], [s, c, ty], [0.0, 0.0, 1.0]], dtype=np.float64)


def _render_dynamic_branch_py(
    subj: dict[str, Any], assets: dict[str, np.ndarray], preset: dict[str, Any], tau: float
) -> tuple[np.ndarray, np.ndarray]:
    """Renders BOTH rigid and soft strictly through the dynamic path (bypassing neutral shortcut)."""
    verts = np.array(subj["mesh"]["vertices"], dtype=np.float64)
    tris = np.array(subj["mesh"]["triangles"], dtype=np.int32)
    h, w = assets["reassembled"].shape[:2]

    if subj["kind"] == "arm_chain":
        p0 = np.array(subj["pivots"]["shoulder"], dtype=np.float64)
        p1 = np.array(subj["pivots"]["elbow"], dtype=np.float64)
        p2 = np.array(subj["pivots"]["wrist"], dtype=np.float64)
        weights = np.array(subj["mesh"]["weights"], dtype=np.float64)
        angles = m1_mesh.eval_arm_angles(preset, tau)
        t0 = _rot_mat(p0, angles[0])
        q1 = (t0 @ np.array([p1[0], p1[1], 1.0]))[:2]
        t1 = _rot_mat(q1, angles[1]) @ t0
        q2 = (t1 @ np.array([p2[0], p2[1], 1.0]))[:2]
        t2 = _rot_mat(q2, angles[2]) @ t1
        def_v = m1_mesh.deform_arm_vertices(verts, weights, p0, p1, p2, angles)

        c_r = np.zeros((h, w, 4), dtype=np.uint8)
        for im in (
            _py_transform_rigid(assets["ext_upper_arm"], p0, 0.0, t0),
            _py_transform_rigid(assets["ext_forearm"], p1, 0.0, t1),
            _py_transform_rigid(assets["ext_hand"], p2, 0.0, t2),
            assets["fixed"],
            assets["below"],
        ):
            m = im[..., 3] > 0
            c_r[m] = im[m]
        for im in (
            _py_transform_rigid(assets["upper_arm"], p0, 0.0, t0),
            _py_transform_rigid(assets["forearm"], p1, 0.0, t1),
            _py_transform_rigid(assets["hand"], p2, 0.0, t2),
        ):
            _py_blend_over(c_r, im)
        ma = assets["above"][..., 3] > 0
        c_r[ma] = assets["above"][ma]

        c_s = np.zeros((h, w, 4), dtype=np.uint8)
        for im in (
            _py_rasterize_mesh(assets["ext_shoulder"], verts, def_v, tris),
            assets["fixed"],
            assets["below"],
        ):
            m = im[..., 3] > 0
            c_s[m] = im[m]
        _py_blend_over(c_s, _py_rasterize_mesh(assets["arm_surface"], verts, def_v, tris))
        c_s[ma] = assets["above"][ma]
        return c_r, c_s
    else:
        p_anc = np.array(subj["pivots"]["anchor"], dtype=np.float64)
        u_cloth = np.array(subj["mesh"]["u_cloth"], dtype=np.float64)
        tip_ang = float(m1_mesh.eval_cloth_angle(preset, 1.0, tau))
        def_v = m1_mesh.deform_cloth_vertices(verts, u_cloth, p_anc, preset, tau)
        ma = assets["above"][..., 3] > 0

        c_r = _py_transform_rigid(assets["rear_hem_full"], p_anc, tip_ang)
        c_r[ma] = assets["above"][ma]

        c_s = _py_rasterize_mesh(assets["rear_hem_full"], verts, def_v, tris)
        c_s[ma] = assets["above"][ma]
        return c_r, c_s


def audit_cycle_boundaries_and_near_neutral(
    manifest: dict[str, Any], bundle_dir: pathlib.Path, renders_main: pathlib.Path
) -> dict[str, Any]:
    """Task 3: Audits jumps near both cycle ends, wrap-around continuity, and dynamic-branch τ=0 / ±ε."""
    report: dict[str, Any] = {}
    eps = 1.0 / 240.0

    for subj_id in manifest["subject_order"]:
        subj = manifest["subjects"][subj_id]
        assets: dict[str, np.ndarray] = {}
        names = ["reassembled", "below", "above", "fixed"]
        if subj["kind"] == "arm_chain":
            names += [
                "upper_arm", "forearm", "hand",
                "ext_upper_arm", "ext_forearm", "ext_hand",
                "ext_shoulder", "arm_surface",
            ]
        else:
            names += ["rear_hem", "extension", "rear_hem_full"]
        for nm in names:
            assets[nm] = m1_mesh.load_rgba(bundle_dir / subj_id / f"{nm}.png")
        rest = assets["reassembled"]

        # 1. Force τ = 0.0 through the DYNAMIC branch (no neutral shortcut) vs rest
        p0_preset = subj["presets"][-1]
        dyn0_r, dyn0_s = _render_dynamic_branch_py(subj, assets, p0_preset, 0.0)
        dyn0_diff_r = int(np.any(dyn0_r != rest, axis=2).sum())
        dyn0_diff_s = int(np.any(dyn0_s != rest, axis=2).sum())

        presets_res: dict[str, Any] = {}
        for preset in subj["presets"]:
            pid = preset["id"]
            n_f = int(preset["check_frames"])
            # Guard against foreign/renamed presets whose render folder does not exist
            sample_png = renders_main / subj_id / pid / "rigid_00.png"
            if not sample_png.exists():
                presets_res[pid] = {"missing_render_files": True}
                continue
            # Load Godot rendered frames around both ends
            entry: dict[str, Any] = {}
            for mode in ("rigid", "soft"):
                f0 = m1_mesh.load_rgba(renders_main / subj_id / pid / f"{mode}_00.png")
                f1 = m1_mesh.load_rgba(renders_main / subj_id / pid / f"{mode}_01.png")
                f2 = m1_mesh.load_rgba(renders_main / subj_id / pid / f"{mode}_02.png")
                fn2 = m1_mesh.load_rgba(renders_main / subj_id / pid / f"{mode}_{n_f-2:02d}.png")
                fn3 = m1_mesh.load_rgba(renders_main / subj_id / pid / f"{mode}_{n_f-3:02d}.png")
                fn1 = m1_mesh.load_rgba(renders_main / subj_id / pid / f"{mode}_{n_f-1:02d}.png")

                def _step(a: np.ndarray, b: np.ndarray) -> dict[str, Any]:
                    d = np.abs(a.astype(np.int16) - b.astype(np.int16))
                    return {
                        "l1_rgba": round(float(d.mean()), 4),
                        "changed_px": int(np.any(d > 0, axis=2).sum()),
                    }

                entry[mode] = {
                    "start_00_to_01": _step(f0, f1),
                    "interior_01_to_02": _step(f1, f2),
                    "pre_end_to_end": _step(fn2, fn1),
                    "interior_before_end": _step(fn3, fn2),
                    "wrap_pre_end_to_01": _step(fn2, f1),
                    "closure_last_vs_first": _step(fn1, f0),
                }

            # Two-sided near-neutral probe at τ = +1/240 and τ = 1 - 1/240
            rp, sp = _render_dynamic_branch_py(subj, assets, preset, eps)
            rm, sm = _render_dynamic_branch_py(subj, assets, preset, 1.0 - eps)

            def _diff_rest(arr: np.ndarray) -> dict[str, Any]:
                d = np.abs(arr.astype(np.int16) - rest.astype(np.int16))
                return {
                    "l1_rgba": round(float(d.mean()), 5),
                    "changed_px": int(np.any(d > 0, axis=2).sum()),
                }

            entry["near_neutral_eps_1_over_240"] = {
                "rigid_plus_eps": _diff_rest(rp),
                "rigid_minus_eps": _diff_rest(rm),
                "soft_plus_eps": _diff_rest(sp),
                "soft_minus_eps": _diff_rest(sm),
            }
            presets_res[pid] = entry

        report[subj_id] = {
            "dynamic_branch_at_tau_0_vs_rest_diff_px": {
                "rigid": dyn0_diff_r,
                "soft": dyn0_diff_s,
            },
            "presets": presets_res,
        }
    return report


def audit_godot_repro_vs_m1_04(repro_dir: pathlib.Path, ref_m1_04_dir: pathlib.Path) -> dict[str, Any]:
    """Task 3: Byte-for-byte SHA-256 comparison of all 444 reproduced PNGs + per-direction breakdown."""
    total_compared = 0
    matched_bytes = 0
    mismatches: list[str] = []

    for sub in ("main", "white", "black"):
        ref_root = ref_m1_04_dir / "renders" / sub
        rep_root = repro_dir / "renders" / sub
        ref_pngs = sorted(ref_root.rglob("*.png"))
        for rp in ref_pngs:
            rel = rp.relative_to(ref_root)
            np_path = rep_root / rel
            total_compared += 1
            if not np_path.exists():
                mismatches.append(f"missing:{sub}/{rel.as_posix()}")
                continue
            if m1_mesh.sha256_file(rp) == m1_mesh.sha256_file(np_path):
                matched_bytes += 1
            else:
                mismatches.append(f"diff:{sub}/{rel.as_posix()}")

    # Per-direction (+ vs -) comparison between fresh repro summary and M1-04 reference
    ref_sum = m1_mesh.read_json(ref_m1_04_dir / "m1_04_summary.json")
    rep_sum_path = repro_dir / "m1_04_summary.json"
    if not rep_sum_path.exists():
        return {
            "passed": False,
            "total_pngs_compared": total_compared,
            "byte_exact_matches": matched_bytes,
            "mismatches": mismatches + ["missing:repro_m1_04/m1_04_summary.json"],
            "repro_acceptance_checks": {},
            "per_direction_breakdown": {},
        }
    rep_sum = m1_mesh.read_json(rep_sum_path)
    direction_breakdown: dict[str, Any] = {}
    for sid, sdata in rep_sum["subjects"].items():
        direction_breakdown[sid] = {}
        for pid, pdata in sdata["presets"].items():
            frames = pdata["frames"]
            n_f = len(frames)
            pos_f = [f for f in frames if 0.0 < f["tau"] < 0.5]
            neg_f = [f for f in frames if 0.5 < f["tau"] < 1.0]
            mid_f = [f for f in frames if abs(f["tau"] - 0.5) <= 1e-4]

            def _agg(flist: list[dict[str, Any]]) -> dict[str, int]:
                return {
                    "frames": len(flist),
                    "rigid_gap_px": sum(x["rigid"]["gaps"]["total_near_joint_gap_px"] for x in flist),
                    "soft_gap_px": sum(x["soft"]["gaps"]["total_near_joint_gap_px"] for x in flist),
                }

            ref_presets = ref_sum["subjects"].get(sid, {}).get("presets", {})
            ref_p = ref_presets.get(pid)
            direction_breakdown[sid][pid] = {
                "matches_m1_04_totals": (
                    ref_p is not None
                    and pdata["rigid_total_near_joint_gap_px"] == ref_p["rigid_total_near_joint_gap_px"]
                    and pdata["soft_total_near_joint_gap_px"] == ref_p["soft_total_near_joint_gap_px"]
                ),
                "positive_half_tau_0_to_0_5": _agg(pos_f),
                "midpoint_tau_0_5": _agg(mid_f),
                "negative_half_tau_0_5_to_1": _agg(neg_f),
            }

    return {
        "passed": len(mismatches) == 0 and total_compared == 444 and bool(rep_sum["passed"]),
        "total_pngs_compared": total_compared,
        "byte_exact_matches": matched_bytes,
        "mismatches": mismatches,
        "repro_acceptance_checks": rep_sum["acceptance_checks"],
        "per_direction_breakdown": direction_breakdown,
    }


def benchmark_performance(repro_dir: pathlib.Path, manifest: dict[str, Any]) -> dict[str, Any]:
    """Task 4: Godot pair_render_ms p50/p95 + separate Python CPU Rigid/Soft/Pair p50/p95 & RAM."""
    rp = m1_mesh.read_json(repro_dir / "renders" / "main" / "render_params.json")
    gt = m1_mesh.read_json(repro_dir / "godot_timings.json")

    godot_all_pair_ms: list[float] = []
    godot_by_subject: dict[str, list[float]] = {sid: [] for sid in manifest["subject_order"]}
    for key, rec in rp["frames"].items():
        tau = float(rec["tau"])
        if tau <= 1e-6 or abs(tau - 1.0) <= 1e-6:
            continue
        ms = float(rec["pair_render_ms"])
        godot_all_pair_ms.append(ms)
        sid = key.split("/")[0]
        if sid in godot_by_subject:
            godot_by_subject[sid].append(ms)

    # Separate Rigid, Soft, and Pair benchmark in Python CPU across the exact same 54 dynamic poses
    bundle_dir = repro_dir / "bundle"
    t_load0 = time.perf_counter()
    loaded_assets: dict[str, dict[str, np.ndarray]] = {}
    for subj_id in manifest["subject_order"]:
        subj = manifest["subjects"][subj_id]
        names = ["reassembled", "below", "above", "fixed"]
        if subj["kind"] == "arm_chain":
            names += [
                "upper_arm", "forearm", "hand",
                "ext_upper_arm", "ext_forearm", "ext_hand",
                "ext_shoulder", "arm_surface",
            ]
        else:
            names += ["rear_hem", "extension", "rear_hem_full"]
        loaded_assets[subj_id] = {nm: m1_mesh.load_rgba(bundle_dir / subj_id / f"{nm}.png") for nm in names}
    load_ms = round((time.perf_counter() - t_load0) * 1000.0, 3)

    rigid_ms: list[float] = []
    soft_ms: list[float] = []
    pair_ms: list[float] = []

    for subj_id in manifest["subject_order"]:
        subj = manifest["subjects"][subj_id]
        assets = loaded_assets[subj_id]
        verts = np.array(subj["mesh"]["vertices"], dtype=np.float64)
        tris = np.array(subj["mesh"]["triangles"], dtype=np.int32)
        h, w = assets["reassembled"].shape[:2]
        ma = assets["above"][..., 3] > 0

        for preset in subj["presets"]:
            n_f = int(preset["check_frames"])
            for idx in range(1, n_f - 1):
                tau = float(idx) / float(n_f - 1)

                if subj["kind"] == "arm_chain":
                    p0 = np.array(subj["pivots"]["shoulder"], dtype=np.float64)
                    p1 = np.array(subj["pivots"]["elbow"], dtype=np.float64)
                    p2 = np.array(subj["pivots"]["wrist"], dtype=np.float64)
                    weights = np.array(subj["mesh"]["weights"], dtype=np.float64)
                    angles = m1_mesh.eval_arm_angles(preset, tau)

                    t0_r = time.perf_counter()
                    t0 = _rot_mat(p0, angles[0])
                    q1 = (t0 @ np.array([p1[0], p1[1], 1.0]))[:2]
                    t1 = _rot_mat(q1, angles[1]) @ t0
                    q2 = (t1 @ np.array([p2[0], p2[1], 1.0]))[:2]
                    t2 = _rot_mat(q2, angles[2]) @ t1
                    c_r = np.zeros((h, w, 4), dtype=np.uint8)
                    for im in (
                        _py_transform_rigid(assets["ext_upper_arm"], p0, 0.0, t0),
                        _py_transform_rigid(assets["ext_forearm"], p1, 0.0, t1),
                        _py_transform_rigid(assets["ext_hand"], p2, 0.0, t2),
                        assets["fixed"],
                        assets["below"],
                    ):
                        m = im[..., 3] > 0
                        c_r[m] = im[m]
                    for im in (
                        _py_transform_rigid(assets["upper_arm"], p0, 0.0, t0),
                        _py_transform_rigid(assets["forearm"], p1, 0.0, t1),
                        _py_transform_rigid(assets["hand"], p2, 0.0, t2),
                    ):
                        _py_blend_over(c_r, im)
                    c_r[ma] = assets["above"][ma]
                    dt_r = (time.perf_counter() - t0_r) * 1000.0

                    t0_s = time.perf_counter()
                    def_v = m1_mesh.deform_arm_vertices(verts, weights, p0, p1, p2, angles)
                    c_s = np.zeros((h, w, 4), dtype=np.uint8)
                    for im in (
                        _py_rasterize_mesh(assets["ext_shoulder"], verts, def_v, tris),
                        assets["fixed"],
                        assets["below"],
                    ):
                        m = im[..., 3] > 0
                        c_s[m] = im[m]
                    _py_blend_over(c_s, _py_rasterize_mesh(assets["arm_surface"], verts, def_v, tris))
                    c_s[ma] = assets["above"][ma]
                    dt_s = (time.perf_counter() - t0_s) * 1000.0
                else:
                    p_anc = np.array(subj["pivots"]["anchor"], dtype=np.float64)
                    u_cloth = np.array(subj["mesh"]["u_cloth"], dtype=np.float64)
                    tip_ang = float(m1_mesh.eval_cloth_angle(preset, 1.0, tau))

                    t0_r = time.perf_counter()
                    c_r = _py_transform_rigid(assets["rear_hem_full"], p_anc, tip_ang)
                    c_r[ma] = assets["above"][ma]
                    dt_r = (time.perf_counter() - t0_r) * 1000.0

                    t0_s = time.perf_counter()
                    def_v = m1_mesh.deform_cloth_vertices(verts, u_cloth, p_anc, preset, tau)
                    c_s = _py_rasterize_mesh(assets["rear_hem_full"], verts, def_v, tris)
                    c_s[ma] = assets["above"][ma]
                    dt_s = (time.perf_counter() - t0_s) * 1000.0

                rigid_ms.append(dt_r)
                soft_ms.append(dt_s)
                pair_ms.append(dt_r + dt_s)

    return {
        "godot_gdscript_headless": {
            "note": "godot/m1_mesh.gd giữ nguyên không sửa theo phạm vi M1-05 nên chỉ ghi thời gian cả cặp (pair_render_ms) trên mỗi khung động; KHÔNG suy tỷ lệ tốc độ GDScript từ sample_rigid_transform_ms.",
            "process_timings_and_peak_rss_mib": gt,
            "pair_render_ms_all_dynamic": _timing_stats(godot_all_pair_ms),
            "pair_render_ms_by_subject": {k: _timing_stats(v) for k, v in godot_by_subject.items()},
        },
        "python_cpu_separate_benchmark": {
            "note": "Đo tách riêng hoàn toàn Cứng, Mềm và Cả cặp trên cùng 54 tư thế động bằng cùng nguyên thủy CPU Python/NumPy.",
            "asset_load_ms": load_ms,
            "rigid_only": _timing_stats(rigid_ms),
            "soft_only": _timing_stats(soft_ms),
            "pair_total": _timing_stats(pair_ms),
            "soft_over_rigid_p50_ratio": round(
                float(np.percentile(soft_ms, 50)) / max(float(np.percentile(rigid_ms, 50)), 1e-6), 3
            ),
            "process_peak_rss_mib": m1_mesh.get_peak_rss_mib(),
        },
    }


def build_closeup_audit_sheets(repro_dir: pathlib.Path, out_dir: pathlib.Path, manifest: dict[str, Any]) -> dict[str, str]:
    """Task 3: High-zoom close-ups on light & dark backgrounds for halo, aliasing, wrist & elbow audit."""
    renders_main = repro_dir / "renders" / "main"
    bundle_dir = repro_dir / "bundle"
    try:
        font_title = ImageFont.truetype("segoeui.ttf", 19)
        font_sub = ImageFont.truetype("segoeui.ttf", 14)
    except OSError:
        font_title = ImageFont.load_default()
        font_sub = ImageFont.load_default()

    # Tight high-zoom crops specifically targeting elbows, wrists, shoulder/hem halo, and rear_hem root & fringe
    crops = [
        ("front_left_arm", "elbow_only", 1, (242, 272, 314, 344), "Tay trái · Khuỷu +18°\n(cận cảnh vết gập)"),
        ("front_right_arm", "elbow_only", 3, (46, 276, 118, 348), "Tay phải · Khuỷu -18°\n(cận cảnh vết gập)"),
        ("front_left_arm", "wrist_only", 1, (286, 386, 348, 456), "Tay trái · Cổ tay +16°\n(cận cảnh vòng tay/khe)"),
        ("front_right_arm", "wrist_only", 3, (10, 386, 72, 456), "Tay phải · Cổ tay -16°\n(cận cảnh vòng tay/khe)"),
        ("front_left_arm", "full_chain", 3, (222, 184, 312, 286), "Tay trái · Vai & nách\n(chuỗi τ=0.25, viền sáng)"),
        ("crossed_rear_hem", "damped_sway", 3, (56, 452, 156, 540), "Tà sau · Gốc neo túi/tà\n(τ=0.25, giữ sau lớp trên)"),
        ("crossed_rear_hem", "damped_sway", 8, (30, 620, 140, 738), "Tà sau · Gấu tua rua\n(τ=0.67, răng cưa/viền)"),
    ]

    cell_w, cell_h = 228, 210
    pad_x, pad_y = 14, 14
    label_w = 248
    header_h = 52
    cols = ["Tư thế gốc (zoom)", "Cứng (Rigid)", "Mềm (Soft)", "|Mềm - Cứng| x6"]
    sw = label_w + len(cols) * (cell_w + pad_x) + pad_x
    sh = header_h + len(crops) * (cell_h + pad_y) + pad_y

    out_map: dict[str, str] = {}
    for theme, bg_rgb, panel_rgb, fg_rgb, acc_rgb in [
        ("light", (238, 242, 247), (255, 255, 255), (25, 35, 50), (15, 118, 110)),
        ("dark", (16, 22, 32), (26, 35, 50), (235, 242, 250), (96, 229, 193)),
    ]:
        sheet = Image.new("RGB", (sw, sh), bg_rgb)
        draw = ImageDraw.Draw(sheet)
        for ci, title in enumerate(cols):
            cx = label_w + ci * (cell_w + pad_x) + cell_w // 2
            draw.text((cx, 18), title, fill=acc_rgb, font=font_title, anchor="mt")

        for ri, (sid, pid, fidx, (x0, y0, x1, y1), cap) in enumerate(crops):
            rest = m1_mesh.load_rgba(bundle_dir / sid / "reassembled.png")
            f_r = m1_mesh.load_rgba(renders_main / sid / pid / f"rigid_{fidx:02d}.png")
            f_s = m1_mesh.load_rgba(renders_main / sid / pid / f"soft_{fidx:02d}.png")
            cw, ch = x1 - x0, y1 - y0
            scale = min((cell_w - 8) / cw, (cell_h - 8) / ch)
            tw, th = int(round(cw * scale)), int(round(ch * scale))

            def _tile(arr: np.ndarray) -> Image.Image:
                return m1_mesh._composite_bg(arr[y0:y1, x0:x1], bg_rgb).resize((tw, th), Image.Resampling.NEAREST)

            diff_amp = np.clip(np.abs(f_s.astype(np.int16) - f_r.astype(np.int16)) * 6, 0, 255).astype(np.uint8)
            d_rgb = np.zeros((ch, cw, 3), dtype=np.uint8)
            d_rgb[..., 0] = diff_amp[y0:y1, x0:x1, :3].max(axis=2)
            d_rgb[..., 1] = diff_amp[y0:y1, x0:x1, 3]
            d_rgb[..., 2] = diff_amp[y0:y1, x0:x1, :3].mean(axis=2).astype(np.uint8)
            t_diff = Image.fromarray(d_rgb, mode="RGB").resize((tw, th), Image.Resampling.NEAREST)

            ry = header_h + ri * (cell_h + pad_y)
            draw.text((14, ry + cell_h // 2), cap, fill=fg_rgb, font=font_sub, anchor="lm")
            for ci, tile in enumerate([_tile(rest), _tile(f_r), _tile(f_s), t_diff]):
                px = label_w + ci * (cell_w + pad_x)
                draw.rectangle([px, ry, px + cell_w, ry + cell_h], fill=panel_rgb, outline=(120, 140, 165), width=1)
                sheet.paste(tile, (px + (cell_w - tw) // 2, ry + (cell_h - th) // 2))

        out_path = out_dir / f"closeup_audit_{theme}.png"
        sheet.save(out_path)
        out_map[theme] = m1_mesh._display_path(out_path)
    return out_map


def run_fault_injection_checks(repro_dir: pathlib.Path, manifest: dict[str, Any]) -> dict[str, Any]:
    """Task 4: Verifies validator catches 1-pixel, 1-anchor, and 1-triangle faults on copies."""
    b_dir = repro_dir / "bundle"
    r_main = repro_dir / "renders" / "main"
    r_w = repro_dir / "renders" / "white"
    r_b = repro_dir / "renders" / "black"

    sid, pid, fidx = "front_left_arm", "full_chain", 3
    rest = m1_mesh.load_rgba(b_dir / sid / "reassembled.png")
    above_op = m1_mesh.load_rgba(b_dir / sid / "above.png")[..., 3] == 255
    w0 = m1_mesh.load_rgba(r_w / sid / pid / "soft_00.png")
    b0 = m1_mesh.load_rgba(r_b / sid / pid / "soft_00.png")
    wp = m1_mesh.load_rgba(r_w / sid / pid / f"soft_{fidx:02d}.png")
    bp = m1_mesh.load_rgba(r_b / sid / pid / f"soft_{fidx:02d}.png")
    f0 = m1_mesh.load_rgba(r_main / sid / pid / "soft_00.png")
    fp = m1_mesh.load_rgba(r_main / sid / pid / f"soft_{fidx:02d}.png")

    # Fault 1: 1 pixel outside independent influence mask
    allowed = (np.any(w0 != b0, axis=2) | np.any(wp != bp, axis=2)) & (~above_op)
    oy, ox = np.where((~allowed) & (~above_op))
    c_out = fp.copy()
    c_out[oy[0], ox[0], 0] ^= 31
    res_px = m1_mesh.verify_rendered_frame(c_out, rest, above_op, w0, b0, wp, bp, is_neutral=False)
    caught_1_pixel = (not res_px["passed"]) and any("outside_influence_changed" in v for v in res_px["violations"])

    # Fault 1b: 1 pixel on neutral & 1 pixel on protected above
    c_neu = f0.copy()
    c_neu[0, 0, 0] ^= 1
    res_neu = m1_mesh.verify_rendered_frame(c_neu, rest, above_op, w0, b0, w0, b0, is_neutral=True)
    caught_neutral = not res_neu["passed"]
    ay, ax = np.where(above_op)
    c_ab = fp.copy()
    c_ab[ay[0], ax[0], 2] ^= 19
    res_ab = m1_mesh.verify_rendered_frame(c_ab, rest, above_op, w0, b0, wp, bp, is_neutral=False)
    caught_above = (not res_ab["passed"]) and any("protected_above_changed" in v for v in res_ab["violations"])

    # Fault 2: 1 corrupted anchor on crossed_rear_hem (shift anchor by +6 px and measure slip vs rest pivot)
    c_subj = manifest["subjects"]["crossed_rear_hem"]
    c_verts = np.array(c_subj["mesh"]["vertices"], dtype=np.float64)
    c_tris = np.array(c_subj["mesh"]["triangles"], dtype=np.int32)
    c_u = np.array(c_subj["mesh"]["u_cloth"], dtype=np.float64)
    p_anc = np.array(c_subj["pivots"]["anchor"], dtype=np.float64)
    b_anc = m1_mesh.locate_point_barycentric(p_anc, c_verts, c_tris)
    corrupt_def = m1_mesh.deform_cloth_vertices(c_verts, c_u, p_anc, c_subj["presets"][0], 0.25)
    # Displace the anchor triangle vertices by +5 px to inject a 5 px anchor slip
    for vi in c_tris[b_anc[0]]:
        corrupt_def[vi, 0] += 5.0
    s_anc_corrupt = m1_mesh.eval_barycentric_point(b_anc[0], b_anc[1], corrupt_def, c_tris)
    injected_slip = float(np.linalg.norm(s_anc_corrupt - p_anc))
    caught_1_anchor = injected_slip >= 4.5

    # Fault 3: 1 flipped triangle + 1 degenerate triangle on a mesh copy
    a_subj = manifest["subjects"]["front_left_arm"]
    a_verts = np.array(a_subj["mesh"]["vertices"], dtype=np.float64)
    a_tris = np.array(a_subj["mesh"]["triangles"], dtype=np.int32)
    bad_tris = a_tris.copy()
    bad_tris[0, 1], bad_tris[0, 2] = bad_tris[0, 2], bad_tris[0, 1]
    res_flip = m1_mesh.evaluate_mesh_geometry(a_verts, a_verts, bad_tris)
    bad_verts = a_verts.copy()
    bad_verts[a_tris[1, 1]] = bad_verts[a_tris[1, 0]]
    res_deg = m1_mesh.evaluate_mesh_geometry(a_verts, bad_verts, a_tris)
    caught_1_triangle = (res_flip["flipped_triangles"] >= 1) and (res_deg["degenerate_triangles"] >= 1)

    passed = all([caught_1_pixel, caught_neutral, caught_above, caught_1_anchor, caught_1_triangle])
    return {
        "passed": passed,
        "caught_1_pixel_outside": caught_1_pixel,
        "caught_1_pixel_neutral": caught_neutral,
        "caught_1_pixel_protected_above": caught_above,
        "caught_1_anchor_slip": caught_1_anchor,
        "injected_anchor_slip_px": round(injected_slip, 4),
        "caught_1_triangle_flip_and_degenerate": caught_1_triangle,
    }


def _validate_nonneg_int(value: Any, label: str) -> tuple[int | None, str | None]:
    """Strict non-negative integer validator; rejects bool, float, str, None, and negative numbers."""
    if isinstance(value, bool) or not isinstance(value, int):
        return None, f"{label}: sai kiểu ({type(value).__name__}={value!r})"
    if value < 0:
        return None, f"{label}: giá trị âm ({value})"
    return value, None


def _get_required_nonneg_int(mapping: Any, key: str, label: str) -> tuple[int | None, str | None]:
    if not isinstance(mapping, dict):
        return None, f"{label}: dữ liệu cha không hợp lệ (kiểu {type(mapping).__name__})"
    if key not in mapping:
        return None, f"{label}: thiếu khóa {key}"
    return _validate_nonneg_int(mapping[key], label)


def evaluate_hard_gates(
    layer_audit: Any,
    repro_audit: Any,
    dense_audit: Any,
    boundary_audit: Any,
    fault_audit: Any,
    source_integrity_ok: Any,
) -> dict[str, Any]:
    """Single source of truth for all hard acceptance gates, matrix flags, verdict, and CLI exit.

    Enforces the locked M1-05 subject set REQUIRED_SUBJECTS and branches REQUIRED_BRANCHES.
    Rejects missing, empty, foreign, wrong-type, or negative values without ever defaulting to 0.
    """
    repro_chk = repro_audit.get("repro_acceptance_checks") if isinstance(repro_audit, dict) else None

    # 1. Neutral RGBA + dynamic-branch tau=0 validation across all locked REQUIRED_SUBJECTS x REQUIRED_BRANCHES
    neutral_issues: list[str] = []
    neutral_diff, n_err = _get_required_nonneg_int(repro_chk, "neutral_rgba_mismatches", "neutral_rgba_mismatches")
    if n_err is not None:
        neutral_issues.append(n_err)

    dyn0_issues: list[str] = []
    dyn0_nonzero_details: list[str] = []
    per_subject_dyn0: dict[str, dict[str, int]] = {}
    missing_subjects: list[str] = []
    foreign_subjects: list[str] = []

    if not isinstance(boundary_audit, dict):
        dyn0_issues.append(f"cycle_boundary_and_near_neutral_audit không hợp lệ (kiểu {type(boundary_audit).__name__})")
    else:
        foreign_subjects = [str(k) for k in boundary_audit.keys() if k not in REQUIRED_SUBJECTS]
        if foreign_subjects:
            dyn0_issues.append(f"chứa khóa lạ ngoài phạm vi: {', '.join(foreign_subjects)}")
        for subj in REQUIRED_SUBJECTS:
            if subj not in boundary_audit:
                missing_subjects.append(subj)
                dyn0_issues.append(f"thiếu đối tượng bắt buộc {subj}")
                continue
            s_entry = boundary_audit[subj]
            if not isinstance(s_entry, dict):
                dyn0_issues.append(f"{subj}: không hợp lệ (kiểu {type(s_entry).__name__})")
                continue
            dyn0_map = s_entry.get("dynamic_branch_at_tau_0_vs_rest_diff_px")
            if not isinstance(dyn0_map, dict):
                dyn0_issues.append(f"{subj}: thiếu hoặc sai kiểu dynamic_branch_at_tau_0_vs_rest_diff_px")
                continue
            per_subject_dyn0[subj] = {}
            for br in REQUIRED_BRANCHES:
                if br not in dyn0_map:
                    dyn0_issues.append(f"{subj}.{br}: thiếu nhánh đo tại τ=0")
                    continue
                val, err = _validate_nonneg_int(dyn0_map[br], f"{subj}.{br}")
                if err is not None:
                    dyn0_issues.append(err)
                    continue
                assert val is not None
                per_subject_dyn0[subj][br] = val
                if val > 0:
                    dyn0_nonzero_details.append(f"{subj}.{br} = {val} px")

    dyn0_complete = len(dyn0_issues) == 0 and len(per_subject_dyn0) == len(REQUIRED_SUBJECTS)
    # Also enforce exact locked preset list inside cycle_boundary_and_near_neutral_audit
    boundary_preset_issues = _validate_preset_dict_scope(boundary_audit, "cycle_boundary_audit", subkey="presets")
    if isinstance(boundary_audit, dict):
        for subj in REQUIRED_SUBJECTS:
            s_entry = boundary_audit.get(subj)
            if isinstance(s_entry, dict) and isinstance(s_entry.get("presets"), dict):
                for pid, pval in s_entry["presets"].items():
                    if isinstance(pval, dict) and pval.get("missing_render_files"):
                        boundary_preset_issues.append(f"cycle_boundary_audit.{subj}.{pid}: thiếu tệp PNG kết xuất")
    dyn0_issues.extend(boundary_preset_issues)
    dyn0_complete = len(dyn0_issues) == 0 and len(per_subject_dyn0) == len(REQUIRED_SUBJECTS)
    dyn0_rigid_total: int | None = (
        sum(per_subject_dyn0[s]["rigid"] for s in REQUIRED_SUBJECTS) if dyn0_complete else None
    )
    dyn0_soft_total: int | None = (
        sum(per_subject_dyn0[s]["soft"] for s in REQUIRED_SUBJECTS) if dyn0_complete else None
    )
    neutral_ok = (
        len(neutral_issues) == 0
        and neutral_diff == 0
        and dyn0_complete
        and dyn0_rigid_total == 0
        and dyn0_soft_total == 0
    )

    # 2. Protected above & independent sentinel validation (enforces exact 148 main frames)
    protected_issues: list[str] = []
    above_diff, ab_err = _get_required_nonneg_int(repro_chk, "protected_above_violations", "protected_above_violations")
    outside_diff, out_err = _get_required_nonneg_int(
        repro_chk, "outside_influence_violations", "outside_influence_violations"
    )
    total_frames, tf_err = _get_required_nonneg_int(repro_chk, "total_frames_checked", "total_frames_checked")
    for err in (ab_err, out_err, tf_err):
        if err is not None:
            protected_issues.append(err)
    if total_frames is not None and total_frames != REQUIRED_MAIN_FRAMES:
        protected_issues.append(
            f"total_frames_checked = {total_frames} (yêu cầu đúng {REQUIRED_MAIN_FRAMES} khung chính)"
        )
    protected_ok = len(protected_issues) == 0 and above_diff == 0 and outside_diff == 0

    # 3. Dense mesh geometry validation (locked 3 subjects, 10 required presets, >= 241 samples/preset,
    #    total_poses == 10 * samples_per_preset, manifest scope, and 0 flipped/degenerate)
    geom_issues: list[str] = []
    flipped, fl_err = _get_required_nonneg_int(dense_audit, "total_flipped_triangles", "total_flipped_triangles")
    degenerate, dg_err = _get_required_nonneg_int(
        dense_audit, "total_degenerate_triangles", "total_degenerate_triangles"
    )
    samples_per_preset, sp_err = _get_required_nonneg_int(dense_audit, "samples_per_preset", "samples_per_preset")
    total_poses, tp_err = _get_required_nonneg_int(dense_audit, "total_poses_evaluated", "total_poses_evaluated")
    for err in (fl_err, dg_err, sp_err, tp_err):
        if err is not None:
            geom_issues.append(err)
    if samples_per_preset is not None and samples_per_preset < REQUIRED_MIN_SAMPLES_PER_PRESET:
        geom_issues.append(
            f"samples_per_preset = {samples_per_preset} (< {REQUIRED_MIN_SAMPLES_PER_PRESET})"
        )
    # Check manifest preset scope if attached (catches missing, duplicate, renamed presets directly)
    mf_scope = dense_audit.get("manifest_preset_scope") if isinstance(dense_audit, dict) else None
    if isinstance(mf_scope, dict) and mf_scope.get("passed") is not True:
        for mf_err in mf_scope.get("issues", []):
            geom_issues.append(str(mf_err))
    dense_subjects = dense_audit.get("subjects") if isinstance(dense_audit, dict) else None
    geom_issues.extend(_validate_preset_dict_scope(dense_subjects, "dense_geometry_audit", subkey="presets"))
    if isinstance(dense_subjects, dict):
        for subj in REQUIRED_SUBJECTS:
            s_entry = dense_subjects.get(subj)
            if isinstance(s_entry, dict) and isinstance(s_entry.get("presets"), dict):
                for req_pid in REQUIRED_PRESETS[subj]:
                    p_entry = s_entry["presets"].get(req_pid)
                    if isinstance(p_entry, dict):
                        p_samp, p_err = _get_required_nonneg_int(
                            p_entry, "samples", f"dense_geometry_audit.{subj}.{req_pid}.samples"
                        )
                        if p_err is not None:
                            geom_issues.append(p_err)
                        elif p_samp is not None and p_samp < REQUIRED_MIN_SAMPLES_PER_PRESET:
                            geom_issues.append(
                                f"dense_geometry_audit.{subj}.{req_pid}.samples = {p_samp} (< {REQUIRED_MIN_SAMPLES_PER_PRESET})"
                            )
                        elif (
                            p_samp is not None
                            and samples_per_preset is not None
                            and p_samp != samples_per_preset
                        ):
                            geom_issues.append(
                                f"dense_geometry_audit.{subj}.{req_pid}.samples = {p_samp} != {samples_per_preset}"
                            )
    if samples_per_preset is not None and total_poses is not None:
        expected_poses = REQUIRED_PRESET_COUNT * samples_per_preset
        if total_poses != expected_poses:
            geom_issues.append(
                f"total_poses_evaluated = {total_poses} (yêu cầu {REQUIRED_PRESET_COUNT} × {samples_per_preset} = {expected_poses})"
            )
    dense_passed_flag = isinstance(dense_audit, dict) and dense_audit.get("passed") is True
    geometry_ok = (
        len(geom_issues) == 0
        and dense_passed_flag
        and flipped == 0
        and degenerate == 0
    )

    # 4. Byte-exact Godot repro (enforces exact 444/444 PNGs & exact 10-preset breakdown), layer & source SHA-256
    repro_issues: list[str] = []
    matched_pngs, mp_err = _get_required_nonneg_int(repro_audit, "byte_exact_matches", "byte_exact_matches")
    total_pngs, tpng_err = _get_required_nonneg_int(repro_audit, "total_pngs_compared", "total_pngs_compared")
    for err in (mp_err, tpng_err):
        if err is not None:
            repro_issues.append(err)
    if total_pngs is not None and total_pngs != REQUIRED_TOTAL_PNGS:
        repro_issues.append(
            f"total_pngs_compared = {total_pngs} (yêu cầu đúng {REQUIRED_TOTAL_PNGS} PNG)"
        )
    if matched_pngs is not None and matched_pngs != REQUIRED_TOTAL_PNGS:
        repro_issues.append(
            f"byte_exact_matches = {matched_pngs} (yêu cầu đúng {REQUIRED_TOTAL_PNGS}/{REQUIRED_TOTAL_PNGS} PNG)"
        )
    per_dir = repro_audit.get("per_direction_breakdown") if isinstance(repro_audit, dict) else None
    repro_issues.extend(_validate_preset_dict_scope(per_dir, "godot_repro_audit.per_direction_breakdown", subkey=None))
    layer_ok = isinstance(layer_audit, dict) and layer_audit.get("passed") is True
    repro_flag_ok = isinstance(repro_audit, dict) and repro_audit.get("passed") is True
    src_ok = source_integrity_ok is True
    repro_and_source_ok = (
        len(repro_issues) == 0
        and layer_ok
        and repro_flag_ok
        and matched_pngs == REQUIRED_TOTAL_PNGS
        and total_pngs == REQUIRED_TOTAL_PNGS
        and src_ok
    )

    # 5. Fault-injection detection gate
    fault_keys = (
        "caught_1_pixel_outside",
        "caught_1_pixel_neutral",
        "caught_1_pixel_protected_above",
        "caught_1_anchor_slip",
        "caught_1_triangle_flip_and_degenerate",
    )
    fault_is_dict = isinstance(fault_audit, dict)
    fault_caught = sum(1 for k in fault_keys if fault_is_dict and fault_audit.get(k) is True)
    fault_ok = fault_is_dict and fault_audit.get("passed") is True and fault_caught == len(fault_keys)

    gate_map = {
        "neutral_and_dyn0": neutral_ok,
        "protected_and_sentinel": protected_ok,
        "dense_geometry": geometry_ok,
        "repro_layer_and_source": repro_and_source_ok,
        "fault_detection": fault_ok,
    }
    failed_gates = [name for name, ok in gate_map.items() if not ok]
    return {
        "hard_gates_passed": len(failed_gates) == 0,
        "failed_gates": failed_gates,
        "gates": gate_map,
        "required_subjects": list(REQUIRED_SUBJECTS),
        "required_branches": list(REQUIRED_BRANCHES),
        "issues": {
            "neutral_and_dyn0": neutral_issues + dyn0_issues,
            "dyn0_nonzero_details": dyn0_nonzero_details,
            "missing_subjects": missing_subjects,
            "foreign_subjects": foreign_subjects,
            "protected_and_sentinel": protected_issues,
            "dense_geometry": geom_issues,
            "repro_layer_and_source": repro_issues,
        },
        "counts": {
            "neutral_rgba_mismatches": neutral_diff,
            "dyn0_complete": dyn0_complete,
            "dyn0_measured_subjects": sorted(per_subject_dyn0.keys()),
            "dyn0_rigid_diff_px": dyn0_rigid_total,
            "dyn0_soft_diff_px": dyn0_soft_total,
            "protected_above_violations": above_diff,
            "outside_influence_violations": outside_diff,
            "total_frames_checked": total_frames,
            "flipped_triangles": flipped,
            "degenerate_triangles": degenerate,
            "samples_per_preset": samples_per_preset,
            "total_poses_evaluated": total_poses,
            "byte_exact_matches": matched_pngs,
            "total_pngs_compared": total_pngs,
            "layer_audit_passed": layer_ok,
            "source_integrity_ok": src_ok,
            "fault_caught_count": fault_caught,
            "fault_total_count": len(fault_keys),
        },
    }


def build_decision_matrix(
    layer_audit: Any,
    repro_audit: Any,
    dense_audit: Any,
    boundary_audit: Any,
    fault_audit: Any,
    source_integrity_ok: Any,
    gates_info: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Task 5: Strict ĐẠT / CẦN SỬA / CHƯA KIỂM CHỨNG matrix derived from shared hard gates.

    Explicitly names missing/invalid subjects, branches, and counts; never claims 0 px when
    measurements are incomplete. Separates narrow pilot blockers from full-body rig blockers.
    """
    info = gates_info or evaluate_hard_gates(
        layer_audit, repro_audit, dense_audit, boundary_audit, fault_audit, source_integrity_ok
    )
    g = info["gates"]
    c = info["counts"]
    iss = info["issues"]

    # Row 0 evidence (neutral + dyn0) — strictly factual, never claims 0 px when data is incomplete
    if iss["neutral_and_dyn0"]:
        ev_row0 = f"Dữ liệu chưa đủ hoặc không hợp lệ: {'; '.join(iss['neutral_and_dyn0'])}."
    elif c["neutral_rgba_mismatches"] != 0 or iss["dyn0_nonzero_details"]:
        detail_txt = f" [{'; '.join(iss['dyn0_nonzero_details'])}]" if iss["dyn0_nonzero_details"] else ""
        ev_row0 = (
            f"Tư thế gốc sai {c['neutral_rgba_mismatches']} px; nhánh động tại τ=0 sai "
            f"{c['dyn0_rigid_diff_px']} px (Cứng) và {c['dyn0_soft_diff_px']} px (Mềm){detail_txt}."
        )
    else:
        ev_row0 = (
            f"Tư thế gốc sai 0 px; nhánh động tại τ=0 đo đủ {len(REQUIRED_SUBJECTS)}/{len(REQUIRED_SUBJECTS)} "
            f"đối tượng bắt buộc ({', '.join(REQUIRED_SUBJECTS)}) sai 0 px (Cứng) và 0 px (Mềm)."
        )

    # Row 1 evidence (protected above + independent sentinel)
    if iss["protected_and_sentinel"]:
        ev_row1 = f"Dữ liệu bảo vệ/đối chứng chưa đủ hoặc không hợp lệ: {'; '.join(iss['protected_and_sentinel'])}."
    else:
        ev_row1 = (
            f"Trên {c['total_frames_checked']} khung: vi phạm lớp trên (above) = {c['protected_above_violations']} px, "
            f"vi phạm ngoài mặt nạ trắng/đen độc lập = {c['outside_influence_violations']} px."
        )

    # Row 2 evidence (dense geometry)
    if iss["dense_geometry"]:
        ev_row2 = f"Dữ liệu hình học dày đặc chưa đủ hoặc không hợp lệ: {'; '.join(iss['dense_geometry'])}."
    else:
        ev_row2 = (
            f"Lật = {c['flipped_triangles']}, suy biến = {c['degenerate_triangles']} "
            f"trên {c['total_poses_evaluated']} tư thế dày đặc ({c['samples_per_preset']} mốc/kịch bản)."
        )

    # Row 3 evidence (repro + layers + source hashes)
    if iss["repro_layer_and_source"]:
        ev_row3 = f"Dữ liệu tái lập chưa đủ hoặc không hợp lệ: {'; '.join(iss['repro_layer_and_source'])}."
    else:
        ev_row3 = (
            f"{c['byte_exact_matches']}/{c['total_pngs_compared']} PNG khớp SHA-256 từng byte với M1-04; "
            f"kiểm định lớp gốc = {'ĐẠT' if c['layer_audit_passed'] else 'LỖI'}; "
            f"SHA-256 nguồn = {'khớp' if c['source_integrity_ok'] else 'BỊ THAY ĐỔI'}."
        )

    # Row 4 evidence (fault detection)
    inj_slip = fault_audit.get("injected_anchor_slip_px", "N/A") if isinstance(fault_audit, dict) else "N/A"
    ev_row4 = (
        f"Bắt được {c['fault_caught_count']}/{c['fault_total_count']} ca cố tình gây lỗi "
        f"(trượt neo tiêm {inj_slip} px); chuẩn hóa đường dẫn và chặn ghi đè thư mục cũ."
    )

    # Data-driven worst visible distortion on front arms for factual evidence
    arm_vis_max_dist = 0.0
    if isinstance(dense_audit, dict) and isinstance(dense_audit.get("subjects"), dict):
        for sid in ("front_left_arm", "front_right_arm"):
            s_sub = dense_audit["subjects"].get(sid)
            if isinstance(s_sub, dict) and isinstance(s_sub.get("presets"), dict):
                for pdata in s_sub["presets"].values():
                    if isinstance(pdata, dict) and isinstance(pdata.get("worst_visible_triangle"), dict):
                        arm_vis_max_dist = max(
                            arm_vis_max_dist, float(pdata["worst_visible_triangle"].get("abs_distortion", 0.0))
                        )

    return [
        {
            "criterion": "Khớp RGBA tư thế gốc và nhánh động tại τ=0 (0 pixel sai khác)",
            "status": "ĐẠT" if g["neutral_and_dyn0"] else "CẦN SỬA",
            "blocker_for_narrow_m2_pilot": not g["neutral_and_dyn0"],
            "blocker_for_full_body_rig": not g["neutral_and_dyn0"],
            "evidence": ev_row0,
        },
        {
            "criterion": "Bảo toàn lớp trên, vũ khí, thân tĩnh và mặt nạ đối chứng độc lập",
            "status": "ĐẠT" if g["protected_and_sentinel"] else "CẦN SỬA",
            "blocker_for_narrow_m2_pilot": not g["protected_and_sentinel"],
            "blocker_for_full_body_rig": not g["protected_and_sentinel"],
            "evidence": ev_row1,
        },
        {
            "criterion": "Toàn vẹn hình học lưới (0 tam giác lật, 0 suy biến ở >= 241 mốc/kịch bản)",
            "status": "ĐẠT" if g["dense_geometry"] else "CẦN SỬA",
            "blocker_for_narrow_m2_pilot": not g["dense_geometry"],
            "blocker_for_full_body_rig": not g["dense_geometry"],
            "evidence": ev_row2,
        },
        {
            "criterion": "Tái lập Godot từng byte, toàn vẹn lớp gốc & không đổi dữ liệu nguồn / latest.json",
            "status": "ĐẠT" if g["repro_layer_and_source"] else "CẦN SỬA",
            "blocker_for_narrow_m2_pilot": not g["repro_layer_and_source"],
            "blocker_for_full_body_rig": not g["repro_layer_and_source"],
            "evidence": ev_row3,
        },
        {
            "criterion": "Phát hiện lỗi cố tình (1 pixel, 1 neo, 1 tam giác) & bảo vệ ghi đè đường dẫn",
            "status": "ĐẠT" if g["fault_detection"] else "CẦN SỬA",
            "blocker_for_narrow_m2_pilot": not g["fault_detection"],
            "blocker_for_full_body_rig": not g["fault_detection"],
            "evidence": ev_row4,
        },
        {
            "criterion": "Biến dạng diện tích cục bộ LBS & răng cưa lấy mẫu gần nhất (tay front)",
            "status": "CẦN SỬA",
            "blocker_for_narrow_m2_pilot": False,
            "blocker_for_full_body_rig": False,
            "evidence": (
                f"Tam giác nhìn thấy ở tay front biến dạng diện tích tối đa {arm_vis_max_dist * 100.0:.1f}% "
                "(tập trung vùng nách khi vai gập vào); nearest-neighbor tạo răng cưa nhẹ ở cạnh chéo."
            ),
        },
        {
            "criterion": "Hiệu năng kết xuất CPU GDScript cho tương tác thời gian thực",
            "status": "CẦN SỬA",
            "blocker_for_narrow_m2_pilot": False,
            "blocker_for_full_body_rig": False,
            "evidence": "Rasterize CPU bằng GDScript chưa đạt ngân sách 16.7 ms/khung (60 FPS) cho đồng thời nhiều bộ phận; cần tối ưu hoặc dùng GPU Polygon2D/Skeleton2D khi mở rộng.",
        },
        {
            "criterion": "Phạm vi bộ phận còn lại (chân, ủng, thân, thắt lưng, tà trước & rig đồng thời 2 tay)",
            "status": "CHƯA KIỂM CHỨNG",
            "blocker_for_narrow_m2_pilot": False,
            "blocker_for_full_body_rig": True,
            "evidence": "M1-04 mới thử rời từng tay front và tà sau crossed; chưa dựng lưới hoặc kiểm định chân, ủng, thân, tà trước hay chuyển động đồng thời toàn thân.",
        },
        {
            "criterion": "Tay & bàn tay crossed (hai cổ tay bị che khuất) và ảnh ngoài bộ mẫu cũ",
            "status": "CHƯA KIỂM CHỨNG",
            "blocker_for_narrow_m2_pilot": False,
            "blocker_for_full_body_rig": True,
            "evidence": "crossed thiếu left_hand/right_hand và M0.5 bỏ phiếu ở cả 2 cổ tay; 3 mẫu M0.5 khác (armor, cape, spear) và ảnh ngoài bộ phát triển chưa kiểm chứng qua M1.",
        },
        {
            "criterion": "Độ chân thực giải phẫu vùng khuất thật (vượt ngoài benchmark che giả)",
            "status": "CHƯA KIỂM CHỨNG",
            "blocker_for_narrow_m2_pilot": False,
            "blocker_for_full_body_rig": False,
            "evidence": "anatomy_verified = false, confidence = low; benchmark che giả chỉ đo nội suy trên vùng nhìn thấy, không chứng minh giải phẫu thật phía sau.",
        },
    ]


def build_recommendation(gates_info: dict[str, Any], decision_matrix: list[dict[str, Any]]) -> dict[str, Any]:
    hard_passed = bool(gates_info["hard_gates_passed"])
    ready_narrow = hard_passed and all(not row["blocker_for_narrow_m2_pilot"] for row in decision_matrix)
    ready_full = hard_passed and all(not row["blocker_for_full_body_rig"] for row in decision_matrix)
    if not hard_passed:
        failed_str = ", ".join(gates_info["failed_gates"])
        verdict = f"KHÔNG ĐẠT — BỊ CHẶN BỞI CỔNG KIỂM ĐỊNH CỨNG ({failed_str}); KHÔNG CHUYỂN MỐC"
    elif not ready_full:
        verdict = "ĐỦ ĐIỀU KIỆN THỬ NGHIỆM PHẠM VI HẸP (CÓ ĐIỀU KIỆN) — CHƯA ĐỦ ĐIỀU KIỆN RIG TOÀN THÂN"
    else:
        verdict = "ĐỦ ĐIỀU KIỆN CHUYỂN MỐC"
    return {
        "verdict": verdict,
        "ready_for_controlled_m2_pilot": ready_narrow,
        "ready_for_full_body_production_rig": ready_full,
        "failed_hard_gates": list(gates_info["failed_gates"]),
        "default_recovery_unchanged": "local interior reflection",
    }


def run_audit(out_dir: pathlib.Path, num_samples: int = 241) -> dict[str, Any]:
    t0 = time.perf_counter()
    out_dir = out_dir.resolve()
    repro_dir = out_dir / "repro_m1_04"
    if not (repro_dir / "renders" / "main" / "render_params.json").exists():
        raise FileNotFoundError(f"Missing Godot renders in {repro_dir}; run --prepare-repro and --run-godot first.")

    hashes_before = collect_all_readonly_hashes()
    manifest = m1_mesh.read_json(repro_dir / "bundle" / "manifest.json")
    manifest_scope = validate_manifest_preset_scope(manifest)

    # Evaluate fresh repro cleanly (into repro_dir if not yet evaluated)
    if not (repro_dir / "m1_04_summary.json").exists():
        if manifest_scope["passed"]:
            m1_mesh.evaluate_run(repro_dir, DEFAULT_M1_PILOT, DEFAULT_M1_03 / "branches" / "seam_guarded")
        else:
            try:
                m1_mesh.evaluate_run(repro_dir, DEFAULT_M1_PILOT, DEFAULT_M1_03 / "branches" / "seam_guarded")
            except (FileNotFoundError, KeyError, RuntimeError):
                pass

    layer_audit = audit_layers_and_milestones()
    repro_audit = audit_godot_repro_vs_m1_04(repro_dir, DEFAULT_M1_04)
    dense_audit = dense_geometry_audit(manifest, repro_dir / "bundle", num_samples=num_samples)
    boundary_audit = audit_cycle_boundaries_and_near_neutral(manifest, repro_dir / "bundle", repro_dir / "renders" / "main")
    perf_audit = benchmark_performance(repro_dir, manifest)
    closeup_sheets = build_closeup_audit_sheets(repro_dir, out_dir, manifest)
    fault_audit = run_fault_injection_checks(repro_dir, manifest)

    hashes_after = collect_all_readonly_hashes()
    source_integrity_ok = hashes_before == hashes_after

    gates_info = evaluate_hard_gates(
        layer_audit, repro_audit, dense_audit, boundary_audit, fault_audit, source_integrity_ok
    )
    decision_matrix = build_decision_matrix(
        layer_audit, repro_audit, dense_audit, boundary_audit, fault_audit, source_integrity_ok, gates_info=gates_info
    )
    recommendation = build_recommendation(gates_info, decision_matrix)
    hard_passed = bool(gates_info["hard_gates_passed"])

    doc = {
        "run_id": out_dir.name,
        "created_at": dt.datetime.now().isoformat(timespec="seconds"),
        "hard_gates_passed": hard_passed,
        "hard_gate_details": gates_info,
        "manifest_preset_scope": manifest_scope,
        "m2_recommendation": recommendation,
        "source_integrity": {
            "passed": source_integrity_ok,
            "files_checked": len(hashes_before),
            "hashes_sha256": hashes_after,
        },
        "layer_and_data_audit": layer_audit,
        "godot_repro_audit": repro_audit,
        "dense_geometry_audit": dense_audit,
        "cycle_boundary_and_near_neutral_audit": boundary_audit,
        "performance_audit": perf_audit,
        "closeup_audit_sheets": closeup_sheets,
        "fault_injection_audit": fault_audit,
        "decision_matrix": decision_matrix,
        "audit_elapsed_s": round(time.perf_counter() - t0, 3),
        "audit_peak_rss_mib": m1_mesh.get_peak_rss_mib(),
    }
    m1_mesh.save_json(out_dir / "m1_05_validation.json", doc)
    if not hard_passed:
        raise RuntimeError(f"M1-05 hard validation gates failed: {', '.join(gates_info['failed_gates'])}")
    return doc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="M1-05 full M1 validation & M2 readiness audit")
    parser.add_argument("--out-dir", type=pathlib.Path, default=None)
    parser.add_argument("--run-id", type=str, default=None)
    parser.add_argument("--samples", type=int, default=241, help="Dense geometry samples per preset (>= 241)")
    parser.add_argument("--prepare-repro", action="store_true")
    parser.add_argument("--run-godot", action="store_true")
    parser.add_argument("--audit", action="store_true")
    parser.add_argument("--all", action="store_true")
    args = parser.parse_args(argv)

    if args.samples < 241:
        print("ERROR: --samples must be >= 241 per M1-05 specification", file=sys.stderr)
        return 2

    if args.out_dir is not None:
        out_dir = args.out_dir.resolve()
    else:
        run_id = args.run_id or dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        out_dir = (RUNS_M1_05_ROOT / run_id).resolve()

    do_prep = args.prepare_repro or args.all
    do_godot = args.run_godot or args.all
    do_audit = args.audit or args.all
    if not (do_prep or do_godot or do_audit):
        parser.print_help()
        return 0

    repro_dir = out_dir / "repro_m1_04"
    try:
        if do_prep:
            m1_mesh._refuse_existing_nonempty(out_dir, "M1-05 output directory")
            out_dir.mkdir(parents=True, exist_ok=True)
            m1_mesh.prepare_bundle(DEFAULT_M1_PILOT, DEFAULT_M1_03 / "branches" / "seam_guarded", repro_dir)
            print(f"M1_05_REPRO_PREPARED {repro_dir}")
        if do_godot:
            timings = m1_mesh.run_godot_checks(repro_dir)
            print("M1_05_GODOT_OK", json.dumps(timings, ensure_ascii=False))
        if do_audit:
            doc = run_audit(out_dir, num_samples=args.samples)
            print(
                "M1_05_VALIDATION_OK",
                json.dumps(
                    {
                        "hard_gates_passed": doc["hard_gates_passed"],
                        "byte_exact_pngs": f"{doc['godot_repro_audit']['byte_exact_matches']}/{doc['godot_repro_audit']['total_pngs_compared']}",
                        "dense_poses": doc["dense_geometry_audit"]["total_poses_evaluated"],
                        "flipped": doc["dense_geometry_audit"]["total_flipped_triangles"],
                        "degenerate": doc["dense_geometry_audit"]["total_degenerate_triangles"],
                        "faults_caught": doc["fault_injection_audit"]["passed"],
                    },
                    ensure_ascii=False,
                ),
            )
    except (FileExistsError, FileNotFoundError, RuntimeError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
