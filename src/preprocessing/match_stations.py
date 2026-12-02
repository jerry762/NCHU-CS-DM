"""Generate distance matrix, geographic candidates and a deduplicated download list.

Geographic candidates are provisional, not final station mappings.
"""
import json
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.metrics.pairwise import haversine_distances
from station_selection import selected_ids, county_key, county_regions

ROOT = Path(__file__).resolve().parents[2]
EARTH_RADIUS_KM = 6371.0


def validate(df, id_col):
    if df.empty or df[id_col].isna().any() or df[id_col].eq('').any() or df[id_col].duplicated().any():
        raise ValueError(f'Empty station table or invalid/duplicate {id_col}')
    for c, bound in [('latitude', 90), ('longitude', 180)]:
        df[c] = pd.to_numeric(df[c], errors='raise')
        if not df[c].between(-bound, bound).all():
            raise ValueError(f'Invalid {c} in {id_col} table')


def main():
    cfg = json.loads((ROOT / 'config/preprocessing.json').read_text(encoding='utf-8'))
    out = ROOT / 'data/interim'
    out.mkdir(parents=True, exist_ok=True)
    aq = pd.read_csv(out / 'selected_aq_stations.csv', dtype={'aq_station_id': 'string'})
    weather = pd.read_csv(ROOT / 'data/raw/stations/weather_stations.csv', dtype={'weather_station_id': 'string'})
    validate(aq, 'aq_station_id')
    aq = aq.loc[aq['aq_station_id'].isin(selected_ids(cfg, aq['aq_station_id']))].copy()
    validate(weather, 'weather_station_id')
    aq['county'] = aq['county'].map(county_key)
    weather['county'] = weather['county'].map(county_key)
    if not aq['county'].isin(county_regions(cfg)).all():
        raise ValueError('AQ station outside configured counties')
    weather['start_date'] = pd.to_datetime(weather['start_date'], errors='raise')
    eligible = weather['county'].isin(county_regions(cfg)) & weather['station_type'].isin(cfg['weather_station_types']) & weather['start_date'].le(pd.Timestamp(cfg['start_date']))
    if 'end_date' in weather.columns:
        raw_end = weather['end_date'].replace('', np.nan)
        end = pd.to_datetime(raw_end, errors='raise')
        eligible &= end.isna() | end.ge(pd.Timestamp(cfg['end_date']))
    weather = weather.loc[eligible].sort_values('weather_station_id').reset_index(drop=True)
    if weather.empty:
        raise ValueError('No eligible weather stations')
    k = int(cfg['top_k'])
    max_km = float(cfg['max_distance_km'])
    if k < 1 or max_km <= 0:
        raise ValueError('Invalid candidate settings')
    a = np.deg2rad(aq[['latitude', 'longitude']].to_numpy())
    w = np.deg2rad(weather[['latitude', 'longitude']].to_numpy())
    distances = haversine_distances(a, w) * EARTH_RADIUS_KM
    matrix = pd.DataFrame(distances, index=aq['aq_station_id'], columns=weather['weather_station_id'])
    matrix.index.name = 'aq_station_id'
    matrix.to_csv(out / 'station_distance_matrix.csv', encoding='utf-8-sig', float_format='%.9f')
    rows = []
    for i, air in aq.reset_index(drop=True).iterrows():
        same_county = np.flatnonzero(weather['county'].eq(air.county).to_numpy())
        order = same_county[np.argsort(distances[i, same_county], kind='stable')[:k]]
        if not len(order) or distances[i, order[0]] > max_km:
            raise ValueError(f'No same-county weather candidate within {max_km} km for {air.aq_station_id}')
        for rank, j in enumerate(order, start=1):
            met = weather.iloc[j]
            d = float(distances[i, j])
            rows.append({'aq_station_id': air.aq_station_id, 'aq_station_name': air.aq_station_name,
                         'aq_station_type': air.aq_station_type, 'county': air.county, 'rank': rank,
                         'weather_station_id': met.weather_station_id, 'weather_station_name': met.station_name,
                         'weather_station_type': met.station_type, 'aq_latitude': air.latitude,
                         'aq_longitude': air.longitude, 'weather_latitude': met.latitude,
                         'weather_longitude': met.longitude, 'weather_altitude_m': met.altitude_m,
                         'distance_km': d, 'within_distance_limit': d <= max_km,
                         'quality_status': 'pending'})
    candidates = pd.DataFrame(rows)
    candidates.to_csv(out / 'station_candidates.csv', index=False, encoding='utf-8-sig', float_format='%.9f')
    download = (candidates.loc[candidates['within_distance_limit'], ['weather_station_id','weather_station_name','weather_station_type']]
                .drop_duplicates('weather_station_id').sort_values('weather_station_id'))
    download.to_csv(out / 'weather_download_list.csv', index=False, encoding='utf-8-sig')
    print(f'Distance matrix: {distances.shape}; pairs: {distances.size}')
    print(candidates[['aq_station_name','rank','weather_station_id','weather_station_name','distance_km','within_distance_limit']].to_string(index=False))
    print(f'Unique weather stations to download: {len(download)}')
    print('Final mapping pending historical data validation.')


if __name__ == '__main__':
    main()
