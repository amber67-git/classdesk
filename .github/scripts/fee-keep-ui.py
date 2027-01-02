# A fee that was received stays received when its class is replaced by a make-up (v230).
# Synthetic student, lessons and calendar events only, an isolated browser, no network; Google is never asked.
# One made-up student has a class every Wednesday at 18:00 and paid all five of December 2026. The class of the
# 23rd becomes a class on Monday the 28th, in every way the app allows. December has to stay paid in full.
# Run: CHROMIUM_PATH=… python .github/scripts/fee-keep-ui.py [directory to serve]
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from functools import partial
from threading import Thread
from pathlib import Path
from datetime import datetime,timezone
import os,sys,json,re,traceback
from playwright.sync_api import sync_playwright

ROOT=sys.argv[1] if len(sys.argv)>1 else str(Path(__file__).resolve().parents[2])
NOW=datetime(2027,1,1,3,0,0,tzinfo=timezone.utc)       # noon in Seoul, 1 January 2027
OLD,NEW,NEXT='2026-12-23','2026-12-28','2027-01-06'
class Quiet(SimpleHTTPRequestHandler):
 def log_message(self,*a):pass
server=ThreadingHTTPServer(('127.0.0.1',0),partial(Quiet,directory=ROOT))
Thread(target=server.serve_forever,daemon=True).start();root=f'http://127.0.0.1:{server.server_port}/'

def seed(lang='en',**student):
 s=dict(id='s1',name='Fixture One',k='가상 하나',sched='Wed 18:00',dur=1,rate=50000,ptype='prepay',startDate='2026-11-01');s.update(student)
 return dict(students=[s],lessons=[],homework=[],settings=dict(lang=lang,hourlyRate=50000))
def events(*days):return [dict(id='g'+d,date='2026-12-'+d,mins=18*60,time='18:00',dur=1,title='Fixture One',colorId='5',link='',series='') for d in days]
WEDNESDAYS=('02','09','16','23','30')
PAID_IN_FULL=[5,250000,250000,0,'paid']              # lessons, expected, collected, remaining, status
JANUARY_UNTOUCHED=[4,200000,0,200000,'unpaid']

MONTH="m=>{const x=calcM('s1',m);return [x.count,x.exp,x.paidT,x.diff,x.ov];}"
DAYS="m=>getOccurrencesForMonth('s1',m).map(o=>o.date.slice(5)+' '+o.status+(o.creditFrom?' from '+o.creditFrom.slice(5):'')+(o.creditTo?' to '+o.creditTo.slice(5):''))"
ADD="""([d,amt])=>{openLessonModal();const set=(i,v)=>{const e=document.getElementById(i);e.value=v;e.dispatchEvent(new Event('change',{bubbles:true}));};
 set('lm-sid','s1');set('lm-date',d);set('lm-time','18:00');document.getElementById('lm-amt').value=String(amt);document.getElementById('lm-dur').value='1';
 document.getElementById('lm-status').value='unpaid';saveLesson();}"""
OPEN="d=>openLessonModal(getOccurrencesForDate(d,'s1')[0].id)"
CANCEL="d=>{openLessonModal(getOccurrencesForDate(d,'s1')[0].id);document.getElementById('lm-status').value='cancelled';lmStatusChanged();saveLesson();}"
# the compare, given the events: the rows it shows, then what pressing every row's button writes and says
GOOGLE="""evs=>{const r=gcalBuildDiff('2026-12',evs);const rows=r.diffs.map(d=>d.type+' '+d.date.slice(8)+(d.toDate?' to '+d.toDate.slice(8):''));
 const said=r.diffs.map(d=>gcalApplyOne(d)||'');save();return {rows,said};}"""
# the compare window as the teacher sees it: the text of the row for the 23rd
ROW="""evs=>{gcalEvents=evs;gcalMonth='2026-12';gcalResult=gcalBuildDiff('2026-12',evs);openModal('mo-gcal');renderGcal();
 const rows=[...document.querySelectorAll('#mo-gcal .grid-row.gc-row')].map(r=>r.innerText.replace(/\\s+/g,' ').trim()).filter(t=>t.startsWith('12/23'));
 closeModal('mo-gcal');return rows.length===1?rows[0]:'';}"""

