"""Extract Taichung air-quality stations and normalize CRS to WGS84."""
import json
from pathlib import Path
import pandas as pd
from pyproj import Transformer
from station_selection import selected_ids, county_key

ROOT = Path(__file__).resolve().parents[2]


def main():
    cfg = json.loads((ROOT / 'config/preprocessing.json').read_text(encoding='utf-8'))
    source = ROOT / 'data/raw/stations/aq_stations.json'
    aq = pd.DataFrame(json.loads(source.read_text(encoding='utf-8-sig')))
    aq = aq.loc[aq['county'].map(county_key).eq(county_key(cfg['county']))].copy()
    aq = aq.rename(columns={'siteid': 'aq_station_id', 'sitename': 'aq_station_name',
                            'sitetype': 'aq_station_type', 'siteaddress': 'address',
                            'siteengname': 'station_name_en'})
    aq['aq_station_id'] = aq['aq_station_id'].astype('string').str.strip()
    if aq.empty or aq['aq_station_id'].isna().any() or aq['aq_station_id'].eq('').any() or aq['aq_station_id'].duplicated().any():
        raise ValueError('Missing or duplicate air-quality station IDs, or empty station set.')
    aq = aq.loc[aq['aq_station_id'].isin(selected_ids(cfg, aq['aq_station_id']))].copy()
    for c in ['twd97lon', 'twd97lat']:
        aq[c] = pd.to_numeric(aq[c], errors='raise')
    if not (aq['twd97lat'].between(-90, 90).all() and aq['twd97lon'].between(-180, 180).all()):
        raise ValueError('Invalid TWD97 geographic coordinates.')
    transformer = Transformer.from_crs('EPSG:3824', 'EPSG:4326', always_xy=True)
    aq['longitude'], aq['latitude'] = transformer.transform(aq['twd97lon'].to_numpy(), aq['twd97lat'].to_numpy(), errcheck=True)
    cols = ['aq_station_id', 'aq_station_name', 'station_name_en', 'county', 'township', 'aq_station_type', 'address', 'twd97lat', 'twd97lon', 'latitude', 'longitude']
    aq = aq[cols].sort_values('aq_station_id')
    target = ROOT / 'data/interim/taichung_aq_stations.csv'
    target.parent.mkdir(parents=True, exist_ok=True)
    aq.to_csv(target, index=False, encoding='utf-8-sig')
    print(f'Air-quality stations: {len(aq)} | {target.name}')


if __name__ == '__main__':
    main()
