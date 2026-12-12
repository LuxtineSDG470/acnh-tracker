"""Regression coverage: collections."""
from __future__ import annotations

import json
import os
import re
import sqlite3
import tempfile
import unittest
from app.catalog import collection_rows
from app.display import calendar_badges, currently_catchable, display_metadata, prepare_card_availability
from datetime import datetime
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import patch
from .support import test_db, DIY_COUNT, ITEM_COUNT, ROOT, TEMPLATES, create_app, card_template_environment


# Aligned cards

class CardSlots(HTMLParser):
    def __init__(self):
        super().__init__()
        self.depth = 0
        self.slots = []
        self.detail_count = 0
        self.card_seen = False

    def handle_starttag(self, tag, attrs):
        d = dict(attrs)
        classes = d.get('class', '').split()
        if not self.card_seen and tag == 'article' and 'item-card' in classes:
            self.card_seen = True
            self.depth = 1
            return
        if self.depth == 1:
            self.slots.append((tag, classes))
        if self.depth > 0 and tag not in {'img','input','br','hr','meta','link','area'}:
            self.depth += 1
        if 'item-detail' in classes:
            self.detail_count += 1

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if self.depth > 0:
            self.depth -= 1


class AlignedCardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = card_template_environment()
        cls.macro = env.get_template('_item_card.html').module.item_card

    def test_every_category_has_stable_row_slots_when_metadata_is_missing(self):
        expected_details = {'fish': 4, 'bugs': 3, 'deepsea': 5,
                            'fossil': 1, 'art': 3, 'diy': 2, 'garden': 1}
        for category, expected in expected_details.items():
            with self.subTest(category=category):
                item = {'name': 'Test item with a long title', 'position': 1,
                        'price': None, 'meta': {}, 'image': False, 'owned': False}
                markup = str(self.macro(item, category, 'csrf-token', 'north'))
                slots = CardSlots()
                slots.feed(markup)
                self.assertEqual(slots.detail_count, expected)
                names = [' '.join(classes) for _, classes in slots.slots]
                self.assertTrue(any('item-media' in s for s in names))
                self.assertTrue(any('availability-tags' in s for s in names))
                self.assertTrue(any('price-slot' in s for s in names))
                self.assertTrue(any('item-metadata' in s for s in names))
                self.assertTrue(any('item-extras' in s for s in names))
                self.assertTrue(any('item-months' in s for s in names))
                self.assertTrue(any('collect-form' in s for s in names))

    def test_badges_and_values_do_not_remove_other_slots(self):
        base = {'name': 'Test fish', 'position': 2, 'price': 100,
                'image': True, 'owned': False,
                'meta': {'location': 'River', 'time': 'All day',
                         'size': 'Medium', 'rarity': 'Common',
                         'months': {'north': '111111111111'}}}
        plain = dict(base)
        tagged = dict(base, available_now=True,
                      badges={'new': True, 'leaving': True})
        for item in (plain, tagged):
            slots = CardSlots()
            slots.feed(str(self.macro(item, 'fish', 'csrf-token', 'north')))
            self.assertEqual(slots.detail_count, 4)
            self.assertIn('price-slot', ' '.join(' '.join(c) for _, c in slots.slots))
            self.assertIn('item-months', ' '.join(' '.join(c) for _, c in slots.slots))

    def test_schema_actions_and_fallbacks_preserve_all_collection_cards(self):
        from app.entity_schema import CATEGORIES, CARD_FIELDS, DASHBOARD_FIELDS
        actions={'miles':('○ Incomplete','✓ Complete'),
                 'villagers':('+ Mark met','✓ Met'),'special_npcs':('+ Mark met','✓ Met'),
                 'construction':('+ Mark built','✓ Built'),'house_exteriors':('+ Mark used','✓ Used'),
                 'paradise':('+ Mark complete','✓ Complete')}
        for category in CATEGORIES:
            for owned in (False,True):
                item=dict(name='Example',position=1,price=None,owned=owned,image=False,
                          meta={'requirement':'Example','material_stack':1})
                html=str(self.macro(item,category,'csrf','north'))
                expected=actions.get(category,('+ Mark collected','✓ Collected'))[int(owned)]
                self.assertIn('>'+expected+'</button>',html)
                self.assertIn('Full postcard unavailable' if category=='miles' else 'Artwork unavailable',html)
                slots=CardSlots();slots.feed(html)
                self.assertEqual(slots.detail_count,len(CARD_FIELDS.get(category,()))+(category=='art'))
        self.assertEqual(DASHBOARD_FIELDS['fish'],(('location','Where'),('size','Shadow'),('rarity','Rarity')))
        self.assertEqual(DASHBOARD_FIELDS['bugs'],(('location','Where'),('rarity','Rarity')))
        self.assertEqual(DASHBOARD_FIELDS['deepsea'],(('location','Where'),('size','Shadow'),('rarity','Rarity'),('movement','Movement')))

    def test_css_uses_synchronized_grid_and_per_category_track_counts(self):
        css = (ROOT / 'app' / 'static' / 'style.css').read_text()
        self.assertIn('grid-template-rows:subgrid', css)
        self.assertIn('grid-row:span var(--card-tracks)', css)
        self.assertIn('.item-card .item-metadata {display:contents;}', css)
        for category in ('bugs','deepsea','fossil','art','diy'):
            self.assertIn(f'.item-card-{category} ', css)


# Art cards

class ArtGalleryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        env = card_template_environment()
        cls.item_card = env.get_template('_item_card.html').module.item_card
        cls.card_group = env.get_template('_item_card.html').module.card_group

    def art(self, metadata):
        return str(self.item_card({
            'name': 'Moving painting', 'position': 14, 'price': None,
            'image': True, 'owned': False, 'meta': metadata,
        }, 'art', 'csrf', 'north'))

    def test_one_visible_clue_and_explicit_fake_status(self):
        clue = 'The fake painting lacks the trees behind the Hora of Spring.'
        html = self.art({'kind': 'Painting', 'artist': 'Sandro Botticelli',
                         'real_name': 'The Birth of Venus',
                         'forgery': True, 'clues': [clue]})
        self.assertIn('Fake version exists', html)
        self.assertIn('⚠️', html)
        self.assertEqual(html.count(clue), 1)
        self.assertIn('art-forgery-warning', html)
        self.assertIn('art-image-link', html)
        self.assertIn('View full-size artwork', html)
        self.assertNotIn('<details', html)
        self.assertNotIn('More forgery clues', html)

    def test_genuine_art_has_no_false_warning(self):
        html = self.art({'kind': 'Painting', 'forgery': False, 'clues': []})
        self.assertIn('Always genuine', html)
        self.assertNotIn('art-forgery-warning', html)
        self.assertNotIn('Fake version exists', html)

    def test_multiple_clues_are_visible_once(self):
        html = self.art({'kind': 'Sculpture', 'forgery': True,
                         'clues': ['First difference', 'Second difference', 'First difference']})
        self.assertEqual(html.count('First difference'), 1)
        self.assertEqual(html.count('Second difference'), 1)
        self.assertNotIn('<details', html)

    def test_bundle_art_no_duplicate_legacy_forgery_dropdown(self):
        rows = json.loads((ROOT / 'bundle' / 'catalog.json').read_text())['items']
        count = 0
        for row in rows:
            if row['category'] != 'art':
                continue
            count += 1
            html = str(self.item_card({'name': row['name'], 'position': row['position'],
                                       'price': row['price'], 'image': True, 'owned': False,
                                       'meta': row['metadata']}, 'art', 'csrf', 'north'))
            self.assertNotIn('More forgery clues', html)
            self.assertNotIn('<details', html)
            if row['metadata'].get('forgery'):
                for clue in set(row['metadata'].get('clues', [])):
                    self.assertEqual(unescape(html).count(clue), 1, row['name'])
        self.assertEqual(count, 43)

    def test_other_collection_markups_are_unchanged(self):
        item = {'name': 'Test', 'position': 1, 'price': 500,
                'image': True, 'owned': False,
                'meta': {'location': 'Sea', 'size': 'Medium', 'rarity': 'Common',
                         'time': 'All day'}}
        for cat in ('fish', 'bugs', 'deepsea', 'fossil', 'diy'):
            html = str(self.item_card(item, cat, 'csrf', 'north'))
            self.assertNotIn('art-forgery-warning', html)
            self.assertIn('item-card-' + cat, html)

    def test_gallery_css_only_applies_to_art(self):
        css = (ROOT / 'app' / 'static' / 'style.css').read_text()
        template = (ROOT / 'app' / 'templates' / 'collection.html').read_text()
        self.assertIn('.item-grid.item-grid-art', css)
        self.assertIn('.item-card-art .item-artwork', css)
        item = {'name':'Test', 'position':1, 'price':None, 'image':False,
                'owned':False, 'meta':{}}
        for title in ('Paintings', 'Sculptures'):
            html = str(self.card_group([item],title,'art','csrf','north'))
            self.assertIn('class="item-grid item-grid-art" data-collection-grid',html)
            self.assertIn(title,html)
        self.assertIn('card_group(paintings,',template)
        self.assertIn('card_group(sculptures,',template)
        self.assertNotIn('item-grid-art',str(self.card_group([item],'Fish','fish','csrf','north')))
        self.assertNotIn('group-block',str(self.card_group([],'Empty','art','csrf','north')))
        self.assertIn('grid-template-rows:subgrid', css)


# Collection query

