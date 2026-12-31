"""M2-03E v1 · Automated Godot Headless Motion Expansion for Arms, Legs & Hems (front_fix1).

Architecture (strictly aligned with `docs/architecture/M2_03E_ACCEPTANCE.md`):
1. Locked Source Verification (E01):
   - Verifies M2-03D `run_1` manifest SHA-256 (`bcc1d803...`), all 5 D data artifacts against Codex's
     `runs/review-m203d-12bc/audit.log`, M2-03B fix5 manifest + 9 graphs via `inputs.json`, and
     the complete `bundle_input_lock.json` via `_verify_bundle_input_lock` BEFORE launching Godot.
   - Stages a clean isolated copy of required bundle JSON files for Godot headless so the locked
     `fix5/run_1/bundle` directory is never written to.
2. Offline Godot Headless Runtime Probe (E02):
   - Runs `godot/m2_03e_motion_probe.gd` in `--headless` mode across all 25 poses in
     `codex_sweep_poses.json`, exporting deformed coordinates of all vertices across the 12 main
     meshes (excluding patches & `residual`). Never substitutes synthetic Python data for Godot.
3. Independent Pure-Python Forward Kinematics & Skinning Reference (E03):
   - Computes expected 2D canvas-px vertex coordinates independently from `rig_spec.json`,
     `meshes.json`, and `codex_sweep_poses.json`. Compares unrounded Euclidean distances against
     `> 1.0 px -> fail` threshold.
4. Offset (+3 px x at step 12) & Frozen-at-Rest Probes (E04):
   - Exports `evidence.json` (300 clean rows + 12 offset rows) matching the E05 schema.
   - Exports `frozen_probes.json` separately: regions with expected peak displacement `> 2.0 px`
     must fail when held at rest; regions with `<= 2.0 px` excitation enter `review` for dynamic
     tracking rather than inferring a dynamic `pass` from rest.
5. Unified 83-Region Coverage & Reporting (E05, E06):
   - Preserves all 7 regions from M2-03D + manual labels + blinded proposals + 12 new E regions +
     64 unmeasured regions (`review`), separating detector status from any real rig defect.
"""

from __future__ import annotations

import copy
import datetime as dt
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

from processing.m2_01_rig import ROOT, _read_json, sha256_file
from processing.m2_03b_pipeline import validate_bundle_inputs_on_disk
from processing.part_profiles import (
    DEFAULT_BENCHMARK_DIR,
    DEFAULT_FIX5_INVENTORY,
    DEFAULT_FIX5_MANIFEST,
    VALID_PIPELINES,
    _verify_source_against_inventory,
)
from processing.universal_part_graph import PART_GRAPH_SCHEMA_VERSION, validate_part_graph

M2_03E_VERSION = "m2_03e_v1.0.0"

DEFAULT_D_MANIFEST = ROOT / "runs/m2-03d/v1/run_1/m2_03d_manifest.json"
DEFAULT_D_AUDIT_LOG = ROOT / "runs/review-m203d-12bc/audit.log"
EXPECTED_D_MANIFEST_SHA256 = "bcc1d8030c2f6097618bde0882e5471ebfb171e1e934509d1b1fbd41e5ce45a8"

DEFAULT_GODOT_EXE = Path(r"D:\Godot_v4.7.2-stable_win64_console.exe")
GODOT_PROJECT_DIR = ROOT / "godot"
GODOT_PROBE_SCRIPT = "res://m2_03e_motion_probe.gd"

TARGET_12_MESH_IDS: Tuple[str, ...] = (
    "left_upper_arm",
    "left_forearm",
    "left_hand",
    "left_thigh",
    "left_shin",
    "right_upper_arm",
    "right_forearm",
    "right_hand",
    "right_thigh",
    "right_shin",
    "hem_front",
    "rear_hem",
)

OFFSET_PROBE_STEP = 12
OFFSET_PROBE_DX_PX = 3.0
VERTEX_ERROR_THRESHOLD_PX = 1.0
FROZEN_MIN_EXCITATION_PX = 2.0

DEFAULT_M2_03E_CONFIG: Dict[str, Any] = {
    "version": M2_03E_VERSION,
    "target_mesh_ids": list(TARGET_12_MESH_IDS),
    "excluded_policy": "patches_and_residual_excluded",
    "vertex_error_threshold_px": VERTEX_ERROR_THRESHOLD_PX,
    "offset_probe": {
        "step": OFFSET_PROBE_STEP,
        "dx_px": OFFSET_PROBE_DX_PX,
        "dy_px": 0.0,
    },
    "frozen_probe": {
        "min_expected_displacement_px": FROZEN_MIN_EXCITATION_PX,
        "low_excitation_verdict": "review",
    },
    "repeatability_max_diff_px": 0.001,
    "unit": "px",
}


# ---------------------------------------------------------------------------
# 1. Pure-Python Independent 2D Forward Kinematics & Skinning Reference (E03)
# ---------------------------------------------------------------------------


def _mat2d(rot_rad: float, tx: float, ty: float) -> Tuple[float, float, float, float, float, float]:
    """2D rigid affine transform (a, b, c, d, tx, ty) matching Godot Transform2D(rot, Vector2(tx, ty)):
    x' = a*x + c*y + tx, y' = b*x + d*y + ty with a=cos, b=sin, c=-sin, d=cos.
    """
    ca = math.cos(rot_rad)
    sa = math.sin(rot_rad)
    return (ca, sa, -sa, ca, float(tx), float(ty))


def _mat2d_mul(
    m1: Tuple[float, float, float, float, float, float],
    m2: Tuple[float, float, float, float, float, float],
) -> Tuple[float, float, float, float, float, float]:
    a1, b1, c1, d1, tx1, ty1 = m1
    a2, b2, c2, d2, tx2, ty2 = m2
    return (
        a1 * a2 + c1 * b2,
        b1 * a2 + d1 * b2,
        a1 * c2 + c1 * d2,
        b1 * c2 + d1 * d2,
        a1 * tx2 + c1 * ty2 + tx1,
        b1 * tx2 + d1 * ty2 + ty1,
    )


def _mat2d_inv(m: Tuple[float, float, float, float, float, float]) -> Tuple[float, float, float, float, float, float]:
    a, b, c, d, tx, ty = m
    det = a * d - b * c
    if abs(det) <= 1e-12:
        raise ValueError(f"Singular 2D transform encountered: det={det}")
    inv_det = 1.0 / det
    ia = d * inv_det
    ib = -b * inv_det
    ic = -c * inv_det
    id_ = a * inv_det
    itx = -(ia * tx + ic * ty)
    ity = -(ib * tx + id_ * ty)
    return (ia, ib, ic, id_, itx, ity)


def _mat2d_apply(m: Tuple[float, float, float, float, float, float], x: float, y: float) -> Tuple[float, float]:
    a, b, c, d, tx, ty = m
    return (a * x + c * y + tx, b * x + d * y + ty)


