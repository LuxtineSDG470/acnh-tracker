"""Optional Special NPC meeting checklist, with exact workbook lineage."""
from collections import defaultdict
from contextlib import closing
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import sqlite3

from .identity import permanent_id
from .visitors import DAISY, KK, WEEKDAY, OTHER, CELESTE, DAILY

BUNDLE=Path(__file__).resolve().parent.parent/'bundle'
WORKBOOK_SHA256='d9d318c128d7c63b2798ee7a0cb06ddc89e750e2ee4d7bf90133f57be051c8a0'
SOURCE_SHA256='bcfef4d91278c4564f6dc03394cd123abeef48217359a5a88ce9e4258cb120f6'
STYLES=('icon','portrait')
HOST='https://nh-cdn.catalogue.ac/'
# Only reuse existing visitor reference notes; never infer actual attendance.
VISITORS={r['name']:r for r in [DAISY,KK,*WEEKDAY,*OTHER,CELESTE,*DAILY]}
VISITORS.update({'K.K.':KK,"Kapp'n":DAILY[0],'Resetti':next(r for r in OTHER if r['key']=='resetti')})


def build(overlay,art,bundle=BUNDLE):
    data=json.loads((bundle/'special-npcs.json').read_bytes())
    rows=data['rows']
    digest=hashlib.sha256(json.dumps(sorted(rows,key=lambda r:r[1]),ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
    if (data['workbook_sha256']!=WORKBOOK_SHA256 or overlay.get('workbook_sha256')!=WORKBOOK_SHA256
            or data['sheet']!='Special NPCs' or digest!=SOURCE_SHA256 or len(rows)!=74
            or len({r[1] for r in rows})!=74 or len({r[2] for r in rows})!=74):
        raise ValueError('Special NPC source requires reconciliation')
    groups=defaultdict(list)
    all_assets=set()
    for name,key,source_id,version,birthday,hobby,icon,portrait in rows:
        entries=[]
        for style,folder,stem in [('icon','NpcIcon',icon),('portrait','NpcBromide',portrait)]:
            if not stem:
                continue
            url=HOST+folder+'/'+stem+'.png'
            asset=hashlib.sha256(url.encode()).hexdigest()
            if art['urls'].get(asset)!=url:
                raise ValueError('Missing Special NPC source artwork: '+key)
            all_assets.add(asset)
            # Shared portrait is preserved in source ledger, not used as Tommy's preview.
            if key=='rct' and style=='portrait':
                continue
            entries.append(dict(style=style,asset=asset,variant=key))
        groups[name].append(dict(key=key,source_id=source_id,version=version,
                                 birthday=birthday,hobby=hobby,artwork=entries))
    if len(groups)!=65 or len(all_assets)!=131:
        raise ValueError('Special NPC name or artwork coverage differs')
    result={}
    for name,appearances in groups.items():
        appearances.sort(key=lambda r:r['key'])
        # The pinned source's first NPC ID is the permanent key; new sources require reconciliation.
        key=appearances[0]['key']
        versions=sorted({a['version'] for a in appearances if a['version']!='NA'},
                        key=lambda v:tuple(map(int,v.split('.'))))
        birthdays=sorted({a['birthday'] for a in appearances if a['birthday'] not in ('NA','0/0','')})
        hobbies=sorted({a['hobby'] for a in appearances if a['hobby'] not in ('NA','')})
        artwork=[e for a in appearances for e in a['artwork']]
        if not artwork:
            raise ValueError('Special NPC has no usable artwork: '+key)
        result[key]=dict(name=name,appearances=appearances,artwork=artwork,
                         versions=versions,birthdays=birthdays,hobbies=hobbies,
                         visitor=VISITORS.get(name))
    return result


@lru_cache(maxsize=1)
def roster():
    from . import spreadsheet
    return build(json.loads((BUNDLE/'spreadsheet-catalog.json').read_bytes()),spreadsheet.index())


def install(db_path):
    values=[]
    for pos,(key,row) in enumerate(sorted(roster().items(),key=lambda p:p[1]['name'].casefold()),1):
        meta=dict(display_name=row['name'],official_name=row['name'],
                  kind='Version recorded' if row['versions'] else 'Version not recorded',
                  collectible_id=permanent_id('special_npcs',key),
                  npc_source_ids=[a['source_id'] for a in row['appearances']],
                  npc_appearance_ids=[a['key'] for a in row['appearances']],
                  npc_versions=row['versions'],npc_birthdays=row['birthdays'],npc_hobbies=row['hobbies'])
        if row['visitor']:
            meta['npc_visitor_note']=row['visitor']['description']
            meta['npc_visit_hours']=row['visitor']['visit_hours']
        values.append(('special_npcs',key,pos,None,json.dumps(meta,ensure_ascii=False)))
    with closing(sqlite3.connect(db_path,timeout=30)) as db, db:
        before=db.total_changes
        db.executemany('INSERT OR IGNORE INTO catalog_items(category,name,position,price,metadata) VALUES(?,?,?,?,?)',values)
        return db.total_changes-before