class CollectionQueryTests(unittest.TestCase):
    def test_catalog_checkmarks_and_artwork_are_one_query(self):
        with test_db(':memory:') as db:
            db.row_factory = sqlite3.Row
            db.executescript('''
                CREATE TABLE catalog_items(category TEXT, name TEXT, position INT, price INT, metadata TEXT, PRIMARY KEY(category,name));
                CREATE TABLE owned_items(user_id INT, category TEXT, name TEXT, PRIMARY KEY(user_id,category,name));
                CREATE TABLE catalog_images(category TEXT, name TEXT, path TEXT, PRIMARY KEY(category,name));
                CREATE TABLE collection_history(user_id INT,category TEXT,name TEXT,changed_at INT,legacy INT);
                INSERT INTO catalog_items VALUES ('fish','B',2,100,'{}'),('fish','A',1,50,'{}'),('diy','A',1,10,'{}');
                INSERT INTO owned_items VALUES (1,'fish','B'),(2,'fish','A'),(1,'fish','orphan'),(1,'diy','A');
                INSERT INTO catalog_images VALUES ('fish','A','a.png'),('diy','B','b.png');
            ''')
            statements=[]
            db.set_trace_callback(statements.append)
            rows=list(collection_rows(db,1,'fish'))
            self.assertEqual(len(statements),1)
            self.assertEqual([(r['name'],r['owned'],r['image']) for r in rows],[('A',0,1),('B',1,0)])
            self.assertEqual([(r['name'],r['owned']) for r in collection_rows(db,2,'fish')],[('A',1),('B',0)])
            self.assertEqual(list(collection_rows(db,1,'art')),[])
            self.assertEqual([(r['name'],r['owned'],r['image']) for r in collection_rows(db,1,'diy')],[('A',1,0)])
            statements.clear()
            self.assertEqual([(r['name'],r['owned'],r['image']) for r in collection_rows(db,1,'fish',name='B')],[('B',1,0)])
            self.assertEqual(len(statements),1)
            self.assertIn("c.name='B'",statements[0])
            self.assertIsNone(collection_rows(db,1,'fish',name='absent').fetchone())
            self.assertEqual(collection_rows(db,2,'fish',name='A').fetchone()['owned'],1)
            self.assertEqual(collection_rows(db,1,'fish',name='A').fetchone()['owned'],0)
            from app.encoded_catalog import refresh
            from app.entity_codec import expand_code,decode
            with db:
                refresh(db)
                db.execute("DELETE FROM catalog_encoded_records WHERE category='fish' AND name='B'")
            statements.clear()
            indexed=list(collection_rows(db,1,'fish',encoded=True))
            self.assertEqual(len(statements),1)
            self.assertEqual([(r['name'],r['owned'],r['image']) for r in indexed],[('A',0,1),('B',1,0)])
            self.assertEqual(decode(expand_code(indexed[0]['entity_payload']))['category'],'fish')
            self.assertIsNone(indexed[1]['entity_payload'])
            from app.entity_index import source_matches
            self.assertTrue(source_matches(indexed[0]['metadata'],indexed[0]['entity_payload'],indexed[0]['entity_stamp']))
            self.assertFalse(source_matches(indexed[1]['metadata'],indexed[1]['entity_payload'],indexed[1]['entity_stamp']))


    def test_shared_optional_row_generation_preserves_order_types_and_identity(self):
        from app.optional_catalog_write import catalog_rows, named_source, inventory_metadata, insert_rows
        from app.identity import permanent_id
        records={'b':dict(name='Zebra',kind='Other',source_id='z',source='Shop; Event',
                          version='1.0.0',sell=0,stack=1,notes='',season='',buy=None),
                 'a':dict(name='Apple',kind='Food',source_id='a',source='Shop',
                          version='1.0.0',sell=5,stack=10,notes='',season='',buy=0)}
        def meta(key,row):
            return dict(inventory_metadata('supplies',key,row),extra=False)
        rows=list(catalog_rows('supplies',records,meta,price='buy'))
        self.assertEqual([row[:4] for row in rows],[('supplies','a',1,0),('supplies','b',2,None)])
        self.assertEqual([row[1] for row in catalog_rows('supplies',records,meta,order=None)],['b','a'])
        self.assertEqual(json.loads(rows[1][4]),dict(
            named_source('supplies','b',records['b']),sources=['Shop','Event'],game_version='1.0.0',
            material_sell=0,material_stack=1,material_notes='',season_event='',extra=False))
        self.assertEqual(json.loads(rows[0][4])['collectible_id'],permanent_id('supplies','a'))
        with test_db(':memory:') as db:
            db.execute('CREATE TABLE catalog_items(category,name,position,price,metadata,PRIMARY KEY(category,name))')
            self.assertEqual(insert_rows(db,rows),2)
            db.execute("UPDATE catalog_items SET metadata='{}' WHERE name='a'")
            self.assertEqual(insert_rows(db,rows),0)
            self.assertEqual(db.execute("SELECT metadata FROM catalog_items WHERE name='a'").fetchone()[0],'{}')

    def test_unified_search_preserves_matches_order_and_account_scope(self):
        from app.catalog import CATEGORIES, search_catalog
        from app.identity import search_names
        from app.collection_view import matches_query
        with test_db(':memory:') as db:
            db.row_factory=sqlite3.Row
            db.executescript("""
                CREATE TABLE catalog_items(category TEXT,name TEXT,position INT,price INT,metadata TEXT,PRIMARY KEY(category,name));
                CREATE TABLE owned_items(user_id INT,category TEXT,name TEXT,PRIMARY KEY(user_id,category,name));
                CREATE TABLE catalog_images(category TEXT,name TEXT,path TEXT,PRIMARY KEY(category,name));
                CREATE TABLE collection_history(user_id INT,category TEXT,name TEXT,changed_at INT,legacy INT);
                INSERT INTO owned_items VALUES (1,'fish','Shared'),(2,'diy','Shared'),(1,'fish','orphan');
                INSERT INTO catalog_images VALUES ('fish','Shared','fish.png'),('diy','Shared','diy.png');
            """)
            entries=[
                ('diy','Shared',2,{'display_name':'Shared','description':'Not a search field'}),
                ('fish','Shared',4,{'display_name':'Shared','official_name':'River fish'}),
                ('diy','Golden rod',1,{}),
                ('art','Painting',1,{'artist_credit':'Édouard Manet','real_name':'A Bar'}),
                ('paradise','Request',1,{'paradise_furniture':[{'name':'Straße lamp'},None],
                                        'paradise_request':'A café'}),
                ('fossil','Old key',1,{'full_name':'Pachycephalosaurus'}),
                ('miles','Achievement',1,{'display_name':'Shared'}),
                ('unknown','Shared',1,{}),
            ]
            db.executemany('INSERT INTO catalog_items VALUES (?,?,?,NULL,?)',
                           [(cat,key,pos,json.dumps(meta)) for cat,key,pos,meta in entries])
            for uid in (1,2):
                for query in ('shared','river fish','golden fishing rod','édouard','strasse lamp',
                              'café','pachycephalosaurus','not a search field','not found','a'):
                    # Independent historical catalog traversal and joined field predicate.
                    expected=[]
                    for category in CATEGORIES:
                        for row in collection_rows(db,uid,category):
                            key=row['name'];meta=json.loads(row['metadata'])
                            haystack=' '.join(search_names(key,meta)+[
                                'golden fishing rod' if (category,key)==('diy','Golden rod') else '']).casefold()
                            if query in haystack:
                                expected.append(((category,key),row['owned'],row['image_path']))
                    statements=[]
                    db.set_trace_callback(statements.append)
                    actual=list(search_catalog(db,uid,query))
                    db.set_trace_callback(None)
                    self.assertEqual([(x['catalog_key'],x['owned'],x['image_path']) for x in actual],expected)
                    scans=[sql for sql in statements if 'FROM catalog_items c' in sql]
                    self.assertEqual(len(scans),1)
                    self.assertNotIn('collection_history',scans[0])
                    self.assertEqual(len(statements),2)
                    self.assertTrue(any('sqlite_master' in sql and 'catalog_encoded_dictionary' in sql for sql in statements))
            self.assertEqual([x['catalog_key'] for x in search_catalog(db,1,'shared')],
                             [('fish','Shared'),('diy','Shared'),('miles','Achievement')])
            self.assertTrue(matches_query(dict(name='Old key',meta={'full_name':'Pachycephalosaurus'}),
                                          'pachycephalosaur'))
            self.assertTrue(matches_query(dict(name='Chair',meta={}), 'chiar'))
            self.assertFalse(matches_query(dict(name='Golden rod',meta={}), 'golden fishing rod'))
            # Changes are observed without rebuilding a stale application cache.
            db.execute("UPDATE catalog_items SET metadata=? WHERE category='fish' AND name='Shared'",
                       (json.dumps({'official_name':'New label'}),))
            self.assertEqual([x['catalog_key'] for x in search_catalog(db,1,'new label')],[('fish','Shared')])
            self.assertEqual(list(search_catalog(db,1,'river fish')),[])
            self.assertEqual(list(search_catalog(db,1,'')),[])


# Collection routes

