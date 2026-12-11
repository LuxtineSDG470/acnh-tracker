// Browser logic regression groups. Run with node validation/browser_logic.js.
const assert = require('node:assert/strict');

function clock() {
  const {partsFor,eligible} = require('../app/static/clock.js');
  const winter=partsFor(new Date('2026-12-05T17:00:00Z'),'America/Chicago');
  const summer=partsFor(new Date('2026-07-05T17:00:00Z'),'America/Chicago');
  assert.equal(winter.hour,'11'); assert.equal(summer.hour,'12');
  const month=partsFor(new Date('2026-12-01T02:00:00Z'),'America/Chicago');
  assert.equal(month.month,'11'); assert.equal(month.day,'30');
  const schedule=Array.from({length:12},()=>[]);schedule[11]=[[0,240],[1260,1440]];
  assert.equal(eligible(schedule,12,0),true);assert.equal(eligible(schedule,12,240),false);
  assert.equal(eligible(schedule,12,1259),false);assert.equal(eligible(schedule,12,1260),true);
  assert.equal(eligible(schedule,11,1260),false);
  console.log('Device clock and catch schedule regression checks passed');
  const {eventStatus}=require('../app/static/clock.js');
  assert.equal(eventStatus('2026-12-15','2027-01-06','2026-12-14'),'upcoming');
  assert.equal(eventStatus('2026-12-15','2027-01-06','2026-12-15'),'active');
  assert.equal(eventStatus('2026-12-15','2027-01-06','2027-01-06'),'active');
  assert.equal(eventStatus('2026-12-15','2027-01-06','2027-01-07'),'past');
  assert.equal(eventStatus('2026-11-30','2026-11-30',`${month.year}-${month.month}-${month.day}`),'active');
  console.log('Event calendar browser date boundaries passed');
}

function collection_preferences() {
  const {filterRules,start} = require('../app/static/collection-preferences.js');
  const schema={categories:['fish','bugs','deepsea','fossil','art','diy','garden','new_category'],fields:['month','status','location','variation','new_field']};
  const {categoryOf,filterQuery}=filterRules(schema);
  assert.equal(categoryOf('/collections/new_category'),'new_category');
  assert.equal(categoryOf('/collections/new_category/extra'),undefined);
  assert.equal(filterQuery('?new_field=1&unknown=2'),'?new_field=1');
  assert.equal(filterQuery('?month=current&status=missing&limit=120&view=all&page=3&reset=1&location=River&location=Pond'),'?month=current&status=missing&location=River&location=Pond');
  assert.equal(filterQuery('?limit=60'), '');
  assert.equal(filterQuery('?status=all&variation=missing&limit=60'), '?status=all&variation=missing');
  assert.equal(categoryOf('/collections/diy'),'diy');
  assert.equal(categoryOf('/collections/unknown'),undefined);
  const prefix='acnh-tracker:filters:install:1:';
  function browser(path, category, stored, options={}) {
    const url = new URL('http://tracker.test'+path), events={}, classes=new Set(), redirects=[];
    const records={...stored};
    const link = href => ({href:new URL(href,url).href,dataset:{}});
    const links=[link('/collections/fish'),link('/collections/bugs'),link('/collections/fish?q=Anchovy&month=all'),link('https://other.test/collections/fish')];
    global.location={href:url.href,origin:url.origin,protocol:url.protocol,replace(value){assert(classes.has('collection-redirect'));redirects.push(value);}};
    global.localStorage={getItem:k=>records[k],setItem:(k,v)=>records[k]=v};
    const cookies=new Map();
    global.document={documentElement:{classList:{add:k=>classes.add(k)}},addEventListener:(name,fn)=>events[name]=fn,querySelectorAll:()=>links,
      get cookie(){return [...cookies.values()].join('; ');},set cookie(value){const pair=value.split(';')[0];cookies.set(pair.split('=')[0],pair);}};
    global.window={addEventListener:(name,fn)=>events[name]=fn};
    start({filterInstall:'install',filterUser:'1',filterSchema:JSON.stringify(schema),filterCategory:category,clockMode:'manual',clockZone:'UTC',...options});
    events.DOMContentLoaded?.();
    return {links,records,redirects,classes,events,save:window.acnhCollectionPreferences?.save};
  }
  for(const cat of ['fish','bugs','deepsea','fossil','art','diy','garden']){
    const query=cat==='fish'?'?month=current&status=missing':'?status=missing';
    const b=browser('/collections/'+cat,cat,{[prefix+cat]:query});
    assert.deepEqual(b.redirects,['http://tracker.test/collections/'+cat+query]);
    assert(b.classes.has('collection-redirect'));
    const fresh=browser('/collections/'+cat,cat,{});
    assert.deepEqual(fresh.redirects,[]); // Server renders the default directly.
    const savedAll=browser('/collections/'+cat,cat,{[prefix+cat]:'?status=all'});
    assert.deepEqual(savedAll.redirects,['http://tracker.test/collections/'+cat+'?status=all']);
    const explicit=browser('/collections/'+cat+query,cat,{[prefix+cat]:'?status=owned'});
    assert.equal(explicit.redirects.length,0);
    assert.equal(explicit.records[prefix+cat],query);
  }
  let b=browser('/',null,{[prefix+'fish']:'?status=missing&month=current',[prefix+'bugs']:'?status=owned','acnh-tracker:filters:install:2:fish':'?status=all'});
  assert.equal(b.links[0].href,'http://tracker.test/collections/fish?status=missing&month=current');
  assert.equal(b.links[1].href,'http://tracker.test/collections/bugs?status=owned');
  assert.equal(b.links[2].href,'http://tracker.test/collections/fish?q=Anchovy&month=all');
  assert.equal(b.links[3].href,'https://other.test/collections/fish');
  b.save('/collections/fish?status=owned&limit=60');
  assert.equal(b.links[0].href,'http://tracker.test/collections/fish?status=owned');
  assert.equal(b.records[prefix+'fish'],'?status=owned');
  b=browser('/collections/fish?status=missing&month=current','fish',{}, {clockMonth:String(new Date().getUTCMonth()===0?12:new Date().getUTCMonth())});
  assert.equal(b.redirects.length,1);assert(b.classes.has('collection-redirect'));
  const missing=browser('/collections/fish','fish',{[prefix+'fish']:'?status=owned'},{filterSchema:undefined});
  assert.deepEqual(missing.redirects,[]);
  assert.equal(missing.records[prefix+'fish'],'?status=owned');
  console.log('Collection preferences: early restoration, all seven categories, explicit URL precedence, account isolation, navigation, pagination exclusion and clock correction passed');

  for (const key of ['location', 'localStorage', 'document', 'window']) delete global[key];
}

