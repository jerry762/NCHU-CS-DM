"""Grouped IQR anomaly detection for PM2.5 (station-day), Dataset v2.0.

The ANOVA results (anova_analysis.py) show strong season and geographic_region
main effects plus a significant season x geographic_region interaction, so a
single global IQR threshold mostly flags winter / South days. Here the upper
fence Q3 + k*IQR is computed within each season x geographic_region group
(16 groups) and checked against neighbouring stations, adjacent days, threshold
sensitivity and an alternative grouping (station x season).

Run from the repository root:
    python anova_analysis/src/iqr_anomaly.py
Outputs go to anova_analysis/tables/.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data" / "processed" / "integrated_dataset.csv"
OUT = Path(__file__).resolve().parents[1] / "tables"
SEAS = ["Spring", "Summer", "Autumn", "Winter"]
GEO = ["North", "West", "South", "East"]
WEATHER = ["wind_speed", "rainfall", "humidity", "temperature"]


def upper_fence(df: pd.DataFrame, keys: list[str] | None, k: float = 1.5) -> pd.Series:
    """Q3 + k*IQR of pm25, per group (or over all rows when keys is None)."""
    if keys:
        g = df.groupby(keys)["pm25"]
        q1, q3 = g.transform(lambda s: s.quantile(.25)), g.transform(lambda s: s.quantile(.75))
    else:
        q1 = pd.Series(df.pm25.quantile(.25), index=df.index)
        q3 = pd.Series(df.pm25.quantile(.75), index=df.index)
    return q3 + k * (q3 - q1)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    d = pd.read_csv(DATA).dropna(subset=["pm25"]).copy()
    d["date"] = pd.to_datetime(d["date"])
    res: dict = {"n": len(d)}

    # 1) one global threshold vs grouped (season x geographic_region) threshold
    d["global_upper"] = upper_fence(d, None)
    d["is_global"] = d.pm25 > d.global_upper
    d["group_upper"] = upper_fence(d, ["season", "geographic_region"])
    d["is_anomaly"] = d.pm25 > d.group_upper
    res["global_upper"] = float(d.global_upper.iloc[0])
    res["global_n"] = int(d.is_global.sum())
    res["grouped_n"] = int(d.is_anomaly.sum())
    for col, tag in (("is_global", "global"), ("is_anomaly", "grouped")):
        res[f"rate_pct_by_season_{tag}"] = (d.groupby("season")[col].mean() * 100).reindex(SEAS).round(2).to_dict()
        res[f"rate_pct_by_geo_{tag}"] = (d.groupby("geographic_region")[col].mean() * 100).reindex(GEO).round(2).to_dict()
    thr = d.groupby(["geographic_region", "season"]).group_upper.first().unstack()[SEAS].reindex(GEO).round(1)
    thr.to_csv(OUT / "iqr_thresholds.csv", encoding="utf-8-sig")

    # 2) threshold sensitivity
    res["sensitivity_n"] = {str(k): int((d.pm25 > upper_fence(d, ["season", "geographic_region"], k)).sum())
                            for k in (1.5, 2.0, 3.0)}

    # 3) stability: alternative grouping station x season
    alt = d.pm25 > upper_fence(d, ["aq_station_id", "season"])
    a, b = set(d.index[d.is_anomaly]), set(d.index[alt])
    res["alt_grouping_n"] = len(b)
    res["jaccard"] = round(len(a & b) / len(a | b), 3)
    res["share_of_main_also_flagged"] = round(len(a & b) / len(a), 3)

    # 4) verification: neighbouring stations (same day, same region) and adjacent days
    flagged = d.groupby(["date", "geographic_region"]).is_anomaly.agg(["sum", "size"])
    an = d[d.is_anomaly].copy()
    stats_rows = flagged.loc[list(zip(an.date, an.geographic_region))]
    an["region_share"] = (stats_rows["sum"] / stats_rows["size"]).to_numpy()
    an["region_stations"] = stats_rows["size"].to_numpy()
    multi = an[an.region_stations > 1]  # East has one station, so it is left out here
    res["regional_event_pct"] = round(float((multi.region_share >= .5).mean() * 100), 1)
    keys = set(zip(an.aq_station_id, an.date))
    one = pd.Timedelta(days=1)
    an["adjacent_day_flagged"] = [((s, t - one) in keys) or ((s, t + one) in keys)
                                  for s, t in zip(an.aq_station_id, an.date)]
    res["adjacent_day_pct"] = round(float(an.adjacent_day_flagged.mean() * 100), 1)

    # 5) weather on anomaly days, as deviation from the season x region mean
    wx = {}
    for v in WEATHER:
        dev = d[v] - d.groupby(["season", "geographic_region"])[v].transform("mean")
        x, y = dev[d.is_anomaly].dropna(), dev[~d.is_anomaly].dropna()
        wx[v] = dict(anomaly_mean_dev=round(float(x.mean()), 3), other_mean_dev=round(float(y.mean()), 3),
                     mannwhitney_p=float(stats.mannwhitneyu(x, y).pvalue))
    res["weather_deviation"] = wx

    # 6) days with the most stations flagged
    ev = (an.groupby("date").agg(stations=("pm25", "size"), max_pm25=("pm25", "max"),
                                 regions=("geographic_region", lambda s: ",".join(sorted(set(s), key=GEO.index))))
            .sort_values(["stations", "max_pm25"], ascending=False).head(6))
    res["top_event_days"] = [dict(date=i.strftime("%Y-%m-%d"), **{k: (v.item() if hasattr(v, "item") else v)
                              for k, v in r.items()}) for i, r in ev.iterrows()]

    cols = ["date", "aq_station_id", "aq_station_name", "geographic_region", "season", "pm25",
            "group_upper", "region_share", "adjacent_day_flagged"] + WEATHER
    an[cols].sort_values(["date", "aq_station_id"]).to_csv(OUT / "iqr_anomalies.csv", index=False,
                                                          encoding="utf-8-sig", date_format="%Y-%m-%d")
    (OUT / "iqr_summary.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
