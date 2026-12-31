"""Automated regression & verification tests for WOLF-01 FIX4 (intact pockets & clean under-arm)."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from PIL import Image, ImageSequence

from processing.wolf_w01 import EXPECTED_WOLF_SHEET_SHA256, sha256_file

ROOT = Path(__file__).resolve().parent.parent
FIX3_DIR = ROOT / "runs" / "wolf-lab" / "fix3"
FIX4_DIR = ROOT / "runs" / "wolf-lab" / "fix4"


class TestWolfFix4(unittest.TestCase):
    def test_01_immutable_baselines_preserved(self) -> None:
        sheet = ROOT / "runs" / "wolf-lab" / "source" / "sheet.png"
        self.assertEqual(sha256_file(sheet), EXPECTED_WOLF_SHEET_SHA256)
        fix3_m = json.loads((FIX3_DIR / "wolf_manifest.json").read_text(encoding="utf-8"))
        fix4_m = json.loads((FIX4_DIR / "wolf_manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(fix3_m["version"], "wolf_01_fix3_v1.0.0")
        self.assertEqual(fix4_m["version"], "wolf_01_fix4_v1.0.0")

    def test_02_separate_pocket_reconstructions_and_exact_layer_coverage(self) -> None:
        a_dir = FIX4_DIR / "A"
        w02 = json.loads((a_dir / "w02_manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(w02["missing_pixels"], 0)
        self.assertEqual(w02["overlap_pixels"], 0)
        self.assertEqual(w02["visible_layer_count"], 17)
        # Reconstructed pocket patches saved separately and strictly behind glove_L (z=78) & sleeve_L (z=76)
        p_by = {pm["name"]: pm for pm in w02["patches"]}
        self.assertIn("belt_pouch_occluded_corner", p_by)
        self.assertIn("jacket_left_hem_corner", p_by)
        self.assertLess(p_by["belt_pouch_occluded_corner"]["z"], 78)
        self.assertLess(p_by["jacket_left_hem_corner"]["z"], 76)
        self.assertTrue((a_dir / p_by["belt_pouch_occluded_corner"]["file"]).exists())
        self.assertTrue((a_dir / p_by["jacket_left_hem_corner"]["file"]).exists())

    def test_03_under_arm_excess_eliminated_and_idle046_sealed(self) -> None:
        audit = json.loads((FIX4_DIR / "comparison" / "audit_fix3_vs_fix4.json").read_text(encoding="utf-8"))
        k4 = audit["FIX4"]["key_checks"]
        # Under-arm ROI x=[280,365), y=[425,483): FIX3 had 1690-1758 extra px -> FIX4 <= 15 px!
        self.assertLessEqual(k4["wave_023_under_arm_extra_vs_fix2_px"], 15)
        self.assertLessEqual(k4["wave_035_under_arm_extra_vs_fix2_px"], 15)
        self.assertLessEqual(k4["wave_044_under_arm_extra_vs_fix2_px"], 15)
        self.assertLessEqual(k4["combined_073_under_arm_extra_vs_fix2_px"], 15)
        # Idle 046 chin/shoulder box & Wave 035 eye box MUST stay 0 holes!
        self.assertEqual(k4["idle_046_chin_shoulder_holes"]["count"], 0)
        self.assertEqual(k4["wave_035_eye_holes"]["count"], 0)

    def test_04_pockets_intact_and_fix3_achievements_preserved(self) -> None:
        p60 = json.loads((FIX4_DIR / "pocket_tests" / "pocket_anchor_audit_60frames.json").read_text(encoding="utf-8"))
        for pname in ("belt_pouch", "jacket_left_hem", "chest_flap", "sleeve_pocket"):
            self.assertEqual(p60[pname]["max_unocc_vis_vs_hidden_diff_px"], 0)
        # Glove properly occludes reconstructed belt pouch corner at Wave 000!
        self.assertGreater(p60["glove_occludes_pouch_at_rest_proof"]["wave_000"]["glove_covering_corner_px"], 150)

        rig = json.loads((FIX4_DIR / "A" / "rig.json").read_text(encoding="utf-8"))
        for clip in ("idle", "wave", "combined"):
            m = rig["metrics"][clip]
            self.assertEqual(m["max_flipped_tris"], 0)
            self.assertLessEqual(m["max_heel_L_slip_px"], 0.05)
            self.assertLessEqual(m["max_heel_R_slip_px"], 0.05)
            self.assertEqual(m["ear_L_head_local_root_slip_px"], 0.0)
            self.assertEqual(m["ear_R_head_local_root_slip_px"], 0.0)
            self.assertGreaterEqual(m["ear_L_head_local_tip_amp_px"], 18.0)
            self.assertGreaterEqual(m["ear_R_head_local_tip_amp_px"], 12.0)

    def test_05_all_comparison_gifs_verified(self) -> None:
        cmp_dir = FIX4_DIR / "comparison"
        expected = {
            "pockets_FIX3_FIX4.gif": 60,
            "shoulder_FIX3_FIX4.gif": 60,
            "wave_FIX3_FIX4_full.gif": 60,
            "FIX4_combined.gif": 110,
        }
        for name, exp_n in expected.items():
            p = cmp_dir / name
            self.assertTrue(p.exists(), f"Missing GIF: {name}")
            with Image.open(p) as im:
                frames = list(ImageSequence.Iterator(im))
                self.assertEqual(len(frames), exp_n)
                self.assertEqual(int(im.info.get("loop", -1)), 0)
                for fr in frames:
                    self.assertEqual(int(fr.info.get("duration", -1)), 50)

    def test_06_studio_check_png_exists(self) -> None:
        p = FIX4_DIR / "A" / "checks" / "studio_wolf_fix4_A.png"
        self.assertTrue(p.exists())
        with Image.open(p) as im:
            self.assertGreaterEqual(im.size[0], 640)
            self.assertGreaterEqual(im.size[1], 360)


if __name__ == "__main__":
    unittest.main()
