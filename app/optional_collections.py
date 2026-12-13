"""Single registry of optional catalog providers, in historical installation order."""
from . import villagers, construction, special_npcs, house_exteriors, materials, paradise, supplies
from .entity_schema import ARTWORK_STYLES, ICONS as ENTITY_ICONS

PROVIDERS = {
    'villagers': (villagers, villagers.roster, ENTITY_ICONS['villagers']),
    'construction': (construction, construction.projects, ENTITY_ICONS['construction']),
    'special_npcs': (special_npcs, special_npcs.roster, ENTITY_ICONS['special_npcs']),
    'house_exteriors': (house_exteriors, house_exteriors.designs, ENTITY_ICONS['house_exteriors']),
    'materials': (materials, materials.items, ENTITY_ICONS['materials']),
    'paradise': (paradise, paradise.requests, ENTITY_ICONS['paradise']),
    'supplies': (supplies, supplies.items, ENTITY_ICONS['supplies']),
}
STYLES = {category: ARTWORK_STYLES[category] for category in PROVIDERS}
ICONS = {category: icon for category, (_, _, icon) in PROVIDERS.items()}


def install(db_path,*,encoded=None):
    """Retain provider-specific upgrade behavior and installation order."""
    return sum(module.install(db_path,encoded=encoded) for module, _, _ in PROVIDERS.values())


def records(category):
    provider = PROVIDERS.get(category)
    return provider[1]() if provider else None


def build(overlay, artwork, bundle):
    return {category: (module.build(overlay, artwork) if category == 'villagers'
                       else module.build(overlay, artwork, bundle))
            for category, (module, _, _) in PROVIDERS.items()}
