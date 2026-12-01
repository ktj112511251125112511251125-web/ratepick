import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
import fss
import collect_rates as c

class CollectorTest(unittest.TestCase):
    def test_fss_pagination(self):
        def response(req, timeout):
            q=parse_qs(urlsplit(req.full_url).query)
            page=int(q['pageNo'][0]); self.assertEqual(q['auth'],['dummy']); self.assertEqual(q['topFinGrpNo'],['020000'])
            payload={'result':{'err_cd':'000','max_page_no':2,'baseList':[{'fin_co_no':'1','fin_prdt_cd':str(page),'kor_co_nm':'Test bank','fin_prdt_nm':f'Product {page}'}],'optionList':[{'fin_co_no':'1','fin_prdt_cd':str(page),'save_trm':'12','intr_rate':3.0,'intr_rate2':3.2}]}}
            return io.BytesIO(json.dumps(payload).encode())
        with patch('fss.urlopen',side_effect=response) as call:
            rows=fss.fetch_group('deposit','bank','dummy')
        self.assertEqual(call.call_count,2); self.assertEqual(len(rows),2)
    def test_missing_key_and_preserve_previous_data(self):
        with tempfile.TemporaryDirectory() as d:
            dest=Path(d)/'rates.json'
            old={'sources':{'woori':{'rows':[{'id':'old','rate':3.5}],'last_success':'old-date'}}}
            dest.write_text(json.dumps(old),encoding='utf-8')
            with patch.object(c,'OUTPUT',dest), patch.dict('os.environ',{'FSS_API_KEY':''}), patch.object(c,'download',side_effect=OSError('offline')), patch('pension.browser_html',side_effect=OSError('offline')), patch.object(c,'fetch_mg',side_effect=OSError('offline')), patch.object(c,'inspect_public_map',side_effect=OSError('offline')), patch.object(c,'fetch_nh',side_effect=OSError('offline')), patch.object(c,'fetch_post',side_effect=OSError('offline')), patch.object(c,'fetch_suhyup',side_effect=OSError('offline')), patch.object(c,'get_cu_rows',side_effect=OSError('offline')):
                result=c.collect()
            self.assertEqual(result['sources']['fss-bank-deposit']['status'],'needs_key')
            self.assertEqual(result['sources']['woori']['status'],'error')
            self.assertEqual(result['sources']['woori']['rows'],old['sources']['woori']['rows'])
            self.assertEqual(result['sources']['woori']['last_success'],'old-date')
            self.assertEqual(json.loads(dest.read_text(encoding='utf-8')),result)
    def test_no_secret_in_error(self):
        with tempfile.TemporaryDirectory() as d:
            dest=Path(d)/'rates.json'
            with patch.object(c,'OUTPUT',dest), patch.dict('os.environ',{'FSS_API_KEY':'DUMMY_SECRET'}), patch.object(c,'fetch_group',side_effect=RuntimeError('DUMMY_SECRET')), patch.object(c,'download',side_effect=OSError('offline')), patch('pension.browser_html',side_effect=OSError('offline')), patch.object(c,'fetch_mg',side_effect=OSError('offline')), patch.object(c,'inspect_public_map',side_effect=OSError('offline')), patch.object(c,'fetch_nh',side_effect=OSError('offline')), patch.object(c,'fetch_post',side_effect=OSError('offline')), patch.object(c,'fetch_suhyup',side_effect=OSError('offline')), patch.object(c,'get_cu_rows',side_effect=OSError('offline')):
                result=c.collect()
            self.assertEqual(result['sources']['fss-bank-deposit']['status'],'error')
            self.assertNotIn('DUMMY_SECRET',dest.read_text(encoding='utf-8'))

if __name__=='__main__':unittest.main()
