# A fee change for many students from a date (v219, v220, v223). Synthetic students only, an isolated browser, no network.
# The browser's clock is held at 17 December 2026 (KST), so "next month" is January 2027 on every run.
# Run: CHROMIUM_PATH=… python .github/scripts/fee-raise-ui.py [directory to serve] [directory for screenshots]
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from functools import partial
from threading import Thread
from pathlib import Path
from hashlib import sha256
from datetime import datetime,timezone
import os,sys,json,re,traceback
from playwright.sync_api import sync_playwright

ROOT=sys.argv[1] if len(sys.argv)>1 else str(Path(__file__).resolve().parents[2])
SHOTS=sys.argv[2] if len(sys.argv)>2 else None
NOW=datetime(2026,12,17,3,0,0,tzinfo=timezone.utc)       # noon in Seoul
JAN='2027-01-01'
def lesson(id,sid,date,amt,status='paid'):
 return dict(id=id,sid=sid,date=date,time='16:00',status=status,amt=amt,dur=1,notes='',workbooks=[],books=[],schoolHW=[],bract=[])
SEED=dict(
 students=[
  dict(id='s1',name='Fixture One',k='가상 하나',sched='Mon 16:00',dur=1,rate=30000,ptype='postpay'),
  dict(id='s2',name='Fixture Two',k='가상 둘',sched='Tue 17:00',dur=1.5,rate=60000,ptype='prepay',extraSlots=[dict(sched='Sat 10:00',dur=1,rate=40000,freq='weekly',biweekFrom='')]),
  dict(id='s3',name='Fixture Three',k='가상 셋',sched='Wed 15:00',dur=1,rate=40000,archived=True),
  dict(id='s4',name='Fixture Four',k='가상 넷',sched='Thu 15:00',dur=1,rate=40000,endDate='2026-12-20'),
  dict(id='s5',name='Fixture Five',k='가상 다섯',sched='Fri 15:00',dur=1,rate=0),
  dict(id='s6',name='Fixture Six',k='가상 여섯',sched='Wed 18:00',dur=1,rate=44000,schedFrom='2026-09-01',
       slotHistory=[dict(until='2026-08-31',slots=[dict(sched='Mon 18:00',dur=1,rate=40000,freq='weekly',biweekFrom='')])]),
  dict(id='s7',name='Fixture Seven',k='가상 일곱',sched='Sun 11:00',dur=1,rate=25000,ptype='apppay'),     # a class paid through an app: its price is not the teacher's to raise
 ],
 lessons=[lesson('l1','s1','2026-12-07',30000),lesson('l2','s1','2026-12-14',30000,'unpaid'),lesson('l3','s6','2026-08-17',40000)],
 homework=[],settings=dict(lang='en',hourlyRate=40000))
def text(v):return json.dumps(v,ensure_ascii=False,separators=(',',':'))

class Quiet(SimpleHTTPRequestHandler):
 def log_message(self,*a):pass
server=ThreadingHTTPServer(('127.0.0.1',0),partial(Quiet,directory=ROOT))
Thread(target=server.serve_forever,daemon=True).start();root=f'http://127.0.0.1:{server.server_port}/'

# What the pages read: the fee of each class a student has on a day, and the month's expected total.
FEES="(sid,d)=>getSlotsForStudent(gs(sid),d).map(x=>[x.sched,x.rate])"
OCC="(sid,d)=>getOccurrencesForDate(d,sid).map(o=>o.amt)"
MONTH="(sid,m)=>calcM(sid,m).exp"
LEDGER="()=>students.map(s=>{const c={...s};delete c._u;delete c._a;return c;})"
RAW="k=>localStorage.getItem(k)"
REFUSE="()=>{const real=Storage.prototype.setItem;Storage.prototype.setItem=function(k,v){if(String(k)==='mc_students'){const e=new Error('synthetic: storage refuses');e.name='QuotaExceededError';throw e;}return real.call(this,k,v);};}"

class Page:
 def __init__(self,pw,seed=SEED,width=1280,height=900):
  self.b=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH'),args=['--no-sandbox','--disable-gpu'])
  ctx=self.b.new_context(viewport={'width':width,'height':height},locale='en-US',service_workers='block',device_scale_factor=2 if SHOTS else 1)
  ctx.route('**/*',lambda r:r.continue_() if r.request.url.startswith(root) else r.abort())
  ctx.add_init_script("if(!localStorage.fee){const data="+json.dumps(seed)+";for(const [k,v] of Object.entries(data))localStorage.setItem('mc_'+k,JSON.stringify(v));localStorage.mc_onboarded='1';localStorage.fee='1';}")
  self.p=p=ctx.new_page();p.set_default_timeout(5000);self.dialogs=[];self.accept=True;self.errors=[]
  p.clock.set_fixed_time(NOW)
  p.on('dialog',lambda d:(self.dialogs.append(d.message),d.accept() if self.accept else d.dismiss()))
  p.on('pageerror',lambda e:self.errors.append(str(e)))
  p.goto(root);p.wait_for_function("typeof students!=='undefined'&&document.readyState==='complete'")
  assert p.evaluate("td()")=='2026-12-17',p.evaluate("td()")
  p.evaluate("showPage('students')")
 def ev(self,fn,*a):return self.p.evaluate(fn,list(a) if len(a)!=1 else a[0]) if a else self.p.evaluate(fn)
 def fees(self,sid,d):return self.p.evaluate("([s,d])=>("+FEES+")(s,d)",[sid,d])
 def occ(self,sid,d):return self.p.evaluate("([s,d])=>("+OCC+")(s,d)",[sid,d])
 def month(self,sid,m):return self.p.evaluate("([s,m])=>("+MONTH+")(s,m)",[sid,m])
 def ledger(self):return self.p.evaluate(LEDGER)
 def raw(self,k):return self.p.evaluate(RAW,k)
 def window(self,pct=None,step=None,start=None):
  self.p.locator('#std-fee-btn').click();m=self.p.locator('#mo-feeraise.show');m.wait_for()
  if start:self.p.locator('#fr-from').fill(start)
  if step is not None:self.p.locator('#fr-step').select_option(str(step))
  if pct is not None:self.p.locator('#fr-pct').fill(str(pct))
  return m
 def rows(self):
  return self.p.evaluate("""()=>[...document.querySelectorAll('#fr-body label.fr-stu')].map(r=>({id:r.dataset.id,state:r.dataset.state,
   how:r.dataset.how||'',ticked:r.querySelector('input').checked,off:r.querySelector('input').disabled,why:(r.querySelector('.fr-why')||{}).textContent||'',
   slots:[...r.querySelectorAll('.fr-slot')].map(s=>[...s.children].map(c=>c.textContent))}))""")
 def apply(self):
  self.p.locator('#fr-go').click();self.p.locator('#fr-body .fr-done').wait_for()
 def close(self):self.b.close()
