"""Account for every release asset exactly once, without certifying its pixels."""
from collections import Counter, defaultdict
from scripts.audit_artwork_similarity import references
from scripts.audit_unassigned_artwork import digest, REFERENCE_RELEASE


def reconcile_inventory(base, art, release, identity, unassigned, legacy, catalog_keys):
    assets = {}
    for archive, desc in release['archives'].items():
        for asset, row in desc['assets'].items():
            if asset in assets:
                raise ValueError('Duplicate release inventory asset: '+asset)
            assets[asset] = (archive, row)
    mapped = references(base, art)
    if set(mapped)-set(assets):
        raise ValueError('Mapped artwork missing from release')
    if any(tuple(ref[:2]) not in catalog_keys for refs in mapped.values() for ref in refs):
        raise ValueError('Artwork mapping has no current collectible identity')
    original_ids = {a for a,(_,r) in assets.items() if 'legacy' in r}
    spreadsheet_ids = set(assets)-original_ids
    if spreadsheet_ids != set(art['urls']):
        raise ValueError('Spreadsheet artwork inventory differs from release')
    pending = set(assets)-set(mapped)
    reported = [r['asset'] for r in identity['unassigned_assets']]
    if (identity['release_version']!=release['version'] or len(reported)!=len(set(reported))
            or pending!=set(reported) or identity['total_assets']!=len(assets)
            or identity['assigned_assets']!=len(mapped)
            or identity['unassigned_spreadsheet']!=len(pending & spreadsheet_ids)
            or identity['unassigned_original']!=len(pending & original_ids)):
        raise ValueError('Artwork identity audit inventory differs from release')
    dispositions = defaultdict(list)

    def add_review(section, rows, allowed, complete):
        seen = set()
        for row in rows:
            asset = row['asset']
            if asset in seen or asset not in allowed:
                raise ValueError('Invalid disposition inventory: '+section+'/'+asset)
            seen.add(asset)
            if complete and row['disposition'] not in ('unresolved','unclassified_legacy'):
                dispositions[asset].append((section,row['disposition']))
        return seen

    if add_review('legacy',legacy['records'],pending & original_ids,True)!=pending & original_ids:
        raise ValueError('Legacy disposition inventory incomplete')
    for section in ('plant_misc_artwork','character_construction'):
        review = unassigned[section]
        fresh = unassigned['workbook_reopened'] and review['source_dispositions_complete']
        add_review(section,review.get('records',[]),pending & spreadsheet_ids,fresh)
    # Without a reopened workbook, the fingerprinted inventory is reference
    # evidence only, not newly verified individual source dispositions.
    reference_only = unassigned['reference_inventory_matches'] and not unassigned['workbook_reopened']
    rows, counts, origins = [], Counter(), defaultdict(Counter)
    for asset,(archive,row) in sorted(assets.items()):
        origin = 'original' if asset in original_ids else 'spreadsheet'
        review = sorted(dispositions.get(asset,[]))
        if asset in mapped:
            state = 'mapped'
        elif review:
            state = 'source_disposition' if origin=='spreadsheet' else 'legacy_disposition'
        elif reference_only and origin=='spreadsheet':
            state = 'reference_only'
        else:
            state = 'unresolved'
        counts[state] += 1
        origins[origin][state] += 1
        rows.append(dict(asset=asset,origin=origin,archive=archive,path=row['path'],
                         sha256=row['sha256'],size=row['size'],state=state,
                         mapping_references=sorted(mapped.get(asset,())),
                         source_dispositions=review))
    fresh_count = sum(counts[s] for s in ('mapped','source_disposition','legacy_disposition'))
    complete = fresh_count==len(assets)
    if release['version']==REFERENCE_RELEASE and unassigned['reference_inventory_matches']:
        if (len(assets)!=36709 or len(mapped)!=34083 or len(original_ids)!=1607
                or len(spreadsheet_ids)!=35102 or counts['legacy_disposition']!=36):
            raise ValueError('Reviewed reference release inventory totals changed')
        if unassigned['workbook_reopened'] and not complete:
            raise ValueError('Fresh reference release disposition coverage incomplete')
    return dict(release_version=release['version'],total_assets=len(assets),
                counts=dict(counts),by_origin={o:dict(c) for o,c in origins.items()},
                inventory_partition_verified=True,accounted_assets=fresh_count,
                reference_only_assets=counts['reference_only'],
                unresolved_assets=counts['unresolved'],disposition_complete=complete,
                workbook_reopened=unassigned['workbook_reopened'],
                visual_verification_complete=False,automatic_mappings=0,automatic_deletions=0,
                inventory_sha256=digest(rows),records=rows)
