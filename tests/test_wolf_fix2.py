"""Automated regression & verification tests for WOLF-01 FIX2 (rig FIX1 + C Hybrid details)."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from PIL import Image, ImageSequence

from processing.wolf_w01 import EXPECTED_WOLF_SHEET_SHA256, sha256_file

ROOT = Path(__file__).resolve().parent.parent
FIX1_DIR = ROOT / "runs" / "wolf-lab" / "fix1"
FIX2_DIR = ROOT / "runs" / "wolf-lab" / "fix2"
C_DIR = ROOT / "runs" / "asf-wolf" / "v3"


class TestWolfFix2(unittest.TestCase):
    def test_01_immutable_baselines_preserved(self) -> None:
        sheet = ROOT / "runs" / "wolf-lab" / "source" / "sheet.png"
        self.assertEqual(sha256_file(sheet), EXPECTED_WOLF_SHEET_SHA256)
        self.assertTrue((FIX1_DIR / "wolf_manifest.json").exists())
        self.assertTrue((C_DIR / "C.gif").exists())
        fix1_m = json.loads((FIX1_DIR / "wolf_manifest.json").read_text(encoding="utf-8"))
        fix2_m = json.loads((FIX2_DIR / "wolf_manifest.json").read_text(encoding="utf-8"))
        self.assertNotEqual(fix1_m.get("version"), fix2_m.get("version"))
        self.assertEqual(fix2_m.get("version"), "wolf_01_fix2_v1.0.0")

    def test_02_manifest_rig_and_exact_layer_coverage(self) -> None:
        a_dir = FIX2_DIR / "A"
        w02 = json.loads((a_dir / "w02_manifest.json").read_text(encoding="utf-8"))
        rig = json.loads((a_dir / "rig.json").read_text(encoding="utf-8"))
        self.assertEqual(w02["missing_pixels"], 0)
        self.assertEqual(w02["overlap_pixels"], 0)
        self.assertEqual(w02["visible_layer_count"], 17)
        self.assertEqual(rig["fps"], 20)
        self.assertEqual(rig["frame_duration_ms"], 50)
        self.assertEqual(rig["clips"]["idle"]["frames"], 60)
        self.assertEqual(rig["clips"]["wave"]["frames"], 60)
        self.assertEqual(rig["clips"]["combined"]["frames"], 110)
        # Verify arm_L z-order stays above head_main (56) and scarf_neck (68), with forearm behind sleeve & glove cuffs
        z_by = {lm["name"]: lm["z"] for lm in w02["layers_visible"]}
        self.assertGreater(z_by["forearm_L"], z_by["scarf_neck"])
        self.assertGreater(z_by["sleeve_L"], z_by["forearm_L"])
        self.assertGreater(z_by["glove_L"], z_by["forearm_L"])

    def test_03_c_hybrid_provenance_recorded(self) -> None:
        prov = json.loads((FIX2_DIR / "A" / "c_hybrid_provenance.json").read_text(encoding="utf-8"))
        for k in ("hand_L_mid1", "hand_L_mid", "hand_L_open"):
            self.assertEqual(prov["hands"][k]["source_kind"], "c_hybrid_extracted")
            self.assertTrue(prov["hands"][k]["extract"]["source_sha256"])
        self.assertTrue(prov["eyes"]["reference_sha256"])

    def test_04_all_230_frames_and_island_metrics_clean(self) -> None:
        a_dir = FIX2_DIR / "A"
        self.assertEqual(len(list((a_dir / "frames_idle").glob("*.png"))), 60)
        self.assertEqual(len(list((a_dir / "frames_wave").glob("*.png"))), 60)
        self.assertEqual(len(list((a_dir / "frames_combined").glob("*.png"))), 110)

        rig = json.loads((a_dir / "rig.json").read_text(encoding="utf-8"))
        for clip in ("idle", "wave", "combined"):
            m = rig["metrics"][clip]
            self.assertEqual(m["max_flipped_tris"], 0)
            self.assertLessEqual(m["max_heel_L_slip_px"], 0.05)
            self.assertLessEqual(m["max_heel_R_slip_px"], 0.05)
            self.assertLessEqual(m["foot_bottom_max_y"] - m["foot_bottom_min_y"], 2)

        audit = json.loads((FIX2_DIR / "comparison" / "audit_fix1_vs_fix2.json").read_text(encoding="utf-8"))
        # FIX2 must massively reduce disconnected islands vs FIX1 (143/230, max 78px)!
        self.assertLess(audit["FIX2"]["total_230"]["frames_with_islands"], audit["FIX1"]["total_230"]["frames_with_islands"])
        self.assertLessEqual(audit["FIX2"]["total_230"]["max_off_area_px"], 10)

    def test_05_all_6_mandatory_gifs_decode_correctly(self) -> None:
        cmp_dir = FIX2_DIR / "comparison"
        expected = {
            "wave_FIX1_FIX2_C.gif": 60,
            "wave_FIX1_FIX2_light.gif": 60,
            "wave_FIX1_FIX2_dark.gif": 60,
            "hand_wrist_sleeve.gif": 60,
            "eyes_hair.gif": 40,
            "FIX2_combined.gif": 110,
        }
        for name, exp_n in expected.items():
            p = cmp_dir / name
            self.assertTrue(p.exists(), f"Missing mandatory GIF: {name}")
            with Image.open(p) as im:
                frames = list(ImageSequence.Iterator(im))
                self.assertEqual(len(frames), exp_n, f"{name} frame count mismatch")
                self.assertEqual(int(im.info.get("loop", -1)), 0, f"{name} loop != 0")
                for fr in frames:
                    self.assertEqual(int(fr.info.get("duration", -1)), 50, f"{name} duration != 50ms")

    def test_06_studio_check_png_exists(self) -> None:
        p = FIX2_DIR / "A" / "checks" / "studio_wolf_fix2_A.png"
        self.assertTrue(p.exists(), "Missing Godot Studio verification screenshot")
        with Image.open(p) as im:
            self.assertGreaterEqual(im.size[0], 640)
            self.assertGreaterEqual(im.size[1], 360)


if __name__ == "__main__":
    unittest.main()
