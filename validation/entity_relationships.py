"""Typed semantic links must preserve identity and unresolved evidence."""
import json
import sqlite3
import unittest
from contextlib import closing

from app import typed_codec as codec
from app import entity_relationships as r


class EntityRelationshipTests(unittest.TestCase):
    def test_typed_reference_namespaces_and_bad_wire(self):
        for namespace,key in ((1,'acnh-'+'a'*64),(2,'b'*64),(3,'source-id'),
                              (4,'bunny'),(5,'Reward'),(6,'HHA Set:Example')):
            ref=codec.EntityRef(namespace,key)
            self.assertEqual(codec.decode(codec.checked_payload(ref)),ref)
        for namespace,key in ((0,'bad'),(7,'bad'),(True,'bad'),(1,'bad'),(2,'bad'),(3,'')):
            with self.assertRaises(ValueError):
                codec.EntityRef(namespace,key)
        for wire in ('08','0800','080300','080301FF','080101'):
            with self.assertRaises(ValueError):
                codec.decode(codec.MAGIC+bytes.fromhex(wire))

    def test_exact_and_ambiguous_relationships_preserve_original_evidence(self):
        with closing(sqlite3.connect(':memory:')) as db:
            db.execute('CREATE TABLE catalog_items(category TEXT,name TEXT,metadata TEXT,PRIMARY KEY(category,name))')
            values=[
                ('diy','Rod',{'materials':[{'name':'Branch','quantity':5},{'name':'Missing','quantity':1},{'name':'Twin','quantity':2}]}),
                ('goods','Rod',{}),('materials','Branch',{'spreadsheet_id':'branch-id'}),
                ('goods','Twin',{}),('furniture','Twin',{}),
                ('furniture','Chair',{'workbook_fields':{'Unique Entry ID':['chair-id'],'HHA Set':['Example']}}),
                ('villagers','wolf1',{'display_name':'Wolf'}),
                ('paradise','wolf1',{'paradise_furniture':[{'name':'Chair'}]})]
            db.executemany('INSERT INTO catalog_items VALUES(?,?,?)',[(c,n,json.dumps(m)) for c,n,m in values])
            registry={'furniture':{'Chair':[[['chair-id'],'Old label','New label',['Alias']],
                                              [['retired-id'],'Retired',None,[]]]}}
            edges=list(r.graph(db,registry))
            ingredients=[e for e in edges if e['relation']==r.INGREDIENT]
            self.assertEqual(ingredients[0]['target'],r.collectible('materials','Branch'))
            self.assertEqual(ingredients[0]['evidence']['quantity'],5)
            self.assertIsNone(ingredients[1]['target'])
            self.assertIsNone(ingredients[2]['target'])
            self.assertEqual(len(ingredients[2]['candidates']),2)
            variants=[e for e in edges if e['relation']==r.VARIATION_OF]
            self.assertEqual(variants[0]['subject'],r.variation('furniture','Chair','Old label'))
            self.assertIsNone(variants[1]['evidence']['label'])
            self.assertIn('Alias',variants[0]['evidence']['aliases'])
            self.assertTrue(any(e['relation']==r.SOURCE_APPEARANCE and e['subject']==r.source('chair-id') for e in edges))
            self.assertTrue(any(e['relation']==r.REQUEST_FURNITURE and e['target']==r.collectible('furniture','Chair') for e in edges))
            self.assertTrue(any(e['relation']==r.PARADISE_CHARACTER and e['target']==r.collectible('villagers','wolf1') for e in edges))
            report=r.audit_graph(db,registry)
            self.assertEqual(report['edges'],len(edges))
            self.assertEqual(report['unresolved']['ingredient'],2)
            self.assertEqual(report['ambiguous']['ingredient'],1)
            self.assertEqual(report,r.audit_graph(db,registry))
            self.assertEqual(db.execute('SELECT COUNT(*) FROM catalog_items').fetchone()[0],len(values))

    def test_cross_identity_source_conflict_fails(self):
        with closing(sqlite3.connect(':memory:')) as db:
            db.execute('CREATE TABLE catalog_items(category TEXT,name TEXT,metadata TEXT)')
            db.execute('INSERT INTO catalog_items VALUES(?,?,?)',('furniture','A','{"workbook_fields":{"Unique Entry ID":["id"]}}'))
            with self.assertRaisesRegex(ValueError,'crosses collectible'):
                list(r.graph(db,{'furniture':{'B':[[['id'],'Blue','Blue',[]]]}}))


    def test_graph_is_identical_across_storage_modes(self):
        from app import encoded_catalog as store
        with closing(sqlite3.connect(':memory:')) as db:
            db.execute('CREATE TABLE catalog_items(category,name,position,price,metadata,PRIMARY KEY(category,name))')
            db.executemany('INSERT INTO catalog_items VALUES(?,?,?,?,?)',[
                ('diy','Rod',2,0,json.dumps({'materials':[{'name':'Branch','quantity':5}]})),
                ('materials','Branch',1,None,json.dumps({'spreadsheet_id':'branch-id'})),
                ('goods','Rod',1,10,'{}')])
            original=list(r.graph(db,{}))
            with db:
                store.refresh(db,encoded=True)
            self.assertEqual(list(r.graph(db,{})),original)
            with db:
                store.change_storage(db,encoded=False)
            self.assertEqual(list(r.graph(db,{})),original)
