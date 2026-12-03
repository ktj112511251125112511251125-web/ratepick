"""Protection view integration: preserve original pages and navigation paths."""
import unittest
from pathlib import Path
from urllib.parse import urlsplit
from bs4 import BeautifulSoup
ROOT=Path(__file__).resolve().parents[1]/'site'

class ProtectionView(unittest.TestCase):
    def test_shared_assets_precede_page_scripts(self):
        for page in ('index.html','products.html'):
            doc=BeautifulSoup((ROOT/page).read_text(),'html.parser')
            scripts=doc.select('script')
            self.assertTrue(scripts)
            self.assertEqual(urlsplit(scripts[0]['src']).path,'./protection.js')
            self.assertTrue((ROOT/'protection.js').is_file())
            self.assertTrue((ROOT/'protection.css').is_file())
            self.assertTrue(any(urlsplit(x['href']).path=='./protection.css' for x in doc.select('link[href]')))
            ids=[x['id'] for x in doc.select('[id]')]
            self.assertEqual(len(ids),len(set(ids)))
    def test_filters_and_table_columns(self):
        doc=BeautifulSoup((ROOT/'index.html').read_text(),'html.parser')
        for key in ('regularProtection','dcProtected'):
            self.assertIsNotNone(doc.select_one('select#'+key))
        for row in ('rows','dcRows'):
            table=doc.select_one('#'+row).find_parent('table')
            self.assertIn('예금자보호',[x.get_text() for x in table.select('thead th')])
        self.assertIsNotNone(doc.select_one('input#dcExclude'))
        extra=BeautifulSoup((ROOT/'products.html').read_text(),'html.parser')
        self.assertIsNotNone(extra.select_one('select#extraProtection'))
        self.assertIsNotNone(extra.select_one('#extraProtectionGuide'))
