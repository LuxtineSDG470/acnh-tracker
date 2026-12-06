// Exercise the actual DOMContentLoaded handler with a minimal offline browser.
const assert = require('node:assert/strict');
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
    assert.equal(card.dataset.itemOwned, '1');
    assert.equal(alerts.length, 0);
  }
}
(async()=>{await run({storageFails:true}); await run(); await run({pending:true}); console.log('Offline regression checks passed');})().catch(e=>{console.error(e); process.exitCode=1;});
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
