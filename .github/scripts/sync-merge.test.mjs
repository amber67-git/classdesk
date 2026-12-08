import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";
import test from "node:test";

// The rules for one record changed on two devices (D02). Made-up records only.
const html=readFileSync("index.html","utf8");
const src=html.split('<script id="sync-merge-code">')[1].split("</script>")[0];
const api=vm.runInNewContext(src+"\n;({syncVvText,syncVvRead,syncDot,syncDotRead,syncMetaPack,syncMetaOpen,syncMetaTake,syncMetaNext,syncMetaTrim,syncDiff,syncRelation,syncCompare,syncSeen,syncMerge,syncSettle,syncSame,syncStable,syncContent,SYNC_DOTS_MAX,SYNC_DOT_AGE})");
const plain=v=>JSON.parse(JSON.stringify(v));
const DAY=864e5,T0=1765000000000;                      // stamps are times in ms; the tests use ones near a real date
const base={id:"l1",sid:"s1",date:"2026-12-01",notes:"",status:"unpaid",workflow:{topic:"Animals",observation:"",next:"",checks:[]}};
const edit=(rec,more,flow)=>({...rec,...more,workflow:{...rec.workflow,...(flow||{})}});
// A device: the copy it holds, with its stamp and note — edited the way save() does it.
function device(me,rec,u,meta){
  const d={me,rec:plain(rec),u,meta:meta?plain(meta):null};
  d.set=(now,next)=>{                                   // the whole record as it is after the edit
    const n=api.syncMetaNext(d.meta,d.u,now,me,api.syncDiff(d.rec,next),next);
    d.rec=plain(next);d.u=n.u;d.meta=plain(n.meta);return d;
  };
  d.edit=(now,more,flow)=>d.set(now,edit(d.rec,more||{},flow));
  // what applyRemoteRecord does with a copy from the cloud
  d.hear=o=>{
    const rel=api.syncCompare(d.rec,d.u,d.meta,o.rec,o.u,o.meta);
    if(rel==="theirs"){d.rec=plain(o.rec);d.u=o.u;d.meta=plain(o.meta);}
    if(rel==="both"){const m=api.syncMerge(d.rec,d.meta,d.u,o.rec,o.meta,o.u);d.rec={id:d.rec.id,...plain(m.rec)};d.u=m.u;d.meta=plain(m.meta);d.last=m;}
    return rel;
  };
  d.copy=()=>({rec:plain(d.rec),u:d.u,meta:plain(d.meta)});
  return d;
}
const pair=()=>[device("tab",base,1000,null),device("pc",base,1000,null)];
const same=(a,b)=>api.syncSame(api.syncContent(a.rec),api.syncContent(b.rec))&&a.u===b.u&&api.syncSame(a.meta,b.meta);

test("the note survives the trip, and a stale or broken one is not believed",()=>{
  const meta={v:{_:1000,tab:T0,pc:T0-5},w:{_:1000},f:{notes:"tab:"+T0.toString(36),workflow:{topic:"pc:"+(T0-5).toString(36)}}};
  const packed=plain(api.syncMetaPack(T0,meta));
  assert.deepEqual(plain(api.syncMetaOpen(packed,T0)),meta);
  const rec={id:"l1",notes:"x",_a:packed};
  assert.deepEqual(plain(api.syncMetaTake(rec,T0)),meta);
  assert.equal("_a" in rec,false,"the note is taken out of the record");
  // an app before v218 edits the record and sends the old note on: the stamp in it is not the copy's own
  assert.equal(api.syncMetaTake({id:"l1",_a:packed},T0+500),null);
  for(const bad of [undefined,null,"x",42,[],{u:T0},{u:T0,v:"tab"},{u:T0,v:"tab:-1"},{u:T0,v:"tab:zz",w:5},{u:T0,v:"",f:[]},{u:T0,v:"",f:{notes:5}},{u:T0,v:"",f:{notes:"tab"}},{u:T0,v:"",f:{workflow:{topic:7}}}])
    assert.equal(api.syncMetaOpen(bad,T0),null,JSON.stringify(bad));
  assert.deepEqual(plain(api.syncMetaOpen({u:5,v:""},5)),{v:{},w:{},f:{}});
});

