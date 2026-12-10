"""Single registry of optional catalog providers, in historical installation order."""
from . import villagers, construction, special_npcs, house_exteriors, materials, paradise, supplies

PROVIDERS = {
    'villagers': (villagers, villagers.roster, '🏡'),
    'construction': (construction, construction.projects, '🌉'),
    'special_npcs': (special_npcs, special_npcs.roster, '👤'),
    'house_exteriors': (house_exteriors, house_exteriors.designs, '🏠'),
    'materials': (materials, materials.items, '🪵'),
    'paradise': (paradise, paradise.requests, '🏖️'),
    'supplies': (supplies, supplies.items, '🎁'),
}
STYLES = {category: module.STYLES for category, (module, _, _) in PROVIDERS.items()}
ICONS = {category: icon for category, (_, _, icon) in PROVIDERS.items()}


def install(db_path):
    """Retain provider-specific upgrade behavior and installation order."""
    return sum(module.install(db_path) for module, _, _ in PROVIDERS.values())


def records(category):
    provider = PROVIDERS.get(category)
    return provider[1]() if provider else None


def build(overlay, artwork, bundle):
    return {category: (module.build(overlay, artwork) if category == 'villagers'
                       else module.build(overlay, artwork, bundle))
            for category, (module, _, _) in PROVIDERS.items()}
