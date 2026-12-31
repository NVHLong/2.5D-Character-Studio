"""Comprehensive G1-G5 unit, negative fault-injection, CLI fail-closed, on-disk audit & resume tests for M2-03B."""

from __future__ import annotations

import copy
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

from processing.m2_01_rig import ROOT
from processing.m2_03b_pipeline import (
    DEFAULT_BENCHMARK_DIR,
    DEFAULT_FIX1_MANIFEST,
    REQUIRED_ACCESSORY_CASES,
    REQUIRED_G1_GRAPHS,
    REQUIRED_G3_CASES,
    REQUIRED_MOVEMENT_REVEAL_POSES,
    REQUIRED_REAL_REVEAL_KEYS,
    check_id_and_order_invariance,
    generate_m2_03b_markdown_tables,
    prepare_m2_03b_run,
    validate_bundle_inputs_on_disk,
    validate_g4_three_phase_trace,
    validate_m2_03b_complete,
    verify_m2_03b_on_disk_prepare_state,
)
from processing.universal_part_graph import (
    _load_mask_bool,
    _save_mask_png,
    build_synthetic_non_character_assets,
    register_resource,
    roundtrip_preserves_unknown_fields,
    validate_part_graph,
)
from processing.universal_part_reconstruct import (
    PartReconstructionInput,
    assert_no_gt_leakage,
    evaluate_synthetic_occlusion_case,
    reconstruct_part_surface,
)

ACTIVE_RUN_DIR = ROOT / "runs/m2-03b/20261230-m2-03b-fix5/run_1"