def _topological_bone_order(bones: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    by_id = {str(b["id"]): b for b in bones}
    ordered: List[Dict[str, Any]] = []
    visited: set[str] = set()

    def _visit(bid: str, stack: set[str]) -> None:
        if bid in visited:
            return
        if bid in stack:
            raise ValueError(f"Cycle detected in bone hierarchy at '{bid}'.")
        b = by_id[bid]
        parent = b.get("parent")
        if parent is not None:
            pid = str(parent)
            if pid not in by_id:
                raise ValueError(f"Bone '{bid}' references missing parent '{pid}'.")
            stack.add(bid)
            _visit(pid, stack)
            stack.remove(bid)
        visited.add(bid)
        ordered.append(b)

    for b in bones:
        _visit(str(b["id"]), set())
    return ordered


def compute_expected_pose_vertices(
    rig_spec: Dict[str, Any],
    meshes_doc: Dict[str, Any],
    poses_doc: Dict[str, Any],
    *,
    target_mesh_ids: Sequence[str] = TARGET_12_MESH_IDS,
) -> Dict[Tuple[str, int], List[Tuple[float, float]]]:
    """Independently compute expected deformed 2D canvas-px vertex positions in pure Python (E03).

    Returns map `(mesh_id, step_idx) -> [(x0, y0), (x1, y1), ...]`.
    """
    bones_ordered = _topological_bone_order(list(rig_spec.get("bones") or []))
    meshes_map = meshes_doc.get("meshes") or {}
    poses = poses_doc.get("poses") or []

    # Validate target meshes are real main meshes (no patches, no residual)
    for mid in target_mesh_ids:
        if mid not in meshes_map:
            raise ValueError(f"Missing target mesh in meshes.json: {mid}")
        ms = meshes_map[mid]
        if bool(ms.get("is_patch", False)) or mid == "residual":
            raise ValueError(f"Refusing to compute expected vertices for patch/residual mesh: {mid}")

    # 1. Rest global transforms down the bone tree
    rest_global: Dict[str, Tuple[float, float, float, float, float, float]] = {}
    rest_global_inv: Dict[str, Tuple[float, float, float, float, float, float]] = {}
    for b in bones_ordered:
        bid = str(b["id"])
        lx, ly = float(b["rest_local_position"][0]), float(b["rest_local_position"][1])
        lr = float(b.get("rest_local_rotation_rad", 0.0))
        t_loc = _mat2d(lr, lx, ly)
        parent = b.get("parent")
        t_glob = t_loc if parent is None else _mat2d_mul(rest_global[str(parent)], t_loc)
        rest_global[bid] = t_glob
        rest_global_inv[bid] = _mat2d_inv(t_glob)

    # 2. For each pose, evaluate bone globals, deltas, and vertex positions
    expected_out: Dict[Tuple[str, int], List[Tuple[float, float]]] = {}
    for step_idx, pose in enumerate(poses):
        rots_deg = pose.get("bone_rot_deg") or {}
        offs_px = pose.get("bone_offset_px") or {}

        pose_global: Dict[str, Tuple[float, float, float, float, float, float]] = {}
        bone_delta: Dict[str, Tuple[float, float, float, float, float, float]] = {}
        for b in bones_ordered:
            bid = str(b["id"])
            lx, ly = float(b["rest_local_position"][0]), float(b["rest_local_position"][1])
            lr = float(b.get("rest_local_rotation_rad", 0.0))
            if bid in offs_px:
                dxy = offs_px[bid]
                lx += float(dxy[0])
                ly += float(dxy[1])
            if bid in rots_deg:
                lr = math.radians(float(rots_deg[bid]))
            t_loc = _mat2d(lr, lx, ly)
            parent = b.get("parent")
            t_glob = t_loc if parent is None else _mat2d_mul(pose_global[str(parent)], t_loc)
            pose_global[bid] = t_glob
            bone_delta[bid] = _mat2d_mul(t_glob, rest_global_inv[bid])

        for mid in target_mesh_ids:
            ms = meshes_map[mid]
            vl = ms["vertices_local"]
            n_v = len(vl)
            pts: List[Tuple[float, float]] = []
            if bool(ms["skeleton_bound"]):
                bw = ms["bone_weights"]
                bkeys = sorted(bw.keys())
                for vi in range(n_v):
                    rx, ry = float(vl[vi][0]), float(vl[vi][1])
                    ax, ay = 0.0, 0.0
                    for bk in bkeys:
                        wv = float(bw[bk][vi])
                        if wv > 0.0:
                            px, py = _mat2d_apply(bone_delta[str(bk)], rx, ry)
                            ax += px * wv
                            ay += py * wv
                    if not (math.isfinite(ax) and math.isfinite(ay)):
                        raise ValueError(f"Non-finite Python expected vertex: {mid} step={step_idx} v={vi}")
                    pts.append((ax, ay))
            else:
                ab = str(ms["attach_bone"])
                t_bone = pose_global[ab]
                for vi in range(n_v):
                    rx, ry = float(vl[vi][0]), float(vl[vi][1])
                    px, py = _mat2d_apply(t_bone, rx, ry)
                    if not (math.isfinite(px) and math.isfinite(py)):
                        raise ValueError(f"Non-finite Python rigid vertex: {mid} step={step_idx} v={vi}")
                    pts.append((px, py))
            expected_out[(mid, step_idx)] = pts

    return expected_out


# ---------------------------------------------------------------------------
# 2. Godot Headless Runner & Raw Trace Validator (E02, E05)
# ---------------------------------------------------------------------------


def find_godot_executable(godot_exe: Optional[Path] = None) -> Path:
    if godot_exe is not None:
        p = Path(godot_exe).resolve()
        if p.is_file():
            return p
        raise FileNotFoundError(f"Specified Godot executable not found: {p}")
    env_exe = os.getenv("GODOT_EXE")
    if env_exe and Path(env_exe).is_file():
        return Path(env_exe).resolve()
    which_exe = shutil.which("godot") or shutil.which("godot4")
    if which_exe and Path(which_exe).is_file():
        return Path(which_exe).resolve()
    if DEFAULT_GODOT_EXE.is_file():
        return DEFAULT_GODOT_EXE.resolve()
    raise FileNotFoundError("Godot headless executable not found; set GODOT_EXE or install at D:\\Godot_v4.7.2-stable_win64_console.exe")


def run_godot_motion_probe(
    bundle_dir: Path,
    out_trace_path: Path,
    *,
    godot_exe: Optional[Path] = None,
    timeout_sec: int = 120,
) -> Dict[str, Any]:
    """Run `godot/m2_03e_motion_probe.gd` offline in `--headless` mode on an isolated bundle copy."""
    exe = find_godot_executable(godot_exe)
    bundle_dir = Path(bundle_dir).resolve()
    out_trace_path = Path(out_trace_path).resolve()

    # Stage an isolated read-only copy of the 3 required bundle JSON files so Godot NEVER touches original bundle!
    with tempfile.TemporaryDirectory(prefix="m203e_staged_bundle_") as tmp:
        staged_dir = Path(tmp) / "bundle"
        staged_dir.mkdir(parents=True, exist_ok=True)
        for fn in ("rig_spec.json", "meshes.json", "codex_sweep_poses.json"):
            src_f = bundle_dir / fn
            if not src_f.is_file():
                raise FileNotFoundError(f"Missing bundle file for Godot staging: {src_f}")
            shutil.copyfile(src_f, staged_dir / fn)

        cmd = [
            str(exe),
            "--headless",
            "--path",
            str(GODOT_PROJECT_DIR),
            "--script",
            GODOT_PROBE_SCRIPT,
            "--",
            str(staged_dir),
            str(out_trace_path),
        ]
        res = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_sec,
        )

    combined_log = (res.stdout or "") + ("\n" if res.stdout and res.stderr else "") + (res.stderr or "")
    if res.returncode != 0:
        raise RuntimeError(f"Godot headless motion probe exited with code {res.returncode}:\n{combined_log}")
    if not out_trace_path.is_file():
        raise FileNotFoundError(f"Godot headless motion probe did not produce trace file: {out_trace_path}")

    raw_doc = _read_json(out_trace_path)
    return {
        "godot_exe": str(exe),
        "returncode": res.returncode,
        "log_text": combined_log,
        "trace_path": out_trace_path,
        "trace_sha256": sha256_file(out_trace_path),
        "raw_trace": raw_doc,
    }


