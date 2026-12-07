"""Optional cosmetic variation progress, independent of base-item ownership."""
from functools import lru_cache
import hashlib
import json

from . import spreadsheet as sheet
from .collection_history import now_ms, valid_stamp

CATEGORIES = frozenset(('gyroid','photos','fencing','furniture','clothing','goods'))
SCHEMA = """
CREATE TABLE IF NOT EXISTS variation_history (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    category TEXT NOT NULL,
    name TEXT NOT NULL,
    variant_id TEXT NOT NULL,
    owned INTEGER NOT NULL CHECK(owned IN (0,1)),
    changed_at INTEGER NOT NULL CHECK(changed_at > 0),
    PRIMARY KEY(user_id,category,name,variant_id)
);
"""

def variant_id(category, name, label):
    # Image URL and image style are not collectible identity.
    return hashlib.sha256(json.dumps([category,name,label],ensure_ascii=False,
                                    separators=(',',':')).encode()).hexdigest()

@lru_cache(maxsize=8192)
def options(category, name):
    """Only actual labeled, distinct variation choices; never image styles."""
    if category not in CATEGORIES:
        return ()
    groups = {}
    for entry in sheet.variants(category,name):
        label = entry.get('variant')
        if not isinstance(label,str) or not label.strip():
            continue
        groups.setdefault(label,[]).append(entry)
    if len(groups) < 2:
        return ()
    return tuple((variant_id(category,name,label),label,tuple(sorted(entries,
                 key=lambda e: (e['style'] not in ('item','wardrobe'), e['style'], e['asset']))))
                 for label,entries in sorted(groups.items(),key=lambda p:p[0].casefold()))

def rows(db, uid, category, name, root):
    saved = {r[0]:bool(r[1]) for r in db.execute(
        'SELECT variant_id,owned FROM variation_history WHERE user_id=? AND category=? AND name=?',
        (uid,category,name))}
    return [dict(id=key,label=label,owned=saved.get(key,False),
                 asset=next((entry['asset'] for entry in entries
                             if sheet.asset_path(root,entry['asset'])),None))
            for key,label,entries in options(category,name)]

def progress(db, uid, category):
    """One query for the category's progress; ignore retired or unknown IDs."""
    if category not in CATEGORIES:
        return {}
    result = {}
    for (name,) in db.execute('SELECT name FROM catalog_items WHERE category=?',(category,)):
        choices = options(category,name)
        if choices:
            result[name] = {'total':len(choices), 'owned':0}
    for name,key in db.execute(
            'SELECT name,variant_id FROM variation_history WHERE user_id=? AND category=? AND owned=1',
            (uid,category)):
        if name in result and known(category,name,key):
            result[name]['owned'] += 1
    return result


def totals(progress_by_item):
    return dict(total=sum(p['total'] for p in progress_by_item.values()),
                owned=sum(p['owned'] for p in progress_by_item.values()),
                items=len(progress_by_item),
                complete=sum(p['owned']==p['total'] for p in progress_by_item.values()))


def matches(progress, mode):
    if mode == 'all':
        return True
    if not progress:
        return False
    if mode == 'missing':
        return progress['owned'] < progress['total']
    if mode == 'complete':
        return progress['owned'] == progress['total']
    return True


def known(category,name,key):
    return any(option[0]==key for option in options(category,name))

def set_owned(db,uid,category,name,key,owned,stamp=None):
    if not known(category,name,key):
        raise ValueError('Unknown collectible variation')
    stamp = now_ms() if stamp is None else stamp
    db.execute("""INSERT INTO variation_history(user_id,category,name,variant_id,owned,changed_at)
        VALUES(?,?,?,?,?,?) ON CONFLICT(user_id,category,name,variant_id)
        DO UPDATE SET owned=excluded.owned, changed_at=excluded.changed_at
        WHERE variation_history.owned != excluded.owned""",
        (uid,category,name,key,int(owned),stamp))

def export_history(db,uid):
    return [dict(zip(('category','name','variant_id','owned','changed_at'),row))
            for row in db.execute("""SELECT category,name,variant_id,owned,changed_at
                FROM variation_history WHERE user_id=? ORDER BY category,name,variant_id""",(uid,))]

def parse_history(entries):
    if not isinstance(entries,list) or len(entries)>50000:
        raise ValueError('Invalid variation history')
    result={}
    for row in entries:
        if not isinstance(row,dict):
            raise ValueError('Invalid variation history entry')
        category,name,key = (row.get(k) for k in ('category','name','variant_id'))
        stamp=valid_stamp(row.get('changed_at'))
        owned=row.get('owned')
        if (not isinstance(category,str) or not isinstance(name,str) or
            not isinstance(key,str) or len(name)>200 or len(key)!=64 or
            type(owned) is not int or owned not in (0,1) or stamp is None or
            not known(category,name,key)):
            raise ValueError('Invalid or unknown variation history entry')
        identity=(category,name,key)
        if identity not in result or stamp>result[identity][1]:
            result[identity]=(owned,stamp)
    return result

def import_history(db,uid,entries,replace=False):
    # None means an older export: do not erase newly supported history.
    if entries is None:
        return
    if replace:
        db.execute('DELETE FROM variation_history WHERE user_id=?',(uid,))
    db.executemany("""INSERT INTO variation_history VALUES(?,?,?,?,?,?)
        ON CONFLICT(user_id,category,name,variant_id) DO UPDATE
        SET owned=excluded.owned, changed_at=excluded.changed_at
        WHERE excluded.changed_at>variation_history.changed_at""",
        ((uid,*key,*value) for key,value in entries.items()))
