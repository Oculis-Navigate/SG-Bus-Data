import json
import unittest
from tools.campus_pack import build, spread


class CampusPack(unittest.TestCase):
    def test_reproducible_calendar_and_operating_rules(self):
        data = build()
        self.assertEqual(data, build())
        pack = json.loads(data)
        self.assertEqual(pack['terms'][-2:], [[20260810, 20261205], [20270111, 20270508]])
        self.assertEqual(pack['holidays']['2027']['observed'], [20270208])
        self.assertEqual(len(pack['links']), 19)
        self.assertEqual(len(pack['stops']), 33)
        self.assertEqual(sum(len(p['seconds']) for p in pack['routes'].values()), 91)
        for name, p in pack['routes'].items():
            self.assertEqual(len(p['seconds'])+1, len(p['stops']))
            self.assertTrue(all(s > 0 for s in p['seconds']))
            for bands in p['bands'].values():
                self.assertTrue(all(a[1] < b[0] for a,b in zip(bands,bands[1:])))
        self.assertEqual(sum(pack['routes']['K']['seconds'][:9]), 960)
        for trips in pack['routes']['P']['departures'].values():
            for a,b,c,d,*runs in trips:
                self.assertEqual(sum(runs[:2]), b-a)
                self.assertEqual(sum(runs[2:]), d-c)
        self.assertEqual(sum(spread([1,1,1],100)),100)
