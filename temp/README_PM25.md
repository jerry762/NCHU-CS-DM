# Historical PM2.5 Collection

Overlay `src/` and `tests/` into the existing DM_Final_Project root. Keep existing
`config/preprocessing.json` and `config/region_mapping.csv`; do not overwrite
weather data or station mapping. The collector reads the research date range
from JSON and the station IDs/names from the region CSV.

PowerShell (from project root):

```powershell
python -m pip install requests
python src/preprocessing/collect_air_quality.py --plan
$env:MOENV_API_KEY = "YOUR_API_KEY"
python src/preprocessing/collect_air_quality.py --month 2025-11
python src/preprocessing/collect_air_quality.py
python src/preprocessing/collect_air_quality.py --validate-only
python -m unittest discover -s tests -p test_collect_air_quality.py -v
```

Official API: https://data.moenv.gov.tw/paradigm
Dataset: https://data.moenv.gov.tw/dataset/detail/AQX_P_322

Existing downloaded October JSON may be copied into
`data/raw/air_quality/pm25_2026-10.json` and will be validated before skipping.
Raw monthly JSON arrays keep all returned rows, including language duplicates
and missing values. Reports audit only the configured stations and deduplicate
by station and day after verifying the PM2.5 item and unit. The report separates
missing dates from present but nonnumeric/negative values. Conflicts halt the
run. A month with missing observations may still be saved and flagged; use
`--force --month YYYY-MM` to refresh it. A full report is written only after
all requested months succeed; previously completed monthly files remain on disk.
Single-month reports have separate filenames. No live authenticated API test
has been performed; the pagination/envelope behavior was tested offline.
