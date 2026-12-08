"""Compact Island Today projections; reuse the existing calendar and catch rules."""
from datetime import timedelta
import json
from pathlib import Path
from .display import catch_schedule, calendar_badges, display_metadata, available_months, YEAR_ROUND, window_active
from .events import occurrences
from .catalog import CATEGORIES, EXPANDED

# Shared section definitions for server rendering and browser customization.
SECTIONS = tuple(map(tuple, json.loads((Path(__file__).parent / 'static/dashboard-sections.json').read_text(encoding='utf-8'))))
CRITTERS = ('fish', 'bugs', 'deepsea')


SECTION_IDS = tuple(key for key, _, _ in SECTIONS)


def default_layout():
    return dict(order=list(SECTION_IDS), hidden=[])


def valid_layout(layout):
    # Accept the retired collapse field from older browsers/backups, but never
    # retain it in the current layout. Visibility and order are independent.
    if not isinstance(layout, dict) or set(layout) not in ({'order', 'hidden'}, {'order', 'hidden', 'open'}):
        return False
    for values in layout.values():
        if (not isinstance(values, list) or len(values) > len(SECTION_IDS)
                or any(not isinstance(v, str) or v not in SECTION_IDS for v in values)
                or len(set(values)) != len(values)):
            return False
    return set(layout['order']) == set(SECTION_IDS)


def canonical_layout(layout):
    return {key: layout[key] for key in ('order', 'hidden')} if valid_layout(layout) else None


def layout_state(db, uid):
    row = db.execute('SELECT dashboard_layout, dashboard_revision FROM users WHERE id=?', (uid,)).fetchone()
    try:
        layout = json.loads(row['dashboard_layout']) if row['dashboard_layout'] else None
    except (ValueError, TypeError):
        layout = None
    return dict(layout=canonical_layout(layout), revision=row['dashboard_revision'])


def save_layout(db, uid, layout, revision):
    """Compare-and-swap prevents a delayed browser from overwriting newer settings."""
    if not valid_layout(layout) or type(revision) is not int or not 0 <= revision < 2**53-1:
        raise ValueError('Invalid dashboard layout or revision')
    layout = canonical_layout(layout)
    with db:
        changed = db.execute('''UPDATE users SET dashboard_layout=?, dashboard_revision=dashboard_revision+1
            WHERE id=? AND dashboard_revision=?''', (json.dumps(layout, separators=(',', ':')), uid, revision)).rowcount
        state = layout_state(db, uid)
    return bool(changed) or state['layout'] == layout, state


def event_windows(day, hemisphere):
    # Include the previous year's carryovers and next year's early events.
    return sorted((r for year in range(day.year-1, day.year+2)
                   for r in occurrences(year, hemisphere) if r['group'] in ('island','shopping','season')),
                  key=lambda r: (r['start'], r['end'], r['title'], r['key']))


# Legacy names can still occur in imported/restored catalogs. Keep this single
# compatibility mapping; the current bundled catalog uses three tiers.
RARITY_RANK = {name: i for i, name in enumerate(('Unknown', 'Common', 'Fairly Common', 'Uncommon', 'Scarce', 'Rare', 'Very Rare'))}


def season_remaining(months, month):
    """Consecutive future months in this season; 12 represents year-round."""
    if months == YEAR_ROUND:
        return 12
    remaining = 0
    if months:
        while remaining < 11 and months[(month + remaining + 1) % 12] == '1':
            remaining += 1
    return remaining


def collection_progress(db, uid):
    """All category totals in one query; ignore retired/orphan checkmarks."""
    counts = {category: (total, owned) for category, total, owned in db.execute(
        """SELECT c.category, COUNT(*), COUNT(o.name) FROM catalog_items c
           LEFT JOIN owned_items o ON o.category=c.category AND o.name=c.name AND o.user_id=?
           GROUP BY c.category""", (uid,))}
    return {cat: dict(total=total, owned=owned, percent=round(100*owned/total) if total else 0)
            for cat in CATEGORIES for total, owned in [counts.get(cat, (0, 0))]}


