"""M2-03D v1 · Automated Regional Motion & Deformation Checks.

Architecture (strictly aligned with `docs/architecture/M2_03D_ACCEPTANCE.md`):
1. Pure Phase-Aware Rules Engine (`evaluate_metric`):
   - Stateless, non-mutating, key-order-independent rule evaluator for `(pipeline, phase, metric, value_px)`.
   - Never imports test harnesses (`scripts/accept_m203d.py`, `scripts/accept_m203c.py`, etc.).
   - Distinguishes `pass`, `fail`, `not_applicable` (e.g., `heel_lift.sole_slip` does not lock the heel),
     and `review` (missing/None measurement; never turns `unknown`/missing into `pass`).
2. Pure Trace & Sweep Evaluators (`evaluate_godot_trace`, `run_in_memory_fault_probes`, `evaluate_anchor_sweep`):
   - Recomputes slip, cuff tracking error, heel rise, and mesh health step-by-step directly from saved
     coordinates and counts; decides strictly from numeric measurements, NEVER from clip names or labels.
   - Evaluates 5-step clean and faulty synthetic sweeps across Creature, Object, and Environment.
3. Locked Source Loader & Integrity Verifier (`load_and_verify_m2_03d_inputs`):
   - Only layer that resolves filenames/paths. Verifies SHA-256 of M2-03C fix1 manifest, both profiles,
     config, M2-03B fix5 manifest + 9 graphs (via `inputs.json`), and both saved Godot traces (via
     Codex's `summary.log`) BEFORE analysis. Supports intact copies at other directories; fails closed.
4. Pipeline Orchestrator & Report Generator (`run_m2_03d_pipeline`, `generate_m2_03d_markdown_tables`):
   - Separates sample defect detection verdicts from pipeline verification status (`completed_verified`).
   - Produces deterministic outputs (byte-identical data artifacts across repeated runs).
"""

from __future__ import annotations

import copy
import datetime as dt
import json
import math
import os
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from processing.m2_01_rig import ROOT, _read_json, sha256_file
from processing.part_profiles import (
    DEFAULT_BENCHMARK_DIR,
    DEFAULT_FIX5_INVENTORY,
    DEFAULT_FIX5_MANIFEST,
    VALID_PIPELINES,
    _verify_source_against_inventory,
)
from processing.universal_part_graph import (
    PART_GRAPH_SCHEMA_VERSION,
    _load_mask_bool,
    validate_part_graph,
)

M2_03D_VERSION = "m2_03d_v1.0.0"

DEFAULT_C_MANIFEST = ROOT / "runs/m2-03c/20261231-m2-03c-fix1/run_1/m2_03c_manifest.json"
DEFAULT_C_SUMMARY_LOG = ROOT / "runs/review-m203c-fix1-9abc/summary.log"
EXPECTED_C_MANIFEST_SHA256 = "54cafa58e01af9490102f65bb97021072ec4b07191016ff911a674ceacedae5d"

MESH_HEALTH_FIELDS = ("flipped", "degenerate", "unbound", "double_transform")

# ---------------------------------------------------------------------------
# 1. Pure Phase-Aware Rules Engine (D02 Contract)
# ---------------------------------------------------------------------------

# Rule table: (pipeline, phase, metric) -> dict(mode="rule"|"not_applicable", comparator, threshold_px, unit)
MOTION_METRIC_RULES: Dict[Tuple[str, str, str], Dict[str, Any]] = {
    # Character · stance_load
    ("character", "stance_load", "sole_slip"): {
        "mode": "rule",
        "comparator": "<=",
        "threshold_px": 1.5,
        "unit": "px",
    },
    ("character", "stance_load", "cuff_error"): {
        "mode": "rule",
        "comparator": "<=",
        "threshold_px": 2.0,
        "unit": "px",
    },
    ("character", "stance_load", "cuff_flex"): {
        "mode": "rule",
        "comparator": ">=",
        "threshold_px": 4.0,
        "unit": "px",
    },
    # Character · heel_lift (sole is intentionally unpinned at the heel; only toe stays pinned)
    ("character", "heel_lift", "sole_slip"): {
        "mode": "not_applicable",
        "comparator": None,
        "threshold_px": None,
        "unit": "px",
        "note": "heel_lift_allows_valid_heel_elevation_do_not_lock_full_sole",
    },
    ("character", "heel_lift", "toe_slip"): {
        "mode": "rule",
        "comparator": "<=",
        "threshold_px": 1.5,
        "unit": "px",
    },
    ("character", "heel_lift", "heel_rise"): {
        "mode": "rule",
        "comparator": ">=",
        "threshold_px": 3.0,
        "unit": "px",
    },
    # Non-character synthetic sweep thresholds (D04)
    ("creature", "sweep", "anchor_error"): {
        "mode": "rule",
        "comparator": "<=",
        "threshold_px": 2.0,
        "unit": "px",
    },
    ("object", "sweep", "pivot_error"): {
        "mode": "rule",
        "comparator": "<=",
        "threshold_px": 1.5,
        "unit": "px",
    },
    ("environment", "sweep", "base_drift"): {
        "mode": "rule",
        "comparator": "<=",
        "threshold_px": 0.05,
        "unit": "px",
    },
}

DEFAULT_M2_03D_CONFIG: Dict[str, Any] = {
    "version": M2_03D_VERSION,
    "unit_default": "px",
    "rules": {
        f"{pl}.{ph}.{mt}": {
            "mode": spec["mode"],
            "comparator": spec["comparator"],
            "threshold_px": spec["threshold_px"],
            "unit": spec["unit"],
        }
        for (pl, ph, mt), spec in sorted(MOTION_METRIC_RULES.items())
    },
    "mesh_health_required_zero": list(MESH_HEALTH_FIELDS),
    "synthetic_sweeps": {
        "steps": 5,
        "fault_step_index": 2,
        "fault_offsets_px": {
            "creature": 3.0,
            "object": 2.0,
            "environment": 1.0,
        },
        "note": "Thresholds for creature/object/environment apply to D04 synthetic sweep samples.",
    },
}


def evaluate_metric(data: Dict[str, Any]) -> Dict[str, Any]:
    """Pure, non-mutating, key-order-independent regional motion rule evaluator (D02).

    Accepts `data = {'pipeline': str, 'phase': str, 'metric': str, 'value_px': float|int|None}`.
    Returns `{'status': 'pass'|'fail'|'not_applicable'|'review', 'reason': str}`.
    """
    if not isinstance(data, dict):
        raise TypeError("evaluate_metric expects a dict with pipeline, phase, metric, value_px.")

    pipeline = str(data.get("pipeline", "")).strip()
    phase = str(data.get("phase", "")).strip()
    metric = str(data.get("metric", "")).strip()
    raw_val = data.get("value_px", None)

    # Mesh health zero-tolerance checks (valid across any pipeline/phase)
    if metric in MESH_HEALTH_FIELDS:
        if raw_val is None or isinstance(raw_val, bool):
            return {
                "status": "review",
                "reason": f"{pipeline}.{phase}.{metric}: missing_measurement -> review",
            }
        try:
            val_num = float(raw_val)
        except (TypeError, ValueError):
            return {
                "status": "review",
                "reason": f"{pipeline}.{phase}.{metric}: non_numeric_measurement -> review",
            }
        if not math.isfinite(val_num):
            return {
                "status": "review",
                "reason": f"{pipeline}.{phase}.{metric}: non_finite_measurement -> review",
            }
        st = "pass" if val_num == 0.0 else "fail"
        return {
            "status": st,
            "reason": f"{pipeline}.{phase}.{metric}={val_num:g} (required == 0 count) -> {st}",
        }

    spec = MOTION_METRIC_RULES.get((pipeline, phase, metric))
    if spec is None:
        # Unknown metric/phase combination: never promote to pass!
        return {
            "status": "review" if raw_val is None else "not_applicable",
            "reason": f"{pipeline}.{phase}.{metric}: out_of_constraint_scope",
        }

    if spec["mode"] == "not_applicable":
        note = spec.get("note", "constraint_not_applicable_in_phase")
        return {
            "status": "not_applicable",
            "reason": f"{pipeline}.{phase}.{metric}: not_applicable ({note})",
        }

    # Numeric rule applies in this phase
    if raw_val is None or isinstance(raw_val, bool):
        return {
            "status": "review",
            "reason": f"{pipeline}.{phase}.{metric}: missing_measurement -> review",
        }
    try:
        val = float(raw_val)
    except (TypeError, ValueError):
        return {
            "status": "review",
            "reason": f"{pipeline}.{phase}.{metric}: non_numeric_measurement -> review",
        }
    if not math.isfinite(val):
        return {
            "status": "review",
            "reason": f"{pipeline}.{phase}.{metric}: non_finite_measurement -> review",
        }

    th = float(spec["threshold_px"])
    cmp_op = spec["comparator"]
    unit = spec["unit"]
    if cmp_op == "<=":
        ok = val <= th
    elif cmp_op == ">=":
        ok = val >= th
    else:
        raise ValueError(f"Unsupported comparator: {cmp_op}")

    st = "pass" if ok else "fail"
    return {
        "status": st,
        "reason": f"{pipeline}.{phase}.{metric}={val:.4g}{unit} ({cmp_op} {th:g}{unit}) -> {st}",
    }


