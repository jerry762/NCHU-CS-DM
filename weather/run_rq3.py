"""RQ3 一鍵執行入口。

在 repo 根目錄執行：
    python -m weather.run_rq3

依賴：pandas、numpy、scipy、matplotlib（不需要 statsmodels；FDR 為手寫 Benjamini–Hochberg，
見 stats_utils.bh_fdr）。scikit-posthocs 為選用：有安裝時事後檢定用 Dunn，否則用兩兩
Mann–Whitney，皆以 Bonferroni 校正。

資料注意事項：
- 期間 2025-01-01 ～ 2025-12-31；冬季 = 同一年的 1、2、12 月，不是跨年連續冬季。
- 微量雨（T）已記為 0.0 mm。
- 部分空品站共用同一個氣象站，同一天各站天氣也高度相似 → 資料列不是獨立樣本，
  p 值會偏小，解讀以相關係數大小與測站層級一致性為主。
- 花蓮（東區）只有 1 個測站，該區結果僅供參考。
"""
from __future__ import annotations

import time
from datetime import datetime

import numpy as np
import pandas as pd

from . import config as C
from . import (correlation, describe, group_compare, lag_effect, load_data, partial_corr, plots,
               plots_type, rain_humidity, weather_type)

_outputs: list[tuple[str, str]] = []


def _save_table(df: pd.DataFrame, name: str, step: str):
    path = C.TABLE_DIR / name
    df.to_csv(path, index=False, encoding="utf-8-sig", float_format="%.6g")
    _outputs.append((step, f"outputs/tables/{name}"))
    print(f"  [表] {path.relative_to(C.REPO_ROOT)}")


def _save_fig(func, name: str, step: str, *args):
    path = C.FIG_DIR / name
    func(*args, path)
    _outputs.append((step, f"outputs/figures/{name}"))
    print(f"  [圖] {path.relative_to(C.REPO_ROOT)}")


def run_type_and_partial(df: pd.DataFrame):
    """步驟 7：偏相關；步驟 8：天氣型態（靜風／有風 × 無雨／有雨）；步驟 9：雨量 vs 相對濕度。"""
    n = len(df)
    print(f"步驟 7：偏相關（block bootstrap {C.N_BOOTSTRAP} 次）")
    partial = partial_corr.partial_correlation_table(df)
    _save_table(partial, "table_7_partial_correlation.csv", "步驟 7")
    _save_fig(plots_type.plot_partial_corr, "fig_7_partial_corr.png", "步驟 7", partial, n)

    print("步驟 8：天氣型態")
    threshold = weather_type.calm_threshold(df)
    df_t = weather_type.classify(df, threshold)
    summary = weather_type.type_summary(df_t)
    by_season = weather_type.type_by_season(df_t)
    by_station = weather_type.type_by_station(df_t)
    _save_table(summary, "table_8a_type_summary.csv", "步驟 8")
    _save_table(by_season, "table_8b_type_by_season.csv", "步驟 8")
    _save_table(by_station, "table_8c_type_by_station.csv", "步驟 8")
    _save_table(weather_type.type_tests(df_t), "table_8d_type_tests.csv", "步驟 8")
    _save_table(weather_type.thresholds_table(threshold), "table_8e_thresholds.csv", "步驟 8")
    _save_table(weather_type.high_pollution_dates(df_t), "table_8f_high_pollution_dates.csv", "步驟 8")
    _save_fig(plots_type.plot_type_boxplot, "fig_6a_type_boxplot.png", "步驟 8", df_t, summary)
    _save_fig(plots_type.plot_high_pollution_share, "fig_6b_high_pollution_share.png", "步驟 8", summary)
    _save_fig(plots_type.plot_type_by_season, "fig_6c_type_by_season.png", "步驟 8", df_t, by_season)
    _save_fig(plots_type.plot_station_dumbbell, "fig_6d_station_dumbbell.png", "步驟 8", by_station, n)

    print("步驟 9：雨量 vs 相對濕度")
    _save_table(rain_humidity.humidity_by_rain(df), "table_9a_humidity_by_rain.csv", "步驟 9")
    _save_table(rain_humidity.scheme_comparison(df_t), "table_9b_scheme_comparison.csv", "步驟 9")
    _save_table(rain_humidity.partial_by_season(df), "table_9c_partial_by_season.csv", "步驟 9")


