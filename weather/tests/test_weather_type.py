"""天氣型態與偏相關測試。使用正式資料（data/processed/），偏相關減少 bootstrap 次數以縮短時間。

執行：在 repo 根目錄：python -m unittest discover -s weather/tests
"""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from weather import config as C  # noqa: E402
from weather import load_data, partial_corr, plots, plots_type, weather_type  # noqa: E402


class RealDataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.df = load_data.load_complete()
        cls.df_t = weather_type.classify(cls.df)


class TestWeatherType(RealDataTest):
    def test_boundaries(self):
        df = pd.DataFrame({"wind_speed": [1.5, 1.6, 1.5, 1.6], "rainfall": [0.0, 0.0, 0.1, 0.1]})
        out = weather_type.classify(df, threshold=1.5)
        self.assertEqual(out["weather_type"].tolist(), ["靜風無雨", "有風無雨", "靜風有雨", "有風有雨"])

    def test_missing_weather_is_rejected(self):
        with self.assertRaises(ValueError):
            weather_type.classify(pd.DataFrame({"wind_speed": [np.nan], "rainfall": [0.0]}), 1.5)

    def test_summary_matches_expected(self):
        s = weather_type.type_summary(self.df_t).set_index("weather_type")
        types = s.loc[C.TYPE_ORDER]
        self.assertEqual(types["n"].sum(), C.EXPECTED_ROWS_COMPLETE)
        self.assertEqual(types["n"].tolist(), [2079, 1038, 1998, 975])
        self.assertEqual(types["median"].round(1).tolist(), [14.7, 9.9, 9.3, 6.4])
        self.assertEqual(types["n_high"].tolist(), [79, 14, 17, 1])
        self.assertAlmostEqual(types["pct_of_all_high"].sum(), 100)
        self.assertEqual(s.loc["全體", "n_high"], 111)

    def test_season_shares(self):
        tbl = weather_type.type_by_season(self.df_t)
        self.assertEqual(tbl.groupby("season")["n_high"].sum().to_dict(), {"春": 20, "夏": 0, "秋": 10, "冬": 81})
        for season, g in tbl.groupby("season"):
            self.assertAlmostEqual(g["pct_of_season_days"].sum(), 100, delta=0.01)
            if g["n_high"].sum():
                self.assertAlmostEqual(g["pct_of_season_high"].sum(), 100, delta=0.01)
            else:
                self.assertEqual(season, "夏")
                self.assertTrue(g["pct_of_season_high"].isna().all())

    def test_station_small_cells_are_nan(self):
        tbl = weather_type.type_by_station(self.df_t)
        self.assertEqual(len(tbl), C.EXPECTED_N_STATIONS)
        n_small = 0
        for tp in C.TYPE_ORDER:
            small = tbl[f"n_{tp}"] < C.MIN_CELL_N
            n_small += small.sum()
            self.assertTrue((tbl[f"median_{tp}"].isna() == small).all())
        self.assertGreater(n_small, 0)
        # 不套用樣本數下限：16/16；套用後只剩 14 站可比較：14/14
        self.assertEqual(tbl["calm_dry_gt_windy_rain_all_n"].value_counts().to_dict(),
                         {"是": 16, "無資料": 1})
        self.assertEqual(tbl["calm_dry_gt_windy_rain"].value_counts().to_dict(),
                         {"是": 14, "無資料": 3})


class TestPartialCorrelation(RealDataTest):
    def test_table_shape_and_ci(self):
        tbl = partial_corr.partial_correlation_table(self.df, n_boot=100)
        self.assertEqual(len(tbl), 8)
        self.assertTrue((tbl["ci_low"] <= tbl["partial_rho"]).all())
        self.assertTrue((tbl["partial_rho"] <= tbl["ci_high"]).all())

    def test_matches_direct_residual_regression(self):
        """與「秩 → 一次放入所有控制變數 → 殘差相關」的直接作法一致。"""
        cols = C.WEATHER_VARS + [C.TARGET]
        dummies = partial_corr._dummies(self.df)
        got = partial_corr._partial_rhos(self.df[cols].to_numpy(float), dummies)
        ranks = self.df[cols].rank().to_numpy()
        for j in range(len(C.WEATHER_VARS)):
            others = [k for k in range(len(C.WEATHER_VARS)) if k != j]
            for i, x in enumerate([dummies, np.column_stack([dummies, ranks[:, others]])]):
                target = ranks[:, [j, -1]]
                resid = target - x @ np.linalg.lstsq(x, target, rcond=None)[0]
                self.assertAlmostEqual(got[i, j], stats.pearsonr(resid[:, 0], resid[:, 1])[0], places=8)


class TestPlotsFallback(RealDataTest):
    def test_plots_work_without_cjk_font(self):
        """找不到中文字型時，5 張圖都改用英文標籤，不含中文字。"""
        summary = weather_type.type_summary(self.df_t)
        partial = partial_corr.partial_correlation_table(self.df, n_boot=100)
        n = len(self.df)
        jobs = [(plots_type.plot_type_boxplot, (self.df_t, summary)),
                (plots_type.plot_high_pollution_share, (summary,)),
                (plots_type.plot_type_by_season, (self.df_t, weather_type.type_by_season(self.df_t))),
                (plots_type.plot_station_dumbbell, (weather_type.type_by_station(self.df_t), n)),
                (plots_type.plot_partial_corr, (partial, n))]
        texts = []
        real_close = plots.plt.close

        def close(fig):
            texts.extend(x.get_text() for x in fig.findobj(plots.plt.Text))
            real_close(fig)

        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(plots, "USE_ZH", False), \
                mock.patch.object(plots.plt, "close", close):
            for k, (func, args) in enumerate(jobs):
                path = Path(tmp) / f"{k}.png"
                func(*args, path)
                self.assertGreater(path.stat().st_size, 0)
        self.assertGreater(len(texts), 0)
        self.assertEqual([x for x in texts if any("\u3000" <= c <= "\u9fff" or c > "\uff00" for c in x)], [])


if __name__ == "__main__":
    unittest.main()
