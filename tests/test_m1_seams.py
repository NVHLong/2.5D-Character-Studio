"""Automated tests for M1-03 sentinel verification, 1-pixel mutation detection, and seam recovery.

Covers:
  - Intentional 1-pixel corruption outside independent white/black sentinel allowed region -> detected
  - Intentional 1-pixel corruption on upper protected foreground layer -> detected
  - Intentional 1-pixel alpha value modification -> detected
  - Intentional 1-pixel recovery-OFF frame corruption -> detected & CLI returns non-zero exit code
  - Holdout 10-case suite strictly disjoint from the 8 M1-01 selection cases
  - Visible-donor rim detection & rim-trimmed Telea strictly blind to GT inside mask & 0 outside change
  - Dark-rim smear guard triggers fallback cleanly when dark outline is dragged across mask
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

from scripts import evaluate_m1_recovery as ev
from scripts import m1_recovery as mr
from scripts import m1_seams as ms


def _make_minimal_godot_fixture(tmp_dir: Path) -> tuple[Path, Path, Path]:
    """Create a minimal 1-part synthetic Godot-like directory (baseline, sentinels, branch) for fast 1-px tests."""
    h, w = 24, 24
    baseline = tmp_dir / "baseline"
    sentinel = tmp_dir / "sentinels"
    branch = tmp_dir / "branch"

    cases = {"front": ["part_a"], "crossed": ["rear_hem"]}
    for root in (baseline, sentinel / "white", sentinel / "black", branch):
        root.mkdir(parents=True, exist_ok=True)
        (root / "cases.json").write_text(json.dumps(cases), encoding="utf8")
        (root / "check.log").write_text("M1_CHECK_OK 190\n", encoding="utf8")

    # Build simple non-overlapping regions on 24x24 canvas:
    # - top protected layer (above): y=0..6, x=0..24 (opaque red)
    # - moving layer: y=8..16, x=8..16 (opaque green)
    # - allowed recovery region (white != black): y=10..14, x=16..20 (4x4 = 16 px)
    # - outside region: y=18..23, x=0..24 (opaque blue static background, outside allowed & outside top)
    for who, part in (("front", "part_a"), ("crossed", "rear_hem")):
        reasm = np.zeros((h, w, 4), dtype=np.uint8)
        reasm[0:6, :, :] = [200, 40, 40, 255]  # above
        reasm[8:16, 8:16, :] = [40, 200, 40, 255]  # moving
        reasm[18:24, :, :] = [40, 40, 200, 255]  # static outside

        above = np.zeros((h, w, 4), dtype=np.uint8)
        above[0:6, :, :] = [200, 40, 40, 255]

        layer = np.zeros((h, w, 4), dtype=np.uint8)
        layer[8:16, 8:16, :] = [40, 200, 40, 255]

        for root in (baseline, sentinel / "white", sentinel / "black", branch):
            cdir = root / who
            ev.save_png(cdir / "reassembled.png", reasm)
            ev.save_png(cdir / "layers" / f"{part}.png", layer)
            ev.save_png(cdir / "motion" / part / "above.png", above)

        for dx, angle in mr.POSES:
            f0 = reasm.copy()
            f1_ref = reasm.copy()
            f1_ref[10:14, 16:20, :] = [120, 120, 120, 255]  # recovery exposed here

            f1_white = reasm.copy()
            f1_white[10:14, 16:20, :] = [255, 255, 255, 255]

            f1_black = reasm.copy()
            f1_black[10:14, 16:20, :] = [0, 0, 0, 255]

            for root, f1_im in (
                (baseline, f1_ref),
                (branch, f1_ref),
                (sentinel / "white", f1_white),
                (sentinel / "black", f1_black),
            ):
                ev.save_png(root / who / "checks" / f"{part}_{dx}_{angle}_0.png", f0)
                ev.save_png(root / who / "checks" / f"{part}_{dx}_{angle}_1.png", f1_im)

    return baseline, sentinel, branch


class M1SeamsTests(unittest.TestCase):
    def test_verify_godot_branch_passes_clean_and_detects_single_pixel_corruptions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            baseline, sentinel, branch = _make_minimal_godot_fixture(tmp_dir)

            # 0. Clean branch passes completely
            clean_res = mr.verify_godot_branch(
                branch, baseline, sentinel_dir=sentinel, expect_unchanged_near=False
            )
            self.assertTrue(clean_res["all_checks_ok"], f"Clean fixture failed: {clean_res['violations']}")
            self.assertEqual(clean_res["characters"]["front"]["outside_allowed_changes"], 0)
            self.assertEqual(clean_res["characters"]["front"]["foreground_violations"], 0)
            self.assertEqual(clean_res["characters"]["front"]["alpha_violations"], 0)
            self.assertEqual(clean_res["characters"]["front"]["off_frame_violations"], 0)

            target_f1 = branch / "front" / "checks" / "part_a_9_0_1.png"
            target_f0 = branch / "front" / "checks" / "part_a_9_0_0.png"
            orig_f1 = ev.load_rgba(target_f1)
            orig_f0 = ev.load_rgba(target_f0)

            # 1. Corrupt 1 RGB pixel strictly OUTSIDE allowed_mask (y=20, x=5 in static blue area)
            bad_out = orig_f1.copy()
            bad_out[20, 5, 0] = (int(bad_out[20, 5, 0]) + 15) % 256
            ev.save_png(target_f1, bad_out)
            res_out = mr.verify_godot_branch(
                branch, baseline, sentinel_dir=sentinel, expect_unchanged_near=False
            )
            self.assertFalse(res_out["all_checks_ok"])
            self.assertEqual(res_out["characters"]["front"]["outside_allowed_changes"], 1)
            self.assertTrue(any(v["scope"] == "outside_allowed_change" for v in res_out["violations"]))
            ev.save_png(target_f1, orig_f1)

            # 2. Corrupt 1 pixel on protected UPPER layer (above.png opaque at y=2, x=2)
            bad_top = orig_f1.copy()
            bad_top[2, 2, 1] = 250
            ev.save_png(target_f1, bad_top)
            res_top = mr.verify_godot_branch(
                branch, baseline, sentinel_dir=sentinel, expect_unchanged_near=False
            )
            self.assertFalse(res_top["all_checks_ok"])
            self.assertGreaterEqual(res_top["characters"]["front"]["foreground_violations"], 1)
            self.assertTrue(any(v["scope"] == "protected_foreground" for v in res_top["violations"]))
            ev.save_png(target_f1, orig_f1)

            # 3. Corrupt 1 ALPHA value inside allowed_mask (y=11, x=17) -> RGB same, alpha changed!
            bad_alp = orig_f1.copy()
            bad_alp[11, 17, 3] = 200
            ev.save_png(target_f1, bad_alp)
            res_alp = mr.verify_godot_branch(
                branch, baseline, sentinel_dir=sentinel, expect_unchanged_near=False
            )
            self.assertFalse(res_alp["all_checks_ok"])
            self.assertEqual(res_alp["characters"]["front"]["alpha_violations"], 1)
            self.assertTrue(any(v["scope"] == "alpha_mismatch" for v in res_alp["violations"]))
            ev.save_png(target_f1, orig_f1)

            # 4. Corrupt 1 pixel in recovery-OFF frame f0 -> detected!
            bad_off = orig_f0.copy()
            bad_off[20, 5, 2] = 10
            ev.save_png(target_f0, bad_off)
            res_off = mr.verify_godot_branch(
                branch, baseline, sentinel_dir=sentinel, expect_unchanged_near=False
            )
            self.assertFalse(res_off["all_checks_ok"])
            self.assertEqual(res_off["characters"]["front"]["off_frame_violations"], 1)
            self.assertTrue(any(v["scope"] == "off_frame_mismatch" for v in res_off["violations"]))

    def test_verify_godot_branch_requires_sentinel_and_cli_exits_nonzero_on_failure(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            baseline, sentinel, branch = _make_minimal_godot_fixture(tmp_dir)
            with self.assertRaises(ValueError):
                mr.verify_godot_branch(branch, baseline, sentinel_dir=None)

            # Prepare an --m1-03 --verify-godot-only directory with a corrupted pixel -> must exit non-zero
            out_dir = tmp_dir / "m103_fail"
            shutil.copytree(sentinel, out_dir / "sentinels")
            shutil.copytree(branch, out_dir / "branches" / "seam_guarded")
            # Corrupt 1 outside pixel
            f1_path = out_dir / "branches" / "seam_guarded" / "front" / "checks" / "part_a_9_0_1.png"
            arr = ev.load_rgba(f1_path)
            arr[20, 5, 0] = 99
            ev.save_png(f1_path, arr)

            proc = subprocess.run(
                [
                    sys.executable,
                    "-X",
                    "utf8",
                    "-m",
                    "scripts.m1",
                    "--m1-03",
                    "--verify-godot-only",
                    "--source-m1",
                    str(baseline),
                    "--sentinel-dir",
                    str(out_dir / "sentinels"),
                    "--out",
                    str(out_dir),
                ],
                cwd=ev.ROOT,
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(proc.returncode, 0, "CLI must exit non-zero when Godot verification fails!")

    def test_holdout_suite_strictly_disjoint_and_reproducible(self) -> None:
        old_pairs = {(s["character"], s["part"], s["neighbor"]) for s in ev.OCCLUSION_SPECS}
        holdout_pairs = {(s["character"], s["part"], s["neighbor"]) for s in ms.HOLDOUT_OCCLUSION_SPECS}
        self.assertEqual(len(old_pairs & holdout_pairs), 0)
        self.assertEqual(len(holdout_pairs), 10)

        cases_a = ms.build_holdout_occlusion_cases(ev.DEFAULT_M1_RUN, seed=ms.HOLDOUT_SEED)
        cases_b = ms.build_holdout_occlusion_cases(ev.DEFAULT_M1_RUN, seed=ms.HOLDOUT_SEED)
        for ca, cb in zip(cases_a, cases_b):
            self.assertTrue(np.array_equal(ca.mask, cb.mask))
            self.assertEqual(int(ca.masked_input_rgba[ca.mask].sum()), 0)

    def test_rim_trim_and_smear_guard_blind_to_gt_and_preserves_outside_mask(self) -> None:
        h, w = 48, 48
        # Build synthetic teal interior with a 3px dark brown outline rim touching an eval_mask on right edge
        def _build(gt_rgb: tuple[int, int, int]) -> tuple[np.ndarray, np.ndarray]:
            rgba = np.zeros((h, w, 4), dtype=np.uint8)
            rgba[6:42, 6:30, :] = [90, 120, 120, 255]  # teal interior
            rgba[6:42, 27:30, :] = [50, 42, 38, 255]  # 3px dark brown rim
            mask = np.zeros((h, w), dtype=bool)
            mask[6:42, 30:38] = True
            rgba[mask, :3] = gt_rgb
            rgba[mask, 3] = 255
            return rgba, mask

        rgba_a, mask = _build((255, 0, 255))
        rgba_b, _ = _build((0, 255, 10))
        rim_a = ms.detect_boundary_rim(rgba_a, mask)
        rim_b = ms.detect_boundary_rim(rgba_b, mask)
        self.assertTrue(rim_a["rim_contaminated"])
        self.assertEqual(rim_a["delta_luma"], rim_b["delta_luma"])
        self.assertTrue(np.array_equal(rim_a["rim_mask"], rim_b["rim_mask"]))

        out_a, _, _ = ms.run_telea_rim_trimmed(rgba_a, mask, rgba_a[:, :, 3], rim_a)
        out_b, _, _ = ms.run_telea_rim_trimmed(rgba_b, mask, rgba_b[:, :, 3], rim_b)
        self.assertTrue(np.array_equal(out_a, out_b), "Rim-trimmed Telea leaked GT color!")

        # Must preserve 0 changed RGBA pixels outside eval_mask (including the untouched visible dark rim!)
        chk = ev.check_outside_mask_and_canvas(out_a, rgba_a, mask)
        self.assertTrue(chk["integrity_ok"], f"Rim-trimmed Telea modified pixels outside mask: {chk}")

        # Smear guard must trigger when a dark prediction smears the dark rim
        dark_pred = np.full((h, w, 3), 50, dtype=np.uint8)
        teal_refl = np.full((h, w, 3), [90, 120, 120], dtype=np.uint8)
        decision = ms.evaluate_smear_guard(
            dark_pred, teal_refl, mask, rim_a, telea_trim_rgb=out_a[:, :, :3]
        )
        self.assertTrue(decision["triggered"])
        self.assertIn(decision["action"], ("fallback_telea_rim_trim", "fallback_reflection"))


if __name__ == "__main__":
    unittest.main()
