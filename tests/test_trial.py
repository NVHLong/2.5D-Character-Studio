import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from processing.trial import auto_order,export,bilateral,fragment_graph,separate_tail
from scripts.check_hidden_stability import check_joint


class TrialTests(unittest.TestCase):
    def test_fragment_graph_uses_real_edges(self):
        y,x=np.indices((80,50))
        owners=dict(hem=(x<25)&(y<40),rear_hem=(x<25)&(y>=40),leg=x>=25)
        depth=owners['hem']*.9+owners['leg']*.5+owners['rear_hem']*.1
        rows=auto_order(owners,depth,[[0,0]]*25+[[0,100]]*2)
        graph=fragment_graph(owners,rows,depth)
        self.assertTrue(graph['global_acyclic'])
        self.assertIn(['leg','rear_hem'],graph['comparable'])
        self.assertIn(['hem','leg'],graph['comparable'])

    def test_flat_depth_cannot_split_tail(self):
        y,x=np.indices((100,40))
        owners=dict(hem=x<20,leg=x>=20)
        pose=[[0,0]]*25+[[0,60]]*2
        rows=auto_order(owners,np.zeros_like(y),pose)
        self.assertFalse(separate_tail(owners,rows,pose,np.zeros((100,40,3),'uint8')))
        self.assertNotIn('rear_hem',owners)

    def test_stability_is_not_verification(self):
        row=dict(samples=[dict(model=k,xy=[0,0]) for k in ('dw','vit')],
                 limb_ratio=1,p90=2,distance_to_region=0)
        check=check_joint(row,800)
        self.assertTrue(check['stable'])
        self.assertFalse(check['verified'])
        row['samples'][0]['xy']=[60,0]
        self.assertFalse(check_joint(row,800)['stable'])

    def test_reassembly_preserves_partial_alpha_and_unassigned_pixels(self):
        rgb=np.full((6,8,3),117,'uint8')
        alpha=np.arange(48,dtype='uint8').reshape(6,8)
        _,x=np.indices(alpha.shape)
        with tempfile.TemporaryDirectory() as t:
            out=Path(t)
            result=export(out/'layers',rgb,alpha,{'a':x<3,'b':x>4})
            self.assertEqual(result['missing'],12)
            with Image.open(out/'reassembled.png') as im:
                np.testing.assert_array_equal(np.array(im)[:,:,3],alpha)
            with self.assertRaises(ValueError):
                export(out/'overlap',rgb,alpha,{'a':x<5,'b':x>3})

    def test_no_label_leakage_at_reversed_hem(self):
        _,x=np.indices((60,20))
        pose=[[0,0]]*25+[[0,60],[0,60]]
        a=x<10
        b=~a
        depth=np.zeros(a.shape)
        rows=auto_order(dict(hem=a,leg=b),depth,pose)
        swapped=auto_order(dict(hem=a[::-1]&False,rear_hem=a,leg=b),depth,pose)
        self.assertEqual([r['predicted'] for r in rows],['hem','leg'])
        self.assertEqual([r['predicted'] for r in rows],[r['predicted'] for r in swapped])

    def test_abstain_when_depth_equal(self):
        _,x=np.indices((20,20))
        row=auto_order(dict(a=x<10,b=x>=10),np.zeros(x.shape),[[0,0]]*33)[0]
        self.assertIsNone(row['predicted'])

    def test_bilateral_partition(self):
        _,x=np.indices((10,20))
        mask=(x<5)|(x>14)
        points=[[0,0]]*33
        for k in range(23,29,2):
            points[k]=[18,(k-23)*2]
            points[k+1]=[2,(k-23)*2]
        result=bilateral(dict(leg=mask),points,{})
        self.assertEqual(len(result),4)
        np.testing.assert_array_equal(sum(result.values()),mask)
