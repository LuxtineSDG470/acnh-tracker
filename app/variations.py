"""Optional cosmetic variation progress, independent of base-item ownership."""
from functools import lru_cache
import hashlib
import json

from . import spreadsheet as sheet
from . import variation_identity as identity
from .collection_history import now_ms, valid_stamp

CATEGORIES = identity.CATEGORIES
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
    # label is the original immutable compatibility anchor, not the current display text.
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
    anchors = {label:anchor for _,anchor,label,_ in identity.records(category,name) if label is not None}
    if len(groups) < 2:
        if anchors:
            raise ValueError(f'Variation identity mismatch: {category}/{name}')
        return ()
    if set(groups) != set(anchors):
        raise ValueError(f'Variation identity mismatch: {category}/{name}')
    return tuple((variant_id(category,name,anchors[label]),label,tuple(sorted(entries,
                 key=lambda e: (e['style'] not in ('item','wardrobe'), e['style'], e['asset']))))
                 for label,entries in sorted(groups.items(),key=lambda p:p[0].casefold()))

def ambiguous_preview_assets(choices, hashes):
    """Conservatively suppress identical previews across distinct primary labels.

    Scope by style and full item, not by color words alone. A compound label
    is a display convention, not an identity or semantic artwork certificate.
    """
    grouped = {}
    for _, label, entries in choices:
        primary, separator, pattern = label.partition(' / ')
        if not separator or not primary.strip() or not pattern.strip():
            continue
        for entry in entries:
            digest = hashes.get(entry['asset'])
            if digest:
                grouped.setdefault((entry['style'], digest), []).append((primary, entry['asset']))
    return frozenset(asset for group in grouped.values()
                     if len({primary for primary, _ in group}) > 1
                     for _, asset in group)


@lru_cache(maxsize=1)
def reviewed_preview_groups():
    path = sheet.BUNDLE / 'reviewed-preview-ambiguity.json'
    if not path.is_file():
        return ()
    data = json.loads(path.read_text(encoding='utf-8'))
    if data['schema'] != 1:
        raise ValueError('Unknown preview ambiguity evidence schema')
    return tuple(data['groups'])


def reviewed_ambiguous_assets(category, name, choices, hashes, groups):
    """Only apply reviewed, hash-bound evidence to current exact mappings.

    Require at least two surviving primary labels within a reviewed group.
    Corrected asset bytes or changed labels are never hidden by stale evidence.
    """
    current = {(label, entry['style'], entry['asset'])
               for _, label, entries in choices for entry in entries}
    hidden = set()
    for group in groups:
        if (group['category'], group['name']) != (category, name):
            continue
        matches = [m for m in group['members']
                   if (m['label'], group['style'], m['asset']) in current
                   and hashes.get(m['asset']) == m['sha256']]
        if len({m['label'].partition(' / ')[0] for m in matches}) > 1:
            hidden.update(m['asset'] for m in matches)
    return frozenset(hidden)


@lru_cache(maxsize=1)
def release_asset_hashes():
    from .artwork_archives import local_manifest
    release = local_manifest(sheet.BUNDLE)
    return {asset: row['sha256'] for archive in release['archives'].values()
            for asset, row in archive['assets'].items()}


def preview_ambiguity(category,name,choices=None):
    """Apply the same evidence to every labeled detail-page artwork surface."""
    if category != 'furniture':
        return frozenset()
    if choices is None:
        choices = options(category,name)
    if not any(' / ' in label for _,label,_ in choices):
        return frozenset()
    hashes = release_asset_hashes()
    return (ambiguous_preview_assets(choices,hashes) |
            reviewed_ambiguous_assets(category,name,choices,hashes,reviewed_preview_groups()))


def gallery(root,category,name,*,entries=None):
    """Filter ambiguous labeled renders independently of tracking preferences."""
    hidden = preview_ambiguity(category,name)
    available = sheet.local_variants(root,category,name,entries=entries)
    return [entry for entry in available if entry['asset'] not in hidden], sum(
        entry['asset'] in hidden for entry in available)


def saved_variations(db,uid,category,*,name=None,eligible=None):
    """Canonical latest state for active appearances, with stable tie ordering."""
    sql='SELECT name,variant_id,owned,changed_at FROM variation_history WHERE user_id=? AND category=?'
    params=(uid,category)
    if name is not None:
        sql+=' AND name=?'
        params+=(name,)
    saved={}
    for item,key,owned,stamp in db.execute(sql+' ORDER BY changed_at,variant_id',params):
        if eligible is not None and item not in eligible:
            continue
        canonical=resolve_key(category,item,key)
        if canonical:
            saved[item,canonical]=(bool(owned),stamp)
    return saved


