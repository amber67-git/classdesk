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
test("curriculum weeks cross the month boundary on a Monday",()=>{
  const curriculum=[{id:"wolf",year:2026,month:"DEC",week:1},{id:"next",year:2026,month:"DEC",week:2}];
  const f=fixture({curriculum,CURR_MONTHS:["JAN","FEB","MAR","APR","MAY","JUN","JUL","AUG","SEP","OCT","NOV","DEC"]});
  assert.equal(f.flowWeekFor({date:"2026-11-30"}),"wolf");
  assert.equal(f.flowWeekFor({date:"2026-12-06"}),"wolf");
  assert.equal(f.flowWeekFor({date:"2026-12-07"}),"next");
  curriculum.push({...curriculum[0],id:"duplicate"});
  assert.equal(f.flowWeekFor({date:"2026-12-01"}),"");
});
test("a manual homework edit advances past a check from a faster device",()=>{
  const homework=[{id:"h",sid:"s",assigned:"2026-12-01",status:"not_started",checkedAt:5}];
  const lessons=[{id:"l",sid:"s",date:"2026-12-04",workflow:{checks:[{ref:"h",result:"done",at:300000}]}}];
  const f=fixture({homework,lessons,syncStamp:()=>100});
  homework[0].checkedAt=f.flowCheckStamp("h","s");
  assert.equal(homework[0].checkedAt,300001);
  assert.equal(f.flowHomework("s")[0].status,"not_started");
});
test("a status edited in Reports keeps the reported time; the estimate follows a homework kept in the older list",()=>{
  const homework=[{id:"h",sid:"s",lid:"one",assigned:"2026-12-01",content:"One page",status:"not_started",checkedAt:0}];
  const lessons=[{id:"one",sid:"s",date:"2026-12-01",time:"10:00",workflow:{homework:["One page"],hwPlan:{"One page":{perWeek:3,mins:10}},checks:[]}},
    {id:"two",sid:"s",date:"2026-12-03",time:"10:00",workflow:{homework:[],checks:[{ref:"h",result:"done",at:100,mins:10,by:"parent"}]}}];
  const f=fixture({homework,lessons});
  let list=f.flowHomework("s");
  assert.equal(list.length,1);                                  // the same homework is counted once …
  assert.deepEqual(JSON.parse(JSON.stringify(list[0].plan)),{perWeek:3,mins:10});   // … with its estimate
  assert.equal(list[0].status,"done");assert.equal(list[0].reported.mins,10);
  homework[0].status="in_progress";homework[0].checkedAt=200;  // Reports: the status alone is changed later
  list=f.flowHomework("s");
  assert.equal(list[0].status,"in_progress");
  assert.deepEqual(JSON.parse(JSON.stringify(list[0].reported)),{mins:10,by:"parent"});
  assert.equal(homework[0].reported,undefined);                 // the stored row is not written to
});
test("a break is not part of a default",()=>{
  const f=fixture();
  assert.deepEqual(JSON.parse(JSON.stringify(f.flowTimeReuse({reading:20,break:5}))),{reading:20});
  assert.deepEqual(JSON.parse(JSON.stringify(f.flowTimeDefault({timePlan:{all:{reading:20,break:5}}},"2026-12-01").alloc)),{reading:20});
});
// v213
const statsSrc=readFileSync("index.html","utf8").match(/function flowHwStats\(list\)\{[\s\S]*?\n\}/)[0];
const flowHwStats=vm.runInNewContext(statsSrc+";flowHwStats");
test("homework: completion rate over checked work, review coverage over work given",()=>{
  const list=[...Array(24).fill("done"),...Array(26).fill("in_progress"),...Array(40).fill("incomplete"),...Array(10).fill("not_started")].map(status=>({status}));
  const hw=flowHwStats(list);
  assert.equal(hw.reviewed,90);assert.equal(hw.rate,26.7);assert.equal(hw.coverage,90);assert.equal(hw.doneOfAll,24);
  const more=flowHwStats([...list,{status:"excused"},{status:"cancelled"}]);
  assert.equal(more.eligible,100);assert.equal(more.rate,26.7);assert.equal(more.excused+more.cancelled,2);
  const none=flowHwStats([{status:"not_started"}]);
  assert.equal(none.rate,null);assert.equal(none.coverage,0);
  assert.equal(flowHwStats([]).coverage,null);
});
test("homework checks: incomplete, excused and cancelled are their own statuses; a correction replaces",()=>{
  const lessons=[{id:"one",sid:"s",date:"2026-12-01",time:"10:00",workflow:{homework:["A","B","C"],checks:[]}},
    {id:"two",sid:"s",date:"2026-12-03",time:"10:00",workflow:{homework:[],checks:[
      {ref:"flow.one.A",result:"done",at:100},{ref:"flow.one.B",result:"excused",at:100},{ref:"flow.one.C",result:"notYet",at:100}]}},
    {id:"three",sid:"s",date:"2026-12-05",time:"10:00",workflow:{homework:[],checks:[{ref:"flow.one.A",result:"notYet",at:200}]}}];
  const f=fixture({lessons,homework:[]});
  const by=Object.fromEntries(Array.from(f.flowHomework("s"),h=>[h.content,h.status]));
  assert.deepEqual(by,{A:"incomplete",B:"excused",C:"incomplete"});
  assert.equal(f.flowHomework("s").length,3);
});
test("parent note language is the note's own, not the app's",()=>{
  const f=fixture();
  const en=f.flowNote({...facts,noteLang:"en"});
  assert.match(en,/^Hello, this is Amber!/);assert.match(en,/Thank you!$/);assert.doesNotMatch(en,/[가-힣]/);
  assert.match(f.flowNote(facts),/감사합니다/);
  assert.match(f.flowNote({...facts,noteLang:"ko"},"standard","en"),/Thank you!/);
  const p={...facts,progress:[{status:"partial",name:"WB",title:"Unit 2"},{status:"notStarted",name:"WB",title:"Unit 3"}]};
  assert.match(f.flowNote(p,"standard","en"),/WB · Unit 2 partly done\./);assert.doesNotMatch(f.flowNote(p,"standard","en"),/Unit 3/);
});
test("curriculum weeks in time order; the week key of a date",()=>{
  const curriculum=[{id:"b",year:2026,month:"DEC",week:2},{id:"a",year:2026,month:"NOV",week:4},{id:"x",topic:"No date"},{id:"c",year:2027,month:"JAN",week:1}];
  const f=fixture({curriculum,CURR_MONTHS:["JAN","FEB","MAR","APR","MAY","JUN","JUL","AUG","SEP","OCT","NOV","DEC"]});
  assert.deepEqual(Array.from(f.flowWeeks(),c=>c.id),["a","b","c"]);
  assert.deepEqual({...f.flowWeekKey("2026-12-08")},{year:2026,month:"DEC",week:2});
  assert.deepEqual({...f.flowWeekKey("2027-01-03")},{year:2026,month:"DEC",week:5});   // its Thursday is 31 December
  assert.deepEqual({...f.flowWeekKey("2027-01-04")},{year:2027,month:"JAN",week:1});
});
test("v214 time by area: each minute placed once, the rest unknown; the weekday's default before the student's",()=>{
  const f=fixture();
  const totals=(a,m)=>({...f.flowTimeTotals(a,m)});
  assert.deepEqual(totals({vocab:10,reading:15,speaking:15,workbook:20,main:15,play:15},90),{sum:90,unknown:0,over:0});
  assert.deepEqual(totals({vocab:10,reading:15},90),{sum:25,unknown:65,over:0});
  assert.deepEqual(totals({reading:60,play:40},90),{sum:100,unknown:0,over:10});
  assert.deepEqual(totals({},90),{sum:0,unknown:90,over:0});
  assert.deepEqual({...f.flowTimeClean({vocab:"10",bogus:5,reading:-3,play:12.4,break:5,main:0})},{vocab:10,play:12,break:5});
  const s={timePlan:{all:{reading:30},slots:{tue:{speaking:20}}}};
  assert.equal(f.flowTimeDefault(s,"2026-12-08").from,"slot");assert.deepEqual({...f.flowTimeDefault(s,"2026-12-08").alloc},{speaking:20});
  assert.equal(f.flowTimeDefault(s,"2026-12-10").from,"default");assert.deepEqual({...f.flowTimeDefault(s,"2026-12-10").alloc},{reading:30});
  assert.equal(f.flowTimeDefault({},"2026-12-10"),null);
  assert.deepEqual(Array.from(f.flowTimeAreas({timePlan:{areas:["reading"]}})),["reading","play"]);
  assert.equal(f.flowTimeAreas({}).length,11);assert.ok(!f.flowTimeAreas({}).includes("break"));
});
test("v214 homework time: an estimate only where both numbers are set; in the note only when asked, and called an estimate",()=>{
  const f=fixture();
  const plan=[{perWeek:5,mins:5},{perWeek:6,mins:15},{perWeek:4,mins:10},{perWeek:3,mins:5},{perWeek:2,mins:10}];
  assert.deepEqual({...f.flowHwWeekly(plan)},{week:190,n:5,day:27});
  assert.deepEqual({...f.flowHwWeekly([{perWeek:5,mins:0},{perWeek:0,mins:20},null])},{week:0,n:0,day:0});
  assert.equal(f.flowHwClean({perWeek:0,mins:0,qty:0}),null);
  assert.deepEqual({...f.flowHwClean({perWeek:"3",mins:7.4,qty:2,unit:"books"})},{perWeek:3,mins:7,qty:2,unit:"books"});
  assert.equal(f.flowHwClean({perWeek:3,unit:"hours"}).unit,"");
  const record={...facts,homework:["Vocabulary","Reading log"],hwPlan:{Vocabulary:{perWeek:5,mins:5},"Reading log":{perWeek:6,mins:15}}};
  assert.doesNotMatch(f.flowNote(record,"standard","en"),/min/);
  const en=f.flowNote({...record,hwTimeNote:true},"standard","en"),ko=f.flowNote({...record,hwTimeNote:true},"standard","ko");
  assert.match(en,/• Vocabulary — 5 times a week, about 5 min each/);assert.match(en,/about 115 min a week \(about 16 min a day\)\. These times are estimates/);
  assert.match(ko,/• Reading log — 주 6회, 1회 약 15분/);assert.match(ko,/주 약 115분\(하루 평균 약 16분\)입니다\. 예상 시간/);
  assert.doesNotMatch(f.flowNote({...record,hwTimeNote:true,hwPlan:{Vocabulary:{perWeek:5,mins:0}}},"standard","en"),/min/);
});
test("method tags: filled in from the group and wording, the teacher's choice wins and follows the activity",()=>{
  const f=fixture();
  const auto=item=>JSON.parse(JSON.stringify(f.flowAutoTags(item)));
  assert.deepEqual(auto({group:"Activities",text:"Animal bingo game"}).methods,["play","game"]);
  assert.deepEqual(auto({group:"Speaking",text:"Will it float?"}).methods.includes("experiential"),false);   // key words are read in activities only
  assert.equal(auto({group:"Activities",text:"Wrap a present"}).methods.includes("clt"),false);               // "present" is not a presentation
  assert.equal(f.flowTagsClean({methods:["nope"],skills:[],lang:"fr"}),null);
  assert.deepEqual(JSON.parse(JSON.stringify(f.flowTagsClean({methods:["game","direct","game"],skills:["vocab"],lang:"en"}))),{methods:["direct","game"],skills:["vocab"],lang:"en"});
  const act=(text,tags)=>({group:"Activities",text,...(tags?{tags}:{})});
  const list=[
    {id:"1",sid:"a",date:"2026-12-01",time:"16:00",workflow:{actual:[act("Animal bingo game",{methods:["roleplay"],skills:["speaking"],lang:"en"}),act("Draw a zoo")]}},
    {id:"2",sid:"b",date:"2026-12-02",time:"16:00",workflow:{actual:[act("animal  Bingo game")]}},
    {id:"3",sid:"a",date:"2026-12-03",time:"16:00",workflow:{actual:[]}},
  ];
  const memo=f.flowTagMemo(list);
  assert.equal(f.flowTagsFor(list[1].workflow.actual[0],memo).from,"same");
  assert.equal(f.flowTagsFor(act("Draw a zoo"),memo).from,"auto");
  const st=JSON.parse(JSON.stringify(f.flowTagStats(list)));
  assert.deepEqual([st.lessons,st.acts,st.byTeacher],[2,3,2]);                       // a lesson with nothing ticked is not counted
  assert.deepEqual(st.methods.roleplay,{acts:2,lessons:2});
  assert.equal(st.methods.game,undefined);                                          // the teacher's choice replaces what was filled in
  assert.deepEqual(st.lang,{en:2,mixed:0,ko:0,none:1});
  // The period list can be shorter than the record: what was set earlier still applies.
  assert.equal(JSON.parse(JSON.stringify(f.flowTagStats([list[1]],list))).methods.roleplay.acts,1);
  assert.equal(JSON.parse(JSON.stringify(f.flowTagStats([list[1]]))).methods.roleplay,undefined);
  // What was set applies to later lessons only: an earlier lesson with the same activity keeps what was filled in.
  const early={id:"0",sid:"a",date:"2026-11-24",time:"16:00",workflow:{actual:[act("Animal bingo game")]}};
  const all=[early,...list],m2=f.flowTagMemo(all);
  assert.equal(f.flowTagsFor(early.workflow.actual[0],m2,"2026-11-24 16:00").from,"auto");
  assert.equal(f.flowTagsFor(act("Animal bingo game"),m2,"2026-12-01 16:00").from,"auto");     // not from its own lesson's slot either
  assert.equal(f.flowTagsFor(act("Animal bingo game"),m2,"2026-12-02 16:00").from,"same");
  const s2=JSON.parse(JSON.stringify(f.flowTagStats([early],all)));
  assert.deepEqual([s2.methods.roleplay,s2.methods.game,s2.byTeacher],[undefined,{acts:1,lessons:1},0]);
  // Every tag cleared: back to what the curriculum fills in, and an earlier setting does not come back.
  const reset=JSON.parse(JSON.stringify(f.flowTagsClean({methods:[],skills:[],lang:"",reset:true})));
  assert.deepEqual(reset,{methods:[],skills:[],lang:"",reset:true});
  assert.equal(f.flowTagsClean({methods:[],skills:[],lang:""}),null);
  const cleared={id:"4",sid:"a",date:"2026-12-05",time:"16:00",workflow:{actual:[act("Animal bingo game",reset)]}};
  const m3=f.flowTagMemo([...all,cleared]);
  const own=JSON.parse(JSON.stringify(f.flowTagsFor(cleared.workflow.actual[0],m3,"2026-12-05 16:00")));
  assert.deepEqual([own.from,own.methods],["auto",["play","game"]]);
  assert.equal(f.flowTagsFor(act("Animal bingo game"),m3,"2026-12-09 16:00").from,"auto");
  assert.equal(f.flowTagsFor(act("Animal bingo game"),m3,"2026-12-03 16:00").from,"same");     // before it was cleared
});
test("home learning: an empty box is not stored and not counted, zero is; sources are kept apart",()=>{
  const f=fixture();
  const clean=h=>JSON.parse(JSON.stringify(f.flowHomeClean(h)));
  assert.equal(f.flowHomeClean({readAlone:"",listenMin:null,by:"parent"}),null);
  assert.deepEqual(clean({readAlone:"0",readDays:"45",listenMin:"-5",otherMin:"abc",by:"someone",since:"2026-11-24"}),{readAlone:0,readDays:31,by:"unknown",since:"2026-11-24"});
  assert.deepEqual(clean({note:" read with grandma ",by:"student"}),{note:"read with grandma",by:"student"});
  const st=JSON.parse(JSON.stringify(f.flowHomeStats([
    {date:"2026-12-01",workflow:{home:{readAlone:2,listenMin:30,by:"parent",since:"2026-11-24"}}},
    {date:"2026-12-08",workflow:{home:{readAlone:0,by:"student",since:"2026-12-01"}}},
    {date:"2026-12-15",workflow:{}},
    {date:"2026-12-22"},
  ])));
  assert.deepEqual([st.lessons,st.told,st.days],[3,2,14]);
  assert.deepEqual(st.sum,{readAlone:2,listenMin:30});assert.deepEqual(st.n,{readAlone:2,listenMin:1});
  assert.deepEqual(st.by,{parent:1,student:1,teacher:0,unknown:0});
});
test("0–3 on the goal: not observed is no row, not applicable is no score, the latest follows the lesson date",()=>{
  const f=fixture();
  const clean=r=>JSON.parse(JSON.stringify(f.flowRubricClean(r)));
  assert.equal(f.flowRubricClean({scores:{speaking:"",grammar:null},noticed:["nope"],goal:" "}),null);
  // v219: a goal typed with no score is kept (it used to be dropped without a word) and counts as no rating
  assert.deepEqual(clean({scores:{speaking:"",grammar:null},noticed:["nope"],goal:"x"}),{goal:"x",scores:{},noticed:[]});
  assert.equal(f.flowRubricStats([{date:"2026-12-08",time:"16:00",workflow:{rubric:{goal:"x",scores:{},noticed:[]}}}]).rated,0);
  assert.deepEqual(clean({scores:{speaking:"3",grammar:"na",writing:7,level:2},noticed:["transfer","transfer"],goal:" retell "}),{goal:"retell",scores:{speaking:3,grammar:"na"},noticed:["transfer"]});
  const st=JSON.parse(JSON.stringify(f.flowRubricStats([
    {date:"2026-12-08",time:"16:00",workflow:{rubric:{scores:{speaking:1,grammar:"na"},noticed:["prompt"]}}},
    {date:"2026-12-01",time:"16:00",workflow:{rubric:{scores:{speaking:0,vocabulary:2},noticed:["prompt","transfer"]}}},
    {date:"2026-12-15",time:"16:00",workflow:{}},
  ])));
  assert.deepEqual([st.lessons,st.rated],[3,2]);
  assert.deepEqual(st.areas.speaking,{n:2,counts:[1,1,0,0],na:0,latest:1,date:"2026-12-08"});
  assert.deepEqual(st.areas.grammar,{n:0,counts:[0,0,0,0],na:1,latest:null,date:""});
  assert.equal(st.areas.writing,undefined);
  assert.deepEqual(st.noticed,{prompt:2,transfer:1});
});
test("words: given is met and never known; the next review follows what the student did, by lesson date",()=>{
  const f=fixture();
  const plain=x=>JSON.parse(JSON.stringify(x));
  assert.deepEqual(plain(f.flowWordSplit(" float, Sink ;float.\n boat ")),["float","Sink","boat"]);
  assert.deepEqual(plain(f.flowWordSplit("I think …, because …\nCan you help me?",true)),["I think …, because …","Can you help me?"]);
  assert.deepEqual(plain(f.flowWeekWords({vocab:"float, sink",patterns:"What do you think?",theme:" Discovery "})),{theme:"Discovery",target:["float","sink"],recur:[],patterns:["What do you think?"]});
  assert.deepEqual(plain(f.flowWordsClean([{w:" Float ",r:"own"},{w:"float",r:"miss"},{w:"sink",r:"learned"},{w:"",r:"own"},{w:"Float",r:"use",k:"pattern"}])),[{w:"Float",r:"own"},{w:"Float",r:"use",k:"pattern"}]);
  const L=(date,words,given)=>({sid:"a",date,time:"16:00",workflow:{week:"w",topic:"Float or Sink",words,...(given?{assignment:{words:given}}:{})}});
  const hist=list=>f.flowWordHistory(list),rec=(list,k)=>plain(hist(list).get(k));
  // Given only: met once, nothing checked, due at the next lesson — not on the same day.
  let list=[L("2026-12-01",[],["float","sink"])];
  assert.deepEqual([rec(list,"w:float").met,rec(list,"w:float").checks.length,rec(list,"w:float").stage],[1,0,0]);
  assert.equal(f.flowWordDue(hist(list).get("w:float"),"2026-12-01"),false);
  assert.equal(f.flowWordDue(hist(list).get("w:float"),"2026-12-03"),true);
  // Recalled on their own in the lesson it was first met (immediate recall): still due at the next lesson.
  list=[L("2026-12-01",[{w:"float",r:"own"}],["float"])];
  assert.deepEqual([rec(list,"w:float").stage,rec(list,"w:float").later,rec(list,"w:float").checks[0].delayed],[0,0,false]);
  // Recalled on their own in a later lesson: two weeks; again: a month; with help: stays; not recalled: back to the next lesson.
  list.push(L("2026-12-08",[{w:"Float",r:"own"}]));
  assert.deepEqual([rec(list,"w:float").stage,rec(list,"w:float").next,rec(list,"w:float").met],[1,"2026-12-22",2]);
  assert.equal(f.flowWordDue(hist(list).get("w:float"),"2026-12-15"),false);
  assert.equal(f.flowWordDue(hist(list).get("w:float"),"2026-12-22"),true);
  list.push(L("2026-12-22",[{w:"float",r:"use"}]));
  assert.deepEqual([rec(list,"w:float").stage,rec(list,"w:float").next],[2,"2027-01-21"]);
  list.push(L("2027-01-26",[{w:"float",r:"help"}]));
  assert.deepEqual([rec(list,"w:float").stage,rec(list,"w:float").next],[2,"2027-02-25"]);
  list.push(L("2027-02-25",[{w:"float",r:"miss"},{w:"Can you help me?",r:"own",k:"pattern"}]));
  const last=rec(list,"w:float");
  assert.deepEqual([last.stage,last.next,last.misses,last.lastR,last.first,last.firstAt,last.topic],[0,"",1,"miss","2026-12-01","2026-12-01 16:00","Float or Sink"]);
  assert.equal(rec(list,"p:can you help me").kind,"pattern");
  assert.deepEqual(plain(f.flowWordStats(hist(list),"2027-03-01")),{words:1,patterns:1,checked:2,later:1,missed:1,due:2});
  assert.deepEqual(plain(f.flowWordsDue(hist(list),"2027-03-01").map(r=>r.w)),["Can you help me?","float"]);
  // Two lessons on one day: the later one is a later lesson (the time decides, not only the date).
  list=[{...L("2026-12-01",[{w:"boat",r:"intro"}]),time:"10:00"},L("2026-12-01",[{w:"boat",r:"own"}])];
  assert.deepEqual([rec(list,"w:boat").stage,rec(list,"w:boat").checks[0].delayed,rec(list,"w:boat").next],[1,true,"2026-12-15"]);
  // A lesson without a record, and "introduced", add nothing to the checks.
  list=[{sid:"a",date:"2026-12-01"},L("2026-12-02",[{w:"boat",r:"intro"}])];
  assert.deepEqual([hist(list).size,rec(list,"w:boat").checks.length,rec(list,"w:boat").met],[1,0,1]);
});
test("words: a word as long as Weekly print allows keeps one history; every result picked is kept",()=>{
  const f=fixture();
  const plain=x=>JSON.parse(JSON.stringify(x));
  // Weekly print allows 100 characters. The check must land on the word that was given, not on a cut copy of it.
  const long="a".repeat(40)+" "+"b".repeat(59);
  assert.equal(long.length,100);
  assert.equal(plain(f.flowWordsClean([{w:long,r:"own"}]))[0].w,long);
  assert.equal(plain(f.flowWordSplit(long))[0],long);
  const list=[{sid:"a",date:"2026-12-01",time:"16:00",workflow:{assignment:{words:[long]}}},{sid:"a",date:"2026-12-08",time:"16:00",workflow:{words:[{w:long,r:"own"}]}}];
  const hist=f.flowWordHistory(list);
  assert.equal(hist.size,1);
  assert.deepEqual([hist.get("w:"+long).met,hist.get("w:"+long).checks.length,hist.get("w:"+long).stage],[2,1,1]);
  // 150 results picked in one lesson (a 100-word list and the week's own words) are all stored.
  const many=Array.from({length:150},(_,i)=>({w:"word"+i,r:"recog"}));
  assert.equal(f.flowWordsClean(many).length,150);
  // The record stops a NEW pick at the limit and keeps what is there; changing one already picked is always allowed.
  assert.equal(f.flowWordRoom(499,false),true);
  assert.equal(f.flowWordRoom(500,false),false);
  assert.equal(f.flowWordRoom(500,true),true);
  assert.equal(f.flowWordsClean(Array.from({length:520},(_,i)=>({w:"w"+i,r:"own"}))).length,500);
});
test("words: a later lesson on the same day is the next lesson; a word at the first step has no date to show",()=>{
  const f=fixture();
  const plain=x=>JSON.parse(JSON.stringify(x));
  const L=(date,time,words)=>({sid:"a",date,time,workflow:{words}});
  const hist=f.flowWordHistory([L("2026-12-01","10:00",[{w:"boat",r:"intro"},{w:"sink",r:"miss"}])]),boat=hist.get("w:boat");
  assert.equal(boat.seenAt,"2026-12-01 10:00");
  assert.equal(f.flowWordDue(boat,"2026-12-01","2026-12-01 10:00"),false);          // not in the lesson it was met in
  assert.equal(f.flowWordDue(boat,"2026-12-01","2026-12-01 16:00"),true);           // the second lesson that day
  assert.deepEqual(plain(f.flowWordsDue(hist,"2026-12-01","2026-12-01 16:00").map(r=>r.w)),["boat","sink"]);
  assert.equal(f.flowWordDue(boat,"2026-12-01"),false);                              // a report has only the day
  assert.equal(f.flowWordDue(boat,"2026-12-02"),true);
  // Introduced or not recalled today: "at the next lesson", never a line with an empty date.
  assert.deepEqual(plain(f.flowWordNext(boat,"2026-12-01")),{k:"lesson",d:""});
  assert.deepEqual(plain(f.flowWordNext(hist.get("w:sink"),"2026-12-01")),{k:"lesson",d:""});
  assert.deepEqual(plain(f.flowWordNext(boat,"2026-12-05")),{k:"lesson",d:""});
  const later=f.flowWordHistory([L("2026-12-01","10:00",[{w:"boat",r:"intro"}]),L("2026-12-03","10:00",[{w:"boat",r:"own"}])]).get("w:boat");
  assert.deepEqual(plain(f.flowWordNext(later,"2026-12-10")),{k:"from",d:"2026-12-17"});
  assert.deepEqual(plain(f.flowWordNext(later,"2026-12-20")),{k:"since",d:"2026-12-17"});
});