def validate_godot_raw_trace(
    raw_trace: Dict[str, Any],
    meshes_doc: Dict[str, Any],
    poses_doc: Dict[str, Any],
    *,
    target_mesh_ids: Sequence[str] = TARGET_12_MESH_IDS,
) -> Dict[str, Any]:
    """Validate completeness of Godot raw trace: all 25 poses, all 12 main meshes, all vertex IDs, finite floats."""
    if not isinstance(raw_trace, dict):
        raise ValueError("Godot raw trace must be a JSON object.")
    if raw_trace.get("display_driver") != "headless":
        raise ValueError(f"Expected headless Godot driver, got: {raw_trace.get('display_driver')!r}")

    poses = poses_doc.get("poses") or []
    frames = raw_trace.get("frames")
    if not isinstance(frames, list) or len(frames) != len(poses):
        raise ValueError(f"Godot raw trace frame count mismatch: expected={len(poses)}, got={len(frames) if isinstance(frames, list) else None}")

    meshes_map = meshes_doc.get("meshes") or {}
    expected_mesh_set = set(target_mesh_ids)
    total_vertex_observations = 0

    for idx, fr in enumerate(frames):
        if not isinstance(fr, dict):
            raise ValueError(f"Raw trace frame #{idx} is not an object.")
        if type(fr.get("step")) is not int or fr["step"] != idx:
            raise ValueError(f"Raw trace frame #{idx} has invalid step: {fr.get('step')!r}")
        exp_pid = str(poses[idx]["id"])
        if str(fr.get("pose_id")) != exp_pid:
            raise ValueError(f"Raw trace frame #{idx} pose_id mismatch: expected={exp_pid}, got={fr.get('pose_id')!r}")

        f_meshes = fr.get("meshes")
        if not isinstance(f_meshes, dict):
            raise ValueError(f"Raw trace frame #{idx} missing 'meshes' dict.")
        got_mesh_set = set(f_meshes.keys())
        if got_mesh_set != expected_mesh_set:
            raise ValueError(
                f"Raw trace frame #{idx} mesh set mismatch: missing={sorted(expected_mesh_set - got_mesh_set)}, "
                f"extra={sorted(got_mesh_set - expected_mesh_set)}"
            )

        for mid in target_mesh_ids:
            mentry = f_meshes[mid]
            exp_nv = len(meshes_map[mid]["vertices_local"])
            verts = mentry.get("vertices")
            if not isinstance(verts, list) or len(verts) != exp_nv:
                raise ValueError(
                    f"Vertex count mismatch for {mid} at step {idx}: expected={exp_nv}, "
                    f"got={len(verts) if isinstance(verts, list) else None}"
                )
            seen_vi: set[int] = set()
            for v in verts:
                vi = v.get("index")
                if type(vi) is not int or vi < 0 or vi >= exp_nv or vi in seen_vi:
                    raise ValueError(f"Invalid or duplicate vertex index in {mid} step {idx}: {vi!r}")
                seen_vi.add(vi)
                xy = v.get("actual_xy")
                if not isinstance(xy, list) or len(xy) != 2 or not all(
                    type(n) in (int, float) and math.isfinite(float(n)) for n in xy
                ):
                    raise ValueError(f"Invalid/non-finite actual_xy in {mid} step {idx} v={vi}: {xy!r}")
            total_vertex_observations += exp_nv

    return {
        "valid": True,
        "frames_checked": len(frames),
        "meshes_per_frame": len(target_mesh_ids),
        "total_vertex_observations": total_vertex_observations,
    }


# ---------------------------------------------------------------------------
# 3. Evidence Builder, Offset Probe & Frozen-at-Rest Probe (E03, E04, E05)
# ---------------------------------------------------------------------------


