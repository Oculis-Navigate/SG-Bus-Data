"""Compare a read-only acquisition to the pinned latest stable public LTA pack."""
import hashlib
import json
from pathlib import Path
import re
import sys
import time

from tools.lta import MANIFEST, require


def read_manifest(raw, now):
    m = json.loads(raw)
    require(len(raw) <= 16384 and m['provider'] == 'lta' and m['schemaVersion'] == 1 and
            re.fullmatch(r'bus-routing-v1:[0-9a-f]{64}', m['busRoutingFingerprint']) and
            re.fullmatch('[0-9a-f]{64}', m['asset']['uncompressedSHA256']), 'invalid LTA manifest')
    require(type(m['oldestPageAt']) in (float, int) and -5 <= now - m['oldestPageAt'] < float('inf'),
            'invalid LTA clock')
    return m


def require_reviewed_projection(raw, expected, now):
    """A reacquisition may change age or compression, not passenger-facing data."""
    m = read_manifest(raw, now)
    require(m['asset']['uncompressedSHA256'] == expected,
            'LTA catalogue differs from the reviewed preview; review a fresh acquisition before publishing')


def compare(tag, published, preview, now):
    require(tag == 'lta-v1-' + hashlib.sha256(published).hexdigest(), 'LTA tag mismatch')
    old, new = (read_manifest(raw, now) for raw in (published, preview))
    age = (now - old['oldestPageAt']) / 86400
    require(new['oldestPageAt'] >= old['oldestPageAt'], 'broker older than published catalogue')
    changes = []
    if old['busRoutingFingerprint'] != new['busRoutingFingerprint']:
        changes.append('Routing changed. Qualify a matching Journey graph; keep the previous pair until ready.')
    elif old['asset']['uncompressedSHA256'] != new['asset']['uncompressedSHA256']:
        changes.append('Display data changed; routing identity unchanged.')
    if age >= 7:
        changes.append('Refresh due. New acquisitions reject source ages above 14 days.')
    return age, changes


if __name__ == '__main__':
    tag, current, fresh = sys.argv[1:]
    age, changes = compare(tag, Path(current).read_bytes(), (Path(fresh)/MANIFEST).read_bytes(), time.time())
    print(f'Published LTA oldest page: {age:.2f} days. Read-only check; no tag moved.')
    for message in changes:
        print('::warning::' + message)
    if changes:
        raise SystemExit('Review LTA refresh on protected main before publication.')
