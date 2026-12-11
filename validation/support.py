"""Common catalog fixtures and optional Flask runtime for test suites."""
from __future__ import annotations

from contextlib import closing, contextmanager
import json
import sqlite3
import zipfile
from pathlib import Path

from app.seed import original_images, BUNDLE_DIR, IMAGE_PACK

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
with original_images(BUNDLE_DIR) as _pack:
    ASSET_COUNT = len(_pack.namelist())


@contextmanager
def test_db(*args, **kwargs):
    """Commit or roll back each test transaction and close it before fixture cleanup."""
    with closing(sqlite3.connect(*args, **kwargs)) as connection, connection:
        yield connection


def fresh_database(filename: Path):
    with test_db(filename) as db:
        db.executescript('''CREATE TABLE catalog_items (
            category TEXT NOT NULL, name TEXT NOT NULL, position INTEGER NOT NULL,
            price INTEGER, metadata TEXT NOT NULL, PRIMARY KEY(category,name));
            CREATE TABLE catalog_images (
            category TEXT NOT NULL, name TEXT NOT NULL, path TEXT NOT NULL,
            PRIMARY KEY(category,name));
            CREATE TABLE owned_items (
            user_id INTEGER NOT NULL, category TEXT NOT NULL, name TEXT NOT NULL,
            PRIMARY KEY(user_id,category,name));''')


def card_template_environment(*,autoescape=True,strict=True):
    """Real card presentation globals, with deterministic test-only URLs."""
    from jinja2 import Environment, FileSystemLoader, StrictUndefined, Undefined
    from app.display import configure_presentation
    env=Environment(loader=FileSystemLoader(str(TEMPLATES)),autoescape=autoescape,
                    undefined=StrictUndefined if strict else Undefined)
    configure_presentation(env)
    env.globals['url_for']=lambda endpoint,**kwargs:'/'+endpoint
    return env
