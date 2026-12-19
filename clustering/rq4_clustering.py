"""RQ4：能否辨識具有共同特徵的污染型態？（K-means 兩組對照實驗 + DBSCAN 對照）

執行：python clustering/rq4_clustering.py
輸出：clustering/outputs/{tables,figures}/、run_log.json、run_console.log

每一個設定（實驗 × 前處理 × k）都會記錄：
  inertia、迭代次數、Silhouette、Davies–Bouldin、Calinski–Harabasz、群組大小、
  訓練時間（fit）、指標計算時間、初始化穩定性（ARI）、子樣本穩定性（ARI）、
  各群剖面（原始單位平均、PM2.5 分位數、季節／地區組成）、
  PM2.5 跨群差異檢定（Kruskal–Wallis、ANOVA、效果量）、群與季節／地區的 Cramér's V。
"""
from __future__ import annotations

import itertools
import json
import platform
import sys
import time
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import scipy  # noqa: E402
import sklearn  # noqa: E402
from matplotlib import font_manager  # noqa: E402
from scipy import stats  # noqa: E402
from sklearn.cluster import DBSCAN, KMeans  # noqa: E402
from sklearn.decomposition import PCA  # noqa: E402
from sklearn.metrics import (adjusted_rand_score, calinski_harabasz_score,  # noqa: E402
                             davies_bouldin_score, silhouette_score)
from sklearn.neighbors import NearestNeighbors  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config as C  # noqa: E402

CORE = C.WEATHER_VARS + [C.TARGET]


# --------------------------------------------------------------------------- #
# 共用工具
# --------------------------------------------------------------------------- #
class Tee:
    def __init__(self, path: Path):
        self.f = open(path, "w", encoding="utf-8")
        self.stdout = sys.stdout

    def write(self, s):
        self.stdout.write(s)
        self.f.write(s)

    def flush(self):
        self.stdout.flush()
        self.f.flush()


def setup_font() -> None:
    available = {f.name for f in font_manager.fontManager.ttflist}
    for name in C.CJK_FONT_CANDIDATES:
        if name in available:
            plt.rcParams["font.family"] = [name, "DejaVu Sans"]
            break
    plt.rcParams["axes.unicode_minus"] = False


def load() -> pd.DataFrame:
    df = pd.read_csv(C.DATA_COMPLETE, encoding="utf-8-sig")
    assert len(df) == C.EXPECTED_ROWS, f"列數 {len(df)} ≠ {C.EXPECTED_ROWS}"
    assert not df.duplicated(["aq_station_id", "date"]).any(), "主鍵重複"
    assert df[CORE].notna().all().all(), "核心變數有缺值"
    return df.reset_index(drop=True)


def build_X(df: pd.DataFrame, cols: list[str], prep: str, within_season: bool = False) -> np.ndarray:
    """前處理：log → 雨量 log1p；之後 z-score（全體或季節內）。"""
    X = df[cols].astype(float).copy()
    if prep == "log":
        for c in C.LOG_VARS:
            if c in X:
                X[c] = np.log1p(X[c])
    if within_season:
        g = X.groupby(df["season"])
        X = (X - g.transform("mean")) / g.transform("std", ddof=0)
    else:
        X = (X - X.mean()) / X.std(ddof=0)
    return X.to_numpy()


def relabel_by_pm25(labels: np.ndarray, pm25: np.ndarray) -> np.ndarray:
    """群編號依群平均 PM2.5 由低到高重排（0 = 最乾淨），只改名稱不改分群。"""
    uniq = [u for u in np.unique(labels) if u != -1]
    order = sorted(uniq, key=lambda u: pm25[labels == u].mean())
    mapping = {old: new for new, old in enumerate(order)}
    mapping[-1] = -1
    return np.array([mapping[l] for l in labels])


def cramers_v(a: pd.Series, b: pd.Series) -> float:
    ct = pd.crosstab(a, b)
    chi2 = stats.chi2_contingency(ct, correction=False)[0]
    n = ct.to_numpy().sum()
    r, c = ct.shape
    return float(np.sqrt(chi2 / (n * (min(r, c) - 1))))


