"""Automated verification tests for M1-01 recovery quality evaluation.

Covers:
  - Godot gap recalculation exact match vs summary.json
  - Anti-leakage (mutating GT inside mask leaves solver inputs & outputs bit-identical,
    including masks touching all four image borders on non-multiple-of-8 canvases)
  - Zero RGBA modification outside mask and strict canvas preservation
  - LaMa checkpoint path + SHA-256 enforcement (rejecting arbitrary checkpoints)
  - End-to-end isolated LaMa subprocess anti-leakage & outside-mask preservation test
"""

from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path

import numpy as np

from scripts import evaluate_m1_recovery as ev


def _make_synthetic_layer_with_border_mask(
    h: int = 37, w: int = 29, mask_fill_rgb: tuple[int, int, int] = (200, 40, 220)
) -> tuple[np.ndarray, np.ndarray]:
    """Create an odd-sized RGBA layer with visible opaque donor and a border-touching mask."""
    yy, xx = np.mgrid[0:h, 0:w]
    rgba = np.zeros((h, w, 4), dtype=np.uint8)
    # Donor occupies almost entire canvas (touching all 4 borders) with partial transparent corner
    part = np.ones((h, w), dtype=bool)
    part[0:6, w - 6 : w] = False  # transparent exterior patch
    rgba[part, 0] = (40 + xx[part] * 5) % 256
    rgba[part, 1] = (80 + yy[part] * 4) % 256
    rgba[part, 2] = 160
    rgba[part, 3] = 255

    # Mask touches top-left (y=0, x=0) AND bottom-right (y=h-1, x=w-1) borders
    mask = np.zeros((h, w), dtype=bool)
    mask[0:6, 0:6] = True
    mask[h - 6 : h, w - 6 : w] = True
    mask &= part

    # Paint chosen ground truth RGB inside mask (must NEVER leak to solvers)
    rgba[mask, 0] = mask_fill_rgb[0]
    rgba[mask, 1] = mask_fill_rgb[1]
    rgba[mask, 2] = mask_fill_rgb[2]
    rgba[mask, 3] = 255
    return rgba, mask


