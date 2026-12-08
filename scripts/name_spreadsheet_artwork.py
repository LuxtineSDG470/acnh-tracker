"""Name repository PNGs from the catalog and regenerate the GitHub artwork index."""
import argparse
import errno
import hashlib
import json
import os
import re
import sys
import tempfile
import unicodedata
from collections import defaultdict
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.catalog import CATEGORIES

SYMBOLS = str.maketrans({"←": " left ", "→": " right ", "↑": " up ", "↓": " down ",
                         "×": " cross ", "?": " question ", "&": " and ", "'": "", "’": ""})


def slug(text):
    text = text.translate(SYMBOLS)
    text = ''.join(f' symbol-{ord(ch):x} ' if unicodedata.category(ch) == 'Co' else ch
                   for ch in text)
    ascii_text = unicodedata.normalize('NFKD', text).encode('ascii', 'ignore').decode()
    return re.sub('[^a-z0-9]+', '-', ascii_text.lower()).strip('-')


def source_name(url):
    return Path(unquote(urlsplit(url).path)).name


def display_names(catalog):
    return {(r['category'], r['name']): r['metadata'].get('display_name') or r['name']
            for r in catalog['records']}


def named_paths(art, names):
    candidates = defaultdict(list)
    for category, items in art['items'].items():
        if category not in CATEGORIES:
            raise ValueError(f'Unknown collection {category!r}')
        for key, entries in items.items():
            for e in entries:
                if e['asset'] not in art['urls']:
                    raise ValueError(f'Missing image URL for {category}/{key}')
                style = e['style']
                if category == 'art' and not style.startswith('counterfeit_'):
                    style = 'genuine-' + style
                fields = [names.get((category, key), key), e.get('variant', '')]
                if style != 'item':
                    fields.append(style)
                stem = slug(' '.join(fields))
                candidates[e['asset']].append((category, stem))

    paths = {}
    prefixes = set()
    for asset, url in art['urls'].items():
        if hashlib.sha256(url.encode()).hexdigest() != asset or asset[:12] in prefixes:
            raise ValueError(f'Invalid or ambiguous artwork identifier {asset}')
        prefixes.add(asset[:12])
        if asset in candidates:
            category, stem = min(candidates[asset])
            directory = category
            if category in ('furniture', 'clothing', 'photos'):
                directory += '/' + (stem[:1] or '0')
        else:
            source = Path(unquote(urlsplit(url).path))
            directory = 'unassigned/' + (slug(source.parent.name) or 'source')
            # Separate words in source filenames such as HouseWallNDWoodA.
            words = re.sub(r'([a-z0-9])([A-Z])', r'\1 \2', source.stem)
            stem = slug(words)
        paths[asset] = f'{directory}/{(stem or "image")[:112].rstrip("-")}--{asset[:12]}.png'
    return paths


def write_changed(path, value):
    blob = value.encode('utf-8')
    if path.is_file() and path.read_bytes().replace(b'\r\n', b'\n') == blob:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, filename = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as tmp:
            tmp.write(blob)
        # mkstemp defaults to 0600. Bundle JSON must be readable by the
        # unprivileged tracker user when copied into a Linux container.
        os.chmod(filename, 0o644)
        os.replace(filename, path)
    finally:
        Path(filename).unlink(missing_ok=True)


def save_json(path, obj):
    write_changed(path, json.dumps(obj, ensure_ascii=False, separators=(',', ':')) + '\n')


def move_images(library, paths):
    # The ID suffix also identifies a previously named file after an interrupted
    # run or a workbook edit that changes its category, display name or variant.
    by_prefix = {asset[:12]: asset for asset in paths}
    found = {}
    for png in library.rglob('*.png'):
        if re.fullmatch('[0-9a-f]{64}', png.stem):
            asset = png.stem
        else:
            suffix = png.stem.rsplit('--', 1)[-1]
            asset = by_prefix.get(suffix)
        if asset not in paths:
            continue  # Keep images from older workbooks and unrelated files.
        if asset in found:
            raise ValueError(f'Duplicate image for {asset}: {found[asset]} and {png}')
        found[asset] = png

    moves = []
    for asset, source in found.items():
        target = library / paths[asset]
        if source != target:
            if target.exists():
                raise FileExistsError(target)
            moves.append((source, target))
    for source, target in moves:
        target.parent.mkdir(parents=True, exist_ok=True)
        source.rename(target)
    for shard in library.iterdir():
        if re.fullmatch('[0-9a-f]{2}', shard.name) and shard.is_dir() and not shard.is_symlink():
            try:
                shard.rmdir()
            except OSError as exc:
                if exc.errno != errno.ENOTEMPTY:
                    raise
    return set(found), len(moves)


def markdown(text):
    return re.sub(r'([\\|\[\]])', r'\\\1', text).replace('\n', ' ')


