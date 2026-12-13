import json, sqlite3, tempfile, unittest, hashlib
from pathlib import Path
from app import spreadsheet as sheet
from app.catalog import CATEGORIES, EXPANDED
from app.seed import install_bundled_data
from .support import test_db, fresh_database, ITEM_COUNT

class SpreadsheetTests(unittest.TestCase):
    def test_library_rename_and_catalog_refresh_preserve_asset_identity(self):
        from scripts.name_spreadsheet_artwork import prepare_library
        from app.artwork_paths import existing_png
        urls = ['https://acnhcdn.com/' + name for name in ('sign-left', 'sign-right', 'extra')]
        assets = [hashlib.sha256(url.encode()).hexdigest() for url in urls]
        left, right, extra = assets
        art = {'urls': dict(zip(assets, urls)), 'items': {'furniture': {'Sign': [
            {'asset': left, 'style': 'item', 'variant': '←'},
            {'asset': right, 'style': 'item', 'variant': '→'}]}}}
        catalog = {'records': [{'category':'furniture', 'name':'Sign',
                                'metadata':{'display_name':'Exit sign'}}]}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            library = root/'spreadsheet-artwork'
            for asset in (left, right):
                cached = library/asset[:2]/(asset + '.png')
                cached.parent.mkdir(parents=True, exist_ok=True)
                cached.write_bytes(asset.encode())
                self.assertEqual(existing_png(library, asset, art), cached)
            prepare_library(root/'bundle', catalog, art)
            self.assertIn('exit-sign-left', art['paths'][left])
            self.assertIn('exit-sign-right', art['paths'][right])
            self.assertIn('PNG pending', (library/'index/unassigned.md').read_text())
            old_path = existing_png(library, left, art)
            self.assertEqual(old_path.read_bytes(), left.encode())
            catalog['records'][0]['metadata']['display_name'] = 'Exit marker'
            prepare_library(root/'bundle', catalog, art)
            self.assertFalse(old_path.exists())
            self.assertIn('exit-marker-left', art['paths'][left])
            self.assertEqual(existing_png(library, left, art).read_bytes(), left.encode())
            new_asset = library/extra[:2]/(extra + '.png')
            new_asset.parent.mkdir(parents=True, exist_ok=True)
            new_asset.write_bytes(b'new')
            prepare_library(root/'bundle', catalog, art)
            self.assertEqual(existing_png(library, extra, art).read_bytes(), b'new')
            self.assertIn(art['paths'][extra], (library/'index/unassigned.md').read_text())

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
            with test_db(path) as db:
                db.execute("INSERT INTO owned_items VALUES(1,'fish','Anchovy')")
            self.assertEqual(sheet.install(path),7177)
            self.assertEqual(sheet.install(path),0)
            with test_db(path) as db:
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

    def test_identity_upgrade_keeps_original_keys_history_and_artwork(self):
        from app.identity import resolve, permanent_id, fossil_progress, search_names
        from app.collection_history import initialize_history
        from app.display import catch_schedule
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'tracker.sqlite3'; fresh_database(path)
            install_bundled_data(str(path),tmp)
            with test_db(path) as db:
                db.execute('CREATE TABLE users(id INTEGER PRIMARY KEY)')
                db.executemany('INSERT INTO users VALUES(?)',[(1,),(2,)])
                initialize_history(db)
                db.executemany('INSERT INTO owned_items VALUES(?,?,?)',[(1,'fossil','Pachysaurus skull'),(2,'fossil','Pachysaurus tail')])
                db.executemany('INSERT INTO collection_history VALUES(?,?,?,?,?)',[(1,'fossil','Pachysaurus skull',123456789,0),(1,'fossil','Pachysaurus tail',123456790,0),(2,'fossil','Pachysaurus tail',123456791,1)])
                db.execute("UPDATE catalog_images SET path='custom.png' WHERE category='fossil' AND name='Pachysaurus skull'")
                tables=('owned_items','collection_history','catalog_images','users')
                before={t:db.execute('SELECT * FROM '+t+' ORDER BY 1,2,3' if t!='users' else 'SELECT * FROM users ORDER BY id').fetchall() for t in tables}
            self.assertEqual(sheet.install(path),7177)
            self.assertEqual(sheet.install(path),0)
            self.assertTrue((Path(tmp)/'backups/pre-catalog-identity-v3.sqlite3').is_file())
            with test_db(path) as db:
                for t,rows in before.items(): self.assertEqual(db.execute('SELECT * FROM '+t+' ORDER BY 1,2,3' if t!='users' else 'SELECT * FROM users ORDER BY id').fetchall(),rows)
                meta=json.loads(db.execute("SELECT metadata FROM catalog_items WHERE category='fossil' AND name='Pachysaurus skull'").fetchone()[0])
                self.assertEqual(meta['display_name'],'Pachy skull')
                self.assertEqual(meta['full_name'],'Pachycephalosaurus')
                self.assertEqual(resolve(db,'fossil','pachy skull'),'Pachysaurus skull')
                self.assertEqual(resolve(db,'fossil',meta['collectible_id']),'Pachysaurus skull')
                self.assertEqual(meta['collectible_id'],permanent_id('fossil','Pachysaurus skull'))
                self.assertIn('Pachycephalosaurus',search_names('Pachysaurus skull',meta))
                ids=[json.loads(r[0])['collectible_id'] for r in db.execute('SELECT metadata FROM catalog_items')]
                self.assertEqual(len(ids),len(set(ids)))
                self.assertEqual(len(ids),7180)
                groups=fossil_progress([{'meta':json.loads(raw),'owned':name=='Pachysaurus skull'} for name,raw in db.execute("SELECT name,metadata FROM catalog_items WHERE category='fossil'")])
                self.assertIn({'name':'Pachycephalosaurus','total':2,'owned':1},groups)
                self.assertIn({'name':'Tyrannosaurus rex','total':3,'owned':0},groups)
                self.assertEqual(len(groups),21)
                golden=json.loads(db.execute("SELECT metadata FROM catalog_items WHERE category='fish' AND name='Golden trout'").fetchone()[0])
                self.assertTrue(catch_schedule(golden,'north')[10])
                self.assertTrue(sheet.variants('fossil','Pachysaurus skull'))

    def test_fossil_card_displays_both_names_with_original_form_key(self):
        from .support import card_template_environment
        env=card_template_environment(strict=False)
        card=env.get_template('_item_card.html').module.item_card
        html=card({'name':'Pachysaurus skull','position':1,'owned':True,'price':4000,'image':True,'meta':{'display_name':'Pachy skull','full_name':'Pachycephalosaurus','fossil_group':'Pachycephalosaurus'}},'fossil','csrf','north')
        self.assertIn('Pachy skull',html)
        self.assertIn('Pachycephalosaurus',html)
        self.assertIn('name="name" value="Pachysaurus skull"',html)

class CollectionModernizationTests(unittest.TestCase):
    def test_navigation_covers_every_collection_exactly_once(self):
        from app.catalog import COLLECTION_GROUPS
        keys = [key for _, group in COLLECTION_GROUPS for key in group]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertEqual(set(keys), set(CATEGORIES))

    def test_artwork_preferences_use_manifest_styles(self):
        self.assertNotIn('miles',sheet.STYLE_OPTIONS)
        for category, options in sheet.STYLE_OPTIONS.items():
            actual = {entry['style'] for entries in sheet.collection_artwork(category).values()
                      for entry in entries}
            self.assertTrue(set(options) <= actual, category)
        self.assertEqual(sheet.preferences('{"garden":"item"}')['garden'], 'inventory')
        self.assertEqual(set(sheet.collection_artwork('villagers')),set(sheet.optional_collections.records('villagers')))
        self.assertEqual(sheet.preferences('{"villagers":"portrait"}')['villagers'],'portrait')

    def test_missing_preferred_asset_uses_original_or_local_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            entry = next(e for e in sheet.variants('fish','Anchovy') if e['style']=='inventory')
            target = Path(tmp)/'spreadsheet-artwork'/entry['asset'][:2]/(entry['asset']+'.png')
            target.parent.mkdir(parents=True)
            target.write_bytes(b'test')
            self.assertIsNone(sheet.preferred(tmp,'fish','Anchovy','furniture',True))
            self.assertEqual(sheet.preferred(tmp,'fish','Anchovy','furniture',False),entry['asset'])

    def test_artwork_pass_reuses_cached_files_and_writes_status(self):
        from argparse import Namespace
        from scripts.fetch_spreadsheet_artwork import run_pass
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            asset='a'*64
            target=root/'spreadsheet-artwork'/asset[:2]/(asset+'.png')
            target.parent.mkdir(parents=True)
            target.write_bytes(b'cached')
            args=Namespace(data_dir=tmp,category=None,all=True,limit=None,workers=1)
            with patch('scripts.fetch_spreadsheet_artwork.fetch') as fetch:
                self.assertEqual(run_pass(args,{'items':{},'urls':{asset:'unused'}}),0)
                fetch.assert_not_called()
            report=json.loads((root/'artwork-status.json').read_text())
            self.assertEqual((report['cached'],report['total'],report['state']),(1,1,'complete'))

    def test_artwork_pass_reports_failure_without_removing_cached_images(self):
        from argparse import Namespace
        from scripts.fetch_spreadsheet_artwork import run_pass
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            args=Namespace(data_dir=tmp,category=None,all=True,limit=None,workers=1)
            asset='b'*64
            with patch('scripts.fetch_spreadsheet_artwork.fetch',side_effect=OSError('offline')):
                self.assertEqual(run_pass(args,{'items':{},'urls':{asset:'unused'}}),1)
            report=json.loads((Path(tmp)/'artwork-status.json').read_text())
            self.assertEqual((report['cached'],report['failed'],report['state']),(0,1,'retry pending'))

    def test_read_only_integrity_scan(self):
        from scripts.fetch_spreadsheet_artwork import verify_cache
        try:
            from PIL import Image
        except ImportError:
            self.skipTest('Pillow unavailable')
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            assets=['a'*64,'b'*64,'c'*64]
            paths=[root/'spreadsheet-artwork'/a[:2]/(a+'.png') for a in assets]
            for p in paths[:2]: p.parent.mkdir(parents=True)
            Image.new('RGBA',(2,2)).save(paths[0])
            paths[1].write_bytes(b'corrupt')
            self.assertEqual(verify_cache(root,{'urls':dict.fromkeys(assets,'unused')}),1)
            report=json.loads((root/'artwork-integrity.json').read_text())
            self.assertEqual((report['valid'],report['missing'],report['invalid']),(1,1,1))
            self.assertEqual(paths[1].read_bytes(),b'corrupt')