class TestM203BUniversalPartSystem(unittest.TestCase):
    def _make_utf8_env(self) -> dict:
        env = os.environ.copy()
        env["PYTHONUTF8"] = "1"
        return env

    def _run_verify_cli(self, run_dir: Path) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(ROOT / "scripts/m2_03b_universal_parts.py"), "--out-dir", str(run_dir), "--verify-godot-only"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=self._make_utf8_env(),
            check=False,
        )

    def _run_resume_cli(self, run_dir: Path) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(ROOT / "scripts/m2_03b_universal_parts.py"), "--out-dir", str(run_dir), "--resume"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=self._make_utf8_env(),
            check=False,
        )

    def test_g1_schema_semantic_validator_and_all_graph_faults(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            syn = build_synthetic_non_character_assets(Path(td) / "syn")
            c_dir = Path(syn["creature"]["dir"])
            graph = json.loads(Path(syn["creature"]["part_graph_path"]).read_text(encoding="utf-8"))

            self.assertTrue(validate_part_graph(c_dir, graph)["valid"])
            self.assertTrue(roundtrip_preserves_unknown_fields(graph))

            # REAL ID rename & input-order permutation invariance (re-runs reconstruction!)
            inv = check_id_and_order_invariance(c_dir, graph)
            self.assertTrue(inv["passed"], f"Invariance failed: {inv}")
            self.assertEqual(inv["reconstructed_mask_diff_px"], 0)
            self.assertEqual(inv["reconstructed_rgba_diff_px"], 0)
            self.assertEqual(inv["all_parts_mapped_mask_diff_px"], 0)
            self.assertGreater(inv["reconstructed_filled_px"], 0)

            # Synthetic boneless object MUST have genuine H ^ allowed > 0 overfill slack!
            o_doc = syn["object"]
            self.assertTrue(o_doc["skeleton_free"])
            o_h = _load_mask_bool(Path(o_doc["dir"]) / o_doc["gt_hidden_mask_rel"])
            o_al = _load_mask_bool(Path(o_doc["dir"]) / o_doc["allowed_mask_rel"])
            self.assertGreater(int((o_h ^ o_al).sum()), 0)

            # Opposite occludes directions on DISJOINT ROI masks MUST PASS!
            g_disj = copy.deepcopy(graph)
            disj_roi = np.zeros((256, 256), dtype=bool)
            disj_roi[10:30, 10:30] = True
            _save_mask_png(c_dir / "masks/disj_roi.png", disj_roi)
            register_resource(g_disj["resources"], c_dir, "mask_disj_roi", "masks/disj_roi.png", "mask")
            g_disj["relations"].append({
                "id": "rel_tail_occludes_leg_disjoint",
                "kind": "occludes",
                "from": "part_tail",
                "to": "part_hind_leg",
                "roi_mask": "mask_disj_roi",
                "roi_box_xyxy": [10.0, 10.0, 30.0, 30.0],
                "view_id": "primary",
                "time_span": [0.0, 1.0],
                "evidence": ["test:disjoint"],
                "confidence": 0.9,
            })
            self.assertTrue(validate_part_graph(c_dir, g_disj)["valid"])

            # Fault 1: Same-region simultaneous occlusion cycle MUST FAIL!
            g_cyc = copy.deepcopy(graph)
            g_cyc["relations"].append({
                "id": "rel_cycle_same_roi",
                "kind": "occludes",
                "from": "part_tail",
                "to": "part_hind_leg",
                "roi_mask": "mask_rel_lt",
                "roi_box_xyxy": [176.0, 98.0, 205.0, 219.0],
                "view_id": "primary",
                "time_span": [0.0, 1.0],
                "evidence": ["test:cycle"],
                "confidence": 0.9,
            })
            v_cyc = validate_part_graph(c_dir, g_cyc)
            self.assertFalse(v_cyc["valid"])
            self.assertTrue(any("occludes_same_region_cycle" in e for e in v_cyc["errors"]))

            # Fault 2: Unsupported major schema version
            g_maj = copy.deepcopy(graph)
            g_maj["schema_version"] = "1.0.0"
            v_maj = validate_part_graph(c_dir, g_maj)
            self.assertFalse(v_maj["valid"])
            self.assertTrue(any("unsupported_major_schema_version" in e for e in v_maj["errors"]))

            # Fault 3: Missing file
            g_mis = copy.deepcopy(graph)
            g_mis["resources"]["mask_body"]["path"] = "masks/does_not_exist.png"
            v_mis = validate_part_graph(c_dir, g_mis)
            self.assertFalse(v_mis["valid"])
            self.assertTrue(any("missing_resource_file" in e for e in v_mis["errors"]))

            # Fault 4: Hash mismatch
            g_hash = copy.deepcopy(graph)
            g_hash["resources"]["mask_body"]["sha256"] = "0" * 64
            v_hash = validate_part_graph(c_dir, g_hash)
            self.assertFalse(v_hash["valid"])
            self.assertTrue(any("resource_hash_mismatch" in e for e in v_hash["errors"]))

            # Fault 5: Duplicate part ID
            g_dup = copy.deepcopy(graph)
            g_dup["parts"].append(copy.deepcopy(g_dup["parts"][0]))
            v_dup = validate_part_graph(c_dir, g_dup)
            self.assertFalse(v_dup["valid"])
            self.assertTrue(any("duplicate_part_id" in e for e in v_dup["errors"]))

            # Fault 6: Overlapping source owners
            g_ov = copy.deepcopy(graph)
            g_ov["parts"][2]["visible_mask"] = "mask_leg"
            v_ov = validate_part_graph(c_dir, g_ov)
            self.assertFalse(v_ov["valid"])
            self.assertTrue(any("overlapping_source_owners" in e for e in v_ov["errors"]))

            # Fault 7: Unresolved forcibly assigned into part
            g_unr = copy.deepcopy(graph)
            g_unr["unresolved_mask"] = "mask_leg"
            v_unr = validate_part_graph(c_dir, g_unr)
            self.assertFalse(v_unr["valid"])
            self.assertTrue(any("unresolved_forcibly_assigned_to_part" in e for e in v_unr["errors"]))

            # Fault 8: Repair outside allowed_mask
            g_rep = copy.deepcopy(graph)
            g_rep["repairs"].append({
                "id": "rep_oob",
                "target_part_id": "part_tail",
                "allowed_mask": "mask_allowed_tail",
                "expected_reveal_mask": "mask_allowed_tail",
                "filled_mask": "mask_body",
                "rgba_resource": "rgba_body",
                "method": "B_intra_layer",
                "source": "test",
                "params": {},
                "confidence": 0.5,
                "decision": "accepted",
                "reason": "test",
            })
            v_rep = validate_part_graph(c_dir, g_rep)
            self.assertFalse(v_rep["valid"])
            self.assertTrue(any("repair_outside_allowed_mask" in e for e in v_rep["errors"]))

            # Fault 9: Transform roundtrip error > 0.01 px
            g_tf = copy.deepcopy(graph)
            g_tf["asset"]["viewport_to_pixel"]["offset"] = [2.5, 0.0]
            v_tf = validate_part_graph(c_dir, g_tf)
            self.assertFalse(v_tf["valid"])
            self.assertTrue(any("transform_roundtrip_exceeded" in e for e in v_tf["errors"]))

    def test_g2_g3_anti_leakage_protected_preservation_and_uncertain_review(self) -> None:
        h, w = 64, 64
        vis = np.zeros((h, w), dtype=bool)
        vis[10:54, 10:54] = True
        gt_h = np.zeros((h, w), dtype=bool)
        gt_h[24:38, 10:54] = True
        allowed = np.zeros((h, w), dtype=bool)
        allowed[24:38, 4:60] = True
        rgba = np.zeros((h, w, 4), dtype=np.uint8)
        rgba[vis] = [120, 90, 70, 255]

        leaky_inp = PartReconstructionInput(
            target_rgba=rgba.copy(),
            target_visible_mask=vis & (~gt_h),
            allowed_mask=allowed,
            protected_mask=np.zeros((h, w), dtype=bool),
            occluder_mask=allowed,
        )
        with self.assertRaises(ValueError) as ctx:
            assert_no_gt_leakage(leaky_inp, gt_h)
        self.assertIn("synthetic_gt_leakage", str(ctx.exception))

        prot = np.zeros((h, w), dtype=bool)
        prot[26:34, 24:36] = True
        clean_rgba = rgba.copy()
        clean_rgba[gt_h] = 0
        prot_inp = PartReconstructionInput(
            target_rgba=clean_rgba,
            target_visible_mask=vis & (~gt_h),
            allowed_mask=allowed,
            protected_mask=prot,
            occluder_mask=allowed,
        )
        assert_no_gt_leakage(prot_inp, gt_h)
        res_p = reconstruct_part_surface(prot_inp, method="B_intra_layer")
        self.assertEqual(int(((res_p.patch_rgba[:, :, 3] > 0) & prot).sum()), 0)

        empty_inp = PartReconstructionInput(
            target_rgba=clean_rgba,
            target_visible_mask=vis & (~gt_h),
            allowed_mask=np.zeros((h, w), dtype=bool),
            protected_mask=np.zeros((h, w), dtype=bool),
            occluder_mask=np.zeros((h, w), dtype=bool),
        )
        res_unc = reconstruct_part_surface(empty_inp, method="B_intra_layer")
        self.assertEqual(res_unc.decision, "review")

        zero_denom_ev = evaluate_synthetic_occlusion_case(rgba, np.zeros((h, w), dtype=bool), res_unc, res_unc)
        self.assertEqual(zero_denom_ev["status"], "review")

    def test_g4_g5_strict_trace_and_manifest_completeness_validators(self) -> None:
        def _step(
            idx: int,
            sid: str,
            ph: str,
            *,
            slip: float = 0.0,
            cuff_err: float = 0.0,
            cuff_disp: float = 0.0,
            heel_up: float = 0.0,
            toe_slip: float = 0.0,
            lift_y: float = 0.0,
            flip: int = 0,
            opaque_cnt: int = 8,
        ) -> dict:
            side = {
                "sole_max_slip_px": slip,
                "sole_mid_slip_px": slip,
                "heel_slip_px": slip,
                "toe_slip_px": toe_slip if ph == "heel_lift" else slip,
                "cuff_tracking_err_px": cuff_err,
                "cuff_rel_sole_disp_px": cuff_disp,
                "opaque_cuff_vertex_count": opaque_cnt,
                "opaque_cuff_max_err_px": cuff_err,
                "opaque_cuff_max_disp_px": cuff_disp,
                "heel_lift_up_px": heel_up,
                "sole_lift_y_px": lift_y,
            }
            return {
                "step": idx,
                "id": sid,
                "phase": ph,
                "left": copy.deepcopy(side),
                "right": copy.deepcopy(side),
                "mesh_health": {"flipped": flip, "degenerate": 0, "unbound": 0, "double_transform": 0},
            }

        good_trace = [
            _step(0, "rest_0", "rest"),
            _step(1, "rest_1", "rest"),
            _step(2, "stance_0", "stance_load", slip=0.1, cuff_err=0.1, cuff_disp=5.5),
            _step(3, "stance_1", "stance_load", slip=0.1, cuff_err=0.1, cuff_disp=7.2),
            _step(4, "heel_0", "heel_lift", toe_slip=0.1, heel_up=5.2, cuff_err=0.1),
            _step(5, "release_0", "release", slip=0.0, lift_y=28.0, cuff_err=0.1),
        ]
        good_trace[5]["right"]["sole_lift_y_px"] = 0.0
        exp_steps = [{"id": r["id"], "phase": r["phase"]} for r in good_trace]

        self.assertTrue(validate_g4_three_phase_trace(good_trace, expected_steps=exp_steps)["valid"])
        self.assertFalse(validate_g4_three_phase_trace([], expected_steps=exp_steps)["valid"])

        t_miss = copy.deepcopy(good_trace)
        t_miss.pop(3)
        r_miss = validate_g4_three_phase_trace(t_miss, expected_steps=exp_steps)
        self.assertFalse(r_miss["valid"])
        self.assertTrue(any("missing_trace_steps:stance_1" in e for e in r_miss["errors"]))

        t_dup = copy.deepcopy(good_trace)
        t_dup.append(copy.deepcopy(t_dup[2]))
        r_dup = validate_g4_three_phase_trace(t_dup, expected_steps=exp_steps)
        self.assertFalse(r_dup["valid"])
        self.assertTrue(any("duplicate_trace_step_id:stance_0" in e for e in r_dup["errors"]))

        t_ph = copy.deepcopy(good_trace)
        t_ph[3]["phase"] = "rest"
        r_ph = validate_g4_three_phase_trace(t_ph, expected_steps=exp_steps)
        self.assertFalse(r_ph["valid"])
        self.assertTrue(any("phase_mismatch:stance_1" in e for e in r_ph["errors"]))

        t_ns = copy.deepcopy(good_trace)
        del t_ns[3]["right"]
        r_ns = validate_g4_three_phase_trace(t_ns, expected_steps=exp_steps)
        self.assertFalse(r_ns["valid"])
        self.assertTrue(any("missing_side_data:stance_1:right" in e for e in r_ns["errors"]))

        t_op = copy.deepcopy(good_trace)
        t_op[3]["left"]["opaque_cuff_vertex_count"] = 1
        r_op = validate_g4_three_phase_trace(t_op, expected_steps=exp_steps)
        self.assertFalse(r_op["valid"])
        self.assertTrue(any("opaque_cuff_vertices_insufficient:left" in e for e in r_op["errors"]))

        t_rig = copy.deepcopy(good_trace)
        t_rig[3]["left"]["opaque_cuff_max_err_px"] = 11.2
        r_rig = validate_g4_three_phase_trace(t_rig, expected_steps=exp_steps)
        self.assertFalse(r_rig["valid"])
        self.assertTrue(any("opaque_cuff_err_exceeded:left" in e for e in r_rig["errors"]))

        t_f2 = copy.deepcopy(good_trace)
        t_f2[3]["mesh_health"]["flipped"] = 17
        t_f2[3]["left"]["sole_max_slip_px"] = 99.0
        r_f2 = validate_g4_three_phase_trace(t_f2, expected_steps=exp_steps)
        self.assertFalse(r_f2["valid"])
        self.assertTrue(any("g4_mesh_triangle_violation" in e for e in r_f2["errors"]))
        self.assertTrue(any("sole_slip_exceeded" in e for e in r_f2["errors"]))

    def test_g5_validate_m2_03b_complete_rejects_missing_cases_and_exact_H_leak(self) -> None:
        m_path = ACTIVE_RUN_DIR / "m2_03b_manifest.json"
        if not m_path.is_file():
            self.skipTest("M2-03B fix2 manifest not present yet.")
        base_m = json.loads(m_path.read_text(encoding="utf-8"))
        self.assertTrue(validate_m2_03b_complete(base_m, protected_ok=True, require_on_disk_audit=True)["valid"])

        m1 = copy.deepcopy(base_m)
        del m1["g1_part_graphs"]["synthetic_object"]
        v1 = validate_m2_03b_complete(m1, protected_ok=True)
        self.assertFalse(v1["valid"])
        self.assertTrue(any("g1_missing_required_graph:synthetic_object" in e for e in v1["errors"]))

        m2 = copy.deepcopy(base_m)
        del m2["accessory_protection"]["spear_weapon"]
        v2 = validate_m2_03b_complete(m2, protected_ok=True)
        self.assertFalse(v2["valid"])
        self.assertTrue(any("g2_missing_required_accessory:spear_weapon" in e for e in v2["errors"]))

        m3 = copy.deepcopy(base_m)
        del m3["g3_synthetic_and_real_cuts"]["front_leg_interior"]
        v3 = validate_m2_03b_complete(m3, protected_ok=True)
        self.assertFalse(v3["valid"])
        self.assertTrue(any("g3_missing_required_case:front_leg_interior" in e for e in v3["errors"]))

        m4 = copy.deepcopy(base_m)
        m4["g3_synthetic_and_real_cuts"]["front_leg_interior"]["H_xor_allowed_px"] = 0
        v4 = validate_m2_03b_complete(m4, protected_ok=True)
        self.assertFalse(v4["valid"])
        self.assertTrue(any("g3_allowed_leaks_exact_H:front_leg_interior" in e for e in v4["errors"]))

        m5 = copy.deepcopy(base_m)
        m5["g3_synthetic_and_real_cuts"]["synthetic_object"]["denominator_H_px"] = 0
        v5 = validate_m2_03b_complete(m5, protected_ok=True)
        self.assertFalse(v5["valid"])
        self.assertTrue(any("g3_zero_denominator:synthetic_object" in e for e in v5["errors"]))

        m6 = copy.deepcopy(base_m)
        del m6["g4_evaluation"]["real_reveal_metrics"]["right_thigh_under_hem"]
        v6 = validate_m2_03b_complete(m6, protected_ok=True)
        self.assertFalse(v6["valid"])
        self.assertTrue(any("g3_missing_real_reveal_key:right_thigh_under_hem" in e for e in v6["errors"]))

        m7 = copy.deepcopy(base_m)
        del m7["g4_evaluation"]["movement_reveal_metrics"]["hem_lift_thigh_expose"]
        v7 = validate_m2_03b_complete(m7, protected_ok=True)
        self.assertFalse(v7["valid"])
        self.assertTrue(any("g4_missing_movement_reveal_pose:hem_lift_thigh_expose" in e for e in v7["errors"]))

        m8 = copy.deepcopy(base_m)
        m8["g4_evaluation"]["rest_C_on_vs_fix1_diff_px"] = 3
        v8 = validate_m2_03b_complete(m8, protected_ok=True)
        self.assertFalse(v8["valid"])
        self.assertTrue(any("g2_rest_C_on_diff:3" in e for e in v8["errors"]))

    # --- 4 Independent CLI Fault Tests matching Codex's fault.py & more.py ---

    def test_g5_cli_fault_1_mask_gt_copied_to_allowed(self) -> None:
        if not (ACTIVE_RUN_DIR / "m2_03b_manifest.json").is_file():
            self.skipTest("M2-03B fix2 run not present yet.")
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "mask"
            shutil.copytree(ACTIVE_RUN_DIR, out)
            al_p = out / "pre_locked_g3_cuts/front_leg_interior_allowed.png"
            gt_p = out / "pre_locked_g3_cuts/front_leg_interior_gt_H.png"
            shutil.copyfile(gt_p, al_p)

            proc = self._run_verify_cli(out)
            self.assertNotEqual(proc.returncode, 0, "CLI MUST fail when gt_H is copied onto allowed!")
            self.assertIn("pre_locked_g3_cuts/front_leg_interior_allowed.png", proc.stderr)
            self.assertIn("g3_allowed_equals_gt_H_on_disk", proc.stderr)
            m_after = json.loads((out / "m2_03b_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(m_after["status"], "failed_validation")
            self.assertTrue(any("g3_allowed_equals_gt_H_on_disk:front_leg_interior" in e for e in m_after["validation_errors"]))

    def test_g5_cli_fault_2_graph_missing_synthetic_object(self) -> None:
        if not (ACTIVE_RUN_DIR / "m2_03b_manifest.json").is_file():
            self.skipTest("M2-03B fix2 run not present yet.")
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "graph"
            shutil.copytree(ACTIVE_RUN_DIR, out)
            pg = out / "part_graphs/synthetic/synthetic_object/part_graph.json"
            pg.rename(pg.with_suffix(".withheld"))

            proc = self._run_verify_cli(out)
            self.assertNotEqual(proc.returncode, 0, "CLI MUST fail when synthetic_object part_graph.json is missing!")
            self.assertIn("part_graphs/synthetic/synthetic_object/part_graph.json", proc.stderr)
            self.assertIn("missing_part_graph:synthetic_object", proc.stderr)
            m_after = json.loads((out / "m2_03b_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(m_after["status"], "failed_validation")
            self.assertTrue(any("missing_part_graph:synthetic_object" in e for e in m_after["validation_errors"]))

    def test_g5_cli_fault_3_pose_missing_hem_front_sway(self) -> None:
        if not (ACTIVE_RUN_DIR / "m2_03b_manifest.json").is_file():
            self.skipTest("M2-03B fix2 run not present yet.")
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "pose"
            shutil.copytree(ACTIVE_RUN_DIR, out)
            pose_p = out / "godot_fix1_reg/poses_39/hem_front_sway_+10.png"
            pose_p.rename(pose_p.with_suffix(".withheld"))

            proc = self._run_verify_cli(out)
            self.assertNotEqual(proc.returncode, 0, "CLI MUST fail when any of the 39 poses is missing!")
            self.assertIn("godot_fix1_reg/poses_39/hem_front_sway_+10.png", proc.stderr)
            self.assertIn("missing_required_image", proc.stderr)
            m_after = json.loads((out / "m2_03b_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(m_after["status"], "failed_validation")
            self.assertTrue(any("godot_fix1_reg/poses_39/hem_front_sway_+10.png" in e for e in m_after["validation_errors"]))

    def test_g5_cli_fault_4_lock_tampered_seed_and_sets(self) -> None:
        if not (ACTIVE_RUN_DIR / "m2_03b_manifest.json").is_file():
            self.skipTest("M2-03B fix2 run not present yet.")
        with tempfile.TemporaryDirectory() as td:
            # 4a. Codex more.py `lock`: increment seed in pre_run_locked_config.json!
            out_lock = Path(td) / "lock"
            shutil.copytree(ACTIVE_RUN_DIR, out_lock)
            lp = out_lock / "pre_run_locked_config.json"
            ld = json.loads(lp.read_text(encoding="utf-8"))
            ld["seed"] += 1
            lp.write_text(json.dumps(ld), encoding="utf-8")

            p_lock = self._run_verify_cli(out_lock)
            self.assertNotEqual(p_lock.returncode, 0, "CLI MUST fail when pre_run_locked_config.json is tampered!")
            self.assertIn("pre_run_locked_config.json", p_lock.stderr)
            self.assertIn("locked_config_hash_mismatch", p_lock.stderr)
            m_lock = json.loads((out_lock / "m2_03b_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(m_lock["status"], "failed_validation")
            self.assertTrue(any("locked_config_hash_mismatch:pre_run_locked_config.json" in e for e in m_lock["validation_errors"]))

            # 4b. Codex fault.py `sets`: remove front_leg_interior from BOTH manifest AND pre_run_locked_config.json!
            out_sets = Path(td) / "sets"
            shutil.copytree(ACTIVE_RUN_DIR, out_sets)
            mp = out_sets / "m2_03b_manifest.json"
            md = json.loads(mp.read_text(encoding="utf-8"))
            md["g3_synthetic_and_real_cuts"].pop("front_leg_interior")
            mp.write_text(json.dumps(md), encoding="utf-8")
            lp2 = out_sets / "pre_run_locked_config.json"
            ld2 = json.loads(lp2.read_text(encoding="utf-8"))
            ld2["required_sets"]["g3_synthetic_and_real_cuts"].remove("front_leg_interior")
            lp2.write_text(json.dumps(ld2), encoding="utf-8")

            p_sets = self._run_verify_cli(out_sets)
            self.assertNotEqual(p_sets.returncode, 0, "CLI MUST fail when required_sets & manifest drop a required case!")
            self.assertIn("locked_required_sets_mismatch:pre_run_locked_config.json:g3_synthetic_and_real_cuts", p_sets.stderr)
            m_sets = json.loads(mp.read_text(encoding="utf-8"))
            self.assertEqual(m_sets["status"], "failed_validation")

    def test_g5_cli_legacy_faults_stance_fault2_missing_render(self) -> None:
        if not (ACTIVE_RUN_DIR / "m2_03b_manifest.json").is_file():
            self.skipTest("M2-03B fix2 run not present yet.")
        with tempfile.TemporaryDirectory() as td:
            # 1. Codex fault.py `stance`: remove stance_1 from three_phase_trace.json
            f_st1 = Path(td) / "stance"
            shutil.copytree(ACTIVE_RUN_DIR, f_st1)
            tr_p = f_st1 / "godot_g4/three_phase_weighted/three_phase_trace.json"
            tr = json.loads(tr_p.read_text(encoding="utf-8"))
            self.assertEqual(tr.pop(3)["id"], "stance_1")
            tr_p.write_text(json.dumps(tr, indent=2), encoding="utf-8")

            p1 = self._run_verify_cli(f_st1)
            self.assertNotEqual(p1.returncode, 0)
            self.assertIn("missing_trace_steps:stance_1", p1.stderr)
            self.assertEqual(json.loads((f_st1 / "m2_03b_manifest.json").read_text(encoding="utf-8"))["status"], "failed_validation")

            # 2. Codex fault.py `fault2`: 17 flipped triangles + 99 px slip
            f2 = Path(td) / "fault2"
            shutil.copytree(ACTIVE_RUN_DIR, f2)
            reg_p = f2 / "godot_fix1_reg/fix1_regression_report.json"
            reg = json.loads(reg_p.read_text(encoding="utf-8"))
            reg["transitions"]["idle_weight_idle"]["fps_30"]["total_flipped_triangles"] = 17
            reg["transitions"]["idle_weight_idle"]["fps_30"]["max_foot_slip_px"] = 99.0
            reg_p.write_text(json.dumps(reg, indent=2), encoding="utf-8")

            p2 = self._run_verify_cli(f2)
            self.assertNotEqual(p2.returncode, 0)
            self.assertIn("trans_mesh", p2.stderr)
            self.assertEqual(json.loads((f2 / "m2_03b_manifest.json").read_text(encoding="utf-8"))["status"], "failed_validation")

            # 3. Missing required A/B/C render file
            f3 = Path(td) / "missing_c_rest"
            shutil.copytree(ACTIVE_RUN_DIR, f3)
            (f3 / "godot_g4/views_A_vs_B_vs_C/C_candidate/rest_0.png").unlink()
            p3 = self._run_verify_cli(f3)
            self.assertNotEqual(p3.returncode, 0)
            self.assertIn("godot_g4/views_A_vs_B_vs_C/C_candidate/rest_0.png", p3.stderr)
            self.assertEqual(json.loads((f3 / "m2_03b_manifest.json").read_text(encoding="utf-8"))["status"], "failed_validation")

    def test_g5_resume_rejects_tampered_cache_and_rebuilds_verified(self) -> None:
        if not (ACTIVE_RUN_DIR / "m2_03b_manifest.json").is_file():
            self.skipTest("M2-03B fix2 run not present yet.")
        with tempfile.TemporaryDirectory() as td:
            # 1. Clean copy hits cache cleanly after passing on-disk audit
            res_clean = Path(td) / "resume_clean"
            shutil.copytree(ACTIVE_RUN_DIR, res_clean)
            m_hit = prepare_m2_03b_run(res_clean, fix1_manifest_path=DEFAULT_FIX1_MANIFEST, benchmark_dir=DEFAULT_BENCHMARK_DIR, resume=True)
            self.assertTrue(m_hit["resumed_from_cache"])
            self.assertTrue(m_hit["on_disk_prepare_audit"]["valid"])

            # 2. Tamper mask (`gt_H` -> `allowed`) while keeping `cache_key` UNCHANGED:
            #    resume MUST NOT trust cache; MUST invalidate, rebuild cleanly, and pass on-disk audit!
            res_bad_mask = Path(td) / "resume_tampered_mask"
            shutil.copytree(ACTIVE_RUN_DIR, res_bad_mask)
            shutil.copyfile(
                res_bad_mask / "pre_locked_g3_cuts/front_leg_interior_gt_H.png",
                res_bad_mask / "pre_locked_g3_cuts/front_leg_interior_allowed.png",
            )
            m_reb_mask = prepare_m2_03b_run(res_bad_mask, fix1_manifest_path=DEFAULT_FIX1_MANIFEST, benchmark_dir=DEFAULT_BENCHMARK_DIR, resume=True)
            self.assertFalse(m_reb_mask["resumed_from_cache"], "Resume MUST NOT trust cache with tampered G3 mask!")
            self.assertTrue(any("g3_allowed_equals_gt_H_on_disk" in r for r in m_reb_mask["cache_invalidated_reasons"]))
            self.assertTrue(verify_m2_03b_on_disk_prepare_state(res_bad_mask, m_reb_mask)["valid"])

            # 3. Tamper lock (`seed += 1`) while keeping `cache_key` UNCHANGED:
            res_bad_lock = Path(td) / "resume_tampered_lock"
            shutil.copytree(ACTIVE_RUN_DIR, res_bad_lock)
            lp = res_bad_lock / "pre_run_locked_config.json"
            ld = json.loads(lp.read_text(encoding="utf-8"))
            ld["seed"] += 1
            lp.write_text(json.dumps(ld), encoding="utf-8")
            m_reb_lock = prepare_m2_03b_run(res_bad_lock, fix1_manifest_path=DEFAULT_FIX1_MANIFEST, benchmark_dir=DEFAULT_BENCHMARK_DIR, resume=True)
            self.assertFalse(m_reb_lock["resumed_from_cache"], "Resume MUST NOT trust cache with tampered locked config!")
            self.assertTrue(any("locked_config_hash_mismatch" in r for r in m_reb_lock["cache_invalidated_reasons"]))
            self.assertTrue(verify_m2_03b_on_disk_prepare_state(res_bad_lock, m_reb_lock)["valid"])

    def test_g5_cli_fix3_resume_demotes_on_missing_pose_bad_trace_and_bad_png(self) -> None:
        if not (ACTIVE_RUN_DIR / "m2_03b_manifest.json").is_file():
            self.skipTest("M2-03B fix3 run not present yet.")
        with tempfile.TemporaryDirectory() as td:
            # 1. Missing pose + `--resume`: MUST immediately demote out of `completed_godot_verified` BEFORE verify!
            d_pose = Path(td) / "resume_missing_pose"
            shutil.copytree(ACTIVE_RUN_DIR, d_pose)
            p_file = d_pose / "godot_fix1_reg/poses_39/hem_front_sway_+10.png"
            p_file.rename(p_file.with_suffix(".withheld"))

            r_res = self._run_resume_cli(d_pose)
            self.assertEqual(r_res.returncode, 0, r_res.stderr)
            m_after_res = json.loads((d_pose / "m2_03b_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(m_after_res["status"], "prepared_awaiting_godot")
            self.assertTrue(m_after_res["resumed_from_cache"])
            self.assertIsNone(m_after_res["g4_evaluation"])
            self.assertIsNone(m_after_res["visuals"])
            self.assertEqual(m_after_res.get("resume_demoted_from"), "completed_godot_verified")
            self.assertTrue(any("hem_front_sway_+10.png" in e for e in m_after_res["resume_demotion_reasons"]))
            self.assertTrue(len(m_after_res["pending_steps"]) > 0)

            r_ver = self._run_verify_cli(d_pose)
            self.assertNotEqual(r_ver.returncode, 0)
            self.assertEqual(json.loads((d_pose / "m2_03b_manifest.json").read_text(encoding="utf-8"))["status"], "failed_validation")

            # 2. Missing stance_1 in trace + `--resume`: MUST immediately demote out of `completed_godot_verified`!
            d_tr = Path(td) / "resume_bad_trace"
            shutil.copytree(ACTIVE_RUN_DIR, d_tr)
            tr_p = d_tr / "godot_g4/three_phase_weighted/three_phase_trace.json"
            tr = json.loads(tr_p.read_text(encoding="utf-8"))
            self.assertEqual(tr.pop(3)["id"], "stance_1")
            tr_p.write_text(json.dumps(tr, indent=2), encoding="utf-8")

            r_tr = self._run_resume_cli(d_tr)
            self.assertEqual(r_tr.returncode, 0, r_tr.stderr)
            m_tr = json.loads((d_tr / "m2_03b_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(m_tr["status"], "prepared_awaiting_godot")
            self.assertTrue(m_tr["resumed_from_cache"])
            self.assertIsNone(m_tr["g4_evaluation"])
            self.assertTrue(any("missing_trace_steps:stance_1" in e for e in m_tr["resume_demotion_reasons"]))

            r_tr_v = self._run_verify_cli(d_tr)
            self.assertNotEqual(r_tr_v.returncode, 0)
            self.assertEqual(json.loads((d_tr / "m2_03b_manifest.json").read_text(encoding="utf-8"))["status"], "failed_validation")

            # 3. Truncated/corrupt PNG (`bad_png`): MUST demote on `--resume` AND be rejected on `--verify-godot-only`!
            d_badpng = Path(td) / "bad_png"
            shutil.copytree(ACTIVE_RUN_DIR, d_badpng)
            (d_badpng / "godot_fix1_reg/poses_39/hem_front_sway_+10.png").write_bytes(b"incomplete")
            r_bp_res = self._run_resume_cli(d_badpng)
            self.assertEqual(r_bp_res.returncode, 0, r_bp_res.stderr)
            m_bp_res = json.loads((d_badpng / "m2_03b_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(m_bp_res["status"], "prepared_awaiting_godot")
            self.assertIsNone(m_bp_res["g4_evaluation"])
            self.assertTrue(any("unreadable_required_image:godot_fix1_reg/poses_39/hem_front_sway_+10.png" in e for e in m_bp_res["resume_demotion_reasons"]))

            r_bp = self._run_verify_cli(d_badpng)
            self.assertNotEqual(r_bp.returncode, 0)
            self.assertIn("unreadable_required_image:godot_fix1_reg/poses_39/hem_front_sway_+10.png", r_bp.stderr)
            self.assertEqual(json.loads((d_badpng / "m2_03b_manifest.json").read_text(encoding="utf-8"))["status"], "failed_validation")

    def test_g5_cli_fix4_resume_unified_with_verify_drift_loops_and_clean(self) -> None:
        if not (ACTIVE_RUN_DIR / "m2_03b_manifest.json").is_file():
            self.skipTest("M2-03B fix4 run not present yet.")
        with tempfile.TemporaryDirectory() as td:
            # 1. Exact Codex `drift` case: 9.0 px drift in clips.idle.fps_60 (threshold 0.05 px)
            #    MUST demote immediately after `--resume` BEFORE calling `--verify-godot-only`!
            d_drift = Path(td) / "drift"
            shutil.copytree(ACTIVE_RUN_DIR, d_drift)
            reg_p = d_drift / "godot_fix1_reg/fix1_regression_report.json"
            reg = json.loads(reg_p.read_text(encoding="utf-8"))
            reg["clips"]["idle"]["fps_60"]["max_loop1_vs_loop10_bone_drift_px"] = 9.0
            reg_p.write_text(json.dumps(reg), encoding="utf-8")

            r_dr = self._run_resume_cli(d_drift)
            self.assertEqual(r_dr.returncode, 0, r_dr.stderr)
            m_dr = json.loads((d_drift / "m2_03b_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(m_dr["status"], "prepared_awaiting_godot", "Resume MUST NOT keep completed_godot_verified on 9px drift!")
            self.assertTrue(m_dr["resumed_from_cache"])
            self.assertIsNone(m_dr["g4_evaluation"])
            self.assertIsNone(m_dr["visuals"])
            self.assertEqual(m_dr.get("resume_demoted_from"), "completed_godot_verified")
            self.assertTrue(any("clip_drift:idle:fps_60" in e for e in m_dr["resume_demotion_reasons"]))
            self.assertGreater(len(m_dr["pending_steps"]), 0)

            r_dv = self._run_verify_cli(d_drift)
            self.assertNotEqual(r_dv.returncode, 0)
            self.assertIn("clip_drift:idle:fps_60", r_dv.stderr)
            self.assertEqual(json.loads((d_drift / "m2_03b_manifest.json").read_text(encoding="utf-8"))["status"], "failed_validation")

            # 2. Missing loops (`loops_completed = 5 < 10`) in clips.arm_raise.fps_30
            d_loops = Path(td) / "missing_loops"
            shutil.copytree(ACTIVE_RUN_DIR, d_loops)
            reg_lp = d_loops / "godot_fix1_reg/fix1_regression_report.json"
            reg_l = json.loads(reg_lp.read_text(encoding="utf-8"))
            reg_l["clips"]["arm_raise"]["fps_30"]["loops_completed"] = 5
            reg_lp.write_text(json.dumps(reg_l), encoding="utf-8")

            r_lr = self._run_resume_cli(d_loops)
            self.assertEqual(r_lr.returncode, 0, r_lr.stderr)
            m_lr = json.loads((d_loops / "m2_03b_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(m_lr["status"], "prepared_awaiting_godot")
            self.assertIsNone(m_lr["g4_evaluation"])
            self.assertTrue(any("clip_loops:arm_raise:fps_30" in e for e in m_lr["resume_demotion_reasons"]))
            self.assertGreater(len(m_lr["pending_steps"]), 0)

            r_lv = self._run_verify_cli(d_loops)
            self.assertNotEqual(r_lv.returncode, 0)
            self.assertEqual(json.loads((d_loops / "m2_03b_manifest.json").read_text(encoding="utf-8"))["status"], "failed_validation")

            # 3. Clean untouched verified copy: BOTH `--resume` and `--verify-godot-only` keep `completed_godot_verified`!
            d_clean = Path(td) / "clean"
            shutil.copytree(ACTIVE_RUN_DIR, d_clean)
            r_cr = self._run_resume_cli(d_clean)
            self.assertEqual(r_cr.returncode, 0, r_cr.stderr)
            m_cr = json.loads((d_clean / "m2_03b_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(m_cr["status"], "completed_godot_verified")
            self.assertTrue(m_cr["resumed_from_cache"])
            self.assertIsNotNone(m_cr["g4_evaluation"])
            self.assertEqual(m_cr["pending_steps"], [])
            self.assertEqual(m_cr["resume_demotion_reasons"], [])

            r_cv = self._run_verify_cli(d_clean)
            self.assertEqual(r_cv.returncode, 0, r_cv.stderr)
            self.assertEqual(json.loads((d_clean / "m2_03b_manifest.json").read_text(encoding="utf-8"))["status"], "completed_godot_verified")

    def test_g5_cli_fix4_nested_unmanaged_markers_preserved_with_broken_mesh(self) -> None:
        if not (ACTIVE_RUN_DIR / "m2_03b_manifest.json").is_file():
            self.skipTest("M2-03B fix4 run not present yet.")
        with tempfile.TemporaryDirectory() as td:
            # Exact Codex `mesh` test: broken `bundle/meshes.json == {}` + 3 unmanaged markers at multiple depths!
            d_mesh = Path(td) / "mesh_nested_markers"
            shutil.copytree(ACTIVE_RUN_DIR, d_mesh)
            (d_mesh / "bundle/meshes.json").write_text("{}", encoding="utf-8")

            marker_rels = ["notes/custom.txt", "visuals/manual_notes.txt", "bundle/custom.txt"]
            before_hashes = {}
            for rel in marker_rels:
                fp = d_mesh / rel
                fp.parent.mkdir(parents=True, exist_ok=True)
                fp.write_text(f"only synthetic QA data :: {rel}", encoding="utf-8")
                before_hashes[rel] = hashlib.sha256(fp.read_bytes()).hexdigest()

            # 1. `--verify-godot-only` MUST fail and mark `failed_validation`
            r_v1 = self._run_verify_cli(d_mesh)
            self.assertNotEqual(r_v1.returncode, 0)
            self.assertIn("invalid_meshes_json:bundle/meshes.json:missing_or_empty_meshes", r_v1.stderr)
            self.assertEqual(json.loads((d_mesh / "m2_03b_manifest.json").read_text(encoding="utf-8"))["status"], "failed_validation")

            # 2. `--resume` MUST safe-stop (exit != 0), demote/clear broken verdict, and PRESERVE ALL 3 MARKERS!
            r_res = self._run_resume_cli(d_mesh)
            self.assertNotEqual(r_res.returncode, 0, "Resume MUST safe-stop when broken cache contains unmanaged files!")
            self.assertIn("unmanaged files exist", r_res.stderr)
            m_after = json.loads((d_mesh / "m2_03b_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(m_after["status"], "failed_validation")
            self.assertFalse(m_after["resumed_from_cache"])
            self.assertIsNone(m_after["g4_evaluation"])
            self.assertIsNone(m_after["visuals"])
            self.assertEqual(set(m_after.get("unmanaged_files_detected", [])), set(marker_rels))
            self.assertGreater(len(m_after.get("pending_steps", [])), 0)

            # Verify exact relative paths AND SHA-256 hashes of ALL 3 markers before vs after!
            after_hashes = {}
            for rel in marker_rels:
                fp = d_mesh / rel
                self.assertTrue(fp.is_file(), f"Unmanaged marker lost: {rel}")
                after_hashes[rel] = hashlib.sha256(fp.read_bytes()).hexdigest()
            self.assertEqual(before_hashes, after_hashes)

            # 3. Subsequent `--verify-godot-only` STILL MUST NOT accept broken bundle!
            r_v2 = self._run_verify_cli(d_mesh)
            self.assertNotEqual(r_v2.returncode, 0)
            self.assertEqual(json.loads((d_mesh / "m2_03b_manifest.json").read_text(encoding="utf-8"))["status"], "failed_validation")

    def test_g5_cli_fix5_g505_verify_then_resume_and_g506_legacy_inventory(self) -> None:
        if not (ACTIVE_RUN_DIR / "m2_03b_manifest.json").is_file():
            self.skipTest("M2-03B fix5 run not present yet.")
        markers = (
            "godot_g4/review/note.txt",
            "godot_fix1_reg/poses_39/artist.txt",
            "godot_ref_margin/personal.txt",
        )
        with tempfile.TemporaryDirectory() as td:
            # G5-05 (`verify_then_resume`): create 3 markers under Godot dirs -> verify cleanly -> confirm NOT claimed ->
            # corrupt meshes.json -> resume -> ALL 3 markers keep exact paths & SHA-256 and verdict is NOT passed!
            d5 = Path(td) / "g505_verify_then_resume"
            shutil.copytree(ACTIVE_RUN_DIR, d5)
            before5 = {}
            for rel in markers:
                fp = d5 / rel
                fp.parent.mkdir(parents=True, exist_ok=True)
                fp.write_text(f"QA marker {rel}", encoding="utf-8")
                before5[rel] = hashlib.sha256(fp.read_bytes()).hexdigest()

            r_ver = self._run_verify_cli(d5)
            self.assertEqual(r_ver.returncode, 0, r_ver.stderr)
            m_ver = json.loads((d5 / "m2_03b_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(m_ver["status"], "completed_godot_verified")
            owned_ver = set(m_ver.get("managed_prepare_files", [])) | set(m_ver.get("managed_verify_files", []))
            self.assertEqual(sorted(owned_ver.intersection(markers)), [], "Verify MUST NOT claim unmanaged files under Godot dirs!")
            self.assertEqual({rel: hashlib.sha256((d5 / rel).read_bytes()).hexdigest() for rel in markers}, before5)

            (d5 / "bundle/meshes.json").write_text("{}", encoding="utf-8")
            r_res = self._run_resume_cli(d5)
            self.assertNotEqual(r_res.returncode, 0, "Resume MUST safe-stop when unmanaged files exist under Godot dirs!")
            m_res = json.loads((d5 / "m2_03b_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(m_res["status"], "failed_validation")
            self.assertIsNone(m_res["g4_evaluation"])
            self.assertEqual({rel: hashlib.sha256((d5 / rel).read_bytes()).hexdigest() for rel in markers}, before5)

            # G5-06 (`legacy_inventory`): poisoned legacy manifest wrongly claims all 3 markers ->
            # corrupt meshes.json -> resume -> MUST NOT delete or overwrite any marker & MUST scrub/fail verdict!
            d6 = Path(td) / "g506_legacy_inventory"
            shutil.copytree(ACTIVE_RUN_DIR, d6)
            before6 = {}
            for rel in markers:
                fp = d6 / rel
                fp.parent.mkdir(parents=True, exist_ok=True)
                fp.write_text(f"QA legacy marker {rel}", encoding="utf-8")
                before6[rel] = hashlib.sha256(fp.read_bytes()).hexdigest()

            mp6 = d6 / "m2_03b_manifest.json"
            doc6 = json.loads(mp6.read_text(encoding="utf-8"))
            doc6["managed_verify_files"] = sorted(set(doc6["managed_verify_files"]) | set(markers))
            mp6.write_text(json.dumps(doc6), encoding="utf-8")
            (d6 / "bundle/meshes.json").write_text("{}", encoding="utf-8")

            r_leg = self._run_resume_cli(d6)
            self.assertNotEqual(r_leg.returncode, 0, "Resume MUST ignore legacy claim of non-contract files and safe-stop!")
            m_leg = json.loads(mp6.read_text(encoding="utf-8"))
            self.assertEqual(m_leg["status"], "failed_validation")
            self.assertIsNone(m_leg["g4_evaluation"])
            owned_leg = set(m_leg.get("managed_prepare_files", [])) | set(m_leg.get("managed_verify_files", []))
            self.assertEqual(sorted(owned_leg.intersection(markers)), [], "Legacy mistaken claims MUST be scrubbed!")
            self.assertEqual({rel: hashlib.sha256((d6 / rel).read_bytes()).hexdigest() for rel in markers}, before6)

    def test_g5_cli_fix3_bad_bundle_meshes_empty_and_structural_mesh_checks(self) -> None:
        if not (ACTIVE_RUN_DIR / "m2_03b_manifest.json").is_file():
            self.skipTest("M2-03B fix3 run not present yet.")
        with tempfile.TemporaryDirectory() as td:
            # 1. Direct `--verify-godot-only` with `bundle/meshes.json == {}` MUST FAIL!
            d_dir = Path(td) / "bad_bundle_direct"
            shutil.copytree(ACTIVE_RUN_DIR, d_dir)
            (d_dir / "bundle/meshes.json").write_text("{}", encoding="utf-8")

            r_v = self._run_verify_cli(d_dir)
            self.assertNotEqual(r_v.returncode, 0, "CLI MUST reject empty bundle/meshes.json on verify!")
            self.assertIn("bundle/meshes.json", r_v.stderr)
            self.assertIn("invalid_meshes_json:bundle/meshes.json:missing_or_empty_meshes", r_v.stderr)
            m_v = json.loads((d_dir / "m2_03b_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(m_v["status"], "failed_validation")

            # 2. `--resume` then `--verify-godot-only` with `bundle/meshes.json == {}`:
            #    MUST NOT reuse broken cache, MUST rebuild fresh bundle, clear stale renders,
            #    set `prepared_awaiting_godot`, and require fresh Godot renders before verify can pass!
            d_res = Path(td) / "bad_bundle_resume"
            shutil.copytree(ACTIVE_RUN_DIR, d_res)
            (d_res / "bundle/meshes.json").write_text("{}", encoding="utf-8")

            r_r = self._run_resume_cli(d_res)
            self.assertEqual(r_r.returncode, 0, r_r.stderr)
            m_r = json.loads((d_res / "m2_03b_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(m_r["status"], "prepared_awaiting_godot")
            self.assertFalse(m_r["resumed_from_cache"], "Resume MUST NOT reuse broken meshes.json cache!")
            self.assertIsNone(m_r["g4_evaluation"])
            self.assertTrue(any("invalid_meshes_json:bundle/meshes.json" in e for e in m_r["cache_invalidated_reasons"]))
            self.assertTrue(validate_bundle_inputs_on_disk(d_res, m_r)["valid"])
            self.assertFalse((d_res / "godot_g4").exists(), "Stale Godot renders must be cleared on bundle rebuild!")

            r_v2 = self._run_verify_cli(d_res)
            self.assertNotEqual(r_v2.returncode, 0, "Verify MUST fail after bundle rebuild until fresh Godot renders exist!")
            self.assertEqual(json.loads((d_res / "m2_03b_manifest.json").read_text(encoding="utf-8"))["status"], "failed_validation")

            # 3. Structural mesh check catches unknown bone reference & missing texture even independent of hardcoded counts!
            d_bone = Path(td) / "bad_bone_ref"
            shutil.copytree(ACTIVE_RUN_DIR, d_bone)
            mp = d_bone / "bundle/meshes.json"
            mdoc = json.loads(mp.read_text(encoding="utf-8"))
            first_k = next(iter(mdoc["meshes"]))
            mdoc["meshes"][first_k]["attach_bone"] = "nonexistent_bone_xyz"
            mdoc["meshes"][first_k]["texture"] = "layers/does_not_exist.png"
            mp.write_text(json.dumps(mdoc), encoding="utf-8")
            m_bone = json.loads((d_bone / "m2_03b_manifest.json").read_text(encoding="utf-8"))
            ba = validate_bundle_inputs_on_disk(d_bone, m_bone)
            self.assertFalse(ba["valid"])
            self.assertTrue(any("invalid_mesh_attach_bone" in e for e in ba["errors"]))
            self.assertTrue(any("layers/does_not_exist.png" in e for e in ba["errors"]))

    def test_g5_cli_fix3_foreign_dir_and_unmanaged_marker_preservation(self) -> None:
        if not (ACTIVE_RUN_DIR / "m2_03b_manifest.json").is_file():
            self.skipTest("M2-03B fix3 run not present yet.")
        with tempfile.TemporaryDirectory() as td:
            # 1. Foreign directory without manifest + marker file -> CLI `--resume` MUST reject & preserve marker!
            d_foreign = Path(td) / "foreign_dir"
            d_foreign.mkdir()
            marker1 = d_foreign / "keep_me_marker.txt"
            marker1.write_text("do_not_delete_foreign", encoding="utf-8")

            r1 = self._run_resume_cli(d_foreign)
            self.assertNotEqual(r1.returncode, 0, "CLI MUST refuse to resume directory missing manifest!")
            self.assertIn("missing m2_03b_manifest.json", r1.stderr)
            self.assertTrue(marker1.is_file())
            self.assertEqual(marker1.read_text(encoding="utf-8"), "do_not_delete_foreign")

            # 2. Directory with corrupt manifest + marker file -> CLI `--resume` MUST reject & preserve BOTH!
            d_corrupt = Path(td) / "corrupt_manifest_dir"
            d_corrupt.mkdir()
            marker2 = d_corrupt / "keep_me_marker.txt"
            marker2.write_text("do_not_delete_corrupt", encoding="utf-8")
            (d_corrupt / "m2_03b_manifest.json").write_text("{broken json", encoding="utf-8")

            r2 = self._run_resume_cli(d_corrupt)
            self.assertNotEqual(r2.returncode, 0, "CLI MUST refuse to resume directory with corrupt manifest!")
            self.assertIn("corrupt m2_03b_manifest.json", r2.stderr)
            self.assertTrue(marker2.is_file())
            self.assertEqual(marker2.read_text(encoding="utf-8"), "do_not_delete_corrupt")

            # 3. Directory with foreign JSON manifest + marker file -> CLI `--resume` MUST reject & preserve marker!
            d_other = Path(td) / "other_tool_dir"
            d_other.mkdir()
            marker3 = d_other / "keep_me_marker.txt"
            marker3.write_text("do_not_delete_other", encoding="utf-8")
            (d_other / "m2_03b_manifest.json").write_text(json.dumps({"version": "other_pipeline_v1"}), encoding="utf-8")

            r3 = self._run_resume_cli(d_other)
            self.assertNotEqual(r3.returncode, 0, "CLI MUST refuse to resume foreign manifest!")
            self.assertIn("foreign directory", r3.stderr)
            self.assertTrue(marker3.is_file())
            self.assertEqual(marker3.read_text(encoding="utf-8"), "do_not_delete_other")

            # 4. Recognized M2-03B run with extra unmanaged marker file & subdir + invalid cache ->
            #    SAFE-STOPS without deleting any unmanaged file and clears stale verdict!
            d_managed = Path(td) / "managed_with_marker"
            shutil.copytree(ACTIVE_RUN_DIR, d_managed)
            marker4 = d_managed / "user_marker.txt"
            marker4.write_text("preserve_on_rebuild", encoding="utf-8")
            sub_dir = d_managed / "user_notes"
            sub_dir.mkdir()
            sub_file = sub_dir / "note.txt"
            sub_file.write_text("preserve_nested", encoding="utf-8")
            (d_managed / "bundle/meshes.json").write_text("{}", encoding="utf-8")

            r4 = self._run_resume_cli(d_managed)
            self.assertNotEqual(r4.returncode, 0, "Resume MUST safe-stop when unmanaged files exist with invalid cache!")
            self.assertTrue(marker4.is_file(), "Unmanaged marker file MUST be preserved!")
            self.assertEqual(marker4.read_text(encoding="utf-8"), "preserve_on_rebuild")
            self.assertTrue(sub_file.is_file(), "Unmanaged nested user file MUST be preserved!")
            self.assertEqual(sub_file.read_text(encoding="utf-8"), "preserve_nested")
            m4_after = json.loads((d_managed / "m2_03b_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(m4_after["status"], "failed_validation")
            self.assertIsNone(m4_after["g4_evaluation"])

    def test_workspace_m2_03b_fix5_manifest_g1_g5_and_tables_if_present(self) -> None:
        m_path = ACTIVE_RUN_DIR / "m2_03b_manifest.json"
        if not m_path.is_file():
            self.skipTest("M2-03B fix5 manifest not present yet.")
        m = json.loads(m_path.read_text(encoding="utf-8"))
        self.assertEqual(m["status"], "completed_godot_verified")
        self.assertTrue(m["protected_integrity"]["all_protected_files_unchanged"])
        self.assertTrue(m["on_disk_audit"]["valid"])
        self.assertEqual(len(m.get("managed_prepare_files", [])), 420)
        self.assertEqual(len(m.get("managed_verify_files", [])), 142)
        self.assertEqual(m["on_disk_audit"]["prepare_audit"]["graphs_checked"], 9)
        self.assertEqual(m["on_disk_audit"]["prepare_audit"]["g3_checked"], 9)
        self.assertEqual(m["on_disk_audit"]["prepare_audit"]["reveals_checked"], 4)
        self.assertTrue(m["on_disk_audit"]["prepare_audit"]["config_sha256_verified"])
        self.assertTrue(m["on_disk_audit"]["prepare_audit"]["bundle_lock_sha256_verified"])
        self.assertGreater(m["on_disk_audit"]["prepare_audit"]["bundle_files_verified"], 50)
        self.assertGreater(m["on_disk_audit"]["prepare_audit"]["bundle_meshes_verified"], 0)
        self.assertEqual(m["on_disk_audit"]["godot_images_audit"]["images_checked"], 132)
        self.assertTrue(validate_m2_03b_complete(m, protected_ok=True, require_on_disk_audit=True)["valid"])

        # G1: all 9 graphs valid & populated with validated repairs/checks links!
        self.assertEqual(set(m["g1_part_graphs"].keys()), set(REQUIRED_G1_GRAPHS))
        for gk, gv in m["g1_part_graphs"].items():
            self.assertTrue(gv["valid"])
            self.assertTrue(gv["unknown_fields_roundtrip_ok"])
            g_dir = m_path.parent / "part_graphs" / (f"synthetic/{gk}" if gk.startswith("synthetic_") else gk)
            g_doc = json.loads((g_dir / "part_graph.json").read_text(encoding="utf-8"))
            self.assertTrue(validate_part_graph(g_dir, g_doc)["valid"], f"Graph {gk} invalid!")
            self.assertGreaterEqual(len(g_doc["checks"]), 1, f"Graph {gk} missing checks links!")
            if gk not in ("real_armor", "real_spear"):
                self.assertGreaterEqual(len(g_doc["repairs"]), 1, f"Graph {gk} missing repairs links!")
        self.assertTrue(m["g1_part_graphs"]["synthetic_object"]["skeleton_free"])
        for inv_k in ("front_fix1", "synthetic_creature", "synthetic_object", "synthetic_environment"):
            inv = m["g1_part_graphs"][inv_k]["id_and_order_invariance"]
            self.assertTrue(inv["passed"])
            self.assertEqual(inv["reconstructed_mask_diff_px"], 0)
            self.assertEqual(inv["reconstructed_rgba_diff_px"], 0)
            self.assertEqual(inv["all_parts_mapped_mask_diff_px"], 0)

        # G2: exact 0 px conservation at rest on A, B, AND C + real adjacent-layer shift on armor/spear!
        g4 = m["g4_evaluation"]
        self.assertEqual(g4["rest_A_off_vs_fix1_diff_px"], 0)
        self.assertEqual(g4["rest_B_on_vs_fix1_diff_px"], 0)
        self.assertEqual(g4["rest_C_on_vs_fix1_diff_px"], 0)
        self.assertEqual(set(m["accessory_protection"].keys()), set(REQUIRED_ACCESSORY_CASES))
        for av in m["accessory_protection"].values():
            self.assertTrue(av["passed"])
            self.assertGreater(av["adjacent_layer_displaced_px"], 0)
            self.assertEqual(av["protected_owner_diff_px"], 0)
            self.assertEqual(av["protected_rgba_diff_px"], 0)
            self.assertEqual(av["rigid_span_diff_px"], 0.0)

        # G3: all 9 locked independent-occluder cases have H ^ allowed > 0 and pass!
        self.assertEqual(set(m["g3_synthetic_and_real_cuts"].keys()), set(REQUIRED_G3_CASES))
        for ck, cv in m["g3_synthetic_and_real_cuts"].items():
            self.assertGreater(cv["denominator_H_px"], 0, ck)
            self.assertGreater(cv["H_xor_allowed_px"], 0, ck)
            self.assertEqual(cv["status"], "pass", ck)

        # G4: per-side visible opaque cuff vertices on weighted (PASS) and rigid negative (FAIL)!
        ws = g4["weighted_three_phase_validation"]["summary"]
        rs = g4["rigid_boot_negative_validation"]["summary"]
        for side in ("left", "right"):
            self.assertGreaterEqual(ws[side]["opaque_cuff_vertex_count"], 3)
            self.assertLessEqual(ws[side]["stance_max_opaque_cuff_err_px"], 2.0)
            self.assertGreater(rs[side]["stance_max_opaque_cuff_err_px"], 2.0)
        self.assertTrue(g4["rigid_boot_negative_proved_fail"])
        self.assertTrue(g4["cuff_worst_triplet_present"])

        # Real hidden-layer & 6-pose movement reveal reduction
        self.assertEqual(set(g4["real_reveal_metrics"].keys()), set(REQUIRED_REAL_REVEAL_KEYS))
        self.assertEqual(set(g4["movement_reveal_metrics"].keys()), set(REQUIRED_MOVEMENT_REVEAL_POSES))
        self.assertTrue(g4["real_reveal_reduction_ok"])
        self.assertTrue(g4["movement_reveal_non_regressed"])
        self.assertLess(g4["movement_reveal_summary"]["B_total_missing_px"], g4["movement_reveal_summary"]["A_total_missing_px"])
        self.assertLessEqual(g4["movement_reveal_summary"]["B_worst_missing_px"], g4["movement_reveal_summary"]["A_worst_missing_px"])
        self.assertTrue(g4["fix1_regression_all_passed"])
        self.assertTrue(g4["larger_ref_frame_check"]["all_zero_outside_expanded"])

        # Auto-generated tables match verbatim
        saved_md = (m_path.parent / "m2_03b_tables.md").read_text(encoding="utf-8")
        regen_md = generate_m2_03b_markdown_tables(m)
        self.assertEqual(regen_md, saved_md)


if __name__ == "__main__":
    unittest.main()
