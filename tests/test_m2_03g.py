import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from processing import surface_g as g


class TestSurfaceG(unittest.TestCase):
    def test_reversible_and_protected(self):
        base = np.zeros((4, 5, 4), dtype=np.uint8)
        correction = np.full_like(base, 180)
        selected = np.zeros((4, 5), bool)
        selected[0, 0] = True
        self.assertTrue(np.array_equal(g.toggle(base, correction, selected, ~selected, False), base))
        result = g.toggle(base, correction, selected, ~selected, True)
        self.assertTrue(np.array_equal(result[selected], correction[selected]))
        self.assertTrue(np.array_equal(result[~selected], base[~selected]))
        with self.assertRaisesRegex(ValueError, "protected"):
            g.toggle(base, correction, selected, selected, True)
        with self.assertRaisesRegex(ValueError, "mask size"):
            g.toggle(base, correction, selected[1:], ~selected, True)

    def test_reject_changed_lock(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "audit.log"
            p.write_text("changed")
            with patch.object(g, "AUDIT", p), self.assertRaisesRegex(ValueError, "audit mismatch"):
                g.verify()

    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "notes"
            p.write_bytes(b"user")
            with self.assertRaises(FileExistsError):
                g.run(Path(tmp))
            self.assertEqual(p.read_bytes(), b"user")

    def test_duplicate_step(self):
        data, poses = g.verify()
        trace = g.f.run_godot_f48_probe(data["rig_spec"], data["meshes_doc"], poses)["trace"]
        trace["frames"][7] = trace["frames"][6]
        with self.assertRaisesRegex(ValueError, "duplicate step"):
            g.f.validate_f48_godot_trace(trace, data["meshes_doc"], poses)

    def test_no_answer_leak(self):
        rgb = np.full((25, 25, 3), 50, dtype=np.uint8)
        donors = np.ones((25, 25), bool)
        donors[8:16, 8:16] = False
        before = g.fill(rgb, donors)
        rgb[~donors] = 200
        self.assertTrue(np.array_equal(g.fill(rgb, donors), before))

    def test_seam_does_not_cross_background(self):
        native = np.zeros((16, 16), bool)
        native[3:13, 3:7] = True
        other = np.zeros_like(native)
        other[3:13, 8:13] = True
        self.assertEqual(len(g.pair_samples(native, other)), 0)
        other[3:13, 7] = True
        self.assertEqual(len(g.pair_samples(native, other)), 10)
