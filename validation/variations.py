"""Regression checks for additive cosmetic collection history."""
import sqlite3
import unittest
from unittest.mock import patch
from app import variations as v
from app.collection_history import now_ms

class VariationTests(unittest.TestCase):
    def setUp(self):
        v.options.cache_clear()
        v.identity_keys.cache_clear()
        self.addCleanup(v.options.cache_clear)
        self.addCleanup(v.identity_keys.cache_clear)
        self.db=sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.executescript("""PRAGMA foreign_keys=ON;
            CREATE TABLE users(id INTEGER PRIMARY KEY);
            INSERT INTO users VALUES(1),(2);
            CREATE TABLE owned_items(user_id INTEGER,category TEXT,name TEXT);
            INSERT INTO owned_items VALUES(1,'gyroid','Aluminoid');"""+v.SCHEMA)
        self.category,self.name='gyroid','Aluminoid'
        self.key=v.options(self.category,self.name)[0][0]

    def test_manifest_counts_and_image_styles_not_collectibles(self):
        counts={}
        for category in v.CATEGORIES:
            for name in v.sheet.index()['items'][category]:
                options=v.options(category,name)
                if options: counts[category]=counts.get(category,0)+len(options)
        self.assertEqual(sum(counts.values()),22204)
        self.assertEqual(len(counts),6)
        self.assertEqual(v.options('fish','Anchovy'),())
        self.assertEqual(v.options('art','Academic painting'),())

    def test_group_styles_by_label_and_stable_ids(self):
        v.options.cache_clear()
        entries=[{'style':'item','variant':'Blue','asset':'a'},
                 {'style':'storage','variant':'Blue','asset':'b'},
                 {'style':'item','variant':'Red','asset':'c'}]
        identity_rows = [[['blue'],'Blue','Blue',[]],[['red'],'Red','Red',[]]]
        with patch.object(v.sheet,'variants',return_value=entries), patch.object(v.identity,'records',return_value=identity_rows):
            choices=v.options('furniture','Example')
        self.assertEqual(len(choices),2)
        self.assertEqual(choices[0][0],v.variant_id('furniture','Example','Blue'))
        self.assertEqual(len(choices[0][2]),2)

    def test_identical_artwork_variations_keep_independent_history(self):
        from scripts.audit_artwork_identity import audit_bundle
        report=audit_bundle(v.sheet.BUNDLE)
        if report['release_version']!='c33fbd01b072b7aeb437074c1d8a66aa000b0d1bfff53c9711e97c2ec3ba5cf7':
            self.skipTest('Reference release changed')
        ids=set()
        for group in report['variation_collisions']:
            category,name=group['category'],group['name']
            choices={label:key for key,label,_ in v.options(category,name)}
            keys=[choices[label] for label in group['labels']]
            self.assertEqual(len(keys),len(set(keys)))
            self.assertFalse(ids.intersection(keys))
            ids.update(keys)
            for i,key in enumerate(keys):
                v.set_owned(self.db,1,category,name,key,i==0,1000+i,ordered=True)
            saved={key:(owned,stamp) for key,owned,stamp in self.db.execute(
                'SELECT variant_id,owned,changed_at FROM variation_history WHERE user_id=1 AND category=? AND name=?',
                (category,name))}
            self.assertEqual([saved[k] for k in keys],[(int(i==0),1000+i) for i in range(len(keys))])
        self.assertEqual(len(ids),130)
        self.assertEqual(v.export_history(self.db,2),[])
        self.assertEqual(self.db.execute('SELECT * FROM owned_items').fetchall(),[(1,'gyroid','Aluminoid')])

    def test_cross_color_previews_are_hidden_not_identity_merged(self):
        choices=[
            ('one','Red / Blue',({'style':'item','asset':'a'},)),
            ('two','Wooden / Blue',({'style':'item','asset':'b'},)),
            ('three','Red / Green',({'style':'item','asset':'c'},)),
            ('four','Red / Yellow',({'style':'item','asset':'d'},)),
            ('five','Wooden / Green',({'style':'storage','asset':'e'},))]
        hashes=dict(a='same',b='same',c='other',d='other',e='same')
        self.assertEqual(v.ambiguous_preview_assets(choices,hashes),{'a','b'})
        hashes['b']='corrected'
        self.assertFalse(v.ambiguous_preview_assets(choices,hashes))

    def test_reviewed_preview_evidence_reopens_when_bytes_or_labels_change(self):
        choices=[('one','Red / Blue',({'style':'item','asset':'a'},)),
                 ('two','Wooden / Blue',({'style':'item','asset':'b'},)),
                 ('three','White / Blue',({'style':'item','asset':'c'},))]
        hashes=dict(a='x',b='y',c='z')
        groups=[dict(category='furniture',name='Table',style='item',members=[
            dict(label=label,asset=entries[0]['asset'],sha256=hashes[entries[0]['asset']])
            for _,label,entries in choices])]
        def hidden(cat='furniture',name='Table'):
            return v.reviewed_ambiguous_assets(cat,name,choices,hashes,groups)
        self.assertEqual(hidden(),{'a','b','c'})
        self.assertFalse(hidden(name='Different'))
        hashes['c']='repaired'
        self.assertEqual(hidden(),{'a','b'})
        choices[1]=('two','Wooden / Yellow',choices[1][2])
        self.assertFalse(hidden())

    def test_merchandise_table_all_choices_and_ambiguous_images(self):
        from scripts.audit_artwork_identity import audit_bundle
        report=audit_bundle(v.sheet.BUNDLE)
        if report['release_version']!='c33fbd01b072b7aeb437074c1d8a66aa000b0d1bfff53c9711e97c2ec3ba5cf7':
            self.skipTest('Reference release changed')
        category,name='furniture','Merchandise table'
        expected={label for g in report['variation_collisions'] if g['name']==name
                  for label in g['labels']}
        choices=v.options(category,name)
        self.assertEqual(len(choices),20)
        self.assertEqual(len(expected),10)
        with patch.object(v.sheet,'asset_path',return_value='available'):
            rows=v.rows(self.db,1,category,name,'.')
        hidden={r['label'] for r in rows if r['ambiguous_preview']}
        self.assertTrue(expected <= hidden)
        self.assertEqual(hidden,{label for _,label,_ in choices if not label.endswith(' / None')})
        self.assertEqual(len(hidden),16)
        self.assertEqual(sum(bool(r['asset']) for r in rows),4)
        base = {r['label'].partition(' / ')[0]:r['asset'] for r in rows if r['asset']}
        self.assertEqual(len(base),4)
        for row in rows:
            self.assertEqual(row['base_reference_asset'],
                base[row['label'].partition(' / ')[0]] if row['ambiguous_preview'] else None)
        with patch.object(v.sheet,'asset_path',return_value='available'):
            gallery, hidden_count = v.gallery('.',category,name)
        self.assertEqual(hidden_count,16)
        self.assertEqual(len(gallery),4)
        self.assertTrue(all(e['variant'].endswith(' / None') for e in gallery))
        with patch.object(v.sheet,'asset_path',return_value=None):
            missing=v.rows(self.db,1,category,name,'.')
        self.assertFalse(any(r['base_reference_asset'] for r in missing))
        self.assertEqual({r['id'] for r in missing},{r['id'] for r in rows})
        self.assertEqual(len({r['id'] for r in rows}),20)
        first=next(r for r in rows if r['ambiguous_preview'])
        v.set_owned(self.db,1,category,name,first['id'],True,1000,ordered=True)
        with patch.object(v.sheet,'asset_path',return_value='available'):
            updated=v.rows(self.db,1,category,name,'.')
        self.assertEqual([r['id'] for r in updated if r['owned']],[first['id']])
        self.assertEqual(next(r['changed_at'] for r in updated if r['owned']),1000)

    def test_history_isolated_and_base_ownership_unchanged(self):
        stamp=now_ms()-1000
        v.set_owned(self.db,1,self.category,self.name,self.key,True,stamp)
        v.set_owned(self.db,1,self.category,self.name,self.key,True,stamp+1)
        self.assertEqual(v.export_history(self.db,1)[0]['changed_at'],stamp)
        self.assertEqual(v.export_history(self.db,2),[])
        self.assertEqual(self.db.execute('SELECT * FROM owned_items').fetchall(),[(1,'gyroid','Aluminoid')])
        v.set_owned(self.db,1,self.category,self.name,self.key,False,stamp+2)
        self.assertEqual(v.export_history(self.db,1)[0]['owned'],0)

    def test_offline_ordering_duplicate_and_uncheck_tombstone(self):
        cat,name,key=self.category,self.name,self.key
        def change(owned,stamp,uid=1):
            return v.set_owned(self.db,uid,cat,name,key,owned,stamp,ordered=True)
        self.assertEqual(change(False,2000),dict(owned=False,changed_at=2000))
        self.assertTrue(change(True,1000)['conflict'])
        self.assertTrue(change(True,2000)['conflict'])
        self.assertEqual(change(True,3000),dict(owned=True,changed_at=3000))
        self.assertEqual(change(True,3000),dict(owned=True,changed_at=3000))
        self.assertEqual(change(True,4000),dict(owned=True,changed_at=4000))
        self.assertTrue(change(False,3500)['conflict'])
        self.assertEqual(change(False,5000),dict(owned=False,changed_at=5000))
        self.assertTrue(change(True,4500)['conflict'])
        self.assertTrue(change(True,1000,uid=2)['owned'])
        self.assertFalse(v.export_history(self.db,1)[0]['owned'])
        self.assertTrue(v.export_history(self.db,2)[0]['owned'])

    def test_import_old_export_preserves_history_and_newer_changes_win(self):
        stamp=now_ms()-1000
        v.set_owned(self.db,1,self.category,self.name,self.key,True,stamp)
        original=v.export_history(self.db,1)
        v.set_owned(self.db,1,self.category,self.name,self.key,False,stamp+1)
        v.import_history(self.db,1,None,replace=True)
        v.import_history(self.db,1,v.parse_history(original))
        self.assertEqual(v.export_history(self.db,1)[0]['owned'],0)
        v.import_history(self.db,2,v.parse_history(original),replace=True)
        self.assertEqual(v.export_history(self.db,2),original)
        v.import_history(self.db,1,{},replace=True)
        self.assertEqual(v.export_history(self.db,1),[])
        self.assertEqual(v.export_history(self.db,2),original)

    def test_reject_unknown_and_invalid_history(self):
        with self.assertRaises(ValueError):
            v.set_owned(self.db,1,self.category,self.name,'0'*64,True)
        with self.assertRaises(ValueError):
            v.parse_history([{'category':'gyroid','name':self.name,'variant_id':self.key,
                              'owned':True,'changed_at':now_ms()}])
        self.assertEqual(v.export_history(self.db,1),[])

    def test_category_summary_and_filters_ignore_unknown_history(self):
        self.db.execute('CREATE TABLE catalog_items(category TEXT,name TEXT)')
        self.db.execute("INSERT INTO catalog_items VALUES('gyroid','Aluminoid')")
        v.set_owned(self.db,1,self.category,self.name,self.key,True)
        self.db.execute('INSERT INTO variation_history VALUES(?,?,?,?,?,?)',
                        (1,self.category,self.name,'0'*64,1,now_ms()))
        p=v.progress(self.db,1,'gyroid')
        self.assertEqual(p[self.name]['owned'],1)
        self.assertEqual(v.totals(p)['total'],len(v.options(self.category,self.name)))
        self.assertEqual(v.totals(v.progress(self.db,2,'gyroid'))['owned'],0)
        self.assertTrue(v.matches(p[self.name],'missing'))
        self.assertFalse(v.matches(p[self.name],'complete'))
        self.assertFalse(v.matches(None,'missing'))
        self.assertTrue(v.matches(None,'all'))

    def test_registry_matches_current_catalog_and_legacy_keys(self):
        registry = v.identity.registry()
        self.assertEqual(v.identity.validate_catalog(registry,v.sheet.index()),22204)
        for category,items in registry.items():
            for name,rows in items.items():
                self.assertEqual({key for key,_,_ in v.options(category,name)},
                    {v.variant_id(category,name,row[1]) for row in rows if row[2] is not None})

    def test_rename_retirement_and_historical_import(self):
        registry = {cat:{} for cat in v.CATEGORIES}
        registry[self.category][self.name] = [[['id1'],'Blue','Blue',[]],
                                              [['id2'],'Red','Red',[]]]
        incoming = {(self.category,self.name):{'id1':'Navy','id2':'Red'}}
        updated = v.identity.reconcile(registry,incoming)
        self.assertEqual(v.identity.reconcile(updated,incoming),updated)
        rows = updated[self.category][self.name]
        old = v.variant_id(self.category,self.name,'Blue')
        alias = v.variant_id(self.category,self.name,'Navy')
        stamp = now_ms()-1000
        with patch.object(v.identity,'records',return_value=rows):
            v.identity_keys.cache_clear()
            v.set_owned(self.db,1,self.category,self.name,old,True,stamp)
            v.import_history(self.db,1,v.parse_history([dict(category=self.category,name=self.name,
                variant_id=alias,owned=0,changed_at=stamp+1)]))
            self.assertEqual(v.export_history(self.db,1),[dict(category=self.category,name=self.name,
                variant_id=old,owned=0,changed_at=stamp+1)])
            self.assertEqual(v.export_history(self.db,2),[])
        retired = v.identity.reconcile(updated,{})
        with patch.object(v.identity,'records',return_value=retired[self.category][self.name]):
            v.identity_keys.cache_clear()
            self.assertFalse(v.known(self.category,self.name,old))
            self.assertTrue(v.parse_history(v.export_history(self.db,1)))
            result=v.set_owned(self.db,1,self.category,self.name,alias,True,stamp+2,
                               ordered=True,include_retired=True)
            self.assertTrue(result['owned'])
            self.assertEqual(v.export_history(self.db,1)[0]['variant_id'],old)
        self.assertEqual(v.identity.reconcile(retired,incoming)[self.category][self.name][0][1],'Blue')

    def test_reconciliation_rejects_ambiguous_or_moved_identity(self):
        registry = {cat:{} for cat in v.CATEGORIES}
        registry['furniture']['Example'] = [[['a'],'Blue','Blue',[]],[['b'],'Red','Red',[]]]
        key = ('furniture','Example')
        for mapping in ({key:{'a':'Red','b':'Blue'}}, {key:{'c':'Navy','b':'Red'}},
                        {('furniture','Other'):{'a':'Blue','b':'Red'}}):
            with self.assertRaises(ValueError):
                v.identity.reconcile(registry,mapping)
        result = v.identity.reconcile(registry,{key:{'c':'Navy','b':'Red'}},
                                       {'a':{'new_id':'c','reason':'Verified source correction'}})
        self.assertEqual(result['furniture']['Example'][0][:3],[['a','c'],'Blue','Navy'])
        self.assertEqual(registry['furniture']['Example'][0],[['a'],'Blue','Blue',[]])


    def test_shared_variation_state_preserves_latest_alias_and_account_scope(self):
        import sqlite3
        from contextlib import closing
        from unittest.mock import patch
        from app import variations
        with closing(sqlite3.connect(':memory:')) as db:
            db.execute('CREATE TABLE variation_history(user_id,category,name,variant_id,owned,changed_at)')
            db.executemany('INSERT INTO variation_history VALUES(?,?,?,?,?,?)',[
                (1,'furniture','A','alias',1,10),(1,'furniture','A','canonical',0,20),
                (1,'furniture','A','retired',1,30),(1,'furniture','B','canonical',1,40),
                (2,'furniture','A','canonical',1,50),(1,'clothing','A','canonical',1,60)])
            with patch.object(variations,'resolve_key',side_effect=lambda c,n,k: None if k=='retired' else 'canonical'):
                expected={('A','canonical'):(False,20)}
                self.assertEqual(variations.saved_variations(db,1,'furniture',name='A'),expected)
                self.assertEqual(variations.saved_variations(db,1,'furniture',eligible={'A'}),expected)
                self.assertEqual(variations.saved_variations(db,1,'furniture'),
                                 {**expected,('B','canonical'):(True,40)})
