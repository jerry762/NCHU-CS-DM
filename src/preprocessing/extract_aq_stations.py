"""Extract selected air-quality stations and normalize CRS to WGS84."""
import json
from pathlib import Path
import pandas as pd
from pyproj import Transformer
from station_selection import selected_ids, county_key, county_regions

ROOT = Path(__file__).resolve().parents[2]


def main():
    cfg = json.loads((ROOT / 'config/preprocessing.json').read_text(encoding='utf-8'))
    source = ROOT / 'data/raw/stations/aq_stations.json'
    aq = pd.DataFrame(json.loads(source.read_text(encoding='utf-8-sig')))
    aq = aq.loc[aq['county'].map(county_key).isin(county_regions(cfg))].copy()
    aq['county'] = aq['county'].map(county_key)
    aq = aq.rename(columns={'siteid': 'aq_station_id', 'sitename': 'aq_station_name',
                            'sitetype': 'aq_station_type', 'siteaddress': 'address',
                            'siteengname': 'station_name_en'})
    aq['aq_station_id'] = aq['aq_station_id'].astype('string').str.strip()
    if aq.empty or aq['aq_station_id'].isna().any() or aq['aq_station_id'].eq('').any() or aq['aq_station_id'].duplicated().any():
        raise ValueError('Missing or duplicate air-quality station IDs, or empty station set.')
    aq = aq.loc[aq['aq_station_id'].isin(selected_ids(cfg, aq['aq_station_id']))].copy()
    registry = pd.read_csv(ROOT / 'config/region_mapping.csv', dtype={'aq_station_id':'string'}, keep_default_na=False)
    if registry['aq_station_id'].duplicated().any():
        raise ValueError('Duplicate AQ station ID in region registry')
    registry = registry.set_index('aq_station_id')
    if not aq['aq_station_id'].isin(registry.index).all():
        raise ValueError('Missing region registry IDs')
    if not aq['county'].eq(aq['aq_station_id'].map(registry['county'].map(county_key))).all():
        raise ValueError('Region registry county differs from AQ metadata')
    if not aq['aq_station_name'].eq(aq['aq_station_id'].map(registry['aq_station_name'])).all():
        raise ValueError('Region registry station name differs from AQ metadata')
    for c in ['twd97lon', 'twd97lat']:
        aq[c] = pd.to_numeric(aq[c], errors='raise')
    if not (aq['twd97lat'].between(-90, 90).all() and aq['twd97lon'].between(-180, 180).all()):
        raise ValueError('Invalid TWD97 geographic coordinates.')
    transformer = Transformer.from_crs('EPSG:3824', 'EPSG:4326', always_xy=True)
    aq['longitude'], aq['latitude'] = transformer.transform(aq['twd97lon'].to_numpy(), aq['twd97lat'].to_numpy(), errcheck=True)
    cols = ['aq_station_id', 'aq_station_name', 'station_name_en', 'county', 'township', 'aq_station_type', 'address', 'twd97lat', 'twd97lon', 'latitude', 'longitude']
    aq = aq[cols].sort_values('aq_station_id')
    target = ROOT / 'data/interim/selected_aq_stations.csv'
    target.parent.mkdir(parents=True, exist_ok=True)
    aq.to_csv(target, index=False, encoding='utf-8-sig')
    print(f'Air-quality stations: {len(aq)} | {target.name}')


if __name__ == '__main__':
    main()
