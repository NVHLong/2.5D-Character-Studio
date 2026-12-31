from pathlib import Path
import unittest
import numpy as np

from processing.geometry import split_hem, propagate
from processing.joint_fit import legs,wrist


@unittest.skipUnless(Path('models/geometry-deps').is_dir(),'Optional geometry wheels')
class GeometryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import sys
        sys.path[:0]=[str(Path('models',d).resolve()) for d in ('geometry-deps','vitpose-deps')]

    def test_separate_contacts_and_preserve_union(self):
        m = np.ones((60,16),bool)
        lab = np.zeros((*m.shape,3),np.float32)
        lab[30:]=80
        a,b = split_hem(m,lab,[[8,10]],[[8,50]])
        self.assertTrue(a[10,8] and b[50,8])
        self.assertFalse((a&b).any())
        np.testing.assert_array_equal(a|b,m)
        with self.assertRaises(ValueError):
            split_hem(m,lab,[[8,10]],[[8,11]])

    def test_growth_requires_connection(self):
        m = np.zeros((24,24),bool)
        m[2:20,2:7]=True
        free = np.zeros_like(m)
        free[:,7]=True
        free[:,10]=True
        result = propagate({'leg':m},free,np.full(m.shape,6),np.zeros((*m.shape,3)))
        self.assertFalse(result['leg'][:,10].any())
        self.assertTrue(result['leg'][10,7])
        self.assertFalse((result['leg']&~(free|m)).any())

    def test_disagreement_preserves_observation(self):
        anchor = dict(xy=[50,45],method='partial_hand')
        self.assertEqual(wrist(anchor,[10,50],[80,50],[10,10]),anchor['xy'])

    def test_symmetric_legs(self):
        p = np.array([[[15,50],[15,90]],[[45,50],[45,90]]])
        inputs = np.repeat(p[:,:,None,:],3,axis=2)
        result = legs([[15,10],[45,10]],inputs,(100,60))
        np.testing.assert_allclose(result,p)
