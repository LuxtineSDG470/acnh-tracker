"""Catalog categories and validated packaged JSON entries.

Only the normalized catalog shipped in bundle/catalog.json is loaded at runtime.
The retired previous-application ZIP importers are intentionally not included.
"""
from __future__ import annotations

import json

CATEGORIES = {
    'fish': 'Fish', 'bugs': 'Bugs', 'deepsea': 'Sea Creatures',
    'fossil': 'Fossils', 'art': 'Art', 'diy': 'DIY Recipes', 'garden': 'Gardening',
    'gyroid': 'Gyroids', 'music': 'Music', 'miles': 'Nook Miles',
    'reactions':'Reactions','photos':'Photos','posters':'Posters','wallpaper':'Wallpaper',
    'flooring':'Flooring','rugs':'Rugs','fencing':'Fencing','cards':'Message cards',
    'furniture':'Furniture','clothing':'Clothing','goods':'Tools & goods',
    'villagers':'Villagers', 'construction':'Bridges & inclines', 'special_npcs':'Special NPCs', 'house_exteriors':'House exteriors', 'materials':'Gathering & materials', 'paradise':'Happy Home Paradise', 'supplies':'Miscellaneous supplies',
}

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

EXPANDED = frozenset(('reactions','photos','posters','wallpaper','flooring','rugs','fencing','cards','furniture','clothing','goods','villagers','construction','special_npcs','house_exteriors','materials','paradise','supplies'))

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


def collection_rows(db, uid, category):
    """Fetch catalog rows, account checkmarks and artwork in one snapshot."""
    return db.execute("""SELECT c.*, o.name IS NOT NULL AS owned, i.name IS NOT NULL AS image, i.path AS image_path, h.changed_at, COALESCE(h.legacy,0) AS legacy
        FROM catalog_items c
        LEFT JOIN owned_items o ON o.user_id=? AND o.category=c.category AND o.name=c.name
        LEFT JOIN catalog_images i ON i.category=c.category AND i.name=c.name
        LEFT JOIN collection_history h ON h.user_id=? AND h.category=c.category AND h.name=c.name
        WHERE c.category=? ORDER BY c.position,c.name""", (uid, uid, category))