def digits(s):return int(re.sub(r'\D','',s) or 0)
def shot(q,name,sel=None):
 if SHOTS:
  Path(SHOTS).mkdir(parents=True,exist_ok=True)
  (q.p.locator(sel) if sel else q.p).screenshot(path=str(Path(SHOTS)/name))

def raise_everyone(pw):
 """25% from 1 January: December and everything recorded stay as they are; January reads the new fee."""
 q=Page(pw);lessons_before=q.raw('mc_lessons');settings_before=q.raw('mc_settings')
 dec={sid:q.month(sid,'2026-12') for sid in ['s1','s2','s6']};jan={sid:q.month(sid,'2027-01') for sid in ['s1','s2','s6']}
 aug=q.month('s6','2026-08')
 m=q.window()
 assert q.p.locator('#fr-from').input_value()==JAN                      # the first day of next month
 assert q.p.locator('#fr-go').is_disabled() and 'Type the percentage' in m.inner_text()
 q.p.locator('#fr-pct').fill('25')
 rows=q.rows()
 assert [(r['id'],r['state'],r['ticked'],r['off']) for r in rows]==[('s1','ok',True,False),('s2','ok',True,False),('s6','ok',True,False),('s5','blocked',False,True),('s7','ok',False,False)],rows
 by={r['id']:r for r in rows}
 assert [[digits(x) for x in s[1:]] for s in by['s2']['slots']]==[[60000,75000],[40000,50000]],by['s2']
 assert [digits(x) for x in by['s1']['slots'][0][1:]]==[30000,37500] and [digits(x) for x in by['s6']['slots'][0][1:]]==[44000,55000]
 assert 'No fee to change' in by['s5']['why']
 said=m.inner_text()
 assert 'Fixture Three' not in said and 'Fixture Four' not in said and '1 students whose end date is before 2027-01-01 are left out' in said,said
 assert q.p.locator('#fr-go').inner_text()=='Change the fee of 3 students' and '3 of 4 students ticked' in said
 assert '1 students with App Payment start unticked' in said and q.p.locator('#fr-all').is_checked()
 shot(q,'fee-preview-desktop-en.png')
 q.apply()
 assert any('Change the fee of 3 students from 2027-01-01?' in d for d in q.dialogs),q.dialogs
 done=q.p.locator('#fr-body').inner_text();assert 'Done. 3 students have the new fee from 2027-01-01.' in done and 'was not changed' in done,done
 # every recorded lesson and the settings are byte for byte what they were
 assert q.raw('mc_lessons')==lessons_before and q.raw('mc_settings')==settings_before
 # December, and August under the older timetable, are expected at what they were; January is a quarter more
 for sid in dec:assert q.month(sid,'2026-12')==dec[sid],(sid,dec[sid],q.month(sid,'2026-12'))
 assert q.month('s6','2026-08')==aug
 for sid in jan:assert q.month(sid,'2027-01')==jan[sid]*1.25,(sid,jan[sid],q.month(sid,'2027-01'))
 assert q.occ('s1','2026-12-28')==[30000] and q.occ('s1','2027-01-04')==[37500]
 assert q.occ('s2','2026-12-29')==[60000] and q.occ('s2','2027-01-05')==[75000] and q.occ('s2','2027-01-02')==[50000]
 assert q.fees('s6','2026-08-17')==[['Mon 18:00',40000]] and q.fees('s6','2026-12-30')==[['Wed 18:00',44000]] and q.fees('s6','2027-01-06')==[['Wed 18:00',55000]]
 # students the change did not reach are the records they were
 kept={s['id']:s for s in q.ledger()};seed={s['id']:s for s in SEED['students']}
 for sid in ['s3','s4','s5','s7']:assert kept[sid]==seed[sid],kept[sid]
 assert q.occ('s7','2027-01-03')==[25000]
 # what is on the device is what is in memory, and it survives a reload
 stored=json.loads(q.raw('mc_students'));assert [s.get('schedFrom') for s in stored if s['id'] in dec]==[JAN]*3
 q.p.locator('#fr-close').click()
 cell=q.p.locator('.std-row',has_text='Fixture One').locator('.std-rate-next').inner_text()
 assert 'from 2027-01-01' in cell and digits(cell.split('until then')[1])==30000,cell
 q.p.reload();q.p.wait_for_function("typeof students!=='undefined'&&document.readyState==='complete'")
 assert q.occ('s1','2026-12-28')==[30000] and q.occ('s1','2027-01-04')==[37500] and not q.errors,q.errors
 q.close();return f'December expected {dec} unchanged; January ×1.25; lessons and settings byte-identical'

