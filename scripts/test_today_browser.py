"""Render the actual dashboard Jinja template and exercise it in Chromium.
This is a browser fixture, not a replacement for authenticated Flask route tests.
"""
from datetime import date, datetime, timezone
from pathlib import Path
import os
import json, base64, zipfile
import sys
from urllib.parse import urlencode
from jinja2 import Environment, FileSystemLoader, select_autoescape
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from app.dashboard import SECTIONS, event_windows, critter_entry, section_rows, default_layout, catch_recommendations, overview_totals
from app.catalog import CATEGORIES
from app.visitors import visitor_calendar, visitor_rows
ICONS={'fish':'🐟','bugs':'🦋','deepsea':'🐙','fossil':'🦴','art':'🖼️','diy':'🛠️'}
day=date(2026,12,5)
model={'year':2026,'hemisphere':'north','events':[],'critters':[]}
for e in event_windows(day,'north'):
    model['events'].append(dict(name=e['title'],start=e['start'].isoformat(),end=e['end'].isoformat(),group=e['group'],icon=e['icon'],note=e['description'],hours=e['hours'],url='/events',recipe_url='/events/recipes/'+e['key'] if e['recipe'] else None))
catalog=json.loads((ROOT/'bundle/catalog.json').read_text())
artwork={(category,name):path for category,name,path in catalog['image_mappings']}
with zipfile.ZipFile(ROOT/'bundle/artwork-pack.zip') as archive:
    def fixture_item(record, hours):
        category,name=record['category'],record['name']
        meta=dict(record['metadata'],months={'north':'111111111111'},time=hours,time_by_month={})
        item=critter_entry(category,name,meta,'north')
        path=artwork[category,name]
        image_url='data:image/'+('webp' if path.endswith('.webp') else 'png')+';base64,'+base64.b64encode(archive.read(path)).decode()
        item.update(icon=ICONS[category],note=CATEGORIES[category],url='/collections/'+category,image_url=image_url)
        return item
    for n,record in enumerate([r for r in catalog['items'] if r['category']=='fish'][:5]):
        item=fixture_item(record,'9 AM - 4 PM')
        if n==3:item['image_url']='data:image/png;base64,broken'
        if n==4:item['image_url']=None
        model['critters'].append(item)
    # An all-day sea creature remains after the fish catch window closes.
    model['critters'].append(fixture_item(next(r for r in catalog['items'] if r['category']=='deepsea' and r['name']=='Acorn Barnacle'),'All day'))

def url_for(name,**kwargs):
    if name=='static':return '/static/'+kwargs['filename']
    if name=='island_today_data':return '/api/today'
    if name=='island_today_layout':return '/api/today/layout'
    if name=='collection':return '/collections/'+kwargs.pop('category','fish')+('?' + urlencode(kwargs) if kwargs else '')
    return '/'+name

env=Environment(loader=FileSystemLoader(str(ROOT/'app/templates')),autoescape=select_autoescape())
env.globals.update(url_for=url_for,get_flashed_messages=lambda **kwargs:[])
model['visitors']=visitor_calendar(day, [])
model['stats']={k:dict(total=sum(r['category']==k for r in catalog['items']),owned=0,percent=0) for k in CATEGORIES}
model['overview']=overview_totals(model['stats'])
common=dict(dashboard_sections=SECTIONS,layout_state={'layout':None,'revision':0},user={'id':1,'theme':'light','display_name':'Tester','hemisphere':'north','landing_page':'overview','daily_reset_mode':'automatic','timezone':None},categories=CATEGORIES,icons=ICONS,csrf='fixture',offline_namespace='fixture',clock_mode='device',effective_clock_zone='America/Chicago',detected_device_zone='America/Chicago',clock_display='8:59 AM CST')
css=(ROOT/'app/static/style.css').read_text()
import re
def markup(account,profile=False):
    layout=account['layout'] or default_layout()
    labels={k:(k,l,i) for k,l,i in SECTIONS}
    args=dict(common,layout_state=account)
    if profile:
        page=env.get_template('settings.html').render(**args,effective_timezone='America/Chicago',server_timezone='UTC')
    else:
        page=env.get_template('home.html').render(**args,dashboard=model,sections=[labels[k] for k in layout['order'] if k!='catch'],layout=layout,rows=section_rows(model,day),recommendations=catch_recommendations(model,day,8*60+59),visitors=visitor_rows(model,day,8*60+59),dashboard_day=day,hemisphere='north',stats=model['stats'],overview_owned=0,overview_total=316,overview_percent=0)
    return re.sub(r'<script src="[^"]*"[^>]*></script>', '',page.replace('</head>','<style>'+css+'</style></head>'))

def load(page,stored=None,account=None,offline=False,profile=False):
    account=account if account is not None else {'layout':None,'revision':0}
    import json
    page.set_content(markup(account,profile))
    page.evaluate("""stored => {
      let cookie=''; Object.defineProperty(document,'cookie',{configurable:true,get:()=>cookie,set:v=>{cookie=v.split(';')[0]}});
      const records=stored||{}; Object.defineProperty(window,'localStorage',{configurable:true,value:{getItem:k=>records[k]||null,setItem:(k,v)=>records[k]=v,removeItem:k=>delete records[k]}});
      window.fixtureRecords=records;
    }""",stored)
    page.evaluate("""([state,offline])=>{
      window.account=state;window.layoutOffline=offline;
      window.fetch=async (url,opts={})=>{
        if(String(url).includes('/api/today/layout')){
          if(window.layoutOffline)throw Error('offline');
          if(opts.method==='PUT'){
            const data=JSON.parse(opts.body);
            if(data.revision!==window.account.revision)return new Response(JSON.stringify(window.account),{status:409});
            window.account={layout:data.layout,revision:window.account.revision+1};
          }
          return new Response(JSON.stringify(window.account),{status:200});
        }
        throw Error('fixture snapshot unavailable');
      };
    }""",[account,offline])
    for filename in ('clock-utils.js','today.js','clock.js','app.js'):
        page.add_script_tag(content=(ROOT/'app/static'/filename).read_text())
    page.evaluate("document.dispatchEvent(new Event('DOMContentLoaded'))")

