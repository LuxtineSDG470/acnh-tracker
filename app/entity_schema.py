"""Versioned classification and compact attribute schemas.

Codes describe entities, NOT identities. Never key ownership or artwork by code.
The first two hex digits are family/subcategory, the third is an optional
subtype (0 = unknown/not applicable). Existing assignments are append-only.
"""
VERSION = 2
FAMILIES = {
    1:'Physical items', 2:'Creatures', 3:'Characters', 4:'Plants',
    5:'Construction', 6:'Recipes', 7:'Events and activities', 8:'Achievements',
    9:'Music', 10:'Reactions', 11:'Fossils', 12:'Artwork', 13:'Reference records',
}
# One ordered registry: code, label, icon, artwork styles, source sheets,
# capability bits. Keep historical UI/import order independent of hex order.
HIDDEN, VARIANTS, OPTIONAL = 1, 2, 4
ITEM = ('item',)
CRITTER_ART = ('critterpedia','inventory','furniture')
INVENTORY_ART = ('inventory','storage')
PORTRAIT_ART = ('icon','portrait')
COLLECTIONS = {
    'fish':(0x21,'Fish','🐟',CRITTER_ART,('Fish',),0),
    'bugs':(0x22,'Bugs','🦋',CRITTER_ART,('Insects',),0),
    'deepsea':(0x23,'Sea Creatures','🐙',CRITTER_ART,('Sea Creatures',),0),
    'fossil':(0xB1,'Fossils','🦴',ITEM,('Fossils',),0),
    'art':(0xC1,'Art','🖼️',('item','texture'),('Artwork',),0),
    'diy':(0x61,'DIY Recipes','🛠️',ITEM,('Recipes',),0),
    'garden':(0x41,'Gardening','🌱',INVENTORY_ART,('Plants',),0),
    'gyroid':(0x1C,'Gyroids','🎵',ITEM,('Gyroids',),VARIANTS),
    'music':(0x91,'Music','🎸',('album','framed'),('Music',),0),
    'miles':(0x81,'Nook Miles','🏅',(),('Achievements',),0),
    'reactions':(0xA1,'Reactions','💬',ITEM,('Reactions',),HIDDEN),
    'photos':(0x15,'Photos','📷',ITEM,('Photos',),HIDDEN|VARIANTS),
    'posters':(0x16,'Posters','🖼️',ITEM,('Posters',),HIDDEN),
    'wallpaper':(0x17,'Wallpaper','🏠',ITEM,('Wallpaper',),HIDDEN),
    'flooring':(0x18,'Flooring','🪵',ITEM,('Floors',),HIDDEN),
    'rugs':(0x19,'Rugs','🧶',ITEM,('Rugs',),HIDDEN),
    'fencing':(0x1A,'Fencing','🪚',ITEM,('Fencing',),HIDDEN|VARIANTS),
    'cards':(0x1B,'Message cards','✉️',ITEM,('Message Cards',),HIDDEN),
    'furniture':(0x11,'Furniture','🪑',ITEM,('Housewares','Miscellaneous','Wall-mounted','Ceiling Decor','Interior Structures'),HIDDEN|VARIANTS),
    'clothing':(0x12,'Clothing','👕',('wardrobe','storage'),('Tops','Bottoms','Dress-Up','Headwear','Accessories','Socks','Shoes','Bags','Umbrellas','Clothing Other'),HIDDEN|VARIANTS),
    'goods':(0x13,'Tools & goods','🧰',ITEM,('ToolsGoods',),HIDDEN|VARIANTS),
    'villagers':(0x31,'Villagers','🏡',PORTRAIT_ART+('house',),('Villagers',),HIDDEN|OPTIONAL),
    'construction':(0x51,'Bridges & inclines','🌉',ITEM,('Construction',),HIDDEN|OPTIONAL),
    'special_npcs':(0x32,'Special NPCs','👤',PORTRAIT_ART,('Special NPCs',),HIDDEN|OPTIONAL),
    'house_exteriors':(0x52,'House exteriors','🏠',ITEM,(),HIDDEN|OPTIONAL),
    'materials':(0x1D,'Gathering & materials','🪵',INVENTORY_ART,(),HIDDEN|OPTIONAL),
    'paradise':(0x74,'Happy Home Paradise','🏖️',PORTRAIT_ART,('Paradise Planning',),HIDDEN|OPTIONAL),
    'supplies':(0x14,'Miscellaneous supplies','🎁',INVENTORY_ART,(),HIDDEN|OPTIONAL),
}
CATEGORIES = {key:row[0] for key,row in COLLECTIONS.items()}
LABELS = {key:row[1] for key,row in COLLECTIONS.items()}
ICONS = {key:row[2] for key,row in COLLECTIONS.items()}
EXPANDED = frozenset(key for key,row in COLLECTIONS.items() if row[5]&HIDDEN)
VARIATION_CATEGORIES = frozenset(key for key,row in COLLECTIONS.items() if row[5]&VARIANTS)
OPTIONAL_CATEGORIES = tuple(key for key,row in COLLECTIONS.items() if row[5]&OPTIONAL)
CRITTERS = tuple(key for key,code in CATEGORIES.items() if code>>4==2)
# Preserve existing artwork preference and workbook import order.
_STYLE_FIRST = (*CRITTERS,'music','clothing','garden','art',*OPTIONAL_CATEGORIES)
ARTWORK_STYLES = {key:COLLECTIONS[key][3] for key in dict.fromkeys((*_STYLE_FIRST,*COLLECTIONS)) if COLLECTIONS[key][3]}
BASE_SHEETS = {key:row[4][0] for key,row in COLLECTIONS.items() if not row[5]&HIDDEN}
NEW_SHEETS = {key:list(row[4]) for key,row in COLLECTIONS.items() if row[5]&HIDDEN and not row[5]&OPTIONAL}
REFERENCES = {
    'calendar_event':0x71,'visitor_activity':0x72,'daily_activity':0x73,
    'golden_tool_goal':0x82,'workbook_other':0xD1,'reward_reference':0xD2,
    'variant_reference':0xD3,
}
CLASSIFICATIONS = CATEGORIES | REFERENCES
BY_CODE = {value:key for key,value in CLASSIFICATIONS.items()}

