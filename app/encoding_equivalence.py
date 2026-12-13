"""Read-only release gate for full-value catalog migration readiness.

Exercise decoded metadata through the real display, query and card functions,
with identical deterministic account and artwork context on both paths.
This is not a live migration or a comparison of different application releases.
"""
from collections import defaultdict, Counter
from datetime import datetime
import hashlib
import json
from pathlib import Path
from urllib.parse import urlencode

from jinja2 import Environment, FileSystemLoader, select_autoescape
from werkzeug.datastructures import MultiDict

from . import typed_codec as codec, query_presentation as queries
from .collection_view import facets_and_selection, facet_values, filter_items, sort_items, kind_groups
from .display import configure_presentation, display_metadata, prepare_card_availability
from .entity_schema import CRITTERS
from .identity import permanent_id, search_terms, search_text
from .encoded_catalog import (catalog_values, source_record, verified_record, stored_rows,
    dictionary_manifest, load_dictionary)
from .entity_index import source_matches

MOMENT=datetime(2026,6,15,12,0)


def card_renderer():
    env=Environment(loader=FileSystemLoader(str(Path(__file__).parent/'templates')),
                    autoescape=select_autoescape(('html',)))
    configure_presentation(env)
    env.globals['url_for']=lambda endpoint,**kwargs: '/'+endpoint+'?'+urlencode(kwargs)
    return env.get_template('_item_card.html').module.item_card


def display_item(record, context):
    return {**context,'category':record['category'],'name':record['name'],
            'position':record['position'],'price':record['price'],
            'meta':display_metadata(record['category'],record['metadata'])}


def audit_equivalence(db,artwork,optional,registry,*,render=True,persisted=False):
    """Verify all catalog records without writing any table or files.

    Ownership/history/variation states are synthetic, deterministic test
    inputs. Artwork references are source mappings, not file availability.
    """
    if persisted:
        manifest,_=dictionary_manifest(db)
        dictionary=load_dictionary(db)
        if dictionary is None:
            raise ValueError('Stored encoded dictionary is unavailable')
        if db.execute('SELECT COUNT(*) FROM catalog_encoded_records').fetchone()[0]!=db.execute('SELECT COUNT(*) FROM catalog_items').fetchone()[0]:
            raise ValueError('Stored encoded record count differs')
        def records():
            for category,name,position,price,raw,payload,stamp in stored_rows(db):
                if not source_matches(raw,payload,stamp):
                    raise ValueError('Stored encoded source binding differs: '+category+'/'+name)
                yield source_record(category,name,position,price,raw,payload,stamp,dictionary),raw if isinstance(raw,bytes) else payload
    else:
        initial=codec.build_dictionary(catalog_values(db))
        manifest=codec.checked_payload(initial.manifest())
        dictionary=codec.Dictionary.from_manifest(codec.decode(manifest))
        def records():
            for value in catalog_values(db):
                yield value,codec.encode(value,dictionary)
    original_images={(category,name) for category,name in db.execute('SELECT category,name FROM catalog_images')}
    legacy=defaultdict(list)
    decoded=defaultdict(list)
    progress=defaultdict(dict)
    counts=Counter()
    digest=hashlib.sha256()
    macro=card_renderer() if render else None

    def equal(before,after,label):
        if before!=after:
            raise ValueError('Encoded catalog behavior differs: '+label)

    for index,(value,payload) in enumerate(records()):
        category,name=value['category'],value['name']
        label=category+'/'+name
        literal=codec.checked_payload(value)
        restored=verified_record(value,payload,dictionary)
        counts['rows']+=1
        counts['literal_bytes']+=len(literal)
        counts['dictionary_record_bytes']+=len(payload)
        digest.update(len(payload).to_bytes(4,'big'))
        digest.update(payload)
        equal(permanent_id(category,name),permanent_id(restored['category'],restored['name']),label+' identity')
        equal(search_terms(name,value['metadata']),search_terms(name,restored['metadata']),label+' search terms')
        equal(search_text(category,name,value['metadata']),search_text(category,name,restored['metadata']),label+' global search text')
        counts['search_projections']+=1
        entries=(optional[category][name]['artwork'] if category in optional else
                 artwork['items'].get(category,{}).get(name,[]))
        total=sum(row[2] is not None for row in registry.get(category,{}).get(name,()))
        variant_state=dict(owned=total if index%3==0 else 0,total=total) if total else None
        if variant_state:
            progress[category][name]=variant_state
        context=dict(owned=index%2==0,changed_at=index+1 if index%3 else None,
                     image=bool(entries or (category,name) in original_images),
                     artwork_variants=entries,variation_progress=variant_state,
                     history_label='Synthetic history' if index%3 else '')
        a,b=(display_item(record,context) for record in (value,restored))
        equal(a,b,label+' display')
        for field in queries.FACETS:
            equal(facet_values(a,field),facet_values(b,field),label+' facet '+field)
            counts['facet_projections']+=1
        legacy[category].append(a)
        decoded[category].append(b)
        if macro:
            # Alternate hemisphere per row; both list and detail use the
            # current universal component dispatcher with the same context.
            hemi='north' if index%2==0 else 'south'
            for item in (a,b):
                prepare_card_availability(item,category,hemi,MOMENT,MOMENT.month)
            for detail in (False,True):
                equal(str(macro(a,category,'audit-csrf',hemi,detail)),
                      str(macro(b,category,'audit-csrf',hemi,detail)),
                      label+(' detail card' if detail else ' list card'))
                counts['card_comparisons']+=1

    for category,items in legacy.items():
        other=decoded[category]
        def names(rows):
            return tuple(row['name'] for row in rows)
        for order in queries.SORT_RULES:
            equal(names(sort_items(list(items),order)),names(sort_items(list(other),order)),
                  category+' sort '+order)
            counts['sort_comparisons']+=1
        equal(kind_groups(category,items),kind_groups(category,other),category+' groups')
        facets,_,_=facets_and_selection(items,MultiDict())
        selections=[MultiDict(),MultiDict([(field,values[0]) for field,values in facets.items() if values])]
        selections.extend(MultiDict([(field,value) for value in values[:2]]) for field,values in facets.items() if values)
        for selection in selections:
            equal(facets_and_selection(items,selection),facets_and_selection(other,selection),category+' facet selection')
            counts['facet_selection_comparisons']+=1
        def compare_filter(**changes):
            params=dict(q='',status='all',month='all',season='all',hemi='north',
                        variant_progress=progress[category],variant_filter='all')
            params.update(changes)
            equal(names(filter_items(items,**params)),names(filter_items(other,**params)),category+' filters '+str(changes))
            counts['filter_comparisons']+=1
        for status in queries.OPTION_VALUES['status']:
            compare_filter(status=status)
        for mode in queries.OPTION_VALUES['variation']:
            compare_filter(variant_filter=mode)
        # Limit fuzzy matching to a deterministic query per category.
        compare_filter(q=items[0]['name'].casefold()[:12])
        for selection in selections[1:]:
            mask=facets_and_selection(items,selection)[2]
            compare_filter(facet_mask=mask)
        if category in CRITTERS:
            for hemi in ('north','south'):
                for month in range(1,13):
                    for season in queries.OPTION_VALUES['season']:
                        compare_filter(month=str(month),hemi=hemi,season=season)

    return dict(counts,fields=len(dictionary.fields),strings=len(dictionary.strings),
                manifest_bytes=len(manifest),categories=len(legacy),sha256=digest.hexdigest(),
                live_migration=False,synthetic_account_state=True,persisted_records=persisted)
