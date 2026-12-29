// Level schemes and the vocabulary bank (v226). Made-up students and made-up words only.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";
import test from "node:test";

const html=readFileSync("index.html","utf8");
const block=id=>html.split('<script id="'+id+'">')[1].split("</script>")[0];
const api=vm.runInNewContext(block("level-scheme-code")+"\n"+block("weekly-print-code")+
  "\n;({LS_AF,LS_LEGACY,LS_AF_LEVELS,LS_AF_INFO,LS_AF_PAGES,LS_SKILLS,afOk,afOwn,afLevel,afApply,afUndo,lsLevels,lsMergeMove,VB_FORMAT,vbEntry,vbOcc,vbKey,vbEntryKey,vbPlan,vbCommit,vbExport,vbHistory,vbPackCount,vbEntries,vbOccs,weeklyValidate,weeklyPlan,weeklyScheme})");
const plain=v=>JSON.parse(JSON.stringify(v));
const WHEN="2026-12-29T03:00:00.000Z";
const roster=()=>[{id:"s1",name:"Fixture One",group:"B",lv:{reading:{l:"C.2",was:"B"}},lvLog:[{skill:"reading",from:"B",to:"C.2"}]},{id:"s2",name:"Fixture Two",group:"E"},{id:"s3",name:"Fixture Three"}];
const legacy=(s,skill)=>skill==="overall"?s.group||"":(s.lv&&s.lv[skill]?s.lv[skill].l:"");

test("the A–F scheme is the one of Core §4.3",()=>{
  assert.deepEqual(plain(api.LS_AF_LEVELS),["A","B","C","D","E","F"]);
  assert.deepEqual(plain(api.LS_AF_LEVELS.map(L=>api.LS_AF_INFO[L].words)),[4,6,8,10,10,12]);
  assert.deepEqual(plain(api.LS_AF_LEVELS.map(L=>api.LS_AF_INFO[L].anchor)),["Pre-K","Kindergarten","Grade 1","Grade 2","Grade 3","Grade 4"]);
  assert.deepEqual(plain(api.LS_AF_LEVELS.map(L=>api.LS_AF_INFO[L].band)),["AB","AB","CD","CD","EF","EF"]);
  for(const L of api.LS_AF_LEVELS)assert.equal(api.LS_AF_INFO[L].mix.reduce((a,b)=>a+b),api.LS_AF_INFO[L].words,L+": the mix fills the weekly words");
  assert.deepEqual(plain(api.LS_AF_PAGES),{student:8,homework:2});
  assert.deepEqual(plain(api.lsLevels(api.LS_LEGACY)),["AB","C","DE"]);
  assert.deepEqual(plain(api.lsLevels("something-else")),[]);
});

test("an A–F level is never worked out from an A–E level",()=>{
  const list=roster();
  for(const s of list)for(const k of api.LS_SKILLS)assert.equal(api.afLevel(s,k),"",s.id+" "+k);
  // look-alikes of a record are not a record
  for(const af of ["C",["C"],{lv:{overall:{l:"C"}}},{scheme:"abcde-v1",lv:{overall:{l:"C"}}},{scheme:api.LS_AF,lv:{overall:{l:"G"}}},{scheme:api.LS_AF,lv:{overall:"C"}},{scheme:api.LS_AF,lv:[]}])
    assert.equal(api.afLevel({id:"x",group:"C",af},"overall"),"");
});

test("setting levels changes only the A–F record, and can be taken back exactly",()=>{
  const list=roster(),before=plain(list);
  const r=api.afApply(list,[{id:"s1",skill:"overall",level:"C"},{id:"s1",skill:"writing",level:"B"},{id:"s2",skill:"overall",level:"F"},
    {id:"s3",skill:"overall",level:""},{id:"s9",skill:"overall",level:"A"},{id:"s2",skill:"overall",level:"G"},{id:"s2",skill:"maths",level:"A"}],WHEN,legacy);
  assert.deepEqual(plain(r.changed),[{id:"s1",skill:"overall",from:"",to:"C"},{id:"s1",skill:"writing",from:"",to:"B"},{id:"s2",skill:"overall",from:"",to:"F"}]);
  assert.equal(api.afLevel(list[0],"overall"),"C");
  assert.equal(api.afLevel(list[0],"writing"),"B");
  assert.equal(api.afLevel(list[0],"reading"),"C","a skill without its own level goes by the overall one");
  assert.equal(api.afOwn(list[0],"reading"),"");
  assert.equal(api.afLevel(list[1],"overall"),"F","F is a level of this scheme");
  assert.equal("af" in list[2],false,"a student nothing was set for gets no record");
  // every older field is untouched
  for(const [i,s] of list.entries()){const {af,...rest}=s;assert.deepEqual(plain(rest),before[i]);}
  // what the teacher saw is noted beside the change, and only noted
  assert.equal(list[0].af.lv.overall.legacy,"B");
  assert.equal(list[0].af.log.length,2);
  assert.equal(list[0].af.scheme,api.LS_AF);
  const back=api.afUndo(list,r.undo);
  assert.deepEqual(plain(back),{done:["s1","s2"],skipped:[]});
  assert.deepEqual(plain(list),before);
});

