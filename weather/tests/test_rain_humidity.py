"""雨量 vs 相對濕度（步驟 9）與高污染日彙總（table_8f）測試，使用正式資料。

執行：在 repo 根目錄：python -m unittest discover -s weather/tests
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from weather import config as C  # noqa: E402
from weather import load_data, rain_humidity, weather_type  # noqa: E402


class TestRainHumidity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.df = load_data.load_complete()
        cls.df_t = weather_type.classify(cls.df)

    def test_humidity_by_rain(self):
        tbl = rain_humidity.humidity_by_rain(self.df, n_boot=50)
        self.assertEqual(len(tbl), 4)
        total, dry, rain = tbl["n"].iloc[:3]
        self.assertEqual(total, C.EXPECTED_ROWS_COMPLETE)
        self.assertEqual(dry + rain, total)
        self.assertEqual(tbl["spearman_rho"].round(3).tolist(), [-0.170, 0.027, -0.182, 0.588])

    def test_scheme_comparison(self):
        tbl = rain_humidity.scheme_comparison(self.df_t)
        self.assertEqual(tbl["scheme"].nunique(), 2)
        for _, g in tbl.groupby("scheme"):
            self.assertEqual(len(g), 4)
            self.assertEqual(g["n"].sum(), C.EXPECTED_ROWS_COMPLETE)
            self.assertAlmostEqual(g["pct_of_all_high"].sum(), 100)
        self.assertEqual(tbl.set_index("weather_type").loc["靜風無雨", "n_high"], 79)

    def test_high_pollution_dates(self):
        tbl = weather_type.high_pollution_dates(self.df_t)
        self.assertEqual(len(tbl), 54)
        self.assertTrue(tbl["date"].is_unique)
        self.assertEqual(tbl["n_stations"].sum(), 111)
        self.assertTrue((tbl[C.TYPE_ORDER].sum(axis=1) == tbl["n_stations"]).all())

    def test_partial_by_season(self):
        tbl = rain_humidity.partial_by_season(self.df, n_boot=50)
        self.assertEqual(len(tbl), 32)
        self.assertTrue((tbl["ci_low"] <= tbl["ci_high"]).all())


if __name__ == "__main__":
    unittest.main()
