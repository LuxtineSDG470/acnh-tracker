"""Install packaged ACNH collection data safely into persistent storage.

The catalog and artwork pack are release assets, not user data. Startup fills
missing records/images only; users' edits, checkmarks, and custom art win.
An artwork ZIP keeps image path casing intact when publishing via GitHub Desktop.
"""
from __future__ import annotations

import json
import os
from .artwork_archives import MANIFEST, MAX_IMAGE, MAX_RELEASE, OriginalImages, local_manifest, safe_file
import sqlite3
import tempfile
from contextlib import nullcontext
import zipfile
from contextlib import closing
from pathlib import Path, PurePosixPath

from .catalog import read_open_catalog

BUNDLE_DIR = Path(__file__).resolve().parent.parent / 'bundle'
IMAGE_PACK = 'artwork-pack.zip'
MAX_IMAGES = 2_000
MAX_IMAGE_SIZE = 2_000_000
MAX_TOTAL_IMAGE_BYTES = 64_000_000


def _safe_relative_image(name: str) -> Path:
    if not isinstance(name, str) or not name or '\\' in name or '\x00' in name:
        raise ValueError('Invalid bundled image name')
    path = PurePosixPath(name)
    if (path.is_absolute() or not path.parts or
            any(p in ('.', '..', '') for p in path.parts) or
            path.suffix not in ('.png', '.webp')):
        raise ValueError('Invalid bundled image path')
    return Path(*path.parts)


def original_images(bundle=BUNDLE_DIR):
    """Open the authoritative collections or a maintainer's legacy import fixture."""
    if (bundle / MANIFEST).is_file():
        return OriginalImages(bundle)
    return zipfile.ZipFile(bundle / IMAGE_PACK)


def inspect_bundled_data(bundle_dir: Path = BUNDLE_DIR):
    """Fail with a specific path on incomplete archives, before seeding.

    This check is run in GitHub Actions before the Docker image can publish.
    """
    manifest = bundle_dir / 'catalog.json'
    pack = bundle_dir / IMAGE_PACK
    if not manifest.is_file() or not ((bundle_dir / MANIFEST).is_file() or pack.is_file()):
        raise RuntimeError('Packaged catalog or artwork manifest is missing')
    raw = manifest.read_bytes()
    records = read_open_catalog(raw)
    payload = json.loads(raw)
    mappings = payload.get('image_mappings')
    if not isinstance(mappings, list):
        raise ValueError('Packaged image map missing')
    valid_items = {(row[0], row[1]) for row in records}
    if len(records) != len(valid_items):
        raise ValueError('Duplicate items in packaged catalog')

    release = local_manifest(bundle_dir) if (bundle_dir / MANIFEST).is_file() else None
    # Slim Docker images contain the manifest only. Inspect the original
    # image inventory without opening remote archives in a web process.
    manifest_only = release is not None and not any(
        (bundle_dir/'artwork-groups'/name).is_file() for name in release['archives'])
    with (nullcontext(None) if manifest_only else original_images(bundle_dir)) as images:
        if manifest_only:
            entries = []
            for desc in release['archives'].values():
                for row in desc['assets'].values():
                    if 'legacy' in row:
                        info = zipfile.ZipInfo(row['legacy'])
                        info.file_size = row['size']
                        entries.append(info)
        else:
            entries = images.infolist()
        grouped = manifest_only or isinstance(images, OriginalImages)
        if not entries or len(entries) > (100000 if grouped else MAX_IMAGES):
            raise ValueError('Invalid number of images in artwork pack')
        paths = set()
        total = 0
        for entry in entries:
            if entry.is_dir():
                raise ValueError('Unexpected directory in artwork pack: ' + entry.filename)
            _safe_relative_image(entry.filename)
            if entry.filename in paths:
                raise ValueError('Duplicate artwork pack path: ' + entry.filename)
            paths.add(entry.filename)
            if not 0 < entry.file_size <= (MAX_IMAGE if grouped else MAX_IMAGE_SIZE):
                raise ValueError('Invalid image size in pack: ' + entry.filename)
            total += entry.file_size
            if total > (MAX_RELEASE if grouped else MAX_TOTAL_IMAGE_BYTES):
                raise ValueError('Artwork pack uncompressed size exceeds limit')
        # Validate actual bytes/CRC, not only ZIP directory entries.
        damaged = images.testzip() if isinstance(images, zipfile.ZipFile) else None
        if damaged is not None:
            raise ValueError('Corrupt image in artwork pack: ' + damaged)

    prepared = []
    seen_mappings = set()
    for mapping in mappings:
        if not isinstance(mapping, list) or len(mapping) != 3:
            raise ValueError('Invalid packaged image map')
        cat, name, filename = mapping
        _safe_relative_image(filename)
        if (cat, name) not in valid_items:
            raise ValueError(f'Bundled image mapping points to a missing item: {cat}/{name}')
        if filename not in paths:
            raise ValueError(f'Bundled image is missing from artwork pack: {filename}')
        if (cat, name) in seen_mappings:
            raise ValueError(f'Duplicate bundled image mapping: {cat}/{name}')
        seen_mappings.add((cat, name))
        prepared.append((cat, name, filename))
    return records, prepared, paths


