"""Regression tests reconstructed from the real public-table diagnostics (2026-12-02)."""
import html
import json
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import Mock, patch
from regional_rates import parse_nh, parse_post, fetch_nh, fetch_post, _post_browser_rows, POST
from cooperative import SourceError

TODAY=date(2026,12,2)
FIXTURES=Path(__file__).resolve().parent/'fixtures'

def fixture(source):
    f=json.loads((FIXTURES/(source+'_access_20261202.json')).read_text(encoding='utf-8'))
    out=['<p>'+html.escape(x)+'</p>' for x in f['date_evidence']]
    for table in f['rate_tables']:
        out.extend(['<h3>'+html.escape(table['heading'])+'</h3>','<table><caption>'+html.escape(table['caption'])+'</caption>'])
        for tr in table['rows']:
            out.append('<tr>'+''.join('<td rowspan="'+html.escape(c['rowspan'])+'" colspan="'+html.escape(c['colspan'])+'">'+html.escape(c['text'])+'</td>' for c in tr)+'</tr>')
        out.append('</table>')
    return ''.join(out),f['url']

class V26Tests(unittest.TestCase):
    def test_real_nh_disclosure(self):
        content,url=fixture('nh')
        rows=parse_nh(content,'구미농협','경북 구미',url,TODAY)
        self.assertEqual(len(rows),15)
        self.assertEqual({r['month'] for r in rows},{'2026-12-01'})
        self.assertEqual({r['kind'] for r in rows},{'deposit','saving'})
        self.assertEqual({(r['kind'],r['base']) for r in rows if r['term']==12},{('deposit',3.55),('saving',3.65),('saving',3.35)})
        self.assertTrue(all(r['max'] is None for r in rows))
    def test_real_post_disclosure(self):
        content,url=fixture('post')
        rows=parse_post(content,url,TODAY)
        self.assertEqual(len(rows),27)
        self.assertEqual({r['month'] for r in rows},{'2026-12-02'})
        self.assertEqual({r['kind'] for r in rows},{'deposit'})
        self.assertIn(('시니어 싱글벙글 정기예금',12,3.15),[(r['name'],r['term'],r['base']) for r in rows])
        self.assertTrue(all(r['max'] is None and '원문 조회일' in r['notes'] for r in rows))
    def test_post_real_browser_parser(self):
        content,url=fixture('post')
        page=Mock();page.url=url;page.goto.return_value.status=200;page.content.return_value=content
        with patch('regional_rates.datetime') as clock:
            clock.now.return_value.date.return_value=TODAY
            rows=_post_browser_rows(page,url)
        self.assertEqual(len(rows),27);page.goto.assert_called_once()
    def test_post_browser_denied(self):
        page=Mock();page.goto.return_value.status=400
        with self.assertRaisesRegex(SourceError,'HTTP 400'):_post_browser_rows(page,POST)
        page.content.assert_not_called()
    def test_post_browser_unexpected_host(self):
        page=Mock();page.goto.return_value.status=200;page.url='https://example.com/'
        with self.assertRaises(SourceError):_post_browser_rows(page,POST)
        page.content.assert_not_called()
    def test_partial_nh_does_not_fail_on_other_branches(self):
        content,url=fixture('nh')
        def downloader(u):
            if u==url:return content
            raise OSError('offline')
        with patch('regional_rates.datetime') as clock:
            clock.now.return_value.date.return_value=TODAY
            rows,message=fetch_nh(downloader)
        self.assertEqual(len(rows),15);self.assertIn('4개 조합 중 1개 조회',message)
    def test_post_missing_date_is_not_guessed(self):
        content,url=fixture('post')
        content=content.replace('조회시간:2026년12월02일','날짜미확인:2026년12월02일')
        with self.assertRaises(SourceError):parse_post(content,url,TODAY)
