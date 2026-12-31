"""Automated regression & verification tests for WOLF-01 FIX3 (soft-mesh ears & sealed seams)."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from PIL import Image, ImageSequence

from processing.wolf_w01 import EXPECTED_WOLF_SHEET_SHA256, sha256_file

ROOT = Path(__file__).resolve().parent.parent
FIX2_DIR = ROOT / "runs" / "wolf-lab" / "fix2"
FIX3_DIR = ROOT / "runs" / "wolf-lab" / "fix3"


class TestWolfFix3(unittest.TestCase):
    def test_01_immutable_baselines_preserved(self) -> None:
        sheet = ROOT / "runs" / "wolf-lab" / "source" / "sheet.png"
        self.assertEqual(sha256_file(sheet), EXPECTED_WOLF_SHEET_SHA256)
        fix2_m = json.loads((FIX2_DIR / "wolf_manifest.json").read_text(encoding="utf-8"))
        fix3_m = json.loads((FIX3_DIR / "wolf_manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(fix2_m["version"], "wolf_01_fix2_v1.0.0")
        self.assertEqual(fix3_m["version"], "wolf_01_fix3_v1.0.0")

    def test_02_soft_mesh_ears_and_exact_coverage(self) -> None:
        a_dir = FIX3_DIR / "A"
        w02 = json.loads((a_dir / "w02_manifest.json").read_text(encoding="utf-8"))
        rig = json.loads((a_dir / "rig.json").read_text(encoding="utf-8"))
        self.assertEqual(w02["missing_pixels"], 0)
        self.assertEqual(w02["overlap_pixels"], 0)
        self.assertEqual(w02["visible_layer_count"], 17)
        # Both ear_L and ear_R MUST be soft meshes driven by [head, ear_L/R]!
        self.assertIn("ear_L", rig["soft_meshes"])
        self.assertIn("ear_R", rig["soft_meshes"])
        self.assertEqual(rig["soft_meshes"]["ear_L"]["bones"], ["head", "ear_L"])
        self.assertEqual(rig["soft_meshes"]["ear_R"]["bones"], ["head", "ear_R"])
        self.assertEqual(rig["clips"]["idle"]["frames"], 60)
        self.assertEqual(rig["clips"]["wave"]["frames"], 60)
        self.assertEqual(rig["clips"]["combined"]["frames"], 110)

    def test_03_ear_root_slip_zero_and_full_tip_amplitude(self) -> None:
        audit = json.loads((FIX3_DIR / "comparison" / "audit_fix2_vs_fix3.json").read_text(encoding="utf-8"))
        hl = audit["ear_head_local_kinematics_idle"]
        for ename in ("ear_L", "ear_R"):
            # FIX3 ear root slip in head-local frame MUST be exact 0.0 px (vs FIX2 rigid slip!)
            self.assertLessEqual(hl["FIX3"][ename]["head_local_root_slip_px"], 0.01)
            self.assertGreater(hl["FIX2"][ename]["head_local_root_slip_px"], 1.0)
            # FIX3 MUST preserve expressive tip amplitude (NOT frozen or dampened to hide bugs!)
            self.assertGreaterEqual(hl["FIX3"][ename]["head_local_tip_amp_px"], hl["FIX2"][ename]["head_local_tip_amp_px"] * 0.90)

    def test_04_chin_shoulder_and_eye_alpha_holes_eliminated(self) -> None:
        audit = json.loads((FIX3_DIR / "comparison" / "audit_fix2_vs_fix3.json").read_text(encoding="utf-8"))
        # Idle 046 Codex box x=310..450, y=335..410: FIX2 had 6 holes (151 px) -> FIX3 must be 0 holes!
        self.assertEqual(audit["FIX3"]["key_checks"]["idle_046_chin_shoulder_310_335_450_410"]["count"], 0)
        self.assertEqual(audit["FIX3"]["key_checks"]["idle_046_chin_shoulder_310_335_450_410"]["total_area_px"], 0)
        # Wave 035 eye box: 0 interior holes!
        self.assertEqual(audit["FIX3"]["key_checks"]["wave_035_eye_box_320_225_515_360"]["count"], 0)
        # All 230 frames: 0 flipped tris, 0.0 px heel slip, locked foot bottom!
        rig = json.loads((FIX3_DIR / "A" / "rig.json").read_text(encoding="utf-8"))
        for clip in ("idle", "wave", "combined"):
            m = rig["metrics"][clip]
            self.assertEqual(m["max_flipped_tris"], 0)
            self.assertLessEqual(m["max_heel_L_slip_px"], 0.05)
            self.assertLessEqual(m["max_heel_R_slip_px"], 0.05)
            self.assertLessEqual(m["foot_bottom_max_y"] - m["foot_bottom_min_y"], 2)

    def test_05_all_comparison_gifs_verified(self) -> None:
        cmp_dir = FIX3_DIR / "comparison"
        expected = {
            "ears_FIX2_FIX3.gif": 60,
            "chin_shoulder_FIX2_FIX3.gif": 40,
            "idle_FIX2_FIX3_full.gif": 60,
            "wave_FIX2_FIX3_full.gif": 60,
            "FIX3_combined.gif": 110,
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
        p = FIX3_DIR / "A" / "checks" / "studio_wolf_fix3_A.png"
        self.assertTrue(p.exists())
        with Image.open(p) as im:
            self.assertGreaterEqual(im.size[0], 640)
            self.assertGreaterEqual(im.size[1], 360)


if __name__ == "__main__":
    unittest.main()
