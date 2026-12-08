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
                    f=c.find('m:f',NS); v=c.find('m:v',NS); inline=c.find('m:is',NS)
                    value='='+f.text if f is not None and f.text else ss[int(v.text)] if c.attrib.get('t')=='s' and v is not None else v.text if v is not None else ''.join(inline.itertext()) if inline is not None else ''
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

def build(workbook,baseline):
    sheets=dict(read_workbook(workbook)); urls={asset_id(url):url for rows in sheets.values() for r in rows for _,url in images(r)}
    indexes={s:collections.defaultdict(list) for s in sheets}
    for s,rows in sheets.items():
        for r in rows:
            if good(r.get('Name')): indexes[s][norm(r['Name'])].append(r)
    overlay=[]; unmatched=[]; variants={}
    def record(category,name,rows,sheet,old=None):
        primary=next((r for r in rows if r.get('Genuine')=='Yes'),rows[0]); meta={}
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
    return {'source':'Editors’ Copy – Data Spreadsheet for ACNH','source_url':'https://tinyurl.com/acnh-sheet','workbook_sha256':hashlib.sha256(Path(workbook).read_bytes()).hexdigest(),'records':overlay,'unmatched':unmatched}, {'urls':urls,'items':variants}

def main():
    p=argparse.ArgumentParser(); p.add_argument('workbook'); p.add_argument('--bundle',type=Path,default=Path('bundle')); a=p.parse_args()
    data,art=build(a.workbook,json.loads((a.bundle/'catalog.json').read_text(encoding='utf-8')))
    prepare_library(a.bundle.resolve(), data, art)
    for filename,value in [('spreadsheet-catalog.json',data),('spreadsheet-artwork.json',art)]:
        save_json(a.bundle/filename, value)
    print('Matched and new records:',collections.Counter(r['category'] for r in data['records'])); print('Unmatched:',data['unmatched']); print('Image URLs:',len(art['urls']))
if __name__=='__main__': main()
