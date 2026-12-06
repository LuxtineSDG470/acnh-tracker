"""Regression coverage: dashboard."""
from __future__ import annotations

import calendar
import json
import os
import shutil
import sqlite3
import subprocess
import tempfile
import unittest
from app.dashboard import event_windows, critter_entry, section_rows, SECTIONS, catch_recommendations, overview_totals, collection_progress
from app.events import INFO, LUNAR, calendar_events, occurrences, recipe_matches
from app.visitors import visitor_calendar, visitor_rows
from datetime import date
from pathlib import Path
from unittest.mock import patch
from .support import ROOT, create_app


# Today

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


# Dashboard parity

class DashboardParityTests(unittest.TestCase):
    def test_overview_totals_exclude_recipes_and_handle_empty_catalog(self):
        stats = {'fish': {'owned': 10, 'total': 80}, 'other': {'owned': 0, 'total': 236},
                 'diy': {'owned': 16, 'total': 924}}
        self.assertEqual(overview_totals(stats), {'owned': 10, 'total': 316, 'percent': 3})
        self.assertEqual(overview_totals({'diy': stats['diy']}), {'owned': 0, 'total': 0, 'percent': 0})
        # Avoid divergent Python/JavaScript rounding at exact half-percent boundaries.
        self.assertEqual(overview_totals({'fish': {'owned': 1, 'total': 40}})['percent'], 2)

    def test_collection_progress_uses_one_query_and_excludes_orphans(self):
        from contextlib import closing
        with closing(sqlite3.connect(':memory:')) as db:
            db.executescript("""
                CREATE TABLE catalog_items(category TEXT, name TEXT);
                CREATE TABLE owned_items(user_id INTEGER, category TEXT, name TEXT);
                INSERT INTO catalog_items VALUES ('fish','A'), ('fish','B'), ('diy','C');
                INSERT INTO owned_items VALUES (1,'fish','A'), (1,'fish','retired'),
                    (2,'fish','B'), (1,'diy','C');
            """)
            queries = []
            db.set_trace_callback(queries.append)
            stats = collection_progress(db, 1)
            self.assertEqual(len(queries), 1)
            self.assertEqual(stats['fish'], {'total': 2, 'owned': 1, 'percent': 50})
            self.assertEqual(stats['diy'], {'total': 1, 'owned': 1, 'percent': 100})
            self.assertEqual(stats['bugs'], {'total': 0, 'owned': 0, 'percent': 0})
            self.assertEqual(overview_totals(stats), {'total': 2, 'owned': 1, 'percent': 50})

    def test_section_config_shared_with_browser(self):
        data = json.loads((ROOT / 'app/static/dashboard-sections.json').read_text())
        self.assertEqual(tuple(map(tuple, data)), SECTIONS)
        self.assertEqual(len({row[0] for row in data}), len(data))

    @unittest.skipUnless(shutil.which('node'), 'Node.js unavailable')
    def test_full_catalog_browser_server_ranking_parity(self):
        catalog = json.loads((ROOT / 'bundle/catalog.json').read_text())['items']
        cases = []
        expected = []
        for hemisphere in ('north', 'south'):
            model = {'critters': [critter_entry(r['category'], r['name'], r['metadata'], hemisphere)
                                  for r in catalog if r['category'] in ('fish', 'bugs', 'deepsea')]}
            ticks = [(date(2026, month, 5), minute) for month in range(1, 13) for minute in range(0, 1440, 120)]
            cases.append({'model': model, 'ticks': [[day.isoformat(), minute] for day, minute in ticks]})
            for day, minute in ticks:
                expected.append({category: [[i['name'], i['catch_status'], i['months_left'], i['catch_hours']] for i in rows]
                                 for category, rows in catch_recommendations(model, day, minute).items()})
        script = '''const {recommendationsFor}=require('./app/static/today.js');
const cases=JSON.parse(require('fs').readFileSync(0,'utf8'));
const output=[];
for(const {model,ticks} of cases) for(const [day,minute] of ticks) {
  output.push(Object.fromEntries(Object.entries(recommendationsFor(model,day,minute)).map(([category,rows])=>[category,rows.map(i=>[i.name,i.catch_status,i.months_left,i.catch_hours])])));
}
console.log(JSON.stringify(output));'''
        result = subprocess.run(['node', '-e', script], cwd=ROOT, input=json.dumps(cases), text=True,
                                capture_output=True, check=True, timeout=30)
        self.assertEqual(json.loads(result.stdout), expected)


