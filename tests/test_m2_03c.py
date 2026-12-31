"""Unit & integration test suite for M2-03C v1 (C01–C05).

Independent of `scripts/accept_m203c.py` (never imports Codex's locked checker).
"""

from __future__ import annotations

import copy
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from typing import Any, Dict

import cv2
import numpy as np

from processing.m2_01_rig import ROOT, sha256_file
from processing.part_profiles import (
    DEFAULT_FIX5_MANIFEST,
    SCHEMA_MOTION_ENUM,
    VALID_PIPELINES,
    build_blinded_graph_payload,
    classify_region,
    extract_region_evidence_blinded,
    generate_m2_03c_markdown_tables,
    run_m2_03c_pipeline,
    verify_blinded_id_and_order_invariance,
)
from processing.universal_part_graph import PART_GRAPH_SCHEMA_VERSION, validate_part_graph
from scripts.m2_03c_profiles import main as cli_main

CANONICAL_M203C_V1_RUN = ROOT / "runs/m2-03c/20261231-m2-03c-v1/run_2"
CANONICAL_M203C_RUN = ROOT / "runs/m2-03c/20261231-m2-03c-fix1/run_1"
CANONICAL_M203C_RUN_REPEAT = ROOT / "runs/m2-03c/20261231-m2-03c-fix1/run_2"