class M1RecoveryTests(unittest.TestCase):
    def test_godot_gap_recalculation_matches_summary(self) -> None:
        res = ev.verify_godot_gaps(ev.DEFAULT_M1_RUN)
        self.assertTrue(res["exact_match"], f"Unexpected discrepancies: {res['discrepancies']}")
        front = res["characters"]["front"]["grand_totals"]
        crossed = res["characters"]["crossed"]["grand_totals"]
        self.assertEqual(front["near_before"], 42470)
        self.assertEqual(front["near_after"], 17321)
        self.assertEqual(crossed["near_before"], 1462)
        self.assertEqual(crossed["near_after"], 789)
        self.assertEqual(res["characters"]["front"]["layer_count"], 18)
        self.assertEqual(res["characters"]["crossed"]["layer_count"], 1)

    def test_occlusion_cases_reproducible_and_separated(self) -> None:
        cases_a = ev.build_occlusion_cases(ev.DEFAULT_M1_RUN, seed=ev.DEFAULT_SEED)
        cases_b = ev.build_occlusion_cases(ev.DEFAULT_M1_RUN, seed=ev.DEFAULT_SEED)
        self.assertEqual(len(cases_a), len(cases_b))
        parts = {(c.character, c.part) for c in cases_a}
        self.assertIn(("front", "torso"), parts)
        self.assertIn(("front", "belt"), parts)
        self.assertIn(("front", "left_thigh"), parts)
        self.assertIn(("front", "right_thigh"), parts)
        self.assertIn(("crossed", "rear_hem"), parts)
        classes = {c.texture_class for c in cases_a}
        self.assertEqual(classes, {"flat", "textured"})

        for ca, cb in zip(cases_a, cases_b):
            self.assertEqual(ca.region_id, cb.region_id)
            self.assertTrue(np.array_equal(ca.mask, cb.mask))
            self.assertTrue(np.array_equal(ca.masked_input_rgba, cb.masked_input_rgba))
            # Ground truth inside masked input must be strictly all zeros
            self.assertEqual(int(ca.masked_input_rgba[ca.mask].sum()), 0)

    def test_no_ground_truth_leakage_reflection_and_telea(self) -> None:
        rgba_a, mask = _make_synthetic_layer_with_border_mask(37, 29, (255, 0, 255))
        rgba_b, _ = _make_synthetic_layer_with_border_mask(37, 29, (0, 255, 10))
        alpha_a = rgba_a[:, :, 3].copy()

        # Even if caller passes raw RGBA directly, adapters defensively clear mask first
        out_ra, fill_ra, _ = ev.run_reflection_adapter(rgba_a, mask, limit_px=8, target_alpha=alpha_a)
        out_rb, fill_rb, _ = ev.run_reflection_adapter(rgba_b, mask, limit_px=8, target_alpha=alpha_a)
        self.assertTrue(np.array_equal(fill_ra, fill_rb))
        self.assertTrue(np.array_equal(out_ra, out_rb))

        out_ta, fill_ta, _ = ev.run_telea_adapter(rgba_a, mask, target_alpha=alpha_a, radius=3)
        out_tb, fill_tb, _ = ev.run_telea_adapter(rgba_b, mask, target_alpha=alpha_a, radius=3)
        self.assertTrue(np.array_equal(fill_ta, fill_tb))
        self.assertTrue(np.array_equal(out_ta, out_tb))

        # Check 0 outside-mask RGBA changes and exact canvas shape
        for out_arr in (out_ra, out_ta):
            chk = ev.check_outside_mask_and_canvas(out_arr, rgba_a, mask)
            self.assertTrue(chk["integrity_ok"], f"Integrity check failed: {chk}")

    def test_no_ground_truth_leakage_lama_preprocessing_all_four_edges(self) -> None:
        rgba_a, mask = _make_synthetic_layer_with_border_mask(37, 29, (255, 0, 255))
        rgba_b, _ = _make_synthetic_layer_with_border_mask(37, 29, (12, 240, 33))

        img_pa, m_pa, hw_a = ev.prepare_lama_tensors(rgba_a, mask, pad_modulo=8)
        img_pb, m_pb, hw_b = ev.prepare_lama_tensors(rgba_b, mask, pad_modulo=8)

        self.assertEqual(hw_a, (37, 29))
        self.assertEqual(hw_b, (37, 29))
        self.assertEqual(img_pa.shape, (40, 32, 3))
        self.assertEqual(m_pa.shape, (40, 32))
        self.assertTrue(np.array_equal(img_pa, img_pb), "LaMa input RGB leaked GT inside border mask!")
        self.assertTrue(np.array_equal(m_pa, m_pb))
        # Every unknown/masked pixel in padded RGB tensor must be strictly 0
        self.assertEqual(int(img_pa[m_pa > 0].sum()), 0)

        # Verify composite_lama_output preserves canvas, alpha, and 0 changed pixels outside mask
        fake_raw_pred = np.full((40, 32, 3), 123, dtype=np.uint8)
        comp = ev.composite_lama_output(
            ev.prepare_masked_input(rgba_a, mask), mask, fake_raw_pred, rgba_a[:, :, 3]
        )
        chk = ev.check_outside_mask_and_canvas(comp, rgba_a, mask)
        self.assertTrue(chk["integrity_ok"], f"Composite integrity failed: {chk}")
        self.assertTrue(np.array_equal(comp[:, :, 3], rgba_a[:, :, 3]))

    def test_lama_checkpoint_verification_rejects_arbitrary_path(self) -> None:
        digest = ev.verify_lama_checkpoint(ev.LAMA_CKPT_PATH)
        self.assertEqual(digest, ev.EXPECTED_LAMA_CKPT_SHA256)

        with tempfile.TemporaryDirectory() as tmp:
            fake_ckpt = Path(tmp) / "best.ckpt"
            fake_ckpt.write_bytes(b"not a real checkpoint")
            with self.assertRaises(ValueError):
                ev.verify_lama_checkpoint(fake_ckpt)

    def test_lama_subprocess_end_to_end_border_leak_and_outside_mask(self) -> None:
        rgba_a, mask = _make_synthetic_layer_with_border_mask(37, 29, (255, 0, 255))
        rgba_b, _ = _make_synthetic_layer_with_border_mask(37, 29, (0, 255, 0))

        def _make_case(rid: str, arr: np.ndarray) -> ev.OcclusionCase:
            return ev.OcclusionCase(
                region_id=rid,
                character="synthetic",
                part="border_test",
                neighbor="edge",
                strip_width_px=6,
                reflection_limit_px=6,
                texture_class="flat",
                note="border anti-leakage test",
                seed=ev.DEFAULT_SEED,
                canvas_hw=(37, 29),
                mask=mask,
                masked_input_rgba=ev.prepare_masked_input(arr, mask),
                orig_alpha=arr[:, :, 3].copy(),
                gt_rgb_only=arr[:, :, :3].copy(),
                orig_rgba_for_scoring=arr.copy(),
                metadata={},
            )

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            cases = [_make_case("gt_magenta", rgba_a), _make_case("gt_green", rgba_b)]
            res = ev.run_lama_batch_subprocess(cases, tmp_dir, seed=ev.DEFAULT_SEED)
            self.assertEqual(res.get("status"), "ok", f"LaMa subprocess failed: {res}")
            self.assertEqual(res["ckpt_sha256_verified"], ev.EXPECTED_LAMA_CKPT_SHA256)

            reg_a = res["regions"]["gt_magenta"]
            reg_b = res["regions"]["gt_green"]
            self.assertEqual(reg_a["input_tensor_sha256"], reg_b["input_tensor_sha256"])

            out_a = ev.load_rgba(tmp_dir / "lama_worker" / "gt_magenta_out_rgba.png")
            out_b = ev.load_rgba(tmp_dir / "lama_worker" / "gt_green_out_rgba.png")
            self.assertTrue(np.array_equal(out_a, out_b), "LaMa output differed when GT inside mask changed!")

            chk = ev.check_outside_mask_and_canvas(out_a, rgba_a, mask)
            self.assertTrue(chk["integrity_ok"], f"LaMa modified outside mask or canvas: {chk}")
            self.assertTrue(np.array_equal(out_a[:, :, 3], rgba_a[:, :, 3]))


if __name__ == "__main__":
    unittest.main()
