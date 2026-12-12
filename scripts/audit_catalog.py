#!/usr/bin/env python3
"""Audit every retained catalog record and artwork reference without inventing metadata."""
import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from app.catalog import CATEGORIES, read_open_catalog
from app import villagers, construction, special_npcs, house_exteriors, materials, paradise, supplies, optional_collections
from app.catalog_reconcile import version, validate_records, merge_metadata, present, complete_schedule
from app.artwork_archives import local_manifest
from scripts.audit_version3 import audit_version3, compare_workbook
from scripts.audit_remaining_collections import audit_remaining
from scripts.audit_calendar_source import audit_calendar
from scripts.audit_artwork_identity import audit_identity
from scripts.audit_source_coverage import audit_source_coverage
from scripts.audit_current_coverage import audit_current_coverage
from scripts.entity_source import audit_source_entities
from scripts.audit_encoding_inventory import audit_encoding_inventory
from scripts.audit_unassigned_artwork import audit_unassigned
from scripts.audit_legacy_artwork import audit_legacy
from scripts.audit_artwork_inventory import reconcile_inventory
from app.encoded_artwork import audit_artwork
from app import variation_identity


def audit(bundle, workbook=None):
    base = json.loads((bundle/'catalog.json').read_bytes())
    read_open_catalog((bundle/'catalog.json').read_bytes())
    sheet = json.loads((bundle/'spreadsheet-catalog.json').read_bytes())
    art = json.loads((bundle/'spreadsheet-artwork.json').read_bytes())
    revision = version(bundle)
    records = {(r['category'],r['name']):r for r in base['items']}
    if len(records) != len(base['items']):
        raise ValueError('Duplicate baseline keys')
    overlay = validate_records(sheet['records'], workbook_details_schema=sheet.get('workbook_details_schema'))
    expected = set(records)
    for r in sheet['records']:
        key = r['category'],r['name']
        if key not in records and 'position' not in r:
            raise ValueError(f'Orphan spreadsheet record {key}')
        expected.add(key)
    unmatched = set(records)-overlay
    if unmatched != {tuple(r) for r in sheet['unmatched']}:
        raise ValueError('Spreadsheet unmatched inventory differs')
    # Seed corrections apply in the same order as the runtime importer.
    for name in ('catalog-corrections.json','diy-corrections.json','rarity-corrections.json'):
        path = bundle/name
        if path.is_file():
            for patch in json.loads(path.read_bytes())['patches']:
                key = patch['category'],patch['name']
                if key in records:
                    r = records[key]
                    r['metadata'].update(patch['metadata'])
                    if 'price_from' in patch and r.get('price') == patch['price_from']:
                        r['price'] = patch['price_to']
    conflicts = []
    for row in sheet['records']:
        key = row['category'],row['name']
        current = records.get(key,{'metadata':{},'price':None})
        merged = merge_metadata(key,current['metadata'],row['metadata'],revision)
        for field,value in row['metadata'].items():
            old = current['metadata'].get(field)
            if present(old) and present(value) and old != value:
                conflicts.append(dict(category=key[0],name=key[1],field=field,
                    curated=old,spreadsheet=value,effective=merged.get(field),
                    decision='spreadsheet' if merged.get(field)==value else 'curated or specialized'))
        records[key] = dict(current,metadata=merged,price=row.get('price') if row.get('price') is not None else current.get('price'))
    if set(records) != expected:
        raise ValueError('Catalog identity inventory changed')
    assigned = set()
    by_category = defaultdict(Counter)
    coverage = defaultdict(Counter)
    missing_art = []
    originals = {(r[0],r[1]) for r in base['image_mappings']}
    for cat,items in art['items'].items():
        for name,entries in items.items():
            if (cat,name) not in records:
                raise ValueError(f'Orphan artwork key {cat}/{name}')
            for entry in entries:
                if entry['asset'] not in art['urls']:
                    raise ValueError('Unknown artwork asset')
                assigned.add(entry['asset'])
    for (cat,name),row in sorted(records.items()):
        tally = by_category[cat]
        tally['items'] += 1
        tally['spreadsheet_matched'] += (cat,name) in overlay
        tally['price_present'] += row.get('price') is not None
        for field,value in row['metadata'].items():
            if present(value) or value is False or value == 0:
                coverage[cat][field] += 1
        if (cat,name) in originals or art['items'].get(cat,{}).get(name):
            tally['artwork_reference'] += 1
        else:
            missing_art.append([cat,name])
        if cat in ('fish','bugs','deepsea') and not complete_schedule(row['metadata']):
            raise ValueError(f'Invalid effective schedule: {cat}/{name}')
    release = local_manifest(bundle)
    packaged = {asset for d in release['archives'].values() for asset,row in d['assets'].items() if 'legacy' not in row}
    if packaged != art['urls'].keys():
        raise ValueError('Artwork manifest coverage mismatch')
    source_fields = [row['metadata'].get('workbook_fields', {}) for row in sheet['records']]
    v3 = audit_version3(sheet, missing_art)
    source_comparison = compare_workbook(workbook, sheet) if workbook else None
    identity = audit_identity(base,art,release)
    unassigned = audit_unassigned(identity,sheet,workbook)
    legacy = audit_legacy(base,art,release,identity)
    inventory = reconcile_inventory(base,art,release,identity,unassigned,legacy,set(records))
    reviewed = {r['asset'] for r in inventory['records']
                if r['state'] in ('source_disposition','legacy_disposition')}
    pending = {r['asset'] for r in identity['unassigned_assets']}
    unassigned['disposition_coverage'] = dict(
        reviewed_assets=len(reviewed),total_assets=len(pending),
        complete=reviewed==pending,
        remaining_assets=sorted(pending-reviewed))
    unassigned['legacy_review_pending'] = sum(
        r['state']=='unresolved' and r['origin']=='original' for r in inventory['records'])
    optional=optional_collections.build(sheet,art,bundle)
    roster,projects,npcs,exteriors,gathering,requests,supply_items=(
        optional[c] for c in ('villagers','construction','special_npcs','house_exteriors','materials','paradise','supplies'))
    supply_assets={e['asset'] for r in supply_items.values() for e in r['artwork']}
    if not supply_assets <= packaged:
        raise ValueError('Miscellaneous supply release artwork missing')
    if workbook is not None:
        from scripts.audit_paradise_details import compare
        compare(workbook,bundle)
    paradise_assets={e['asset'] for r in requests.values() for e in r['artwork']}
    if not paradise_assets <= packaged:
        raise ValueError('Paradise Planning release artwork missing')
    gathering_assets={e['asset'] for r in gathering.values() for e in r['artwork']}
    if not gathering_assets <= packaged:
        raise ValueError('Gathering release artwork missing')
    if not {e['asset'] for r in exteriors.values() for e in r['artwork']} <= packaged:
        raise ValueError('House exterior release artwork missing')
    npc_assets={e['asset'] for r in npcs.values() for e in r['artwork']}
    if not npc_assets <= packaged:
        raise ValueError('Special NPC release artwork missing')
    if not {e['asset'] for r in projects.values() for e in r['artwork']} <= packaged:
        raise ValueError('Construction release artwork missing')
    source_coverage=audit_source_coverage(sheet,art,source_comparison)
    remaining=audit_remaining(sheet,source_comparison)
    calendar=audit_calendar(workbook)
    current=audit_current_coverage(sheet,set(records),optional,art,remaining,source_coverage,calendar)
    from app.entity_codec import audit_rows
    from app.entity_schema import WORKBOOK_SHEETS, CATEGORIES as ENTITY_CATEGORIES
    classification=audit_rows((cat,name,row['metadata']) for (cat,name),row in records.items())
    optional_classification=audit_rows((cat,key,dict(row,kind=row.get('species') if cat=='villagers' else row.get('kind')))
                                      for cat,items in optional.items() for key,row in items.items())
    if classification['rows']+optional_classification['rows']!=current['runtime_collectible_keys']:
        raise ValueError('Incomplete entity schema coverage')
    if set(classification['categories'])|set(optional_classification['categories'])!=set(ENTITY_CATEGORIES):
        raise ValueError('Entity schema category coverage differs')
    source_entities=audit_source_entities(sheet,optional,current,workbook)
    encoded_artwork=audit_artwork(base,art,release,optional,variation_identity.load(bundle),
        set(records)|{(category,key) for category,items in optional.items() for key in items})
    if encoded_artwork['assets']!=inventory['total_assets']:
        raise ValueError('Encoded artwork inventory coverage differs')
    return dict(revision=revision,items=len(records),categories=len(by_category),
        current_collection_coverage=current,
        source_entity_projection=source_entities,
        encoding_inventory=audit_encoding_inventory(workbook),
        entity_classification=dict(baseline=classification,optional=optional_classification,
                                   workbook_sheet_routes=WORKBOOK_SHEETS,projection_only=True),
        optional_villagers=dict(items=len(roster),artwork_assets=sum(len(r['artwork']) for r in roster.values()),
                               identity_digest=villagers.ROSTER_SHA256,reference_scope_separate=True),
        optional_construction=dict(items=len(projects),artwork_assets=len(projects),
                                   identity_digest=construction.SOURCE_SHA256,reference_scope_separate=True),
        optional_special_npcs=dict(items=len(npcs),source_rows=sum(len(r['appearances']) for r in npcs.values()),
            artwork_assets=len(npc_assets),identity_digest=special_npcs.SOURCE_SHA256,reference_scope_separate=True),
        optional_house_exteriors=dict(items=len(exteriors),artwork_assets=len(exteriors),
            identity_digest=house_exteriors.SOURCE_SHA256,reference_scope_separate=True),
        optional_materials=dict(items=len(gathering),artwork_assets=len(gathering_assets),
            identity_digest=materials.SOURCE_SHA256,reference_scope_separate=True),
        optional_supplies=dict(items=len(supply_items),artwork_assets=len(supply_assets),
            identity_digest=supplies.SOURCE_SHA256,reference_scope_separate=True),
        optional_paradise=dict(items=len(requests),artwork_assets=len(paradise_assets),
            identity_digest=paradise.SOURCE_SHA256,details_digest=paradise.DETAILS_SHA256,
            detailed_requests=len(requests),songs=len({r['song'] for r in requests.values()}),
            furniture_references=sum(len(r['furniture']) for r in requests.values()),
            distinct_furniture_ids=len({f['internal_id'] for r in requests.values() for f in r['furniture']}),
            workbook_details_compared=workbook is not None,reference_scope_separate=True),
        version3=v3, workbook_comparison=source_comparison,
        source_coverage=source_coverage,
        remaining_collections=remaining,
        calendar_source=calendar,
        artwork_identity=identity,
        artwork_inventory=inventory,
        encoded_artwork=encoded_artwork,
        unassigned_artwork=unassigned,
        legacy_artwork=legacy,
        workbook_details_schema=sheet.get('workbook_details_schema'),
        workbook_details_matched=sum(bool(fields) for fields in source_fields),
        workbook_field_entries=sum(len(fields) for fields in source_fields),
        workbook_source_values=sum(len(values) for fields in source_fields for values in fields.values()),
        workbook_row_references=sum(len(fields.get('Unique Entry ID', [])) for fields in source_fields),
        matched=len(overlay),unmatched=sorted(unmatched),artwork_assets=len(packaged),
        unassigned_assets=sorted(art['urls'].keys()-assigned),missing_artwork_references=missing_art,
        source_versions=dict(Counter(r['metadata'].get('game_version','unknown') for r in records.values())),
        category_summary={c:dict(by_category[c]) for c in CATEGORIES},
        field_coverage={c:dict(coverage[c]) for c in CATEGORIES},source_conflicts=conflicts)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bundle',type=Path,default=ROOT/'bundle')
    parser.add_argument('--output',type=Path)
    parser.add_argument('--workbook',type=Path,help='Compare original workbook source IDs by sheet')
    args=parser.parse_args()
    result=audit(args.bundle,args.workbook)
    if args.output:
        args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('Catalog revision:',result['revision'])
    v3=result['version3']
    print(f"Version 3.x: {v3['collectible_keys']} collectible keys, {v3['source_rows']} source rows; reference verified={v3['reference_verified']}; {len(v3['missing_artwork_references'])} missing artwork references.")
    print(f"Workbook detail coverage: {result['workbook_details_matched']}/{result['matched']} records; {result['workbook_field_entries']} populated fields; {result['workbook_row_references']} source-row references.")
    print(f"{result['items']} collectibles across {result['categories']} categories; {result['matched']} spreadsheet records; {len(result['unmatched'])} baseline-only.")
    print(f"{result['artwork_assets']} spreadsheet assets; {len(result['unassigned_assets'])} unassigned; {len(result['missing_artwork_references'])} collectibles without an artwork reference.")
    print(f"{len(result['source_conflicts'])} source-field differences documented (including formatting and richer curated information).")
    coverage=result['source_coverage']
    print(f"Whole-workbook source coverage: {coverage['retained_source_rows']}/{coverage['source_rows']} retained; {coverage['separately_reviewed_source_rows']} separate review rows; reference verified={coverage['reference_verified']}; {coverage['artwork_url_count']} indexed source URLs.")
    remaining=result['remaining_collections']
    if remaining['source_reopened']:
        print(f"Remaining source rows: {remaining['source_rows']}; dispositions: {remaining['dispositions']}")
    else:
        print('Remaining source-row review requires the original workbook (--workbook); prior inventory:',remaining['reference_gap_counts'])
    current=result['current_collection_coverage']
    print(f"Current collections: {current['runtime_collectible_keys']} permanent keys; "
          f"{current['direct_collection_source_rows']}/{current['workbook_source_rows']} source rows directly represented; "
          f"{current['remaining_dispositions']}; status={current['status']}.")
    print(f"Current spreadsheet artwork assignment: {current['artwork']}; "
          "historical baseline artwork inventory remains separate.")
    inventory=result['encoding_inventory']
    print(f"Complete encoding source inventory: {inventory['source']['counts'] if inventory['workbook_reopened'] else 'workbook not supplied; source-cell audit pending'}.")
    presentation=inventory['presentation']
    print(f"Presentation inventory: {presentation['template_count']} templates, {presentation['static_asset_count']} static assets, {presentation['registry_count']} registries; not yet encoded.")
    projection=result['source_entity_projection']
    print(f"Source entity projection: {projection['verified_links']}/{projection['source_rows']} verified links; "
          f"{projection['source_codes']} individual row codes; workbook reopened={projection['workbook_reopened']}.")
    for label in ('baseline','optional'):
        encoded=result['entity_classification'][label]
        print(f"{label.title()} entity payload: {encoded['hex_payload_bytes']} hex bytes -> {encoded['compact_payload_bytes']} binary bytes (not database size).")
    if projection['source_rows_projected']:
        print(f"Source inventory: {projection['inventory_sha256']}; {projection['hex_payload_bytes']} hex bytes -> {projection['compact_payload_bytes']} binary bytes.")
    calendar=result['calendar_source']
    print(f"Calendar: {calendar['source_rows']} source rows, {calendar['event_keys']} event keys, {calendar['event_key_days']} verified event-key days (2000–2060, both hemispheres).")
    identity=result['artwork_identity']
    print(f"Artwork identity: {identity['total_assets']} release assets; {len(identity['cross_collectible_duplicates'])} cross-collectible duplicate groups; {len(identity['variation_collisions'])} variation collision groups; {len(identity['authenticity_collisions'])} authenticity collision groups. Visual review pending.")
    unassigned=result['unassigned_artwork']
    print(f"Unassigned artwork lineage: {unassigned['spreadsheet_assets']} spreadsheet, {unassigned['legacy_assets']} legacy; status={unassigned['status']}.")
    encoded=result['encoded_artwork']
    print(f"Typed artwork: {encoded['assets']} assets, {encoded['mapped_assets']} mapped including optional collections, {encoded['active_variations']} active variations; {encoded['counts']}; {encoded['wire_bytes']} wire bytes (not stored).")
    inventory=result['artwork_inventory']
    print(f"Full release inventory: {inventory['total_assets']} assets; {inventory['counts']}; disposition complete={inventory['disposition_complete']}; visual verification complete={inventory['visual_verification_complete']}.")
    for category,counts in result['category_summary'].items():
        print(category,counts)


if __name__=='__main__':
    main()
