"""M2-03F v1 · Automated Local Weight & Anchor Repair, 48-Frame Godot Verification & GIF Comparison.

Architecture (strictly aligned with `docs/architecture/M2_03F_ACCEPTANCE.md`):
1. Locked Source Verification (F01):
   - Verifies M2-03E `run_1` manifest SHA-256 (`f8b07e47...`), all 5 E outputs against Codex's
     `runs/review-m203e-aa27/audit.log`, plus M2-03D `run_1` and M2-03B fix5 bundle/graph locks.
2. 48-Frame Independent Leg & Hem Sweep in Godot Headless (F02):
   - Builds the exact 48-frame `sin^2(pi * k / 12)` pose sweep (left leg 0-11, right leg 12-23,
     front hem 24-35, rear hem 36-47), runs `godot/m2_03f_motion_probe.gd`, verifies clean error
     <= 1.0 px against independent pure-Python FK/LBS, verifies motion > 2.0 px, opposite stillness
     <= 1.0 px, and boot follow-through on both sides.
3. Blinded Local Repair Solver & Controlled Fault Probes (F03 & F04):
   - Runs first on untouched clean rig (0 real faults -> 0 modifications).
   - Injects 4 independent controlled faults on isolated copies (`left_shin`, `right_shin`,
     `hem_front`, `rear_hem`).
   - Blinded solver (`propose_blinded_local_repair`) receives ONLY current rig/mesh, verified
     `part_graph.json` anchors/geometry, poses, and even-step (`step % 2 == 0`) Godot trace —
     NEVER clean rig, fault name, fault offset, changed vertex list, or odd steps.
   - Freezes reversible patch before odd-step evaluation, re-runs Godot headless, enforces even/odd
     error <= 1.0 px, non-target <= 1.0 px, mesh_health == 0, weight invariants, toggle-off rollback,
     and auto-rejection of a harmful worsening candidate.
4. Trace-Driven Visual GIFs & 4 Close-Up PNGs (F05):
   - Rasterizes all approved `B_axilla_C_rear_hem` layers + M2-03B repair patches directly from
     the exact Godot-measured deformed vertex traces via per-triangle affine UV mapping in exact
     z-order, outputting `before.gif`, `after.gif`, `comparison.gif` (48 frames, 100 ms, loop=0)
     plus `compare_frame_06.png`, `compare_frame_18.png`, `compare_frame_30.png`, `compare_frame_42.png`.
"""

from __future__ import annotations

import copy
import datetime as dt
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from processing.m2_01_rig import ROOT, _load_rgba, _read_json, sha256_file
from processing.motion_checks_e import (
    DEFAULT_D_AUDIT_LOG,
    DEFAULT_D_MANIFEST,
    GODOT_PROJECT_DIR,
    TARGET_12_MESH_IDS,
    compute_expected_pose_vertices,
    find_godot_executable,
    load_and_verify_m2_03e_inputs,
    run_godot_motion_probe,
    validate_godot_raw_trace,
)
from processing.part_profiles import (
    DEFAULT_BENCHMARK_DIR,
    DEFAULT_FIX5_INVENTORY,
    DEFAULT_FIX5_MANIFEST,
)
from processing.universal_part_graph import PART_GRAPH_SCHEMA_VERSION

M2_03F_VERSION = "m2_03f_v1.0.1_fix1"

DEFAULT_E_MANIFEST = ROOT / "runs/m2-03e/v1/run_1/m2_03e_manifest.json"
DEFAULT_E_AUDIT_LOG = ROOT / "runs/review-m203e-aa27/audit.log"
EXPECTED_E_MANIFEST_SHA256 = "f8b07e47f28a6348947b452831180d8e0116b9d8568d79bc5921adde9dbc57e1"

GODOT_F_PROBE_SCRIPT = "res://m2_03f_motion_probe.gd"

F02_TARGET_6_PARTS: Tuple[str, ...] = (
    "left_thigh",
    "left_shin",
    "right_thigh",
    "right_shin",
    "hem_front",
    "rear_hem",
)
F03_FAULT_4_PARTS: Tuple[str, ...] = ("left_shin", "right_shin", "hem_front", "rear_hem")
BOOT_2_PARTS: Tuple[str, ...] = ("left_boot", "right_boot")

EXCLUDED_MODE_C_THIGH_PATCHES = frozenset({
    "patch_left_thigh_under_hem_C",
    "patch_right_thigh_under_hem_C",
})

DEFAULT_M2_03F_CONFIG: Dict[str, Any] = {
    "version": M2_03F_VERSION,
    "pose_count": 48,
    "segment_frames": 12,
    "segments": [
        {"index": 0, "frames": [0, 11], "name": "left_leg_bend", "label_vi": "Chân trái (0–11)", "fault_part": "left_shin", "peak_frame": 6},
        {"index": 1, "frames": [12, 23], "name": "right_leg_bend", "label_vi": "Chân phải (12–23)", "fault_part": "right_shin", "peak_frame": 18},
        {"index": 2, "frames": [24, 35], "name": "hem_front_swing", "label_vi": "Tà trước (24–35)", "fault_part": "hem_front", "peak_frame": 30},
        {"index": 3, "frames": [36, 47], "name": "rear_hem_swing", "label_vi": "Tà sau (36–47)", "fault_part": "rear_hem", "peak_frame": 42},
    ],
    "thresholds": {
        "clean_fk_max_error_px": 1.0,
        "active_min_motion_px": 2.0,
        "opposite_max_drift_px": 1.0,
        "before_fault_min_error_px": 2.0,
        "after_repair_max_error_px": 1.0,
        "non_target_max_error_px": 1.0,
        "weight_sum_tol": 1e-4,
        "repeatability_max_diff_px": 0.001,
    },
    "solver_params": {
        "shin_distal_proj_min_ratio": 0.25,
        "shin_even_error_trigger_px": 1.0,
        "hem_anchor_error_trigger_px": 0.5,
        "hem_even_motion_trigger_px": 1.0,
    },
    "gif": {
        "n_frames": 48,
        "duration_ms": 100,
        "loop": 0,
        "closeup_frames": [6, 18, 30, 42],
        "render_method": "exact_triangle_affine_uv_from_godot_headless_measured_vertices_B_axilla_C_rear_hem",
    },
}


# ---------------------------------------------------------------------------
# 1. F02 48-Frame Pose Generator & Godot Headless Runner
# ---------------------------------------------------------------------------


def build_f02_48_poses() -> Dict[str, Any]:
    """Generate the locked 48-frame F02 sweep poses using `sin^2(pi * k / 12)` per 12-frame segment."""
    poses: List[Dict[str, Any]] = []
    for i in range(48):
        seg = i // 12
        k = i % 12
        amp = math.sin(math.pi * k / 12.0) ** 2
        rots: Dict[str, float] = {}
        if seg == 0:
            group = "left_leg_bend"
            if amp > 0.0:
                rots = {
                    "left_thigh": -15.0 * amp,
                    "left_shin": 25.0 * amp,
                    "left_boot": -10.0 * amp,
                }
        elif seg == 1:
            group = "right_leg_bend"
            if amp > 0.0:
                rots = {
                    "right_thigh": 15.0 * amp,
                    "right_shin": -25.0 * amp,
                    "right_boot": 10.0 * amp,
                }
        elif seg == 2:
            group = "hem_front_swing"
            if amp > 0.0:
                rots = {"hem_front": 14.0 * amp}
        else:
            group = "rear_hem_swing"
            if amp > 0.0:
                rots = {"rear_hem": -14.0 * amp}
        poses.append({
            "step": i,
            "id": f"f48_{i:02d}_{group}",
            "segment": seg,
            "local_index": k,
            "amplitude": amp,
            "group": group,
            "bone_rot_deg": rots,
            "bone_offset_px": {},
        })
    return {
        "version": M2_03F_VERSION,
        "pose_count": 48,
        "formula": "sin(pi * (step % 12) / 12) ** 2",
        "poses": poses,
    }


def _json_sha256(obj: Any) -> str:
    raw = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _expected_f48_mesh_vertex_counts(meshes_doc: Dict[str, Any]) -> Dict[str, int]:
    out: Dict[str, int] = {}
    for mid, ms in (meshes_doc.get("meshes") or {}).items():
        if "B_axilla_C_rear_hem" not in (ms.get("variants") or []):
            continue
        if mid in EXCLUDED_MODE_C_THIGH_PATCHES:
            continue
        out[str(mid)] = len(ms.get("vertices_local") or [])
    return out