def build_evidence_and_probes(
    raw_trace: Dict[str, Any],
    expected_vertices: Dict[Tuple[str, int], List[Tuple[float, float]]],
    poses_doc: Dict[str, Any],
    *,
    target_mesh_ids: Sequence[str] = TARGET_12_MESH_IDS,
    error_threshold_px: float = VERTEX_ERROR_THRESHOLD_PX,
    offset_step: int = OFFSET_PROBE_STEP,
    offset_dx_px: float = OFFSET_PROBE_DX_PX,
    frozen_min_disp_px: float = FROZEN_MIN_EXCITATION_PX,
) -> Dict[str, Any]:
    """Compare Godot actual deformed vertices vs independent Python expected vertices, build `evidence.json`
    (300 clean + 12 offset rows) and separate `frozen_probes.json`, plus per-region summaries.
    """
    poses = poses_doc["poses"]
    frames = raw_trace["frames"]

    evidence_rows: List[Dict[str, Any]] = []
    clean_by_mid_step: Dict[Tuple[str, int], Dict[str, Any]] = {}
    region_summary: Dict[str, Dict[str, Any]] = {}

    # 1. Build 300 clean rows (12 meshes x 25 poses)
    for mid in target_mesh_ids:
        region_id = f"reg_{mid}_main"
        worst_clean_err = -1.0
        worst_clean_step = 0
        worst_clean_pose = str(poses[0]["id"])
        worst_clean_vidx = 0
        clean_fail_steps: List[int] = []

        for step_idx, fr in enumerate(frames):
            pose_id = str(fr["pose_id"])
            raw_verts = fr["meshes"][mid]["vertices"]
            exp_pts = expected_vertices[(mid, step_idx)]
            if len(raw_verts) != len(exp_pts):
                raise ValueError(f"Actual vs expected vertex count mismatch for {mid} step {step_idx}")

            verts_row: List[Dict[str, Any]] = []
            peak_err = -1.0
            peak_vidx = 0
            for v in raw_verts:
                vi = int(v["index"])
                ax, ay = float(v["actual_xy"][0]), float(v["actual_xy"][1])
                ex, ey = float(exp_pts[vi][0]), float(exp_pts[vi][1])
                err = math.dist((ax, ay), (ex, ey))
                if not math.isfinite(err):
                    raise ValueError(f"Non-finite error for {mid} step {step_idx} v={vi}")
                if err > peak_err:
                    peak_err = err
                    peak_vidx = vi
                verts_row.append({
                    "index": vi,
                    "actual_xy": [ax, ay],
                    "expected_xy": [ex, ey],
                })

            st = "fail" if peak_err > error_threshold_px else "pass"
            if st == "fail":
                clean_fail_steps.append(step_idx)
            if peak_err > worst_clean_err:
                worst_clean_err = peak_err
                worst_clean_step = step_idx
                worst_clean_pose = pose_id
                worst_clean_vidx = peak_vidx

            row_doc = {
                "case": "clean",
                "mesh_id": mid,
                "region_id": region_id,
                "step": step_idx,
                "pose_id": pose_id,
                "vertex_count": len(verts_row),
                "vertices": verts_row,
                "max_error_px": peak_err,
                "worst_vertex_index": peak_vidx,
                "status": st,
            }
            evidence_rows.append(row_doc)
            clean_by_mid_step[(mid, step_idx)] = row_doc

        region_summary[mid] = {
            "mesh_id": mid,
            "region_id": region_id,
            "vertex_count": len(expected_vertices[(mid, 0)]),
            "clean_max_error_px": worst_clean_err,
            "clean_worst_step": worst_clean_step,
            "clean_worst_pose_id": worst_clean_pose,
            "clean_worst_vertex_index": worst_clean_vidx,
            "clean_fail_steps": clean_fail_steps,
            "clean_all_passed": len(clean_fail_steps) == 0,
        }

    # 2. Build 12 offset probe rows (+3.0 px in x at step 12, expected_xy unchanged)
    offset_detected_count = 0
    for mid in target_mesh_ids:
        src_row = clean_by_mid_step[(mid, offset_step)]
        off_verts: List[Dict[str, Any]] = []
        peak_err = -1.0
        peak_vidx = 0
        for v in src_row["vertices"]:
            vi = int(v["index"])
            ax, ay = float(v["actual_xy"][0]) + offset_dx_px, float(v["actual_xy"][1])
            ex, ey = float(v["expected_xy"][0]), float(v["expected_xy"][1])
            err = math.dist((ax, ay), (ex, ey))
            if err > peak_err:
                peak_err = err
                peak_vidx = vi
            off_verts.append({
                "index": vi,
                "actual_xy": [ax, ay],
                "expected_xy": [ex, ey],
            })
        st = "fail" if peak_err > error_threshold_px else "pass"
        if st == "fail":
            offset_detected_count += 1
        evidence_rows.append({
            "case": "offset",
            "mesh_id": mid,
            "region_id": src_row["region_id"],
            "step": offset_step,
            "pose_id": src_row["pose_id"],
            "vertex_count": len(off_verts),
            "vertices": off_verts,
            "max_error_px": peak_err,
            "worst_vertex_index": peak_vidx,
            "status": st,
        })
        region_summary[mid]["offset_probe"] = {
            "step": offset_step,
            "pose_id": src_row["pose_id"],
            "dx_px": offset_dx_px,
            "max_error_px": peak_err,
            "worst_vertex_index": peak_vidx,
            "status": st,
            "detected": (st == "fail"),
        }

    # 3. Build separate frozen-at-rest probes (`frozen_probes.json`)
    frozen_probes: List[Dict[str, Any]] = []
    eligible_count = 0
    eligible_detected_count = 0
    low_excitation_count = 0

    for mid in target_mesh_ids:
        rest_row = clean_by_mid_step[(mid, 0)]
        rest_exp = {int(v["index"]): tuple(v["expected_xy"]) for v in rest_row["vertices"]}
        rest_act = {int(v["index"]): tuple(v["actual_xy"]) for v in rest_row["vertices"]}

        # Find maximum expected vertex displacement from rest across all 25 poses
        peak_disp = -1.0
        peak_disp_step = 0
        peak_disp_pose = str(poses[0]["id"])
        peak_disp_vidx = 0
        for step_idx in range(len(frames)):
            r = clean_by_mid_step[(mid, step_idx)]
            for v in r["vertices"]:
                vi = int(v["index"])
                d = math.dist(v["expected_xy"], rest_exp[vi])
                if d > peak_disp:
                    peak_disp = d
                    peak_disp_step = step_idx
                    peak_disp_pose = r["pose_id"]
                    peak_disp_vidx = vi

        eligible = peak_disp > frozen_min_disp_px
        if eligible:
            eligible_count += 1
            target_row = clean_by_mid_step[(mid, peak_disp_step)]
            frozen_peak_err = -1.0
            frozen_peak_vidx = 0
            for v in target_row["vertices"]:
                vi = int(v["index"])
                err = math.dist(rest_act[vi], v["expected_xy"])
                if err > frozen_peak_err:
                    frozen_peak_err = err
                    frozen_peak_vidx = vi
            frozen_status = "fail" if frozen_peak_err > error_threshold_px else "pass"
            detected = (frozen_status == "fail")
            if detected:
                eligible_detected_count += 1
            dynamic_verdict = "pass" if region_summary[mid]["clean_all_passed"] else "fail"
            excitation_status = "excited"
            reason = (
                f"expected_peak_disp={peak_disp:.3f}px (> {frozen_min_disp_px}px) at step {peak_disp_step}; "
                f"frozen_rest_error={frozen_peak_err:.3f}px -> {frozen_status}"
            )
        else:
            low_excitation_count += 1
            frozen_peak_err = 0.0
            frozen_peak_vidx = peak_disp_vidx
            frozen_status = "not_applicable"
            detected = False
            dynamic_verdict = "review"
            excitation_status = "insufficient_excitation"
            reason = (
                f"expected_peak_disp={peak_disp:.3f}px (<= {frozen_min_disp_px}px); "
                "insufficient_pose_excitation_cannot_infer_dynamic_pass_from_rest"
            )

        probe_doc = {
            "mesh_id": mid,
            "region_id": f"reg_{mid}_main",
            "eligible": eligible,
            "excitation_status": excitation_status,
            "max_expected_disp_px": peak_disp,
            "peak_disp_step": peak_disp_step,
            "peak_disp_pose_id": peak_disp_pose,
            "peak_disp_vertex_index": peak_disp_vidx,
            "frozen_max_error_px": frozen_peak_err,
            "frozen_worst_vertex_index": frozen_peak_vidx,
            "frozen_status": frozen_status,
            "detected": detected,
            "dynamic_tracking_verdict": dynamic_verdict,
            "reason": reason,
        }
        frozen_probes.append(probe_doc)
        region_summary[mid]["frozen_probe"] = probe_doc
        region_summary[mid]["dynamic_tracking_verdict"] = dynamic_verdict

    return {
        "evidence_rows": evidence_rows,
        "frozen_probes": frozen_probes,
        "region_summary": region_summary,
        "probe_totals": {
            "clean_rows": len(target_mesh_ids) * len(frames),
            "offset_rows": len(target_mesh_ids),
            "offset_detected": offset_detected_count,
            "offset_all_detected": (offset_detected_count == len(target_mesh_ids)),
            "frozen_eligible": eligible_count,
            "frozen_eligible_detected": eligible_detected_count,
            "frozen_all_eligible_detected": (eligible_detected_count == eligible_count),
            "low_excitation_review": low_excitation_count,
        },
    }


