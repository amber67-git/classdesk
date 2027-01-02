# Google Calendar: a platform lesson is known by its title, "[째깍] …", not by green (v231).
# The calendar is recoloured after this version is out, so every state on the way must count the same
# lessons: before (platform lessons in green), half way, after (yellow with the tag), and after green
# has been turned off for good. Made-up students and made-up calendar entries only, an isolated
# browser, no network — the entries are handed to the app directly; Google is never asked.
# Run: CHROMIUM_PATH=… python .github/scripts/gcal-kind-ui.py [directory to serve]
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from functools import partial
from threading import Thread
from pathlib import Path
from datetime import datetime,timezone
import os,sys,json,traceback
from playwright.sync_api import sync_playwright

ROOT=sys.argv[1] if len(sys.argv)>1 else str(Path(__file__).resolve().parents[2])
NOW=datetime(2026,12,20,3,0,0,tzinfo=timezone.utc)       # noon in Seoul, Sunday 20 December 2026
class Quiet(SimpleHTTPRequestHandler):
 def log_message(self,*a):pass
server=ThreadingHTTPServer(('127.0.0.1',0),partial(Quiet,directory=ROOT))
Thread(target=server.serve_forever,daemon=True).start();root=f'http://127.0.0.1:{server.server_port}/'

SUN=['06','13','20','27']                                 # the Sundays of December 2026
OWN_OLD,OWN_NEW='도담(Dodam)/6/여','도담 / Dodam / 6 / 여'
PLAT_OLD,PLAT_NEW='[정기]하늘(Haneul)/7/남/영유 1년','[째깍] 하늘 / Haneul / 7 / 남'
def seed(lang='en'):
 # s1: the owner's own student, Sundays 16:00 at 50,000. s2: a platform student, Sundays 18:00 at 40,000
 # on the card — the platform's flat rate is 30,000 an hour, so the two rates can be told apart.
 pay=lambda i,sid,amt:dict(id=i,sid=sid,date='2026-12-06',time='16:00' if sid=='s1' else '18:00',status='paid',amt=amt,dur=1,notes='',workbooks=[],books=[],schoolHW=[],bract=[])
 return dict(students=[dict(id='s1',name='Dodam',k='도담',parent='',contact='',sched='Sun 16:00',dur=1,rate=50000,ptype='postpay'),
   dict(id='s2',name='Haneul',k='하늘',parent='',contact='',sched='Sun 18:00',dur=1,rate=40000,ptype='apppay')],
  lessons=[pay('l1','s1',50000),pay('l2','s2',30000)],homework=[],
  settings=dict(lang=lang,hourlyRate=40000,gcalGreenHourly=30000,gchColors=['10','2','5']))
def ev(day,time,title,color,dur=1,month='2026-12'):
 h,m=map(int,time.split(':'));d=f'{month}-{day}'
 return dict(id=f'g{d}{time}{color}',date=d,mins=h*60+m,time=time,dur=dur,title=title,colorId=color,link='',series='')
def own(title=OWN_OLD):return [ev(d,'16:00',title,'5') for d in SUN]
def plat(title,color,days=SUN):return [ev(d,'18:00',title,color) for d in days]
BEFORE=own()+plat(PLAT_OLD,'2')
AFTER=own(OWN_NEW)+plat(PLAT_NEW,'5')
HALF=own(OWN_NEW)+plat(PLAT_NEW,'5',SUN[:2])+plat(PLAT_OLD,'10',SUN[2:])

DIFF="ev=>{const r=gcalBuildDiff('2026-12',ev);return {diffs:r.diffs.map(d=>[d.type,d.sid,d.date]),matched:r.matched.length,unknown:r.unknown.length,ignored:r.ignored};}"
SAME=dict(diffs=[],matched=8,unknown=0,ignored=0)
OPEN="ev=>{gcalEvents=ev;gcalMonth='2026-12';gcalResult=gcalBuildDiff('2026-12',ev);openModal('mo-gcal');renderGcal();}"
MONEY="()=>['s1','s2'].map(s=>{const c=calcM(s,'2026-12');return [c.exp,c.paidT,c.diff,c.count];})"

