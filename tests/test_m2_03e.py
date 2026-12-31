"""Unit & integration test suite for M2-03E v1 (E01–E06).

Independent of `scripts/accept_m203e.py` (never imports Codex's locked checker).
All tests run cleanly offline without modifying any source or prior run files.
"""

from __future__ import annotations

import copy
import json
import math
import shutil
import tempfile
import unittest
from pathlib import Path

from processing.m2_01_rig import ROOT, sha256_file
from processing.motion_checks_e import (
    DEFAULT_D_MANIFEST,
    DEFAULT_FIX5_MANIFEST,
    TARGET_12_MESH_IDS,
    build_evidence_and_probes,
    compute_expected_pose_vertices,
    generate_m2_03e_markdown_tables,
    validate_godot_raw_trace,
)
from scripts.m2_03e_checks import main as cli_main

CANONICAL_E_RUN1 = ROOT / "runs/m2-03e/v1/run_1"
CANONICAL_E_RUN2 = ROOT / "runs/m2-03e/v1/run_2"


class TestM203EIndependentFKAndTraceValidation(unittest.TestCase):
    """E02 & E03: Independent Python FK/skinning and strict raw trace completeness validation."""

    @classmethod
    def setUpClass(cls) -> None:
        bdir = DEFAULT_FIX5_MANIFEST.parent / "bundle"
        cls.rig_spec = json.loads((bdir / "rig_spec.json").read_text(encoding="utf-8"))
        cls.meshes_doc = json.loads((bdir / "meshes.json").read_text(encoding="utf-8"))
        cls.poses_doc = json.loads((bdir / "codex_sweep_poses.json").read_text(encoding="utf-8"))
        if CANONICAL_E_RUN1.is_dir():
            cls.raw_trace = json.loads((CANONICAL_E_RUN1 / "godot_raw_trace.json").read_text(encoding="utf-8"))
        else:
            cls.raw_trace = None

    def test_python_fk_matches_rest_at_step_0_and_excites_arms_over_2px(self) -> None:
        exp = compute_expected_pose_vertices(self.rig_spec, self.meshes_doc, self.poses_doc)
        self.assertEqual(len(exp), 12 * 25)

        # At step 0 (rest_0), every expected vertex equals its rest canonical uv_px
        for mid in TARGET_12_MESH_IDS:
            uv = self.meshes_doc["meshes"][mid]["uv_px"]
            pts0 = exp[(mid, 0)]
            self.assertEqual(len(pts0), len(uv))
            for (ex, ey), (ux, uy) in zip(pts0, uv):
                self.assertLess(math.dist((ex, ey), (ux, uy)), 1e-6)

        # At step 12, all 6 arm meshes move substantially (> 2 px); 6 leg/hem meshes stay at rest (0 px)
        arm_meshes = {f"{s}_{p}" for s in ("left", "right") for p in ("upper_arm", "forearm", "hand")}
        for mid in TARGET_12_MESH_IDS:
            max_disp = max(
                math.dist(p0, p12) for p0, p12 in zip(exp[(mid, 0)], exp[(mid, 12)])
            )
            if mid in arm_meshes:
                self.assertGreater(max_disp, 2.0, f"Arm mesh {mid} should move > 2 px at step 12")
            else:
                self.assertLess(max_disp, 1e-6, f"Unexcited mesh {mid} should remain at rest")

    def test_raw_trace_validator_rejects_missing_vertex_frame_duplicate_and_nan(self) -> None:
        if self.raw_trace is None:
            self.skipTest("Canonical run_1 godot_raw_trace.json not found.")
        val = validate_godot_raw_trace(self.raw_trace, self.meshes_doc, self.poses_doc)
        self.assertTrue(val["valid"])
        self.assertEqual(val["frames_checked"], 25)
        self.assertEqual(val["meshes_per_frame"], 12)

        # 1. Missing vertex
        t_miss_v = copy.deepcopy(self.raw_trace)
        t_miss_v["frames"][0]["meshes"]["left_upper_arm"]["vertices"].pop()
        with self.assertRaises(ValueError):
            validate_godot_raw_trace(t_miss_v, self.meshes_doc, self.poses_doc)

        # 2. Missing frame
        t_miss_f = copy.deepcopy(self.raw_trace)
        t_miss_f["frames"].pop()
        with self.assertRaises(ValueError):
            validate_godot_raw_trace(t_miss_f, self.meshes_doc, self.poses_doc)

        # 3. Duplicate vertex index
        t_dup_v = copy.deepcopy(self.raw_trace)
        t_dup_v["frames"][2]["meshes"]["left_hand"]["vertices"][1]["index"] = 0
        with self.assertRaises(ValueError):
            validate_godot_raw_trace(t_dup_v, self.meshes_doc, self.poses_doc)

        # 4. Non-finite coordinate (NaN)
        t_nan = copy.deepcopy(self.raw_trace)
        t_nan["frames"][5]["meshes"]["right_hand"]["vertices"][0]["actual_xy"][0] = float("nan")
        with self.assertRaises(ValueError):
            validate_godot_raw_trace(t_nan, self.meshes_doc, self.poses_doc)

        # 5. Extra patch mesh injected
        t_patch = copy.deepcopy(self.raw_trace)
        t_patch["frames"][0]["meshes"]["residual"] = copy.deepcopy(t_patch["frames"][0]["meshes"]["left_hand"])
        with self.assertRaises(ValueError):
            validate_godot_raw_trace(t_patch, self.meshes_doc, self.poses_doc)

    def test_evidence_builder_detects_all_12_offsets_and_6_frozen_arms_routes_6_unexcited_to_review(self) -> None:
        if self.raw_trace is None:
            self.skipTest("Canonical run_1 godot_raw_trace.json not found.")
        exp = compute_expected_pose_vertices(self.rig_spec, self.meshes_doc, self.poses_doc)
        pack = build_evidence_and_probes(self.raw_trace, exp, self.poses_doc)
        pt = pack["probe_totals"]
        self.assertEqual(pt["clean_rows"], 300)
        self.assertEqual(pt["offset_rows"], 12)
        self.assertEqual(pt["offset_detected"], 12)
        self.assertTrue(pt["offset_all_detected"])
        self.assertEqual(pt["frozen_eligible"], 6)
        self.assertEqual(pt["frozen_eligible_detected"], 6)
        self.assertTrue(pt["frozen_all_eligible_detected"])
        self.assertEqual(pt["low_excitation_review"], 6)

        # Verify low-excitation regions are NEVER inferred as dynamic pass from rest
        for p in pack["frozen_probes"]:
            if not p["eligible"]:
                self.assertEqual(p["dynamic_tracking_verdict"], "review")
            else:
                self.assertEqual(p["frozen_status"], "fail")
                self.assertTrue(p["detected"])


