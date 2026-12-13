"""Build the independent LTA reference. No graph, other provider or credential inputs."""
import argparse
import gzip
import hashlib
import json
import math
import pathlib
import re
import struct
import tempfile
import time
import urllib.error
import urllib.request

BROKER = 'https://oculis-bus.oculis-dev.workers.dev/bus/'
MANIFEST = 'lta-manifest.json'
ARCHIVE = 'lta-reference-v1.json.gz'
MAX_AGE = 7 * 86400 + 45
TABLES = {'stops': ('stops', 20000), 'calls': ('routes', 100000), 'services': ('services', 5000)}
KEY = ('Operator', 'ServiceNo', 'Direction')
CLOCKS = tuple(day + '_' + field for day in ('WD', 'SAT', 'SUN') for field in ('FirstBus', 'LastBus'))
PROFILE = ('OriginCode', 'DestinationCode', 'AM_Peak_Freq', 'AM_Offpeak_Freq', 'PM_Peak_Freq', 'PM_Offpeak_Freq')
FIELDS = {
    'stops': ('BusStopCode', 'Description', 'RoadName', 'Latitude', 'Longitude'),
    'calls': KEY + ('BusStopCode', 'StopSequence', 'Distance') + CLOCKS,
    'services': KEY + PROFILE,
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def canonical(obj):
    return (json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False) + '\n').encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def page(endpoint, skip):
    req = urllib.request.Request(f'{BROKER}{endpoint}?skip={skip}', headers={'User-Agent': 'Oculis-SG-Bus-Data/1.0'})
    try:
        with urllib.request.build_opener(NoRedirect).open(req, timeout=35) as response:
            require(response.status == 200, 'broker request failed')
            raw = response.read(4 * 1024 * 1024 + 1)
            require(len(raw) <= 4 * 1024 * 1024, 'page too large')
            return json.loads(raw)['value'], float(response.headers['X-Oculis-Fetched-At'])
    except urllib.error.HTTPError as exc:
        raise ValueError(f'{endpoint} page {skip//500 + 1}: HTTP {exc.code}; stop, keep prior release') from None


def acquire(fetch=page):
    data, oldest, requests = {}, math.inf, 0
    for table, (endpoint, cap) in TABLES.items():
        rows = data[table] = []
        while True:
            part, stamp = fetch(endpoint, len(rows))
            requests += 1
            require(type(stamp) in (int, float) and -5 <= time.time() - stamp <= MAX_AGE, 'invalid acquisition clock')
            require(isinstance(part, list) and len(part) <= 500 and len(rows)+len(part) <= cap, 'invalid reference page')
            oldest = min(oldest, stamp)
            rows.extend(part)
            if len(part) < 500:
                break
    return data, oldest, requests


def stopcode(code):
    return isinstance(code, str) and re.fullmatch('[0-9]{5}', code)


def route(row):
    op, service, direction = (row[k] for k in KEY)
    require(all(isinstance(v, str) and re.fullmatch('[A-Za-z0-9]{1,20}', v) for v in (op, service))
            and type(direction) is int and direction in (1, 2), 'invalid route identity')
    return f'{op}:{service}:{direction}'


def validate(bus):
    for name, (_, cap) in TABLES.items():
        require(isinstance(bus[name], list) and 1 <= len(bus[name]) <= cap and
                all(isinstance(row, dict) for row in bus[name]), 'invalid ' + name)
    stops, profiles, calls = set(), set(), set()
    for s in bus['stops']:
        code = s['BusStopCode']
        require(stopcode(code) and code not in stops, 'duplicate or invalid stop')
        stops.add(code)
        require(s['Description'] and all(isinstance(s[k], str) and len(s[k]) <= 200 for k in ('Description', 'RoadName')),
                'invalid display text')
        lat, lon = s['Latitude'], s['Longitude']
        require(type(lat) in (int, float) and type(lon) in (int, float) and 1 <= lat < 2 and 103 <= lon < 105,
                'invalid Singapore coordinate')
    for s in bus['services']:
        key = route(s)
        require(key not in profiles, 'duplicate service profile')
        profiles.add(key)
        require(all(s.get(k) in (None, '') or stopcode(s[k]) for k in PROFILE[:2]), 'invalid endpoint')
        require(all(s.get(k) is None or isinstance(s[k], str) and len(s[k].encode()) <= 32 for k in PROFILE[2:]),
                'invalid frequency')
    for c in bus['calls']:
        key, seq, distance = route(c), c['StopSequence'], c.get('Distance')
        require(key in profiles and c['BusStopCode'] in stops and type(seq) is int and 1 <= seq <= 1000
                and (key, seq) not in calls, 'invalid route call or foreign key')
        calls.add((key, seq))
        require(distance is None or type(distance) in (int, float) and 0 <= distance <= 1000, 'invalid distance')
        require(all(c.get(k) is None or isinstance(c[k], str) and len(c[k].encode()) <= 8 for k in CLOCKS), 'invalid hours')


