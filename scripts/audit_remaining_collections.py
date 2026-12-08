"""Read-only source-row disposition audit; never adds collectibles automatically."""
from collections import Counter, defaultdict
import re
from scripts.audit_version3 import WORKBOOK_SHA256, id_digest

# Prior audited snapshot counts, not independently re-read by this revision.
REFERENCE_GAPS = {
    'Music': 3, 'Plants': 226, 'Other': 329, 'Construction': 418,
    'Villagers': 417, 'Special NPCs': 74, 'Paradise Planning': 413,
    'Seasons and Events': 128,
}
SCOPE = {
    'Construction': ('scope_review', 'Construction assets or island features; separate tracking scope required'),
    'Villagers': ('scope_review', 'Character roster, not an inventory collectible'),
    'Special NPCs': ('scope_review', 'Special character roster, not an inventory collectible'),
    'Paradise Planning': ('scope_review', 'Happy Home Paradise record; review separately from inventory'),
    'Seasons and Events': ('calendar_review', 'Calendar record; review existing seasonal calendar coverage'),
}
INTERNAL_MUSIC = {'Hazure01', 'Hazure02', 'Hazure03'}


MATURE_PLANT_IDS = '0ab49ac9350f9d578b9b984a4d53826acb9a70861f6ef0a2d82319e9f9b364ae'
STAGE_IDS = '4b74f60f787c34bf617afe232173b7a53130cf658cbb1b648340aeaeae8f4500'
OTHER_IDS = '1392e1d2869057247d6810f153d5fb6ec139b4e0299c8415b7d60893460e5a48'
GENERIC_PUMPKIN = {'large pumpkin sprout','medium pumpkin sprout','small pumpkin sprout','pumpkin start'}
MUSHROOMS = {'elegant mushroom','flat mushroom','rare mushroom','round mushroom','skinny mushroom'}
GARDEN_ALIASES = {'bamboo shoot':'bamboo','cedar sapling':'cedar','sapling':'hardwood','seed potato':'potato',
                  'clump of weeds':'weeds','vine':'vines','glowing moss':'glowing moss'}
BASE_GARDEN = {'weeds':'Weeds','vines':'Vines','glowing moss':'Glowing moss'}


def garden_token(name):
    name = re.sub(r'\s+', ' ', name.casefold().replace('-', ' ')).strip()
    if name in GENERIC_PUMPKIN:
        return None
    name = re.sub(r'^(?:large|medium|small) young |^(?:nursery|young|ripe|large|medium|small|lg\.|m\.|s\.) ', '', name)
    return re.sub(r' (?:buds|stems|sprouts?|nursery|plant|bush|tree|start|bag)
    """Conservative triage: ambiguous cases are never silently excluded."""
    if sheet == 'Music' and row['name'] in INTERNAL_MUSIC:
        return 'internal_music', 'Internal Hazure entry; not an additional named song'
    if sheet == 'Other' and (row.get('tag') or '').strip().casefold() == 'unnecessary':
        return 'source_excluded', 'Workbook explicitly tags this row Unnecessary'
    if sheet in SCOPE:
        return SCOPE[sheet]
    if sheet == 'Plants':
        return 'plant_review', 'Compare growth stage, species and color with permanent gardening keys'
    if sheet == 'Other':
        return 'item_review', 'Distinguish obtainable items, materials, temporary objects and duplicates'
    return 'unclassified', 'Unexpected source gap; requires individual review'


def summarize_gaps(comparison, index=None):
    rows = []
    seen = set()
    counts = defaultdict(Counter)
    for sheet, summary in sorted(comparison.items()):
        for row in summary['unmatched']:
            identity = row['source_id']
            if not identity or identity in seen:
                raise ValueError('Missing or duplicate unmatched source identity: ' + str(identity))
            seen.add(identity)
            if index is None:
                status, reason = disposition(sheet, row)
                target = None
            else:
                status, reason, target = reviewed_disposition(sheet,row,index)
            counts[sheet][status] += 1
            entry = dict(row, sheet=sheet, disposition=status, reason=reason)
            if target:
                entry['existing_collectible'] = ['garden',target]
            rows.append(entry)
    return {
        'source_rows': len(rows),
        'by_sheet': {sheet: dict(counter) for sheet, counter in counts.items()},
        'dispositions': dict(Counter(r['disposition'] for r in rows)),
        'rows': rows,
    }


def audit_remaining(overlay, comparison=None):
    """Expose prior inventory distinctly from a newly verified workbook run."""
    known = overlay.get('workbook_sha256') == WORKBOOK_SHA256
    result = {
        'reference_workbook': WORKBOOK_SHA256,
        'reference_gap_counts': REFERENCE_GAPS if known else {},
        'source_reopened': comparison is not None,
        'semantic_review_complete': False,
        'catalog_changes': 0,
    }
    if comparison is None:
        return dict(result, status='source_required')
    audit = summarize_gaps(comparison, garden_index(overlay))
    if known:
        actual = {sheet: len(v['unmatched']) for sheet,v in comparison.items() if v['unmatched']}
        if actual != REFERENCE_GAPS:
            raise ValueError('Remaining workbook source counts differ from audited snapshot: ' + str(actual))
        garden_ids = [identity for row in overlay['records'] if row['category']=='garden' for identity in row['metadata']['workbook_fields']['Unique Entry ID']]
        if len(garden_ids)!=86 or id_digest(garden_ids)!=MATURE_PLANT_IDS:
            raise ValueError('Mature plant IDs differ from original workbook')
        for tab,digest in [('Plants',STAGE_IDS),('Other',OTHER_IDS)]:
            if id_digest([r['source_id'] for r in comparison[tab]['unmatched']])!=digest:
                raise ValueError('Unmatched source IDs differ: '+tab)
        if audit['by_sheet']['Plants'] != {'grouped_growth_stage':223,'generic_pumpkin_stage':3}:
            raise ValueError('Unresolved plant growth stages')
        result['plant_stage_review_complete'] = True
    return dict(result, status='triaged', **audit)
, '', name)


