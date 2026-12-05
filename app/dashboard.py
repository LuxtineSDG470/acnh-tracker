"""Compact Island Today projections; reuse the existing calendar and catch rules."""
from datetime import timedelta
import json
from .display import catch_schedule, calendar_badges, display_metadata, available_months
from .events import occurrences

SECTIONS = (
    ('today', 'Happening today', '🎉'),
    ('catch', 'Available to catch', '🎣'),
    ('upcoming', 'Upcoming events', '📅'),
    ('shopping', 'Limited-time shopping', '🛍️'),
    ('season', 'Seasonal crafting', '🍂'),
    ('leaving', 'Leaving this month', '⏳'),
)
CRITTERS = ('fish', 'bugs', 'deepsea')


SECTION_IDS = tuple(key for key, _, _ in SECTIONS)


def default_layout():
    return dict(order=list(SECTION_IDS), hidden=[], open=['today'])


def valid_layout(layout):
    if not isinstance(layout, dict) or set(layout) != {'order', 'hidden', 'open'}:
        return False
    for values in layout.values():
        if (not isinstance(values, list) or len(values) > len(SECTION_IDS)
                or any(not isinstance(v, str) or v not in SECTION_IDS for v in values)
                or len(set(values)) != len(values)):
            return False
    return set(layout['order']) == set(SECTION_IDS)


def layout_state(db, uid):
    row = db.execute('SELECT dashboard_layout, dashboard_revision FROM users WHERE id=?', (uid,)).fetchone()
    try:
        layout = json.loads(row['dashboard_layout']) if row['dashboard_layout'] else None
    except (ValueError, TypeError):
        layout = None
    return dict(layout=layout if valid_layout(layout) else None, revision=row['dashboard_revision'])


def save_layout(db, uid, layout, revision):
    """Compare-and-swap prevents a delayed browser from overwriting newer settings."""
    if not valid_layout(layout) or type(revision) is not int or not 0 <= revision < 2**53-1:
        raise ValueError('Invalid dashboard layout or revision')
    with db:
        changed = db.execute('''UPDATE users SET dashboard_layout=?, dashboard_revision=dashboard_revision+1
            WHERE id=? AND dashboard_revision=?''', (json.dumps(layout, separators=(',', ':')), uid, revision)).rowcount
        state = layout_state(db, uid)
    return bool(changed) or state['layout'] == layout, state


def event_windows(day, hemisphere):
    # Include the previous year's carryovers and next year's early events.
    return sorted((r for year in range(day.year-1, day.year+2)
                   for r in occurrences(year, hemisphere)),
                  key=lambda r: (r['start'], r['end'], r['title'], r['key']))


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
    return dict(category=category, name=name, details=details, schedule=catch_schedule(metadata, hemisphere),
                months=available_months(metadata, hemisphere), rarity=meta.get('rarity', 'Unknown'),
                hours_by_month=[metadata.get('time_by_month', {}).get(hemisphere, {}).get(str(m), metadata.get('time', '')) for m in range(1,13)],
                leaving=[calendar_badges(metadata, hemisphere, m)['leaving'] for m in range(1,13)])


def section_rows(model, day, minute):
    """Server-rendered fallback, mirrored by the browser using the same schedules."""
    rows = {key: [] for key, _, _ in SECTIONS}
    today, horizon = day.isoformat(), (day + timedelta(days=7)).isoformat()
    for event in model['events']:
        if event['start'] <= today <= event['end']:
            key = {'island':'today','shopping':'shopping','season':'season'}[event['group']]
            rows[key].append(event)
        elif today < event['start'] <= horizon:
            rows['upcoming'].append(event)
    for item in model['critters']:
        if any(start <= minute < end for start, end in item['schedule'][day.month-1]):
            rows['catch'].append(item)
        if item['leaving'][day.month-1]:
            rows['leaving'].append(item)
    return rows


RARITY_RANK = {name: i for i, name in enumerate(('Unknown', 'Common', 'Fairly Common', 'Uncommon', 'Scarce', 'Rare', 'Very Rare'))}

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
        active = any(start <= minute < end for start, end in windows)
        later = any(start > minute for start, _ in windows)
        months = item['months']
        remaining = 0
        if months == '111111111111':
            remaining = 12
        elif months:
            while remaining < 11 and months[(month + remaining + 1) % 12] == '1':
                remaining += 1
        season = ('Year-round' if remaining == 12 else 'Leaving this month' if remaining == 0
                  else f'{remaining} month{"s" if remaining != 1 else ""} left after this month')
        status = 'Available now' if active else 'Later today' if later else 'Hours ended today'
        row = dict(item, active=active, months_left=remaining, catch_status=status,
                   note=f'{status} · {season}', catch_hours=item['hours_by_month'][month])
        result[item['category']].append(row)
    for category, items in result.items():
        items.sort(key=lambda i: (i['months_left'] == 12, {'Available now': 0, 'Later today': 1, 'Hours ended today': 2}[i['catch_status']], i['months_left'], -RARITY_RANK.get(i['rarity'], 0), i['name'].casefold(), i['name']))
        result[category] = items[:3]
    return result