class Page:
 def __init__(self,pw,data=None):
  self.b=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH'),args=['--no-sandbox','--disable-gpu'])
  ctx=self.b.new_context(viewport={'width':1280,'height':900},locale='en-US',service_workers='block')
  ctx.route('**/*',lambda r:r.continue_() if r.request.url.startswith(root) else r.abort())
  ctx.add_init_script("if(!localStorage.gk){const data="+json.dumps(data or seed())+";for(const [k,v] of Object.entries(data))localStorage.setItem('mc_'+k,JSON.stringify(v));localStorage.mc_onboarded='1';localStorage.gk='1';}")
  self.p=p=ctx.new_page();p.set_default_timeout(5000);self.errors=[]
  p.clock.set_fixed_time(NOW);p.on('pageerror',lambda e:self.errors.append(str(e)))
  p.goto(root);p.wait_for_function("typeof students!=='undefined'&&document.readyState==='complete'")
 def diff(self,evs):return self.p.evaluate(DIFF,evs)
 def green(self,on):self.p.evaluate("on=>{settings.gcalGreenLessons=on;}",on)
 def stored(self,key):return json.loads(self.p.evaluate("k=>localStorage.getItem('mc_'+k)",key))
 def toast(self):return self.p.evaluate("()=>(document.getElementById('app-toast')||{}).textContent||''")
 def close(self):
  assert not self.errors,self.errors
  self.b.close()

def before_the_change(pw):
 """The calendar as it is today — platform lessons in green, no tag: everything matches, and nothing new is shown."""
 q=Page(pw);r=q.diff(BEFORE);assert r==SAME,r
 q.p.evaluate(OPEN,BEFORE);q.p.locator('#gc-body').wait_for()
 assert q.p.locator('#gc-green').count()==0
 assert q.p.evaluate("()=>settings.gcalGreenLessons")is None,'nothing is written by reading'
 q.close();return '8 lessons match, no differences, no notice'

def after_the_change(pw):
 """Yellow with [째깍] and the new title form: the same 8 lessons match, with green still on and with green off."""
 q=Page(pw);r=q.diff(AFTER);assert r==SAME,r
 q.green(False);r=q.diff(AFTER);assert r==SAME,r
 q.close();return '8 lessons match either way'

def half_way(pw):
 """Two platform lessons changed, two still green: nothing drops out while green is on; the notice lists what is left and offers no button."""
 q=Page(pw);r=q.diff(HALF);assert r==SAME,r
 q.p.evaluate(OPEN,HALF);card=q.p.locator('#gc-green');card.wait_for();text=card.inner_text()
 assert 'Platform lessons are marked [째깍] now' in text and '2 green entries this month still name a student' in text and PLAT_OLD in text,text
 assert card.locator('button').count()==0
 q.green(False);r=q.diff(HALF)          # what turning green off too early would do — the reason there is no button yet
 assert r['diffs']==[['cancel','s2','2026-12-20'],['cancel','s2','2026-12-27']] and r['matched']==6 and r['ignored']==2,r
 q.close();return 'all 8 match while green is on; off too early, the 2 green lessons would read as missing'

def the_flat_rate(pw):
 """What a new lesson costs: the platform's flat rate for a tagged yellow title (and for green under the old rule), the student's own fee otherwise."""
 q=Page(pw)
 cost="([sid,title,color])=>gcalAmountFor(gs(sid),{title,colorId:color},1.5,'2026-12-23')"
 assert q.p.evaluate(cost,['s2',PLAT_NEW,'5'])==45000
 assert q.p.evaluate(cost,['s2',PLAT_OLD,'2'])==45000,'the old rule gives the same amount'
 assert q.p.evaluate(cost,['s2','하늘 / Haneul / 7 / 남','5'])==60000,'no tag: the fee on the student card'
 assert q.p.evaluate(cost,['s1',OWN_NEW,'5'])==75000
 # a platform lesson that is only in Google: "Add lesson" records it at the flat rate
 extra=AFTER+[ev('23','19:00',PLAT_NEW,'5',1.5)]
 r=q.diff(extra);assert r['diffs']==[['add','s2','2026-12-23']],r
 q.p.evaluate("ev=>{const r=gcalBuildDiff('2026-12',ev);gcalApplyOne(r.diffs[0]);save();}",extra)
 l=[x for x in q.stored('lessons') if x['date']=='2026-12-23'];assert len(l)==1 and [l[0]['sid'],l[0]['amt'],l[0]['dur'],l[0]['status']]==['s2',45000,1.5,'unpaid'],l
 q.close();return '45,000 for 1.5 h on the platform, 60,000 and 75,000 at the students\' own fees'