test("an edit notes what it contains and which fields it wrote; its stamp is above all of it",()=>{
  const made=api.syncMetaNext(null,0,T0,"tab",[],{id:"n1",notes:"new"});
  assert.deepEqual(plain(made),{u:T0,meta:{v:{tab:T0},w:{},f:{}}},"a record made just now");
  const first=api.syncMetaNext(null,1000,T0,"tab",[["notes"],["workflow","topic"]],{});
  assert.deepEqual(plain(first),{u:T0,meta:{v:{_:1000,tab:T0},w:{_:1000},f:{notes:api.syncDot("tab",T0),workflow:{topic:api.syncDot("tab",T0)}}}});
  // this device's clock is behind the device whose edit it has seen, and behind the copy it replaces
  const late=api.syncMetaNext({v:{pc:T0+9000},w:{},f:{}},T0+9005,T0,"tab",[["notes"]],{});
  assert.equal(late.u,T0+9006);assert.equal(late.meta.v.tab,T0+9006);
  // a change that cannot be told apart counts as every field written now
  const all=api.syncMetaNext(null,1000,T0,"tab",null,{id:"x",_u:1000,notes:"n",status:"paid",_c:[]});
  assert.deepEqual(Object.keys(all.meta.f).sort(),["notes","status"]);
});

test("which fields an edit changed: one level into a field of named values, whole otherwise",()=>{
  const after=edit(base,{status:"paid",extra:{a:1}},{observation:"O",checks:[{ref:"w1"}],deep:{x:{y:1}}});
  delete after.notes;
  assert.deepEqual(plain(api.syncDiff({...base,_u:1,_c:[1]},{...after,_u:2,_a:{},_c:[2]})).sort(),[["extra"],["notes"],["status"],["workflow","checks"],["workflow","deep"],["workflow","observation"]].sort());
  assert.deepEqual(plain(api.syncDiff(edit(base,{},{deep:{x:{y:1}}}),edit(base,{},{deep:{x:{y:2}}}))),[["workflow","deep"]]);
  assert.deepEqual(plain(api.syncDiff({a:{x:1}},{a:"text"})),[["a"]]);
});

test("which copy contains the other",()=>{
  const R=api.syncRelation;
  assert.equal(R(5,{_:1,a:5},6,{_:1,a:5,b:6}),"theirs","made from the copy here");
  assert.equal(R(6,{_:1,a:5,b:6},5,{_:1,a:5}),"mine+","an earlier copy of the one here: the cloud should have this one");
  assert.equal(R(5,{_:1,a:5},6,{_:1,b:6}),"both","written apart, newer stamp there");
  assert.equal(R(6,{_:1,a:6},5,{_:1,b:5}),"both","written apart, older stamp there — it used to be dropped");
  assert.equal(R(9,{_:1,a:5},6,{_:1,a:5,b:6}),"theirs","contains everything here, whatever the stamps say");
  assert.equal(R(5,{_:2,a:5},6,{_:1,a:5}),"mine+");
  // no note on one side (an app before v218, a restored backup): the newer stamp wins, as it always has
  assert.equal(R(5,{a:5},6,null),"theirs");assert.equal(R(5,{a:5},4,null),"mine");
  assert.equal(R(5,null,6,{b:6}),"theirs");assert.equal(R(5,null,4,{b:4}),"mine");
  // the same edits in both (a record only put into a new shape, or merged on two devices): the newer stamp
  assert.equal(R(5,{a:4},6,{a:4}),"theirs");assert.equal(R(6,{a:4},5,{a:4}),"mine+");assert.equal(R(6,{a:4},6,{a:4}),"mine");
});

