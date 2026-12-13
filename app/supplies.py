"""Optional supply acquisition checklist, independent of stock and learned recipes."""
from collections import Counter
from functools import lru_cache

from . import materials
from .optional_source import BUNDLE, WORKBOOK_SHA256, load_ledger, inventory_artwork, retained_item_names, bundled_records
from .optional_catalog_write import insert_catalog_rows, catalog_rows, inventory_metadata

STYLES=materials.STYLES
SOURCE_SHA256='e50449a408bad81fcb3f488f20addc4fe6874727905f1bc33f9ea2e6a5870ce3'
GROUPS={'Food supplies':8,'Utility supplies':8,'Exchange items':6,'Wrapping supplies':20,'Phone cases':2}


def build(overlay,art,bundle=BUNDLE):
    data,rows=load_ledger(bundle,'misc-supplies.json','Other',SOURCE_SHA256,
                          'Miscellaneous supply source requires reconciliation',overlay=overlay)
    if (data['shared_fields']!={'Tag':'Etc','Shop Image':'NA'}
            or Counter(r[14] for r in rows)!=GROUPS
            or len({r[0] for r in rows})!=44 or len({r[2] for r in rows})!=44
            or len({r[1].casefold() for r in rows})!=44):
        raise ValueError('Miscellaneous supply source requires reconciliation')
    retained=retained_item_names(overlay)
    gathering=materials.build(overlay,art,bundle)
    retained.update(r['name'].casefold() for r in gathering.values())
    existing_ids={r['source_id'] for r in gathering.values()}
    result={}
    for internal,name,source_id,icon,storage,buy,sell,stack,exchange,currency,source,notes,season,version,kind in rows:
        if name.casefold() in retained or source_id in existing_ids or 'material-'+internal in gathering:
            raise ValueError('Supply overlaps an existing item: '+name)
        entries=inventory_artwork(art,icon,storage,'Missing supply source artwork: '+name)
        if bool(exchange)!=bool(currency) or currency not in ('','Bells','Nook Miles','Poki'):
            raise ValueError('Invalid exchange currency: '+name)
        result['supply-'+internal]=dict(name=name,kind=kind,source_id=source_id,
            buy=int(buy) if buy.isdecimal() else None,sell=int(sell) if sell else None,
            stack=int(stack),exchange=int(exchange) if exchange else None,currency=currency,
            source=source,notes=notes,season=season,version=version,artwork=entries)
    if len({e['asset'] for r in result.values() for e in r['artwork']})!=88:
        raise ValueError('Duplicate supply artwork identity')
    return result


@lru_cache(maxsize=1)
def items():
    return bundled_records(build)


def install(db_path,*,encoded=None):
    def metadata(key,row):
        return dict(inventory_metadata('supplies',key,row),
                    exchange_price=row['exchange'],exchange_currency=row['currency'])
    return insert_catalog_rows(db_path,catalog_rows('supplies',items(),metadata,price='buy'),encoded=encoded)
