"""Rebuildable persistent relationship and artwork lookup index.

Kept outside tracker.sqlite3 so existing user backups do not grow or require
a new restore format. The sidecar contains only catalog-derived data. Source
and rule fingerprints prevent use after a catalog change or restore.
"""
import argparse
from collections import Counter
from contextlib import closing, contextmanager
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import threading

from . import typed_codec as codec, entity_relationships as relations
from . import encoded_artwork, optional_collections, variation_identity
from .artwork_archives import MANIFEST, local_manifest
from .artwork_sync import sync_lock
from .catalog_reconcile import version
from .seed import BUNDLE_DIR

VERSION=2
FILENAME='catalog-references.sqlite3'
RELATION,ASSET,MAPPING=1,2,3
SCHEMA="""CREATE TABLE source (id INTEGER PRIMARY KEY CHECK(id=1), fingerprint TEXT NOT NULL);
CREATE TABLE identities (id INTEGER PRIMARY KEY, wire BLOB NOT NULL UNIQUE);
CREATE TABLE records (
    kind INTEGER NOT NULL, ordinal INTEGER NOT NULL,
    subject INTEGER NOT NULL, target INTEGER, appearance INTEGER,
    payload BLOB NOT NULL, checksum BLOB NOT NULL,
    PRIMARY KEY(kind,ordinal)
) WITHOUT ROWID;
CREATE INDEX reference_subject ON records(kind,subject,ordinal);
CREATE INDEX reference_target ON records(kind,target,ordinal) WHERE target IS NOT NULL;
CREATE INDEX reference_appearance ON records(kind,appearance,ordinal) WHERE appearance IS NOT NULL;"""


def fingerprint(db,bundle):
    digest=hashlib.sha256(codec.encode((VERSION,version(bundle))))
    for path in (bundle/'catalog.json',bundle/'spreadsheet-artwork.json',bundle/MANIFEST,
                 *sorted((bundle/variation_identity.DIRECTORY).glob('*.json'))):
        digest.update(codec.encode((str(path.relative_to(bundle)),hashlib.sha256(path.read_bytes()).digest())))
    # Include the projection rules themselves so application upgrades cannot
    # reuse an index produced by a different relationship/artwork definition.
    for path in (Path(relations.__file__),Path(encoded_artwork.__file__),
                 Path(__file__),Path(codec.__file__)):
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    for row in db.execute('SELECT category,name,position,price,metadata FROM catalog_items ORDER BY category,name'):
        digest.update(codec.encode(tuple(row)))
    return digest.hexdigest()


def values(db,bundle):
    registry=variation_identity.load(bundle)
    for entry in relations.graph(db,registry):
        yield RELATION,entry
    base=json.loads((bundle/'catalog.json').read_bytes())
    art=json.loads((bundle/'spreadsheet-artwork.json').read_bytes())
    overlay=json.loads((bundle/'spreadsheet-catalog.json').read_bytes())
    optional=optional_collections.build(overlay,art,bundle)
    keys=set(tuple(row) for row in db.execute('SELECT category,name FROM catalog_items'))
    assets=set()
    for entry in encoded_artwork.asset_records(local_manifest(bundle),art):
        assets.add(entry['asset'].key)
        yield ASSET,entry
    for entry in encoded_artwork.mapping_records(base,art,optional,registry,assets,keys):
        yield MAPPING,entry


def endpoints(kind,entry):
    if kind==RELATION:
        refs=(entry['subject'],entry['target'],None)
    elif kind==ASSET:
        refs=(entry['asset'],None,None)
    elif kind==MAPPING:
        refs=(entry['entity'],entry['asset'],entry['variation'])
    else:
        raise ValueError('Unknown reference record kind')
    return tuple(codec.encode(ref) if ref is not None else None for ref in refs)


def projected(db,bundle,intern):
    counts=Counter()
    for kind,entry in values(db,bundle):
        ordinal=counts[kind]
        counts[kind]+=1
        payload=codec.checked_payload(entry)
        yield (kind,ordinal,*(intern(ref) if ref is not None else None for ref in endpoints(kind,entry)),payload,hashlib.sha256(payload).digest())


