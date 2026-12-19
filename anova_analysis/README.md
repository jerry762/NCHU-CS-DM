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

---

<!-- anomaly-detection:start -->
## 異常偵測：分組 IQR 與 Isolation Forest

對應計畫書「04 資料探勘・異常偵測：IQR → 選做 Isolation Forest」，兩者皆已完成。

### A. 分組 IQR（`src/iqr_anomaly.py`）

#### 方法

- ANOVA 顯示 `season`、`geographic_region` 主效應與 `season × geographic_region` 交互作用皆顯著，因此異常門檻不共用全體門檻，而是在 **季節 × 地理區域（16 組）** 內各自計算 `Q3 + 1.5 × IQR`。
- 驗證方式：比對同日同區其他測站（鄰近測站）、同測站前後一日（連續事件）、門檻敏感度（k = 1.5 / 2 / 3），以及改用「測站 × 季節」分組的穩定性。

#### 主要結果（`n = 6,136` 測站日）

| 項目 | 結果 |
| :--- | :--- |
| 全體單一門檻（29.7 μg/m³） | 125 筆，71% 在冬季、50% 在南部，夏季 0 筆 → 大致重現季節／地區主效應 |
| 季節 × 地區分組門檻 | **82 筆（1.3%）**，分散於各季節與地區 |
| 鄰近測站 | 78.6% 的異常同日同區過半測站也異常（排除僅 1 站的東部）→ 多為區域性事件 |
| 前後日期 | 31.7% 的異常前一日或後一日同站也異常 |
| 門檻敏感度 | k = 1.5 / 2 / 3 → 82 / 43 / 5 筆 |
| 穩定性 | 改用測站 × 季節分組，89% 原異常仍被標出（Jaccard = 0.658） |
| 異常日天氣（相對同季節同地區平均） | 風速 −0.25 m/s、雨量 −4.6 mm、濕度 −4.7%、氣溫 −1.4 °C，皆 p < 0.05（Mann-Whitney U） |

> 「異常」是相對於該季節、該地區平常水準的偏高，不等於絕對濃度最高或健康風險最高的日子（例如東部秋季門檻僅 11.2 μg/m³）。

#### 輸出檔

- `tables/iqr_anomalies.csv`：82 筆異常測站日（含門檻、同區異常比例、前後日是否異常、當日氣象）
- `tables/iqr_thresholds.csv`：16 組門檻
- `tables/iqr_summary.json`：上表所有統計量

### B. Isolation Forest（`src/iforest_anomaly.py`，多變數）

#### 方法

- 特徵：`pm25`、`temperature`、`humidity`、`log1p(rainfall)`、`wind_speed`；五項皆缺值者排除（complete-case，`n = 6,090`）。
- 與 IQR 相同的理由（季節 × 地區差異顯著），每個特徵先在 **季節 × 地理區域** 內標準化（z-score），再訓練 `IsolationForest(n_estimators=500)`。
- `contamination` 固定為分組 IQR 的異常比例（1.35%），兩種方法各標記 82 筆，方便直接比較。sklearn 預設 `contamination="auto"` 會標記 975 筆（16%），過於寬鬆，不採用。

#### 主要結果

| 項目 | 結果 |
| :--- | :--- |
| 與分組 IQR 重疊 | 82 筆中僅 **13 筆** 兩者皆標記；各有 69 筆只被其中一種方法標記 |
| 只有 IF 標記（69 筆） | PM2.5 平均 8.45 μg/m³（低於一般日 11.81），雨量中位數 21.5 mm；主要偏離特徵為風速偏高 29、雨量偏高 23、氣溫偏低 14 筆 → 多為豪雨、強風等極端天氣日（例：2025-07-09、07-31） |
| 兩者皆標記（13 筆） | PM2.5 平均 27.42；相對同組平均 PM2.5 z = +3.6、氣溫 −1.3、濕度 −1.2 → 偏冷、乾燥的高污染日，集中於 2025-11-25～28（北部、東部），值得進一步研究 |
| 隨機種子穩定性 | 5 個 random_state 兩兩 Jaccard 平均 0.772 |
| 比例敏感度 | contamination 1% / 2% / 5% → 61 / 122 / 305 筆 |

> 解讀：IQR 只看 PM2.5，找的是「污染事件」；Isolation Forest 看整體組合，找的多是「不尋常的天氣」（雨洗、強風後反而偏乾淨）。兩者互補，若目的是找高污染事件，仍以 IQR 為主，IF 用於發現特殊的氣象—污染組合。

#### 輸出檔

- `tables/iforest_anomalies.csv`：82 筆 IF 異常（含 anomaly score、是否也被 IQR 標記、主要偏離特徵）
- `tables/iforest_summary.json`：上表所有統計量

### 執行（於專案根目錄，需 scikit-learn）

```bash
python anova_analysis/src/iqr_anomaly.py
python anova_analysis/src/iforest_anomaly.py
```
<!-- anomaly-detection:end -->
