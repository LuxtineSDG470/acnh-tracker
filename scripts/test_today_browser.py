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
from app.dashboard import SECTIONS, event_windows, critter_entry, section_rows, default_layout
from app.catalog import CATEGORIES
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
html=env.get_template('today.html').render(dashboard=model,sections=SECTIONS,layout=default_layout(),layout_state={'layout':None,'revision':0},rows=section_rows(model,day,8*60+59),dashboard_day=day,hemisphere='north',user={'id':1,'theme':'light','display_name':'Tester'},categories=CATEGORIES,icons=ICONS,csrf='fixture',offline_namespace='fixture',clock_mode='device',effective_clock_zone='America/Chicago',detected_device_zone='America/Chicago',clock_display='8:59 AM CST')

# Chromium in the restricted test environment cannot navigate to a server.
# Exercise the actual template, CSS and scripts with a simulated storage/cookie jar.
css=(ROOT/'app/static/style.css').read_text()
html=html.replace('</head>','<style>'+css+'</style></head>')
import re
html=re.sub(r'<script src="[^"]*" defer></script>', '', html)

def load(page,stored=None,account=None,offline=False):
    account=account if account is not None else {'layout':None,'revision':0}
    import json
    page.set_content(re.sub(r'(<script type="application/json" id="today-layout">).*?(</script>)',lambda m:m[1]+json.dumps(account)+m[2],html))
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
    for filename in ('today.js','clock.js','app.js'):
        page.add_script_tag(content=(ROOT/'app/static'/filename).read_text())
    page.evaluate("document.dispatchEvent(new Event('DOMContentLoaded'))")

with sync_playwright() as p:
    browser=p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH','/usr/bin/chromium'),args=['--no-sandbox'])
    context=browser.new_context(timezone_id='America/Chicago',viewport={'width':1280,'height':800})
    page=context.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
    page.clock.install(time=datetime(2026,12,5,14,59,30,tzinfo=timezone.utc))
    load(page)
    catch=page.locator('[data-section=catch]');assert catch.locator('[data-count]').inner_text()=='1';assert not catch.evaluate('(el)=>el.open')
    page.clock.fast_forward(60000);assert catch.locator('[data-count]').inner_text()=='6'
    catch.locator(':scope > summary').click();assert catch.locator('[data-preview] > li:visible').count()==3
    catch.locator('[data-more] > summary').click();assert catch.locator('[data-extra] > li:visible').count()==3
    page.wait_for_function("[...document.querySelectorAll('[data-section=catch] img')].filter(i=>i.naturalWidth>0).length===4")
    assert catch.locator('[data-preview] .today-catch-artwork:visible').count()==3
    assert catch.locator('.today-catch-fallback:visible').count()==2
    assert catch.locator('[data-extra]').get_by_text('Stationary',exact=True).is_visible()
    assert catch.locator('[data-preview]').get_by_text('Shadow',exact=True).count()==3
    assert catch.locator('[data-preview]').get_by_text('Rarity',exact=True).count()==3

    page.locator('#today-customize > summary').click();page.get_by_role('button',name='Move Available to catch up').click()
    assert page.locator('#today-sections > details').first.get_attribute('data-section')=='catch'
    page.locator('#today-customize').get_by_label('Seasonal crafting',exact=True).uncheck();assert not page.locator('[data-section=season]').is_visible()
    page.wait_for_function('window.account.layout?.hidden.includes("season")')
    saved=page.evaluate('window.account');assert saved['layout']['order'][0]=='catch' and 'catch' in saved['layout']['open']
    assert not errors,errors
    # Fresh document, independent browser storage, same account.
    page.close();page=context.new_page();page.on('pageerror',lambda e:errors.append(str(e)))
    page.clock.install(time=datetime(2026,12,5,15,1,tzinfo=timezone.utc));load(page,account=saved)
    catch=page.locator('[data-section=catch]')
    assert page.locator('#today-sections > details').first.get_attribute('data-section')=='catch'
    assert catch.evaluate('(el)=>el.open');assert not page.locator('[data-section=season]').is_visible()
    for width,height in [(1280,800),(900,500),(500,400),(320,300)]:
        page.set_viewport_size({'width':width,'height':height});assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth'),(width,height)
    page.locator('#today-customize > summary').click();page.locator('#today-reset').click()
    assert page.locator('#today-sections > details').first.get_attribute('data-section')=='today'
    assert page.locator('[data-section=season]').is_visible()
    page.wait_for_function('window.account.layout?.order[0]=== "today" && window.account.layout.hidden.length===0')
    page.evaluate('window.layoutOffline=true');page.locator('#today-customize').get_by_label('Seasonal crafting',exact=True).uncheck()
    page.wait_for_function('document.getElementById("today-storage-note").textContent.includes("reconnect")')
    pending=page.evaluate('window.fixtureRecords');server=page.evaluate('window.account')
    page.close();page=context.new_page();page.on('pageerror',lambda e:errors.append(str(e)))
    load(page,stored=pending,account=server,offline=True)
    assert not page.locator('[data-section=season]').is_visible()
    page.evaluate('window.layoutOffline=false;window.dispatchEvent(new Event("online"))')
    page.wait_for_function('window.account.layout.hidden.includes("season")')
    legacy={'acnh-tracker:today:fixture:1':__import__('json').dumps(saved['layout'])}
    page.close();page=context.new_page();load(page,stored=legacy)
    page.wait_for_function('window.account.revision===1');assert page.evaluate('window.account.layout')==saved['layout']
    page.close();page=context.new_page();load(page,stored=legacy,account={'layout':default_layout(),'revision':5})
    assert page.locator('#today-sections > details').first.get_attribute('data-section')=='today'
    assert page.evaluate('window.account.revision')==5
    assert not errors,errors
    context.close()
    nojs=browser.new_context(java_script_enabled=False,viewport={'width':320,'height':300});page=nojs.new_page();page.set_content(html)
    assert page.get_by_text('Island Today',exact=False).count()>0
    assert page.locator('[data-section=catch]').is_visible();page.locator('[data-section=catch] > summary').click();assert page.locator('[data-section=catch] [data-preview] > li:visible').count()==1
    assert page.locator('[data-section=catch] .today-catch-artwork:visible').count()==1
    assert page.locator('[data-section=catch]').get_by_text('Stationary',exact=True).is_visible()
    nojs.close();browser.close()
print('Island Today Chromium fixture passed: live clock, previews, customization, account reload, legacy migration, offline reconnect, mobile widths, no-JavaScript fallback.')
