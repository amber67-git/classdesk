// One name for a curriculum week, the same in ClassDesk, Google Drive and Google Calendar:
//
//     26.12_3rd Week_At the Restaurant        (YY.MM_Nth Week_Topic — the Drive folder form)
//
// The week is ClassDesk's own (flowWeekKey in index.html): Monday–Sunday, named by the month its
// Thursday is in and which Thursday of that month it is. The topic is the English title of the plan.
//
//   node .github/scripts/week-names.mjs                        every week of plans/2027.csv
//   node .github/scripts/week-names.mjs --from 2026-12-14 --weeks 5
//   node .github/scripts/week-names.mjs --json                 [{start,end,endExclusive,name,…}]
//   node .github/scripts/week-names.mjs --plan path/to.csv
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

export const MONTHS=["JAN","FEB","MAR","APR","MAY","JUN","JUL","AUG","SEP","OCT","NOV","DEC"];
export const ordinal=n=>n+(n%100>=11&&n%100<=13?"th":["th","st","nd","rd"][n%10]||"th");

// The same rule as flowWeekKey(date) in index.html — week-names.test.mjs holds the two together.
export function weekKey(date){
  const thursday=new Date(date+"T12:00:00Z");
  thursday.setUTCDate(thursday.getUTCDate()+3-(thursday.getUTCDay()+6)%7);
  const [year,month,day]=thursday.toISOString().slice(0,10).split("-").map(Number);
  return {year,month:MONTHS[month-1],week:Math.ceil(day/7)};
}
// Monday of the week a plan row (year, "DEC", 3) is taught in; "" when that month has no such Thursday.
export function weekStart(year,month,week){
  const m=MONTHS.indexOf(String(month).toUpperCase());
  if(m<0||!(week>=1))return "";
  const first=new Date(Date.UTC(year,m,1,12));
  const thursday=new Date(Date.UTC(year,m,1+(4-first.getUTCDay()+7)%7+(week-1)*7,12));
  if(thursday.getUTCMonth()!==m)return "";
  thursday.setUTCDate(thursday.getUTCDate()-3);
  return thursday.toISOString().slice(0,10);
}
export const addDays=(date,n)=>{const d=new Date(date+"T12:00:00Z");d.setUTCDate(d.getUTCDate()+n);return d.toISOString().slice(0,10);};

// The name has to work as a folder name on a Windows PC too, where \ / : * ? " < > | are refused:
// "Communication: Then and Now" → "Communication - Then and Now", "Game / Coding Day" → "Game - Coding Day".
export function weekName({year,month,week,topic}){
  const mm=String(MONTHS.indexOf(String(month).toUpperCase())+1).padStart(2,"0");
  const title=String(topic||"").replace(/\s*[:/\\|]\s*/g," - ").replace(/[*?"<>]+/g,"").replace(/\s+/g," ").trim().replace(/^- | -$/g,"");
  return `${String(year).slice(-2)}.${mm}_${ordinal(Number(week))} Week_${title}`;
}

export function parseCsv(text){
  const rows=[];let row=[],cell="",quoted=false;
  const s=String(text).replace(/^﻿/,"");
  for(let i=0;i<s.length;i++){
    const ch=s[i];
    if(quoted){
      if(ch==='"'){if(s[i+1]==='"'){cell+='"';i++;}else quoted=false;}
      else cell+=ch;
    }else if(ch==='"')quoted=true;
    else if(ch===","){row.push(cell);cell="";}
    else if(ch==="\n"||ch==="\r"){
      if(ch==="\r"&&s[i+1]==="\n")i++;
      row.push(cell);rows.push(row);row=[];cell="";
    }else cell+=ch;
  }
  if(cell||row.length){row.push(cell);rows.push(row);}
  return rows;
}

// The plan's topic rows in order, numbered the way ClassDesk numbers them when it loads the plan
// (currRowsToItems): a row with only a year starts the year, the MONTH cell starts a month, and each
// row with a topic is the next week of that month. Rows without a topic are that topic's level rows.
export function planWeeks(csv){
  const rows=parseCsv(csv),clean=v=>String(v??"").trim();
  const head=rows.findIndex(r=>r.some(c=>/^topics?$/i.test(clean(c)))&&r.some(c=>/^month$/i.test(clean(c))));
  if(head<0)throw new Error("No heading row with MONTH and Topics.");
  const col=name=>rows[head].findIndex(c=>name.test(clean(c)));
  const cMonth=col(/^month$/i),cKo=col(/^주제$/),cEn=col(/^topics?$/i);
  const strip=v=>clean(v).replace(/^\[[^\]]+\]\s*/,"").replace(/\s*\n\s*/g," ");
  const out=[],count={};let year="",month="";
  for(const row of rows.slice(head+1)){
    const filled=row.map(clean).filter(Boolean);
    if(filled.length===1&&/^(19|20)\d\d$/.test(filled[0])){year=+filled[0];month="";continue;}
    const m=clean(row[cMonth]).split(/\s/)[0].toUpperCase();
    const mo=MONTHS.find(x=>m.startsWith(x));if(mo)month=mo;
    const en=strip(row[cEn]),ko=cKo<0?"":strip(row[cKo]);
    if(!en&&!ko)continue;
    if(!year||!month)continue;
    const key=year+"|"+month;count[key]=(count[key]||0)+1;
    const week=count[key],start=weekStart(year,month,week);
    out.push({year,month,week,topic:en||ko,ko,start,end:start&&addDays(start,6),endExclusive:start&&addDays(start,7),
      name:weekName({year,month,week,topic:en||ko})});
  }
  return out;
}

if(import.meta.url===pathToFileURL(process.argv[1]||"").href){
  const arg=k=>{const i=process.argv.indexOf(k);return i>0?process.argv[i+1]:"";};
  const weeks=planWeeks(readFileSync(arg("--plan")||"plans/2027.csv","utf8"));
  const from=arg("--from"),n=+arg("--weeks")||0;
  // --from any day: the list starts with the week that day is in.
  const first=from?addDays(from,-((new Date(from+"T12:00:00Z").getUTCDay()+6)%7)):"";
  let list=first?weeks.filter(w=>w.start&&w.start>=first):weeks;
  if(n)list=list.slice(0,n);
  if(process.argv.includes("--json"))console.log(JSON.stringify(list,null,1));
  else for(const w of list)console.log(`${w.start||"(no such week)"} ~ ${w.end||""}\t${w.name}`);
}
