"""Versioned spreadsheet catalog enrichment and local image selection."""
import json
import sqlite3
from pathlib import Path
from functools import lru_cache
from contextlib import closing
from .identity import permanent_id
from .catalog_reconcile import version as catalog_version, validate_records, merge_metadata
from .sqlite_backup import make_backup
from .artwork_paths import existing_png
from .artwork_sync import active_path
from . import villagers, construction, special_npcs, house_exteriors, materials, paradise, supplies

BUNDLE = Path(__file__).resolve().parent.parent / 'bundle'
STYLE_OPTIONS = {**dict.fromkeys(('fish','bugs','deepsea'), ('critterpedia','inventory','furniture')), 'music':('album','framed'), 'clothing':('wardrobe','storage'), 'garden':('inventory','storage'), 'art':('item','texture'), 'villagers':villagers.STYLES, 'construction':construction.STYLES, 'special_npcs':special_npcs.STYLES, 'house_exteriors':house_exteriors.STYLES, 'materials':materials.STYLES, 'paradise':paradise.STYLES, 'supplies':supplies.STYLES,
    **dict.fromkeys(('fossil','diy','gyroid','reactions','photos','posters','wallpaper','flooring','rugs','fencing','cards','furniture','goods'), ('item',))}
STYLE_LABELS = {'item':'In-game item','critterpedia':'Critterpedia','inventory':'Inventory','furniture':'Placed furniture','album':'Album cover','framed':'Framed album','wardrobe':'Wardrobe','storage':'Storage / 3D','texture':'High-resolution artwork','icon':'Character icon','portrait':'Character portrait','house':'House exterior'}

def preferences(raw):
    try: data=json.loads(raw or '{}')
    except (ValueError,TypeError): data={}
    if not isinstance(data,dict): data={}
    if data.get('garden') == 'item':
        data['garden'] = 'inventory'
    return {cat:data[cat] if data.get(cat) in styles else 'original' for cat,styles in STYLE_OPTIONS.items()}

def install(db_path, bundle=BUNDLE):
    path=bundle/'spreadsheet-catalog.json'
    if not path.is_file(): return 0
    data=json.loads(path.read_text()); revision=catalog_version(bundle)
    version='reconcile:'+revision
    validate_records(data['records'], workbook_details_schema=data.get('workbook_details_schema'))
    with closing(sqlite3.connect(db_path,timeout=30)) as db, db:
        db.execute('CREATE TABLE IF NOT EXISTS spreadsheet_imports (version TEXT PRIMARY KEY)')
        if db.execute('SELECT 1 FROM spreadsheet_imports WHERE version=?',(version,)).fetchone(): return 0
        # A read-consistent backup before the one-time enrichment. No user
        # tables are rewritten: all original keys and dates remain untouched.
        backup=Path(db_path).parent/'backups'/'pre-catalog-identity-v3.sqlite3'
        if db.execute('SELECT 1 FROM spreadsheet_imports').fetchone():
            backup=Path(db_path).parent/'backups'/('pre-catalog-reconcile-'+revision.split(':')[1][:16]+'.sqlite3')
        if not backup.exists(): make_backup(str(db_path),str(backup))
        db.execute('BEGIN IMMEDIATE')
        if db.execute('SELECT 1 FROM spreadsheet_imports WHERE version=?',(version,)).fetchone(): return 0
        for record in data['records']:
            key=(record['category'],record['name']); row=db.execute('SELECT metadata FROM catalog_items WHERE category=? AND name=?',key).fetchone()
            patch=record['metadata']
            if row:
                meta=merge_metadata(key,json.loads(row[0]),patch,revision)
                if 'price' in record and record['price'] is not None:
                    db.execute('UPDATE catalog_items SET price=? WHERE category=? AND name=?',(record['price'],*key))
                db.execute('UPDATE catalog_items SET metadata=? WHERE category=? AND name=?',(json.dumps(meta,ensure_ascii=False),*key))
            elif 'position' in record:
                meta=merge_metadata(key,{},patch,revision)
                db.execute('INSERT OR IGNORE INTO catalog_items(category,name,position,price,metadata) VALUES(?,?,?,?,?)',(*key,record['position'],record.get('price'),json.dumps(meta,ensure_ascii=False)))
        for cat,key,raw in db.execute('SELECT category,name,metadata FROM catalog_items').fetchall():
            meta=json.loads(raw)
            if meta.get('catalog_revision') != revision or not meta.get('collectible_id'):
                meta.update(collectible_id=permanent_id(cat,key),catalog_revision=revision)
                db.execute('UPDATE catalog_items SET metadata=? WHERE category=? AND name=?',(json.dumps(meta,ensure_ascii=False),cat,key))
        db.execute('INSERT INTO spreadsheet_imports VALUES (?)',(version,))
    return len(data['records'])

@lru_cache(maxsize=1)
def index():
    path=BUNDLE/'spreadsheet-artwork.json'
    return json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {'urls':{},'items':{}}

def asset_path(root,asset):
    return active_path(root, asset) or existing_png(Path(root)/'spreadsheet-artwork', asset, index())

def collection_artwork(category):
    """Unified view of original and derived collection artwork; no archive changes."""
    if category == 'villagers':
        return {key: row['artwork'] for key,row in villagers.roster().items()}
    if category == 'construction':
        return {key: row['artwork'] for key,row in construction.projects().items()}
    if category == 'special_npcs':
        return {key: row['artwork'] for key,row in special_npcs.roster().items()}
    if category == 'house_exteriors':
        return {key: row['artwork'] for key,row in house_exteriors.designs().items()}
    if category == 'materials':
        return {key: row['artwork'] for key,row in materials.items().items()}
    if category == 'paradise':
        return {key: row['artwork'] for key,row in paradise.requests().items()}
    if category == 'supplies':
        return {key: row['artwork'] for key,row in supplies.items().items()}
    return index()['items'].get(category,{})


def variants(category,name):
    if category == 'villagers':
        return villagers.roster().get(name,{}).get('artwork',[])
    if category == 'construction':
        return construction.projects().get(name,{}).get('artwork',[])
    if category == 'special_npcs':
        return special_npcs.roster().get(name,{}).get('artwork',[])
    if category == 'house_exteriors':
        return house_exteriors.designs().get(name,{}).get('artwork',[])
    if category == 'materials':
        return materials.items().get(name,{}).get('artwork',[])
    if category == 'paradise':
        return paradise.requests().get(name,{}).get('artwork',[])
    if category == 'supplies':
        return supplies.items().get(name,{}).get('artwork',[])
    return collection_artwork(category).get(name,[])

def local_variants(root,category,name):
    return [entry for entry in variants(category,name) if asset_path(root,entry['asset'])]

def preferred(root,category,name,style,original=False):
    if style=='original' and original: return None
    entries = [e for e in variants(category,name)
               if not e['style'].startswith('counterfeit_') and e['style'] != 'southern']
    # Most expanded items have many variants. Stop at the first usable image.
    for entry in entries:
        if entry['style'] == style and asset_path(root,entry['asset']):
            return entry['asset']
    if not original:
        return next((e['asset'] for e in entries if asset_path(root,e['asset'])), None)
    return None
