#!/usr/bin/env python3
"""Build the spreadsheet overlay and complete image URL index without Excel.
Existing (category,name) keys remain unchanged; unmatched records are reported.
"""
import argparse, calendar, collections, hashlib, json, re, unicodedata, zipfile
from pathlib import Path
from xml.etree import ElementTree as ET
from urllib.parse import urlsplit

if __package__:
    from .name_spreadsheet_artwork import prepare_library, save_json
else:
    from name_spreadsheet_artwork import prepare_library, save_json
from app import variation_identity

NS = {'m':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
BASE = {'fish':'Fish','bugs':'Insects','deepsea':'Sea Creatures','fossil':'Fossils','art':'Artwork','diy':'Recipes','garden':'Plants','gyroid':'Gyroids','music':'Music','miles':'Achievements'}
NEW = {'reactions':['Reactions'],'photos':['Photos'],'posters':['Posters'],'wallpaper':['Wallpaper'],'flooring':['Floors'],'rugs':['Rugs'],'fencing':['Fencing'],'cards':['Message Cards'],'furniture':['Housewares','Miscellaneous','Wall-mounted','Ceiling Decor','Interior Structures'],'clothing':['Tops','Bottoms','Dress-Up','Headwear','Accessories','Socks','Shoes','Bags','Umbrellas','Clothing Other'],'goods':['ToolsGoods']}
IMAGE = re.compile(r'(?i)(?:_xlfn\.)?image\("([^"\s]+)"')
HOSTS = {'nh-cdn.catalogue.ac','acnhcdn.com','www.acnhcdn.com'}
STYLES = {'Image':'item','Icon Image':'inventory','Inventory Image':'inventory','Critterpedia Image':'critterpedia','Furniture Image':'furniture','Storage Image':'storage','Closet Image':'wardrobe','Framed Image':'framed','Album Image':'album','High-Res Texture':'texture','Image SH':'southern','Shop Image':'shop','Photo Image':'photo','House Image':'house'}

def norm(s):
    return unicodedata.normalize('NFKC',s).casefold().replace('’',"'").replace('–','-').strip()

def good(v): return v not in (None,'','NA','N/A')
def number(v):
    try: return int(float(v)) if float(v).is_integer() else None
    except (TypeError,ValueError): return None

def cell_value(cell, shared_strings):
    """Keep IMAGE formulas for asset discovery; use cached values for other cells."""
    formula = cell.find('m:f', NS)
    value = cell.find('m:v', NS)
    inline = cell.find('m:is', NS)
    kind = cell.attrib.get('t')
    if formula is not None and formula.text and IMAGE.search(formula.text):
        return '=' + formula.text
    if kind == 'e':
        return ''
    if value is not None and value.text is not None:
        return shared_strings[int(value.text)] if kind == 's' else value.text
    return ''.join(inline.itertext()) if inline is not None else ''

def read_workbook(path):
    with zipfile.ZipFile(path) as z:
        ss = [''.join(t.text or '' for t in x.findall('.//m:t',NS)) for x in ET.fromstring(z.read('xl/sharedStrings.xml'))] if 'xl/sharedStrings.xml' in z.namelist() else []
        rels = {r.attrib['Id']:r.attrib['Target'] for r in ET.fromstring(z.read('xl/_rels/workbook.xml.rels'))}
        for sheet in ET.fromstring(z.read('xl/workbook.xml')).find('m:sheets',NS):
            target=rels[sheet.attrib['{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id']]
            target=target.lstrip('/') if target.startswith('/') else 'xl/'+target
            if sheet.attrib['name'] in ('Unused Unique IDs','Editor Read Me','Read Me'): continue
            rows=ET.fromstring(z.read(target)).find('m:sheetData',NS)
            def values(row):
                result={}
                for c in row:
                    value=cell_value(c, ss)
                    result[re.match('[A-Z]+',c.attrib['r']).group()]=value
                return result
            header=values(rows[0]); yield sheet.attrib['name'], [ {header[k]:v for k,v in values(r).items() if k in header} for r in list(rows)[1:] ]

def asset_id(url): return hashlib.sha256(url.encode()).hexdigest()
def images(row):
    for col,value in row.items():
        m=IMAGE.search(value or '')
        if m:
            url=m.group(1); p=urlsplit(url)
            if p.scheme in ('http','https') and p.hostname in HOSTS:
                yield STYLES.get(col,col),url

# Keep source labels and distinct values, including nonnumeric price statuses.
# Images remain in the existing independent asset index.
DETAIL_FIELDS = (
    'Buy', 'Sell', 'Source', 'Source Notes', 'Season/Event', 'Season/Event Exclusive',
    'Exchange Price', 'Exchange Currency', 'Catalog', 'Version Added', 'Version',
    'Unlocked?', 'DIY', 'Category', 'Catch phrase', 'Size', 'Color 1', 'Color 2',
    'Start Date', 'End Date', 'NH Start Date', 'NH End Date', 'SH Start Date', 'SH End Date',
    'Uses', 'Stack Size', 'Food Power', 'Customize', 'Body Customize', 'Pattern Customize',
    'Kit Cost', 'Cyrus Customize Price', 'Seasonal Availability', 'Seasonality',
    'Style 1', 'Style 2', 'Label Themes', 'Fossil Group', 'Crafted Item Internal ID',
    'Serial ID', 'Card Color', 'Num of Tiers', 'Sequential',
    'Pattern Customize Options', 'Kit Type', 'HHA Base Points', 'HHA Concept 1',
    'HHA Concept 2', 'HHA Series', 'HHA Set', 'HHA Category', 'Interact', 'Tag',
    'Outdoor', 'Surface', 'Speaker Type', 'Lighting Type', 'Sound Type', 'Door Deco',
    'VFX', 'VFX Type', 'Window Type', 'Window Color', 'Pane Type', 'Curtain Type',
    'Curtain Color', 'Ceiling Type', 'Size Category', 'Set', 'Villager Equippable',
    'Mannequin Season', 'Gender', 'Villager Gender', 'Primary Shape',
    'Secondary Shape', 'Type', 'Museum', 'Unique Entry ID', 'Internal ID',
    'Variant ID', 'Variation', 'Pattern', 'Genuine', 'Body Title', 'Pattern Title',
    'ClothGroup ID', 'Sort Order', 'Back Color', 'Body Color', 'Head Color', 'Foot Color',
    'Pen Color 1', 'Pen Color 2', 'Pen Color 3', 'Pen Color 4', 'Internal Name',
    'Internal Category',
) + tuple(f'Tier {i} {part}' for i in range(1,7) for part in ('Modifier','Noun'))

def workbook_details(rows):
    """Distinct source values; never assign one variant's price to an entire item."""
    fields = {}
    for col in DETAIL_FIELDS:
        values = list(dict.fromkeys(r[col] for r in rows if good(r.get(col))))
        if values:
            fields[col] = values
    return fields

def build(workbook,baseline,variation_sources=None):
    sheets=dict(read_workbook(workbook)); urls={asset_id(url):url for rows in sheets.values() for r in rows for _,url in images(r)}
    indexes={s:collections.defaultdict(list) for s in sheets}
    for s,rows in sheets.items():
        for r in rows:
            if good(r.get('Name')): indexes[s][norm(r['Name'])].append(r)
    overlay=[]; unmatched=[]; variants={}
    def record(category,name,rows,sheet,old=None):
        primary=next((r for r in rows if r.get('Genuine')=='Yes'),rows[0]); meta={}
        meta['workbook_fields'] = workbook_details(rows)
        if good(primary.get('Version')) and not good(primary.get('Version Added')):
            meta['game_version'] = primary['Version']
        for col,key in [('Unique Entry ID','spreadsheet_id'),('Internal ID','game_id'),('Description','description'),('Version Added','game_version'),('Source Notes','spreadsheet_source_notes'),('Season/Event','season_event'),('Spawn Rates','spawn_rates'),('Catch Difficulty','catch_difficulty'),('Vision','vision')]:
            if good(primary.get(col)): meta[key]=primary[col]
        if category in ('fish','bugs','deepsea'):
            for col,key in [('Where/How','location'),('Shadow','size'),('Movement Speed','movement'),('Weather','weather'),('Total Catches to Unlock','catches')]:
                if good(primary.get(col)): meta[key]=number(primary[col]) if key=='catches' else primary[col]
            months={}; hours={}; all_times=[]
            for hemi,prefix in [('north','NH'),('south','SH')]:
                times=[primary.get(prefix+' '+m,'').replace('\xa0',' ').strip() for m in list(calendar.month_abbr)[1:]]
                months[hemi]=''.join('1' if good(t) else '0' for t in times); hours[hemi]={str(i+1):t for i,t in enumerate(times) if good(t)}; all_times.extend(hours[hemi].values())
            if all_times:
                default=collections.Counter(all_times).most_common(1)[0][0]; meta.update(months=months,time=default,time_by_month={h:{k:v for k,v in t.items() if v!=default} for h,t in hours.items()})
        if category=='art':
            meta['real_name']=primary.get('Real Artwork Title'); meta['artist_credit']=primary.get('Artist'); meta['forgery']=any(r.get('Genuine')=='No' for r in rows)
        if category=='diy':
            meta['materials']=[{'name':primary[f'Material {i}'][:1].upper()+primary[f'Material {i}'][1:],'quantity':number(primary.get(f'#{i}'))} for i in range(1,7) if good(primary.get(f'Material {i}')) and number(primary.get(f'#{i}')) is not None]
            meta['recipes_to_unlock']=number(primary.get('Recipes to Unlock'))
        if category=='miles':
            meta['achievement_criteria']=primary.get('Achievement Criteria'); meta['achievement_description']=primary.get('Achievement Description'); meta['achievement_tiers']=[{'target':number(primary.get(f'Tier {i}')),'reward':number(primary.get(f'Tier {i} Reward'))} for i in range(1,7) if number(primary.get(f'Tier {i}')) is not None]
        if category in NEW or category=='diy':
            if good(primary.get('Source')): meta['sources']=[x.strip() for x in primary['Source'].split(';') if x.strip()]
        if category in NEW: meta['kind']=sheet
        entries=[]; seen=set()
        for r in rows:
            label=' / '.join(r[c] for c in ('Variation','Pattern') if good(r.get(c)))
            for style,url in images(r):
                if category=='art' and r.get('Genuine')=='No': style='counterfeit_'+style
                k=(style,asset_id(url))
                if k in seen:continue
                seen.add(k); entries.append({'style':style,'asset':k[1],**({'variant':label} if label else {})})
        if entries: variants.setdefault(category,{})[name]=entries
        if variation_sources is not None and category in variation_identity.CATEGORIES:
            labels = variation_identity.labels(entries)
            if len(labels) >= 2:
                source_rows = {}
                for r in rows:
                    label = ' / '.join(r[c] for c in ('Variation','Pattern') if good(r.get(c)))
                    if label not in labels:
                        continue
                    source = r.get('Unique Entry ID')
                    if not good(source) or source in source_rows or label in source_rows.values():
                        raise ValueError(f'Ambiguous source variation: {category}/{name}/{label}')
                    source_rows[source] = label
                if set(source_rows.values()) != labels:
                    raise ValueError(f'Missing source variation: {category}/{name}')
                variation_sources[category,name] = source_rows
        # Keep the original key forever. Names and workbook IDs are descriptive data.
        official=primary['Name']
        meta['official_name']=official
        if category=='fossil':
            group=primary.get('Fossil Group','')
            if good(group):
                group={'T. Rex':'Tyrannosaurus rex','australopith':'Australopithecus'}.get(group,group[:1].upper()+group[1:])
                meta['full_name']=group
                if len([r for r in sheets['Fossils'] if r.get('Fossil Group')==primary.get('Fossil Group')])>1:
                    meta['fossil_group']=group
        # Gardening intentionally groups stages; recipes can produce ten fences.
        # Their tracker names are more useful than the name of one source row.
        if category=='garden' or (category=='diy' and name.endswith(' x10')):
            meta['display_name']=name
        else:
            meta['display_name']=official[:1].upper()+official[1:]
        if category=='art' and good(primary.get('Artist')): meta['artist']=primary['Artist']
        out={'category':category,'name':name,'metadata':{k:v for k,v in meta.items() if v is not None}}
        if old is None: out.update(position=len(overlay),price=number(primary.get('Sell')))
        elif category in ('fish','bugs','deepsea','fossil') and number(primary.get('Sell')) is not None: out['price']=number(primary['Sell'])
        overlay.append(out)
    for old in baseline['items']:
        cat,name=old['category'],old['name']; sheet=BASE[cat]; index=indexes[sheet]; rows=index.get(norm(name),[])
        aliases={'Left Megaloceros side':'left megalo side','Right Megaloceros side':'right megalo side','Pachysaurus skull':'pachy skull','Pachysaurus tail':'pachy tail'}
        if not rows and cat=='fossil': rows=index.get(norm(aliases.get(name,name)),[])
        if not rows and cat=='diy': rows=index.get(norm(re.sub(r' x10$','',name)),[])
        if cat=='garden' and not rows: rows=index.get(norm(old['metadata'].get('artwork_key','')),[])
        if not rows: unmatched.append([cat,name]); continue
        record(cat,name,rows,sheet,old)
    for cat,tabnames in NEW.items():
        seen=set()
        for sheet in tabnames:
            for key,rows in indexes[sheet].items():
                if key in seen: continue
                seen.add(key); name=rows[0]['Name']; name=name[:1].upper()+name[1:]; record(cat,name,rows,sheet)
    return {'source':'Editors’ Copy – Data Spreadsheet for ACNH','source_url':'https://tinyurl.com/acnh-sheet','workbook_sha256':hashlib.sha256(Path(workbook).read_bytes()).hexdigest(),'workbook_details_schema':1,'records':overlay,'unmatched':unmatched}, {'urls':urls,'items':variants}

def refresh_metadata(existing, generated):
    """Refresh metadata only for existing immutable keys from the exact workbook.
    Fail closed on identity changes; leave prices, positions and artwork untouched.
    """
    if existing['workbook_sha256'] != generated['workbook_sha256']:
        raise ValueError('Metadata-only refresh requires the same workbook fingerprint')
    before = {(r['category'], r['name']): r for r in existing['records']}
    after = {(r['category'], r['name']): r for r in generated['records']}
    if len(before) != len(existing['records']) or len(after) != len(generated['records']) or before.keys() != after.keys():
        raise ValueError('Metadata-only refresh would change collectible identities')
    if 'unmatched' in existing and 'unmatched' in generated:
        if {tuple(r) for r in existing['unmatched']} != {tuple(r) for r in generated['unmatched']}:
            raise ValueError('Metadata-only refresh would change unmatched inventory')
    for key, row in before.items():
        old_id = row['metadata'].get('spreadsheet_id')
        fresh = after[key]['metadata']
        if old_id and old_id != fresh.get('spreadsheet_id'):
            raise ValueError(f'Metadata-only refresh would change source identity: {key}')
    for key, row in before.items():
        fresh = after[key]['metadata']
        row['metadata']['workbook_fields'] = fresh['workbook_fields']
        if fresh.get('game_version'):
            row['metadata']['game_version'] = fresh['game_version']
    if 'workbook_details_schema' in generated:
        existing['workbook_details_schema'] = generated['workbook_details_schema']
    return existing

def source_inventory(workbook):
    """List every named source row, including sheets not currently tracked."""
    result = {}
    for sheet, rows in read_workbook(workbook):
        rows = [r for r in rows if good(r.get('Name'))]
        result[sheet] = {
            'rows': len(rows),
            'distinct_names': len({norm(r['Name']) for r in rows}),
            'field_coverage': dict(collections.Counter(
                col for r in rows for col, value in r.items() if good(value))),
            'entries': [{k: v for k, v in r.items() if good(v) and not IMAGE.search(v)}
                        for r in rows],
        }
    return result

def main():
    p=argparse.ArgumentParser(); p.add_argument('workbook'); p.add_argument('--bundle',type=Path,default=Path('bundle'))
    p.add_argument('--metadata-only',action='store_true',help='Update source metadata without rebuilding artwork or changing identities')
    p.add_argument('--source-inventory',type=Path,help='Write every named workbook row and field coverage to a review file')
    p.add_argument('--variation-source-reassign',type=Path,help='Reviewed old-to-new source IDs with reasons')
    a=p.parse_args()
    if a.source_inventory:
        save_json(a.source_inventory, source_inventory(a.workbook))
    sources = None if a.metadata_only else {}
    data,art=build(a.workbook,json.loads((a.bundle/'catalog.json').read_text(encoding='utf-8')),sources)
    if a.metadata_only:
        target = a.bundle/'spreadsheet-catalog.json'
        data = refresh_metadata(json.loads(target.read_text(encoding='utf-8')), data)
        save_json(target, data)
        print('Refreshed metadata for', len(data['records']), 'existing identities; artwork unchanged.')
        return
    decisions = json.loads(a.variation_source_reassign.read_text(encoding='utf-8')) if a.variation_source_reassign else None
    identities = variation_identity.reconcile(variation_identity.load(a.bundle),sources,decisions)
    variation_identity.validate_catalog(identities,art)
    prepare_library(a.bundle.resolve(), data, art)
    for category,items in identities.items():
        save_json(a.bundle/variation_identity.DIRECTORY/(category+'.json'),items)
    for filename,value in [('spreadsheet-catalog.json',data),('spreadsheet-artwork.json',art)]:
        save_json(a.bundle/filename, value)
    print('Matched and new records:',collections.Counter(r['category'] for r in data['records'])); print('Unmatched:',data['unmatched']); print('Image URLs:',len(art['urls']))
if __name__=='__main__': main()