def some_students_and_rounding(pw):
 """An unticked student is not touched, and the step rounds each class's fee."""
 q=Page(pw);m=q.window(pct=25,step=1000)
 q.p.locator('label.fr-stu[data-id="s2"] input').uncheck()
 assert q.p.locator('#fr-go').inner_text()=='Change the fee of 2 students' and '2 of 4 students ticked' in m.inner_text()
 assert [digits(x) for x in {r['id']:r for r in q.rows()}['s1']['slots'][0][1:]]==[30000,38000]
 q.p.locator('#fr-all').check();assert '3 of 4 students ticked' in m.inner_text()          # two of three ticked: the box at the top ticks all first
 q.p.locator('#fr-all').uncheck();assert q.p.locator('#fr-go').is_disabled() and '0 of 4 students ticked' in m.inner_text()
 q.p.locator('#fr-all').check();q.p.locator('label.fr-stu[data-id="s2"] input').uncheck()
 q.apply()
 led={s['id']:s for s in q.ledger()};seed={s['id']:s for s in SEED['students']}
 assert led['s2']==seed['s2'] and led['s1']['rate']==38000 and led['s6']['rate']==55000,led
 assert q.fees('s2',JAN)==[['Tue 17:00',60000],['Sat 10:00',40000]]
 q.close();return 'Fixture Two left out and unchanged; 37,500 rounded to 38,000'

def said_no(pw):
 """Cancel in the question, or Cancel in the window: nothing is written."""
 q=Page(pw);before=q.raw('mc_students');q.window(pct=25);q.accept=False
 q.p.locator('#fr-go').click();q.p.wait_for_timeout(200)
 assert q.dialogs and q.raw('mc_students')==before and q.p.locator('#fr-go').is_visible()
 q.p.locator('#fr-cancel').click();assert q.raw('mc_students')==before and q.ledger()==SEED['students']
 q.close();return 'students byte-identical'

def undo(pw):
 """Undo in the result puts every student back; one edited since is left alone and counted."""
 q=Page(pw);q.window(pct=25);q.apply()
 q.p.locator('#fr-undo').click()
 assert 'Put back: 3 students have the fee they had before.' in q.p.locator('#fr-body').inner_text()
 assert q.ledger()==SEED['students'],q.ledger()
 assert not q.p.locator('#fr-undo').is_visible()
 q.p.locator('#fr-close').click()
 q.window(pct=25);q.apply()
 q.p.evaluate("()=>{const s=gs('s1');s.rate=99000;save();}")          # as if changed on another device meanwhile
 q.p.locator('#fr-undo').click();said=q.p.locator('#fr-body').inner_text()
 assert 'Put back: 2 students' in said and '1 students were changed after that and were left as they are.' in said,said
 led={s['id']:s for s in q.ledger()};seed={s['id']:s for s in SEED['students']}
 assert led['s1']['rate']==99000 and led['s2']==seed['s2'] and led['s6']==seed['s6']
 q.close();return 'all three back to the seed; an edited student left as edited'

def again_for_the_same_day(pw):
 """A second run for the same day does not raise twice; another percentage counts from the fee before."""
 q=Page(pw);q.window(pct=25);q.apply();q.p.locator('#fr-close').click()
 m=q.window(pct=25);rows=q.rows()
 assert all(r['off'] for r in rows if r['id']!='s7') and q.p.locator('#fr-go').is_disabled(),rows
 assert 'Every class already has the new fee from 2027-01-01.' in m.inner_text()
 q.p.locator('#fr-pct').fill('30');by={r['id']:r for r in q.rows()}
 assert by['s1']['state']=='redo' and [digits(x) for x in by['s1']['slots'][0][1:]]==[30000,39000] and 'counted again' in by['s1']['why'],by['s1']
 q.apply()
 assert q.occ('s1','2027-01-04')==[39000] and q.occ('s1','2026-12-28')==[30000]
 assert q.occ('s2','2027-01-05')==[78000] and q.occ('s2','2027-01-02')==[52000]
 assert [len(s.get('slotHistory',[])) for s in q.ledger() if s['id'] in ('s1','s2','s6')]==[1,1,2]
 q.p.locator('#fr-close').click();q.window(pct=0);q.apply()               # 0 puts the old fee back
 assert q.occ('s1','2027-01-04')==[30000] and q.occ('s2','2027-01-05')==[60000] and q.occ('s6','2027-01-06')==[44000]
 # a start earlier than the change already set (v220): the days until then and the days from then, both listed
 q.p.locator('#fr-close').click();m=q.window(pct=10,start='2026-12-21');by={r['id']:r for r in q.rows()}
 assert not by['s1']['off'] and by['s1']['ticked'] and by['s1']['how']=='later',by['s1']
 assert 'A change from 2027-01-01 is already set. The classes until then and the classes from then both get the new fee.' in by['s1']['why']
 assert [[digits(x) for x in sl[1:]] for sl in by['s1']['slots']]==[[30000,33000],[30000,33000]] and 'until 12/31' in by['s1']['slots'][0][0],by['s1']
 q.close();return '25% twice = once; 30% counted from the old fee; 0% back to the old fee; an earlier start lists both periods'

