"""Real pension export and synthetic (test-only) Finlife response regression tests."""
import json, tempfile, unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch
from collections import Counter
import collect_rates as c
import extra_products as ep
from fss_pension import parse_export, seed, SEED
from pension import PensionError
TODAY=date(2026,12,2)
KEY='a'*32
BASE={'fin_co_no':'c','fin_prdt_cd':'p','kor_co_nm':'Test bank','fin_prdt_nm':'Test product','dcls_month':'202611'}
OPTION={'fin_co_no':'c','fin_prdt_cd':'p','dcls_month':'202611','lend_rate_min':3.1,'lend_rate_max':5.2,'lend_rate_avg':4.2,'rpay_type_nm':'원리금분할상환','lend_rate_type_nm':'고정금리','mrtg_type_nm':'아파트'}

class TestExtraPlans(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.groups,cls.meta=seed(TODAY,include_extra=True)
    def test_counts_and_separation(self):
        self.assertEqual({k:len(v) for k,v in self.groups.items()},{'samsung':308,'pension-fss':1894,'irp':764,'db':1243})
        for k,n in [('irp',42),('db',39)]:
            rows=self.groups[k];self.assertEqual(len({x for r in rows for x in r['operators']}),n)
            self.assertTrue(all(r['extra_type']==k and 'provider' not in r and 'kind' not in r and r['rate']>0 and r['manual_snapshot'] for r in rows))
            self.assertEqual(len(rows),len({r['id'] for r in rows}))
    def test_operators_exact_and_dedup(self):
        from fss_pension import extra_plan_rows
        rows=[['1','type','product','issuer','12','4.1','IRP','A, B'],['2','type','product','issuer','12','4.10','IRP','B, C'],['3','type','product','issuer','12','0','IRP','D'],['4','type','product','issuer','12','4.1','DB','X']]
        d=extra_plan_rows(rows,'2026-11');self.assertEqual(d['irp'][0]['operators'],['A','B','C']);self.assertEqual(d['irp'][0]['disclosure_row_count'],2);self.assertEqual(d['db'][0]['operators'],['X'])
    def test_partial_run_seed_preserves_existing(self):
        prior={'sources':{'mirae':{'rows':[{'id':'keep'}],'last_success':'real'}}}
        with tempfile.TemporaryDirectory() as d:
            dest=Path(d)/'rates.json';dest.write_text(json.dumps(prior))
            with patch.object(c,'OUTPUT',dest),patch.dict('os.environ',{'RATEPICK_SOURCES':'irp,db'}),patch.object(c,'fetch_pension_export',side_effect=PensionError('offline')) as f,patch.object(c,'pension_seed',return_value=(self.groups,self.meta)),patch.object(c,'datetime') as dt:
                dt.now.return_value.date.return_value=TODAY;dt.now.return_value.isoformat.return_value='2026-12-02T12:00:00+09:00';result=c.collect()['sources']
            self.assertEqual(f.call_count,1);self.assertEqual(result['mirae'],prior['sources']['mirae']);self.assertEqual(result['irp']['status'],'snapshot');self.assertIsNone(result['irp']['last_success']);self.assertEqual(len(result['db']['rows']),1243)
    def test_dc_only_download_not_mislabeled_irp(self):
        from fss_pension import workbook_values
        rows=workbook_values(SEED.read_bytes());rows[2][3]='DC';raw=[r for r in rows[7:] if r[6]=='DC'];rows=rows[:7]+raw;rows[5][0]=f'총 {len(raw)}건'
        with patch('fss_pension.workbook_values',return_value=rows):
            result,_=parse_export(b'PK',TODAY,include_extra=True)
        self.assertNotIn('irp',result);self.assertNotIn('db',result)

class TestLoans(unittest.TestCase):
    def test_mortgage_options(self):
        r=ep.normalize('mortgage','020000',[BASE],[OPTION],TODAY)[0]
        self.assertEqual((r['minimum'],r['maximum'],r['average']),(3.1,5.2,4.2));self.assertEqual(r['month'],'2026-11');self.assertEqual(r['extra_type'],'mortgage');self.assertNotIn('kind',r)
    def test_future_and_inverted_rejected(self):
        for o in [dict(OPTION,dcls_month='202701'),dict(OPTION,lend_rate_min=7,lend_rate_max=3)]:
            with self.assertRaises(ep.ExtraError):ep.normalize('mortgage','020000',[BASE],[o],TODAY)
    def test_credit_total_rate_only(self):
        a={'fin_co_no':'c','fin_prdt_cd':'p','dcls_month':'202611','crdt_grad_avg':6.1,'crdt_lend_rate_type_nm':'대출금리','crdt_lend_rate_type':'1'}
        r=ep.normalize('credit','020000',[BASE],[a,dict(a,crdt_lend_rate_type_nm='가산금리',crdt_grad_avg=1.5)],TODAY)
        self.assertEqual(len(r),1);self.assertEqual(r[0]['average'],6.1)
    def test_annuity_schema_validation(self):
        with self.assertRaises(ep.ExtraError):ep.normalize('annuity','050000',[BASE],[OPTION],TODAY)
        r=ep.normalize('annuity','050000',[dict(BASE,pnsn_kind_nm='연금저축보험',dcls_rate=2.5,avg_prft_rate=-1.2)],[],TODAY)[0]
        self.assertEqual(r['declared_rate'],2.5);self.assertEqual(r['historical_return'],-1.2);self.assertNotIn('rate',r)
    def test_pagination_repeated_page_rejected(self):
        def fake(k,g,key,p):return {'max_page_no':2,'baseList':[BASE],'optionList':[OPTION]}
        with self.assertRaisesRegex(ep.ExtraError,'중복 페이지'):ep.fetch_scope('mortgage','020000',KEY,TODAY,fake)
    def test_pagination_two_pages(self):
        def fake(k,g,key,p):return {'max_page_no':2,'baseList':[dict(BASE,fin_prdt_cd=str(p),fin_prdt_nm=f'P{p}')],'optionList':[dict(OPTION,fin_prdt_cd=str(p))]}
        self.assertEqual(len(ep.fetch_scope('mortgage','020000',KEY,TODAY,fake)),2)
    def test_preserve_group_failure_and_secret(self):
        prev=[dict(extra_type='mortgage',group='030300',month='2026-11',id='keep')]
        def fake(k,g,key,today):
            if g=='020000':return ep.normalize(k,g,[BASE],[OPTION],today)
            raise ep.ExtraError('failure '+KEY)
        rows,status,msg,success=ep.collect_extra('mortgage',KEY,prev,TODAY,fake)
        self.assertEqual(status,'partial');self.assertEqual(success,1);self.assertTrue(any(r.get('retained_previous') for r in rows));self.assertNotIn(KEY,msg)
    def test_older_group_cannot_overwrite(self):
        prev=[dict(extra_type='jeonse',group='020000',month='2026-12',id='new')]
        def fake(k,g,key,today):return ep.normalize(k,g,[BASE],[OPTION],today)
        rows,status,msg,success=ep.collect_extra('jeonse',KEY,prev,TODAY,fake)
        self.assertTrue(any(r['id']=='new' and r['retained_previous'] for r in rows));self.assertEqual(status,'partial')
    def test_existing_finlife_key_reused(self):
        with tempfile.TemporaryDirectory() as d:
            dest=Path(d)/'rates.json';dest.write_text('{"sources":{"mirae":{"rows":[{"id":"keep"}]}}}')
            with patch.object(c,'OUTPUT',dest),patch.dict('os.environ',{'RATEPICK_SOURCES':'mortgage','FSS_API_KEY':KEY}),patch.object(c,'collect_extra',return_value=([], 'error','offline',0)) as f:
                r=c.collect()['sources']
            self.assertEqual(f.call_args.args[1],KEY);self.assertEqual(r['mirae']['rows'],[{'id':'keep'}]);self.assertNotIn(KEY,dest.read_text())

if __name__=='__main__':unittest.main()