test("taking back leaves alone a student changed again since",()=>{
  const list=roster();
  const first=api.afApply(list,[{id:"s1",skill:"overall",level:"C"},{id:"s2",skill:"overall",level:"D"}],WHEN,legacy);
  api.afApply(list,[{id:"s1",skill:"overall",level:"D"}],"2026-12-30T03:00:00.000Z",legacy);
  const back=api.afUndo(list,first.undo);
  assert.deepEqual(plain(back),{done:["s2"],skipped:["s1"]});
  assert.equal(api.afLevel(list[0],"overall"),"D");
  assert.equal("af" in list[1],false);
});

test("a level can be changed and taken away, and the log keeps the last hundred",()=>{
  const list=roster();
  for(let i=0;i<130;i++)api.afApply(list,[{id:"s3",skill:"overall",level:i%2?"A":"B"}],WHEN,legacy);
  assert.equal(list[2].af.log.length,100);
  api.afApply(list,[{id:"s3",skill:"overall",level:""}],WHEN,legacy);
  assert.equal(api.afLevel(list[2],"overall"),"");
  assert.deepEqual(plain(list[2].af.log.at(-1)),{skill:"overall",from:"A",to:"",at:WHEN});
  assert.equal(api.afApply(list,[{id:"s3",skill:"overall",level:""}],WHEN,legacy).changed.length,0,"the same value again is no change");
});

const word=(headword,sense,more={})=>({headword,pos:"noun",sense,...more});
const use=(entry,pack,level,more={})=>({entry,pack,level,role:"core",provenance:"book",...more});
let n=0;const id=()=>"vb"+(++n);

test("an entry is a word in one sense; what is missing is refused, not guessed",()=>{
  assert.equal(api.vbEntry(word("bat","a small animal that flies at night")).entry.lemma,"bat");
  assert.equal(api.vbEntry(word("bat","")).error,"sense missing");
  assert.equal(api.vbEntry({headword:"bat",sense:"x"}).error,"part of speech");
  assert.equal(api.vbEntry(word("bat","x",{band:"G"})).error,"band");
  assert.equal(api.vbEntry(word("bat","x",{legacyTier:"A"})).error,"legacy tier");
  assert.equal(api.vbEntry(word("bat","x",{source:{license:"mine"}})).error,"license");
  const e=api.vbEntry(word("  Bat ","x")).entry;
  assert.equal(e.source.license,"unknown","a right that was not stated is unknown, never assumed");
  assert.equal(e.review,"draft");
  assert.equal(e.band,"","no level is proposed for an entry by itself");
  assert.notEqual(api.vbKey("bat","noun","a small animal"),api.vbKey("bat","noun","a wooden stick"),"two senses are two entries");
  assert.equal(api.vbKey(" Bat","noun","A  small animal"),api.vbKey("bat","noun","a small animal"));
});

test("a use belongs to one scheme; a challenge word is never required spelling or assessed; history defaults to not known",()=>{
  assert.equal(api.vbOcc(use("k","Pack 1","C")).occ.status,"unknown");
  assert.equal(api.vbOcc(use("k","Pack 1","C")).occ.scheme,api.LS_AF);
  assert.equal(api.vbOcc(use("k","Pack 1","AB")).error,"level","a tier of the older scheme is not an A–F level");
  assert.equal(api.vbOcc(use("k","Pack 1","F",{scheme:api.LS_LEGACY})).error,"level");
  assert.equal(api.vbOcc(use("k","Pack 1","DE",{scheme:api.LS_LEGACY})).occ.level,"DE");
  assert.equal(api.vbOcc(use("k","Pack 1","C",{scheme:"x"})).error,"level scheme");
  assert.match(api.vbOcc(use("k","Pack 1","C",{role:"challenge",spelling:true})).error,/challenge/);
  assert.match(api.vbOcc(use("k","Pack 1","C",{role:"challenge",assess:true})).error,/challenge/);
  assert.equal(api.vbOcc(use("k","Pack 1","C",{role:"challenge"})).occ.assess,false);
  assert.equal(api.vbOcc(use("k","","C")).error,"pack missing");
  assert.equal(api.vbOcc(use("k","Pack 1","C",{date:"29/12/2026"})).error,"date");
  assert.equal(api.vbOcc(use("k","Pack 1","C",{status:"taught"})).error,"history");
});

