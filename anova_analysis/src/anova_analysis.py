"""PM2.5 group-difference analysis (ANOVA family) for Dataset v2.0.

Answers RQ1 (month / season differences) and RQ2 (geographic region and
Urban/Suburban differences), and provides a helper for comparing PM2.5
across K-means clusters (Experiment A).

Layers
------
1. One-way tests on station-days: classic ANOVA, Welch ANOVA, Kruskal-Wallis,
   effect sizes, and post-hoc tests (Games-Howell, Dunn-Holm).
2. Two-way ANOVA on log(PM2.5): season x geographic_region and
   season x region (Type II sums of squares, because cells are unbalanced).
3. Robustness against pseudo-replication: the same tests on station-month
   means, plus a linear mixed model with a random intercept per AQ station.

Usage:  python src/eda/anova_analysis.py
Output: outputs/tables/anova_*.csv, outputs/figures/anova_*.png
"""
from __future__ import annotations

import itertools
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import scikit_posthocs as sp
import statsmodels.formula.api as smf
from scipy import stats
from statsmodels.stats.anova import anova_lm
from statsmodels.stats.oneway import anova_oneway

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data" / "processed"
TABLES = ROOT / "outputs" / "tables"
FIGURES = ROOT / "outputs" / "figures"

SEASON_ORDER = ["Spring", "Summer", "Autumn", "Winter"]
GEO_ORDER = ["North", "West", "South", "East"]
REGION_ORDER = ["Urban", "Suburban"]
FACTORS = {
    "season": SEASON_ORDER,
    "month": list(range(1, 13)),
    "geographic_region": GEO_ORDER,
    "region": REGION_ORDER,
}


# --------------------------------------------------------------------------- #
# Loading
# --------------------------------------------------------------------------- #
def load() -> tuple[pd.DataFrame, pd.DataFrame]:
    opts = dict(
        dtype={"aq_station_id": "string", "weather_station_id": "string"},
        parse_dates=["date"],
        encoding="utf-8-sig",
    )
    full = pd.read_csv(DATA / "integrated_dataset.csv", **opts)
    complete = pd.read_csv(DATA / "integrated_dataset_complete.csv", **opts)
    # Univariate group comparison: every valid PM2.5 value (README 7.3 policy).
    pm = full.dropna(subset=["pm25"]).copy()
    # PM2.5 is right-skewed; log1p stabilises variance for parametric ANOVA.
    for df in (pm, complete):
        df["log_pm25"] = np.log1p(df["pm25"])
    return pm, complete


# --------------------------------------------------------------------------- #
# Effect sizes and post-hoc helpers
# --------------------------------------------------------------------------- #
def eta_omega_squared(groups: list[np.ndarray]) -> tuple[float, float]:
    allv = np.concatenate(groups)
    grand = allv.mean()
    ss_between = sum(len(g) * (g.mean() - grand) ** 2 for g in groups)
    ss_within = sum(((g - g.mean()) ** 2).sum() for g in groups)
    ss_total = ss_between + ss_within
    k, n = len(groups), len(allv)
    ms_within = ss_within / (n - k)
    eta2 = ss_between / ss_total
    omega2 = (ss_between - (k - 1) * ms_within) / (ss_total + ms_within)
    return eta2, omega2


def epsilon_squared_kw(h: float, n: int) -> float:
    """Effect size for Kruskal-Wallis H (Tomczak & Tomczak, 2014)."""
    return h / ((n**2 - 1) / (n + 1))


