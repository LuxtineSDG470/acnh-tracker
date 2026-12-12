"""Rebuildable compact catalog projection; never an ownership identity.

Raw catalog metadata remains authoritative. Refresh after all installers and
restores, in a single transaction. No triggers or user-table writes. Runtime
seasonal consumers guard the projection against authoritative month text.
"""
from contextlib import closing
import hashlib
import json
import sqlite3

from .entity_codec import compact_code, encode
from .entity_schema import CATEGORIES

SCHEMA = """CREATE TABLE IF NOT EXISTS catalog_entity_index (
    category TEXT NOT NULL,
    name TEXT NOT NULL,
    payload BLOB NOT NULL CHECK(typeof(payload)='blob'),
    source_stamp BLOB,
    PRIMARY KEY(category,name)
) WITHOUT ROWID"""


def source_stamp(raw, payload):
    """Bind exact authoritative JSON to a particular encoded payload."""
    return hashlib.sha256(raw.encode('utf-8')+b'\x00'+payload).digest()


def source_matches(raw, payload, stamp):
    return (isinstance(raw,str) and isinstance(payload,bytes) and
            isinstance(stamp,bytes) and stamp==source_stamp(raw,payload))


def projected_rows(db):
    """Generate exact key/payload pairs; leave unsupported custom rows alone."""
    for category,name,raw in db.execute('SELECT category,name,metadata FROM catalog_items'):
        if category not in CATEGORIES:
            continue
        try:
            payload=compact_code(encode(category,json.loads(raw)))
        except (ValueError,TypeError,OverflowError) as exc:
            raise ValueError(f'Invalid entity metadata: {category}/{name}') from exc
        yield category,name,payload,source_stamp(raw,payload)


def refresh(db):
    """Caller owns the write transaction. Recompute to detect stale/corrupt data."""
    db.execute(SCHEMA)
    if 'source_stamp' not in {row[1] for row in db.execute('PRAGMA table_info(catalog_entity_index)')}:
        db.execute('ALTER TABLE catalog_entity_index ADD COLUMN source_stamp BLOB')
    expected=list(projected_rows(db))
    keys={row[:2] for row in expected}
    existing={row[:2]:row[2:] for row in db.execute(
        'SELECT category,name,payload,source_stamp FROM catalog_entity_index')}
    changed=[row for row in expected if existing.get(row[:2])!=row[2:]]
    retired=set(existing)-keys
    db.executemany('''INSERT INTO catalog_entity_index(category,name,payload,source_stamp) VALUES(?,?,?,?)
        ON CONFLICT(category,name) DO UPDATE SET payload=excluded.payload,source_stamp=excluded.source_stamp''',changed)
    db.executemany('DELETE FROM catalog_entity_index WHERE category=? AND name=?',retired)
    return dict(rows=len(expected),updated=len(changed),removed=len(retired),
                payload_bytes=sum(len(row[2]) for row in expected))


def refresh_index(path):
    with closing(sqlite3.connect(path,timeout=15)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        result=refresh(db)
        from .encoded_catalog import refresh as refresh_full_catalog
        result['full_catalog']=refresh_full_catalog(db)
        return result


def verify_index(db):
    expected={row[:2]:row[2:] for row in projected_rows(db)}
    actual={row[:2]:row[2:] for row in db.execute(
        'SELECT category,name,payload,source_stamp FROM catalog_entity_index')}
    if actual!=expected:
        raise ValueError('Stored entity index differs from authoritative catalog')
    return dict(rows=len(actual),payload_bytes=sum(len(row[0]) for row in actual.values()),
                stamp_bytes=sum(len(row[1]) for row in actual.values()))
