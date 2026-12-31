import unittest

import numpy as np

from processing.panels import interfaces, review_contacts


class InterfaceTests(unittest.TestCase):
    def setUp(self):
        y,x = np.indices((48,20))
        self.a = x<10
        self.b = x>=10
        self.split = (y<10)|(y>=38)

    def test_gap_diagonal_and_duplicate(self):
        self.assertFalse(interfaces(dict(a=self.a,b=np.roll(self.b,1,axis=1)&self.b),[]))
        eye = np.eye(2,dtype=bool)
        self.assertFalse(interfaces(dict(a=eye&[True,False],b=eye&[False,True]),[]))
        with self.assertRaises(ValueError):
            interfaces(dict(a=self.a,b=self.a),[])

    def test_opposite_separate_contacts(self):
        rows = interfaces(dict(a=self.a,b=self.b&self.split),[])
        self.assertEqual([r['length'] for r in rows],[10,10])
        res = review_contacts(rows,[['a','b',10,4],['b','a',10,45],['a','b',10,24]])
        self.assertEqual([r['front'] for r in rows],['a','b'])
        self.assertEqual(len(res['missing']),1)

    def test_no_direction_without_check(self):
        prior = [dict(pair=['a','b'],front='a',contact_box=[0,0,20,10])]
        rows = interfaces(dict(a=self.a,b=self.b&self.split),prior)
        review_contacts(rows,[])
        self.assertEqual([r['prior'] for r in rows],[['a'],[]])
        self.assertTrue(all(r['front'] is None for r in rows))

    def test_short_and_conflicting(self):
        rows = interfaces(dict(a=self.a[:4],b=self.b[:4]),[])
        self.assertEqual(len(review_contacts(rows,[['a','b',9,2]])['weak']),1)
        rows = interfaces(dict(a=self.a,b=self.b),[])
        res = review_contacts(rows,[['a','b',9,2],['b','a',9,4]])
        self.assertEqual(res['conflicts'],1)
        self.assertIsNone(rows[0]['front'])