def validate_f48_godot_trace(
    trace: Any,
    meshes_doc: Dict[str, Any],
    poses_doc: Dict[str, Any],
    *,
    label: str = "trace",
) -> Dict[str, Any]:
    """Strictly validate a 48-frame Godot trace immediately after `_read_json` (F01).

    Verifies exact 48 unique integer steps `0..47` in order, unique `pose_id` matching locked
    `poses_doc`, complete visible mesh set & vertex counts, finite `[x, y]` pairs, and
    non-negative integer `mesh_health` counters before any even/odd split, scoring, or GIF render.
    """
    if not isinstance(trace, dict):
        raise ValueError(f"Invalid F48 Godot trace [{label}]: root payload is not a JSON object.")
    if trace.get("display_driver") != "headless":
        raise ValueError(
            f"Invalid F48 Godot trace [{label}]: expected headless display_driver, got {trace.get('display_driver')!r}."
        )

    poses = poses_doc.get("poses") or []
    exp_count = len(poses)
    frames = trace.get("frames")
    if not isinstance(frames, list) or len(frames) != exp_count:
        raise ValueError(
            f"Invalid F48 Godot trace [{label}]: frame/step count mismatch "
            f"(expected={exp_count}, got={len(frames) if isinstance(frames, list) else type(frames).__name__})."
        )

    exp_mesh_counts = _expected_f48_mesh_vertex_counts(meshes_doc)
    exp_mesh_set = set(exp_mesh_counts.keys())
    mh_fields = ("flipped", "degenerate", "unbound", "double_transform")

    seen_steps: set[int] = set()
    seen_pose_ids: set[str] = set()
    verified_steps: List[Dict[str, Any]] = []
    total_vertex_obs = 0

    for idx, fr in enumerate(frames):
        exp_pid = str(poses[idx]["id"])
        if not isinstance(fr, dict):
            raise ValueError(
                f"Invalid F48 Godot trace [{label}] at position {idx} (expected step={idx}, pose_id={exp_pid!r}): "
                "frame is not a JSON object."
            )

        raw_step = fr.get("step")
        if type(raw_step) is not int:
            raise ValueError(
                f"Invalid F48 Godot trace [{label}] at position {idx} (expected step={idx}, pose_id={exp_pid!r}): "
                f"non-integer step {raw_step!r}."
            )
        if raw_step in seen_steps:
            raise ValueError(
                f"Invalid F48 Godot trace [{label}] at position {idx} (expected step={idx}, pose_id={exp_pid!r}): "
                f"duplicate step {raw_step} (frame pose_id={fr.get('pose_id')!r})."
            )
        if raw_step != idx:
            raise ValueError(
                f"Invalid F48 Godot trace [{label}] at position {idx} (expected step={idx}, pose_id={exp_pid!r}): "
                f"out-of-order or missing step (got step={raw_step}, frame pose_id={fr.get('pose_id')!r})."
            )
        seen_steps.add(raw_step)

        raw_pid = fr.get("pose_id")
        if not isinstance(raw_pid, str) or not raw_pid.strip():
            raise ValueError(
                f"Invalid F48 Godot trace [{label}] at step {idx}: missing or invalid pose_id {raw_pid!r} (expected {exp_pid!r})."
            )
        if raw_pid in seen_pose_ids:
            raise ValueError(
                f"Invalid F48 Godot trace [{label}] at step {idx}: duplicate pose_id {raw_pid!r} (expected {exp_pid!r})."
            )
        if raw_pid != exp_pid:
            raise ValueError(
                f"Invalid F48 Godot trace [{label}] at step {idx}: pose_id mismatch (expected {exp_pid!r}, got {raw_pid!r})."
            )
        seen_pose_ids.add(raw_pid)

        mh = fr.get("mesh_health")
        if not isinstance(mh, dict):
            raise ValueError(
                f"Invalid F48 Godot trace [{label}] at step {idx} (pose_id={exp_pid!r}): missing mesh_health dict."
            )
        for mf in mh_fields:
            mv = mh.get(mf)
            if type(mv) is not int or mv < 0:
                raise ValueError(
                    f"Invalid F48 Godot trace [{label}] at step {idx} (pose_id={exp_pid!r}): "
                    f"invalid mesh_health.{mf}={mv!r}."
                )

        f_meshes = fr.get("meshes")
        if not isinstance(f_meshes, dict):
            raise ValueError(
                f"Invalid F48 Godot trace [{label}] at step {idx} (pose_id={exp_pid!r}): missing meshes dict."
            )
        got_mesh_set = set(f_meshes.keys())
        if got_mesh_set != exp_mesh_set:
            raise ValueError(
                f"Invalid F48 Godot trace [{label}] at step {idx} (pose_id={exp_pid!r}): mesh set mismatch "
                f"(missing={sorted(exp_mesh_set - got_mesh_set)}, extra={sorted(got_mesh_set - exp_mesh_set)})."
            )

        for mid, exp_nv in sorted(exp_mesh_counts.items()):
            coords = f_meshes[mid]
            if not isinstance(coords, list) or len(coords) != exp_nv:
                raise ValueError(
                    f"Invalid F48 Godot trace [{label}] at step {idx} (pose_id={exp_pid!r}) mesh {mid}: "
                    f"vertex count mismatch (expected={exp_nv}, got={len(coords) if isinstance(coords, list) else type(coords).__name__})."
                )
            for vi, pt in enumerate(coords):
                if (
                    not isinstance(pt, (list, tuple))
                    or len(pt) != 2
                    or type(pt[0]) not in (int, float)
                    or type(pt[1]) not in (int, float)
                    or not (math.isfinite(float(pt[0])) and math.isfinite(float(pt[1])))
                ):
                    raise ValueError(
                        f"Invalid F48 Godot trace [{label}] at step {idx} (pose_id={exp_pid!r}) mesh {mid} vertex {vi}: "
                        f"invalid or non-finite xy {pt!r}."
                    )
            total_vertex_obs += exp_nv

        verified_steps.append({"step": raw_step, "pose_id": raw_pid})

    return {
        "label": label,
        "valid": True,
        "steps_verified_count": len(verified_steps),
        "meshes_verified_count": len(exp_mesh_counts),
        "total_vertex_observations": total_vertex_obs,
        "all_steps_unique_ordered_and_pose_matched": True,
        "steps": verified_steps,
    }


def run_godot_f48_probe(
    rig_spec: Dict[str, Any],
    meshes_doc: Dict[str, Any],
    poses_doc: Dict[str, Any],
    *,
    label: str = "trace",
    godot_exe: Optional[Path] = None,
    timeout_sec: int = 120,
) -> Dict[str, Any]:
    """Run `godot/m2_03f_motion_probe.gd` headless on an isolated in-temp staged rig+mesh+poses copy
    and strictly validate all 48 steps, pose IDs, meshes, vertices, and mesh_health immediately after `_read_json`.
    """
    exe = find_godot_executable(godot_exe)
    with tempfile.TemporaryDirectory(prefix="m203f_godot_") as tmp:
        tdir = Path(tmp)
        bdir = tdir / "bundle"
        bdir.mkdir(parents=True, exist_ok=True)
        (bdir / "rig_spec.json").write_text(json.dumps(rig_spec, sort_keys=True), encoding="utf-8")
        (bdir / "meshes.json").write_text(json.dumps(meshes_doc, sort_keys=True), encoding="utf-8")
        poses_p = tdir / "poses_48.json"
        poses_p.write_text(json.dumps(poses_doc, sort_keys=True), encoding="utf-8")
        out_p = tdir / "trace_48.json"

        cmd = [
            str(exe),
            "--headless",
            "--path",
            str(GODOT_PROJECT_DIR),
            "--script",
            GODOT_F_PROBE_SCRIPT,
            "--",
            str(bdir),
            str(poses_p),
            str(out_p),
        ]
        res = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_sec,
        )
        log_txt = (res.stdout or "") + ("\n" if res.stdout and res.stderr else "") + (res.stderr or "")
        if res.returncode != 0:
            raise RuntimeError(f"Godot 48-frame probe [{label}] failed (rc={res.returncode}):\n{log_txt}")
        if not out_p.is_file():
            raise FileNotFoundError(f"Godot 48-frame probe [{label}] produced no trace: {out_p}")
        trace = _read_json(out_p)
        validation = validate_f48_godot_trace(trace, meshes_doc, poses_doc, label=label)
        trace_sha = _json_sha256(trace)
        trace_file_sha = sha256_file(out_p)
    validation["trace_sha256"] = trace_sha
    validation["trace_file_sha256"] = trace_file_sha
    validation["mesh_health_summary"] = _summarize_trace_mesh_health(trace)
    return {
        "godot_exe": str(exe),
        "returncode": res.returncode,
        "log_text": log_txt,
        "trace_sha256": trace_sha,
        "trace_file_sha256": trace_file_sha,
        "validation": validation,
        "trace": trace,
    }


def _extract_part_frames(trace: Dict[str, Any], part: str) -> List[List[List[float]]]:
    return [fr["meshes"][part] for fr in trace["frames"]]


def _frame_max_dist(a: Sequence[Sequence[float]], b: Sequence[Sequence[float]]) -> Tuple[float, int]:
    if len(a) != len(b) or not a:
        raise ValueError(f"Vertex list length mismatch: {len(a)} vs {len(b)}")
    best = -1.0
    best_i = 0
    for i, (pa, pb) in enumerate(zip(a, b)):
        d = math.dist((float(pa[0]), float(pa[1])), (float(pb[0]), float(pb[1])))
        if not math.isfinite(d):
            raise ValueError(f"Non-finite vertex distance at v={i}")
        if d > best:
            best = d
            best_i = i
    return best, best_i


def _summarize_trace_mesh_health(trace: Dict[str, Any]) -> Dict[str, Any]:
    totals = {"flipped": 0, "degenerate": 0, "unbound": 0, "double_transform": 0}
    first_bad: Optional[Dict[str, Any]] = None
    for fr in trace["frames"]:
        mh = fr["mesh_health"]
        for k in totals:
            v = int(mh[k])
            totals[k] += v
            if v > 0 and first_bad is None:
                first_bad = {"step": int(fr["step"]), "field": k, "count": v}
    return {
        "all_zero": all(v == 0 for v in totals.values()),
        "totals": totals,
        "first_violation": first_bad,
    }


def validate_mesh_weights_invariants(meshes_doc: Dict[str, Any], tol: float = 1e-4) -> Dict[str, Any]:
    errors: List[str] = []
    for mid, ms in sorted((meshes_doc.get("meshes") or {}).items()):
        if not bool(ms.get("skeleton_bound")):
            continue
        bw = ms.get("bone_weights") or {}
        nv = len(ms.get("vertices_local") or [])
        if not bw or nv == 0:
            errors.append(f"empty_weights:{mid}")
            continue
        sums = [0.0] * nv
        for bk, arr in bw.items():
            if len(arr) != nv:
                errors.append(f"weight_len_mismatch:{mid}:{bk}")
                continue
            for vi, wv in enumerate(arr):
                if type(wv) not in (int, float) or not math.isfinite(float(wv)):
                    errors.append(f"non_finite_weight:{mid}:{bk}:v{vi}")
                elif float(wv) < -1e-9:
                    errors.append(f"negative_weight:{mid}:{bk}:v{vi}={wv}")
                else:
                    sums[vi] += float(wv)
        for vi, s in enumerate(sums):
            if abs(s - 1.0) > tol:
                errors.append(f"weight_sum_violation:{mid}:v{vi}:sum={s:.6f}")
    return {"valid": len(errors) == 0, "errors": errors}


# ---------------------------------------------------------------------------
# 2. Controlled Fault Injection (F03) — Strictly Isolated From Repair Solver
# ---------------------------------------------------------------------------


