#!/usr/bin/env python3
"""Resumable offline artwork cache. Run explicitly, never during web requests."""
import argparse, concurrent.futures, hashlib, io, json, os, tempfile, urllib.request
from pathlib import Path
from urllib.parse import urlsplit
from PIL import Image

HOSTS={'acnhcdn.com','www.acnhcdn.com','nh-cdn.catalogue.ac'}
MAX=16*1024*1024
class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urlsplit(newurl).hostname not in HOSTS or urlsplit(newurl).scheme!='https': raise ValueError('Unapproved redirect')
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def fetch(root,asset,url):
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

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--data-dir',default=os.getenv('DATA_DIR','/data')); p.add_argument('--manifest',type=Path,default=Path(__file__).resolve().parents[1]/'bundle/spreadsheet-artwork.json'); p.add_argument('--category',action='append'); p.add_argument('--all',action='store_true',help='Include every indexed workbook image, even unused categories'); p.add_argument('--workers',type=int,default=3); p.add_argument('--limit',type=int); a=p.parse_args()
    index=json.loads(a.manifest.read_text()); cats=a.category or list(index['items']); ids=list(dict.fromkeys(e['asset'] for cat in cats for entries in index['items'].get(cat,{}).values() for e in entries))
    if a.all: ids=list(index['urls'])
    root=Path(a.data_dir)/'spreadsheet-artwork'; pending=[i for i in ids if not (root/i[:2]/(i+'.png')).is_file()]; pending=pending[:a.limit] if a.limit else pending
    print(f'{len(ids)} selected; {len(ids)-sum(not (root/i[:2]/(i+".png")).is_file() for i in ids)} cached; {len(pending)} queued',flush=True)
    errors=0; done=0; consecutive=0
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1,min(a.workers,8))) as pool:
        # Batches prevent a network outage from queuing tens of thousands of requests.
        for start in range(0,len(pending),max(1,min(a.workers,8))):
            batch=pending[start:start+max(1,min(a.workers,8))]
            for future in concurrent.futures.as_completed({pool.submit(fetch,root,i,index['urls'][i]):i for i in batch}):
                try: future.result(); done+=1; consecutive=0
                except Exception as exc:
                    errors+=1; consecutive+=1; print(f'Image failed: {exc}',flush=True)
            if (start+len(batch))%100 < len(batch): print(f'{done} saved; {errors} failed',flush=True)
            if consecutive>=9: print('Repeated failures; stopping. Rerun to resume.',flush=True); break
    print(f'Saved {done}; failed {errors}.',flush=True); return int(errors>0)
if __name__=='__main__': raise SystemExit(main())
