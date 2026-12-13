"""Compare NUSMods semester starts without selecting shuttle service periods."""
import datetime as dt
import difflib
import json
from pathlib import Path
import urllib.request

BASELINE = Path(__file__).resolve().parents[1] / 'providers/nus/academic-anchors.json'
URL = ('https://raw.githubusercontent.com/nusmodifications/nusmods/master/'
       'packages/nusmods-academic-calendar/academic-calendar.json')


def compare(starts, upstream, today):
    first = int(min(starts)[:4])
    # Require the upcoming AY by the July check, before August service changes.
    required = today.year if today.month >= 7 else today.year - 1
    years = set(starts) | {f'{required}/{required + 1}'}
    for key in upstream:
        year = int(key[:4])
        if key != f'{year}/{year + 1}':
            raise ValueError('Unexpected NUSMods academic year')
        if year >= first:
            years.add(key)
    current = {}
    for key in sorted(years):
        year = int(key[:4])
        if key not in upstream:
            raise ValueError(f'Missing academic year {key}; check rollover')
        semesters = upstream[key]
        if set(semesters) != {'1', '2', '3', '4'}:
            raise ValueError(f'Unexpected semesters for {key}')
        dates = [dt.date(*semesters[str(i)]['start']) for i in range(1, 5)]
        if (dates != sorted(set(dates)) or any(d.weekday() != 0 for d in dates)
                or [d.year for d in dates] != [year] + [year + 1] * 3):
            raise ValueError(f'Review semester start dates for {key}')
        current[key] = [d.isoformat() for d in dates]
    return current


def main():
    starts = json.loads(BASELINE.read_bytes())['starts']
    with urllib.request.urlopen(URL, timeout=20) as response:
        upstream = json.loads(response.read(256 * 1024))
    today = dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date()
    current = compare(starts, upstream, today)
    if current != starts:
        before, after = [json.dumps(data, indent=2, sort_keys=True).splitlines() for data in (starts, current)]
        print('\n'.join(difflib.unified_diff(before, after, 'baseline', 'NUSMods', lineterm='')))
        raise SystemExit('Academic dates changed. Review before updating academic-anchors.json.')
    print(f'NUSMods dates unchanged through AY {max(current)}. No shuttle periods inferred.')


if __name__ == '__main__':
    main()
