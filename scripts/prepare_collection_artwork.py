#!/usr/bin/env python3
"""Prepare exact-name music album and default gyroid artwork for a release."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.artwork_staging import load_manifest, write_artwork_bundle, write_json, exact_name_index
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
    manifest = load_manifest(bundle,output)
    existing = {(c,n) for c,n,_ in manifest['image_mappings']}
    if set(sheets)-set(SHEETS):
        raise ValueError('Invalid source catalog')
    index = exact_name_index(sheets)
    items = [i for i in manifest['items'] if i['category'] in SHEETS]
    positions = {(i['category'],i['name']):i['position'] for i in items}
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
    added, missing = {}, {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        for cat, name, image, note in pool.map(retrieve, (i for i in items if (i['category'],i['name']) not in existing)):
            if image is None:
                missing[f'{cat}/{name}'] = note
            else:
                # Use the stable catalog position for a portable image filename.
                position = positions[cat,name]
                path = f'{cat}/{position:03d}.png'
                if path in added:
                    raise ValueError(f'Duplicate artwork path: {path}')
                added[path] = image
                manifest['image_mappings'].append([cat,name,path])
    write_artwork_bundle(bundle,output,manifest,added)
    report = {'mapped':{cat:sum(c==cat for c,_,_ in manifest['image_mappings']) for cat in SHEETS}, 'new_images':len(added), 'missing':missing}
    write_json(output/'collection-artwork-audit.json',report)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    sheets = {cat:json.loads(download(SOURCE+filename, 10_000_000, {'raw.githubusercontent.com'})) for cat,filename in SHEETS.items()}
    print(json.dumps(prepare(ROOT/'bundle',args.output,sheets),indent=2))
