"""Rebuildable compact catalog projection; never an ownership identity.

Raw catalog metadata remains authoritative. Refresh after all installers and
restores, in a single transaction. No triggers, user-table writes or runtime
dependency on the projection until equivalence checks have been completed.
"""
from contextlib import closing
import json
import sqlite3

from .entity_codec import compact_code, encode
from .entity_schema import CATEGORIES

SCHEMA = """CREATE TABLE IF NOT EXISTS catalog_entity_index (
    category TEXT NOT NULL,
    name TEXT NOT NULL,
    payload BLOB NOT NULL CHECK(typeof(payload)='blob'),
    PRIMARY KEY(category,name)
) WITHOUT ROWID"""


def projected_rows(db):
    """Generate exact key/payload pairs; leave unsupported custom rows alone."""
    for category,name,raw in db.execute('SELECT category,name,metadata FROM catalog_items'):
        if category not in CATEGORIES:
            continue
        try:
            payload=compact_code(encode(category,json.loads(raw)))
        except (ValueError,TypeError,OverflowError) as exc:
            raise ValueError(f'Invalid entity metadata: {category}/{name}') from exc
        yield category,name,payload


def refresh(db):
    """Caller owns the write transaction. Recompute to detect stale/corrupt data."""
    db.execute(SCHEMA)
    expected=list(projected_rows(db))
    keys={(category,name) for category,name,_ in expected}
    existing={(category,name):payload for category,name,payload in
              db.execute('SELECT category,name,payload FROM catalog_entity_index')}
    changed=[row for row in expected if existing.get(row[:2])!=row[2]]
    retired=set(existing)-keys
    db.executemany('''INSERT INTO catalog_entity_index(category,name,payload) VALUES(?,?,?)
        ON CONFLICT(category,name) DO UPDATE SET payload=excluded.payload''',changed)
    db.executemany('DELETE FROM catalog_entity_index WHERE category=? AND name=?',retired)
    return dict(rows=len(expected),updated=len(changed),removed=len(retired),
                payload_bytes=sum(len(row[2]) for row in expected))


def refresh_index(path):
    with closing(sqlite3.connect(path,timeout=15)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        return refresh(db)


def verify_index(db):
    expected={(category,name):payload for category,name,payload in projected_rows(db)}
    actual={(category,name):payload for category,name,payload in
            db.execute('SELECT category,name,payload FROM catalog_entity_index')}
    if actual!=expected:
        raise ValueError('Stored entity index differs from authoritative catalog')
    return dict(rows=len(actual),payload_bytes=sum(map(len,actual.values())))
