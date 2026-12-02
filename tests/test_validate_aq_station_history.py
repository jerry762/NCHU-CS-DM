import contextlib
import csv
import io
import json
import sys
import tempfile
import unittest
from datetime import date,timedelta
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src/preprocessing'))
from validate_aq_station_history import run
from station_selection import (county_key, load_selection_policy, StationEvidence,
                               evaluate_station, validate_fixed_cohort)
from dataclasses import replace
from unittest.mock import patch


class HistoryTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        for p in ['config','data/raw/stations','data/raw/air_quality']:
            (self.root/p).mkdir(parents=True)
        self.cfg=dict(county_regions={'臺中市':'West'},start_date='2025-01-01',end_date='2025-12-31',aq_station_ids=['28'],aq_station_types=['一般站'],min_aq_completeness=.95,require_all_months=True)
        self.meta=[dict(siteid='28',sitename='豐原',siteengname='Fengyuan',county='臺中市',sitetype='一般站'),dict(siteid='88',sitename='臺灣大道',siteengname='Taiwan Avenue',county='臺中市',sitetype='交通站'),dict(siteid='1',sitename='基隆',siteengname='Keelung',county='基隆市',sitetype='一般站')]
        self.save('config/preprocessing.json',self.cfg);self.save('data/raw/stations/aq_stations.json',self.meta)
        months={}
        for i in range(365):
            d=(date(2025,1,1)+timedelta(days=i)).isoformat();rows=months.setdefault(d[:7],[])
            rows.extend([self.obs('28','豐原','臺中市',d),self.obs('28','Fengyuan','Taichung City',d,'10.0'),self.obs('1','基隆','基隆市',d)])
        for m,rows in months.items(): self.save('data/raw/air_quality/pm25_'+m+'.json',rows)

    def obs(self,sid,name,county,d,v='10'):
        return dict(siteid=sid,sitename=name,county=county,monitordate=d+' ',itemid='33',itemname='細懸浮微粒',itemengname='PM2.5',itemunit='μg/m3',concentration=v)

    def save(self,p,data): (self.root/p).write_text(json.dumps(data,ensure_ascii=False),encoding='utf-8')
    def edit(self,month,fn):
        p='data/raw/air_quality/pm25_'+month+'.json'; rows=json.loads((self.root/p).read_text(encoding='utf-8'));self.save(p,fn(rows))
    def audit(self):
        with contextlib.redirect_stdout(io.StringIO()): return run(self.root)
    def csv(self,name):
        with (self.root/'data/interim'/name).open(encoding='utf-8-sig',newline='') as f: return list(csv.DictReader(f))

    def test_full_year_bilingual_dedup_latest_only_and_repeatability(self):
        s=self.audit(); self.assertEqual(s['status'],'PASS');self.assertEqual(s['historical_target_ids'],['28']);self.assertEqual(s['latest_only_ids'],['88'])
        a,b=self.csv('aq_station_history_report.csv'); self.assertEqual((a['valid_days'],a['duplicate_rows'],a['first_observed_date'],a['last_observed_date']),('365','365','2025-01-01','2025-12-31'));self.assertEqual(b['observed_days'],'0');self.assertEqual(b['relocation_status'],'NOT_VERIFIED')
        self.assertEqual(len(self.csv('aq_station_monthly_coverage.csv')),24);self.assertEqual(s,self.audit())
    def test_unknown_historical_id_discovered_even_if_not_in_config_or_metadata(self):
        self.edit('2025-07',lambda r:r+[self.obs('99','舊站','Taichung City','2025-07-01')]);s=self.audit();self.assertEqual(s['status'],'REVIEW');self.assertEqual(s['historical_only_ids'],['99'])
    def test_known_traffic_station_discovered_but_excluded(self):
        self.edit('2025-07',lambda r:r+[self.obs('88','Taiwan Avenue','Taichung City','2025-07-01')]);s=self.audit();self.assertEqual(s['unexpected_historical_ids'],['88']);self.assertEqual(s['status'],'PASS');self.assertEqual(self.csv('aq_station_selection_report.csv')[1]['decision'],'EXCLUDE')
    def test_conflicting_duplicates_quarantined(self):
        self.edit('2025-01',lambda r:r+[self.obs('28','豐原','臺中市','2025-01-01','11')]);s=self.audit();self.assertEqual(s['status'],'REVIEW');a=self.csv('aq_station_history_report.csv')[0];self.assertEqual((a['valid_days'],a['conflict_days']),('364','1'))
    def test_missing_invalid_and_month_threshold(self):
        self.edit('2025-02',lambda r:[x for x in r if x['siteid']!='28']);self.edit('2025-01',lambda r:[dict(x,concentration='x') if x['siteid']=='28' and x['monitordate'].startswith('2025-01-01') else x for x in r]);s=self.audit();self.assertEqual(s['status'],'REVIEW');a=self.csv('aq_station_history_report.csv')[0];self.assertEqual((a['valid_days'],a['missing_days'],a['invalid_days'],a['valid_months']),('336','28','1','11'))
    def test_wrong_month_fails_without_publication(self):
        self.edit('2025-01',lambda r:r+[self.obs('28','豐原','臺中市','2025-02-01')]);self.assertRaisesRegex(ValueError,'wrong archive month',self.audit);self.assertFalse((self.root/'data/interim/aq_station_history_summary.json').exists())
    def test_missing_archive_fails(self):
        (self.root/'data/raw/air_quality/pm25_2025-01.json').unlink();self.assertRaises(FileNotFoundError,self.audit)
    def test_prefiltered_archive_review(self):
        self.edit('2025-01',lambda r:[x for x in r if x['siteid']=='28']);s=self.audit();self.assertIn('archive_scope_not_supported_by_nonlocal_records',s['review_reasons'])
    def test_county_change_review(self):
        self.edit('2025-01',lambda r:r+[self.obs('28','豐原','臺北市','2025-01-01')]);self.assertEqual(self.audit()['status'],'REVIEW')
    def test_reference_not_required_or_read(self):
        ref=self.root/'config/aq_station_reference_2025.json'
        self.assertFalse(ref.exists())
        first=self.audit()
        ref.write_text('not JSON',encoding='utf-8')
        self.assertEqual(first,self.audit())
        self.assertNotIn('official_roster_ids',first)
        self.assertNotIn('reference_sha256',first['inputs'])
    def test_discover_eligible_unconfigured_general_station(self):
        self.meta.append(dict(siteid='99',sitename='新站',siteengname='New',county='臺中市',sitetype='一般站'))
        self.save('data/raw/stations/aq_stations.json',self.meta)
        for m in range(1,13):
            self.edit(f'2025-{m:02}',lambda rows:rows+[dict(x,siteid='99',sitename='新站',county='臺中市') for x in rows if x['siteid']=='1'])
        s=self.audit(); self.assertEqual(s['status'],'REVIEW');self.assertEqual(s['eligible_ids'],['28','99']);self.assertEqual(s['configured_ids'],['28'])
    def test_policy_type_changes_selection(self):
        self.cfg['aq_station_types']=['交通站'];self.save('config/preprocessing.json',self.cfg)
        s=self.audit();self.assertEqual(s['status'],'REVIEW');self.assertEqual(s['eligible_ids'],[])
    def test_invalid_policy_rejected(self):
        self.cfg['min_aq_completeness']=1.1;self.save('config/preprocessing.json',self.cfg)
        self.assertRaisesRegex(ValueError,'Invalid completeness threshold',self.audit)
    def test_summary_hashes_match_outputs(self):
        import hashlib
        s=self.audit();self.assertEqual(s['configured_valid_days'],365)
        for name,value in s['report_sha256'].items():
            self.assertEqual(hashlib.sha256((self.root/'data/interim'/name).read_bytes()).hexdigest(),value)
    def test_coverage_threshold_and_month_requirement_independent(self):
        self.cfg.update(min_aq_completeness=.8,require_all_months=True);self.save('config/preprocessing.json',self.cfg)
        self.edit('2025-02',lambda rows:[x for x in rows if x['siteid']!='28'])
        self.assertEqual(self.audit()['status'],'REVIEW')
        self.cfg['require_all_months']=False;self.save('config/preprocessing.json',self.cfg)
        self.assertEqual(self.audit()['status'],'PASS')
    def test_configured_cohort_mismatch(self):
        self.cfg['aq_station_ids']=['28','88'];self.save('config/preprocessing.json',self.cfg);self.assertEqual(self.audit()['status'],'REVIEW')

    def test_blank_nonlocal_identity_is_audited_without_abort(self):
        self.edit('2025-12',lambda r:r+[self.obs('1','','','2025-12-04')])
        s=self.audit();self.assertEqual(s['status'],'PASS');self.assertEqual(s['identity_anomaly_rows'],1)
        a=self.csv('aq_station_identity_anomalies.csv')[0]
        self.assertEqual(a['resolution'],'HISTORICAL_NON_TARGET_COUNTY_EVIDENCE')
        self.assertEqual(s['historical_target_ids'],['28'])
    def test_blank_local_identity_preserves_observations(self):
        self.edit('2025-01',lambda r:[dict(x,county='',sitename='') if x['siteid']=='28' and x['monitordate'].startswith('2025-01-01') else x for x in r])
        s=self.audit();self.assertEqual(s['status'],'PASS');self.assertEqual(s['identity_anomaly_rows'],2)
        self.assertEqual(self.csv('aq_station_history_report.csv')[0]['valid_days'],'365')
    def test_unknown_blank_county_requires_review(self):
        self.edit('2025-12',lambda r:r+[self.obs('140','','','2025-12-04')])
        s=self.audit();self.assertEqual(s['status'],'REVIEW');self.assertEqual(s['unresolved_identity_ids'],['140'])
    def test_metadata_only_nonlocal_identity_not_proof(self):
        self.meta.append(dict(siteid='140',sitename='林森',siteengname='Linsen',county='臺南市',sitetype='交通站'))
        self.save('data/raw/stations/aq_stations.json',self.meta)
        self.edit('2025-12',lambda r:r+[self.obs('140','','','2025-12-04')])
        s=self.audit();self.assertEqual(s['status'],'REVIEW');self.assertEqual(s['unresolved_identity_ids'],['140'])
        self.assertEqual(self.csv('aq_station_identity_anomalies.csv')[0]['latest_metadata_county'],'臺南市')
    def test_blank_name_with_local_county_discovers_unknown_station(self):
        self.edit('2025-12',lambda r:r+[self.obs('99','','臺中市','2025-12-04')])
        s=self.audit();self.assertEqual(s['status'],'REVIEW');self.assertIn('99',s['historical_target_ids'])
    def test_blank_identity_does_not_hide_conflicting_values(self):
        self.edit('2025-12',lambda r:r+[self.obs('28','','','2025-12-04','999')])
        s=self.audit();self.assertEqual(s['status'],'REVIEW')
        self.assertEqual(self.csv('aq_station_history_report.csv')[0]['conflict_days'],'1')
    def test_missing_county_not_counted_as_nonlocal_scope(self):
        self.edit('2025-01',lambda r:[x for x in r if x['siteid']=='28']+[self.obs('99','','','2025-01-04')])
        s=self.audit();self.assertIn('archive_scope_not_supported_by_nonlocal_records',s['review_reasons'])
    def test_no_anomalies_still_writes_header(self):
        s=self.audit();self.assertEqual(s['identity_anomaly_rows'],0)
        self.assertEqual(self.csv('aq_station_identity_anomalies.csv'),[])

    def test_nonlocal_bilingual_county_with_missing_name(self):
        self.edit('2025-12', lambda r: r + [
            self.obs('140', '林森', '臺南市', '2025-12-04'),
            self.obs('140', '', 'Tainan City', '2025-12-04')])
        summary = self.audit()
        self.assertEqual(summary['status'], 'PASS')
        self.assertEqual(summary['unresolved_identity_ids'], [])
        self.assertEqual(self.csv('aq_station_identity_anomalies.csv')[0]['resolution'],
                         'HISTORICAL_NON_TARGET_COUNTY_EVIDENCE')

    def test_multicounty_discovery_and_county_mismatch(self):
        self.cfg.update(county_regions={'臺中市':'West','新北市':'North'}, aq_station_ids=['28','2'])
        self.save('config/preprocessing.json',self.cfg)
        self.meta.append(dict(siteid='2',sitename='汐止',siteengname='Xizhi',county='新北市',sitetype='一般站'))
        self.save('data/raw/stations/aq_stations.json',self.meta)
        for m in range(1,13):
            self.edit(f'2025-{m:02}',lambda rows:rows+[dict(x,siteid='2',sitename='汐止',county='新北市') for x in rows if x['siteid']=='1'])
        self.assertEqual(self.audit()['eligible_ids'],['2','28'])
        self.assertEqual(self.audit()['status'],'PASS')
        self.edit('2025-01',lambda rows:rows+[self.obs('2','汐止','臺中市','2025-01-01')])
        self.assertEqual(self.audit()['status'],'REVIEW')

    def test_evidence_bound_historical_exclusion(self):
        self.edit('2025-01',lambda rows:rows+[self.obs('99','舊站','臺中市','2025-01-01')])
        self.assertEqual(self.audit()['status'],'REVIEW')
        self.cfg['historical_exclusions']={'99':{'county':'臺中市','valid_days':1,'valid_months':1,'reason':'Insufficient annual observations'}}
        self.save('config/preprocessing.json',self.cfg)
        self.assertEqual(self.audit()['status'],'PASS')
        self.assertEqual(next(r['decision'] for r in self.csv('aq_station_selection_report.csv') if r['aq_station_id']=='99'),'EXCLUDE')
        self.edit('2025-01',lambda rows:rows+[self.obs('99','舊站','臺中市','2025-01-02')])
        self.assertEqual(self.audit()['status'],'REVIEW')
        self.assertIn('historical_exclusion_evidence_changed_or_missing',self.audit()['review_reasons'])

    def test_shared_policy_is_invoked(self):
        from station_selection import evaluate_cohort
        with patch('validate_aq_station_history.evaluate_cohort', wraps=evaluate_cohort) as spy:
            self.assertEqual(self.audit()['status'], 'PASS')
            spy.assert_called_once()
            evidence, policy = spy.call_args.args
            self.assertEqual({e.station_id for e in evidence}, {'28', '88'})
            self.assertEqual(policy.configured_ids, {'28'})