def overview_totals(stats):
    main = [value for cat, value in stats.items() if cat in ('fish','bugs','deepsea','fossil','art')]
    owned = sum(value['owned'] for value in main)
    total = sum(value['total'] for value in main)
    return dict(owned=owned, total=total, percent=round(100 * owned / total) if total else 0)


def critter_entry(category, name, metadata, hemisphere):
    meta = display_metadata(category, metadata)
    fields = [('location', 'Where'), ('size', 'Shadow'), ('rarity', 'Rarity'), ('movement', 'Movement')]
    if category == 'deepsea' and not meta.get('location'):
        meta['location'] = 'Sea (diving)'
    allowed = {'fish': {'location', 'size', 'rarity'}, 'bugs': {'location', 'rarity'},
               'deepsea': {'location', 'size', 'rarity', 'movement'}}.get(category, set())
    details = [dict(label=label, value=meta[key]) for key, label in fields
               if key in allowed and isinstance(meta.get(key), str)
               and meta[key].strip().casefold() not in ('', 'unknown', 'n/a')]
    months = available_months(metadata, hemisphere)
    rarity = meta.get('rarity', 'Unknown')
    return dict(category=category, name=name, details=details, schedule=catch_schedule(metadata, hemisphere),
                months=months, rarity=rarity, rarity_rank=RARITY_RANK.get(rarity, 0),
                season_remaining=[season_remaining(months, i) for i in range(12)],
                hours_by_month=[metadata.get('time_by_month', {}).get(hemisphere, {}).get(str(m), metadata.get('time', '')) for m in range(1,13)],
                leaving=[calendar_badges(metadata, hemisphere, m)['leaving'] for m in range(1,13)])


def section_rows(model, day):
    """Server-rendered fallback, mirrored by the browser using the same schedules."""
    rows = {key: [] for key in SECTION_IDS if key != "catch"}
    today, horizon = day.isoformat(), (day + timedelta(days=7)).isoformat()
    for event in model['events']:
        if event['start'] <= today <= event['end']:
            key = {'island':'today','shopping':'shopping','season':'season'}[event['group']]
            rows[key].append(event)
        elif today < event['start'] <= horizon:
            rows['upcoming'].append(event)
    for item in model['critters']:
        if item['leaving'][day.month-1]:
            rows['leaving'].append(item)
    return rows


def catch_recommendations(model, day, minute):
    """Three missing in-season creatures per category, seasonal before year-round.

    Count consecutive *future* months in the current season, not the total
    months across separate seasons. Within each seasonal/year-round group,
    active windows rank before later today, then windows already closed.
    """
    month = day.month - 1
    result = {category: [] for category in CRITTERS}
    for item in model['critters']:
        windows = item['schedule'][month]
        if not windows or item['category'] not in result:
            continue
        active = window_active(windows, minute)
        later = any(start > minute for start, _ in windows)
        remaining = item['season_remaining'][month]
        season = ('Year-round' if remaining == 12 else 'Leaving this month' if remaining == 0
                  else f'{remaining} month{"s" if remaining != 1 else ""} left after this month')
        status = 'Available now' if active else 'Later today' if later else 'Hours ended today'
        row = dict(item, active=active, months_left=remaining, catch_status=status,
                   note=f'{status} · {season}', catch_hours=item['hours_by_month'][month])
        result[item['category']].append(row)
    for category, items in result.items():
        items.sort(key=lambda i: (i['months_left'] == 12, {'Available now': 0, 'Later today': 1, 'Hours ended today': 2}[i['catch_status']], i['months_left'], -i['rarity_rank'], i['name'].casefold(), i['name']))
        result[category] = items[:3]
    return result


def visibility_modes(raw):
    try:
        values = json.loads(raw) if raw else {}
    except (ValueError, TypeError):
        values = {}
    if not isinstance(values, dict):
        values = {}
    return {cat: values.get(cat) if values.get(cat) in ('show', 'hide', 'auto') else ('hide' if cat in EXPANDED else 'auto') for cat in CATEGORIES}


def collection_visibility(stats, modes):
    return {cat: modes.get(cat) == 'show' or (modes.get(cat, 'auto') != 'hide' and
            (not st['total'] or st['owned'] < st['total'])) for cat, st in stats.items()}
