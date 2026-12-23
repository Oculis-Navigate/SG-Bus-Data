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


# Reviewed display joins, not pedestrian transfers. Exact identities and per-pair
# displacement bounds prevent unrelated opposite-side pins inheriting an exception.
OFFSETS = {'nie-2': ('27219', 110), 'spms': ('27241', 105),
           'hall-11': ('27199', 150), 'adm': ('27061', 75)}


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


def validate_grey(days):
    require(isinstance(days, list) and 0 < len(days) <= 366, 'missing or oversized Grey calendar')
    previous = 0
    for date, start, end in days:
        require(all(type(x) is int for x in (date, start, end)) and previous < date and
                20000101 <= date <= 21991231 and 0 <= start < end <= 1440, 'invalid Grey window')
        datetime.datetime.strptime(str(date), '%Y%m%d')
        previous = date
    return days


def grey_calendar(source):
    def minute(value):
        require(re.fullmatch(r'[0-9]{2}:[0-9]{2}', value), 'Grey clock')
        return clock(value.replace(':', ''))

    result = {}
    for dates, start, end in source['windows']:
        for token in dates.split(','):
            day = token.strip()
            require(re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', day) and day not in result, 'duplicate or invalid Grey date')
            result[day] = [int(day.replace('-', '')), minute(start), 1440 if end == '24:00' else minute(end)]
    require(sorted(source['dates']) == sorted(result), 'Grey calendar sources disagree')
    return validate_grey(sorted(result.values()))


def label(text):
    base = text.split('(')[0].strip().replace('Opp.', 'Opp')
    return {'Opp Yunnan Garden': 'Opp Yunnan Gdn', 'Lee Wee Nam Library': 'Lee Wee Nam Lib'}.get(base, base)


def validate_hours(colour, first, bands):
    expected = {'Green': {'weekday'}, 'Brown': {'saturday', 'holiday'}}.get(colour, set(DAYS.values()))
    require(set(bands) == expected, 'day coverage')
    for rows in bands.values():
        require(rows, 'missing hours')
        previous = None
        for a, b, low, high in rows:
            require(all(type(v) is int for v in (a, b, low, high)) and
                    0 <= a < b <= 1440 and (previous is None or previous == a) and
                    1 <= low <= high <= 120, 'invalid band')
            previous = b
    # The first-run table covers weekdays, except Brown's weekend service.
    primary = bands['saturday' if colour == 'Brown' else 'weekday']
    require(first and all(type(t) is int and 0 <= t < 1440 for t in first) and
            first == sorted(first) and first[0] == primary[0][0] and first[-1] <= primary[-1][1], 'invalid first run')


def parse_bands(windows, headways):
    spans = windows.splitlines()
    require(spans and len(spans) == len(headways.splitlines()), 'unpaired frequency')
    rows = []
    for span, freq in zip(spans, headways.splitlines()):
        opening, closing = (x.strip() for x in span.split('-'))
        a, b = clock(opening), 1440 if closing == '2400' else clock(closing)
        numbers = [int(x) for x in freq.split('-')]
        require(1 <= len(numbers) <= 2 and 1 <= numbers[0] <= numbers[-1] <= 120, 'frequency')
        require(a < b and (not rows or rows[-1][1] == a), 'schedule gap/overlap')
        rows.append([a, b, numbers[0], numbers[-1]])
    return rows


def schedule(colour, tables, names, adjusted=None):
    if colour == 'Grey':
        return [], {}
    calls, times = tables[colour.lower()]
    if colour in ('Green', 'Brown'):
        names = names + [names[0]]  # alighting-only Pioneer return, not another pickup
    require([label(row[0]) for row in calls[1:]] == names, f'{colour}: stop order changed')
    first = [clock(row[1].removesuffix('hr')) for row in calls[1:]]
    result = {}
    for day, windows, headways in times[1:]:
        label_key = ' '.join(day.split())
        key = DAYS[label_key] if adjusted is None else label_key
        require(key not in result, 'duplicate day')
        result[key] = parse_bands(windows, headways)
    if adjusted is not None:
        require(result == adjusted, f'{colour}: dated hours or frequencies changed')
    else:
        validate_hours(colour, first, result)
    return first, result


def adjustments():
    change = json.loads((NTU/'adjustments.json').read_bytes())
    overrides = {}
    for group in change['groups']:
        routes = group['routes']
        require(routes and set(routes) <= set(SIZES)-{'Grey'}, 'invalid dated routes')
        for rows in routes.values():
            require(rows and all(len(row) == 4 and all(type(v) is int for v in row) and
                    0 <= row[0] < row[1] <= 1440 and 1 <= row[2] <= row[3] <= 120 for row in rows)
                    and all(a[1] == b[0] for a, b in zip(rows, rows[1:])), 'invalid dated bands')
        for day in group['dates']:
            require(type(day) is int and len(str(day)) == 8 and str(day) not in overrides, 'duplicate dated service')
            datetime.datetime.strptime(str(day), '%Y%m%d')
            # A listed Campus Weekend Rider replaces Green, even on a Thursday.
            overrides[str(day)] = {**routes, **({'Green': []} if 'Brown' in routes else {})}
    return change, overrides


def verify_calendar(snapshot, reviewed, today):
    grey = snapshot['grey']
    existing = validate_grey(json.loads((NTU/'grey.json').read_bytes()))
    if grey.get('dormant') is True:
        require(grey['windows'] == grey['dates'] == [] and existing[-1][0] < today,
                'Grey calendar empty while service is pending or sources disagree')
    else:
        days = grey_calendar(grey)
        if days != existing:
            print('Proposed Singapore dates and minute ranges:', json.dumps(days))
            raise ValueError('Grey service changed; review providers/ntu/grey.json')
    change, _ = adjustments()
    colours = set(SIZES)-{'Grey'}
    require(snapshot['heading'] == change['heading'] and
            snapshot['periods'] == {c.lower(): '' if c == 'Brown' else change['weekdayPeriod'] for c in colours}
            and set(snapshot['tables']) == {c.lower() for c in colours}, 'review dated schedule scope')
    for c in sorted(colours):
        expected = {g['label']:g['routes'][c] for g in change['groups'] if c in g['routes']}
        route = reviewed['routes'][c]
        first, _ = schedule(c, snapshot['tables'], [reviewed['stops'][i]['name'] for i in route['stops']], expected)
        require(first == route['first'], f'{c}: first run changed')


def import_source(snapshot, reviewed=None):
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
        if reviewed is None:
            first, bands = schedule(colour, snapshot['tables'], names)
        else:
            # Temporary tables are verified independently. Don't persist vacation
            # headways as recurring weekday or public-holiday service.
            first, bands = (reviewed['routes'][colour][k] for k in ('first','bands'))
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
        require(len(first) == len(ids) + int(colour in ('Green','Brown')), 'invalid first run length')
        validate_hours(colour, first, bands)


def build(source, directory=None):
    lookup = identities()
    validate(source, lookup)
    links = {r['id']:r['lta'] for r in lookup.values() if r['review'] in ('display', 'offset')}
    require({r['id']:r['lta'] for r in lookup.values() if r['review']=='offset'} ==
            {key:pair[0] for key,pair in OFFSETS.items()}, 'review offset associations')
    separate = {r['id']:r['lta'] for r in lookup.values() if r['review']=='separate'}
    require(separate == {'lwn':'27211'} and '27211' not in links.values(), 'library boarding points')
    grey = validate_grey(json.loads((NTU/'grey.json').read_bytes()))
    require(len(set(links.values())) == len(links), 'duplicate public association')
    if directory:
        _, lta = load_release(directory, TAG)
        positions = {s['BusStopCode']:[s['Latitude'],s['Longitude']] for s in lta['stops']}
        served = {c['BusStopCode'] for c in lta['calls']}
        names = {s['BusStopCode']:s['Description'] for s in lta['stops']}
        for key, code in {**links, **separate}.items():
            s = source['stops'][key]
            limit = OFFSETS[key][1] if key in OFFSETS else 60 if key in separate else 40
            if key in OFFSETS or key in separate:
                require(names.get(code) == s['name'], 'review public name')
            require(code in served and math.dist(positions[code],[s['lat'],s['lon']])*111200 < limit, 'public stop moved')
    calendar = json.loads((ROOT/'calendars/singapore.json').read_bytes())
    holidays = {}
    for year, values in calendar.items():
        dates = values['dates'] + values['observed']
        require(len(set(dates)) == len(dates) >= 11 and all(datetime.datetime.strptime(str(d),'%Y%m%d').year == int(year) for d in dates), 'holiday calendar')
        holidays[year] = sorted(dates)
    _, overrides = adjustments()
    data = canonical(dict(schema=2, provider='NTU', ltaTag=TAG, links=links, holidays=holidays, grey=grey, separate=separate, datedBands=overrides,
                          attribution='NTU Singapore: NTU Omnibus and Campus Bus Shuttle; MOM Singapore public holidays; LTA DataMall stop identifiers (Singapore Open Data Licence 1.0)', **source))
    require(len(data) <= 262144, 'oversized pack')
    return data


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--source', type=Path, help='fresh projection from ntu_source.cjs')
    cli.add_argument('--calendar', type=Path, help='check Grey, notice and dated timetable projections')
    cli.add_argument('--lta', type=Path)
    cli.add_argument('--output', type=Path)
    args = cli.parse_args()
    reviewed = json.loads((NTU/'network.json').read_bytes())
    if args.calendar or args.source:
        projection = json.loads((args.source or args.calendar).read_bytes())
        from zoneinfo import ZoneInfo
        today = datetime.datetime.now(ZoneInfo('Asia/Singapore'))
        verify_calendar(projection, reviewed, int(today.strftime('%Y%m%d')))
        print('Verified NTU adjusted bands and Grey service calendar')
    if args.source:
        candidate = import_source(projection, reviewed)
        validate(candidate, identities())
        if candidate != reviewed:
            raise SystemExit('NTU source changed; review before replacing the snapshot')
    if args.output:
        require(args.lta, 'pinned LTA release required')
        data = build(reviewed, args.lta)
        with args.output.open('xb') as f:
            f.write(data)