@unittest.skipIf(create_app is None, 'Flask is unavailable outside the CI/runtime environment')
class AuthenticatedPagesTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        with patch.dict(os.environ, {'DATA_DIR':self.temp.name, 'TZ':'America/Chicago'}):
            self.app = create_app({'TESTING': True})
        with test_db(self.app.config['DATABASE']) as conn:
            cursor = conn.execute("INSERT INTO users(username,password_hash,display_name,is_admin,hemisphere) "
                                  "VALUES ('tester','unused','Tester',1,'north')")
            self.uid = cursor.lastrowid
            self.first_fish = conn.execute("SELECT name FROM catalog_items WHERE category='fish' LIMIT 1").fetchone()[0]
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM catalog_items').fetchone()[0], ITEM_COUNT+5609+417+16+65+402+64+413+44)
        self.client = self.app.test_client()
        with self.client.session_transaction() as sess:
            sess['uid'] = self.uid
            sess['csrf'] = 'test-csrf-token'

    def test_supply_collection_preserves_prices_currencies_and_independent_history(self):
        import io
        from app import supplies
        self.assertFalse(self.client.get('/api/today').json['visibility']['supplies'])
        page=self.client.get('/collections/supplies?status=all&view=all')
        self.assertEqual(page.status_code,200)
        self.assertEqual(page.data.count(b'data-item-category="supplies"'),44)
        for kind,count in supplies.GROUPS.items():
            from urllib.parse import quote
            response=self.client.get('/collections/supplies?kind='+quote(kind)+'&status=all&view=all')
            self.assertEqual(response.data.count(b'data-item-category="supplies"'),count)
        ticket=self.client.get('/collectible/supplies/supply-5851')
        self.assertEqual(ticket.status_code,200)
        self.assertIn(b'2,000 Nook Miles',ticket.data)
        case=self.client.get('/collectible/supplies/supply-14820')
        self.assertIn(b'2,200 Poki',case.data)
        turnips=self.client.get('/collectible/supplies/supply-7734')
        self.assertIn(b'90-110',turnips.data)
        self.assertIn(b'9-660',turnips.data)
        key='supply-4549'
        result=self.client.post('/collection/set',data={'_csrf':'test-csrf-token','category':'supplies','name':key,'have':'1'},headers={'Accept':'application/json'})
        self.assertEqual(result.status_code,200)
        self.assertTrue(result.json['owned'])
        progress=self.client.get('/data/export').json['collections']
        self.assertEqual(progress['supplies'],[key])
        self.assertEqual(progress['materials'],[])
        self.assertEqual(progress['diy'],[])
        self.client.post('/data/import-progress',data={'_csrf':'test-csrf-token','mode':'replace','file':(io.BytesIO(json.dumps({'collections':{'fish':[]}}).encode()),'old.json')})
        self.assertEqual(supplies.install(self.app.config['DATABASE']),0)
        self.assertEqual(self.client.get('/data/export').json['collections']['supplies'],[key])

    def test_paradise_requests_are_independent_of_villager_meetings(self):
        import io
        from app import paradise
        self.assertFalse(self.client.get('/api/today').json['visibility']['paradise'])
        page=self.client.get('/collections/paradise?status=all&view=all')
        self.assertEqual(page.status_code,200)
        self.assertEqual(page.data.count(b'data-item-category="paradise"'),413)
        self.assertIn(b'Mark complete',page.data)
        result=self.client.get('/collections/paradise?q=Fishin%27%20Hole&status=all&view=all')
        self.assertEqual(result.data.count(b'data-item-category="paradise"'),1)
        detail=self.client.get('/collectible/paradise/Ace')
        self.assertEqual(detail.status_code,200)
        self.assertIn(b"Fishin",detail.data)
        self.assertIn(b'/collectible/villagers/brd09',detail.data)
        for value in (b'Thought bubble:',b"heart",b'To the Edge',b'cooler box',b'outdoor folding chair',b'yacht'):
            self.assertIn(value,detail.data)
        furniture_results=self.client.get('/collections/paradise?q=yacht&status=all&view=all')
        self.assertEqual(furniture_results.data.count(b'data-item-category="paradise"'),2)
        song_results=self.client.get('/collections/paradise?q=To%20the%20Edge&status=all&view=all')
        self.assertEqual(song_results.data.count(b'data-item-category="paradise"'),4)
        self.assertEqual(self.client.get('/collectible/paradise/squ19').status_code,404)
        result=self.client.post('/collection/set',data={'_csrf':'test-csrf-token','category':'paradise','name':'brd09','have':'1'},headers={'Accept':'application/json'})
        self.assertEqual(result.status_code,200)
        self.assertTrue(result.json['owned'])
        progress=self.client.get('/data/export').json['collections']
        self.assertEqual(progress['paradise'],['brd09'])
        self.assertEqual(progress['villagers'],[])
        self.assertEqual(progress['photos'],[])
        self.assertEqual(progress['posters'],[])
        # Simulate a database installed with the original request checklist.
        # Preserve unrelated metadata and the complete ownership/history row.
        db_path=self.app.config['DATABASE']
        with sqlite3.connect(db_path) as db:
            raw=db.execute("SELECT metadata FROM catalog_items WHERE category='paradise' AND name='brd09'").fetchone()[0]
            old=json.loads(raw)
            for field in ('paradise_thought','paradise_song','paradise_furniture'):
                old.pop(field)
            old['custom_metadata']='retained'
            db.execute("UPDATE catalog_items SET metadata=? WHERE category='paradise' AND name='brd09'",(json.dumps(old),))
            owned_before=db.execute("SELECT * FROM owned_items WHERE category='paradise'").fetchall()
            history_before=db.execute("SELECT * FROM collection_history WHERE category='paradise'").fetchall()
        self.assertEqual(paradise.install(db_path),0)
        with sqlite3.connect(db_path) as db:
            updated=json.loads(db.execute("SELECT metadata FROM catalog_items WHERE category='paradise' AND name='brd09'").fetchone()[0])
            self.assertEqual(updated['custom_metadata'],'retained')
            self.assertEqual(updated['paradise_song'],'To the Edge')
            self.assertEqual(updated['collectible_id'],old['collectible_id'])
            self.assertEqual(db.execute("SELECT * FROM owned_items WHERE category='paradise'").fetchall(),owned_before)
            self.assertEqual(db.execute("SELECT * FROM collection_history WHERE category='paradise'").fetchall(),history_before)
        self.client.post('/data/import-progress',data={'_csrf':'test-csrf-token','mode':'replace','file':(io.BytesIO(json.dumps({'collections':{'villagers':['brd09']}}).encode()),'old.json')})
        self.assertEqual(paradise.install(self.app.config['DATABASE']),0)
        progress=self.client.get('/data/export').json['collections']
        self.assertEqual(progress['paradise'],['brd09'])
        self.assertEqual(progress['villagers'],['brd09'])

    def test_material_collection_is_independent_of_recipes_and_gardening(self):
        import io
        from app import materials
        self.assertFalse(self.client.get('/api/today').json['visibility']['materials'])
        page=self.client.get('/collections/materials?status=all&view=all')
        self.assertEqual(page.status_code,200)
        self.assertEqual(page.data.count(b'data-item-category="materials"'),64)
        self.assertIn(b'10,000 Bells',page.data)
        self.assertIn(b'Stack:',page.data)
        mushrooms=self.client.get('/collections/materials?kind=Mushrooms&status=all&view=all')
        self.assertEqual(mushrooms.data.count(b'data-item-category="materials"'),5)
        detail=self.client.get('/collectible/materials/rainbow%20feather')
        self.assertEqual(detail.status_code,200)
        self.assertIn(b'Festivale',detail.data)
        key='material-3548'
        result=self.client.post('/collection/set',data={'_csrf':'test-csrf-token','category':'materials','name':key,'have':'1'},headers={'Accept':'application/json'})
        self.assertEqual(result.status_code,200)
        self.assertTrue(result.json['owned'])
        progress=self.client.get('/data/export').json['collections']
        self.assertEqual(progress['materials'],[key])
        self.assertEqual(progress['diy'],[])
        self.assertEqual(progress['garden'],[])
        self.client.post('/data/import-progress',data={'_csrf':'test-csrf-token','mode':'replace','file':(io.BytesIO(json.dumps({'collections':{'fish':[]}}).encode()),'old.json')})
        self.assertEqual(materials.install(self.app.config['DATABASE']),0)
        self.assertEqual(self.client.get('/data/export').json['collections']['materials'],[key])

    def test_house_exterior_design_history_and_independence(self):
        import io
        from app import house_exteriors
        self.assertFalse(self.client.get('/api/today').json['visibility']['house_exteriors'])
        page=self.client.get('/collections/house_exteriors?status=all&view=all')
        self.assertEqual(page.status_code,200)
        self.assertEqual(page.data.count(b'data-item-category="house_exteriors"'),402)
        self.assertIn(b'Mark used',page.data)
        self.assertIn(b'5,000',page.data)
        for kind,count in [('Mailbox',33),('Roof',32),('Door',123),('Siding',214)]:
            response=self.client.get('/collections/house_exteriors?kind='+kind+'&status=all&view=all')
            self.assertEqual(response.data.count(b'data-item-category="house_exteriors"'),count)
        detail=self.client.get('/collectible/house_exteriors/rustic%20mailbox')
        self.assertEqual(detail.status_code,200)
        self.assertIn(b'Tent',detail.data)
        key='FtrPostSimple'
        result=self.client.post('/collection/set',data={'_csrf':'test-csrf-token','category':'house_exteriors','name':key,'have':'1'},headers={'Accept':'application/json'})
        self.assertEqual(result.status_code,200)
        self.assertTrue(result.json['owned'])
        self.assertIn(b'Used',self.client.get('/collectible/house_exteriors/'+key).data)
        progress=self.client.get('/data/export').json['collections']
        self.assertEqual(progress['house_exteriors'],[key])
        self.assertEqual(progress['construction'],[])
        self.client.post('/data/import-progress',data={'_csrf':'test-csrf-token','mode':'replace','file':(io.BytesIO(json.dumps({'collections':{'fish':[]}}).encode()),'old.json')})
        self.assertEqual(house_exteriors.install(self.app.config['DATABASE']),0)
        self.assertEqual(self.client.get('/data/export').json['collections']['house_exteriors'],[key])
        door=self.client.get('/collectible/house_exteriors/basic%20door')
        self.assertEqual(door.status_code,200)
        self.assertIn(b'4th House Upgrade (Right Room)',door.data)
        door_key='HouseDoorCercleWindowAR'
        result=self.client.post('/collection/set',data={'_csrf':'test-csrf-token','category':'house_exteriors','name':door_key,'have':'1'},headers={'Accept':'application/json'})
        self.assertEqual(result.status_code,200)
        self.assertTrue(result.json['owned'])
        self.assertEqual(set(self.client.get('/data/export').json['collections']['house_exteriors']),{key,door_key})
        self.assertEqual(house_exteriors.install(self.app.config['DATABASE']),0)
        siding_key='HouseWallNBLogF'
        other_key='HouseWallPB04LogF'
        for design_key in (siding_key,other_key):
            design=self.client.get('/collectible/house_exteriors/'+design_key)
            self.assertEqual(design.status_code,200)
            self.assertIn(b'ash-brown log exterior',design.data)
            self.assertIn(design_key.removeprefix('HouseWall').encode(),design.data)
        result=self.client.post('/collection/set',data={'_csrf':'test-csrf-token','category':'house_exteriors','name':siding_key,'have':'1'},headers={'Accept':'application/json'})
        self.assertEqual(result.status_code,200)
        self.assertTrue(result.json['owned'])
        saved=self.client.get('/data/export').json['collections']['house_exteriors']
        self.assertEqual(set(saved),{key,door_key,siding_key})
        self.assertNotIn(other_key,saved)

    def test_special_npc_checkmarks_and_source_appearances_are_independent(self):
        import io
        from app import special_npcs
        self.assertFalse(self.client.get('/api/today').json['visibility']['special_npcs'])
        page=self.client.get('/collections/special_npcs?status=all&view=all')
        self.assertEqual(page.status_code,200)
        self.assertEqual(page.data.count(b'data-item-category="special_npcs"'),65)
        self.assertIn(b'Mark met',page.data)
        detail=self.client.get('/collectible/special_npcs/Saharah')
        self.assertEqual(detail.status_code,200)
        self.assertIn(b'2 source appearance record(s)',detail.data)
        self.assertIn(b'Usual visitor hours',detail.data)
        payload={'_csrf':'test-csrf-token','category':'special_npcs','name':'gul','have':'1'}
        result=self.client.post('/collection/set',data=payload,headers={'Accept':'application/json'})
        self.assertEqual(result.status_code,200)
        self.assertTrue(result.json['owned'])
        self.assertIn(b'Met',self.client.get('/collectible/special_npcs/gul').data)
        progress=self.client.get('/data/export').json['collections']
        self.assertEqual(progress['special_npcs'],['gul'])
        self.assertNotIn('gulB',progress['special_npcs'])
        self.assertEqual(progress['villagers'],[])
        self.assertEqual(progress['photos'],[])
        self.assertEqual(progress['posters'],[])
        self.client.post('/data/import-progress',data={'_csrf':'test-csrf-token','mode':'replace',
                         'file':(io.BytesIO(json.dumps({'collections':{'fish':[]}}).encode()),'old.json')})
        self.assertEqual(special_npcs.install(self.app.config['DATABASE']),0)
        self.assertEqual(self.client.get('/data/export').json['collections']['special_npcs'],['gul'])

    def test_optional_construction_tracks_designs_not_current_structures(self):
        import io
        from app import construction
        self.assertFalse(self.client.get('/api/today').json['visibility']['construction'])
        page=self.client.get('/collections/construction?status=all')
        self.assertEqual(page.status_code,200)
        self.assertEqual(page.data.count(b'data-item-category="construction"'),16)
        self.assertIn(b'Mark built',page.data)
        self.assertIn(b'Resident Services Upgrade',page.data)
        self.assertIn(b'198,000',page.data)
        self.assertEqual(self.client.get('/collections/construction?kind=Bridge&status=all').data.count(b'data-item-category="construction"'),8)
        self.assertEqual(self.client.get('/collections/construction?kind=Incline&status=all').data.count(b'data-item-category="construction"'),8)
        self.assertEqual(self.client.get('/collectible/construction/brick%20bridge').status_code,200)
        payload={'_csrf':'test-csrf-token','category':'construction','name':'BridgeBricks','have':'1'}
        result=self.client.post('/collection/set',data=payload,headers={'Accept':'application/json'})
        self.assertEqual(result.status_code,200)
        self.assertTrue(result.json['owned'])
        self.assertIn(b'Built',self.client.get('/collectible/construction/BridgeBricks').data)
        progress=self.client.get('/data/export').json
        self.assertEqual(progress['collections']['construction'],['BridgeBricks'])
        self.assertEqual(progress['collections']['villagers'],[])
        self.client.post('/data/import-progress',data={'_csrf':'test-csrf-token','mode':'replace',
                         'file':(io.BytesIO(json.dumps({'collections':{'fish':[]}}).encode()),'old.json')})
        self.assertEqual(construction.install(self.app.config['DATABASE']),0)
        self.assertEqual(self.client.get('/data/export').json['collections']['construction'],['BridgeBricks'])

    def test_optional_villager_roster_meeting_is_independent(self):
        import io
        from app import villagers
        self.assertEqual(len(villagers.roster()),417)
        self.assertFalse(self.client.get('/api/today').json['visibility']['villagers'])
        page=self.client.get('/collections/villagers?status=all&view=all')
        self.assertEqual(page.status_code,200)
        self.assertEqual(page.data.count(b'data-item-category="villagers"'),417)
        self.assertIn(b'Mark met',page.data)
        self.assertIn(b'independent of owning their photo or poster',page.data)
        detail=self.client.get('/collectible/villagers/Ace')
        self.assertEqual(detail.status_code,200)
        self.assertIn(b'Ace',detail.data)
        payload={'_csrf':'test-csrf-token','category':'villagers','name':'brd09','have':'1'}
        response=self.client.post('/collection/set',data=payload,headers={'Accept':'application/json'})
        self.assertEqual(response.status_code,200)
        self.assertTrue(response.json['owned'])
        self.assertIn(b'Met',self.client.get('/collectible/villagers/brd09').data)
        progress=self.client.get('/data/export').json['collections']
        self.assertEqual(progress['villagers'],['brd09'])
        self.assertNotIn("Ace's photo",progress['photos'])
        self.assertNotIn("Ace's poster",progress['posters'])
        old=json.dumps({'collections':{'fish':[]}}).encode()
        self.client.post('/data/import-progress',data={'_csrf':'test-csrf-token','mode':'replace',
                        'file':(io.BytesIO(old),'old.json')})
        self.assertEqual(self.client.get('/data/export').json['collections']['villagers'],['brd09'])
        self.assertEqual(villagers.install(self.app.config['DATABASE']),0)
        self.assertEqual(self.client.get('/data/export').json['collections']['villagers'],['brd09'])

    def test_achievement_checkmark_and_collection_visibility(self):
        html = self.client.get('/collections/miles?status=all').get_data(as_text=True)
        self.assertEqual(html.count('data-item-category="miles"'), 99)
        self.assertIn('Catch 5,000 fish in total.', html)
        self.assertEqual(html.count('○ Incomplete'), 99)
        self.assertNotIn('Achievement tiers', html)
        self.assertIn('Full postcard unavailable', html)
        # Legacy icons are not substitutes; reviewed postcards may be present.
        with test_db(self.app.config['DATABASE']) as db:
            legacy = db.execute("SELECT name FROM catalog_images WHERE category='miles' AND path LIKE '%-game_icon_fallback.png'").fetchall()
        for row in legacy:
            card = re.search(r'<article[^>]*data-item-name="'+re.escape(row[0])+r'"[^>]*>(.*?)</article>', html, re.S)
            self.assertIsNotNone(card,row[0])
            self.assertNotIn('class="item-artwork"', card.group(1))
            self.assertIn('Full postcard unavailable',card.group(1))
        detail = self.client.get('/collectible/miles/Angling%20for%20Perfection%21').get_data(as_text=True)
        self.assertNotIn('Achievement tiers', detail)
        self.assertIn('○ Incomplete', detail)
        name = 'Angling for Perfection!'
        payload = {'_csrf':'test-csrf-token','category':'miles','name':name,'have':'1'}
        response = self.client.post('/collection/set',data=payload,headers={'Accept':'application/json'})
        self.assertEqual(response.status_code,200)
        self.assertTrue(response.json['owned'])
        self.assertEqual(self.client.get('/data/export').json['collections']['miles'],[name])
        detail = self.client.get('/collectible/miles/Angling%20for%20Perfection%21').get_data(as_text=True)
        self.assertIn('✓ Complete', detail)
        self.assertNotIn('Achievement tiers', detail)
        with test_db(self.app.config['DATABASE']) as db:
            db.execute("INSERT OR IGNORE INTO owned_items(user_id,category,name) SELECT ?,'miles',name FROM catalog_items WHERE category='miles'",(self.uid,))
        self.assertFalse(self.client.get('/api/today').json['visibility']['miles'])
        prefs = {'_csrf':'test-csrf-token','hemisphere':'north','theme':'light',
                 'collection_visibility_present':'1','visibility_miles':'show','visibility_music':'hide'}
        self.assertEqual(self.client.post('/settings',data=prefs).status_code,302)
        modes = self.client.get('/api/today').json['visibility']
        self.assertTrue(modes['miles'])
        self.assertFalse(modes['music'])
        self.assertEqual(self.client.get('/collections/music').status_code,200)
        self.assertIn(b'Angling for Perfection!',self.client.get('/search?q=Angling+for+Perfection').data)

    def test_shared_images_do_not_merge_collection_progress(self):
        for category, first, second in (('goods','Axe','Worn axe'),
                                        ('miles','Deep Dive','Underwater Understudy')):
            with self.subTest(category=category):
                response=self.client.post('/collection/set',data={'_csrf':'test-csrf-token',
                    'category':category,'name':first,'have':'1'},headers={'Accept':'application/json'})
                self.assertEqual(response.status_code,200)
                self.assertTrue(response.json['owned'])
                with test_db(self.app.config['DATABASE']) as db:
                    owned={r[0] for r in db.execute(
                        'SELECT name FROM owned_items WHERE user_id=? AND category=?',(self.uid,category))}
                self.assertIn(first,owned)
                self.assertNotIn(second,owned)

    def test_browser_receives_authoritative_card_action_labels(self):
        from app.entity_schema import CARD_ACTIONS, DEFAULT_CARD_ACTION
        html=self.client.get('/collections/fish').get_data(as_text=True)
        match=re.search(r'data-card-actions="([^"]*)"',html)
        self.assertIsNotNone(match)
        self.assertEqual(json.loads(unescape(match.group(1))),
                         {key:list(pair) for key,pair in {'':DEFAULT_CARD_ACTION,**CARD_ACTIONS}.items()})

    def test_legacy_miles_icons_stay_hidden_in_detail_and_search(self):
        from urllib.parse import quote
        from html import escape
        with test_db(self.app.config['DATABASE']) as db:
            names=[r[0] for r in db.execute(
                "SELECT name FROM catalog_images WHERE category='miles' AND path LIKE '%-game_icon_fallback.png'")]
        for name in names:
            with self.subTest(name=name):
                response=self.client.get('/collectible/miles/'+quote(name,safe=''))
                self.assertEqual(response.status_code,200)
                page=response.get_data(as_text=True)
                self.assertIn('Full postcard unavailable',page)
                self.assertNotIn('class="item-artwork"',page)
                search=self.client.get('/search',query_string={'q':name}).get_data(as_text=True)
                rows=re.findall(r'<li class="today-entry">(.*?)</li>',search,re.S)
                matching=[row for row in rows if '>'+escape(name)+'</a>' in row or '>'+name+'</a>' in row]
                self.assertTrue(matching,name)
                for row in matching:
                    self.assertNotIn('class="journal-thumbnail"',row)

    def test_journal_routes(self):
        response=self.client.get('/search?q=golden+fishing+rod')
        self.assertEqual(response.status_code,200); self.assertIn(b'Golden rod',response.data)
        self.assertIn(b'Golden rod',self.client.get('/collectible/diy/Golden%20rod').data)
        self.assertEqual(self.client.get('/collectible/fish/Nonexistent').status_code,404)
        self.assertIn(b'Golden tools',self.client.get('/collections/diy').data)
        base={'_csrf':'test-csrf-token'}
        response=self.client.post('/golden-progress',data=base|{'tool':'Golden axe','progress':'12'})
        self.assertEqual(response.status_code,302)
        self.assertIn(b'12 / 100',self.client.get('/collections/diy').data)
        self.assertEqual(self.client.post('/golden-progress',data=base|{'tool':'Golden rod','progress':'99'}).status_code,400)
        response=self.client.get('/events/recipes/toy-day')
        self.assertEqual(response.status_code,200); self.assertIn(b'Toy Day stockings',response.data)
        response=self.client.post('/collection/set',data=base|{'category':'reward','name':'Toy Day stockings','have':'1'},headers={'Accept':'application/json'})
        self.assertEqual(response.status_code,200); self.assertTrue(response.json['owned'])
        collections=self.client.get('/data/export').json['collections']
        self.assertIn('Toy Day stockings',collections['furniture'])
        self.assertNotIn('Toy Day stockings',collections['reward'])
        self.assertEqual(self.client.post('/collection/set',data=base|{'category':'reward','name':'made up','have':'1'}).status_code,404)
        response=self.client.post('/turnips',data=base|{'week':'2026-12-06','buy':'100','quantity':'100','price0':'88','price1':'84','price2':'110','price3':'170','price4':'500'})
        self.assertEqual(response.status_code,302)
        response=self.client.get('/turnips?week=2026-12-06')
        self.assertEqual(response.status_code,200);self.assertIn(b'Turnip advisor',response.data);self.assertIn(b'Large spike',response.data);self.assertIn(b'100%',response.data)
        self.assertNotIn(b'Turnips purchased',response.data)
        response=self.client.post('/turnips',data=base|{'week':'2026-12-06','buy':'100','previous_pattern':'2','price0':'88'})
        self.assertEqual(response.status_code,302)
        with test_db(self.app.config['DATABASE']) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM turnip_weeks').fetchone()[0],1)
            self.assertEqual(db.execute('SELECT quantity,previous_pattern,first_buy FROM turnip_weeks').fetchone(),(100,2,0))

    def test_gardening_search_filters_history_and_older_import(self):
        import io
        page = self.client.get('/collections/garden?sort=catalog')
        self.assertEqual(page.status_code,200)
        self.assertEqual(page.data.count(b'data-item-category="garden"'),89)
        self.assertIn(b'Apr 11',page.data)
        south = self.client.get('/collections/garden?hemisphere=south&kind=Shrubs')
        self.assertEqual(south.status_code,200)
        self.assertIn(b'Oct 11',south.data)
        self.assertEqual(south.data.count(b'data-item-category="garden"'),13)
        self.assertIn(b'Blue rose',self.client.get('/search?q=blue+rose').data)
        detail = self.client.get('/collectible/garden/Blue%20rose')
        self.assertEqual(detail.status_code,200)
        self.assertIn(b'Breeding guide',detail.data)
        response = self.client.post('/collection/set',data={'_csrf':'test-csrf-token','category':'garden','name':'Blue rose','have':'1'},headers={'Accept':'application/json'})
        self.assertEqual(response.status_code,200)
        self.assertTrue(response.json['owned'])
        recent = self.client.get('/collections/garden?sort=collected_recent')
        self.assertEqual(recent.data.count(b'data-item-category="garden"'),1)
        self.assertIn(b'Blue rose',recent.data)
        self.assertIn(b'Collected',recent.data)
        old_export = json.dumps({'collections':{'fish':[]}}).encode()
        self.client.post('/data/import-progress',data={'_csrf':'test-csrf-token','mode':'replace','file':(io.BytesIO(old_export),'old.json')})
        self.assertEqual(self.client.get('/data/export').json['collections']['garden'],['Blue rose'])
        self.assertIn(b'1 / 89 collected',self.client.get('/').data)

    def test_merchandise_table_ambiguous_previews_are_not_rendered(self):
        from app import variations
        category,name='furniture','Merchandise table'
        choices=variations.options(category,name)
        base_assets={label.partition(' / ')[0]:entries[0]['asset']
                     for _,label,entries in choices if label.endswith(' / None')}
        hidden_assets={entry['asset'] for _,label,entries in choices
                       if not label.endswith(' / None') for entry in entries}
        self.assertEqual(len(base_assets),4)
        self.assertEqual(len(hidden_assets),16)
        for enabled in (1,0):
            with self.subTest(track_variations=enabled):
                with test_db(self.app.config['DATABASE']) as db:
                    db.execute('UPDATE users SET track_variations=? WHERE id=?',(enabled,self.uid))
                with patch.object(variations.sheet,'asset_path',return_value='available'):
                    response=self.client.get('/collectible/furniture/Merchandise%20table')
                self.assertEqual(response.status_code,200)
                page=response.get_data(as_text=True)
                self.assertIn('Some labeled game appearances are hidden because the source artwork cannot distinguish their colors.',page)
                gallery=re.search(r'<div class="sheet-gallery">(.*?)</div>',page,re.S)
                self.assertIsNotNone(gallery)
                self.assertEqual(gallery[1].count('<img '),4)
                for asset in base_assets.values():
                    self.assertIn(asset,gallery[1])
                for asset in hidden_assets:
                    self.assertNotIn(asset,page)
                if enabled:
                    self.assertIn('Some full variation previews cannot distinguish colors',page)
                    self.assertEqual(page.count('Full preview unavailable'),16)
                    self.assertEqual(page.count('Base color only'),16)
                    self.assertEqual(page.count('class="variation-option"'),20)
                    self.assertIn('0 / 20',page)
                    forms=re.findall(r'<form[^>]*class="variation-option"[^>]*>.*?</form>',page,re.S)
                    self.assertEqual(len(forms),20)
                    for key,label,_ in choices:
                        matching=[form for form in forms if f'data-variant-id="{key}"' in form]
                        self.assertEqual(len(matching),1)
                        form=matching[0]
                        primary,_,pattern=label.partition(' / ')
                        self.assertIn(base_assets[primary],form)
                        self.assertEqual('Base color only' in form,pattern!='None')
                        self.assertEqual('Full preview unavailable' in form,pattern!='None')
                else:
                    self.assertNotIn('class="variation-option"',page)
                    self.assertNotIn('Base color only',page)
                    self.assertNotIn('Full preview unavailable',page)

    def test_offline_variation_route_order_and_scope(self):
        from app import variations
        cat,name='gyroid','Aluminoid'
        key=variations.options(cat,name)[0][0]
        with test_db(self.app.config['DATABASE']) as db:
            db.execute('UPDATE users SET track_variations=1 WHERE id=?',(self.uid,))
        detail=self.client.get('/collectible/gyroid/Aluminoid')
        self.assertEqual(detail.status_code,200)
        self.assertIn(b'data-variant-id',detail.data)
        payload={'_csrf':'test-csrf-token','category':cat,'name':name,'variant_id':key,
                 'offline_user':str(self.uid),'offline_install':self.app.config['OFFLINE_NAMESPACE']}
        def send(have,stamp,**extra):
            return self.client.post('/collection/variation',data=payload | {'have':str(int(have)),
                'changed_at':str(stamp)} | extra,headers={'Accept':'application/json'})
        self.assertEqual(send(True,1000,offline_user=str(self.uid+1)).status_code,403)
        self.assertEqual(send(True,1000,offline_install='wrong').status_code,403)
        self.assertEqual(send(True,0).status_code,400)
        self.assertEqual(send(False,2000).json['changed_at'],2000)
        self.assertTrue(send(True,1000).json['conflict'])
        self.assertTrue(send(True,3000).json['owned'])
        self.assertEqual(send(True,3000).json['changed_at'],3000)
        with test_db(self.app.config['DATABASE']) as db:
            db.execute('UPDATE users SET track_variations=0 WHERE id=?',(self.uid,))
        self.assertFalse(send(False,4000).json['owned'])
        history=self.client.get('/data/export').json
        self.assertEqual(history['variationHistory'][0]['changed_at'],4000)
        self.assertNotIn(name,history['collections']['gyroid'])

    def test_collection_history_routes_and_progress_export(self):
        with test_db(self.app.config['DATABASE']) as db:
            names = [r[0] for r in db.execute("SELECT name FROM catalog_items WHERE category='fish' ORDER BY position LIMIT 2")]
        def set_item(name, have, stamp, expected=None):
            data = {'_csrf':'test-csrf-token','category':'fish','name':name,'have':str(int(have)),'changed_at':str(stamp)}
            if expected is not None: data['expected_changed_at'] = str(expected)
            response = self.client.post('/collection/set',data=data,headers={'Accept':'application/json'})
            self.assertEqual(response.status_code,200)
            return response.json
        first, second = names
        self.assertEqual(set_item(first,True,1000)['changed_at'],1000)
        self.assertEqual(set_item(second,True,2000)['changed_at'],2000)
        for order,expected in [('collected_recent',[second,first]),('collected_oldest',[first,second])]:
            page = self.client.get('/collections/fish?status=missing&month=1&sort='+order)
            self.assertEqual(page.status_code,200)
            html = page.data.decode()
            self.assertEqual(re.findall(r'data-item-name="([^"]+)"',html),expected)
        self.assertFalse(set_item(first,False,3000,expected=1000)['owned'])
        page=self.client.get('/collections/fish?sort=changed_recent')
        self.assertEqual(re.findall(r'data-item-name="([^"]+)"',page.data.decode()),[first,second])
        self.assertIn(b'Uncollected',page.data)
        exported=self.client.get('/data/export').json
        self.assertEqual(len(exported['collectionHistory']),2)
        self.assertEqual(exported['collections']['fish'],[second])

    def test_overview_excludes_diy_and_gardening_but_shows_separate_progress(self):
        with test_db(self.app.config['DATABASE']) as conn:
            for category, limit in (('fish', 10), ('diy', 16), ('garden', 7), ('gyroid', 2), ('music', 3), ('miles', 4)):
                names = [row[0] for row in conn.execute(
                    'SELECT name FROM catalog_items WHERE category=? LIMIT ?', (category, limit))]
                conn.executemany(
                    'INSERT INTO owned_items(user_id,category,name) VALUES (?,?,?)',
                    ((self.uid, category, name) for name in names))
            main_count = conn.execute(
                "SELECT COUNT(*) FROM catalog_items WHERE category IN ('fish','bugs','deepsea','fossil','art')").fetchone()[0]
            recipe_count = conn.execute(
                "SELECT COUNT(*) FROM catalog_items WHERE category='diy'").fetchone()[0]
            garden_count = conn.execute(
                "SELECT COUNT(*) FROM catalog_items WHERE category='garden'").fetchone()[0]
        self.assertEqual(main_count, 316)
        self.assertEqual(garden_count, 89)
        self.assertEqual(recipe_count, DIY_COUNT)
        response = self.client.get('/')
        self.assertEqual(response.status_code, 200, response.data[:300])
        # Use the stable dashboard hooks rather than matching the old exact
        # HTML. The hooks also drive live progress updates in today.js.
        html = response.get_data(as_text=True)
        for field, expected in (('owned', '10'), ('total', str(main_count)),
                                ('percent', '3%')):
            with self.subTest(statistic=field):
                self.assertRegex(html,
                    rf'<strong\b[^>]*\bdata-overview="{field}"[^>]*>\s*{re.escape(expected)}\s*</strong>',
                    f'Main collection statistic {field} should exclude DIY and Gardening')
        # Verify both non-museum collections independently.
        for category, owned, total in (('diy', 16, recipe_count), ('garden', 7, garden_count), ('gyroid', 2, 36), ('music', 3, 107), ('miles', 4, 99)):
            with self.subTest(category=category):
                card = re.search(rf'<article\b[^>]*\bdata-category="{category}"[^>]*>(.*?)</article>',
                                 html, re.DOTALL)
                self.assertIsNotNone(card, f'{category} progress card missing from overview')
                self.assertRegex(card.group(1),
                    rf'<span\b[^>]*\bdata-progress-count\b[^>]*>\s*{owned}\s*/\s*{total}\s+collected\s*</span>')
        self.assertIn('Museum collections', html)

    def test_collection_filters_include_offcanvas_drawer_controls(self):
        response = self.client.get('/collections/fish?month=all')
        self.assertEqual(response.status_code, 200, response.data[:300])
        self.assertIn(b'id="filter-drawer-toggle"', response.data)
        self.assertIn(b'aria-expanded="false"', response.data)
        self.assertIn(b'id="filter-drawer-backdrop" hidden', response.data)
        self.assertIn(b'id="filter-drawer-close"', response.data)
        self.assertIn(b'class="filters panel filters-sidebar filter-drawer"', response.data)
        self.assertIn(b'name="hemisphere"', response.data)

    def test_reset_filters_to_current_month_and_missing(self):
        from urllib.parse import parse_qs, urlsplit
        with test_db(self.app.config['DATABASE']) as conn:
            conn.execute("INSERT INTO owned_items(user_id,category,name) VALUES(?,?,?)", (self.uid,'fish',self.first_fish))
        for category in ('fish','bugs','deepsea','fossil','art','diy','garden','gyroid','music','miles'):
            with self.subTest(category=category):
                response = self.client.get(f'/collections/{category}?reset=1&status=owned&month=5&q=old')
                self.assertEqual(response.status_code,302)
                expected = {'status':['missing']}
                if category in ('fish','bugs','deepsea'): expected['month']=['current']
                self.assertEqual(parse_qs(urlsplit(response.location).query),expected)
                html = self.client.get(response.location).get_data(as_text=True)
                self.assertIn('value="missing" selected',html)
                self.assertNotIn('data-item-owned="1"',html)
                self.assertIn('>Reset</a>',html)
                if 'month' in expected: self.assertIn('value="current" selected',html)

    def test_initial_collection_filters_match_reset_and_allow_explicit_status(self):
        categories = ('fish','bugs','deepsea','fossil','art','diy','garden','gyroid','music','miles')
        # Choose a year-round creature so the default month cannot hide the
        # collected item independently of the status filter.
        with test_db(self.app.config['DATABASE']) as conn:
            for category in categories:
                rows = conn.execute('SELECT name,metadata FROM catalog_items WHERE category=? ORDER BY position', (category,))
                name = next(name for name, raw in rows if category not in ('fish','bugs','deepsea')
                            or json.loads(raw).get('months', {}).get('north') == '111111111111')
                conn.execute('INSERT INTO owned_items(user_id,category,name) VALUES(?,?,?)', (self.uid,category,name))
        for category in categories:
            with self.subTest(category=category):
                base = f'/collections/{category}'
                default = self.client.get(base)
                self.assertEqual(default.status_code,200)
                self.assertIn(b'value="missing" selected',default.data)
                self.assertNotIn(b'data-item-owned="1"',default.data)
                self.assertIn(b'data-item-owned="0"',default.data)
                if category in ('fish','bugs','deepsea'):
                    self.assertIn(b'value="current" selected',default.data)
                reset = self.client.get(base+'?reset=1',follow_redirects=True)
                self.assertEqual(re.findall(rb'data-item-name="([^"]+)"',default.data),
                                 re.findall(rb'data-item-name="([^"]+)"',reset.data))
                all_items = self.client.get(base+'?month=all&status=all&view=all')
                self.assertIn(b'value="all" selected>All items',all_items.data)
                self.assertEqual(all_items.data.count(b'data-item-owned="1"'),1)
                owned = self.client.get(base+'?month=all&status=owned')
                self.assertEqual(owned.data.count(b'data-item-owned="1"'),1)
                self.assertNotIn(b'data-item-owned="0"',owned.data)

    def test_all_collection_pages_render_with_populated_cards(self):
        for category in ('fish','bugs','deepsea','fossil','art','diy','garden','gyroid','music','miles'):
            with self.subTest(category=category):
                response = self.client.get(f'/collections/{category}?month=all')
                self.assertEqual(response.status_code, 200, response.data[:500])
                self.assertIn(b'Incomplete' if category == 'miles' else b'Mark collected', response.data)

    def test_seasonal_group_and_ability_to_browse_other_months(self):
        response = self.client.get('/collections/fish?month=5')
        self.assertEqual(response.status_code, 200, response.data[:500])
        self.assertIn(b'Available in May', response.data)
        self.assertIn(b'Available year-round', response.data)
        self.assertIn(b'New', response.data)
        self.assertNotIn(b'Available in November', response.data)

    def test_paintings_and_sculptures_are_separate(self):
        response = self.client.get('/collections/art?month=all')
        self.assertEqual(response.status_code, 200, response.data[:500])
        self.assertIn(b'Paintings', response.data)
        self.assertIn(b'Sculptures', response.data)

    def test_size_labels_are_readable(self):
        response = self.client.get('/collections/fish?month=all')
        self.assertEqual(response.status_code, 200, response.data[:500])
        self.assertNotIn(b'<strong>5</strong>', response.data)
        self.assertNotIn(b'<strong>6</strong>', response.data)

    def test_bunny_day_renders_cards(self):
        response = self.client.get('/events/bunny')
        self.assertEqual(response.status_code, 200, response.data[:500])
        self.assertIn(b'Bunny Day', response.data)
        self.assertIn(b'collect-form', response.data)

    def test_expanded_calendar_and_recipe_routes(self):
        response = self.client.get('/events?year=2026&status=all')
        self.assertEqual(response.status_code,200)
        for label in (b'Fishing Tourney',b'Bug-Off',b'International Museum Day',b'Nature Day',b'Festive ornament season',b'Cowherd'):
            self.assertIn(label,response.data)
        self.assertIn(b'data-clock-readout',response.data)
        response = self.client.get('/events?year=2026&month=4&group=shopping&status=all')
        self.assertIn(b'Nature Day',response.data)
        self.assertNotIn(b'Fishing Tourney',response.data)
        response = self.client.get('/events/recipes/halloween')
        self.assertEqual(response.status_code,200)
        self.assertIn(b'Spooky arch',response.data)
        self.assertIn(b'Recipes (18)',response.data)
        self.assertNotIn(b'Bunny Day arch',response.data)
        self.assertEqual(self.client.get('/events/recipes/not-real').status_code,404)
        self.assertEqual(self.client.get('/events/nature',follow_redirects=True).status_code,200)

    def test_sidebar_hemisphere_filter_preserves_account_setting(self):
        north = self.client.get('/collections/fish?month=5&hemisphere=north')
        south = self.client.get('/collections/fish?month=5&hemisphere=south')
        self.assertEqual(north.status_code, 200)
        self.assertEqual(south.status_code, 200)
        self.assertIn(b'name="hemisphere"', south.data)
        self.assertIn(b'Southern Hemisphere', south.data)
        self.assertIn(b'Available in May', south.data)
        with test_db(self.app.config['DATABASE']) as db:
            self.assertEqual(db.execute('SELECT hemisphere FROM users WHERE id=?',
                                        (self.uid,)).fetchone()[0], 'north')
        # /collections/<category> is still a GET route. The retired POST
        # endpoint therefore returns 405 (method not allowed), not 404.
        # A GET with the nonexistent category still correctly returns 404.
        retired = self.client.post('/collections/hemisphere',
            data={'_csrf':'test-csrf-token','hemisphere':'south','category':'fish'})
        self.assertEqual(retired.status_code, 405)
        self.assertEqual(self.client.get('/collections/hemisphere').status_code, 404)
        with test_db(self.app.config['DATABASE']) as db:
            self.assertEqual(db.execute('SELECT hemisphere FROM users WHERE id=?',
                                        (self.uid,)).fetchone()[0], 'north')

    def test_southern_hemisphere_and_collecting_item(self):
        with test_db(self.app.config['DATABASE']) as conn:
            conn.execute("UPDATE users SET hemisphere='south' WHERE id=?", (self.uid,))
        response = self.client.get('/collections/fish?month=all')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'Southern Hemisphere', response.data)
        result = self.client.post('/collection/set', data={
            '_csrf':'test-csrf-token', 'category':'fish',
            'name':self.first_fish, 'have':'1'}, follow_redirects=True)
        self.assertEqual(result.status_code, 200, result.data[:500])
        with test_db(self.app.config['DATABASE']) as conn:
            count = conn.execute("SELECT COUNT(*) FROM owned_items WHERE user_id=? AND category='fish' AND name=?",
                                 (self.uid, self.first_fish)).fetchone()[0]
        self.assertEqual(count, 1)


