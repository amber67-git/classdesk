import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";
import test from "node:test";
import { weekKey, weekStart, weekName, planWeeks, ordinal, addDays, MONTHS } from "./week-names.mjs";

const html=readFileSync("index.html","utf8");
const plan=planWeeks(readFileSync("plans/2027.csv","utf8"));

test("a week is the app's week: same rule as flowWeekKey in index.html",()=>{
  const src=html.match(/function flowWeekKey\(date\) \{[\s\S]*?\n\}/);
  assert.ok(src,"flowWeekKey not found in index.html");
  const app=vm.runInNewContext(`const CURR_MONTHS=${JSON.stringify(MONTHS)};${src[0]};flowWeekKey`);
  for(let d="2026-11-01";d<"2028-02-01";d=addDays(d,1)){
    const a=app(d),b=weekKey(d);
    assert.deepEqual([a.year,a.month,a.week],[b.year,b.month,b.week],d);
    // and back: the Monday of that week is the Monday on or before the day
    const monday=addDays(d,-((new Date(d+"T12:00:00Z").getUTCDay()+6)%7));
    assert.equal(weekStart(b.year,b.month,b.week),monday,d);
  }
});
test("the name is the Drive folder form, YY.MM_Nth Week_Topic",()=>{
  assert.deepEqual([1,2,3,4,5].map(ordinal),["1st","2nd","3rd","4th","5th"]);
  assert.equal(weekName({year:2026,month:"DEC",week:3,topic:"At the Restaurant"}),"26.12_3rd Week_At the Restaurant");
  assert.equal(weekName({year:2027,month:"JAN",week:4,topic:"Communication: Then and Now"}),"27.01_4th Week_Communication - Then and Now");
  assert.equal(weekName({year:2027,month:"MAR",week:2,topic:"Check 1 + Game / Coding Day"}),"27.03_2nd Week_Check 1 + Game - Coding Day");
  assert.equal(weekName({year:2026,month:"DEC",week:2,topic:"Float or Sink?"}),"26.12_2nd Week_Float or Sink");
});
test("the shipped plan: every topic has its own week, the weeks follow one another",()=>{
  assert.ok(plan.length>=50);
  assert.equal(plan[0].start,"2026-11-30");
  assert.equal(plan.find(w=>w.start==="2026-12-14").name,"26.12_3rd Week_At the Restaurant");
  plan.forEach((w,i)=>{
    assert.ok(w.start,`${w.name}: ${w.month} ${w.year} has no week ${w.week}`);
    assert.doesNotMatch(w.name,/[\\/:*?"<>|\n]/,w.name);
    if(i)assert.equal(w.start,plan[i-1].endExclusive,`${plan[i-1].name} → ${w.name}`);
    const k=weekKey(w.start);
    assert.deepEqual([k.year,k.month,k.week],[w.year,w.month,w.week],w.name);
  });
});
