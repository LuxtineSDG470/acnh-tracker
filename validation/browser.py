"""Optional Chromium fixtures, grouped in one runner (not unittest discovery)."""
import argparse


def clock():
    """Exercise the shipped clock in Chromium with a simulated device clock."""
    import os, json
    from datetime import datetime, timezone
    from pathlib import Path
    from playwright.sync_api import sync_playwright
    ROOT = Path(__file__).resolve().parents[1]
    JS = '\n'.join((ROOT/'app/static'/name).read_text() for name in ('clock-utils.js','clock.js'))
    SCHEDULE = json.dumps([[[540,960]] for _ in range(12)])
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'), args=['--no-sandbox'])
        for month, utc_hour, offset in [(1,15,'GMT-06:00'),(7,14,'GMT-05:00')]:
            context = browser.new_context(timezone_id='America/Chicago')
            page = context.new_page()
            page.clock.install(time=datetime(2026,month,5,utc_hour-1,59,30,tzinfo=timezone.utc))
            errors=[]; page.on('pageerror',lambda error:errors.append(str(error)))
            page.set_content(f'''<body data-user="1" data-clock-mode="device" data-clock-zone="America/Chicago" data-device-zone="America/Chicago"><span data-clock-readout></span><span data-clock-source></span><div id="collection-results" data-clock-month="{month}"></div><span id="badge" hidden data-catch-schedule='{SCHEDULE}'>Available now</span></body>''')
            # Navigation is disabled in the test sandbox. Simulate the cookie jar.
            page.evaluate("""() => { let cookie=''; Object.defineProperty(document,'cookie',{get:()=>cookie,set:v=>{cookie=v.split(';')[0]}}); }""")
            page.add_script_tag(content=JS)
            page.evaluate("document.dispatchEvent(new Event('DOMContentLoaded'))")
            assert not page.locator('#badge').is_visible()
            assert offset in page.locator('[data-clock-readout]').inner_text()
            page.clock.fast_forward(60000)
            assert page.locator('#badge').is_visible()
            assert 'acnh_clock_month=' in page.evaluate('document.cookie')
            assert not errors, errors
            context.close()
        browser.close()
    print('Browser clock tests passed: CST/CDT offsets, live catch-window transition, device month cookie.')


def collection_preferences():
    """Chromium fixture for first-render hiding and collection-link rewriting.
Uses the real script and CSS with simulated storage, clock cookies and navigation.
Live HTTP navigation and Flask integration are not exercised by this fixture.
"""
    from pathlib import Path
    import os
    from playwright.sync_api import sync_playwright

    ROOT = Path(__file__).resolve().parents[1]
    STATIC = ROOT / 'app/static'
    SOURCE = (STATIC / 'collection-preferences.js').read_text()
    CSS = (STATIC / 'style.css').read_text()


    def main():
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH','/usr/bin/chromium'), args=['--no-sandbox'])
            page = browser.new_page()
            page.set_content('<style>'+CSS+'</style>')
            page.add_script_tag(content=(STATIC / 'clock-utils.js').read_text())
            from app.entity_schema import FILTER_SCHEMA
            result = page.evaluate('''({source,schema}) => {
          const records = Object.fromEntries(['fish','bugs','deepsea','fossil','art','diy','garden'].map(k=>['acnh-tracker:filters:fixture:1:'+k,'?status=missing'+(['fish','bugs','deepsea'].includes(k)?'&month=current':'')]));
          const storage={getItem:k=>records[k],setItem:(k,v)=>records[k]=v};
          let redirects=[];
          function execute(path, category){
            const url=new URL('https://tracker.test'+path), callbacks={}, cookies=new Map();
            const loc={href:url.href,origin:url.origin,protocol:url.protocol,replace(target){redirects.push(target);}};
            const doc={documentElement:document.documentElement,querySelectorAll:s=>document.querySelectorAll(s),addEventListener:(n,f)=>callbacks[n]=f,
              get cookie(){return [...cookies.values()].join('; ');},set cookie(v){const p=v.split(';')[0];cookies.set(p.split('=')[0],p);}};
            const win={addEventListener(){}};
            const mod={exports:{}};
            new Function('module','document','window','localStorage','location',source)(mod,doc,win,storage,loc);
            mod.exports.start({filterInstall:'fixture',filterUser:'1',filterSchema:JSON.stringify(schema),filterCategory:category,clockMode:'manual',clockZone:'UTC'});
            callbacks.DOMContentLoaded?.();
            return win;
          }
          // Emulate parser blocking: start the script before the cards exist.
          execute('/collections/fish','fish');
          document.body.innerHTML='<div class="collection-layout"><article id="owned">Collected item</article></div>';
          const hidden=getComputedStyle(document.querySelector('#owned')).visibility==='hidden';
          const earlyRedirect=redirects[0];
          document.documentElement.classList.remove('collection-redirect');
          redirects=[];
          document.body.innerHTML=['fish','bugs','deepsea','fossil','art','diy','garden'].map(k=>`<a href="https://tracker.test/collections/${k}">${k}</a>`).join('')+'<a id="explicit" href="https://tracker.test/collections/fish?q=Anchovy">Explicit</a>';
          execute('/',null);
          const links=[...document.querySelectorAll('a')].map(a=>a.href);
          const win=execute('/collections/fish?status=all&month=5&q=old','fish');
          win.acnhCollectionPreferences.save('/collections/fish?status=missing&month=current');
          return {hidden,earlyRedirect,links,redirects,saved:records['acnh-tracker:filters:fixture:1:fish']};
        }''', {'source':SOURCE,'schema':FILTER_SCHEMA})
            assert result['hidden'],result
            assert result['earlyRedirect']=='https://tracker.test/collections/fish?status=missing&month=current',result
            for i,k in enumerate(['fish','bugs','deepsea','fossil','art','diy','garden']):
                assert result['links'][i]=='https://tracker.test/collections/'+k+'?status=missing'+('&month=current' if i<3 else ''),result
            assert result['links'][7]=='https://tracker.test/collections/fish?q=Anchovy',result
            assert not result['redirects'],result
            assert result['saved']=='?status=missing&month=current',result
            browser.close()
        print('Chromium first-render visibility, saved navigation links, explicit filters and reset persistence fixture passed.')

    main()


