"""Common validation for pinned optional-collection source ledgers and artwork."""
import hashlib
import json
from pathlib import Path

BUNDLE=Path(__file__).resolve().parent.parent/'bundle'
WORKBOOK_SHA256='d9d318c128d7c63b2798ee7a0cb06ddc89e750e2ee4d7bf90133f57be051c8a0'
HOST='https://nh-cdn.catalogue.ac/'


def digest(rows, *, key=None):
    return hashlib.sha256(json.dumps(sorted(rows,key=key),ensure_ascii=False,separators=(',',':')).encode()).hexdigest()


def load_ledger(bundle, filename, sheet, checksum, error, *, overlay=None, key=None):
    data=json.loads((bundle/filename).read_bytes())
    if (data['workbook_sha256']!=WORKBOOK_SHA256 or data['sheet']!=sheet
            or (overlay is not None and overlay.get('workbook_sha256')!=WORKBOOK_SHA256)
            or digest(data['rows'],key=key)!=checksum):
        raise ValueError(error)
    return data, data['rows']


def artwork_asset(art, url, error):
    asset=hashlib.sha256(url.encode()).hexdigest()
    if art['urls'].get(asset)!=url:
        raise ValueError(error)
    return asset


def inventory_artwork(art, icon, storage, error):
    return [dict(style=style,asset=artwork_asset(art,HOST+folder+'/'+stem+'.png',error))
            for style,folder,stem in [('inventory','MenuIcon',icon),('storage','FtrIcon',storage)]]


def retained_item_names(overlay):
    # Recipe learning is distinct from item acquisition.
    return {r['metadata'].get('official_name',r['name']).casefold()
            for r in overlay['records'] if r['category']!='diy'}


def bundled_records(builder):
    # Lazy import avoids a cycle with spreadsheet artwork and optional providers.
    from . import spreadsheet
    return builder(json.loads((BUNDLE/'spreadsheet-catalog.json').read_bytes()),spreadsheet.index())
