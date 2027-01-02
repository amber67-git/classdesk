import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";
import test from "node:test";

// A fee that was received stays received when its class is replaced by a make-up (v230).
// Made-up students and amounts only. The rules are read from the page, so what is tested is what runs.
const html=readFileSync("index.html","utf8");
const rules=html.split('<script id="fee-keep-code">')[1].split("</script>")[0];
const api=vm.runInNewContext(rules+"\n;({feeReceivedFor,feeClaimFor,feeDaysApart})");
const plain=v=>JSON.parse(JSON.stringify(v));
const L=(id,date,status,over={})=>({id,sid:"s1",date,status,amt:50000,dur:1,...over});
const N=(date,over={})=>({id:"new",sid:"s1",date,amt:50000,status:"unpaid",...over});
const claim=(list,n,days)=>{const c=api.feeClaimFor(list,n,days);return c&&[c.kind,c.from,c.holder,c.holderDate,c.amt];};

test("the whole fee was received: paid or prepaid with an amount, and nothing else",()=>{
  for(const status of ["paid","prepaid"])assert.equal(api.feeReceivedFor(L("a","2026-12-23",status)),true,status);
  for(const status of ["unpaid","partial","cancelled","cancelpaid","deleted",undefined])assert.equal(api.feeReceivedFor(L("a","2026-12-23",status)),false,String(status));
  assert.equal(api.feeReceivedFor(L("a","2026-12-23","paid",{amt:0})),false);
  assert.equal(api.feeReceivedFor(null),false);
});

test("a class added between a cancelled class and the class its fee went to takes the fee",()=>{
  const list=[L("x","2026-12-23","cancelled",{amt:0,creditTo:"2027-01-06"}),L("y","2027-01-06","paid",{creditFrom:"2026-12-23"})];
  assert.deepEqual(claim(list,N("2026-12-28")),["carried","2026-12-23","y","2027-01-06",50000]);
  assert.deepEqual(claim(list,N("2026-12-23")),["carried","2026-12-23","y","2027-01-06",50000]);   // put back on the cancelled day itself
  assert.equal(claim(list,N("2026-12-21")),null);                                                   // before the cancelled class: not the next class
  assert.equal(claim(list,N("2027-01-06")),null);                                                   // the day the fee already sits on
  assert.equal(claim(list,N("2027-01-13")),null);                                                   // after it
});

test("a fee left on a cancelled class is offered to a class added near it, before or after",()=>{
  const list=[L("x","2026-12-23","cancelpaid")];
  assert.deepEqual(claim(list,N("2026-12-28")),["held","2026-12-23","x","2026-12-23",50000]);
  assert.deepEqual(claim(list,N("2026-12-21")),["held","2026-12-23","x","2026-12-23",50000]);
  assert.deepEqual(claim(list,N("2026-12-23")),["held","2026-12-23","x","2026-12-23",50000]);
});

test("a different amount, another student, or the class itself is never matched",()=>{
  const held=[L("x","2026-12-23","cancelpaid")];
  assert.equal(claim(held,N("2026-12-28",{amt:62500})),null);
  assert.equal(claim(held,N("2026-12-28",{amt:49999})),null);
  assert.equal(claim(held,N("2026-12-28",{sid:"s2"})),null);
  assert.equal(claim(held,N("2026-12-28",{id:"x"})),null);
  assert.equal(claim(held,N("2026-12-28",{amt:0})),null);
  assert.deepEqual(claim(held,N("2026-12-28",{amt:"50000"})),["held","2026-12-23","x","2026-12-23",50000]);   // the same amount, typed
  const carried=[L("y","2027-01-06","paid",{creditFrom:"2026-12-23",amt:62500})];
  assert.equal(claim(carried,N("2026-12-28")),null);
});

test("only money that is waiting: a paid class that was simply paid, an unpaid one or a plain cancellation offers nothing",()=>{
  for(const l of [L("p","2027-01-06","paid"),L("u","2027-01-06","unpaid"),L("c","2026-12-23","cancelled",{amt:0}),L("c2","2026-12-23","cancelled"),
                  L("d","2026-12-23","deleted"),L("h","2026-12-23","partial"),L("pp","2027-01-06","prepaid",{creditFrom:"2026-12-23"}),
                  L("y","2027-01-06","unpaid",{creditFrom:"2026-12-23"})])
    assert.equal(claim([l],N("2026-12-28")),null,l.id);
  assert.equal(claim([],N("2026-12-28")),null);
  assert.equal(claim(null,N("2026-12-28")),null);
  assert.equal(claim([null,"text",{}],N("2026-12-28")),null);
  assert.equal(claim([L("x","2026-12-23","cancelpaid")],null),null);
  assert.equal(claim([L("x","2026-12-23","cancelpaid")],{id:"n",sid:"s1",amt:50000}),null);          // no date
});

test("the nearest wins, a carried fee before a held one on a tie, and nothing beyond 120 days",()=>{
  const near=L("near","2026-12-26","cancelpaid"),far=L("far","2026-12-02","cancelpaid");
  assert.deepEqual(claim([far,near],N("2026-12-28")),["held","2026-12-26","near","2026-12-26",50000]);
  const carried=L("y","2027-01-06","paid",{creditFrom:"2026-12-26"});
  assert.deepEqual(claim([near,carried],N("2026-12-28")),["carried","2026-12-26","y","2027-01-06",50000]);
  assert.deepEqual(claim([carried,near],N("2026-12-28")),["carried","2026-12-26","y","2027-01-06",50000]);
  const old=[L("x","2026-08-01","cancelpaid")];
  assert.equal(claim(old,N("2026-12-28")),null);
  assert.deepEqual(claim(old,N("2026-11-29")),["held","2026-08-01","x","2026-08-01",50000]);           // 120 days exactly
  assert.equal(claim(old,N("2026-11-30")),null);
  assert.deepEqual(claim(old,N("2026-12-28"),200),["held","2026-08-01","x","2026-08-01",50000]);
  assert.equal(api.feeDaysApart("2026-12-23","2026-12-28"),5);
  assert.equal(api.feeDaysApart("2027-01-06","2026-12-23"),14);
});

test("looking for a claim changes nothing",()=>{
  const list=[L("x","2026-12-23","cancelled",{amt:0,creditTo:"2027-01-06"}),L("y","2027-01-06","paid",{creditFrom:"2026-12-23"}),L("h","2026-12-16","cancelpaid")];
  const before=plain(list),n=N("2026-12-28"),nBefore=plain(n);
  api.feeClaimFor(list,n);
  assert.deepEqual(plain(list),before);
  assert.deepEqual(plain(n),nBefore);
});
