"""Synchronize immutable artwork objects, then publish one atomic lookup table."""
import argparse
import json
import os
import tempfile
import time
import urllib.request
from contextlib import contextmanager
from functools import lru_cache
from http.client import HTTPException
from pathlib import Path
from urllib.error import URLError
from zipfile import ZipFile, BadZipFile

from .artwork_archives import (MAX_MANIFEST, canonical, check_zip, file_sha,
                               fingerprint, image_bytes, local_manifest, parse_manifest,
                               safe_file)

BUNDLE = Path(__file__).resolve().parents[1] / 'bundle'
REPO = 'LuxtineSDG470/acnh-tracker'
STATE = '.artwork-library'


def flush_directory(path):
    if os.name == 'posix':
        fd = os.open(path, os.O_DIRECTORY | os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def ensure_directory(path):
    if not path.is_dir():
        ensure_directory(path.parent)
        path.mkdir(exist_ok=True)
        flush_directory(path.parent)


def atomic_write(target, data):
    ensure_directory(target.parent)
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as tmp:
        name = Path(tmp.name)
        try:
            tmp.write(data)
            tmp.flush()
            os.fsync(tmp.fileno())
        except BaseException:
            tmp.close()
            name.unlink(missing_ok=True)
            raise
    try:
        os.replace(name, target)
        flush_directory(target.parent)
    finally:
        name.unlink(missing_ok=True)


def control(root, name):
    return safe_file(root, STATE + '/' + name)


@contextmanager
def sync_lock(root, *, name='sync.lock'):
    lock = control(root, name)
    ensure_directory(lock.parent)
    with lock.open('a+b') as file:
        if os.name == 'nt':
            import msvcrt
            file.seek(0)
            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(file, fcntl.LOCK_EX)
        yield


@lru_cache(maxsize=4)
def _snapshot(path, signature):
    return json.loads(path.read_bytes())


def snapshot(root):
    path = root / STATE / 'active.json'
    try:
        return _snapshot(path, fingerprint(path))
    except FileNotFoundError:
        return {}


def active_path(root, asset, legacy=None):
    root = Path(root)
    entry = snapshot(root).get('files', {}).get(asset)
    if entry is None:
        return None
    if legacy and legacy.is_file() and list(fingerprint(legacy)) != entry.get('legacy_stamp'):
        return None  # A restored or customized installation image takes priority.
    relative = entry['file']
    if not relative.startswith((STATE+'/objects/', 'spreadsheet-artwork/', 'artwork/')) or Path(relative).suffix not in ('.png','.webp'):
        raise ValueError('Invalid artwork snapshot path')
    path = safe_file(root, relative)
    return path if path.is_file() else None


def get_remote(url, limit, output):
    req = urllib.request.Request(url, headers={'User-Agent':'ACNH-Tracker-artwork/1'})
    with urllib.request.urlopen(req, timeout=60) as response:
        read = 0
        while chunk := response.read(1024 * 1024):
            read += len(chunk)
            if read > limit:
                raise ValueError('Artwork download exceeds declared size')
            output.write(chunk)


def release_base(release):
    return f'https://github.com/{REPO}/releases/download/artwork-{release["version"][:16]}/'


def archive_url(base, filename):
    return base + filename.replace('/', '--')


def remote_release():
    from io import BytesIO
    ref = BytesIO()
    get_remote('https://api.github.com/repos/' + REPO + '/git/ref/heads/main', 65536, ref)
    commit = json.loads(ref.getvalue())['object']['sha']
    if len(commit) != 40 or any(c not in '0123456789abcdef' for c in commit):
        raise ValueError('Invalid GitHub commit ID')
    base = f'https://raw.githubusercontent.com/{REPO}/{commit}/bundle/artwork-groups/'
    output = BytesIO()
    get_remote(base + 'manifest.json', MAX_MANIFEST, output)
    release = parse_manifest(output.getvalue())
    release_url = release_base(release)
    published = BytesIO()
    get_remote(release_url + 'manifest.json', MAX_MANIFEST, published)
    if parse_manifest(published.getvalue()) != release:
        raise ValueError('Published artwork manifest differs from the catalog manifest')
    return release, release_url


def valid_custom_image(path):
    # Only unknown original bytes need decoding. Verified canonical cache hits use SHA-256.
    from PIL import Image
    try:
        with Image.open(path) as image:
            if image.format not in ('PNG', 'WEBP'):
                return False
            image.verify()
        return True
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        return False


def apply_release(root, bundle, release, remote=None):
    root = Path(root)
    bundled = local_manifest(bundle)
    sheet = json.loads((bundle/'spreadsheet-artwork.json').read_bytes())
    baseline = {a:r for d in bundled['archives'].values() for a,r in d['assets'].items()}
    assets = {a for d in release['archives'].values() for a in d['assets']}
    if not baseline.keys() <= assets:
        raise ValueError('Release is missing artwork required by the installed catalog')
    old = snapshot(root)
    new = {'version':release['version'], 'bundled_version':bundled['version'], 'archives':{}, 'files':{}}
    extracted = fetched = 0
    with tempfile.TemporaryDirectory(dir=control(root,'sync.lock').parent) as tmp:
        for filename, desc in release['archives'].items():
            digest = desc['sha256']
            packaged_path = bundle/'artwork-groups'/filename
            packaged = (bundled['archives'].get(filename, {}).get('sha256') == digest
                        and packaged_path.is_file())
            changed = old.get('archives', {}).get(filename) != digest
            pending = {}
            for asset,row in desc['assets'].items():
                prior = old.get('files', {}).get(asset, {})
                # Most subsequent passes can verify the already active file in one lookup.
                candidates = [prior['file']] if prior.get('sha256') == row['sha256'] else []
                entry = {'sha256':row['sha256']}
                if 'legacy' in row:
                    rel = 'artwork/' + row['legacy']
                    legacy = safe_file(root, rel)
                    if legacy.is_file():
                        checksum = file_sha(legacy)
                        if checksum in (row['sha256'],baseline.get(asset,{}).get('sha256'),prior.get('legacy_sha')):
                            entry.update(legacy_stamp=list(fingerprint(legacy)), legacy_sha=checksum)
                        elif not valid_custom_image(legacy):
                            # Serve the repaired managed image while retaining the old file for recovery.
                            entry['legacy_stamp'] = list(fingerprint(legacy))
                        if checksum == row['sha256']:
                            candidates.append(rel)
                else:
                    candidates.append('spreadsheet-artwork/'+asset[:2]+'/'+asset+'.png')
                    candidates.append('spreadsheet-artwork/'+row['path'].removeprefix('spreadsheet/'))
                    if asset in sheet.get('paths', {}):
                        candidates.append('spreadsheet-artwork/'+sheet['paths'][asset])
                obj = STATE+'/objects/'+row['sha256']+'/'+row['path'].split('/')[-1]
                candidates.append(obj)
                for candidate in dict.fromkeys(candidates):
                    file = safe_file(root, candidate)
                    if file.is_file() and file.stat().st_size == row['size'] and file_sha(file) == row['sha256']:
                        entry['file'] = candidate
                        break
                else:
                    entry['file'] = obj
                    pending[asset] = row
                new['files'][asset] = entry
            new['archives'][filename] = digest
            if not pending:
                # Every image has already been verified by size and checksum.
                # No ZIP is required merely to activate an existing valid cache.
                continue
            if packaged:
                archive = bundle/'artwork-groups'/filename
                check_zip(archive, desc)
            else:
                archive = control(root, 'archives/'+digest+'.zip')
                if archive.is_file() and file_sha(archive) == digest:
                    check_zip(archive, desc)
                elif remote:
                    download = Path(tmp)/'download.zip'
                    with download.open('wb') as out:
                        get_remote(archive_url(remote, filename), desc['size'], out)
                        out.flush()
                        os.fsync(out.fileno())
                    check_zip(download, desc)
                    ensure_directory(archive.parent)
                    download.replace(archive)
                    flush_directory(archive.parent)
                    fetched += 1
                else:
                    raise ValueError('Verified archive unavailable offline: '+filename)
            with ZipFile(archive) as source:
                for asset,row in pending.items():
                    target = safe_file(root,new['files'][asset]['file'])
                    if target.is_file() and file_sha(target) == row['sha256']:
                        continue
                    data = image_bytes(source,row)
                    atomic_write(target,data)
                    extracted += 1
        saved_manifest = control(root,'releases/'+release['version']+'.json')
        if not saved_manifest.is_file() or old.get('version') != release['version']:
            atomic_write(saved_manifest, canonical(release))
        if old != new:
            atomic_write(control(root,'active.json'), canonical(new))
    counts = dict(total=len(assets),cached=len(assets),failed=0,state='complete',updated_at=int(time.time()))
    atomic_write(safe_file(root,'artwork-status.json'),canonical(counts))
    atomic_write(safe_file(root,'artwork-integrity.json'),canonical(dict(total=len(assets),
                 valid=len(assets),missing=0,invalid=0,updated_at=counts['updated_at'])))
    return extracted, fetched


def run(root, bundle, online):
    root.mkdir(parents=True, exist_ok=True)
    with sync_lock(root):
        local = local_manifest(bundle)
        current = snapshot(root)
        if current.get('bundled_version') != local['version']:
            print('Packaged artwork (extracted, fetched):', apply_release(root,bundle,local,release_base(local) if online else None), flush=True)
        elif not online:
            saved = control(root,'releases/'+current['version']+'.json')
            active = parse_manifest(saved.read_bytes()) if saved.is_file() else local
            print('Offline artwork (extracted, fetched):', apply_release(root,bundle,active), flush=True)
        if online:
            release, base = remote_release()
            print('GitHub artwork (extracted, fetched):', apply_release(root,bundle,release,base), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir', type=Path, default=Path(os.getenv('DATA_DIR','/data')))
    parser.add_argument('--offline', action='store_true', help='Install or repair the packaged release')
    parser.add_argument('--watch', action='store_true', help='Check GitHub periodically and retry failures')
    args = parser.parse_args()
    delay = 30
    while True:
        try:
            run(args.data_dir, BUNDLE, not args.offline)
        except (OSError, HTTPException, URLError, ValueError, KeyError, TypeError, BadZipFile) as exc:
            print('Artwork synchronization failed:', exc, flush=True)
            try:
                count = len(snapshot(args.data_dir).get('files', {}))
                state = 'update failed; retry pending' if args.watch else 'update failed'
                report = dict(total=count,cached=count,failed=1,state=state,updated_at=int(time.time()))
                atomic_write(safe_file(args.data_dir, 'artwork-status.json'), canonical(report))
            except (OSError, ValueError) as status_error:
                print('Could not write artwork status:', status_error, flush=True)
            if not args.watch:
                return 1
            time.sleep(delay)
            delay = min(delay*2,3600)
        else:
            if not args.watch:
                return 0
            delay = 30
            time.sleep(6*3600)


if __name__ == '__main__':
    raise SystemExit(main())