# Event calendar

class EventCalendarTests(unittest.TestCase):
    def starts(self,year,key,hemi='north'):
        return [r['start'] for r in occurrences(year,hemi) if r['key']==key]

    def test_coverage_and_valid_ranges(self):
        self.assertEqual(sum(i['group']=='shopping' for i in INFO.values()),44)
        for year in range(2026,2032):
            for hemi in ('north','south'):
                rows=occurrences(year,hemi)
                self.assertEqual(set(INFO),{r['key'] for r in rows})
                self.assertTrue(all(r['start']<=r['end'] for r in rows))
                self.assertEqual(len(rows),len({(r['key'],r['start']) for r in rows}))

    def test_movable_holidays(self):
        for y,fest,bunny,turkey in [(2026,(2,16),(4,5),(11,26)),(2027,(2,8),(3,28),(11,25)),(2028,(2,28),(4,16),(11,23))]:
            self.assertEqual(self.starts(y,'festivale'),[date(y,*fest)])
            self.assertEqual(self.starts(y,'bunny'),[date(y,*bunny)])
            self.assertEqual(self.starts(y,'turkey'),[date(y,*turkey)])
        self.assertEqual(self.starts(2026,'bunny-prep'),[date(2026,3,29)])
        self.assertEqual(self.starts(2027,'venice'),[date(2027,1,18)])

    def test_tournaments_and_fireworks(self):
        self.assertEqual(self.starts(2026,'fishing'),[date(2026,m,d) for m,d in [(1,10),(4,11),(7,11),(10,10)]])
        self.assertEqual(self.starts(2026,'bug-off'),[date(2026,m,d) for m,d in [(6,27),(7,25),(8,22),(9,26)]])
        self.assertEqual(self.starts(2026,'bug-off','south'),[date(2026,m,d) for m,d in [(1,17),(2,21),(11,21),(12,19)]])
        self.assertEqual(len(self.starts(2026,'fireworks')),5)
        self.assertEqual(len(self.starts(2028,'fireworks')),4)

    def test_hemispheres_and_leap_year(self):
        self.assertEqual(self.starts(2026,'cherry'),[date(2026,4,1)])
        self.assertEqual(self.starts(2026,'cherry','south'),[date(2026,10,1)])
        self.assertEqual(self.starts(2026,'winter-solstice','south'),[date(2026,6,15)])
        r=next(r for r in occurrences(2027,'south') if r['key']=='shells')
        self.assertEqual(r['end'],date(2028,2,29))

    def test_carryovers_and_filter(self):
        jan=calendar_events(2027,'north',date(2027,1,3),1)
        self.assertIn(('ornaments','active'),[(r['key'],r['status']) for r in jan])
        self.assertIn(('snow','active'),[(r['key'],r['status']) for r in jan])
        self.assertIn(('shogatsu','active'),[(r['key'],r['status']) for r in jan])
        self.assertEqual(len(jan),len({(r['key'],r['start']) for r in jan}))
        april=calendar_events(2027,'north',date(2027,4,22),4,'shopping')
        self.assertTrue(all(r['group']=='shopping' for r in april))
        self.assertEqual(next(r for r in april if r['key']=='nature')['status'],'active')
        after=calendar_events(2027,'north',date(2027,4,23),4,'shopping')
        self.assertEqual(next(r for r in after if r['key']=='nature')['status'],'past')
        self.assertEqual([r for r in occurrences(2027,'north') if r['key']=='nature'][0]['start'],date(2027,4,15))

    def test_lunar_dates_do_not_guess(self):
        self.assertEqual(self.starts(2026,'lunar-shop'),[date(2026,2,15)])
        self.assertEqual(self.starts(2027,'dragon-boat'),[date(2027,5,31)])
        self.assertEqual(self.starts(2027,'cowherd'),[date(2027,7,30)])
        self.assertEqual(self.starts(2027,'moon'),[date(2027,9,6)])
        self.assertEqual(self.starts(2032,'lunar-shop'),[])
        self.assertTrue(self.starts(2032,'bunny'))

    def test_recipe_groups_use_exact_catalog_tags(self):
        catalog=json.loads((ROOT/'bundle/catalog.json').read_text())
        recipes=[r for r in catalog['items'] if r['category']=='diy']
        expected={'bunny':40,'halloween':18,'turkey':12,'snow':26,'ornaments':18,'cherry':15,'bamboo':12,'mushrooms':12,'acorns':10,'maple':10,'shells':9,'wedding':2,'toy-day':2,'festivale':1,'shamrock':1}
        for key,count in expected.items():
            self.assertEqual(sum(recipe_matches(r['metadata'],INFO[key]['recipe']) for r in recipes),count,key)
        self.assertFalse(recipe_matches({'materials':[{'name':'Egg'}]},'Bunny Day'))


