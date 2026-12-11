"""Project individual workbook rows into hexadecimal entities, never new ownership keys.

The workbook is a private maintainer input. Without it, validate only retained
source-to-collectible links; do not claim that aggregated metadata is row data.
"""
from calendar import month_abbr
from collections import Counter
import hashlib
import json
from pathlib import Path

from app import entity_schema as schema, entity_codec as codec
from app.events import INFO
from scripts.audit_current_coverage import optional_index
from scripts.audit_source_coverage import SOURCE_ROWS, SOURCE_SHEETS
from scripts.audit_version3 import WORKBOOK_SHA256
from scripts.import_spreadsheet import read_workbook, workbook_details, good

SOURCE_INVENTORY_SHA256 = 'a4919b2de448d7710964b49d47b3ea1bc9807a221199713af151269e807dde07'

RECIPE_TYPES = {
    'Equipment':'equipment','Rugs':'wallpaperFlooringRug','Housewares':'houseware',
    'Savory':'savory','Sweet':'sweet','Wallpaper':'wallpaperFlooringRug',
    'Miscellaneous':'misc','Tools':'tool','Floors':'wallpaperFlooringRug',
    'Other':'other','Wall-mounted':'wallMounted','Ceiling Decor':'Ceiling Decor',
}


def digest(rows):
    return hashlib.sha256(json.dumps(sorted(rows),ensure_ascii=False,
                                     separators=(',',':')).encode()).hexdigest()


def source_links(overlay,optional,current):
    """Join verified source identities, not display names or hexadecimal codes."""
    links={}
    for item in overlay['records']:
        meta=item['metadata']
        for identity in meta['workbook_fields']['Unique Entry ID']:
            if not identity or identity in links:
                raise ValueError('Duplicate retained source identity: '+str(identity))
            links[identity]=(meta['official_name'],'baseline_collection',
                             (item['category'],item['name']),None)
    optional_ids,_=optional_index(optional,set(links))
    if current['workbook_reopened']:
        for row in current['rows']:
            identity=row['source_id']
            if not identity or identity in links:
                raise ValueError('Duplicate reconciled source identity: '+str(identity))
            target=tuple(row['current_target']) if row['current_target'] else None
            links[identity]=(row['name'],row['current_disposition'],target,row['sheet'])
        for identity,(category,key,name) in optional_ids.items():
            if links.get(identity,())[:3]!=(name,'optional_collection',(category,key)):
                raise ValueError('Optional source link mismatch: '+identity)
        if len(links)!=SOURCE_ROWS:
            raise ValueError('Incomplete reopened workbook identity map')
    else:
        for identity,(category,key,name) in optional_ids.items():
            links[identity]=(name,'optional_collection',(category,key),None)
    return links


def source_category(sheet,row,disposition,target):
    category=schema.WORKBOOK_SHEETS[sheet]
    if sheet=='Construction':
        kind=row.get('Category')
        if kind in ('Mailbox','Roof','Door','Siding'):
            category='house_exteriors'
        elif kind not in ('Bridge','Incline'):
            raise ValueError('Unknown construction category: '+str(kind))
    elif sheet=='Other':
        if target and target[0] in ('garden','materials','supplies'):
            category=target[0]
        elif disposition=='generic_pumpkin_stage':
            category='garden'
    if target and target[0] not in (category,'calendar'):
        raise ValueError('Workbook classification/target mismatch: '+str(target))
    return category


def source_metadata(category,sheet,row,target,optional):
    """Project only this row's supported facts; no aggregate variant guesses."""
    meta={'workbook_fields':workbook_details([row])}
    if category in ('furniture','clothing'):
        meta['kind']=sheet
    elif category in ('construction','house_exteriors'):
        meta['kind']=row.get('Category')
    elif category=='villagers':
        meta['kind']=row.get('Species')
    elif category=='diy':
        meta['type']=RECIPE_TYPES.get(row.get('Category'))
        meta['recipes_to_unlock']=row.get('Recipes to Unlock')
    elif category in ('materials','supplies'):
        # Optional ledgers have already verified the exact source ID/name.
        if target:
            meta['kind']=optional[category][target[1]]['kind']
        meta.update(material_stack=row.get('Stack Size'),material_sell=row.get('Sell'),
                    exchange_price=row.get('Exchange Price'))
    elif category=='calendar_event' and target:
        meta['group']=INFO[target[1]]['group']
    if category in schema.CRITTERS:
        meta.update(location=row.get('Where/How'),size=row.get('Shadow'),
                    weather=row.get('Weather'),movement=row.get('Movement Speed'),
                    catches=row.get('Total Catches to Unlock'))
        meta['months']={hemi:''.join('1' if good(row.get(prefix+' '+month,'').replace('\xa0',' ').strip())
                                  else '0' for month in list(month_abbr)[1:])
                        for hemi,prefix in (('north','NH'),('south','SH'))}
    # 'Genuine' describes this particular source appearance, not whether the
    # base art collectible has a counterfeit counterpart. Preserve the label
    # separately below; never encode a misleading base-level forgery boolean.
    return meta


