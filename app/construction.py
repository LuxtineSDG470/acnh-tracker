"""Source-verified island construction designs, separate from placed structures."""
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
SOURCE_SHA256='27b685016edd5fd6a6c39493b032a10c345d0eb6cd1668fcd421eb8e785042f1'
STYLES=('item',)


def build(overlay,art,bundle=BUNDLE):
    data=json.loads((bundle/'construction-projects.json').read_bytes())
    rows=data['rows']
    digest=hashlib.sha256(json.dumps(sorted(rows),ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
    if (data['workbook_sha256']!=WORKBOOK_SHA256 or overlay.get('workbook_sha256')!=WORKBOOK_SHA256
            or digest!=SOURCE_SHA256 or data['sheet']!='Construction'
            or data['shared_fields']!={'Source':'Resident Services Upgrade','Version Added':'1.0.0'}
            or Counter(r[2] for r in rows)!={'Bridge':8,'Incline':8}
            or len({r[0] for r in rows})!=16 or len({r[4] for r in rows})!=16):
        raise ValueError('Construction project source requires reconciliation')
    result={}
    for key,name,kind,price,source_id,url in rows:
        asset=hashlib.sha256(url.encode()).hexdigest()
        if art['urls'].get(asset)!=url:
            raise ValueError('Missing construction source artwork: '+key)
        result[key]=dict(name=name,kind=kind,price=price,source_id=source_id,
                         artwork=[dict(style='item',asset=asset)])
    if len({r['artwork'][0]['asset'] for r in result.values()})!=16:
        raise ValueError('Duplicate construction source artwork')
    return result


@lru_cache(maxsize=1)
def projects():
    from . import spreadsheet
    return build(json.loads((BUNDLE/'spreadsheet-catalog.json').read_bytes()),spreadsheet.index())


def install(db_path):
    values=[]
    for pos,(key,row) in enumerate(projects().items(),1):
        meta=dict(display_name=row['name'],official_name=row['name'],kind=row['kind'],
                  spreadsheet_id=row['source_id'],collectible_id=permanent_id('construction',key),
                  sources=['Resident Services Upgrade'],game_version='1.0.0')
        values.append(('construction',key,pos,row['price'],json.dumps(meta,ensure_ascii=False)))
    with closing(sqlite3.connect(db_path,timeout=30)) as db, db:
        before=db.total_changes
        db.executemany('INSERT OR IGNORE INTO catalog_items(category,name,position,price,metadata) VALUES(?,?,?,?,?)',values)
        return db.total_changes-before