# ---------------------------------------------------------------------------
# 4. Locked Source Verification (E01) & Protected Integrity Snapshot
# ---------------------------------------------------------------------------


def _parse_codex_d_audit_log(audit_log_path: Path) -> Dict[str, Any]:
    p = Path(audit_log_path).resolve()
    if not p.is_file():
        raise FileNotFoundError(f"Missing Codex M2-03D audit.log: {p}")
    text = p.read_text(encoding="utf-8")
    hashes: Dict[str, str] = {}
    for line in text.splitlines():
        m = re.match(
            r"^(config_locked\.json|fault_probes\.json|region_checks\.json|synthetic_sweeps\.json|trace_evaluations\.json)\s+([0-9a-fA-F]{64})\b",
            line.strip(),
        )
        if m:
            hashes[m.group(1)] = m.group(2).lower()
    for req in (
        "config_locked.json",
        "fault_probes.json",
        "region_checks.json",
        "synthetic_sweeps.json",
        "trace_evaluations.json",
    ):
        if req not in hashes:
            raise ValueError(f"Codex D audit.log missing SHA-256 for {req}: {p}")
    return {
        "audit_log_path": str(p),
        "audit_log_sha256": sha256_file(p),
        "d_artifacts_sha256": hashes,
    }


def _snapshot_m2_03e_protected(
    root: Path,
    d_manifest_path: Path,
    d_audit_log_path: Path,
    b_manifest_path: Path,
    b_inventory_path: Path,
    graph_paths: Sequence[Path],
    benchmark_dir: Path,
) -> Dict[str, Optional[str]]:
    b_dir = b_manifest_path.parent
    d_dir = d_manifest_path.parent
    targets: List[Path] = [
        d_manifest_path,
        d_dir / "config_locked.json",
        d_dir / "region_checks.json",
        d_dir / "trace_evaluations.json",
        d_dir / "synthetic_sweeps.json",
        d_dir / "fault_probes.json",
        d_audit_log_path,
        b_manifest_path,
        b_dir / "bundle_input_lock.json",
        b_dir / "bundle/rig_spec.json",
        b_dir / "bundle/meshes.json",
        b_dir / "bundle/codex_sweep_poses.json",
        b_inventory_path,
        root / "scripts/accept_m203e.py",
        root / "scripts/accept_m203d.py",
        root / "scripts/accept_m203c.py",
        root / "scripts/accept_m203c_inputs.py",
        root / "scripts/accept_m203b_g5.py",
        root / "runs/auto/latest.json",
        root / "runs/m1/latest.json",
        root / "godot/studio/studio.tscn",
        root / "godot/studio/studio.gd",
        root / "godot/studio/asset_types.gd",
    ]
    targets.extend(graph_paths)
    for name in ("front", "crossed", "cape", "armor", "spear"):
        targets.append(benchmark_dir / name / "analysis.json")
        targets.append(benchmark_dir / name / "original.png")
    return {str(p.resolve()): (sha256_file(p) if p.is_file() else None) for p in targets}


