"""Audit historical AQ station membership independently of the configured cohort.

Offline, standard library only. Never edits config, raw archives, or integrated data.
Exit 0: cohort checks pass; 2: review needed; 1: input/format error.
A pass is NOT proof of continuous operation, commissioning dates or relocation history.
"""
import argparse
import csv
import hashlib
import json
import math
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from station_selection import (norm, county_key, normalize_station_id,
    load_selection_policy, StationEvidence, evaluate_cohort, validate_fixed_cohort)

ROOT = Path(__file__).resolve().parents[2]
FIELDS = {'siteid','sitename','county','itemid','itemname','itemengname','itemunit','monitordate','concentration'}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def numeric(value):
    try:
        n = float(value)
        return n if math.isfinite(n) and n >= 0 else None
    except (TypeError, ValueError, OverflowError):
        return None


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def index_records(records, label):
    require(isinstance(records,list) and bool(records), f'{label}: expected nonempty JSON array')
    result = {}
    for row in records:
        require(isinstance(row,dict), f'{label}: non-object row')
        row = {str(k).lower():v for k,v in row.items()}
        sid = normalize_station_id(row.get('siteid'))
        require(sid not in result, f'{label}: duplicate station ID {sid}')
        result[sid] = row
    return result


def write_csv(path, rows, fieldnames=None):
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        w = csv.DictWriter(f,fieldnames=fieldnames or list(rows[0]))
        w.writeheader(); w.writerows(rows)