def money_in_green(pw):
 """Green is for money matters now. While green is on, one that names a student is read as a lesson; turned off in Settings, neither is."""
 q=Page(pw);evs=AFTER+[ev('21','10:00','월세','2'),ev('22','10:00','하늘 수업료 입금','10')]
 r=q.diff(evs);assert r['diffs']==[['add','s2','2026-12-22']] and r['unknown']==1,r
 q.p.evaluate(OPEN,evs);card=q.p.locator('#gc-green');card.wait_for()
 assert '1 green entries this month still name a student: 하늘 수업료 입금' in card.inner_text() and card.locator('button').count()==0,card.inner_text()
 box=q.p.locator('#gcal-green-on');q.p.evaluate("()=>renderGcalSettings()");assert box.is_checked()
 q.p.evaluate("()=>document.getElementById('gcal-green-on').click()")       # the switch in Settings → API keys → Google Calendar
 assert q.toast()=='Green events are no longer lessons',q.toast()
 s=q.stored('settings');assert s['gcalGreenLessons'] is False and s['gchColors']==['5'],s
 r=q.diff(evs);assert r==dict(diffs=[],matched=8,unknown=0,ignored=2),r
 assert q.p.locator('#gc-green').count()==0 and q.p.locator('#gc-body .grid-row.gc-row').count()==0,'the open window follows at once'
 rows=q.p.locator('#gcal-rules .gc-color-row').all_inner_texts()
 assert rows==['Banana — Lesson · student\'s rate','Title starts with [째깍] — Platform lesson · ₩30,000/h','Sage — Not a lesson','Basil — Not a lesson'],rows
 q.p.evaluate("()=>document.getElementById('gcal-green-on').click()")       # and back on
 assert q.toast()=='Green events count as platform lessons again' and q.stored('settings')['gcalGreenLessons'] is True
 assert q.diff(evs)['diffs']==[['add','s2','2026-12-22']]
 q.close();return 'on: the deposit entry reads as a lesson; off: 8 match and both green entries are ignored'

def the_button(pw):
 """Everything tagged and no green entry naming a student: the notice offers the button, and pressing it turns green off."""
 q=Page(pw);evs=AFTER+[ev('21','10:00','월세','2')]
 q.p.evaluate(OPEN,evs);card=q.p.locator('#gc-green');card.wait_for()
 assert 'No green entry this month names a student.' in card.inner_text(),card.inner_text()
 card.get_by_role('button',name='Stop counting green').click()
 q.p.wait_for_function("()=>!document.getElementById('gc-green')")
 assert q.toast()=='Green events are no longer lessons' and q.stored('settings')['gcalGreenLessons'] is False
 assert q.p.evaluate("()=>[gcalResult.diffs.length,gcalResult.matched.length,gcalResult.unknown.length,gcalResult.ignored]")==[0,8,0,1]
 q.close();return 'one press: green off, 8 still match, the rent entry is ignored'

def records_untouched(pw):
 """Reading the calendar in every state, and turning green off and on, changes no saved lesson and no Payments figure."""
 q=Page(pw);was=q.p.evaluate("()=>localStorage.getItem('mc_lessons')");money=q.p.evaluate(MONEY)
 assert money==[[200000,50000,150000,4],[150000,30000,120000,4]],money
 for evs in (BEFORE,HALF,AFTER):q.diff(evs)
 q.p.evaluate(OPEN,AFTER);q.p.evaluate("()=>{gcalSetGreen(false);gcalSetGreen(true);gcalSetGreen(false);}")
 for evs in (BEFORE,HALF,AFTER):q.diff(evs)
 assert q.p.evaluate("()=>localStorage.getItem('mc_lessons')")==was and q.p.evaluate(MONEY)==money
 q.close();return 'saved lessons byte for byte the same; expected, received and owing unchanged'

