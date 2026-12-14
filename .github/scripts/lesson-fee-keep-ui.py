# Lessons and fees — what is entered is still there after the app is closed and opened again.
#
# The level test has leveltest-keep-ui.py; this is the same look at the lesson window, the lesson
# record and the fees. Each case does the thing through the real page, CLOSES THE PAGE, opens the
# app again in the same browser profile and reads the result back:
#   saved with a button — a lesson, a class from the timetable, "class done", a cancelled class ·
#     a completed lesson record, a draft of a lesson to come, a parent note · a fee ticked paid,
#     All paid and its undo, other income added, changed and deleted
#   not saved yet (v219) — what was typed in the lesson window, the other-income window and the
#     lesson record with no button pressed, a running stopwatch, a rewritten parent note: all of it
#     waits on the device and comes back; Close and Esc ask first
#   a device that cannot store (v219) — it is said on every page until a save goes through
#   two windows of the app on one device (v219) — neither writes over the other
#   a goal typed with no score is kept; a word added with no result is refused, not dropped (v219)
# A new way of entering a lesson or a fee gets a case here before it ships.
#
# Run:  python .github/scripts/lesson-fee-keep-ui.py     (CHROMIUM_PATH = a Chromium to use, optional)
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from functools import partial
from threading import Thread
from pathlib import Path
import os,json
from playwright.sync_api import sync_playwright

class Quiet(SimpleHTTPRequestHandler):
 def log_message(self,*a):pass
seed={k:[] for k in ['students','lessons','homework','assessments','curriculum','books','booklib','todos','materials','income']}
seed.update(students=[dict(id='a',name='Fixture A',k='A',sched='Mon 15:00',dur=1,rate=40000,ptype='postpay'),
                      dict(id='b',name='Fixture B',k='B',sched='Mon 16:00',dur=1.5,rate=60000,ptype='prepay')])
server=ThreadingHTTPServer(('127.0.0.1',0),partial(Quiet,directory=str(Path(__file__).resolve().parents[2])));Thread(target=server.serve_forever,daemon=True).start()
root=f'http://127.0.0.1:{server.server_port}/'
# The device refuses every write of the app's data (a full or blocked storage), and takes them again.
FULL="()=>{window.__set=Storage.prototype.setItem;Storage.prototype.setItem=function(k,v){if(String(k).startsWith('mc_')){const e=new Error('full');e.name='QuotaExceededError';throw e;}return window.__set.call(this,k,v);};}"
FREE="()=>{Storage.prototype.setItem=window.__set;}"

