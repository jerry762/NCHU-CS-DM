import unittest

import pandas as pd

from TimeAndSpaceAnalysis.eda_analysis import (
    calculate_spearman,
    summarize_daily_groups,
    summarize_station_means,
    validate_dataset,
)


def sample_data():
    return pd.DataFrame([
        {
            "date": "2025-01-01",
            "season": "Winter",
            "aq_station_id": station_id,
            "aq_station_name": station_name,
            "geographic_region": region,
            "pm25": pm25,
            "temperature": temperature,
            "humidity": 70.0,
            "rainfall": 0.0,
            "wind_speed": 1.0,
        }
        for station_id, station_name, region, pm25, temperature in (
            ("1", "甲站", "North", 10.0, 20.0),
            ("2", "乙站", "North", 30.0, 25.0),
            ("3", "丙站", "South", 20.0, 22.0),
        )
    ])


class EdaAnalysisTests(unittest.TestCase):
    def test_station_means_preserve_station_level_comparison(self):
        seasonal, annual = summarize_station_means(sample_data())
        self.assertEqual(len(seasonal), 3)
        self.assertEqual(len(annual), 3)
        self.assertEqual(seasonal["pm25"].tolist(), [10.0, 30.0, 20.0])

    def test_daily_summary_reports_valid_values_and_station_counts(self):
        summary = summarize_daily_groups(sample_data())
        pm25 = summary.loc[
            summary["group_type"].eq("season") & summary["feature"].eq("pm25")
        ].iloc[0]
        self.assertEqual(pm25["valid_station_days"], 3)
        self.assertEqual(pm25["station_count"], 3)
        self.assertEqual(pm25["daily_mean"], 20.0)

    def test_spearman_uses_same_complete_cases_for_all_features(self):
        df = sample_data()
        df.loc[2, "rainfall"] = None
        correlation, complete_count = calculate_spearman(df)
        self.assertEqual(complete_count, 2)
        self.assertEqual(correlation.shape, (5, 5))

    def test_validation_reports_missing_schema(self):
        with self.assertRaisesRegex(ValueError, "missing required columns"):
            validate_dataset(pd.DataFrame({"date": ["2025-01-01"]}))


if __name__ == "__main__":
    unittest.main()
