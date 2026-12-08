from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from functools import partial
from threading import Thread
from pathlib import Path
import os
from playwright.sync_api import sync_playwright
from PIL import Image
from base64 import b64encode
from io import BytesIO
import json,time,fitz
buf=BytesIO();Image.new('RGB',(8,8),'white').save(buf,format='PNG')
img='data:image/png;base64,'+b64encode(buf.getvalue()).decode()
pack={'format':'ClassDesk weekly pack 1','version':'1','topic':'Practice','words':{'AB':[],'C':[],'DE':[]},'pages':[{'id':g+k,'title':g+' '+k,'level':g,'skill':'speaking','purpose':k,'image':img} for g in ['AB','C'] for k in ['classwork','homework']]}
def lesson(id,sid,time):
 return dict(id=id,sid=sid,date='2026-12-06',time=time,status='unpaid',amt=0,dur=1,workbooks=[],books=[],schoolHW=[],bract=[])
units=[dict(id='begin',title='First',start=3,end=7),dict(id='check',title='Review',start=11,end=12)]
profile=dict(workbooks=[dict(id='b',edition='v1',unit='begin')],homework=[dict(kind='Book Show & Tell',amount='5 sentences')],extraPrint=True)
seed={k:[] for k in ['students','lessons','homework','assessments','curriculum','books','booklib','todos','materials','income']}
seed.update(students=[dict(id=i,name=n,lv={'speaking':{'l':g}},learningProfile=profile) for i,n,g in [('a','Fixture A','A'),('b','Fixture B','C')]],lessons=[lesson('am','a','09:00'),lesson('pm','a','15:00'),lesson('b1','b','10:00')],
 curriculum=[dict(id='w',year=2026,month='DEC',week='1',topic='Animals',books='**Test Book**',acts='Skipped game',sAB='Ask a question',sC='Explain an answer'),dict(id='xmas',year=2026,month='DEC',week='2',topic='Gifts',acts='Wrap a present'),dict(id='rest',year=2026,month='DEC',week='3',topic='At the Restaurant',acts='Order a meal')],books=[dict(id='b',name='Practice workbook',flowToc={'edition':'v1','units':units})])
