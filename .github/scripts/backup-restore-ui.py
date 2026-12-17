# Restoring a backup (D01). Synthetic students only, an isolated browser, no network.
# Every scenario starts from the same made-up ledger and says what the browser held before and after.
# Run: CHROMIUM_PATH=… python .github/scripts/backup-restore-ui.py [directory to serve]
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from functools import partial
from threading import Thread
from pathlib import Path
from hashlib import sha256
import os,sys,json,re,traceback
from playwright.sync_api import sync_playwright

ROOT=sys.argv[1] if len(sys.argv)>1 else str(Path(__file__).resolve().parents[2])
def lesson(id,sid,date,note=''):
 return dict(id=id,sid=sid,date=date,time='16:00',status='paid',amt=30000,dur=1,notes=note,workbooks=[],books=[],schoolHW=[],bract=[])
SEED=dict(
 students=[dict(id='s1',name='Fixture One',k='가상 하나',sched='Mon 4:00pm',dur=1,rate=30000),dict(id='s2',name='Fixture Two',sched='Tue 5:00pm',dur=1,rate=30000),dict(id='s3',name='Fixture Three',sched='Wed 5:00pm',dur=1,rate=30000)],
 lessons=[lesson('l1','s1','2026-12-01'),lesson('l2','s1','2026-12-08'),lesson('l3','s2','2026-12-02'),lesson('l4','s3','2026-12-03')],
 homework=[dict(id='h1',sid='s1',lid='l1',assigned='2026-12-01',due='2026-12-08',content='Read 5 pages',status='not_started',memo='')],
 settings=dict(lang='en',hourlyRate=30000))
def text(v):return json.dumps(v,ensure_ascii=False,separators=(',',':'))
def v1(**lists):
 return {'app':'classdesk','version':1,'exportedAt':'2026-12-07T01:00:00.000Z','data':{'mc_'+k:(v if isinstance(v,str) else text(v)) for k,v in lists.items()}}
SMALLER=dict(students=SEED['students'][:2],lessons=SEED['lessons'][:3],settings=dict(lang='en',hourlyRate=45000))   # no homework at all

class Quiet(SimpleHTTPRequestHandler):
 def log_message(self,*a):pass
server=ThreadingHTTPServer(('127.0.0.1',0),partial(Quiet,directory=ROOT))
Thread(target=server.serve_forever,daemon=True).start();root=f'http://127.0.0.1:{server.server_port}/'

AT_START={'mc_migr_booklib_order_v8'}     # written by the app itself when it opens
STALE="()=>{for(let i=0;i<60;i++)localStorage.setItem('mc_stale_'+i,JSON.stringify('x'+i));}"   # entries a backup does not have
DUMP="()=>{const o={};for(let i=0;i<localStorage.length;i++){const k=localStorage.key(i);if(k.startsWith('mc_')||k==='gcse_cx')o[k]=localStorage.getItem(k);}return o;}"
def short(d):return {k:(sha256(d[k].encode()).hexdigest()[:12] if k in d else None) for k in ['mc_students','mc_lessons','mc_homework','mc_settings']}
QUOTA="""cap=>{const real=Storage.prototype.setItem;Storage.prototype.setItem=function(k,v){if(this===localStorage){let t=0;for(let i=0;i<localStorage.length;i++){const kk=localStorage.key(i);if(kk!==k)t+=kk.length+localStorage.getItem(kk).length;}
 if(t+String(k).length+String(v).length>cap){const e=new Error('synthetic quota');e.name='QuotaExceededError';throw e;}}return real.call(this,k,v);};}"""
TOTAL="()=>{let t=0;for(let i=0;i<localStorage.length;i++){const k=localStorage.key(i);t+=k.length+localStorage.getItem(k).length;}return t;}"
NO_LEDGER="()=>{const real=Storage.prototype.setItem;Storage.prototype.setItem=function(k,v){if(String(k).startsWith('mc_')){const e=new Error('synthetic: storage refuses');e.name='QuotaExceededError';throw e;}return real.call(this,k,v);};}"

