"""FSS real export regression + collector fallback and source isolation."""
import json, tempfile, unittest
from pathlib import Path
from datetime import date
from collections import Counter
from unittest.mock import patch
import collect_rates as c
from fss_pension import SEED, parse_export, seed, allowed, PAGE
from pension import PensionError

TODAY=date(2026,12,2)

class FSSPensionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.groups,cls.meta=parse_export(SEED.read_bytes(),TODAY)
    def test_real_full_export(self):
        self.assertEqual(self.meta,{'month':'2026-11','total':5030,'dc':1427,'samsung_raw':494,'samsung_zero':17,'samsung_invalid':0})
        self.assertEqual(len(self.groups['samsung']),308)
        self.assertEqual(sum(r['term']==12 for r in self.groups['samsung']),90)
        self.assertEqual(max(r['rate'] for r in self.groups['samsung'] if r['term']==12),4.65)
        self.assertEqual(max(r['rate'] for r in self.groups['samsung'] if r['term']==12 and r['type']=='저축은행 예금'),4.2)
        self.assertTrue(all(r['provider']=='삼성증권' and r['rate']>0 and r['disclosed_product'].upper().startswith('(DC)') for r in self.groups['samsung']))
    def test_additional_providers(self):
        g=self.groups['pension-fss'];self.assertEqual(len(g),1894)
        self.assertEqual(Counter(r['provider'] for r in g),{'하나증권':326,'NH투자증권':271,'신한투자증권':228,'현대차증권':225,'한화투자증권':216,'KB증권':175,'대신증권':153,'아이엠증권':120,'신영증권':114,'유안타증권':66})
        self.assertNotIn('미래에셋증권',{r['provider'] for r in g})
    def test_no_invented_validity_or_protection(self):
        rows=self.groups['samsung']+self.groups['pension-fss']
        self.assertEqual(len({r['id'] for r in rows}),len(rows))
        self.assertTrue(all(r['month']=='2026-11' and r['valid_from'] is None and r['valid_to'] is None and r['publication_only'] and r['protect']=='미확인' and r['grade']=='미확인' for r in rows))
    def test_zero_rate_and_db_excluded(self):
        self.assertTrue(all(r['rate']>0 for v in self.groups.values() for r in v))
        self.assertTrue(all('(DB)' not in r['disclosed_product'] and '(IRP)' not in r['disclosed_product'] for v in self.groups.values() for r in v))
    def test_not_excel_not_accepted(self):
        with self.assertRaises(PensionError):parse_export(b'<html>Access denied</html>',TODAY)
    def test_future_month_not_accepted(self):
        with self.assertRaisesRegex(PensionError,'미래 작성기준월'):parse_export(SEED.read_bytes(),date(2026,10,1))
    def test_public_origin(self):
        self.assertTrue(allowed(PAGE));self.assertFalse(allowed('https://fss.or.kr.example.org/a'));self.assertFalse(allowed('http://www.fss.or.kr/a'))
    def test_partial_export_rejected(self):
        from fss_pension import workbook_values
        rows=workbook_values(SEED.read_bytes());rows[5][0]='총 5031건'
        with patch('fss_pension.workbook_values',return_value=rows):
            with self.assertRaisesRegex(PensionError,'건수/행 번호'):parse_export(b'PK',TODAY)
    def test_fallback_preserves_other_sources_and_no_fake_success(self):
        prior={'sources':{'mirae':{'rows':[{'id':'latest'}],'last_success':'real'},'nh':{'rows':[{'id':'nh'}],'last_success':'real'}}}
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'rates.json';path.write_text(json.dumps(prior))
            with patch.object(c,'OUTPUT',path),patch.dict('os.environ',{'RATEPICK_SOURCES':'samsung,pension-fss'}),patch.object(c,'fetch_pension_export',side_effect=PensionError('HTTP 400')) as f,patch.object(c,'pension_seed',return_value=seed(TODAY)),patch.object(c,'datetime') as dt:
                dt.now.return_value.date.return_value=TODAY;dt.now.return_value.isoformat.return_value='2026-12-02T10:20:00+09:00'
                result=c.collect()['sources']
            self.assertEqual(f.call_count,1)
            self.assertEqual(result['mirae'],prior['sources']['mirae']);self.assertEqual(result['nh'],prior['sources']['nh'])
            for sid,n in [('samsung',308),('pension-fss',1894)]:
                self.assertEqual(result[sid]['status'],'snapshot');self.assertIsNone(result[sid]['last_success']);self.assertEqual(len(result[sid]['rows']),n)
                self.assertTrue(all(r['manual_snapshot'] for r in result[sid]['rows']))
    def test_live_import_uses_one_download(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'rates.json';path.write_text('{"sources":{}}')
            with patch.object(c,'OUTPUT',path),patch.dict('os.environ',{'RATEPICK_SOURCES':'samsung,pension-fss'}),patch.object(c,'fetch_pension_export',return_value=(self.groups,self.meta)) as f,patch.object(c,'datetime') as dt:
                dt.now.return_value.date.return_value=TODAY;dt.now.return_value.isoformat.return_value='2026-12-02T10:20:00+09:00'
                result=c.collect()['sources']
            self.assertEqual(f.call_count,1);self.assertEqual(result['samsung']['status'],'ok');self.assertIsNotNone(result['samsung']['last_success']);self.assertEqual(len(result['samsung']['rows']),308)
    def test_previous_newer_month_not_overwritten(self):
        old=dict(self.groups['samsung'][0],month='2026-12',rate=4.1)
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'rates.json';path.write_text(json.dumps({'sources':{'samsung':{'rows':[old],'last_success':'real'}}}))
            with patch.object(c,'OUTPUT',path),patch.dict('os.environ',{'RATEPICK_SOURCES':'samsung'}),patch.object(c,'fetch_pension_export',return_value=(self.groups,self.meta)),patch.object(c,'datetime') as dt:
                dt.now.return_value.date.return_value=TODAY;dt.now.return_value.isoformat.return_value='2026-12-02T10:20:00+09:00'
                result=c.collect()['sources']['samsung']
            self.assertEqual(result['rows'],[old]);self.assertEqual(result['last_success'],'real')
