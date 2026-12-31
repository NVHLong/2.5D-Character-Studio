"""Unit, negative fault-injection, fail-closed CLI, and workspace audit tests for M2-03 AnimationPlayer."""

from __future__ import annotations

import copy
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from processing.m2_01_rig import ROOT
from processing.m2_03_anim import (
    DEFAULT_M2_02_MANIFEST,
    EXPECTED_M2_02_MANIFEST_SHA256,
    REQUIRED_CLIP_NAMES,
    REQUIRED_TRANSITION_NAMES,
    UNIFIED_21_TRACKS,
    _build_negative_clip_specs,
    build_m2_03_clip_specs,
    generate_m2_03_markdown_tables,
    validate_animation_specs,
    validate_m2_03_complete_evaluation,
    validate_runtime_animation_report,
    verify_m2_03_inputs,
)


def _make_good_runtime_report() -> dict:
    good_fps = {
        "loops_completed": 10,
        "max_loop1_vs_loop10_bone_drift_px": 0.0,
        "max_foot_slip_px": 0.2,
        "total_flipped_triangles": 0,
        "total_degenerate_triangles": 0,
        "total_unbound_vertices": 0,
        "total_double_transform_meshes": 0,
        "seam_vel_signed_4pt_deg_s": [6.13, 7.71, 9.21, 10.62],
        "seam_vel_right_shin_4pt_deg_s": [10.68, 9.26, 7.75, 6.17],
        "loop_seam_velocity_smooth_ok": True,
    }
    good_trans_30 = {
        "fps": 30,
        "total_frames": 108,
        "step_trace_count": 109,
        "max_bone_step_px": 4.2,
        "worst_bone": "left_hand",
        "return_window_max_step_px": 2.1,
        "return_window_worst_bone": "right_hand",
        "max_foot_slip_px": 0.15,
        "total_flipped_triangles": 0,
        "total_degenerate_triangles": 0,
        "total_unbound_vertices": 0,
        "total_double_transform_meshes": 0,
    }
    good_trans_60 = {
        "fps": 60,
        "total_frames": 216,
        "step_trace_count": 217,
        "max_bone_step_px": 2.1,
        "worst_bone": "left_hand",
        "return_window_max_step_px": 1.05,
        "return_window_worst_bone": "right_hand",
        "max_foot_slip_px": 0.15,
        "total_flipped_triangles": 0,
        "total_degenerate_triangles": 0,
        "total_unbound_vertices": 0,
        "total_double_transform_meshes": 0,
    }
    return {
        "library_reloaded_from_disk_ok": True,
        "clips": {
            cn: {
                "fps_30": copy.deepcopy(good_fps),
                "fps_60": copy.deepcopy(good_fps),
                "play_vs_seek_max_bone_diff_px": 0.0,
                "fps30_vs_fps60_max_bone_diff_px": 0.0,
            }
            for cn in REQUIRED_CLIP_NAMES
        },
        "transitions": {
            tn: {
                "blend_sec": 0.25,
                "total_frames": 108,
                "max_bone_step_px": 4.2,
                "max_foot_slip_px": 0.15,
                "total_flipped_triangles": 0,
                "total_degenerate_triangles": 0,
                "total_unbound_vertices": 0,
                "total_double_transform_meshes": 0,
                "fps_30": copy.deepcopy(good_trans_30),
                "fps_60": copy.deepcopy(good_trans_60),
            }
            for tn in REQUIRED_TRANSITION_NAMES
        },
    }


