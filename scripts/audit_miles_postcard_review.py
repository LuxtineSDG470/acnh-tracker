"""Audit screenshot references for the remaining Nook Miles postcards.

References are not importable images and never represent account progress.
"""
import json
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]


def audit(bundle):
    source=json.loads((bundle/'miles-postcard-source.json').read_text())
    report=json.loads((bundle/'miles-artwork-audit.json').read_text())
    ledger=json.loads((bundle/'miles-postcard-review.json').read_text())
    overlay=json.loads((bundle/'spreadsheet-catalog.json').read_text())
    rows={r['name']:r['metadata'] for r in overlay['records'] if r['category']=='miles'}
    entries=ledger['records']
    names=[r['name'] for r in entries]
    urls=[r['url'] for r in entries]
    if (ledger['schema']!=1 or ledger['source']!='https://nookmiles.carrd.co/'
            or len(set(names))!=len(names) or set(names)!=set(source['remaining'])
            or len(set(urls))!=len(urls)):
        raise ValueError('Postcard screenshot reference inventory mismatch')
    missing=set(report['missing_full_postcards'])
    reviewed=[]
    for row in entries:
        name=row['name']
        url=urlsplit(row['url'])
        slots=row['observed_stamp_slots']
        filled=row['observed_filled_stamps']
        if (url.scheme!='https' or url.netloc!='nookmiles.carrd.co'
                or not url.path.startswith('/assets/images/')
                or type(slots) is not int or type(filled) is not int
                or not 0<=filled<=slots or slots!=len(rows[name]['achievement_tiers'])
                or row['observed_complete']!=(filled==slots)
                or row['has_player_balance'] is not True
                or row['has_player_dates']!=(filled>0)
                or row['disposition']!='reference_only'):
            raise ValueError('Invalid postcard screenshot review: '+name)
        reviewed.append(dict(row,source_id=rows[name]['spreadsheet_id'],
                             still_missing=name in missing))
    return dict(reference_count=len(reviewed),
                all_stamps_visible=sum(r['observed_complete'] for r in reviewed),
                incomplete=sum(not r['observed_complete'] for r in reviewed),
                missing_reviewed=sum(r['still_missing'] for r in reviewed),
                reuse_permission_verified=ledger['reuse_permission_verified'],
                published_full_cards=report['completed_cards'],
                missing_full_cards=len(missing),
                automatically_approved=0,records=reviewed)


if __name__=='__main__':
    print(json.dumps(audit(ROOT/'bundle'),ensure_ascii=False,indent=2))