# Collection templates

class ItemCardTemplateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env = card_template_environment()
        cls.macro = cls.env.get_template('_item_card.html').module.item_card

    def test_months_render_for_both_hemispheres_without_page_context(self):
        item = {'name':'Example fish', 'position':1, 'price':100,
                'owned':False, 'image':False,
                'meta': {'months':{'north':'111111111111', 'south':'000011110000'}}}
        northern = str(self.macro(item, 'fish', 'token', 'north'))
        southern = str(self.macro(item, 'fish', 'token', 'south'))
        self.assertIn('Example fish', northern)
        self.assertIn('Mark collected', northern)
        self.assertEqual(northern.count('class="active"'), 12)
        self.assertEqual(southern.count('class="active"'), 4)

    def test_other_collections_and_missing_month_data(self):
        item = {'name':'Example recipe', 'position':1, 'price':None,
                'owned':True, 'image':False, 'meta':{'kind':'DIY'}}
        html = str(self.macro(item, 'diy', 'token', 'south'))
        self.assertIn('Collected', html)
        self.assertIn('Example recipe', html)

    def test_malformed_months_do_not_crash_page(self):
        item = {'name':'Example artwork', 'position':1, 'price':None,
                'owned':False, 'image':False, 'meta':{'months':'invalid'}}
        html = str(self.macro(item, 'art', 'token', 'north'))
        self.assertIn('Example artwork', html)


