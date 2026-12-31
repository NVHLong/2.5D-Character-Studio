"""Unit, edge-case, and CLI tests for MV-04 multi-view part correspondence & trust gates."""

from __future__ import annotations

import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

from processing.multiview_align import save_png, sha256_file
from processing.mv04_correspondence import (
    DEFAULT_CHECKMARKS,
    DEFAULT_MV01_MANIFEST,
    FOUR_VIEWS,
    PART_CATALOG,
    PART_TO_SEGFORMER_IDS,
    ROOT,
    analyze_8_regions_and_mv05_recommendations,
    audit_raw_view_predictions,
    build_part_view_matrix,
    evaluate_correspondence_pair,
    generate_mv04_markdown_tables,
    validate_checkmarks_in_bounds,
    verify_mv04_inputs,
)
from tests.test_mv01 import _draw_synthetic_character


def _make_valid_cell(
    part_id: str = "rear_hem",
    body_side: str = "center",
    view_id: str = "back",
    visibility: str = "full",
    surface: str = "back_surface",
    confidence: str = "high",
    obs_box=None,
    src_box=None,
    fg_px: int = 5000,
    parse_px: int = 3500,
    mask_png: str | None = "part_masks/back_rear_hem_mask.png",
    ev_level: str = "mask_and_box",
    ev_paths=None,
    box_in_source_bounds: bool = True,
    spatial_audit: dict | None = None,
) -> dict:
    return {
        "part_id": part_id,
        "body_side": body_side,
        "view_id": view_id,
        "visibility_level": visibility,
        "visible_surface": surface,
        "confidence": confidence,
        "observed_box_960x1600": [380, 620, 580, 940] if obs_box is None else obs_box,
        "observed_box_source_1344x756": [620.0, 290.0, 720.0, 450.0] if src_box is None else src_box,
        "box_in_source_bounds": box_in_source_bounds,
        "evidence_level": ev_level,
        "spatial_audit": {"consistent": True, "violations": [], "disjoint_overlaps": {}}
        if spatial_audit is None
        else spatial_audit,
        "fg_pixels_in_box": fg_px,
        "parsing_pixels_in_box": parse_px,
        "parsing_mask_png": mask_png,
        "evidence_paths": ["cpu_predictions/raw_back.json", "part_masks/back_rear_hem_mask.png"]
        if ev_paths is None
        else ev_paths,
        "rejection_reason": None,
    }


def _make_minimal_matrix_and_audits(checkmarks: dict) -> tuple[dict, dict]:
    """Build deterministic in-memory valid matrix_doc and view_audits for unit tests."""
    mat = {}
    for pid, lbl, bside, reg in PART_CATALOG:
        mat[pid] = {}
        for vid in FOUR_VIEWS:
            box = checkmarks["views"][vid]["observed_part_boxes"].get(pid)
            if box is None:
                mat[pid][vid] = {
                    "part_id": pid,
                    "label_vi": lbl,
                    "body_side": bside,
                    "region_id": reg,
                    "view_id": vid,
                    "visibility_level": "occluded",
                    "visible_surface": "none_occluded",
                    "observed_box_960x1600": None,
                    "observed_box_source_1344x756": None,
                    "box_in_source_bounds": None,
                    "evidence_level": "none_occluded",
                    "spatial_audit": None,
                    "fg_pixels_in_box": 0,
                    "parsing_pixels_in_box": 0,
                    "parsing_mask_png": None,
                    "evidence_paths": [f"cpu_predictions/raw_{vid}.json"],
                    "confidence": "rejected",
                    "rejection_reason": "occluded",
                }
            else:
                surf = {
                    "front": "inner_underside_surface" if pid == "rear_hem" else "front_surface",
                    "back": "back_surface",
                    "left_side": "left_lateral_surface",
                    "right_side": "right_lateral_surface",
                }[vid]
                vis = "partial" if (vid == "front" and pid == "rear_hem") else "full"
                mat[pid][vid] = _make_valid_cell(
                    part_id=pid,
                    body_side=bside,
                    view_id=vid,
                    visibility=vis,
                    surface=surf,
                    confidence="high" if vis == "full" else "medium",
                    obs_box=box,
                    mask_png=f"part_masks/{vid}_{pid}_mask.png",
                    ev_paths=[f"cpu_predictions/raw_{vid}.json", f"part_masks/{vid}_{pid}_mask.png"],
                )
    audits = {
        vid: {
            "view_id": vid,
            "models": {
                "mediapipe": {"side_swapped": False, "front_back_confused": False, "occluded_far_hallucinations": [], "flags": [], "mean_visible_error_pct_height": 1.0},
                "dwpose": {"side_swapped": False, "front_back_confused": False, "occluded_far_hallucinations": [], "flags": [], "mean_visible_error_pct_height": 0.8},
                "vitpose": {"side_swapped": False, "front_back_confused": False, "occluded_far_hallucinations": [], "flags": [], "mean_visible_error_pct_height": 0.8},
            },
        }
        for vid in FOUR_VIEWS
    }
    return {"part_count": len(PART_CATALOG), "view_count": 4, "total_cells": len(PART_CATALOG) * 4, "matrix": mat}, audits