def load_and_verify_m2_03e_inputs(
    *,
    d_manifest_path: Path = DEFAULT_D_MANIFEST,
    d_audit_log_path: Path = DEFAULT_D_AUDIT_LOG,
    b_manifest_path: Path = DEFAULT_FIX5_MANIFEST,
    b_inventory_path: Path = DEFAULT_FIX5_INVENTORY,
    expected_d_manifest_sha256: str = EXPECTED_D_MANIFEST_SHA256,
) -> Dict[str, Any]:
    """Verify M2-03D run_1, D's 5 artifacts (via audit.log), M2-03B fix5 manifest + 9 graphs, and bundle lock BEFORE running Godot."""
    d_mf_path = Path(d_manifest_path).resolve()
    d_aud_path = Path(d_audit_log_path).resolve()
    b_mf_path = Path(b_manifest_path).resolve()
    b_inv_path = Path(b_inventory_path).resolve()

    for label, p in (
        ("d_manifest", d_mf_path),
        ("d_audit_log", d_aud_path),
        ("b_manifest", b_mf_path),
        ("b_inventory", b_inv_path),
    ):
        if not p.is_file():
            raise FileNotFoundError(f"Missing required locked input ({label}): {p}")

    # 1. Verify D manifest & all 5 D artifacts against Codex's audit.log
    d_lock = _parse_codex_d_audit_log(d_aud_path)
    d_errors: List[str] = []
    got_d_mf_sha = sha256_file(d_mf_path).lower()
    if got_d_mf_sha != expected_d_manifest_sha256.lower():
        d_errors.append(
            f"d_manifest_sha256_mismatch:expected={expected_d_manifest_sha256.lower()}:got={got_d_mf_sha}"
        )
    d_mf_doc = _read_json(d_mf_path)
    if d_mf_doc.get("status") != "completed_verified":
        d_errors.append(f"d_manifest_not_verified:status={d_mf_doc.get('status')}")

    d_dir = d_mf_path.parent
    d_artifacts: Dict[str, Any] = {}
    for fname, exp_sha in sorted(d_lock["d_artifacts_sha256"].items()):
        fp = d_dir / fname
        if not fp.is_file():
            d_errors.append(f"missing_d_artifact:{fname}")
            continue
        got_sha = sha256_file(fp).lower()
        if got_sha != exp_sha:
            d_errors.append(f"d_artifact_sha256_mismatch:{fname}:expected={exp_sha}:got={got_sha}")
        else:
            d_artifacts[fname] = _read_json(fp)

    if d_errors:
        raise ValueError(f"M2-03D source verification failed: {'; '.join(d_errors)}")

    # 2. Verify M2-03B fix5 manifest + 9 graphs via `inputs.json` AND bundle via `bundle_input_lock.json`
    b_mf_doc = _read_json(b_mf_path)
    if b_mf_doc.get("status") != "completed_godot_verified":
        raise ValueError(f"M2-03B source manifest not verified: status={b_mf_doc.get('status')}")
    b_dir = b_mf_path.parent
    b_inv_ver = _verify_source_against_inventory(b_mf_path, b_mf_doc, b_dir, b_inv_path)

    bundle_lock_res = validate_bundle_inputs_on_disk(b_dir, b_mf_doc)
    if not bundle_lock_res["valid"]:
        raise ValueError(f"M2-03B bundle_input_lock verification failed: {bundle_lock_res['errors']}")

    # 3. Validate all 9 part_graphs & cross-check unique region keys against D's `region_checks.json`
    g1_map = b_mf_doc["g1_part_graphs"]
    graph_paths: List[Path] = []
    graph_region_keys: set[Tuple[str, str, str]] = set()
    for gk in sorted(g1_map.keys()):
        g_rel_dir = f"part_graphs/synthetic/{gk}" if gk.startswith("synthetic_") else f"part_graphs/{gk}"
        g_dir = b_dir / g_rel_dir
        pg_path = g_dir / "part_graph.json"
        g_doc = _read_json(pg_path)
        val = validate_part_graph(g_dir, g_doc)
        if not val["valid"]:
            raise ValueError(f"Part graph validation failed ({gk}): {val['errors']}")
        graph_paths.append(pg_path)
        aid = str(g_doc["asset"]["id"])
        for p in g_doc["parts"]:
            for reg in p["regions"]:
                rk = (aid, str(p["id"]), str(reg["id"]))
                if rk in graph_region_keys:
                    raise ValueError(f"Duplicate region key in part_graph ({gk}): {rk}")
                graph_region_keys.add(rk)

    d_regions_list = d_artifacts["region_checks.json"].get("regions")
    if not isinstance(d_regions_list, list):
        raise ValueError("M2-03D region_checks.json missing 'regions' list.")
    d_regions_by_key: Dict[Tuple[str, str, str], Dict[str, Any]] = {}
    for row in d_regions_list:
        rk = (str(row["asset_id"]), str(row["part_id"]), str(row["region_id"]))
        if rk in d_regions_by_key:
            raise ValueError(f"Duplicate region key in M2-03D region_checks.json: {rk}")
        d_regions_by_key[rk] = row
    if set(d_regions_by_key.keys()) != graph_region_keys:
        raise ValueError(
            f"Region key mismatch between D region_checks.json and fix5 graphs: "
            f"missing={sorted(graph_region_keys - set(d_regions_by_key.keys()))}, "
            f"extra={sorted(set(d_regions_by_key.keys()) - graph_region_keys)}"
        )

    bundle_dir = b_dir / "bundle"
    rig_spec = _read_json(bundle_dir / "rig_spec.json")
    meshes_doc = _read_json(bundle_dir / "meshes.json")
    poses_doc = _read_json(bundle_dir / "codex_sweep_poses.json")

    return {
        "d_manifest_path": d_mf_path,
        "d_manifest_sha256": got_d_mf_sha,
        "d_lock": d_lock,
        "d_regions_by_key": d_regions_by_key,
        "b_manifest_path": b_mf_path,
        "b_inventory_path": b_inv_path,
        "b_inventory_verification": b_inv_ver,
        "bundle_dir": bundle_dir,
        "bundle_lock_verification": bundle_lock_res,
        "bundle_input_lock_sha256": sha256_file(b_dir / "bundle_input_lock.json"),
        "graph_paths": graph_paths,
        "region_keys": sorted(graph_region_keys),
        "rig_spec": rig_spec,
        "meshes_doc": meshes_doc,
        "poses_doc": poses_doc,
    }


# ---------------------------------------------------------------------------
# 5. Pipeline Orchestrator & Report Table Generator (E01–E06)
# ---------------------------------------------------------------------------


def _atomic_write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    os.replace(tmp, path)


def generate_m2_03e_markdown_tables(manifest: Dict[str, Any]) -> str:
    lines: List[str] = []

    # Table 1: 83-Region Coverage Summary by Pipeline (E06)
    lines.append("### Bảng 1 (E06). Tổng hợp 83 vùng theo pipeline (nguồn đo kế thừa D, đo Godot mới E & vùng thiếu đo)\n")
    lines.append("| Pipeline | Nguồn bằng chứng | Tổng vùng | Vùng có số đo | `pass` | `fail` | `review` (đã đo thiếu kích thích / chưa có phép đo) |")
    lines.append("|---|---|---:|---:|---:|---:|---|")
    ps = manifest["pipeline_summary"]
    src_vi = {
        "character": "`4` ủng kế thừa D (`godot_saved_trace`) + `12` vùng mới E (`godot_headless_sweep`)",
        "creature": "`1` đuôi kế thừa D (`synthetic_simulation`)",
        "object": "`1` nắp rương kế thừa D (`synthetic_simulation`)",
        "environment": "`1` mặt đất kế thừa D (`synthetic_simulation`)",
    }
    for pl in VALID_PIPELINES:
        d = ps[pl]
        lines.append(
            f"| `{pl}` | {src_vi[pl]} | **{d['total_regions']}** | **{d['measured_regions']}** | "
            f"**{d['pass']}** | {d['fail']} | **{d['review']}** (`{d['review_low_excitation']}` thiếu kích thích / `{d['review_unmeasured']}` chưa đo) |"
        )
    tot = manifest["totals"]
    lines.append(
        f"| **Tổng cộng** | `9` đồ thị · `7` kế thừa D + `12` đo mới E = **`{tot['measured_regions']}` vùng đo** | **{tot['total_regions']}** | "
        f"**{tot['measured_regions']}** | **{tot['pass']}** | {tot['fail']} | "
        f"**{tot['review']}** (`{tot['review_low_excitation']}` thiếu kích thích / `{tot['review_unmeasured']}` chưa đo) |"
    )

    # Table 2: 12 Newly Measured Regions in Godot (E02, E03, E04)
    lines.append("\n### Bảng 2 (E02/E03/E04). Chi tiết 12 vùng mới đo bằng Godot headless trên 25 tư thế `codex_sweep_poses.json`\n")
    lines.append("| Vùng (`region_id`) | Mesh | Số đỉnh | Sai lệch sạch lớn nhất (px) | Khung / Đỉnh xấu nhất | Dịch chuyển dự kiến max (px) | Chèn lệch `+3 px` (bước 12) | Thử đứng yên (đỉnh dịch) | Kết luận bám chuyển động |")
    lines.append("|---|---|---:|---:|---|---:|---|---|---|")
    rs = manifest["e_regions_summary"]
    for mid in TARGET_12_MESH_IDS:
        r = rs[mid]
        off = r["offset_probe"]
        frz = r["frozen_probe"]
        frz_txt = (
            f"`{frz['frozen_max_error_px']:.3f} px` (bước `{frz['peak_disp_step']}`) → **`{frz['frozen_status']}`**"
            if frz["eligible"]
            else f"Thiếu kích thích (`{frz['max_expected_disp_px']:.3f} px <= 2.0`)"
        )
        lines.append(
            f"| `{r['region_id']}` | `{mid}` | {r['vertex_count']} | `{r['clean_max_error_px']:.6f}` | "
            f"`step {r['clean_worst_step']}` (`{r['clean_worst_pose_id']}`, `v={r['clean_worst_vertex_index']}`) | "
            f"`{frz['max_expected_disp_px']:.3f}` | `{off['max_error_px']:.3f} px` → **`{off['status']}`** | "
            f"{frz_txt} | **`{r['dynamic_tracking_verdict']}`** |"
        )

    return "\n".join(lines) + "\n"


