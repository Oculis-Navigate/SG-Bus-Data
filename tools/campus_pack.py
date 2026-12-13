"""Build deterministic NUS inputs for Oculis. No live calls during builds."""
import argparse
import datetime as dt
import hashlib
import json
import re
import statistics
import urllib.request
import csv
from pathlib import Path
from tools.nus import NUS, LINKS, catalogue, audit_poster, minute, distance
from tools.import_nus import canonical, require

HOLIDAYS = NUS.parents[1] / 'calendars/singapore.json'


def holidays(year):
    url = ('https://www.mom.gov.sg/-/media/mom/documents/employment-practices/'
           f'public-holidays/public-holidays-sg-{year}.ics')
    with urllib.request.urlopen(url, timeout=20) as response:
        body = response.read(65537)
    require(len(body) <= 65536, 'oversized calendar')
    text = body.decode('utf-8-sig').replace('\r\n', '\n')
    dates = re.findall(r'^DTSTART;VALUE=DATE:(\d{8})$', text, re.M)
    require(len(set(dates)) == len(dates) == text.count('BEGIN:VEVENT') == text.count('END:VEVENT')
            and 11 <= len(dates) <= 20 and 'END:VCALENDAR' in text and 'CANCELLED' not in text, 'review MOM format')
    observed = []
    for s in dates:
        day = dt.datetime.strptime(s, '%Y%m%d').date()
        require(day.year == year, 'wrong calendar year')
        if day.weekday() == 6:
            observed.append((day + dt.timedelta(days=1)).strftime('%Y%m%d'))
    require(not set(observed).intersection(dates), 'review overlapping observances')
    return dict(source=url, dates=sorted(map(int, dates)), observed=sorted(map(int, observed)))


def periods(starts):
    result = []
    for row in starts.values():
        for start in row[:2]:
            first = dt.date.fromisoformat(start)
            # Last exam Saturday; vacation begins on Sunday. Week 0 is vacation.
            result.append([int(x.strftime('%Y%m%d')) for x in (first, first + dt.timedelta(days=117))])
    return sorted(result)


def calibration(network, distances, usable=None):
    # Fit one generic travel prior, not a timetable or a claim of road distance.
    # Use medians of repeated non-terminal passages, never a single GPS fix.
    samples = {}
    for path in sorted((NUS / 'running-times').glob('*.json')):
        record = json.loads(path.read_bytes())
        require(record['networkSHA256'] == hashlib.sha256((NUS / 'network.json').read_bytes()).hexdigest(), 'recheck route changes')
        for service, rows in record['samples'].items():
            for a,b,times in rows:
                require(all(type(t) is int and 10 <= t <= 420 for t in times), 'invalid duration')
                samples.setdefault((service,a,b), []).extend(times)
    ratios = []
    for r in network['routes']:
        for i,(a,b) in enumerate(zip(r['calls'][1:-1],r['calls'][2:-1]),1):
            times = samples.get((r['service'],a['code'],b['code']), [])
            if len(times) >= 2 and (usable is None or usable[r['service']][i]):
                ratios.append(statistics.median(times) / distances[r['service']][i])
    require(len(ratios) >= 10, 'insufficient campus calibration')
    return statistics.median(ratios), samples


def spread(weights, seconds):
    cuts = [round(seconds*sum(weights[:i])/sum(weights)) for i in range(len(weights)+1)]
    return [b-a for a,b in zip(cuts,cuts[1:])]