def browse_pages(art, names, present, archives=None, archive_base=None):
    paths = art['paths']

    def link(asset, label):
        label = markdown(label)
        if archives and asset in archives:
            from app.artwork_sync import archive_url
            target = (archive_url(archive_base, archives[asset]) if archive_base
                      else '../../bundle/artwork-groups/' + archives[asset])
            return f'[{label}]({target})'
        return f'[{label}](../{paths[asset]})' if asset in present else f'{label} (PNG pending)'

    pages = {}
    summary = ['# Artwork by collection', '', '| Collection | Items | Images | Browse |',
               '| --- | ---: | ---: | --- |']

    def collection(key, title, rows, item_count, image_count):
        # Keep item variations together and cap each GitHub page at about 300 links.
        chunks = []
        chunk = []
        weight = 0
        for row, count in rows:
            if chunk and weight + count > 300:
                chunks.append(chunk)
                chunk, weight = [], 0
            chunk.append(row)
            weight += count
        if chunk:
            chunks.append(chunk)
        filenames = [f'{key}.md' if len(chunks) == 1 else f'{key}-{i:02}.md'
                     for i in range(1, len(chunks) + 1)]
        for i, (filename, rows) in enumerate(zip(filenames, chunks)):
            nav = ['[Artwork index](README.md)']
            if i:
                nav.append(f'[Previous]({filenames[i-1]})')
            if i+1 < len(chunks):
                nav.append(f'[Next]({filenames[i+1]})')
            heading = title if len(chunks) == 1 else f'{title} — {i+1} of {len(chunks)}'
            columns = 'Source filename | PNG' if key == 'unassigned' else 'Item | Image style / variation'
            pages[filename] = '\n'.join([f'# {heading}', '', ' · '.join(nav), '',
                                         f'| {columns} |', '| --- | --- |', *rows, ''])
        browse = ' · '.join(f'[{i}]({name})' for i, name in enumerate(filenames, 1))
        summary.append(f'| {title} | {item_count} | {image_count} | {browse} |')

    assigned = set()
    for cat, items in art['items'].items():
        rows = []
        assets = set()
        for key in sorted(items, key=lambda k: (names.get((cat, k), k).casefold(), k)):
            links = []
            for e in items[key]:
                label = e['style'].replace('_', ' ')
                if e.get('variant'):
                    label += ' · ' + e['variant']
                links.append(link(e['asset'], label))
                assets.add(e['asset'])
            rows.append((f'| {markdown(names.get((cat, key), key))} | {" · ".join(links)} |', len(links)))
        collection(cat, CATEGORIES[cat], rows, len(items), len(assets))
        assigned.update(assets)
    unassigned = sorted(paths.keys() - assigned, key=lambda a: (source_name(art['urls'][a]).casefold(), a))
    rows = [(f'| {markdown(source_name(art["urls"][a]))} | {link(a, "View image")} |', 1)
            for a in unassigned]
    collection('unassigned', 'Unassigned source images', rows, '—', len(rows))
    summary += ['', f'{len(present):,} of {len(paths):,} catalog PNGs available. '
                f'{len(unassigned):,} have source filenames only.', '']
    pages['README.md'] = '\n'.join(summary)
    return pages


def prepare_library(bundle, catalog, art):
    names = display_names(catalog)
    art['paths'] = named_paths(art, names)
    library = bundle.parent / 'spreadsheet-artwork'
    if not library.is_dir():
        return
    manifest = bundle / 'artwork-groups/manifest.json'
    archives = {}
    archive_base = None
    if manifest.is_file():
        from app.artwork_archives import local_manifest
        from app.artwork_sync import release_base
        release = local_manifest(bundle)
        archive_base = release_base(release)
        archives = {a:filename for filename,d in release['archives'].items()
                    for a in d['assets'] if a in art['urls']}
        present, moved = set(archives), 0
    else:
        present, moved = move_images(library, art['paths'])
    pages = browse_pages(art, names, present, archives, archive_base)
    index = library / 'index'
    for filename, body in pages.items():
        write_changed(index / filename, body)
    for path in index.glob('*.md'):
        if path.name not in pages and '[Artwork index](README.md)' in path.read_text(encoding='utf-8'):
            write_changed(path, '# Artwork index\n\n[Browse current collections](README.md)\n')
    print(f'Artwork: {moved:,} renamed, {len(present):,} present, {len(art["paths"])-len(present):,} pending.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bundle', type=Path, default=ROOT / 'bundle')
    bundle = parser.parse_args().bundle.resolve()
    catalog = json.loads((bundle / 'spreadsheet-catalog.json').read_text(encoding='utf-8'))
    manifest = bundle / 'spreadsheet-artwork.json'
    art = json.loads(manifest.read_text(encoding='utf-8'))
    prepare_library(bundle, catalog, art)
    save_json(manifest, art)


if __name__ == '__main__':
    main()
