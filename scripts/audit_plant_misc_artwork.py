"""Source-row dispositions for plant and miscellaneous artwork.

Related images are supplementary references, not replacements for mature plants.
Never creates checkmarks, changes artwork mappings or deletes assets.
"""
from collections import Counter
from scripts.audit_remaining_collections import garden_index, reviewed_disposition

REFERENCE_DIGEST = 'ee4993471bdcc02d045e72c129ada540536710e72db8e990d4635e50dcf918bd'
REFERENCE_COUNTS = {'garden_reference':485,'optional_collection':215,
                    'operational_item':42,'source_excluded':37,
                    'mixed_reference':6,'generic_pumpkin_stage':5}
REFERENCE_SHEETS = {
    'Plants': {'garden_reference':276,'generic_pumpkin_stage':3},
    'Other': {'optional_collection':215,'garden_reference':209,'source_excluded':37,
              'operational_item':42,'mixed_reference':6,'generic_pumpkin_stage':2},
}
REFERENCE_REF_COUNTS = {'garden_reference':656,'optional_collection':216,
                        'source_excluded':86,'operational_item':42,
                        'generic_pumpkin_stage':6}


def classify(sheet, name, tag, index):
    status, _, target = reviewed_disposition(sheet, {'name':name,'tag':tag}, index)
    if status in ('grouped_growth_stage','garden_related'):
        if target is None:
            raise ValueError('Garden reference has no target')
        return 'garden_reference', target
    if status.endswith('_candidate'):
        return 'optional_collection', ''
    if status in ('generic_pumpkin_stage','source_excluded','operational_item'):
        return status, ''
    return 'unresolved', ''


def reconcile(records, index):
    """Retain every matching source row; mixed uses never imply a single target."""
    from scripts.audit_unassigned_artwork import digest
    result=[]
    seen=set()
    for record in sorted(records,key=lambda r:r['asset']):
        if record['asset'] in seen:
            raise ValueError('Duplicate artwork lineage record')
        seen.add(record['asset'])
        if not any(r[0] in ('Plants','Other') for r in record['references']):
            continue
        refs=[]
        for sheet,identity,name,column,tag in record['references']:
            if sheet in ('Plants','Other'):
                status,target=classify(sheet,name,tag,index)
            else:
                # Do not discard other source-sheet uses if a future image is shared.
                status,target='unresolved',''
            refs.append([sheet,identity,name,column,tag,status,target])
        refs=sorted(refs)
        statuses={r[5] for r in refs}
        targets={r[6] for r in refs if r[6]}
        status=next(iter(statuses)) if len(statuses)==1 and len(targets)<=1 else 'mixed_reference'
        result.append(dict(asset=record['asset'],disposition=status,references=refs))
    counts=Counter(r['disposition'] for r in result)
    by_sheet={sheet:dict(Counter(r['disposition'] for r in result
                                 if any(x[0]==sheet for x in r['references'])))
              for sheet in ('Plants','Other')}
    reference_counts=Counter(x[5] for r in result for x in r['references'])
    targets={x[6] for r in result for x in r['references'] if x[6]}
    return dict(assets=len(result),source_references=sum(reference_counts.values()),
                counts=dict(counts),by_sheet=by_sheet,reference_counts=dict(reference_counts),
                garden_targets=sorted(targets),disposition_sha256=digest(result),
                source_dispositions_complete=not reference_counts['unresolved'],
                semantic_mapping_complete=False,automatic_mappings=0,automatic_deletions=0,
                records=result)


def audit_plant_misc(overlay, known, traced=None):
    result=dict(status='reference_only' if known else 'source_required',
                workbook_reopened=False,source_dispositions_complete=False,
                semantic_mapping_complete=False,
                reference_digest=REFERENCE_DIGEST if known else None,
                reference_counts=REFERENCE_COUNTS if known else {},
                reference_by_sheet=REFERENCE_SHEETS if known else {},
                reference_assets=790 if known else None,
                reference_source_references=1006 if known else None,
                reference_garden_targets=88 if known else None,
                automatic_mappings=0,automatic_deletions=0)
    if traced is None:
        return result
    fresh=reconcile(traced['records'],garden_index(overlay))
    if known and (fresh['assets']!=790 or fresh['source_references']!=1006
                  or fresh['counts']!=REFERENCE_COUNTS or fresh['by_sheet']!=REFERENCE_SHEETS
                  or fresh['reference_counts']!=REFERENCE_REF_COUNTS
                  or len(fresh['garden_targets'])!=88 or fresh['disposition_sha256']!=REFERENCE_DIGEST
                  or not fresh['source_dispositions_complete']):
        raise ValueError('Plant/miscellaneous artwork source dispositions changed')
    result.update(fresh)
    result.update(status='source_reconciled',workbook_reopened=True)
    return result