class SelectionPolicyTests(unittest.TestCase):
    def setUp(self):
        self.policy = load_selection_policy(dict(county_regions={'臺中市':'West'}, aq_station_ids=['28'],
            aq_station_types=['一般測站'], min_aq_completeness=.95, require_all_months=True))
        self.evidence = StationEvidence('28', True, True, True, '一般站', 365, True,
            (), True, 12, 12, 365, 365, 0, False)

    def test_completeness_boundary(self):
        for days, expected in [(365, True), (347, True), (346, False), (0, False)]:
            with self.subTest(days=days):
                result = evaluate_station(replace(self.evidence, valid_days=days), self.policy)
                self.assertEqual(result.eligible, expected)
                self.assertEqual(result.status, 'INCLUDE' if expected else 'REVIEW')

    def test_month_and_identity_checks(self):
        for change in [dict(valid_months=11), dict(conflict_days=1),
                       dict(unresolved_identity=True), dict(county_consistent=False),
                       dict(unexpected_names=('unknown',))]:
            with self.subTest(change=change):
                self.assertEqual(evaluate_station(replace(self.evidence, **change), self.policy).status, 'REVIEW')

    def test_traffic_station_and_unconfigured_general(self):
        other = replace(self.evidence, station_id='88')
        self.assertEqual(evaluate_station(replace(other, station_type='交通測站'), self.policy).status, 'EXCLUDE')
        self.assertEqual(evaluate_station(other, self.policy).status, 'REVIEW')
        decisions = [evaluate_station(e, self.policy) for e in [self.evidence, other]]
        eligible, reasons = validate_fixed_cohort(decisions, self.policy, {'28','88'}, {'28','88'}, True, set())
        self.assertEqual(eligible, {'28','88'})
        self.assertIn('configured_cohort_differs_from_eligible', reasons)

    def test_county_aliases_not_ambiguous(self):
        for a,b in [('Tainan City','臺南市'), ('Taoyuan County','桃園市'),
                    ('Taichung City','台中市'), ('Hsinchu County','新竹縣')]:
            self.assertEqual(county_key(a), county_key(b))
        self.assertNotEqual(county_key('Hsinchu County'), county_key('Hsinchu City'))
        self.assertEqual(county_key(''), '')


if __name__=='__main__': unittest.main()