# Display

class DisplayTests(unittest.TestCase):
    def test_original_fish_shadow_names_restored(self):
        self.assertEqual(display_metadata('fish', {'size': '5'})['size'], 'Huge')
        self.assertEqual(display_metadata('fish', {'size': '6'})['size'], 'Massive')
        self.assertEqual(display_metadata('fish', {'size': '4 (Fin)'})['size'], 'Large (Fin)')
        self.assertEqual(display_metadata('fish', {'size': '6 (Fin)'})['size'], 'Massive (Fin)')
        self.assertEqual(display_metadata('fish', {'size': 'Narrow'})['size'], 'Narrow')

    def test_catalog_not_mutated(self):
        original = {'size': '5', 'location': 'River'}
        transformed = display_metadata('fish', original)
        self.assertEqual(transformed['size'], 'Huge')
        self.assertEqual(original['size'], '5')

    def test_diy_sizes_are_readable(self):
        self.assertEqual(display_metadata('diy', {'size': {'width': 2, 'height': 3}})['size'], '2 × 3')
        self.assertEqual(display_metadata('diy', {'type': 'wallpaperFlooringRug'})['type'],
                         'Wallpaper / Flooring / Rug')
        self.assertEqual(display_metadata('fossil', {'type': 'standalone'})['type'], 'Standalone')

    def test_season_start_end_wraps_year(self):
        # Dec + Jan season, absent in Nov and Feb.
        meta = {'months': {'north': '100000000001', 'south': '000000000000'}}
        dec = calendar_badges(meta, 'north', 12)
        jan = calendar_badges(meta, 'north', 1)
        self.assertTrue(dec['new'])
        self.assertFalse(dec['leaving'])
        self.assertFalse(jan['new'])
        self.assertTrue(jan['leaving'])
        self.assertFalse(calendar_badges(meta, 'south', 12)['seasonal'])

    def test_shared_card_preparation_keeps_selected_month_separate_from_live_clock(self):
        item={'meta':{'months':{'north':'100000000001','south':'000000000000'},'time':'All day'}}
        moment=datetime(2026,12,22,12)
        prepare_card_availability(item,'fish','north',moment,1)
        self.assertTrue(item['badges']['leaving'])
        self.assertTrue(item['available_now'])
        prepare_card_availability(item,'fish','north',moment,None)
        self.assertFalse(any(item['badges'].values()))
        self.assertTrue(item['available_now'])
        prepare_card_availability(item,'fish','south',moment,12)
        self.assertFalse(item['available_now'])
        other={'meta':{}}
        prepare_card_availability(other,'furniture','north',moment,None)
        self.assertNotIn('catch_schedule',other)

    def test_year_round_classification(self):
        meta = {'months': {'north': '111111111111'}}
        for month in (1, 7, 12):
            result = calendar_badges(meta, 'north', month)
            self.assertTrue(result['year_round'])
            self.assertFalse(result['new'])
            self.assertFalse(result['leaving'])

    def test_available_now_overnight_and_daytime(self):
        meta = {'months': {'north': '111111111111'}, 'time': '4 PM - 9 AM'}
        self.assertTrue(currently_catchable(meta, 'north', datetime(2026, 11, 22, 23, 30)))
        self.assertTrue(currently_catchable(meta, 'north', datetime(2026, 11, 22, 6, 30)))
        self.assertFalse(currently_catchable(meta, 'north', datetime(2026, 11, 22, 12, 30)))

    def test_available_now_multiple_windows_and_unicode_dash(self):
        meta = {'months': {'north': '111111111111'}, 'time': '9 AM – 4 PM, 9 PM – 4 AM'}
        self.assertTrue(currently_catchable(meta, 'north', datetime(2026, 11, 22, 22, 0)))
        self.assertTrue(currently_catchable(meta, 'north', datetime(2026, 11, 22, 10, 0)))
        self.assertFalse(currently_catchable(meta, 'north', datetime(2026, 11, 22, 18, 0)))
        meta['time'] = '4 AM - 8 AM & 5 PM - 7 PM'
        self.assertTrue(currently_catchable(meta, 'north', datetime(2026, 11, 22, 18, 0)))
        self.assertFalse(currently_catchable(meta, 'north', datetime(2026, 11, 22, 12, 0)))

    def test_season_blocks_real_time_label(self):
        meta = {'months': {'north': '000000000000'}, 'time': 'All day'}
        self.assertFalse(currently_catchable(meta, 'north', datetime(2026, 11, 22, 12, 0)))