def fingerprint(bus):
    """bus-routing-v1, independently recomputed by Swift and the Journey builder."""
    def record(kind, values):
        fields = [(v or '').encode() for v in values]
        return kind + b''.join(str(len(v)).encode() + b':' + v for v in fields) + b'\n'

    def number(n):
        return '' if n is None else struct.pack('>d', float(n) or 0.0).hex()

    digest = hashlib.sha256(b'bus-routing-v1\n')
    for group in (
        (record(b'S', [s['BusStopCode'], number(s['Latitude']), number(s['Longitude'])]) for s in bus['stops']),
        (record(b'C', [route(c), str(c['StopSequence']), c['BusStopCode'], number(c.get('Distance'))]
                + [c.get(k) for k in CLOCKS]) for c in bus['calls']),
        (record(b'P', [route(s)] + [s.get(k) for k in PROFILE]) for s in bus['services']),
    ):
        for row in sorted(group):
            digest.update(row)
    return 'bus-routing-v1:' + digest.hexdigest()


def package(bus, oldest):
    require(type(oldest) in (int, float) and -5 <= time.time()-oldest <= MAX_AGE, 'invalid oldest page age')
    validate(bus)
    # Preserve occurrences, gaps and literal provider clocks; never ship unreviewed fields.
    ordered = {'stops': sorted(bus['stops'], key=lambda s: s['BusStopCode']),
               'calls': sorted(bus['calls'], key=lambda c: (route(c), c['StopSequence'])),
               'services': sorted(bus['services'], key=route)}
    projection = {table: [{k: row[k] for k in keys if k in row} for row in ordered[table]]
                  for table, keys in FIELDS.items()}
    raw = canonical(projection)
    compressed = gzip.compress(raw, compresslevel=6, mtime=0)
    require(len(raw) <= 12*1024*1024 and len(compressed) <= 4*1024*1024, 'asset too large')
    meta = {'schemaVersion': 1, 'provider': 'lta', 'oldestPageAt': oldest,
            'sourceSHA256': sha(canonical(ordered)), 'busRoutingFingerprint': fingerprint(projection),
            'counts': {name: len(rows) for name, rows in ordered.items()},
            'attribution': 'Contains information from LTA DataMall Bus Stops, Routes and Services. Singapore Open Data Licence 1.0 https://data.gov.sg/open-data-licence',
            'asset': {'bytes': len(compressed), 'sha256': sha(compressed), 'encoding': 'gzip',
                      'uncompressedBytes': len(raw), 'uncompressedSHA256': sha(raw)}}
    return canonical(meta), compressed


def build(output, fetch=page):
    require(not output.exists(), 'output exists; never overwrite a generation')
    data, oldest, requests = acquire(fetch)
    # A short terminal page is valid pagination but not proof of a complete nationwide export.
    for key, minimum in [('stops', 4500), ('calls', 23500), ('services', 700)]:
        require(len(data[key]) >= minimum, 'unexpected nationwide coverage drop: ' + key)
    meta, archive = package(data, oldest)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        stage = pathlib.Path(tmp) / 'candidate'
        stage.mkdir()
        (stage / MANIFEST).write_bytes(meta)
        (stage / ARCHIVE).write_bytes(archive)
        stage.rename(output)
    print(f'LTA: {requests} broker requests, {len(archive)} compressed bytes; lta-v1-{sha(meta)}')
    print(meta.decode().strip())


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--output', type=pathlib.Path, required=True)
    try:
        build(cli.parse_args().output)
    except (ValueError, KeyError, TypeError, OSError) as error:
        cli.exit(1, f'LTA build stopped: {error}\n')
