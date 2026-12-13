"""Persistent full-value catalog, with a reversible transition from JSON.

Authoritative rows are inserted and updated directly. Compatibility mode
and portable backups retain the same logical records and permanent keys.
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


def ensure_schema(db):
    db.execute(DICTIONARY_SCHEMA)
    db.execute(RECORD_SCHEMA)
    columns={row[1] for row in db.execute('PRAGMA table_info(catalog_encoded_records)')}
    for column in ('classification','classification_stamp'):
        if column not in columns:
            db.execute(f'ALTER TABLE catalog_encoded_records ADD COLUMN {column} BLOB')


def save_dictionary(db,dictionary):
    manifest=codec.checked_payload(dictionary.manifest())
    checksum=hashlib.sha256(manifest).digest()
    db.execute("""INSERT INTO catalog_encoded_dictionary(id,manifest,checksum) VALUES(1,?,?)
        ON CONFLICT(id) DO UPDATE SET manifest=excluded.manifest,checksum=excluded.checksum
        WHERE manifest!=excluded.manifest OR checksum!=excluded.checksum""",(manifest,checksum))
    return manifest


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

    @classmethod
    def writer(cls,db,encoded=None):
        binary=has_binary_metadata(db)
        enabled=binary if encoded is None else encoded
        if enabled:
            ensure_schema(db)
            if load_dictionary(db) is None:
                if binary:
                    raise ValueError('Authoritative catalog dictionary unavailable')
                save_dictionary(db,codec.Dictionary())
        reader=cls(db)
        reader.insert_encoded=enabled
        return reader

    def metadata(self,row):
        return read_metadata(dict(row),self.dictionary)

    def select(self,db,where='',params=()):
        return self.rows(db.execute(f'SELECT c.*{self.fields} FROM catalog_items c{self.join} {where}',params))

    def replace(self,db,row,metadata,price):
        """Update metadata and price together under the caller's transaction."""
        key=(row['category'],row['name'])
        if isinstance(row['metadata'],bytes):
            # Never overwrite an unreadable authoritative record.
            self.metadata(row)
            value=dict(category=key[0],name=key[1],position=row['position'],price=price,metadata=metadata)
            raw,projection=encoded_row(value,self.dictionary)
            write_projection(db,key,projection)
        else:
            raw=json.dumps(metadata,ensure_ascii=False)
        db.execute('UPDATE catalog_items SET metadata=?,price=? WHERE category=? AND name=?',(raw,price,*key))

    def insert(self,db,category,name,position,price,metadata):
        """Insert one missing key; never replace existing metadata or progress."""
        key=(category,name)
        if db.execute('SELECT 1 FROM catalog_items WHERE category=? AND name=?',key).fetchone():
            return 0
        if type(metadata) is not dict:
            raise ValueError('Catalog metadata must be an object')
        if self.insert_encoded:
            value=dict(category=category,name=name,position=position,price=price,metadata=metadata)
            raw,projection=encoded_row(value,self.dictionary)
        else:
            raw=json.dumps(metadata,ensure_ascii=False)
        cursor=db.execute('INSERT OR IGNORE INTO catalog_items(category,name,position,price,metadata) VALUES(?,?,?,?,?)',
                          (*key,position,price,raw))
        if cursor.rowcount and self.insert_encoded:
            write_projection(db,key,projection)
        return cursor.rowcount

    def rows(self,cursor):
        # Support plain SQLite connections without changing their row factory.
        columns=tuple(column[0] for column in cursor.description)
        for row in cursor:
            yield dict(zip(columns,row))


def insert_rows(db,values,*,encoded=None):
    """Shared installer entry point, accepting existing validated source tuples."""
    reader=CatalogReader.writer(db,encoded)
    if not reader.insert_encoded:
        before=db.total_changes
        db.executemany('INSERT OR IGNORE INTO catalog_items(category,name,position,price,metadata) VALUES(?,?,?,?,?)',values)
        return db.total_changes-before
    return sum(reader.insert(db,category,name,position,price,json.loads(raw))
               for category,name,position,price,raw in values)


