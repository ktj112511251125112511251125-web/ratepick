import copy
import unittest
from cooperative import verify_cu_summary, SourceError, parse_cu_page
from collect_rates import check_mirae, MIRAE

CAPTION='저축금액, 저축 예정기간, 지역선택, 하위지역선택, 검색조합명, 가입방식, 페이지별 리스트로 나눈 검색 정보 표'
DEPOSIT={'caption':CAPTION,'head':['검색 정보','저축금액\t저축 예정기간\t지역선택\t하위지역선택\t검색조합명\t가입방식\t페이지별 리스트'],'firstRows':['10,000,000\t12개월\t전체\t전체\t\t전체\t50']}
SAVING={'caption':CAPTION,'head':['검색 정보','적립방식\t'+DEPOSIT['head'][1]],'firstRows':['전체\t'+DEPOSIT['firstRows'][0]]}

class LogRegressionTests(unittest.TestCase):
    def test_cu_logged_deposit_summary(self):
        self.assertEqual(verify_cu_summary([DEPOSIT],'deposit'),50)
    def test_cu_logged_saving_summary(self):
        self.assertEqual(verify_cu_summary([SAVING],'saving'),50)
    def test_cu_wrong_amount_period_or_region_rejected(self):
        for old,new in [('10,000,000','1,000,000'),('12개월','6개월'),('전체','부산')]:
            t=copy.deepcopy(DEPOSIT); t['firstRows'][0]=t['firstRows'][0].replace(old,new,1)
            with self.assertRaises(SourceError):verify_cu_summary([t],'deposit')
    def test_cu_saving_wrong_accumulation_type(self):
        t=copy.deepcopy(SAVING);t['firstRows'][0]=t['firstRows'][0].replace('전체','정액적립식',1)
        with self.assertRaises(SourceError):verify_cu_summary([t],'saving')
    def test_cu_log_product_headers(self):
        html='<table><thead><tr><th>조합명</th><th>상품명</th><th>적립방식</th><th>기본금리</th><th>최고 우대금리</th><th>이자계산방식</th><th>금융상품 문의</th><th>상세정보</th></tr></thead><tbody><tr><td>(주)오리온</td><td>유니온자유적립적금(비대면)</td><td>자유적립식</td><td>1.40%</td><td>1.40%</td><td>단리</td><td>오리온신용협동조합</td><td>상세</td></tr></tbody></table>'
        rows,count,bad=parse_cu_page(html,'saving',12)
        self.assertEqual((count,bad,len(rows)),(1,0,1));self.assertEqual(rows[0]['base'],1.4)
    def test_mirae_korean_encodings(self):
        # Synthetic markup using the same Korean title and attachment pattern.
        html='<html><head><title>퇴직연금 상품 제안서</title></head><body><table><tr><td>[2026년 11월] 퇴직연금 상품제안서(DB/DC/IRP)</td><td><a href="/bbs/board/message/file.do?attachmentId=123">26년11월_상품제안서_퇴직연금(DCIRP).xlsx(5.46M)</a></td></tr></table></body></html>'
        for enc in ['utf-8','cp949','euc-kr']:
            self.assertEqual(check_mirae(html.encode(enc)),('2026-11','https://securities.miraeasset.com/bbs/board/message/file.do?attachmentId=123'))
    def test_mirae_invalid_page(self):
        with self.assertRaises(ValueError):check_mirae(b'<html>unavailable</html>')

if __name__=='__main__':unittest.main()
