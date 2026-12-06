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
        result = page.evaluate('''source => {
          const records = Object.fromEntries(['fish','bugs','deepsea','fossil','art','diy'].map(k=>['acnh-tracker:filters:fixture:1:'+k,'?status=missing'+(['fish','bugs','deepsea'].includes(k)?'&month=current':'')]));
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
            mod.exports.start({filterInstall:'fixture',filterUser:'1',filterCategory:category,clockMode:'manual',clockZone:'UTC'});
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
          document.body.innerHTML=['fish','bugs','deepsea','fossil','art','diy'].map(k=>`<a href="https://tracker.test/collections/${k}">${k}</a>`).join('')+'<a id="explicit" href="https://tracker.test/collections/fish?q=Anchovy">Explicit</a>';
          execute('/',null);
          const links=[...document.querySelectorAll('a')].map(a=>a.href);
          const win=execute('/collections/fish?status=all&month=5&q=old','fish');
          win.acnhCollectionPreferences.save('/collections/fish?status=missing&month=current');
          return {hidden,earlyRedirect,links,redirects,saved:records['acnh-tracker:filters:fixture:1:fish']};
        }''', SOURCE)
        assert result['hidden'],result
        assert result['earlyRedirect']=='https://tracker.test/collections/fish?status=missing&month=current',result
        for i,k in enumerate(['fish','bugs','deepsea','fossil','art','diy']):
            assert result['links'][i]=='https://tracker.test/collections/'+k+'?status=missing'+('&month=current' if i<3 else ''),result
        assert result['links'][6]=='https://tracker.test/collections/fish?q=Anchovy',result
        assert not result['redirects'],result
        assert result['saved']=='?status=missing&month=current',result
        browser.close()
    print('Chromium first-render visibility, saved navigation links, explicit filters and reset persistence fixture passed.')

if __name__=='__main__': main()
