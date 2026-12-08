#!/usr/bin/env python3
"""Build an offline DIY bundle using the public ACNH data spreadsheet JSON.

No runtime network access, no deletion/renaming of existing collection keys.
Run only on a maintainer machine or the manual catalog workflow.
"""
from __future__ import annotations
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import io
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile
import time
import unicodedata
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.seed import original_images, inspect_bundled_data, IMAGE_PACK

SOURCE = 'https://raw.githubusercontent.com/Norviah/animal-crossing/master/json/data/Recipes.json'
TYPES = {'housewares':'houseware', 'miscellaneous':'misc', 'wall-mounted':'wallMounted',
         'wallpaper':'wallpaperFlooringRug', 'floors':'wallpaperFlooringRug', 'flooring':'wallpaperFlooringRug',
         'rugs':'wallpaperFlooringRug', 'equipment':'equipment', 'tools':'tool', 'tool':'tool',
         'savory':'savory', 'sweet':'sweet', 'other':'other'}


def key(name):
    name = unicodedata.normalize('NFKC', name).casefold().replace('’', "'")
    name = re.sub(r'\s+[x×]\s*\d+$', '', name)
    return ' '.join(name.split())


def download(url, max_bytes, hosts):
    def allowed(value):
        p = urlsplit(value)
        return p.scheme == 'https' and p.hostname in hosts and not p.username and not p.password
    if not allowed(url):
        raise ValueError(f'Unexpected download URL: {url}')
    for attempt in range(4):
        try:
            request = Request(url, headers={'User-Agent':'ACNH-Tracker-catalog-maintainer/1.0'})
            with urlopen(request, timeout=35) as response:
                if not allowed(response.geturl()):
                    raise ValueError('Unexpected download redirect')
                content = response.read(max_bytes + 1)
                if not content or len(content) > max_bytes:
                    raise ValueError(f'Invalid download size: {url}')
                return content
        except (OSError, TimeoutError):
            if attempt == 3:
                raise
            time.sleep(2**attempt)


def get_artwork(url, hosts=None):
    from PIL import Image
    data = download(url, 2_000_000, hosts if hosts is not None else {'acnhcdn.com', 'www.acnhcdn.com'})
    with Image.open(io.BytesIO(data)) as image:
        if image.width * image.height > 4_000_000:
            raise ValueError(f'Oversized artwork: {url}')
        image.load()
        image = image.convert('RGBA')
        image.thumbnail((256, 256), Image.Resampling.LANCZOS)
        if not image.getbbox():
            raise ValueError(f'Blank artwork: {url}')
        output = io.BytesIO()
        image.save(output, format='PNG', optimize=True)
        return output.getvalue()


def text_list(value):
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(s, str) for s in value):
        raise ValueError('Invalid source list')
    return list(dict.fromkeys(s.strip() for s in value if s.strip()))


def normalize_recipe(row):
    name = row['name'].strip()
    if not name or not isinstance(row['internalId'], int):
        raise ValueError('Missing recipe name or ID')
    materials = row['materials']
    if not isinstance(materials, dict) or not materials or not all(
        isinstance(n, str) and n and isinstance(q, int) and not isinstance(q, bool) and q > 0
        for n, q in materials.items()
    ):
        raise ValueError(f'Invalid materials: {name}')
    source = text_list(row.get('source'))
    notes = text_list(row.get('sourceNotes'))
    unlock = row.get('recipesToUnlock')
    if unlock is not None and (not isinstance(unlock, int) or unlock < 0):
        raise ValueError(f'Invalid unlock count: {name}')
    category = row['category']
    kind = TYPES.get(category.casefold(), category)
    metadata = {'type':kind, 'materials':[{'name':n[:1].upper()+n[1:], 'quantity':q} for n,q in materials.items()],
                'sources':source, 'source_notes':notes, 'recipe_id':row['internalId'],
                'source_name':name, 'game_version':row.get('versionAdded'),
                'recipes_to_unlock':unlock or 0, 'season_event':row.get('seasonEvent')}
    if row.get('seasonEvent') and 'Bunny Day' in row['seasonEvent'] and 'Bunny Day' not in source:
        metadata['sources'] = source + ['Bunny Day']
    # The sheet's sell field is the recipe card, not the crafted object.
    if isinstance(row.get('sell'), int) and row['sell'] >= 0:
        metadata['recipe_card_sell_price'] = row['sell']
    url = row['image']
    if not isinstance(url, str) or not url.startswith('https://acnhcdn.com/'):
        raise ValueError(f'Unexpected image URL for {name}: {url}')
    return name, metadata, url


