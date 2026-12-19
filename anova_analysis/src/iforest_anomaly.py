"""Multivariate anomaly detection with Isolation Forest (PM2.5 + weather), Dataset v2.0.

Follows the grouped IQR step (iqr_anomaly.py). Because ANOVA shows large
season x geographic_region differences, every feature is first standardised
within its season x geographic_region group (z-score), so the forest looks for
station-days that are unusual *for their own season and region*, not just
winter or South days.

Features: pm25, temperature, humidity, log1p(rainfall), wind_speed.
Main setting: 500 trees, contamination fixed at the grouped-IQR rate so the
two methods flag the same number of station-days and can be compared.

Run from the repository root:
    python anova_analysis/src/iforest_anomaly.py
Needs iqr_anomaly.py to have been run first (reads tables/iqr_anomalies.csv).
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data" / "processed" / "integrated_dataset.csv"
OUT = Path(__file__).resolve().parents[1] / "tables"
RAW = ["pm25", "temperature", "humidity", "rainfall", "wind_speed"]
GROUP = ["season", "geographic_region"]
SEEDS = [0, 1, 2, 3, 4]


def features(d: pd.DataFrame) -> pd.DataFrame:
    x = d[RAW].copy()
    x["rainfall"] = np.log1p(x["rainfall"])
    g = x.groupby([d[c] for c in GROUP])
    return (x - g.transform("mean")) / g.transform("std")


def fit_flags(z: pd.DataFrame, contamination, seed: int) -> tuple[pd.Series, pd.Series]:
    m = IsolationForest(n_estimators=500, contamination=contamination, random_state=seed)
    m.fit(z)
    score = pd.Series(-m.score_samples(z), index=z.index)  # higher = more anomalous
    return pd.Series(m.predict(z) == -1, index=z.index), score


def jaccard(a: set, b: set) -> float:
    return round(len(a & b) / len(a | b), 3) if a | b else 1.0


def main() -> None:
    d = pd.read_csv(DATA).dropna(subset=RAW).reset_index(drop=True)
    d["date"] = pd.to_datetime(d["date"])
    iqr = pd.read_csv(OUT / "iqr_anomalies.csv", parse_dates=["date"])
    iqr_keys = set(zip(iqr.aq_station_id, iqr.date))
    d["is_iqr"] = [(s, t) in iqr_keys for s, t in zip(d.aq_station_id, d.date)]
    z = features(d)
    rate = d.is_iqr.mean()
    res: dict = {"n_complete": len(d), "contamination": round(float(rate), 4)}

    d["is_if"], d["if_score"] = fit_flags(z, rate, SEEDS[0])
    a, b = set(d.index[d.is_if]), set(d.index[d.is_iqr])
    res["if_n"] = int(d.is_if.sum())
    res["iqr_n_complete_case"] = int(d.is_iqr.sum())
    res["both_n"] = len(a & b)
    res["if_only_n"] = len(a - b)
    res["iqr_only_n"] = len(b - a)

    # stability across random seeds
    runs = [set(d.index[fit_flags(z, rate, s)[0]]) for s in SEEDS]
    res["seed_jaccard_mean"] = round(float(np.mean([jaccard(runs[i], runs[j])
                                     for i in range(len(runs)) for j in range(i + 1, len(runs))])), 3)
    # sensitivity to contamination, and sklearn's own 'auto' cut-off
    res["sensitivity_n"] = {str(c): int(fit_flags(z, c, SEEDS[0])[0].sum()) for c in (0.01, 0.02, 0.05)}
    res["auto_n"] = int(fit_flags(z, "auto", SEEDS[0])[0].sum())

    # what drives each flagged station-day: the feature with the largest |z|
    zabs = z.abs()
    d["main_driver"] = zabs.idxmax(axis=1)
    d["main_driver_sign"] = np.sign(z.to_numpy()[np.arange(len(z)), zabs.to_numpy().argmax(axis=1)])
    lab = {"pm25": "PM2.5", "temperature": "氣溫", "humidity": "濕度", "rainfall": "雨量", "wind_speed": "風速"}
    d["driver"] = [f"{lab[f]}{'偏高' if s > 0 else '偏低'}" for f, s in zip(d.main_driver, d.main_driver_sign)]
    res["driver_if_only"] = d[d.is_if & ~d.is_iqr].driver.value_counts().to_dict()
    res["driver_both"] = d[d.is_if & d.is_iqr].driver.value_counts().to_dict()
    res["mean_z_if_only"] = z[d.is_if & ~d.is_iqr].mean().round(2).to_dict()
    res["mean_z_both"] = z[d.is_if & d.is_iqr].mean().round(2).to_dict()
    res["pm25_mean"] = {k: round(float(d.loc[m, "pm25"].mean()), 2) for k, m in
                        {"if_only": d.is_if & ~d.is_iqr, "both": d.is_if & d.is_iqr,
                         "iqr_only": ~d.is_if & d.is_iqr, "normal": ~d.is_if & ~d.is_iqr}.items()}
    res["rainfall_median"] = {k: float(d.loc[m, "rainfall"].median()) for k, m in
                              {"if_only": d.is_if & ~d.is_iqr, "both": d.is_if & d.is_iqr,
                               "normal": ~d.is_if & ~d.is_iqr}.items()}
    # IF-only days with the most stations flagged (likely weather events)
    ev = (d[d.is_if & ~d.is_iqr].groupby("date")
            .agg(stations=("pm25", "size"), max_rain=("rainfall", "max"), max_wind=("wind_speed", "max"))
            .sort_values(["stations", "max_rain"], ascending=False).head(6))
    res["top_if_only_days"] = [dict(date=i.strftime("%Y-%m-%d"), stations=int(r.stations),
                                    max_rainfall=float(r.max_rain), max_wind=float(r.max_wind))
                               for i, r in ev.iterrows()]

    cols = ["date", "aq_station_id", "aq_station_name", "geographic_region", "season", "if_score",
            "is_iqr", "driver"] + RAW
    out = d[d.is_if][cols].sort_values("if_score", ascending=False)
    out.to_csv(OUT / "iforest_anomalies.csv", index=False, encoding="utf-8-sig", date_format="%Y-%m-%d")
    (OUT / "iforest_summary.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