server=ThreadingHTTPServer(('127.0.0.1',0),partial(SimpleHTTPRequestHandler,directory=str(Path(__file__).resolve().parents[2])));Thread(target=server.serve_forever,daemon=True).start()
root=f'http://127.0.0.1:{server.server_port}/'
with sync_playwright() as pw:
 browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH'),args=['--no-sandbox','--disable-gpu'])
 ctx=browser.new_context(viewport={'width':390,'height':844},locale='en-US',service_workers='block',permissions=['clipboard-read','clipboard-write'])
 ctx.route('**/*',lambda r:r.continue_() if r.request.url.startswith(root) else r.abort())
 ctx.add_init_script("if(!localStorage.flowQA){const data="+json.dumps(seed)+";for(const [k,v] of Object.entries(data))localStorage.setItem('mc_'+k,JSON.stringify(v));localStorage.mc_onboarded='1';localStorage.flowQA='1'}")
 p=ctx.new_page();p.set_default_timeout(5500)
 p.on("pageerror",lambda e:print('PAGE ERROR',e,flush=True))
 p.goto(root)
 p.locator('.mob-menu-btn').click();p.locator('.ni[data-page=sessions]').click()
 p.locator('#page-sessions button[onclick="flowInbox()"]').click()
 inbox=p.locator('dialog.flow-dialog').first;inbox.locator('input[type=date]').fill('2026-12-06')
 def open_row(time):inbox.get_by_role('button',name=time,exact=False).click();return p.locator('dialog.flow-dialog').last
 d=open_row('09:00')
 assert d.get_by_text('Ask a question',exact=True).is_visible()
 # v213: an English app shows no Korean in the record; the week is one line, not a list of every week.
 import re
 assert not re.search('[\uac00-\ud7a3]',d.inner_text()),'Korean text in the English lesson record'
 assert d.locator('.flow-week-pick').is_hidden() and 'DEC 2026 · Week 1 — Animals' in d.locator('.flow-week-now').inner_text()
 assert 'Suggested for 2026-12-06' in d.locator('.flow-week-now').inner_text()
 d.get_by_role('button',name='Weekly print · record what was given').click()
 w=p.locator('#weekly-print-dialog')
 w.locator('input[type=file]').set_input_files({'name':'test.json','mimeType':'application/json','buffer':json.dumps(pack).encode()})
 w.locator('ol li').first.wait_for();w.locator('[data-purpose]').select_option('homework')
 assert 'AB homework' in w.locator('ol').inner_text() and 'classwork' not in w.locator('ol').inner_text()
 with p.expect_popup() as popup:w.get_by_role('button',name='Preview / save PDF').click()
 preview=popup.value;preview.wait_for_function("document.images.length===1 && document.images[0].naturalWidth>0")
 assert len(fitz.open(stream=preview.pdf(prefer_css_page_size=True),filetype='pdf'))==2
 preview.close()
 assert p.evaluate("lessons.every(l=>!l.workflow)")
 assert p.evaluate("weeklyData('getAllKeys',IDBKeyRange.bound(['local','assignment'],['local','assignment',[]])).then(a=>a.length)")==0
 w.get_by_role('button',name='Record assignment').click()
 p.wait_for_function("Array.from(document.querySelectorAll('dialog.flow-dialog select')).some(x=>x.parentElement.textContent.includes('New pages given'))")
 w.get_by_role('button',name='Close',exact=True).click()
 d.get_by_label('New pages given').select_option('0')
 start=time.monotonic()
 d.get_by_label('Test Book',exact=True).check();d.get_by_label('AB homework',exact=True).check()
 d.get_by_label('Progress',exact=True).select_option('completed')
 d.get_by_role('button',name='Complete lesson & draft parent note').click()
 note=d.get_by_label('Check and edit');assert '감사합니다' in note.input_value() and 'Test Book' in note.input_value() and 'AB homework' in note.input_value() and 'Skipped game' not in note.input_value()
 d.get_by_role('button',name='AI wording',exact=False).click()
 d.get_by_role('button',name='Copy for KakaoTalk').click()
 assert p.evaluate("lessons.find(l=>l.id==='am').workflow.state")== 'draft'
 d.get_by_role('button',name='Mark ready',exact=True).click();d.get_by_role('button',name='Mark sent').click()
 print('PASS phone preview, assignment, confirmed note, fallback and sent state; automated happy path',round(time.monotonic()-start,1),'seconds',flush=True)
 d.get_by_role('button',name='Close',exact=True).click()
 d=open_row('15:00');assert d.get_by_label('Practice workbook · v1').input_value()=='check'
 assert d.get_by_text('1. Previous homework',exact=True).is_visible()
 d.get_by_label('AB homework',exact=True).select_option('done')
 d.get_by_role('button',name='Complete without parent note').click()
 assert p.evaluate("flowHomework('a').find(h=>h.content==='AB homework').status")=='done'
 assert p.evaluate("rpLearningTotals('a',['2026-12']).hw.done")==1
 d.get_by_role('button',name='Close',exact=True).click()
 d=open_row('10:00');assert d.get_by_text('Explain an answer',exact=True).is_visible() and d.get_by_text('No homework was given last time.').is_visible()
 d.get_by_role('button',name='Weekly print · record what was given').click();w.locator('ol li').first.wait_for()
 assert 'C homework' in w.locator('ol').inner_text() and 'AB homework' not in w.locator('ol').inner_text()
 w.get_by_role('button',name='Close',exact=True).click()
 print('PASS same-day next unit, scoped homework, distinct applied levels',flush=True)
 # v213: another week replaces the suggestion only after a yes; a second correction is the one kept.
 d.get_by_label('Explain an answer',exact=True).check()
 d.get_by_role('button',name='Next week ›').click()          # the confirm is dismissed: nothing changes
 assert '— Animals' in d.locator('.flow-week-now').inner_text() and d.get_by_label('Explain an answer',exact=True).is_checked()
 p.once('dialog',lambda x:x.accept())
 d.get_by_role('button',name='Next week ›').click()
 assert '— Gifts' in d.locator('.flow-week-now').inner_text() and 'Chosen by you' in d.locator('.flow-week-now').inner_text()
 assert d.get_by_label('Wrap a present',exact=True).is_visible() and not d.get_by_label('Explain an answer',exact=True).count()
 d.get_by_role('button',name='Next week ›').click()          # nothing ticked: no question
 assert '— At the Restaurant' in d.locator('.flow-week-now').inner_text() and d.get_by_label('Topic of this lesson').input_value()=='At the Restaurant'
 d.get_by_label('Order a meal',exact=True).check()
 d.get_by_role('button',name='Complete without parent note').click()
 rec=p.evaluate("lessons.find(l=>l.id==='b1').workflow")
 assert rec['week']=='rest' and rec['weekAuto']=='w' and [(x['from'],x['to']) for x in rec['weekLog']]==[('w','rest')]
 assert p.evaluate("lessons.find(l=>l.id==='am').workflow.week")=='w' and p.evaluate("curriculum.map(c=>c.topic).join()")=='Animals,Gifts,At the Restaurant'
 d.get_by_role('button',name='Close',exact=True).click()
 d=open_row('10:00')
 assert '— At the Restaurant' in d.locator('.flow-week-now').inner_text() and d.get_by_label('Order a meal',exact=True).is_checked()
 d.get_by_role('button',name='Change').click();p.once('dialog',lambda x:x.accept());d.get_by_label('Week',exact=True).select_option('xmas')
 assert '— Gifts' in d.locator('.flow-week-now').inner_text()
 d.get_by_label('Wrap a present',exact=True).check()
 d.get_by_role('button',name='Complete without parent note').click()
 rec=p.evaluate("lessons.find(l=>l.id==='b1').workflow")
 assert rec['week']=='xmas' and [(x['from'],x['to']) for x in rec['weekLog']]==[('w','rest'),('rest','xmas')]
 assert p.evaluate("flowReportBooks(lessons.find(l=>l.id==='b1')).length")==0 and [a['text'] for a in rec['actual']]==['Wrap a present']
 d.get_by_role('button',name='Close',exact=True).click()
 print('PASS curriculum suggested, declined, changed twice, kept after reopening; others untouched',flush=True)
 # v213: only lessons with a record count as held; the timetable and cancellations are apart.
 t=p.evaluate("flowTimeStats('a','2026-12-01','2026-12-06')")
 assert (t['held'],t['heldH'],t['open'],t['cancelled'])==(2,2,0,0),t
 p.evaluate("""()=>lessons.push({id:'c1',sid:'a',date:'2026-12-02',time:'10:00',status:'cancelled',cancelWhy:'teacher',amt:0,dur:1.5,workbooks:[],books:[],schoolHW:[],bract:[]},
  {id:'u1',sid:'a',date:'2026-12-03',time:'10:00',status:'unpaid',amt:0,dur:1.5,workbooks:[],books:[],schoolHW:[],bract:[]})""")
 t=p.evaluate("flowTimeStats('a','2026-12-01','2026-12-06')")
 assert (t['scheduled'],t['held'],t['open'],t['openH'],t['cancelled'],t['why'])==(4,2,1,1.5,1,{'teacher':1}),t
 assert t['gap'] is None and t['perWeek']==2,t   # one day held: no gap; a period under a week counts as one week
 p.evaluate("()=>{for(const id of ['c1','u1'])lessons.splice(lessons.findIndex(l=>l.id===id),1)}")
 print('PASS lesson time: held, not recorded and cancelled by reason',flush=True)
 # PR #86 review: what counts as a lesson held, what a draft keeps, and which week opens.
 p.evaluate("""()=>lessons.push({id:'s1',sid:'a',date:'2026-12-03',time:'10:00',status:'unpaid',amt:0,dur:1,workbooks:[],books:[],schoolHW:[{name:'School spelling'}],bract:[]},
  {id:'t1',sid:'b',date:'2026-12-04',time:'10:00',status:'unpaid',amt:0,dur:1,workbooks:[],books:[],schoolHW:[],bract:[]},
  {id:'t2',sid:'b',date:'2026-12-05',time:'10:00',status:'unpaid',amt:0,dur:1,workbooks:[],books:[],schoolHW:[],bract:[]})""")
 t=p.evaluate("flowTimeStats('a','2026-12-03','2026-12-03')")
 assert (t['held'],t['open'])==(1,0),t                          # school homework help alone is a lesson held
 p.evaluate("openFlowLesson(lessons.find(l=>l.id==='t1'))");d=p.locator('dialog.flow-dialog').last
 assert d.get_by_label('Topic of this lesson').input_value()=='Animals'
 d.get_by_role('button',name='Complete without parent note').click()
 assert 'Tick at least one thing' in d.locator('.flow-status').inner_text() and not p.evaluate("!!lessons.find(l=>l.id==='t1').workflow")   # a topic the curriculum filled in is not a lesson
 d.get_by_label('Topic of this lesson').fill('Zoo words')
 d.get_by_role('button',name='Complete lesson & draft parent note').click()
 note=d.get_by_label('Check and edit');first=note.input_value();assert 'Zoo words' in first
 note.fill('Edited by the teacher, not saved yet')
 d.get_by_role('button',name='Complete lesson & draft parent note').click()   # "make a new note?" is dismissed
 assert d.get_by_label('Check and edit').input_value()=='Edited by the teacher, not saved yet'
 assert p.evaluate("lessons.find(l=>l.id==='t1').workflow.draft")=='Edited by the teacher, not saved yet'
 d.get_by_role('button',name='Close',exact=True).click()
 for again in (False,True):
  p.evaluate("openFlowLesson(lessons.find(l=>l.id==='t2'))");d=p.locator('dialog.flow-dialog').last
  if not again:d.get_by_label('Other activities done · one a line').fill('Snowman craft')
  d.get_by_role('button',name='Save as draft').click();d.get_by_role('button',name='Close',exact=True).click()
 assert p.evaluate("lessons.find(l=>l.id==='t2').workflowPlan.activities.filter(a=>a.text==='Snowman craft').length")==1
 now=p.evaluate("""()=>{const k=flowWeekKey(td());let id=flowWeekFor({date:td()});
   if(!id){id='now';curriculum.push({id,year:k.year,month:k.month,week:String(k.week),topic:'Now'});}
   curriculum.push({id:'old',year:2024,month:'JAN',week:'1',topic:'Old'});
   showPage('curriculum');const y=document.getElementById('curr-yf');y.value='2024';renderCurriculum();
   openWeeklyPrint();return [id,y.value,document.querySelector('#weekly-print-dialog select').value];}""")
 assert now[1]=='2024' and now[2]==now[0],now                   # this week opens even when Curriculum shows another year
 p.locator('#weekly-print-dialog').get_by_role('button',name='Close',exact=True).click()
 # PR #86 follow-ups: an emptied note box, a filled-in topic kept in a draft, school homework typed in the lesson editor.
 p.evaluate("openFlowLesson(lessons.find(l=>l.id==='t1'))");d=p.locator('dialog.flow-dialog').last
 answers=[]
 def answer(dlg):
  dlg.accept() if answers.pop(0) else dlg.dismiss()
 p.on('dialog',answer)
 d.get_by_label('Check and edit').fill('');answers[:]=[False,False]
 d.get_by_role('button',name='Complete lesson & draft parent note').click()   # keep the note → the box is empty → "remove it?" no
 assert not answers and p.evaluate("lessons.find(l=>l.id==='t1').workflow.draft")=='Edited by the teacher, not saved yet'
 assert d.get_by_label('Check and edit').input_value()==''      # nothing saved, and the box is not refilled
 answers[:]=[False,True]
 d.get_by_role('button',name='Complete lesson & draft parent note').click()   # … "remove it?" yes
 w=p.evaluate("lessons.find(l=>l.id==='t1').workflow")
 assert not answers and (w['draft'],w['state'])==('','pending'),w
 p.remove_listener('dialog',answer)
 d.get_by_role('button',name='Close',exact=True).click()
 p.evaluate("()=>lessons.push({id:'t3',sid:'b',date:'2026-12-04',time:'11:00',status:'unpaid',amt:0,dur:1,workbooks:[],books:[],schoolHW:[],bract:[]})")
 p.evaluate("openFlowLesson(lessons.find(l=>l.id==='t3'))");d=p.locator('dialog.flow-dialog').last
 assert d.get_by_label('Topic of this lesson').input_value()=='Animals'
 d.get_by_role('button',name='Save as draft').click();d.get_by_role('button',name='Close',exact=True).click()
 assert p.evaluate("lessons.find(l=>l.id==='t3').workflowPlan.topicAuto")==True
 p.evaluate("()=>{curriculum.find(c=>c.id==='w').topic='Zoo'}")
 p.evaluate("openFlowLesson(lessons.find(l=>l.id==='t3'))");d=p.locator('dialog.flow-dialog').last
 assert d.get_by_label('Topic of this lesson').input_value()=='Zoo'   # still the curriculum's topic, not the teacher's
 d.get_by_role('button',name='Complete without parent note').click()
 assert 'Tick at least one thing' in d.locator('.flow-status').inner_text() and not p.evaluate("!!lessons.find(l=>l.id==='t3').workflow")
 d.get_by_label('Topic of this lesson').fill('Typed by the teacher')
 d.get_by_role('button',name='Save as draft').click();d.get_by_role('button',name='Close',exact=True).click()
 assert p.evaluate("'topicAuto' in lessons.find(l=>l.id==='t3').workflowPlan")==False
 p.evaluate("()=>{curriculum.find(c=>c.id==='w').topic='Animals'}")
 p.evaluate("openFlowLesson(lessons.find(l=>l.id==='t3'))");d=p.locator('dialog.flow-dialog').last
 assert d.get_by_label('Topic of this lesson').input_value()=='Typed by the teacher'   # a draft without the mark (also every older draft) keeps its topic
 d.get_by_role('button',name='Complete without parent note').click()
 assert p.evaluate("lessons.find(l=>l.id==='t3').workflow.topic")=='Typed by the teacher'
 d.get_by_role('button',name='Close',exact=True).click()
 p.evaluate("""()=>{lessons.push({id:'t4',sid:'a',date:'2026-12-03',time:'12:00',status:'unpaid',amt:0,dur:1,workbooks:[],books:[],schoolHW:[],bract:[],flowPlanOnly:true,
   workflowPlan:{week:'w',topic:'',activities:[],homework:[]}});}""")
 t=p.evaluate("flowTimeStats('a','2026-12-03','2026-12-03')");assert (t['held'],t['open'])==(1,1),t   # s1 held, the draft-only slot not recorded
 p.evaluate("()=>{openLessonModal('t4');addShwRow('Academy worksheet');saveLesson();}")
 t=p.evaluate("flowTimeStats('a','2026-12-03','2026-12-03')")
 assert (t['held'],t['open'])==(2,0) and not p.evaluate("!!lessons.find(l=>l.id==='t4').flowPlanOnly"),t   # school homework typed in the lesson editor is a record
 p.evaluate("""()=>{for(const id of ['s1','t1','t2','t3','t4'])lessons.splice(lessons.findIndex(l=>l.id===id),1);
   for(const id of ['old','now']){const i=curriculum.findIndex(c=>c.id===id);if(i>=0)curriculum.splice(i,1);}
   document.getElementById('curr-yf').value='';renderCurriculum();showPage('sessions');saveKey('lessons');saveKey('curriculum');}""")
 print('PASS review: school homework held (also from the lesson editor), auto topic not a lesson (also from a draft), edited or emptied note kept, one copy in a draft, this week in Weekly print',flush=True)
 # v214: minutes by area (a plan until ticked, defaults by student and weekday, past records untouched) and homework times.
 hwname='Vocabulary Practice · 10 words'
 p.evaluate("""()=>{students.push({id:'tm',name:'Time fixture',sched:'Tue 4:00pm',dur:1,rate:0,extraSlots:[{sched:'Thu 4:00pm',dur:1,rate:0}],learningProfile:{homework:[{kind:'Vocabulary Practice',amount:'10 words'}]}});
  for(const [id,date] of [['m1','2026-12-01'],['m2','2026-12-03'],['m0','2026-11-24']])lessons.push({id,sid:'tm',date,time:'16:00',status:'unpaid',amt:0,dur:1,workbooks:[],books:[],schoolHW:[],bract:[]});}""")
 def opened(id):p.evaluate("id=>openFlowLesson(lessons.find(l=>l.id===id))",id);return p.locator('dialog.flow-dialog').last
 mins=lambda d,area:d.locator(f'input[aria-label="{area} · min"]')
 d=opened('m1')
 assert not re.search('[가-힣]',d.inner_text()),'Korean text in the English lesson record'
 assert 'No times yet' in d.locator('.flow-sec .flow-tag').last.inner_text() and mins(d,'Play-based Learning').count()==1 and mins(d,'Break').count()==0
 for _ in range(3):d.get_by_role('button',name='More · Reading · min').click()
 mins(d,'Workbook').fill('20')
 assert mins(d,'Reading').input_value()=='15' and 'Total: 35 / 60 min' in d.inner_text() and '25 min not placed' in d.inner_text()
 d.locator('.flow-check',has_text=hwname).locator('input').check()
 for _ in range(5):d.get_by_role('button',name='More · Times a week · '+hwname).click()
 d.get_by_role('button',name='More · Minutes each time · '+hwname).click()
 assert 'Estimated: 25 min a week · about 4 min a day' in d.inner_text()
 d.get_by_label('Put the estimated times in the parent note').check()
 d.get_by_label('Topic of this lesson').fill('Winter words')
 d.get_by_role('button',name='Complete lesson & draft parent note').click()
 text=d.get_by_label('Check and edit').input_value()
 assert hwname+' — 주 5회, 1회 약 5분' in text and '주 약 25분' in text and '예상 시간' in text,text
 rec=p.evaluate("lessons.find(l=>l.id==='m1').workflow")
 assert rec['time']['checked'] is False and rec['time']['alloc']=={'reading':15,'workbook':20} and rec['hwPlan'][hwname]['perWeek']==5 and rec['hwPlan'][hwname]['mins']==5,rec
 assert p.evaluate("flowTimeStats('tm','2026-11-24','2026-12-06').timed")==0      # a plan is not the lesson's time
 d.get_by_label('These times are how the lesson went').check()
 assert 'Checked by you' in d.inner_text()
 d.get_by_role('button',name='Complete lesson & draft parent note').click()      # "new note?" is dismissed: the note stays
 rec=p.evaluate("lessons.find(l=>l.id==='m1').workflow.time")
 assert rec['checked'] is True and rec['unknown']==25 and rec['dur']==60,rec
 d.get_by_text('Defaults and areas').click()
 d.get_by_role('button',name='Add a break').click();mins(d,'Break').fill('5')      # a break of this lesson only: not part of a default
 d.get_by_role('button',name='Save as student default').click()
 d.get_by_role('button',name='More · Reading · min').click()
 d.get_by_role('button',name='Save as default for Tuesday lessons').click()
 d.get_by_role('button',name="Save as this student's usual homework times").click()
 plan=p.evaluate("students.find(s=>s.id==='tm').timePlan")
 assert plan['all']=={'reading':15,'workbook':20} and plan['slots']=={'tue':{'reading':20,'workbook':20}} and plan['hw'][hwname]['perWeek']==5,plan
 assert p.evaluate("lessons.find(l=>l.id==='m1').workflow.time.alloc.reading")==15   # the recorded lesson keeps its own times
 d.get_by_role('button',name='Close',exact=True).click()
 d=opened('m2')                                                                    # Thursday: the student's default, as a plan
 assert mins(d,'Reading').input_value()=='15' and mins(d,'Workbook').input_value()=='20' and mins(d,'Break').count()==0
 assert "this student's default" in d.inner_text() and not d.get_by_label('These times are how the lesson went').is_checked()
 mins(d,'Speaking').fill('60');assert '35 min over the lesson length' in d.inner_text()
 mins(d,'Speaking').fill('0')
 d.locator(f'select[aria-label="{hwname}"]').select_option('done')
 for _ in range(2):d.get_by_role('button',name='More · Time they said it took (min) · '+hwname).click()
 d.locator(f'select[aria-label="Who said it · {hwname}"]').select_option('parent')
 d.locator('.flow-check',has_text=hwname).locator('input').check()
 assert d.locator(f'input[aria-label="Times a week · {hwname}"]').input_value()=='5'   # the usual homework times come back
 d.get_by_role('button',name='Complete without parent note').click()
 assert p.evaluate("lessons.find(l=>l.id==='m2').workflow.time.checked") is False
 d.get_by_role('button',name='Close',exact=True).click()
 hw=p.evaluate("flowHomework('tm').find(h=>h.lid==='m1')")
 assert hw['status']=='done' and hw['reported']=={'mins':10,'by':'parent'} and hw['plan']['perWeek']==5,hw
 t=p.evaluate("flowTimeStats('tm','2026-11-24','2026-12-06')")
 assert (t['held'],t['timed'],t['areas'],t['unknownMin'])==(2,1,{'reading':15,'workbook':20},25),t
 p.evaluate("()=>{lessons.find(l=>l.id==='m1').dur=1.5}")                     # the length is changed later in the lesson editor
 t=p.evaluate("flowTimeStats('tm','2026-11-24','2026-12-06')")
 assert (t['heldH'],t['areas'],t['unknownMin'])==(2.5,{'reading':15,'workbook':20},55),t   # 90 − 35: the added half hour is unknown, not lost
 p.evaluate("()=>{lessons.find(l=>l.id==='m1').dur=1}")
 st=p.evaluate("flowHwStats(flowHomework('tm'))")
 assert (st['estMin'],st['estN'],st['repMin'],st['repN'])==(50,2,10,1),st      # estimate and reported time stay apart
 d=opened('m0')                                                                    # Tuesday: that weekday's own default
 assert mins(d,'Reading').input_value()=='20'
 d.get_by_text('Defaults and areas').click()
 assert d.get_by_label('Play-based Learning',exact=True).is_disabled()
 d.get_by_label('Listening',exact=True).uncheck();d.get_by_role('button',name='Save the areas for this student').click()
 assert mins(d,'Listening').count()==0 and mins(d,'Play-based Learning').count()==1
 d.get_by_role('button',name='Add a break').click();assert mins(d,'Break').count()==1
 mins(d,'Break').fill('5');d.get_by_role('button',name='Reset to default').click()
 assert mins(d,'Break').input_value()=='5' and mins(d,'Reading').input_value()=='20'   # this lesson's break stays when the default is loaded
 d.locator('.flow-check',has_text=hwname).locator('input').check()
 pw=d.locator(f'input[aria-label="Times a week · {hwname}"]');me=d.locator(f'input[aria-label="Minutes each time · {hwname}"]')
 assert (pw.input_value(),me.input_value())==('5','5')
 me.fill('300');d.get_by_role('button',name='More · Minutes each time · '+hwname).click()
 assert me.input_value()=='300'                                                    # the box stops where the saved value stops
 me.fill('450');me.dispatch_event('change');assert me.input_value()=='300'
 pw.fill('0');me.fill('0')                                                         # times cleared by the teacher …
 accept=lambda x:x.accept()
 p.on('dialog',accept);d.get_by_role('button',name='Next week ›').click();p.remove_listener('dialog',accept)
 assert '— Animals' in d.locator('.flow-week-now').inner_text()
 d.locator('.flow-check',has_text=hwname).locator('input').check()
 assert (pw.input_value(),me.input_value())==('0','0')                             # … stay cleared when the list is rebuilt
 d.get_by_role('button',name='Close',exact=True).click()
 p.evaluate("""()=>{for(const id of ['m0','m1','m2'])lessons.splice(lessons.findIndex(l=>l.id===id),1);students.splice(students.findIndex(s=>s.id==='tm'),1);saveKey('lessons');saveKey('students');}""")
 print('PASS time by area: plan until ticked, defaults by student and weekday, past record kept; homework times, note and reported time',flush=True)
 # v215: method tags filled in from the curriculum (changed only when wrong), English at home (empty is not zero), 0–3 on the goal.
 p.evaluate("""()=>{students.push({id:'tg',name:'Tag fixture',sched:'Tue 4:00pm',dur:1,rate:0,startDate:'2026-11-03',lv:{speaking:{l:'A'}}});
  for(const [id,date] of [['g1','2026-12-01'],['g2','2026-12-02'],['g3','2026-12-03']])lessons.push({id,sid:'tg',date,time:'16:00',status:'unpaid',amt:0,dur:1,workbooks:[],books:[],schoolHW:[],bract:[]});}""")
 d=opened('g1')
 tags=d.locator('details',has_text='Teaching methods and skills (optional)')
 tags.locator('summary').click();tags.get_by_text('Tick what you did first.').wait_for()
 d.locator('.flow-check',has_text='Skipped game').locator('input').check()
 row=tags.locator('.flow-tagrow',has_text='Skipped game')
 assert 'Game-based Learning' in row.inner_text() and 'Play-based Learning' in row.inner_text() and 'Filled in' in row.inner_text(),row.inner_text()
 row.get_by_role('button',name='Change the tags · Skipped game').click()
 assert tags.get_by_label('Game-based Learning',exact=True).is_checked() and not tags.get_by_label('Role-play',exact=True).is_checked()
 tags.get_by_label('Play-based Learning',exact=True).uncheck();tags.get_by_label('Role-play',exact=True).check()
 tags.locator('select[aria-label="Language used · Skipped game"]').select_option('en')
 tags.get_by_role('button',name='Use these tags').click()
 row=tags.locator('.flow-tagrow',has_text='Skipped game')
 assert 'Role-play' in row.inner_text() and 'Set by you' in row.inner_text() and 'Play-based' not in row.inner_text() and 'Mostly English' in row.inner_text(),row.inner_text()
 home=d.locator('details',has_text='English at home since the last lesson (optional)')
 assert not home.evaluate('e=>e.open');home.locator('summary').click()
 home.locator('input[aria-label="Books read alone"]').fill('3');home.locator('input[aria-label="Days they read"]').fill('0')
 home.locator('select[aria-label="Who told you"]').select_option('parent')
 rub=d.locator('details',has_text="Performance on today's goal — 0 to 3 (optional)")
 rub.locator('summary').click()
 assert rub.locator('select[aria-label="0 to 3 · Speaking"]').input_value()==''        # nothing is scored until the teacher picks it
 rub.locator('select[aria-label="0 to 3 · Speaking"]').select_option('2');rub.locator('select[aria-label="0 to 3 · Vocabulary"]').select_option('0')
 rub.get_by_label('Corrected themselves',exact=True).check()
 assert not re.search('[가-힣]',d.inner_text()),'Korean text in the English lesson record'
 d.get_by_label('Topic of this lesson').fill('Zoo day')
 d.get_by_role('button',name='Complete lesson & draft parent note').click()
 text=d.get_by_label('Check and edit').input_value()
 assert not re.search('역할극|게임 기반|Role-play|Game-based|혼자 읽은|Books read|스스로 고침|Corrected|도움이 조금|With a little help',text),text   # none of it reaches the parent
 rec=p.evaluate("lessons.find(l=>l.id==='g1').workflow")
 act=[a for a in rec['actual'] if a['text']=='Skipped game'][0]
 assert act['tags']=={'methods':['roleplay','game'],'skills':[],'lang':'en'},act
 assert rec['home']=={'readAlone':3,'readDays':0,'by':'parent'} and rec['rubric']=={'scores':{'speaking':2,'vocabulary':0},'noticed':['selfCorrect']},rec
 d.get_by_role('button',name='Close',exact=True).click()
 d=opened('g2')                                                                    # the next lesson: the same activity follows what was set
 d.locator('.flow-check',has_text='Skipped game').locator('input').check()
 d.locator('.flow-check',has_text='Ask a question').locator('input').check()
 tags=d.locator('details',has_text='Teaching methods and skills (optional)');tags.locator('summary').click()
 row=tags.locator('.flow-tagrow',has_text='Skipped game')
 row.wait_for()
 assert 'Role-play' in row.inner_text() and 'As you set for this activity before' in row.inner_text(),row.inner_text()
 d.get_by_role('button',name='Complete without parent note').click()
 rec=p.evaluate("lessons.find(l=>l.id==='g2').workflow")
 assert all('tags' not in a for a in rec['actual']) and rec['home'] is None and rec['rubric'] is None,rec     # nothing is stored that the teacher did not set
 d.get_by_role('button',name='Close',exact=True).click()
 d=opened('g3')                                                                    # the box is open: Check all / Uncheck all rebuild the rows
 tags=d.locator('details',has_text='Teaching methods and skills (optional)');tags.locator('summary').click();tags.get_by_text('Tick what you did first.').wait_for()
 d.get_by_role('button',name='Check all',exact=True).click();assert tags.locator('.flow-tagrow').count()==3
 d.get_by_role('button',name='Uncheck all').click();assert tags.locator('.flow-tagrow').count()==0 and 'Tick what you did first.' in tags.inner_text()
 d.locator('.flow-check',has_text='Skipped game').locator('input').check()
 row=tags.locator('.flow-tagrow',has_text='Skipped game');assert 'As you set for this activity before' in row.inner_text()
 row.get_by_role('button',name='Change the tags · Skipped game').click()          # every tag cleared: back to what the curriculum fills in
 for name in ['Role-play','Game-based Learning']:tags.get_by_label(name,exact=True).uncheck()
 tags.locator('select[aria-label="Language used · Skipped game"]').select_option('')
 assert 'Leave everything unticked' in tags.inner_text()
 tags.get_by_role('button',name='Use these tags').click()
 row=tags.locator('.flow-tagrow',has_text='Skipped game')
 assert 'Play-based Learning' in row.inner_text() and 'Filled in' in row.inner_text() and 'Role-play' not in row.inner_text() and 'As you set' not in row.inner_text(),row.inner_text()
 d.get_by_role('button',name='Complete without parent note').click()
 assert p.evaluate("lessons.find(l=>l.id==='g3').workflow.actual[0].tags")=={'methods':[],'skills':[],'lang':'','reset':True}
 d.get_by_role('button',name='Close',exact=True).click()
 d=opened('g3');tags=d.locator('details',has_text='Teaching methods and skills (optional)');tags.locator('.flow-tagrow').first.wait_for()   # open by itself: it holds a choice
 assert 'Filled in' in tags.locator('.flow-tagrow',has_text='Skipped game').inner_text()
 d.get_by_role('button',name='Close',exact=True).click()
 st=p.evaluate("flowTagStats(lessons.filter(l=>l.sid==='tg'&&l.workflow),lessons)")
 assert (st['lessons'],st['acts'],st['byTeacher'])==(3,4,2) and st['methods']['roleplay']=={'acts':2,'lessons':2} and st['methods']['play']=={'acts':1,'lessons':1} and st['lang']=={'en':2,'mixed':0,'ko':0,'none':2},st
 hs=p.evaluate("flowHomeStats(lessons.filter(l=>l.sid==='tg'))")
 assert (hs['lessons'],hs['told'],hs['sum']['readAlone'],hs['sum']['readDays'],hs['n']['readDays'])==(3,1,3,0,1) and 'listenMin' not in hs['n'] and hs['by']['parent']==1,hs
 rs=p.evaluate("flowRubricStats(lessons.filter(l=>l.sid==='tg'))")
 assert (rs['lessons'],rs['rated'])==(3,1) and rs['areas']['speaking']['latest']==2 and rs['areas']['vocabulary']['counts']==[1,0,0,0] and 'grammar' not in rs['areas'],rs
 cards=p.evaluate("""()=>{const m=['2026-12'],el=document.createElement('div');document.body.append(el);const out={};
  for(const [k,h] of [['ov',rpOverviewCard('tg',m)],['me',rpMethodsCard('tg',m)],['ho',rpHomeCard('tg',m,rpLearningTotals('tg',m).hw)],['ru',rpRubricCard('tg',m)],['all',rpMethodsCard('',m)]]){el.innerHTML=h;out[k]=el.innerText;}
  el.remove();return out;}""")
 assert not re.search('[가-힣]',''.join(cards.values())),'Korean text in the English report cards'
 assert 'Lessons held' in cards['ov'] and 'Learning since 2026-11-03' in cards['ov'] and 'Speaking A' in cards['ov'],cards['ov']
 assert 'Role-play' in cards['me'] and '2 activities · 2 lessons' in cards['me'] and 'never in minutes' in cards['me'] and 'Role-play' in cards['all'],cards['me']
 assert 'Books read alone' in cards['ho'] and 'Days they read' in cards['ho'] and 'Listening to English' not in cards['ho'] and '1 of 3 lessons' in cards['ho'] and 'not added up' in cards['ho'],cards['ho']
 assert 'Speaking' in cards['ru'] and '2 · With a little help' in cards['ru'] and 'Grammar' not in cards['ru'] and 'never counted as 0' in cards['ru'] and '0 · 0 · 1 · 0' in cards['ru'],cards['ru']   # the spread shows on a phone too
 assert p.evaluate("rpOverviewCard('',['2026-12'])+rpHomeCard('',['2026-12'],{})+rpRubricCard('',['2026-12'])+rpOverviewCard('deleted-elsewhere',['2026-12'])")==''   # per student; a student who is gone gives no card
 d=opened('g1')                                                                    # reopened: what was set is still there
 home=d.locator('details',has_text='English at home since the last lesson (optional)')
 assert home.evaluate('e=>e.open') and home.locator('input[aria-label="Books read alone"]').input_value()=='3' and home.locator('input[aria-label="Days they read"]').input_value()=='0' and home.locator('input[aria-label="Listening to English (min)"]').input_value()==''
 assert d.locator('select[aria-label="0 to 3 · Speaking"]').input_value()=='2' and d.locator('select[aria-label="0 to 3 · Grammar"]').input_value()==''
 tags=d.locator('details',has_text='Teaching methods and skills (optional)');assert tags.evaluate('e=>e.open')   # open by itself: the record holds tags the teacher set
 tags.locator('.flow-tagrow').first.wait_for()
 assert 'Set by you' in tags.locator('.flow-tagrow',has_text='Skipped game').inner_text()
 d.get_by_role('button',name='Close',exact=True).click()
 p.evaluate("""()=>{for(const id of ['g1','g2','g3'])lessons.splice(lessons.findIndex(l=>l.id===id),1);students.splice(students.findIndex(s=>s.id==='tg'),1);saveKey('lessons');saveKey('students');}""")
 print('PASS method tags filled in, changed and reused; home learning (empty is not zero); 0–3 on the goal; none of it in the parent note; report cards',flush=True)
 # v216: a week's words and patterns in Curriculum; results picked in the lesson record; review by lesson date; the report card.
 p.evaluate("openCurrModal('w')")
 m=p.locator('#mo-curr');assert not m.locator('#cm-more').evaluate('e=>e.open')
 # (the lesson list window is still open on top, so the editor's boxes are filled from the page rather than clicked)
 p.evaluate("""()=>{for(const [id,v] of [['cm-theme','Discovery'],['cm-vocab','float, sink , float.'],['cm-patterns','What do you think?\\nI think …, because …']])document.getElementById(id).value=v;saveCurr();}""")
 cur=p.evaluate("Object.fromEntries(curriculum.map(c=>[c.id,[c.theme||'',c.vocab||'',c.recur||'',c.patterns||'']]))")
 assert cur['w']==['Discovery','float, sink','','What do you think?\nI think …, because …'] and cur['xmas'][0]=='Discovery' and cur['rest'][0]=='Discovery',cur   # the theme is the month's
 p.evaluate("openCurrModal('xmas')")
 assert m.locator('#cm-more').evaluate('e=>e.open') and m.locator('#cm-theme').input_value()=='Discovery'
 p.evaluate("()=>{document.getElementById('cm-recur').value='float';saveCurr();}")
 p.evaluate("()=>{_currNowId='w';currNowRender();}")
 card=p.evaluate("document.getElementById('curr-now').textContent")
 assert 'Monthly theme' in card and 'Discovery' in card and 'float, sink' in card and 'What do you think?' in card,card
 p.evaluate("""()=>{_currNowId=null;students.push({id:'wd',name:'Word fixture',sched:'Tue 4:00pm, Thu 4:00pm',dur:1,rate:0,lv:{speaking:{l:'A'}}});
  for(const [id,date] of [['w1','2026-12-01'],['w2','2026-12-03'],['w3','2026-12-08']])lessons.push({id,sid:'wd',date,time:'16:00',status:'unpaid',amt:0,dur:1,workbooks:[],books:[],schoolHW:[],bract:[]});}""")
 def words(d):
  box=d.locator('details',has_text='Words and patterns — new and review (optional)');box.locator('summary').click();box.locator('.flow-sub').first.wait_for();return box
 res=lambda box,w:box.locator(f'select[aria-label="Result · {w}"]')
 d=opened('w1');box=words(d)
 assert 'Monthly theme: Discovery' in box.inner_text() and "This week's words" in box.inner_text() and 'Speaking patterns to recycle' in box.inner_text() and 'Due for review' not in box.inner_text()
 assert res(box,'float').input_value()==''                                         # nothing is a result until it is picked
 res(box,'float').select_option('own');res(box,'sink').select_option('intro');res(box,'What do you think?').select_option('help')
 box.get_by_label('Other words checked today · comma between').fill('boat');box.get_by_role('button',name='Add to the list').click()
 res(box,'boat').select_option('miss')
 assert res(box,'float').input_value()=='own'                                      # the list was rebuilt; what was picked stays
 assert not re.search('[가-힣]',d.inner_text()),'Korean text in the English lesson record'
 d.get_by_role('button',name='Complete lesson & draft parent note').click()
 text=d.get_by_label('Check and edit').input_value()
 assert not re.search('float|sink|boat|What do you think|기억',text),text            # word results do not go to the parent
 assert p.evaluate("lessons.find(l=>l.id==='w1').workflow.words")==[{'w':'float','r':'own'},{'w':'sink','r':'intro'},{'w':'What do you think?','r':'help','k':'pattern'},{'w':'boat','r':'miss'}]
 d.get_by_role('button',name='Close',exact=True).click()
 d=opened('w2');box=words(d)                                                       # two days later, the same week
 t=box.inner_text()
 assert 'last checked 2026-12-01 · Recalled on their own' in t and 'met in 1 lessons, not checked yet' in t and 'Due for review from earlier lessons' in t and 'last checked 2026-12-01 · Did not recall' in t,t
 res(box,'float').select_option('own');res(box,'boat').select_option('help')
 d.get_by_role('button',name='Complete without parent note').click()
 d.get_by_role('button',name='Close',exact=True).click()
 h=p.evaluate("Object.fromEntries([...flowWordHistory(lessons.filter(l=>l.sid==='wd'))].map(([k,r])=>[k,[r.met,r.checks.length,r.stage,r.next,r.misses,r.lastR]]))")
 assert h=={'w:float':[2,2,1,'2026-12-17',0,'own'],'w:sink':[1,0,0,'',0,''],'p:what do you think':[1,1,0,'',0,'help'],'w:boat':[2,2,0,'',1,'help']},h
 d=opened('w3');box=words(d)                                                       # the next week: its own list, and what is due
 t=box.inner_text()
 assert 'Words to meet again this week' in t and t.count('float')==1 and 'Due for review from earlier lessons' in t and 'sink' in t and 'boat' in t and 'What do you think?' in t,t
 assert p.evaluate("flowWordsDue(flowWordHistory(lessons.filter(l=>l.sid==='wd')),'2026-12-08').map(r=>r.w)")==['sink','What do you think?','boat']   # oldest first; float is not due before 12-17
 d.get_by_role('button',name='Close',exact=True).click()
 card=p.evaluate("()=>{const el=document.createElement('div');document.body.append(el);el.innerHTML=rpWordsCard('wd',['2026-12']);const t=el.innerText;el.remove();return t;}")
 assert 'Words met 3 · patterns met 1 · checked at least once 3 · recalled without help in a later lesson 1 · not recalled at the last check 0' in card and 'At the next lesson' in card and 'not recalled 1×' in card and 'not known' in card,card
 assert not re.search('[가-힣]',card) and p.evaluate("rpWordsCard('',['2026-12'])")==''
 # The card reads lessons up to the day in its heading: a record moved to a later date is not history yet. A word
 # introduced today has no date for its next review — "At the next lesson", never "From" with nothing after it.
 card=p.evaluate("""()=>{const day=td(),next=flowDayAdd(day,1),L=(id,date,w)=>({id,sid:'wd',date,time:'16:00',status:'unpaid',amt:0,dur:1,workflow:{state:'sent',words:[{w,r:w==='todayword'?'intro':'own'}]}});
  lessons.push(L('wt',day,'todayword'),L('wf',next,'laterword'));
  const el=document.createElement('div');document.body.append(el);el.innerHTML=rpWordsCard('wd',[next.slice(0,7)]);const t=el.innerText;el.remove();
  for(const id of ['wt','wf'])lessons.splice(lessons.findIndex(l=>l.id===id),1);return t;}""")
 assert 'todayword' in card and 'laterword' not in card,card
 assert 'At the next lesson' in card and not re.search(r'From\s*($|\n)',card),card
 # In the sheet, a week moved to another month takes that month's theme; it does not bring its own in. A month
 # with no other weeks keeps what its new weeks bring. (The sheet writes a cell with csWrite.)
 moved=p.evaluate("""()=>{const keep=JSON.stringify(curriculum);
  curriculum.unshift({id:'m1',year:2027,month:'MAR',week:1,topic:'Seeds',theme:'Spring'});
  curriculum.push({id:'m2',year:2027,month:'APR',week:2,topic:'Rain',theme:'Weather'},{id:'m3',year:2027,month:'MAY',week:1,topic:'Bugs',theme:'Outdoors'});
  const row=id=>curriculum.find(c=>c.id===id);
  csWrite(row('m1'),'month','APR');const a=[row('m1').theme,currMonthTheme(2027,'APR')];
  csWrite(row('m3'),'month','JUN');const b=[row('m3').theme,currMonthTheme(2027,'JUN')];
  curriculum.length=0;curriculum.push(...JSON.parse(keep));return [a,b];}""")
 assert moved==[['Weather','Weather'],['Outdoors','Outdoors']],moved
 # Three more ways a row meets a month. Writing the month it already has (a paste) changes nothing, also where
 # only that week holds the theme. A topic the plan moves to another month takes that month's theme. And when a
 # row is moved up or down and the dates stay in place, the theme stays with the date, like the week.
 moved=p.evaluate("""()=>{const keep=JSON.stringify(curriculum),row=id=>curriculum.find(c=>c.id===id),out={};
  for(const c of curriculum)delete c.theme;row('xmas').theme='Winter';
  csWrite(row('xmas'),'month','DEC');out.same=row('xmas').theme;
  for(const c of curriculum)c.theme='Winter';
  curriculum.unshift({id:'m4',year:2026,month:'OCT',week:1,topic:'Leaves',theme:'Harvest'});curriculum.push({id:'m5',year:2026,month:'NOV',week:4,topic:'Seeds',theme:'Autumn'});
  currApplyShifts([{ex:row('m4'),year:2026,month:'NOV',week:3}]);out.shift=[row('m4').theme,currMonthTheme(2026,'NOV')];
  renderCurriculum();const i=CS.vis.indexOf(row('m5'));CS.r=CS.ar=i;CS.c=CS.ac=0;csMoveRows(1);
  out.drag=[row('m5').month,row('m5').theme,row('w').month,row('w').theme,currMonthTheme(2026,'NOV'),currMonthTheme(2026,'DEC')];
  curriculum.length=0;curriculum.push(...JSON.parse(keep));save();renderCurriculum();return out;}""")
 assert moved=={'same':'Winter','shift':['Autumn','Autumn'],'drag':['DEC','Winter','NOV','Autumn','Autumn','Winter']},moved
 p.evaluate("""()=>{for(const id of ['w1','w2','w3'])lessons.splice(lessons.findIndex(l=>l.id===id),1);students.splice(students.findIndex(s=>s.id==='wd'),1);
  for(const c of curriculum)for(const k of ['theme','vocab','recur','patterns'])delete c[k];save();}""")
 print('PASS words and patterns: set on a curriculum week, results picked in the lesson, review by lesson date, not in the parent note; report card',flush=True)
 p.reload();record=p.evaluate("JSON.parse(cloudJson(lessons.find(l=>l.id==='am')))")
 assert record['workflow']['assignment']['hash'] and 'data:image' not in json.dumps(record)
 # A second isolated device consumes the app's actual remote-apply function with a synthetic document.
 pc=browser.new_context(viewport={'width':1360,'height':900},service_workers='block');pc.route('**/*',lambda r:r.continue_() if r.request.url.startswith(root) else r.abort())
 pc.add_init_script("for(const [k,v] of Object.entries("+json.dumps(seed)+"))localStorage.setItem('mc_'+k,JSON.stringify(v));localStorage.mc_onboarded='1'")
 q=pc.new_page();q.goto(root)
 q.evaluate("(r)=>applyRemoteRecord('lessons',r.id,{u:Math.max(r._u, ...lessons.map(x=>x._u||0))+1,j:JSON.stringify(r)})",record)
 assert q.evaluate("lessons.find(l=>l.id==='am').workflow.state")== 'sent'
 q.evaluate("(r)=>applyRemoteRecord('lessons',r.id,{u:1,j:JSON.stringify({...r,workflow:{state:'draft'}})})",record)
 assert q.evaluate("lessons.find(l=>l.id==='am').workflow.state")== 'sent'
 q.evaluate("openFlowLesson(lessons.find(l=>l.id==='am'))")
 q.locator('dialog.flow-dialog').get_by_role('button',name='Reprint the pages given').click()
 q.locator('dialog.flow-dialog .flow-status').filter(has_text='original weekly pack').wait_for()
 q.locator('dialog.flow-dialog').get_by_role('button',name='Close',exact=True).click()
 # Offline works with no server contact; snapshot and checkbox do not imply paper was physically printed.
 assert not record['workflow']['printed']
 assert q.evaluate("lessons.filter(l=>l.id==='am').length")==1
 print('PASS reload and synthetic remote record application on desktop',flush=True)
 # Export and restore in a synthetic offline account with no Firebase traffic.
 p.evaluate("localStorage.setItem('gcse_api_key','QA_TOKEN');localStorage.setItem('cd_ai_key','QA_AI_TOKEN')")
 with p.expect_download() as downloading:
  p.evaluate("exportBackup()")
 backup=Path(downloading.value.path()).read_bytes()
 payload=json.loads(backup)
 assert 'gcse_api_key' not in payload['data'] and 'cd_ai_key' not in payload['data']
 assert json.loads(payload['data']['mc_lessons'])[0]['workflow']['state']=='sent'
 p.evaluate("()=>{lessons.find(l=>l.id==='am').workflow={state:'draft',draft:'changed after export'};saveKey('lessons')}")
 assert p.evaluate("JSON.parse(localStorage.mc_lessons).find(l=>l.id==='am').workflow.draft")=='changed after export'
 p.on('dialog',lambda alert:alert.accept())
 # v217: the file is checked and shown first; nothing changes until the button in that window is pressed.
 assert payload['version']==2 and set(payload['manifest'])==set(payload['data'])
 p.locator('#backup-file-inp').set_input_files({'name':'fixture.json','mimeType':'application/json','buffer':backup})
 p.locator('#mo-restore.show').wait_for()
 assert p.evaluate("JSON.parse(localStorage.mc_lessons).find(l=>l.id==='am').workflow.draft")=='changed after export'
 with p.expect_navigation():
  p.locator('#rs-go').click()
 p.wait_for_function("typeof lessons!=='undefined'&&document.readyState==='complete'")
 assert p.evaluate("lessons.find(l=>l.id==='am').workflow.state")=='sent'
 assert p.evaluate("lessons.find(l=>l.id==='am').workflow.draft")==record['workflow']['draft']
 assert p.evaluate("localStorage.getItem('gcse_api_key')")=='QA_TOKEN'
 for kind,count in [('Raz-Kids Reading Log',1),('Book Report',2),('Book Show & Tell',1)]:
  with p.expect_popup() as op:p.evaluate("kind=>flowPrintExtra(kind)",kind)
  w=op.value;w.wait_for_load_state('domcontentloaded')
  pdf=fitz.open(stream=w.pdf(prefer_css_page_size=True),filetype='pdf')
  assert len(pdf)==count,(kind,len(pdf))
  if kind=='Raz-Kids Reading Log':assert w.locator('tbody tr').count()==6
  w.close()
 print('PASS backup round trip, credential exclusion and 1/2/1-page homework formats',flush=True)
 # Save the second of two identical-duration virtual slots first.
 p.evaluate("""()=>{students.push({id:'v',name:'Virtual',sched:'Sun 9:00am',dur:1,rate:30000,extraSlots:[{sched:'Sun 3:00pm',dur:1,rate:50000}]});openFlowLesson(getOccurrencesForDate('2026-12-06','v')[1]);}""")
 v=p.locator('dialog.flow-dialog').last
 v.get_by_label('Topic of this lesson').fill('Afternoon plan')
 v.get_by_role('button',name='Save as draft').click()
 assert p.evaluate("lessons.filter(l=>l.sid==='v' && l.workflowPlan && !l.workflow).length")==1
 assert p.evaluate("getOccurrencesForDate('2026-12-06','v').filter(l=>l.isVirtual).map(l=>l.slotSched)")==['Sun 9:00am']
 assert p.evaluate("getOccurrencesForDate('2026-12-06','v').reduce((sum,l)=>sum+l.amt,0)")==80000
 assert not p.evaluate("rpLessonsIn('v',['2026-12']).length")
 v.get_by_label('Parent note language').select_option('en')
 v.get_by_role('button',name='Complete lesson & draft parent note').click()
 assert p.evaluate("lessons.filter(l=>l.sid==='v' && l.workflow).length")==1
 assert 'Thank you!' in v.get_by_label('Check and edit').input_value() and p.evaluate("lessons.find(l=>l.sid==='v').workflow.noteLang")=='en'
 canonical=p.evaluate("lessons.find(l=>l.sid==='v').id")
 virtual=p.evaluate("slotIdentity('v','2026-12-06',{sched:'Sun 3:00pm',dur:1})")
 q.evaluate("""()=>students.push({id:'v',name:'Virtual',sched:'Sun 9:00am',dur:1,rate:30000,extraSlots:[{sched:'Sun 3:00pm',dur:1,rate:50000}]})""")
 q.evaluate("id=>{popSelects();openLessonModal(id)}",virtual)
 q.evaluate("saveLesson()")
 assert q.evaluate("lessons.find(l=>l.sid==='v').id")==canonical
 assert q.evaluate("getOccurrencesForDate('2026-12-06','v').reduce((sum,l)=>sum+l.amt,0)")==80000
 print('PASS same-duration virtual slots, plan-only save and repeated confirmation',flush=True)
 # Two scheduled records can share a clock time. Original duration distinguishes their slots even after a move.
 assert q.evaluate("""()=>{
  const s={id:'overlap',name:'Overlap fixture',sched:'Sun 3:00pm',dur:1,rate:30000,extraSlots:[{sched:'Sun 3:00pm',dur:2,rate:50000}]};
  students.push(s);
  const date='2026-12-06', day=()=>getOccurrencesForDate(date,s.id);
  const second=day().find(l=>l.dur===2),first=day().find(l=>l.dur===1);
  const original=materializeOccurrence(second);
  if(day().reduce((n,l)=>n+l.amt,0)!==80000||!day().find(l=>l.dur===1).isVirtual)return false;
  original.movedFrom=date;original.movedDur=original.dur;original.date='2026-12-07';original.dur=1;
  return day().length===1&&day()[0].id===first.id&&day()[0].amt===30000&&materializeById(second.id)===null;
 }""")
 print('PASS overlapping slots, moved and resized lesson, stale payment target',flush=True)
 v.get_by_role('button',name='Close',exact=True).click()
 # The lesson editor footer is a separate entry point from the note inbox.
 p.evaluate("""()=>{students.push({id:'entry',name:'Entry fixture',sched:'Sun 9:00am',dur:1,rate:30000});popSelects();openLessonModal(getOccurrencesForDate('2026-12-06','entry')[0].id);}""")
 footer=p.locator('#lm-flow-btn')
 footer.click()
 quick=p.locator('dialog.flow-dialog[open]').last
 assert quick.is_visible() and 'Entry fixture' in quick.locator('h2').inner_text()
 assert not p.evaluate("lessons.some(l=>l.sid==='entry')")
 quick.get_by_label('Topic of this lesson').fill('Review')
 quick.get_by_role('button',name='Complete without parent note').click()
 quick.get_by_role('button',name='Close',exact=True).click()
 p.locator('#mo-lesson button[onclick="saveLesson()"]').click()
 assert p.evaluate("lessons.filter(l=>l.sid==='entry').length")==1
 p.evaluate("openLessonModal(lessons.find(l=>l.sid==='entry').id)")
 footer.click()
 assert quick.is_visible()
 quick.get_by_role('button',name='Close',exact=True).click()
 p.evaluate("closeModal('mo-lesson');openLessonModal()")
 assert 'Save lesson' in footer.inner_text()
 p.locator('#lm-sid').select_option('entry')
 p.locator('#lm-date').fill('2026-12-08')
 footer.click()
 assert quick.is_visible() and '2026-12-08' in quick.locator('h2').inner_text()
 assert p.evaluate("lessons.filter(l=>l.sid==='entry' && l.date==='2026-12-08').length")==1
 print('PASS lesson editor button for recurring, saved, and new lessons',flush=True)
 p.evaluate("()=>document.querySelectorAll('dialog[open]').forEach(d=>d.close())")
 lv=p.evaluate("""async()=>{
   const keep=settings.ltBooks;settings.ltBooks={A:[],B:['Smell My Foot!'],C:[],D:[],E:[]};
   const checks=[{id:'a',date:'2026-11-20',book:'Smell My Foot!',words:100,errors:3},{id:'b',date:'2026-11-21',book:'Smell My Foot',words:100,errors:4}];
   for(let i=0;i<25;i++)checks.push({id:'x'+i,date:'2026-11-22',book:'Made-up Book '+i,words:100,errors:2});
   students.push({id:'books',name:'Book fixture',bookChecks:checks});
   showPage('leveltest');ltSetView('levels');
   lvmPopOpen(document.querySelector('[data-lvm=cell][data-sid=books][data-d=story]'));
   const pop=document.getElementById('lvm-pop'),ul=pop.querySelector('.lvm-bk ul');
   const rows=[...pop.querySelectorAll('.lvm-bk li')].filter(li=>/smell my foot/i.test(li.textContent)).length;
   const scrollable=ul.scrollHeight>ul.clientHeight;
   ul.scrollTop=40;ul.dispatchEvent(new Event('scroll'));await new Promise(r=>setTimeout(r,50));
   const inner=!!document.getElementById('lvm-pop');
   document.dispatchEvent(new Event('scroll'));await new Promise(r=>setTimeout(r,50));
   const page=!!document.getElementById('lvm-pop');
   settings.ltBooks=keep;return {rows,scrollable,inner,page};}""")
 assert lv=={'rows':1,'scrollable':True,'inner':True,'page':False},lv
 print('PASS level window: its book list scrolls without closing it; a title differing only by punctuation counts once',flush=True)
 browser.close()
server.shutdown()
