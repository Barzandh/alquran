// Run with node ios/test-plan.js <bundle>/Prayer.js
const assert = require('node:assert/strict');
const vm = require('node:vm');
const {readFileSync} = require('node:fs');
const plan = vm.runInNewContext(readFileSync(process.argv[2],'utf8')+'\nplan');
const prefs = () => ({method:'MWL',asr:'Standard',highLat:'AngleBased',adj:{},alerts:[
  ...['fajr','dhuhr','asr','maghrib','isha'].map(anchor=>({title:anchor,anchor})),
  {title:'Friday',anchor:'dhuhr',days:[5],offset:-45,silent:true}
]});
const time=Date.parse('2026-11-10T21:00:00Z');
const erbil={lat:36.19,lng:44.01};
const first=plan(prefs(),erbil,time);
assert.equal(first.config.loc.fid,77359);
assert.equal(first.events.length,60);
assert.equal(first.events[0].at,Date.parse('2026-11-11T05:17:00+03:00'));
assert.equal(first.events[4].at,Date.parse('2026-11-11T18:20:00+03:00'));
const friday=first.events.find(e=>e.title==='Friday');
assert(friday.silent && new Date(friday.at).getUTCDay()===5);
const moved=plan(first.config,{lat:35.6748,lng:44.0707},time);
assert.equal(moved.config.loc.fid,900002);
assert.notEqual(moved.events[0].at,first.events[0].at);
assert(moved.events.every(e=>e.body.includes('Dibis')));
assert.equal(plan({...prefs(),muteUntil:-1},erbil,time).events.length,0);
assert.equal(plan(prefs(),null,time).events.length,0);
assert.equal(plan(prefs(),{lat:21.4225,lng:39.8262},time).events.length,60);
// Same destination, different Maghrib times depending on the saved timetable.
for (const [ptSource,minute] of [['kdev','00'],['default','02']]) {
  const r=plan({...prefs(),ptSource,alerts:[{title:'Maghrib',anchor:'maghrib'}]},
    {lat:34.629,lng:45.327},Date.parse('2025-12-31T21:00:00Z'));
  assert.equal(r.config.loc.fid,77398);
  assert.equal(r.events[0].at,Date.parse('2026-01-01T14:'+minute+':00Z'));
}
console.log('Prayer scheduling tests passed');
