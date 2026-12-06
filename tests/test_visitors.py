import json
import subprocess
import shutil
import unittest
from datetime import date
from pathlib import Path
from app.dashboard import event_windows
from app.visitors import visitor_calendar, visitor_rows

ROOT = Path(__file__).resolve().parents[1]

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