def pm25_test(pm: np.ndarray, labels: np.ndarray) -> dict:
    groups = [pm[labels == u] for u in np.unique(labels) if u != -1]
    k, n = len(groups), sum(len(g) for g in groups)
    h, p_kw = stats.kruskal(*groups)
    f, p_f = stats.f_oneway(*groups)
    grand = np.concatenate(groups).mean()
    ss_b = sum(len(g) * (g.mean() - grand) ** 2 for g in groups)
    ss_t = ((np.concatenate(groups) - grand) ** 2).sum()
    return {"kw_H": h, "kw_p": p_kw, "kw_eps2": (h - k + 1) / (n - k),
            "anova_F": f, "anova_p": p_f, "eta2": ss_b / ss_t}


def pairwise_mwu(pm: np.ndarray, labels: np.ndarray) -> pd.DataFrame:
    uniq = [u for u in np.unique(labels) if u != -1]
    pairs = list(itertools.combinations(uniq, 2))
    rows = []
    for a, b in pairs:
        x, y = pm[labels == a], pm[labels == b]
        u, p = stats.mannwhitneyu(x, y, alternative="two-sided")
        rb = 1 - 2 * u / (len(x) * len(y))  # rank-biserial（正值 = b 較高）
        rows.append({"cluster_a": a, "cluster_b": b, "median_a": np.median(x),
                     "median_b": np.median(y), "U": u, "p_raw": p,
                     "p_bonferroni": min(1.0, p * len(pairs)), "rank_biserial": -rb})
    return pd.DataFrame(rows)


def profile(df: pd.DataFrame, labels: np.ndarray, meta: dict) -> pd.DataFrame:
    rows = []
    n = len(labels)
    for u in sorted(np.unique(labels)):
        m = labels == u
        sub = df[m]
        r = {**meta, "cluster": int(u), "n": int(m.sum()), "share": m.sum() / n}
        for v in CORE:
            r[f"{v}_mean"] = sub[v].mean()
        r["rain_day_share"] = (sub["rainfall"] > 0).mean()
        r["pm25_median"] = sub["pm25"].median()
        r["pm25_q1"] = sub["pm25"].quantile(0.25)
        r["pm25_q3"] = sub["pm25"].quantile(0.75)
        for s in C.SEASON_ORDER:
            r[f"season_{s}"] = (sub["season"] == s).mean()
        for g in C.REGION_ORDER:
            r[f"region_{g}"] = (sub["geographic_region"] == g).mean()
        rows.append(r)
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------- #
# K-means
# --------------------------------------------------------------------------- #
def stability(X: np.ndarray, k: int, ref: np.ndarray) -> dict:
    t0 = time.perf_counter()
    seed_labels = [KMeans(k, n_init=1, random_state=s).fit_predict(X) for s in range(C.N_SEEDS)]
    seed_ari = [adjusted_rand_score(a, b) for a, b in itertools.combinations(seed_labels, 2)]
    rng = np.random.default_rng(C.RANDOM_STATE)
    boot_ari = []
    for _ in range(C.N_BOOTSTRAP):
        idx = rng.choice(len(X), int(C.BOOT_FRAC * len(X)), replace=False)
        km = KMeans(k, n_init=C.N_INIT, random_state=C.RANDOM_STATE).fit(X[idx])
        boot_ari.append(adjusted_rand_score(ref, km.predict(X)))
    return {"seed_ari_mean": np.mean(seed_ari), "seed_ari_min": np.min(seed_ari),
            "boot_ari_mean": np.mean(boot_ari), "boot_ari_std": np.std(boot_ari),
            "boot_ari_min": np.min(boot_ari), "stability_time_s": time.perf_counter() - t0}


