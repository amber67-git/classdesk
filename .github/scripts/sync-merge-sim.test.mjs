import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";
import test from "node:test";

// One made-up record on two to five devices and a cloud that keeps the write that arrives last (D02).
// Each run is a random order of three things: a device edits (a field, a named value one level down, a list,
// several at once, or it settles a value put aside), a device's queued write lands, a device hears what the cloud
// holds. A device with a write still queued does not hear the cloud. Afterwards everything lands and is heard
// until nothing moves. Checked in every run:
//   - no write is lost: a value somebody wrote is in the field or put aside, unless an edit that had seen it
//     replaced it or the teacher chose the other one;
//   - merging two copies gives the same record whichever of them is called "mine";
//   - the devices end with one and the same record, stamp and note, and they do end.
// The independent review of v218 used this to find the three-device cases the first version got wrong.
const html=readFileSync("index.html","utf8");
const src=html.split('<script id="sync-merge-code">')[1].split("</script>")[0];
const api=vm.runInNewContext(src+"\n;({syncVvText,syncMetaNext,syncDiff,syncCompare,syncMerge,syncSettle,syncSame,syncContent,syncStable,syncPathGet})");
const plain=v=>v===undefined?undefined:JSON.parse(JSON.stringify(v));
function rng(seed){let s=seed>>>0;return()=>{s=(s+0x6D2B79F5)>>>0;let t=s;t=Math.imul(t^(t>>>15),t|1);t^=t+Math.imul(t^(t>>>7),t|61);return((t^(t>>>14))>>>0)/4294967296;};}
const T0=1765000000000,LEAVES=[["a"],["b"],["c"],["l"],["w","x"],["w","y"],["w","z"]];
const pk=p=>p.join("."),empty=v=>v===undefined||v===null||v==="";

