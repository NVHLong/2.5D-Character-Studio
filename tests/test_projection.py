from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np
from PIL import Image

from processing.visibility import short_hand


class ProjectionTests(unittest.TestCase):
    def test_projection_follows_adjacent_forearm(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            doc = dict(image=dict(width=220,height=500),regions=[dict(id='h',mask='hand.png')])
            estimate = dict(hand='h',points=[[150,130]],mask='arm.png')
            hand = np.zeros((500,220),'uint8')
            hand[175:196,95:106] = 255
            Image.fromarray(hand).save(folder/'hand.png')
            arm = np.zeros_like(hand)
            arm[100:175,95:106] = 255
            Image.fromarray(arm).save(folder/'arm.png')
            np.testing.assert_allclose(short_hand(doc,folder,estimate,folder),[100,165])
            estimate['points'] = [[100,240]]
            self.assertIsNone(short_hand(doc,folder,estimate,folder))
            hand[196:222,95:106] = 255
            Image.fromarray(hand).save(folder/'hand.png')
            self.assertIsNone(short_hand(doc,folder,estimate,folder))
