# Money received ahead of its lessons (v229). Synthetic students and amounts only, an isolated browser, no network.
# The browser's clock is held at 17 December 2026 (KST), so "this month" is December 2026 on every run.
# Run: CHROMIUM_PATH=… python .github/scripts/advance-ui.py [directory to serve] [directory for screenshots]
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from functools import partial
from threading import Thread
from pathlib import Path
from datetime import datetime,timezone
import os,sys,json,re,traceback
from playwright.sync_api import sync_playwright

ROOT=sys.argv[1] if len(sys.argv)>1 else str(Path(__file__).resolve().parents[2])
SHOTS=sys.argv[2] if len(sys.argv)>2 else None
NOW=datetime(2026,12,17,3,0,0,tzinfo=timezone.utc)       # noon in Seoul
NOV,DEC,JAN,FEB='2026-11','2026-12','2027-01','2027-02'
def lesson(id,sid,date,amt,status='paid'):
 return dict(id=id,sid=sid,date=date,time='16:00',status=status,amt=amt,dur=1,notes='',workbooks=[],books=[],schoolHW=[],bract=[])
def adv(id='a1',month=DEC,amt=25000,note='',used=''):return dict(id=id,month=month,amt=amt,note=note,used=used)
def seed(lang='en',**advances):
 """Three students: one who pays the month ahead, one who pays after, one archived with no class. advances: s1=[…]"""
 students=[
  dict(id='s1',name='Fixture One',k='가상 하나',parent='Parent One',sched='Mon 16:00',dur=1,rate=30000,ptype='prepay'),
  dict(id='s2',name='Fixture Two',k='가상 둘',sched='Tue 17:00',dur=1,rate=40000,ptype='postpay'),
  dict(id='s3',name='Fixture Three',k='가상 셋',sched='',dur=1,rate=40000,archived=True,endDate='2026-10-31'),
 ]
 for s in students:
  if s['id'] in advances:s['advances']=advances[s['id']]
 return dict(students=students,
  lessons=[lesson('l1','s1','2026-12-07',30000),lesson('l2','s1','2026-12-14',30000),lesson('l3','s1','2026-12-21',30000),lesson('l4','s1','2026-12-28',30000),
           lesson('l5','s2','2026-12-01',40000),lesson('l6','s2','2026-12-08',40000,'unpaid')],
  homework=[],settings=dict(lang=lang,hourlyRate=40000))

class Quiet(SimpleHTTPRequestHandler):
 def log_message(self,*a):pass
server=ThreadingHTTPServer(('127.0.0.1',0),partial(Quiet,directory=ROOT))
Thread(target=server.serve_forever,daemon=True).start();root=f'http://127.0.0.1:{server.server_port}/'

# What the page works out for a student's month, and everything it has stored about lessons.
MONTH="([sid,m])=>{const c=calcM(sid,m);return [c.exp,c.paidT,c.diff,c.ov,carryM(sid,m).amt];}"
LEDGER="()=>students.map(s=>{const c={...s};delete c._u;delete c._a;return c;})"
REFUSE="()=>{const real=Storage.prototype.setItem;Storage.prototype.setItem=function(k,v){if(String(k)==='mc_students'){const e=new Error('synthetic: storage refuses');e.name='QuotaExceededError';throw e;}return real.call(this,k,v);};}"