test("the audit's case: different fields on two devices are both kept, whoever comes back first",()=>{
  for(const first of ["tab","pc"]){
    const [a,b]=pair();
    a.edit(T0,{notes:"Bring the reader"},{observation:"Spoke in full sentences"});
    b.edit(T0+50,{status:"paid"},{topic:"Sea animals"});
    const [x,y]=first==="tab"?[a,b]:[b,a];             // y's copy lands second and is what x hears
    assert.equal(x.hear(y.copy()),"both");
    assert.equal(y.hear(x.copy()),"theirs");
    assert.ok(same(a,b));
    assert.deepEqual(plain(a.rec),{id:"l1",sid:"s1",date:"2026-12-01",notes:"Bring the reader",status:"paid",workflow:{topic:"Sea animals",observation:"Spoke in full sentences",next:"",checks:[]}});
    assert.equal(x.last.conflicts.length,0);assert.equal("_c" in a.rec,false);
  }
});

test("a field both wrote keeps the newer value in use and the other with the record",()=>{
  const [a,b]=pair();
  a.edit(T0,{},{observation:"From the tablet"});b.edit(T0+50,{notes:"Only here"},{observation:"From the computer"});
  a.hear(b.copy());
  assert.equal(a.rec.workflow.observation,"From the computer");assert.equal(a.rec.notes,"Only here");
  assert.deepEqual(plain(a.rec._c),[{p:["workflow","observation"],u:T0,v:"From the tablet",a:api.syncDot("tab",T0),b:api.syncDot("pc",T0+50)}]);
  // the clocks the other way round: still both there
  const [c,d]=pair();
  c.edit(T0+900,{},{observation:"From the tablet"});d.edit(T0+50,{},{observation:"From the computer"});
  c.hear(d.copy());
  assert.equal(c.rec.workflow.observation,"From the tablet");assert.equal(c.rec._c[0].v,"From the computer");
});

test("two devices merging the same two copies get the same record, stamp and note",()=>{
  const [a,b]=pair();
  a.edit(T0,{notes:"A",status:"paid"},{observation:"From A",checks:[{ref:"w1",ok:true}]});
  b.edit(T0+7,{notes:"B"},{observation:"From B",checks:[{ref:"w2",ok:false}],next:"Unit 4"});
  const ca=a.copy(),cb=b.copy();
  assert.equal(a.hear(cb),"both");assert.equal(b.hear(ca),"both");
  assert.ok(same(a,b),JSON.stringify([a.copy(),b.copy()]));
  assert.equal(a.hear(b.copy()),"same");
  // two clocks, one millisecond: the same stamp on two different copies is still two copies
  const [c,d]=pair();c.edit(T0,{notes:"C"});d.edit(T0,{notes:"D"});
  const cc=c.copy(),cd=d.copy();assert.equal(c.hear(cd),"both");assert.equal(d.hear(cc),"both");assert.ok(same(c,d));
  assert.deepEqual([c.rec.notes,c.rec._c[0].v].sort(),["C","D"]);
});

test("typing one field bit by bit against one edit elsewhere puts nothing aside",()=>{
  const [a,b]=pair();
  const sent=[];
  "Spoke in full sentences all lesson".split(" ").forEach((w,i,all)=>{a.edit(T0+i*900,{},{observation:all.slice(0,i+1).join(" ")});sent.push(a.copy());});
  b.edit(T0+100,{},{topic:"Sea animals"});
  // the computer hears every queued copy, one at a time, and merges each
  const back=[];
  for(const c of sent){assert.equal(b.hear(c),"both");assert.equal(b.last.conflicts.length,0);back.push(b.copy());}
  assert.equal(b.rec.workflow.observation,"Spoke in full sentences all lesson");assert.equal(b.rec.workflow.topic,"Sea animals");
  // the tablet hears the merged copies in turn: the first is merged, the rest it already contains or simply takes
  assert.equal(a.hear(back[0]),"both");assert.equal(a.last.conflicts.length,0);
  for(const c of back.slice(1))assert.notEqual(a.hear(c),"both");
  assert.ok(api.syncSame(api.syncContent(a.rec),api.syncContent(b.rec)));assert.equal("_c" in a.rec,false);
});

