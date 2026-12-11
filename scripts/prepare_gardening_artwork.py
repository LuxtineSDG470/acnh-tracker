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
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.maintenance_source import download, get_artwork
from app.seed import original_images, inspect_bundled_data, IMAGE_PACK

SOURCE = 'https://raw.githubusercontent.com/Norviah/animal-crossing/master/json/data/Other.json'


def prepare(bundle, output, source, fetch=get_artwork):
    if bundle.resolve() == output.resolve():
        raise ValueError('Output must be separate from input bundle')
    manifest = json.loads((bundle / 'catalog.json').read_text())
    rows = json.loads(source)
    if not isinstance(rows, list):
        raise ValueError('Invalid source catalog')
    index = {}
    for row in rows:
        if isinstance(row, dict) and isinstance(row.get('name'), str):
            index.setdefault(row['name'].casefold(), []).append(row)
    existing = {(c,n) for c,n,_ in manifest['image_mappings']}
    plants = [i for i in manifest['items'] if i['category'] == 'garden']
    if len(plants) != 89:
        raise ValueError('Expected 89 gardening records')
    def retrieve(item):
        name = item['name']; key = item['metadata']['artwork_key']
        matches = index.get(key.casefold(), [])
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
    output.mkdir(parents=True, exist_ok=True)
    added, missing = {}, {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        for name, image, note in pool.map(retrieve, (i for i in plants if ('garden',i['name']) not in existing)):
            if image is None:
                missing[name] = note
            else:
                path = 'garden/' + name + '.png'
                added[path] = image
                manifest['image_mappings'].append(['garden',name,path])
    with original_images(bundle) as old, zipfile.ZipFile(output / IMAGE_PACK, 'w', zipfile.ZIP_DEFLATED) as new:
        for entry in old.infolist():
            new.writestr(entry, old.read(entry.filename))
        for path,image in added.items():
            new.writestr(path,image)
    (output/'catalog.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
    inspect_bundled_data(output)
    report = {'plants':len(plants),'new_images':len(added),'mapped':sum(c=='garden' for c,n,p in manifest['image_mappings']),'missing':missing}
    (output/'gardening-artwork-audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    return report


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    print(json.dumps(prepare(ROOT/'bundle',args.output,download(SOURCE,10_000_000,{'raw.githubusercontent.com'})),indent=2))
