import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

from processing.unify import build, conflicts, local, order_conflicts, validate, verify_chain


class UnifiedTests(unittest.TestCase):
    def test_order_locality(self):
        def edge(a,b,x):
            return dict(front=a,pair=[a,b],contact_box=[x,1,x+10,10])
        path = [edge('a','b',0),edge('b','c',1)]
        self.assertEqual(list(order_conflicts(path+[edge('c','a',2)])),[['a','b','c']])
        self.assertEqual(list(order_conflicts(path+[edge('c','a',10)])),[])
        self.assertEqual(list(order_conflicts(path+[edge('b','a',1)])),[['a','b']])
        with self.assertRaises(ValueError):
            list(order_conflicts([dict(edge('a','b',0),front='z')]))

    def test_conflict_types(self):
        data = dict(baseline=dict(regions=[],occlusions=[]),
                    visibility=dict(joints={},relations=[]))
        m = np.zeros((8,8),bool)
        masks = {k:m.copy() for k in ('weapon','silhouette','foreground_with_weapon',
                                      'hair','apparel_contact','unknown','cloak')}
        masks['weapon'][0,0] = True
        masks['hair'][2,3] = masks['apparel_contact'][2,3] = True
        self.assertEqual({p['code'] for p in conflicts(data,masks)},{'weapon_loss','ownership'})
        masks['foreground_with_weapon'][0,0] = True
        self.assertEqual(conflicts(data,masks)[-1]['level'],'resolved')

    def test_reject_paths(self):
        for name in ('../file.png','..\\file.png','d:abc.png','/abc.png'):
            with self.assertRaises(ValueError):
                local(Path('runs'),name)

    def test_build_and_verify(self):
        for name in ['front','armor','cape','crossed','spear']:
            paths = {k:Path('runs')/p/name for k,p in dict(baseline='review',arms='arms-04',
                     details='details-3',visibility='vis-6').items()}
            if not all(p.exists() for p in paths.values()):
                self.skipTest('Generate local benchmark stages first')
            with self.subTest(name=name), tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp)/name
                build(paths,out)
                doc = json.loads((out/'analysis.json').read_text(encoding='utf8'))
                validate(out,doc)
                self.assertEqual(doc['visibility'],json.loads((paths['visibility']/'visibility.json').read_text()))
                self.assertEqual(doc['baseline'],json.loads((paths['baseline']/'analysis.json').read_text()))
                with self.assertRaises(FileExistsError):
                    build(paths,out)
                old = doc['inputs']['arms']
                doc['inputs']['arms'] = '0'*64
                with self.assertRaises(ValueError):
                    verify_chain(doc)
                doc['inputs']['arms'] = old
                (out/'hair.png').write_bytes(b'incomplete')
                with self.assertRaises(ValueError):
                    validate(out,doc)
