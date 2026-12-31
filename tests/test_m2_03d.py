"""Unit & integration test suite for M2-03D v1 (D01–D06).

Independent of `scripts/accept_m203d.py` (never imports Codex's locked checker).
"""

from __future__ import annotations

import copy
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from processing.m2_01_rig import ROOT, sha256_file
from processing.motion_checks import (
    DEFAULT_C_MANIFEST,
    DEFAULT_FIX5_MANIFEST,
    evaluate_anchor_sweep,
    evaluate_godot_trace,
    evaluate_metric,
    generate_m2_03d_markdown_tables,
    run_in_memory_fault_probes,
)
from scripts.m2_03d_checks import main as cli_main

CANONICAL_D_RUN1 = ROOT / "runs/m2-03d/v1/run_1"
CANONICAL_D_RUN2 = ROOT / "runs/m2-03d/v1/run_2"


class TestM203DRuleEngine(unittest.TestCase):
    """D02: Pure phase-aware rules, key-order invariance, non-mutation, and missing->review."""

    def test_phase_rules_boundaries_non_mutation_and_key_order_invariance(self) -> None:
        cases = [
            ("character", "stance_load", "sole_slip", 1.5, "pass"),
            ("character", "stance_load", "sole_slip", 1.51, "fail"),
            ("character", "heel_lift", "sole_slip", 6.5, "not_applicable"),
            ("character", "heel_lift", "toe_slip", 1.5, "pass"),
            ("character", "heel_lift", "toe_slip", 1.51, "fail"),
            ("character", "heel_lift", "heel_rise", 3.0, "pass"),
            ("character", "heel_lift", "heel_rise", 2.99, "fail"),
            ("character", "stance_load", "cuff_error", 2.0, "pass"),
            ("character", "stance_load", "cuff_error", 2.01, "fail"),
            ("character", "stance_load", "cuff_flex", 4.0, "pass"),
            ("character", "stance_load", "cuff_flex", 3.99, "fail"),
            ("creature", "sweep", "anchor_error", 2.0, "pass"),
            ("creature", "sweep", "anchor_error", 2.01, "fail"),
            ("object", "sweep", "pivot_error", 1.5, "pass"),
            ("object", "sweep", "pivot_error", 1.51, "fail"),
            ("environment", "sweep", "base_drift", 0.05, "pass"),
            ("environment", "sweep", "base_drift", 0.051, "fail"),
            ("character", "stance_load", "cuff_error", None, "review"),
            ("object", "sweep", "pivot_error", None, "review"),
            ("character", "all_steps", "flipped", 0, "pass"),
            ("character", "all_steps", "flipped", 1, "fail"),
        ]
        for pl, ph, mt, val, exp in cases:
            inp = {"pipeline": pl, "phase": ph, "metric": mt, "value_px": val}
            snap = copy.deepcopy(inp)
            res = evaluate_metric(inp)
            self.assertEqual(inp, snap, "evaluate_metric must never mutate input")
            self.assertEqual(res["status"], exp)
            self.assertTrue(isinstance(res["reason"], str) and res["reason"].strip())
            res_rev = evaluate_metric(dict(reversed(list(snap.items()))))
            self.assertEqual(res, res_rev)