class CatalogReconciliationTests(unittest.TestCase):
    def test_full_catalog_audit(self):
        from scripts.audit_catalog import audit
        report=audit(sheet.BUNDLE)
        self.assertEqual((report['items'],report['categories'],report['matched']), (7180,21,7177))
        current=report['current_collection_coverage']
        self.assertEqual(current['runtime_collectible_keys'],8601)
        self.assertEqual(current['direct_collection_source_rows'],28028)
        self.assertEqual(current['optional_source_rows'],1430)
        self.assertEqual(current['optional_collectible_keys'],1421)
        self.assertEqual(current['remaining_dispositions'],{
            'optional_collection':1430,'existing_gardening_identity':339,
            'generic_pumpkin_stage':4,'source_excluded':83,'operational_item':21,
            'internal_music':3,'calendar_reference':128})
        self.assertFalse(current['workbook_reopened'])
        self.assertFalse(current['full_source_identity_comparison_complete'])
        self.assertIsNone(current['unresolved_source_rows'])
        self.assertFalse(current['optional_collections']['villagers']['source_ids_verified'])
        self.assertEqual(current['rows'],[])
        projection=report['source_entity_projection']
        self.assertEqual(projection['verified_links'],27611)
        self.assertEqual(projection['source_rows'],28606)
        self.assertEqual(projection['source_codes'],0)
        self.assertFalse(projection['source_rows_projected'])
        self.assertFalse(projection['workbook_reopened'])
        self.assertEqual(projection['rows'],[])
        self.assertEqual(current['artwork']['currently_assigned']+current['artwork']['reference_only_or_unassigned'],35102)
        self.assertGreater(current['artwork']['newly_assigned'],0)
        self.assertFalse(current['artwork']['visual_identity_verified'])
        self.assertEqual(len(report['unassigned_assets']),2590)
        self.assertEqual(report['artwork_assets'],35102)
        self.assertEqual(len(report['unmatched']),3)

    def test_policy_reconciles_without_erasing_curated_data(self):
        from app.catalog_reconcile import merge_metadata, complete_schedule
        from app.identity import permanent_id
        patch={'location':'Shaking trees (hardwood or cedar only)','catches':0,
               'months':{'north':'1'*12,'south':'1'*12},'time':'All day','time_by_month':{},
               'spreadsheet_source_notes':'Source note','description':'New description'}
        old={'location':'Shaking Trees','rarity':'Common','source_notes':['Curated note'],'description':'Old'}
        result=merge_metadata(('bugs','Bagworm'),old,patch,'0.1:test')
        self.assertEqual(result['location'],patch['location'])
        self.assertEqual(result['catches'],0)
        self.assertEqual(result['rarity'],'Common')
        self.assertEqual(result['source_notes'],['Curated note'])
        self.assertEqual(result['collectible_id'],permanent_id('bugs','Bagworm'))
        self.assertEqual(result['spreadsheet'],patch)
        self.assertTrue(complete_schedule(result))
        self.assertFalse(complete_schedule(patch | {'months':{'north':'x'*12,'south':'1'*12}}))

    def test_same_workbook_modified_metadata_reapplies_preserving_history(self):
        from app.catalog_reconcile import version
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); db=root/'db.sqlite3'; bundle=root/'bundle'; bundle.mkdir()
            fresh_database(db)
            data={'workbook_sha256':'unchanged','records':[{'category':'furniture','name':'Test','position':1,'price':10,'metadata':{'description':'First'}}]}
            path=bundle/'spreadsheet-catalog.json'
            path.write_text(json.dumps(data))
            self.assertEqual(sheet.install(db,bundle),1)
            revision=version(bundle)
            with test_db(db) as conn:
                conn.execute("INSERT INTO owned_items VALUES(1,'furniture','Test')")
            from app import encoded_catalog as store
            store.refresh_index(str(db),encoded=True)
            data['records'][0]['metadata']['description']='Corrected'
            data['records'][0]['price']=0
            data['records'].append({'category':'furniture','name':'New','position':2,
                                    'price':None,'metadata':{'description':'New source row'}})
            path.write_text(json.dumps(data))
            self.assertNotEqual(revision,version(bundle))
            self.assertEqual(sheet.install(db,bundle),2)
            self.assertEqual(sheet.install(db,bundle),0)
            with test_db(db) as conn:
                self.assertEqual(conn.execute('SELECT * FROM owned_items').fetchall(),[(1,'furniture','Test')])
                reader=store.CatalogReader(conn)
                row=next(reader.select(conn,"WHERE c.name='Test'"))
                self.assertIsInstance(row['metadata'],bytes)
                new=next(reader.select(conn,"WHERE c.name='New'"))
                self.assertIsInstance(new['metadata'],bytes)
                self.assertEqual(reader.metadata(new)['description'],'New source row')
                self.assertEqual(row['price'],0)
                meta=reader.metadata(row)
                self.assertEqual(meta['description'],'Corrected')
                self.assertEqual(meta['catalog_revision'],version(bundle))


class WorkbookDetailsTests(unittest.TestCase):
    def test_metadata_refresh_retains_distinct_values_and_identity(self):
        from scripts.import_spreadsheet import workbook_details, refresh_metadata
        rows = [{'Buy':'200.0','Sell':'NA','Version':'1.0.0','Source':'Shop'},
                {'Buy':'NFS','Sell':'NA','Version':'1.0.0','Source':'Shop'}]
        fields = workbook_details(rows)
        self.assertEqual(fields['Buy'], ['200.0','NFS'])
        self.assertEqual(fields['Source'], ['Shop'])
        self.assertNotIn('Sell', fields)
        existing = {'workbook_sha256':'same','records':[{'category':'cards','name':'Old key',
            'position':1,'price':None,'metadata':{'display_name':'Correct name','workbook_fields':{}}}]}
        generated = {'workbook_sha256':'same','records':[{'category':'cards','name':'Old key',
            'position':99,'price':200,'metadata':{'workbook_fields':fields,'game_version':'1.0.0'}}]}
        refreshed = refresh_metadata(existing,generated)['records'][0]
        self.assertEqual((refreshed['position'],refreshed['price']), (1,None))
        self.assertEqual(refreshed['metadata']['display_name'],'Correct name')
        self.assertEqual(refreshed['metadata']['workbook_fields'],fields)
        with self.assertRaises(ValueError):
            refresh_metadata(existing,dict(generated,workbook_sha256='different'))
        with self.assertRaises(ValueError):
            refresh_metadata(existing,dict(generated,records=[]))

    def test_message_card_source_metadata(self):
        from app.catalog_reconcile import merge_metadata
        data=json.loads((sheet.BUNDLE/'spreadsheet-catalog.json').read_text())
        cards={r['name']:r['metadata'] for r in data['records'] if r['category']=='cards'}
        self.assertEqual(len(cards),76)
        self.assertTrue(all('Buy' in meta['workbook_fields'] and meta.get('game_version')
                            for meta in cards.values()))
        self.assertEqual(cards['Animal Crossing card']['game_version'],'3.0.2')
        self.assertEqual(cards['Animal Crossing card']['workbook_fields']['Buy'],['NFS'])
        self.assertEqual(cards['Beach card']['workbook_fields']['SH End Date'],['2/28\n2/29'])
        self.assertEqual(merge_metadata(('cards','Beach card'),{'workbook_fields':{'old':['value']}},
                         cards['Beach card'],'0.2:test')['workbook_fields'],
                         cards['Beach card']['workbook_fields'])


class WorkbookSourceIntegrityTests(unittest.TestCase):
    def test_cached_formula_values_are_not_displayed_as_formulas(self):
        from xml.etree import ElementTree as ET
        from scripts.import_spreadsheet import cell_value
        ns = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
        def cell(body, kind='str'):
            return ET.fromstring(f'<c xmlns="{ns}" t="{kind}">{body}</c>')
        self.assertEqual(cell_value(cell('<f>CONCATENATE(A1,B1)</f><v>2.0.0</v>'), []), '2.0.0')
        self.assertEqual(cell_value(cell('<f>IMAGE("https://acnhcdn.com/test.png")</f><v>#VALUE!</v>', 'e'), []),
                         '=IMAGE("https://acnhcdn.com/test.png")')
        self.assertEqual(cell_value(cell('<f>A1/B1</f><v>#DIV/0!</v>', 'e'), []), '')
        self.assertEqual(cell_value(cell('<f t="shared" si="1"/><v>2.0.0</v>'), []), '2.0.0')

    def test_complete_workbook_schema_requires_source_identity_and_values(self):
        from app.catalog_reconcile import validate_records
        record = {'category':'fish','name':'Test','metadata':{
            'spreadsheet_id':'source-1','workbook_fields':{'Unique Entry ID':['source-1'],
                                                          'Sell':['100.0']}}}
        self.assertEqual(validate_records([record],workbook_details_schema=1), {('fish','Test')})
        record['metadata']['workbook_fields']['Sell']=['=A1']
        with self.assertRaises(ValueError):
            validate_records([record],workbook_details_schema=1)
        record['metadata']['workbook_fields']={'Unique Entry ID':['different']}
        with self.assertRaises(ValueError):
            validate_records([record],workbook_details_schema=1)

    def test_complete_packaged_workbook_details_when_published(self):
        from app.catalog_reconcile import validate_records
        data=json.loads((sheet.BUNDLE/'spreadsheet-catalog.json').read_text())
        validate_records(data['records'],workbook_details_schema=data.get('workbook_details_schema'))
        if data.get('workbook_details_schema') == 1:
            self.assertTrue(all(r['metadata']['workbook_fields'] for r in data['records']))
            self.assertEqual(len(data['records']), 7177)
            cards={r['name']:r['metadata'] for r in data['records'] if r['category']=='cards'}
            self.assertEqual(cards['Card from Paradise Planning']['game_version'], '2.0.0')
            self.assertEqual(cards['Card from Paradise Planning']['workbook_fields']['Version'], ['2.0.0'])


class Version3AuditTests(unittest.TestCase):
    def test_version3_source_snapshot_coverage(self):
        from scripts.audit_version3 import audit_version3
        data=json.loads((sheet.BUNDLE/'spreadsheet-catalog.json').read_text())
        report=audit_version3(data)
        self.assertTrue(report['reference_verified'])
        self.assertEqual((report['collectible_keys'],report['source_rows'],
                          report['workbook_version3_rows']),(156,840,857))
        self.assertEqual(sum(map(len,report['excluded_source_rows'].values())),17)
        self.assertEqual(report['categories']['furniture'],{'collectibles':79,'source_rows':735})
        item=next(r for r in data['records'] if r['metadata'].get('game_version')=='3.0.0')
        item['metadata']['workbook_fields']['Unique Entry ID'][0]='incorrect-source-id'
        with self.assertRaisesRegex(ValueError,'source ID'):
            audit_version3(data)

    def test_artwork_reference_gap_is_detected(self):
        from scripts.audit_version3 import audit_version3
        data=json.loads((sheet.BUNDLE/'spreadsheet-catalog.json').read_text())
        with self.assertRaisesRegex(ValueError,'lack artwork'):
            audit_version3(data,[('miles','Decorate a Hotel Room')])


