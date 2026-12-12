"""Persistent full-value catalog, with a reversible transition from JSON.

Catalog installers still own the compatibility JSON. Every binary row is
bound to that exact source and its immutable catalog key. Refresh both
indexes in one transaction after installation or restoration.
"""
from contextlib import closing
from functools import lru_cache
import sqlite3
import hashlib
import json

from . import typed_codec as codec
from .entity_index import source_matches, source_stamp
from .entity_codec import compact_code, encode as encode_entity
from .entity_schema import CATEGORIES

DICTIONARY_SCHEMA="""CREATE TABLE IF NOT EXISTS catalog_encoded_dictionary (
    id INTEGER PRIMARY KEY CHECK(id=1),
    manifest BLOB NOT NULL CHECK(typeof(manifest)='blob'),
    checksum BLOB NOT NULL CHECK(typeof(checksum)='blob')
)"""
RECORD_SCHEMA="""CREATE TABLE IF NOT EXISTS catalog_encoded_records (
    category TEXT NOT NULL,
    name TEXT NOT NULL,
    payload BLOB NOT NULL CHECK(typeof(payload)='blob'),
    source_stamp BLOB NOT NULL CHECK(typeof(source_stamp)='blob'),
    classification BLOB,
    classification_stamp BLOB,
    PRIMARY KEY(category,name)
) WITHOUT ROWID"""


@lru_cache(maxsize=2)
def _dictionary(manifest,checksum):
    if type(manifest) is not bytes or type(checksum) is not bytes or hashlib.sha256(manifest).digest()!=checksum:
        raise ValueError('Encoded catalog dictionary checksum differs')
    return codec.Dictionary.from_manifest(codec.decode(manifest))


def dictionary_manifest(db):
    row=db.execute('SELECT manifest,checksum FROM catalog_encoded_dictionary WHERE id=1').fetchone()
    if row is None:
        raise ValueError('Encoded catalog dictionary missing')
    return tuple(row)


def load_dictionary(db):
    """A missing or corrupt derived dictionary never prevents JSON recovery."""
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='catalog_encoded_dictionary'").fetchone():
        return None
    try:
        return _dictionary(*dictionary_manifest(db))
    except (ValueError,TypeError,OverflowError):
        return None


FULL_FIELDS=', f.payload AS full_payload, f.source_stamp AS full_stamp'
FULL_JOIN=' LEFT JOIN catalog_encoded_records f ON f.category=c.category AND f.name=c.name'
CLASS_FIELDS=', f.classification AS entity_payload, f.classification_stamp AS entity_stamp'


class CatalogReader:
    """One dictionary snapshot and shared query fragments per catalog scan.

    All catalog queries use alias c. Older databases and small test fixtures
    may not have the derived tables yet; their original reads still work.
    """
    def __init__(self,db):
        self.dictionary=load_dictionary(db)
        available=self.dictionary is not None and db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='catalog_encoded_records'").fetchone()
        self.fields=FULL_FIELDS if available else ''
        self.join=FULL_JOIN if available else ''
        self.class_fields=CLASS_FIELDS if available else ', NULL AS entity_payload, NULL AS entity_stamp'

    def metadata(self,row):
        return read_metadata(dict(row),self.dictionary)

    def rows(self,cursor):
        # Support plain SQLite connections without changing their row factory.
        columns=tuple(column[0] for column in cursor.description)
        for row in cursor:
            yield dict(zip(columns,row))


def catalog_record(category,name,position,price,raw):
    metadata=json.loads(raw)
    if not isinstance(metadata,dict):
        raise ValueError('Catalog metadata must be an object: '+category+'/'+name)
    return dict(category=category,name=name,position=position,price=price,metadata=metadata)


def source_rows(db):
    return db.execute('SELECT category,name,position,price,metadata FROM catalog_items ORDER BY category,position,name')


def catalog_values(db):
    for row in source_rows(db):
        yield catalog_record(*row)


def verified_record(original,payload,dictionary):
    restored=codec.decode(payload,dictionary)
    if codec.encode(restored)!=codec.encode(original) or codec.encode(restored,dictionary)!=payload:
        raise ValueError('Encoded catalog record differs: '+original['category']+'/'+original['name'])
    return restored


def classification(category,metadata,raw):
    if category not in CATEGORIES:
        return None,None
    payload=compact_code(encode_entity(category,metadata))
    return payload,source_stamp(raw,payload)


