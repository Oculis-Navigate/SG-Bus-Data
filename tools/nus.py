"""Build an offline browsing preview, not a publishable or routable release."""
import argparse
import csv
import datetime as dt
import gzip
import hashlib
import json
import math
import re
from pathlib import Path

from tools.import_nus import canonical, require
from tools.nus_lta import load_release, resolve_links

ROOT = Path(__file__).resolve().parents[1]
NUS = ROOT / 'providers/nus'
LINKS = ROOT / 'interchanges/nus-lta.csv'
# Explicit exceptions only. Hyphens are also significant within real stop IDs.
BERTHS = {'A1': ('KRB', 'KRB-A1-S', 'KRB-A1-E'),
          'A2': ('KRB', 'KRB-A2-S', 'KRB-A2-E'),
          'D1': ('COM3', 'COM3-D1-S', 'COM3-D1-E'),
          'D2': ('COM3', 'COM3-D2-S', 'COM3-D2-E'),
          'P': ('KV', 'KV', 'KV-P-E')}


def minute(text):
    require(re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]', text), 'invalid clock')
    return int(text[:2]) * 60 + int(text[3:])


def position(row):
    lat, lon = row['lat'], row['lon']
    require(1.2 < lat < 1.5 and 103.6 < lon < 104.1, 'invalid campus coordinates')
    return lat, lon


def distance(a, b):
    lat, lon = position(a)
    y, x = position(b)
    return round(111195 * math.hypot(lat - y, (lon - x) * math.cos(math.radians((lat + y) / 2))))


def windows(route):
    result = {}
    for row in route['windows']:
        require(minute(row['first']) < minute(row['last']), 'invalid service window')
        require(row['period'] in ('Term', 'Vacation'), 'unknown period')
        special = row['day'] == 'Special Day'
        require(bool(row['dates']) == special, 'exception dates')
        if not special:
            require(row['day'] in ('Mon-Fri', 'Sat', 'Sun', 'PH'), 'unknown day')
        for day in row['dates'] or [row['day']]:
            if special:
                dt.date.fromisoformat(day)
            key = row['period'], day
            require(key not in result, 'duplicate window')
            result[key] = row['first'], row['last']
    require(result, 'missing hours')
    return result


def catalogue(network, links):
    dt.date.fromisoformat(network['observed'])
    require(re.fullmatch('[0-9a-f]{64}', network['inputSHA256']), 'source digest')
    stops = {s['id']: s for s in network['stops']}
    require(len(stops) == len(network['stops']) == len(links) and
            set(stops) == {r['nus_stop'] for r in links}, 'crosswalk coverage')
    patterns, used, route_ids = {}, set(), set()
    for r in network['routes']:
        service, calls = r['service'], r['calls']
        require(service not in patterns and r['routeId'] not in route_ids, 'duplicate route')
        route_ids.add(r['routeId'])
        n = len(calls)
        require(n >= 2 and [c['sourceSeq'] for c in calls] == list(range(1, n)) + [32767],
                f'{service}: invalid sequence')
        require(len({c['code'] for c in calls}) == n, 'duplicate call')
        visits = []
        for i, c in enumerate(calls):
            first, last = i == 0, i == n - 1
            stop = c['code']
            if service in BERTHS and (first or last):
                stop, start, end = BERTHS[service]
                require(c['code'] == (start if first else end), 'unexpected terminal')
            require(stop in stops, f'{service}: unknown stop {stop}')
            used.add(stop)
            position(c)  # Source observations are not passenger coordinates.
            visits.append({'stop': 'nus:' + stop, 'code': c['code'], 'sequence': i + 1,
                           'pickup': not last, 'dropOff': not first})
        patterns[service] = visits
    require(used == set(stops), 'unused stops')
    return {'schema': 1, 'status': 'draft', 'observed': network['observed'],
            'stops': [dict(s, id='nus:' + s['id']) for s in stops.values()], 'patterns': patterns}


