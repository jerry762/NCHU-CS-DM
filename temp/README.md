# DM Final Project — Spatial Alignment

Study period: 2025-11-01 through 2026-10-31 (12 complete months, proposed).
Input station lists: 49 Taichung weather stations and 80 national air-quality stations (6 in Taichung).

## Run from project root

```sh
python -m pip install -r requirements.txt
python src/preprocessing/extract_aq_stations.py
python src/preprocessing/match_stations.py
```

The first script converts geographic TWD97 (EPSG:3824) to WGS84 (EPSG:4326) using pyproj. The second calculates Haversine distances (Earth radius 6371 km), ranks candidates by distance, and writes a distance matrix, candidate list and unique weather download list. A station starting after the study start is excluded. The supplied station list does not contain retired stations or end dates.

## Historical data validation

Download the listed candidates' CODiS 全項逐日月報表 into `data/raw/weather/` using filenames `<station_id>-YYYY-MM.csv` with the original two header rows. Start with the five distinct rank-1 stations. If necessary, collect additional candidates. Run:

```sh
python src/preprocessing/validate_weather.py
```

The validator measures the proportion of expected calendar days with all four valid weather features (Temperature, RH, Precp, WS). Missing files are pending, not rejected. Trace precipitation T is treated as valid for quality checking; its numerical approximation is not a cleaned dataset. Temperature validity range -50 to 60 °C is a configurable-in-code sanity check, not an official CODiS standard. The nearest candidate with at least 95% joint completeness and within 10 km qualifies, once closer candidates have been resolved. A final mapping is only emitted if all six air-quality stations qualify. Distance alone does not guarantee similar terrain or microclimate; review altitude and local environment before adopting the final mapping.

The supplied archive contains the actual station tables and computed geographic results. Historical weather data for these stations have not yet been collected. No final station mapping or integrated dataset has been produced. Urban/suburban classification is defined by the project in config/region_mapping.csv; it is not an official classification. No PM2.5 data are necessary for this spatial step.

## Automated historical weather collection

```sh
python -m pip install -r requirements-spatial.txt
python src/preprocessing/collect_weather.py --plan
python src/preprocessing/collect_weather.py --station-id C0F9M0 --month 2025-11
python src/preprocessing/collect_weather.py
```

The script queries the CODiS web endpoint using one request per station/month. It first collects the five distinct rank-1 stations, validates the four required features, then only collects next-ranked pending candidates when nearer stations fail. Use `--rank1-only` to stop after the first pass. The minimum delay is 2 seconds; HTTP 401/403/429 stops collection rather than bypassing restrictions. Other transient errors are retried; rerun to resume. Check CODiS usage rules before running; official bulk download is available with login.

The full returned JSON is retained in `data/raw/weather/api_json/`. Generated CSVs have two headers compatible with the existing quality validator but contain only the four required features and day number, not all fields in the website's report. Successful empty reports retain no observations; HTTP or schema failures remain pending. Raw values are preserved in the JSON, including missing codes.

Source for endpoint/payload and response structure: https://github.com/t0mst0ne/TW_CODIS/blob/main/download_all_codis.py ; official site: https://codis.cwa.gov.tw/StationData . The endpoint is an internal web interface and may change. Live connection could not be tested in this environment (DNS unavailable); plan mode and offline fixture parser/fallback tests passed. No actual historical weather data was downloaded.

Run offline tests: `python -m unittest discover -s tests -v`.
