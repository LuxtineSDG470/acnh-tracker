/* Island Today: local calendar projections and device-scoped layout. */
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
    let prefs=defaults();
    try { prefs=normalize(JSON.parse(localStorage.getItem(storageKey)||'null')); } catch(_) {storageNote.hidden=false;}
    const labels=Object.fromEntries(ids.map(k=>[k,sections[k].querySelector('summary strong').textContent]));
    let counts=Object.fromEntries(ids.map(k=>[k,Number(sections[k].querySelector('[data-count]').textContent)]));
    let lastTick=null, previousSignature={}, inFlight=false, lastRefresh=0;
    const save=()=>{try{localStorage.setItem(storageKey,JSON.stringify(prefs));}catch(_){storageNote.hidden=false;}};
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
    function entry(item){
      const li=element('li','today-entry'), icon=element('span','today-icon',item.icon);icon.setAttribute('aria-hidden','true');
      const content=element('div');content.append(link(item.url,'today-name',item.name),element('p','muted small-copy',item.note));
      if(item.start)content.append(element('p','muted small-copy',item.start+(item.end!==item.start?' – '+item.end:'')+(item.hours?' · '+item.hours:'')));
      if(item.recipe_url)content.append(link(item.recipe_url,'today-recipe small-copy','Track recipes'));
      li.append(icon,content);return li;
    }
    function render(tick){
      const rows=rowsFor(model,tick.day,tick.minute);
      document.getElementById('today-date').textContent=new Intl.DateTimeFormat(undefined,{weekday:'long',year:'numeric',month:'long',day:'numeric',timeZone:'UTC'}).format(new Date(tick.day+'T00:00:00Z'));
      document.getElementById('today-hemisphere').textContent=(model.hemisphere==='north'?'Northern':'Southern')+' Hemisphere';
      for(const k of ids){
        const items=rows[k], signature=JSON.stringify(items.map(i=>[i.url,i.start,i.end,i.note,i.hours]));
        if(previousSignature[k]===signature)continue;
        previousSignature[k]=signature;counts[k]=items.length;
        const section=sections[k], more=section.querySelector('[data-more]');
        section.querySelector('[data-count]').textContent=String(items.length);
        section.querySelector('[data-preview]').replaceChildren(...items.slice(0,3).map(entry));
        section.querySelector('[data-extra]').replaceChildren(...items.slice(3).map(entry));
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
    window.addEventListener('focus',()=>refresh());
    window.addEventListener('online',()=>refresh(true));
    document.addEventListener('visibilitychange',()=>{if(!document.hidden)refresh();});
    document.addEventListener('acnh:progress-synced',()=>refresh(true));
    window.addEventListener('pageshow',e=>{if(e.persisted)refresh(true);});
  }
  if(typeof module!=='undefined')module.exports={normalize,rowsFor};
  else document.addEventListener('DOMContentLoaded',start);
})();
