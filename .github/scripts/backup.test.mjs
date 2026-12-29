import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";
import test from "node:test";

// The checks a backup file goes through before a restore may touch anything (D01). Made-up records only.
const html=readFileSync("index.html","utf8");
const src=html.split('<script id="backup-code">')[1].split("</script>")[0];
const api=vm.runInNewContext(src+"\n;({backupInspect,backupPayload,backupManifest,backupHash,backupCount,backupAccepts})");
const J=v=>JSON.stringify(v);
const students=[{id:"s1",name:"Fixture One"},{id:"s2",name:"Fixture Two"}];
const lessons=[{id:"l1",sid:"s1",date:"2026-12-01"},{id:"l2",sid:"s2",date:"2026-12-02"},{id:"l3",sid:"s1",date:"2026-12-08"}];
const homework=[{id:"h1",sid:"s1",lid:"l1"}];
const now={mc_students:J(students),mc_lessons:J(lessons),mc_homework:J(homework),mc_settings:J({lang:"en"})};
const v1=data=>({app:"classdesk",version:1,exportedAt:"2026-12-07T01:00:00.000Z",data});
const codes=r=>Array.from(r.errors,e=>e.code+(e.key?":"+e.key:""));
const row=(r,key)=>{const x=Array.from(r.rows).find(q=>q.key===key);return x&&[x.now,x.after,x.inBackup];};

test("a backup with the settings and nothing else is refused (the audit's case)",()=>{
  const r=api.backupInspect(v1({mc_settings:J({lang:"en",hourlyRate:45000})}),now);
  assert.equal(r.ok,false);
  assert.deepEqual(codes(r),["missing:mc_students"]);
  assert.deepEqual(row(r,"students"),[2,null,false]);
  assert.deepEqual(row(r,"lessons"),[3,null,false]);
});
test("a whole old-format backup passes, with the counts before and after",()=>{
  const r=api.backupInspect(v1({mc_students:J(students.slice(0,1)),mc_lessons:J(lessons.filter(l=>l.sid==="s1")),mc_settings:J({lang:"ko"})}),now);
  assert.equal(r.ok,true);assert.equal(r.format,1);
  assert.deepEqual(row(r,"students"),[2,1,true]);
  assert.deepEqual(row(r,"lessons"),[3,2,true]);
  assert.deepEqual(row(r,"homework"),[1,null,false]);
  assert.deepEqual(Array.from(r.emptied),["homework"]);          // records now, none after: confirmed by name
  assert.deepEqual(Object.keys(r.data).sort(),["mc_lessons","mc_settings","mc_students"]);
});
test("settings that would go back to the app's own are confirmed by name too",()=>{
  const r=api.backupInspect(v1({mc_students:J(students),mc_lessons:J(lessons),mc_homework:J(homework)}),now);
  assert.equal(r.ok,true);
  assert.deepEqual(Array.from(r.emptied),["settings"]);
});
test("a list that is not a list, text that is not text, and records that are not records",()=>{
  assert.deepEqual(codes(api.backupInspect(v1({mc_students:'{"oops":1}'}),now)),["shape:mc_students"]);
  assert.deepEqual(codes(api.backupInspect(v1({mc_students:students}),now)),["value-type:mc_students"]);
  assert.deepEqual(codes(api.backupInspect(v1({mc_students:J(students),mc_lessons:'[{"id":"l1"'}),now)),["bad-json:mc_lessons"]);
  const r=api.backupInspect(v1({mc_students:J(students),mc_lessons:J([lessons[0],null,7,[1]])}),now);
  assert.deepEqual(codes(r),["record:mc_lessons"]);assert.equal(r.errors[0].n,3);
  assert.deepEqual(codes(api.backupInspect(v1({mc_students:J(students),mc_settings:"[]"}),now)),["shape:mc_settings"]);
});
test("lessons that belong to students, in a file without any student",()=>{
  const r=api.backupInspect(v1({mc_students:"[]",mc_lessons:J(lessons)}),now);
  assert.deepEqual(codes(r),["refs-all:mc_lessons"]);assert.equal(r.errors[0].n,3);
  // an empty ledger is a ledger: no students and no lessons restores (after the teacher confirms the emptying)
  const empty=api.backupInspect(v1({mc_students:"[]",mc_lessons:"[]"}),now);
  assert.equal(empty.ok,true);assert.deepEqual(Array.from(empty.emptied),["students","lessons","homework","settings"]);
});
test("records of a student deleted before the backup are said, not refused",()=>{
  const r=api.backupInspect(v1({mc_students:J(students.slice(0,1)),mc_lessons:J(lessons),mc_homework:J(homework),mc_settings:J({})}),now);
  assert.equal(r.ok,true);
  assert.deepEqual(Array.from(r.notes,n=>[n.code,n.key,n.n]),[["refs","mc_lessons",1]]);
});
test("what is not this app's is never written",()=>{
  const r=api.backupInspect(v1({mc_students:J(students),gcse_api_key:"KEY",cd_ai_key:"KEY",cd_restore_pending:"1",other:"x",gcse_cx:"cx"}),now);
  assert.equal(r.ok,true);assert.equal(r.ignored,4);
  assert.deepEqual(Object.keys(r.data).sort(),["gcse_cx","mc_students"]);
});
test("not a backup, an empty one, and one from a newer app",()=>{
  for(const p of [null,[],"x",{app:"other",version:1,data:{mc_students:"[]"}},{app:"classdesk",version:1},{app:"classdesk",version:1,data:[]},{app:"classdesk",data:{mc_students:"[]"}},{app:"classdesk",version:"2",data:{mc_students:"[]"}}])
    assert.deepEqual(codes(api.backupInspect(p,now)),["not-backup"]);
  assert.deepEqual(codes(api.backupInspect(v1({}),now)),["empty"]);
  assert.deepEqual(codes(api.backupInspect({...v1({mc_students:"[]"}),version:3},now)),["newer"]);
});
test("a version 2 file names its contents: whole passes, cut or changed is refused",()=>{
  const data={...now,mc_onboarded:"1"};
  const whole=JSON.parse(J(api.backupPayload(data,"2026-12-07T01:00:00.000Z","v217")));
  assert.equal(whole.version,2);assert.equal(whole.manifest.mc_lessons.n,3);assert.equal(whole.manifest.mc_onboarded.n,null);
  const ok=api.backupInspect(whole,now);
  assert.equal(ok.ok,true);assert.equal(ok.appVersion,"v217");assert.deepEqual(Array.from(ok.emptied),[]);
  const cut=JSON.parse(J(whole));delete cut.data.mc_lessons;
  assert.deepEqual(codes(api.backupInspect(cut,now)),["missing:mc_lessons"]);
  const noStudents=JSON.parse(J(whole));delete noStudents.data.mc_students;
  assert.deepEqual(codes(api.backupInspect(noStudents,now)),["missing:mc_students"]);
  const edited=JSON.parse(J(whole));edited.data.mc_lessons=J(lessons.slice(0,1));
  assert.deepEqual(codes(api.backupInspect(edited,now)),["changed:mc_lessons"]);
  const sameLength=JSON.parse(J(whole));sameLength.data.mc_students=sameLength.data.mc_students.replace("Fixture One","Fixture 0ne");
  assert.deepEqual(codes(api.backupInspect(sameLength,now)),["changed:mc_students"]);
  const added=JSON.parse(J(whole));added.data.mc_income=J([{id:"i1"}]);
  assert.deepEqual(codes(api.backupInspect(added,now)),["changed:mc_income"]);
  const bare=JSON.parse(J(whole));delete bare.manifest;
  assert.deepEqual(codes(api.backupInspect(bare,now)),["manifest-none"]);
});
test("a browser's own copy may have no stored student list; a file may not",()=>{
  const data={mc_lessons:J([]),mc_settings:J({})};
  const copy={app:"classdesk",version:2,appVersion:"v217",exportedAt:"2026-12-07T01:00:00.000Z",manifest:JSON.parse(J(api.backupManifest(data))),data};
  assert.deepEqual(codes(api.backupInspect(copy,now)),["missing:mc_students"]);
  const own=api.backupInspect(copy,now,true);
  assert.equal(own.ok,true);assert.deepEqual(row(own,"students"),[2,null,false]);assert.ok(Array.from(own.emptied).includes("students"));
});
test("inspecting changes neither the file nor what the browser holds",()=>{
  const file=v1({mc_students:J(students),mc_lessons:J(lessons)}),a=J(file),b=J(now);
  api.backupInspect(file,now);
  assert.equal(J(file),a);assert.equal(J(now),b);
  assert.equal(api.backupHash("abc"),api.backupHash("abc"));assert.notEqual(api.backupHash("abc"),api.backupHash("abd"));
  assert.equal(api.backupCount("mc_lessons",J(lessons)),3);assert.equal(api.backupCount("mc_settings","{}"),null);assert.equal(api.backupCount("mc_lessons",undefined),null);
});