def filter_drawer():
    """Real-browser layout regression checks without a running Flask server.

Requires Playwright and Chromium (playwright install chromium, or set
CHROMIUM_PATH to a system executable). Renders the actual collection template.
"""
    import os
    import re
    from pathlib import Path

    from jinja2 import Environment, FileSystemLoader, StrictUndefined
    from playwright.sync_api import sync_playwright

    ROOT = Path(__file__).resolve().parents[1]
    STATIC = ROOT / 'app' / 'static'
    ENV = Environment(loader=FileSystemLoader(ROOT / 'app' / 'templates'),
                      autoescape=True, undefined=StrictUndefined)
    from app.display import configure_presentation
    configure_presentation(ENV)
    ENV.globals.update(url_for=lambda endpoint, **kw: (
        '/static/' + kw['filename'] if endpoint == 'static' else '/collection?month=all'),
        get_flashed_messages=lambda **kw: [])
    HTML = ENV.get_template('collection.html').render(
        user={'id': 1, 'theme': 'light', 'display_name': 'Tester'}, csrf='token',
        offline_namespace='test', clock_mode='device', effective_clock_zone='America/Chicago', detected_device_zone='America/Chicago', clock_display='Example clock', category='fish', categories={'fish': 'Fish'},
        available_now_items=[], always_available_items=[], current_month_name='June', diy_more_url=None, history_sorting=False, collection_groups=[('Museum', ('fish',))], icons={'fish': 'Fish'}, total_owned=0, overall_total=80, hemisphere='north',
        current_collection_url='/collection', q='', status='all', sort='name',
        month='all', season='all', months=[], total_filtered=0, show_missing_url='/collection', reset_filters_url='/collections/fish?status=missing&month=current',
        facets={'location': ['River', 'Ocean', 'Pond'] * 5},
        selected={'location': ['River']}, items=[], last_page=1).encode()
    # Inline the exact shipped assets in a local test fixture. No network server
    # or Flask installation is required. Deliberately postpone running app.js.
    HTML = (HTML.decode()
            .replace('<link rel="stylesheet" href="/static/style.css">',
                     '<style>' + (STATIC / 'style.css').read_text() + '</style>')
            .replace('<link rel="stylesheet" href="/static/filters-noscript.css">',
                     '<style>' + (STATIC / 'filters-noscript.css').read_text() + '</style>')
            .replace('<script src="/static/clock-utils.js"></script>', '')
            .replace('<script src="/static/clock.js" defer></script>', '')
            .replace('<script src="/static/app.js" defer></script>', ''))

    HTML = re.sub(r'<script src="/static/collection-preferences.js"[^>]*></script>', '', HTML)

    def start_app(page):
        page.add_script_tag(path=STATIC / 'app.js')
        page.evaluate("document.dispatchEvent(new Event('DOMContentLoaded'))")


    def main():
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'), args=['--no-sandbox'])
            page = browser.new_page(viewport={'width': 1280, 'height': 800}, reduced_motion='reduce')
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.set_content(HTML)
            drawer = page.locator('#filters')
            toggle = page.locator('#filter-drawer-toggle')
            assert not page.locator('body').evaluate("el => el.classList.contains('filter-drawer-ready')")
            assert drawer.evaluate("el => getComputedStyle(el).display") == 'none'
            assert drawer.bounding_box() is None
            start_app(page)
            assert toggle.get_attribute('aria-expanded') == 'false'
            assert drawer.evaluate("el => getComputedStyle(el).visibility") == 'hidden'
            for width, height in [(1280, 800), (1000, 350), (500, 420), (320, 300)]:
                page.set_viewport_size({'width': width, 'height': height})
                toggle.click()
                assert toggle.get_attribute('aria-expanded') == 'true'
                assert drawer.evaluate("el => getComputedStyle(el).visibility") == 'visible'
                # Expanded sections must contain their contents without clipping.
                assert drawer.evaluate("el => [...el.querySelectorAll('details[open]')].every(d => d.scrollHeight <= d.clientHeight + 2 && getComputedStyle(d).flexShrink === '0')")
                assert drawer.evaluate("el => el.scrollHeight > el.clientHeight && el.scrollWidth <= el.clientWidth + 1")
                apply = drawer.get_by_role('button', name='Apply filters')
                apply.scroll_into_view_if_needed()
                assert drawer.evaluate('el => el.scrollTop > 0')
                rect = apply.bounding_box()
                assert rect['y'] >= 0 and rect['y'] + rect['height'] <= height + 1
                page.keyboard.press('Escape')
                assert toggle.get_attribute('aria-expanded') == 'false'
                assert drawer.evaluate("el => getComputedStyle(el).visibility") == 'hidden'
            # A fresh page also starts closed; backdrop and close button work.
            fresh = browser.new_page(viewport={'width': 800, 'height': 600}, reduced_motion='reduce')
            fresh.set_content(HTML)
            start_app(fresh)
            toggle = fresh.locator('#filter-drawer-toggle')
            assert toggle.get_attribute('aria-expanded') == 'false'
            toggle.click()
            fresh.mouse.click(700, 300)
            assert toggle.get_attribute('aria-expanded') == 'false'
            toggle.click()
            fresh.locator('#filter-drawer-close').click()
            assert toggle.get_attribute('aria-expanded') == 'false'
            assert not errors, errors
            # JavaScript-disabled browsers retain a usable in-page GET form.
            fallback = browser.new_page(java_script_enabled=False)
            fallback.set_content(HTML)
            assert fallback.locator('#filters').is_visible()
            assert not fallback.locator('#filter-drawer-toggle').is_visible()
            assert fallback.get_by_role('button', name='Apply filters').is_visible()
            browser.close()
        print('Filter drawer browser checks passed (delayed initialization, four viewport sizes, fresh page, Escape, backdrop, close button, no-JS fallback).')

    main()


