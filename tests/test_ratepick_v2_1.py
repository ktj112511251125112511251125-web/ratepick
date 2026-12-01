import io, json, tempfile, unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch
from openpyxl import Workbook
from mg_direct import parse_mg_public, _verify_directory, fetch_registered_mg
from cooperative import SourceError
from pension import parse_mirae_xlsx, PensionError
from regional_rates import disclosure_dates
import collect_rates as c

TODAY=date(2026,12,2)
URL='https://www.kfcc.co.kr/map/goods_19.do?OPEN_TRMID=0208&gubuncode=13'
# Reproduce the official public header/date/rate format, not actual rates.
MG='<h3>거치식예탁금 기본이율</h3><p>조회기준일(2026/12/01), 세금공제전, 연이율</p><table><tr><th>상품명</th><th>계약기간</th><th>월지급식 기본이율</th><th>만기지급식 기본이율</th></tr><tr><td>정기예탁금</td><td>12개월 이상</td><td>연2.1%</td><td>연3.2%</td></tr></table><table><tr><th>예치기간</th><th>중도해지이율</th><th>최저이율</th></tr><tr><td>12개월 이상</td><td>0.5%</td><td>0.1%</td></tr></table>'
class V21Tests(unittest.TestCase):
    def test_mg_official_shape(self):
        rows=parse_mg_public(MG,'신당1.2.3동','서울 중구',URL,TODAY,verified_code='0208')
        self.assertEqual([(r['base'],r['term'],r['kind']) for r in rows],[(3.2,12,'deposit')])
        self.assertIsNone(rows[0]['max'])
        self.assertEqual(rows[0]['branch'],'0208')
        self.assertEqual(rows[0]['month'],'2026-12-01')
    def test_wrong_code_stale_date(self):
        with self.assertRaises(SourceError):parse_mg_public(MG,'신당1.2.3동','서울 중구',URL,TODAY,verified_code='0209')
        self.assertEqual(parse_mg_public(MG.replace('2026/12/01','2026/10/01'),'신당1.2.3동','서울 중구',URL,TODAY,verified_code='0208')[0]['month'],'2026-10-01')
        with self.assertRaises(SourceError):parse_mg_public(MG.replace('2026/12/01','2026/12/03'),'신당1.2.3동','서울 중구',URL,TODAY,verified_code='0208')
    def test_directory_code(self):
        html='<table><tr><td>신당1.2.3동 (본점)<input type="hidden" value="0208"></td></tr></table>'
        self.assertTrue(_verify_directory(html,'0208','신당1.2.3동'))
        self.assertFalse(_verify_directory(html,'0209','신당1.2.3동'))
    def test_registered_path(self):
        # Mock transport only. No network or example data written to site.
        def get(url):
            if '/map/list.do?' in url:return '<table><tr><td>0208 신당1.2.3동 본점</td></tr></table>',url
            return MG,url
        with patch('mg_direct.MG_REGISTRY',(('0208','신당1.2.3동','서울 중구'),)),patch('mg_direct.time.sleep'),patch('mg_direct.datetime') as clock:
            clock.now.return_value.date.return_value=TODAY
            rows,message=fetch_registered_mg(get=get)
        self.assertEqual(len(rows),1);self.assertIn('전국 전체 아님',message)
    def test_mirae_second_header_line(self):
        wb=Workbook();ws=wb.active;ws.title='원리금보장형 상품'
        ws.append(['금리 적용기간 : 2026.12.01 ~ 2026.12.31']);ws.append(['은행·우체국·한국증권금융 예금'])
        ws.append(['순위','6개월','1년물',None]);ws.append([None,'금리(%)','금리(%)','상품제공회사'])
        ws.append([1,3.1,3.2,'모의은행']);b=io.BytesIO();wb.save(b)
        rows=parse_mirae_xlsx(b.getvalue(),'2026-12','https://example.com/mock.xlsx')
        self.assertEqual([(r['term'],r['rate']) for r in rows],[(6,3.1),(12,3.2)])
    def test_old_notice_failure_is_not_current(self):
        before={'sources':{'mirae':{'rows':[{'valid_to':'2000-01-31','rate':3.0}],'last_success':None}}}
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'rates.json';path.write_text(json.dumps(before))
            with patch.object(c,'OUTPUT',path),patch.dict('os.environ',{'RATEPICK_SOURCES':'mirae'}),patch.object(c,'mirae_notice',return_value=('2000-01','https://example.com/mock.xlsx')),patch.object(c,'download',return_value=b''),patch.object(c,'parse_mirae_xlsx',side_effect=PensionError('test')):
                result=c.collect()['sources']['mirae']
        self.assertEqual(result['status'],'snapshot');self.assertIn('공시 미확인',result['message']);self.assertIn('조회/해석 실패',result['message']);self.assertIsNone(result['last_success'])
        self.assertEqual(result['rows'],before['sources']['mirae']['rows'])
if __name__=='__main__':unittest.main()
