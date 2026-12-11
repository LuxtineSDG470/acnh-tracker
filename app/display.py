"""Independent display rules for seasonal collections and card detail labels.

The database keeps original catalog values. Presentation-only normalization
happens here so upgrading the interface never rewrites a user's catalog.
"""
from __future__ import annotations

import re
from datetime import datetime
from typing import Any
from functools import lru_cache
from . import entity_schema as schema

FISH_SHADOW_NAMES = schema.FISH_SHADOW_NAMES

DIY_TYPE_NAMES = schema.DIY_TYPE_NAMES
# The imported calendar is a 12-character January-to-December bitset.
YEAR_ROUND = '1' * 12
ALL_MONTHS = 0xFFF
TIME_SPAN = re.compile(r'(\d{1,2})\s*(AM|PM)\s*[-\u2013\u2014]\s*(\d{1,2})\s*(AM|PM)', re.IGNORECASE)


@lru_cache(maxsize=4096)
def _month_mask(value):
    return int(value[::-1],2) if set(value)<= {'0','1'} else None


def month_mask(value):
    """January is bit 0; missing/invalid data is distinct from zero."""
    return _month_mask(value) if isinstance(value,str) and len(value)==12 else None


def month_string(mask):
    if mask is None:
        return None
    if type(mask) is not int or not 0<=mask<=ALL_MONTHS:
        raise ValueError('Invalid month mask')
    return f'{mask:012b}'[::-1]


@lru_cache(maxsize=512)
def _indexed_entity(payload, category):
    # Local import: the encoder also uses the raw availability projection.
    from .entity_codec import decode_compact
    try:
        decoded=decode_compact(payload)
        if decoded['category']==category and decoded['version']==schema.VERSION:
            return decoded
    except (ValueError,KeyError,TypeError):
        pass
    return None


@lru_cache(maxsize=512)
def encoded_months(payload, category):
    entity=_indexed_entity(payload,category)
    values=entity['values'] if entity is not None else {}
    if all(key in values for key in schema.MONTHS):
        return tuple((values[key],month_string(values[key])) for key in schema.MONTHS)
    return None


# Only fields with a lossless display projection participate. Habitat bits
# are not a substitute for arbitrary location text or island requirements.
_DISPLAY_FIELDS=frozenset(('habitat','weather','movement','rarity','shadow','catches',
                          'species','forgery','recipes_to_unlock','material_stack','material_sell','exchange_price'))
_CRITTER_LABELS={'habitat':{value:label for label,value in schema.HABITATS.items()},
                 'shadow':dict(enumerate(FISH_SHADOW_NAMES.values(),1))}


def indexed_subtype(category, metadata, payload):
    """Return a verified original subtype label, or None for fallback."""
    if not isinstance(payload,bytes) or category not in schema.SUBTYPES:
        return None
    entity=_indexed_entity(payload,category)
    if not entity or not entity['subtype']:
        return None
    key,choices=schema.SUBTYPES[category]
    label=choices[entity['subtype']-1]
    return label if metadata.get(key)==label else None


def indexed_display_fields(category, metadata, payload):
    """Accepted field -> (encoded value, display value), never infer unknowns."""
    if not isinstance(payload,bytes) or category not in schema.INDEXED_DISPLAY_CATEGORIES:
        return {}
    entity=_indexed_entity(payload,category)
    if entity is None:
        return {}
    accepted={}
    for field,value in entity['values'].items():
        if value is None or field not in _DISPLAY_FIELDS:
            continue
        method,key,arg=schema.EXTRACTORS[field]
        raw=metadata.get(key)
        if method=='mapping':
            if not isinstance(raw,str) or arg.get(raw)!=value:
                continue
            label=_CRITTER_LABELS[field][value]
        elif method=='enum':
            label=arg[value-1]
            if not isinstance(raw,str) or raw!=label:
                continue
        elif method=='boolean':
            if type(raw) is not bool or int(raw)!=value:
                continue
            label=bool(value)
        else:
            # Preserve formatted strings, booleans and other legacy values.
            if type(raw) is not int or raw!=value:
                continue
            label=value
        accepted[field]=(value,label)
    return accepted


def indexed_critter_fields(category, metadata, payload):
    return indexed_display_fields(category,metadata,payload) if category in schema.CRITTERS else {}


def availability_mask(metadata, hemisphere, *, payload=None, category=None, verified=False):
    # Only callers that checked the source stamp may bypass the raw value.
    if isinstance(payload,bytes) and category in schema.CRITTERS and hemisphere in ('north','south'):
        encoded=encoded_months(payload,category)
        if encoded is not None and verified:
            return encoded[hemisphere=='south'][0]
    else:
        encoded=None
    months=metadata.get('months')
    raw=months.get(hemisphere) if isinstance(months,dict) else None
    if encoded is not None:
        mask,canonical=encoded[hemisphere=='south']
        if raw==canonical:
            return mask
    return month_mask(raw)


def item_availability_mask(item, hemisphere):
    return availability_mask(item['meta'],hemisphere,payload=item.get('entity_payload'),
                             category=item.get('category'),verified=item.get('entity_verified',False))


def available_months(metadata: dict[str, Any], hemisphere: str) -> str | None:
    return month_string(availability_mask(metadata,hemisphere))


def season_edges(mask):
    """Rotating 12-bit neighbors identify season starts and ends."""
    return (mask & ~((mask<<1)|(mask>>11)),
            mask & ~((mask>>1)|(mask<<11)))


