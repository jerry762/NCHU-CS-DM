"""Validate the full and complete-case datasets and publish reproducible quality reports."""
import pandas as pd
import numpy as np
from preprocessing_common import (KEY, FEATURES, WEATHER, FINAL_COLUMNS, BOUNDS,
                                   read_csv, require, check_grid, write_csv, write_json, run_cli)


def same_values(actual, expected, label):
    pd.testing.assert_series_equal(actual.reset_index(drop=True), expected.reset_index(drop=True),
                                   check_dtype=False, check_names=False, rtol=1e-10, atol=1e-10,
                                   obj=label)


def run(ctx):
    df = read_csv(ctx.processed/'integrated_dataset.csv')
    complete = read_csv(ctx.processed/'integrated_dataset_complete.csv')
    require(list(df.columns) == list(complete.columns) == FINAL_COLUMNS,'Unexpected integrated dataset schema')
    check_grid(df,'aq_station_id',ctx.ids,ctx.dates,'integrated_dataset')
    require(not df.drop(columns=FEATURES).isna().any().any(),'Unexpected missing metadata')
    require(df['month'].eq(pd.to_datetime(df['date'],format='%Y-%m-%d').dt.month).all(),'Month mismatch')
    require(df['season'].eq(df['month'].astype(str).map(ctx.seasons)).all(),'Season mismatch')
    require(df['region'].eq(df['aq_station_id'].map(ctx.regions)).all(),'Region mismatch')
    require(df['geographic_region'].eq(df['aq_station_id'].map(ctx.geographic_regions)).all(),'Geographic region mismatch')
    for f in FEATURES:
        original = df[f]
        vals = pd.to_numeric(original,errors='coerce')
        require(original.notna().eq(vals.notna()).all(), f'{f}: nonnumeric data')
        lo,hi = BOUNDS[f]
        present = vals.dropna()
        require(np.isfinite(present).all() and present.between(lo,hi).all(), f'{f}: outside valid range')
    # Compare against authoritative mapping, not just internally consistent labels.
    meta = ctx.mapping.rename(columns={'aq_latitude':'latitude','aq_longitude':'longitude'})
    expected_meta = df[KEY].merge(meta,on='aq_station_id',validate='many_to_one')
    for col in meta.columns.drop('aq_station_id'):
        same_values(df[col],expected_meta[col],f'Mapping: {col}')
    # Verify every measurement against the corresponding source-grid key.
    weather = read_csv(ctx.interim/'weather_daily.csv')
    pm = read_csv(ctx.interim/'pm25_daily.csv')
    check_grid(weather,'weather_station_id',ctx.weather_ids,ctx.dates,'weather_daily')
    check_grid(pm,'aq_station_id',ctx.ids,ctx.dates,'pm25_daily')
    # Rainfall trace remains audited in the intermediate weather grid, not in the final schema.
    trace = weather['rainfall_trace'].astype('boolean')
    require(trace.isna().eq(weather.rainfall.isna()).all(), 'Rainfall trace missingness mismatch')
    require(weather.loc[trace.fillna(False),'rainfall'].eq(0).all(), 'Trace must have numeric rainfall=0')
    expected_w = df[['weather_station_id','date']].merge(weather,on=['weather_station_id','date'],validate='many_to_one')
    expected_pm = df[KEY].merge(pm,on=KEY,validate='one_to_one')
    for col in WEATHER:
        same_values(df[col],expected_w[col],f'Weather: {col}')
    same_values(df['pm25'],expected_pm['pm25'],'PM2.5')
    expected_complete = df.dropna(subset=FEATURES).reset_index(drop=True)
    pd.testing.assert_frame_equal(complete.reset_index(drop=True),expected_complete,check_dtype=False,rtol=1e-10,atol=1e-10)
    require(len(complete)>0,'No complete-case rows; inspect raw observations')

    report = []
    def summarize(scope, group, data):
        w = data[WEATHER].notna().all(axis=1)
        p = data['pm25'].notna()
        n = len(data)
        report.append({'scope':scope,'group':str(group),'expected_rows':n,
                       'weather_valid_rows':int(w.sum()),'pm25_valid_rows':int(p.sum()),
                       'complete_rows':int((w&p).sum()),'incomplete_rows':int((~(w&p)).sum()),
                       'complete_rate':float((w&p).mean()),
                       **{f'{f}_missing_rows':int(data[f].isna().sum()) for f in FEATURES}})
    summarize('overall','all',df)
    grouped = df.assign(year_month=df.date.str[:7])
    for col in ['aq_station_id','region','geographic_region','season','year_month']:
        for group,data in grouped.groupby(col,sort=True):
            summarize(col,group,data)
    quality = pd.DataFrame(report)
    missing = df.loc[df[FEATURES].isna().any(axis=1)].copy()
    # An empty missing-row table must still have a valid CSV header.
    missing['missing_features'] = [';'.join(f for f, flag in zip(FEATURES, flags) if flag)
                                   for flags in missing[FEATURES].isna().itertuples(index=False, name=None)]
    missing = missing.merge(pm[KEY+['pm25_status']],on=KEY,validate='one_to_one')
    write_csv(quality,ctx.interim/'dataset_quality_report.csv')
    write_csv(missing,ctx.interim/'dataset_missing_rows.csv')
    status_counts = {str(k):int(v) for k,v in pm.pm25_status.value_counts().items()}
    summary = {'dataset_version':str(ctx.config.get('dataset_version','1.0')),'start_date':ctx.dates[0],'end_date':ctx.dates[-1],
               'days':len(ctx.dates),'aq_stations':len(ctx.ids),'weather_stations':len(ctx.weather_ids),
               'columns':len(FINAL_COLUMNS),'pm25_status_counts':status_counts,**report[0]}
    write_json(summary,ctx.processed/'dataset_summary.json')
    print(f'[VALIDATION] PASS: {len(df)} unique station-days, {len(complete)} complete ({len(complete)/len(df):.2%})')
    return summary


if __name__ == '__main__':
    run_cli(run,__doc__)