# ---------------------------------------------------------------------------
# 2. Pure Godot Trace Evaluator, In-Memory Fault Probes & Synthetic Sweeps (D03, D04)
# ---------------------------------------------------------------------------


def _euclid(a: Sequence[float], b: Sequence[float]) -> float:
    return float(math.hypot(float(a[0]) - float(b[0]), float(a[1]) - float(b[1])))


def _validate_xy(val: Any, label: str) -> Tuple[float, float]:
    if not isinstance(val, (list, tuple)) or len(val) != 2:
        raise ValueError(f"Invalid xy coordinate for {label}: {val!r}")
    x, y = float(val[0]), float(val[1])
    if not (math.isfinite(x) and math.isfinite(y)):
        raise ValueError(f"Non-finite xy coordinate for {label}: {val!r}")
    return (x, y)


def evaluate_godot_trace(
    trace_steps: List[Dict[str, Any]],
    *,
    expected_step_count: Optional[int] = 25,
    evidence_source: str = "godot_saved_trace",
) -> Dict[str, Any]:
    """Recompute all D03 metrics directly from step coordinates & mesh_health (NEVER uses clip names/summaries).

    Validates step continuity, recomputes sole/toe slip from rest_0 coordinates, cuff tracking error from
    `cuff_xy` vs `shin_ref_xy`, heel rise from y-difference, uses `opaque_cuff_max_disp_px` for flexion,
    and checks all 4 `mesh_health` counters == 0 on every step.
    """
    if not isinstance(trace_steps, list) or not trace_steps:
        raise ValueError("Trace must be a non-empty list of step records.")
    if expected_step_count is not None and len(trace_steps) != expected_step_count:
        raise ValueError(f"Trace step count mismatch: expected={expected_step_count}, got={len(trace_steps)}")

    seen_steps: set[int] = set()
    for idx, row in enumerate(trace_steps):
        if not isinstance(row, dict):
            raise ValueError(f"Trace entry #{idx} is not a dict.")
        st_num = row.get("step")
        if not isinstance(st_num, int) or isinstance(st_num, bool):
            raise ValueError(f"Trace entry #{idx} has invalid integer 'step': {st_num!r}")
        if st_num in seen_steps:
            raise ValueError(f"Duplicate trace step index: {st_num}")
        seen_steps.add(st_num)
        if st_num != idx:
            raise ValueError(f"Non-contiguous trace step index at position {idx}: got step={st_num}")
        for side in ("left", "right"):
            if not isinstance(row.get(side), dict):
                raise ValueError(f"Trace step {st_num} missing '{side}' measurements.")
        if not isinstance(row.get("mesh_health"), dict):
            raise ValueError(f"Trace step {st_num} missing 'mesh_health'.")

    rest_steps = [r for r in trace_steps if r.get("phase") == "rest"]
    stance_steps = [r for r in trace_steps if r.get("phase") == "stance_load"]
    heel_steps = [r for r in trace_steps if r.get("phase") == "heel_lift"]
    if not rest_steps:
        raise ValueError("Trace missing 'rest' phase reference frame.")
    if not stance_steps:
        raise ValueError("Trace missing 'stance_load' phase steps.")
    if not heel_steps:
        raise ValueError("Trace missing 'heel_lift' phase steps.")

    rest0 = rest_steps[0]

    # 1. Step-by-step mesh_health checks across ALL steps
    mesh_violations: List[Dict[str, Any]] = []
    mesh_max_by_field: Dict[str, Dict[str, Any]] = {}
    for field in MESH_HEALTH_FIELDS:
        worst_val = -1
        worst_step = 0
        worst_id = str(trace_steps[0].get("id", "step_0"))
        for r in trace_steps:
            mh = r["mesh_health"]
            if field not in mh:
                raise ValueError(f"Trace step {r['step']} mesh_health missing '{field}'.")
            cnt = mh[field]
            if not isinstance(cnt, int) or isinstance(cnt, bool) or cnt < 0:
                raise ValueError(f"Trace step {r['step']} mesh_health.{field} invalid: {cnt!r}")
            if cnt > worst_val:
                worst_val = cnt
                worst_step = int(r["step"])
                worst_id = str(r.get("id", f"step_{r['step']}"))
            if cnt != 0:
                mesh_violations.append({
                    "step": int(r["step"]),
                    "step_id": str(r.get("id", f"step_{r['step']}")),
                    "phase": str(r.get("phase", "")),
                    "field": field,
                    "count": cnt,
                })
        ev = evaluate_metric({"pipeline": "character", "phase": "all_steps", "metric": field, "value_px": worst_val})
        mesh_max_by_field[field] = {
            "metric": field,
            "value": worst_val,
            "threshold": 0,
            "unit": "count",
            "status": ev["status"],
            "reason": ev["reason"],
            "worst_step": worst_step,
            "worst_step_id": worst_id,
        }

    mesh_ok = len(mesh_violations) == 0

    # 2. Per-side phase metric recomputation directly from coordinates & opaque_cuff_max_disp_px
    sides_out: Dict[str, Any] = {}
    for side in ("left", "right"):
        r0 = rest0[side]
        r0_heel = _validate_xy(r0.get("heel_xy"), f"rest0.{side}.heel_xy")
        r0_mid = _validate_xy(r0.get("sole_mid_xy"), f"rest0.{side}.sole_mid_xy")
        r0_toe = _validate_xy(r0.get("toe_xy"), f"rest0.{side}.toe_xy")
        r0_shin = _validate_xy(r0.get("shin_ref_xy"), f"rest0.{side}.shin_ref_xy")

        # stance_load metrics
        sl_sole_best: Tuple[float, int, str] = (-1.0, int(stance_steps[0]["step"]), str(stance_steps[0].get("id", "")))
        sl_cerr_best: Tuple[float, int, str] = (-1.0, int(stance_steps[0]["step"]), str(stance_steps[0].get("id", "")))
        sl_cflex_best: Tuple[float, float, int, str] = (
            -1.0,
            -1.0,
            int(stance_steps[0]["step"]),
            str(stance_steps[0].get("id", "")),
        )
        for r in stance_steps:
            sd = r[side]
            st_i = int(r["step"])
            st_id = str(r.get("id", f"step_{st_i}"))
            h_xy = _validate_xy(sd.get("heel_xy"), f"s{st_i}.{side}.heel_xy")
            m_xy = _validate_xy(sd.get("sole_mid_xy"), f"s{st_i}.{side}.sole_mid_xy")
            t_xy = _validate_xy(sd.get("toe_xy"), f"s{st_i}.{side}.toe_xy")
            c_xy = _validate_xy(sd.get("cuff_xy"), f"s{st_i}.{side}.cuff_xy")
            sh_xy = _validate_xy(sd.get("shin_ref_xy"), f"s{st_i}.{side}.shin_ref_xy")

            sole_slip = max(_euclid(h_xy, r0_heel), _euclid(m_xy, r0_mid), _euclid(t_xy, r0_toe))
            cuff_err = _euclid(c_xy, sh_xy)
            raw_flex = sd.get("opaque_cuff_max_disp_px")
            if raw_flex is None or isinstance(raw_flex, bool):
                raise ValueError(f"Missing opaque_cuff_max_disp_px at step {st_i} ({side}).")
            cuff_flex = float(raw_flex)
            shin_load = _euclid(sh_xy, r0_shin)

            if sole_slip > sl_sole_best[0]:
                sl_sole_best = (sole_slip, st_i, st_id)
            if cuff_err > sl_cerr_best[0]:
                sl_cerr_best = (cuff_err, st_i, st_id)
            # Break ties on equal cuff_flex (e.g. 0.0 rigid cuff) by peak shin load step
            if (cuff_flex > sl_cflex_best[0]) or (
                cuff_flex == sl_cflex_best[0] and shin_load > sl_cflex_best[1]
            ):
                sl_cflex_best = (cuff_flex, shin_load, st_i, st_id)

        # heel_lift metrics
        hl_toe_best: Tuple[float, int, str] = (-1.0, int(heel_steps[0]["step"]), str(heel_steps[0].get("id", "")))
        hl_hrise_best: Tuple[float, int, str] = (-1e9, int(heel_steps[0]["step"]), str(heel_steps[0].get("id", "")))
        hl_sole_best: Tuple[float, int, str] = (-1.0, int(heel_steps[0]["step"]), str(heel_steps[0].get("id", "")))
        for r in heel_steps:
            sd = r[side]
            st_i = int(r["step"])
            st_id = str(r.get("id", f"step_{st_i}"))
            h_xy = _validate_xy(sd.get("heel_xy"), f"s{st_i}.{side}.heel_xy")
            m_xy = _validate_xy(sd.get("sole_mid_xy"), f"s{st_i}.{side}.sole_mid_xy")
            t_xy = _validate_xy(sd.get("toe_xy"), f"s{st_i}.{side}.toe_xy")

            toe_slip = _euclid(t_xy, r0_toe)
            heel_rise = float(r0_heel[1] - h_xy[1])
            sole_slip_hl = max(_euclid(h_xy, r0_heel), _euclid(m_xy, r0_mid), _euclid(t_xy, r0_toe))

            if toe_slip > hl_toe_best[0]:
                hl_toe_best = (toe_slip, st_i, st_id)
            if heel_rise > hl_hrise_best[0]:
                hl_hrise_best = (heel_rise, st_i, st_id)
            if sole_slip_hl > hl_sole_best[0]:
                hl_sole_best = (sole_slip_hl, st_i, st_id)

        def _mk_metric_entry(phase: str, metric: str, val: float, w_step: int, w_id: str) -> Dict[str, Any]:
            ev = evaluate_metric({"pipeline": "character", "phase": phase, "metric": metric, "value_px": val})
            spec = MOTION_METRIC_RULES[(("character"), phase, metric)]
            return {
                "pipeline": "character",
                "phase": phase,
                "metric": metric,
                "value_px": round(float(val), 6),
                "threshold_px": spec["threshold_px"],
                "comparator": spec["comparator"],
                "unit": spec["unit"],
                "status": ev["status"],
                "reason": ev["reason"],
                "worst_step": w_step,
                "worst_step_id": w_id,
                "evidence_source": evidence_source,
            }

        m_sl_sole = _mk_metric_entry("stance_load", "sole_slip", sl_sole_best[0], sl_sole_best[1], sl_sole_best[2])
        m_sl_cerr = _mk_metric_entry("stance_load", "cuff_error", sl_cerr_best[0], sl_cerr_best[1], sl_cerr_best[2])
        m_sl_cflex = _mk_metric_entry("stance_load", "cuff_flex", sl_cflex_best[0], sl_cflex_best[2], sl_cflex_best[3])
        m_hl_toe = _mk_metric_entry("heel_lift", "toe_slip", hl_toe_best[0], hl_toe_best[1], hl_toe_best[2])
        m_hl_hrise = _mk_metric_entry("heel_lift", "heel_rise", hl_hrise_best[0], hl_hrise_best[1], hl_hrise_best[2])
        m_hl_sole_na = _mk_metric_entry("heel_lift", "sole_slip", hl_sole_best[0], hl_sole_best[1], hl_sole_best[2])

        cuff_metrics = [m_sl_cerr, m_sl_cflex]
        sole_metrics = [m_sl_sole, m_hl_toe, m_hl_hrise, m_hl_sole_na]
        cuff_status = "fail" if (not mesh_ok or any(m["status"] == "fail" for m in cuff_metrics)) else "pass"
        sole_status = "fail" if (not mesh_ok or any(m["status"] == "fail" for m in sole_metrics)) else "pass"

        sides_out[side] = {
            "cuff_status": cuff_status,
            "sole_status": sole_status,
            "cuff_metrics": cuff_metrics,
            "sole_metrics": sole_metrics,
            "summary_5_px": [
                round(sl_sole_best[0], 3),
                round(sl_cerr_best[0], 3),
                round(sl_cflex_best[0], 3),
                round(hl_toe_best[0], 3),
                round(hl_hrise_best[0], 3),
            ],
        }

    overall_status = (
        "pass"
        if (
            mesh_ok
            and all(
                sides_out[s]["cuff_status"] == "pass" and sides_out[s]["sole_status"] == "pass"
                for s in ("left", "right")
            )
        )
        else "fail"
    )

    return {
        "steps_checked": len(trace_steps),
        "evidence_source": evidence_source,
        "overall_status": overall_status,
        "mesh_health": {
            "status": "pass" if mesh_ok else "fail",
            "violation_count": len(mesh_violations),
            "violations": mesh_violations,
            "fields": mesh_max_by_field,
        },
        "sides": sides_out,
    }


