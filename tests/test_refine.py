import json
import unittest
from pathlib import Path

import numpy as np

from processing.refine import match, supported_wrist, upper_prompts
from scripts.evaluate_arms import boundary_f


class RefinementTests(unittest.TestCase):
    def test_ambiguous_side(self):
        doc = dict(image=dict(height=500),
                   pose=dict(keypoints=[dict(xy=[150,150], visibility=1.)]*33),
                   regions=[dict(label='hand', area=400, box=[x,180,x+20,200])
                            for x in (50,230)])
        self.assertEqual(match(doc), [])
        doc['pose']['keypoints'][15] = dict(xy=[230,185], visibility=1.)
        self.assertEqual(match(doc)[0][0]['box'][0],230)
        doc['pose']['keypoints'][15]['visibility'] = .1
        self.assertEqual(match(doc), [])

    def test_hand_edge(self):
        hand = np.zeros((120,100), bool)
        hand[60:80,30:50] = True
        arm = np.zeros_like(hand)
        arm[20:60,30:50] = True
        x,y = supported_wrist(hand,arm)
        self.assertAlmostEqual(x,39.5)
        self.assertLess(y,62)
        self.assertIsNone(supported_wrist(hand,hand))
        self.assertIsNone(supported_wrist(hand,np.roll(arm,50,axis=1)))

    def test_boundary_tolerance(self):
        m = np.zeros((30,30),bool)
        m[5:15,5:15] = True
        self.assertEqual(boundary_f(m,np.roll(m,3,axis=0)),1.)
        self.assertLess(boundary_f(m,np.roll(m,4,axis=0)),1.)
        self.assertEqual(boundary_f(m,m & False),0.)

    def test_crossed_abstention(self):
        path = Path('runs/review/crossed/analysis.json')
        if not path.exists():
            self.skipTest('Local development fixtures unavailable')
        doc = json.loads(path.read_text())
        self.assertEqual(match(doc), [])
        self.assertEqual(len(upper_prompts(doc)), 2)
        doc['pose']['keypoints'][11]['xy'] = None
        self.assertEqual(upper_prompts(doc), [])
