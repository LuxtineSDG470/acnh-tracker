"""The browser consumes authoritative server ranking metadata, with local time updates."""
import json
import shutil
import sqlite3
import subprocess
import unittest
from datetime import date
from pathlib import Path

from app.dashboard import critter_entry, catch_recommendations, overview_totals, collection_progress, SECTIONS

ROOT = Path(__file__).resolve().parents[1]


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
