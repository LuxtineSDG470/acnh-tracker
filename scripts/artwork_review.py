"""Maintainer-only artwork review evidence. Never writes catalog or user data."""
from collections import Counter, defaultdict
import json
import re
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


def validate_cross_disposition(record):
    """A reviewed collision disposition is narrower than visual certification."""
    detail = record.get('cross_disposition')
    if detail is None:
        return
    sig = record['signature']
    if (sig['kind'] != 'cross_collectible' or record['decision'] != 'retain_distinct'
            or not detail.get('run') or not detail.get('artifact')
            or not re.fullmatch(r'group-[0-9]+\.png', detail.get('preview', ''))
            or not re.fullmatch(r'[a-f0-9]{64}', detail.get('preview_sha256', ''))
            or not detail.get('observation') or not detail.get('scope')
            or not detail.get('references') or not all(
                isinstance(url, str) and url.startswith('https://') for url in detail['references'])):
        raise ValueError('Invalid cross-collectible disposition evidence')
    if detail['kind'] == 'hidden_fallback':
        if not (sig['references'] and all(r[1]=='miles' and r[3]=='original' for r in sig['references'])
                and all(a[2].endswith('-game_icon_fallback.png') for a in sig['assets'])):
            raise ValueError('Hidden fallback evidence requires legacy Nook Miles icon mappings')
    elif detail['kind'] == 'shared_tool_icon':
        if not (sig['references'] and all(r[1]=='goods' and r[3]=='item' for r in sig['references'])
                and len({r[2] for r in sig['references']}) > 1):
            raise ValueError('Shared tool evidence requires distinct tool identities')
    else:
        raise ValueError('Unknown cross-collectible disposition')


def validate_variation_disposition(record):
    detail = record.get('variation_disposition')
    if detail is None:
        return
    sig = record['signature']
    labels = sorted({r[4] for r in sig['references']
                     if r[1:4] == [sig['category'], sig['name'], sig['style']] and r[4]})
    parts = [label.split(' / ') for label in labels]
    if (sig['kind'] != 'variation' or record['decision'] != 'retain_distinct'
            or len(labels) < 2 or any(len(p) != 2 for p in parts)
            or labels != detail.get('labels')
            or not detail.get('run') or not detail.get('artifact')
            or not re.fullmatch(r'group-[0-9]+\.png', detail.get('preview', ''))
            or not re.fullmatch(r'[a-f0-9]{64}', detail.get('preview_sha256', ''))
            or not detail.get('scope') or not detail.get('observation')
            or not detail.get('references') or not all(
                isinstance(url, str) and url.startswith('https://') for url in detail['references'])):
        raise ValueError('Invalid variation disposition evidence')
    bases = sorted({p[0] for p in parts})
    patterns = sorted({p[1] for p in parts})
    expected = 'shared_primary_preview' if len(bases) == 1 else 'cross_color_unresolved'
    if (detail.get('kind') != expected or detail.get('base_colors') != bases
            or detail.get('patterns') != patterns):
        raise ValueError('Variation disposition does not match source labels')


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
        validate_cross_disposition(record)
        validate_variation_disposition(record)
        index[key] = record
    used = set()
    counts = Counter()
    cross_counts = Counter()
    variation_counts = Counter()
    variation_labels = set()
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
            if kind == 'cross_collectible':
                disposition = record.get('cross_disposition') if record else None
                expected = 'hidden_miles_fallback' if disposition and disposition['kind']=='hidden_fallback' else 'review_required'
                if disposition and group.get('reason') == expected:
                    group['review']['cross_disposition'] = disposition
                    cross_counts[disposition['kind']] += 1
                else:
                    cross_counts['pending'] += 1
            if kind == 'variation':
                disposition = record.get('variation_disposition') if record else None
                if disposition and sorted(group['labels']) == disposition['labels']:
                    group['review']['variation_disposition'] = disposition
                    variation_counts[disposition['kind']] += 1
                    variation_labels.update((group['category'], group['name'], label)
                                            for label in disposition['labels'])
                else:
                    variation_counts['pending'] += 1
            counts[group['review']['status']] += 1
    for row in report['unassigned_assets']:
        row['source_role'] = classify_unassigned(row)
    report['unassigned_source_roles'] = dict(sorted(Counter(
        row['source_role'] for row in report['unassigned_assets']).items()))
    report['collision_review_summary'] = dict(counts)
    report['cross_collectible_disposition_summary'] = dict(sorted(cross_counts.items()))
    report['cross_collectible_disposition_complete'] = cross_counts['pending'] == 0
    report['variation_disposition_summary'] = dict(sorted(variation_counts.items()))
    report['variation_disposition_labels'] = len(variation_labels)
    report['variation_disposition_triage_complete'] = variation_counts['pending'] == 0
    report['variation_disposition_resolved'] = (variation_counts['pending'] == 0
                                                and variation_counts['cross_color_unresolved'] == 0)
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