def _make_good_eval_doc() -> dict:
    return {
        "library_reloaded_from_disk_ok": True,
        "manual_reset_diff_vs_m2_02_px": 0,
        "runtime_validation": {"valid": True, "errors": []},
        "clips": {
            cn: {
                "loop1_vs_loop10_rgba_diff_px": 0,
                "play_vs_seek_rgba_diff_px": 0,
                "fps30_vs_fps60_rgba_diff_px": 0,
                "max_expanded_border_clip_px": 0,
                "captured_loop_frame_count": 25,
                "planted_boots_protected_leak_px": 0,
            }
            for cn in REQUIRED_CLIP_NAMES
        },
        "transitions": {
            tn: {
                "max_expanded_border_clip_px": 0,
                "total_flipped": 0,
                "total_degen": 0,
                "max_foot_slip_px": 0.15,
                "fps_30": {"captured_pngs": 37, "worst_triplet_present": True},
                "fps_60": {"captured_pngs": 37, "worst_triplet_present": True},
            }
            for tn in REQUIRED_TRANSITION_NAMES
        },
        "larger_ref_frame_check": {"all_zero_outside_expanded": True},
        "negative_checks": {"all_caught": True},
        "m2_02_live_regression": {"all_passed": True, "errors": []},
        "live_motion_quality": {"all_passed": True, "errors": []},
    }