def audit_timetables(poster, route):
    service = poster['service']
    calls = [c['code'] for c in route['calls']]
    if service == 'P':
        require(poster['tripColumns'] == ['KV depart', 'OTH arrive', 'OTH depart', 'KV-P-E arrive']
                and calls[2] == 'OTH' and calls[-1] == 'KV-P-E', 'P timing points')
        for period, count in [('Term', 10), ('Vacation', 6)]:
            trips = poster['trips'][period]
            require(len(trips) == count, 'P trip count')
            previous_end = previous_start = -1
            disconnected = []
            for trip in trips:
                start, arrive, depart, end = map(minute, trip)
                require(previous_start < start < arrive < depart < end, 'P trip order')
                if start < previous_end:
                    disconnected.append(trip[0])
                previous_start, previous_end = start, end
            require(disconnected == poster['disconnectedDepartures'][period], 'P connection note')
            require([trips[0][0], trips[-1][0]] == poster['windows'][period]['Mon-Fri'], 'P window')
    elif service in ('K', 'R1', 'R2'):
        tables = poster['departures']
        require(set(tables) == ({'PGP', 'KV'} if service == 'K' else {calls[0]}), 'timing points')
        for stop, table in tables.items():
            require(stop in calls[:-1], 'unknown departure stop')
            if service == 'K':
                times = table['Mon-Sat'] + table['Mon-Fri extra']
                start = minute('07:04' if stop == 'PGP' else '07:20')
                require(len(table['Mon-Sat']) == 20 and list(map(minute, times)) ==
                        [start + 40 * i for i in range(25)], 'K departure grid')
            else:
                times = table['Mon-Fri']
                require(len(times) == (36 if service == 'R1' else 34), 'departure count')
                for period in poster['bands']:
                    require([times[0], times[-1]] == poster['windows'][period]['Mon-Fri'], 'departure window')
                    for a, b in zip(times, times[1:]):
                        delta = minute(b) - minute(a)
                        # The R2 18:30 departure ends the printed 30-minute interval.
                        expected = ((30, 30) if service == 'R2' and b == '18:30' else
                                    review_range(poster, period, 'Mon-Fri', b))
                        require(delta > 0 and expected == (delta, delta), 'departure spacing')


def audit_poster(poster, route):
    require(poster['service'] == route['service'] and poster['origin'] == route['calls'][0]['code'],
            'wrong poster origin')
    require(poster['status'] == 'draft' and re.fullmatch('[0-9a-f]{64}', poster['sha256']), 'poster provenance')
    hours = windows(route)
    service = poster['service']
    periods = {'Term', 'Vacation'}
    require(set(poster['windows']) == periods and set(poster['bands']) ==
            (set() if service == 'P' else periods), 'period coverage')
    conflicts = set()
    for period, days in poster['windows'].items():
        require(set(days) == {'Mon-Fri', 'Sat', 'Sun/PH'}, 'day coverage')
        if service in ('R1', 'R2', 'P'):
            dt.date.fromisoformat(poster['effectiveFrom'][period])
        if service != 'P':
            require(days.keys() == poster['bands'][period].keys(), 'band columns')
        for day, window in days.items():
            rows = poster['bands'].get(period, {}).get(day)
            if window is None:
                require(rows is None and day != 'Mon-Fri' and not any(
                    (period, key) in hours for key in day.split('/')), 'invalid no-service day')
                continue
            first, last = window
            require(minute(first) < minute(last), 'poster window')
            for key in day.split('/'):
                provider = hours.get((period, key))
                if provider and provider != tuple(window):
                    conflicts.add((period, day, f'poster {first}-{last} vs provider {provider[0]}-{provider[1]}'))
            if service == 'P':
                require(day == 'Mon-Fri', 'P is weekday only')
                continue
            require(rows, 'missing bands')
            previous = None
            for start, end, low, high in rows:
                a, b = minute(start), minute(end)
                require(a <= b and type(low) is type(high) is int and 1 <= low <= high <= 120,
                        'invalid band')
                if previous is not None:
                    if (service, period, day, previous, start) == ('A1', 'Term', 'Mon-Fri', minute('14:00'), '14:16'):
                        conflicts.add((period, day, '14:01-14:15 gap'))
                    else:
                        require(a in (previous, previous + 1), 'gap or overlap')
                    if a == previous:
                        conflicts.add((period, day, start))
                previous = b
            start = rows[0][0]
            if (service, period, day, start, first) in {
                    ('A1', 'Vacation', 'Sat', '07:17', '07:15'),
                    ('D1', 'Vacation', 'Mon-Fri', '07:15', '07:20')}:
                conflicts.add((period, day, f'band {start} vs first bus {first}'))
            else:
                require(start == first, 'window mismatch')
            require(rows[-1][1] == last, 'last bus mismatch')
    audit_timetables(poster, route)
    return conflicts


