# Level test — what is entered is still there after the app is closed and opened again.
#
# v169 let a sample test run all seven skills and stored the reading test alone: the rest was held
# in memory and was gone with the app, and no check looked at that. This one does, for every way a
# child's work goes into the level test. Each case does the thing through the real page, CLOSES THE
# PAGE, opens the app again in the same browser profile and reads the result back:
#   a student's test of every skill · a reading test left part-way · questions left part-way ·
#   what was picked in a rating window and not saved · a sample test of every skill, and its
#   report · a sample of one skill · a sample moved to a student · a confirmed result · a book
#   check · a recording that could not be uploaded.
# A new way of putting a child's work in gets a case here before it ships.
#
# Run:  python .github/scripts/leveltest-keep-ui.py     (CHROMIUM_PATH = a Chromium to use, optional)
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from functools import partial
from threading import Thread
from pathlib import Path
import os,json,time
from playwright.sync_api import sync_playwright

class Quiet(SimpleHTTPRequestHandler):
 def log_message(self,*a):pass
seed={k:[] for k in ['students','lessons','homework','assessments','curriculum','books','booklib','todos','materials','income']}
seed.update(students=[dict(id='s1',name='Fixture A'),dict(id='s2',name='Fixture B')])
server=ThreadingHTTPServer(('127.0.0.1',0),partial(Quiet,directory=str(Path(__file__).resolve().parents[2])));Thread(target=server.serve_forever,daemon=True).start()
root=f'http://127.0.0.1:{server.server_port}/'
SKILLS=['grammar','listening','phonics','speaking','vocabulary','writing']
# One step on the student's screen. Returns what it did, None when the screen is closed.
STEP="""()=>{const s=document.getElementById('lt-screen');if(!s||s.hidden)return null;
 const q=x=>s.querySelector(x);
 for(const k of ['review','xdone','xtask'])if(q('[data-hold="'+k+'"]'))return 'hold:'+k;
 if(q('.lt-opt')){const n=q('#lt-next');if(n&&!n.disabled){n.click();return 'next';}
  const o=[...s.querySelectorAll('.lt-opt')],i=o.findIndex(x=>x.classList.contains('lt-sel'));o[(i+1)%o.length].click();return 'pick';}
 const b=q('.lt-tfoot .lt-primary')||q('.lt-tfoot .lt-btn');if(b){b.click();return 'btn';}
 return 'stuck:'+s.innerText.slice(0,160);}"""