class TestM203DTraceAndSweepEvaluators(unittest.TestCase):
    """D03 & D04: Coordinate recomputation, rigid negative detection, fault localization & sweeps."""

    @classmethod
    def setUpClass(cls) -> None:
        g4_dir = DEFAULT_FIX5_MANIFEST.parent / "godot_g4"
        cls.weighted_steps = json.loads((g4_dir / "three_phase_weighted/three_phase_trace.json").read_text(encoding="utf-8"))
        cls.rigid_steps = json.loads((g4_dir / "three_phase_rigid_negative/three_phase_trace.json").read_text(encoding="utf-8"))

    def test_recomputes_from_coordinates_ignoring_poisoned_precomputed_fields(self) -> None:
        poisoned = copy.deepcopy(self.weighted_steps)
        for row in poisoned:
            for side in ("left", "right"):
                row[side]["sole_max_slip_px"] = 999.0
                row[side]["heel_slip_px"] = 999.0
                row[side]["sole_mid_slip_px"] = 999.0
                row[side]["toe_slip_px"] = 999.0
                row[side]["cuff_tracking_err_px"] = 999.0
                row[side]["heel_lift_up_px"] = -50.0

        res = evaluate_godot_trace(poisoned, expected_step_count=25)
        self.assertEqual(res["overall_status"], "pass")
        self.assertEqual(res["mesh_health"]["status"], "pass")
        self.assertEqual(res["sides"]["left"]["summary_5_px"], [0.0, 0.0, 11.272, 0.0, 5.282])
        self.assertEqual(res["sides"]["right"]["summary_5_px"], [0.001, 0.0, 10.888, 0.0, 6.602])
        for side in ("left", "right"):
            hl_sole = next(m for m in res["sides"][side]["sole_metrics"] if m["phase"] == "heel_lift" and m["metric"] == "sole_slip")
            self.assertEqual(hl_sole["status"], "not_applicable")

    def test_rigid_negative_detects_both_cuffs_tracking_and_flex_without_false_sole_fail(self) -> None:
        res = evaluate_godot_trace(self.rigid_steps, expected_step_count=25)
        self.assertEqual(res["overall_status"], "fail")
        self.assertEqual(res["mesh_health"]["status"], "pass")
        self.assertEqual(res["sides"]["left"]["summary_5_px"], [0.0, 7.517, 0.0, 0.0, 5.282])
        self.assertEqual(res["sides"]["right"]["summary_5_px"], [0.001, 6.674, 0.0, 0.0, 6.602])
        for side in ("left", "right"):
            self.assertEqual(res["sides"][side]["cuff_status"], "fail")
            self.assertEqual(res["sides"][side]["sole_status"], "pass")
            c_err = next(m for m in res["sides"][side]["cuff_metrics"] if m["metric"] == "cuff_error")
            c_flx = next(m for m in res["sides"][side]["cuff_metrics"] if m["metric"] == "cuff_flex")
            self.assertEqual(c_err["status"], "fail")
            self.assertEqual(c_flx["status"], "fail")

    def test_in_memory_fault_probes_localize_all_9_defects_at_exact_step(self) -> None:
        probes = run_in_memory_fault_probes(self.weighted_steps)
        self.assertEqual(len(probes), 9)
        for p in probes:
            self.assertTrue(p["detected"], f"Probe not detected: {p}")
            self.assertTrue(p["exact_step_match"], f"Probe step mismatch: {p}")

    def test_trace_rejects_missing_or_duplicate_steps(self) -> None:
        missing = copy.deepcopy(self.weighted_steps[:-1])
        with self.assertRaises(ValueError):
            evaluate_godot_trace(missing, expected_step_count=25)

        dup = copy.deepcopy(self.weighted_steps)
        dup[5]["step"] = 4
        with self.assertRaises(ValueError):
            evaluate_godot_trace(dup, expected_step_count=25)

    def test_synthetic_anchor_sweep_clean_and_faulty(self) -> None:
        clean = evaluate_anchor_sweep(
            pipeline="object",
            metric="pivot_error",
            target_xy=[52.0, 108.0],
            sweep_steps=[{"step": i, "actual_xy": [52.0, 108.0]} for i in range(5)],
            anchor_source="test:hinge",
        )
        self.assertEqual(clean["status"], "pass")
        self.assertEqual(clean["value_px"], 0.0)

        faulty = evaluate_anchor_sweep(
            pipeline="object",
            metric="pivot_error",
            target_xy=[52.0, 108.0],
            sweep_steps=[{"step": i, "actual_xy": [52.0 + (2.0 if i == 2 else 0.0), 108.0]} for i in range(5)],
            anchor_source="test:hinge",
        )
        self.assertEqual(faulty["status"], "fail")
        self.assertEqual(faulty["worst_step"], 2)
        self.assertAlmostEqual(faulty["value_px"], 2.0, places=6)


