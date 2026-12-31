import unittest
import numpy as np

from processing.visibility import joints, relations, separate
from scripts.evaluate_visibility import hair_metrics


class VisibilityTests(unittest.TestCase):
    def test_no_contact_no_order(self):
        masks = {k:np.zeros((120,140),bool) for k in
                 ('hair','hand','face','arm','cloak','weapon','left_forearm','right_forearm')}
        masks['left_forearm'][35:55,30:60] = True
        masks['right_forearm'][35:55,70:100] = True
        doc = {'pose':{'keypoints':[{}]*13+[{'xy':[30,45]},{'xy':[100,45]}]}}
        self.assertEqual(relations(masks,doc),[])
        masks['right_forearm'][35:55,60:70] = True
        edge, = relations(masks,doc)
        self.assertIsNone(edge['front'])
        self.assertEqual(edge['status'],'unknown')

    def test_hair_and_cloth_disjoint(self):
        rgb = np.zeros((90,90,3),np.uint8)
        rgb[:,:45,2] = 255
        rgb[:,45:,0] = 255
        h,c = np.zeros((2,90,90),bool)
        h[:,:46] = True
        c[:,43:] = True
        hair,cloth,unknown = separate(rgb,h,c,np.ones_like(h),np.zeros_like(c))
        self.assertFalse((hair&cloth).any())
        self.assertFalse((unknown&(hair|cloth)).any())
        self.assertTrue(hair[:,20].all())
        self.assertTrue(cloth[:,65].all())
        ref = np.indices(h.shape)[1]<45
        self.assertEqual(hair_metrics([h,c],[ref,~ref])['conflict'],270)
        self.assertEqual(hair_metrics([hair,cloth],[ref,~ref])['conflict'],0)

    def test_occluded_joints_do_not_become_observations(self):
        pts = [dict(id=s+'_'+k,xy=[12,12],visibility=.1)
               for s in ('left','right') for k in ('elbow','wrist','ankle','knee')]
        m = np.zeros((30,30),bool)
        m[10:20,12:25] = True
        result = joints({'pose':{'keypoints':pts}},None,{'estimates':[]},{'left_forearm':m})
        self.assertEqual(result['left_wrist']['method'],'visible_limit')
        self.assertIn('limit',result['left_wrist'])
        self.assertTrue(all(p['xy'] is None for p in result.values()))
        self.assertEqual(result['right_ankle']['raw'],[12,12])
