import unittest
import numpy as np

from processing.fusion import extend, outline, select_joints


class FusionTests(unittest.TestCase):
    def test_alpha_preserves_weapon_and_leg_gap(self):
        fg = np.zeros((60,60),bool)
        fg[:,2:15]=True
        fg[:,45:55]=True
        weapon = np.zeros_like(fg)
        weapon[10:40,27]=True
        matte = np.full(fg.shape,255,'uint8')
        matte[weapon]=0
        out = outline(fg,np.zeros_like(fg),weapon,matte)
        self.assertTrue((out[weapon]==255).all())
        self.assertEqual(out[30,35],0)

    def test_no_growth_over_blocked_or_transparent(self):
        torso = np.zeros((60,60),bool)
        torso[20:30,25:35]=True
        pts = np.array([[20,10],[40,10],[22,45],[38,45]])
        labels = np.full(torso.shape,4)
        allowed = np.zeros_like(torso)
        allowed[22:24,35]=True
        alpha = np.full(torso.shape,255)
        alpha[23,35]=0
        owners = dict(torso=torso,leg=np.zeros_like(torso))
        result = extend(owners,allowed,labels,alpha,pts)
        self.assertEqual(result['torso'].sum(),torso.sum()+1)
        self.assertTrue(result['torso'][22,35])
        owners['plate']=np.zeros_like(torso)
        self.assertTrue(np.array_equal(extend(owners,allowed,labels,alpha,pts)['torso'],torso))

    def test_conditional_consensus(self):
        k = 'left_wrist'
        old = dict(xy=[10,10],method='arms_04')
        doc = dict(visibility=dict(joints={k:old}),baseline=dict(image=dict(height=1000)))
        vit = dict(points={k:dict(candidate=[11,10],score=.9)})
        dw = dict(id=k,xy=[13,10],in_frame=True,score=.8)
        def choose():
            return select_joints(doc,vit,dict(candidates=[dw]))[k]['selected']
        self.assertAlmostEqual(choose()[0],10.6)
        dw['xy']=[80,10]
        self.assertEqual(choose(),old['xy'])
        old['xy']=None
        dw['xy']=[11,10]
        self.assertIsNone(choose())
