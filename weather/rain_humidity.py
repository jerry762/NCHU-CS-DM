"""步驟 9：雨量 vs 相對濕度，檢查天氣型態為什麼用雨量、不用濕度來定義。

- table_9a：濕度與 PM2.5 的相關，在無雨日與有雨日是否相同
- table_9b：風 × 雨、風 × 濕度兩種分法，哪一種較能區分 PM2.5
- table_9c：各季節內的偏相關（方法同 table_7）
"""
from __future__ import annotations

import pandas as pd

from . import config as C
from .correlation import block_bootstrap_spearman_ci
from .group_compare import kruskal_eps2
from .partial_corr import partial_correlation_table

SCHEME_RAIN = "風 × 雨"
SCHEME_HUMIDITY = "風 × 濕度"
HUMIDITY_TYPE_ORDER = ["靜風低濕", "靜風高濕", "有風低濕", "有風高濕"]


def humidity_by_rain(df: pd.DataFrame, n_boot=C.N_BOOTSTRAP) -> pd.DataFrame:
    """table_9a：Spearman ρ(濕度, PM2.5)，分全部／無雨日／有雨日；最後一列為 ρ(雨量, 濕度)。

    不控制其他變數。CI 為以日期為單位的 block bootstrap。
    """
    rain = df["rainfall"] > C.RAIN_THRESHOLD
    rows = []
    for scope, sub, x, y in [("全部", df, "humidity", C.TARGET),
                             ("無雨日", df[~rain], "humidity", C.TARGET),
                             ("有雨日", df[rain], "humidity", C.TARGET),
                             ("全部", df, "rainfall", "humidity")]:
        low, high = block_bootstrap_spearman_ci(sub, [x], y=y, n_boot=n_boot)[x]
        rows.append(dict(scope=scope, x=x, y=y, n=len(sub),
                         spearman_rho=sub[x].corr(sub[y], method="spearman"),
                         ci_low=low, ci_high=high))
    return pd.DataFrame(rows)


def scheme_comparison(df_t: pd.DataFrame) -> pd.DataFrame:
    """table_9b：兩種分法各 4 型的 PM2.5 與高污染測站日佔比。

    df_t 為 weather_type.classify() 的結果。濕度以全體中位數切：≤ 門檻為低濕、> 門檻為高濕。
    kruskal_h、epsilon2 為該分法四型的檢定結果（同一分法各列相同）；pct 欄位單位為 %。
    """
    threshold = float(df_t["humidity"].median())
    humid = (df_t["humidity"] > threshold).map({True: "高濕", False: "低濕"})
    total_high = int((df_t[C.TARGET] > C.HIGH_PM25).sum())
    rows = []
    for scheme, second, cut, labels, order in [
            (SCHEME_RAIN, "rainfall", C.RAIN_THRESHOLD, df_t["weather_type"].astype(str), C.TYPE_ORDER),
            (SCHEME_HUMIDITY, "humidity", threshold, df_t["wind_class"] + humid, HUMIDITY_TYPE_ORDER)]:
        groups = {tp: df_t.loc[labels == tp, C.TARGET] for tp in order}
        h, _, eps2 = kruskal_eps2(list(groups.values()))
        for tp, y in groups.items():
            n_high = int((y > C.HIGH_PM25).sum())
            rows.append(dict(scheme=scheme, second_variable=second, second_threshold=cut,
                             weather_type=tp, n=len(y), pct_of_all=100 * len(y) / len(df_t),
                             median=y.median(), n_high=n_high,
                             pct_of_all_high=100 * n_high / total_high,
                             kruskal_h=h, epsilon2=eps2))
    return pd.DataFrame(rows)


def partial_by_season(df: pd.DataFrame, n_boot=C.N_BOOTSTRAP) -> pd.DataFrame:
    """table_9c：四季分別計算偏相關，4 季 × 2 種控制 × 4 變數 = 32 列。"""
    parts = []
    for s in C.SEASON_ORDER:
        sub = df[df["season"] == s]
        tbl = partial_correlation_table(sub, n_boot=n_boot)
        tbl.insert(0, "season", C.SEASON_LABELS_ZH[s])
        tbl.insert(1, "n", len(sub))
        parts.append(tbl)
    return pd.concat(parts, ignore_index=True)