test("a third device that never had the copy both started from puts nothing aside either",()=>{
  // A writes its own field over and over; B took an early copy and went offline; C only ever had later ones
  const a=device("a",base,1000,null),b=device("b",base,1000,null),c=device("c",base,1000,null);
  a.edit(T0,{mine:"A1"});a.edit(T0+10,{mine:"A2"});b.hear(a.copy());
  a.edit(T0+20,{mine:"A3"});a.edit(T0+30,{mine:"A4"});c.hear(a.copy());
  c.edit(T0+40,{},{topic:"From C"});
  b.edit(T0+50,{notes:"From B"});
  assert.equal(c.hear(b.copy()),"both");
  assert.equal(c.last.conflicts.length,0,JSON.stringify(c.last.conflicts));
  assert.deepEqual([c.rec.mine,c.rec.notes,c.rec.workflow.topic],["A4","From B","From C"]);
});

test("lists are taken whole, never interleaved",()=>{
  const [a,b]=pair();
  a.edit(T0,{},{checks:[{ref:"w1",ok:true}]});b.edit(T0+5,{},{checks:[{ref:"w2",ok:false}]});
  a.hear(b.copy());
  assert.deepEqual(plain(a.rec.workflow.checks),[{ref:"w2",ok:false}]);
  assert.deepEqual(plain(a.rec._c.map(e=>[e.p,e.v])),[[["workflow","checks"],[{ref:"w1",ok:true}]]]);
  const [c,d]=pair();c.edit(T0,{},{checks:[{ref:"w1"}]});d.edit(T0+5,{},{checks:[{ref:"w1"}]});c.hear(d.copy());
  assert.equal("_c" in c.rec,false,"the same list on both sides is no question");
});

test("a field one side cleared and the other rewrote is a question, with the empty side noted",()=>{
  const start={...base,notes:"Old note"};
  const a=device("tab",start,1000,null),b=device("pc",start,1000,null);
  a.edit(T0+50,{notes:""});b.edit(T0,{notes:"New note"});a.hear(b.copy());
  assert.equal(a.rec.notes,"");assert.equal(a.rec._c[0].v,"New note");
  const c=device("tab",start,1000,null),d=device("pc",start,1000,null);
  c.edit(T0,{notes:""});d.edit(T0+50,{notes:"New note"});c.hear(d.copy());
  assert.equal(c.rec.notes,"New note");assert.equal("v" in c.rec._c[0],false,"the other side had emptied the field");
});

test("a field taken out on one device stays out, and a row's place is merged without a question",()=>{
  const start={...base,extra:"x",ord:1};
  const a=device("tab",start,1000,null),b=device("pc",start,1000,null);
  const without={...start};delete without.extra;
  a.set(T0,without);a.edit(T0+1,{ord:3});
  b.edit(T0+5,{notes:"n",ord:7});
  a.hear(b.copy());
  assert.equal("extra" in a.rec,false);assert.equal(a.rec.notes,"n");assert.equal(a.rec.ord,7);assert.equal("_c" in a.rec,false);
});

test("values put aside travel with the record; one settled on a device stays settled",()=>{
  const [a,b]=pair();const c=device("ph",base,1000,null);
  a.edit(T0,{notes:"Tablet"});b.edit(T0+5,{notes:"Computer"});c.edit(T0+6,{},{next:"Unit 2"});
  a.hear(b.copy());b.hear(a.copy());assert.equal(a.rec._c.length,1);
  // the phone, still offline with its own edit, merges the copy that has the value put aside
  const before=a.copy();
  // the teacher keeps what is in use, on the tablet
  const kept=plain(a.rec);api.syncSettle(kept,kept._c[0],"keep");a.set(T0+100,kept);
  assert.equal("_c" in a.rec,false);
  c.hear(before);assert.equal(c.rec._c.length,1,"the phone has not seen it settled yet");
  assert.equal(a.hear(c.copy()),"both");
  assert.equal("_c" in a.rec,false,"settled on the tablet: the phone's older copy does not bring it back");
  assert.equal(a.rec.workflow.next,"Unit 2");assert.equal(a.rec.notes,"Computer");
  assert.equal(c.hear(a.copy()),"theirs");assert.equal("_c" in c.rec,false);
});