def run(root=ROOT):
    root = Path(root).resolve()
    cfg_path = root/'config/preprocessing.json'
    cfg = load(cfg_path)
    start,end = (date.fromisoformat(cfg[k]) for k in ('start_date','end_date'))
    require(start <= end,'Invalid study dates')
    policy = load_selection_policy(cfg)
    target_counties = policy.counties
    configured = policy.configured_ids
    meta_path = root/'data/raw/stations/aq_stations.json'
    metadata = index_records(load(meta_path),'metadata')
    require(all(norm(r.get('county')) and norm(r.get('sitename')) and norm(r.get('sitetype')) for r in metadata.values()),'Metadata missing county/name/type')
    current = {sid for sid,r in metadata.items() if county_key(r['county']) in target_counties}
    days = [start+timedelta(days=i) for i in range((end-start).days+1)]
    dates_by_month = defaultdict(list)
    for d in days: dates_by_month[d.isoformat()[:7]].append(d)
    month_list = sorted(dates_by_month)
    # First scan ALL station IDs and both language variants. No cohort filter here.
    observations = defaultdict(list)
    counties,names = defaultdict(set),defaultdict(set)
    city_ids,local_by_month = set(),defaultdict(set)
    archive_stats = []
    identity_anomalies = []
    for month in month_list:
        path = root/'data/raw/air_quality'/f'pm25_{month}.json'
        records = load(path)
        require(isinstance(records,list) and bool(records),f'{path.name}: invalid/empty monthly array')
        seen_ids,outside_ids = set(),set()
        for raw in records:
            require(isinstance(raw,dict),f'{path.name}: non-object row')
            row = {str(k).lower():v for k,v in raw.items()}
            require(FIELDS <= row.keys(),f'{path.name}: schema mismatch')
            d = date.fromisoformat(str(row['monitordate']).strip())
            require(d.isoformat()[:7]==month,f'{path.name}: wrong archive month {d}')
            if not start<=d<=end: continue
            sid = normalize_station_id(row['siteid'])
            require(str(row['itemid']).strip()=='33' and norm(row['itemengname'])=='pm2.5',f'{path.name}: wrong pollutant at {sid}/{d}')
            unit = str(row['itemunit']).strip().replace('µ','μ').replace('³','3')
            require(unit=='μg/m3',f'{path.name}: wrong unit at {sid}/{d}: {unit}')
            c = county_key(row['county'])
            name = str(row['sitename']).strip() if norm(row['sitename']) else ''
            seen_ids.add(sid)
            if c: counties[sid].add(c)
            if name: names[sid].add(name)
            if not c or not name:
                identity_anomalies.append(dict(archive=path.name,aq_station_id=sid,date=d.isoformat(),
                    raw_county=str(row['county'] or ''),raw_name=name,
                    missing_county=not bool(c),missing_name=not bool(name)))
            observations[sid,d].append(row['concentration'])
            if c in target_counties:
                city_ids.add(sid); local_by_month[month].add(sid)
            elif c: outside_ids.add(sid)
        # Presence of other counties is a sanity check, not proof of a complete nationwide archive.
        require(bool(seen_ids),f'{path.name}: no observations inside period')
        archive_stats.append({'month':month,'file':path.name,'sha256':digest(path),'raw_rows':len(records),
            'all_station_ids':len(seen_ids),'non_target_station_ids':len(outside_ids),
            'target_ids':sorted(local_by_month[month]),'scope_sanity_pass':bool(outside_ids-local_by_month[month])})
    # Resolve identity gaps using nonempty historical evidence across the entire
    # period, never by silently treating current metadata as historical truth.
    unresolved_identity_ids = set()
    for row in identity_anomalies:
        sid = row['aq_station_id']; historical = counties[sid]
        m = metadata.get(sid,{})
        historical_county = next(iter(historical)) if len(historical)==1 else ''
        latest_county = county_key(m.get('county'))
        if len(historical)!=1:
            resolution = 'REVIEW_AMBIGUOUS_OR_UNKNOWN_HISTORICAL_COUNTY'
        elif row['missing_county'] and latest_county and latest_county!=historical_county:
            resolution = 'REVIEW_HISTORICAL_METADATA_COUNTY_MISMATCH'
        elif historical_county in target_counties and not names[sid]:
            resolution = 'REVIEW_NO_HISTORICAL_NAME'
        else:
            resolution = 'HISTORICAL_TARGET_COUNTY_EVIDENCE' if historical_county in target_counties else 'HISTORICAL_NON_TARGET_COUNTY_EVIDENCE'
        if resolution.startswith('REVIEW'):
            unresolved_identity_ids.add(sid)
        row.update(historical_counties=' | '.join(sorted(historical)),
                   historical_names=' | '.join(sorted(names[sid])),
                   latest_metadata_county=m.get('county',''),latest_metadata_name=m.get('sitename',''),
                   resolution=resolution)
    candidates = sorted(city_ids | current | configured | unresolved_identity_ids)
    monthly,history,evidence = [],[],[]
    for sid in candidates:
        m = metadata.get(sid,{})
        name = m.get('sitename') or ' / '.join(sorted(names[sid])) or sid
        observed,valid = [],[]
        annual = Counter(); present_months=valid_months=0
        for month in month_list:
            counts=Counter(); raw_count=0
            for d in dates_by_month[month]:
                values=observations.get((sid,d),[])
                raw_count += len(values)
                if not values: status='missing'
                else:
                    observed.append(d)
                    ns={numeric(v) for v in values}
                    status='conflict' if len(ns)>1 else ('invalid' if None in ns else 'valid')
                    if status=='valid': valid.append(d)
                counts[status]+=1
            n=len(dates_by_month[month]); seen=n-counts['missing']
            present_months+=seen>0; valid_months+=counts['valid']>0
            annual.update(counts); annual['raw_rows']+=raw_count
            monthly.append(dict(month=month,aq_station_id=sid,aq_station_name=name,
                expected_days=n,raw_rows=raw_count,observed_days=seen,duplicate_rows=raw_count-seen,
                missing_days=counts['missing'],invalid_days=counts['invalid'],conflict_days=counts['conflict'],
                valid_days=counts['valid'],completeness=counts['valid']/n))
        n=len(days); rate=annual['valid']/n
        in_city=sid in city_ids
        # English/Chinese aliases in latest metadata are accepted; other names need review.
        aliases={norm(m.get('sitename')),norm(m.get('siteengname'))}-{''}
        unknown_names=sorted(x for x in names[sid] if norm(x) not in aliases)
        county_consistent=(len(counties[sid]) == 1 and counties[sid] <= target_counties and
                           (not m or counties[sid] == {county_key(m.get('county'))}))
        evidence.append(StationEvidence(
            station_id=sid, has_metadata=bool(m), in_current_county=sid in current,
            in_historical_county=in_city, station_type=m.get('sitetype',''),
            observed_days=len(observed), county_consistent=county_consistent,
            unexpected_names=tuple(unknown_names), has_historical_name=bool(names[sid]),
            valid_months=valid_months, expected_months=len(month_list),
            valid_days=annual['valid'], expected_days=n, conflict_days=annual['conflict'],
            unresolved_identity=sid in unresolved_identity_ids,
            historical_counties=tuple(sorted(counties[sid]))))
        history.append(dict(aq_station_id=sid,aq_station_name=name,latest_station_type=m.get('sitetype',''),
            in_latest_target_metadata=sid in current,observed_in_target_counties=in_city,
            historical_names=' | '.join(sorted(names[sid])),historical_counties=' | '.join(sorted(counties[sid])),
            unexpected_names=' | '.join(unknown_names),first_observed_date=min(observed).isoformat() if observed else '',
            last_observed_date=max(observed).isoformat() if observed else '',
            first_valid_date=min(valid).isoformat() if valid else '',last_valid_date=max(valid).isoformat() if valid else '',
            expected_months=len(month_list),observed_months=present_months,valid_months=valid_months,
            expected_days=n,raw_rows=annual['raw_rows'],observed_days=len(observed),duplicate_rows=annual['raw_rows']-len(observed),
            missing_days=annual['missing'],invalid_days=annual['invalid'],conflict_days=annual['conflict'],valid_days=annual['valid'],completeness=rate,
            relocation_status='NOT_VERIFIED'))
    decisions = evaluate_cohort(evidence, policy)
    eligible_ids, review_reasons = validate_fixed_cohort(
        decisions, policy, city_ids, current,
        all(a['scope_sanity_pass'] for a in archive_stats), unresolved_identity_ids)
    selection = [dict(aq_station_id=d.station_id,aq_station_name=h['aq_station_name'],
        configured=d.configured,eligible=d.eligible,decision=d.status,
        reasons=';'.join(d.reasons) if d.reasons else 'all_cohort_checks_pass',
        relocation_status='NOT_VERIFIED') for h,d in zip(history,decisions)]
    summary=dict(status='REVIEW' if review_reasons else 'PASS',study_start=start.isoformat(),study_end=end.isoformat(),
        county_regions=cfg['county_regions'],expected_months=len(month_list),min_completeness=policy.min_completeness,
        aq_station_types=cfg['aq_station_types'],require_all_months=policy.require_all_months,audit_schema_version='3.0',
        expected_days=len(days),configured_valid_days=sum(int(r['valid_days']) for r in history if r['aq_station_id'] in configured),
        latest_metadata_ids=sorted(current),historical_target_ids=sorted(city_ids),common_station_ids=sorted(current & city_ids),
        configured_ids=sorted(configured),eligible_ids=sorted(eligible_ids),
        historical_only_ids=sorted(city_ids-current),latest_only_ids=sorted(current-city_ids),
        unexpected_historical_ids=sorted(city_ids-configured),review_reasons=review_reasons,
        identity_anomaly_rows=len(identity_anomalies),
        unresolved_identity_ids=sorted(unresolved_identity_ids),
        identity_anomaly_resolution_counts=dict(sorted(Counter(r['resolution'] for r in identity_anomalies).items())),
        historical_coordinates_status='NOT_VERIFIED',commissioning_decommissioning_dates_status='NOT_VERIFIED',
        archive_scope_note='Other-county records are a sanity check, not proof of complete source coverage.',
        station_type_note='Station type is from the supplied current metadata snapshot, not independently verified for the historical period.',
        inputs={'config_sha256':digest(cfg_path),'metadata_sha256':digest(meta_path)},archives=archive_stats)
    out=root/'data/interim'; out.mkdir(parents=True,exist_ok=True)
    # Validate inputs before staging output; publish summary last as completion marker.
    with TemporaryDirectory(prefix='.aq-history-',dir=out) as temp:
        tmp=Path(temp)
        for filename,rows in [('aq_station_history_report.csv',history),('aq_station_monthly_coverage.csv',monthly),('aq_station_selection_report.csv',selection)]:
            write_csv(tmp/filename,rows)
        write_csv(tmp/'aq_station_identity_anomalies.csv',identity_anomalies,
                  ['archive','aq_station_id','date','raw_county','raw_name','missing_county','missing_name',
                   'historical_counties','historical_names','latest_metadata_county','latest_metadata_name','resolution'])
        summary['report_sha256'] = {p.name:digest(p) for p in sorted(tmp.glob('*.csv'))}
        marker='aq_station_history_summary.json'
        (tmp/marker).write_text(json.dumps(summary,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')
        for p in sorted(tmp.glob('*.csv')): p.replace(out/p.name)
        (tmp/marker).replace(out/marker)
    print(f'[DISCOVERY] Historical target county IDs: {sorted(city_ids)}; latest metadata IDs: {sorted(current)}')
    print(f'[POLICY] Allowed types: {sorted(policy.allowed_types)}; configured: {sorted(configured)}')
    for h,s in zip(history,selection):
        print(f"[{s['decision']}] {h['aq_station_id']} {h['aq_station_name']}: {h['valid_months']}/{len(month_list)} months; {h['valid_days']}/{n} valid days ({h['completeness']:.2%})")
    print(f"[{summary['status']}] Historical cohort validation; relocation and exact operating dates NOT VERIFIED")
    if identity_anomalies:
        print(f'[WARNING] {len(identity_anomalies)} rows with empty county/name; see aq_station_identity_anomalies.csv')
    if review_reasons: print('Review reasons: '+', '.join(review_reasons))
    return summary


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,default=ROOT)
    args=p.parse_args()
    try: summary=run(args.root)
    except (OSError,ValueError,TypeError,KeyError,OverflowError) as exc:
        p.exit(1,f'ERROR: {exc}\nAudit failed; any existing reports are from an earlier run.\n')
    return 0 if summary['status']=='PASS' else 2


if __name__=='__main__':
    raise SystemExit(main())
