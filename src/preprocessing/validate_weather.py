"""Validate CODiS monthly CSV files and choose the nearest qualified station.

A missing monthly file means pending, not a failed station. No final mapping
is published unless all air-quality stations have a resolved eligible match.
"""
import json
from pathlib import Path
import pandas as pd
import numpy as np
from preprocessing_common import is_rainfall_trace

ROOT = Path(__file__).resolve().parents[2]


def read_month(path, month, features):
    df = pd.read_csv(path, skiprows=1, dtype=str, encoding='utf-8-sig')
    df.columns = df.columns.str.strip()
    if 'ObsTime' not in df:
        raise ValueError(f'{path.name}: missing ObsTime')
    days = df['ObsTime'].str.strip().str.zfill(2)
    dates = pd.to_datetime(str(month) + '-' + days, format='%Y-%m-%d', errors='coerce')
    result = pd.DataFrame(index=df.index)
    result['date'] = dates
    for feature in features:
        raw = df[feature].str.strip() if feature in df else pd.Series(np.nan, index=df.index)
        if feature == 'Precp':
            raw = raw.mask(raw.map(is_rainfall_trace), '0')  # Same trace policy as cleaning
        result[feature] = pd.to_numeric(raw, errors='coerce').replace([np.inf, -np.inf], np.nan)
    if 'RH' in features:
        result['RH'] = result['RH'].where(result['RH'].between(0, 100))
    for feature in ['WS', 'Precp']:
        if feature in features:
            result[feature] = result[feature].where(result[feature].ge(0))
    if 'Temperature' in features:
        result['Temperature'] = result['Temperature'].where(result['Temperature'].between(-50, 60))
    result = result.dropna(subset=['date'])
    if result['date'].duplicated().any():
        raise ValueError(f'{path.name}: duplicate observation dates')
    return result.set_index('date')


def main():
    cfg = json.loads((ROOT / 'config/preprocessing.json').read_text(encoding='utf-8'))
    out = ROOT / 'data/interim'
    candidates = pd.read_csv(out / 'station_candidates.csv', dtype={'aq_station_id': str, 'weather_station_id': str})
    dates = pd.date_range(cfg['start_date'], cfg['end_date'], freq='D')
    months = dates.to_period('M').unique()
    features = cfg['weather_features']
    reports = []
    for sid in candidates.loc[candidates['within_distance_limit'], 'weather_station_id'].unique():
        frames, missing = [], []
        for month in months:
            path = ROOT / 'data/raw/weather' / f'{sid}-{month}.csv'
            if not path.is_file():
                missing.append(str(month))
                continue
            frames.append(read_month(path, month, features))
        df = pd.concat(frames).reindex(dates) if frames else pd.DataFrame(index=dates, columns=features, dtype=float)
        joint = float(df[features].notna().all(axis=1).mean())
        status = 'pending' if missing else ('pass' if joint >= cfg['min_weather_completeness'] else 'fail')
        reports.append({'weather_station_id': sid, 'expected_days': len(dates), 'complete_days': int(df[features].notna().all(axis=1).sum()),
                        'joint_completeness': joint, **{f'{f}_completeness': float(df[f].notna().mean()) for f in features},
                        'missing_months': ';'.join(missing), 'quality_status': status})
    columns = ['weather_station_id','expected_days','complete_days','joint_completeness',*[f'{f}_completeness' for f in features],'missing_months','quality_status']
    report = pd.DataFrame(reports, columns=columns)
    report.to_csv(out / 'weather_quality_report.csv', index=False, encoding='utf-8-sig')
    joined = candidates.drop(columns='quality_status').merge(report[['weather_station_id','joint_completeness','quality_status']], on='weather_station_id', how='left', validate='many_to_one')
    joined.loc[~joined['within_distance_limit'], 'quality_status'] = 'out_of_range'
    joined.to_csv(out / 'station_candidates_validated.csv', index=False, encoding='utf-8-sig')
    chosen = []
    for aid, group in joined.groupby('aq_station_id', sort=False):
        for _, row in group.sort_values('rank').iterrows():
            if row['quality_status'] == 'pending':
                break  # An untested closer station may still qualify.
            if row['quality_status'] == 'pass':
                chosen.append(row)
                break
    final = out / 'station_mapping.csv'
    if len(chosen) == joined['aq_station_id'].nunique():
        pd.DataFrame(chosen).assign(study_start_date=cfg['start_date'], study_end_date=cfg['end_date']).to_csv(final, index=False, encoding='utf-8-sig')
        print(f'Final mapping created: {len(chosen)} stations')
    else:
        # Do not leave an old mapping that could be mistaken for current output.
        final.unlink(missing_ok=True)
        print(f'Final mapping pending: {len(chosen)}/{joined["aq_station_id"].nunique()} resolved. See weather_quality_report.csv.')


if __name__ == '__main__':
    main()
