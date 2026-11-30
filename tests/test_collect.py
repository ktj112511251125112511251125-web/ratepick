import unittest
from collect_rates import parse_woori,check_mirae,term_months
from fss import normalize

class ParserTest(unittest.TestCase):
    def test_woori(self):
        sample='''금리적용기간 : 2026.12.01 ~ 2026.12.31
        <table><tr><th rowspan="2">구분</th><th rowspan="2">상품종류</th><th rowspan="2">상품명</th><th rowspan="2">약관</th><th rowspan="2">상품설명서</th><th rowspan="2">만기</th><th colspan="3">예정적용금리</th></tr>
        <tr><th>DB</th><th>DC</th><th>IRP</th></tr>
        <tr><td rowspan="3">자사</td><td rowspan="3">은행 정기예금</td><td rowspan="3">퇴직연금 정기예금</td><td rowspan="3">다운로드</td><td rowspan="3">다운로드</td><td>3개월</td><td>4.00</td><td>3.10</td><td>3.10</td></tr>
        <tr><td>1년</td><td>3.75</td><td>3.70</td><td>3.80</td></tr>
        <tr><td>2년</td><td>4.99</td><td>-</td><td>4.99</td></tr></table>'''
        r=parse_woori(sample);self.assertEqual([(p['term'],p['rate']) for p in r],[(3,3.10),(12,3.70)])
        self.assertEqual(r[1]['valid_from'],'2026-12-01');self.assertEqual(r[1]['issuer'],'퇴직연금 정기예금')
        self.assertIsNone(term_months('3개월이상~6개월미만'));self.assertEqual(term_months('1년 6개월'),18)
    def test_no_date(self):
        with self.assertRaises(ValueError):parse_woori('<table></table>')
    def test_mirae_board(self):
        s='<table><tr><td>[2026년 11월] 퇴직연금 상품제안서(DB/DC/IRP)</td><td><a href="/bbs/board/message/file.do?attachmentId=123">26년11월_상품제안서_퇴직연금(DCIRP).xlsx</a></td></tr></table>'
        self.assertEqual(check_mirae(s)[0],'2026-11');self.assertIn('attachmentId=123',check_mirae(s)[1])
    def test_fss(self):
        b=[{'fin_co_no':'1','fin_prdt_cd':'2','kor_co_nm':'테스트은행','fin_prdt_nm':'테스트예금'}];o=[{'fin_co_no':'1','fin_prdt_cd':'2','save_trm':'12','intr_rate':3.0,'intr_rate2':3.2,'dcls_month':'202611'}]
        r=normalize(b,o,'deposit','bank');self.assertEqual(r[0]['base'],3.0);self.assertEqual(r[0]['max'],3.2)

if __name__=='__main__':unittest.main()
