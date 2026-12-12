"""Full catalog persistence, recovery, append-only dictionaries and safe reads."""
from contextlib import closing
import json
import sqlite3
import unittest
from unittest.mock import patch

from app import encoded_catalog as store, typed_codec as codec
from app.catalog import collection_rows


class EncodedCatalogTests(unittest.TestCase):
    def fixture(self,db):
        db.row_factory=sqlite3.Row
        db.executescript("""CREATE TABLE catalog_items(category,name,position,price,metadata,PRIMARY KEY(category,name));
            CREATE TABLE catalog_images(category,name,path,PRIMARY KEY(category,name));
            CREATE TABLE owned_items(user_id,category,name,PRIMARY KEY(user_id,category,name));
            CREATE TABLE collection_history(user_id,category,name,changed_at,legacy,PRIMARY KEY(user_id,category,name));""")
        db.executemany('INSERT INTO catalog_items VALUES(?,?,?,?,?)',[
            ('cards','A',1,0,json.dumps({'description':'Repeated description','false':False,'unknown':None})),
            ('cards','B',2,None,json.dumps({'description':'Repeated description','zero':0})),
            ('custom','C',3,10,json.dumps({'extra':['value',0,False]}))])
        db.execute("INSERT INTO owned_items VALUES(1,'cards','A')")
        db.execute("INSERT INTO collection_history VALUES(1,'cards','A',42,0)")
        db.commit()

    def row(self,db,name='A'):
        return dict(collection_rows(db,1,'cards',name=name,full=True).fetchone())

    def test_persisted_read_and_safe_fallback(self):
        with closing(sqlite3.connect(':memory:')) as db:
            self.fixture(db)
            self.assertIsNone(store.load_dictionary(db))
            with db:
                report=store.refresh(db)
            self.assertEqual(report['rows'],3)
            self.assertEqual(report['updated'],3)
            dictionary=store.load_dictionary(db)
            row=self.row(db)
            self.assertEqual((row['owned'],row['changed_at']),(1,42))
            with patch('app.encoded_catalog.json.loads',side_effect=AssertionError('JSON fallback used')):
                self.assertIs(store.read_metadata(row,dictionary)['false'],False)
            with db:
                self.assertEqual(store.refresh(db)['updated'],0)
                db.execute("UPDATE catalog_items SET metadata=? WHERE name='A'",('{"false":0}',))
            self.assertIs(type(store.read_metadata(self.row(db),dictionary)['false']),int)
            with db:
                store.refresh(db)
                db.execute("UPDATE catalog_encoded_records SET payload=X'00' WHERE name='A'")
            self.assertEqual(store.read_metadata(self.row(db),store.load_dictionary(db)),{'false':0})
            with db:
                self.assertEqual(store.refresh(db)['updated'],1)
                db.execute("UPDATE catalog_encoded_dictionary SET checksum=X'00'")
            self.assertIsNone(store.load_dictionary(db))
            self.assertEqual(store.read_metadata(self.row(db),None),{'false':0})
            with db:
                store.refresh(db)
            self.assertIsNotNone(store.load_dictionary(db))
            self.assertEqual(db.execute('SELECT changed_at FROM collection_history').fetchone()[0],42)

    def test_dictionary_extension_retirement_and_transaction_rollback(self):
        with closing(sqlite3.connect(':memory:')) as db:
            self.fixture(db)
            with db:
                store.refresh(db)
            old=store.load_dictionary(db)
            row=self.row(db)
            with db:
                db.execute("UPDATE catalog_items SET metadata=? WHERE name='B'",('{"new field":"new"}',))
                store.refresh(db)
            current=store.load_dictionary(db)
            self.assertEqual(current.fields[:len(old.fields)],old.fields)
            self.assertEqual(current.strings[:len(old.strings)],old.strings)
            self.assertEqual(codec.decode(row['full_payload'],current)['name'],'A')
            with db:
                db.execute("DELETE FROM catalog_items WHERE name='C'")
                self.assertEqual(store.refresh(db)['removed'],1)
            saved=list(db.iterdump())
            with self.assertRaises(ValueError),db:
                db.execute("UPDATE catalog_items SET metadata='[]' WHERE name='B'")
                store.refresh(db)
            self.assertEqual(list(db.iterdump()),saved)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM owned_items').fetchone()[0],1)