class Page:
 def __init__(self,pw,data=None,width=1280,height=900):
  self.data=data or seed()
  self.b=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH'),args=['--no-sandbox','--disable-gpu'])
  self.ctx=ctx=self.b.new_context(viewport={'width':width,'height':height},locale='en-US',service_workers='block',device_scale_factor=2 if SHOTS else 1)
  ctx.route('**/*',lambda r:r.continue_() if r.request.url.startswith(root) else r.abort())
  ctx.add_init_script("if(!localStorage.adv){const data="+json.dumps(self.data)+";for(const [k,v] of Object.entries(data))localStorage.setItem('mc_'+k,JSON.stringify(v));localStorage.mc_onboarded='1';localStorage.adv='1';}")
  # whether a browser lets a page copy differs from machine to machine: the page is given a clipboard that takes anything,
  # and the one case about a browser that refuses swaps it for one that does
  ctx.add_init_script("Object.defineProperty(navigator,'clipboard',{configurable:true,value:{writeText:()=>Promise.resolve()}});")
  self.p=p=ctx.new_page();p.set_default_timeout(5000);self.dialogs=[];self.accept=True;self.errors=[]
  p.clock.set_fixed_time(NOW)
  p.on('dialog',lambda d:(self.dialogs.append(d.message),d.accept() if self.accept else d.dismiss()))
  p.on('pageerror',lambda e:self.errors.append(str(e)))
  self.open()
 def open(self):
  p=self.p;p.goto(root);p.wait_for_function("typeof students!=='undefined'&&document.readyState==='complete'")
  assert p.evaluate("td()")=='2026-12-17',p.evaluate("td()")
  p.evaluate("showPage('payments')");p.locator('.pm-tab-btn[data-tab=summary]').click();p.locator('#pm-rows .pr').first.wait_for()
 def go(self,month):self.p.evaluate("m=>pmGoMonth(m)",month)
 def month(self,sid,m):return self.p.evaluate(MONTH,[sid,m])
 def months(self):return {(sid,m):self.month(sid,m) for sid in ['s1','s2','s3'] for m in [NOV,DEC,JAN,FEB]}
 def ledger(self):return self.p.evaluate(LEDGER)
 def raw(self,k):return self.p.evaluate("k=>localStorage.getItem(k)",k)
 def stored(self,sid):return next(s for s in json.loads(self.raw('mc_students')) if s['id']==sid)
 def figures(self):return {k:self.p.locator('#pm-'+k).inner_text() for k in ['ex','pd','rm','pd-adv','rm-adv']}
 def row(self,name):return self.p.locator('#pm-rows .pr',has_text=name)
 def cells(self,name):return self.row(name).locator(':scope > div').all_inner_texts()
 def card(self):return [re.sub(r'\s+',' ',t).strip() for t in self.p.locator('#pm-adv-body .inc-row').all_inner_texts()]
 def window(self):return self.p.locator('#mo-advance.show')
 def add(self,sid=None,month=None,amt=None,note=None,used=None):
  self.p.locator('button[onclick="openAdvModal()"]').click();w=self.window();w.wait_for()
  self.fill(sid=sid,month=month,amt=amt,note=note,used=used);return w
 def fill(self,sid=None,month=None,amt=None,note=None,used=None):
  p=self.p
  if sid is not None:p.locator('#am-sid').select_option(sid)
  if month is not None:p.locator('#am-month').fill(month)
  if amt is not None:p.locator('#am-amt').fill(str(amt))
  if note is not None:p.locator('#am-note').fill(note)
  if used is not None:p.locator('#am-used').fill(used)
 def save(self):self.p.locator('#mo-advance button[onclick="saveAdv()"]').click()
 def saved(self):self.save();self.p.locator('#mo-advance.show').wait_for(state='hidden')
 def request(self,name):
  """The payment request for the month on screen: what the window says, and the message itself."""
  self.row(name).locator('.pm-req').click();m=self.p.locator('#mo-msgpreview.show');m.wait_for()
  out=(self.p.locator('#msgpreview-title').inner_text(),self.p.locator('#msgpreview-text').inner_text())
  self.p.evaluate("closeModal('mo-msgpreview')");return out
 def close(self):
  assert not self.errors,self.errors
  self.b.close()
def digits(s):return int(re.sub(r'\D','',s) or 0)
def shot(q,name,sel=None):
 if SHOTS:
  Path(SHOTS).mkdir(parents=True,exist_ok=True)
  (q.p.locator(sel) if sel else q.p).screenshot(path=str(Path(SHOTS)/name))

