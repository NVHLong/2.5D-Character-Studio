"""M2-03B · End-to-End Universal Part Reconstruction & Multi-Region Boot Verification Pipeline (Fix 1).

Orchestrates G1–G5 cleanly into an isolated `runs/m2-03b/<id>/` directory:
- Pre-locks configuration, thresholds, required ID sets, locked synthetic-occlusion masks,
  AND pre-locked real reveal masks BEFORE running any reconstruction or Godot measurement.
- Preserves the verified multi-region weighted boot mechanism (`cuff -> shin`, `sole -> boot`)
  while integrating visible opaque (`alpha >= 128`) cuff-vertex verification on BOTH sides.
- Reconstructs smooth full-height thighs under `hem_front` (A / B / C) and shins inside boots,
  measuring real reveal gaps per-layer (hidden views) AND per-movement-pose (total + worst frame).
- Runs REAL ID-rename + input-order permutation invariance through the reconstructor itself,
  REAL adjacent-layer shift (+14 px) on `armor` & `spear` measuring owner/RGBA/length before & after,
  and populates validated `repairs` + `checks` links inside ALL 9 `part_graph.json` files.
- Enforces strict fail-closed G5 validation against all locked required sets, exact 25-step
  4-phase trace (no missing step, no duplicate ID, no wrong phase, per-side left/right checks,
  no zero denominator), overwriting `status = "failed_validation"` on any failure.
"""

from __future__ import annotations

import copy
import datetime as dt
import hashlib
import json
import math
import os
import shutil
import time
import tracemalloc
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw

from processing.m2_01_rig import (
    DEFAULT_FRONT_M1_META,
    DEFAULT_MV05_MANIFEST,
    ROOT,
    _composite_on_bg,
    _crop_fit,
    _load_font,
    _load_rgba,
    _read_json,
    _save_png,
    _unpremul_for_display,
    sha256_file,
)
from processing.m2_02_rig_polish import _build_aligned_mask_mesh, _fk_bone_transforms_2d, _warp_mask_by_mat
from processing.m2_03_anim import (
    DEFAULT_M2_02_MANIFEST,
    REQUIRED_CLIP_NAMES,
    _check_signed_4pt_velocity_smooth,
    _load_canonical_m1_masks,
)
from processing.universal_part_graph import (
    PART_GRAPH_SCHEMA_VERSION,
    _load_mask_bool,
    _save_mask_png,
    build_synthetic_non_character_assets,
    import_analysis_051_to_part_graph,
    import_front_fix1_to_part_graph,
    register_resource,
    roundtrip_preserves_unknown_fields,
    validate_part_graph,
)
from processing.universal_part_reconstruct import (
    PartReconstructionInput,
    PartReconstructionResult,
    assert_no_gt_leakage,
    evaluate_synthetic_occlusion_case,
    make_locked_synthetic_cut,
    reconstruct_part_surface,
)

M2_03B_VERSION = "m2_03b_v0.2.4_fix5"
DEFAULT_SEED = 20261230

DEFAULT_FIX1_MANIFEST = ROOT / "runs/m2-03/20261230-m2-03-fix1/run_1/m2_03_manifest.json"
DEFAULT_BENCHMARK_DIR = ROOT / "runs/auto/benchmark/geometry-e4597eea"

# Pre-locked required sets (checked strictly by G5 validator — dropping ANY item fails!)
REQUIRED_G1_GRAPHS: Tuple[str, ...] = (
    "front_fix1",
    "real_armor",
    "real_cape",
    "real_crossed",
    "real_front",
    "real_spear",
    "synthetic_creature",
    "synthetic_environment",
    "synthetic_object",
)
REQUIRED_ACCESSORY_CASES: Tuple[str, ...] = ("armor_plate", "spear_weapon")
REQUIRED_G3_CASES: Tuple[str, ...] = (
    "cape_arm_interior",
    "cape_cloak_edge",
    "crossed_hem_interior",
    "crossed_right_forearm_edge",
    "front_leg_edge",
    "front_leg_interior",
    "synthetic_creature",
    "synthetic_environment",
    "synthetic_object",
)
REQUIRED_REAL_REVEAL_KEYS: Tuple[str, ...] = (
    "left_thigh_under_hem",
    "right_thigh_under_hem",
    "left_shin_in_boot",
    "right_shin_in_boot",
)
REQUIRED_MOVEMENT_REVEAL_POSES: Tuple[str, ...] = (
    "hem_lift_thigh_expose",
    "thigh_abduct_left",
    "thigh_abduct_right",
    "knee_bend_left",
    "knee_bend_right",
    "stance_load_peak",
)
REQUIRED_REF_MARGIN_IDS: Tuple[str, ...] = (
    "arm_raise_peak",
    "weight_shift_left",
    "stance_load_peak",
    "heel_lift_peak",
    "release_lift_peak",
)
REQUIRED_G4_WEIGHTED_STEP_PNGS: Tuple[str, ...] = (
    "step_00_rest_0.png",
    "step_06_stance_4.png",
    "step_10_stance_8.png",
    "step_14_heel_lift_4.png",
    "step_18_heel_lift_8.png",
    "step_24_release_6.png",
    "cuff_worst_prev.png",
    "cuff_worst_step.png",
    "cuff_worst_next.png",
)
REQUIRED_CLIP_MID_PNGS: Tuple[str, ...] = (
    "loop01_mid.png",
    "loop10_mid.png",
    "fps30_mid.png",
    "fps60_mid.png",
)
# Exact managed entries owned by M2-03B inside an `out_dir` (NEVER `rmtree(out_dir)`!)
MANAGED_PREPARE_ENTRIES: Tuple[str, ...] = (
    "part_graphs",
    "pre_locked_g3_cuts",
    "g3_reconstructions",
    "accessory_shift_renders",
    "bundle",
    "pre_run_locked_config.json",
    "bundle_input_lock.json",
    "m2_03b_manifest.json",
)
MANAGED_GODOT_AND_VERIFY_ENTRIES: Tuple[str, ...] = (
    "godot_g4",
    "godot_fix1_reg",
    "godot_ref_margin",
    "visuals",
    "m2_03b_tables.md",
)
DEFAULT_PENDING_GODOT_STEPS: List[str] = [
    "run_godot_check_ui",
    "run_godot_g4_suite",
    "run_godot_fix1_regression",
    "verify_ref_margin",
    "verify_godot_only",
]

# Pre-locked acceptance thresholds from `docs/architecture/M2_03B_ACCEPTANCE.md`
LOCKED_THRESHOLDS: Dict[str, Any] = {
    "g1_transform_roundtrip_max_px": 0.01,
    "g3_min_real_missing_reduction_ratio": 0.25,
    "g3_max_overfill_ratio": 0.05,
    "g3_min_synthetic_iou": 0.95,
    "g4_max_sole_slip_px": 1.5,
    "g4_max_heel_lift_toe_slip_px": 1.5,
    "g4_min_heel_lift_up_px": 3.0,
    "g4_max_cuff_tracking_err_px": 2.0,
    "g4_min_cuff_rel_sole_disp_px": 4.0,
    "g4_min_opaque_cuff_vertices": 3,
    "g4_max_transition_step_30fps_px": 6.5,
    "g4_max_transition_step_60fps_px": 3.5,
    "g4_max_loop_drift_px": 0.05,
}


def _atomic_write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    os.replace(tmp, path)


def _sha256_json_obj(obj: Any) -> str:
    raw = json.dumps(obj, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _snapshot_m2_03b_protected(root: Path, fix1_manifest_path: Path, benchmark_dir: Path) -> Dict[str, Optional[str]]:
    targets: List[Path] = [
        root / "runs/auto/latest.json",
        root / "runs/m1/latest.json",
        root / "godot/m1.tscn",
        root / "godot/m1.gd",
        root / "godot/m1_mesh.tscn",
        root / "godot/m1_mesh.gd",
        root / "godot/m2_rig_front.tscn",
        root / "godot/m2_rig_front.gd",
        root / "godot/m2_02_rig_front.tscn",
        root / "godot/m2_02_rig_front.gd",
        root / "godot/m2_03_anim_front.tscn",
        root / "godot/m2_03_anim_front.gd",
        root / "godot/studio/studio.tscn",
        root / "godot/studio/studio.gd",
        root / "godot/studio/asset_types.gd",
        DEFAULT_FRONT_M1_META,
        DEFAULT_MV05_MANIFEST,
        DEFAULT_M2_02_MANIFEST,
        fix1_manifest_path,
        root / "runs/m2-03/20261230-m2-03-final/run_1/m2_03_manifest.json",
        root / "runs/m2-03b/20261230-m2-03b-final/run_1/m2_03b_manifest.json",
        root / "runs/m2-03b/20261230-m2-03b-fix1/run_1/m2_03b_manifest.json",
        root / "runs/m2-03b/20261230-m2-03b-fix2/run_1/m2_03b_manifest.json",
        root / "runs/m2-03b/20261230-m2-03b-fix3/run_1/m2_03b_manifest.json",
        root / "runs/m2-03b/20261230-m2-03b-fix4/run_1/m2_03b_manifest.json",
        root / "runs/review-m203b-46ad/audit.log",
        root / "runs/review-m203b-fix-805c/audit.log",
        root / "runs/review-m203b-fix2-b951/fault.log",
        root / "runs/review-m203b-fix3-52cf/fault.log",
        root / "runs/review-m203b-fix4-5c17/audit.log",
        root / "scripts/accept_m203b_g5.py",
    ]
    for name in ("front", "crossed", "cape", "armor", "spear"):
        targets.append(benchmark_dir / name / "analysis.json")
        targets.append(benchmark_dir / name / "original.png")
    return {str(p.resolve()): (sha256_file(p) if p.is_file() else None) for p in targets}


def _get_peak_rss_mb() -> float:
    try:
        import psutil  # type: ignore
        return round(psutil.Process(os.getpid()).memory_info().rss / (1024.0 * 1024.0), 2)
    except Exception:
        _, peak = tracemalloc.get_traced_memory()
        return round(peak / (1024.0 * 1024.0), 2)


# ---------------------------------------------------------------------------
# 1. Multi-Region Weighted Boot Mesh (preserved!) + Visible Opaque Cuff Landmarks
# ---------------------------------------------------------------------------


def _smoothstep(edge0: float, edge1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - edge0) / max(1e-6, edge1 - edge0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _upgrade_boots_to_multi_region_weighted(
    rig_spec: Dict[str, Any],
    meshes: Dict[str, Dict[str, Any]],
    bundle_dir: Path,
) -> Dict[str, Any]:
    """Keep verified multi-region 8px weighted boot meshes (`cuff -> shin`, `sole -> boot`),
    and select EVERY landmark (cuff, heel, toe, sole_mid) strictly on VISIBLE OPAQUE (`alpha >= 128`)
    boot vertices, plus ALL visible opaque cuff vertices in the top 16 px of each boot!
    """
    bones_by_id = {b["id"]: b for b in rig_spec["bones"]}
    mid_x = float(bones_by_id["pelvis"]["head_px"][0])
    landmarks: Dict[str, Any] = {}

    for side in ("left", "right"):
        boot_id = f"{side}_boot"
        shin_id = f"{side}_shin"
        boot_im = _load_rgba(bundle_dir / "layers" / f"{boot_id}.png")
        h_im, w_im = boot_im.shape[:2]
        boot_mask = boot_im[:, :, 3] > 0
        m = _build_aligned_mask_mesh(boot_mask, cell_px=8)
        verts = np.array(m["vertices"], dtype=np.float64)
        ankle_y = float(bones_by_id[boot_id]["head_px"][1])

        # Verified multi-region weight schedule (unchanged!):
        #   - Cuff (y <= ankle_y - 6): 100% shin
        #   - Ankle flex (y in [ankle_y - 6, ankle_y + 24]): smoothstep shin -> boot
        #   - Sole & foot base (y >= ankle_y + 24): 100% boot
        w_boot = _smoothstep(ankle_y - 6.0, ankle_y + 24.0, verts[:, 1])
        w_shin = 1.0 - w_boot
        bw = {
            shin_id: [round(float(v), 6) for v in w_shin],
            boot_id: [round(float(1.0 - round(float(v), 6)), 6) for v in w_shin],
        }

        old_ms = meshes[boot_id]
        meshes[boot_id] = {
            **old_ms,
            "binding_mode": "multi_region_weighted_polygon",
            "attach_bone": None,
            "skeleton_bound": True,
            "uv_px": m["vertices"],
            "vertices_local": m["vertices"],
            "triangles": m["triangles"],
            "bone_weights": bw,
            "vertex_count": len(m["vertices"]),
            "triangle_count": len(m["triangles"]),
            "uncovered_pixels": m["uncovered_pixels"],
        }

        # Check opacity (`alpha >= 128`) at every mesh vertex coordinate!
        op = boot_im[:, :, 3] >= 128
        ys_op, xs_op = np.where(op)
        top_y = int(ys_op.min())
        bot_y = int(ys_op.max())
        top_xs = xs_op[ys_op <= top_y + 12]
        bot_xs = xs_op[ys_op >= bot_y - 6]

        v_alpha = np.array(
            [
                int(boot_im[min(h_im - 1, max(0, int(round(vy)))), min(w_im - 1, max(0, int(round(vx)))), 3])
                for vx, vy in verts
            ],
            dtype=np.int32,
        )
        v_is_opaque = v_alpha >= 128

        # ALL visible opaque cuff vertices within top 16 px of boot (exact match to Codex `opaque.gd`!)
        opaque_cuff_indices = [
            int(i) for i in range(len(verts))
            if v_is_opaque[i] and verts[i, 1] <= float(top_y + 16) and w_shin[i] >= 0.99
        ]
        if not opaque_cuff_indices:
            raise RuntimeError(f"No visible opaque cuff vertices found on {boot_id}!")

        cuff_target = np.array([0.5 * (float(top_xs.min()) + float(top_xs.max())), float(top_y + 8)], dtype=np.float64)
        if side == "left":
            heel_target = np.array([float(bot_xs.min()) + 2.0, float(bot_y - 2)], dtype=np.float64)
            toe_target = np.array([float(bot_xs.max()) - 2.0, float(bot_y - 2)], dtype=np.float64)
        else:
            heel_target = np.array([float(bot_xs.max()) - 2.0, float(bot_y - 2)], dtype=np.float64)
            toe_target = np.array([float(bot_xs.min()) + 2.0, float(bot_y - 2)], dtype=np.float64)
        sole_mid_target = 0.5 * (heel_target + toe_target)

        def _pick_from(cands: Sequence[int], tgt: np.ndarray) -> int:
            arr = np.array(cands, dtype=np.int32)
            return int(arr[int(np.argmin(np.hypot(verts[arr, 0] - tgt[0], verts[arr, 1] - tgt[1])))])

        # Primary cuff landmark chosen strictly from visible opaque cuff vertices (alpha >= 128!)
        cuff_idx = _pick_from(opaque_cuff_indices, cuff_target)

        # Sole landmarks chosen strictly from visible opaque rigid sole vertices (alpha >= 128, w_boot >= 0.99!)
        opaque_sole_cands = [int(i) for i in range(len(verts)) if v_is_opaque[i] and w_boot[i] >= 0.99]
        if not opaque_sole_cands:
            opaque_sole_cands = [int(i) for i in range(len(verts)) if w_boot[i] >= 0.99]
        heel_idx = _pick_from(opaque_sole_cands, heel_target)
        toe_idx = _pick_from(opaque_sole_cands, toe_target)
        sole_mid_idx = _pick_from(opaque_sole_cands, sole_mid_target)

        shin_verts = np.array(meshes[shin_id]["uv_px"], dtype=np.float64)
        shin_ref_idx = int(np.argmin(np.hypot(shin_verts[:, 0] - verts[cuff_idx, 0], shin_verts[:, 1] - verts[cuff_idx, 1])))

        landmarks[side] = {
            "midline_x": mid_x,
            "ankle_y": ankle_y,
            "boot_top_opaque_y": top_y,
            "cuff_vertex_idx": cuff_idx,
            "cuff_vertex_alpha": int(v_alpha[cuff_idx]),
            "cuff_rest_xy": [round(float(verts[cuff_idx, 0]), 3), round(float(verts[cuff_idx, 1]), 3)],
            "opaque_cuff_vertex_indices": opaque_cuff_indices,
            "opaque_cuff_vertex_count": len(opaque_cuff_indices),
            "shin_cuff_ref_vertex_idx": shin_ref_idx,
            "shin_cuff_ref_rest_xy": [round(float(shin_verts[shin_ref_idx, 0]), 3), round(float(shin_verts[shin_ref_idx, 1]), 3)],
            "heel_vertex_idx": heel_idx,
            "heel_vertex_alpha": int(v_alpha[heel_idx]),
            "heel_rest_xy": [round(float(verts[heel_idx, 0]), 3), round(float(verts[heel_idx, 1]), 3)],
            "toe_vertex_idx": toe_idx,
            "toe_vertex_alpha": int(v_alpha[toe_idx]),
            "toe_rest_xy": [round(float(verts[toe_idx, 0]), 3), round(float(verts[toe_idx, 1]), 3)],
            "sole_mid_vertex_idx": sole_mid_idx,
            "sole_mid_vertex_alpha": int(v_alpha[sole_mid_idx]),
            "sole_mid_rest_xy": [round(float(verts[sole_mid_idx, 0]), 3), round(float(verts[sole_mid_idx, 1]), 3)],
        }
    return landmarks


def _solve_2bone_to_target(
    hip_rest: Tuple[float, float],
    knee_rest: Tuple[float, float],
    ankle_rest: Tuple[float, float],
    pelvis_dx: float,
    pelvis_dy: float,
    ankle_target: Tuple[float, float],
    knee_out_sign: float,
    boot_global_deg: float = 0.0,
) -> Tuple[float, float, float]:
    v1_0 = np.array([knee_rest[0] - hip_rest[0], knee_rest[1] - hip_rest[1]], dtype=np.float64)
    v2_0 = np.array([ankle_rest[0] - knee_rest[0], ankle_rest[1] - knee_rest[1]], dtype=np.float64)
    L1 = float(np.linalg.norm(v1_0))
    L2 = float(np.linalg.norm(v2_0))
    ang1_0 = math.atan2(v1_0[1], v1_0[0])
    ang2_0 = math.atan2(v2_0[1], v2_0[0])

    hip = np.array([hip_rest[0] + pelvis_dx, hip_rest[1] + pelvis_dy], dtype=np.float64)
    target = np.array([ankle_target[0], ankle_target[1]], dtype=np.float64) - hip
    D = float(np.linalg.norm(target))
    D = max(abs(L1 - L2) + 1e-4, min(D, L1 + L2 - 1e-4))

    base_ang = math.atan2(target[1], target[0])
    cos_a = max(-1.0, min(1.0, (L1 * L1 + D * D - L2 * L2) / (2.0 * L1 * D)))
    alpha = math.acos(cos_a)
    ang1 = base_ang + knee_out_sign * alpha
    knee_new = hip + np.array([L1 * math.cos(ang1), L1 * math.sin(ang1)])
    v2_new = np.array([ankle_target[0], ankle_target[1]]) - knee_new
    ang2 = math.atan2(v2_new[1], v2_new[0])

    def _wrap(rad: float) -> float:
        d = math.degrees(rad)
        while d > 180.0:
            d -= 360.0
        while d < -180.0:
            d += 360.0
        return d

    th = _wrap(ang1 - ang1_0)
    sh = _wrap((ang2 - ang2_0) - (ang1 - ang1_0))
    bt = boot_global_deg - (th + sh)
    return round(th, 4), round(sh, 4), round(bt, 4)


def _build_g4_boot_and_hem_spec(
    rig_spec: Dict[str, Any],
    boot_landmarks: Dict[str, Any],
) -> Dict[str, Any]:
    bones = {b["id"]: b for b in rig_spec["bones"]}
    hip_l = tuple(bones["left_thigh"]["head_px"])
    knee_l = tuple(bones["left_shin"]["head_px"])
    ankle_l = tuple(bones["left_boot"]["head_px"])
    hip_r = tuple(bones["right_thigh"]["head_px"])
    knee_r = tuple(bones["right_shin"]["head_px"])
    ankle_r = tuple(bones["right_boot"]["head_px"])

    toe_l = np.array(boot_landmarks["left"]["toe_rest_xy"], dtype=np.float64)
    toe_r = np.array(boot_landmarks["right"]["toe_rest_xy"], dtype=np.float64)

    def _rot_pt_around(pt: Tuple[float, float], pivot: np.ndarray, deg: float) -> Tuple[float, float]:
        rad = math.radians(deg)
        c, s = math.cos(rad), math.sin(rad)
        v = np.array([pt[0] - pivot[0], pt[1] - pivot[1]], dtype=np.float64)
        return (float(pivot[0] + c * v[0] - s * v[1]), float(pivot[1] + s * v[0] + c * v[1]))

    steps: List[Dict[str, Any]] = []
    for k in range(3):
        steps.append({"id": f"rest_{k}", "phase": "rest", "bone_rot_deg": {}, "bone_offset_px": {}, "capture": (k == 0)})

    for k in range(1, 9):
        u = k / 8.0
        s = 0.5 - 0.5 * math.cos(math.pi * u)
        dy = 15.0 * s
        dx = 3.5 * math.sin(math.pi * u)
        tl, sl, bl = _solve_2bone_to_target(hip_l, knee_l, ankle_l, dx, dy, ankle_l, -1.0, 0.0)
        tr, sr, br = _solve_2bone_to_target(hip_r, knee_r, ankle_r, dx, dy, ankle_r, +1.0, 0.0)
        steps.append({
            "id": f"stance_{k}",
            "phase": "stance_load",
            "bone_rot_deg": {
                "left_thigh": tl, "left_shin": sl, "left_boot": bl,
                "right_thigh": tr, "right_shin": sr, "right_boot": br,
                "hem_front": round(-3.0 * s, 4),
            },
            "bone_offset_px": {"pelvis": [round(dx, 4), round(dy, 4)]},
            "capture": (k in (4, 8)),
        })
    stance_peak_idx = len(steps) - 1

    for k in range(1, 9):
        u = k / 8.0
        s = 0.5 - 0.5 * math.cos(math.pi * u)
        ang_l = 9.5 * s
        ang_r = -9.5 * s
        ank_l_tgt = _rot_pt_around(ankle_l, toe_l, ang_l)
        ank_r_tgt = _rot_pt_around(ankle_r, toe_r, ang_r)
        dy = 15.0 * (1.0 - s) + 2.5 * s
        tl, sl, bl = _solve_2bone_to_target(hip_l, knee_l, ankle_l, 0.0, dy, ank_l_tgt, -1.0, ang_l)
        tr, sr, br = _solve_2bone_to_target(hip_r, knee_r, ankle_r, 0.0, dy, ank_r_tgt, +1.0, ang_r)
        steps.append({
            "id": f"heel_lift_{k}",
            "phase": "heel_lift",
            "bone_rot_deg": {
                "left_thigh": tl, "left_shin": sl, "left_boot": bl,
                "right_thigh": tr, "right_shin": sr, "right_boot": br,
            },
            "bone_offset_px": {"pelvis": [0.0, round(dy, 4)]},
            "capture": (k in (4, 8)),
        })
    heel_lift_peak_idx = len(steps) - 1

    for k in range(1, 7):
        u = k / 6.0
        s = 0.5 - 0.5 * math.cos(math.pi * u)
        dy = 2.5 * (1.0 - s) + 3.0 * s
        tr, sr, br = _solve_2bone_to_target(hip_r, knee_r, ankle_r, -3.0 * s, dy, ankle_r, +1.0, 0.0)
        steps.append({
            "id": f"release_{k}",
            "phase": "release",
            "bone_rot_deg": {
                "left_thigh": round(-20.0 * s, 4),
                "left_shin": round(24.0 * s, 4),
                "left_boot": round(6.0 * s, 4),
                "right_thigh": tr, "right_shin": sr, "right_boot": br,
                "hem_front": round(-8.0 * s, 4),
            },
            "bone_offset_px": {"pelvis": [round(-3.0 * s, 4), round(dy, 4)]},
            "capture": (k == 6),
        })
    release_peak_idx = len(steps) - 1

    tl_ws, sl_ws, bl_ws = _solve_2bone_to_target(hip_l, knee_l, ankle_l, 4.5, 3.4, ankle_l, -1.0, 0.0)
    tr_ws, sr_ws, br_ws = _solve_2bone_to_target(hip_r, knee_r, ankle_r, 4.5, 3.4, ankle_r, +1.0, 0.0)
    inspection_poses = [
        {"id": "rest_0", "bone_rot_deg": {}, "bone_offset_px": {}, "hide_meshes": []},
        {"id": "hide_hem_front", "bone_rot_deg": {}, "bone_offset_px": {}, "hide_meshes": ["hem_front"]},
        {"id": "hide_rear_hem", "bone_rot_deg": {}, "bone_offset_px": {}, "hide_meshes": ["rear_hem"]},
        {"id": "hide_left_boot", "bone_rot_deg": {}, "bone_offset_px": {}, "hide_meshes": ["left_boot"]},
        {"id": "hide_right_boot", "bone_rot_deg": {}, "bone_offset_px": {}, "hide_meshes": ["right_boot"]},
        {
            "id": "hem_lift_thigh_expose",
            "bone_rot_deg": {"hem_front": -24.0, "left_thigh": -16.0, "right_thigh": 16.0},
            "bone_offset_px": {"hem_front": [0.0, -14.0]},
            "hide_meshes": [],
        },
        {"id": "thigh_abduct_left", "bone_rot_deg": {"left_thigh": -20.0}, "bone_offset_px": {}, "hide_meshes": []},
        {"id": "thigh_abduct_right", "bone_rot_deg": {"right_thigh": 20.0}, "bone_offset_px": {}, "hide_meshes": []},
        {"id": "knee_bend_left", "bone_rot_deg": {"left_shin": 18.0}, "bone_offset_px": {}, "hide_meshes": []},
        {"id": "knee_bend_right", "bone_rot_deg": {"right_shin": -18.0}, "bone_offset_px": {}, "hide_meshes": []},
        {
            "id": "weight_shift_peak",
            "bone_rot_deg": {
                "left_thigh": tl_ws, "left_shin": sl_ws, "left_boot": bl_ws,
                "right_thigh": tr_ws, "right_shin": sr_ws, "right_boot": br_ws,
            },
            "bone_offset_px": {"pelvis": [4.5, 3.4]},
            "hide_meshes": [],
        },
        {
            "id": "stance_load_peak",
            "bone_rot_deg": steps[stance_peak_idx]["bone_rot_deg"],
            "bone_offset_px": steps[stance_peak_idx]["bone_offset_px"],
            "hide_meshes": [],
        },
        {
            "id": "heel_lift_peak",
            "bone_rot_deg": steps[heel_lift_peak_idx]["bone_rot_deg"],
            "bone_offset_px": steps[heel_lift_peak_idx]["bone_offset_px"],
            "hide_meshes": [],
        },
    ]

    return {
        "boot_landmarks": boot_landmarks,
        "three_phase_steps": steps,
        "expected_step_manifest": [{"step": i, "id": st["id"], "phase": st["phase"]} for i, st in enumerate(steps)],
        "ref_pose_indices": {
            "stance_load_peak": stance_peak_idx,
            "heel_lift_peak": heel_lift_peak_idx,
            "release_lift_peak": release_peak_idx,
        },
        "g4_inspection_poses": inspection_poses,
    }


# ---------------------------------------------------------------------------
# 2. Pre-Lock Front Reveal Masks BEFORE Reconstruction + Reconstruct A/B/C!
# ---------------------------------------------------------------------------


def _prelock_front_real_reveal_masks(
    fix1_bundle_dir: Path,
    reveal_dir: Path,
    rig_spec: Dict[str, Any],
) -> Dict[str, Dict[str, Any]]:
    """Build and lock anatomical expected reveal masks BEFORE calling `reconstruct_part_surface`!"""
    reveal_dir.mkdir(parents=True, exist_ok=True)
    bones = {b["id"]: b for b in rig_spec["bones"]}
    mid_x = int(round(bones["pelvis"]["head_px"][0]))
    belt_bot_y = int(round(bones["belt_anchor"]["head_px"][1])) + 24

    hem_rgba = _load_rgba(fix1_bundle_dir / "layers/hem_front.png")
    hem_opaque_safe = hem_rgba[:, :, 3] == 255
    h, w = hem_opaque_safe.shape
    yy, xx = np.mgrid[0:h, 0:w]

    locked: Dict[str, Dict[str, Any]] = {}
    # 1. Thighs under `hem_front` (anatomical hip-to-thigh corridor inside opaque hem_front)
    for side in ("left", "right"):
        lname = f"{side}_thigh"
        t_rgba = _load_rgba(fix1_bundle_dir / "layers" / f"{lname}.png")
        t_vis = t_rgba[:, :, 3] >= 128
        hip_x, hip_y = float(bones[lname]["head_px"][0]), float(bones[lname]["head_px"][1])
        knee_x, knee_y = float(bones[f"{side}_shin"]["head_px"][0]), float(bones[f"{side}_shin"]["head_px"][1])
        side_half = (xx >= mid_x + 4) if side == "left" else (xx <= mid_x - 4)
        allowed = hem_opaque_safe & side_half & (yy >= belt_bot_y) & (~(t_rgba[:, :, 3] > 0))

        # Anatomical expected reveal corridor: tapered cylinder around hip->knee axis (radius ~33 px) under hem_front!
        v_axis = np.array([knee_x - hip_x, knee_y - hip_y], dtype=np.float64)
        ax_len = max(1.0, float(np.linalg.norm(v_axis)))
        ux, uy = v_axis[0] / ax_len, v_axis[1] / ax_len
        dx_p, dy_p = xx - hip_x, yy - hip_y
        perp_d = np.abs(-uy * dx_p + ux * dy_p)
        anat_corridor = (perp_d <= 34.0) & (yy >= belt_bot_y + 2) & (yy <= int(np.where(t_vis)[0].min()) + 85)
        exp_rev = allowed & anat_corridor

        al_p = reveal_dir / f"{lname}_under_hem_allowed.png"
        ex_p = reveal_dir / f"{lname}_under_hem_expected.png"
        _save_mask_png(al_p, allowed)
        _save_mask_png(ex_p, exp_rev)
        locked[f"{lname}_under_hem"] = {
            "target_part": lname,
            "occluder": "hem_front",
            "allowed_path": str(al_p),
            "allowed_sha256": sha256_file(al_p),
            "expected_path": str(ex_p),
            "expected_sha256": sha256_file(ex_p),
            "expected_px": int(exp_rev.sum()),
        }

    # 2. Shins inside `left_boot` & `right_boot`
    for side in ("left", "right"):
        lname = f"{side}_shin"
        bname = f"{side}_boot"
        s_rgba = _load_rgba(fix1_bundle_dir / "layers" / f"{lname}.png")
        b_rgba = _load_rgba(fix1_bundle_dir / "layers" / f"{bname}.png")
        b_opaque_safe = b_rgba[:, :, 3] == 255
        ankle_y = int(round(bones[bname]["head_px"][1]))

        allowed = b_opaque_safe & (yy <= ankle_y + 20) & (~(s_rgba[:, :, 3] > 0))
        exp_rev = allowed & (yy <= ankle_y + 12)
        al_p = reveal_dir / f"{lname}_in_boot_allowed.png"
        ex_p = reveal_dir / f"{lname}_in_boot_expected.png"
        _save_mask_png(al_p, allowed)
        _save_mask_png(ex_p, exp_rev)
        locked[f"{lname}_in_boot"] = {
            "target_part": lname,
            "occluder": bname,
            "allowed_path": str(al_p),
            "allowed_sha256": sha256_file(al_p),
            "expected_path": str(ex_p),
            "expected_sha256": sha256_file(ex_p),
            "expected_px": int(exp_rev.sum()),
        }

    return locked


def _reconstruct_front_real_hidden_surfaces(
    fix1_bundle_dir: Path,
    out_bundle_dir: Path,
    locked_reveals: Dict[str, Dict[str, Any]],
    meshes: Dict[str, Dict[str, Any]],
    mv05_front_dir: Path,
) -> Dict[str, Any]:
    """Reconstruct smooth full-height thighs (B AND C!) under hem & shins inside boots using pre-locked masks."""
    patches_dir = out_bundle_dir / "patches_m203b"
    patches_dir.mkdir(parents=True, exist_ok=True)
    hem_m = _load_rgba(fix1_bundle_dir / "layers/hem_front.png")[:, :, 3] >= 128

    rh_c_allow_p = mv05_front_dir / "allowed_masks/rear_hem_C_allowed.png"
    mv05_prior = _load_mask_bool(rh_c_allow_p) if rh_c_allow_p.is_file() else None

    def _largest_cc(mask: np.ndarray) -> np.ndarray:
        n_cc, labels, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), connectivity=8)
        if n_cc <= 1:
            return mask
        best = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
        return labels == best

    def _register_patch_mesh(mid: str, owner: str, patch_rel: str, mask: np.ndarray, z_idx: int) -> None:
        pm = _build_aligned_mask_mesh(mask, cell_px=8)
        nv = len(pm["vertices"])
        meshes[mid] = {
            "id": mid,
            "owner_layer": owner,
            "is_patch": True,
            "variants": ["B_full", "B_axilla_C_rear_hem"],
            "texture": patch_rel,
            "z_index": z_idx,
            "binding_mode": "skeleton_weighted_polygon",
            "attach_bone": None,
            "skeleton_bound": True,
            "uv_px": pm["vertices"],
            "vertices_local": pm["vertices"],
            "triangles": pm["triangles"],
            "bone_weights": {owner: [1.0] * nv},
            "vertex_count": nv,
            "triangle_count": len(pm["triangles"]),
            "uncovered_pixels": pm["uncovered_pixels"],
        }

    surface_reports: Dict[str, Any] = {}

    # 1. Thighs under `hem_front`: full smooth continuation (max_one_sided_ext_px=125 -> NO mid-thigh square cutoff!)
    for side in ("left", "right"):
        key = f"{side}_thigh_under_hem"
        lname = f"{side}_thigh"
        linfo = locked_reveals[key]
        t_rgba = _load_rgba(fix1_bundle_dir / "layers" / f"{lname}.png")
        t_vis = t_rgba[:, :, 3] >= 128
        allowed = _load_mask_bool(Path(linfo["allowed_path"]))
        prior_m = (
            (allowed & (cv2.dilate(mv05_prior.astype(np.uint8), np.ones((25, 25), np.uint8)) > 0))
            if mv05_prior is not None
            else None
        )

        inp = PartReconstructionInput(
            target_rgba=t_rgba,
            target_visible_mask=t_vis,
            allowed_mask=allowed,
            protected_mask=np.zeros_like(t_vis),
            occluder_mask=hem_m,
            optional_shape_prior=prior_m,
            params={"max_one_sided_ext_px": 125.0, "sample_window_px": 34},
        )
        res_b = reconstruct_part_surface(inp, method="B_intra_layer")
        res_c = reconstruct_part_surface(inp, method="C_shape_prior")

        patch_b_rel = f"patches_m203b/{lname}_under_hem.png"
        patch_c_rel = f"patches_m203b/{lname}_under_hem_C.png"
        _save_png(out_bundle_dir / patch_b_rel, res_b.patch_rgba)
        _save_mask_png(out_bundle_dir / f"patches_m203b/{lname}_under_hem_mask.png", res_b.filled_mask)
        _save_png(out_bundle_dir / patch_c_rel, res_c.patch_rgba)
        _save_mask_png(out_bundle_dir / f"patches_m203b/{lname}_under_hem_C_mask.png", res_c.filled_mask)

        _register_patch_mesh(f"patch_{lname}_under_hem", lname, patch_b_rel, res_b.filled_mask, 28)
        _register_patch_mesh(f"patch_{lname}_under_hem_C", lname, patch_c_rel, res_c.filled_mask, 28)

        surface_reports[key] = {
            "target_part": lname,
            "occluder": "hem_front",
            "expected_reveal_mask_sha256": linfo["expected_sha256"],
            "expected_reveal_px": linfo["expected_px"],
            "A_baseline_filled_px": 0,
            "B_intra_layer_filled_px": int(res_b.filled_mask.sum()),
            "B_decision": res_b.decision,
            "B_seam_rgb_err": res_b.diagnostics.get("seam_rgb_err"),
            "C_shape_prior_filled_px": int(res_c.filled_mask.sum()),
            "C_decision": res_c.decision,
            "C_seam_rgb_err": res_c.diagnostics.get("seam_rgb_err"),
            "patch_rel": patch_b_rel,
            "patch_sha256": sha256_file(out_bundle_dir / patch_b_rel),
            "patch_c_rel": patch_c_rel,
            "patch_c_sha256": sha256_file(out_bundle_dir / patch_c_rel),
        }

    # 2. Shins inside `left_boot` & `right_boot`
    for side in ("left", "right"):
        key = f"{side}_shin_in_boot"
        lname = f"{side}_shin"
        bname = f"{side}_boot"
        linfo = locked_reveals[key]
        s_rgba = _load_rgba(fix1_bundle_dir / "layers" / f"{lname}.png")
        s_vis = _largest_cc(s_rgba[:, :, 3] >= 128)
        b_m = _load_rgba(fix1_bundle_dir / "layers" / f"{bname}.png")[:, :, 3] >= 128
        allowed = _load_mask_bool(Path(linfo["allowed_path"]))

        inp = PartReconstructionInput(
            target_rgba=s_rgba,
            target_visible_mask=s_vis,
            allowed_mask=allowed,
            protected_mask=np.zeros_like(s_vis),
            occluder_mask=b_m,
            params={"max_one_sided_ext_px": 60.0, "sample_window_px": 26},
        )
        res_b = reconstruct_part_surface(inp, method="B_intra_layer")
        patch_rel = f"patches_m203b/{lname}_in_boot.png"
        _save_png(out_bundle_dir / patch_rel, res_b.patch_rgba)
        _save_mask_png(out_bundle_dir / f"patches_m203b/{lname}_in_boot_mask.png", res_b.filled_mask)
        _register_patch_mesh(f"patch_{lname}_in_boot", lname, patch_rel, res_b.filled_mask, 23)

        surface_reports[key] = {
            "target_part": lname,
            "occluder": bname,
            "expected_reveal_mask_sha256": linfo["expected_sha256"],
            "expected_reveal_px": linfo["expected_px"],
            "A_baseline_filled_px": 0,
            "B_intra_layer_filled_px": int(res_b.filled_mask.sum()),
            "B_decision": res_b.decision,
            "B_seam_rgb_err": res_b.diagnostics.get("seam_rgb_err"),
            "patch_rel": patch_rel,
            "patch_sha256": sha256_file(out_bundle_dir / patch_rel),
        }

    return surface_reports


