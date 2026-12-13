"""Project an authorised static export into reviewable input. No network or session data."""
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path


def require(condition, message):
    if not condition:
        raise ValueError(message)


def canonical(value):
    return (json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False,
                       allow_nan=False) + '\n').encode()


def normalize(data, observed):
    require(set(data) == {'stops', 'visits', 'patterns', 'hours'}, 'unexpected export fields')
    require(data['patterns'].keys() == data['hours'].keys(), 'pattern/hour coverage')
    stops = sorted([{'id': s['name'], 'name': s['caption'], 'short': s['ShortName'],
                     'lat': s['latitude'], 'lon': s['longitude']} for s in data['stops']],
                   key=lambda s: s['id'])
    visits = {(v['routeid'], v['busstopcode']): (v['latitude'], v['longitude'])
              for v in data['visits']}
    require(len(visits) == len(data['visits']), 'duplicate pickup identity')
    routes = []
    for service, calls in sorted(data['patterns'].items()):
        require(len(calls) >= 2, f'{service}: missing pattern')
        route_id = calls[0]['routeid']
        rows = []
        for call in calls:
            code = call['busstopcode']
            require(call['routeid'] == route_id and visits.pop((route_id, code), None) ==
                    (call['lat'], call['lng']), f'{service}: pickup mismatch at {code}')
            rows.append({'code': code, 'sourceSeq': call['seq'], 'lat': call['lat'], 'lon': call['lng']})
        windows = []
        for row in data['hours'][service]:
            require(row['Route'] == service, 'wrong service hours')
            dates = [dt.date.fromisoformat(v.strip()).isoformat() for v in (row['Dates'] or '').split(',') if v.strip()]
            if row['DayType'] == 'Special Day':
                require(dates, 'missing exception dates')
                dates = [d for d in dates if d >= observed]
                if not dates:
                    continue
            windows.append({'period': row['ScheduleType'], 'day': row['DayType'], 'dates': dates,
                            'first': row['FirstTime'], 'last': row['LastTime']})
        routes.append({'service': service, 'routeId': route_id, 'calls': rows, 'windows': windows})
    require(not visits, 'unmapped pickup visits')
    return {'observed': observed, 'source': 'https://inetapps.nus.edu.sg/univus/web/api/esb',
            'inputSHA256': hashlib.sha256(canonical(data)).hexdigest(), 'stops': stops, 'routes': routes}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('export', type=Path)
    parser.add_argument('--observed', type=dt.date.fromisoformat, required=True)
    args = parser.parse_args()
    result = normalize(json.loads(args.export.read_bytes()), args.observed.isoformat())
    print(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False))
