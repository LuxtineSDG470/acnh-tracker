"""Hexadecimal classification foundation; no replacement of permanent IDs."""
import unittest
from app import entity_schema as s, entity_codec as c
from app.catalog import CATEGORIES
from app.identity import permanent_id
from app.events import INFO
from app import visitors, journal


class EntitySchemaTests(unittest.TestCase):
    def test_full_source_inventory_covers_unselected_fields_and_shared_formulas(self):
        import tempfile
        import zipfile
        from pathlib import Path
        from scripts.audit_encoding_inventory import source_inventory
        workbook='<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Fish" r:id="rId1"/></sheets></workbook>'
        rels='<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>'
        sheet='<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>Name</t></is></c><c r="B1" t="inlineStr"><is><t>Future field</t></is></c><c r="C1" t="inlineStr"><is><t>Image</t></is></c></row><row r="2"><c r="A2" t="inlineStr"><is><t>Test</t></is></c><c r="B2"><v>0</v></c><c r="C2" t="str"><f t="shared" si="1" ref="C2:C3">IMAGE("example")</f><v>cached</v></c></row><row r="3"><c r="A3" t="inlineStr"><is><t>Other</t></is></c><c r="B3"/><c r="C3" t="str"><f t="shared" si="1"/></c></row></sheetData></worksheet>'
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'source.xlsx'
            def write(xml):
                with zipfile.ZipFile(path,'w') as book:
                    book.writestr('xl/workbook.xml',workbook)
                    book.writestr('xl/_rels/workbook.xml.rels',rels)
                    book.writestr('xl/worksheets/sheet1.xml',xml)
            write(sheet)
            report=source_inventory(path)
            self.assertEqual(report['counts']['named_rows'],2)
            self.assertEqual(report['counts']['distinct_fields'],3)
            self.assertEqual(report['counts']['explicit_cells'],6)
            self.assertEqual(report['counts']['populated_cells'],5)
            self.assertEqual(report['counts']['formula_cells'],2)
            self.assertEqual(report['counts']['shared_formula_followers'],1)
            self.assertEqual(report['fields']['Future field']['type:n'],1)
            self.assertEqual(report['fields']['Image']['shared_formula_followers'],1)
            self.assertFalse(report['encoded'])
            write(sheet.replace('<v>0</v>','<v>1</v>'))
            self.assertNotEqual(source_inventory(path)['cell_inventory_sha256'],report['cell_inventory_sha256'])
            write(sheet.replace('Future field','Name'))
            with self.assertRaisesRegex(ValueError,'Duplicate source header'):
                source_inventory(path)
            write(sheet.replace('r="B2"','r="D2"'))
            with self.assertRaisesRegex(ValueError,'Unlabeled cell'):
                source_inventory(path)

    def test_presentation_inventory_covers_card_rules_without_claiming_conversion(self):
        from scripts.audit_encoding_inventory import audit_encoding_inventory
        report=audit_encoding_inventory()
        self.assertFalse(report['workbook_reopened'])
        self.assertIsNone(report['source'])
        self.assertFalse(report['full_encoding_complete'])
        presentation=report['presentation']
        card=presentation['templates']['app/templates/_item_card.html']
        self.assertIn('item_card',card['macros'])
        self.assertGreater(card['nodes']['If'],0)
        self.assertGreater(card['nodes']['For'],0)
        self.assertEqual(presentation['registries']['CARD_FIELDS'],s.CARD_FIELDS)
        self.assertEqual(presentation['registries']['FILTER_SCHEMA'],s.FILTER_SCHEMA)
        self.assertFalse(presentation['semantic_rule_conversion_complete'])

    def test_month_projection_preserves_legacy_text_and_unknown_values(self):
        from app.display import available_months, availability_mask
        for raw in ('000000000000','100000000001','111111111111',None,'bad',123,[], '11111111111x'):
            with self.subTest(raw=raw):
                metadata={'months':{'north':raw}}
                expected=raw if isinstance(raw,str) and len(raw)==12 and set(raw)<={'0','1'} else None
                self.assertEqual(available_months(metadata,'north'),expected)
                self.assertEqual(availability_mask(metadata,'north'),int(expected[::-1],2) if expected is not None else None)
                self.assertIsNone(availability_mask(metadata,'south'))
        self.assertIsNone(availability_mask({'months':None},'north'))

    def test_browser_filter_schema_matches_runtime_registry(self):
        from app.collection_view import FILTER_KEYS
        from app.display import configure_presentation
        from jinja2 import Environment
        env=Environment()
        configure_presentation(env)
        self.assertEqual(env.globals['filter_schema']['categories'],tuple(s.CATEGORIES))
        self.assertEqual(env.globals['filter_schema']['fields'],FILTER_KEYS)
        self.assertEqual(FILTER_KEYS,('q','month','status','season','sort','hemisphere','variation',*s.FACETS))
        self.assertNotIn('limit',FILTER_KEYS)
        self.assertNotIn('view',FILTER_KEYS)

    def test_shared_shadow_labels_keep_historical_codes(self):
        from app.display import display_metadata
        for i,(raw,label) in enumerate(zip(
                ('1','2','3','4','5','6','4 (Fin)','6 (Fin)','Narrow'),
                ('Tiny','Small','Medium','Large','Huge','Massive','Large (Fin)','Massive (Fin)','Narrow')),1):
            self.assertEqual(display_metadata('fish',{'size':raw})['size'],label)
            for value in (raw,label):
                self.assertEqual(c.decode(c.encode('fish',{'size':value}))['values']['shadow'],i)
        self.assertEqual(display_metadata('fish',{'size':'unknown'})['size'],'unknown')
        self.assertIsNone(c.decode(c.encode('fish',{'size':'unknown'}))['values']['shadow'])

    def test_diy_subtype_label_and_icon_equivalence(self):
        from app.display import display_metadata
        expected=(('tool','Tool','🧰'),('houseware','Houseware','🏠'),
                  ('misc','Miscellaneous','📦'),('wallMounted','Wall-mounted','🧱'),
                  ('wallpaperFlooringRug','Wallpaper / Flooring / Rug','🧵'),
                  ('Ceiling Decor','Ceiling decor','💡'),('equipment','Equipment','👕'),
                  ('other','Other','🪵'),('savory','Savory cooking','🍲'),
                  ('sweet','Sweet cooking','🍰'),('cooking','Cooking','🍳'))
        for i,(raw,label,icon) in enumerate(expected,1):
            for version in (1,2):
                self.assertEqual(c.decode(c.encode('diy',{'type':raw},version))['subtype'],i)
            self.assertEqual(display_metadata('diy',{'type':raw})['type'],label)
            self.assertEqual(s.RECIPE_ICONS[label],icon)
        self.assertEqual(c.decode(c.encode('diy',{'type':'unknown'}))['subtype'],0)
        self.assertEqual(display_metadata('diy',{'type':'unknown'})['type'],'unknown')

    def test_schedule_projection_uses_same_monthly_hours(self):
        from datetime import datetime
        from app.display import catch_schedule, prepare_card_availability
        from app.dashboard import critter_entry
        meta={'months':{'north':'100000000001','south':'000000000000'},
              'time':'9 PM - 4 AM','time_by_month':{'north':{'12':'All day','2':'8 AM - 5 PM'}}}
        for hemisphere in ('north','south'):
            item={'meta':meta}
            prepare_card_availability(item,'fish',hemisphere,datetime(2026,12,1,12),1)
            dashboard=critter_entry('fish','Example',meta,hemisphere)
            self.assertEqual(item['catch_schedule'],catch_schedule(meta,hemisphere))
            self.assertEqual(item['catch_schedule'],dashboard['schedule'])
            self.assertEqual(item['available_now'],hemisphere=='north')
            self.assertEqual(dashboard['hours_by_month'][11],'All day' if hemisphere=='north' else '9 PM - 4 AM')
            self.assertEqual(dashboard['schedule'][1],[])
        self.assertEqual(critter_entry('fish','Unknown',{},'north')['hours_by_month'],['']*12)

    def test_compact_encoding_preserves_both_schema_versions(self):
        lengths=set()
        for version in (1,2):
            for category in s.CLASSIFICATIONS:
                for meta in ({},{'forgery':False,'months':{'north':'000000000000'},
                                 'size':'4 (Fin)','workbook_fields':{'DIY':['Yes']}}):
                    code=c.encode(category,meta,version)
                    blob=c.compact_code(code)
                    lengths.add(len(code)%2)
                    self.assertEqual(len(blob),(len(code)+1)//2)
                    self.assertEqual(c.expand_code(blob),code)
                    with self.assertRaises(ValueError):
                        c.expand_code(blob+b'\\x00')
                    with self.assertRaises(ValueError):
                        c.expand_code(blob[:-1])
                    if len(code)%2:
                        with self.assertRaises(ValueError):
                            c.expand_code(blob[:-1]+bytes([blob[-1]|1]))
        self.assertEqual(lengths,{0,1})
        for bad in (b'',b'\\xff'*8,'not bytes',None):
            with self.assertRaises(ValueError):
                c.expand_code(bad)
        with self.assertRaises(ValueError):
            c.compact_code('bad')

    def test_compact_audit_reports_payload_not_database_size(self):
        report=c.audit_rows([('fish','test',{}),('art','test',{'forgery':False})])
        codes=[c.encode('fish',{}),c.encode('art',{'forgery':False})]
        self.assertEqual(report['hex_payload_bytes'],sum(map(len,codes)))
        self.assertEqual(report['compact_payload_bytes'],sum((len(code)+1)//2 for code in codes))

    def test_persistent_entity_index_refresh_is_idempotent_and_repairs_changes(self):
        import json
        import sqlite3
        from contextlib import closing
        from app.encoded_catalog import refresh, verify_index
        with closing(sqlite3.connect(':memory:')) as db:
            db.execute('CREATE TABLE catalog_items(category TEXT,name TEXT,position INTEGER DEFAULT 0,price INTEGER,metadata TEXT,PRIMARY KEY(category,name))')
            db.execute('CREATE TABLE owned_items(user_id INTEGER,category TEXT,name TEXT)')
            db.execute("INSERT INTO owned_items VALUES(1,'fish','A')")
            original={'months':{'north':'000000000000'},'location':'Pier'}
            db.executemany('INSERT INTO catalog_items(category,name,metadata) VALUES(?,?,?)',[
                ('fish','A',json.dumps(original)),('art','B','{"forgery":false}'),
                ('custom','C','{}')])
            db.commit()
            with db:
                first=refresh(db)
            self.assertEqual((first['rows'],first['updated'],first['removed']),(3,3,0))
            with db:
                self.assertEqual(refresh(db)['updated'],0)
            self.assertEqual(verify_index(db)['rows'],2)
            blob=db.execute("SELECT classification FROM catalog_encoded_records WHERE name='A'").fetchone()[0]
            self.assertEqual(c.decode(c.expand_code(blob))['values']['north_months'],0)
            with db:
                db.execute("UPDATE catalog_encoded_records SET classification=X'00' WHERE name='A'")
                db.execute("DELETE FROM catalog_items WHERE name='B'")
                db.execute("INSERT INTO catalog_items(category,name,metadata) VALUES('bugs','D','{}')")
                db.execute("UPDATE catalog_items SET metadata='{}' WHERE name='A'")
            with self.assertRaises(ValueError):
                verify_index(db)
            with db:
                second=refresh(db)
            self.assertEqual((second['rows'],second['updated'],second['removed']),(3,2,1))
            self.assertEqual(verify_index(db)['rows'],2)
            self.assertEqual(db.execute('SELECT * FROM owned_items').fetchall(),[(1,'fish','A')])
            self.assertEqual(db.execute("SELECT metadata FROM catalog_items WHERE name='A'").fetchone()[0],'{}')

    def test_entity_index_refresh_rolls_back_on_invalid_metadata(self):
        import sqlite3
        from contextlib import closing
        from app.encoded_catalog import refresh
        with closing(sqlite3.connect(':memory:')) as db:
            db.execute('CREATE TABLE catalog_items(category TEXT,name TEXT,position INTEGER DEFAULT 0,price INTEGER,metadata TEXT,PRIMARY KEY(category,name))')
            db.execute("INSERT INTO catalog_items(category,name,metadata) VALUES('fish','A','{}')")
            with db:
                refresh(db)
            saved=db.execute('SELECT * FROM catalog_encoded_records').fetchall()
            with db:
                db.execute("UPDATE catalog_items SET metadata='[]' WHERE name='A'")
            with self.assertRaises(ValueError), db:
                refresh(db)
            self.assertEqual(db.execute('SELECT * FROM catalog_encoded_records').fetchall(),saved)

    def test_source_stamp_migration_and_verified_month_authority(self):
        import json
        import sqlite3
        from contextlib import closing
        from app.encoded_catalog import refresh, verify_index
        from app.entity_index import source_matches
        from app.display import availability_mask
        meta={'months':{'north':'100000000001','south':'000000000000'}}
        raw=json.dumps(meta)
        payload=c.compact_code(c.encode('fish',meta))
        with closing(sqlite3.connect(':memory:')) as db:
            db.executescript("""CREATE TABLE catalog_items(category TEXT,name TEXT,position INTEGER DEFAULT 0,price INTEGER,metadata TEXT,PRIMARY KEY(category,name));
                CREATE TABLE catalog_entity_index(category TEXT,name TEXT,payload BLOB,PRIMARY KEY(category,name)) WITHOUT ROWID;""")
            db.execute('INSERT INTO catalog_items(category,name,metadata) VALUES(?,?,?)',('fish','A',raw))
            db.execute('INSERT INTO catalog_entity_index VALUES(?,?,?)',('fish','A',payload))
            with db:
                self.assertEqual(refresh(db)['updated'],1)
            self.assertIsNone(db.execute("SELECT 1 FROM sqlite_master WHERE name='catalog_entity_index'").fetchone())
            blob,stamp=db.execute('SELECT classification,classification_stamp FROM catalog_encoded_records').fetchone()
            self.assertTrue(source_matches(raw,blob,stamp))
            self.assertEqual(verify_index(db)['stamp_bytes'],32)
            self.assertEqual(availability_mask(meta,'north',payload=blob,category='fish',verified=source_matches(raw,blob,stamp)),2049)
            # Valid but stale payloads, changed source or damaged stamps are not trusted.
            changed={'months':{'north':'111111111111'}}
            for candidate,source,proof in ((blob,json.dumps(changed),stamp),
                    (c.compact_code(c.encode('fish',changed)),raw,stamp),
                    (blob,raw,b'bad'),(None,raw,stamp)):
                self.assertFalse(source_matches(source,candidate,proof))
                parsed=json.loads(source)
                self.assertEqual(availability_mask(parsed,'north',payload=candidate,category='fish',
                    verified=source_matches(source,candidate,proof)),availability_mask(parsed,'north'))
            with db:
                db.execute("UPDATE catalog_encoded_records SET classification_stamp=X'00'")
                self.assertEqual(refresh(db)['updated'],1)
            self.assertEqual(verify_index(db)['rows'],1)
            with db:
                self.assertEqual(refresh(db)['updated'],0)

    def test_encoded_seasons_prefer_valid_index_and_preserve_fallback(self):
        from unittest.mock import patch
        from app.display import availability_mask, encoded_months
        meta={'months':{'north':'100000000001','south':'000000000000'}}
        blob=c.compact_code(c.encode('fish',meta))
        # Warm the decoder cache independently of the raw month parser.
        self.assertIsNotNone(encoded_months(blob,'fish'))
        with patch('app.display.month_mask',side_effect=AssertionError('raw fallback')):
            self.assertEqual(availability_mask(meta,'north',payload=blob,category='fish'),2049)
            self.assertEqual(availability_mask(meta,'south',payload=blob,category='fish'),0)
        for candidate in (None,b'bad',c.compact_code(c.encode('bugs',meta)),
                          c.compact_code(c.encode('fish',meta,1)),
                          c.compact_code(c.encode('fish',{'months':{'north':'111111111111'}}))):
            self.assertEqual(availability_mask(meta,'north',payload=candidate,category='fish'),2049)
        for raw in (None,'bad','000000000000','111111111111'):
            changed={'months':{'north':raw}}
            self.assertEqual(availability_mask(changed,'north',payload=blob,category='fish'),
                             availability_mask(changed,'north'))

    def test_indexed_seasonal_cards_filters_and_dashboard_agree(self):
        from datetime import datetime
        from app.display import prepare_card_availability
        from app.dashboard import critter_entry
        from app.collection_view import filter_items
        for category in s.CRITTERS:
            for raw in (None,'000000000000','100000000001','111111111111'):
                meta={'months':{'north':raw,'south':'010000000000'},'time':'All day'}
                blob=c.compact_code(c.encode(category,meta))
                for hemi in ('north','south'):
                    plain=dict(category=category,name='Example',owned=False,meta=meta)
                    indexed=dict(plain,entity_payload=blob)
                    for month in ('all','1','2','12'):
                        for season in ('all','new','leaving'):
                            args=dict(q='',status='all',month=month,season=season,hemi=hemi,
                                      variant_progress={},variant_filter='all')
                            self.assertEqual(bool(filter_items([plain],**args)),bool(filter_items([indexed],**args)))
                    for item in (plain,indexed):
                        prepare_card_availability(item,category,hemi,datetime(2026,12,1,12),1)
                    self.assertEqual({k:v for k,v in indexed.items() if k!='entity_payload'},plain)
                    self.assertEqual(critter_entry(category,'Example',meta,hemi,payload=blob),
                                     critter_entry(category,'Example',meta,hemi))

    def test_indexed_creature_attributes_use_exact_fields_without_label_loss(self):
        from app.display import display_metadata,indexed_critter_fields
        from app.dashboard import critter_entry
        fixtures=(
            ('fish',{'location':'Pier','size':'4 (Fin)','rarity':'Rare','catches':0},
             {'habitat':(3,'Pier'),'shadow':(7,'Large (Fin)'),'rarity':(5,'Rare'),'catches':(0,0)}),
            ('bugs',{'weather':'Rain only','rarity':'Common','catches':25},
             {'weather':(3,'Rain only'),'rarity':(1,'Common'),'catches':(25,25)}),
            ('deepsea',{'movement':'Very fast','rarity':'Very Rare','catches':100},
             {'movement':(6,'Very fast'),'rarity':(6,'Very Rare'),'catches':(100,100)}),
        )
        for category,meta,expected in fixtures:
            blob=c.compact_code(c.encode(category,meta))
            self.assertEqual(c.decode_compact(blob),c.decode(c.expand_code(blob)))
            self.assertEqual(indexed_critter_fields(category,meta,blob),expected)
            self.assertEqual(display_metadata(category,meta,payload=blob),display_metadata(category,meta))
            for hemi in ('north','south'):
                self.assertEqual(critter_entry(category,'Test',meta,hemi,payload=blob),
                                 critter_entry(category,'Test',meta,hemi))
            for bad in (None,b'bad',c.compact_code(c.encode(category,meta,1)),
                        c.compact_code(c.encode('art',{}))):
                self.assertEqual(indexed_critter_fields(category,meta,bad),{})
                self.assertEqual(display_metadata(category,meta,payload=bad),display_metadata(category,meta))
        meta={'size':'4 (Fin)','location':'Pier','rarity':'Rare','catches':0}
        blob=c.compact_code(c.encode('fish',meta))
        for changed in ({'size':'6','location':'Custom location','rarity':'Unknown','catches':'0'},
                        {'size':'Large (Fin)','location':'Pier','rarity':'Rare','catches':False},
                        {'size':'Unknown','catches':None}):
            self.assertEqual(display_metadata('fish',changed,payload=blob),display_metadata('fish',changed))
            self.assertNotIn('catches',indexed_critter_fields('fish',changed,blob))
        self.assertEqual(indexed_critter_fields('fish',meta,blob)['catches'],(0,0))

    def test_indexed_subtypes_preserve_all_labels_and_group_order(self):
        from app.display import display_metadata,indexed_subtype
        from app.collection_view import kind_groups
        for category,(key,choices) in s.SUBTYPES.items():
            if category not in s.CATEGORIES:
                continue
            items=[]
            for label in reversed(choices):
                meta={key:label}
                payload=c.compact_code(c.encode(category,meta))
                self.assertEqual(indexed_subtype(category,meta,payload),label)
                self.assertEqual(display_metadata(category,meta,payload=payload),display_metadata(category,meta))
                for stale in ({key:'custom'},{}, {key:None}):
                    self.assertIsNone(indexed_subtype(category,stale,payload))
                    self.assertEqual(display_metadata(category,stale,payload=payload),display_metadata(category,stale))
                for bad in (None,b'bad',c.compact_code(c.encode(category,meta,1))):
                    self.assertIsNone(indexed_subtype(category,meta,bad))
                items.append(dict(name=label,meta=meta,entity_payload=payload))
            if category in s.KIND_GROUPS:
                expected=[(title,[kind]) for kind,title in s.KIND_GROUPS[category]]
                self.assertEqual([(title,[r['name'] for r in rows]) for title,rows in kind_groups(category,items)],expected)
                fallback=[dict(item,entity_payload=None) for item in items]
                self.assertEqual([(title,[r['name'] for r in rows]) for title,rows in kind_groups(category,fallback)],expected)

    def test_indexed_noncritter_display_fields_preserve_raw_types(self):
        from app.display import display_metadata,indexed_display_fields
        for category,meta,expected in (
            ('art',{'forgery':False},{'forgery':(0,False)}),
            ('art',{'forgery':True},{'forgery':(1,True)}),
            ('villagers',{'kind':'Wolf'},{'species':(35,'Wolf')}),
            ('diy',{'type':'tool','recipes_to_unlock':0},{'recipes_to_unlock':(0,0)}),
            ('materials',{'material_stack':30,'material_sell':200},{'material_stack':(30,30),'material_sell':(200,200)}),
            ('supplies',{'exchange_price':500},{'exchange_price':(500,500)})):
            payload=c.compact_code(c.encode(category,meta))
            self.assertEqual(indexed_display_fields(category,meta,payload),expected)
            self.assertEqual(display_metadata(category,meta,payload=payload),display_metadata(category,meta))
            self.assertEqual(indexed_display_fields(category,{},payload),{})
        for category,meta in (('art',{'forgery':0}),('diy',{'recipes_to_unlock':'0'}),
                              ('materials',{'material_stack':True}),('villagers',{'kind':'Custom'})):
            payload=c.compact_code(c.encode(category,meta))
            self.assertEqual(indexed_display_fields(category,meta,payload),{})
            self.assertEqual(display_metadata(category,meta,payload=payload),display_metadata(category,meta))

    def test_all_collection_and_reference_classes_have_unique_codes(self):
        self.assertEqual(set(s.CATEGORIES),set(CATEGORIES))
        self.assertEqual(len(s.CLASSIFICATIONS),len(s.BY_CODE))
        self.assertEqual(len(s.WORKBOOK_SHEETS),40)
        self.assertLessEqual(set(s.WORKBOOK_SHEETS.values()),set(s.CLASSIFICATIONS))
        for category,code in s.CLASSIFICATIONS.items():
            self.assertIn(code>>4,s.FAMILIES)
            self.assertLessEqual(len(s.SUBTYPES.get(category,('',()))[1]),15)
            self.assertLessEqual(len(s.V1_PROFILES[category]),8)
            self.assertLessEqual(len(s.PROFILES[category]),16)
            encoded=c.encode(category,{})
            self.assertTrue(encoded.startswith(f'{code:02X}0'))
            self.assertEqual(c.decode(encoded)['category'],category)

    def test_runtime_registry_preserves_historical_orders_and_capabilities(self):
        from app import catalog, spreadsheet, optional_collections, variation_identity
        from app.collection_view import KIND_GROUPS
        from app.dashboard import CRITTERS
        from scripts.import_spreadsheet import BASE, NEW
        original=('fish','bugs','deepsea','fossil','art','diy','garden','gyroid','music','miles')
        expanded=('reactions','photos','posters','wallpaper','flooring','rugs','fencing','cards','furniture','clothing','goods')
        optional=('villagers','construction','special_npcs','house_exteriors','materials','paradise','supplies')
        self.assertEqual(tuple(catalog.CATEGORIES),original+expanded+optional)
        self.assertEqual(tuple(BASE),original)
        self.assertEqual(tuple(NEW),expanded)
        self.assertEqual(tuple(optional_collections.PROVIDERS),optional)
        self.assertEqual(catalog.EXPANDED,frozenset(expanded+optional))
        self.assertEqual(CRITTERS,original[:3])
        self.assertEqual(variation_identity.CATEGORIES,
                         frozenset(('gyroid','photos','fencing','furniture','clothing','goods')))
        self.assertEqual(tuple(spreadsheet.STYLE_OPTIONS),
                         original[:3]+('music','clothing','garden','art')+optional+
                         ('fossil','diy','gyroid','reactions','photos','posters','wallpaper','flooring','rugs','fencing','cards','furniture','goods'))
        self.assertNotIn('miles',spreadsheet.STYLE_OPTIONS)
        self.assertNotIn('miles',spreadsheet.preferences('{"miles":"item"}'))
        self.assertEqual(set(catalog.ICONS),set(catalog.CATEGORIES))
        self.assertEqual(KIND_GROUPS['house_exteriors'],
                         (('Mailbox','Mailboxes'),('Roof','Roofs'),('Door','Doors'),('Siding','Siding')))
        for category,(module,_,icon) in optional_collections.PROVIDERS.items():
            self.assertEqual(module.STYLES,spreadsheet.STYLE_OPTIONS[category])
            self.assertEqual(icon,catalog.ICONS[category])
        self.assertEqual(NEW['furniture'],list(s.SUBTYPES['furniture'][1]))
        self.assertEqual(NEW['clothing'],list(s.SUBTYPES['clothing'][1]))
        self.assertEqual(len(s.WORKBOOK_SHEETS),40)

    def test_fish_flags_and_months_keep_unknown_distinct_from_zero(self):
        meta={'location':'Pier','months':{'north':'100000000001','south':'000000000000'},
              'workbook_fields':{'Surface':['Yes'],'DIY':['No'],'Outdoor':['Yes','No']}}
        code=c.encode('fish',meta)
        d=c.decode(code)
        self.assertEqual(code[:5],'21002')
        self.assertEqual(d['values']['habitat'],3)
        self.assertEqual(d['values']['north_months'],0x801)
        self.assertEqual(d['values']['south_months'],0)
        self.assertEqual(c.month_string(d['values']['north_months']),'100000000001')
        self.assertEqual(d['values']['source_known'],0x11)
        self.assertEqual(d['values']['source_flags'],0x10)
        absent=c.decode(c.encode('fish',{'location':'unrecognized'}))['values']
        self.assertIsNone(absent['habitat'])
        self.assertIsNone(absent['north_months'])
        self.assertEqual(absent['source_known'],0)
        for label,mask in s.HABITATS.items():
            self.assertEqual(c.decode(c.encode('fish',{'location':label}))['values']['habitat'],mask)

    def test_subtypes_and_species_are_not_permanent_ids(self):
        self.assertEqual(c.encode('furniture',{'kind':'Housewares'})[:3],'111')
        self.assertEqual(c.encode('furniture',{'kind':'Wall-mounted'})[:3],'113')
        self.assertEqual(c.encode('furniture',{'kind':'unknown'})[:3],'110')
        self.assertEqual(c.decode(c.encode('villagers',{'kind':'Wolf'}))['values']['species'],35)
        self.assertEqual(c.decode(c.encode('art',{'forgery':False}))['values']['forgery'],0)
        self.assertIsNone(c.decode(c.encode('art',{}))['values']['forgery'])
        self.assertNotEqual(permanent_id('fish','Anchovy'),permanent_id('fish','Sea bass'))
        self.assertEqual(c.encode('fish',{}),c.encode('fish',{'display_name':'Renamed'}))

    def test_reject_malformed_unknown_version_and_invalid_masks(self):
        code=c.encode('fish',{})
        for invalid in ('',code.lower()+'x','FF'+code[2:],code[:3]+'03'+code[5:],
                        code+'0',code[:-1],code[:5]+'FFFF'+code[9:],
                        code[:2]+'F'+code[3:]):
            with self.subTest(code=invalid),self.assertRaises(ValueError):
                c.decode(invalid)
        subtype,values=c.project('fish',{})
        for patch in ({'source_flags':1},{'north_months':4096},{'habitat':0},
                      {'source_known':None},{'north_months':True}):
            with self.subTest(patch=patch),self.assertRaises(ValueError):
                c.pack('fish',subtype,values|patch)
        # Unknown fields cannot contain nonzero payload.
        with self.assertRaises(ValueError):
            c.decode(code[:-1]+'1')

    def test_v1_wire_compatibility_and_extended_v2_properties(self):
        # Known literal from the published v1 format: subtype 0, v1,
        # five present fields, known source mask 0x11, values 0x10.
        meta={'location':'Pier','months':{'north':'100000000001','south':'000000000000'},
              'workbook_fields':{'Surface':['Yes'],'DIY':['No']},
              'size':'4 (Fin)','rarity':'Rare','catches':20}
        old='210011F111080100003'
        self.assertEqual(c.encode('fish',meta,version=1),old)
        decoded=c.decode(old)
        self.assertEqual(decoded['version'],1)
        self.assertEqual(c.pack('fish',decoded['subtype'],decoded['values'],1),old)
        new=c.decode(c.encode('fish',meta))
        self.assertEqual(new['version'],2)
        self.assertEqual({k:new['values'][k] for k in decoded['values']},decoded['values'])
        self.assertEqual(new['values']['shadow'],7)
        self.assertEqual(new['values']['rarity'],5)
        self.assertEqual(new['values']['catches'],20)
        for category in s.CLASSIFICATIONS:
            for version in (1,2):
                code=c.encode(category,{},version)
                d=c.decode(code)
                self.assertEqual(c.pack(category,d['subtype'],d['values'],version),code)

    def test_generic_numeric_projection_rejects_mixed_and_unknown_values(self):
        fields={'Stack Size':['10','10.0'],'Uses':['0'],'Food Power':['NA'],
                'HHA Base Points':['1','2'],'Kit Cost':['65536']}
        values=c.decode(c.encode('furniture',{'workbook_fields':fields}))['values']
        self.assertEqual(values['stack_size'],10)
        self.assertEqual(values['uses'],0)
        for key in ('food_power','hha_points','kit_cost'):
            self.assertIsNone(values[key])
        for raw in (True,-1,1.5,'1.5','NFS','',None):
            self.assertIsNone(c.decode(c.encode('fish',{'catches':raw}))['values']['catches'])
        values=c.decode(c.encode('supplies',{'material_stack':'1000','material_sell':'NA',
                                              'exchange_price':'2000'}))['values']
        self.assertEqual(values['material_stack'],1000)
        self.assertIsNone(values['material_sell'])
        self.assertEqual(values['exchange_price'],2000)
        values=c.decode(c.encode('visitor_activity',{'kind':'daily','start_minute':300,
                                                      'end_minute':1740}))['values']
        self.assertEqual((values['visitor_start'],values['visitor_end']),(300,1740))

    def test_source_rows_keep_variants_reference_and_ownership_separate(self):
        from scripts.entity_source import project_rows
        sheets=[
            ('Housewares',[{'Name':'Test chair','Unique Entry ID':'f1','Body Customize':'Yes','Stack Size':'1'},
                           {'Name':'Test chair','Unique Entry ID':'f2','Body Customize':'No','Stack Size':'2'}]),
            ('Artwork',[{'Name':'Test painting','Unique Entry ID':'a1','Genuine':'Yes'},
                        {'Name':'Test painting','Unique Entry ID':'a2','Genuine':'No'}]),
            ('Plants',[{'Name':'Young plant','Unique Entry ID':'p1'}]),
            ('Other',[{'Name':'Test material','Unique Entry ID':'m1','Stack Size':'10','Sell':'20'},
                      {'Name':'Temporary object','Unique Entry ID':'o1'}]),
            ('Construction',[{'Name':'Test roof','Unique Entry ID':'c1','Category':'Roof'}]),
            ('Seasons and Events',[{'Name':'Birthday','Unique Entry ID':'e1'}])]
        links={
            'f1':('Test chair','baseline_collection',('furniture','Chair'),None),
            'f2':('Test chair','baseline_collection',('furniture','Chair'),None),
            'a1':('Test painting','baseline_collection',('art','Painting'),None),
            'a2':('Test painting','baseline_collection',('art','Painting'),None),
            'p1':('Young plant','existing_gardening_identity',('garden','Plant'),'Plants'),
            'm1':('Test material','optional_collection',('materials','material-1'),'Other'),
            'o1':('Temporary object','operational_item',None,'Other'),
            'c1':('Test roof','optional_collection',('house_exteriors','Roof'),'Construction'),
            'e1':('Birthday','calendar_reference',None,'Seasons and Events')}
        optional={'materials':{'material-1':{'kind':'Other materials'}}}
        rows,tabs=project_rows(sheets,links,optional)
        self.assertEqual(len(rows),9)
        self.assertEqual(len(tabs),6)
        by_id={r['source_id']:r for r in rows}
        self.assertEqual(by_id['f1']['target'],by_id['f2']['target'])
        self.assertNotEqual(by_id['f1']['code'],by_id['f2']['code'])
        self.assertEqual(c.decode(by_id['f2']['code'])['values']['stack_size'],2)
        self.assertEqual(by_id['a2']['genuine'],'No')
        self.assertIsNone(c.decode(by_id['a2']['code'])['values']['forgery'])
        self.assertEqual(by_id['p1']['target'],['garden','Plant'])
        self.assertEqual(by_id['m1']['classification'],'materials')
        self.assertEqual(c.decode(by_id['m1']['code'])['values']['material_stack'],10)
        self.assertEqual(by_id['o1']['classification'],'workbook_other')
        self.assertIsNone(by_id['o1']['target'])
        self.assertEqual(by_id['c1']['code'][:3],'522')
        self.assertIsNone(by_id['e1']['target'])
        self.assertEqual(project_rows(reversed(sheets),links,optional)[0],rows)
        with self.assertRaisesRegex(ValueError,'not exhausted'):
            project_rows(sheets[:-1],links,optional)
        with self.assertRaisesRegex(ValueError,'duplicate workbook source identity'):
            project_rows([('Housewares',[sheets[0][1][0],sheets[0][1][0]])],links,optional)
        with self.assertRaisesRegex(ValueError,'name/sheet mismatch'):
            project_rows([('Housewares',[dict(sheets[0][1][0],Name='Wrong')])],links,optional)

    def test_all_month_masks_preserve_calendar_filter_and_dashboard_semantics(self):
        from app.display import season_badges, matches_season, remaining_months, month_mask, month_string
        # Exhaustive independent string oracle for every possible annual schedule.
        for mask in range(4096):
            months=''.join('1' if mask & (1<<i) else '0' for i in range(12))
            self.assertEqual(month_mask(months),mask)
            self.assertEqual(month_string(mask),months)
            for i in range(12):
                active=months[i]=='1'
                year=months=='1'*12
                new=active and months[(i-1)%12]=='0'
                leaving=active and months[(i+1)%12]=='0'
                self.assertEqual(season_badges(mask,i+1),
                                 dict(year_round=year,seasonal=active and not year,new=new,leaving=leaving))
                self.assertEqual(matches_season(mask,i+1,'all'),active)
                self.assertEqual(matches_season(mask,i+1,'new'),new)
                self.assertEqual(matches_season(mask,i+1,'leaving'),leaving)
                remaining=12 if year else 0
                while remaining<11 and months[(i+remaining+1)%12]=='1':
                    remaining+=1
                self.assertEqual(remaining_months(mask,i),remaining)
        for invalid in (None,{},'1'*11,'x'+'1'*11,0,True):
            self.assertIsNone(month_mask(invalid))
        for mask in (None,0,1,4095):
            self.assertTrue(matches_season(mask,None,'all'))
            self.assertFalse(matches_season(mask,None,'new'))
            self.assertFalse(matches_season(mask,None,'leaving'))
        self.assertTrue(matches_season(None,1,'all'))
        self.assertFalse(matches_season(None,1,'new'))
        self.assertFalse(matches_season(0,1,'all'))

    def test_runtime_month_projection_matches_encoded_values(self):
        from app.display import availability_mask, catch_schedule
        from app.dashboard import critter_entry, RARITY_RANK
        from app.collection_view import filter_items
        meta={'months':{'north':'100000000001','south':'000001100000'},
              'time':'9 PM - 4 AM','time_by_month':{'north':{'12':'All day'}},'rarity':'Rare'}
        values=c.decode(c.encode('fish',meta))['values']
        for hemi in ('north','south'):
            self.assertEqual(availability_mask(meta,hemi),values[hemi+'_months'])
            dashboard=critter_entry('fish','Test',meta,hemi)
            self.assertEqual(dashboard['schedule'],catch_schedule(meta,hemi))
            self.assertEqual(dashboard['rarity_rank'],values['rarity'])
        self.assertEqual(catch_schedule(meta,'north')[11],[[0,1440]])
        self.assertEqual(catch_schedule(meta,'north')[0],[[1260,1440],[0,240]])
        self.assertEqual(RARITY_RANK['Unknown'],0)
        items=[dict(name='Known',owned=False,meta=meta),
               dict(name='Missing',owned=False,meta={}),
               dict(name='Invalid',owned=False,meta={'months':{'north':'x'+'1'*11}})]
        def filtered(month,season):
            return [r['name'] for r in filter_items(items,q='',status='all',month=month,
                    season=season,hemi='north',variant_progress={},variant_filter='all')]
        self.assertEqual(filtered('12','new'),['Known'])
        self.assertEqual(filtered('1','leaving'),['Known'])
        self.assertEqual(filtered('2','all'),['Missing','Invalid'])
        self.assertEqual(filtered('all','all'),['Known','Missing','Invalid'])

    def test_existing_event_and_visitor_reference_profiles(self):
        rows=[('calendar_event',key,meta) for key,meta in INFO.items()]
        roster=[visitors.DAISY,visitors.KK,visitors.CELESTE,*visitors.WEEKDAY,*visitors.OTHER,*visitors.DAILY]
        rows.extend(('visitor_activity',r['key'],r) for r in roster)
        rows.extend(('golden_tool_goal',key,{}) for key in journal.GOLDEN)
        rows.extend(('reward_reference',name,{}) for name in journal.LEGACY_REWARD_NAMES)
        report=c.audit_rows(rows)
        self.assertEqual(report['rows'],len(rows))
        self.assertEqual(report['categories']['calendar_event'],len(INFO))
        self.assertEqual(report['categories']['visitor_activity'],len(roster))
        self.assertEqual(report['unclassified_subtypes'],{})