const key=(h,s)=>api.vbKey(h,"noun",s);
const FILE={format:"ClassDesk vocabulary bank 1",entries:[word("wolf","a wild animal like a large dog",{band:"B"}),word("bat","a small animal that flies at night"),word("bat","a wooden stick for hitting a ball")],
  occurrences:[use(key("wolf","a wild animal like a large dog"),"2027_01_W01_Synthetic","B",{date:"2027-01-04",status:"new"}),use(key("bat","a small animal that flies at night"),"2027_01_W01_Synthetic","C",{date:"2027-01-04"})]};

test("importing adds what is new, leaves what is there, and overwrites nothing",()=>{
  const bank=[];
  const first=api.vbPlan(bank,FILE);
  assert.deepEqual([first.entries.length,first.occs.length,first.sameEntries,first.sameOccs,first.conflicts.length,first.bad.length],[3,2,0,0,0,0]);
  assert.equal(bank.length,0,"a plan changes nothing");
  assert.equal(api.vbCommit(bank,first,id,WHEN),5);
  assert.equal(api.vbEntries(bank).length,3);
  // the same file again: nothing to add
  const again=api.vbPlan(bank,FILE);
  assert.deepEqual([again.entries.length,again.occs.length,again.sameEntries,again.sameOccs],[0,0,3,2]);
  // a file that says something else about a word in the bank: reported, not applied
  const other=api.vbPlan(bank,{...FILE,entries:[word("wolf","a wild animal like a large dog",{band:"D",def:"another definition"}),word("wolf","a wild animal like a large dog"),word("moon","")],
    occurrences:[use("no|such|entry","P","A"),use(key("wolf","a wild animal like a large dog"),"2027_01_W02_Synthetic","B"),use(key("wolf","a wild animal like a large dog"),"2027_01_W02_Synthetic","B")]});
  assert.deepEqual(plain(other.conflicts.map(c=>[c.headword,c.fields])),[["wolf",["def","band"]]]);
  assert.deepEqual([other.entries.length,other.sameEntries,other.occs.length,other.sameOccs],[0,1,1,1]);
  assert.deepEqual(plain(other.bad),[{row:"entry 3",why:"sense missing"},{row:"occurrence 1",why:"its entry is not in the file or the bank"}]);
  api.vbCommit(bank,other,id,WHEN);
  assert.equal(api.vbEntries(bank).find(e=>e.headword==="wolf").band,"B","the entry in the bank keeps its own details");
  assert.equal(api.vbPlan(bank,{format:"something else",entries:[]}).bad[0].why,"not a vocabulary bank file");
  assert.equal(api.vbPlan(bank,null).bad.length,1);
});

test("history: review when an earlier use is recorded, otherwise not known; never new; never across schemes",()=>{
  const bank=[];api.vbCommit(bank,api.vbPlan(bank,FILE),id,WHEN);
  const wolf=api.vbEntries(bank).find(e=>e.headword==="wolf"),stick=api.vbEntries(bank).find(e=>e.sense.startsWith("a wooden"));
  assert.equal(api.vbHistory(bank,stick.id,api.LS_AF).status,"unknown","the other sense of the same word was taught; this one was not");
  assert.equal(api.vbHistory(bank,wolf.id,api.LS_AF,"2027-02-01").status,"review");
  assert.equal(api.vbHistory(bank,wolf.id,api.LS_AF,"2027-01-04").status,"unknown","a use on the same day is not an earlier use");
  const old=api.vbHistory(bank,wolf.id,api.LS_LEGACY);
  assert.deepEqual([old.status,old.seen.length,old.otherScheme],["unknown",0,1],"an A–F use is not history on the older scale");
  for(const e of api.vbEntries(bank))for(const sch of [api.LS_AF,api.LS_LEGACY])assert.notEqual(api.vbHistory(bank,e.id,sch).status,"new");
});

test("a bank file carries words and their uses, and nothing about a student or a device",()=>{
  const bank=[];api.vbCommit(bank,api.vbPlan(bank,FILE),id,WHEN);
  bank[0]._u=123;bank[0]._a="device";
  bank.push({id:"x1",kind:"obs",entryId:bank[0].id,sid:"s1",note:"synthetic"});          // not a bank record: never exported
  bank.push({id:"x2",kind:"occ",entryId:"gone",pack:"P",scheme:api.LS_AF,level:"A",role:"core",provenance:"book"});   // its entry is gone
  const out=plain(api.vbExport(bank,WHEN));
  assert.deepEqual([out.format,out.entries.length,out.occurrences.length],[api.VB_FORMAT,3,2]);
  assert.equal(/"(id|_u|_a|sid|entryId|at|kind|note)"/.test(JSON.stringify(out)),false);
  // and it reads back into an empty bank as the same thing
  const copy=[];api.vbCommit(copy,api.vbPlan(copy,out),id,WHEN);
  assert.deepEqual(plain(api.vbExport(copy,WHEN)),out);
});

