# Spatiotemporal Association Analysis and Pollution Pattern Mining Using Historical Meteorological and Air Quality Data

**結合氣象與空氣品質歷史資料之時空關聯分析與污染型態探勘**  
NCHU CS — Data Mining Final Project

**唯一正式前處理流程：`python scripts/reproduce_preprocessing.py`**。本專案包含實際 2025 年封存輸入與已重建的 Integrated Dataset v1.1。EDA、Mining、Evaluation 尚未實作。

## 1. 研究範圍

| 項目 | 設定 |
|---|---|
| 地區 | 臺中市；環境部一般空品監測站（不代表所有主管機關測站） |
| 日期 | 2025-01-01–2025-12-31，含首尾，共 365 天 |
| 觀測單位 | 空品測站 × 日 |
| 測站 | 28 豐原、29 沙鹿、30 大里、31 忠明、32 西屯 |
| 氣象特徵 | 日均氣溫、日均相對濕度、日累計雨量、日均風速 |
| 空品特徵 | PM2.5 日均值 |
| 季節 | 春 3–5、夏 6–8、秋 9–11、冬 12/1/2（非連續冬季） |
| 區域 | `region_mapping.csv`：28/29/30 Suburban，31/32 Urban；研究自訂分類 |

採用同一完整曆年與固定測站群組，便利年度比較並減少季節間測站組成差異。任何連續完整十二個月亦涵蓋四季；季節權重差異主要來自有效樣本及缺失分布。保留全部有效樣本，後續再進行分季節分析與權重敏感度分析。

## 2. 最簡架構與模組責任

```mermaid
flowchart TD
    A[AQX_P_07 metadata] --> D[validate_aq_station_history.py]
    B[AQX_P_322 archives] --> D
    D --> E[station_selection.py]
    C[preprocessing.json] --> E
    E --> F{Historical audit PASS?}
    F -->|No| X[Stop and review]
    F -->|Yes| G[collect_air_quality.py --validate-only]
    G --> H[extract_aq_stations.py]
    H --> I[match_stations.py]
    W[Weather metadata] --> I
    I --> J[validate_weather.py]
    R[Archived weather CSV] --> J
    J --> K{All matches resolved?}
    K -->|No| X
    K -->|Yes| L[pipeline.py]
    L --> M[Integrated Dataset and quality reports]
    M --> N[Reproduction manifest]
```

`reproduce_preprocessing.py` 是唯一正式重現入口，負責上述順序與失敗停止；不重新下載資料。`pipeline.py` 是其下的清理與整合子流程。個別程式可用於除錯，不是另一套正式研究流程。

| 模組 | 職責 |
|---|---|
| `station_selection.py` | 唯一 AQ 政策來源：ID/站型/縣市正規化、設定驗證、eligibility、INCLUDE/EXCLUDE/REVIEW、固定群組一致性、共用 `selected_ids()` |
| `validate_aq_station_history.py` | 全臺原始 JSON 掃描、歷史身分解析、日期/數值/覆蓋證據、呼叫共用政策、稽核報表 |
| `collect_air_quality.py` | 封存資料匯入、蒐集品質稽核；重現時只驗證已存在檔案 |
| `extract_aq_stations.py` | 從 Metadata 擷取已核准群組、TWD97 → WGS84 |
| `match_stations.py` | Haversine 距離（R=6371 km）、Top-K 候選 |
| `collect_weather.py` | 按需蒐集氣象原始資料（非離線重現的一部分） |
| `validate_weather.py` | 歷史氣象品質及最近合格候選站 |
| `preprocessing_common.py` | 共用資料讀寫、schema、日期索引及 Context |
| `clean_weather.py` / `clean_air_quality.py` | 清理並建立完整測站日索引 |
| `merge_dataset.py` | AQ 測站映射氣象站，同日 many-to-one join |
| `feature_engineering.py` | 季節、區域及正式欄位 |
| `validate_dataset.py` | Schema、唯一性、完整性、品質統計 |
| `pipeline.py` | 依序執行上述五個 cleaning/merge/features/validation 子階段 |

歷史驗證將 `StationEvidence` 交給 `station_selection.evaluate_cohort()`；選擇規則不在掃描程式重寫。其他 AQ 模組共用 `selected_ids()`，只核對固定群組及可用 ID，不重複判定歷史 eligibility。`preprocessing.json` 是規則參數來源，`region_mapping.csv` 是唯一區域分類 registry；不需要年度名錄 JSON，也不會自動改寫研究群組。

