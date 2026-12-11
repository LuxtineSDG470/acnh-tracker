"""Regression coverage: clock and daily."""
from __future__ import annotations

import datetime as datetime_module
import json
import os
import sqlite3
import tempfile
import unittest
from app.display import catch_schedule, currently_catchable
from app.seed import BUNDLE_DIR, install_bundled_data
from app.timezone_utils import DEFAULT_TIMEZONE, local_date, timezone_name, valid_timezone
from datetime import datetime, date, timezone
from jinja2 import Environment, FileSystemLoader
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo
from .support import test_db, DIY_COUNT, ITEM_COUNT, create_app, fresh_database


# Timezone

class TimezoneTests(unittest.TestCase):
    def test_missing_and_blank_tz_default_to_chicago(self):
        for value in (None, '', ' ', '\t\n'):
            with self.subTest(tz=value):
                self.assertEqual(timezone_name(value), DEFAULT_TIMEZONE)
                self.assertIsInstance(local_date(value), datetime_module.date)

    def test_valid_timezones_are_preserved(self):
        for supplied, expected in (('UTC', 'UTC'), ('America/New_York', 'America/New_York'),
                                   (' America/Chicago ', DEFAULT_TIMEZONE)):
            with self.subTest(tz=supplied):
                self.assertEqual(timezone_name(supplied), expected)

    def test_invalid_zone_does_not_crash_login_page_context(self):
        for invalid in ('NotAPlace/Nowhere', '/etc/passwd', '../foo', ':', 'America/Chicago\\n'):
            with self.subTest(tz=invalid):
                self.assertEqual(timezone_name(invalid), DEFAULT_TIMEZONE)
                self.assertIsInstance(local_date(invalid), datetime_module.date)

    def test_missing_tz_database_falls_back_to_utc(self):
        from zoneinfo import ZoneInfoNotFoundError
        with patch('app.timezone_utils.ZoneInfo', side_effect=ZoneInfoNotFoundError):
            self.assertEqual(timezone_name('America/Chicago'), 'UTC')
            self.assertIsInstance(local_date(''), datetime_module.date)


# Catalog clock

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
            with test_db(db) as con:
                con.execute('INSERT INTO catalog_items VALUES(?,?,?,?,?)',('fish','Barreleye',1,777,json.dumps({'custom':'keep','catches':1})))
                con.execute('INSERT INTO owned_items VALUES(?,?,?)',(1,'fish','Barreleye'))
            install_bundled_data(str(db),temp)
            with test_db(db) as con:
                price,raw=con.execute("SELECT price,metadata FROM catalog_items WHERE name='Barreleye'").fetchone()
                self.assertEqual(price,777);metadata=json.loads(raw)
                self.assertEqual(metadata['custom'],'keep');self.assertEqual(metadata['catches'],100)
                self.assertEqual(metadata['rarity'],'Rare');self.assertIn('rarity_source',metadata)
                self.assertEqual(con.execute('SELECT COUNT(*) FROM owned_items').fetchone()[0],1)
                con.execute("UPDATE catalog_items SET metadata=? WHERE name='Barreleye'",(json.dumps({'catches':99}),))
            install_bundled_data(str(db),temp)
            with test_db(db) as con:
                self.assertEqual(json.loads(con.execute("SELECT metadata FROM catalog_items WHERE name='Barreleye'").fetchone()[0])['catches'],99)

    def test_no_empty_diy_material_lists(self):
        for (c,n),i in self.items.items():
            if c=='diy':
                self.assertTrue(i['metadata']['materials'],n)
                self.assertTrue(all(m['quantity']>0 for m in i['metadata']['materials']),n)


# Diy and daily timezone