test("the note stays small: old and surplus fields fold into w, and that only makes a merge ask",()=>{
  const d=device("tab",base,1000,null);
  d.edit(T0,{notes:"old"});
  d.edit(T0+api.SYNC_DOT_AGE+DAY,{status:"paid"});
  assert.deepEqual(Object.keys(d.meta.f),["status"]);assert.equal(d.meta.w.tab,T0);
  const many={};for(let i=0;i<60;i++)many["k"+i]=i;
  const big=device("tab",base,1000,null);
  for(let i=0;i<60;i++)big.edit(T0+i,{["k"+i]:i});
  assert.equal(Object.keys(big.meta.f).length,api.SYNC_DOTS_MAX);assert.equal(big.meta.w.tab,T0+19);assert.ok("k59" in big.meta.f);
  // a folded field against an edit that has not seen it: asked, not decided
  const a=device("tab",base,1000,null),b=device("pc",base,1000,null);
  a.edit(T0,{notes:"Tablet"});a.meta=plain(api.syncMetaTrim(a.meta,T0+1));assert.deepEqual(a.meta.f,{});
  b.edit(T0+5,{notes:"Computer"});a.hear(b.copy());
  assert.equal(a.rec.notes,"Computer");assert.equal(a.rec._c[0].v,"Tablet");
  // and against a copy that has seen it, the later edit simply stands
  const c=device("ph",a.rec,a.u,a.meta);c.edit(T0+900,{notes:"Phone"});
  const e=device("tab",a.rec,a.u,a.meta);e.edit(T0+950,{status:"paid"});
  e.hear(c.copy());assert.equal(e.rec.notes,"Phone");assert.equal(e.rec.status,"paid");
});

test("choosing: keep what is in use, or take the other value",()=>{
  const e={p:["workflow","observation"],u:5,v:"From the tablet"},gone={p:["notes"],u:5};
  const flow={topic:"Animals",observation:"From the computer"};
  const rec={id:"l1",_u:9,notes:"n",workflow:flow,_c:[e,gone]};
  assert.equal(api.syncSettle(rec,e,"keep"),true);
  assert.equal(rec.workflow.observation,"From the computer");assert.deepEqual(plain(rec._c),[gone]);
  assert.equal(api.syncSettle(rec,e,"other"),false,"already settled");
  const two={id:"l1",notes:"n",workflow:flow,_c:[e,gone]};
  assert.equal(api.syncSettle(two,e,"other"),true);
  assert.equal(two.workflow.observation,"From the tablet");
  assert.equal(flow.observation,"From the computer","the object another screen may hold is not changed in place");
  assert.equal(api.syncSettle(two,gone,"other"),true);
  assert.equal("notes" in two,false,"the other side had emptied the field");assert.equal("_c" in two,false);
});

test("three devices, any order of hearing: they end the same and nothing written is missing",()=>{
  let seed=7;const rnd=n=>{seed=(seed*1103515245+12345)&0x7fffffff;return seed%n;};
  for(let round=0;round<300;round++){
    const ds=[device("a",base,1000,null),device("b",base,1000,null),device("c",base,1000,null)],own={},said=new Set();
    let t=T0,cloud=null;
    for(let i=0;i<30;i++){
      const d=ds[rnd(3)],op=rnd(5);t+=1+rnd(50);
      if(op===0){own[d.me]=d.me+i;d.edit(t,{["f"+d.me]:d.me+i});}
      else if(op===1){said.add(d.me+" said "+i);d.edit(t,{},{observation:d.me+" said "+i});}
      else if(op===2)cloud=d.copy();                    // its copy lands in the cloud, over whatever was there
      else if(cloud&&d.hear(cloud)==="both"&&rnd(2))cloud=d.copy();
    }
    // everyone comes back: each hears what the cloud holds and sends what the app would send — a copy it merged,
    // one the cloud has less of, or (no note to go by) one with a newer stamp — until nobody has anything new
    for(let pass=0,quiet=0;quiet<3;pass++){
      assert.ok(pass<60,"round "+round+": the devices never stopped writing");
      const d=ds[pass%3],was=JSON.stringify([d.copy(),cloud]);
      const rel=cloud?d.hear(cloud):"mine+";
      if(rel==="both"||rel==="mine+"||(rel==="mine"&&d.u>cloud.u))cloud=d.copy();
      quiet=JSON.stringify([d.copy(),cloud])===was?quiet+1:0;
    }
    for(const d of ds){
      assert.ok(same(d,ds[0]),"round "+round+": "+d.me+" differs");
      for(const me in own)assert.equal(d.rec["f"+me],own[me],"round "+round+": "+me+"'s own field");
      const obs=d.rec.workflow.observation;assert.ok(obs===""&&!said.size||said.has(obs),"round "+round+": nobody wrote "+obs);
      for(const e of d.rec._c||[])assert.ok(e.p.join(".")==="workflow.observation"&&said.has(e.v)&&e.v!==obs,"round "+round+": "+JSON.stringify(e));
    }
  }
});