class RemainingCollectionAuditTests(unittest.TestCase):
    def test_gap_triage_preserves_ids_and_never_auto_adds(self):
        from scripts.audit_remaining_collections import summarize_gaps
        def entry(name, identity, tag=None):
            return {'name':name,'source_id':identity,'tag':tag,'version':'1.0.0'}
        source={
            'Music': {'unmatched':[entry('Hazure01','music1'),entry('Unknown tune','music2')]},
            'Plants': {'unmatched':[entry('Example stage','plant1')]},
            'Other': {'unmatched':[entry('Temporary','other1','Unnecessary'),entry('Unknown','other2')]},
            'Villagers': {'unmatched':[entry('Example','villager1')]},
            'Seasons and Events': {'unmatched':[entry('Example event','event1')]},
        }
        report=summarize_gaps(source)
        self.assertEqual(report['source_rows'],7)
        self.assertEqual(report['dispositions'],{'internal_music':1,'unclassified':1,
            'plant_review':1,'source_excluded':1,'item_review':1,'scope_review':1,'calendar_review':1})
        self.assertEqual({r['source_id'] for r in report['rows']},{'music1','music2','plant1','other1','other2','villager1','event1'})
        source['Other']['unmatched'].append(entry('Duplicate','music1'))
        with self.assertRaises(ValueError): summarize_gaps(source)

    def test_missing_workbook_is_not_claimed_as_verified(self):
        from scripts.audit_remaining_collections import audit_remaining, REFERENCE_GAPS
        from scripts.audit_version3 import WORKBOOK_SHA256
        report=audit_remaining({'workbook_sha256':WORKBOOK_SHA256})
        self.assertEqual(report['status'],'source_required')
        self.assertFalse(report['source_reopened'])
        self.assertFalse(report['semantic_review_complete'])
        self.assertEqual(report['catalog_changes'],0)
        self.assertEqual(report['reference_gap_counts'],REFERENCE_GAPS)
        self.assertEqual(audit_remaining({'workbook_sha256':'unknown'})['reference_gap_counts'],{})
        with self.assertRaises(ValueError):
            audit_remaining({'workbook_sha256':WORKBOOK_SHA256},{})


    def test_plant_and_misc_semantic_review(self):
        from scripts.audit_remaining_collections import garden_index, reviewed_disposition, MATURE_PLANT_IDS
        from scripts.audit_version3 import id_digest
        overlay=json.loads((sheet.BUNDLE/'spreadsheet-catalog.json').read_text())
        index=garden_index(overlay)
        ids=[i for r in overlay['records'] if r['category']=='garden' for i in r['metadata']['workbook_fields']['Unique Entry ID']]
        self.assertEqual(len(index),89)
        self.assertEqual((len(ids),id_digest(ids)),(86,MATURE_PLANT_IDS))
        cases=[
            ('Plants','large young apple','Plants','grouped_growth_stage','Apple tree'),
            ('Plants','young blue hydrangea','Plants','grouped_growth_stage','Blue hydrangea bush'),
            ('Plants','lg. green-pumpkin sprout','Plants','grouped_growth_stage','Green pumpkin'),
            ('Plants','large pumpkin sprout','Plants','generic_pumpkin_stage',None),
            ('Other','blue pansies','Plants','garden_related','Blue pansy'),
            ('Other','clump of weeds','Plants','garden_related','Weeds'),
            ('Other','vine','FieldVine','garden_related','Vines'),
            ('Other','rare mushroom','Plants','gatherable_candidate',None),
            ('Other','present','Etc','operational_item',None),
            ('Other','iron nugget','Etc','gatherable_material_candidate',None),
            ('Other','delivery','Unnecessary','source_excluded',None),
        ]
        for tab,name,tag,status,target in cases:
            with self.subTest(name=name):
                actual,_,key=reviewed_disposition(tab,{'name':name,'tag':tag},index)
                self.assertEqual((actual,key),(status,target))


    def test_scope_summary_does_not_merge_same_named_npc_or_construction_rows(self):
        from scripts.audit_remaining_collections import scope_summary
        def tab(*rows):
            return {'unmatched':list(rows)}
        comparison={
            'Construction':tab({'name':'Exterior','source_category':'Siding'},{'name':'Exterior','source_category':'Siding'}),
            'Villagers':tab({'name':'Ace'},{'name':'Cece'}),
            'Special NPCs':tab({'name':'Brewster'},{'name':'Brewster'}),
            'Paradise Planning':tab({'name':'Ace'}),
            'Seasons and Events':tab({'name':'Spring','source_type':'Calendar season'}),
        }
        result=scope_summary(comparison)
        self.assertEqual(result['construction_types'],{'Siding':2})
        self.assertEqual(result['construction_unique_names'],1)
        self.assertEqual(result['special_npc_names'],1)
        self.assertEqual(result['special_npc_repeated_names'],['Brewster'])
        self.assertEqual(result['villagers_without_request'],['Cece'])
        self.assertEqual(result['requests_without_villager'],[])
        self.assertEqual(result['calendar_types'],{'Calendar season':1})

    def test_miscellaneous_review_covers_all_named_etc_entries(self):
        from scripts.misc_collection_review import INDEX, REFERENCE_COUNTS, REFERENCE_DIGESTS, classify_etc, verify_etc
        self.assertEqual(len(INDEX),107)
        self.assertEqual(sum(REFERENCE_COUNTS.values()),122)
        self.assertEqual(set(REFERENCE_COUNTS),set(REFERENCE_DIGESTS))
        counts={}
        for name,group in INDEX.items():
            counts[group]=counts.get(group,0)+(16 if name=='present' else 1)
        self.assertEqual(counts,REFERENCE_COUNTS)
        self.assertEqual(classify_etc('Bell voucher'),'exchange_item_candidate')
        self.assertEqual(classify_etc('iron nugget'),'gatherable_material_candidate')
        self.assertEqual(classify_etc('present'),'operational_item')
        self.assertEqual(classify_etc('new unreviewed item'),'item_review')
        with self.assertRaises(ValueError):
            verify_etc([])


class WholeWorkbookSourceCoverageTests(unittest.TestCase):
    def test_all_categories_and_artwork_urls_match_independent_source(self):
        from scripts.audit_source_coverage import audit_source_coverage
        overlay=json.loads((sheet.BUNDLE/'spreadsheet-catalog.json').read_text())
        artwork=json.loads((sheet.BUNDLE/'spreadsheet-artwork.json').read_text())
        report=audit_source_coverage(overlay,artwork)
        self.assertTrue(report['reference_verified'])
        self.assertTrue(report['current_collection_source_coverage_complete'])
        self.assertFalse(report['workbook_reopened'])
        self.assertEqual((report['source_rows'],report['retained_source_rows'],
                          report['separately_reviewed_source_rows']),(28606,26598,2008))
        self.assertEqual(len(report['categories']),21)
        self.assertEqual(report['artwork_url_count'],35102)
        self.assertFalse(report['visual_identity_verified'])
        self.assertFalse(report['optional_collection_scope_decided'])
        # The same source ID count must not hide a mistaken official name.
        overlay['records'][0]['metadata']['official_name']='Incorrect source name'
        with self.assertRaises(ValueError):
            audit_source_coverage(overlay,artwork)

    def test_duplicate_ids_missing_identity_and_bad_artwork_are_rejected(self):
        from scripts.audit_source_coverage import audit_source_coverage
        row={'category':'fish','name':'Test','metadata':{
            'official_name':'test','workbook_fields':{'Unique Entry ID':['id']}}}
        with self.assertRaises(ValueError):
            audit_source_coverage({'records':[row,row]},{'urls':{}})
        with self.assertRaises(ValueError):
            audit_source_coverage({'records':[row]},{'urls':{'incorrect':'https://example.org/a.png'}})
        self.assertFalse(audit_source_coverage({'records':[row]},{'urls':{}})['reference_verified'])
        with self.assertRaises(ValueError):
            audit_source_coverage({'records':[dict(row,metadata={})]},{'urls':{}})


class CalendarSourceAuditTests(unittest.TestCase):
    def test_entire_calendar_matches_source_projection(self):
        from scripts.audit_calendar_source import audit_calendar, SOURCE_KEYS
        report=audit_calendar()
        self.assertEqual(len(SOURCE_KEYS),128)
        self.assertEqual(report['source_rows'],128)
        self.assertEqual(report['event_keys'],116)
        self.assertEqual(report['event_key_days'],340358)
        self.assertTrue(report['reference_verified'])
        self.assertFalse(report['workbook_reopened'])
        self.assertFalse(report['hours_verified'])

    def test_calendar_source_window_rollover(self):
        from datetime import date
        from scripts.audit_calendar_source import parse_window
        self.assertEqual(parse_window('Dec 1 – Feb 29',2026),(date(2026,12,1),date(2027,2,28)))
        self.assertEqual(parse_window('Dec 1 – Feb 29',2027),(date(2027,12,1),date(2028,2,29)))
        self.assertIsNone(parse_window('NA',2026))


class ArtworkIdentityAuditTests(unittest.TestCase):
    def test_duplicate_and_authenticity_flags_do_not_merge_keys(self):
        from scripts.audit_artwork_identity import audit_identity
        from app.artwork_archives import original_id
        fallback=original_id('miles/084-game_icon_fallback.png')
        fallback2=original_id('miles/085-game_icon_fallback.png')
        def row(h,path,**kw):
            return dict(sha256=h,path=path,**kw)
        assets={
            'a':row('same','spreadsheet/a.png'),
            'b':row('same','spreadsheet/b.png'),
            'c':row('unused','spreadsheet/c.png'),
            fallback:row('fallback','original/miles/084-game_icon_fallback.png',legacy='miles/084-game_icon_fallback.png'),
            fallback2:row('fallback','original/miles/085-game_icon_fallback.png',legacy='miles/085-game_icon_fallback.png'),
        }
        art={'urls':{'a':'a','b':'b','c':'c'},'items':{
            'art':{'Painting':[{'asset':'a','style':'item'},{'asset':'b','style':'counterfeit_item'}]},
            'furniture':{'Chair':[{'asset':'a','style':'item','variant':'Red'},
                                   {'asset':'b','style':'item','variant':'Blue'}]}}}
        base={'image_mappings':[['miles','One','miles/084-game_icon_fallback.png'],
                                ['miles','Two','miles/085-game_icon_fallback.png']]}
        release={'version':'test','archives':{'test.zip':{'assets':assets}}}
        report=audit_identity(base,art,release)
        self.assertEqual(report['total_assets'],5)
        self.assertEqual(report['unassigned_spreadsheet'],1)
        self.assertEqual(len(report['shared_asset_ids']),2)
        self.assertEqual({r['reason'] for r in report['cross_collectible_duplicates']},{'hidden_miles_fallback','review_required'})
        self.assertEqual(len(report['variation_collisions']),1)
        self.assertEqual(len(report['authenticity_collisions']),1)
        self.assertFalse(report['visual_verification_complete'])
        self.assertEqual(len(base['image_mappings']),2)

    def test_current_release_artwork_identity_inventory(self):
        from scripts.audit_artwork_identity import audit_bundle
        report=audit_bundle(sheet.BUNDLE)
        self.assertEqual(report['spreadsheet_assets'],35102)
        self.assertEqual(report['total_assets'],report['spreadsheet_assets']+report['original_assets'])
        self.assertFalse(report['shared_asset_ids'])
        self.assertFalse(report['visual_verification_complete'])


