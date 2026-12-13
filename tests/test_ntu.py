import json
import unittest
from tools.ntu import NTU, build, schedule, grey_calendar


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
        self.assertEqual(value['separate'], {'lwn':'27211'})
        self.assertEqual(len(value['links']), 14)
        self.assertEqual([value['links'][k] for k in ['nie-2','spms','hall-11','adm']], ['27219','27241','27199','27061'])
        self.assertNotIn('opp-hall-11', value['links'])
        self.assertNotIn('opp-spms', value['links'])
        self.assertEqual(value['routes']['Brown']['first'][9:11], [471,471])
        self.assertIn(20260810, value['holidays']['2026'])
        self.assertEqual(build(self.data), build(self.data))

    def test_grey_requires_matching_explicit_dates(self):
        dates = ['2027-04-26','2027-04-27']
        row = [', '.join(dates), '08:00', '14:30']
        self.assertEqual(grey_calendar(dict(dates=dates[::-1], windows=[row])),
                         [[20270426,480,870],[20270427,480,870]])
        for days, windows in [([], []), (dates[:1], [row]), (dates,[row,row]), (dates*2,[row]),
                              (dates,[[row[0],'17:00','08:00']]), (dates,[[row[0],'08:60','14:00']]),
                              (['2027-02-29'],[['2027-02-29','08:00','13:00']])]:
            with self.assertRaises(ValueError):
                grey_calendar(dict(dates=days, windows=windows))

    def test_fail_closed(self):
        for change in (lambda r:r['Green']['pointsE6'].reverse(), lambda r:r['Grey']['bands'].update(holiday=[]),
                       lambda r:r['Brown']['stops'].pop(), lambda r:r['Blue']['bands']['weekday'].pop(1),
                       lambda r:r['Red']['pointsE6'].clear()):
            with self.subTest(change=change), self.assertRaises(ValueError):
                value = json.loads(json.dumps(self.data))
                change(value['routes'])
                build(value)

    def test_published_hours_can_move_by_route_and_day(self):
        blue = self.data['routes']['Blue']['bands']
        blue['weekday'][-1][1] = 1410
        blue['holiday'][-1][1] = 1350
        blue['saturday'][0][0] = 495
        pack = json.loads(build(self.data))
        self.assertEqual(pack['routes']['Blue']['bands'], blue)
        for bad in (0, 1441, 1400.5):
            blue['weekday'][-1][1] = bad
            with self.assertRaises(ValueError):
                build(self.data)

    def test_source_clock_changes_and_mismatches(self):
        calls = [[], ['Hall 1','0700hr'], ['Hall 2','0708hr'], ['Hall 1','0732hr']]
        times = [[], ['Mon - Fri', '0700 - 2330', '7']]
        def parse():
            return schedule('Green', {'green': [calls, times]}, ['Hall 1','Hall 2'])
        self.assertEqual(parse()[1]['weekday'], [[420,1410,7,7]])
        times[1][1] = '0700 - 2400'
        self.assertEqual(parse()[1]['weekday'][0][1], 1440)
        for value in ('0730 - 2300', '0700 - 0030', '0700 - 2460', ''):
            times[1][1] = value
            with self.assertRaises(ValueError):
                parse()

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
