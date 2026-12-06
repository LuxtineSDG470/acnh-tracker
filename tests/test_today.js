const assert=require('node:assert/strict');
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
