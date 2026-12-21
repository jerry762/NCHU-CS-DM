# RQ3：天氣型態與 PM2.5 的關聯分析

本資料夾是期末專題研究問題 **RQ3** 的完整成果，回答一個問題：**什麼樣的天氣，空氣比較差？** 分析程式、測試、圖表與報告都放在這裡，不修改 repo 其他任何檔案。

📄 **分析報告：[RQ3_報告.md](RQ3_報告.md)**
📊 **自動數字摘要（步驟 1～6）：[outputs/tables/rq3_summary.md](outputs/tables/rq3_summary.md)**

## 主要結果（全體，6,090 筆測站日）

分析分成兩階段：先用相關、季節內相關與偏相關篩選氣象變數，得到風速與雨量；再用這兩項把每個測站日分成 4 種天氣型態，比較全年、四季與各測站的 PM2.5。**靜風又沒下雨的日子 PM2.5 最高，四季都是如此，樣本數足夠的 14 站全部一致。**

**階段一：篩選變數**

| 變數 | Spearman ρ | 95% CI（日期 block bootstrap） | 17 站中負相關站數 |
|---|---:|---|---:|
| 風速 | −0.374 | [−0.416, −0.332] | 16 |
| 雨量 | −0.271 | [−0.327, −0.212] | 17 |
| 溫度 | −0.249 | [−0.308, −0.187] | 17 |
| 相對濕度 | −0.170 | [−0.230, −0.103] | 17 |

控制月份、測站與其他三項氣象後的偏相關：風速 −0.43、相對濕度 −0.15、雨量 −0.13、溫度 −0.03（95% CI 包含 0）。溫度的全體相關主要反映季節差異，在季節內不成立（報告 3.2 節）。

**階段二：天氣型態**（靜風＝風速 ≤ 1.5 m/s；有雨＝雨量 > 0 mm；高污染日＝PM2.5 > 30 μg/m³ 的測站日）

| 型態 | n | 佔全年 | PM2.5 中位數 | 高污染日 | 佔全體高污染日 |
|---|---:|---:|---:|---:|---:|
| 靜風無雨 | 2,079 | 34.1% | 14.7 | 79 | **71.2%** |
| 靜風有雨 | 1,038 | 17.0% | 9.9 | 14 | 12.6% |
| 有風無雨 | 1,998 | 32.8% | 9.3 | 17 | 15.3% |
| 有風有雨 | 975 | 16.0% | 6.4 | 1 | 0.9% |

## 範圍

- **負責**：RQ3 氣象 × PM2.5 關聯（相關分析、測站一致性、天氣分組比較、落後效應、偏相關、天氣型態）。
- **不包含**：RQ1／RQ2 時間與地區趨勢、RQ4 分群、RQ5 關聯規則與異常偵測（其他組員負責）。
- **輸入**：repo 的 `data/processed/integrated_dataset_complete.csv`（主要分析）與 `integrated_dataset.csv`（缺值摘要、落後變數）。只讀取，不修改。

## 執行

在 **repo 根目錄**執行。套件以 repo 的 `requirements.txt` 為準（另需 scipy、matplotlib，已包含在內）。

```bash
python -m weather.run_rq3                   # 約 1 分鐘，輸出到 weather/outputs/
python -m unittest discover -s weather/tests # 18 個單元測試
```

`run_rq3` 會一次跑完全部步驟，包含步驟 7（偏相關）、步驟 8（天氣型態）與步驟 9（雨量 vs 相對濕度），沒有另外的入口。
matplotlib 版本不同時，PNG 的位元內容會改變；要避免既有圖檔出現無意義的 git 差異，請用 repo 鎖定版本執行。

已在 pandas 2.3.3、NumPy 2.0.2、SciPy 1.15.3、matplotlib 3.9.4（repo 鎖定版本）與較新版本上測試通過。

## 資料夾結構

