import json
import socket
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch
from urllib.error import URLError, HTTPError
from check_public_access import same_public_domain, safe_error, table_evidence, check, error_evidence
from verified_seed import seed_rows
import collect_rates as c
from cooperative import SourceError

class V25Tests(unittest.TestCase):
    def test_post_seed(self):
        rows=seed_rows('post',date(2026,12,2))
        self.assertEqual(len(rows),17)
        self.assertEqual({r['month'] for r in rows},{'2026-11-23'})
        self.assertEqual({r['kind'] for r in rows},{'deposit','saving'})
        self.assertTrue(all(r['manual_snapshot'] and r['max'] is None for r in rows))
        self.assertEqual(seed_rows('post',date(2026,11,22)),[])
    def test_post_fallback_no_fake_success(self):
        old={'sources':{'mirae':{'rows':[{'id':'old'}],'last_success':'prior'}}}
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'rates.json';p.write_text(json.dumps(old))
            with patch.object(c,'OUTPUT',p),patch.dict('os.environ',{'RATEPICK_SOURCES':'post'}),patch.object(c,'fetch_post',side_effect=SourceError('offline')),patch.object(c,'datetime') as dt:
                dt.now.return_value.date.return_value=date(2026,12,2);dt.now.return_value.isoformat.return_value='2026-12-02T09:16:00+09:00'
                result=c.collect()['sources']
            self.assertEqual(result['mirae'],old['sources']['mirae']);self.assertEqual(result['post']['status'],'snapshot');self.assertIsNone(result['post']['last_success']);self.assertEqual(len(result['post']['rows']),17)
    def test_post_partial_keeps_other_products(self):
        old=seed_rows('post',date(2026,12,2));new=dict(old[0],month='2026-12-02',manual_snapshot=False,base=3.2)
        rows,n=c.merge_regional_snapshots([new],old)
        self.assertEqual(len(rows),15);self.assertEqual(n,14);self.assertIn(new,rows)
    def test_domains(self):
        self.assertTrue(same_public_domain('https://epostbank.go.kr/a','https://www.epostbank.go.kr/b'))
        self.assertFalse(same_public_domain('https://epostbank.go.kr/a','https://example.com/b'))
        self.assertFalse(same_public_domain('https://epostbank.go.kr/a','http://epostbank.go.kr/b'))
    def test_errors(self):
        self.assertEqual(safe_error(URLError(socket.gaierror(-2,'hidden'))),'DNS')
        self.assertEqual(safe_error(HTTPError('https://x/?secret=a',400,'bad',None,None)),'HTTP 400')
        self.assertEqual(safe_error(Exception('Page.goto: net::ERR_CONNECTION_TIMED_OUT at https://x/?secret=a')),'ERR_CONNECTION_TIMED_OUT')
    def test_safe_error_evidence(self):
        out=error_evidence('<title>Bad Request</title><p>Request Rejected. token=PRIVATE</p>')
        self.assertEqual(out,['Bad Request','Request Rejected']);self.assertNotIn('PRIVATE',str(out))
    def test_safe_table_evidence(self):
        data='<h3>금리 안내</h3><input value="PRIVATE"><script>SECRET</script><table><tr><th colspan="2">금리</th></tr><tr><td>12개월</td><td>3.15</td></tr></table>'
        out=table_evidence(data);self.assertEqual(out['rate_tables'][0]['rows'][0][0]['colspan'],'2')
        self.assertNotIn('PRIVATE',json.dumps(out));self.assertNotIn('SECRET',json.dumps(out))
    def test_check_writes_diagnostic_only(self):
        with tempfile.TemporaryDirectory() as d,patch('check_public_access.inspect_http',return_value={'method':'http','status':400}):
            result=check('mg',d,False);self.assertEqual(len(result),3);self.assertTrue((Path(d)/'mg-access.json').exists())
            self.assertEqual(list(Path(d).iterdir()),[Path(d)/'mg-access.json'])