# Feature recovery

class CardTemplateTests(unittest.TestCase):
    def test_missing_images_have_visible_fallback(self):
        env = card_template_environment(autoescape=False)
        item = {'name':'Unillustrated recipe', 'position':4, 'price':100,
                'meta': {'type':'Housewares', 'sources':['Villager'],
                         'materials':[{'name':'Wood', 'quantity':3}]},
                'owned':False, 'image':False}
        html = str(env.get_template('_item_card.html').module.item_card(item, 'diy', 'secret', 'north'))
        self.assertIn('item-artwork-placeholder', html)
        self.assertIn('Artwork unavailable', html)
        self.assertIn('Found:', html)
        self.assertIn('Wood', html)

    def test_art_forgery_hint_is_visible_without_a_dropdown(self):
        env = card_template_environment(autoescape=False)
        item = {'name':'Example painting', 'position':1, 'price':None,
                'meta':{'kind':'Painting','forgery':True, 'clues':['Check the eyes']},
                'owned':False, 'image':False}
        html = str(env.get_template('_item_card.html').module.item_card(item, 'art', 'secret', 'north'))
        self.assertIn('Check the eyes', html)
        self.assertIn('art-forgery-warning', html)
        self.assertIn('Fake version exists', html)
        self.assertEqual(html.count('Check the eyes'), 1)
        self.assertNotIn('More forgery clues', html)
        self.assertNotIn('<details', html)


