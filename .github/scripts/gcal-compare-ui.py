# Comparing with Google Calendar: what "Use Google time" and "Move in app" do to a lesson whose length differs
# from Google's (v222). Synthetic students and synthetic calendar events only, an isolated browser, no network —
# the events are handed to the compare directly; Google is never asked.
# Run: CHROMIUM_PATH=… python .github/scripts/gcal-compare-ui.py [directory to serve]
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from functools import partial
from threading import Thread
from pathlib import Path
from datetime import datetime,timezone
import os,sys,json,traceback
from playwright.sync_api import sync_playwright

ROOT=sys.argv[1] if len(sys.argv)>1 else str(Path(__file__).resolve().parents[2])
NOW=datetime(2026,12,20,3,0,0,tzinfo=timezone.utc)       # noon in Seoul, Sunday 20 December 2026
DAY='2026-12-20'
class Quiet(SimpleHTTPRequestHandler):
 def log_message(self,*a):pass
server=ThreadingHTTPServer(('127.0.0.1',0),partial(Quiet,directory=ROOT))
Thread(target=server.serve_forever,daemon=True).start();root=f'http://127.0.0.1:{server.server_port}/'

def seed(status,time='16:00',date=DAY):
 # one student with a 1.25-hour class on Sundays at 50,000, and that day's lesson already recorded
 return dict(students=[dict(id='s1',name='Fixture One',k='가상 하나',parent='',contact='',sched='Sun 16:00',dur=1.25,rate=50000,ptype='postpay')],
  lessons=[dict(id='l1',sid='s1',date=date,time=time,status=status,amt=50000,dur=1.25,notes='',workbooks=[],books=[],schoolHW=[],bract=[])],
  homework=[],settings=dict(lang='en',hourlyRate=40000))
def event(date=DAY,time='16:00',dur=1):
 h,m=map(int,time.split(':'));return dict(id='g1',date=date,mins=h*60+m,time=time,dur=dur,title='Fixture One',colorId='5',link='',series='')

class Page:
 def __init__(self,pw,data,ev):
  self.b=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH'),args=['--no-sandbox','--disable-gpu'])
  ctx=self.b.new_context(viewport={'width':1280,'height':900},locale='en-US',service_workers='block')
  ctx.route('**/*',lambda r:r.continue_() if r.request.url.startswith(root) else r.abort())
  ctx.add_init_script("if(!localStorage.gc){const data="+json.dumps(data)+";for(const [k,v] of Object.entries(data))localStorage.setItem('mc_'+k,JSON.stringify(v));localStorage.mc_onboarded='1';localStorage.gc='1';}")
  self.p=p=ctx.new_page();p.set_default_timeout(5000);self.errors=[];self.ev=ev
  p.clock.set_fixed_time(NOW);p.on('pageerror',lambda e:self.errors.append(str(e)))
  p.goto(root);p.wait_for_function("typeof students!=='undefined'&&document.readyState==='complete'")
 def rows(self,day=DAY):
  """The differences the compare shows for one day, and how many lessons match."""
  return self.p.evaluate("([ev,day])=>{const r=gcalBuildDiff('2026-12',ev);return {diffs:r.diffs.filter(d=>d.date===day||d.toDate===day).map(d=>[d.type,!!d.timeDiff,!!d.durDiff]),matched:r.matched.filter(m=>m.date===day).length};}",[self.ev,day])
 def press(self,day=DAY):
  """What the row's button does: gcalApplyOne on that day's difference, then save."""
  return self.p.evaluate("([ev,day])=>{const r=gcalBuildDiff('2026-12',ev),d=r.diffs.find(x=>x.date===day||x.toDate===day);if(!d)return false;gcalApplyOne(d);save();return true;}",[self.ev,day])
 def lesson(self):return self.p.evaluate("()=>{const l=lessons.find(x=>x.id==='l1');return [l.date,l.time,l.dur,l.amt,l.status];}")
 def classes(self,day=DAY):return self.p.evaluate("d=>getOccurrencesForDate(d,'s1').map(o=>[o.dur,o.amt,o.status])",day)
 def stored(self):return json.loads(self.p.evaluate("()=>localStorage.getItem('mc_lessons')"))
 def close(self):
  assert not self.errors,self.errors
  self.b.close()

