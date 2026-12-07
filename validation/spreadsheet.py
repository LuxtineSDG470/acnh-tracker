import json, sqlite3, tempfile, unittest, hashlib
from pathlib import Path
from app import spreadsheet as sheet
from app.catalog import CATEGORIES, EXPANDED
from app.seed import install_bundled_data
from .support import fresh_database, ITEM_COUNT

class SpreadsheetTests(unittest.TestCase):
    def test_manifest_and_reconciliation(self):
        data=json.loads((sheet.BUNDLE/'spreadsheet-catalog.json').read_text())
        artwork=sheet.index()
        self.assertEqual(len(artwork['urls']),35102)
        self.assertEqual(sum('position' in r for r in data['records']),5609)
        self.assertEqual(len(data['unmatched']),3)
        self.assertEqual(len({(r['category'],r['name']) for r in data['records']}),len(data['records']))
        for asset,url in artwork['urls'].items(): self.assertEqual(hashlib.sha256(url.encode()).hexdigest(),asset)
        for category,items in artwork['items'].items():
            self.assertIn(category,CATEGORIES)
            for variants in items.values():
                self.assertTrue(all(e['asset'] in artwork['urls'] for e in variants))
    def test_upgrade_preserves_existing_progress_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'db.sqlite3'; fresh_database(path)
            install_bundled_data(str(path),tmp)
            with sqlite3.connect(path) as db:
                db.execute("INSERT INTO owned_items VALUES(1,'fish','Anchovy')")
            self.assertEqual(sheet.install(path),7177)
            self.assertEqual(sheet.install(path),0)
            with sqlite3.connect(path) as db:
                self.assertEqual(db.execute('SELECT COUNT(*) FROM catalog_items').fetchone()[0],ITEM_COUNT+5609)
                self.assertEqual(db.execute('SELECT * FROM owned_items').fetchall(),[(1,'fish','Anchovy')])
                self.assertEqual(db.execute("SELECT COUNT(*) FROM catalog_items WHERE category='garden'").fetchone()[0],89)
                meta=json.loads(db.execute("SELECT metadata FROM catalog_items WHERE category='fish' AND name='Anchovy'").fetchone()[0])
                self.assertEqual(meta['catches'],0);self.assertIn('spreadsheet_id',meta)
    def test_artwork_preference_and_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            entries=sheet.variants('fish','Anchovy'); chosen=next(e for e in entries if e['style']=='critterpedia')['asset']
            self.assertIsNone(sheet.preferred(tmp,'fish','Anchovy','critterpedia',True))
            target=Path(tmp)/'spreadsheet-artwork'/chosen[:2]/(chosen+'.png');target.parent.mkdir(parents=True);target.write_bytes(b'test')
            self.assertEqual(sheet.preferred(tmp,'fish','Anchovy','critterpedia',True),chosen)
            self.assertIsNone(sheet.preferred(tmp,'fish','Anchovy','original',True))
            self.assertEqual(sheet.preferred(tmp,'fish','Anchovy','original',False),chosen)
            self.assertEqual(sheet.preferences('{"fish":"inventory"}')['fish'],'inventory')
            self.assertEqual(sheet.preferences('{"fish":"fake"}')['fish'],'original')
