#!/usr/bin/env python3
"""Fail early with the exact missing bundled image filename."""
from pathlib import Path
import json
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from zipfile import ZipFile
from app.artwork_archives import local_manifest, check_zip, image_bytes
from app.seed import BUNDLE_DIR, inspect_bundled_data

items, mappings, assets = inspect_bundled_data()
print(f'Artwork archive verified: {len(items)} items, {len(mappings)} mappings, {len(assets)} images')

release = local_manifest(BUNDLE_DIR)
ids = set()
for filename, archive in release['archives'].items():
    path = BUNDLE_DIR/'artwork-groups'/filename
    check_zip(path, archive)
    with ZipFile(path) as source:
        for asset, row in archive['assets'].items():
            image_bytes(source, row)
            if 'legacy' not in row:
                ids.add(asset)
expected = json.loads((BUNDLE_DIR/'spreadsheet-artwork.json').read_bytes())['urls']
if ids != expected.keys():
    raise ValueError('Spreadsheet asset coverage mismatch')
if set(release['archives']) != {p.relative_to(BUNDLE_DIR/'artwork-groups').as_posix()
                                for p in (BUNDLE_DIR/'artwork-groups').rglob('*.zip')}:
    raise ValueError('Archive inventory mismatch')
print(f"Verified {len(ids):,} spreadsheet assets across {len(release['archives'])} archives.")