class Page:
 def __init__(self,pw,seed=SEED,width=1280,height=900,journal=None):
  self.b=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH'),args=['--no-sandbox','--disable-gpu'])
  ctx=self.b.new_context(viewport={'width':width,'height':height},locale='en-US',service_workers='block',accept_downloads=True)
  ctx.route('**/*',lambda r:r.continue_() if r.request.url.startswith(root) else r.abort())
  extra="" if journal is None else "localStorage.setItem('cd_restore_journal',"+json.dumps(journal)+");"
  if seed is not None:ctx.add_init_script("if(!localStorage.d01){const data="+json.dumps(seed)+";for(const [k,v] of Object.entries(data))localStorage.setItem('mc_'+k,JSON.stringify(v));localStorage.mc_onboarded='1';"+extra+"localStorage.d01='1'}")
  self.p=p=ctx.new_page();p.set_default_timeout(5000);self.dialogs=[];self.accept=True;self.errors=[]
  p.on('dialog',lambda d:(self.dialogs.append(d.message),d.accept() if self.accept else d.dismiss()))
  p.on('pageerror',lambda e:self.errors.append(str(e)))
  p.goto(root);self.ready();p.evaluate("window.__same=1")
 def ready(self):self.p.wait_for_function("typeof students!=='undefined'&&document.readyState==='complete'")
 def dump(self):return self.p.evaluate(DUMP)
 def same_page(self):return self.p.evaluate("window.__same===1")          # false once the app has reloaded
 def pending(self):return self.p.evaluate("localStorage.getItem('cd_restore_pending')")
 def journal(self):return self.p.evaluate("localStorage.getItem('cd_restore_journal')")
 def pick(self,payload,name='backup.json'):
  raw=payload if isinstance(payload,(bytes,str)) else json.dumps(payload)
  self.p.locator('#backup-file-inp').set_input_files({'name':name,'mimeType':'application/json','buffer':raw.encode() if isinstance(raw,str) else raw})
  self.p.locator('#mo-restore.show').wait_for(timeout=3000)
  return self.p.locator('#mo-restore')
 def go(self):
  with self.p.expect_navigation():self.p.locator('#rs-go').click()
  self.ready()
 def close(self):self.b.close()

def refused(pw,payload,needle):
 """The file is refused in the preview and the browser holds exactly what it held."""
 q=Page(pw);before=q.dump()
 m=q.pick(payload)
 err=m.locator('.rs-err').inner_text()
 assert 'Nothing on this browser was changed' in err and needle in err,err
 assert not m.locator('#rs-go').is_visible(),'a refused file must not offer the restore'
 m.locator('#rs-cancel').click()
 after=q.dump()
 assert after==before,(short(before),short(after))
 assert q.same_page() and q.pending() is None and q.journal() is None and not q.errors,q.errors
 q.close();return short(before),short(after)

def settings_only(pw):
 """The audit's case: a backup that holds the settings and nothing else."""
 b,a=refused(pw,v1(settings=dict(lang='en',hourlyRate=45000)),'Students is missing from the file')
 return f'students/lessons/homework/settings hashes before {b} == after {a}'
def damaged(pw):
 good=v1(**SEED);n=0
 cases=[
  (v1(students='{"oops":1}',lessons=SEED['lessons'],settings=SEED['settings']),'Students is not in the form'),
  ({**good,'data':{'mc_students':SEED['students'],'mc_lessons':SEED['lessons']}},'cannot be read'),                      # values that are not text
  (v1(students=SEED['students'],lessons='[{"id":"l1","sid":"s1"'),'Lessons cannot be read'),                             # cut short
  (v1(students=SEED['students'],lessons=[SEED['lessons'][0],None,'x']),'Lessons has 2 entries that are not records'),
  (v1(students=[],lessons=SEED['lessons']),'4 records belong to students, but the file has no students'),
  (v1(students=SEED['students'],settings=[1,2]),'Settings is not in the form'),
  ({**good,'version':3},'newer ClassDesk'),
  ({'app':'classdesk','version':1,'data':{}},'empty'),
  ({'app':'other','version':1,'data':{'mc_students':'[]'}},"doesn't look like a ClassDesk backup"),
 ]
 for payload,needle in cases:refused(pw,payload,needle);n+=1
 return f'{n} damaged files refused, storage identical each time'

def export_of(q):
 with q.p.expect_download() as d:q.p.evaluate("exportBackup()")
 return json.loads(Path(d.value.path()).read_text(encoding='utf8'))
