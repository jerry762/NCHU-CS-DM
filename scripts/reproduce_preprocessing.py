"""Offline reproduction from archived inputs; refuse to proceed on historical REVIEW.
Run from any directory. No downloads, no config edits, no raw data edits.
A manifest is published only after all stages and cross-checks succeed.
"""
import csv
import hashlib
from importlib.metadata import distributions
import json
import platform
import re
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def hashes(root, paths):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(set(paths))}


def input_paths(root, cfg):
    start,end = [date.fromisoformat(cfg[k]) for k in ('start_date','end_date')]
    if start > end:
        raise ValueError('Invalid study dates')
    months = { (start+timedelta(days=i)).isoformat()[:7] for i in range((end-start).days+1) }
    raw = root/'data/raw'
    paths = [root/'config/preprocessing.json', root/'config/region_mapping.csv',
             raw/'stations/aq_stations.json', raw/'stations/weather_stations.csv']
    if (raw/'stations/weather_stations_metadata.json').is_file():
        paths.append(raw/'stations/weather_stations_metadata.json')
    paths += [raw/'air_quality'/f'pm25_{m}.json' for m in months]
    for folder,ext in [(raw/'weather','csv'), (raw/'weather/api_json','json')]:
        paths += [p for p in folder.glob(f'*.{ext}')
                  if re.fullmatch(r'.+-\d{4}-\d{2}',p.stem) and p.stem[-7:] in months]
    paths += list((root/'src/preprocessing').glob('*.py'))
    paths += list((root/'tests').glob('*.py'))
    paths += list(root.glob('requirements*.txt'))
    paths += [root/'scripts/reproduce_preprocessing.py']
    return paths


def stage(root, script, *args):
    command = [sys.executable, str(root/'src/preprocessing'/script), *args]
    print(f'[STAGE] {script}', flush=True)
    subprocess.run(command, cwd=root, check=True)


def run(root=ROOT):
    root = Path(root).resolve()
    cfg = read_json(root/'config/preprocessing.json')
    interim, processed = root/'data/interim', root/'data/processed'
    marker = processed/'reproduction_manifest.json'
    # A failed attempt must not leave a success marker from the previous attempt.
    marker.unlink(missing_ok=True)
    if cfg.get('region_mapping_confirmed') is not True:
        raise ValueError('Urban/Suburban mapping not confirmed; review config/region_mapping.csv first')
    before = hashes(root,input_paths(root,cfg))
    stage(root,'validate_aq_station_history.py')
    history = read_json(interim/'aq_station_history_summary.json')
    if history['status'] != 'PASS':
        raise ValueError('Historical cohort did not pass')
    if set(history['eligible_ids']) != set(cfg['aq_station_ids']):
        raise ValueError('Historical cohort differs from configuration')
    stage(root,'collect_air_quality.py','--validate-only')
    stage(root,'extract_aq_stations.py')
    stage(root,'match_stations.py')
    stage(root,'validate_weather.py')
    mapping = interim/'station_mapping.csv'
    if not mapping.is_file():
        raise ValueError('Weather mapping unresolved. Run collect_weather.py to fill missing candidate archives, then rerun.')
    with mapping.open(encoding='utf-8-sig',newline='') as f:
        ids = [r['aq_station_id'] for r in csv.DictReader(f)]
    if sorted(ids) != sorted(cfg['aq_station_ids']):
        raise ValueError('Weather mapping IDs differ from configuration')
    stage(root,'pipeline.py')
    summary = read_json(processed/'dataset_summary.json')
    if (summary['start_date'] != cfg['start_date'] or summary['end_date'] != cfg['end_date'] or
        summary['pm25_valid_rows'] != history['configured_valid_days'] or
        summary['expected_rows'] != history['expected_days']*len(ids)):
        raise ValueError('Dataset summary and historical audit disagree')
    if before != hashes(root,input_paths(root,cfg)):
        raise ValueError('Inputs changed during reproduction; rerun from a frozen snapshot')
    # Exact byte hashes for the main released files and all known audit tables.
    reports = ['aq_station_history_report.csv','aq_station_monthly_coverage.csv',
               'aq_station_selection_report.csv','aq_station_identity_anomalies.csv',
               'aq_station_history_summary.json','air_quality_collection_report.csv',
               'dataset_missing_rows.csv','dataset_quality_report.csv','merged_dataset.csv',
               'pm25_cleaning_report.csv','pm25_conflicts.csv','pm25_daily.csv',
               'station_candidates.csv','station_candidates_validated.csv','station_distance_matrix.csv',
               'station_mapping.csv','selected_aq_stations.csv','weather_cleaning_report.csv',
               'weather_daily.csv','weather_download_list.csv','weather_quality_report.csv']
    outputs = [interim/name for name in reports] + [processed/name for name in
               ['dataset_summary.json','integrated_dataset.csv','integrated_dataset_complete.csv']]
    # Record the actual interpreter and installed package versions, not just requested versions.
    packages = sorted(f"{d.metadata['Name']}=={d.version}" for d in distributions() if d.metadata['Name'])
    manifest = dict(status='PASS',schema_version='1.0',dataset_version=summary['dataset_version'],
                    study_start=cfg['start_date'],study_end=cfg['end_date'],
                    station_ids=sorted(ids),python=platform.python_version(),platform=platform.platform(),
                    packages=sorted(packages),inputs_sha256=before,outputs_sha256=hashes(root,outputs),
                    dataset_summary=summary,
                    note='Hash equality checks exact bytes, not correctness of official source values. No network collection in this run.')
    tmp = marker.with_suffix('.json.tmp')
    tmp.write_text(json.dumps(manifest,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    tmp.replace(marker)
    print('[PASS] Offline reproduction; manifest: data/processed/reproduction_manifest.json')
    return manifest


if __name__ == '__main__':
    try:
        run()
    except subprocess.CalledProcessError as exc:
        print(f'[STOP] Stage returned {exc.returncode}. No successful reproduction manifest.',file=sys.stderr)
        raise SystemExit(exc.returncode)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f'[ERROR] {exc}. No successful reproduction manifest.',file=sys.stderr)
        raise SystemExit(1)