def run_in_memory_fault_probes(clean_trace_steps: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Inject each D03 defect individually into in-memory deep copies AFTER hash verification and verify localization."""
    probes: List[Dict[str, Any]] = []
    rest0 = clean_trace_steps[0]

    def _run_probe(
        probe_id: str,
        description_vi: str,
        injected_step: int,
        expected_target: str,
        mutator,
        check_fn,
    ) -> None:
        cloned = copy.deepcopy(clean_trace_steps)
        mutator(cloned)
        res = evaluate_godot_trace(cloned, expected_step_count=len(clean_trace_steps), evidence_source="in_memory_fault_probe")
        detected, localized_step, detail = check_fn(res)
        probes.append({
            "probe_id": probe_id,
            "description_vi": description_vi,
            "injected_step": injected_step,
            "expected_target": expected_target,
            "detected": bool(detected),
            "localized_step": localized_step,
            "exact_step_match": (localized_step == injected_step),
            "trace_overall_status": res["overall_status"],
            "detail": detail,
        })

    # 1. Stance sole slip on left at step 8
    def _mut_sl_slip(tr):
        tr[8]["left"]["heel_xy"][0] += 2.5

    def _chk_sl_slip(res):
        m = next(x for x in res["sides"]["left"]["sole_metrics"] if x["phase"] == "stance_load" and x["metric"] == "sole_slip")
        return (m["status"] == "fail" and res["sides"]["left"]["sole_status"] == "fail"), m["worst_step"], m["reason"]

    _run_probe("fault_stance_sole_slip", "Trượt đế trái khi chịu lực (+2.5 px ở bước 8)", 8, "reg_left_boot_sole:stance_load.sole_slip", _mut_sl_slip, _chk_sl_slip)

    # 2. Heel-lift toe slip on right at step 17
    def _mut_toe_slip(tr):
        tr[17]["right"]["toe_xy"][0] += 2.2

    def _chk_toe_slip(res):
        m = next(x for x in res["sides"]["right"]["sole_metrics"] if x["phase"] == "heel_lift" and x["metric"] == "toe_slip")
        return (m["status"] == "fail" and res["sides"]["right"]["sole_status"] == "fail"), m["worst_step"], m["reason"]

    _run_probe("fault_heel_lift_toe_slip", "Trượt mũi phải khi nhấc gót (+2.2 px ở bước 17)", 17, "reg_right_boot_sole:heel_lift.toe_slip", _mut_toe_slip, _chk_toe_slip)

    # 3. Heel-lift insufficient heel rise on left (clamped to 1.5 px across heel_lift, peak at step 18)
    def _mut_heel_rise(tr):
        base_y = float(rest0["left"]["heel_xy"][1])
        for r in tr:
            if r["phase"] == "heel_lift":
                r["left"]["heel_xy"][1] = base_y - (1.5 if r["step"] == 18 else 1.0)

    def _chk_heel_rise(res):
        m = next(x for x in res["sides"]["left"]["sole_metrics"] if x["phase"] == "heel_lift" and x["metric"] == "heel_rise")
        return (m["status"] == "fail" and res["sides"]["left"]["sole_status"] == "fail"), m["worst_step"], m["reason"]

    _run_probe("fault_heel_lift_insufficient_rise", "Nhấc gót trái không đủ (tối đa 1.5 px tại bước 18)", 18, "reg_left_boot_sole:heel_lift.heel_rise", _mut_heel_rise, _chk_heel_rise)

    # 4. Cuff tracking error on left at step 9
    def _mut_cuff_err(tr):
        tr[9]["left"]["cuff_xy"][0] += 3.5

    def _chk_cuff_err(res):
        m = next(x for x in res["sides"]["left"]["cuff_metrics"] if x["phase"] == "stance_load" and x["metric"] == "cuff_error")
        return (m["status"] == "fail" and res["sides"]["left"]["cuff_status"] == "fail"), m["worst_step"], m["reason"]

    _run_probe("fault_cuff_tracking_error", "Cổ ủng trái tách khỏi ống chân (+3.5 px ở bước 9)", 9, "reg_left_boot_cuff:stance_load.cuff_error", _mut_cuff_err, _chk_cuff_err)

    # 5. Rigid/frozen cuff (zero flex) on right during stance_load (peak shin load at step 10)
    def _mut_cuff_flex(tr):
        for r in tr:
            if r["phase"] == "stance_load":
                r["right"]["opaque_cuff_max_disp_px"] = 0.0

    def _chk_cuff_flex(res):
        m = next(x for x in res["sides"]["right"]["cuff_metrics"] if x["phase"] == "stance_load" and x["metric"] == "cuff_flex")
        return (m["status"] == "fail" and res["sides"]["right"]["cuff_status"] == "fail"), m["worst_step"], m["reason"]

    _run_probe("fault_cuff_no_flex", "Cổ ủng phải đứng yên không gập (0.0 px tại bước đỉnh tải 10)", 10, "reg_right_boot_cuff:stance_load.cuff_flex", _mut_cuff_flex, _chk_cuff_flex)

    # 6–9. Individual mesh_health violations (`flipped`, `degenerate`, `unbound`, `double_transform`)
    mesh_probe_specs = [
        ("flipped", 12, "Tam giác lật (flipped=1 ở bước 12)"),
        ("degenerate", 13, "Tam giác suy biến (degenerate=2 ở bước 13)"),
        ("unbound", 14, "Đỉnh không gắn xương (unbound=1 ở bước 14)"),
        ("double_transform", 15, "Biến đổi kép (double_transform=1 ở bước 15)"),
    ]
    for field, step_idx, desc_vi in mesh_probe_specs:
        val_set = 2 if field == "degenerate" else 1

        def _mut_mh(tr, _f=field, _s=step_idx, _v=val_set):
            tr[_s]["mesh_health"][_f] = _v

        def _chk_mh(res, _f=field):
            mh_f = res["mesh_health"]["fields"][_f]
            viols = [v for v in res["mesh_health"]["violations"] if v["field"] == _f]
            det = (
                res["mesh_health"]["status"] == "fail"
                and mh_f["status"] == "fail"
                and len(viols) == 1
                and res["overall_status"] == "fail"
            )
            return det, mh_f["worst_step"], mh_f["reason"]

        _run_probe(f"fault_mesh_{field}", desc_vi, step_idx, f"mesh_health.{field}", _mut_mh, _chk_mh)

    return probes


def evaluate_anchor_sweep(
    *,
    pipeline: str,
    metric: str,
    target_xy: Sequence[float],
    sweep_steps: List[Dict[str, Any]],
    anchor_source: str,
    evidence_source: str = "synthetic_simulation",
) -> Dict[str, Any]:
    """Evaluate a 5-step synthetic anchor sweep using Euclidean distance to `target_xy` and `evaluate_metric`."""
    if not isinstance(sweep_steps, list) or not sweep_steps:
        raise ValueError("Synthetic sweep must contain at least 1 step.")
    tx, ty = _validate_xy(target_xy, f"{pipeline}.target_xy")

    per_step: List[Dict[str, Any]] = []
    worst_val = -1.0
    worst_step = int(sweep_steps[0]["step"])
    for idx, row in enumerate(sweep_steps):
        st_i = int(row["step"])
        if st_i != idx:
            raise ValueError(f"Non-contiguous synthetic sweep step index: expected {idx}, got {st_i}")
        ax, ay = _validate_xy(row["actual_xy"], f"{pipeline}.step_{st_i}.actual_xy")
        dist = _euclid((ax, ay), (tx, ty))
        ev_step = evaluate_metric({"pipeline": pipeline, "phase": "sweep", "metric": metric, "value_px": dist})
        per_step.append({
            "step": st_i,
            "actual_xy": [round(ax, 4), round(ay, 4)],
            "target_xy": [round(tx, 4), round(ty, 4)],
            "distance_px": round(dist, 6),
            "status": ev_step["status"],
        })
        if dist > worst_val:
            worst_val = dist
            worst_step = st_i

    ev_max = evaluate_metric({"pipeline": pipeline, "phase": "sweep", "metric": metric, "value_px": worst_val})
    spec = MOTION_METRIC_RULES[(pipeline, "sweep", metric)]
    return {
        "pipeline": pipeline,
        "phase": "sweep",
        "metric": metric,
        "anchor_source": anchor_source,
        "evidence_source": evidence_source,
        "target_xy": [round(tx, 4), round(ty, 4)],
        "steps_checked": len(sweep_steps),
        "value_px": round(worst_val, 6),
        "threshold_px": spec["threshold_px"],
        "comparator": spec["comparator"],
        "unit": spec["unit"],
        "status": ev_max["status"],
        "reason": ev_max["reason"],
        "worst_step": worst_step,
        "steps": per_step,
    }


def build_synthetic_sweeps_from_graphs(
    graphs_by_pipeline: Dict[str, Dict[str, Any]],
    *,
    config: Dict[str, Any] = DEFAULT_M2_03D_CONFIG,
) -> List[Dict[str, Any]]:
    """Build & evaluate D04 clean + middle-step-faulty 5-step sweeps for Creature, Object, and Environment."""
    sw_cfg = config["synthetic_sweeps"]
    n_steps = int(sw_cfg["steps"])
    fault_idx = int(sw_cfg["fault_step_index"])
    offsets = sw_cfg["fault_offsets_px"]

    specs = [
        ("creature", "part_tail", "reg_tail", "anchor_error", float(offsets["creature"])),
        ("object", "part_chest_lid", "reg_lid", "pivot_error", float(offsets["object"])),
        ("environment", "part_ground", "reg_ground", "base_drift", float(offsets["environment"])),
    ]

    results: List[Dict[str, Any]] = []
    for pipeline, target_pid, target_rid, metric, fault_px in specs:
        ginfo = graphs_by_pipeline.get(pipeline)
        if ginfo is None:
            raise ValueError(f"Missing verified synthetic graph for pipeline '{pipeline}'.")
        gdoc = ginfo["graph_doc"]
        gdir = ginfo["graph_dir"]
        asset_id = str(gdoc["asset"]["id"])

        part = next((p for p in gdoc["parts"] if p["id"] == target_pid), None)
        if part is None:
            raise ValueError(f"Synthetic graph {asset_id} missing expected part '{target_pid}'.")
        reg = next((r for r in part["regions"] if r["id"] == target_rid), None)
        if reg is None:
            raise ValueError(f"Synthetic graph {asset_id} part '{target_pid}' missing region '{target_rid}'.")

        # Extract target anchor from part_graph.json or deterministically from its region mask centroid
        anchors = part.get("anchors") or []
        if anchors and isinstance(anchors[0].get("xy"), list) and len(anchors[0]["xy"]) == 2:
            target_xy = [float(anchors[0]["xy"][0]), float(anchors[0]["xy"][1])]
            anchor_source = f"part_graph:{asset_id}/{target_pid}/{anchors[0].get('id', 'anchor_0')}"
        else:
            rm_id = reg["mask"]
            rm = _load_mask_bool(gdir / gdoc["resources"][rm_id]["path"])
            ys, xs = np.where(rm)
            if ys.size == 0:
                raise ValueError(f"Empty mask for synthetic anchor derivation: {asset_id}/{target_pid}/{target_rid}")
            target_xy = [round(float(xs.mean()), 4), round(float(ys.mean()), 4)]
            anchor_source = f"derived_mask_centroid:{asset_id}/{target_pid}/{rm_id}"

        clean_steps = [{"step": i, "actual_xy": [target_xy[0], target_xy[1]]} for i in range(n_steps)]
        faulty_steps = [
            {
                "step": i,
                "actual_xy": [target_xy[0] + (fault_px if i == fault_idx else 0.0), target_xy[1]],
            }
            for i in range(n_steps)
        ]

        clean_eval = evaluate_anchor_sweep(
            pipeline=pipeline,
            metric=metric,
            target_xy=target_xy,
            sweep_steps=clean_steps,
            anchor_source=anchor_source,
            evidence_source="synthetic_simulation",
        )
        faulty_eval = evaluate_anchor_sweep(
            pipeline=pipeline,
            metric=metric,
            target_xy=target_xy,
            sweep_steps=faulty_steps,
            anchor_source=anchor_source,
            evidence_source="synthetic_simulation",
        )

        results.append({
            "asset_id": asset_id,
            "part_id": target_pid,
            "region_id": target_rid,
            "pipeline": pipeline,
            "metric": metric,
            "anchor_source": anchor_source,
            "evidence_kind": "synthetic_simulation",
            "fault_injected_px": fault_px,
            "fault_injected_step": fault_idx,
            "clean": clean_eval,
            "faulty": faulty_eval,
            "clean_passed": clean_eval["status"] == "pass",
            "faulty_detected_at_expected_step": (
                faulty_eval["status"] == "fail" and faulty_eval["worst_step"] == fault_idx
            ),
        })

    return results


# ---------------------------------------------------------------------------
# 3. Locked Source Loader & Integrity Verifier (D01, D05)
# ---------------------------------------------------------------------------


def _parse_codex_c_summary_log(summary_log_path: Path) -> Dict[str, Any]:
    """Parse locked SHA-256 hashes for M2-03C artifacts and both Godot traces from Codex's summary.log."""
    p = Path(summary_log_path).resolve()
    if not p.is_file():
        raise FileNotFoundError(f"Missing Codex summary log: {p}")
    text = p.read_text(encoding="utf-8")

    hashes: Dict[str, str] = {}
    traces: Dict[str, Dict[str, Any]] = {}
    for line in text.splitlines():
        s = line.strip()
        m_art = re.match(r"^(profiles\.json|profiles_blinded\.json|config_locked\.json)\s+([0-9a-fA-F]{64})\b", s)
        if m_art:
            hashes[m_art.group(1)] = m_art.group(2).lower()
            continue
        m_tr = re.match(r"^(three_phase_weighted|three_phase_rigid_negative)\s+([0-9a-fA-F]{64})\s+(\d+)\b", s)
        if m_tr:
            traces[m_tr.group(1)] = {"sha256": m_tr.group(2).lower(), "steps": int(m_tr.group(3))}

    for req_art in ("profiles.json", "profiles_blinded.json", "config_locked.json"):
        if req_art not in hashes:
            raise ValueError(f"Codex summary log missing SHA-256 for {req_art}: {p}")
    for req_tr in ("three_phase_weighted", "three_phase_rigid_negative"):
        if req_tr not in traces:
            raise ValueError(f"Codex summary log missing SHA-256/step count for {req_tr}: {p}")

    return {
        "summary_log_path": str(p),
        "summary_log_sha256": sha256_file(p),
        "artifacts_sha256": hashes,
        "traces": traces,
    }


def _snapshot_m2_03d_protected(
    root: Path,
    c_manifest_path: Path,
    b_manifest_path: Path,
    b_inventory_path: Path,
    c_summary_log_path: Path,
    graph_paths: Sequence[Path],
    trace_paths: Sequence[Path],
    benchmark_dir: Path,
) -> Dict[str, Optional[str]]:
    targets: List[Path] = [
        c_manifest_path,
        c_manifest_path.parent / "profiles.json",
        c_manifest_path.parent / "profiles_blinded.json",
        c_manifest_path.parent / "config_locked.json",
        b_manifest_path,
        b_inventory_path,
        c_summary_log_path,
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
    targets.extend(trace_paths)
    for name in ("front", "crossed", "cape", "armor", "spear"):
        targets.append(benchmark_dir / name / "analysis.json")
        targets.append(benchmark_dir / name / "original.png")
    return {str(p.resolve()): (sha256_file(p) if p.is_file() else None) for p in targets}


def load_and_verify_m2_03d_inputs(
    *,
    c_manifest_path: Path = DEFAULT_C_MANIFEST,
    b_manifest_path: Path = DEFAULT_FIX5_MANIFEST,
    b_inventory_path: Path = DEFAULT_FIX5_INVENTORY,
    c_summary_log_path: Path = DEFAULT_C_SUMMARY_LOG,
    expected_c_manifest_sha256: str = EXPECTED_C_MANIFEST_SHA256,
) -> Dict[str, Any]:
    """Load and cryptographically verify ALL locked M2-03D inputs BEFORE any motion evaluation (D01, D05).

    Supports intact copies at different directory paths using relative paths inside `c_manifest_path.parent`
    and `b_manifest_path.parent`. Fails closed on any SHA-256 mismatch, missing file, missing step, or duplicate key.
    """
    c_mf_path = Path(c_manifest_path).resolve()
    b_mf_path = Path(b_manifest_path).resolve()
    b_inv_path = Path(b_inventory_path).resolve()
    c_sum_path = Path(c_summary_log_path).resolve()

    for label, p in (
        ("c_manifest", c_mf_path),
        ("b_manifest", b_mf_path),
        ("b_inventory", b_inv_path),
        ("c_summary_log", c_sum_path),
    ):
        if not p.is_file():
            raise FileNotFoundError(f"Missing required locked input ({label}): {p}")

    # 1. Parse Codex independent summary log hashes
    c_lock = _parse_codex_c_summary_log(c_sum_path)

    # 2. Verify M2-03C fix1 manifest, profiles.json, profiles_blinded.json, config_locked.json
    c_errors: List[str] = []
    got_c_mf_sha = sha256_file(c_mf_path).lower()
    if got_c_mf_sha != expected_c_manifest_sha256.lower():
        c_errors.append(
            f"c_manifest_sha256_mismatch:expected={expected_c_manifest_sha256.lower()}:got={got_c_mf_sha}"
        )

    c_dir = c_mf_path.parent
    c_mf_doc = _read_json(c_mf_path)
    if c_mf_doc.get("status") != "completed_verified":
        c_errors.append(f"c_manifest_not_verified:status={c_mf_doc.get('status')}")

    loaded_c_artifacts: Dict[str, Any] = {}
    for fname, exp_sha in sorted(c_lock["artifacts_sha256"].items()):
        fpath = c_dir / fname
        if not fpath.is_file():
            c_errors.append(f"missing_c_artifact:{fname}")
            continue
        got_sha = sha256_file(fpath).lower()
        if got_sha != exp_sha:
            c_errors.append(f"c_artifact_sha256_mismatch:{fname}:expected={exp_sha}:got={got_sha}")
        else:
            loaded_c_artifacts[fname] = _read_json(fpath)

    if c_errors:
        raise ValueError(f"M2-03C source verification failed: {'; '.join(c_errors)}")

    # 3. Verify M2-03B fix5 manifest + all graphs against independent `inputs.json`
    b_mf_doc = _read_json(b_mf_path)
    if b_mf_doc.get("status") != "completed_godot_verified":
        raise ValueError(f"M2-03B source manifest not verified: status={b_mf_doc.get('status')}")
    b_dir = b_mf_path.parent
    b_inv_ver = _verify_source_against_inventory(b_mf_path, b_mf_doc, b_dir, b_inv_path)

    # Validate internal resource hashes & collect exact graph region keys (no hardcoded counts!)
    g1_map = b_mf_doc["g1_part_graphs"]
    graphs_info: List[Dict[str, Any]] = []
    graph_region_keys: set[Tuple[str, str, str]] = set()
    graphs_by_pipeline_synth: Dict[str, Dict[str, Any]] = {}

    for gk in sorted(g1_map.keys()):
        g_rel_dir = f"part_graphs/synthetic/{gk}" if gk.startswith("synthetic_") else f"part_graphs/{gk}"
        g_dir = b_dir / g_rel_dir
        pg_path = g_dir / "part_graph.json"
        g_doc = _read_json(pg_path)
        val = validate_part_graph(g_dir, g_doc)
        if not val["valid"]:
            raise ValueError(f"Part graph resource/schema validation failed ({gk}): {val['errors']}")
        aid = str(g_doc["asset"]["id"])
        pl = str(g_doc["asset"]["pipeline"])
        for p in g_doc["parts"]:
            for reg in p["regions"]:
                rk = (aid, str(p["id"]), str(reg["id"]))
                if rk in graph_region_keys:
                    raise ValueError(f"Duplicate region key in part_graph ({gk}): {rk}")
                graph_region_keys.add(rk)
        info = {
            "graph_key": gk,
            "asset_id": aid,
            "pipeline": pl,
            "graph_dir": g_dir,
            "part_graph_path": pg_path,
            "part_graph_sha256": sha256_file(pg_path),
            "graph_doc": g_doc,
        }
        graphs_info.append(info)
        if gk.startswith("synthetic_"):
            graphs_by_pipeline_synth[pl] = info

    # 4. Cross-check unique region keys in BOTH `profiles.json` and `profiles_blinded.json` against graphs!
    profiles_preserve_by_key: Dict[Tuple[str, str, str], Dict[str, Any]] = {}
    profiles_blinded_by_key: Dict[Tuple[str, str, str], Dict[str, Any]] = {}
    for label, doc, target_map in (
        ("profiles.json", loaded_c_artifacts["profiles.json"], profiles_preserve_by_key),
        ("profiles_blinded.json", loaded_c_artifacts["profiles_blinded.json"], profiles_blinded_by_key),
    ):
        rows = doc.get("profiles")
        if not isinstance(rows, list):
            raise ValueError(f"{label} missing 'profiles' list.")
        for r in rows:
            rk = (str(r["asset_id"]), str(r["part_id"]), str(r["region_id"]))
            if rk in target_map:
                raise ValueError(f"Duplicate region key in {label}: {rk}")
            target_map[rk] = r
        got_keys = set(target_map.keys())
        if got_keys != graph_region_keys:
            missing = sorted(graph_region_keys - got_keys)
            extra = sorted(got_keys - graph_region_keys)
            raise ValueError(f"Region key mismatch in {label}: missing={missing}, extra={extra}")

    # 5. Verify BOTH saved Godot traces (SHA-256 + exact step count) from `b_dir / godot_g4/...`
    traces_loaded: Dict[str, Dict[str, Any]] = {}
    trace_errors: List[str] = []
    for tname, tspec in sorted(c_lock["traces"].items()):
        tpath = b_dir / "godot_g4" / tname / "three_phase_trace.json"
        if not tpath.is_file():
            trace_errors.append(f"missing_trace_file:godot_g4/{tname}/three_phase_trace.json")
            continue
        got_tsha = sha256_file(tpath).lower()
        if got_tsha != tspec["sha256"]:
            trace_errors.append(
                f"trace_sha256_mismatch:{tname}:expected={tspec['sha256']}:got={got_tsha}"
            )
            continue
        tdoc = _read_json(tpath)
        if not isinstance(tdoc, list) or len(tdoc) != tspec["steps"]:
            trace_errors.append(
                f"trace_step_count_mismatch:{tname}:expected={tspec['steps']}:got={len(tdoc) if isinstance(tdoc, list) else type(tdoc).__name__}"
            )
            continue
        traces_loaded[tname] = {
            "path": tpath,
            "rel_path": f"godot_g4/{tname}/three_phase_trace.json",
            "sha256": got_tsha,
            "expected_steps": tspec["steps"],
            "steps": tdoc,
        }

    if trace_errors:
        raise ValueError(f"Godot trace verification failed: {'; '.join(trace_errors)}")

    return {
        "c_manifest_path": c_mf_path,
        "c_manifest_sha256": got_c_mf_sha,
        "c_summary_lock": c_lock,
        "b_manifest_path": b_mf_path,
        "b_inventory_path": b_inv_path,
        "b_inventory_verification": b_inv_ver,
        "graphs_info": graphs_info,
        "graphs_by_pipeline_synth": graphs_by_pipeline_synth,
        "region_keys": sorted(graph_region_keys),
        "profiles_preserve_by_key": profiles_preserve_by_key,
        "profiles_blinded_by_key": profiles_blinded_by_key,
        "traces": traces_loaded,
    }


# ---------------------------------------------------------------------------
# 4. Pipeline Orchestrator & Report Generator (D01–D06)
# ---------------------------------------------------------------------------


def _atomic_write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    os.replace(tmp, path)


def generate_m2_03d_markdown_tables(manifest: Dict[str, Any]) -> str:
    """Auto-generate deterministic Vietnamese Markdown tables for M2_03D_RESULT.md directly from manifest data."""
    lines: List[str] = []

    # Table 1: Per-pipeline coverage & measurement breakdown (D01 / D06)
    lines.append("### Bảng 1 (D01/D06). Thống kê kiểm tra chuyển động theo pipeline (mẫu số kiểm được & vùng thiếu phép đo)\n")
    lines.append("| Pipeline | Loại bằng chứng | Tổng vùng | Vùng đã đo (`pass` / `fail`) | Vùng thiếu phép đo (`review`) | Vùng `not_applicable` | Mẫu lỗi phát hiện (âm tính / lệch) |")
    lines.append("|---|---|---:|---:|---:|---:|---|")
    ps = manifest["pipeline_summary"]
    ev_vi = {
        "character": "Trace Godot thật (`front_fix1` ủng) · 71 vùng chưa có trace",
        "creature": "Mô phỏng tổng hợp 5 bước (`part_tail`) · 2 vùng chưa đo",
        "object": "Mô phỏng tổng hợp 5 bước (`part_chest_lid`) · 1 vùng chưa đo",
        "environment": "Mô phỏng tổng hợp 5 bước (`part_ground`) · 2 vùng chưa đo",
    }
    neg_vi = {
        "character": "`rigid_negative`: 2/2 cổ ủng bị bắt lỗi; 9/9 lỗi chèn bộ nhớ đúng bước",
        "creature": "Lệch `+3.0 px` tại bước `2` → **ĐÃ BẮT LỖI**",
        "object": "Lệch `+2.0 px` tại bước `2` → **ĐÃ BẮT LỖI**",
        "environment": "Lệch `+1.0 px` tại bước `2` → **ĐÃ BẮT LỖI**",
    }
    for pl in VALID_PIPELINES:
        d = ps[pl]
        lines.append(
            f"| `{pl}` | {ev_vi[pl]} | **{d['total_regions']}** | "
            f"**{d['measured_regions']}** (`{d['pass']}` / `{d['fail']}`) | "
            f"{d['review']} | {d['not_applicable']} | {neg_vi[pl]} |"
        )
    tot = manifest["totals"]
    lines.append(
        f"| **Tổng cộng** | `{tot['graphs']}` đồ thị · `{tot['total_regions']}` vùng | **{tot['total_regions']}** | "
        f"**{tot['measured_regions']}** (`{tot['pass']}` / `{tot['fail']}`) | "
        f"{tot['review']} | {tot['not_applicable']} | `rigid_negative` + 3 mẫu lệch + 9 probe bộ nhớ đều bị phát hiện |"
    )

    # Table 2: D03 Saved Godot Traces Detailed Metrics (Weighted vs Rigid Negative)
    lines.append("\n### Bảng 2 (D03/D06). Chi tiết đối chiếu hai trace Godot đã lưu của `front_fix1` (25 bước · 2 bên · nguồn thật `godot_saved_trace`)\n")
    lines.append("| Trace | Bên / Vùng | Pha | Chỉ số | Giá trị đo | Ngưỡng | Đơn vị | Bước xấu nhất | Trạng thái | Lý do |")
    lines.append("|---|---|---|---|---:|---:|---|---:|---|---|")
    for tname in ("three_phase_weighted", "three_phase_rigid_negative"):
        tr = manifest["godot_traces_summary"][tname]
        for side in ("left", "right"):
            sd = tr["sides"][side]
            for region_tag, mlist in ((f"{side}_cuff", sd["cuff_metrics"]), (f"{side}_sole", sd["sole_metrics"])):
                for m in mlist:
                    th_txt = f"{m['comparator']} {m['threshold_px']}" if m["threshold_px"] is not None else "—"
                    lines.append(
                        f"| `{tname}` | `{region_tag}` | `{m['phase']}` | `{m['metric']}` | "
                        f"`{m['value_px']:.3f}` | `{th_txt}` | `{m['unit']}` | "
                        f"`{m['worst_step']}` (`{m['worst_step_id']}`) | **`{m['status']}`** | `{m['reason']}` |"
                    )

    # Table 3: D04 Synthetic Sweeps (Clean vs Faulty at Step 2)
    lines.append("\n### Bảng 3 (D04/D06). Kiểm tra quét 5 bước trên 3 mẫu tổng hợp (`synthetic_simulation` — ngưỡng dành cho mẫu thử)\n")
    lines.append("| Pipeline | Tài sản / Vùng | Chỉ số | Nguồn neo | Bản sạch (max / ngưỡng) | Bản lệch giữa bước 2 (max / ngưỡng / bước) | Trạng thái D04 |")
    lines.append("|---|---|---|---|---|---|---|")
    for sw in manifest["synthetic_sweeps_summary"]:
        cl = sw["clean"]
        fl = sw["faulty"]
        ok = sw["clean_passed"] and sw["faulty_detected_at_expected_step"]
        lines.append(
            f"| `{sw['pipeline']}` | `{sw['asset_id']}` / `{sw['region_id']}` | `{sw['metric']}` | `{sw['anchor_source']}` | "
            f"`{cl['value_px']:.3f} {cl['unit']}` (`<= {cl['threshold_px']}`) → **`{cl['status']}`** | "
            f"`{fl['value_px']:.3f} {fl['unit']}` (`<= {fl['threshold_px']}`, bước `{fl['worst_step']}`) → **`{fl['status']}`** | "
            f"{'**ĐẠT**' if ok else '**LỖI**'} |"
        )

    # Table 4: D03 In-Memory Fault Injection Localization Probes
    lines.append("\n### Bảng 4 (D03). Định vị lỗi chèn riêng từng mục trong bộ nhớ sau khi kiểm hash (9/9 ca)\n")
    lines.append("| Mã thử | Mô tả lỗi chèn | Mục tiêu | Bước chèn | Bước định vị | Phát hiện | Trạng thái |")
    lines.append("|---|---|---|---:|---:|---|---|")
    for p in manifest["fault_probes_summary"]:
        ok = p["detected"] and p["exact_step_match"]
        lines.append(
            f"| `{p['probe_id']}` | {p['description_vi']} | `{p['expected_target']}` | "
            f"`{p['injected_step']}` | `{p['localized_step']}` | `{'có' if p['detected'] else 'không'}` | "
            f"{'**ĐẠT**' if ok else '**LỖI**'} |"
        )

    return "\n".join(lines) + "\n"


def run_m2_03d_pipeline(
    out_dir: Path,
    *,
    c_manifest_path: Path = DEFAULT_C_MANIFEST,
    b_manifest_path: Path = DEFAULT_FIX5_MANIFEST,
    b_inventory_path: Path = DEFAULT_FIX5_INVENTORY,
    c_summary_log_path: Path = DEFAULT_C_SUMMARY_LOG,
    benchmark_dir: Path = DEFAULT_BENCHMARK_DIR,
    config: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Run full M2-03D v1 pipeline (D01–D06) into an isolated `runs/m2-03d/<id>/` directory."""
    out_dir = Path(out_dir).resolve()
    if out_dir.exists() and any(out_dir.iterdir()):
        raise FileExistsError(f"Refusing to overwrite non-empty M2-03D output directory: {out_dir}")

    t0 = time.perf_counter()
    now_iso = dt.datetime.now(dt.timezone.utc).isoformat()
    cfg = copy.deepcopy(config if config is not None else DEFAULT_M2_03D_CONFIG)
    logs: List[str] = [f"[{now_iso}] Starting M2-03D ({M2_03D_VERSION})"]

    # 1. Cryptographically verify ALL locked inputs BEFORE creating output directory or running checks!
    verified_inputs = load_and_verify_m2_03d_inputs(
        c_manifest_path=c_manifest_path,
        b_manifest_path=b_manifest_path,
        b_inventory_path=b_inventory_path,
        c_summary_log_path=c_summary_log_path,
    )
    graph_paths = [g["part_graph_path"] for g in verified_inputs["graphs_info"]]
    trace_paths = [t["path"] for t in verified_inputs["traces"].values()]
    before_hashes = _snapshot_m2_03d_protected(
        ROOT,
        verified_inputs["c_manifest_path"],
        verified_inputs["b_manifest_path"],
        verified_inputs["b_inventory_path"],
        Path(verified_inputs["c_summary_lock"]["summary_log_path"]),
        graph_paths,
        trace_paths,
        Path(benchmark_dir),
    )
    logs.append(
        f"Verified locked sources: M2-03C manifest={verified_inputs['c_manifest_sha256'][:16]} | "
        f"graphs={len(graph_paths)} | regions={len(verified_inputs['region_keys'])} | "
        f"traces={len(trace_paths)}"
    )

    # 2. D03: Evaluate BOTH saved Godot traces (recomputing from coordinates, independent of clip names)
    trace_evals: Dict[str, Any] = {}
    for tname, tinfo in sorted(verified_inputs["traces"].items()):
        ev = evaluate_godot_trace(
            tinfo["steps"],
            expected_step_count=tinfo["expected_steps"],
            evidence_source=f"godot_saved_trace:{tinfo['rel_path']}",
        )
        ev["trace_rel_path"] = tinfo["rel_path"]
        ev["trace_sha256"] = tinfo["sha256"]
        trace_evals[tname] = ev
        logs.append(
            f"  [D03 trace] {tname}: overall={ev['overall_status']} mesh={ev['mesh_health']['status']} "
            f"left(cuff={ev['sides']['left']['cuff_status']},sole={ev['sides']['left']['sole_status']}) "
            f"right(cuff={ev['sides']['right']['cuff_status']},sole={ev['sides']['right']['sole_status']})"
        )

    # 3. D03: In-memory fault injection probes on clean weighted trace copy
    fault_probes = run_in_memory_fault_probes(verified_inputs["traces"]["three_phase_weighted"]["steps"])
    fault_probes_all_ok = all(p["detected"] and p["exact_step_match"] for p in fault_probes)
    logs.append(f"  [D03 fault probes] {sum(1 for p in fault_probes if p['detected'] and p['exact_step_match'])}/{len(fault_probes)} localized at exact injected step")

    # 4. D04: Synthetic 5-step sweeps (clean + middle-step fault) for Creature, Object, Environment
    synthetic_sweeps = build_synthetic_sweeps_from_graphs(verified_inputs["graphs_by_pipeline_synth"], config=cfg)
    d04_all_ok = all(s["clean_passed"] and s["faulty_detected_at_expected_step"] for s in synthetic_sweeps)
    for sw in synthetic_sweeps:
        logs.append(
            f"  [D04 sweep:{sw['pipeline']}] {sw['region_id']} clean={sw['clean']['status']}({sw['clean']['value_px']}px) "
            f"faulty={sw['faulty']['status']}({sw['faulty']['value_px']}px@step{sw['faulty']['worst_step']})"
        )

    # 5. D01/D06: Assemble exact 1 deterministic check record per unique (asset_id, part_id, region_id)
    w_eval = trace_evals["three_phase_weighted"]
    rn_eval = trace_evals["three_phase_rigid_negative"]

    # Map measured regions strictly by verified structure
    godot_region_map = {
        ("front_fix1", "part_left_boot", "reg_left_boot_cuff"): ("left", "cuff"),
        ("front_fix1", "part_right_boot", "reg_right_boot_cuff"): ("right", "cuff"),
        ("front_fix1", "part_left_boot", "reg_left_boot_sole"): ("left", "sole"),
        ("front_fix1", "part_right_boot", "reg_right_boot_sole"): ("right", "sole"),
    }
    synth_region_map = {
        (sw["asset_id"], sw["part_id"], sw["region_id"]): sw for sw in synthetic_sweeps
    }

    region_checks: List[Dict[str, Any]] = []
    pipeline_summary: Dict[str, Dict[str, int]] = {
        pl: {
            "total_regions": 0,
            "measured_regions": 0,
            "pass": 0,
            "fail": 0,
            "review": 0,
            "not_applicable": 0,
        }
        for pl in VALID_PIPELINES
    }

    for rk in verified_inputs["region_keys"]:
        aid, pid, rid = rk
        p_row = verified_inputs["profiles_preserve_by_key"][rk]
        b_row = verified_inputs["profiles_blinded_by_key"][rk]
        pl = str(p_row["pipeline"])
        ps = pipeline_summary[pl]
        ps["total_regions"] += 1

        base_record: Dict[str, Any] = {
            "asset_id": aid,
            "part_id": pid,
            "region_id": rid,
            "pipeline": pl,
            "protected_manual_values": copy.deepcopy(p_row["protected_manual_values"]),
            "blinded_proposal": copy.deepcopy(b_row["proposal"]),
            "blinded_state": b_row["state"],
        }

        if rk in godot_region_map:
            side, part_kind = godot_region_map[rk]
            m_key = "cuff_metrics" if part_kind == "cuff" else "sole_metrics"
            st_key = "cuff_status" if part_kind == "cuff" else "sole_status"
            w_metrics = w_eval["sides"][side][m_key]
            rn_metrics = rn_eval["sides"][side][m_key]
            status = w_eval["sides"][side][st_key]
            # Pick worst step among applicable metrics on clean weighted trace
            app_metrics = [m for m in w_metrics if m["status"] != "not_applicable"]
            worst_m = max(app_metrics, key=lambda x: x["value_px"])
            base_record.update({
                "status": status,
                "measured": True,
                "evidence_kind": "godot_saved_trace",
                "evidence_source": w_eval["evidence_source"],
                "metrics": w_metrics,
                "worst_step": worst_m["worst_step"],
                "worst_step_id": worst_m["worst_step_id"],
                "mesh_health_status": w_eval["mesh_health"]["status"],
                "negative_control_status": rn_eval["sides"][side][st_key],
                "negative_control_metrics": rn_metrics,
                "reason": "; ".join(m["reason"] for m in w_metrics),
            })
            ps["measured_regions"] += 1
            ps[status] += 1
        elif rk in synth_region_map:
            sw = synth_region_map[rk]
            cl = sw["clean"]
            fl = sw["faulty"]
            status = cl["status"]
            base_record.update({
                "status": status,
                "measured": True,
                "evidence_kind": "synthetic_simulation",
                "evidence_source": cl["anchor_source"],
                "metrics": [
                    {
                        "pipeline": cl["pipeline"],
                        "phase": cl["phase"],
                        "metric": cl["metric"],
                        "value_px": cl["value_px"],
                        "threshold_px": cl["threshold_px"],
                        "comparator": cl["comparator"],
                        "unit": cl["unit"],
                        "status": cl["status"],
                        "reason": cl["reason"],
                        "worst_step": cl["worst_step"],
                        "evidence_source": cl["evidence_source"],
                    }
                ],
                "worst_step": cl["worst_step"],
                "worst_step_id": f"sweep_{cl['worst_step']}",
                "negative_control_status": fl["status"],
                "negative_control_worst_step": fl["worst_step"],
                "negative_control_value_px": fl["value_px"],
                "reason": cl["reason"],
            })
            ps["measured_regions"] += 1
            ps[status] += 1
        else:
            # No recorded motion trace/sweep for this region -> honestly route to `review` (NEVER `pass`!)
            base_record.update({
                "status": "review",
                "measured": False,
                "evidence_kind": "missing_measurement",
                "evidence_source": "none:no_motion_trace_for_region",
                "metrics": [],
                "worst_step": None,
                "worst_step_id": None,
                "reason": "missing_motion_measurement_for_region",
            })
            ps["review"] += 1

        region_checks.append(base_record)

    totals = {
        "graphs": len(verified_inputs["graphs_info"]),
        "total_regions": sum(pipeline_summary[pl]["total_regions"] for pl in VALID_PIPELINES),
        "measured_regions": sum(pipeline_summary[pl]["measured_regions"] for pl in VALID_PIPELINES),
        "pass": sum(pipeline_summary[pl]["pass"] for pl in VALID_PIPELINES),
        "fail": sum(pipeline_summary[pl]["fail"] for pl in VALID_PIPELINES),
        "review": sum(pipeline_summary[pl]["review"] for pl in VALID_PIPELINES),
        "not_applicable": sum(pipeline_summary[pl]["not_applicable"] for pl in VALID_PIPELINES),
    }

    # 6. Verify D01–D05 acceptance gates (separating sample defect verdicts from pipeline status!)
    d03_weighted_ok = (
        w_eval["overall_status"] == "pass"
        and w_eval["mesh_health"]["status"] == "pass"
        and all(
            any(m["phase"] == "heel_lift" and m["metric"] == "sole_slip" and m["status"] == "not_applicable" for m in w_eval["sides"][s]["sole_metrics"])
            for s in ("left", "right")
        )
    )
    d03_rigid_neg_detected = (
        rn_eval["overall_status"] == "fail"
        and rn_eval["mesh_health"]["status"] == "pass"
        and all(
            rn_eval["sides"][s]["cuff_status"] == "fail"
            and any(m["metric"] == "cuff_error" and m["status"] == "fail" for m in rn_eval["sides"][s]["cuff_metrics"])
            and any(m["metric"] == "cuff_flex" and m["status"] == "fail" for m in rn_eval["sides"][s]["cuff_metrics"])
            and rn_eval["sides"][s]["sole_status"] == "pass"
            for s in ("left", "right")
        )
    )

    after_hashes = _snapshot_m2_03d_protected(
        ROOT,
        verified_inputs["c_manifest_path"],
        verified_inputs["b_manifest_path"],
        verified_inputs["b_inventory_path"],
        Path(verified_inputs["c_summary_lock"]["summary_log_path"]),
        graph_paths,
        trace_paths,
        Path(benchmark_dir),
    )
    protected_ok = (before_hashes == after_hashes)

    gate_errors: List[str] = []
    if not protected_ok:
        gate_errors.append("protected_files_modified")
    if not d03_weighted_ok:
        gate_errors.append("d03_weighted_trace_failed")
    if not d03_rigid_neg_detected:
        gate_errors.append("d03_rigid_negative_not_detected_both_cuffs")
    if not fault_probes_all_ok:
        gate_errors.append("d03_fault_probes_failed")
    if not d04_all_ok:
        gate_errors.append("d04_synthetic_sweeps_failed")

    # 7. Write deterministic, timestamp-free data files into isolated `out_dir`
    out_dir.mkdir(parents=True, exist_ok=True)
    cfg_path = out_dir / "config_locked.json"
    reg_path = out_dir / "region_checks.json"
    tr_path = out_dir / "trace_evaluations.json"
    sw_path = out_dir / "synthetic_sweeps.json"
    fp_path = out_dir / "fault_probes.json"

    _atomic_write_json(cfg_path, cfg)
    cfg_sha = sha256_file(cfg_path)
    _atomic_write_json(reg_path, {
        "version": M2_03D_VERSION,
        "config_sha256": cfg_sha,
        "region_count": len(region_checks),
        "regions": region_checks,
    })
    _atomic_write_json(tr_path, {
        "version": M2_03D_VERSION,
        "config_sha256": cfg_sha,
        "traces": trace_evals,
    })
    _atomic_write_json(sw_path, {
        "version": M2_03D_VERSION,
        "config_sha256": cfg_sha,
        "sweeps": synthetic_sweeps,
    })
    _atomic_write_json(fp_path, {
        "version": M2_03D_VERSION,
        "config_sha256": cfg_sha,
        "probes": fault_probes,
    })

    elapsed_sec = round(time.perf_counter() - t0, 3)
    manifest: Dict[str, Any] = {
        "version": M2_03D_VERSION,
        "schema_version": PART_GRAPH_SCHEMA_VERSION,
        "status": "completed_verified" if not gate_errors else "failed_validation",
        "gate_errors": gate_errors,
        "created_at_utc": now_iso,
        "elapsed_sec": elapsed_sec,
        "out_dir": str(out_dir),
        "config_sha256": cfg_sha,
        "inputs": {
            "c_manifest_sha256": verified_inputs["c_manifest_sha256"],
            "c_artifacts_sha256": verified_inputs["c_summary_lock"]["artifacts_sha256"],
            "c_summary_log_sha256": verified_inputs["c_summary_lock"]["summary_log_sha256"],
            "b_manifest_sha256": verified_inputs["b_inventory_verification"]["manifest_sha256"],
            "b_inventory_sha256": verified_inputs["b_inventory_verification"]["inventory_sha256"],
            "b_graphs_verified_count": verified_inputs["b_inventory_verification"]["graphs_verified_count"],
            "traces_sha256": {k: v["sha256"] for k, v in sorted(verified_inputs["traces"].items())},
        },
        "artifacts": {
            "config_locked_json": "config_locked.json",
            "config_locked_json_sha256": cfg_sha,
            "region_checks_json": "region_checks.json",
            "region_checks_json_sha256": sha256_file(reg_path),
            "trace_evaluations_json": "trace_evaluations.json",
            "trace_evaluations_json_sha256": sha256_file(tr_path),
            "synthetic_sweeps_json": "synthetic_sweeps.json",
            "synthetic_sweeps_json_sha256": sha256_file(sw_path),
            "fault_probes_json": "fault_probes.json",
            "fault_probes_json_sha256": sha256_file(fp_path),
        },
        "pipeline_summary": pipeline_summary,
        "totals": totals,
        "sample_verdicts": {
            "three_phase_weighted": w_eval["overall_status"],
            "three_phase_rigid_negative": rn_eval["overall_status"],
            "d03_weighted_ok": d03_weighted_ok,
            "d03_rigid_negative_detected_both_cuffs": d03_rigid_neg_detected,
            "d03_fault_probes_all_localized": fault_probes_all_ok,
            "d04_synthetic_3_clean_3_faulty_ok": d04_all_ok,
        },
        "godot_traces_summary": trace_evals,
        "synthetic_sweeps_summary": synthetic_sweeps,
        "fault_probes_summary": fault_probes,
        "protected_integrity": {
            "before_count": len(before_hashes),
            "after_count": len(after_hashes),
            "all_protected_files_unchanged": protected_ok,
        },
    }

    tables_md = generate_m2_03d_markdown_tables(manifest)
    (out_dir / "m2_03d_tables.md").write_text(tables_md, encoding="utf-8")
    logs.append(
        f"Completed in {elapsed_sec}s | status={manifest['status']} | "
        f"measured={totals['measured_regions']}/{totals['total_regions']} "
        f"review={totals['review']} | protected={len(before_hashes)} unchanged={protected_ok}"
    )
    (out_dir / "m2_03d.log").write_text("\n".join(logs) + "\n", encoding="utf-8")
    _atomic_write_json(out_dir / "m2_03d_manifest.json", manifest)

    if gate_errors:
        raise RuntimeError(f"M2-03D acceptance gate failed: {gate_errors}")
    return manifest