function run(seed,{nDev=3,skew=0,tick=5000,steps=40}={}){
  const R=rng(seed),pick=a=>a[Math.floor(R()*a.length)];
  let clock=T0,editN=0;
  const edits={};                                        // id → {writes: {path: value}, know: the edits its copy contained, drops}
  const base={id:"r1",a:"a0",b:"b0",c:"",l:["l0"],w:{x:"x0",y:"",z:"z0"}};
  const devs=[];
  for(let i=0;i<nDev;i++)devs.push({me:"d"+i,skew:skew?Math.floor((R()-0.5)*2*skew):0,rec:plain(base),u:1000,meta:null,last:plain(base),hist:new Set(),pending:null,heard:null});
  let server={rec:plain(base),u:1000,meta:null,hist:new Set()};
  const viol=[];
  const copyOf=d=>({rec:plain(d.rec),u:d.u,meta:plain(d.meta),hist:new Set(d.hist)});
  function validate(rec,hist,where){
    const inC=new Set((Array.isArray(rec._c)?rec._c:[]).map(e=>api.syncStable([e.p,e.v])));
    for(const p of LEAVES){
      const k=pk(p),W=[...hist].filter(e=>k in edits[e].writes);
      for(const e of W){
        if(W.some(x=>x!==e&&edits[x].know.has(e)))continue;      // replaced by an edit that had seen it
        const V=edits[e].writes[k];
        if(W.some(x=>x!==e&&!api.syncSame(edits[x].writes[k],V)&&[...edits[x].know].some(y=>y!==x&&k in edits[y].writes&&api.syncSame(edits[y].writes[k],V))))continue;   // the same value, seen and replaced
        if([...hist].some(x=>edits[x].drops&&edits[x].drops.k===k&&edits[x].know.has(e)&&api.syncSame(edits[x].drops.v,V)))continue;   // the teacher saw it put aside and chose the other
        if(empty(V)||api.syncSame(V,api.syncPathGet(rec,p))||inC.has(api.syncStable([p,V])))continue;
        viol.push({kind:"a write is lost",where,field:k,by:edits[e].dev,value:V,inUse:api.syncPathGet(rec,p)});
      }
    }
  }
  function saveEdit(d,next,drops){
    const n=api.syncMetaNext(d.meta,d.u,Math.max(clock+d.skew,1),d.me,api.syncDiff(d.last,next),next);
    const id="e"+(++editN),writes={};
    for(const p of LEAVES){const a=api.syncPathGet(d.rec,p),b=api.syncPathGet(next,p);if(!api.syncSame(a,b))writes[pk(p)]=plain(b);}
    d.hist=new Set(d.hist);d.hist.add(id);edits[id]={writes,know:new Set(d.hist),dev:d.me,drops};
    d.rec=plain(next);d.last=plain(next);d.u=n.u;d.meta=plain(n.meta);d.pending=copyOf(d);
  }
  const uniq=()=>"v"+(editN+1)+"_"+Math.floor(R()*1e6).toString(36);
  function randomEdit(d){
    const next=plain(d.rec),r=R();
    if(r<0.35){next[pick(["a","b","c"])]=R()<0.15?"":uniq();}
    else if(r<0.7){const s=pick(["x","y","z"]);if(R()<0.15)delete next.w[s];else next.w[s]=R()<0.1?"":uniq();}
    else if(r<0.8){next.l=[uniq(),uniq()];}
    else if(r<0.9){next.a=uniq();next.w.x=uniq();next.l=[uniq()];}
    else{
      const list=Array.isArray(next._c)?next._c:[];
      if(list.length){const e=pick(list),use=R()<0.5?"other":"keep";api.syncSettle(next,e,use);saveEdit(d,next,use==="keep"?{k:pk(e.p),v:plain(e.v)}:null);return;}
      next.b=uniq();
    }
    if(!api.syncSame(next,d.rec))saveEdit(d,next);
  }
  function hear(d){                                      // applyRemoteRecord for a record held here
    if(d.pending||d.heard===server)return false;
    const o=d.heard=server,rel=api.syncCompare(d.rec,d.u,d.meta,o.rec,o.u,o.meta);
    if(rel==="same"){
      if(!api.syncSame(api.syncContent(d.rec),api.syncContent(o.rec)))viol.push({kind:"two copies taken for one",mine:plain(d.rec),theirs:plain(o.rec)});
      return false;
    }
    if(rel==="theirs"){
      d.hist=new Set([...d.hist,...o.hist]);d.rec=plain(o.rec);d.last=plain(o.rec);d.u=o.u;d.meta=plain(o.meta);
      validate(d.rec,d.hist,d.me+" took the other copy");return true;
    }
    if(rel==="mine"||rel==="mine+"){if(rel==="mine+")d.pending=copyOf(d);return rel==="mine+";}
    const m=api.syncMerge(d.rec,d.meta,d.u,o.rec,o.meta,o.u),m2=api.syncMerge(o.rec,o.meta,o.u,d.rec,d.meta,d.u);
    if(m.u!==m2.u||!api.syncSame(m.meta,m2.meta)||!api.syncSame(m.rec,m2.rec))viol.push({kind:"the merge depends on which copy is mine",a:plain(m.rec),b:plain(m2.rec)});
    d.rec={id:d.rec.id,...plain(m.rec)};d.last=plain(d.rec);d.u=m.u;d.meta=plain(m.meta);d.hist=new Set([...d.hist,...o.hist]);
    validate(d.rec,d.hist,d.me+" merged");
    d.pending=copyOf(d);return true;
  }
  function land(d){if(!d.pending)return false;server=d.pending;d.pending=null;d.heard=server;return true;}
  for(let i=0;i<steps&&!viol.length;i++){
    clock+=1+Math.floor(R()*tick);
    const d=pick(devs),r=R();
    if(r<0.4)randomEdit(d);else if(r<0.7)land(d);else hear(d);
  }
  for(let rounds=0;!viol.length;rounds++){
    let any=false;
    for(const d of devs.slice().sort(()=>R()-0.5)){if(R()<0.7&&land(d))any=true;if(hear(d))any=true;}
    for(const d of devs)if(d.pending||d.heard!==server)any=true;
    if(!any)break;
    if(rounds>400){viol.push({kind:"the devices never come to rest"});break;}
  }
  if(!viol.length){
    const a=devs[0];
    for(const d of devs.slice(1)){
      if(!api.syncSame(api.syncContent(a.rec),api.syncContent(d.rec)))viol.push({kind:"the devices end with different records",a:plain(a.rec),b:plain(d.rec)});
      else if(a.u!==d.u||!api.syncSame(a.meta,d.meta))viol.push({kind:"the devices end with different stamps or notes",au:a.u,bu:d.u});
    }
    if(!viol.length)validate(a.rec,new Set(Object.keys(edits)),"at the end");
  }
  return viol;
}
function sweep(runs,opts){
  for(let seed=1;seed<=runs;seed++){
    const viol=run(seed,opts);
    if(viol.length)assert.fail("seed "+seed+" "+JSON.stringify(opts)+": "+JSON.stringify(viol[0]).slice(0,900));
  }
}
const N=+(process.env.SIM_RUNS||1);                      // SIM_RUNS=20 for a long sweep by hand
test("two devices, any order of edits, landings and hearings",()=>sweep(600*N,{nDev:2}));
test("three devices",()=>sweep(2500*N,{nDev:3}));
test("four devices",()=>sweep(1000*N,{nDev:4}));
test("five devices, long runs",()=>sweep(300*N,{nDev:5,steps:80}));
test("three devices whose clocks are up to ten minutes apart",()=>sweep(800*N,{nDev:3,skew:600000}));
test("four devices writing within milliseconds of each other",()=>sweep(800*N,{nDev:4,skew:5,tick:2}));
