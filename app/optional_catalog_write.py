"""Shared insert-only catalog write; never updates checkmarks or history."""
from contextlib import closing
import sqlite3


def insert_catalog_rows(db_path, values):
    with closing(sqlite3.connect(db_path, timeout=30)) as db, db:
        before = db.total_changes
        db.executemany(
            'INSERT OR IGNORE INTO catalog_items(category,name,position,price,metadata) VALUES(?,?,?,?,?)',
            values)
        return db.total_changes - before