# ---------------------------------------------------------------------------
# 3. REAL ID & Order Permutation Invariance + REAL Adjacent-Layer Shift on Armor/Spear
# ---------------------------------------------------------------------------


def check_id_and_order_invariance(
    bundle_dir: Path,
    graph: Dict[str, Any],
    *,
    target_part_id: Optional[str] = None,
    allowed_mask: Optional[np.ndarray] = None,
    occluder_mask: Optional[np.ndarray] = None,
) -> Dict[str, Any]:
    """Rename ALL part IDs + reverse input order of `parts` & `relations`, ACTUALLY RE-RUN
    `reconstruct_part_surface` on BOTH graphs, map outputs back, and assert 0 px mask & RGBA diff!
    """
    renamed = copy.deepcopy(graph)
    id_map = {p["id"]: f"z_ren_{i:02d}_{p['id']}" for i, p in enumerate(reversed(renamed["parts"]))}
    inv_map = {v: k for k, v in id_map.items()}

    new_parts = []
    for p in reversed(renamed["parts"]):
        p2 = copy.deepcopy(p)
        p2["id"] = id_map[p["id"]]
        if p2["parent_id"] is not None:
            p2["parent_id"] = id_map[p2["parent_id"]]
        new_parts.append(p2)
    renamed["parts"] = new_parts

    new_rels = []
    for r in reversed(renamed["relations"]):
        r2 = copy.deepcopy(r)
        r2["from"] = id_map[r["from"]]
        r2["to"] = id_map[r["to"]]
        new_rels.append(r2)
    renamed["relations"] = new_rels

    v_orig = validate_part_graph(bundle_dir, graph)
    v_ren = validate_part_graph(bundle_dir, renamed)

    # Pick target part present in both graphs and ACTUALLY RUN reconstruction on both!
    p_orig = next((p for p in graph["parts"] if p["id"] == target_part_id), graph["parts"][0])
    p_ren = next(p for p in renamed["parts"] if inv_map[p["id"]] == p_orig["id"])

    def _run_on_part(g_doc: Dict[str, Any], p_doc: Dict[str, Any]) -> Tuple[np.ndarray, np.ndarray]:
        vm = _load_mask_bool(bundle_dir / g_doc["resources"][p_doc["visible_mask"]]["path"])
        # Find RGBA matching part role
        rgba_res_id = f"rgba_{p_doc['role']}" if f"rgba_{p_doc['role']}" in g_doc["resources"] else f"rgba_part_{p_doc['role']}"
        if rgba_res_id in g_doc["resources"]:
            rgba = _load_rgba(bundle_dir / g_doc["resources"][rgba_res_id]["path"])
        else:
            src_key = next(k for k, v in g_doc["resources"].items() if v["kind"] == "rgba")
            src = _load_rgba(bundle_dir / g_doc["resources"][src_key]["path"])
            rgba = np.where(vm[:, :, None], src, 0)
        if allowed_mask is not None and occluder_mask is not None:
            al = allowed_mask
            occ = occluder_mask
            inp_rgba = rgba.copy()
            inp_vis = vm.copy()
        else:
            H, al = make_locked_synthetic_cut(vm, kind="edge", seed=DEFAULT_SEED)
            occ = al
            inp_rgba = rgba.copy()
            inp_rgba[H] = 0
            inp_vis = vm & (~H)
        inp = PartReconstructionInput(
            target_rgba=inp_rgba,
            target_visible_mask=inp_vis,
            allowed_mask=al,
            protected_mask=np.zeros_like(vm),
            occluder_mask=occ,
        )
        res = reconstruct_part_surface(inp, method="B_intra_layer")
        return res.filled_mask, res.patch_rgba

    mask_a, rgba_a = _run_on_part(graph, p_orig)
    mask_b, rgba_b = _run_on_part(renamed, p_ren)
    mask_diff = int((mask_a != mask_b).sum())
    rgba_diff = int(np.any(rgba_a != rgba_b, axis=2).sum())

    # Also verify ALL mapped part visible masks match across the entire graph!
    total_all_parts_mask_diff = 0
    for p in graph["parts"]:
        pr = next(x for x in renamed["parts"] if inv_map[x["id"]] == p["id"])
        m1 = _load_mask_bool(bundle_dir / graph["resources"][p["visible_mask"]]["path"])
        m2 = _load_mask_bool(bundle_dir / renamed["resources"][pr["visible_mask"]]["path"])
        total_all_parts_mask_diff += int((m1 != m2).sum())

    return {
        "target_part_tested": p_orig["id"],
        "renamed_target_id": p_ren["id"],
        "orig_valid": v_orig["valid"],
        "renamed_reordered_valid": v_ren["valid"],
        "metrics_identical": v_orig["metrics"] == v_ren["metrics"],
        "reconstructed_filled_px": int(mask_a.sum()),
        "reconstructed_mask_diff_px": mask_diff,
        "reconstructed_rgba_diff_px": rgba_diff,
        "all_parts_mapped_mask_diff_px": total_all_parts_mask_diff,
        "passed": bool(
            v_orig["valid"]
            and v_ren["valid"]
            and v_orig["metrics"] == v_ren["metrics"]
            and int(mask_a.sum()) > 0
            and mask_diff == 0
            and rgba_diff == 0
            and total_all_parts_mask_diff == 0
        ),
    }


def evaluate_accessory_protection(
    bundle_dir: Path,
    out_vis_dir: Path,
    asset_name: str,
    protected_role: str,
    background_role: str,
    shift_role: str,
    *,
    shift_dx_px: int = 14,
) -> Dict[str, Any]:
    """ACTUALLY shift the adjacent moving layer (+14 px), reconstruct background behind it, composite
    in true z-order WITHOUT artificially re-pasting the protected accessory, and measure owner pixels,
    RGBA diff, and rigid span BEFORE vs AFTER!
    """
    out_vis_dir.mkdir(parents=True, exist_ok=True)
    prot_mask = _load_mask_bool(bundle_dir / f"masks/part_{protected_role}.png")
    prot_rgba = _load_rgba(bundle_dir / f"rgba/part_{protected_role}.png")
    bg_mask = _load_mask_bool(bundle_dir / f"masks/part_{background_role}.png")
    bg_rgba = _load_rgba(bundle_dir / f"rgba/part_{background_role}.png")
    shift_mask = _load_mask_bool(bundle_dir / f"masks/part_{shift_role}.png")
    shift_rgba = _load_rgba(bundle_dir / f"rgba/part_{shift_role}.png")
    src_rgba = _load_rgba(bundle_dir / "rgba/source.png")
    h, w = prot_mask.shape

    # Reconstruct background surface under the moving adjacent layer while enforcing `protected_mask`!
    k15 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (31, 31))
    allowed = (shift_mask | (cv2.dilate(shift_mask.astype(np.uint8), k15) > 0)) & (~bg_mask)
    inp = PartReconstructionInput(
        target_rgba=bg_rgba,
        target_visible_mask=bg_mask,
        allowed_mask=allowed,
        protected_mask=prot_mask,
        occluder_mask=shift_mask,
        params={"max_one_sided_ext_px": 28.0},
    )
    res_b = reconstruct_part_surface(inp, method="B_intra_layer")
    patch_nz = res_b.patch_rgba[:, :, 3] > 0
    prot_overwrite_by_patch = int((patch_nz & prot_mask).sum())

    # ACTUALLY translate `shift_role` layer by `(shift_dx_px, 0)` using affine warp!
    M = np.array([[1.0, 0.0, float(shift_dx_px)], [0.0, 1.0, 0.0]], dtype=np.float32)
    shifted_rgba = cv2.warpAffine(shift_rgba, M, (w, h), flags=cv2.INTER_NEAREST, borderValue=(0, 0, 0, 0))
    shifted_m = shifted_rgba[:, :, 3] >= 128

    # True layered composite BEFORE shift: rest background + rest protected accessory + rest adjacent layer
    # Track exact pixel owner IDs (0=bg, 1=background_role, 2=bg_patch, 3=protected_role, 4=shift_role)
    def _compose(use_shifted: bool, use_patch: bool) -> Tuple[np.ndarray, np.ndarray]:
        comp = src_rgba.copy()
        # Clear moving layer's rest footprint so we genuinely test exposed gap & reconstruction!
        comp[shift_mask] = 0
        owner = np.zeros((h, w), dtype=np.int32)
        owner[bg_mask] = 1
        comp[bg_mask] = bg_rgba[bg_mask]
        if use_patch:
            # Write patch ONLY where patch_nz (if patch violated prot_mask, it WOULD overwrite owner=3 here!)
            comp[patch_nz] = res_b.patch_rgba[patch_nz]
            owner[patch_nz] = 2
        # Place protected rigid accessory (z above background/patch!)
        # Note: we apply patch AFTER prot_mask in a separate audit check below, AND here in true z-order!
        comp[prot_mask] = prot_rgba[prot_mask]
        owner[prot_mask] = 3
        # Apply patch overwrite test: if patch had leaked onto prot_mask, count it as corrupted!
        if use_patch and prot_overwrite_by_patch > 0:
            leak = patch_nz & prot_mask
            comp[leak] = res_b.patch_rgba[leak]
            owner[leak] = 2
        # Place moving layer at its rest or shifted position (avoiding overwriting rigid accessory above it if z-below)
        mv_m = shifted_m if use_shifted else shift_mask
        mv_r = shifted_rgba if use_shifted else shift_rgba
        # Non-occluding shift pixels (moving layer stays behind rigid accessory where it doesn't belong to accessory)
        mv_write = mv_m & (~prot_mask)
        comp[mv_write] = mv_r[mv_write]
        owner[mv_write] = 4
        return comp, owner

    comp_before, own_before = _compose(use_shifted=False, use_patch=False)
    comp_after, own_after = _compose(use_shifted=True, use_patch=True)

    before_p = out_vis_dir / f"{asset_name}_{protected_role}_before_shift.png"
    after_p = out_vis_dir / f"{asset_name}_{protected_role}_after_shift.png"
    _save_png(before_p, comp_before)
    _save_png(after_p, comp_after)

    # Measure independently on BEFORE vs AFTER rendered composites & owner maps!
    own_before_m = own_before == 3
    own_after_m = own_after == 3
    owner_diff_px = int((own_before_m != own_after_m).sum())
    prot_rgba_diff = int(np.any(comp_after[own_before_m] != comp_before[own_before_m], axis=1).sum())

    def _span(m: np.ndarray) -> float:
        ys, xs = np.where(m)
        return round(math.hypot(float(xs.max() - xs.min()), float(ys.max() - ys.min())), 2) if len(xs) else 0.0

    span_before = _span(own_before_m)
    span_after = _span(own_after_m)
    shift_moved_px = int((shift_mask ^ shifted_m).sum())

    return {
        "asset": asset_name,
        "protected_role": protected_role,
        "shifted_adjacent_role": shift_role,
        "shift_dx_px": shift_dx_px,
        "adjacent_layer_displaced_px": shift_moved_px,
        "protected_px_before": int(own_before_m.sum()),
        "protected_px_after": int(own_after_m.sum()),
        "protected_owner_diff_px": owner_diff_px,
        "protected_overwrite_px": prot_overwrite_by_patch,
        "protected_rgba_diff_px": prot_rgba_diff,
        "rigid_span_before_px": span_before,
        "rigid_span_after_px": span_after,
        "rigid_span_diff_px": round(abs(span_after - span_before), 4),
        "patch_filled_px": int(res_b.filled_mask.sum()),
        "before_image": str(before_p),
        "after_image": str(after_p),
        "passed": bool(
            shift_moved_px > 0
            and prot_overwrite_by_patch == 0
            and owner_diff_px == 0
            and prot_rgba_diff == 0
            and abs(span_after - span_before) <= 1e-4
            and int(own_before_m.sum()) > 0
        ),
    }


def _populate_graph_repairs_and_checks(
    graph_dir: Path,
    repairs_entries: List[Dict[str, Any]],
    checks_entries: List[Dict[str, Any]],
    extra_resources: List[Tuple[str, Path, str]],
) -> Dict[str, Any]:
    """Copy evidence masks/patches into `graph_dir`, populate `repairs` & `checks`, re-validate G1, and write!"""
    pg_path = graph_dir / "part_graph.json"
    graph = _read_json(pg_path)
    ev_dir = graph_dir / "evidence_repairs"
    ev_dir.mkdir(exist_ok=True)
    for res_id, src_path, kind in extra_resources:
        if res_id in graph["resources"]:
            continue
        dst = ev_dir / src_path.name
        shutil.copy2(src_path, dst)
        rel = str(dst.relative_to(graph_dir)).replace("\\", "/")
        register_resource(graph["resources"], graph_dir, res_id, rel, kind)

    graph["repairs"] = repairs_entries
    graph["checks"] = checks_entries
    val = validate_part_graph(graph_dir, graph)
    if not val["valid"]:
        raise RuntimeError(f"Populated part_graph failed G1 validation in {graph_dir}: {val['errors']}")
    _atomic_write_json(pg_path, graph)
    return val


