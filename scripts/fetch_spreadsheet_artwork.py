#!/usr/bin/env python3
"""Maintainer-only retrieval of source-workbook images for archive preparation."""
import argparse, concurrent.futures, hashlib, io, json, os, sys, tempfile, time, urllib.request
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.artwork_paths import existing_png

HOSTS={'acnhcdn.com','www.acnhcdn.com','nh-cdn.catalogue.ac'}
MAX=16*1024*1024
class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urlsplit(newurl).hostname not in HOSTS or urlsplit(newurl).scheme!='https': raise ValueError('Unapproved redirect')
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def fetch(root,asset,url):
    from PIL import Image
    if hashlib.sha256(url.encode()).hexdigest()!=asset or urlsplit(url).hostname not in HOSTS or urlsplit(url).scheme not in ('https','http'): raise ValueError('Invalid asset reference')
    target=root/asset[:2]/(asset+'.png')
    if target.is_file(): return 'cached'
    if url.startswith('http://'): url='https://'+url[7:]
    opener=urllib.request.build_opener(SafeRedirect())
    with opener.open(urllib.request.Request(url,headers={'User-Agent':'ACNH-Tracker/1.0 artwork cache'}),timeout=20) as response:
        raw=response.read(MAX+1)
    if len(raw)>MAX: raise ValueError('Image too large')
    with Image.open(io.BytesIO(raw)) as im:
        if im.width*im.height>16_000_000: raise ValueError('Image dimensions too large')
        im.load(); target.parent.mkdir(parents=True,exist_ok=True)
        fd,tmp=tempfile.mkstemp(dir=target.parent); os.close(fd)
        try:
            im.convert('RGBA').save(tmp,format='PNG',optimize=True); os.replace(tmp,target)
        finally:
            if os.path.exists(tmp): os.unlink(tmp)
    return 'downloaded'

def write_status(data_dir, total, cached, failed, state):
    """Atomic status file; no database writes or web-request scans."""
    payload = dict(total=total, cached=cached, failed=failed, state=state,
                   updated_at=int(time.time()))
    fd, tmp = tempfile.mkstemp(prefix='.artwork-status-', dir=data_dir)
    try:
        with os.fdopen(fd,'w') as out:
            json.dump(payload,out)
        os.replace(tmp, data_dir/'artwork-status.json')
    finally:
        if os.path.exists(tmp): os.unlink(tmp)


def verify_cache(data_dir, index):
    """Decode every indexed PNG; never mutate or remove any artwork."""
    from PIL import Image
    root = data_dir/'spreadsheet-artwork'
    missing, invalid = [], []
    valid = 0
    for asset in index['urls']:
        path = existing_png(root, asset, index)
        if path is None:
            missing.append(asset)
            continue
        try:
            with Image.open(path) as im:
                if im.format != 'PNG' or im.width*im.height > 16_000_000:
                    raise ValueError('Invalid image format or dimensions')
                im.verify()
            with Image.open(path) as im:
                im.load()
            valid += 1
        except (OSError,ValueError,SyntaxError,Image.DecompressionBombError):
            invalid.append(asset)
    report = dict(total=len(index['urls']),valid=valid,missing=len(missing),
                  invalid=len(invalid),missing_ids=missing,invalid_ids=invalid,
                  updated_at=int(time.time()))
    fd,tmp=tempfile.mkstemp(prefix='.artwork-verify-',dir=data_dir)
    try:
        with os.fdopen(fd,'w') as out:
            json.dump(report,out)
        os.replace(tmp,data_dir/'artwork-integrity.json')
    finally:
        if os.path.exists(tmp): os.unlink(tmp)
    print(f"Verified {valid}; missing {len(missing)}; invalid {len(invalid)}.",flush=True)
    return int(bool(missing or invalid))


def run_pass(args, index):
    data_dir = Path(args.data_dir)
    root = data_dir/'spreadsheet-artwork'
    cats = args.category or list(index['items'])
    ids = (list(index['urls']) if args.all else
           list(dict.fromkeys(e['asset'] for cat in cats
                             for entries in index['items'].get(cat,{}).values()
                             for e in entries)))
    pending = [i for i in ids if existing_png(root, i, index) is None]
    cached = len(ids)-len(pending)
    pending = pending[:args.limit] if args.limit else pending
    full = args.all and not args.limit
    def report(done, errors, state):
        if full: write_status(data_dir,len(ids),cached+done,errors,state)
    print(f'{len(ids)} selected; {cached} cached; {len(pending)} queued',flush=True)
    done = errors = consecutive = 0
    report(0,0,'downloading' if pending else 'complete')
    workers = max(1,min(args.workers,8))
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        for start in range(0,len(pending),workers):
            batch = pending[start:start+workers]
            for future in concurrent.futures.as_completed(
                    {pool.submit(fetch,root,i,index['urls'][i]):i for i in batch}):
                try:
                    future.result()
                    done += 1
                    consecutive = 0
                except Exception as exc:
                    errors += 1
                    consecutive += 1
                    print(f'Image failed: {exc}',flush=True)
            if (start+len(batch)) % 100 < len(batch):
                print(f'{done} saved; {errors} failed',flush=True)
                report(done,errors,'downloading')
            if consecutive >= 9:
                print('Repeated failures; stopping this pass.',flush=True)
                break
    report(done,errors,'complete' if cached+done==len(ids) else 'retry pending')
    print(f'Saved {done}; failed {errors}.',flush=True)
    return int(errors>0)


def main():
    import fcntl
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--data-dir',default=os.getenv('DATA_DIR','/data'))
    p.add_argument('--manifest',type=Path,default=Path(__file__).resolve().parents[1]/'bundle/spreadsheet-artwork.json')
    p.add_argument('--category',action='append')
    p.add_argument('--all',action='store_true',help='Include every indexed workbook image')
    p.add_argument('--workers',type=int,default=3)
    p.add_argument('--limit',type=int)
    p.add_argument('--watch',action='store_true',help='Retry missing assets with backoff')
    p.add_argument('--verify',action='store_true',help='Read-only integrity check of all indexed files')
    args=p.parse_args()
    if args.verify and (args.watch or args.category or args.limit):
        p.error('--verify checks the full cache and cannot be combined with watch, category or limit')
    if args.watch:
        if args.category or args.limit: p.error('--watch requires a full cache')
        args.all=True
    index=json.loads(args.manifest.read_text(encoding='utf-8'))
    data_dir=Path(args.data_dir)
    data_dir.mkdir(parents=True,exist_ok=True)
    delay=30
    while True:
        # Manual commands and the automatic worker share one cross-process lock.
        with (data_dir/'.artwork-download.lock').open('a') as lock:
            try:
                fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:
                if not args.watch:
                    print('Artwork downloader is already running.',flush=True)
                    return 0
                result=1
            else:
                try:
                    result=verify_cache(data_dir,index) if args.verify else run_pass(args,index)
                except OSError as exc:
                    print(f'Artwork cache error: {exc}',flush=True)
                    result=1
        if not args.watch: return result
        # Once complete, stop. The next image/container update runs a new pass.
        if result == 0: return 0
        time.sleep(delay)
        delay=min(delay*2,3600)

if __name__=='__main__': raise SystemExit(main())
