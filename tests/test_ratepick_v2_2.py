import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch
import collect_rates as c
from pension import PensionError
from regional_rates import dedup

TODAY=date(2026,12,2)
def dc(id,start,end):return {'id':id,'valid_from':start,'valid_to':end,'rate':3.2,'provider':'Test'}
def ordinary(id,branch,kind,month,base=3.1):return {'id':id,'bank':branch,'branch':branch,'name':'test','kind':kind,'term':12,'month':month,'base':base,'max':None}

class LatestSnapshotTests(unittest.TestCase):
    def test_keep_last_historical_period_even_after_100_days(self):
        old=dc('old','2026-01-01','2026-01-31');new=dc('future','2027-01-01','2027-01-31')
        result=c.merge_dc_periods([new],[old],TODAY)
        self.assertEqual([r['id'] for r in result],['future','old']);self.assertTrue(result[1]['retained_previous'])
        self.assertNotIn('retained_previous',old)
    def test_replace_same_period_not_duplicate(self):
        old=dc('old','2026-11-01','2026-11-30');new=dc('new','2026-11-01','2026-11-30')
        self.assertEqual(c.merge_dc_periods([new],[old],TODAY),[new])
    def test_empty_dc_rejected(self):
        with self.assertRaises(PensionError):c.merge_dc_periods([],[],TODAY)
    def test_partial_keeps_branch_and_saving(self):
        old=[ordinary('a','A','deposit','2026-11-01'),ordinary('s','A','saving','2026-11-01'),ordinary('b','B','deposit','2026-11-01')]
        incoming=[ordinary('a-new','A','deposit','2026-12-01')]
        rows,n=c.merge_regional_snapshots(incoming,old)
        self.assertEqual(n,2);self.assertEqual({r['id'] for r in rows},{'a-new','s','b'});self.assertTrue(all(r.get('retained_previous') for r in rows if r['id']!='a-new'))
    def test_older_response_cannot_replace_newer_branch(self):
        old=ordinary('new','A','deposit','2026-12-01');incoming=ordinary('old','A','deposit','2026-10-01')
        rows,n=c.merge_regional_snapshots([incoming],[old]);self.assertEqual(n,1);self.assertEqual(rows[0]['id'],'new')
    def test_older_and_newer_rate_in_one_table(self):
        old=ordinary('a','A','deposit','2026-10-01',3.5);new=ordinary('a','A','deposit','2026-12-01',3.1)
        self.assertEqual(dedup([old,new]),[new]);self.assertEqual(dedup([new,old]),[new])
        conflict=dict(new,base=4.2);self.assertEqual(dedup([old,new,conflict]),[])
    def test_mirae_success_old_month_still_saved(self):
        before={'sources':{'mirae':{'rows':[],'last_success':None}}}
        rows=[dc('old','2026-11-01','2026-11-30')]
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'rates.json';path.write_text(json.dumps(before))
            with patch.object(c,'OUTPUT',path),patch.dict('os.environ',{'RATEPICK_SOURCES':'mirae'}),patch.object(c,'mirae_notice',return_value=('2026-11','https://example.com/mock.xlsx')),patch.object(c,'download',return_value=b''),patch.object(c,'parse_mirae_xlsx',return_value=rows),patch.object(c,'datetime') as clock:
                clock.now.return_value.date.return_value=TODAY;clock.now.return_value.isoformat.return_value='2026-12-02T08:00:00+09:00'
                state=c.collect()['sources']['mirae']
            self.assertEqual(state['rows'],rows);self.assertEqual(state['status'],'snapshot');self.assertIn('최근 확인 공시 표시',state['message']);self.assertIsNotNone(state['last_success'])
    def test_empty_partial_does_not_erase_saved_rates(self):
        old=ordinary('a','A','deposit','2026-11-01');before={'sources':{'nh':{'rows':[old],'last_success':'old'}}}
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'rates.json';path.write_text(json.dumps(before))
            with patch.object(c,'OUTPUT',path),patch.dict('os.environ',{'RATEPICK_SOURCES':'nh'}),patch.object(c,'fetch_nh',return_value=([],'test')):
                state=c.collect()['sources']['nh']
        self.assertEqual(state['rows'],[old]);self.assertEqual(state['status'],'error');self.assertEqual(state['last_success'],'old')
