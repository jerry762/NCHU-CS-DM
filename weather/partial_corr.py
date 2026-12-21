"""偏相關（partial Spearman）：控制月份、測站與其他氣象變數後，各氣象變數與 PM2.5 的關聯。

作法：四項氣象與 PM2.5 先轉成秩，對控制變數做線性迴歸，取殘差的 Pearson 相關。
- 控制 A：月份 dummy + 測站 dummy
- 控制 B：A + 其他三項氣象的秩

計算時先把 5 個秩變數對 dummy 取殘差 R。A 即 R 的相關係數；B 由 R 的相關矩陣之反矩陣求得，
依 Frisch–Waugh–Lovell 定理，與「一次放入所有控制變數再取殘差」的結果完全相同。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

from . import config as C
from .correlation import block_bootstrap_spearman_ci

CONTROL_A = "A：月份＋測站"
CONTROL_B = "B：月份＋測站＋其他三項氣象"
CONTROLS = [CONTROL_A, CONTROL_B]


def _dummies(df: pd.DataFrame) -> np.ndarray:
    """截距 + 月份 dummy + 測站 dummy（各去掉一類）。"""
    d = pd.get_dummies(df[["month", "aq_station_id"]].astype(str), drop_first=True, dtype=float)
    return np.column_stack([np.ones(len(df)), d.to_numpy()])


def _partial_rhos(values: np.ndarray, dummies: np.ndarray) -> np.ndarray:
    """values：最後一欄為 PM2.5。回傳 2 × k（A、B 兩種控制 × k 個氣象變數）。"""
    ranks = np.apply_along_axis(stats.rankdata, 0, values)
    ranks -= ranks.mean(axis=0)
    # 用 pinv：重抽樣若剛好缺某個月份，dummy 會共線
    beta = np.linalg.pinv(dummies.T @ dummies, hermitian=True) @ (dummies.T @ ranks)
    corr = np.corrcoef(ranks - dummies @ beta, rowvar=False)
    prec = np.linalg.inv(corr)
    diag = np.diag(prec)
    return np.vstack([corr[:-1, -1], -prec[:-1, -1] / np.sqrt(diag[:-1] * diag[-1])])


def partial_correlation_table(df: pd.DataFrame, n_boot=C.N_BOOTSTRAP, ci=C.CI_LEVEL,
                              random_state=C.RANDOM_STATE) -> pd.DataFrame:
    """table_7：2 種控制 × 4 變數。CI 為以日期為單位的 block bootstrap 百分位數區間。

    spearman_* 為「單獨看」（不控制）的 ρ 與 CI，兩種控制的列相同，方便對照。
    """
    values = df[C.WEATHER_VARS + [C.TARGET]].to_numpy(dtype=float)
    dummies = _dummies(df)
    point = _partial_rhos(values, dummies)

    codes, _ = pd.factorize(df["date"])
    blocks = [np.flatnonzero(codes == k) for k in range(codes.max() + 1)]
    rng = np.random.default_rng(random_state)
    boot = np.empty((n_boot, *point.shape))
    for b in range(n_boot):
        idx = np.concatenate([blocks[i] for i in rng.integers(0, len(blocks), len(blocks))])
        boot[b] = _partial_rhos(values[idx], dummies[idx])
    low, high = np.percentile(boot, [(1 - ci) / 2 * 100, (1 + ci) / 2 * 100], axis=0)

    raw = df[C.WEATHER_VARS].corrwith(df[C.TARGET], method="spearman")
    raw_ci = block_bootstrap_spearman_ci(df, C.WEATHER_VARS, n_boot=n_boot, ci=ci,
                                         random_state=random_state)
    return pd.DataFrame([
        dict(control=control, variable=v, partial_rho=point[i, j],
             ci_low=low[i, j], ci_high=high[i, j], spearman_rho=raw[v],
             spearman_ci_low=raw_ci[v][0], spearman_ci_high=raw_ci[v][1])
        for i, control in enumerate(CONTROLS) for j, v in enumerate(C.WEATHER_VARS)])
