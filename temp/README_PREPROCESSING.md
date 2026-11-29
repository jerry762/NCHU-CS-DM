# Data Preprocessing Pipeline — Integrated Dataset v1.0

Offline patch for the existing DM_Final_Project / DM_Final project. Extract the ZIP **into the existing project root**, not a new subdirectory. This package contains code and tests only; it does not overwrite config, raw data, station mapping, or earlier collection scripts. Existing raw data are never modified by these scripts. It does not require an API key or internet access.

## 1. Inputs

- `config/preprocessing.json`: study dates, four CODiS weather features, seasons, distance and weather quality limits.
- `config/region_mapping.csv`: authoritative `aq_station_id,aq_station_name,region` table. If a `region_mapping` object also exists in JSON, both must agree. Keep the CSV.
- `data/interim/station_mapping.csv`: final mapping produced by `collect_weather.py` / `validate_weather.py`. Columns include `aq_station_id`, `aq_station_name`, `aq_station_type`, `weather_station_id`, `aq_latitude`, `aq_longitude`, `distance_km`.
- `data/raw/weather/<station_id>-YYYY-MM.csv`: 5 stations × 12 monthly reports; two header rows (Chinese and English). Only final mapped stations are read. Existing `api_json/` archives are untouched.
- `data/raw/air_quality/pm25_YYYY-MM.json`: 12 monthly archives imported via `collect_air_quality.py`.

Dates: 2025-11-01 through 2026-10-31 inclusive. Region: 28/29/30 Suburban; 31/32/88 Urban. Season: Mar–May Spring, Jun–Aug Summer, Sep–Nov Autumn, Dec–Feb Winter. These are the project's rules; no official urban/rural inference is implied.

## 2. Execute

From the project root in PowerShell (with the existing venv activated):

```powershell
python -m pip install -r requirements-spatial.txt
python -m unittest discover -s tests -p test_preprocessing_pipeline.py -v
python src/preprocessing/pipeline.py
Get-Content data/processed/dataset_summary.json
Import-Csv data/interim/dataset_quality_report.csv | Format-Table
```

The pipeline needs only `pandas` and `numpy` (already in the existing requirements). `--root <path>` is optional on all six scripts. They default to the project root relative to the script, not the current working directory.

Individual stages can also run in order: `clean_weather.py`, `clean_air_quality.py`, `merge_dataset.py`, `feature_engineering.py`, `validate_dataset.py`. Use `pipeline.py` for a validated release; it stages files before publication. If a stage fails, it exits nonzero without publishing new results. Existing outputs from earlier runs may remain; do not treat them as the result of a failed run. File replacement is atomic per file, not a multi-file transaction; do not run concurrent pipeline instances.

## 3. Data cleaning policy

- The complete grid contains every configured station/day even when the observations are absent. A missing required monthly file is a hard error, distinct from missing observations inside a valid archive.
- PM2.5: select station IDs, pollutant itemid 33 and expected unit. Same station/date duplicate numeric values collapse to one; all invalid values become missing; conflicting duplicate values (including valid vs invalid) become missing and are recorded in `pm25_conflicts.csv`. No averaging or interpolation. Concentration is nonnegative, finite, with no arbitrary upper cutoff; extreme pollution stays available for anomaly detection.
- Weather: parse `Temperature`, `RH`, `Precp`, `WS`. Invalid tokens and known collector sentinel codes become missing. Use the original QC limits temperature [-50,60] °C, RH [0,100] %, rainfall/wind speed nonnegative; no arbitrary upper cutoff for rainfall or wind speed. `T/t` trace rain maps to 0 mm for numerical analysis and `rainfall_trace=True` for traceability; actual zero has `False`; invalid/missing rainfall has blank flag. The CSV files produced by the downloader may already have blanked some sentinels; original API JSON is preserved separately. Any duplicate weather date is rejected (it is not expected from the collector).
- Recheck joint weather completeness against the configured 95% threshold. If a mapped station fails, stop and rerun weather validation. No switching or downloading occurs in this pipeline.
- Merge PM2.5 to the fixed station mapping, then weather on (`weather_station_id`, `date`) with many-to-one validation. No new spatial matching. Latitude/longitude in final data belong to the AQ station, already WGS84.
- Add `month`, `season`, `region`. Keep original units. Do not scale or impute in the preparation pipeline. Scale only as appropriate in downstream modeling.
- Full dataset preserves blanks (read by pandas as NaN). Complete-case subset drops rows lacking any of the four core weather features or PM2.5. All six stations remain in the full grid. Do not fill Taiwan Boulevard's 61 missing days in Nov–Dec 2025.

