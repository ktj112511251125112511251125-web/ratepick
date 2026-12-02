import json
import unittest
from datetime import date
from urllib.error import URLError
from urllib.parse import parse_qs,urlsplit
from unittest.mock import Mock
import probe_fss_pension_api as p

KEY='1234567890abcdef1234567890abcdef'
TODAY=date(2026,12,2)

class TestProbe(unittest.TestCase):
    def test_parameters(self):
        q=parse_qs(urlsplit(p.request_url(KEY,1,'2026/11')).query)
        self.assertEqual(q,{'key':[KEY],'areaCode':['1'],'sysType':['2'],'reportDate':['2026/11']})
        self.assertEqual(parse_qs(urlsplit(p.request_url(KEY,1,'2026/11',1)).query)['productType'],['1'])
    def test_months(self):
        self.assertEqual(p.months(TODAY),['2026/12','2026/11'])
        self.assertEqual(p.months(date(2027,1,1)),['2027/01','2026/12'])
    def test_no_key_or_wrong_length(self):
        f=Mock();p.probe('','FSS_API_KEY',TODAY,f);p.probe('short','FSS_API_KEY',TODAY,f)
        f.assert_not_called()
    def test_auth_stop(self):
        for code in p.STOP_CODES:
            f=Mock(return_value={'code':code,'message':KEY})
            r=p.probe(KEY,'FSS_API_KEY',TODAY,f)
            self.assertEqual(f.call_count,1);self.assertNotIn(KEY,json.dumps(r))
    def test_all_sectors_and_months(self):
        f=Mock(return_value={'code':'001'})
        r=p.probe(KEY,'FSS_API_KEY',TODAY,f)
        self.assertEqual(f.call_count,10);self.assertEqual(len(r['attempts']),10)
        self.assertEqual({a['areaCode'] for a in r['attempts']},{1,2,3,4,5})
    def test_parameter_retry(self):
        f=Mock(side_effect=[{'code':'700'},{'code':'001'}]+[{'code':'001'}]*9)
        r=p.probe(KEY,'FSS_API_KEY',TODAY,f)
        self.assertEqual(f.call_args_list[1].args,(KEY,1,'2026/12',1));self.assertEqual(len(r['attempts']),11)
    def test_network_error_redaction(self):
        f=Mock(side_effect=URLError('secret '+KEY));r=p.probe(KEY,'FSS_API_KEY',TODAY,f)
        self.assertEqual(f.call_count,2);self.assertNotIn(KEY,json.dumps(r))
    def test_response_schema(self):
        row={'company':'AA Bank','product':'test','contractRate':3.15,'contractTerm':12,'salesCompany':'Broker B','apiKey':KEY}
        a=p.analyze({'code':'000','count':1,'list':[row]})
        self.assertEqual(a['received_count'],1);self.assertTrue(a['count_matches']);self.assertEqual(a['candidate_sales_fields'],['salesCompany'])
        self.assertNotIn('apiKey',a['row_fields']);self.assertNotIn(KEY,json.dumps(a));self.assertEqual(a['records'][0]['company'],'AA Bank')
        self.assertNotIn('provider',a['records'][0])
    def test_count_mismatch_and_empty(self):
        self.assertFalse(p.analyze({'code':'000','count':2,'list':[{}]})['count_matches'])
        self.assertEqual(p.analyze({'code':'000','count':0,'list':[]})['status'],'success code but empty list')
    def test_redact_value(self):
        f=Mock(return_value={'code':'000','count':1,'list':[{'company':KEY,'product':'a','contractRate':3.1}]})
        r=p.probe(KEY,'FSS_API_KEY',TODAY,f)
        self.assertNotIn(KEY,json.dumps(r))
    def test_no_redirect(self):
        self.assertIsNone(p.NoRedirect().redirect_request(None,None,302,'','', 'https://example.com'))

if __name__=='__main__': unittest.main()
