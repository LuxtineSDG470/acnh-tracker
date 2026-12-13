"""Lossless, typed relationships for the retained game catalog.

References are independent of classification codes and account ownership.
Unmatched or ambiguous name-based relationships retain their original evidence
and candidate references; they never create new collectibles.
"""
from collections import Counter, defaultdict
import json
from .encoded_catalog import catalog_values, has_binary_metadata
import hashlib

from . import typed_codec as codec
from .identity import permanent_id, normalized
from .variations import variant_id
from . import variation_identity
from .entity_schema import CATEGORIES
from .events import INFO, recipe_matches, catalog_event_matches
from .journal import REWARD_GROUPS, reward_identity

# Append-only relationship codes. Associations are not necessarily rewards.
SOURCE_OF, VARIATION_OF, SOURCE_APPEARANCE, INGREDIENT, RECIPE_OUTPUT = range(1,6)
PARADISE_CHARACTER, REQUEST_FURNITURE, REQUEST_MUSIC, EVENT_REWARD, EVENT_ASSOCIATION = range(6,11)
SET_MEMBER, SERIES_MEMBER, EVENT_RECIPE = range(11,14)
RELATIONS=dict(enumerate((
    'source_of','variation_of','source_appearance','ingredient','recipe_output',
    'paradise_character','request_furniture','request_music','event_reward',
    'event_association','set_member','series_member','event_recipe'),1))
PHYSICAL=frozenset(('furniture','clothing','goods','supplies','materials','garden',
                    'fish','bugs','deepsea','fossil','art','gyroid','photos',
                    'posters','wallpaper','flooring','rugs','fencing','music','cards'))
OPTIONAL_SOURCE=frozenset(('construction','house_exteriors','materials','supplies','paradise'))


def collectible(category,name):
    return codec.EntityRef(1,permanent_id(category,name))


def variation(category,name,anchor):
    return codec.EntityRef(2,variant_id(category,name,anchor))


def source(identity):
    return codec.EntityRef(3,identity)


def event(key):
    return codec.EntityRef(4,key)


