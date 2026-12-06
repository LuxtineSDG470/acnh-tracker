import json
import os
import sqlite3
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch
from app.dashboard import event_windows, critter_entry, section_rows, SECTIONS, catch_recommendations

ROOT = Path(__file__).resolve().parents[1]
try:
    from app.web import create_app
except ModuleNotFoundError as exc:
    if exc.name not in ('flask','werkzeug'):
        raise
    create_app = None


class TodayLogicTests(unittest.TestCase):
    def test_catch_and_leaving_are_distinct(self):
        item = critter_entry('fish','Test fish',{'months':{'north':'000000000001'},'time':'9 PM - 4 AM'},'north')
        model = {'events':[], 'critters':[item]}
        self.assertFalse(catch_recommendations(model,date(2026,12,31),20*60)['fish'][0]['active'])
        self.assertTrue(catch_recommendations(model,date(2026,12,31),21*60)['fish'][0]['active'])
        self.assertFalse(catch_recommendations(model,date(2026,12,31),4*60)['fish'][0]['active'])
        self.assertEqual(section_rows(model,date(2026,12,31))['leaving'],[item])
        self.assertEqual(section_rows(model,date(2027,1,1))['leaving'],[])

    def test_recommendation_priority_and_fallback(self):
        def item(name, months, rarity, hours='All day', category='fish'):
            return critter_entry(category,name,{'months':{'north':months},'rarity':rarity,'time':hours},'north')
        model={'critters':[
            item('Year round','111111111111','Very Rare'),
            item('Leaving common','000000000001','Common'),
            item('Leaving rare','000000000001','Rare'),
            item('Wrap','100000000001','Very Rare'),
            item('Later','000000000001','Very Rare','9 PM - 4 AM'),
            item('Out of season','000000000010','Very Rare'),
            item('Sea late','000000000001','Unknown','9 PM - 4 AM','deepsea'),
            item('Sea ended','000000000001','Unknown','4 AM - 9 AM','deepsea'),
        ]}
        rows=catch_recommendations(model,date(2026,12,5),600)
        self.assertEqual([r['name'] for r in rows['fish']],['Leaving rare','Leaving common','Wrap'])
        self.assertEqual([r['months_left'] for r in rows['fish']],[0,0,1])
        self.assertEqual({r['catch_status'] for r in rows['deepsea']},{'Later today','Hours ended today'})
        self.assertTrue(all(r['catch_hours'] for r in rows['deepsea']))
        self.assertEqual(rows['bugs'],[])
        night=catch_recommendations(model,date(2026,12,5),1260)
        self.assertEqual(night['fish'][0]['name'],'Later')
        self.assertTrue(night['fish'][0]['active'])

    def test_seasonal_off_hours_never_hidden_by_year_round(self):
        def item(name, months, hours, rarity='Rare'):
            return critter_entry('fish', name, {'months':{'north':months},'time':hours,'rarity':rarity}, 'north')
        yearly=[item('Year '+str(i),'111111111111','All day') for i in range(3)]
        seasonal=[item('Ended','000000000001','4 AM - 9 AM'),
                  item('Later','100000000001','9 PM - 4 AM'),
                  item('Now','110000000001','All day','Common')]
        result=catch_recommendations({'critters':yearly+seasonal},date(2026,12,5),600)['fish']
        self.assertEqual([i['name'] for i in result],['Now','Later','Ended'])
        self.assertEqual([i['catch_status'] for i in result],['Available now','Later today','Hours ended today'])
        result=catch_recommendations({'critters':yearly+seasonal[:1]},date(2026,12,5),600)['fish']
        self.assertEqual([i['name'] for i in result],['Ended','Year 0','Year 1'])
        self.assertEqual(result[0]['catch_hours'],'4 AM - 9 AM')

    def test_catch_details_use_catalog_display_labels(self):
        fish = critter_entry('fish','Fish',{'location':'River','size':'6 (Fin)','rarity':'Rare','movement':'Fast'},'north')
        self.assertEqual(fish['details'],[{'label':'Where','value':'River'},{'label':'Shadow','value':'Massive (Fin)'},{'label':'Rarity','value':'Rare'}])
        bug = critter_entry('bugs','Bug',{'location':'On trees','rarity':'Common','size':'Tiny'},'north')
        self.assertEqual(bug['details'],[{'label':'Where','value':'On trees'},{'label':'Rarity','value':'Common'}])
        sea = critter_entry('deepsea','Sea creature',{'size':'Tiny','movement':'Stationary','rarity':'Unknown'},'north')
        self.assertEqual(sea['details'],[{'label':'Where','value':'Sea (diving)'},{'label':'Shadow','value':'Tiny'},{'label':'Movement','value':'Stationary'}])
        self.assertEqual(critter_entry('fish','Missing metadata',{},'north')['details'],[])

    def test_event_groups_and_cross_year_upcoming(self):
        day = date(2026,12,30)
        windows = [dict(e,start=e['start'].isoformat(),end=e['end'].isoformat()) for e in event_windows(day,'north')]
        model = {'events':windows,'critters':[]}
        sections = section_rows(model,day)
        self.assertIn('ornaments',[e['key'] for e in sections['season']])
        self.assertIn('new-year',[e['key'] for e in sections['upcoming']])
        self.assertIn('countdown',[e['key'] for e in sections['upcoming']])
        self.assertIn('shogatsu',[e['key'] for e in sections['shopping']])
        self.assertEqual(len({(e['key'],e['start']) for key in ('today','season','shopping','upcoming') for e in sections[key]}),sum(len(sections[k]) for k in ('today','season','shopping','upcoming')))

    def test_hemisphere_and_horizon(self):
        day = date(2026,12,5)
        for hemi,key in [('north','acorns'),('south','shells')]:
            windows = [dict(e,start=e['start'].isoformat(),end=e['end'].isoformat()) for e in event_windows(day,hemi)]
            result = section_rows({'events':windows,'critters':[]},day)
            self.assertIn(key,[e['key'] for e in result['season']])
            self.assertTrue(all('2026-12-05'<e['start']<='2026-12-12' for e in result['upcoming']))
            self.assertEqual(set(result),{k for k,_,_ in SECTIONS if k != "catch"})


