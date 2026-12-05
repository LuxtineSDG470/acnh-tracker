import calendar
import json
import unittest
from datetime import date
from pathlib import Path

from app.events import INFO, LUNAR, calendar_events, occurrences, recipe_matches

ROOT = Path(__file__).resolve().parents[1]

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
