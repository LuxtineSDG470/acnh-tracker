"""Optional house customization checklist; stable source filenames, not display names."""
from collections import Counter
from functools import lru_cache
import json

from .identity import permanent_id
from .optional_source import BUNDLE, WORKBOOK_SHA256, load_ledger, artwork_asset
from .optional_catalog_write import insert_catalog_rows

SOURCE_SHA256='268fc102b3dbe0fcc12741c00f27e6cb05ed8194ac39682a1f550d9ab7e9c1c4'
EXPECTED={'Mailbox':33,'Roof':32,'Door':123,'Siding':214}
# Append new groups without shifting previously installed catalog positions.
GROUP_ORDER={'Mailbox':0,'Roof':1,'Door':2,'Siding':3}
STYLES=('item',)


def build(overlay,art,bundle=BUNDLE):
    data,rows=load_ledger(bundle,'house-exteriors.json','Construction',SOURCE_SHA256,
                          'House exterior source requires reconciliation',overlay=overlay)
    if (Counter(r[2] for r in rows)!=EXPECTED
            or len({r[0] for r in rows})!=len(rows)
            or len({r[6] for r in rows})!=len(rows)):
        raise ValueError('House exterior source requires reconciliation')
    result={}
    for key,name,kind,price,unlock,version,source_id,url in rows:
        asset=artwork_asset(art,url,'Missing house exterior source artwork: '+key)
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
    return insert_catalog_rows(db_path, values)
