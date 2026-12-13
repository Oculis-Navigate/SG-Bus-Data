"""Resolve NUS display coordinates against one immutable SG-Bus-Data LTA release."""
import gzip
import json

from tools import lta


def load_release(directory, tag):
    raw = (directory / lta.MANIFEST).read_bytes()
    lta.require(tag == 'lta-v1-' + lta.sha(raw), 'LTA manifest does not match the requested tag')
    manifest = json.loads(raw)
    asset = manifest['asset']
    lta.require(manifest['provider'] == 'lta' and manifest['schemaVersion'] == 1 and
                asset['encoding'] == 'gzip', 'unsupported LTA release')
    path = directory / lta.ARCHIVE
    lta.require(path.stat().st_size == asset['bytes'] <= 4 * 1024**2 and
                0 < asset['uncompressedBytes'] <= 12 * 1024**2, 'invalid LTA asset size')
    with path.open('rb') as stream:
        lta.require(lta.sha(stream.read()) == asset['sha256'], 'LTA archive digest mismatch')
        stream.seek(0)
        with gzip.GzipFile(fileobj=stream) as archive:
            payload = archive.read(asset['uncompressedBytes'] + 1)
    lta.require(len(payload) == asset['uncompressedBytes'] and
                lta.sha(payload) == asset['uncompressedSHA256'], 'LTA payload mismatch')
    bus = json.loads(payload)
    lta.validate(bus)
    lta.require({key: len(rows) for key, rows in bus.items()} == manifest['counts'], 'LTA counts mismatch')
    lta.require(lta.fingerprint(bus) == manifest['busRoutingFingerprint'], 'LTA routing fingerprint mismatch')
    return manifest, bus


def resolve_links(bus, links):
    stops = {s['BusStopCode']: s for s in bus['stops']}
    services = {}
    for call in bus['calls']:
        services.setdefault(call['BusStopCode'], set()).add(call['ServiceNo'])
    coordinates, associations = {}, []
    for row in links:
        code = row['lta_stop']
        if not code:
            continue
        lta.require(row['review'] in ('candidate', 'check_stand'), 'unexpected association state')
        lta.require(code in stops and code in services, f'unserved LTA association {code}')
        stop = stops[code]
        coordinates[code] = {'latitude': stop['Latitude'], 'longitude': stop['Longitude']}
        associations.append({'nus': 'nus:' + row['nus_stop'], 'lta': 'lta:' + code,
                             'review': row['review'], 'callingServices': sorted(services[code])})
    return coordinates, associations