def refresh_index(path):
    """One atomic refresh for both full metadata and hexadecimal classification."""
    with closing(sqlite3.connect(path,timeout=15)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        return refresh(db)


def refresh(db):
    """Caller owns the transaction. Keep IDs on append, repair derived damage."""
    db.execute(DICTIONARY_SCHEMA)
    db.execute(RECORD_SCHEMA)
    columns={row[1] for row in db.execute('PRAGMA table_info(catalog_encoded_records)')}
    for column in ('classification','classification_stamp'):
        if column not in columns:
            db.execute(f'ALTER TABLE catalog_encoded_records ADD COLUMN {column} BLOB')
    previous=load_dictionary(db)
    dictionary=codec.build_dictionary(catalog_values(db),previous=previous)
    manifest=codec.checked_payload(dictionary.manifest())
    checksum=hashlib.sha256(manifest).digest()
    db.execute("""INSERT INTO catalog_encoded_dictionary(id,manifest,checksum) VALUES(1,?,?)
        ON CONFLICT(id) DO UPDATE SET manifest=excluded.manifest,checksum=excluded.checksum
        WHERE manifest!=excluded.manifest OR checksum!=excluded.checksum""",(manifest,checksum))
    existing={tuple(row[:2]):tuple(row[2:]) for row in db.execute(
        'SELECT category,name,payload,source_stamp,classification,classification_stamp FROM catalog_encoded_records')}
    seen=set()
    updated=total=0
    for category,name,position,price,raw in source_rows(db):
        value=catalog_record(category,name,position,price,raw)
        payload=codec.encode(value,dictionary)
        key=(category,name)
        stamp=source_stamp(raw,payload)
        compact,compact_stamp=classification(category,value['metadata'],raw)
        encoded=(payload,stamp,compact,compact_stamp)
        verified_record(value,payload,dictionary)
        seen.add(key)
        total+=len(payload)
        if existing.get(key)!=encoded:
            db.execute("""INSERT INTO catalog_encoded_records(category,name,payload,source_stamp,classification,classification_stamp)
                VALUES(?,?,?,?,?,?) ON CONFLICT(category,name) DO UPDATE SET
                payload=excluded.payload,source_stamp=excluded.source_stamp,
                classification=excluded.classification,classification_stamp=excluded.classification_stamp""",
                (*key,*encoded))
            updated+=1
    retired=existing.keys()-seen
    db.executemany('DELETE FROM catalog_encoded_records WHERE category=? AND name=?',retired)
    # The old projection is entirely derived. Only retire it after the full
    # replacement has been produced successfully in this transaction.
    db.execute('DROP TABLE IF EXISTS catalog_entity_index')
    return dict(rows=len(seen),updated=updated,removed=len(retired),payload_bytes=total,
                manifest_bytes=len(manifest),fields=len(dictionary.fields),strings=len(dictionary.strings))


def verify_index(db):
    """Check every stored classification, including missing and custom rows."""
    count=size=0
    for category,name,raw,payload,stamp in db.execute("""SELECT c.category,c.name,c.metadata,
            f.classification,f.classification_stamp FROM catalog_items c
            LEFT JOIN catalog_encoded_records f USING(category,name)"""):
        if (payload,stamp)!=classification(category,json.loads(raw),raw):
            raise ValueError('Stored entity classification differs: '+category+'/'+name)
        if payload is not None:
            count+=1
            size+=len(payload)
    if db.execute('SELECT COUNT(*) FROM catalog_encoded_records WHERE classification IS NOT NULL').fetchone()[0]!=count:
        raise ValueError('Unexpected stored entity classifications')
    return dict(rows=count,payload_bytes=size,stamp_bytes=count*32)


def stored_rows(db):
    return db.execute("""SELECT c.category,c.name,c.position,c.price,c.metadata,e.payload,e.source_stamp
        FROM catalog_items c LEFT JOIN catalog_encoded_records e ON e.category=c.category AND e.name=c.name
        ORDER BY c.category,c.position,c.name""")


def read_metadata(row,dictionary):
    """Prefer a source-bound binary record, otherwise use compatibility JSON.

    Rows contain live account fields separately; never decode ownership or
    history from a catalog payload. Accept only an exact current row identity.
    """
    raw=row['metadata']
    if dictionary is not None:
        payload=row.get('full_payload')
        stamp=row.get('full_stamp')
        if source_matches(raw,payload,stamp):
            try:
                value=codec.decode(payload,dictionary)
                if (type(value) is dict and
                    tuple(value.get(key) for key in ('category','name','position','price'))==
                    tuple(row[key] for key in ('category','name','position','price')) and
                    type(value.get('metadata')) is dict):
                    return value['metadata']
            except (ValueError,TypeError,OverflowError):
                pass
    return json.loads(raw)
