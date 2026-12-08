"""Compare separately labeled published icons to checksum-verified review images.

Read-only maintainer diagnostic. A shared upstream source is not independent
game extraction. Never changes the ledger, catalog, or application data.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import io
import json
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

REFERENCE = Path(__file__).with_name('artwork_icon_references.json')


def pixel_digest(image):
    """RGBA pixel digest, ignoring invisible RGB values under zero alpha."""
    from PIL import Image
    rgba = image.convert('RGBA')
    clear = Image.new('RGBA', rgba.size)
    clear.alpha_composite(rgba)
    return hashlib.sha256(clear.width.to_bytes(4,'big') +
                          clear.height.to_bytes(4,'big') + clear.tobytes()).hexdigest()


def classify(genuine, counterfeit, ref_genuine, ref_counterfeit):
    if genuine == counterfeit or ref_genuine == ref_counterfeit:
        return 'ambiguous_identical'
    if genuine == ref_genuine and counterfeit == ref_counterfeit:
        return 'exact_expected'
    if genuine == ref_counterfeit and counterfeit == ref_genuine:
        return 'exact_reversed'
    return 'not_exact'


def fetch_reference(url):
    from PIL import Image
    parsed = urlsplit(url)
    if parsed.scheme != 'https' or parsed.netloc != 'dodo.ac' or not parsed.path.startswith('/np/images/'):
        raise ValueError('Unexpected reference URL')
    req = Request(url, headers={'User-Agent':'ACNH-Tracker/1.0 maintainer artwork review'})
    with urlopen(req, timeout=10) as response:
        final = urlsplit(response.geturl())
        if final.scheme != 'https' or final.netloc != 'dodo.ac':
            raise ValueError('Unexpected reference redirect')
        raw = response.read(1024*1024+1)
    if len(raw)>1024*1024:
        raise ValueError('Reference too large')
    with Image.open(io.BytesIO(raw)) as im:
        if im.format != 'PNG' or im.size != (128,128):
            raise ValueError('Unexpected reference format or dimensions')
        return {'sha256':hashlib.sha256(raw).hexdigest(),'pixel_sha256':pixel_digest(im),
                'dimensions':list(im.size)}


def compare_references(report, preview_root, references, fetch=fetch_reference):
    from PIL import Image
    from scripts.artwork_authenticity_review import pair_signature
    lookup = {(p['name'],p['style']):(i,p) for i,p in enumerate(report['authenticity_pairs'],1)}
    def compare(ref):
        result = dict(name=ref['name'],style=ref['style'],signature=ref['signature'],
                      reference_pages=ref['pages'],reference_urls=[ref['genuine'],ref['counterfeit']])
        try:
            i,pair=lookup[(ref['name'],ref['style'])]
            if pair_signature(pair)!=ref['signature'] or len(pair['genuine'])!=1 or len(pair['counterfeit'])!=1:
                result['status']='changed_pair'
                return result
            # The existing generator writes these decoded images from verified ZIPs.
            prefix=f'authenticity-{i:03}-1-1'
            digests=[]
            for side in ('genuine','counterfeit'):
                with Image.open(preview_root/'focused'/f'{prefix}-{side}.png') as im:
                    digests.append(pixel_digest(im))
            result['local_pixel_sha256']=digests
            g,f=fetch(ref['genuine']),fetch(ref['counterfeit'])
            result['reference_genuine'],result['reference_counterfeit']=g,f
            result['status']=classify(*digests,g['pixel_sha256'],f['pixel_sha256'])
        except Exception as exc:
            result['status']='unavailable'
            result['error']=f'{type(exc).__name__}: {exc}'
        return result
    with ThreadPoolExecutor(max_workers=4) as pool:
        return list(pool.map(compare,references))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report',type=Path,required=True)
    parser.add_argument('--previews',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    report=json.loads(args.report.read_text(encoding='utf-8'))
    refs=json.loads(REFERENCE.read_text(encoding='utf-8'))
    # Confirmed reviews do not normally have native exports; skip those rather
    # than treating the absent export as a network failure.
    pending={(p['name'],p['style']) for p in report['authenticity_pairs']
             if p['visual_review']['status']!='confirmed'}
    results=compare_references(report,args.previews,[r for r in refs['records']
                            if (r['name'],r['style']) in pending])
    from collections import Counter
    summary=dict(Counter(r['status'] for r in results))
    args.output.write_text(json.dumps(dict(schema=1,release_version=report['release_version'],
        provenance=refs['provenance'],summary=summary,results=results),indent=2)+'\n',encoding='utf-8')
    print('Published icon corroboration (diagnostic only):',summary)


if __name__=='__main__':
    main()
