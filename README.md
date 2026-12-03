# 結合氣象與空氣品質歷史資料之時空關聯分析與污染型態探勘

**Spatiotemporal Association Analysis and Pollution Pattern Mining Using Historical Meteorological and Air Quality Data**

國立中興大學（NCHU）｜資料探勘（Data Mining）期末專題

![Dataset v2.0](https://img.shields.io/badge/Dataset-v2.0-blue) ![Python 3.12](https://img.shields.io/badge/Python-3.12-blue) ![Tests 60 passed](https://img.shields.io/badge/Unit%20Tests-60%2F60%20passed-brightgreen) ![Completeness 98.15%](https://img.shields.io/badge/Completeness-98.15%25-brightgreen)

> **Current Status — Data Preprocessing Completed**  
> Integrated Dataset v2.0 的 17 欄正式規格已於 Windows / Python 3.12.10 完成重建、60 項自動化測試及 SHA-256 重現性驗證（2026-12-02）。下一階段為 EDA。Git 發布標籤與剩餘原始月報的獨立稽核尚未確認完成。

| Study Period | AQ Stations | Weather Stations | Full Dataset | Complete-case Dataset | Completeness |
|---|---:|---:|---:|---:|---:|
| 2025/01/01–2025/12/31 | 17 | 16 | 6,205 × 17 | 6,090 × 17 | 98.15% |

## Table of Contents

- [1. Project Overview](#1-project-overview)
- [2. Research Scope](#2-research-scope)
- [3. Data Sources](#3-data-sources)
- [4. Preprocessing Methodology](#4-preprocessing-methodology)
- [5. Repository Structure](#5-repository-structure)
- [6. Getting Started](#6-getting-started)
- [7. Dataset and Data Dictionary](#7-dataset-and-data-dictionary)
- [8. Dataset Quality](#8-dataset-quality)
- [9. Reproducibility and Testing](#9-reproducibility-and-testing)
- [10. Analysis Roadmap](#10-analysis-roadmap)
- [11. Research Limitations](#11-research-limitations)
- [12. Data Attribution](#12-data-attribution)

## 1. Project Overview

本專題整合中央氣象署歷史氣象觀測與環境部 PM2.5 日均值資料，透過空間對齊（Spatial Alignment）、時間對齊（Temporal Alignment）、資料清理（Data Cleaning）及特徵工程（Feature Engineering），建立以 **空品測站 × 日期（AQ station-day）** 為觀測單位的研究資料集。

研究以氣溫、相對濕度、降雨量、風速與 PM2.5 為五項核心數值特徵，探討季節、地理區域與城鄉分類下的污染差異及氣象關聯，並規劃使用分群與關聯規則探勘辨識污染型態。

| Research Question | 預計分析方法 |
|---|---|
| RQ1：PM2.5 是否呈現月別及季節差異？ | Temporal Analysis、Seasonal Statistics |
| RQ2：不同地區與城鄉分類的 PM2.5 是否存在差異？ | Spatial Analysis、Group Comparison |
| RQ3：氣象條件與 PM2.5 具有何種關聯？ | Pearson、Spearman、Scatter Plot |
| RQ4：能否辨識具有共同特徵的污染型態？ | K-means、DBSCAN |
| RQ5：哪些氣象與污染條件經常共同出現？ | Frequent Pattern Mining、Association Rule Mining |

研究問題為待驗證假設，不代表已取得 EDA 或 Data Mining 結論。

## 2. Research Scope

### 2.1 Spatial and temporal coverage

- 研究期間：2025-01-01 至 2025-12-31，共 365 天。
- 研究範圍：新北市、臺中市、屏東縣、花蓮縣。
- 固定空品測站群組：17 個一般站，全年有效率至少 95%，12 個月皆有有效觀測。
- 時間解析度：日；主鍵為 `(aq_station_id, date)`。

| Geographic region | 縣市 | AQ stations | Full rows | Complete rows | 完整率 |
|---|---|---:|---:|---:|---:|
| North | 新北市 | 8 | 2,920 | 2,866 | 98.15% |
| West | 臺中市 | 5 | 1,825 | 1,777 | 97.37% |
| South | 屏東縣 | 3 | 1,095 | 1,083 | 98.90% |
| East | 花蓮縣 | 1 | 365 | 364 | 99.73% |
| **Total** | **四縣市** | **17** | **6,205** | **6,090** | **98.15%** |

地理分類由 `config/preprocessing.json` 的 `county_regions` 定義，為研究自訂分區，非官方空品區或全臺代表性抽樣。

### 2.2 Urbanization and season

| 地區 | Urban | Suburban |
|---|---|---|
| North | 汐止、新店、土城、板橋、新莊、菜寮 | 林口、淡水 |
| West | 忠明、西屯 | 豐原、沙鹿、大里 |
| South | 屏東 | 潮州、恆春 |
| East | 花蓮 | — |

城鄉分類採研究者確認的定性分類，由 `config/region_mapping.csv` 管理（10 個 Urban、7 個 Suburban）。`region_mapping_confirmed` 必須為 `true` 才能正式重現。此分類非官方都市化指標。

| Season | Months |
|---|---|
| Spring | 3–5 |
| Summer | 6–8 |
| Autumn | 9–11 |
| Winter | 12、1、2 |

Winter 為同一曆年的冬月集合，並非連續跨年的冬季。

## 3. Data Sources

| Source | Dataset / content | Local archive |
|---|---|---|
| 環境部 | AQX_P_07 空氣品質監測站基本資料 | `data/raw/stations/aq_stations.json` |
| 環境部 | AQX_P_322 PM2.5 日均值歷史月資料 | `data/raw/air_quality/pm25_2025-MM.json` |
| 中央氣象署 | 氣象測站整合名錄 | `data/raw/stations/weather_stations.csv` |
| 中央氣象署 | CODiS 氣象站日觀測月報 | `data/raw/weather/<station_id>-2025-MM.csv` |
| 中央氣象署 | CODiS 原始 API 回應 | `data/raw/weather/api_json/<station_id>-2025-MM.json` |

原始資料快照包括 12 份全臺 PM2.5 月資料、899 個氣象測站（15 個 Metadata 欄位，排除自動雨量站），以及 26 個候選氣象站的 312 份月報 CSV 與對應的 312 份原始 JSON。測站 Metadata 整合紀錄保留於 `weather_stations_metadata.json`。只有 16 個不重複氣象站實際用於正式整合。

原始檔保留缺測及特殊編碼；正式重現流程不連線、不覆寫原始資料。歷史月資料優先採用官方存檔，避免將現行 API 回傳月份誤作歷史資料。

## 4. Preprocessing Methodology

```mermaid
flowchart TD
    A[Archived AQ observations and metadata] --> B[Historical AQ cohort validation]
    C[Weather station metadata] --> D[Same-county Haversine Top-3 matching]
    B --> D
    D --> E[Weather quality validation and fallback]
    F[Archived weather monthly reports] --> E
    B --> G[PM2.5 cleaning]
    E --> H[Weather cleaning]
    G --> I[Same-date many-to-one join]
    H --> I
    I --> J[Feature engineering]
    J --> K[Dataset validation]
    K --> L[Full dataset: 6205 x 17]
    K --> M[Complete cases: 6090 x 17]
    K --> N[Quality reports and SHA-256 manifest]
```

### 4.1 Historical AQ cohort

以全年歷史資料及現行 Metadata 交叉驗證測站身分、站型與觀測涵蓋，22 個待稽核測站中 17 個納入、5 個排除。交通站三重（67）、永和（70）、臺灣大道（88）與背景站富貴角（84）不符合一般站條件。萬里（3）缺現行 Metadata 且只有 118 個有效日及 4 個有效月，依證據式歷史排除政策處理。56 筆缺名稱或縣市的歷史身分紀錄另存稽核報表；不將空白身分自動視為無關資料。

### 4.2 Spatial alignment and quality-aware fallback

依研究期間、站型與縣市篩選氣象 Metadata：899 站 → 四縣市 290 站 → 符合期間及站型條件 175 站。以 WGS84 座標及 Haversine Distance（地球半徑 6,371 km）計算 17 × 175 距離矩陣，再對同縣市候選站排序。

| Parameter | Value |
|---|---|
| `top_k` | 3 |
| `max_distance_km` | 10 km |
| `min_weather_completeness` | 0.95（至少 347/365 天） |
| `min_aq_completeness` | 0.95 |
| `require_all_months` | true |
| Allowed weather station types | 署屬有人站、自動氣象站、農業站 |
| Matching rule | 同縣市，依距離選擇第一個通過品質門檻的候選站 |

共產生 51 組候選配對、40 個不重複候選氣象站，最終 17 組正式配對。品質門檻以四項氣象特徵同日皆有效計算，而非各欄位完整率的平均值。

<details>
<summary>Final station mapping — 17 組正式配對</summary>

| 地區 | AQ station (ID) | Weather station (ID) | Rank | Distance (km) | Completeness |
|---|---|---|---:|---:|---:|
| North | 汐止 (2) | 汐止 (`C0AH00`) | 1 | 1.811 | 95.89% |
| North | 新店 (4) | 新北 (`466881`) | 1 | 2.371 | 100.00% |
| North | 土城 (5) | 土城 (`C0AD40`) | 1 | 1.237 | 100.00% |
| North | 板橋 (6) | 板橋 (`C0AJ80`) | 1 | 1.016 | 97.53% |
| North | 新莊 (7) | 新莊 (`C0ACA0`) | 1 | 2.078 | 100.00% |
| North | 菜寮 (8) | 蘆洲 (`C0AD30`) | 1 | 2.149 | 100.00% |
| North | 林口 (9) | 新莊 (`C0ACA0`) | 3 | 8.700 | 100.00% |
| North | 淡水 (10) | 淡水 (`466900`) | 1 | 0.055 | 99.73% |
| West | 豐原 (28) | 豐原 (`C0F9M0`) | 1 | 2.233 | 100.00% |
| West | 沙鹿 (29) | 梧棲 (`C0FA30`) | 1 | 5.710 | 96.71% |
| West | 大里 (30) | 臺中 (`467490`) | 2 | 5.161 | 100.00% |
| West | 忠明 (31) | 南屯 (`C0F9U0`) | 1 | 1.693 | 100.00% |
| West | 西屯 (32) | 西屯 (`C0F9T0`) | 1 | 3.131 | 98.08% |
| South | 屏東 (59) | 高雄農改場 (`72Q010`) | 2 | 5.597 | 99.18% |
| South | 潮州 (60) | 潮州 (`C0R220`) | 1 | 2.509 | 100.00% |
| South | 恆春 (61) | 畜試南區分所 (`B2Q810`) | 1 | 1.947 | 100.00% |
| East | 花蓮 (63) | 花蓮 (`466990`) | 1 | 1.437 | 100.00% |

</details>

Rank 1 / 2 / 3 分別為 14 / 2 / 1 組；平均距離 2.873 km，最大距離 8.700 km。新莊及林口共用 `C0ACA0`，因此 17 個空品站對應 16 個不重複氣象站。其餘尚未下載的 14 個候選站不需為本次正式配對額外蒐集。

### 4.3 Data cleaning

| Data | Cleaning rule |
|---|---|
| PM2.5 | 保留有效數值；相同重複觀測去重，衝突值隔離為 NaN |
| Weather | 數值轉換、缺測碼處理、日期及觀測鍵驗證 |
| Rainfall | `T`、`t`、數值 `-9.8` 統一轉為 0.0 mm，雨跡資訊留於中間資料 |
| Missing values | 不插值、不任意平均填補；保留 NaN |

`is_rainfall_trace()` 由品質驗證及氣象清理共用。微量降雨未達量測解析度，0.0 mm 為數值近似，不代表確切無降雨。其他負值或累積於後的特殊編碼不可一律轉為零。正式 CSV 不保留 `rainfall_trace`；`weather_daily.csv`、`merged_dataset.csv` 與 `weather_cleaning_report.csv` 仍可供雨跡稽核。

### 4.4 Temporal alignment and feature engineering

先建立固定的 17 站 × 365 天網格，將 PM2.5 與指定氣象站同日期資料進行 many-to-one join。依日期建立 `month`、`season`，依研究設定建立 `region`、`geographic_region`，最後依統一的 17 欄 Schema 輸出。

Full Dataset 保留全部網格；Complete-case Dataset 僅保留 `temperature`、`humidity`、`rainfall`、`wind_speed`、`pm25` 皆有效的資料列。資料清理與測站配對只在 preprocessing 執行，不於後續 EDA 重複實作。

## 5. Repository Structure

```text
NCHU-CS-DM/
├── config/
│   ├── preprocessing.json
│   └── region_mapping.csv
├── data/
│   ├── raw/
│   │   ├── stations/
│   │   ├── air_quality/
│   │   └── weather/
│   │       └── api_json/
│   ├── interim/                      # 中間資料與稽核報表
│   └── processed/                    # 正式資料集與 Manifest
├── docs/
│   └── DM_FinalProject_Proposal.pdf
├── TimeAndSpaceAnalysis/             # 與資料目錄分開的時空分析專區
│   ├── run_eda.py
│   ├── eda_analysis.py
│   ├── 資料分析方法與結果說明.md
│   ├── figures/                      # 產生的圖表
│   └── tables/                       # 產生的統計表
├── scripts/
│   └── reproduce_preprocessing.py    # 唯一正式離線重現入口
├── src/
│   ├── preprocessing/
│   │   ├── station_selection.py
│   │   ├── preprocessing_common.py
│   │   ├── validate_aq_station_history.py
│   │   ├── collect_air_quality.py
│   │   ├── extract_aq_stations.py
│   │   ├── match_stations.py
│   │   ├── collect_weather.py
│   │   ├── validate_weather.py
│   │   ├── clean_weather.py
│   │   ├── clean_air_quality.py
│   │   ├── merge_dataset.py
│   │   ├── feature_engineering.py
│   │   ├── validate_dataset.py
│   │   └── pipeline.py
│   ├── mining/                       # 待開發
│   └── evaluation/                  # 待開發
├── tests/                           # 7 個測試模組
├── requirements.txt
├── requirements-lock.txt
├── verify.ps1                       # 本機重現性檢查
└── README.md
```

| Component | Responsibility |
|---|---|
| `station_selection.py`、`preprocessing_common.py` | 共用研究政策、Schema、數值規則及驗證工具 |
| `validate_aq_station_history.py`、`collect_air_quality.py` | 歷史群組驗證、原始資料匯入與離線驗證 |
| `extract_aq_stations.py`、`match_stations.py` | 空品站擷取、座標轉換與距離排名 |
| `collect_weather.py`、`validate_weather.py` | 氣象資料蒐集、品質判斷與備援選擇 |
| `clean_weather.py`、`clean_air_quality.py` | 日資料清理 |
| `merge_dataset.py`、`feature_engineering.py` | 同日整合及時空特徵 |
| `validate_dataset.py`、`pipeline.py` | 正式資料集驗證及內部前處理入口 |

## 6. Getting Started

### 6.1 Environment setup (Windows PowerShell)

已驗證環境：Windows 11、Python 3.12.10、Pandas 2.3.3、NumPy 2.0.2、Scikit-learn 1.6.1。

在專案根目錄執行（已有環境可略過建立步驟）：

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-lock.txt
```

### 6.2 Reproduce the final dataset

原始資料與設定已備妥時，只需執行：

```powershell
python scripts/reproduce_preprocessing.py
```

此入口依序驗證歷史群組及 PM2.5 存檔、重新產生候選配對與正式配對、執行清理整合及驗證，成功後才發布 Manifest。無需 API Key 或網路連線。

預期結果：

```text
Final mapping created: 17 stations
[WEATHER] 5840 station-days; 5793 complete; 16 stations
[PM2.5] 6205 station-days; 6136 valid; 0 conflicting days quarantined as NaN
[MERGE] 6205 AQ station-days; many-to-one same-date join
[FEATURES] 6205 full rows; 6090 complete-case rows
[VALIDATION] PASS: 6205 unique station-days, 6090 complete (98.15%)
[DONE] Integrated Dataset v2.0: data/processed/
[PASS] Offline reproduction; manifest: data/processed/reproduction_manifest.json
```

### 6.3 Restore missing archives only when necessary

以下為首次建置或資料缺漏時的輔助命令，不是每次重建必須執行的步驟。

```powershell
# 匯入官方歷史 PM2.5 月檔（替換成實際存檔目錄）
python src/preprocessing/collect_air_quality.py --import-archive "<archive-directory>"
python src/preprocessing/collect_air_quality.py --validate-only

# 驗證歷史群組並建立候選清單
python src/preprocessing/validate_aq_station_history.py
python src/preprocessing/extract_aq_stations.py
python src/preprocessing/match_stations.py
python src/preprocessing/collect_weather.py --plan

# 僅在需要蒐集缺少的氣象資料時執行（會連線）
python src/preprocessing/collect_weather.py
python src/preprocessing/validate_weather.py
```

如需線上 PM2.5 蒐集，依 collector 要求設定 `MOENV_API_KEY`，不得提交金鑰。歷史資料須驗證回傳月份，不應以最新資料代替。不要手動修改正式配對或 processed CSV 以繞過驗證。

## 7. Dataset and Data Dictionary

### 7.1 Released dataset artifacts

| File (under `data/processed/`) | Purpose |
|---|---|
| `integrated_dataset.csv` | 完整站日網格，6,205 × 17，保留缺失值 |
| `integrated_dataset_complete.csv` | 五項核心特徵皆有效，6,090 × 17 |
| `dataset_summary.json` | 版本、日期、測站數及資料品質統計 |
| `reproduction_manifest.json` | 成功驗收標記、輸入與輸出 SHA-256、執行環境 |

### 7.2 Data dictionary — 17 columns

| # | Column | Logical type | Description / unit |
|---:|---|---|---|
| 1 | `date` | Date | 觀測日期，YYYY-MM-DD |
| 2 | `month` | Integer | 月份 1–12 |
| 3 | `season` | Category | Spring / Summer / Autumn / Winter |
| 4 | `aq_station_id` | String | 空品測站 ID |
| 5 | `aq_station_name` | String | 空品測站名稱 |
| 6 | `aq_station_type` | Category | 一般站 |
| 7 | `region` | Category | Urban / Suburban |
| 8 | `geographic_region` | Category | North / West / South / East |
| 9 | `latitude` | Float | 空品站緯度（WGS84，度） |
| 10 | `longitude` | Float | 空品站經度（WGS84，度） |
| 11 | `weather_station_id` | String | 正式氣象測站 ID |
| 12 | `distance_km` | Float | 兩測站 Haversine 距離（km） |
| 13 | `temperature` | Float | 日平均氣溫（°C） |
| 14 | `humidity` | Float | 日平均相對濕度（%） |
| 15 | `rainfall` | Float | 日累計降雨量（mm） |
| 16 | `wind_speed` | Float | 日平均風速（m/s） |
| 17 | `pm25` | Float | PM2.5 日均值（μg/m³） |

CSV 無原生型別，讀取時應明確指定 ID 欄位為字串及日期欄位為日期型別。`rainfall_trace` 不屬正式 Schema，不必在 EDA 中額外刪除。

### 7.3 Usage example

```python
from pathlib import Path
import pandas as pd

root = Path("data/processed")
options = dict(
    dtype={"aq_station_id": "string", "weather_station_id": "string"},
    parse_dates=["date"],
    encoding="utf-8-sig",
)
full = pd.read_csv(root / "integrated_dataset.csv", **options)
complete = pd.read_csv(root / "integrated_dataset_complete.csv", **options)
features = ["temperature", "humidity", "rainfall", "wind_speed", "pm25"]

assert full.shape == (6205, 17)
assert complete.shape == (6090, 17)
assert not full.duplicated(["aq_station_id", "date"]).any()
assert not complete[features].isna().any().any()
assert "rainfall_trace" not in full.columns

# 單變量 EDA：保留各特徵的所有有效值
print(full[features].describe())

# 多變量分析：使用相同完整樣本集合
print(complete[features].corr(method="spearman"))

# 分區描述統計（測站日加權，非全臺人口加權）
print(full.groupby("geographic_region")["pm25"].agg(["count", "mean", "median"]))
```

## 8. Dataset Quality

### 8.1 Final acceptance statistics

| Metric | Dataset v2.0 |
|---|---:|
| Expected AQ station-days | 6,205 |
| Valid PM2.5 station-days | 6,136 (98.89%) |
| Invalid / missing PM2.5 | 52 / 17 |
| Complete weather station-days (16 unique weather stations) | 5,793 / 5,840 |
| Complete weather features (after AQ join) | 6,158 / 6,205 (99.24%) |
| Complete-case rows | 6,090 (98.15%) |
| Incomplete rows | 115 (1.85%) |
| Conflicting PM2.5 days | 0 |
| Duplicate primary keys | 0 |
| Final columns | 17 |

氣象站日與空品站日為不同統計單位：共用氣象站在整合後會依空品站數出現多次。

### 8.2 Missing value analysis

| Feature | Valid rows | Missing rows | Valid rate |
|---|---:|---:|---:|
| Temperature | 6,177 | 28 | 99.55% |
| Humidity | 6,186 | 19 | 99.69% |
| Rainfall | 6,188 | 17 | 99.73% |
| Wind Speed | 6,175 | 30 | 99.52% |
| PM2.5 | 6,136 | 69 | 98.89% |

僅 PM2.5 缺失 68 筆、僅氣象特徵缺失 46 筆、兩者皆缺失 1 筆，共 115 筆。各特徵缺失筆數不可直接相加作為刪除筆數。

### 8.3 Version history

| Metric | v1.1 | v2.0 初版 | v2.0 最終版 |
|---|---:|---:|---:|
| AQ stations | 5 | 17 | 17 |
| Weather stations | 5 | 16 | 16 |
| Full rows | 1,825 | 6,205 | 6,205 |
| Complete rows | 1,777 | 6,071 | 6,090 |
| Completeness | 97.37% | 97.84% | 98.15% |
| Columns | 17 | 18 | 17 |

v2.0 擴充至四縣市並加入 `geographic_region`；雨跡修正後，淡水、新店、大里、花蓮改配較近且通過品質門檻的有人站，完整樣本增加 19 筆。最後僅移除正式輸出的雨跡旗標，核心數值及樣本數不變。臺中最終版大里的氣象配對已不同於 v1.1，不應宣稱兩版氣象數值完全一致。

## 9. Reproducibility and Testing

### 9.1 Acceptance checks

2026-12-02 本機 Windows 驗收：

| Test | Result |
|---|---|
| Unit tests | 60/60 PASS（61.099 s） |
| Historical AQ cohort | PASS |
| Weather mapping | 17/17 resolved |
| Full dataset integrity | PASS |
| Final schema | 17 columns |
| Offline reproduction | PASS |
| Manifest SHA-256 comparison | True |

```powershell
python -m unittest discover -s tests -v
python scripts/reproduce_preprocessing.py
.\verify.ps1
Get-Content data/processed/dataset_summary.json
```

`verify.ps1` 應比較相同版本、相同輸入與環境的兩次重建，不以程式變更前的 Manifest 比對新版。若沒有本機驗證腳本，可用以下方式重現其核心檢查：

```powershell
python scripts/reproduce_preprocessing.py
if ($LASTEXITCODE -ne 0) { throw 'Reproduction failed' }
$before = (Get-FileHash data/processed/reproduction_manifest.json -Algorithm SHA256).Hash
python scripts/reproduce_preprocessing.py
if ($LASTEXITCODE -ne 0) { throw 'Reproduction failed' }
$after = (Get-FileHash data/processed/reproduction_manifest.json -Algorithm SHA256).Hash
if ($before -ne $after) { throw 'Manifest mismatch' }
Write-Output $true
```

Manifest 保存設定、原始資料、前處理與測試程式、依賴清單、實際 Python/套件環境及輸出雜湊。成功標記只在全部階段通過後產生；若失敗，不應使用殘留的舊 CSV 作為新發布。雜湊一致代表可重現性，不代表官方原始觀測必然正確。

### 9.2 Audit outputs and troubleshooting

| Situation | Inspect |
|---|---|
| 歷史群組 REVIEW | `aq_station_history_summary.json`、`aq_station_selection_report.csv`、`aq_station_identity_anomalies.csv` |
| PM2.5 月檔異常 | `air_quality_collection_report.csv`、`aq_station_monthly_coverage.csv` |
| 氣象配對未解析 | `station_candidates_validated.csv`、`weather_quality_report.csv` |
| 缺失或衝突資料 | `dataset_missing_rows.csv`、`pm25_conflicts.csv`、`dataset_quality_report.csv` |
| 雨跡編碼 | `weather_daily.csv`、`weather_cleaning_report.csv` 與 raw JSON/CSV |
| SHA-256 不一致 | Manifest 的 `inputs_sha256`、`outputs_sha256`、`packages`、`python`、`platform` |

上述稽核檔案均位於 `data/interim/`，Manifest 位於 `data/processed/`。`Final mapping pending historical data validation` 在候選產生階段為正常訊息；必須在品質驗證階段解析 17 站才可繼續。

### 9.3 Release procedure

正式技術驗收已通過。發布前確認剩餘原始月報稽核、資料使用條件及 Git staged diff，排除 `.env`、金鑰、虛擬環境與暫存檔。確認無誤後建立 commit，並建議標記 `dataset-v2.0`：

```powershell
git status --short
git diff --cached --stat
# 先將確認可發布的檔案加入 staging，再提交
git commit -m "feat(preprocessing): finalize reproducible multi-region dataset v2.0"
git tag -a dataset-v2.0 -m "6205 rows, 6090 complete cases, 17 columns; 60 passing tests"
```

此處為發布操作指引，不代表標籤已建立或推送。

## 10. Analysis Roadmap

| Stage | Status | Expected outputs |
|---|---|---|
| Data Preprocessing | 技術驗收完成 | Dataset v2.0、品質報表、Manifest |
| Exploratory Data Analysis | 基礎分析完成 | 季節／地區比較圖、PM2.5 與氣象 Spearman 相關、統計表 |
| Data Mining | Planned | K-means、DBSCAN、頻繁樣式、關聯規則 |
| Evaluation | Planned | Silhouette、分群穩定性、Support / Confidence / Lift、研究解釋 |
| Final Report & Presentation | Planned | 分析圖表、研究發現、限制與結論 |

執行基礎分析與產圖：

```powershell
python .\TimeAndSpaceAnalysis\run_eda.py
```

預設讀取 `data/processed/integrated_dataset.csv`，產生季節 × PM2.5、季節 × 氣象、地區 × PM2.5、地區 × 氣象四組比較圖，以及 PM2.5 與氣象特徵的 Spearman 相關熱圖。圖表中的點是每個空品站在該季節或全年期間的平均值；箱型圖呈現站點間差異，菱形為站點平均。原始日觀測的有效筆數、平均數、中位數及標準差另存統計表。分析程式、圖表與統計表集中於 `TimeAndSpaceAnalysis/`，不寫入資料目錄。

此處採站點平均作為比較單位，避免將同一測站的每日觀測誤解為獨立樣本；區域站數不均（尤其花蓮僅一站）及氣象站共用仍限制解讀。Spearman 熱圖使用五項特徵皆完整的同一批觀測。所有圖表均為描述性關聯，不作因果推論或顯著性結論。此 EDA 不取代後續進階分析：分群前依演算法需要進行尺度標準化，關聯規則所需離散化另於分析階段執行，不修改正式資料集。若進行預測，資料切分須考量時間與測站依賴性。

## 11. Research Limitations

- 四區樣本數不均衡，花蓮僅一個空品站；區域統計不等同全臺代表性結果，應補充等區權重敏感度分析。
- 新莊與林口共用氣象站；同站及相鄰日期觀測可能相關，不應將每筆 station-day 視為獨立樣本。
- 城鄉分類為研究自訂定性分類；歷史搬遷、實際啟停日期及所有觀測旗標語義尚未完整核實。
- 完整樣本篩選可能造成選擇偏差；分析時保留 Full Dataset 進行缺失分布檢查。
- 微量降雨以 0.0 mm 近似，無法保留精確雨量；中間稽核旗標仍可追溯。
- 已抽查臺中 7 站的 84 組 CSV/JSON 月報，確認數值雨跡解析問題並修正；其餘 19 站的 228 組原始月報尚未取得獨立逐日比對結果。品質驗證與重現性驗證不應替代原始資料稽核。
- 相關性與探勘結果僅代表觀測關聯，不直接推論污染成因。

## 12. Data Attribution

- [環境部資料開放平台](https://data.moenv.gov.tw/)：AQX_P_07、AQX_P_322。
- [中央氣象署 CODiS 氣候觀測資料查詢服務](https://codis.cwa.gov.tw/StationData)：氣象觀測日資料。
- [中央氣象署測站站況資訊](https://hdps.cwa.gov.tw/static/state.html)：氣象測站 Metadata。
- [CODiS 觀測資料說明](https://codis.cwa.gov.tw/pdf_data/Readme.pdf)：特殊觀測符號。
- [地面測站資料格式異動說明（大氣研究資料庫）](https://asrad.pccu.edu.tw/dbar/2023%E5%B9%B412%E6%9C%88%E8%B5%B7%EF%BC%8C%E6%B0%A3%E8%B1%A1%E7%BD%B2%E5%9C%B0%E9%9D%A2%E6%B8%AC%E7%AB%99%E8%B3%87%E6%96%99%E6%A0%BC%E5%BC%8F%E7%95%B0%E5%8B%95%E3%80%82/)：數值雨跡編碼。

本專題為學術研究用途，原始資料之授權與再散布條件依各來源規定，不自行宣告第三方資料的授權。CODiS 網頁內部資料端點可能變動，故以保存的原始回應與月報支援離線重現。

-------------------------

# PM2.5 群組差異分析（ANOVA Family）

本分支存放 `anova_analysis.py` 及其執行結果圖表，針對 Dataset v2.0（`n = 6,136` 筆有效測站日觀測值）進行 PM2.5 的群組差異統計檢定，回應以下研究問題：

- **RQ1（時間維度）**：PM2.5 濃度在不同季節（`season`）與月份（`month`）之間是否存在顯著差異？
- **RQ2（空間維度）**：PM2.5 濃度在不同地理區域（`geographic_region`：North / West / South / East）及城鄉類型（`region`：Urban / Suburban）之間是否存在顯著差異？
- **Experiment A 支援函式**：提供 `compare_clusters()` 供比較不同氣象分群之間的 PM2.5 差異。

---

## 分析架構（三層檢定設計）

`anova_analysis.py` 採用三層互補設計，兼顧母數／無母數檢定、變異數齊性與重複測量問題：

1. **Layer 1 — 單因子檢定（One-way tests on station-days, `n = 6,136`）**
   - 同時計算 Classic ANOVA、Welch's ANOVA（不假設變異數齊性）、Kruskal-Wallis H 檢定（無母數）與 Brown-Forsythe / Levene 變異數齊性檢定。
   - 計算效果量（$\eta^2$、$\omega^2$、$\epsilon^2_{\text{KW}}$）並以 Games-Howell 與 Dunn-Holm 進行事後兩兩比較。
   - 同步於原始尺度（`pm25`）與對數轉換尺度（`log_pm25 = log1p(pm25)`）上檢定。
2. **Layer 2 — 雙因子變異數分析（Two-way ANOVA on `log_pm25`, Type II SS）**
   - 檢定 `season × geographic_region` 與 `season × region` 的主效應與交互作用（因各組樣本數不平衡，採用 Type II 平方和）。
3. **Layer 3 — 強健性驗證（Robustness against pseudo-replication）**
   - 將資料聚合為測站-月均值（`station-month means`, `n = 204`）重跑單因子與雙因子檢定，避免同測站日資料相依造成偽重複（pseudo-replication）。
   - 建立以測站為隨機截距的線性混合模型（Linear Mixed Model: `log_pm25 ~ C(season) + C(geographic_region) + C(region)`）。

---

## 主要分析結果

### 1. 單因子檢定摘要（`pm25` 原始尺度，`n = 6,136`）

| 因子 (`factor`) | 組數 (`k`) | Welch's $F$ | Welch $p$ | Kruskal $p$ | $\omega^2$ | $\epsilon^2_{\text{KW}}$ |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `season` | 4 | 492.96 | $3.52 \times 10^{-264}$ | $1.45 \times 10^{-200}$ | 0.1469 | 0.1511 |
| `month` | 12 | 160.74 | $6.07 \times 10^{-278}$ | $1.72 \times 10^{-238}$ | 0.1884 | 0.1865 |
| `geographic_region` | 4 | 217.36 | $1.30 \times 10^{-118}$ | $3.25 \times 10^{-72}$ | 0.0475 | 0.0545 |
| `region` (Urban vs Suburban) | 2 | 1.46 | 0.2265 | 0.6952 | 0.0001 | 0.0000 |

- **季節與月份（RQ1）**：PM2.5 呈現明顯季節性，春季（平均 14.66 μg/m³）與冬季（14.47 μg/m³）顯著高於秋季（10.80 μg/m³）與夏季（8.06 μg/m³）；Games-Howell 事後檢定顯示除了春、冬之間無顯著差異（$p_{\text{adj}} = 0.905$）外，其餘季節兩兩比較皆達顯著（$p_{\text{adj}} < 10^{-12}$）。
- **地理區域與城鄉差異（RQ2）**：西部（13.46 μg/m³）與南部（13.01 μg/m³）平均高於北部（11.34 μg/m³），東部最低（7.08 μg/m³）；Urban（11.91 μg/m³）與 Suburban（12.13 μg/m³）之間則無顯著差異（$p = 0.2265$）。

### 2. 雙因子交互作用與強健性驗證

- **雙因子 ANOVA（`log_pm25`）**：`season × geographic_region` 交互作用顯著（$F(9, 6120) = 26.79, p = 6.55 \times 10^{-46}, \text{partial }\eta^2 = 0.0379$），顯示不同季節在各地理區域的變化幅度並不相同。
- **測站-月均值強健性檢定（`n = 204`）**：`season`（Welch $F = 56.07, p = 1.51 \times 10^{-21}, \omega^2 = 0.3301$）與 `geographic_region`（Welch $F = 33.79, p = 1.34 \times 10^{-12}, \omega^2 = 0.0961$）依然高度顯著，而 `region` 仍不顯著（$p = 0.7530$）。

---

## 結果圖表

### 各因子 PM2.5 分布箱型圖（含平均數菱形標記）
![PM2.5 Boxplots by Factor](figures/anova_boxplots.png)

### 季節 × 地理區域交互作用圖
![Season x Geographic Region Interaction](figures/anova_interaction_season_geo.png)

### 殘差常態性 Q-Q 圖（原始尺度 vs 對數轉換尺度）
![Q-Q Plot of Residuals](figures/anova_qq_residuals.png)

---

## 檔案結構與執行方式

```text
.
├── README.md
├── anova_analysis.py
└── figures/
    ├── anova_boxplots.png
    ├── anova_interaction_season_geo.png
    └── anova_qq_residuals.png
```

> 若要在完整專案目錄下重新執行分析（需先切換至包含 `data/processed/integrated_dataset.csv` 的環境，並將 `anova_analysis.py` 置於 `src/eda/`）：
> ```bash
> python src/eda/anova_analysis.py
> ```