def run_kmeans(df, X, exp, prep, k):
    times = []
    for _ in range(C.N_TIMING_REPEATS):  # 重複訓練取平均，避免單次計時雜訊
        t0 = time.perf_counter()
        km = KMeans(k, n_init=C.N_INIT, random_state=C.RANDOM_STATE).fit(X)
        times.append(time.perf_counter() - t0)
    fit_time = float(np.mean(times))
    raw = km.labels_
    t1 = time.perf_counter()
    sil = silhouette_score(X, raw)
    dbi = davies_bouldin_score(X, raw)
    chi = calinski_harabasz_score(X, raw)
    metric_time = time.perf_counter() - t1
    labels = relabel_by_pm25(raw, df["pm25"].to_numpy())
    sizes = np.bincount(labels)
    stab = stability(X, k, raw)
    test = pm25_test(df["pm25"].to_numpy(), labels)
    row = {"experiment": exp, "preprocess": prep, "k": k,
           "inertia": km.inertia_, "n_iter": km.n_iter_,
           "silhouette": sil, "davies_bouldin": dbi, "calinski_harabasz": chi,
           "min_cluster_share": sizes.min() / len(labels),
           "max_cluster_share": sizes.max() / len(labels),
           "cluster_sizes": "/".join(map(str, sizes)),
           "fit_time_s": fit_time, "fit_time_std_s": float(np.std(times)),
           "metric_time_s": metric_time, **stab,
           **{f"pm25_{a}": b for a, b in test.items()},
           "cramers_v_season": cramers_v(pd.Series(labels), df["season"]),
           "cramers_v_region": cramers_v(pd.Series(labels), df["geographic_region"])}
    return row, labels, km


def select_k(runs: pd.DataFrame) -> dict:
    """兩種選 k 規則（皆先排除最小群 < MIN_CLUSTER_SHARE 的 k）：
    rule1 = Silhouette 最高；
    rule2 = Silhouette 落在最佳值 − SIL_TOLERANCE 內的候選中，取 Davies–Bouldin 最低者。"""
    ok = runs[runs["min_cluster_share"] >= C.MIN_CLUSTER_SHARE]
    ok = ok if len(ok) else runs
    best = ok["silhouette"].max()
    r1 = int(ok.loc[ok["silhouette"].idxmax(), "k"])
    cand = ok[ok["silhouette"] >= best - C.SIL_TOLERANCE]
    r2 = int(cand.loc[cand["davies_bouldin"].idxmin(), "k"])
    return {"rule1_silhouette": r1, "rule2_sil_tol_min_db": r2}


# --------------------------------------------------------------------------- #
# DBSCAN
# --------------------------------------------------------------------------- #
def run_dbscan(df, X, exp):
    min_pts = 2 * X.shape[1]
    nn = NearestNeighbors(n_neighbors=min_pts).fit(X)
    kdist = np.sort(nn.kneighbors(X)[0][:, -1])
    rows, profs, best = [], [], None
    for q in C.DBSCAN_EPS_QUANTILES:
        eps = float(np.quantile(kdist, q))
        times = []
        for _ in range(C.N_TIMING_REPEATS):
            t0 = time.perf_counter()
            raw = DBSCAN(eps=eps, min_samples=min_pts).fit_predict(X)
            times.append(time.perf_counter() - t0)
        fit_time = float(np.mean(times))
        labels = relabel_by_pm25(raw, df["pm25"].to_numpy())
        core = labels != -1
        n_cl = len(set(labels[core]))
        r = {"experiment": exp, "min_samples": min_pts, "eps_quantile": q, "eps": eps,
             "n_clusters": n_cl, "noise_share": 1 - core.mean(),
             "cluster_sizes": "/".join(str((labels == u).sum()) for u in range(n_cl)),
             "fit_time_s": fit_time, "fit_time_std_s": float(np.std(times))}
        if n_cl >= 2:
            t1 = time.perf_counter()
            r["silhouette_no_noise"] = silhouette_score(X[core], labels[core])
            r["davies_bouldin_no_noise"] = davies_bouldin_score(X[core], labels[core])
            r["metric_time_s"] = time.perf_counter() - t1
            r["largest_cluster_share"] = max((labels == u).mean() for u in range(n_cl))
            t = pm25_test(df["pm25"].to_numpy()[core], labels[core])
            r["pm25_kw_eps2"] = t["kw_eps2"]
        noise_pm = df.loc[~core, "pm25"]
        r["noise_pm25_mean"] = noise_pm.mean() if len(noise_pm) else np.nan
        r["noise_rain_mean"] = df.loc[~core, "rainfall"].mean() if len(noise_pm) else np.nan
        rows.append(r)
        profs.append(profile(df, labels, {"experiment": exp, "eps_quantile": q}))
    return pd.DataFrame(rows), pd.concat(profs, ignore_index=True), kdist, min_pts


