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
DETAILS_SHA256='f2aba8b399e70221fbd66b88c1237f6551906cb6775adecbf89c475b088e2e19'
DETAIL_COLUMNS=['Filename','Thought bubble','Song','Furniture List','Furniture Name List']


def detail_rows(bundle=BUNDLE):
    """Validate the exact workbook projection before exposing any request metadata."""
    data=json.loads((bundle/'paradise-details.json').read_bytes())
    rows=data['rows']
    digest=hashlib.sha256(json.dumps(sorted(rows),ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
    if (data['workbook_sha256']!=WORKBOOK_SHA256 or data['sheet']!='Paradise Planning'
            or data['columns']!=DETAIL_COLUMNS or digest!=DETAILS_SHA256
            or len(rows)!=413 or len({r[0] for r in rows})!=413
            or any(len(r)!=5 or not all(isinstance(v,str) and v for v in r) for r in rows)):
        raise ValueError('Paradise request details require source reconciliation')
    return rows


def build_details(keys,bundle=BUNDLE):
    details={}
    names_by_id={}
    count=0
    for key,thought,song,ids,names in detail_rows(bundle):
        ids,names=ids.split(';'),names.split(';')
        if not 1<=len(ids)<=3 or len(ids)!=len(names) or len(set(ids))!=len(ids):
            raise ValueError('Invalid Paradise furniture list: '+key)
        furniture=[]
        for internal_id,name in zip(ids,names):
            if not internal_id.isdecimal() or not name:
                raise ValueError('Invalid Paradise furniture reference: '+key)
            if names_by_id.setdefault(internal_id,name)!=name:
                raise ValueError('Conflicting Paradise furniture names: '+internal_id)
            furniture.append(dict(internal_id=internal_id,name=name))
        count+=len(furniture)
        details[key]=dict(thought=thought,song=song,furniture=furniture)
    if (set(details)!=set(keys) or count!=1159 or len(names_by_id)!=691
            or len({r['song'] for r in details.values()})!=107):
        raise ValueError('Paradise request detail coverage differs from source')
    return details


def detail_metadata(row):
    return dict(paradise_thought=row['thought'],paradise_song=row['song'],
                paradise_furniture=row['furniture'])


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
    details=build_details(keys,bundle)
    return {key:dict(name=roster[key]['name'],kind=roster[key]['species'],request=request,source_id=source_id,
                     artwork=[dict(e) for e in roster[key]['artwork'] if e['style'] in STYLES],**details[key])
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
                  npc_filename=key,paradise_request=row['request'],**detail_metadata(row))
        values.append(('paradise',key,pos,None,json.dumps(meta,ensure_ascii=False)))
    with closing(sqlite3.connect(db_path,timeout=30)) as db, db:
        before=db.total_changes
        db.executemany('INSERT OR IGNORE INTO catalog_items(category,name,position,price,metadata) VALUES(?,?,?,?,?)',values)
        inserted=db.total_changes-before
        # Enrich previously installed requests too. Do not replace their catalog
        # rows, positions, price, unrelated metadata or user-owned/history tables.
        expected=requests()
        updates=[]
        for key,raw in db.execute("SELECT name,metadata FROM catalog_items WHERE category='paradise'"):
            if key not in expected:
                continue
            meta=json.loads(raw)
            patch=detail_metadata(expected[key])
            if any(meta.get(k)!=v for k,v in patch.items()):
                meta.update(patch)
                updates.append((json.dumps(meta,ensure_ascii=False),key))
        db.executemany("UPDATE catalog_items SET metadata=? WHERE category='paradise' AND name=?",updates)
        return inserted
