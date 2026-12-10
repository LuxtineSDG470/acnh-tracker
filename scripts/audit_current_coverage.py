"""Current-scope reconciliation of baseline and optional workbook identities.

Keep historical baseline comparisons intact; report effective coverage separately.
Without the workbook, pinned reference counts/digests are not a fresh source scan.
"""
from collections import Counter, defaultdict
import hashlib
import json

from scripts.audit_version3 import WORKBOOK_SHA256
from scripts.audit_remaining_collections import REFERENCE_GAPS
from scripts.audit_source_coverage import SOURCE_ROWS
from scripts.audit_calendar_source import SOURCE_KEYS

# Independently projected from the fingerprinted workbook:
# source row count, permanent key count, sorted [source ID, name, key] digest.
# Numeric workbook Internal IDs use integer-form strings, never Excel float suffixes.
REFERENCE={
    'villagers':(417,417,'1132f5a29e10b6a857a019110c6e58075c01ec576460acb99431798b0d7d038f'),
    'special_npcs':(74,65,'321db251b2c9e3ce0716cc77b006bd4ebdeeda545cbb36b3b62b4bc08df4774b'),
    'construction':(16,16,'a47828063091c69cfa5a59061b5714a59976257daa444a4f7c77b2ce9b67d047'),
    'house_exteriors':(402,402,'83b4522e9ecd024f15046a10378300d16650868aff9d88a279819d5843c5f266'),
    'paradise':(413,413,'91e477f8c2575daf39e4bf08acb4705b2bd58c0234b80ac0aaa0c3c9c1d5cb5e'),
    'materials':(64,64,'70e3be0fa0b7e1d0f052561cdbd7cc5256016dd6175365e01d608766861a38a5'),
    'supplies':(44,44,'6fc7237d517136654d455ad5e5c7bf40246593fa333e9bca0185c3abb23b3c2f'),
}
VILLAGER_NAME_DIGEST='380f904d9fd0ecde4ac36db90179e3438dc8a9ffcc8bccebf41b5c0c8dc996cb'
SHEETS={'villagers':'Villagers','special_npcs':'Special NPCs','construction':'Construction',
        'house_exteriors':'Construction','paradise':'Paradise Planning','materials':'Other','supplies':'Other'}
CANDIDATES={'gatherable_candidate':'materials','gatherable_material_candidate':'materials',
            'food_supply_candidate':'supplies','utility_supply_candidate':'supplies',
            'exchange_item_candidate':'supplies','wrapping_supply_candidate':'supplies',
            'phone_case_candidate':'supplies'}
REFERENCE_DISPOSITIONS={'optional_collection':1430,'existing_gardening_identity':339,
                        'generic_pumpkin_stage':4,'source_excluded':83,'operational_item':21,
                        'internal_music':3,'calendar_reference':128}


def digest(rows):
    return hashlib.sha256(json.dumps(sorted(rows),ensure_ascii=False,separators=(',',':')).encode()).hexdigest()


def optional_index(optional, baseline_ids):
    """Validate actual optional build outputs, not just the historical counts."""
    if set(optional)!=set(REFERENCE):
        raise ValueError('Optional collection scope differs from audited reference')
    by_id={}
    summaries={}
    for category,items in optional.items():
        expected_rows,expected_keys,expected_digest=REFERENCE[category]
        if len(items)!=expected_keys:
            raise ValueError('Optional key coverage differs: '+category)
        rows=[]
        if category=='villagers':
            # Runtime roster derives from exact filename/name/artwork pairs;
            # its source IDs are joined only when the workbook is reopened.
            actual=digest([[key,r['name']] for key,r in items.items()])
            if actual!=VILLAGER_NAME_DIGEST:
                raise ValueError('Villager filename/name coverage differs')
        else:
            for key,row in items.items():
                ids=([a['source_id'] for a in row['appearances']]
                     if category=='special_npcs' else [row['source_id']])
                for source_id in ids:
                    if not source_id or source_id in baseline_ids or source_id in by_id:
                        raise ValueError('Duplicate current source identity: '+str(source_id))
                    by_id[source_id]=(category,key,row['name'])
                    rows.append([source_id,row['name'],key])
            actual=digest(rows)
            if len(rows)!=expected_rows or actual!=expected_digest:
                raise ValueError(f'Optional source/key coverage differs: {category}; rows={len(rows)}/{expected_rows}, digest={actual}, expected={expected_digest}')
        summaries[category]=dict(keys=expected_keys,source_rows=expected_rows,
            verified_digest=actual,source_ids_verified=category!='villagers')
    return by_id,summaries