def games_howell(df: pd.DataFrame, value: str, factor: str, order) -> pd.DataFrame:
    """Pairwise post-hoc test that does not assume equal variances or sizes."""
    g = df.groupby(factor)[value]
    stats_ = pd.DataFrame({"n": g.size(), "mean": g.mean(), "var": g.var(ddof=1)})
    stats_ = stats_.reindex([o for o in order if o in stats_.index])
    k = len(stats_)
    rows = []
    for a, b in itertools.combinations(stats_.index, 2):
        na, ma, va = stats_.loc[a]
        nb, mb, vb = stats_.loc[b]
        se2 = va / na + vb / nb
        diff = ma - mb
        t = diff / np.sqrt(se2)
        dof = se2**2 / ((va / na) ** 2 / (na - 1) + (vb / nb) ** 2 / (nb - 1))
        p = stats.studentized_range.sf(abs(t) * np.sqrt(2), k, dof)
        # Hedges' g style standardised difference with pooled SD
        sd_pooled = np.sqrt(((na - 1) * va + (nb - 1) * vb) / (na + nb - 2))
        rows.append(
            dict(group_a=a, group_b=b, mean_diff=diff, t=t, df=dof,
                 p_adj=min(p, 1.0), cohen_d=diff / sd_pooled)
        )
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------- #
# Layer 1: one-way tests on station-days
# --------------------------------------------------------------------------- #
def one_way(df: pd.DataFrame, factor: str, order, value: str = "pm25") -> dict:
    groups = [df.loc[df[factor] == lvl, value].to_numpy() for lvl in order
              if (df[factor] == lvl).any()]
    n = sum(len(g) for g in groups)

    f_classic, p_classic = stats.f_oneway(*groups)
    welch = anova_oneway(groups, use_var="unequal")
    lev_stat, lev_p = stats.levene(*groups, center="median")  # Brown-Forsythe
    h, p_kw = stats.kruskal(*groups)
    eta2, omega2 = eta_omega_squared(groups)

    # Normality of residuals: with n in the thousands Shapiro rejects almost
    # anything, so report skewness/kurtosis and inspect the Q-Q plot instead.
    resid = np.concatenate([g - g.mean() for g in groups])
    return dict(
        factor=factor, value=value, k=len(groups), n=n,
        anova_F=f_classic, anova_p=p_classic,
        welch_F=welch.statistic, welch_df2=welch.df[1], welch_p=welch.pvalue,
        levene_W=lev_stat, levene_p=lev_p,
        resid_skew=stats.skew(resid), resid_excess_kurtosis=stats.kurtosis(resid),
        kruskal_H=h, kruskal_p=p_kw,
        eta2=eta2, omega2=omega2, epsilon2_kw=epsilon_squared_kw(h, n),
    )


def describe(df: pd.DataFrame, factor: str, order) -> pd.DataFrame:
    out = (df.groupby(factor)["pm25"]
             .agg(n="count", mean="mean", sd="std", median="median",
                  q1=lambda s: s.quantile(0.25), q3=lambda s: s.quantile(0.75))
             .reindex([o for o in order if o in df[factor].unique()]))
    out.insert(0, "factor", factor)
    return out.reset_index(names="level")


# --------------------------------------------------------------------------- #
# Layer 2: two-way ANOVA
# --------------------------------------------------------------------------- #
def two_way(df: pd.DataFrame, a: str, b: str, value: str = "log_pm25") -> pd.DataFrame:
    model = smf.ols(f"{value} ~ C({a}) * C({b})", data=df).fit()
    table = anova_lm(model, typ=2)
    ss_res = table.loc["Residual", "sum_sq"]
    table["partial_eta2"] = table["sum_sq"] / (table["sum_sq"] + ss_res)
    table.loc["Residual", "partial_eta2"] = np.nan
    table.insert(0, "model", f"{value} ~ {a} * {b}")
    return table.reset_index(names="term")


# --------------------------------------------------------------------------- #
# Layer 3: robustness (aggregation + mixed model)
# --------------------------------------------------------------------------- #
def station_month_means(df: pd.DataFrame) -> pd.DataFrame:
    keys = ["aq_station_id", "aq_station_name", "geographic_region", "region",
            "month", "season"]
    sm = df.groupby(keys, as_index=False)["pm25"].mean()
    sm["log_pm25"] = np.log1p(sm["pm25"])
    return sm


def mixed_model(df: pd.DataFrame) -> pd.DataFrame:
    """Random intercept per AQ station absorbs repeated station-day measures."""
    m = smf.mixedlm("log_pm25 ~ C(season) + C(geographic_region) + C(region)",
                    data=df, groups=df["aq_station_id"]).fit(reml=True)
    res = pd.DataFrame({"coef": m.params, "se": m.bse, "z": m.tvalues,
                        "p": m.pvalues})
    # exp(coef) - 1 is approximately the % change in PM2.5 vs the reference level
    res["approx_pct_change"] = (np.exp(res["coef"]) - 1) * 100
    return res.reset_index(names="term")


def compare_clusters(df: pd.DataFrame, cluster_col: str = "cluster") -> dict:
    """Experiment A helper: does PM2.5 differ across weather-only clusters?"""
    order = sorted(df[cluster_col].unique())
    return one_way(df, cluster_col, order)