test("a pack is counted against the weekly words of each level",()=>{
  const bank=[];api.vbCommit(bank,api.vbPlan(bank,FILE),id,WHEN);
  const c=plain(api.vbPackCount(bank,"2027_01_w01_synthetic",api.LS_AF));
  assert.deepEqual(c.B,{n:1,mix:[1,0,0],target:6});
  assert.deepEqual(c.C,{n:1,mix:[1,0,0],target:8});
  assert.deepEqual(c.F,{n:0,mix:[0,0,0],target:12});
  assert.equal(plain(api.vbPackCount(bank,"2027_01_W01_Synthetic",api.LS_LEGACY)).AB.target,null);
});

const image="data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/REsAAAAASUVORK5CYII=";
const page=(id,level,skill,purpose)=>({id,level,skill,purpose,title:id,image});
const oldPack={format:"ClassDesk weekly pack 1",topic:"Example",version:"1",words:{AB:[],C:["example"],DE:[]},pages:[page("voc","C","vocabulary","study"),page("hw","DE","vocabulary","homework")]};
const sixPack={format:"ClassDesk weekly pack 1",levelScheme:"af-v1",topic:"Example",version:"1",words:{A:[],B:[],C:["example"],D:[],E:[],F:["sample"]},
  pages:[page("voc-c","C","vocabulary","study"),page("voc-f","F","vocabulary","study"),page("hw-f","F","vocabulary","homework")]};

test("weekly packs: an older pack is read as before, an A–F pack by its own levels, and the two are never mixed",()=>{
  api.weeklyValidate(oldPack);api.weeklyValidate(sixPack);
  assert.equal(api.weeklyScheme(oldPack),api.LS_LEGACY);
  assert.equal(api.weeklyScheme(sixPack),api.LS_AF);
  assert.throws(()=>api.weeklyValidate({...oldPack,pages:[page("x","F","vocabulary","study")]}),"F is not a tier of an older pack");
  assert.throws(()=>api.weeklyValidate({...sixPack,pages:[page("x","DE","vocabulary","study")]}),"DE is not an A–F level");
  assert.throws(()=>api.weeklyValidate({...sixPack,words:oldPack.words}),"an A–F pack has a word list for each of its six levels");
  assert.throws(()=>api.weeklyValidate({...oldPack,levelScheme:"af-v2"}),"an unknown scheme is refused, not read as the older one");
  assert.throws(()=>api.weeklyValidate({...oldPack,levelScheme:null}));
  assert.deepEqual(Array.from(api.weeklyPlan(sixPack,{vocabulary:"F"},["study","homework"]),p=>p?.id??null),["voc-f",null,"hw-f",null]);
  // a student without an A–F level: nothing is chosen for them; the teacher is asked
  assert.throws(()=>api.weeklyPlan(sixPack,{vocabulary:""},["study"]),/vocabulary/);
});

test("a cell across columns keeps its first and last column when columns are put in between",()=>{
  const was=["topic","wAB","wC","wDE","sAB","sC","sDE","note"],now=["topic","wAB","wfB","wfC","wC","wfE","wDE","sAB","sfB","sfC","sC","sfE","sDE","note"];
  const move=m=>plain(api.lsMergeMove(m,was,now));
  assert.deepEqual(move({wAB:3}),{wAB:6});                 // every level stays every level
  assert.deepEqual(move({wAB:2}),{wAB:4});                 // A·B and C: A to D, with what lies between
  assert.deepEqual(move({wC:2}),{wC:3});                   // C and D·E: D to F
  assert.deepEqual(move({wAB:3,sC:2}),{wAB:6,sC:3});
  assert.deepEqual(move({wDE:2}),{wDE:2});                 // into the next skill, where nothing was put in between
  assert.deepEqual(move({sDE:5}),{sDE:2});                 // a count past the end stops at the end
  assert.deepEqual(move({wAB:1,wC:0,gone:3,wDE:"x"}),{});  // not a wide cell, or a column that is not there
  for(const bad of [null,undefined,"x",7,[]])assert.deepEqual(move(bad),{});
  assert.deepEqual(plain(api.lsMergeMove({wAB:3},null,now)),{});
});
