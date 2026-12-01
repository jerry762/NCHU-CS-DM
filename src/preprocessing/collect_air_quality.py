"""Download monthly AQX_P_322 archives and audit Taichung station-day coverage."""
import argparse
import calendar
import csv
import hashlib
import json
import math
import os
import sys
import time
import zipfile
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

import requests
from station_selection import selected_ids

ROOT = Path(__file__).resolve().parents[2]
API = 'https://data.moenv.gov.tw/api/v2/aqx_p_322'
FIELDS = {'siteid', 'sitename', 'county', 'itemid', 'itemname',
          'itemengname', 'itemunit', 'monitordate', 'concentration'}
PAGE_SIZE = 1000


def load_json(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def months_between(start, end):
    y, m = start.year, start.month
    while (y, m) <= (end.year, end.month):
        yield f'{y:04d}-{m:02d}'
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def expected_dates(month, start, end):
    y, m = map(int, month.split('-'))
    first = max(start, date(y, m, 1))
    last = min(end, date(y, m, calendar.monthrange(y, m)[1]))
    return {first + timedelta(days=i) for i in range((last-first).days+1)}


def numeric(value):
    try:
        n = float(value)
        return n if math.isfinite(n) and n >= 0 else None
    except (TypeError, ValueError):
        return None


def audit(records, month, start, end, stations):
    if not isinstance(records, list) or not records:
        raise ValueError('Empty or invalid monthly record list')
    expected = expected_dates(month, start, end)
    observations = defaultdict(list)
    for raw in records:
        if not isinstance(raw, dict):
            raise ValueError('Non-object record')
        row = {k.lower(): v for k, v in raw.items()}
        if not FIELDS <= row.keys():
            raise ValueError('AQX_P_322 schema mismatch')
        dt = date.fromisoformat(str(row['monitordate']).strip())
        if dt.strftime('%Y-%m') != month:
            raise ValueError(f'Wrong archive month: {dt} (expected {month})')
        sid = str(row['siteid']).strip()
        if sid not in stations or dt not in expected:
            continue
        if str(row['itemid']).strip() != '33' or str(row['itemengname']).strip().upper() != 'PM2.5':
            raise ValueError(f'Unexpected pollutant for station {sid}')
        unit = str(row['itemunit']).strip().replace('µ','μ').replace('³','3')
        if unit != 'μg/m3':
            raise ValueError(f'Unexpected unit for station {sid}: {unit}')
        observations[sid, dt].append(row['concentration'])
    result = []
    for sid, name in stations.items():
        groups = [values for (s, _), values in observations.items() if s == sid]
        valid = 0
        for values in groups:
            nums = {numeric(v) for v in values}
            if len(nums) > 1:
                raise ValueError(f'Conflicting duplicates at station {sid}: {values}')
            valid += next(iter(nums)) is not None
        observed = len(groups)
        raw_count = sum(map(len, groups))
        result.append(dict(month=month, aq_station_id=sid, aq_station_name=name,
                           expected_days=len(expected), raw_rows=raw_count,
                           observed_days=observed, duplicate_rows=raw_count-observed,
                           missing_days=len(expected)-observed,
                           invalid_days=observed-valid, valid_days=valid,
                           completeness=valid/len(expected)))
    if not observations:
        raise ValueError('No target station observations; check archive and station IDs')
    return result


def unpack_page(payload):
    if isinstance(payload, list):
        return payload, None
    if not isinstance(payload, dict):
        raise ValueError('Unexpected API JSON type')
    if payload.get('success') is False or str(payload.get('success', '')).lower() == 'false':
        raise ValueError('API returned success=false')
    result = payload.get('result', payload)
    if not isinstance(result, dict) or not isinstance(result.get('records'), list):
        raise ValueError('API response missing result.records / records')
    total = result.get('total', payload.get('total'))
    return result['records'], int(total) if total is not None else None


def fetch_page(session, params, delay, retries):
    for attempt in range(retries + 1):
        try:
            time.sleep(delay)
            response = session.get(API, params=params, timeout=(10, 60))
        except requests.RequestException as exc:
            # Never print the exception URL: it contains the API key.
            if attempt == retries:
                raise RuntimeError(f'Network error: {type(exc).__name__}') from None
        else:
            status = response.status_code
            if status in (401, 403, 429):
                raise RuntimeError(f'HTTP {status}: check API key/quota; stopped')
            if status == 200:
                try:
                    return unpack_page(response.json())
                except (ValueError, TypeError):
                    raise RuntimeError('Invalid API JSON or API error; check key/archive') from None
            if status not in (408, 500, 502, 503, 504) or attempt == retries:
                raise RuntimeError(f'HTTP {status}: request failed')
        time.sleep(2 ** attempt)
    raise RuntimeError('Request failed')


def download_month(session, month, key, delay, retries):
    records, seen, total = [], set(), None
    for _ in range(200):
        page, reported_total = fetch_page(session, dict(format='json', year_month=month.replace('-', '_'),
                        limit=PAGE_SIZE, offset=len(records), api_key=key), delay, retries)
        for row in page:
            normalized = {k.lower(): v for k, v in row.items()}
            dt = date.fromisoformat(str(normalized.get("monitordate", "")).strip())
            if dt.strftime("%Y-%m") != month:
                raise ValueError(f"Wrong archive month: {dt} (expected {month}). "
                                 "API did not return requested month; use --import-archive with official monthly downloads.")
        if reported_total is not None:
            if total is not None and total != reported_total:
                raise ValueError('API total changed during pagination')
            total = reported_total
        if not page:
            if total is not None and len(records) != total:
                raise ValueError('API ended before reported total')
            return records
        fingerprint = hashlib.sha256(json.dumps(page, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        if fingerprint in seen:
            raise ValueError('Repeated page; API may ignore offset')
        seen.add(fingerprint)
        records.extend(page)
        if total is not None:
            if len(records) > total:
                raise ValueError('Received more records than reported total')
            if len(records) == total:
                return records
        # With no total, continue until an empty page, even if a page is short.
    raise ValueError('Pagination safety limit reached')


def atomic_json(path, data):
    tmp = path.with_suffix('.json.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    tmp.replace(path)


def write_report(path, rows):
    tmp = path.with_suffix('.csv.tmp')
    with tmp.open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(path)


def archive_payloads(source):
    """Read official JSON files or ZIP members without extracting paths."""
    if source.is_dir():
        for child in sorted(source.rglob('*')):
            if child.is_file() and child.suffix.lower() in {'.json', '.zip'}:
                yield from archive_payloads(child)
    elif source.suffix.lower() == '.zip':
        with zipfile.ZipFile(source) as z:
            for member in z.infolist():
                if not member.is_dir() and member.filename.lower().endswith('.json'):
                    yield f'{source.name}:{member.filename}', json.loads(z.read(member).decode('utf-8-sig'))
    elif source.suffix.lower() == '.json':
        yield source.name, load_json(source)
    else:
        raise ValueError('Expected a JSON file, ZIP file, or folder containing JSON/ZIP files')


def import_archives(source, folder, months, start, end, stations, force=False):
    found = set()
    for label, payload in archive_payloads(source):
        records, _ = unpack_page(payload)
        if not records:
            raise ValueError(f'Empty archive: {label}')
        actual = {date.fromisoformat(str({k.lower(): v for k, v in r.items()}['monitordate']).strip()).strftime('%Y-%m') for r in records}
        if len(actual) != 1:
            raise ValueError(f'Mixed months in {label}: {sorted(actual)}')
        month = next(iter(actual))
        if month not in months:
            print(f'[OUTSIDE RANGE] {label}: {month}')
            continue
        rows = audit(records, month, start, end, stations)
        path = folder / f'pm25_{month}.json'
        if path.exists() and not force:
            audit(load_json(path), month, start, end, stations)
            print(f'[KEEP EXISTING] {path.name}; use --force to replace')
        else:
            if month in found:
                raise ValueError(f'Multiple archives for {month}; import one source per month')
            atomic_json(path, records)
            print(f'[IMPORTED] {path.name}: {sum(r["valid_days"] for r in rows)}/{sum(r["expected_days"] for r in rows)} valid station-days')
        found.add(month)
    if not found:
        raise ValueError('No matching monthly JSON archives found')
    return found


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--import-archive', type=Path, help='Import official monthly JSON, ZIP or directory (offline)')
    parser.add_argument('--month', help='Single archive YYYY-MM')
    parser.add_argument('--plan', action='store_true')
    parser.add_argument('--validate-only', action='store_true')
    parser.add_argument('--force', action='store_true', help='Refresh existing monthly archives')
    parser.add_argument('--delay', type=float, default=1.0)
    parser.add_argument('--retries', type=int, default=3)
    args = parser.parse_args()
    if not math.isfinite(args.delay) or args.delay < 1 or args.retries < 0:
        parser.error('--delay must be >= 1; --retries must be >= 0')
    if args.import_archive and (args.plan or args.validate_only):
        parser.error('--import-archive cannot be combined with --plan or --validate-only')
    if args.force and args.validate_only:
        parser.error('--force cannot be used with --validate-only')
    config = load_json(ROOT / 'config/preprocessing.json')
    start, end = map(date.fromisoformat, (config['start_date'], config['end_date']))
    if start > end:
        raise ValueError('Invalid research date range')
    with (ROOT / 'config/region_mapping.csv').open(encoding='utf-8-sig', newline='') as f:
        stations = {}
        for row in csv.DictReader(f):
            sid = row['aq_station_id'].strip()
            if not sid or sid in stations:
                raise ValueError('Empty/duplicate station ID in region_mapping.csv')
            stations[sid] = row['aq_station_name']
    stations = {sid: stations[sid] for sid in selected_ids(config, stations)}
    months = list(months_between(start, end))
    if args.month:
        if args.month not in months:
            parser.error('--month must be inside configured research period (YYYY-MM)')
        months = [args.month]
    folder = ROOT / 'data/raw/air_quality'
    print(f'Plan: {len(months)} months, {len(stations)} AQ stations, '
          f'{sum(len(expected_dates(m,start,end)) for m in months)*len(stations)} expected station-days')
    for m in months:
        print(f'  {m}: {"cached" if (folder / f"pm25_{m}.json").exists() else "download"}')
    if args.plan:
        return
    key = os.getenv('MOENV_API_KEY', '').strip()
    folder.mkdir(parents=True, exist_ok=True)
    report_dir = ROOT / 'data/interim'
    report_dir.mkdir(parents=True, exist_ok=True)
    report = []
    if args.import_archive:
        import_archives(args.import_archive, folder, months, start, end, stations, args.force)
        missing = [m for m in months if not (folder / f'pm25_{m}.json').exists()]
        if missing:
            print('Missing monthly archives: ' + ', '.join(missing))
            print('Import remaining archives, then run --validate-only.')
            return
        # Reuse the offline validator without invoking any HTTP requests.
        args.validate_only = True
        args.force = False
    with requests.Session() as session:
        for m in months:
            path = folder / f'pm25_{m}.json'
            if path.exists() and not args.force:
                rows = audit(load_json(path), m, start, end, stations)
                label = 'SKIP / VALIDATED'
            elif args.validate_only:
                raise ValueError(f'Missing archive: {path.name}')
            else:
                if not key:
                    raise ValueError('Set MOENV_API_KEY before downloading')
                data = download_month(session, m, key, args.delay, args.retries)
                rows = audit(data, m, start, end, stations)
                atomic_json(path, data)
                label = 'OK'
            report.extend(rows)
            valid, expected = (sum(r[k] for r in rows) for k in ('valid_days', 'expected_days'))
            print(f'[{label}] {m}: {valid}/{expected} valid station-days')
    filename = f'air_quality_collection_report_{args.month}.csv' if args.month else 'air_quality_collection_report.csv'
    write_report(report_dir / filename, report)
    valid, expected = (sum(r[k] for r in report) for k in ('valid_days', 'expected_days'))
    print(f'Coverage: {valid}/{expected} ({valid/expected:.2%}); report: {filename}')
    if valid != expected:
        print('WARNING: missing/invalid observations retained in raw archives; see audit report.')


if __name__ == '__main__':
    try:
        main()
    except (ValueError, RuntimeError, OSError, KeyError, zipfile.BadZipFile) as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        sys.exit(1)
