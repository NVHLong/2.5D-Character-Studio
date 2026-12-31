"""Unit & integration test suite for M2-03F v1 (F01–F06).

Independent of `scripts/accept_m203f.py` (never imports Codex's locked checker).
Runs completely offline inside the sandbox without altering any source or prior run files.
"""

from __future__ import annotations

import copy
import json
import math
import shutil
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from processing.m2_01_rig import ROOT, sha256_file
from processing.motion_checks_e import DEFAULT_D_MANIFEST, TARGET_12_MESH_IDS, compute_expected_pose_vertices
from processing.motion_repair_f import (
    DEFAULT_E_MANIFEST,
    DEFAULT_FIX5_MANIFEST,
    F02_TARGET_6_PARTS,
    F03_FAULT_4_PARTS,
    _expected_f48_mesh_vertex_counts,
    _json_sha256,
    apply_local_patch,
    build_f02_48_poses,
    generate_m2_03f_markdown_tables,
    inject_f03_controlled_fault,
    propose_blinded_local_repair,
    revert_local_patch,
    validate_f48_godot_trace,
    validate_mesh_weights_invariants,
)
from scripts.m2_03f_repair import main as cli_main

CANONICAL_F_V1_RUN1 = ROOT / "runs/m2-03f/v1/run_1"
CANONICAL_F_RUN1 = ROOT / "runs/m2-03f/fix1/run_1"
CANONICAL_F_RUN2 = ROOT / "runs/m2-03f/fix1/run_2"


class TestM203FPoseAndPatchEngine(unittest.TestCase):
    """F02, F03, F04: 48-frame schedule, fault injection, blinded even-step solver & rollback."""

    @classmethod
    def setUpClass(cls) -> None:
        bdir = DEFAULT_FIX5_MANIFEST.parent / "bundle"
        cls.rig_clean = json.loads((bdir / "rig_spec.json").read_text(encoding="utf-8"))
        cls.meshes_clean = json.loads((bdir / "meshes.json").read_text(encoding="utf-8"))
        cls.pg_front = json.loads(
            (DEFAULT_FIX5_MANIFEST.parent / "part_graphs/front_fix1/part_graph.json").read_text(encoding="utf-8")
        )
        cls.poses_48 = build_f02_48_poses()

    def test_48_frame_pose_schedule_formula_and_peaks(self) -> None:
        poses = self.poses_48["poses"]
        self.assertEqual(len(poses), 48)
        for seg_start in (0, 12, 24, 36):
            self.assertEqual(poses[seg_start]["bone_rot_deg"], {})
            self.assertAlmostEqual(poses[seg_start]["amplitude"], 0.0, places=9)
        self.assertAlmostEqual(poses[6]["bone_rot_deg"]["left_thigh"], -15.0, places=9)
        self.assertAlmostEqual(poses[6]["bone_rot_deg"]["left_shin"], 25.0, places=9)
        self.assertAlmostEqual(poses[6]["bone_rot_deg"]["left_boot"], -10.0, places=9)
        self.assertAlmostEqual(poses[18]["bone_rot_deg"]["right_thigh"], 15.0, places=9)
        self.assertAlmostEqual(poses[18]["bone_rot_deg"]["right_shin"], -25.0, places=9)
        self.assertAlmostEqual(poses[18]["bone_rot_deg"]["right_boot"], 10.0, places=9)
        self.assertAlmostEqual(poses[30]["bone_rot_deg"]["hem_front"], 14.0, places=9)
        self.assertAlmostEqual(poses[42]["bone_rot_deg"]["rear_hem"], -14.0, places=9)

    def test_blinded_solver_enforces_even_steps_and_repairs_all_4_faults_reversibly(self) -> None:
        # Reject odd steps explicitly
        with self.assertRaises(ValueError):
            propose_blinded_local_repair(
                self.rig_clean, self.meshes_clean, self.pg_front, self.poses_48, {1: {"meshes": {}}}
            )

        even_steps = list(range(0, 48, 2))
        all_parts = sorted(
            k for k, m in self.meshes_clean["meshes"].items() if not m.get("is_patch") and k != "residual"
        )

        def _make_even_obs(rig_d, meshes_d):
            exp = compute_expected_pose_vertices(rig_d, meshes_d, self.poses_48, target_mesh_ids=all_parts)
            return {
                st: {"meshes": {p: [[x, y] for x, y in exp[(p, st)]] for p in all_parts}}
                for st in even_steps
            }

        # Clean rig produces 0 edits
        clean_patch = propose_blinded_local_repair(
            self.rig_clean, self.meshes_clean, self.pg_front, self.poses_48, _make_even_obs(self.rig_clean, self.meshes_clean)
        )
        self.assertFalse(clean_patch["has_changes"])

        # Each of the 4 controlled faults is locally detected & reversibly repaired without clean rig
        for part in F03_FAULT_4_PARTS:
            f_rig, f_meshes, _ = inject_f03_controlled_fault(self.rig_clean, self.meshes_clean, part)
            self.assertTrue(validate_mesh_weights_invariants(f_meshes)["valid"])
            patch = propose_blinded_local_repair(
                f_rig, f_meshes, self.pg_front, self.poses_48, _make_even_obs(f_rig, f_meshes)
            )
            self.assertTrue(patch["has_changes"], f"Blinded solver missed fault on {part}")
            rep_rig, rep_meshes = apply_local_patch(f_rig, f_meshes, patch)
            self.assertTrue(validate_mesh_weights_invariants(rep_meshes)["valid"])
            rev_rig, rev_meshes = revert_local_patch(rep_rig, rep_meshes, patch)
            self.assertEqual(_json_sha256(rev_rig), _json_sha256(f_rig))
            self.assertEqual(_json_sha256(rev_meshes), _json_sha256(f_meshes))