@unittest.skipIf(create_app is None, 'Flask runtime unavailable; runs in GitHub CI')
class InteractiveCollectionRouteTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        with patch.dict(os.environ, {'DATA_DIR': temp.name, 'TZ':'America/Chicago'}):
            self.app = create_app({'TESTING':True})
        with test_db(self.app.config['DATABASE']) as db:
            self.uid = db.execute("INSERT INTO users(username,password_hash,display_name,is_admin,hemisphere) "
                                  "VALUES ('user1','unused','User',1,'north')").lastrowid
            self.fish = db.execute("SELECT name FROM catalog_items WHERE category='fish' ORDER BY position LIMIT 1").fetchone()[0]
        self.client = self.app.test_client()
        with self.client.session_transaction() as session:
            session['uid'] = self.uid
            session['csrf'] = 'valid-csrf'

    def test_full_small_category_and_grouped_pagination(self):
        for category, expected in [('fish',80),('bugs',80),('deepsea',40),('fossil',73),('art',43),('garden',89),('gyroid',36),('music',107),('miles',99)]:
            with self.subTest(category=category):
                response = self.client.get(f'/collections/{category}?month=all')
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.data.count(b'<article class="item-card '), expected)
                self.assertNotIn(b'Page 1 of 2', response.data)
        response = self.client.get('/collections/fish?month=5')
        self.assertEqual(response.status_code,200)
        self.assertIn(b'Available in May', response.data)
        self.assertIn(b'Available year-round', response.data)
        self.assertNotIn(b' on this page', response.data)
        self.assertNotIn(b'Page 1 of 2', response.data)

    def test_diy_progressively_loads_for_pi(self):
        response = self.client.get('/collections/diy?sort=catalog')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data.count(b'<article class="item-card '), 60)
        self.assertIn(b'Show 60 more recipes', response.data)
        self.assertIn(f'Show all {DIY_COUNT}'.encode(), response.data)
        second = self.client.get('/collections/diy?sort=catalog&limit=120')
        self.assertEqual(second.data.count(b'<article class="item-card '), 120)

    def test_uncollected_filter_reflects_server_confirmed_changes(self):
        before = self.client.get('/collections/fish?month=all&status=missing')
        self.assertIn(b'80 results', before.data)
        saved = self.client.post('/collection/set',data={
            '_csrf':'valid-csrf','category':'fish','name':self.fish,'have':'1'},
            headers={'Accept':'application/json'})
        self.assertEqual(saved.status_code,200)
        self.assertTrue(saved.json['owned'])
        after = self.client.get('/collections/fish?month=all&status=missing')
        self.assertIn(b'79 results', after.data)
        self.assertIn(b'1 / 80 collected', after.data)
        self.assertNotIn(f'name="name" value="{self.fish}"'.encode(), after.data)
        removed = self.client.post('/collection/set',data={
            '_csrf':'valid-csrf','category':'fish','name':self.fish,'have':'0'},
            headers={'Accept':'application/json'})
        self.assertFalse(removed.json['owned'])
        reset = self.client.get('/collections/fish?month=all&status=missing')
        self.assertIn(b'80 results', reset.data)
        with test_db(self.app.config['DATABASE']) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM owned_items WHERE user_id=?',
                                        (self.uid,)).fetchone()[0],0)

    def test_money_tree_timeline_and_preservation(self):
        first = self.client.get('/checklist')
        self.assertEqual(first.status_code,200)
        self.assertIn(b'Seven-day money tree history', first.data)
        self.assertEqual(first.data.count(b'class="tree-day"'),7)
        recorded = self.client.post('/checklist/tree',data={
            '_csrf':'valid-csrf','day':'2026-11-22','outcome':'fertile', 'week':'0'})
        self.assertEqual(recorded.status_code,302)
        with test_db(self.app.config['DATABASE']) as db:
            self.assertEqual(db.execute('SELECT outcome FROM money_tree_journal WHERE user_id=? AND day=?',
                (self.uid,'2026-11-22')).fetchone()[0], 'fertile')
        self.assertEqual(self.client.get('/checklist?week=1').status_code,200)
        removed = self.client.post('/checklist/tree',data={
            '_csrf':'valid-csrf','day':'2026-11-22','outcome':'remove', 'week':'0'})
        self.assertEqual(removed.status_code,302)


    def test_official_fossil_names_share_legacy_history(self):
        import io
        payload={'_csrf':'valid-csrf','category':'fossil','name':'Pachysaurus skull','have':'1'}
        response=self.client.post('/collection/set',data=payload,headers={'Accept':'application/json'})
        self.assertEqual(response.status_code,200)
        stamp=response.json['changed_at']
        response=self.client.post('/collection/set',data=payload|{'name':'Pachy skull'},headers={'Accept':'application/json'})
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.json['changed_at'],stamp)
        for name in ('Pachysaurus%20skull','Pachy%20skull'):
            response=self.client.get('/collectible/fossil/'+name)
            self.assertEqual(response.status_code,200)
            self.assertIn(b'Pachycephalosaurus',response.data)
            self.assertIn(b'Pachy skull',response.data)
        response=self.client.get('/search?q=Pachycephalosaurus')
        self.assertEqual(response.status_code,200)
        self.assertIn(b'Pachy skull',response.data)
        self.assertIn(b'Pachy tail',response.data)
        backup={'collections':{'fossil':['Pachy skull']},'collectionHistory':[{'category':'fossil','name':'Pachy skull','changed_at':stamp,'legacy':0}]}
        response=self.client.post('/data/import-progress',data={'_csrf':'valid-csrf','mode':'replace','file':(io.BytesIO(json.dumps(backup).encode()),'progress.json')})
        self.assertEqual(response.status_code,302)
        with test_db(self.app.config['DATABASE']) as db:
            self.assertEqual(db.execute('SELECT category,name FROM owned_items WHERE user_id=?',(self.uid,)).fetchall(),[('fossil','Pachysaurus skull')])
            self.assertEqual(db.execute('SELECT changed_at FROM collection_history WHERE user_id=?',(self.uid,)).fetchone()[0],stamp)


