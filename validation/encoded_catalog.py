"""Full catalog persistence, recovery, append-only dictionaries and safe reads."""
from contextlib import closing
import json
import sqlite3
import unittest
from unittest.mock import patch

from app import encoded_catalog as store, typed_codec as codec
from app.catalog import account_rows, collection_rows, search_catalog
from app.identity import alias_index, resolve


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


    def test_global_search_and_alias_use_encoded_metadata_and_recover(self):
        with closing(sqlite3.connect(':memory:')) as db:
            self.fixture(db)
            db.execute("UPDATE catalog_items SET metadata=? WHERE name='A'",
                       (json.dumps({'display_name':'Renamed Card','full_name':'Full card'}),))
            expected=list(search_catalog(db,1,'renamed card'))
            aliases=alias_index(db,'cards')
            self.assertEqual(len(expected),1)
            self.assertEqual(expected[0]['owned'],1)
            with db:
                store.refresh(db)
            with patch('app.encoded_catalog.json.loads',side_effect=AssertionError('JSON fallback used')):
                self.assertEqual(list(search_catalog(db,1,'renamed card')),expected)
                self.assertEqual(alias_index(db,'cards'),aliases)
                self.assertEqual(resolve(db,'cards','Renamed Card'),'A')
            db.execute("UPDATE catalog_items SET metadata=? WHERE name='A'",('{"display_name":"Latest Card"}',))
            self.assertEqual(resolve(db,'cards','Latest Card'),'A')
            self.assertEqual(len(list(search_catalog(db,1,'latest card'))),1)
            self.assertEqual(list(search_catalog(db,1,'renamed card')),[])
            db.execute("DROP TABLE catalog_encoded_records")
            self.assertEqual(resolve(db,'cards','Latest Card'),'A')
            self.assertEqual(len(list(search_catalog(db,1,'latest card'))),1)

    def test_reader_supports_plain_sqlite_rows_and_legacy_schema(self):
        with closing(sqlite3.connect(':memory:')) as db:
            db.execute('CREATE TABLE catalog_items(category,name,metadata)')
            db.execute('INSERT INTO catalog_items VALUES(?,?,?)',('cards','A','{}'))
            reader=store.CatalogReader(db)
            self.assertEqual(reader.fields,'')
            row=next(reader.rows(db.execute('SELECT c.* FROM catalog_items c')))
            self.assertEqual(reader.metadata(row),{})


    def test_shared_account_scan_without_projection_and_with_corruption(self):
        with closing(sqlite3.connect(':memory:')) as db:
            self.fixture(db)
            db.execute("INSERT INTO catalog_images VALUES('cards','A','a.png')")
            for stage in ('legacy','indexed','corrupt'):
                if stage=='indexed':
                    store.refresh(db)
                elif stage=='corrupt':
                    db.execute("UPDATE catalog_encoded_dictionary SET checksum=X'00'")
                reader=store.CatalogReader(db)
                rows=list(account_rows(db,1,"c.category=?",('cards',),encoded=True,
                                       history=True,reader=reader,order='c.name'))
                self.assertEqual([(r['name'],r['owned'],r['changed_at'],r['image']) for r in rows],
                                 [('A',1,42,1),('B',0,None,0)])
                self.assertEqual(reader.metadata(rows[0])['false'],False)
                other=collection_rows(db,2,'cards',name='A',encoded=True,full=True,reader=reader).fetchone()
                self.assertEqual((other['owned'],other['changed_at'],other['legacy']),(0,None,0))
                if stage!='indexed':
                    self.assertIsNone(rows[0]['entity_payload'])
            store.refresh(db,encoded=True)
            db.execute("DROP TABLE catalog_encoded_records")
            reader=store.CatalogReader(db)
            with self.assertRaisesRegex(ValueError,'Authoritative catalog record'):
                reader.metadata(collection_rows(db,1,'cards',name='A',full=True,reader=reader).fetchone())


    def test_account_scan_minimal_journal_columns(self):
        with closing(sqlite3.connect(':memory:')) as db:
            db.row_factory=sqlite3.Row
            db.executescript("""CREATE TABLE catalog_items(category,name,metadata);
                CREATE TABLE catalog_images(category,name);
                CREATE TABLE owned_items(user_id,category,name);
                CREATE TABLE collection_history(user_id,category,name,changed_at,legacy);
                INSERT INTO catalog_items VALUES('diy','B','{}'),('diy','A','{}');
                INSERT INTO catalog_images VALUES('diy','A');
                INSERT INTO owned_items VALUES(1,'diy','A'),(2,'diy','B');
                INSERT INTO collection_history VALUES(1,'diy','A',42,0),(2,'diy','B',99,1);""")
            for uid,expected in ((1,[1,0]),(2,[0,1])):
                for history in (False,True):
                    for encoded in (False,True):
                        for full in (False,True):
                            rows=list(account_rows(db,uid,'c.category=?',('diy',),history=history,
                                                   encoded=encoded,full=full,image_path=False,order='c.name'))
                            self.assertEqual([r['name'] for r in rows],['A','B'])
                            self.assertEqual([r['owned'] for r in rows],expected)
                            self.assertEqual([r['image'] for r in rows],[1,0])
                            self.assertNotIn('image_path',rows[0].keys())
                            if history:
                                self.assertEqual([r['changed_at'] for r in rows],[42,None] if uid==1 else [None,99])
                            if encoded:
                                self.assertIsNone(rows[0]['entity_payload'])
                missing=list(account_rows(db,uid,"c.category='diy' AND o.name IS NULL",
                                          image_path=False,order='c.name'))
                self.assertEqual([r['name'] for r in missing],['B'] if uid==1 else ['A'])


    def test_classification_only_scan_preserves_single_query(self):
        with closing(sqlite3.connect(':memory:')) as db:
            self.fixture(db)
            db.execute("INSERT INTO catalog_images VALUES('cards','A','a.png')")
            with db:
                store.refresh(db)
                db.execute("DELETE FROM catalog_encoded_records WHERE name='B'")
            statements=[]
            db.set_trace_callback(statements.append)
            for uid,owned in ((1,[1,0]),(2,[0,0])):
                for name in (None,'A'):
                    statements.clear()
                    rows=list(collection_rows(db,uid,'cards',name=name,encoded=True))
                    self.assertEqual(len(statements),1)
                    self.assertEqual([r['owned'] for r in rows],owned if name is None else owned[:1])
                    self.assertTrue(store.source_matches(rows[0]['metadata'],rows[0]['entity_payload'],rows[0]['entity_stamp']))
                    self.assertEqual(rows[0]['image_path'],'a.png')
                    if name is None:
                        self.assertIsNone(rows[1]['entity_payload'])
            db.set_trace_callback(None)
            db.execute("DROP TABLE catalog_encoded_records")
            for old_schema in (False,True):
                if old_schema:
                    db.execute("CREATE TABLE catalog_encoded_records(category,name,payload,source_stamp)")
                rows=list(collection_rows(db,1,'cards',encoded=True))
                self.assertEqual([r['owned'] for r in rows],[1,0])
                self.assertEqual([r['entity_payload'] for r in rows],[None,None])
                self.assertEqual(rows[0]['changed_at'],42)
                self.assertEqual(rows[0]['image_path'],'a.png')
            with self.assertRaisesRegex(sqlite3.OperationalError,'no such column: c.missing'):
                account_rows(db,1,'c.missing=1',encoded=True,full=False)


    def test_existing_full_catalog_and_legacy_index_migrate_atomically(self):
        with closing(sqlite3.connect(':memory:')) as db:
            self.fixture(db)
            # Phase 30D2 schema: both the full catalog and separate compact index.
            db.execute(store.DICTIONARY_SCHEMA)
            db.execute("""CREATE TABLE catalog_encoded_records(category TEXT,name TEXT,
                payload BLOB,source_stamp BLOB,PRIMARY KEY(category,name)) WITHOUT ROWID""")
            db.execute("CREATE TABLE catalog_entity_index(category,name,payload,source_stamp)")
            db.execute("INSERT INTO catalog_entity_index VALUES('cards','A',X'00',X'00')")
            db.commit()
            before=list(db.iterdump())
            with self.assertRaises(ValueError),db:
                db.execute("UPDATE catalog_items SET metadata='[]' WHERE name='B'")
                store.refresh(db)
            self.assertEqual(list(db.iterdump()),before)
            with db:
                store.refresh(db)
            self.assertIsNone(db.execute("SELECT 1 FROM sqlite_master WHERE name='catalog_entity_index'").fetchone())
            self.assertEqual(store.verify_index(db)['rows'],2)
            row=dict(collection_rows(db,1,'cards',name='A',encoded=True,full=True).fetchone())
            self.assertTrue(store.source_matches(row['metadata'],row['entity_payload'],row['entity_stamp']))
            self.assertEqual(row['owned'],1)
            self.assertEqual(row['changed_at'],42)
            self.assertEqual(store.read_metadata(row,store.load_dictionary(db))['false'],False)


    def test_authoritative_storage_cutover_reversal_and_failure(self):
        with closing(sqlite3.connect(':memory:')) as db:
            self.fixture(db)
            with db:
                store.refresh(db)
            original=list(store.catalog_values(db))
            aliases=alias_index(db,'cards')
            search=list(search_catalog(db,1,'a'))
            with db:
                self.assertEqual(store.change_storage(db,encoded=True),3)
                self.assertEqual(store.change_storage(db,encoded=True),0)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM catalog_items WHERE typeof(metadata)='blob'").fetchone()[0],3)
            self.assertEqual(db.execute('SELECT SUM(length(payload)) FROM catalog_encoded_records').fetchone()[0],0)
            self.assertEqual(list(store.catalog_values(db)),original)
            self.assertEqual(alias_index(db,'cards'),aliases)
            self.assertEqual(list(search_catalog(db,1,'a')),search)
            self.assertEqual(store.verify_index(db)['rows'],2)
            self.assertEqual(self.row(db)['changed_at'],42)
            with self.assertRaises(ValueError),db:
                db.execute("UPDATE catalog_encoded_records SET source_stamp=X'00' WHERE name='B'")
                store.change_storage(db,encoded=False)
            self.assertEqual(list(store.catalog_values(db)),original)
            with db:
                self.assertEqual(store.change_storage(db,encoded=False),3)
                self.assertEqual(store.change_storage(db,encoded=False),0)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM catalog_items WHERE typeof(metadata)='text'").fetchone()[0],3)
            self.assertEqual(list(store.catalog_values(db)),original)
            self.assertEqual(store.refresh(db)['updated'],0)

    def test_encoded_portable_backup_rehydrates_without_changing_source(self):
        from pathlib import Path
        import tempfile
        from app.sqlite_backup import make_backup, DERIVED_TABLES
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp)/'source.sqlite3'
            dest=Path(tmp)/'portable.sqlite3'
            with closing(sqlite3.connect(source)) as db:
                self.fixture(db)
                with db:
                    store.refresh(db)
                    original=list(store.catalog_values(db))
                    store.change_storage(db,encoded=True)
                before=list(db.iterdump())
                with patch.object(store,'write_projection',side_effect=AssertionError('portable export rebuilt discarded projections')):
                    make_backup(str(source),str(dest),portable=True)
                self.assertEqual(list(db.iterdump()),before)
            with closing(sqlite3.connect(dest)) as db:
                self.assertEqual(list(store.catalog_values(db)),original)
                self.assertEqual(db.execute('SELECT COUNT(*) FROM owned_items').fetchone()[0],1)
                self.assertEqual(db.execute('SELECT changed_at FROM collection_history').fetchone()[0],42)
                names={row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                self.assertTrue(set(DERIVED_TABLES).isdisjoint(names))


    def test_direct_encoded_refresh_matches_reversible_cutover(self):
        with closing(sqlite3.connect(':memory:')) as db:
            self.fixture(db)
            original=list(store.catalog_values(db))
            with db:
                store.refresh(db)
                store.change_storage(db,encoded=True)
            expected=list(store.stored_rows(db))
            with db:
                store.change_storage(db,encoded=False)
                store.refresh(db,encoded=True)
            self.assertEqual(list(store.stored_rows(db)),expected)
            self.assertEqual(list(store.catalog_values(db)),original)
            self.assertEqual(store.verify_index(db)['rows'],2)
            self.assertEqual(db.execute('SELECT SUM(length(payload)) FROM catalog_encoded_records').fetchone()[0],0)
            before=list(db.iterdump())
            with self.assertRaises(ValueError),db:
                db.execute("UPDATE catalog_items SET metadata='[]' WHERE name='B'")
                store.refresh(db,encoded=True)
            self.assertEqual(list(db.iterdump()),before)
            self.assertEqual(self.row(db)['changed_at'],42)


    def test_mixed_source_refresh_never_hydrates_authoritative_rows(self):
        with closing(sqlite3.connect(':memory:')) as db:
            self.fixture(db)
            with db:
                store.refresh(db,encoded=True)
            reader=store.CatalogReader(db)
            with db:
                row=next(reader.select(db,"WHERE c.name='A'"))
                meta=reader.metadata(row)
                meta['new source field']=['new',False,0,None]
                reader.replace(db,row,meta,75)
                db.execute("INSERT INTO catalog_items VALUES('cards','D',4,0,'{}')")
            original=list(store.catalog_values(db))
            self.assertEqual(db.execute("SELECT typeof(metadata),price FROM catalog_items WHERE name='A'").fetchone()[:],('blob',75))
            with patch.object(store,'change_storage',side_effect=AssertionError('unexpected JSON hydration')),db:
                store.refresh(db,encoded=True)
            self.assertEqual(list(store.catalog_values(db)),original)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM catalog_items WHERE typeof(metadata)!='blob'").fetchone()[0],0)
            self.assertEqual(store.verify_index(db)['rows'],3)
            self.assertEqual(self.row(db)['changed_at'],42)
            before=list(db.iterdump())
            with self.assertRaises(ValueError),db:
                db.execute("UPDATE catalog_encoded_records SET source_stamp=X'00' WHERE name='A'")
                store.refresh(db,encoded=True)
            self.assertEqual(list(db.iterdump()),before)


    def test_direct_binary_insertion_bootstrap_duplicates_and_rollback(self):
        with closing(sqlite3.connect(':memory:')) as db:
            self.fixture(db)
            db.execute('DELETE FROM catalog_items')
            db.commit()
            records=[('cards','A',1,0,{'false':False,'unknown':None}),
                     ('cards','B',2,None,{'zero':0,'new field':['a','b']})]
            with db:
                db.execute('BEGIN IMMEDIATE')
                self.assertEqual(store.insert_rows(db,records,encoded=True),2)
                self.assertEqual(store.insert_rows(db,records),0)
                self.assertEqual(store.insert_rows(db,[('cards','A',99,99,{'changed':True})]),0)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM catalog_items WHERE typeof(metadata)!='blob'").fetchone()[0],0)
            self.assertEqual(store.verify_index(db)['rows'],2)
            values=list(store.catalog_values(db))
            self.assertEqual(values[0]['price'],0)
            self.assertIs(values[0]['metadata']['false'],False)
            self.assertIsNone(values[0]['metadata']['unknown'])
            self.assertEqual(self.row(db)['changed_at'],42)
            saved=list(db.iterdump())
            with self.assertRaises(ValueError),db:
                store.insert_rows(db,[('cards','C',3,0,{}),('cards','D',4,0,[])])
            self.assertEqual(list(db.iterdump()),saved)
            with db:
                store.refresh(db,encoded=True)
            self.assertEqual(list(store.catalog_values(db)),values)
            with db:
                db.execute("UPDATE catalog_encoded_dictionary SET checksum=X'00'")
            with self.assertRaisesRegex(ValueError,'dictionary'):
                store.insert_rows(db,[('cards','C',3,0,{})])


    def test_portable_hydration_validates_before_discarding_projections(self):
        with closing(sqlite3.connect(':memory:')) as db:
            self.fixture(db)
            with db:
                store.refresh(db,encoded=True)
            original=list(store.catalog_values(db))
            before=list(db.iterdump())
            with self.assertRaises(ValueError),db:
                db.execute("UPDATE catalog_encoded_records SET source_stamp=X'00' WHERE name='B'")
                store.change_storage(db,encoded=False,keep_projection=False)
            self.assertEqual(list(db.iterdump()),before)
            with self.assertRaises(ValueError):
                store.change_storage(db,encoded=True,keep_projection=False)
            with db:
                with patch.object(store,'classification',side_effect=AssertionError('portable export reclassified metadata')):
                    self.assertEqual(store.change_storage(db,encoded=False,keep_projection=False),3)
                db.execute('DROP TABLE catalog_encoded_records')
                db.execute('DROP TABLE catalog_encoded_dictionary')
            self.assertEqual(list(store.catalog_values(db)),original)
            self.assertEqual(db.execute('SELECT changed_at FROM collection_history').fetchone()[0],42)

    def test_shared_source_scan_ignores_valid_but_different_text_projection(self):
        with closing(sqlite3.connect(':memory:')) as db:
            self.fixture(db)
            with db:
                store.refresh(db)
                value=store.catalog_record('cards','A',1,0,'{"false":0}')
                payload=codec.encode(value,store.load_dictionary(db))
                raw=db.execute("SELECT metadata FROM catalog_items WHERE name='A'").fetchone()[0]
                db.execute("UPDATE catalog_encoded_records SET payload=?,source_stamp=? WHERE name='A'",
                           (payload,store.source_stamp(raw,payload)))
            row,meta=next(store.metadata_rows(db))
            self.assertEqual(row['name'],'A')
            self.assertIs(meta['false'],False)


    def test_fresh_publication_matches_independent_verification(self):
        value=store.catalog_record('cards','A',1,0,
                                   '{"false":false,"zero":0,"unknown":null,"nested":{"b":2,"a":1}}')
        dictionary=codec.build_dictionary([value])
        expected=codec.encode(value,dictionary)
        for text in (None,json.dumps(value['metadata'])):
            raw,projection=store.encoded_row(value,dictionary,text=text)
            payload=raw if text is None else projection[0]
            self.assertEqual(payload,expected)
            self.assertEqual(codec.encode(store.verified_record(value,payload,dictionary)),codec.encode(value))
            self.assertTrue(store.source_matches(raw,projection[0],projection[1]))
        # Equality alone treats false and zero as equal. Fresh publication
        # must still reject a decoder that changes their wire representation.
        real_decode=codec.decode
        def wrong_type(*args,**kwargs):
            restored=real_decode(*args,**kwargs)
            restored['metadata']['false']=0
            return restored
        with patch.object(codec,'decode',side_effect=wrong_type),self.assertRaises(ValueError):
            store.encoded_row(value,dictionary)

    def test_portable_hydration_accepts_append_only_dictionary_prefix(self):
        with closing(sqlite3.connect(':memory:')) as db:
            self.fixture(db)
            with db:
                store.refresh(db,encoded=True)
                original=list(store.catalog_values(db))
                dictionary=store.load_dictionary(db)
                store.save_dictionary(db,dictionary.append(['later field'],['later value']))
                # Existing records remain valid with their original dictionary
                # prefix. JSON recovery must not require re-encoding with the
                # current larger prefix.
                self.assertEqual(store.change_storage(db,encoded=False,keep_projection=False),3)
                db.execute('DROP TABLE catalog_encoded_records')
                db.execute('DROP TABLE catalog_encoded_dictionary')
            self.assertEqual(list(store.catalog_values(db)),original)


    def test_projection_upsert_counts_only_changed_rows_and_retires_orphans(self):
        with closing(sqlite3.connect(':memory:')) as db:
            self.fixture(db)
            for encoded in (False,True):
                with db:
                    store.refresh(db,encoded=encoded)
                before=list(db.iterdump())
                changes=db.total_changes
                with db:
                    report=store.refresh(db,encoded=encoded)
                self.assertEqual((report['rows'],report['updated'],report['removed']),(3,0,0))
                self.assertEqual(db.total_changes,changes)
                self.assertEqual(list(db.iterdump()),before)
                # Null classifications for custom records are legitimate, not
                # an invitation to update them on every publication.
                with db:
                    db.execute("UPDATE catalog_encoded_records SET classification=X'00' WHERE category='custom'")
                    self.assertEqual(store.refresh(db,encoded=encoded)['updated'],1)
                self.assertIsNone(db.execute("SELECT classification FROM catalog_encoded_records WHERE category='custom'").fetchone()[0])
            original=list(store.catalog_values(db))
            with db:
                db.execute("DELETE FROM catalog_items WHERE category='custom'")
                result=store.refresh(db,encoded=True)
            self.assertEqual(result['removed'],1)
            self.assertEqual(result['rows'],2)
            self.assertEqual(list(store.catalog_values(db)),[v for v in original if v['category']!='custom'])
            self.assertEqual(self.row(db)['changed_at'],42)


    def test_typed_installers_share_write_and_preserve_exact_values(self):
        records=[('cards','New',4,0,{'flag':False,'zero':0,'text':'日本語','unknown':None})]
        expected=store.catalog_record(*records[0])
        for encoded in (False,True):
            with closing(sqlite3.connect(':memory:')) as db:
                self.fixture(db)
                with db:
                    db.execute('BEGIN IMMEDIATE')
                    with patch.object(store.json,'loads',side_effect=AssertionError('source metadata was re-parsed')):
                        self.assertEqual(store.insert_rows(db,records,encoded=encoded),1)
                        self.assertEqual(store.insert_rows(db,records,encoded=encoded),0)
                    reader=store.CatalogReader.writer(db,encoded)
                    row=next(reader.select(db,"WHERE c.name='New'"))
                    self.assertEqual(codec.encode(reader.metadata(row)),codec.encode(expected['metadata']))
                    self.assertEqual(type(row['metadata']),bytes if encoded else str)
                    reader.replace(db,row,dict(expected['metadata'],extra='new'),None)
                    row=next(reader.select(db,"WHERE c.name='New'"))
                    self.assertEqual(row['position'],4)
                    self.assertIsNone(row['price'])
                    self.assertEqual(reader.metadata(row),dict(expected['metadata'],extra='new'))
                before=list(db.iterdump())
                with self.assertRaises(ValueError),db:
                    db.execute('BEGIN IMMEDIATE')
                    store.insert_rows(db,[('cards','Good',5,1,{}),('cards','Bad',6,1,[])],encoded=encoded)
                self.assertEqual(list(db.iterdump()),before)
                self.assertEqual(self.row(db)['changed_at'],42)
