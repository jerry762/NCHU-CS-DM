# RQ3：氣象條件與 PM2.5 的關聯分析

本資料夾是期末專題研究問題 **RQ3「氣象條件（溫度、濕度、雨量、風速）與 PM2.5 具有何種關聯？」** 的完整成果：分析程式、測試、圖表與報告都放在這裡，不修改 repo 其他任何檔案。

📄 **分析報告：[RQ3_報告.md](RQ3_報告.md)**
📊 **自動數字摘要：[outputs/tables/rq3_summary.md](outputs/tables/rq3_summary.md)**

## 主要結果（全體，6,090 筆測站日）

| 變數 | Spearman ρ | 95% CI（日期 block bootstrap） | 17 站中負相關站數 |
|---|---:|---|---:|
| 風速 | −0.374 | [−0.416, −0.332] | 16 |
| 雨量 | −0.271 | [−0.327, −0.212] | 17 |
| 溫度 | −0.249 | [−0.308, −0.187] | 17 |
| 相對濕度 | −0.170 | [−0.230, −0.103] | 17 |

溫度的全體相關主要反映季節差異；分季節計算後接近 0 或轉正（詳見報告 3.3 節）。

## 範圍

- **負責**：RQ3 氣象 × PM2.5 關聯（相關分析、測站一致性、天氣分組比較、落後效應）。
- **不包含**：RQ1／RQ2 時間與地區趨勢、RQ4 分群、RQ5 關聯規則與異常偵測（其他組員負責）。
- **輸入**：repo 的 `data/processed/integrated_dataset_complete.csv`（主要分析）與 `integrated_dataset.csv`（缺值摘要、落後變數）。只讀取，不修改。

## 執行

在 **repo 根目錄**執行。套件以 repo 的 `requirements.txt` 為準（另需 scipy、matplotlib，已包含在內）。

```bash
python -m rq3_weather_pm25.run_rq3                          # 約 1 分鐘，輸出到 rq3_weather_pm25/outputs/
python -m unittest discover -s rq3_weather_pm25/tests  # 6 個單元測試
```

已在 pandas 2.3.3、NumPy 2.0.2、SciPy 1.15.3、matplotlib 3.9.4（repo 鎖定版本）與較新版本上測試通過。

## 資料夾結構

```
rq3_weather_pm25/
├── README.md            本說明
├── RQ3_報告.md           分析報告（方法、結果、討論、限制）
├── config.py            路徑、分組門檻、變數中文標籤、顏色、統計設定
├── load_data.py         讀檔與資料檢查（列數、欄位、主鍵不重複）
├── describe.py          步驟 1：描述統計、缺值
├── correlation.py       步驟 2、3：三層相關、block bootstrap CI、測站一致性
├── group_compare.py     步驟 4：分組比較（Mann–Whitney、Kruskal–Wallis、事後檢定）
├── lag_effect.py        步驟 6：前一日落後效應
├── plots.py             所有繪圖
├── stats_utils.py       Benjamini–Hochberg FDR、強度標籤
├── run_rq3.py           一鍵執行入口
├── tests/test_rq3.py    單元測試（合成資料）
└── outputs/
    ├── figures/         9 張圖（PNG，dpi 200）
    └── tables/          13 張表（CSV，UTF-8-SIG）、rq3_summary.md、rq3_run_log.txt
```

## 給其他組員

- **分組門檻**（給 RQ5 關聯規則統一使用）：在 `config.py` 的 `GROUPING_RULES`。目前為雨量 0 mm、風速 1.2／2.0 m/s、濕度 73／80%、溫度 21.3／28.0 °C（全體三分位數），實際數值輸出在 `outputs/tables/table_4a_thresholds.csv`。
- **溫度與季節**：溫度和 PM2.5 的全體負相關，在季節內幾乎消失。分群或建立規則時，建議同時考慮季節。
- **資料列不獨立**：共用氣象站、同日空間相關，所以 p 值偏小。請以相關係數大小與測站層級一致性為主要判斷依據。
