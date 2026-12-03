/* ClassDesk weekly printing. Only explicit assignment/default actions persist student choices. */
function weeklyDuplex(pages) {
  const result = [];
  let previous;
  for (const page of pages) {
    const separate = page.purpose === "cards" ||
      (["homework", "assessment"].includes(page.purpose) && page.purpose !== previous);
    if (separate && result.length % 2) result.push(null);
    result.push(page);
    if (page.purpose === "cards") result.push(null);
    previous = page.purpose;
  }
  if (result.length % 2) result.push(null);
  return result;
}
function weeklyPlan(pack, levels, purposes) {
  const order = ["study","classwork","cards","homework","assessment"];
  const available = pack.pages.filter(p => purposes.includes(p.purpose));
  for (const [skill,level] of Object.entries(levels)) {
    if (level === "skip" || !available.some(p=>p.skill===skill)) continue;
    if (!available.some(p=>p.skill===skill && p.level===level)) throw Error(skill+" · Choose a pack or Skip / 팩 또는 제외 선택");
  }
  const selected = available.filter(p=>levels[p.skill]===p.level);
  selected.sort((a,b)=>order.indexOf(a.purpose)-order.indexOf(b.purpose));
  return weeklyDuplex(selected);
}
function weeklyValidate(pack) {
  const ids = new Set();
  if (pack?.format !== "ClassDesk weekly pack 1" || typeof pack.topic !== "string" ||
      typeof pack.version !== "string" || !Array.isArray(pack.pages) || !pack.pages.length || pack.pages.length>160) throw Error("Invalid weekly pack");
  for(const p of pack.pages) {
    if (!p || typeof p.id!=="string" || ids.has(p.id) || !p.id || typeof p.title!=="string" ||
        !["AB","C","DE"].includes(p.level) || !["reading","story","phonics","vocabulary","grammar","listening","speaking","writing"].includes(p.skill) ||
        !["study","classwork","cards","homework","assessment"].includes(p.purpose) ||
        typeof p.image!=="string" || !/^data:image\/png;base64,iVBORw0KGgo[A-Za-z0-9+/=]+$/.test(p.image)) throw Error("Invalid worksheet page");
    ids.add(p.id);
  }
  for(const group of ["AB","C","DE"]) {
    if(!Array.isArray(pack.words?.[group]) || pack.words[group].length>100 || pack.words[group].some(w=>typeof w!=="string"||w.length>100)) throw Error("Invalid word list");
  }
}
let weeklyDb;
async function weeklyData(method,key,value) {
  if(!weeklyDb) weeklyDb=new Promise((resolve,reject)=>{
    const r=indexedDB.open("classdesk-weekly-print",1);
    r.onupgradeneeded=()=>r.result.createObjectStore("records");
    r.onsuccess=()=>resolve(r.result);
    r.onerror=()=>{weeklyDb=null;reject(r.error);};
  });
  const db=await weeklyDb;
  return new Promise((resolve,reject)=>{
    const transaction=db.transaction("records",method==="put"?"readwrite":"readonly");
    const store=transaction.objectStore("records");
    const req=method==="put"?store.put(value,key):store[method](key);
    transaction.oncomplete=()=>resolve(req.result);
    transaction.onabort=()=>reject(transaction.error||Error("Storage unavailable"));
  });
}
function openWeeklyPrint() {
  document.getElementById("weekly-print-dialog")?.remove();
  const dialog=document.createElement("dialog"), korean=LANG==="ko";
  const t=(en,ko)=>korean?ko:en;
  const owner=syncUser?.uid||"local";
  function active(){return dialog.isConnected && (syncUser?.uid||"local")===owner;}
  dialog.id="weekly-print-dialog";dialog.style.cssText="width:min(640px,94vw);max-height:88vh;overflow:auto;border:1px solid var(--bdr);border-radius:10px;padding:20px;background:var(--surf);color:var(--txt)";
  document.body.append(dialog);
  function el(tag,parent,text){
    const n=document.createElement(tag);if(text!==undefined)n.textContent=text;parent.append(n);return n;
  }
  function select(parent,title){
    const lab=el("label",parent,title);lab.style.display="block";return el("select",lab);
  }
  function button(parent,title,fn){
    const b=el("button",parent,title);b.className="btn";b.type="button";
    b.onclick=async()=>{try{if(active())await fn();}catch(e){message.textContent=e.message;}};
    return b;
  }
  const heading=el("h2",dialog,t("Weekly print","주간 자료 인쇄"));
  button(heading,t("Close","닫기"),()=>dialog.close());
  dialog.addEventListener("close",()=>dialog.remove(),{once:true});
  const week=select(dialog,t("Curriculum week","커리큘럼 주차"));
  for(const row of currOrdered().filter(currBaseFilter())) week.add(new Option([row.year,row.month,row.week,row.topic].filter(Boolean).join(" · "),row.id));
  const who=select(dialog,t("Student / common pack","학생 / 공통 자료"));
  for(const g of ["AB","C","DE"])who.add(new Option(g+" · "+t("common","공통"),"base:"+g));
  for(const s of students.filter(onPlan))who.add(new Option(s.name||s.k||s.id,"student:"+s.id));
  if(currViewStudent())who.value="student:"+currViewStudent().id;
  const fileLabel=el("label",dialog,t("Link a weekly .classdesk.json file","이 주차에 사용할 .classdesk.json 파일"));
  const input=el("input",fileLabel);input.type="file";input.accept=".json";
  const fields=el("div",dialog),summary=el("div",dialog),message=el("p",dialog);
  message.setAttribute("role","status");
  const controls=el("div",dialog),batchInfo=el("p",dialog);
  const history=select(dialog,t("Assignments on this device","이 기기의 배부 기록"));
  const batch=new Map();
  let generation=0,pack,hash,choices=[],purposes=[],snapshots=[];
  const currentStudent=()=>who.value.startsWith("student:")?students.find(s=>onPlan(s)&&String(s.id)===who.value.slice(8)):null;
  function chosen(){
    if(!active()||!pack)throw Error(t("Select a weekly pack.","주간 자료를 선택하세요."));
    const s=currentStudent();
    if(!s&&!who.value.startsWith("base:"))throw Error(t("Select a student.","학생을 선택하세요."));
    const enabled=purposes.filter(x=>x.input.checked).map(x=>x.key);
    const levels=Object.fromEntries(choices.map(({skill,input})=>[skill,input.value==="auto"?(s?lvSet(lvApplied(s,skill)).toUpperCase():who.value.slice(5)):input.value]));
    const pages=weeklyPlan(pack,levels,enabled);
    if(!pages.length)throw Error(t("Select at least one page.","한 쪽 이상 선택하세요."));
    return {pages,enabled,levels};
  }
  function preview(){
    summary.replaceChildren();message.textContent="";
    try{
      const {pages}=chosen();el("strong",summary,pack.topic+" · "+pack.version+" · "+pages.length+t(" pages / ","쪽 / ")+pages.length/2+t(" sheets","장"));
      const list=el("ol",summary);for(const p of pages)el("li",list,p?p.level+" · "+p.title:t("Blank reverse","빈 뒷면"));
    }catch(e){message.textContent=e.message;}
  }
  function print(pages,title){
    const blocks=pages.map(p=>'<section class="sh-page">'+(p?'<img alt="'+escapeAttr(p.title)+'" src="'+p.image+'">':'')+'</section>');
    ltPrintDoc(escapeAttr(title),"A4 · 100% · "+t("long-edge duplex","양면 긴쪽 넘김"),blocks,
      "@page{size:A4;margin:0}.paper{padding:0}.sh-page{width:210mm;height:297mm;margin:0;padding:0;overflow:hidden}.sh-page img{display:block;width:100%;height:100%}");
  }
  async function refresh(){
    const seq=++generation;pack=null;choices=[];purposes=[];snapshots=[];fields.replaceChildren();history.replaceChildren();summary.replaceChildren();message.textContent="";
    const id=week.value,person=who.value;
    if(!id){message.textContent=t("Add a curriculum week first.","먼저 커리큘럼 주차를 등록하세요.");return;}
    const prefix=[owner,"assignment",person],keys=await weeklyData("getAllKeys",IDBKeyRange.bound(prefix,[...prefix,[]]));
    const digest=await weeklyData("get",[owner,"week",id]);
    const loaded=digest&&await weeklyData("get",[owner,"pack",digest]);
    if(seq!==generation||!active())return;
    snapshots=keys.reverse();snapshots.forEach((k,i)=>history.add(new Option(new Date(k[3]).toLocaleString(),String(i))));
    hash=digest;pack=loaded;
    if(!pack){message.textContent=t("Import the pack for this week.","이 주차의 자료를 불러오세요.");return;}
    const student=currentStudent(),defaults=student?.weeklyPrintDefaults;
    const scope=student?pack.pages:pack.pages.filter(p=>p.level===person.slice(5));
    for(const skill of new Set(scope.map(p=>p.skill))){
      const menu=select(fields,lvName(skill));
      const level=student?lvSet(lvApplied(student,skill)).toUpperCase():person.slice(5);
      menu.add(new Option(t("Applied","적용 레벨")+" · "+(level||"—"),"auto"));
      menu.add(new Option(t("Skip","제외"),"skip"));
      for(const g of new Set(pack.pages.filter(p=>p.skill===skill).map(p=>p.level)))menu.add(new Option(g,g));
      menu.value=defaults?.levels?.[skill]||"auto";if(menu.selectedIndex<0)menu.value="auto";
      choices.push({skill,input:menu});
    }
    for(const key of new Set(scope.map(p=>p.purpose))){
      const label=el("label",fields),box=el("input",label);box.type="checkbox";box.style.width="auto";
      box.checked=!defaults?.excluded?.includes(key);label.append(" "+(korean?{classwork:"수업",study:"학습",homework:"숙제",cards:"오리기",assessment:"평가"}[key]:key)+" ");
      purposes.push({key,input:box});
    }
    preview();
  }
  function reload(){refresh().catch(e=>{if(active())message.textContent=e.message;});}
  week.onchange=who.onchange=reload;fields.onchange=preview;
  input.onchange=async()=>{
    const file=input.files[0],id=week.value,seq=generation;input.value="";
    if(!file||!id)return;
    try{
      if(file.size>40*1024*1024)throw Error("Maximum 40 MB");
      const bytes=await file.arrayBuffer(),data=JSON.parse(new TextDecoder().decode(bytes));weeklyValidate(data);
      const digest=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes)),n=>n.toString(16).padStart(2,"0")).join("");
      if(!active()||seq!==generation)return;
      await weeklyData("put",[owner,"pack",digest],data);
      await weeklyData("put",[owner,"week",id],digest);if(active()&&seq===generation)reload();
    }catch(e){message.textContent=e.message;}
  };
  button(controls,t("Preview / save PDF","미리보기 / PDF 저장"),()=>print(chosen().pages,pack.topic));
  button(controls,t("Save student defaults","학생 기본값 저장"),()=>{
    const {enabled}=chosen(),s=currentStudent();if(!s)throw Error(t("Select a student.","학생을 선택하세요."));
    const old=s.weeklyPrintDefaults;
    s.weeklyPrintDefaults={levels:Object.fromEntries(choices.map(x=>[x.skill,x.input.value])),excluded:purposes.map(x=>x.key).filter(k=>!enabled.includes(k))};
    if(!saveKey("students")){if(old===undefined)delete s.weeklyPrintDefaults;else s.weeklyPrintDefaults=old;throw Error(ltSaveFailed());}
    message.textContent=t("Defaults saved.","기본값을 저장했습니다.");
  });
  button(controls,t("Add to batch","인쇄 목록에 추가"),()=>{
    batch.set(JSON.stringify([week.value,who.value]),{name:who.selectedOptions[0].textContent,pages:chosen().pages});
    let next=1;batchInfo.textContent=[...batch.values()].map(x=>{const first=next;next+=x.pages.length;return x.name+" · "+first+"–"+(next-1);}).join(" / ");
  });
  button(controls,t("Print batch","목록 함께 인쇄"),()=>{if(batch.size)print([...batch.values()].flatMap(x=>x.pages),"Weekly packs");});
  button(controls,t("Record assignment","배부 기록 저장"),async()=>{
    const {pages,levels}=chosen();if(!currentStudent())throw Error(t("Select a student.","학생을 선택하세요."));
    const words=pages.some(p=>p.skill==="vocabulary")?(pack.words[levels.vocabulary]||[]):[];
    const assigned=words.length&&confirm(t("Assign these words for future dictation?","다음 받아쓰기 범위로 이 단어를 배부할까요?")+"\n"+words.join(" · "))?words:[];
    await weeklyData("put",[owner,"assignment",who.value,Date.now(),crypto.randomUUID()],{week:week.value,hash,ids:pages.map(p=>p?.id??null),words:assigned});
    reload();
  });
  async function saved(){
    const seq=generation,key=snapshots[history.selectedIndex];if(!key)throw Error(t("Select an assignment.","배부 기록을 선택하세요."));
    const snap=await weeklyData("get",key),source=await weeklyData("get",[owner,"pack",snap.hash]);if(!active()||generation!==seq)throw Error("Selection changed");
    return {snap,source};
  }
  button(dialog,t("Reprint","다시 인쇄"),async()=>{const {snap,source}=await saved();const lookup=new Map(source.pages.map(p=>[p.id,p]));print(snap.ids.map(id=>id===null?null:lookup.get(id)),source.topic);});
  button(dialog,t("Assigned-word dictation","배부 단어 받아쓰기"),async()=>{
    const {snap}=await saved();if(!snap.words.length)throw Error(t("No assigned words.","배부한 단어가 없습니다."));
    const pages=[];for(let i=0;i<snap.words.length;i+=12) pages.push('<section class="sh-page"><header>Name __________________　 Date ____________</header><h3>ASSESSMENT</h3><h1>WORD DICTATION</h1>'+snap.words.slice(i,i+12).map((_,n)=>"<p>"+(i+n+1)+". __________________________________</p>").join("")+"</section>");
    ltPrintDoc("Word dictation",snap.words.join(" · "),pages,"header{text-align:right}h1,h3{text-align:center}.sh-page p{font-size:16pt;margin:17pt 0}");
  });
  dialog.showModal();reload();
}
