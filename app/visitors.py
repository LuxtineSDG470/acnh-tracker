"""Visitor reminders, not predictions of an island's random visitor assignments.
Sources: https://nookipedia.com/wiki/Special_Character (New Horizons section),
https://nookipedia.com/wiki/Live_performance, https://nookipedia.com/wiki/Boat_tour,
https://nookipedia.com/wiki/Pascal, https://www.thonky.com/animal-crossing-new-horizons/celeste.
Hours use the game's 5 AM day boundary; end values after midnight exceed 1440.
"""
from datetime import timedelta


def visitor(key, name, icon, kind, start, end, hours, description):
    return dict(key=key, name=name, icon=icon, kind=kind, start_minute=start,
                end_minute=end, visit_hours=hours, description=description)


DAISY = visitor('daisy', 'Daisy Mae', '🥬', 'scheduled', 300, 720, '5 AM – noon',
                'Turnips · roaming island · requires Nook’s Cranny.')
KK = visitor('kk', 'K.K. Slider', '🎸', 'scheduled', 300, 1440, '5 AM – midnight; requests from 6 PM',
             'Music at the plaza · after the first concert / three-star island.')
WEEKDAY = [
    visitor('redd', 'Redd', '🖼️', 'possible', 300, 1740, '5 AM – next day 5 AM', 'Art and furniture · boat at the northern beach · art donations unlocked.'),
    visitor('gulliver', 'Gulliver', '⚓', 'possible', 300, 1740, '5 AM – next day 5 AM', 'Stranded sailor on the beach · find communicator parts · Blathers has arrived.'),
    visitor('gullivarrr', 'Gullivarrr', '🏴‍☠️', 'possible', 300, 1740, '5 AM – next day 5 AM', 'Pirate on the beach · dive for his communicator · requires a wetsuit.'),
    visitor('leif', 'Leif', '🌱', 'possible', 300, 1320, '5 AM – 10 PM', 'Vegetable starts, flowers and shrubs · plaza · requires Nook’s Cranny.'),
    visitor('cj', 'C.J.', '🎣', 'possible', 300, 1740, '5 AM – next day 5 AM', 'Fish sales, challenges and models · roaming island · upgraded Resident Services.'),
    visitor('flick', 'Flick', '🦋', 'possible', 300, 1740, '5 AM – next day 5 AM', 'Bug sales and models · roaming island · upgraded Resident Services.'),
    visitor('kicks', 'Kicks', '👟', 'possible', 300, 1320, '5 AM – 10 PM', 'Shoes, socks and bags · plaza · requires Able Sisters.'),
    visitor('label', 'Label', '👗', 'possible', 300, 1440, '5 AM – midnight', 'Fashion challenge · plaza · requires Able Sisters.'),
    visitor('saharah', 'Saharah', '🧶', 'possible', 300, 1440, '5 AM – midnight', 'Rugs, wallpaper and flooring · roaming island · house upgrade required.'),
]
OTHER = [
    visitor('mabel', 'Mabel', '🧵', 'possible', 300, 1320, '5 AM – 10 PM', 'Early-game clothing stall · after Nook’s Cranny, before Able Sisters opens.'),
    visitor('harvey', 'Harvey', '📷', 'possible', 300, 1740, '5 AM – next day 5 AM', 'One-time introduction to Harv’s Island · after three resident houses are built.'),
    visitor('resetti', 'Mr. Resetti', '⛏️', 'possible', 300, 1740, 'During the game day', 'Occasional discounted Reset Service visit (version 3.0) · service must be unlocked.'),
    visitor('wisp', 'Wisp', '👻', 'possible', 1200, 1740, '8 PM – next day 5 AM', 'Evening ghost · recover spirit pieces for a reward.'),
]
CELESTE = visitor('celeste', 'Celeste', '⭐', 'possible', 1140, 1680, '7 PM – next day 4 AM', 'Space DIYs · eligible shooting-star nights · museum and upgraded Resident Services required.')
DAILY = [
    visitor('kappn', 'Kapp’n', '🚤', 'daily', 300, 1740, 'Daily, after unlock', 'Boat tours at the pier · after K.K.’s first concert · Nook Miles required.'),
    visitor('pascal', 'Pascal', '🦦', 'daily', 300, 1740, 'When diving for scallops', 'May trade a scallop for mermaid rewards or a pearl · once per day.'),
]
# Plaza events can displace the normal weekly performance. Preparations and
# shopping offers do not occupy the plaza and must not move the concert.
PLAZA_EVENTS = {'fishing', 'bug-off', 'fireworks', 'festivale', 'bunny', 'turkey', 'countdown'}


def visitor_calendar(day, events):
    blocked = {event['start'] for event in events if event['key'] in PLAZA_EVENTS}
    def concert(saturday):
        for offset in range(3):
            candidate = saturday + timedelta(days=offset)
            if candidate not in blocked:
                return candidate
        return None
    result = {}
    for offset in range(-2, 8):
        d = day + timedelta(days=offset)
        weekday = d.weekday()
        saturday = d - timedelta(days=(weekday - 5) % 7)
        kk = concert(saturday) == d
        entries = []
        if weekday == 6:
            entries.append(DAISY)
        if kk:
            entries.append(KK)
        if weekday < 5 and not kk and d not in blocked:
            entries.extend(WEEKDAY)
        entries.extend(v for v in OTHER if not (kk and v['key'] == 'harvey'))
        if not kk:
            entries.append(CELESTE)
        entries.extend(DAILY)
        result[d.isoformat()] = entries
    return result


def visitor_rows(model, day, minute):
    """Use the previous game day between midnight and 5 AM."""
    game_day = day - timedelta(days=1) if minute < 300 else day
    clock = minute + (1440 if minute < 300 else 0)
    rows = {'scheduled': [], 'other': []}
    for v in model.get('visitors', {}).get(game_day.isoformat(), []):
        kind = v['kind']
        if kind == 'daily':
            status = 'Daily opportunity · if unlocked / not yet used'
        elif clock < v['start_minute']:
            status = 'Scheduled later' if kind == 'scheduled' else 'Possible later'
        elif clock >= v['end_minute']:
            status = 'Scheduled hours ended' if kind == 'scheduled' else 'Usual hours ended'
        else:
            status = 'Scheduled now · if unlocked' if kind == 'scheduled' else 'Possible now · not confirmed'
        rows['scheduled' if kind == 'scheduled' else 'other'].append(dict(v, note=f"{status} · {v['visit_hours']} · {v['description']}"))
    return rows
