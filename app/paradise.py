"""Optional Happy Home Paradise vacation-home requests, not villager meeting status."""
from contextlib import closing
from functools import lru_cache
import hashlib
import json
import sqlite3

from . import villagers
from .optional_source import BUNDLE, WORKBOOK_SHA256, load_ledger, bundled_records
from .optional_catalog_write import catalog_rows, named_source, insert_rows
from .encoded_catalog import CatalogReader

SOURCE_SHA256='8b448c2aeb67a5d89960072861d4074c280606dbc17d8abd373de1e965b2c5a4'
ROSTER_SHA256='452817e75c2f5419876bc50439df35a908c38269b6c9f601e6dec96700bc339f'
EXCLUDED={'squ19':'Cece','squ20':'Viché','der12':'Mineru','brd20':'Tulin'}
STYLES=('icon','portrait')
DETAILS_SHA256='f2aba8b399e70221fbd66b88c1237f6551906cb6775adecbf89c475b088e2e19'
DETAIL_COLUMNS=['Filename','Thought bubble','Song','Furniture List','Furniture Name List']


def detail_rows(bundle=BUNDLE):
    """Validate the exact workbook projection before exposing any request metadata."""
    data,rows=load_ledger(bundle,'paradise-details.json','Paradise Planning',DETAILS_SHA256,
                          'Paradise request details require source reconciliation')
    if (data['columns']!=DETAIL_COLUMNS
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
    data,rows=load_ledger(bundle,'paradise-requests.json','Paradise Planning',SOURCE_SHA256,
                          'Paradise Planning source requires reconciliation',overlay=overlay)
    if (data['columns']!=['Filename','Request','Unique Entry ID']
            or len(rows)!=413 or len({r[0] for r in rows})!=413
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
    return bundled_records(build)


def install(db_path,*,encoded=None):
    def metadata(key,row):
        return dict(named_source('paradise',key,row),npc_filename=key,
                    paradise_request=row['request'],**detail_metadata(row))
    with closing(sqlite3.connect(db_path,timeout=30)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        inserted=insert_rows(db,catalog_rows('paradise',requests(),metadata),encoded=encoded)
        # Enrich previously installed requests too. Do not replace their catalog
        # rows, positions, price, unrelated metadata or user-owned/history tables.
        expected=requests()
        reader=CatalogReader(db)
        for row in list(reader.select(db,"WHERE c.category='paradise'")):
            key=row['name']
            if key not in expected:
                continue
            meta=reader.metadata(row)
            patch=detail_metadata(expected[key])
            if any(meta.get(k)!=v for k,v in patch.items()):
                meta.update(patch)
                reader.replace(db,row,meta,row['price'])
        return inserted