class TestM203ECanonicalRunsAndDeterminism(unittest.TestCase):
    """E05 & E06: Repeatability <= 0.001 px across run_1/run_2, 83 regions, and protected integrity."""

    @classmethod
    def setUpClass(cls) -> None:
        if not CANONICAL_E_RUN1.is_dir() or not CANONICAL_E_RUN2.is_dir():
            raise unittest.SkipTest("Canonical M2-03E v1 run_1/run_2 not found.")
        cls.m1 = json.loads((CANONICAL_E_RUN1 / "m2_03e_manifest.json").read_text(encoding="utf-8"))
        cls.m2 = json.loads((CANONICAL_E_RUN2 / "m2_03e_manifest.json").read_text(encoding="utf-8"))
        cls.ev1 = json.loads((CANONICAL_E_RUN1 / "evidence.json").read_text(encoding="utf-8"))
        cls.ev2 = json.loads((CANONICAL_E_RUN2 / "evidence.json").read_text(encoding="utf-8"))
        cls.reg1 = json.loads((CANONICAL_E_RUN1 / "region_checks_e.json").read_text(encoding="utf-8"))

    def test_repeatability_and_tables_sync(self) -> None:
        for fname in (
            "config_locked.json",
            "godot_raw_trace.json",
            "evidence.json",
            "frozen_probes.json",
            "region_checks_e.json",
            "m2_03e_tables.md",
        ):
            self.assertEqual(
                sha256_file(CANONICAL_E_RUN1 / fname),
                sha256_file(CANONICAL_E_RUN2 / fname),
                f"run_1 vs run_2 mismatch in {fname}",
            )

        # Also check numeric diff <= 0.001 px and identical verdicts row-by-row
        self.assertEqual(len(self.ev1), 312)
        self.assertEqual(len(self.ev2), 312)
        for r1, r2 in zip(self.ev1, self.ev2):
            self.assertEqual(r1["status"], r2["status"])
            self.assertLessEqual(abs(r1["max_error_px"] - r2["max_error_px"]), 0.001)

        tables_disk = (CANONICAL_E_RUN1 / "m2_03e_tables.md").read_text(encoding="utf-8")
        self.assertEqual(tables_disk, generate_m2_03e_markdown_tables(self.m1))

    def test_e06_83_regions_19_measured_preserved_d_and_protected_integrity(self) -> None:
        m = self.m1
        self.assertEqual(m["status"], "completed_verified")
        self.assertEqual(m["gate_errors"], [])
        self.assertTrue(m["protected_integrity"]["all_protected_files_unchanged"])
        self.assertEqual(m["totals"]["total_regions"], 83)
        self.assertEqual(m["totals"]["measured_regions"], 19)
        self.assertEqual(m["totals"]["pass"], 13)
        self.assertEqual(m["totals"]["fail"], 0)
        self.assertEqual(m["totals"]["review"], 70)
        self.assertEqual(m["totals"]["review_low_excitation"], 6)
        self.assertEqual(m["totals"]["review_unmeasured"], 64)

        rows = self.reg1["regions"]
        self.assertEqual(len(rows), 83)
        keys = [(r["asset_id"], r["part_id"], r["region_id"]) for r in rows]
        self.assertEqual(len(set(keys)), 83)

        # Verify all 7 D-inherited regions remain intact and measured
        d_inherited = [r for r in rows if r["source_stage"] == "M2-03D"]
        e_measured = [r for r in rows if r["source_stage"] == "M2-03E"]
        unmeasured = [r for r in rows if r["source_stage"] == "unmeasured"]
        self.assertEqual(len(d_inherited), 7)
        self.assertEqual(len(e_measured), 12)
        self.assertEqual(len(unmeasured), 64)
        for r in unmeasured:
            self.assertEqual(r["status"], "review")


