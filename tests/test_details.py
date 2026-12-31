import unittest

import numpy as np

from processing.details import cloak, crossed_prompts, distinct_pair, enclosed_trim


class DetailTests(unittest.TestCase):
    def test_forearms_need_contact_without_duplication(self):
        arm = np.zeros((50,80),bool)
        arm[10:20,10:30] = True
        self.assertTrue(distinct_pair(arm,np.roll(arm,20,axis=1)))
        self.assertFalse(distinct_pair(arm,arm))
        self.assertFalse(distinct_pair(arm,np.roll(arm,30,axis=1)))
        self.assertFalse(distinct_pair(arm,arm & False))

    def test_cross_check_pose(self):
        arm = np.zeros((100,120),bool)
        arm[40:55,20:100] = True
        points = [dict(xy=[x,48],visibility=.9) for x in (100,20,50,70)]
        doc = dict(pose=dict(keypoints=[{}]*13+points), detections=[])
        self.assertEqual(len(crossed_prompts(doc,arm)),4)
        points[2]['xy'][0] = 90
        self.assertEqual(crossed_prompts(doc,arm),[])
        points[2]['xy'] = None
        self.assertEqual(crossed_prompts(doc,arm),[])

    def test_trim_excludes_protected_and_open_pixels(self):
        m = np.ones((20,20),bool)
        m[3:5,3:5] = False
        m[0:2,3:5] = False
        m[10:18,10:18] = False
        allowed = np.ones_like(m)
        allowed[4,4] = False
        result = enclosed_trim(m,allowed,10)
        self.assertEqual(int(result.sum()-m.sum()),3)
        self.assertFalse(result[4,4])
        self.assertFalse(result[1,4])
        self.assertFalse(result[12,12])

    def test_whole_body_without_contrast_is_rejected(self):
        body = np.ones((120,80),bool)
        rgb = np.zeros((120,80,3),'uint8')
        rgb[:,:,0] = 180
        m,reason = cloak(rgb,body,body,~body)
        self.assertFalse(m.any())
        self.assertEqual(reason,'no_contrast')
        self.assertEqual(cloak(rgb,body,~body,~body)[1],'absent')
