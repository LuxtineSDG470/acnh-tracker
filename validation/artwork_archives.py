"""Archive release integrity, cache compatibility and atomic activation."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from app import artwork_sync as sync
from app.artwork_archives import MANIFEST, canonical, file_sha, original_id, parse_manifest, sha


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.cache = self.root/'data'
        self.bundle = self.root/'bundle'
        self.bundle.mkdir()
        self.cache.mkdir()
        self.a, self.b = sha(b'a'), sha(b'b')
        self.original = original_id('fish/Fish.png')
        self.names = {self.a:f'spreadsheet/fish/fish--{self.a[:12]}.png', self.b:f'spreadsheet/art/art--{self.b[:12]}.png',
                      self.original:'original/fish/Original-fish.png'}
        (self.bundle/'spreadsheet-artwork.json').write_text(json.dumps({'paths': {
            self.a:'fish/fish.png', self.b:'art/art.png'}}))
        self.local = self.release(self.bundle, b'first')
        self.remote = self.root/'remote'
        self.updated = self.release(self.remote, b'second')

    def release(self, root, data):
        archives = {}
        for key, members in [('museum/fish.zip', [(self.a,data),(self.original,data)]),
                             ('museum/art.zip', [(self.b,b'art')])]:
            path = root/'artwork-groups'/key
            path.parent.mkdir(parents=True, exist_ok=True)
            rows = {}
            with ZipFile(path,'w') as z:
                for asset, content in members:
                    name = self.names[asset]
                    z.writestr(name,content)
                    rows[asset] = dict(path=name, size=len(content), sha256=sha(content))
                    if asset == self.original:
                        rows[asset]['legacy'] = 'fish/Fish.png'
            archives[key] = dict(size=path.stat().st_size, sha256=file_sha(path), assets=rows)
        result = dict(schema=1, version=sha(canonical(archives)), archives=archives)
        (root/MANIFEST).write_bytes(canonical(result))
        return parse_manifest(canonical(result))

    def apply(self, release):
        with sync.sync_lock(self.cache):
            return sync.apply_release(self.cache, self.bundle, release, 'https://fixture/')

    def download(self, url, limit, out):
        rel = url.removeprefix('https://fixture/').replace('--', '/', 1)
        out.write((self.remote/'artwork-groups'/rel).read_bytes())

    def test_reuse_existing_cache_only_fetch_changed_archive_and_preserve_custom(self):
        hashed = self.cache/'spreadsheet-artwork'/self.a[:2]/(self.a+'.png')
        hashed.parent.mkdir(parents=True)
        hashed.write_bytes(b'first')
        custom = self.cache/'artwork/fish/Fish.png'
        custom.parent.mkdir(parents=True)
        from PIL import Image
        Image.new('RGB',(1,1),'red').save(custom)
        custom_bytes = custom.read_bytes()
        self.assertEqual(self.apply(self.local), (2,0))
        self.assertEqual(sync.active_path(self.cache,self.a),hashed)
        self.assertIsNone(sync.active_path(self.cache,self.original,custom))
        with patch.object(sync,'get_remote', side_effect=self.download) as fetch:
            self.assertEqual(self.apply(self.updated),(2,1))
            self.assertEqual(self.apply(self.updated),(0,0))
            self.assertEqual(fetch.call_count,1)
            self.assertTrue(fetch.call_args.args[0].endswith('/museum--fish.zip'))
        self.assertEqual(sync.active_path(self.cache,self.a).read_bytes(),b'second')
        self.assertEqual(hashed.read_bytes(),b'first')
        self.assertEqual(custom.read_bytes(),custom_bytes)

    def test_bad_download_and_interrupted_image_write_keep_last_complete_version(self):
        self.apply(self.local)
        before = (self.cache/sync.STATE/'active.json').read_bytes()
        with patch.object(sync,'get_remote',side_effect=lambda url,limit,out:out.write(b'incomplete')):
            with self.assertRaises(ValueError):
                self.apply(self.updated)
        real_write = sync.atomic_write
        def interrupt(target,data):
            if target.name == 'active.json':
                raise OSError('Interrupted before activation')
            real_write(target,data)
        with patch.object(sync,'get_remote',side_effect=self.download), patch.object(sync,'atomic_write',side_effect=interrupt):
            with self.assertRaises(OSError):
                self.apply(self.updated)
        self.assertEqual((self.cache/sync.STATE/'active.json').read_bytes(),before)
        self.assertEqual(sync.active_path(self.cache,self.a).read_bytes(),b'first')
        with patch.object(sync,'get_remote',side_effect=self.download):
            self.apply(self.updated)
        self.assertEqual(sync.active_path(self.cache,self.a).read_bytes(),b'second')

    def test_offline_repair_keeps_active_remote_release_and_only_repairs_damage(self):
        self.apply(self.local)
        with patch.object(sync,'get_remote',side_effect=self.download):
            self.apply(self.updated)
        damaged = sync.active_path(self.cache,self.a)
        healthy = sync.active_path(self.cache,self.b)
        stamp = healthy.stat().st_mtime_ns
        damaged.write_bytes(b'broken')
        with patch.object(sync,'get_remote',side_effect=AssertionError('unexpected network access')):
            sync.run(self.cache,self.bundle,False)
        self.assertEqual(sync.snapshot(self.cache)['version'],self.updated['version'])
        self.assertEqual(damaged.read_bytes(),b'second')
        self.assertEqual(healthy.stat().st_mtime_ns,stamp)

    def test_damaged_legacy_original_serves_verified_replacement(self):
        legacy = self.cache/'artwork/fish/Fish.png'
        legacy.parent.mkdir(parents=True)
        legacy.write_bytes(b'incomplete')
        self.apply(self.local)
        self.assertEqual(sync.active_path(self.cache,self.original,legacy).read_bytes(),b'first')
        self.assertEqual(legacy.read_bytes(),b'incomplete')

    def test_new_archive_is_downloaded_once_and_unchanged_members_stay_in_place(self):
        self.apply(self.local)
        stamp = sync.active_path(self.cache,self.a).stat().st_mtime_ns
        release = json.loads(canonical(self.local))
        path = self.remote/'artwork-groups/museum/new.zip'
        name = 'spreadsheet/fish/new.png'
        new_id = sha(b'new ID')
        with ZipFile(path,'w') as z:
            z.writestr(name,b'new image')
        release['archives']['museum/new.zip'] = dict(size=path.stat().st_size,sha256=file_sha(path),
            assets={new_id:dict(size=9,path=name,sha256=sha(b'new image'))})
        release['version'] = sha(canonical(release['archives']))
        with patch.object(sync,'get_remote',side_effect=self.download) as fetch:
            self.assertEqual(self.apply(parse_manifest(canonical(release))),(1,1))
            self.assertEqual(self.apply(release),(0,0))
            self.assertEqual(fetch.call_count,1)
        self.assertEqual(sync.active_path(self.cache,new_id).read_bytes(),b'new image')
        self.assertEqual(sync.active_path(self.cache,self.a).stat().st_mtime_ns,stamp)

    def test_maintainer_update_uses_only_collection_archives_and_is_reproducible(self):
        from scripts.package_artwork_groups import update
        sheet = {'urls':{self.a:'a',self.b:'b'}, 'paths':{
            asset:self.names[asset].split('/',1)[1] for asset in (self.a,self.b)}}
        (self.bundle/'spreadsheet-artwork.json').write_bytes(canonical(sheet))
        (self.bundle/'catalog.json').write_bytes(canonical({'image_mappings':[['fish','Fish','fish/Fish.png']]}))
        (self.bundle/'spreadsheet-catalog.json').write_bytes(canonical({'records':[]}))
        incoming = self.root/'incoming'
        incoming.mkdir()
        (incoming/(self.a+'.png')).write_bytes(b'reviewed replacement')
        update(self.bundle,None,incoming)
        first = (self.bundle/MANIFEST).read_bytes()
        release = parse_manifest(first)
        self.assertEqual(release['archives']['museum/fish.zip']['assets'][self.a]['sha256'],sha(b'reviewed replacement'))
        self.assertEqual(release['archives']['museum/art.zip'],self.local['archives']['museum/art.zip'])
        update(self.bundle,None,incoming)
        self.assertEqual((self.bundle/MANIFEST).read_bytes(),first)
        self.assertFalse((self.bundle/'artwork-pack.zip').exists())

    def test_invalid_manifest_paths_and_duplicate_ids_are_rejected(self):
        for invalid in ('spreadsheet/../outside.png','spreadsheet/C:/x.png','spreadsheet/x\\test.png'):
            data = json.loads(canonical(self.local))
            data['archives']['museum/fish.zip']['assets'][self.a]['path'] = invalid
            data['version'] = sha(canonical(data['archives']))
            with self.assertRaises(ValueError):
                parse_manifest(canonical(data))
        data = json.loads(canonical(self.local))
        data['archives']['museum/art.zip']['assets'][self.a] = data['archives']['museum/fish.zip']['assets'][self.a]
        data['version'] = sha(canonical(data['archives']))
        with self.assertRaises(ValueError):
            parse_manifest(canonical(data))

    def test_remote_manifest_and_archives_share_one_immutable_commit(self):
        commit = 'a'*40
        def retrieve(url,limit,out):
            if 'api.github.com' in url:
                out.write(canonical({'object':{'sha':commit}}))
            else:
                if 'raw.githubusercontent.com' in url:
                    self.assertIn('/'+commit+'/',url)
                else:
                    self.assertEqual(url, sync.release_base(self.updated)+'manifest.json')
                out.write(canonical(self.updated))
        with patch.object(sync,'get_remote',side_effect=retrieve):
            manifest, base = sync.remote_release()
        self.assertEqual(manifest,self.updated)
        self.assertEqual(base,sync.release_base(self.updated))
        self.assertTrue(sync.archive_url(base,'museum/fish.zip').endswith('/museum--fish.zip'))

    def test_manifest_only_bootstrap_downloads_verified_release_and_repairs_offline(self):
        for path in (self.bundle/'artwork-groups').rglob('*.zip'):
            path.unlink()
        def retrieve(url,limit,out):
            name = url.rsplit('/',1)[-1].replace('--','/',1)
            out.write((self.remote/'artwork-groups'/name).read_bytes())
        # Use the matching remote fixture for the installed manifest.
        (self.bundle/MANIFEST).write_bytes(canonical(self.updated))
        with patch.object(sync,'remote_release',return_value=(self.updated,sync.release_base(self.updated))), patch.object(sync,'get_remote',side_effect=retrieve) as fetch:
            sync.run(self.cache,self.bundle,True)
            self.assertEqual(fetch.call_count,2)
        self.assertEqual(sync.active_path(self.cache,self.a).read_bytes(),b'second')
        with patch.object(sync,'get_remote',side_effect=AssertionError('unexpected network access')):
            sync.run(self.cache,self.bundle,False)
        self.assertEqual(sync.snapshot(self.cache)['version'],self.updated['version'])


class RepositoryArchiveTests(unittest.TestCase):
    def test_all_fossil_filenames_include_catalog_full_name(self):
        from scripts.name_spreadsheet_artwork import slug
        from app.artwork_archives import local_manifest
        bundle = sync.BUNDLE
        names = {r['name']:slug(r['metadata']['full_name']) for r in
                 json.loads((bundle/'spreadsheet-catalog.json').read_bytes())['records']
                 if r['category']=='fossil' and r['metadata'].get('full_name')}
        rows = local_manifest(bundle)['archives']['museum/fossils.zip']['assets']
        art = json.loads((bundle/'spreadsheet-artwork.json').read_bytes())
        for name, entries in art['items']['fossil'].items():
            for entry in entries:
                self.assertIn(names[name], slug(Path(rows[entry['asset']]['path']).stem))
        for category, name, legacy in json.loads((bundle/'catalog.json').read_bytes())['image_mappings']:
            if category=='fossil':
                self.assertIn(names[name], slug(Path(rows[original_id(legacy)]['path']).stem))