def _run_mv04_cli(out_dir: Path, checkmarks_path: Path, *, strip_pythonutf8: bool = False) -> subprocess.CompletedProcess:
    """Run MV-04 CLI with UTF-8 synchronized decoding while preserving full stderr for diagnosis."""
    cmd = [
        sys.executable,
        "-B",
        str(ROOT / "scripts/mv04_multiview_correspondence.py"),
        "--out-dir",
        str(out_dir),
        "--checkmarks",
        str(checkmarks_path),
    ]
    env = dict(os.environ)
    if strip_pythonutf8:
        env.pop("PYTHONUTF8", None)
        env.pop("PYTHONIOENCODING", None)
    else:
        env["PYTHONUTF8"] = "1"
    return subprocess.run(
        cmd,
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


class TestMV04Correspondence(unittest.TestCase):
    def test_wrong_source_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            with self.assertRaises(FileNotFoundError):
                verify_mv04_inputs(t / "missing.json", t / "checkmarks.json")

    def test_swapped_views_and_flipped_side_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            norm_dir = t / "normalized"
            mask_dir = t / "masks"
            norm_dir.mkdir()
            mask_dir.mkdir()

            w, h = 256, 384
            arrays = {
                "front": _draw_synthetic_character(w, h, cx=128, top_y=32, char_h=300, view_id="front"),
                "back": _draw_synthetic_character(w, h, cx=128, top_y=32, char_h=300, view_id="back"),
                "left_side": _draw_synthetic_character(w, h, cx=128, top_y=32, char_h=300, view_id="right_side"),
                "right_side": _draw_synthetic_character(w, h, cx=128, top_y=32, char_h=300, view_id="left_side"),
            }
            views_m = {}
            for vid, arr in arrays.items():
                p = norm_dir / f"{vid}.png"
                mp = mask_dir / f"{vid}_mask.png"
                save_png(p, arr)
                save_png(mp, np.full((h, w), 255, dtype=np.uint8))
                views_m[vid] = {
                    "path": str(p),
                    "file_sha256": sha256_file(p),
                    "dims": [w, h],
                    "transform": {"scale": 1.0, "tx": 0.0, "ty": 0.0},
                    "outputs": {
                        "normalized_png": f"normalized/{vid}.png",
                        "normalized_sha256": sha256_file(p),
                        "aligned_mask_png": f"masks/{vid}_mask.png",
                    },
                }

            m_path = t / "mv01_manifest.json"
            m_path.write_text(
                json.dumps(
                    {
                        "schema_version": "mv01-multiview-align.v1",
                        "left_right_convention": "character_body_visible_side",
                        "common_canvas": {"width": w, "height": h, "target_center_x": 128.0, "target_top_y": 32.0, "target_span_y": 300.0},
                        "views": views_m,
                    }
                ),
                encoding="utf-8",
            )
            dummy_p = t / "dummy.json"
            dummy_p.write_text(json.dumps({"input": {"apose_path": str(norm_dir / "front.png")}}), encoding="utf-8")
            chk_p = t / "chk.json"
            chk_p.write_text(
                json.dumps(
                    {
                        "schema_version": "mv04-visual-checkmarks.v1",
                        "views": {
                            vid: {"image_facing": "x", "asymmetric_anchors": {}, "landmarks": {}, "observed_part_boxes": {}}
                            for vid in FOUR_VIEWS
                        },
                    }
                ),
                encoding="utf-8",
            )
            with self.assertRaises(ValueError) as ctx:
                verify_mv04_inputs(m_path, chk_p, dummy_p, norm_dir / "front.png", dummy_p)
            self.assertIn("orientation mismatch", str(ctx.exception).lower())

    def test_out_of_bounds_landmarks_rejected(self) -> None:
        dims = {vid: (960, 1600) for vid in FOUR_VIEWS}
        base = {
            "schema_version": "mv04-visual-checkmarks.v1",
            "views": {
                vid: {
                    "asymmetric_anchors": {},
                    "landmarks": {"neck_collar": {"xy": [480.0, 320.0]}},
                    "observed_part_boxes": {"torso": [380, 310, 580, 600]},
                }
                for vid in FOUR_VIEWS
            },
        }
        validate_checkmarks_in_bounds(base, dims)

        bad_lm = copy.deepcopy(base)
        bad_lm["views"]["front"]["landmarks"]["neck_collar"]["xy"] = [965.0, 320.0]
        with self.assertRaises(ValueError):
            validate_checkmarks_in_bounds(bad_lm, dims)

        bad_box = copy.deepcopy(base)
        bad_box["views"]["back"]["observed_part_boxes"]["torso"] = [380, -5, 580, 600]
        with self.assertRaises(ValueError):
            validate_checkmarks_in_bounds(bad_box, dims)

    def test_trust_gate_blocks_side_swap_occluded_different_surface_and_conflicts(self) -> None:
        src_right_arm = _make_valid_cell("right_upper_arm", "right", "right_side", "full", "right_lateral_surface")
        r1 = evaluate_correspondence_pair("left_upper_arm", "left", "front_surface", src_right_arm)
        self.assertFalse(r1["allowed_in_trusted"])
        self.assertEqual(r1["confidence"], "rejected")
        self.assertEqual(r1["rejection_reason"], "side_swap_blocked")

        src_left_arm = _make_valid_cell("left_upper_arm", "left", "front", "full", "front_surface")
        r2 = evaluate_correspondence_pair(
            "left_upper_arm", "left", "front_surface", src_left_arm, raw_model_side_swapped=True
        )
        self.assertFalse(r2["allowed_in_trusted"])
        self.assertEqual(r2["confidence"], "rejected")
        self.assertEqual(r2["rejection_reason"], "side_swap_blocked")

        src_occ = _make_valid_cell(
            "right_upper_arm", "right", "left_side", "occluded", "none_occluded", confidence="rejected", obs_box=None, fg_px=0, parse_px=0, mask_png=None
        )
        r3 = evaluate_correspondence_pair("right_upper_arm", "right", "front_surface", src_occ)
        self.assertFalse(r3["allowed_in_trusted"])
        self.assertEqual(r3["confidence"], "rejected")
        self.assertEqual(r3["rejection_reason"], "source_part_occluded")

        # Back rear_hem vs inner_underside_surface MUST be rejected for color/pattern (surface distinction)
        src_back_rear = _make_valid_cell("rear_hem", "center", "back", "full", "back_surface")
        r4 = evaluate_correspondence_pair("rear_hem", "center", "inner_underside_surface", src_back_rear)
        self.assertTrue(r4["same_part"])
        self.assertFalse(r4["same_visible_surface"])
        self.assertFalse(r4["allowed_in_trusted"])
        self.assertFalse(r4["can_reference_color"])
        self.assertFalse(r4["can_reference_pattern"])
        self.assertEqual(r4["confidence"], "rejected")

        src_belt = _make_valid_cell("belt", "center", "front", "full", "front_surface")
        r5 = evaluate_correspondence_pair("torso", "center", "front_surface", src_belt)
        self.assertFalse(r5["same_part"])
        self.assertFalse(r5["allowed_in_trusted"])
        self.assertEqual(r5["rejection_reason"], "different_part_mismatch")

    def test_evidence_gates_fail_closed_on_missing_keys_labels_only_background_oob_and_box_only(self) -> None:
        # 0. Valid baseline cell MUST still be allowed (proving we do NOT reject everything!)
        valid_rear = _make_valid_cell("rear_hem", "center", "back", "full", "back_surface")
        r_ok = evaluate_correspondence_pair("rear_hem", "center", "back_surface", valid_rear, flow_design_drift=True)
        self.assertTrue(r_ok["allowed_in_trusted"])
        self.assertEqual(r_ok["confidence"], "medium")
        self.assertTrue(r_ok["can_reference_shape"])
        self.assertTrue(r_ok["can_reference_color"])
        self.assertFalse(r_ok["can_reference_pattern"])

        # 1. Deleting `evidence_paths` key completely MUST be rejected (fail-closed!)
        no_ev_key = {k: v for k, v in valid_rear.items() if k != "evidence_paths"}
        r_absent = evaluate_correspondence_pair("rear_hem", "center", "back_surface", no_ev_key, flow_design_drift=True)
        self.assertFalse(r_absent["allowed_in_trusted"])
        self.assertEqual(r_absent["confidence"], "rejected")
        self.assertFalse(r_absent["can_reference_shape"])
        self.assertFalse(r_absent["can_reference_color"])
        self.assertFalse(r_absent["can_reference_pattern"])
        self.assertIn("source_missing_required_evidence_fields", r_absent["rejection_reason"])
        self.assertIn("evidence_paths", r_absent["rejection_reason"])

        # 2. Only 5 identity labels (missing all evidence/mask fields) MUST be rejected!
        labels_only = {k: valid_rear[k] for k in ("view_id", "part_id", "body_side", "visibility_level", "visible_surface")}
        r_labels = evaluate_correspondence_pair("rear_hem", "center", "back_surface", labels_only, flow_design_drift=True)
        self.assertFalse(r_labels["allowed_in_trusted"])
        self.assertEqual(r_labels["confidence"], "rejected")
        self.assertFalse(r_labels["can_reference_shape"])
        self.assertFalse(r_labels["can_reference_color"])
        self.assertFalse(r_labels["can_reference_pattern"])
        self.assertIn("source_missing_required_evidence_fields", r_labels["rejection_reason"])

        # 3. Missing parsing_mask_png or parsing_pixels_in_box key MUST NOT assume has_parsing_mask=True
        for drop_k in ("parsing_mask_png", "parsing_pixels_in_box", "observed_box_960x1600", "fg_pixels_in_box", "evidence_level"):
            dropped = {k: v for k, v in valid_rear.items() if k != drop_k}
            r_drop = evaluate_correspondence_pair("rear_hem", "center", "back_surface", dropped)
            self.assertFalse(r_drop["allowed_in_trusted"], msg=f"Should reject missing {drop_k}")
            self.assertFalse(r_drop["can_reference_shape"], msg=f"Should reject shape for missing {drop_k}")
            self.assertFalse(r_drop["can_reference_color"], msg=f"Should reject color for missing {drop_k}")

        # 4. Empty evidence_paths / background-only / out-of-source-bounds / rejected / contradictory metadata
        for bad_cell, exp_sub in [
            (_make_valid_cell(ev_paths=[]), "source_missing_evidence"),
            (_make_valid_cell(fg_px=0, parse_px=0, mask_png=None), "source_background_only_zero_foreground"),
            (_make_valid_cell(src_box=[0.0, -10.81, 16.0, 5.2], box_in_source_bounds=False), "source_box_outside_source_bounds"),
            (_make_valid_cell(confidence="rejected"), "source_cell_rejected"),
            (_make_valid_cell(mask_png=None, parse_px=120), "source_cell_inconsistent_metadata"),
            (
                _make_valid_cell(
                    ev_level="invalid_spatial_mismatch",
                    spatial_audit={"consistent": False, "violations": ["box_above_belt_landmark"]},
                ),
                "box_above_belt_landmark",
            ),
        ]:
            r_bad = evaluate_correspondence_pair("rear_hem", "center", "back_surface", bad_cell)
            self.assertFalse(r_bad["allowed_in_trusted"])
            self.assertEqual(r_bad["confidence"], "rejected")
            self.assertFalse(r_bad["can_reference_shape"])
            self.assertFalse(r_bad["can_reference_color"])
            self.assertFalse(r_bad["can_reference_pattern"])
            self.assertIn(exp_sub, r_bad["rejection_reason"])

        # 5. Box-only valid foreground WITH all required keys (NO parsing mask): shape-only, low, no color/pattern/trusted
        box_only = _make_valid_cell(
            part_id="hip_pouch",
            body_side="right",
            view_id="right_side",
            visibility="full",
            surface="right_lateral_surface",
            confidence="low",
            fg_px=1500,
            parse_px=0,
            mask_png=None,
            ev_level="box_only_no_parsing_mask",
            ev_paths=["cpu_predictions/raw_right_side.json"],
        )
        r_box = evaluate_correspondence_pair("hip_pouch", "right", "right_lateral_surface", box_only)
        self.assertFalse(r_box["allowed_in_trusted"])
        self.assertEqual(r_box["confidence"], "low")
        self.assertTrue(r_box["can_reference_shape"])
        self.assertFalse(r_box["can_reference_color"])
        self.assertFalse(r_box["can_reference_pattern"])
        self.assertEqual(r_box["rejection_reason"], "box_only_no_parsing_mask_limit_no_color_or_pattern")

    def test_build_part_view_matrix_spatial_alignment_disjoint_overlap_and_valid_overlaps(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            h, w = 400, 200
            parsing_paths = {}
            alpha_paths = {}
            for vid in FOUR_VIEWS:
                alpha = np.zeros((h, w), dtype=np.uint8)
                alpha[40:380, 30:170] = 255
                parse = np.zeros((h, w), dtype=np.uint8)
                # Torso band (y=80..170): SegFormer class 4 (shared by torso & rear_hem!)
                parse[80:170, 50:150] = PART_TO_SEGFORMER_IDS["torso"][0]
                # Rear hem band (y=200..290): SegFormer class 4/7
                parse[200:290, 60:140] = PART_TO_SEGFORMER_IDS["rear_hem"][0]
                # Forearm/bracer band on left arm (x=32..65, y=150..230): class 14
                parse[150:230, 32:65] = PART_TO_SEGFORMER_IDS["left_forearm"][0]
                # Boot band (y=310..375): class 9
                parse[310:375, 45:90] = PART_TO_SEGFORMER_IDS["left_boot"][0]
                ap = t / f"alpha_{vid}.png"
                pp = t / f"parse_{vid}.png"
                save_png(ap, alpha)
                save_png(pp, parse)
                alpha_paths[vid] = ap
                parsing_paths[vid] = pp

            src_info = {
                "common_canvas": {"target_span_y": 340.0},
                "views": {
                    vid: {"source_dims": [200, 400], "transform": {"scale": 1.0, "tx": 0.0, "ty": 25.0}}
                    for vid in FOUR_VIEWS
                },
            }
            lms_common = {
                "neck_collar": {"xy": [100.0, 80.0], "uncertainty_px": 4.0, "visibility": "full"},
                "belt_center": {"xy": [100.0, 175.0], "uncertainty_px": 4.0, "visibility": "full"},
                "hem_rear_tip": {"xy": [100.0, 285.0], "uncertainty_px": 4.0, "visibility": "full"},
                "left_elbow": {"xy": [50.0, 155.0], "uncertainty_px": 4.0, "visibility": "full"},
                "left_wrist": {"xy": [48.0, 225.0], "uncertainty_px": 4.0, "visibility": "full"},
                "left_knee": {"xy": [65.0, 265.0], "uncertainty_px": 4.0, "visibility": "partial"},
                "left_boot_cuff": {"xy": [65.0, 315.0], "uncertainty_px": 4.0, "visibility": "full"},
            }
            checkmarks = {
                "views": {
                    vid: {
                        "image_facing": "away_from_camera" if vid == "back" else "towards_camera",
                        "char_height_px": 340.0,
                        "asymmetric_anchors": {
                            "hip_pouch_right": {"xy": [135.0, 185.0], "uncertainty_px": 4.0, "visibility": "full"}
                        },
                        "landmarks": copy.deepcopy(lms_common),
                        "observed_part_boxes": {pid: None for pid, _, _, _ in PART_CATALOG},
                    }
                    for vid in FOUR_VIEWS
                }
            }
            # On front: valid torso, rear_hem, hem (overlapping rear_hem!), forearm & bracer (overlapping!), box-only hip_pouch
            checkmarks["views"]["front"]["observed_part_boxes"]["torso"] = [50, 78, 150, 172]
            checkmarks["views"]["front"]["observed_part_boxes"]["hem"] = [55, 180, 145, 275]
            checkmarks["views"]["front"]["observed_part_boxes"]["rear_hem"] = [60, 200, 140, 290]
            checkmarks["views"]["front"]["observed_part_boxes"]["left_forearm"] = [32, 150, 65, 230]
            checkmarks["views"]["front"]["observed_part_boxes"]["left_bracer"] = [34, 175, 64, 228]
            # Box-only valid foreground inside source bounds (no parsing class 8/16 at y=175..200) -> MUST stay low, NOT high
            checkmarks["views"]["front"]["observed_part_boxes"]["hip_pouch"] = [120, 175, 150, 200]
            # Background-only box inside source bounds
            checkmarks["views"]["front"]["observed_part_boxes"]["right_bracer"] = [5, 180, 20, 210]

            # On back: valid torso, MISPLACED rear_hem sitting on torso, MISPLACED left_boot sitting on torso, OOB hip_pouch
            checkmarks["views"]["back"]["observed_part_boxes"]["torso"] = [50, 78, 150, 172]
            checkmarks["views"]["back"]["observed_part_boxes"]["rear_hem"] = [65, 95, 135, 155]  # WRONG REGION (on torso!)
            checkmarks["views"]["back"]["observed_part_boxes"]["left_boot"] = [60, 100, 120, 160]  # OTHER SHIFTED BOX!
            checkmarks["views"]["back"]["observed_part_boxes"]["hip_pouch"] = [0, 0, 15, 15]  # OOB + background

            # On left_side: horizontally shifted rear_hem far away from hem_rear_tip (x=100 -> box x=150..169)
            checkmarks["views"]["left_side"]["observed_part_boxes"]["rear_hem"] = [150, 200, 169, 285]

            _, audits = _make_minimal_matrix_and_audits(checkmarks)
            for vid in FOUR_VIEWS:
                for m in ("mediapipe", "dwpose", "vitpose"):
                    audits[vid]["models"][m]["landmark_errors"] = {}

            mdoc = build_part_view_matrix(
                src_info=src_info,
                checkmarks=checkmarks,
                cpu_preds={"parsing_paths": parsing_paths, "alpha_paths": alpha_paths},
                view_audits=audits,
                masks_out_dir=t / "part_masks",
                out_dir=t,
            )
            m = mdoc["matrix"]

            # Valid overlaps (bracer inside forearm, rear_hem inside hem) MUST stay valid!
            self.assertEqual(m["left_forearm"]["front"]["confidence"], "high")
            self.assertEqual(m["left_bracer"]["front"]["confidence"], "high")
            self.assertEqual(m["rear_hem"]["front"]["confidence"], "medium")  # partial inner underside on front
            self.assertTrue(m["rear_hem"]["front"]["spatial_audit"]["consistent"])
            self.assertTrue(m["left_bracer"]["front"]["spatial_audit"]["consistent"])

            # Box-only valid foreground on hip_pouch -> low, NEVER promoted by part name
            c_bo = m["hip_pouch"]["front"]
            self.assertEqual(c_bo["evidence_level"], "box_only_no_parsing_mask")
            self.assertEqual(c_bo["confidence"], "low")
            self.assertIsNone(c_bo["parsing_mask_png"])

            # Misplaced rear_hem on torso -> REJECTED with anchor, vertical, and disjoint overlap reasons!
            c_wr = m["rear_hem"]["back"]
            self.assertEqual(c_wr["visibility_level"], "unclear")
            self.assertEqual(c_wr["confidence"], "rejected")
            self.assertEqual(c_wr["evidence_level"], "invalid_spatial_mismatch")
            self.assertIsNone(c_wr["parsing_mask_png"])
            self.assertIn("box_above_belt_landmark", c_wr["rejection_reason"])
            self.assertIn("landmark_hem_rear_tip_far_from_box", c_wr["rejection_reason"])
            self.assertIn("mask_absorbed_by_disjoint_part:torso", c_wr["rejection_reason"])

            # Shifted left_boot placed on torso -> REJECTED!
            c_boot = m["left_boot"]["back"]
            self.assertEqual(c_boot["confidence"], "rejected")
            self.assertEqual(c_boot["evidence_level"], "invalid_spatial_mismatch")
            self.assertIn("boot_above_boot_cuff_landmark", c_boot["rejection_reason"])
            self.assertIn("landmark_left_boot_cuff_far_from_box", c_boot["rejection_reason"])

            # Horizontally shifted rear_hem on left_side -> REJECTED!
            c_lat = m["rear_hem"]["left_side"]
            self.assertEqual(c_lat["confidence"], "rejected")
            self.assertEqual(c_lat["evidence_level"], "invalid_spatial_mismatch")
            self.assertIn("landmark_hem_rear_tip_far_from_box", c_lat["rejection_reason"])

            # Background-only and OOB -> REJECTED!
            self.assertEqual(m["right_bracer"]["front"]["confidence"], "rejected")
            self.assertEqual(m["hip_pouch"]["back"]["confidence"], "rejected")

    def test_dynamic_consistency_shoulder_shift_missing_pouch_flip_and_right_side_only(self) -> None:
        if not (DEFAULT_CHECKMARKS.exists() and DEFAULT_MV01_MANIFEST.exists()):
            self.skipTest("Workspace checkmarks or MV-01 manifest not present.")
        base_chk = json.loads(DEFAULT_CHECKMARKS.read_text(encoding="utf-8"))
        mv01 = json.loads(DEFAULT_MV01_MANIFEST.read_text(encoding="utf-8"))
        mdoc, audits = _make_minimal_matrix_and_audits(base_chk)

        base_res = analyze_8_regions_and_mv05_recommendations(base_chk, mdoc, audits, mv01)
        b0 = base_res["bidirectional_consistency"]
        self.assertTrue(b0["front_vs_back"]["consistent_within_1_5pct"])
        self.assertEqual(b0["front_vs_back"]["status"], "passed")
        self.assertTrue(b0["left_side_vs_right_side"]["consistent_within_1_5pct"])
        self.assertTrue(b0["asymmetric_pouch_audit"]["consistent"])
        self.assertTrue(b0["local_proportions"]["left_upper_arm_pct"]["consistent_within_threshold"])
        self.assertTrue(b0["local_proportions"]["left_upper_to_forearm_ratio"]["consistent_within_threshold"])
        self.assertEqual(sum(1 for p in base_res["automated_correspondence_pairs"] if p["allowed_in_trusted"]), 1)

        # Shift back left_shoulder down 100 px
        chk_shift = copy.deepcopy(base_chk)
        chk_shift["views"]["back"]["landmarks"]["left_shoulder"]["xy"][1] += 100.0
        res_shift = analyze_8_regions_and_mv05_recommendations(chk_shift, mdoc, audits, mv01)
        fb_s = res_shift["bidirectional_consistency"]["front_vs_back"]
        self.assertFalse(fb_s["consistent_within_1_5pct"])
        self.assertEqual(fb_s["status"], "failed_threshold")
        self.assertAlmostEqual(fb_s["left_shoulder_dy_pct"], 7.21, places=2)
        self.assertIn("left_shoulder", fb_s["exceeded_landmarks"])
        self.assertIn("7.21", fb_s["note_vi"])
        self.assertNotIn("≤0,6%", fb_s["note_vi"])
        self.assertEqual(res_shift["bidirectional_consistency"]["local_proportions"]["left_upper_arm_pct"]["status"], "failed_threshold")
        self.assertEqual(res_shift["bidirectional_consistency"]["local_proportions"]["left_upper_to_forearm_ratio"]["status"], "failed_threshold")

        # Missing required landmark
        chk_miss = copy.deepcopy(base_chk)
        chk_miss["views"]["back"]["landmarks"]["right_shoulder"]["xy"] = None
        res_miss = analyze_8_regions_and_mv05_recommendations(chk_miss, mdoc, audits, mv01)
        self.assertFalse(res_miss["bidirectional_consistency"]["front_vs_back"]["consistent_within_1_5pct"])
        self.assertEqual(res_miss["bidirectional_consistency"]["front_vs_back"]["status"], "insufficient_evidence")

        # Flip hip pouch independently
        chk_pouch = copy.deepcopy(base_chk)
        chk_pouch["views"]["front"]["asymmetric_anchors"]["hip_pouch_right"]["xy"][0] = 600.0
        chk_pouch["views"]["left_side"]["asymmetric_anchors"]["hip_pouch_right"] = {
            "xy": [440.0, 676.0], "uncertainty_px": 10.0, "visibility": "full", "surface": "left_lateral_surface"
        }
        chk_pouch["views"]["right_side"]["asymmetric_anchors"]["hip_pouch_right"] = {
            "xy": None, "uncertainty_px": None, "visibility": "occluded", "surface": "none_occluded"
        }
        res_pouch = analyze_8_regions_and_mv05_recommendations(chk_pouch, mdoc, audits, mv01)
        self.assertFalse(res_pouch["bidirectional_consistency"]["asymmetric_pouch_audit"]["consistent"])
        self.assertEqual(res_pouch["bidirectional_consistency"]["asymmetric_pouch_audit"]["status"], "inconsistent")

        # Change ONLY right_side landmark
        chk_right = copy.deepcopy(base_chk)
        chk_right["views"]["right_side"]["landmarks"]["right_shoulder"]["xy"][1] += 100.0
        res_right = analyze_8_regions_and_mv05_recommendations(chk_right, mdoc, audits, mv01)
        br = res_right["bidirectional_consistency"]
        self.assertEqual(br["front_vs_left_side"]["status"], "passed")
        self.assertEqual(br["front_vs_right_side"]["status"], "failed_threshold")
        self.assertEqual(br["left_side_vs_right_side"]["status"], "failed_threshold")
        self.assertEqual(br["front_vs_sides"]["status"], "failed_threshold")
        self.assertIn("right_side:near_shoulder", br["front_vs_sides"]["exceeded_landmarks"])

    def test_view_aware_raw_audit_catches_back_flip_and_side_hallucinations(self) -> None:
        raw_back = {
            "mediapipe": {
                "keypoints": {
                    "nose": {"xy": [480.0, 220.0], "confidence": 0.92},
                    "left_shoulder": {"xy": [600.0, 370.0], "confidence": 0.95},
                    "right_shoulder": {"xy": [360.0, 370.0], "confidence": 0.95},
                    "left_hip": {"xy": [540.0, 740.0], "confidence": 0.90},
                    "right_hip": {"xy": [420.0, 740.0], "confidence": 0.90},
                }
            },
            "dwpose_body17": {
                "nose": {"xy": [480.0, 220.0], "score": 0.15},
                "left_shoulder": {"xy": [356.0, 372.0], "score": 0.90},
                "right_shoulder": {"xy": [602.0, 372.0], "score": 0.90},
            },
            "vitpose": {
                "nose": {"xy": [480.0, 220.0], "score": 0.10},
                "left_shoulder": {"xy": [356.0, 372.0], "score": 0.90},
                "right_shoulder": {"xy": [602.0, 372.0], "score": 0.90},
            },
        }
        chk_back = {
            "image_facing": "away_from_camera",
            "landmarks": {
                "left_shoulder": {"xy": [356.0, 372.0], "uncertainty_px": 10.0, "visibility": "full"},
                "right_shoulder": {"xy": [602.0, 372.0], "uncertainty_px": 10.0, "visibility": "full"},
            },
        }
        aud = audit_raw_view_predictions("back", raw_back, np.zeros((100, 100), dtype=np.uint8), chk_back)
        self.assertTrue(aud["models"]["mediapipe"]["side_swapped"])
        self.assertTrue(aud["models"]["mediapipe"]["front_back_confused"])
        self.assertFalse(aud["models"]["dwpose"]["side_swapped"])
        self.assertFalse(aud["models"]["dwpose"]["front_back_confused"])

        raw_left = {
            "mediapipe": {"keypoints": {"right_wrist": {"xy": [480.0, 770.0], "confidence": 0.85}}},
            "dwpose_body17": {"right_wrist": {"xy": [480.0, 770.0], "score": 0.80}},
            "vitpose": {"right_wrist": {"xy": [480.0, 770.0], "score": 0.20}},
        }
        chk_left = {
            "image_facing": "viewer_left",
            "landmarks": {"right_wrist": {"xy": None, "uncertainty_px": None, "visibility": "occluded"}},
        }
        aud_l = audit_raw_view_predictions("left_side", raw_left, np.zeros((100, 100), dtype=np.uint8), chk_left)
        self.assertIn("right_wrist", aud_l["models"]["mediapipe"]["occluded_far_hallucinations"])
        self.assertNotIn("right_wrist", aud_l["models"]["vitpose"]["occluded_far_hallucinations"])

    def test_cli_negative_json_end_to_end_json_and_tables_without_pythonutf8_env(self) -> None:
        neg_cfg = ROOT / "runs/review-mv04-b67a41/negative.json"
        if not (neg_cfg.exists() and DEFAULT_MV01_MANIFEST.exists()):
            self.skipTest("Codex negative.json or MV-01 manifest not present.")

        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "neg_out"
            # Intentionally strip PYTHONUTF8 so child process must self-configure UTF-8 on Windows!
            proc = _run_mv04_cli(out_dir, neg_cfg, strip_pythonutf8=True)
            self.assertEqual(proc.returncode, 0, msg=f"CLI failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}")
            self.assertIn("Hoàn tất", proc.stdout)

            manifest = json.loads((out_dir / "mv04_manifest.json").read_text(encoding="utf-8"))
            matrix = json.loads((out_dir / "part_view_matrix.json").read_text(encoding="utf-8"))
            tables_md = (out_dir / "mv04_tables.md").read_text(encoding="utf-8")

            fb = manifest["analysis"]["bidirectional_consistency"]["front_vs_back"]
            self.assertFalse(fb["consistent_within_1_5pct"])
            self.assertEqual(fb["status"], "failed_threshold")
            self.assertAlmostEqual(fb["left_shoulder_dy_pct"], 7.21, places=2)
            self.assertIn("left_shoulder", fb["exceeded_landmarks"])

            rh = matrix["matrix"]["rear_hem"]["back"]
            self.assertEqual(rh["visibility_level"], "unclear")
            self.assertEqual(rh["confidence"], "rejected")
            self.assertEqual(rh["fg_pixels_in_box"], 0)
            self.assertFalse(rh["box_in_source_bounds"])
            self.assertIsNone(rh["parsing_mask_png"])

            trusted = [p for p in manifest["analysis"]["automated_correspondence_pairs"] if p["allowed_in_trusted"]]
            self.assertEqual(trusted, [])
            self.assertIn("**KHÔNG ĐẠT**", tables_md)
            self.assertIn("7.21% H", tables_md)
            self.assertIn("box_outside_source_bounds;background_only_zero_foreground", tables_md)
            table4 = tables_md.split("### Bảng 4.")[1]
            self.assertNotIn("| **CÓ** |", table4)

    def test_cli_wrong_region_json_rejects_shape_and_color_in_json_and_tables(self) -> None:
        wrong_cfg = ROOT / "runs/review-mv04-fix-56ac21/wrong_region.json"
        if not (wrong_cfg.exists() and DEFAULT_MV01_MANIFEST.exists()):
            self.skipTest("Codex wrong_region.json or MV-01 manifest not present.")

        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "wrong_out"
            proc = _run_mv04_cli(out_dir, wrong_cfg, strip_pythonutf8=False)
            self.assertEqual(proc.returncode, 0, msg=f"CLI failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}")

            manifest = json.loads((out_dir / "mv04_manifest.json").read_text(encoding="utf-8"))
            matrix = json.loads((out_dir / "part_view_matrix.json").read_text(encoding="utf-8"))
            tables_md = (out_dir / "mv04_tables.md").read_text(encoding="utf-8")

            # rear_hem on back placed on torso [430,400,530,500] MUST be rejected in matrix
            rh = matrix["matrix"]["rear_hem"]["back"]
            self.assertEqual(rh["visibility_level"], "unclear")
            self.assertEqual(rh["confidence"], "rejected")
            self.assertEqual(rh["evidence_level"], "invalid_spatial_mismatch")
            self.assertIsNone(rh["parsing_mask_png"])
            self.assertFalse(rh["spatial_audit"]["consistent"])
            self.assertIn("box_above_belt_landmark", rh["rejection_reason"])
            self.assertIn("landmark_hem_rear_tip_far_from_box", rh["rejection_reason"])
            self.assertIn("mask_absorbed_by_disjoint_part:torso", rh["rejection_reason"])

            # Both back rear_hem queries (inner underside & back surface) MUST reject shape AND color!
            trusted = [p for p in manifest["analysis"]["automated_correspondence_pairs"] if p["allowed_in_trusted"]]
            self.assertEqual(trusted, [])
            back_rear_pairs = [
                p for p in manifest["analysis"]["automated_correspondence_pairs"]
                if p["source_view"] == "back" and p["source_part"] == "rear_hem"
            ]
            self.assertEqual(len(back_rear_pairs), 2)
            for p in back_rear_pairs:
                self.assertEqual(p["confidence"], "rejected")
                self.assertFalse(p["allowed_in_trusted"])
                self.assertFalse(p["can_reference_shape"])
                self.assertFalse(p["can_reference_color"])
                self.assertFalse(p["can_reference_pattern"])
                self.assertIn("box_above_belt_landmark", p["rejection_reason"])
                self.assertIn("mask_absorbed_by_disjoint_part:torso", p["rejection_reason"])

            # Verify Markdown tables report the spatial rejection reason and 0 trusted pairs
            self.assertIn("box_above_belt_landmark", tables_md)
            self.assertIn("mask_absorbed_by_disjoint_part:torso", tables_md)
            table4 = tables_md.split("### Bảng 4.")[1]
            self.assertNotIn("| **CÓ** |", table4)

    def test_workspace_mv04_roundtrip_matrix_and_evidence_if_present(self) -> None:
        if not (DEFAULT_MV01_MANIFEST.exists() and DEFAULT_CHECKMARKS.exists()):
            self.skipTest("Workspace MV-01 manifest or checkmarks not present.")
        info = verify_mv04_inputs(DEFAULT_MV01_MANIFEST, DEFAULT_CHECKMARKS)
        for vid in FOUR_VIEWS:
            self.assertLess(info["views"][vid]["roundtrip_max_error_px"], 1e-9)

        m_path = ROOT / "runs/mv-04/20261230-mv04-fix2/audit/mv04_manifest.json"
        if m_path.exists():
            m = json.loads(m_path.read_text(encoding="utf-8"))
            out_dir = m_path.parent
            mat = m["part_view_matrix"]
            self.assertEqual(mat["total_cells"], len(PART_CATALOG) * len(FOUR_VIEWS))
            self.assertEqual(mat["counts_by_evidence_level"]["invalid_spatial_mismatch"], 0)
            self.assertEqual(mat["counts_by_evidence_level"]["invalid_background_or_oob"], 0)
            for pid, _, _, _ in PART_CATALOG:
                self.assertIn(pid, mat["matrix"])
                for vid in FOUR_VIEWS:
                    cell = mat["matrix"][pid][vid]
                    if cell["visibility_level"] == "occluded":
                        self.assertIsNone(cell["parsing_mask_png"])
                        self.assertIsNone(cell["observed_box_960x1600"])
                    else:
                        self.assertTrue(cell["spatial_audit"]["consistent"], f"Valid cell failed spatial audit: {pid}.{vid}")
                    for ep in cell["evidence_paths"]:
                        self.assertTrue((out_dir / ep).exists(), f"Missing evidence: {ep}")
            bidir = m["analysis"]["bidirectional_consistency"]
            self.assertTrue(bidir["front_vs_back"]["consistent_within_1_5pct"])
            self.assertTrue(bidir["left_side_vs_right_side"]["consistent_within_1_5pct"])
            self.assertTrue(bidir["asymmetric_pouch_audit"]["consistent"])
            trusted = [cp for cp in m["analysis"]["automated_correspondence_pairs"] if cp["allowed_in_trusted"]]
            self.assertEqual(len(trusted), 1)
            self.assertEqual(trusted[0]["target_part"], "rear_hem")
            self.assertEqual(trusted[0]["target_surface"], "back_surface")
            # Surface separation: inner_underside_surface from back MUST stay rejected for color/pattern
            inner_q = next(
                cp for cp in m["analysis"]["automated_correspondence_pairs"]
                if cp["target_part"] == "rear_hem" and cp["target_surface"] == "inner_underside_surface" and cp["source_view"] == "back"
            )
            self.assertFalse(inner_q["allowed_in_trusted"])
            self.assertFalse(inner_q["can_reference_color"])
            self.assertFalse(inner_q["can_reference_pattern"])
            regen_md = generate_mv04_markdown_tables(m)
            saved_md = (out_dir / "mv04_tables.md").read_text(encoding="utf-8")
            self.assertEqual(regen_md, saved_md)


if __name__ == "__main__":
    unittest.main()
