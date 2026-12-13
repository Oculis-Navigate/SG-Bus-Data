import csv
import json
import unittest

from tools.import_nus import normalize
from tools.nus import LINKS, NUS, audit_poster, catalogue, display_stops, review_range, windows


class Network(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((NUS / 'network.json').read_bytes())
        with LINKS.open(newline='') as f:
            self.links = list(csv.DictReader(f))
        self.routes = {r['service']: r for r in self.data['routes']}
        self.poster = json.loads((NUS / 'headways/D2.json').read_bytes())

    def test_snapshot_and_dispositions(self):
        view = catalogue(self.data, self.links)
        self.assertEqual(len(view['stops']), 33)
        self.assertEqual({k: len(v) for k, v in view['patterns'].items()},
                         dict(A1=13, A2=14, D1=14, D2=16, K=16, P=8, R1=9, R2=9))
        self.assertEqual(sum(bool(row['lta_stop']) for row in self.links), 19)
        self.assertEqual([r['nus_stop'] for r in self.links if r['review'] == 'unresolved'], ['KV'])
        self.assertEqual(set(view), {'schema', 'observed', 'status', 'stops', 'patterns'})

    def test_hours_are_independent_of_browsing(self):
        self.assertEqual(sum(len(windows(r)) for r in self.routes.values()), 21)
        expected = catalogue(self.data, self.links)
        self.routes['K']['windows'][0]['first'] = '26:30'
        with self.assertRaises(ValueError):
            windows(self.routes['K'])
        self.assertEqual(catalogue(self.data, self.links), expected)

    def test_no_through_rides(self):
        patterns = catalogue(self.data, self.links)['patterns']
        for calls in patterns.values():
            self.assertTrue(all(c['pickup'] for c in calls[:-1]))
            self.assertFalse(calls[-1]['pickup'])
            self.assertFalse(calls[0]['dropOff'])
            self.assertTrue(all(c['dropOff'] for c in calls[1:]))
        self.assertEqual(patterns['P'][0]['stop'], patterns['P'][-1]['stop'])
        self.assertNotEqual(patterns['P'][0]['code'], patterns['P'][-1]['code'])
        self.assertNotEqual(patterns['K'][0]['stop'], patterns['K'][-1]['stop'])
        self.assertEqual(patterns['K'][8]['stop'], 'nus:JP-SCH-16151')

    def test_display_policy(self):
        preview = catalogue(self.data, self.links)
        coords = {r['lta_stop']: dict(latitude=1.31, longitude=103.79) for r in self.links if r['lta_stop']}
        stops = {s['id']: s for s in display_stops(preview, self.links, coords)}
        self.assertEqual(stops['nus:UHALL']['positionSource'], 'lta:18311')
        self.assertEqual(stops['nus:S17']['lat'], 1.31)
        self.assertNotEqual(stops['nus:PGP']['lat'], stops['nus:PGPR']['lat'])
        for stop, services in [('UTOWN', {'D1', 'D2', 'P', 'R1', 'R2'}), ('COM3', {'D1', 'D2'})]:
            key = 'nus:' + stop
            self.assertEqual(stops[key]['positionSource'], key)
            self.assertEqual({service for service, calls in preview['patterns'].items()
                              for c in calls if c['pickup'] and c['stop'] == key}, services)
        for calls in preview['patterns'].values():
            for call in calls:
                self.assertFalse({'lat', 'lon'} & call.keys())
        del coords['18311']
        with self.assertRaises(KeyError):
            display_stops(preview, self.links, coords)

    def test_reject_structural_drift(self):
        for index, field, value in [(0, 'code', 'KRB-A2-S'), (1, 'code', 'UNKNOWN'),
                                    (2, 'sourceSeq', 4), (-1, 'sourceSeq', 13), (2, 'lat', 0)]:
            call = self.routes['A1']['calls'][index]
            original = call[field]
            call[field] = value
            with self.assertRaises(ValueError):
                catalogue(self.data, self.links)
            call[field] = original
        with self.assertRaises(ValueError):
            catalogue(self.data, self.links[:-1])

    def test_poster(self):
        self.assertEqual(audit_poster(self.poster, self.routes['D2']), {('Term', 'Sun/PH', '20:00')})
        self.assertEqual(sum(len(rows) for days in self.poster['bands'].values() for rows in days.values()), 25)
        for period, expected in [('Term', (5, 7)), ('Vacation', (7, 9)), (None, None)]:
            self.assertEqual(review_range(self.poster, period, 'Mon-Fri', '08:00'), expected)
        for day in ['Sun', 'PH']:
            for t, expected in [('08:59', None), ('19:59', (20, 20)), ('20:00', None),
                                ('20:01', (30, 30)), ('23:01', None)]:
                self.assertEqual(review_range(self.poster, 'Term', day, t), expected)

    def test_all_poster_inputs(self):
        posters = {p.stem: json.loads(p.read_bytes()) for p in (NUS / 'headways').glob('*.json')}
        self.assertEqual(set(posters), set(self.routes))
        self.assertEqual(len({p['sha256'] for p in posters.values()}), 8)
        counts = {}
        flags = {}
        for name, poster in posters.items():
            counts[name] = sum(len(rows or []) for days in poster['bands'].values() for rows in days.values())
            flags[name] = len(audit_poster(poster, self.routes[name]))
        self.assertEqual(counts, dict(A1=25, A2=24, D1=20, D2=25, K=4, P=0, R1=6, R2=6))
        self.assertEqual(flags, dict(A1=4, A2=0, D1=2, D2=1, K=0, P=0, R1=0, R2=2))
        for name, period, day, clock in [('A1', 'Term', 'Mon-Fri', '14:10'),
                                         ('A1', 'Term', 'Mon-Fri', '21:15'),
                                         ('D1', 'Vacation', 'Mon-Fri', '07:18'),
                                         ('R2', 'Term', 'Mon-Fri', '18:30'),
                                         ('K', 'Vacation', 'PH', '12:00'),
                                         ('P', 'Term', 'Mon-Fri', '08:20')]:
            self.assertIsNone(review_range(posters[name], period, day, clock))
        self.assertEqual(review_range(posters['K'], 'Vacation', 'Sat', '19:44'), (40, 40))
        self.assertEqual(posters['P']['trips']['Vacation'][3], ['12:35', '12:55', '13:05', '13:35'])
        self.assertIn('18:30', posters['R2']['departures']['PGP']['Mon-Fri'])
        posters['P']['disconnectedDepartures']['Term'].remove('13:35')
        posters['K']['departures']['KV']['Mon-Sat'][0] = '07:04'
        posters['R1']['departures']['KV']['Mon-Fri'][-2] = '19:11'
        for name in ('P', 'K', 'R1'):
            with self.assertRaises(ValueError):
                audit_poster(posters[name], self.routes[name])

    def test_reject_bad_bands(self):
        rows = self.poster['bands']['Term']['Mon-Fri']
        for row in [['07:16', '10:00', 5, 7], ['07:15', '10:02', 5, 7], ['07:15', '09:59', 5, 7],
                    ['07:15', '10:00', 0, 7], ['07:15', '10:00', 9, 7], ['07:15', '09:60', 5, 7]]:
            rows[0] = row
            with self.assertRaises(ValueError):
                audit_poster(self.poster, self.routes['D2'])

    def test_import_joins_visits_and_filters_only_expired_dates(self):
        visits = [dict(routeid=1, busstopcode=c, latitude=1.3, longitude=103.8) for c in 'AB']
        calls = [dict(routeid=1, busstopcode=c, seq=i, lat=1.3, lng=103.8) for i, c in zip([1, 32767], 'AB')]
        special = dict(Route='X', ScheduleType='Term', DayType='Special Day', FirstTime='09:00',
                       LastTime='19:00', Dates='2026-01-01, 2026-12-12, 2027-01-01')
        export = dict(stops=[], visits=visits, patterns={'X': calls}, hours={'X': [special]})
        result = normalize(export, '2026-12-12')
        self.assertEqual(result['routes'][0]['windows'][0]['dates'], ['2026-12-12', '2027-01-01'])
        visits[0]['latitude'] = 1.4
        with self.assertRaises(ValueError):
            normalize(export, '2026-12-12')
