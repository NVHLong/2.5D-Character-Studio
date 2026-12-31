"""Comprehensive automated verification tests for WOLF-01 (W01 -> W05) on character A."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from processing.wolf_w01 import EXPECTED_WOLF_SHEET_SHA256, sha256_file
from processing.wolf_w03 import build_wolf_rig_spec

ROOT = Path(__file__).resolve().parents[1]
WOLF_RUN = ROOT / "runs/wolf-lab/v1"
SOURCE_SHEET = ROOT / "runs/wolf-lab/source/sheet.png"


class TestWolf01Pipeline(unittest.TestCase):
    def test_w01_source_integrity_and_matte_split(self) -> None:
        self.assertTrue(SOURCE_SHEET.is_file(), "Missing source sheet.png")
        self.assertEqual(sha256_file(SOURCE_SHEET), EXPECTED_WOLF_SHEET_SHA256)

        meta_p = WOLF_RUN / "w01/w01_metadata.json"
        self.assertTrue(meta_p.is_file(), "Missing W01 metadata")
        meta = json.loads(meta_p.read_text(encoding="utf-8"))
        self.assertEqual(meta["source_sheet_sha256"], EXPECTED_WOLF_SHEET_SHA256)
        self.assertGreater(meta["gap_between_figures"]["gap_width_px"], 100)
        self.assertGreaterEqual(len(meta["detached_marks_excluded"]), 1)
        self.assertEqual(meta["B_status"], "chưa thử")

        a_rgba_p = WOLF_RUN / "w01/A_rgba.png"
        self.assertTrue(a_rgba_p.is_file())
        with Image.open(a_rgba_p) as im:
            self.assertEqual(im.mode, "RGBA")
            self.assertEqual(list(im.size), meta["figures"]["A"]["native_size_wh"])
            self.assertGreaterEqual(im.size[1], 1400)  # Native 2K crop preserved

        for fname in ("A_check_3bg.png", "A_bg_white.png", "A_bg_gray.png", "A_bg_dark.png"):
            self.assertTrue((WOLF_RUN / "w01" / fname).is_file(), f"Missing W01 QA {fname}")

    def test_w02_visible_layers_exact_coverage_and_separated_artifacts(self) -> None:
        a_dir = WOLF_RUN / "A"
        w02_p = a_dir / "w02_manifest.json"
        self.assertTrue(w02_p.is_file())
        w02 = json.loads(w02_p.read_text(encoding="utf-8"))

        # Must preserve first automatic pass before refinement
        self.assertTrue((a_dir / "auto_v0/auto_v0_manifest.json").is_file())
        self.assertTrue((a_dir / "auto_v0/auto_v0_board.png").is_file())
        self.assertTrue((a_dir / "corrections/corrections_manifest.json").is_file())
        self.assertTrue((a_dir / "corrections/before_after_layers.png").is_file())

        # Independently verify exact exclusive pixel reconstruction of A_rgba from layers_visible ONLY
        orig = np.asarray(Image.open(WOLF_RUN / "w01/A_rgba.png").convert("RGBA"))
        accum = np.zeros_like(orig, dtype=np.int32)
        overlap = np.zeros(orig.shape[:2], dtype=np.int32)
        for lm in w02["layers_visible"]:
            lp = a_dir / lm["file"]
            self.assertTrue(lp.is_file(), f"Missing visible layer {lm['name']}")
            self.assertGreater(lm["pixels"], 0, f"Empty visible layer {lm['name']}")
            arr = np.asarray(Image.open(lp).convert("RGBA"))
            accum += arr.astype(np.int32)
            overlap += (arr[:, :, 3] > 0).astype(np.int32)

        fg_orig = orig[:, :, 3] > 0
        fg_sum = overlap > 0
        self.assertEqual(int((fg_orig & (~fg_sum)).sum()), 0, "Missing pixels in visible layers")
        self.assertEqual(int((fg_sum & (~fg_orig)).sum()), 0, "Extra pixels in visible layers")
        self.assertEqual(int((overlap > 1).sum()), 0, "Overlapping pixels in visible layers")
        self.assertEqual(int(np.any(accum[:, :, :3] != orig[:, :, :3], axis=2).sum()), 0, "RGB mismatch")
        self.assertEqual(int((accum[:, :, 3] != orig[:, :, 3]).sum()), 0, "Alpha mismatch")

        # Verify closed eyes contain ZERO golden amber iris/pupil pixels!
        for side in ("L", "R"):
            closed_p = a_dir / f"expressions/eye_{side}_closed.png"
            self.assertTrue(closed_p.is_file())
            c_arr = np.asarray(Image.open(closed_p).convert("RGBA"))
            c_hsv = cv2.cvtColor(c_arr[:, :, :3], cv2.COLOR_RGB2HSV)
            amber_iris = (c_arr[:, :, 3] >= 128) & (c_hsv[:, :, 0] >= 12) & (c_hsv[:, :, 0] <= 34) & (c_hsv[:, :, 1] >= 120) & (c_hsv[:, :, 2] >= 120)
            self.assertEqual(int(amber_iris.sum()), 0, f"Closed eye {side} still leaks iris/pupil pixels!")

        # Verify waving open hand & mid hand exist and differ cleanly from original fist
        fist = np.asarray(Image.open(a_dir / "expressions/hand_L_fist.png").convert("RGBA"))
        mid = np.asarray(Image.open(a_dir / "expressions/hand_L_mid.png").convert("RGBA"))
        open_h = np.asarray(Image.open(a_dir / "expressions/hand_L_open.png").convert("RGBA"))
        self.assertGreater(int((open_h[:, :, 3] >= 128).sum()), 8000)
        self.assertGreater(int((mid[:, :, 3] >= 128).sum()), 8000)
        self.assertFalse(np.array_equal(fist, open_h))

    def test_w03_rig_acyclic_zero_flips_heel_anchor_and_20fps_gifs(self) -> None:
        a_dir = WOLF_RUN / "A"
        rig_p = a_dir / "rig.json"
        w02_p = a_dir / "w02_manifest.json"
        self.assertTrue(rig_p.is_file())
        rig = json.loads(rig_p.read_text(encoding="utf-8"))
        w02 = json.loads(w02_p.read_text(encoding="utf-8"))

        self.assertEqual(rig["profile"], "wolf_lab")
        self.assertEqual(rig["character"], "A")
        self.assertEqual(rig["fps"], 20)
        self.assertEqual(rig["frame_duration_ms"], 50)

        # Verify bone tree is acyclic
        spec = build_wolf_rig_spec(w02)
        bmap = {b["name"]: b for b in spec["bones"]}
        for b in spec["bones"]:
            seen = set()
            cur = b["name"]
            while cur is not None:
                self.assertNotIn(cur, seen)
                seen.add(cur)
                cur = bmap[cur]["parent"]

        # Verify metrics across idle, wave, combined: 0 flipped triangles, heel slip <= 1.0 px!
        for clip_name, exp_frames in (("idle", 60), ("wave", 60), ("combined", 110)):
            m = rig["metrics"][clip_name]
            self.assertEqual(m["frames_count"], exp_frames)
            self.assertEqual(m["fps"], 20)
            self.assertEqual(m["flipped_triangles_total"], 0, f"Flipped triangles in {clip_name}")
            self.assertLessEqual(m["max_heel_slip_px"], 1.0, f"Heel slip > 1 px in {clip_name}")

        # Verify actual GIF files: exact frame counts, 50 ms (20 fps), loop=0
        for gname, exp_f in (
            ("A_idle.gif", 60),
            ("A_wave.gif", 60),
            ("A_combined.gif", 110),
            ("A_closeup_eyes_ears.gif", 60),
            ("A_closeup_hand_coat.gif", 60),
            ("A_closeup_tail.gif", 60),
        ):
            gp = a_dir / "gifs" / gname
            self.assertTrue(gp.is_file(), f"Missing GIF {gname}")
            with Image.open(gp) as im:
                self.assertEqual(im.format, "GIF")
                self.assertEqual(im.n_frames, exp_f)
                self.assertEqual(im.info.get("loop"), 0)
                im.seek(0)
                self.assertEqual(im.info.get("duration"), 50)

    def test_w05_showcase_links_zip_and_no_personal_paths(self) -> None:
        import re
        import zipfile

        sc_dir = ROOT / "docs/showcase/wolf"
        zip_p = ROOT / "docs/showcase/Wolf-Lab.zip"
        self.assertTrue(sc_dir.is_dir())
        self.assertTrue(zip_p.is_file())
        pat_link = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
        pat_personal = re.compile(r"(?i)(?:[A-Z]:\\|/Users/|C:/Users|D:/2\.5D-Character-Studio)")

        for md in ("README.md", "SHOWCASE_EN.md"):
            txt = (sc_dir / md).read_text(encoding="utf-8")
            self.assertIsNone(pat_personal.search(txt), f"Personal path leaked in {md}")
            for m in pat_link.finditer(txt):
                target = m.group(1).strip()
                if not target.startswith(("http://", "https://", "#")):
                    self.assertTrue((sc_dir / target).exists(), f"Broken link in {md}: {target}")

        self.assertIsNone(pat_personal.search((sc_dir / "rig.json").read_text(encoding="utf-8")))
        with zipfile.ZipFile(zip_p, "r") as zf:
            names = zf.namelist()
            self.assertIn("wolf/README.md", names)
            self.assertIn("wolf/SHOWCASE_EN.md", names)
            self.assertIn("wolf/A_combined.gif", names)
            self.assertIn("wolf/studio.png", names)
            for nm in names:
                self.assertIsNone(pat_personal.search(nm), f"Personal path in zip member {nm}")


if __name__ == "__main__":
    unittest.main()
