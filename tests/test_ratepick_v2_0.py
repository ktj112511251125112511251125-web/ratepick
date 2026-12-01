import io
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch
from openpyxl import Workbook
from pension import parse_mirae_xlsx, PensionError
from cooperative import SourceError
from regional_rates import parse_nh, parse_post, parse_suhyup, explicit_term
from mg_direct import parse_mg_public
import collect_rates as c

TODAY=date(2026,12,2)
DATE='기준일: 2026년 12월 1일'

class V20Tests(unittest.TestCase):
    def test_mirae_merged_numeric_headers(self):
        wb=Workbook();ws=wb.active;ws.title='원리금보장형 상품'
        ws.append(['금리 적용기간 : 2026.12.01 ~ 2026.12.31'])
        ws.append(['은행·우체국·한국증권금융 예금'])
        ws.append(['순위','금리(연,세전,%)',None,'제공\n기관(4)','예금자\n보호여부'])
        ws.merge_cells('B3:C3');ws.merge_cells('D3:D4');ws.merge_cells('E3:E4')
        ws['B4']=6;ws['B4'].number_format='0"개월"';ws['C4']='１년'
        ws.append([1,.034,4.12,'모의은행','O']);ws['B5'].number_format='0.00%'
        ws.append(['원리금비보장 펀드상품']);ws.append([2,4.5,5.6,'모의펀드','X'])
        buf=io.BytesIO();wb.save(buf)
        rows=parse_mirae_xlsx(buf.getvalue(),'2026-12','https://example.com/mock.xlsx')
        self.assertEqual([(r['term'],r['rate']) for r in rows],[(6,3.4),(12,4.12)])
        with self.assertRaises(PensionError):parse_mirae_xlsx(buf.getvalue(),'2026-11','https://example.com/mock.xlsx')
    def test_mirae_split_header(self):
        wb=Workbook();ws=wb.active;ws.title='원리금보장형 상품'
        ws.append(['금리 적용기간: 2026.12.01 ~ 12.31']);ws.append(['은행·우체국 예금'])
        ws.append(['제공','금리(%)','금리(%)']);ws.append(['기관','6개월','1년']);ws.append(['모의은행',3.1,3.5])
        b=io.BytesIO();wb.save(b)
        rows=parse_mirae_xlsx(b.getvalue(),'2026-12','https://example.com/mock.xlsx')
        self.assertEqual([r['rate'] for r in rows],[3.1,3.5])
    def test_latest_notice_missing_attachment(self):
        html='<h1>퇴직연금</h1><table><tr><td>[2026년 11월] 상품제안서</td><td><a href="/bbs/download?attachmentId=1">DC/IRP.xlsx</a></td></tr><tr><td>[2026년 12월] 상품 제안서</td></tr></table>'
        self.assertEqual(c.check_mirae(html),('2026-12',None))
    def test_nh_side_by_side(self):
        html=DATE+'<table><tr><th colspan="2">구분</th><th>금리</th><th colspan="2">구분</th><th>금리</th></tr><tr><td>정기예탁금</td><td>12개월 이상</td><td>3.21</td><td>정기적금</td><td>1년</td><td>3.9</td></tr></table>'
        rows=parse_nh(html,'모의농협','모의지역','https://example.com',TODAY)
        self.assertEqual([(r['kind'],r['term'],r['base'],r['max']) for r in rows],[('deposit',12,3.21,None),('saving',12,3.9,None)])
        self.assertEqual(parse_nh(html.replace('12월 1일','8월 1일'),'모의농협','지역','https://example.com',TODAY)[0]['month'],'2026-08-01')
        with self.assertRaises(SourceError):parse_nh(html.replace('12월 1일','12월 3일'),'모의농협','지역','https://example.com',TODAY)
    def test_post_personal_only(self):
        html='<p>조회시간: 2026년 12월 2일</p><h3>정기예금</h3><table><tr><th>구분</th><th>가입기간</th><th>기본이율(%)</th></tr><tr><td>개인</td><td>12개월</td><td>3.2</td></tr><tr><td>법인</td><td>12개월</td><td>9.9</td></tr><tr><td>개인 월이자지급</td><td>12개월</td><td>5.5</td></tr></table>'
        self.assertEqual([(r['term'],r['base']) for r in parse_post(html,today=TODAY)],[(12,3.2)])
        self.assertEqual(parse_post(html.replace('12월 2일','12월 1일'),today=TODAY)[0]['month'],'2026-12-01')
        with self.assertRaises(SourceError):parse_post(html.replace('12월 2일','12월 3일'),today=TODAY)
    def test_mg_qualified_table(self):
        html='<h1>모의새마을금고</h1>'+DATE+'<table><tr><th>상품명</th><th>가입기간</th><th>기본금리(%)</th></tr><tr><td>정기예탁금</td><td>12개월</td><td>3.3</td></tr></table>'
        url='https://www.kfcc.co.kr/map/main.do'
        self.assertEqual(parse_mg_public(html,'모의새마을금고','서울 중구',url,TODAY)[0]['base'],3.3)
        with self.assertRaises(SourceError):parse_mg_public(html,'다른새마을금고','서울 중구',url,TODAY)
        with self.assertRaises(SourceError):parse_mg_public(html,'모의새마을금고','서울 중구','https://example.com',TODAY)
    def test_suhyup_stale_and_variable(self):
        html='<table><tr><th>상품명</th><th>가입기간</th><th>금리</th><th>기준일</th><th>비고</th></tr><tr><td>정기예탁금</td><td>1년</td><td>3.5</td><td>2026.12.01</td><td></td></tr><tr><td>정기적금</td><td>1년</td><td>9.9</td><td>2026.12.01</td><td>변동금리</td></tr></table>'
        self.assertEqual([(r['term'],r['base']) for r in parse_suhyup(html,today=TODAY)],[(12,3.5)])
        self.assertEqual(parse_suhyup(html.replace('2026.12.01','2025.06.04'),today=TODAY)[0]['month'],'2025-06-04')
        with self.assertRaises(SourceError):parse_suhyup(html.replace('2026.12.01','2026.12.03'),today=TODAY)
    def test_term_conservative(self):
        for term in ['12개월 미만','1개월 이내','100만원','12개월 회전','매월','3일 이상']:
            self.assertIsNone(explicit_term(term),term)
        self.assertEqual(explicit_term('1년 이상~2년 미만'),12)
    def test_partial_collection_preserves_other_sources(self):
        old={'sources':{'woori':{'rows':[{'id':'old'}],'last_success':'old-date','status':'ok'}}}
        with tempfile.TemporaryDirectory() as d:
            dest=Path(d)/'rates.json';dest.write_text(json.dumps(old))
            with patch.object(c,'OUTPUT',dest),patch.dict('os.environ',{'RATEPICK_SOURCES':'forest'}),patch.object(c,'download',side_effect=AssertionError('unselected source called')):
                result=c.collect()
            self.assertEqual(result['sources']['woori'],old['sources']['woori'])
            self.assertEqual(set(result['sources']),{'woori','forest'})
            self.assertEqual(result['sources']['forest']['status'],'pending')