# --------------------------------------------------------------------------- #
# Figures
# --------------------------------------------------------------------------- #
def boxplots(df: pd.DataFrame) -> None:
    plt.rcParams["font.sans-serif"] = ["Microsoft JhengHei", "Noto Sans CJK TC",
                                       "DejaVu Sans"]
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.5), sharey=True)
    for ax, (factor, order) in zip(axes, [("season", SEASON_ORDER),
                                          ("geographic_region", GEO_ORDER),
                                          ("region", REGION_ORDER)]):
        data = [df.loc[df[factor] == o, "pm25"] for o in order]
        ax.boxplot(data, tick_labels=order, showfliers=False)
        ax.scatter(range(1, len(order) + 1), [d.mean() for d in data],
                   marker="D", color="#c0392b", zorder=3, label="mean")
        ax.set_title(f"PM2.5 by {factor}")
        ax.grid(axis="y", alpha=0.3)
    axes[0].set_ylabel("PM2.5 (μg/m³)")
    axes[0].legend()
    fig.tight_layout()
    fig.savefig(FIGURES / "anova_boxplots.png", dpi=150)
    plt.close(fig)

    # Interaction plot for the two-way ANOVA
    fig, ax = plt.subplots(figsize=(7, 4.5))
    means = df.groupby(["season", "geographic_region"])["pm25"].mean().unstack()
    for geo in GEO_ORDER:
        ax.plot(SEASON_ORDER, means.loc[SEASON_ORDER, geo], marker="o", label=geo)
    ax.set_ylabel("Mean PM2.5 (μg/m³)")
    ax.set_title("Season × Geographic region interaction")
    ax.legend()
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(FIGURES / "anova_interaction_season_geo.png", dpi=150)
    plt.close(fig)

    # Q-Q plot of residuals: raw vs log scale (justifies the transform)
    fig, axes = plt.subplots(1, 2, figsize=(10, 4))
    for ax, col in zip(axes, ["pm25", "log_pm25"]):
        resid = df[col] - df.groupby("season")[col].transform("mean")
        stats.probplot(resid, dist="norm", plot=ax)
        ax.set_title(f"Q-Q of residuals ({col} ~ season)")
    fig.tight_layout()
    fig.savefig(FIGURES / "anova_qq_residuals.png", dpi=150)
    plt.close(fig)


# --------------------------------------------------------------------------- #
def main() -> None:
    TABLES.mkdir(parents=True, exist_ok=True)
    FIGURES.mkdir(parents=True, exist_ok=True)
    pm, complete = load()

    # Layer 1
    pd.concat([describe(pm, f, o) for f, o in FACTORS.items()]).to_csv(
        TABLES / "anova_descriptives.csv", index=False, encoding="utf-8-sig")
    oneway = pd.DataFrame(
        [one_way(pm, f, o, v) for f, o in FACTORS.items() for v in ("pm25", "log_pm25")])
    oneway.to_csv(TABLES / "anova_oneway.csv", index=False, encoding="utf-8-sig")

    gh = pd.concat([games_howell(pm, "pm25", f, o).assign(factor=f)
                    for f, o in FACTORS.items() if f != "month"])
    gh.to_csv(TABLES / "anova_posthoc_games_howell.csv", index=False,
              encoding="utf-8-sig")
    dunn = []
    for f, o in FACTORS.items():
        if f == "month":
            continue
        mat = sp.posthoc_dunn(pm, val_col="pm25", group_col=f, p_adjust="holm")
        mat = mat.reindex(index=o, columns=o)
        for a, b in itertools.combinations(o, 2):
            dunn.append(dict(factor=f, group_a=a, group_b=b, p_holm=mat.loc[a, b]))
    pd.DataFrame(dunn).to_csv(TABLES / "anova_posthoc_dunn.csv", index=False,
                              encoding="utf-8-sig")

    # Layer 2
    pd.concat([two_way(pm, "season", "geographic_region"),
               two_way(pm, "season", "region")]).to_csv(
        TABLES / "anova_twoway.csv", index=False, encoding="utf-8-sig")

    # Layer 3
    sm = station_month_means(pm)
    robust = pd.DataFrame(
        [one_way(sm, f, o, "pm25") for f, o in FACTORS.items() if f != "month"])
    robust.insert(0, "unit", "station-month mean (n=204)")
    robust.to_csv(TABLES / "anova_robust_station_month.csv", index=False,
                  encoding="utf-8-sig")
    two_way(sm, "season", "geographic_region").to_csv(
        TABLES / "anova_twoway_station_month.csv", index=False, encoding="utf-8-sig")
    mixed_model(pm).to_csv(TABLES / "anova_mixed_model.csv", index=False,
                           encoding="utf-8-sig")

    boxplots(pm)

    cols = ["factor", "value", "k", "n", "welch_F", "welch_p", "kruskal_p",
            "levene_p", "omega2", "epsilon2_kw"]
    with pd.option_context("display.width", 160, "display.precision", 4):
        print(oneway[cols].to_string(index=False))
        print("\nRobust (station-month means):")
        print(robust[["factor", "n", "welch_F", "welch_p", "kruskal_p", "omega2"]]
              .to_string(index=False))


if __name__ == "__main__":
    main()
