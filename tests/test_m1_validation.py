"""Automated tests for M1-05 safe reproduction, path handling, and full M1 validation."""

from __future__ import annotations

import copy
import os
import pathlib
import shutil
import tempfile
import unittest
from unittest import mock

from scripts import m1_mesh, validate_m1

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent


def _latest_m1_05_run() -> pathlib.Path:
    root = REPO_ROOT / "runs" / "m1-05"
    candidates = sorted(
        p for p in root.iterdir() if p.is_dir() and (p / "m1_05_validation.json").exists()
    )
    if not candidates:
        raise FileNotFoundError("No completed runs/m1-05 validation run found")
    return candidates[-1]


class M1ValidationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.run_dir = _latest_m1_05_run()
        cls.doc = m1_mesh.read_json(cls.run_dir / "m1_05_validation.json")

    def test_safe_paths_with_spaces_refuse_overwrite_and_preserve_marker(self) -> None:
        with tempfile.TemporaryDirectory(prefix="m1 05 path test ") as tmp:
            tmp_root = pathlib.Path(tmp)

            # 1. Existing directory with marker file MUST NOT be overwritten or wiped
            guarded = tmp_root / "existing run dir"
            (guarded / "bundle").mkdir(parents=True)
            marker = guarded / "bundle" / "keep_me.marker"
            marker.write_text("DO_NOT_DELETE", encoding="utf-8")

            rc_prep = m1_mesh.main(["--out-dir", str(guarded), "--prepare"])
            self.assertNotEqual(rc_prep, 0)
            self.assertTrue(marker.exists(), "Marker file was deleted during refused prepare!")
            self.assertEqual(marker.read_text(encoding="utf-8"), "DO_NOT_DELETE")

            # 2. Fresh directory with spaces succeeds for --prepare
            fresh_spaced = tmp_root / "fresh spaced run"
            rc_ok = m1_mesh.main(["--out-dir", str(fresh_spaced), "--prepare"])
            self.assertEqual(rc_ok, 0)
            self.assertTrue((fresh_spaced / "bundle" / "manifest.json").exists())

            # Re-running --prepare on that same directory must refuse and preserve marker
            m2 = fresh_spaced / "bundle" / "marker2.txt"
            m2.write_text("INTACT", encoding="utf-8")
            self.assertNotEqual(m1_mesh.main(["--out-dir", str(fresh_spaced), "--prepare"]), 0)
            self.assertEqual(m2.read_text(encoding="utf-8"), "INTACT")

            # 3. Relative --out-dir and --eval-out-dir with spaces re-evaluates read-only M1-04 safely
            ref_m1_04 = validate_m1.DEFAULT_M1_04
            ref_summary_sha_before = m1_mesh.sha256_file(ref_m1_04 / "m1_04_summary.json")

            # Calling --evaluate without --eval-out-dir on an already evaluated run must refuse
            rel_ref = os.path.relpath(ref_m1_04, REPO_ROOT)
            self.assertNotEqual(m1_mesh.main(["--out-dir", rel_ref, "--evaluate"]), 0)

            # Re-evaluating into a separate directory with spaces succeeds without touching source
            eval_out = tmp_root / "re eval with spaces"
            rc_eval = m1_mesh.main(
                ["--out-dir", rel_ref, "--evaluate", "--eval-out-dir", str(eval_out)]
            )
            self.assertEqual(rc_eval, 0)
            self.assertTrue((eval_out / "m1_04_summary.json").exists())
            self.assertTrue((eval_out / "comparison_light.png").exists())
            self.assertTrue((eval_out / "comparison_dark.png").exists())
            self.assertEqual(
                ref_summary_sha_before,
                m1_mesh.sha256_file(ref_m1_04 / "m1_04_summary.json"),
            )

    def test_fault_injection_pixel_anchor_triangle_and_cli_nonzero_exit(self) -> None:
        repro_dir = self.run_dir / "repro_m1_04"
        manifest = m1_mesh.read_json(repro_dir / "bundle" / "manifest.json")
        res = validate_m1.run_fault_injection_checks(repro_dir, manifest)
        self.assertTrue(res["passed"], res)
        self.assertTrue(res["caught_1_pixel_outside"])
        self.assertTrue(res["caught_1_pixel_neutral"])
        self.assertTrue(res["caught_1_pixel_protected_above"])
        self.assertTrue(res["caught_1_anchor_slip"])
        self.assertTrue(res["caught_1_triangle_flip_and_degenerate"])

        # CLI must return non-zero on invalid sample count or missing input directory
        self.assertNotEqual(validate_m1.main(["--samples", "100", "--audit"]), 0)
        self.assertNotEqual(
            validate_m1.main(["--out-dir", str(self.run_dir / "nonexistent_dir"), "--audit"]), 0
        )

    def test_m1_05_validation_report_and_source_integrity(self) -> None:
        self.assertTrue(self.doc["hard_gates_passed"])
        self.assertTrue(self.doc["source_integrity"]["passed"])

        # Re-verify read-only milestone hashes on disk right now
        current_hashes = validate_m1.collect_all_readonly_hashes()
        self.assertEqual(self.doc["source_integrity"]["hashes_sha256"], current_hashes)

        # Layer audit passed
        la = self.doc["layer_and_data_audit"]
        self.assertTrue(la["passed"])
        self.assertEqual(la["samples"]["front"]["layer_count"], 18)
        self.assertEqual(la["samples"]["front"]["residual_px"], 343)
        self.assertEqual(la["samples"]["crossed"]["layer_count"], 22)
        self.assertEqual(la["samples"]["crossed"]["residual_px"], 3774)
        self.assertEqual(la["samples"]["crossed"]["missing_labels"], ["left_hand", "right_hand"])

        # 444/444 byte-exact PNG reproduction
        gr = self.doc["godot_repro_audit"]
        self.assertTrue(gr["passed"])
        self.assertEqual(gr["total_pngs_compared"], 444)
        self.assertEqual(gr["byte_exact_matches"], 444)

        # Dense >= 241 geometry audit separating visible vs transparent triangles
        dg = self.doc["dense_geometry_audit"]
        self.assertTrue(dg["passed"])
        self.assertGreaterEqual(dg["samples_per_preset"], 241)
        self.assertEqual(dg["total_flipped_triangles"], 0)
        self.assertEqual(dg["total_degenerate_triangles"], 0)
        for sid, sdata in dg["subjects"].items():
            self.assertGreater(sdata["visible_triangles"], 0, sid)
            self.assertGreater(sdata["transparent_or_hidden_triangles"], 0, sid)

        # Cycle boundary & dynamic-branch tau=0 check
        cb = self.doc["cycle_boundary_and_near_neutral_audit"]
        for sid, sdata in cb.items():
            self.assertEqual(sdata["dynamic_branch_at_tau_0_vs_rest_diff_px"]["rigid"], 0, sid)
            self.assertEqual(sdata["dynamic_branch_at_tau_0_vs_rest_diff_px"]["soft"], 0, sid)

        # Separate performance timings with p50/p95 and n=54
        perf = self.doc["performance_audit"]
        self.assertEqual(perf["godot_gdscript_headless"]["pair_render_ms_all_dynamic"]["n"], 54)
        self.assertEqual(perf["python_cpu_separate_benchmark"]["rigid_only"]["n"], 54)
        self.assertEqual(perf["python_cpu_separate_benchmark"]["soft_only"]["n"], 54)
        self.assertEqual(perf["python_cpu_separate_benchmark"]["pair_total"]["n"], 54)

        # Close-up audit sheets exist and decision matrix covers all 3 statuses
        for theme in ("light", "dark"):
            p = REPO_ROOT / self.doc["closeup_audit_sheets"][theme]
            self.assertTrue(p.exists(), f"Missing close-up sheet {p}")
        statuses = {row["status"] for row in self.doc["decision_matrix"]}
        self.assertTrue({"ĐẠT", "CẦN SỬA", "CHƯA KIỂM CHỨNG"}.issubset(statuses))
        # Clean run distinguishes narrow pilot readiness from full-body rig blockers
        self.assertTrue(self.doc["m2_recommendation"]["ready_for_controlled_m2_pilot"])
        self.assertFalse(self.doc["m2_recommendation"]["ready_for_full_body_production_rig"])
        self.assertTrue(all(not r["blocker_for_narrow_m2_pilot"] for r in self.doc["decision_matrix"]))
        self.assertTrue(any(r["blocker_for_full_body_rig"] for r in self.doc["decision_matrix"]))

    def _run_mocked_audit_and_cli(
        self,
        layer_audit: dict,
        repro_audit: dict,
        dense_audit: dict,
        boundary_audit: object,
        fault_audit: dict,
    ) -> tuple[dict | None, Exception | None, int]:
        """Runs BOTH validate_m1.run_audit and validate_m1.main --audit in memory without disk writes."""
        captured_docs: list[dict] = []

        def _capture_save(_path: pathlib.Path, data: dict) -> None:
            captured_docs.append(copy.deepcopy(data))

        with (
            mock.patch.object(validate_m1, "audit_layers_and_milestones", return_value=layer_audit),
            mock.patch.object(validate_m1, "audit_godot_repro_vs_m1_04", return_value=repro_audit),
            mock.patch.object(validate_m1, "dense_geometry_audit", return_value=dense_audit),
            mock.patch.object(validate_m1, "audit_cycle_boundaries_and_near_neutral", return_value=boundary_audit),
            mock.patch.object(validate_m1, "benchmark_performance", return_value=self.doc["performance_audit"]),
            mock.patch.object(validate_m1, "build_closeup_audit_sheets", return_value=self.doc["closeup_audit_sheets"]),
            mock.patch.object(validate_m1, "run_fault_injection_checks", return_value=fault_audit),
            mock.patch.object(m1_mesh, "save_json", side_effect=_capture_save),
        ):
            raised: Exception | None = None
            try:
                validate_m1.run_audit(self.run_dir)
            except Exception as exc:  # noqa: BLE001
                raised = exc
            doc_from_run_audit = captured_docs[0] if captured_docs else None
            rc = validate_m1.main(["--out-dir", str(self.run_dir), "--audit"])
            return doc_from_run_audit, raised, rc

    def _assert_blocked_case(
        self,
        case_name: str,
        layer: dict,
        repro: dict,
        dense: dict,
        boundary: object,
        fault: dict,
        row_index: int,
        expected_evidence_substrings: list[str],
        forbidden_evidence_substrings: list[str] | None = None,
    ) -> None:
        gates = validate_m1.evaluate_hard_gates(layer, repro, dense, boundary, fault, True)
        matrix = validate_m1.build_decision_matrix(layer, repro, dense, boundary, fault, True, gates_info=gates)
        rec = validate_m1.build_recommendation(gates, matrix)

        self.assertFalse(gates["hard_gates_passed"], f"{case_name}: hard_gates_passed should be False")
        self.assertFalse(rec["ready_for_controlled_m2_pilot"], f"{case_name}: narrow pilot should be False")
        self.assertFalse(rec["ready_for_full_body_production_rig"], f"{case_name}: full rig should be False")
        self.assertIn("KHÔNG ĐẠT", rec["verdict"], case_name)
        self.assertEqual(matrix[row_index]["status"], "CẦN SỬA", case_name)
        self.assertTrue(matrix[row_index]["blocker_for_narrow_m2_pilot"], case_name)
        self.assertTrue(matrix[row_index]["blocker_for_full_body_rig"], case_name)
        for sub in expected_evidence_substrings:
            self.assertIn(sub, matrix[row_index]["evidence"], f"{case_name}: missing {sub!r} in evidence")
        for bad in forbidden_evidence_substrings or []:
            self.assertNotIn(bad, matrix[row_index]["evidence"], f"{case_name}: forbidden {bad!r} in evidence")

        doc_out, raised, rc = self._run_mocked_audit_and_cli(layer, repro, dense, boundary, fault)
        self.assertIsInstance(raised, RuntimeError, f"{case_name}: run_audit must raise RuntimeError")
        self.assertIsNotNone(doc_out, f"{case_name}: run_audit should produce validation JSON before raising")
        assert doc_out is not None
        self.assertFalse(doc_out["hard_gates_passed"], case_name)
        self.assertFalse(doc_out["m2_recommendation"]["ready_for_controlled_m2_pilot"], case_name)
        self.assertFalse(doc_out["m2_recommendation"]["ready_for_full_body_production_rig"], case_name)
        self.assertIn("KHÔNG ĐẠT", doc_out["m2_recommendation"]["verdict"], case_name)
        self.assertNotEqual(rc, 0, f"{case_name}: CLI must exit non-zero")

    def test_dyn0_1px_injection_rigid_and_soft_fails_gates_and_cli(self) -> None:
        for branch in ("rigid", "soft"):
            layer = copy.deepcopy(self.doc["layer_and_data_audit"])
            repro = copy.deepcopy(self.doc["godot_repro_audit"])
            dense = copy.deepcopy(self.doc["dense_geometry_audit"])
            boundary = copy.deepcopy(self.doc["cycle_boundary_and_near_neutral_audit"])
            fault = copy.deepcopy(self.doc["fault_injection_audit"])

            boundary["front_left_arm"]["dynamic_branch_at_tau_0_vs_rest_diff_px"][branch] = 1
            self._assert_blocked_case(
                f"dyn0_1px_{branch}",
                layer,
                repro,
                dense,
                boundary,
                fault,
                row_index=0,
                expected_evidence_substrings=["1 px", "front_left_arm", branch],
            )

    def test_protected_above_and_outside_individual_violations_block_all_paths(self) -> None:
        # 1. Protected above ONLY (outside == 0)
        layer = copy.deepcopy(self.doc["layer_and_data_audit"])
        repro = copy.deepcopy(self.doc["godot_repro_audit"])
        dense = copy.deepcopy(self.doc["dense_geometry_audit"])
        boundary = copy.deepcopy(self.doc["cycle_boundary_and_near_neutral_audit"])
        fault = copy.deepcopy(self.doc["fault_injection_audit"])
        repro["repro_acceptance_checks"]["protected_above_violations"] = 1
        repro["repro_acceptance_checks"]["outside_influence_violations"] = 0
        self._assert_blocked_case(
            "protected_above_only",
            layer,
            repro,
            dense,
            boundary,
            fault,
            row_index=1,
            expected_evidence_substrings=["above) = 1 px", "độc lập = 0 px"],
        )

        # 2. Outside influence ONLY (above == 0)
        repro2 = copy.deepcopy(self.doc["godot_repro_audit"])
        repro2["repro_acceptance_checks"]["protected_above_violations"] = 0
        repro2["repro_acceptance_checks"]["outside_influence_violations"] = 1
        self._assert_blocked_case(
            "outside_influence_only",
            layer,
            repro2,
            dense,
            boundary,
            fault,
            row_index=1,
            expected_evidence_substrings=["above) = 0 px", "độc lập = 1 px"],
        )

    def test_missing_each_required_subject_fails_gates_run_audit_and_cli(self) -> None:
        for subj in ("front_left_arm", "front_right_arm", "crossed_rear_hem"):
            layer = copy.deepcopy(self.doc["layer_and_data_audit"])
            repro = copy.deepcopy(self.doc["godot_repro_audit"])
            dense = copy.deepcopy(self.doc["dense_geometry_audit"])
            boundary = copy.deepcopy(self.doc["cycle_boundary_and_near_neutral_audit"])
            fault = copy.deepcopy(self.doc["fault_injection_audit"])

            del boundary[subj]
            self._assert_blocked_case(
                f"missing_subject_{subj}",
                layer,
                repro,
                dense,
                boundary,
                fault,
                row_index=0,
                expected_evidence_substrings=[subj],
                forbidden_evidence_substrings=["sai 0 px (Cứng) và 0 px (Mềm)"],
            )

    def test_missing_each_branch_fails_gates_run_audit_and_cli(self) -> None:
        cases = [
            ("missing_branch_rigid", "front_left_arm", "rigid"),
            ("missing_branch_soft", "front_right_arm", "soft"),
        ]
        for cname, subj, br in cases:
            layer = copy.deepcopy(self.doc["layer_and_data_audit"])
            repro = copy.deepcopy(self.doc["godot_repro_audit"])
            dense = copy.deepcopy(self.doc["dense_geometry_audit"])
            boundary = copy.deepcopy(self.doc["cycle_boundary_and_near_neutral_audit"])
            fault = copy.deepcopy(self.doc["fault_injection_audit"])

            del boundary[subj]["dynamic_branch_at_tau_0_vs_rest_diff_px"][br]
            self._assert_blocked_case(
                cname,
                layer,
                repro,
                dense,
                boundary,
                fault,
                row_index=0,
                expected_evidence_substrings=[subj, br],
                forbidden_evidence_substrings=["sai 0 px (Cứng) và 0 px (Mềm)"],
            )

    def test_foreign_subject_key_with_same_length_fails_gates_run_audit_and_cli(self) -> None:
        layer = copy.deepcopy(self.doc["layer_and_data_audit"])
        repro = copy.deepcopy(self.doc["godot_repro_audit"])
        dense = copy.deepcopy(self.doc["dense_geometry_audit"])
        boundary = copy.deepcopy(self.doc["cycle_boundary_and_near_neutral_audit"])
        fault = copy.deepcopy(self.doc["fault_injection_audit"])

        # Replace crossed_rear_hem with an unexpected key so len(boundary) stays 3
        boundary["foreign_unapproved_part"] = boundary.pop("crossed_rear_hem")
        self.assertEqual(len(boundary), 3)
        self._assert_blocked_case(
            "foreign_subject_same_count",
            layer,
            repro,
            dense,
            boundary,
            fault,
            row_index=0,
            expected_evidence_substrings=["crossed_rear_hem", "foreign_unapproved_part"],
            forbidden_evidence_substrings=["sai 0 px (Cứng) và 0 px (Mềm)"],
        )

    def test_empty_wrong_type_and_negative_values_fail_gates_run_audit_and_cli(self) -> None:
        base_layer = self.doc["layer_and_data_audit"]
        base_repro = self.doc["godot_repro_audit"]
        base_dense = self.doc["dense_geometry_audit"]
        base_boundary = self.doc["cycle_boundary_and_near_neutral_audit"]
        base_fault = self.doc["fault_injection_audit"]

        # 1. Empty boundary_audit {}
        self._assert_blocked_case(
            "empty_boundary_dict",
            copy.deepcopy(base_layer),
            copy.deepcopy(base_repro),
            copy.deepcopy(base_dense),
            {},
            copy.deepcopy(base_fault),
            row_index=0,
            expected_evidence_substrings=["front_left_arm", "front_right_arm", "crossed_rear_hem"],
            forbidden_evidence_substrings=["sai 0 px (Cứng) và 0 px (Mềm)"],
        )

        # 2. Wrong root type (None)
        self._assert_blocked_case(
            "boundary_none",
            copy.deepcopy(base_layer),
            copy.deepcopy(base_repro),
            copy.deepcopy(base_dense),
            None,
            copy.deepcopy(base_fault),
            row_index=0,
            expected_evidence_substrings=["không hợp lệ"],
            forbidden_evidence_substrings=["sai 0 px (Cứng) và 0 px (Mềm)"],
        )

        # 3. Wrong branch types (str, None, bool, float) and negative pixel count (-1)
        for label, bad_val in [
            ("str_zero", "0"),
            ("none_val", None),
            ("bool_false", False),
            ("float_zero", 0.0),
            ("negative_int", -1),
        ]:
            b_copy = copy.deepcopy(base_boundary)
            b_copy["front_left_arm"]["dynamic_branch_at_tau_0_vs_rest_diff_px"]["soft"] = bad_val
            self._assert_blocked_case(
                f"bad_dyn0_{label}",
                copy.deepcopy(base_layer),
                copy.deepcopy(base_repro),
                copy.deepcopy(base_dense),
                b_copy,
                copy.deepcopy(base_fault),
                row_index=0,
                expected_evidence_substrings=["front_left_arm", "soft"],
                forbidden_evidence_substrings=["sai 0 px (Cứng) và 0 px (Mềm)"],
            )

        # 4. Negative or wrong-type neutral_rgba_mismatches in repro_acceptance_checks
        for label, bad_val in [("neg_neutral", -2), ("bool_neutral", False), ("none_neutral", None)]:
            r_copy = copy.deepcopy(base_repro)
            r_copy["repro_acceptance_checks"]["neutral_rgba_mismatches"] = bad_val
            self._assert_blocked_case(
                label,
                copy.deepcopy(base_layer),
                r_copy,
                copy.deepcopy(base_dense),
                copy.deepcopy(base_boundary),
                copy.deepcopy(base_fault),
                row_index=0,
                expected_evidence_substrings=["neutral_rgba_mismatches"],
                forbidden_evidence_substrings=["Tư thế gốc sai 0 px"],
            )

    def _copy_rendered_repro(self, dst_out: pathlib.Path, keep_m1_04_summary: bool) -> pathlib.Path:
        src_repro = self.run_dir / "repro_m1_04"
        dst_repro = dst_out / "repro_m1_04"
        dst_repro.mkdir(parents=True, exist_ok=True)
        shutil.copytree(src_repro / "bundle", dst_repro / "bundle")
        shutil.copytree(src_repro / "renders", dst_repro / "renders")
        for fname in ("godot_timings.json", "prep_metadata.json"):
            if (src_repro / fname).exists():
                shutil.copy2(src_repro / fname, dst_repro / fname)
        if keep_m1_04_summary and (src_repro / "m1_04_summary.json").exists():
            shutil.copy2(src_repro / "m1_04_summary.json", dst_repro / "m1_04_summary.json")
        return dst_repro

    def test_real_cli_audit_on_copy_catches_missing_duplicate_and_renamed_preset(self) -> None:
        """Real CLI --audit (no mocks) on post-render copies with mutated bundle/manifest.json."""
        with tempfile.TemporaryDirectory(prefix="m1_05_preset_cli_") as tmp:
            tmp_root = pathlib.Path(tmp)

            # Case A: Missing shoulder_only (exact Codex repro: post-render copy without pre-existing m1_04_summary)
            dir_missing = tmp_root / "missing_preset"
            rep_m = self._copy_rendered_repro(dir_missing, keep_m1_04_summary=False)
            mf_path = rep_m / "bundle" / "manifest.json"
            mf = m1_mesh.read_json(mf_path)
            mf["subjects"]["front_left_arm"]["presets"] = [
                p for p in mf["subjects"]["front_left_arm"]["presets"] if p["id"] != "shoulder_only"
            ]
            m1_mesh.save_json(mf_path, mf)
            rc_m = validate_m1.main(["--out-dir", str(dir_missing), "--audit"])
            self.assertNotEqual(rc_m, 0, "Real CLI --audit must fail when shoulder_only is missing")
            doc_m = m1_mesh.read_json(dir_missing / "m1_05_validation.json")
            self.assertFalse(doc_m["hard_gates_passed"])
            self.assertFalse(doc_m["m2_recommendation"]["ready_for_controlled_m2_pilot"])
            self.assertFalse(doc_m["m2_recommendation"]["ready_for_full_body_production_rig"])
            self.assertIn("KHÔNG ĐẠT", doc_m["m2_recommendation"]["verdict"])
            geom_row_m = doc_m["decision_matrix"][2]
            self.assertEqual(geom_row_m["status"], "CẦN SỬA")
            self.assertTrue(geom_row_m["blocker_for_narrow_m2_pilot"])
            self.assertTrue(geom_row_m["blocker_for_full_body_rig"])
            self.assertIn("shoulder_only", geom_row_m["evidence"])

            # Case B: Duplicate elbow_only replacing shoulder_only (preset count remains 4 / total 10)
            dir_dup = tmp_root / "duplicate_preset"
            rep_d = self._copy_rendered_repro(dir_dup, keep_m1_04_summary=True)
            mf_d_path = rep_d / "bundle" / "manifest.json"
            mf_d = m1_mesh.read_json(mf_d_path)
            elbow_copy = copy.deepcopy(
                next(p for p in mf_d["subjects"]["front_left_arm"]["presets"] if p["id"] == "elbow_only")
            )
            mf_d["subjects"]["front_left_arm"]["presets"] = [
                elbow_copy if p["id"] == "shoulder_only" else p
                for p in mf_d["subjects"]["front_left_arm"]["presets"]
            ]
            m1_mesh.save_json(mf_d_path, mf_d)
            rc_d = validate_m1.main(["--out-dir", str(dir_dup), "--audit"])
            self.assertNotEqual(rc_d, 0, "Real CLI --audit must fail on duplicate preset even with count=10")
            doc_d = m1_mesh.read_json(dir_dup / "m1_05_validation.json")
            self.assertFalse(doc_d["hard_gates_passed"])
            self.assertFalse(doc_d["m2_recommendation"]["ready_for_controlled_m2_pilot"])
            self.assertFalse(doc_d["m2_recommendation"]["ready_for_full_body_production_rig"])
            self.assertIn("shoulder_only", doc_d["decision_matrix"][2]["evidence"])

            # Case C: Renamed preset shoulder_only -> shoulder_custom (preset count remains 4 / total 10)
            dir_ren = tmp_root / "renamed_preset"
            rep_r = self._copy_rendered_repro(dir_ren, keep_m1_04_summary=True)
            mf_r_path = rep_r / "bundle" / "manifest.json"
            mf_r = m1_mesh.read_json(mf_r_path)
            for p in mf_r["subjects"]["front_left_arm"]["presets"]:
                if p["id"] == "shoulder_only":
                    p["id"] = "shoulder_custom"
            m1_mesh.save_json(mf_r_path, mf_r)
            rc_r = validate_m1.main(["--out-dir", str(dir_ren), "--audit"])
            self.assertNotEqual(rc_r, 0, "Real CLI --audit must fail on renamed preset even with count=10")
            doc_r = m1_mesh.read_json(dir_ren / "m1_05_validation.json")
            self.assertFalse(doc_r["hard_gates_passed"])
            self.assertFalse(doc_r["m2_recommendation"]["ready_for_controlled_m2_pilot"])
            self.assertFalse(doc_r["m2_recommendation"]["ready_for_full_body_production_rig"])
            self.assertIn("shoulder_only", doc_r["decision_matrix"][2]["evidence"])
            self.assertIn("shoulder_custom", doc_r["decision_matrix"][2]["evidence"])

    def test_simulated_intermediate_0_poses_1_of_1_png_and_wrong_frame_count_blocked(self) -> None:
        """Simulated intermediate dicts (distinct from real CLI copy tests): 0 poses, 1/1 PNG, !=148 frames."""
        base_layer = self.doc["layer_and_data_audit"]
        base_repro = self.doc["godot_repro_audit"]
        base_dense = self.doc["dense_geometry_audit"]
        base_boundary = self.doc["cycle_boundary_and_near_neutral_audit"]
        base_fault = self.doc["fault_injection_audit"]

        # 1. Simulated 0 poses with dense.passed = True
        d0 = copy.deepcopy(base_dense)
        d0["passed"] = True
        d0["total_poses_evaluated"] = 0
        self._assert_blocked_case(
            "sim_0_poses_passed_true",
            copy.deepcopy(base_layer),
            copy.deepcopy(base_repro),
            d0,
            copy.deepcopy(base_boundary),
            copy.deepcopy(base_fault),
            row_index=2,
            expected_evidence_substrings=["2410"],
        )

        # 2. Simulated 1/1 PNG with repro.passed = True
        r1 = copy.deepcopy(base_repro)
        r1["passed"] = True
        r1["total_pngs_compared"] = 1
        r1["byte_exact_matches"] = 1
        self._assert_blocked_case(
            "sim_1_of_1_png_passed_true",
            copy.deepcopy(base_layer),
            r1,
            copy.deepcopy(base_dense),
            copy.deepcopy(base_boundary),
            copy.deepcopy(base_fault),
            row_index=3,
            expected_evidence_substrings=["444"],
        )

        # 3. Simulated wrong main frame count (138 != 148)
        r138 = copy.deepcopy(base_repro)
        r138["repro_acceptance_checks"]["total_frames_checked"] = 138
        self._assert_blocked_case(
            "sim_138_frames_not_148",
            copy.deepcopy(base_layer),
            r138,
            copy.deepcopy(base_dense),
            copy.deepcopy(base_boundary),
            copy.deepcopy(base_fault),
            row_index=1,
            expected_evidence_substrings=["148", "138"],
        )


if __name__ == "__main__":
    unittest.main()