class TestM203FCanonicalRunsAndGifs(unittest.TestCase):
    """F02, F04, F05, F06 verification on canonical run_1 and run_2."""

    @classmethod
    def setUpClass(cls) -> None:
        if not CANONICAL_F_RUN1.is_dir() or not CANONICAL_F_RUN2.is_dir():
            raise unittest.SkipTest("Canonical M2-03F v1 run_1/run_2 not found.")
        cls.m1 = json.loads((CANONICAL_F_RUN1 / "m2_03f_manifest.json").read_text(encoding="utf-8"))
        cls.m2 = json.loads((CANONICAL_F_RUN2 / "m2_03f_manifest.json").read_text(encoding="utf-8"))

    def test_determinism_gifs_closeups_and_tables_sync(self) -> None:
        for fname in (
            "config_locked.json",
            "poses_48.json",
            "comparison.json",
            "patches.json",
            "rejected_candidate_proof.json",
            "trace_verification.json",
            "m2_03f_tables.md",
            "before.gif",
            "after.gif",
            "comparison.gif",
            "compare_frame_06.png",
            "compare_frame_18.png",
            "compare_frame_30.png",
            "compare_frame_42.png",
        ):
            self.assertEqual(
                sha256_file(CANONICAL_F_RUN1 / fname),
                sha256_file(CANONICAL_F_RUN2 / fname),
                f"run_1 vs run_2 mismatch in {fname}",
            )

        # Verify trace_verification.json covers all 10 Godot 48-frame runs with 48 ordered steps each
        tv = json.loads((CANONICAL_F_RUN1 / "trace_verification.json").read_text(encoding="utf-8"))
        self.assertTrue(tv["all_traces_valid"])
        self.assertEqual(tv["traces_verified_count"], 10)
        for tr in tv["traces"]:
            self.assertTrue(tr["all_steps_unique_ordered_and_pose_matched"])
            self.assertEqual(tr["steps_verified_count"], 48)
            self.assertEqual([s["step"] for s in tr["steps"]], list(range(48)))
            self.assertEqual(len(tr["trace_sha256"]), 64)

        # Compare clean data & visuals byte-for-byte with v1.0.0
        if CANONICAL_F_V1_RUN1.is_dir():
            for fname in (
                "comparison.json",
                "before.gif",
                "after.gif",
                "comparison.gif",
                "compare_frame_06.png",
                "compare_frame_18.png",
                "compare_frame_30.png",
                "compare_frame_42.png",
            ):
                self.assertEqual(
                    sha256_file(CANONICAL_F_V1_RUN1 / fname),
                    sha256_file(CANONICAL_F_RUN1 / fname),
                    f"fix1 drifted from v1.0.0 on {fname}",
                )

        # Verify all 3 GIFs meet exact 48f / 100ms / loop=0 contract
        for gname in ("before.gif", "after.gif", "comparison.gif"):
            with Image.open(CANONICAL_F_RUN1 / gname) as im:
                self.assertEqual(im.format, "GIF")
                self.assertEqual(im.n_frames, 48)
                self.assertEqual(im.info.get("loop"), 0)
                for idx in range(48):
                    im.seek(idx)
                    im.load()
                    self.assertEqual(im.info.get("duration"), 100)

        for fidx in (6, 18, 30, 42):
            with Image.open(CANONICAL_F_RUN1 / f"compare_frame_{fidx:02d}.png") as pim:
                self.assertEqual(pim.format, "PNG")
                self.assertGreater(pim.width, 400)
                self.assertGreater(pim.height, 400)

        tables_disk = (CANONICAL_F_RUN1 / "m2_03f_tables.md").read_text(encoding="utf-8")
        self.assertEqual(tables_disk, generate_m2_03f_markdown_tables(self.m1))

    def test_gates_harmful_rejection_e25_regression_and_protected_integrity(self) -> None:
        m = self.m1
        self.assertEqual(m["status"], "completed_verified")
        self.assertEqual(m["gate_errors"], [])
        self.assertTrue(m["f02_all_ok"])
        self.assertTrue(m["clean_rig_untouched"])
        self.assertEqual(m["real_rig_defects_detected"], 0)
        self.assertTrue(m["f03_f04_all_ok"])
        self.assertTrue(m["f04_harmful_candidate_proof"]["auto_rejected"])
        self.assertTrue(m["f04_harmful_candidate_proof"]["exact_hash_restored"])
        self.assertTrue(m["f06_e25_regression"]["passed"])
        self.assertTrue(m["f01_all_traces_verified"])
        self.assertEqual(m["f01_trace_verifications_count"], 10)
        self.assertTrue(m["protected_integrity"]["all_protected_files_unchanged"])