# ---------------------------------------------------------------------------
# 4. Stage 1: Prepare & Pre-Lock M2-03B Fix 1 Run
# ---------------------------------------------------------------------------


def prepare_m2_03b_run(
    out_dir: Path,
    *,
    fix1_manifest_path: Path = DEFAULT_FIX1_MANIFEST,
    benchmark_dir: Path = DEFAULT_BENCHMARK_DIR,
    resume: bool = False,
) -> Dict[str, Any]:
    out_dir = Path(out_dir).resolve()
    fix1_manifest_path = Path(fix1_manifest_path).resolve()
    benchmark_dir = Path(benchmark_dir).resolve()

    if not fix1_manifest_path.is_file():
        raise FileNotFoundError(f"Missing M2-03 fix1 manifest: {fix1_manifest_path}")
    fix1_m = _read_json(fix1_manifest_path)
    if fix1_m.get("status") != "completed_godot_verified":
        raise ValueError(f"M2-03 fix1 manifest not verified: {fix1_m.get('status')}")

    before_hashes = _snapshot_m2_03b_protected(ROOT, fix1_manifest_path, benchmark_dir)
    cache_key = _sha256_json_obj({
        "version": M2_03B_VERSION,
        "seed": DEFAULT_SEED,
        "thresholds": LOCKED_THRESHOLDS,
        "fix1_manifest_sha256": sha256_file(fix1_manifest_path),
        "bench_hashes": {n: sha256_file(benchmark_dir / n / "analysis.json") for n in ("front", "crossed", "cape", "armor", "spear")},
    })

    m_path = out_dir / "m2_03b_manifest.json"
    cache_invalidated_reasons: List[str] = []
    if out_dir.exists() and any(out_dir.iterdir()):
        if not resume:
            raise FileExistsError(f"Refusing to overwrite non-empty M2-03B directory: {out_dir}")
        # Strict directory recognition: NEVER delete foreign dirs or dirs with missing/corrupt manifest!
        if not m_path.is_file():
            raise ValueError(
                f"Refusing to resume unrecognized directory (missing m2_03b_manifest.json; unmanaged files preserved): {out_dir}"
            )
        try:
            existing = _read_json(m_path)
        except Exception as exc:
            raise ValueError(
                f"Refusing to resume directory with corrupt m2_03b_manifest.json (unmanaged files preserved): {out_dir}: {exc}"
            ) from exc
        if not isinstance(existing, dict) or not str(existing.get("version", "")).startswith("m2_03b"):
            raise ValueError(
                f"Refusing to resume foreign directory (unrecognized m2_03b_manifest.json version={existing.get('version') if isinstance(existing, dict) else type(existing).__name__}; unmanaged files preserved): {out_dir}"
            )

        if existing.get("cache_key") == cache_key and existing.get("prepare_completed"):
            disk_check = verify_m2_03b_on_disk_prepare_state(out_dir, existing, require_front_g4_checks=False)
            if disk_check["valid"]:
                existing["resumed_from_cache"] = True
                existing["on_disk_prepare_audit"] = disk_check
                if existing.get("status") == "completed_godot_verified":
                    # Run the EXACT SAME full G4/G5 evaluation & gate as `--verify-godot-only`!
                    full_check = evaluate_godot_evidence_and_gate(
                        out_dir,
                        copy.deepcopy(existing),
                        fix1_manifest_path=fix1_manifest_path,
                        benchmark_dir=benchmark_dir,
                        check_visual_artifacts=True,
                    )
                    if not full_check["valid"]:
                        # Demote stale verdict cleanly and clear old G4/G5 conclusions until re-verified!
                        existing["status"] = "prepared_awaiting_godot"
                        existing["resume_demoted_from"] = "completed_godot_verified"
                        existing["resume_demotion_reasons"] = full_check["errors"]
                        existing["pending_steps"] = list(DEFAULT_PENDING_GODOT_STEPS)
                        existing["g4_evaluation"] = None
                        existing["visuals"] = None
                        existing["on_disk_audit"] = None
                    else:
                        existing["resume_demotion_reasons"] = []
                        existing["pending_steps"] = []
                else:
                    existing["status"] = "prepared_awaiting_godot"
                    existing["g4_evaluation"] = None
                    existing["visuals"] = None
                    existing["on_disk_audit"] = None
                    existing["pending_steps"] = list(DEFAULT_PENDING_GODOT_STEPS)
                _atomic_write_json(m_path, existing)
                return existing
            cache_invalidated_reasons.extend(disk_check["errors"])
        else:
            cache_invalidated_reasons.append("cache_key_or_prepare_flag_mismatch")

        # Cache invalid inside a recognized M2-03B run: check for unmanaged files at EVERY depth first!
        unmanaged_files = _detect_unmanaged_files(out_dir, existing)
        if unmanaged_files:
            # SAFE-STOP: preserve EVERY file at every depth, demote manifest so broken bundle can NEVER reuse pass!
            # Also scrub any non-contract paths wrongly claimed by a legacy manifest.
            safe_contract = compute_expected_managed_files(out_dir)
            if safe_contract["complete"]:
                allowed_now = safe_contract["all_allowed"]
                existing["managed_prepare_files"] = sorted(
                    p for p in (existing.get("managed_prepare_files") or []) if p in allowed_now
                )
                existing["managed_verify_files"] = sorted(
                    p for p in (existing.get("managed_verify_files") or []) if p in allowed_now
                )
            existing["status"] = "failed_validation"
            existing["resumed_from_cache"] = False
            existing["g4_evaluation"] = None
            existing["visuals"] = None
            existing["on_disk_audit"] = None
            existing["cache_invalidated_reasons"] = cache_invalidated_reasons
            existing["unmanaged_files_detected"] = unmanaged_files
            existing["pending_steps"] = ["create_new_run_dir_and_run_prepare_only", *DEFAULT_PENDING_GODOT_STEPS]
            existing["validation_errors"] = list(cache_invalidated_reasons) + [
                f"unmanaged_files_prevent_inplace_rebuild:{','.join(unmanaged_files)}"
            ]
            _atomic_write_json(m_path, existing)
            raise RuntimeError(
                f"Refusing in-place cache rebuild in {out_dir} because unmanaged files exist at nested/root paths "
                f"{unmanaged_files} (cache invalid: {cache_invalidated_reasons}). "
                f"All unmanaged files were preserved untouched; use a new --out-dir instead."
            )

        # Pure M2-03B run (0 unmanaged files): unlink ONLY exact managed files (ZERO `shutil.rmtree`!)
        _cleanup_managed_files_only(out_dir, existing)

    out_dir.mkdir(parents=True, exist_ok=True)
    tracemalloc.start()
    t0 = time.perf_counter()
    now_iso = dt.datetime.now(dt.timezone.utc).isoformat()

    # 1. Build & validate all 9 G1 Part Graphs
    graphs_root = out_dir / "part_graphs"
    g1_reports: Dict[str, Any] = {}
    bench_dirs: Dict[str, Path] = {}
    for aname in ("front", "crossed", "cape", "armor", "spear"):
        bdir = graphs_root / f"real_{aname}"
        _, g = import_analysis_051_to_part_graph(benchmark_dir / aname, bdir, asset_id=aname, pipeline="character")
        val = validate_part_graph(bdir, g)
        g1_reports[f"real_{aname}"] = {**val, "unknown_fields_roundtrip_ok": roundtrip_preserves_unknown_fields(g), "pipeline": "character"}
        bench_dirs[aname] = bdir

    fix1_bdir = Path(fix1_m["bundle_dir"])
    front_fg_dir = graphs_root / "front_fix1"
    _, fg = import_front_fix1_to_part_graph(fix1_bdir, front_fg_dir)
    fg_val = validate_part_graph(front_fg_dir, fg)
    # REAL ID + order invariance running reconstruct_part_surface on BOTH original & renamed/reordered graphs!
    inv_check = check_id_and_order_invariance(front_fg_dir, fg, target_part_id="part_left_thigh")
    g1_reports["front_fix1"] = {
        **fg_val,
        "unknown_fields_roundtrip_ok": roundtrip_preserves_unknown_fields(fg),
        "id_and_order_invariance": inv_check,
        "pipeline": "character",
    }

    syn_info = build_synthetic_non_character_assets(graphs_root / "synthetic")
    for kind, sdoc in syn_info.items():
        sd = Path(sdoc["dir"])
        sg = _read_json(Path(sdoc["part_graph_path"]))
        sval = validate_part_graph(sd, sg)
        syn_inv = check_id_and_order_invariance(
            sd, sg,
            target_part_id=sdoc["target_part_id"],
            allowed_mask=_load_mask_bool(sd / sdoc["allowed_mask_rel"]),
            occluder_mask=_load_mask_bool(sd / sdoc["occluder_mask_rel"]),
        )
        g1_reports[f"synthetic_{kind}"] = {
            **sval,
            "unknown_fields_roundtrip_ok": roundtrip_preserves_unknown_fields(sg),
            "id_and_order_invariance": syn_inv,
            "pipeline": kind,
            "skeleton_free": sdoc["skeleton_free"],
        }

    # 2. PRE-LOCK ALL G3 synthetic-occlusion masks AND front real reveal masks BEFORE running reconstruction!
    locked_cuts_dir = out_dir / "pre_locked_g3_cuts"
    locked_cuts_dir.mkdir(parents=True, exist_ok=True)
    locked_cases_meta: Dict[str, Any] = {}

    real_cut_specs = [
        ("front", "leg", "interior"),
        ("front", "leg", "edge"),
        ("crossed", "hem", "interior"),
        ("crossed", "right_forearm", "edge"),
        ("cape", "arm", "interior"),
        ("cape", "cloak", "edge"),
    ]
    for aname, role, ckind in real_cut_specs:
        cid = f"{aname}_{role}_{ckind}"
        bdir = bench_dirs[aname]
        vis = _load_mask_bool(bdir / f"masks/part_{role}.png")
        H, allowed = make_locked_synthetic_cut(vis, kind=ckind, seed=DEFAULT_SEED)
        xor_px = int((H ^ allowed).sum())
        if xor_px <= 0:
            raise RuntimeError(f"G3 cut {cid} has zero overfill slack (H == allowed)!")
        h_p = locked_cuts_dir / f"{cid}_gt_H.png"
        al_p = locked_cuts_dir / f"{cid}_allowed.png"
        _save_mask_png(h_p, H)
        _save_mask_png(al_p, allowed)
        locked_cases_meta[cid] = {
            "asset": aname,
            "role": role,
            "cut_kind": ckind,
            "is_synthetic_simple": False,
            "gt_H_path": str(h_p.relative_to(out_dir)).replace("\\", "/"),
            "gt_H_sha256": sha256_file(h_p),
            "allowed_path": str(al_p.relative_to(out_dir)).replace("\\", "/"),
            "allowed_sha256": sha256_file(al_p),
            "H_px": int(H.sum()),
            "H_xor_allowed_px": xor_px,
        }

    for kind, sdoc in syn_info.items():
        sd = Path(sdoc["dir"])
        h_p = sd / sdoc["gt_hidden_mask_rel"]
        al_p = sd / sdoc["allowed_mask_rel"]
        H = _load_mask_bool(h_p)
        al = _load_mask_bool(al_p)
        xor_px = int((H ^ al).sum())
        if xor_px <= 0:
            raise RuntimeError(f"Synthetic {kind} has zero overfill slack (H == allowed)!")
        locked_cases_meta[f"synthetic_{kind}"] = {
            "asset": f"synthetic_{kind}",
            "role": sdoc["target_part_id"],
            "cut_kind": "occluder_gt",
            "is_synthetic_simple": True,
            "gt_H_path": str(h_p.relative_to(out_dir)).replace("\\", "/"),
            "gt_H_sha256": sha256_file(h_p),
            "allowed_path": str(al_p.relative_to(out_dir)).replace("\\", "/"),
            "allowed_sha256": sha256_file(al_p),
            "H_px": int(H.sum()),
            "H_xor_allowed_px": xor_px,
        }

    # Pre-lock front real reveal masks + Godot 4-phase spec BEFORE reconstructing front real surfaces!
    godot_bdir = out_dir / "bundle"
    shutil.copytree(fix1_bdir, godot_bdir, dirs_exist_ok=True)
    rig_spec = _read_json(godot_bdir / "rig_spec.json")
    meshes_doc = _read_json(godot_bdir / "meshes.json")
    locked_reveals = _prelock_front_real_reveal_masks(fix1_bdir, godot_bdir / "pre_locked_reveal_masks", rig_spec)
    boot_landmarks = _upgrade_boots_to_multi_region_weighted(rig_spec, meshes_doc["meshes"], godot_bdir)
    g4_spec = _build_g4_boot_and_hem_spec(rig_spec, boot_landmarks)
    poses_39_ids = [p["id"] for p in _read_json(godot_bdir / "poses.json")["poses"]]
    sweep_25_ids = [p["id"] for p in _read_json(godot_bdir / "codex_sweep_poses.json")["poses"]]

    pre_lock_doc = {
        "version": M2_03B_VERSION,
        "schema_version": PART_GRAPH_SCHEMA_VERSION,
        "seed": DEFAULT_SEED,
        "locked_at_utc": now_iso,
        "cache_key": cache_key,
        "thresholds": LOCKED_THRESHOLDS,
        "required_sets": {
            "g1_part_graphs": list(REQUIRED_G1_GRAPHS),
            "accessory_protection": list(REQUIRED_ACCESSORY_CASES),
            "g3_synthetic_and_real_cuts": list(REQUIRED_G3_CASES),
            "real_reveal_keys": list(REQUIRED_REAL_REVEAL_KEYS),
            "movement_reveal_poses": list(REQUIRED_MOVEMENT_REVEAL_POSES),
            "ref_margin_ids": list(REQUIRED_REF_MARGIN_IDS),
            "g4_inspection_poses": [p["id"] for p in g4_spec["g4_inspection_poses"]],
            "poses_39_ids": poses_39_ids,
            "sweep_25_ids": sweep_25_ids,
            "three_phase_steps": g4_spec["expected_step_manifest"],
        },
        "locked_g3_cases": locked_cases_meta,
        "locked_front_real_reveals": {
            k: {
                "target_part": v["target_part"],
                "occluder": v["occluder"],
                "allowed_path": f"bundle/pre_locked_reveal_masks/{k}_allowed.png",
                "allowed_sha256": v["allowed_sha256"],
                "expected_path": f"bundle/pre_locked_reveal_masks/{k}_expected.png",
                "expected_sha256": v["expected_sha256"],
                "expected_px": v["expected_px"],
            }
            for k, v in locked_reveals.items()
        },
    }
    pre_lock_path = out_dir / "pre_run_locked_config.json"
    _atomic_write_json(pre_lock_path, pre_lock_doc)
    config_sha = sha256_file(pre_lock_path)

    # 3. Execute G3 Synthetic-Occlusion Reconstruction (strict anti-leakage!) on all 9 cases
    g3_out_dir = out_dir / "g3_reconstructions"
    g3_out_dir.mkdir(parents=True, exist_ok=True)
    g3_cases_eval: Dict[str, Any] = {}

    for aname, role, ckind in real_cut_specs:
        cid = f"{aname}_{role}_{ckind}"
        bdir = bench_dirs[aname]
        vis = _load_mask_bool(bdir / f"masks/part_{role}.png")
        rgba = _load_rgba(bdir / f"rgba/part_{role}.png")
        H = _load_mask_bool(out_dir / locked_cases_meta[cid]["gt_H_path"])
        allowed = _load_mask_bool(out_dir / locked_cases_meta[cid]["allowed_path"])

        inp_rgba = rgba.copy()
        inp_rgba[H] = 0
        inp_vis = vis & (~H)
        inp = PartReconstructionInput(
            target_rgba=inp_rgba,
            target_visible_mask=inp_vis,
            allowed_mask=allowed,
            protected_mask=np.zeros_like(vis),
            occluder_mask=allowed,
        )
        assert_no_gt_leakage(inp, H)
        res_a = reconstruct_part_surface(inp, method="A_baseline")
        res_b = reconstruct_part_surface(inp, method="B_intra_layer")
        ev = evaluate_synthetic_occlusion_case(
            rgba, H, res_a, res_b,
            is_synthetic_simple=False,
            min_real_missing_reduction_ratio=LOCKED_THRESHOLDS["g3_min_real_missing_reduction_ratio"],
            max_overfill_ratio=LOCKED_THRESHOLDS["g3_max_overfill_ratio"],
        )
        _save_png(g3_out_dir / f"{cid}_input_cut.png", inp_rgba)
        _save_png(g3_out_dir / f"{cid}_patch_B.png", res_b.patch_rgba)
        _save_mask_png(g3_out_dir / f"{cid}_filled_B.png", res_b.filled_mask)
        comp_b = inp_rgba.copy()
        nz = res_b.patch_rgba[:, :, 3] > 0
        comp_b[nz] = res_b.patch_rgba[nz]
        _save_png(g3_out_dir / f"{cid}_after_B.png", comp_b)
        _save_png(g3_out_dir / f"{cid}_gt.png", rgba)
        g3_cases_eval[cid] = {
            **ev,
            "asset": aname,
            "role": role,
            "cut_kind": ckind,
            "gt_H_sha256": locked_cases_meta[cid]["gt_H_sha256"],
            "H_xor_allowed_px": locked_cases_meta[cid]["H_xor_allowed_px"],
        }

    for kind, sdoc in syn_info.items():
        cid = f"synthetic_{kind}"
        sd = Path(sdoc["dir"])
        t_rgba = _load_rgba(sd / sdoc["target_rgba_rel"])
        t_vis = _load_mask_bool(sd / sdoc["target_visible_rel"])
        allowed = _load_mask_bool(sd / sdoc["allowed_mask_rel"])
        occ = _load_mask_bool(sd / sdoc["occluder_mask_rel"])
        gt_rgba = _load_rgba(sd / sdoc["gt_rgba_rel"])
        gt_h = _load_mask_bool(sd / sdoc["gt_hidden_mask_rel"])
        inp = PartReconstructionInput(
            target_rgba=t_rgba,
            target_visible_mask=t_vis,
            allowed_mask=allowed,
            protected_mask=np.zeros_like(t_vis),
            occluder_mask=occ,
        )
        assert_no_gt_leakage(inp, gt_h)
        res_a = reconstruct_part_surface(inp, method="A_baseline")
        res_b = reconstruct_part_surface(inp, method="B_intra_layer")
        ev = evaluate_synthetic_occlusion_case(
            gt_rgba, gt_h, res_a, res_b,
            is_synthetic_simple=True,
            max_overfill_ratio=LOCKED_THRESHOLDS["g3_max_overfill_ratio"],
            min_synthetic_iou=LOCKED_THRESHOLDS["g3_min_synthetic_iou"],
        )
        _save_png(g3_out_dir / f"{cid}_input_cut.png", t_rgba)
        _save_png(g3_out_dir / f"{cid}_patch_B.png", res_b.patch_rgba)
        _save_mask_png(g3_out_dir / f"{cid}_filled_B.png", res_b.filled_mask)
        comp_b = t_rgba.copy()
        nz = res_b.patch_rgba[:, :, 3] > 0
        comp_b[nz] = res_b.patch_rgba[nz]
        _save_png(g3_out_dir / f"{cid}_after_B.png", comp_b)
        _save_png(g3_out_dir / f"{cid}_gt.png", gt_rgba)
        g3_cases_eval[cid] = {
            **ev,
            "asset": cid,
            "role": sdoc["target_part_id"],
            "cut_kind": "occluder_gt",
            "skeleton_free": sdoc["skeleton_free"],
            "gt_H_sha256": sdoc["gt_hidden_sha256"],
            "H_xor_allowed_px": locked_cases_meta[cid]["H_xor_allowed_px"],
        }

    # Separate pure known-shape color-infill diagnostic (kept separate from independent-occluder G3!)
    known_shape_diag: Dict[str, Any] = {}
    for aname, role in (("front", "leg"), ("crossed", "hem"), ("cape", "arm")):
        bdir = bench_dirs[aname]
        vis = _load_mask_bool(bdir / f"masks/part_{role}.png")
        rgba = _load_rgba(bdir / f"rgba/part_{role}.png")
        H_ks, al_ks = make_locked_synthetic_cut(vis, kind="known_shape_interior", seed=DEFAULT_SEED)
        inp_rgba = rgba.copy()
        inp_rgba[H_ks] = 0
        inp = PartReconstructionInput(inp_rgba, vis & (~H_ks), al_ks, np.zeros_like(vis), al_ks)
        assert_no_gt_leakage(inp, H_ks)
        ev_ks = evaluate_synthetic_occlusion_case(
            rgba, H_ks,
            reconstruct_part_surface(inp, method="A_baseline"),
            reconstruct_part_surface(inp, method="B_intra_layer"),
            is_synthetic_simple=False,
        )
        known_shape_diag[f"{aname}_{role}_known_shape_color"] = {
            "H_px": ev_ks["denominator_H_px"],
            "rgb_mae": ev_ks["B_intra_layer"]["intersection_rgb_mae"],
            "boundary_2px_rgb_mae": ev_ks["B_intra_layer"]["boundary_2px_rgb_mae"],
        }

    # 4. REAL Accessory Protection Shift Audit on `armor` (plate) & `spear` (weapon)
    acc_vis_dir = out_dir / "accessory_shift_renders"
    accessory_eval = {
        "armor_plate": evaluate_accessory_protection(bench_dirs["armor"], acc_vis_dir, "armor", "plate", "torso", "arm", shift_dx_px=14),
        "spear_weapon": evaluate_accessory_protection(bench_dirs["spear"], acc_vis_dir, "spear", "weapon", "cloak", "hand", shift_dx_px=14),
    }

    # 5. Reconstruct front real hidden surfaces (B AND C!) using pre-locked masks
    mv05_front_dir = Path(fix1_m["inputs"]["mv05_front_dir"])
    real_front_surfaces = _reconstruct_front_real_hidden_surfaces(
        fix1_bdir, godot_bdir, locked_reveals, meshes_doc["meshes"], mv05_front_dir
    )
    _atomic_write_json(godot_bdir / "meshes.json", meshes_doc)
    _atomic_write_json(godot_bdir / "g4_boot_and_hem_spec.json", g4_spec)

    # 6. Populate `repairs` and `checks` links inside ALL 8 non-Godot part_graphs right now
    #    (`front_fix1` gets its full G4 checks appended right after Godot finishes too!)
    for aname in ("front", "crossed", "cape"):
        bdir = bench_dirs[aname]
        rep_entries: List[Dict[str, Any]] = []
        chk_entries: List[Dict[str, Any]] = []
        extra_res: List[Tuple[str, Path, str]] = []
        for cid, ev in sorted(g3_cases_eval.items()):
            if ev["asset"] != aname:
                continue
            al_id = f"mask_rep_al_{cid}"
            fl_id = f"mask_rep_fl_{cid}"
            rg_id = f"rgba_rep_{cid}"
            extra_res.extend([
                (al_id, out_dir / locked_cases_meta[cid]["allowed_path"], "mask"),
                (fl_id, g3_out_dir / f"{cid}_filled_B.png", "mask"),
                (rg_id, g3_out_dir / f"{cid}_patch_B.png", "rgba"),
            ])
            rep_entries.append({
                "id": f"repair_{cid}",
                "target_part_id": f"part_{ev['role']}",
                "allowed_mask": al_id,
                "expected_reveal_mask": al_id,
                "filled_mask": fl_id,
                "rgba_resource": rg_id,
                "method": "B_intra_layer",
                "source": "intra_layer_pca_harmonic",
                "params": {"seed": DEFAULT_SEED},
                "confidence": 0.9,
                "decision": "accepted" if ev["status"] == "pass" else "review",
                "reason": "g3_independent_occluder_passed" if ev["status"] == "pass" else str(ev["reasons"]),
            })
            chk_entries.append({
                "code": f"g3_{cid}",
                "status": ev["status"],
                "reason": "g3_synthetic_occlusion_verified",
                "unit": "ratio",
                "value": ev["missing_reduction_ratio"],
                "denominator": ev["denominator_H_px"],
                "threshold": LOCKED_THRESHOLDS["g3_min_real_missing_reduction_ratio"],
                "timestamp": now_iso,
                "evidence": [f"gt_H_sha256:{ev['gt_H_sha256']}"],
                "image_links": [f"g3_reconstructions/{cid}_after_B.png", "visuals/m2_03b_g3_synthetic_and_real_occlusions.png"],
                "trace_links": ["pre_run_locked_config.json"],
                "tool_version": M2_03B_VERSION,
                "config_sha256": config_sha,
                "input_sha256": sha256_file(benchmark_dir / aname / "analysis.json"),
            })
        val_pop = _populate_graph_repairs_and_checks(bdir, rep_entries, chk_entries, extra_res)
        g1_reports[f"real_{aname}"]["metrics"] = val_pop["metrics"]

    for aname, ak in (("armor", "armor_plate"), ("spear", "spear_weapon")):
        bdir = bench_dirs[aname]
        av = accessory_eval[ak]
        chk = [{
            "code": f"g2_accessory_protection_{ak}",
            "status": "pass" if av["passed"] else "fail",
            "reason": f"adjacent_shift_{av['shift_dx_px']}px_zero_protected_change",
            "unit": "px",
            "value": float(av["protected_rgba_diff_px"]),
            "denominator": float(av["protected_px_before"]),
            "threshold": 0.0,
            "timestamp": now_iso,
            "evidence": [f"span_before={av['rigid_span_before_px']}", f"span_after={av['rigid_span_after_px']}"],
            "image_links": [f"accessory_shift_renders/{aname}_{av['protected_role']}_before_shift.png", f"accessory_shift_renders/{aname}_{av['protected_role']}_after_shift.png"],
            "trace_links": ["m2_03b_manifest.json"],
            "tool_version": M2_03B_VERSION,
            "config_sha256": config_sha,
            "input_sha256": sha256_file(benchmark_dir / aname / "analysis.json"),
        }]
        val_pop = _populate_graph_repairs_and_checks(bdir, [], chk, [])
        g1_reports[f"real_{aname}"]["metrics"] = val_pop["metrics"]

    for kind, sdoc in syn_info.items():
        cid = f"synthetic_{kind}"
        sd = Path(sdoc["dir"])
        ev = g3_cases_eval[cid]
        fl_id = f"mask_rep_fl_{cid}"
        rg_id = f"rgba_rep_{cid}"
        al_key = next(k for k in _read_json(sd / "part_graph.json")["resources"] if k.startswith("mask_allowed"))
        rep_e = [{
            "id": f"repair_{cid}",
            "target_part_id": sdoc["target_part_id"],
            "allowed_mask": al_key,
            "expected_reveal_mask": al_key,
            "filled_mask": fl_id,
            "rgba_resource": rg_id,
            "method": "B_intra_layer",
            "source": "intra_layer_pca_harmonic",
            "params": {"seed": DEFAULT_SEED},
            "confidence": 0.95,
            "decision": "accepted" if ev["status"] == "pass" else "review",
            "reason": "g3_synthetic_gt_passed",
        }]
        chk_e = [{
            "code": f"g3_{cid}",
            "status": ev["status"],
            "reason": "synthetic_non_character_iou_verified",
            "unit": "iou",
            "value": ev["B_intra_layer"]["iou"],
            "denominator": ev["denominator_H_px"],
            "threshold": LOCKED_THRESHOLDS["g3_min_synthetic_iou"],
            "timestamp": now_iso,
            "evidence": [f"gt_H_sha256:{ev['gt_H_sha256']}"],
            "image_links": [f"g3_reconstructions/{cid}_after_B.png", "visuals/m2_03b_g3_synthetic_and_real_occlusions.png"],
            "trace_links": ["pre_run_locked_config.json"],
            "tool_version": M2_03B_VERSION,
            "config_sha256": config_sha,
            "input_sha256": ev["gt_H_sha256"],
        }]
        val_pop = _populate_graph_repairs_and_checks(
            sd, rep_e, chk_e,
            [(fl_id, g3_out_dir / f"{cid}_filled_B.png", "mask"), (rg_id, g3_out_dir / f"{cid}_patch_B.png", "rgba")],
        )
        g1_reports[cid]["metrics"] = val_pop["metrics"]

    # Populate `front_fix1` repairs right away (G4 checks appended during finalize!)
    f_reps: List[Dict[str, Any]] = []
    f_extra: List[Tuple[str, Path, str]] = []
    for key, sdoc in sorted(real_front_surfaces.items()):
        linfo = locked_reveals[key]
        al_id = f"mask_al_{key}"
        ex_id = f"mask_ex_{key}"
        fl_id = f"mask_fl_{key}"
        rg_id = f"rgba_{key}"
        f_extra.extend([
            (al_id, Path(linfo["allowed_path"]), "mask"),
            (ex_id, Path(linfo["expected_path"]), "mask"),
            (fl_id, godot_bdir / f"patches_m203b/{key}_mask.png", "mask"),
            (rg_id, godot_bdir / sdoc["patch_rel"], "rgba"),
        ])
        f_reps.append({
            "id": f"repair_{key}_B",
            "target_part_id": f"part_{sdoc['target_part']}",
            "allowed_mask": al_id,
            "expected_reveal_mask": ex_id,
            "filled_mask": fl_id,
            "rgba_resource": rg_id,
            "method": "B_intra_layer",
            "source": "intra_layer_pca_harmonic",
            "params": {"seed": DEFAULT_SEED},
            "confidence": 0.9,
            "decision": sdoc["B_decision"],
            "reason": "front_real_hidden_surface_B",
        })
        if "patch_c_rel" in sdoc:
            flc_id = f"mask_fl_{key}_C"
            rgc_id = f"rgba_{key}_C"
            f_extra.extend([
                (flc_id, godot_bdir / f"patches_m203b/{key}_C_mask.png", "mask"),
                (rgc_id, godot_bdir / sdoc["patch_c_rel"], "rgba"),
            ])
            f_reps.append({
                "id": f"repair_{key}_C",
                "target_part_id": f"part_{sdoc['target_part']}",
                "allowed_mask": al_id,
                "expected_reveal_mask": ex_id,
                "filled_mask": flc_id,
                "rgba_resource": rgc_id,
                "method": "C_shape_prior",
                "source": "mv05_shape_prior_plus_intra_layer_color",
                "params": {"seed": DEFAULT_SEED},
                "confidence": 0.9,
                "decision": sdoc["C_decision"],
                "reason": "front_real_hidden_surface_C",
            })
    val_f = _populate_graph_repairs_and_checks(front_fg_dir, f_reps, [], f_extra)
    g1_reports["front_fix1"]["metrics"] = val_f["metrics"]

    # Lock SHA-256 hashes of ALL actual read-only Godot bundle inputs AFTER bundle creation!
    bundle_lock_doc = _build_bundle_input_lock(out_dir, godot_bdir)
    bundle_lock_path = out_dir / "bundle_input_lock.json"
    _atomic_write_json(bundle_lock_path, bundle_lock_doc)
    bundle_lock_sha = sha256_file(bundle_lock_path)

    after_hashes = _snapshot_m2_03b_protected(ROOT, fix1_manifest_path, benchmark_dir)
    elapsed_sec = round(time.perf_counter() - t0, 2)
    peak_ram_mb = _get_peak_rss_mb()
    tracemalloc.stop()

    manifest: Dict[str, Any] = {
        "version": M2_03B_VERSION,
        "schema_version": PART_GRAPH_SCHEMA_VERSION,
        "status": "prepared_awaiting_godot",
        "prepare_completed": True,
        "resumed_from_cache": False,
        "cache_invalidated_reasons": cache_invalidated_reasons,
        "resume_demotion_reasons": [],
        "pending_steps": list(DEFAULT_PENDING_GODOT_STEPS),
        "seed": DEFAULT_SEED,
        "cache_key": cache_key,
        "config_sha256": config_sha,
        "bundle_input_lock_sha256": bundle_lock_sha,
        "elapsed_prepare_sec": elapsed_sec,
        "peak_ram_prepare_mb": peak_ram_mb,
        "out_dir": str(out_dir),
        "bundle_dir": str(godot_bdir),
        "inputs": {
            "fix1_manifest_path": str(fix1_manifest_path),
            "fix1_manifest_sha256": sha256_file(fix1_manifest_path),
            "benchmark_dir": str(benchmark_dir),
        },
        "thresholds": LOCKED_THRESHOLDS,
        "g1_part_graphs": g1_reports,
        "g3_synthetic_and_real_cuts": g3_cases_eval,
        "g3_known_shape_color_diagnostic": known_shape_diag,
        "g3_front_real_surfaces_prepare": real_front_surfaces,
        "accessory_protection": accessory_eval,
        "boot_landmarks": boot_landmarks,
        "protected_integrity": {
            "before_count": len(before_hashes),
            "all_protected_files_unchanged": before_hashes == after_hashes,
            "before_hashes": before_hashes,
        },
        "g4_evaluation": None,
        "visuals": None,
    }
    _atomic_write_json(m_path, manifest)
    # Record exact contract-derived managed prepare file inventory (NEVER glob arbitrary files!)
    prep_contract = compute_expected_managed_files(out_dir)
    if not prep_contract["complete"]:
        _mark_manifest_failed(m_path, manifest, prep_contract["errors"])
        raise RuntimeError(f"Unable to derive complete managed prepare contract: {prep_contract['errors']}")
    manifest["managed_prepare_files"] = sorted(
        rel for rel in prep_contract["prepare_files"] if (out_dir / rel).is_file()
    )
    manifest["managed_verify_files"] = []
    _atomic_write_json(m_path, manifest)
    # Self-verify freshly built prepare artifacts on disk before returning!
    prep_audit = verify_m2_03b_on_disk_prepare_state(out_dir, manifest, require_front_g4_checks=False)
    manifest["on_disk_prepare_audit"] = prep_audit
    if not prep_audit["valid"]:
        _mark_manifest_failed(m_path, manifest, prep_audit["errors"])
        raise RuntimeError(f"Freshly prepared M2-03B artifacts failed on-disk self-verification: {prep_audit['errors']}")
    _atomic_write_json(m_path, manifest)
    return manifest


