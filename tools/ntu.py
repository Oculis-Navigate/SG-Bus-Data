"""NTU Bus-only static importer. Publishing uses reviewed local inputs, never a live scrape."""
import argparse
import csv
import datetime
import json
import math
import re
from pathlib import Path

from tools.import_nus import canonical, require
from tools.nus_lta import load_release

ROOT = Path(__file__).resolve().parents[1]
NTU = ROOT / 'providers/ntu'
TAG = 'lta-v1-c6f2143c912b4cf1341025b37ad6eb7846b745699ea18d215c4a81b4598f1438'
DAYS = {'Mon - Fri': 'weekday', 'Sat': 'saturday', 'Sun & Pub Holidays': 'holiday'}
SIZES = {'Blue': 13, 'Red': 13, 'Green': 8, 'Brown': 13, 'Grey': 10}


def identities():
    with (ROOT / 'interchanges/ntu-lta.csv').open(newline='') as stream:
        rows = list(csv.DictReader(stream))
    result = {row['provider']: row for row in rows}
    require(len(result) == len(rows) == len({r['id'] for r in rows}), 'duplicate stop')
    for row in rows:
        require(re.fullmatch('[a-z0-9-]+', row['id']), 'bad stable ID')
        require(row['review'] in (('display', 'offset', 'separate') if row['lta'] else ('standalone', 'seasonal')), 'review status')
    return result


def clock(text):
    require(re.fullmatch(r'(?:[01][0-9]|2[0-3])[0-5][0-9]', text), 'clock')
    return int(text[:2]) * 60 + int(text[2:])


def label(text):
    base = text.split('(')[0].strip().replace('Opp.', 'Opp')
    return {'Opp Yunnan Garden': 'Opp Yunnan Gdn', 'Lee Wee Nam Library': 'Lee Wee Nam Lib'}.get(base, base)


def schedule(colour, tables, names):
    if colour == 'Grey':
        return [], {}
    calls, times = tables[colour.lower()]
    if colour in ('Green', 'Brown'):
        names = names + [names[0]]  # alighting-only Pioneer return, not another pickup
    require([label(row[0]) for row in calls[1:]] == names, f'{colour}: stop order changed')
    first = [clock(row[1].removesuffix('hr')) for row in calls[1:]]
    require(first == sorted(first) and first[0] == 450, 'first run')
    result = {}
    for day, windows, headways in times[1:]:
        key = DAYS[' '.join(day.split())]
        require(key not in result, 'duplicate day')
        spans = windows.splitlines()
        require(len(spans) == len(headways.splitlines()), 'unpaired frequency')
        rows = []
        for span, freq in zip(spans, headways.splitlines()):
            a, b = [clock(x.strip()) for x in span.split('-')]
            numbers = [int(x) for x in freq.split('-')]
            require(1 <= len(numbers) <= 2 and 1 <= numbers[0] <= numbers[-1] <= 120, 'frequency')
            require(a < b and (not rows or rows[-1][1] == a), 'schedule gap/overlap')
            rows.append([a, b, numbers[0], numbers[-1]])
        require(rows and rows[-1][1] == 1380, 'review end time')
        result[key] = rows
    expected = {'Green': {'weekday'}, 'Brown': {'saturday', 'holiday'}}.get(colour, set(DAYS.values()))
    require(set(result) == expected, 'day coverage')
    return first, result


def import_source(snapshot):
    lookup = identities()
    stops, routes = {}, {}
    require(set(snapshot['routes']) == set(SIZES) and set(snapshot['tables']) == {'blue','red','green','brown'}, 'route coverage')
    for colour in SIZES:
        route = snapshot['routes'][colour]
        names, ids = [], []
        for code, name, lat, lon in route['stops']:
            require(name == code and name in lookup, f'{colour}: review labels')
            key = lookup[name]['id']
            stop = stops.setdefault(key, dict(name=name, lat=lat, lon=lon))
            require(math.dist([lat, lon], [stop['lat'], stop['lon']]) * 111200 < 20, 'diverging stop coordinates')
            names.append(name)
            ids.append(key)
        first, bands = schedule(colour, snapshot['tables'], names)
        routes[colour] = dict(stops=ids, first=first, bands=bands, pointsE6=route['points'])
    return dict(stops=stops, routes=routes)