def rows(db, uid, category, name, root):
    saved=saved_variations(db,uid,category,name=name)
    choices = options(category,name)
    ambiguous = preview_ambiguity(category,name,choices)
    base_references = {}
    if ambiguous:
        # A separately labeled unpatterned model is a reference, never a
        # replacement for the full variation image.
        for _,label,entries in choices:
            primary,separator,pattern = label.partition(' / ')
            if separator and pattern == 'None':
                usable = [e['asset'] for e in entries
                          if e['style']=='item' and e['asset'] not in ambiguous
                          and sheet.asset_path(root,e['asset'])]
                if len(set(usable)) == 1:
                    base_references[primary] = usable[0]
    result = []
    for key,label,entries in choices:
        asset = next((entry['asset'] for entry in entries
                      if entry['asset'] not in ambiguous and sheet.asset_path(root,entry['asset'])),None)
        hidden = asset is None and any(e['asset'] in ambiguous for e in entries)
        primary = label.partition(' / ')[0]
        owned,stamp=saved.get((name,key),(False,None))
        result.append(dict(id=key,label=label,owned=owned,changed_at=stamp,asset=asset,
                           ambiguous_preview=hidden,
                           base_reference_asset=base_references.get(primary) if hidden else None))
    return result

def progress(db, uid, category):
    """One query for the category's progress; ignore retired or unknown IDs."""
    if category not in CATEGORIES:
        return {}
    result = {}
    for (name,) in db.execute('SELECT name FROM catalog_items WHERE category=?',(category,)):
        choices = options(category,name)
        if choices:
            result[name] = {'total':len(choices), 'owned':0}
    for (name,_),(owned,_) in saved_variations(db,uid,category,eligible=result).items():
        result[name]['owned'] += owned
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


@lru_cache(maxsize=8192)
def identity_keys(category,name):
    active, historical = {}, {}
    for _,anchor,label,aliases in identity.records(category,name):
        canonical = variant_id(category,name,anchor)
        for old in {anchor, *aliases, *([label] if label is not None else [])}:
            key = variant_id(category,name,old)
            historical[key] = canonical
            if label is not None:
                active[key] = canonical
    return active, historical


def resolve_key(category,name,key,include_retired=False):
    active, historical = identity_keys(category,name)
    return (historical if include_retired else active).get(key)


def known(category,name,key):
    return resolve_key(category,name,key) is not None


def set_owned(db,uid,category,name,key,owned,stamp=None,*,ordered=False,include_retired=False):
    """Caller holds a write transaction for ordered device interactions."""
    key = resolve_key(category,name,key,include_retired=include_retired)
    if key is None:
        raise ValueError('Unknown collectible variation')
    stamp = now_ms() if stamp is None else valid_stamp(stamp)
    if stamp is None:
        raise ValueError('Invalid variation timestamp')
    row = db.execute("""SELECT owned,changed_at FROM variation_history
        WHERE user_id=? AND category=? AND name=? AND variant_id=?""",
        (uid,category,name,key)).fetchone()
    old = dict(owned=bool(row[0]) if row else False,
               changed_at=row[1] if row else None)
    if row:
        if ordered and stamp <= row[1]:
            return old | ({'conflict':True} if old['owned'] != owned else {})
        if not ordered and old['owned'] == owned:
            return old
        if not ordered:
            stamp = max(stamp,row[1]+1)
    # Keep a newer explicit uncheck even when already unowned. Otherwise an
    # older queued check could resurrect it. Exact retries are idempotent.
    db.execute("""INSERT INTO variation_history(user_id,category,name,variant_id,owned,changed_at)
        VALUES(?,?,?,?,?,?) ON CONFLICT(user_id,category,name,variant_id)
        DO UPDATE SET owned=excluded.owned, changed_at=excluded.changed_at""",
        (uid,category,name,key,int(owned),stamp))
    return dict(owned=bool(owned),changed_at=stamp)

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
            type(owned) is not int or owned not in (0,1) or stamp is None):
            raise ValueError('Invalid or unknown variation history entry')
        canonical=resolve_key(category,name,key,include_retired=True)
        if canonical is None:
            raise ValueError('Invalid or unknown variation history entry')
        identity=(category,name,canonical)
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
