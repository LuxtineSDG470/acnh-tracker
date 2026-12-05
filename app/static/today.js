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
  function visitorRows(model, day, minute){
    const gameDay=new Date(day+'T00:00:00Z');
    if(minute<300)gameDay.setUTCDate(gameDay.getUTCDate()-1);
    const clock=minute+(minute<300?1440:0), rows={scheduled:[],other:[]};
    for(const v of model.visitors?.[gameDay.toISOString().slice(0,10)]||[]){
      const scheduled=v.kind==='scheduled';
      const status=v.kind==='daily'?'Daily opportunity · if unlocked / not yet used':clock<v.start_minute?(scheduled?'Scheduled later':'Possible later'):clock>=v.end_minute?(scheduled?'Scheduled hours ended':'Usual hours ended'):(scheduled?'Scheduled now · if unlocked':'Possible now · not confirmed');
      rows[scheduled?'scheduled':'other'].push({...v,note:`${status} · ${v.visit_hours} · ${v.description}`});
    }
    return rows;
  }
  const categories=['fish','bugs','deepsea'];
  const rarityRank=['Unknown','Common','Fairly Common','Uncommon','Scarce','Rare','Very Rare'];
  function recommendationsFor(model, day, minute){
    const month=Number(day.slice(5,7))-1, result=Object.fromEntries(categories.map(k=>[k,[]]));
    for(const item of model.critters){
      const windows=item.schedule[month];if(!windows?.length||!result[item.category])continue;
      const active=windows.some(([start,end])=>start<=minute&&minute<end);
      const later=windows.some(([start])=>start>minute);
      let remaining=0;
      if(item.months==='111111111111')remaining=12;
      else if(item.months)while(remaining<11&&item.months[(month+remaining+1)%12]==='1')remaining++;
      const season=remaining===12?'Year-round':remaining===0?'Leaving this month':`${remaining} month${remaining===1?'':'s'} left after this month`;
      const status=active?'Available now':later?'Later today':'Hours ended today';
      result[item.category].push({...item,active,months_left:remaining,catch_status:status,note:status+' · '+season,catch_hours:item.hours_by_month?.[month]||''});
    }
    const compare=(a,b)=>a<b?-1:a>b?1:0;
    const statusRank={'Available now':0,'Later today':1,'Hours ended today':2};
    for(const k of categories)result[k]=result[k].sort((a,b)=>Number(a.months_left===12)-Number(b.months_left===12)||statusRank[a.catch_status]-statusRank[b.catch_status]||a.months_left-b.months_left||Math.max(0,rarityRank.indexOf(b.rarity))-Math.max(0,rarityRank.indexOf(a.rarity))||compare(a.name.toLowerCase(),b.name.toLowerCase())||compare(a.name,b.name)).slice(0,3);
    return result;
  }
  function start() {
    const root=document.getElementById('island-today'); if(!root)return;
    let model=null; const modelNode=document.getElementById('today-model');
    if(modelNode){try{model=JSON.parse(modelNode.textContent);}catch(_){return;}}
    const parent=document.getElementById('today-sections'), quiet=document.getElementById('today-quiet');
    const sections=Object.fromEntries([...root.querySelectorAll('[data-section]')].map(el=>[el.dataset.section,el]));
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
    const labels={today:'Happening today',catch:'Available to catch',upcoming:'Upcoming events',shopping:'Limited-time shopping',season:'Seasonal crafting',leaving:'Leaving this month'};
    const catchPanels=Object.fromEntries([...root.querySelectorAll('[data-catch-category]')].map(el=>[el.dataset.catchCategory,el]));
    let counts=Object.fromEntries(Object.entries(sections).map(([k,el])=>[k,Number(el.querySelector('[data-count]').textContent)]));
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
      for(const k of Object.keys(sections))sections[k].hidden=prefs.hidden.includes(k)||(k!=='today'&&!counts[k]);
      for(const [k,panel] of Object.entries(catchPanels))panel.hidden=prefs.hidden.includes('catch')||!panel.querySelector('[data-catch-list]').children.length;
      if(quiet)quiet.hidden=Object.entries(sections).some(([key,el])=>key!=='today'&&!el.hidden);
    }
    function applyLayout(){
      for(const k of prefs.order){if(sections[k]){if(k!=='today')parent.append(sections[k]);sections[k].open=prefs.open.includes(k);}}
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
      const content=element('div');content.append(item.url?link(item.url,'today-name',item.name):element('strong','today-name',item.name),element('p','muted small-copy',item.note));
      if(catchRow&&item.catch_hours)content.append(element('p','muted small-copy','Hours: '+item.catch_hours));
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
      for(const k of Object.keys(sections)){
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
      const visits=visitorRows(model,tick.day,tick.minute);
      if(sections.today){counts.today=rows.today.length+visits.scheduled.length;sections.today.querySelector('[data-count]').textContent=String(counts.today);}
      const visitSignature=JSON.stringify(visits);
      if(previousSignature.visitors!==visitSignature){
        previousSignature.visitors=visitSignature;
        for(const k of ['scheduled','other'])document.getElementById('visitor-'+k)?.replaceChildren(...visits[k].map(i=>entry(i)));
      }
      const recommendations=recommendationsFor(model,tick.day,tick.minute);
      for(const [k,panel] of Object.entries(catchPanels)){
        const items=recommendations[k], signature=JSON.stringify(items);
        if(previousSignature['catch-'+k]!==signature){previousSignature['catch-'+k]=signature;panel.querySelector('[data-catch-list]').replaceChildren(...items.map(i=>entry(i,true)));}
      }
      if(model.stats){
        let owned=0,total=0;
        for(const [k,st] of Object.entries(model.stats)){
          const card=root.querySelector(`[data-category="${k}"]`);if(!card)continue;
          card.querySelector('[data-progress-percent]').textContent=st.percent+'%';card.querySelector('[data-progress-count]').textContent=`${st.owned} / ${st.total} collected`;card.querySelector('progress').value=st.percent;
          if(k!=='diy'){owned+=st.owned;total+=st.total;}
        }
        for(const [k,value] of Object.entries({owned,total,percent:(total?Math.round(100*owned/total):0)+'%'})){const el=root.querySelector(`[data-overview="${k}"]`);if(el)el.textContent=value;}
      }
      updateVisibility();
    }
    function controls(focus){
      const list=document.getElementById('today-customize-list');if(!list)return;list.replaceChildren();
      const movable=prefs.order.filter(k=>k!=='catch'&&k!=='today');
      ['today','catch',...movable].forEach((k)=>{
        const i=movable.indexOf(k);
        const row=element('div','today-customize-row'), label=element('label');
        const check=element('input');check.type='checkbox';check.checked=!prefs.hidden.includes(k);
        check.addEventListener('change',()=>{prefs.hidden=check.checked?prefs.hidden.filter(v=>v!==k):[...prefs.hidden,k];save();updateVisibility();});
        label.append(check,document.createTextNode(labels[k]));row.append(label);
        if(k!=='catch'&&k!=='today')for(const [step,name,symbol] of [[-1,'up','↑'],[1,'down','↓']]){
          const b=element('button','button subtle small',symbol);b.type='button';b.setAttribute('aria-label',`Move ${labels[k]} ${name}`);b.dataset.move=k+name;b.disabled=i+step<0||i+step>=movable.length;
          b.addEventListener('click',()=>{const a=prefs.order.indexOf(k),b=prefs.order.indexOf(movable[i+step]);[prefs.order[a],prefs.order[b]]=[prefs.order[b],prefs.order[a]];save();applyLayout();controls(k+name);});row.append(b);
        }list.append(row);
      });
      if(focus){const b=[...list.querySelectorAll('[data-move]')].find(b=>b.dataset.move===focus);if(b&&!b.disabled)b.focus();else b?.parentElement.querySelector('input')?.focus();}
    }
    applyLayout();controls();const customize=document.getElementById('today-customize');if(customize)customize.hidden=false;
    for(const k of Object.keys(sections))sections[k].addEventListener('toggle',()=>{
      const open=sections[k].open;
      if(open!==prefs.open.includes(k)){prefs.open=open?[...prefs.open,k]:prefs.open.filter(v=>v!==k);save();}
    });
    document.getElementById('today-reset')?.addEventListener('click',()=>{prefs=defaults();save();applyLayout();controls();});
    if(dirty){storePending();syncLayout();}
    const note=document.getElementById('today-sync-note');
    async function refresh(force=false){
      if(!model||inFlight||!lastTick||(!force&&Date.now()-lastRefresh<2000))return;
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
      const tick=event.detail;if(!model||!tick||!/^\d{4}-\d{2}-\d{2}$/.test(tick.day))return;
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
  if(typeof module!=='undefined')module.exports={normalize,rowsFor,recommendationsFor,visitorRows};
  else document.addEventListener('DOMContentLoaded',start);
})();
