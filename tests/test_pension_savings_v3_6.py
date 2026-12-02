import unittest
from datetime import date
import pension_savings as p

TODAY=date(2026,12,3)
BASE={'company':'Test institution','product':'Test product','sells':'Y','avgTotalEarRate':2.49,'avgFeeRate':0.5,'earnRate3':2.73,'earnRate5':2.12,'earnRate7':1.68}

class ReportFieldsTests(unittest.TestCase):
    def normalize(self, rows):
        return p.normalize('performance',3,rows,TODAY,year=2026,quarter=3)

    def test_real_field_pattern_from_diagnostic(self):
        r=self.normalize([dict(BASE,earnRate10=1.59)])[0]
        self.assertIsNone(r['return_1y'])
        self.assertEqual(r['return_10y'],1.59)
        self.assertEqual(r['historical_return'],2.49)
        self.assertIsNone(r['declared_rate'])

    def test_zero_negative_and_missing_are_distinct(self):
        for v in (0,-1.25):
            r=self.normalize([dict(BASE,earnRate10=v)])[0]
            self.assertEqual(r['return_10y'],v)
        for v in (None,'','—',True,float('nan')):
            self.assertNotIn('return_10y',self.normalize([dict(BASE,earnRate10=v)])[0])

    def test_future_one_year_values_are_preserved(self):
        r=self.normalize([dict(BASE,earnRate1=0,earnRate10=5)])[0]
        self.assertEqual(r['return_1y'],0)
        self.assertEqual(r['return_10y'],5)

    def test_sparse_record_not_deleted_or_fabricated(self):
        r=self.normalize([{'company':'Test institution','product':'Sparse product','reserve':123}])[0]
        self.assertEqual(r['sales_status'],'미확인')
        self.assertIsNone(r['historical_return'])
        self.assertNotIn('return_10y',r)

    def test_same_name_variants_not_merged(self):
        rows=self.normalize([dict(BASE,earnRate10=1.59),dict(BASE,earnRate10=2.4),dict(BASE,earnRate10=1.59)])
        self.assertEqual(len(rows),2)
        self.assertEqual({r['return_10y'] for r in rows},{1.59,2.4})