def run_m2_03e_pipeline(
    out_dir: Path,
    *,
    d_manifest_path: Path = DEFAULT_D_MANIFEST,
    d_audit_log_path: Path = DEFAULT_D_AUDIT_LOG,
    b_manifest_path: Path = DEFAULT_FIX5_MANIFEST,
    b_inventory_path: Path = DEFAULT_FIX5_INVENTORY,
    benchmark_dir: Path = DEFAULT_BENCHMARK_DIR,
    godot_exe: Optional[Path] = None,
    config: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Run full M2-03E v1 pipeline (E01–E06) into a new isolated `runs/m2-03e/<id>/` directory."""
    out_dir = Path(out_dir).resolve()
    if out_dir.exists() and any(out_dir.iterdir()):
        raise FileExistsError(f"Refusing to overwrite non-empty M2-03E output directory: {out_dir}")

    t0 = time.perf_counter()
    now_iso = dt.datetime.now(dt.timezone.utc).isoformat()
    cfg = copy.deepcopy(config if config is not None else DEFAULT_M2_03E_CONFIG)
    logs: List[str] = [f"[{now_iso}] Starting M2-03E ({M2_03E_VERSION})"]

    # 1. E01: Cryptographically verify ALL locked D & B fix5 inputs BEFORE running Godot!
    verified = load_and_verify_m2_03e_inputs(
        d_manifest_path=d_manifest_path,
        d_audit_log_path=d_audit_log_path,
        b_manifest_path=b_manifest_path,
        b_inventory_path=b_inventory_path,
    )
    before_hashes = _snapshot_m2_03e_protected(
        ROOT,
        verified["d_manifest_path"],
        Path(verified["d_lock"]["audit_log_path"]),
        verified["b_manifest_path"],
        verified["b_inventory_path"],
        verified["graph_paths"],
        Path(benchmark_dir),
    )
    logs.append(
        f"Verified locked sources: D manifest={verified['d_manifest_sha256'][:16]} | "
        f"B graphs={len(verified['graph_paths'])} | bundle_lock={verified['bundle_input_lock_sha256'][:16]} | "
        f"regions={len(verified['region_keys'])}"
    )

    # 2. E02: Run Godot headless runtime probe on isolated staged bundle copy -> writes `godot_raw_trace.json`
    out_dir.mkdir(parents=True, exist_ok=True)
    raw_trace_path = out_dir / "godot_raw_trace.json"
    godot_run = run_godot_motion_probe(
        verified["bundle_dir"],
        raw_trace_path,
        godot_exe=godot_exe,
    )
    (out_dir / "godot_headless.log").write_text(godot_run["log_text"], encoding="utf-8")
    raw_val = validate_godot_raw_trace(
        godot_run["raw_trace"],
        verified["meshes_doc"],
        verified["poses_doc"],
    )
    logs.append(
        f"Godot headless probe OK: frames={raw_val['frames_checked']} meshes={raw_val['meshes_per_frame']} "
        f"vertex_obs={raw_val['total_vertex_observations']} raw_sha256={godot_run['trace_sha256'][:16]}"
    )

    # 3. E03: Independently compute expected deformed vertex coordinates in pure Python
    expected_verts = compute_expected_pose_vertices(
        verified["rig_spec"],
        verified["meshes_doc"],
        verified["poses_doc"],
    )

    # 4. E03/E04: Compare actual vs expected, build `evidence.json` (300 clean + 12 offset) & `frozen_probes.json`
    eval_pack = build_evidence_and_probes(
        godot_run["raw_trace"],
        expected_verts,
        verified["poses_doc"],
    )
    ptot = eval_pack["probe_totals"]
    logs.append(
        f"Evaluated evidence: clean={ptot['clean_rows']} offset={ptot['offset_detected']}/{ptot['offset_rows']} "
        f"frozen_eligible={ptot['frozen_eligible_detected']}/{ptot['frozen_eligible']} "
        f"low_excitation_review={ptot['low_excitation_review']}"
    )

    # 5. E06: Merge into unified 83-region table (preserving all 7 D regions + manual labels + blinded proposals!)
    e_by_region_key = {
        ("front_fix1", f"part_{mid}", f"reg_{mid}_main"): eval_pack["region_summary"][mid]
        for mid in TARGET_12_MESH_IDS
    }

    unified_regions: List[Dict[str, Any]] = []
    pipeline_summary: Dict[str, Dict[str, int]] = {
        pl: {
            "total_regions": 0,
            "measured_regions": 0,
            "pass": 0,
            "fail": 0,
            "review": 0,
            "review_low_excitation": 0,
            "review_unmeasured": 0,
        }
        for pl in VALID_PIPELINES
    }

    real_rig_clean_defects: List[Dict[str, Any]] = []
    for rk in verified["region_keys"]:
        d_row = verified["d_regions_by_key"][rk]
        pl = str(d_row["pipeline"])
        ps = pipeline_summary[pl]
        ps["total_regions"] += 1

        if rk in e_by_region_key:
            es = e_by_region_key[rk]
            verdict = es["dynamic_tracking_verdict"]  # "pass" | "fail" | "review"
            if not es["clean_all_passed"]:
                real_rig_clean_defects.append({
                    "region_id": es["region_id"],
                    "mesh_id": es["mesh_id"],
                    "clean_max_error_px": es["clean_max_error_px"],
                    "clean_worst_step": es["clean_worst_step"],
                    "clean_worst_pose_id": es["clean_worst_pose_id"],
                    "clean_worst_vertex_index": es["clean_worst_vertex_index"],
                    "clean_fail_steps": es["clean_fail_steps"],
                })
            rec = {
                "asset_id": d_row["asset_id"],
                "part_id": d_row["part_id"],
                "region_id": d_row["region_id"],
                "pipeline": pl,
                "protected_manual_values": copy.deepcopy(d_row["protected_manual_values"]),
                "blinded_proposal": copy.deepcopy(d_row["blinded_proposal"]),
                "blinded_state": d_row["blinded_state"],
                "measured": True,
                "source_stage": "M2-03E",
                "evidence_kind": "godot_headless_runtime_sweep",
                "evidence_source": f"godot_raw_trace.json:{es['mesh_id']}",
                "status": verdict,
                "clean_max_error_px": es["clean_max_error_px"],
                "clean_worst_step": es["clean_worst_step"],
                "clean_worst_pose_id": es["clean_worst_pose_id"],
                "clean_worst_vertex_index": es["clean_worst_vertex_index"],
                "offset_probe": es["offset_probe"],
                "frozen_probe": es["frozen_probe"],
                "reason": es["frozen_probe"]["reason"],
            }
            ps["measured_regions"] += 1
            ps[verdict] += 1
            if verdict == "review":
                ps["review_low_excitation"] += 1
        else:
            rec = copy.deepcopy(d_row)
            rec["source_stage"] = "M2-03D" if d_row["measured"] else "unmeasured"
            if d_row["measured"]:
                ps["measured_regions"] += 1
                ps[str(d_row["status"])] += 1
            else:
                ps["review"] += 1
                ps["review_unmeasured"] += 1

        unified_regions.append(rec)

    totals = {
        "graphs": len(verified["graph_paths"]),
        "total_regions": sum(pipeline_summary[pl]["total_regions"] for pl in VALID_PIPELINES),
        "measured_regions": sum(pipeline_summary[pl]["measured_regions"] for pl in VALID_PIPELINES),
        "pass": sum(pipeline_summary[pl]["pass"] for pl in VALID_PIPELINES),
        "fail": sum(pipeline_summary[pl]["fail"] for pl in VALID_PIPELINES),
        "review": sum(pipeline_summary[pl]["review"] for pl in VALID_PIPELINES),
        "review_low_excitation": sum(pipeline_summary[pl]["review_low_excitation"] for pl in VALID_PIPELINES),
        "review_unmeasured": sum(pipeline_summary[pl]["review_unmeasured"] for pl in VALID_PIPELINES),
    }

    # 6. Check protected integrity & detector acceptance gates (separating detector health from real rig findings!)
    after_hashes = _snapshot_m2_03e_protected(
        ROOT,
        verified["d_manifest_path"],
        Path(verified["d_lock"]["audit_log_path"]),
        verified["b_manifest_path"],
        verified["b_inventory_path"],
        verified["graph_paths"],
        Path(benchmark_dir),
    )
    protected_ok = (before_hashes == after_hashes)

    gate_errors: List[str] = []
    if not protected_ok:
        gate_errors.append("protected_files_modified")
    if not ptot["offset_all_detected"]:
        gate_errors.append(f"e04_offset_probe_missed:{ptot['offset_detected']}/{ptot['offset_rows']}")
    if not ptot["frozen_all_eligible_detected"]:
        gate_errors.append(
            f"e04_frozen_probe_missed:{ptot['frozen_eligible_detected']}/{ptot['frozen_eligible']}"
        )

    # 7. Write deterministic data artifacts
    cfg_path = out_dir / "config_locked.json"
    ev_path = out_dir / "evidence.json"
    frz_path = out_dir / "frozen_probes.json"
    reg_path = out_dir / "region_checks_e.json"

    _atomic_write_json(cfg_path, cfg)
    cfg_sha = sha256_file(cfg_path)
    _atomic_write_json(ev_path, eval_pack["evidence_rows"])
    _atomic_write_json(frz_path, {
        "version": M2_03E_VERSION,
        "config_sha256": cfg_sha,
        "min_expected_displacement_px": FROZEN_MIN_EXCITATION_PX,
        "probes": eval_pack["frozen_probes"],
    })
    _atomic_write_json(reg_path, {
        "version": M2_03E_VERSION,
        "config_sha256": cfg_sha,
        "region_count": len(unified_regions),
        "regions": unified_regions,
    })

    elapsed_sec = round(time.perf_counter() - t0, 3)
    manifest: Dict[str, Any] = {
        "version": M2_03E_VERSION,
        "schema_version": PART_GRAPH_SCHEMA_VERSION,
        "status": "completed_verified" if not gate_errors else "failed_validation",
        "gate_errors": gate_errors,
        "created_at_utc": now_iso,
        "elapsed_sec": elapsed_sec,
        "out_dir": str(out_dir),
        "config_sha256": cfg_sha,
        "measurement_method": godot_run["raw_trace"]["measurement_method"],
        "godot_runtime": {
            "godot_version": godot_run["raw_trace"]["godot_version"],
            "display_driver": godot_run["raw_trace"]["display_driver"],
            "probe_script": GODOT_PROBE_SCRIPT,
            "frames_checked": raw_val["frames_checked"],
            "meshes_per_frame": raw_val["meshes_per_frame"],
            "total_vertex_observations": raw_val["total_vertex_observations"],
        },
        "inputs": {
            "d_manifest_sha256": verified["d_manifest_sha256"],
            "d_audit_log_sha256": verified["d_lock"]["audit_log_sha256"],
            "d_artifacts_sha256": verified["d_lock"]["d_artifacts_sha256"],
            "b_manifest_sha256": verified["b_inventory_verification"]["manifest_sha256"],
            "b_inventory_sha256": verified["b_inventory_verification"]["inventory_sha256"],
            "bundle_input_lock_sha256": verified["bundle_input_lock_sha256"],
            "bundle_files_verified": verified["bundle_lock_verification"]["files_verified"],
        },
        "artifacts": {
            "config_locked_json": "config_locked.json",
            "config_locked_json_sha256": cfg_sha,
            "godot_raw_trace_json": "godot_raw_trace.json",
            "godot_raw_trace_json_sha256": godot_run["trace_sha256"],
            "evidence_json": "evidence.json",
            "evidence_json_sha256": sha256_file(ev_path),
            "frozen_probes_json": "frozen_probes.json",
            "frozen_probes_json_sha256": sha256_file(frz_path),
            "region_checks_e_json": "region_checks_e.json",
            "region_checks_e_json_sha256": sha256_file(reg_path),
            "godot_headless_log": "godot_headless.log",
        },
        "detector_verdicts": ptot,
        "real_rig_clean_defects": real_rig_clean_defects,
        "e_regions_summary": eval_pack["region_summary"],
        "pipeline_summary": pipeline_summary,
        "totals": totals,
        "protected_integrity": {
            "before_count": len(before_hashes),
            "after_count": len(after_hashes),
            "all_protected_files_unchanged": protected_ok,
        },
    }

    tables_md = generate_m2_03e_markdown_tables(manifest)
    (out_dir / "m2_03e_tables.md").write_text(tables_md, encoding="utf-8")
    logs.append(
        f"Completed in {elapsed_sec}s | status={manifest['status']} | "
        f"measured={totals['measured_regions']}/{totals['total_regions']} "
        f"pass={totals['pass']} fail={totals['fail']} review={totals['review']} | "
        f"real_rig_defects={len(real_rig_clean_defects)} | protected={len(before_hashes)} unchanged={protected_ok}"
    )
    (out_dir / "m2_03e.log").write_text("\n".join(logs) + "\n", encoding="utf-8")
    _atomic_write_json(out_dir / "m2_03e_manifest.json", manifest)

    if gate_errors:
        raise RuntimeError(f"M2-03E acceptance gate failed: {gate_errors}")
    return manifest