class TestM203DCanonicalRunsAndTables(unittest.TestCase):
    """D01, D05, D06 verification on the two canonical isolated M2-03D runs."""

    @classmethod
    def setUpClass(cls) -> None:
        if not CANONICAL_D_RUN1.is_dir() or not CANONICAL_D_RUN2.is_dir():
            raise unittest.SkipTest("Canonical M2-03D v1 run_1/run_2 not found.")
        cls.m1 = json.loads((CANONICAL_D_RUN1 / "m2_03d_manifest.json").read_text(encoding="utf-8"))
        cls.m2 = json.loads((CANONICAL_D_RUN2 / "m2_03d_manifest.json").read_text(encoding="utf-8"))
        cls.reg1 = json.loads((CANONICAL_D_RUN1 / "region_checks.json").read_text(encoding="utf-8"))

    def test_determinism_between_run1_and_run2_and_tables_sync(self) -> None:
        for fname in (
            "config_locked.json",
            "region_checks.json",
            "trace_evaluations.json",
            "synthetic_sweeps.json",
            "fault_probes.json",
            "m2_03d_tables.md",
        ):
            self.assertEqual(
                sha256_file(CANONICAL_D_RUN1 / fname),
                sha256_file(CANONICAL_D_RUN2 / fname),
                f"Mismatch between run_1 and run_2 in {fname}",
            )

        n1 = copy.deepcopy(self.m1)
        n2 = copy.deepcopy(self.m2)
        for k in ("created_at_utc", "elapsed_sec", "out_dir"):
            n1.pop(k, None)
            n2.pop(k, None)
        self.assertEqual(n1, n2)

        tables_disk = (CANONICAL_D_RUN1 / "m2_03d_tables.md").read_text(encoding="utf-8")
        self.assertEqual(tables_disk, generate_m2_03d_markdown_tables(self.m1))

    def test_d01_83_unique_regions_honest_missing_review_and_protected_integrity(self) -> None:
        m = self.m1
        self.assertEqual(m["status"], "completed_verified")
        self.assertEqual(m["gate_errors"], [])
        self.assertTrue(m["protected_integrity"]["all_protected_files_unchanged"])
        self.assertEqual(m["totals"]["graphs"], 9)
        self.assertEqual(m["totals"]["total_regions"], 83)
        self.assertEqual(m["totals"]["measured_regions"], 7)
        self.assertEqual(m["totals"]["pass"], 7)
        self.assertEqual(m["totals"]["fail"], 0)
        self.assertEqual(m["totals"]["review"], 76)

        rows = self.reg1["regions"]
        self.assertEqual(len(rows), 83)
        keys = [(r["asset_id"], r["part_id"], r["region_id"]) for r in rows]
        self.assertEqual(len(set(keys)), 83)

        # Unmeasured regions must NEVER be promoted to pass
        for r in rows:
            self.assertTrue(r["protected_manual_values"]["preserved_unmodified"])
            self.assertIn("blinded_proposal", r)
            if not r["measured"]:
                self.assertEqual(r["status"], "review")
                self.assertEqual(r["evidence_kind"], "missing_measurement")


