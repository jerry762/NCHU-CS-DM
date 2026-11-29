"""Collect CODiS daily monthly reports, nearest qualified stations first.
Internal CODiS web endpoint; not a guaranteed public API contract.
"""
import argparse
import csv
import json
import time
from pathlib import Path

import pandas as pd
import requests
import validate_weather as qc

ROOT = Path(__file__).resolve().parents[2]
BASE = 'https://codis.cwa.gov.tw'
TYPES = {'署屬有人站': 'cwb', '自動氣象站': 'auto_C0', '農業站': 'agr'}
FIELDS = {'Temperature': ('AirTemperature', 'Mean'),
          'RH': ('RelativeHumidity', 'Mean'),
          'Precp': ('Precipitation', 'Accumulation'),
          'WS': ('WindSpeed', 'Mean')}
MISSING = {'-9999', '-9999.0', '-9999.5', '9999', '9999.0', '-99', '-99.0', '-999', '-999.0'}


def payload(sid, station_type, month):
    start = f'{month}-01T00:00:00'
    end = f'{month}-{month.days_in_month:02d}T00:00:00'
    return {'date': start + '+08:00', 'type': 'report_month',
            'stn_ID': sid, 'stn_type': TYPES[station_type],
            'start': start, 'end': end, 'more': '', 'item': ''}


def parse_report(data, month):
    if not isinstance(data, dict) or str(data.get('code')) != '200':
        raise ValueError(f'Unexpected API response: {str(data)[:250]}')
    groups = data.get('data')
    if not isinstance(groups, list):
        raise ValueError('Missing data list')
    if len(groups) > 1:
        raise ValueError('Unexpected multiple station groups')
    rows = []
    seen = set()
    for group in groups:
        if not isinstance(group.get('dts'), list):
            raise ValueError('Missing dts observation list')
        for day in group['dts']:
            date = pd.Timestamp(day['DataDate'][:10])
            if date.to_period('M') != month or date in seen:
                raise ValueError(f'Unexpected or duplicate date: {date}')
            seen.add(date)
            row = [f'{date.day:02d}']
            for parent, key in FIELDS.values():
                obj = day.get(parent) or {}
                value = obj.get(key)
                row.append('' if value is None or str(value).strip() in MISSING else value)
            rows.append(row)
    return sorted(rows, key=lambda row: row[0])


def write_report(path, rows):
    temp = path.with_suffix('.csv.tmp')
    with temp.open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['觀測時間(day)', '氣溫(℃)', '相對溼度(%)', '降水量(mm)', '風速(m/s)'])
        writer.writerow(['ObsTime', *FIELDS])
        writer.writerows(rows)
    temp.replace(path)


def fetch_month(session, sid, station_type, month, delay, retries):
    folder = ROOT / 'data/raw/weather'
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f'{sid}-{month}.csv'
    if path.exists():
        qc.read_month(path, month, list(FIELDS))  # reject corrupt existing CSV
        print(f'[SKIP] {sid} {month}', flush=True)
        return
    archive = folder / 'api_json'
    archive.mkdir(exist_ok=True)
    raw_path = archive / f'{sid}-{month}.json'
    for attempt in range(retries + 1):
        try:
            # Recover from interruption between JSON and CSV writes.
            if raw_path.exists():
                data = json.loads(raw_path.read_text(encoding='utf-8'))
            else:
                time.sleep(delay)
                response = session.post(BASE + '/api/station?', data=payload(sid, station_type, month), timeout=(10, 45))
                if response.status_code in (401, 403, 429):
                    raise PermissionError(f'HTTP {response.status_code}; stop and respect CODiS access/rate limits. Retry-After={response.headers.get("Retry-After", "not specified")}')
                response.raise_for_status()
                data = response.json()
            rows = parse_report(data, month)
            tmp = raw_path.with_suffix('.json.tmp')
            tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
            tmp.replace(raw_path)
            write_report(path, rows)
            print(f'[OK] {sid} {month}: {len(rows)} daily records', flush=True)
            return
        except PermissionError:
            raise
        except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError) as exc:
            if attempt == retries:
                raise RuntimeError(f'{sid} {month}: download/parse failed; quality remains pending') from exc
            print(f'[RETRY] {sid} {month}: {exc}', flush=True)
            time.sleep(max(delay, 2 ** attempt))