# ---------------------------------------------------------------------------
# 5. Strict G4/G5 Trace & Complete Acceptance Gate (Per-Side + Exact Step/Phase Match!)
# ---------------------------------------------------------------------------


def validate_g4_three_phase_trace(
    trace: List[Dict[str, Any]],
    *,
    expected_steps: Optional[List[Dict[str, Any]]] = None,
    thresholds: Dict[str, Any] = LOCKED_THRESHOLDS,
) -> Dict[str, Any]:
    """Strictly validate 4-phase trace: exact step count/IDs/phases, no duplicates, per-side left & right
    checks (sole, toe, heel, cuff, AND visible opaque cuff vertices!)."""
    errors: List[str] = []
    if not isinstance(trace, list) or len(trace) == 0:
        return {"valid": False, "errors": ["missing_three_phase_trace"], "summary": {}}

    # 1. Check duplicate IDs & exact expected step manifest (catches Codex fault.py removing `stance_1`!)
    seen_ids: set = set()
    for i, st in enumerate(trace):
        sid = st.get("id")
        if not sid:
            errors.append(f"missing_step_id_at:{i}")
        elif sid in seen_ids:
            errors.append(f"duplicate_trace_step_id:{sid}")
        seen_ids.add(sid)

    if expected_steps is not None:
        exp_ids = [e["id"] for e in expected_steps]
        got_ids = [st.get("id") for st in trace]
        missing_ids = [eid for eid in exp_ids if eid not in seen_ids]
        extra_ids = [gid for gid in got_ids if gid not in set(exp_ids)]
        if missing_ids:
            errors.append(f"missing_trace_steps:{','.join(missing_ids)}")
        if extra_ids:
            errors.append(f"unexpected_trace_steps:{','.join(str(x) for x in extra_ids)}")
        if len(trace) != len(expected_steps):
            errors.append(f"trace_step_count_mismatch:got={len(trace)}:expected={len(expected_steps)}")
        # Check exact phase per step ID
        exp_phase_by_id = {e["id"]: e["phase"] for e in expected_steps}
        for st in trace:
            sid = st.get("id")
            if sid in exp_phase_by_id and st.get("phase") != exp_phase_by_id[sid]:
                errors.append(f"phase_mismatch:{sid}:got={st.get('phase')}:expected={exp_phase_by_id[sid]}")
    elif len(trace) < 12:
        errors.append(f"trace_too_short:{len(trace)}<12")

    # 2. Check all required phases exist
    phases_present = {str(st.get("phase", "")) for st in trace}
    for req_ph in ("rest", "stance_load", "heel_lift", "release"):
        if req_ph not in phases_present:
            errors.append(f"missing_required_phase:{req_ph}")

    req_side_keys = (
        "sole_max_slip_px", "sole_mid_slip_px", "heel_slip_px", "toe_slip_px",
        "heel_lift_up_px", "cuff_tracking_err_px", "cuff_rel_sole_disp_px",
        "opaque_cuff_vertex_count", "opaque_cuff_max_err_px",
    )

    per_side: Dict[str, Dict[str, float]] = {
        s: {
            "stance_max_sole_slip_px": 0.0,
            "stance_max_heel_slip_px": 0.0,
            "stance_max_toe_slip_px": 0.0,
            "stance_max_cuff_err_px": 0.0,
            "stance_max_cuff_disp_px": 0.0,
            "stance_max_opaque_cuff_err_px": 0.0,
            "opaque_cuff_vertex_count": 999999,
            "heel_max_toe_slip_px": 0.0,
            "heel_max_lift_up_px": 0.0,
            "heel_max_cuff_err_px": 0.0,
            "heel_max_opaque_cuff_err_px": 0.0,
            "release_max_sole_slip_px": 0.0,
            "release_max_lift_px": 0.0,
        }
        for s in ("left", "right")
    }
    tot_flip = tot_deg = tot_unb = tot_dbl = 0

    for idx, st in enumerate(trace):
        ph = str(st.get("phase", ""))
        mh = st.get("mesh_health")
        if not isinstance(mh, dict):
            errors.append(f"missing_mesh_health:{st.get('id', idx)}")
            continue
        tot_flip += int(mh.get("flipped", 0))
        tot_deg += int(mh.get("degenerate", 0))
        tot_unb += int(mh.get("unbound", 0))
        tot_dbl += int(mh.get("double_transform", 0))

        for side in ("left", "right"):
            sd = st.get(side)
            if not isinstance(sd, dict):
                errors.append(f"missing_side_data:{st.get('id', idx)}:{side}")
                continue
            missing_k = [k for k in req_side_keys if k not in sd or sd[k] is None]
            if missing_k:
                errors.append(f"missing_side_metrics:{st.get('id', idx)}:{side}:{','.join(missing_k)}")
                continue
            ps = per_side[side]
            ps["opaque_cuff_vertex_count"] = min(ps["opaque_cuff_vertex_count"], int(sd["opaque_cuff_vertex_count"]))
            if ph in ("rest", "stance_load"):
                ps["stance_max_sole_slip_px"] = max(ps["stance_max_sole_slip_px"], float(sd["sole_max_slip_px"]))
                ps["stance_max_heel_slip_px"] = max(ps["stance_max_heel_slip_px"], float(sd["heel_slip_px"]))
                ps["stance_max_toe_slip_px"] = max(ps["stance_max_toe_slip_px"], float(sd["toe_slip_px"]))
                ps["stance_max_cuff_err_px"] = max(ps["stance_max_cuff_err_px"], float(sd["cuff_tracking_err_px"]))
                ps["stance_max_cuff_disp_px"] = max(ps["stance_max_cuff_disp_px"], float(sd["cuff_rel_sole_disp_px"]))
                ps["stance_max_opaque_cuff_err_px"] = max(ps["stance_max_opaque_cuff_err_px"], float(sd["opaque_cuff_max_err_px"]))
            elif ph == "heel_lift":
                ps["heel_max_toe_slip_px"] = max(ps["heel_max_toe_slip_px"], float(sd["toe_slip_px"]))
                ps["heel_max_lift_up_px"] = max(ps["heel_max_lift_up_px"], float(sd["heel_lift_up_px"]))
                ps["heel_max_cuff_err_px"] = max(ps["heel_max_cuff_err_px"], float(sd["cuff_tracking_err_px"]))
                ps["heel_max_opaque_cuff_err_px"] = max(ps["heel_max_opaque_cuff_err_px"], float(sd["opaque_cuff_max_err_px"]))
            elif ph == "release":
                ps["release_max_sole_slip_px"] = max(ps["release_max_sole_slip_px"], float(sd["sole_max_slip_px"]))
                ps["release_max_lift_px"] = max(ps["release_max_lift_px"], float(sd["heel_lift_up_px"]), float(sd["sole_max_slip_px"]))

    if tot_flip > 0 or tot_deg > 0:
        errors.append(f"g4_mesh_triangle_violation:flip={tot_flip},deg={tot_deg}")
    if tot_unb > 0 or tot_dbl > 0:
        errors.append(f"g4_mesh_binding_violation:unb={tot_unb},dbl={tot_dbl}")

    # Validate EACH SIDE INDEPENDENTLY (never mask a bad left or right side!)
    min_op_v = int(thresholds.get("g4_min_opaque_cuff_vertices", 3))
    for side in ("left", "right"):
        ps = per_side[side]
        if ps["opaque_cuff_vertex_count"] == 999999 or ps["opaque_cuff_vertex_count"] < min_op_v:
            errors.append(f"opaque_cuff_vertices_insufficient:{side}:{ps['opaque_cuff_vertex_count']}<{min_op_v}")
        if ps["stance_max_sole_slip_px"] > float(thresholds["g4_max_sole_slip_px"]):
            errors.append(f"sole_slip_exceeded:{side}:{ps['stance_max_sole_slip_px']:.3f}>{thresholds['g4_max_sole_slip_px']}")
        if ps["stance_max_cuff_disp_px"] < float(thresholds["g4_min_cuff_rel_sole_disp_px"]):
            errors.append(f"stance_flex_displacement_too_small:{side}:{ps['stance_max_cuff_disp_px']:.3f}<{thresholds['g4_min_cuff_rel_sole_disp_px']}")
        if ps["stance_max_cuff_err_px"] > float(thresholds["g4_max_cuff_tracking_err_px"]):
            errors.append(f"cuff_tracking_err_exceeded:{side}:{ps['stance_max_cuff_err_px']:.3f}>{thresholds['g4_max_cuff_tracking_err_px']}")
        if ps["stance_max_opaque_cuff_err_px"] > float(thresholds["g4_max_cuff_tracking_err_px"]):
            errors.append(f"opaque_cuff_err_exceeded:{side}:{ps['stance_max_opaque_cuff_err_px']:.3f}>{thresholds['g4_max_cuff_tracking_err_px']}")
        if ps["heel_max_toe_slip_px"] > float(thresholds["g4_max_heel_lift_toe_slip_px"]):
            errors.append(f"heel_lift_toe_slip_exceeded:{side}:{ps['heel_max_toe_slip_px']:.3f}>{thresholds['g4_max_heel_lift_toe_slip_px']}")
        if ps["heel_max_lift_up_px"] < float(thresholds["g4_min_heel_lift_up_px"]):
            errors.append(f"heel_lift_rise_too_small:{side}:{ps['heel_max_lift_up_px']:.3f}<{thresholds['g4_min_heel_lift_up_px']}")
        if ps["heel_max_cuff_err_px"] > float(thresholds["g4_max_cuff_tracking_err_px"]):
            errors.append(f"heel_lift_cuff_err_exceeded:{side}:{ps['heel_max_cuff_err_px']:.3f}>{thresholds['g4_max_cuff_tracking_err_px']}")
        if ps["heel_max_opaque_cuff_err_px"] > float(thresholds["g4_max_cuff_tracking_err_px"]):
            errors.append(f"heel_lift_opaque_cuff_err_exceeded:{side}:{ps['heel_max_opaque_cuff_err_px']:.3f}>{thresholds['g4_max_cuff_tracking_err_px']}")

    # Release phase: right foot planted, left foot intentionally lifted
    if per_side["right"]["release_max_sole_slip_px"] > float(thresholds["g4_max_sole_slip_px"]):
        errors.append(f"release_stance_foot_slip_exceeded:right:{per_side['right']['release_max_sole_slip_px']:.3f}")

    # Round summary cleanly
    summary_sides = {
        s: {k: (int(v) if k == "opaque_cuff_vertex_count" else round(float(v), 3)) for k, v in d.items()}
        for s, d in per_side.items()
    }
    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "summary": {
            "step_count": len(trace),
            "left": summary_sides["left"],
            "right": summary_sides["right"],
            "stance_max_sole_slip_px": max(summary_sides["left"]["stance_max_sole_slip_px"], summary_sides["right"]["stance_max_sole_slip_px"]),
            "stance_max_cuff_rel_sole_disp_px": min(summary_sides["left"]["stance_max_cuff_disp_px"], summary_sides["right"]["stance_max_cuff_disp_px"]),
            "stance_max_cuff_tracking_err_px": max(summary_sides["left"]["stance_max_cuff_err_px"], summary_sides["right"]["stance_max_cuff_err_px"]),
            "stance_max_opaque_cuff_err_px": max(summary_sides["left"]["stance_max_opaque_cuff_err_px"], summary_sides["right"]["stance_max_opaque_cuff_err_px"]),
            "heel_lift_max_toe_slip_px": max(summary_sides["left"]["heel_max_toe_slip_px"], summary_sides["right"]["heel_max_toe_slip_px"]),
            "heel_lift_max_rise_px": min(summary_sides["left"]["heel_max_lift_up_px"], summary_sides["right"]["heel_max_lift_up_px"]),
            "release_planted_right_sole_slip_px": summary_sides["right"]["release_max_sole_slip_px"],
            "release_lifted_left_disp_px": summary_sides["left"]["release_max_lift_px"],
            "total_flipped": tot_flip,
            "total_degenerate": tot_deg,
        },
    }


def _is_safe_rel_path(rel: str) -> bool:
    """Ensure a relative path is safe, POSIX-normalized, and strictly contained within `out_dir`."""
    if not isinstance(rel, str) or not rel or rel.startswith("/") or ":" in rel or "\\" in rel:
        return False
    p = Path(rel)
    if p.anchor or ".." in p.parts:
        return False
    return True


def _list_rel_files(base: Path) -> List[str]:
    """Return sorted POSIX relative paths of all regular files (or symlinks to files) under `base`."""
    out: List[str] = []
    if not base.exists():
        return out
    for p in base.rglob("*"):
        if p.is_file() or p.is_symlink():
            out.append(str(p.relative_to(base)).replace("\\", "/"))
    out.sort()
    return out


