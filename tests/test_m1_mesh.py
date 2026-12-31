"""Automated verification tests for M1-04 deformable mesh pilot."""

from __future__ import annotations

import pathlib
import unittest

import numpy as np

from scripts import m1_mesh

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent


def _latest_m1_04_run() -> pathlib.Path:
    root = REPO_ROOT / "runs" / "m1-04"
    candidates = sorted(
        p for p in root.iterdir() if p.is_dir() and (p / "m1_04_summary.json").exists()
    )
    if not candidates:
        raise FileNotFoundError("No completed runs/m1-04 run found")
    return candidates[-1]


class M1MeshTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.run_dir = _latest_m1_04_run()
        cls.manifest = m1_mesh.read_json(cls.run_dir / "bundle" / "manifest.json")
        cls.summary = m1_mesh.read_json(cls.run_dir / "m1_04_summary.json")

    def test_mesh_topology_and_kinematics_valid_across_all_presets(self) -> None:
        for subj_id, subj in self.manifest["subjects"].items():
            verts = np.array(subj["mesh"]["vertices"], dtype=np.float64)
            tris = np.array(subj["mesh"]["triangles"], dtype=np.int32)
            self.assertGreater(len(verts), 50)
            self.assertGreater(len(tris), 80)

            if subj["kind"] == "arm_chain":
                weights = np.array(subj["mesh"]["weights"], dtype=np.float64)
                np.testing.assert_allclose(weights.sum(axis=1), 1.0, atol=1e-4)
                p0 = np.array(subj["pivots"]["shoulder"], dtype=np.float64)
                p1 = np.array(subj["pivots"]["elbow"], dtype=np.float64)
                p2 = np.array(subj["pivots"]["wrist"], dtype=np.float64)
                p3 = np.array(subj["pivots"]["tip"], dtype=np.float64)
                rest_lens = np.array(
                    [np.linalg.norm(p1 - p0), np.linalg.norm(p2 - p1), np.linalg.norm(p3 - p2)]
                )
                bary = [m1_mesh.locate_point_barycentric(p, verts, tris) for p in (p0, p1, p2, p3)]
                for preset in subj["presets"]:
                    for tau in np.linspace(0.0, 1.0, 25):
                        ang = m1_mesh.eval_arm_angles(preset, float(tau))
                        def_v = m1_mesh.deform_arm_vertices(verts, weights, p0, p1, p2, ang)
                        geom = m1_mesh.evaluate_mesh_geometry(verts, def_v, tris)
                        self.assertEqual(geom["flipped_triangles"], 0, f"{subj_id}/{preset['id']}/tau={tau}")
                        self.assertEqual(geom["degenerate_triangles"], 0, f"{subj_id}/{preset['id']}/tau={tau}")
                        fk = m1_mesh.fk_joint_positions(p0, p1, p2, p3, ang)
                        surf = [m1_mesh.eval_barycentric_point(ti, ba, def_v, tris) for ti, ba in bary]
                        for ji in range(3):
                            self.assertLess(float(np.linalg.norm(surf[ji] - fk[ji])), 0.5)
                        cur_lens = np.array(
                            [
                                np.linalg.norm(surf[1] - surf[0]),
                                np.linalg.norm(surf[2] - surf[1]),
                                np.linalg.norm(surf[3] - surf[2]),
                            ]
                        )
                        err_pct = 100.0 * np.abs(cur_lens - rest_lens) / rest_lens
                        self.assertLess(float(err_pct.max()), 0.5)
            else:
                u_cloth = np.array(subj["mesh"]["u_cloth"], dtype=np.float64)
                p_anc = np.array(subj["pivots"]["anchor"], dtype=np.float64)
                p_tip = np.array(subj["pivots"]["tip"], dtype=np.float64)
                self.assertAlmostEqual(float(u_cloth.min()), 0.0, places=5)
                self.assertGreater(float(u_cloth.max()), 0.95)
                # Top vertices at or above anchor line must be pinned (u == 0)
                pinned = verts[:, 1] <= 467.0
                self.assertTrue(np.all(u_cloth[pinned] == 0.0))
                b_anc = m1_mesh.locate_point_barycentric(p_anc, verts, tris)
                for preset in subj["presets"]:
                    for tau in np.linspace(0.0, 1.0, 25):
                        def_v = m1_mesh.deform_cloth_vertices(verts, u_cloth, p_anc, preset, float(tau))
                        geom = m1_mesh.evaluate_mesh_geometry(verts, def_v, tris)
                        self.assertEqual(geom["flipped_triangles"], 0)
                        self.assertEqual(geom["degenerate_triangles"], 0)
                        s_anc = m1_mesh.eval_barycentric_point(b_anc[0], b_anc[1], def_v, tris)
                        self.assertLess(float(np.linalg.norm(s_anc - p_anc)), 0.1)

    def test_fault_injection_geometry_catches_flipped_and_degenerate_triangles(self) -> None:
        subj = self.manifest["subjects"]["front_left_arm"]
        verts = np.array(subj["mesh"]["vertices"], dtype=np.float64)
        tris = np.array(subj["mesh"]["triangles"], dtype=np.int32)

        # Clean rest mesh has 0 flipped / 0 degenerate
        clean = m1_mesh.evaluate_mesh_geometry(verts, verts, tris)
        self.assertEqual(clean["flipped_triangles"], 0)
        self.assertEqual(clean["degenerate_triangles"], 0)

        # Intentional flip: swap two vertices in triangle 0
        bad_tris = tris.copy()
        bad_tris[0, 1], bad_tris[0, 2] = bad_tris[0, 2], bad_tris[0, 1]
        flipped = m1_mesh.evaluate_mesh_geometry(verts, verts, bad_tris)
        self.assertGreaterEqual(flipped["flipped_triangles"], 1)

        # Intentional degenerate: collapse triangle 0 vertex 1 onto vertex 0
        bad_verts = verts.copy()
        bad_verts[tris[0, 1]] = bad_verts[tris[0, 0]]
        degen = m1_mesh.evaluate_mesh_geometry(verts, bad_verts, tris)
        self.assertGreaterEqual(degen["degenerate_triangles"], 1)

    def test_independent_sentinel_passes_clean_and_catches_single_pixel_faults(self) -> None:
        b_dir = self.run_dir / "bundle"
        r_main = self.run_dir / "renders" / "main"
        r_w = self.run_dir / "renders" / "white"
        r_b = self.run_dir / "renders" / "black"

        for subj_id, pid, fidx in [
            ("front_left_arm", "full_chain", 3),
            ("crossed_rear_hem", "damped_sway", 3),
        ]:
            rest = m1_mesh.load_rgba(b_dir / subj_id / "reassembled.png")
            above_op = m1_mesh.load_rgba(b_dir / subj_id / "above.png")[..., 3] == 255
            w0 = m1_mesh.load_rgba(r_w / subj_id / pid / "soft_00.png")
            b0 = m1_mesh.load_rgba(r_b / subj_id / pid / "soft_00.png")
            w_p = m1_mesh.load_rgba(r_w / subj_id / pid / f"soft_{fidx:02d}.png")
            b_p = m1_mesh.load_rgba(r_b / subj_id / pid / f"soft_{fidx:02d}.png")
            f0 = m1_mesh.load_rgba(r_main / subj_id / pid / "soft_00.png")
            f_p = m1_mesh.load_rgba(r_main / subj_id / pid / f"soft_{fidx:02d}.png")

            # Clean neutral & dynamic frames pass
            res0 = m1_mesh.verify_rendered_frame(f0, rest, above_op, w0, b0, w0, b0, is_neutral=True)
            self.assertTrue(res0["passed"], res0)
            res_p = m1_mesh.verify_rendered_frame(f_p, rest, above_op, w0, b0, w_p, b_p, is_neutral=False)
            self.assertTrue(res_p["passed"], res_p)

            # Fault 1: 1-px neutral mismatch
            corrupt_neutral = f0.copy()
            corrupt_neutral[0, 0, 0] ^= 1
            bad0 = m1_mesh.verify_rendered_frame(corrupt_neutral, rest, above_op, w0, b0, w0, b0, is_neutral=True)
            self.assertFalse(bad0["passed"])
            self.assertTrue(any("neutral_mismatch" in v for v in bad0["violations"]))

            # Fault 2: 1-px protected above corruption (hair on front, weapon/bag on crossed)
            ay, ax = np.where(above_op)
            corrupt_above = f_p.copy()
            corrupt_above[ay[0], ax[0], 0] ^= 17
            bad_ab = m1_mesh.verify_rendered_frame(corrupt_above, rest, above_op, w0, b0, w_p, b_p, is_neutral=False)
            self.assertFalse(bad_ab["passed"])
            self.assertTrue(any("protected_above_changed" in v for v in bad_ab["violations"]))

            # Fault 3: 1-px outside independent influence region corruption (not in above, not in allowed)
            allowed = (np.any(w0 != b0, axis=2) | np.any(w_p != b_p, axis=2)) & (~above_op)
            outside = (~allowed) & (~above_op)
            oy, ox = np.where(outside)
            corrupt_out = f_p.copy()
            corrupt_out[oy[0], ox[0], 1] ^= 23
            bad_out = m1_mesh.verify_rendered_frame(corrupt_out, rest, above_op, w0, b0, w_p, b_p, is_neutral=False)
            self.assertFalse(bad_out["passed"])
            self.assertTrue(any("outside_influence_changed" in v for v in bad_out["violations"]))

    def test_independent_sentinel_masks_adapt_per_pose(self) -> None:
        r_w = self.run_dir / "renders" / "white"
        r_b = self.run_dir / "renders" / "black"
        for subj_id, pid, i_a, i_b in [
            ("front_left_arm", "full_chain", 3, 9),
            ("front_right_arm", "full_chain", 3, 9),
            ("crossed_rear_hem", "damped_sway", 3, 8),
        ]:
            m_a = np.any(
                m1_mesh.load_rgba(r_w / subj_id / pid / f"soft_{i_a:02d}.png")
                != m1_mesh.load_rgba(r_b / subj_id / pid / f"soft_{i_a:02d}.png"),
                axis=2,
            )
            m_b = np.any(
                m1_mesh.load_rgba(r_w / subj_id / pid / f"soft_{i_b:02d}.png")
                != m1_mesh.load_rgba(r_b / subj_id / pid / f"soft_{i_b:02d}.png"),
                axis=2,
            )
            xor_px = int(np.logical_xor(m_a, m_b).sum())
            self.assertGreater(xor_px, 500, f"Sentinel mask did not adapt between poses for {subj_id}")

    def test_summary_acceptance_and_artifacts_complete(self) -> None:
        self.assertTrue(self.summary["passed"])
        chk = self.summary["acceptance_checks"]
        self.assertEqual(chk["total_frames_checked"], 148)
        self.assertEqual(chk["total_violations"], 0)
        self.assertEqual(chk["neutral_rgba_mismatches"], 0)
        self.assertEqual(chk["flipped_triangles"], 0)
        self.assertEqual(chk["degenerate_triangles"], 0)
        self.assertEqual(chk["protected_above_violations"], 0)
        self.assertEqual(chk["outside_influence_violations"], 0)
        self.assertTrue(chk["source_integrity_ok"])
        self.assertTrue(len(self.summary["soft_worse_than_rigid"]) > 0)
        for theme in ("light", "dark"):
            p = REPO_ROOT / self.summary["comparison_sheets"][theme]
            self.assertTrue(p.exists(), f"Missing comparison sheet {p}")
        # Verify read-only source files remained unmodified since preparation
        prep = m1_mesh.read_json(self.run_dir / "prep_metadata.json")
        current_hashes = m1_mesh.collect_source_hashes(m1_mesh.DEFAULT_PILOT_DIR, m1_mesh.DEFAULT_BRANCH_DIR)
        self.assertEqual(prep["hashes_before"], current_hashes)


if __name__ == "__main__":
    unittest.main()