def add_and_show(pw):
 """An amount above the month's fee is written down: it stands beside the figures, and every figure stays what it was."""
 q=Page(pw);lessons=q.raw('mc_lessons');settings=q.raw('mc_settings');months=q.months();dec=q.figures()
 assert dec['pd-adv']=='' and dec['rm-adv']=='' and 'Nothing for this month' in q.p.locator('#pm-adv-body').inner_text()
 assert not q.p.locator('#pm-rows .pm-adv').count()
 q.go(JAN);jan=q.figures();title0,message0=q.request('Fixture One');q.go(DEC)
 assert title0=='Payment message copied!' and '120,000' in message0,(title0,message0)
 w=q.add()
 assert w.locator('#am-title').inner_text()=='Add amount received in advance' and q.p.locator('#am-month').input_value()==DEC
 assert q.p.locator('#am-sid option').all_inner_texts()==['Select a student','Fixture One · 가상 하나','Fixture Two · 가상 둘']      # not the archived one
 assert not q.p.locator('#am-delete').is_visible() and q.p.locator('#am-used').input_value()==''
 q.fill(sid='s1',amt=25000,note='above the fee');shot(q,'advance-window-desktop-en.png','#mo-advance .mb');q.saved()
 # the month it came in
 assert q.card()==['Fixture One Received this month · above the fee ₩25,000'],q.card()
 cells=q.cells('Fixture One');assert digits(cells[3])==120000 and cells[4].split('\n')[0]=='₩120,000' and '+ ₩25,000 in advance' in cells[4] and cells[5]=='—',cells
 now=q.figures();assert now=={**dec,'pd-adv':'+ ₩25,000 received in advance'},(now,dec)
 assert 'in advance' not in ' '.join(q.cells('Fixture Two'))
 shot(q,'advance-december-desktop-en.png')
 # nothing that is worked out or stored about lessons moved
 assert q.months()==months and q.raw('mc_lessons')==lessons and q.raw('mc_settings')==settings
 rec=q.stored('s1')['advances'];assert len(rec)==1 and {k:rec[0][k] for k in ['month','amt','note','used']}==dict(month=DEC,amt=25000,note='above the fee',used=''),rec
 kept={s['id']:s for s in q.ledger()};base={s['id']:s for s in q.data['students']}
 assert kept['s2']==base['s2'] and kept['s3']==base['s3'] and {k:v for k,v in kept['s1'].items() if k!='advances'}==base['s1']
 # the month after: beside Remaining, and Remaining is the whole fee
 q.go(JAN)
 cells=q.cells('Fixture One');assert cells[5].split('\n')[0]=='₩120,000' and 'Held in advance ₩25,000 · Dec' in cells[5] and 'in advance' not in cells[4],cells
 assert q.figures()=={**jan,'rm-adv':'₩25,000 held in advance, not taken off'},q.figures()
 assert q.card()==['Fixture One Held since Dec · above the fee ₩25,000'],q.card()
 title,message=q.request('Fixture One')
 assert message==message0 and title=='Payment message copied! — ₩25,000 received in advance is not taken off this amount',(title,message)
 shot(q,'advance-january-desktop-en.png')
 # a browser that will not copy shows the message to copy by hand, and says the same about the held amount
 q.p.evaluate("()=>{Object.defineProperty(navigator,'clipboard',{configurable:true,value:{writeText:()=>Promise.reject(new Error('synthetic: no clipboard'))}});}")
 title,message=q.request('Fixture One')
 assert message==message0 and title=='Payment message (copy manually) — ₩25,000 received in advance is not taken off this amount',(title,message)
 q.open();q.go(JAN)
 # paying January by the button still pays the whole month, and the held amount stays held
 q.row('Fixture One').locator('button[onclick^="markAllPaid"]').click()
 assert '(₩120,000)' in q.dialogs[-1],q.dialogs
 assert q.month('s1',JAN)[:3]==[120000,120000,0] and 'Held in advance ₩25,000 · Dec' in q.cells('Fixture One')[5]
 assert q.stored('s1')['advances']==rec
 # months before it came in, and a later one
 q.go(NOV);assert 'Nothing for this month' in q.p.locator('#pm-adv-body').inner_text() and not q.p.locator('#pm-rows .pm-adv').count()
 q.go(FEB);assert q.card()==['Fixture One Held since Dec · above the fee ₩25,000']
 # it is there after the page is opened again
 q.open();assert q.card()==['Fixture One Received this month · above the fee ₩25,000'] and '+ ₩25,000 in advance' in q.cells('Fixture One')[4]
 q.close();return 'December and January: Expected, Collected, Remaining, every lesson and the payment message are what they were'