// ── found by an independent review of v218 before it was merged ──
const holds=(d,text)=>JSON.stringify(api.syncContent(d.rec)).includes(JSON.stringify(text));

test("of two edits to one field the one made later is used, whichever copy is the newer one",()=>{
  const [tab,pc]=pair();
  pc.edit(T0,{notes:"pc, written 10:00"});
  tab.edit(T0+5*60e3,{notes:"tablet, written 10:05"});
  pc.edit(T0+10*60e3,{status:"paid"});                   // the pc's copy is the newer one; its text is not
  const t=tab.copy(),p=pc.copy();
  assert.equal(pc.hear(t),"both");assert.equal(tab.hear(p),"both");
  assert.ok(same(tab,pc));
  assert.equal(pc.rec.notes,"tablet, written 10:05");
  assert.deepEqual(plain(pc.rec._c).map(e=>[e.v,e.u]),[["pc, written 10:00",T0]]);    // with the time it was written
  assert.equal(pc.rec.status,"paid");
});

test("three devices that merged the same edits on two ways end with one record",()=>{
  const tab=device("tab",base,1000,null),pc=device("pc",base,1000,null),ph=device("ph",base,1000,null);
  const t1=tab.edit(T0+3000,{notes:"tablet text"}).copy();
  const p1=pc.edit(T0+12000,{notes:"pc text"}).copy();
  ph.hear(t1);
  const t2=tab.edit(T0+20000,{status:"paid"}).copy();
  assert.equal(ph.hear(p1),"both");const phM=ph.copy();
  assert.equal(pc.hear(t2),"both");const pcM=pc.copy();
  assert.equal(tab.hear(phM),"both");const tabM=tab.copy();
  tab.hear(pcM);pc.hear(tabM);pc.hear(tab.copy());tab.hear(pc.copy());ph.hear(pc.copy());
  assert.ok(same(tab,pc)&&same(pc,ph),"the devices hold different copies");
  for(const text of ["tablet text","pc text"])assert.ok(holds(pc,text),text+" is gone");
});

test("the same stamp and the same edits contained, yet another text: every device takes the same one of the two",()=>{
  const note={v:{_:1000,tab:T0,pc:T0+1},w:{_:1000},f:{notes:"pc:"+(T0+1).toString(36)}};
  const x={rec:{...base,notes:"pc text",_c:[{p:["notes"],u:T0,v:"tablet text"}]},u:T0+2,meta:note};
  const y={rec:{...base,notes:"tablet text",_c:[{p:["notes"],u:T0+1,v:"pc text"}]},u:T0+2,meta:note};
  const a=api.syncCompare(x.rec,x.u,x.meta,y.rec,y.u,y.meta),b=api.syncCompare(y.rec,y.u,y.meta,x.rec,x.u,x.meta);
  assert.deepEqual([a,b].sort(),["mine+","theirs"]);     // one keeps its own and sends it again, the other takes it
  assert.equal(api.syncCompare(x.rec,x.u,x.meta,plain(x.rec),x.u,plain(x.meta)),"same");
  assert.equal(api.syncCompare(x.rec,x.u,null,y.rec,y.u,null),"same");                 // without notes: as before v218
});

