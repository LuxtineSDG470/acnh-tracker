"""Regression checks for request failures and non-destructive invalid imports."""
import io
import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

try:
    from app.web import create_app
except ModuleNotFoundError as exc:
    if exc.name not in ('flask', 'werkzeug'):
        raise
    create_app = None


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