def garden_index(overlay):
    index = dict(BASE_GARDEN)
    for row in overlay['records']:
        if row['category'] != 'garden':
            continue
        token = garden_token(row['metadata']['official_name'])
        if not token or token in index:
            raise ValueError('Ambiguous mature gardening identity: '+row['name'])
        index[token] = row['name']
    return index


def garden_target(name, index):
    token = garden_token(name)
    if token is None:
        return None
    token = GARDEN_ALIASES.get(token, token)
    if token not in index:
        token = re.sub(r' lilies
    """Conservative triage: ambiguous cases are never silently excluded."""
    if sheet == 'Music' and row['name'] in INTERNAL_MUSIC:
        return 'internal_music', 'Internal Hazure entry; not an additional named song'
    if sheet == 'Other' and (row.get('tag') or '').strip().casefold() == 'unnecessary':
        return 'source_excluded', 'Workbook explicitly tags this row Unnecessary'
    if sheet in SCOPE:
        return SCOPE[sheet]
    if sheet == 'Plants':
        return 'plant_review', 'Compare growth stage, species and color with permanent gardening keys'
    if sheet == 'Other':
        return 'item_review', 'Distinguish obtainable items, materials, temporary objects and duplicates'
    return 'unclassified', 'Unexpected source gap; requires individual review'


def summarize_gaps(comparison):
    rows = []
    seen = set()
    counts = defaultdict(Counter)
    for sheet, summary in sorted(comparison.items()):
        for row in summary['unmatched']:
            identity = row['source_id']
            if not identity or identity in seen:
                raise ValueError('Missing or duplicate unmatched source identity: ' + str(identity))
            seen.add(identity)
            status, reason = disposition(sheet, row)
            counts[sheet][status] += 1
            rows.append(dict(row, sheet=sheet, disposition=status, reason=reason))
    return {
        'source_rows': len(rows),
        'by_sheet': {sheet: dict(counter) for sheet, counter in counts.items()},
        'dispositions': dict(Counter(r['disposition'] for r in rows)),
        'rows': rows,
    }


def audit_remaining(overlay, comparison=None):
    """Expose prior inventory distinctly from a newly verified workbook run."""
    known = overlay.get('workbook_sha256') == WORKBOOK_SHA256
    result = {
        'reference_workbook': WORKBOOK_SHA256,
        'reference_gap_counts': REFERENCE_GAPS if known else {},
        'source_reopened': comparison is not None,
        'semantic_review_complete': False,
        'catalog_changes': 0,
    }
    if comparison is None:
        return dict(result, status='source_required')
    audit = summarize_gaps(comparison)
    if known:
        actual = {sheet: len(v['unmatched']) for sheet,v in comparison.items() if v['unmatched']}
        if actual != REFERENCE_GAPS:
            raise ValueError('Remaining workbook source counts differ from audited snapshot: ' + str(actual))
    return dict(result, status='triaged', **audit)
, ' lily', token)
        token = re.sub(r' pansies
    """Conservative triage: ambiguous cases are never silently excluded."""
    if sheet == 'Music' and row['name'] in INTERNAL_MUSIC:
        return 'internal_music', 'Internal Hazure entry; not an additional named song'
    if sheet == 'Other' and (row.get('tag') or '').strip().casefold() == 'unnecessary':
        return 'source_excluded', 'Workbook explicitly tags this row Unnecessary'
    if sheet in SCOPE:
        return SCOPE[sheet]
    if sheet == 'Plants':
        return 'plant_review', 'Compare growth stage, species and color with permanent gardening keys'
    if sheet == 'Other':
        return 'item_review', 'Distinguish obtainable items, materials, temporary objects and duplicates'
    return 'unclassified', 'Unexpected source gap; requires individual review'


def summarize_gaps(comparison):
    rows = []
    seen = set()
    counts = defaultdict(Counter)
    for sheet, summary in sorted(comparison.items()):
        for row in summary['unmatched']:
            identity = row['source_id']
            if not identity or identity in seen:
                raise ValueError('Missing or duplicate unmatched source identity: ' + str(identity))
            seen.add(identity)
            status, reason = disposition(sheet, row)
            counts[sheet][status] += 1
            rows.append(dict(row, sheet=sheet, disposition=status, reason=reason))
    return {
        'source_rows': len(rows),
        'by_sheet': {sheet: dict(counter) for sheet, counter in counts.items()},
        'dispositions': dict(Counter(r['disposition'] for r in rows)),
        'rows': rows,
    }


def audit_remaining(overlay, comparison=None):
    """Expose prior inventory distinctly from a newly verified workbook run."""
    known = overlay.get('workbook_sha256') == WORKBOOK_SHA256
    result = {
        'reference_workbook': WORKBOOK_SHA256,
        'reference_gap_counts': REFERENCE_GAPS if known else {},
        'source_reopened': comparison is not None,
        'semantic_review_complete': False,
        'catalog_changes': 0,
    }
    if comparison is None:
        return dict(result, status='source_required')
    audit = summarize_gaps(comparison)
    if known:
        actual = {sheet: len(v['unmatched']) for sheet,v in comparison.items() if v['unmatched']}
        if actual != REFERENCE_GAPS:
            raise ValueError('Remaining workbook source counts differ from audited snapshot: ' + str(actual))
    return dict(result, status='triaged', **audit)
, ' pansy', token)
        if token not in index and token.endswith('s'):
            token = token[:-1]
    return index.get(token)


