import json
import unittest
from tools.ntu import NTU, build, schedule


class Omnibus(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((NTU/'network.json').read_bytes())

    def test_projection(self):
        value = json.loads(build(self.data))
        self.assertEqual(sum(len(r['stops']) for r in value['routes'].values()), 57)
        self.assertEqual(len(value['stops']), 38)
        self.assertEqual(value['links']['pioneer-b'], '22529')
        self.assertNotIn('opp-hall-2', value['links'])
        self.assertNotIn('lwn', value['links'])
        self.assertEqual(value['routes']['Brown']['first'][9:11], [471,471])
        self.assertIn(20260810, value['holidays']['2026'])
        self.assertEqual(build(self.data), build(self.data))

    def test_fail_closed(self):
        for change in (lambda r:r['Green']['pointsE6'].reverse(), lambda r:r['Grey']['bands'].update(holiday=[]),
                       lambda r:r['Brown']['stops'].pop(), lambda r:r['Blue']['bands']['weekday'].pop(),
                       lambda r:r['Red']['pointsE6'].clear()):
            with self.subTest(change=change), self.assertRaises(ValueError):
                value = json.loads(json.dumps(self.data))
                change(value['routes'])
                build(value)

    def test_table_alignment(self):
        rows = [[[], ['Pioneer Stn Exit B (Blk 649A)', '0730hr'], ['Hall 1','0738hr'], ['Pioneer Stn Exit B','0802hr']],
                [[], ['Mon - Fri','0730 - 2200\n2200 - 2300','5 - 6\n15']]]
        names = ['Pioneer Stn Exit B','Hall 1']
        first,bands = schedule('Green', {'green': rows}, names)
        self.assertEqual(first, [450,458,482])
        self.assertEqual(bands['weekday'][-1], [1320,1380,15,15])
        with self.assertRaises(ValueError):
            schedule('Green', {'green':rows}, list(reversed(names)))
        rows[1][1][2] = '5 - 6'
        with self.assertRaises(ValueError):
            schedule('Green', {'green':rows}, names)
