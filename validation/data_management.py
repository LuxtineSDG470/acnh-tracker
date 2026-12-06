"""Regression coverage: data management."""
from __future__ import annotations

import io
import json
import os
import re
import sqlite3
import tempfile
import unittest
import zipfile
from app.downloads import timestamped_filename
from app.restore import inspect_complete_backup, restore_complete_backup
from app.sqlite_backup import make_backup
from datetime import datetime, timezone
from jinja2 import Environment, FileSystemLoader, StrictUndefined
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo
from .support import ROOT, TEMPLATES, create_app


# Complete restore

SCHEMA = """
CREATE TABLE users(id INTEGER PRIMARY KEY, username TEXT, password_hash TEXT, display_name TEXT, is_admin INTEGER, hemisphere TEXT, theme TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE catalog_items(category TEXT, name TEXT, position INTEGER, price INTEGER, metadata TEXT, PRIMARY KEY(category,name));
CREATE TABLE catalog_images(category TEXT, name TEXT, path TEXT, PRIMARY KEY(category,name));
CREATE TABLE owned_items(user_id INTEGER REFERENCES users(id), category TEXT, name TEXT, PRIMARY KEY(user_id,category,name));
CREATE TABLE daily_tasks(user_id INTEGER REFERENCES users(id), day TEXT, task_key TEXT, PRIMARY KEY(user_id,day,task_key));
CREATE TABLE money_tree_journal(user_id INTEGER REFERENCES users(id), day TEXT, outcome TEXT, PRIMARY KEY(user_id,day));
"""


PNG = bytes.fromhex('89504e470d0a1a0a') + b'png-test-bytes'


def sample_db(path, user='Alice', item='Anchovy'):
    with sqlite3.connect(path) as con:
        con.executescript(SCHEMA)
        con.execute('INSERT INTO users(id,username,password_hash,display_name,is_admin,hemisphere,theme) VALUES(1,?,?,?,?,?,?)', (user, 'hash', user, 1, 'north','dark'))
        con.execute('INSERT INTO catalog_items VALUES(?,?,?,?,?)', ('fish',item,1,200,'{}'))
        con.execute('INSERT INTO catalog_images VALUES(?,?,?)', ('fish',item,'fish/Anchovy.png'))
        con.execute('INSERT INTO owned_items VALUES(?,?,?)', (1,'fish',item))
        con.execute('INSERT INTO daily_tasks VALUES(?,?,?)', (1,'2026-11-22','moneyRock'))
        con.execute('INSERT INTO money_tree_journal VALUES(?,?,?)', (1,'2026-11-22','fertile'))