DIY_TYPES = {
    'tool':('Tool','🧰'), 'houseware':('Houseware','🏠'),
    'misc':('Miscellaneous','📦'), 'wallMounted':('Wall-mounted','🧱'),
    'wallpaperFlooringRug':('Wallpaper / Flooring / Rug','🧵'),
    'Ceiling Decor':('Ceiling decor','💡'), 'equipment':('Equipment','👕'),
    'other':('Other','🪵'), 'savory':('Savory cooking','🍲'),
    'sweet':('Sweet cooking','🍰'), 'cooking':('Cooking','🍳'),
}
DIY_TYPE_NAMES = {key:label for key,(label,_) in DIY_TYPES.items()}
RECIPE_ICONS = dict(DIY_TYPES.values())

# Explicit one-based subtype ordinals. Values not recognized stay zero;
# keep original metadata and never invent a mapping from a substring.
SUBTYPES = {
    **{key:('kind',COLLECTIONS[key][4]) for key in ('furniture','clothing')},
    'garden':('kind',('Flowers','Shrubs','Fruit trees','Other trees','Crops','Other vegetation')),
    'construction':('kind',('Bridge','Incline')),
    'house_exteriors':('kind',('Mailbox','Roof','Door','Siding')),
    'materials':('kind',('Other materials','Seasonal materials','Mushrooms')),
    'supplies':('kind',('Food supplies','Utility supplies','Exchange items','Wrapping supplies','Phone cases')),
    'diy':('type',tuple(DIY_TYPES)),
    'calendar_event':('group',('island','season','shopping','calendar','bloom','zodiac')),
    'visitor_activity':('kind',('scheduled','possible','daily')),
}
INDEXED_DISPLAY_CATEGORIES = frozenset(CATEGORIES) & (frozenset(SUBTYPES) | frozenset(CRITTERS) | {'art','villagers'})
# Source boolean values are aggregate facts only if every recorded value
# agrees. Mixed, absent and non-boolean source values remain unknown.
SOURCE_FLAGS = ('DIY','Body Customize','Pattern Customize','Outdoor','Surface',
                'Villager Equippable','Season/Event Exclusive','Interact')
