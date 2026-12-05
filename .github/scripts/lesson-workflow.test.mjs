import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import vm from "node:vm";

const source=readFileSync("index.html","utf8").split('<script id="lesson-workflow-code">')[1].split("</script>")[0];
function fixture(bindings={}) {
  const context=vm.createContext({Blob,LANG:"ko",occTimeLabel:()=>"",...bindings});
  vm.runInContext(source,context);
  return context;
}
const units=[{id:"intro",title:"First",start:3,end:9},{id:"review",title:"Review A",start:11,end:12,kind:"review"}];
const event=(status,resume=5)=>({workflow:{progress:[{bookId:"b",edition:"2",unitId:"intro",status,resume}]}});
test("TOC uses real ordered IDs, including review and final boundaries",()=>{
  const f=fixture();
  assert.equal(f.flowToc(JSON.stringify(units))[1].kind,"review");
  assert.throws(()=>f.flowToc(JSON.stringify([units[0],units[0]])));
  assert.throws(()=>f.flowToc('[{"id":"a","title":"A","start":6,"end":5}]'));
  const recommend=(events)=>f.flowRecommend(units,"intro",events,"b","2");
  assert.equal(recommend([event("completed")]).unit.id,"review");
  assert.equal(recommend([event("partial")]).page,5);
  assert.equal(recommend([event("review")]).page,3);
  assert.equal(recommend([event("skip"),event("partial")]).page,5);
  assert.equal(recommend([event("notStarted")]).unit.id,"intro");
  const final=event("completed");final.workflow.progress[0].unitId="review";
  assert.equal(recommend([final]),null);
});
test("prior lessons follow student, time and cancellation on retroactive edits",()=>{
  const lessons=["08:00","11:00","16:00"].map((time,i)=>({id:String(i),sid:"one",date:"2026-12-06",time}));
  lessons.push({...lessons[0],sid:"two",id:"other"});
  const f=fixture({lessons});
  const ids=()=>Array.from(f.flowHistory(lessons[2]),l=>l.id);
  assert.deepEqual(ids(),["1","0"]);
  for(const status of ["cancelpaid","cancelled","deleted"]){lessons[1].status=status;assert.deepEqual(ids(),["0"]);}
  lessons[0].time="17:00";assert.deepEqual(ids(),[]);
});
const facts={actual:[{group:"Reading",text:"A book",summary:"A verified summary",goal:"Retell"}],planned:[{text:"Skipped game"}],progress:[],homework:["Log"],observation:"",topic:"Animals"};
test("notes include confirmed facts, omit skipped items and absent observation",()=>{
  const f=fixture();const text=f.flowNote(facts);
  assert.match(text,/A verified summary/);assert.doesNotMatch(text,/Skipped|Feedback|Retell/);
  assert.match(f.flowNote(facts,"detailed"),/Retell/);assert.doesNotMatch(f.flowNote(facts,"short"),/verified/);
});
test("AI unavailable or failing retains the deterministic note and sends no student text",async()=>{
  const f=fixture();assert.equal((await f.flowAiNote(facts,"standard")).text,f.flowNote(facts));
  let received="";
  f.LanguageModel={availability:async()=>"available",create:async()=>({prompt:async input=>{received=input;throw Error();},destroy(){}})};
  assert.equal((await f.flowAiNote(facts,"standard")).ai,false);
  assert.doesNotMatch(received,/A book|Animals|verified|Log/);
});
test("stale and failed writes preserve prior record; repeated writes use the same record",()=>{
  const row={id:"a",workflow:{state:"draft"},_u:4};const list=[row];
  const f=fixture({SYNC_VARS:{lessons:()=>list},saveKey:()=>false,ltSaveFailed:()=>"failed"});
  const dialog={flowActive:()=>true},base=JSON.stringify(row.workflow);
  assert.throws(()=>f.flowWrite("lessons",row,"workflow",{},dialog,base),/failed/);
  assert.equal(row.workflow.state,"draft");assert.equal(row._u,4);
  assert.throws(()=>f.flowWrite("lessons",row,"workflow",{},dialog,"other"));
  f.saveKey=()=>true;f.flowWrite("lessons",row,"workflow",{state:"ready"},dialog,base);
  assert.equal(list.length,1);assert.equal(row.workflow.state,"ready");
  assert.throws(()=>f.flowWrite("lessons",row,"workflow",{}, {flowActive:()=>false},JSON.stringify(row.workflow)));
});
test("homework counts actual assignments once and ignores cancelled checks",()=>{
  const lessons=[{id:"one",sid:"s",date:"2026-12-01",time:"10:00",workflow:{homework:["One page"],checks:[]}},
    {id:"two",sid:"s",date:"2026-12-02",time:"10:00",workflow:{homework:[],checks:[{ref:"flow.one.One%20page",result:"done",at:100}]}},
    {id:"other",sid:"t",date:"2026-12-01",workflow:{homework:["Private other assignment"]}}];
  const f=fixture({lessons,homework:[]});
  assert.equal(f.flowHomework("s").length,1);
  assert.equal(f.flowHomework("s")[0].status,"done");
  lessons[1].status="cancelled";assert.equal(f.flowHomework("s")[0].status,"not_started");
  lessons[0].status="deleted";assert.equal(f.flowHomework("s").length,0);
});