def inject_f03_controlled_fault(
    rig_spec: Dict[str, Any],
    meshes_doc: Dict[str, Any],
    fault_part: str,
) -> Tuple[Dict[str, Any], Dict[str, Any], Dict[str, Any]]:
    """Create a deep-copied rig/meshes pair with ONE controlled F03 fault injected BEFORE Godot."""
    rig = copy.deepcopy(rig_spec)
    meshes = copy.deepcopy(meshes_doc)

    if fault_part in ("left_shin", "right_shin"):
        side = "left" if fault_part == "left_shin" else "right"
        thigh_bone = f"{side}_thigh"
        ms = meshes["meshes"][fault_part]
        uv = ms["uv_px"]
        ys = [float(p[1]) for p in uv]
        ymid = 0.5 * (min(ys) + max(ys))
        w_shin = ms["bone_weights"][fault_part]
        w_thigh = ms["bone_weights"][thigh_bone]
        modified_vids: List[int] = []
        for vi, p in enumerate(uv):
            if float(w_shin[vi]) >= 0.8 and float(p[1]) >= ymid:
                w_thigh[vi] = round(float(w_thigh[vi]) + float(w_shin[vi]), 6)
                w_shin[vi] = 0.0
                modified_vids.append(vi)
        meta = {
            "fault_part": fault_part,
            "fault_kind": "shin_lower_half_weight_transfer_to_thigh",
            "uv_y_mid": ymid,
            "modified_vertex_count": len(modified_vids),
        }
        return rig, meshes, meta

    if fault_part in ("hem_front", "rear_hem"):
        dx = 24.0 if fault_part == "hem_front" else -24.0
        bone = next(b for b in rig["bones"] if b["id"] == fault_part)
        old_glob = list(bone["rest_global_position"])
        old_loc = list(bone["rest_local_position"])
        bone["head_px"] = [float(bone["head_px"][0]) + dx, float(bone["head_px"][1])]
        bone["rest_global_position"] = [float(old_glob[0]) + dx, float(old_glob[1])]
        bone["rest_local_position"] = [float(old_loc[0]) + dx, float(old_loc[1])]
        meta = {
            "fault_part": fault_part,
            "fault_kind": "hem_rest_pivot_x_shift",
            "dx_px": dx,
            "old_pivot_xy": old_glob,
            "faulted_pivot_xy": list(bone["rest_global_position"]),
        }
        return rig, meshes, meta

    raise ValueError(f"Unsupported F03 fault_part: {fault_part!r}")


# ---------------------------------------------------------------------------
# 3. Blinded Local Repair Solver & Reversible Patch Engine (F03 & F04)
# ---------------------------------------------------------------------------


