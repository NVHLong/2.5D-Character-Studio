import json
import os
import unittest
from pathlib import Path

import numpy as np
import jsonschema
from PIL import Image
from processing.analyze import bbox, digest, relations
from processing.unify import validate

class AnalysisTests(unittest.TestCase):
    def test_box(self):
        m=np.zeros((10,20),bool)
        self.assertIsNone(bbox(m))
        m[9,19]=True
        self.assertEqual(bbox(m),[19,9,20,10])

    def test_order(self):
        a=np.zeros((30,30),bool)
        a[:,:19]=True
        b=np.fliplr(a)
        regions=[dict(id=k,label=k,area=int(a.sum())) for k in 'ab']
        d=np.zeros(a.shape,np.uint16)
        self.assertIsNone(relations(regions,[a,b],d)[0]['front'])
        d[:,:11]=50000
        self.assertEqual(relations(regions,[a,b],d)[0]['front'],'a')
        self.assertEqual(relations(regions,[a,~a],d),[])

    def test_bundles(self):
        schema=json.loads(Path('docs/architecture/analysis.schema.json').read_text())
        root=Path(os.environ.get('ANALYSIS_DIR','runs/review'))
        bundles=list(root.glob('*/analysis.json'))
        self.assertTrue(bundles,'Generate bundles first')
        for path in bundles:
            with self.subTest(bundle=path):
                doc=json.loads(path.read_text(encoding='utf8'))
                if doc.get('version')=='0.5.1':
                    validate(path.parent,doc)
                    doc=doc['baseline']
                jsonschema.validate(doc,schema)
                im=doc['image']
                self.assertEqual(digest(path.parent/im['source']),im['sha256'])
                size=(im['width'],im['height'])
                for p in path.parent.glob('*.png'):
                    with Image.open(p) as image:
                        self.assertEqual(image.size,size)
                for point in doc['pose']['keypoints']:
                    if point['xy']:
                        np.testing.assert_allclose(np.multiply(point['uv'],size),point['xy'])
                masks={}
                for r in [doc['character'],*doc['regions']]:
                    mask=np.array(Image.open(path.parent/r['mask']))
                    self.assertTrue(np.isin(mask,[0,255]).all())
                    self.assertEqual(r['box'],bbox(mask>0))
                    if 'id' in r:
                        self.assertNotIn(r['id'],masks)
                        masks[r['id']]=mask>0
                        self.assertEqual(r['area'],int((mask>0).sum()))
                        self.assertEqual(doc['detections'][r['detection']]['label'],r['label'])
                for e in doc['occlusions']:
                    a,b=e['pair']
                    self.assertIn(e['front'],[a,b,None])
                    self.assertEqual(int((masks[a]&masks[b]).sum()),e['overlap_px'])