def reconcile_rows(remaining,optional,baseline_ids,baseline_keys):
    """Resolve every previously unmatched row or fail closed."""
    by_id,summaries=optional_index(optional,baseline_ids)
    resolved=[]
    seen=set()
    optional_rows=defaultdict(list)
    calendar_position=0
    for row in remaining['rows']:
        source_id=row['source_id']
        name=row['name']
        tab=row['sheet']
        prior=row['disposition']
        if source_id in seen or source_id in baseline_ids:
            raise ValueError('Duplicate remaining source identity: '+source_id)
        seen.add(source_id)
        target=None
        if tab=='Villagers':
            category='villagers'
            key=row.get('filename')
            if key not in optional[category] or optional[category][key]['name']!=name or source_id in by_id:
                raise ValueError('Unmatched villager source identity: '+source_id)
            target=[category,key]
        elif source_id in by_id:
            category,key,expected_name=by_id[source_id]
            if SHEETS[category]!=tab or expected_name!=name:
                raise ValueError('Optional source name or sheet differs: '+source_id)
            if tab=='Other' and CANDIDATES.get(prior)!=category:
                raise ValueError('Supply/material source disposition differs: '+source_id)
            if tab in ('Construction','Paradise Planning') and row.get('filename')!=key:
                raise ValueError('Optional filename differs: '+source_id)
            if tab=='Special NPCs' and not any(a['source_id']==source_id and a['key']==row.get('npc_id')
                                              for a in optional[category][key]['appearances']):
                raise ValueError('Special NPC appearance differs: '+source_id)
            target=[category,key]
        if target:
            status='optional_collection'
            optional_rows[target[0]].append([source_id,name,target[1]])
        elif prior in ('grouped_growth_stage','garden_related'):
            status='existing_gardening_identity'
            target=row.get('existing_collectible')
            if not target or tuple(target) not in baseline_keys or target[0]!='garden':
                raise ValueError('Missing gardening target: '+source_id)
        elif prior=='calendar_review' and tab=='Seasons and Events':
            if calendar_position>=len(SOURCE_KEYS):
                raise ValueError('Unexpected calendar source row')
            status='calendar_reference'
            key=SOURCE_KEYS[calendar_position]
            calendar_position+=1
            target=['calendar',key] if key!='-' else None
        elif prior in ('generic_pumpkin_stage','source_excluded','operational_item','internal_music'):
            status=prior
        else:
            raise ValueError('Unresolved current source row: '+tab+'/'+name)
        resolved.append(dict(row,current_disposition=status,current_target=target))
    if calendar_position!=len(SOURCE_KEYS) or set(by_id)-seen:
        raise ValueError('Optional or calendar source IDs missing from workbook')
    for category,(count,keys,reference) in REFERENCE.items():
        rows=optional_rows[category]
        if len(rows)!=count or len({r[2] for r in rows})!=keys or digest(rows)!=reference:
            raise ValueError('Current workbook identity mapping differs: '+category)
        summaries[category]['source_ids_verified']=True
        summaries[category]['verified_digest']=reference
    counts=dict(Counter(r['current_disposition'] for r in resolved))
    if counts!=REFERENCE_DISPOSITIONS:
        raise ValueError('Current workbook disposition coverage differs: '+str(counts))
    return resolved,summaries


def audit_current_coverage(overlay,baseline_keys,optional,art,remaining,source_coverage,calendar):
    if overlay.get('workbook_sha256')!=WORKBOOK_SHA256:
        raise ValueError('Current collection coverage requires explicit workbook reconciliation')
    baseline_ids={source_id for row in overlay['records']
                  for source_id in row['metadata'].get('workbook_fields',{}).get('Unique Entry ID',[])}
    if len(baseline_ids)!=26598 or not source_coverage['reference_verified']:
        raise ValueError('Baseline source coverage differs')
    _,summaries=optional_index(optional,baseline_ids)
    keys={(category,key) for category,items in optional.items() for key in items}
    if keys & baseline_keys or len(keys)!=1421 or len(baseline_keys)!=7180:
        raise ValueError('Current permanent catalog identities differ')
    if not calendar['reference_verified'] or calendar['source_rows']!=128:
        raise ValueError('Calendar reference is unverified')
    baseline_assets={e['asset'] for items in art['items'].values() for entries in items.values() for e in entries}
    optional_assets={e['asset'] for items in optional.values() for row in items.values() for e in row['artwork']}
    if not (baseline_assets|optional_assets)<=set(art['urls']):
        raise ValueError('Current artwork mapping contains an unknown asset')
    fresh=remaining['source_reopened']
    rows=[]
    if fresh:
        rows,summaries=reconcile_rows(remaining,optional,baseline_ids,baseline_keys)
    counts=REFERENCE_DISPOSITIONS.copy()
    if sum(counts.values())!=sum(REFERENCE_GAPS.values()) or len(baseline_ids)+sum(counts.values())!=SOURCE_ROWS:
        raise ValueError('Current source accounting totals differ')
    return dict(status='source_reconciled' if fresh else 'reference_validated',
        workbook_reopened=fresh,reference_verified=True,
        full_source_identity_comparison_complete=fresh,
        runtime_collectible_keys=len(baseline_keys|keys),baseline_collectible_keys=len(baseline_keys),
        optional_collectible_keys=len(keys),workbook_source_rows=SOURCE_ROWS,
        baseline_source_rows=len(baseline_ids),optional_source_rows=counts['optional_collection'],
        direct_collection_source_rows=len(baseline_ids)+counts['optional_collection'],
        remaining_dispositions=counts,unresolved_source_rows=0 if fresh else None,
        reference_unresolved_source_rows=0,optional_collections=summaries,
        artwork=dict(indexed=len(art['urls']),baseline_assigned=len(baseline_assets),
            optional_assigned=len(optional_assets),newly_assigned=len(optional_assets-baseline_assets),
            currently_assigned=len(baseline_assets|optional_assets),
            reference_only_or_unassigned=len(set(art['urls'])-(baseline_assets|optional_assets)),
            visual_identity_verified=False),
        catalog_changes=0,rows=rows)