## 3. 專案結構

```text
NCHU-CS-DM/
├── README.md
├── .gitignore
├── requirements.txt
├── requirements-lock.txt
├── config/
│   ├── preprocessing.json
│   └── region_mapping.csv
├── data/
│   ├── raw/
│   │   ├── stations/       # 2 份 metadata 快照
│   │   ├── air_quality/    # 12 份全臺 PM2.5 JSON
│   │   └── weather/        # 84 CSV + api_json/ 84 JSON
│   ├── interim/            # 可重建中間產物及 audit reports
│   └── processed/          # 2 datasets + summary + manifest
├── src/
│   ├── preprocessing/      # 14 支現有模組
│   ├── eda/                # 預留
│   ├── mining/             # 預留
│   └── evaluation/         # 預留
├── scripts/
│   └── reproduce_preprocessing.py
├── tests/                  # 6 支現有測試/環境檢查檔
├── docs/
│   └── DM_FinalProject_Proposal.pdf
└── outputs/
    ├── figures/
    └── tables/
```

原始資料完整保留研究期間所需的 2025 資料（包含兩個未通過氣象品質的候選站）。交付包不含 100 份 2026 舊氣象檔、Python cache 和三份過期說明文件；原始上傳 ZIP 不受影響。Proposal 是原始提案，若內容與本 README 不一致，以現行 config、程式與資料為準。原始上傳未包含 LICENSE，不擅自補授權。

## 4. 執行方式（Windows PowerShell）

