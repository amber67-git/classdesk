import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";
import test from "node:test";

// A fee change for many students from a date (v219). Made-up students only.
// The rules are read from the page together with the app's own getSlotsForStudent, so "the fee on a day" below
// is what Classes, Payments and Reports read — not a copy of the rule written for the test.
const html=readFileSync("index.html","utf8");
const rules=html.split('<script id="fee-raise-code">')[1].split("</script>")[0];
const reader=html.match(/\nfunction getSlotsForStudent\(s,dateStr\)\{[\s\S]*?\n\}\n/);
assert.ok(reader,"getSlotsForStudent not found in index.html");
const api=vm.runInNewContext(reader[0]+rules+"\n;({getSlotsForStudent,feeDayBefore,feeIsDate,feeRound,feeRaised,feeHistoryUpTo,feeRaisePlan,feeRaiseApply,feeFields,feeScheduleEdit,feeStartsUnticked})");
const plain=v=>JSON.parse(JSON.stringify(v));
const on=(s,d)=>plain(api.getSlotsForStudent(s,d));
const fees=(s,d)=>on(s,d).map(x=>x.rate);
const JAN="2027-01-01",OPT={from:JAN,pct:25,step:0,digits:0};
const one=(over={})=>({id:"s1",name:"Fixture One",k:"가상 하나",sched:"Mon 16:00",dur:1,rate:40000,...over});
const two=(over={})=>({id:"s2",name:"Fixture Two",sched:"Tue 17:00",dur:1.5,rate:60000,extraSlots:[{sched:"Sat 10:00",dur:1,rate:30000,freq:"biweekly",biweekFrom:"2026-11-02"}],...over});
const planOf=(list,opt=OPT)=>plain(api.feeRaisePlan(list,opt));
const raise=(s,opt=OPT)=>{const row=api.feeRaisePlan([s],opt).rows[0];return plain(api.feeRaiseApply(s,row,opt.from));};