LATER=dict(SEED,students=SEED['students']+[
 # the class time moves on Monday 4 January, the fee stays; the same with a longer class at the same hourly fee
 dict(id='s8',name='Fixture Eight',k='가상 여덟',sched='Mon 15:45',dur=1,rate=40000,ptype='prepay',schedFrom='2027-01-04',
      slotHistory=[dict(until='2027-01-03',slots=[dict(sched='Mon 16:00',dur=1,rate=40000,freq='weekly',biweekFrom='')])]),
 dict(id='s9',name='Fixture Nine',k='가상 아홉',sched='Mon 16:45',dur=1.5,rate=60000,ptype='prepay',schedFrom='2027-01-04',
      slotHistory=[dict(until='2027-01-03',slots=[dict(sched='Mon 17:00',dur=1,rate=40000,freq='weekly',biweekFrom='')])]),
 # a new fee typed by hand for 4 January: already raised once
 dict(id='s10',name='Fixture Ten',k='가상 열',sched='Tue 15:00',dur=1,rate=40000,schedFrom='2027-01-04',
      slotHistory=[dict(until='2027-01-03',slots=[dict(sched='Tue 15:00',dur=1,rate=32000,freq='weekly',biweekFrom='')])]),
 # the timetable itself changes on 1 January, at the same fee
 dict(id='s11',name='Fixture Eleven',k='가상 열하나',sched='Thu 17:00',dur=1,rate=36000,schedFrom='2027-01-01',
      slotHistory=[dict(until='2026-12-31',slots=[dict(sched='Fri 17:00',dur=1,rate=36000,freq='weekly',biweekFrom='')])]),
])
def change_already_set(pw):
 """v220: a student with a change already set for another day is in the list like everyone else. v223: a fee typed by
 hand for the later day is ticked too, and set to the fee of the day before, raised. Nothing before the start day
 changes, and a second run does not raise twice."""
 q=Page(pw,seed=LATER);dec={i:q.month(i,'2026-12') for i in ('s8','s9','s10','s11')};jan={i:q.month(i,'2027-01') for i in ('s8','s9','s10','s11')}
 lessons,settings=q.raw('mc_lessons'),q.raw('mc_settings')
 m=q.window(pct=25);by={r['id']:r for r in q.rows()};said=m.inner_text()
 assert 'already set. Change this student' not in said,said
 assert [by[i]['how'] for i in ('s1','s8','s9','s10','s11')]==['split','later','later','later','live'],by
 assert all(not by[i]['off'] and by[i]['ticked'] for i in ('s8','s9','s10','s11')),by
 # s10: 32,000 until the 3rd and 40,000 typed for the 4th — 40,000 is 32,000 × 1.25 already, so it stays (✓)
 assert [[digits(x) for x in sl[1:]] for sl in by['s10']['slots']]==[[32000,40000],[40000,40000]] and '✓' in by['s10']['slots'][1][2],by['s10']
 assert [[digits(x) for x in sl[1:]] for sl in by['s8']['slots']]==[[40000,50000],[40000,50000]] and 'until 01/03' in by['s8']['slots'][0][0] and 'Mon 16:00' in by['s8']['slots'][0][0] and 'Mon 15:45' in by['s8']['slots'][1][0],by['s8']
 assert [[digits(x) for x in sl[1:]] for sl in by['s9']['slots']]==[[40000,50000],[60000,75000]],by['s9']
 assert 'The schedule also changes on this day.' in by['s11']['why'] and [digits(x) for x in by['s11']['slots'][0][1:]]==[36000,45000],by['s11']
 assert '7 of 8 students ticked' in said and q.p.locator('#fr-go').inner_text()=='Change the fee of 7 students',said
 q.p.locator('#fr-all').uncheck();q.p.locator('#fr-all').check()
 assert q.p.locator('label.fr-stu[data-id="s10"] input').is_checked() and '7 of 8 students ticked' in m.inner_text()
 shot(q,'fee-later-desktop-en.png')
 q.apply();done=q.p.locator('#fr-body').inner_text()
 assert 'Done. 7 students have the new fee from 2027-01-01.' in done and '4 of them already had a change set for another day.' in done,done
 # before the start day: nothing differs
 assert {i:q.month(i,'2026-12') for i in dec}==dec and q.raw('mc_lessons')==lessons and q.raw('mc_settings')==settings
 assert q.fees('s8','2026-12-28')==[['Mon 16:00',40000]] and q.fees('s9','2026-12-28')==[['Mon 17:00',40000]] and q.fees('s11','2026-12-31')==[['Fri 17:00',36000]]
 # from the start day: the old time at the new fee until the 3rd, the new time at the new fee from the 4th
 assert q.fees('s8','2027-01-02')==[['Mon 16:00',50000]] and q.fees('s8','2027-01-04')==[['Mon 15:45',50000]] and q.occ('s8','2027-01-04')==[50000]
 assert q.fees('s9','2027-01-03')==[['Mon 17:00',50000]] and q.occ('s9','2027-01-04')==[75000] and q.occ('s11','2027-01-07')==[45000]
 assert q.month('s8','2027-01')==jan['s8']*1.25 and q.month('s9','2027-01')==jan['s9']*1.25 and q.month('s11','2027-01')==jan['s11']*1.25
 assert q.fees('s10','2027-01-02')==[['Tue 15:00',40000]] and q.fees('s10','2027-01-05')==[['Tue 15:00',40000]]   # 32,000 × 1.25 all month
 led={s['id']:s for s in q.ledger()};assert led['s8']['schedFrom']=='2027-01-04' and led['s11']['schedFrom']=='2027-01-01'
 # a second run for the same day: not twice
 q.p.locator('#fr-close').click();m=q.window(pct=25);by={r['id']:r for r in q.rows()}
 assert all(by[i]['off'] for i in ('s1','s8','s9','s10','s11')) and all('Every class already has the new fee from 2027-01-01.' in by[i]['why'] for i in ('s8','s10','s11')),by
 q.p.locator('#fr-cancel').click()
 # Undo right after a change puts the later-day students back as well
 r=Page(pw,seed=LATER);r.window(pct=25);r.apply();r.p.locator('#fr-undo').click()
 assert 'Put back: 7 students' in r.p.locator('#fr-body').inner_text() and r.ledger()==LATER['students'],r.ledger()
 # Korean, on a phone
 k=Page(pw,seed=dict(LATER,settings=dict(lang='ko',hourlyRate=40000)),width=390,height=800);m=k.window(pct=25);said=m.inner_text()
 assert '2027-01-04부터 적용되는 변경이 이미 예약돼 있습니다. 그 전 수업과 그 뒤 수업 모두 새 수업료가 적용됩니다.' in said and '01/03까지' in said and '이미 새 수업료라서 그대로 둡니다' in said,said
 assert k.p.evaluate("document.documentElement.scrollWidth<=window.innerWidth")
 k.p.locator('label.fr-stu[data-id="s8"]').scroll_into_view_if_needed();shot(k,'fee-later-phone-ko.png')
 assert not q.errors and not r.errors and not k.errors,(q.errors,r.errors,k.errors)
 q.close();r.close();k.close();return 'time moved on 4 Jan: old time at the new fee until the 3rd, new time at the new fee after; a fee typed for the 4th counted from the fee before; a second run changes nothing; Undo puts all back'

