import sys
from pathlib import Path
from unittest.mock import patch
import unittest
import numpy as np
from scripts.m1 import reconstruct, z_order, pivot


class PilotTests(unittest.TestCase):
    def setUp(self):
        context = patch.object(sys, 'path', [str(Path('models/vitpose-deps').resolve()), *sys.path])
        context.start()
        self.addCleanup(context.stop)

    def test_rear_extension_stays_under_opaque_occluder(self):
        layers={k:np.zeros((50,60,4),'uint8') for k in ('rear_hem','bag','hem','left_thigh','right_thigh')}
        layers['rear_hem'][:, :20]=[140,40,80,255]
        layers['bag'][:,20:]=[60,40,22,255]
        layers['bag'][5:10,20:]=[60,40,22,254]
        original={k:a.copy() for k,a in layers.items()}
        ext=reconstruct(layers,'crossed')['rear_hem']
        self.assertTrue((ext[:,20,3]==255).any())
        self.assertFalse(ext[:,:20].any())
        self.assertFalse(ext[:,40:].any())
        self.assertFalse(ext[5:10].any())
        self.assertTrue(np.all(ext[ext[:,:,3]>0]==[140,40,80,255]))
        for k,a in layers.items():
            np.testing.assert_array_equal(a,original[k])

    def test_tail_pivot_and_order(self):
        mask=np.zeros((100,80),bool)
        mask[20:90,10:41]=True
        self.assertEqual(pivot('rear_hem',{},mask),[25,23])
        for other in ('weapon','bag','hem','left_thigh','right_shin'):
            self.assertLess(z_order('rear_hem'),z_order(other))
