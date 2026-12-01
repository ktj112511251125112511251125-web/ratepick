import io, json, tarfile, unittest
from datetime import date
from openpyxl import Workbook
from cooperative import parse_date, parse_mg_detail, read_mg_archive, parse_cu_total_labels, total_count, SourceError
from pension import mirae_periods, parse_mirae_xlsx

class FixTests(unittest.TestCase):
    def test_mg_date_formats(self):
        for s in ('2026.11.22.', '20261122', '2026년 11월 22일', '2026-11-22T00:00:00+09:00'):
            self.assertEqual(parse_date(s),date(2026,11,22))
        self.assertIsNone(parse_date('2026-02-30'))
    def test_mg_term_and_stale_diagnostics(self):
        doc={'id':'0101','bank':{'gmgoNm':'테스트'},'deferredDeposit':{'baseDate':'2026.11.22.','products':[{'title':'정기예탁금','entries':[{'duration':'12개월','rate':'3.9'}]}]}}
        self.assertEqual(parse_mg_detail(doc,date(2026,11,30))[0]['term'],12)
        doc['deferredDeposit']['baseDate']='2026.09.01.'
        b=io.BytesIO(); data=json.dumps(doc).encode()
        with tarfile.open(fileobj=b,mode='w:gz') as t:
            m=tarfile.TarInfo('repo/details/rate_0101.json');m.size=len(data);t.addfile(m,io.BytesIO(data))
        rows,message=read_mg_archive(b.getvalue(),date(2026,11,30))
        self.assertEqual(rows[0]['month'],'2026-09-01');self.assertIn('31일 경과',message)
    def test_cu_count(self):
        self.assertEqual(parse_cu_total_labels(['검색된 금융 상품은 총  1,234 건 입니다.']*2),1234)
        with self.assertRaises(SourceError):parse_cu_total_labels(['검색된 금융 상품은 총 건 입니다.'])
        with self.assertRaises(SourceError):parse_cu_total_labels(['검색된 금융 상품은 총 10건','검색된 금융 상품은 총 20건'])
    def test_mirae_abbreviated_period(self):
        self.assertEqual(mirae_periods('금리 적용기간 : 2026.11.1~11.30'),{('2026-11-01','2026-11-30')})
        self.assertEqual(mirae_periods('적용기간 : 2026.11.1~30'),{('2026-11-01','2026-11-30')})
        self.assertEqual(mirae_periods('심의일 : 2026.11.1~11.30'),set())
    def test_mirae_row_header(self):
        wb=Workbook(); ws=wb.active; ws.title='원리금보장형 상품'; ws.append(['금리 적용기간 : 2026.11.1~11.30']);ws.append(['순위','금리(%) (세전, 연)¹)','상품종류²)','만기','예금자 보호여부³)','제공기관⁴)','제공기관 신용등급']);ws.append([1,4.3,'파생결합사채','1년','X','모의증권','AA']); b=io.BytesIO();wb.save(b)
        r=parse_mirae_xlsx(b.getvalue(),'2026-11','https://example.com/test.xlsx');self.assertEqual(len(r),1);self.assertEqual(r[0]['rate'],4.3);self.assertEqual(r[0]['provider'],'미래에셋증권')
if __name__=='__main__':unittest.main()