def tampered(pw):
 """A version 2 file names its own contents, so a part that was cut out or changed afterwards is seen."""
 q=Page(pw);payload=export_of(q);q.close()
 assert payload['version']==2 and payload['appVersion'] and set(payload['manifest'])==set(payload['data'])
 cut=json.loads(json.dumps(payload));del cut['data']['mc_lessons']
 refused(pw,cut,'Lessons is missing from the file')
 edited=json.loads(json.dumps(payload));edited['data']['mc_lessons']=text(SEED['lessons'][:1])
 refused(pw,edited,'Lessons is not the same as when the backup was made')
 bare=json.loads(json.dumps(payload));del bare['manifest']
 refused(pw,bare,"list of contents is missing")
 return 'a removed list, an edited list and a missing list of contents are each refused'

def old_format(pw):
 """A complete backup in the old format (version 1) restores, with counts and references as in the file."""
 q=Page(pw);before=q.dump()
 payload=v1(**SMALLER);payload['data'].update(mc_onboarded='1',gcse_api_key='OLD_KEY',other_app='x')
 q.p.evaluate(STALE);before=q.dump()
 m=q.pick(payload);rows=m.locator('.rs-tbl tbody').inner_text()
 assert re.search(r'Students\s+3\s+2',rows) and re.search(r'Lessons\s+4\s+3',rows) and re.search(r'Homework\s+1\s+not in the file\s+all 1 removed',rows),rows
 assert '2 entries in the file are not ClassDesk data' in m.inner_text()
 assert m.locator('#rs-go').is_disabled(),'a list that would be emptied has to be confirmed by name'
 assert 'no Homework' in m.locator('.rs-ack').inner_text()
 assert q.dump()==before,'looking at the preview changed something'
 m.locator('#rs-ack').check();q.go()
 after=q.dump()
 for k,v in payload['data'].items():
  if k.startswith('mc_'):assert json.loads(after[k])==json.loads(v),k
 # nothing the file does not have is left behind: the browser holds the file's entries and no others
 assert set(after)-AT_START=={k for k in payload['data'] if k.startswith('mc_')},sorted(set(after)-AT_START)
 assert q.p.evaluate("localStorage.getItem('gcse_api_key')") is None and q.p.evaluate("localStorage.getItem('other_app')") is None
 assert q.p.evaluate("[students.length,lessons.length,homework.length,lessons.every(l=>students.some(s=>s.id===l.sid)),settings.hourlyRate]")==[2,3,0,True,45000]
 assert q.pending()=='1' and q.journal() is None
 assert 'Backup restored: 2 students, 3 lessons' in q.p.locator('#app-toast').inner_text()
 # the copy of what was there before, kept apart from localStorage
 copies=q.p.evaluate("recoveryList()")
 assert len(copies)==1 and copies[0]['data']==before,'the copy kept before the restore is not what the browser held'
 # … and put back from Settings → Backup
 q.p.evaluate("showPage('settings')");q.p.locator('.stab-btn',has_text='Backup').click()
 row=q.p.locator('#backup-copies .rs-copy');assert '3 students' in row.inner_text() and '4 lessons' in row.inner_text(),row.inner_text()
 row.get_by_role('button',name='Put back').click()
 m=q.p.locator('#mo-restore.show');rows=m.locator('.rs-tbl tbody').inner_text()
 assert re.search(r'Students\s+2\s+3',rows) and re.search(r'Homework\s+—\s+1|Homework\s+0\s+1',rows),rows
 q.go()
 back=q.dump()
 assert {k:json.loads(v) for k,v in back.items()}=={k:json.loads(v) for k,v in before.items()},(sorted(back),sorted(before))
 assert 'The earlier data was put back: 3 students, 4 lessons' in q.p.locator('#app-toast').inner_text()
 assert len(q.p.evaluate("recoveryList()"))==2 and not q.errors,q.errors
 q.close();return f'3→2 students, 4→3 lessons, homework 1→0 after confirming; put back: {short(before)} == {short(back)}'

def round_trip(pw):
 """Export (version 2), change the ledger, restore: every stored text is the exported one again."""
 q=Page(pw);payload=export_of(q)
 q.p.evaluate("()=>{lessons.splice(0,2);students[0].name='Changed after export';homework.length=0;save();}")
 assert q.p.evaluate("JSON.parse(localStorage.mc_lessons).length")==2
 m=q.pick(payload);rows=m.locator('.rs-tbl tbody').inner_text()
 assert re.search(r'Lessons\s+2\s+4',rows) and re.search(r'Homework\s+0\s+1',rows),rows
 assert m.locator('#rs-go').is_enabled() and m.locator('#rs-ack').count()==0
 q.go();after=q.dump()
 assert {k:v for k,v in after.items() if k!='mc_last_export'}==payload['data'],'the restored texts are not the exported ones'
 assert q.p.evaluate("[students.length,lessons.length,homework.length,students[0].name,lessons.every(l=>students.some(s=>s.id===l.sid)),homework.every(h=>lessons.some(l=>l.id===h.lid))]")==[3,4,1,'Fixture One',True,True]
 q.close();return 'all stored texts equal the exported file; 3 students, 4 lessons, 1 homework, every reference resolves'

