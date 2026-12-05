/* Island Today: local calendar projections and account-scoped layout. */
(function () {
  'use strict';
  const ids = ['today','catch','upcoming','shopping','season','leaving'];
  const defaults = () => ({order:[...ids], hidden:[], open:['today']});
  function normalize(raw) {
    const clean = key => Array.isArray(raw?.[key]) ? [...new Set(raw[key].filter(v=>ids.includes(v)))] : null;
    const order = clean('order') || ids;
    return {order:[...order,...ids.filter(v=>!order.includes(v))], hidden:clean('hidden')||[], open:clean('open')||['today']};
  }
  function rowsFor(model, day, minute) {
    const rows = Object.fromEntries(ids.map(k=>[k,[]]));
    const end = new Date(day+'T00:00:00Z'); end.setUTCDate(end.getUTCDate()+7);
    const horizon=end.toISOString().slice(0,10), month=Number(day.slice(5,7))-1;
    for (const event of model.events) {
      if (event.start<=day && day<=event.end) rows[{island:'today',shopping:'shopping',season:'season'}[event.group]].push(event);
      else if (day<event.start && event.start<=horizon) rows.upcoming.push(event);
    }
    for (const item of model.critters) {
      if (item.schedule[month]?.some(([start,stop])=>start<=minute&&minute<stop)) rows.catch.push(item);
      if (item.leaving[month]) rows.leaving.push(item);
    }
    return rows;
  }
  function start() {
    const root=document.getElementById('island-today'); if(!root)return;
    let model; try { model=JSON.parse(document.getElementById('today-model').textContent); } catch(_){return;}
    const parent=document.getElementById('today-sections'), quiet=document.getElementById('today-quiet');
    const sections=Object.fromEntries([...parent.querySelectorAll('[data-section]')].map(el=>[el.dataset.section,el]));
    const storageKey=`acnh-tracker:today:${document.body.dataset.install}:${document.body.dataset.user}`;
    const storageNote=document.getElementById('today-storage-note');
    const pendingKey=storageKey+':pending';
    const csrf=document.querySelector('meta[name="csrf-token"]')?.content;
    let state=JSON.parse(document.getElementById('today-layout').textContent);
    let prefs=normalize(state.layout), revision=state.revision, dirty=false, syncing=false;
    let storageAvailable=true, generation=0;
    const same=(a,b)=>JSON.stringify(normalize(a))===JSON.stringify(normalize(b));
    function message(text){storageNote.textContent=text;storageNote.hidden=!text;}
    function storePending(){
      try{localStorage.setItem(pendingKey,JSON.stringify({layout:prefs,revision}));}
      catch(_){storageAvailable=false;}
    }
    function clearPending(){
      try{localStorage.removeItem(pendingKey);localStorage.removeItem(storageKey);}catch(_){}
    }
    // Import the old browser-only layout once, and only if the account has
    // never saved a layout. Pending offline edits are tied to a server revision.
    try{
      const pending=JSON.parse(localStorage.getItem(pendingKey)||'null');
      const legacy=JSON.parse(localStorage.getItem(storageKey)||'null');
      if(pending&&pending.layout&&pending.revision===revision){prefs=normalize(pending.layout);dirty=true;}
      else if(pending&&pending.layout&&same(pending.layout,state.layout)&&state.layout){clearPending();}
      else if(pending){clearPending();message('A newer account layout was found. Older unsynced changes were not applied.');}
      else if(state.layout===null&&revision===0&&legacy){prefs=normalize(legacy);dirty=true;}
      else if(state.layout!==null){localStorage.removeItem(storageKey);}
    }catch(_){storageAvailable=false;}
    const labels=Object.fromEntries(ids.map(k=>[k,sections[k].querySelector('summary strong').textContent]));
    let counts=Object.fromEntries(ids.map(k=>[k,Number(sections[k].querySelector('[data-count]').textContent)]));
    let lastTick=null, previousSignature={}, inFlight=false, lastRefresh=0;
    function save(){
      dirty=true;generation++;storePending();message('Saving dashboard layout…');syncLayout();
    }
    async function syncLayout(read=false){
      if(syncing||(!dirty&&!read))return;
      syncing=true;
      const writing=dirty, sentGeneration=generation, sent=normalize(prefs);
      let success=false;
      try{
        const options={cache:'no-store',credentials:'same-origin',headers:{Accept:'application/json'},
          signal:typeof AbortSignal.timeout==='function'?AbortSignal.timeout(10000):undefined};
        if(writing){Object.assign(options,{method:'PUT',keepalive:true,body:JSON.stringify({layout:sent,revision})});
          Object.assign(options.headers,{'Content-Type':'application/json','X-CSRF-Token':csrf});}
        const res=await fetch(root.dataset.layoutEndpoint,options);
        if(!res.ok&&res.status!==409)throw Error('HTTP '+res.status);
        const data=await res.json();
        if(!Number.isSafeInteger(data.revision)||data.revision<0||!(data.layout===null||data.layout&&typeof data.layout==='object'))throw Error('Invalid layout response');
        if(res.status===409){
          revision=data.revision;prefs=normalize(data.layout);dirty=false;clearPending();applyLayout();controls();
          message('A newer layout was saved on another device. That layout is now loaded; your unsynced changes were not applied.');
        }else if(writing){
          revision=data.revision;
          if(generation===sentGeneration){dirty=false;clearPending();message('');}
          else {storePending();}
        }else if(!dirty){
          const changed=revision!==data.revision||!same(prefs,data.layout);
          revision=data.revision;
          if(changed){prefs=normalize(data.layout);applyLayout();controls();}
          if(changed)message('');
        }
        success=true;
      }catch(_){
        if(dirty)message(storageAvailable?'Layout changes are saved on this device and will sync when you reconnect.':'Layout not saved to your account. Keep this page open and reconnect to retry.');
        else message('Could not check for changes to your account layout.');
      }finally{
        syncing=false;
        if(success&&dirty)syncLayout();
      }
    }
    function updateVisibility(){
      for(const k of ids)sections[k].hidden=prefs.hidden.includes(k)||!counts[k];
      quiet.hidden=ids.some(k=>!sections[k].hidden);
    }
    function applyLayout(){
      for(const k of prefs.order){parent.append(sections[k]); sections[k].open=prefs.open.includes(k);}
      updateVisibility();
    }
    function element(tag,cls,text){const node=document.createElement(tag); if(cls)node.className=cls;if(text!==undefined)node.textContent=text;return node;}
    function link(url,cls,text){const a=element('a',cls,text); a.href=url;return a;}
    function artworkFallback(img){
      img.hidden=true;
      const fallback=img.parentElement?.querySelector('.today-catch-fallback');
      if(fallback)fallback.hidden=false;
    }
    root.addEventListener('error',event=>{
      if(event.target.matches?.('.today-catch-artwork'))artworkFallback(event.target);
    },true);
    for(const img of root.querySelectorAll('.today-catch-artwork')){
      if(img.complete&&!img.naturalWidth)artworkFallback(img);
    }
    function entry(item,catchRow=false){
      const li=element('li','today-entry'+(catchRow?' today-catch-entry':''));
      let media;
      if(catchRow){
        media=element('span','today-catch-media');
        const fallback=element('span','today-catch-fallback',item.icon);
        fallback.hidden=Boolean(item.image_url);media.append(fallback);
        if(item.image_url){
          const img=element('img','today-catch-artwork');img.alt='';img.width=56;img.height=56;
          img.loading='lazy';img.decoding='async';img.addEventListener('error',()=>artworkFallback(img),{once:true});
          media.append(img);img.src=item.image_url;
        }
      }else media=element('span','today-icon',item.icon);
      media.setAttribute('aria-hidden','true');
      const content=element('div');content.append(link(item.url,'today-name',item.name),element('p','muted small-copy',item.note));
      if(catchRow&&item.details?.length){
        const details=element('dl','today-catch-details');
        for(const detail of item.details){
          const pair=element('div');pair.append(element('dt',null,detail.label),element('dd',null,detail.value));details.append(pair);
        }
        content.append(details);
      }
      if(item.start)content.append(element('p','muted small-copy',item.start+(item.end!==item.start?' – '+item.end:'')+(item.hours?' · '+item.hours:'')));
      if(item.recipe_url)content.append(link(item.recipe_url,'today-recipe small-copy','Track recipes'));
      li.append(media,content);return li;
    }
    function render(tick){
      const rows=rowsFor(model,tick.day,tick.minute);
      document.getElementById('today-date').textContent=new Intl.DateTimeFormat(undefined,{weekday:'long',year:'numeric',month:'long',day:'numeric',timeZone:'UTC'}).format(new Date(tick.day+'T00:00:00Z'));
      document.getElementById('today-hemisphere').textContent=(model.hemisphere==='north'?'Northern':'Southern')+' Hemisphere';
      for(const k of ids){
        const items=rows[k], signature=JSON.stringify(items.map(i=>[i.url,i.start,i.end,i.note,i.hours,i.image_url,i.details]));
        if(previousSignature[k]===signature)continue;
        previousSignature[k]=signature;counts[k]=items.length;
        const section=sections[k], more=section.querySelector('[data-more]');
        section.querySelector('[data-count]').textContent=String(items.length);
        section.querySelector('[data-preview]').replaceChildren(...items.slice(0,3).map(item=>entry(item,k==='catch')));
        section.querySelector('[data-extra]').replaceChildren(...items.slice(3).map(item=>entry(item,k==='catch')));
        more.hidden=items.length<=3;
        section.querySelector('[data-more-label]').textContent=`See ${Math.max(0,items.length-3)} more`;
      }
      updateVisibility();
    }
    function controls(focus){
      const list=document.getElementById('today-customize-list');list.replaceChildren();
      prefs.order.forEach((k,i)=>{
        const row=element('div','today-customize-row'), label=element('label');
        const check=element('input');check.type='checkbox';check.checked=!prefs.hidden.includes(k);
        check.addEventListener('change',()=>{prefs.hidden=check.checked?prefs.hidden.filter(v=>v!==k):[...prefs.hidden,k];save();updateVisibility();});
        label.append(check,document.createTextNode(labels[k]));row.append(label);
        for(const [step,name,symbol] of [[-1,'up','↑'],[1,'down','↓']]){
          const b=element('button','button subtle small',symbol);b.type='button';b.setAttribute('aria-label',`Move ${labels[k]} ${name}`);b.dataset.move=k+name;b.disabled=i+step<0||i+step>=ids.length;
          b.addEventListener('click',()=>{[prefs.order[i],prefs.order[i+step]]=[prefs.order[i+step],prefs.order[i]];save();applyLayout();controls(k+name);});row.append(b);
        }list.append(row);
      });
      if(focus){const b=[...list.querySelectorAll('[data-move]')].find(b=>b.dataset.move===focus);if(b&&!b.disabled)b.focus();else b?.parentElement.querySelector('input')?.focus();}
    }
    applyLayout();controls();document.getElementById('today-customize').hidden=false;
    for(const k of ids)sections[k].addEventListener('toggle',()=>{
      const open=sections[k].open;
      if(open!==prefs.open.includes(k)){prefs.open=open?[...prefs.open,k]:prefs.open.filter(v=>v!==k);save();}
    });
    document.getElementById('today-reset').addEventListener('click',()=>{prefs=defaults();save();applyLayout();controls();});
    if(dirty){storePending();syncLayout();}
    const note=document.getElementById('today-sync-note');
    async function refresh(force=false){
      if(inFlight||!lastTick||(!force&&Date.now()-lastRefresh<2000))return;
      inFlight=true;lastRefresh=Date.now();
      try{
        const url=new URL(root.dataset.endpoint,location.origin);url.searchParams.set('date',lastTick.day);
        const res=await fetch(url,{cache:'no-store',credentials:'same-origin',signal:typeof AbortSignal.timeout==='function'?AbortSignal.timeout(10000):undefined});
        if(!res.ok)throw Error('HTTP '+res.status);
        const data=await res.json();if(!Array.isArray(data.events)||!Array.isArray(data.critters))throw Error('Invalid response');
        model=data;render(lastTick);note.hidden=true;
      }catch(_){note.textContent='Showing the last loaded collection and calendar. Reconnect or refresh to update saved progress.';note.hidden=false;}
      finally{inFlight=false;}
    }
    document.addEventListener('acnh:clock-tick',event=>{
      const tick=event.detail;if(!tick||!/^\d{4}-\d{2}-\d{2}$/.test(tick.day))return;
      if(lastTick?.day===tick.day&&lastTick?.minute===tick.minute)return;
      const first=!lastTick, changedDay=tick.day!==(lastTick?.day||root.dataset.date);lastTick=tick;
      render(tick);if(changedDay||Number(tick.day.slice(0,4))!==model.year)refresh(changedDay||first);
    });
    window.addEventListener('focus',()=>{refresh();syncLayout(true);});
    window.addEventListener('online',()=>{refresh(true);syncLayout(true);});
    document.addEventListener('visibilitychange',()=>{if(!document.hidden){refresh();syncLayout(true);}});
    document.addEventListener('acnh:progress-synced',()=>refresh(true));
    window.addEventListener('pageshow',e=>{if(e.persisted){refresh(true);syncLayout(true);}});
  }
  if(typeof module!=='undefined')module.exports={normalize,rowsFor};
  else document.addEventListener('DOMContentLoaded',start);
})();