class Page:
 def __init__(self,pw,data=None,pay=True):
  self.b=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH'),args=['--no-sandbox','--disable-gpu'])
  ctx=self.b.new_context(viewport={'width':1280,'height':900},locale='en-US',service_workers='block')
  ctx.route('**/*',lambda r:r.continue_() if r.request.url.startswith(root) else r.abort())
  ctx.add_init_script("if(!localStorage.fk){const data="+json.dumps(data or seed())+";for(const [k,v] of Object.entries(data))localStorage.setItem('mc_'+k,JSON.stringify(v));localStorage.mc_onboarded='1';localStorage.fk='1';}")
  self.p=p=ctx.new_page();p.set_default_timeout(5000);self.asked=[];self.answers=[];self.errors=[]
  p.clock.set_fixed_time(NOW);p.on('pageerror',lambda e:self.errors.append(str(e)));p.on('dialog',self.dialog)
  p.goto(root);p.wait_for_function("typeof students!=='undefined'&&document.readyState==='complete'")
  assert p.evaluate("td()")=='2027-01-01'
  if pay:
   p.evaluate("()=>markAllPaid('s1','2026-12')")
   assert self.month('2026-12')==PAID_IN_FULL and self.month('2027-01')[2]==0,self.month('2026-12')
   self.asked.clear()
 def dialog(self,d):
  """Every question is answered yes unless answers holds the next replies (True / False), in order."""
  self.asked.append(d.message);yes=self.answers.pop(0) if self.answers else True
  d.accept() if yes else d.dismiss()
 def ev(self,fn,arg=None):return self.p.evaluate(fn,arg) if arg is not None else self.p.evaluate(fn)
 def month(self,m):return self.p.evaluate(MONTH,m)
 def days(self,m):return self.p.evaluate(DAYS,m)
 def add(self,date=NEW,amt=50000):self.p.evaluate(ADD,[date,amt])
 def toast(self):return self.p.evaluate("()=>(document.getElementById('app-toast')||{}).textContent||''")
 def stored(self):return json.loads(self.p.evaluate("()=>localStorage.getItem('mc_lessons')"))
 def whole(self,note=''):
  """December is paid in full, January is as it was, and what the browser stored says the same after a reload."""
  assert self.month('2026-12')==PAID_IN_FULL,(note,self.month('2026-12'),self.days('2026-12'))
  assert self.month('2027-01')==JANUARY_UNTOUCHED,(note,self.month('2027-01'),self.days('2027-01'))
  self.p.reload();self.p.wait_for_function("typeof students!=='undefined'&&document.readyState==='complete'")
  assert self.month('2026-12')==PAID_IN_FULL and self.month('2027-01')==JANUARY_UNTOUCHED,(note,'after reload',self.days('2026-12'))
 def close(self):
  assert not self.errors,self.errors
  self.b.close()

def moved_in_one_step(pw):
 """Dragging, changing the date, and the compare's own "Move in app": the lesson is the same record, so it stays paid."""
 q=Page(pw)
 q.ev("()=>{const o=getOccurrencesForDate('2026-12-23','s1')[0];calDayDrop({preventDefault(){},dataTransfer:{getData:()=>JSON.stringify({sid:'s1',date:'2026-12-23',lessonId:o.id,dur:o.dur})}},'2026-12-28');}")
 assert q.days('2026-12')==['12-02 paid','12-09 paid','12-16 paid','12-28 paid','12-30 paid'],q.days('2026-12');q.whole('drag');assert not q.asked;q.close()
 q=Page(pw);q.ev("()=>{openLessonModal(getOccurrencesForDate('2026-12-23','s1')[0].id);document.getElementById('lm-date').value='2026-12-28';saveLesson();}")
 assert q.days('2026-12')==['12-02 paid','12-09 paid','12-16 paid','12-28 paid','12-30 paid'];q.whole('date');assert not q.asked;q.close()
 q=Page(pw);r=q.ev(GOOGLE,events('02','09','16','28','30'))
 assert r=={'rows':['move 23 to 28'],'said':['']},r
 assert q.days('2026-12')==['12-02 paid','12-09 paid','12-16 paid','12-28 paid','12-30 paid'];q.whole('compare');assert not q.asked;q.close()
 return 'drag, date change, Move in app: December paid in full, nothing asked'

