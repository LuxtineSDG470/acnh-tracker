"""Regression coverage: catalog."""
from __future__ import annotations

import io
import json
import sqlite3
import tempfile
import unittest
import zipfile
from app.catalog import CATEGORIES, EXPANDED, read_open_catalog
from app.seed import original_images, BUNDLE_DIR, IMAGE_PACK, inspect_bundled_data, install_bundled_data
from collections import Counter
from contextlib import closing
from pathlib import Path
from scripts.maintenance_source import key
from .support import ROOT, test_db, ASSET_COUNT, DIY_COUNT, ITEM_COUNT, LINK_COUNT, MANIFEST, fresh_database


# Catalog

class CatalogTests(unittest.TestCase):
    def test_current_catalog_categories(self):
        self.assertEqual(set(CATEGORIES)-EXPANDED, {'fish','bugs','deepsea','fossil','art','diy','garden','gyroid','music','miles'})

    def test_new_collection_requirements(self):
        for category, count in [('gyroid',36),('music',107),('miles',99)]:
            records = [i for i in MANIFEST['items'] if i['category']==category]
            self.assertEqual(len(records), count)
            self.assertEqual(len({i['name'] for i in records}), count)
            for item in records:
                self.assertTrue(item['metadata']['requirement'])
                self.assertNotIn('tiers', item['metadata'])
                self.assertNotIn('progress', item['metadata'])

    def test_complete_gyroid_and_music_artwork(self):
        expected = {(i['category'], i['name']) for i in MANIFEST['items']
                    if i['category'] in ('gyroid', 'music')}
        _, mappings, _ = inspect_bundled_data()
        actual = {(c, n) for c, n, _ in mappings if c in ('gyroid', 'music')}
        self.assertEqual(len(expected), 143)
        self.assertEqual(actual, expected)

    def test_shared_artwork_staging_rejects_collisions_and_invalid_output(self):
        from scripts.artwork_staging import load_manifest, write_artwork_bundle, exact_name_index
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            base=root/'base';base.mkdir()
            output=root/'output'
            item=next(i for i in MANIFEST['items'] if i['category']=='fish' and i['name']=='Anchovy')
            manifest={'format_version':1,'items':[item],
                      'image_mappings':[['fish','Anchovy','fish/Anchovy.png']]}
            (base/'catalog.json').write_text(json.dumps(manifest))
            with original_images(BUNDLE_DIR) as source:
                png=source.read('fish/Anchovy.png')
            with zipfile.ZipFile(base/IMAGE_PACK,'w') as pack:
                pack.writestr('fish/Anchovy.png',png)
            original=(base/IMAGE_PACK).read_bytes()
            with self.assertRaisesRegex(ValueError,'separate from input'):
                load_manifest(base,base)
            with self.assertRaisesRegex(ValueError,'separate from input'):
                write_artwork_bundle(base,base,manifest,{})
            with self.assertRaisesRegex(ValueError,'Duplicate artwork path'):
                write_artwork_bundle(base,output,manifest,{'fish/Anchovy.png':png})
            self.assertFalse((output/'catalog.json').exists())
            self.assertFalse((output/IMAGE_PACK).exists())
            write_artwork_bundle(base,output,manifest,{})
            prior=((output/'catalog.json').read_bytes(),(output/IMAGE_PACK).read_bytes())
            broken=dict(manifest,image_mappings=[['fish','Anchovy','fish/missing.png']])
            with self.assertRaisesRegex(ValueError,'missing from artwork pack'):
                write_artwork_bundle(base,output,broken,{})
            self.assertEqual(((output/'catalog.json').read_bytes(),(output/IMAGE_PACK).read_bytes()),prior)
            self.assertEqual((base/IMAGE_PACK).read_bytes(),original)
            self.assertEqual(list(output.glob('.artwork-stage-*')),[])
            with zipfile.ZipFile(output/IMAGE_PACK) as pack:
                self.assertEqual(pack.read('fish/Anchovy.png'),png)
            rows=[{'name':'Example'},{'name':'EXAMPLE'}]
            self.assertEqual(exact_name_index({'garden':rows})[('garden','example')],rows)
            with self.assertRaisesRegex(ValueError,'Invalid source catalog'):
                exact_name_index({'garden':{}})

    def test_new_artwork_preparation_uses_exact_matches(self):
        from scripts.prepare_collection_artwork import BREWSTOID_ICON, prepare
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base = root/'base'; base.mkdir()
            (base/'catalog.json').write_text(json.dumps(dict(MANIFEST, image_mappings=[m for m in MANIFEST['image_mappings'] if m[0] not in ('gyroid','music')])))
            with original_images(BUNDLE_DIR) as old, zipfile.ZipFile(base/IMAGE_PACK,'w') as out:
                png = old.read('fish/Anchovy.png')
                for entry in old.infolist():
                    if not entry.filename.startswith(('gyroid/','music/')):
                        out.writestr(entry,old.read(entry.filename))
            rows = {cat:[] for cat in ('gyroid','music')}
            for item in MANIFEST['items']:
                cat = item['category']
                if cat not in rows: continue
                row = {'name':item['metadata']['artwork_key']}
                if cat == 'music': row['albumImage'] = 'https://acnhcdn.com/example.png'
                elif item['name'] == 'Brewstoid': row['variations'] = []
                else: row['variations'] = [{'variantId':'0_0','image':'https://acnhcdn.com/example.png'}]
                rows[cat].append(row)
            requested = []
            def fetch(url):
                requested.append(url)
                return png
            result = prepare(base,root/'output',rows,fetch=fetch)
            self.assertEqual(requested.count(BREWSTOID_ICON), 1)
            self.assertEqual(result, {'mapped':{'gyroid':36,'music':107},'new_images':143,'missing':{}})

    def test_postcard_retrieval_preserves_existing_artwork(self):
        from scripts.prepare_miles_artwork import prepare, art_key
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            with original_images(BUNDLE_DIR) as pack:
                png=pack.read('fish/Anchovy.png')
            report=prepare(BUNDLE_DIR,root,{art_key('Angling for Perfection!'):{'id':'test'}},lambda _:png)
            prior=json.loads((BUNDLE_DIR/'miles-artwork-audit.json').read_text())
            existing='Angling for Perfection!' in prior['matches']
            self.assertEqual(report['completed_cards'],prior['completed_cards']+int(not existing))
            self.assertEqual(report['mapped'],len(prior['matches'])+int(not existing))
            with original_images(BUNDLE_DIR) as original, zipfile.ZipFile(root/IMAGE_PACK) as merged:
                for path in original.namelist():
                    self.assertEqual(original.read(path),merged.read(path))

    def test_completed_postcard_integration_is_retired_without_removing_provenance(self):
        # The one-time write workflow must not be reintroduced as a way to
        # activate an outdated capture artifact against the current catalog.
        self.assertFalse((ROOT/'.github/workflows/integrate-miles-postcards.yml').exists())
        self.assertFalse((ROOT/'scripts/import_miles_postcards.py').exists())
        audit=json.loads((BUNDLE_DIR/'miles-artwork-audit.json').read_text())
        self.assertEqual(audit['capture_artifact'],16179688486)
        self.assertEqual(audit['capture_commit'],'e31414ee0645cf490a3539b4054c31ed2d75ceed')
        self.assertEqual(audit['completed_cards'],84)
        self.assertEqual(len(audit['missing_full_postcards']),15)
        self.assertTrue((ROOT/'scripts/prepare_miles_artwork.py').is_file())
        self.assertTrue((ROOT/'scripts/package_artwork_groups.py').is_file())

    def test_capture_producer_writes_valid_json(self):
        from scripts.prepare_miles_artwork import browser_cards, CARD_TARGETS
        from unittest.mock import Mock
        ref=json.loads((BUNDLE_DIR/'miles-postcard-source.json').read_text())
        row=ref['reference_cards'][0]
        found={'candidates':[{'name':row['source_name'],'count':row['stamps'],'id':'test'}],'diagnostics':[]}
        page=Mock()
        page.evaluate.side_effect=lambda expr: found if expr==CARD_TARGETS else None
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'diagnostics.json'
            browser_cards(page,path)
            self.assertEqual(json.loads(path.read_text())['reference'],ref)
            self.assertTrue(path.read_bytes().endswith(b'\n'))

    def test_postcard_source_identity_and_stamp_count(self):
        from scripts.prepare_miles_artwork import match_source_cards, art_key
        ref=json.loads((BUNDLE_DIR/'miles-postcard-source.json').read_text())
        self.assertEqual(len(ref['reference_cards']),84)
        self.assertEqual(len(ref['remaining']),15)
        sheet=json.loads((BUNDLE_DIR/'spreadsheet-catalog.json').read_text())
        rows={r['name']:r['metadata'] for r in sheet['records'] if r['category']=='miles'}
        for row in ref['reference_cards']:
            self.assertEqual(rows[row['name']]['spreadsheet_id'],row['source_id'])
            self.assertEqual(len(rows[row['name']]['achievement_tiers']),row['stamps'])
        self.assertEqual(set(rows),{r['name'] for r in ref['reference_cards']}|set(ref['remaining']))
        row=next(r for r in ref['reference_cards'] if r['name']=='Pit-y Party')
        card={'name':row['source_name'],'count':row['stamps'],'id':'test'}
        self.assertEqual(match_source_cards({'candidates':[card]},ref),{art_key(row['name']):card})
        self.assertFalse(match_source_cards({'candidates':[dict(card,count=0)]},ref))

    def test_remaining_miles_screenshot_references_are_not_published_cards(self):
        from scripts.audit_miles_postcard_review import audit
        result=audit(BUNDLE_DIR)
        self.assertEqual(result['reference_count'],15)
        self.assertEqual(result['all_stamps_visible'],3)
        self.assertEqual(result['incomplete'],12)
        self.assertEqual(result['automatically_approved'],0)
        self.assertFalse(result['reuse_permission_verified'])
        self.assertEqual(len({r['source_id'] for r in result['records']}),15)
        self.assertEqual(result['missing_reviewed'],sum(r['still_missing'] for r in result['records']))
        self.assertEqual(result['published_full_cards']+result['missing_full_cards'],99)
        self.assertTrue(all(r['disposition']=='reference_only' for r in result['records']))

    def test_blank_miles_track_is_rejected(self):
        from PIL import Image
        from scripts.prepare_miles_artwork import blank_track, checked_card
        buf=io.BytesIO(); Image.new('RGBA',(128,64),'#ffffe9').save(buf,format='PNG')
        with self.assertRaises(ValueError): checked_card(buf.getvalue())
        self.assertTrue(blank_track('https://acmiles.com/static/media/awards-5-blank-connected.svg'))

    def test_miles_artwork_audit_matches_bundle(self):
        from PIL import Image
        from scripts.prepare_miles_artwork import checked_card
        report=json.loads((BUNDLE_DIR/'miles-artwork-audit.json').read_text())
        expected={i['name'] for i in MANIFEST['items'] if i['category']=='miles'}
        mappings={n:p for c,n,p in MANIFEST['image_mappings'] if c=='miles'}
        self.assertEqual(set(mappings),set(report['matches']))
        self.assertEqual(set(mappings)|set(report['missing']),expected)
        self.assertFalse(set(mappings)&set(report['missing']))
        with original_images(BUNDLE_DIR) as pack:
            for name,match in report['matches'].items():
                self.assertEqual(mappings[name],match['path'])
                data=pack.read(match['path'])
                with Image.open(io.BytesIO(data)) as image: image.load()
                if match['kind']=='completed_card': checked_card(data)

    def test_normalized_catalog_schema(self):
        raw = json.dumps({'items':[{'category':'fish','name':'Sample fish','price':100,
            'metadata':{'months':{'north':'1'*12,'south':'0'*12}}}]}).encode()
        rows = read_open_catalog(raw)
        self.assertEqual(rows[0][:4], ('fish','Sample fish',0,100))
        self.assertEqual(len(rows),1)

    def test_explicit_position(self):
        raw = json.dumps({'items':[{'category':'fish','name':'Test','position':17}]}).encode()
        self.assertEqual(read_open_catalog(raw)[0][2],17)

    def test_rejects_bad_category(self):
        with self.assertRaises(ValueError):
            read_open_catalog(b'{"items":[{"category":"unknown","name":"test"}]}')

    def test_rejects_malformed_metadata(self):
        with self.assertRaises(ValueError):
            read_open_catalog(b'{"items":[{"category":"fish","name":"X","metadata":[] }]}')

    def test_rejects_negative_position(self):
        with self.assertRaises(ValueError):
            read_open_catalog(b'{"items":[{"category":"fish","name":"X","position":-1}]}')


