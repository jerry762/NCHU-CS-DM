"""天氣型態（fig_6a～6d）與偏相關（fig_7）的繪圖函式。

字型與中英文切換沿用 plots.py（先呼叫 plots.setup_font()）；找不到中文字型時改用英文標籤。
"""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

import numpy as np
import pandas as pd
from matplotlib.colors import to_rgb

from . import config as C
from . import plots
from .partial_corr import CONTROL_B
from .plots import Patch, plt, region_label, season_label, t, var_label
from .weather_type import HIGHEST, LOWEST

_TYPE_EN = {"靜風無雨": "Calm, dry", "靜風有雨": "Calm, rainy",
            "有風無雨": "Windy, dry", "有風有雨": "Windy, rainy"}
INK, MUTED, EDGE = "#222222", "#555555", "#5B6675"   # EDGE：讓最淺的型態色在白底上看得見
REF_COLOR = "#B5452C"


def type_label(tp):
    return t(tp, _TYPE_EN[tp])


def _fmt1(x):
    """四捨五入到 1 位小數（內建格式化會把 17.95 顯示成 17.9）。"""
    return str(Decimal(f"{x:.6f}").quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def _finish(fig, path, title, subtitle, n, extra=""):
    note = t(f"n = {n:,} 測站日，{C.EXPECTED_N_STATIONS} 站，2025 年",
             f"n = {n:,} station-days, {C.EXPECTED_N_STATIONS} stations, 2025")
    if extra:
        note += t("；", "; ") + extra
    h = fig.get_figheight()
    fig.text(0.5, 1 - 0.14 / h, title, ha="center", va="top", fontsize=15, fontweight="bold", color=INK)
    fig.text(0.5, 1 - 0.47 / h, subtitle, ha="center", va="top", fontsize=10.5, color=MUTED)
    fig.text(0.5, 0.08 / h, note, ha="center", va="bottom", fontsize=9, color=MUTED)
    fig.tight_layout(rect=(0, 0.28 / h, 1, 1 - 0.72 / h))
    fig.savefig(path, dpi=C.FIG_DPI, facecolor="white")
    plt.close(fig)
    return path


def _clean(ax, grid_axis):
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis=grid_axis, alpha=0.25)
    ax.set_axisbelow(True)


def _type_handles():
    return [Patch(facecolor=C.TYPE_COLORS[tp], edgecolor=EDGE, label=type_label(tp))
            for tp in C.TYPE_ORDER]


def _box_with_points(ax, data, positions, colors, width, size, alpha):
    """箱型（半透明）＋抖動散點＋菱形平均，風格比照 TimeAndSpaceAnalysis。"""
    rng = np.random.default_rng(C.RANDOM_STATE)
    for pos, y, color in zip(positions, data, colors):
        jitter = rng.uniform(-width * 0.42, width * 0.42, len(y))
        ax.scatter(pos + jitter, y, s=size, color=color, alpha=alpha, edgecolor=EDGE,
                   linewidth=0.2, zorder=2)
    bp = ax.boxplot(data, positions=positions, widths=width, patch_artist=True, showfliers=False,
                    medianprops=dict(color=INK, lw=2), boxprops=dict(edgecolor=INK, lw=1.1),
                    whiskerprops=dict(color=INK), capprops=dict(color=INK), zorder=3)
    for box, color in zip(bp["boxes"], colors):
        box.set_facecolor((*to_rgb(color), 0.55))
    ax.scatter(positions, [np.mean(y) for y in data], marker="D", s=30, color=INK,
               edgecolor="white", linewidth=0.8, zorder=5)