test("rounding: halves go up, the currency's own places, and a step never rounds a fee away",()=>{
  assert.equal(api.feeRound(37500,1000,0),38000);
  assert.equal(api.feeRound(37499,1000,0),37000);
  assert.equal(api.feeRound(37500,0,0),37500);
  assert.equal(api.feeRound(31250,500,0),31500);
  assert.equal(api.feeRound(28.125,0,2),28.13);
  assert.equal(api.feeRound(28.125,0.5,2),28);
  assert.equal(api.feeRound(28.25,0.5,2),28.5);
  assert.equal(api.feeRound(400,1000,0),400);          // not 0
  assert.equal(api.feeRaised(40000,25,0,0),50000);
  assert.equal(api.feeRaised(30000,25,1000,0),38000);
  assert.equal(api.feeRaised(0,25,0,0),0);
  assert.equal(api.feeRaised(40000,-10,0,0),36000);
  assert.equal(api.feeRaised(33000,10,0,0),36300);      // 33000×1.1 is not exact in floating point
});
test("dates",()=>{
  assert.equal(api.feeDayBefore("2027-01-01"),"2026-12-31");
  assert.equal(api.feeDayBefore("2028-03-01"),"2028-02-29");
  assert.equal(api.feeIsDate("2027-01-01"),true);
  for(const bad of ["","2027-1-1","2027-02-30","2027-13-01","tomorrow",null])assert.equal(api.feeIsDate(bad),false,String(bad));
});
test("the preview: every slot with its fee before and after; who is left out and why",()=>{
  const list=[one(),two(),one({id:"a",archived:true}),one({id:"e",endDate:"2026-12-20"}),one({id:"last",endDate:JAN}),
    one({id:"z",rate:0}),one({id:"later",schedFrom:"2027-02-01",slotHistory:[{until:"2027-01-31",slots:[{sched:"Mon 16:00",dur:1,rate:35000}]}]})];
  const p=planOf(list);
  assert.deepEqual(p.left,{archived:1,ended:1});
  assert.deepEqual(p.rows.map(r=>[r.id,r.state,r.why]),[["s1","ok",""],["s2","ok",""],["last","ok",""],["z","blocked","no-fee"],["later","blocked","later"]]);
  assert.deepEqual(p.rows[0].slots,[{sched:"Mon 16:00",dur:1,old:40000,now:40000,next:50000}]);
  assert.deepEqual(p.rows[1].slots.map(x=>[x.sched,x.old,x.next]),[["Tue 17:00",60000,75000],["Sat 10:00",30000,37500]]);
  assert.deepEqual(planOf([two()],{...OPT,step:1000}).rows[0].slots.map(x=>x.next),[75000,38000]);
  assert.equal(planOf([one()],{...OPT,pct:0}).rows[0].why,"no-change");
});
test("a class paid through an app starts unticked; every line says how the student pays",()=>{
  const list=[one(),one({id:"app",ptype:"apppay"}),one({id:"pre",ptype:"prepay"})];
  assert.deepEqual(planOf(list).rows.map(r=>[r.id,r.ptype,r.state]),[["s1","postpay","ok"],["app","apppay","ok"],["pre","prepay","ok"]]);
  assert.deepEqual(list.map(s=>api.feeStartsUnticked(s)),[false,true,false]);
});
test("after the change every day before the start reads the old fee, every day from it the new one",()=>{
  const s=two(),before=plain(s),out=raise(s);
  assert.deepEqual(s,before);                                   // the record handed in is not touched
  for(const d of ["2026-01-05","2026-12-01","2026-12-17","2026-12-31"])assert.deepEqual(on(out,d),on(s,d),d);
  for(const d of ["2027-01-01","2027-01-02","2027-06-30",undefined])assert.deepEqual(fees(out,d),[75000,37500],String(d));
  assert.equal(out.schedFrom,JAN);
  assert.deepEqual(out.slotHistory.map(h=>h.until),["2026-12-31"]);
  // days, lengths and the every-other-week rhythm are as they were
  assert.deepEqual(on(out).map(x=>[x.sched,x.dur,x.freq,x.biweekFrom]),on(s).map(x=>[x.sched,x.dur,x.freq,x.biweekFrom]));
  assert.equal(out.name,s.name);assert.equal(out.k,s.k);
});
test("a student whose timetable changed earlier keeps that history too",()=>{
  const s=one({sched:"Wed 19:30",rate:45000,schedFrom:"2026-09-01",slotHistory:[{until:"2026-08-31",slots:[{sched:"Mon 16:00",dur:1,rate:40000}]}]});
  const out=raise(s);
  assert.deepEqual(fees(out,"2026-08-15"),[40000]);assert.equal(on(out,"2026-08-15")[0].sched,"Mon 16:00");
  assert.deepEqual(fees(out,"2026-09-01"),[45000]);
  assert.deepEqual(fees(out,"2026-12-31"),[45000]);assert.equal(on(out,"2026-12-31")[0].sched,"Wed 19:30");
  assert.deepEqual(fees(out,JAN),[56250]);
  assert.deepEqual(out.slotHistory.map(h=>h.until),["2026-08-31","2026-12-31"]);
});
test("running it again for the same day counts from the fee before, not from the raised one",()=>{
  const s=two(),once=raise(s);
  const again=planOf([once]).rows[0];
  assert.deepEqual([again.state,again.why],["blocked","no-change"]);          // same percentage: nothing to write
  const p30=planOf([once],{...OPT,pct:30}).rows[0];
  assert.equal(p30.state,"redo");
  assert.deepEqual(p30.slots.map(x=>[x.old,x.now,x.next]),[[60000,75000,78000],[30000,37500,39000]]);
  const twice=plain(api.feeRaiseApply(once,api.feeRaisePlan([once],{...OPT,pct:30}).rows[0],JAN));
  assert.deepEqual(fees(twice,JAN),[78000,39000]);
  assert.deepEqual(fees(twice,"2026-12-31"),[60000,30000]);
  assert.deepEqual(twice.slotHistory,once.slotHistory);                        // no second archive entry
  const zero=plain(api.feeRaiseApply(once,api.feeRaisePlan([once],{...OPT,pct:0}).rows[0],JAN));
  assert.deepEqual(fees(zero,JAN),[60000,30000]);                              // 0 puts the old fee back
  assert.deepEqual(fees(zero,"2026-12-31"),[60000,30000]);
});
test("a later start for a student already changed is an ordinary second change",()=>{
  const once=raise(one()),feb=planOf([once],{...OPT,from:"2027-02-01",pct:10}).rows[0];
  assert.equal(feb.state,"ok");assert.deepEqual(feb.slots.map(x=>[x.old,x.next]),[[50000,55000]]);
  const out=plain(api.feeRaiseApply(once,api.feeRaisePlan([once],{...OPT,from:"2027-02-01",pct:10}).rows[0],"2027-02-01"));
  assert.deepEqual([fees(out,"2026-12-31"),fees(out,"2027-01-15"),fees(out,"2027-02-01")],[[40000],[50000],[55000]]);
  // and an earlier start than a change already set is refused for that student
  assert.equal(planOf([once],{...OPT,from:"2026-12-20"}).rows[0].why,"later");
  assert.equal(api.feeRaiseApply(once,api.feeRaisePlan([once],{...OPT,from:"2026-12-20"}).rows[0],"2026-12-20"),null);
});
test("a timetable that itself changes on the start day is left to the student's own window",()=>{
  const s=one({sched:"Wed 19:30",rate:45000,schedFrom:JAN,slotHistory:[{until:"2026-12-31",slots:[{sched:"Mon 16:00",dur:1,rate:40000}]}]});
  const row=api.feeRaisePlan([s],OPT).rows[0];
  assert.deepEqual([row.state,row.why],["blocked","same-day"]);
  assert.equal(api.feeRaiseApply(s,row,JAN),null);
});
test("a preview that no longer fits the student writes nothing",()=>{
  const s=two(),row=api.feeRaisePlan([s],OPT).rows[0];
  assert.equal(api.feeRaiseApply({...s,extraSlots:[]},row,JAN),null);          // a slot was removed meanwhile
  assert.equal(api.feeRaiseApply(one(),row,JAN),null);                         // another student's line
  assert.equal(api.feeRaiseApply({...s,schedFrom:JAN},row,JAN),null);          // changed from that day meanwhile
});
// A seeded generator: the same made-up ledgers on every run.
function rng(seed){let a=seed>>>0;return ()=>{a=(a+0x6D2B79F5)>>>0;let t=a;t=Math.imul(t^(t>>>15),t|1);t^=t+Math.imul(t^(t>>>7),t|61);return ((t^(t>>>14))>>>0)/4294967296;};}
const day=n=>new Date(Date.UTC(2026,0,1)+n*86400000).toISOString().slice(0,10);
const DAYS=["Mon","Tue","Wed","Thu","Fri","Sat","Sun"];
function madeUp(r,i){
  const slot=()=>({sched:DAYS[Math.floor(r()*7)]+" "+(14+Math.floor(r()*6))+":00",dur:[0.5,1,1.5,2][Math.floor(r()*4)],rate:Math.floor(r()*12)*5000});
  const s={id:"m"+i,name:"Made-up "+i,...slot()};
  if(r()<0.4)s.extraSlots=Array.from({length:1+Math.floor(r()*2)},slot);
  if(r()<0.6){                                                   // earlier timetable changes, sometimes written untidily
    const n=1+Math.floor(r()*3),untils=Array.from({length:n},()=>day(Math.floor(r()*330))).sort();
    if(r()<0.25)untils.reverse();
    s.slotHistory=untils.map(until=>({until,slots:Array.from({length:1+Math.floor(r()*2)},slot)}));
    s.schedFrom=day(200+Math.floor(r()*150));
  }
  return s;
}
test("400 made-up students: no day before the start reads differently, and the archive is read the same way",()=>{
  const r=rng(20270101);let changed=0;
  for(let i=0;i<400;i++){
    const s=madeUp(r,i),tidy={...s,slotHistory:api.feeHistoryUpTo(s)};
    for(let n=0;n<365;n+=3)assert.deepEqual(on(tidy,day(n)),on(s,day(n)),s.id+" "+day(n));
    const opt={from:JAN,pct:[5,10,25,-10][i%4],step:[0,1000][i%2],digits:0},row=api.feeRaisePlan([s],opt).rows[0];
    const out=api.feeRaiseApply(s,row,JAN);
    if(row.state==="blocked"){assert.equal(out,null);continue;}
    changed++;
    for(let n=0;n<365;n+=3)assert.deepEqual(on(out,day(n)),on(s,day(n)),s.id+" "+day(n));           // all of 2026
    for(const d of [JAN,"2027-01-20","2027-12-31",undefined])assert.deepEqual(fees(out,d),plain(row.slots).map(x=>x.next),s.id+" "+d);
    assert.deepEqual(on(out).map(x=>[x.sched,x.dur]),on(s).map(x=>[x.sched,x.dur]));
  }
  assert.ok(changed>250,"only "+changed+" of 400 were changed");
});
test("Undo compares the four fields the change wrote",()=>{
  const s=two(),out=raise(s);
  assert.notEqual(api.feeFields(out),api.feeFields(s));
  assert.equal(api.feeFields({...out,name:"Renamed",notes:"x"}),api.feeFields(out));      // another field edited: still undoable
  assert.notEqual(api.feeFields({...out,rate:1}),api.feeFields(out));
});

