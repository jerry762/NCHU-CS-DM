"""RQ4 分群分析設定（依題案第 9 頁：K-means 兩組對照實驗）。

題案規格：
- 實驗 A：只用氣象特徵（溫度、濕度、風速、降雨量）分群 → 比較各群 PM2.5 分布。
- 實驗 B：氣象 + PM2.5 共同分群 → 描述整體氣象—污染組合。
- 流程：標準化 → 測試 k = 2–8 → K-means → 群組特徵比較。
- 評估：Silhouette ↑、Davies–Bouldin ↓、群組大小、穩定性與可解釋性。
README §1 另列 DBSCAN，作為對照方法。

本模組自行決定（題案未規定）的設定都標在下方，報告中也會說明：
- 雨量極度右偏（偏態 6.88），主設定先做 log1p 再標準化；另跑「不轉換」作為敏感度分析。
- 選 k 規則（皆要求最小群佔比 ≥ MIN_CLUSTER_SHARE）：
  規則一 Silhouette 最高；規則二 Silhouette 在最佳值 −0.02 內者取 Davies–Bouldin 最低。
  兩者結果不同時，兩個 k 都輸出細節。
- 季節干擾（RQ3 報告 §3.3 指出溫度效果主要來自季節）：另跑「季節內標準化」版本的實驗 A。
"""
from pathlib import Path

PKG_DIR = Path(__file__).resolve().parent
REPO_ROOT = PKG_DIR.parent
DATA_COMPLETE = REPO_ROOT / "data" / "processed" / "integrated_dataset_complete.csv"
OUT_DIR = PKG_DIR / "outputs"
FIG_DIR = OUT_DIR / "figures"
TABLE_DIR = OUT_DIR / "tables"

EXPECTED_ROWS = 6090

WEATHER_VARS = ["temperature", "humidity", "rainfall", "wind_speed"]
TARGET = "pm25"

EXPERIMENTS = {
    "A": WEATHER_VARS,                 # 只用氣象
    "B": WEATHER_VARS + [TARGET],      # 氣象 + PM2.5
}

# 前處理版本："log" = 雨量 log1p 後標準化（主設定）；"raw" = 直接標準化（敏感度）
PREPROCESS = ["log", "raw"]
LOG_VARS = ["rainfall"]
MAIN_PREPROCESS = "log"

K_RANGE = list(range(2, 9))
N_INIT = 10
RANDOM_STATE = 42

# 穩定性
N_SEEDS = 10            # 不同初始化種子（n_init=1）間的平均兩兩 ARI
N_BOOTSTRAP = 20        # 80% 子樣本重訓、預測全體，與完整模型比 ARI
BOOT_FRAC = 0.8

MIN_CLUSTER_SHARE = 0.05
SIL_TOLERANCE = 0.02     # 規則二：Silhouette 與最佳值差距在此以內視為相當，再比 DB
N_TIMING_REPEATS = 5     # 每個設定重複訓練 5 次，訓練時間取平均

# DBSCAN 對照：minPts = 2 × 維度（常用經驗法則），eps 以 k-距離分位數掃描
DBSCAN_EPS_QUANTILES = [0.80, 0.85, 0.90, 0.95, 0.98]

SEASON_ORDER = ["Spring", "Summer", "Autumn", "Winter"]
REGION_ORDER = ["North", "West", "South", "East"]
VAR_ZH = {"temperature": "溫度", "humidity": "相對濕度", "rainfall": "雨量",
          "wind_speed": "風速", "pm25": "PM2.5"}
SEASON_ZH = {"Spring": "春", "Summer": "夏", "Autumn": "秋", "Winter": "冬"}
REGION_ZH = {"North": "北", "West": "西", "South": "南", "East": "東"}

FIG_DPI = 160
CJK_FONT_CANDIDATES = ["Microsoft JhengHei", "Microsoft JhengHei UI", "Noto Sans CJK TC",
                       "Noto Sans TC", "PingFang TC", "SimHei"]
