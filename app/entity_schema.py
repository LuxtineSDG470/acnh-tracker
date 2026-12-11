"""Versioned classification and compact attribute schemas.

Codes describe entities, NOT identities. Never key ownership or artwork by code.
The first two hex digits are family/subcategory, the third is an optional
subtype (0 = unknown/not applicable). Existing assignments are append-only.
"""
VERSION = 1
FAMILIES = {
    1:'Physical items', 2:'Creatures', 3:'Characters', 4:'Plants',
    5:'Construction', 6:'Recipes', 7:'Events and activities', 8:'Achievements',
    9:'Music', 10:'Reactions', 11:'Fossils', 12:'Artwork', 13:'Reference records',
}
# family/subcategory byte: never derive from navigation order or item names.
CATEGORIES = {
    'furniture':0x11,'clothing':0x12,'goods':0x13,'supplies':0x14,
    'photos':0x15,'posters':0x16,'wallpaper':0x17,'flooring':0x18,
    'rugs':0x19,'fencing':0x1A,'cards':0x1B,'gyroid':0x1C,'materials':0x1D,
    'fish':0x21,'bugs':0x22,'deepsea':0x23,
    'villagers':0x31,'special_npcs':0x32,'garden':0x41,
    'construction':0x51,'house_exteriors':0x52,'diy':0x61,
    'paradise':0x74,'miles':0x81,'music':0x91,'reactions':0xA1,
    'fossil':0xB1,'art':0xC1,
}
REFERENCES = {
    'calendar_event':0x71,'visitor_activity':0x72,'daily_activity':0x73,
    'golden_tool_goal':0x82,'workbook_other':0xD1,'reward_reference':0xD2,
    'variant_reference':0xD3,
}
CLASSIFICATIONS = CATEGORIES | REFERENCES
BY_CODE = {value:key for key,value in CLASSIFICATIONS.items()}

# Explicit one-based subtype ordinals. Values not recognized stay zero;
# keep original metadata and never invent a mapping from a substring.
SUBTYPES = {
    'furniture':('kind',('Housewares','Miscellaneous','Wall-mounted','Ceiling Decor','Interior Structures')),
    'clothing':('kind',('Tops','Bottoms','Dress-Up','Headwear','Accessories','Socks','Shoes','Bags','Umbrellas','Clothing Other')),
    'garden':('kind',('Flowers','Shrubs','Fruit trees','Other trees','Crops','Other vegetation')),
    'construction':('kind',('Bridge','Incline')),
    'house_exteriors':('kind',('Mailbox','Roof','Door','Siding')),
    'materials':('kind',('Other materials','Seasonal materials','Mushrooms')),
    'supplies':('kind',('Food supplies','Utility supplies','Exchange items','Wrapping supplies','Phone cases')),
    'diy':('type',('tool','houseware','misc','wallMounted','wallpaperFlooringRug','Ceiling Decor','equipment','other','savory','sweet','cooking')),
    'calendar_event':('group',('island','season','shopping','calendar','bloom','zodiac')),
    'visitor_activity':('kind',('scheduled','possible','daily')),
}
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
PROFILES = {category:BASE for category in CLASSIFICATIONS}
PROFILES.update(fish=BASE+MONTHS+('habitat',),bugs=BASE+MONTHS+('weather',),
                deepsea=BASE+MONTHS+('movement',),villagers=BASE+('species',),
                art=BASE+('forgery',))
# Reference-only sheet routing is not a claim that all rows share a subtype.
WORKBOOK_SHEETS = {
    'Housewares':'furniture','Miscellaneous':'furniture','Wall-mounted':'furniture',
    'Ceiling Decor':'furniture','Interior Structures':'furniture','Wallpaper':'wallpaper',
    'Floors':'flooring','Rugs':'rugs','Photos':'photos','Posters':'posters',
    'ToolsGoods':'goods','Fencing':'fencing','Tops':'clothing','Bottoms':'clothing',
    'Dress-Up':'clothing','Headwear':'clothing','Accessories':'clothing','Socks':'clothing',
    'Shoes':'clothing','Bags':'clothing','Umbrellas':'clothing','Clothing Other':'clothing',
    'Music':'music','Insects':'bugs','Fish':'fish','Sea Creatures':'deepsea',
    'Fossils':'fossil','Artwork':'art','Gyroids':'gyroid','Plants':'garden',
    'Other':'workbook_other','Construction':'construction','Recipes':'diy',
    'Achievements':'miles','Villagers':'villagers','Special NPCs':'special_npcs',
    'Reactions':'reactions','Message Cards':'cards','Seasons and Events':'calendar_event',
    'Paradise Planning':'paradise',
}
