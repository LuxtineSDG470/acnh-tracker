"""Permanent compatibility keys and names for the catalog.

The original category/name tuple is an opaque, immutable storage key. Never
rename it when correcting presentation. This preserves history, queued offline
changes, artwork paths and exports without rewriting any user-owned table.
"""
import hashlib
import json
import unicodedata


def permanent_id(category, key):
    return 'acnh-' + hashlib.sha256((category+'\0'+key).encode()).hexdigest()


def normalized(value):
    return unicodedata.normalize('NFKC',value).casefold().replace('’', "'").strip()


def display_name(key, metadata):
    return metadata.get('display_name') or key


def search_names(key, metadata):
    names=[key, *[str(metadata.get(field) or '') for field in
                   ('official_name','display_name','full_name','artist','real_name','artist_credit','paradise_request',
                    'paradise_thought','paradise_song')]]
    furniture=metadata.get('paradise_furniture')
    if isinstance(furniture,list):
        names.extend(str(item.get('name') or '') for item in furniture if isinstance(item,dict))
    return names


def alias_index(db, category):
    """Only resolve unique aliases; exact storage keys always take precedence."""
    keys, aliases = set(), {}
    for key, raw in db.execute('SELECT name,metadata FROM catalog_items WHERE category=?',(category,)):
        keys.add(key)
        meta=json.loads(raw)
        for name in (key,meta.get('official_name'),meta.get('display_name'),meta.get('collectible_id')):
            if not name: continue
            token=normalized(name)
            if token in aliases and aliases[token]!=key:
                aliases[token]=None
            else:
                aliases[token]=key
    return keys,aliases


def resolve(db, category, name, index=None):
    if category=='reward': return name
    if index is None:
        if db.execute('SELECT 1 FROM catalog_items WHERE category=? AND name=?',(category,name)).fetchone(): return name
        index=alias_index(db,category)
    keys,aliases=index
    return name if name in keys else aliases.get(normalized(name))


def fossil_progress(items):
    groups={}
    for item in items:
        group=item['meta'].get('fossil_group')
        if group:
            tally=groups.setdefault(group,{'name':group,'total':0,'owned':0})
            tally['total']+=1; tally['owned']+=bool(item['owned'])
    return sorted(groups.values(),key=lambda g:g['name'].casefold())