def validate(source, lookup):
    stops, routes = source['stops'], source['routes']
    require(set(routes) == set(SIZES), 'unknown route')
    require({r['id']: r['provider'] for r in lookup.values()} == {k: v['name'] for k,v in stops.items()}, 'stop inventory')
    require(set(stops) == {s for r in routes.values() for s in r['stops']}, 'unused stop')
    for colour, route in routes.items():
        ids, points = route['stops'], route['pointsE6']
        require(len(set(ids)) == len(ids) == SIZES[colour], 'pickup inventory')
        require(100 <= len(points) <= 3000 and all(type(x) is int and type(y) is int and
                1330000 < x < 1365000 and 103660000 < y < 103710000 for x,y in points), 'road points')
        require(all(math.dist(a,b) <= 450 for a,b in zip(points, points[1:])), 'line discontinuity')
        # Project forward only: Green passes some stops on the other side before serving them.
        cursor = 0
        for i, key in enumerate(ids):
            s = stops[key]
            anchor = [s['lat'] * 1e6, s['lon'] * 1e6]
            end = len(points) if i else 20
            miss, index = min((math.dist(points[j], anchor), j) for j in range(cursor, end))
            require(miss < 360, f'{colour}: off-line stop {key}')
            cursor = index + 1
        first, bands = route['first'], route['bands']
        if colour == 'Grey':
            require(not first and not bands, 'Grey requires explicit review')
            continue
        require(len(first) == len(ids) + int(colour in ('Green','Brown')) and first[0] == 450 and
                all(type(t) is int and 450 <= t <= 540 for t in first) and first == sorted(first), 'invalid first run')
        expected = {'Green': {'weekday'}, 'Brown': {'saturday','holiday'}}.get(colour, set(DAYS.values()))
        require(set(bands) == expected, 'day coverage')
        for day, rows in bands.items():
            start = 480 if colour in ('Red','Blue') and day != 'weekday' else 450
            for a,b,low,high in rows:
                require(all(type(v) is int for v in (a,b,low,high)) and start == a < b and 1 <= low <= high <= 120, 'invalid band')
                start = b
            require(start == 1380, 'incomplete day')


def build(source, directory=None):
    lookup = identities()
    validate(source, lookup)
    links = {r['id']:r['lta'] for r in lookup.values() if r['review']=='display'}
    require(len(set(links.values())) == len(links), 'duplicate public association')
    if directory:
        _, lta = load_release(directory, TAG)
        positions = {s['BusStopCode']:[s['Latitude'],s['Longitude']] for s in lta['stops']}
        served = {c['BusStopCode'] for c in lta['calls']}
        for key, code in links.items():
            s = source['stops'][key]
            require(code in served and math.dist(positions[code],[s['lat'],s['lon']])*111200 < 40, 'public stop moved')
    calendar = json.loads((ROOT/'calendars/singapore.json').read_bytes())
    holidays = {}
    for year, values in calendar.items():
        dates = values['dates'] + values['observed']
        require(len(set(dates)) == len(dates) >= 11 and all(datetime.datetime.strptime(str(d),'%Y%m%d').year == int(year) for d in dates), 'holiday calendar')
        holidays[year] = sorted(dates)
    data = canonical(dict(schema=1, provider='NTU', ltaTag=TAG, links=links, holidays=holidays,
                          attribution='NTU Singapore: NTU Omnibus and Campus Bus Shuttle; MOM Singapore public holidays; LTA DataMall stop identifiers (Singapore Open Data Licence 1.0)', **source))
    require(len(data) <= 262144, 'oversized pack')
    return data


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--source', type=Path, help='fresh projection from ntu_source.cjs')
    cli.add_argument('--lta', type=Path)
    cli.add_argument('--output', type=Path)
    args = cli.parse_args()
    reviewed = json.loads((NTU/'network.json').read_bytes())
    if args.source:
        candidate = import_source(json.loads(args.source.read_bytes()))
        validate(candidate, identities())
        if candidate != reviewed:
            raise SystemExit('NTU source changed; review before replacing the snapshot')
    if args.output:
        require(args.lta, 'pinned LTA release required')
        data = build(reviewed, args.lta)
        with args.output.open('xb') as f:
            f.write(data)