def main():
    t0 = time.time()
    started = datetime.now()
    _outputs.clear()
    C.FIG_DIR.mkdir(parents=True, exist_ok=True)
    C.TABLE_DIR.mkdir(parents=True, exist_ok=True)
    use_zh = plots.setup_font()
    print(f"中文字型：{'可用' if use_zh else '找不到，圖表改用英文標籤'}")

    print("讀檔與檢查 …")
    df = load_data.load_complete()
    full = load_data.load_full()
    print(f"  完整資料 {len(df):,} 列、完整版（含缺值）{len(full):,} 列，(aq_station_id, date) 無重複")

    print("步驟 1：描述統計")
    desc = describe.descriptive_table(df)
    zero_rain = describe.zero_rain_table(df)
    missing = describe.missing_table(full)
    _save_table(desc, "table_1_descriptive.csv", "步驟 1")
    _save_table(zero_rain, "table_1c_zero_rain.csv", "步驟 1")
    _save_table(missing, "table_1b_missing.csv", "步驟 1")
    _save_fig(plots.plot_distributions, "fig_1_distributions.png", "步驟 1", df)

    print(f"步驟 2：三層相關分析（block bootstrap {C.N_BOOTSTRAP} 次）")
    corr_tbl = correlation.correlation_table(df)
    _save_table(corr_tbl, "table_2_correlation.csv", "步驟 2")
    _save_fig(lambda p: plots.plot_corr_by_group(corr_tbl, "季節", p), "fig_2b_corr_by_season.png", "步驟 2")
    _save_fig(lambda p: plots.plot_corr_by_group(corr_tbl, "地區", p), "fig_2c_corr_by_region.png", "步驟 2")

    print("步驟 3：測站層級一致性")
    station_tbl = correlation.station_correlation_table(df)
    station_sum = correlation.station_consistency_summary(station_tbl)
    _save_table(station_tbl, "table_3_station_correlation.csv", "步驟 3")
    _save_table(station_sum, "table_3b_station_consistency.csv", "步驟 3")
    _save_fig(plots.plot_station_correlation, "fig_3_station_correlation.png", "步驟 3", station_tbl)

    print("步驟 4：依天氣條件分組比較")
    thresholds = group_compare.compute_thresholds(df)
    df_g = group_compare.assign_groups(df, thresholds)
    summ = group_compare.group_summary(df_g)
    tests_tbl, posthoc_tbl = group_compare.group_tests(df_g)
    _save_table(thresholds, "table_4a_thresholds.csv", "步驟 4")
    _save_table(summ, "table_4b_group_summary.csv", "步驟 4")
    _save_table(tests_tbl, "table_4c_group_tests.csv", "步驟 4")
    if len(posthoc_tbl):
        _save_table(posthoc_tbl, "table_4d_posthoc.csv", "步驟 4")
    _save_fig(plots.plot_group_boxplots, "fig_4_boxplots.png", "步驟 4", df_g, thresholds)

    print("步驟 5：雨量散佈圖")
    overall = corr_tbl[corr_tbl["layer"] == "全體"].set_index("variable")
    _save_fig(plots.plot_scatter, "fig_5_scatter_rainfall.png", "步驟 5",
              df, "rainfall", overall.loc["rainfall", "spearman_rho"])

    if C.RUN_LAG:
        print("步驟 6：落後效應")
        lag_df = lag_effect.build_lag_dataset(full)
        if len(lag_df) != len(df):
            raise load_data.DataValidationError(
                f"落後資料篩選後 {len(lag_df)} 列 ≠ 完整資料 {len(df)} 列")
        lag_tbl = lag_effect.lag_correlation_table(lag_df)
        _save_table(lag_tbl, "table_6_lag_correlation.csv", "步驟 6")
    else:
        print("步驟 6：RUN_LAG = False，略過")

    run_type_and_partial(df)

    log = [
        "RQ3 執行紀錄",
        f"開始時間：{started:%Y-%m-%d %H:%M:%S}",
        f"結束時間：{datetime.now():%Y-%m-%d %H:%M:%S}",
        f"耗時：{time.time() - t0:.1f} 秒",
        f"主要分析資料：{C.DATA_COMPLETE.relative_to(C.REPO_ROOT).as_posix()}（{len(df):,} 列）",
        f"缺值摘要資料：{C.DATA_FULL.relative_to(C.REPO_ROOT).as_posix()}（{len(full):,} 列）",
        f"空品站數：{df['aq_station_id'].nunique()}；氣象站數：{df['weather_station_id'].nunique()}",
        f"(aq_station_id, date) 重複數：{int(df.duplicated(C.KEY_COLS).sum())}",
        f"bootstrap 次數：{C.N_BOOTSTRAP}；random_state：{C.RANDOM_STATE}",
        f"RUN_LAG：{C.RUN_LAG}",
        f"中文字型：{'可用' if use_zh else '不可用（英文標籤）'}",
        f"套件版本：pandas {pd.__version__}、numpy {np.__version__}、"
        f"scipy {__import__('scipy').__version__}、matplotlib {__import__('matplotlib').__version__}",
        "",
        "輸出檔案（相對於 weather/）：",
        *[f"  [{step}] {name}" for step, name in _outputs],
        "  [紀錄] outputs/tables/rq3_run_log.txt",
    ]
    (C.TABLE_DIR / "rq3_run_log.txt").write_text("\n".join(log) + "\n", encoding="utf-8")
    print(f"完成，耗時 {time.time() - t0:.1f} 秒")


if __name__ == "__main__":
    main()
