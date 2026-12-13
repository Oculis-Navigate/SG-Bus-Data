import copy
import gzip
import json
import pathlib
import tempfile
import time
import unittest

from tools import lta


class LTAReleaseTests(unittest.TestCase):
    def setUp(self):
        self.stamp = time.time() - 20
        stop = dict(BusStopCode='01012', Description='Stop', RoadName='Road', Latitude=1.3, Longitude=103.8, extra='unpublished')
        profile = dict(ServiceNo='1', Operator='SBS', Direction=1)
        call = dict(**profile, BusStopCode='01012', StopSequence=1, Distance=0, WD_FirstBus='0800')
        self.bus = dict(stops=[stop], calls=[call], services=[profile])

    def test_deterministic_independent_release_and_cross_language_identity(self):
        raw, archive = lta.package(self.bus, self.stamp)
        self.assertEqual((raw, archive), lta.package(self.bus, self.stamp))
        m = json.loads(raw)
        rows = gzip.decompress(archive)
        self.assertNotIn(b'unpublished', rows)
        self.assertNotIn('nativeGenerationID', m)
        self.assertEqual(m['provider'], 'lta')
        self.assertEqual(m['oldestPageAt'], self.stamp)
        self.assertEqual(m['asset']['sha256'], lta.sha(archive))
        self.assertEqual(m['asset']['uncompressedSHA256'], lta.sha(rows))
        self.assertEqual(m['busRoutingFingerprint'], 'bus-routing-v1:8f8fa8905820aaab893be0cb43d5c98a45304ab557da2a4790b73dea8dce8261')
        self.bus['stops'][0]['Description'] = 'Corrected name'
        renamed = json.loads(lta.package(self.bus, self.stamp)[0])
        self.assertNotEqual(renamed['asset'], m['asset'])
        self.assertEqual(renamed['busRoutingFingerprint'], m['busRoutingFingerprint'])
        self.bus['calls'][0]['WD_FirstBus'] = '0900'
        self.assertNotEqual(lta.fingerprint(self.bus), m['busRoutingFingerprint'])

    def test_pagination_keeps_oldest_clock_and_exact_multiple_terminator(self):
        calls = []
        def fetch(endpoint, skip):
            calls.append((endpoint, skip))
            if endpoint == 'stops' and not skip:
                return [{}] * 500, self.stamp - 50
            return [], self.stamp
        tables, oldest, count = lta.acquire(fetch)
        self.assertEqual(len(tables['stops']), 500)
        self.assertEqual((oldest, count), (self.stamp - 50, 4))
        self.assertEqual(calls, [('stops', 0), ('stops', 500), ('routes', 0), ('services', 0)])
        for stamp in [time.time()+60, time.time()-800000, float('nan')]:
            with self.assertRaises(ValueError):
                lta.acquire(lambda *_: ([], stamp))
        with tempfile.TemporaryDirectory() as temp:
            root = pathlib.Path(temp) / 'output'
            with self.assertRaisesRegex(ValueError, 'coverage drop'):
                lta.build(root, fetch)
            self.assertFalse(root.exists())

    def test_joins_order_gaps_and_bad_data(self):
        original = copy.deepcopy(self.bus['calls'][0])
        self.bus['calls'].insert(0, dict(original, StopSequence=3))
        _, z = lta.package(self.bus, self.stamp)
        self.assertEqual([row['StopSequence'] for row in json.loads(gzip.decompress(z))['calls']], [1, 3])
        for change in [dict(StopSequence=1), dict(StopSequence=True), dict(BusStopCode='99999'),
                       dict(Direction=2), dict(Distance=float('nan')), dict(WD_FirstBus='a'*9)]:
            bad = copy.deepcopy(self.bus)
            bad['calls'][0].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                lta.package(bad, self.stamp)
        for table in ['stops', 'services']:
            bad = copy.deepcopy(self.bus)
            bad[table] *= 2
            with self.assertRaises(ValueError):
                lta.package(bad, self.stamp)