with sync_playwright() as pw:
 browser=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH'),args=['--no-sandbox','--disable-gpu'])
 ctx=browser.new_context(viewport={'width':1100,'height':900},locale='en-US',service_workers='block')
 ctx.route('**/*',lambda r:r.continue_() if r.request.url.startswith(root) else r.abort())
 ctx.add_init_script("if(!localStorage.ltQA){const data="+json.dumps(seed)+";for(const [k,v] of Object.entries(data))localStorage.setItem('mc_'+k,JSON.stringify(v));localStorage.mc_onboarded='1';localStorage.ltQA='1';}")
 errors=[]
 def open_app():
  p=ctx.new_page();p.set_default_timeout(8000)
  p.on('pageerror',lambda e:errors.append(str(e)));p.on('dialog',lambda d:d.accept())
  p.goto(root);p.wait_for_function("typeof APP_VERSION==='string'&&document.getElementById('page-dashboard')")
  p.wait_for_timeout(300)
  return p
 p=open_app()
 def reopen():
  # the app is closed — the page goes, with everything it held in memory — and opened again
  global p
  p.close();p=open_app()
  return p
 def page_lt():
  if p.evaluate("curPage")!='leveltest':p.evaluate("showPage('leveltest')")
 def hold(kind):
  bb=p.locator(f'#lt-screen [data-hold="{kind}"]').first.bounding_box()
  p.mouse.move(bb['x']+bb['width']/2,bb['y']+bb['height']/2);p.mouse.down();p.wait_for_timeout(1400);p.mouse.up();p.wait_for_timeout(150)
 READ="(()=>{const a=ltInProgress('s1');return a?a.path.reduce((n,x)=>n+x.responses.length,0):-1;})()"
 def run_screen(answers=None,count="LTX.ans.length"):
  # goes on until the student's screen closes — or, with `answers`, stops with that many answers taken
  # (`count` reads how many: the example question at the start of a test is not one of them)
  n=0
  while True:
   if answers is not None and p.evaluate(count)>=answers:return
   st=p.evaluate(STEP)
   if st is None:break
   assert not st.startswith('stuck'),st
   if st.startswith('hold:'):hold(st[5:])
   n+=1;assert n<900,'the screen does not end'
  p.wait_for_timeout(150)
 def window(id):return p.evaluate(f"document.getElementById('{id}').classList.contains('show')")
 def rate_here(level,note):
  # the rating window of Speaking or Writing: a level, the four points, a note — and Save
  p.locator(f"#mo-lt-rate [onclick=\"ltPickRate('{level}')\"]").click()
  p.evaluate("()=>{if(ltHasRubric(LTR.dom))['content','sentence','accuracy','flow'].forEach((k,i)=>ltPickPoint(k,3+i%2));}")
  p.fill('#ltq-note',note);p.locator('#ltq-note').dispatch_event('input')
 def finish_run(stop_after=None):
  # the window between the skills, skill after skill, to the end of the list
  for _ in range(14):
   p.wait_for_timeout(250)
   assert window('mo-lt-all'),'the window between the skills is not there'
   nxt=p.evaluate("LTALL.next")
   if not nxt:break
   if stop_after and nxt==stop_after:return nxt
   p.click('#lta-go');p.wait_for_timeout(200)
   if p.evaluate("!document.getElementById('lt-screen').hidden"):run_screen()
   elif window('mo-lt-rate'):rate_here('B','note '+nxt);p.click('#ltq-save')
   else:raise AssertionError('nothing opened for '+nxt)
  else:raise AssertionError('the run does not end')
  p.locator('#mo-lt-all [onclick="ltAllEnd()"]').first.click()
 def rated(sid):return p.evaluate("sid=>{const s=ltStudent(sid);return s?LT_DOMAIN_IDS.filter(d=>ltLastRating(s,d)).sort():null;}",sid)

 # ── 1. a student's test of every skill, closed three times on the way ────────────────────────
 page_lt()
 p.click('#lt-list [data-lt="start"][data-sid="s1"]');p.click('#lts-go');p.wait_for_timeout(200)
 run_screen(answers=3,count=READ)                        # three reading questions answered
 assert p.evaluate(READ)==3
 reopen()                                                # closed in the middle of the reading test
 assert p.evaluate("curPage")=='leveltest' and window('mo-lt-all'),'the app did not come back to the test'
 assert p.evaluate(READ)==3,'reading answers lost'
 p.click('#lta-go');p.wait_for_timeout(200);run_screen()   # the rest of the reading test
 assert p.evaluate("!!ltLatest('s1')"),'reading has no result'
 p.wait_for_timeout(250);assert p.evaluate("LTALL.next")=='listening'
 p.click('#lta-go');p.wait_for_timeout(200);run_screen(answers=2)   # two listening questions answered
 reopen()                                                # closed in the middle of a skill
 assert window('mo-lt-all') and p.evaluate("LTALL.next")=='listening','the skill left part-way is not offered'
 p.click('#lta-go');p.wait_for_timeout(200)
 assert p.evaluate("LTX.ans.length")==2,'the answers of the skill are lost'
 run_screen()
 assert finish_run(stop_after='speaking')=='speaking'
 p.click('#lta-go');p.wait_for_timeout(200);assert window('mo-lt-rate')
 rate_here('C','picked and not saved')
 reopen()                                                # closed with a rating window open, nothing saved
 assert not p.evaluate("!!ltLastRating(ltStudent('s1'),'speaking')"),'a rating was stored without Save'
 p.evaluate("ltOpenRate('s1','speaking')")
 assert p.evaluate("LTR.level")=='C' and p.input_value('#ltq-note')=='picked and not saved','what was picked in the rating window is lost'
 p.click('#ltq-save');p.wait_for_timeout(200)
 p.evaluate("ltAllOpen('s1')");finish_run()
 reopen();page_lt()
 assert rated('s1')==SKILLS,rated('s1')
 assert p.evaluate("ltRatings(ltStudent('s1'),'speaking').pop().level")=='C'
 assert p.evaluate("ltLatest('s1').status")=='done'
 print('ok  student: every skill, through three closings',flush=True)

 # ── 2. the result confirmed, and a book check ───────────────────────────────────────────────────
 p.click('#lt-list [data-lt="review"]');p.fill('#ltr-note','steady reader');p.locator('#mo-lt-review [onclick="ltSaveReview()"]').click()
 p.click('#lt-list [data-lt="hist"][data-sid="s1"]');p.click('#lt-list [data-lt="book"][data-sid="s1"]')
 p.fill('#ltb-book','A Test Book');p.fill('#ltb-words','100');p.fill('#ltb-errors','4');p.click('#ltb-save')
 reopen();page_lt()
 got=p.evaluate("(()=>{const a=ltLatest('s1'),s=ltStudent('s1');return {fin:a.teacher&&a.teacher.finalLevel,note:a.teacher&&a.teacher.note,group:s.group,books:(s.bookChecks||[]).map(c=>c.book+' '+c.errors)};})()")
 assert got['fin'] and got['fin']==got['group'] and got['note']=='steady reader' and got['books']==['A Test Book 4'],got
 print('ok  confirmed result and book check',flush=True)

 # ── 3. a sample test of every skill ───────────────────────────────────────────────────────────
 p.click('button[onclick="ltOpenTrial()"]');p.fill('#lts-guest','Mina');p.click('#lts-go');p.wait_for_timeout(200)
 run_screen();finish_run()
 mina=p.evaluate("ltTrials().find(a=>a.guest==='Mina').studentId")
 reopen();page_lt()
 assert rated(mina)==SKILLS,('a sample lost its skills',rated(mina))
 assert all(x in p.locator('.lt-trial').inner_text() for x in ['Mina','Listening','Writing'])
 with p.expect_popup() as pop:p.click('.lt-trial [data-lt="report"]')
 rp=pop.value;rp.wait_for_selector('#rp-parent .rp-area')
 assert rp.locator('#rp-parent .rp-area').count()==7,'parents: not every skill is in the report'
 assert rp.locator('#rp-teacher .rg-row .rg-name').count()==7,'teacher: not every skill is in the report'
 assert rp.locator('#rv-warn').count()==0
 rp.close()
 assert p.evaluate("ltCsv('ratings').split('\\r\\n').filter(l=>l.startsWith('Mina,')).length")==6
 print('ok  sample: every skill, the report and the CSV',flush=True)

 # ── 4. a sample of one skill: left part-way, finished, then its reading test ──────────────────
 p.click('button[onclick="ltOpenTrial()"]');p.fill('#lts-guest','Jun')
 p.locator("#lts-what [onclick=\"ltSetStartWhat('listening')\"]").click();p.click('#lts-go');p.wait_for_timeout(200)
 run_screen(answers=2)
 jun=p.evaluate("ltTrials().find(a=>a.guest==='Jun').studentId")
 reopen()                                                # closed in the middle of the one skill
 assert window('mo-lt-all') and p.evaluate("LTALL.next")=='listening','a sample of one skill, left part-way, is not offered'
 p.click('#lta-go');p.wait_for_timeout(200);assert p.evaluate("LTX.ans.length")==2
 run_screen();p.wait_for_timeout(250)
 p.locator('#mo-lt-all [onclick="ltAllEnd()"]').first.click()
 reopen();page_lt()
 assert rated(jun)==['listening'],('a sample of one skill kept nothing',rated(jun))
 assert p.evaluate("sid=>ltOf(sid).map(a=>a.status)",jun)==['skills']
 assert 'One skill only' in p.locator('.lt-trial').inner_text()
 # the run through every skill can begin its reading test; that test takes the record's place
 p.locator(f'.lt-trial [data-lt="all"][data-sid="{jun}"]').click();p.wait_for_timeout(200)
 assert p.evaluate("LTALL.next")=='reading';p.click('#lta-go');p.wait_for_timeout(200);run_screen();p.wait_for_timeout(250)
 p.locator('#mo-lt-all [onclick="ltAllEnd()"]').first.click()
 reopen();page_lt()
 got=p.evaluate("sid=>({recs:ltOf(sid).map(a=>a.status+':'+(a.guest||'')),name:ltStudent(sid).name})",jun)
 assert got=={'recs':['done:Jun'],'name':'Jun'} and rated(jun)==['listening'],(got,rated(jun))
 print('ok  sample of one skill: kept, continued, and its reading test',flush=True)

 # ── 5. a sample moved to a student ────────────────────────────────────────────────────────────
 p.locator(f'.lt-trial [data-lt="move"]').last.click()     # Mina is the older sample: the lower row
 assert 'Mina' in p.locator('#ltm-what').inner_text()
 p.select_option('#ltm-student','s2');p.locator('#mo-lt-move .btn-p').click()
 reopen();page_lt()
 assert rated('s2')==SKILLS and p.evaluate("ltOf('s2').length")==1 and p.evaluate("sid=>ltStudent(sid)",mina) is None
 print('ok  sample moved to a student, with its levels',flush=True)

 # ── 6. a recording that could not be uploaded ──────────────────────────────────────────────────
 FAKE="syncUser={uid:'qa'};"
 p.evaluate("async()=>{"+FAKE+"window.__uploadAsset=()=>Promise.reject(new Error('offline'));"
  "const ok=await ltMediaAdd('s1','speaking',new Blob([new Uint8Array(2048)],{type:'audio/webm'}),{dur:3});syncUser=null;return ok;}")
 assert p.evaluate("LTM.pending.length")==1 and p.evaluate("LTM.pending[0].kept")==True
 # and one added while the device is not signed in
 p.evaluate("ltMediaAdd('s1','speaking',new Blob([new Uint8Array(1024)],{type:'audio/webm'}),{dur:5})")
 p.wait_for_function("LTM.pending.length===2&&LTM.pending.every(x=>x.kept)")
 reopen();page_lt()
 p.wait_for_function("LTM.pending.length===2")
 assert not p.locator('#lt-waiting').is_hidden() and 'Fixture A' in p.locator('#lt-waiting').inner_text(),'the page does not say a file is waiting'
 p.evaluate(FAKE+"window.__uploadAsset=async()=>'https://files.invalid/qa.webm';window.__deleteAsset=()=>{};renderLevelTest();")
 p.locator('#lt-waiting [onclick="ltPendRetryAll()"]').click()
 p.wait_for_function("LTM.pending.length===0&&!LTM.busy")
 p.evaluate("syncUser=null")
 reopen();page_lt();p.wait_for_timeout(400)
 got=p.evaluate("({n:LTM.pending.length,media:(ltStudent('s1').media||[]).map(m=>m.dom+':'+m.kind+':'+(m.dur||0))})")
 assert got['n']==0 and sorted(got['media'])==['speaking:audio:3','speaking:audio:5'],got
 assert p.locator('#lt-waiting').is_hidden()
 print('ok  a recording that could not be uploaded waits on the device',flush=True)

 assert not errors,errors
 browser.close()
print('level test: everything entered was still there after the app was closed and opened again')