def whole_history(pw):
 """Reports → Calendar history counts the same lessons and the same children before the change and after it — and never a child called 째깍."""
 q=Page(pw)
 def past(hl,bd,own_t,color,extra=()):
  evs=[ev(d,'18:00',hl,color,1,'2026-11') for d in ('01','08','15')]+[ev(d,'17:00',bd,color,1,'2025-05') for d in ('04','11','18')]
  evs+=[ev(d,'16:00',own_t,'5',1,'2026-11') for d in ('01','08','15')]+[ev('25','17:00','Bada 보강','5',1,'2025-05')]
  return evs+list(extra)
 count="evs=>{GCH.evs=evs;GCH.colors=null;gchPrefs();const r=gchCount();return {lessons:r.lessons.length,hours:r.lessons.reduce((a,x)=>a+x.dur,0),who:[...r.students.values()].map(s=>s.n+' '+s.c).sort(),ticked:[...GCH.colors].sort()};}"
 old=q.p.evaluate(count,past(PLAT_OLD,'[정기]바다(Bada)/6/여/영유 1년',OWN_OLD,'2'))
 want=dict(lessons=10,hours=10,who=['Dodam 3','Haneul 3','바다 4'],ticked=['10','2','5'])
 assert old==want,old
 rent=[ev(d,'10:00','월세','2',1,'2026-11') for d in ('02','09','16')]
 new=past(PLAT_NEW,'[째깍] 바다 / Bada / 6 / 여',OWN_NEW,'5',rent)
 mid=q.p.evaluate(count,new)            # recoloured, green not yet turned off: the rent entries are still ticked as lessons
 assert mid['lessons']==13 and mid['who']==want['who']+['월세 3'],mid
 q.p.evaluate("()=>gcalSetGreen(false)")
 done=q.p.evaluate(count,new);assert done==dict(want,ticked=['5']),done
 assert not any('째깍' in w for w in old['who']+mid['who']+done['who'])
 q.close();return '10 lessons, 10 hours, 3 children before and after; the rent entries count only until green is off'

def in_korean(pw):
 """The notice, the button and the Settings rows in Korean."""
 q=Page(pw,seed('ko'));evs=AFTER+[ev('21','10:00','월세','2')]
 q.p.evaluate(OPEN,evs);card=q.p.locator('#gc-green');card.wait_for();text=card.inner_text()
 assert '이제 플랫폼 수업은 [째깍]으로 표시합니다' in text and '이달에는 학생 이름이 들어간 초록 일정이 없습니다.' in text,text
 card.get_by_role('button',name='초록은 이제 세지 않기').click()
 q.p.wait_for_function("()=>!document.getElementById('gc-green')")
 assert q.toast()=='이제 초록 일정은 수업으로 세지 않습니다',q.toast()
 q.p.evaluate("()=>renderGcalSettings()");rows=q.p.locator('#gcal-rules .gc-color-row').all_inner_texts()
 assert rows[1]=='제목이 [째깍]으로 시작 — 플랫폼 수업 · ₩30,000/시간' and rows[2].endswith('— 수업 아님'),rows
 q.close();return 'notice, button, toast and Settings rows read in Korean'

SCENARIOS=[before_the_change,after_the_change,half_way,the_flat_rate,money_in_green,the_button,records_untouched,whole_history,in_korean]
ONLY=os.getenv('KIND_ONLY')
if ONLY:SCENARIOS=[s for s in SCENARIOS if s.__name__==ONLY]
failed=0
with sync_playwright() as pw:
 for s in SCENARIOS:
  try:print(f'PASS {s.__name__}: {s(pw)}',flush=True)
  except Exception as e:
   failed+=1;line=(str(e).strip().splitlines() or [type(e).__name__])[0][:400]
   print(f'FAIL {s.__name__}: {line}',flush=True)
   if os.getenv('KIND_TRACE'):traceback.print_exc()
print(f'{len(SCENARIOS)-failed} of {len(SCENARIOS)} scenarios passed',flush=True)
sys.exit(1 if failed else 0)
