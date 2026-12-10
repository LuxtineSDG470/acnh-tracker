"""Optional gathering checklist; material acquisition, not stock quantities."""
from collections import Counter
from functools import lru_cache
import json

from .identity import permanent_id
from .optional_source import BUNDLE, WORKBOOK_SHA256, load_ledger, inventory_artwork, retained_item_names, HOST
from .optional_catalog_write import insert_catalog_rows

SOURCE_SHA256='0fff586844e46fb35cc0e755c749f348cf17aea18e0c57909458bed1d1283856'
STYLES=('inventory','storage')


def build(overlay,art,bundle=BUNDLE):
    data,rows=load_ledger(bundle,'gathering-materials.json','Other',SOURCE_SHA256,
                          'Gathering source requires reconciliation',overlay=overlay)
    if (data['shared_fields']!={'Buy':'NFS','Shop Image':'NA'}
            or Counter(r[11] for r in rows)!={'Etc':59,'Plants':5}
            or len({r[0] for r in rows})!=64 or len({r[2] for r in rows})!=64
            or len({r[1].casefold() for r in rows})!=64):
        raise ValueError('Gathering source requires reconciliation')
    # A recipe describes a different accomplishment. Reject any other item overlap.
    retained=retained_item_names(overlay)
    result={}
    for source_id,name,internal,icon,storage,sell,stack,source,notes,season,version,tag in rows:
        if name.casefold() in retained:
            raise ValueError('Gathering name overlaps a retained item: '+name)
        entries=inventory_artwork(art,icon,storage,'Missing gathering source artwork: '+name)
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
    return insert_catalog_rows(db_path, values)
