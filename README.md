# 結合氣象與空氣品質歷史資料之時空關聯分析與污染型態探勘

**Spatiotemporal Association Analysis and Pollution Pattern Mining Using Historical Weather and Air Quality Data**

NCHU CS ｜ DM（Data Mining）Final Project

![Dataset](https://img.shields.io/badge/Dataset-v1.0-blue) ![Python](https://img.shields.io/badge/Python-3.12-blue) ![Tests](https://img.shields.io/badge/Unit%20Tests-9%2F9%20passed-brightgreen) ![Completeness](https://img.shields.io/badge/Completeness-94.98%25-brightgreen)

> **目前進度：Data Preprocessing 已完成。** Integrated Dataset v1.0 已正式產生並通過驗證（2026-11-29）。EDA、Clustering、Association Rule Mining 與 Anomaly Detection 為後續開發項目。

## Table of Contents

- [1. Project Overview](#1-project-overview)
- [2. Research Scope](#2-research-scope)
- [3. Data Sources](#3-data-sources)
- [4. Methodology](#4-methodology)
- [5. Project Structure](#5-project-structure)
- [6. Environment Setup](#6-environment-setup)
- [7. Reproduce the Dataset](#7-reproduce-the-dataset)
- [8. Data Dictionary](#8-data-dictionary)
- [9. Dataset Quality and Results](#9-dataset-quality-and-results)
- [10. Preliminary Findings](#10-preliminary-findings)
- [11. Usage Examples](#11-usage-examples)
- [12. Testing and Troubleshooting](#12-testing-and-troubleshooting)
- [13. Future Work](#13-future-work)
- [14. Limitations and Reproducibility](#14-limitations-and-reproducibility)
- [15. Data Attribution](#15-data-attribution)

## 1. Project Overview

本專題整合中央氣象署歷史氣象觀測資料與環境部 PM2.5 日均值資料，透過空間對齊（Spatial Alignment）、時間對齊（Temporal Alignment）、資料清理（Data Cleaning）及特徵工程（Feature Engineering），建立以「空品測站 × 日期」為觀測單位的研究資料集。

後續將透過 Exploratory Data Analysis（EDA）、Correlation Analysis、Clustering、Association Rule Mining 與 Anomaly Detection，探討臺中市空氣污染與氣象條件、季節及地區的關聯。

### Research Questions

| ID | 研究問題 | 預計分析方法 |
| --- | --- | --- |
| RQ1 | PM2.5 日均值是否具有月份及季節差異？ | Time Series、Seasonal Analysis |
| RQ2 | 市區與郊區、不同測站的污染濃度有何差異？ | Spatial / Regional Analysis、Sensitivity Analysis |
| RQ3 | 哪些氣象特徵與 PM2.5 關聯較高？ | Pearson、Spearman Correlation |
| RQ4 | 是否可識別不同的氣象與污染組合型態？ | K-means、Silhouette Score |
| RQ5 | 哪些氣象、季節與地區條件經常共同出現在高污染觀測中？ | Discretization、Apriori、FP-Growth |
| RQ6 | 是否存在異常污染事件或特殊氣象污染組合？ | IQR、Isolation Forest |

## 2. Research Scope

| Parameter | Value |
| --- | --- |
| Study Area | 臺中市（Taichung City） |
| Study Period | 2025-11-01 ～ 2026-10-31（含首尾日期） |
| Duration | 365 days / 12 months |
| Temporal Resolution | Daily（臺灣當地日期，UTC+8） |
| AQ Stations | 6（5 一般站、1 交通站） |
| Candidate Weather Stations | 49 |
| Selected Weather Stations | 5 |
| Weather Features | Temperature、RH、Precp、WS |
| Pollutant | PM2.5（日均值） |
| Primary Key | `aq_station_id` + `date` |
| Expected AQ Station-days | 6 × 365 = 2,190 |
| Dataset Version | 1.0 |

### 2.1 Season Mapping

| Season | Months |
| --- | --- |
| Spring（春） | March–May |
| Summer（夏） | June–August |
| Autumn（秋） | September–November |
| Winter（冬） | December–February |

季節定義儲存於 `config/preprocessing.json`。

### 2.2 Region Mapping and Final Station Mapping

| AQ ID | 空品測站 | 測站類型 | Region | 氣象測站 | Weather ID | Distance (km) |
| --- | --- | --- | --- | --- | --- | ---: |
| 28 | 豐原 | 一般站 | Suburban | 豐原 | C0F9M0 | 2.233 |
| 29 | 沙鹿 | 一般站 | Suburban | 梧棲 | C0FA30 | 5.710 |
| 30 | 大里 | 一般站 | Suburban | 大里 | C0F9N0 | 2.460 |
| 31 | 忠明 | 一般站 | Urban | 南屯 | C0F9U0 | 1.693 |
| 32 | 西屯 | 一般站 | Urban | 西屯 | C0F9T0 | 3.131 |
| 88 | 臺灣大道 | 交通站 | Urban | 西屯 | C0F9T0 | 2.774 |

- 使用 `config/region_mapping.csv` 作為地區分類的主要設定來源。
- Urban / Suburban 為本研究的操作型定義（operational definition），並非官方都市化程度分類。
- 六個空品站均採用 Rank 1 氣象候選站。西屯與臺灣大道共用西屯氣象站，兩站的 PM2.5 觀測仍各自獨立儲存。

## 3. Data Sources

| Source | Dataset / Product | Content | Local Format |
| --- | --- | --- | --- |
| 中央氣象署（CWA） | [CODiS 氣候觀測資料查詢服務](https://codis.cwa.gov.tw/StationData) | 測站基本資料、全項逐日月報表 | CSV、API JSON |
| 環境部（MOENV） | [AQX_P_07 空氣品質監測站基本資料](https://data.moenv.gov.tw/dataset/detail/AQX_P_07) | 測站 ID、名稱、類型、座標 | JSON |
| 環境部（MOENV） | [AQX_P_322 PM2.5 日均值（每日提供）](https://data.moenv.gov.tw/dataset/detail/AQX_P_322) | PM2.5 日平均濃度 | 每月 JSON |

### Raw Data Requirements

| Path | Expected Content |
| --- | --- |
| `data/raw/stations/aq_stations.json` | 全臺空品站基本資料（本次來源含 80 站） |
| `data/raw/stations/taichung_weather_stations.csv` | 臺中 49 個候選氣象站 |
| `data/raw/weather/<station_id>-YYYY-MM.csv` | 5 站 × 12 個月，共 60 份逐日 CSV |
| `data/raw/weather/api_json/` | 自動下載時保留的氣象 API 回應 |
| `data/raw/air_quality/pm25_YYYY-MM.json` | 2025-11 至 2026-10，共 12 份 JSON |

氣象 CSV 使用中文及英文兩列標題；自動下載程式產生的 CSV 僅包含日期及四項研究所需特徵。PM2.5 原始封存資料保留全臺紀錄，不在下載階段破壞性修改原始數值。前處理僅分析指定六站。

## 4. Methodology

```mermaid
flowchart TD
    A[Weather Station Metadata] --> C[Spatial Alignment]
    B[AQ Station Metadata] --> C
    C --> D[Haversine Distance / Top-K]
    D --> E[Weather Collection and Quality Validation]
    E --> F[Final Station Mapping]
    G[MOENV Monthly JSON Archives] --> H[PM2.5 Collection and Audit]
    E --> I[Weather Cleaning]
    H --> J[PM2.5 Cleaning]
    F --> K[Spatial and Temporal Join]
    I --> K
    J --> K
    K --> L[Feature Engineering]
    L --> M[Dataset Validation]
    M --> N[Full Dataset]
    M --> O[Complete-case Dataset]
    N -.-> P[EDA and Data Mining - Planned]
    O -.-> P
```

### 4.1 Spatial Alignment

1. 讀取空品站及氣象站 Metadata，篩選臺中市及研究期間開始前已設立的候選氣象站。
2. 將 AQ Metadata 的 TWD97 地理座標（EPSG:3824）轉為 WGS84（EPSG:4326），統一座標系統。
3. 使用 Haversine Distance 計算空品站與候選氣象站的球面距離（地球半徑取 6,371 km）。
4. 依距離排序，保留每站前三名候選氣象站（Top-K = 3）。
5. 檢查距離與資料品質，選擇符合條件的最近氣象站。

Haversine distance：

$$
a = \sin^2\left(\frac{\Delta\phi}{2}\right) + \cos\phi_1\cos\phi_2\sin^2\left(\frac{\Delta\lambda}{2}\right)
$$

$$
d = 2R\arcsin(\sqrt{a})
$$

其中緯度 $\phi$、經度 $\lambda$ 皆以 radians 表示，$R=6371$ km。

| Configuration | Value |
| --- | --- |
| `top_k` | 3 |
| `max_distance_km` | 10.0 |
| `min_weather_completeness` | 0.95 |
| `weather_station_types` | 署屬有人站、自動氣象站、農業站 |

氣象聯合完整率（Joint Completeness）定義為：

$$
C_w = \frac{\text{days with all four valid weather features}}{\text{expected calendar days}}
$$

缺少檔案的候選站屬於待驗證（pending），不等同資料品質不合格。本次五個 Rank 1 氣象站皆通過 95% 門檻，不需下載 Rank 2 / 3 備援站。

### 4.2 Historical Data Collection

- 氣象：`collect_weather.py` 先下載不同的 Rank 1 氣象站月報，再依品質檢查結果決定是否需要備援站。支援快取、續傳、重試及請求間隔。
- 空品：由環境部官方網站批次下載 12 個月份 JSON，再以 `collect_air_quality.py --import-archive` 自動辨識月份、重新命名、驗證及產生稽核報表。
- PM2.5 即時 API 雖保留下載功能，但本專題實測 `year_month` 參數曾回傳錯誤月份（2026-11-27 而非 2025-11）。因此 v1.0 的正式重現流程採用官方歷史封存資料匯入，而非依賴該 API。

### 4.3 Data Cleaning

| Issue | Processing Rule |
| --- | --- |
| PM2.5 篩選 | `siteid`、觀測日期、`itemid=33`，驗證 PM2.5 與單位 |
| 重複 PM2.5 | 同站同日相同有效濃度合併為一筆 |
| PM2.5 數值衝突 | 多個不同有效值，或有效值與無效值混合：標記 conflict、設為 NaN、輸出稽核報表 |
| PM2.5 缺失／無效 | 無觀測列為 missing；有列但數值無效為 invalid；皆保留 NaN |
| PM2.5 數值檢查 | 有限數值且非負，不設任意污染上限 |
| 氣象無效值 | `x`、`--`、`/` 及已知 sentinel（如 -99、-9999、9999）等轉為 NaN |
| 氣象合理範圍 | 氣溫 -50～60°C、濕度 0～100%、雨量及風速非負；為程式 QC 規則，非官方標準 |
| 微量降雨 `T/t` | 數值近似為 0 mm，保留 `rainfall_trace=True`；無效雨量的 flag 留空 |
| 氣象重複日期 | 拒絕並停止執行 |
| 日期缺口 | 建立完整 station-day grid，以 NaN 保留不存在的觀測 |
| 缺少整份月檔／錯誤月份 | 視為輸入錯誤，停止 Pipeline |
| Imputation / Scaling | 前處理不填補、不標準化；依下游演算法另行處理 |
| Outliers | 合理範圍內的極端觀測保留，供後續異常分析 |

`pm25_status` 保留於中間檔與稽核報表（valid / missing / invalid / conflict），不包含在最終 17 欄資料集內。

### 4.4 Temporal Alignment

以空品站及完整日期索引為主表，先依 `aq_station_id` 合併 `station_mapping.csv`，再依 `weather_station_id` 與 `date` 合併氣象資料。兩次均使用 left join 與 `many_to_one` 驗證，避免 join 造成重複或遺失樣本。

```python
merged = pm25.merge(station_mapping, on="aq_station_id",
                    how="left", validate="many_to_one")
merged = merged.merge(weather_daily, on=["weather_station_id", "date"],
                      how="left", validate="many_to_one")
```

### 4.5 Feature Engineering and Validation

產生 `month`、`season`、`region`，保留測站資訊、WGS84 座標、配對距離及原始物理單位。驗證 schema、主鍵、日期範圍、站點覆蓋、設定一致性、數值範圍、join fidelity 與 complete-case 子集一致性。

輸出兩個版本：Full Dataset 保留完整日期網格；Complete-case Dataset 僅保留五項核心觀測值皆有效的樣本。

## 5. Project Structure

```text
NCHU-CS-DM/
├── README.md
├── requirements-spatial.txt
|── temp/
|   |── README_PM25.md                     # 舊版收集說明（若保留）
|   |── README_PREPROCESSING.md            # 前處理技術說明
|   |── README                             # 舊README.md
|   |── DM_FinalProject_Proposal.pdf       # Final Proposal Report
├── config/
│   ├── preprocessing.json
│   └── region_mapping.csv
├── data/
│   ├── raw/
│   │   ├── stations/
│   │   │   ├── aq_stations.json
│   │   │   └── taichung_weather_stations.csv
│   │   ├── weather/                   # 60 CSV；api_json/（若自動下載）
│   │   └── air_quality/               # 12 JSON
│   ├── interim/
│   │   ├── taichung_aq_stations.csv
│   │   ├── station_distance_matrix.csv
│   │   ├── station_candidates.csv
│   │   ├── weather_download_list.csv
│   │   ├── weather_quality_report.csv
│   │   ├── station_candidates_validated.csv
│   │   ├── station_mapping.csv
│   │   ├── air_quality_collection_report.csv
│   │   ├── weather_daily.csv
│   │   ├── weather_cleaning_report.csv
│   │   ├── pm25_daily.csv
│   │   ├── pm25_cleaning_report.csv
│   │   ├── pm25_conflicts.csv
│   │   ├── merged_dataset.csv
│   │   ├── dataset_quality_report.csv
│   │   └── dataset_missing_rows.csv
│   └── processed/
│       ├── integrated_dataset.csv
│       ├── integrated_dataset_complete.csv
│       └── dataset_summary.json
├── src/
│   ├── preprocessing/
│   │   ├── extract_aq_stations.py
│   │   ├── match_stations.py
│   │   ├── collect_weather.py
│   │   ├── validate_weather.py
│   │   ├── collect_air_quality.py
│   │   ├── preprocessing_common.py
│   │   ├── clean_weather.py
│   │   ├── clean_air_quality.py
│   │   ├── merge_dataset.py
│   │   ├── feature_engineering.py
│   │   ├── validate_dataset.py
│   │   └── pipeline.py
│   ├── eda/                           # Planned
│   ├── mining/                        # Planned
│   └── evaluation/                    # Planned
├── tests/
│   ├── test_collect_weather.py
│   ├── test_collect_air_quality.py
│   └── test_preprocessing_pipeline.py
└── outputs/
    ├── figures/
    └── tables/
```


## 6. Environment Setup

### Requirements

正式前處理已於 Windows / Python 3.12 環境執行成功。現有 `requirements-spatial.txt` 包含：

| Package | Purpose |
| --- | --- |
| pandas | DataFrame、CSV、Join 與統計 |
| numpy | 數值計算與驗證 |
| pyproj | 座標系統轉換 |
| requests | 氣象與空品 HTTP 資料收集 |
| scikit-learn | 已列於依賴；供後續模型分析 |

目前依賴檔未鎖定套件版本；如需精確重現環境，可在正式環境額外保存 `python -m pip freeze > requirements-lock.txt`。

### Windows (PowerShell)

於專案根目錄執行：

```powershell
python --version
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-spatial.txt
```

若 PowerShell 禁止啟用腳本，可不啟用 venv，直接使用 `.\.venv\Scripts\python.exe` 取代以下的 `python` 命令。

### Linux / WSL / macOS

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-spatial.txt
```

跨平台環境的完整端到端正式執行尚未全部驗證；文字檔讀寫應明確指定 UTF-8 / UTF-8-SIG。

## 7. Reproduce the Dataset

### 7.1 Quick Start（已有原始資料與最終測站配對）

確認兩份 config、`data/interim/station_mapping.csv`、60 份氣象 CSV 及 12 份 PM2.5 JSON 皆已存在。若已有這些資料，無須重新下載或重算配對。

```powershell
python -m pip install -r requirements-spatial.txt
python -m unittest discover -s tests -p test_preprocessing_pipeline.py -v
python src/preprocessing/pipeline.py
Get-Content data/processed/dataset_summary.json
```

預期 v1.0 正式執行結果（相同輸入與設定）：

```text
[WEATHER] 1825 station-days; 1815 complete; 5 stations
[PM2.5] 2190 station-days; 2090 valid; 0 conflicting days quarantined as NaN
[MERGE] 2190 AQ station-days; many-to-one same-date join
[FEATURES] 2190 full rows; 2080 complete-case rows
[VALIDATION] PASS: 2190 unique station-days, 2080 complete (94.98%)
[DONE] Integrated Dataset v1.0: data/processed/
```

### 7.2 Full Reproduction（從原始來源開始）

#### Step 1 — 準備設定與 Metadata

將 [Data Sources](#3-data-sources) 所列測站資料放入 `data/raw/stations/`，保留專案原有的 49 站氣象 CSV 與 AQ JSON（或以相同 schema 重建）。這兩份 Metadata 的收集及整理為前置步驟，現有 Pipeline 不會自動擷取全國測站清單。

確認 `config/preprocessing.json` 內容：

```json
{
  "county": "臺中市",
  "start_date": "2025-11-01",
  "end_date": "2026-10-31",
  "top_k": 3,
  "max_distance_km": 10.0,
  "min_weather_completeness": 0.95,
  "weather_station_types": ["署屬有人站", "自動氣象站", "農業站"],
  "weather_features": ["Temperature", "RH", "Precp", "WS"],
  "season_mapping": {
    "1": "Winter", "2": "Winter", "3": "Spring", "4": "Spring",
    "5": "Spring", "6": "Summer", "7": "Summer", "8": "Summer",
    "9": "Autumn", "10": "Autumn", "11": "Autumn", "12": "Winter"
  }
}
```

`config/region_mapping.csv`：

```csv
aq_station_id,aq_station_name,region
28,豐原,Suburban
29,沙鹿,Suburban
30,大里,Suburban
31,忠明,Urban
32,西屯,Urban
88,臺灣大道,Urban
```

#### Step 2 — 空間對齊與候選站計算

```powershell
python src/preprocessing/extract_aq_stations.py
python src/preprocessing/match_stations.py
```

產生 AQ 站點清單、6 × 49 距離矩陣、Top-K 候選及氣象下載清單。

#### Step 3 — 氣象資料下載及驗證

```powershell
# 預覽下載計畫（不發送 HTTP 請求）
python src/preprocessing/collect_weather.py --plan

# 可選：先測試單一測站、單一月份
python src/preprocessing/collect_weather.py --station-id C0F9M0 --month 2025-11

# 自動下載、品質檢查與備援站處理
python src/preprocessing/collect_weather.py

# 重新驗證本機氣象資料及產生最終配對
python src/preprocessing/validate_weather.py
```

氣象收集程式的 CODiS web endpoint 可能隨網站更新而改變。若無法下載，可透過官方網站取得逐日月報表，保留兩列標題，並依 `<station_id>-YYYY-MM.csv` 命名後重新驗證。下載前應遵守資料來源使用規範；勿規避存取或頻率限制。

#### Step 4 — PM2.5 歷史資料匯入

前往 [AQX_P_322](https://data.moenv.gov.tw/dataset/detail/AQX_P_322) 歷史資料下載區，勾選 2025/11–2026/10 共 12 個月份，以 JSON 格式下載。將 JSON 放入同一資料夾（或保留官方 ZIP）。

```powershell
# 預覽月份
python src/preprocessing/collect_air_quality.py --plan

# 使用實際下載資料夾路徑；亦可指定 ZIP 或單個 JSON
python src/preprocessing/collect_air_quality.py --import-archive "$HOME/Downloads/PM25_202510_202611"

# 離線重新驗證全年資料
python src/preprocessing/collect_air_quality.py --validate-only
```

匯入功能不需要 API Key。程式依 `monitordate` 判斷月份、忽略研究範圍外的封存檔，保留已存在且可通過驗證的月檔；`--force` 可替換既有月檔，使用前應先備份。若匯入後仍缺月份，補齊後再次執行 `--validate-only`。

#### Step 5 — 執行完整前處理 Pipeline

```powershell
python src/preprocessing/pipeline.py
```

| Order | Module | Output |
| ---: | --- | --- |
| 1 | `clean_weather.py` | `weather_daily.csv`、`weather_cleaning_report.csv` |
| 2 | `clean_air_quality.py` | `pm25_daily.csv`、`pm25_cleaning_report.csv`、`pm25_conflicts.csv` |
| 3 | `merge_dataset.py` | `merged_dataset.csv` |
| 4 | `feature_engineering.py` | Full Dataset、Complete-case Dataset |
| 5 | `validate_dataset.py` | `dataset_quality_report.csv`、`dataset_missing_rows.csv`、`dataset_summary.json` |
| Orchestrator | `pipeline.py` | 統一執行並發布已驗證的輸出 |

可依序單獨執行前五支模組進行除錯；正式交付建議使用 `pipeline.py`。六支程式均支援 `--root <path>` 指定專案根目錄。

Pipeline 先將輸出寫至暫存目錄，所有階段驗證成功才發布；每個檔案各自原子替換，並非整批檔案的原子交易。請勿同時執行多個 Pipeline。若執行失敗，先前的輸出可能仍存在，不應將其視為本次執行的成果。

#### Step 6 — 檢查輸出

```powershell
(Get-ChildItem data/raw/weather -Filter *.csv).Count
(Get-ChildItem data/raw/air_quality -Filter *.json).Count
Get-ChildItem data/processed/
Get-Content data/processed/dataset_summary.json
Import-Csv data/interim/dataset_quality_report.csv | Format-Table
Import-Csv data/interim/pm25_conflicts.csv | Format-Table
```

Linux / WSL 可使用 `ls data/processed/`、`cat data/processed/dataset_summary.json` 查看輸出。

## 8. Data Dictionary

兩份正式 CSV 皆採 UTF-8 BOM（`utf-8-sig`），日期為 ISO `YYYY-MM-DD`；缺失觀測值以空白儲存，Pandas 讀取後為 NaN / NA。

| Column | Data Type | Unit / Values | Description |
| --- | --- | --- | --- |
| `date` | Date | YYYY-MM-DD | 觀測日期 |
| `month` | Integer | 1–12 | 月份 |
| `season` | Category | Spring / Summer / Autumn / Winter | 季節 |
| `aq_station_id` | String | 28 / 29 / 30 / 31 / 32 / 88 | 空品測站 ID |
| `aq_station_name` | String | 中文名稱 | 空品測站名稱 |
| `aq_station_type` | Category | 一般站 / 交通站 | 測站類型 |
| `region` | Category | Urban / Suburban | 研究地區分類 |
| `latitude` | Float | degree | 空品站 WGS84 緯度 |
| `longitude` | Float | degree | 空品站 WGS84 經度 |
| `weather_station_id` | String | CODiS ID | 配對氣象站 ID |
| `distance_km` | Float | km | 空品站與氣象站距離 |
| `temperature` | Float | °C | 日平均氣溫 |
| `humidity` | Float | % | 日平均相對濕度 |
| `rainfall` | Float | mm/day | 日累積降雨量 |
| `wind_speed` | Float | m/s | 日平均風速 |
| `pm25` | Float | μg/m³ | PM2.5 日均值 |
| `rainfall_trace` | Nullable Boolean | True / False / NA | 微量降雨輔助標記 |

五項核心觀測特徵：`temperature`、`humidity`、`rainfall`、`wind_speed`、`pm25`。其他欄位為時間、地區、測站或品質 Metadata，不應直接視為可標準化的連續數值特徵。

## 9. Dataset Quality and Results

### 9.1 Final Outputs — v1.0

| File | Dimensions / Contents | Recommended Use |
| --- | --- | --- |
| `data/processed/integrated_dataset.csv` | 2,190 × 17 | EDA、Missingness、依分析目的選取有效觀測 |
| `data/processed/integrated_dataset_complete.csv` | 2,080 × 17 | 需要五項核心特徵完整的 Data Mining |
| `data/processed/dataset_summary.json` | Dataset 版本與整體統計 | 驗收、報告 |
| `data/interim/dataset_quality_report.csv` | Overall / Station / Region / Season / Year-Month | 分組品質分析 |
| `data/interim/dataset_missing_rows.csv` | 110 筆不完整觀測 | 缺失值稽核 |
| `data/interim/pm25_conflicts.csv` | 0 筆衝突（僅標題） | 重複觀測衝突稽核 |

### 9.2 Data Quality Summary

| Metric | Count | Completeness |
| --- | ---: | ---: |
| Unique Weather Station-days | 1,825 | — |
| Complete Weather Station-days | 1,815 | 99.45% |
| Expected AQ Station-days | 2,190 | 100.00% |
| AQ rows with all weather features | 2,180 | 99.54% |
| AQ rows with valid PM2.5 | 2,090 | 95.43% |
| Complete-case rows | 2,080 | **94.98%** |
| Incomplete rows | 110 | 5.02%（缺失比例） |
| Duplicate final primary keys | 0 | — |
| PM2.5 conflicting station-days | 0 | — |

PM2.5 收集稽核：六個目標測站原始紀錄 4,690 筆，重複紀錄 2,575 筆，去重後 2,115 個已觀測 station-days，其中 25 筆無效；另有 75 個 station-days 無觀測紀錄。最終 2,090 筆 PM2.5 有效。氣象缺失與 PM2.5 缺失的 10、100 筆樣本沒有重疊，因此共同完整樣本為 2,080 筆。

### 9.3 Feature Missingness

| Feature | Valid | Missing | Completeness |
| --- | ---: | ---: | ---: |
| Temperature | 2,188 | 2 | 99.91% |
| Humidity | 2,188 | 2 | 99.91% |
| Rainfall | 2,189 | 1 | 99.95% |
| Wind Speed | 2,180 | 10 | 99.54% |
| PM2.5 | 2,090 | 100 | 95.43% |

同一筆觀測可能同時缺少多個氣象特徵，不可直接將各欄缺失數量加總為排除樣本數。

### 9.4 Station-Level Completeness

| AQ Station | Expected | PM2.5 Valid | Complete-case | Completeness |
| --- | ---: | ---: | ---: | ---: |
| 豐原 | 365 | 362 | 362 | 99.18% |
| 沙鹿 | 365 | 359 | 356 | 97.53% |
| 大里 | 365 | 355 | 355 | 97.26% |
| 忠明 | 365 | 363 | 356 | 97.53% |
| 西屯 | 365 | 358 | 358 | 98.08% |
| 臺灣大道 | 365 | 293 | 293 | 80.27% |
| **Total** | **2,190** | **2,090** | **2,080** | **94.98%** |

### 9.5 Group-Level Completeness

| Group | Expected | Complete-case | Completeness |
| --- | ---: | ---: | ---: |
| Urban | 1,095 | 1,007 | 91.96% |
| Suburban | 1,095 | 1,073 | 97.99% |
| Spring | 552 | 538 | 97.46% |
| Summer | 552 | 522 | 94.57% |
| Autumn | 546 | 515 | 94.32% |
| Winter | 540 | 505 | 93.52% |

以上數據來自正式 v1.0 `dataset_summary.json`、`dataset_quality_report.csv` 與兩份整合 CSV。已重新讀取 CSV，驗證完整資料集與 complete-case 子集逐筆一致，後者 17 欄皆無缺失值。

## 10. Preliminary Findings

本節為對正式 CSV 的初步描述性分析，**非已完成的 EDA 模組或正式統計推論結果**。

### 10.1 Descriptive Statistics

Complete-case Dataset（n = 2,080），標準差使用 sample standard deviation：

| Feature | Mean | Std | Min | Median | Max |
| --- | ---: | ---: | ---: | ---: | ---: |
| Temperature (°C) | 24.41 | 4.69 | 11.40 | 25.60 | 32.10 |
| Humidity (%) | 76.28 | 8.27 | 45.00 | 76.00 | 99.00 |
| Rainfall (mm) | 4.17 | 16.51 | 0.00 | 0.00 | 247.50 |
| Wind Speed (m/s) | 1.97 | 1.50 | 0.50 | 1.50 | 17.40 |
| PM2.5 (μg/m³) | 13.28 | 6.51 | 0.50 | 12.60 | 37.00 |

### 10.2 Seasonal and Regional PM2.5

使用 Full Dataset 中 PM2.5 有效的 2,090 筆觀測，避免因氣象缺失而排除有效的污染資料。

| Season / Region | Valid PM2.5 Samples | Mean (μg/m³) | Median (μg/m³) |
| --- | ---: | ---: | ---: |
| Spring | 545 | 15.75 | 15.30 |
| Summer | 524 | 7.98 | 7.00 |
| Autumn | 515 | 13.45 | 12.90 |
| Winter | 506 | 15.96 | 15.50 |
| Urban | 1,014 | 13.73 | 13.00 |
| Suburban | 1,076 | 12.87 | 12.15 |

本研究期間冬季及春季的觀測平均 PM2.5 高於夏季；市區的觀測平均值略高於郊區。尚未控制測站類型、日期、樣本組成或檢驗統計顯著性。

### 10.3 Correlation with PM2.5

使用 Complete-case Dataset（n = 2,080）：

| Weather Feature | Pearson r | Spearman ρ |
| --- | ---: | ---: |
| Temperature | -0.2506 | -0.2776 |
| Humidity | -0.2302 | -0.2394 |
| Rainfall | -0.2628 | -0.3826 |
| Wind Speed | -0.0745 | -0.1199 |

四項氣象特徵在整體樣本中皆與 PM2.5 呈負相關，其中雨量的絕對相關係數最高；此結果並不證明因果關係，也不代表每個季節或測站皆呈相同方向。

## 11. Usage Examples

### 11.1 Load Data

```python
from pathlib import Path
import pandas as pd

root = Path("data/processed")
options = {
    "encoding": "utf-8-sig",
    "parse_dates": ["date"],
    "dtype": {
        "aq_station_id": "string",
        "weather_station_id": "string",
        "rainfall_trace": "boolean",
    },
}
full = pd.read_csv(root / "integrated_dataset.csv", **options)
complete = pd.read_csv(root / "integrated_dataset_complete.csv", **options)
features = ["temperature", "humidity", "rainfall", "wind_speed", "pm25"]

assert not full.duplicated(["aq_station_id", "date"]).any()
pd.testing.assert_frame_equal(
    full.dropna(subset=features).reset_index(drop=True),
    complete.reset_index(drop=True),
)
print(full.shape)      # (2190, 17)
print(complete.shape)  # (2080, 17)
```

### 11.2 Basic Analysis

```python
print(complete[features].describe())
print(full.groupby("season")["pm25"].agg(["count", "mean", "median"]))
print(full.groupby("region")["pm25"].agg(["count", "mean", "median"]))
print(complete[features].corr(method="pearson"))
print(complete[features].corr(method="spearman"))
```

### 11.3 Prepare Clustering Features（範例，非正式實驗）

```python
from sklearn.preprocessing import StandardScaler

X = complete[features].copy()
X_scaled = StandardScaler().fit_transform(X)
```

若後續採用訓練／測試切分或有監督預測，scaler 只能在訓練集 `fit`，並以同一個 scaler 轉換驗證／測試集，避免 Data Leakage。雨量分布高度偏斜，可比較 `log1p`、RobustScaler 等方案；不應直接將 ID、座標或 `rainfall_trace` 無條件納入模型。若以 PM2.5 作為預測目標，則不可同時將它作為輸入特徵。

## 12. Testing and Troubleshooting

### 12.1 Unit Tests

```powershell
python -m unittest discover -s tests -p test_preprocessing_pipeline.py -v
```

2026-11-29，正式 Windows 環境修正文字編碼後的測試結果：**9/9 Passed**（9.198 s）。測試使用合成資料，正式 Pipeline 的真實資料執行結果另見第 9 節。

| Test Case | Verified Behavior |
| --- | --- |
| `test_conflicts_quarantined` | PM2.5 數值衝突設為 NaN 並留存稽核 |
| `test_full_year_and_repeatable` | 全年索引及重複執行一致性 |
| `test_missing_archive_no_publication` | 缺少月檔時停止發布 |
| `test_region_mapping_conflict` | JSON 與 CSV 地區設定衝突偵測 |
| `test_shared_weather_and_distinct_pm` | 共用氣象站、不同 PM2.5 觀測 |
| `test_validation_detects_tampering` | 整合資料遭修改時偵測 |
| `test_weather_duplicate_dates` | 氣象重複日期偵測 |
| `test_weather_parser_sentinels_and_trace` | 缺失代碼與微量降雨處理 |
| `test_wrong_archive_month` | 月檔內容錯誤時停止 |

收集模組另有測試，可使用 `python -m unittest discover -s tests -v` 執行全部測試；此處 9/9 的正式紀錄僅指上述 Pipeline 測試，不代表整個 tests/ 目錄的測試總數。

### 12.2 Common Errors

| Error / Symptom | Cause / Solution |
| --- | --- |
| `UnicodeDecodeError: 'cp950' codec ...` | Windows 預設文字編碼。測試中的 `Path.read_text()` 改成 `Path.read_text(encoding="utf-8")`；亦可暫用 `python -X utf8 -m unittest discover -s tests -p test_preprocessing_pipeline.py -v`。 |
| `Wrong archive month` | API 回傳錯誤歷史月份，或檔案內容與檔名不同。使用官方歷史 JSON 與 `--import-archive`，不要停用月份檢查。 |
| `Missing required PM2.5 archive` | 未完成 12 個月份匯入，補齊後執行 `--validate-only`。 |
| 缺少 `station_mapping.csv` | 重新執行 Metadata、Matching、Weather Collection / Validation。 |
| 氣象完整率不足 | 查看 `weather_quality_report.csv`，重新驗證氣象資料及候選站。 |
| `JSON and CSV region mappings disagree` | 以 `region_mapping.csv` 為準，修正或移除 JSON 中不一致的重複設定。 |
| HTTP 401 / 403 / 429 | 檢查權限、服務狀態與使用限制，必要時改用官方網站下載。 |
| `ModuleNotFoundError` | 確認 Python Interpreter / venv，重新安裝 `requirements-spatial.txt`。 |
| 完整率非 100% 但 Validation PASS | 正式資料容許缺失觀測；PASS 表示資料結構與處理邏輯通過驗證，而非所有觀測皆存在。 |

## 13. Future Work

| Phase | Task | Status |
| --- | --- | --- |
| 1 | Data Collection、Spatial Alignment、Data Cleaning、Temporal Alignment、Feature Engineering、Validation | Completed |
| 2 | EDA Pipeline v1.0 | Planned；已有初步描述性分析 |
| 3 | Pearson / Spearman、依測站及季節分組關聯 | Planned；已有整體初步係數 |
| 4 | K-means、Scaling 比較、Elbow / Silhouette、Cluster Profiling | Planned |
| 5 | Feature Discretization、Apriori、FP-Growth、Support / Confidence / Lift | Planned |
| 6 | IQR、Isolation Forest、異常事件分析 | Planned |
| 7 | Sensitivity Analysis、Evaluation、Visualization、Final Report | Planned |

預計將 EDA 拆分為 `dataset_overview.py`、`feature_distribution.py`、`temporal_analysis.py`、`seasonal_analysis.py`、`spatial_analysis.py`、`regional_analysis.py`、`correlation_analysis.py`、`sensitivity_analysis.py`，使用 `eda_common.py` 與 `eda_pipeline.py` 統一執行。此處為規劃，尚未提供可執行指令；完成後圖表及統計表將分別存放於 `outputs/figures/eda/`、`outputs/tables/eda/`。

## 14. Limitations and Reproducibility

### Data Limitations

- **臺灣大道資料缺漏：** 2025-11、2025-12 共 61 天無 PM2.5 觀測。全年僅 293 個有效 station-days；未確認是監測起始時間或封存缺漏造成。保留六站研究範圍，不以平均值或插值填補長期缺口。
- **同步缺失：** 2026-04-30 與 2026-06-30 六個空品站皆無有效 PM2.5；來源端缺失原因尚未確認。
- **不均勻缺失與測站類型：** 市區及郊區的缺失分布不同，臺灣大道是唯一交通站。建議比較六站、排除交通站的五站（1,787 筆 complete-case），以及相同日期、固定測站組成的結果。
- **共用氣象觀測：** 西屯與臺灣大道共用氣象資料，且連續日觀測可能有時間自相關；2,080 筆樣本不可直接視為完全獨立。若推論或預測，應考慮群組及時間區塊方法。
- **Spatial Matching：** Haversine Distance 未直接納入海拔、地形、風場或微氣候；距離最近不代表氣象條件完全相同。
- **雨量與品質欄位：** Complete-case 中雨量為 0 的樣本共 1,630 筆（78.37%）；`rainfall_trace` 無 True 值，且原始 API JSON 與最終 flag 尚未逐筆核對，不應將其作為模型輸入或認定全年確實無微量降雨。
- **研究範圍：** 單一城市、單一年期、四項氣象特徵及單一污染物，無法直接推廣至其他城市、長期趨勢或推論因果。

### Reproducible Release Checklist

- [x] 完成 60 份氣象月檔及 12 份 PM2.5 封存檔收集。
- [x] 完成六站對五站的配對與資料清理。
- [x] Pipeline Unit Tests 9/9 通過。
- [x] 正式 Pipeline Validation PASS。
- [x] 驗證兩份整合 CSV 的 complete-case 一致性。
- [ ] 固定實際 Python 套件版本及原始資料快照／雜湊（建議）。
- [ ] 依資料使用條款確認對外分享範圍，完成 Git release/tag（若尚未建立）。
- [ ] 完成 EDA、Mining、Evaluation。

建議 Git 版本標記（執行前先檢查 `git status` 並確認資料再發布權限）：

```bash
git status
git add README.md config/ src/preprocessing/ tests/ requirements-spatial.txt
git commit -m "Document integrated dataset v1.0 and preprocessing pipeline"
git tag -a dataset-v1.0 -m "Integrated weather and PM2.5 dataset v1.0"
```

組內交付建議包含兩份正式 CSV、`dataset_summary.json`、`dataset_quality_report.csv`、`station_mapping.csv`、兩份 config 及本 README。若原始資料不放 Git，請透過組內共享位置保存並記錄來源、下載日期及版本。不要提交 API key、`.env`、`.venv/`、`__pycache__/` 等本機或敏感檔案。

## 15. Data Attribution

本專題使用以下公開政府資料來源，供學術研究及課程分析：

- 交通部中央氣象署（CWA）：[CODiS 氣候觀測資料查詢服務](https://codis.cwa.gov.tw/StationData)。
- 環境部（MOENV）：[AQX_P_07 空氣品質監測站基本資料](https://data.moenv.gov.tw/dataset/detail/AQX_P_07)。
- 環境部（MOENV）：[AQX_P_322 PM2.5 日均值（每日提供）](https://data.moenv.gov.tw/dataset/detail/AQX_P_322)。
- 環境部：[API 使用說明](https://data.moenv.gov.tw/paradigm)。
- CODiS 自動收集介面實作參考（既有專案說明所列）：[TW_CODIS](https://github.com/t0mst0ne/TW_CODIS)。


---

**Current Milestone:** Integrated Dataset v1.0 — Completed  
**Next Milestone:** EDA Pipeline v1.0  
**Last Updated:** 2026-11-29
