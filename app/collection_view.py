"""Collection filtering and catalog grouping, independent of Flask routes."""
from difflib import SequenceMatcher

from . import variations
from .collection_history import HISTORY_SORTS, history_sort
from .identity import display_name, search_terms
from .entity_schema import KIND_GROUPS, FACETS, FILTER_KEYS
from .display import item_availability_mask, matches_season, indexed_subtype

FACET_FIELDS=tuple(FACETS)


def facet_values(item,field):
    value=item['meta'].get(field)
    if FACETS.get(field,False) and isinstance(value,list):
        return [v for v in value if isinstance(v,str) and v]
    return [value] if isinstance(value,str) and value else []


def facets_and_selection(items,args):
    """Collect options and matching row bits in the same traversal.

    Bits are local row positions, never stored IDs. Choices within one facet
    are ORed; different facets are ANDed. Ignore unavailable request values.
    """
    facets={}; selected={}; eligible=None
    for field in FACET_FIELDS:
        requested=list(dict.fromkeys(args.getlist(field)[:30]))
        wanted=set(requested)
        options=set(); hits=0
        for i,item in enumerate(items):
            values=facet_values(item,field)
            options.update(values)
            if wanted and wanted.intersection(values):
                hits |= 1<<i
        facets[field]=sorted(options,key=str.casefold)
        selected[field]=[value for value in requested if value in options]
        if selected[field]:
            eligible=hits if eligible is None else eligible&hits
    return facets,selected,eligible


def facet_candidates(items,mask):
    if mask is None:
        yield from items
    else:
        while mask:
            bit=mask&-mask
            yield items[bit.bit_length()-1]
            mask ^= bit


def matches_query(item,q):
    if not q:
        return True
    clean=[value for value in search_terms(item['name'],item['meta']) if value]
    if any(q in value for value in clean):
        return True
    return len(q)>=4 and any(SequenceMatcher(None,q,value).ratio()>=.78
                            for value in clean+[word for value in clean for word in value.split()])


def filter_items(items, *, q,status,facet_mask=None,month,season,hemi,variant_progress,variant_filter):
    """Evaluate inexpensive filters before fuzzy title/metadata matching."""
    selected_month=None if month=='all' else int(month)
    def include(item):
        if status=='missing' and item['owned'] or status=='owned' and not item['owned']:
            return False
        if not variations.matches(variant_progress.get(item['name']),variant_filter):
            return False
        mask=item_availability_mask(item,hemi) if selected_month is not None else None
        if not matches_season(mask,selected_month,season):
            return False
        return matches_query(item,q)
    return [item for item in facet_candidates(items,facet_mask) if include(item)]


def sort_items(items,order):
    if order in HISTORY_SORTS:
        items=[item for item in items if item['changed_at'] is not None or item['owned']]
        history_sort(items,order)
    elif order=='price_high': items.sort(key=lambda i:(-(i['price'] or 0),i['name'].casefold()))
    elif order=='price_low': items.sort(key=lambda i:((i['price'] or 0),i['name'].casefold()))
    elif order=='catalog': items.sort(key=lambda i:(i['position'],i['name'].casefold()))
    else: items.sort(key=lambda i:display_name(i['name'],i['meta']).casefold())
    return items


def page_limit(args,total):
    if args.get('view')=='all':
        return total
    try:
        limit=int(args.get('limit','60'))
    except (ValueError,OverflowError):
        limit=60
    return max(60,min(limit,2000))


def kind_groups(category,items):
    """Preserve configured group order and the order of already filtered cards."""
    definitions=KIND_GROUPS.get(category,())
    buckets={kind:[] for kind,_ in definitions}
    for item in items:
        kind=indexed_subtype(category,item['meta'],item.get('entity_payload')) or item['meta'].get('kind')
        if isinstance(kind,str) and kind in buckets:
            buckets[kind].append(item)
    return [(title,buckets[kind]) for kind,title in definitions if buckets[kind]]
