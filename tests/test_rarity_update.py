import json
import sqlite3
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from app.seed import BUNDLE_DIR, install_bundled_data
from test_seed import fresh_database

class RarityUpdateTests(unittest.TestCase):
    def test_coverage_and_correction_consistency(self):
        items=json.loads((BUNDLE_DIR/'catalog.json').read_text())['items']
        critters={(i['category'],i['name']):i['metadata'] for i in items if i['category'] in ('fish','bugs','deepsea')}
        patches=json.loads((BUNDLE_DIR/'rarity-corrections.json').read_text())['patches']
        self.assertEqual(Counter(k[0] for k in critters),{'fish':80,'bugs':80,'deepsea':40})
        self.assertEqual(len(patches),200)
        self.assertEqual({(p['category'],p['name']) for p in patches},set(critters))
        for patch in patches:
            metadata=critters[patch['category'],patch['name']]
            self.assertIn(metadata['rarity'],('Common','Uncommon','Rare'))
            self.assertEqual(set(patch['metadata']),{'rarity','rarity_source'})
            self.assertEqual(patch['metadata'],{k:metadata[k] for k in patch['metadata']})
            self.assertTrue(metadata['rarity_source'].startswith('https://animalcrossingworld.com/'))

    def test_existing_installation_upgrade(self):
        with tempfile.TemporaryDirectory() as directory:
            path=str(Path(directory)/'tracker.sqlite3')
            fresh_database(Path(path))
            install_bundled_data(path,directory)
            with sqlite3.connect(path) as db:
                db.execute('DELETE FROM catalog_corrections WHERE version=3')
                uid=1
                key=('deepsea','Sea Pig')
                db.execute('INSERT INTO owned_items VALUES(?,?,?)',(uid,*key))
                db.execute('UPDATE catalog_images SET path=? WHERE category=? AND name=?',('custom/sea-pig.png',*key))
                metadata=json.loads(db.execute('SELECT metadata FROM catalog_items WHERE category=? AND name=?',key).fetchone()[0]);metadata['rarity']='Unknown';metadata['custom_note']='keep me'
                db.execute('UPDATE catalog_items SET metadata=?,price=1234 WHERE category=? AND name=?',(json.dumps(metadata),*key))
            install_bundled_data(path,directory)
            install_bundled_data(path,directory)
            with sqlite3.connect(path) as db:
                raw,price=db.execute('SELECT metadata,price FROM catalog_items WHERE category=? AND name=?',key).fetchone()
                metadata=json.loads(raw)
                self.assertEqual(metadata['rarity'],'Rare');self.assertEqual(metadata['custom_note'],'keep me');self.assertEqual(price,1234)
                self.assertEqual(db.execute('SELECT COUNT(*) FROM owned_items WHERE user_id=? AND category=? AND name=?',(uid,*key)).fetchone()[0],1)
                self.assertEqual(db.execute('SELECT path FROM catalog_images WHERE category=? AND name=?',key).fetchone()[0],'custom/sea-pig.png')
                self.assertEqual(db.execute('SELECT COUNT(*) FROM catalog_corrections WHERE version=3').fetchone()[0],1)
