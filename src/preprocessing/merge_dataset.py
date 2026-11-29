"""Join AQ station-days to the fixed mapping and same-date weather observations."""
from preprocessing_common import (KEY, check_grid, require, read_csv, write_csv, run_cli)


def run(ctx):
    pm = read_csv(ctx.interim/'pm25_daily.csv')
    weather = read_csv(ctx.interim/'weather_daily.csv')
    check_grid(pm,'aq_station_id',ctx.ids,ctx.dates,'pm25_daily')
    check_grid(weather,'weather_station_id',ctx.weather_ids,ctx.dates,'weather_daily')
    merged = pm.merge(ctx.mapping,on='aq_station_id',how='left',validate='many_to_one',indicator=True)
    require(merged['_merge'].eq('both').all(),'Missing station mapping')
    merged = merged.drop(columns='_merge').merge(weather,on=['weather_station_id','date'],how='left',validate='many_to_one',indicator=True)
    require(merged['_merge'].eq('both').all(),'Missing weather grid key (NaN values are allowed, missing keys are not)')
    merged = merged.drop(columns='_merge').rename(columns={'aq_latitude':'latitude','aq_longitude':'longitude'})
    check_grid(merged,'aq_station_id',ctx.ids,ctx.dates,'merged_dataset')
    merged = merged.sort_values(KEY).reset_index(drop=True)
    write_csv(merged,ctx.interim/'merged_dataset.csv')
    print(f'[MERGE] {len(merged)} AQ station-days; many-to-one same-date join')
    return merged


if __name__ == '__main__':
    run_cli(run,__doc__)
