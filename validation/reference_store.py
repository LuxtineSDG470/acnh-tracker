"""Derived reference persistence, typed lookup, source binding and rollback."""
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from app import reference_store as store, typed_codec as codec


class ReferenceStoreTests(unittest.TestCase):
    def test_lookup_preserves_duplicate_mappings_and_rejects_stale_or_corrupt(self):
        entity=codec.EntityRef(1,'acnh-'+'a'*64)
        variation=codec.EntityRef(2,'b'*64)
        asset=codec.AssetRef('c'*64)
        entries=[
            (store.RELATION,dict(subject=variation,target=entity,relation=2,evidence=None,candidates=())),
            (store.ASSET,dict(asset=asset,metadata={'sha256':'d'*64})),
            (store.MAPPING,dict(entity=entity,asset=asset,variation=variation,position=0)),
            (store.MAPPING,dict(entity=entity,asset=asset,variation=None,position=1))]
        with tempfile.TemporaryDirectory() as tmp, closing(sqlite3.connect(':memory:')) as db:
            path=Path(tmp)/store.FILENAME
            db.execute('CREATE TABLE owned_items(name)')
            db.execute("INSERT INTO owned_items VALUES('A')")
            before=list(db.iterdump())
            with patch.object(store,'fingerprint',return_value='source-one'),patch.object(store,'values',side_effect=lambda *_:iter(entries)):
                self.assertEqual(store.build(db,path)['mappings'],2)
                self.assertEqual(store.verify(db,path)['relationships'],1)
                with store.reader(db,path) as index:
                    self.assertEqual(list(store.lookup(index,store.RELATION,entity,direction='target')), [entries[0][1]])
                    self.assertEqual(list(store.lookup(index,store.ASSET,asset)), [entries[1][1]])
                    self.assertEqual(list(store.lookup(index,store.MAPPING,entity)),[entries[2][1],entries[3][1]])
                    self.assertEqual(list(store.lookup(index,store.MAPPING,variation,direction='appearance')),[entries[2][1]])
                saved=path.read_bytes()
                with patch.object(store,'values',side_effect=ValueError('bad source')):
                    with self.assertRaisesRegex(ValueError,'bad source'):
                        store.build(db,path)
                self.assertEqual(path.read_bytes(),saved)
                with closing(sqlite3.connect(path)) as index,index:
                    index.execute("UPDATE records SET checksum=X'00' WHERE kind=2")
                with self.assertRaisesRegex(ValueError,'record differs'):
                    store.verify(db,path)
                with store.reader(db,path) as index:
                    with self.assertRaisesRegex(ValueError,'checksum'):
                        list(store.lookup(index,store.ASSET,asset))
            with patch.object(store,'fingerprint',return_value='source-two'),patch.object(store,'values',side_effect=lambda *_:iter(entries)):
                with self.assertRaisesRegex(ValueError,'stale'):
                    with store.reader(db,path):
                        pass
                with store.reader(db,path,rebuild=True) as index:
                    self.assertEqual(store.stored_fingerprint(index),'source-two')
                self.assertEqual(store.verify(db,path)['assets'],1)
            self.assertEqual(list(db.iterdump()),before)


    def test_runtime_artwork_preserves_order_and_falls_back_on_missing_rows(self):
        entity=store.relations.collectible('furniture','Chair')
        asset=codec.AssetRef('c'*64)
        original=codec.AssetRef('d'*64)
        expected=[{'asset':asset.key,'style':'item','variant':'Blue'},
                  {'asset':asset.key,'style':'item','variant':'Red'}]
        entries=[(store.MAPPING,dict(entity=entity,asset=original,variation=None,
                                    origin='original',position=0,fields={'style':'original'}))]
        entries.extend((store.MAPPING,dict(entity=entity,asset=asset,variation=None,
                            origin='spreadsheet',position=i,fields={'style':'item','variant':entry['variant']}))
                       for i,entry in enumerate(expected))
        with tempfile.TemporaryDirectory() as tmp, closing(sqlite3.connect(':memory:')) as db:
            path=Path(tmp)/store.FILENAME
            with patch.object(store,'fingerprint',return_value='source'),patch.object(store,'values',side_effect=lambda *_:iter(entries)):
                store.build(db,path)
            restored=store.runtime_artwork(path,'source','furniture','Chair',expected)
            self.assertEqual(restored,expected)
            self.assertIsNot(restored,expected)
            self.assertIs(store.runtime_artwork(path,'stale','furniture','Chair',expected),expected)
            self.assertIs(store.runtime_artwork(path,None,'furniture','Chair',expected),expected)
            self.assertIs(store.runtime_artwork(path,'source','furniture','Chair',expected,optional=True),expected)
            with closing(sqlite3.connect(path)) as index,index:
                index.execute('DELETE FROM records WHERE kind=? AND ordinal=2',(store.MAPPING,))
            self.assertIs(store.runtime_artwork(path,'source','furniture','Chair',expected),expected)

    def test_normalized_reference_keys_and_sparse_indexes(self):
        entity=codec.EntityRef(1,'acnh-'+'a'*64)
        asset=codec.AssetRef('b'*64)
        entries=[(store.MAPPING,dict(entity=entity,asset=asset,variation=None,
                                    origin='spreadsheet',position=i,fields={'style':'item'}))
                 for i in range(20)]
        with tempfile.TemporaryDirectory() as tmp, closing(sqlite3.connect(':memory:')) as db:
            path=Path(tmp)/store.FILENAME
            with patch.object(store,'fingerprint',return_value='source'),patch.object(store,'values',side_effect=lambda *_:iter(entries)):
                self.assertEqual(store.build(db,path)['identities'],2)
                self.assertEqual(store.verify(db,path)['mappings'],20)
                with closing(store.open_readonly(path)) as index:
                    self.assertEqual(index.execute('SELECT DISTINCT typeof(subject),typeof(target) FROM records').fetchall(),[('integer','integer')])
                    self.assertEqual(list(store.lookup(index,store.MAPPING,asset,direction='target')),[entry for _,entry in entries])
                with closing(sqlite3.connect(path)) as index,index:
                    index.execute("UPDATE identities SET wire=? WHERE id=1",(codec.encode(codec.EntityRef(1,'acnh-'+'c'*64)),))
                with self.assertRaises(ValueError):
                    store.verify(db,path)


    def test_runtime_preparation_is_nonblocking_and_ignores_retired_generation(self):
        import logging
        import threading
        started=threading.Event()
        release=threading.Event()
        def old(*args):
            started.set()
            if not release.wait(10):
                raise ValueError('test timed out')
            return 'old'
        runtime=store.RuntimeReferences('db','data',logging.getLogger(__name__))
        with patch.object(store,'prepare_runtime',side_effect=old):
            first=runtime.start()
            try:
                self.assertTrue(started.wait(5))
                self.assertIsNone(runtime.identity)
                with patch.object(store,'prepare_runtime',return_value='new'):
                    second=runtime.start()
                    second.join(5)
                    self.assertFalse(second.is_alive())
                    self.assertEqual(runtime.identity,'new')
            finally:
                release.set()
                first.join(5)
            self.assertFalse(first.is_alive())
            self.assertEqual(runtime.identity,'new')
        with patch.object(store,'prepare_runtime',side_effect=ValueError('unavailable')):
            with self.assertLogs(runtime.logger,level='ERROR'):
                failed=runtime.start()
                failed.join(5)
            self.assertIsNone(runtime.identity)

    def test_runtime_and_cli_builder_share_source_snapshot_lock(self):
        entity=store.relations.collectible('furniture','Chair')
        entries=[(store.RELATION,dict(subject=entity,target=None,relation=1,evidence=None,candidates=()))]
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            db_path=root/'tracker.sqlite3'
            with closing(sqlite3.connect(db_path)):
                pass
            with patch.object(store,'fingerprint',return_value='source'), \
                 patch.object(store,'values',side_effect=lambda *_:iter(entries)):
                self.assertEqual(store.prepare_runtime(db_path,root),'source')
                with patch.object(store,'build',side_effect=AssertionError('rebuild of current index')):
                    self.assertEqual(store.prepare_runtime(db_path,root),'source')
                self.assertTrue((root/'.artwork-library'/'references.lock').is_file())
                with closing(sqlite3.connect(db_path)) as db:
                    self.assertEqual(store.verify(db,root/store.FILENAME)['relationships'],1)