class TestM203DLockedInputsAndNegativeFailClosed(unittest.TestCase):
    """D01 & D05: Intact copy acceptance and fail-closed rejection on hash/step/key/overwrite faults."""

    def test_intact_copy_passes_and_all_tampered_inputs_fail_closed(self) -> None:
        src_c = DEFAULT_C_MANIFEST.parent
        src_b = DEFAULT_FIX5_MANIFEST.parent
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)

            def _clone_pair(name: str):
                c_dir = base / name / "c_run"
                b_dir = base / name / "b_run"
                c_dir.mkdir(parents=True, exist_ok=True)
                for fn in ("m2_03c_manifest.json", "profiles.json", "profiles_blinded.json", "config_locked.json"):
                    shutil.copyfile(src_c / fn, c_dir / fn)
                shutil.copytree(src_b / "part_graphs", b_dir / "part_graphs")
                shutil.copytree(src_b / "godot_g4", b_dir / "godot_g4")
                shutil.copyfile(src_b / "m2_03b_manifest.json", b_dir / "m2_03b_manifest.json")
                return c_dir, b_dir

            # 1. Intact copy at new paths -> PASS and byte-identical region_checks.json
            c_clean, b_clean = _clone_pair("clean")
            out_clean = base / "clean/out"
            rc_clean = cli_main([
                "--c-manifest", str(c_clean / "m2_03c_manifest.json"),
                "--b-manifest", str(b_clean / "m2_03b_manifest.json"),
                "--out-dir", str(out_clean),
            ])
            self.assertEqual(rc_clean, 0)
            m_clean = json.loads((out_clean / "m2_03d_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(m_clean["status"], "completed_verified")
            if CANONICAL_D_RUN1.is_dir():
                self.assertEqual(
                    sha256_file(out_clean / "region_checks.json"),
                    sha256_file(CANONICAL_D_RUN1 / "region_checks.json"),
                )

            # 2. Overwrite refusal on non-empty out_dir -> REJECT
            rc_ow = cli_main([
                "--c-manifest", str(c_clean / "m2_03c_manifest.json"),
                "--b-manifest", str(b_clean / "m2_03b_manifest.json"),
                "--out-dir", str(out_clean),
            ])
            self.assertNotEqual(rc_ow, 0)

            # 3. Tampered profiles.json (duplicate region key) -> REJECT
            c_dup, b_dup = _clone_pair("bad_profiles_dup")
            p_path = c_dup / "profiles.json"
            p_doc = json.loads(p_path.read_text(encoding="utf-8"))
            p_doc["profiles"].append(copy.deepcopy(p_doc["profiles"][0]))
            p_path.write_text(json.dumps(p_doc), encoding="utf-8")
            rc_dup = cli_main([
                "--c-manifest", str(c_dup / "m2_03c_manifest.json"),
                "--b-manifest", str(b_dup / "m2_03b_manifest.json"),
                "--out-dir", str(base / "bad_profiles_dup/out"),
            ])
            self.assertNotEqual(rc_dup, 0)
            self.assertFalse((base / "bad_profiles_dup/out/m2_03d_manifest.json").exists())

            # 4. Tampered m2_03c_manifest.json -> REJECT
            c_mf, b_mf = _clone_pair("bad_c_manifest")
            (c_mf / "m2_03c_manifest.json").write_bytes((c_mf / "m2_03c_manifest.json").read_bytes() + b"\n")
            rc_cmf = cli_main([
                "--c-manifest", str(c_mf / "m2_03c_manifest.json"),
                "--b-manifest", str(b_mf / "m2_03b_manifest.json"),
                "--out-dir", str(base / "bad_c_manifest/out"),
            ])
            self.assertNotEqual(rc_cmf, 0)
            self.assertFalse((base / "bad_c_manifest/out/m2_03d_manifest.json").exists())

            # 5. Tampered trace (missing last step) -> REJECT
            c_tr, b_tr = _clone_pair("bad_trace_missing_step")
            t_path = b_tr / "godot_g4/three_phase_weighted/three_phase_trace.json"
            t_doc = json.loads(t_path.read_text(encoding="utf-8"))
            t_path.write_text(json.dumps(t_doc[:-1]), encoding="utf-8")
            rc_tr = cli_main([
                "--c-manifest", str(c_tr / "m2_03c_manifest.json"),
                "--b-manifest", str(b_tr / "m2_03b_manifest.json"),
                "--out-dir", str(base / "bad_trace_missing_step/out"),
            ])
            self.assertNotEqual(rc_tr, 0)
            self.assertFalse((base / "bad_trace_missing_step/out/m2_03d_manifest.json").exists())

            # 6. Tampered graph JSON -> REJECT
            c_gr, b_gr = _clone_pair("bad_graph")
            g_path = b_gr / "part_graphs/front_fix1/part_graph.json"
            g_path.write_bytes(g_path.read_bytes() + b" ")
            rc_gr = cli_main([
                "--c-manifest", str(c_gr / "m2_03c_manifest.json"),
                "--b-manifest", str(b_gr / "m2_03b_manifest.json"),
                "--out-dir", str(base / "bad_graph/out"),
            ])
            self.assertNotEqual(rc_gr, 0)
            self.assertFalse((base / "bad_graph/out/m2_03d_manifest.json").exists())

            # 7. Tampered internal mask PNG while JSON hashes stay intact -> REJECT
            c_png, b_png = _clone_pair("bad_mask_png")
            mask_files = sorted((b_png / "part_graphs/front_fix1/masks").glob("*.png"))
            self.assertTrue(mask_files)
            mask_files[0].write_bytes(mask_files[0].read_bytes() + b"\x00")
            rc_png = cli_main([
                "--c-manifest", str(c_png / "m2_03c_manifest.json"),
                "--b-manifest", str(b_png / "m2_03b_manifest.json"),
                "--out-dir", str(base / "bad_mask_png/out"),
            ])
            self.assertNotEqual(rc_png, 0)
            self.assertFalse((base / "bad_mask_png/out/m2_03d_manifest.json").exists())


if __name__ == "__main__":
    unittest.main()
