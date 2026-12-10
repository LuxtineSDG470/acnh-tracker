"""Optional supply acquisition checklist, independent of stock and learned recipes."""
from collections import Counter
from contextlib import closing
from functools import lru_cache
import hashlib
import json
import sqlite3

from . import materials
from .identity import permanent_id

BUNDLE=materials.BUNDLE
WORKBOOK_SHA256=materials.WORKBOOK_SHA256
STYLES=materials.STYLES
SOURCE_SHA256='e50449a408bad81fcb3f488f20addc4fe6874727905f1bc33f9ea2e6a5870ce3'
GROUPS={'Food supplies':8,'Utility supplies':8,'Exchange items':6,'Wrapping supplies':20,'Phone cases':2}


def build(overlay,art,bundle=BUNDLE):
    data=json.loads((bundle/'misc-supplies.json').read_bytes())
    rows=data['rows']
    digest=hashlib.sha256(json.dumps(sorted(rows),ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
    if (data['workbook_sha256']!=WORKBOOK_SHA256 or overlay.get('workbook_sha256')!=WORKBOOK_SHA256
            or data['sheet']!='Other' or data['shared_fields']!={'Tag':'Etc','Shop Image':'NA'}
            or digest!=SOURCE_SHA256 or Counter(r[14] for r in rows)!=GROUPS
            or len({r[0] for r in rows})!=44 or len({r[2] for r in rows})!=44
            or len({r[1].casefold() for r in rows})!=44):
        raise ValueError('Miscellaneous supply source requires reconciliation')
    retained={r['metadata'].get('official_name',r['name']).casefold()
              for r in overlay['records'] if r['category']!='diy'}
    gathering=materials.build(overlay,art,bundle)
    retained.update(r['name'].casefold() for r in gathering.values())
    existing_ids={r['source_id'] for r in gathering.values()}
    result={}
    for internal,name,source_id,icon,storage,buy,sell,stack,exchange,currency,source,notes,season,version,kind in rows:
        if name.casefold() in retained or source_id in existing_ids or 'material-'+internal in gathering:
            raise ValueError('Supply overlaps an existing item: '+name)
        entries=[]
        for style,folder,stem in [('inventory','MenuIcon',icon),('storage','FtrIcon',storage)]:
            url=materials.HOST+folder+'/'+stem+'.png'
            asset=hashlib.sha256(url.encode()).hexdigest()
            if art['urls'].get(asset)!=url:
                raise ValueError('Missing supply source artwork: '+name)
            entries.append(dict(style=style,asset=asset))
        if bool(exchange)!=bool(currency) or currency not in ('','Bells','Nook Miles','Poki'):
            raise ValueError('Invalid exchange currency: '+name)
        result['supply-'+internal]=dict(name=name,kind=kind,source_id=source_id,
            buy=int(buy) if buy.isdecimal() else None,sell=int(sell) if sell else None,
            stack=int(stack),exchange=int(exchange) if exchange else None,currency=currency,
            source=source,notes=notes,season=season,version=version,artwork=entries)
    if len({e['asset'] for r in result.values() for e in r['artwork']})!=88:
        raise ValueError('Duplicate supply artwork identity')
    return result


@lru_cache(maxsize=1)
def items():
    from . import spreadsheet
    return build(json.loads((BUNDLE/'spreadsheet-catalog.json').read_bytes()),spreadsheet.index())


def install(db_path):
    values=[]
    for pos,(key,row) in enumerate(sorted(items().items(),key=lambda p:p[1]['name'].casefold()),1):
        meta=dict(display_name=row['name'],official_name=row['name'],kind=row['kind'],
                  spreadsheet_id=row['source_id'],collectible_id=permanent_id('supplies',key),
                  sources=row['source'].split('; '),game_version=row['version'],
                  material_sell=row['sell'],material_stack=row['stack'],material_notes=row['notes'],
                  season_event=row['season'],exchange_price=row['exchange'],exchange_currency=row['currency'])
        values.append(('supplies',key,pos,row['buy'],json.dumps(meta,ensure_ascii=False)))
    with closing(sqlite3.connect(db_path,timeout=30)) as db, db:
        before=db.total_changes
        db.executemany('INSERT OR IGNORE INTO catalog_items(category,name,position,price,metadata) VALUES(?,?,?,?,?)',values)
        return db.total_changes-before
