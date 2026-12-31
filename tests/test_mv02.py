"""Unit and edge-case tests for MV-02 isolated A-pose scan & layer audit."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Tuple

import numpy as np

from processing.multiview_align import save_png, sha256_file, transform_point_fwd, transform_point_inv
from processing.mv02_apose_scan import (
    EXPECTED_APOSE_SHA256,
    ROOT,
    _audit_layers_and_anatomy,
    _compute_matting_audit,
    inventory_cpu_models,
    run_isolated_m05_pipeline,
    validate_mv02_input,
)


def _write_dummy_mv01_manifest(base: Path, w: int = 128, h: int = 192) -> Tuple[Path, Path, str]:
    base.mkdir(parents=True, exist_ok=True)
    norm_dir = base / "normalized"
    norm_dir.mkdir(exist_ok=True)
    img = np.full((h, w, 3), 255, dtype=np.uint8)
    img[20:h - 20, 30:w - 30] = (80, 120, 120)
    ap_path = norm_dir / "apose.png"
    save_png(ap_path, img)
    ap_sha = sha256_file(ap_path)

    manifest = {
        "schema_version": "mv01-multiview-align.v1",
        "common_canvas": {
            "width": w,
            "height": h,
            "target_center_x": w / 2.0,
            "target_top_y": 20.0,
            "target_foot_y": float(h - 21),
        },
        "views": {
            "apose": {
                "path": str(base / "source_apose.png"),
                "dims": [320, 240],
                "file_sha256": "0" * 64,
                "transform": {
                    "scale": 1.0,
                    "tx": -96.0,
                    "ty": 10.0,
                    "forward_matrix_2x3": [[1.0, 0.0, -96.0], [0.0, 1.0, 10.0]],
                    "inverse_matrix_2x3": [[1.0, 0.0, 96.0], [0.0, 1.0, -10.0]],
                },
                "outputs": {
                    "normalized_png": "normalized/apose.png",
                    "normalized_sha256": ap_sha,
                },
            }
        },
    }
    mp = base / "mv01_manifest.json"
    mp.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return mp, ap_path, ap_sha


class TestMV02AposeScan(unittest.TestCase):
    def test_invalid_inputs_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            # 1. Missing manifest
            with self.assertRaises(FileNotFoundError):
                validate_mv02_input(tdir / "missing.json")

            # 2. Valid manifest, then wrong expected SHA
            mp, ap_path, ap_sha = _write_dummy_mv01_manifest(tdir / "mv01")
            info = validate_mv02_input(mp, expected_sha256=ap_sha)
            self.assertEqual(info["apose_sha256"], ap_sha)
            self.assertLess(info["mv01_transform_roundtrip_max_err_px"], 1e-9)

            with self.assertRaises(ValueError):
                validate_mv02_input(mp, expected_sha256="f" * 64)

            # 3. Tamper normalized image -> SHA mismatch vs manifest
            tampered = np.zeros((192, 128, 3), dtype=np.uint8)
            save_png(ap_path, tampered)
            with self.assertRaises(ValueError):
                validate_mv02_input(mp, expected_sha256=None)

            # 4. Wrong manifest schema version
            bad_m = json.loads(mp.read_text(encoding="utf-8"))
            bad_m["schema_version"] = "wrong.v0"
            bad_mp = tdir / "bad_manifest.json"
            bad_mp.write_text(json.dumps(bad_m), encoding="utf-8")
            with self.assertRaises(ValueError):
                validate_mv02_input(bad_mp, expected_sha256=None)

    def test_coordinate_roundtrip_960x1600_to_2688x1512(self) -> None:
        tf = {"scale": 1.0, "tx": -862.5, "ty": 33.0}
        pts = [(0.0, 0.0), (480.0, 106.0), (480.0, 1493.0), (959.0, 1599.0), (612.75, 742.25)]
        for x, y in pts:
            sx, sy = transform_point_inv(tf, x, y)
            bx, by = transform_point_fwd(tf, sx, sy)
            self.assertAlmostEqual(bx, x, places=9)
            self.assertAlmostEqual(by, y, places=9)
        # Known MV-01 anchor check: canvas (480.0, 106.0) <-> source (1342.5, 73.0)
        sx, sy = transform_point_inv(tf, 480.0, 106.0)
        self.assertAlmostEqual(sx, 1342.5, places=9)
        self.assertAlmostEqual(sy, 73.0, places=9)

    def test_isolated_pipeline_pause_resume_no_overwrite_and_latest_untouched(self) -> None:
        latest_auto = ROOT / "runs/auto/latest.json"
        latest_m1 = ROOT / "runs/m1/latest.json"
        before_auto = sha256_file(latest_auto) if latest_auto.exists() else None
        before_m1 = sha256_file(latest_m1) if latest_m1.exists() else None

        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            # Create tiny stub module package inside temp dir
            pkg = tdir / "stub_pkg"
            pkg.mkdir()
            (pkg / "__init__.py").write_text("", encoding="utf-8")
            (pkg / "step_mod.py").write_text(
                "import argparse, json\n"
                "from pathlib import Path\n"
                "p = argparse.ArgumentParser()\n"
                "p.add_argument('inp', nargs='+')\n"
                "p.add_argument('--out', type=Path, required=True)\n"
                "a = p.parse_args()\n"
                "a.out.mkdir(parents=True, exist_ok=True)\n"
                "(a.out / 'done.json').write_text(json.dumps({'inp': a.inp}), encoding='utf-8')\n",
                encoding="utf-8",
            )

            img_p = tdir / "apose.png"
            save_png(img_p, np.full((64, 64, 3), 200, dtype=np.uint8))
            pipe_dir = tdir / "isolated pipe dir"

            stub_steps = [
                ("s1", "stub_pkg.step_mod", ""),
                ("s2", "stub_pkg.step_mod", "s1"),
                ("s3", "stub_pkg.step_mod", "s2"),
            ]

            # 1. Pause after s2
            res1 = run_isolated_m05_pipeline(
                image_path=img_p,
                pipeline_dir=pipe_dir,
                resume=False,
                stop_after="s2",
                steps_override=stub_steps,
                cwd=tdir,
            )
            self.assertEqual(res1["status"], "paused")
            self.assertEqual(res1["executed_steps"], ["s1", "s2"])
            self.assertEqual(res1["resumed_steps"], [])

            # 2. Refuse overwrite when resume=False
            with self.assertRaises(FileExistsError):
                run_isolated_m05_pipeline(
                    image_path=img_p,
                    pipeline_dir=pipe_dir,
                    resume=False,
                    steps_override=stub_steps,
                    cwd=tdir,
                )

            # 3. Resume completes only s3 (skips s1 and s2)
            res2 = run_isolated_m05_pipeline(
                image_path=img_p,
                pipeline_dir=pipe_dir,
                resume=True,
                steps_override=stub_steps,
                cwd=tdir,
            )
            self.assertEqual(res2["status"], "complete")
            self.assertEqual(res2["resumed_steps"], ["s1", "s2"])
            self.assertEqual(res2["executed_steps"], ["s3"])

            # 4. Resume rejected if input file changed
            save_png(img_p, np.full((64, 64, 3), 123, dtype=np.uint8))
            with self.assertRaises(ValueError):
                run_isolated_m05_pipeline(
                    image_path=img_p,
                    pipeline_dir=pipe_dir,
                    resume=True,
                    steps_override=stub_steps,
                    cwd=tdir,
                )

        # Protected latest pointers must remain untouched
        self.assertEqual(sha256_file(latest_auto) if latest_auto.exists() else None, before_auto)
        self.assertEqual(sha256_file(latest_m1) if latest_m1.exists() else None, before_m1)

    def test_layer_accounting_bilateral_and_matting_audit(self) -> None:
        h, w = 100, 100
        fg = np.zeros((h, w, 4), dtype=np.uint8)
        fg[20:80, 30:70] = (90, 130, 120, 255)
        # Bright semi-transparent fringe pixel on boundary (halo check)
        fg[19, 30:40] = (245, 245, 245, 120)

        # Split fg into 3 named layers + 1 residual (no overlap, missing other M1 layers -> no empty layers forced)
        l_torso = np.zeros_like(fg)
        l_torso[20:60, 40:60] = fg[20:60, 40:60]
        l_left_arm = np.zeros_like(fg)
        l_left_arm[20:60, 60:70] = fg[20:60, 60:70]   # viewer RIGHT (+x) = character's left
        l_right_arm = np.zeros_like(fg)
        l_right_arm[20:60, 30:40] = fg[20:60, 30:40]  # viewer LEFT (-x) = character's right

        residual = np.zeros_like(fg)
        residual[60:80, 30:70] = fg[60:80, 30:70]
        residual[19, 30:40] = fg[19, 30:40]

        layers = {
            "torso": l_torso,
            "left_upper_arm": l_left_arm,
            "right_upper_arm": l_right_arm,
        }
        empty_m = np.zeros((h, w), dtype=bool)
        audit = _audit_layers_and_anatomy(
            layers_rgba=layers,
            residual_rgba=residual,
            fg_rgba=fg,
            pending_mask=empty_m,
            disputed_mask=empty_m,
            unknown_mask=empty_m,
            trial_doc={"split": {}},
            geom_doc={},
        )
        pa = audit["pixel_accounting"]
        self.assertTrue(pa["reassembly_integrity_ok"])
        self.assertFalse(pa["semantic_label_accuracy_verified"])
        self.assertEqual(pa["overlap_total_with_residual_px"], 0)
        self.assertEqual(pa["before_residual_vs_fg"]["differing_rgba_pixels"], 810)
        self.assertEqual(pa["after_residual_vs_fg"]["differing_rgba_pixels"], 0)
        self.assertEqual(audit["m1_front_18_comparison"]["exported_named_layers_count"], 3)
        self.assertEqual(len(audit["m1_front_18_comparison"]["missing_expected"]), 15)
        self.assertTrue(audit["bilateral_body_convention_check"]["all_present_pairs_consistent"])

        # Swapping left_upper_arm and right_upper_arm must flag bilateral inconsistency
        swapped = {
            "torso": l_torso,
            "left_upper_arm": l_right_arm,
            "right_upper_arm": l_left_arm,
        }
        audit_sw = _audit_layers_and_anatomy(
            layers_rgba=swapped,
            residual_rgba=residual,
            fg_rgba=fg,
            pending_mask=empty_m,
            disputed_mask=empty_m,
            unknown_mask=empty_m,
            trial_doc={"split": {}},
            geom_doc={},
        )
        self.assertFalse(audit_sw["bilateral_body_convention_check"]["all_present_pairs_consistent"])

        # Matting audit catches bright white halo fringe
        ma = _compute_matting_audit(fg, mv01_mask=(fg[:, :, 3] >= 128).astype(np.uint8) * 255)
        self.assertEqual(ma["bright_fringe_luma_ge220_px"], 10)
        self.assertEqual(ma["very_bright_white_halo_rgb_ge235_px"], 10)
        self.assertAlmostEqual(ma["vs_mv01_geometric_mask_reference"]["opaque_iou_vs_mv01"], 1.0, places=5)

    def test_workspace_cpu_models_inventory_and_mv01_input(self) -> None:
        mp = ROOT / "runs/mv-01/20261230-mv01-final/run_1/mv01_manifest.json"
        if not (mp.exists() and (ROOT / "models/pose.onnx").exists()):
            self.skipTest("Workspace models or MV-01 manifest not present.")
        inv = inventory_cpu_models(root=ROOT, canvas_wh=(960, 1600))
        self.assertEqual(inv["model_count"], 8)
        self.assertTrue(inv["offline_mode"])
        info = validate_mv02_input(mp, expected_sha256=EXPECTED_APOSE_SHA256)
        self.assertEqual(info["apose_dims"], [960, 1600])
        self.assertLess(info["mv01_transform_roundtrip_max_err_px"], 1e-9)


if __name__ == "__main__":
    unittest.main()
