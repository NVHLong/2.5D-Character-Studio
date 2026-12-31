"""Unit, error-injection, and workspace audit tests for M2-02 front rig polish."""

from __future__ import annotations

import copy
import json
import unittest
from pathlib import Path

from processing.m2_01_rig import (
    DEFAULT_FRONT_M1_META,
    DEFAULT_MV05_MANIFEST,
    ROOT,
    build_front_rig_spec,
    load_front_19_layers_and_patches,
)
from processing.m2_02_rig_polish import (
    DEFAULT_CODEX_SWEEP_POSES,
    DEFAULT_M2_01_MANIFEST,
    EXPECTED_M2_01_MANIFEST_SHA256,
    build_joint_seam_patches,
    build_m2_02_meshes_and_weights,
    build_m2_02_pose_suite,
    canonical_to_expanded_xy,
    classify_and_assign_residual,
    compute_expanded_viewport_spec,
    expanded_to_canonical_xy,
    generate_m2_02_markdown_tables,
    validate_m2_02_viewport_and_bundle,
    verify_m2_02_inputs,
)


class TestM202RigPolish(unittest.TestCase):
    def _build_real_components(self):
        if not (DEFAULT_FRONT_M1_META.is_file() and DEFAULT_MV05_MANIFEST.is_file() and DEFAULT_M2_01_MANIFEST.is_file()):
            self.skipTest("Required M1/MV-05/M2-01 inputs missing.")
        src = verify_m2_02_inputs(DEFAULT_FRONT_M1_META, DEFAULT_MV05_MANIFEST, DEFAULT_M2_01_MANIFEST, DEFAULT_CODEX_SWEEP_POSES)
        b = load_front_19_layers_and_patches(src)
        res = classify_and_assign_residual(b["layers_19"], b["residual"], b["reassembled"])
        jp = build_joint_seam_patches(res["layers_19_assigned"])
        rig = build_front_rig_spec(b)
        meshes, wa = build_m2_02_meshes_and_weights(rig, res["layers_19_assigned"], res["residual_uncertain"], b["patches"], jp["patches"])
        poses = build_m2_02_pose_suite()
        sweep = json.loads(DEFAULT_CODEX_SWEEP_POSES.read_text(encoding="utf-8"))["poses"]
        vp = compute_expanded_viewport_spec(rig, meshes, poses + sweep, safety_margin_px=24)
        return src, b, res, jp, rig, meshes, wa, vp

    def test_residual_lossless_and_two_way_viewport_roundtrip(self) -> None:
        _, _, res, _, rig, meshes, wa, vp = self._build_real_components()
        st = res["stats"]
        self.assertEqual(st["lost_pixels"], 0)
        self.assertEqual(st["duplicate_pixels"], 0)
        self.assertEqual(st["recombined_rgba_diff_px"], 0)
        self.assertEqual(st["assigned_to_moving_layers_px"] + st["residual_uncertain_px"], st["orig_residual_px"])
        self.assertGreater(st["assigned_to_moving_layers_px"], 200)
        self.assertGreater(st["residual_uncertain_px"], 50)

        # Two-way coordinate roundtrip & valid bundle
        for pt in [(0.0, 0.0), (349.0, 887.0), (245.0, 203.0)]:
            rt = expanded_to_canonical_xy(canonical_to_expanded_xy(pt, vp), vp)
            self.assertAlmostEqual(rt[0], pt[0], places=6)
            self.assertAlmostEqual(rt[1], pt[1], places=6)

        val = validate_m2_02_viewport_and_bundle(rig, meshes, vp, st, wa)
        self.assertTrue(val["valid"], f"Unexpected validation errors: {val['errors']}")

    def test_validator_catches_bad_offset_too_small_frame_open_seam_lossy_residual_and_weight_regression(self) -> None:
        _, _, res, _, rig, meshes, wa, vp = self._build_real_components()
        st = res["stats"]

        # 1. Wrong viewport offset vs crop rect
        bad_off = copy.deepcopy(vp)
        bad_off["rig_origin_offset_px"] = [vp["rig_origin_offset_px"][0] + 15, vp["rig_origin_offset_px"][1]]
        v1 = validate_m2_02_viewport_and_bundle(rig, meshes, bad_off, st, wa)
        self.assertFalse(v1["valid"])
        self.assertIn("viewport_offset_crop_mismatch", v1["errors"])

        # 2. Frame too small (clips deformed mesh)
        too_small = copy.deepcopy(vp)
        too_small["expanded_canvas_px"] = [349, 887]
        too_small["rig_origin_offset_px"] = [0, 0]
        too_small["canonical_crop_rect_in_expanded"] = [0, 0, 349, 887]
        v2 = validate_m2_02_viewport_and_bundle(rig, meshes, too_small, st, wa)
        self.assertFalse(v2["valid"])
        self.assertIn("viewport_too_small_clips_deformed_mesh", v2["errors"])

        # 3. Open seam weight discontinuity regression
        bad_seam = copy.deepcopy(wa)
        bad_seam["seam_weight_jump_m2_02_after"]["left_elbow"] = 0.35
        v3 = validate_m2_02_viewport_and_bundle(rig, meshes, vp, st, bad_seam)
        self.assertFalse(v3["valid"])
        self.assertTrue(any("seam_weight_discontinuity:left_elbow" in e for e in v3["errors"]))

        # 4. Bracer rigidity regression (hand weight leaking onto leather bracer)
        bad_bracer = copy.deepcopy(wa)
        bad_bracer["seam_weight_jump_m2_02_after"]["left_wrist_bracer_max_non_forearm_weight"] = 0.25
        v4 = validate_m2_02_viewport_and_bundle(rig, meshes, vp, st, bad_bracer)
        self.assertFalse(v4["valid"])
        self.assertTrue(any("bracer_rigidity_regression" in e for e in v4["errors"]))

        # 5. Lost / duplicated residual pixels
        bad_res = copy.deepcopy(st)
        bad_res["lost_pixels"] = 3
        v5 = validate_m2_02_viewport_and_bundle(rig, meshes, vp, bad_res, wa)
        self.assertFalse(v5["valid"])
        self.assertIn("lossy_residual_assignment", v5["errors"])

    def test_workspace_m2_02_manifest_godot_ref_sweep_and_tables_if_present(self) -> None:
        m_path = ROOT / "runs/m2-02/20261230-m2-02-final/run_1/m2_02_manifest.json"
        if not m_path.is_file():
            self.skipTest("M2-02 final manifest not present yet.")
        m = json.loads(m_path.read_text(encoding="utf-8"))
        self.assertEqual(m["status"], "completed_godot_verified")
        self.assertEqual(m["inputs"]["m2_01_manifest_sha256"], EXPECTED_M2_01_MANIFEST_SHA256)
        self.assertTrue(m["protected_integrity"]["all_protected_files_unchanged"])

        ev = m["evaluation"]
        self.assertTrue(ev["cross_variant_rest_0deg_diff"]["zero_patch_leak_at_rest_verified"])
        self.assertTrue(ev["larger_ref_frame_check"]["all_zero_outside_expanded"])
        max_ndc_diff = max(
            v["inner_crop_vs_expanded_diff_px"] for v in ev["larger_ref_frame_check"]["poses"].values()
        )
        self.assertLessEqual(max_ndc_diff, 10)

        for vid in ("A_split", "B_full", "B_axilla_C_rear_hem"):
            vd = ev["variants"][vid]
            ri, rh = vd["rest_integrity"], vd["rig_health"]
            self.assertEqual(ri["godot_opaque_diff_vs_raw_px"], 0)
            self.assertEqual(ri["godot_diff_vs_subviewport_ref_px"], 0)
            self.assertEqual(ri["rest_pixels_outside_canonical_crop_px"], 0)
            self.assertEqual(ri["drift_after_cycle_rgba_px"], 0)
            self.assertEqual(rh["total_flipped_triangles"], 0)
            self.assertEqual(rh["total_degenerate_triangles"], 0)
            self.assertEqual(rh["total_unbound_vertices"], 0)
            self.assertEqual(rh["total_double_transform_meshes"], 0)
            self.assertTrue(rh["all_child_follows_parent_ok"])
            self.assertTrue(rh["all_opposite_side_still_ok"])

        # Verify elbow, wrist, knee gaps dropped cleanly vs M2-01 on B_axilla_C_rear_hem!
        bc_gs = ev["variants"]["B_axilla_C_rear_hem"]["joint_group_summary"]
        for gn in ("elbow", "wrist", "knee"):
            self.assertLess(bc_gs[gn]["m2_02_matching_poses_sum_after"], bc_gs[gn]["m2_01_matching_poses_sum_before"])

        # Verify Codex 25-frame sweep symmetry & zero drift
        for vid in ("B_full", "B_axilla_C_rear_hem"):
            sw = ev["codex_sweep"][vid]
            self.assertEqual(sw["symmetric_11_pair_max_diff_px"], 0)
            self.assertEqual(sw["peak_vs_dual_arm_combo_diff_px"], 0)
            self.assertEqual(sw["return_to_rest_diff_px"], 0)
            self.assertEqual(sw["max_expanded_border_clip_px"], 0)

        saved_md = (m_path.parent / "m2_02_tables.md").read_text(encoding="utf-8")
        regen_md = generate_m2_02_markdown_tables(m)
        self.assertEqual(regen_md, saved_md)


if __name__ == "__main__":
    unittest.main()