test("a file from before the vocabulary bank keeps the bank of this browser; a file that has one replaces it",()=>{
  const bank=J([{id:"v1",kind:"entry",headword:"fixture"},{id:"v2",kind:"occ",entryId:"v1"}]);
  const here={...now,mc_vocab:bank};
  const older=api.backupInspect(v1({mc_students:J(students)}),here);
  assert.equal(older.ok,true);
  assert.equal(older.data.mc_vocab,bank);                       // written back exactly as it is
  assert.deepEqual(Array.from(older.kept),["vocab"]);
  assert.deepEqual(row(older,"vocab"),[2,2,false]);
  assert.equal(Array.from(older.emptied).includes("vocab"),false);
  // A file that carries a bank replaces it, and an empty one has to be confirmed by name like any other list.
  const empty=api.backupInspect(v1({mc_students:J(students),mc_vocab:"[]"}),here);
  assert.equal(empty.data.mc_vocab,"[]");
  assert.deepEqual(Array.from(empty.kept),[]);
  assert.equal(Array.from(empty.emptied).includes("vocab"),true);
  // Nothing is invented on a browser that has no bank.
  const none=api.backupInspect(v1({mc_students:J(students)}),now);
  assert.equal("mc_vocab" in none.data,false);
  assert.equal(row(none,"vocab"),undefined);
  // The copy a browser made of itself goes back exactly, bank or no bank.
  const own=api.backupInspect(v1({mc_students:J(students)}),here,true);
  assert.equal("mc_vocab" in own.data,false);
  assert.equal(Array.from(own.emptied).includes("vocab"),true);
  // A version 2 file that lists a bank and lost it is incomplete, not "says nothing".
  const full=api.backupPayload({mc_students:J(students),mc_vocab:bank},"2026-12-29T00:00:00.000Z","v226");
  delete full.data.mc_vocab;
  assert.deepEqual(codes(api.backupInspect(full,here)),["missing:mc_vocab"]);
});