class TimezoneAndTemplateUnitTests(unittest.TestCase):
    def test_iana_validation_and_dst_local_day(self):
        self.assertTrue(valid_timezone('America/New_York'))
        self.assertTrue(valid_timezone('Australia/Sydney'))
        self.assertTrue(valid_timezone('UTC'))
        for bad in ('', 'Not/A/Timezone', '/etc/passwd', '../Etc/UTC', 'America/Chicago\n'):
            self.assertFalse(valid_timezone(bad))
        instant = datetime(2026, 11, 23, 3, 30, tzinfo=timezone.utc)
        # At the same instant it is still Nov 22 in North America.
        from zoneinfo import ZoneInfo
        self.assertEqual(instant.astimezone(ZoneInfo('America/Chicago')).date(), date(2026,11,22))
        self.assertEqual(instant.astimezone(ZoneInfo('Asia/Tokyo')).date(), date(2026,11,23))

    def test_templates_and_browser_enhancements(self):
        templates = Path(__file__).resolve().parents[1] / 'app' / 'templates'
        env = Environment(loader=FileSystemLoader(str(templates)))
        for path in templates.glob('*.html'):
            env.parse(path.read_text())
        page = (templates / 'collection.html').read_text()
        self.assertIn('Show all {{ total_filtered }}', page)
        self.assertIn('diy_more_url', page)
        settings = (templates / 'settings.html').read_text()
        self.assertIn('detect-timezone', settings)
        self.assertIn('daily_reset_mode', settings)
        script = (templates.parent/'static'/'app.js').read_text()
        self.assertIn('data-reset-mode="automatic"', script)


@unittest.skipIf(create_app is None, 'Flask/werkzeug unavailable locally; tests run in GitHub Actions')
class ApplicationBehaviorTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.database = Path(temp.name)/'tracker.sqlite3'
        with patch.dict(os.environ, {'DATA_DIR':temp.name,'TZ':'America/Chicago'}):
            self.app = create_app({'TESTING':True})
        with test_db(self.database) as con:
            self.uid = con.execute("INSERT INTO users(username,password_hash,display_name,is_admin) VALUES ('alice','unused','Alice',1)").lastrowid
        self.client = self.app.test_client()
        with self.client.session_transaction() as sess:
            sess['uid'] = self.uid
            sess['csrf'] = 'test-token'

    def post(self, url, **fields):
        return self.client.post(url, data={'_csrf':'test-token', **fields})

    def test_rendered_filter_schema_and_script_timing(self):
        from html.parser import HTMLParser
        from app.entity_schema import FILTER_SCHEMA
        class Scripts(HTMLParser):
            def __init__(self):
                super().__init__()
                self.filters=[]
            def handle_starttag(self,tag,attrs):
                attrs=dict(attrs)
                if tag=='script' and attrs.get('src','').endswith('/collection-preferences.js'):
                    self.filters.append(attrs)
        for path,category in (('/settings',None),('/collections/fish','fish')):
            with self.subTest(path=path):
                response=self.client.get(path)
                self.assertEqual(response.status_code,200)
                parser=Scripts()
                parser.feed(response.get_data(as_text=True))
                self.assertEqual(len(parser.filters),1)
                script=parser.filters[0]
                self.assertEqual(json.loads(script['data-filter-schema']),
                                 json.loads(json.dumps(FILTER_SCHEMA)))
                self.assertEqual(script.get('data-filter-category'),category)
                self.assertEqual('defer' in script,category is None)
                self.assertEqual(script['data-filter-user'],str(self.uid))

    def test_diy_progressive_browsing_and_all_match_filters(self):
        initial = self.client.get('/collections/diy?sort=name')
        self.assertEqual(initial.status_code, 200, initial.data[:300])
        self.assertEqual(initial.data.count(b'data-item-category="diy"'), 60)
        self.assertIn(b'Show 60 more recipes', initial.data)
        self.assertIn(f'Show all {DIY_COUNT}'.encode(), initial.data)
        next_batch = self.client.get('/collections/diy?limit=120&sort=name')
        self.assertEqual(next_batch.data.count(b'data-item-category="diy"'), 120)
        all_recipes = self.client.get('/collections/diy?view=all')
        self.assertEqual(all_recipes.status_code, 200)
        self.assertEqual(all_recipes.data.count(b'data-item-category="diy"'), DIY_COUNT)
        self.assertNotIn(b'Show 60 more recipes', all_recipes.data)
        filtered = self.client.get('/collections/diy?q=scorpio&view=all')
        self.assertEqual(filtered.status_code, 200)
        self.assertIn(b'Scorpio', filtered.data)
        self.assertNotIn(f'Show all {DIY_COUNT}'.encode(), filtered.data)

    def test_account_timezone_preferences_validate_and_persist(self):
        invalid = self.post('/settings', hemisphere='north', theme='light', timezone='Nowhere/Unknown',daily_reset_mode='manual')
        self.assertEqual(invalid.status_code, 302)
        with test_db(self.database) as con:
            self.assertIsNone(con.execute('SELECT timezone FROM users WHERE id=?',(self.uid,)).fetchone()[0])
        ok = self.post('/settings', hemisphere='south',theme='dark',timezone='Asia/Tokyo',daily_reset_mode='manual')
        self.assertEqual(ok.status_code, 302)
        with test_db(self.database) as con:
            tz,mode = con.execute('SELECT timezone,daily_reset_mode FROM users WHERE id=?',(self.uid,)).fetchone()
        self.assertEqual((tz,mode),('Asia/Tokyo','manual'))
        page = self.client.get('/settings')
        self.assertIn(b'Asia/Tokyo',page.data)
        checklist = self.client.get('/checklist')
        self.assertIn(b'Keeps checked tasks until you reset them',checklist.data)

    def test_manual_checkmarks_persist_and_mode_switch_keeps_them(self):
        with patch('app.web.local_date', return_value=date(2026,11,22)):
            self.post('/checklist/task', task='moneyRock', done='1')
            self.post('/settings', hemisphere='north',theme='light',timezone='UTC',daily_reset_mode='manual')
        with test_db(self.database) as con:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM daily_tasks WHERE user_id=? AND day='manual' AND task_key='moneyRock'",(self.uid,)).fetchone()[0],1)
        with patch('app.web.local_date', return_value=date(2026,11,23)):
            self.assertIn(b'class="task-form done"', self.client.get('/checklist').data)
            self.post('/settings', hemisphere='north',theme='light',timezone='UTC',daily_reset_mode='automatic')
        with test_db(self.database) as con:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM daily_tasks WHERE user_id=? AND day='2026-11-23' AND task_key='moneyRock'",(self.uid,)).fetchone()[0],1)
            self.assertEqual(con.execute("SELECT COUNT(*) FROM daily_tasks WHERE user_id=? AND day='2026-11-22' AND task_key='moneyRock'",(self.uid,)).fetchone()[0],1)

    def test_two_users_in_different_timezones_have_independent_local_days(self):
        with test_db(self.database) as con:
            bob = con.execute("INSERT INTO users(username,password_hash,display_name,is_admin,timezone) VALUES ('bob','unused','Bob',0,'Asia/Tokyo')").lastrowid
            con.execute('UPDATE users SET timezone=? WHERE id=?',('America/Chicago',self.uid))
        def mocked_day(zone):
            return date(2026,11,23) if zone == 'Asia/Tokyo' else date(2026,11,22)
        with patch('app.web.local_date', side_effect=mocked_day):
            self.post('/checklist/task', task='moneyTree',done='1')
            with self.client.session_transaction() as sess:
                sess['uid']=bob
                sess['csrf']='test-token'
            self.post('/checklist/task', task='moneyTree',done='1')
        with test_db(self.database) as con:
            rows=con.execute("SELECT user_id,day FROM daily_tasks WHERE task_key='moneyTree' ORDER BY user_id").fetchall()
        self.assertEqual(rows,[(self.uid,'2026-11-22'),(bob,'2026-11-23')])