class CollectionHistoryValidation(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.executescript('''PRAGMA foreign_keys=ON;
            CREATE TABLE users(id INTEGER PRIMARY KEY);
            INSERT INTO users VALUES(1),(2);
            CREATE TABLE owned_items(user_id INTEGER,category TEXT,name TEXT,PRIMARY KEY(user_id,category,name));
            INSERT INTO owned_items VALUES(1,'fish','A'),(1,'fish','B'),(2,'fish','A');''')

    def test_upgrade_initializes_once_and_preserves_checkmarks(self):
        from app.collection_history import initialize_history, state
        with patch('app.collection_history.now_ms',return_value=1000): initialize_history(self.db)
        with patch('app.collection_history.now_ms',return_value=2000): initialize_history(self.db)
        self.assertEqual(state(self.db,1,'fish','A'),dict(owned=True,changed_at=1000,legacy=True))
        self.assertEqual(state(self.db,2,'fish','A')['changed_at'],1000)
        self.assertEqual(self.db.execute('SELECT count(*) FROM owned_items').fetchone()[0],3)

    def test_offline_timestamp_retry_undo_and_isolation(self):
        from app.collection_history import initialize_history,set_owned,state
        initialize_history(self.db)
        self.assertEqual(set_owned(self.db,1,'fish','A',False,2000)['changed_at'],2000)
        self.assertEqual(set_owned(self.db,1,'fish','A',True,3000,expected=2000)['changed_at'],3000)
        self.assertEqual(set_owned(self.db,1,'fish','A',True,4000)['changed_at'],3000)
        self.assertTrue(set_owned(self.db,1,'fish','A',False,2500)['conflict'])
        self.assertTrue(set_owned(self.db,1,'fish','A',False,5000,expected=2000)['conflict'])
        self.assertTrue(state(self.db,2,'fish','A')['legacy'])
        self.assertTrue(state(self.db,1,'fish','A')['owned'])
        self.assertFalse(set_owned(self.db,1,'fish','A',False,6000,expected=3000)['owned'])
        self.assertEqual(state(self.db,1,'fish','A')['changed_at'],6000)
        self.assertEqual(set_owned(self.db,1,'diy','Recipe',True,7000)['changed_at'],7000)

    def test_sort_and_timezone(self):
        from app.collection_history import history_sort,history_label
        stamp = 1796479200000
        items = [dict(name='B',changed_at=stamp,owned=True,legacy=True),dict(name='A',changed_at=stamp,owned=True,legacy=True),dict(name='C',changed_at=stamp+1000,owned=True,legacy=False),dict(name='D',changed_at=None,owned=False)]
        history_sort(items,'collected_recent'); self.assertEqual([i['name'] for i in items],['C','A','B','D'])
        history_sort(items,'collected_oldest'); self.assertEqual([i['name'] for i in items],['A','B','C','D'])
        self.assertIn('Previously collected',history_label(items[0],'America/Chicago'))
        self.assertIn('CST',history_label(items[0],'America/Chicago'))
        self.assertIn('JST',history_label(items[0],'Asia/Tokyo'))

    def test_sqlite_backup_preserves_collection_history(self):
        from app.collection_history import initialize_history,set_owned,state
        initialize_history(self.db); set_owned(self.db,1,'fish','A',False,12345)
        self.db.commit()
        other = sqlite3.connect(':memory:'); self.addCleanup(other.close)
        self.db.backup(other)
        self.assertEqual(state(other,1,'fish','A'),state(self.db,1,'fish','A'))
        initialize_history(other)
        self.assertEqual(state(other,1,'fish','A')['changed_at'],12345)


if __name__ == "__main__":
    unittest.main()


class CollectionViewTests(unittest.TestCase):
    def test_facet_selection_and_filter_order(self):
        from werkzeug.datastructures import MultiDict
        from app.collection_view import facets_and_selection, filter_items
        items=[
            dict(name='First',owned=True,meta=dict(kind='A',sources=['Beach','Shop'])),
            dict(name='Second',owned=False,meta=dict(kind='A',sources=['Shop'])),
            dict(name='Third',owned=False,meta=dict(kind='B',sources=['Beach'])),
            dict(name='Fourth',owned=False,meta=dict(kind='C',sources=['Shop']))]
        facets,selected,mask=facets_and_selection(items,MultiDict([
            ('kind','A'),('kind','A'),('kind','B'),('kind','invalid'),('sources','Shop')]))
        self.assertEqual(facets['kind'],['A','B','C'])
        self.assertEqual(selected['kind'],['A','B'])
        with patch('app.collection_view.matches_query',return_value=True) as query:
            result=filter_items(items,q='second',status='missing',facet_mask=mask,month='all',
                                season='all',hemi='north',variant_progress={},variant_filter='all')
        self.assertEqual(result,[items[1]])
        query.assert_called_once_with(items[1],'second')

    def test_exact_facet_bitsets_match_independent_row_oracle(self):
        from itertools import product
        from werkzeug.datastructures import MultiDict
        from app.collection_view import facets_and_selection, facet_candidates, filter_items
        items=[dict(name=str(i),owned=i%3==0,
                    meta={'kind':('A','B','Unknown')[i%3],
                          'location':('Sea','Pier',None)[i%3],
                          'sources':(['Beach','Shop'],['Shop','Shop',None],'Beach',None)[i%4]})
               for i in range(137)]
        for kinds,locations,sources in product(
                ([],['A'],['A','B','invalid'],['invalid']),
                ([],['Sea'],['Pier'],['Sea','Pier']),
                ([],['Beach'],['Shop'],['Beach','Shop'])):
            params=MultiDict([*(('kind',v) for v in kinds),*(('location',v) for v in locations),
                              *(('sources',v) for v in sources)])
            facets,selected,mask=facets_and_selection(items,params)
            expected=[]
            for row in items:
                meta=row['meta']
                raw=meta['sources']
                source_values=raw if isinstance(raw,list) else [raw]
                if ((not selected['kind'] or meta['kind'] in selected['kind'])
                        and (not selected['location'] or meta['location'] in selected['location'])
                        and (not selected['sources'] or any(v in selected['sources'] for v in source_values))):
                    expected.append(row)
            self.assertEqual(list(facet_candidates(items,mask)),expected)
            self.assertEqual(filter_items(items,q='',status='missing',facet_mask=mask,month='all',
                             season='all',hemi='north',variant_progress={},variant_filter='all'),
                             [row for row in expected if not row['owned']])
            self.assertEqual(facets['sources'],['Beach','Shop'])
        self.assertEqual(facets_and_selection(items,MultiDict([('kind','invalid')]))[2],None)
        self.assertEqual(facets_and_selection(items,MultiDict([('kind','A'),('location','Pier')]))[2],0)
        self.assertEqual(facets_and_selection([],MultiDict([('kind','A')]))[2],None)

    def test_group_order_and_pagination(self):
        from app.collection_view import KIND_GROUPS, kind_groups, page_limit, sort_items
        from werkzeug.datastructures import MultiDict
        items=[dict(name=name,position=pos,meta={'kind':kind}) for pos,name,kind in (
            (3,'a','Roof'),(1,'b','Mailbox'),(2,'c','Roof'),(4,'d','Siding'))]
        ordered=sort_items(items,'catalog')
        groups=kind_groups('house_exteriors',ordered)
        self.assertEqual([title for title,_ in groups],['Mailboxes','Roofs','Siding'])
        self.assertEqual([r['name'] for r in groups[1][1]],['c','a'])
        self.assertEqual(len(KIND_GROUPS),5)
        for params,expected in [({},60),({'limit':'bad'},60),({'limit':'1'},60),
                                ({'limit':'99999'},2000),({'view':'all'},2500)]:
            self.assertEqual(page_limit(MultiDict(params),2500),expected)
