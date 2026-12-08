"""Build collection ZIPs from the named spreadsheet library and installation artwork."""
import filecmp
import json
import re
import sys
import tempfile
from collections import defaultdict
from pathlib import Path
from zipfile import ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.catalog import CATEGORIES, COLLECTION_GROUPS
from app.seed import IMAGE_PACK, inspect_bundled_data
from scripts.name_spreadsheet_artwork import slug

MAX_BYTES = 90 * 1024 * 1024
MARKER = b'ACNH Tracker grouped artwork export v1'


def collect(bundle, original):
    _, mappings, _ = inspect_bundled_data(bundle)
    names = defaultdict(dict)
    for category, item, filename in mappings:
        names[filename].setdefault(category, item)
    groups = defaultdict(list)
    for entry in original.infolist():
        filename = entry.filename
        # Some alternate recipe images live in the pack without a catalog row.
        fallback = 'diy' if filename.startswith('recipe/') else 'bundle-extras'
        for category, item in names.get(filename, {fallback: None}).items():
            exported = Path(filename)
            if item and re.match(r'^(?:source-)?\d+(?:$|[-_])', exported.stem):
                exported = exported.with_name(f'{slug(item)}--{exported.name}')
            groups[category].append(('original/' + exported.as_posix(), entry.file_size, filename))

    manifest = json.loads((bundle / 'spreadsheet-artwork.json').read_bytes())
    library = bundle.parent / 'spreadsheet-artwork'
    files = {p.relative_to(library).as_posix(): p for p in library.rglob('*.png')}
    paths = manifest['paths']
    if paths.keys() != manifest['urls'].keys() or len(set(paths.values())) != len(paths):
        raise ValueError('The named artwork paths do not match the URL catalog.')
    missing = set(paths.values()) - files.keys()
    if missing:
        raise FileNotFoundError(f'{len(missing)} catalog PNGs missing, including {min(missing)}')
    memberships = defaultdict(set)
    for cat, items in manifest['items'].items():
        for entries in items.values():
            for entry in entries:
                memberships[paths[entry['asset']]].add(cat)
    for relative, source in files.items():
        for category in memberships.get(relative, {'unassigned'}):
            groups[category].append(('spreadsheet/' + relative, source.stat().st_size, source))
    return groups


def split_archives(entries):
    # Stored PNGs/WebPs have a predictable ZIP size including both directory headers.
    part = []
    overhead = 22 + len(MARKER)
    size = overhead
    for entry in sorted(entries):
        name, length, _ = entry
        cost = length + 76 + 2 * len(name.encode('utf-8'))
        if cost + overhead > MAX_BYTES:
            raise ValueError(f'Single image exceeds archive size limit: {name}')
        if part and size + cost > MAX_BYTES:
            yield part
            part, size = [], overhead
        part.append(entry)
        size += cost
    if part:
        yield part


def build(bundle, stage):
    hierarchy = {cat: group for group, cats in COLLECTION_GROUPS for cat in cats}
    titles = {**CATEGORIES, 'unassigned': 'Unassigned source images', 'bundle-extras': 'Bundle extras'}
    index = ['# Artwork ZIPs', '',
             'Open any ZIP on its own. The original folder inside each ZIP holds installation '
             'artwork. The spreadsheet folder holds the named catalog PNGs.', '',
             '| Group | Collection | Images | ZIP files |', '| --- | --- | ---: | --- |']
    with ZipFile(bundle / IMAGE_PACK) as original:
        groups = collect(bundle, original)
        for cat in sorted(groups, key=lambda k: (hierarchy.get(k, 'Other'), titles[k])):
            title, group = titles[cat], hierarchy.get(cat, 'Other')
            parts = list(split_archives(groups[cat]))
            links = []
            for number, part in enumerate(parts, 1):
                suffix = f'-{number:02}' if len(parts) > 1 else ''
                relative = f'{slug(group)}/{slug(title)}{suffix}.zip'
                target = stage / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                with ZipFile(target, 'x') as archive:
                    archive.comment = MARKER
                    for name, _, source in part:
                        data = source.read_bytes() if isinstance(source, Path) else original.read(source)
                        info = ZipInfo(name)  # Fixed ZIP metadata makes rebuilds reproducible.
                        info.create_system = 3
                        info.external_attr = 0o100644 << 16
                        archive.writestr(info, data)
                with ZipFile(target) as archive:
                    if archive.testzip() is not None or target.stat().st_size > MAX_BYTES:
                        raise ValueError(f'Archive verification failed: {relative}')
                label = f'Part {number}' if len(parts) > 1 else 'Download'
                links.append(f'[{label}]({relative})')
            index.append(f'| {group} | {title} | {len(groups[cat]):,} | {" · ".join(links)} |')
    (stage / 'README.md').write_text('\n'.join(index) + '\n', encoding='utf-8', newline='\n')


def main():
    bundle = ROOT / 'bundle'
    destination = bundle / 'artwork-groups'
    with tempfile.TemporaryDirectory(dir=bundle, prefix='.artwork-export-') as temp:
        stage = Path(temp)
        build(bundle, stage)
        generated = {p.relative_to(stage) for p in stage.rglob('*') if p.is_file()}
        obsolete = []
        for existing in destination.glob('*/*.zip'):
            relative = existing.relative_to(destination)
            with ZipFile(existing) as archive:
                owned = archive.comment == MARKER
            if relative in generated and not owned:
                raise FileExistsError(f'Unrelated ZIP at {existing}')
            if relative not in generated and owned:
                obsolete.append(existing)
        for relative in sorted(generated):
            target, source = destination / relative, stage / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.exists() or not filecmp.cmp(source, target, shallow=False):
                source.replace(target)
        for path in obsolete:
            path.unlink()
    print(f'{len(generated) - 1} collection ZIPs verified in {destination}')


if __name__ == '__main__':
    main()
