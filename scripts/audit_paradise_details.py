"""Compare or regenerate the complete Paradise Planning detail projection."""
import argparse
import hashlib
import json
from pathlib import Path

from app import paradise
from scripts.import_spreadsheet import read_workbook


def extract(workbook):
    if hashlib.sha256(Path(workbook).read_bytes()).hexdigest()!=paradise.WORKBOOK_SHA256:
        raise ValueError('Workbook fingerprint differs; explicit source reconciliation required')
    source=next(rows for name,rows in read_workbook(workbook) if name=='Paradise Planning')
    rows=sorted([r[col] for col in paradise.DETAIL_COLUMNS] for r in source if r.get('Name'))
    digest=hashlib.sha256(json.dumps(rows,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
    if len(rows)!=413 or digest!=paradise.DETAILS_SHA256:
        raise ValueError('Paradise Planning details differ from pinned source')
    return dict(workbook_sha256=paradise.WORKBOOK_SHA256,sheet='Paradise Planning',
                columns=paradise.DETAIL_COLUMNS,rows=rows)


def compare(workbook,bundle=paradise.BUNDLE):
    if extract(workbook)['rows']!=paradise.detail_rows(bundle):
        raise ValueError('Bundled Paradise Planning details differ from workbook')
    return True


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workbook',type=Path)
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    if args.output:
        args.output.write_text(json.dumps(extract(args.workbook),ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    else:
        compare(args.workbook)
    print('Verified 413 Paradise Planning request detail rows.')
