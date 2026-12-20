import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";
import test from "node:test";

// A fee change for many students from a date (v219, v220). Made-up students only.
// The rules are read from the page together with the app's own getSlotsForStudent, so "the fee on a day" below
// is what Classes, Payments and Reports read — not a copy of the rule written for the test.
const html=readFileSync("index.html","utf8");
const rules=html.split('<script id="fee-raise-code">')[1].split("</script>")[0];
const reader=html.match(/\nfunction getSlotsForStudent\(s,dateStr\)\{[\s\S]*?\n\}\n/);
assert.ok(reader,"getSlotsForStudent not found in index.html");
const api=vm.runInNewContext(reader[0]+rules+"\n;({getSlotsForStudent,feeDayBefore,feeIsDate,feeRound,feeRaised,feeHistoryUpTo,feeRaisePlan,feeRaiseApply,feeFields,feeScheduleEdit,feeStartsUnticked,feeLessonFixes})");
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
  assert.deepEqual(p.rows.map(r=>[r.id,r.state,r.why]),[["s1","ok",""],["s2","ok",""],["last","ok",""],["z","blocked","no-fee"],["later","ok",""]]);
  // a different fee already typed for February (v223): listed and ticked like everyone else; every class from
  // the start day costs the fee of the day before, raised — February's 40,000 becomes 35,000 × 1.25
  assert.deepEqual([p.rows[4].how,p.rows[4].hold,p.rows[4].holdFrom],["later","",""]);
  assert.deepEqual(p.rows[4].slots.map(x=>[x.now,x.next]),[[40000,43750]]);
  assert.deepEqual(p.rows.slice(0,3).map(r=>[r.how,r.hold,r.parts]),[["split","",[]],["split","",[]],["split","",[]]]);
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
  assert.deepEqual([again.state,again.why],["blocked","already"]);            // same percentage: nothing to write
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
  // an earlier start than a fee change already set (v223): every class from the earlier start costs the fee of
  // the day before it, raised — January's 50,000 already is, so it stays
  const dec=api.feeRaisePlan([once],{...OPT,from:"2026-12-20"}).rows[0];
  assert.deepEqual(plain([dec.state,dec.how,dec.hold,dec.holdFrom]),["ok","later","",""]);
  assert.deepEqual(plain(dec.parts),[{from:"2026-12-20",until:"2026-12-31",slots:[{sched:"Mon 16:00",dur:1,old:40000,next:50000}]}]);
  assert.deepEqual(plain(dec.slots),[{sched:"Mon 16:00",dur:1,old:50000,now:50000,next:50000,done:true}]);
  const both=plain(api.feeRaiseApply(once,dec,"2026-12-20"));
  assert.deepEqual([fees(both,"2026-12-19"),fees(both,"2026-12-20"),fees(both,"2026-12-31"),fees(both,JAN)],[[40000],[50000],[50000],[50000]]);
});
// ── a change for another day is already set (v220) ──
// The class time moves on Monday 4 January; the fee is the same before and after.
const moved=(over={})=>one({sched:"Mon 15:45",schedFrom:"2027-01-04",slotHistory:[{until:"2027-01-03",slots:[{sched:"Mon 16:00",dur:1,rate:40000}]}],...over});
test("a timetable change already set for a later day: the days until then and the days from then both get the new fee",()=>{
  const s=moved(),row=api.feeRaisePlan([s],OPT).rows[0];
  assert.deepEqual(plain([row.state,row.why,row.how,row.hold,row.since]),["ok","","later","","2027-01-04"]);
  assert.deepEqual(plain(row.parts),[{from:JAN,until:"2027-01-03",slots:[{sched:"Mon 16:00",dur:1,old:40000,next:50000}]}]);
  assert.deepEqual(plain(row.slots),[{sched:"Mon 15:45",dur:1,old:40000,now:40000,next:50000}]);
  const out=plain(api.feeRaiseApply(s,row,JAN));
  for(let n=0;n<365;n+=1)assert.deepEqual(on(out,day(n)),on(s,day(n)),day(n));                     // all of 2026: as it was
  assert.deepEqual([on(out,JAN),on(out,"2027-01-03")].map(x=>x.map(y=>[y.sched,y.rate])),[[["Mon 16:00",50000]],[["Mon 16:00",50000]]]);
  assert.deepEqual([on(out,"2027-01-04"),on(out)].map(x=>x.map(y=>[y.sched,y.rate])),[[["Mon 15:45",50000]],[["Mon 15:45",50000]]]);
  assert.equal(out.schedFrom,"2027-01-04");
  assert.deepEqual(out.slotHistory.map(x=>x.until),["2026-12-31","2027-01-03"]);
  // a second run for the same day is refused: nothing says what the later timetable cost before
  const again=api.feeRaisePlan([out],OPT).rows[0];
  assert.deepEqual([again.state,again.why,again.hold],["blocked","already",""]);
  assert.equal(api.feeRaiseApply(out,again,JAN),null);
  // the same record without the day of the last change (saved by an app that does not keep it): the cut at the
  // start day, same class before and after at another fee, says it too
  const bare={...out};delete bare.feeFrom;
  assert.deepEqual([api.feeRaisePlan([bare],OPT).rows[0].state,api.feeRaisePlan([bare],OPT).rows[0].why],["blocked","already"]);
  // Undo sees the change
  assert.notEqual(api.feeFields(out),api.feeFields(s));
});
test("a longer class at the same hourly fee gets the same hourly fee raised; a fee typed for the later day is replaced (v223)",()=>{
  const longer=api.feeRaisePlan([moved({dur:1.5,rate:60000})],OPT).rows[0];
  assert.deepEqual([longer.hold,longer.slots[0].next],["",75000]);
  // 50,000 typed for the 4th is already 40,000 × 1.25: it stays, and only the days before are raised
  const typed=moved({rate:50000}),row=api.feeRaisePlan([typed],OPT).rows[0];
  assert.deepEqual(plain([row.state,row.how,row.hold,row.holdFrom,row.slots[0].done]),["ok","later","","",true]);
  const out=plain(api.feeRaiseApply(typed,row,JAN));
  assert.deepEqual([fees(out,"2026-12-31"),fees(out,"2027-01-02"),fees(out,"2027-01-04")],[[40000],[50000],[50000]]);
  // any other fee typed for the 4th is replaced by the fee of the day before, raised
  const other=moved({rate:45000}),o=api.feeRaisePlan([other],OPT).rows[0];
  assert.deepEqual(fees(plain(api.feeRaiseApply(other,o,JAN)),"2027-01-04"),[50000]);
});
test("two changes already set for later days: every period from the start day on gets the new fee",()=>{
  const s=one({sched:"Fri 17:00",schedFrom:"2027-02-01",slotHistory:[
    {until:"2026-11-30",slots:[{sched:"Mon 16:00",dur:1,rate:36000}]},
    {until:"2027-01-10",slots:[{sched:"Mon 16:00",dur:1,rate:40000}]},
    {until:"2027-01-31",slots:[{sched:"Wed 16:00",dur:1,rate:40000},{sched:"Sat 10:00",dur:0.5,rate:20000}]}]});
  const row=api.feeRaisePlan([s],OPT).rows[0];
  assert.deepEqual(plain(row.parts.map(p=>[p.from,p.until,p.slots.map(x=>x.next)])),[[JAN,"2027-01-10",[50000]],["2027-01-11","2027-01-31",[50000,25000]]]);
  assert.equal(row.hold,"");
  const out=plain(api.feeRaiseApply(s,row,JAN));
  assert.deepEqual(out.slotHistory.map(x=>x.until),["2026-11-30","2026-12-31","2027-01-10","2027-01-31"]);
  assert.deepEqual([fees(out,"2026-11-15"),fees(out,"2026-12-31"),fees(out,JAN),fees(out,"2027-01-20"),fees(out,"2027-02-01")],[[36000],[40000],[50000],[50000,25000],[50000]]);
});
test("the timetable changes on the start day itself: included at the same hourly fee, once",()=>{
  const s=one({sched:"Wed 19:30",schedFrom:JAN,slotHistory:[{until:"2026-12-31",slots:[{sched:"Mon 16:00",dur:1,rate:40000}]}]});
  const row=api.feeRaisePlan([s],OPT).rows[0];
  assert.deepEqual(plain([row.state,row.how,row.parts]),["ok","live",[]]);
  const out=plain(api.feeRaiseApply(s,row,JAN));
  assert.deepEqual([on(out,"2026-12-31"),on(out,JAN)].map(x=>x.map(y=>[y.sched,y.rate])),[[["Mon 16:00",40000]],[["Wed 19:30",50000]]]);
  assert.deepEqual(out.slotHistory,s.slotHistory);assert.equal(out.schedFrom,JAN);
  assert.deepEqual([api.feeRaisePlan([out],OPT).rows[0].state,api.feeRaisePlan([out],OPT).rows[0].why],["blocked","already"]);
  // the same record from an app that does not keep the day of the last change: still not twice
  const bare={...out};delete bare.feeFrom;
  assert.deepEqual([api.feeRaisePlan([bare],OPT).rows[0].state,api.feeRaisePlan([bare],OPT).rows[0].why],["blocked","already"]);
});
// ── v223: a later timetable saved at the fee from before, after the fee was already changed ──
// The fee was raised from 1 January by an app that kept no day of the change (v219), and the class was then moved
// to Monday 4 January in the student's own window, where the new length was counted at Settings' rate: the days
// up to 3 January have the new fee and the Mondays from the 4th the old one.
const movedAfter=(over={})=>{
  const s=raise(two({extraSlots:[]}));delete s.feeFrom;
  const ed=plain(api.feeScheduleEdit(s,[{sched:"Mon 16:00",dur:1.5,rate:60000}],"2027-01-04","2026-12-18"));
  return {...s,slotHistory:ed.slotHistory,schedFrom:ed.schedFrom,sched:"Mon 16:00",dur:1.5,rate:60000,...over};
};
test("a later timetable at the fee from before, after the fee was changed from the start day: only that timetable is raised",()=>{
  const s=movedAfter();
  assert.deepEqual([fees(s,"2026-12-31"),fees(s,"2027-01-02"),fees(s,"2027-01-04")],[[60000],[75000],[60000]]);
  const row=api.feeRaisePlan([s],OPT).rows[0];
  assert.deepEqual(plain([row.state,row.why,row.how,row.hold]),["ok","","later",""]);
  assert.deepEqual(plain(row.parts),[{from:JAN,until:"2027-01-03",slots:[{sched:"Tue 17:00",dur:1.5,old:75000,next:75000,done:true}]}]);
  assert.deepEqual(plain(row.slots),[{sched:"Mon 16:00",dur:1.5,old:60000,now:60000,next:75000}]);
  const out=plain(api.feeRaiseApply(s,row,JAN));
  for(let n=0;n<365;n+=1)assert.deepEqual(on(out,day(n)),on(s,day(n)),day(n));                     // all of 2026: as it was
  assert.deepEqual([fees(out,JAN),fees(out,"2027-01-03"),fees(out,"2027-01-04"),fees(out)],[[75000],[75000],[75000],[75000]]);
  assert.equal(out.feeFrom,JAN);
  // and never twice: with the day of the change kept, or without it
  assert.deepEqual([api.feeRaisePlan([out],OPT).rows[0].state,api.feeRaisePlan([out],OPT).rows[0].why],["blocked","already"]);
  const bare={...out};delete bare.feeFrom;
  assert.deepEqual([api.feeRaisePlan([bare],OPT).rows[0].state,api.feeRaisePlan([bare],OPT).rows[0].why],["blocked","already"]);
});
test("v223: the fee already changed from the start day is told apart from a fee typed by hand",()=>{
  // the later timetable at the raised fee, while the days before it were changed too: nothing left to do
  assert.deepEqual((r=>[r.state,r.why])(api.feeRaisePlan([movedAfter({rate:75000})],OPT).rows[0]),["blocked","already"]);
  // a later timetable at yet another fee: set to the fee of the day before, raised; the days already changed stay
  const typed=api.feeRaisePlan([movedAfter({rate:66000})],OPT).rows[0];
  assert.deepEqual(plain([typed.state,typed.hold,typed.parts[0].slots[0].next,typed.slots[0].next]),["ok","",75000,75000]);
  // another percentage: every class from the start day is counted again from the fee of the day before
  const p10=api.feeRaisePlan([movedAfter()],{...OPT,pct:10}).rows[0];
  assert.deepEqual(plain([p10.state,p10.parts[0].slots[0].next,p10.slots[0].next]),["ok",66000,66000]);
});
test("a preview of a later-day student that no longer fits writes nothing",()=>{
  const s=moved(),row=api.feeRaisePlan([s],OPT).rows[0];
  assert.equal(api.feeRaiseApply({...s,rate:45000},row,JAN),null);                                             // the later fee was edited
  assert.equal(api.feeRaiseApply({...s,slotHistory:[{until:"2027-01-03",slots:[{sched:"Mon 16:00",dur:1,rate:38000}]}]},row,JAN),null);   // the earlier fee was
  assert.equal(api.feeRaiseApply({...s,schedFrom:"2027-01-11",slotHistory:[{until:"2027-01-10",slots:s.slotHistory[0].slots}]},row,JAN),null); // the day moved
  assert.equal(api.feeRaiseApply(one(),row,JAN),null);                                                         // no later change any more
  assert.equal(api.feeRaiseApply({...s,schedFrom:JAN},row,JAN),null);
});
test("a timetable and a fee that both change on the start day: the new timetable gets the fee of the day before, raised (v223)",()=>{
  const s=one({sched:"Wed 19:30",rate:45000,schedFrom:JAN,slotHistory:[{until:"2026-12-31",slots:[{sched:"Mon 16:00",dur:1,rate:40000}]}]});
  const row=api.feeRaisePlan([s],OPT).rows[0];
  assert.deepEqual([row.state,row.how],["ok","live"]);
  const out=plain(api.feeRaiseApply(s,row,JAN));
  assert.deepEqual([fees(out,"2026-12-31"),fees(out,JAN)],[[40000],[50000]]);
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
test("400 made-up students, a start day in the middle of their timetable changes: before it nothing differs, from it every class costs the new fee",()=>{
  // v223: every class on every day from the start costs what the same class (same day and time, else the same
  // place, else the first) cost the day before the start, at its own length, changed by the percentage; a class
  // with no fee the day before is raised from its own fee. Written out here, apart from the app's own rule.
  const want=(base,sl,i,opt)=>{
    const b=base.find(x=>String(x.sched||"").trim()===String(sl.sched||"").trim())||base[i]||base[0];
    const br=Number(b&&b.rate)||0;
    if(!(br>0))return api.feeRaised(sl.rate,opt.pct,opt.step,0);
    return api.feeRaised(+b.dur>0&&+sl.dur>0?br/b.dur*sl.dur:br,opt.pct,opt.step,0);
  };
  const r=rng(20270104),from=day(250);let changed=0,later=0;
  for(let i=0;i<400;i++){
    const s=madeUp(r,i),opt={from,pct:[5,10,25,-10][i%4],step:[0,1000][i%2],digits:0},row=api.feeRaisePlan([s],opt).rows[0];
    const out=api.feeRaiseApply(s,row,from);
    assert.equal(row.hold,"");                                             // nobody is held back any more
    if(row.state==="blocked"){assert.equal(out,null);continue;}
    assert.ok(out,s.id+" "+row.state+" "+row.how);
    changed++;if(row.how==="later")later++;
    const base=on(s,day(249));
    for(let n=0;n<250;n++)assert.deepEqual(on(out,day(n)),on(s,day(n)),s.id+" "+day(n));
    for(let n=250;n<420;n++){
      const was=on(s,day(n)),now=on(out,day(n));
      assert.deepEqual(now.map(x=>[x.sched,x.dur]),was.map(x=>[x.sched,x.dur]),s.id+" "+day(n));
      assert.deepEqual(now.map(x=>x.rate),was.map((x,j)=>want(base,x,j,opt)),s.id+" "+day(n));
    }
    const again=api.feeRaisePlan([out],opt).rows[0];                       // the same percentage again: nothing to write
    assert.ok(again.state==="blocked",s.id+" a second run: "+again.state+" "+again.how);
  }
  assert.ok(changed>250&&later>60,"changed "+changed+", with a later change "+later);
});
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
test("a later-day student whose fee did not move in the days before (a free class, or rounding) is still not changed twice",()=>{
  const s=one({rate:55000,sched:"Fri 17:00",schedFrom:"2027-02-01",slotHistory:[{until:"2027-01-31",slots:[{sched:"Fri 17:00",dur:1,rate:0}]}]});
  const row=api.feeRaisePlan([s],OPT).rows[0];
  assert.deepEqual([row.state,row.how,row.hold],["ok","later",""]);
  const out=plain(api.feeRaiseApply(s,row,JAN));
  assert.deepEqual([fees(out,"2027-01-15"),fees(out,"2027-02-01"),out.feeFrom],[[0],[68750],JAN]);      // nothing before to count from: its own fee, once
  assert.deepEqual([api.feeRaisePlan([out],OPT).rows[0].state,api.feeRaisePlan([out],OPT).rows[0].why],["blocked","already"]);
  // another start day is another change
  assert.equal(api.feeRaisePlan([out],{...OPT,from:"2027-03-01"}).rows[0].state,"ok");
});
// ── v224: lessons already recorded from the start day, not yet paid, at the old fee ──
test("recorded unpaid lessons at the fee of the day before take the new fee; paid, typed and cancelled ones keep theirs",()=>{
  const L=(id,date,amt,status="unpaid",dur=1,sid="s1")=>({id,sid,date,amt,status,dur});
  const s=one(),out=raise(s);
  const list=[L("a","2027-01-04",40000),L("b","2027-01-11",40000,"paid"),L("c","2027-01-18",42000),L("d","2027-01-25",40000,"cancelled"),
    L("e","2026-12-28",40000),L("f","2027-01-04",40000,"unpaid",1,"s2"),L("g","2027-01-04",40000,"partial")];
  assert.deepEqual(plain(api.feeLessonFixes(out,list,JAN,25,0,0)),[{id:"a",amt:40000,next:50000}]);
  assert.deepEqual(plain(api.feeLessonFixes(s,list,JAN,25,0,0)),[]);                    // before the change: nothing
  assert.deepEqual(plain(api.feeLessonFixes(out,[L("a","2027-01-04",50000)],JAN,25,0,0)),[]);   // already new: once only
  // a student moved to Monday from the 4th (v223 case): the lesson recorded for the 6th of a Wednesday class before
  const y=one({sched:"Wed 15:00",dur:1.5,rate:75000,schedFrom:"2027-01-13",slotHistory:[{until:"2027-01-12",slots:[{sched:"Wed 14:00",dur:1.5,rate:60000}]}]});
  const yr=api.feeRaisePlan([y],OPT).rows[0],yo=plain(api.feeRaiseApply(y,yr,JAN));
  assert.deepEqual(plain(api.feeLessonFixes(yo,[L("y6","2027-01-06",60000,"unpaid",1.5),L("y20","2027-01-20",60000,"unpaid",1.5)],JAN,25,0,0)),
    [{id:"y6",amt:60000,next:75000},{id:"y20",amt:60000,next:75000}]);
  // a lesson of another length than any class that day is left as it is
  assert.deepEqual(plain(api.feeLessonFixes(out,[L("h","2027-01-04",40000,"unpaid",2)],JAN,25,0,0)),[]);
});
test("Undo compares the five fields the change wrote",()=>{
  const s=two(),out=raise(s);
  assert.notEqual(api.feeFields(out),api.feeFields(s));
  assert.equal(api.feeFields({...out,name:"Renamed",notes:"x"}),api.feeFields(out));      // another field edited: still undoable
  assert.notEqual(api.feeFields({...out,rate:1}),api.feeFields(out));
  assert.equal(out.feeFrom,JAN);assert.notEqual(api.feeFields({...out,feeFrom:"2027-02-01"}),api.feeFields(out));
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
