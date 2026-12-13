import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from tools.provider import envelope


class ProviderTests(unittest.TestCase):
    def test_identity_and_capabilities(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for key, asset, obj in [('lta', 'lta-manifest.json', dict(schemaVersion=1, provider='lta')),
                                    ('nus', 'NUS.json', dict(schema=1, terms=[])),
                                    ('ntu', 'NTU.json', dict(schema=1, provider='NTU'))]:
                raw = json.dumps(dict(obj, stops=[1], routes=[1])).encode()
                (root / asset).write_bytes(raw)
                value = envelope(key, root)
                self.assertEqual(value['tag'], key + '-v1-' + hashlib.sha256(raw).hexdigest())
                self.assertEqual(value['bytes'], len(raw))
                self.assertEqual(value['arrivals'] == 'network', key == 'ntu')
                self.assertEqual('occupancy' in value['capabilities'], key == 'lta')
            (root / 'NUS.json').write_bytes(raw)
            with self.assertRaises(ValueError):
                envelope('nus', root)
