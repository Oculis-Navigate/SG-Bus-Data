"""Additive release envelope. Keep tag preimages and exact asset sets stable."""
import hashlib
import json
from pathlib import Path
import sys

PROVIDERS = {
    'lta': ('LTA DataMall', 'lta-manifest.json', 'stop', ('occupancy', 'vehicleType', 'wheelchair', 'vehiclePosition')),
    'nus': ('NUS Internal Shuttle', 'NUS.json', 'stop', ('geometry', 'specialDates')),
    'ntu': ('NTU Omnibus', 'NTU.json', 'network', ('geometry', 'specialDates')),
}


def envelope(provider, root):
    name, asset, mode, extras = PROVIDERS[provider]
    raw = (root / asset).read_bytes()
    pack = json.loads(raw)
    if provider == 'lta':
        valid = pack.get('schemaVersion') == 1 and pack.get('provider') == provider
    else:
        schema = 2 if provider == 'ntu' else 1
        valid = pack.get('schema') == schema and bool(pack.get('routes')) and bool(pack.get('stops'))
        if provider == 'ntu':
            valid = valid and isinstance(pack.get('datedBands'), dict)
        valid = valid and (pack.get('provider') == 'NTU' if provider == 'ntu' else 'terms' in pack and 'provider' not in pack)
    if not valid:
        raise ValueError('wrong network or schema')
    return dict(schemaVersion=1, id=provider, name=name, asset=asset, bytes=len(raw),
                tag=f'{provider}-v1-{hashlib.sha256(raw).hexdigest()}', arrivals=mode,
                capabilities=['operatingHours', 'frequency', *extras])


if __name__ == '__main__':
    manifest = envelope(sys.argv[1], Path(sys.argv[2]))
    print('oculis-provider-v1:' + json.dumps(manifest, separators=(',', ':'), sort_keys=True))
