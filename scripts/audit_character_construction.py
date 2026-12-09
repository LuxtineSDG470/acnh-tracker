"""Read-only source dispositions for character and construction artwork."""
from collections import Counter, defaultdict

REFERENCE_LINEAGE = '9b670e3afaa2102ce21557d603d446151efc511a5cf80e2a6ce47285c0a894d8'
ROLES = {
    ('Villagers','Icon Image'):'villager_icon',
    ('Villagers','Photo Image'):'villager_portrait',
    ('Villagers','House Image'):'villager_house',
    ('Special NPCs','Icon Image'):'special_npc_icon',
    ('Special NPCs','Photo Image'):'special_npc_portrait',
    ('Construction','Image'):'construction_preview',
}
SHEETS = {s for s,_ in ROLES}
REFERENCE_COUNTS = dict(villager_icon=417,villager_portrait=417,villager_house=417,
                        special_npc_icon=70,special_npc_portrait=61,construction_preview=418)
REFERENCE_ROWS = {'Villagers':417,'Special NPCs':74,'Construction':418}
CONSTRUCTION_TYPES = dict(Siding=214,Door=123,Mailbox=33,Roof=32,Bridge=8,Incline=8)


def reconcile(records, overlay, sheets):
    from scripts.audit_unassigned_artwork import digest
    from scripts.import_spreadsheet import images
    indexed, related = defaultdict(set), defaultdict(set)
    for row in overlay['records']:
        key = row['category'],row['name']
        meta = row['metadata']
        for identity in meta.get('workbook_fields',{}).get('Unique Entry ID',[]):
            indexed[identity].add(key)
        if key[0] in ('photos','posters'):
            related[key[0],(meta.get('official_name') or key[1]).casefold()].add(key)
    rows = {}
    for sheet, source_rows in sheets:
        if sheet not in SHEETS:
            continue
        for row in source_rows:
            if not row.get('Name'):
                continue
            key = sheet,row.get('Unique Entry ID')
            if not key[1] or key in rows:
                raise ValueError('Missing or duplicate character/construction source ID')
            rows[key] = row
    selected = sorted((r for r in records if any(x[0] in SHEETS for x in r['references'])),
                      key=lambda r:r['asset'])
    if len({r['asset'] for r in selected})!=len(selected):
        raise ValueError('Duplicate character/construction artwork asset')
    result, covered = [], set()
    unresolved = 0
    for record in selected:
        refs = []
        for sheet,identity,name,column,tag in record['references']:
            role = ROLES.get((sheet,column))
            row = rows.get((sheet,identity),{})
            kind = row.get('Category') if sheet=='Construction' else None
            if (not role or row.get('Name')!=name or
                    (sheet=='Construction' and kind not in CONSTRUCTION_TYPES)):
                role = 'unresolved'
                unresolved += 1
            else:
                covered.add((sheet,identity))
            candidates = set()
            if sheet in ('Villagers','Special NPCs'):
                for category,suffix in (('photos','photo'),('posters','poster')):
                    candidates.update(related.get((category,(name+"'s "+suffix).casefold()),()))
            refs.append(dict(sheet=sheet,source_id=identity,name=name,column=column,tag=tag,
                             role=role,construction_type=kind,npc_id=row.get('NPC ID'),
                             filename=row.get('Filename'),icon_filename=row.get('Icon Filename'),
                             photo_filename=row.get('Photo Filename'),
                             existing_source_keys=sorted(indexed.get(identity,())),
                             related_name_candidates=sorted(candidates)))
        roles = {r['role'] for r in refs}
        result.append(dict(asset=record['asset'],source_url=record['source_url'],
                           disposition=next(iter(roles)) if len(roles)==1 else 'mixed_reference',
                           references=refs,retain_asset=True,
                           shared_source_rows=len({(r['sheet'],r['source_id']) for r in refs})>1))
    no_image = {key for key,row in rows.items() if not any(images(row))}
    missing = sorted(set(rows)-covered-no_image)
    return dict(assets=len(result),source_references=sum(len(r['references']) for r in result),
                counts=dict(Counter(r['disposition'] for r in result)),
                source_rows=dict(Counter(s for s,_ in rows)),
                unique_names={s:len({r['Name'] for (tab,_),r in rows.items() if tab==s})
                              for s in sorted(SHEETS)},
                construction_types=dict(Counter(r.get('Category') for (s,_),r in rows.items()
                                                if s=='Construction')),
                lineage_sha256=digest(selected),shared_assets=sum(r['shared_source_rows'] for r in result),
                existing_source_key_references=sum(bool(x['existing_source_keys'])
                                                   for r in result for x in r['references']),
                missing_source_rows=missing,source_rows_without_approved_image=sorted(no_image-covered),
                unresolved_references=unresolved,
                source_dispositions_complete=not unresolved and not missing and bool(result),
                semantic_mapping_complete=False,automatic_mappings=0,automatic_deletions=0,
                records=result)


def audit_character_construction(overlay,known,traced=None,sheets=()):
    result = dict(status='reference_only' if known else 'source_required',
                  workbook_reopened=False,source_dispositions_complete=False,
                  semantic_mapping_complete=False,automatic_mappings=0,automatic_deletions=0,
                  reference_counts=REFERENCE_COUNTS if known else {},
                  reference_source_rows=REFERENCE_ROWS if known else {},
                  reference_lineage_sha256=REFERENCE_LINEAGE if known else None,
                  reference_assets=1800 if known else None)
    if traced is None:
        return result
    fresh = reconcile(traced['records'],overlay,sheets)
    if known and (fresh['assets']!=1800 or fresh['source_references']!=1801
                  or fresh['counts']!=REFERENCE_COUNTS or fresh['source_rows']!=REFERENCE_ROWS
                  or fresh['unique_names']!={'Villagers':417,'Special NPCs':65,'Construction':353}
                  or fresh['construction_types']!=CONSTRUCTION_TYPES
                  or fresh['lineage_sha256']!=REFERENCE_LINEAGE or fresh['shared_assets']!=1
                  or fresh['source_rows_without_approved_image']!=[
                      ('Special NPCs','7xsvyLFW2m8cWS4Nm'),
                      ('Special NPCs','JwobQ4qgtkxv4y6hJ'),
                      ('Special NPCs','enmnJ3QchD9qgbkPr'),
                      ('Special NPCs','tJZGzhrXiu2Ft7Fj7')]
                  or fresh['existing_source_key_references']
                  or not fresh['source_dispositions_complete']):
        raise ValueError('Character/construction source scope differs from reviewed workbook')
    result.update(fresh)
    result.update(status='source_reconciled',workbook_reopened=True)
    return result