在新解壓的專案根目錄執行。建議沿用已運作的 Python 3.12.10 環境；若建立新環境：

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-lock.txt
python -m pip check
```

`requirements-lock.txt` 是原專案 Windows 封存環境，保留版本不變；`requirements.txt` 是直接依賴列表。跨平台若無法安裝 lock，應另外記錄實際環境而非任意覆蓋原 lock。此交付實際在 Linux Python 3.13.5、pandas 2.2.3 下驗證，未重裝原 Windows lock。主要前處理使用 pandas、numpy、pyproj、requests，完整環境檢查另外執行 `python tests/test_check_env.py`。

```powershell
python -m unittest discover -s tests -v
if ($LASTEXITCODE -ne 0) { throw "Tests failed" }
python scripts/reproduce_preprocessing.py
if ($LASTEXITCODE -ne 0) { throw "Reproduction failed" }
Get-Content data/processed/dataset_summary.json
```

已有全部原始輸入，不需要 API key、下載或另外手動執行其他模組。成功時會產生 `reproduction_manifest.json`；失敗時不會留下舊成功 manifest。先前 Dataset 可能仍存在，不應把它視為失敗重跑的成果。不要同時執行兩個重現程序。`test_check_env.py` 是獨立環境檢查，不會在 unittest discovery 時執行套件檢查或退出程序。

如需檢查歷史站點：

```powershell
Import-Csv data/interim/aq_station_selection_report.csv | Format-Table -Wrap
Get-Content data/interim/aq_station_history_summary.json -Encoding UTF8
```

僅除錯時可以單獨執行 `python src/preprocessing/validate_aq_station_history.py`；退出 0 PASS、2 REVIEW、1 ERROR。`python src/preprocessing/pipeline.py` 只重建資料清理與整合，**不能取代正式歷史驗證流程**。

## 5. 資料來源與封存原則

- 環境部 AQX_P_07：[空氣品質監測站基本資料](https://data.moenv.gov.tw/dataset/detail/AQX_P_07)。使用封存的 `aq_stations.json`，不以線上新版本覆蓋快照。
- 環境部 AQX_P_322：[PM2.5 歷史資料](https://data.moenv.gov.tw/dataset/detail/AQX_P_322)。十二份月 JSON 保留所有全臺站、語言重複列、原始異常值。歷史月份以官方封存資料匯入為準，勿假設 API 查詢月份一定正確。
- 中央氣象署 [CODiS](https://codis.cwa.gov.tw/StationData)：`taichung_weather_stations.csv` 與逐日月報；CSV 保留兩層 header，`api_json/` 保留原始 API 回應。完整重現只使用封存檔案。
- 若需要重新蒐集，先在另一份工作副本確認日期及授權。可用 `python src/preprocessing/collect_air_quality.py --import-archive <folder>` 匯入官方 JSON，`--validate-only` 稽核；氣象候選完成後才可用 `python src/preprocessing/collect_weather.py --plan` 或正式下載。CODiS 內部 endpoint 可能變動；本次未進行網路下載測試。

下載時間及來源的精確外部版本未在原始封存中完整提供；不要把檔案時間當作官方發布時間。保留來源網址及原檔 SHA-256，對外發布前確認資料授權與再散布規範。

## 6. 歷史測站探索與選擇

1. 獨立掃描所有研究月份及所有 Station ID，不能先用 `aq_station_ids` 過濾。
2. 驗證日期、PM2.5 item ID 33、單位與 schema；同站同日去重並統計有效/無效/缺失/衝突。
3. 透過同站其他歷史紀錄解析缺失身分；縣市中英文以明確 alias 對照，不把空白或未知欄位猜成臺中/非臺中。最新 Metadata 僅輔助比對。
4. 依聯集（歷史臺中站、最新臺中站、已配置站、身分待解析站）建立證據。共用政策核對一般站、每月有效觀測、全年完整率 ≥ 95%、身分一致及無未處理衝突。
5. 合格站集合必須與設定群組一致。其他符合條件的站或未知身分觸發 REVIEW，不能自動納入/排除。已知非研究站型可 EXCLUDE。

### 真實 2025 歷史驗證結果（PASS）

| ID | 測站 | 有效月份 | 有效 PM2.5 天數 | 完整率 | 決策 |
|---|---|---:|---:|---:|---|
| 28 | 豐原 | 12 | 359 | 98.36% | INCLUDE |
| 29 | 沙鹿 | 12 | 359 | 98.36% | INCLUDE |
| 30 | 大里 | 12 | 359 | 98.36% | INCLUDE |
| 31 | 忠明 | 12 | 359 | 98.36% | INCLUDE |
| 32 | 西屯 | 12 | 360 | 98.63% | INCLUDE |
| 88 | 臺灣大道 | 0 | 0 | 0% | EXCLUDE |

最新快照 6 站；歷史臺中 ID 5 站；交集 5 站；歷史獨有站 0；最新獨有站 88。ID 140 林森於 2025-12 的 139 列中 83 列為「臺南市／林森」，56 列為 `Tainan City`／空白站名；兩種縣市一致，56 列全部保留並寫入異常稽核，無未解析身分。不需要 `aq_station_reference_2025.json`（原上傳已無此檔，回歸測試亦證明不存在或損毀不影響結果）。

這只能證明封存資料中的歷史觀測可用性，不代表全年連續營運、正式設立/停用日期、歷史站型及搬遷歷史已確認。全臺其他縣市紀錄存在是範圍 sanity check，而非完整官方名錄的證明。

## 7. 空間對齊、清理與整合

氣象站設站日期須不晚於研究開始日。35 個符合站型與時間的候選站；Haversine 5×35 距離矩陣，Top-K=3，距離 ≤10 km，四項氣象特徵 joint completeness ≥95%。較近候選若缺月報則 pending，不直接跳過。

| AQ 站 | 選用氣象站 | Rank | 距離 km | 氣象完整率 |
|---|---|---:|---:|---:|
| 豐原 | C0F9M0 豐原 | 1 | 2.233 | 100% |
| 沙鹿 | C0FA30 梧棲 | 1 | 5.710 | 96.71% |
| 大里 | C0F9S0 烏日 | 3 | 5.577 | 100% |
| 忠明 | C0F9U0 南屯 | 1 | 1.693 | 100% |
| 西屯 | C0F9T0 西屯 | 1 | 3.131 | 98.08% |

大里 Rank 1 C0F9N0 93.42%，Rank 2 467490 85.48%，故選 Rank 3。七站全年 84 CSV/84 JSON 均保留，以重現淘汰與選擇證據。

PM2.5 只接受有限非負數值；相同值去重，無效及衝突列保留缺失，不插補。氣象清理辨識 sentinel、非數字、物理範圍（氣溫 -50–60°C、RH 0–100%、雨量/風速非負），微量雨 `T` 以 0 mm 表示且保留 `rainfall_trace`。這是研究 QC 規則，不是官方資料標準。以完整日期 grid 左連接，主鍵 `aq_station_id,date`，不因缺失而移除完整索引，另發布 complete-case subset。氣象候選品質驗證與清理有各自既有解析器，本輪未改動其規則；後續若換用不同格式原始氣象資料，應核對 sentinel 及解析一致性。

## 8. Dataset dictionary

| 欄位 | 意義 / 單位 |
|---|---|
| date | YYYY-MM-DD，觀測日期 |
| month | 月份 1–12 |
| season | Spring/Summer/Autumn/Winter |
| aq_station_id | 空品站 ID |
| aq_station_name | 空品站名稱 |
| aq_station_type | 最新 Metadata 站型 |
| region | Urban/Suburban |
| latitude | 空品站 WGS84 緯度 |
| longitude | 空品站 WGS84 經度 |
| weather_station_id | 氣象站 ID |
| distance_km | Haversine 距離（km） |
| temperature | 日均氣溫 °C |
| humidity | 日均相對濕度 % |
| rainfall | 日累計雨量 mm |
| wind_speed | 日均風速 m/s |
| pm25 | PM2.5 日均值 μg/m³ |
| rainfall_trace | 微量雨旗標（可缺失） |

## 9. 正式資料品質（真實重建結果）

| 指標 | 結果 |
|---|---:|
| 理論樣本 | 1,825 |
| 有效氣象 | 1,806 |
| 有效 PM2.5 | 1,796 |
| PM2.5 無效／缺失 | 24／5 |
| 完整樣本 | 1,777 |
| 不完整樣本 | 48 |
| 完整率 | 97.37% |
| 欄位 | 17 |
| 重複主鍵／PM2.5 衝突日 | 0／0 |

| 季節 | 理論 | Complete-case | 完整率 |
|---|---:|---:|---:|
| Spring | 460 | 443 | 96.30% |
| Summer | 460 | 437 | 95.00% |
| Autumn | 455 | 454 | 99.78% |
| Winter | 450 | 443 | 98.44% |

Urban 712/730；Suburban 1,065/1,095。整合資料與使用者上傳原版 CSV 經 pandas `assert_frame_equal(check_exact=True)` 完全一致；三份原版正式檔案將 CRLF 統一為 LF 後位元組亦完全相同。跨平台原始 SHA-256 因換行不同可能不同，不能將此誤認為數值變動。

## 10. 稽核與研究重現

`data/interim/` 的中間產物皆可由正式入口重建；保留測站選擇、距離、氣象品質、蒐集品質及清理證據。

- `aq_station_history_report.csv`：年覆蓋率、首次/最後觀測、有效值。
- `aq_station_monthly_coverage.csv`：逐月覆蓋率。
- `aq_station_selection_report.csv`：研究決策與原因。
- `aq_station_identity_anomalies.csv`：身分異常與解析依據。
- `aq_station_history_summary.json`：歷史群組、異常統計、輸入及報表 hashes。
- `station_mapping.csv` 及 `weather_quality_report.csv`：最終配對及品質依據。
- `dataset_quality_report.csv` 及 `dataset_missing_rows.csv`：完整資料品質及缺失列。
- `data/processed/reproduction_manifest.json`：成功重現標記、實際 Python/平台/套件版本、輸入和輸出 SHA-256、資料摘要。

正式研究輸入為 `integrated_dataset_complete.csv`（多變量分析），`integrated_dataset.csv` 用於缺失稽核及單變量有效值分析。重現需保存 raw、config、source、requirements、tests；release 額外記錄 Git commit ID、資料來源及取得時間。Manifest 是實際執行的紀錄，不是安裝 lock，也不證明政府資料本身無誤。若修改原始資料或規則，重新執行正式入口並檢查 Dataset 是否需升版。

## 11. 測試與限制

此次使用原始 project.zip 實作政策集中化與縣市 alias 修正，未新增 Python 功能模組，測試仍集中在既有測試檔案。54 項 unittest 全部通過，包含原本 48 項測試、實際錯誤情境回歸、共用政策呼叫及邊界測試。正式全年真實資料亦通過離線重現。

已修正環境檢查的 import side effect（不會干擾 unittest discover）；requirements 去除一筆重複 requests 宣告，lock 版本未動。未在 Windows Python 3.12.10 或完整 Windows lock 上重跑，未驗證外部 API 即時可用性。未查證個別站的歷史搬遷/停用日期。

研究限制：固定群組與完整案例策略可能造成 selection bias；五站並非臺中所有主管機關站；都市/郊區測站數不等，且同日/同站觀測有依賴性；氣象代理站距離不是微氣候相同性保證；相關性不等於因果。後續 EDA、分季節與同日分組分析、K-means、Association Rules、Anomaly Detection 及敏感度分析尚待實作。
