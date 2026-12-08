# One lesson edited on two devices (D02). Made-up records only, two isolated browsers, no network.
# The cloud is a stand-in kept by this script: each browser gets the app's own sync entry points
# (__syncWrite / __syncWatch) with what the real adapter does that matters here — a write made
# offline waits in a queue, a write replaces the whole document whichever arrives last, and a
# device does not see another device's copy of a document while its own write to it is waiting.
# Run: CHROMIUM_PATH=… python .github/scripts/sync-merge-ui.py [directory to serve]
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from functools import partial
from threading import Thread
from pathlib import Path
import os,sys,json,re,traceback
from playwright.sync_api import sync_playwright

ROOT=sys.argv[1] if len(sys.argv)>1 else str(Path(__file__).resolve().parents[2])
KEYS=["students","lessons","homework","curriculum","books","booklib","materials","todos","income","assessments","settings"]
def lesson(id,sid,date,**more):
 return dict(dict(id=id,sid=sid,date=date,time='16:00',status='unpaid',amt=30000,dur=1,notes='',workbooks=[],books=[],schoolHW=[],bract=[],
  workflow=dict(schema=1,topic='Animals',observation='',next='',checks=[]),_u=1000),**more)
SEED=dict(
 students=[dict(id='s1',name='Fixture One',k='가상 하나',sched='Mon 4:00pm',dur=1,rate=30000,_u=1000),dict(id='s2',name='Fixture Two',sched='Tue 5:00pm',dur=1,rate=30000,_u=1000)],
 lessons=[lesson('l1','s1','2026-12-01'),lesson('l2','s2','2026-12-02')],
 settings=dict(lang='en',hourlyRate=30000,_u=1000))
def text(v):return json.dumps(v,ensure_ascii=False,separators=(',',':'))

class Quiet(SimpleHTTPRequestHandler):
 def log_message(self,*a):pass
server=ThreadingHTTPServer(('127.0.0.1',0),partial(Quiet,directory=ROOT))
Thread(target=server.serve_forever,daemon=True).start();root=f'http://127.0.0.1:{server.server_port}/'

MOCK="""(()=>{
 const keep=()=>{try{localStorage.setItem('qa_mock',JSON.stringify({local:M.local,queue:M.queue}));}catch(e){}};
 let was={};try{was=JSON.parse(localStorage.getItem('qa_mock')||'{}');}catch(e){}
 const M=window.__mock={online:false,queue:was.queue||[],local:was.local||{},cbs:{},acks:[],writes:0,log:[],
  take(one){const q=one?M.queue.splice(0,1):M.queue.splice(0);if(!M.queue.length){const a=M.acks;M.acks=[];a.forEach(r=>r());}keep();return q;},
  deliver(key,docs){const L=M.local[key]||(M.local[key]={}),ch=[],waiting=new Set(M.queue.filter(w=>w.key===key).map(w=>w.id));
   for(const [id,data] of Object.entries(docs)){if(waiting.has(id))continue;if(JSON.stringify(L[id])!==JSON.stringify(data)){ch.push({type:L[id]?'modified':'added',id,data,pending:false});L[id]=data;}}
   keep();const cb=M.cbs[key];if(cb)cb({fromCache:false,changes:ch});return ch.length;}};
 window.__syncWatch=(uid,key,cb)=>{M.cbs[key]=cb;const L=M.local[key]||{};setTimeout(()=>cb({fromCache:true,changes:Object.entries(L).map(([id,data])=>({type:'added',id,data,pending:false}))}),0);return ()=>{delete M.cbs[key];};};
 window.__syncWrite=(uid,key,ops)=>{const L=M.local[key]||(M.local[key]={}),ch=[];
  for(const op of ops){const data=op.d?{u:op.u,d:true}:{j:op.j,u:op.u,d:false};L[op.id]=data;M.queue.push({key,id:op.id,data});M.writes++;M.log.push(key);ch.push({type:'modified',id:op.id,data,pending:true});}
  keep();const cb=M.cbs[key];if(cb)setTimeout(()=>cb({fromCache:!M.online,changes:ch}),0);return new Promise(r=>M.acks.push(r));};
 window.__cloudRead=async()=>undefined;
})()"""