def used_then_deleted(pw):
 """Once the teacher says it was used, it leaves the months after; deleting it leaves no trace on the student."""
 q=Page(pw,seed(s1=[adv(note='above the fee')]));lessons=q.raw('mc_lessons');months=q.months()
 q.go(JAN);q.row('Fixture One').locator('.pm-adv button').click();w=q.window();w.wait_for()
 assert w.locator('#am-title').inner_text()=='Edit amount received in advance' and q.p.locator('#am-sid').is_disabled() and q.p.locator('#am-sid').input_value()=='s1'
 assert [q.p.locator('#am-'+k).input_value() for k in ['month','amt','note','used']]==[DEC,'25000','above the fee',''] and q.p.locator('#am-delete').is_visible()
 q.fill(used=JAN);q.saved()
 assert q.p.locator('#pm-mon').input_value()==JAN                                 # still on the month on screen
 assert q.card()==['Fixture One From Dec · used this month · above the fee ₩25,000'],q.card()
 assert 'in advance' not in ' '.join(q.cells('Fixture One')) and q.figures()['rm-adv']==''
 title,_=q.request('Fixture One');assert title=='Payment message copied!',title
 q.go(FEB);assert 'Nothing for this month' in q.p.locator('#pm-adv-body').inner_text() and not q.p.locator('#pm-rows .pm-adv').count()
 q.go(DEC);assert q.card()==['Fixture One Received this month · used in Jan · above the fee ₩25,000'],q.card()
 assert '+ ₩25,000 in advance' in q.cells('Fixture One')[4] and q.figures()['pd-adv']=='+ ₩25,000 received in advance'
 assert q.months()==months and q.raw('mc_lessons')==lessons
 # an entry saved for a month that the screen does not show takes the screen to the month it came in
 q.go(NOV);q.add(sid='s2',month=JAN,amt=10000);q.saved()
 assert q.p.locator('#pm-mon').input_value()==JAN and q.card()[-1]=='Fixture Two Received this month ₩10,000',(q.p.locator('#pm-mon').input_value(),q.card())
 # delete: asked first, and "no" keeps it
 q.go(DEC);q.accept=False;q.p.locator('#pm-adv-body .bic').click();q.window().wait_for();q.p.locator('#am-delete').click()
 assert q.dialogs[-1]=='Delete this entry?' and q.window().is_visible() and len(q.stored('s1')['advances'])==1
 q.accept=True;q.p.locator('#am-delete').click();q.p.locator('#mo-advance.show').wait_for(state='hidden')
 assert 'advances' not in q.stored('s1') and 'Nothing for this month' in q.p.locator('#pm-adv-body').inner_text()
 assert {k:v for k,v in q.stored('s1').items() if k not in('_u','_a')}=={k:v for k,v in q.data['students'][0].items() if k!='advances'}
 assert q.months()==months and q.raw('mc_lessons')==lessons
 q.close();return 'used in January: gone from February, still shown where it came in; deleted: the student record is as before'

def refused(pw):
 """What cannot be saved is said, and nothing is written; a save the browser refuses leaves the student as it was."""
 q=Page(pw);before=q.raw('mc_students')
 q.add(amt=25000);q.save();assert q.dialogs[-1]=='Select a student' and q.window().is_visible()
 q.fill(sid='s1',amt=0);q.save();assert q.dialogs[-1]=='Enter an amount greater than 0.' and q.window().is_visible()
 q.fill(amt=-500);q.save();assert q.dialogs[-1]=='Enter an amount greater than 0.'
 q.fill(amt=25000,month='');q.save();assert q.dialogs[-1]=='Pick a month.'
 q.fill(month=DEC,used=NOV);q.save();assert q.dialogs[-1]=='The month it was used in cannot be before the month it was received.' and q.window().is_visible()
 assert q.raw('mc_students')==before and all('advances' not in s for s in q.ledger())
 q.fill(used='');q.p.evaluate(REFUSE);q.save()
 assert q.window().is_visible(),'the window closed although nothing was saved'
 assert q.raw('mc_students')==before and all('advances' not in s for s in q.ledger()),q.ledger()
 q.close();return 'no student, no amount, no month, used before received, storage full: nothing written each time'