def _install_originals(root, bundle, paths):
    """Validate and stage all missing original images before making any visible."""
    missing = []
    for name in sorted(paths):
        target = safe_file(root, 'artwork/' + name)
        if not target.exists():
            missing.append((name, target))
        elif not target.is_file():
            raise ValueError(f'Invalid artwork cache file: {name}')
    if not missing:
        return 0
    installed = []
    with tempfile.TemporaryDirectory(prefix='.seed-', dir=root) as directory:
        stage = Path(directory)
        with original_images(bundle) as source:
            for n, (name, _) in enumerate(missing):
                (stage/str(n)).write_bytes(source.read(name))
        try:
            for n, (_, target) in enumerate(missing):
                target.parent.mkdir(parents=True, exist_ok=True)
                try:
                    if os.name == 'nt':
                        os.rename(stage/str(n), target)
                    else:
                        os.link(stage/str(n), target)
                except FileExistsError:
                    continue
                installed.append(target)
        except OSError:
            for target in installed:
                target.unlink(missing_ok=True)
            raise
    return len(installed)


def install_bundled_data(db_path: str, data_dir: str, bundle_dir: Path = BUNDLE_DIR) -> dict[str, int]:
    """Seed missing artwork and catalog records without overwriting user content."""
    records, mappings, paths = inspect_bundled_data(bundle_dir)
    release = local_manifest(bundle_dir) if (bundle_dir / MANIFEST).is_file() else None
    # The background synchronizer activates release artwork. Catalog and
    # database startup must remain available without a network connection.
    manifest_only = release is not None and not any(
        (bundle_dir/'artwork-groups'/name).is_file() for name in release['archives'])
    copied = 0 if manifest_only else _install_originals(Path(data_dir), bundle_dir, paths)
    with closing(sqlite3.connect(db_path, timeout=15)) as con, con:
        before = con.execute('SELECT COUNT(*) FROM catalog_items').fetchone()[0]
        con.executemany('''INSERT OR IGNORE INTO catalog_items
            (category,name,position,price,metadata) VALUES(?,?,?,?,?)''', records)
        added = con.execute('SELECT COUNT(*) FROM catalog_items').fetchone()[0] - before
        # Apply targeted release corrections once, including existing installations.
        # Preserve ownership, custom artwork and unrelated metadata/price fields.
        for correction_file in (bundle_dir / 'catalog-corrections.json', bundle_dir / 'diy-corrections.json', bundle_dir / 'rarity-corrections.json'):
            if correction_file.is_file():
                correction = json.loads(correction_file.read_text())
                con.execute('CREATE TABLE IF NOT EXISTS catalog_corrections (version INTEGER PRIMARY KEY)')
                version = correction['version']
                if not con.execute('SELECT 1 FROM catalog_corrections WHERE version=?', (version,)).fetchone():
                    for patch in correction['patches']:
                        key = (patch['category'], patch['name'])
                        row = con.execute('SELECT metadata FROM catalog_items WHERE category=? AND name=?', key).fetchone()
                        if row is not None:
                            metadata = json.loads(row[0])
                            metadata.update(patch['metadata'])
                            con.execute('UPDATE catalog_items SET metadata=? WHERE category=? AND name=?',
                                        (json.dumps(metadata, ensure_ascii=False), *key))
                            if 'price_from' in patch:
                                con.execute('UPDATE catalog_items SET price=? WHERE category=? AND name=? AND price=?',
                                            (patch['price_to'], *key, patch['price_from']))
                    con.execute('INSERT INTO catalog_corrections VALUES (?)', (version,))
        # The three Halloween reward items were incorrectly listed as recipes.
        # Remove only these explicitly retired catalog rows; leave the players'
        # saved ownership records and custom artwork mappings intact for export.
        manifest = json.loads((bundle_dir / 'catalog.json').read_text())
        retired = set(manifest.get('retired_diy_recipes', [])) & {
            'Spooky flooring', 'Spooky rug', 'Spooky wall'}
        con.executemany("DELETE FROM catalog_items WHERE category='diy' AND name=?",
                        ((name,) for name in retired))
        con.executemany("INSERT OR IGNORE INTO catalog_images(category,name,path) VALUES(?,?,?)", mappings)
        after = con.execute('SELECT COUNT(*) FROM catalog_items').fetchone()[0]

    return {'catalog_total': after, 'catalog_added': added,
            'images_copied': copied, 'images_mapped': len(mappings)}
