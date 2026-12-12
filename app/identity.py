"""Permanent compatibility keys and names for the catalog.

The original category/name tuple is an opaque, immutable storage key. Never
rename it when correcting presentation. This preserves history, queued offline
changes, artwork paths and exports without rewriting any user-owned table.
"""
import hashlib
import unicodedata
from .query_presentation import SEARCH_FIELDS, SEARCH_LIST_FIELDS, GLOBAL_SEARCH_ALIASES
from .encoded_catalog import CatalogReader


def permanent_id(category, key):
    return 'acnh-' + hashlib.sha256((category+'\0'+key).encode()).hexdigest()


def normalized(value):
    return unicodedata.normalize('NFKC',value).casefold().replace('’', "'").strip()


def display_name(key, metadata):
    return metadata.get('display_name') or key


def search_names(key, metadata):
    names=[key, *(str(metadata.get(field) or '') for field in SEARCH_FIELDS)]
    for field,label in SEARCH_LIST_FIELDS:
        values=metadata.get(field)
        if isinstance(values,list):
            names.extend(str(item.get(label) or '') for item in values if isinstance(item,dict))
    return names


def search_terms(key,metadata):
    return tuple(value.casefold() for value in search_names(key,metadata))


def search_text(category,key,metadata):
    # Preserve historical joined-field substring matching, including empty
    # fields and the global-only Golden rod alias.
    return ' '.join((*search_terms(key,metadata),
                     GLOBAL_SEARCH_ALIASES.get((category,key),'').casefold()))


def alias_index(db, category):
    """Only resolve unique aliases; exact storage keys always take precedence."""
    keys, aliases = set(), {}
    reader=CatalogReader(db)
    rows=db.execute(f'SELECT c.*{reader.fields} FROM catalog_items c{reader.join} WHERE c.category=?',(category,))
    for row in reader.rows(rows):
        key=row['name']
        keys.add(key)
        meta=reader.metadata(row)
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