with sync_playwright() as pw:
 browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH'),args=['--no-sandbox','--disable-gpu'])
 ctx=browser.new_context(viewport={'width':1280,'height':900},locale='en-US',service_workers='block')
 ctx.route('**/*',lambda r:r.continue_() if r.request.url.startswith(root) else r.abort())
 ctx.add_init_script("if(!localStorage.lfQA){const data="+json.dumps(seed)+";for(const [k,v] of Object.entries(data))localStorage.setItem('mc_'+k,JSON.stringify(v));localStorage.mc_onboarded='1';localStorage.lfQA='1';}")
 errors=[];said=[];say={'ok':True}
 def on_dialog(d):
  # every question and alert is noted; a question is answered as the case says (OK unless told)
  said.append(d.message)
  if d.type=='confirm' and not say['ok']:d.dismiss()
  else:d.accept()
 def open_app(page='sessions'):
  q=ctx.new_page();q.set_default_timeout(8000)
  q.on('pageerror',lambda e:errors.append(str(e)));q.on('dialog',on_dialog)
  q.goto(root);q.wait_for_function("typeof APP_VERSION==='string'&&document.getElementById('page-dashboard')")
  q.wait_for_timeout(300);q.evaluate(f"showPage('{page}')");q.wait_for_timeout(200)
  return q
 p=open_app()
 def reopen(page='sessions'):
  # the app is closed — the page goes, with everything it held in memory — and opened again
  global p
  p.close();say['ok']=True;said.clear();p=open_app(page)
  return p
 def stored(key):return p.evaluate("k=>JSON.parse(localStorage.getItem('mc_'+k)||'null')",key)
 def device(key):return p.evaluate("k=>JSON.parse(localStorage.getItem(k)||'{}')",key)
 def shown(id):return p.evaluate(f"document.getElementById('{id}').classList.contains('show')")
 def bar():return p.locator('#unsaved-bar').inner_text() if p.locator('#unsaved-bar').count() else ''
 def wf(sid,date,key='workflow'):
  r=[x for x in stored('lessons') if x['sid']==sid and x['date']==date]
  return r[0].get(key) if r else None
 def record(date,name,q=None):
  # the lesson record, through the Lesson note inbox as a teacher opens it
  q=q or p
  if q.locator('dialog.flow-dialog').count()==0:q.click('#page-sessions button[onclick="flowInbox()"]')   # the inbox stays open behind a record
  inbox=q.locator('dialog.flow-dialog').first;inbox.locator('input[type=date]').fill(date);inbox.locator('input[type=date]').dispatch_event('change')
  inbox.get_by_role('button',name=name,exact=False).first.click()
  d=q.locator('dialog.flow-dialog').last
  d.evaluate("d=>d.querySelectorAll('details').forEach(x=>x.open=true)")
  return d
 def settle():p.wait_for_timeout(450)   # the lesson record looks at itself 200 ms after the last act
 def new_lesson():
  p.click('#page-sessions button[onclick="openLessonModal()"]');p.wait_for_timeout(200)
 def case(name):
  def run(fn):
   reopen();fn()
   assert not errors,errors
   print('ok ',name,flush=True)
  return run

 # the timetable is put on today's weekday: today, a week ago, two weeks ago and in a week are class days
 p.evaluate("()=>{const d=['Sun','Mon','Tue','Wed','Thu','Fri','Sat'][new Date(td()+'T12:00:00').getDay()];students[0].sched=d+' 15:00';students[1].sched=d+' 16:00';save();}")
 today=p.evaluate("td()")
 day=lambda n:p.evaluate("([d,n])=>{const x=new Date(d+'T12:00:00');x.setDate(x.getDate()+n);return fmtDate(x);}",[today,n])
 past,past2,future=day(-7),day(-14),day(7)
 # classes of next month that are still only on the timetable, and not on a day another case uses
 def spare(sid):
  r=p.evaluate("s=>{const x=new Date(td().slice(0,7)+'-15T12:00:00');x.setMonth(x.getMonth()+1);return getOccurrencesForMonth(s,fmtDate(x).slice(0,7)).filter(o=>o.isVirtual).map(o=>({id:o.id,date:o.date}));}",sid)
  r=[x for x in r if x['date'] not in (today,past,past2,future)];assert len(r)>=2,r
  return r

 @case('saved with a button: a lesson, a class from the timetable, class done, a cancelled class')
 def _():
  new_lesson()
  p.select_option('#lm-sid','a');p.fill('#lm-date',today);p.fill('#lm-topic','Topic L1');p.fill('#lm-note','Note L1')
  if p.locator('#lm-books-rows .bk-row-inp').count()==0:p.click('#mo-lesson [onclick="addBkRow()"]')
  p.locator('#lm-books-rows .bk-row-inp').first.fill('Book L1')
  if p.locator('#lm-wb-rows .wb-row').count()==0:p.click('#mo-lesson [onclick="addWbRow()"]')
  r=p.locator('#lm-wb-rows .wb-row').first.locator('input[type=text]')
  r.nth(0).fill('WB L1');r.nth(1).fill('p.1');r.nth(2).fill('p.2-3')
  p.click('#mo-lesson [onclick="saveLesson()"]');p.wait_for_timeout(200)
  o=spare('b')
  p.evaluate("id=>openLessonModal(id)",o[0]['id']);p.wait_for_timeout(200)
  p.fill('#lm-topic','Topic L2');p.click('#mo-lesson [onclick="saveLesson()"]');p.wait_for_timeout(200)
  reopen()
  l=[x for x in stored('lessons') if x.get('topic')=='Topic L1'];l1=l[0]['id'] if l else None
  assert len(l)==1 and l[0]['note']=='Note L1' and l[0]['books'][0]['name']=='Book L1' and l[0]['workbooks'][0]['hw']=='p.2-3',l
  assert [h for h in stored('homework') if 'WB L1' in h.get('content','')],'the homework of the workbook row'
  l=[x for x in stored('lessons') if x.get('topic')=='Topic L2'];assert len(l)==1 and l[0]['date']==o[0]['date'],l
  assert not bar(),bar()                       # saved: nothing waits
  # "class done" ticked on the calendar, and a class cancelled from the lesson window
  p.locator(f'''#cal-grid .cal-event-check[onclick*="'{l1}'"]''').click();p.wait_for_timeout(200)
  c=spare('b')[-1]
  p.evaluate("id=>openLessonModal(id)",c['id']);p.wait_for_timeout(200);p.click('#lm-cancelclass-btn');p.wait_for_timeout(300)
  reopen()
  assert [x for x in stored('lessons') if x['id']==l1][0].get('completed') is True,'the class ticked as done'
  l=[x for x in stored('lessons') if x['sid']=='b' and x['date']==c['date']];assert len(l)==1 and l[0]['status']=='cancelled',l

 @case('lesson record saved with a button: every field, a goal with no score, a draft, a parent note')
 def _():
  d=record(past,'Fixture A')
  d.get_by_label('Topic of this lesson').fill('Topic R1')
  d.get_by_label('Other activities done · one a line').fill('Activity R1')
  d.get_by_label('Other homework given · one a line').fill('Homework R1')
  d.get_by_label('Observations (optional)').fill('Observation R1')
  d.get_by_label('Next lesson goals (optional)').fill('Next R1')
  d.get_by_label('Note on home learning (optional)').fill('Home R1')
  d.get_by_label('Goal you looked at (optional)').fill('Goal R1')          # no score picked: used to be dropped
  d.get_by_label('Other words checked today · comma between').fill('apple');d.get_by_role('button',name='Add to the list').click()
  d.locator('select[aria-label="Result · apple"]').select_option(index=1)
  d.get_by_role('button',name='Complete without parent note').click();p.wait_for_timeout(300)
  assert 'Lesson completed' in d.locator('.flow-status').inner_text(),d.locator('.flow-status').inner_text()
  d.get_by_role('button',name='Close',exact=True).click();p.wait_for_timeout(150)
  assert not said,('a completed record is asked about when it closes',said)   # nothing is unsaved
  # a lesson still to come: a draft
  d=record(future,'Fixture A');d.get_by_label('Topic of this lesson').fill('Topic R3')
  d.get_by_role('button',name='Save as draft').click();p.wait_for_timeout(300)
  # today's lesson: completed with a parent note, the note edited and saved
  reopen()
  d=record(today,'Fixture B');d.get_by_label('Topic of this lesson').fill('Topic R2')
  d.get_by_role('button',name='Complete lesson & draft parent note').click();p.wait_for_timeout(300)
  d.get_by_label('Check and edit').fill('Edited note R2');d.get_by_role('button',name='Save note').click();p.wait_for_timeout(300)
  reopen()
  r=wf('a',past);assert r,'the completed record'
  assert r['topic']=='Topic R1' and r['observation']=='Observation R1' and r['next']=='Next R1',r
  for part,text in dict(actual='Activity R1',homework='Homework R1',home='Home R1',words='apple').items():assert text in json.dumps(r.get(part)),(part,r.get(part))
  assert (r.get('rubric') or {}).get('goal')=='Goal R1',('a goal typed with no score',r.get('rubric'))
  assert [h for h in p.evaluate("flowHomework('a')") if 'Homework R1' in h.get('content','')],'the homework given'
  assert (wf('a',future,'workflowPlan') or {}).get('topic')=='Topic R3'
  r=wf('b',today);assert r and r['draft']=='Edited note R2' and r['state']=='draft',r
  assert not bar() and not device('cd_flow_draft'),(bar(),device('cd_flow_draft'))

 @case('fees saved with a button: paid on the calendar, All paid and its undo, other income')
 def _():
  reopen('payments')
  n0=len([x for x in stored('lessons') if x['status']=='paid'])
  p.locator('#pm-calendar-grid .cal-event-check:not(:checked):not(:disabled)').first.click();p.wait_for_timeout(200)
  reopen('payments')
  assert len([x for x in stored('lessons') if x['status']=='paid'])==n0+1
  p.click('#pm-tabs [data-tab="summary"]');p.wait_for_timeout(200)
  p.locator('#pm-rows [onclick^="markAllPaid(\'a\'"]').click();p.wait_for_timeout(200)
  reopen('payments')
  assert p.evaluate("calcM('a',tm()).diff")==0 and p.evaluate("calcM('a',tm()).paidT")>0
  p.click('#pm-tabs [data-tab="summary"]');p.wait_for_timeout(200)
  p.locator('#pm-rows [onclick^="markAllUnpaid(\'a\'"]').click();p.wait_for_timeout(200)
  reopen('payments')
  assert p.evaluate("calcM('a',tm()).paidT")==0
  p.click('#pm-tabs [data-tab="summary"]');p.wait_for_timeout(200)
  p.locator('#pm-summary-stats [onclick="openIncomeModal()"]').click();p.wait_for_timeout(200)
  p.fill('#im-amt','12345');p.fill('#im-note','Bonus F3');p.click('#mo-income [onclick="saveIncome()"]');p.wait_for_timeout(200)
  reopen('payments')
  inc=stored('income');assert len(inc)==1 and inc[0]['amt']==12345 and inc[0]['note']=='Bonus F3',inc
  assert not bar(),bar()
  p.click('#pm-tabs [data-tab="summary"]');p.wait_for_timeout(200)
  p.locator('#pm-income-body .bic').first.click();p.wait_for_timeout(200)
  p.fill('#im-amt','20000');p.click('#mo-income [onclick="saveIncome()"]');p.wait_for_timeout(200)
  reopen('payments')
  inc=stored('income');assert len(inc)==1 and inc[0]['amt']==20000,inc
  p.click('#pm-tabs [data-tab="summary"]');p.wait_for_timeout(200)
  p.locator('#pm-income-body .bic').first.click();p.wait_for_timeout(200)
  p.click('#im-delete');p.wait_for_timeout(200)
  reopen('payments')
  assert stored('income')==[],stored('income')

 @case('lesson window, not saved: typing and a running stopwatch come back; the X asks; an untouched window leaves nothing')
 def _():
  # a window opened and closed with nothing done in it: no question, nothing kept
  say['ok']=False
  new_lesson();p.click('#mo-lesson .mt .bic');p.wait_for_timeout(150)
  assert not shown('mo-lesson') and not said and not device('cd_form_draft'),(said,device('cd_form_draft'))
  # typed, a stopwatch started, the app closed
  new_lesson()
  p.select_option('#lm-sid','a');p.fill('#lm-date',past2);p.fill('#lm-topic','Topic D1');p.fill('#lm-note','A long note typed during the lesson')
  if p.locator('#lm-books-rows .bk-row-inp').count()==0:p.click('#mo-lesson [onclick="addBkRow()"]')
  p.locator('#lm-books-rows .bk-row-inp').first.fill('Book D1')
  r=p.locator('#lm-wb-rows .wb-row').first.locator('input[type=text]');r.nth(0).fill('WB D1');r.nth(2).fill('p.9')
  p.click('#sw-lm-wbtime-start');p.wait_for_timeout(1300)
  reopen()
  assert not [x for x in stored('lessons') if x.get('topic')=='Topic D1']
  assert 'Fixture A' in bar() and 'lesson window' in bar(),bar()       # the app says what waits
  p.locator('#unsaved-bar [data-unsaved-open]').first.click();p.wait_for_timeout(300)
  assert shown('mo-lesson')
  assert p.input_value('#lm-sid')=='a' and p.input_value('#lm-date')==past2 and p.input_value('#lm-topic')=='Topic D1' and p.input_value('#lm-note')=='A long note typed during the lesson'
  assert p.locator('#lm-books-rows .bk-row-inp').first.input_value()=='Book D1'
  r=p.locator('#lm-wb-rows .wb-row').first.locator('input[type=text]');assert r.nth(0).input_value()=='WB D1' and r.nth(2).input_value()=='p.9'
  sw=p.evaluate("({run:SW['lm-wbtime'].running,ms:Date.now()-SW['lm-wbtime'].t0})");assert sw['run'] and sw['ms']>=1300,sw   # it went on counting
  # the X and Esc ask before they throw it away; "no" leaves the window as it is
  say['ok']=False
  p.click('#mo-lesson .mt .bic');p.wait_for_timeout(150)
  assert shown('mo-lesson') and any('Close without saving' in m for m in said),said
  said.clear();p.locator('#lm-topic').focus();p.keyboard.press('Escape');p.wait_for_timeout(150)
  assert shown('mo-lesson') and any('Close without saving' in m for m in said),said
  assert p.input_value('#lm-topic')=='Topic D1'
  say['ok']=True
  p.click('#mo-lesson [onclick="saveLesson()"]');p.wait_for_timeout(300)
  reopen()
  l=[x for x in stored('lessons') if x.get('topic')=='Topic D1']
  assert len(l)==1 and l[0]['date']==past2 and l[0]['books'][0]['name']=='Book D1' and l[0]['workbooks'][0]['hw']=='p.9',l
  assert not bar() and not device('cd_form_draft'),(bar(),device('cd_form_draft'))
  # a class from the timetable, typed in and left: the same class opened again has it back
  o=spare('a')
  p.evaluate("id=>openLessonModal(id)",o[0]['id']);p.wait_for_timeout(200);p.fill('#lm-topic','Topic D2');p.wait_for_timeout(100)
  reopen()
  assert 'lesson window' in bar(),bar()
  p.evaluate("id=>openLessonModal(id)",o[0]['id']);p.wait_for_timeout(300)
  assert p.input_value('#lm-topic')=='Topic D2'
  # thrown away with the X, on a yes
  p.click('#mo-lesson .mt .bic');p.wait_for_timeout(150)
  assert not shown('mo-lesson') and not device('cd_form_draft') and not bar()
  # and from the bar
  new_lesson();p.fill('#lm-topic','Topic D3');p.wait_for_timeout(100)
  reopen()
  p.locator('#unsaved-bar [data-unsaved-drop]').first.click();p.wait_for_timeout(150)
  assert not bar() and not device('cd_form_draft')

 @case('other income, not saved: comes back, and is stored once saved')
 def _():
  reopen('payments')
  p.click('#pm-tabs [data-tab="summary"]');p.wait_for_timeout(200)
  p.locator('#pm-summary-stats [onclick="openIncomeModal()"]').click();p.wait_for_timeout(200)
  p.fill('#im-amt','7777');p.fill('#im-note','typed only');p.wait_for_timeout(100)
  reopen('payments')
  assert stored('income')==[] and 'Other income' in bar() and 'typed only' in bar(),bar()
  p.locator('#unsaved-bar [data-unsaved-open]').first.click();p.wait_for_timeout(300)
  assert shown('mo-income') and p.input_value('#im-amt').replace(',','')=='7777' and p.input_value('#im-note')=='typed only'
  p.click('#mo-income [onclick="saveIncome()"]');p.wait_for_timeout(200)
  reopen('payments')
  inc=stored('income');assert len(inc)==1 and inc[0]['amt']==7777 and inc[0]['note']=='typed only',inc
  assert not bar() and not device('cd_form_draft')
  p.evaluate("()=>{income.length=0;save();}")

 @case('lesson record, not saved: comes back after the app closes; Close and Esc ask; then it completes')
 def _():
  # opened and closed with nothing entered: no question, nothing kept
  say['ok']=False
  d=record(past2,'Fixture B');settle();d.get_by_role('button',name='Close',exact=True).click();p.wait_for_timeout(150)
  assert not said and not device('cd_flow_draft'),(said,device('cd_flow_draft'))
  reopen()
  d=record(past2,'Fixture B')
  d.get_by_label('Topic of this lesson').fill('Topic U1')
  d.get_by_label('Other activities done · one a line').fill('Activity U1')
  d.get_by_label('Other homework given · one a line').fill('Homework U1')
  d.get_by_label('Observations (optional)').fill('Observation U1')
  d.get_by_label('Next lesson goals (optional)').fill('Next U1')
  d.get_by_label('Goal you looked at (optional)').fill('Goal U1')
  d.get_by_label('Other words checked today · comma between').fill('apple');d.get_by_role('button',name='Add to the list').click()
  settle()
  reopen()                                                             # no button was pressed
  assert not wf('b',past2),'nothing was saved, and nothing may look saved'
  assert 'Fixture B' in bar() and 'lesson record' in bar(),bar()
  p.click('#page-sessions button[onclick="flowInbox()"]')
  inbox=p.locator('dialog.flow-dialog').first;inbox.locator('input[type=date]').fill(past2);inbox.locator('input[type=date]').dispatch_event('change')
  row=inbox.get_by_role('button',name='Fixture B',exact=False).first
  assert 'not saved — on this device' in row.inner_text(),row.inner_text()
  row.click();d=p.locator('dialog.flow-dialog').last;d.evaluate("d=>d.querySelectorAll('details').forEach(x=>x.open=true)")
  assert 'did not save is back in this window' in d.inner_text()
  assert d.get_by_label('Topic of this lesson').input_value()=='Topic U1'
  assert d.get_by_label('Observations (optional)').input_value()=='Observation U1' and d.get_by_label('Next lesson goals (optional)').input_value()=='Next U1'
  assert d.get_by_label('Goal you looked at (optional)').input_value()=='Goal U1'
  assert d.locator('select[aria-label="Result · apple"]').count()==1,'the word added by hand'
  # Close and Esc ask; "no" leaves the window open with everything in it
  say['ok']=False
  d.get_by_role('button',name='Close',exact=True).click();p.wait_for_timeout(150)
  assert d.is_visible() and any('Close without saving' in m for m in said),said
  said.clear();d.get_by_label('Topic of this lesson').focus();p.keyboard.press('Escape');p.wait_for_timeout(150)
  assert d.is_visible() and any('Close without saving' in m for m in said),said
  # "yes" closes it — and it still waits on the device
  say['ok']=True
  d.get_by_role('button',name='Close',exact=True).click();p.wait_for_timeout(200)
  assert device('cd_flow_draft'),'closed on a yes: the entries stay on the device'
  reopen()
  p.locator('#unsaved-bar [data-unsaved-open]').first.click();p.wait_for_timeout(300)       # from the bar this time
  d=p.locator('dialog.flow-dialog').last;d.evaluate("d=>d.querySelectorAll('details').forEach(x=>x.open=true)")
  assert d.get_by_label('Topic of this lesson').input_value()=='Topic U1'
  d.locator('select[aria-label="Result · apple"]').select_option(index=1)
  d.get_by_role('button',name='Complete without parent note').click();p.wait_for_timeout(300)
  assert 'Lesson completed' in d.locator('.flow-status').inner_text(),d.locator('.flow-status').inner_text()
  reopen()
  r=wf('b',past2);assert r and r['topic']=='Topic U1' and r['observation']=='Observation U1' and r['next']=='Next U1',r
  for part,text in dict(actual='Activity U1',homework='Homework U1',rubric='Goal U1',words='apple').items():assert text in json.dumps(r.get(part)),(part,r.get(part))
  assert not bar() and not device('cd_flow_draft'),(bar(),device('cd_flow_draft'))

 @case('parent note rewritten and not saved: back in its box; entries thrown away on request')
 def _():
  d=record(today,'Fixture A');d.get_by_label('Topic of this lesson').fill('Topic U2')
  d.get_by_role('button',name='Complete lesson & draft parent note').click();p.wait_for_timeout(300)
  first=wf('a',today)['draft']
  d.get_by_label('Check and edit').fill('Rewritten note U2');settle()
  reopen()                                                             # Save note was not pressed
  assert wf('a',today)['draft']==first and 'lesson record' in bar(),bar()
  d=record(today,'Fixture A')
  assert d.get_by_label('Check and edit').input_value()=='Rewritten note U2'
  d.get_by_role('button',name='Save note').click();p.wait_for_timeout(300)
  reopen()
  assert wf('a',today)['draft']=='Rewritten note U2' and not bar() and not device('cd_flow_draft'),(bar(),device('cd_flow_draft'))
  # "Throw it away" in the window that came back: the window is as stored again
  d=record(future,'Fixture B');d.get_by_label('Topic of this lesson').fill('Topic U3');settle()
  reopen()
  d=record(future,'Fixture B');assert d.get_by_label('Topic of this lesson').input_value()=='Topic U3'
  d.get_by_role('button',name='Throw it away').click();p.wait_for_timeout(300)
  d=p.locator('dialog.flow-dialog').last
  assert d.get_by_label('Topic of this lesson').input_value()!='Topic U3' and not device('cd_flow_draft')

 @case('a word added with no result: refused and said, not dropped; taken off or given a result it completes')
 def _():
  d=record(past,'Fixture B')
  d.get_by_label('Topic of this lesson').fill('Topic W1')
  d.get_by_label('Other words checked today · comma between').fill('pear, plum');d.get_by_role('button',name='Add to the list').click()
  d.get_by_role('button',name='Complete without parent note').click();p.wait_for_timeout(300)
  msg=d.locator('.flow-status').inner_text()
  assert 'Pick a result' in msg and 'pear' in msg and 'plum' in msg and 'Lesson completed' not in msg,msg
  assert not wf('b',past),'refused: nothing is stored as completed'
  d.locator('select[aria-label="Result · pear"]').select_option(index=1)
  d.get_by_role('button',name='Take off the list · plum').click()
  d.get_by_role('button',name='Complete without parent note').click();p.wait_for_timeout(300)
  assert 'Lesson completed' in d.locator('.flow-status').inner_text(),d.locator('.flow-status').inner_text()
  reopen()
  w=json.dumps(wf('b',past)['words']);assert 'pear' in w and 'plum' not in w,w

 @case('a device that cannot store: said on every page until a save goes through, then everything is there')
 def _():
  reopen('payments')
  n0=len([x for x in stored('lessons') if x['status']=='paid'])
  p.evaluate(FULL)
  for _ in range(2):                                                    # two fees within the same minute
   p.locator('#pm-calendar-grid .cal-event-check:not(:checked):not(:disabled)').first.click();p.wait_for_timeout(250)
   assert p.locator('#save-fail-bar').is_visible(),'a fee that was not stored looks saved'
  assert len([x for x in stored('lessons') if x['status']=='paid'])==n0   # the device really refused
  # other income: refused, the window stays open with what was typed
  p.click('#pm-tabs [data-tab="summary"]');p.wait_for_timeout(200)
  p.locator('#pm-summary-stats [onclick="openIncomeModal()"]').click();p.wait_for_timeout(200)
  p.fill('#im-amt','5555');p.click('#mo-income [onclick="saveIncome()"]');p.wait_for_timeout(250)
  assert shown('mo-income') and p.input_value('#im-amt').replace(',','')=='5555' and p.evaluate("income.length")==0
  say['ok']=True;p.click('#mo-income .mt .bic');p.wait_for_timeout(150)
  # a lesson added on another page: the bar is there too
  p.evaluate("showPage('sessions')");p.wait_for_timeout(200)
  assert p.locator('#save-fail-bar').is_visible()
  new_lesson();p.select_option('#lm-sid','a');p.fill('#lm-date',today);p.fill('#lm-topic','Topic H1');p.click('#mo-lesson [onclick="saveLesson()"]');p.wait_for_timeout(300)
  assert p.locator('#save-fail-bar').is_visible() and not [x for x in stored('lessons') if x.get('topic')=='Topic H1']
  p.locator('#save-fail-bar button').click();p.wait_for_timeout(250)    # Try again, still full
  assert p.locator('#save-fail-bar').is_visible()
  p.evaluate(FREE)                                                      # space was made
  p.locator('#save-fail-bar button').click();p.wait_for_timeout(250)
  assert p.locator('#save-fail-bar').count()==0
  reopen('payments')
  assert len([x for x in stored('lessons') if x['status']=='paid'])==n0+2
  assert len([x for x in stored('lessons') if x.get('topic')=='Topic H1'])==1 and p.locator('#save-fail-bar').count()==0

 @case('two windows of the app on one device: neither writes over the other')
 def _():
  global p
  p.evaluate("()=>{lessons.forEach(l=>{if(l.status==='paid')l.status='unpaid';});save();}")
  p.close()
  p1=open_app('payments');p2=open_app('payments')                       # both open before anything is changed
  ids=p1.evaluate("getOccurrencesForMonth('b',tm()).filter(o=>o.status==='unpaid').map(o=>o.id)")
  p1.evaluate("id=>togglePaymentPaid(id,true)",ids[0]);p1.wait_for_timeout(300)
  assert p2.evaluate("getOccurrencesForMonth('b',tm()).filter(o=>o.status==='paid').length")==1,'the other window does not show it'
  p2.evaluate("id=>togglePaymentPaid(id,true)",ids[1]);p2.wait_for_timeout(300)
  # a lesson record written in one window (a draft: the lesson is still to come), then a fee ticked in the other
  p1.evaluate("showPage('sessions')");p1.wait_for_timeout(200)
  d=record(future,'Fixture B',p1);d.get_by_label('Topic of this lesson').fill('Topic M2')
  d.get_by_role('button',name='Save as draft').click();p1.wait_for_timeout(300)
  assert 'Draft saved' in d.locator('.flow-status').inner_text(),d.locator('.flow-status').inner_text()
  # a setting changed in one window, another setting in the other
  p1.evaluate("()=>{settings.qaOne='one';save();}");p2.wait_for_timeout(300)
  p2.evaluate("()=>{settings.qaTwo='two';save();}")
  ids=p2.evaluate("getOccurrencesForMonth('a',tm()).filter(o=>o.status!=='paid').map(o=>o.id)")
  p2.evaluate("id=>togglePaymentPaid(id,true)",ids[0]);p2.wait_for_timeout(300)
  p1.close();p2.close()
  p=open_app('payments')
  assert p.evaluate("getOccurrencesForMonth('b',tm()).filter(o=>o.status==='paid').length")==2,'a fee ticked in one of the windows is gone'
  assert p.evaluate("lessons.some(l=>l.workflowPlan&&l.workflowPlan.topic==='Topic M2')"),'the record written in the first window is gone'
  assert p.evaluate("getOccurrencesForMonth('a',tm()).filter(o=>o.status==='paid').length")==1
  s=stored('settings');assert s.get('qaOne')=='one' and s.get('qaTwo')=='two',s

 assert not errors,errors
 browser.close()
print('lessons and fees: everything entered was still there after the app was closed and opened again')