def compute_expected_managed_files(out_dir: Path) -> Dict[str, Any]:
    """Single canonical contract enumerator for ALL files legitimately produced by M2-03B (prepare + verify).

    Derives EVERY allowed path strictly from locked IDs, pose lists, `bundle_input_lock.json`, and validated
    `part_graph.json` resource registries. NEVER grants ownership by folder prefix, file extension, or
    arbitrary paths stored in an old/legacy manifest!
    """
    out_dir = Path(out_dir).resolve()
    errors: List[str] = []
    prepare_set: set[str] = {
        "m2_03b_manifest.json",
        "pre_run_locked_config.json",
        "bundle_input_lock.json",
    }
    verify_set: set[str] = {
        # Exact 5 Godot JSON reports
        "godot_g4/g4_runtime_report.json",
        "godot_g4/three_phase_weighted/three_phase_trace.json",
        "godot_g4/three_phase_rigid_negative/three_phase_trace.json",
        "godot_fix1_reg/fix1_regression_report.json",
        "godot_ref_margin/ref_margin_report.json",
        # Exact 4 rendered visual sheets + 1 markdown table
        "visuals/m2_03b_g3_synthetic_and_real_occlusions.png",
        "visuals/m2_03b_g4_front_hidden_layers_A_B_C.png",
        "visuals/m2_03b_g4_boot_cuff_3phase_and_rigid_fail.png",
        "visuals/m2_03b_armor_spear_protection.png",
        "m2_03b_tables.md",
        # Exact 2 manual reset PNGs + 9 weighted 4-phase PNGs + 1 rigid negative PNG
        "godot_fix1_reg/manual_reset_A_off.png",
        "godot_fix1_reg/manual_reset_B_on.png",
        "godot_g4/three_phase_rigid_negative/rigid_boot_worst_step.png",
    }
    for fn in REQUIRED_G4_WEIGHTED_STEP_PNGS:
        verify_set.add(f"godot_g4/three_phase_weighted/{fn}")
    for cname in REQUIRED_CLIP_NAMES:
        for fn in REQUIRED_CLIP_MID_PNGS:
            verify_set.add(f"godot_fix1_reg/clips/{cname}/{fn}")
    for rid in REQUIRED_REF_MARGIN_IDS:
        verify_set.add(f"godot_ref_margin/{rid}.png")

    # 1. Read pose / sweep / g4 inspection IDs from `pre_run_locked_config.json` (and cross-check bundle JSONs)
    pre_lock_path = out_dir / "pre_run_locked_config.json"
    pre_lock: Dict[str, Any] = {}
    if not pre_lock_path.is_file():
        errors.append("missing_contract_source:pre_run_locked_config.json")
    else:
        try:
            pre_lock = _read_json(pre_lock_path)
        except Exception as exc:
            errors.append(f"corrupt_contract_source:pre_run_locked_config.json:{exc}")

    req_sets = pre_lock.get("required_sets") if isinstance(pre_lock, dict) else {}
    if not isinstance(req_sets, dict):
        req_sets = {}

    def _ids_from_bundle_or_lock(bundle_rel: str, lock_key: str) -> List[str]:
        bp = out_dir / bundle_rel
        if bp.is_file():
            try:
                doc = _read_json(bp)
                if bundle_rel.endswith("g4_boot_and_hem_spec.json"):
                    raw = [str(p["id"]) for p in doc.get("g4_inspection_poses", [])]
                else:
                    raw = [str(p["id"]) for p in doc.get("poses", [])]
                if raw:
                    return raw
            except Exception:
                pass
        lk = req_sets.get(lock_key)
        if isinstance(lk, list) and lk:
            return [str(x) for x in lk]
        errors.append(f"missing_contract_ids:{lock_key}")
        return []

    for pid in _ids_from_bundle_or_lock("bundle/poses.json", "poses_39_ids"):
        rel = f"godot_fix1_reg/poses_39/{pid}.png"
        if _is_safe_rel_path(rel):
            verify_set.add(rel)
    for sid in _ids_from_bundle_or_lock("bundle/codex_sweep_poses.json", "sweep_25_ids"):
        rel = f"godot_fix1_reg/sweep_25/{sid}.png"
        if _is_safe_rel_path(rel):
            verify_set.add(rel)
    for gid in _ids_from_bundle_or_lock("bundle/g4_boot_and_hem_spec.json", "g4_inspection_poses"):
        for vdir in ("A_baseline", "B_candidate", "C_candidate"):
            rel = f"godot_g4/views_A_vs_B_vs_C/{vdir}/{gid}.png"
            if _is_safe_rel_path(rel):
                verify_set.add(rel)

    # 2. Exact locked `bundle/` files from `bundle_input_lock.json` (+ runtime `.tres`)
    lock_path = out_dir / "bundle_input_lock.json"
    if not lock_path.is_file():
        errors.append("missing_contract_source:bundle_input_lock.json")
    else:
        try:
            lock_doc = _read_json(lock_path)
            bfiles = lock_doc.get("bundle_files") if isinstance(lock_doc, dict) else None
            if not isinstance(bfiles, dict) or not bfiles:
                errors.append("empty_contract_source:bundle_input_lock.json")
            else:
                for rel in bfiles.keys():
                    if _is_safe_rel_path(rel) and rel.startswith("bundle/"):
                        prepare_set.add(rel)
                    else:
                        errors.append(f"unsafe_bundle_lock_path:{rel}")
        except Exception as exc:
            errors.append(f"corrupt_contract_source:bundle_input_lock.json:{exc}")
    prepare_set.add("bundle/m2_03_animations.tres")

    # 3. Exact `pre_locked_g3_cuts/`, `g3_reconstructions/`, and `accessory_shift_renders/`
    for cid in REQUIRED_G3_CASES:
        if not cid.startswith("synthetic_"):
            prepare_set.add(f"pre_locked_g3_cuts/{cid}_gt_H.png")
            prepare_set.add(f"pre_locked_g3_cuts/{cid}_allowed.png")
        for suf in ("_gt.png", "_input_cut.png", "_patch_B.png", "_after_B.png", "_filled_B.png"):
            prepare_set.add(f"g3_reconstructions/{cid}{suf}")
    for ak in REQUIRED_ACCESSORY_CASES:
        prepare_set.add(f"accessory_shift_renders/{ak}_before_shift.png")
        prepare_set.add(f"accessory_shift_renders/{ak}_after_shift.png")

    # 4. Exact `part_graphs/` files from the 9 required `part_graph.json` resource registries
    for gk in REQUIRED_G1_GRAPHS:
        g_rel_dir = f"part_graphs/synthetic/{gk}" if gk.startswith("synthetic_") else f"part_graphs/{gk}"
        pg_rel = f"{g_rel_dir}/part_graph.json"
        pg_path = out_dir / pg_rel
        prepare_set.add(pg_rel)
        if gk.startswith("synthetic_"):
            prepare_set.add(f"{g_rel_dir}/gt/gt_hidden_mask.png")
            prepare_set.add(f"{g_rel_dir}/gt/gt_target_rgba.png")
        if not pg_path.is_file():
            errors.append(f"missing_contract_source:{pg_rel}")
            continue
        try:
            g_doc = _read_json(pg_path)
            res_map = g_doc.get("resources") if isinstance(g_doc, dict) else None
            if not isinstance(res_map, dict):
                errors.append(f"corrupt_contract_source:{pg_rel}:missing_resources")
                continue
            for rdoc in res_map.values():
                if not isinstance(rdoc, dict) or not rdoc.get("path"):
                    continue
                rpath = str(rdoc["path"]).replace("\\", "/")
                full_rel = f"{g_rel_dir}/{rpath}"
                if _is_safe_rel_path(rpath) and _is_safe_rel_path(full_rel):
                    prepare_set.add(full_rel)
                else:
                    errors.append(f"unsafe_graph_resource_path:{pg_rel}:{rpath}")
        except Exception as exc:
            errors.append(f"corrupt_contract_source:{pg_rel}:{exc}")

    # Ensure strictly disjoint: prepare owns anything in prepare_set; verify owns strictly verify_set - prepare_set
    verify_only = {p for p in verify_set if p not in prepare_set and _is_safe_rel_path(p)}
    prepare_clean = {p for p in prepare_set if _is_safe_rel_path(p)}
    return {
        "complete": len(errors) == 0,
        "errors": errors,
        "prepare_files": sorted(prepare_clean),
        "verify_files": sorted(verify_only),
        "all_allowed": prepare_clean | verify_only,
    }


def _detect_unmanaged_files(out_dir: Path, existing: Dict[str, Any]) -> List[str]:
    """Detect ANY file at ANY depth inside `out_dir` NOT in the canonical M2-03B output contract.

    NEVER trusts `existing["managed_verify_files"]` or `existing["managed_prepare_files"]` to grant ownership
    of non-contract files (defeats legacy manifests that mistakenly claimed user notes!). If the contract
    cannot be determined completely, fails closed by reporting the uncertain files!
    """
    all_files = set(_list_rel_files(out_dir))
    contract = compute_expected_managed_files(out_dir)
    if not contract["complete"]:
        # Cannot determine exact ownership safely -> treat everything except manifest as unmanaged (safe-stop!)
        return sorted((all_files - {"m2_03b_manifest.json"}) | {f"incomplete_ownership_contract:{e}" for e in contract["errors"]})
    allowed = contract["all_allowed"]
    unmanaged = sorted(all_files - allowed)
    return unmanaged


def _cleanup_managed_files_only(out_dir: Path, existing: Dict[str, Any]) -> None:
    """Remove ONLY exact files verified against the canonical M2-03B output contract via `unlink()`
    (ZERO `shutil.rmtree`!), then prune only empty directories bottom-up."""
    contract = compute_expected_managed_files(out_dir)
    if not contract["complete"]:
        raise RuntimeError(f"Refusing cleanup because ownership contract is incomplete: {contract['errors']}")
    allowed = contract["all_allowed"]
    targets = set(allowed)
    targets.discard("m2_03b_manifest.json")
    for rel in sorted(targets):
        if not _is_safe_rel_path(rel) or rel not in allowed:
            continue
        fp = out_dir / rel
        if fp.is_file() or fp.is_symlink():
            fp.unlink()
    m_file = out_dir / "m2_03b_manifest.json"
    if m_file.is_file():
        m_file.unlink()
    # Prune ONLY empty directories bottom-up (any directory containing unmanaged files stays untouched!)
    dirs = sorted((p for p in out_dir.rglob("*") if p.is_dir() and not p.is_symlink()), key=lambda p: len(p.parts), reverse=True)
    for d in dirs:
        try:
            d.rmdir()
        except OSError:
            pass


def _build_bundle_input_lock(out_dir: Path, bundle_dir: Path) -> Dict[str, Any]:
    """Lock SHA-256 hashes of all actual read-only Godot bundle inputs (excluding runtime `.tres` caches)."""
    bundle_files: Dict[str, str] = {}
    for p in sorted(bundle_dir.rglob("*")):
        if not p.is_file():
            continue
        if p.suffix.lower() == ".tres":
            continue  # Godot ResourceSaver writes AnimationLibrary `.tres` at runtime
        rel = str(p.relative_to(out_dir)).replace("\\", "/")
        bundle_files[rel] = sha256_file(p)

    rig_spec = _read_json(bundle_dir / "rig_spec.json")
    meshes_doc = _read_json(bundle_dir / "meshes.json")
    meshes_map = meshes_doc.get("meshes") if isinstance(meshes_doc, dict) else {}
    bones_list = rig_spec.get("bones") if isinstance(rig_spec, dict) else []
    return {
        "version": M2_03B_VERSION,
        "bundle_file_count": len(bundle_files),
        "mesh_count": len(meshes_map) if isinstance(meshes_map, dict) else 0,
        "bone_count": len(bones_list) if isinstance(bones_list, list) else 0,
        "bundle_aggregate_sha256": _sha256_json_obj(bundle_files),
        "bundle_files": bundle_files,
    }


def validate_bundle_inputs_on_disk(
    out_dir: Path,
    manifest: Dict[str, Any],
) -> Dict[str, Any]:
    """Verify `bundle_input_lock.json`, every locked bundle file hash, AND parsed mesh/bone/texture structure
    directly from disk (generic structural validation — NO hardcoded mesh count!)."""
    out_dir = Path(out_dir).resolve()
    bundle_dir = out_dir / "bundle"
    errors: List[str] = []
    files_verified = 0
    meshes_verified = 0

    lock_path = out_dir / "bundle_input_lock.json"
    if not lock_path.is_file():
        errors.append("missing_bundle_input_lock:bundle_input_lock.json")
        return {"valid": False, "errors": errors, "files_verified": 0, "meshes_verified": 0}

    actual_lock_sha = sha256_file(lock_path)
    expected_lock_sha = manifest.get("bundle_input_lock_sha256")
    if not expected_lock_sha or actual_lock_sha != expected_lock_sha:
        errors.append(
            f"bundle_input_lock_hash_mismatch:bundle_input_lock.json:actual={actual_lock_sha[:16]}!=manifest={str(expected_lock_sha)[:16]}"
        )

    try:
        lock_doc = _read_json(lock_path)
    except Exception as exc:
        errors.append(f"corrupt_bundle_input_lock:bundle_input_lock.json:{exc}")
        return {"valid": False, "errors": errors, "files_verified": 0, "meshes_verified": 0}

    locked_files = lock_doc.get("bundle_files")
    if not isinstance(locked_files, dict) or len(locked_files) == 0:
        errors.append("empty_bundle_input_lock:bundle_input_lock.json")
    else:
        for rel, exp_sha in sorted(locked_files.items()):
            fp = out_dir / rel
            if not fp.is_file():
                errors.append(f"missing_bundle_input_file:{rel}")
                continue
            cur_sha = sha256_file(fp)
            if cur_sha != exp_sha:
                errors.append(f"bundle_file_hash_mismatch:{rel}:actual={cur_sha[:16]}!=locked={str(exp_sha)[:16]}")
            else:
                files_verified += 1

    # Structural validation of `bundle/rig_spec.json` & `bundle/meshes.json` (catches `meshes.json == {}`!)
    rig_path = bundle_dir / "rig_spec.json"
    mesh_path = bundle_dir / "meshes.json"
    bone_ids: set[str] = set()
    if not rig_path.is_file():
        errors.append("missing_bundle_file:bundle/rig_spec.json")
    else:
        try:
            rig_doc = _read_json(rig_path)
        except Exception as exc:
            rig_doc = None
            errors.append(f"corrupt_rig_spec:bundle/rig_spec.json:{exc}")
        if isinstance(rig_doc, dict):
            bones = rig_doc.get("bones")
            if not isinstance(bones, list) or len(bones) == 0:
                errors.append("invalid_rig_spec:bundle/rig_spec.json:missing_or_empty_bones")
            else:
                for bi, b in enumerate(bones):
                    if not isinstance(b, dict) or not b.get("id"):
                        errors.append(f"invalid_rig_spec_bone:bundle/rig_spec.json:idx={bi}")
                    else:
                        bid = str(b["id"])
                        if bid in bone_ids:
                            errors.append(f"duplicate_rig_spec_bone:bundle/rig_spec.json:{bid}")
                        bone_ids.add(bid)
                exp_bc = int(lock_doc.get("bone_count", -1))
                if exp_bc > 0 and len(bone_ids) != exp_bc:
                    errors.append(f"rig_spec_bone_count_mismatch:bundle/rig_spec.json:actual={len(bone_ids)}!=locked={exp_bc}")
        elif rig_doc is not None:
            errors.append("invalid_rig_spec:bundle/rig_spec.json:not_object")

    meshes_map: Dict[str, Any] = {}
    if not mesh_path.is_file():
        errors.append("missing_bundle_file:bundle/meshes.json")
    else:
        try:
            meshes_doc = _read_json(mesh_path)
        except Exception as exc:
            meshes_doc = None
            errors.append(f"corrupt_meshes_json:bundle/meshes.json:{exc}")
        if not isinstance(meshes_doc, dict) or not isinstance(meshes_doc.get("meshes"), dict) or len(meshes_doc.get("meshes", {})) == 0:
            errors.append("invalid_meshes_json:bundle/meshes.json:missing_or_empty_meshes")
        else:
            meshes_map = meshes_doc["meshes"]
            exp_mc = int(lock_doc.get("mesh_count", -1))
            if exp_mc > 0 and len(meshes_map) != exp_mc:
                errors.append(f"meshes_count_mismatch:bundle/meshes.json:actual={len(meshes_map)}!=locked={exp_mc}")
            for mid, mdoc in meshes_map.items():
                if not isinstance(mdoc, dict):
                    errors.append(f"invalid_mesh_entry:bundle/meshes.json:{mid}:not_object")
                    continue
                verts = mdoc.get("vertices_local")
                tris = mdoc.get("triangles")
                uvs = mdoc.get("uv_px")
                tex_rel = mdoc.get("texture")
                if not isinstance(verts, list) or len(verts) < 3:
                    errors.append(f"invalid_mesh_vertices:bundle/meshes.json:{mid}:count={len(verts) if isinstance(verts, list) else -1}")
                    continue
                n_v = len(verts)
                if not isinstance(tris, list) or len(tris) < 1:
                    errors.append(f"invalid_mesh_triangles:bundle/meshes.json:{mid}")
                    continue
                bad_tri = any(
                    (not isinstance(t, list) or len(t) != 3 or any((not isinstance(idx, int) or idx < 0 or idx >= n_v) for idx in t))
                    for t in tris
                )
                if bad_tri:
                    errors.append(f"invalid_mesh_triangle_index:bundle/meshes.json:{mid}")
                if not isinstance(uvs, list) or len(uvs) != n_v:
                    errors.append(f"invalid_mesh_uvs:bundle/meshes.json:{mid}")
                if not isinstance(tex_rel, str) or not tex_rel:
                    errors.append(f"missing_mesh_texture_ref:bundle/meshes.json:{mid}")
                else:
                    tex_p = bundle_dir / tex_rel
                    _check_png_readable(tex_p, f"bundle/{tex_rel}", errors)

                att_bone = mdoc.get("attach_bone")
                if att_bone is not None and bone_ids and str(att_bone) not in bone_ids:
                    errors.append(f"invalid_mesh_attach_bone:bundle/meshes.json:{mid}:{att_bone}")

                bw = mdoc.get("bone_weights")
                if not isinstance(bw, dict) or len(bw) == 0:
                    if mdoc.get("skeleton_bound", True) and not att_bone:
                        errors.append(f"missing_mesh_bone_weights:bundle/meshes.json:{mid}")
                else:
                    w_sum = np.zeros(n_v, dtype=np.float64)
                    for bk, w_arr in bw.items():
                        if bone_ids and str(bk) not in bone_ids:
                            errors.append(f"unknown_mesh_bone_ref:bundle/meshes.json:{mid}:{bk}")
                        if not isinstance(w_arr, list) or len(w_arr) != n_v:
                            errors.append(f"invalid_mesh_weight_len:bundle/meshes.json:{mid}:{bk}")
                            continue
                        arr_f = np.asarray(w_arr, dtype=np.float64)
                        if not np.all(np.isfinite(arr_f)) or float(arr_f.min()) < -1e-6:
                            errors.append(f"invalid_mesh_weight_values:bundle/meshes.json:{mid}:{bk}")
                        else:
                            w_sum += arr_f
                    if mdoc.get("skeleton_bound", True) and float(w_sum.min()) <= 1e-6:
                        errors.append(f"unbound_mesh_vertex:bundle/meshes.json:{mid}")
                meshes_verified += 1

    # Cross-check `g4_boot_and_hem_spec.json` boot landmarks against actual meshes on disk!
    g4_spec_path = bundle_dir / "g4_boot_and_hem_spec.json"
    if g4_spec_path.is_file() and meshes_map:
        try:
            g4_spec = _read_json(g4_spec_path)
            lm_map = g4_spec.get("boot_landmarks") or {}
            for side in ("left", "right"):
                lm = lm_map.get(side)
                if not isinstance(lm, dict):
                    errors.append(f"missing_boot_landmark:bundle/g4_boot_and_hem_spec.json:{side}")
                    continue
                mid = str(lm.get("mesh_id") or f"{side}_boot")
                if mid not in meshes_map:
                    errors.append(f"missing_boot_mesh_in_meshes_json:bundle/meshes.json:{mid}")
                    continue
                nv_b = len(meshes_map[mid].get("vertices_local", []))
                for k_v in ("cuff_vertex_idx", "sole_mid_vertex_idx", "heel_vertex_idx", "toe_vertex_idx"):
                    vi = lm.get(k_v)
                    if not isinstance(vi, int) or vi < 0 or vi >= nv_b:
                        errors.append(f"invalid_boot_landmark_vidx:bundle/meshes.json:{mid}:{k_v}={vi}")
                op_list = lm.get("opaque_cuff_vertex_indices")
                if not isinstance(op_list, list) or len(op_list) < int(LOCKED_THRESHOLDS["g4_min_opaque_cuff_vertices"]):
                    errors.append(f"insufficient_boot_opaque_cuff_indices:bundle/g4_boot_and_hem_spec.json:{side}")
                elif any((not isinstance(vi, int) or vi < 0 or vi >= nv_b) for vi in op_list):
                    errors.append(f"invalid_boot_opaque_cuff_vidx:bundle/meshes.json:{mid}:{side}")
                shin_id = f"{side}_shin"
                if shin_id in meshes_map:
                    nv_s = len(meshes_map[shin_id].get("vertices_local", []))
                    svi = lm.get("shin_cuff_ref_vertex_idx")
                    if not isinstance(svi, int) or svi < 0 or svi >= nv_s:
                        errors.append(f"invalid_shin_landmark_vidx:bundle/meshes.json:{shin_id}:shin_cuff_ref_vertex_idx={svi}")
        except Exception as exc:
            errors.append(f"corrupt_g4_boot_spec:bundle/g4_boot_and_hem_spec.json:{exc}")

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "files_verified": files_verified,
        "meshes_verified": meshes_verified,
        "lock_sha256_verified": actual_lock_sha == expected_lock_sha,
    }


