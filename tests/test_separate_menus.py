"""Navigation contract: separate DC, IRP and DB routes."""
import unittest
from pathlib import Path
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
        self.assertTrue(doc.select_one('script[src="./products.js"]'))
if __name__=='__main__':unittest.main()