HABITAT_FLAGS = ('sea','pier','river','pond','clifftop','river_mouth','rain_required')
HABITATS = {
    'Sea':0x01,'Pier':0x03,'River':0x04,'Pond':0x08,
    'River (clifftop)':0x14,'River (mouth)':0x24,'Sea (rainy days)':0x41,
}
WEATHER = ('Any weather','Any except rain','Rain only')
MOVEMENT = ('Stationary','Very slow','Slow','Medium','Fast','Very fast')
SPECIES = ('Alligator','Anteater','Bear','Bear cub','Bird','Bull','Cat','Chicken','Cow',
           'Deer','Dog','Duck','Eagle','Elephant','Frog','Goat','Gorilla','Hamster',
           'Hippo','Horse','Kangaroo','Koala','Lion','Monkey','Mouse','Octopus',
           'Ostrich','Penguin','Pig','Rabbit','Rhinoceros','Sheep','Squirrel','Tiger','Wolf')
# Field name -> (hex width, maximum). Presence bits distinguish zero from null.
FIELDS = {
    'source_known':(2,0xFF),'source_flags':(2,0xFF),
    'north_months':(3,0xFFF),'south_months':(3,0xFFF),
    'habitat':(2,0x7F),'weather':(1,len(WEATHER)),
    'movement':(1,len(MOVEMENT)),'species':(2,len(SPECIES)),
    'forgery':(1,1),
}
BASE = ('source_known','source_flags')
MONTHS = ('north_months','south_months')
V1_PROFILES = {category:BASE for category in CLASSIFICATIONS}
V1_PROFILES.update(fish=BASE+MONTHS+('habitat',),bugs=BASE+MONTHS+('weather',),
                deepsea=BASE+MONTHS+('movement',),villagers=BASE+('species',),
                art=BASE+('forgery',))
# Preserve the published v1 profile layout. Version 2 adds fields without
# changing any existing classification/subtype or field-value assignments.
RARITIES = ('Common','Fairly Common','Uncommon','Scarce','Rare','Very Rare')
FISH_SHADOW_NAMES = dict(zip(
    ('1','2','3','4','5','6','4 (Fin)','6 (Fin)','Narrow'),
    ('Tiny','Small','Medium','Large','Huge','Massive','Large (Fin)','Massive (Fin)','Narrow')))
SHADOWS = {alias:i for i,pair in enumerate(FISH_SHADOW_NAMES.items(),1) for alias in pair}
# Field projection descriptors: conversion method, exact source key, argument.
# One extractor per conversion method, not one branch per category.
EXTRACTORS = {
    'north_months':('months','north',None),
    'south_months':('months','south',None),
    'habitat':('mapping','location',HABITATS),
    'weather':('enum','weather',WEATHER),
    'movement':('enum','movement',MOVEMENT),
    'species':('enum','kind',SPECIES),
    'forgery':('boolean','forgery',None),
    'rarity':('enum','rarity',RARITIES),
    'shadow':('mapping','size',SHADOWS),
    'catches':('integer','catches',None),
    'recipes_to_unlock':('integer','recipes_to_unlock',None),
    'stack_size':('source_integer','Stack Size',None),
    'uses':('source_integer','Uses',None),
    'food_power':('source_integer','Food Power',None),
    'hha_points':('source_integer','HHA Base Points',None),
    'kit_cost':('source_integer','Kit Cost',None),
    'material_stack':('integer','material_stack',None),
    'material_sell':('integer','material_sell',None),
    'exchange_price':('integer','exchange_price',None),
    'visitor_start':('integer','start_minute',None),
    'visitor_end':('integer','end_minute',None),
}
FIELDS.update(rarity=(1,len(RARITIES)),shadow=(1,9),catches=(4,0xFFFF),
              recipes_to_unlock=(4,0xFFFF),stack_size=(4,0xFFFF),
              uses=(4,0xFFFF),food_power=(4,0xFFFF),hha_points=(4,0xFFFF),
              kit_cost=(4,0xFFFF),material_stack=(4,0xFFFF),
              material_sell=(8,0xFFFFFFFF),exchange_price=(8,0xFFFFFFFF),
              visitor_start=(3,1740),visitor_end=(3,1740))
NONZERO_FIELDS = frozenset(name for name,(kind,_,_) in EXTRACTORS.items()
                           if kind in ('enum','mapping'))
# Exact applicability by profile. An absent field is not equivalent to zero.
V2_PROFILES = V1_PROFILES.copy()
for key in CRITTERS:
    V2_PROFILES[key] += ('rarity','catches')