def app_payment(pw):
 """A student paid through an app starts unticked and is not swept in by the box at the top; ticked by hand, it changes too."""
 q=Page(pw);m=q.window(pct=25)
 row=q.p.locator('label.fr-stu[data-id="s7"]');assert 'App Payment' in row.inner_text() and not row.locator('input').is_checked()
 assert 'Post-pay' in q.p.locator('label.fr-stu[data-id="s1"]').inner_text() and 'Prepay' in q.p.locator('label.fr-stu[data-id="s2"]').inner_text()
 q.p.locator('#fr-all').uncheck();q.p.locator('#fr-all').check()
 assert not row.locator('input').is_checked() and '3 of 4 students ticked' in m.inner_text()
 row.locator('input').check()
 assert q.p.locator('#fr-go').inner_text()=='Change the fee of 4 students' and [digits(x) for x in {r['id']:r for r in q.rows()}['s7']['slots'][0][1:]]==[25000,31250]
 q.p.locator('#fr-all').uncheck();assert row.locator('input').is_checked() and '1 of 4 students ticked' in m.inner_text()
 q.p.locator('#fr-all').check();q.apply()
 assert q.occ('s7','2026-12-27')==[25000] and q.occ('s7','2027-01-03')==[31250]
 q.close();return 'unticked at the start, untouched by tick-all; 25,000 → 31,250 only when ticked by hand'

def recorded_after_the_start(pw):
 """A lesson already recorded on or after the start day is named in the preview and keeps its amount."""
 seed=dict(SEED,lessons=SEED['lessons']+[lesson('l9','s1','2027-01-04',30000)])
 q=Page(pw,seed=seed);m=q.window(pct=25)
 assert '1 lessons dated 2027-01-04 or later' not in m.inner_text()
 assert '1 lessons dated 2027-01-01 or later are already recorded for the ticked students' in m.locator('#fr-recorded').inner_text()
 before=q.raw('mc_lessons');q.apply()
 assert q.raw('mc_lessons')==before and q.occ('s1','2027-01-04')==[30000] and q.occ('s1','2027-01-11')==[37500]
 q.close();return 'the recorded January lesson stays 30,000; the next one is 37,500'

def recorded_unpaid(pw):
 """v224: lessons already recorded from the start day and not yet paid, at the old fee, take the new fee — also for a
 student whose fee was changed before; paid lessons and an amount typed by hand keep theirs; Undo puts them back."""
 seed=dict(SEED,lessons=SEED['lessons']+[lesson('u1','s1','2027-01-04',30000,'unpaid'),lesson('u2','s1','2027-01-11',30000),
   lesson('u3','s1','2027-01-18',33000,'unpaid')])
 q=Page(pw,seed=seed);m=q.window(pct=25)
 assert '1 lessons already recorded from 2027-01-01 and not yet paid are still at the old fee.' in m.locator('#fr-lessons').inner_text()
 q.apply();done=q.p.locator('#fr-body').inner_text()
 assert '1 lessons already recorded and not yet paid now have the new fee.' in done and any('1 lessons already recorded and not yet paid get the new fee as well.' in d for d in q.dialogs),(done,q.dialogs)
 amt={l['id']:l['amt'] for l in json.loads(q.raw('mc_lessons'))}
 assert [amt['u1'],amt['u2'],amt['u3'],amt['l1']]==[37500,30000,33000,30000],amt
 assert q.occ('s1','2027-01-04')==[37500]
 q.p.locator('#fr-undo').click();amt={l['id']:l['amt'] for l in json.loads(q.raw('mc_lessons'))}
 assert amt['u1']==30000 and q.ledger()==seed['students'],amt
 q.close()
 # the fee changed first, a lesson recorded at the old fee afterwards: opening the window again fixes only the lesson
 r=Page(pw);r.window(pct=25);r.apply();r.p.locator('#fr-close').click()
 r.ev("()=>{lessons.push({id:'u9',sid:'s1',date:'2027-01-25',time:'16:00',status:'unpaid',amt:30000,dur:1,notes:'',workbooks:[],books:[],schoolHW:[],bract:[]});save();}")
 m=r.window(pct=25)
 assert r.p.locator('#fr-go').inner_text()=='Change 1 recorded lessons' and not r.p.locator('#fr-go').is_disabled()
 r.p.locator('#fr-go').click();r.p.locator('#fr-body .fr-done').wait_for()
 done=r.p.locator('#fr-body').inner_text();assert 'Not changed' not in done.replace('Not changed (1): Fixture Seven',''),done
 assert {l['id']:l['amt'] for l in json.loads(r.raw('mc_lessons'))}['u9']==37500
 assert not q.errors and not r.errors,(q.errors,r.errors)
 r.close();return 'an unpaid January lesson at 30,000 becomes 37,500, also after the fee was changed; paid and typed amounts kept; Undo puts it back'

