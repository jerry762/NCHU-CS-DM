"""天氣型態分析：靜風／有風 × 無雨／有雨，把每個測站日分成 4 型並比較 PM2.5。

門檻以全體資料決定一次，全體、各季節、各測站共用。
「高污染日」的單位是測站日（空品站 × 日），不是日曆天。
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config as C
from .group_compare import kruskal_eps2, mann_whitney_rb
from .stats_utils import label_by_bins

HIGHEST, LOWEST = "靜風無雨", "有風有雨"   # 主要比較的兩型
NO_DATA = "無資料"


def calm_threshold(df: pd.DataFrame) -> float:
    """靜風門檻：config 有指定就用指定值，否則用全體風速中位數。"""
    if C.CALM_WIND_THRESHOLD is not None:
        return float(C.CALM_WIND_THRESHOLD)
    return float(df["wind_speed"].median())


def classify(df: pd.DataFrame, threshold: float | None = None) -> pd.DataFrame:
    """新增 wind_class、rain_class、weather_type。風速 = 門檻歸靜風，雨量 = 0 歸無雨。"""
    if df[["wind_speed", "rainfall"]].isna().any(axis=None):
        raise ValueError("風速或雨量有缺值，無法分類天氣型態")
    thr = calm_threshold(df) if threshold is None else threshold
    out = df.copy()
    out["wind_class"] = np.where(out["wind_speed"] <= thr, "靜風", "有風")
    out["rain_class"] = np.where(out["rainfall"] > C.RAIN_THRESHOLD, "有雨", "無雨")
    out["weather_type"] = pd.Categorical(out["wind_class"] + out["rain_class"],
                                         categories=C.TYPE_ORDER, ordered=True)
    return out


def _pm25_by_type(df_t: pd.DataFrame) -> dict[str, pd.Series]:
    return {tp: df_t.loc[df_t["weather_type"] == tp, C.TARGET] for tp in C.TYPE_ORDER}


def type_summary(df_t: pd.DataFrame) -> pd.DataFrame:
    """table_8a：4 型 + 全體。pct 欄位的單位都是 %。"""
    total = len(df_t)
    total_high = int((df_t[C.TARGET] > C.HIGH_PM25).sum())
    rows = []
    for name, y in [*_pm25_by_type(df_t).items(), ("全體", df_t[C.TARGET])]:
        n_high = int((y > C.HIGH_PM25).sum())
        rows.append(dict(
            weather_type=name, n=len(y), pct_of_all=100 * len(y) / total,
            mean=y.mean(), median=y.median(), q1=y.quantile(0.25), q3=y.quantile(0.75),
            p90=y.quantile(0.9), max=y.max(),
            pct_above_who=100 * (y > C.WHO_PM25_24H).mean(),
            n_high=n_high, pct_high_within_type=100 * n_high / len(y) if len(y) else np.nan,
            pct_of_all_high=100 * n_high / total_high if total_high else np.nan))
    return pd.DataFrame(rows)


def type_by_season(df_t: pd.DataFrame) -> pd.DataFrame:
    """table_8b：季節 × 型態。

    - median_ratio：該季 靜風無雨中位數 ÷ 有風有雨中位數（同季各列相同）
    - pct_of_season_days：該型佔該季測站日的比例（%）
    - pct_of_season_high：該季高污染日中落在該型的比例（%）；該季沒有高污染日時為 NaN
    """
    rows = []
    for s in C.SEASON_ORDER:
        sub = df_t[df_t["season"] == s]
        season_high = int((sub[C.TARGET] > C.HIGH_PM25).sum())
        groups = _pm25_by_type(sub)
        ratio = groups[HIGHEST].median() / groups[LOWEST].median()
        for tp, y in groups.items():
            n_high = int((y > C.HIGH_PM25).sum())
            rows.append(dict(season=C.SEASON_LABELS_ZH[s], weather_type=tp, n=len(y),
                             median=y.median(), q1=y.quantile(0.25), q3=y.quantile(0.75),
                             n_high=n_high, median_ratio=ratio,
                             pct_of_season_days=100 * len(y) / len(sub),
                             pct_of_season_high=100 * n_high / season_high if season_high else np.nan))
    return pd.DataFrame(rows)


def _yes_no(cond, valid) -> str:
    return NO_DATA if not valid else ("是" if cond else "否")


def type_by_station(df_t: pd.DataFrame) -> pd.DataFrame:
    """table_8c：每站一列，n_<型態>、median_<型態>（n < MIN_CELL_N 為 NaN）。

    - calm_dry_gt_windy_rain：靜風無雨是否 > 有風有雨；任一型 n < MIN_CELL_N 時為「無資料」
    - calm_dry_gt_windy_rain_all_n：同上但不套用 MIN_CELL_N，只在某型完全沒有資料時為「無資料」
    - calm_dry_is_highest：靜風無雨是否為四型最高；只和樣本數足夠的型態（共 n_valid_types 型）比較
    """
    rows = []
    for (region, sid, name), sub in df_t.groupby(
            ["geographic_region", "aq_station_id", "aq_station_name"], sort=False):
        groups = _pm25_by_type(sub)
        raw = {tp: y.median() for tp, y in groups.items()}
        med = {tp: raw[tp] if len(y) >= C.MIN_CELL_N else np.nan for tp, y in groups.items()}
        hi, lo = med[HIGHEST], med[LOWEST]
        others = [m for tp, m in med.items() if tp != HIGHEST and not np.isnan(m)]
        rows.append(dict(
            geographic_region=region, aq_station_id=sid, aq_station_name=name,
            **{f"n_{tp}": len(y) for tp, y in groups.items()},
            **{f"median_{tp}": m for tp, m in med.items()},
            calm_dry_gt_windy_rain=_yes_no(hi > lo, not np.isnan([hi, lo]).any()),
            calm_dry_gt_windy_rain_all_n=_yes_no(
                raw[HIGHEST] > raw[LOWEST], not np.isnan([raw[HIGHEST], raw[LOWEST]]).any()),
            calm_dry_is_highest=_yes_no(all(hi > m for m in others), not np.isnan(hi) and others),
            n_valid_types=sum(not np.isnan(m) for m in med.values())))
    out = pd.DataFrame(rows)
    out["_r"] = out["geographic_region"].map({r: i for i, r in enumerate(C.REGION_ORDER)})
    out["_sid"] = pd.to_numeric(out["aq_station_id"], errors="coerce")
    return out.sort_values(["_r", "_sid"]).drop(columns=["_r", "_sid"]).reset_index(drop=True)


def type_tests(df_t: pd.DataFrame) -> pd.DataFrame:
    """table_8d：全體與各季節的四型 Kruskal–Wallis，以及靜風無雨 vs 有風有雨的 Mann–Whitney。

    rank-biserial r > 0 代表靜風無雨的 PM2.5 傾向較高。資料列不獨立，p 值偏小，僅供參考。
    """
    scopes = [("全體", df_t)] + [(C.SEASON_LABELS_ZH[s], df_t[df_t["season"] == s])
                                for s in C.SEASON_ORDER]
    rows = []
    for scope, sub in scopes:
        groups = _pm25_by_type(sub)
        h, p, e2 = kruskal_eps2([y for y in groups.values() if len(y)])
        rows.append(dict(scope=scope, test="Kruskal–Wallis H", comparison="四型", n=len(sub),
                         statistic=h, p=p, effect_size=e2,
                         effect_label=f"ε²：{label_by_bins(e2, C.EPS2_EFFECT_BINS)}"))
        a, b = groups[HIGHEST], groups[LOWEST]
        u, p, r = mann_whitney_rb(a, b)
        rows.append(dict(scope=scope, test="Mann–Whitney U", comparison=f"{HIGHEST} vs {LOWEST}",
                         n=len(a) + len(b), statistic=u, p=p, effect_size=r,
                         effect_label=f"rank-biserial r：{label_by_bins(r, C.RB_EFFECT_BINS)}"))
    return pd.DataFrame(rows)


def thresholds_table(threshold: float) -> pd.DataFrame:
    """table_8e：實際使用的門檻。"""
    source = "全體風速中位數" if C.CALM_WIND_THRESHOLD is None else "config 指定"
    return pd.DataFrame([
        dict(item="靜風門檻", variable="wind_speed", threshold=threshold, unit="m/s",
             source=source, definition="靜風：≤ 門檻；有風：> 門檻"),
        dict(item="雨量門檻", variable="rainfall", threshold=C.RAIN_THRESHOLD, unit="mm",
             source="config 指定", definition="無雨：≤ 門檻；有雨：> 門檻"),
        dict(item="高污染門檻", variable="pm25", threshold=C.HIGH_PM25, unit="μg/m³",
             source="config 指定", definition="高污染日：> 門檻"),
        dict(item="WHO 24 小時建議值", variable="pm25", threshold=C.WHO_PM25_24H, unit="μg/m³",
             source="config 指定", definition="參考線與超過比例：> 門檻"),
    ])


def high_pollution_dates(df_t: pd.DataFrame) -> pd.DataFrame:
    """table_8f：高污染測站日（PM2.5 > HIGH_PM25）依日曆日彙總，每列一天。

    n_stations 為當天超標站數，型態欄位為其中各型態的站數。
    """
    high = df_t[df_t[C.TARGET] > C.HIGH_PM25]
    out = high.groupby("date").agg(n_stations=(C.TARGET, "size"), max_pm25=(C.TARGET, "max"),
                                   season=("season", "first"))
    out["season"] = out["season"].map(C.SEASON_LABELS_ZH)
    for tp in C.TYPE_ORDER:
        out[tp] = (high["weather_type"] == tp).groupby(high["date"]).sum()
    out = out.reset_index()
    out["date"] = out["date"].dt.strftime(C.DATE_FORMAT)
    return out