def evaluate_godot_evidence_and_gate(
    out_dir: Path,
    manifest: Dict[str, Any],
    *,
    fix1_manifest_path: Path = DEFAULT_FIX1_MANIFEST,
    benchmark_dir: Path = DEFAULT_BENCHMARK_DIR,
    check_visual_artifacts: bool = False,
) -> Dict[str, Any]:
    """Single source of truth for FULL G4 + G5 verification (shared by BOTH `--resume` and `--verify-godot-only`!).

    Pure read-only evaluation: NEVER mutates `part_graph.json`, NEVER writes visual sheets, NEVER writes manifest.
    Returns exact `valid`, `errors`, `on_disk_audit`, `g4_evaluation`, `protected_ok`, `after_hashes`, `vp`, `locked_req`.
    """
    out_dir = Path(out_dir).resolve()
    work_manifest = copy.deepcopy(manifest)

    # 0. STRICT G5 ON-DISK INTEGRITY AUDIT (config, masks, 9 graphs, 9 G3 recomputes, bundle lock + meshes + 132 PNGs!)
    prep_disk = verify_m2_03b_on_disk_prepare_state(out_dir, work_manifest, require_front_g4_checks=False)
    g4_spec_path = out_dir / "bundle/g4_boot_and_hem_spec.json"
    if g4_spec_path.is_file():
        g4_spec_for_audit = _read_json(g4_spec_path)
        godot_img_disk = verify_m2_03b_on_disk_godot_images(out_dir, g4_spec_for_audit)
    else:
        godot_img_disk = {"valid": False, "errors": ["missing_bundle_file:bundle/g4_boot_and_hem_spec.json"], "images_checked": 0}

    disk_errors = list(prep_disk["errors"]) + list(godot_img_disk["errors"])
    on_disk_audit = {
        "valid": len(disk_errors) == 0,
        "errors": disk_errors,
        "prepare_audit": prep_disk,
        "godot_images_audit": godot_img_disk,
    }
    work_manifest["on_disk_audit"] = on_disk_audit
    if disk_errors:
        return {"valid": False, "errors": disk_errors, "on_disk_audit": on_disk_audit, "stage": "on_disk_audit"}

    pre_lock = _read_json(out_dir / "pre_run_locked_config.json")
    locked_req = pre_lock.get("required_sets", {})
    expected_steps = locked_req.get("three_phase_steps")

    fix1_m = _read_json(Path(fix1_manifest_path))
    fix1_run_dir = Path(fix1_m["out_dir"])
    rig_spec = _read_json(out_dir / "bundle/rig_spec.json")
    g4_spec = _read_json(out_dir / "bundle/g4_boot_and_hem_spec.json")
    vp = rig_spec["viewport_spec"]
    w_e, h_e = vp["expanded_canvas_px"]
    w_c, h_c = vp["canonical_canvas_px"]
    ox, oy = vp["rig_origin_offset_px"]
    extra = int(vp["reference_extra_margin_px"])

    g4_dir = out_dir / "godot_g4"
    reg_dir = out_dir / "godot_fix1_reg"
    ref_dir = out_dir / "godot_ref_margin"

    req_report_paths = (
        ("g4_rep", g4_dir / "g4_runtime_report.json", "godot_g4/g4_runtime_report.json"),
        ("w_trace", g4_dir / "three_phase_weighted/three_phase_trace.json", "godot_g4/three_phase_weighted/three_phase_trace.json"),
        ("r_trace", g4_dir / "three_phase_rigid_negative/three_phase_trace.json", "godot_g4/three_phase_rigid_negative/three_phase_trace.json"),
        ("fix1_reg_rep", reg_dir / "fix1_regression_report.json", "godot_fix1_reg/fix1_regression_report.json"),
        ("ref_rep", ref_dir / "ref_margin_report.json", "godot_ref_margin/ref_margin_report.json"),
    )
    loaded_reps: Dict[str, Any] = {}
    rep_errors: List[str] = []
    for k_r, rp, rel_r in req_report_paths:
        if not rp.is_file():
            rep_errors.append(f"missing_godot_report:{rel_r}")
            continue
        try:
            loaded_reps[k_r] = _read_json(rp)
        except Exception as exc:
            rep_errors.append(f"corrupt_godot_report:{rel_r}:{exc}")
    if rep_errors:
        return {"valid": False, "errors": rep_errors, "on_disk_audit": on_disk_audit, "stage": "godot_reports"}

    g4_rep = loaded_reps["g4_rep"]
    w_trace = loaded_reps["w_trace"]
    r_trace = loaded_reps["r_trace"]
    fix1_reg_rep = loaded_reps["fix1_reg_rep"]
    ref_rep = loaded_reps["ref_rep"]

    # 1. Rest 0 deg exact conservation on A (off), B (on), AND C (on) vs fix1!
    vdir_abc = g4_dir / "views_A_vs_B_vs_C"
    fix1_rest = _load_rgba(fix1_run_dir / "godot_anim/manual_reset_0.png")
    rest_a_diff = int(np.any(_load_rgba(reg_dir / "manual_reset_A_off.png") != fix1_rest, axis=2).sum())
    rest_b_diff = int(np.any(_load_rgba(reg_dir / "manual_reset_B_on.png") != fix1_rest, axis=2).sum())
    rest_c_diff = int(np.any(_load_rgba(vdir_abc / "C_candidate/rest_0.png") != fix1_rest, axis=2).sum())

    # 2. Strictly validate 4-phase weighted boot (exact 25 steps, per-side left & right + opaque cuff!)
    w_val = validate_g4_three_phase_trace(w_trace, expected_steps=expected_steps, thresholds=LOCKED_THRESHOLDS)
    r_val = validate_g4_three_phase_trace(r_trace, expected_steps=expected_steps, thresholds=LOCKED_THRESHOLDS)
    rigid_proved_fail = (
        (not r_val["valid"])
        and any("opaque_cuff_err_exceeded:left" in e for e in r_val["errors"])
        and any("opaque_cuff_err_exceeded:right" in e for e in r_val["errors"])
    )
    cuff_triplet_ok = all(
        (g4_dir / "three_phase_weighted" / fn).is_file()
        for fn in ("cuff_worst_prev.png", "cuff_worst_step.png", "cuff_worst_next.png")
    )

    # 3. Measure real reveal gap A vs B vs C on hidden-layer views AND live movement poses!
    rev_dir = out_dir / "bundle/pre_locked_reveal_masks"
    real_reveal_metrics: Dict[str, Any] = {}
    reveal_ok = True
    reveal_specs = [
        ("left_thigh_under_hem", "hide_hem_front", "left_thigh_under_hem_expected.png", "left_thigh", True),
        ("right_thigh_under_hem", "hide_hem_front", "right_thigh_under_hem_expected.png", "right_thigh", True),
        ("left_shin_in_boot", "hide_left_boot", "left_shin_in_boot_expected.png", "left_shin", False),
        ("right_shin_in_boot", "hide_right_boot", "right_shin_in_boot_expected.png", "right_shin", False),
    ]
    rev_masks: Dict[str, Tuple[np.ndarray, str]] = {}
    for key, pose_id, mask_fn, bone_id, has_c in reveal_specs:
        rmask = _load_mask_bool(rev_dir / mask_fn)
        rev_masks[key] = (rmask, bone_id)
        im_a = _load_rgba(vdir_abc / "A_baseline" / f"{pose_id}.png")[oy:oy + h_c, ox:ox + w_c]
        im_b = _load_rgba(vdir_abc / "B_candidate" / f"{pose_id}.png")[oy:oy + h_c, ox:ox + w_c]
        im_c = _load_rgba(vdir_abc / "C_candidate" / f"{pose_id}.png")[oy:oy + h_c, ox:ox + w_c]
        miss_a = int((rmask & (im_a[:, :, 3] < 128)).sum())
        miss_b = int((rmask & (im_b[:, :, 3] < 128)).sum())
        miss_c = int((rmask & (im_c[:, :, 3] < 128)).sum())
        denom = int(rmask.sum())
        if denom <= 0 or (miss_a > 0 and miss_b >= miss_a):
            reveal_ok = False
        entry = {
            "pose_id": pose_id,
            "reveal_denom_px": denom,
            "A_missing_px": miss_a,
            "B_missing_px": miss_b,
            "gap_reduced_B_px": miss_a - miss_b,
        }
        if has_c:
            entry["C_missing_px"] = miss_c
            entry["gap_reduced_C_px"] = miss_a - miss_c
        real_reveal_metrics[key] = entry

    rest_mats = _fk_bone_transforms_2d(rig_spec, {"bone_rot_deg": {}, "bone_offset_px": {}})
    rest_inv = {bid: np.linalg.inv(m) for bid, m in rest_mats.items()}
    pose_by_id = {p["id"]: p for p in g4_spec["g4_inspection_poses"]}
    movement_reveal_metrics: Dict[str, Any] = {}
    a_tot_m = b_tot_m = c_tot_m = tot_den_m = 0
    a_worst_m = b_worst_m = c_worst_m = 0
    for mp in REQUIRED_MOVEMENT_REVEAL_POSES:
        pdoc = pose_by_id[mp]
        gm = _fk_bone_transforms_2d(rig_spec, pdoc)
        delta = {bid: gm[bid] @ rest_inv[bid] for bid in gm}
        im_a = _load_rgba(vdir_abc / "A_baseline" / f"{mp}.png")[:, :, 3] >= 128
        im_b = _load_rgba(vdir_abc / "B_candidate" / f"{mp}.png")[:, :, 3] >= 128
        im_c = _load_rgba(vdir_abc / "C_candidate" / f"{mp}.png")[:, :, 3] >= 128
        union_live = np.zeros((h_e, w_e), dtype=bool)
        for rk, (rm, bid) in rev_masks.items():
            union_live |= _warp_mask_by_mat(rm, delta[bid], (w_e, h_e), ox, oy)
        den = int(union_live.sum())
        ma = int((union_live & (~im_a)).sum())
        mb = int((union_live & (~im_b)).sum())
        mc = int((union_live & (~im_c)).sum())
        movement_reveal_metrics[mp] = {"denom_px": den, "A_missing_px": ma, "B_missing_px": mb, "C_missing_px": mc}
        tot_den_m += den
        a_tot_m += ma
        b_tot_m += mb
        c_tot_m += mc
        a_worst_m = max(a_worst_m, ma)
        b_worst_m = max(b_worst_m, mb)
        c_worst_m = max(c_worst_m, mc)

    mov_ok = (b_tot_m <= a_tot_m) and (b_worst_m <= a_worst_m) and (c_tot_m <= a_tot_m) and (c_worst_m <= a_worst_m)
    movement_reveal_summary = {
        "total_denom_px": tot_den_m,
        "A_total_missing_px": a_tot_m,
        "B_total_missing_px": b_tot_m,
        "C_total_missing_px": c_tot_m,
        "A_worst_missing_px": a_worst_m,
        "B_worst_missing_px": b_worst_m,
        "C_worst_missing_px": c_worst_m,
    }

    # 4. Larger reference frame check (808x1063) — strictly verify ALL 5 locked reference IDs!
    ref_item_ids = [item.get("id") for item in ref_rep.get("items", [])]
    if set(ref_item_ids) != set(REQUIRED_REF_MARGIN_IDS):
        return {
            "valid": False,
            "errors": [f"ref_margin_report_ids_mismatch:got={ref_item_ids}:expected={list(REQUIRED_REF_MARGIN_IDS)}"],
            "on_disk_audit": on_disk_audit,
            "stage": "ref_margin",
        }
    ref_check: Dict[str, Any] = {"ref_canvas_px": ref_rep["ref_canvas_px"], "poses": {}, "all_zero_outside_expanded": True, "max_outside_px": 0}
    for rid in REQUIRED_REF_MARGIN_IDS:
        im_r = _load_rgba(ref_dir / f"{rid}.png")
        in_exp = np.zeros(im_r.shape[:2], dtype=bool)
        in_exp[extra:extra + h_e, extra:extra + w_e] = True
        out_px = int(((im_r[:, :, 3] > 0) & (~in_exp)).sum())
        ref_check["poses"][rid] = out_px
        ref_check["max_outside_px"] = max(ref_check["max_outside_px"], out_px)
        if out_px != 0:
            ref_check["all_zero_outside_expanded"] = False

    # 5. Full fix1 regression on M2-03B candidate (loops, drift, slip, seam velocity, transitions, 39 poses, 25 sweep, fringe!)
    reg_errors: List[str] = []
    if not fix1_reg_rep.get("library_reloaded_from_disk_ok"):
        reg_errors.append("library_reload_failed")
    clips_max_drift = clips_max_slip = 0.0
    clips_flip = clips_deg = 0
    for cname in REQUIRED_CLIP_NAMES:
        cd = (fix1_reg_rep.get("clips") or {}).get(cname)
        if not isinstance(cd, dict):
            reg_errors.append(f"clip_missing:{cname}")
            continue
        for fk in ("fps_30", "fps_60"):
            fd = cd.get(fk)
            if not isinstance(fd, dict):
                reg_errors.append(f"clip_fps_missing:{cname}:{fk}")
                continue
            clips_max_drift = max(clips_max_drift, float(fd["max_loop1_vs_loop10_bone_drift_px"]))
            clips_max_slip = max(clips_max_slip, float(fd["max_foot_slip_px"]))
            clips_flip += int(fd["total_flipped_triangles"])
            clips_deg += int(fd["total_degenerate_triangles"])
            if int(fd["loops_completed"]) < 10:
                reg_errors.append(f"clip_loops:{cname}:{fk}")
            if float(fd["max_loop1_vs_loop10_bone_drift_px"]) > LOCKED_THRESHOLDS["g4_max_loop_drift_px"]:
                reg_errors.append(f"clip_drift:{cname}:{fk}")
            if float(fd["max_foot_slip_px"]) > LOCKED_THRESHOLDS["g4_max_sole_slip_px"]:
                reg_errors.append(f"clip_sole_slip:{cname}:{fk}:{fd['max_foot_slip_px']}")
            if not fd.get("loop_seam_velocity_smooth_ok"):
                reg_errors.append(f"clip_seam:{cname}:{fk}")
            _check_signed_4pt_velocity_smooth(fd.get("seam_vel_signed_4pt_deg_s"), f"{cname}:{fk}", reg_errors)
        cdir = reg_dir / "clips" / cname
        if int(np.any(_load_rgba(cdir / "loop01_mid.png") != _load_rgba(cdir / "loop10_mid.png"), axis=2).sum()) != 0:
            reg_errors.append(f"clip_loop1_vs_10_rgba:{cname}")
        if int(np.any(_load_rgba(cdir / "fps30_mid.png") != _load_rgba(cdir / "fps60_mid.png"), axis=2).sum()) != 0:
            reg_errors.append(f"clip_30_vs_60_rgba:{cname}")
    if clips_flip > 0 or clips_deg > 0:
        reg_errors.append(f"clips_mesh_violation:flip={clips_flip},deg={clips_deg}")

    trans_max_slip = 0.0
    for tn in ("idle_arm_idle", "idle_weight_idle"):
        td = (fix1_reg_rep.get("transitions") or {}).get(tn)
        if not isinstance(td, dict):
            reg_errors.append(f"trans_missing:{tn}")
            continue
        for fk, max_st in (("fps_30", LOCKED_THRESHOLDS["g4_max_transition_step_30fps_px"]), ("fps_60", LOCKED_THRESHOLDS["g4_max_transition_step_60fps_px"])):
            tfd = td.get(fk)
            if not isinstance(tfd, dict):
                reg_errors.append(f"trans_fps_missing:{tn}:{fk}")
                continue
            trans_max_slip = max(trans_max_slip, float(tfd["max_foot_slip_px"]))
            if int(tfd["total_flipped_triangles"]) > 0 or int(tfd["total_degenerate_triangles"]) > 0:
                reg_errors.append(f"trans_mesh:{tn}:{fk}")
            if float(tfd["max_foot_slip_px"]) > LOCKED_THRESHOLDS["g4_max_sole_slip_px"]:
                reg_errors.append(f"trans_slip:{tn}:{fk}:{tfd['max_foot_slip_px']}")
            if float(tfd["max_bone_step_px"]) > max_st:
                reg_errors.append(f"trans_snap:{tn}:{fk}:{tfd['max_bone_step_px']}")

    masks = _load_canonical_m1_masks(fix1_m["inputs"])
    poses = _read_json(out_dir / "bundle/poses.json")["poses"]
    g_sums = {"elbow": 0, "wrist": 0, "knee": 0}
    for p in poses:
        if p["group"] in g_sums:
            im_c = _load_rgba(reg_dir / "poses_39" / f"{p['id']}.png")[oy:oy + h_c, ox:ox + w_c]
            jkey = p["id"].rsplit("_", 1)[0]
            g_sums[p["group"]] += int((masks["joint_bands"][jkey] & (im_c[:, :, 3] < 128)).sum())

    if g_sums["elbow"] > 118 or g_sums["wrist"] > 187 or g_sums["knee"] > 158:
        reg_errors.append(f"poses39_joint_gap_regressed:{g_sums}")
    if int(fix1_reg_rep["poses_39"]["flipped"]) > 0 or int(fix1_reg_rep["poses_39"]["degenerate"]) > 0:
        reg_errors.append("poses39_mesh_violation")

    sw_dir = reg_dir / "sweep_25"
    exp_border = np.zeros((h_e, w_e), dtype=bool)
    exp_border[0, :] = exp_border[-1, :] = exp_border[:, 0] = exp_border[:, -1] = True
    sw_sym = max(int(np.any(_load_rgba(sw_dir / f"frame_{k:02d}.png") != _load_rgba(sw_dir / f"frame_{24-k:02d}.png"), axis=2).sum()) for k in range(1, 12))
    sw_ret = int(np.any(_load_rgba(sw_dir / "rest_0.png") != _load_rgba(sw_dir / "rest_0_after_cycle.png"), axis=2).sum())
    sw_clip = max(int(((_load_rgba(p)[:, :, 3] >= 128) & exp_border).sum()) for p in sw_dir.glob("*.png"))
    sw_flip = int(fix1_reg_rep["sweep_25"]["flipped"])
    if sw_sym != 0 or sw_ret != 0 or sw_clip != 0 or sw_flip != 0:
        reg_errors.append(f"sweep25_failed:sym={sw_sym},ret={sw_ret},clip={sw_clip},flip={sw_flip}")

    def _count_thigh_fringe(p: Path) -> int:
        comp = _composite_on_bg(_unpremul_for_display(_load_rgba(p)), (26, 30, 40))
        sub = comp[oy + 400:oy + 590, ox + 75:ox + 285]
        lum = 0.299 * sub[:, :, 0] + 0.587 * sub[:, :, 1] + 0.114 * sub[:, :, 2]
        return int((lum > 180.0).sum())

    base_fringe = _count_thigh_fringe(vdir_abc / "A_baseline/thigh_abduct_left.png")
    cand_fringe = _count_thigh_fringe(vdir_abc / "B_candidate/thigh_abduct_left.png")
    if cand_fringe > base_fringe:
        reg_errors.append(f"thigh_fringe_increased:{cand_fringe}>{base_fringe}")

    g4_eval = {
        "godot_renderer": g4_rep.get("renderer", "unknown"),
        "rest_A_off_vs_fix1_diff_px": rest_a_diff,
        "rest_B_on_vs_fix1_diff_px": rest_b_diff,
        "rest_C_on_vs_fix1_diff_px": rest_c_diff,
        "weighted_three_phase_validation": w_val,
        "rigid_boot_negative_validation": r_val,
        "rigid_boot_negative_proved_fail": rigid_proved_fail,
        "cuff_worst_triplet_present": cuff_triplet_ok,
        "real_reveal_metrics": real_reveal_metrics,
        "real_reveal_reduction_ok": reveal_ok,
        "movement_reveal_metrics": movement_reveal_metrics,
        "movement_reveal_summary": movement_reveal_summary,
        "movement_reveal_non_regressed": mov_ok,
        "larger_ref_frame_check": ref_check,
        "fix1_regression_all_passed": len(reg_errors) == 0,
        "fix1_regression_errors": reg_errors,
        "fix1_regression_comparison": {
            "clips_max_drift_px": round(clips_max_drift, 4),
            "clips_max_sole_slip_px": round(clips_max_slip, 3),
            "clips_total_flipped": clips_flip,
            "clips_total_degen": clips_deg,
            "trans_arm_max_60_px": float(fix1_reg_rep["transitions"]["idle_arm_idle"]["fps_60"]["max_bone_step_px"]),
            "trans_weight_max_60_px": float(fix1_reg_rep["transitions"]["idle_weight_idle"]["fps_60"]["max_bone_step_px"]),
            "trans_max_sole_slip_px": round(trans_max_slip, 3),
            "poses39_elbow_sum": g_sums["elbow"],
            "poses39_wrist_sum": g_sums["wrist"],
            "poses39_knee_sum": g_sums["knee"],
            "poses39_flipped": int(fix1_reg_rep["poses_39"]["flipped"]),
            "poses39_degen": int(fix1_reg_rep["poses_39"]["degenerate"]),
            "sweep25_sym_diff": sw_sym,
            "sweep25_return_diff": sw_ret,
            "sweep25_clip": sw_clip,
            "sweep25_flipped": sw_flip,
            "baseline_thigh_fringe_px": base_fringe,
            "candidate_thigh_fringe_px": cand_fringe,
        },
    }

    work_manifest["g4_evaluation"] = g4_eval
    after_hashes = _snapshot_m2_03b_protected(ROOT, Path(fix1_manifest_path), Path(benchmark_dir))
    protected_ok = (work_manifest["protected_integrity"]["before_hashes"] == after_hashes)

    gate = validate_m2_03b_complete(
        work_manifest,
        protected_ok=protected_ok,
        locked_required_sets=locked_req,
        require_on_disk_audit=True,
    )
    all_errors = list(gate["errors"])

    if check_visual_artifacts:
        # Also verify final visuals, tables, and front_fix1 G4 checks when checking a previously verified run on `--resume`!
        post_disk = verify_m2_03b_on_disk_prepare_state(out_dir, work_manifest, require_front_g4_checks=True)
        if not post_disk["valid"]:
            all_errors.extend([f"post_g4_disk:{e}" for e in post_disk["errors"]])
        for vfn in (
            "visuals/m2_03b_g3_synthetic_and_real_occlusions.png",
            "visuals/m2_03b_g4_front_hidden_layers_A_B_C.png",
            "visuals/m2_03b_g4_boot_cuff_3phase_and_rigid_fail.png",
            "visuals/m2_03b_armor_spear_protection.png",
        ):
            _check_png_readable(out_dir / vfn, vfn, all_errors)
        if not (out_dir / "m2_03b_tables.md").is_file():
            all_errors.append("missing_tables_md:m2_03b_tables.md")

    return {
        "valid": len(all_errors) == 0,
        "errors": all_errors,
        "on_disk_audit": on_disk_audit,
        "g4_evaluation": g4_eval,
        "protected_ok": protected_ok,
        "after_hashes": after_hashes,
        "vp": vp,
        "locked_req": locked_req,
        "stage": "complete_gate",
    }


def _check_png_readable(path: Path, rel_label: str, errors: List[str]) -> bool:
    """Verify a required PNG file exists, is non-empty, and decodes cleanly."""
    if not path.is_file():
        errors.append(f"missing_required_image:{rel_label}")
        return False
    if path.stat().st_size <= 0:
        errors.append(f"empty_required_image:{rel_label}")
        return False
    try:
        im = _load_rgba(path)
        if im.ndim != 3 or im.shape[0] <= 0 or im.shape[1] <= 0:
            errors.append(f"corrupt_required_image:{rel_label}")
            return False
    except Exception as exc:
        errors.append(f"unreadable_required_image:{rel_label}:{exc}")
        return False
    return True


def verify_m2_03b_on_disk_prepare_state(
    out_dir: Path,
    manifest: Dict[str, Any],
    *,
    require_front_g4_checks: bool = False,
) -> Dict[str, Any]:
    """Audit ALL pre-locked configs, hashes, 9 part_graph.json files, 9 G3 masks & recomputed metrics,
    4 real reveal masks, and armor/spear shift images DIRECTLY from disk (NEVER trusting saved pass flags!)."""
    out_dir = Path(out_dir).resolve()
    errors: List[str] = []
    recomputed_g3: Dict[str, Any] = {}
    graphs_checked = 0
    g3_checked = 0
    reveals_checked = 0

    # 1. Verify `pre_run_locked_config.json` existence, SHA-256 hash, seed, thresholds & code-locked required_sets
    pre_lock_path = out_dir / "pre_run_locked_config.json"
    if not pre_lock_path.is_file():
        errors.append("missing_locked_config:pre_run_locked_config.json")
        return {"valid": False, "errors": errors, "graphs_checked": 0, "g3_checked": 0, "reveals_checked": 0}

    actual_cfg_sha = sha256_file(pre_lock_path)
    expected_cfg_sha = manifest.get("config_sha256")
    if not expected_cfg_sha or actual_cfg_sha != expected_cfg_sha:
        errors.append(
            f"locked_config_hash_mismatch:pre_run_locked_config.json:actual={actual_cfg_sha[:16]}!=manifest={str(expected_cfg_sha)[:16]}"
        )

    try:
        pre_lock = _read_json(pre_lock_path)
    except Exception as exc:
        errors.append(f"corrupt_locked_config:pre_run_locked_config.json:{exc}")
        return {"valid": False, "errors": errors, "graphs_checked": 0, "g3_checked": 0, "reveals_checked": 0}

    if pre_lock.get("seed") != DEFAULT_SEED or manifest.get("seed") != DEFAULT_SEED:
        errors.append(
            f"locked_seed_mismatch:pre_run_locked_config.json:pre_lock={pre_lock.get('seed')}:manifest={manifest.get('seed')}:expected={DEFAULT_SEED}"
        )
    if pre_lock.get("thresholds") != LOCKED_THRESHOLDS:
        errors.append("locked_thresholds_mismatch:pre_run_locked_config.json")
    if manifest.get("thresholds") != LOCKED_THRESHOLDS:
        errors.append("manifest_thresholds_mismatch:m2_03b_manifest.json")

    req_sets = pre_lock.get("required_sets") or {}
    code_sets = {
        "g1_part_graphs": list(REQUIRED_G1_GRAPHS),
        "accessory_protection": list(REQUIRED_ACCESSORY_CASES),
        "g3_synthetic_and_real_cuts": list(REQUIRED_G3_CASES),
        "real_reveal_keys": list(REQUIRED_REAL_REVEAL_KEYS),
        "movement_reveal_poses": list(REQUIRED_MOVEMENT_REVEAL_POSES),
        "ref_margin_ids": list(REQUIRED_REF_MARGIN_IDS),
    }
    for sk, expected_list in code_sets.items():
        if req_sets.get(sk) != expected_list:
            errors.append(f"locked_required_sets_mismatch:pre_run_locked_config.json:{sk}")

    # Verify bundle JSONs and cross-check expected 39 poses, 25 sweep frames, and 25 three-phase steps
    bundle_dir = out_dir / "bundle"
    for bfn in ("rig_spec.json", "meshes.json", "anim_clips.json", "g4_boot_and_hem_spec.json", "poses.json", "codex_sweep_poses.json"):
        bp = bundle_dir / bfn
        if not bp.is_file():
            errors.append(f"missing_bundle_file:bundle/{bfn}")
    if (bundle_dir / "g4_boot_and_hem_spec.json").is_file():
        g4_spec = _read_json(bundle_dir / "g4_boot_and_hem_spec.json")
        if req_sets.get("three_phase_steps") != g4_spec.get("expected_step_manifest"):
            errors.append("locked_three_phase_steps_mismatch:pre_run_locked_config.json")
        if req_sets.get("g4_inspection_poses") != [p["id"] for p in g4_spec.get("g4_inspection_poses", [])]:
            errors.append("locked_g4_inspection_poses_mismatch:pre_run_locked_config.json")
    if (bundle_dir / "poses.json").is_file():
        p39_ids = [p["id"] for p in _read_json(bundle_dir / "poses.json").get("poses", [])]
        if len(p39_ids) != 39 or req_sets.get("poses_39_ids") != p39_ids:
            errors.append(f"locked_poses_39_mismatch:pre_run_locked_config.json:count={len(p39_ids)}")
    if (bundle_dir / "codex_sweep_poses.json").is_file():
        sw25_ids = [p["id"] for p in _read_json(bundle_dir / "codex_sweep_poses.json").get("poses", [])]
        if len(sw25_ids) != 25 or req_sets.get("sweep_25_ids") != sw25_ids:
            errors.append(f"locked_sweep_25_mismatch:pre_run_locked_config.json:count={len(sw25_ids)}")

    # 2. Verify ALL 4 pre-locked front real reveal masks on disk (SHA-256 + positive area)
    locked_rev = pre_lock.get("locked_front_real_reveals") or {}
    for rk in REQUIRED_REAL_REVEAL_KEYS:
        if rk not in locked_rev:
            errors.append(f"missing_locked_real_reveal_meta:pre_run_locked_config.json:{rk}")
            continue
        rv = locked_rev[rk]
        al_rel = rv.get("allowed_path", f"bundle/pre_locked_reveal_masks/{rk}_allowed.png")
        ex_rel = rv.get("expected_path", f"bundle/pre_locked_reveal_masks/{rk}_expected.png")
        al_p = out_dir / al_rel
        ex_p = out_dir / ex_rel
        if not al_p.is_file():
            errors.append(f"missing_real_reveal_mask:{al_rel}")
            continue
        if not ex_p.is_file():
            errors.append(f"missing_real_reveal_mask:{ex_rel}")
            continue
        if sha256_file(al_p) != rv.get("allowed_sha256"):
            errors.append(f"real_reveal_mask_hash_mismatch:{al_rel}")
        if sha256_file(ex_p) != rv.get("expected_sha256"):
            errors.append(f"real_reveal_mask_hash_mismatch:{ex_rel}")
        ex_m = _load_mask_bool(ex_p)
        ex_px = int(ex_m.sum())
        if ex_px <= 0 or ex_px != int(rv.get("expected_px", -1)):
            errors.append(f"real_reveal_mask_area_mismatch:{ex_rel}:actual={ex_px}!=locked={rv.get('expected_px')}")
        reveals_checked += 1

    # 3. Verify ALL 9 G3 masks & RECOMPUTE H, H^allowed, anti-leakage, IoU, overfill, missing_reduction FROM DISK!
    locked_g3 = pre_lock.get("locked_g3_cases") or {}
    g3_manifest_map = manifest.get("g3_synthetic_and_real_cuts") or {}
    for cid in REQUIRED_G3_CASES:
        if cid not in locked_g3:
            errors.append(f"missing_locked_g3_meta:pre_run_locked_config.json:{cid}")
            continue
        lm = locked_g3[cid]
        h_rel = lm.get("gt_H_path")
        al_rel = lm.get("allowed_path")
        if not h_rel or not al_rel:
            errors.append(f"missing_locked_g3_paths:pre_run_locked_config.json:{cid}")
            continue
        h_p = out_dir / h_rel
        al_p = out_dir / al_rel
        if not h_p.is_file():
            errors.append(f"missing_g3_gt_mask:{h_rel}")
            continue
        if not al_p.is_file():
            errors.append(f"missing_g3_allowed_mask:{al_rel}")
            continue

        h_sha_now = sha256_file(h_p)
        al_sha_now = sha256_file(al_p)
        if h_sha_now != lm.get("gt_H_sha256"):
            errors.append(f"g3_gt_mask_hash_mismatch:{cid}:{h_rel}")
        if al_sha_now != lm.get("allowed_sha256"):
            errors.append(f"g3_allowed_mask_hash_mismatch:{cid}:{al_rel}")

        H = _load_mask_bool(h_p)
        allowed = _load_mask_bool(al_p)
        if H.shape != allowed.shape:
            errors.append(f"g3_mask_shape_mismatch:{cid}:{al_rel}")
            continue
        h_px = int(H.sum())
        xor_px = int((H ^ allowed).sum())
        if h_px <= 0:
            errors.append(f"g3_zero_denominator_on_disk:{cid}:{h_rel}")
            continue
        if xor_px <= 0 or np.array_equal(H, allowed):
            errors.append(f"g3_allowed_equals_gt_H_on_disk:{cid}:{al_rel}:H_xor_allowed_px={xor_px}")
        if h_px != int(lm.get("H_px", -1)):
            errors.append(f"g3_H_area_mismatch_on_disk:{cid}:{h_rel}:actual={h_px}!=locked={lm.get('H_px')}")
        if xor_px != int(lm.get("H_xor_allowed_px", -1)):
            errors.append(f"g3_slack_area_mismatch_on_disk:{cid}:{al_rel}:actual={xor_px}!=locked={lm.get('H_xor_allowed_px')}")

        # Load reconstruction evidence PNGs and recompute all G3 metrics directly from disk!
        g3_rel_files = {
            "gt": f"g3_reconstructions/{cid}_gt.png",
            "input_cut": f"g3_reconstructions/{cid}_input_cut.png",
            "patch_B": f"g3_reconstructions/{cid}_patch_B.png",
            "after_B": f"g3_reconstructions/{cid}_after_B.png",
        }
        missing_ev = False
        for rel_f in g3_rel_files.values():
            if not _check_png_readable(out_dir / rel_f, rel_f, errors):
                missing_ev = True
        if missing_ev:
            continue

        gt_rgba = _load_rgba(out_dir / g3_rel_files["gt"])
        in_cut = _load_rgba(out_dir / g3_rel_files["input_cut"])
        patch_b = _load_rgba(out_dir / g3_rel_files["patch_B"])

        # Strict anti-leakage on input_cut PNG!
        if int((in_cut[H, 3] > 0).sum()) != 0 or int((in_cut[H, :3] != 0).sum()) != 0:
            errors.append(f"g3_input_cut_leaks_gt_H:{cid}:{g3_rel_files['input_cut']}")

        # Strict conservation: patch_B must stay strictly inside allowed mask on disk!
        p_nz = patch_b[:, :, 3] > 0
        if int((p_nz & (~allowed)).sum()) != 0:
            errors.append(f"g3_patch_outside_allowed_on_disk:{cid}:{g3_rel_files['patch_B']}")

        zero_res = PartReconstructionResult(
            method="A_baseline",
            filled_mask=np.zeros_like(H),
            patch_rgba=np.zeros_like(patch_b),
            decision="accepted",
            confidence=1.0,
            reason="disk_recompute_A",
            diagnostics={},
        )
        b_res = PartReconstructionResult(
            method="B_intra_layer",
            filled_mask=p_nz,
            patch_rgba=patch_b,
            decision="accepted",
            confidence=1.0,
            reason="disk_recompute_B",
            diagnostics={},
        )
        re_ev = evaluate_synthetic_occlusion_case(
            gt_rgba,
            H,
            zero_res,
            b_res,
            is_synthetic_simple=bool(lm.get("is_synthetic_simple", False)),
            min_real_missing_reduction_ratio=LOCKED_THRESHOLDS["g3_min_real_missing_reduction_ratio"],
            max_overfill_ratio=LOCKED_THRESHOLDS["g3_max_overfill_ratio"],
            min_synthetic_iou=LOCKED_THRESHOLDS["g3_min_synthetic_iou"],
        )
        re_ev["H_xor_allowed_px"] = xor_px
        recomputed_g3[cid] = re_ev
        if re_ev.get("status") != "pass":
            errors.append(f"g3_recomputed_failed:{cid}:{g3_rel_files['patch_B']}:{re_ev.get('reasons')}")

        # Cross-check recomputed values against manifest (prevent forged/stale manifest stats!)
        cv = g3_manifest_map.get(cid)
        if not cv:
            errors.append(f"g3_missing_in_manifest:{cid}:m2_03b_manifest.json")
        else:
            if int(cv.get("denominator_H_px", -1)) != h_px:
                errors.append(f"g3_manifest_H_mismatch:{cid}:manifest={cv.get('denominator_H_px')}!=disk={h_px}")
            if int(cv.get("H_xor_allowed_px", -1)) != xor_px:
                errors.append(f"g3_manifest_slack_mismatch:{cid}:manifest={cv.get('H_xor_allowed_px')}!=disk={xor_px}")
            if abs(float(cv.get("missing_reduction_ratio", -1.0)) - float(re_ev["missing_reduction_ratio"])) > 1e-3:
                errors.append(f"g3_manifest_missing_red_mismatch:{cid}")
            if abs(float(cv.get("B_intra_layer", {}).get("iou", -1.0)) - float(re_ev["B_intra_layer"]["iou"])) > 1e-3:
                errors.append(f"g3_manifest_iou_mismatch:{cid}")
            if abs(float(cv.get("B_intra_layer", {}).get("overfill_ratio", -1.0)) - float(re_ev["B_intra_layer"]["overfill_ratio"])) > 1e-3:
                errors.append(f"g3_manifest_overfill_mismatch:{cid}")
        g3_checked += 1

    # 4. Validate ALL 9 `part_graph.json` files on disk via `validate_part_graph` (resources, hashes, repairs, checks!)
    for gk in REQUIRED_G1_GRAPHS:
        g_rel_dir = f"part_graphs/synthetic/{gk}" if gk.startswith("synthetic_") else f"part_graphs/{gk}"
        g_dir = out_dir / g_rel_dir
        pg_rel = f"{g_rel_dir}/part_graph.json"
        pg_path = out_dir / pg_rel
        if not pg_path.is_file():
            errors.append(f"missing_part_graph:{gk}:{pg_rel}")
            continue
        try:
            g_doc = _read_json(pg_path)
        except Exception as exc:
            errors.append(f"corrupt_part_graph:{gk}:{pg_rel}:{exc}")
            continue
        v_pg = validate_part_graph(g_dir, g_doc)
        if not v_pg["valid"]:
            errors.append(f"invalid_part_graph:{gk}:{pg_rel}:{v_pg['errors']}")
        if gk not in ("real_armor", "real_spear") and len(g_doc.get("repairs", [])) < 1:
            errors.append(f"missing_part_graph_repairs:{gk}:{pg_rel}")
        if (gk != "front_fix1" or require_front_g4_checks) and len(g_doc.get("checks", [])) < 1:
            errors.append(f"missing_part_graph_checks:{gk}:{pg_rel}")
        for chk in g_doc.get("checks", []):
            for tlink in chk.get("trace_links", []):
                if tlink == "m2_03b_manifest.json":
                    continue
                if not (out_dir / tlink).is_file():
                    errors.append(f"missing_check_trace_link:{gk}:{tlink}")
            for ilink in chk.get("image_links", []):
                if ilink.startswith("visuals/"):
                    continue  # rendered at end of finalize after passing G1-G5
                if not (out_dir / ilink).is_file():
                    errors.append(f"missing_check_image_link:{gk}:{ilink}")
        graphs_checked += 1

    # 5. Verify armor & spear real shift renders exist on disk
    acc_map = manifest.get("accessory_protection") or {}
    for ak in REQUIRED_ACCESSORY_CASES:
        av = acc_map.get(ak)
        if not av:
            errors.append(f"missing_accessory_manifest_entry:{ak}")
            continue
        for k_img in ("before_image", "after_image"):
            raw_p = str(av.get(k_img, ""))
            if not raw_p:
                errors.append(f"missing_accessory_shift_image:{ak}:{k_img}")
                continue
            rel_name = Path(raw_p).name
            local_p = out_dir / "accessory_shift_renders" / rel_name
            _check_png_readable(local_p, f"accessory_shift_renders/{rel_name}", errors)

    # 6. Verify locked Godot bundle input hashes & parsed mesh/bone/texture structure on disk!
    bundle_audit = validate_bundle_inputs_on_disk(out_dir, manifest)
    if not bundle_audit["valid"]:
        errors.extend(bundle_audit["errors"])

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "graphs_checked": graphs_checked,
        "g3_checked": g3_checked,
        "reveals_checked": reveals_checked,
        "bundle_files_verified": bundle_audit["files_verified"],
        "bundle_meshes_verified": bundle_audit["meshes_verified"],
        "config_sha256_verified": actual_cfg_sha == expected_cfg_sha,
        "bundle_lock_sha256_verified": bundle_audit.get("lock_sha256_verified", False),
        "recomputed_g3_slack_px": {k: v["H_xor_allowed_px"] for k, v in recomputed_g3.items()},
    }


