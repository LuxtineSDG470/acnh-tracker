"""Read-only source-row disposition audit; never adds collectibles automatically."""
from collections import Counter, defaultdict
import re
from scripts.audit_version3 import WORKBOOK_SHA256, id_digest
from scripts.misc_collection_review import classify_etc, verify_etc

REFERENCE_GAPS = {
    'Music': 3, 'Plants': 226, 'Other': 329, 'Construction': 418,
    'Villagers': 417, 'Special NPCs': 74, 'Paradise Planning': 413,
    'Seasons and Events': 128,
}
SOURCE_DIGESTS = {
    'Music': 'c6b599faae7c9eba4df44a9caf91224d4f4bd3a92d2949ae7c6094c4bf16da75',
    'Plants': '4b74f60f787c34bf617afe232173b7a53130cf658cbb1b648340aeaeae8f4500',
    'Other': '1392e1d2869057247d6810f153d5fb6ec139b4e0299c8415b7d60893460e5a48',
    'Construction': '2a3f6289b6e93191061edc92330101fc4393a9747d349b381486a2ab18a25022',
    'Villagers': 'd0a960a0edcc90284826eac23d429a6f659c7c104e8b0cfd97d0e861f238fb41',
    'Special NPCs': '5701503e1f5b187ff867a090aa39278a051e72b64c1c7463a53e4f2ca1105496',
    'Paradise Planning': '385ca2827435714d28279c35671025d99e35044fc2797382acc7d403a201047d',
    'Seasons and Events': 'ab4d4feb39e94921f439fa5d11d5faa1905e503d16a8ecdb52ff43fa6b5d0cb7',
}
MATURE_PLANT_IDS = '0ab49ac9350f9d578b9b984a4d53826acb9a70861f6ef0a2d82319e9f9b364ae'
CONSTRUCTION_TYPES = {'Siding':214,'Door':123,'Mailbox':33,'Roof':32,'Bridge':8,'Incline':8}
CALENDAR_TYPES = {'Nook Shopping event':59,'Special event':22,'Zodiac season':12,
                  'Basegame event':12,'Calendar season':8,'Crafting season':8,'Blooming season':7}
HHP_EXCLUSIONS = {'Cece','Mineru','Tulin','Viché'}
SCOPE = {
    'Construction': ('scope_review', 'Construction asset; distinct from inventory furniture'),
    'Villagers': ('scope_review', 'Character roster; photos and posters tracked separately'),
    'Special NPCs': ('scope_review', 'Special character roster; variants require separate identity decisions'),
    'Paradise Planning': ('scope_review', 'Vacation-home request; separate from owning furniture or meeting a character'),
    'Seasons and Events': ('calendar_review', 'Calendar record; compare schedules rather than add inventory items'),
}
INTERNAL_MUSIC = {'Hazure01','Hazure02','Hazure03'}
GENERIC_PUMPKIN = {'large pumpkin sprout','medium pumpkin sprout','small pumpkin sprout','pumpkin start'}
MUSHROOMS = {'elegant mushroom','flat mushroom','rare mushroom','round mushroom','skinny mushroom'}
GARDEN_ALIASES = {'bamboo shoot':'bamboo','cedar sapling':'cedar','sapling':'hardwood','seed potato':'potato',
                  'clump of weeds':'weeds','vine':'vines'}
BASE_GARDEN = {'weeds':'Weeds','vines':'Vines','glowing moss':'Glowing moss'}


def garden_token(name):
    name = re.sub(r'\s+', ' ', name.casefold().replace('-', ' ')).strip()
    if name in GENERIC_PUMPKIN:
        return None
    name = re.sub(r'^(?:large|medium|small) young |^(?:nursery|young|ripe|large|medium|small|lg\.|m\.|s\.) ', '', name)
    return re.sub(r' (?:buds|stems|sprouts?|nursery|plant|bush|tree|start|bag)$', '', name)


def garden_index(overlay):
    index = dict(BASE_GARDEN)
    for row in overlay['records']:
        if row['category'] != 'garden':
            continue
        token = garden_token(row['metadata']['official_name'])
        if not token or token in index:
            raise ValueError('Ambiguous mature gardening identity: '+row['name'])
        index[token] = row['name']
    return index


def garden_target(name, index):
    token = garden_token(name)
    if token is None:
        return None
    token = GARDEN_ALIASES.get(token, token)
    if token not in index:
        token = re.sub(r' lilies$', ' lily', token)
        token = re.sub(r' pansies$', ' pansy', token)
        if token not in index and token.endswith('s'):
            token = token[:-1]
    return index.get(token)


def disposition(sheet, row):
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


