"""Shared installation and verified warm restart of the encoded catalog."""
from contextlib import closing
import hashlib
from pathlib import Path
import sqlite3
from time import perf_counter

from .database import init_db, reconcile_rewards
from .seed import install_bundled_data, BUNDLE_DIR
from .artwork_archives import MANIFEST
from .encoded_catalog import refresh_index, transition_path
from .sqlite_backup import make_backup
from . import spreadsheet, optional_collections, typed_codec as codec

# This is a rebuildable checkpoint, not user data or an installation version.
STATE_TABLE='catalog_install_state'
SCHEMA=f"""CREATE TABLE IF NOT EXISTS {STATE_TABLE}(
    id INTEGER PRIMARY KEY CHECK(id=1), source TEXT NOT NULL, snapshot TEXT NOT NULL)"""
SNAPSHOT_QUERIES=(
    'SELECT category,name,position,price,metadata FROM catalog_items ORDER BY category,name',
    'SELECT category,name,path FROM catalog_images ORDER BY category,name',
    'SELECT id,manifest,checksum FROM catalog_encoded_dictionary ORDER BY id',
    'SELECT category,name,payload,source_stamp,classification,classification_stamp FROM catalog_encoded_records ORDER BY category,name',
    'SELECT version FROM spreadsheet_imports ORDER BY version',
    'SELECT version FROM catalog_corrections ORDER BY version',
)


def source_revision(bundle=BUNDLE_DIR):
    """Bind to packaged data and installation/projection code.

    Only slim manifest-only releases can bypass the seed step. Legacy
    releases may need to copy missing original artwork on every startup.
    """
    if not (bundle/MANIFEST).is_file() or any((bundle/'artwork-groups').rglob('*.zip')):
        return None
    digest=hashlib.sha256()
    app=Path(__file__).parent
    for root,paths in ((bundle,sorted(bundle.rglob('*.json'))),(app,sorted(app.glob('*.py')))):
        for path in paths:
            digest.update(codec.encode((root.name,str(path.relative_to(root)),hashlib.sha256(path.read_bytes()).digest())))
    return digest.hexdigest()


def snapshot(db):
    """Hash catalog state only, independent of user ownership and history."""
    digest=hashlib.sha256()
    for query in SNAPSHOT_QUERIES:
        digest.update(codec.encode(query))
        for row in db.execute(query):
            digest.update(codec.encode(tuple(row)))
    return digest.hexdigest()


def warm_catalog(db_path,revision):
    if revision is None:
        return None
    with closing(sqlite3.connect(db_path,timeout=30)) as db:
        db.execute('BEGIN')
        try:
            state=db.execute(f'SELECT source,snapshot FROM {STATE_TABLE} WHERE id=1').fetchone()
            if not state or state[0]!=revision:
                return None
            total,text=db.execute("SELECT COUNT(*),COALESCE(SUM(typeof(metadata)!='blob'),0) FROM catalog_items").fetchone()
            if not total or text or snapshot(db)!=state[1]:
                return None
            return dict(catalog_total=total,catalog_added=0,images_copied=0,
                        images_mapped=db.execute('SELECT COUNT(*) FROM catalog_images').fetchone()[0],
                        encoded_reused=True)
        except sqlite3.DatabaseError:
            # A missing checkpoint or derived table requires the normal path.
            # Authoritative corruption is rejected by the hydration step.
            return None


def remember_catalog(db_path,revision):
    if revision is None:
        return
    with closing(sqlite3.connect(db_path,timeout=30)) as db,db:
        db.execute('BEGIN IMMEDIATE')
        db.execute(SCHEMA)
        db.execute(f'INSERT OR REPLACE INTO {STATE_TABLE}(id,source,snapshot) VALUES(1,?,?)',
                   (revision,snapshot(db)))


def initialize_installation(db_path,data_dir,*,encoded=False):
    """Apply migrations and install sources only when necessary.

    A warm encoded restart is allowed only if the exact verified catalog,
    correction/import ledger, dictionary and projections match the checkpoint.
    Account-specific reward reconciliation still runs on every startup.
    """
    started=perf_counter()
    init_db(db_path)
    revision=source_revision() if encoded else None
    if encoded:
        result=warm_catalog(db_path,revision)
        if result is not None:
            reconcile_rewards(db_path)
            print(f'Encoded catalog reused: {result["catalog_total"]} records; initialization {perf_counter()-started:.2f}s',flush=True)
            return result
    if encoded:
        backup=Path(data_dir)/'backups'/'pre-encoded-storage.sqlite3'
        if not backup.exists():
            # Capture the pre-install state before any source or binary writes.
            # A fresh installation has no catalog yet; this still preserves
            # any existing accounts, custom data and history.
            make_backup(db_path,str(backup),portable=True)
    else:
        transition_path(db_path,encoded=False)
    mode={'encoded':True} if encoded else {}
    result=install_bundled_data(db_path,data_dir,**mode)
    spreadsheet.install(db_path,**mode)
    optional_collections.install(db_path,**mode)
    reconcile_rewards(db_path)
    if encoded:
        stats=refresh_index(db_path,encoded=True)
        remember_catalog(db_path,revision)
        print(f'Encoded catalog rebuilt: {stats["rows"]} records; initialization {perf_counter()-started:.2f}s',flush=True)
    else:
        refresh_index(db_path)
    return result
