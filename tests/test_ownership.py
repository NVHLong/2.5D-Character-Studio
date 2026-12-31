import unittest

import numpy as np

from processing.ownership import audit_graph, contacts, resolve, local_support
from processing.unify import verify_partition


def edge(a,b,box=(0,0,10,10)):
    return dict(pair=[a,b],front=a,contact_box=box)


class OwnershipTests(unittest.TestCase):
    def setUp(self):
        self.full = np.ones((10,10),bool)
        self.empty = ~self.full

    def test_transitive_partial_order(self):
        chain = [edge('a','b'),edge('b','c')]
        graph = audit_graph('abcd',chain)
        self.assertIn(['a','c'],graph['comparable'])
        self.assertFalse(graph['unique_order'])
        self.assertTrue(audit_graph('abc',chain)['unique_order'])
        with self.assertRaises(ValueError):
            audit_graph('ab',chain)

    def test_local_and_disjoint_cycles(self):
        edges = [edge('a','b',(0,0,4,4)),edge('b','a',(5,5,9,9))]
        graph = audit_graph('ab',edges)
        self.assertFalse(graph['global_acyclic'])
        self.assertFalse(graph['local_cycles'])
        edges.append(edge('b','a'))
        self.assertTrue(audit_graph('ab',edges)['local_cycles'])
        owners,blocked = resolve(dict(a=self.full,b=self.full),edges,self.empty)
        self.assertTrue(blocked[0,0])
        self.assertFalse(sum(owners.values())[0,0])

    def test_reject_distant_masks(self):
        left = self.full.copy()
        left[:,2:] = False
        edges = [edge('a','b')]
        self.assertEqual(contacts(dict(a=left,b=np.fliplr(left)),edges),([],edges))

    def test_boot_priority_unknown_and_triple(self):
        unknown = np.eye(10,dtype=bool)
        masks = dict(leg=self.full,boot=self.full)
        for m in (masks,dict(reversed(list(masks.items())))):
            owners,_ = resolve(m,[],unknown)
            np.testing.assert_array_equal(owners['boot'],~unknown)
            self.assertFalse(owners['leg'].any())
        owners,_ = resolve(dict(**masks,cloak=self.full),[],self.empty)
        self.assertFalse(sum(owners.values()).any())

    def test_color_support_respects_withheld_pixels(self):
        a = self.full.copy()
        a[:,6:] = False
        rgb = np.zeros((10,10,3),np.uint8)
        rgb[:,5:] = 255
        masks = dict(a=a,b=np.fliplr(a))
        withheld = np.eye(10,dtype=bool)
        owners,_ = resolve(masks,[],withheld)
        result = local_support(rgb,masks,owners,withheld)
        self.assertTrue(result['a'][0,4] and result['b'][0,5])
        self.assertFalse(sum(result.values())[withheld].any())

    def test_partition_rejects_duplicate_and_gap(self):
        masks = dict(own_a=self.full,own_b=self.empty,own_pending=self.empty,
                     own_overlap=self.empty,own_disputed=self.empty,own_domain=self.full)
        doc = dict(palette=dict(a='ff0000',b='0000ff'),
                   audit=dict(after=dict(single=100,total=100),before=dict(overlap=0),
                              contested_remaining=0))
        verify_partition(doc,masks)
        for altered in (dict(own_b=self.full),dict(own_a=self.empty)):
            with self.assertRaises(ValueError):
                verify_partition(doc,{**masks,**altered})
