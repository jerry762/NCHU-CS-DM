import sys
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src/preprocessing'))
import collect_air_quality as aq


def record(value='12.5', day='2026-10-01 ', name='豐原'):
    return dict(siteid='28', sitename=name, county='臺中市', itemid='33',
                itemname='細懸浮微粒', itemengname='PM2.5', itemunit='μg/m3',
                monitordate=day, concentration=value)


class CollectionTests(unittest.TestCase):
    def audit(self, rows):
        return aq.audit(rows, '2026-10', date(2026,10,1), date(2026,10,31), {'28':'豐原'})[0]

    def test_duplicate_missing_invalid(self):
        r = self.audit([record(), record('12.50', name='Fengyuan'), record('x','2026-10-02')])
        self.assertEqual((r['valid_days'], r['duplicate_rows'], r['invalid_days'], r['missing_days']), (1,1,1,29))

    def test_conflicting_duplicates(self):
        with self.assertRaises(ValueError):
            self.audit([record(), record('15')])

    def test_wrong_month(self):
        with self.assertRaises(ValueError):
            self.audit([record(day='2026-09-01')])

    def test_envelope(self):
        self.assertEqual(aq.unpack_page({'result': {'records':[record()], 'total':'1'}}), ([record()],1))

    @patch.object(aq,'fetch_page')
    def test_pagination(self, fetch):
        fetch.side_effect = [([record()],2),([record(day='2026-10-02')],2)]
        self.assertEqual(len(aq.download_month(None,'2026-10','test',1,0)),2)
        self.assertEqual(fetch.call_args_list[1].args[1]['offset'],1)
        self.assertEqual(fetch.call_args_list[0].args[1]['year_month'],'2026_10')

    @patch.object(aq,'fetch_page')
    def test_repeat_page(self, fetch):
        fetch.return_value = ([record()],None)
        with self.assertRaises(ValueError):
            aq.download_month(None,'2026-10','test',1,0)

    @patch.object(aq,'fetch_page')
    def test_truncated_total(self, fetch):
        fetch.side_effect = [([record()],2),([],2)]
        with self.assertRaises(ValueError):
            aq.download_month(None,'2026-10','test',1,0)

    def test_dates(self):
        self.assertEqual(len(list(aq.months_between(date(2025,11,1),date(2026,10,31)))),12)
        self.assertEqual(len(aq.expected_dates('2026-02',date(2025,11,1),date(2026,10,31))),28)

if __name__ == '__main__':
    unittest.main()
