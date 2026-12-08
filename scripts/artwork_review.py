"""Maintainer-only artwork review evidence. Never writes catalog or user data."""
from collections import Counter, defaultdict
import json
from pathlib import Path
from urllib.parse import urlsplit

LEDGER = Path(__file__).with_name('artwork_review_ledger.json')
SOURCE_ROLES = {
    'houses': 'character_house_reference',
    'NpcBromide': 'character_portrait_reference',
    'NpcIcon': 'character_icon_reference',
    'HouseWallIcon': 'construction_siding',
    'HouseDoorIcon': 'construction_door',
    'HousePostIcon': 'construction_mailbox',
    'HouseRoofIcon': 'construction_roof',
    'GardeningIcon': 'plant_stage_reference',
    'ShopPlant': 'plant_shop_reference',
    'FtrIcon': 'inventory_or_miscellaneous_review',
    'MenuIcon': 'inventory_or_miscellaneous_review',
}
SUPPORT = {'blue-tile-light.png', 'blue-tile-dark.png', 'ex-blue-tile-light.png',
           'ex-blue-tile-dark.png', 'missing.png', 'leif.png', 'zippy.png', 'tom-nook.png'}


def classify_unassigned(row):
    """Path-based triage, not a claim that the image itself has been reviewed."""
    legacy = row.get('legacy')
    if legacy:
        if legacy.startswith('recipe/'):
            return 'legacy_recipe_review'
        if legacy.startswith('flags/') or legacy in SUPPORT:
            return 'legacy_support_reference'
        return 'legacy_other_review'
    parts = urlsplit(row.get('source_url') or '').path.strip('/').split('/')
    if parts[:2] == ['drivesync', 'bridgearamp']:
        return 'construction_bridge_or_incline'
    return SOURCE_ROLES.get(parts[0], 'unclassified_source_review')


def signature(kind, group):
    """Include mappings, bytes and source URLs; changed evidence invalidates a review."""
    return dict(kind=kind, sha256=group['sha256'],
                category=group.get('category', ''), name=group.get('name', ''),
                style=group.get('style', ''),
                assets=sorted([a['asset'], a.get('source_url') or '', a.get('legacy') or '']
                              for a in group['assets']),
                references=sorted([a['asset'], r['category'], r['name'], r['style'], r.get('variant') or '']
                                  for a in group['assets'] for r in a['references']))


def review_key(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def review_groups(report, ledger=None):
    if ledger is None:
        ledger = json.loads(LEDGER.read_text(encoding='utf-8'))
    if ledger.get('schema') != 1:
        raise ValueError('Unknown artwork review ledger schema')
    index = {}
    for record in ledger['records']:
        key = review_key(record['signature'])
        if (key in index or record['status'] not in ('source_reviewed', 'visually_reviewed')
                or record['decision'] not in ('retain_distinct', 'correction_required')
                or not record['evidence'].strip()):
            raise ValueError('Invalid or duplicate artwork review record')
        if record['status'] == 'visually_reviewed' and not record.get('visual_reference'):
            raise ValueError('Visual review requires an independent reference')
        index[key] = record
    used = set()
    counts = Counter()
    for kind, field in (('cross_collectible', 'cross_collectible_duplicates'),
                        ('variation', 'variation_collisions'),
                        ('authenticity', 'authenticity_collisions')):
        for group in report[field]:
            sig = signature(kind, group)
            key = review_key(sig)
            record = index.get(key)
            group['review'] = (dict(status=record['status'], decision=record['decision'],
                                    evidence=record['evidence'],
                                    visual_reference=record.get('visual_reference'))
                               if record else dict(status='pending', decision='retain_distinct'))
            if record:
                used.add(key)
            counts[group['review']['status']] += 1
    for row in report['unassigned_assets']:
        row['source_role'] = classify_unassigned(row)
    report['unassigned_source_roles'] = dict(sorted(Counter(
        row['source_role'] for row in report['unassigned_assets']).items()))
    report['collision_review_summary'] = dict(counts)
    report['stale_review_records'] = [index[k]['signature'] for k in sorted(index.keys()-used)]
    return report


def authenticity_pairs(art, assets):
    """Compare genuine and counterfeit by collectible and image style, not filename."""
    pairs = []
    for name, entries in sorted(art['items'].get('art', {}).items()):
        styles = defaultdict(set)
        for entry in entries:
            styles[entry['style']].add(entry['asset'])
        for fake_style, counterfeit in sorted(styles.items()):
            if not fake_style.startswith('counterfeit_'):
                continue
            style = fake_style.removeprefix('counterfeit_')
            genuine = styles.get(style, set())
            pairs.append(dict(name=name, style=style,
                              genuine=[dict(asset=a, sha256=assets[a]['sha256']) for a in sorted(genuine)],
                              counterfeit=[dict(asset=a, sha256=assets[a]['sha256']) for a in sorted(counterfeit)],
                              status='comparison_pending' if genuine else 'missing_genuine_reference'))
    return pairs
