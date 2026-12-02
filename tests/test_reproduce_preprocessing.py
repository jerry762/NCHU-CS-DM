"""Integration smoke tests of the offline reproduction entry point.
Synthetic records only. Requires the existing project preprocessing modules.
"""
import csv
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import date,timedelta
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from reproduce_preprocessing import run


class ReproductionTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        for d in ['config','scripts','data/raw/stations','data/raw/air_quality','data/raw/weather','data/interim','data/processed']:
            (self.root/d).mkdir(parents=True)
        shutil.copytree(ROOT/'src/preprocessing',self.root/'src/preprocessing',ignore=shutil.ignore_patterns('__pycache__'))
        shutil.copy(ROOT/'scripts/reproduce_preprocessing.py',self.root/'scripts')
        cfg=json.loads((ROOT/'config/preprocessing.json').read_text(encoding='utf-8-sig'))
        cfg.update(county_regions={'臺中市':'West'},historical_exclusions={},region_mapping_confirmed=True,start_date='2025-01-01',end_date='2025-01-31',aq_station_ids=['28'])
        self.save('config/preprocessing.json',cfg)
        (self.root/'config/region_mapping.csv').write_text('aq_station_id,aq_station_name,county,region\n28,豐原,臺中市,Suburban\n',encoding='utf-8-sig')
        self.save('data/raw/stations/aq_stations.json',[dict(siteid='28',sitename='豐原',siteengname='Fengyuan',county='臺中市',sitetype='一般站',township='豐原區',siteaddress='fixture',twd97lat='24.25',twd97lon='120.74')])
        (self.root/'data/raw/stations/weather_stations.csv').write_text('weather_station_id,station_name,station_type,latitude,longitude,altitude_m,start_date,county\nC0TEST,測試站,自動氣象站,24.25,120.74,100,2020-01-01,臺中市\n',encoding='utf-8-sig')
        records=[]
        for i in range(31):
            d=(date(2025,1,1)+timedelta(days=i)).isoformat()
            for sid,name,county in [('28','豐原','臺中市'),('1','基隆','基隆市')]:
                records.append(dict(siteid=sid,sitename=name,county=county,itemid='33',itemname='細懸浮微粒',itemengname='PM2.5',itemunit='μg/m3',monitordate=d+' ',concentration='20'))
        self.save('data/raw/air_quality/pm25_2025-01.json',records)
        with (self.root/'data/raw/weather/C0TEST-2025-01.csv').open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.writer(f);w.writerow(['觀測時間','氣溫','濕度','雨量','風速']);w.writerow(['ObsTime','Temperature','RH','Precp','WS'])
            for i in range(1,32): w.writerow([f'{i:02}','20','75','0','2'])
        self.marker=self.root/'data/processed/reproduction_manifest.json'
    def save(self,path,data): (self.root/path).write_text(json.dumps(data,ensure_ascii=False),encoding='utf-8')
    def test_offline_reproduction_is_repeatable(self):
        a=run(self.root);b=run(self.root)
        self.assertEqual(a,b);self.assertEqual(a['dataset_summary']['complete_rows'],31)
        self.assertTrue(self.marker.is_file())
        with (self.root/'data/interim/dataset_missing_rows.csv').open(encoding='utf-8-sig',newline='') as f:
            r=csv.DictReader(f);self.assertEqual(list(r),[]);self.assertIn('missing_features',r.fieldnames)
        self.assertFalse((self.root/'config/aq_station_reference_2025.json').exists())
    def test_review_blocks_and_invalidates_previous_marker(self):
        self.marker.write_text('{}',encoding='utf-8')
        p=self.root/'data/raw/air_quality/pm25_2025-01.json';r=json.loads(p.read_text(encoding='utf-8'))
        r.append(dict(r[0],siteid='99',sitename='未知站'))
        self.save('data/raw/air_quality/pm25_2025-01.json',r)
        with self.assertRaises(subprocess.CalledProcessError) as cm:run(self.root)
        self.assertEqual(cm.exception.returncode,2);self.assertFalse(self.marker.exists())
        self.assertFalse((self.root/'data/interim/station_mapping.csv').exists())
    def test_unconfirmed_region_mapping_blocks_publication(self):
        p=self.root/'config/preprocessing.json';cfg=json.loads(p.read_text(encoding='utf-8'))
        cfg['region_mapping_confirmed']=False;self.save('config/preprocessing.json',cfg)
        self.marker.write_text('{}',encoding='utf-8')
        with self.assertRaisesRegex(ValueError,'Urban/Suburban mapping not confirmed'):run(self.root)
        self.assertFalse(self.marker.exists())

    def test_two_county_reproduction_and_same_county_matching(self):
        p=self.root/'config/preprocessing.json';cfg=json.loads(p.read_text(encoding='utf-8'))
        cfg.update(county_regions={'臺中市':'West','新北市':'North'},aq_station_ids=['28','2'])
        self.save('config/preprocessing.json',cfg)
        p=self.root/'config/region_mapping.csv'
        with p.open('a',encoding='utf-8') as f:f.write('2,汐止,新北市,Urban\n')
        p=self.root/'data/raw/stations/aq_stations.json';m=json.loads(p.read_text(encoding='utf-8'))
        # Artificially nearby across county boundary: verify matching is county-scoped.
        m.append(dict(m[0],siteid='2',sitename='汐止',siteengname='Xizhi',county='新北市',township='汐止區'))
        self.save('data/raw/stations/aq_stations.json',m)
        p=self.root/'data/raw/stations/weather_stations.csv'
        with p.open('a',encoding='utf-8') as f:f.write('C0NORTH,北部測試,自動氣象站,24.26,120.74,100,2020-01-01,新北市\n')
        shutil.copy(self.root/'data/raw/weather/C0TEST-2025-01.csv',self.root/'data/raw/weather/C0NORTH-2025-01.csv')
        p=self.root/'data/raw/air_quality/pm25_2025-01.json';r=json.loads(p.read_text(encoding='utf-8'))
        r.extend([dict(x,siteid='2',sitename='汐止',county='新北市') for x in r if x['siteid']=='28'])
        self.save('data/raw/air_quality/pm25_2025-01.json',r)
        manifest=run(self.root)
        self.assertEqual(manifest['dataset_summary']['complete_rows'],62)
        self.assertEqual(manifest['dataset_summary']['columns'],17)
        with (self.root/'data/processed/integrated_dataset.csv').open(encoding='utf-8-sig',newline='') as f:
            records=list(csv.DictReader(f))
        self.assertEqual({(r['aq_station_id'],r['geographic_region'],r['weather_station_id']) for r in records}, {('2','North','C0NORTH'),('28','West','C0TEST')})

    def test_missing_weather_stops_before_dataset(self):
        (self.root/'data/raw/weather/C0TEST-2025-01.csv').unlink()
        with self.assertRaisesRegex(ValueError,'Weather mapping unresolved'):run(self.root)
        self.assertFalse(self.marker.exists());self.assertFalse((self.root/'data/processed/integrated_dataset.csv').exists())

if __name__=='__main__':unittest.main()
