const assert = require('node:assert/strict');
const {categoryOf,filterQuery,start} = require('../app/static/collection-preferences.js');
assert.equal(filterQuery('?month=current&status=missing&limit=120&view=all&page=3&reset=1&location=River&location=Pond'),'?month=current&status=missing&location=River&location=Pond');
assert.equal(filterQuery('?limit=60'), '');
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
  start({filterInstall:'install',filterUser:'1',filterCategory:category,clockMode:'manual',clockZone:'UTC',...options});
  events.DOMContentLoaded?.();
  return {links,records,redirects,classes,events,save:window.acnhCollectionPreferences?.save};
}
for(const cat of ['fish','bugs','deepsea','fossil','art','diy']){
  const query=cat==='fish'?'?month=current&status=missing':'?status=missing';
  const b=browser('/collections/'+cat,cat,{[prefix+cat]:query});
  assert.deepEqual(b.redirects,['http://tracker.test/collections/'+cat+query]);
  assert(b.classes.has('collection-redirect'));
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
console.log('Collection preferences: early restoration, all six categories, explicit URL precedence, account isolation, navigation, pagination exclusion and clock correction passed');