// ── editing one student's timetable while a fee set for a later day has not started ──
const slotsOf=s=>plain(api.getSlotsForStudent(s));
const edit=(cur,next,from,today)=>{const e=plain(api.feeScheduleEdit(cur,next,from,today));return {...cur,sched:next[0].sched,dur:next[0].dur,rate:next[0].rate,extraSlots:next.slice(1),slotHistory:e.slotHistory,schedFrom:e.schedFrom,kept:e.kept};};
test("an ordinary timetable edit writes what it always wrote",()=>{
  const cur=one({schedFrom:"2026-09-01",slotHistory:[{until:"2026-08-31",slots:[{sched:"Fri 15:00",dur:1,rate:38000}]}]});
  const next=[{sched:"Wed 19:30",dur:1,rate:42000,freq:"weekly",biweekFrom:""}];
  const e=plain(api.feeScheduleEdit(cur,next,"2026-12-20","2026-12-17"));
  assert.deepEqual(e,{slotHistory:[...cur.slotHistory,{until:"2026-12-19",slots:slotsOf(cur)}],schedFrom:"2026-12-20",kept:false});
  assert.deepEqual(plain(api.feeScheduleEdit(cur,next,"","2026-12-17")),{slotHistory:[],schedFrom:"",kept:false});
  // a change that has already started is not "not yet": an earlier date still moves the start, as before
  const back=plain(api.feeScheduleEdit(cur,next,"2026-08-15","2026-12-17"));
  assert.equal(back.schedFrom,"2026-08-15");assert.equal(back.kept,false);
});
test("moving the class time in December, with January's fee already set: December keeps December's fee",()=>{
  const cur=raise(two());                                        // 60000/30000 until Dec 31, 75000/37500 from Jan 1
  const next=slotsOf(cur);next[0].sched="Thu 18:00";             // the window shows January's fees; only the time is edited
  const out=edit(cur,next,"2026-12-20","2026-12-17");
  assert.equal(out.kept,true);assert.equal(out.schedFrom,JAN);
  assert.deepEqual(on(out,"2026-12-19").map(x=>[x.sched,x.rate]),[["Tue 17:00",60000],["Sat 10:00",30000]]);
  assert.deepEqual(on(out,"2026-12-20").map(x=>[x.sched,x.rate]),[["Thu 18:00",60000],["Sat 10:00",30000]]);
  assert.deepEqual(on(out,"2026-12-31").map(x=>[x.sched,x.rate]),[["Thu 18:00",60000],["Sat 10:00",30000]]);
  assert.deepEqual(on(out,JAN).map(x=>[x.sched,x.rate]),[["Thu 18:00",75000],["Sat 10:00",37500]]);
  assert.equal(on(out,"2026-12-25")[1].freq,"biweekly");
});
test("a fee typed in that same edit applies from the day picked; the other slot still waits for January",()=>{
  const cur=raise(two()),next=slotsOf(cur);next[0].rate=70000;
  const out=edit(cur,next,"2026-12-20","2026-12-17");
  assert.deepEqual(fees(out,"2026-12-19"),[60000,30000]);
  assert.deepEqual(fees(out,"2026-12-20"),[70000,30000]);
  assert.deepEqual(fees(out,JAN),[70000,37500]);
});
test("stopping one of two classes in December: the class that stays keeps its own December fee",()=>{
  const cur=raise(two()),next=slotsOf(cur).slice(1);             // the first slot is dropped; the second moves up
  const out=edit(cur,next,"2026-12-20","2026-12-17");
  assert.deepEqual(on(out,"2026-12-19").map(x=>x.rate),[60000,30000]);
  assert.deepEqual(on(out,"2026-12-20").map(x=>[x.sched,x.rate]),[["Sat 10:00",30000]]);
  assert.deepEqual(on(out,JAN).map(x=>[x.sched,x.rate]),[["Sat 10:00",37500]]);
});
test("a longer class in December takes the fee typed for it, and a new class has no old fee to keep",()=>{
  const cur=raise(one()),next=slotsOf(cur);next[0].dur=1.5;next[0].rate=75000;next.push({sched:"Sat 11:00",dur:1,rate:50000,freq:"weekly",biweekFrom:""});
  const out=edit(cur,next,"2026-12-20","2026-12-17");
  assert.equal(out.kept,false);
  assert.deepEqual(fees(out,"2026-12-19"),[40000]);
  assert.deepEqual(fees(out,"2026-12-20"),[75000,50000]);
  assert.deepEqual(fees(out,JAN),[75000,50000]);
});
test("an edit from the January start, or after it, is an ordinary edit",()=>{
  const cur=raise(one()),next=slotsOf(cur);next[0].sched="Fri 15:00";
  for(const from of [JAN,"2027-01-15"]){
    const out=edit(cur,next,from,"2026-12-17");
    assert.equal(out.kept,false);assert.equal(out.schedFrom,from);
    assert.deepEqual(on(out,"2026-12-31").map(x=>[x.sched,x.rate]),[["Mon 16:00",40000]]);
    assert.deepEqual(on(out,from).map(x=>[x.sched,x.rate]),[["Fri 15:00",50000]]);
    if(from!==JAN)assert.deepEqual(on(out,"2027-01-10").map(x=>[x.sched,x.rate]),[["Mon 16:00",50000]]);
  }
});
test("once January has come, the same edit is an ordinary one again",()=>{
  const cur=raise(one()),next=slotsOf(cur);next[0].sched="Fri 15:00";
  const e=plain(api.feeScheduleEdit(cur,next,"2026-12-20","2027-01-05"));
  assert.equal(e.schedFrom,"2026-12-20");assert.equal(e.kept,false);
});