# --------------------------------------------------------------------------- #
# 圖
# --------------------------------------------------------------------------- #
def fig_metrics(runs: pd.DataFrame, exp: str, sel_k: int) -> None:
    fig, axes = plt.subplots(1, 4, figsize=(17, 3.8))
    specs = [("silhouette", "Silhouette（↑）"), ("davies_bouldin", "Davies–Bouldin（↓）"),
             ("inertia", "Inertia（手肘法）"), ("boot_ari_mean", "子樣本穩定性 ARI（↑）")]
    for ax, (col, title) in zip(axes, specs):
        for prep, style in [("log", "o-"), ("raw", "s--"), ("within_season", "^:")]:
            sub = runs[(runs["experiment"] == exp) & (runs["preprocess"] == prep)]
            if len(sub):
                ax.plot(sub["k"], sub[col], style, label=prep)
        ax.axvline(sel_k, color="gray", lw=0.8, ls=":")
        ax.set_title(title)
        ax.set_xlabel("k")
        ax.grid(alpha=0.3)
    axes[0].legend(title="前處理")
    fig.suptitle(f"實驗 {exp}：K-means k = 2–8 評估指標（虛線 = 規則二選定 k = {sel_k}）")
    fig.tight_layout()
    fig.savefig(C.FIG_DIR / f"fig1_metrics_exp{exp}.png", dpi=C.FIG_DPI)
    plt.close(fig)


def fig_profile_heatmap(X, labels, cols, name, title) -> None:
    k = labels.max() + 1
    z = np.array([X[labels == u].mean(axis=0) for u in range(k)])
    fig, ax = plt.subplots(figsize=(1.3 * len(cols) + 2, 0.6 * k + 1.5))
    im = ax.imshow(z, cmap="RdBu_r", vmin=-2, vmax=2, aspect="auto")
    ax.set_xticks(range(len(cols)), [C.VAR_ZH[c] for c in cols])
    sizes = np.bincount(labels)
    ax.set_yticks(range(k), [f"群 {u}（n={sizes[u]}）" for u in range(k)])
    for i in range(k):
        for j in range(len(cols)):
            ax.text(j, i, f"{z[i, j]:+.2f}", ha="center", va="center", fontsize=9)
    fig.colorbar(im, ax=ax, label="群中心（標準化 z 值）")
    ax.set_title(title)
    fig.tight_layout()
    fig.savefig(C.FIG_DIR / f"fig2_profile_{name}.png", dpi=C.FIG_DPI)
    plt.close(fig)


def fig_pm25_box(df, labels, name, title) -> None:
    k = labels.max() + 1
    fig, ax = plt.subplots(figsize=(1.2 * k + 3, 4))
    ax.boxplot([df["pm25"][labels == u] for u in range(k)], showfliers=False)
    ax.set_xticks(range(1, k + 1), [f"群 {u}" for u in range(k)])
    ax.set_ylabel("PM2.5（μg/m³）")
    ax.set_title(title)
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(C.FIG_DIR / f"fig3_pm25_box_{name}.png", dpi=C.FIG_DPI)
    plt.close(fig)


def fig_pca(X, labels, name, title) -> None:
    p = PCA(2, random_state=C.RANDOM_STATE).fit(X)
    Z = p.transform(X)
    fig, ax = plt.subplots(figsize=(6, 5))
    for u in range(labels.max() + 1):
        m = labels == u
        ax.scatter(Z[m, 0], Z[m, 1], s=4, alpha=0.5, label=f"群 {u}")
    ev = p.explained_variance_ratio_
    ax.set_xlabel(f"PC1（{ev[0]:.0%}）")
    ax.set_ylabel(f"PC2（{ev[1]:.0%}）")
    ax.legend(markerscale=3)
    ax.set_title(title)
    fig.tight_layout()
    fig.savefig(C.FIG_DIR / f"fig4_pca_{name}.png", dpi=C.FIG_DPI)
    plt.close(fig)