def today():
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
    ICONS={'fish':'🐟','bugs':'🦋','deepsea':'🐙','fossil':'🦴','art':'🖼️','diy':'🛠️','garden':'🌱','gyroid':'🎵','music':'🎸','miles':'🏅'}
    day=date(2026,12,5)
    model={'year':2026,'hemisphere':'north','events':[],'critters':[]}
    for e in event_windows(day,'north'):
        model['events'].append(dict(name=e['title'],start=e['start'].isoformat(),end=e['end'].isoformat(),group=e['group'],icon=e['icon'],note=e['description'],hours=e['hours'],url='/events',recipe_url='/events/recipes/'+e['key'] if e['recipe'] else None))
    catalog=json.loads((ROOT/'bundle/catalog.json').read_text())
    artwork={(category,name):path for category,name,path in catalog['image_mappings']}
    from app.seed import original_images
    with original_images(ROOT/'bundle') as archive:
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
    from app.catalog import COLLECTION_GROUPS
    from app.spreadsheet import STYLE_OPTIONS, STYLE_LABELS
    common=dict(collection_groups=COLLECTION_GROUPS,artwork_options=STYLE_OPTIONS,artwork_labels=STYLE_LABELS,artwork_preferences={},dashboard_sections=SECTIONS,layout_state={'layout':None,'revision':0},user={'track_variations':False,'id':1,'theme':'light','display_name':'Tester','hemisphere':'north','landing_page':'overview','daily_reset_mode':'automatic','timezone':None},categories=CATEGORIES,icons=ICONS,csrf='fixture',offline_namespace='fixture',clock_mode='device',effective_clock_zone='America/Chicago',detected_device_zone='America/Chicago',clock_display='8:59 AM CST')
    css=(ROOT/'app/static/style.css').read_text()
    import re
    def markup(account,profile=False):
        layout=account['layout'] or default_layout()
        labels={k:(k,l,i) for k,l,i in SECTIONS}
        args=dict(common,layout_state=account)
        if profile:
            page=env.get_template('settings.html').render(**args,effective_timezone='America/Chicago',server_timezone='UTC',visibility_modes=dict.fromkeys(CATEGORIES,'auto'),collection_stats=model['stats'])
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