# ---------------------------------------------------------------- 6a
def plot_type_boxplot(df_t: pd.DataFrame, summary: pd.DataFrame, path):
    fig, ax = plt.subplots(figsize=(11, 7))
    s = summary.set_index("weather_type")
    pos = np.arange(1, 5)
    data = [df_t.loc[df_t["weather_type"] == tp, C.TARGET].to_numpy() for tp in C.TYPE_ORDER]
    _box_with_points(ax, data, pos, [C.TYPE_COLORS[tp] for tp in C.TYPE_ORDER], 0.55, 12, 0.35)
    for value, zh, en in [(C.WHO_PM25_24H, "WHO 24 小時建議值", "WHO 24-h guideline"),
                          (C.HIGH_PM25, "高污染日門檻", "High-pollution cutoff")]:
        ax.axhline(value, color=REF_COLOR, ls="--", lw=1.1, zorder=4)
        ax.text(5.28, value + 0.5, t(f"{zh} {value:g}", f"{en} {value:g}"), ha="right", va="bottom",
                fontsize=9, color=REF_COLOR, zorder=6)
    top = df_t[C.TARGET].max()
    for p, tp in zip(pos, C.TYPE_ORDER):
        r = s.loc[tp]
        ax.text(p, top + 6.5, t(f"中位數 {_fmt1(r['median'])}", f"Median {_fmt1(r['median'])}"),
                ha="center", fontsize=12, fontweight="bold", color=INK)
        ax.text(p, top + 3.4, f"n = {int(r['n']):,}", ha="center", fontsize=10.5, color=INK)
        ax.text(p, top + 1, t(f"> {C.HIGH_PM25:g} 共 {int(r['n_high'])} 個測站日",
                              f"> {C.HIGH_PM25:g}: {int(r['n_high'])} station-days"),
                ha="center", fontsize=9.5, color=REF_COLOR)
    ax.set_xticks(pos, [type_label(tp) for tp in C.TYPE_ORDER], fontsize=12)
    ax.set_xlim(0.5, 5.3)
    ax.set_ylim(-1, top + 10)
    ax.set_xlabel(t("天氣型態", "Weather type"))
    ax.set_ylabel(var_label(C.TARGET))
    _clean(ax, "y")
    return _finish(fig, path,
                   t("靜風無雨時 PM2.5 整體偏高，有風有雨時最低",
                     "PM2.5 is highest on calm, dry days and lowest on windy, rainy days"),
                   t("每點為一個測站日；箱內橫線為中位數，菱形為平均",
                     "Each dot is one station-day; line = median, diamond = mean"), len(df_t))


# ---------------------------------------------------------------- 6b
def plot_high_pollution_share(summary: pd.DataFrame, path):
    s = summary.set_index("weather_type")
    total, high = int(s.loc["全體", "n"]), int(s.loc["全體", "n_high"])
    bars = [("pct_of_all", t(f"全部測站日\n(n = {total:,})", f"All station-days\n(n = {total:,})")),
            ("pct_of_all_high", t(f"高污染日（> {C.HIGH_PM25:g}）\n(n = {high})",
                                  f"High pollution (> {C.HIGH_PM25:g})\n(n = {high})"))]
    fig, ax = plt.subplots(figsize=(12, 5))
    for y, (col, _) in zip([1, 0], bars):
        left = 0.0
        for tp in C.TYPE_ORDER:
            w = s.loc[tp, col]
            ax.barh(y, w, left=left, height=0.52, color=C.TYPE_COLORS[tp], edgecolor="white", lw=2)
            if w >= 4:
                ax.text(left + w / 2, y, f"{w:.1f}%", ha="center", va="center",
                        fontsize=17 if tp == HIGHEST else 13,
                        fontweight="bold" if tp == HIGHEST else "normal",
                        color="white" if tp in C.TYPE_ORDER[:2] else INK)
            else:   # 太窄放不下，標在外側
                ax.text(left + w + 0.6, y, f"{w:.1f}%", ha="left", va="center", fontsize=12, color=INK)
            left += w
    ax.set_yticks([1, 0], [label for _, label in bars], fontsize=12)
    ax.set_xlim(0, 105)
    ax.set_ylim(-0.45, 1.45)
    ax.set_xticks(range(0, 101, 20))
    ax.set_xlabel(t("各天氣型態佔比（%）", "Share of each weather type (%)"))
    _clean(ax, "x")
    ax.legend(handles=_type_handles(), loc="lower center", bbox_to_anchor=(0.476, 1.0), ncol=4,
              frameon=False, fontsize=11)
    a, b = s.loc[HIGHEST, "pct_of_all"], s.loc[HIGHEST, "pct_of_all_high"]
    return _finish(fig, path,
                   t(f"靜風無雨只佔全年 {a:.0f}%，卻佔高污染日 {b:.0f}%",
                     f"Calm, dry days: {a:.0f}% of the year but {b:.0f}% of high-pollution days"),
                   t(f"高污染日：PM2.5 > {C.HIGH_PM25:g} μg/m³ 的測站日",
                     f"High pollution: station-days with PM2.5 > {C.HIGH_PM25:g} μg/m³"), total)