class TestM203AnimationPlayer(unittest.TestCase):
    def _load_real_rig_and_clips(self):
        if not DEFAULT_M2_02_MANIFEST.is_file():
            self.skipTest("M2-02 manifest missing.")
        src = verify_m2_03_inputs(DEFAULT_M2_02_MANIFEST)
        rig = json.loads((Path(src["m2_02_bundle_dir"]) / "rig_spec.json").read_text(encoding="utf-8"))
        clips = build_m2_03_clip_specs(rig)
        return rig, clips

    def test_valid_clip_specs_have_unified_21_tracks_and_all_negative_faults_caught(self) -> None:
        rig, clips = self._load_real_rig_and_clips()
        val_ok = validate_animation_specs(clips, rig)
        self.assertTrue(val_ok["valid"], f"Unexpected spec errors: {val_ok['errors']}")

        # All 3 clips MUST carry the exact same 21 unified tracks so crossfade never snaps
        for cname in REQUIRED_CLIP_NAMES:
            pairs = [(t["bone_id"], t["property"]) for t in clips["clips"][cname]["tracks"]]
            self.assertEqual(tuple(pairs), UNIFIED_21_TRACKS)

        negs = _build_negative_clip_specs(clips)
        v_emp = validate_animation_specs(negs["neg_empty_clip"], rig)
        self.assertFalse(v_emp["valid"])
        self.assertTrue(any("empty_clip:idle" in e for e in v_emp["errors"]))

        v_mis = validate_animation_specs(negs["neg_missing_track"], rig)
        self.assertFalse(v_mis["valid"])
        self.assertTrue(any("missing_required_track:arm_raise:left_hand" in e for e in v_mis["errors"]))

        v_bad = validate_animation_specs(negs["neg_invalid_bone_path"], rig)
        self.assertFalse(v_bad["valid"])
        self.assertTrue(any("invalid_bone_track_path:idle" in e for e in v_bad["errors"]))

        v_jmp = validate_animation_specs(negs["neg_loop_jump"], rig)
        self.assertFalse(v_jmp["valid"])
        self.assertTrue(any("loop_seam_rotation_jump:arm_raise" in e for e in v_jmp["errors"]))

        # Removing an inactive track from idle (missing unified crossfade track) MUST also fail!
        v_unif = copy.deepcopy(clips)
        v_unif["clips"]["idle"]["tracks"] = [
            t for t in v_unif["clips"]["idle"]["tracks"] if t["bone_id"] != "right_hand"
        ]
        r_unif = validate_animation_specs(v_unif, rig)
        self.assertFalse(r_unif["valid"])
        self.assertTrue(any("missing_unified_crossfade_track:idle:right_hand" in e for e in r_unif["errors"]))

    def test_runtime_validator_catches_all_clip_and_transition_faults_including_codex_fault2(self) -> None:
        good_rep = _make_good_runtime_report()
        self.assertTrue(validate_runtime_animation_report(good_rep)["valid"])

        # 1. 10-loop drift exceeded
        f1 = copy.deepcopy(good_rep)
        f1["clips"]["idle"]["fps_60"]["max_loop1_vs_loop10_bone_drift_px"] = 2.4
        r1 = validate_runtime_animation_report(f1)
        self.assertFalse(r1["valid"])
        self.assertTrue(any("loop_drift_exceeded" in e for e in r1["errors"]))

        # 2. Foot slip exceeded on clip
        f2 = copy.deepcopy(good_rep)
        f2["clips"]["weight_shift"]["fps_30"]["max_foot_slip_px"] = 4.2
        r2 = validate_runtime_animation_report(f2)
        self.assertFalse(r2["valid"])
        self.assertTrue(any("foot_slip_exceeded" in e for e in r2["errors"]))

        # 3. Play vs Seek mismatch
        f3 = copy.deepcopy(good_rep)
        f3["clips"]["arm_raise"]["play_vs_seek_max_bone_diff_px"] = 0.75
        r3 = validate_runtime_animation_report(f3)
        self.assertFalse(r3["valid"])
        self.assertTrue(any("play_vs_seek_bone_mismatch" in e for e in r3["errors"]))

        # 4. Mesh triangle flip on clip
        f4 = copy.deepcopy(good_rep)
        f4["clips"]["weight_shift"]["fps_60"]["total_flipped_triangles"] = 3
        r4 = validate_runtime_animation_report(f4)
        self.assertFalse(r4["valid"])
        self.assertTrue(any("mesh_triangle_violation" in e for e in r4["errors"]))

        # 5. Signed 4-point seam velocity spike (Codex old weight_shift +10.05 -> +41.41 deg/s!)
        f5 = copy.deepcopy(good_rep)
        f5["clips"]["weight_shift"]["fps_60"]["seam_vel_signed_4pt_deg_s"] = [10.05, 10.05, 41.41, 41.41]
        r5 = validate_runtime_animation_report(f5)
        self.assertFalse(r5["valid"])
        self.assertTrue(any("signed_seam_velocity_jump" in e for e in r5["errors"]))

        # 6. Exact Codex fault2: transition flipped_triangles=17, max_foot_slip_px=99.0!
        f6 = copy.deepcopy(good_rep)
        f6["transitions"]["idle_weight_idle"]["total_flipped_triangles"] = 17
        f6["transitions"]["idle_weight_idle"]["max_foot_slip_px"] = 99.0
        r6 = validate_runtime_animation_report(f6)
        self.assertFalse(r6["valid"])
        self.assertTrue(any("transition_mesh_triangle_violation:idle_weight_idle" in e for e in r6["errors"]))
        self.assertTrue(any("transition_foot_slip_exceeded:idle_weight_idle" in e for e in r6["errors"]))

        # 7. Transition right-hand snap (Codex old 8.49 px @60fps / 9.75 px @30fps)
        f7 = copy.deepcopy(good_rep)
        f7["transitions"]["idle_arm_idle"]["fps_60"]["return_window_max_step_px"] = 8.49
        r7 = validate_runtime_animation_report(f7)
        self.assertFalse(r7["valid"])
        self.assertTrue(any("transition_return_to_idle_snap:idle_arm_idle:fps_60" in e for e in r7["errors"]))

        # 8. Missing transitions section
        f8 = copy.deepcopy(good_rep)
        del f8["transitions"]
        r8 = validate_runtime_animation_report(f8)
        self.assertFalse(r8["valid"])
        self.assertTrue(any("missing_transitions_section" in e for e in r8["errors"]))

    def test_complete_evaluation_gate_rejects_every_acceptance_failure(self) -> None:
        good_ev = _make_good_eval_doc()
        self.assertTrue(validate_m2_03_complete_evaluation(good_ev, protected_files_unchanged=True)["valid"])

        # Protected files tampered
        r_prot = validate_m2_03_complete_evaluation(good_ev, protected_files_unchanged=False)
        self.assertFalse(r_prot["valid"])
        self.assertIn("protected_files_tampered", r_prot["errors"])

        # Manual reset mismatch
        e1 = copy.deepcopy(good_ev)
        e1["manual_reset_diff_vs_m2_02_px"] = 12
        self.assertFalse(validate_m2_03_complete_evaluation(e1, protected_files_unchanged=True)["valid"])

        # Clipped frame in clip or transition
        e2 = copy.deepcopy(good_ev)
        e2["clips"]["arm_raise"]["max_expanded_border_clip_px"] = 5
        self.assertFalse(validate_m2_03_complete_evaluation(e2, protected_files_unchanged=True)["valid"])

        e3 = copy.deepcopy(good_ev)
        e3["transitions"]["idle_arm_idle"]["max_expanded_border_clip_px"] = 3
        self.assertFalse(validate_m2_03_complete_evaluation(e3, protected_files_unchanged=True)["valid"])

        # Larger ref frame clipping
        e4 = copy.deepcopy(good_ev)
        e4["larger_ref_frame_check"]["all_zero_outside_expanded"] = False
        self.assertFalse(validate_m2_03_complete_evaluation(e4, protected_files_unchanged=True)["valid"])

        # Negative check failed
        e5 = copy.deepcopy(good_ev)
        e5["negative_checks"]["all_caught"] = False
        self.assertFalse(validate_m2_03_complete_evaluation(e5, protected_files_unchanged=True)["valid"])

        # Live M2-02 regression failed
        e6 = copy.deepcopy(good_ev)
        e6["m2_02_live_regression"]["all_passed"] = False
        self.assertFalse(validate_m2_03_complete_evaluation(e6, protected_files_unchanged=True)["valid"])

        # Live motion quality failed
        e7 = copy.deepcopy(good_ev)
        e7["live_motion_quality"]["all_passed"] = False
        self.assertFalse(validate_m2_03_complete_evaluation(e7, protected_files_unchanged=True)["valid"])

        # Missing transition worst triplet
        e8 = copy.deepcopy(good_ev)
        e8["transitions"]["idle_weight_idle"]["fps_60"]["worst_triplet_present"] = False
        self.assertFalse(validate_m2_03_complete_evaluation(e8, protected_files_unchanged=True)["valid"])

    def test_cli_verify_fails_closed_on_codex_fault2_and_missing_transition_pngs(self) -> None:
        src_run = ROOT / "runs/m2-03/20261230-m2-03-fix1/run_1"
        if not (src_run / "m2_03_manifest.json").is_file():
            self.skipTest("M2-03 fix1 run not present yet.")

        with tempfile.TemporaryDirectory() as td:
            # Case A: Codex fault2.py exact reproduction (total_flipped_triangles=17, max_foot_slip_px=99.0)
            copy_a = Path(td) / "fault2_run"
            shutil.copytree(src_run, copy_a)
            rep_p = copy_a / "godot_anim/anim_runtime_report.json"
            rep = json.loads(rep_p.read_text(encoding="utf-8"))
            rep["transitions"]["idle_weight_idle"]["total_flipped_triangles"] = 17
            rep["transitions"]["idle_weight_idle"]["max_foot_slip_px"] = 99.0
            rep_p.write_text(json.dumps(rep, indent=2), encoding="utf-8")

            proc_a = subprocess.run(
                [sys.executable, str(ROOT / "scripts/m2_03_anim_front.py"), "--out-dir", str(copy_a), "--verify-godot-only"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(proc_a.returncode, 0, "CLI must exit non-zero on fault2!")
            self.assertIn("transition_mesh_triangle_violation", proc_a.stderr)
            m_a = json.loads((copy_a / "m2_03_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(m_a["status"], "failed_validation")

            # Case B: Missing transition PNGs (MUST fail cleanly without IndexError & mark failed_validation!)
            copy_b = Path(td) / "missing_pngs_run"
            shutil.copytree(src_run, copy_b)
            for p in (copy_b / "godot_anim/transitions/idle_arm_idle/fps_30").glob("frame_*.png"):
                p.unlink()

            proc_b = subprocess.run(
                [sys.executable, str(ROOT / "scripts/m2_03_anim_front.py"), "--out-dir", str(copy_b), "--verify-godot-only"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(proc_b.returncode, 0, "CLI must exit non-zero on missing transition PNGs!")
            self.assertIn("missing_transition_pngs", proc_b.stderr)
            self.assertNotIn("IndexError", proc_b.stderr)
            m_b = json.loads((copy_b / "m2_03_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(m_b["status"], "failed_validation")

    def test_workspace_m2_03_fix1_manifest_10loops_transitions_regression_and_tables_if_present(self) -> None:
        m_path = ROOT / "runs/m2-03/20261230-m2-03-fix1/run_1/m2_03_manifest.json"
        if not m_path.is_file():
            self.skipTest("M2-03 fix1 manifest not present yet.")
        m = json.loads(m_path.read_text(encoding="utf-8"))
        self.assertEqual(m["status"], "completed_godot_verified")
        self.assertEqual(m["inputs"]["m2_02_manifest_sha256"], EXPECTED_M2_02_MANIFEST_SHA256)
        self.assertTrue(m["protected_integrity"]["all_protected_files_unchanged"])

        ev = m["evaluation"]
        self.assertTrue(ev["library_reloaded_from_disk_ok"])
        self.assertEqual(ev["manual_reset_diff_vs_m2_02_px"], 0)
        self.assertTrue(ev["runtime_validation"]["valid"])
        self.assertTrue(ev["larger_ref_frame_check"]["all_zero_outside_expanded"])
        self.assertTrue(ev["negative_checks"]["all_caught"])
        self.assertTrue(ev["m2_02_live_regression"]["all_passed"])
        self.assertTrue(ev["live_motion_quality"]["all_passed"])

        for cn in REQUIRED_CLIP_NAMES:
            c = ev["clips"][cn]
            self.assertGreaterEqual(c["loops_completed_30fps"], 10)
            self.assertGreaterEqual(c["loops_completed_60fps"], 10)
            self.assertEqual(c["loop1_vs_loop10_rgba_diff_px"], 0)
            self.assertEqual(c["play_vs_seek_rgba_diff_px"], 0)
            self.assertEqual(c["fps30_vs_fps60_rgba_diff_px"], 0)
            self.assertLessEqual(c["max_foot_slip_60fps_px"], 1.5)
            self.assertEqual(c["total_flipped_60fps"], 0)
            self.assertEqual(c["total_degen_60fps"], 0)
            self.assertEqual(c["max_expanded_border_clip_px"], 0)
            self.assertTrue(c["seam_velocity_smooth_ok"])

        for tn in REQUIRED_TRANSITION_NAMES:
            t = ev["transitions"][tn]
            self.assertEqual(t["total_flipped"], 0)
            self.assertEqual(t["total_degen"], 0)
            self.assertLessEqual(t["max_foot_slip_px"], 1.5)
            self.assertEqual(t["max_expanded_border_clip_px"], 0)
            self.assertLessEqual(t["fps_30"]["max_bone_step_px"], 6.5)
            self.assertLessEqual(t["fps_60"]["max_bone_step_px"], 3.5)
            self.assertLessEqual(t["fps_60"]["return_window_max_step_px"], 3.5)
            self.assertTrue(t["fps_30"]["worst_triplet_present"])
            self.assertTrue(t["fps_60"]["worst_triplet_present"])

        # Live M2-02 regression actually measured 39 poses + 25 sweep frames
        reg = ev["m2_02_live_regression"]
        self.assertEqual(reg["poses_39_measured_count"], 39)
        self.assertEqual(reg["sweep_25_measured_count"], 25)

        fr = ev["fringe_and_residual_audit"]
        self.assertEqual(fr["default_branch_diff_at_rest_0deg_px"], 0)
        self.assertLess(
            fr["moving_bright_inner_thigh_px_fringe_on_thigh_abduct"],
            fr["moving_bright_inner_thigh_px_default_thigh_abduct"],
        )

        saved_md = (m_path.parent / "m2_03_tables.md").read_text(encoding="utf-8")
        regen_md = generate_m2_03_markdown_tables(m)
        self.assertEqual(regen_md, saved_md)


if __name__ == "__main__":
    unittest.main()
