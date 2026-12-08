"""Whole-workbook identity and artwork URL reference, independent of runtime data.

Reference digests were computed from the original fingerprinted workbook, not
from the overlay. They protect all current collection categories, not just 3.x.
They do not certify image pixels, every descriptive value, or future game data.
"""
from collections import defaultdict
import hashlib

from scripts.audit_version3 import WORKBOOK_SHA256, id_digest
from scripts.audit_remaining_collections import REFERENCE_GAPS

# Each digest covers sorted source ID + NUL + exact official workbook name.
REFERENCE = {
    'fish': (80,'476b0d38b3fadc23cea08f310ed5c314beb9c9e0c76945dcb2fb6e6717539dce'),
    'bugs': (80,'7180be3a4a6a6cf99db6f361f63070ded78f73efa30a184373912143e4073470'),
    'deepsea': (40,'098c4287b426ed81efea492a66ce1ddbdc24b3bd143a1bdd110e5481e26ba3b7'),
    'fossil': (73,'33b5153277fcfbd0942f8cec988589328f1b12e2a9f58748830d9ded7dee0917'),
    'art': (70,'cfabe2aaa867953de165789a690f393ba83220829bd92e708f6f2ae9d676e064'),
    'diy': (924,'473adc6f6a931fb22f43db14b3f45d8d5588197fd78ad2f12a10bf62e82314e2'),
    'gyroid': (189,'cadb0a78d8791a5d6a08c5bcf17411f515b045a43125a17ebd1ef8b7e9f72d7a'),
    'music': (107,'2d4161f10d71e2652d0774189b16a1ea9da83ffd35e57f1a685c34b55a6fc9f0'),
    'miles': (99,'c50f1350fb1c6547bbf46e9ac566ee4151206d4cbe62e95ef9bb5cb912e79995'),
    'reactions': (88,'22c84c8bc4cc00605494b2cad53119f70c9d47b7dabaff485f882921de8dfd33'),
    'photos': (3832,'98ecddc635e05b32d38c764875be739b6dd3f15bdd19ba109e43ab9a395e10ad'),
    'posters': (487,'a0eecd27513ee3ab19d23aecb54dace9e20f84c934a08ead5cd2dd5e68e2aee3'),
    'wallpaper': (312,'33e5643376d34e0027c80a025dae54186b481c0e47afb40ad578008348459d88'),
    'flooring': (215,'9d70faf3308b5231033508ecd22540fee0e482ebf2beaa682068096158dc3522'),
    'rugs': (210,'46e5eacf70c6f0b083775a4766503d3047e08d99a8e5fba0a46a62cf9d413375'),
    'fencing': (99,'341234bdee8211beb38d9caf84a641ae6f371013d0bcf28c6a03ab84734b8e2f'),
    'cards': (76,'3a8af918bc473f8b8b734efdf4919d2746eb5faba2e895ff60c5f326b5dabbe7'),
    'furniture': (13666,'19617b3616da2a1c241f57737ccd89473e5276cc7c095a669fb7353ab7f4345a'),
    'clothing': (5540,'f7bacae34391f4a40833eefeb65c168d3ce93ccbb63d9c6f2004d37371ccf241'),
    'goods': (325,'b0ca62c3547107874e7946e2fa110d130816a271239a624ec3eb64cb3228100f'),
    'garden': (86,'30d62fb3891df3bf12761082a38a9b94cea6a73609e58e6798299c8a73da1896'),
}
SOURCE_ROWS = 28606
SOURCE_SHEETS = 40
ARTWORK_URLS = (35102,'02680d19442147f7b394e6a7a74460399d80b75ea37d440d0cb2e8e63da113d5')


def audit_source_coverage(overlay, artwork, comparison=None):
    known = overlay.get('workbook_sha256') == WORKBOOK_SHA256
    by_category = defaultdict(list)
    seen = set()
    for row in overlay['records']:
        meta = row['metadata']
        ids = meta.get('workbook_fields', {}).get('Unique Entry ID', [])
        name = meta.get('official_name')
        if not ids or not isinstance(name,str) or not name:
            raise ValueError('Missing workbook identity or official name: '+row['name'])
        for source in ids:
            if not isinstance(source,str) or not source or source in seen:
                raise ValueError('Missing or duplicate retained source ID: '+str(source))
            seen.add(source)
            by_category[row['category']].append(source+'\0'+name)
    actual = {cat:(len(values),id_digest(values)) for cat,values in by_category.items()}
    urls = artwork['urls']
    if any(hashlib.sha256(url.encode()).hexdigest()!=asset for asset,url in urls.items()):
        raise ValueError('Artwork asset identity differs from its source URL')
    artwork_ref = (len(urls),id_digest(list(urls.values())))
    if known and (actual != REFERENCE or artwork_ref != ARTWORK_URLS):
        raise ValueError('Whole-workbook source identity/name or artwork URL inventory differs from reference')
    remaining = sum(REFERENCE_GAPS.values()) if known else None
    total = SOURCE_ROWS if known else None
    if comparison is not None:
        remaining = sum(len(row['unmatched']) for row in comparison.values())
        total = sum(row['source_rows'] for row in comparison.values())
        if sum(row['matched'] for row in comparison.values()) != len(seen) or total != len(seen)+remaining:
            raise ValueError('Workbook source rows are not accounted for exactly once')
        if known and (total != SOURCE_ROWS or len(comparison) != SOURCE_SHEETS or remaining != sum(REFERENCE_GAPS.values())):
            raise ValueError('Whole-workbook source inventory differs from reference')
    if known and total != len(seen)+remaining:
        raise ValueError('Reference coverage totals are inconsistent')
    return dict(reference_verified=known, workbook_reopened=comparison is not None,
                current_collection_source_coverage_complete=known,
                source_rows=total, retained_source_rows=len(seen),
                separately_reviewed_source_rows=remaining, duplicate_retained_ids=0,
                source_sheets=len(comparison) if comparison is not None else SOURCE_SHEETS if known else None,
                categories={cat:{'source_rows':n,'identity_name_sha256':digest}
                            for cat,(n,digest) in sorted(actual.items())},
                artwork_url_count=artwork_ref[0], artwork_url_sha256=artwork_ref[1],
                visual_identity_verified=False, optional_collection_scope_decided=False)