# ---------------------------------------------------------------- 6c
def plot_type_by_season(df_t: pd.DataFrame, by_season: pd.DataFrame, path):
    fig, ax = plt.subplots(figsize=(14, 7.2))
    top = df_t[C.TARGET].max()
    centers = []
    for i, s in enumerate(C.SEASON_ORDER):
        pos = i * 4.8 + np.arange(4)
        centers.append(pos.mean())
        sub = df_t[df_t["season"] == s]
        data = [sub.loc[sub["weather_type"] == tp, C.TARGET].to_numpy() for tp in C.TYPE_ORDER]
        _box_with_points(ax, data, pos, [C.TYPE_COLORS[tp] for tp in C.TYPE_ORDER], 0.74, 6, 0.3)
        rows = by_season[by_season["season"] == C.SEASON_LABELS_ZH[s]].set_index("weather_type")
        for p, tp in zip(pos, C.TYPE_ORDER):
            ax.text(p, top + 4.6, _fmt1(rows.loc[tp, "median"]), ha="center", fontsize=11.5,
                    fontweight="bold", color=INK)
            ax.text(p, top + 2, f"n={int(rows.loc[tp, 'n'])}", ha="center", fontsize=8.5, color=MUTED)
        if i:
            ax.axvline(pos[0] - 0.9, color="#CCCCCC", lw=0.8)
    ax.text(-0.65, top + 4.6, t("中位數", "Median"), ha="right", fontsize=9.5, color=MUTED)
    ax.set_xticks(centers, [season_label(s) for s in C.SEASON_ORDER], fontsize=13)
    ax.set_xlim(-1.75, 3 * 4.8 + 3.7)
    ax.set_ylim(-1, top + 8)
    ax.set_xlabel(t("季節", "Season"))
    ax.set_ylabel(var_label(C.TARGET))
    _clean(ax, "y")
    ax.legend(handles=_type_handles(), loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=4,
              frameon=False, fontsize=11)
    return _finish(fig, path,
                   t("四季都是靜風無雨最高、有風有雨最低，季節改變的是整體高低",
                     "In every season calm, dry days are highest and windy, rainy days lowest"),
                   t("每點為一個測站日；箱內橫線為中位數，菱形為平均",
                     "Each dot is one station-day; line = median, diamond = mean"), len(df_t),
                   t("冬季為同年 1、2、12 月", "Winter = Jan, Feb, Dec of 2025"))


