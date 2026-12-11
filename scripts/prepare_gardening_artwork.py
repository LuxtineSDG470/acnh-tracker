#!/usr/bin/env python3
"""Prepare optional local game inventory artwork, using exact spreadsheet names.

Does not modify the live database or the input bundle. Missing/ambiguous items
are reported rather than replaced with unrelated images.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.maintenance_source import download, get_artwork
from scripts.artwork_staging import load_manifest, write_artwork_bundle, write_json, exact_name_index

SOURCE = 'https://raw.githubusercontent.com/Norviah/animal-crossing/master/json/data/Other.json'


def prepare(bundle, output, source, fetch=get_artwork):
    manifest = load_manifest(bundle,output)
    index = exact_name_index({'garden':json.loads(source)})
    existing = {(c,n) for c,n,_ in manifest['image_mappings']}
    plants = [i for i in manifest['items'] if i['category'] == 'garden']
    if len(plants) != 89:
        raise ValueError('Expected 89 gardening records')
    def retrieve(item):
        name = item['name']; key = item['metadata']['artwork_key']
        matches = index.get(('garden',key.casefold()), [])
        if len(matches) != 1:
            return name, None, f'Expected one exact source match, found {len(matches)}'
        row = matches[0]
        url = row.get('inventoryImage') or row.get('storageImage')
        if not isinstance(url,str) or not url.startswith('https://acnhcdn.com/'):
            return name, None, 'No source artwork URL'
        try:
            return name, fetch(url), url
        except Exception as exc:
            return name, None, str(exc)
    added, missing = {}, {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        for name, image, note in pool.map(retrieve, (i for i in plants if ('garden',i['name']) not in existing)):
            if image is None:
                missing[name] = note
            else:
                path = 'garden/' + name + '.png'
                if path in added:
                    raise ValueError(f'Duplicate artwork path: {path}')
                added[path] = image
                manifest['image_mappings'].append(['garden',name,path])
    write_artwork_bundle(bundle,output,manifest,added)
    report = {'plants':len(plants),'new_images':len(added),'mapped':sum(c=='garden' for c,n,p in manifest['image_mappings']),'missing':missing}
    write_json(output/'gardening-artwork-audit.json',report)
    return report


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    print(json.dumps(prepare(ROOT/'bundle',args.output,download(SOURCE,10_000_000,{'raw.githubusercontent.com'})),indent=2))