def deleted_student(pw):
 """Lessons of a student deleted before the backup are normal: said, not refused, and restored as they are."""
 q=Page(pw);m=q.pick(v1(students=SEED['students'][:2],lessons=SEED['lessons'],homework=SEED['homework'],settings=SEED['settings']))
 assert '1 records are of students who are not in this file' in m.locator('.rs-notes').inner_text() and m.locator('#rs-go').is_enabled()
 q.go();assert q.p.evaluate("[students.length,lessons.length]")==[2,4]
 q.close();return 'restored with a note: 2 students, 4 lessons (1 of a deleted student)'

def fresh_browser_export(pw):
 """A browser that never stored a student list exports the list it shows, so its file is whole."""
 q=Page(pw,seed=None);assert q.p.evaluate("localStorage.getItem('mc_students')") is None
 payload=export_of(q);n=len(json.loads(payload['data']['mc_students']))
 assert n==q.p.evaluate("students.length")>0 and q.p.evaluate("p=>backupInspect(p,{}).ok",payload)
 q.close();return f'the file names its {n} built-in students and passes the check'

def no_room(pw):
 """The backup needs more room than the browser has: the old data is written back and checked."""
 q=Page(pw);q.p.evaluate(STALE);before=q.dump()
 big=v1(students=SEED['students'],lessons=[lesson(f'x{i}','s1','2026-11-01','note '*40) for i in range(300)],settings=SEED['settings'])
 q.pick(big);q.p.evaluate(QUOTA,q.p.evaluate(TOTAL)+3000)
 q.p.locator('#mo-restore #rs-ack').check();q.p.locator('#rs-go').click()
 q.p.wait_for_function("!backupBusy");q.p.wait_for_timeout(200)
 after=q.dump()
 assert after==before,(short(before),short(after))
 assert q.same_page() and q.pending() is None and q.journal() is None
 assert any('put back as it was' in d for d in q.dialogs),q.dialogs
 assert q.p.evaluate("recoveryList()")[0]['data']==before and not q.errors,q.errors
 q.close();return f'restore refused by storage; hashes before {short(before)} == after {short(after)}'

def cannot_save(pw):
 """Storage takes nothing at all: found out with one small entry, before anything is removed."""
 q=Page(pw);before=q.dump();q.pick(v1(**SEED))
 q.p.evaluate("()=>{Storage.prototype.setItem=function(){const e=new Error('synthetic: blocked');e.name='QuotaExceededError';throw e;};}")
 q.p.locator('#rs-go').click();q.p.wait_for_function("!backupBusy")
 assert q.dump()==before and q.same_page() and q.pending() is None and q.journal() is None
 assert any('Nothing on this browser was changed' in d for d in q.dialogs),q.dialogs
 q.close();return 'nothing removed, the teacher is told nothing was changed'

def unfinished(pw):
 """Neither the new data nor the old can be written. It is said as it is, sync stays off, and the copy brings the data back."""
 q=Page(pw);q.p.evaluate(STALE);before=q.dump();q.pick(v1(**SMALLER));q.p.evaluate(NO_LEDGER)
 q.p.locator('#mo-restore #rs-ack').check();q.p.locator('#rs-go').click()
 back=q.p.locator('#mo-restore-back.show');back.wait_for()
 said=back.inner_text()
 assert 'did not finish' in said and 'safe on this browser: 3 students, 4 lessons' in said and 'no student list' in said,said
 assert not any('restored to how it was' in d or 'put back as it was' in d for d in q.dialogs),q.dialogs
 assert q.pending() is None and json.loads(q.journal())['step']=='write'
 q.p.reload();q.ready()                                    # the next start, storage working again
 back=q.p.locator('#mo-restore-back.show');back.wait_for()
 q.p.mouse.click(4,4);q.p.keyboard.press('Escape');assert back.is_visible(),'the choice must not be dismissed'
 assert q.p.evaluate("(()=>{startCloudSync({uid:'qa'});return [syncUser===null,save(),document.getElementById('onboard-ov')===null];})()")==[True,False,True]
 assert not set(q.dump())-AT_START,'the half-restored browser was written to before the choice'
 back.get_by_role('button',name='Put back the data from before the restore').click()
 m=q.p.locator('#mo-restore.show');m.wait_for();assert 'The copy this browser kept' in m.inner_text()
 q.go();after=q.dump()
 assert {k:json.loads(v) for k,v in after.items()}=={k:json.loads(v) for k,v in before.items()},(short(before),short(after))
 assert q.journal() is None and q.p.locator('#mo-restore-back.show').count()==0 and q.p.evaluate("!restoreInterrupted")
 q.close();return f'journal kept, sync and saving off, choice cannot be dismissed; after putting back {short(before)} == {short(after)}'