def season_badges(mask, month):
    if mask is None or month not in range(1,13):
        return dict(year_round=False,new=False,leaving=False,seasonal=False)
    bit=1<<(month-1)
    new,leaving=season_edges(mask)
    return dict(year_round=mask==ALL_MONTHS,seasonal=bool(mask&bit) and mask!=ALL_MONTHS,
                new=bool(new&bit),leaving=bool(leaving&bit))


def calendar_badges(metadata: dict[str, Any], hemisphere: str, selected_month: int) -> dict[str, bool]:
    return season_badges(availability_mask(metadata,hemisphere),selected_month)


def matches_season(mask,month,season):
    """Unknown data stays visible in ordinary filters, not new/leaving."""
    if mask is None or month is None:
        return season not in ('new','leaving')
    bit=1<<(month-1)
    if season in ('new','leaving'):
        return bool(season_edges(mask)[season=='leaving']&bit)
    return bool(mask&bit)


def remaining_months(mask,month_index):
    """Number of consecutive future months; year-round retains sentinel 12."""
    if mask is None:
        return 0
    if mask==ALL_MONTHS:
        return 12
    shift=month_index+1
    future=((mask>>shift)|(mask<<(12-shift)))&ALL_MONTHS
    # Adding one flips exactly the consecutive low-order ones and the next zero.
    return (future^(future+1)).bit_length()-1


def _clock(hour: str, meridiem: str) -> int | None:
    n = int(hour)
    if n < 1 or n > 12:
        return None
    return (n % 12) + (12 if meridiem.upper() == 'PM' else 0)


def daily_windows(raw: Any) -> list[list[int]]:
    """Parse an item's daily catch hours into half-open minute intervals."""
    if not isinstance(raw, str):
        return []
    if raw.strip().casefold() == 'all day':
        return [[0, 1440]]
    result = []
    for start_hour, start_meridiem, end_hour, end_meridiem in TIME_SPAN.findall(raw):
        start = _clock(start_hour, start_meridiem)
        end = _clock(end_hour, end_meridiem)
        if start is None or end is None or start == end:
            continue
        begin, stop = start * 60, end * 60
        if begin < stop:
            result.append([begin, stop])
        else:
            result.extend([[begin, 1440], [0, stop]])
    return result


def hours_by_month(metadata, hemisphere):
    overrides=metadata.get('time_by_month', {}).get(hemisphere, {})
    return [overrides.get(str(m),metadata.get('time','')) for m in range(1,13)]


def schedule_for_mask(mask, hours):
    return [daily_windows(raw) if mask is not None and mask & (1<<i) else []
            for i,raw in enumerate(hours)]


def catch_schedule(metadata: dict[str, Any], hemisphere: str) -> list[list[list[int]]]:
    """Twelve month-specific daily schedules shared by server and browser."""
    return schedule_for_mask(availability_mask(metadata,hemisphere),hours_by_month(metadata,hemisphere))


def window_active(windows, minute):
    """Half-open catch intervals, shared by collection and dashboard."""
    return any(start <= minute < end for start, end in windows)


def currently_catchable(metadata: dict[str, Any], hemisphere: str, now: datetime) -> bool:
    """Season and hours only; actual island weather/unlocks are not observed."""
    minute = now.hour * 60 + now.minute
    return window_active(catch_schedule(metadata, hemisphere)[now.month-1], minute)


def prepare_card_availability(item, category, hemisphere, moment, selected_month):
    """Selected calendar badges and current real-time catch status are independent."""
    mask=item_availability_mask(item,hemisphere)
    item['badges']=season_badges(mask,selected_month)
    if category in schema.CRITTERS:
        schedule=schedule_for_mask(mask,hours_by_month(item['meta'],hemisphere))
        item.update(catch_schedule=schedule,available_now=window_active(
            schedule[moment.month-1],moment.hour*60+moment.minute))


def display_metadata(category: str, original: dict[str, Any], *, payload=None,
                     indexed=None) -> dict[str, Any]:
    """Prepare readable labels without mutating catalog records."""
    metadata = dict(original)
    if indexed is None:
        indexed=indexed_display_fields(category,original,payload)
    subtype=indexed_subtype(category,original,payload)
    if subtype is not None:
        metadata[schema.SUBTYPES[category][0]]=subtype
    for field,(_,label) in indexed.items():
        metadata[schema.EXTRACTORS[field][1]]=label
    if category == 'fish' and 'shadow' not in indexed:
        value = metadata.get('size')
        if isinstance(value, str):
            metadata['size'] = FISH_SHADOW_NAMES.get(value, value)
    if category == 'fossil' and isinstance(metadata.get('type'), str):
        metadata['type'] = metadata['type'].replace('_', ' ').title()
    if category == 'diy':
        kind = metadata.get('type')
        if isinstance(kind, str):
            metadata['type'] = DIY_TYPE_NAMES.get(kind, kind)
        value = metadata.get('size')
        if isinstance(value, dict):
            width, height = value.get('width'), value.get('height')
            if isinstance(width, int) and isinstance(height, int):
                metadata['size'] = f'{width} × {height}'
            else:
                metadata.pop('size', None)
    return metadata


def configure_presentation(env):
    """Register the same schema for Flask and standalone template rendering."""
    env.globals.update(card_fields=schema.CARD_FIELDS,
                       card_actions={'':schema.DEFAULT_CARD_ACTION,**schema.CARD_ACTIONS},
                       default_card_action=schema.DEFAULT_CARD_ACTION,
                       card_placeholders=schema.CARD_PLACEHOLDERS,
                       recipe_icons=schema.RECIPE_ICONS,
                       critter_categories=schema.CRITTERS,
                       filter_schema=schema.FILTER_SCHEMA,
                       expanded_source_categories=schema.NEW_SHEETS)