test("a value put aside stays while a copy that met both edits still has it in the field: nobody chose",()=>{
  const tab=device("tab",base,1000,null),pc=device("pc",base,1000,null),ph=device("ph",base,1000,null);
  const p1=pc.edit(T0+10000,{notes:"pc text"}).copy();
  ph.hear(p1);
  const t1=tab.edit(T0+18000,{notes:"tablet text"}).copy();
  pc.edit(T0+21000,{status:"paid"});
  pc.hear(t1);
  const t2=tab.edit(T0+37000,{notes:"tablet text, corrected"}).copy();
  ph.hear(t1);ph.hear(t2);
  pc.hear(ph.copy());tab.hear(pc.copy());ph.hear(pc.copy());pc.hear(ph.copy());tab.hear(pc.copy());
  assert.ok(same(tab,pc)&&same(pc,ph));
  assert.ok(holds(pc,"pc text"),"the pc's text is in no field and not put aside");
  assert.equal(pc.rec.notes,"tablet text, corrected");
  // The rule itself. Two copies met the edits a ("x") and b ("y") and settled them the other way round (notes
  // folded away, so the copies' stamps decided). Then c, on the copy with "y" in use, wrote "z" over it.
  const e={p:["notes"],u:5,v:"x",a:"a:1",b:"b:2"},other={p:["notes"],u:6,v:"y",a:"b:2",b:"a:1"};
  const M={v:{a:1,b:2,c:9},w:{},f:{notes:"c:9"}},T={v:{a:1,b:2,d:8},w:{},f:{notes:"a:1",t:"d:8"}};
  for(const m of [api.syncMerge({notes:"z",t:"1",_c:[e]},M,50,{notes:"x",t:"2",_c:[other]},T,60),api.syncMerge({notes:"x",t:"2",_c:[other]},T,60,{notes:"z",t:"1",_c:[e]},M,50)]){
    assert.equal(m.rec.notes,"z");                       // written knowing "y"; nobody who wrote it had seen "x" chosen away
    assert.deepEqual(plain(m.rec._c).map(c=>c.v),["x"],"x is in no field and not put aside");
  }
});

test("two entries for the same value put aside: the same one stays whichever copy is called mine",()=>{
  const e1={p:["notes"],u:5,v:"x",a:"a:1",b:"b:2"},e2={p:["notes"],u:9,v:"x",a:"a:1",b:"c:3"};
  const A={notes:"n1",t:"1",_c:[e1]},B={notes:"n1",t:"2",_c:[e2]};
  const M={v:{a:1,b:2,d:50},w:{},f:{t:"d:1e"}},T={v:{a:1,c:3,e:60},w:{},f:{t:"e:1o"}};
  const m1=api.syncMerge(A,M,50,B,T,60),m2=api.syncMerge(B,T,60,A,M,50);
  assert.deepEqual(plain(m1.rec),plain(m2.rec));
  assert.equal(m1.rec._c.filter(e=>e.v==="x").length,1);
});

test("a cover still waiting for its upload is put aside as empty, the way it reads in the cloud",()=>{
  const big="data:application/pdf;base64,"+"A".repeat(200000),dot=(d,u)=>d+":"+u.toString(36);
  const M={v:{_:1000,a:T0},w:{_:1000},f:{pdf:dot("a",T0)}},T={v:{_:1000,b:T0+5},w:{_:1000},f:{pdf:dot("b",T0+5)}};
  const m=api.syncMerge({id:"b1",pdf:big},M,T0,{id:"b1",pdf:"https://files.example/answer.pdf"},T,T0+5);
  assert.equal(m.rec.pdf,"https://files.example/answer.pdf");
  assert.ok(JSON.stringify(m.rec).length<1000,"the file went into the values put aside");
  assert.deepEqual(plain(m.rec._c).map(e=>[e.p,"v" in e]),[[["pdf"],false]]);
  const small="data:image/png;base64,AAAA";                // a small one travels as it is, and is kept
  const n=api.syncMerge({id:"b1",thumb:small},{...M,f:{thumb:dot("a",T0)}},T0,{id:"b1",thumb:"https://files.example/c.png"},{...T,f:{thumb:dot("b",T0+5)}},T0+5);
  assert.equal(n.rec._c[0].v,small);
});

test("a document that is not a record carries no note and does not throw",()=>{
  for(const bad of [null,5,"x",[],true])assert.equal(api.syncMetaTake(bad,5),null);
});