def _point_to_segment_dist(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> Tuple[float, float]:
    """Return `(euclidean_dist_to_segment, normalized_projection_t_along_AB)`."""
    vx, vy = bx - ax, by - ay
    seg_len_sq = vx * vx + vy * vy
    if seg_len_sq <= 1e-12:
        return math.hypot(px - ax, py - ay), 0.0
    t_unclamped = ((px - ax) * vx + (py - ay) * vy) / seg_len_sq
    t_clamped = max(0.0, min(1.0, t_unclamped))
    cx = ax + t_clamped * vx
    cy = ay + t_clamped * vy
    return math.hypot(px - cx, py - cy), t_unclamped


def _compute_even_bone_deltas(
    rig_spec: Dict[str, Any],
    poses_doc: Dict[str, Any],
    even_steps: Sequence[int],
) -> Dict[int, Dict[str, Tuple[float, float, float, float, float, float]]]:
    """Compute pure-Python bone delta transforms for even steps ONLY from current `rig_spec`."""
    from processing.motion_checks_e import _mat2d, _mat2d_inv, _mat2d_mul, _topological_bone_order

    bones_ord = _topological_bone_order(list(rig_spec["bones"]))
    rest_g: Dict[str, Tuple[float, float, float, float, float, float]] = {}
    rest_ginv: Dict[str, Tuple[float, float, float, float, float, float]] = {}
    for b in bones_ord:
        bid = str(b["id"])
        t_loc = _mat2d(float(b.get("rest_local_rotation_rad", 0.0)), float(b["rest_local_position"][0]), float(b["rest_local_position"][1]))
        t_g = t_loc if b["parent"] is None else _mat2d_mul(rest_g[str(b["parent"])], t_loc)
        rest_g[bid] = t_g
        rest_ginv[bid] = _mat2d_inv(t_g)

    out: Dict[int, Dict[str, Tuple[float, float, float, float, float, float]]] = {}
    poses = poses_doc["poses"]
    for st in even_steps:
        p = poses[st]
        rots = p.get("bone_rot_deg") or {}
        offs = p.get("bone_offset_px") or {}
        pg: Dict[str, Tuple[float, float, float, float, float, float]] = {}
        bd: Dict[str, Tuple[float, float, float, float, float, float]] = {}
        for b in bones_ord:
            bid = str(b["id"])
            lx, ly = float(b["rest_local_position"][0]), float(b["rest_local_position"][1])
            lr = float(b.get("rest_local_rotation_rad", 0.0))
            if bid in offs:
                lx += float(offs[bid][0])
                ly += float(offs[bid][1])
            if bid in rots:
                lr = math.radians(float(rots[bid]))
            t_loc = _mat2d(lr, lx, ly)
            t_g = t_loc if b["parent"] is None else _mat2d_mul(pg[str(b["parent"])], t_loc)
            pg[bid] = t_g
            bd[bid] = _mat2d_mul(t_g, rest_ginv[bid])
        out[st] = bd
    return out


def propose_blinded_local_repair(
    cur_rig_spec: Dict[str, Any],
    cur_meshes_doc: Dict[str, Any],
    part_graph_doc: Dict[str, Any],
    poses_doc: Dict[str, Any],
    even_frames_by_step: Dict[int, Dict[str, Any]],
    *,
    config: Dict[str, Any] = DEFAULT_M2_03F_CONFIG,
) -> Dict[str, Any]:
    """Propose local reversible weight & anchor repairs STRICTLY from current rig, verified part_graph
    anchors/geometry, bone segments, and even-step (`step % 2 == 0`) Godot observations.

    NEVER receives clean rig, fault name, fault offset, changed vertex list, or odd-step frames!
    """
    from processing.motion_checks_e import _mat2d_apply

    sp = config["solver_params"]
    distal_proj_min = float(sp["shin_distal_proj_min_ratio"])
    shin_err_trig = float(sp["shin_even_error_trigger_px"])
    hem_anc_trig = float(sp["hem_anchor_error_trigger_px"])
    hem_even_trig = float(sp["hem_even_motion_trigger_px"])

    # Verify solver ONLY received even steps!
    even_steps = sorted(even_frames_by_step.keys())
    if any(st % 2 != 0 for st in even_steps):
        raise ValueError("Blinded repair solver must ONLY receive even steps (step % 2 == 0).")

    bones_by_id = {str(b["id"]): b for b in cur_rig_spec["bones"]}
    pg_anchors: Dict[str, List[float]] = {}
    for p in part_graph_doc.get("parts") or []:
        ancs = p.get("anchors") or []
        if ancs and isinstance(ancs[0].get("xy"), list) and len(ancs[0]["xy"]) == 2:
            pg_anchors[str(p["id"])] = [float(ancs[0]["xy"][0]), float(ancs[0]["xy"][1])]

    even_deltas = _compute_even_bone_deltas(cur_rig_spec, poses_doc, even_steps)

    weight_edits: List[Dict[str, Any]] = []
    anchor_edits: List[Dict[str, Any]] = []

    # 1. Local lower-limb weight anomaly detection & repair (using bone geometry + even-step motion)
    for mid, ms in sorted((cur_meshes_doc.get("meshes") or {}).items()):
        if not bool(ms.get("skeleton_bound")) or bool(ms.get("is_patch")):
            continue
        if mid not in bones_by_id:
            continue
        child_b = bones_by_id[mid]
        parent_id = child_b.get("parent")
        if not parent_id or parent_id not in bones_by_id:
            continue
        bw = ms.get("bone_weights") or {}
        if mid not in bw or parent_id not in bw:
            continue
        # Only apply rigid-distal limb rule to child limb bones that have a downstream distal bone (e.g. shin -> boot)
        if not (child_b.get("children") or []):
            continue
        parent_b = bones_by_id[parent_id]

        c_head = child_b["head_px"]
        c_tail = child_b["tail_px"]
        p_head = parent_b["head_px"]
        p_tail = parent_b["tail_px"]
        uv = ms["uv_px"]

        for vi, pt in enumerate(uv):
            vx, vy = float(pt[0]), float(pt[1])
            d_child, proj_t = _point_to_segment_dist(vx, vy, float(c_head[0]), float(c_head[1]), float(c_tail[0]), float(c_tail[1]))
            d_parent, _ = _point_to_segment_dist(vx, vy, float(p_head[0]), float(p_head[1]), float(p_tail[0]), float(p_tail[1]))

            # Distal segment strictly closer to child bone than parent bone
            if proj_t <= distal_proj_min or d_child >= d_parent:
                continue

            # Measure max even-step tracking error between observed Godot vertex and rigid child-bone motion
            max_even_err = 0.0
            for st in even_steps:
                obs_xy = even_frames_by_step[st]["meshes"][mid][vi]
                exp_child_xy = _mat2d_apply(even_deltas[st][mid], vx, vy)
                err = math.dist((float(obs_xy[0]), float(obs_xy[1])), exp_child_xy)
                if err > max_even_err:
                    max_even_err = err

            if max_even_err > shin_err_trig:
                old_w = {bk: float(bw[bk][vi]) for bk in sorted(bw.keys())}
                new_w = {bk: (1.0 if bk == mid else 0.0) for bk in sorted(bw.keys())}
                weight_edits.append({
                    "mesh_id": mid,
                    "region_id": f"reg_{mid}_main",
                    "vertex_index": vi,
                    "uv_xy": [vx, vy],
                    "proj_t_along_child_bone": round(proj_t, 4),
                    "even_step_error_before_px": round(max_even_err, 4),
                    "old_weights": old_w,
                    "new_weights": new_w,
                    "reason": "distal_limb_vertex_misbound_to_parent_bone_detected_on_even_steps",
                })

    # 2. Local hem/drapery anchor alignment (using verified part_graph anchor + parent bone + even-step seam error)
    for b in cur_rig_spec["bones"]:
        bid = str(b["id"])
        parent_id = b.get("parent")
        if not parent_id or parent_id not in bones_by_id:
            continue
        pg_pid = f"part_{bid}"
        if pg_pid not in pg_anchors:
            continue
        # Only inspect secondary drape/leaf bones attached to an anchor parent without downstream bone chain
        if b.get("children"):
            continue
        target_xy = pg_anchors[pg_pid]
        cur_xy = [float(b["rest_global_position"][0]), float(b["rest_global_position"][1])]
        anc_err = math.dist(cur_xy, target_xy)
        if anc_err <= hem_anc_trig:
            continue

        # Confirm on even steps that rotating this bone causes measurable drift (> 1 px) at the verified anchor!
        max_anchor_drift = 0.0
        for st in even_steps:
            rot_deg = float((poses_doc["poses"][st].get("bone_rot_deg") or {}).get(bid, 0.0))
            if abs(rot_deg) <= 1e-6:
                continue
            moved_target = _mat2d_apply(even_deltas[st][bid], target_xy[0], target_xy[1])
            d_anc = math.dist(moved_target, (target_xy[0], target_xy[1]))
            if d_anc > max_anchor_drift:
                max_anchor_drift = d_anc

        if max_anchor_drift > hem_even_trig:
            parent_glob = bones_by_id[parent_id]["rest_global_position"]
            new_local = [
                round(float(target_xy[0]) - float(parent_glob[0]), 6),
                round(float(target_xy[1]) - float(parent_glob[1]), 6),
            ]
            anchor_edits.append({
                "bone_id": bid,
                "mesh_id": bid,
                "region_id": f"reg_{bid}_main",
                "parent_bone_id": parent_id,
                "verified_anchor_source": f"part_graph:front_fix1/{pg_pid}/anchor_0",
                "old_head_px": list(b["head_px"]),
                "new_head_px": list(target_xy),
                "old_rest_global_position": list(b["rest_global_position"]),
                "new_rest_global_position": list(target_xy),
                "old_rest_local_position": list(b["rest_local_position"]),
                "new_rest_local_position": new_local,
                "anchor_offset_before_px": round(anc_err, 4),
                "even_step_anchor_drift_before_px": round(max_anchor_drift, 4),
                "reason": "bone_pivot_displaced_from_verified_part_graph_anchor_with_even_step_seam_drift",
            })

    return {
        "patch_version": M2_03F_VERSION,
        "reversible": True,
        "optimization_steps_used": even_steps,
        "has_changes": bool(weight_edits or anchor_edits),
        "weight_edit_count": len(weight_edits),
        "anchor_edit_count": len(anchor_edits),
        "weight_edits": weight_edits,
        "anchor_edits": anchor_edits,
    }


def apply_local_patch(
    rig_spec: Dict[str, Any],
    meshes_doc: Dict[str, Any],
    patch: Dict[str, Any],
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    rig = copy.deepcopy(rig_spec)
    meshes = copy.deepcopy(meshes_doc)
    for we in patch.get("weight_edits") or []:
        bw = meshes["meshes"][we["mesh_id"]]["bone_weights"]
        vi = int(we["vertex_index"])
        for bk, val in we["new_weights"].items():
            bw[bk][vi] = float(val)
    bones_by_id = {str(b["id"]): b for b in rig["bones"]}
    for ae in patch.get("anchor_edits") or []:
        b = bones_by_id[ae["bone_id"]]
        b["head_px"] = list(ae["new_head_px"])
        b["rest_global_position"] = list(ae["new_rest_global_position"])
        b["rest_local_position"] = list(ae["new_rest_local_position"])
    return rig, meshes


def revert_local_patch(
    rig_spec: Dict[str, Any],
    meshes_doc: Dict[str, Any],
    patch: Dict[str, Any],
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    rig = copy.deepcopy(rig_spec)
    meshes = copy.deepcopy(meshes_doc)
    for we in patch.get("weight_edits") or []:
        bw = meshes["meshes"][we["mesh_id"]]["bone_weights"]
        vi = int(we["vertex_index"])
        for bk, val in we["old_weights"].items():
            bw[bk][vi] = float(val)
    bones_by_id = {str(b["id"]): b for b in rig["bones"]}
    for ae in patch.get("anchor_edits") or []:
        b = bones_by_id[ae["bone_id"]]
        b["head_px"] = list(ae["old_head_px"])
        b["rest_global_position"] = list(ae["old_rest_global_position"])
        b["rest_local_position"] = list(ae["old_rest_local_position"])
    return rig, meshes


def _score_rig_even_objective(
    rig_spec: Dict[str, Any],
    meshes_doc: Dict[str, Any],
    part_graph_doc: Dict[str, Any],
    poses_doc: Dict[str, Any],
    trace: Dict[str, Any],
) -> Dict[str, Any]:
    """Blind objective on even steps (NO clean rig!): measures distal shin tracking error + verified hem anchor drift + mesh health."""
    even_steps = [i for i in range(len(poses_doc["poses"])) if i % 2 == 0]
    even_map = {st: trace["frames"][st] for st in even_steps}
    probe_patch = propose_blinded_local_repair(rig_spec, meshes_doc, part_graph_doc, poses_doc, even_map)
    mh = _summarize_trace_mesh_health(trace)
    w_inv = validate_mesh_weights_invariants(meshes_doc)
    max_shin_err = max((e["even_step_error_before_px"] for e in probe_patch["weight_edits"]), default=0.0)
    max_hem_err = max((e["even_step_anchor_drift_before_px"] for e in probe_patch["anchor_edits"]), default=0.0)
    return {
        "max_shin_even_err_px": max_shin_err,
        "max_hem_even_drift_px": max_hem_err,
        "total_anomaly_score_px": round(max_shin_err + max_hem_err, 6),
        "weight_anomalies": probe_patch["weight_edit_count"],
        "anchor_anomalies": probe_patch["anchor_edit_count"],
        "mesh_health_ok": mh["all_zero"],
        "weights_valid": w_inv["valid"],
    }


# ---------------------------------------------------------------------------
# 4. Trace-Driven Visual Renderer: before.gif, after.gif, comparison.gif & 4 PNGs (F05)
# ---------------------------------------------------------------------------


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


def _warp_textured_mesh_onto_canvas(
    canvas_rgba: np.ndarray,
    tex_rgba: np.ndarray,
    uv_px: np.ndarray,
    def_xy: np.ndarray,
    triangles: Sequence[Sequence[int]],
    offset_x: float,
    offset_y: float,
) -> None:
    """Alpha-composite a deformed textured mesh onto `canvas_rgba` (float32 0..255) via exact triangle affine warps."""
    ch, cw = canvas_rgba.shape[:2]
    th, tw = tex_rgba.shape[:2]
    for tri in triangles:
        i0, i1, i2 = int(tri[0]), int(tri[1]), int(tri[2])
        src_pts = np.array([uv_px[i0], uv_px[i1], uv_px[i2]], dtype=np.float32)
        dst_pts = np.array(
            [
                [def_xy[i0][0] + offset_x, def_xy[i0][1] + offset_y],
                [def_xy[i1][0] + offset_x, def_xy[i1][1] + offset_y],
                [def_xy[i2][0] + offset_x, def_xy[i2][1] + offset_y],
            ],
            dtype=np.float32,
        )

        # Skip degenerate triangles
        area = 0.5 * (
            (dst_pts[1, 0] - dst_pts[0, 0]) * (dst_pts[2, 1] - dst_pts[0, 1])
            - (dst_pts[1, 1] - dst_pts[0, 1]) * (dst_pts[2, 0] - dst_pts[0, 0])
        )
        if abs(area) < 1e-4:
            continue

        sx0 = max(0, int(math.floor(float(src_pts[:, 0].min()))))
        sy0 = max(0, int(math.floor(float(src_pts[:, 1].min()))))
        sx1 = min(tw, int(math.ceil(float(src_pts[:, 0].max()))) + 1)
        sy1 = min(th, int(math.ceil(float(src_pts[:, 1].max()))) + 1)
        if sx1 <= sx0 or sy1 <= sy0:
            continue

        dx0 = max(0, int(math.floor(float(dst_pts[:, 0].min()))))
        dy0 = max(0, int(math.floor(float(dst_pts[:, 1].min()))))
        dx1 = min(cw, int(math.ceil(float(dst_pts[:, 0].max()))) + 1)
        dy1 = min(ch, int(math.ceil(float(dst_pts[:, 1].max()))) + 1)
        if dx1 <= dx0 or dy1 <= dy0:
            continue

        src_crop = tex_rgba[sy0:sy1, sx0:sx1]
        src_rel = src_pts - np.array([sx0, sy0], dtype=np.float32)
        dst_rel = dst_pts - np.array([dx0, dy0], dtype=np.float32)

        M = cv2.getAffineTransform(src_rel, dst_rel)
        dw, dh = dx1 - dx0, dy1 - dy0
        warped = cv2.warpAffine(
            src_crop,
            M,
            (dw, dh),
            flags=cv2.INTER_LINEAR,
            borderMode=cv2.BORDER_CONSTANT,
            borderValue=(0, 0, 0, 0),
        )

        mask = np.zeros((dh, dw), dtype=np.uint8)
        cv2.fillConvexPoly(mask, np.rint(dst_rel).astype(np.int32), 255)
        w_alpha = (warped[:, :, 3].astype(np.float32) / 255.0) * (mask.astype(np.float32) / 255.0)
        nz = w_alpha > 1e-4
        if not np.any(nz):
            continue

        dst_patch = canvas_rgba[dy0:dy1, dx0:dx1]
        a_s = w_alpha[nz, None]
        a_d = dst_patch[nz, 3:4] / 255.0
        out_a = a_s + a_d * (1.0 - a_s)
        safe_a = np.maximum(out_a, 1e-6)
        out_rgb = (warped[nz, :3].astype(np.float32) * a_s + dst_patch[nz, :3] * a_d * (1.0 - a_s)) / safe_a
        dst_patch[nz, :3] = out_rgb
        dst_patch[nz, 3:4] = out_a * 255.0


def _render_scene_from_trace_frame(
    frame_meshes: Dict[str, List[List[float]]],
    render_layers: List[Dict[str, Any]],
    *,
    canvas_w: int,
    canvas_h: int,
    offset_x: float,
    offset_y: float,
    only_mesh_ids: Optional[Sequence[str]] = None,
    bg_rgb: Tuple[int, int, int] = (28, 34, 46),
) -> Image.Image:
    buf = np.zeros((canvas_h, canvas_w, 4), dtype=np.float32)
    allowed = set(only_mesh_ids) if only_mesh_ids is not None else None
    for layer in render_layers:
        mid = layer["mesh_id"]
        if allowed is not None and mid not in allowed:
            continue
        coords = frame_meshes.get(mid)
        if not coords:
            continue
        _warp_textured_mesh_onto_canvas(
            buf,
            layer["tex_rgba"],
            layer["uv_px"],
            coords,
            layer["triangles"],
            offset_x,
            offset_y,
        )

    bg = np.zeros((canvas_h, canvas_w, 3), dtype=np.float32)
    bg[:, :, 0] = bg_rgb[0]
    bg[:, :, 1] = bg_rgb[1]
    bg[:, :, 2] = bg_rgb[2]
    a = np.clip(buf[:, :, 3:4] / 255.0, 0.0, 1.0)
    rgb = np.clip(buf[:, :, :3] * a + bg * (1.0 - a), 0.0, 255.0).astype(np.uint8)
    return Image.fromarray(rgb, mode="RGB")


def render_f05_gifs_and_closeups(
    out_dir: Path,
    bundle_dir: Path,
    meshes_doc: Dict[str, Any],
    segment_traces_before: Dict[str, Dict[str, Any]],
    segment_traces_after: Dict[str, Dict[str, Any]],
    probe_frame_errors: Dict[str, Dict[str, List[float]]],
    *,
    config: Dict[str, Any] = DEFAULT_M2_03F_CONFIG,
) -> Dict[str, Any]:
    """Render `before.gif`, `after.gif`, `comparison.gif` (48 frames, 100 ms, loop=0) and 4 close-up PNGs
    directly from the exact Godot-measured deformed traces using all approved `B_axilla_C_rear_hem` layers + patches.
    """
    # Load all approved B_axilla_C_rear_hem layers + M2-03B patches in exact Godot z_index order
    render_layers: List[Dict[str, Any]] = []
    for mid, ms in (meshes_doc.get("meshes") or {}).items():
        if "B_axilla_C_rear_hem" not in (ms.get("variants") or []):
            continue
        if mid in EXCLUDED_MODE_C_THIGH_PATCHES:
            continue
        tex_p = bundle_dir / str(ms["texture"])
        if not tex_p.is_file():
            continue
        render_layers.append({
            "z_index": int(ms["z_index"]),
            "mesh_id": mid,
            "tex_rgba": _load_rgba(tex_p),
            "uv_px": np.asarray(ms["uv_px"], dtype=np.float32),
            "triangles": ms["triangles"],
        })
    render_layers.sort(key=lambda r: (r["z_index"], r["mesh_id"]))

    # Full-body + feet camera framing (canonical 349x887 -> padded 540x940 -> scaled cleanly to 360x627)
    raw_w, raw_h = 540, 940
    off_x, off_y = 96.0, 24.0
    panel_w, panel_h = 360, 626
    inset_sz = 190
    header_h = 64
    footer_h = 36

    font_title = _load_font(18, bold=True)
    font_sub = _load_font(14, bold=True)
    font_small = _load_font(13, bold=False)

    seg_meta = [
        ("left_shin", "Đoạn 1/4 · Chân trái (khung 0–11)", (210, 560, 390, 845), None),
        ("right_shin", "Đoạn 2/4 · Chân phải (khung 12–23)", (0, 555, 180, 845), None),
        ("hem_front", "Đoạn 3/4 · Tà trước (khung 24–35)", (105, 310, 265, 515), None),
        ("rear_hem", "Đoạn 4/4 · Tà sau (khung 36–47 · tách lớp)", (95, 320, 275, 540), ["belt", "rear_hem", "patch_rear_hem_C"]),
    ]

    before_frames: List[Image.Image] = []
    after_frames: List[Image.Image] = []
    comp_frames: List[Image.Image] = []
    closeup_paths: Dict[int, Path] = {}
    closeup_set = set(config["gif"]["closeup_frames"])

    for i in range(48):
        seg_idx = i // 12
        fault_part, seg_label_vi, zoom_box, isolated_layers = seg_meta[seg_idx]
        tr_b = segment_traces_before[fault_part]["frames"][i]
        tr_a = segment_traces_after[fault_part]["frames"][i]
        err_b = probe_frame_errors[fault_part]["before"][i]
        err_a = probe_frame_errors[fault_part]["after"][i]

        def _make_single_card(tr_frame: Dict[str, Any], is_before: bool, err_px: float) -> Image.Image:
            full_raw = _render_scene_from_trace_frame(tr_frame["meshes"], render_layers, canvas_w=raw_w, canvas_h=raw_h, offset_x=off_x, offset_y=off_y)

            # Build magnified / isolated inset (specifically isolates rear_hem in segment 3 so occluded rear hem is crystal clear!)
            zx0, zy0, zx1, zy1 = zoom_box
            if isolated_layers is not None:
                iso_raw = _render_scene_from_trace_frame(
                    tr_frame["meshes"],
                    render_layers,
                    canvas_w=raw_w,
                    canvas_h=raw_h,
                    offset_x=off_x,
                    offset_y=off_y,
                    only_mesh_ids=isolated_layers,
                    bg_rgb=(20, 26, 38),
                )
                crop_src = iso_raw
                inset_title = "Tách lớp tà sau (phóng to)"
            else:
                crop_src = full_raw
                inset_title = "Phóng to vùng lỗi"

            cx0 = max(0, int(zx0 + off_x))
            cy0 = max(0, int(zy0 + off_y))
            cx1 = min(raw_w, int(zx1 + off_x))
            cy1 = min(raw_h, int(zy1 + off_y))
            inset_crop = crop_src.crop((cx0, cy0, cx1, cy1)).resize((inset_sz, inset_sz), Image.Resampling.BILINEAR)

            # Draw active pivot crosshair on inset for hem segments
            if fault_part in ("hem_front", "rear_hem"):
                bgp = tr_frame["bone_global_positions"].get(fault_part)
                if bgp:
                    px_in = (float(bgp[0]) + off_x - cx0) * (inset_sz / max(1, cx1 - cx0))
                    py_in = (float(bgp[1]) + off_y - cy0) * (inset_sz / max(1, cy1 - cy0))
                    idraw = ImageDraw.Draw(inset_crop)
                    col_p = (255, 85, 85) if is_before else (75, 235, 160)
                    idraw.ellipse((px_in - 5, py_in - 5, px_in + 5, py_in + 5), outline=col_p, width=2)
                    idraw.line((px_in - 10, py_in, px_in + 10, py_in), fill=col_p, width=2)
                    idraw.line((px_in, py_in - 10, px_in, py_in + 10), fill=col_p, width=2)

            main_img = full_raw.resize((panel_w, panel_h), Image.Resampling.BILINEAR)
            card_w = panel_w + inset_sz + 24
            card_h = header_h + panel_h + footer_h
            card = Image.new("RGB", (card_w, card_h), (20, 24, 34))
            draw = ImageDraw.Draw(card)

            # Header bar
            accent = (210, 65, 65) if is_before else (42, 168, 118)
            draw.rectangle((0, 0, card_w, header_h), fill=(26, 31, 44))
            draw.rectangle((0, header_h - 3, card_w, header_h), fill=accent)
            title = "TRƯỚC SỬA · Lỗi giả lập" if is_before else "SAU SỬA · Đã vá cục bộ"
            draw.text((14, 8), title, fill=(255, 150, 150) if is_before else (120, 245, 185), font=font_title)
            draw.text((14, 34), f"{seg_label_vi}  |  Khung {i:02d}/47", fill=(225, 232, 244), font=font_sub)

            # Main full-body panel (full figure + feet)
            card.paste(main_img, (8, header_h + 4))
            draw.rectangle((8, header_h + 4, 8 + panel_w, header_h + 4 + panel_h), outline=(65, 76, 98), width=1)

            # Right inset panel
            ix = panel_w + 16
            iy = header_h + 28
            draw.text((ix, header_h + 8), inset_title, fill=(210, 220, 236), font=font_small)
            card.paste(inset_crop, (ix, iy))
            draw.rectangle((ix, iy, ix + inset_sz, iy + inset_sz), outline=accent, width=2)

            # Live numeric error readout under inset
            err_color = (255, 120, 120) if err_px > 1.0 else (120, 245, 185)
            draw.text((ix, iy + inset_sz + 14), f"Vùng: {fault_part}", fill=(205, 214, 230), font=font_small)
            draw.text((ix, iy + inset_sz + 36), f"Sai lệch max: {err_px:.2f} px", fill=err_color, font=font_sub)
            draw.text((ix, iy + inset_sz + 58), "Ngưỡng đạt: <= 1.00 px", fill=(160, 172, 192), font=font_small)
            if isolated_layers is not None:
                draw.text((ix, iy + inset_sz + 86), "Tâm xoay neo:", fill=(180, 192, 212), font=font_small)
                draw.text((ix, iy + inset_sz + 104), "Đỏ = lệch giả lập" if is_before else "Xanh = đã cân neo", fill=err_color, font=font_small)

            # Footer
            draw.text((14, card_h - 26), "Nguồn: Trace đo Godot headless (B_axilla_C_rear_hem + lớp vá M2-03B)", fill=(150, 162, 182), font=font_small)
            return card

        card_b = _make_single_card(tr_b, True, err_b)
        card_a = _make_single_card(tr_a, False, err_a)
        before_frames.append(card_b)
        after_frames.append(card_a)

        # Side-by-side comparison frame (exact same pose, camera, scale, background, layer order & patches)
        gap = 12
        comp_w = card_b.width + card_a.width + gap
        comp_h = card_b.height
        comp = Image.new("RGB", (comp_w, comp_h), (14, 17, 24))
        comp.paste(card_b, (0, 0))
        comp.paste(card_a, (card_b.width + gap, 0))
        comp_frames.append(comp)

        if i in closeup_set:
            p_png = out_dir / f"compare_frame_{i:02d}.png"
            comp.save(p_png, format="PNG")
            closeup_paths[i] = p_png

    # Save exact 48-frame GIFs with 100 ms/frame, loop=0, optimize=False (prevents frame coalescing!)
    gif_paths: Dict[str, Path] = {}
    for name, frames_list in (
        ("before", before_frames),
        ("after", after_frames),
        ("comparison", comp_frames),
    ):
        gp = out_dir / f"{name}.gif"
        pal_frames = [fr.convert("P", palette=Image.Palette.ADAPTIVE, colors=256) for fr in frames_list]
        pal_frames[0].save(
            gp,
            format="GIF",
            save_all=True,
            append_images=pal_frames[1:],
            duration=100,
            loop=0,
            optimize=False,
            disposal=2,
        )
        gif_paths[name] = gp

    return {
        "gif_paths": {k: str(v.name) for k, v in gif_paths.items()},
        "gif_sha256": {k: sha256_file(v) for k, v in gif_paths.items()},
        "closeup_pngs": {str(k): str(v.name) for k, v in sorted(closeup_paths.items())},
        "closeup_sha256": {str(k): sha256_file(v) for k, v in sorted(closeup_paths.items())},
        "render_layers_count": len(render_layers),
    }


# ---------------------------------------------------------------------------
# 5. Locked Source Verification (F01) & Full M2-03F Pipeline Orchestrator
# ---------------------------------------------------------------------------


def _parse_codex_e_audit_log(audit_log_path: Path) -> Dict[str, Any]:
    p = Path(audit_log_path).resolve()
    if not p.is_file():
        raise FileNotFoundError(f"Missing Codex M2-03E audit.log: {p}")
    text = p.read_text(encoding="utf-8")
    key_to_fname = {
        "godot_raw_trace": "godot_raw_trace.json",
        "evidence": "evidence.json",
        "frozen_probes": "frozen_probes.json",
        "region_checks_e": "region_checks_e.json",
        "config_locked": "config_locked.json",
    }
    hashes: Dict[str, str] = {}
    for line in text.splitlines():
        m = re.match(r"^(godot_raw_trace|evidence|frozen_probes|region_checks_e|config_locked)\s+([0-9a-fA-F]{64})\b", line.strip())
        if m:
            hashes[key_to_fname[m.group(1)]] = m.group(2).lower()
    for fn in key_to_fname.values():
        if fn not in hashes:
            raise ValueError(f"Codex E audit.log missing SHA-256 for {fn}: {p}")
    return {
        "audit_log_path": str(p),
        "audit_log_sha256": sha256_file(p),
        "e_artifacts_sha256": hashes,
    }


def load_and_verify_m2_03f_inputs(
    *,
    e_manifest_path: Path = DEFAULT_E_MANIFEST,
    e_audit_log_path: Path = DEFAULT_E_AUDIT_LOG,
    d_manifest_path: Path = DEFAULT_D_MANIFEST,
    d_audit_log_path: Path = DEFAULT_D_AUDIT_LOG,
    b_manifest_path: Path = DEFAULT_FIX5_MANIFEST,
    b_inventory_path: Path = DEFAULT_FIX5_INVENTORY,
    expected_e_manifest_sha256: str = EXPECTED_E_MANIFEST_SHA256,
) -> Dict[str, Any]:
    e_mf_path = Path(e_manifest_path).resolve()
    e_aud_path = Path(e_audit_log_path).resolve()
    if not e_mf_path.is_file():
        raise FileNotFoundError(f"Missing M2-03E manifest: {e_mf_path}")
    if not e_aud_path.is_file():
        raise FileNotFoundError(f"Missing M2-03E audit.log: {e_aud_path}")

    e_lock = _parse_codex_e_audit_log(e_aud_path)
    e_errors: List[str] = []
    got_e_sha = sha256_file(e_mf_path).lower()
    if got_e_sha != expected_e_manifest_sha256.lower():
        e_errors.append(f"e_manifest_sha256_mismatch:expected={expected_e_manifest_sha256.lower()}:got={got_e_sha}")
    e_mf_doc = _read_json(e_mf_path)
    if e_mf_doc.get("status") != "completed_verified":
        e_errors.append(f"e_manifest_not_verified:status={e_mf_doc.get('status')}")

    e_dir = e_mf_path.parent
    for fname, exp_sha in sorted(e_lock["e_artifacts_sha256"].items()):
        fp = e_dir / fname
        if not fp.is_file():
            e_errors.append(f"missing_e_artifact:{fname}")
            continue
        got_sha = sha256_file(fp).lower()
        if got_sha != exp_sha:
            e_errors.append(f"e_artifact_sha256_mismatch:{fname}:expected={exp_sha}:got={got_sha}")
    if e_errors:
        raise ValueError(f"M2-03E source verification failed: {'; '.join(e_errors)}")

    # Reuse E's complete D + B fix5 + bundle_input_lock + 9 part_graphs verification!
    base_e = load_and_verify_m2_03e_inputs(
        d_manifest_path=d_manifest_path,
        d_audit_log_path=d_audit_log_path,
        b_manifest_path=b_manifest_path,
        b_inventory_path=b_inventory_path,
    )

    front_pg_path = base_e["b_manifest_path"].parent / "part_graphs/front_fix1/part_graph.json"
    front_pg_doc = _read_json(front_pg_path)

    base_e.update({
        "e_manifest_path": e_mf_path,
        "e_manifest_sha256": got_e_sha,
        "e_lock": e_lock,
        "front_part_graph_doc": front_pg_doc,
        "front_part_graph_path": front_pg_path,
    })
    return base_e


def _snapshot_m2_03f_protected(
    root: Path,
    verified: Dict[str, Any],
    benchmark_dir: Path,
) -> Dict[str, Optional[str]]:
    b_dir = verified["b_manifest_path"].parent
    targets: List[Path] = [
        verified["e_manifest_path"],
        Path(verified["e_lock"]["audit_log_path"]),
        verified["d_manifest_path"],
        Path(verified["d_lock"]["audit_log_path"]),
        verified["b_manifest_path"],
        b_dir / "bundle_input_lock.json",
        b_dir / "bundle/rig_spec.json",
        b_dir / "bundle/meshes.json",
        b_dir / "bundle/codex_sweep_poses.json",
        verified["b_inventory_path"],
        root / "scripts/accept_m203f.py",
        root / "scripts/accept_m203f_steps.py",
        root / "scripts/accept_m203e.py",
        root / "scripts/accept_m203d.py",
        root / "scripts/accept_m203c.py",
        root / "scripts/accept_m203c_inputs.py",
        root / "runs/auto/latest.json",
        root / "runs/m1/latest.json",
        root / "godot/studio/studio.tscn",
        root / "godot/studio/studio.gd",
        root / "godot/studio/asset_types.gd",
    ]
    targets.extend(verified["graph_paths"])
    for name in ("front", "crossed", "cape", "armor", "spear"):
        targets.append(benchmark_dir / name / "analysis.json")
        targets.append(benchmark_dir / name / "original.png")
    return {str(p.resolve()): (sha256_file(p) if p.is_file() else None) for p in targets}


def _atomic_write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    os.replace(tmp, path)


def generate_m2_03f_markdown_tables(manifest: Dict[str, Any]) -> str:
    lines: List[str] = []

    # Table 1: F02 Clean 48-Frame Sweep Results (6 target parts + 2 boots)
    lines.append("### Bảng 1 (F02). Kiểm tra bản sạch `front_fix1` trên 48 khung Godot headless (độc lập với đối chứng FK Python)\n")
    lines.append("| Vùng / Mesh | Sai số sạch vs FK Python (px) | Khung / Đỉnh xấu nhất | Dịch chuyển tối đa đoạn chủ động (px) | Trôi tối đa đoạn đối diện (px) | Trạng thái sạch |")
    lines.append("|---|---:|---|---:|---:|---|")
    for part in F02_TARGET_6_PARTS + BOOT_2_PARTS:
        c = manifest["f02_clean_summary"][part]
        lines.append(
            f"| `{part}` | `{c['clean_fk_max_error_px']:.6f}` | `step {c['clean_fk_worst_step']}` (`v={c['clean_fk_worst_vertex']}`) | "
            f"`{c['active_max_disp_px']:.3f}` | `{c['opposite_max_drift_px']:.6f}` | **`{c['status']}`** |"
        )

    # Table 2: F03/F04 Controlled Fault Probes (4/4 Before vs After on Even & Odd Steps)
    lines.append("\n### Bảng 2 (F03/F04). Đối chiếu 4 ca lỗi giả lập độc lập — Trước sửa vs Sau sửa (tối ưu trên bước chẵn, chấm độc lập bước lẻ)\n")
    lines.append("| Ca lỗi giả lập | Loại lỗi | Trước sửa (chẵn / lẻ, px) | Sau sửa (chẵn / lẻ, px) | Vùng khác lệch max (px) | Mesh health sau sửa | Hoàn tác khớp hash | Quyết định |")
    lines.append("|---|---|---:|---:|---:|---|---|---|")
    for part in F03_FAULT_4_PARTS:
        p = manifest["f03_f04_probes_summary"][part]
        ok = p["passed"]
        lines.append(
            f"| `{part}` | `{p['fault_kind']}` | `{p['before_even_max_px']:.3f}` / `{p['before_odd_max_px']:.3f}` | "
            f"**`{p['after_even_max_px']:.6f}`** / **`{p['after_odd_max_px']:.6f}`** | "
            f"`{p['non_target_max_error_px']:.6f}` | `{'0 lỗi' if p['after_mesh_health_ok'] else 'LỖI'}` | "
            f"`{'khớp' if p['rollback_hash_exact'] else 'LỖI'}` | {'**ĐẠT (GIỮ VÁ)**' if ok else '**LỖI**'} |"
        )

    return "\n".join(lines) + "\n"


def run_m2_03f_pipeline(
    out_dir: Path,
    *,
    e_manifest_path: Path = DEFAULT_E_MANIFEST,
    e_audit_log_path: Path = DEFAULT_E_AUDIT_LOG,
    d_manifest_path: Path = DEFAULT_D_MANIFEST,
    d_audit_log_path: Path = DEFAULT_D_AUDIT_LOG,
    b_manifest_path: Path = DEFAULT_FIX5_MANIFEST,
    b_inventory_path: Path = DEFAULT_FIX5_INVENTORY,
    benchmark_dir: Path = DEFAULT_BENCHMARK_DIR,
    godot_exe: Optional[Path] = None,
    config: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Run full M2-03F v1 pipeline (F01–F06) into an isolated `runs/m2-03f/<id>/` directory."""
    out_dir = Path(out_dir).resolve()
    if out_dir.exists() and any(out_dir.iterdir()):
        raise FileExistsError(f"Refusing to overwrite non-empty M2-03F output directory: {out_dir}")

    t0 = time.perf_counter()
    now_iso = dt.datetime.now(dt.timezone.utc).isoformat()
    cfg = copy.deepcopy(config if config is not None else DEFAULT_M2_03F_CONFIG)
    logs: List[str] = [f"[{now_iso}] Starting M2-03F ({M2_03F_VERSION})"]

    # 1. F01: Verify ALL locked inputs (E + D + B fix5 + bundle lock) BEFORE running Godot
    verified = load_and_verify_m2_03f_inputs(
        e_manifest_path=e_manifest_path,
        e_audit_log_path=e_audit_log_path,
        d_manifest_path=d_manifest_path,
        d_audit_log_path=d_audit_log_path,
        b_manifest_path=b_manifest_path,
        b_inventory_path=b_inventory_path,
    )
    before_hashes = _snapshot_m2_03f_protected(ROOT, verified, Path(benchmark_dir))
    rig_clean = verified["rig_spec"]
    meshes_clean = verified["meshes_doc"]
    pg_front = verified["front_part_graph_doc"]
    poses_48 = build_f02_48_poses()
    logs.append(
        f"Verified locked sources: E={verified['e_manifest_sha256'][:16]} D={verified['d_manifest_sha256'][:16]} "
        f"bundle_lock={verified['bundle_input_lock_sha256'][:16]}"
    )

    # Lock config & 48-frame poses BEFORE running Godot
    out_dir.mkdir(parents=True, exist_ok=True)
    cfg_path = out_dir / "config_locked.json"
    poses_48_path = out_dir / "poses_48.json"
    _atomic_write_json(cfg_path, cfg)
    _atomic_write_json(poses_48_path, poses_48)
    cfg_sha = sha256_file(cfg_path)
    poses_48_sha = sha256_file(poses_48_path)

    godot_logs: List[str] = []
    trace_verifications: List[Dict[str, Any]] = []

    # 2. F02: Run Godot headless on untouched clean rig across 48 frames + check against independent Python FK
    clean_run = run_godot_f48_probe(rig_clean, meshes_clean, poses_48, label="clean", godot_exe=godot_exe)
    clean_trace = clean_run["trace"]
    trace_verifications.append(clean_run["validation"])
    godot_logs.append("=== CLEAN 48-FRAME RUN ===\n" + clean_run["log_text"])

    clean_mh = _summarize_trace_mesh_health(clean_trace)
    clean_exp = compute_expected_pose_vertices(
        rig_clean,
        meshes_clean,
        poses_48,
        target_mesh_ids=F02_TARGET_6_PARTS + BOOT_2_PARTS,
    )

    # Segment map for active vs opposite stillness check
    active_ranges = {
        "left_thigh": range(0, 12),
        "left_shin": range(0, 12),
        "left_boot": range(0, 12),
        "right_thigh": range(12, 24),
        "right_shin": range(12, 24),
        "right_boot": range(12, 24),
        "hem_front": range(24, 36),
        "rear_hem": range(36, 48),
    }
    opposite_ranges = {
        "left_thigh": range(12, 24),
        "left_shin": range(12, 24),
        "left_boot": range(12, 24),
        "right_thigh": range(0, 12),
        "right_shin": range(0, 12),
        "right_boot": range(0, 12),
        "hem_front": range(36, 48),
        "rear_hem": range(24, 36),
    }

    f02_clean_summary: Dict[str, Dict[str, Any]] = {}
    clean_comparison_parts: Dict[str, List[List[List[float]]]] = {}
    f02_all_ok = clean_mh["all_zero"]

    for part in F02_TARGET_6_PARTS + BOOT_2_PARTS:
        frames_p = _extract_part_frames(clean_trace, part)
        if part in F02_TARGET_6_PARTS:
            clean_comparison_parts[part] = frames_p
        fk_max = -1.0
        fk_wstep = 0
        fk_wv = 0
        for st in range(48):
            d, vi = _frame_max_dist(frames_p[st], clean_exp[(part, st)])
            if d > fk_max:
                fk_max, fk_wstep, fk_wv = d, st, vi
        act_disp = max(_frame_max_dist(frames_p[0], frames_p[st])[0] for st in active_ranges[part])
        opp_drift = max(_frame_max_dist(frames_p[0], frames_p[st])[0] for st in opposite_ranges[part])
        ok_p = (fk_max <= 1.0 and act_disp > 2.0 and opp_drift <= 1.0)
        if not ok_p:
            f02_all_ok = False
        f02_clean_summary[part] = {
            "clean_fk_max_error_px": fk_max,
            "clean_fk_worst_step": fk_wstep,
            "clean_fk_worst_vertex": fk_wv,
            "active_max_disp_px": act_disp,
            "opposite_max_drift_px": opp_drift,
            "status": "pass" if ok_p else "fail",
        }

    # Verify blinded solver makes 0 edits on untouched clean rig (real rig has 0 detected weight/anchor faults!)
    clean_even_map = {st: clean_trace["frames"][st] for st in range(0, 48, 2)}
    clean_proposed_patch = propose_blinded_local_repair(rig_clean, meshes_clean, pg_front, poses_48, clean_even_map, config=cfg)
    clean_rig_untouched_ok = (not clean_proposed_patch["has_changes"])
    logs.append(
        f"F02 clean 48-frame check: all_ok={f02_all_ok} mesh_health_zero={clean_mh['all_zero']} "
        f"clean_real_faults_detected={clean_proposed_patch['weight_edit_count'] + clean_proposed_patch['anchor_edit_count']}"
    )

    # 3. F03 & F04: Run 4 independent controlled fault probes -> blinded even-step repair -> freeze -> Godot re-verify
    probes_comparison: Dict[str, Dict[str, List[List[List[float]]]]] = {}
    probes_summary: Dict[str, Dict[str, Any]] = {}
    patches_record: Dict[str, Dict[str, Any]] = {}
    seg_traces_before: Dict[str, Dict[str, Any]] = {}
    seg_traces_after: Dict[str, Dict[str, Any]] = {}
    probe_frame_errors: Dict[str, Dict[str, List[float]]] = {}
    repaired_rigs_for_e_reg: Dict[str, Tuple[Dict[str, Any], Dict[str, Any]]] = {}

    f03_f04_all_ok = True
    for part in F03_FAULT_4_PARTS:
        fault_rig, fault_meshes, fault_meta = inject_f03_controlled_fault(rig_clean, meshes_clean, part)
        fault_rig_sha = _json_sha256(fault_rig)
        fault_meshes_sha = _json_sha256(fault_meshes)

        # Measure faulted rig ("before") in Godot headless
        before_run = run_godot_f48_probe(fault_rig, fault_meshes, poses_48, label=f"probe_before:{part}", godot_exe=godot_exe)
        before_trace = before_run["trace"]
        trace_verifications.append(before_run["validation"])
        godot_logs.append(f"=== PROBE BEFORE: {part} ===\n" + before_run["log_text"])
        seg_traces_before[part] = before_trace

        # Blinded local repair solver sees ONLY current faulted rig + part_graph + even steps!
        before_even_map = {st: before_trace["frames"][st] for st in range(0, 48, 2)}
        patch = propose_blinded_local_repair(fault_rig, fault_meshes, pg_front, poses_48, before_even_map, config=cfg)

        # Freeze patch -> apply -> re-run Godot headless ("after") -> verify reversibility
        repaired_rig, repaired_meshes = apply_local_patch(fault_rig, fault_meshes, patch)
        reverted_rig, reverted_meshes = revert_local_patch(repaired_rig, repaired_meshes, patch)
        rollback_ok = (
            _json_sha256(reverted_rig) == fault_rig_sha and _json_sha256(reverted_meshes) == fault_meshes_sha
        )
        repaired_w_inv = validate_mesh_weights_invariants(repaired_meshes)

        after_run = run_godot_f48_probe(repaired_rig, repaired_meshes, poses_48, label=f"probe_after:{part}", godot_exe=godot_exe)
        after_trace = after_run["trace"]
        trace_verifications.append(after_run["validation"])
        godot_logs.append(f"=== PROBE AFTER: {part} ===\n" + after_run["log_text"])
        seg_traces_after[part] = after_trace
        after_mh = _summarize_trace_mesh_health(after_trace)

        # Independent scorer compares against clean trace (strictly outside solver!)
        clean_p = clean_comparison_parts[part]
        before_p = _extract_part_frames(before_trace, part)
        after_p = _extract_part_frames(after_trace, part)

        b_errs = [_frame_max_dist(clean_p[st], before_p[st])[0] for st in range(48)]
        a_errs = [_frame_max_dist(clean_p[st], after_p[st])[0] for st in range(48)]
        probe_frame_errors[part] = {"before": b_errs, "after": a_errs}

        b_even, b_odd = max(b_errs[::2]), max(b_errs[1::2])
        a_even, a_odd = max(a_errs[::2]), max(a_errs[1::2])

        # Check all non-target regions (other 5 parts + 2 boots) stay <= 1.0 px vs clean!
        non_target_max = 0.0
        for other in F02_TARGET_6_PARTS + BOOT_2_PARTS:
            if other == part:
                continue
            oc = _extract_part_frames(clean_trace, other)
            oa = _extract_part_frames(after_trace, other)
            for st in range(48):
                d, _ = _frame_max_dist(oc[st], oa[st])
                if d > non_target_max:
                    non_target_max = d

        # Check blinded even-step objective improved strictly
        score_before = _score_rig_even_objective(fault_rig, fault_meshes, pg_front, poses_48, before_trace)
        score_after = _score_rig_even_objective(repaired_rig, repaired_meshes, pg_front, poses_48, after_trace)

        passed = (
            b_even > 2.0
            and b_odd > 2.0
            and a_even <= 1.0
            and a_odd <= 1.0
            and non_target_max <= 1.0
            and after_mh["all_zero"]
            and repaired_w_inv["valid"]
            and rollback_ok
            and score_after["total_anomaly_score_px"] < score_before["total_anomaly_score_px"]
        )
        if not passed:
            f03_f04_all_ok = False

        probes_comparison[part] = {"before": before_p, "after": after_p}
        probes_summary[part] = {
            "fault_kind": fault_meta["fault_kind"],
            "before_even_max_px": b_even,
            "before_odd_max_px": b_odd,
            "after_even_max_px": a_even,
            "after_odd_max_px": a_odd,
            "non_target_max_error_px": non_target_max,
            "after_mesh_health_ok": after_mh["all_zero"],
            "after_weights_valid": repaired_w_inv["valid"],
            "rollback_hash_exact": rollback_ok,
            "blind_score_before_px": score_before["total_anomaly_score_px"],
            "blind_score_after_px": score_after["total_anomaly_score_px"],
            "patch_weight_edits": patch["weight_edit_count"],
            "patch_anchor_edits": patch["anchor_edit_count"],
            "decision": "accept_patch" if passed else "reject_patch",
            "passed": passed,
        }
        patches_record[part] = {
            "decision": "accepted" if passed else "rejected",
            "before_rig_sha256": fault_rig_sha,
            "before_meshes_sha256": fault_meshes_sha,
            "after_rig_sha256": _json_sha256(repaired_rig),
            "after_meshes_sha256": _json_sha256(repaired_meshes),
            "rollback_verified": rollback_ok,
            "patch": patch,
        }
        repaired_rigs_for_e_reg[part] = (repaired_rig, repaired_meshes)
        logs.append(
            f"  [F03/F04 {part}] before=({b_even:.3f}/{b_odd:.3f}px) after=({a_even:.6f}/{a_odd:.6f}px) "
            f"non_target={non_target_max:.6f}px mesh_ok={after_mh['all_zero']} rollback={rollback_ok} -> {probes_summary[part]['decision']}"
        )

    # 4. F04: Harmful Candidate Auto-Rejection & Hash Rollback Proof
    base_rig_sha = _json_sha256(rig_clean)
    base_meshes_sha = _json_sha256(meshes_clean)
    base_score = _score_rig_even_objective(rig_clean, meshes_clean, pg_front, poses_48, clean_trace)
    hem_b = next(b for b in rig_clean["bones"] if b["id"] == "hem_front")
    harmful_patch = {
        "patch_version": M2_03F_VERSION,
        "reversible": True,
        "weight_edits": [],
        "anchor_edits": [
            {
                "bone_id": "hem_front",
                "mesh_id": "hem_front",
                "region_id": "reg_hem_front_main",
                "old_head_px": list(hem_b["head_px"]),
                "new_head_px": [float(hem_b["head_px"][0]) + 18.0, float(hem_b["head_px"][1])],
                "old_rest_global_position": list(hem_b["rest_global_position"]),
                "new_rest_global_position": [float(hem_b["rest_global_position"][0]) + 18.0, float(hem_b["rest_global_position"][1])],
                "old_rest_local_position": list(hem_b["rest_local_position"]),
                "new_rest_local_position": [float(hem_b["rest_local_position"][0]) + 18.0, float(hem_b["rest_local_position"][1])],
                "reason": "intentional_harmful_worsening_candidate_for_F04_rejection_proof",
            }
        ],
    }
    bad_rig, bad_meshes = apply_local_patch(rig_clean, meshes_clean, harmful_patch)
    bad_run = run_godot_f48_probe(bad_rig, bad_meshes, poses_48, label="harmful_candidate", godot_exe=godot_exe)
    trace_verifications.append(bad_run["validation"])
    bad_score = _score_rig_even_objective(bad_rig, bad_meshes, pg_front, poses_48, bad_run["trace"])
    bad_rejected = (bad_score["total_anomaly_score_px"] > base_score["total_anomaly_score_px"])
    restored_rig, restored_meshes = revert_local_patch(bad_rig, bad_meshes, harmful_patch)
    bad_rollback_ok = (
        _json_sha256(restored_rig) == base_rig_sha and _json_sha256(restored_meshes) == base_meshes_sha
    )
    harmful_proof = {
        "candidate_kind": "worsening_hem_front_anchor_shift_+18px",
        "baseline_score_px": base_score["total_anomaly_score_px"],
        "candidate_score_px": bad_score["total_anomaly_score_px"],
        "auto_rejected": bad_rejected,
        "decision": "rejected_and_rolled_back" if (bad_rejected and bad_rollback_ok) else "ERROR",
        "baseline_rig_sha256": base_rig_sha,
        "restored_rig_sha256": _json_sha256(restored_rig),
        "baseline_meshes_sha256": base_meshes_sha,
        "restored_meshes_sha256": _json_sha256(restored_meshes),
        "exact_hash_restored": bad_rollback_ok,
    }
    logs.append(
        f"F04 harmful candidate proof: base={base_score['total_anomaly_score_px']}px -> bad={bad_score['total_anomaly_score_px']}px "
        f"rejected={bad_rejected} rollback_exact={bad_rollback_ok}"
    )

    # 5. F06: E-25 Regression on Repaired Rig (verify all 12 E regions on 25 codex_sweep_poses STILL <= 1.0 px!)
    e_reg_summary: Dict[str, Any] = {}
    e_reg_all_ok = True
    e_poses_doc = verified["poses_doc"]
    with tempfile.TemporaryDirectory(prefix="m203f_ereg_") as tmp_e:
        # Test combined repaired rig (repaired left_shin + right_shin + hem_front + rear_hem) on 25 E poses!
        comb_rig, comb_meshes = copy.deepcopy(rig_clean), copy.deepcopy(meshes_clean)
        for part in F03_FAULT_4_PARTS:
            comb_rig, comb_meshes = apply_local_patch(comb_rig, comb_meshes, patches_record[part]["patch"])
        eb_dir = Path(tmp_e) / "bundle"
        eb_dir.mkdir(parents=True, exist_ok=True)
        (eb_dir / "rig_spec.json").write_text(json.dumps(comb_rig, sort_keys=True), encoding="utf-8")
        (eb_dir / "meshes.json").write_text(json.dumps(comb_meshes, sort_keys=True), encoding="utf-8")
        (eb_dir / "codex_sweep_poses.json").write_text(json.dumps(e_poses_doc, sort_keys=True), encoding="utf-8")
        e_trace_p = Path(tmp_e) / "e_reg_trace.json"
        e_run = run_godot_motion_probe(eb_dir, e_trace_p, godot_exe=godot_exe)
        validate_godot_raw_trace(e_run["raw_trace"], comb_meshes, e_poses_doc)
        e_exp = compute_expected_pose_vertices(comb_rig, comb_meshes, e_poses_doc, target_mesh_ids=TARGET_12_MESH_IDS)
        e_max_err = 0.0
        for fr in e_run["raw_trace"]["frames"]:
            st = int(fr["step"])
            for mid in TARGET_12_MESH_IDS:
                act = [v["actual_xy"] for v in fr["meshes"][mid]["vertices"]]
                d, _ = _frame_max_dist(act, e_exp[(mid, st)])
                if d > e_max_err:
                    e_max_err = d
        e_reg_all_ok = (e_max_err <= 1.0)
        e_reg_summary = {
            "poses_checked": len(e_poses_doc["poses"]),
            "meshes_checked": len(TARGET_12_MESH_IDS),
            "max_error_px": e_max_err,
            "passed": e_reg_all_ok,
        }
    logs.append(f"F06 E-25 regression on repaired rig: max_err={e_reg_summary['max_error_px']:.6f}px passed={e_reg_all_ok}")

    # 6. F05: Render before.gif, after.gif, comparison.gif (48 frames, 100 ms, loop=0) + 4 close-up PNGs
    visuals_info = render_f05_gifs_and_closeups(
        out_dir,
        verified["bundle_dir"],
        meshes_clean,
        seg_traces_before,
        seg_traces_after,
        probe_frame_errors,
        config=cfg,
    )
    logs.append(f"F05 rendered 3 GIFs (48f, 100ms, loop=0) + 4 PNG close-ups from exact Godot traces ({visuals_info['render_layers_count']} layers)")

    # 7. Write comparison.json + patches.json + rejected_candidate_proof.json + logs + manifest
    comp_doc = {
        "clean": clean_comparison_parts,
        "probes": probes_comparison,
    }
    comp_path = out_dir / "comparison.json"
    patches_path = out_dir / "patches.json"
    harmful_path = out_dir / "rejected_candidate_proof.json"
    trace_ver_path = out_dir / "trace_verification.json"
    _atomic_write_json(comp_path, comp_doc)
    _atomic_write_json(patches_path, patches_record)
    _atomic_write_json(harmful_path, harmful_proof)
    _atomic_write_json(trace_ver_path, {
        "version": M2_03F_VERSION,
        "poses_48_sha256": poses_48_sha,
        "traces_verified_count": len(trace_verifications),
        "all_traces_valid": all(tv["valid"] for tv in trace_verifications),
        "traces": trace_verifications,
    })
    (out_dir / "godot_headless.log").write_text("\n".join(godot_logs) + "\n", encoding="utf-8")

    after_hashes = _snapshot_m2_03f_protected(ROOT, verified, Path(benchmark_dir))
    protected_ok = (before_hashes == after_hashes)

    gate_errors: List[str] = []
    if not protected_ok:
        gate_errors.append("protected_files_modified")
    if not f02_all_ok:
        gate_errors.append("f02_clean_48frame_sweep_failed")
    if not clean_rig_untouched_ok:
        gate_errors.append("f04_clean_rig_should_not_be_modified")
    if not f03_f04_all_ok:
        gate_errors.append("f03_f04_probe_repair_failed")
    if not (bad_rejected and bad_rollback_ok):
        gate_errors.append("f04_harmful_candidate_rejection_failed")
    if not e_reg_all_ok:
        gate_errors.append("f06_e25_regression_failed")

    elapsed_sec = round(time.perf_counter() - t0, 3)
    manifest: Dict[str, Any] = {
        "version": M2_03F_VERSION,
        "schema_version": PART_GRAPH_SCHEMA_VERSION,
        "status": "completed_verified" if not gate_errors else "failed_validation",
        "gate_errors": gate_errors,
        "created_at_utc": now_iso,
        "elapsed_sec": elapsed_sec,
        "out_dir": str(out_dir),
        "config_sha256": cfg_sha,
        "poses_48_sha256": poses_48_sha,
        "inputs": {
            "e_manifest_sha256": verified["e_manifest_sha256"],
            "e_audit_log_sha256": verified["e_lock"]["audit_log_sha256"],
            "d_manifest_sha256": verified["d_manifest_sha256"],
            "b_manifest_sha256": verified["b_inventory_verification"]["manifest_sha256"],
            "bundle_input_lock_sha256": verified["bundle_input_lock_sha256"],
        },
        "artifacts": {
            "config_locked_json": "config_locked.json",
            "config_locked_json_sha256": cfg_sha,
            "poses_48_json": "poses_48.json",
            "poses_48_json_sha256": poses_48_sha,
            "comparison_json": "comparison.json",
            "comparison_json_sha256": sha256_file(comp_path),
            "patches_json": "patches.json",
            "patches_json_sha256": sha256_file(patches_path),
            "rejected_candidate_proof_json": "rejected_candidate_proof.json",
            "rejected_candidate_proof_json_sha256": sha256_file(harmful_path),
            "trace_verification_json": "trace_verification.json",
            "trace_verification_json_sha256": sha256_file(trace_ver_path),
            "godot_headless_log": "godot_headless.log",
            "gifs": visuals_info["gif_paths"],
            "gifs_sha256": visuals_info["gif_sha256"],
            "closeup_pngs": visuals_info["closeup_pngs"],
            "closeup_sha256": visuals_info["closeup_sha256"],
        },
        "f02_clean_summary": f02_clean_summary,
        "f02_clean_mesh_health": clean_mh,
        "f02_all_ok": f02_all_ok,
        "f01_trace_verifications_count": len(trace_verifications),
        "f01_all_traces_verified": all(tv["valid"] for tv in trace_verifications),
        "real_rig_defects_detected": clean_proposed_patch["weight_edit_count"] + clean_proposed_patch["anchor_edit_count"],
        "clean_rig_untouched": clean_rig_untouched_ok,
        "f03_f04_probes_summary": probes_summary,
        "f03_f04_all_ok": f03_f04_all_ok,
        "f04_harmful_candidate_proof": harmful_proof,
        "f06_e25_regression": e_reg_summary,
        "protected_integrity": {
            "before_count": len(before_hashes),
            "after_count": len(after_hashes),
            "all_protected_files_unchanged": protected_ok,
        },
    }

    tables_md = generate_m2_03f_markdown_tables(manifest)
    (out_dir / "m2_03f_tables.md").write_text(tables_md, encoding="utf-8")
    logs.append(
        f"Completed in {elapsed_sec}s | status={manifest['status']} | f02={f02_all_ok} f03_f04={f03_f04_all_ok} "
        f"harmful_rejected={bad_rejected and bad_rollback_ok} e25_reg={e_reg_all_ok} protected={len(before_hashes)} unchanged={protected_ok}"
    )
    (out_dir / "m2_03f.log").write_text("\n".join(logs) + "\n", encoding="utf-8")
    _atomic_write_json(out_dir / "m2_03f_manifest.json", manifest)

    if gate_errors:
        raise RuntimeError(f"M2-03F acceptance gate failed: {gate_errors}")
    return manifest