def expand(bundle, source_bytes, output, min_recipes=924, fetch_artwork=get_artwork, workers=6):
    rows = json.loads(source_bytes)
    if not isinstance(rows, list) or len(rows) < min_recipes:
        raise ValueError(f'Expected at least {min_recipes} source recipes')
    manifest = json.loads((bundle/'catalog.json').read_text())
    original = {key(i['name']):i for i in manifest['items'] if i['category']=='diy'}
    if len(original) != sum(i['category']=='diy' for i in manifest['items']):
        raise ValueError('Ambiguous existing recipe names; manual review required')
    mappings = {(c,n):p for c,n,p in manifest['image_mappings']}
    position = max((i['position'] for i in original.values()), default=0)
    matches, ids, seen, artwork, patches = set(), set(), set(), {}, []
    added, missing_sources, unknown_prices = [], [], []
    # Exact normalized names only, including existing fence x10 suffixes.
    # Unmatched old records remain intact rather than losing player checkmarks.
    for row in rows:
        name, metadata, url = normalize_recipe(row)
        normalized, rid = key(name), metadata['recipe_id']
        if normalized in seen or rid in ids:
            raise ValueError(f'Duplicate source recipe name or ID: {name} ({rid})')
        seen.add(normalized); ids.add(rid)
        item = original.get(normalized)
        if item:
            matches.add(normalized)
            # Preserve existing source details if the upstream list is empty.
            if not metadata['sources'] and item['metadata'].get('sources'):
                metadata['sources'] = item['metadata']['sources']
            item['metadata'].update(metadata)
            patches.append({'category':'diy','name':item['name'],'metadata':metadata})
        else:
            position += 1
            item = {'category':'diy','name':name[:1].upper()+name[1:], 'position':position,
                    'price':None, 'metadata':metadata}
            manifest['items'].append(item); added.append(item['name'])
        if not metadata['sources'] and not metadata['source_notes']:
            missing_sources.append(item['name'])
        if item['price'] is None:
            unknown_prices.append(item['name'])
        ident = ('diy',item['name'])
        if ident not in mappings:
            path = f'recipe/source-{rid}.png'
            artwork[path] = url
            mappings[ident] = path
    unmatched = sorted(original[k]['name'] for k in original.keys()-matches)
    # Avoid publishing a second, mostly duplicate catalog if the upstream format changes.
    if original and len(matches) < len(original)*0.85:
        raise ValueError(f'Only {len(matches)} of {len(original)} old recipes matched; manual review required')
    report = {'source':SOURCE,'source_sha256':hashlib.sha256(source_bytes).hexdigest(),
              'source_recipes':len(rows),'matched_old_recipes':len(matches),'new_recipes':len(added),
              'new_artwork':len(artwork),'unmatched_old_recipes':unmatched,
              'missing_acquisition_details':missing_sources,'unknown_crafted_item_prices':unknown_prices,
              'added_names':added}
    manifest['image_mappings'] = [[c,n,p] for (c,n),p in sorted(mappings.items())]
    report['unmapped_legacy_recipes'] = [i['name'] for i in manifest['items'] if i['category']=='diy' and ('diy',i['name']) not in mappings]
    manifest['diy_source'] = {'url':SOURCE, 'sha256':report['source_sha256'], 'source_recipe_count':len(rows)}
    # Stage and validate the whole bundle before creating any output.
    with tempfile.TemporaryDirectory() as temporary:
        stage = Path(temporary)
        (stage/'catalog.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
        (stage/'diy-corrections.json').write_text(json.dumps({'version':2,'patches':patches},ensure_ascii=False,indent=2)+'\n')
        with original_images(bundle) as old, zipfile.ZipFile(stage/IMAGE_PACK,'w',zipfile.ZIP_DEFLATED) as new:
            for info in old.infolist():
                if info.filename in artwork:
                    raise ValueError(f'Artwork filename collision: {info.filename}')
                new.writestr(info,old.read(info))
            with ThreadPoolExecutor(max_workers=workers) as pool:
                for index,(path,data) in enumerate(zip(artwork,pool.map(fetch_artwork,artwork.values())),1):
                    new.writestr(path,data)
                    if index%25==0 or index==len(artwork):
                        print(f'Artwork {index}/{len(artwork)}',flush=True)
        inspect_bundled_data(stage)
        report['total_catalog_items']=len(manifest['items'])
        report['total_diy_items']=sum(i['category']=='diy' for i in manifest['items'])
        report['total_image_mappings']=len(mappings)
        (stage/'diy-audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
        output.mkdir(parents=True,exist_ok=True)
        for file in stage.iterdir():
            shutil.copyfile(file, output/file.name)
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-file',type=Path,help='Use a locally downloaded Recipes.json')
    parser.add_argument('--bundle',type=Path,default=ROOT/'bundle')
    parser.add_argument('--output',type=Path,required=True,help='Separate staging directory; do not point at the live bundle')
    args=parser.parse_args()
    if args.output.resolve()==args.bundle.resolve():
        parser.error('Use a separate output directory')
    inspect_bundled_data(args.bundle)
    data=args.source_file.read_bytes() if args.source_file else download(SOURCE, 5_000_000, {'raw.githubusercontent.com'})
    report=expand(args.bundle,data,args.output)
    print(json.dumps({k:v for k,v in report.items() if not isinstance(v,list)},indent=2))
    for field in ('unmatched_old_recipes','unmapped_legacy_recipes','missing_acquisition_details'):
        print(f'{field}: {len(report[field])}')

if __name__=='__main__':
    main()