def decoded(row,resolve):
    """Check payload and normalized endpoints against the typed identities."""
    kind,ordinal,subject,target,appearance,payload,checksum=row
    if hashlib.sha256(payload).digest()!=checksum:
        raise ValueError('Stored reference checksum differs')
    entry=codec.decode(payload)
    if endpoints(kind,entry)!=tuple(resolve(ref) if ref is not None else None for ref in (subject,target,appearance)):
        raise ValueError('Stored reference endpoints differ')
    return entry


def stored_fingerprint(db):
    row=db.execute('SELECT fingerprint FROM source WHERE id=1').fetchone()
    return row[0] if row else None


def report(db):
    counts=dict(db.execute('SELECT kind,COUNT(*) FROM records GROUP BY kind'))
    return dict(relationships=counts.get(RELATION,0),assets=counts.get(ASSET,0),
                mappings=counts.get(MAPPING,0),
                identities=db.execute('SELECT COUNT(*) FROM identities').fetchone()[0],
                payload_bytes=db.execute('SELECT COALESCE(SUM(length(payload)),0) FROM records').fetchone()[0])


def open_readonly(path):
    return sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro&immutable=1',uri=True)


def build(db,path,bundle=BUNDLE_DIR):
    """Build privately and atomically replace a derived sidecar.

    The caller holds a consistent source snapshot. No user or source DB
    tables are written. A failed build leaves the last sidecar intact.
    """
    path=Path(path)
    identity=fingerprint(db,bundle)
    fd,temp=tempfile.mkstemp(prefix='.catalog-references-',suffix='.sqlite3',dir=path.parent)
    os.close(fd)
    try:
        with closing(sqlite3.connect(temp)) as out,out:
            out.executescript(SCHEMA)
            out.execute('INSERT INTO source VALUES(1,?)',(identity,))
            identities={}
            def intern(wire):
                if wire not in identities:
                    identities[wire]=len(identities)+1
                return identities[wire]
            out.executemany('INSERT INTO records VALUES(?,?,?,?,?,?,?)',projected(db,bundle,intern))
            out.executemany('INSERT INTO identities(id,wire) VALUES(?,?)',
                            ((identity,wire) for wire,identity in identities.items()))
            result=report(out)
            if out.execute('PRAGMA quick_check').fetchone()[0]!='ok':
                raise ValueError('Reference index integrity check failed')
        if fingerprint(db,bundle)!=identity:
            raise ValueError('Reference source changed during build')
        os.replace(temp,path)
        return result
    finally:
        Path(temp).unlink(missing_ok=True)


def verify(db,path,bundle=BUNDLE_DIR):
    """Compare every persisted record against an independent source traversal."""
    from itertools import zip_longest
    with closing(open_readonly(path)) as index:
        if stored_fingerprint(index)!=fingerprint(db,bundle):
            raise ValueError('Stored reference source fingerprint differs')
        identities=dict(index.execute('SELECT id,wire FROM identities'))
        expected_ids={}
        def intern(wire):
            if wire not in expected_ids:
                expected_ids[wire]=len(expected_ids)+1
            return expected_ids[wire]
        actual=index.execute('SELECT * FROM records ORDER BY kind,ordinal')
        for expected,row in zip_longest(projected(db,bundle,intern),actual):
            if expected!=row:
                raise ValueError('Stored reference record differs from source')
            decoded(row,identities.__getitem__)
        if identities!={identity:wire for wire,identity in expected_ids.items()}:
            raise ValueError('Stored identity dictionary differs from source')
        return report(index)


@contextmanager
def reader(db,path,bundle=BUNDLE_DIR,*,rebuild=False):
    """Open a checked source-bound snapshot; optionally rebuild when stale.

    Use outside request hot paths. Source fingerprinting scans catalog rows.
    The immutable SQLite handle continues to refer to its own generation
    even if another maintenance invocation atomically replaces the file.
    """
    identity=fingerprint(db,bundle)
    def current():
        try:
            index=open_readonly(path)
            try:
                if stored_fingerprint(index)==identity:
                    return index
            except BaseException:
                index.close()
                raise
            index.close()
        except sqlite3.DatabaseError:
            pass
        return None
    index=current()
    if index is None and rebuild:
        build(db,path,bundle)
        index=current()
    if index is None:
        raise ValueError('Reference index missing or stale; rebuild required')
    with closing(index):
        yield index