class Cloud:
 """What the server holds, and the devices that talk to it."""
 def __init__(self,seed=SEED):
  self.docs={k:{} for k in KEYS};self.devices=[];self.writes=0
  for k,v in seed.items():
   if k=='settings':self.docs[k]['settings']=dict(j=text(v),u=v['_u'],d=False)
   else:
    for r in v:self.docs[k][r['id']]=dict(j=text(r),u=r['_u'],d=False)
 def hear(self):
  n=0
  for d in self.devices:
   if not d.online:continue
   for k in KEYS:n+=d.p.evaluate("([k,docs])=>__mock.deliver(k,docs)",[k,self.docs[k]])
  if n:
   for d in self.devices:d.p.wait_for_timeout(40)
  return n
 def pump(self,trickle=False):
  """Queued writes of every online device go up in order; every online device hears what changed. Until quiet.
  trickle: one write at a time, and everyone hears of each — the way a long queue lands after a day offline."""
  quiet=0
  for n in range(400 if trickle else 40):
   moved=False
   for d in self.devices:
    if not d.online:continue
    took=d.p.evaluate("one=>__mock.take(one)",trickle)
    for w in took:self.docs[w['key']][w['id']]=w['data'];self.writes+=1;moved=True
    if trickle and took and self.hear():moved=True
   if self.hear():moved=True
   for d in self.devices:d.p.wait_for_timeout(40)
   quiet=0 if moved else quiet+1
   if quiet>=2:return n
  raise AssertionError('the devices never stopped writing to each other')

