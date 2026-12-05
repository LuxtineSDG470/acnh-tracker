"""Compact Island Today projections; reuse the existing calendar and catch rules."""
from datetime import timedelta
from .display import catch_schedule, calendar_badges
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


def event_windows(day, hemisphere):
    # Include the previous year's carryovers and next year's early events.
    return sorted((r for year in range(day.year-1, day.year+2)
                   for r in occurrences(year, hemisphere)),
                  key=lambda r: (r['start'], r['end'], r['title'], r['key']))


def critter_entry(category, name, metadata, hemisphere):
    return dict(category=category, name=name, schedule=catch_schedule(metadata, hemisphere),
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