def fig_season_share(df, labels, name, title) -> None:
    ct = pd.crosstab(labels, df["season"], normalize="index")[C.SEASON_ORDER]
    fig, ax = plt.subplots(figsize=(7, 0.5 * len(ct) + 1.5))
    left = np.zeros(len(ct))
    colors = {"Spring": "#4daf4a", "Summer": "#e41a1c", "Autumn": "#ff7f00", "Winter": "#377eb8"}
    for s in C.SEASON_ORDER:
        ax.barh([f"群 {u}" for u in ct.index], ct[s], left=left, color=colors[s],
                label=C.SEASON_ZH[s])
        left += ct[s].to_numpy()
    ax.invert_yaxis()
    ax.set_xlabel("群內季節比例")
    ax.legend(ncol=4, loc="lower center", bbox_to_anchor=(0.5, 1.0), frameon=False)
    ax.set_title(title, pad=28)
    fig.tight_layout()
    fig.savefig(C.FIG_DIR / f"fig5_season_share_{name}.png", dpi=C.FIG_DPI)
    plt.close(fig)


def fig_kdist(kd: dict) -> None:
    fig, axes = plt.subplots(1, len(kd), figsize=(6 * len(kd), 3.8))
    for ax, (exp, (kdist, mp, eps_list)) in zip(np.atleast_1d(axes), kd.items()):
        ax.plot(kdist)
        for q, e in eps_list:
            ax.axhline(e, ls=":", lw=0.8, color="gray")
            ax.text(0, e, f"q={q}", fontsize=8, va="bottom")
        ax.set_title(f"實驗 {exp}：{mp}-距離排序圖（DBSCAN eps 候選）")
        ax.set_xlabel("樣本（依距離排序）")
        ax.set_ylabel(f"第 {mp} 近鄰距離")
        ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(C.FIG_DIR / "fig6_dbscan_kdist.png", dpi=C.FIG_DPI)
    plt.close(fig)


