"""Catalog categories and validated packaged JSON entries.

Only the normalized catalog shipped in bundle/catalog.json is loaded at runtime.
The retired previous-application ZIP importers are intentionally not included.
"""
from __future__ import annotations

import json

from .entity_schema import LABELS as CATEGORIES, EXPANDED, CRITTERS, ICONS
from .identity import display_name, search_text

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
    """Validate normalized bundled records, returning SQLite insert tuples."""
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
        records.append((category, name, position, price, json.dumps(meta, ensure_ascii=False)))
    return records


# Shared account-scoped joins. Search does not need collection history.
_ACCOUNT_ROWS = """FROM catalog_items c
    LEFT JOIN owned_items o ON o.user_id=? AND o.category=c.category AND o.name=c.name
    LEFT JOIN catalog_images i ON i.category=c.category AND i.name=c.name"""
_ACCOUNT_FIELDS = "o.name IS NOT NULL AS owned, i.name IS NOT NULL AS image, i.path AS image_path"


def collection_rows(db, uid, category, *, name=None, encoded=False, full=False):
    """Fetch catalog, checkmarks and artwork; optionally use the exact item key."""
    predicate='c.category=?' if name is None else 'c.category=? AND c.name=?'
    params=(uid,uid,category) if name is None else (uid,uid,category,name)
    fields=', e.payload AS entity_payload, e.source_stamp AS entity_stamp' if encoded else ''
    join='LEFT JOIN catalog_entity_index e ON e.category=c.category AND e.name=c.name' if encoded else ''
    if full:
        fields+=', f.payload AS full_payload, f.source_stamp AS full_stamp'
        join+=' LEFT JOIN catalog_encoded_records f ON f.category=c.category AND f.name=c.name'
    return db.execute(f"""SELECT c.*, {_ACCOUNT_FIELDS}, h.changed_at, COALESCE(h.legacy,0) AS legacy{fields}
        {_ACCOUNT_ROWS}
        LEFT JOIN collection_history h ON h.user_id=? AND h.category=c.category AND h.name=c.name
        {join} WHERE {predicate} ORDER BY c.position,c.name""", params)


def search_catalog(db,uid,query):
    """One account-scoped catalog scan; retain the previous stable tie order."""
    if not query:
        return
    categories=', '.join(f'(?,{rank})' for rank in range(len(CATEGORIES)))
    rows=db.execute(f"""WITH categories(category,rank) AS (VALUES {categories})
        SELECT c.category,c.name,c.metadata,{_ACCOUNT_FIELDS}
        {_ACCOUNT_ROWS}
        JOIN categories ON categories.category=c.category
        ORDER BY categories.rank,c.position,c.name""", (*CATEGORIES,uid))
    for row in rows:
        category,name=row['category'],row['name']
        meta=json.loads(row['metadata'])
        if query in search_text(category,name,meta):
            yield dict(name=display_name(name,meta),full_name=meta.get('full_name'),
                       category=CATEGORIES[category],owned=row['owned'],
                       catalog_key=(category,name),image=row['image'],image_path=row['image_path'],
                       is_achievement=category=='miles')
