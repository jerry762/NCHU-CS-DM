"""Normalize AQX_P_322 observations without imputing PM2.5 or hiding conflicts."""
from collections import defaultdict
from datetime import date
import json
import pandas as pd
from preprocessing_common import (read_json, valid_numeric, require, check_grid,
                                   write_csv, run_cli)

FIELDS = {'siteid','sitename','county','itemid','itemname','itemengname','itemunit','monitordate','concentration'}


def run(ctx):
    observations = defaultdict(list)
    for month in ctx.months:
        path = ctx.raw / 'air_quality' / f'pm25_{month}.json'
        require(path.is_file(), f'Missing required PM2.5 archive: {path}')
        records = read_json(path)
        require(isinstance(records,list) and bool(records), f'{path.name}: invalid/empty archive')
        target_count = 0
        for raw in records:
            require(isinstance(raw,dict), f'{path.name}: non-object record')
            row = {str(k).lower():v for k,v in raw.items()}
            require(FIELDS <= row.keys(), f'{path.name}: AQX_P_322 schema mismatch')
            dt = date.fromisoformat(str(row['monitordate']).strip()).isoformat()
            require(dt[:7] == month, f'{path.name}: wrong archive month {dt}')
            sid = str(row['siteid']).strip()
            if sid not in ctx.regions or dt not in ctx.dates:
                continue
            target_count += 1
            require(str(row['itemid']).strip() == '33' and str(row['itemengname']).strip().upper() == 'PM2.5', f'{path.name}: wrong pollutant {sid}/{dt}')
            unit = str(row['itemunit']).strip().replace('µ','μ').replace('³','3')
            require(unit == 'μg/m3', f'{path.name}: unexpected unit {unit!r}')
            observations[sid,dt].append(row['concentration'])
        require(target_count > 0, f'{path.name}: no target observations')
    rows, conflicts = [], []
    for sid in ctx.ids:
        for dt in ctx.dates:
            values = observations.get((sid,dt), [])
            numbers = {valid_numeric(v,'pm25') for v in values}
            if not values:
                status, n = 'missing', None
            elif len(numbers) > 1:
                status, n = 'conflict', None
                conflicts.append({'aq_station_id':sid,'date':dt,'raw_values':json.dumps(values,ensure_ascii=False),'raw_rows':len(values)})
            else:
                n = next(iter(numbers))
                status = 'invalid' if n is None else 'valid'
            rows.append({'aq_station_id':sid,'date':dt,'pm25':n,'pm25_status':status,
                         'raw_rows':len(values),'duplicate_rows':max(0,len(values)-1)})
    df = pd.DataFrame(rows)
    check_grid(df,'aq_station_id',ctx.ids,ctx.dates,'pm25_daily')
    audit = []
    for (sid,month), group in df.assign(month=df.date.str[:7]).groupby(['aq_station_id','month'],sort=True):
        counts = group.pm25_status.value_counts()
        audit.append({'month':month,'aq_station_id':sid,'expected_days':len(group),
                      'raw_rows':int(group.raw_rows.sum()),'duplicate_rows':int(group.duplicate_rows.sum()),
                      **{f'{s}_days':int(counts.get(s,0)) for s in ['missing','invalid','conflict','valid']},
                      'completeness':float(group.pm25.notna().mean())})
    write_csv(pd.DataFrame(audit),ctx.interim/'pm25_cleaning_report.csv')
    write_csv(pd.DataFrame(conflicts,columns=['aq_station_id','date','raw_values','raw_rows']),ctx.interim/'pm25_conflicts.csv')
    write_csv(df,ctx.interim/'pm25_daily.csv')
    print(f'[PM2.5] {len(df)} station-days; {df.pm25.notna().sum()} valid; {len(conflicts)} conflicting days quarantined as NaN')
    return df


if __name__ == '__main__':
    run_cli(run,__doc__)
