"""Deterministic catalog reconciliation; permanent storage keys never change."""
import hashlib
import json
from pathlib import Path

from .catalog import CATEGORIES
from .display import available_months, catch_schedule
from .identity import permanent_id

POLICY_VERSION = '0.2'
SOURCE_FILES = ('catalog.json', 'spreadsheet-catalog.json', 'catalog-corrections.json',
                'diy-corrections.json', 'rarity-corrections.json')
CRITTERS = frozenset(('fish', 'bugs', 'deepsea'))
# Source-owned fields are distinct from curated display/acquisition metadata.
SOURCE_FIELDS = frozenset(('catches','spreadsheet_id','game_id','description',
    'achievement_criteria','achievement_tiers','achievement_description','spawn_rates',
    'catch_difficulty','vision','official_name','display_name','full_name','fossil_group',
    'real_name','artist_credit','forgery','spreadsheet_source_notes','workbook_fields','game_version'))
# These source descriptions add specific constraints or instructions absent
# from the old generic locations. Retain the curated wording for other conflicts.
BUG_LOCATION_UPDATES = frozenset(('Bagworm','Brown cicada','Cicada shell','Evening cicada',
    'Giant cicada','Robust cicada','Walker cicada','Spider','Fly','Mole cricket'))


def version(bundle):
    digest = hashlib.sha256()
    for name in SOURCE_FILES:
        path = bundle/name
        digest.update(name.encode()+b'\0')
        if path.is_file():
            digest.update(hashlib.sha256(path.read_bytes()).digest())
    return POLICY_VERSION + ':' + digest.hexdigest()


def present(value):
    return value is not None and value != '' and value != [] and value != {}


def complete_schedule(meta):
    try:
        overrides = meta.get('time_by_month', {})
        if not isinstance(overrides, dict):
            return False
        for hemi in ('north','south'):
            months = available_months(meta, hemi)
            if not months or '1' not in months or not isinstance(overrides.get(hemi, {}), dict):
                return False
            if not all(bool(w) == (m == '1') for m,w in zip(months,catch_schedule(meta,hemi))):
                return False
        return True
    except (TypeError, ValueError, AttributeError):
        return False


def validate_records(records, *, workbook_details_schema=None):
    if workbook_details_schema not in (None, 1):
        raise ValueError('Unsupported workbook details schema')
    if not isinstance(records, list) or len(records) > 20000:
        raise ValueError('Invalid spreadsheet catalog')
    keys = set()
    for row in records:
        key = row['category'], row['name']
        if key[0] not in CATEGORIES or not isinstance(key[1], str) or not 0 < len(key[1]) <= 200 or key in keys:
            raise ValueError(f'Invalid or duplicate catalog identity: {key}')
        keys.add(key)
        meta = row['metadata']
        if not isinstance(meta, dict):
            raise ValueError(f'Invalid metadata for {key}')
        fields = meta.get('workbook_fields')
        if fields is not None and (
            not isinstance(fields, dict) or any(
                not isinstance(label, str) or not label or not isinstance(values, list)
                or not values or any(not isinstance(v, str) or not v or v.startswith('=') for v in values)
                for label, values in fields.items()
            )
        ):
            raise ValueError(f'Invalid workbook fields for {key}')
        if workbook_details_schema == 1 and (
            not fields or not meta.get('spreadsheet_id')
            or meta['spreadsheet_id'] not in fields.get('Unique Entry ID', [])
        ):
            raise ValueError(f'Missing source identity or workbook details for {key}')
        if 'price' in row and row['price'] is not None and (type(row['price']) is not int or row['price'] < 0):
            raise ValueError(f'Invalid catalog price for {key}')
        if 'position' in row and (type(row['position']) is not int or row['position'] < 0):
            raise ValueError(f'Invalid catalog position for {key}')
        if 'catches' in meta and (type(meta['catches']) is not int or meta['catches'] < 0):
            raise ValueError(f'Invalid catch prerequisite for {key}')
        if key[0] in CRITTERS and 'months' in meta and not complete_schedule(meta):
            raise ValueError(f'Invalid spreadsheet catch schedule for {key}')
    return keys


def merge_metadata(key, current, patch, revision):
    """Prefer verified spreadsheet fields; preserve curated corrections and raw evidence."""
    result = dict(current)
    for field, value in patch.items():
        if field in ('months','time','time_by_month') and key[0] in CRITTERS:
            continue
        if not present(value) and value not in (False,0):
            continue
        if field in SOURCE_FIELDS or not present(result.get(field)):
            result[field] = value
    if key[0] == 'bugs' and key[1] in BUG_LOCATION_UPDATES and present(patch.get('location')):
        result['location'] = patch['location']
    if key[0] in CRITTERS and complete_schedule(patch):
        for field in ('months','time','time_by_month'):
            result[field] = patch.get(field, {})
    result['spreadsheet'] = patch
    result['collectible_id'] = permanent_id(*key)
    result['catalog_revision'] = revision
    return result
