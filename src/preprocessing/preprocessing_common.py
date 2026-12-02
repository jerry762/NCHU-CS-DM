"""Shared paths, schema and validation for the offline preprocessing pipeline."""
import argparse
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
from station_selection import selected_ids, county_key, county_regions

ROOT = Path(__file__).resolve().parents[2]
WEATHER_MAP = {'Temperature': 'temperature', 'RH': 'humidity',
               'Precp': 'rainfall', 'WS': 'wind_speed'}
WEATHER = list(WEATHER_MAP.values())
FEATURES = WEATHER + ['pm25']
KEY = ['aq_station_id', 'date']
MAPPING_COLUMNS = ['aq_station_id', 'aq_station_name', 'aq_station_type',
                   'aq_latitude', 'aq_longitude', 'weather_station_id', 'distance_km']
FINAL_COLUMNS = ['date', 'month', 'season', 'aq_station_id', 'aq_station_name',
                 'aq_station_type', 'region', 'geographic_region', 'latitude', 'longitude',
                 'weather_station_id', 'distance_km', *FEATURES]
BOUNDS = {'temperature': (-50, 60), 'humidity': (0, 100),
          'rainfall': (0, math.inf), 'wind_speed': (0, math.inf), 'pm25': (0, math.inf)}
# Same sentinel codes as the existing CODiS collector; only used for weather.
WEATHER_SENTINELS = {-9999, -9999.5, 9999, -99, -999}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_csv(path, **kwargs):
    return pd.read_csv(path, encoding='utf-8-sig',
                       dtype={'aq_station_id': 'string', 'weather_station_id': 'string'}, **kwargs)


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def write_csv(df, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    df.to_csv(tmp, index=False, encoding='utf-8-sig', na_rep='')
    tmp.replace(path)


def write_json(data, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    tmp.replace(path)


def numeric(value):
    try:
        v = float(value)
        return v if math.isfinite(v) else None
    except (ValueError, TypeError):
        return None


def is_rainfall_trace(value):
    """CODiS display T/t and numeric -9.8 trace encoding (rainfall only)."""
    return str(value).strip().upper() == "T" or numeric(value) == -9.8


def valid_numeric(value, feature, *, weather=False):
    v = numeric(value)
    lo, hi = BOUNDS[feature]
    if v is None or not lo <= v <= hi or (weather and v in WEATHER_SENTINELS):
        return None
    return v


def key_check(df, cols, label):
    require(set(cols) <= set(df.columns), f'{label}: missing keys {cols}')
    require(not df[cols].isna().any().any(), f'{label}: null key')
    require(not df.duplicated(cols).any(), f'{label}: duplicate key {cols}')


def check_grid(df, id_col, ids, dates, label):
    key_check(df, [id_col, 'date'], label)
    expected = {(str(s), d) for s in ids for d in dates}
    actual = set(zip(df[id_col].astype(str), df['date']))
    require(actual == expected, f'{label}: grid mismatch (missing={len(expected-actual)}, extra={len(actual-expected)})')


class Context:
    def __init__(self, root=ROOT, output_root=None):
        self.root = Path(root).resolve()
        self.config = read_json(self.root / 'config/preprocessing.json')
        self.raw = self.root / 'data/raw'
        self.input_interim = self.root / 'data/interim'
        out = Path(output_root) if output_root else self.root / 'data'
        self.interim, self.processed = out / 'interim', out / 'processed'
        c = self.config
        start, end = pd.Timestamp(c['start_date']), pd.Timestamp(c['end_date'])
        require(start <= end and start == start.normalize() and end == end.normalize(), 'Invalid study dates')
        self.dates = pd.date_range(start, end).strftime('%Y-%m-%d').tolist()
        self.months = sorted({d[:7] for d in self.dates})
        require(set(c['weather_features']) == set(WEATHER_MAP), 'Expected Temperature, RH, Precp, WS in config')
        require(0 <= float(c['min_weather_completeness']) <= 1 and float(c['max_distance_km']) > 0, 'Invalid matching limits')
        self.seasons = c['season_mapping']
        require(set(self.seasons) == {str(i) for i in range(1,13)} and set(self.seasons.values()) == {'Spring','Summer','Autumn','Winter'}, 'Invalid season_mapping')
        require(c.get('region_mapping_confirmed') is True, 'Urban/Suburban mapping not confirmed; review config/region_mapping.csv first')
        geography = county_regions(c)
        regions = read_csv(self.root / 'config/region_mapping.csv', keep_default_na=False)
        require({'aq_station_id','region','county'} <= set(regions.columns), 'region_mapping.csv missing columns')
        regions['aq_station_id'] = regions['aq_station_id'].str.strip()
        regions['region'] = regions['region'].str.strip()
        key_check(regions, ['aq_station_id'], 'region_mapping.csv')
        require(regions['aq_station_id'].ne('').all() and regions['region'].isin(['Urban','Suburban']).all(), 'Invalid region mapping')
        self.regions = dict(zip(regions['aq_station_id'], regions['region']))
        require(bool(self.regions), 'Empty region mapping')
        if 'region_mapping' in c:
            require(c['region_mapping'] == self.regions, 'JSON and CSV region mappings disagree; CSV is authoritative, reconcile or remove the JSON copy')
        self.regions = {sid: self.regions[sid] for sid in selected_ids(c, self.regions)}
        active = regions.loc[regions['aq_station_id'].isin(self.regions)].copy()
        active['county'] = active['county'].map(county_key)
        require(active['county'].isin(geography).all(), 'Unknown county in region mapping')
        self.geographic_regions = dict(zip(active['aq_station_id'], active['county'].map(geography)))
        self.counties = dict(zip(active['aq_station_id'], active['county']))
        mapping = read_csv(self.input_interim / 'station_mapping.csv')
        require(set(MAPPING_COLUMNS) <= set(mapping.columns), 'station_mapping.csv missing required columns')
        key_check(mapping, ['aq_station_id'], 'station_mapping.csv')
        require(set(mapping['aq_station_id']) == set(self.regions), 'Station mapping and region mapping IDs differ')
        require(mapping[['aq_station_name','aq_station_type','weather_station_id']].notna().all().all(), 'Missing station metadata')
        require(mapping['weather_station_id'].str.fullmatch(r'[A-Za-z0-9]+').all(), 'Invalid weather station ID')
        for col, lo, hi in [('aq_latitude',-90,90),('aq_longitude',-180,180),('distance_km',0,float(c['max_distance_km']))]:
            mapping[col] = pd.to_numeric(mapping[col], errors='coerce')
            require(mapping[col].between(lo,hi).all(), f'Invalid mapping column: {col}')
        if 'aq_station_ids' in c:
            for col, date_value in [('study_start_date', self.dates[0]), ('study_end_date', self.dates[-1])]:
                require(col in mapping and mapping[col].eq(date_value).all(), 'Station mapping study period mismatch; rerun weather validation')
        if 'quality_status' in mapping:
            require(mapping['quality_status'].eq('pass').all(), 'Station mapping contains unqualified stations')
        if 'aq_station_name' in regions:
            regions = regions.loc[regions['aq_station_id'].isin(self.regions)]
            names = mapping.set_index('aq_station_id')['aq_station_name']
            require(all(names[s] == n for s,n in zip(regions['aq_station_id'],regions['aq_station_name'])), 'Station names differ between mapping and region CSV')
        if 'county' in mapping:
            require(mapping['county'].map(county_key).eq(mapping['aq_station_id'].map(self.counties)).all(), 'Station mapping county differs from region registry')
        self.mapping = mapping[MAPPING_COLUMNS].copy()
        self.ids = sorted(self.regions)
        self.weather_ids = sorted(mapping['weather_station_id'].unique())

    def dates_in_month(self, month):
        return [d for d in self.dates if d.startswith(month)]


def run_cli(fn, description):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument('--root', type=Path, default=ROOT, help='Project root (default: script location)')
    args = parser.parse_args()
    try:
        fn(Context(args.root))
    except (OSError, ValueError, KeyError, TypeError, AssertionError) as exc:
        parser.exit(1, f'ERROR: {exc}\n')