def review_range(poster, period, day, clock):
    """Inspect a poster cell only. No calendar inference, departure or wait calculation."""
    t = minute(clock)
    column = 'Sun/PH' if day in ('Sun', 'PH') else day
    window = poster['windows'].get(period, {}).get(column)
    if not window or not minute(window[0]) <= t <= minute(window[1]):
        return None
    rows = poster['bands'].get(period, {}).get(column) or []
    matches = [(lo, hi) for start, end, lo, hi in rows if minute(start) <= t <= minute(end)]
    return matches[0] if len(matches) == 1 else None


def display_stops(preview, links, coordinates):
    """Choose map positions only; this authorizes neither merging nor transfers."""
    codes = {'nus:' + row['nus_stop']: row['lta_stop'] for row in links if row['lta_stop']}
    result = []
    for stop in preview['stops']:
        code = codes.get(stop['id'])
        if code:
            point = coordinates[code]
            stop = dict(stop, lat=point['latitude'], lon=point['longitude'])
        position(stop)
        result.append(dict(stop, positionSource='lta:' + code if code else stop['id']))
    return result


def audit_lta(directory, links, stops):
    base = json.loads((directory / 'BusReference.json').read_bytes())
    geo = json.loads((directory / 'BusStopCoordinates.json').read_bytes())
    require(base['sourceID'] == geo['baseSourceID'], 'LTA generation mismatch')
    names = {s['code']: s['name'] for s in base['stops']}
    print('LTA generation:', base['sourceID'])
    for row in links:
        code = row['lta_stop']
        if not code:
            continue
        point = geo['coordinates'][code]
        stop = row['nus_stop']
        metres = distance(stops[stop], {'lat': point['latitude'], 'lon': point['longitude']})
        services = {c['route']['service'] for c in base['calls'] if c['stopCode'] == code}
        require(services, f'no calls at {code}')
        print(stop, code, names[code], f'{metres}m', ','.join(sorted(services)), row['review'])
    return base['sourceID'], geo['coordinates']


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--network', type=Path, default=NUS / 'network.json')
    parser.add_argument('--lta', type=Path, help='LTA release directory, or legacy Transit resources without a tag')
    parser.add_argument('--lta-tag', help='exact lta-v1-… release tag, required for release assets')
    parser.add_argument('--preview', type=Path, help='new output file (.json.gz)')
    args = parser.parse_args()
    network = json.loads(args.network.read_bytes())
    with LINKS.open(newline='') as f:
        links = list(csv.DictReader(f))
    preview = catalogue(network, links)
    routes = {r['service']: r for r in network['routes']}
    if args.lta_tag and not args.lta:
        parser.error('--lta-tag requires --lta')
    if args.lta:
        if args.lta_tag:
            meta, bus = load_release(args.lta, args.lta_tag)
            coords, associations = resolve_links(bus, links)
            source = args.lta_tag
            preview.update(ltaRoutingFingerprint=meta['busRoutingFingerprint'],
                           ltaAttribution=meta['attribution'], associations=associations)
            print(f'{source}: {len(associations)} candidate associations')
        else:
            source, coords = audit_lta(args.lta, links, {s['id']: s for s in network['stops']})
        preview['ltaSourceID'] = source
        preview['stops'] = display_stops(preview, links, coords)
    elif args.preview:
        parser.error('--preview requires --lta for canonical display coordinates')
    payload = canonical(preview)
    print('Browsing preview SHA256:' if args.lta else 'NUS-only validation SHA256:', hashlib.sha256(payload).hexdigest())
    if args.preview:
        with args.preview.open('xb') as out:
            out.write(gzip.compress(payload, mtime=0))
    # Schedule errors still fail review, but don't invalidate a separate browsing preview.
    for route in routes.values():
        windows(route)
    paths = sorted((NUS / 'headways').glob('*.json'))
    require({path.stem for path in paths} == set(routes), 'poster coverage')
    for path in paths:
        conflicts = audit_poster(json.loads(path.read_bytes()), routes[path.stem])
        print(path.stem, 'review flags:', sorted(conflicts))


if __name__ == '__main__':
    main()
