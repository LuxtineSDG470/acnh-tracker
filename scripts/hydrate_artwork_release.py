#!/usr/bin/env python3
"""Hydrate verified artwork ZIPs from the release for tests or maintainers."""
import argparse
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.artwork_archives import check_zip, local_manifest
from app.artwork_sync import archive_url, get_remote, release_base


def hydrate(bundle, cache=None):
    release = local_manifest(bundle)
    for filename, desc in release['archives'].items():
        target = (cache/(desc['sha256']+'.zip') if cache else bundle/'artwork-groups'/filename)
        if target.is_file():
            check_zip(target, desc)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=target.parent) as directory:
            stage = Path(directory)/'archive.zip'
            source = bundle/'artwork-groups'/filename
            if cache and source.is_file():
                shutil.copyfile(source,stage)
            else:
                with stage.open('wb') as output:
                    get_remote(archive_url(release_base(release),filename),desc['size'],output)
            check_zip(stage,desc)
            stage.replace(target)
    print(f"Verified {len(release['archives'])} release archives.",flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bundle',type=Path,default=ROOT/'bundle')
    parser.add_argument('--cache',type=Path,help='Preload the persistent .artwork-library/archives directory')
    args = parser.parse_args()
    hydrate(args.bundle,args.cache)