function today() {
  const {normalize,rowsFor,recommendationsFor}=require('../app/static/today.js');
  assert.deepEqual(normalize({order:['catch','catch','bogus'],hidden:['season','bad'],open:[]}),{order:['catch','today','upcoming','shopping','season','leaving'],hidden:['season']});
  const fish={name:'Fish',schedule:Array.from({length:12},(_,i)=>i===11?[[1260,1440],[0,240]]:[]),leaving:Array.from({length:12},(_,i)=>i===11)};
  const events=[{name:'Ornaments',start:'2026-12-15',end:'2027-01-06',group:'season'},{name:'New Year',start:'2027-01-01',end:'2027-01-01',group:'island'},{name:'Too far',start:'2027-01-08',end:'2027-01-08',group:'shopping'}];
  const model={events,critters:[fish]};
  assert.equal(rowsFor(model,'2026-12-31').leaving.length,1);
  assert.deepEqual(rowsFor(model,'2026-12-31').upcoming.map(e=>e.name),['New Year']);
  assert.equal(rowsFor(model,'2027-01-01').today[0].name,'New Year');
  assert.equal(rowsFor(model,'2027-01-01').season[0].name,'Ornaments');
  assert.equal(rowsFor(model,'2027-01-01').leaving.length,0);
  console.log('Island Today browser logic passed');

  // Fixture rankings for December; production values come from Python.
  const make=(name,months,rarity,windows=[[0,1440]],category='fish')=>({name,months,rarity,category,rarity_rank:({Unknown:0,Common:1,Rare:5,'Very Rare':6})[rarity],season_remaining:Array(12).fill(({111111111111:12,'000000000001':0,'100000000001':1,'110000000001':2})[months]??0),schedule:[...months].map(v=>v==='1'?windows:[]),hours_by_month:Array(12).fill('9 PM - 4 AM')});
  const candidates={critters:[make('Year-round','111111111111','Very Rare'),make('Leaving common','000000000001','Common'),make('Leaving rare','000000000001','Rare'),make('Wrap','100000000001','Very Rare'),make('Later','000000000001','Very Rare',[[1260,1440],[0,240]]),make('Out of season','000000000010','Very Rare'),make('Sea late','000000000001','Unknown',[[1260,1440],[0,240]],'deepsea'),make('Sea ended','000000000001','Unknown',[[240,540]],'deepsea')]};
  let rec=recommendationsFor(candidates,'2026-12-05',600);
  assert.deepEqual(rec.fish.map(i=>i.name),['Leaving rare','Leaving common','Wrap']);
  assert.deepEqual(rec.fish.map(i=>i.months_left),[0,0,1]);
  assert.deepEqual(new Set(rec.deepsea.map(i=>i.catch_status)),new Set(['Later today','Hours ended today']));
  assert.ok(rec.deepsea.every(i=>i.catch_hours));
  assert.equal(recommendationsFor(candidates,'2026-12-05',1260).fish[0].name,'Later');
  assert.equal(rec.bugs.length,0);
  console.log('Merged dashboard ranking and fallback passed');

  const yearly=Array.from({length:3},(_,i)=>make('Year '+i,'111111111111','Rare'));
  const seasonal=[make('Ended','000000000001','Rare',[[240,540]]),make('Later','100000000001','Rare',[[1260,1440],[0,240]]),make('Now','110000000001','Common')];
  rec=recommendationsFor({critters:[...yearly,...seasonal]},'2026-12-05',600);
  assert.deepEqual(rec.fish.map(i=>i.name),['Now','Later','Ended']);
  assert.deepEqual(rec.fish.map(i=>i.catch_status),['Available now','Later today','Hours ended today']);
  assert.deepEqual(recommendationsFor({critters:[...yearly,seasonal[0]]},'2026-12-05',600).fish.map(i=>i.name),['Ended','Year 0','Year 1']);
  console.log('Seasonal catches outrank year-round catches even outside catch hours');
}