class ArtworkReviewPhaseTwoTests(unittest.TestCase):
    def test_source_roles_are_conservative(self):
        from scripts.artwork_review import classify_unassigned
        self.assertEqual(classify_unassigned({'source_url':'https://nh-cdn.catalogue.ac/NpcIcon/one.png'}),
                         'character_icon_reference')
        self.assertEqual(classify_unassigned({'source_url':'http://acnhcdn.com/drivesync/bridgearamp/one.png'}),
                         'construction_bridge_or_incline')
        self.assertEqual(classify_unassigned({'legacy':'recipe/Old.png'}),'legacy_recipe_review')
        self.assertEqual(classify_unassigned({'legacy':'flags/jp.png'}),'legacy_support_reference')
        self.assertEqual(classify_unassigned({'source_url':'https://example.org/new/image.png'}),
                         'unclassified_source_review')

    def test_changed_source_evidence_reopens_review_without_merging(self):
        from copy import deepcopy
        from scripts.artwork_review import review_groups, signature
        group = dict(category='furniture',name='Chair',style='item',sha256='same',
                     assets=[dict(asset='a',source_url='old',references=[
                         dict(category='furniture',name='Chair',style='item',variant='Blue'),
                         dict(category='furniture',name='Chair',style='item',variant='Red')])])
        ledger = {'schema':1,'records':[dict(signature=signature('variation',group),
                    status='source_reviewed',decision='retain_distinct',evidence='Separate source labels')]}
        report = dict(cross_collectible_duplicates=[],variation_collisions=[deepcopy(group)],
                      authenticity_collisions=[],unassigned_assets=[])
        review_groups(report,ledger)
        self.assertEqual(report['collision_review_summary'],{'source_reviewed':1})
        self.assertFalse(report['stale_review_records'])
        report['variation_collisions'][0]['assets'][0]['source_url']='changed'
        review_groups(report,ledger)
        self.assertEqual(report['collision_review_summary'],{'pending':1})
        self.assertEqual(len(report['stale_review_records']),1)
        self.assertEqual(len(report['variation_collisions'][0]['assets'][0]['references']),2)

    def test_current_ledger_and_source_inventory(self):
        from scripts.audit_artwork_identity import audit_bundle
        report=audit_bundle(sheet.BUNDLE)
        self.assertEqual(sum(report['unassigned_source_roles'].values()),
                         len(report['unassigned_assets']))
        if report['release_version']=='c33fbd01b072b7aeb437074c1d8a66aa000b0d1bfff53c9711e97c2ec3ba5cf7':
            self.assertEqual(report['collision_review_summary'],{'source_reviewed':40})
            self.assertEqual(report['cross_collectible_disposition_summary'],{'hidden_fallback':6,'shared_tool_icon':1})
            self.assertTrue(report['cross_collectible_disposition_complete'])
            self.assertEqual(report['variation_disposition_summary'],{'cross_color_unresolved':4,'shared_primary_preview':29})
            self.assertEqual(report['variation_disposition_labels'],130)
            self.assertTrue(report['variation_disposition_triage_complete'])
            self.assertFalse(report['variation_disposition_resolved'])
            self.assertFalse(report['stale_review_records'])
            self.assertEqual(len(report['unassigned_assets']),2626)
            self.assertEqual(len(report['authenticity_pairs']),43)
            self.assertFalse(report['authenticity_collisions'])
            self.assertTrue(all(p['genuine'] for p in report['authenticity_pairs']))
        # Later artwork changes may reopen records; do not freeze the catalog.
        total=sum(len(report[k]) for k in ('cross_collectible_duplicates',
                   'variation_collisions','authenticity_collisions'))
        self.assertEqual(sum(report['collision_review_summary'].values()),total)
        self.assertTrue(all(p['counterfeit'] for p in report['authenticity_pairs']))
        self.assertFalse(report['visual_verification_complete'])


class ArtworkAuthenticityPhaseThreeTests(unittest.TestCase):
    def test_review_is_bound_to_ordered_asset_ids_and_hashes(self):
        from copy import deepcopy
        from scripts.artwork_authenticity_review import pair_signature, review_authenticity_pairs
        pair = dict(name='Painting', style='item',
                    genuine=[dict(asset='a',sha256='one')],
                    counterfeit=[dict(asset='b',sha256='two')])
        ledger = dict(schema=1,references=['https://example.org/reference'],
                      records=[dict(name='Painting',style='item',signature=pair_signature(pair),
                                    status='confirmed',evidence='Observed difference',preview='authenticity-001.png')])
        report = dict(authenticity_pairs=[deepcopy(pair)],visual_verification_complete=False)
        review_authenticity_pairs(report,ledger)
        self.assertEqual(report['authenticity_visual_review_summary'],{'confirmed':1})
        self.assertTrue(report['authenticity_visual_review_complete'])
        self.assertFalse(report['visual_verification_complete'])
        for change in ('swap','hash','missing'):
            altered=deepcopy(pair)
            if change=='swap':
                altered['genuine'],altered['counterfeit']=altered['counterfeit'],altered['genuine']
            elif change=='hash':
                altered['genuine'][0]['sha256']='different'
            else:
                altered['genuine']=[]
            changed=dict(authenticity_pairs=[altered])
            review_authenticity_pairs(changed,ledger)
            self.assertEqual(changed['authenticity_visual_review_summary'],{'pending':1})
            self.assertEqual(len(changed['stale_authenticity_reviews']),1)
            self.assertFalse(changed['authenticity_visual_review_complete'])
        ledger['records'][0]['status']='inconclusive'
        review_authenticity_pairs(report,ledger)
        self.assertFalse(report['authenticity_visual_review_complete'])

    def test_current_release_review_coverage(self):
        from scripts.audit_artwork_identity import audit_bundle
        report=audit_bundle(sheet.BUNDLE)
        if report['release_version']=='c33fbd01b072b7aeb437074c1d8a66aa000b0d1bfff53c9711e97c2ec3ba5cf7':
            self.assertEqual(report['authenticity_visual_review_summary'],{'confirmed':43})
            self.assertEqual(report['authenticity_confirmation_methods'],{'visual_observation':37,'exact_labeled_reference':6})
            self.assertFalse(report['stale_authenticity_reviews'])
            self.assertTrue(report['authenticity_visual_review_complete'])
            self.assertFalse(report['visual_verification_complete'])
        self.assertEqual(sum(report['authenticity_visual_review_summary'].values()),
                         len(report['authenticity_pairs']))


class ArtworkFocusedReviewTests(unittest.TestCase):
    def test_native_images_preserved_and_diagnostic_bounded(self):
        import tempfile
        from pathlib import Path
        try:
            from PIL import Image
        except ImportError:
            self.skipTest('Pillow required for preview generation')
        from scripts.artwork_focus import focused_comparison, write_focused_pair
        left = Image.new('RGBA',(13,17),'red')
        right = left.copy()
        right.putpixel((5,6),(0,0,255,255))
        panel = focused_comparison(left,right)
        self.assertEqual(panel.mode,'RGB')
        self.assertLessEqual(panel.width,3*(720+16))
        unequal = focused_comparison(left,Image.new('RGBA',(14,17)))
        self.assertLess(unequal.width,panel.width)
        with tempfile.TemporaryDirectory() as folder:
            write_focused_pair(folder,'test',left,right)
            with Image.open(Path(folder)/'test-genuine.png') as saved:
                self.assertEqual(saved.size,left.size)
                self.assertEqual(saved.tobytes(),left.tobytes())
            with Image.open(Path(folder)/'test-counterfeit.png') as saved:
                self.assertEqual(saved.tobytes(),right.tobytes())
            self.assertTrue((Path(folder)/'test-comparison.png').is_file())


