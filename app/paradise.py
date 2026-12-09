"""Optional Happy Home Paradise vacation-home requests, not villager meeting status."""
from contextlib import closing
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import sqlite3

from . import villagers
from .identity import permanent_id

BUNDLE=Path(__file__).resolve().parent.parent/'bundle'
WORKBOOK_SHA256=villagers.WORKBOOK_SHA256
SOURCE_SHA256='8b448c2aeb67a5d89960072861d4074c280606dbc17d8abd373de1e965b2c5a4'
ROSTER_SHA256='452817e75c2f5419876bc50439df35a908c38269b6c9f601e6dec96700bc339f'
EXCLUDED={'squ19':'Cece','squ20':'Viché','der12':'Mineru','brd20':'Tulin'}
STYLES=('icon','portrait')


def build(overlay,art,bundle=BUNDLE):
    data=json.loads((bundle/'paradise-requests.json').read_bytes())
    rows=data['rows']
    digest=hashlib.sha256(json.dumps(sorted(rows),ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
    if (data['workbook_sha256']!=WORKBOOK_SHA256 or overlay.get('workbook_sha256')!=WORKBOOK_SHA256
            or data['sheet']!='Paradise Planning' or data['columns']!=['Filename','Request','Unique Entry ID']
            or digest!=SOURCE_SHA256 or len(rows)!=413 or len({r[0] for r in rows})!=413
            or len({r[2] for r in rows})!=413 or any(not all(r) for r in rows)):
        raise ValueError('Paradise Planning source requires reconciliation')
    roster=villagers.build(overlay,art)
    keys={r[0] for r in rows}
    if keys!=set(roster)-set(EXCLUDED) or any(roster[k]['name']!=v for k,v in EXCLUDED.items()):
        raise ValueError('Paradise Planning roster differs from original workbook')
    if hashlib.sha256(json.dumps(sorted(keys),separators=(',',':')).encode()).hexdigest()!=ROSTER_SHA256:
        raise ValueError('Paradise Planning filename coverage differs')
    return {key:dict(name=roster[key]['name'],kind=roster[key]['species'],request=request,source_id=source_id,
                     artwork=[dict(e) for e in roster[key]['artwork'] if e['style'] in STYLES])
            for key,request,source_id in rows}


@lru_cache(maxsize=1)
def requests():
    from . import spreadsheet
    return build(json.loads((BUNDLE/'spreadsheet-catalog.json').read_bytes()),spreadsheet.index())


def install(db_path):
    values=[]
    for pos,(key,row) in enumerate(sorted(requests().items(),key=lambda p:p[1]['name'].casefold()),1):
        meta=dict(display_name=row['name'],official_name=row['name'],kind=row['kind'],
                  spreadsheet_id=row['source_id'],collectible_id=permanent_id('paradise',key),
                  npc_filename=key,paradise_request=row['request'])
        values.append(('paradise',key,pos,None,json.dumps(meta,ensure_ascii=False)))
    with closing(sqlite3.connect(db_path,timeout=30)) as db, db:
        before=db.total_changes
        db.executemany('INSERT OR IGNORE INTO catalog_items(category,name,position,price,metadata) VALUES(?,?,?,?,?)',values)
        return db.total_changes-before
