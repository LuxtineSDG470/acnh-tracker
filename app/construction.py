"""Source-verified island construction designs, separate from placed structures."""
from collections import Counter
from functools import lru_cache
from .optional_source import BUNDLE, WORKBOOK_SHA256, load_ledger, artwork_asset, bundled_records
from .optional_catalog_write import insert_catalog_rows, catalog_rows, named_source

SOURCE_SHA256='27b685016edd5fd6a6c39493b032a10c345d0eb6cd1668fcd421eb8e785042f1'
STYLES=('item',)


def build(overlay,art,bundle=BUNDLE):
    data,rows=load_ledger(bundle,'construction-projects.json','Construction',SOURCE_SHA256,
                          'Construction project source requires reconciliation',overlay=overlay)
    if (data['shared_fields']!={'Source':'Resident Services Upgrade','Version Added':'1.0.0'}
            or Counter(r[2] for r in rows)!={'Bridge':8,'Incline':8}
            or len({r[0] for r in rows})!=16 or len({r[4] for r in rows})!=16):
        raise ValueError('Construction project source requires reconciliation')
    result={}
    for key,name,kind,price,source_id,url in rows:
        asset=artwork_asset(art,url,'Missing construction source artwork: '+key)
        result[key]=dict(name=name,kind=kind,price=price,source_id=source_id,
                         artwork=[dict(style='item',asset=asset)])
    if len({r['artwork'][0]['asset'] for r in result.values()})!=16:
        raise ValueError('Duplicate construction source artwork')
    return result


@lru_cache(maxsize=1)
def projects():
    return bundled_records(build)


def install(db_path,*,encoded=None):
    def metadata(key,row):
        return dict(named_source('construction',key,row),
                    sources=['Resident Services Upgrade'],game_version='1.0.0')
    return insert_catalog_rows(db_path,catalog_rows('construction',projects(),metadata,price='price',order=None),encoded=encoded)