with sync_playwright() as p:
    browser=p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH','/usr/bin/chromium'),args=['--no-sandbox'])
    context=browser.new_context(timezone_id='America/Chicago',viewport={'width':1280,'height':800})
    errors=[]
    def fresh(account=None,stored=None,offline=False,profile=False):
        page=context.new_page();page.on('pageerror',lambda e:errors.append(str(e)))
        page.clock.install(time=datetime(2026,12,5,14,59,30,tzinfo=timezone.utc))
        load(page,stored=stored,account=account,offline=offline,profile=profile)
        return page
    page=fresh()
    fish=page.locator('[data-catch-category=fish]');sea=page.locator('[data-catch-category=deepsea]')
    assert fish.locator('li:visible').count()==3
    assert fish.get_by_text('Later today',exact=False).count()==3
    assert fish.get_by_text('Hours: 9 AM - 4 PM',exact=True).count()==3
    assert sea.get_by_text('Available now',exact=False).count()==1
    assert sea.get_by_text('Stationary',exact=True).is_visible()
    assert page.locator('#today-customize').count()==0
    assert page.locator('#island-today details').count()==1
    assert page.locator('[data-section="today"] [data-section-list]').is_visible()
    page.locator('#visitor-possibilities summary').click()
    assert page.locator('#visitor-possibilities').get_attribute('open') is not None
    page.locator('#visitor-possibilities summary').click()
    assert page.locator('[data-category=fish] [data-progress-count]').inner_text()=='0 / 80 collected'
    page.clock.fast_forward(60000)
    assert fish.get_by_text('Available now',exact=False).count()==3
    assert fish.locator('li:visible').count()==3
    assert fish.get_by_text('Shadow',exact=True).count()==3
    assert fish.get_by_text('Rarity',exact=True).count()==3
    page.evaluate("window.originalCatchRow=document.querySelector('[data-catch-category=fish] li')")
    page.clock.fast_forward(60000)
    assert page.evaluate("window.originalCatchRow===document.querySelector('[data-catch-category=fish] li')")
    # Ensure visible images either decode or use a fallback.
    page.wait_for_function("[...document.querySelectorAll('[data-catch-category=fish] img')].every(i=>i.complete)")
    assert fish.locator('.today-catch-artwork:visible').count()+fish.locator('.today-catch-fallback:visible').count()==3
    for width,height in [(1280,800),(900,500),(500,400),(320,300)]:
        page.set_viewport_size({'width':width,'height':height});assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth'),(width,height)
    page.close()
    profile=fresh(profile=True)
    profile.get_by_label('Available to catch',exact=True).uncheck()
    profile.wait_for_function('window.account.layout?.hidden.includes("catch")')
    profile.get_by_role('button',name='Move Limited-time shopping up').click()
    profile.wait_for_function('window.account.layout?.order.filter(k=>k!=="today"&&k!=="catch")[0]==="shopping"')
    saved=profile.evaluate('window.account');profile.close()
    page=fresh(account=saved)
    assert not page.locator('[data-catch-category=fish]').is_visible()
    assert page.locator('#today-sections > section').first.get_attribute('data-section')=='shopping'
    page.close()
    profile=fresh(account=saved,profile=True,offline=True)
    assert not profile.get_by_label('Available to catch',exact=True).is_checked()
    profile.get_by_label('Available to catch',exact=True).check()
    profile.wait_for_function('document.getElementById("today-storage-note").textContent.includes("reconnect")')
    pending=profile.evaluate('window.fixtureRecords');profile.close()
    page=fresh(account=saved,stored=pending,offline=True)
    assert page.locator('[data-catch-category=fish]').is_visible()
    page.evaluate('window.layoutOffline=false;window.dispatchEvent(new Event("online"))')
    page.wait_for_function('!window.account.layout.hidden.includes("catch")');page.close()
    legacy={'acnh-tracker:today:fixture:1':json.dumps(dict(saved['layout'],open=['catch']))}
    profile=fresh(stored=legacy,profile=True)
    profile.wait_for_function('window.account.revision===1');assert profile.evaluate('window.account.layout')==saved['layout']
    profile.locator('#today-reset').click();profile.wait_for_function('window.account.layout?.order[0]==="today" && window.account.layout.hidden.length===0');profile.close()
    assert not errors,errors
    context.close()
    nojs=browser.new_context(java_script_enabled=False,viewport={'width':320,'height':300});page=nojs.new_page();page.set_content(markup({'layout':None,'revision':0}))
    assert page.locator('[data-catch-category=fish] li:visible').count()==3
    assert page.locator('[data-catch-category=deepsea] li:visible').count()==1
    nojs.close();browser.close()
print('Merged dashboard Chromium fixture passed: ranked previews, catch-window updates, profile settings, account reload, offline sync, mobile widths and no-JavaScript fallback.')
