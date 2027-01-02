import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";
import test from "node:test";

// Money received ahead of its lessons (v229). Made-up students and amounts only.
// The rules are read from the page, so what is tested is what Payments runs.
const html=readFileSync("index.html","utf8");
const rules=html.split('<script id="advance-code">')[1].split("</script>")[0];
const api=vm.runInNewContext(rules+"\n;({advIsMonth,advList,advUsed,advForMonth,advTotals,advProblem,advPut,advWithout})");
const plain=v=>JSON.parse(JSON.stringify(v));
const DEC="2026-12",JAN="2027-01",FEB="2027-02",NOV="2026-11";
const adv=(over={})=>({id:"a1",month:DEC,amt:45000,note:"",used:"",...over});
const stu=(...advances)=>({id:"s1",name:"Fixture One",sched:"Mon 16:00",dur:1,rate:45000,...(advances.length?{advances}:{})});
const ids=l=>Array.from(l,a=>a.id);          // lists come from the page's own realm: copy them before comparing
const show=(s,m)=>{const v=api.advForMonth(s,m);return{got:ids(v.got),held:ids(v.held),open:ids(v.open),gotAmt:v.gotAmt,heldAmt:v.heldAmt};};

test("a student without the field, or with something else in it, shows nothing",()=>{
  for(const s of [stu(),{...stu(),advances:null},{...stu(),advances:"45000"},{...stu(),advances:{}},null,undefined])
    assert.deepEqual(show(s,DEC),{got:[],held:[],open:[],gotAmt:0,heldAmt:0});
});

test("the month it came in shows it as received; the months after show it as held; earlier months show nothing",()=>{
  const s=stu(adv());
  assert.deepEqual(show(s,NOV),{got:[],held:[],open:[],gotAmt:0,heldAmt:0});
  assert.deepEqual(show(s,DEC),{got:["a1"],held:[],open:[],gotAmt:45000,heldAmt:0});
  assert.deepEqual(show(s,JAN),{got:[],held:["a1"],open:["a1"],gotAmt:0,heldAmt:45000});
  assert.deepEqual(show(s,"2027-12"),{got:[],held:["a1"],open:["a1"],gotAmt:0,heldAmt:45000});     // held until the teacher says it was used
});

test("once used: listed in the month it was used without counting as held, gone from the month after, still where it came in",()=>{
  const s=stu(adv({used:JAN}));
  assert.deepEqual(show(s,DEC),{got:["a1"],held:[],open:[],gotAmt:45000,heldAmt:0});
  assert.deepEqual(show(s,JAN),{got:[],held:["a1"],open:[],gotAmt:0,heldAmt:0});
  assert.deepEqual(show(s,FEB),{got:[],held:[],open:[],gotAmt:0,heldAmt:0});
  const later=stu(adv({used:FEB}));
  assert.deepEqual(show(later,JAN),{got:[],held:["a1"],open:["a1"],gotAmt:0,heldAmt:45000});   // in January it was still held
});

test("several entries add up per month, and entries the page cannot read are left out of the sums",()=>{
  const s=stu(adv(),adv({id:"a2",month:JAN,amt:20000}),adv({id:"a3",month:DEC,amt:10000,used:JAN}),
              {id:"x1",month:"December",amt:5000},{id:"x2",month:DEC,amt:0},{id:"x3",month:DEC,amt:"abc"},null,"text");
  assert.deepEqual(show(s,DEC),{got:["a1","a3"],held:[],open:[],gotAmt:55000,heldAmt:0});
  assert.deepEqual(show(s,JAN),{got:["a2"],held:["a1","a3"],open:["a1"],gotAmt:20000,heldAmt:45000});
  assert.deepEqual(show(s,FEB),{got:[],held:["a1","a2"],open:["a1","a2"],gotAmt:0,heldAmt:65000});
  assert.deepEqual(plain(api.advTotals([s,stu(adv({id:"b1",amt:30000})),stu()],JAN)),{gotAmt:20000,heldAmt:75000});
  assert.deepEqual(plain(api.advTotals([],JAN)),{gotAmt:0,heldAmt:0});
  assert.deepEqual(plain(api.advTotals(null,JAN)),{gotAmt:0,heldAmt:0});
});

test("a month that is not a month asks for nothing",()=>{
  for(const m of ["","2026-13","2026-1","26-12",null,undefined,202612])assert.deepEqual(show(stu(adv()),m),{got:[],held:[],open:[],gotAmt:0,heldAmt:0});
  assert.equal(api.advIsMonth("2026-12"),true);
  assert.equal(api.advIsMonth("2026-00"),false);
});

test("what cannot be saved, and why",()=>{
  const ok={sid:"s1",id:"a1",month:DEC,amt:45000,note:"",used:""};
  assert.equal(api.advProblem(ok),"");
  assert.equal(api.advProblem({...ok,used:DEC}),"");                 // used in the month it came in is allowed
  assert.equal(api.advProblem({...ok,used:JAN}),"");
  assert.equal(api.advProblem({...ok,sid:""}),"student");
  assert.equal(api.advProblem({...ok,month:""}),"month");
  assert.equal(api.advProblem({...ok,month:"2026-13"}),"month");
  for(const amt of [0,-1,"",NaN,Infinity,"abc"])assert.equal(api.advProblem({...ok,amt}),"amount",String(amt));
  assert.equal(api.advProblem({...ok,used:"soon"}),"used");
  assert.equal(api.advProblem({...ok,used:NOV}),"used-before");
  assert.equal(api.advProblem(null),"student");
});

test("adding and changing give a new list and leave the student as it was",()=>{
  const s=stu(),frozen=plain(s);
  const one=api.advPut(s,{id:"a1",month:DEC,amt:"45000",note:"  above the fee  ",used:""});
  assert.deepEqual(plain(one),[{id:"a1",month:DEC,amt:45000,note:"above the fee",used:""}]);
  assert.deepEqual(plain(s),frozen);                                 // nothing written until the caller assigns it
  const kept={id:"x1",month:"December",amt:5000,from:"another version"};
  const t=stu(adv({extra:"kept"}),kept),before=plain(t);
  const two=api.advPut(t,{id:"a1",month:DEC,amt:50000,note:"",used:JAN});
  assert.deepEqual(plain(two),[{id:"a1",month:DEC,amt:50000,note:"",used:JAN,extra:"kept"},kept]);   // unknown parts pass through
  assert.notEqual(two,t.advances);
  assert.deepEqual(plain(t),before);
  assert.deepEqual(plain(api.advPut(t,{id:"a9",month:JAN,amt:1,note:"",used:"not a month"})).at(-1),{id:"a9",month:JAN,amt:1,note:"",used:""});
});

test("removing one entry keeps the others, and removing an unknown id changes nothing",()=>{
  const s=stu(adv(),adv({id:"a2",month:JAN}));
  assert.deepEqual(plain(api.advWithout(s,"a1")).map(a=>a.id),["a2"]);
  assert.deepEqual(plain(api.advWithout(s,"zz")).map(a=>a.id),["a1","a2"]);
  assert.deepEqual(plain(api.advWithout(stu(),"a1")),[]);
  assert.deepEqual(plain(s.advances).map(a=>a.id),["a1","a2"]);
});

test("the rules never name a lesson, a status or a month's figures",()=>{
  // The block is a note beside the ledger. If it ever reads or writes one of these, that is a decision, not a refactor.
  const code=rules.replace(/\/\/.*$/gm,"");
  for(const word of ["lessons","status","calcM","carryM","getOccurrences","materialize","paidT","save("])assert.ok(!code.includes(word),word);
});
