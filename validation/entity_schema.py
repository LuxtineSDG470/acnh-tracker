"""Hexadecimal classification foundation; no replacement of permanent IDs."""
import unittest
from app import entity_schema as s, entity_codec as c
from app.catalog import CATEGORIES
from app.identity import permanent_id
from app.events import INFO
from app import visitors, journal


class EntitySchemaTests(unittest.TestCase):
    def test_all_collection_and_reference_classes_have_unique_codes(self):
        self.assertEqual(set(s.CATEGORIES),set(CATEGORIES))
        self.assertEqual(len(s.CLASSIFICATIONS),len(s.BY_CODE))
        self.assertEqual(len(s.WORKBOOK_SHEETS),40)
        self.assertLessEqual(set(s.WORKBOOK_SHEETS.values()),set(s.CLASSIFICATIONS))
        for category,code in s.CLASSIFICATIONS.items():
            self.assertIn(code>>4,s.FAMILIES)
            self.assertLessEqual(len(s.SUBTYPES.get(category,('',()))[1]),15)
            self.assertLessEqual(len(s.V1_PROFILES[category]),8)
            self.assertLessEqual(len(s.PROFILES[category]),16)
            encoded=c.encode(category,{})
            self.assertTrue(encoded.startswith(f'{code:02X}0'))
            self.assertEqual(c.decode(encoded)['category'],category)

    def test_runtime_registry_preserves_historical_orders_and_capabilities(self):
        from app import catalog, spreadsheet, optional_collections, variation_identity
        from app.collection_view import KIND_GROUPS
        from app.dashboard import CRITTERS
        from scripts.import_spreadsheet import BASE, NEW
        original=('fish','bugs','deepsea','fossil','art','diy','garden','gyroid','music','miles')
        expanded=('reactions','photos','posters','wallpaper','flooring','rugs','fencing','cards','furniture','clothing','goods')
        optional=('villagers','construction','special_npcs','house_exteriors','materials','paradise','supplies')
        self.assertEqual(tuple(catalog.CATEGORIES),original+expanded+optional)
        self.assertEqual(tuple(BASE),original)
        self.assertEqual(tuple(NEW),expanded)
        self.assertEqual(tuple(optional_collections.PROVIDERS),optional)
        self.assertEqual(catalog.EXPANDED,frozenset(expanded+optional))
        self.assertEqual(CRITTERS,original[:3])
        self.assertEqual(variation_identity.CATEGORIES,
                         frozenset(('gyroid','photos','fencing','furniture','clothing','goods')))
        self.assertEqual(tuple(spreadsheet.STYLE_OPTIONS),
                         original[:3]+('music','clothing','garden','art')+optional+
                         ('fossil','diy','gyroid','reactions','photos','posters','wallpaper','flooring','rugs','fencing','cards','furniture','goods'))
        self.assertNotIn('miles',spreadsheet.STYLE_OPTIONS)
        self.assertNotIn('miles',spreadsheet.preferences('{"miles":"item"}'))
        self.assertEqual(set(catalog.ICONS),set(catalog.CATEGORIES))
        self.assertEqual(KIND_GROUPS['house_exteriors'],
                         (('Mailbox','Mailboxes'),('Roof','Roofs'),('Door','Doors'),('Siding','Siding')))
        for category,(module,_,icon) in optional_collections.PROVIDERS.items():
            self.assertEqual(module.STYLES,spreadsheet.STYLE_OPTIONS[category])
            self.assertEqual(icon,catalog.ICONS[category])
        self.assertEqual(NEW['furniture'],list(s.SUBTYPES['furniture'][1]))
        self.assertEqual(NEW['clothing'],list(s.SUBTYPES['clothing'][1]))
        self.assertEqual(len(s.WORKBOOK_SHEETS),40)

    def test_fish_flags_and_months_keep_unknown_distinct_from_zero(self):
        meta={'location':'Pier','months':{'north':'100000000001','south':'000000000000'},
              'workbook_fields':{'Surface':['Yes'],'DIY':['No'],'Outdoor':['Yes','No']}}
        code=c.encode('fish',meta)
        d=c.decode(code)
        self.assertEqual(code[:5],'21002')
        self.assertEqual(d['values']['habitat'],3)
        self.assertEqual(d['values']['north_months'],0x801)
        self.assertEqual(d['values']['south_months'],0)
        self.assertEqual(c.month_string(d['values']['north_months']),'100000000001')
        self.assertEqual(d['values']['source_known'],0x11)
        self.assertEqual(d['values']['source_flags'],0x10)
        absent=c.decode(c.encode('fish',{'location':'unrecognized'}))['values']
        self.assertIsNone(absent['habitat'])
        self.assertIsNone(absent['north_months'])
        self.assertEqual(absent['source_known'],0)
        for label,mask in s.HABITATS.items():
            self.assertEqual(c.decode(c.encode('fish',{'location':label}))['values']['habitat'],mask)

    def test_subtypes_and_species_are_not_permanent_ids(self):
        self.assertEqual(c.encode('furniture',{'kind':'Housewares'})[:3],'111')
        self.assertEqual(c.encode('furniture',{'kind':'Wall-mounted'})[:3],'113')
        self.assertEqual(c.encode('furniture',{'kind':'unknown'})[:3],'110')
        self.assertEqual(c.decode(c.encode('villagers',{'kind':'Wolf'}))['values']['species'],35)
        self.assertEqual(c.decode(c.encode('art',{'forgery':False}))['values']['forgery'],0)
        self.assertIsNone(c.decode(c.encode('art',{}))['values']['forgery'])
        self.assertNotEqual(permanent_id('fish','Anchovy'),permanent_id('fish','Sea bass'))
        self.assertEqual(c.encode('fish',{}),c.encode('fish',{'display_name':'Renamed'}))

    def test_reject_malformed_unknown_version_and_invalid_masks(self):
        code=c.encode('fish',{})
        for invalid in ('',code.lower()+'x','FF'+code[2:],code[:3]+'03'+code[5:],
                        code+'0',code[:-1],code[:5]+'FFFF'+code[9:],
                        code[:2]+'F'+code[3:]):
            with self.subTest(code=invalid),self.assertRaises(ValueError):
                c.decode(invalid)
        subtype,values=c.project('fish',{})
        for patch in ({'source_flags':1},{'north_months':4096},{'habitat':0},
                      {'source_known':None},{'north_months':True}):
            with self.subTest(patch=patch),self.assertRaises(ValueError):
                c.pack('fish',subtype,values|patch)
        # Unknown fields cannot contain nonzero payload.
        with self.assertRaises(ValueError):
            c.decode(code[:-1]+'1')

    def test_v1_wire_compatibility_and_extended_v2_properties(self):
        # Known literal from the published v1 format: subtype 0, v1,
        # five present fields, known source mask 0x11, values 0x10.
        meta={'location':'Pier','months':{'north':'100000000001','south':'000000000000'},
              'workbook_fields':{'Surface':['Yes'],'DIY':['No']},
              'size':'4 (Fin)','rarity':'Rare','catches':20}
        old='210011F111080100003'
        self.assertEqual(c.encode('fish',meta,version=1),old)
        decoded=c.decode(old)
        self.assertEqual(decoded['version'],1)
        self.assertEqual(c.pack('fish',decoded['subtype'],decoded['values'],1),old)
        new=c.decode(c.encode('fish',meta))
        self.assertEqual(new['version'],2)
        self.assertEqual({k:new['values'][k] for k in decoded['values']},decoded['values'])
        self.assertEqual(new['values']['shadow'],7)
        self.assertEqual(new['values']['rarity'],5)
        self.assertEqual(new['values']['catches'],20)
        for category in s.CLASSIFICATIONS:
            for version in (1,2):
                code=c.encode(category,{},version)
                d=c.decode(code)
                self.assertEqual(c.pack(category,d['subtype'],d['values'],version),code)

    def test_generic_numeric_projection_rejects_mixed_and_unknown_values(self):
        fields={'Stack Size':['10','10.0'],'Uses':['0'],'Food Power':['NA'],
                'HHA Base Points':['1','2'],'Kit Cost':['65536']}
        values=c.decode(c.encode('furniture',{'workbook_fields':fields}))['values']
        self.assertEqual(values['stack_size'],10)
        self.assertEqual(values['uses'],0)
        for key in ('food_power','hha_points','kit_cost'):
            self.assertIsNone(values[key])
        for raw in (True,-1,1.5,'1.5','NFS','',None):
            self.assertIsNone(c.decode(c.encode('fish',{'catches':raw}))['values']['catches'])
        values=c.decode(c.encode('supplies',{'material_stack':'1000','material_sell':'NA',
                                              'exchange_price':'2000'}))['values']
        self.assertEqual(values['material_stack'],1000)
        self.assertIsNone(values['material_sell'])
        self.assertEqual(values['exchange_price'],2000)
        values=c.decode(c.encode('visitor_activity',{'kind':'daily','start_minute':300,
                                                      'end_minute':1740}))['values']
        self.assertEqual((values['visitor_start'],values['visitor_end']),(300,1740))

    def test_existing_event_and_visitor_reference_profiles(self):
        rows=[('calendar_event',key,meta) for key,meta in INFO.items()]
        roster=[visitors.DAISY,visitors.KK,visitors.CELESTE,*visitors.WEEKDAY,*visitors.OTHER,*visitors.DAILY]
        rows.extend(('visitor_activity',r['key'],r) for r in roster)
        rows.extend(('golden_tool_goal',key,{}) for key in journal.GOLDEN)
        rows.extend(('reward_reference',name,{}) for name in journal.LEGACY_REWARD_NAMES)
        report=c.audit_rows(rows)
        self.assertEqual(report['rows'],len(rows))
        self.assertEqual(report['categories']['calendar_event'],len(INFO))
        self.assertEqual(report['categories']['visitor_activity'],len(roster))
        self.assertEqual(report['unclassified_subtypes'],{})