V2_PROFILES['fish'] += ('shadow',)
V2_PROFILES['diy'] += ('recipes_to_unlock',)
for key,code in CATEGORIES.items():
    if code>>4==1 or key in ('garden','art'):
        V2_PROFILES[key] += ('stack_size','uses','food_power','hha_points','kit_cost')
for key in ('materials','supplies'):
    V2_PROFILES[key] += ('material_stack','material_sell')
V2_PROFILES['supplies'] += ('exchange_price',)
V2_PROFILES['visitor_activity'] += ('visitor_start','visitor_end')
PROFILES = V2_PROFILES
VERSION_PROFILES = {1:V1_PROFILES,2:V2_PROFILES}
PRESENCE_WIDTH = {1:2,2:4}

# Reference-only sheet routing is not a claim that all rows share a subtype.
WORKBOOK_SHEETS = {sheet:key for key,row in COLLECTIONS.items() for sheet in row[4]}
WORKBOOK_SHEETS.update({'Other':'workbook_other','Seasons and Events':'calendar_event'})

# Grouped catalog presentation uses the same exact subtype definitions.
_GROUP_PLURALS = {'Mailbox':'Mailboxes','Roof':'Roofs','Door':'Doors',
                  'Bridge':'Bridges','Incline':'Inclines'}
KIND_GROUPS = {key:tuple((kind,_GROUP_PLURALS.get(kind,kind)) for kind in SUBTYPES[key][1])
               for key in ('supplies','materials','house_exteriors','construction','garden')}

# Exact presentation facets, independent of compact physical attributes.
# A multi-value facet accepts both a legacy string and a list of labels.
FACETS = {'location':False,'rarity':False,'size':False,'movement':False,
          'type':False,'kind':False,'sources':True}
FILTER_KEYS=('q','month','status','season','sort','hemisphere','variation',*FACETS)
FILTER_SCHEMA={'categories':tuple(CATEGORIES),'fields':FILTER_KEYS}

# Searchable textual attributes are shared independently of identity and flags.
SEARCH_FIELDS = ('official_name','display_name','full_name','artist','real_name',
                 'artist_credit','paradise_request','paradise_thought','paradise_song')
SEARCH_LIST_FIELDS = (('paradise_furniture','name'),)
GLOBAL_SEARCH_ALIASES = {('diy','Golden rod'):'golden fishing rod'}

# Card slots preserve the existing visual order and empty-slot alignment.
WHERE = ('location','Where','📍')
HOURS = ('time','Hours','🕒')
RARITY = ('rarity','Rarity','⭐')
CARD_FIELDS = {
    'fish':(WHERE,HOURS,('size','Shadow','🐟'),RARITY),
    'bugs':(WHERE,HOURS,RARITY),
    'deepsea':(('size','Shadow','📏'),('movement','Movement','💨'),HOURS,RARITY,
               ('catches','Unlock catches','🎣')),
    'fossil':(('type','Type','🦴'),),
    'art':(('artist','Artist','🎨'),('real_name','Original','🖼️')),
    'garden':(('type','Variety','🌱'),),
    'diy':(('type','Type','🏷️'),('size','Size','📏')),
}
# Dashboard uses a smaller ordered projection, not the entire card.
_CRITTER_SUMMARY_ORDER = ('location','size','rarity','movement')
_CRITTER_LABELS = {field:label for category in CRITTERS
                   for field,label,_ in CARD_FIELDS[category]}
DASHBOARD_FIELDS = {
    category:tuple((field,_CRITTER_LABELS[field]) for field in _CRITTER_SUMMARY_ORDER
                   if field in {key for key,_,_ in CARD_FIELDS[category]}
                   or (category=='deepsea' and field=='location'))
    for category in CRITTERS
}
DEFAULT_CARD_ACTION = ('+ Mark collected','✓ Collected')
_MET_ACTION = ('+ Mark met','✓ Met')
CARD_ACTIONS = {
    'miles':('○ Incomplete','✓ Complete'),
    'villagers':_MET_ACTION,'special_npcs':_MET_ACTION,
    'construction':('+ Mark built','✓ Built'),
    'house_exteriors':('+ Mark used','✓ Used'),
    'paradise':('+ Mark complete','✓ Complete'),
}
# Preserve the historical generic-box placeholder for expanded collections.
CARD_PLACEHOLDERS = {category:ICONS[category] for category in CATEGORIES
                     if category not in EXPANDED}