def sample_archive(db_bytes, artwork=PNG, bad_name=None):
    output=io.BytesIO()
    with zipfile.ZipFile(output,'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('tracker.sqlite3',db_bytes)
        z.writestr(bad_name or 'artwork/fish/Anchovy.png',artwork)
        z.writestr('RESTORE.txt','Private backup')
    return output.getvalue()


class CompleteRestoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        old=self.root/'old.sqlite3'
        sample_db(old,'Restored','Anchovy')
        self.blob=sample_archive(old.read_bytes())

    def test_inspect_valid_backup_counts_without_mutation(self):
        result=inspect_complete_backup(self.blob)
        self.assertEqual(result['counts']['users'],1)
        self.assertEqual(result['counts']['owned_items'],1)
        self.assertEqual(result['counts']['money_tree_journal'],1)
        self.assertIn('fish/Anchovy.png',result['artwork'])

    def test_restore_all_tables_and_artwork_and_keep_previous_snapshot(self):
        data=self.root/'data';data.mkdir()
        current=data/'tracker.sqlite3';sample_db(current,'Current','Anchovy')
        with sqlite3.connect(current) as con:
            self.assertEqual(con.execute('PRAGMA journal_mode=WAL').fetchone()[0].lower(), 'wal')
        (data/'artwork'/'fish').mkdir(parents=True)
        (data/'artwork'/'fish'/'Anchovy.png').write_bytes(b'old image')
        safety=restore_complete_backup(inspect_complete_backup(self.blob),str(current),str(data))
        self.assertTrue(safety.is_file())
        artwork_safety=data/'backups'/'pre-restore-artwork.zip'
        self.assertTrue(artwork_safety.is_file())
        with zipfile.ZipFile(artwork_safety) as existing:
            self.assertEqual(existing.read('fish/Anchovy.png'),b'old image')
        self.assertEqual((data/'artwork'/'fish'/'Anchovy.png').read_bytes(),PNG)
        with sqlite3.connect(current) as con:
            self.assertEqual(con.execute('SELECT username FROM users').fetchone()[0],'Restored')
            self.assertEqual(con.execute('SELECT COUNT(*) FROM owned_items').fetchone()[0],1)
            self.assertEqual(con.execute('SELECT theme FROM users').fetchone()[0],'dark')
        with sqlite3.connect(safety) as con:
            self.assertEqual(con.execute('SELECT username FROM users').fetchone()[0],'Current')
        # A second restore remains idempotent for the user's data.
        restore_complete_backup(inspect_complete_backup(self.blob),str(current),str(data))
        with sqlite3.connect(current) as con:
            self.assertEqual(con.execute('SELECT username FROM users').fetchone()[0],'Restored')

    def test_malicious_paths_and_missing_image_rejected_before_restore(self):
        old=self.root/'old.sqlite3'
        for candidate in ['artwork/../outside.png','artwork/fish/nope.png']:
            with self.subTest(candidate=candidate):
                with self.assertRaises(ValueError):
                    inspect_complete_backup(sample_archive(old.read_bytes(),bad_name=candidate))

    def test_reject_bad_sqlite_without_touching_data(self):
        invalid=sample_archive(b'SQLite format 3\x00'+b'garbage')
        with self.assertRaises(ValueError): inspect_complete_backup(invalid)
        self.assertTrue((self.root/'old.sqlite3').exists())

    def test_reject_unknown_paths_and_duplicate_entries(self):
        output=io.BytesIO()
        with zipfile.ZipFile(output,'w') as z:
            z.writestr('tracker.sqlite3',(self.root/'old.sqlite3').read_bytes())
            z.writestr('artwork/fish/Anchovy.png',PNG)
            z.writestr('private.env','secret')
        with self.assertRaises(ValueError): inspect_complete_backup(output.getvalue())
        output=io.BytesIO()
        with zipfile.ZipFile(output,'w') as z:
            z.writestr('tracker.sqlite3',(self.root/'old.sqlite3').read_bytes())
            z.writestr('tracker.sqlite3',(self.root/'old.sqlite3').read_bytes())
        with self.assertRaises(ValueError): inspect_complete_backup(output.getvalue())


# Downloads

class FilenameAndTemplateTests(unittest.TestCase):
    def test_timestamp_filenames_are_sortable_safe_and_offset_disambiguated(self):
        chicago = ZoneInfo('America/Chicago')
        instant = datetime(2026, 11, 23, 2, 32, 15, tzinfo=timezone.utc)
        local = instant.astimezone(chicago)
        self.assertEqual(timestamped_filename('acnh-progress', 'json', local),
                         'acnh-progress-2026-11-22_20-32-15-0600.json')
        self.assertNotRegex(timestamped_filename('acnh-progress', 'json', local), r'[:/\\]')
        a = datetime(2026, 11, 1, 1, 30, tzinfo=chicago, fold=0)
        b = datetime(2026, 11, 1, 1, 30, tzinfo=chicago, fold=1)
        self.assertNotEqual(timestamped_filename('acnh-progress', 'json', a),
                            timestamped_filename('acnh-progress', 'json', b))

    def test_timestamp_requires_timezone(self):
        with self.assertRaises(ValueError):
            timestamped_filename('acnh-progress', 'json', datetime(2026, 11, 22, 20, 32))

    def test_retired_data_sections_are_gone_but_backup_and_import_remain(self):
        page = (ROOT / 'app/templates/data.html').read_text()
        template_dir = ROOT / 'app/templates'
        env = Environment(loader=FileSystemLoader(str(template_dir)))
        env.get_template('data.html')
        for gone in ('Finish missing images', 'Collection catalog', 'Migrate old SQLite collection progress',
                     'import_catalog', 'upload_manual_artwork', 'migrate_previous_database'):
            self.assertNotIn(gone, page)
        for current in ('Export your progress', 'Import collection progress',
                        'Restore full backup ZIP', 'Download full backup'):
            self.assertIn(current, page)


@unittest.skipIf(create_app is None, 'Flask/werkzeug unavailable locally; validated in GitHub Actions')
class DownloadsAndRoutesTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        with patch.dict(os.environ, {'DATA_DIR': temp.name, 'TZ': 'America/Chicago'}):
            self.app = create_app({'TESTING': True})
        db = self.app.config['DATABASE']
        with sqlite3.connect(db) as con:
            self.uid = con.execute("INSERT INTO users(username,password_hash,display_name,is_admin,timezone) VALUES ('tester','unused','Tester',1,'Asia/Tokyo')").lastrowid
        self.client = self.app.test_client()
        with self.client.session_transaction() as sess:
            sess['uid'] = self.uid
            sess['csrf'] = 'test-token'

    def test_personal_export_has_matching_timezone_timestamp_in_name_and_json(self):
        response = self.client.get('/data/export')
        self.assertEqual(response.status_code, 200)
        body = json.loads(response.data)
        generated = datetime.fromisoformat(body['exportDate'])
        expected = timestamped_filename('acnh-progress', 'json', generated)
        self.assertIn(expected, response.headers['Content-Disposition'])
        self.assertEqual(generated.utcoffset().total_seconds(), 9 * 3600)

    def test_backups_have_time_stamped_files_and_keep_valid_payloads(self):
        database = self.client.get('/data/database-backup')
        self.assertEqual(database.status_code, 200)
        self.assertRegex(database.headers['Content-Disposition'],
                         r'acnh-tracker-backup-\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}\+0900\.sqlite3')
        self.assertTrue(database.data.startswith(b'SQLite format 3'))
        archive = self.client.get('/data/complete-backup')
        self.assertEqual(archive.status_code, 200)
        self.assertRegex(archive.headers['Content-Disposition'],
                         r'acnh-tracker-complete-backup-\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}\+0900\.zip')
        import io, zipfile
        with zipfile.ZipFile(io.BytesIO(archive.data)) as z:
            self.assertIn('tracker.sqlite3', z.namelist())

    def test_removed_endpoints_are_not_available(self):
        page = self.client.get('/data')
        self.assertEqual(page.status_code, 200)
        for old in ('/data/import-catalog', '/data/artwork/upload', '/data/migrate-database'):
            response = self.client.post(old, data={'_csrf': 'test-token'})
            self.assertEqual(response.status_code, 404, old)
        self.assertIn(b'Import collection progress', page.data)


# Reliability

@unittest.skipIf(create_app is None, 'Flask runtime unavailable; runs in CI')
class ReliabilityTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        with patch.dict(os.environ, {'DATA_DIR': tmp.name, 'TZ': 'America/Chicago'}):
            self.app = create_app({'TESTING': True})
        self.db = self.app.config['DATABASE']
        with sqlite3.connect(self.db) as db:
            self.uid = db.execute("INSERT INTO users(username,password_hash,display_name,is_admin) VALUES ('testuser','unused','Test',1)").lastrowid
            self.name = db.execute("SELECT name FROM catalog_items WHERE category='fish' LIMIT 1").fetchone()[0]
            db.execute('INSERT INTO owned_items VALUES (?,?,?)', (self.uid, 'fish', self.name))
        self.client = self.app.test_client()
        with self.client.session_transaction() as sess:
            sess['uid'] = self.uid
            sess['csrf'] = 'test-token'

    def test_invalid_json_root_cannot_erase_progress(self):
        for body in (b'null', b'[]', b'123', b'"string"'):
            with self.subTest(body=body):
                result = self.client.post('/data/import-progress', data={
                    '_csrf': 'test-token', 'mode': 'replace',
                    'file': (io.BytesIO(body), 'progress.json')}, follow_redirects=True)
                self.assertEqual(result.status_code, 200)
                self.assertIn(b'Expected a JSON object', result.data)
                with sqlite3.connect(self.db) as db:
                    self.assertEqual(db.execute('SELECT count(*) FROM owned_items WHERE user_id=?', (self.uid,)).fetchone()[0], 1)

    def test_reserved_query_parameters_do_not_break_collection(self):
        for category in ('fish', 'diy'):
            response = self.client.get(f'/collections/{category}?category=bad&_external=1&endpoint=bad&month=all')
            self.assertEqual(response.status_code, 200)
            self.assertNotIn(b'category=bad', response.data)

    def test_backup_failure_does_not_break_health_or_collection(self):
        with patch('app.web.make_backup', side_effect=sqlite3.OperationalError('test backup failure')):
            self.assertEqual(self.client.get('/health').status_code, 200)
            self.assertEqual(self.client.get('/collections/fish').status_code, 200)

    def test_registration_disabled_after_first_account(self):
        self.app.config['ALLOW_REGISTRATION'] = False
        self.assertEqual(self.client.post('/register', data={'_csrf':'test-token', 'username':'other', 'password':'long-test-password'}).status_code, 403)


# Feature completion

class TemplateFeatureTests(unittest.TestCase):
    def test_diy_icons_are_category_specific(self):
        env = Environment(loader=FileSystemLoader(str(TEMPLATES)), undefined=StrictUndefined)
        env.globals['url_for'] = lambda endpoint, **kw: '/' + endpoint
        icons = {'Tool':'🧰','Houseware':'🏠','Miscellaneous':'📦',
                 'Wall-mounted':'🧱','Wallpaper / Flooring / Rug':'🧵',
                 'Equipment':'👕','Other':'🪵'}
        for kind, symbol in icons.items():
            item = {'name':kind,'position':1,'price':None,'image':False,'owned':False,
                    'meta':{'type':kind}}
            with self.subTest(kind=kind):
                html = str(env.get_template('_item_card.html').module.item_card(item,'diy','csrf','north'))
                self.assertIn(symbol,html)
                self.assertIn('recipe-type-icon',html)
                self.assertIn('data-item-category="diy"',html)
                self.assertIn('data-item-name=',html)

    def test_templates_parse_including_restore_and_mobile_menu(self):
        env = Environment(loader=FileSystemLoader(str(TEMPLATES)))
        for template in TEMPLATES.glob('*.html'):
            with self.subTest(template=template.name):
                env.parse(template.read_text())
        self.assertIn('mobile-menu-toggle', (TEMPLATES/'base.html').read_text())
        self.assertIn('restore_full_backup', (TEMPLATES/'data.html').read_text())
        self.assertIn('tree_extend', (TEMPLATES/'checklist.html').read_text())

    def test_offline_script_has_pending_and_server_acknowledgment(self):
        script = (TEMPLATES.parent/'static'/'app.js').read_text()
        self.assertIn('queueLocalChange',script)
        self.assertIn('syncOfflineQueue',script)
        self.assertIn('changeCard',script)
        self.assertIn('data-item-name', (TEMPLATES/'_item_card.html').read_text())
        self.assertIn('offlineInstall',script)


@unittest.skipIf(create_app is None, 'Flask runtime is not installed locally; this test runs in GitHub Actions')
class FlaskFeatureTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        with patch.dict(os.environ, {'DATA_DIR':temp.name, 'TZ':'America/Chicago'}):
            self.app = create_app({'TESTING':True})
        from werkzeug.security import generate_password_hash
        self.password = 'this-is-a-test-admin-password'
        with sqlite3.connect(self.app.config['DATABASE']) as db:
            self.uid = db.execute('''INSERT INTO users(username,password_hash,display_name,is_admin)
                            VALUES(?,?,?,1)''',('adminuser',generate_password_hash(self.password),'Admin')).lastrowid
        self.client = self.app.test_client()
        with self.client.session_transaction() as sess:
            sess['uid']=self.uid
            sess['csrf']='v14-csrf'

    def test_money_tree_extend_days_and_history(self):
        for action in ['add','add','remove']:
            result = self.client.post('/checklist/tree-extend', data={'_csrf':'v14-csrf', 'action':action})
            self.assertEqual(result.status_code,302)
        with sqlite3.connect(self.app.config['DATABASE']) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM money_tree_journal WHERE user_id=?',
                                        (self.uid,)).fetchone()[0],1)
        html = self.client.get('/checklist')
        self.assertEqual(html.status_code,200)
        self.assertIn(b'Add day',html.data)
        self.assertIn(b'Remove latest day',html.data)

    def test_complete_backup_preview_rejects_invalid_and_restores(self):
        with sqlite3.connect(self.app.config['DATABASE']) as db:
            db.execute('INSERT INTO owned_items VALUES(?,?,?)',(self.uid,'fish','Anchovy'))
        backup = self.client.get('/data/complete-backup')
        self.assertEqual(backup.status_code,200)
        payload = backup.data
        with sqlite3.connect(self.app.config['DATABASE']) as db:
            db.execute('DELETE FROM owned_items WHERE user_id=?',(self.uid,))
            self.assertEqual(db.execute('SELECT COUNT(*) FROM owned_items').fetchone()[0],0)
        wrong = self.client.post('/data/restore-complete-backup', data={
            '_csrf':'v14-csrf','password':'incorrect','mode':'restore','confirm':'RESTORE',
            'file':(io.BytesIO(payload),'backup.zip')}, content_type='multipart/form-data')
        self.assertEqual(wrong.status_code,302)
        preview = self.client.post('/data/restore-complete-backup', data={
            '_csrf':'v14-csrf','password':self.password,'mode':'preview',
            'file':(io.BytesIO(payload),'backup.zip')}, content_type='multipart/form-data')
        self.assertEqual(preview.status_code,302)
        with sqlite3.connect(self.app.config['DATABASE']) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM owned_items').fetchone()[0],0)
        applied = self.client.post('/data/restore-complete-backup', data={
            '_csrf':'v14-csrf','password':self.password,'mode':'restore','confirm':'RESTORE',
            'file':(io.BytesIO(payload),'backup.zip')}, content_type='multipart/form-data')
        self.assertEqual(applied.status_code,302)
        self.assertIn('/login', applied.headers['Location'])
        with sqlite3.connect(self.app.config['DATABASE']) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM owned_items').fetchone()[0],1)
        self.assertTrue((Path(self.app.config['DATA_DIR'])/'backups'/'pre-restore.sqlite3').exists())
        self.assertEqual(self.client.get('/collections/fish').status_code,302)


if __name__ == "__main__":
    unittest.main()