class DatabaseSchemaUpgradeTests(unittest.TestCase):
    @unittest.skipIf(create_app is None, 'Flask unavailable locally; upgrade verified in GitHub Actions')
    def test_upgrade_from_v14_keeps_existing_data(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'tracker.sqlite3'
            with test_db(path) as con:
                con.executescript('''CREATE TABLE users (id INTEGER PRIMARY KEY,username TEXT,password_hash TEXT,display_name TEXT,is_admin INTEGER,hemisphere TEXT,theme TEXT,created_at TEXT);
                    CREATE TABLE daily_tasks (user_id INTEGER,day TEXT,task_key TEXT,PRIMARY KEY(user_id,day,task_key));''')
                con.execute("INSERT INTO users VALUES (1,'alice','hash','Alice',1,'north','light','2026-11-01')")
                con.execute("INSERT INTO daily_tasks VALUES (1,'2026-11-22','moneyRock')")
            with patch.dict(os.environ, {'DATA_DIR':directory, 'TZ':'America/Chicago'}):
                create_app({'TESTING':True})
            with test_db(path) as con:
                row=con.execute('SELECT username,timezone,daily_reset_mode FROM users').fetchone()
                self.assertEqual(row, ('alice',None,'automatic'))
                self.assertEqual(con.execute('SELECT COUNT(*) FROM daily_tasks').fetchone()[0],1)


if __name__ == "__main__":
    unittest.main()