def next_candidates(validated):
    """First pending candidate per AQ station, only after nearer ones fail."""
    rows = []
    for _, group in validated.groupby('aq_station_id', sort=False):
        for row in group.sort_values('rank').itertuples(index=False):
            if row.quality_status == 'pass':
                break
            if row.quality_status == 'pending':
                rows.append((row.weather_station_id, row.weather_station_type))
                break
            if row.quality_status not in ('fail', 'out_of_range'):
                raise ValueError(f'Unknown quality status {row.quality_status}')
    return list(dict.fromkeys(rows))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--plan', action='store_true', help='Show initial rank-1 download plan; no HTTP')
    p.add_argument('--rank1-only', action='store_true', help='Download only initial rank-1 stations')
    p.add_argument('--station-id', help='Test a single candidate station; requires --month')
    p.add_argument('--month', help='Test one month, YYYY-MM; requires --station-id')
    p.add_argument('--delay', type=float, default=2.0, help='Seconds before each request (minimum 2)')
    p.add_argument('--retries', type=int, default=2)
    args = p.parse_args()
    if args.delay < 2 or args.retries < 0 or bool(args.station_id) != bool(args.month):
        p.error('delay must be >= 2; retries >= 0; --station-id and --month must be used together')
    cfg = json.loads((ROOT / 'config/preprocessing.json').read_text(encoding='utf-8'))
    out = ROOT / 'data/interim'
    candidates = pd.read_csv(out / 'station_candidates.csv', dtype={'aq_station_id': str, 'weather_station_id': str})
    months = pd.period_range(cfg['start_date'], cfg['end_date'], freq='M')
    rank1 = candidates.loc[(candidates['rank'] == 1) & candidates['within_distance_limit'], ['weather_station_id', 'weather_station_type']]
    first = list(rank1.drop_duplicates().itertuples(index=False, name=None))
    if args.station_id:
        subset = candidates.loc[candidates['weather_station_id'] == args.station_id, 'weather_station_type'].unique()
        if len(subset) != 1:
            p.error('station ID not uniquely defined in candidates')
        month = pd.Period(args.month, freq='M')
        if month not in months:
            p.error('month outside configured study period')
        first, months = [(args.station_id, subset[0])], [month]
    print(f'Initial plan: {len(first)} stations x {len(months)} months = {len(first)*len(months)} monthly reports')
    for sid, kind in first:
        print(f'  {sid} ({kind})')
    if args.plan:
        return 0
    with requests.Session() as session:
        session.headers.update({'User-Agent': 'DM-Final-Project/1.0 (academic weather data collection)', 'Referer': BASE + '/StationData', 'Origin': BASE})
        session.get(BASE + '/StationData', timeout=(10, 30)).raise_for_status()
        queue = first
        while queue:
            for sid, kind in queue:
                for month in months:
                    fetch_month(session, sid, kind, month, args.delay, args.retries)
            if args.station_id:
                return 0
            qc.main()
            if args.rank1_only:
                return 0
            if (out / 'station_mapping.csv').exists():
                print('All AQ stations resolved.')
                return 0
            validated = pd.read_csv(out / 'station_candidates_validated.csv', dtype={'aq_station_id': str, 'weather_station_id': str})
            upcoming = next_candidates(validated)
            if upcoming == queue:
                raise RuntimeError('No progress; inspect quality report and existing files.')
            queue = upcoming
        print('No eligible candidates remain. Inspect weather_quality_report.csv; no final mapping.')
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