# Seed

class SeedTests(unittest.TestCase):
    def test_bundle_has_expected_catalog_and_usable_images(self):
        raw = (BUNDLE_DIR / 'catalog.json').read_bytes()
        data = json.loads(raw)
        records = read_open_catalog(raw)
        self.assertGreaterEqual(DIY_COUNT, 623)
        self.assertGreaterEqual(LINK_COUNT, 887)
        self.assertEqual(len(records), ITEM_COUNT)
        self.assertEqual(Counter(row[0] for row in records), {
            'fish': 80, 'bugs': 80, 'deepsea': 40, 'fossil': 73,
            'art': 43, 'diy': DIY_COUNT, 'garden':89, 'gyroid':36, 'music':107, 'miles':99,
        })
        self.assertEqual(len(data['image_mappings']), LINK_COUNT)
        self.assertTrue((BUNDLE_DIR / 'artwork-groups/manifest.json').is_file())
        items, links, paths = inspect_bundled_data()
        self.assertEqual(len(items), ITEM_COUNT)
        self.assertEqual(len(links), LINK_COUNT)
        self.assertEqual(len(paths), ASSET_COUNT)
        with original_images(BUNDLE_DIR) as images:
            self.assertEqual(len(images.namelist()), ASSET_COUNT)
            self.assertTrue(all(i.file_size > 0 for i in images.infolist()))
        self.assertFalse(list(BUNDLE_DIR.rglob('.env')))
        self.assertFalse(list(BUNDLE_DIR.rglob('*.ts')))
        self.assertFalse(list(BUNDLE_DIR.rglob('*.tsx')))
        self.assertTrue(all(p.is_relative_to(BUNDLE_DIR / "artwork-groups") for p in BUNDLE_DIR.rglob("*.zip")))

    def test_missing_artwork_has_specific_error_before_database_changes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            bundle = root / 'bundle'
            bundle.mkdir()
            (bundle / 'catalog.json').write_bytes((BUNDLE_DIR / 'catalog.json').read_bytes())
            with original_images(BUNDLE_DIR) as src, zipfile.ZipFile(bundle / IMAGE_PACK, 'w') as out:
                for name in src.namelist():
                    if name != 'fish/Anchovy.png':
                        out.writestr(name, src.read(name))
            database = root / 'test.sqlite3'
            fresh_database(database)
            with self.assertRaisesRegex(ValueError, 'fish/Anchovy.png'):
                install_bundled_data(str(database), str(root), bundle)
            with test_db(database) as con:
                self.assertEqual(con.execute('SELECT count(*) FROM catalog_items').fetchone()[0], 0)

    def test_new_and_existing_installations_preserve_user_data(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            database = root / 'tracker.sqlite3'
            fresh_database(database)
            initial = install_bundled_data(str(database), str(root))
            self.assertEqual(initial['catalog_total'], ITEM_COUNT)
            self.assertEqual(initial['catalog_added'], ITEM_COUNT)
            self.assertEqual(initial['images_copied'], ASSET_COUNT)
            self.assertEqual(initial['images_mapped'], LINK_COUNT)
            with test_db(database) as con:
                self.assertEqual(con.execute('SELECT COUNT(*) FROM catalog_images').fetchone()[0], LINK_COUNT)
                first = con.execute("SELECT name FROM catalog_items WHERE category='fish' LIMIT 1").fetchone()[0]
                con.execute('INSERT INTO owned_items VALUES(?,?,?)', (7, 'fish', first))
                con.execute("UPDATE catalog_items SET price=999999 WHERE category='fish' AND name=?", (first,))
                con.execute("UPDATE catalog_images SET path='custom/fish-custom.png' WHERE category='fish' AND name=?", (first,))
            # A user may also replace the content of an existing named asset.
            image = root / 'artwork' / 'fish' / 'Anchovy.png'
            self.assertTrue(image.exists())
            image.write_bytes(b'user replacement is protected')
            repeat = install_bundled_data(str(database), str(root))
            self.assertEqual(repeat['catalog_added'], 0)
            self.assertEqual(repeat['images_copied'], 0)
            self.assertEqual(image.read_bytes(), b'user replacement is protected')
            with test_db(database) as con:
                self.assertEqual(con.execute('SELECT COUNT(*) FROM owned_items').fetchone()[0], 1)
                self.assertEqual(con.execute('SELECT price FROM catalog_items WHERE category=? AND name=?',
                                             ('fish', first)).fetchone()[0], 999999)
                self.assertEqual(con.execute('SELECT path FROM catalog_images WHERE category=? AND name=?',
                                             ('fish', first)).fetchone()[0], 'custom/fish-custom.png')
                con.execute('DELETE FROM catalog_items WHERE category=? AND name=?', ('fish', first))
            # Upgrades repair missing seed records without clearing collection checkmarks.
            repair = install_bundled_data(str(database), str(root))
            self.assertEqual(repair['catalog_added'], 1)
            with test_db(database) as con:
                self.assertEqual(con.execute('SELECT COUNT(*) FROM catalog_items').fetchone()[0], ITEM_COUNT)
                self.assertEqual(con.execute('SELECT COUNT(*) FROM owned_items').fetchone()[0], 1)

    def test_empty_old_database_receives_catalog_automatically(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            database = root / 'tracker.sqlite3'
            fresh_database(database)
            with test_db(database) as con:
                con.execute('INSERT INTO owned_items VALUES(?,?,?)', (5, 'bugs', 'Agrias butterfly'))
            result = install_bundled_data(str(database), str(root))
            self.assertEqual(result['catalog_total'], ITEM_COUNT)
            with test_db(database) as con:
                self.assertEqual(con.execute('SELECT COUNT(*) FROM owned_items').fetchone()[0], 1)
                self.assertEqual(con.execute('SELECT COUNT(*) FROM catalog_items').fetchone()[0], ITEM_COUNT)


# Diy expansion

class RecipeMigrationTests(unittest.TestCase):
    def test_maintenance_name_matching_and_retired_preparation_path(self):
        self.assertEqual(key('Spooky fence x10'),key('spooky fence'))
        self.assertEqual(key('Tree’s bounty arch'),key("tree's bounty arch"))
        self.assertFalse((ROOT/'scripts/expand_diy.py').exists())
        self.assertFalse((ROOT/'.github/workflows/expand-diy.yml').exists())
        self.assertTrue((ROOT/'scripts/import_spreadsheet.py').is_file())
        correction=json.loads((BUNDLE_DIR/'diy-corrections.json').read_text())
        self.assertEqual(correction['version'],2)
        self.assertEqual(len(correction['patches']),620)

    def test_bundle_upgrade_keeps_names_checkmarks_and_custom_art(self):
        # Exercise the real installer with a staged release fixture rather
        # than running the superseded JSON catalog generator.
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);base=root/'base';base.mkdir();target=root/'output';target.mkdir()
            item={'category':'diy','name':'Spooky fence x10','position':1,'price':1234,
                  'metadata':{'type':'other','materials':[{'name':'Stone','quantity':1}],'sources':[]}}
            other={'category':'diy','name':'Flimsy axe','position':2,'price':200,
                   'metadata':{'type':'tool','materials':[{'name':'Wood','quantity':1}],'sources':[]}}
            (base/'catalog.json').write_text(json.dumps({'format_version':1,'items':[item,other],
                'image_mappings':[['diy','Flimsy axe','recipe/Flimsy-axe.png']]}))
            with original_images(BUNDLE_DIR) as source:
                png=source.read('recipe/Flimsy-axe.png')
            with zipfile.ZipFile(base/IMAGE_PACK,'w') as pack:
                pack.writestr('recipe/Flimsy-axe.png',png)
            db=root/'tracker.sqlite3';fresh_database(db)
            install_bundled_data(str(db),str(root),base)
            with test_db(db) as con:
                con.execute("INSERT INTO owned_items VALUES (1,'diy','Spooky fence x10')")
                con.execute("UPDATE catalog_images SET path='custom/axe.png' WHERE name='Flimsy axe'")
            patch={'type':'other','materials':[{'name':'Wood','quantity':3}],
                   'sources':['Villagers'],'recipe_id':1,'recipe_card_sell_price':200,'recipes_to_unlock':10}
            new={'category':'diy','name':'Fish-and-chips','position':3,'price':None,
                 'metadata':{'type':'savory','materials':[{'name':'Wood','quantity':3}],'sources':['Villagers'],
                             'recipe_id':3,'recipe_card_sell_price':200}}
            upgraded=dict(item,metadata={**item['metadata'],**patch})
            (target/'catalog.json').write_text(json.dumps({'format_version':1,'items':[upgraded,other,new],
                'image_mappings':[['diy','Flimsy axe','recipe/Flimsy-axe.png'],
                                  ['diy','Spooky fence x10','recipe/source-1.png'],
                                  ['diy','Fish-and-chips','recipe/source-3.png']]}))
            (target/'diy-corrections.json').write_text(json.dumps({'version':2,'patches':[
                {'category':'diy','name':'Spooky fence x10','metadata':patch}]}))
            with zipfile.ZipFile(target/IMAGE_PACK,'w') as pack:
                for path in ('recipe/Flimsy-axe.png','recipe/source-1.png','recipe/source-3.png'):
                    pack.writestr(path,png)
            self.assertEqual(len(inspect_bundled_data(target)[0]),3)
            install_bundled_data(str(db),str(root),target)
            with test_db(db) as con:
                self.assertEqual(con.execute("SELECT name FROM owned_items").fetchone()[0],'Spooky fence x10')
                price,metadata=con.execute("SELECT price,metadata FROM catalog_items WHERE name='Spooky fence x10'").fetchone()
                self.assertEqual(price,1234)
                self.assertEqual(json.loads(metadata)['recipes_to_unlock'],10)
                self.assertEqual(json.loads(metadata)['recipe_card_sell_price'],200)
                self.assertIsNone(con.execute("SELECT price FROM catalog_items WHERE name='Fish-and-chips'").fetchone()[0])
                self.assertEqual(con.execute("SELECT path FROM catalog_images WHERE name='Flimsy axe'").fetchone()[0],'custom/axe.png')
                self.assertEqual(con.execute("SELECT path FROM catalog_images WHERE name='Spooky fence x10'").fetchone()[0],'recipe/source-1.png')
                changed=json.loads(metadata);changed['recipes_to_unlock']=11
                con.execute("UPDATE catalog_items SET metadata=? WHERE name='Spooky fence x10'",(json.dumps(changed),))
            install_bundled_data(str(db),str(root),target)
            with test_db(db) as con:
                self.assertEqual(con.execute('SELECT count(*) FROM catalog_corrections WHERE version=2').fetchone()[0],1)
                self.assertEqual(con.execute('SELECT count(*) FROM catalog_items').fetchone()[0],3)
                self.assertEqual(json.loads(con.execute("SELECT metadata FROM catalog_items WHERE name='Spooky fence x10'").fetchone()[0])['recipes_to_unlock'],11)

    def test_smoke_label_matches_template(self):
        root=Path(__file__).resolve().parents[1]
        workflow=(root/'.github/workflows/docker-publish.yml').read_text()
        template=(root/'app/templates/collection.html').read_text()
        self.assertIn('Available year-round',template)
        self.assertIn("b'Available year-round'",workflow)
        self.assertNotIn("b'Always Available'",workflow)


# Integrated diy

class IntegratedDIYTests(unittest.TestCase):
    def test_full_recipe_catalog_has_artwork_and_metadata(self):
        manifest = json.loads((BUNDLE_DIR/'catalog.json').read_text())
        recipes = [i for i in manifest['items'] if i['category']=='diy']
        mappings = {(c,n) for c,n,p in manifest['image_mappings']}
        self.assertEqual(len(recipes), 924)
        self.assertEqual(len({i['metadata']['recipe_id'] for i in recipes}), 924)
        self.assertEqual(len([i for i in manifest['items'] if i['category'] in ('fish','bugs','deepsea','fossil','art','diy')]), 1240)
        self.assertEqual(len({(c,n) for c,n in mappings if c in ('fish','bugs','deepsea','fossil','art','diy')}), 1240)
        self.assertEqual(sum(i['metadata']['type'] in ('savory','sweet') for i in recipes), 141)
        self.assertFalse(set(manifest['retired_diy_recipes']) & {i['name'] for i in recipes})
        for i in recipes:
            with self.subTest(name=i['name']):
                self.assertIn(('diy',i['name']), mappings)
                self.assertTrue(i['metadata']['sources'])
                self.assertTrue(i['metadata']['materials'])
                self.assertTrue(all(m['quantity']>0 for m in i['metadata']['materials']))
        self.assertEqual(len([p for p in inspect_bundled_data()[2] if not p.startswith(('garden/','gyroid/','music/','miles/','reward/'))]),1276)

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
            self.assertEqual(result['catalog_total'],ITEM_COUNT)
            self.assertEqual(result['catalog_added'],ITEM_COUNT-1)
            with closing(sqlite3.connect(db)) as con, con:
                self.assertEqual(con.execute("SELECT count(*) FROM catalog_items WHERE category='diy'").fetchone()[0],924)
                self.assertEqual(con.execute('SELECT count(*) FROM owned_items').fetchone()[0],4)
                self.assertEqual(con.execute('SELECT count(*) FROM owned_items o JOIN catalog_items c ON o.name=c.name AND o.category=c.category').fetchone()[0],1)
                self.assertEqual(con.execute("SELECT path FROM catalog_images WHERE name='Spooky rug'").fetchone()[0],'custom/rug.png')
                self.assertEqual(con.execute("SELECT path FROM catalog_images WHERE name='Flimsy axe'").fetchone()[0],'custom/axe.png')
                self.assertTrue(json.loads(con.execute("SELECT metadata FROM catalog_items WHERE name='Flimsy axe'").fetchone()[0])['materials'])
            self.assertEqual(install_bundled_data(str(db),tmp)['catalog_added'],0)


# Rarity update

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
            with test_db(path) as db:
                db.execute('DELETE FROM catalog_corrections WHERE version=3')
                uid=1
                key=('deepsea','Sea Pig')
                db.execute('INSERT INTO owned_items VALUES(?,?,?)',(uid,*key))
                db.execute('UPDATE catalog_images SET path=? WHERE category=? AND name=?',('custom/sea-pig.png',*key))
                metadata=json.loads(db.execute('SELECT metadata FROM catalog_items WHERE category=? AND name=?',key).fetchone()[0]);metadata['rarity']='Unknown';metadata['custom_note']='keep me'
                db.execute('UPDATE catalog_items SET metadata=?,price=1234 WHERE category=? AND name=?',(json.dumps(metadata),*key))
            install_bundled_data(path,directory)
            install_bundled_data(path,directory)
            with test_db(path) as db:
                raw,price=db.execute('SELECT metadata,price FROM catalog_items WHERE category=? AND name=?',key).fetchone()
                metadata=json.loads(raw)
                self.assertEqual(metadata['rarity'],'Rare');self.assertEqual(metadata['custom_note'],'keep me');self.assertEqual(price,1234)
                self.assertEqual(db.execute('SELECT COUNT(*) FROM owned_items WHERE user_id=? AND category=? AND name=?',(uid,*key)).fetchone()[0],1)
                self.assertEqual(db.execute('SELECT path FROM catalog_images WHERE category=? AND name=?',key).fetchone()[0],'custom/sea-pig.png')
                self.assertEqual(db.execute('SELECT COUNT(*) FROM catalog_corrections WHERE version=3').fetchone()[0],1)


if __name__ == "__main__":
    unittest.main()


class GardeningValidation(unittest.TestCase):
    def test_gardening_catalog_scope(self):
        plants = [i for i in MANIFEST['items'] if i['category']=='garden']
        self.assertEqual(Counter(i['metadata']['kind'] for i in plants),
            {'Flowers':54,'Shrubs':13,'Fruit trees':6,'Other trees':4,'Crops':9,'Other vegetation':3})
        self.assertEqual(len({i['name'] for i in plants}),89)
        self.assertEqual(len({i['metadata']['artwork_key'] for i in plants}),89)
        for item in plants:
            meta = item['metadata']
            self.assertTrue(meta['sources'] and meta['planting'])
            self.assertNotIn('months',meta)  # bloom periods aren't collection restrictions
            if meta['kind']=='Shrubs':
                self.assertEqual(set(meta['bloom']),{'north','south'})
        self.assertIn('Pink camellia bush',{i['name'] for i in plants})
        self.assertNotIn('White camellia bush',{i['name'] for i in plants})

    def test_gardening_artwork_preparation_preserves_bundle(self):
        from scripts.prepare_gardening_artwork import prepare
        plants = [i for i in MANIFEST['items'] if i['category']=='garden']
        records, links, paths = inspect_bundled_data()
        self.assertEqual({(c,n) for c,n,_ in links}, {(r[0],r[1]) for r in records if r[0] not in ('gyroid','music','miles')} | {(c,n) for c,n,_ in links if c in ('gyroid','music','miles')})
        self.assertEqual(len([p for p in paths if p.startswith('garden/')]),89)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            old = root/'old'; old.mkdir()
            output = root/'generated'
            # Recreate the previous release without plant artwork, so the
            # downloader and existing-installation upgrade are still tested.
            manifest = dict(MANIFEST, image_mappings=[m for m in MANIFEST['image_mappings'] if m[0]!='garden'])
            (old/'catalog.json').write_text(json.dumps(manifest))
            with original_images(BUNDLE_DIR) as archive, zipfile.ZipFile(old/IMAGE_PACK,'w') as previous:
                valid = archive.read('fish/Anchovy.png')
                for entry in archive.infolist():
                    if not entry.filename.startswith('garden/'):
                        previous.writestr(entry, archive.read(entry.filename))
            fixture = json.dumps([{'name':i['metadata']['artwork_key'], 'inventoryImage':'https://acnhcdn.com/example.png'} for i in plants]).encode()
            report = prepare(old,output,fixture,fetch=lambda _:valid)
            self.assertEqual(report['new_images'],89)
            self.assertEqual(report['mapped'],89)
            self.assertFalse(report['missing'])
            records,links,paths = inspect_bundled_data(output)
            self.assertEqual(len(records),ITEM_COUNT)
            self.assertEqual(len(links),LINK_COUNT)
            self.assertEqual(len(paths),ASSET_COUNT)
            with zipfile.ZipFile(output/IMAGE_PACK) as after, zipfile.ZipFile(old/IMAGE_PACK) as before:
                self.assertTrue(all(after.read(n)==before.read(n) for n in before.namelist()))
            # A completed bundle should be a no-op for artwork preparation.
            repeat = prepare(BUNDLE_DIR,root/'repeat',b'[]',fetch=lambda _:self.fail('Unexpected download'))
            self.assertEqual(repeat, {'plants':89,'new_images':0,'mapped':89,'missing':{}})
            dbfile = root/'tracker.sqlite3'
            fresh_database(dbfile)
            install_bundled_data(str(dbfile),tmp,old)
            with test_db(dbfile) as db:
                db.execute("INSERT INTO owned_items VALUES(1,'garden','Blue rose')")
                db.execute("INSERT INTO catalog_images VALUES('garden','Blue rose','custom/blue.png')")
            result = install_bundled_data(str(dbfile),tmp)
            self.assertEqual(result['catalog_added'],0)
            self.assertEqual(result['images_copied'],89)
            with test_db(dbfile) as db:
                self.assertEqual(db.execute("SELECT count(*) FROM catalog_images WHERE category='garden'").fetchone()[0],89)
                self.assertEqual(db.execute("SELECT path FROM catalog_images WHERE category='garden' AND name='Blue rose'").fetchone()[0],'custom/blue.png')
                self.assertEqual(db.execute("SELECT count(*) FROM owned_items WHERE user_id=1 AND category='garden' AND name='Blue rose'").fetchone()[0],1)
            self.assertEqual(install_bundled_data(str(dbfile),tmp)['images_copied'],0)

    def test_gardening_account_checkmarks_and_milestones(self):
        from app.collection_history import initialize_history, set_owned, state, history_sort
        from app.catalog import collection_rows
        from app.dashboard import collection_progress, overview_totals
        from app.journal import SCHEMA, milestone_groups, record_milestones
        with tempfile.TemporaryDirectory() as tmp:
            dbfile = Path(tmp)/'tracker.sqlite3'
            fresh_database(dbfile)
            install_bundled_data(str(dbfile),tmp)
            with closing(sqlite3.connect(dbfile)) as db:
                db.row_factory=sqlite3.Row
                initialize_history(db)
                db.executescript(SCHEMA)
                for name in ['Blue rose','Gold rose']:
                    set_owned(db,1,'garden',name,True)
                rows=[dict(r) for r in collection_rows(db,1,'garden') if r['owned']]
                self.assertEqual(len(rows),2)
                self.assertTrue(all(r['changed_at'] for r in rows))
                self.assertFalse(any(r['owned'] for r in collection_rows(db,2,'garden')))
                self.assertEqual(collection_progress(db,1)['garden']['owned'],2)
                self.assertEqual(overview_totals(collection_progress(db,1))['total'],316)
                plants = [r['name'] for r in collection_rows(db,1,'garden')][:23]
                for name in plants: set_owned(db,2,'garden',name,True)
                self.assertEqual(record_milestones(db,2,milestone_groups(db,2,'garden',plants[-1]),True),['Gardening: 25% milestone reached! (23/89)'])
                self.assertEqual(record_milestones(db,2,milestone_groups(db,2,'garden',plants[-1]),True),[])

    def test_gardening_cards_render_in_both_hemispheres(self):
        from jinja2 import Environment, FileSystemLoader, StrictUndefined
        from .support import TEMPLATES
        env=Environment(loader=FileSystemLoader(str(TEMPLATES)),undefined=StrictUndefined,autoescape=True)
        from app.display import configure_presentation
        configure_presentation(env)
        env.globals['url_for']=lambda endpoint,**kwargs:'/'+endpoint
        card=env.get_template('_item_card.html').module.item_card
        for plant in (i for i in MANIFEST['items'] if i['category']=='garden'):
            item=dict(plant,meta=plant['metadata'],owned=False,image=False)
            for hemi in ('north','south'):
                html=card(item,'garden','csrf',hemi)
                self.assertIn('data-item-category="garden"',html)
                self.assertIn('Mark collected',html)
                if 'bloom' in item['meta']:
                    self.assertIn(item['meta']['bloom'][hemi],html)
                    self.assertNotIn('Available now',html)