# ---------------------------------------------------------------- 6d
def plot_station_dumbbell(by_station: pd.DataFrame, n_total: int, path):
    hi, lo = f"median_{HIGHEST}", f"median_{LOWEST}"
    d = by_station.copy()
    d["_r"] = d["geographic_region"].map({r: i for i, r in enumerate(C.REGION_ORDER)})
    d["_diff"] = d[hi] - d[lo]
    d = d.sort_values(["_r", "_diff"], ascending=[True, False], na_position="last").reset_index(drop=True)
    fig, ax = plt.subplots(figsize=(11, 8.5))
    for i, r in d.iterrows():
        y = len(d) - 1 - i
        if not np.isnan(r["_diff"]):
            ax.plot([r[lo], r[hi]], [y, y], color=C.REGION_COLORS[r["geographic_region"]],
                    lw=3, alpha=0.7, zorder=2)
        for col, tp in [(lo, LOWEST), (hi, HIGHEST)]:
            if not np.isnan(r[col]):
                ax.scatter(r[col], y, s=95, color=C.TYPE_COLORS[tp], edgecolor=INK, lw=0.9, zorder=3)
        lacking = [tp for tp in (HIGHEST, LOWEST) if np.isnan(r[f"median_{tp}"])]
        if lacking:
            txt = t("、", ", ").join(f"{type_label(tp)} n = {r[f'n_{tp}']}" for tp in lacking)
            # 標在缺少的那一側：缺靜風無雨在右，缺有風有雨在左
            left_side = lacking == [LOWEST]
            x = r[hi] - 0.4 if left_side else r[lo] + 0.4
            ax.text(x, y, t(f"無資料（{txt}）", f"No data ({txt})"), va="center",
                    ha="right" if left_side else "left", fontsize=9.5, color=MUTED)
        else:
            ax.text(r[hi] + 0.4, y, ("+" if r["_diff"] > 0 else "") + _fmt1(r["_diff"]), va="center", fontsize=9.5, color=INK)
    ax.set_yticks(range(len(d)), [r["aq_station_name"] if plots.USE_ZH else f"ID {r['aq_station_id']}"
                                  for _, r in d.iloc[::-1].iterrows()], fontsize=11)
    ax.set_xlim(0, d[[hi, lo]].max().max() + 2)
    ax.set_xlabel(t("PM2.5 中位數（μg/m³）", "Median PM2.5 (μg/m³)"))
    ax.set_ylabel(t("空品測站（依地區、再依差距排序）", "AQ station (by region, then difference)"))
    _clean(ax, "x")
    dot = dict(marker="o", ls="", ms=9, markeredgecolor=INK)
    handles = [plt.Line2D([], [], color=C.TYPE_COLORS[tp], label=type_label(tp), **dot)
               for tp in (LOWEST, HIGHEST)]
    drawn = set(d.loc[d["_diff"].notna(), "geographic_region"])
    handles += [plt.Line2D([], [], color=C.REGION_COLORS[r], lw=3, alpha=0.7, label=region_label(r))
                for r in C.REGION_ORDER if r in drawn]
    ax.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=6, frameon=False,
              fontsize=10, columnspacing=1.2)
    flag = d["calm_dry_gt_windy_rain"]
    yes, valid = int((flag == "是").sum()), int(flag.isin(["是", "否"]).sum())
    return _finish(fig, path,
                   t(f"樣本數足夠的 {valid} 站中，有 {yes} 站靜風無雨高於有風有雨",
                     f"Calm, dry exceeds windy, rainy at {yes} of {valid} stations with enough data"),
                   t("每列一站，線段右側數字為兩型中位數的差",
                     "One row per station; number = difference between the two medians"), n_total,
                   t(f"型態 n < {C.MIN_CELL_N} 時標示「無資料」",
                     f"'No data' = fewer than {C.MIN_CELL_N} station-days of that type"))


# ---------------------------------------------------------------- 7
def plot_partial_corr(tbl: pd.DataFrame, n_total: int, path):
    d = tbl[tbl["control"] == CONTROL_B].set_index("variable")
    order = d["partial_rho"].abs().sort_values(ascending=False).index
    fig, ax = plt.subplots(figsize=(11, 6.2))
    series = [("spearman_rho", "spearman_ci_low", "spearman_ci_high", 0.19, "#B9BEC5",
               t("單獨看（Spearman ρ）", "Alone (Spearman ρ)")),
              ("partial_rho", "ci_low", "ci_high", -0.19, "#1F4E5F",
               t("控制後（偏相關 ρ）", "Controlled (partial ρ)"))]
    for col, low, high, offset, color, label in series:
        for i, v in enumerate(order):
            y = len(order) - 1 - i + offset
            r = d.loc[v]
            ax.barh(y, r[col], height=0.34, color=color, label=label if i == 0 else None, zorder=2)
            ax.errorbar(r[col], y, xerr=[[r[col] - r[low]], [r[high] - r[col]]], color=INK,
                        capsize=3.5, lw=1.2, zorder=3)
            ax.text(max(r[high], 0) + 0.008, y, f"{r[col]:.2f}".replace("-", "−"), va="center",
                    fontsize=11, color=INK, fontweight="bold" if offset < 0 else "normal")
    ax.axvline(0, color=INK, lw=1.1, zorder=4)
    ax.set_xlim(-0.5, 0.1)
    ax.set_yticks(range(len(order)), [var_label(v) for v in order[::-1]], fontsize=12)
    ax.set_xlabel(t("與 PM2.5 的相關係數 ρ（無單位）", "Correlation with PM2.5, ρ (unitless)"))
    ax.set_ylabel(t("氣象變數", "Weather variable"))
    _clean(ax, "x")
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=2, frameon=False, fontsize=11)
    return _finish(fig, path,
                   t("控制其他因素後，風速的關聯略為增強，溫度的關聯接近 0",
                     "After controls, wind is slightly stronger and temperature is near zero"),
                   t("控制月份、測站與其他三項氣象；誤差線為 95% CI（日期 block bootstrap）",
                     "Controls: month, station, other weather variables; bars = 95% CI (block bootstrap by date)"),
                   n_total)