def _make_valid_minimal_run(base_dir: Path, *, signalless: bool = True) -> Path:
    """Create a self-contained, schema-valid 1-graph M2-03B-compatible source run for C05 tests."""
    run_dir = base_dir / "src_run"
    g_dir = run_dir / "part_graphs" / "synthetic" / "synthetic_minimal"
    (g_dir / "masks").mkdir(parents=True, exist_ok=True)
    (g_dir / "rgba").mkdir(parents=True, exist_ok=True)

    # 128x128 floating square in center (not touching bottom, low elongation, uniform RGBA -> zero motion/material cues)
    mask = np.zeros((128, 128), dtype=np.uint8)
    mask[32:96, 32:96] = 255
    mask_p = g_dir / "masks" / "part_a.png"
    cv2.imwrite(str(mask_p), mask)

    unres = np.zeros((128, 128), dtype=np.uint8)
    unres_p = g_dir / "masks" / "unresolved.png"
    cv2.imwrite(str(unres_p), unres)

    rgba = np.zeros((128, 128, 4), dtype=np.uint8)
    rgba[32:96, 32:96] = [128, 128, 128, 255]
    rgba_p = g_dir / "rgba" / "source.png"
    cv2.imwrite(str(rgba_p), rgba)

    graph: Dict[str, Any] = {
        "schema_version": PART_GRAPH_SCHEMA_VERSION,
        "asset": {
            "id": "synthetic_minimal_signalless",
            "pipeline": "object",
            "canvas_px": [128, 128],
            "skeleton_free": True,
            "source_sha256": sha256_file(rgba_p),
            "pixel_to_viewport": {"offset": [0.0, 0.0], "scale": [1.0, 1.0]},
            "viewport_to_pixel": {"offset": [0.0, 0.0], "scale": [1.0, 1.0]},
        },
        "foreground_domain_mask": "res_mask",
        "unresolved_mask": "res_unres",
        "resources": {
            "res_src": {
                "kind": "rgba",
                "path": "rgba/source.png",
                "sha256": sha256_file(rgba_p),
                "size_px": [128, 128],
                "coord_space": "canvas_px",
                "align_error_px": 0.0,
                "view_id": "primary",
                "view_transform": None,
            },
            "res_mask": {
                "kind": "mask",
                "path": "masks/part_a.png",
                "sha256": sha256_file(mask_p),
                "size_px": [128, 128],
                "coord_space": "canvas_px",
                "align_error_px": 0.0,
                "view_id": "primary",
                "view_transform": None,
            },
            "res_unres": {
                "kind": "mask",
                "path": "masks/unresolved.png",
                "sha256": sha256_file(unres_p),
                "size_px": [128, 128],
                "coord_space": "canvas_px",
                "align_error_px": 0.0,
                "view_id": "primary",
                "view_transform": None,
            },
        },
        "parts": [
            {
                "id": "part_block",
                "role": "custom",
                "parent_id": None,
                "confidence": 1.0,
                "review_state": "verified",
                "visible_mask": "res_mask",
                "protected_mask": None,
                "anchors": [],
                "regions": [
                    {
                        "id": "reg_block_main",
                        "mask": "res_mask",
                        "material": "unknown",
                        "motion": "unknown",
                        "bindings": [],
                    }
                ],
                "evidence": ["test:signalless" if signalless else "test:valid"],
            }
        ],
        "relations": [],
        "repairs": [],
        "checks": [],
    }
    pg_p = g_dir / "part_graph.json"
    pg_p.write_text(json.dumps(graph, indent=2), encoding="utf-8")
    val = validate_part_graph(g_dir, graph)
    assert val["valid"], f"Minimal synthetic graph invalid: {val['errors']}"

    manifest_p = run_dir / "m2_03b_manifest.json"
    manifest_p.write_text(
        json.dumps(
            {
                "status": "completed_godot_verified",
                "g1_part_graphs": {"synthetic_minimal": {"valid": True}},
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return manifest_p


class TestM203CClassifierRules(unittest.TestCase):
    """C02: Two-axis independence, order invariance, non-mutation, and fail-to-review rules."""

    def test_two_axis_decisions_order_invariant_and_non_mutating(self) -> None:
        cases = [
            (["leather_grain", "flex_joint"], "leather", "weighted", "auto"),
            (["leather_grain", "rigid_span", "ground_contact"], "leather", "rigid", "auto"),
            (["metal_surface", "rigid_span"], "metal", "rigid", "auto"),
            (["woven_folds", "free_panel"], "fabric", "cloth", "auto"),
            (["fur_surface", "serial_anchors"], "fur", "chain", "auto"),
            (["thin_sheet", "boundary_anchors"], "membrane", "membrane", "auto"),
            (["wood_grain", "hinge"], "wood", "rigid", "auto"),
            (["soil_surface", "fixed_base"], "terrain", "static", "auto"),
        ]
        for ev, exp_mat, exp_mot, exp_state in cases:
            inp_fwd = {"pipeline": "character", "evidence": list(ev)}
            snap = copy.deepcopy(inp_fwd)
            out_fwd = classify_region(inp_fwd)
            self.assertEqual(inp_fwd, snap, "classify_region must never mutate input")

            inp_rev = {"pipeline": "character", "evidence": list(reversed(ev))}
            out_rev = classify_region(inp_rev)

            self.assertEqual(out_fwd["material"], exp_mat)
            self.assertEqual(out_fwd["motion"], exp_mot)
            self.assertEqual(out_fwd["state"], exp_state)
            self.assertIn(out_fwd["motion"], SCHEMA_MOTION_ENUM)
            self.assertEqual(set(out_fwd.keys()), {"material", "motion", "state", "used", "reason"})
            self.assertEqual(out_fwd, out_rev)

    def test_missing_conflict_and_non_voting_contact_axis_isolation(self) -> None:
        # Empty -> review
        r_empty = classify_region({"evidence": []})
        self.assertEqual((r_empty["material"], r_empty["motion"], r_empty["state"]), ("unknown", "unknown", "review"))

        # Contact-only -> does not vote for material or motion, kept in used
        r_contact = classify_region({"evidence": ["ground_contact"]})
        self.assertEqual((r_contact["material"], r_contact["motion"], r_contact["state"]), ("unknown", "unknown", "review"))
        self.assertIn("ground_contact", r_contact["used"])

        # Motion conflict keeps valid material
        r_mconf = classify_region({"evidence": ["leather_grain", "flex_joint", "rigid_span"]})
        self.assertEqual(r_mconf["material"], "leather")
        self.assertEqual(r_mconf["motion"], "unknown")
        self.assertEqual(r_mconf["state"], "review")

        # Material conflict keeps valid motion
        r_matconf = classify_region({"evidence": ["metal_surface", "woven_folds", "free_panel"]})
        self.assertEqual(r_matconf["material"], "unknown")
        self.assertEqual(r_matconf["motion"], "cloth")
        self.assertEqual(r_matconf["state"], "review")

        # Unknown/weak tokens cannot produce a decision -> review (still recorded in `used` for traceability)
        r_weak = classify_region({"evidence": ["color_hint_brown", "near_bottom_guess"]})
        self.assertEqual((r_weak["material"], r_weak["motion"], r_weak["state"]), ("unknown", "unknown", "review"))
        self.assertEqual(r_weak["used"], ["color_hint_brown", "near_bottom_guess"])


class TestM203CBlindedIsolationAndInvariance(unittest.TestCase):
    """C03: Blinded mode strips all IDs/roles/labels/filenames and is invariant to renaming & order."""

    def test_blinded_payload_strips_ids_roles_labels_and_filenames(self) -> None:
        g_dir = DEFAULT_FIX5_MANIFEST.parent / "part_graphs" / "front_fix1"
        g_doc = json.loads((g_dir / "part_graph.json").read_text(encoding="utf-8"))
        payload, _ = build_blinded_graph_payload(g_dir, g_doc, rig_ctx=None)

        # Collect all string values anywhere in blinded payload (excluding numpy arrays)
        strings_found = []

        def _walk(obj: Any) -> None:
            if isinstance(obj, str):
                strings_found.append(obj)
            elif isinstance(obj, dict):
                for k, v in obj.items():
                    if isinstance(k, str):
                        strings_found.append(k)
                    _walk(v)
            elif isinstance(obj, (list, tuple)):
                for item in obj:
                    _walk(item)

        _walk(payload)
        joined = " ".join(strings_found).lower()
        for forbidden in ("boot", "cuff", "sole", "hem", "leather", "weighted", "front_fix1", ".png", "role"):
            self.assertNotIn(forbidden, joined, f"Blinded payload leaked forbidden string: {forbidden}")

    def test_invariance_under_poisoned_labels_renamed_ids_and_reversed_lists(self) -> None:
        src_run = DEFAULT_FIX5_MANIFEST.parent
        for rel in ("part_graphs/front_fix1", "part_graphs/real_armor", "part_graphs/synthetic/synthetic_creature"):
            g_dir = src_run / rel
            g_doc = json.loads((g_dir / "part_graph.json").read_text(encoding="utf-8"))
            inv = verify_blinded_id_and_order_invariance(g_dir, g_doc, rig_ctx=None)
            self.assertTrue(inv["passed"], f"Invariance failed on {rel}: {inv['diffs']}")
            self.assertEqual(inv["diff_count"], 0)


class TestM203CCanonicalRunArtifacts(unittest.TestCase):
    """C01, C03, C04 verification against canonical M2-03C isolated run."""

    @classmethod
    def setUpClass(cls) -> None:
        if not CANONICAL_M203C_RUN.is_dir():
            raise unittest.SkipTest(f"Canonical M2-03C run not found: {CANONICAL_M203C_RUN}")
        cls.manifest = json.loads((CANONICAL_M203C_RUN / "m2_03c_manifest.json").read_text(encoding="utf-8"))
        cls.profiles_preserve = json.loads((CANONICAL_M203C_RUN / "profiles.json").read_text(encoding="utf-8"))
        cls.profiles_blinded = json.loads((CANONICAL_M203C_RUN / "profiles_blinded.json").read_text(encoding="utf-8"))
        cls.tables_md = (CANONICAL_M203C_RUN / "m2_03c_tables.md").read_text(encoding="utf-8")

    def test_c01_counts_unique_keys_preservation_and_tables_sync(self) -> None:
        m = self.manifest
        self.assertEqual(m["status"], "completed_verified")
        self.assertEqual(m["gate_errors"], [])
        self.assertEqual(m["totals"]["graphs"], 9)
        self.assertEqual(m["totals"]["parts"], 81)
        self.assertEqual(m["totals"]["regions"], 83)
        self.assertTrue(m["protected_integrity"]["all_protected_files_unchanged"])

        p_rows = self.profiles_preserve["profiles"]
        b_rows = self.profiles_blinded["profiles"]
        self.assertEqual(len(p_rows), 83)
        self.assertEqual(len(b_rows), 83)

        p_keys = [(r["asset_id"], r["part_id"], r["region_id"]) for r in p_rows]
        b_keys = [(r["asset_id"], r["part_id"], r["region_id"]) for r in b_rows]
        self.assertEqual(len(set(p_keys)), 83)
        self.assertEqual(p_keys, b_keys)

        for r in p_rows:
            self.assertEqual(r["mode"], "preserve_approved")
            self.assertTrue(r["protected_manual_values"]["preserved_unmodified"])
            self.assertIsNone(r["confidence"])
            self.assertIn(r["proposal"]["motion"], SCHEMA_MOTION_ENUM)

        self.assertEqual(self.tables_md, generate_m2_03c_markdown_tables(m))

    def test_c03_all_four_pipelines_have_grounded_motion_and_zero_invariance_diff(self) -> None:
        m = self.manifest
        self.assertTrue(m["c03_every_pipeline_has_motion"])
        self.assertTrue(m["c03_all_invariance_passed"])
        for pl in VALID_PIPELINES:
            self.assertGreaterEqual(m["pipeline_summary"][pl]["motion_proposed"], 1, f"Pipeline {pl} has no grounded motion")
        for g in m["graphs_audit"]:
            self.assertTrue(g["approved_values_preserved"])
            self.assertEqual(g["id_order_invariance"]["diff_count"], 0)

    def test_c04_blinded_landmark_motions_and_zero_wrong_cases(self) -> None:
        m = self.manifest
        self.assertTrue(m["c04_all_matched"])
        self.assertEqual(m["wrong_motion_cases"], [])
        self.assertEqual(len(m["c04_landmarks"]), 12)
        for c in m["c04_landmarks"]:
            self.assertTrue(c["matched"], f"Landmark mismatch: {c}")
            self.assertTrue(c["inference_sources"], f"Missing inference_sources on {c['region_id']}")

        by_key = {(r["asset_id"], r["part_id"], r["region_id"]): r for r in self.profiles_blinded["profiles"]}
        # Explicit check on boot cuffs & soles ground_contact
        self.assertEqual(by_key[("front_fix1", "part_left_boot", "reg_left_boot_cuff")]["proposal"]["motion"], "weighted")
        self.assertEqual(by_key[("front_fix1", "part_right_boot", "reg_right_boot_cuff")]["proposal"]["motion"], "weighted")
        self.assertEqual(by_key[("front_fix1", "part_left_boot", "reg_left_boot_sole")]["proposal"]["motion"], "rigid")
        self.assertIn("ground_contact", by_key[("front_fix1", "part_left_boot", "reg_left_boot_sole")]["used"])
        self.assertEqual(by_key[("front_fix1", "part_right_boot", "reg_right_boot_sole")]["proposal"]["motion"], "rigid")
        self.assertIn("ground_contact", by_key[("front_fix1", "part_right_boot", "reg_right_boot_sole")]["used"])


class TestM203CDeterminismAndNegativeFailClosed(unittest.TestCase):
    """C05: Repeat-run determinism, signalless review routing, and fail-closed negative cases."""

    def test_valid_signalless_graph_routes_to_review_and_is_deterministic(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tpath = Path(tmp)
            manifest_p = _make_valid_minimal_run(tpath, signalless=True)
            out1 = tpath / "out_1"
            out2 = tpath / "out_2"

            # Without --allow-custom-inputs, default verified_inventory mode MUST reject (never auto-downgrade!)
            rc_default_reject = cli_main(["--out-dir", str(tpath / "out_reject"), "--source-manifest", str(manifest_p)])
            self.assertNotEqual(rc_default_reject, 0)
            self.assertFalse((tpath / "out_reject" / "m2_03c_manifest.json").exists())

            # Contradictory CLI flags MUST be rejected
            rc_bad_flags = cli_main([
                "--out-dir", str(tpath / "out_bad_flags"),
                "--source-manifest", str(manifest_p),
                "--allow-custom-inputs",
                "--source-inventory", str(ROOT / "runs/review-m203b-fix5-481a/inputs.json"),
            ])
            self.assertNotEqual(rc_bad_flags, 0)

            # Explicit custom_unverified mode succeeds cleanly, routes signalless region to review, NEVER completed_verified
            rc1 = cli_main(["--out-dir", str(out1), "--source-manifest", str(manifest_p), "--allow-custom-inputs"])
            rc2 = cli_main(["--out-dir", str(out2), "--source-manifest", str(manifest_p), "--allow-custom-inputs"])
            self.assertEqual(rc1, 0)
            self.assertEqual(rc2, 0)

            m1 = json.loads((out1 / "m2_03c_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(m1["input_mode"], "custom_unverified")
            self.assertEqual(m1["status"], "completed_custom_unverified")

            # Byte-identical deterministic outputs across repeated runs
            self.assertEqual(sha256_file(out1 / "profiles.json"), sha256_file(out2 / "profiles.json"))
            self.assertEqual(sha256_file(out1 / "profiles_blinded.json"), sha256_file(out2 / "profiles_blinded.json"))

            bdoc = json.loads((out1 / "profiles_blinded.json").read_text(encoding="utf-8"))
            self.assertEqual(bdoc["region_count"], 1)
            row = bdoc["profiles"][0]
            self.assertEqual(row["proposal"]["material"], "unknown")
            self.assertEqual(row["proposal"]["motion"], "unknown")
            self.assertEqual(row["state"], "review")
            self.assertIsNone(row["confidence"])

            # Overwrite refusal on non-empty out-dir
            rc_overwrite = cli_main(["--out-dir", str(out1), "--source-manifest", str(manifest_p), "--allow-custom-inputs"])
            self.assertNotEqual(rc_overwrite, 0)

    def test_negative_corrupt_json_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tpath = Path(tmp)
            manifest_p = _make_valid_minimal_run(tpath)
            pg_p = manifest_p.parent / "part_graphs/synthetic/synthetic_minimal/part_graph.json"
            pg_p.write_text("{corrupt json", encoding="utf-8")
            rc = cli_main(["--out-dir", str(tpath / "out"), "--source-manifest", str(manifest_p), "--allow-custom-inputs"])
            self.assertNotEqual(rc, 0)

    def test_negative_resource_hash_mismatch_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tpath = Path(tmp)
            manifest_p = _make_valid_minimal_run(tpath)
            mask_p = manifest_p.parent / "part_graphs/synthetic/synthetic_minimal/masks/part_a.png"
            mask_p.write_bytes(mask_p.read_bytes() + b"\x00")
            rc = cli_main(["--out-dir", str(tpath / "out"), "--source-manifest", str(manifest_p), "--allow-custom-inputs"])
            self.assertNotEqual(rc, 0)

    def test_negative_missing_mask_and_empty_regions_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tpath = Path(tmp)
            manifest_p = _make_valid_minimal_run(tpath)
            pg_p = manifest_p.parent / "part_graphs/synthetic/synthetic_minimal/part_graph.json"
            doc = json.loads(pg_p.read_text(encoding="utf-8"))
            doc["parts"][0]["regions"] = []
            pg_p.write_text(json.dumps(doc), encoding="utf-8")
            rc1 = cli_main(["--out-dir", str(tpath / "out_empty_reg"), "--source-manifest", str(manifest_p), "--allow-custom-inputs"])
            self.assertNotEqual(rc1, 0)

        with tempfile.TemporaryDirectory() as tmp:
            tpath = Path(tmp)
            manifest_p = _make_valid_minimal_run(tpath)
            mask_p = manifest_p.parent / "part_graphs/synthetic/synthetic_minimal/masks/part_a.png"
            mask_p.unlink()
            rc2 = cli_main(["--out-dir", str(tpath / "out_missing_mask"), "--source-manifest", str(manifest_p), "--allow-custom-inputs"])
            self.assertNotEqual(rc2, 0)

    def test_negative_duplicate_region_key_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tpath = Path(tmp)
            manifest_p = _make_valid_minimal_run(tpath)
            pg_p = manifest_p.parent / "part_graphs/synthetic/synthetic_minimal/part_graph.json"
            doc = json.loads(pg_p.read_text(encoding="utf-8"))
            dup = copy.deepcopy(doc["parts"][0]["regions"][0])
            doc["parts"][0]["regions"].append(dup)
            pg_p.write_text(json.dumps(doc), encoding="utf-8")
            rc = cli_main(["--out-dir", str(tpath / "out_dup"), "--source-manifest", str(manifest_p), "--allow-custom-inputs"])
            self.assertNotEqual(rc, 0)


class TestM203CSourceInventoryRegression(unittest.TestCase):
    """C05 Fix 1 regression: independent fix5 inventory verification on intact copies & tampered inputs."""

    def test_fix1_runs_are_byte_identical_and_preserve_v1_0_0_proposals(self) -> None:
        if not CANONICAL_M203C_RUN.is_dir() or not CANONICAL_M203C_RUN_REPEAT.is_dir():
            self.skipTest("Fix 1 canonical runs not found.")
        self.assertEqual(
            sha256_file(CANONICAL_M203C_RUN / "profiles.json"),
            sha256_file(CANONICAL_M203C_RUN_REPEAT / "profiles.json"),
        )
        self.assertEqual(
            sha256_file(CANONICAL_M203C_RUN / "profiles_blinded.json"),
            sha256_file(CANONICAL_M203C_RUN_REPEAT / "profiles_blinded.json"),
        )
        m1 = json.loads((CANONICAL_M203C_RUN / "m2_03c_manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(m1["input_mode"], "verified_inventory")
        self.assertTrue(m1["inventory_verification"]["verified"])
        self.assertEqual(m1["inventory_verification"]["graphs_verified_count"], 9)

        if CANONICAL_M203C_V1_RUN.is_dir():
            for fname in ("profiles.json", "profiles_blinded.json"):
                v1_doc = json.loads((CANONICAL_M203C_V1_RUN / fname).read_text(encoding="utf-8"))
                f1_doc = json.loads((CANONICAL_M203C_RUN / fname).read_text(encoding="utf-8"))
                self.assertEqual(v1_doc["profiles"], f1_doc["profiles"], f"Proposal drift vs v1.0.0 in {fname}")
            v1_cfg = json.loads((CANONICAL_M203C_V1_RUN / "config_locked.json").read_text(encoding="utf-8"))
            f1_cfg = json.loads((CANONICAL_M203C_RUN / "config_locked.json").read_text(encoding="utf-8"))
            self.assertEqual(v1_cfg["formulas_and_thresholds"], f1_cfg["formulas_and_thresholds"])

    def test_inventory_accepts_intact_copy_and_rejects_all_tampered_fix5_variants(self) -> None:
        src_run = DEFAULT_FIX5_MANIFEST.parent
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)

            def _clone_fix5(name: str) -> Path:
                dst = base / name
                shutil.copytree(src_run / "bundle", dst / "bundle")
                shutil.copytree(src_run / "part_graphs", dst / "part_graphs")
                shutil.copyfile(DEFAULT_FIX5_MANIFEST, dst / "m2_03b_manifest.json")
                return dst

            # 1. Intact copy at another directory path -> PASS (completed_verified)
            clean_dir = _clone_fix5("clean")
            clean_out = clean_dir / "out"
            rc_clean = cli_main(["--source-manifest", str(clean_dir / "m2_03b_manifest.json"), "--out-dir", str(clean_out)])
            self.assertEqual(rc_clean, 0)
            clean_m = json.loads((clean_out / "m2_03c_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(clean_m["status"], "completed_verified")
            self.assertEqual(clean_m["totals"]["regions"], 83)
            if CANONICAL_M203C_RUN.is_dir():
                self.assertEqual(
                    sha256_file(clean_out / "profiles.json"),
                    sha256_file(CANONICAL_M203C_RUN / "profiles.json"),
                )
                self.assertEqual(
                    sha256_file(clean_out / "profiles_blinded.json"),
                    sha256_file(CANONICAL_M203C_RUN / "profiles_blinded.json"),
                )

            # 2. Tampered material label on reg_belt_main -> REJECT
            mat_dir = _clone_fix5("tampered_material")
            pg_mat = mat_dir / "part_graphs/front_fix1/part_graph.json"
            doc_mat = json.loads(pg_mat.read_text(encoding="utf-8"))
            r_belt = next(r for p in doc_mat["parts"] for r in p["regions"] if r["id"] == "reg_belt_main")
            r_belt["material"] = "metal"
            pg_mat.write_text(json.dumps(doc_mat), encoding="utf-8")
            rc_mat = cli_main(["--source-manifest", str(mat_dir / "m2_03b_manifest.json"), "--out-dir", str(mat_dir / "out")])
            self.assertNotEqual(rc_mat, 0)
            self.assertFalse((mat_dir / "out" / "m2_03c_manifest.json").exists())

            # 3. Renamed region key reg_belt_main -> reg_replaced -> REJECT
            key_dir = _clone_fix5("changed_key")
            pg_key = key_dir / "part_graphs/front_fix1/part_graph.json"
            doc_key = json.loads(pg_key.read_text(encoding="utf-8"))
            r_belt2 = next(r for p in doc_key["parts"] for r in p["regions"] if r["id"] == "reg_belt_main")
            r_belt2["id"] = "reg_replaced"
            pg_key.write_text(json.dumps(doc_key), encoding="utf-8")
            rc_key = cli_main(["--source-manifest", str(key_dir / "m2_03b_manifest.json"), "--out-dir", str(key_dir / "out")])
            self.assertNotEqual(rc_key, 0)
            self.assertFalse((key_dir / "out" / "m2_03c_manifest.json").exists())

            # 4. Removed region reg_left_boot_sole -> REJECT
            rem_dir = _clone_fix5("missing_region")
            pg_rem = rem_dir / "part_graphs/front_fix1/part_graph.json"
            doc_rem = json.loads(pg_rem.read_text(encoding="utf-8"))
            regs_multi = next(p["regions"] for p in doc_rem["parts"] if len(p["regions"]) > 1)
            regs_multi.pop()
            pg_rem.write_text(json.dumps(doc_rem), encoding="utf-8")
            rc_rem = cli_main(["--source-manifest", str(rem_dir / "m2_03b_manifest.json"), "--out-dir", str(rem_dir / "out")])
            self.assertNotEqual(rc_rem, 0)
            self.assertFalse((rem_dir / "out" / "m2_03c_manifest.json").exists())

            # 5. Missing graph real_crossed in manifest -> REJECT (never auto-downgrade)
            mg_dir = _clone_fix5("missing_graph")
            mf_mg = mg_dir / "m2_03b_manifest.json"
            doc_mg = json.loads(mf_mg.read_text(encoding="utf-8"))
            del doc_mg["g1_part_graphs"]["real_crossed"]
            mf_mg.write_text(json.dumps(doc_mg), encoding="utf-8")
            rc_mg = cli_main(["--source-manifest", str(mf_mg), "--out-dir", str(mg_dir / "out")])
            self.assertNotEqual(rc_mg, 0)
            self.assertFalse((mg_dir / "out" / "m2_03c_manifest.json").exists())

            # 6. Tampered internal PNG mask resource while manifest & part_graph.json stay intact -> REJECT
            png_dir = _clone_fix5("tampered_mask_png")
            mask_files = sorted((png_dir / "part_graphs/front_fix1/masks").glob("*.png"))
            self.assertTrue(mask_files)
            mask_files[0].write_bytes(mask_files[0].read_bytes() + b"\x00")
            rc_png = cli_main(["--source-manifest", str(png_dir / "m2_03b_manifest.json"), "--out-dir", str(png_dir / "out")])
            self.assertNotEqual(rc_png, 0)
            self.assertFalse((png_dir / "out" / "m2_03c_manifest.json").exists())


if __name__ == "__main__":
    unittest.main()
