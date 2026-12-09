"""Optional gathering checklist; material acquisition, not stock quantities."""
from collections import Counter
from contextlib import closing
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import sqlite3

from .identity import permanent_id

BUNDLE=Path(__file__).resolve().parent.parent/'bundle'
WORKBOOK_SHA256='d9d318c128d7c63b2798ee7a0cb06ddc89e750e2ee4d7bf90133f57be051c8a0'
SOURCE_SHA256='0fff586844e46fb35cc0e755c749f348cf17aea18e0c57909458bed1d1283856'
STYLES=('inventory','storage')
HOST='https://nh-cdn.catalogue.ac/'


def build(overlay,art,bundle=BUNDLE):
    data=json.loads((bundle/'gathering-materials.json').read_bytes())
    rows=data['rows']
    digest=hashlib.sha256(json.dumps(sorted(rows),ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
    if (data['workbook_sha256']!=WORKBOOK_SHA256 or overlay.get('workbook_sha256')!=WORKBOOK_SHA256
            or digest!=SOURCE_SHA256 or data['sheet']!='Other'
            or data['shared_fields']!={'Buy':'NFS','Shop Image':'NA'}
            or Counter(r[11] for r in rows)!={'Etc':59,'Plants':5}
            or len({r[0] for r in rows})!=64 or len({r[2] for r in rows})!=64
            or len({r[1].casefold() for r in rows})!=64):
        raise ValueError('Gathering source requires reconciliation')
    # A recipe describes a different accomplishment. Reject any other item overlap.
    retained={r['metadata'].get('official_name',r['name']).casefold()
              for r in overlay['records'] if r['category']!='diy'}
    result={}
    for source_id,name,internal,icon,storage,sell,stack,source,notes,season,version,tag in rows:
        if name.casefold() in retained:
            raise ValueError('Gathering name overlaps a retained item: '+name)
        entries=[]
        for style,folder,stem in [('inventory','MenuIcon',icon),('storage','FtrIcon',storage)]:
            url=HOST+folder+'/'+stem+'.png'
            asset=hashlib.sha256(url.encode()).hexdigest()
            if art['urls'].get(asset)!=url:
                raise ValueError('Missing gathering source artwork: '+name)
            entries.append(dict(style=style,asset=asset))
        key='material-'+internal
        kind='Mushrooms' if tag=='Plants' else ('Seasonal materials' if season else 'Other materials')
        result[key]=dict(name=name,kind=kind,source_id=source_id,sell=int(sell),stack=int(stack),
                         source=source,notes=notes,season=season,version=version,artwork=entries)
    if len({e['asset'] for r in result.values() for e in r['artwork']})!=128:
        raise ValueError('Duplicate gathering artwork identity')
    return result


@lru_cache(maxsize=1)
def items():
    from . import spreadsheet
    return build(json.loads((BUNDLE/'spreadsheet-catalog.json').read_bytes()),spreadsheet.index())


def install(db_path):
    values=[]
    for pos,(key,row) in enumerate(sorted(items().items(),key=lambda p:p[1]['name'].casefold()),1):
        meta=dict(display_name=row['name'],official_name=row['name'],kind=row['kind'],
                  spreadsheet_id=row['source_id'],collectible_id=permanent_id('materials',key),
                  sources=row['source'].split('; '),game_version=row['version'],
                  material_sell=row['sell'],material_stack=row['stack'],material_notes=row['notes'],
                  season_event=row['season'])
        # Source Buy=NFS: do not mislabel the sell price as a purchase price.
        values.append(('materials',key,pos,None,json.dumps(meta,ensure_ascii=False)))
    with closing(sqlite3.connect(db_path,timeout=30)) as db, db:
        before=db.total_changes
        db.executemany('INSERT OR IGNORE INTO catalog_items(category,name,position,price,metadata) VALUES(?,?,?,?,?)',values)
        return db.total_changes-before