def reviewed_disposition(sheet, row, index):
    name = row['name'].casefold()
    if sheet == 'Plants':
        if name in GENERIC_PUMPKIN:
            return 'generic_pumpkin_stage', 'Growth stage before pumpkin color is identified', None
        target = garden_target(name,index)
        if target:
            return 'grouped_growth_stage', 'Same plant type and color; not a separate collectible', target
    if sheet == 'Other' and (row.get('tag') or '').casefold() != 'unnecessary':
        if name in MUSHROOMS:
            return 'gatherable_candidate', 'Distinct harvestable mushroom; gathering scope proposed', None
        if name in GENERIC_PUMPKIN:
            return 'generic_pumpkin_stage', 'Start has no identified pumpkin color', None
        if row.get('tag') in ('Plants','FieldVine','FieldWeedLight'):
            target = garden_target(name,index)
            if target:
                return 'garden_related', 'Harvest, seed, start or existing gardening identity', target
        if row.get('tag') == 'Etc':
            status=classify_etc(name)
            return status, 'Reviewed miscellaneous source item; no inventory checkmark added', None
        if name in ('fossil','gyroid fragment'):
            return 'operational_item', 'Unidentified precursor, not a finished collectible', None
    status,reason=disposition(sheet,row)
    return status,reason,None


def summarize_gaps(comparison, index=None):
    rows,seen=[],set()
    counts=defaultdict(Counter)
    for sheet,summary in sorted(comparison.items()):
        for row in summary['unmatched']:
            identity=row['source_id']
            if not identity or identity in seen:
                raise ValueError('Missing or duplicate unmatched source identity: '+str(identity))
            seen.add(identity)
            if index is None:
                status,reason=disposition(sheet,row)
                target=None
            else:
                status,reason,target=reviewed_disposition(sheet,row,index)
            counts[sheet][status]+=1
            entry=dict(row,sheet=sheet,disposition=status,reason=reason)
            if target:
                entry['existing_collectible']=['garden',target]
            rows.append(entry)
    return {'source_rows':len(rows),'by_sheet':{s:dict(c) for s,c in counts.items()},
            'dispositions':dict(Counter(r['disposition'] for r in rows)),'rows':rows}


def scope_summary(comparison):
    """Retain source variants and distinguish character identities from requests."""
    def rows(sheet):
        return comparison.get(sheet,{}).get('unmatched',[])
    def names(sheet):
        return {r['name'] for r in rows(sheet)}
    villagers,hhp=names('Villagers'),names('Paradise Planning')
    npc_counts=Counter(r['name'] for r in rows('Special NPCs'))
    return {
        'construction_types':dict(Counter(r.get('source_category') for r in rows('Construction'))),
        'construction_unique_names':len(names('Construction')),
        'villager_names':len(villagers),
        'special_npc_names':len(npc_counts),
        'special_npc_repeated_names':sorted(n for n,c in npc_counts.items() if c>1),
        'paradise_planning_names':len(hhp),
        'villagers_without_request':sorted(villagers-hhp),
        'requests_without_villager':sorted(hhp-villagers),
        'calendar_types':dict(Counter(r.get('source_type') for r in rows('Seasons and Events'))),
    }


def audit_remaining(overlay, comparison=None):
    known=overlay.get('workbook_sha256')==WORKBOOK_SHA256
    result={'reference_workbook':WORKBOOK_SHA256,'reference_gap_counts':REFERENCE_GAPS if known else {},
            'source_reopened':comparison is not None,'semantic_review_complete':False,'catalog_changes':0}
    if comparison is None:
        return dict(result,status='source_required')
    if known:
        actual={s:len(v['unmatched']) for s,v in comparison.items() if v['unmatched']}
        if actual!=REFERENCE_GAPS:
            raise ValueError('Remaining workbook source counts differ: '+str(actual))
        for tab,digest in SOURCE_DIGESTS.items():
            if id_digest([r['source_id'] for r in comparison[tab]['unmatched']])!=digest:
                raise ValueError('Unmatched source IDs differ: '+tab)
    audit=summarize_gaps(comparison,garden_index(overlay))
    scope=scope_summary(comparison)
    if known:
        ids=[i for r in overlay['records'] if r['category']=='garden'
             for i in r['metadata']['workbook_fields']['Unique Entry ID']]
        if len(ids)!=86 or id_digest(ids)!=MATURE_PLANT_IDS:
            raise ValueError('Mature plant IDs differ from original workbook')
        if audit['by_sheet']['Plants']!={'grouped_growth_stage':223,'generic_pumpkin_stage':3}:
            raise ValueError('Unresolved plant growth stages: '+str(audit['by_sheet']['Plants']))
        if (scope['construction_types']!=CONSTRUCTION_TYPES or scope['construction_unique_names']!=353
                or scope['calendar_types']!=CALENDAR_TYPES or scope['villager_names']!=417
                or scope['special_npc_names']!=65 or scope['paradise_planning_names']!=413
                or set(scope['villagers_without_request'])!=HHP_EXCLUSIONS or scope['requests_without_villager']):
            raise ValueError('Remaining scope differs from audited workbook')
        result['plant_stage_review_complete']=True
        result['miscellaneous_etc_counts']=verify_etc(audit['rows'])
        expected_other={'source_excluded':83,'garden_related':116,'generic_pumpkin_stage':1,
                        'gatherable_candidate':5,'gatherable_material_candidate':59,
                        'wrapping_supply_candidate':20,'operational_item':21,
                        'food_supply_candidate':8,'utility_supply_candidate':8,
                        'exchange_item_candidate':6,'phone_case_candidate':2}
        if audit['by_sheet']['Other']!=expected_other:
            raise ValueError('Unresolved miscellaneous rows: '+str(audit['by_sheet']['Other']))
        result['miscellaneous_row_review_complete']=True
    return dict(result,status='triaged',scope=scope,**audit)
