"""Validated collection release metadata and bounded, checksum-verified ZIP access."""
import hashlib
import json
import os
import re
import stat
from contextlib import ExitStack
from functools import lru_cache
from pathlib import Path, PurePosixPath, PureWindowsPath
from zipfile import ZipFile, ZipInfo

MANIFEST = 'artwork-groups/manifest.json'
MAX_ARCHIVE = 100 * 1024**2
MAX_IMAGE = 16 * 1024**2
MAX_RELEASE = 4 * 1024**3
MAX_MANIFEST = 48 * 1024**2
HEX = re.compile('[0-9a-f]{64}')


def sha(data):
    return hashlib.sha256(data).hexdigest()


def file_sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')


def original_id(path):
    return sha(('original/' + path).encode('utf-8'))


def safe_name(name):
    if not isinstance(name, str) or not name or len(name) > 400 or any(
            ord(ch) < 32 or ch in '\\:<>"|?*' for ch in name):
        raise ValueError(f'Invalid artwork path {name!r}')
    for part in name.split('/'):
        if part in ('', '.', '..') or part.endswith((' ', '.')) or PureWindowsPath(part).is_reserved():
            raise ValueError(f'Invalid artwork path {name!r}')
    return name


def safe_file(root, relative):
    target = root / safe_name(relative)
    resolved_root = root.resolve()
    resolved = target.resolve()
    if resolved != resolved_root / relative or not resolved.is_relative_to(resolved_root):
        raise ValueError(f'Artwork path leaves storage: {relative}')
    if os.name == 'nt' and len(str(target.absolute())) >= 240:
        absolute = str(target.absolute())
        prefix = chr(92) * 2 + '?' + chr(92)
        if not absolute.startswith(prefix):
            if absolute.startswith(chr(92) * 2):
                absolute = 'UNC' + chr(92) + absolute[2:]
            return Path(prefix + absolute)
    return target


def parse_manifest(raw):
    if len(raw) > MAX_MANIFEST:
        raise ValueError('Artwork manifest too large')
    release = json.loads(raw)
    archives = release['archives']
    if (release['schema'] != 1 or not archives or len(archives) > 512
            or release['version'] != sha(canonical(archives))):
        raise ValueError('Invalid artwork release version or archive list')
    ids, filenames = set(), set()
    total = 0
    for filename, archive in archives.items():
        if (not re.fullmatch(r'[a-z0-9-]+/[a-z0-9-]+\.zip', filename)
                or not HEX.fullmatch(archive['sha256']) or not 0 < archive['size'] <= MAX_ARCHIVE):
            raise ValueError(f'Invalid collection archive: {filename}')
        members = archive['assets']
        if not 0 < len(members) <= 25000:
            raise ValueError(f'Invalid number of members in {filename}')
        for asset, row in members.items():
            path = safe_name(row['path'])
            if (not HEX.fullmatch(asset) or asset in ids or path.casefold() in filenames
                    or not HEX.fullmatch(row['sha256']) or not 0 < row['size'] <= MAX_IMAGE
                    or PurePosixPath(path).suffix not in ('.png', '.webp')):
                raise ValueError(f'Invalid or duplicate image in {filename}: {path}')
            if path.startswith('original/'):
                legacy = safe_name(row['legacy'])
                if original_id(legacy) != asset or Path(legacy).suffix != Path(path).suffix:
                    raise ValueError(f'Invalid installation asset ID: {path}')
            elif 'legacy' in row or not path.startswith('spreadsheet/') or not path.endswith('.png'):
                raise ValueError(f'Unknown artwork namespace: {path}')
            ids.add(asset)
            filenames.add(path.casefold())
            total += row['size']
    if total > MAX_RELEASE or len(ids) > 100000:
        raise ValueError('Artwork release too large')
    return release


def fingerprint(path):
    s = path.stat()
    return s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns


@lru_cache(maxsize=3)
def _local_manifest(path, fingerprint_value):
    return parse_manifest(path.read_bytes())


def local_manifest(bundle):
    path = bundle / MANIFEST
    return _local_manifest(path, fingerprint(path))


def check_zip(path, desc):
    if path.stat().st_size != desc['size'] or file_sha(path) != desc['sha256']:
        raise ValueError(f'Archive checksum mismatch: {path.name}')
    with ZipFile(path) as z:
        entries = z.infolist()
        rows = {r['path']: r for r in desc['assets'].values()}
        if len(entries) != len(rows) or {i.filename for i in entries} != rows.keys():
            raise ValueError(f'Archive contents differ from manifest: {path.name}')
        for info in entries:
            mode = stat.S_IFMT(info.external_attr >> 16)
            if (mode not in (0, stat.S_IFREG) or info.flag_bits & 1
                    or info.file_size != rows[info.filename]['size'] or info.compress_type not in (0, 8)):
                raise ValueError(f'Invalid ZIP member: {info.filename}')


def image_bytes(z, row):
    data = z.read(row['path'])
    if len(data) != row['size'] or sha(data) != row['sha256']:
        raise ValueError(f'Image checksum mismatch: {row["path"]}')
    return data


@lru_cache(maxsize=256)
def _checked_local(bundle, filename, version, signature):
    desc = local_manifest(bundle)['archives'][filename]
    check_zip(bundle / 'artwork-groups' / filename, desc)


class OriginalImages:
    """Original installation names backed directly by verified collection members."""
    def __init__(self, bundle):
        manifest = local_manifest(bundle)
        self.stack = ExitStack()
        self.zips = {}
        self.rows = {}
        try:
            for filename, desc in manifest['archives'].items():
                rows = [r for r in desc['assets'].values() if 'legacy' in r]
                if rows:
                    path = bundle / 'artwork-groups' / filename
                    _checked_local(bundle, filename, manifest['version'], fingerprint(path))
                    self.zips[filename] = self.stack.enter_context(ZipFile(path))
                    for row in rows:
                        self.rows[row['legacy']] = filename, row
        except BaseException:
            self.stack.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.stack.close()

    def namelist(self):
        return list(self.rows)

    def infolist(self):
        entries = []
        for name, (_, row) in self.rows.items():
            info = ZipInfo(name)
            info.file_size = row['size']
            entries.append(info)
        return entries

    def read(self, name):
        filename, row = self.rows[name.filename if isinstance(name, ZipInfo) else name]
        return image_bytes(self.zips[filename], row)

