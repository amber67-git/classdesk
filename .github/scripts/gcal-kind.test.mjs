import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";
import test from "node:test";

// What a Google Calendar entry is, by colour and title (v231): yellow = a lesson, a title starting
// "[째깍]" = a platform lesson, green = a platform lesson only while the old rule is still on.
// Made-up titles only. The rules are read from the page, so what is tested is what runs.
const html=readFileSync("index.html","utf8");
const rules=html.split('<script id="gcal-kind-code">')[1].split("</script>")[0];
const api=vm.runInNewContext(rules+"\n;({gcalTagged,gcalKindOf,gcalLessonColorIds,gcalGreenLeft,GCAL_YELLOW,GCAL_GREENS})");
const ev=(colorId,title)=>({colorId,title});
const OWN="도담 / Dodam / 6 / 여",TAG="[째깍] 도담 / Dodam / 6 / 여",OLD="[정기]도담(Dodam)/6/여/영유 1년";

test("the tag is [째깍] at the very start of the title, and nowhere else",()=>{
  for(const t of [TAG,"[째깍]도담","  [째깍] 도담","[ 째깍 ] 도담","[째깍악어] 도담"])assert.equal(api.gcalTagged(t),true,t);
  for(const t of [OWN,OLD,"도담 [째깍]","째깍 도담","[정기][째깍] 도담","[째깍 정산] 12월","",null,undefined])assert.equal(api.gcalTagged(t),false,String(t));
});

test("yellow is a lesson: the platform's when the title is tagged, the owner's otherwise — whatever green is set to",()=>{
  for(const green of [true,false]){
    assert.equal(api.gcalKindOf(ev("5",OWN),green),"student");
    assert.equal(api.gcalKindOf(ev("5",OLD),green),"student");
    assert.equal(api.gcalKindOf(ev("5",TAG),green),"hourly");
    assert.equal(api.gcalKindOf(ev(5,TAG),green),"hourly","a colour given as a number");
  }
});

test("green is a platform lesson only while the old rule is on; off, it is never a lesson, tagged or not",()=>{
  for(const c of ["2","10"]){
    assert.equal(api.gcalKindOf(ev(c,OLD),true),"hourly");
    assert.equal(api.gcalKindOf(ev(c,TAG),true),"hourly");
    assert.equal(api.gcalKindOf(ev(c,OLD),false),"ignore");
    assert.equal(api.gcalKindOf(ev(c,TAG),false),"ignore");
    assert.equal(api.gcalKindOf(ev(c,"월세"),false),"ignore");
  }
});

test("no other colour is a lesson, even with the tag",()=>{
  for(const c of ["0","1","3","4","6","7","8","9","11",undefined,"",null])
    for(const green of [true,false])for(const t of [OWN,TAG])assert.equal(api.gcalKindOf(ev(c,t),green),"ignore",String(c));
  assert.equal(api.gcalKindOf(null,true),"ignore");
});

test("the lesson colours: yellow and both greens under the old rule, yellow alone after it",()=>{
  assert.deepEqual(Array.from(api.gcalLessonColorIds(true)),["5","2","10"]);
  assert.deepEqual(Array.from(api.gcalLessonColorIds(false)),["5"]);
});

test("what is left in green: tagged yellow entries are counted, and only green entries that name a student are listed",()=>{
  const named=t=>/도담|하늘/.test(t);
  const evs=[ev("5",TAG),ev("5",OWN),ev("2",OLD),ev("10","하늘 수업료 입금"),ev("2","월세"),ev("8","[째깍] 하늘"),ev("5","[째깍] 하늘 / Haneul / 7 / 남")];
  const r=api.gcalGreenLeft(evs,named);
  assert.equal(r.tagged,2);
  assert.deepEqual(Array.from(r.left,x=>x.title),[OLD,"하늘 수업료 입금"]);
  const none=api.gcalGreenLeft([ev("5",OWN),ev("2","월세")],named);
  assert.equal(none.tagged,0);assert.equal(none.left.length,0);
  assert.deepEqual([api.gcalGreenLeft(null,named).tagged,api.gcalGreenLeft(undefined,named).left.length],[0,0]);
});
