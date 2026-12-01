import io, json, tarfile, unittest
from datetime import date
from cooperative import parse_mg_detail, read_mg_archive, parse_cu_page, SourceError

class CooperativeTests(unittest.TestCase):
    def mg_doc(self, d='2026/11/22'):
        return {'id':'0101','bank':{'gmgoCd':'0101','gmgoNm':'모의금고','r1':'서울','r2':'종로구'},
            'deferredDeposit':{'baseDate':d,'products':[{'title':'정기예탁금','entries':[{'duration':12,'rate':'3.9'},{'duration':6,'rate':'0.00'},{'duration':0,'rate':'2.0'}]}]},
            'installmentDeposit':{'baseDate':d,'products':[{'title':'MG더뱅킹정기적금','entries':[{'duration':12,'rate':'4.1'}]},{'title':'자유적립적금','entries':[{'duration':12,'rate':'3.5'}]}]}}
    def test_mg_details(self):
        rows=parse_mg_detail(self.mg_doc(),date(2026,11,30));self.assertEqual(len(rows),3)
        self.assertEqual(rows[0]['base'],3.9);self.assertIsNone(rows[0]['max']);self.assertEqual(rows[0]['region'],'서울 종로구')
        self.assertEqual(rows[1]['savingType'],'정액적립식');self.assertEqual(rows[2]['savingType'],'자유적립식');self.assertEqual(rows[0]['month'],'2026-11-22')
    def test_mg_stale(self):
        rows=parse_mg_detail(self.mg_doc('2026/09/01'),date(2026,11,30))
        self.assertEqual(len(rows),3);self.assertEqual(rows[0]['month'],'2026-09-01')
        self.assertEqual(parse_mg_detail(self.mg_doc('2026/12/01'),date(2026,11,30)),[])
    def test_mg_archive(self):
        buf=io.BytesIO();payload=json.dumps(self.mg_doc()).encode()
        with tarfile.open(fileobj=buf,mode='w:gz') as t:
            info=tarfile.TarInfo('repo/details/rate_0101.json');info.size=len(payload);t.addfile(info,io.BytesIO(payload))
        rows,msg=read_mg_archive(buf.getvalue(),date(2026,11,30));self.assertEqual(len(rows),3);self.assertIn('유효 자료 1개',msg)
    def test_cu_table(self):
        sample='''<table><thead><tr><th>조합명</th><th>상품명</th><th>적립방식</th><th>기본금리</th><th>최고 우대금리</th><th>이자계산방식</th><th>금융상품 문의</th><th>상세정보</th></tr></thead><tbody>
        <tr><td>모의신협</td><td>정기적금(비대면)</td><td>정액적립식</td><td>3.5%</td><td>4.5%</td><td>단리</td><td>전화</td><td>보기</td></tr>
        <tr><td>모의신협</td><td>자유적금</td><td>자유적립식</td><td>3.0</td><td>3.2</td><td>복리</td><td>전화</td><td>보기</td></tr>
        <tr><td>모의신협</td><td>오류행</td><td>정액적립식</td><td>4</td><td>3</td><td>단리</td><td>전화</td><td>보기</td></tr></tbody></table>'''
        rows,n,bad=parse_cu_page(sample,'saving',12);self.assertEqual((len(rows),n,bad),(2,3,1));self.assertEqual(rows[0]['max'],4.5);self.assertTrue(rows[0]['online']);self.assertEqual(rows[0]['amount_basis'],10_000_000);self.assertTrue(rows[1]['compound']);self.assertEqual(rows[1]['savingType'],'자유적립식')
    def test_cu_wrong_table(self):
        with self.assertRaises(SourceError):parse_cu_page('<table><tr><td>광고</td></tr></table>','deposit',12)
if __name__=='__main__':unittest.main()
