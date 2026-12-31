"""Unit, error-injection, and workspace audit tests for M2-01 front Godot Skeleton2D rig."""

from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path

from processing.m2_01_rig import (
    DEFAULT_FRONT_M1_META,
    DEFAULT_MV05_MANIFEST,
    EXPECTED_MV05_MANIFEST_SHA256,
    NAMED_19_LAYERS,
    ROOT,
    build_front_rig_spec,
    build_rig_meshes_and_weights,
    generate_m2_01_markdown_tables,
    load_front_19_layers_and_patches,
    validate_rig_spec_and_meshes,
    verify_m2_01_inputs,
)


class TestM201FrontRig(unittest.TestCase):
    def test_missing_tampered_or_ctrl_front_source_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            with self.assertRaises(FileNotFoundError):
                verify_m2_01_inputs(t / "missing.json", DEFAULT_MV05_MANIFEST)
            with self.assertRaises(ValueError) as ctx_ctrl:
                verify_m2_01_inputs(t / "ctrl_front/metadata.json", DEFAULT_MV05_MANIFEST)
            self.assertIn("ctrl_front", str(ctx_ctrl.exception).lower())

            if DEFAULT_FRONT_M1_META.is_file() and DEFAULT_MV05_MANIFEST.is_file():
                with self.assertRaises(ValueError) as ctx_sha:
                    verify_m2_01_inputs(
                        DEFAULT_FRONT_M1_META,
                        DEFAULT_MV05_MANIFEST,
                        expected_mv05_sha256="0" * 64,
                    )
                self.assertIn("sha-256 mismatch", str(ctx_sha.exception).lower())

    def test_real_front_rig_spec_and_meshes_pass_all_invariants(self) -> None:
        if not (DEFAULT_FRONT_M1_META.is_file() and DEFAULT_MV05_MANIFEST.is_file()):
            self.skipTest("Canonical front M1 or MV-05 manifest missing.")
        src = verify_m2_01_inputs(DEFAULT_FRONT_M1_META, DEFAULT_MV05_MANIFEST)
        bundle = load_front_19_layers_and_patches(src)
        self.assertEqual(bundle["rest_logical_diff"]["A_split"], 0)
        self.assertEqual(bundle["rest_logical_diff"]["B_full"], 0)
        self.assertEqual(bundle["rest_logical_diff"]["B_axilla_C_rear_hem"], 0)

        rig_spec = build_front_rig_spec(bundle)
        self.assertEqual(rig_spec["bone_count"], 22)
        meshes = build_rig_meshes_and_weights(rig_spec, bundle)
        for req in NAMED_19_LAYERS + ["residual"]:
            self.assertIn(req, meshes)
        val = validate_rig_spec_and_meshes(rig_spec, meshes)
        self.assertTrue(val["valid"], f"Unexpected validation errors: {val['errors']}")

    def test_validator_catches_broken_bone_tree_side_swap_bad_weights_pivot_and_double_transform(self) -> None:
        if not (DEFAULT_FRONT_M1_META.is_file() and DEFAULT_MV05_MANIFEST.is_file()):
            self.skipTest("Canonical front M1 or MV-05 manifest missing.")
        src = verify_m2_01_inputs(DEFAULT_FRONT_M1_META, DEFAULT_MV05_MANIFEST)
        bundle = load_front_19_layers_and_patches(src)
        rig_spec = build_front_rig_spec(bundle)
        meshes = build_rig_meshes_and_weights(rig_spec, bundle)

        # 1. Broken bone tree: cycle pelvis -> torso -> pelvis
        cyc = copy.deepcopy(rig_spec)
        for b in cyc["bones"]:
            if b["id"] == "pelvis":
                b["parent"] = "torso"
        v_cyc = validate_rig_spec_and_meshes(cyc, meshes)
        self.assertFalse(v_cyc["valid"])
        self.assertTrue(any("bone_cycle" in e for e in v_cyc["errors"]))

        # 2. Broken bone tree: missing parent
        orph = copy.deepcopy(rig_spec)
        for b in orph["bones"]:
            if b["id"] == "left_hand":
                b["parent"] = "nonexistent_bone"
        v_orph = validate_rig_spec_and_meshes(orph, meshes)
        self.assertFalse(v_orph["valid"])
        self.assertTrue(any("missing_parent:left_hand" in e for e in v_orph["errors"]))

        # 3. Side swap: put body-left shoulder on viewer-left half (x < 181)
        swap = copy.deepcopy(rig_spec)
        for b in swap["bones"]:
            if b["id"] == "left_upper_arm":
                b["head_px"] = [90.0, 203.0]
        v_swap = validate_rig_spec_and_meshes(swap, meshes)
        self.assertFalse(v_swap["valid"])
        self.assertTrue(any("side_swap_left_on_wrong_half:left_upper_arm" in e for e in v_swap["errors"]))

        # 4. Bad pivot: out of canvas bounds
        bad_piv = copy.deepcopy(rig_spec)
        for b in bad_piv["bones"]:
            if b["id"] == "right_hand":
                b["head_px"] = [-25.0, 411.0]
        v_piv = validate_rig_spec_and_meshes(bad_piv, meshes)
        self.assertFalse(v_piv["valid"])
        self.assertTrue(any("pivot_out_of_bounds:right_hand" in e for e in v_piv["errors"]))

        # 5. Bad weights: sum != 1.0 and unbound vertex (0 weight)
        bad_w = copy.deepcopy(meshes)
        for bk in bad_w["left_forearm"]["bone_weights"]:
            bad_w["left_forearm"]["bone_weights"][bk][0] = 0.0
        v_w = validate_rig_spec_and_meshes(rig_spec, bad_w)
        self.assertFalse(v_w["valid"])
        self.assertTrue(any("unbound_vertices:left_forearm" in e for e in v_w["errors"]))
        self.assertTrue(any("weight_sum_not_one:left_forearm" in e for e in v_w["errors"]))

        # 6. Double transform risk (skeleton_bound=True AND attach_bone set)
        dbl = copy.deepcopy(meshes)
        dbl["torso"]["attach_bone"] = "torso"
        v_dbl = validate_rig_spec_and_meshes(rig_spec, dbl)
        self.assertFalse(v_dbl["valid"])
        self.assertTrue(any("double_transform_risk:torso" in e for e in v_dbl["errors"]))

    def test_workspace_m2_01_manifest_godot_renders_and_tables_if_present(self) -> None:
        m_path = ROOT / "runs/m2-01/20261230-m2-01-final/run_1/m2_01_manifest.json"
        if not m_path.is_file():
            self.skipTest("M2-01 final manifest not present yet.")
        m = json.loads(m_path.read_text(encoding="utf-8"))
        self.assertEqual(m["status"], "completed_godot_verified")
        self.assertEqual(m["inputs"]["mv05_manifest_sha256"], EXPECTED_MV05_MANIFEST_SHA256)
        self.assertTrue(m["protected_integrity"]["all_protected_files_unchanged"])

        ev = m["evaluation"]
        cv = ev["cross_variant_rest_0deg_diff"]
        self.assertEqual(cv["A_split_vs_B_full_px"], 0)
        self.assertEqual(cv["A_split_vs_B_axilla_C_rear_hem_px"], 0)
        self.assertTrue(cv["zero_patch_leak_at_rest_verified"])

        for vid in ("A_split", "B_full", "B_axilla_C_rear_hem"):
            vd = ev["variants"][vid]
            ri = vd["rest_integrity"]
            rh = vd["rig_health"]
            self.assertEqual(ri["logical_rgba_diff_px"], 0)
            self.assertEqual(ri["godot_opaque_diff_vs_raw_px"], 0)
            self.assertEqual(ri["godot_diff_vs_subviewport_ref_px"], 0)
            self.assertEqual(ri["drift_after_cycle_rgba_px"], 0)
            self.assertLessEqual(ri["max_return_to_rest_bone_drift_px"], 0.001)
            self.assertEqual(rh["total_flipped_triangles"], 0)
            self.assertEqual(rh["total_degenerate_triangles"], 0)
            self.assertEqual(rh["total_unbound_vertices"], 0)
            self.assertEqual(rh["total_double_transform_meshes"], 0)
            self.assertTrue(rh["all_child_follows_parent_ok"])
            self.assertTrue(rh["all_opposite_side_still_ok"])

        saved_md = (m_path.parent / "m2_01_tables.md").read_text(encoding="utf-8")
        regen_md = generate_m2_01_markdown_tables(m)
        self.assertEqual(regen_md, saved_md)


if __name__ == "__main__":
    unittest.main()
