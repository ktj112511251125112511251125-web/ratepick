import io, unittest
from unittest.mock import patch
from openpyxl import Workbook
from pension import parse_dc_html, parse_mirae_xlsx, fetch_html_rates, PensionError, KIS, SAMSUNG, WOORI

HEADER='<tr><th rowspan="2">상품명</th><th rowspan="2">만기</th><th colspan="3">적용금리</th></tr><tr><th>DB</th><th>DC</th><th>IRP</th></tr>'
TABLE='<table>'+HEADER+'<tr><td rowspan="2">한국투자증권 RP</td><td>1년</td><td>9.90</td><td>4.35</td><td>4.99</td></tr><tr><td>2년</td><td>4.99</td><td></td><td>5.11</td></tr></table>'
PERIOD='금리 적용일자 : 2026-12-01 ~ 2026-12-31'
class PensionTests(unittest.TestCase):
    def test_woori_approval_not_period(self):
        rows=parse_dc_html('심의필(2026.11.25~2026.12.31) 금리적용기간 : 2026. 12. 01. ~ 2026. 12. 31. '+TABLE,'woori',WOORI)
        self.assertEqual(len(rows),1);self.assertEqual(rows[0]['valid_from'],'2026-12-01');self.assertEqual(rows[0]['rate'],4.35);self.assertEqual(rows[0]['provider'],'우리은행')
    def test_kis_two_tables(self):
        html='<h3>자사제공상품 ['+PERIOD+']</h3>'+TABLE+'<h4>타사제공상품 ['+PERIOD+']</h4>'+TABLE.replace('한국투자증권 RP','기업은행 정기예금')
        rows=parse_dc_html(html,'kis',KIS);self.assertEqual(len(rows),2);self.assertEqual(rows[0]['type'],'RP');self.assertEqual(rows[1]['type'],'은행·기타 예금');self.assertTrue(all(r['provider']=='한국투자증권' for r in rows))
    def test_samsung_explicit_only(self):
        html=PERIOD+TABLE.replace('<th>DC</th>','<th>DB</th>')
        with self.assertRaises(PensionError):parse_dc_html(html,'samsung',SAMSUNG)
        self.assertEqual(parse_dc_html(PERIOD+TABLE,'samsung',SAMSUNG)[0]['provider'],'삼성증권')
    def test_samsung_matrix(self):
        html=PERIOD+'<h3>DC/IRP 예금 금리</h3><table><tr><th>은행명</th><th>6개월</th><th>1년</th></tr><tr><td>모의은행</td><td>3.0</td><td>4.0</td></tr></table>'
        self.assertEqual([r['rate'] for r in parse_dc_html(html,'samsung',SAMSUNG)],[3,4])
        with self.assertRaises(PensionError):parse_dc_html(html.replace('DC/IRP','IRP'),'samsung',SAMSUNG)
    def test_date_absent_rejected(self):
        with self.assertRaises(PensionError):parse_dc_html(TABLE,'kis',KIS)
        with self.assertRaises(PensionError):parse_dc_html('심의필(2026.11.25~2026.12.31) '+TABLE,'woori',WOORI)
    def test_browser_fallback(self):
        with patch('pension.browser_html',return_value=[PERIOD+TABLE]):
            rows=fetch_html_rates('woori',lambda _:b'<html></html>')
        self.assertEqual(len(rows),1)
    def test_workbook_matrix(self):
        wb=Workbook();ws=wb.active;ws.title='원리금보장형 상품';ws.append(['금리적용기간 : 2026.12.01 ~ 2026.12.31']);ws.append(['은행·우체국·한국증권금융 예금']);ws.append(['순위','3개월','1년','예금자 보호여부','제공기관','제공기관 신용등급']);ws.append([1,.032,4.1,'O','모의은행','AA+']);ws['B4'].number_format='0.00%';ws.append(['파생결합사채(ELB/DLB)']);ws.append(['순위','3개월','1년','예금자 보호여부','제공기관','제공기관 신용등급']);ws.append([1,None,4.6,'X','모의증권','AA']);b=io.BytesIO();wb.save(b)
        rows=parse_mirae_xlsx(b.getvalue(),'2026-12','https://example.com/test.xlsx');self.assertEqual([(x['term'],x['rate']) for x in rows],[(3,3.2),(12,4.1),(12,4.6)]);self.assertEqual(rows[2]['protect'],'비보호');self.assertEqual(rows[2]['type'],'ELB/DLB')
        with self.assertRaises(PensionError):parse_mirae_xlsx(b.getvalue(),'2026-11','https://example.com/test.xlsx')
if __name__=='__main__':unittest.main()
