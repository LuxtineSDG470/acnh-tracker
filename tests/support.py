"""Common catalog fixtures and optional Flask runtime for test suites."""
from __future__ import annotations

import json
import sqlite3
import zipfile
from pathlib import Path

from app.seed import BUNDLE_DIR, IMAGE_PACK

try:
    from app.web import create_app
except ModuleNotFoundError as exc:
    if exc.name not in ('flask', 'werkzeug'):
        raise
    create_app = None

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / 'app' / 'templates'

MANIFEST = json.loads((BUNDLE_DIR / "catalog.json").read_text())
ITEM_COUNT = len(MANIFEST["items"])
DIY_COUNT = sum(i["category"] == "diy" for i in MANIFEST["items"])
LINK_COUNT = len(MANIFEST["image_mappings"])
with zipfile.ZipFile(BUNDLE_DIR / IMAGE_PACK) as _pack:
    ASSET_COUNT = len(_pack.namelist())


def fresh_database(filename: Path):
    with sqlite3.connect(filename) as db:
        db.executescript('''CREATE TABLE catalog_items (
            category TEXT NOT NULL, name TEXT NOT NULL, position INTEGER NOT NULL,
            price INTEGER, metadata TEXT NOT NULL, PRIMARY KEY(category,name));
            CREATE TABLE catalog_images (
            category TEXT NOT NULL, name TEXT NOT NULL, path TEXT NOT NULL,
            PRIMARY KEY(category,name));
            CREATE TABLE owned_items (
            user_id INTEGER NOT NULL, category TEXT NOT NULL, name TEXT NOT NULL,
            PRIMARY KEY(user_id,category,name));''')