def google_in_two_steps(pw):
 """The compare run twice — the make-up was put in Google on one day and the old class taken out on another."""
 # the make-up first, the cancellation later: the fee goes to the make-up, which is the next unpaid class
 q=Page(pw);r=q.ev(GOOGLE,events(*WEDNESDAYS,'28'));assert r=={'rows':['add 28'],'said':['']},r
 row=q.ev(ROW,events('02','09','16','28','30'))
 assert 'not in Google' in row and '(paid — ₩50,000 moves to 2026-12-28)' in row and 'Cancel in app' in row,row
 r=q.ev(GOOGLE,events('02','09','16','28','30'));assert r=={'rows':['cancel 23'],'said':['₩50,000 moved to 2026-12-28']},r
 assert q.days('2026-12')==['12-02 paid','12-09 paid','12-16 paid','12-23 cancelled to 12-28','12-28 paid from 12-23','12-30 paid'],q.days('2026-12')
 assert not q.asked;q.whole('add, then cancel');q.close()
 # the cancellation first: the fee goes to the next class there is, in January — and comes back when the make-up is added
 q=Page(pw);row=q.ev(ROW,events('02','09','16','30'))
 assert '(paid — ₩50,000 moves to 2027-01-06)' in row,row
 r=q.ev(GOOGLE,events('02','09','16','30'));assert r=={'rows':['cancel 23'],'said':['₩50,000 moved to 2027-01-06']},r
 assert q.month('2026-12')==[4,200000,200000,0,'paid'] and q.days('2027-01')[0]=='01-06 paid from 12-23'
 r=q.ev(GOOGLE,events('02','09','16','28','30'));assert r=={'rows':['add 28'],'said':['₩50,000 from 2026-12-23 now pays the class on 2026-12-28']},r
 assert q.asked==['₩50,000 paid for the class cancelled on 2026-12-23 was moved to 2027-01-06. Use it for this class on 2026-12-28 instead? 2027-01-06 goes back to unpaid.'],q.asked
 assert q.days('2026-12')==['12-02 paid','12-09 paid','12-16 paid','12-23 cancelled to 12-28','12-28 paid from 12-23','12-30 paid'],q.days('2026-12')
 assert q.days('2027-01')==['01-06 unpaid','01-13 unpaid','01-20 unpaid','01-27 unpaid'],q.days('2027-01')
 q.whole('cancel, then add');q.close()
 return 'add then cancel, cancel then add: the make-up is paid, January is not'

def lesson_window_in_two_steps(pw):
 """By hand: the old class cancelled in its window and the make-up added as a new lesson, in either order."""
 q=Page(pw);q.ev(CANCEL,OLD)
 assert q.days('2027-01')[0]=='01-06 paid from 12-23' and q.month('2026-12')==[4,200000,200000,0,'paid']
 q.add()
 assert q.asked==['₩50,000 paid for the class cancelled on 2026-12-23 was moved to 2027-01-06. Use it for this class on 2026-12-28 instead? 2027-01-06 goes back to unpaid.'],q.asked
 assert '₩50,000 from 2026-12-23 now pays the class on 2026-12-28' in q.toast(),q.toast()
 assert q.days('2026-12')==['12-02 paid','12-09 paid','12-16 paid','12-23 cancelled to 12-28','12-28 paid from 12-23','12-30 paid'],q.days('2026-12')
 q.whole('cancel, then add');q.close()
 q=Page(pw);q.add();assert not q.asked and q.month('2026-12')==[6,300000,250000,50000,'partial']      # an extra class, until the old one goes
 q.ev(CANCEL,OLD);assert not q.asked;q.whole('add, then cancel');q.close()
 # the Cancel class button keeps the fee on the date; the make-up is asked whether it should take it
 q=Page(pw);q.ev(OPEN,OLD);q.ev("()=>toggleCancelLesson()")
 assert q.days('2026-12')[3]=='12-23 cancelpaid' and q.month('2026-12')==[4,250000,250000,0,'paid']
 q.add()
 assert q.asked==['₩50,000 is held from the class cancelled on 2026-12-23. Use it for this class on 2026-12-28?'],q.asked
 assert q.days('2026-12')==['12-02 paid','12-09 paid','12-16 paid','12-23 cancelled to 12-28','12-28 paid from 12-23','12-30 paid'],q.days('2026-12')
 assert [l['amt'] for l in q.stored() if l['date']==OLD]==[0]
 q.whole('Cancel class, then add');q.close()
 return 'cancel then add, add then cancel, Cancel class then add: December paid in full'