# --------------------------------------------------------------------------- #
# 主流程
# --------------------------------------------------------------------------- #
def main() -> None:
    C.FIG_DIR.mkdir(parents=True, exist_ok=True)
    C.TABLE_DIR.mkdir(parents=True, exist_ok=True)
    sys.stdout = Tee(C.OUT_DIR / "run_console.log")
    setup_font()
    t_all = time.perf_counter()
    df = load()
    # 暖機：第一次呼叫 KMeans 會初始化執行緒池，耗時不代表演算法本身
    KMeans(2, n_init=1, random_state=0).fit(np.random.default_rng(0).normal(size=(200, 4)))
    print(f"資料：{len(df)} 列，{df['aq_station_id'].nunique()} 站")

    configs = [("A", "log", False), ("A", "raw", False), ("B", "log", False),
               ("B", "raw", False), ("A", "within_season", True)]
    rows, profs, store = [], [], {}
    for exp, prep, ws in configs:
        cols = C.EXPERIMENTS[exp]
        X = build_X(df, cols, "log" if ws else prep, within_season=ws)
        for k in C.K_RANGE:
            row, labels, _ = run_kmeans(df, X, exp, prep, k)
            rows.append(row)
            profs.append(profile(df, labels, {"experiment": exp, "preprocess": prep, "k": k}))
            store[(exp, prep, k)] = (X, labels)
            print(f"[K-means] 實驗{exp} {prep:<13} k={k}  sil={row['silhouette']:.3f}  "
                  f"DB={row['davies_bouldin']:.3f}  minShare={row['min_cluster_share']:.3f}  "
                  f"bootARI={row['boot_ari_mean']:.3f}  PM2.5 ε²={row['pm25_kw_eps2']:.3f}  "
                  f"fit={row['fit_time_s']*1000:.0f} ms")
    runs = pd.DataFrame(rows)
    runs.to_csv(C.TABLE_DIR / "kmeans_all_runs.csv", index=False, encoding="utf-8-sig")
    pd.concat(profs, ignore_index=True).to_csv(C.TABLE_DIR / "kmeans_profiles_all.csv",
                                               index=False, encoding="utf-8-sig")

    # 選 k 與選定結果的細節
    selected, sel_rows = {}, []
    for exp, prep, _ in configs:
        sub = runs[(runs["experiment"] == exp) & (runs["preprocess"] == prep)]
        sk = select_k(sub)
        selected[(exp, prep)] = sk
        for rule, k in sk.items():
            sel_rows.append({"experiment": exp, "preprocess": prep, "rule": rule, "k": k})
    pd.DataFrame(sel_rows).to_csv(C.TABLE_DIR / "selected_k.csv", index=False,
                                  encoding="utf-8-sig")
    print("選定 k：", {f"{e}-{p}": v for (e, p), v in selected.items()})

    detail = sorted({(e, p, k) for (e, p), v in selected.items() for k in v.values()})
    lab_df = df[["date", "aq_station_id", "aq_station_name", "season", "geographic_region"]].copy()
    for exp, prep, k in detail:
        X, labels = store[(exp, prep, k)]
        tag = f"exp{exp}_{prep}_k{k}"
        cols = C.EXPERIMENTS[exp]
        lab_df[f"cluster_{exp}_{prep}_k{k}"] = labels
        pairwise_mwu(df["pm25"].to_numpy(), labels).to_csv(
            C.TABLE_DIR / f"pairwise_pm25_{tag}.csv", index=False, encoding="utf-8-sig")
        pd.crosstab(labels, df["season"])[C.SEASON_ORDER].to_csv(
            C.TABLE_DIR / f"crosstab_season_{tag}.csv", encoding="utf-8-sig")
        pd.crosstab(labels, df["geographic_region"])[C.REGION_ORDER].to_csv(
            C.TABLE_DIR / f"crosstab_region_{tag}.csv", encoding="utf-8-sig")
        if prep == "raw":
            continue
        nm = {"log": "", "within_season": "（季節內標準化）"}[prep]
        fig_profile_heatmap(X, labels, cols, tag, f"實驗 {exp}{nm} k={k}：群中心剖面")
        fig_pm25_box(df, labels, tag, f"實驗 {exp}{nm} k={k}：各群 PM2.5 分布")
        fig_pca(X, labels, tag, f"實驗 {exp}{nm} k={k}：PCA 投影")
        fig_season_share(df, labels, tag, f"實驗 {exp}{nm} k={k}：各群季節組成")
    lab_df.to_csv(C.TABLE_DIR / "cluster_labels_selected.csv", index=False, encoding="utf-8-sig")

    for exp in C.EXPERIMENTS:
        fig_metrics(runs, exp, selected[(exp, "log")]["rule2_sil_tol_min_db"])

    # DBSCAN 對照
    db_rows, db_profs, kd = [], [], {}
    for exp in C.EXPERIMENTS:
        X = build_X(df, C.EXPERIMENTS[exp], C.MAIN_PREPROCESS)
        r, p, kdist, mp = run_dbscan(df, X, exp)
        db_rows.append(r)
        db_profs.append(p)
        kd[exp] = (kdist, mp, list(zip(r["eps_quantile"], r["eps"])))
        for _, x in r.iterrows():
            print(f"[DBSCAN] 實驗{exp} eps={x['eps']:.3f}(q={x['eps_quantile']})  "
                  f"群數={x['n_clusters']}  噪音={x['noise_share']:.3f}  "
                  f"fit={x['fit_time_s']*1000:.0f} ms")
    pd.concat(db_rows).to_csv(C.TABLE_DIR / "dbscan_runs.csv", index=False, encoding="utf-8-sig")
    pd.concat(db_profs).to_csv(C.TABLE_DIR / "dbscan_profiles.csv", index=False,
                               encoding="utf-8-sig")
    fig_kdist(kd)

    total = time.perf_counter() - t_all
    log = {"python": platform.python_version(), "platform": platform.platform(),
           "processor": platform.processor(), "sklearn": sklearn.__version__,
           "pandas": pd.__version__, "numpy": np.__version__, "scipy": scipy.__version__,
           "n_rows": len(df), "random_state": C.RANDOM_STATE, "n_init": C.N_INIT,
           "n_kmeans_runs": len(runs), "n_dbscan_runs": int(sum(len(r) for r in db_rows)),
           "kmeans_fit_time_total_s": float(runs["fit_time_s"].sum()),
           "stability_time_total_s": float(runs["stability_time_s"].sum()),
           "selected_k": {f"{e}-{p}": v for (e, p), v in selected.items()},
           "total_runtime_s": total}
    (C.OUT_DIR / "run_log.json").write_text(json.dumps(log, ensure_ascii=False, indent=2),
                                            encoding="utf-8")
    print(f"完成，總執行時間 {total:.1f} 秒")


if __name__ == "__main__":
    main()
