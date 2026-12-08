"""Version 3.x source-row audit against the fingerprinted original workbook.

Reference counts and source-ID digests were computed directly from the source
workbook, not inferred from the number of artwork images or collectible names.
"""
from collections import Counter, defaultdict
import hashlib
from pathlib import Path
import re

WORKBOOK_SHA256 = 'd9d318c128d7c63b2798ee7a0cb06ddc89e750e2ee4d7bf90133f57be051c8a0'
# (permanent collectible keys, source rows, sha256 of sorted source IDs joined by LF)
REFERENCE = {
    'cards': (2, 2, '6609400b9a888a17341672dd646326b25746869d455d4ca73b9505b6e5eca110'),
    'clothing': (40, 40, '0ba6542b8deb1a2fd8a40a8cc99471014867f05366cfcb8bbfc781325739b54b'),
    'flooring': (6, 6, '86fd094e39ec534e5d28fdb8a7284d5c95740e23c334a17f9979804598a42608'),
    'furniture': (79, 735, '8230e009e2868e686d3c8feb7c101ea0dde513f7ecfd0ee0d675c9ccf9fa3723'),
    'goods': (11, 11, '51e81f4068f7340db85d9f77d9461e9edce1dc0f8f143dc0d65ca1e848da7ed5'),
    'miles': (3, 3, 'e96ad637d53465c726e117a5c627f59f2b3187e13ad6f030469c3101b1b019e7'),
    'photos': (4, 32, '94e075ce63a0c15293e7e75840f74dc8be529e7578e10454c6aea2ddb2bb87e8'),
    'posters': (4, 4, 'f07a37bc5b10fd52c728be4c5fc51df8f87fb1ce391eb89fb54188c8916391fc'),
    'rugs': (1, 1, '103f56a8cad8da8c2958f1500a4a69812e2058a69ab507e3a7a66e47a65206e9'),
    'wallpaper': (6, 6, 'f26914179ab165723904a8baf9feb937ce425df89da3c9ac395dbfa66af279e5'),
}
EXCLUDED = {
    'Other': ('delivery', 'dream bridge kit', 'dream gold nugget',
              'dream incline kit', 'dream moving kit'),
    'Villagers': ('Cece','Mineru','Tulin','Viché'),
    'Special NPCs': ('Brewster','Grams','Harriet',"Kapp'n",'Leila','Leilani','Lottie','Saharah'),
}


def is_v3(value):
    return isinstance(value,str) and bool(re.fullmatch(r'3\.\d+\.\d+',value))


def id_digest(ids):
    return hashlib.sha256('\n'.join(sorted(ids)).encode()).hexdigest()


def audit_version3(overlay, missing_artwork=()):
    """Validate the known source snapshot; future source versions need a new audit."""
    ids = defaultdict(list)
    items = Counter()
    selected = []
    for row in overlay['records']:
        meta = row['metadata']
        fields = meta.get('workbook_fields', {})
        versions = fields.get('Version Added', []) + fields.get('Version', [])
        if not any(map(is_v3, versions)) and not is_v3(meta.get('game_version')):
            continue
        category = row['category']
        selected.append((category,row['name']))
        items[category] += 1
        ids[category].extend(fields.get('Unique Entry ID', []))
    expected_source = overlay.get('workbook_sha256') == WORKBOOK_SHA256
    actual = {cat:(items[cat], len(values), id_digest(values)) for cat,values in ids.items()}
    if expected_source:
        if overlay.get('workbook_details_schema') != 1:
            raise ValueError('Version 3 audit requires complete workbook details')
        if actual != REFERENCE or len(set(v for values in ids.values() for v in values)) != sum(map(len,ids.values())):
            raise ValueError('Version 3 source ID or collectible coverage differs from audited workbook')
    missing = sorted(set(selected).intersection(tuple(k) for k in missing_artwork))
    if expected_source and missing:
        raise ValueError(f'Version 3 collectibles lack artwork references: {missing}')
    return {
        'reference_verified': expected_source,
        'collectible_keys': len(selected),
        'source_rows': sum(map(len,ids.values())),
        'categories': {cat:{'collectibles':items[cat], 'source_rows':len(ids[cat])} for cat in sorted(items)},
        'missing_artwork_references': missing,
        'excluded_source_rows': EXCLUDED if expected_source else {},
        'workbook_version3_rows': 857 if expected_source else None,
    }


def compare_workbook(workbook, overlay):
    """Read the exact source with the existing importer; report actual source gaps.

    The source may contain multiple rows per collectible. Character entries,
    temporary items and other out-of-scope sheets are not added automatically.
    """
    from scripts.import_spreadsheet import read_workbook, BASE, NEW
    fingerprint = hashlib.sha256(Path(workbook).read_bytes()).hexdigest()
    if fingerprint != overlay.get('workbook_sha256'):
        raise ValueError('Workbook does not match the packaged catalog fingerprint')
    categories = {sheet:cat for cat,sheet in BASE.items()}
    categories.update({sheet:cat for cat,sheets in NEW.items() for sheet in sheets})
    indexed = {}
    for row in overlay['records']:
        for identity in row['metadata'].get('workbook_fields',{}).get('Unique Entry ID',[]):
            if identity in indexed:
                raise ValueError(f'Duplicate retained workbook identity: {identity}')
            indexed[identity] = (row['category'],row['name'],row['metadata'].get('official_name'))
    report = {}
    seen = set()
    for sheet, rows in read_workbook(workbook):
        total = matched = 0
        unmatched = []
        v3_total = v3_matched = 0
        v3_unmatched = []
        for row in rows:
            identity = row.get('Unique Entry ID')
            if not row.get('Name'):
                continue
            if not identity or identity in seen:
                raise ValueError(f'Missing or duplicate workbook source ID: {sheet}/{identity}')
            seen.add(identity)
            total += 1
            category = categories.get(sheet)
            found = indexed.get(identity)
            if found and found[0] != category:
                raise ValueError(f'Workbook identity assigned to the wrong category: {identity}')
            if found and found[2] != row['Name']:
                raise ValueError(f'Workbook identity assigned to the wrong official name: {identity}')
            matched += bool(found)
            version = row.get('Version Added') or row.get('Version')
            if not found:
                entry = {'name':row['Name'],'source_id':identity,'tag':row.get('Tag'),'version':version}
                for col,key in [('Category','source_category'),('Type','source_type'),('Source','source'),('Source Notes','source_notes'),('Filename','filename'),('Species','species'),('NPC ID','npc_id')]:
                    if row.get(col):
                        entry[key]=row[col]
                unmatched.append(entry)
            if is_v3(version):
                v3_total += 1
                v3_matched += bool(found)
                if not found:
                    v3_unmatched.append(entry)
        if total:
            report[sheet] = dict(source_rows=total, matched=matched,
                                 unmatched=unmatched, category=categories.get(sheet),
                                 version3_rows=v3_total, version3_matched=v3_matched,
                                 version3_unmatched=v3_unmatched)
    if set(indexed)-seen:
        raise ValueError('Retained workbook IDs do not exist in the source')
    if fingerprint == WORKBOOK_SHA256:
        if sum(r['version3_rows'] for r in report.values()) != 857 or sum(r['version3_matched'] for r in report.values()) != 840:
            raise ValueError('Workbook version 3 totals differ from audited source')
        excluded = {sheet:sorted(entry['name'] for entry in values['version3_unmatched'])
                    for sheet,values in report.items() if values['version3_unmatched']}
        if excluded != {sheet:sorted(names) for sheet,names in EXCLUDED.items()}:
            raise ValueError('Unexpected version 3 workbook gap')
    return report
