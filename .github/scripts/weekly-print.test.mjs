import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";
import test from "node:test";

const html=readFileSync("index.html","utf8");
// The weekly print rules read the level schemes (v226), so both blocks are loaded, in page order.
const block=id=>html.split('<script id="'+id+'">')[1].split("</script>")[0];
const src=block("level-scheme-code")+"\n"+block("weekly-print-code");
const api=vm.runInNewContext(src+"\n;({weeklyValidate,weeklyPlan,weeklyDuplex})");
const image="data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/REsAAAAASUVORK5CYII=";
function page(id,level,skill,purpose){return {id,level,skill,purpose,title:id,image};}
const pages=[page("voc","C","vocabulary","study"),page("prop","AB","speaking","cards"),page("task","C","vocabulary","homework")];
const pack={format:"ClassDesk weekly pack 1",topic:"Example",version:"1",words:{AB:[],C:["example"],DE:[]},pages};
test("valid private bundle and duplicate identity",()=>{
  api.weeklyValidate(pack);
  assert.throws(()=>api.weeklyValidate({...pack,pages:[pages[0],pages[0]]}));
});
test("external image addresses are rejected",()=>{
  assert.throws(()=>api.weeklyValidate({...pack,pages:[{...pages[0],image:"https://example.invalid/img"}]}));
});
test("mixed skills, front-side props and homework",()=>{
  const plan=api.weeklyPlan(pack,{vocabulary:"C",speaking:"AB"},["study","cards","homework"]);
  assert.deepEqual(Array.from(plan,p=>p?.id??null),["voc",null,"prop",null,"task",null]);
});
test("unavailable levels require resolution and skip is explicit",()=>{
  assert.throws(()=>api.weeklyPlan(pack,{speaking:"D",vocabulary:"C"},["cards","study"]));
  const plan=api.weeklyPlan(pack,{speaking:"skip",vocabulary:"C"},["cards","study"]);
  assert.deepEqual(Array.from(plan,p=>p?.id??null),["voc",null]);
});
test("planning is deterministic and does not mutate the source",()=>{
  const source=JSON.stringify(pack);
  const run=()=>JSON.stringify(api.weeklyPlan(pack,{speaking:"AB",vocabulary:"C"},["cards","homework"]));
  assert.equal(run(),run());
  assert.equal(JSON.stringify(pack),source);
});