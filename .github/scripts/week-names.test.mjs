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

// ── v217: the app's own names and what it does to the calendar ("week-sync-code" in index.html) ──
const sync=html.split('<script id="week-sync-code">')[1].split("</script>")[0];
const app=vm.runInNewContext(sync+"\n;({gcwName,gcwMonday,gcwWanted,gcwDiff,gcwNote,gcwParts,gcwSig})");
// the plan as the app keeps it: "한국어 · English" in one topic
const rows=plan.map((w,i)=>({id:"c"+i,year:w.year,month:w.month,week:w.week,topic:w.ko&&w.ko!==w.topic?w.ko+" · "+w.topic:w.topic}));
const plain=v=>JSON.parse(JSON.stringify(v));

test("the app gives every week of the plan the name and the Monday the script gives it",()=>{
  rows.forEach((c,i)=>{
    assert.equal(app.gcwName(c),plan[i].name);
    assert.equal(app.gcwMonday(c.year,c.month,c.week),plan[i].start);
  });
  assert.equal(app.gcwName({year:2026,month:"DEC",week:3,topic:"식당에서 · At the Restaurant"}),"26.12_3rd Week_At the Restaurant");
  assert.equal(app.gcwName({year:2026,month:"DEC",week:3,topic:"식당에서"}),"26.12_3rd Week_식당에서");
  assert.equal(app.gcwName({year:2026,month:"DEC",week:"",topic:"No week"}),"");
  assert.equal(app.gcwMonday(2027,"JAN",5),"");   // January 2027 has four Thursdays
});
test("wanted: this week and the weeks after it, one topic a week",()=>{
  const w=plain(app.gcwWanted(rows,"2026-12-16",4));
  assert.deepEqual(w.map(x=>x.start),["2026-12-14","2026-12-21","2026-12-28","2027-01-04"]);
  assert.deepEqual(w[0],{start:"2026-12-14",end:"2026-12-21",name:"26.12_3rd Week_At the Restaurant",ko:"식당에서"});
  // two rows on one week (older data): that week is left alone
  const twice=rows.concat([{id:"x",year:2026,month:"DEC",week:4,topic:"Another"}]);
  assert.deepEqual(plain(app.gcwWanted(twice,"2026-12-16",4)).map(x=>x.start),["2026-12-14","2026-12-28","2027-01-04"]);
});
test("calendar: add what is missing, rename only what nobody renamed by hand, delete nothing",()=>{
  const today="2026-12-16",wanted=app.gcwWanted(rows,today,5);
  const ev=(id,start,summary,description)=>({id,status:"confirmed",summary,description,start:{date:start},end:{date:addDays(start,7)}});
  const events=[
    ev("hand","2026-12-14"," 26.12-3rd week: At the restaurant"),                                        // typed by hand, old form
    ev("task","2026-12-21","26.12_4th Week_Old Topic","ClassDesk 커리큘럼 주차 일정(자동)\n이름: 26.12_4th Week_Old Topic\n주제: 옛 주제"),
    ev("edited","2026-12-28","26.12_5th Week_My own title","ClassDesk 커리큘럼 주차 일정(앱)\n이름: 26.12_5th Week_New Year Goals & Time Capsule"),
    ev("same","2027-01-04","27.01_1st Week_The Mitten"),
    {id:"lesson",status:"confirmed",summary:"26.12 lesson",start:{dateTime:"2027-01-11T10:00:00+09:00"},end:{dateTime:"2027-01-11T11:00:00+09:00"}},
    ev("gone","2027-01-11","27.01_2nd Week_X","이름: 27.01_2nd Week_X"),{...ev("gone2","2027-01-11","27.01_2nd Week_Y"),status:"cancelled"},
  ];
  const d=plain(app.gcwDiff(wanted,events,today,5));
  // made or renamed by hand → listed, never changed
  assert.deepEqual(d.differ,[
    {start:"2026-12-14",name:"26.12_3rd Week_At the Restaurant",title:"26.12-3rd week: At the restaurant"},
    {start:"2026-12-28",name:"26.12_5th Week_New Year Goals & Time Capsule",title:"26.12_5th Week_My own title"}]);
  // still carrying the title they were given → follow the curriculum; the cancelled copy and the lesson are not entries
  assert.deepEqual(d.rename.map(r=>[r.id,r.from,r.week.name]),[
    ["task","26.12_4th Week_Old Topic","26.12_4th Week_Giving and Receiving Gifts"],
    ["gone","27.01_2nd Week_X","27.01_2nd Week_Calendar & Ordinal Numbers"]]);
  assert.equal(d.same,1);
  assert.deepEqual([d.create,d.twice,d.orphan],[[],[],[]]);
});
test("calendar: a week without an entry gets one; an entry whose week lost its topic is only listed",()=>{
  const today="2026-12-16";
  const some=rows.filter(c=>!(c.year===2026&&c.month==="DEC"&&c.week===4));
  const wanted=app.gcwWanted(some,today,3);
  const orphan={id:"o",status:"confirmed",summary:"26.12_4th Week_Giving and Receiving Gifts",description:"이름: 26.12_4th Week_Giving and Receiving Gifts",start:{date:"2026-12-21"},end:{date:"2026-12-28"}};
  const d=plain(app.gcwDiff(wanted,[orphan],today,3));
  assert.deepEqual(d.create.map(w=>w.name),["26.12_3rd Week_At the Restaurant","26.12_5th Week_New Year Goals & Time Capsule"]);
  assert.deepEqual(d.orphan,[{start:"2026-12-21",title:"26.12_4th Week_Giving and Receiving Gifts"}]);
  assert.equal(app.gcwNote(wanted[0]),"ClassDesk 커리큘럼 주차 일정(앱)\n이름: 26.12_3rd Week_At the Restaurant\n주제: 식당에서");
});
