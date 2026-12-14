"""Catalog categories and validated packaged JSON entries.

Only the normalized catalog shipped in bundle/catalog.json is loaded at runtime.
The retired previous-application ZIP importers are intentionally not included.
"""
from __future__ import annotations

import json
import sqlite3

from .entity_schema import LABELS as CATEGORIES, EXPANDED, CRITTERS, ICONS
from .identity import display_name, search_text
from .encoded_catalog import CatalogReader, CLASS_FIELDS, NULL_CLASS_FIELDS, FULL_JOIN

# Shared navigation order; categories keep their existing database keys.
COLLECTION_GROUPS = (
    ('Museum', ('fish', 'bugs', 'deepsea', 'fossil', 'art')),
    ('Island', ('garden', 'diy', 'gyroid', 'fencing', 'goods', 'construction', 'house_exteriors', 'materials', 'supplies')),
    ('Achievements', ('miles', 'reactions')),
    ('Memorabilia', ('music', 'photos', 'posters', 'cards')),
    ('Home', ('furniture', 'wallpaper', 'flooring', 'rugs')),
    ('Wardrobe', ('clothing',)),
    ('Characters', ('villagers','special_npcs')),
    ('Happy Home Paradise', ('paradise',)),
)

def read_open_catalog(blob: bytes) -> list[tuple]:
    """Validate normalized bundled records, returning typed source tuples."""
    if len(blob) > 5_000_000:
        raise ValueError('Catalog JSON too large')
    try:
        raw = json.loads(blob)
    except (ValueError, UnicodeDecodeError) as exc:
        raise ValueError('Invalid catalog JSON') from exc
    entries = raw.get('items') if isinstance(raw, dict) else None
    if not isinstance(entries, list) or len(entries) > 10000:
        raise ValueError('Expected an object with an items array')
    records = []
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise ValueError('Items must be objects')
        category, name = entry.get('category'), entry.get('name')
        if category not in CATEGORIES or not isinstance(name, str) or not 0 < len(name) <= 200:
            raise ValueError('Invalid category or item name')
        price, meta = entry.get('price'), entry.get('metadata', {})
        position = entry.get('position', index)
        if not isinstance(position, int) or isinstance(position, bool) or position < 0:
            raise ValueError('Invalid catalog position')
        if price is not None and (not isinstance(price, int) or isinstance(price, bool)):
            raise ValueError('Price must be an integer')
        if not isinstance(meta, dict):
            raise ValueError('Metadata must be an object')
        records.append((category, name, position, price, meta))
    return records


# Shared account-scoped joins. Search does not need collection history.
_ACCOUNT_ROWS = """FROM catalog_items c
    LEFT JOIN owned_items o ON o.user_id=?1 AND o.category=c.category AND o.name=c.name
    LEFT JOIN catalog_images i ON i.category=c.category AND i.name=c.name"""
_ACCOUNT_FIELDS = "o.name IS NOT NULL AS owned, i.name IS NOT NULL AS image"


def account_rows(db,uid,where,params=(),*,encoded=False,full=True,history=False,reader=None,order='c.position,c.name',image_path=True):
    """Shared account scan; SQL fragments are internal, values are bound."""
    fields=', i.path AS image_path' if image_path else ''
    join=''
    classification_only=encoded and not full and reader is None
    if classification_only:
        fields+=CLASS_FIELDS
        join=FULL_JOIN
    elif encoded or full:
        reader=reader if reader is not None else CatalogReader(db)
        fields+=(reader.class_fields if encoded else '')+(reader.fields if full else '')
        join=reader.join
    if history:
        fields+=', h.changed_at, COALESCE(h.legacy,0) AS legacy'
        join+=' LEFT JOIN collection_history h ON h.user_id=?1 AND h.category=c.category AND h.name=c.name'
    sql=f'SELECT c.*, {_ACCOUNT_FIELDS}{fields} {_ACCOUNT_ROWS} {join} WHERE {where} ORDER BY {order}'
    try:
        return db.execute(sql,(uid,*params))
    except sqlite3.OperationalError as exc:
        if not classification_only or str(exc) not in ('no such table: catalog_encoded_records',
                'no such column: f.classification','no such column: f.classification_stamp'):
            raise
        return db.execute(sql.replace(CLASS_FIELDS,NULL_CLASS_FIELDS).replace(FULL_JOIN,''),(uid,*params))


def collection_rows(db,uid,category,*,name=None,encoded=False,full=False,reader=None):
    predicate='c.category=?' if name is None else 'c.category=? AND c.name=?'
    params=(category,) if name is None else (category,name)
    return account_rows(db,uid,predicate,params,encoded=encoded,full=full,history=True,reader=reader)


def search_catalog(db,uid,query):
    """One account-scoped catalog scan; retain the previous stable tie order."""
    if not query:
        return
    reader=CatalogReader(db)
    categories=','.join('?' for _ in CATEGORIES)
    rank='CASE c.category '+' '.join(f'WHEN ? THEN {i}' for i in range(len(CATEGORIES)))+' END'
    rows=account_rows(db,uid,f'c.category IN ({categories})',(*CATEGORIES,*CATEGORIES),
                      reader=reader,order=rank+',c.position,c.name')
    for row in rows:
        category,name=row['category'],row['name']
        meta=reader.metadata(row)
        if query in search_text(category,name,meta):
            yield dict(name=display_name(name,meta),full_name=meta.get('full_name'),
                       category=CATEGORIES[category],owned=row['owned'],
                       catalog_key=(category,name),image=row['image'],image_path=row['image_path'],
                       is_achievement=category=='miles')