def paid_same_start(pw):
 """The case reported: paid, same start time, 1.25h in the app and 1h in Google. One press settles the row; the money stays."""
 for status in ('paid','prepaid','partial'):
  q=Page(pw,seed(status),[event()])
  assert q.rows()=={'diffs':[['time',False,True]],'matched':0},q.rows()
  assert q.press() and q.lesson()==[DAY,'16:00',1,50000,status],q.lesson()
  assert q.rows()=={'diffs':[],'matched':1},q.rows()                  # the row does not come back
  assert q.classes()==[[1,50000,status]],q.classes()                  # still one class that day, no second one from the timetable
  assert [[l['dur'],l['amt'],l['status']] for l in q.stored() if l['id']=='l1']==[[1,50000,status]]
  q.close()
 return 'paid, prepaid and partly paid: length 1.25 → 1, amount 50,000 kept, the row gone, one class that day'

def paid_other_start(pw):
 """Paid, a different start time and a different length: one press takes both; the money stays."""
 q=Page(pw,seed('paid',time='16:30'),[event()])
 assert q.rows()=={'diffs':[['time',True,True]],'matched':0},q.rows()
 assert q.press() and q.lesson()==[DAY,'16:00',1,50000,'paid'],q.lesson()
 assert q.rows()=={'diffs':[],'matched':1},q.rows()
 q.close();return '16:30 · 1.25h → 16:00 · 1h in one press, amount kept'

def unpaid_as_before(pw):
 """Not yet paid: the length and the fee both follow Google, as they always did."""
 q=Page(pw,seed('unpaid'),[event()])
 assert q.press() and q.lesson()==[DAY,'16:00',1,40000,'unpaid'],q.lesson()      # 1h at the student's own 40,000 an hour
 assert q.rows()=={'diffs':[],'matched':1},q.rows()
 q.close();return 'length 1.25 → 1 and amount 50,000 → 40,000'

def same_length_untouched(pw):
 """A paid lesson that matches Google is not a difference, and nothing offers to change it."""
 q=Page(pw,seed('paid'),[event(dur=1.25)])
 assert q.rows()=={'diffs':[],'matched':1},q.rows()
 assert not q.press() and q.lesson()==[DAY,'16:00',1.25,50000,'paid']
 q.close();return 'no row, nothing written'

def the_button(pw):
 """The real window: the row says the fee is kept, the button's tip says what changes, and pressing it clears the row."""
 q=Page(pw,seed('paid'),[event()])
 q.p.evaluate("ev=>{gcalEvents=ev;gcalMonth='2026-12';gcalResult=gcalBuildDiff('2026-12',ev);openModal('mo-gcal');renderGcal();}",q.ev)
 row=q.p.locator('#gc-body .gc-row',has_text='12/20');row.wait_for()
 assert '(paid — fee kept)' in row.inner_text() and '1.25h' in row.inner_text(),row.inner_text()
 tip=row.locator('button').get_attribute('title')
 assert tip=="Google's length is 1h; the lesson is already paid, so only its time and length change — the fee received stays",tip
 q.p.evaluate("()=>{const i=gcalResult.diffs.findIndex(d=>d.date==='2026-12-20');gcalApplyOne(gcalResult.diffs[i]);save();gcalResult=gcalBuildDiff('2026-12',gcalEvents);renderGcal();}")
 assert q.p.locator('#gc-body .gc-row',has_text='12/20').count()==0 and q.lesson()==[DAY,'16:00',1,50000,'paid']
 q.close();return 'row shown with "paid — fee kept", cleared after the press'

SCENARIOS=[paid_same_start,paid_other_start,unpaid_as_before,same_length_untouched,the_button]
ONLY=os.getenv('GCAL_ONLY')
if ONLY:SCENARIOS=[s for s in SCENARIOS if s.__name__==ONLY]
failed=0
with sync_playwright() as pw:
 for s in SCENARIOS:
  try:print(f'PASS {s.__name__}: {s(pw)}',flush=True)
  except Exception as e:
   failed+=1;line=(str(e).strip().splitlines() or [type(e).__name__])[0][:400]
   print(f'FAIL {s.__name__}: {line}',flush=True)
   if os.getenv('GCAL_TRACE'):traceback.print_exc()
print(f'{len(SCENARIOS)-failed} of {len(SCENARIOS)} scenarios passed',flush=True)
sys.exit(1 if failed else 0)
