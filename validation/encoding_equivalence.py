"""Regression coverage of the read-only encoded catalog migration gate."""
import json
import sqlite3
import unittest
from contextlib import closing

from app import typed_codec as codec
from app.encoding_equivalence import audit_equivalence, verified_record


class EncodingEquivalenceTests(unittest.TestCase):
    def test_read_only_gate_exercises_complete_rows_and_card_modes(self):
        with closing(sqlite3.connect(':memory:')) as db:
            db.executescript('CREATE TABLE catalog_items(category,name,position,price,metadata);'
                             'CREATE TABLE catalog_images(category,name,path);'
                             'CREATE TABLE owned_items(user_id,category,name);')
            values=[('cards','Card',1,0,{'description':'Hello <world>','sources':['Shop'],
                                        'unrecognized':{'zero':0,'false':False,'blank':'','null':None}}),
                    ('fish','Fish',1,100,{'location':'Sea','time':'All day','months':{'north':'111111111111','south':'000000000000'}}),
                    ('cards','Other',2,None,{'description':'Other','sources':['Event']})]
            db.executemany('INSERT INTO catalog_items VALUES(?,?,?,?,?)',
                           [(c,n,p,s,json.dumps(m)) for c,n,p,s,m in values])
            db.execute("INSERT INTO owned_items VALUES(1,'cards','Card')")
            before=list(db.iterdump())
            report=audit_equivalence(db,{'items':{}},{},{})
            self.assertEqual(report['rows'],3)
            self.assertEqual(report['categories'],2)
            self.assertEqual(report['card_comparisons'],6)
            self.assertEqual(report['search_projections'],3)
            self.assertEqual(report['facet_projections'],21)
            self.assertEqual(report['sort_comparisons'],14)
            self.assertGreaterEqual(report['filter_comparisons'],72)
            self.assertEqual(list(db.iterdump()),before)
            self.assertFalse(report['live_migration'])

    def test_valid_but_wrong_values_are_rejected(self):
        original=dict(category='cards',name='A',position=1,price=0,metadata={'hidden':False})
        wrong=dict(original,metadata={'hidden':0})
        dictionary=codec.build_dictionary([original,wrong])
        with self.assertRaisesRegex(ValueError,'record differs'):
            verified_record(original,codec.encode(wrong,dictionary),dictionary)
        payload=codec.encode(original,dictionary)
        self.assertEqual(verified_record(original,payload,dictionary),original)
        with self.assertRaises(ValueError):
            verified_record(original,payload[:-1],dictionary)