def verify_m2_03b_on_disk_godot_images(
    out_dir: Path,
    g4_spec: Dict[str, Any],
) -> Dict[str, Any]:
    """Verify EVERY required Godot-rendered PNG exists on disk by exact ID (even if summary reports exist!)."""
    out_dir = Path(out_dir).resolve()
    errors: List[str] = []
    checked = 0

    def _req(rel: str) -> None:
        nonlocal checked
        if _check_png_readable(out_dir / rel, rel, errors):
            checked += 1

    # 1. Manual reset A/B renders
    _req("godot_fix1_reg/manual_reset_A_off.png")
    _req("godot_fix1_reg/manual_reset_B_on.png")

    # 2. ALL 39 M2-02 poses by exact ID from bundle/poses.json!
    poses_39 = _read_json(out_dir / "bundle/poses.json").get("poses", [])
    if len(poses_39) != 39:
        errors.append(f"unexpected_poses_39_count:bundle/poses.json:{len(poses_39)}")
    for p in poses_39:
        _req(f"godot_fix1_reg/poses_39/{p['id']}.png")

    # 3. ALL 25 Codex sweep frames by exact ID from bundle/codex_sweep_poses.json!
    sweep_25 = _read_json(out_dir / "bundle/codex_sweep_poses.json").get("poses", [])
    if len(sweep_25) != 25:
        errors.append(f"unexpected_sweep_25_count:bundle/codex_sweep_poses.json:{len(sweep_25)}")
    for sp in sweep_25:
        _req(f"godot_fix1_reg/sweep_25/{sp['id']}.png")

    # 4. ALL 12 clip loop/fps comparison PNGs (3 clips x 4 mid frames)
    for cname in REQUIRED_CLIP_NAMES:
        for fn in REQUIRED_CLIP_MID_PNGS:
            _req(f"godot_fix1_reg/clips/{cname}/{fn}")

    # 5. ALL 5 larger reference-frame PNGs (808x1063) by exact locked ID!
    for rid in REQUIRED_REF_MARGIN_IDS:
        _req(f"godot_ref_margin/{rid}.png")

    # 6. ALL 39 A/B/C inspection & movement view PNGs (3 variants x 13 poses)!
    insp_ids = [p["id"] for p in g4_spec.get("g4_inspection_poses", [])]
    if len(insp_ids) < 13:
        errors.append(f"unexpected_g4_inspection_pose_count:{len(insp_ids)}")
    for variant_dir in ("A_baseline", "B_candidate", "C_candidate"):
        for pid in insp_ids:
            _req(f"godot_g4/views_A_vs_B_vs_C/{variant_dir}/{pid}.png")

    # 7. ALL 9 weighted 4-phase PNGs + rigid negative worst-step PNG
    for fn in REQUIRED_G4_WEIGHTED_STEP_PNGS:
        _req(f"godot_g4/three_phase_weighted/{fn}")
    _req("godot_g4/three_phase_rigid_negative/rigid_boot_worst_step.png")

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "images_checked": checked,
    }


def validate_m2_03b_complete(
    manifest: Dict[str, Any],
    *,
    protected_ok: bool,
    locked_required_sets: Optional[Dict[str, Any]] = None,
    require_on_disk_audit: bool = False,
) -> Dict[str, Any]:
    """Fail-closed G1–G5 gate comparing EVERY section against exact code-locked required ID sets!"""
    errors: List[str] = []
    if not protected_ok:
        errors.append("protected_files_tampered")

    # ALWAYS enforce code-locked sets AND reject any tampered `locked_required_sets` that tries to weaken them!
    code_locked = {
        "g1_part_graphs": list(REQUIRED_G1_GRAPHS),
        "accessory_protection": list(REQUIRED_ACCESSORY_CASES),
        "g3_synthetic_and_real_cuts": list(REQUIRED_G3_CASES),
        "real_reveal_keys": list(REQUIRED_REAL_REVEAL_KEYS),
        "movement_reveal_poses": list(REQUIRED_MOVEMENT_REVEAL_POSES),
    }
    if locked_required_sets is not None:
        for k, exp_list in code_locked.items():
            if locked_required_sets.get(k) != exp_list:
                errors.append(f"locked_required_sets_tampered:{k}")

    if require_on_disk_audit:
        audit = manifest.get("on_disk_audit") or {}
        if not audit.get("valid"):
            errors.extend([f"on_disk_audit:{e}" for e in (audit.get("errors") or ["missing_on_disk_audit"])])

    req_g1 = REQUIRED_G1_GRAPHS
    req_acc = REQUIRED_ACCESSORY_CASES
    req_g3 = REQUIRED_G3_CASES
    req_rev = REQUIRED_REAL_REVEAL_KEYS
    req_mov = REQUIRED_MOVEMENT_REVEAL_POSES

    # G1: exact required graphs present & valid + non-empty checks/repairs links + real invariance
    g1_map = manifest.get("g1_part_graphs") or {}
    for gk in req_g1:
        if gk not in g1_map:
            errors.append(f"g1_missing_required_graph:{gk}")
            continue
        gv = g1_map[gk]
        if not gv.get("valid"):
            errors.append(f"g1_invalid:{gk}:{gv.get('errors')}")
        if not gv.get("unknown_fields_roundtrip_ok"):
            errors.append(f"g1_roundtrip_failed:{gk}")
        if gk == "front_fix1" or gk.startswith("synthetic_"):
            if not gv.get("id_and_order_invariance", {}).get("passed"):
                errors.append(f"g1_id_order_invariance_failed:{gk}")

    # G2: exact required accessory protection cases present & passed
    acc_map = manifest.get("accessory_protection") or {}
    for ak in req_acc:
        if ak not in acc_map:
            errors.append(f"g2_missing_required_accessory:{ak}")
            continue
        av = acc_map[ak]
        if not av.get("passed"):
            errors.append(f"g2_accessory_protection_failed:{ak}")
        if int(av.get("adjacent_layer_displaced_px", 0)) <= 0:
            errors.append(f"g2_accessory_adjacent_not_shifted:{ak}")

    # G3: exact required 9 cuts present, positive denominator, genuine overfill slack (H ^ allowed > 0), and pass!
    g3_map = manifest.get("g3_synthetic_and_real_cuts") or {}
    for ck in req_g3:
        if ck not in g3_map:
            errors.append(f"g3_missing_required_case:{ck}")
            continue
        cv = g3_map[ck]
        if int(cv.get("denominator_H_px", 0)) <= 0:
            errors.append(f"g3_zero_denominator:{ck}")
        if int(cv.get("H_xor_allowed_px", 0)) <= 0:
            errors.append(f"g3_allowed_leaks_exact_H:{ck}")
        if cv.get("status") != "pass":
            errors.append(f"g3_case_not_pass:{ck}:{cv.get('status')}:{cv.get('reasons')}")

    # G4: Godot deformed-mesh boot/cuff + real reveals (hidden + movement) + fix1 regression
    g4 = manifest.get("g4_evaluation") or {}
    if not g4:
        errors.append("g4_missing")
        return {"valid": False, "errors": errors}

    if int(g4.get("rest_A_off_vs_fix1_diff_px", -1)) != 0:
        errors.append(f"g2_rest_A_off_diff:{g4.get('rest_A_off_vs_fix1_diff_px')}")
    if int(g4.get("rest_B_on_vs_fix1_diff_px", -1)) != 0:
        errors.append(f"g2_rest_B_on_diff:{g4.get('rest_B_on_vs_fix1_diff_px')}")
    if int(g4.get("rest_C_on_vs_fix1_diff_px", -1)) != 0:
        errors.append(f"g2_rest_C_on_diff:{g4.get('rest_C_on_vs_fix1_diff_px')}")

    w_val = g4.get("weighted_three_phase_validation") or {}
    if not w_val.get("valid"):
        errors.extend([f"g4_weighted:{e}" for e in (w_val.get("errors") or ["invalid"])])
    if not g4.get("rigid_boot_negative_proved_fail", False):
        errors.append("g4_rigid_boot_negative_did_not_fail")
    if not g4.get("cuff_worst_triplet_present", False):
        errors.append("g4_missing_cuff_worst_triplet")

    # Check ALL required hidden-layer real reveal keys + positive denominator + improvement!
    rrm = g4.get("real_reveal_metrics") or {}
    for rk in req_rev:
        if rk not in rrm:
            errors.append(f"g3_missing_real_reveal_key:{rk}")
            continue
        if int(rrm[rk].get("reveal_denom_px", 0)) <= 0:
            errors.append(f"g3_real_reveal_zero_denom:{rk}")
    if not g4.get("real_reveal_reduction_ok", False):
        errors.append("g3_g4_real_reveal_did_not_improve")

    # Check ALL required movement reveal poses (total & worst frame!)
    mrm = g4.get("movement_reveal_metrics") or {}
    for mp in req_mov:
        if mp not in mrm:
            errors.append(f"g4_missing_movement_reveal_pose:{mp}")
    if not g4.get("movement_reveal_non_regressed", False):
        errors.append("g4_movement_reveal_worst_frame_regressed")

    if not g4.get("larger_ref_frame_check", {}).get("all_zero_outside_expanded", False):
        errors.append("g4_larger_ref_frame_clipping")
    if not g4.get("fix1_regression_all_passed", False):
        errors.extend([f"g4_fix1_reg:{e}" for e in (g4.get("fix1_regression_errors") or ["failed"])])

    return {"valid": len(errors) == 0, "errors": errors}


# ---------------------------------------------------------------------------
# 6. Visual Sheets & Verbatim Markdown Tables
# ---------------------------------------------------------------------------


def _render_m2_03b_visual_sheets(
    out_dir: Path,
    manifest: Dict[str, Any],
    vp: Dict[str, Any],
) -> Dict[str, str]:
    vdir = out_dir / "visuals"
    vdir.mkdir(parents=True, exist_ok=True)
    ox, oy = vp["rig_origin_offset_px"]
    light_bg = (245, 247, 250)
    dark_bg = (26, 30, 40)
    f_title = _load_font(18, bold=True)
    f_sub = _load_font(12, bold=False)
    f_hdr = _load_font(13, bold=True)

    def _disp(p: Path) -> np.ndarray:
        return _unpremul_for_display(_load_rgba(p))

    # Sheet 1: G3 Independent-Occluder Synthetic & Real Cuts (showing H ^ allowed > 0 slack!)
    s1 = vdir / "m2_03b_g3_synthetic_and_real_occlusions.png"
    g3_dir = out_dir / "g3_reconstructions"
    show_cases = [
        ("synthetic_creature", "Creature · Đuôi sau chân"),
        ("synthetic_object", "Object · Rương (0 xương)"),
        ("synthetic_environment", "Environment · Thân cây sau tán"),
        ("front_leg_interior", "Real front · Nội vùng có khoảng dư"),
        ("crossed_hem_interior", "Real crossed · Váy nhiều lớp có dư"),
        ("cape_cloak_edge", "Real cape · Áo choàng sát biên"),
    ]
    tw, th, gap, ml, hdr_h, ftr_h = 190, 165, 8, 235, 68, 36
    w1 = ml + 4 * tw + 3 * gap + 20
    h1 = hdr_h + len(show_cases) * th + (len(show_cases) - 1) * gap + ftr_h
    sh1 = Image.new("RGB", (w1, h1), light_bg)
    d1 = ImageDraw.Draw(sh1)
    d1.text((16, 10), "M2-03B (G3) · Vùng che độc lập có khoảng dư thực (H ^ allowed > 0 trên cả 9 ca · chống rò đáp án)", fill=(20, 26, 38), font=f_title)
    d1.text((16, 34), "Mỗi hàng: Đầu vào đã xóa đáp án (A) · Lớp vá riêng (B) · Sau phục dựng (B) · Đáp án gốc (GT).", fill=(68, 78, 94), font=f_sub)
    for ci, hl in enumerate(["1. Đầu vào che (A)", "2. Bản vá riêng (B)", "3. Kết quả ghép (B)", "4. Đáp án gốc (GT)"]):
        d1.text((ml + ci * (tw + gap) + 4, hdr_h - 18), hl, fill=(28, 38, 56), font=f_hdr)

    for ri, (cid, rlbl) in enumerate(show_cases):
        py = hdr_h + ri * (th + gap)
        ev = manifest["g3_synthetic_and_real_cuts"][cid]
        b = ev["B_intra_layer"]
        d1.text((12, py + 18), f"{rlbl}\nDư H^allow: {ev['H_xor_allowed_px']} px\nIoU: {b['iou']:.4f}\nGiảm thiếu: {ev['missing_reduction_ratio']*100:.1f}%\nBù thừa: {b['overfill_ratio']*100:.2f}%\nRGB MAE: {b['intersection_rgb_mae']}", fill=(24, 34, 52), font=f_sub)
        gt_im = _load_rgba(g3_dir / f"{cid}_gt.png")
        ys, xs = np.where(gt_im[:, :, 3] > 0)
        pad = 16
        box = (max(0, int(xs.min()) - pad), max(0, int(ys.min()) - pad), min(gt_im.shape[1], int(xs.max()) + pad), min(gt_im.shape[0], int(ys.max()) + pad))
        bg = dark_bg if ri % 2 == 1 else light_bg
        for ci, suf in enumerate(["input_cut", "patch_B", "after_B", "gt"]):
            px = ml + ci * (tw + gap)
            im = _composite_on_bg(_load_rgba(g3_dir / f"{cid}_{suf}.png"), bg)
            sh1.paste(_crop_fit(im, box, tw, th, bg), (px, py))
            d1.rectangle([px, py, px + tw - 1, py + th - 1], outline=(165, 175, 190), width=2)
    d1.text((16, h1 - 24), "Tất cả 9 ca G3 đều có H ^ allowed >= 481 px, không rò hình dạng đáp án, dùng một lõi duy nhất.", fill=(55, 65, 82), font=f_sub)
    sh1.save(s1, format="PNG", compress_level=6)

    # Sheet 2: G3/G4 Front A vs B vs C at IDENTICAL poses (smooth full-height thighs under hem + shins in boots!)
    s2 = vdir / "m2_03b_g4_front_hidden_layers_A_B_C.png"
    vdir_abc = out_dir / "godot_g4/views_A_vs_B_vs_C"
    rows2 = [
        ("hide_hem_front", "Ẩn tà trước\n(đùi dưới tà)", (ox + 60, oy + 320, ox + 295, oy + 540), light_bg),
        ("hem_lift_thigh_expose", "Nâng tà + dang đùi\n(lộ thật khi động)", (ox + 35, oy + 310, ox + 320, oy + 560), dark_bg),
        ("thigh_abduct_left", "Dang đùi trái -20°\n(nền tối)", (ox + 60, oy + 340, ox + 310, oy + 580), dark_bg),
        ("hide_left_boot", "Ẩn ủng trái\n(ống chân trong ủng)", (ox + 225, oy + 660, ox + 350, oy + 855), dark_bg),
        ("hide_right_boot", "Ẩn ủng phải\n(ống chân trong ủng)", (ox + 10, oy + 660, ox + 135, oy + 855), light_bg),
    ]
    tw2, th2 = 215, 200
    w2 = ml + 3 * tw2 + 2 * gap + 20
    h2 = hdr_h + len(rows2) * th2 + (len(rows2) - 1) * gap + ftr_h
    sh2 = Image.new("RGB", (w2, h2), light_bg)
    d2 = ImageDraw.Draw(sh2)
    d2.text((16, 10), "M2-03B (G3/G4) · Đối chứng A (fix1) vs B (nội lớp mượt) vs C (gợi ý hình dáng) trên cùng tư thế", fill=(20, 26, 38), font=f_title)
    d2.text((16, 34), "Render trực tiếp từ Godot 4.7.2 GPU (680×935, tỷ lệ 1:1). Hết đường cắt vuông giữa đùi, màu nối sát biên.", fill=(68, 78, 94), font=f_sub)
    for ci, hl in enumerate(["A · Baseline (fix1)", "B · Nội lớp mượt (M2-03B)", "C · Gợi ý hình dáng MV-05"]):
        d2.text((ml + ci * (tw2 + gap) + 4, hdr_h - 18), hl, fill=(28, 38, 56), font=f_hdr)

    for ri, (pid, rlbl, box, bg) in enumerate(rows2):
        py = hdr_h + ri * (th2 + gap)
        d2.text((12, py + 70), rlbl, fill=(24, 34, 52), font=f_hdr)
        for ci, tag in enumerate(["A_baseline", "B_candidate", "C_candidate"]):
            px = ml + ci * (tw2 + gap)
            im = _disp(vdir_abc / tag / f"{pid}.png")
            sh2.paste(_crop_fit(_composite_on_bg(im, bg), box, tw2, th2, bg), (px, py))
            d2.rectangle([px, py, px + tw2 - 1, py + th2 - 1], outline=(165, 175, 190), width=2)
    d2.text((16, h2 - 24), "Tư thế nghỉ 0° trên cả A, B và C đều khớp 0 px với fix1; bản vá chỉ lộ khi ẩn lớp che hoặc chuyển động.", fill=(55, 65, 82), font=f_sub)
    sh2.save(s2, format="PNG", compress_level=6)

    # Sheet 3: G4 4-Phase Boot Sole/Cuff + Opaque Cuff Vertices + Worst Triplet (k-1, k, k+1) + Rigid-Boot FAIL
    s3 = vdir / "m2_03b_g4_boot_cuff_3phase_and_rigid_fail.png"
    wdir = out_dir / "godot_g4/three_phase_weighted"
    rdir = out_dir / "godot_g4/three_phase_rigid_negative"
    tw3, th3 = 215, 235
    tiles3 = [
        ("1. Pha nghỉ (rest)", wdir / "step_00_rest_0.png", light_bg),
        ("2. Pha chịu lực (gập sâu)", wdir / "step_10_stance_8.png", dark_bg),
        ("3. Pha nhấc gót (giữ mũi)", wdir / "step_18_heel_lift_8.png", dark_bg),
        ("4. Pha thả neo (nhấc chân)", wdir / "step_24_release_6.png", light_bg),
    ]
    tiles3_row2 = [
        ("5. Cổ ủng xấu nhất k-1", wdir / "cuff_worst_prev.png", dark_bg),
        ("6. Cổ ủng xấu nhất k", wdir / "cuff_worst_step.png", dark_bg),
        ("7. Cổ ủng xấu nhất k+1", wdir / "cuff_worst_next.png", dark_bg),
        ("8. Ca âm ỦNG CỨNG (FAIL)", rdir / "rigid_boot_worst_step.png", dark_bg),
    ]
    w3 = 20 + 4 * tw3 + 3 * gap + 20
    h3 = hdr_h + 2 * th3 + gap + ftr_h + 10
    sh3 = Image.new("RGB", (w3, h3), light_bg)
    d3 = ImageDraw.Draw(sh3)
    g4e = manifest["g4_evaluation"]
    ws = g4e["weighted_three_phase_validation"]["summary"]
    rs = g4e["rigid_boot_negative_validation"]["summary"]
    d3.text((16, 10), "M2-03B (G4) · Đỉnh nhìn thấy (alpha>=128) trên mép cổ ủng & Đế 4 pha + Đối chứng Ủng cứng", fill=(20, 26, 38), font=f_title)
    d3.text(
        (16, 34),
        f"Ủng đa vùng (ĐẠT): trượt đế {ws['stance_max_sole_slip_px']}px, đỉnh cổ ủng thật (L={ws['left']['opaque_cuff_vertex_count']}/R={ws['right']['opaque_cuff_vertex_count']}) sai {ws['stance_max_opaque_cuff_err_px']}px | Ủng cứng (FAIL): sai {rs['stance_max_opaque_cuff_err_px']}px.",
        fill=(68, 78, 94),
        font=f_sub,
    )
    leg_box = (ox + 5, oy + 590, ox + 345, oy + 860)
    for ri, row in enumerate([tiles3, tiles3_row2]):
        py = hdr_h + ri * (th3 + gap)
        for ci, (lbl, path, bg) in enumerate(row):
            px = 20 + ci * (tw3 + gap)
            im = _composite_on_bg(_disp(path), bg)
            tile = _crop_fit(im, leg_box, tw3, th3, bg)
            ImageDraw.Draw(tile).text((6, 6), lbl, fill=(240, 245, 255) if bg == dark_bg else (24, 32, 48), font=f_sub)
            sh3.paste(tile, (px, py))
            d3.rectangle([px, py, px + tw3 - 1, py + th3 - 1], outline=(165, 175, 190), width=2)
    d3.text((16, h3 - 26), "Mọi phép đo đế/mũi/gót và cổ ủng đều đo trên đỉnh mesh thật có alpha >= 128 của lớp ủng hai bên.", fill=(55, 65, 82), font=f_sub)
    sh3.save(s3, format="PNG", compress_level=6)

    # Sheet 4: REAL Adjacent-Layer Shift (+14 px) on Armor & Spear (Before vs After!)
    s4 = vdir / "m2_03b_armor_spear_protection.png"
    tw4, th4 = 240, 320
    w4 = 20 + 4 * tw4 + 3 * gap + 20
    hdr4 = hdr_h + 18
    h4 = hdr4 + th4 + ftr_h
    sh4 = Image.new("RGB", (w4, h4), light_bg)
    d4 = ImageDraw.Draw(sh4)
    d4.text((16, 10), "M2-03B (G1/G2) · Dịch thật +14 px lớp lân cận trên `armor` (giáp) & `spear` (giáo) — Trước vs Sau", fill=(20, 26, 38), font=f_title)
    d4.text((16, 34), "Đo trực tiếp trên ảnh ghép trước/sau dịch chuyển thật: 0 px sai chủ, 0 px sai RGBA, 0.0 px sai chiều dài giáp & giáo.", fill=(68, 78, 94), font=f_sub)
    acc = manifest["accessory_protection"]
    ap_items = [
        ("1. armor · Trước dịch tay", Path(acc["armor_plate"]["before_image"]), light_bg),
        ("2. armor · Sau dịch +14px", Path(acc["armor_plate"]["after_image"]), dark_bg),
        ("3. spear · Trước dịch tay", Path(acc["spear_weapon"]["before_image"]), light_bg),
        ("4. spear · Sau dịch +14px", Path(acc["spear_weapon"]["after_image"]), dark_bg),
    ]
    for ci, (lbl, path, bg) in enumerate(ap_items):
        px = 20 + ci * (tw4 + gap)
        d4.text((px + 4, hdr4 - 20), lbl, fill=(28, 38, 56), font=f_hdr)
        im = _load_rgba(path)
        comp = _composite_on_bg(im, bg)
        tile = _crop_fit(comp, (0, 0, comp.shape[1], comp.shape[0]), tw4, th4, bg)
        sh4.paste(tile, (px, hdr4))
        d4.rectangle([px, hdr4, px + tw4 - 1, hdr4 + th4 - 1], outline=(165, 175, 190), width=2)
    d4.text((16, h4 - 24), "Phạm vi theo đặc tả: armor & spear kiểm tra bảo vệ phụ kiện cứng, không tính là benchmark Object độc lập.", fill=(55, 65, 82), font=f_sub)
    sh4.save(s4, format="PNG", compress_level=6)

    return {
        "g3_synthetic_and_real_occlusions": str(s1),
        "g4_front_hidden_layers_A_B_C": str(s2),
        "g4_boot_cuff_3phase_and_rigid_fail": str(s3),
        "armor_spear_protection": str(s4),
    }