def archived_student(pw):
 """Money held for a student who has left stays in sight, and the student's own window does not lose it."""
 q=Page(pw,seed(s3=[adv(month=NOV,amt=40000)],s1=[adv(id='a2')]))
 assert 'Fixture Three' in q.p.locator('#pm-rows').inner_text() and 'Held in advance ₩40,000 · Nov' in q.cells('Fixture Three')[5]
 assert q.figures()['rm-adv']=='₩40,000 held in advance, not taken off' and q.figures()['pd-adv']=='+ ₩25,000 received in advance'
 q.go('2026-10');assert 'Fixture Three' not in q.p.locator('#pm-rows').inner_text()             # before it came in, and no class: not listed
 q.go(DEC);q.row('Fixture Three').locator('.pm-adv button').click();q.window().wait_for()
 assert 'Fixture Three · 가상 셋' in q.p.locator('#am-sid option').all_inner_texts() and q.p.locator('#am-sid').input_value()=='s3'
 q.p.evaluate("closeModal('mo-advance')")
 # the student's own window is saved: the list it does not show is still on the record
 q.p.evaluate("showPage('students');openStudentModal('s1')");q.p.locator('#mo-student.show').wait_for()
 q.p.locator('#sm-parent').fill('Parent One B');q.p.locator('#mo-student button[onclick="saveStudent()"]').click();q.p.locator('#mo-student.show').wait_for(state='hidden')
 s1=q.stored('s1');assert s1['parent']=='Parent One B' and [a['id'] for a in s1['advances']]==['a2'],s1
 q.close();return 'an archived student with money held is listed; saving the student window keeps the list'

def phone_and_language(pw):
 """The lines fit a phone, and the page speaks one language at a time."""
 data=seed(s1=[adv(note='above the fee')],s2=[adv(id='a3',month=NOV,amt=10000)])
 q=Page(pw,data,width=390,height=844)
 assert q.p.evaluate("document.documentElement.scrollWidth<=innerWidth")
 for el in q.p.locator('#pm-rows .pm-adv').all():
  assert el.evaluate("e=>{const r=e.getBoundingClientRect(),o=e.closest('.pr').getBoundingClientRect();return r.left>=o.left-1&&r.right<=o.right+1&&r.right<=innerWidth&&r.width>40}"),el.inner_text()
 assert q.p.locator('#pm-rows .pm-adv').count()==2
 said=q.p.locator('#pm-summary-stats').inner_text()+q.p.locator('#pm-rows').inner_text()
 assert not re.search('[가-힣]',re.sub('가상 (하나|둘|셋)','',said)),said
 q.add();assert q.window().locator('.mb').evaluate("e=>e.scrollWidth<=e.clientWidth&&e.getBoundingClientRect().right<=innerWidth")
 shot(q,'advance-window-phone-en.png');q.p.evaluate("closeModal('mo-advance')")
 q.close()
 q=Page(pw,dict(data,settings=dict(lang='ko',hourlyRate=40000)),width=390,height=844)
 card=' '.join(q.card());stats=q.p.locator('#pm-summary-stats').inner_text();rows=q.p.locator('#pm-rows').inner_text()
 assert '이번 달에 받음 · above the fee' in card and '부터 보관 중' in card,card
 assert '미리 받은 수업료' in stats and '+ 미리 받은 금액 ₩25,000' in stats and '미리 받은 ₩10,000 보관 중 (빼지 않음)' in stats,stats
 assert '+ 미리 받음 ₩25,000' in rows and '미리 받은 금액 ₩10,000' in rows,rows
 names='Fixture (One|Two|Three)|above the fee'
 assert not re.search(r'[A-Za-z]{4,}',re.sub(names,'',card+stats+rows)),card+stats+rows
 assert q.p.evaluate("document.documentElement.scrollWidth<=innerWidth")
 shot(q,'advance-summary-phone-ko.png')
 q.add();w=q.window().inner_text();assert '미리 받은 수업료 추가' in w and '받은 달' in w and '사용한 달' in w and not re.search(r'[A-Za-z]{4,}',re.sub(names,'',w)),w
 q.fill(sid='s1',amt=0);q.save();assert q.dialogs[-1]=='0보다 큰 금액을 입력하세요.',q.dialogs
 q.close();return '390px wide without sideways scroll; English without Korean, Korean without English'

ONLY=os.getenv('ADV_ONLY')            # one scenario by name, for working on it
SCENARIOS=[add_and_show,used_then_deleted,refused,archived_student,phone_and_language]
if ONLY:SCENARIOS=[s for s in SCENARIOS if s.__name__==ONLY]
failed=0
with sync_playwright() as pw:
 for s in SCENARIOS:
  try:print(f'PASS {s.__name__}: {s(pw)}',flush=True)
  except Exception as e:
   failed+=1;line=(str(e).strip().splitlines() or [type(e).__name__])[0][:400]
   print(f'FAIL {s.__name__}: {line}',flush=True)
   if os.getenv('ADV_TRACE'):traceback.print_exc()
print(f'{len(SCENARIOS)-failed} of {len(SCENARIOS)} scenarios passed',flush=True)
sys.exit(1 if failed else 0)
