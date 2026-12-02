"""Offline tests. All fixtures are synthetic; no production data are required."""
import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src/preprocessing'))
from preprocessing_common import Context, read_csv
from station_selection import selected_ids
from clean_weather import parse_month
import pipeline
import validate_dataset

IDS = ['28','29','30','31','32','88']
WIDS = ['C0F9M0','C0FA30','C0F9N0','C0F9U0','C0F9T0','C0F9T0']
NAMES = ['豐原','沙鹿','大里','忠明','西屯','臺灣大道']
MONTHS = ['2025-11','2025-12',*[f'2026-{i:02}' for i in range(1,11)]]
# Counts from a synthetic test scenario patterned on the project's audit;
# generated concentrations/weather values are invented and never published.
MISSING = {'88':{'2025-11':30,'2025-12':31,'2026-01':1,'2026-04':1,'2026-06':1,'2026-08':1}}
INVALID = {'28':{'2026-08':1},'29':{'2026-07':4},'30':{'2025-12':2,'2026-07':1,'2026-08':5},
           '32':{'2026-07':1,'2026-08':4},'88':{'2026-03':1,'2026-08':5,'2026-10':1}}


def obs(sid, day, concentration):
    return {'siteid':sid,'sitename':NAMES[IDS.index(sid)],'county':'臺中市','itemid':'33',
            'itemname':'細懸浮微粒','itemengname':'PM2.5','itemunit':'μg/m3',
            'monitordate':day+' ','concentration':concentration}


def fixture(root):
    for p in ['config','data/raw/weather','data/raw/air_quality','data/interim']:
        (root/p).mkdir(parents=True,exist_ok=True)
    cfg = {'county_regions':{'臺中市':'West'},'region_mapping_confirmed':True,'start_date':'2025-11-01','end_date':'2026-10-31',
           'max_distance_km':10,'min_weather_completeness':.95,
           'weather_features':['Temperature','RH','Precp','WS'],
           'season_mapping':{str(i):('Winter' if i in (12,1,2) else 'Spring' if i in (3,4,5) else 'Summer' if i in (6,7,8) else 'Autumn') for i in range(1,13)}}
    (root/'config/preprocessing.json').write_text(json.dumps(cfg,ensure_ascii=False),encoding='utf-8')
    pd.DataFrame({'aq_station_id':IDS,'aq_station_name':NAMES,'county':['臺中市']*6,'region':['Suburban']*3+['Urban']*3}).to_csv(root/'config/region_mapping.csv',index=False,encoding='utf-8-sig')
    pd.DataFrame({'aq_station_id':IDS,'aq_station_name':NAMES,'aq_station_type':['一般站']*5+['交通站'],
                  'weather_station_id':WIDS,'aq_latitude':[24.1]*6,'aq_longitude':[120.6]*6,'distance_km':[2.0]*6,'quality_status':['pass']*6}).to_csv(root/'data/interim/station_mapping.csv',index=False,encoding='utf-8-sig')
    for month in MONTHS:
        dates = pd.date_range(month+'-01',periods=pd.Period(month).days_in_month).strftime('%Y-%m-%d').tolist()
        for sid in sorted(set(WIDS)):
            with (root/'data/raw/weather'/f'{sid}-{month}.csv').open('w',encoding='utf-8-sig',newline='') as f:
                writer=csv.writer(f); writer.writerow(['觀測時間(day)','氣溫','濕度','雨量','風速']); writer.writerow(['ObsTime','Temperature','RH','Precp','WS'])
                for i,dt in enumerate(dates):
                    n = {'C0FA30':3,'C0F9U0':7}.get(sid,0) if month=='2026-02' else 0
                    writer.writerow([dt[-2:],'x' if i<n else '24.5','75','T' if i==10 else '0','1.5'])
        records=[]
        for sid in IDS:
            missing = MISSING.get(sid,{}).get(month,0)
            if sid != '88' and month in ['2026-04','2026-06']: missing=1
            invalid = INVALID.get(sid,{}).get(month,0)
            for i,dt in enumerate(dates):
                if i<missing: continue
                a=obs(sid,dt,'x' if i<missing+invalid else '20.5'); records.extend([a,{**a,'sitename':'English'}])
        (root/'data/raw/air_quality'/f'pm25_{month}.json').write_text(json.dumps(records,ensure_ascii=False),encoding='utf-8')