# Visitors

class VisitorTests(unittest.TestCase):
    def model(self, day, hemi='north'):
        return {'visitors':visitor_calendar(day,event_windows(day,hemi))}

    def test_sunday_turnips_and_game_day_rollover(self):
        day=date(2026,12,6); model=self.model(day)
        self.assertEqual([v['key'] for v in visitor_rows(model,day,299)['scheduled']],['kk'])
        for minute, text in [(300,'Scheduled now'),(719,'Scheduled now'),(720,'Scheduled hours ended')]:
            row=visitor_rows(model,day,minute)['scheduled'][0]
            self.assertEqual(row['key'],'daisy'); self.assertTrue(row['note'].startswith(text))
        self.assertEqual(visitor_rows(model,date(2026,12,7),300)['scheduled'],[])

    def test_weekday_visitors_are_never_confirmed(self):
        day=date(2026,12,7); model=self.model(day)
        rows=visitor_rows(model,day,600)
        self.assertEqual(rows['scheduled'],[])
        by_key={v['key']:v for v in rows['other']}
        for key in ['redd','gulliver','gullivarrr','leif','cj','flick','kicks','label','saharah']:
            self.assertIn('Possible now · not confirmed',by_key[key]['note'])
        self.assertIn('Possible later',by_key['celeste']['note'])
        self.assertIn('Daily opportunity',by_key['kappn']['note'])
        self.assertIn('scallops',by_key['pascal']['note'])
        after={v['key']:v for v in visitor_rows(model,day,1320)['other']}
        self.assertIn('Usual hours ended',after['leif']['note'])
        self.assertIn('Possible now',after['redd']['note'])

    def test_concert_shift_and_weekend_rotation(self):
        # August Bug-Off Saturday + Sunday fireworks moves K.K. to Monday.
        day=date(2026,8,22); model=self.model(day)
        self.assertEqual(visitor_rows(model,day,600)['scheduled'],[])
        self.assertEqual([v['key'] for v in visitor_rows(model,date(2026,8,23),600)['scheduled']],['daisy'])
        monday=visitor_rows(model,date(2026,8,24),600)
        self.assertEqual([v['key'] for v in monday['scheduled']],['kk'])
        self.assertNotIn('celeste',[v['key'] for v in monday['other']])
        self.assertNotIn('redd',[v['key'] for v in monday['other']])
        # Northern January tournament moves K.K. to Sunday.
        day=date(2026,1,10); model=self.model(day)
        self.assertEqual([v['key'] for v in visitor_rows(model,date(2026,1,11),600)['scheduled']],['daisy','kk'])

    @unittest.skipUnless(shutil.which('node'),'Node unavailable')
    def test_browser_and_server_projection_agree(self):
        for hemi in ['north','south']:
            day=date(2026,12,31); model=self.model(day,hemi)
            cases=[[d,m] for d in model['visitors'] for m in [0,239,240,299,300,719,720,1080,1140,1200,1320,1439]]
            script="const {visitorRows}=require('./app/static/today.js');const x=JSON.parse(require('fs').readFileSync(0,'utf8'));console.log(JSON.stringify(x.cases.map(([d,m])=>visitorRows(x.model,d,m))));"
            result=subprocess.run(['node','-e',script],input=json.dumps({'model':model,'cases':cases}),text=True,capture_output=True,check=True,cwd=ROOT)
            self.assertEqual(json.loads(result.stdout),[visitor_rows(model,date.fromisoformat(d),m) for d,m in cases])

    def test_server_render_pinned_today_and_visitor_rows(self):
        from jinja2 import Environment, FileSystemLoader
        from app.dashboard import default_layout, section_rows, catch_recommendations, SECTIONS
        day=date(2026,12,6); model=dict(self.model(day),events=[],critters=[])
        layout=default_layout();layout['order'].reverse()
        env=Environment(loader=FileSystemLoader(str(ROOT/'app'/'templates')),autoescape=True)
        env.globals.update(url_for=lambda endpoint, **kwargs: '/'+endpoint, get_flashed_messages=lambda **kwargs: [])
        html=env.get_template('home.html').render(dashboard_day=day,dashboard=model,dashboard_sections=SECTIONS,
            layout=layout,layout_state={'layout':layout,'revision':1},sections=list(reversed(SECTIONS)),
            rows=section_rows(model,day),recommendations=catch_recommendations(model,day,600),
            visitors=visitor_rows(model,day,600),user={'display_name':'Player','id':1,'theme':'light'},
            categories={},icons={},hemisphere='north',overview_owned=0,overview_total=316,overview_percent=0)
        self.assertLess(html.index('YOUR ISLAND JOURNAL'),html.index('data-section="today"'))
        self.assertLess(html.index('data-section="today"'),html.index('data-overview="owned"'))
        self.assertEqual(html.count('data-section="today"'),1)
        self.assertIn('Daisy Mae',html.split('id="visitor-scheduled"')[1].split('</ul>')[0])
        self.assertIn('Kapp’n',html.split('id="visitor-other"')[1].split('</ul>')[0])
        self.assertNotIn('href=""',html)
        self.assertEqual(html.count('<details'),1)
        self.assertIn('data-section-list',html)
        self.assertNotIn('data-more-label',html)


