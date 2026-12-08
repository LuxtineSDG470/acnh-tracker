#!/usr/bin/env python3
"""Refresh release links without changing any catalog or asset identity."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.artwork_archives import local_manifest
from app.artwork_sync import release_base
from scripts.name_spreadsheet_artwork import browse_pages, display_names, write_changed
from scripts.index_artwork_archives import write_index

bundle = ROOT/'bundle'
release = local_manifest(bundle)
art = json.loads((bundle/'spreadsheet-artwork.json').read_bytes())
catalog = json.loads((bundle/'spreadsheet-catalog.json').read_bytes())
archives = {asset:filename for filename, desc in release['archives'].items()
            for asset in desc['assets'] if asset in art['urls']}
pages = browse_pages(art, display_names(catalog), set(archives), archives, release_base(release))
for filename, body in pages.items():
    write_changed(ROOT/'spreadsheet-artwork'/'index'/filename, body)
write_index(bundle/'artwork-groups',release['archives'])
print(f'Regenerated {len(pages)} artwork browse pages and archive index.')
