"""Regression tests for the actual expanded production catalog and safe upgrade."""
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from contextlib import closing
from app.seed import BUNDLE_DIR, install_bundled_data, inspect_bundled_data
from test_seed import fresh_database


class IntegratedDIYTests(unittest.TestCase):
    def test_full_recipe_catalog_has_artwork_and_metadata(self):
        manifest = json.loads((BUNDLE_DIR/'catalog.json').read_text())
        recipes = [i for i in manifest['items'] if i['category']=='diy']
        mappings = {(c,n) for c,n,p in manifest['image_mappings']}
        self.assertEqual(len(recipes), 924)
        self.assertEqual(len({i['metadata']['recipe_id'] for i in recipes}), 924)
        self.assertEqual(len(manifest['items']), 1240)
        self.assertEqual(len(mappings), 1240)
        self.assertEqual(sum(i['metadata']['type'] in ('savory','sweet') for i in recipes), 141)
        self.assertFalse(set(manifest['retired_diy_recipes']) & {i['name'] for i in recipes})
        for i in recipes:
            with self.subTest(name=i['name']):
                self.assertIn(('diy',i['name']), mappings)
                self.assertTrue(i['metadata']['sources'])
                self.assertTrue(i['metadata']['materials'])
                self.assertTrue(all(m['quantity']>0 for m in i['metadata']['materials']))
        self.assertEqual(len(inspect_bundled_data()[2]),1276)

    def test_retired_legacy_rows_do_not_count_but_checkmarks_survive(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp)/'db.sqlite3'
            fresh_database(db)
            with closing(sqlite3.connect(db)) as con, con:
                for n in ('Spooky wall','Spooky flooring','Spooky rug','Flimsy axe'):
                    con.execute('INSERT INTO catalog_items VALUES(?,?,?,?,?)',('diy',n,1,100,'{}'))
                    con.execute('INSERT INTO owned_items VALUES(?,?,?)',(1,'diy',n))
                con.execute("INSERT INTO catalog_images VALUES('diy','Spooky rug','custom/rug.png')")
                con.execute("INSERT INTO catalog_images VALUES('diy','Flimsy axe','custom/axe.png')")
            result = install_bundled_data(str(db),tmp)
            self.assertEqual(result['catalog_total'],1240)
            self.assertEqual(result['catalog_added'],1239)
            with closing(sqlite3.connect(db)) as con, con:
                self.assertEqual(con.execute("SELECT count(*) FROM catalog_items WHERE category='diy'").fetchone()[0],924)
                self.assertEqual(con.execute('SELECT count(*) FROM owned_items').fetchone()[0],4)
                self.assertEqual(con.execute('SELECT count(*) FROM owned_items o JOIN catalog_items c ON o.name=c.name AND o.category=c.category').fetchone()[0],1)
                self.assertEqual(con.execute("SELECT path FROM catalog_images WHERE name='Spooky rug'").fetchone()[0],'custom/rug.png')
                self.assertEqual(con.execute("SELECT path FROM catalog_images WHERE name='Flimsy axe'").fetchone()[0],'custom/axe.png')
                self.assertTrue(json.loads(con.execute("SELECT metadata FROM catalog_items WHERE name='Flimsy axe'").fetchone()[0])['materials'])
            self.assertEqual(install_bundled_data(str(db),tmp)['catalog_added'],0)