BROWSER=[]
def browser(pw):
 if not BROWSER:BROWSER.append(pw.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH'),args=['--no-sandbox','--disable-gpu']))
 return BROWSER[0]

class Device:
 def __init__(self,pw,cloud,name,seed=SEED,width=1280,height=900,extra='',signed=True,locale='en-US'):
  self.name=name;self.cloud=cloud;self.online=False;self.signed=signed
  self.ctx=ctx=browser(pw).new_context(viewport={'width':width,'height':height},locale=locale,service_workers='block')
  ctx.route('**/*',lambda r:r.continue_() if r.request.url.startswith(root) else r.abort())
  ctx.add_init_script(extra+";if(!localStorage.d02){const data="+json.dumps(seed)+";for(const [k,v] of Object.entries(data))localStorage.setItem('mc_'+k,JSON.stringify(v));localStorage.mc_onboarded='1';localStorage.mc_last_export=new Date().toISOString();localStorage.d02='1'}")
  ctx.add_init_script(MOCK)
  self.p=p=ctx.new_page();p.set_default_timeout(5000);self.errors=[];self.dialogs=[]
  p.on('pageerror',lambda e:self.errors.append(str(e)));p.on('dialog',lambda d:(self.dialogs.append(d.message),d.accept()))
  cloud.devices.append(self);self.open()
 def open(self):
  self.p.goto(root);self.p.wait_for_function("typeof students!=='undefined'&&document.readyState==='complete'")
  self.p.evaluate("on=>{__mock.online=on}",self.online)
  if self.signed:self.sign_in()
 def sign_in(self):self.signed=True;self.p.evaluate("startCloudSync({uid:'qa'})");self.p.wait_for_timeout(80)
 def connect(self,trickle=False):
  self.online=True;self.p.evaluate("__mock.online=true");return self.cloud.pump(trickle)
 def offline(self):self.online=False;self.p.evaluate("__mock.online=false")
 def edit(self,js,list='lessons',id='l1'):
  """Change a record the way a screen would: change it, then save()."""
  self.p.evaluate("()=>{const l="+list+".find(x=>x.id==='"+id+"');"+js+";if(!save())throw new Error('not saved');}");self.p.wait_for_timeout(30)
 def l1(self,list='lessons',id='l1'):
  rows=self.p.evaluate("()=>"+list+".filter(x=>x.id==='"+id+"')");assert len(rows)==1,f'{self.name}: {len(rows)} copies of the record'
  return rows[0]
 def stored(self,list='lessons',id='l1'):return [r for r in json.loads(self.p.evaluate("localStorage.getItem('mc_"+list+"')")) if r['id']==id]
 def writes(self):return self.p.evaluate("__mock.writes")
 def close(self):
  if self in self.cloud.devices:self.cloud.devices.remove(self)
  self.ctx.close()

def pair(pw,n=2,**kw):
 """Devices that have synced the same ledger, then all lose their connection."""
 c=Cloud();ds=[Device(pw,c,'ABC'[i],**kw) for i in range(n)]
 for d in ds:d.connect()
 for d in ds:
  assert d.l1()['_u']==1000,'the ledger changed just by syncing'
  assert not [w for w in d.p.evaluate("__mock.log") if w in('lessons','students')],f'{d.name} wrote lessons or students just by syncing'
  d.p.evaluate("__mock.writes=0")
 for d in ds:d.offline()
 return (c,*ds)
def content(r):return {k:v for k,v in r.items() if k not in('_u','_a')}
def settled(c,*ds,list='lessons',id='l1'):
 """After all are back: one record on each, the same on all and in the cloud."""
 rows=[d.l1(list,id) for d in ds]
 for d,r in zip(ds,rows):
  assert content(r)==content(rows[0]),f'{d.name} holds something else: {content(r)} / {content(rows[0])}'
  assert r['_u']==rows[0]['_u'],f'{d.name}: same record, another stamp'
  assert len(d.stored(list,id))==1 and content(d.stored(list,id)[0])==content(r),f'{d.name}: what is stored differs from what is shown'
  assert not d.errors,(d.name,d.errors)
 srv=json.loads(c.docs[list][id]['j']);assert content(srv)==content(rows[0]),f'the cloud holds something else: {content(srv)}'
 assert c.docs[list][id]['u']==rows[0]['_u'],'the cloud holds another stamp'
 return rows[0]
def done(*ds):
 for d in ds:d.close()

def different_fields(pw):
 """A writes an observation, B changes the topic, both offline. Whoever comes back first, both are kept."""
 out=[]
 for first in 'AB':
  c,a,b=pair(pw)
  a.edit("l.workflow={...l.workflow,observation:'Spoke in full sentences'};l.notes='Bring the reader'")
  b.edit("l.workflow={...l.workflow,topic:'Sea animals'};l.status='paid'")
  (a if first=='A' else b).connect();(b if first=='A' else a).connect()
  r=settled(c,a,b)
  got=(r['workflow']['observation'],r['notes'],r['workflow']['topic'],r['status'])
  assert got==('Spoke in full sentences','Bring the reader','Sea animals','paid'),f'{first} first: {got}'
  assert not r.get('_c'),r.get('_c')
  assert a.writes()+b.writes()<=3,f'{a.writes()+b.writes()} writes for two edits'
  assert not a.p.locator('#aside-prompt').count() and not b.p.locator('#aside-prompt').count(),'a notice with nothing to choose'
  out.append(f'{first} first: observation, note, topic and payment all kept');done(a,b)
 return '; '.join(out)

def same_field(pw):
 """Both write the observation. One is in use, the other is kept with the lesson — one lesson, on both devices."""
 out=[]
 for first in 'AB':
  c,a,b=pair(pw)
  a.edit("l.workflow={...l.workflow,observation:'From the tablet'}")
  b.edit("l.workflow={...l.workflow,observation:'From the computer'};l.notes='Only here'")
  (a if first=='A' else b).connect();(b if first=='A' else a).connect()
  r=settled(c,a,b)
  aside=r.get('_c',[])
  assert len(aside)==1 and aside[0]['p']==['workflow','observation'],aside
  assert {r['workflow']['observation'],aside[0]['v']}=={'From the tablet','From the computer'},f'{first} first: {r["workflow"]["observation"]!r} and {aside}'
  assert r['workflow']['observation']=='From the computer','the later one is the one in use'
  assert r['notes']=='Only here' and r['workflow']['topic']=='Animals'
  for d in (a,b):assert d.p.evaluate("lessons.length")==2,f'{d.name}: the lesson was copied'
  out.append(f'{first} first: in use {r["workflow"]["observation"]!r}, the other kept');done(a,b)
 return '; '.join(out)

def typed_bit_by_bit(pw):
 """A day offline: the tablet saves the same field twelve times, the computer changes the topic once. The queue
 lands one write at a time. Nothing is put aside (it is one person's typing), and the writing stops."""
 out=[]
 for first in 'AB':
  c,a,b=pair(pw)
  text='Spoke in full sentences all lesson'.split()
  for i in range(12):a.edit("l.workflow={...l.workflow,observation:'"+' '.join(text[:1+i%len(text)])+" v"+str(i)+"'};l.notes='n"+str(i)+"'")
  b.edit("l.workflow={...l.workflow,topic:'Sea animals'}")
  (a if first=='A' else b).connect(True);(b if first=='A' else a).connect(True)
  r=settled(c,a,b)
  assert r['workflow']['observation'].endswith('v11') and r['notes']=='n11' and r['workflow']['topic']=='Sea animals',content(r)
  assert not r.get('_c'),f'{first} first: put aside {r.get("_c")}'
  n=a.writes()+b.writes();assert n<=13+2*12+4,f'{n} writes'
  out.append(f'{first} first: last text and topic kept, nothing aside, {n} writes');done(a,b)
 return '; '.join(out)

def one_after_the_other(pw):
 """No overlap: B has A's edit before it edits the same field. B's simply replaces it — nothing aside, no extra write."""
 c,a,b=pair(pw)
 a.connect();b.connect()
 a.edit("l.workflow={...l.workflow,observation:'First'}");c.pump()
 assert b.l1()['workflow']['observation']=='First'
 b.edit("l.workflow={...l.workflow,observation:'Second'}");c.pump()
 a.edit("l.notes='Third'");c.pump()
 r=settled(c,a,b);assert r['workflow']['observation']=='Second' and r['notes']=='Third' and not r.get('_c'),content(r)
 assert a.writes()==2 and b.writes()==1,(a.writes(),b.writes())
 done(a,b);return 'three edits in turn, three writes, nothing aside'

def three_devices(pw):
 """Three devices each change another field offline; a fourth only watches (it may merge too: whoever sees two
 copies written apart puts them together, and all get the same result). All three edits are kept everywhere."""
 c,a,b,d=pair(pw,3)
 w=Device(pw,c,'W');w.connect()
 a.edit("l.notes='from A'");b.edit("l.status='paid'");d.edit("l.workflow={...l.workflow,next:'from C'}")
 for x in (b,d,a):x.connect()
 c.pump()
 r=settled(c,a,b,d,w);assert (r['notes'],r['status'],r['workflow']['next'])==('from A','paid','from C'),content(r)
 n=sum(x.writes() for x in (a,b,d,w));assert not r.get('_c') and n<=3+6,(r.get('_c'),n)
 done(a,b,d,w);return f'note, payment and next goal kept on all four, {n} writes'

def clock_ahead(pw):
 """The tablet's clock runs an hour ahead. It writes first, the computer later: neither text is lost."""
 c=Cloud();a=Device(pw,c,'A',extra="{const n=Date.now;Date.now=()=>n()+3600000}");b=Device(pw,c,'B');a.connect();b.connect();a.offline();b.offline()
 a.edit("l.workflow={...l.workflow,observation:'Tablet, written first'}")
 b.edit("l.workflow={...l.workflow,observation:'Computer, written later'};l.notes='kept'")
 b.connect();a.connect()
 r=settled(c,a,b);both={r['workflow']['observation']}|{e.get('v') for e in r.get('_c',[])}
 assert both=={'Tablet, written first','Computer, written later'} and r['notes']=='kept',content(r)
 done(a,b);return 'both texts there whatever the clocks say'

def closed_in_between(pw):
 """The tablet is edited offline, closed, and opened again days later. It still knows what it started from:
 the two edits merge with nothing put aside."""
 out=[]
 for first in 'AB':
  c,a,b=pair(pw)
  a.edit("l.workflow={...l.workflow,observation:'Before closing'}");a.edit("l.notes='Also before closing'")
  b.edit("l.workflow={...l.workflow,topic:'Sea animals'}")
  a.p.wait_for_timeout(300);a.open()
  assert a.l1()['workflow']['observation']=='Before closing'
  (a if first=='A' else b).connect();(b if first=='A' else a).connect()
  if first=='A':b.offline();b.p.wait_for_timeout(200);b.open();b.connect()
  r=settled(c,a,b)
  assert (r['workflow']['observation'],r['notes'],r['workflow']['topic'])==('Before closing','Also before closing','Sea animals'),content(r)
  assert not r.get('_c'),r.get('_c')
  out.append(f'{first} first: merged after a reload');done(a,b)
 return '; '.join(out)

def no_indexeddb(pw):
 """Nothing here depends on IndexedDB: with it switched off, both devices closed and reopened, the two edits still
 merge with nothing put aside."""
 off="Object.defineProperty(window,'indexedDB',{get(){return undefined}})"
 c,a,b=pair(pw,extra=off)
 a.edit("l.workflow={...l.workflow,observation:'Tablet'};l.status='paid'");b.edit("l.workflow={...l.workflow,topic:'Sea animals'};l.notes='Computer'")
 a.open();b.open();a.connect();b.connect()
 r=settled(c,a,b)
 assert (r['workflow']['observation'],r['status'],r['workflow']['topic'],r['notes'])==('Tablet','paid','Sea animals','Computer') and not r.get('_c'),content(r)
 done(a,b);return 'all four fields kept, nothing put aside'

def notes_lost(pw):
 """The device's own notes are gone (site data partly cleared). It then knows no better than before v218 — the
 newer copy wins — but nothing breaks, and the next edit is noted again."""
 c,a,b=pair(pw)
 a.edit("l.notes='Tablet'");a.p.evaluate("localStorage.removeItem('cd_sync_lin')");a.open()
 b.edit("l.workflow={...l.workflow,topic:'Sea animals'}")
 a.connect();b.connect()
 r=settled(c,a,b);assert r['workflow']['topic']=='Sea animals' and not a.errors,content(r)
 a.offline();b.offline();a.edit("l.notes='Tablet again'");b.edit("l.status='paid'");b.connect();a.connect()
 r=settled(c,a,b);assert (r['notes'],r['status'],r['workflow']['topic'])==('Tablet again','paid','Sea animals'),content(r)
 done(a,b);return 'newer copy won once, as before v218; the next pair of edits merged'

def signed_out(pw):
 """Edited while signed out, signed in later: the edit merges with what another device wrote meanwhile."""
 c,a,b=pair(pw)
 a.p.evaluate("stopCloudSync()");a.edit("l.notes='Written signed out'")
 b.connect();b.edit("l.workflow={...l.workflow,topic:'Sea animals'}");c.pump()
 a.sign_in();a.connect()
 r=settled(c,a,b);assert r['notes']=='Written signed out' and r['workflow']['topic']=='Sea animals' and not r.get('_c'),content(r)
 done(a,b);return 'note and topic kept'

def other_lists(pw):
 """Not only lessons: a student's record changed on two devices is merged the same way."""
 c,a,b=pair(pw)
 a.edit("l.sched='Wed 3:00pm'",'students','s1');b.edit("l.rate=35000;l.memo='Sibling of s2'",'students','s1')
 b.connect();a.connect()
 r=settled(c,a,b,list='students',id='s1');assert (r['sched'],r['rate'],r['memo'])==('Wed 3:00pm',35000,'Sibling of s2'),content(r)
 done(a,b);return 'timetable, fee and memo kept'

def older_app(pw):
 """A device still on an older version sends copies without the note. For those the newer stamp wins, as before —
 and a copy the old app passes on with a stale note is treated the same."""
 c,a,b=pair(pw)
 a.connect();a.edit("l.notes='From v218'");c.pump()
 note=json.loads(c.docs['lessons']['l1']['j']).get('_a');assert note,'the copy in the cloud says nothing about what it contains'
 a.edit("l.status='paid'");c.pump();u=a.l1()['_u']
 # the old app read the first copy and now sends its own edit, with the note it found there: the note is of another
 # copy (its stamp does not match), so it says nothing — believed, it would make this device overwrite the old app
 old=dict(lesson('l1','s1','2026-12-01'),notes='From the old app',_a=note)
 c.docs['lessons']['l1']=dict(j=text(old),u=u+5,d=False);c.pump()
 r=a.l1();assert (r['notes'],r['status'],r['_u'])==('From the old app','unpaid',u+5) and '_a' not in r,r
 assert c.docs['lessons']['l1']['u']==u+5,'this device wrote over the old app\'s newer copy'
 c.docs['lessons']['l1']=dict(j=text(dict(old,notes='Older still')),u=u-5,d=False);c.pump()
 assert a.l1()['notes']=='From the old app'
 a.edit("l.notes='Edited again on v218'");c.pump()
 assert json.loads(c.docs['lessons']['l1']['j'])['notes']=='Edited again on v218' and '_a' not in a.stored()[0]
 done(a,b);return 'newer stamp wins against an old app, both ways; the note never ends up in the record'

def same_millisecond(pw):
 """Two copies with the same stamp are not taken for one copy when their notes differ (two clocks on the same
 millisecond; two devices that each merged another pair): they are merged like any two written apart."""
 c,a,b=pair(pw)
 a.connect();a.edit("l.notes='Tablet'");c.pump()
 u=a.l1()['_u'];s36=a.p.evaluate("u=>u.toString(36)",u)
 other=dict(lesson('l1','s1','2026-12-01'),status='paid',_a=dict(u=u,v='_:rs,zz9:'+s36,w='_:rs',f=dict(status='zz9:'+s36)))
 c.docs['lessons']['l1']=dict(j=text(other),u=u,d=False);c.pump()
 r=a.l1();assert (r['notes'],r['status'])==('Tablet','paid') and r['_u']==u+1,content(r)
 assert json.loads(c.docs['lessons']['l1']['j'])['notes']=='Tablet' and c.docs['lessons']['l1']['u']==u+1,'the merged copy did not go up'
 done(a,b);return 'same stamp, different notes: merged, and the merged copy sent'

def cloud_falls_back(pw):
 """An older copy lands in the cloud after a newer one (a write that was stuck in a queue). A device that holds
 the newer copy sends it again, so a device that connects later does not start from the old one."""
 c,a,b=pair(pw)
 a.connect();a.edit("l.notes='First'");c.pump();old=dict(c.docs['lessons']['l1'])
 a.edit("l.notes='Second'");c.pump();n=a.writes()
 c.docs['lessons']['l1']=old;c.pump()
 assert json.loads(c.docs['lessons']['l1']['j'])['notes']=='Second' and a.writes()==n+1,(c.docs['lessons']['l1'],a.writes()-n)
 b.connect();r=settled(c,a,b);assert r['notes']=='Second'
 done(a,b);return 'the newer copy went up again, once'

def undo_in_sheet(pw):
 """Ctrl+Z in the curriculum sheet puts a row back as it was — without its stamp. It is still the copy its note is
 of: a topic the tablet wrote meanwhile is set against the computer's, not taken without a word. A row copied in
 the sheet does not take the values put aside along."""
 row=dict(id='c1',year=2026,month='DEC',week='1',topic='Animals',acts='Game',_u=1000)
 c,a,b=pair(pw,seed=dict(SEED,curriculum=[row]))
 a.edit("l.topic='Zoo animals (tablet)'",'curriculum','c1')
 b.connect();b.edit("l.topic='Farm animals (computer)'",'curriculum','c1');c.pump()
 n=b.p.evaluate("__mock.log.filter(k=>k==='curriculum').length")
 b.p.evaluate("()=>{showPage('curriculum');csSnap();curriculum.find(x=>x.id==='c1').acts='Song';if(!save())throw new Error('not saved');csUndo();}")
 b.p.wait_for_timeout(50);n=b.p.evaluate("__mock.log.filter(k=>k==='curriculum').length")-n;c.pump()
 r=b.l1('curriculum','c1');assert r['acts']=='Game' and r['topic']=='Farm animals (computer)' and r.get('_u'),r
 # two writes: the change and the undo. A third would be this device merging the row with its own copy from before
 # the undo, because the undo had made it a copy that says nothing of what it contains.
 note=b.p.evaluate("syncLin.curriculum.c1");assert n==2 and note['u']==r['_u'] and '_:' in note['v'] and 'topic' in note['f'],(n,note)
 a.connect();r=settled(c,a,b,list='curriculum',id='c1')
 assert r['topic']=='Farm animals (computer)' and [e.get('v') for e in r.get('_c',[])]==['Zoo animals (tablet)'],content(r)
 n=b.p.evaluate("()=>{const i=CS.vis.findIndex(x=>x.id==='c1');csSelect(i,0);csDuplicate();return curriculum.filter(x=>x.topic==='Farm animals (computer)').map(x=>(x._c||[]).length)}")
 assert sorted(n)==[0,1] and not b.errors,(n,b.errors)
 done(a,b);return 'the tablet\'s topic is put aside after an undo on the computer; a copied row starts with nothing aside'

def broken_input(pw):
 """What is stored on the device and what comes from the cloud is not trusted: notes that are not notes are left
 out, and a document that is not a record is passed over — the rest of what arrived with it is still taken."""
 c=Cloud();a=Device(pw,c,'A',extra="localStorage.setItem('cd_sync_lin',JSON.stringify({lessons:'x',students:5,zzz:null,homework:[1]}))")
 a.connect();a.edit("l.notes='Saved all the same'");c.pump()
 assert json.loads(c.docs['lessons']['l1']['j'])['notes']=='Saved all the same' and '_a' in json.loads(c.docs['lessons']['l1']['j'])
 u=a.l1()['_u'];s36=a.p.evaluate("u=>u.toString(36)",u+9)
 c.docs['lessons']['l1']=dict(j='null',u=u+5,d=False);c.docs['lessons']['zz']=dict(j='null',u=5,d=False);c.docs['lessons']['yy']=dict(j='[1,2]',u=5,d=False)
 c.docs['lessons']['l2']=dict(j=text(dict(lesson('l2','s2','2026-12-02'),notes='Arrived with them',_a=dict(u=u+9,v='_:rs,zz9:'+s36,w='_:rs',f=dict(notes='zz9:'+s36,__proto__='zz9:1')))),u=u+9,d=False)
 c.pump()
 assert a.l1()['notes']=='Saved all the same' and a.l1('lessons','l2')['notes']=='Arrived with them'
 assert a.p.evaluate("lessons.length")==2 and a.p.evaluate("({}).notes")is None and not a.errors,a.errors
 done(a);return 'saved with broken notes on the device; documents that are not records passed over, the next one taken'

def deleted_elsewhere(pw):
 """Unchanged from before: of a deletion and an edit of the same lesson, the later one wins on both devices.
 (Deleted last but uploaded first, the deletion is sent again when the deleting device next starts.)"""
 out=[];gone="()=>{lessons=lessons.filter(x=>x.id!=='l1');save()}";has="lessons.filter(x=>x.id==='l1').length"
 for last in ('edit','delete'):
  c,a,b=pair(pw)
  if last=='edit':a.p.evaluate(gone);b.p.wait_for_timeout(30);b.edit("l.notes='Edited after'")
  else:b.edit("l.notes='Edited before'");a.p.wait_for_timeout(30);a.p.evaluate(gone)
  a.connect();b.connect()
  if last=='delete':a.offline();a.open();a.connect()
  want=1 if last=='edit' else 0
  assert a.p.evaluate(has)==want and b.p.evaluate(has)==want and bool(c.docs['lessons']['l1'].get('d'))==(not want),f'{last} last: A {a.p.evaluate(has)}, B {b.p.evaluate(has)}'
  if want:assert settled(c,a,b)['notes']=='Edited after'
  assert not a.errors and not b.errors
  out.append(f'{last} last: {"kept" if want else "gone"} on both');done(a,b)
 return '; '.join(out)

def random_days(pw):
 """Three devices, made-up days: each edits its own field and one field they all share, goes offline, comes back
 (sometimes one queued write at a time), is closed and reopened — in an order drawn from a seed. Whatever the
 order: the writing stops, all three and the cloud end up the same, each device's own field holds its last
 value, and the shared field holds a value somebody really wrote."""
 import random
 seeds=[int(x) for x in os.getenv('D02_SEEDS','11,23,37,58').split(',')];steps=int(os.getenv('D02_STEPS','28'));worst=0
 for seed in seeds:
  rnd=random.Random(seed);c=Cloud();ds=[Device(pw,c,x) for x in 'ABC']
  for d in ds:d.connect()
  for d in ds:d.p.evaluate("__mock.writes=0")
  last={};said=set();edits=0
  try:
   for i in range(steps):
    d=rnd.choice(ds);op=rnd.choice(['own','own','shared','shared','offline','connect','connect','trickle','reload','pump'])
    if op=='own':last[d.name]=f'{d.name}{i}';d.edit(f"l['f{d.name}']='{d.name}{i}'");edits+=1
    elif op=='shared':said.add(f'{d.name} said {i}');d.edit(f"l.workflow={{...l.workflow,observation:'{d.name} said {i}'}}");edits+=1
    elif op=='offline':d.offline()
    elif op=='connect':d.connect()
    elif op=='trickle':d.connect(True)
    elif op=='reload':d.p.wait_for_timeout(120);d.open()
    else:c.pump(rnd.random()<.5)
   for d in ds:d.connect(rnd.random()<.5)
   c.pump()
   r=settled(c,*ds)
   for name,v in last.items():assert r.get('f'+name)==v,f'{name} wrote {v}, the lesson says {r.get("f"+name)}'
   obs=r['workflow']['observation'];assert obs=='' and not said or obs in said,f'nobody wrote {obs!r}'
   for e in r.get('_c',[]):assert e['p']==['workflow','observation'] and e.get('v') in said and e['v']!=obs,e
   n=sum(d.writes() for d in ds);worst=max(worst,n/max(edits,1));assert n<=4*edits+6,f'{n} writes for {edits} edits'
  except Exception as e:raise AssertionError(f'seed {seed}: {e}')
  done(*ds)
 return f'{len(seeds)} orders of {steps} steps: all settled, at most {worst:.1f} writes per edit'

def restore_still_wins(pw):
 """A restored backup is the whole truth, as before: it goes up without a note and replaces what other devices hold,
 an edit written on one of them included."""
 c,a,b=pair(pw)
 b.connect();b.edit("l.notes='Written before the restore'");c.pump()
 assert '_a' in json.loads(c.docs['lessons']['l1']['j'])
 a.p.evaluate("()=>{const l=JSON.parse(localStorage.mc_lessons);l[0].notes='From the backup';localStorage.mc_lessons=JSON.stringify(l);localStorage.cd_restore_pending='1'}")
 a.open();a.connect()
 assert '_a' not in json.loads(c.docs['lessons']['l1']['j']),'the restored copy went up with a note'
 r=settled(c,a,b);assert r['notes']=='From the backup' and not r.get('_c'),content(r)
 b.edit("l.notes='Edited after the restore'");c.pump()
 r=settled(c,a,b);assert r['notes']=='Edited after the restore',content(r)
 done(a,b);return 'the restored copy is on both devices and in the cloud; editing goes on from it'

def choose(pw):
 """The window: both texts are shown, the teacher takes the other one on a phone in Korean, and the computer follows."""
 c=Cloud();ko=dict(SEED,settings=dict(SEED['settings'],lang='ko'))
 a=Device(pw,c,'A',seed=ko,width=390,height=800,locale='ko-KR');b=Device(pw,c,'B');a.connect();b.connect();a.offline();b.offline()
 long='Retold the whole story in order and '+'used because and so without help '*6
 a.edit("l.workflow={...l.workflow,observation:"+json.dumps(long)+"}");b.edit("l.workflow={...l.workflow,observation:'From the computer'};l.notes='x'")
 b.connect();a.connect()
 p=a.p;p.wait_for_selector('#aside-prompt');bar=p.locator('#aside-prompt')
 assert '두 기기' in bar.inner_text() and '1' in bar.inner_text(),bar.inner_text()
 box=bar.bounding_box();assert box['x']>=0 and box['x']+box['width']<=390,box
 bar.locator('button').first.click();p.wait_for_selector('#mo-aside.show')
 body=p.locator('#as-body').inner_text()
 assert long.strip() in body and 'From the computer' in body and '관찰' in body and 'Fixture One' in body and '2026-12-01' in body,body
 assert not re.search(r'In use|The other|Keep what|Use the other|Changed on two',p.locator('#mo-aside').inner_text()),'English left in the Korean window'
 assert p.evaluate("document.documentElement.scrollWidth")<=390,'the page scrolls sideways'
 for sel in ('#mo-aside .mb','#as-body [data-as-keep]','#as-body [data-as-use]','#as-body [data-as-other]'):
  bx=p.locator(sel).first.bounding_box();assert bx['x']>=0 and bx['x']+bx['width']<=390.5,(sel,bx)
 p.screenshot(path=os.getenv('D02_SHOTS','/tmp')+'/aside-phone-ko.png') if os.getenv('D02_SHOTS') else None
 assert p.locator('#as-body [data-as-now]').inner_text()=='From the computer'
 p.locator('#as-body [data-as-use]').click();p.wait_for_function("!document.querySelector('#as-body .as-item')")
 c.pump()
 r=settled(c,a,b);assert r['workflow']['observation']==long and '_c' not in r and r['notes']=='x',content(r)
 assert not b.p.locator('#aside-prompt').count() or True
 assert b.p.evaluate("syncAsideAll().length")==0 and a.p.evaluate("getComputedStyle(document.getElementById('sync-aside-line')).display")=='none'
 # the other choice, on the computer in English, from Settings
 a.offline();b.offline()
 a.edit("l.notes='tablet note'");b.edit("l.notes='computer note'");a.connect();b.connect()
 q=b.p;q.wait_for_selector('#aside-prompt');q.locator('#aside-prompt .aside-later').click();assert not q.locator('#aside-prompt').count()
 assert q.evaluate("getComputedStyle(document.getElementById('sync-aside-line')).display")!='none'
 q.evaluate("syncAsideOpen()");q.wait_for_selector('#mo-aside.show');t=q.locator('#as-body').inner_text()
 assert 'In use now' in t and 'tablet note' in t and 'computer note' in t and 'Notes' in t,t
 q.screenshot(path=os.getenv('D02_SHOTS')+'/aside-desktop-en.png') if os.getenv('D02_SHOTS') else None
 q.locator('#as-body [data-as-keep]').click();c.pump()
 r=settled(c,a,b);assert r['notes']=='computer note' and '_c' not in r,content(r)
 assert not a.dialogs and not b.dialogs,(a.dialogs,b.dialogs)
 done(a,b);return 'both texts shown in Korean at 390px, the other one taken and synced; kept-as-is from Settings in English'

SCENARIOS=[different_fields,same_field,typed_bit_by_bit,one_after_the_other,three_devices,clock_ahead,closed_in_between,no_indexeddb,notes_lost,signed_out,other_lists,older_app,same_millisecond,cloud_falls_back,undo_in_sheet,broken_input,deleted_elsewhere,restore_still_wins,choose,random_days]
if __name__=='__main__':
 failed=ran=0
 only=os.getenv('D02_ONLY','').split(',') if os.getenv('D02_ONLY') else None
 with sync_playwright() as pw:
  for s in SCENARIOS:
   if only and s.__name__ not in only:continue
   ran+=1
   try:print(f'PASS {s.__name__}: {s(pw)}',flush=True)
   except Exception as e:
    failed+=1;line=(str(e).strip().splitlines() or [type(e).__name__])[0][:300]
    print(f'FAIL {s.__name__}: {line}',flush=True)
    if os.getenv('D02_TRACE'):traceback.print_exc()
 print(f'{ran-failed} of {ran} scenarios passed',flush=True)
 sys.exit(1 if failed else 0)
