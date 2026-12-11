"""Collection filtering and catalog grouping, independent of Flask routes."""
from difflib import SequenceMatcher

from . import variations
from .collection_history import HISTORY_SORTS, history_sort
from .identity import display_name, search_names

FACET_FIELDS=('location','rarity','size','movement','type','kind','sources')
FILTER_KEYS=('q','month','status','season','sort','hemisphere','variation',*FACET_FIELDS)
KIND_GROUPS={
    'supplies':tuple((name,name) for name in ('Food supplies','Utility supplies','Exchange items','Wrapping supplies','Phone cases')),
    'materials':tuple((name,name) for name in ('Other materials','Seasonal materials','Mushrooms')),
    'house_exteriors':(('Mailbox','Mailboxes'),('Roof','Roofs'),('Door','Doors'),('Siding','Siding')),
    'construction':(('Bridge','Bridges'),('Incline','Inclines')),
    'garden':tuple((name,name) for name in ('Flowers','Shrubs','Fruit trees','Other trees','Crops','Other vegetation')),
}


def facet_values(item,field):
    value=item['meta'].get(field)
    if field=='sources' and isinstance(value,list):
        return [v for v in value if isinstance(v,str) and v]
    return [value] if isinstance(value,str) and value else []


def facets_and_selection(items,args):
    facets={key:sorted({v for item in items for v in facet_values(item,key)},key=str.casefold)
            for key in FACET_FIELDS}
    selected={key:[v for v in dict.fromkeys(args.getlist(key)[:30]) if v in choices]
              for key,choices in facets.items()}
    return facets,selected


def matches_query(item,q):
    if not q:
        return True
    clean=[value.casefold() for value in search_names(item['name'],item['meta']) if value]
    if any(q in value for value in clean):
        return True
    return len(q)>=4 and any(SequenceMatcher(None,q,value).ratio()>=.78
                            for value in clean+[word for value in clean for word in value.split()])


def filter_items(items, *, q,status,selected,month,season,hemi,variant_progress,variant_filter):
    """Evaluate inexpensive filters before fuzzy title/metadata matching."""
    active_facets={field:set(chosen) for field,chosen in selected.items() if chosen}
    def include(item):
        if status=='missing' and item['owned'] or status=='owned' and not item['owned']:
            return False
        if not variations.matches(variant_progress.get(item['name']),variant_filter):
            return False
        if any(not chosen.intersection(facet_values(item,field)) for field,chosen in active_facets.items()):
            return False
        m=item['meta']
        months=m.get('months',{}).get(hemi) if isinstance(m.get('months'),dict) else None
        if month!='all' and isinstance(months,str) and len(months)==12:
            n=int(month)-1
            if months[n]!='1': return False
            if season=='new' and months[(n-1)%12]=='1': return False
            if season=='leaving' and months[(n+1)%12]=='1': return False
        elif season in ('new','leaving'):
            return False
        return matches_query(item,q)
    return [item for item in items if include(item)]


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
        kind=item['meta'].get('kind')
        if isinstance(kind,str) and kind in buckets:
            buckets[kind].append(item)
    return [(title,buckets[kind]) for kind,title in definitions if buckets[kind]]
