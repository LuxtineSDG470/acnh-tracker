"""Integrate only the 84 source-matched full-card PNGs from the pinned capture artifact."""
import argparse
import hashlib
import io
import json
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from PIL import Image
from app.seed import IMAGE_PACK, inspect_bundled_data
from scripts.prepare_miles_artwork import checked_card, art_key, match_source_cards
from scripts.package_artwork_groups import update

ARTIFACT = 16179688486
CAPTURE_COMMIT = 'e31414ee0645cf490a3539b4054c31ed2d75ceed'
CAPTURE_RUN = 48089442598


def read_capture_diagnostics(path):
    """Accept exactly the known literal newline suffix from the pinned capture.
    
    All other malformed JSON remains an error. Source and stamp identity
    checks in integrate() still apply to the decoded document.
    """
    raw = path.read_text(encoding='utf-8')
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        trimmed = raw.rstrip()
        if not trimmed.endswith(r'\n'):
            raise
        return json.loads(trimmed[:-2])


def integrate(bundle, prepared):
    current = json.loads((bundle/'catalog.json').read_text())
    candidate = json.loads((prepared/'catalog.json').read_text())
    report = json.loads((prepared/'miles-artwork-audit.json').read_text())
    ref = json.loads((bundle/'miles-postcard-source.json').read_text())
    diagnostics = read_capture_diagnostics(prepared/'miles-source-diagnostics.json')
    expected = {row['name'] for row in ref['reference_cards']}
    names = {row['name']: row for row in current['items'] if row['category']=='miles'}
    old = {(c,n):p for c,n,p in current['image_mappings']}
    new = {(c,n):p for c,n,p in candidate['image_mappings']}
    assert len(old)==len(current['image_mappings']) and len(new)==len(candidate['image_mappings'])
    assert {k:v for k,v in current.items() if k!='image_mappings'} == {k:v for k,v in candidate.items() if k!='image_mappings'}, 'Catalog identities or metadata changed'
    assert all(new.get(k)==v for k,v in old.items()), 'Existing mapping changed'
    assert len(expected)==84 and set(names)==expected|set(ref['remaining'])
    assert set(new)-set(old)=={('miles',name) for name in expected if ('miles',name) not in old}
    assert set(report['matches'])==set(names) and report['completed_cards']==84
    assert set(report['missing_full_postcards'])==set(ref['remaining'])
    assert diagnostics['reference']==ref and set(match_source_cards(diagnostics,ref))=={art_key(n) for n in expected}
    assert {n for n,m in report['matches'].items() if m['kind']=='completed_card'}==expected
    assert all(new['miles',name]==m['path'] for name,m in report['matches'].items())
    hashes=set()
    with tempfile.TemporaryDirectory() as tmp:
        pack=Path(tmp)/'postcards.zip'
        with ZipFile(prepared/IMAGE_PACK) as source, ZipFile(pack,'w',ZIP_DEFLATED) as target:
            assert len(source.namelist())==len(set(source.namelist()))
            for name in sorted(expected):
                match=report['matches'][name]
                path=f'miles/{names[name]["position"]:03d}-completed_card.png'
                assert match['path']==path and match['source']==ref['source']
                info=source.getinfo(path)
                assert 0 < info.file_size <= 2_000_000
                data=source.read(info)
                checked_card(data)
                with Image.open(io.BytesIO(data)) as im:
                    assert im.format=='PNG' and im.width>=140 and im.height>=100
                    assert 1.2 < im.width/im.height < 2.5, name
                digest=hashlib.sha256(data).hexdigest()
                assert digest not in hashes, 'Duplicate full card: '+name
                hashes.add(digest)
                target.writestr(path,data)
        (bundle/'catalog.json').write_text(json.dumps(candidate,ensure_ascii=False,indent=2)+'\n')
        update(bundle,pack,None)
    report['capture_artifact']=ARTIFACT
    report['capture_commit']=CAPTURE_COMMIT
    report['verification']='Automated source identity, complete stamp count, full-card dimensions, distinct image hashes, archive integrity; no manual visual review.'
    (bundle/'miles-artwork-audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    inspect_bundled_data(bundle)
    print('Integrated 84 distinct full postcards; 15 remaining.')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('prepared',type=Path)
    args=parser.parse_args()
    integrate(ROOT/'bundle',args.prepared)