def deleted_then_added(pw):
 """Deleting the paid class: asked first, the fee moves on, and the make-up takes it."""
 q=Page(pw);q.ev(OPEN,OLD);q.ev("()=>deleteLessonFromModal()")
 assert q.asked==['This lesson is paid. Delete it and move ₩50,000 to the class on 2027-01-06?'],q.asked
 assert '₩50,000 moved to 2027-01-06' in q.toast(),q.toast()
 assert q.days('2026-12')==['12-02 paid','12-09 paid','12-16 paid','12-30 paid'] and q.days('2027-01')[0]=='01-06 paid from 12-23'
 q.asked.clear();q.add()
 assert len(q.asked)==1 and 'was moved to 2027-01-06. Use it for this class on 2026-12-28 instead?' in q.asked[0],q.asked
 assert q.days('2026-12')==['12-02 paid','12-09 paid','12-16 paid','12-28 paid from 12-23','12-30 paid'],q.days('2026-12')
 q.whole('delete, then add');q.close()
 return 'delete then add: asked, ₩50,000 moved on and back to the make-up'

def said_no(pw):
 """Every question can be answered no, and then nothing is written."""
 q=Page(pw);before=q.stored();q.answers=[False];q.ev(OPEN,OLD);q.ev("()=>deleteLessonFromModal()")
 assert len(q.asked)==1 and q.stored()==before and q.month('2026-12')==PAID_IN_FULL
 assert q.p.locator('#mo-lesson.show').count()==1                                   # the window is still open on the lesson
 q.ev("()=>closeModal('mo-lesson')");q.ev(CANCEL,OLD);q.asked.clear();q.answers=[False];q.add()
 assert len(q.asked)==1
 assert q.days('2026-12')==['12-02 paid','12-09 paid','12-16 paid','12-23 cancelled to 01-06','12-28 unpaid','12-30 paid'],q.days('2026-12')
 assert q.days('2027-01')[0]=='01-06 paid from 12-23' and q.month('2026-12')==[5,250000,200000,50000,'partial']
 q.close()
 q=Page(pw);q.ev(OPEN,OLD);q.ev("()=>toggleCancelLesson()");q.answers=[False];q.add()
 assert len(q.asked)==1 and q.days('2026-12')[3:5]==['12-23 cancelpaid','12-28 unpaid'],q.days('2026-12')
 q.close();return 'delete not confirmed, carried fee not taken, held fee not taken: all left as they were'

def nowhere_to_go(pw):
 """No later unpaid class of the same fee: the fee stays on the date, and the lesson cannot be deleted away."""
 data=seed(endDate='2026-12-31')
 q=Page(pw,data);row=q.ev(ROW,events('02','09','16','30'))
 assert '(paid — the fee stays on this date as Cancelled (Paid))' in row,row
 r=q.ev(GOOGLE,events('02','09','16','30'));assert r=={'rows':['cancel 23'],'said':['No upcoming class — kept as Cancelled (paid)']},r
 assert q.days('2026-12')==['12-02 paid','12-09 paid','12-16 paid','12-23 cancelpaid','12-30 paid'] and q.month('2026-12')==[4,250000,250000,0,'paid']
 assert q.ev(GOOGLE,events('02','09','16','30'))=={'rows':[],'said':[]}                  # the row does not come back
 before=q.stored();q.ev(OPEN,OLD);q.ev("()=>deleteLessonFromModal()")
 assert q.asked==['This cancelled class still holds ₩50,000. If the fee was not received, set it to Unpaid first, then delete it.'] and q.stored()==before,q.asked
 q.close()
 q=Page(pw,data);before=q.stored();q.ev(OPEN,OLD);q.ev("()=>deleteLessonFromModal()")
 assert q.asked==['This lesson is paid, and there is no unpaid class of the same fee to move ₩50,000 to. Cancel it instead — the fee is kept — or set it to Unpaid first if the fee was not received.'],q.asked
 assert q.stored()==before and q.month('2026-12')==PAID_IN_FULL
 q.close();return 'cancelled from the compare: Cancelled (Paid) on the date; delete refused twice, nothing written'