def lookup(index,kind,reference,*,direction='subject',relation=None):
    """Retrieve exact typed references; preserve source order and ambiguity."""
    if kind not in (RELATION,ASSET,MAPPING) or direction not in ('subject','target','appearance'):
        raise ValueError('Invalid reference lookup')
    if not isinstance(reference,(codec.EntityRef,codec.AssetRef)):
        raise ValueError('Typed reference required')
    identity=index.execute('SELECT id FROM identities WHERE wire=?',(codec.encode(reference),)).fetchone()
    if identity is None:
        return
    def resolve(key):
        row=index.execute('SELECT wire FROM identities WHERE id=?',(key,)).fetchone()
        if row is None:
            raise ValueError('Missing reference identity')
        return row[0]
    for row in index.execute(f'SELECT * FROM records WHERE kind=? AND {direction}=? ORDER BY ordinal',
                             (kind,identity[0])):
        entry=decoded(row,resolve)
        if relation is None or entry.get('relation')==relation:
            yield entry



@contextmanager
def source_snapshot(db_path):
    with closing(sqlite3.connect(Path(db_path).resolve().as_uri()+'?mode=ro',uri=True)) as db:
        db.execute('BEGIN')
        yield db


def prepare_runtime(db_path,data_dir,bundle=BUNDLE_DIR):
    """Serialize maintenance builders before opening a consistent source snapshot."""
    root=Path(data_dir)
    with sync_lock(root,name='references.lock'),source_snapshot(db_path) as db:
        with reader(db,root/FILENAME,bundle,rebuild=True) as index:
            return stored_fingerprint(index)


class RuntimeReferences:
    """Optional, generation-scoped maintenance; never block the web app on a sidecar."""

    def __init__(self,db_path,data_dir,logger):
        self.db_path=db_path
        self.data_dir=data_dir
        self.logger=logger
        self.lock=threading.Lock()
        self.generation=0
        self.identity=None

    def start(self):
        with self.lock:
            self.generation+=1
            generation=self.generation
            self.identity=None

        def prepare():
            try:
                identity=prepare_runtime(self.db_path,self.data_dir)
            except (OSError,sqlite3.DatabaseError,ValueError,TypeError,KeyError,OverflowError):
                self.logger.exception('Reference index unavailable; using bundled artwork mappings')
                return
            with self.lock:
                if generation==self.generation:
                    self.identity=identity

        worker=threading.Thread(target=prepare,name='catalog-references',daemon=True)
        try:
            worker.start()
        except RuntimeError:
            self.logger.exception('Reference maintenance could not start; using bundled artwork mappings')
            return None
        return worker


def artwork_entries(index,category,name,origin):
    """Reconstruct the existing spreadsheet mapping interface, in source order."""
    entries=[]
    for record in lookup(index,MAPPING,relations.collectible(category,name)):
        if record['origin']==origin:
            entries.append(dict(record['fields'],asset=record['asset'].key))
    return entries


def runtime_artwork(path,identity,category,name,expected,*,optional=False):
    """Read typed mappings, retaining the original list as a safety oracle.

    A deleted mapping would not necessarily invalidate a row checksum. During
    migration compare the entire ordered list, including all extra fields,
    before using it. No file-availability or preview-review policy changes.
    """
    if identity is None:
        return expected
    try:
        with closing(open_readonly(path)) as index:
            if stored_fingerprint(index)!=identity:
                return expected
            entries=artwork_entries(index,category,name,'optional' if optional else 'spreadsheet')
            # The reconstructed asset key can move within the outer mapping.
            # Sort only those keys; retain list order and nested field types.
            canonical=lambda rows:codec.encode([dict(sorted(entry.items())) for entry in rows])
            if canonical(entries)==canonical(expected):
                return entries
    except (OSError,sqlite3.DatabaseError,ValueError,TypeError,KeyError,OverflowError):
        pass
    return expected


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir',type=Path,default=Path('/data'))
    parser.add_argument('--verify-only',action='store_true')
    args=parser.parse_args()
    path=args.data_dir/FILENAME
    source=args.data_dir/'tracker.sqlite3'
    if not args.verify_only:
        prepare_runtime(source,args.data_dir)
    with source_snapshot(source) as db:
        result=verify(db,path)
    print('Persistent catalog references:',result,'SQLite bytes:',path.stat().st_size,flush=True)


if __name__=='__main__':
    main()