class TestPipeline(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name); fixture(self.root)

    def test_full_year_and_repeatable(self):
        pipeline.run(self.root)
        path=self.root/'data/processed/integrated_dataset.csv'
        before=path.read_bytes(); df=read_csv(path)
        self.assertEqual(df.shape,(2190,17)); self.assertEqual(df.pm25.notna().sum(),2090)
        self.assertEqual(len(read_csv(self.root/'data/processed/integrated_dataset_complete.csv')),2080)
        self.assertEqual(df[df.aq_station_id=='88'].pm25.notna().sum(),293)
        self.assertEqual(df.loc[df.date=='2025-11-01','season'].unique().tolist(),['Autumn'])
        self.assertEqual(df.loc[df.aq_station_id=='88','region'].unique().tolist(),['Urban'])
        w=read_csv(self.root/'data/interim/weather_daily.csv')
        self.assertEqual(len(w),1825); self.assertEqual(w[['temperature','humidity','rainfall','wind_speed']].notna().all(axis=1).sum(),1815)
        self.assertNotIn('rainfall_trace',df.columns)
        complete=read_csv(self.root/'data/processed/integrated_dataset_complete.csv')
        self.assertNotIn('rainfall_trace',complete.columns)
        self.assertTrue(w.loc[w.date=='2025-11-11','rainfall_trace'].all())
        self.assertTrue(df.loc[df.date=='2025-11-11','rainfall'].eq(0).all())
        merged=read_csv(self.root/'data/interim/merged_dataset.csv')
        self.assertTrue(merged.loc[merged.date=='2025-11-11','rainfall_trace'].all())
        report=read_csv(self.root/'data/interim/weather_cleaning_report.csv')
        self.assertEqual(report.trace_days.sum(),60)
        pipeline.run(self.root); self.assertEqual(before,path.read_bytes())

    def test_calendar_2025_active_cohort(self):
        p=self.root/'config/preprocessing.json'
        cfg=json.loads(p.read_text(encoding='utf-8'))
        cfg.update(start_date='2025-01-01',end_date='2025-12-31',aq_station_ids=IDS[:5],dataset_version='1.1')
        p.write_text(json.dumps(cfg),encoding='utf-8')
        # Old six-station mapping must be rejected, rather than silently reused.
        with self.assertRaisesRegex(ValueError,'IDs differ'): Context(self.root)
        m=self.root/'data/interim/station_mapping.csv'
        mapping=read_csv(m).iloc[:5].copy()
        mapping.to_csv(m,index=False,encoding='utf-8-sig')
        with self.assertRaisesRegex(ValueError,'study period mismatch'): Context(self.root)
        mapping.assign(study_start_date=cfg['start_date'],study_end_date=cfg['end_date']).to_csv(m,index=False,encoding='utf-8-sig')
        # Generate synthetic 2025 January-October files; keep out-of-period 2026 files.
        for month in range(1,11):
            old=f'2026-{month:02}'; new=f'2025-{month:02}'
            for wid in set(WIDS):
                folder=self.root/'data/raw/weather'
                (folder/f'{wid}-{new}.csv').write_bytes((folder/f'{wid}-{old}.csv').read_bytes())
            folder=self.root/'data/raw/air_quality'
            records=json.loads((folder/f'pm25_{old}.json').read_text(encoding='utf-8'))
            for record in records: record['monitordate']=record['monitordate'].replace(old,new,1)
            (folder/f'pm25_{new}.json').write_text(json.dumps(records),encoding='utf-8')
        pipeline.run(self.root)
        df=read_csv(self.root/'data/processed/integrated_dataset.csv')
        self.assertEqual(df.shape,(1825,17))
        self.assertEqual(set(df.aq_station_id),set(IDS[:5]))
        self.assertEqual(df.date.min(),'2025-01-01'); self.assertEqual(df.date.max(),'2025-12-31')
        self.assertEqual(df.groupby('season').size().to_dict(),{'Spring':460,'Summer':460,'Autumn':455,'Winter':450})
        self.assertEqual(df.groupby('region').size().to_dict(),{'Suburban':1095,'Urban':730})
        summary=json.loads((self.root/'data/processed/dataset_summary.json').read_text(encoding='utf-8'))
        self.assertEqual(summary['dataset_version'],'1.1')
        self.assertEqual(len(read_csv(self.root/'config/region_mapping.csv')),6)

    def test_invalid_active_cohort(self):
        for ids in ([],['28','28'],['999'],[28], '28'):
            with self.subTest(ids=ids), self.assertRaises(ValueError): selected_ids({'aq_station_ids':ids},IDS)
        self.assertEqual(selected_ids({},IDS),sorted(IDS))

    def test_conflicts_quarantined(self):
        path=self.root/'data/raw/air_quality/pm25_2025-11.json'
        data=json.loads(path.read_text(encoding="utf-8")); data.append(obs('28','2025-11-01','999')); path.write_text(json.dumps(data),encoding='utf-8')
        pipeline.run(self.root)
        conflicts=read_csv(self.root/'data/interim/pm25_conflicts.csv')
        self.assertEqual(len(conflicts),1); self.assertEqual(conflicts.iloc[0].date,'2025-11-01')
        df=read_csv(self.root/'data/processed/integrated_dataset.csv')
        self.assertTrue(df.loc[(df.aq_station_id=='28')&(df.date=='2025-11-01'),'pm25'].isna().all())

    def test_missing_archive_no_publication(self):
        (self.root/'data/raw/air_quality/pm25_2025-11.json').unlink()
        with self.assertRaisesRegex(ValueError,'Missing required PM2.5 archive'): pipeline.run(self.root)
        self.assertFalse((self.root/'data/processed/integrated_dataset.csv').exists())

    def test_wrong_archive_month(self):
        path=self.root/'data/raw/air_quality/pm25_2025-11.json'
        data=json.loads(path.read_text(encoding="utf-8")); data[0]['monitordate']='2026-11-01'; path.write_text(json.dumps(data),encoding='utf-8')
        with self.assertRaisesRegex(ValueError,'wrong archive month'): pipeline.run(self.root)

    def test_weather_duplicate_dates(self):
        path=self.root/'data/raw/weather/C0F9M0-2025-11.csv'
        with path.open('a',encoding='utf-8') as f: f.write('01,24.5,75,0,1.5\n')
        with self.assertRaisesRegex(ValueError,'duplicate dates'): parse_month(path,'2025-11')

    def test_region_mapping_conflict(self):
        p=self.root/'config/preprocessing.json'; cfg=json.loads(p.read_text(encoding="utf-8")); cfg['region_mapping']={'28':'Urban'}; p.write_text(json.dumps(cfg),encoding='utf-8')
        with self.assertRaisesRegex(ValueError,'region mappings disagree'): Context(self.root)

    def test_weather_parser_sentinels_and_trace(self):
        path=self.root/'data/raw/weather/C0F9M0-2025-11.csv'
        path.write_text('中文,中文,中文,中文,中文\nObsTime,Temperature,RH,Precp,WS\n01,-99,101,T,9999\n02,24,70,x,0\n',encoding='utf-8')
        d=parse_month(path,'2025-11'); self.assertTrue(pd.isna(d.iloc[0].temperature)); self.assertTrue(pd.isna(d.iloc[0].humidity)); self.assertTrue(pd.isna(d.iloc[0].wind_speed)); self.assertTrue(d.iloc[0].rainfall_trace); self.assertTrue(pd.isna(d.iloc[1].rainfall))

    def test_validation_detects_tampering(self):
        pipeline.run(self.root)
        path=self.root/'data/processed/integrated_dataset.csv'; df=read_csv(path); df.loc[0,'temperature']=40; df.to_csv(path,index=False,encoding='utf-8-sig')
        with self.assertRaises(AssertionError): validate_dataset.run(Context(self.root))

    def test_intermediate_trace_validation_detects_tampering(self):
        pipeline.run(self.root)
        path=self.root/'data/interim/weather_daily.csv'
        df=read_csv(path)
        df.loc[0,'rainfall']=1.0
        df.loc[0,'rainfall_trace']=True
        df.to_csv(path,index=False,encoding='utf-8-sig')
        with self.assertRaisesRegex(ValueError,'Trace must have numeric rainfall=0'):
            validate_dataset.run(Context(self.root))

    def test_shared_weather_and_distinct_pm(self):
        pipeline.run(self.root); df=read_csv(self.root/'data/processed/integrated_dataset.csv')
        a=df[df.aq_station_id=='32'].reset_index(drop=True); b=df[df.aq_station_id=='88'].reset_index(drop=True)
        pd.testing.assert_series_equal(a.temperature,b.temperature)
        self.assertNotEqual(a.pm25.notna().sum(),b.pm25.notna().sum())


if __name__=='__main__': unittest.main()