class TestM203FTraceStepValidationNegative(unittest.TestCase):
    """F01 Fix 1: Reject missing, duplicate, swapped, non-int steps, wrong pose_id, missing/bad vertices & mesh_health."""

    @classmethod
    def setUpClass(cls) -> None:
        bdir = DEFAULT_FIX5_MANIFEST.parent / "bundle"
        cls.meshes_doc = json.loads((bdir / "meshes.json").read_text(encoding="utf-8"))
        cls.poses_48 = build_f02_48_poses()
        mesh_counts = _expected_f48_mesh_vertex_counts(cls.meshes_doc)
        cls.valid_trace = {
            "display_driver": "headless",
            "frames": [
                {
                    "step": i,
                    "pose_id": cls.poses_48["poses"][i]["id"],
                    "mesh_health": {"flipped": 0, "degenerate": 0, "unbound": 0, "double_transform": 0},
                    "meshes": {mid: [[0.0, 0.0] for _ in range(nv)] for mid, nv in mesh_counts.items()},
                }
                for i in range(48)
            ],
        }

    def test_valid_trace_passes_and_all_corrupted_variants_raise_with_clear_reason(self) -> None:
        res = validate_f48_godot_trace(self.valid_trace, self.meshes_doc, self.poses_48, label="unit_valid")
        self.assertTrue(res["valid"])
        self.assertEqual(res["steps_verified_count"], 48)

        # 1. Missing step (47 frames)
        t_miss = copy.deepcopy(self.valid_trace)
        t_miss["frames"].pop()
        with self.assertRaisesRegex(ValueError, "step"):
            validate_f48_godot_trace(t_miss, self.meshes_doc, self.poses_48, label="missing_step")

        # 2. Duplicate step (frame 7 replaced with frame 6)
        t_dup = copy.deepcopy(self.valid_trace)
        t_dup["frames"][7] = copy.deepcopy(t_dup["frames"][6])
        with self.assertRaisesRegex(ValueError, "duplicate step 6"):
            validate_f48_godot_trace(t_dup, self.meshes_doc, self.poses_48, label="dup_step")

        # 3. Swapped steps (6 and 7 swapped)
        t_swap = copy.deepcopy(self.valid_trace)
        t_swap["frames"][6], t_swap["frames"][7] = t_swap["frames"][7], t_swap["frames"][6]
        with self.assertRaisesRegex(ValueError, "out-of-order"):
            validate_f48_godot_trace(t_swap, self.meshes_doc, self.poses_48, label="swap_step")

        # 4. Non-integer step (bool True at position 1)
        t_bool = copy.deepcopy(self.valid_trace)
        t_bool["frames"][1]["step"] = True
        with self.assertRaisesRegex(ValueError, "non-integer step"):
            validate_f48_godot_trace(t_bool, self.meshes_doc, self.poses_48, label="bool_step")

        # 5. Wrong pose_id at step 12
        t_pose = copy.deepcopy(self.valid_trace)
        t_pose["frames"][12]["pose_id"] = "wrong_pose_12"
        with self.assertRaisesRegex(ValueError, "pose_id mismatch"):
            validate_f48_godot_trace(t_pose, self.meshes_doc, self.poses_48, label="wrong_pose")

        # 6. Missing mesh in frame 5
        t_mesh = copy.deepcopy(self.valid_trace)
        del t_mesh["frames"][5]["meshes"]["left_shin"]
        with self.assertRaisesRegex(ValueError, "mesh set mismatch"):
            validate_f48_godot_trace(t_mesh, self.meshes_doc, self.poses_48, label="missing_mesh")

        # 7. Missing vertex in mesh
        t_vlen = copy.deepcopy(self.valid_trace)
        t_vlen["frames"][3]["meshes"]["hem_front"].pop()
        with self.assertRaisesRegex(ValueError, "vertex count mismatch"):
            validate_f48_godot_trace(t_vlen, self.meshes_doc, self.poses_48, label="missing_vertex")

        # 8. Non-finite vertex coordinate (NaN)
        t_nan = copy.deepcopy(self.valid_trace)
        t_nan["frames"][4]["meshes"]["rear_hem"][0] = [float("nan"), 1.0]
        with self.assertRaisesRegex(ValueError, "non-finite xy"):
            validate_f48_godot_trace(t_nan, self.meshes_doc, self.poses_48, label="nan_vertex")

        # 9. Invalid mesh_health (negative or missing field)
        t_mh = copy.deepcopy(self.valid_trace)
        t_mh["frames"][2]["mesh_health"]["flipped"] = -1
        with self.assertRaisesRegex(ValueError, "mesh_health"):
            validate_f48_godot_trace(t_mh, self.meshes_doc, self.poses_48, label="bad_mesh_health")