## 4. Outputs

| Path | Content |
|---|---|
| `data/interim/weather_daily.csv` | 1,825 weather station-days (5 × 365), four features and trace flag |
| `data/interim/weather_cleaning_report.csv` | Joint and per-feature missingness, trace counts |
| `data/interim/pm25_daily.csv` | 2,190 AQ station-days, PM2.5, status, raw/duplicate counts |
| `data/interim/pm25_cleaning_report.csv` | Missing/invalid/conflict/valid and duplicate counts per station/month |
| `data/interim/pm25_conflicts.csv` | Conflicting values and station/date keys, header-only if none |
| `data/interim/merged_dataset.csv` | Same-date mapped observations with PM2.5 status |
| `data/interim/dataset_quality_report.csv` | Overall, station, region, season, and year-month joint coverage |
| `data/interim/dataset_missing_rows.csv` | Incomplete rows, missing feature names and PM2.5 status |
| `data/processed/integrated_dataset.csv` | Full dataset: 2,190 rows × 17 columns |
| `data/processed/integrated_dataset_complete.csv` | Valid complete-case rows, same 17 columns |
| `data/processed/dataset_summary.json` | Version, study bounds, coverage and PM2.5 status counts |

Final 17 columns: `date`, `month`, `season`, `aq_station_id`, `aq_station_name`, `aq_station_type`, `region`, `latitude`, `longitude`, `weather_station_id`, `distance_km`, `temperature`, `humidity`, `rainfall`, `wind_speed`, `pm25`, `rainfall_trace`.

Primary key: (`aq_station_id`, `date`). CSV encoding UTF-8 BOM. `rainfall_trace` is an auxiliary quality flag, not a fifth core meteorological feature. `date` is ISO YYYY-MM-DD (daily Taiwan local-time reports). `latitude/longitude` degrees, `distance_km` km, `temperature` °C, `humidity` %, `rainfall` mm/day, `wind_speed` m/s, `pm25` μg/m³. Read station IDs as strings. The validator checks keys, expected grid, metadata, feature ranges, trace consistency, join fidelity, and that the complete-case dataset is exactly the filtered full dataset.

## 5. Expected production counts (based on supplied audit, not direct verification)

- Weather: 1,815 / 1,825 unique weather station-days complete. After mapping to six AQ sites, 2,180 / 2,190 rows have all four weather features.
- PM2.5: 2,090 / 2,190 valid (75 missing observations, 25 invalid), assuming no changed input or conflicting duplicates. Raw target records: 4,690; repeated rows: 2,575.
- Joint complete cases: 2,080–2,090, depending on whether missing days overlap. Exact count determined on local execution.

`dataset_summary.json` should be compared against the prior collection reports. A successful validator means structural/data checks passed, not that every measurement is present. Downstream analysis should inspect the PM2.5 missingness (Taiwan Boulevard's missing Nov–Dec, and synchronized gaps across stations). Xitun and Taiwan Boulevard share weather observations; station-day rows are not fully independent. For city/suburban comparisons consider matched dates and fixed station composition. Do not infer long-term trends from one year.

## 6. Tests and limitations

The included 9 offline tests use synthetic observations and verify full-year grids, deterministic reruns, missing archives, wrong months, conflicting duplicates, duplicate weather days, sentinel/trace handling, mismatched region configuration, data tampering, and shared weather. Separately, the four previously provided actual CODiS example CSV files were parsed, and the real Oct 2026 AQ archive yielded 185 valid of 186 station-days, matching the collection report. A hybrid test with real Oct AQ and synthetic remaining observations passed. These are not production dataset results. The 60 actual Taichung weather CSV and 12 actual monthly AQ archives reside on the user's machine; this patch does not include or fabricate them. Run locally to produce the real Integrated Dataset v1.0.
