import json
import os
import sqlite3
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch
from app.dashboard import event_windows, critter_entry, section_rows, SECTIONS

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
        self.assertEqual(section_rows(model,date(2026,12,31),20*60)['catch'],[])
        self.assertEqual(section_rows(model,date(2026,12,31),21*60)['catch'],[item])
        self.assertEqual(section_rows(model,date(2026,12,31),4*60)['catch'],[])
        self.assertEqual(section_rows(model,date(2026,12,31),12*60)['leaving'],[item])
        self.assertEqual(section_rows(model,date(2027,1,1),0)['leaving'],[])

    def test_event_groups_and_cross_year_upcoming(self):
        day = date(2026,12,30)
        windows = [dict(e,start=e['start'].isoformat(),end=e['end'].isoformat()) for e in event_windows(day,'north')]
        model = {'events':windows,'critters':[]}
        sections = section_rows(model,day,600)
        self.assertIn('ornaments',[e['key'] for e in sections['season']])
        self.assertIn('new-year',[e['key'] for e in sections['upcoming']])
        self.assertIn('countdown',[e['key'] for e in sections['upcoming']])
        self.assertIn('shogatsu',[e['key'] for e in sections['shopping']])
        self.assertEqual(len({(e['key'],e['start']) for key in ('today','season','shopping','upcoming') for e in sections[key]}),sum(len(sections[k]) for k in ('today','season','shopping','upcoming')))

    def test_hemisphere_and_horizon(self):
        day = date(2026,12,5)
        for hemi,key in [('north','acorns'),('south','shells')]:
            windows = [dict(e,start=e['start'].isoformat(),end=e['end'].isoformat()) for e in event_windows(day,hemi)]
            result = section_rows({'events':windows,'critters':[]},day,0)
            self.assertIn(key,[e['key'] for e in result['season']])
            self.assertTrue(all('2026-12-05'<e['start']<='2026-12-12' for e in result['upcoming']))
            self.assertEqual(set(result),{k for k,_,_ in SECTIONS})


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
        self.assertEqual(len(model['critters']),199)
        self.assertNotIn(('fish',self.owned),[(r['category'],r['name']) for r in model['critters']])
        self.assertEqual(response.headers['Cache-Control'],'no-store')
        self.assertEqual(self.app.test_client().get('/api/today').status_code,401)
        self.assertEqual(self.client.get('/api/today?date=invalid').status_code,200)

    def test_landing_preference_preserves_overview(self):
        self.assertEqual(self.client.get('/').status_code,200)
        result=self.client.post('/settings',data={'_csrf':'today-token','hemisphere':'south','theme':'dark','timezone':'','daily_reset_mode':'automatic','landing_page':'today'})
        self.assertEqual(result.status_code,302)
        self.assertTrue(self.client.get('/').location.endswith('/today'))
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
                self.assertEqual(db.execute('SELECT hemisphere,theme,timezone,daily_reset_mode,landing_page FROM users').fetchone(),('south','dark','America/Chicago','manual','overview'))
