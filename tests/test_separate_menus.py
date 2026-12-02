"""Navigation contract: separate DC, IRP and DB routes."""
import unittest
from pathlib import Path
from urllib.parse import urlsplit
from bs4 import BeautifulSoup
ROOT=Path(__file__).resolve().parents[1]/'site'
class SeparateMenus(unittest.TestCase):
    def test_home_independent_links(self):
        doc=BeautifulSoup((ROOT/'index.html').read_text(),'html.parser')
        nav=doc.select_one('aside nav')
        self.assertIn('DC형 퇴직연금',nav.select_one('button[data-view="dc"]').get_text())
        for k,label in [('irp','IRP형 퇴직연금'),('db','DB형 퇴직연금'),('annuity','연금저축')]:
            self.assertEqual(len(nav.select(f'a[href="./products.html?view={k}"]')),1)
            self.assertIn(label,nav.select_one(f'a[href="./products.html?view={k}"]').get_text())
    def test_additional_page_links_back_to_dc(self):
        doc=BeautifulSoup((ROOT/'products.html').read_text(),'html.parser')
        nav=doc.select_one('aside nav')
        self.assertTrue(nav.select_one('a[href="./index.html?view=dc"]'))
        for k in ('irp','db','annuity','mortgage','jeonse','credit'):
            self.assertTrue(nav.select_one(f'a[data-view="{k}"][href="?view={k}"]'))
        # A cache-busting query is valid. Verify the actual local script path,
        # not its full URL, and require the referenced file to exist.
        scripts = [urlsplit(tag['src']) for tag in doc.select('script[src]')]
        matches = [u for u in scripts if not u.scheme and not u.netloc
                   and u.path == './products.js' and not u.fragment]
        self.assertEqual(len(matches), 1)
        self.assertTrue((ROOT / matches[0].path).is_file())
if __name__=='__main__':unittest.main()