def december_edit(pw):
 """With January's fee set, moving a class time in December keeps December's fee to the end of the month."""
 q=Page(pw);q.window(pct=25);q.apply();q.p.locator('#fr-close').click()
 q.p.evaluate("openStudentModal('s2')");q.p.locator('#mo-student.show').wait_for()
 note=q.p.locator('#sm-pending').inner_text()
 assert 'start on 2027-01-01' in note and re.sub(r'[^\d,A-Za-z: ]','',note).endswith('Until then: Tue 17:00 60,000, Sat 10:00 40,000'),note
 assert q.p.locator('#sm-rate').input_value()=='75000'
 shot(q,'fee-student-window-en.png','#mo-student .mb')
 q.p.locator('#sm-sched-day').select_option('Thu');q.p.locator('#sm-sched-time').fill('18:00')
 q.p.evaluate("()=>{saveStudent();}");q.p.locator('#mo-schedfrom.show').wait_for()
 assert not q.p.locator('#sf-apply-all').is_visible()                  # "the whole past" would wipe December's fee
 q.p.locator('.sf-day[aria-label="2026-12-21"]').click()
 q.p.wait_for_function("!document.getElementById('mo-student').classList.contains('show')")
 assert 'still starts then' in q.p.locator('#app-toast').inner_text()
 assert q.fees('s2','2026-12-20')==[['Tue 17:00',60000],['Sat 10:00',40000]]
 assert q.fees('s2','2026-12-21')==[['Thu 18:00',60000],['Sat 10:00',40000]]
 assert q.fees('s2','2026-12-31')==[['Thu 18:00',60000],['Sat 10:00',40000]]
 assert q.fees('s2',JAN)==[['Thu 18:00',75000],['Sat 10:00',50000]]
 assert q.occ('s2','2026-12-24')==[60000] and q.occ('s2','2026-12-22')==[] and q.occ('s2','2027-01-07')==[75000]
 # a student with nothing set for later is edited exactly as before: the button is there, the history is the old kind
 q.p.evaluate("openStudentModal('s4')");q.p.locator('#mo-student.show').wait_for()
 assert not q.p.locator('#sm-pending').is_visible()
 q.p.locator('#sm-rate').fill('45000');q.p.evaluate("()=>{saveStudent();}");q.p.locator('#mo-schedfrom.show').wait_for()
 assert q.p.locator('#sf-apply-all').is_visible()
 q.p.locator('.sf-day[aria-label="2026-12-18"]').click()
 q.p.wait_for_function("!document.getElementById('mo-student').classList.contains('show')")
 s4=[s for s in q.ledger() if s['id']=='s4'][0]
 assert s4['schedFrom']=='2026-12-18' and s4['slotHistory']==[dict(until='2026-12-17',slots=[dict(sched='Thu 15:00',dur=1,rate=40000,freq='weekly',biweekFrom='')])],s4
 assert not q.errors,q.errors
 q.close();return 'Thu 18:00 at 60,000 from 21 Dec, 75,000 from 1 Jan; an ordinary edit unchanged'

