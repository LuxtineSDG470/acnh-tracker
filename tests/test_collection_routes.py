"""Authenticated Flask page tests using the shipped catalog.

Runs under GitHub Actions (requirements.txt installed) and catches failures
that unauthenticated /login and /health smoke checks cannot detect.
"""
import os
import re
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_seed import DIY_COUNT, ITEM_COUNT

try:
    from app.web import create_app
except ModuleNotFoundError as exc:
    if exc.name in ('flask', 'werkzeug'):
        create_app = None
    else:
        raise


@unittest.skipIf(create_app is None, 'Flask is unavailable outside the CI/runtime environment')
class AuthenticatedPagesTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        with patch.dict(os.environ, {'DATA_DIR':self.temp.name, 'TZ':'America/Chicago'}):
            self.app = create_app({'TESTING': True})
        with sqlite3.connect(self.app.config['DATABASE']) as conn:
            cursor = conn.execute("INSERT INTO users(username,password_hash,display_name,is_admin,hemisphere) "
                                  "VALUES ('tester','unused','Tester',1,'north')")
            self.uid = cursor.lastrowid
            self.first_fish = conn.execute("SELECT name FROM catalog_items WHERE category='fish' LIMIT 1").fetchone()[0]
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM catalog_items').fetchone()[0], ITEM_COUNT)
        self.client = self.app.test_client()
        with self.client.session_transaction() as sess:
            sess['uid'] = self.uid
            sess['csrf'] = 'test-csrf-token'

    def test_overview_excludes_diy_but_shows_separate_recipe_progress(self):
        with sqlite3.connect(self.app.config['DATABASE']) as conn:
            for category, limit in (('fish', 10), ('diy', 16)):
                names = [row[0] for row in conn.execute(
                    'SELECT name FROM catalog_items WHERE category=? LIMIT ?', (category, limit))]
                conn.executemany(
                    'INSERT INTO owned_items(user_id,category,name) VALUES (?,?,?)',
                    ((self.uid, category, name) for name in names))
            main_count = conn.execute(
                "SELECT COUNT(*) FROM catalog_items WHERE category!='diy'").fetchone()[0]
            recipe_count = conn.execute(
                "SELECT COUNT(*) FROM catalog_items WHERE category='diy'").fetchone()[0]
        self.assertEqual(main_count, 316)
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
                    f'Main collection statistic {field} should exclude DIY')
        # Verify the recipe count specifically within the DIY progress card.
        diy_card = re.search(r'<article\b[^>]*\bdata-category="diy"[^>]*>(.*?)</article>',
                             html, re.DOTALL)
        self.assertIsNotNone(diy_card, 'DIY progress card missing from overview')
        self.assertRegex(diy_card.group(1),
            rf'<span\b[^>]*\bdata-progress-count\b[^>]*>\s*16\s*/\s*{recipe_count}\s+collected\s*</span>')
        self.assertIn('excluding DIY', html)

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
        with sqlite3.connect(self.app.config['DATABASE']) as conn:
            conn.execute("INSERT INTO owned_items(user_id,category,name) VALUES(?,?,?)", (self.uid,'fish',self.first_fish))
        for category in ('fish','bugs','deepsea','fossil','art','diy'):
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

    def test_all_six_collection_pages_render_with_populated_cards(self):
        for category in ('fish','bugs','deepsea','fossil','art','diy'):
            with self.subTest(category=category):
                response = self.client.get(f'/collections/{category}?month=all')
                self.assertEqual(response.status_code, 200, response.data[:500])
                self.assertIn(b'Mark collected', response.data)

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
        with sqlite3.connect(self.app.config['DATABASE']) as db:
            self.assertEqual(db.execute('SELECT hemisphere FROM users WHERE id=?',
                                        (self.uid,)).fetchone()[0], 'north')
        # /collections/<category> is still a GET route. The retired POST
        # endpoint therefore returns 405 (method not allowed), not 404.
        # A GET with the nonexistent category still correctly returns 404.
        retired = self.client.post('/collections/hemisphere',
            data={'_csrf':'test-csrf-token','hemisphere':'south','category':'fish'})
        self.assertEqual(retired.status_code, 405)
        self.assertEqual(self.client.get('/collections/hemisphere').status_code, 404)
        with sqlite3.connect(self.app.config['DATABASE']) as db:
            self.assertEqual(db.execute('SELECT hemisphere FROM users WHERE id=?',
                                        (self.uid,)).fetchone()[0], 'north')

    def test_southern_hemisphere_and_collecting_item(self):
        with sqlite3.connect(self.app.config['DATABASE']) as conn:
            conn.execute("UPDATE users SET hemisphere='south' WHERE id=?", (self.uid,))
        response = self.client.get('/collections/fish?month=all')
        self.assertEqual(response.status_code, 200)
        self.assertIn(b'Southern Hemisphere', response.data)
        result = self.client.post('/collection/set', data={
            '_csrf':'test-csrf-token', 'category':'fish',
            'name':self.first_fish, 'have':'1'}, follow_redirects=True)
        self.assertEqual(result.status_code, 200, result.data[:500])
        with sqlite3.connect(self.app.config['DATABASE']) as conn:
            count = conn.execute("SELECT COUNT(*) FROM owned_items WHERE user_id=? AND category='fish' AND name=?",
                                 (self.uid, self.first_fish)).fetchone()[0]
        self.assertEqual(count, 1)


if __name__ == '__main__':
    unittest.main()