def build(geometry=None):
    # Normal releases always load the reviewed source. Preview overrides still
    # have to pass the same network, direction and projection checks.
    if geometry is None:
        geometry = json.loads((NUS/'geometry.json').read_bytes())
    network = json.loads((NUS/'network.json').read_bytes())
    with LINKS.open() as f:
        links = list(csv.DictReader(f))
    view = catalogue(network, links)
    anchors = json.loads((NUS/'academic-anchors.json').read_bytes())['starts']
    terms = periods(anchors)
    last = max(dt.date.fromisoformat(d[3]) for d in anchors.values()) + dt.timedelta(days=41)
    calendar = json.loads(HOLIDAYS.read_bytes())
    result = dict(schema=1, terms=terms, validThrough=int(last.strftime('%Y%m%d')),
                  holidays=calendar, stops=network['stops'], routes={},
                  links={r['nus_stop']:r['lta_stop'] for r in links if r['lta_stop']},
                  basis='Modelled campus intervals, not measured road times', observed=network['observed'])
    distances={r['service']:[distance(a,b) for a,b in zip(r['calls'],r['calls'][1:])] for r in network['routes']}
    scale, samples = calibration(network,distances)
    weights_by_service = {k:[max(35,round(m*scale)) for m in metres] for k,metres in distances.items()}
    from tools.nus_geometry import verify
    verify(geometry,network)
    result['geometrySourceSHA256']=geometry['sourceSHA256']
    road,usable={},{}
    for name,line in geometry['routes'].items():
        # Unresolved repeated passes are display-only. Never calibrate
        # road speeds from chord lengths, or use a guessed loop occurrence.
        mm=line['chainMM']
        road[name]=[(b-a)/1000 for a,b in zip(mm,mm[1:])]
        usable[name]=[not set(line['codes'][i:i+2]).intersection(line['review']) for i in range(len(mm)-1)]
    road_scale,_=calibration(network,road,usable)
    for name,metres in road.items():
        for i,m in enumerate(metres):
            if usable[name][i]:
                weights_by_service[name][i]=max(35,round(m*road_scale))
    for route in network['routes']:
        name = route['service']
        poster = json.loads((NUS/'headways'/f'{name}.json').read_bytes())
        audit_poster(poster,route)
        visits = view['patterns'][name]
        weights = weights_by_service[name]
        # Shrink sparse same-pattern observations toward two equivalent prior
        # passes. Do not pool different roads or learn terminal layovers.
        for i in range(1,len(weights)-1):
            pair = (name, visits[i]['code'], visits[i+1]['code'])
            times = samples.get(pair, [])
            if len(times)>=2:
                weights[i] = round((2*weights[i]+len(times)*statistics.median(times))/(2+len(times)))
        if name == 'K':
            kv = next(i for i,c in enumerate(visits) if c['code']=='KV')
            weights[:kv] = spread(weights[:kv], 16*60)
        windows, exact = {}, {}
        for period,days in poster['windows'].items():
            for day,window in days.items():
                if not window:
                    continue
                key = period+'/'+day
                if name == 'P':
                    exact[key] = []
                    for trip in poster['trips'][period]:
                        a,b,c,d = [minute(t)*60 for t in trip]
                        runs = spread(weights[:2],b-a)+spread(weights[2:],d-c)
                        exact[key].append([a,b,c,d]+runs)
                elif 'departures' in poster:
                    table = poster['departures'][poster['origin']]
                    times = table.get(day,table.get('Mon-Sat',[]))
                    if day == 'Mon-Fri':
                        times = times + table.get('Mon-Fri extra',[])
                    exact[key] = [[minute(t)*60] for t in times]
                else:
                    rows = poster['bands'][period][day]
                    start = max([minute(window[0])] + [minute(w['first']) for w in route['windows']
                                if w['period']==period and w['day'] in day.split('/')])
                    # Remove ambiguous minutes at both boundaries, never bridge gaps.
                    windows[key] = [[max(start,minute(a),minute(rows[i-1][1])+1 if i else 0)*60,
                                     min(minute(b),minute(rows[i+1][0])-1 if i+1<len(rows) else 1440)*60,
                                     low,high] for i,(a,b,low,high) in enumerate(rows)]
        result['routes'][name] = dict(stops=[v['stop'][4:] for v in visits], codes=[v['code'] for v in visits],
            seconds=weights, bands=windows, departures=exact, effective={k:int(v.replace('-','')) for k,v in poster.get('effectiveFrom',{}).items()})
        line=geometry['routes'][name]
        result['routes'][name]['shape']={key:line[key] for key in ['pointsE7','chainMM','review']}
    return canonical(result)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check-mom',action='store_true')
    parser.add_argument('--output',type=Path)
    parser.add_argument('--geometry-candidate',type=Path,help='Local preview only. Never part of automatic releases.')
    args = parser.parse_args()
    if args.check_mom:
        reviewed=json.loads(HOLIDAYS.read_bytes())
        year=(dt.datetime.now(dt.timezone.utc)+dt.timedelta(hours=8)).year
        for y in (year,year+1):
            try:
                candidate=holidays(y)
            except urllib.error.HTTPError as exc:
                if exc.code==404 and y>year and str(y) not in reviewed:
                    print('Awaiting MOM publication',y)
                    continue
                raise
            require(candidate==reviewed.get(str(y)),f'Review MOM {y}: {candidate}')
    if args.output:
        data=build(json.loads(args.geometry_candidate.read_bytes()) if args.geometry_candidate else None)
        with args.output.open('xb') as f:
            f.write(data)
        prefix='local-preview-' if args.geometry_candidate else 'nus-v1-'
        print(prefix+hashlib.sha256(data).hexdigest())
