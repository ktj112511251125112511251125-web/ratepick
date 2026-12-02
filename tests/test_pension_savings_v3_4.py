import json, tempfile, unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit,parse_qs
from bs4 import BeautifulSoup
import collect_rates as c
import pension_savings as p

TODAY=date(2026,12,2);KEY='X'*32
PERF={'company':'Test institution','product':'Test pension','productType':'채권형','sells':'N','guarantees':'N','avgTotalEarRate':-1.2,'avgFeeRate':0,'earnRate1':2.3,'earnRate3':0,'launchDate':'2005/03/23'}
INS={'company':'Test insurer','product':'Test insurance','reportDate':'2026/11','publishedInterestRate':2.25,'guaranteedInterestRate':'(5년 미만) 1.25%, (5년 이상) 1%','fpFeeDesc':'A|B','agentFeeDesc':'C','onlineFeeDesc':'D','tel':'0000-0000'}
def payload(rows):return {'code':'000','count':len(rows),'list':rows}
class PensionSavingsTests(unittest.TestCase):
    def test_quarters(self):
        self.assertEqual(p.quarters(TODAY),[(2026,3),(2026,2),(2026,1),(2025,4)])
        self.assertEqual(p.quarters(date(2026,1,1)),[(2025,4)])
    def test_official_request_parameters(self):
        import io
        with patch('pension_savings.build_opener') as o:
            o.return_value.open.return_value=io.BytesIO(json.dumps(payload([])).encode())
            p.api_call('performance',3,KEY,year=2026,quarter=3)
            u=urlsplit(o.return_value.open.call_args.args[0].full_url)
            self.assertEqual(u.path,'/openapi/api/psProdList2.json');self.assertEqual(parse_qs(u.query),dict(key=[KEY],areaCode=['3'],year=['2026'],quarter=['3']))
            o.return_value.open.return_value=io.BytesIO(json.dumps(payload([])).encode())
            p.api_call('insurance',4,KEY)
            u=urlsplit(o.return_value.open.call_args.args[0].full_url)
            self.assertEqual(u.path,'/openapi/api/psGuaranteedProdList.json');self.assertEqual(parse_qs(u.query),dict(key=[KEY],areaCode=['4']))
    def test_performance_does_not_invent_interest(self):
        r=p.normalize('performance',3,[PERF,PERF],TODAY,year=2026,quarter=3)
        self.assertEqual(len(r),1);r=r[0]
        self.assertEqual(r['historical_return'],-1.2);self.assertEqual(r['annual_fee'],0);self.assertIsNone(r['declared_rate']);self.assertEqual(r['sales_status'],'판매 중단');self.assertEqual(r['return_3y'],0)
        self.assertEqual(r['month'],'2026-09')
    def test_missing_cumulative_return_is_not_1y(self):
        r=p.normalize('performance',3,[dict(PERF,avgTotalEarRate=None)],TODAY,year=2026,quarter=3)[0]
        self.assertIsNone(r['historical_return']);self.assertEqual(r['return_1y'],2.3)
    def test_insurance_tiered_guarantee_and_fee(self):
        r=p.normalize('insurance',4,[INS],TODAY)[0]
        self.assertEqual(r['declared_rate'],2.25);self.assertIsNone(r['historical_return']);self.assertIsNone(r['annual_fee']);self.assertEqual(r['guaranteed_rate_text'],INS['guaranteedInterestRate']);self.assertEqual(r['fp_fee_desc'],'A|B')
    def test_quarter_fallback_only_on_no_data(self):
        calls=[]
        def fake(feed,area,key,year,quarter):
            calls.append((year,quarter));return {'code':'001','count':0} if quarter==3 else payload([PERF])
        self.assertEqual(p.fetch_scope('performance',3,KEY,TODAY,fake)[0]['month'],'2026-06');self.assertEqual(calls,[(2026,3),(2026,2)])
    def test_count_and_echo_rejected(self):
        for x in ({'code':'000','count':2,'list':[PERF]},payload([dict(PERF,product=KEY)])):
            with self.assertRaises(p.PensionSavingsError):p.checked_rows(x,KEY)
    def test_future_insurance_rejected(self):
        with self.assertRaises(p.PensionSavingsError):p.normalize('insurance',4,[dict(INS,reportDate='2027/01')],TODAY)
    def test_keep_old_when_scope_fails_or_returns_older(self):
        old=p.normalize('performance',3,[PERF],TODAY,year=2026,quarter=3)
        def fake(feed,area,key,**params):
            if feed=='insurance' and area==4:return payload([INS])
            if feed=='performance' and area==3 and params['quarter']==2:return payload([PERF])
            return {'code':'001'}
        rows,status,msg,success=p.collect_annuity(KEY,old,TODAY,fake)
        self.assertEqual(status,'partial');self.assertEqual(success,1);self.assertTrue(any(r.get('retained_previous') and r['id']==old[0]['id'] for r in rows))
    def test_auth_error_stops_calls_and_preserves(self):
        calls=[];old=p.normalize('insurance',4,[INS],TODAY)
        def fake(*args,**kwargs):calls.append(args);return {'code':'100','message':'error'}
        rows,status,msg,n=p.collect_annuity(KEY,old,TODAY,fake)
        self.assertEqual(len(calls),1);self.assertEqual(status,'error');self.assertEqual(rows[0]['id'],old[0]['id']);self.assertIn('100',msg);self.assertNotIn(KEY,msg)
    def test_collector_uses_pension_key_not_finlife(self):
        with tempfile.TemporaryDirectory() as d:
            dest=Path(d)/'rates.json';dest.write_text('{"sources":{"mirae":{"rows":[{"id":"keep"}]}}}')
            with patch.object(c,'OUTPUT',dest),patch.dict('os.environ',{'RATEPICK_SOURCES':'annuity','FSS_API_KEY':'Y'*32,'FSS_PENSION_API_KEY':KEY}),patch.object(c,'collect_annuity',return_value=([], 'error','API 100',0)) as f:
                r=c.collect()['sources']
            self.assertEqual(f.call_args.args[0],KEY);self.assertEqual(r['mirae']['rows'],[{'id':'keep'}]);self.assertNotIn(KEY,dest.read_text())
    def test_missing_pension_key_preserves_data(self):
        with tempfile.TemporaryDirectory() as d:
            dest=Path(d)/'rates.json';dest.write_text('{"sources":{"annuity":{"rows":[{"id":"keep"}]}}}')
            with patch.object(c,'OUTPUT',dest),patch.dict('os.environ',{'RATEPICK_SOURCES':'annuity','FSS_API_KEY':'Y'*32,'FSS_PENSION_API_KEY':''}),patch.object(c,'collect_annuity') as f:
                r=c.collect()['sources']['annuity']
            f.assert_not_called();self.assertEqual(r['status'],'needs_key');self.assertEqual(r['rows'],[{'id':'keep'}])
    def test_ui_feed_filters_exist(self):
        root=Path(__file__).resolve().parents[1]
        doc=BeautifulSoup((root/'site/products.html').read_text(),'html.parser');self.assertTrue(doc.select_one('#annuityFeed'));self.assertTrue(doc.select_one('#annuitySales'))
        self.assertIn('FSS_PENSION_API_KEY: ${{ secrets.FSS_PENSION_API_KEY }}',(root/'.github/workflows/update.yml').read_text())
if __name__=='__main__':unittest.main()