def reviewed_disposition(sheet, row, index):
    """Return a conservative semantic decision plus an exact existing key when justified."""
    name = row['name'].casefold()
    if sheet == 'Plants':
        if name in GENERIC_PUMPKIN:
            return 'generic_pumpkin_stage', 'Growth stage before pumpkin color is identified', None
        target = garden_target(name, index)
        if target:
            return 'grouped_growth_stage', 'Same plant type and color; not a separate collectible', target
    if sheet == 'Other' and (row.get('tag') or '').casefold() != 'unnecessary':
        if name in MUSHROOMS:
            return 'gatherable_candidate', 'Distinct harvestable mushroom; proposed gathering/material scope, not a growable plant', None
        if name in GENERIC_PUMPKIN:
            return 'generic_pumpkin_stage', 'Start has no identified pumpkin color', None
        if row.get('tag') in ('Plants','FieldVine','FieldWeedLight'):
            target = garden_target(name,index)
            if target:
                return 'garden_related', 'Harvest, seed, start or existing gardening identity; not another plant type', target
        if name in ('present','gift','bell bag','bell coin','fossil','gyroid fragment'):
            return 'operational_item', 'Packaging, currency or unidentified precursor rather than a distinct finished collectible', None
        if row.get('tag') == 'Etc':
            return 'material_or_goods_candidate', 'Distinct miscellaneous item or consumable; separate collection scope proposed', None
    status, reason = disposition(sheet,row)
    return status, reason, None


def disposition(sheet, row):
    """Conservative triage: ambiguous cases are never silently excluded."""
    if sheet == 'Music' and row['name'] in INTERNAL_MUSIC:
        return 'internal_music', 'Internal Hazure entry; not an additional named song'
    if sheet == 'Other' and (row.get('tag') or '').strip().casefold() == 'unnecessary':
        return 'source_excluded', 'Workbook explicitly tags this row Unnecessary'
    if sheet in SCOPE:
        return SCOPE[sheet]
    if sheet == 'Plants':
        return 'plant_review', 'Compare growth stage, species and color with permanent gardening keys'
    if sheet == 'Other':
        return 'item_review', 'Distinguish obtainable items, materials, temporary objects and duplicates'
    return 'unclassified', 'Unexpected source gap; requires individual review'


def summarize_gaps(comparison):
    rows = []
    seen = set()
    counts = defaultdict(Counter)
    for sheet, summary in sorted(comparison.items()):
        for row in summary['unmatched']:
            identity = row['source_id']
            if not identity or identity in seen:
                raise ValueError('Missing or duplicate unmatched source identity: ' + str(identity))
            seen.add(identity)
            status, reason = disposition(sheet, row)
            counts[sheet][status] += 1
            rows.append(dict(row, sheet=sheet, disposition=status, reason=reason))
    return {
        'source_rows': len(rows),
        'by_sheet': {sheet: dict(counter) for sheet, counter in counts.items()},
        'dispositions': dict(Counter(r['disposition'] for r in rows)),
        'rows': rows,
    }


def audit_remaining(overlay, comparison=None):
    """Expose prior inventory distinctly from a newly verified workbook run."""
    known = overlay.get('workbook_sha256') == WORKBOOK_SHA256
    result = {
        'reference_workbook': WORKBOOK_SHA256,
        'reference_gap_counts': REFERENCE_GAPS if known else {},
        'source_reopened': comparison is not None,
        'semantic_review_complete': False,
        'catalog_changes': 0,
    }
    if comparison is None:
        return dict(result, status='source_required')
    audit = summarize_gaps(comparison)
    if known:
        actual = {sheet: len(v['unmatched']) for sheet,v in comparison.items() if v['unmatched']}
        if actual != REFERENCE_GAPS:
            raise ValueError('Remaining workbook source counts differ from audited snapshot: ' + str(actual))
    return dict(result, status='triaged', **audit)
