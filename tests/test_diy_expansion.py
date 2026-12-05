"""Offline fixture tests of the maintainer-only DIY catalog expansion."""
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
import zipfile
from app.seed import BUNDLE_DIR, IMAGE_PACK, inspect_bundled_data, install_bundled_data
from scripts.expand_diy import expand, key, normalize_recipe
from test_seed import fresh_database


def recipe(name, rid, category='Housewares'):
    return {'name':name,'internalId':rid,'category':category,
            'source':['Villagers'],'sourceNotes':['Learn from a crafting villager'],
            'recipesToUnlock':10,'seasonEvent':None,'versionAdded':'2.0.0',
            'materials':{'wood':3},'sell':200,
            'image':f'https://acnhcdn.com/latest/DIYRecipeIcon/test{rid}.png'}


class ExpansionTests(unittest.TestCase):
    def test_normalization_preserves_existing_fence_key_and_distinguishes_recipe_price(self):
        self.assertEqual(key('Spooky fence x10'),key('spooky fence'))
        self.assertEqual(key('Tree’s bounty arch'),key("tree's bounty arch"))
        _,meta,_=normalize_recipe(recipe('fish-and-chips',99,'Savory'))
        self.assertEqual(meta['type'],'savory')
        self.assertEqual(meta['recipe_card_sell_price'],200)
        self.assertEqual(meta['recipes_to_unlock'],10)
        self.assertEqual(meta['materials'],[{'name':'Wood','quantity':3}])

    def test_bundle_upgrade_keeps_names_checkmarks_and_custom_art(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);base=root/'base';base.mkdir();target=root/'output'
            item={'category':'diy','name':'Spooky fence x10','position':1,'price':1234,
                  'metadata':{'type':'other','materials':[{'name':'Stone','quantity':1}],'sources':[]}}
            other={'category':'diy','name':'Flimsy axe','position':2,'price':200,
                   'metadata':{'type':'tool','materials':[{'name':'Wood','quantity':1}],'sources':[]}}
            (base/'catalog.json').write_text(json.dumps({'format_version':1,'items':[item,other],
                'image_mappings':[['diy','Flimsy axe','recipe/Flimsy-axe.png']]}))
            with zipfile.ZipFile(BUNDLE_DIR/IMAGE_PACK) as source:
                png=source.read('recipe/Flimsy-axe.png')
            with zipfile.ZipFile(base/IMAGE_PACK,'w') as pack:
                pack.writestr('recipe/Flimsy-axe.png',png)
            db=root/'tracker.sqlite3';fresh_database(db)
            install_bundled_data(str(db),str(root),base)
            with sqlite3.connect(db) as con:
                con.execute("INSERT INTO owned_items VALUES (1,'diy','Spooky fence x10')")
                con.execute("UPDATE catalog_images SET path='custom/axe.png' WHERE name='Flimsy axe'")
            requests=[]
            def fake_art(url):
                requests.append(url)
                return png  # fixture only; never used for production artwork
            raw=json.dumps([recipe('spooky fence',1,'Other'),recipe('flimsy axe',2,'Tools'),recipe('fish-and-chips',3,'Savory')]).encode()
            report=expand(base,raw,target,min_recipes=3,fetch_artwork=fake_art,workers=1)
            self.assertEqual(report['new_recipes'],1)
            self.assertEqual(report['new_artwork'],2)
            self.assertEqual(report['unmapped_legacy_recipes'],[])
            self.assertEqual(len(requests),2)
            self.assertEqual(len(inspect_bundled_data(target)[0]),3)
            install_bundled_data(str(db),str(root),target)
            with sqlite3.connect(db) as con:
                self.assertEqual(con.execute("SELECT name FROM owned_items").fetchone()[0],'Spooky fence x10')
                price,metadata=con.execute("SELECT price,metadata FROM catalog_items WHERE name='Spooky fence x10'").fetchone()
                self.assertEqual(price,1234)
                self.assertEqual(json.loads(metadata)['recipes_to_unlock'],10)
                self.assertIsNone(con.execute("SELECT price FROM catalog_items WHERE name='Fish-and-chips'").fetchone()[0])
                self.assertEqual(con.execute("SELECT path FROM catalog_images WHERE name='Flimsy axe'").fetchone()[0],'custom/axe.png')
                self.assertEqual(con.execute("SELECT path FROM catalog_images WHERE name='Spooky fence x10'").fetchone()[0],'recipe/source-1.png')
            install_bundled_data(str(db),str(root),target)
            with sqlite3.connect(db) as con:
                self.assertEqual(con.execute('SELECT count(*) FROM catalog_corrections WHERE version=2').fetchone()[0],1)
                self.assertEqual(con.execute('SELECT count(*) FROM catalog_items').fetchone()[0],3)

    def test_rejects_duplicate_or_short_source(self):
        with tempfile.TemporaryDirectory() as temp:
            target=Path(temp)/'out'
            with self.assertRaisesRegex(ValueError,'Expected at least'):
                expand(BUNDLE_DIR,b'[]',target)
            row=recipe('test',1)
            with self.assertRaisesRegex(ValueError,'Duplicate source'):
                expand(BUNDLE_DIR,json.dumps([row,row]).encode(),target,min_recipes=2)
            self.assertFalse(target.exists())

    def test_smoke_label_matches_template(self):
        root=Path(__file__).resolve().parents[1]
        workflow=(root/'.github/workflows/docker-publish.yml').read_text()
        template=(root/'app/templates/collection.html').read_text()
        self.assertIn('Available year-round',template)
        self.assertIn("b'Available year-round'",workflow)
        self.assertNotIn("b'Always Available'",workflow)

if __name__=='__main__':
    unittest.main()
