"""Shared collection query returns coherent, account-specific presentation rows."""
import sqlite3
import unittest
from app.catalog import collection_rows


class CollectionQueryTests(unittest.TestCase):
    def test_catalog_checkmarks_and_artwork_are_one_query(self):
        with sqlite3.connect(':memory:') as db:
            db.row_factory = sqlite3.Row
            db.executescript('''
                CREATE TABLE catalog_items(category TEXT, name TEXT, position INT, price INT, metadata TEXT, PRIMARY KEY(category,name));
                CREATE TABLE owned_items(user_id INT, category TEXT, name TEXT, PRIMARY KEY(user_id,category,name));
                CREATE TABLE catalog_images(category TEXT, name TEXT, path TEXT, PRIMARY KEY(category,name));
                INSERT INTO catalog_items VALUES ('fish','B',2,100,'{}'),('fish','A',1,50,'{}'),('diy','A',1,10,'{}');
                INSERT INTO owned_items VALUES (1,'fish','B'),(2,'fish','A'),(1,'fish','orphan'),(1,'diy','A');
                INSERT INTO catalog_images VALUES ('fish','A','a.png'),('diy','B','b.png');
            ''')
            statements=[]
            db.set_trace_callback(statements.append)
            rows=list(collection_rows(db,1,'fish'))
            self.assertEqual(len(statements),1)
            self.assertEqual([(r['name'],r['owned'],r['image']) for r in rows],[('A',0,1),('B',1,0)])
            self.assertEqual([(r['name'],r['owned']) for r in collection_rows(db,2,'fish')],[('A',1),('B',0)])
            self.assertEqual(list(collection_rows(db,1,'art')),[])
            self.assertEqual([(r['name'],r['owned'],r['image']) for r in collection_rows(db,1,'diy')],[('A',1,0)])
