import importlib.util
import unittest

import numpy as np


@unittest.skipUnless(importlib.util.find_spec('onnxruntime'),'Optional CPU runtime')
class CpuExtraTests(unittest.TestCase):
    def test_crop_and_joint_order(self):
        from processing.cpu_extra import pose_transform, BODY
        transform = pose_transform([10,20,110,420])
        np.testing.assert_allclose(transform @ [60,220,1],[144,192],atol=.001)
        self.assertEqual(BODY[9:11],['left_wrist','right_wrist'])
        with self.assertRaises(ValueError):
            pose_transform([0,0,0,10])

    def test_matting_preserves_canvas(self):
        from processing.cpu_extra import matting
        class Mock:
            def run(self,_,inputs):
                a = inputs['input']
                assert a.shape[2]%32==0 and a.shape[3]%32==0
                return [(a[:,:1]+1)/2]
        rgb = np.zeros((89,47,3),'uint8')
        rgb[:,24:]=255
        alpha = matting(Mock(),rgb)
        self.assertEqual(alpha.shape,(89,47))
        self.assertEqual((alpha[0,0],alpha[-1,-1]),(0,255))

    def test_invalid_simcc(self):
        from processing.cpu_extra import dwpose
        class Mock:
            def run(self,_,inputs):
                return [np.zeros((1,17,2))]*2
        with self.assertRaises(ValueError):
            dwpose(Mock(),np.zeros((30,15,3),'uint8'),[0,0,15,30])
