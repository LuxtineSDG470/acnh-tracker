"""Trace unassigned artwork to exact source rows without creating collectibles."""
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
from urllib.parse import urlsplit

from scripts.audit_version3 import WORKBOOK_SHA256
from scripts.audit_plant_misc_artwork import audit_plant_misc
from scripts.audit_character_construction import audit_character_construction

REFERENCE_RELEASE = 'c33fbd01b072b7aeb437074c1d8a66aa000b0d1bfff53c9711e97c2ec3ba5cf7'
REFERENCE_INVENTORY = 'aa225f4c69b60ab88e3026f843a54b161bddb38bc8e9f38887ead334482f61f7'
REFERENCE_LINEAGE = '1244025ec63695a7364defd3c74155ec4bcdaf68fcab2613a90006c4a1bf5830'
REFERENCE_SHEETS = {'Villagers':1251,'Special NPCs':131,'Construction':418,'Plants':279,'Other':511}
REFERENCE_OTHER_TAGS = {'Etc':243,'Plants':222,'Unnecessary':37,'FossilUnknown':2,
                        'FieldWeedLight':2,'HaniwaPiece':2,'FieldVine':2,'Etc / Unnecessary':1}


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,
                                     separators=(',',':')).encode()).hexdigest()


def inventory_rows(report):
    rows=sorted([dict(asset=r['asset'],source_url=r.get('source_url'),
                      legacy=r.get('legacy'),path=r['path'])
                 for r in report['unassigned_assets']],key=lambda r:r['asset'])
    if len({r['asset'] for r in rows})!=len(rows):
        raise ValueError('Duplicate unassigned asset')
    return rows


def trace_rows(sheets, inventory):
    from scripts.import_spreadsheet import IMAGE, HOSTS
    by_url={}
    for row in inventory:
        url=row['source_url']
        if url:
            if url in by_url or hashlib.sha256(url.encode()).hexdigest()!=row['asset']:
                raise ValueError('Invalid unassigned source URL identity')
            by_url[url]=row['asset']
    refs=defaultdict(set)
    all_urls=set()
    for sheet, rows in sheets:
        for row in rows:
            for col,value in row.items():
                match=IMAGE.search(value or '')
                if not match:
                    continue
                url=match.group(1)
                parsed=urlsplit(url)
                if parsed.scheme not in ('http','https') or parsed.hostname not in HOSTS:
                    continue
                all_urls.add(url)
                if url not in by_url:
                    continue
                identity,name=row.get('Unique Entry ID'),row.get('Name')
                if not identity or not name:
                    raise ValueError('Unassigned artwork has no named source identity: '+url)
                refs[url].add((sheet,identity,name,col,row.get('Tag') or ''))
    records=[dict(asset=by_url[url],source_url=url,references=[list(r) for r in sorted(rs)])
             for url,rs in sorted(refs.items(),key=lambda item:by_url[item[0]])]
    by_sheet=Counter()
    other_tags=Counter()
    for row in records:
        rs=row['references']
        for sheet in {r[0] for r in rs}:
            by_sheet[sheet]+=1
        if any(r[0]=='Other' for r in rs):
            other_tags[' / '.join(sorted({r[4] for r in rs if r[0]=='Other'}))]+=1
    return dict(source_url_count=len(all_urls),traced_assets=len(records),
                source_references=sum(len(r['references']) for r in records),
                missing_source_assets=sorted(by_url[url] for url in by_url.keys()-refs.keys()),
                sheet_asset_counts=dict(sorted(by_sheet.items())),
                other_tag_asset_counts=dict(sorted(other_tags.items())),
                lineage_sha256=digest(records),records=records)


def audit_unassigned(report, overlay, workbook=None):
    inventory=inventory_rows(report)
    signature=digest(inventory)
    known=report['release_version']==REFERENCE_RELEASE and overlay.get('workbook_sha256')==WORKBOOK_SHA256
    if known and signature!=REFERENCE_INVENTORY:
        raise ValueError('Unassigned inventory differs from reviewed release')
    spreadsheet=sum(bool(r['source_url']) for r in inventory)
    legacy=sum(bool(r['legacy']) for r in inventory)
    if spreadsheet+legacy!=len(inventory) or any(r['source_url'] and r['legacy'] for r in inventory):
        raise ValueError('Unassigned artwork origin is ambiguous')
    result=dict(inventory_sha256=signature,spreadsheet_assets=spreadsheet,legacy_assets=legacy,
                workbook_reopened=False,reference_inventory_matches=known,
                source_lineage_complete=False,semantic_mapping_complete=False,
                reference_lineage_sha256=REFERENCE_LINEAGE if known else None,
                reference_sheet_asset_counts=REFERENCE_SHEETS if known else {},
                reference_other_tag_asset_counts=REFERENCE_OTHER_TAGS if known else {},
                legacy_review_pending=legacy,automatic_mappings=0,automatic_deletions=0)
    if workbook is None:
        result['plant_misc_artwork']=audit_plant_misc(overlay,known)
        result['character_construction']=audit_character_construction(overlay,known)
        return dict(result,status='reference_inventory_only' if known else 'source_required')
    from scripts.import_spreadsheet import read_workbook
    if hashlib.sha256(Path(workbook).read_bytes()).hexdigest()!=overlay.get('workbook_sha256'):
        raise ValueError('Workbook does not match catalog fingerprint')
    sheets=list(read_workbook(workbook))
    traced=trace_rows(sheets,inventory)
    if known and (traced['lineage_sha256']!=REFERENCE_LINEAGE or traced['source_url_count']!=35102
                  or traced['traced_assets']!=2590 or traced['source_references']!=2807
                  or traced['sheet_asset_counts']!=REFERENCE_SHEETS
                  or traced['other_tag_asset_counts']!=REFERENCE_OTHER_TAGS
                  or traced['missing_source_assets']):
        raise ValueError('Unassigned workbook lineage differs from original source review')
    result.update(traced)
    result['plant_misc_artwork']=audit_plant_misc(overlay,known,traced)
    result['character_construction']=audit_character_construction(overlay,known,traced,sheets)
    result.update(workbook_reopened=True,status='source_traced',
                  source_lineage_complete=not traced['missing_source_assets'])
    return result