def another_amount(pw):
 """A class with a different fee is never matched to money that is waiting."""
 q=Page(pw);q.ev(OPEN,OLD);q.ev("()=>toggleCancelLesson()");q.add(amt=62500)
 assert not q.asked and q.days('2026-12')[3:5]==['12-23 cancelpaid','12-28 unpaid'],(q.asked,q.days('2026-12'))
 q.close()
 q=Page(pw);q.ev(CANCEL,OLD);q.asked.clear();q.add(amt=40000)
 assert not q.asked and q.days('2027-01')[0]=='01-06 paid from 12-23' and q.days('2026-12')[4]=='12-28 unpaid',q.days('2026-12')
 q.close();return '62,500 and 40,000 against 50,000: nothing asked, nothing moved'

def unpaid_as_before(pw):
 """A lesson that was not paid is cancelled, deleted and added exactly as it always was."""
 q=Page(pw,pay=False);row=q.ev(ROW,events('02','09','16','30'))
 assert 'paid' not in row and 'Cancel in app' in row,row
 r=q.ev(GOOGLE,events('02','09','16','30'));assert r=={'rows':['cancel 23'],'said':['']},r
 assert q.days('2026-12')==['12-02 unpaid','12-09 unpaid','12-16 unpaid','12-23 cancelled','12-30 unpaid'],q.days('2026-12')
 q.add();assert not q.asked and q.days('2026-12')[4]=='12-28 unpaid'
 q.ev(OPEN,NEW);q.ev("()=>deleteLessonFromModal()")
 assert q.asked==["Delete this lesson permanently? It disappears from the calendar and won't be regenerated."],q.asked
 assert q.days('2026-12')==['12-02 unpaid','12-09 unpaid','12-16 unpaid','12-23 cancelled','12-30 unpaid'],q.days('2026-12')
 q.close();return 'cancel, add and delete on unpaid lessons: no note, no question about a fee'

def in_korean(pw):
 """The questions and notes are in Korean when the app is."""
 q=Page(pw,seed(lang='ko'));row=q.ev(ROW,events('02','09','16','30'))
 assert '(납부됨 — ₩50,000은(는) 2027-01-06 수업으로 넘어갑니다)' in row,row
 q.ev(CANCEL,OLD);q.asked.clear();q.add()
 assert q.asked==['2026-12-23에 취소된 수업의 수업료 ₩50,000이(가) 2027-01-06 수업으로 넘어가 있습니다. 대신 2026-12-28 수업에 쓸까요? 2027-01-06 수업은 다시 미납이 됩니다.'],q.asked
 assert '2026-12-23 수업료 ₩50,000을(를) 2026-12-28 수업에 썼습니다' in q.toast(),q.toast()
 q.whole('ko');q.asked.clear();q.ev(OPEN,'2026-12-30');q.answers=[False];q.ev("()=>deleteLessonFromModal()")
 assert q.asked==['납부된 수업입니다. 삭제하고 ₩50,000을(를) 2027-01-06 수업으로 넘길까요?'],q.asked
 assert not any(re.search(r'[A-Za-z]{4,}',a) for a in q.asked)
 q.close();return 'the row note, the question, the toast and the delete question'

ONLY=os.getenv('KEEP_ONLY')            # one scenario by name, for working on it
SCENARIOS=[moved_in_one_step,google_in_two_steps,lesson_window_in_two_steps,deleted_then_added,said_no,nowhere_to_go,another_amount,unpaid_as_before,in_korean]
if ONLY:SCENARIOS=[s for s in SCENARIOS if s.__name__==ONLY]
failed=0
with sync_playwright() as pw:
 for s in SCENARIOS:
  try:print(f'PASS {s.__name__}: {s(pw)}',flush=True)
  except Exception as e:
   failed+=1;line=(str(e).strip().splitlines() or [type(e).__name__])[0][:500]
   print(f'FAIL {s.__name__}: {line}',flush=True)
   if os.getenv('KEEP_TRACE'):traceback.print_exc()
print(f'{len(SCENARIOS)-failed} of {len(SCENARIOS)} scenarios passed',flush=True)
sys.exit(1 if failed else 0)
