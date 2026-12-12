"""Versioned numeric presentation definitions for all collection cards."""
from functools import lru_cache

from . import entity_schema as schema, typed_codec as codec

VERSION=2
# Append-only feature IDs: bit N-1 in the mask is feature N.
FEATURES={
    0x01:('artwork_link',('art',)),
    0x02:('postcard_placeholder',('miles',)),
    0x03:('recipe',('diy',)),
    0x04:('full_name',('fossil',)),
    0x05:('design_reference',('house_exteriors',)),
    0x06:('catch_schedule',schema.CRITTERS),
    0x07:('catch_requirement',('fish','bugs')),
    0x08:('acquisition',('gyroid','music','miles')),
    0x09:('npc',('special_npcs',)),
    0x0A:('paradise',('paradise',)),
    0x0B:('material',('materials','supplies')),
    0x0C:('exchange',('supplies',)),
    0x0D:('construction',('construction','house_exteriors')),
    0x0E:('garden',('garden',)),
    0x0F:('source_summary',tuple(schema.NEW_SHEETS)),
}
# Append-only component IDs. The decoded layout controls actual dispatch.
COMPONENTS=dict(enumerate(('heading','artwork','recipe_icon','title','design_reference',
    'availability_badges','price','attribute_slots','variation_progress','extra_fields',
    'artwork_comparison','detail_fields','source_summary','month_calendar','collection_action'),1))
# Optional structural sections use the same feature registry as their content.
# Detail fields are dispatched only in detail mode (inside the shared primitive).
COMPONENT_FEATURES={0x03:0x03,0x05:0x05,0x0B:0x01,0x0D:0x0F}


def layout_for(mask):
    return tuple(code for code in COMPONENTS
                 if code not in COMPONENT_FEATURES or mask & (1<<(COMPONENT_FEATURES[code]-1)))


COMMON={
    'plant_fields':(('prerequisite','Requires'),('growth','Growth'),('planting','Planting'),
                    ('harvest','Harvest'),('breeding','Breeding')),
    'source_fields':('Buy','Sell','Source','Exchange Price','Exchange Currency','Catalog',
        'Catch phrase','Start Date','End Date','NH Start Date','NH End Date','SH Start Date',
        'SH End Date','Uses','Stack Size','Food Power','Seasonal Availability','Seasonality',
        'Customize','Body Customize','Pattern Customize','Kit Cost','Cyrus Customize Price',
        'Style 1','Style 2','Label Themes'),
    'catch_details':(('spawn_rates','Spawn rates'),('catch_difficulty','Catch difficulty'),('vision','Vision')),
    'month_labels':('Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'),
    'recipe_icons':schema.RECIPE_ICONS,
}


def definition(category):
    mask=sum(1<<(code-1) for code,(_,categories) in FEATURES.items() if category in categories)
    slots=tuple((field,label,icon,()) for field,label,icon in schema.CARD_FIELDS.get(category,()))
    if category=='art':
        slots+=(('forgery','Forgery','🔎',('Always genuine','Fake version exists')),)
    return dict(category=category,classification=schema.CATEGORIES.get(category,0),
                features=mask,layout=layout_for(mask),slots=slots,action=schema.CARD_ACTIONS.get(category,schema.DEFAULT_CARD_ACTION),
                placeholder=schema.CARD_PLACEHOLDERS.get(category,'📦'),
                catch_noun={'fish':'fish','bugs':'bugs'}.get(category,''),
                acquisition_label='Completion' if category=='miles' else 'Acquisition',
                price_prefix='Buy: ' if category=='supplies' else '')


def definitions():
    return dict(version=VERSION,feature_ids=tuple((code,name) for code,(name,_) in FEATURES.items()),
                components=tuple(COMPONENTS.items()),common=COMMON,
                cards={category:definition(category) for category in ('',*schema.CATEGORIES)})


@lru_cache(maxsize=1)
def encoded_definitions():
    return codec.checked_payload(definitions())


def decode_definitions(payload):
    data=codec.decode(payload)
    if data!=definitions():
        raise ValueError('Card presentation definition differs from registered schema')
    return data


@lru_cache(maxsize=1)
def compiled_definitions():
    data=decode_definitions(encoded_definitions())
    profiles={}
    for category,record in data['cards'].items():
        profile=dict(record)
        profile['features']=frozenset(name for code,name in data['feature_ids']
                                      if record['features'] & (1<<(code-1)))
        profiles[category]=profile
    return profiles,data['common']


def card_profile(category):
    profiles,_=compiled_definitions()
    return profiles.get(category,profiles[''])


def configure(env):
    profiles,common=compiled_definitions()
    env.globals.update(card_profile=card_profile,card_common=common,
                       card_actions={category:profiles[category]['action']
                                     for category in ('',*schema.CARD_ACTIONS)},
                       default_card_action=profiles['']['action'],
                       recipe_icons=common['recipe_icons'])
