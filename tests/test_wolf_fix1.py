"""Automated verification tests for WOLF-01 FIX1 (F1 -> F3) while preserving v1 untouched."""

from __future__ import annotations

import json
import re
import unittest
import zipfile
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from processing.wolf_w01 import EXPECTED_WOLF_SHEET_SHA256, sha256_file

ROOT = Path(__file__).resolve().parents[1]
FIX1 = ROOT / "runs/wolf-lab/fix1"
V1 = ROOT / "runs/wolf-lab/v1"
SHOWCASE_FIX1 = ROOT / "docs/showcase/wolf-fix1"
ZIP_FIX1 = ROOT / "docs/showcase/Wolf-Lab-FIX1.zip"


class TestWolf01Fix1(unittest.TestCase):
    def test_v1_and_source_preserved_untouched(self) -> None:
        self.assertEqual(sha256_file(ROOT / "runs/wolf-lab/source/sheet.png"), EXPECTED_WOLF_SHEET_SHA256)
        self.assertTrue((V1 / "wolf_manifest.json").is_file())
        self.assertTrue((ROOT / "docs/showcase/wolf/README.md").is_file())

    def test_f1_diagnosis_and_fix1_identity_improvement(self) -> None:
        f1 = json.loads((FIX1 / "f1_diagnosis/f1_report.json").read_text(encoding="utf-8"))
        rig = json.loads((FIX1 / "A/rig.json").read_text(encoding="utf-8"))
        self.assertGreater(f1["v1_arm_L_occluded_by_hair_px"]["25"]["arm_occluded_by_hair_px"], 1000)
        self.assertEqual(rig["metrics"]["arm_occluded_by_hair_max_px"], 0)
        # Identity render opaque interior drops strictly eliminated / dramatically reduced vs v1 (1021 px)
        self.assertLessEqual(rig["metrics"]["identity_vs_rest"]["true_opaque_interior_alpha_drop_px"], 50)

    def test_fix1_visible_layers_exact_coverage_and_zero_closed_iris(self) -> None:
        a_dir = FIX1 / "A"
        w02 = json.loads((a_dir / "w02_manifest.json").read_text(encoding="utf-8"))
        orig = np.asarray(Image.open(FIX1 / "w01/A_rgba.png").convert("RGBA"))
        accum = np.zeros_like(orig, dtype=np.int32)
        overlap = np.zeros(orig.shape[:2], dtype=np.int32)
        for lm in w02["layers_visible"]:
            arr = np.asarray(Image.open(a_dir / lm["file"]).convert("RGBA"))
            accum += arr.astype(np.int32)
            overlap += (arr[:, :, 3] > 0).astype(np.int32)
        fg_o = orig[:, :, 3] > 0
        self.assertEqual(int((fg_o & (overlap == 0)).sum()), 0)
        self.assertEqual(int((overlap > 1).sum()), 0)
        self.assertEqual(int(np.any(accum[:, :, :3] != orig[:, :, :3], axis=2).sum()), 0)
        self.assertEqual(int((accum[:, :, 3] != orig[:, :, 3]).sum()), 0)

        for side in ("L", "R"):
            c_arr = np.asarray(Image.open(a_dir / f"expressions/eye_{side}_closed.png").convert("RGBA"))
            c_hsv = cv2.cvtColor(c_arr[:, :, :3], cv2.COLOR_RGB2HSV)
            amber = (c_arr[:, :, 3] >= 128) & (c_hsv[:, :, 0] >= 12) & (c_hsv[:, :, 0] <= 34) & (c_hsv[:, :, 1] >= 120) & (c_hsv[:, :, 2] >= 120)
            self.assertEqual(int(amber.sum()), 0)

    def test_fix1_motion_metrics_anchors_heels_and_comparison_gifs(self) -> None:
        rig = json.loads((FIX1 / "A/rig.json").read_text(encoding="utf-8"))
        for cname, nf in (("idle", 60), ("wave", 60), ("combined", 110)):
            m = rig["metrics"][cname]
            self.assertEqual(m["frames_count"], nf)
            self.assertEqual(m["fps"], 20)
            self.assertEqual(m["flipped_triangles_total"], 0)
            self.assertLessEqual(m["max_heel_slip_px"], 1.0)
            for jname, jstat in m["worst_anchor_drift"].items():
                self.assertLessEqual(jstat["max_err_px"], 0.01, f"Anchor drift at {cname}:{jname}")

        for gname, exp_f in (
            ("v1_vs_fix1_combined_dark.gif", 110),
            ("v1_vs_fix1_combined_light.gif", 110),
            ("v1_vs_fix1_wave_dark.gif", 60),
            ("v1_vs_fix1_wave_light.gif", 60),
            ("v1_vs_fix1_closeup_arm.gif", 60),
            ("v1_vs_fix1_closeup_face_scarf.gif", 110),
            ("v1_vs_fix1_closeup_tail_hip.gif", 60),
        ):
            gp = FIX1 / "A/gifs" / gname
            self.assertTrue(gp.is_file(), f"Missing {gname}")
            with Image.open(gp) as im:
                self.assertEqual(im.format, "GIF")
                self.assertEqual(im.n_frames, exp_f)
                self.assertEqual(im.info.get("loop"), 0)
                im.seek(0)
                self.assertEqual(im.info.get("duration"), 50)

    def test_fix1_showcase_links_and_clean_zip(self) -> None:
        self.assertTrue(SHOWCASE_FIX1.is_dir())
        self.assertTrue(ZIP_FIX1.is_file())
        pat_personal = re.compile(r"(?i)(?:[A-Z]:\\|/Users/|C:/Users|D:/2\.5D-Character-Studio)")
        for md in ("README.md", "SHOWCASE_EN.md"):
            txt = (SHOWCASE_FIX1 / md).read_text(encoding="utf-8")
            self.assertIsNone(pat_personal.search(txt))
        with zipfile.ZipFile(ZIP_FIX1, "r") as zf:
            names = zf.namelist()
            self.assertIn("wolf-fix1/README.md", names)
            self.assertIn("wolf-fix1/v1_vs_fix1_combined_dark.gif", names)
            self.assertIn("wolf-fix1/v1_vs_fix1_combined_light.gif", names)
            self.assertIn("wolf-fix1/studio.png", names)


if __name__ == "__main__":
    unittest.main()
