"""SQLite online snapshot utility, independent from Flask and its request context."""
from __future__ import annotations

import os
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path


# Deterministic projections/checkpoints rebuilt by initialize_installation.
# Do not omit user tables, catalog metadata, artwork mappings or import versions.
DERIVED_TABLES=('catalog_encoded_records','catalog_encoded_dictionary','catalog_entity_index','catalog_install_state')


def make_backup(db_path: str, backup_path: str, *, portable=False) -> None:
    """Consistent SQLite snapshot; optionally omit rebuildable catalog caches."""

    target = Path(backup_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix='backup-', suffix='.sqlite', dir=target.parent)
    os.close(fd)
    try:
        with closing(sqlite3.connect(db_path, timeout=30)) as source, closing(sqlite3.connect(temp)) as dest:
            source.backup(dest)
            if portable:
                with dest:
                    from .encoded_catalog import change_storage
                    if dest.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='catalog_items'").fetchone():
                        change_storage(dest,encoded=False,keep_projection=False)
                    for table in DERIVED_TABLES:
                        dest.execute(f'DROP TABLE IF EXISTS {table}')
                # Reclaim the dropped pages in the private snapshot only.
                dest.execute('VACUUM')
        os.replace(temp, target)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)