def no_indexeddb(pw):
 """Where the browser keeps no copy of its own, the copy is a downloaded file, and the teacher is asked before going on."""
 block="()=>{Object.defineProperty(window,'indexedDB',{value:{open(){throw new Error('synthetic: no IndexedDB');}}});}"
 q=Page(pw);before=q.dump();q.pick(v1(**SMALLER));q.p.evaluate(block);q.accept=False
 q.p.locator('#mo-restore #rs-ack').check()
 with q.p.expect_download() as d:q.p.locator('#rs-go').click()
 q.p.wait_for_function("!backupBusy")
 saved=json.loads(Path(d.value.path()).read_text(encoding='utf8'))
 assert d.value.suggested_filename.startswith('classdesk-before-restore-') and saved['data']==before and saved['version']==2
 assert q.dump()==before and q.same_page() and q.journal() is None and q.pending() is None,'declining must change nothing'
 q.accept=True;q.pick(v1(**SMALLER));q.p.locator('#mo-restore #rs-ack').check()
 with q.p.expect_download():q.go()
 assert q.p.evaluate("[students.length,lessons.length]")==[2,3]
 q.close();return 'the copy is a file holding the earlier data; declining changes nothing, accepting restores'

def stale_journal(pw):
 """A journal from before anything was changed (the copy step) is not an unfinished restore."""
 q=Page(pw,journal=json.dumps({'at':'2026-12-07T01:00:00.000Z','step':'copy'}))
 assert q.journal() is None and q.p.locator('#mo-restore-back.show').count()==0 and q.p.evaluate("!restoreInterrupted")
 q.close();return 'removed at start, no question asked'

def phone_and_language(pw):
 """The preview fits a phone, has no Korean in the English app, and is Korean in the Korean app."""
 q=Page(pw,width=390,height=844);m=q.pick(v1(**SMALLER))
 said=m.inner_text();assert not re.search('[가-힣]',said),said
 box=m.locator('.mb');assert box.evaluate("e=>e.scrollWidth<=e.clientWidth&&e.getBoundingClientRect().right<=innerWidth")
 assert m.locator('.mb').get_attribute('role')=='dialog'
 q.close()
 q=Page(pw,seed=dict(SEED,settings=dict(lang='ko',hourlyRate=30000)));m=q.pick(v1(settings=dict(lang='ko')))
 said=m.inner_text();assert '복원 전 확인' in said and '이 파일은 복원할 수 없습니다' in said and '학생' in said,said
 assert not re.search(r'[A-Za-z]{4,}',said.replace('backup.json','').replace('ClassDesk','')),said
 q.close();return '390px wide without sideways scroll; English without Korean, Korean without English'

SCENARIOS=[settings_only,damaged,tampered,old_format,round_trip,deleted_student,fresh_browser_export,no_room,cannot_save,unfinished,no_indexeddb,stale_journal,phone_and_language]
failed=0
with sync_playwright() as pw:
 for s in SCENARIOS:
  try:print(f'PASS {s.__name__}: {s(pw)}',flush=True)
  except Exception as e:
   failed+=1;line=(str(e).strip().splitlines() or [type(e).__name__])[0][:300]
   print(f'FAIL {s.__name__}: {line}',flush=True)
   if os.getenv('D01_TRACE'):traceback.print_exc()
print(f'{len(SCENARIOS)-failed} of {len(SCENARIOS)} scenarios passed',flush=True)
sys.exit(1 if failed else 0)
