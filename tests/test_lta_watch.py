import hashlib
import json
import unittest
from tools.lta_watch import compare, require_reviewed_projection


class WatchTests(unittest.TestCase):
    now = 1_800_000_000

    def check(self, age, routing='a', content='b', wrong_pin=False):
        def pack(days, fingerprint, payload):
            return json.dumps(dict(schemaVersion=1, provider='lta', oldestPageAt=self.now-days*86400,
                                   busRoutingFingerprint='bus-routing-v1:'+fingerprint*64,
                                   asset=dict(uncompressedSHA256=payload*64))).encode()
        raw = pack(age, 'a', 'b')
        tag = 'lta-v1-' + hashlib.sha256(raw).hexdigest()
        return compare(tag+'0' if wrong_pin else tag, raw, pack(0, routing, content), self.now)[1]

    def test_age_and_change_are_independent(self):
        self.assertEqual(self.check(6.99), [])
        self.assertIn('Refresh due', self.check(7)[0])
        self.assertIn('Display', self.check(3, content='c')[0])
        self.assertIn('Journey', self.check(3, routing='c')[0])
        self.assertEqual(len(self.check(15, 'c')), 2)

    def test_reacquisition_cannot_silently_change_reviewed_services(self):
        fresh = json.dumps(dict(schemaVersion=1, provider='lta', oldestPageAt=self.now,
                                busRoutingFingerprint='bus-routing-v1:'+'a'*64,
                                asset=dict(uncompressedSHA256='b'*64, sha256='c'*64))).encode()
        require_reviewed_projection(fresh, 'b'*64, self.now)
        for other in ['', 'b'*63, 'a'*64, 'c'*64]:
            with self.assertRaisesRegex(ValueError, 'reviewed preview'):
                require_reviewed_projection(fresh, other, self.now)

    def test_reject_wrong_or_future_base(self):
        with self.assertRaises(ValueError):
            self.check(1, wrong_pin=True)
        with self.assertRaises(ValueError):
            self.check(-1)