def project_rows(sheets,links,optional):
    """Return deterministic per-source projections with exact audited links."""
    projected=[]; seen=set(); tabs=set()
    for sheet,rows in sheets:
        if sheet in tabs or sheet not in schema.WORKBOOK_SHEETS:
            raise ValueError('Unknown or duplicate workbook sheet: '+sheet)
        tabs.add(sheet)
        for row in rows:
            if not good(row.get('Name')):
                continue
            identity=row.get('Unique Entry ID')
            if not identity or identity in seen or identity not in links:
                raise ValueError('Unmatched or duplicate workbook source identity: '+str(identity))
            name,disposition,target,expected_sheet=links[identity]
            if row['Name']!=name or expected_sheet not in (None,sheet):
                raise ValueError('Source row name/sheet mismatch: '+identity)
            category=source_category(sheet,row,disposition,target)
            code=codec.encode(category,source_metadata(category,sheet,row,target,optional))
            if codec.decode(code)['category']!=category:
                raise ValueError('Source entity round-trip mismatch: '+identity)
            seen.add(identity)
            entry=dict(source_id=identity,sheet=sheet,name=name,classification=category,
                       code=code,disposition=disposition,target=list(target) if target else None)
            if good(row.get('Genuine')):
                entry['genuine']=row['Genuine']
            projected.append(entry)
    if seen!=set(links):
        raise ValueError('Workbook source links not exhausted')
    return sorted(projected,key=lambda row:row['source_id']),tabs


def audit_source_entities(overlay,optional,current,workbook=None):
    links=source_links(overlay,optional,current)
    result=dict(schema_version=schema.VERSION,source_rows=SOURCE_ROWS,
                verified_links=len(links),workbook_reopened=workbook is not None,
                source_codes=0,source_rows_projected=False,rows=[],
                inventory_sha256=None,hex_payload_bytes=None,compact_payload_bytes=None)
    if workbook is None:
        # 26,598 retained baseline IDs and 1,013 exact optional ledger IDs.
        # Villager source IDs and other reference rows require the workbook.
        return result
    if hashlib.sha256(Path(workbook).read_bytes()).hexdigest()!=WORKBOOK_SHA256:
        raise ValueError('Source entity workbook fingerprint differs')
    rows,tabs=project_rows(read_workbook(workbook),links,optional)
    if len(rows)!=SOURCE_ROWS or len(tabs)!=SOURCE_SHEETS or tabs!=set(schema.WORKBOOK_SHEETS):
        raise ValueError('Source entity workbook coverage differs')
    inventory=digest([[r['sheet'],r['source_id'],r['name']] for r in rows])
    if inventory!=SOURCE_INVENTORY_SHA256:
        raise ValueError('Source entity identity/name/sheet inventory differs')
    compact_bytes=0
    for row in rows:
        blob=codec.compact_code(row['code'])
        if codec.expand_code(blob)!=row['code']:
            raise ValueError('Compact source entity round-trip mismatch: '+row['source_id'])
        compact_bytes+=len(blob)
    result.update(source_codes=len(rows),source_rows_projected=True,rows=rows,
                  inventory_sha256=inventory,hex_payload_bytes=sum(len(r['code']) for r in rows),
                  compact_payload_bytes=compact_bytes,
                  by_classification=dict(Counter(r['classification'] for r in rows)),
                  by_disposition=dict(Counter(r['disposition'] for r in rows)),
                  projection_sha256=digest([[r['source_id'],r['sheet'],r['name'],r['code'],
                                             r['disposition'],r['target'],r.get('genuine')] for r in rows]))
    return result