```
weather/
├── README.md            本說明
├── RQ3_報告.md           分析報告（方法、結果、討論、限制）
├── config.py            路徑、分組門檻、變數中文標籤、顏色、統計設定
├── load_data.py         讀檔與資料檢查（列數、欄位、主鍵不重複）
├── describe.py          步驟 1：描述統計、缺值
├── correlation.py       步驟 2、3：三層相關、block bootstrap CI、測站一致性
├── group_compare.py     步驟 4：分組比較（Mann–Whitney、Kruskal–Wallis、事後檢定）
├── lag_effect.py        步驟 6：前一日落後效應
├── partial_corr.py      步驟 7：偏相關（控制月份、測站、其他氣象）與 block bootstrap CI
├── weather_type.py      步驟 8：天氣型態分類、摘要、季節／測站比較、檢定、高污染日彙總
├── rain_humidity.py     步驟 9：雨量 vs 相對濕度（分型效果比較、各季節偏相關）
├── plots.py             步驟 1～5 的繪圖
├── plots_type.py        步驟 7、8 的繪圖（fig_6a～6d、fig_7）
├── stats_utils.py       Benjamini–Hochberg FDR、強度標籤
├── run_rq3.py           一鍵執行入口
├── tests/test_rq3.py    單元測試（合成資料）
├── tests/test_weather_type.py  天氣型態與偏相關測試（正式資料）
├── tests/test_rain_humidity.py  雨量 vs 濕度、高污染日彙總測試（正式資料）
└── outputs/
    ├── figures/         14 張圖（PNG，dpi 200）
    └── tables/          21 張表（CSV，UTF-8-SIG）、rq3_summary.md、rq3_run_log.txt
```

### 天氣型態與偏相關的輸出檔

| 檔案 | 內容 |
|---|---|
| `tables/table_7_partial_correlation.csv` | 偏相關：2 種控制 × 4 變數，附 95% CI 與單獨看的 Spearman ρ |
| `tables/table_8a_type_summary.csv` | 4 型與全體的 PM2.5 摘要、高污染日佔比（`pct_` 欄位單位為 %） |
| `tables/table_8b_type_by_season.csv` | 季節 × 型態；`median_ratio` 為靜風無雨 ÷ 有風有雨的中位數倍數，`pct_of_season_days` 為該型佔該季測站日的 %，`pct_of_season_high` 為該型佔該季高污染日的 %（夏季沒有高污染日，留空） |
| `tables/table_8c_type_by_station.csv` | 測站 × 型態；n < 10 的中位數留空。`calm_dry_gt_windy_rain` 套用此下限，`..._all_n` 不套用 |
| `tables/table_8d_type_tests.csv` | Kruskal–Wallis（四型）、Mann–Whitney（靜風無雨 vs 有風有雨） |
| `tables/table_8e_thresholds.csv` | 實際使用的門檻 |
| `tables/table_8f_high_pollution_dates.csv` | 高污染測站日依日曆日彙總（當天超標站數、最大值、各型態站數） |
| `tables/table_9a_humidity_by_rain.csv` | ρ(濕度, PM2.5)，分全部／無雨日／有雨日；另附 ρ(雨量, 濕度) |
| `tables/table_9b_scheme_comparison.csv` | 「風 × 雨」與「風 × 濕度」兩種分法的 ε² 與高污染佔比 |
| `tables/table_9c_partial_by_season.csv` | 各季節內的偏相關：4 季 × 2 種控制 × 4 變數 |
| `figures/fig_6a_type_boxplot.png` | 4 型的 PM2.5 分布 |
| `figures/fig_6b_high_pollution_share.png` | 全部測站日與高污染日的型態佔比 |
| `figures/fig_6c_type_by_season.png` | 四季 × 4 型 |
| `figures/fig_6d_station_dumbbell.png` | 各站靜風無雨與有風有雨的中位數差距 |
| `figures/fig_7_partial_corr.png` | 單獨看與控制後的相關係數 |

門檻、型態順序與顏色在 `config.py` 的「天氣型態」區塊。

## 給其他組員

- **天氣型態門檻**：風速 1.5 m/s（全體中位數）、雨量 0 mm、高污染日 30 μg/m³，在 `config.py` 的「天氣型態」區塊，實際數值輸出在 `outputs/tables/table_8e_thresholds.csv`。
- **溫度與季節**：溫度和 PM2.5 的全體負相關在季節內不成立，夏、冬甚至轉正。分群或建立規則時，建議同時考慮季節。
- **資料列不獨立**：共用氣象站、同日空間相關，所以 p 值偏小。請以相關係數大小與測站層級一致性為主要判斷依據。
