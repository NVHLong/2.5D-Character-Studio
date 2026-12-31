"""Unit and edge-case tests for MV-01 multi-view normalization & alignment."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from typing import Dict, Tuple

import numpy as np

from processing.multiview_align import (
    SLOT_ORDER,
    VIEW_ORDER,
    check_view_orientation,
    compute_common_canvas_and_transforms,
    extract_measurement_mask,
    measure_alignment_anchors,
    measure_independent_landmarks,
    run_mv01_pipeline,
    save_png,
    sha256_file,
    transform_point_fwd,
    transform_point_inv,
)

ROOT = Path(__file__).resolve().parent.parent


def _draw_synthetic_character(
    w: int,
    h: int,
    cx: int,
    top_y: int,
    char_h: int,
    view_id: str,
    add_watermark: bool = False,
    add_enclosed_arm_gap: bool = False,
) -> np.ndarray:
    """Create a synthetic character on pure white background with known anatomical bands.

    Garment colors (RGB):
    - Hair/head: dark brown (70, 50, 40)
    - Teal tunic: (45, 130, 125)
    - Brown leather belt & boots: (120, 72, 42)
    - Dark tights: (42, 44, 52)
    """
    img = np.full((h, w, 3), 255, dtype=np.uint8)
    s = char_h / 400.0  # reference height 400 px

    def ry(f: float) -> int:
        return top_y + int(round(f * char_h))

    def rx(dx: float) -> int:
        return cx + int(round(dx * s))

    # Head (0%..13%)
    if view_id == "left_side":
        # Character's LEFT body side visible -> faces viewer LEFT (-X): nose & chest protrude left
        img[ry(0.00):ry(0.13), rx(-22):rx(18)] = (70, 50, 40)
        img[ry(0.06):ry(0.12), rx(-34):rx(-22)] = (210, 175, 150)  # nose/face -X
    elif view_id == "right_side":
        # Character's RIGHT body side visible -> faces viewer RIGHT (+X): nose & chest protrude right
        img[ry(0.00):ry(0.13), rx(-18):rx(22)] = (70, 50, 40)
        img[ry(0.06):ry(0.12), rx(22):rx(34)] = (210, 175, 150)  # nose/face +X
    else:
        img[ry(0.00):ry(0.13), rx(-20):rx(20)] = (70, 50, 40)

    # Neck (13%..16%)
    img[ry(0.13):ry(0.16), rx(-10):rx(10)] = (210, 175, 150)

    # Teal tunic upper + lower (16%..58%)
    if view_id == "left_side":
        img[ry(0.16):ry(0.58), rx(-18):rx(18)] = (45, 130, 125)
        img[ry(0.22):ry(0.30), rx(-26):rx(-18)] = (45, 130, 125)  # chest -X
    elif view_id == "right_side":
        img[ry(0.16):ry(0.58), rx(-18):rx(18)] = (45, 130, 125)
        img[ry(0.22):ry(0.30), rx(18):rx(26)] = (45, 130, 125)  # chest +X
    else:
        img[ry(0.16):ry(0.19), rx(-12):rx(12)] = (45, 130, 125)  # collar
        img[ry(0.19):ry(0.58), rx(-34):rx(34)] = (45, 130, 125)  # shoulders + torso + skirt
        # Gold embroidery stripe on chest
        img[ry(0.24):ry(0.30), rx(-14):rx(14)] = (215, 180, 75)

    # Arms
    if view_id == "apose":
        # Intentionally asymmetric right arm extended further to test torso_axis_x stability!
        img[ry(0.20):ry(0.28), rx(-105):rx(-34)] = (45, 130, 125)
        img[ry(0.20):ry(0.28), rx(34):rx(135)] = (45, 130, 125)
    elif view_id in ("front", "back"):
        if add_enclosed_arm_gap:
            # Closed loop arm touching shoulder & hip -> creates genuine enclosed pure-white gap
            img[ry(0.20):ry(0.24), rx(-50):rx(-30)] = (45, 130, 125)  # top shoulder bridge
            img[ry(0.20):ry(0.48), rx(-52):rx(-44)] = (45, 130, 125)  # outer arm
            img[ry(0.44):ry(0.48), rx(-50):rx(-30)] = (45, 130, 125)  # hand touching hip
            img[ry(0.20):ry(0.24), rx(30):rx(50)] = (45, 130, 125)
            img[ry(0.20):ry(0.48), rx(44):rx(52)] = (45, 130, 125)
            img[ry(0.44):ry(0.48), rx(30):rx(50)] = (45, 130, 125)
        else:
            img[ry(0.20):ry(0.48), rx(-46):rx(-35)] = (45, 130, 125)
            img[ry(0.20):ry(0.48), rx(35):rx(46)] = (45, 130, 125)

    # Brown leather belt (36%..40% -> center 38%)
    bw = 18 if view_id in ("left_side", "right_side") else 34
    img[ry(0.36):ry(0.40), rx(-bw):rx(bw)] = (120, 72, 42)

    # Legs / dark tights (55%..83%)
    if view_id in ("left_side", "right_side"):
        img[ry(0.58):ry(0.83), rx(-16):rx(16)] = (42, 44, 52)
    else:
        # Genuine gap between legs starting at 55% (except back skirt covers down to 60%)
        crotch_f = 0.60 if view_id == "back" else 0.55
        if view_id == "back":
            img[ry(0.55):ry(0.60), rx(-30):rx(30)] = (45, 130, 125)
        else:
            # Arch cut at front hem revealing inner-thigh split at 55%
            img[ry(0.55):ry(0.58), rx(-6):rx(6)] = (255, 255, 255)
        img[ry(crotch_f):ry(0.83), rx(-24):rx(-8)] = (42, 44, 52)
        img[ry(crotch_f):ry(0.83), rx(8):rx(24)] = (42, 44, 52)
        # Slight knee taper around 69%
        img[ry(0.67):ry(0.71), rx(-24):rx(-22)] = (255, 255, 255)
        img[ry(0.67):ry(0.71), rx(22):rx(24)] = (255, 255, 255)

    # Brown boots (83%..100%)
    if view_id == "left_side":
        img[ry(0.83):ry(1.00), rx(-16):rx(16)] = (120, 72, 42)
        img[ry(0.95):ry(1.00), rx(-38):rx(-16)] = (120, 72, 42)  # toes -X
    elif view_id == "right_side":
        img[ry(0.83):ry(1.00), rx(-16):rx(16)] = (120, 72, 42)
        img[ry(0.95):ry(1.00), rx(16):rx(38)] = (120, 72, 42)  # toes +X
    else:
        img[ry(0.83):ry(1.00), rx(-24):rx(-8)] = (120, 72, 42)
        img[ry(0.83):ry(1.00), rx(8):rx(24)] = (120, 72, 42)

    if add_watermark:
        # Distant bottom-right corner mark + faint smudge
        img[h - 36:h - 14, w - 36:w - 14] = (205, 205, 205)
        img[10:20, 10:22] = (246, 246, 246)

    return img


def _build_synthetic_workspace(
    base_dir: Path,
    swap_left_right: bool = False,
    add_watermarks: bool = True,
) -> Dict[str, Path]:
    """Create a full synthetic MV-01 bundle (A-pose, 2x2 sheet, four_views.json, ref_front)."""
    base_dir.mkdir(parents=True, exist_ok=True)
    bundle_dir = base_dir / "bundle"
    img_dir = bundle_dir / "images"
    img_dir.mkdir(parents=True, exist_ok=True)

    # A-pose at 2x scale (800x600, char_h=440)
    apose = _draw_synthetic_character(800, 600, cx=390, top_y=60, char_h=440, view_id="apose", add_watermark=add_watermarks)
    apose_path = base_dir / "front_apose.png"
    save_png(apose_path, apose)

    # 4 turnaround slots at 1x scale (400x300, char_h=220 -> requires ~2.0x upscale!)
    qw, qh = 400, 300
    slot_arrays = {
        "front": _draw_synthetic_character(qw, qh, cx=195, top_y=36, char_h=220, view_id="front", add_enclosed_arm_gap=True),
        "back": _draw_synthetic_character(qw, qh, cx=205, top_y=32, char_h=220, view_id="back"),
        "left_side": _draw_synthetic_character(qw, qh, cx=210, top_y=30, char_h=220, view_id="left_side"),
        "right_side": _draw_synthetic_character(qw, qh, cx=190, top_y=30, char_h=220, view_id="right_side", add_watermark=add_watermarks),
    }

    sheet = np.zeros((qh * 2, qw * 2, 3), dtype=np.uint8)
    sheet[0:qh, 0:qw] = slot_arrays["front"]
    sheet[0:qh, qw:2 * qw] = slot_arrays["back"]
    sheet[qh:2 * qh, 0:qw] = slot_arrays["left_side"]
    sheet[qh:2 * qh, qw:2 * qw] = slot_arrays["right_side"]
    sheet_path = base_dir / "turnaround_2x2.png"
    save_png(sheet_path, sheet)

    slots_json = []
    for sid in SLOT_ORDER:
        src_sid = sid
        if swap_left_right and sid == "left_side":
            src_sid = "right_side"
        elif swap_left_right and sid == "right_side":
            src_sid = "left_side"
        sp = img_dir / f"slot_{sid}.png"
        save_png(sp, slot_arrays[src_sid])
        slots_json.append(
            {
                "slot_id": sid,
                "rel_path": f"images/slot_{sid}.png",
                "dims": [qw, qh],
                "file_sha256": sha256_file(sp),
                "status": "assigned",
            }
        )

    bundle_json = {
        "schema_version": "studio-four-views.v1",
        "version_id": "synthetic-mv01-v1",
        "left_right_convention": "character_body_visible_side",
        "slots": slots_json,
    }
    bundle_path = bundle_dir / "four_views.json"
    with open(bundle_path, "w", encoding="utf-8") as f:
        json.dump(bundle_json, f, indent=2)

    ref_arr = _draw_synthetic_character(240, 360, cx=120, top_y=30, char_h=280, view_id="front")
    ref_path = base_dir / "ref_front.png"
    save_png(ref_path, ref_arr)

    return {
        "apose": apose_path,
        "bundle": bundle_path,
        "sheet": sheet_path,
        "ref_front": ref_path,
    }


class TestMV01Alignment(unittest.TestCase):
    def test_blank_image_rejected(self) -> None:
        blank = np.full((300, 300, 3), 255, dtype=np.uint8)
        with self.assertRaises(ValueError):
            extract_measurement_mask(blank)

    def test_external_watermark_excluded_and_natural_gaps_preserved(self) -> None:
        clean = _draw_synthetic_character(
            400, 300, cx=200, top_y=30, char_h=220, view_id="front",
            add_watermark=False, add_enclosed_arm_gap=True,
        )
        noisy = _draw_synthetic_character(
            400, 300, cx=200, top_y=30, char_h=220, view_id="front",
            add_watermark=True, add_enclosed_arm_gap=True,
        )
        m_clean = extract_measurement_mask(clean)
        m_noisy = extract_measurement_mask(noisy)

        # External watermark & faint border smudge removed; exact pixel match with clean mask!
        self.assertGreaterEqual(m_noisy["removed_noise_components"], 1)
        self.assertGreater(m_noisy["removed_noise_pixels"], 0)
        self.assertTrue(np.array_equal(m_clean["mask"], m_noisy["mask"]))

        # Enclosed arm-to-torso natural gap preserved (not filled)
        self.assertGreater(m_noisy["enclosed_gap_pixels"], 0)

        # Leg gap at 65% height preserved (center pixel between legs is 0)
        y_leg = 30 + int(round(0.65 * 220))
        self.assertEqual(int(m_noisy["mask"][y_leg, 200]), 0)

        # Anchors identical to 0.00 px
        a_clean = measure_alignment_anchors(m_clean["mask"])
        a_noisy = measure_alignment_anchors(m_noisy["mask"])
        self.assertEqual(a_clean["bbox_xyxy"], a_noisy["bbox_xyxy"])
        self.assertEqual(a_clean["torso_axis_x"], a_noisy["torso_axis_x"])

    def test_torso_axis_ignores_asymmetric_arms(self) -> None:
        # Right arm sticks out 30px further than left arm, yet torso_axis_x must stay on cx=390!
        apose = _draw_synthetic_character(800, 600, cx=390, top_y=60, char_h=440, view_id="apose")
        m = extract_measurement_mask(apose)["mask"]
        anc = measure_alignment_anchors(m)
        # Bbox center is pulled right by asymmetric arm, while torso_axis_x stays near 390
        self.assertGreater(abs(anc["bbox_center_x"] - 390.0), 10.0)
        self.assertLessEqual(abs(anc["torso_axis_x"] - 390.0), 1.5)

    def test_missing_file_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = _build_synthetic_workspace(Path(tmp) / "in")
            with self.assertRaises(FileNotFoundError):
                run_mv01_pipeline(
                    apose_path=Path(tmp) / "does_not_exist.png",
                    bundle_json_path=ws["bundle"],
                    out_dir=Path(tmp) / "out",
                    sheet_path=ws["sheet"],
                )

    def test_swapped_slots_caught_by_sheet_and_orientation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = _build_synthetic_workspace(Path(tmp) / "in", swap_left_right=True)
            # 1. Caught by 2x2 sheet quadrant match
            with self.assertRaises(ValueError) as ctx1:
                run_mv01_pipeline(
                    apose_path=ws["apose"],
                    bundle_json_path=ws["bundle"],
                    out_dir=Path(tmp) / "out1",
                    sheet_path=ws["sheet"],
                )
            self.assertIn("swapped", str(ctx1.exception).lower())

            # 2. Even without sheet, caught by orientation consistency check!
            with self.assertRaises(ValueError) as ctx2:
                run_mv01_pipeline(
                    apose_path=ws["apose"],
                    bundle_json_path=ws["bundle"],
                    out_dir=Path(tmp) / "out2",
                    sheet_path=None,
                )
            self.assertIn("orientation mismatch", str(ctx2.exception).lower())

    def test_pipeline_spaces_no_overwrite_roundtrip_and_determinism(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            # Directory names intentionally contain spaces
            in_dir = Path(tmp) / "input folder with spaces"
            ws = _build_synthetic_workspace(in_dir, add_watermarks=True)
            out1 = Path(tmp) / "output dir 1 with spaces"
            out2 = Path(tmp) / "output dir 2 with spaces"

            # Optional manual landmark config
            cfg_path = in_dir / "manual marks.json"
            with open(cfg_path, "w", encoding="utf-8") as f:
                json.dump({"front": {"knee_y": 188.5}}, f)

            m1 = run_mv01_pipeline(
                apose_path=ws["apose"],
                bundle_json_path=ws["bundle"],
                out_dir=out1,
                sheet_path=ws["sheet"],
                ref_front_path=ws["ref_front"],
                landmarks_config_path=cfg_path,
            )

            # Refuse overwrite of existing non-empty output directory
            with self.assertRaises(FileExistsError):
                run_mv01_pipeline(
                    apose_path=ws["apose"],
                    bundle_json_path=ws["bundle"],
                    out_dir=out1,
                    sheet_path=ws["sheet"],
                )

            # Verify core geometric invariants
            self.assertTrue(m1["source_integrity"]["all_sources_unchanged"])
            self.assertTrue(m1["sheet_check"]["checked"])
            for sid in SLOT_ORDER:
                self.assertTrue(m1["sheet_check"]["quadrant_matches"][sid]["exact_rgb_match"])

            # A-pose scale == 1.0, turnaround slots upscaled (~2.0x), uniform scale, zero clipping, exact roundtrip
            self.assertAlmostEqual(m1["views"]["apose"]["transform"]["scale"], 1.0, places=6)
            self.assertFalse(m1["views"]["apose"]["transform"]["upscaled"])
            for vid in VIEW_ORDER:
                tf = m1["views"][vid]["transform"]
                self.assertEqual(tf["scale_x"], tf["scale_y"])
                self.assertEqual(tf["rotation_deg"], 0.0)
                self.assertFalse(tf["flipped"])
                self.assertLess(tf["roundtrip_max_error_px"], 1e-9)
                self.assertTrue(m1["views"][vid]["aligned_stats"]["zero_clipping_verified"])
                self.assertEqual(m1["views"][vid]["aligned_stats"]["border_touch_pixels"], 0)
                if vid != "apose":
                    self.assertTrue(tf["upscaled"])
                    self.assertGreater(tf["scale"], 1.9)

            # Independent landmarks: belt & boot aligned within < 3 px after alignment (dropped from >100 px raw!)
            belt = m1["deviations"]["independent_landmarks"]["belt_waist_y"]
            self.assertGreater(belt["all_valid_before_spread_px"], 80.0)
            self.assertLess(belt["all_valid_after_spread_px"], 3.0)

            # Occluded landmarks reported honestly
            crotch = m1["deviations"]["independent_landmarks"]["hip_crotch_y"]
            self.assertIn("back", crotch["occluded_views"])
            self.assertIn("left_side", crotch["occluded_views"])
            self.assertIn("right_side", crotch["occluded_views"])

            # Manual override recorded as manual_annotated and config copied
            self.assertEqual(m1["views"]["front"]["landmarks"]["knee_y"]["status"], "manual_annotated")
            self.assertTrue((out1 / "landmarks_config_used.json").exists())

            # Determinism: second fresh run produces byte-identical PNGs & identical metrics
            m2 = run_mv01_pipeline(
                apose_path=ws["apose"],
                bundle_json_path=ws["bundle"],
                out_dir=out2,
                sheet_path=ws["sheet"],
                ref_front_path=ws["ref_front"],
                landmarks_config_path=cfg_path,
            )
            for vid in VIEW_ORDER:
                self.assertEqual(
                    m1["views"][vid]["outputs"]["normalized_sha256"],
                    m2["views"][vid]["outputs"]["normalized_sha256"],
                )
                self.assertEqual(
                    m1["views"][vid]["outputs"]["aligned_mask_sha256"],
                    m2["views"][vid]["outputs"]["aligned_mask_sha256"],
                )
            self.assertEqual(m1["deviations"], m2["deviations"])

    def test_real_workspace_dataset_if_present(self) -> None:
        """Smoke-check real Google Flow dataset validation, roundtrip, and zero clipping."""
        apose = ROOT / "runs/front-flow-review-f3ac1f/front_apose.png"
        bundle = ROOT / "runs/front-flow-review-f3ac1f/20261230-114743-front-4v-v001/four_views.json"
        sheet = ROOT / "runs/front-flow-review-f3ac1f/front_turnaround_4views.png"
        ref = ROOT / "fixtures/front.png"
        if not (apose.exists() and bundle.exists() and sheet.exists() and ref.exists()):
            self.skipTest("Real Google Flow dataset not present in workspace.")

        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "mv01 real check"
            manifest = run_mv01_pipeline(
                apose_path=apose,
                bundle_json_path=bundle,
                out_dir=out_dir,
                sheet_path=sheet,
                ref_front_path=ref,
            )
            self.assertTrue(manifest["source_integrity"]["all_sources_unchanged"])
            self.assertEqual(manifest["views"]["apose"]["transform"]["scale"], 1.0)
            for vid in VIEW_ORDER:
                self.assertTrue(manifest["views"][vid]["orientation"]["consistent"])
                self.assertTrue(manifest["views"][vid]["aligned_stats"]["zero_clipping_verified"])
                self.assertLess(manifest["views"][vid]["transform"]["roundtrip_max_error_px"], 1e-9)


if __name__ == "__main__":
    unittest.main()
