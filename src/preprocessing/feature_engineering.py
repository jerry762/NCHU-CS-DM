"""Add calendar and user-defined region features; keep physical units unchanged."""
import pandas as pd
from preprocessing_common import (FINAL_COLUMNS, FEATURES, require, check_grid,
                                   read_csv, write_csv, run_cli)


def run(ctx):
    df = read_csv(ctx.interim/'merged_dataset.csv')
    check_grid(df,'aq_station_id',ctx.ids,ctx.dates,'merged_dataset')
    df['month'] = pd.to_datetime(df['date'],format='%Y-%m-%d',errors='raise').dt.month
    df['season'] = df['month'].astype(str).map(ctx.seasons)
    df['region'] = df['aq_station_id'].map(ctx.regions)
    df['geographic_region'] = df['aq_station_id'].map(ctx.geographic_regions)
    require(df[['season','region','geographic_region']].notna().all().all(),'Unmapped season/region')
    df = df[FINAL_COLUMNS].sort_values(['date','aq_station_id']).reset_index(drop=True)
    # Keep NaN values in the full grid; only core analytical features define complete cases.
    complete = df.dropna(subset=FEATURES).reset_index(drop=True)
    write_csv(df,ctx.processed/'integrated_dataset.csv')
    write_csv(complete,ctx.processed/'integrated_dataset_complete.csv')
    print(f'[FEATURES] {len(df)} full rows; {len(complete)} complete-case rows')
    return df


if __name__ == '__main__':
    run_cli(run,__doc__)