class TestM203ENegativeFailClosed(unittest.TestCase):
    """E01 & E05: Fail-closed rejection on overwrite, tampered D manifest, tampered D artifact, and tampered bundle."""

    def test_refuses_overwrite_non_empty_outdir(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "non_empty"
            out.mkdir()
            (out / "marker.txt").write_text("keep", encoding="utf-8")
            rc = cli_main(["--out-dir", str(out)])
            self.assertNotEqual(rc, 0)
            self.assertEqual((out / "marker.txt").read_text(encoding="utf-8"), "keep")

    def test_rejects_tampered_d_manifest_d_artifact_and_bundle_before_godot(self) -> None:
        src_d = DEFAULT_D_MANIFEST.parent
        src_b = DEFAULT_FIX5_MANIFEST.parent
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)

            def _clone_d_and_b(name: str):
                d_dir = base / name / "d_run"
                b_dir = base / name / "b_run"
                d_dir.mkdir(parents=True, exist_ok=True)
                for fn in (
                    "m2_03d_manifest.json",
                    "config_locked.json",
                    "region_checks.json",
                    "trace_evaluations.json",
                    "synthetic_sweeps.json",
                    "fault_probes.json",
                ):
                    shutil.copyfile(src_d / fn, d_dir / fn)
                shutil.copytree(src_b / "part_graphs", b_dir / "part_graphs")
                shutil.copytree(src_b / "bundle", b_dir / "bundle")
                shutil.copyfile(src_b / "m2_03b_manifest.json", b_dir / "m2_03b_manifest.json")
                shutil.copyfile(src_b / "bundle_input_lock.json", b_dir / "bundle_input_lock.json")
                return d_dir, b_dir

            # 1. Tampered D manifest SHA-256 -> REJECT before Godot
            d1, b1 = _clone_d_and_b("bad_d_manifest")
            (d1 / "m2_03d_manifest.json").write_bytes((d1 / "m2_03d_manifest.json").read_bytes() + b"\n")
            rc1 = cli_main([
                "--d-manifest", str(d1 / "m2_03d_manifest.json"),
                "--b-manifest", str(b1 / "m2_03b_manifest.json"),
                "--out-dir", str(base / "bad_d_manifest/out"),
            ])
            self.assertNotEqual(rc1, 0)
            self.assertFalse((base / "bad_d_manifest/out/m2_03e_manifest.json").exists())

            # 2. Tampered D region_checks.json -> REJECT before Godot
            d2, b2 = _clone_d_and_b("bad_d_regions")
            (d2 / "region_checks.json").write_bytes((d2 / "region_checks.json").read_bytes() + b" ")
            rc2 = cli_main([
                "--d-manifest", str(d2 / "m2_03d_manifest.json"),
                "--b-manifest", str(b2 / "m2_03b_manifest.json"),
                "--out-dir", str(base / "bad_d_regions/out"),
            ])
            self.assertNotEqual(rc2, 0)
            self.assertFalse((base / "bad_d_regions/out/m2_03e_manifest.json").exists())

            # 3. Tampered bundle/meshes.json -> REJECT by bundle_input_lock before Godot
            d3, b3 = _clone_d_and_b("bad_bundle_meshes")
            (b3 / "bundle/meshes.json").write_text("{}", encoding="utf-8")
            rc3 = cli_main([
                "--d-manifest", str(d3 / "m2_03d_manifest.json"),
                "--b-manifest", str(b3 / "m2_03b_manifest.json"),
                "--out-dir", str(base / "bad_bundle_meshes/out"),
            ])
            self.assertNotEqual(rc3, 0)
            self.assertFalse((base / "bad_bundle_meshes/out/m2_03e_manifest.json").exists())

            # 4. Tampered bundle/codex_sweep_poses.json -> REJECT by bundle_input_lock before Godot
            d4, b4 = _clone_d_and_b("bad_bundle_poses")
            (b4 / "bundle/codex_sweep_poses.json").write_bytes((b4 / "bundle/codex_sweep_poses.json").read_bytes() + b" ")
            rc4 = cli_main([
                "--d-manifest", str(d4 / "m2_03d_manifest.json"),
                "--b-manifest", str(b4 / "m2_03b_manifest.json"),
                "--out-dir", str(base / "bad_bundle_poses/out"),
            ])
            self.assertNotEqual(rc4, 0)
            self.assertFalse((base / "bad_bundle_poses/out/m2_03e_manifest.json").exists())


if __name__ == "__main__":
    unittest.main()
