"""Review original artwork that lacks a current packaged collectible mapping.

A saved installation can still reference a legacy path. Neither an unused
packaged mapping nor exact duplicate bytes authorize removal of a path.
"""
from collections import Counter, defaultdict
from scripts.audit_artwork_similarity import references
from scripts.audit_unassigned_artwork import REFERENCE_RELEASE
from scripts.artwork_review import SUPPORT

REFERENCE_COUNTS = {
    'recipe_exact_mapped_duplicate': 2,
    'recipe_distinct_reference': 21,
    'support_exact_unassigned_duplicate': 2,
    'support_reference': 11,
}


def audit_legacy(base, art, release, identity):
    """Classify each unassigned original using release bytes and actual mappings."""
    refs = references(base, art)
    assets = {}
    by_hash = defaultdict(list)
    for archive in release['archives'].values():
        for asset,row in archive['assets'].items():
            if asset in assets:
                raise ValueError('Duplicate release asset: '+asset)
            assets[asset] = row
            by_hash[row['sha256']].append(asset)
    expected = {asset for asset,row in assets.items() if row.get('legacy') and asset not in refs}
    reported = {row['asset'] for row in identity['unassigned_assets'] if row.get('legacy')}
    if expected != reported:
        raise ValueError('Legacy unassigned inventory does not match current mappings')
    result = []
    for asset in sorted(expected):
        row = assets[asset]
        path = row['legacy']
        matches = [dict(asset=other, path=assets[other]['path'],
                        legacy=assets[other].get('legacy'),
                        references=sorted(refs.get(other, ())))
                   for other in sorted(by_hash[row['sha256']]) if other != asset]
        mapped = any(m['references'] for m in matches)
        if path.startswith('recipe/'):
            status = ('recipe_exact_mapped_duplicate' if mapped
                      else 'recipe_distinct_reference' if not matches
                      else 'recipe_unassigned_duplicate')
        elif path in SUPPORT or path.startswith('flags/'):
            status = ('support_exact_mapped_duplicate' if mapped
                      else 'support_exact_unassigned_duplicate' if matches
                      else 'support_reference')
        else:
            status = 'unclassified_legacy'
        result.append(dict(asset=asset, legacy=path, sha256=row['sha256'],
                           size=row['size'], disposition=status,
                           identical_files=matches, retain_path=True))
    counts = dict(Counter(r['disposition'] for r in result))
    total = sum(r['size'] for r in result)
    # Exact filename/target checks guard against treating a different mapped
    # collectible with the same checksum as a reviewed legacy replacement.
    if release['version'] == REFERENCE_RELEASE:
        exact = {r['legacy']: {tuple(ref[:2]) for m in r['identical_files']
                              for ref in m['references']}
                 for r in result if r['disposition']=='recipe_exact_mapped_duplicate'}
        if (counts != REFERENCE_COUNTS or total != 887618
                or exact != {'recipe/Gold-boots.png':{('diy','Gold-armor shoes')},
                             'recipe/Wooden-mosiac-wall.png':{('diy','Wooden-mosaic wall')}}):
            raise ValueError('Legacy reference inventory differs from reviewed release')
    return dict(assets=len(result),bytes=total,dispositions=counts,
                inventory_reconciled=True,
                dependency_review_complete=False,
                safe_to_delete=[],automatic_deletions=0,automatic_mappings=0,
                installation_mappings_inspected=False,
                records=sorted(result,key=lambda r:r['legacy']))
