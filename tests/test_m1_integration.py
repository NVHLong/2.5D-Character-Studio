"""Integration and regression tests for M1-02 regional recovery.

Covers:
  - Legacy M1 mode regression (default behavior & reflection output unchanged)
  - Purely structural (part, occluder) hybrid routing (no image-name/coordinate/GT-color peeking)
  - Deterministic overlap priority resolution (no pixel blended twice)
  - Strict mask bounds, alpha preservation, and zero occluder color leakage
  - Automatic fallback to Telea when LaMa checkpoint is missing, arbitrary, or corrupt
  - Exact unique-position deduplication (averaging overlapping visits per (char, part, y, x) first)
"""

from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

from scripts import evaluate_m1_recovery as ev
from scripts import m1
from scripts import m1_recovery as mr


class M1IntegrationTests(unittest.TestCase):
    def test_legacy_m1_reconstruct_matches_pilot_baseline(self) -> None:
        deps = (ev.ROOT / "models" / "vitpose-deps").resolve()
        if str(deps) not in sys.path:
            sys.path.insert(0, str(deps))
        src_front = ev.DEFAULT_M1_RUN / "front"
        layers = {
            p.stem: m1.rgba(p)
            for p in sorted((src_front / "layers").glob("*.png"))
            if p.stem != "residual"
        }
        patches = m1.reconstruct(layers, "front")
        expected_dir = src_front / "recovered"
        expected_names = {p.stem for p in expected_dir.glob("*.png")}
        self.assertEqual(set(patches.keys()), expected_names)
        for name, patch in patches.items():
            ref = m1.rgba(expected_dir / f"{name}.png")
            self.assertTrue(np.array_equal(patch, ref), f"Legacy reflection drifted on front/{name}")

    def test_hybrid_routing_purely_structural(self) -> None:
        # LaMa regions
        for part, occ in [
            ("torso", "belt"),
            ("torso", "left_upper_arm"),
            ("torso", "right_upper_arm"),
            ("torso", "neck"),
            ("left_thigh", "hem"),
            ("right_thigh", "hem"),
            ("rear_hem", "bag"),
        ]:
            method, _reason, _prio = mr.select_hybrid_method(part, occ)
            self.assertEqual(method, "lama", f"Expected lama for ({part}, {occ}), got {method}")

        # Telea regions
        for part, occ in [
            ("belt", "torso"),
            ("belt", "hem"),
            ("left_thigh", "left_shin"),
            ("right_thigh", "right_shin"),
            ("left_shin", "left_thigh"),
            ("right_shin", "right_thigh"),
            ("rear_hem", "hem"),
        ]:
            method, _reason, _prio = mr.select_hybrid_method(part, occ)
            self.assertEqual(method, "telea", f"Expected telea for ({part}, {occ}), got {method}")

        # Unverified regions must remain reflection
        for part, occ in [
            ("face", "hair"),
            ("neck", "face"),
            ("left_upper_arm", "torso"),
            ("right_forearm", "right_hand"),
            ("left_boot", "left_shin"),
            ("hem", "belt"),
            ("rear_hem", "right_thigh"),
        ]:
            method, _reason, _prio = mr.select_hybrid_method(part, occ)
            self.assertEqual(method, "reflection", f"Expected reflection for ({part}, {occ}), got {method}")

        # Thin donor geometry triggers narrow-strip Telea even for unverified part
        thin_donor = np.zeros((40, 40), dtype=bool)
        thin_donor[10:15, 5:35] = True  # height 5 px -> max radius ~3 px <= 6 px
        method, _reason, _prio = mr.select_hybrid_method("ribbon", "cape", donor_opaque=thin_donor)
        self.assertEqual(method, "telea")

    def test_overlap_priority_no_double_blending(self) -> None:
        h, w = 32, 32
        mask_a = np.zeros((h, w), dtype=bool)
        mask_b = np.zeros((h, w), dtype=bool)
        mask_a[4:16, 4:16] = True  # 144 px, priority 20 (higher)
        mask_b[10:22, 10:22] = True  # 144 px, priority 50 (lower), overlaps 6x6 = 36 px

        resolved, overlap_px = mr.resolve_disjoint_regions(
            [
                {"occluder": "hem", "mask": mask_b, "requested_method": "lama", "reason": "b", "priority": 50},
                {"occluder": "shin", "mask": mask_a, "requested_method": "telea", "reason": "a", "priority": 20},
            ],
            (h, w),
        )
        self.assertEqual(overlap_px, 36)
        by_occ = {r["occluder"]: r for r in resolved}
        self.assertEqual(by_occ["shin"]["assigned_pixels"], 144)
        self.assertEqual(by_occ["shin"]["overlap_dropped_pixels"], 0)
        self.assertEqual(by_occ["hem"]["assigned_pixels"], 108)
        self.assertEqual(by_occ["hem"]["overlap_dropped_pixels"], 36)
        # Disjointness & exact union preservation
        self.assertEqual(int((by_occ["shin"]["assigned_mask"] & by_occ["hem"]["assigned_mask"]).sum()), 0)
        self.assertTrue(
            np.array_equal(
                by_occ["shin"]["assigned_mask"] | by_occ["hem"]["assigned_mask"],
                mask_a | mask_b,
            )
        )

    def test_unique_position_deduplication_averages_duplicates_first(self) -> None:
        h, w = 8, 8
        m1_arr = np.zeros((h, w), dtype=bool)
        m2_arr = np.zeros((h, w), dtype=bool)
        m1_arr[2, 2] = True  # unique to case 1, error = 0
        m1_arr[3, 3] = True  # shared pixel, error = 10 in case 1
        m2_arr[3, 3] = True  # shared pixel, error = 30 in case 2

        gt = np.zeros((h, w, 3), dtype=np.uint8)
        p1 = np.zeros((h, w, 3), dtype=np.uint8)
        p2 = np.zeros((h, w, 3), dtype=np.uint8)
        p1[3, 3] = [10, 10, 10]
        p2[3, 3] = [30, 30, 30]

        dummy_bc = {"seam_edges": 0, "seam_jump_mae_rgb": None, "gt_seam_jump_mae_rgb": None, "seam_gradient_error_rgb": None}
        items = [
            {
                "character": "front",
                "part": "belt",
                "mask": m1_arr,
                "common_mask": m1_arr,
                "gt_rgb": gt,
                "preds": {"hybrid": p1},
                "filled": {"hybrid": m1_arr},
                "boundary_common": {"hybrid": dummy_bc},
                "infer_s": {"hybrid": 0.1},
            },
            {
                "character": "front",
                "part": "belt",
                "mask": m2_arr,
                "common_mask": m2_arr,
                "gt_rgb": gt,
                "preds": {"hybrid": p2},
                "filled": {"hybrid": m2_arr},
                "boundary_common": {"hybrid": dummy_bc},
                "infer_s": {"hybrid": 0.2},
            },
        ]
        agg = mr._aggregate_visits_and_unique(items, "hybrid")
        self.assertEqual(agg["total_mask_visits"], 3)
        self.assertEqual(agg["duplicate_filled_visits"], 1)
        self.assertAlmostEqual(agg["own_filled_by_visit"]["mae_rgb"], 13.333, places=3)
        self.assertEqual(agg["own_filled_by_unique_position"]["unique_positions"], 2)
        self.assertAlmostEqual(agg["own_filled_by_unique_position"]["mae_rgb"], 10.0, places=3)

    def test_lama_fallback_to_telea_on_invalid_checkpoint_real_and_synthetic(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            bad_ckpt = tmp_dir / "fake_best.ckpt"
            bad_ckpt.write_bytes(b"corrupt checkpoint payload")

            # 1. Real pilot branch hybrid fallback
            branch_dir = tmp_dir / "hybrid_fallback"
            res = mr.build_real_pilot_branch(
                ev.DEFAULT_M1_RUN, branch_dir, mode="hybrid", seed=ev.DEFAULT_SEED, lama_ckpt_path=bad_ckpt
            )
            self.assertTrue(res["fallback_triggered"])
            self.assertEqual(res["process_resources"]["lama_subprocess"]["status"], "error")
            self.assertEqual(res["characters"]["front"]["pixels_by_applied_method"]["lama"], 0)
            self.assertEqual(res["characters"]["crossed"]["pixels_by_applied_method"]["lama"], 0)
            # LaMa-requested pixels must have fallen back to Telea
            self.assertGreater(res["characters"]["front"]["pixels_by_applied_method"]["telea"], 0)
            self.assertGreater(res["characters"]["crossed"]["pixels_by_applied_method"]["telea"], 0)
            # Shared mask & alpha integrity preserved
            for who in ("front", "crossed"):
                for mp in (ev.DEFAULT_M1_RUN / who / "masks").glob("*.png"):
                    mask_u8 = np.array(ev.Image.open(mp).convert("L"))
                    rec = ev.load_rgba(branch_dir / who / "recovered" / mp.name)
                    self.assertTrue(np.array_equal(rec[:, :, 3], mask_u8))
                    self.assertEqual(int(rec[mask_u8 == 0].sum()), 0)

            # 2. Synthetic hybrid benchmark fallback
            synth = mr.run_synthetic_hybrid_benchmark(
                ev.DEFAULT_M1_RUN, tmp_dir / "synth_fb", seed=ev.DEFAULT_SEED, lama_ckpt_path=bad_ckpt
            )
            self.assertTrue(synth["fallback_triggered"])
            for c in synth["cases"]:
                if c["hybrid_routing"]["requested_method"] == "lama":
                    self.assertEqual(c["hybrid_routing"]["applied_method"], "telea")
                    self.assertIsNotNone(c["hybrid_routing"]["fallback_reason"])
            # When all LaMa cases fall back to Telea, hybrid MAE must match Telea MAE exactly
            self.assertEqual(
                synth["aggregates"]["hybrid"]["own_filled_by_unique_position"]["mae_rgb"],
                synth["aggregates"]["telea"]["own_filled_by_unique_position"]["mae_rgb"],
            )

    def test_no_occluder_color_leakage_on_real_branch(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            # Create a mutated copy of crossed where occluder 'bag' RGB is neon magenta
            src_a = tmp_dir / "src_a"
            src_b = tmp_dir / "src_b"
            shutil.copytree(ev.DEFAULT_M1_RUN, src_a)
            shutil.copytree(ev.DEFAULT_M1_RUN, src_b)

            bag_path = src_b / "crossed" / "layers" / "bag.png"
            bag_arr = ev.load_rgba(bag_path)
            bag_arr[bag_arr[:, :, 3] > 0, :3] = [255, 0, 255]
            ev.save_png(bag_path, bag_arr)

            out_a = tmp_dir / "out_a"
            out_b = tmp_dir / "out_b"
            mr.build_real_pilot_branch(src_a, out_a, mode="telea", seed=ev.DEFAULT_SEED)
            mr.build_real_pilot_branch(src_b, out_b, mode="telea", seed=ev.DEFAULT_SEED)

            rec_a = ev.load_rgba(out_a / "crossed" / "recovered" / "rear_hem.png")
            rec_b = ev.load_rgba(out_b / "crossed" / "recovered" / "rear_hem.png")
            self.assertTrue(
                np.array_equal(rec_a, rec_b),
                "Telea recovery leaked RGB color from occluder layer 'bag'!",
            )


if __name__ == "__main__":
    unittest.main()
