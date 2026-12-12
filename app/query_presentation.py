"""Versioned query definitions shared by Python and browser presentation.

Public URL values and account preferences remain unchanged. The encoded
registry specifies supported operations, not arbitrary executable expressions.
"""
from functools import lru_cache
from . import entity_schema as schema, typed_codec as codec

VERSION=1
# IDs are append-only. Sort field, direction and history selection are
# independently encoded rather than inferred from the public URL token.
DISPLAY_NAME,POSITION,PRICE,HISTORY=1,2,3,4
SORTS=(
    (1,'name','Name A–Z',DISPLAY_NAME,1,None),
    (2,'catalog','Catalog order',POSITION,1,None),
    (3,'price_high','Price high–low',PRICE,-1,None),
    (4,'price_low','Price low–high',PRICE,1,None),
    (5,'collected_recent','Recently collected',HISTORY,-1,'owned'),
    (6,'collected_oldest','Oldest collected',HISTORY,1,'owned'),
    (7,'changed_recent','Recently changed',HISTORY,-1,'all'),
)
OPTIONS={
    'status':((1,'all','All items'),(2,'missing','Not collected'),(3,'owned','Collected')),
    'variation':((1,'all','All items'),(2,'missing','Missing variations'),(3,'complete','All variations collected')),
    'hemisphere':((1,'north','Northern Hemisphere'),(2,'south','Southern Hemisphere')),
    'season':((1,'all','Any'),(2,'new','New this month'),(3,'leaving','Leaving this month')),
}
# Preserve the original fuzzy collection search and exact global search.
FUZZY_MIN_LENGTH=4
FUZZY_PERCENT=78


def definitions():
    return dict(version=VERSION,browser=schema.FILTER_SCHEMA,
                facets=tuple((i,field,multi,'Obtained from' if field=='sources' else field.capitalize())
                             for i,(field,multi) in enumerate(schema.FACETS.items(),1)),
                sorts=SORTS,options=OPTIONS,search=dict(fields=schema.SEARCH_FIELDS,
                    lists=schema.SEARCH_LIST_FIELDS,aliases=tuple((category,key,value)
                         for (category,key),value in schema.GLOBAL_SEARCH_ALIASES.items()),
                    fuzzy_min_length=FUZZY_MIN_LENGTH,fuzzy_percent=FUZZY_PERCENT),
                groups=schema.KIND_GROUPS)


@lru_cache(maxsize=1)
def encoded_definitions():
    return codec.checked_payload(definitions())


def decode_definitions(payload):
    data=codec.decode(payload)
    if data!=definitions():
        raise ValueError('Query definition differs from registered schema')
    return data


# Decode once. Public query names remain stable even if their internal IDs
# are used by a future compact catalog index.
_DATA=decode_definitions(encoded_definitions())
BROWSER_SCHEMA=_DATA['browser']
FILTER_KEYS=BROWSER_SCHEMA['fields']
FACETS={field:multi for _,field,multi,_ in _DATA['facets']}
FACET_LABELS={field:label for _,field,_,label in _DATA['facets']}
SORT_RULES={row[1]:row for row in _DATA['sorts']}
HISTORY_SORTS=tuple(token for token,row in SORT_RULES.items() if row[3]==HISTORY)
SEARCH_FIELDS=_DATA['search']['fields']
SEARCH_LIST_FIELDS=_DATA['search']['lists']
GLOBAL_SEARCH_ALIASES={(cat,key):value for cat,key,value in _DATA['search']['aliases']}
SEARCH_MIN_LENGTH=_DATA['search']['fuzzy_min_length']
SEARCH_THRESHOLD=_DATA['search']['fuzzy_percent']/100
KIND_GROUPS=_DATA['groups']
FILTER_OPTIONS={field:tuple((token,label) for _,token,label in rows)
                for field,rows in _DATA['options'].items()}
FILTER_OPTIONS['sort']=tuple((token,row[2]) for token,row in SORT_RULES.items())
OPTION_VALUES={field:frozenset(token for token,_ in rows) for field,rows in FILTER_OPTIONS.items()}


def sort_rule(token):
    return SORT_RULES.get(token,SORT_RULES['name'])


def configure(env):
    env.globals.update(filter_schema=BROWSER_SCHEMA,filter_options=FILTER_OPTIONS,
                       facet_labels=FACET_LABELS)