# v223: the January calendar the teacher sent, with made-up students: after a 25% change from 1 January some classes
# were still at the old fee. Each student below is one of the ways that happened.
def sl(sched,dur,rate):return dict(sched=sched,dur=dur,rate=rate,freq='weekly',biweekFrom='')
JANUARY=dict(SEED,students=SEED['students']+[
 # raised from 1 January by v219, then moved to Monday 4 January with the length counted at Settings' 40,000
 dict(id='b1',name='Fixture Bee',sched='Mon 16:00',dur=1,rate=40000,schedFrom='2027-01-04',
      slotHistory=[dict(until='2026-12-31',slots=[sl('Wed 16:00',1,40000)]),dict(until='2027-01-03',slots=[sl('Wed 16:00',1,50000)])]),
 dict(id='b2',name='Fixture Elle',sched='Mon 17:00',dur=1.5,rate=60000,schedFrom='2027-01-04',
      slotHistory=[dict(until='2026-12-31',slots=[sl('Thu 17:00',1.5,60000)]),dict(until='2027-01-03',slots=[sl('Thu 17:00',1.5,75000)])]),
 # a new time from 13 January typed at the new fee by hand; the days before it never changed (held back in v220)
 dict(id='b3',name='Fixture Yen',sched='Wed 15:00',dur=1.5,rate=75000,schedFrom='2027-01-13',
      slotHistory=[dict(until='2027-01-12',slots=[sl('Wed 14:00',1.5,60000)])]),
 # raised from 1 January, then a Tuesday class added from 12 January at Settings' rate
 dict(id='b4',name='Fixture Una',sched='Sat 10:00',dur=1.5,rate=75000,extraSlots=[sl('Tue 16:00',1.5,60000)],schedFrom='2027-01-12',
      slotHistory=[dict(until='2026-12-31',slots=[sl('Sat 10:00',1.5,60000)]),dict(until='2027-01-11',slots=[sl('Sat 10:00',1.5,75000)])]),
 # the timetable itself changes on 1 January with a fee typed lower than before (refused as "same-day" in v220)
 dict(id='b5',name='Fixture Rae',sched='Wed 16:00',dur=1,rate=40000,extraSlots=[sl('Sun 10:00',1.75,56000)],schedFrom='2027-01-01',
      slotHistory=[dict(until='2026-12-31',slots=[sl('Wed 16:00',1,40000),sl('Sun 10:00',1.5,60000)])]),
])
def january_calendar(pw):
 """v223: every class of every ticked student costs December's hourly fee × 1.25 on every day of January, whatever
 was set for later days; the only student left as it was is the one paid through an app, and the result names it."""
 q=Page(pw,seed=JANUARY);dec={i:q.fees(i,'2026-12-30') for i in ('b1','b2','b3','b4','b5')}
 m=q.window(pct=25);by={r['id']:r for r in q.rows()}
 assert all(not by[i]['off'] and by[i]['ticked'] for i in ('b1','b2','b3','b4','b5')),by
 assert q.p.locator('#fr-blocked').count()==0 and 'held' not in m.inner_text()
 assert [[digits(x) for x in s[1:]] for s in by['b1']['slots']]==[[50000,50000],[40000,50000]] and '✓' in by['b1']['slots'][0][2],by['b1']
 assert 'Classes marked ✓ already have the new fee and stay as they are.' in by['b1']['why'],by['b1']
 shot(q,'fee-january-desktop-en.png')
 q.apply();done=q.p.locator('#fr-body').inner_text()
 assert 'Not changed (1): Fixture Seven' in done,done                                  # paid through an app
 assert {i:q.fees(i,'2026-12-30') for i in dec}==dec                                    # December as it was
 want={'b1':{'2027-01-02':[['Wed 16:00',50000]],'2027-01-04':[['Mon 16:00',50000]],'2027-01-25':[['Mon 16:00',50000]]},
       'b2':{'2027-01-02':[['Thu 17:00',75000]],'2027-01-04':[['Mon 17:00',75000]]},
       'b3':{'2027-01-06':[['Wed 14:00',75000]],'2027-01-12':[['Wed 14:00',75000]],'2027-01-13':[['Wed 15:00',75000]]},
       'b4':{'2027-01-02':[['Sat 10:00',75000]],'2027-01-12':[['Sat 10:00',75000],['Tue 16:00',75000]]},
       'b5':{'2027-01-06':[['Wed 16:00',50000],['Sun 10:00',87500]]}}
 for i,days in want.items():
  for d,f in days.items():assert q.fees(i,d)==f,(i,d,q.fees(i,d),f)
 assert q.occ('b1','2027-01-04')==[50000] and q.occ('b3','2027-01-06')==[75000] and q.occ('b4','2027-01-19')==[75000]
 # again with 25%: nothing left to change
 q.p.locator('#fr-close').click();m=q.window(pct=25);by={r['id']:r for r in q.rows()}
 assert all(by[i]['off'] for i in ('b1','b2','b3','b4','b5')),by
 q.p.locator('#fr-cancel').click()
 # the student window: a new length is counted at the student's own hourly fee, not Settings' 40,000
 q.p.evaluate("openStudentModal('s1')");q.p.locator('#mo-student.show').wait_for()
 q.p.locator('#sm-dur').fill('1.5');assert q.p.locator('#sm-rate').input_value()=='56250'          # 37,500 an hour from January
 q.p.evaluate("addSlotRow()");row=q.p.locator('#sm-slots-list .slot-row').last
 assert row.locator('input[type=number]').nth(1).input_value()=='37500'
 row.locator('input[type=number]').nth(0).fill('2');assert row.locator('input[type=number]').nth(1).input_value()=='75000'
 q.p.evaluate("closeModal('mo-student')")
 q.p.evaluate("openStudentModal('s2')");q.p.locator('#mo-student.show').wait_for()
 extra=q.p.locator('#sm-slots-list .slot-row').first.locator('input[type=number]')
 extra.nth(0).fill('1.5');assert extra.nth(1).input_value()=='75000'                             # Sat keeps its own 50,000 an hour
 q.p.evaluate("closeModal('mo-student')")
 q.p.evaluate("openStudentModal()");q.p.locator('#mo-student.show').wait_for()
 q.p.locator('#sm-dur').fill('1.5');assert q.p.locator('#sm-rate').input_value()=='60000'          # a new student: Settings
 assert not q.errors,q.errors
 q.close();return 'every January class at December\'s hourly fee × 1.25; only the App Payment student named as not changed; a new length at the student\'s own hourly fee'

def lesson_window(pw):
 """A new lesson dated in December is filled with December's fee, one dated in January with January's."""
 q=Page(pw);q.window(pct=25);q.apply();q.p.locator('#fr-close').click()
 def amount(date,sid):
  q.p.evaluate("openLessonModal()");q.p.locator('#mo-lesson.show').wait_for()
  q.p.locator('#lm-date').fill(date);q.p.locator('#lm-date').dispatch_event('change')
  q.p.locator('#lm-sid').select_option(sid)
  v=q.p.locator('#lm-amt').input_value();hourly=q.p.evaluate("lessonHourlyRate()")
  q.p.evaluate("closeModal('mo-lesson')");return int(float(v)),hourly
 assert amount('2026-12-18','s1')==(30000,30000) and amount('2027-01-08','s1')==(37500,37500)
 assert amount('2026-12-18','s2')==(60000,40000) and amount('2027-01-08','s2')==(75000,50000)
 assert not q.errors,q.errors
 q.close();return '30,000 in December and 37,500 in January for the same student'

def fee_date_order(pw):
 """The teacher can choose the student first, or record December after the change takes effect."""
 q=Page(pw);q.window(pct=25,start=JAN);q.apply();q.p.locator('#fr-close').click()
 try:
  q.ev("openLessonModal()")
  q.p.locator('#lm-sid').select_option('s2')
  date=q.p.locator('#lm-date')
  amount=q.p.locator('#lm-amt')
  assert amount.input_value()=='60000'
  date.fill('2027-01-05')
  assert amount.input_value()=='75000',amount.input_value()
  q.p.locator('#lm-slot').select_option('1')
  assert amount.input_value()=='50000'
  q.p.locator('#lm-dur').fill('2')
  date.fill('2026-12-26')
  assert amount.input_value()=='80000' and q.p.locator('#lm-dur').input_value()=='2'
  amount.fill('81000')
  date.fill('2027-01-02')
  assert amount.input_value()=='81000'
  q.ev("closeModal('mo-lesson')")
  q.p.clock.set_fixed_time(datetime(2027,1,8,3,tzinfo=timezone.utc))
  q.p.reload()
  q.ev("openLessonModal()")
  date.fill('2026-12-29')
  q.p.locator('#lm-sid').select_option('s2')
  assert amount.input_value()=='60000',amount.input_value()
  assert q.ev("gcalAmountFor(gs('s2'),'0',1.5,'2026-12-29')")==60000
  assert q.ev("gcalAmountFor(gs('s2'),'0',1.5,'2027-01-05')")==75000
  assert q.ev("movedLessonAmount(getOccurrencesForDate('2026-12-29','s2')[0],'2027-01-06')")==75000
  assert q.ev("movedLessonAmount(getOccurrencesForDate('2027-01-02','s2')[0],'2026-12-23')")==40000
  assert q.ev("movedLessonAmount(lessons.find(l=>l.id==='l1'),'2027-01-06')")==30000
  assert not q.errors,q.errors
 finally:q.close()
 return 'lesson date, duration, manual amount, backdating and Google fee'

