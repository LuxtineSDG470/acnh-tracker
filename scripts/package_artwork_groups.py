"""Update collection archives from maintainer inputs and rebuild their release manifest."""
import argparse
import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path, PurePosixPath
from zipfile import ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.artwork_archives import MANIFEST, MAX_IMAGE, check_zip, local_manifest, original_id, safe_name, sha
from app.catalog import CATEGORIES, COLLECTION_GROUPS
from scripts.index_artwork_archives import build
from scripts.name_spreadsheet_artwork import slug


def update(bundle, original_pack, image_dir):
    release = local_manifest(bundle)
    groups = {cat:slug(group) for group,cats in COLLECTION_GROUPS for cat in cats}
    locations = {asset:(file,row) for file,d in release['archives'].items()
                 for asset,row in d['assets'].items()}
    mappings = {p:(cat,name) for cat,name,p in json.loads((bundle/'catalog.json').read_bytes())['image_mappings']}
    sheet = json.loads((bundle/'spreadsheet-artwork.json').read_bytes())
    changes = {}
    def add(asset, category, member, data):
        if asset in locations:
            filename, row = locations[asset]
            member = row['path']
            if sha(data) == row['sha256']:
                return
        else:
            # Keep published parts intact; additions have their own collection part.
            title = CATEGORIES.get(category, category)
            filename = groups.get(category,'other')+'/'+slug(title)+'-updates.zip'
        changes.setdefault(filename,{})[member] = data

    if original_pack:
        with ZipFile(original_pack) as source:
            if sum(i.file_size for i in source.infolist()) > 256 * 1024**2:
                raise ValueError('Oversized original artwork import')
            if len(set(source.namelist())) != len(source.infolist()):
                raise ValueError('Duplicate member in original artwork import')
            for info in source.infolist():
                member = safe_name(info.filename)
                if not 0 < info.file_size <= MAX_IMAGE:
                    raise ValueError(f'Invalid artwork size: {member}')
                category, item = mappings.get(member, ('diy' if member.startswith('recipe/') else 'bundle-extras', None))
                path = PurePosixPath(member)
                if item and re.match(r'^(?:source-)?\d+(?:$|[-_])',path.stem):
                    path = path.with_name(slug(item)+'--'+path.name)
                add(original_id(member),category,'original/'+str(path),source.read(member))
    if image_dir:
        by_prefix = {a[:12]:a for a in sheet['urls']}
        for path in sorted(image_dir.rglob('*.png')):
            asset = path.stem if path.stem in sheet['urls'] else by_prefix[path.stem.rsplit('--',1)[-1]]
            name = sheet['paths'][asset]
            add(asset,name.split('/')[0],'spreadsheet/'+name,path.read_bytes())
    with tempfile.TemporaryDirectory(dir=bundle) as tmp:
        stage = Path(tmp)
        for filename in ('catalog.json','spreadsheet-artwork.json','spreadsheet-catalog.json',MANIFEST):
            target = stage/filename
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(bundle/filename,target)
        reserved = set(release['archives']) | set(changes)
        for filename in sorted(reserved):
            live = bundle/'artwork-groups'/filename
            target = stage/'artwork-groups'/filename
            target.parent.mkdir(parents=True,exist_ok=True)
            if filename not in changes:
                try:
                    os.link(live,target)
                except OSError:
                    shutil.copyfile(live,target)
                continue
            members = changes[filename]
            if live.exists():
                check_zip(live,release['archives'][filename])
                with ZipFile(live) as archive:
                    for name in archive.namelist():
                        if name not in members:
                            members[name] = archive.read(name)
            parts = [[]]
            size = 22
            for name,data in sorted(members.items()):
                cost = len(data) + 76 + 2 * len(name.encode('utf-8'))
                if parts[-1] and size + cost > 90 * 1024**2:
                    parts.append([])
                    size = 22
                parts[-1].append((name,data))
                size += cost
            number = 1
            for i, part in enumerate(parts):
                output = target
                if i:
                    while True:
                        rel = filename[:-4] + f'-part-{number:02}.zip'
                        number += 1
                        if rel not in reserved:
                            reserved.add(rel)
                            break
                    output = stage/'artwork-groups'/rel
                with ZipFile(output,'w') as archive:
                    for name,data in part:
                        info = ZipInfo(name)
                        info.create_system = 3
                        info.external_attr = 0o100644 << 16
                        archive.writestr(info,data)
        new = build(stage)
        for filename,desc in new['archives'].items():
            if desc['sha256'] != release['archives'].get(filename,{}).get('sha256'):
                target = bundle/'artwork-groups'/filename
                target.parent.mkdir(parents=True,exist_ok=True)
                (stage/'artwork-groups'/filename).replace(target)
        (stage/'artwork-groups/README.md').replace(bundle/'artwork-groups/README.md')
        (stage/MANIFEST).replace(bundle/MANIFEST)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--original-pack',type=Path,help='Merge a reviewed installation artwork preparation ZIP')
    p.add_argument('--images',type=Path,help='Merge new named or full-ID spreadsheet PNGs from this directory')
    args = p.parse_args()
    if args.original_pack or args.images:
        update(ROOT/'bundle', args.original_pack, args.images)
    else:
        build(ROOT/'bundle')
