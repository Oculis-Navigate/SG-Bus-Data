import json
from pathlib import Path
import tempfile
import time
import unittest

from tools import lta
from tools.nus_lta import load_release, resolve_links


class NUSIntegration(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.links = [dict(nus_stop='CLB', lta_stop='16181', review='candidate'),
                      dict(nus_stop='KV', lta_stop='', review='unresolved')]
        stop = dict(BusStopCode='16181', Description='Library', RoadName='Road', Latitude=1.3, Longitude=103.8)
        service = dict(ServiceNo='95', Operator='SBS', Direction=1)
        call = dict(**service, BusStopCode='16181', StopSequence=1)
        self.bus = dict(stops=[stop], services=[service], calls=[call, dict(call, StopSequence=3)])
        self.raw, self.archive = lta.package(self.bus, time.time() - 1)
        (self.directory / lta.MANIFEST).write_bytes(self.raw)
        (self.directory / lta.ARCHIVE).write_bytes(self.archive)
        self.tag = 'lta-v1-' + lta.sha(self.raw)

    def test_independent_release_join(self):
        meta, bus = load_release(self.directory, self.tag)
        coordinates, associations = resolve_links(bus, self.links)
        self.assertEqual(coordinates['16181']['longitude'], 103.8)
        self.assertEqual(associations, [dict(nus='nus:CLB', lta='lta:16181', review='candidate',
                                             callingServices=['95'])])
        self.assertEqual(meta['busRoutingFingerprint'], lta.fingerprint(bus))
        self.links[0]['lta_stop'] = '16189'
        with self.assertRaisesRegex(ValueError, 'unserved'):
            resolve_links(bus, self.links)

    def test_reject_mismatched_generation_and_corruption(self):
        with self.assertRaisesRegex(ValueError, 'tag'):
            load_release(self.directory, 'lta-v1-wrong')
        (self.directory / lta.ARCHIVE).write_bytes(bytes(len(self.archive)))
        with self.assertRaisesRegex(ValueError, 'archive digest'):
            load_release(self.directory, self.tag)

    def test_reject_wrong_fingerprint_even_with_updated_tag(self):
        raw = lta.canonical(dict(json.loads(self.raw), busRoutingFingerprint='wrong'))
        (self.directory / lta.MANIFEST).write_bytes(raw)
        with self.assertRaisesRegex(ValueError, 'fingerprint'):
            load_release(self.directory, 'lta-v1-' + lta.sha(raw))
