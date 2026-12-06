"""Per-account collection changes; UTC epoch milliseconds, never local wall time."""
from __future__ import annotations

import time
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

SCHEMA = '''CREATE TABLE IF NOT EXISTS collection_history (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    category TEXT NOT NULL, name TEXT NOT NULL,
    changed_at INTEGER NOT NULL, legacy INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY(user_id, category, name));'''
HISTORY_SORTS = ('collected_recent', 'collected_oldest', 'changed_recent')


def now_ms():
    return time.time_ns() // 1_000_000


def initialize_history(db):
    db.execute(SCHEMA)
    db.execute('''INSERT OR IGNORE INTO collection_history
        SELECT user_id, category, name, ?, 1 FROM owned_items''', (now_ms(),))


def valid_stamp(value, now=None):
    """Accept original device interaction time, but not implausible future dates."""
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        return None
    try:
        stamp = int(value)
    except (ValueError, OverflowError):
        return None
    return stamp if 0 < stamp <= (now if now is not None else now_ms()) + 300000 else None


def state(db, uid, category, name):
    key = (uid, category, name)
    owned = bool(db.execute('SELECT 1 FROM owned_items WHERE user_id=? AND category=? AND name=?', key).fetchone())
    history = db.execute('SELECT changed_at,legacy FROM collection_history WHERE user_id=? AND category=? AND name=?', key).fetchone()
    return dict(owned=owned, changed_at=history[0] if history else None, legacy=bool(history[1]) if history else False)


def write_history(db, uid, category, name, stamp, legacy=False):
    db.execute('''INSERT INTO collection_history VALUES(?,?,?,?,?)
        ON CONFLICT(user_id,category,name) DO UPDATE SET changed_at=excluded.changed_at,legacy=excluded.legacy''',
        (uid, category, name, stamp, int(legacy)))


def set_owned(db, uid, category, name, owned, stamp=None, expected=None):
    """Caller holds a write transaction. Retry/no-op never changes the date."""
    old = state(db, uid, category, name)
    stamp = valid_stamp(stamp) or now_ms()
    if expected is not None and old['changed_at'] != expected:
        return old | {'conflict': True}
    if old['owned'] == owned:
        return old
    if old['changed_at'] is not None and not old['legacy'] and stamp < old['changed_at']:
        return old | {'conflict': True}
    key = (uid, category, name)
    if owned:
        db.execute('INSERT OR IGNORE INTO owned_items VALUES(?,?,?)', key)
    else:
        db.execute('DELETE FROM owned_items WHERE user_id=? AND category=? AND name=?', key)
    # Maintain a strictly increasing revision even for same-millisecond changes.
    stamp = max(stamp, (old['changed_at'] or 0) + 1) if not old['legacy'] else stamp
    write_history(db, *key, stamp)
    return dict(owned=owned, changed_at=stamp, legacy=False)


def history_label(item, zone):
    stamp = item.get('changed_at')
    if stamp is None:
        return ''
    label = 'Previously collected' if item.get('legacy') and item['owned'] else ('Collected' if item['owned'] else 'Uncollected')
    local = datetime.fromtimestamp(stamp / 1000, timezone.utc).astimezone(ZoneInfo(zone))
    return f'{label} · {local.strftime("%b %d, %Y · %I:%M:%S %p %Z")}'


def history_sort(items, order):
    reverse = order != 'collected_oldest'
    items.sort(key=lambda item: (item['changed_at'] is None,
        -(item['changed_at'] or 0) if reverse else (item['changed_at'] or 0), item['name'].casefold()))