def catalog_record(category,name,position,price,raw):
    metadata=json.loads(raw)
    if not isinstance(metadata,dict):
        raise ValueError('Catalog metadata must be an object: '+category+'/'+name)
    return dict(category=category,name=name,position=position,price=price,metadata=metadata)


def source_rows(db):
    return db.execute('SELECT category,name,position,price,metadata FROM catalog_items ORDER BY category,position,name')


def metadata_rows(db,order='c.category,c.name'):
    """Read authoritative metadata, including minimal legacy catalog schemas."""
    reader=CatalogReader(db)
    for row in reader.select(db,'ORDER BY '+order):
        raw=row['metadata']
        # Text rows are the source oracle, even when a derived copy is present.
        meta=json.loads(raw) if isinstance(raw,str) else reader.metadata(row)
        if type(meta) is not dict:
            raise ValueError('Catalog metadata must be an object: '+row['category']+'/'+row['name'])
        yield row,meta


def catalog_values(db):
    for row,meta in metadata_rows(db,'c.category,c.position,c.name'):
        yield dict(category=row['category'],name=row['name'],position=row['position'],
                   price=row['price'],metadata=meta)


def has_binary_metadata(db):
    return db.execute("SELECT 1 FROM catalog_items WHERE typeof(metadata)='blob' LIMIT 1").fetchone() is not None


def source_record(category,name,position,price,raw,payload,stamp,dictionary):
    if isinstance(raw,str):
        return catalog_record(category,name,position,price,raw)
    row=dict(category=category,name=name,position=position,price=price,metadata=raw,
             full_payload=payload,full_stamp=stamp)
    return dict(category=category,name=name,position=position,price=price,
                metadata=read_metadata(row,dictionary))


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


def projection_for(value,raw,payload):
    return (payload,source_stamp(raw,payload),*classification(value['category'],value['metadata'],raw))


def encoded_row(value,dictionary,*,text=None):
    # A freshly encoded payload is already the canonical source wire.
    # checked_payload verifies both value equality and byte-exact re-encoding.
    # Keep verified_record for independently supplied/persisted payloads.
    payload=codec.checked_payload(value,dictionary)
    source,projection=(payload,b'') if text is None else (text,payload)
    return source,projection_for(value,source,projection)


def write_projection(db,key,record):
    db.execute("""INSERT INTO catalog_encoded_records(category,name,payload,source_stamp,classification,classification_stamp)
        VALUES(?,?,?,?,?,?) ON CONFLICT(category,name) DO UPDATE SET
        payload=excluded.payload,source_stamp=excluded.source_stamp,
        classification=excluded.classification,classification_stamp=excluded.classification_stamp""",
        (*key,*record))