@unittest.skipIf(create_app is None,'Flask unavailable')
class TodayRouteTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        with patch.dict(os.environ,{'DATA_DIR':temp.name,'TZ':'America/Chicago'}):
            self.app=create_app({'TESTING':True})
        self.client=self.app.test_client()
        with sqlite3.connect(self.app.config['DATABASE']) as db:
            self.uid=db.execute("INSERT INTO users(username,password_hash,display_name,is_admin) VALUES('todaytest','hash','Test',1)").lastrowid
            self.owned=db.execute("SELECT name FROM catalog_items WHERE category='fish' LIMIT 1").fetchone()[0]
            db.execute('INSERT INTO owned_items VALUES(?,?,?)',(self.uid,'fish',self.owned))
        with self.client.session_transaction() as session:
            session['uid']=self.uid;session['csrf']='today-token'

    def test_render_and_private_data(self):
        page=self.client.get('/today')
        self.assertEqual(page.status_code,200)
        self.assertIn(b'Island Today',page.data)
        self.assertIn(b'today-model',page.data)
        response=self.client.get('/api/today?date=2027-01-01')
        model=response.get_json()
        self.assertEqual(model['year'],2027)
        self.assertIn('2027-01-01',model['visitors'])
        self.assertEqual(len(model['critters']),199)
        self.assertNotIn(('fish',self.owned),[(r['category'],r['name']) for r in model['critters']])
        self.assertEqual(response.headers['Cache-Control'],'no-store')
        self.assertEqual(self.app.test_client().get('/api/today').status_code,401)
        self.assertEqual(self.client.get('/api/today?date=invalid').status_code,200)

    def test_catch_artwork_and_details_from_existing_catalog(self):
        model = self.client.get('/api/today').get_json()
        for category, labels in [('fish',{'Where','Shadow','Rarity'}), ('bugs',{'Where','Rarity'}), ('deepsea',{'Where','Shadow','Movement','Rarity'})]:
            item = next(i for i in model['critters'] if i['category']==category)
            self.assertTrue(labels <= {d['label'] for d in item['details']})
            image = self.client.get(item['image_url'])
            self.assertEqual(image.status_code,200)
            self.assertTrue(image.mimetype.startswith('image/'))
            image.close()
        with sqlite3.connect(self.app.config['DATABASE']) as db:
            db.execute('DELETE FROM catalog_images WHERE category=? AND name=?',(item['category'],item['name']))
        revised = self.client.get('/api/today').get_json()
        self.assertIsNone(next(i for i in revised['critters'] if i['name']==item['name'] and i['category']==item['category'])['image_url'])

    def test_layout_api_cross_session_and_csrf(self):
        from app.dashboard import default_layout
        route='/api/today/layout'; headers={'X-CSRF-Token':'today-token'}
        initial=self.client.get(route).get_json()
        self.assertEqual(initial,{'layout':None,'revision':0})
        layout=default_layout();layout['order'].reverse();layout['hidden']=['season']
        payload={'layout':layout,'revision':0}
        self.assertEqual(self.client.put(route,json=payload).status_code,400)
        self.assertEqual(self.client.put(route,json=dict(payload,layout={'order':[]}),headers=headers).status_code,400)
        saved=self.client.put(route,json=payload,headers=headers)
        self.assertEqual(saved.status_code,200)
        self.assertEqual(saved.get_json(),{'layout':layout,'revision':1})
        self.assertEqual(saved.headers['Cache-Control'],'no-store')
        other=self.app.test_client()
        self.assertEqual(other.get(route).status_code,401)
        with other.session_transaction() as session: session['uid']=self.uid
        self.assertEqual(other.get(route).get_json(),saved.get_json())
        page=other.get('/today').data
        self.assertLess(page.index(b'YOUR ISLAND JOURNAL'),page.index(b'data-section="today"'))
        self.assertLess(page.index(b'data-section="today"'),page.index(b'data-overview="owned"'))
        self.assertLess(page.index(b'data-section="leaving"'),page.index(b'data-section="season"'))
        self.assertIn(b'id="visitor-possibilities"',page)
        self.assertIn(b'data-catch-category="fish"',page)
        self.assertNotIn(b'id="today-customize"',page)
        self.assertIn(b'id="today-customize"',other.get('/settings').data)
        self.assertEqual(self.client.put(route,json={'layout':default_layout(),'revision':0},headers=headers).status_code,409)
        with sqlite3.connect(self.app.config['DATABASE']) as db:
            other_uid=db.execute("INSERT INTO users(username,password_hash,display_name) VALUES('other','hash','Other')").lastrowid
        with other.session_transaction() as session: session['uid']=other_uid
        self.assertEqual(other.get(route).get_json(),initial)
        self.assertEqual(self.client.get(route).get_json(),saved.get_json())

    def test_landing_preference_preserves_overview(self):
        self.assertEqual(self.client.get('/').status_code,200)
        result=self.client.post('/settings',data={'_csrf':'today-token','hemisphere':'south','theme':'dark','timezone':'','daily_reset_mode':'automatic','landing_page':'today'})
        self.assertEqual(result.status_code,302)
        self.assertEqual(self.client.get('/').status_code,200)
        self.assertIn(b'Your collections',self.client.get('/').data)
        self.assertEqual(self.client.get('/overview').status_code,200)
        self.assertEqual(self.client.get('/api/today').get_json()['hemisphere'],'south')
        result=self.client.post('/settings',data={'_csrf':'today-token','hemisphere':'south','theme':'dark','daily_reset_mode':'automatic','landing_page':'collection'})
        self.assertEqual(result.status_code,302)
        self.assertTrue(self.client.get('/').location.endswith('/collections/fish'))

    def test_migrate_existing_users_without_reset(self):
        from app.database import init_db
        with tempfile.TemporaryDirectory() as tmp:
            path=str(Path(tmp)/'old.sqlite3')
            with sqlite3.connect(path) as db:
                db.execute('CREATE TABLE users (id INTEGER PRIMARY KEY, username TEXT, password_hash TEXT, display_name TEXT, is_admin INTEGER, hemisphere TEXT, theme TEXT, timezone TEXT, daily_reset_mode TEXT, created_at TEXT)')
                db.execute("INSERT INTO users VALUES(1,'old','hash','Old',1,'south','dark','America/Chicago','manual','2026-01-01')")
            init_db(path);init_db(path)
            with sqlite3.connect(path) as db:
                self.assertEqual(db.execute('SELECT hemisphere,theme,timezone,daily_reset_mode,landing_page,dashboard_layout,dashboard_revision FROM users').fetchone(),('south','dark','America/Chicago','manual','overview',None,0))


