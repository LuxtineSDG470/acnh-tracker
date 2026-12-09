"""Optional house customization checklist; stable source filenames, not display names."""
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
SOURCE_SHA256='268fc102b3dbe0fcc12741c00f27e6cb05ed8194ac39682a1f550d9ab7e9c1c4'
EXPECTED={'Mailbox':33,'Roof':32,'Door':123,'Siding':214}
# Append new groups without shifting previously installed catalog positions.
GROUP_ORDER={'Mailbox':0,'Roof':1,'Door':2,'Siding':3}
STYLES=('item',)


def build(overlay,art,bundle=BUNDLE):
    data=json.loads((bundle/'house-exteriors.json').read_bytes())
    rows=data['rows']
    digest=hashlib.sha256(json.dumps(sorted(rows),ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
    if (data['workbook_sha256']!=WORKBOOK_SHA256 or overlay.get('workbook_sha256')!=WORKBOOK_SHA256
            or data['sheet']!='Construction' or digest!=SOURCE_SHA256
            or Counter(r[2] for r in rows)!=EXPECTED
            or len({r[0] for r in rows})!=len(rows)
            or len({r[6] for r in rows})!=len(rows)):
        raise ValueError('House exterior source requires reconciliation')
    result={}
    for key,name,kind,price,unlock,version,source_id,url in rows:
        asset=hashlib.sha256(url.encode()).hexdigest()
        if art['urls'].get(asset)!=url:
            raise ValueError('Missing house exterior source artwork: '+key)
        result[key]=dict(name=name,kind=kind,price=price,unlock=unlock,
                         version=version,source_id=source_id,
                         artwork=[dict(style='item',asset=asset)])
    if len({r['artwork'][0]['asset'] for r in result.values()})!=len(result):
        raise ValueError('Duplicate house exterior source artwork')
    return result


@lru_cache(maxsize=1)
def designs():
    from . import spreadsheet
    return build(json.loads((BUNDLE/'spreadsheet-catalog.json').read_bytes()),spreadsheet.index())


def install(db_path):
    values=[]
    name_counts=Counter(row['name'] for row in designs().values())
    for pos,(key,row) in enumerate(sorted(designs().items(),key=lambda p:(GROUP_ORDER[p[1]['kind']],p[1]['name'].casefold(),p[0])),1):
        meta=dict(display_name=row['name'],official_name=row['name'],kind=row['kind'],
                  spreadsheet_id=row['source_id'],collectible_id=permanent_id('house_exteriors',key),
                  sources=[row['unlock']],game_version=row['version'])
        if name_counts[row['name']]>1:
            meta['design_reference']=key.removeprefix('HouseWall')
        values.append(('house_exteriors',key,pos,row['price'],json.dumps(meta,ensure_ascii=False)))
    with closing(sqlite3.connect(db_path,timeout=30)) as db, db:
        before=db.total_changes
        db.executemany('INSERT OR IGNORE INTO catalog_items(category,name,position,price,metadata) VALUES(?,?,?,?,?)',values)
        return db.total_changes-before
