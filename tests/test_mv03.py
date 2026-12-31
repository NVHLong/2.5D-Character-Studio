"""Unit and edge-case tests for MV-03 comparison, stray fragments, and arm-chain rotation."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from processing.multiview_align import save_png, sha256_file
from processing.mv03_compare import (
    DEFAULT_CHECKMARKS,
    DEFAULT_FRONT_FIXTURE,
    DEFAULT_FRONT_GEOM,
    DEFAULT_FRONT_M1_META,
    DEFAULT_FRONT_TRIAL,
    DEFAULT_MV02_MANIFEST,
    analyze_layer_fragments,
    assert_no_recovered_leakage,
    compute_case_metrics,
    evaluate_arm_chain_rotations,
    prepare_controlled_equal_height_inputs,
    verify_mv03_sources,
)


def _make_synthetic_bundle(add_forearm_stray: bool = True, swap_arms: bool = False) -> dict:
    """Build a minimal synthetic unrecovered 18-layer bundle for deterministic MV-03 tests."""
    h, w = 240, 240
    torso = np.zeros((h, w, 4), dtype=np.uint8)
    torso[50:170, 95:145] = (50, 120, 120, 255)

    # Character LEFT arm sits on viewer RIGHT (+x: x=145..195)
    l_ua = np.zeros((h, w, 4), dtype=np.uint8)
    l_ua[55:105, 145:165] = (220, 175, 150, 255)
    l_fa = np.zeros((h, w, 4), dtype=np.uint8)
    l_fa[105:145, 155:175] = (120, 80, 50, 255)
    if add_forearm_stray:
        # Deliberate 5x5 = 25 px opaque detached stray fragment far from main forearm
        l_fa[195:200, 195:200] = (120, 80, 50, 255)
    l_hd = np.zeros((h, w, 4), dtype=np.uint8)
    l_hd[145:168, 160:178] = (220, 175, 150, 255)

    # Character RIGHT arm sits on viewer LEFT (-x: x=45..95)
    r_ua = np.zeros((h, w, 4), dtype=np.uint8)
    r_ua[55:105, 75:95] = (220, 175, 150, 255)
    r_fa = np.zeros((h, w, 4), dtype=np.uint8)
    r_fa[105:145, 65:85] = (120, 80, 50, 255)
    r_hd = np.zeros((h, w, 4), dtype=np.uint8)
    r_hd[145:168, 62:80] = (220, 175, 150, 255)

    # Residual (20 px) containing pending (10 px) + disputed (4 px)
    residual = np.zeros((h, w, 4), dtype=np.uint8)
    residual[46:50, 115:120] = (90, 70, 60, 255)  # 4x5 = 20 px opaque
    pending = np.zeros((h, w), dtype=bool)
    pending[46:48, 115:120] = True  # 10 px inside residual
    disputed = np.zeros((h, w), dtype=bool)
    disputed[48:50, 115:117] = True  # 4 px inside residual
    unknown = np.zeros((h, w), dtype=bool)

    if swap_arms:
        layers = {
            "torso": torso,
            "left_upper_arm": r_ua,
            "left_forearm": r_fa,
            "left_hand": r_hd,
            "right_upper_arm": l_ua,
            "right_forearm": l_fa,
            "right_hand": l_hd,
        }
    else:
        layers = {
            "torso": torso,
            "left_upper_arm": l_ua,
            "left_forearm": l_fa,
            "left_hand": l_hd,
            "right_upper_arm": r_ua,
            "right_forearm": r_fa,
            "right_hand": r_hd,
        }

    fg = np.zeros((h, w, 4), dtype=np.uint8)
    for arr in layers.values():
        m = arr[:, :, 3] > 0
        fg[m] = arr[m]
    rm = residual[:, :, 3] > 0
    fg[rm] = residual[rm]
    orig_rgb = np.where(fg[:, :, 3:4] > 0, fg[:, :, :3], 255).astype(np.uint8)

    geom_doc = {
        "baseline": {
            "pose": {
                "keypoints": [
                    {"id": "left_shoulder", "xy": [146.0, 62.0]},
                    {"id": "right_shoulder", "xy": [94.0, 62.0]},
                    {"id": "left_elbow", "xy": [162.0, 105.0]},
                    {"id": "right_elbow", "xy": [78.0, 105.0]},
                    {"id": "left_wrist", "xy": [168.0, 145.0]},
                    {"id": "right_wrist", "xy": [72.0, 145.0]},
                ]
            }
        },
        "fusion": {"joints": {}},
    }
    return {
        "case_id": "synthetic",
        "dims": [w, h],
        "char_span_y": 150.0,
        "orig_rgb": orig_rgb,
        "alpha": fg[:, :, 3].copy(),
        "fg_rgba": fg,
        "layers_rgba": layers,
        "residual_rgba": residual,
        "pending_mask": pending,
        "disputed_mask": disputed,
        "unknown_mask": unknown,
        "geom_doc": geom_doc,
        "trial_doc": {"order": [], "graph": {"cyclic_pairs": []}},
        "cpu_obs": None,
        "vit_doc": None,
    }


class TestMV03Comparison(unittest.TestCase):
    def test_wrong_source_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            with self.assertRaises(FileNotFoundError):
                verify_mv03_sources(
                    t / "missing_mv02.json",
                    t / "front.png",
                    t / "meta.json",
                    t / "trial.json",
                    t / "geom.json",
                    t / "chk.json",
                )

    def test_recovered_layer_leakage_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            rec_dir = Path(tmp) / "recovered"
            rec_dir.mkdir()
            clean_layer = np.zeros((60, 60, 4), dtype=np.uint8)
            clean_layer[10:30, 10:30] = (100, 120, 130, 255)
            rec_patch = np.zeros((60, 60, 4), dtype=np.uint8)
            rec_patch[30:40, 10:30] = (100, 120, 130, 255)
            save_png(rec_dir / "torso.png", rec_patch)

            # Disjoint clean layer passes
            assert_no_recovered_leakage({"torso": clean_layer}, {}, recovered_dir=rec_dir)

            # Leaking even 1 recovered pixel into unrecovered layer must fail!
            leaked = clean_layer.copy()
            leaked[30, 15] = (100, 120, 130, 255)
            with self.assertRaises(ValueError):
                assert_no_recovered_leakage({"torso": leaked}, {}, recovered_dir=rec_dir)

    def test_controlled_equal_height_scale_and_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            # Front char height = 160 px; A-pose char height = 320 px (2x taller, wider arms)
            f_img = np.full((220, 140, 3), 255, dtype=np.uint8)
            f_img[30:190, 50:90] = (60, 110, 110)
            a_img = np.full((420, 320, 3), 255, dtype=np.uint8)
            a_img[50:370, 120:200] = (60, 110, 110)
            a_img[120:160, 60:260] = (60, 110, 110)  # wide A-pose arms

            fp, ap = t / "front.png", t / "apose.png"
            save_png(fp, f_img)
            save_png(ap, a_img)

            info = prepare_controlled_equal_height_inputs(fp, ap, t / "ctrl")
            self.assertEqual(info["front_ctrl"]["ctrl_dims"], info["apose_ctrl"]["ctrl_dims"])
            self.assertAlmostEqual(info["front_ctrl"]["transform"]["scale"], 1.0, places=6)
            self.assertAlmostEqual(info["apose_ctrl"]["transform"]["scale"], 159.0 / 319.0, places=4)
            self.assertLessEqual(abs(info["front_ctrl"]["ctrl_span_y"] - info["apose_ctrl"]["ctrl_span_y"]), 2.0)
            self.assertTrue(info["front_ctrl"]["zero_clipping_verified"])
            self.assertTrue(info["apose_ctrl"]["zero_clipping_verified"])
            self.assertLess(info["front_ctrl"]["transform"]["roundtrip_max_error_px"], 1e-9)
            self.assertLess(info["apose_ctrl"]["transform"]["roundtrip_max_error_px"], 1e-9)

    def test_bilateral_swap_and_no_double_counting(self) -> None:
        chks = {
            "landmarks": {
                "left_shoulder": {"xy": [146.0, 62.0], "uncertainty_px": 5.0, "visibility": "visible_visual_feature"},
                "right_shoulder": {"xy": [94.0, 62.0], "uncertainty_px": 5.0, "visibility": "visible_visual_feature"},
            }
        }
        clean = _make_synthetic_bundle(add_forearm_stray=True, swap_arms=False)
        m = compute_case_metrics(clean, chks)
        self.assertTrue(m["bilateral_all_consistent"])
        self.assertTrue(m["integrity"]["reassembly_integrity_ok"])
        self.assertEqual(m["integrity"]["rgba_diff_before_residual_px"], 20)
        self.assertEqual(m["integrity"]["rgba_diff_after_residual_px"], 0)
        self.assertEqual(m["residual_and_unresolved"]["pending_in_residual_px"], 10)
        self.assertEqual(m["residual_and_unresolved"]["disputed_in_residual_px"], 4)
        self.assertEqual(m["stray_fragments"]["spotlight_forearm_shin"]["left_forearm"]["alpha_ge128_stray_px"], 25)

        swapped = _make_synthetic_bundle(add_forearm_stray=False, swap_arms=True)
        m_sw = compute_case_metrics(swapped, chks)
        self.assertFalse(m_sw["bilateral_all_consistent"])

    def test_arm_rotation_rest_0deg_stray_and_false_gap_separation(self) -> None:
        b = _make_synthetic_bundle(add_forearm_stray=True, swap_arms=False)
        rot = evaluate_arm_chain_rotations(b, masks_out_dir=None)

        # 1. Rest 0 deg matches unrecovered composite identically (0 RGBA diff, 0 gap, 0 collision)
        e0 = rot["arms"]["left"]["angles"]["0"]
        self.assertEqual(e0["rest_0deg_rgba_diff_px"], 0)
        self.assertEqual(e0["joint_gap_px"], 0)
        self.assertEqual(e0["vacated_background_px"], 0)
        self.assertEqual(e0["abnormal_collision_px"], 0)

        # 2. Abduction (+25 deg on left arm): vacated open background separated from joint gap,
        #    and 25 px stray fragment inside left_forearm is tracked explicitly!
        #    Also verify a stray residual speck near the forearm does NOT trigger false joint_gap!
        b_res = _make_synthetic_bundle(add_forearm_stray=True, swap_arms=False)
        b_res["residual_rgba"][120:124, 176:180] = (80, 80, 80, 255)  # speck right next to forearm
        rot_res = evaluate_arm_chain_rotations(b_res, masks_out_dir=None)
        e_out = rot["arms"]["left"]["angles"]["+25"]
        e_out_res = rot_res["arms"]["left"]["angles"]["+25"]
        self.assertGreater(e_out["vacated_background_px"], 100)
        self.assertEqual(e_out["joint_gap_px"], e_out_res["joint_gap_px"])
        self.assertEqual(e_out["dragged_stray_opaque_px"], 25)
        self.assertEqual(e_out["dragged_stray_opaque_cc"], 1)

        # 3. Adduction (-25 deg on left arm): swinging inward hits torso outside shoulder disc -> abnormal collision > 0
        e_in = rot["arms"]["left"]["angles"]["-25"]
        self.assertGreater(e_in["abnormal_collision_px"], 50)

    def test_real_workspace_sources_verified_if_present(self) -> None:
        if not (DEFAULT_MV02_MANIFEST.exists() and DEFAULT_FRONT_M1_META.exists() and DEFAULT_CHECKMARKS.exists()):
            self.skipTest("Workspace MV-02 or M1 front artifacts not present.")
        info = verify_mv03_sources(
            DEFAULT_MV02_MANIFEST,
            DEFAULT_FRONT_FIXTURE,
            DEFAULT_FRONT_M1_META,
            DEFAULT_FRONT_TRIAL,
            DEFAULT_FRONT_GEOM,
            DEFAULT_CHECKMARKS,
        )
        self.assertEqual(info["mv02_layer_count"], 18)
        self.assertEqual(info["front_layer_count"], 18)
        self.assertTrue(info["recovered_leakage_checked_zero"])


if __name__ == "__main__":
    unittest.main()
