import json,tempfile,unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import urlencode,urlparse,parse_qs
import collect_rates as c
from cooperative import SourceError
from mg_session import MAP,DIRECTORY,DETAIL,RATE,directory_rows,read_form_code,saving_form,fetch_session_mg
from regional_rates import parse_nh
from verified_seed import seed_rows
from probe_sources import public_summary

TODAY=date(2026,12,2)
DIR='''<table class="rowTbl2"><tbody><tr><td><span title="gmgoCd">0208</span><span title="gmgoNm">모의금고</span><span title="name">모의금고</span><span title="divCd">001</span><span title="divNm">본점</span><span title="gmgoType">지역</span></td></tr><tr><td><span title="gmgoCd">0009</span><span title="gmgoNm">직장금고</span><span title="divCd">001</span><span title="gmgoType">직장</span></td></tr></tbody></table>'''
RATE_HTML='''<h3>거치식예탁금 기본이율</h3><p>조회기준일(2026/12/01)</p><table><tr><th>상품명</th><th>계약기간</th><th>만기지급식 기본이율</th></tr><tr><td>정기예탁금</td><td>12개월 이상</td><td>연3.21%</td></tr></table><a href="/map/goods_19.do?OPEN_TRMID=0208&amp;gubuncode=99">적립식예탁금</a>'''
SAVING_HTML='''<h3>적립식예탁금 기본이율</h3><p>조회기준일(2026/12/01)</p><table><tr><th>상품명</th><th>계약기간</th><th>기본이율</th></tr><tr><td>정기적금</td><td>12개월 이상</td><td>연3.41%</td></tr></table>'''

class V23Tests(unittest.TestCase):
    def test_mg_directory_main_office_and_code(self):
        rows=directory_rows(DIR,'서울','중구')
        self.assertEqual([r['gmgoCd'] for r in rows],['0208'])
        self.assertEqual(read_form_code('<input name="gumgoCode" value="0208">',rows[0]),'0208')
        with self.assertRaises(SourceError):read_form_code('<input name="gumgoCode" value="9999">',rows[0])
    def test_mg_form_sequence(self):
        class Session:
            def __init__(self):self.calls=[]
            def get(self,url,params=None,form=None,referer=None):
                self.calls.append((url,params,form,referer))
                if url==MAP:return '',MAP
                if url==DIRECTORY:return DIR,DIRECTORY+'?'+urlencode(params)
                if url.startswith(DETAIL+'?'):return '<input name="gumgoCode" value="0208">',url
                if url==RATE:
                    self.assert_form=form
                    return (RATE_HTML if form['gubuncode']=='13' else SAVING_HTML),RATE
                raise AssertionError(url)
        session=Session()
        with patch('mg_session.time.sleep'):
            rows,message=fetch_session_mg(session=session,limit=1,regions=(('서울','중구'),))
        self.assertEqual([r['base'] for r in rows],[3.21,3.41]);self.assertEqual([r['kind'] for r in rows],['deposit','saving'])
        self.assertEqual(session.calls[-2][2],{'OPEN_TRMID':'0208','gubuncode':'13'})
        self.assertIn('전국 전체 아님',message)
    def test_mg_dont_invent_saving_code(self):
        self.assertIsNone(saving_form('<a href="#">적립식예탁금</a>','0208'))
        self.assertIsNone(saving_form(RATE_HTML,'9999'))
    def test_mg_stop_on_explicit_restriction(self):
        class Session:
            count=0
            def get(self,url,**kw):
                self.count+=1;raise HTTPError(url,403,'denied',None,None)
        session=Session()
        with self.assertRaises(SourceError):fetch_session_mg(session=session)
        self.assertEqual(session.count,1)
    def test_nh_nearby_date_and_side_by_side(self):
        html='''<div>시행일 : 2026년 12월 01일<table><tr><th colspan="2">구 분</th><th>금 리</th><th colspan="2">구 분</th><th>금 리</th></tr><tr><td rowspan="2">정 기 예탁금</td><td>6개월이상∼1년 미만</td><td>3.25%</td><td>정 기 적 금</td><td>1년 이상∼2년 미만</td><td>3.65%</td></tr><tr><td>1년 이상∼2년 미만</td><td>3.55%</td></tr></table></div><p>기준일 : 2022년 01월 01일</p>'''
        rows=parse_nh(html,'모의농협','모의지역','https://example.com',TODAY)
        self.assertEqual({(r['kind'],r['term'],r['base'],r['month']) for r in rows},{('deposit',6,3.25,'2026-12-01'),('deposit',12,3.55,'2026-12-01'),('saving',12,3.65,'2026-12-01')})
    def test_seed_dates_and_scope(self):
        self.assertEqual(len(seed_rows('nh',TODAY)),9);self.assertEqual(len(seed_rows('mg',TODAY)),6)
        self.assertEqual(seed_rows('nh',date(2026,11,30)),[])
        self.assertTrue(all(r['manual_snapshot'] and r['max'] is None for r in seed_rows('mg',TODAY)))
        self.assertEqual(seed_rows('samsung',TODAY),[])
    def test_offline_seed_not_live_and_other_data_preserved(self):
        before={'sources':{'mirae':{'rows':[{'id':'live'}],'last_success':'real'}}}
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'rates.json';p.write_text(json.dumps(before))
            with patch.object(c,'OUTPUT',p),patch.dict('os.environ',{'RATEPICK_SOURCES':'nh'}),patch.object(c,'fetch_nh',side_effect=SourceError('offline')):
                result=c.collect()['sources']
            self.assertEqual(result['mirae'],before['sources']['mirae']);self.assertEqual(result['nh']['status'],'snapshot');self.assertIsNone(result['nh']['last_success'])
            self.assertIn('자동수집 미성공',result['nh']['message'])
    def test_probe_keeps_public_structure_not_input_values(self):
        out=public_summary('<h3>금리안내</h3><input name="token" value="NOT_PUBLIC"><table><tr><th colspan="2">기간</th></tr></table>')
        self.assertEqual(out['table_count'],1);self.assertNotIn('NOT_PUBLIC',json.dumps(out));self.assertEqual(out['tables'][0]['first_rows'][0][0]['colspan'],'2')