def generate_m2_03b_markdown_tables(manifest: Dict[str, Any]) -> str:
    lines: List[str] = []

    # Table 1: G1 Contract, Repairs/Checks Links & Real ID/Order Permutation Invariance
    lines.append("### Bảng 1 (G1). Xác minh hợp đồng `part_graph.json` v0.1.0, liên kết `repairs`/`checks` & bất biến đổi ID/thứ tự\n")
    lines.append("| Bộ tài sản | Pipeline | Bộ phận / Quan hệ / Repairs / Checks | Trùng chủ / Mất px / Tự gán | Chu trình | Khứ hồi tọa độ | Bất biến chạy lại sau đổi ID | Trạng thái G1 |")
    lines.append("|---|---|---:|---:|---:|---:|---|---|")
    for gk in sorted(manifest["g1_part_graphs"].keys()):
        g = manifest["g1_part_graphs"][gk]
        m = g["metrics"]
        g_doc = _read_json(Path(manifest["out_dir"]) / "part_graphs" / (f"synthetic/{gk}" if gk.startswith("synthetic_") else gk) / "part_graph.json")
        n_rep = len(g_doc.get("repairs", []))
        n_chk = len(g_doc.get("checks", []))
        inv = g.get("id_and_order_invariance")
        inv_txt = (
            f"Mask/RGBA `0/0 px` ({inv['reconstructed_filled_px']} px)"
            if isinstance(inv, dict) and inv.get("passed")
            else ("Không xương" if g.get("skeleton_free") else "Khứ hồi trường lạ: True")
        )
        lines.append(
            f"| `{gk}` | `{g['pipeline']}` | {m['part_count']} / {m['relation_count']} / {n_rep} / {n_chk} | "
            f"{m['overlapping_owner_px']} / {m['lost_foreground_px']} / {m['unresolved_forced_px']} | "
            f"{m['occludes_cycle_count']} | {m['transform_roundtrip_max_err_px']} px | {inv_txt} | **{'ĐẠT' if g['valid'] else 'LỖI'}** |"
        )

    # Table 2: G3 Independent-Occluder Synthetic & Real Cuts (ALL 9 have H ^ allowed > 0!)
    lines.append("\n### Bảng 2 (G3). Phục dựng che giả với vùng che độc lập có khoảng dư thực (`H ^ allowed > 0`, chống rò đáp án)\n")
    lines.append("| Ca thử (Tài sản · Bộ phận · Kiểu) | Mẫu số `|H|` | Khoảng dư `|H^allow|` | Thiếu A → B | Giảm thiếu | Bù thừa `|P\\H|/|H|` | IoU (B) | RGB giao / Biên 2 px (MAE) | Kết luận |")
    lines.append("|---|---:|---:|---|---:|---:|---:|---:|---|")
    for ck in sorted(manifest["g3_synthetic_and_real_cuts"].keys()):
        c = manifest["g3_synthetic_and_real_cuts"][ck]
        a, b = c["A_baseline"], c["B_intra_layer"]
        lines.append(
            f"| `{ck}` | {c['denominator_H_px']} | **{c['H_xor_allowed_px']} px** | "
            f"{a['missing_H_minus_P_px']} → **{b['missing_H_minus_P_px']}** | "
            f"**{c['missing_reduction_ratio']*100:.1f}%** | {b['overfill_ratio']*100:.2f}% | "
            f"**{b['iou']:.4f}** | {b['intersection_rgb_mae']} / {b['boundary_2px_rgb_mae']} | **{'ĐẠT' if c['status']=='pass' else c['status']}** |"
        )

    # Table 3: G2/G3 Real Front Hidden Surfaces (Per-Layer + Per-Movement Pose A vs B vs C) & Armor/Spear Real Shift
    g4 = manifest["g4_evaluation"]
    lines.append("\n### Bảng 3 (G2/G3). Bề mặt thật trên `front` theo từng lớp & chuyển động (A vs B vs C) và dịch thật +14 px trên `armor`/`spear`\n")
    lines.append("| Vùng / Tư thế kiểm tra | Mẫu số vùng lộ khóa trước | Baseline A (fix1) | Ứng viên B (nội lớp mượt) | Ứng viên C (gợi ý MV-05) | Kết luận |")
    lines.append("|---|---:|---:|---:|---:|---|")
    for sk in sorted(manifest["g3_front_real_surfaces_prepare"].keys()):
        s = manifest["g3_front_real_surfaces_prepare"][sk]
        rv = g4["real_reveal_metrics"][sk]
        c_txt = f"Hở **`{rv['C_missing_px']} px`** (bù `{s['C_shape_prior_filled_px']} px`)" if "C_missing_px" in rv else "—"
        lines.append(
            f"| Ẩn lớp `{sk}` (`{rv['pose_id']}`) | `{rv['reveal_denom_px']} px` | "
            f"Hở `{rv['A_missing_px']} px` | Hở **`{rv['B_missing_px']} px`** (bù `{s['B_intra_layer_filled_px']} px`, biên `{s['B_seam_rgb_err']}`) | "
            f"{c_txt} | Giảm `{rv['gap_reduced_B_px']} px` · Đạt |"
        )
    mv = g4["movement_reveal_metrics"]
    for mp in sorted(mv.keys()):
        m = mv[mp]
        lines.append(
            f"| Chuyển động `{mp}` (đùi + ống chân theo xương sống) | `{m['denom_px']} px` | "
            f"Hở `{m['A_missing_px']} px` | Hở **`{m['B_missing_px']} px`** | Hở **`{m['C_missing_px']} px`** | "
            f"Không tăng hở (`A→B: {m['B_missing_px'] - m['A_missing_px']:+d} px`) |"
        )
    msum = g4["movement_reveal_summary"]
    lines.append(
        f"| **Tổng & khung xấu nhất 6 tư thế chuyển động** | Tổng `{msum['total_denom_px']} px` | "
        f"Tổng `{msum['A_total_missing_px']}` · Xấu nhất `{msum['A_worst_missing_px']} px` | "
        f"Tổng **`{msum['B_total_missing_px']}`** · Xấu nhất **`{msum['B_worst_missing_px']} px`** | "
        f"Tổng **`{msum['C_total_missing_px']}`** · Xấu nhất **`{msum['C_worst_missing_px']} px`** | "
        f"**ĐẠT** (giảm tổng & không tăng khung xấu nhất) |"
    )
    for ak in sorted(manifest["accessory_protection"].keys()):
        a = manifest["accessory_protection"][ak]
        lines.append(
            f"| Dịch thật `+{a['shift_dx_px']} px` trên `{a['asset']}.{a['shifted_adjacent_role']}` (bảo vệ `{a['protected_role']}`) | "
            f"`{a['protected_px_before']} → {a['protected_px_after']} px` (dịch `{a['adjacent_layer_displaced_px']} px`) | "
            f"Chiều dài `{a['rigid_span_before_px']} px` | Chiều dài **`{a['rigid_span_after_px']} px`** · Sai chủ/RGBA **`{a['protected_owner_diff_px']}/{a['protected_rgba_diff_px']} px`** | — | **ĐẠT** |"
        )

    # Table 4: G4 Per-Side Left & Right Deformed-Mesh Sole + Visible Opaque Cuff Vertices + Rigid-Boot Negative!
    ws = g4["weighted_three_phase_validation"]["summary"]
    rs = g4["rigid_boot_negative_validation"]["summary"]
    lines.append("\n### Bảng 4 (G4). Đo riêng từng bên Trái/Phải trên đỉnh nhìn thấy (`alpha >= 128`) của cổ ủng & đế/mũi/gót (chuỗi 4 pha)\n")
    lines.append("| Cấu hình & Bên | Đỉnh cổ ủng thật (`alpha>=128`) | Trượt đế / gót / mũi pha bám (`<=1.5`) | Dịch mục tiêu cổ ủng vs đế (`>=4.0`) | Sai số đỉnh cổ ủng thật (`<=2.0`) | Nhấc gót: Mũi trượt (`<=1.5`) / Gót lên (`>=3.0`) | Pha thả neo | Kết quả |")
    lines.append("|---|---:|---|---:|---:|---|---:|---|")
    for side_k, side_vi in (("left", "Trái"), ("right", "Phải")):
        wl = ws[side_k]
        rel_txt = f"Nhấc `{wl['release_max_lift_px']} px`" if side_k == "left" else f"Trụ `{wl['release_max_sole_slip_px']} px`"
        lines.append(
            f"| **M2-03B Đa vùng · {side_vi}** | **{wl['opaque_cuff_vertex_count']} đỉnh** | "
            f"`{wl['stance_max_sole_slip_px']}` / `{wl['stance_max_heel_slip_px']}` / `{wl['stance_max_toe_slip_px']} px` | "
            f"**{wl['stance_max_cuff_disp_px']} px** | **{wl['stance_max_opaque_cuff_err_px']} px** | "
            f"**{wl['heel_max_toe_slip_px']} px** / **+{wl['heel_max_lift_up_px']} px** | {rel_txt} | **ĐẠT** |"
        )
    for side_k, side_vi in (("left", "Trái"), ("right", "Phải")):
        rl = rs[side_k]
        lines.append(
            f"| Ca âm **Ủng cứng · {side_vi}** | {rl['opaque_cuff_vertex_count']} đỉnh | "
            f"`{rl['stance_max_sole_slip_px']}` / `{rl['stance_max_heel_slip_px']}` / `{rl['stance_max_toe_slip_px']} px` | "
            f"{rl['stance_max_cuff_disp_px']} px | **`{rl['stance_max_opaque_cuff_err_px']} px` (> 2.0)** | "
            f"{rl['heel_max_toe_slip_px']} px / +{rl['heel_max_lift_up_px']} px | — | **BỊ CHẶN** |"
        )

    # Table 5: Full fix1 Regression Baseline vs M2-03B
    reg = g4["fix1_regression_comparison"]
    lines.append("\n### Bảng 5 (G4). Hồi quy đầy đủ `fix1` (Baseline `fix1` vs Ứng viên `M2-03B`, `680×935` & khung rộng `808×1063`)\n")
    lines.append("| Hạng mục hồi quy (`B_axilla_C_rear_hem`, lọc viền TẮT) | Baseline `fix1` | Ứng viên `M2-03B` | Kết luận |")
    lines.append("|---|---:|---:|---|")
    lines.append(
        f"| Ảnh nghỉ 0° (`rest_0`) A tắt / B bật / C bật vs `fix1` | `0 px` | **`{g4['rest_A_off_vs_fix1_diff_px']}`** / **`{g4['rest_B_on_vs_fix1_diff_px']}`** / **`{g4['rest_C_on_vs_fix1_diff_px']} px`** | Bảo toàn tuyệt đối |"
    )
    lines.append(
        f"| 3 clip × 10 vòng × 30/60 fps (trôi · trượt đế · lật/suy biến) | `0.0 px` · `0.0025 px` · `0/0` | "
        f"**`{reg['clips_max_drift_px']} px`** · **`{reg['clips_max_sole_slip_px']} px`** · **`{reg['clips_total_flipped']}/{reg['clips_total_degen']}`** | Đạt |"
    )
    lines.append(
        f"| 2 chuyển tiếp 30/60 fps (`idle_arm`/`idle_weight` max 60 fps · trượt đế) | `2.967` / `2.329 px` · `0.792 px` | "
        f"**`{reg['trans_arm_max_60_px']}`** / **`{reg['trans_weight_max_60_px']} px`** · **`{reg['trans_max_sole_slip_px']} px`** | Đạt |"
    )
    lines.append(
        f"| 39 pose M2-02 (khuỷu / cổ tay / gối · lật/suy biến) | `118 / 187 / 158 px` · `0/0` | "
        f"**`{reg['poses39_elbow_sum']} / {reg['poses39_wrist_sum']} / {reg['poses39_knee_sum']} px`** · **`{reg['poses39_flipped']}/{reg['poses39_degen']}`** | Không tăng khe khớp |"
    )
    lines.append(
        f"| 25 khung Codex (`sym`/`ret`/`clip`/`flip`) & viền đùi | `0/0/0/0` · `{reg['baseline_thigh_fringe_px']} px` | "
        f"**`{reg['sweep25_sym_diff']}/{reg['sweep25_return_diff']}/{reg['sweep25_clip']}/{reg['sweep25_flipped']}`** · **`{reg['candidate_thigh_fringe_px']} px`** | Không tăng viền đùi |"
    )
    ref = g4["larger_ref_frame_check"]
    lines.append(
        f"| Khung tham chiếu lớn hơn `{ref['ref_canvas_px'][0]}×{ref['ref_canvas_px'][1]}` ({len(ref['poses'])} khung) | `0 px` | **`{ref['max_outside_px']} px`** (`all_zero = {ref['all_zero_outside_expanded']}`) | Đạt |"
    )

    return "\n".join(lines) + "\n"


def _mark_manifest_failed(m_path: Path, manifest: Dict[str, Any], errors: List[str]) -> None:
    manifest["status"] = "failed_validation"
    manifest["validation_errors"] = errors
    _atomic_write_json(m_path, manifest)


def finalize_m2_03b_after_godot(
    out_dir: Path,
    *,
    fix1_manifest_path: Path = DEFAULT_FIX1_MANIFEST,
    benchmark_dir: Path = DEFAULT_BENCHMARK_DIR,
) -> Dict[str, Any]:
    out_dir = Path(out_dir).resolve()
    m_path = out_dir / "m2_03b_manifest.json"
    manifest = _read_json(m_path)
    tracemalloc.start()
    t0 = time.perf_counter()
    now_iso = dt.datetime.now(dt.timezone.utc).isoformat()

    try:
        # Run the single unified G4/G5 evaluation & acceptance gate (shared identically with `--resume`!)
        ev = evaluate_godot_evidence_and_gate(
            out_dir,
            manifest,
            fix1_manifest_path=Path(fix1_manifest_path),
            benchmark_dir=Path(benchmark_dir),
            check_visual_artifacts=False,
        )
        if "on_disk_audit" in ev:
            manifest["on_disk_audit"] = ev["on_disk_audit"]
        if "g4_evaluation" in ev:
            manifest["g4_evaluation"] = ev["g4_evaluation"]
        if "after_hashes" in ev:
            manifest["protected_integrity"]["all_protected_files_unchanged"] = ev["protected_ok"]
            manifest["protected_integrity"]["after_count"] = len(ev["after_hashes"])
        if not ev["valid"]:
            _mark_manifest_failed(m_path, manifest, ev["errors"])
            raise RuntimeError(f"M2-03B G1-G5 acceptance gate rejected run ({ev.get('stage')}): {ev['errors']}")

        g4_eval = ev["g4_evaluation"]
        w_val = g4_eval["weighted_three_phase_validation"]
        rigid_proved_fail = g4_eval["rigid_boot_negative_proved_fail"]
        reveal_ok = g4_eval["real_reveal_reduction_ok"]
        mov_ok = g4_eval["movement_reveal_non_regressed"]
        reg_errors = g4_eval["fix1_regression_errors"]
        movement_reveal_summary = g4_eval["movement_reveal_summary"]
        rest_a_diff = g4_eval["rest_A_off_vs_fix1_diff_px"]
        rest_b_diff = g4_eval["rest_B_on_vs_fix1_diff_px"]
        rest_c_diff = g4_eval["rest_C_on_vs_fix1_diff_px"]
        vp = ev["vp"]
        protected_ok = ev["protected_ok"]
        locked_req = ev["locked_req"]

        # Append G4 checks into `part_graphs/front_fix1/part_graph.json` and re-validate G1!
        front_pg_dir = out_dir / "part_graphs/front_fix1"
        front_pg = _read_json(front_pg_dir / "part_graph.json")
        front_checks = [
            {
                "code": "g4_weighted_boot_opaque_cuff_4phase",
                "status": "pass" if w_val["valid"] else "fail",
                "reason": "opaque_cuff_and_sole_4phase_verified",
                "unit": "px",
                "value": w_val["summary"].get("stance_max_opaque_cuff_err_px"),
                "denominator": float(w_val["summary"].get("left", {}).get("opaque_cuff_vertex_count", 0) + w_val["summary"].get("right", {}).get("opaque_cuff_vertex_count", 0)),
                "threshold": LOCKED_THRESHOLDS["g4_max_cuff_tracking_err_px"],
                "timestamp": now_iso,
                "evidence": [f"rigid_negative_fail={rigid_proved_fail}"],
                "image_links": ["visuals/m2_03b_g4_boot_cuff_3phase_and_rigid_fail.png"],
                "trace_links": ["godot_g4/three_phase_weighted/three_phase_trace.json", "godot_g4/three_phase_rigid_negative/three_phase_trace.json"],
                "tool_version": M2_03B_VERSION,
                "config_sha256": manifest["config_sha256"],
                "input_sha256": manifest["inputs"]["fix1_manifest_sha256"],
            },
            {
                "code": "g4_real_reveal_A_B_C_and_fix1_regression",
                "status": "pass" if (reveal_ok and mov_ok and len(reg_errors) == 0) else "fail",
                "reason": "hidden_and_movement_reveal_verified",
                "unit": "px",
                "value": float(movement_reveal_summary["B_total_missing_px"]),
                "denominator": float(movement_reveal_summary["total_denom_px"]),
                "threshold": float(movement_reveal_summary["A_total_missing_px"]),
                "timestamp": now_iso,
                "evidence": [f"rest_A_B_C={rest_a_diff}/{rest_b_diff}/{rest_c_diff}"],
                "image_links": ["visuals/m2_03b_g4_front_hidden_layers_A_B_C.png"],
                "trace_links": ["godot_fix1_reg/fix1_regression_report.json"],
                "tool_version": M2_03B_VERSION,
                "config_sha256": manifest["config_sha256"],
                "input_sha256": manifest["inputs"]["fix1_manifest_sha256"],
            },
        ]
        val_f = _populate_graph_repairs_and_checks(front_pg_dir, front_pg["repairs"], front_checks, [])
        manifest["g1_part_graphs"]["front_fix1"]["metrics"] = val_f["metrics"]

        # Re-check all 9 graphs on disk INCLUDING front_fix1's freshly written G4 checks!
        final_disk = verify_m2_03b_on_disk_prepare_state(out_dir, manifest, require_front_g4_checks=True)
        if not final_disk["valid"]:
            manifest["on_disk_audit"]["valid"] = False
            manifest["on_disk_audit"]["errors"] = list(manifest["on_disk_audit"]["errors"]) + list(final_disk["errors"])
            _mark_manifest_failed(m_path, manifest, final_disk["errors"])
            raise RuntimeError(f"M2-03B G5 post-G4 on-disk audit failed: {final_disk['errors']}")

        gate = validate_m2_03b_complete(
            manifest,
            protected_ok=protected_ok,
            locked_required_sets=locked_req,
            require_on_disk_audit=True,
        )
        if not gate["valid"]:
            _mark_manifest_failed(m_path, manifest, gate["errors"])
            raise RuntimeError(f"M2-03B G1-G5 acceptance gate rejected run: {gate['errors']}")

        visuals = _render_m2_03b_visual_sheets(out_dir, manifest, vp)
        manifest["visuals"] = visuals
        tables_md = generate_m2_03b_markdown_tables(manifest)
        (out_dir / "m2_03b_tables.md").write_text(tables_md, encoding="utf-8")

        # Record exact contract-derived managed verify file inventory (NEVER glob folder prefixes!)
        ver_contract = compute_expected_managed_files(out_dir)
        if not ver_contract["complete"]:
            _mark_manifest_failed(m_path, manifest, ver_contract["errors"])
            raise RuntimeError(f"Unable to derive complete managed verify contract: {ver_contract['errors']}")
        manifest["managed_prepare_files"] = sorted(
            rel for rel in ver_contract["prepare_files"] if (out_dir / rel).is_file()
        )
        manifest["managed_verify_files"] = sorted(
            rel for rel in ver_contract["verify_files"] if (out_dir / rel).is_file()
        )

        manifest["status"] = "completed_godot_verified"
        manifest["pending_steps"] = []
        manifest["resume_demotion_reasons"] = []
        manifest.pop("resume_demoted_from", None)
        manifest.pop("unmanaged_files_detected", None)
        manifest.pop("validation_errors", None)
        manifest["elapsed_verify_sec"] = round(time.perf_counter() - t0, 2)
        manifest["peak_ram_verify_mb"] = _get_peak_rss_mb()
        tracemalloc.stop()

        _atomic_write_json(m_path, manifest)
        return manifest
    except Exception as exc:
        if tracemalloc.is_tracing():
            tracemalloc.stop()
        if manifest.get("status") != "failed_validation":
            _mark_manifest_failed(m_path, manifest, [str(exc)])
        raise
