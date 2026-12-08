"""Index collection ZIPs and verify coverage; migrate legacy source copies with --audit-sources."""
import argparse
import json
import re
import sys
import tempfile
from pathlib import Path, PurePosixPath
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.artwork_archives import (MANIFEST, MAX_ARCHIVE, MAX_IMAGE, canonical, check_zip, file_sha,
                                  original_id, parse_manifest, safe_name, sha)
from scripts.name_spreadsheet_artwork import slug, write_changed
from app.catalog import CATEGORIES, COLLECTION_GROUPS


def write_index(directory, archives):
    from app.artwork_sync import release_base, archive_url
    base = release_base({'version':sha(canonical(archives))})
    groups = {slug(group): group for group, _ in COLLECTION_GROUPS}
    titles = {slug(title): title for title in CATEGORIES.values()}
    titles.update({'bundle-extras':'Bundle extras','unassigned-source-images':'Unassigned source images'})
    collections = {}
    for filename, desc in sorted(archives.items()):
        group, name = filename.split('/')
        key = re.sub(r'(?:-(?:[0-9]+|updates|part))+$', '', Path(name).stem)
        collections.setdefault((group,key), []).append((filename,len(desc['assets'])))
    lines = ['# Artwork ZIPs', '',
             'These ZIPs are the authoritative artwork release assets for installation and synchronization. '
             'The [versioned manifest](manifest.json) identifies and verifies every archive and member. '
             'Open any ZIP on its own.', '',
             '| Group | Collection | Images | ZIP files |','| --- | --- | ---: | --- |']
    for (group,key), parts in collections.items():
        links = []
        for i,(name,_) in enumerate(parts,1):
            label = 'Download' if len(parts) == 1 else f'Part {i}'
            links.append(f'[{label}]({archive_url(base,name)})')
        count = sum(n for _,n in parts)
        lines.append(f'| {groups.get(group,group.title())} | {titles.get(key,key)} | {count:,} | {" · ".join(links)} |')
    write_changed(directory/'README.md', '\n'.join(lines)+'\n')


def build(bundle, audit=False):
    directory = bundle / 'artwork-groups'
    sheet = json.loads((bundle / 'spreadsheet-artwork.json').read_bytes())
    catalog = json.loads((bundle / 'catalog.json').read_bytes())
    meta = json.loads((bundle / 'spreadsheet-catalog.json').read_bytes())
    full_names = {r['name']:slug(r['metadata']['full_name']) for r in meta['records']
                  if r['category']=='fossil' and r['metadata'].get('full_name')}
    fossils = {e['asset']:full_names[name] for name,entries in sheet.get('items',{}).get('fossil',{}).items()
               if name in full_names for e in entries}
    fossils.update({original_id(path):full_names[name] for cat,name,path in catalog['image_mappings']
                    if cat=='fossil' and name in full_names})
    asset_by_prefix = {a[:12]: a for a in sheet['urls']}
    if len(asset_by_prefix) != len(sheet['urls']):
        raise ValueError('Ambiguous abbreviated spreadsheet asset ID')
    expected = {row[2] for row in catalog['image_mappings']}
    previous = {}
    manifest = bundle / MANIFEST
    if manifest.exists():
        for desc in parse_manifest(manifest.read_bytes())['archives'].values():
            for row in desc['assets'].values():
                if 'legacy' in row:
                    previous[row['path']] = row['legacy']
    original = ZipFile(bundle/'artwork-pack.zip') if audit else None
    if audit:
        expected.update(original.namelist())
    archives, covered, originals = {}, set(), set()
    try:
        with tempfile.TemporaryDirectory(dir=bundle) as tmp:
            stage = Path(tmp)
            for path in sorted(directory.glob('*/*.zip')):
                rel = path.relative_to(directory).as_posix()
                assets, renames = {}, {}
                if path.stat().st_size > MAX_ARCHIVE:
                    raise ValueError(f'Oversized collection archive: {rel}')
                with ZipFile(path) as z:
                    if sum(i.file_size for i in z.infolist()) > 256 * 1024**2:
                        raise ValueError(f'Oversized expanded collection: {rel}')
                    for info in z.infolist():
                        name = safe_name(info.filename)
                        kind, tail = name.split('/', 1)
                        if not 0 < info.file_size <= MAX_IMAGE:
                            raise ValueError(f'Invalid artwork size: {name}')
                        data = z.read(info)
                        row = {'path':name,'sha256':sha(data),'size':len(data)}
                        stem = PurePosixPath(tail).stem
                        if kind == 'spreadsheet':
                            asset = asset_by_prefix[stem.rsplit('--', 1)[-1]]
                            if asset in covered:
                                raise ValueError(f'Duplicate spreadsheet asset: {asset}')
                            covered.add(asset)
                            if audit and file_sha(bundle.parent/'spreadsheet-artwork'/sheet['paths'][asset]) != row['sha256']:
                                raise ValueError(f'Loose image differs: {name}')
                        elif kind == 'original':
                            legacy = previous.get(name, tail)
                            if legacy not in expected and '--' in legacy:
                                p = PurePosixPath(legacy)
                                candidate = str(p.with_name(p.name.split('--')[-1]))
                                if candidate in expected:
                                    legacy = candidate
                            row['legacy'] = legacy
                            if legacy in originals:
                                raise ValueError(f'Duplicate original: {legacy}')
                            originals.add(legacy)
                            asset = original_id(legacy)
                            if audit and original.read(legacy) != data:
                                raise ValueError(f'Legacy image differs: {name}')
                        else:
                            raise ValueError(name)
                        if tail.startswith('fossil/'):
                            full = fossils.get(asset)
                            if full and full not in slug(stem):
                                new = str(PurePosixPath(name).with_name(full + '--' + PurePosixPath(name).name))
                                renames[name] = row['path'] = new
                        assets[asset] = row
                    out = path
                    if renames:
                        out = stage/rel
                        out.parent.mkdir(parents=True, exist_ok=True)
                        with ZipFile(out, 'x') as dest:
                            dest.comment = z.comment
                            for entry in z.infolist():
                                data = z.read(entry)
                                entry.filename = renames.get(entry.filename, entry.filename)
                                dest.writestr(entry, data)
                archives[rel] = {'sha256':file_sha(out),'size':out.stat().st_size,'assets':assets}
                check_zip(out, archives[rel])
            if covered != sheet['urls'].keys() or expected - originals or (audit and originals != expected):
                raise ValueError('Incomplete archive coverage for spreadsheet or installation images')
            if audit:
                on_disk = {p.relative_to(bundle.parent/'spreadsheet-artwork').as_posix()
                           for p in (bundle.parent/'spreadsheet-artwork').rglob('*.png')}
                if on_disk != set(sheet['paths'].values()):
                    raise ValueError('Unaccounted loose PNGs')
            release = {'schema':1,'version':sha(canonical(archives)),'archives':archives}
            raw = canonical(release)
            parse_manifest(raw)
            for modified in stage.rglob('*.zip'):
                modified.replace(directory/modified.relative_to(stage))
            write_changed(manifest, raw.decode()+'\n')
            write_index(directory, archives)
    finally:
        if original is not None:
            original.close()
    print(f'{len(archives)} verified archives, {len(covered)} spreadsheet and {len(originals)} original images; version {release["version"][:12]}.')
    return release


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--audit-sources', action='store_true')
    build(ROOT/'bundle', p.parse_args().audit_sources)