class TestM203FNegativeFailClosed(unittest.TestCase):
    """F01 & F06: Fail-closed rejection on overwrite and tampered E/D/bundle inputs before Godot."""

    def test_refuses_overwrite_non_empty_outdir(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "existing"
            out.mkdir()
            (out / "keep.txt").write_text("do_not_touch", encoding="utf-8")
            rc = cli_main(["--out-dir", str(out)])
            self.assertNotEqual(rc, 0)
            self.assertEqual((out / "keep.txt").read_text(encoding="utf-8"), "do_not_touch")

    def test_rejects_tampered_e_manifest_e_evidence_and_bundle_before_godot(self) -> None:
        src_e = DEFAULT_E_MANIFEST.parent
        src_d = DEFAULT_D_MANIFEST.parent
        src_b = DEFAULT_FIX5_MANIFEST.parent
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)

            def _clone_all(name: str):
                e_dir = base / name / "e_run"
                d_dir = base / name / "d_run"
                b_dir = base / name / "b_run"
                e_dir.mkdir(parents=True, exist_ok=True)
                d_dir.mkdir(parents=True, exist_ok=True)
                for fn in (
                    "m2_03e_manifest.json",
                    "config_locked.json",
                    "godot_raw_trace.json",
                    "evidence.json",
                    "frozen_probes.json",
                    "region_checks_e.json",
                ):
                    shutil.copyfile(src_e / fn, e_dir / fn)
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
                return e_dir, d_dir, b_dir

            # 1. Tampered E manifest
            e1, d1, b1 = _clone_all("bad_e_manifest")
            (e1 / "m2_03e_manifest.json").write_bytes((e1 / "m2_03e_manifest.json").read_bytes() + b"\n")
            rc1 = cli_main([
                "--e-manifest", str(e1 / "m2_03e_manifest.json"),
                "--d-manifest", str(d1 / "m2_03d_manifest.json"),
                "--b-manifest", str(b1 / "m2_03b_manifest.json"),
                "--out-dir", str(base / "bad_e_manifest/out"),
            ])
            self.assertNotEqual(rc1, 0)
            self.assertFalse((base / "bad_e_manifest/out/m2_03f_manifest.json").exists())

            # 2. Tampered E evidence.json
            e2, d2, b2 = _clone_all("bad_e_evidence")
            (e2 / "evidence.json").write_bytes((e2 / "evidence.json").read_bytes() + b" ")
            rc2 = cli_main([
                "--e-manifest", str(e2 / "m2_03e_manifest.json"),
                "--d-manifest", str(d2 / "m2_03d_manifest.json"),
                "--b-manifest", str(b2 / "m2_03b_manifest.json"),
                "--out-dir", str(base / "bad_e_evidence/out"),
            ])
            self.assertNotEqual(rc2, 0)
            self.assertFalse((base / "bad_e_evidence/out/m2_03f_manifest.json").exists())

            # 3. Tampered bundle/rig_spec.json
            e3, d3, b3 = _clone_all("bad_bundle_rig")
            (b3 / "bundle/rig_spec.json").write_text("{}", encoding="utf-8")
            rc3 = cli_main([
                "--e-manifest", str(e3 / "m2_03e_manifest.json"),
                "--d-manifest", str(d3 / "m2_03d_manifest.json"),
                "--b-manifest", str(b3 / "m2_03b_manifest.json"),
                "--out-dir", str(base / "bad_bundle_rig/out"),
            ])
            self.assertNotEqual(rc3, 0)
            self.assertFalse((base / "bad_bundle_rig/out/m2_03f_manifest.json").exists())


if __name__ == "__main__":
    unittest.main()
