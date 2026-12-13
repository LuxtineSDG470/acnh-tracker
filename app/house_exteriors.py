"""Optional house customization checklist; stable source filenames, not display names."""
from collections import Counter
from functools import lru_cache
from .optional_source import BUNDLE, WORKBOOK_SHA256, load_ledger, artwork_asset, bundled_records
from .optional_catalog_write import insert_catalog_rows, catalog_rows, named_source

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
    return bundled_records(build)


def install(db_path,*,encoded=None):
    records=designs()
    name_counts=Counter(row['name'] for row in records.values())
    def metadata(key,row):
        meta=dict(named_source('house_exteriors',key,row),sources=[row['unlock']],game_version=row['version'])
        if name_counts[row['name']]>1:
            meta['design_reference']=key.removeprefix('HouseWall')
        return meta
    order=lambda p:(GROUP_ORDER[p[1]['kind']],p[1]['name'].casefold(),p[0])
    return insert_catalog_rows(db_path,catalog_rows('house_exteriors',records,metadata,price='price',order=order),encoded=encoded)