def graph(db, registry=None):
    """Project explicit source/variation links and conservative associations."""
    registry=variation_identity.registry() if registry is None else registry
    if has_binary_metadata(db):
        records=dict(sorted(((value['category'],value['name']),value['metadata'])
                            for value in catalog_values(db) if value['category'] in CATEGORIES))
    else:
        records={(category,name):json.loads(raw) for category,name,raw in
                 db.execute('SELECT category,name,metadata FROM catalog_items ORDER BY category,name')
                 if category in CATEGORIES}
    names=defaultdict(set)
    for (category,name),meta in records.items():
        for label in (name,meta.get('official_name'),meta.get('display_name')):
            if isinstance(label,str) and label.strip():
                names[normalized(label)].add((category,name))

    def candidates(label,categories):
        if not isinstance(label,str) or not label.strip():
            return []
        return [collectible(*key) for key in sorted(names.get(normalized(label),()))
                if key[0] in categories]

    def edge(subject,relation,target,evidence=None,options=()):
        return dict(subject=subject,relation=relation,target=target,
                    evidence=evidence,candidates=tuple(options))

    def by_name(subject,relation,label,categories,evidence):
        options=candidates(label,categories)
        return edge(subject,relation,options[0] if len(options)==1 else None,
                    evidence,options if len(options)>1 else ())

    # Source identifiers may be retained in different metadata fields. Use
    # exact strings, deduplicate within a record and reject conflicting links.
    owners={}
    for (category,name),meta in records.items():
        target=collectible(category,name)
        fields=meta.get('workbook_fields',{})
        ids=list(fields.get('Unique Entry ID',[]) or [])
        if category in OPTIONAL_SOURCE and meta.get('spreadsheet_id'):
            ids.append(meta['spreadsheet_id'])
        if category=='special_npcs':
            ids.extend(meta.get('npc_source_ids',[]) or [])
        for identity in dict.fromkeys(ids):
            if not isinstance(identity,str) or not identity:
                raise ValueError('Invalid retained source identity')
            if identity in owners and owners[identity]!=target:
                raise ValueError('Conflicting retained source identity: '+identity)
            owners[identity]=target
            yield edge(source(identity),SOURCE_OF,target)

        if category=='diy':
            # Recipe name and ingredient text are evidence, not game internal
            # IDs. Only a unique normalized exact match may become a target.
            label=meta.get('official_name') or meta.get('display_name') or name
            yield by_name(target,RECIPE_OUTPUT,label,PHYSICAL,{'name':label})
            for ingredient in meta.get('materials') or []:
                if isinstance(ingredient,dict):
                    yield by_name(target,INGREDIENT,ingredient.get('name'),PHYSICAL,ingredient)
            for key,info in INFO.items():
                if info.get('recipe') and recipe_matches(meta,info['recipe']):
                    yield edge(event(key),EVENT_RECIPE,target,{'recipe':info['recipe']})
        else:
            for key in INFO:
                if catalog_event_matches(meta,key):
                    yield edge(event(key),EVENT_ASSOCIATION,target)
        if category=='paradise':
            key=('villagers',name)
            yield edge(target,PARADISE_CHARACTER,collectible(*key) if key in records else None,
                       {'filename':name})
            for item in meta.get('paradise_furniture') or []:
                if isinstance(item,dict):
                    yield by_name(target,REQUEST_FURNITURE,item.get('name'),{'furniture'},item)
            if meta.get('paradise_song'):
                yield by_name(target,REQUEST_MUSIC,meta['paradise_song'],{'music'},meta['paradise_song'])
        for label,relation in (('HHA Set',SET_MEMBER),('HHA Series',SERIES_MEMBER)):
            values=fields.get(label,[])
            for value in dict.fromkeys(values if isinstance(values,list) else []):
                if isinstance(value,str) and value.strip() and value not in ('NA','N/A'):
                    yield edge(target,relation,codec.EntityRef(6,label+':'+value),
                               {'field':label,'value':value})

    for category,items in sorted(registry.items()):
        for name,rows in sorted(items.items()):
            base=collectible(category,name)
            for sources,anchor,label,aliases in rows:
                ref=variation(category,name,anchor)
                yield edge(ref,VARIATION_OF,base if (category,name) in records else None,
                           {'category':category,'key':name,'anchor':anchor,'label':label,'aliases':aliases})
                for identity in sources:
                    if identity in owners and owners[identity]!=base:
                        raise ValueError('Variation source crosses collectible identities: '+identity)
                    yield edge(source(identity),SOURCE_APPEARANCE,ref)

    for key,rewards in REWARD_GROUPS.items():
        for name in dict.fromkeys(rewards):
            category,item=reward_identity(db,name)
            target=(collectible(category,item) if (category,item) in records else
                    codec.EntityRef(5,name))
            yield edge(event(key),EVENT_REWARD,target,{'name':name})


def audit_graph(db, registry=None):
    """Round-trip every edge, report unresolved edges separately, never mutate."""
    counts=Counter()
    unresolved=Counter()
    ambiguous=Counter()
    size=0
    digest=hashlib.sha256()
    for entry in graph(db,registry):
        relation=RELATIONS[entry['relation']]
        counts[relation]+=1
        if entry['target'] is None:
            unresolved[relation]+=1
        if entry['candidates']:
            ambiguous[relation]+=1
        raw=codec.checked_payload(entry)
        size+=len(raw)
        digest.update(len(raw).to_bytes(4,'big'))
        digest.update(raw)
    return dict(edges=sum(counts.values()),relations=dict(counts),unresolved=dict(unresolved),
                ambiguous=dict(ambiguous),wire_bytes=size,sha256=digest.hexdigest())
