import sys
import tempfile
import unittest
from pathlib import Path
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src/preprocessing'))
import collect_weather as c
import validate_weather as qc
from clean_weather import parse_month


class CollectionTests(unittest.TestCase):
    def test_payload_and_parser(self):
        month = pd.Period('2026-02', freq='M')
        self.assertEqual(c.payload('C0F9M0', '自動氣象站', month)['end'], '2026-02-28T00:00:00')
        self.assertEqual(c.payload('C2F000', '農業站', month)['stn_type'], 'agr')
        report = {'code': 200, 'data': [{'dts': [{'DataDate': '2026-02-01T00:00:00', 'AirTemperature': {'Mean': 21}, 'RelativeHumidity': {'Mean': 75}, 'WindSpeed': {'Mean': 2}, 'Precipitation': {'Accumulation': 'T'}}, {'DataDate': '2026-02-02', 'AirTemperature': {'Mean': -9999}}]}]}
        rows = c.parse_report(report, month)
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'test.csv'
            c.write_report(path, rows)
            result = qc.read_month(path, month, list(c.FIELDS))
            self.assertEqual(result.notna().all(axis=1).sum(), 1)
            self.assertEqual(result.iloc[0]['Precp'], 0)
            c.write_report(path, c.parse_report({'code': 200, 'data': []}, month))
            self.assertTrue(qc.read_month(path, month, list(c.FIELDS)).empty)
        with self.assertRaises(ValueError):
            c.parse_report({'code': 500, 'data': []}, month)

    def test_rainfall_numeric_trace_consistency(self):
        month = pd.Period('2025-01', freq='M')
        values = ['T', 't', -9.8, '-9.80', 0, 1.5, -9.6, 'x', None]
        report = {'code': 200, 'data': [{'dts': [
            {'DataDate': f'2025-01-{i:02d}', 'AirTemperature': {'Mean': 21},
             'RelativeHumidity': {'Mean': 75}, 'WindSpeed': {'Mean': 2},
             'Precipitation': {'Accumulation': value}}
            for i, value in enumerate(values, 1)]}]}
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'test.csv'
            c.write_report(path, c.parse_report(report, month))
            quality = qc.read_month(path, month, list(c.FIELDS))
            cleaned = parse_month(path, str(month))
            self.assertEqual(quality.Precp.notna().sum(), 6)
            self.assertEqual(cleaned.rainfall.notna().sum(), 6)
            pd.testing.assert_series_equal(quality.Precp.reset_index(drop=True), cleaned.rainfall,
                                           check_names=False)
            self.assertEqual(cleaned.rainfall_trace.iloc[:6].tolist(),
                             [True, True, True, True, False, False])
            self.assertTrue(cleaned.rainfall_trace.iloc[6:].isna().all())

    def test_fallback(self):
        df = pd.DataFrame([
            ['28',1,'A','auto','fail'], ['28',2,'B','auto','pending'], ['28',3,'C','auto','pending'],
            ['29',1,'D','auto','pass'], ['29',2,'E','auto','pending'],
            ['30',1,'B','auto','pending'], ['30',2,'F','auto','pass'],
        ], columns=['aq_station_id','rank','weather_station_id','weather_station_type','quality_status'])
        self.assertEqual(c.next_candidates(df), [('B','auto')])

if __name__ == '__main__':
    unittest.main()
