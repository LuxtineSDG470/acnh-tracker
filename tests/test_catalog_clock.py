"""Regression coverage for the audited metadata and device-time scheduling."""
import json
import sqlite3
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from app.display import catch_schedule, currently_catchable
from app.seed import BUNDLE_DIR, install_bundled_data
from test_seed import fresh_database

class CatalogClockTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.items = {(i['category'], i['name']): i for i in json.loads((BUNDLE_DIR/'catalog.json').read_text())['items']}

    def test_all_critter_requirements_and_schedules(self):
        for (category, name), item in self.items.items():
            if category not in ('fish','bugs','deepsea'): continue
            with self.subTest(category=category, name=name):
                m = item['metadata']
                self.assertIn(m['catches'], (0,5,20,40,50,80,100))
                self.assertEqual(m['months']['south'], m['months']['north'][6:] + m['months']['north'][:6])
                for hemisphere in ('north','south'):
                    schedule = catch_schedule(m, hemisphere)
                    self.assertEqual(len(schedule), 12)
                    self.assertEqual([bool(w) for w in schedule], [c=='1' for c in m['months'][hemisphere]])
                    for windows in schedule:
                        self.assertTrue(all(0 <= start < end <= 1440 for start,end in windows))
        self.assertEqual(self.items['fish','Coelacanth']['metadata']['catches'],100)
        self.assertEqual(self.items['fish','Great white shark']['metadata']['catches'],50)
        self.assertEqual(self.items['bugs','Golden stag']['metadata']['catches'],100)
        self.assertEqual(self.items['deepsea','Red King Crab']['metadata']['catches'],80)

    def test_seasonal_hours_both_hemispheres_and_boundaries(self):
        for name in ('Char','Cherry salmon'):
            m = self.items['fish',name]['metadata']
            for hemisphere,fall,spring in [('north',10,4),('south',4,10)]:
                self.assertTrue(currently_catchable(m,hemisphere,datetime(2026,fall,15,12)))
                self.assertFalse(currently_catchable(m,hemisphere,datetime(2026,spring,15,9)))
                self.assertTrue(currently_catchable(m,hemisphere,datetime(2026,spring,15,8,59)))
                self.assertTrue(currently_catchable(m,hemisphere,datetime(2026,spring,15,16)))
        zone=ZoneInfo('America/Chicago')
        self.assertEqual(datetime(2026,1,1,tzinfo=zone).utcoffset().total_seconds(),-21600)
        self.assertEqual(datetime(2026,7,1,tzinfo=zone).utcoffset().total_seconds(),-18000)

    def test_existing_database_corrected_once_preserves_ownership_and_custom_data(self):
        with tempfile.TemporaryDirectory() as temp:
            db=Path(temp)/'db.sqlite3';fresh_database(db)
            with sqlite3.connect(db) as con:
                con.execute('INSERT INTO catalog_items VALUES(?,?,?,?,?)',('fish','Barreleye',1,777,json.dumps({'custom':'keep','catches':1})))
                con.execute('INSERT INTO owned_items VALUES(?,?,?)',(1,'fish','Barreleye'))
            install_bundled_data(str(db),temp)
            with sqlite3.connect(db) as con:
                price,raw=con.execute("SELECT price,metadata FROM catalog_items WHERE name='Barreleye'").fetchone()
                self.assertEqual(price,777);metadata=json.loads(raw)
                self.assertEqual(metadata['custom'],'keep');self.assertEqual(metadata['catches'],100)
                self.assertEqual(metadata['rarity'],'Rare');self.assertIn('rarity_source',metadata)
                self.assertEqual(con.execute('SELECT COUNT(*) FROM owned_items').fetchone()[0],1)
                con.execute("UPDATE catalog_items SET metadata=? WHERE name='Barreleye'",(json.dumps({'catches':99}),))
            install_bundled_data(str(db),temp)
            with sqlite3.connect(db) as con:
                self.assertEqual(json.loads(con.execute("SELECT metadata FROM catalog_items WHERE name='Barreleye'").fetchone()[0])['catches'],99)

    def test_no_empty_diy_material_lists(self):
        for (c,n),i in self.items.items():
            if c=='diy':
                self.assertTrue(i['metadata']['materials'],n)
                self.assertTrue(all(m['quantity']>0 for m in i['metadata']['materials']),n)
