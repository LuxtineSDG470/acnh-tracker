"""Regression checks for additive cosmetic collection history."""
import sqlite3
import unittest
from unittest.mock import patch
from app import variations as v
from app.collection_history import now_ms

class VariationTests(unittest.TestCase):
    def setUp(self):
        v.options.cache_clear()
        self.addCleanup(v.options.cache_clear)
        self.db=sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.executescript("""PRAGMA foreign_keys=ON;
            CREATE TABLE users(id INTEGER PRIMARY KEY);
            INSERT INTO users VALUES(1),(2);
            CREATE TABLE owned_items(user_id INTEGER,category TEXT,name TEXT);
            INSERT INTO owned_items VALUES(1,'gyroid','Aluminoid');"""+v.SCHEMA)
        self.category,self.name='gyroid','Aluminoid'
        self.key=v.options(self.category,self.name)[0][0]

    def test_manifest_counts_and_image_styles_not_collectibles(self):
        counts={}
        for category in v.CATEGORIES:
            for name in v.sheet.index()['items'][category]:
                options=v.options(category,name)
                if options: counts[category]=counts.get(category,0)+len(options)
        self.assertEqual(sum(counts.values()),22204)
        self.assertEqual(len(counts),6)
        self.assertEqual(v.options('fish','Anchovy'),())
        self.assertEqual(v.options('art','Academic painting'),())

    def test_group_styles_by_label_and_stable_ids(self):
        v.options.cache_clear()
        entries=[{'style':'item','variant':'Blue','asset':'a'},
                 {'style':'storage','variant':'Blue','asset':'b'},
                 {'style':'item','variant':'Red','asset':'c'}]
        with patch.object(v.sheet,'variants',return_value=entries):
            choices=v.options('furniture','Example')
        self.assertEqual(len(choices),2)
        self.assertEqual(choices[0][0],v.variant_id('furniture','Example','Blue'))
        self.assertEqual(len(choices[0][2]),2)

    def test_history_isolated_and_base_ownership_unchanged(self):
        stamp=now_ms()-1000
        v.set_owned(self.db,1,self.category,self.name,self.key,True,stamp)
        v.set_owned(self.db,1,self.category,self.name,self.key,True,stamp+1)
        self.assertEqual(v.export_history(self.db,1)[0]['changed_at'],stamp)
        self.assertEqual(v.export_history(self.db,2),[])
        self.assertEqual(self.db.execute('SELECT * FROM owned_items').fetchall(),[(1,'gyroid','Aluminoid')])
        v.set_owned(self.db,1,self.category,self.name,self.key,False,stamp+2)
        self.assertEqual(v.export_history(self.db,1)[0]['owned'],0)

    def test_import_old_export_preserves_history_and_newer_changes_win(self):
        stamp=now_ms()-1000
        v.set_owned(self.db,1,self.category,self.name,self.key,True,stamp)
        original=v.export_history(self.db,1)
        v.set_owned(self.db,1,self.category,self.name,self.key,False,stamp+1)
        v.import_history(self.db,1,None,replace=True)
        v.import_history(self.db,1,v.parse_history(original))
        self.assertEqual(v.export_history(self.db,1)[0]['owned'],0)
        v.import_history(self.db,2,v.parse_history(original),replace=True)
        self.assertEqual(v.export_history(self.db,2),original)
        v.import_history(self.db,1,{},replace=True)
        self.assertEqual(v.export_history(self.db,1),[])
        self.assertEqual(v.export_history(self.db,2),original)

    def test_reject_unknown_and_invalid_history(self):
        with self.assertRaises(ValueError):
            v.set_owned(self.db,1,self.category,self.name,'0'*64,True)
        with self.assertRaises(ValueError):
            v.parse_history([{'category':'gyroid','name':self.name,'variant_id':self.key,
                              'owned':True,'changed_at':now_ms()}])
        self.assertEqual(v.export_history(self.db,1),[])

    def test_category_summary_and_filters_ignore_unknown_history(self):
        self.db.execute('CREATE TABLE catalog_items(category TEXT,name TEXT)')
        self.db.execute("INSERT INTO catalog_items VALUES('gyroid','Aluminoid')")
        v.set_owned(self.db,1,self.category,self.name,self.key,True)
        self.db.execute('INSERT INTO variation_history VALUES(?,?,?,?,?,?)',
                        (1,self.category,self.name,'0'*64,1,now_ms()))
        p=v.progress(self.db,1,'gyroid')
        self.assertEqual(p[self.name]['owned'],1)
        self.assertEqual(v.totals(p)['total'],len(v.options(self.category,self.name)))
        self.assertEqual(v.totals(v.progress(self.db,2,'gyroid'))['owned'],0)
        self.assertTrue(v.matches(p[self.name],'missing'))
        self.assertFalse(v.matches(p[self.name],'complete'))
        self.assertFalse(v.matches(None,'missing'))
        self.assertTrue(v.matches(None,'all'))
