"""Shared insert-only catalog write; never updates checkmarks or history."""
from contextlib import closing
import sqlite3
import json
from .identity import permanent_id


def by_name(pair):
    return pair[1]['name'].casefold()


def named_source(category,key,row):
    return dict(display_name=row['name'],official_name=row['name'],kind=row['kind'],
                spreadsheet_id=row['source_id'],collectible_id=permanent_id(category,key))


def inventory_metadata(category,key,row):
    return dict(named_source(category,key,row),sources=row['source'].split('; '),
                game_version=row['version'],material_sell=row['sell'],material_stack=row['stack'],
                material_notes=row['notes'],season_event=row['season'])


def catalog_rows(category,records,metadata,*,price=None,order=by_name):
    entries=records.items()
    if order is not None:
        entries=sorted(entries,key=order)
    for position,(key,row) in enumerate(entries,1):
        yield category,key,position,row[price] if price else None,json.dumps(
            metadata(key,row),ensure_ascii=False)


def insert_rows(db,values):
    before=db.total_changes
    db.executemany('INSERT OR IGNORE INTO catalog_items(category,name,position,price,metadata) VALUES(?,?,?,?,?)',values)
    return db.total_changes-before


def insert_catalog_rows(db_path, values):
    with closing(sqlite3.connect(db_path, timeout=30)) as db, db:
        return insert_rows(db,values)