class ArtworkIconReferenceTests(unittest.TestCase):
    def test_exact_reference_matching_never_uses_similarity(self):
        from scripts.compare_artwork_icons import classify
        self.assertEqual(classify('a','b','a','b'),'exact_expected')
        self.assertEqual(classify('a','b','b','a'),'exact_reversed')
        self.assertEqual(classify('a','a','a','b'),'ambiguous_identical')
        self.assertEqual(classify('a','b','a','a'),'ambiguous_identical')
        self.assertEqual(classify('a','b','a','c'),'not_exact')

    def test_pixel_digest_preserves_visible_content_and_dimensions(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest('Pillow required')
        from scripts.compare_artwork_icons import pixel_digest
        a=Image.new('RGBA',(2,2),(255,0,0,0))
        b=Image.new('RGBA',(2,2),(0,255,0,0))
        self.assertEqual(pixel_digest(a),pixel_digest(b))
        b.putpixel((0,0),(0,255,0,255))
        self.assertNotEqual(pixel_digest(a),pixel_digest(b))
        self.assertNotEqual(pixel_digest(a),pixel_digest(Image.new('RGBA',(1,4))))

    def test_reference_review_rejects_changed_pairs_before_network(self):
        from pathlib import Path
        from scripts.compare_artwork_icons import compare_references
        ref=dict(name='Test',style='item',signature='old',genuine='g',counterfeit='f',pages=[])
        pair=dict(name='Test',style='item',genuine=[dict(asset='a',sha256='one')],
                  counterfeit=[dict(asset='b',sha256='two')])
        def no_fetch(url):
            self.fail('Changed pair must not request a reference')
        result=compare_references(dict(authenticity_pairs=[pair]),Path('.'),[ref],no_fetch)
        self.assertEqual(result[0]['status'],'changed_pair')


class ArtworkExactReferenceLedgerTests(unittest.TestCase):
    def test_exact_reference_evidence_is_validated_and_bound_to_pair(self):
        from copy import deepcopy
        from scripts.artwork_authenticity_review import pair_signature, review_authenticity_pairs
        pair = dict(name='Painting', style='item',
                    genuine=[dict(asset='a',sha256='one')],
                    counterfeit=[dict(asset='b',sha256='two')])
        sig = pair_signature(pair)
        evidence = dict(status='exact_expected',signature=sig,dimensions=[128,128],
                        local_pixel_sha256=['a'*64,'b'*64],
                        reference_pixel_sha256=['a'*64,'b'*64],
                        reference_file_sha256=['c'*64,'d'*64],
                        reference_pages=['https://example.org/g','https://example.org/f'],
                        reference_urls=['https://example.org/g.png','https://example.org/f.png'],
                        provenance='Shared upstream',method='RGBA',run=1,artifact=2)
        record = dict(name='Painting',style='item',signature=sig,status='confirmed',
                      evidence='Exact labeled reference match',preview='preview.png',
                      pixel_reference_review=evidence)
        ledger = dict(schema=1,references=['https://example.org/reference'],records=[record])
        report = dict(authenticity_pairs=[deepcopy(pair)],visual_verification_complete=False)
        review_authenticity_pairs(report,ledger)
        self.assertTrue(report['authenticity_visual_review_complete'])
        self.assertEqual(report['authenticity_confirmation_methods'],{'exact_labeled_reference':1})
        self.assertFalse(report['visual_verification_complete'])
        self.assertEqual(report['authenticity_pairs'][0]['visual_review']['pixel_reference_review'],evidence)
        for field, value in (
                ('reference_pixel_sha256',['b'*64,'a'*64]),
                ('local_pixel_sha256',['a'*64,'a'*64]),
                ('reference_file_sha256',['bad','d'*64]),
                ('signature','e'*64),('status','exact_reversed'),('dimensions',[64,64])):
            altered = deepcopy(ledger)
            altered['records'][0]['pixel_reference_review'][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                review_authenticity_pairs(deepcopy(report),altered)
        changed = deepcopy(pair)
        changed['genuine'][0]['sha256'] = 'different'
        reopened = dict(authenticity_pairs=[changed])
        review_authenticity_pairs(reopened,ledger)
        self.assertFalse(reopened['authenticity_visual_review_complete'])
        self.assertEqual(reopened['authenticity_visual_review_summary'],{'pending':1})
        self.assertFalse(reopened['authenticity_confirmation_methods'])


class ArtworkCrossCollectibleDispositionTests(unittest.TestCase):
    def test_hidden_fallback_review_is_scoped_to_exact_evidence(self):
        from copy import deepcopy
        from scripts.artwork_review import review_groups, signature
        group = dict(sha256='same',reason='hidden_miles_fallback',assets=[
            dict(asset='a',legacy='miles/001-game_icon_fallback.png',references=[
                dict(category='miles',name='One',style='original')]),
            dict(asset='b',legacy='miles/002-game_icon_fallback.png',references=[
                dict(category='miles',name='Two',style='original')])])
        detail = dict(kind='hidden_fallback',run=1,artifact=2,preview='group-001.png',
                      preview_sha256='a'*64,observation='Shared category icon',
                      references=['https://example.org/reference'],scope='Disposition only')
        ledger = dict(schema=1,records=[dict(signature=signature('cross_collectible',group),
                    status='source_reviewed',decision='retain_distinct',evidence='Distinct keys',
                    cross_disposition=detail)])
        def report(g):
            return dict(cross_collectible_duplicates=[deepcopy(g)],variation_collisions=[],
                        authenticity_collisions=[],unassigned_assets=[])
        result = review_groups(report(group),ledger)
        self.assertTrue(result['cross_collectible_disposition_complete'])
        self.assertEqual(result['cross_collectible_disposition_summary'],{'hidden_fallback':1})
        self.assertEqual(result['cross_collectible_duplicates'][0]['review']['status'],'source_reviewed')
        changed=deepcopy(group)
        changed['assets'][0]['references'][0]['name']='Different'
        result=review_groups(report(changed),ledger)
        self.assertFalse(result['cross_collectible_disposition_complete'])
        self.assertEqual(result['cross_collectible_disposition_summary'],{'pending':1})
        changed=deepcopy(group)
        changed['reason']='review_required'
        self.assertFalse(review_groups(report(changed),ledger)['cross_collectible_disposition_complete'])
        invalid=deepcopy(ledger)
        invalid['records'][0]['cross_disposition']['kind']='shared_tool_icon'
        with self.assertRaises(ValueError):
            review_groups(report(group),invalid)

    def test_current_hidden_groups_cover_only_missing_postcards(self):
        from scripts.audit_artwork_identity import audit_bundle
        report=audit_bundle(sheet.BUNDLE)
        if report['release_version']!='c33fbd01b072b7aeb437074c1d8a66aa000b0d1bfff53c9711e97c2ec3ba5cf7':
            self.skipTest('Reference release changed')
        groups=report['cross_collectible_duplicates']
        hidden=[g for g in groups if g['reason']=='hidden_miles_fallback']
        names={r['name'] for g in hidden for a in g['assets'] for r in a['references']}
        manifest=json.loads((sheet.BUNDLE/'miles-postcard-source.json').read_text())
        self.assertEqual(len(names),15)
        self.assertEqual(names,set(manifest['remaining']))
        self.assertFalse(names & {r['name'] for r in manifest['reference_cards']})
        self.assertFalse(report['visual_verification_complete'])


class ArtworkVariationDispositionTests(unittest.TestCase):
    def test_review_does_not_certify_cross_color_images(self):
        from copy import deepcopy
        from scripts.artwork_review import review_groups, signature
        group=dict(category='furniture',name='Table',style='item',sha256='same',
                   labels=['Red / Blue','Wooden / Blue'],assets=[
                    dict(asset='a',source_url='a',references=[dict(category='furniture',name='Table',style='item',variant='Red / Blue')]),
                    dict(asset='b',source_url='b',references=[dict(category='furniture',name='Table',style='item',variant='Wooden / Blue')])])
        detail=dict(kind='cross_color_unresolved',run=1,artifact=2,preview='group-008.png',
                    preview_sha256='a'*64,observation='Shared curtain render',scope='Triage only',
                    labels=group['labels'],base_colors=['Red','Wooden'],patterns=['Blue'],
                    references=['https://example.org/table'])
        ledger=dict(schema=1,records=[dict(signature=signature('variation',group),status='source_reviewed',
                    decision='retain_distinct',evidence='Distinct labels',variation_disposition=detail)])
        def report(g):
            return dict(cross_collectible_duplicates=[],variation_collisions=[deepcopy(g)],
                        authenticity_collisions=[],unassigned_assets=[])
        result=review_groups(report(group),ledger)
        self.assertTrue(result['variation_disposition_triage_complete'])
        self.assertFalse(result['variation_disposition_resolved'])
        self.assertEqual(result['variation_disposition_labels'],2)
        self.assertEqual(result['variation_disposition_summary'],{'cross_color_unresolved':1})
        changed=deepcopy(group)
        changed['assets'][0]['source_url']='changed'
        self.assertEqual(review_groups(report(changed),ledger)['variation_disposition_summary'],{'pending':1})
        invalid=deepcopy(ledger)
        invalid['records'][0]['variation_disposition']['kind']='shared_primary_preview'
        with self.assertRaises(ValueError):
            review_groups(report(group),invalid)


class ArtworkSimilarityAuditTests(unittest.TestCase):
    def test_band_index_covers_four_bit_changes(self):
        from itertools import combinations
        from scripts.audit_artwork_similarity import bands
        original=0x13579bdf2468ace0
        expected=set(bands(original))
        # A representative position from each band: every four-band combination.
        for positions in combinations((0,13,26,39,52),4):
            changed=original
            for pos in positions:
                changed ^= 1 << pos
            self.assertTrue(expected.intersection(bands(changed)))

    def test_exact_and_near_candidates_are_separate_and_scoped(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest('Pillow required')
        from scripts.audit_artwork_similarity import fingerprint, scan
        a=Image.new('RGBA',(32,32),(100,100,100,255))
        b=Image.new('RGBA',(32,32),(101,101,101,255))
        c=Image.new('RGBA',(32,32),(250,250,250,255))
        fp={'a':fingerprint(a),'b':fingerprint(a.copy()),'c':fingerprint(b),
            'd':fingerprint(c),'e':fingerprint(b.copy())}
        refs={'a':{('furniture','A','item','')},'b':{('goods','B','item','')},
              'c':{('furniture','C','item','')},'d':{('furniture','D','item','')},
              'e':{('clothing','E','item','')}}
        result=scan(fp,refs)
        self.assertEqual({tuple(g['byte_sha256']) for g in result['exact_pixel_groups']},
                         {('a','b'),('c','e')})
        self.assertEqual([(x['left'],x['right']) for x in result['near_candidates']],[('a','c')])
        self.assertTrue(result['near_scan_complete'])
        self.assertFalse(result['overall_visual_verification_complete'])

    def test_budget_reports_incomplete_without_losing_exact_groups(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest('Pillow required')
        from scripts.audit_artwork_similarity import fingerprint, scan
        fp={str(i):fingerprint(Image.new('RGBA',(16,16),(100+i,100+i,100+i,255)))
            for i in range(4)}
        fp['copy']=fp['0']
        refs={k:{('furniture',k,'item','')} for k in fp}
        result=scan(fp,refs,budget=1)
        self.assertFalse(result['near_scan_complete'])
        self.assertTrue(result['exact_pixel_scan_complete'])
        self.assertEqual(result['near_comparisons'],1)
        self.assertEqual(result['exact_pixel_groups'][0]['byte_sha256'],['0','copy'])

    def test_variation_and_same_identity_relations(self):
        from scripts.audit_artwork_similarity import relation
        red={('furniture','Chair','item','Red')}
        blue={('furniture','Chair','item','Blue')}
        self.assertEqual(relation(red,blue),'variation')
        self.assertIsNone(relation(red,red))
        self.assertIsNone(relation(red,{('furniture','Chair','storage','Blue')}))


class ArtworkSimilarityReviewPriorityTests(unittest.TestCase):
    def test_foreground_metric_exposes_padding_dilution(self):
        from PIL import Image
        from scripts.audit_artwork_similarity import fingerprint, foreground_difference, color_difference
        a=Image.new('RGBA',(32,32))
        b=a.copy()
        for x in range(12,20):
            for y in range(12,20):
                a.putpixel((x,y),(255,0,0,255))
                b.putpixel((x,y),(0,0,255,255))
        fa,fb=fingerprint(a),fingerprint(b)
        delta,coverage=foreground_difference(fa,fb)
        self.assertAlmostEqual(coverage,64/1024)
        self.assertGreater(delta,color_difference(fa.thumb,fb.thumb)*10)
        self.assertEqual(foreground_difference(fingerprint(Image.new('RGBA',(8,8))),
                                              fingerprint(Image.new('RGBA',(8,8)))),(None,0.0))

    def test_review_context_is_only_priority_not_filter(self):
        from scripts.audit_artwork_similarity import review_context, preview_selection
        self.assertEqual(review_context({('bugs','A','furniture','')},
                                       {('bugs','B','furniture','')},'cross_collectible'),'critter_container')
        self.assertEqual(review_context({('miles','A','original','')},
                                       {('miles','B','original','')},'cross_collectible'),'achievement_postcard')
        self.assertEqual(review_context({('furniture','Chair','item','Red')},
                                       {('furniture','Chair','item','Blue')},'variation'),'labeled_variations')
        rows=[dict(context='cross_collectible_other',scopes=[('goods','item')],left='a',right=str(i))
              for i in range(5)]
        rows.append(dict(context='labeled_variations',scopes=[('furniture','item')],left='b',right='c'))
        rows.append(dict(context='critter_container',scopes=[('bugs','furniture')],left='d',right='e'))
        self.assertEqual({r['context'] for r in preview_selection(rows,3)},
                         {'cross_collectible_other','labeled_variations','critter_container'})
        self.assertEqual(preview_selection(rows,0),[])
        self.assertEqual(len(preview_selection(rows,100)),len(rows))


class UnassignedArtworkLineageTests(unittest.TestCase):
    def test_trace_exact_urls_and_source_rows_without_inventing_mappings(self):
        import hashlib
        from scripts.audit_unassigned_artwork import trace_rows
        url='https://nh-cdn.catalogue.ac/MenuIcon/test.png'
        asset=hashlib.sha256(url.encode()).hexdigest()
        inventory=[dict(asset=asset,source_url=url,legacy=None,path='test.png')]
        source=[('Other',[{'Unique Entry ID':'one','Name':'Example','Tag':'Etc',
                           'Inventory Image':'=IMAGE("'+url+'")'},
                          {'Unique Entry ID':'two','Name':'Another','Tag':'Unnecessary',
                           'Storage Image':'=IMAGE("'+url+'")'}])]
        traced=trace_rows(source,inventory)
        self.assertEqual(traced['traced_assets'],1)
        self.assertEqual(traced['source_references'],2)
        self.assertEqual(traced['sheet_asset_counts'],{'Other':1})
        self.assertEqual(traced['other_tag_asset_counts'],{'Etc / Unnecessary':1})
        self.assertEqual(traced['records'][0]['references'][0],
                         ['Other','one','Example','Inventory Image','Etc'])
        self.assertFalse(traced['missing_source_assets'])
        self.assertEqual(trace_rows([],inventory)['missing_source_assets'],[asset])
        with self.assertRaises(ValueError):
            trace_rows([('Other',[{'Inventory Image':'=IMAGE("'+url+'")'}])],inventory)

    def test_current_unassigned_inventory_reference_is_not_fresh_workbook_review(self):
        from scripts.audit_artwork_identity import audit_bundle
        from scripts.audit_unassigned_artwork import audit_unassigned, REFERENCE_RELEASE
        report=audit_bundle(sheet.BUNDLE)
        overlay=json.loads((sheet.BUNDLE/'spreadsheet-catalog.json').read_bytes())
        result=audit_unassigned(report,overlay)
        self.assertFalse(result['workbook_reopened'])
        self.assertFalse(result['source_lineage_complete'])
        self.assertFalse(result['semantic_mapping_complete'])
        if report['release_version']==REFERENCE_RELEASE:
            self.assertTrue(result['reference_inventory_matches'])
            self.assertEqual(result['spreadsheet_assets'],2590)
            self.assertEqual(result['legacy_assets'],36)
            self.assertEqual(sum(result['reference_sheet_asset_counts'].values()),2590)
        self.assertEqual(result['automatic_mappings'],0)
        self.assertEqual(result['automatic_deletions'],0)


class PlantMiscArtworkDispositionTests(unittest.TestCase):
    def test_shared_seed_and_excluded_gold_are_not_single_target_mappings(self):
        from scripts.audit_plant_misc_artwork import reconcile
        index={'red rose':'Red rose','red tulip':'Red tulip','wheat':'Wheat'}
        records=[
            dict(asset='seed',references=[
                ['Other','a','red-rose bag','Inventory Image','Plants'],
                ['Other','b','red-tulip bag','Inventory Image','Plants']]),
            dict(asset='gold',references=[
                ['Other','c','gold nugget','Inventory Image','Etc'],
                ['Other','d','dream gold nugget','Inventory Image','Unnecessary']]),
            dict(asset='wheat',references=[
                ['Plants','e','small wheat sprout','Storage Image','Plants']]),
            dict(asset='pumpkin',references=[
                ['Other','f','pumpkin start','Shop Image','Plants']]),
            dict(asset='future',references=[
                ['Other','g','Unrecognized item','Inventory Image','Unknown']]),
            dict(asset='character',references=[
                ['Villagers','h','Character','Icon Image','']])]
        result=reconcile(records,index)
        self.assertEqual(result['assets'],5)
        self.assertEqual(result['source_references'],7)
        self.assertEqual(result['counts'],{'mixed_reference':2,'garden_reference':1,
                         'generic_pumpkin_stage':1,'unresolved':1})
        self.assertEqual(result['garden_targets'],['Red rose','Red tulip','Wheat'])
        self.assertFalse(result['source_dispositions_complete'])
        self.assertFalse(result['semantic_mapping_complete'])
        self.assertEqual(result['automatic_mappings'],0)
        self.assertEqual(result['automatic_deletions'],0)
        shared=next(r for r in result['records'] if r['asset']=='gold')
        self.assertEqual({r[5] for r in shared['references']},
                         {'optional_collection','source_excluded'})

    def test_reference_counts_do_not_claim_workbook_reopened(self):
        from scripts.audit_plant_misc_artwork import audit_plant_misc
        result=audit_plant_misc({},True)
        self.assertEqual(sum(result['reference_counts'].values()),790)
        self.assertEqual(result['reference_garden_targets'],88)
        self.assertFalse(result['workbook_reopened'])
        self.assertFalse(result['source_dispositions_complete'])
        self.assertFalse(audit_plant_misc({},False)['reference_counts'])


class LegacyArtworkReconciliationTests(unittest.TestCase):
    def test_equal_bytes_do_not_authorize_removing_legacy_paths(self):
        from scripts.audit_legacy_artwork import audit_legacy
        from app.artwork_archives import original_id
        path='recipe/old.png'
        old=original_id(path)
        new=original_id('recipe/current.png')
        support=original_id('missing.png')
        release={'version':'fixture','archives':{'one.zip':{'assets':{
            old:dict(legacy=path,path='original/'+path,sha256='same',size=10),
            new:dict(legacy='recipe/current.png',path='original/recipe/current.png',sha256='same',size=10),
            support:dict(legacy='missing.png',path='original/missing.png',sha256='other',size=5)
        }}}}
        base={'image_mappings':[['diy','Current','recipe/current.png']]}
        art={'items':{}}
        identity={'unassigned_assets':[dict(asset=old,legacy=path),
                                       dict(asset=support,legacy='missing.png')]}
        result=audit_legacy(base,art,release,identity)
        self.assertEqual(result['assets'],2)
        self.assertEqual(result['bytes'],15)
        self.assertEqual(result['dispositions'],{'recipe_exact_mapped_duplicate':1,'support_reference':1})
        self.assertEqual(result['safe_to_delete'],[])
        self.assertFalse(result['installation_mappings_inspected'])
        self.assertTrue(all(r['retain_path'] for r in result['records']))
        row=next(r for r in result['records'] if r['asset']==old)
        self.assertEqual(row['identical_files'][0]['references'],[('diy','Current','original','')])
        with self.assertRaises(ValueError):
            audit_legacy(base,art,release,{'unassigned_assets':[]})

    def test_reference_release_legacy_inventory(self):
        from scripts.audit_legacy_artwork import audit_legacy, REFERENCE_COUNTS
        from scripts.audit_artwork_identity import audit_bundle
        from app.artwork_archives import local_manifest
        from scripts.audit_unassigned_artwork import REFERENCE_RELEASE
        release=local_manifest(sheet.BUNDLE)
        if release['version']!=REFERENCE_RELEASE:
            self.skipTest('Reference release changed')
        base=json.loads((sheet.BUNDLE/'catalog.json').read_bytes())
        art=json.loads((sheet.BUNDLE/'spreadsheet-artwork.json').read_bytes())
        result=audit_legacy(base,art,release,audit_bundle(sheet.BUNDLE))
        self.assertEqual(result['assets'],36)
        self.assertEqual(result['bytes'],887618)
        self.assertEqual(result['dispositions'],REFERENCE_COUNTS)
        self.assertFalse(result['dependency_review_complete'])
        self.assertFalse(result['safe_to_delete'])


class CharacterConstructionArtworkTests(unittest.TestCase):
    def test_shared_portrait_and_distinct_construction_rows(self):
        from scripts.audit_character_construction import reconcile
        records = [
            dict(asset='shared',source_url='url',references=[
                ['Special NPCs','a','Timmy','Photo Image',''],
                ['Special NPCs','b','Tommy','Photo Image','']]),
            dict(asset='door1',source_url='one',references=[
                ['Construction','c','Door','Image','']]),
            dict(asset='door2',source_url='two',references=[
                ['Construction','d','Door','Image','']])]
        sheets = [('Special NPCs',[{'Name':'Timmy','Unique Entry ID':'a'},
                                    {'Name':'Tommy','Unique Entry ID':'b'},
                                    {'Name':'No image','Unique Entry ID':'e'}]),
                  ('Construction',[{'Name':'Door','Unique Entry ID':'c','Category':'Door'},
                                   {'Name':'Door','Unique Entry ID':'d','Category':'Door'}])]
        overlay = {'records':[dict(category='photos',name="Timmy's photo",
                                    metadata={'official_name':"Timmy's photo",
                                    'workbook_fields':{'Unique Entry ID':['other']}})]}
        result = reconcile(records,overlay,sheets)
        self.assertEqual(result['assets'],3)
        self.assertEqual(result['source_references'],4)
        self.assertEqual(result['shared_assets'],1)
        self.assertEqual(result['source_rows_without_approved_image'],[('Special NPCs','e')])
        self.assertTrue(result['source_dispositions_complete'])
        self.assertFalse(result['semantic_mapping_complete'])
        self.assertEqual(result['existing_source_key_references'],0)
        shared = next(r for r in result['records'] if r['asset']=='shared')
        self.assertEqual({r['source_id'] for r in shared['references']},{'a','b'})
        self.assertEqual(shared['references'][0]['related_name_candidates'],[('photos',"Timmy's photo")])
        self.assertEqual(result['automatic_mappings'],0)
        self.assertEqual(result['automatic_deletions'],0)
        records[1]['references'][0][3]='Unknown Image'
        self.assertFalse(reconcile(records,overlay,sheets)['source_dispositions_complete'])

    def test_reference_summary_is_not_fresh_workbook_evidence(self):
        from scripts.audit_character_construction import audit_character_construction
        result = audit_character_construction({},True)
        self.assertEqual(sum(result['reference_counts'].values()),1800)
        self.assertFalse(result['workbook_reopened'])
        self.assertFalse(result['source_dispositions_complete'])
        self.assertEqual(audit_character_construction({},False)['reference_counts'],{})


class ArtworkInventoryReconciliationTests(unittest.TestCase):
    def fixture(self):
        from app.artwork_archives import original_id
        from scripts.audit_artwork_inventory import reconcile_inventory
        old=original_id('missing.png')
        def row(path,**kw):
            return dict(path=path,sha256='hash',size=10,**kw)
        release=dict(version='fixture',archives={'all.zip':{'assets':{
            'mapped':row('mapped.png'),'extra':row('extra.png'),
            old:row('original/missing.png',legacy='missing.png')}}})
        art=dict(urls={'mapped':'url1','extra':'url2'},
                 items={'fish':{'Fish':[dict(asset='mapped',style='item')]}})
        base=dict(image_mappings=[])
        identity=dict(release_version='fixture',total_assets=3,assigned_assets=1,
                      unassigned_spreadsheet=1,unassigned_original=1,
                      unassigned_assets=[dict(asset='extra'),dict(asset=old)])
        unassigned=dict(workbook_reopened=False,reference_inventory_matches=True,
                        plant_misc_artwork=dict(source_dispositions_complete=False),
                        character_construction=dict(source_dispositions_complete=False))
        legacy=dict(records=[dict(asset=old,disposition='support_reference')])
        return reconcile_inventory,[base,art,release,identity,unassigned,legacy,{('fish','Fish')}]

    def test_reference_only_not_fresh_and_shared_dispositions_count_once(self):
        audit,args=self.fixture()
        report=audit(*args)
        self.assertEqual(report['counts'],{'mapped':1,'reference_only':1,'legacy_disposition':1})
        self.assertEqual(report['accounted_assets'],2)
        self.assertFalse(report['disposition_complete'])
        source=args[4]
        source['workbook_reopened']=True
        for section in ('plant_misc_artwork','character_construction'):
            source[section]=dict(source_dispositions_complete=True,
                                 records=[dict(asset='extra',disposition='mixed_reference')])
        report=audit(*args)
        self.assertEqual(report['accounted_assets'],3)
        self.assertTrue(report['disposition_complete'])
        self.assertFalse(report['visual_verification_complete'])
        extra=next(r for r in report['records'] if r['asset']=='extra')
        self.assertEqual(len(extra['source_dispositions']),2)
        self.assertEqual(report['counts']['source_disposition'],1)
        self.assertEqual(report['automatic_deletions'],0)

    def test_reject_orphan_mapping_and_foreign_disposition(self):
        audit,args=self.fixture()
        args[-1].clear()
        with self.assertRaises(ValueError):
            audit(*args)
        audit,args=self.fixture()
        args[4]['plant_misc_artwork']['records']=[dict(asset='mapped',disposition='optional_collection')]
        with self.assertRaises(ValueError):
            audit(*args)

    def test_reject_duplicate_or_missing_inventory_members(self):
        audit,args=self.fixture()
        args[3]['unassigned_assets'].append(dict(asset='extra'))
        with self.assertRaises(ValueError):
            audit(*args)
        audit,args=self.fixture()
        args[5]['records']=[]
        with self.assertRaises(ValueError):
            audit(*args)


class OptionalVillagerRosterTests(unittest.TestCase):
    def test_roster_exact_source_digest_and_existing_release_assets(self):
        from app import villagers
        from app.artwork_archives import local_manifest
        overlay=json.loads((sheet.BUNDLE/'spreadsheet-catalog.json').read_bytes())
        art=json.loads((sheet.BUNDLE/'spreadsheet-artwork.json').read_bytes())
        roster=villagers.build(overlay,art)
        self.assertEqual(len(roster),417)
        self.assertEqual(roster['brd09']['name'],'Ace')
        self.assertEqual(roster['shp14']['name'],'Étoile')
        self.assertEqual(roster['brd09']['species'],'Bird')
        assets={e['asset'] for row in roster.values() for e in row['artwork']}
        release=local_manifest(sheet.BUNDLE)
        published={a for d in release['archives'].values() for a in d['assets']}
        self.assertEqual(len(assets),1251)
        self.assertTrue(assets <= published)
        self.assertTrue(all([e['style'] for e in r['artwork']]==list(villagers.STYLES)
                            for r in roster.values()))
        self.assertEqual(sheet.variants('villagers','brd09'),roster['brd09']['artwork'])
        with self.assertRaises(ValueError):
            villagers.build(dict(overlay,workbook_sha256='changed'),art)
        row=next(r for r in overlay['records'] if r['category']=='posters'
                 and r['metadata']['official_name']=="Ace's poster")
        row['metadata']['official_name']="Wrong name's poster"
        with self.assertRaises(ValueError):
            villagers.build(overlay,art)


class InstallationIdentityValidationTests(unittest.TestCase):
    def test_expected_runtime_keys_include_all_optional_villagers(self):
        from app.verify_installation import expected_catalog, verify_keys
        keys,mappings,optional=expected_catalog()
        self.assertEqual(len(keys),8601)
        self.assertEqual(len(optional['supplies']),44)
        self.assertEqual(len(optional['paradise']),413)
        self.assertEqual(len(optional['materials']),64)
        self.assertEqual(len(optional['house_exteriors']),402)
        self.assertEqual(len(optional['special_npcs']),65)
        self.assertEqual(len(optional['construction']),16)
        self.assertEqual(len(optional['villagers']),417)
        self.assertEqual({name for category,name in keys if category=='villagers'},
                         set(optional['villagers']))
        self.assertTrue(all(category!='villagers' for category,_,_ in mappings))
        verify_keys(keys,keys,'Catalog identities')
        wrong=(keys-{('villagers','brd09')})|{('villagers','invalid')}
        with self.assertRaisesRegex(ValueError,'missing 1.*unexpected 1'):
            verify_keys(keys,wrong,'Catalog identities')



class OptionalConstructionTests(unittest.TestCase):
    def test_verified_projects_and_existing_asset_ids(self):
        from app import construction
        from app.artwork_archives import local_manifest
        projects=construction.projects()
        self.assertEqual(len(projects),16)
        self.assertEqual(projects['BridgeBricks']['price'],198000)
        self.assertEqual(projects['BridgeBricks']['source_id'],'Rvkrg9tcubTMakcBS')
        self.assertEqual(projects['SlopeNatural']['price'],98000)
        assets={r['artwork'][0]['asset'] for r in projects.values()}
        release=local_manifest(sheet.BUNDLE)
        self.assertEqual(len(assets),16)
        self.assertTrue(assets <= {a for d in release['archives'].values() for a in d['assets']})
        self.assertEqual(sheet.variants('construction','BridgeBricks'),projects['BridgeBricks']['artwork'])
        self.assertEqual(set(sheet.collection_artwork('construction')),set(projects))


class OptionalSpecialNPCTests(unittest.TestCase):
    def test_pinned_npc_lineage_and_artwork(self):
        from app import special_npcs
        from app.artwork_archives import local_manifest
        roster=special_npcs.roster()
        self.assertEqual(len(roster),65)
        self.assertEqual(sum(len(r['appearances']) for r in roster.values()),74)
        self.assertEqual(len({a['source_id'] for r in roster.values() for a in r['appearances']}),74)
        self.assertEqual(sum(not r['versions'] for r in roster.values()),19)
        self.assertEqual([a['key'] for a in roster['cml']['appearances']],['cml','cmlB'])
        self.assertEqual(roster['gulB']['name'],'Gullivarrr')
        self.assertEqual(roster['tkkB']['name'],'DJ KK')
        self.assertEqual(roster['ttlB']['name'],'Cornimer')
        self.assertEqual([e['style'] for e in roster['rct']['artwork']],['icon'])
        self.assertEqual(len(roster['gstA']['appearances']),2)
        assets={e['asset'] for r in roster.values() for e in r['artwork']}
        self.assertEqual(len(assets),131)
        release=local_manifest(sheet.BUNDLE)
        self.assertTrue(assets <= {a for d in release['archives'].values() for a in d['assets']})
        self.assertEqual(sheet.variants('special_npcs','ows'),roster['ows']['artwork'])
        self.assertEqual(set(sheet.collection_artwork('special_npcs')),set(roster))


class OptionalHouseExteriorTests(unittest.TestCase):
    def test_exact_source_designs_and_release_artwork(self):
        from app import house_exteriors
        from app.artwork_archives import local_manifest
        designs=house_exteriors.designs()
        self.assertEqual(len(designs),402)
        self.assertEqual(sum(r['kind']=='Siding' for r in designs.values()),214)
        self.assertEqual(len({r['name'] for r in designs.values() if r['kind']=='Siding'}),149)
        self.assertEqual(designs['HouseWallPA00StandardA']['name'],'よくあるかべ')
        self.assertEqual(designs['HouseWallNBLogF']['unlock'],'5th House Upgrade (2nd Floor)')
        self.assertEqual(designs['HouseWallNBLogF']['name'],designs['HouseWallPB04LogF']['name'])
        self.assertNotEqual(designs['HouseWallNBLogF']['artwork'],designs['HouseWallPB04LogF']['artwork'])
        self.assertEqual(sum(r['kind']=='Door' for r in designs.values()),123)
        self.assertEqual(designs['HouseDoorCercleWindowAR']['name'],'basic door')
        self.assertEqual(designs['HouseDoorCercleWindowAR']['unlock'],'4th House Upgrade (Right Room)')
        self.assertEqual(designs['HouseDoorCercleWindowAR']['source_id'],'HrAsZSpm2pRj2u8ad')
        self.assertEqual(sum(r['kind']=='Mailbox' for r in designs.values()),33)
        self.assertEqual(sum(r['kind']=='Roof' for r in designs.values()),32)
        self.assertEqual(designs['FtrPostSimple']['unlock'],'Tent')
        self.assertEqual(designs['HouseRoofPA04StandardA']['name'],'red tile roof')
        self.assertEqual(designs['HouseRoofPA04StandardA']['unlock'],'Initial House')
        self.assertEqual({r['price'] for r in designs.values()},{5000})
        self.assertEqual(len({r['source_id'] for r in designs.values()}),402)
        assets={e['asset'] for r in designs.values() for e in r['artwork']}
        self.assertEqual(len(assets),402)
        release=local_manifest(sheet.BUNDLE)
        self.assertTrue(assets <= {a for d in release['archives'].values() for a in d['assets']})
        self.assertEqual(sheet.variants('house_exteriors','FtrPostSimple'),designs['FtrPostSimple']['artwork'])
        self.assertEqual(set(sheet.collection_artwork('house_exteriors')),set(designs))

    def test_roof_and_mailbox_source_rows_unchanged(self):
        import hashlib
        data=json.loads((sheet.BUNDLE/'house-exteriors.json').read_bytes())
        prior=sorted(r for r in data['rows'] if r[2] in ('Mailbox','Roof'))
        self.assertEqual(len(prior),65)
        digest=hashlib.sha256(json.dumps(prior,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
        self.assertEqual(digest,'687a2dc123a80952152b3682504bf367d296577c858797fde9a663deb53c00ee')

    def test_all_previous_exterior_source_rows_unchanged(self):
        import hashlib
        data=json.loads((sheet.BUNDLE/'house-exteriors.json').read_bytes())
        prior=sorted(r for r in data['rows'] if r[2]!='Siding')
        self.assertEqual(len(prior),188)
        digest=hashlib.sha256(json.dumps(prior,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
        self.assertEqual(digest,'a5de2ec72c171ad1587f087d0c82fa066e365d95fff0ff45657c606ccbf9459c')


class OptionalGatheringTests(unittest.TestCase):
    def test_gathering_source_digest_and_artwork(self):
        from app import materials
        from app.artwork_archives import local_manifest
        items=materials.items()
        self.assertEqual(len(items),64)
        self.assertEqual(sum(r['kind']=='Mushrooms' for r in items.values()),5)
        self.assertEqual(items['material-2505']['name'],'gold nugget')
        self.assertEqual(items['material-2505']['sell'],10000)
        self.assertEqual(items['material-2505']['stack'],30)
        self.assertEqual(items['material-3548']['name'],'rainbow feather')
        self.assertEqual(items['material-3548']['season'],'Festivale')
        self.assertEqual(items['material-3280']['sell'],16000)
        self.assertEqual(len({r['source_id'] for r in items.values()}),64)
        assets={e['asset'] for r in items.values() for e in r['artwork']}
        self.assertEqual(len(assets),128)
        release=local_manifest(sheet.BUNDLE)
        self.assertTrue(assets <= {a for d in release['archives'].values() for a in d['assets']})
        self.assertEqual(sheet.variants('materials','material-2505'),items['material-2505']['artwork'])
        self.assertEqual(set(sheet.collection_artwork('materials')),set(items))
        overlay=json.loads((sheet.BUNDLE/'spreadsheet-catalog.json').read_bytes())
        with self.assertRaises(ValueError):
            materials.build(dict(overlay,workbook_sha256='changed'),sheet.index())
        overlay['records'].append(dict(category='goods',name='gold nugget',metadata={'official_name':'gold nugget'}))
        with self.assertRaisesRegex(ValueError,'overlaps'):
            materials.build(overlay,sheet.index())


class OptionalParadiseTests(unittest.TestCase):
    def test_exact_source_requests_and_existing_client_artwork(self):
        from app import paradise, villagers
        from app.artwork_archives import local_manifest
        requests=paradise.requests()
        roster=villagers.roster()
        self.assertEqual(len(requests),413)
        self.assertEqual(set(roster)-set(requests),set(paradise.EXCLUDED))
        self.assertEqual(requests['brd09']['name'],'Ace')
        self.assertEqual(requests['brd09']['request'],"The Fishin' Hole")
        self.assertEqual(requests['brd09']['source_id'],'yrzvoz4kNmqN8N2pX')
        self.assertEqual(len({r['source_id'] for r in requests.values()}),413)
        self.assertTrue(all(r['name']==roster[k]['name'] and r['artwork']==roster[k]['artwork'][:2]
                            for k,r in requests.items()))
        assets={e['asset'] for r in requests.values() for e in r['artwork']}
        self.assertEqual(len(assets),826)
        release=local_manifest(sheet.BUNDLE)
        self.assertTrue(assets <= {a for d in release['archives'].values() for a in d['assets']})
        self.assertEqual(sheet.variants('paradise','brd09'),requests['brd09']['artwork'])
        self.assertEqual(set(sheet.collection_artwork('paradise')),set(requests))
        overlay=json.loads((sheet.BUNDLE/'spreadsheet-catalog.json').read_bytes())
        with self.assertRaises(ValueError):
            paradise.build(dict(overlay,workbook_sha256='changed'),sheet.index())


    def test_exact_detail_coverage_and_source_furniture_pairs(self):
        from app import paradise
        requests=paradise.requests()
        ace=requests['brd09']
        self.assertEqual(ace['thought'],"I want a place where I can fish to my heart's content.")
        self.assertEqual(ace['song'],'To the Edge')
        self.assertEqual(ace['furniture'],[
            dict(internal_id='3064',name='cooler box'),
            dict(internal_id='13637',name='outdoor folding chair'),
            dict(internal_id='13347',name='yacht')])
        self.assertTrue(all(r['thought'] and r['song'] and r['furniture'] for r in requests.values()))
        self.assertEqual(len({r['song'] for r in requests.values()}),107)
        self.assertEqual(sum(len(r['furniture']) for r in requests.values()),1159)
        self.assertEqual(len({f['internal_id'] for r in requests.values() for f in r['furniture']}),691)
        self.assertEqual(len(requests['dog06']['furniture']),1)
        with tempfile.TemporaryDirectory() as folder:
            bundle=Path(folder)
            data=json.loads((sheet.BUNDLE/'paradise-details.json').read_bytes())
            data['rows'][0][1]='Changed thought bubble'
            (bundle/'paradise-details.json').write_text(json.dumps(data),encoding='utf-8')
            with self.assertRaisesRegex(ValueError,'source reconciliation'):
                paradise.detail_rows(bundle)


class OptionalSupplyTests(unittest.TestCase):
    def test_source_inventory_prices_and_artwork(self):
        from app import supplies, materials
        from app.artwork_archives import local_manifest
        from collections import Counter
        items=supplies.items()
        self.assertEqual(len(items),44)
        self.assertEqual(Counter(r['kind'] for r in items.values()),supplies.GROUPS)
        self.assertEqual(len({r['source_id'] for r in items.values()}),44)
        self.assertFalse({r['name'].casefold() for r in items.values()} &
                         {r['name'].casefold() for r in materials.items().values()})
        self.assertEqual(items['supply-7698']['buy'],160)
        self.assertEqual(items['supply-7698']['sell'],40)
        self.assertEqual(items['supply-5851']['exchange'],2000)
        self.assertEqual(items['supply-5851']['currency'],'Nook Miles')
        self.assertEqual(items['supply-14820']['exchange'],2200)
        self.assertEqual(items['supply-14820']['currency'],'Poki')
        self.assertIsNone(items['supply-7734']['buy'])
        self.assertIsNone(items['supply-7734']['sell'])
        self.assertEqual(items['supply-7734']['stack'],1000)
        assets={e['asset'] for r in items.values() for e in r['artwork']}
        self.assertEqual(len(assets),88)
        release=local_manifest(sheet.BUNDLE)
        self.assertTrue(assets <= {a for d in release['archives'].values() for a in d['assets']})
        self.assertEqual(sheet.variants('supplies','supply-7698'),items['supply-7698']['artwork'])
        self.assertEqual(set(sheet.collection_artwork('supplies')),set(items))
        overlay=json.loads((sheet.BUNDLE/'spreadsheet-catalog.json').read_bytes())
        with self.assertRaises(ValueError):
            supplies.build(dict(overlay,workbook_sha256='changed'),sheet.index())
        overlay['records'].append(dict(category='goods',name='fish bait',metadata={'official_name':'fish bait'}))
        with self.assertRaisesRegex(ValueError,'overlaps'):
            supplies.build(overlay,sheet.index())


class CurrentCollectionCoverageTests(unittest.TestCase):
    def test_optional_source_mappings_reject_wrong_keys_and_duplicate_ids(self):
        from app.verify_installation import expected_catalog
        from scripts.audit_current_coverage import optional_index
        _,_,optional=expected_catalog()
        overlay=json.loads((sheet.BUNDLE/'spreadsheet-catalog.json').read_bytes())
        ids={i for r in overlay['records'] for i in r['metadata']['workbook_fields']['Unique Entry ID']}
        indexed,summaries=optional_index(optional,ids)
        self.assertEqual(len(indexed),1013)
        self.assertEqual(sum(r['source_rows'] for r in summaries.values()),1430)
        import copy
        changed=copy.deepcopy(optional)
        changed['supplies']['supply-4549']['source_id']=next(iter(ids))
        with self.assertRaisesRegex(ValueError,'Duplicate current source identity'):
            optional_index(changed,ids)
        changed=copy.deepcopy(optional)
        changed['house_exteriors']['HouseWallNBLogF']['name']='wrong name'
        with self.assertRaisesRegex(ValueError,'Optional source/key coverage differs'):
            optional_index(changed,ids)
        changed=copy.deepcopy(optional)
        changed['villagers']['brd09']['name']='wrong villager'
        with self.assertRaisesRegex(ValueError,'Villager filename/name coverage differs'):
            optional_index(changed,ids)


class OptionalCollectionRegistryTests(unittest.TestCase):
    def test_registry_artwork_and_build_match_all_runtime_categories(self):
        from app import optional_collections
        from app.verify_installation import expected_catalog
        _,_,optional=expected_catalog()
        self.assertEqual(set(optional_collections.PROVIDERS),set(optional))
        self.assertEqual(set(optional_collections.ICONS),set(optional))
        self.assertEqual(set(optional_collections.STYLES),set(optional))
        for category,items in optional.items():
            self.assertEqual(optional_collections.records(category),items)
            self.assertEqual(sheet.STYLE_OPTIONS[category],optional_collections.STYLES[category])
            self.assertEqual(sheet.collection_artwork(category),{k:r['artwork'] for k,r in items.items()})
            self.assertEqual(sheet.variants(category,'missing-test-key'),[])
        self.assertIsNone(optional_collections.records('fish'))

    def test_registry_insert_preserves_existing_catalog_and_is_idempotent(self):
        from app import optional_collections
        with tempfile.TemporaryDirectory() as folder:
            db_path=Path(folder)/'test.sqlite3'
            with sqlite3.connect(db_path) as db:
                db.execute('CREATE TABLE catalog_items(category TEXT,name TEXT,position INTEGER,price INTEGER,metadata TEXT,PRIMARY KEY(category,name))')
            self.assertEqual(optional_collections.install(db_path),1421)
            with sqlite3.connect(db_path) as db:
                before=db.execute('SELECT * FROM catalog_items ORDER BY category,name').fetchall()
            self.assertEqual(optional_collections.install(db_path),0)
            with sqlite3.connect(db_path) as db:
                self.assertEqual(db.execute('SELECT * FROM catalog_items ORDER BY category,name').fetchall(),before)


class OptionalSourceValidationTests(unittest.TestCase):
    def test_pinned_ledger_rejects_changed_sheet_fingerprint_and_rows(self):
        from app.optional_source import load_ledger, digest, WORKBOOK_SHA256
        from pathlib import Path
        import tempfile
        rows=[['b','Second'],['a','First']]
        source=dict(workbook_sha256=WORKBOOK_SHA256,sheet='Example',rows=rows)
        overlay=dict(workbook_sha256=WORKBOOK_SHA256)
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            path=root/'example.json'
            def load(data, overlay=overlay):
                path.write_text(json.dumps(data),encoding='utf-8')
                return load_ledger(root,'example.json','Example',digest(rows),'source reconciliation',overlay=overlay)
            self.assertEqual(load(source),(source,rows))
            self.assertEqual(load(dict(source,rows=list(reversed(rows))))[1],list(reversed(rows)))
            for changed in (dict(source,sheet='Wrong'),dict(source,workbook_sha256='wrong'),
                            dict(source,rows=[['b','Changed'],['a','First']])):
                with self.assertRaisesRegex(ValueError,'source reconciliation'):
                    load(changed)
            with self.assertRaisesRegex(ValueError,'source reconciliation'):
                load(source,dict(workbook_sha256='wrong'))

    def test_artwork_and_inventory_validation_remain_exact(self):
        from app.optional_source import HOST, artwork_asset, inventory_artwork, retained_item_names
        import hashlib
        urls=[HOST+'MenuIcon/Test.png',HOST+'FtrIcon/Test.png']
        assets=[hashlib.sha256(u.encode()).hexdigest() for u in urls]
        art={'urls':dict(zip(assets,urls))}
        self.assertEqual(inventory_artwork(art,'Test','Test','missing source'),
                         [dict(style='inventory',asset=assets[0]),dict(style='storage',asset=assets[1])])
        art['urls'][assets[1]]='wrong'
        with self.assertRaisesRegex(ValueError,'missing source'):
            artwork_asset(art,urls[1],'missing source')
        self.assertEqual(retained_item_names({'records':[
            dict(category='diy',name='recipe',metadata={'official_name':'Example'}),
            dict(category='goods',name='key',metadata={'official_name':'Item'})]}),{'item'})
