"""Read-only source-row disposition audit; never adds collectibles automatically."""
from collections import Counter, defaultdict
from scripts.audit_version3 import WORKBOOK_SHA256, compare_workbook

# Prior audited snapshot counts, not independently re-read by this revision.
REFERENCE_GAPS = {
    'Music': 3, 'Plants': 226, 'Other': 329, 'Construction': 418,
    'Villagers': 417, 'Special NPCs': 74, 'Paradise Planning': 413,
    'Seasons and Events': 128,
}
SCOPE = {
    'Construction': ('scope_review', 'Construction assets or island features; separate tracking scope required'),
    'Villagers': ('scope_review', 'Character roster, not an inventory collectible'),
    'Special NPCs': ('scope_review', 'Special character roster, not an inventory collectible'),
    'Paradise Planning': ('scope_review', 'Happy Home Paradise record; review separately from inventory'),
    'Seasons and Events': ('calendar_review', 'Calendar record; review existing seasonal calendar coverage'),
}
INTERNAL_MUSIC = {'Hazure01', 'Hazure02', 'Hazure03'}


def disposition(sheet, row):
    """Conservative triage: ambiguous cases are never silently excluded."""
    if sheet == 'Music' and row['name'] in INTERNAL_MUSIC:
        return 'internal_music', 'Internal Hazure entry; not an additional named song'
    if sheet == 'Other' and (row.get('tag') or '').strip().casefold() == 'unnecessary':
        return 'source_excluded', 'Workbook explicitly tags this row Unnecessary'
    if sheet in SCOPE:
        return SCOPE[sheet]
    if sheet == 'Plants':
        return 'plant_review', 'Compare growth stage, species and color with permanent gardening keys'
    if sheet == 'Other':
        return 'item_review', 'Distinguish obtainable items, materials, temporary objects and duplicates'
    return 'unclassified', 'Unexpected source gap; requires individual review'


def summarize_gaps(comparison):
    rows = []
    seen = set()
    counts = defaultdict(Counter)
    for sheet, summary in sorted(comparison.items()):
        for row in summary['unmatched']:
            identity = row['source_id']
            if not identity or identity in seen:
                raise ValueError('Missing or duplicate unmatched source identity: ' + str(identity))
            seen.add(identity)
            status, reason = disposition(sheet, row)
            counts[sheet][status] += 1
            rows.append(dict(row, sheet=sheet, disposition=status, reason=reason))
    return {
        'source_rows': len(rows),
        'by_sheet': {sheet: dict(counter) for sheet, counter in counts.items()},
        'dispositions': dict(Counter(r['disposition'] for r in rows)),
        'rows': rows,
    }


def audit_remaining(overlay, comparison=None):
    """Expose prior inventory distinctly from a newly verified workbook run."""
    known = overlay.get('workbook_sha256') == WORKBOOK_SHA256
    result = {
        'reference_workbook': WORKBOOK_SHA256,
        'reference_gap_counts': REFERENCE_GAPS if known else {},
        'source_reopened': comparison is not None,
        'semantic_review_complete': False,
        'catalog_changes': 0,
    }
    if comparison is None:
        return dict(result, status='source_required')
    audit = summarize_gaps(comparison)
    if known:
        actual = {sheet: len(v['unmatched']) for sheet,v in comparison.items() if v['unmatched']}
        if actual != REFERENCE_GAPS:
            raise ValueError('Remaining workbook source counts differ from audited snapshot: ' + str(actual))
    return dict(result, status='triaged', **audit)