def fee_credit_boundary(pw):
 """A December payment cannot clear a higher bill, or replace an existing part payment."""
 student=dict(id='regular',name='Fee fixture',sched='Fri 16:00',dur=1.5,rate=60000,ptype='prepay')
 paid=dict(lesson('dec','regular','2026-12-25',60000),dur=1.5)
 q=Page(pw,seed=dict(SEED,students=[student],lessons=[paid]))
 try:
  q.window(pct=25,start=JAN);q.apply();q.p.locator('#fr-close').click()
  q.ev("openLessonModal('dec')")
  q.p.locator('#lm-status').select_option('cancelled')
  q.ev('saveLesson()')
  q.p.reload()
  assert q.ev("calcM('regular','2027-01').paidT")==0,q.ev("calcM('regular','2027-01').paidT")
  assert q.ev("calcM('regular','2026-12').paidT")==60000
  assert q.ev("lessons.find(l=>l.id==='dec').status")=='cancelpaid'
  q.ev("openLessonModal('dec');saveLesson()")
  assert q.ev("calcM('regular','2026-12').paidT")==60000
  assert q.ev("lessons.every(l=>!l.creditFrom&&!l.creditTo)")
  assert not q.ev("canCarryLessonFee({amt:60000,status:'partial'},60000)")
  q.ev("openLessonModal('dec');toggleCancelLesson()")
  assert q.ev("lessons.find(l=>l.id==='dec').status")=='paid'
  q.ev("openLessonModal(getOccurrencesForDate('2027-01-01','regular')[0].id)")
  q.p.locator('#lm-status').select_option('paid')
  q.ev("saveLesson();openLessonModal(getOccurrencesForDate('2027-01-01','regular')[0].id)")
  q.p.locator('#lm-status').select_option('cancelled')
  q.ev("saveLesson()")
  assert q.ev("calcM('regular','2027-01').paidT")==75000
  assert q.ev("getOccurrencesForDate('2027-01-08','regular')[0].creditFrom")=='2027-01-01'
  assert not q.errors,q.errors
 finally:q.close()
 return '60,000 stays collected in December, no 75,000 payment appears in January'

def cannot_save(pw):
 """If the device cannot store the students, nothing is half changed."""
 q=Page(pw);before=q.raw('mc_students');q.window(pct=25);q.p.evaluate(REFUSE)
 q.p.locator('#fr-go').click();q.p.wait_for_timeout(300)
 assert q.raw('mc_students')==before and q.ledger()==SEED['students']
 assert not q.p.locator('#fr-body .fr-done').count() and q.occ('s1','2027-01-04')==[30000]
 q.close();return 'students in memory and on the device as before'

def phone_and_language(pw):
 """The window fits a phone and speaks one language at a time."""
 q=Page(pw,width=390,height=844);m=q.window(pct=25)
 said=m.inner_text();assert not re.search('[가-힣]',re.sub('가상 (하나|둘|다섯|여섯|일곱)','',said)),said
 box=m.locator('.mb');assert box.evaluate("e=>e.scrollWidth<=e.clientWidth&&e.getBoundingClientRect().right<=innerWidth")
 assert q.p.evaluate("document.documentElement.scrollWidth<=innerWidth")
 assert q.p.locator('#std-fee-btn').evaluate("e=>e.getBoundingClientRect().right<=innerWidth")
 q.close()
 q=Page(pw,seed=dict(SEED,settings=dict(lang='ko',hourlyRate=40000)),width=390,height=844);m=q.window(pct=25)
 said=m.inner_text();assert '수업료 일괄 변경' in said and '3명 수업료 변경' in said and '바꿀 수업료가 없습니다' in said,said
 names='|'.join(s['name'] for s in SEED['students'])
 assert not re.search(r'[A-Za-z]{4,}',re.sub(names,'',said)),said
 shot(q,'fee-preview-phone-ko.png')
 q.apply();done=q.p.locator('#fr-body').inner_text();assert '완료했습니다. 3명이 2027-01-01부터 새 수업료입니다.' in done,done
 assert any('3명의 수업료를 2027-01-01부터 바꿀까요?' in d for d in q.dialogs),q.dialogs
 shot(q,'fee-done-phone-ko.png')
 q.close();return '390px wide without sideways scroll; English without Korean, Korean without English'

ONLY=os.getenv('FEE_ONLY')            # one scenario by name, for working on it
SCENARIOS=[raise_everyone,some_students_and_rounding,app_payment,said_no,undo,again_for_the_same_day,change_already_set,january_calendar,recorded_after_the_start,recorded_unpaid,december_edit,lesson_window,fee_date_order,fee_credit_boundary,cannot_save,phone_and_language]
if ONLY:SCENARIOS=[s for s in SCENARIOS if s.__name__==ONLY]
failed=0
with sync_playwright() as pw:
 for s in SCENARIOS:
  try:print(f'PASS {s.__name__}: {s(pw)}',flush=True)
  except Exception as e:
   failed+=1;line=(str(e).strip().splitlines() or [type(e).__name__])[0][:400]
   print(f'FAIL {s.__name__}: {line}',flush=True)
   if os.getenv('FEE_TRACE'):traceback.print_exc()
print(f'{len(SCENARIOS)-failed} of {len(SCENARIOS)} scenarios passed',flush=True)
sys.exit(1 if failed else 0)