def refresh_index(path,*,encoded=False):
    """Publish full metadata and classification together, then reclaim free pages."""
    with closing(sqlite3.connect(path,timeout=30)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            result=refresh(db,encoded=encoded)
        if encoded:
            # Shorter BLOBs can leave fragmented live pages, not just free
            # pages. Cold publication compacts even when freelist_count is low.
            compact_database(db,force=True)
        return result


def refresh(db,*,encoded=False):
    """Caller owns the transaction. Keep IDs on append, repair derived damage."""
    ensure_schema(db)
    if not encoded:
        change_storage(db,encoded=False)
    previous=load_dictionary(db)
    dictionary=codec.build_dictionary(catalog_values(db),previous=previous)
    manifest=save_dictionary(db,dictionary)
    existing={tuple(row[:2]):tuple(row[2:]) for row in db.execute(
        'SELECT category,name,payload,source_stamp,classification,classification_stamp FROM catalog_encoded_records')}
    seen=set()
    updated=total=0
    for category,name,position,price,raw,old_payload,old_stamp in stored_rows(db).fetchall():
        value=source_record(category,name,position,price,raw,old_payload,old_stamp,previous)
        key=(category,name)
        source,record=encoded_row(value,dictionary,text=None if encoded else raw)
        if source!=raw:
            db.execute('UPDATE catalog_items SET metadata=? WHERE category=? AND name=?',(source,*key))
        seen.add(key)
        total+=len(source if encoded else record[0])
        if existing.get(key)!=record:
            write_projection(db,key,record)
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
    values={(value['category'],value['name']):value['metadata'] for value in catalog_values(db)}
    for category,name,raw,payload,stamp in db.execute("""SELECT c.category,c.name,c.metadata,
            f.classification,f.classification_stamp FROM catalog_items c
            LEFT JOIN catalog_encoded_records f USING(category,name)"""):
        if (payload,stamp)!=classification(category,values[category,name],raw):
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


def decode_bound(row,payload,dictionary):
    value=codec.decode(payload,dictionary)
    keys=('category','name','position','price')
    if (type(value) is not dict or tuple(value.get(key) for key in keys)!=tuple(row[key] for key in keys)
            or type(value.get('metadata')) is not dict):
        raise ValueError('Encoded catalog row identity differs')
    return value['metadata']


def read_metadata(row,dictionary):
    """Use a verified binary record; a missing authoritative value fails closed."""
    raw=row['metadata']
    payload=row.get('full_payload')
    stamp=row.get('full_stamp')
    if isinstance(raw,bytes):
        if dictionary is None or payload!=b'' or not source_matches(raw,payload,stamp):
            raise ValueError('Authoritative catalog record unavailable or corrupt')
        return decode_bound(row,raw,dictionary)
    if dictionary is not None and source_matches(raw,payload,stamp):
        try:
            return decode_bound(row,payload,dictionary)
        except (ValueError,TypeError,OverflowError):
            pass
    return json.loads(raw)


def change_storage(db,*,encoded,keep_projection=True):
    """Change representation in the caller's transaction, retaining exact values.

    Portable snapshots discard the projections immediately after hydration.
    """
    if encoded and not keep_projection:
        raise ValueError('Authoritative storage requires a projection')
    wanted='text' if encoded else 'blob'
    if not db.execute('SELECT 1 FROM catalog_items WHERE typeof(metadata)=? LIMIT 1',(wanted,)).fetchone():
        return 0
    dictionary=load_dictionary(db)
    if dictionary is None:
        raise ValueError('Catalog dictionary required for storage transition')
    changed=0
    for category,name,position,price,raw,payload,stamp in stored_rows(db).fetchall():
        if not isinstance(raw,str if encoded else bytes):
            continue
        value=source_record(category,name,position,price,raw,payload,stamp,dictionary)
        if encoded:
            if not source_matches(raw,payload,stamp):
                raise ValueError('Catalog source binding differs before cutover')
            verified_record(value,payload,dictionary)
            new_raw,new_payload=payload,b''
        else:
            new_raw=json.dumps(value['metadata'],ensure_ascii=False)
            new_payload=raw
            # The bound source has already been decoded. Prove JSON preserves
            # exact types and field order without re-encoding the dictionary wire.
            if codec.encode(catalog_record(category,name,position,price,new_raw))!=codec.encode(value):
                raise ValueError('Catalog hydration changed metadata')
        key=(category,name)
        db.execute('UPDATE catalog_items SET metadata=? WHERE category=? AND name=?',(new_raw,*key))
        # Only live conversions need to regenerate derived classification.
        if keep_projection:
            write_projection(db,key,projection_for(value,new_raw,new_payload))
        changed+=1
    return changed


def transition_path(path,*,encoded):
    with closing(sqlite3.connect(path,timeout=30)) as db:
        with db:
            db.execute('BEGIN IMMEDIATE')
            changed=change_storage(db,encoded=encoded)
        if encoded and changed:
            compact_database(db)
        return changed


def compact_database(db,*,force=False):
    free=db.execute('PRAGMA freelist_count').fetchone()[0]
    pages=db.execute('PRAGMA page_count').fetchone()[0]
    if force or (free>256 and free*10>pages):
        db.execute('VACUUM')
        db.execute('PRAGMA wal_checkpoint(TRUNCATE)')
