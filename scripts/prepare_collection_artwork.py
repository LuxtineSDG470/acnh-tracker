#!/usr/bin/env python3
"""Prepare exact-name music album and default gyroid artwork for a release."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.seed import original_images, IMAGE_PACK, inspect_bundled_data
from scripts.maintenance_source import download, get_artwork

SOURCE = 'https://raw.githubusercontent.com/Norviah/animal-crossing/master/json/data/'
SHEETS = {'gyroid': 'Gyroids.json', 'music': 'Music.json'}
# Verified exact item icon: https://nookipedia.com/wiki/File:Brewstoid_NH_Icon.png
BREWSTOID_ICON = 'https://dodo.ac/np/images/9/95/Brewstoid_NH_Icon.png'


def fetch_collection_artwork(url):
    if url == BREWSTOID_ICON:
        return get_artwork(url, hosts={'dodo.ac'})
    return get_artwork(url)


def prepare(bundle, output, sheets, fetch=fetch_collection_artwork):
    if bundle.resolve() == output.resolve():
        raise ValueError('Output must be separate from input bundle')
    manifest = json.loads((bundle / 'catalog.json').read_text())
    existing = {(c,n) for c,n,_ in manifest['image_mappings']}
    index = {}
    for category, rows in sheets.items():
        if category not in SHEETS or not isinstance(rows, list):
            raise ValueError('Invalid source catalog')
        for row in rows:
            if isinstance(row, dict) and isinstance(row.get('name'), str):
                index.setdefault((category, row['name'].casefold()), []).append(row)
    items = [i for i in manifest['items'] if i['category'] in SHEETS]
    def retrieve(item):
        cat, name = item['category'], item['name']
        key = item['metadata'].get('artwork_key', name)
        matches = index.get((cat, key.casefold()), [])
        if len(matches) != 1:
            return cat, name, None, f'Expected one exact match, found {len(matches)}'
        row = matches[0]
        if cat == 'music':
            url = row.get('albumImage')
        else:
            variants = row.get('variations') or []
            defaults = [v for v in variants if v.get('variantId') == '0_0']
            url = defaults[0].get('image') if len(defaults) == 1 else (variants[0].get('image') if len(variants)==1 else None)
        if not isinstance(url, str) or not url.startswith('https://acnhcdn.com/'):
            if (cat, name) == ('gyroid', 'Brewstoid'):
                url = BREWSTOID_ICON
            else:
                return cat, name, None, 'No verified artwork URL'
        try:
            return cat, name, fetch(url), url
        except Exception as exc:
            return cat, name, None, str(exc)
    output.mkdir(parents=True, exist_ok=True)
    added, missing = {}, {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        for cat, name, image, note in pool.map(retrieve, (i for i in items if (i['category'],i['name']) not in existing)):
            if image is None:
                missing[f'{cat}/{name}'] = note
            else:
                # Use the stable catalog position for a portable image filename.
                position = next(i['position'] for i in items if i['category']==cat and i['name']==name)
                path = f'{cat}/{position:03d}.png'
                added[path] = image
                manifest['image_mappings'].append([cat,name,path])
    with original_images(bundle) as old, zipfile.ZipFile(output / IMAGE_PACK, 'w', zipfile.ZIP_DEFLATED) as new:
        for entry in old.infolist():
            new.writestr(entry, old.read(entry.filename))
        for path,image in added.items():
            new.writestr(path,image)
    (output/'catalog.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
    inspect_bundled_data(output)
    report = {'mapped':{cat:sum(c==cat for c,_,_ in manifest['image_mappings']) for cat in SHEETS}, 'new_images':len(added), 'missing':missing}
    (output/'collection-artwork-audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    sheets = {cat:json.loads(download(SOURCE+filename, 10_000_000, {'raw.githubusercontent.com'})) for cat,filename in SHEETS.items()}
    print(json.dumps(prepare(ROOT/'bundle',args.output,sheets),indent=2))