async function offline() {
  // Exercise the actual DOMContentLoaded handler with a minimal offline browser.
  const fs = require('node:fs');
  const vm = require('node:vm');
  const path = require('node:path');
  const script = fs.readFileSync(path.join(__dirname, '../app/static/app.js'), 'utf8');

  async function run({storageFails = false, pending = false} = {}) {
    const listeners = {};
    const alerts = [];
    const records = {};
    const key = 'acnh-tracker:offline:install:1:pending';
    if (pending) records[key] = JSON.stringify({'fish\u0000Anchovy': {category:'fish', name:'Anchovy', owned:true}});
    const status = {hidden:true};
    const msg = {textContent:''};
    const input = {value: pending ? '0' : '1', name:'have'};
    const button = {disabled:false, classList:{toggle(){}}, setAttribute(){}};
    const card = {dataset:{itemCategory:'fish', itemName:'Anchovy', itemOwned:'0'}, classList:{toggle(){}},
      querySelector(sel) {return sel.includes('input') ? input : button;}};
    const form = {action:'/collection/set', matches(){return true;}, closest(){return card;},
      querySelector(sel){return sel.includes('button') ? button : input;}};
    const document = {body:{dataset:{user:'1', install:'install'}},
      addEventListener(type, cb){listeners[type]=cb;}, querySelector(sel){return sel==='#offline-status' ? status : sel==='#offline-status-message' ? msg : null;},
      querySelectorAll(){return [card];}};
    let fetches = 0;
    const sandbox = {document, window:{addEventListener(){}}, navigator:{onLine:true},
      localStorage:{getItem(k){return records[k] || null;}, setItem(k,v){if(storageFails) throw Error('quota'); records[k]=v;}},
      setInterval(){}, setTimeout(){}, alert(s){alerts.push(s);}, console:{warn(){}},
      FormData:class {}, TypeError, AbortSignal, fetch:async()=>{fetches++; throw new TypeError('offline');}};
    vm.runInNewContext(script, sandbox);
    listeners.DOMContentLoaded();
    await listeners.submit({target:form, preventDefault(){}});
    if (storageFails) {
      assert.equal(card.dataset.itemOwned, '0');
      assert.equal(records[key], undefined);
      assert.equal(alerts.length, 1);
    } else if (pending) {
      assert.equal(JSON.parse(records[key])['fish\u0000Anchovy'].owned, false);
      assert.equal(card.dataset.itemOwned, '0');
      assert.equal(fetches, 0); // pending state is updated instead of bypassed
    } else {
      assert.equal(JSON.parse(records[key])['fish\u0000Anchovy'].owned, true);
      assert.ok(JSON.parse(records[key])['fish\u0000Anchovy'].changed_at > 0);
      assert.equal(card.dataset.itemOwned, '1');
      assert.equal(alerts.length, 0);
    }
  }
  await run({storageFails:true}); await run(); await run({pending:true}); console.log('Offline regression checks passed');
  // The real handler persists variant actions separately from base checkmarks.
  {
    const records={}, requests=[], alerts=[];
    const key='acnh-tracker:offline:install:1:pending';
    const variant='a'.repeat(64), id='gyroid\u0000Aluminoid\u0000'+variant;
    function boot(user,online=false) {
      const listeners={}, events={}, input={value:'1'}, status={hidden:true};
      const button={classList:{toggle(){}},setAttribute(){},textContent:''};
      const form={dataset:{variantId:variant,itemCategory:'gyroid',itemName:'Aluminoid',
        variantLabel:'Blue',variantOwned:'0',changedAt:''},querySelector(s){return s.includes('input')?input:button;}};
      const count={textContent:''}, progress={value:0};
      const document={body:{dataset:{user,install:'install'}},
        addEventListener(t,fn){listeners[t]=fn;},dispatchEvent(){},
        querySelector(s){return s==='meta[name="csrf-token"]'?{content:'csrf'}:s==='#offline-status'?status:s==='[data-variation-count]'?count:s==='#variations progress'?progress:null;},
        querySelectorAll(s){return s.startsWith('form.variation-option')?[form]:[];}};
      const navigator={onLine:online};
      vm.runInNewContext(script,{document,navigator,window:{addEventListener(t,fn){events[t]=fn;}},
        localStorage:{getItem:k=>records[k]||null,setItem(k,v){records[k]=v;}},
        setInterval(){},setTimeout(){},alert:s=>alerts.push(s),AbortSignal,Event:class {},
        FormData:class {constructor(){this.values={};} append(k,v){this.values[k]=v;}},
        fetch:async(url,{body})=>{requests.push({url,...body.values});return {ok:true,json:async()=>({ok:true,owned:body.values.have==='1',changed_at:Number(body.values.changed_at)})};}});
      listeners.DOMContentLoaded();
      return {form,input,button,count,progress,navigator,events,
        submit:()=>listeners.submit({target:form,preventDefault(){}})};
    }
    let first=boot('1');
    await first.submit();
    assert.equal(first.form.dataset.variantOwned,'1'); assert.equal(first.count.textContent,'1 / 1');
    let saved=JSON.parse(records[key])[id];
    assert.equal(saved.owned,true); assert.equal(saved.variant_id,variant);
    assert.ok(saved.changed_at>0); assert.equal(requests.length,0);
    let other=boot('2'); assert.equal(other.form.dataset.variantOwned,'0');
    let reopened=boot('1'); assert.equal(reopened.form.dataset.variantOwned,'1');
    await reopened.submit(); assert.equal(reopened.form.dataset.variantOwned,'0');
    const stamp=JSON.parse(records[key])[id].changed_at;
    assert.ok(stamp>saved.changed_at);
    reopened.navigator.onLine=true; await reopened.events.online();
    assert.equal(requests.length,1); assert.equal(requests[0].url,'/collection/variation');
    assert.equal(requests[0].offline_user,'1'); assert.equal(requests[0].offline_install,'install');
    assert.equal(requests[0].variant_id,variant); assert.equal(requests[0].changed_at,String(stamp));
    assert.equal(requests[0].have,'0'); assert.deepEqual(JSON.parse(records[key]),{});
    assert.equal(alerts.length,0);
  }
  // Base-item controls retain the special action labels and shared ARIA state.
  {
    const labels = {
      fish:['+ Mark collected','✓ Collected'], miles:['○ Incomplete','✓ Complete'],
      villagers:['+ Mark met','✓ Met'], special_npcs:['+ Mark met','✓ Met'],
      construction:['+ Mark built','✓ Built'], house_exteriors:['+ Mark used','✓ Used'],
      paradise:['+ Mark complete','✓ Complete']
    };
    const records={}, cards=[], inputs=[], buttons=[];
    const prefix='acnh-tracker:offline:install:1:';
    const pending={};
    for (const [category,pair] of Object.entries(labels)) {
      for (const owned of [false,true]) {
        const name=category+String(owned), input={value:''}, attrs={};
        const button={classList:{toggle(cls,value){attrs[cls]=value;}},setAttribute(k,v){attrs[k]=v;},textContent:'',attrs};
        const card={dataset:{itemCategory:category,itemName:name,itemOwned:'0'},classList:{toggle(){}},
          querySelector(s){return s.includes('input')?input:button;}};
        cards.push(card); inputs.push(input); buttons.push(button);
        pending[category+'\u0000'+name]={category,name,owned,changed_at:1};
      }
    }
    records[prefix+'pending']=JSON.stringify(pending);
    const doc={body:{dataset:{user:'1',install:'install',cardActions:JSON.stringify(labels)}},addEventListener(type,fn){if(type==='DOMContentLoaded')this.start=fn;},
      querySelector(){return null;},querySelectorAll(s){return s.startsWith('.item-card')?cards:[];}};
    vm.runInNewContext(script,{document:doc,window:{addEventListener(){}},navigator:{onLine:false},
      localStorage:{getItem:k=>records[k]||null,setItem(k,v){records[k]=v;}},setInterval(){},setTimeout(){}});
    doc.start();
    let index=0;
    for (const pair of Object.values(labels)) {
      for (const owned of [false,true]) {
        assert.equal(buttons[index].textContent,pair[Number(owned)]);
        assert.equal(buttons[index].attrs['aria-pressed'],String(owned));
        assert.equal(buttons[index].attrs.collected,owned);
        assert.equal(inputs[index].value,owned?'0':'1');
        index++;
      }
    }
  }
  // Failed live filtering restores the cached category once, not per card.
  {
    const prefix='acnh-tracker:offline:install:1:', key=prefix+'diy';
    const records={}, reads=[], listeners={};
    const cards=Array.from({length:924},(_,i)=>({dataset:{itemCategory:'diy',itemName:'Recipe '+i,itemOwned:'0'},
      classList:{toggle(){}},querySelector(){return null;}}));
    const filters={action:'/collections/diy',addEventListener(type,fn){listeners['filter-'+type]=fn;}};
    const results={setAttribute(){}};
    const document={body:{dataset:{user:'1',install:'install'}},addEventListener(type,fn){listeners[type]=fn;},
      querySelector(s){return s.startsWith('#filters[')?filters:s==='#collection-results'?results:null;},
      querySelectorAll(s){return s.startsWith('.item-card')?cards:[];}};
    vm.runInNewContext(script,{document,window:{addEventListener(){}},navigator:{onLine:false},
      location:{origin:'http://tracker.test',pathname:'/collections/diy'}, URL,
      localStorage:{getItem(k){reads.push(k);return records[k]||null;},setItem(k,v){records[k]=v;}},
      setInterval(){},setTimeout(){},clearTimeout(){},AbortController,
      FormData:class {entries(){return [];}},
      console:{warn(){}},fetch:async()=>{throw new Error('offline');}});
    listeners.DOMContentLoaded();
    records[key]=JSON.stringify({'Recipe 0':true,'Recipe 923':true});
    reads.length=0;
    listeners['filter-submit']({preventDefault(){}});
    // Await the rejected fetch and its catch/finally microtasks.
    await Promise.resolve(); await Promise.resolve(); await Promise.resolve();
    assert.equal(reads.filter(k=>k===key).length,1);
    assert.equal(cards[0].dataset.itemOwned,'1');
    assert.equal(cards[923].dataset.itemOwned,'1');
    assert.equal(cards[1].dataset.itemOwned,'0');
  }
  // The startup snapshot should serialize a category only once, not once per card.
  {
    const cards = Array.from({length:924},(_,i)=>({dataset:{itemCategory:'diy',itemName:'Recipe '+i,itemOwned:i%2?'1':'0'}}));
    const writes=[], records={'acnh-tracker:offline:install:1:diy':JSON.stringify({'Previously cached':true})};
    const doc={body:{dataset:{user:'1',install:'install'}},addEventListener(type,cb){if(type==='DOMContentLoaded')this.start=cb;},querySelector(){return null;},querySelectorAll(){return cards;}};
    vm.runInNewContext(script,{document:doc,window:{addEventListener(){}},navigator:{onLine:true},localStorage:{getItem:k=>records[k]||null,setItem(k,v){writes.push(k);records[k]=v;}},setInterval(){},setTimeout(){}});
    doc.start();
    assert.deepEqual(writes,['acnh-tracker:offline:install:1:diy']);
    const cache=JSON.parse(records[writes[0]]);
    assert.equal(Object.keys(cache).length,925);
    assert.equal(cache['Recipe 1'],true);
    assert.equal(cache['Recipe 0'],false);
    assert.equal(cache['Previously cached'],true);
    console.log('Batch collection cache regression passed');
  }
}

(async () => {
  clock();
  collection_preferences();
  today();
  await offline();
})().catch(error => { console.error(error); process.exitCode = 1; });
