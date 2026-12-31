"""Unit, anti-leakage, permission-gate, and workspace audit tests for MV-05."""

from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from processing.mv05_multiview_recovery import (
    DEFAULT_APOSE_MV02_MANIFEST,
    DEFAULT_FRONT_M1_META,
    DEFAULT_MV04_MANIFEST,
    EXPECTED_MV04_MANIFEST_SHA256,
    ROOT,
    check_mv05_reference_permission,
    generate_mv05_markdown_tables,
    inpaint_patch_from_own_part,
    load_front_m1_target,
    split_rear_hem_from_hem,
    verify_mv05_inputs,
)


class TestMV05MultiviewRecovery(unittest.TestCase):
    def test_missing_or_wrong_mv04_source_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            with self.assertRaises(FileNotFoundError):
                verify_mv05_inputs(t / "missing.json", DEFAULT_FRONT_M1_META, DEFAULT_APOSE_MV02_MANIFEST)

            if DEFAULT_MV04_MANIFEST.is_file():
                with self.assertRaises(ValueError) as ctx:
                    verify_mv05_inputs(
                        DEFAULT_MV04_MANIFEST,
                        DEFAULT_FRONT_M1_META,
                        DEFAULT_APOSE_MV02_MANIFEST,
                        expected_mv04_sha256="0" * 64,
                    )
                self.assertIn("sha-256 mismatch", str(ctx.exception).lower())

    def test_permission_gate_enforces_shape_only_forbids_color_side_swap_and_bad_cells(self) -> None:
        if not DEFAULT_MV04_MANIFEST.is_file():
            self.skipTest("MV-04 fix2 manifest not present.")
        mv04 = json.loads(DEFAULT_MV04_MANIFEST.read_text(encoding="utf-8"))
        mv04_dir = DEFAULT_MV04_MANIFEST.parent

        # 1. Valid shape-only permission for frontal torso from left_side & rear_hem inner from back
        p_ax = check_mv05_reference_permission(
            mv04, mv04_dir,
            target_part="torso", target_body_side="center", target_surface="front_surface",
            source_view="left_side", source_part="torso",
        )
        self.assertTrue(p_ax["allowed_shape"])
        self.assertFalse(p_ax["allowed_color"])
        self.assertFalse(p_ax["allowed_pattern"])
        self.assertFalse(p_ax["fallback_to_single_image"])

        p_rh = check_mv05_reference_permission(
            mv04, mv04_dir,
            target_part="rear_hem", target_body_side="center", target_surface="inner_underside_surface",
            source_view="back", source_part="rear_hem",
        )
        self.assertTrue(p_rh["allowed_shape"])
        self.assertFalse(p_rh["allowed_color"])
        self.assertFalse(p_rh["allowed_pattern"])

        # 2. Requesting COLOR or PATTERN from lateral torso or back rear_hem MUST be forbidden!
        p_col_ax = check_mv05_reference_permission(
            mv04, mv04_dir,
            target_part="torso", target_body_side="center", target_surface="front_surface",
            source_view="left_side", source_part="torso", request_color=True,
        )
        self.assertFalse(p_col_ax["allowed_shape"])
        self.assertFalse(p_col_ax["allowed_color"])
        self.assertTrue(p_col_ax["fallback_to_single_image"])
        self.assertEqual(p_col_ax["reason_code"], "color_reference_forbidden_by_mv04")

        p_col_rh = check_mv05_reference_permission(
            mv04, mv04_dir,
            target_part="rear_hem", target_body_side="center", target_surface="inner_underside_surface",
            source_view="back", source_part="rear_hem", request_color=True,
        )
        self.assertFalse(p_col_rh["allowed_color"])
        self.assertEqual(p_col_rh["reason_code"], "color_reference_forbidden_by_mv04")

        p_pat_rh = check_mv05_reference_permission(
            mv04, mv04_dir,
            target_part="rear_hem", target_body_side="center", target_surface="inner_underside_surface",
            source_view="back", source_part="rear_hem", request_pattern=True,
        )
        self.assertFalse(p_pat_rh["allowed_pattern"])
        self.assertEqual(p_pat_rh["reason_code"], "pattern_reference_forbidden_by_mv04")

        # 3. Side swap blocked
        p_swap = check_mv05_reference_permission(
            mv04, mv04_dir,
            target_part="left_upper_arm", target_body_side="left", target_surface="front_surface",
            source_view="right_side", source_part="right_upper_arm",
        )
        self.assertFalse(p_swap["allowed_shape"])
        self.assertTrue(p_swap["fallback_to_single_image"])

        # 4. Occluded cell blocked
        p_occ = check_mv05_reference_permission(
            mv04, mv04_dir,
            target_part="left_upper_arm", target_body_side="left", target_surface="front_surface",
            source_view="right_side", source_part="left_upper_arm",
        )
        self.assertFalse(p_occ["allowed_shape"])
        self.assertTrue(p_occ["fallback_to_single_image"])

        # 5. Rejected / spatially mismatched cell or failed landmark consistency falls back to single image
        bad_sp = copy.deepcopy(mv04)
        bad_sp["part_view_matrix"]["matrix"]["rear_hem"]["back"]["spatial_audit"]["consistent"] = False
        p_bad_sp = check_mv05_reference_permission(
            bad_sp, mv04_dir,
            target_part="rear_hem", target_body_side="center", target_surface="inner_underside_surface",
            source_view="back", source_part="rear_hem",
        )
        self.assertFalse(p_bad_sp["allowed_shape"])
        self.assertEqual(p_bad_sp["reason_code"], "source_spatial_mismatch")

        bad_lm = copy.deepcopy(mv04)
        bad_lm["analysis"]["bidirectional_consistency"]["front_vs_back"]["status"] = "failed_threshold"
        p_bad_lm = check_mv05_reference_permission(
            bad_lm, mv04_dir,
            target_part="rear_hem", target_body_side="center", target_surface="inner_underside_surface",
            source_view="back", source_part="rear_hem",
        )
        self.assertFalse(p_bad_lm["allowed_shape"])
        self.assertIn("landmark_consistency", p_bad_lm["reason_code"])

    def test_inpaint_anti_leakage_and_strict_allowed_mask_invariants(self) -> None:
        # Synthetic textured cloth patch (dark teal-charcoal fabric)
        h, w = 80, 80
        part = np.zeros((h, w, 4), dtype=np.uint8)
        part[15:65, 10:45] = [55, 85, 90, 255]
        # Mask covers a strip [20:55, 38:52] overlapping BOTH visible part (x=38..44) and empty space (x=45..51)
        allowed = np.zeros((h, w), dtype=bool)
        allowed[20:55, 38:52] = True

        # Erase hidden holdout inside [20:55, 38:45] for anti-leakage check
        holdout = np.zeros((h, w), dtype=bool)
        holdout[20:55, 38:45] = True

        masked_a = part.copy()
        masked_a[holdout] = 0
        part_corrupt = part.copy()
        part_corrupt[holdout] = [255, 0, 255, 255]  # bright magenta GT corruption
        masked_b = part_corrupt.copy()
        masked_b[holdout] = 0

        res_a = inpaint_patch_from_own_part(masked_a, allowed)
        res_b = inpaint_patch_from_own_part(masked_b, allowed)

        # 1. Exact 0-byte GT leakage invariance
        self.assertTrue(np.array_equal(res_a["patch_rgba"], res_b["patch_rgba"]))

        # 2. Zero pixels written outside `allowed` mask
        patch_vis = res_a["patch_rgba"][:, :, 3] > 0
        self.assertEqual(int((patch_vis & ~allowed).sum()), 0)

        # 3. Zero pixels written onto already-visible source pixels of `masked_a`
        src_vis = masked_a[:, :, 3] > 0
        self.assertEqual(int((patch_vis & src_vis).sum()), 0)

        # 4. Filled region stays faithful to fabric tone (no white halo or skin bleed!)
        mean_rgb = res_a["patch_rgba"][patch_vis, :3].mean(axis=0)
        self.assertLess(float(np.linalg.norm(mean_rgb - np.array([55.0, 85.0, 90.0]))), 5.0)

    def test_front_rear_hem_split_is_exact_lossless_and_acyclic(self) -> None:
        if not DEFAULT_FRONT_M1_META.is_file():
            self.skipTest("front M1 metadata not present.")
        ft = load_front_m1_target(DEFAULT_FRONT_M1_META)
        sp = split_rear_hem_from_hem(
            ft["layers_rgba"]["hem"],
            ft["layers_rgba"]["left_thigh"],
            ft["layers_rgba"]["right_thigh"],
        )
        st = sp["stats"]
        self.assertGreater(st["rear_hem_pixels_gt0"], 500)
        self.assertEqual(st["lost_pixels"], 0)
        self.assertEqual(st["duplicate_pixels"], 0)
        self.assertEqual(st["recombined_rgba_diff_px"], 0)
        self.assertTrue(sp["local_order"]["local_order_acyclic"])
        self.assertGreater(sp["local_order"]["contacts_alpha_ge128"]["rear_hem_touch_left_thigh_px"], 0)
        self.assertGreater(sp["local_order"]["contacts_alpha_ge128"]["rear_hem_touch_right_thigh_px"], 0)
        import cv2
        n_cc, _ = cv2.connectedComponents(sp["rear_hem_mask"].astype(np.uint8), connectivity=8)
        self.assertLessEqual(n_cc - 1, 2)

    def test_workspace_mv05_manifest_rest_integrity_godot_and_tables_if_present(self) -> None:
        m_path = ROOT / "runs/mv-05/20261230-mv05-final/run_1/mv05_manifest.json"
        if not m_path.is_file():
            self.skipTest("MV-05 final run manifest not present yet.")
        m = json.loads(m_path.read_text(encoding="utf-8"))
        self.assertEqual(m["inputs"]["mv04_manifest_sha256"], EXPECTED_MV04_MANIFEST_SHA256)
        self.assertTrue(m["protected_integrity"]["all_protected_files_unchanged"])
        self.assertTrue(m["holdout_benchmark"]["anti_leakage_verified_zero_diff"])

        # Verify color/pattern forbidden negative guards logged in permissions
        self.assertFalse(m["permissions"]["forbidden_torso_color_from_left_side"]["allowed_color"])
        self.assertFalse(m["permissions"]["forbidden_rear_hem_color_from_back"]["allowed_color"])

        # Verify 0 RGBA diff at rest 0 deg & 0 protected pixel leaks across all targets and A/B/C!
        for tid in ("front_m1", "apose_mv02"):
            tdoc = m["targets"][tid]
            for mk in ("motion_A", "motion_B", "motion_C"):
                for side in ("left", "right"):
                    e0 = tdoc["axilla"][mk]["arms"][side]["angles"]["0"]
                    self.assertEqual(e0["rest_0deg_rgba_diff_px"], 0)
                    for a_e in tdoc["axilla"][mk]["arms"][side]["angles"].values():
                        self.assertEqual(a_e["protected_pixel_leak_px"], 0)
            rh = tdoc["rear_hem"]
            self.assertEqual(rh["split"]["stats"]["lost_pixels"], 0)
            self.assertEqual(rh["split"]["stats"]["duplicate_pixels"], 0)
            self.assertEqual(rh["split"]["stats"]["recombined_rgba_diff_px"], 0)
            for rk in ("motion_A_split", "motion_B", "motion_C"):
                self.assertEqual(rh[rk]["rest_0deg_rgba_diff_px"], 0)

        # Verify all 3 Godot branches passed headless check with 0 violations
        for bkey in ("A_split", "B", "C"):
            gd = m["godot_front_verification"][bkey]
            self.assertTrue(gd["all_checks_ok"])
            self.assertTrue(gd["neutral_0deg_all_matched"])
            self.assertEqual(gd["violations"], [])

        # Verify regenerated Markdown tables match saved file identically
        saved_md = (m_path.parent / "mv05_tables.md").read_text(encoding="utf-8")
        regen_md = generate_mv05_markdown_tables(m)
        self.assertEqual(regen_md, saved_md)


if __name__ == "__main__":
    unittest.main()
