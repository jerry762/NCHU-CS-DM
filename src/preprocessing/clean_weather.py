"""Clean matched CODiS monthly reports into a complete weather-station/day grid."""
import re
from datetime import date
import pandas as pd
from preprocessing_common import (WEATHER_MAP, WEATHER, valid_numeric, is_rainfall_trace, require,
                                   check_grid, write_csv, run_cli)


def parse_month(path, month):
    # Both official CODiS reports and collect_weather.py use two header rows.
    df = pd.read_csv(path, skiprows=1, dtype=str, encoding='utf-8-sig', keep_default_na=False)
    df.columns = df.columns.str.strip()
    require({'ObsTime', *WEATHER_MAP} <= set(df.columns), f'{path.name}: weather schema mismatch')
    rows = []
    for raw in df.to_dict('records'):
        day = raw['ObsTime'].strip()
        require(re.fullmatch(r'\d{1,2}', day) is not None, f'{path.name}: invalid ObsTime {day!r}')
        dt = date.fromisoformat(f'{month}-{int(day):02d}').isoformat()
        row = {'date': dt}
        for original, feature in WEATHER_MAP.items():
            value = raw[original].strip()
            trace = feature == 'rainfall' and is_rainfall_trace(value)
            n = 0.0 if trace else valid_numeric(value, feature, weather=True)
            row[feature] = n
            if feature == 'rainfall':
                row['rainfall_trace'] = trace if n is not None else None
        rows.append(row)
    result = pd.DataFrame(rows, columns=['date', *WEATHER, 'rainfall_trace'])
    require(not result['date'].duplicated().any(), f'{path.name}: duplicate dates')
    return result


def run(ctx):
    frames, audit = [], []
    for sid in ctx.weather_ids:
        monthly = []
        for month in ctx.months:
            path = ctx.raw / 'weather' / f'{sid}-{month}.csv'
            require(path.is_file(), f'Missing required weather file: {path}')
            monthly.append(parse_month(path, month))
        data = pd.concat(monthly, ignore_index=True)
        data = data[data['date'].isin(ctx.dates)]
        require(not data['date'].duplicated().any(), f'{sid}: duplicate dates')
        observed = len(data)
        data = data.set_index('date').reindex(ctx.dates).rename_axis('date').reset_index()
        data.insert(0, 'weather_station_id', sid)
        data['rainfall_trace'] = data['rainfall_trace'].astype('boolean')
        complete = int(data[WEATHER].notna().all(axis=1).sum())
        coverage = complete / len(ctx.dates)
        audit.append({'weather_station_id':sid,'expected_days':len(ctx.dates),
                      'observed_days':observed,'missing_dates':len(ctx.dates)-observed,
                      'complete_days':complete,'joint_completeness':coverage,
                      **{f'{f}_missing_days':int(data[f].isna().sum()) for f in WEATHER},
                      'trace_days':int(data['rainfall_trace'].sum())})
        frames.append(data)
    result = pd.concat(frames, ignore_index=True)
    check_grid(result, 'weather_station_id', ctx.weather_ids, ctx.dates, 'weather_daily')
    report = pd.DataFrame(audit)
    require(report['joint_completeness'].ge(float(ctx.config['min_weather_completeness'])).all(),
            'A mapped weather station is below the configured completeness threshold; rerun weather validation')
    write_csv(report, ctx.interim / 'weather_cleaning_report.csv')
    write_csv(result, ctx.interim / 'weather_daily.csv')
    print(f'[WEATHER] {len(result)} station-days; {report.complete_days.sum()} complete; {len(ctx.weather_ids)} stations')
    return result


if __name__ == '__main__':
    run_cli(run, __doc__)