class LayoutPersistenceTests(unittest.TestCase):
    def test_account_isolation_and_stale_writes(self):
        from app.dashboard import default_layout, layout_state, save_layout
        with sqlite3.connect(':memory:') as db:
            db.row_factory=sqlite3.Row
            db.execute('CREATE TABLE users(id INTEGER PRIMARY KEY,dashboard_layout TEXT,dashboard_revision INTEGER DEFAULT 0)')
            db.executemany('INSERT INTO users(id) VALUES(?)',[(1,),(2,)])
            self.assertEqual(layout_state(db,1),{'layout':None,'revision':0})
            layout=default_layout();layout['order'].reverse();layout['hidden']=['season']
            self.assertEqual(save_layout(db,1,layout,0),(True,{'layout':layout,'revision':1}))
            self.assertEqual(layout_state(db,2),{'layout':None,'revision':0})
            self.assertEqual(save_layout(db,1,default_layout(),0),(False,{'layout':layout,'revision':1}))
            self.assertEqual(save_layout(db,1,layout,0),(True,{'layout':layout,'revision':1}))
            self.assertEqual(save_layout(db,2,default_layout(),0),(True,{'layout':default_layout(),'revision':1}))
            self.assertEqual(save_layout(db,1,default_layout(),1),(True,{'layout':default_layout(),'revision':2}))
            self.assertEqual(layout_state(db,2)['revision'],1)

    def test_layout_validation(self):
        from app.dashboard import default_layout, valid_layout
        self.assertTrue(valid_layout(default_layout()))
        for invalid in [None,[],{},dict(default_layout(),order=['catch']),dict(default_layout(),hidden=['bad']),dict(default_layout(),open=['catch','catch']),dict(default_layout(),hidden=[{}])]:
            self.assertFalse(valid_layout(invalid))

    def test_retired_collapse_preferences_are_ignored_without_losing_layout(self):
        from app.dashboard import default_layout, layout_state, save_layout
        layout = default_layout()
        layout['order'].reverse()
        layout['hidden'] = ['season']
        legacy = dict(layout, open=['catch'])
        with sqlite3.connect(':memory:') as db:
            db.row_factory = sqlite3.Row
            db.execute('CREATE TABLE users(id INTEGER PRIMARY KEY,dashboard_layout TEXT,dashboard_revision INTEGER DEFAULT 0)')
            db.execute('INSERT INTO users VALUES(1,?,7)', (json.dumps(legacy),))
            self.assertEqual(layout_state(db,1), {'layout':layout,'revision':7})
            self.assertEqual(save_layout(db,1,legacy,7), (True,{'layout':layout,'revision':8}))
            self.assertEqual(json.loads(db.execute('SELECT dashboard_layout FROM users').fetchone()[0]), layout)
            self.assertEqual(save_layout(db,1,legacy,7), (True,{'layout':layout,'revision':8}))
