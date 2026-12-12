"""Persistent full-value catalog, with a reversible transition from JSON.

Catalog installers still own the compatibility JSON. Every binary row is
bound to that exact source and its immutable catalog key. Refresh both
indexes in one transaction after installation or restoration.
"""
from functools import lru_cache
import hashlib
import json

from . import typed_codec as codec
from .entity_index import source_matches, source_stamp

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


def refresh(db):
    """Caller owns the transaction. Keep IDs on append, repair derived damage."""
    db.execute(DICTIONARY_SCHEMA)
    db.execute(RECORD_SCHEMA)
    previous=load_dictionary(db)
    dictionary=codec.build_dictionary(catalog_values(db),previous=previous)
    manifest=codec.checked_payload(dictionary.manifest())
    checksum=hashlib.sha256(manifest).digest()
    db.execute("""INSERT INTO catalog_encoded_dictionary(id,manifest,checksum) VALUES(1,?,?)
        ON CONFLICT(id) DO UPDATE SET manifest=excluded.manifest,checksum=excluded.checksum
        WHERE manifest!=excluded.manifest OR checksum!=excluded.checksum""",(manifest,checksum))
    existing={(category,name):(payload,stamp) for category,name,payload,stamp in
              db.execute('SELECT category,name,payload,source_stamp FROM catalog_encoded_records')}
    seen=set()
    updated=total=0
    for category,name,position,price,raw in source_rows(db):
        value=catalog_record(category,name,position,price,raw)
        payload=codec.encode(value,dictionary)
        key=(category,name)
        stamp=source_stamp(raw,payload)
        verified_record(value,payload,dictionary)
        seen.add(key)
        total+=len(payload)
        if existing.get(key)!=(payload,stamp):
            db.execute("""INSERT INTO catalog_encoded_records(category,name,payload,source_stamp) VALUES(?,?,?,?)
                ON CONFLICT(category,name) DO UPDATE SET payload=excluded.payload,source_stamp=excluded.source_stamp""",
                (*key,payload,stamp))
            updated+=1
    retired=existing.keys()-seen
    db.executemany('DELETE FROM catalog_encoded_records WHERE category=? AND name=?',retired)
    return dict(rows=len(seen),updated=updated,removed=len(retired),payload_bytes=total,
                manifest_bytes=len(manifest),fields=len(dictionary.fields),strings=len(dictionary.strings))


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
