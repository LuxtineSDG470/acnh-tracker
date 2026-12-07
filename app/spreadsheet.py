"""Versioned spreadsheet catalog enrichment and local image selection."""
import json
import sqlite3
from pathlib import Path
from functools import lru_cache
from contextlib import closing

BUNDLE = Path(__file__).resolve().parent.parent / 'bundle'
STYLE_OPTIONS = {**dict.fromkeys(('fish','bugs','deepsea'), ('critterpedia','inventory','furniture')), 'music':('album','framed'), 'clothing':('wardrobe','storage'), 'garden':('item','storage'), 'art':('item','texture')}
STYLE_LABELS = {'item':'In-game item','critterpedia':'Critterpedia','inventory':'Inventory','furniture':'Placed furniture','album':'Album cover','framed':'Framed album','wardrobe':'Wardrobe','storage':'Storage / 3D','texture':'High-resolution artwork'}

def preferences(raw):
    try: data=json.loads(raw or '{}')
    except (ValueError,TypeError): data={}
    if not isinstance(data,dict): data={}
    return {cat:data[cat] if data.get(cat) in styles else 'original' for cat,styles in STYLE_OPTIONS.items()}

def install(db_path, bundle=BUNDLE):
    path=bundle/'spreadsheet-catalog.json'
    if not path.is_file(): return 0
    data=json.loads(path.read_text()); version=data['workbook_sha256']+':2'
    with closing(sqlite3.connect(db_path,timeout=30)) as db, db:
        db.execute('CREATE TABLE IF NOT EXISTS spreadsheet_imports (version TEXT PRIMARY KEY)')
        if db.execute('SELECT 1 FROM spreadsheet_imports WHERE version=?',(version,)).fetchone(): return 0
        for record in data['records']:
            key=(record['category'],record['name']); row=db.execute('SELECT metadata FROM catalog_items WHERE category=? AND name=?',key).fetchone()
            if row:
                meta=json.loads(row[0]); patch=record['metadata'].copy()
                # Keep verified display wording and game schedules unless the new
                # value adds information. Store the exact source record separately.
                meta['spreadsheet']=patch
                for k,v in patch.items():
                    if k not in meta or meta[k] is None or k in ('catches','spreadsheet_id','game_id','description','achievement_criteria','achievement_tiers','achievement_description','spawn_rates','catch_difficulty','vision'):
                        meta[k]=v
                db.execute('UPDATE catalog_items SET metadata=? WHERE category=? AND name=?',(json.dumps(meta,ensure_ascii=False),*key))
            elif 'position' in record:
                db.execute('INSERT OR IGNORE INTO catalog_items(category,name,position,price,metadata) VALUES(?,?,?,?,?)',(*key,record['position'],record.get('price'),json.dumps(record['metadata'],ensure_ascii=False)))
        db.execute('INSERT INTO spreadsheet_imports VALUES (?)',(version,))
    return len(data['records'])

@lru_cache(maxsize=1)
def index():
    path=BUNDLE/'spreadsheet-artwork.json'
    return json.loads(path.read_text()) if path.is_file() else {'urls':{},'items':{}}

def asset_path(root,asset):
    if asset not in index()['urls']: return None
    path=Path(root)/'spreadsheet-artwork'/asset[:2]/(asset+'.png')
    return path if path.is_file() and path.resolve().is_relative_to((Path(root)/'spreadsheet-artwork').resolve()) else None

def variants(category,name):
    return index()['items'].get(category,{}).get(name,[])

def local_variants(root,category,name):
    return [entry for entry in variants(category,name) if asset_path(root,entry['asset'])]

def preferred(root,category,name,style,original=False):
    if style=='original' and original: return None
    entries=local_variants(root,category,name)
    entries=[e for e in entries if not e['style'].startswith('counterfeit_') and e['style']!='southern']
    return next((e['asset'] for e in entries if e['style']==style), None) or (None if original else next((e['asset'] for e in entries),None))
