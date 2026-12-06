"""The browser consumes authoritative server ranking metadata, with local time updates."""
import json
import shutil
import subprocess
import unittest
from datetime import date
from pathlib import Path

from app.dashboard import critter_entry, catch_recommendations, overview_totals

ROOT = Path(__file__).resolve().parents[1]


class DashboardParityTests(unittest.TestCase):
    def test_overview_totals_exclude_recipes_and_handle_empty_catalog(self):
        stats = {'fish': {'owned': 10, 'total': 80}, 'other': {'owned': 0, 'total': 236},
                 'diy': {'owned': 16, 'total': 924}}
        self.assertEqual(overview_totals(stats), {'owned': 10, 'total': 316, 'percent': 3})
        self.assertEqual(overview_totals({'diy': stats['diy']}), {'owned': 0, 'total': 0, 'percent': 0})
        # Avoid divergent Python/JavaScript rounding at exact half-percent boundaries.
        self.assertEqual(overview_totals({'fish': {'owned': 1, 'total': 40}})['percent'], 2)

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