def collection_history():
    """Real browser interaction with a simulated collection endpoint and storage."""
    from pathlib import Path
    import os
    from playwright.sync_api import sync_playwright
    static = Path(__file__).resolve().parents[1] / 'app/static'
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH','/usr/bin/chromium'),args=['--no-sandbox'])
        for offline in (False,True):
            page = browser.new_page(viewport={'width':360,'height':600})
            errors=[]; page.on('pageerror',lambda e: errors.append(str(e)))
            page.set_content('''<meta name="csrf-token" content="fixture"><body data-user="1" data-install="fixture" data-clock-mode="manual" data-clock-zone="America/Chicago">
                <div id="offline-status" hidden><span id="offline-status-message"></span></div>
                <aside id="collection-milestone" hidden><span id="milestone-message"></span><button id="milestone-dismiss">Dismiss</button></aside><aside id="collection-undo" hidden><span id="collection-undo-message"></span><button id="collection-undo-button">Undo</button><button id="collection-undo-dismiss">Dismiss</button></aside>
                <article class="item-card" data-item-category="fish" data-item-name="Anchovy" data-item-owned="0"><form class="collect-form" action="/collection/set" method="post"><input name="category" value="fish"><input name="name" value="Anchovy"><input name="have" value="1"><small data-collection-date hidden></small><button type="submit" class="collect-button">Mark collected</button></form></article></body>''')
            page.evaluate('''offline => {
              const records={}; Object.defineProperty(window,'localStorage',{value:{getItem:k=>records[k]||null,setItem:(k,v)=>records[k]=v}});
              window.fixtureRecords=records; window.requests=[]; window.disconnected=offline; window.alert=m=>{throw Error(m)};
              window.fetch=async(url,options)=>{const data=Object.fromEntries(options.body.entries()); window.requests.push(data);
                if(window.disconnected)throw new TypeError('offline');
                return {ok:true,json:async()=>({ok:true,owned:data.have==='1',changed_at:Number(data.changed_at),history_label:'Saved date',milestones:data.have==='1'?['Fish: 25% milestone reached!']:[]})};};
            }''',offline)
            for name in ('clock-utils.js','app.js'): page.add_script_tag(content=(static/name).read_text())
            page.evaluate("document.dispatchEvent(new Event('DOMContentLoaded'))")
            page.locator('.collect-button').click()
            page.locator('#collection-undo').wait_for(state='visible')
            assert page.locator('.item-card').get_attribute('data-item-owned')=='1'
            assert page.locator('[data-collection-date]').is_visible()
            if offline:
                pending=page.evaluate("JSON.parse(Object.values(window.fixtureRecords).find(v=>v.includes('changed_at')))")
                stamp=next(iter(pending.values()))['changed_at']; assert stamp>0
                page.evaluate('window.disconnected=false')
            else:
                assert page.locator('#collection-milestone').is_visible()
                assert '25%' in page.locator('#milestone-message').inner_text()
                page.locator('#milestone-dismiss').click()
                assert not page.locator('#collection-milestone').is_visible()
                stamp=int(page.locator('.item-card').get_attribute('data-changed-at'))
                # Check Undo still works when a collected card vanished from the filtered page.
                page.locator('.item-card').evaluate('el=>el.remove()')
            page.locator('#collection-undo-button').click()
            page.wait_for_function("window.requests.some(r=>r.have==='0')")
            request=page.evaluate("window.requests.find(r=>r.have==='0')")
            assert int(request['changed_at'])>stamp
            if not offline: assert int(request['expected_changed_at'])==stamp
            assert not page.locator('#collection-undo').is_visible()
            if offline: assert page.locator('.item-card').get_attribute('data-item-owned')=='0'
            assert not errors,errors
            page.close()
        browser.close()
    print('Collection history browser fixture passed: original offline date, Undo after card removal, timestamp guard and pending reversal.')


if __name__ == '__main__':
    groups = {'clock': clock, 'collection_preferences': collection_preferences,
              'filter_drawer': filter_drawer, 'today': today, 'collection_history': collection_history}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('groups', nargs='*', metavar='GROUP',
                        help='Optional groups: ' + ', '.join(groups))
    args = parser.parse_args()
    for name in args.groups or groups:
        if name not in groups:
            parser.error(f'Unknown group: {name}')
        groups[name]()
