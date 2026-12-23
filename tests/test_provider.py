import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from tools.provider import envelope


class ProviderTests(unittest.TestCase):
    def test_dated_ntu_release_requires_the_reviewed_schema(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for fields in (dict(schema=1), dict(schema=2), dict(schema=2, datedBands=[])):
                with self.subTest(fields=fields):
                    pack = dict(provider='NTU', routes=[1], stops=[1], **fields)
                    (root / 'NTU.json').write_text(json.dumps(pack))
                    with self.assertRaises(ValueError):
                        envelope('ntu', root)

    def test_identity_and_capabilities(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for key, asset, obj in [('lta', 'lta-manifest.json', dict(schemaVersion=1, provider='lta')),
                                    ('nus', 'NUS.json', dict(schema=1, terms=[])),
                                    ('ntu', 'NTU.json', dict(schema=2, provider='NTU', datedBands={}))]:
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