if __name__ == "__main__":
    unittest.main()

class JournalValidation(unittest.TestCase):
    def setUp(self):
        from app.journal import SCHEMA
        from app.collection_history import SCHEMA as HISTORY
        self.db=sqlite3.connect(':memory:'); self.addCleanup(self.db.close)
        self.db.row_factory=sqlite3.Row
        self.db.executescript('''CREATE TABLE users(id INTEGER PRIMARY KEY);
            INSERT INTO users VALUES(1),(2);
            CREATE TABLE catalog_items(category TEXT,name TEXT,metadata TEXT,PRIMARY KEY(category,name));
            CREATE TABLE catalog_images(category TEXT,name TEXT,path TEXT,PRIMARY KEY(category,name));
            CREATE TABLE owned_items(user_id INTEGER,category TEXT,name TEXT,PRIMARY KEY(user_id,category,name));'''+HISTORY+SCHEMA)

    def test_milestones_only_new_and_once_per_account(self):
        from app.journal import milestone_groups,record_milestones
        from app.collection_history import set_owned
        self.db.executemany("INSERT INTO catalog_items VALUES('fish',?,'{}')",[(str(i),) for i in range(4)])
        set_owned(self.db,1,'fish','0',True)
        self.assertFalse(record_milestones(self.db,1,milestone_groups(self.db,1,'fish','1')))
        set_owned(self.db,1,'fish','1',True)
        self.assertEqual(record_milestones(self.db,1,milestone_groups(self.db,1,'fish','1'),True),['Fish: 50% milestone reached! (2/4)'])
        set_owned(self.db,1,'fish','1',False); set_owned(self.db,1,'fish','1',True)
        self.assertFalse(record_milestones(self.db,1,milestone_groups(self.db,1,'fish','1'),True))
        set_owned(self.db,2,'fish','1',True)
        self.assertEqual(record_milestones(self.db,2,milestone_groups(self.db,2,'fish','1'),True),['Fish: 25% milestone reached! (1/4)'])

    def test_seasonal_recipe_milestone(self):
        from app.journal import milestone_groups,record_milestones
        from app.collection_history import set_owned
        self.db.executemany('INSERT INTO catalog_items VALUES(?,?,?)',[('diy','A','{"season_event":"Bunny Day"}'),('diy','B','{"season_event":"Bunny Day"}'),('diy','C','{}')])
        set_owned(self.db,1,'diy','A',True)
        record_milestones(self.db,1,milestone_groups(self.db,1,'diy','B'))
        set_owned(self.db,1,'diy','B',True)
        self.assertIn('Bunny Day: 100% milestone reached! (2/2)',record_milestones(self.db,1,milestone_groups(self.db,1,'diy','B'),True))

    def test_event_rewards_and_legacy_history(self):
        from app.journal import REWARD_GROUPS,reward_rows,initialize_reward_history
        from app.collection_history import set_owned,state
        self.assertTrue(set(REWARD_GROUPS)<=set(INFO))
        self.assertEqual(len({n for k,items in REWARD_GROUPS.items() if INFO[k]['group']=='shopping' for n in items}),92)
        self.assertTrue(all(k in REWARD_GROUPS for k,v in INFO.items() if v['group']=='shopping'))
        set_owned(self.db,1,'diy','Spooky wall',True)
        initialize_reward_history(self.db)
        self.assertTrue(state(self.db,1,'reward','Spooky wall')['owned'])
        self.assertFalse(state(self.db,2,'reward','Spooky wall')['owned'])
        set_owned(self.db,1,'reward','Spooky wall',False)
        initialize_reward_history(self.db)
        self.assertFalse(state(self.db,1,'reward','Spooky wall')['owned'])
        self.db.execute("INSERT INTO catalog_items VALUES('diy','Bunny Day basket','{}')")
        set_owned(self.db,1,'diy','Bunny Day basket',True)
        row=next(r for r in reward_rows(self.db,1,'bunny','UTC') if r['name']=='Bunny Day basket')
        self.assertTrue(row['owned']); self.assertEqual(row['category'],'diy')

    def test_golden_progress_uses_actual_catalog_and_manual_account_values(self):
        from app.journal import golden_rows
        from app.collection_history import set_owned
        self.db.execute("INSERT INTO catalog_items VALUES('fish','A','{}')")
        set_owned(self.db,1,'fish','A',True); set_owned(self.db,1,'fish','orphan',True)
        self.db.execute("INSERT INTO golden_progress VALUES(1,'Golden axe',12)")
        rows={r['name']:r for r in golden_rows(self.db,1)}
        self.assertEqual(rows['Golden rod']['progress'],1);self.assertEqual(rows['Golden axe']['progress'],12)
        self.assertEqual(next(r for r in golden_rows(self.db,2) if r['name']=='Golden axe')['progress'],0)

    def test_turnip_week_prices_and_profit(self):
        from app.journal import parse_week,parse_turnips,turnip_summary
        self.assertEqual(parse_week('',date(2026,12,5)),date(2026,11,29))
        self.assertEqual(parse_week('',date(2026,12,6)),date(2026,12,6))
        with self.assertRaises(ValueError): parse_week('2026-12-05',date.today())
        buy,qty,prices=parse_turnips({'buy':'95','quantity':'100','price0':'82','price1':'156'})
        self.assertEqual(len(prices),12);self.assertIsNone(prices[2]);self.assertEqual(turnip_summary(buy,qty,prices),(156,6100))
        self.assertEqual(turnip_summary(95,100,[82]),(82,-1300))
        self.assertEqual(turnip_summary(None,None,[None]*12),(None,None))
        for bad in ({'buy':'89'},{'price0':'661'},{'price2':'-1'},{'quantity':'1.2'}):
            with self.assertRaises(ValueError): parse_turnips(bad)
