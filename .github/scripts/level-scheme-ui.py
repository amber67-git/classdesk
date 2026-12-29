# A–F levels, the vocabulary bank (v226) and the curriculum's six columns (v227). Synthetic students and words only, an isolated browser, no network.
# Run: CHROMIUM_PATH=… python .github/scripts/level-scheme-ui.py [directory to serve] [directory for screenshots]
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from functools import partial
from threading import Thread
from pathlib import Path
from datetime import datetime,timezone
import os,sys,json,traceback
from playwright.sync_api import sync_playwright

ROOT=sys.argv[1] if len(sys.argv)>1 else str(Path(__file__).resolve().parents[2])
SHOTS=sys.argv[2] if len(sys.argv)>2 else None
NOW=datetime(2026,12,29,3,0,0,tzinfo=timezone.utc)       # noon in Seoul
IMG='data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/REsAAAAASUVORK5CYII='
SEED=dict(
 students=[
  dict(id='s1',name='Fixture One',k='가상 하나',sched='Mon 16:00',dur=1,rate=30000,group='B',lv=dict(reading=dict(l='C.2',was='B')),lvLog=[dict(skill='reading',**{'from':'B'},to='C.2',at='2026-11-01T00:00:00.000Z')]),
  dict(id='s2',name='Fixture Two',k='가상 둘',sched='Tue 17:00',dur=1,rate=30000,group='E'),
  dict(id='s3',name='Fixture Three',k='가상 셋',sched='Wed 15:00',dur=1,rate=30000),
  dict(id='s4',name='Fixture Four',k='가상 넷',sched='Thu 15:00',dur=1,rate=30000,group='C',archived=True),
 ],
 lessons=[dict(id='l1',sid='s1',date='2026-12-21',time='16:00',status='paid',amt=30000,dur=1,notes='',workbooks=[],books=[],schoolHW=[],bract=[],
               workflow=dict(words=[dict(w='Wolf',r='recog'),dict(w='moon',r='own')]))],
 homework=[],assessments=[dict(id='a1',sid='s1',date='2026-11-01',startLevel='B',result=dict(level='B'),teacher=dict(finalLevel='B'))],
 curriculum=[dict(id='w1',year=2026,month='DEC',week='5',topic='Synthetic Week',sAB='Ask a question',sC='Explain an answer')],
 settings=dict(lang='en',hourlyRate=30000))
def pg(id,level,skill,purpose):return dict(id=id,title=id,level=level,skill=skill,purpose=purpose,image=IMG)
SIX=dict(format='ClassDesk weekly pack 1',levelScheme='af-v1',version='1',topic='Synthetic A–F',words=dict(A=[],B=[],C=['cave'],D=[],E=[],F=['habitat']),
         pages=[pg(L+'-'+k,L,'vocabulary',k) for L in 'ABCDEF' for k in ('study','homework')])
OLD=dict(format='ClassDesk weekly pack 1',version='1',topic='Synthetic older',words=dict(AB=[],C=[],DE=[]),pages=[pg(g+'-'+k,g,'vocabulary',k) for g in ('AB','C','DE') for k in ('study','homework')])

class Quiet(SimpleHTTPRequestHandler):
 def log_message(self,*a):pass
server=ThreadingHTTPServer(('127.0.0.1',0),partial(Quiet,directory=ROOT))
Thread(target=server.serve_forever,daemon=True).start();root=f'http://127.0.0.1:{server.server_port}/'
# every student without the A–F record and the sync stamps: what must stay exactly as it was
REST="()=>JSON.parse(localStorage.mc_students).map(s=>{const c={...s};delete c.af;delete c._u;delete c._a;return c;})"
AF="()=>Object.fromEntries(JSON.parse(localStorage.mc_students).map(s=>[s.id,s.af?Object.fromEntries(Object.entries(s.af.lv).map(([k,v])=>[k,v.l])):null]))"
REFUSE="k=>{const real=Storage.prototype.setItem;Storage.prototype.setItem=function(key,v){if(String(key)===k){const e=new Error('synthetic: storage refuses');e.name='QuotaExceededError';throw e;}return real.call(this,key,v);};window.__real=real;}"
ALLOW="()=>{Storage.prototype.setItem=window.__real;}"

class Page:
 def __init__(self,pw,seed=SEED,lang='en'):
  self.b=pw.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH'),args=['--no-sandbox','--disable-gpu'])
  self.ctx=ctx=self.b.new_context(viewport={'width':1280,'height':900},locale='en-US',service_workers='block',device_scale_factor=2 if SHOTS else 1,accept_downloads=True)
  ctx.route('**/*',lambda r:r.continue_() if r.request.url.startswith(root) else r.abort())
  seed=dict(seed,settings=dict(seed['settings'],lang=lang))
  ctx.add_init_script("if(!localStorage.seeded){const data="+json.dumps(seed)+";for(const [k,v] of Object.entries(data))localStorage.setItem('mc_'+k,JSON.stringify(v));localStorage.mc_onboarded='1';localStorage.seeded='1';}")
  self.p=p=ctx.new_page();p.set_default_timeout(5000);self.dialogs=[];self.accept=True;self.errors=[]
  p.clock.set_fixed_time(NOW)
  p.on('dialog',lambda d:(self.dialogs.append(d.message),d.accept() if self.accept else d.dismiss()))
  p.on('pageerror',lambda e:self.errors.append(str(e)))
  self.load()
 def load(self):
  self.p.goto(root);self.p.wait_for_function("typeof students!=='undefined'&&document.readyState==='complete'")
 def ev(self,fn,arg=None):return self.p.evaluate(fn,arg) if arg is not None else self.p.evaluate(fn)
 def levels(self):
  self.ev("showPage('leveltest')");self.p.locator('#af-open').click();d=self.p.locator('#af-dialog');d.wait_for();return d
 def bank(self):
  self.ev("showPage('curriculum')");self.p.locator('#vb-open').click();d=self.p.locator('#vb-dialog');d.wait_for();return d
 def shot(self,name):
  if SHOTS:Path(SHOTS).mkdir(parents=True,exist_ok=True);self.p.screenshot(path=str(Path(SHOTS)/(name+'.png')))
 def close(self):
  assert not self.errors,self.errors
  self.b.close()

def af_levels(pw):
 P=Page(pw);p=P.p;before=P.ev(REST)
 d=P.levels()
 rows=d.locator('tr[data-sid]')
 assert rows.count()==3,rows.count()                                   # the archived student is not offered
 # Nothing is filled in: no A–F level is proposed from an A–E level.
 assert [rows.nth(i).locator('select').input_value() for i in range(3)]==['','','']
 assert [rows.nth(i).locator('td').nth(1).inner_text() for i in range(3)]==['B','E','—']
 assert d.locator('#af-apply').is_disabled() and d.locator('#af-undo').is_hidden()
 rows.nth(0).locator('select').select_option('C');rows.nth(1).locator('select').select_option('F')
 rows.nth(0).get_by_role('button').click()                              # by skill
 d.locator('select[data-af=writing]').select_option('B')
 assert 'A–E C.2' in d.locator('label',has_text='Reading').first.inner_text()      # the A–E level in use is shown, not converted
 assert d.locator('#af-apply').inner_text()=='Save 3 changes'
 # Cancelling the question changes nothing.
 P.accept=False;d.locator('#af-apply').click();assert P.ev(AF)=={'s1':None,'s2':None,'s3':None,'s4':None};P.accept=True
 P.shot('af-levels-staged')
 d.locator('#af-apply').click()
 assert 'A–E levels, test results and past records stay as they are' in P.dialogs[-1],P.dialogs[-1]
 assert P.ev(AF)=={'s1':{'overall':'C','writing':'B'},'s2':{'overall':'F'},'s3':None,'s4':None},P.ev(AF)
 assert P.ev(REST)==before,'an older field of a student changed'
 assert P.ev("()=>JSON.parse(localStorage.mc_students)[0].af.lv.overall.legacy")=='B'
 assert P.ev("()=>localStorage.mc_assessments")==json.dumps(SEED['assessments'],separators=(',',':')) or json.loads(P.ev("()=>localStorage.mc_assessments"))[0]['result']=={'level':'B'}
 assert 'Saved: 3 levels set' in d.locator('#af-status').inner_text()
 # The level the app goes by elsewhere: the A–E one is still the A–E one.
 assert P.ev("()=>[lvApplied(gs('s1'),'overall'),lvApplied(gs('s2'),'overall'),afLevel(gs('s1'),'reading'),afLevel(gs('s1'),'writing'),afLevel(gs('s3'),'overall')]")==['B','E','C','B','']
 d.get_by_role('button',name='Close',exact=True).click()
 # It survives a reload and an ordinary edit of the student.
 P.load()
 assert P.ev(AF)['s1']=={'overall':'C','writing':'B'}
 P.ev("showPage('students')");P.ev("openStudentModal('s1')");p.locator('#sm-name').fill('Fixture One Renamed');P.ev("saveStudent()");p.wait_for_function("gs('s1').name==='Fixture One Renamed'")
 assert P.ev(AF)['s1']=={'overall':'C','writing':'B'},'editing a student dropped the A–F record'
 assert 'A–F C' in P.ev("studentPlanHtml(gs('s1'))") and 'A–F' not in P.ev("studentPlanHtml(gs('s3'))")
 # A reload forgets the undo of the visit; a new change can be taken back.
 d=P.levels();assert d.locator('#af-undo').is_hidden()
 rows=d.locator('tr[data-sid]');assert rows.nth(0).locator('select').input_value()=='C'
 rows.nth(2).locator('select').select_option('A');rows.nth(0).locator('select').select_option('');d.locator('#af-apply').click()
 assert P.ev(AF)=={'s1':{'writing':'B'},'s2':{'overall':'F'},'s3':{'overall':'A'},'s4':None}
 d.locator('#af-undo').click()
 assert P.ev(AF)=={'s1':{'overall':'C','writing':'B'},'s2':{'overall':'F'},'s3':None,'s4':None},P.ev(AF)
 assert 'af' not in json.loads(P.ev("()=>localStorage.mc_students"))[2],'taking back left an empty record behind'
 # Storage refuses: nothing is kept in memory either, and the page says so.
 rows=d.locator('tr[data-sid]');rows.nth(2).locator('select').select_option('D');P.ev(REFUSE,'mc_students');d.locator('#af-apply').click()
 assert P.ev("()=>afLevel(gs('s3'),'overall')")=='' and d.locator('#af-status').inner_text().strip()!='' and 'Saved' not in d.locator('#af-status').inner_text()
 P.ev(ALLOW);P.close()

def af_korean(pw):
 P=Page(pw,lang='ko');d=P.levels()
 assert d.locator('h2').inner_text().startswith('A–F 레벨') and '정하지 않음' in d.locator('tr[data-sid] select').first.inner_text()
 assert P.p.locator('#af-open').inner_text().strip()=='A–F 레벨'
 d.get_by_role('button',name='닫기',exact=True).click()
 d=P.bank();assert d.locator('h2').inner_text().startswith('어휘 은행') and '은행이 비어 있습니다' in d.inner_text()
 P.shot('vocabulary-bank-empty-ko');P.close()

def word(p,headword,sense,**more):
 p.locator('#vb-add').click();p.locator('#vb-headword').fill(headword);p.locator('#vb-sense').fill(sense)
 for k,v in more.items():
  box=p.locator('#vb-'+k)
  box.select_option(v) if box.evaluate("e=>e.tagName")=='SELECT' else box.fill(v)
 p.locator('#vb-save').click()
def use(p,pack,level,date='',role='core',status=None,spelling=False,scheme=None):
 p.locator('#vb-o-pack').fill(pack);p.locator('#vb-o-date').fill(date);p.locator('#vb-o-date').dispatch_event('change')
 if scheme:p.locator('#vb-o-scheme').select_option(scheme)
 p.locator('#vb-o-level').select_option(level);p.locator('#vb-o-role').select_option(role)
 if status:p.locator('#vb-o-status').select_option(status)
 p.locator('#vb-o-spelling').set_checked(spelling)
 p.locator('#vb-o-add').click()
BANK="()=>JSON.parse(localStorage.mc_vocab||'[]').map(r=>{const c={...r};delete c._u;delete c._a;delete c.id;delete c.at;delete c.entryId;return c;})"

def bank(pw):
 P=Page(pw);p=P.p;d=P.bank()
 assert 'The bank is empty' in d.inner_text() and 'Nothing was filled in for you' in d.inner_text()       # no seeded history
 assert P.ev("()=>vocab.length")==0
 word(p,'wolf','')                                                      # a word without its meaning is not an entry
 assert 'sense missing' in d.locator('#vb-status').inner_text() and P.ev("()=>vocab.length")==0
 p.locator('#vb-sense').fill('a wild animal like a large dog');p.locator('#vb-band').select_option('B');p.locator('#vb-save').click()
 assert d.locator('#vb-status').inner_text()=='Saved.'
 e=P.ev(BANK);assert len(e)==1 and e[0]['kind']=='entry' and e[0]['band']=='B' and e[0]['source']['license']=='unknown' and e[0]['review']=='draft',e
 word(p,'Wolf ','A wild animal  like a large dog')                      # the same word and meaning again
 assert 'already in the bank' in d.locator('#vb-status').inner_text() and P.ev("()=>vocab.length")==1
 word(p,'bat','a small animal that flies at night');word(p,'bat','a wooden stick for hitting a ball')      # two meanings: two entries
 assert P.ev("()=>vbEntries(vocab).length")==3
 # uses of "wolf"
 d.locator('tr[data-id]',has_text='wolf').get_by_role('button',name='Open').click()
 assert 'Lesson records with this word: 1 (of 1 student)' in d.locator('#vb-panel').inner_text()          # counted from lessons, not stored
 assert 'No earlier use on this scale is recorded' in p.locator('#vb-o-hint').inner_text() and p.locator('#vb-o-status').input_value()=='unknown'
 use(p,'2027_01_W01_Synthetic','B',date='2027-01-04',role='challenge',spelling=True)
 assert 'challenge word is not required spelling' in d.locator('#vb-status').inner_text() and P.ev("()=>vbOccs(vocab).length")==0
 use(p,'2027_01_W01_Synthetic','B',date='2027-01-04')
 o=[r for r in P.ev(BANK) if r['kind']=='occ'];assert len(o)==1 and o[0]['status']=='unknown' and o[0]['scheme']=='af-v1' and o[0]['level']=='B',o    # never recorded as new by itself
 use(p,'2027_01_W01_Synthetic','B',date='2027-01-04')
 assert 'already recorded' in d.locator('#vb-status').inner_text() and P.ev("()=>vbOccs(vocab).length")==1
 # a later date: the earlier use is shown and the history is offered as review
 p.locator('#vb-o-date').fill('2027-03-01');p.locator('#vb-o-date').dispatch_event('change')
 assert '2027_01_W01_Synthetic (B, 2027-01-04)' in p.locator('#vb-o-hint').inner_text() and p.locator('#vb-o-status').input_value()=='review'
 use(p,'2027_03_W01_Synthetic','C',date='2027-03-01')
 # the older scale has its own levels and its own history
 p.locator('#vb-o-scheme').select_option('abcde-v1')
 assert p.locator('#vb-o-level').locator('option').all_inner_texts()==['AB','C','DE']
 assert 'No earlier use on this scale is recorded' in p.locator('#vb-o-hint').inner_text() and '2 use(s) on the other scale' in p.locator('#vb-o-hint').inner_text()
 d.locator('#vb-pack').fill('2027_01_w01_synthetic')
 assert d.locator('#vb-pack-out').inner_text().startswith('A 0/4 (0/0/0) · B 1/6 (1/0/0) · C 0/8'),d.locator('#vb-pack-out').inner_text()
 P.shot('vocabulary-bank-entry')
 # a word with uses is not deleted by one click
 p.get_by_role('button',name='Delete word').click();assert 'has uses recorded' in d.locator('#vb-status').inner_text() and P.ev("()=>vbEntries(vocab).length")==3
 # export: words and uses, nothing of a student or a device; importing it back adds nothing
 with p.expect_download() as dl:d.locator('#vb-export').click()
 text=Path(dl.value.path()).read_text(encoding='utf-8');out=json.loads(text)
 assert out['format']=='ClassDesk vocabulary bank 1' and len(out['entries'])==3 and len(out['occurrences'])==2
 assert not any(k in text for k in ('"id"','"_u"','"sid"','Fixture','"entryId"')),'the bank file carries something it should not'
 p.locator('#vb-file').set_input_files({'name':'bank.json','mimeType':'application/json','buffer':text.encode()})
 d.locator('#vb-import').wait_for()
 assert 'To add: 0 words, 0 uses' in d.locator('#vb-import').inner_text() and 'Already in the bank: 3 words, 2 uses' in d.locator('#vb-import').inner_text() and d.locator('#vb-import-go').count()==0
 more=dict(out,entries=out['entries']+[dict(headword='moon',pos='noun',sense='the round object seen in the sky at night'),dict(headword='wolf',pos='noun',sense='a wild animal like a large dog',band='E'),dict(headword='cave',pos='noun',sense='')],
           occurrences=[dict(entry='moon|noun|the round object seen in the sky at night',pack='2027_01_W02_Synthetic',level='A',role='core',provenance='book')])
 p.locator('#vb-file').set_input_files({'name':'bank.json','mimeType':'application/json','buffer':json.dumps(more).encode()})
 d.locator('#vb-import-go').wait_for();t=d.locator('#vb-import').inner_text()
 assert 'To add: 1 words, 1 uses' in t and 'wolf [band]' in t and 'entry 6 (sense missing)' in t,t
 assert P.ev("()=>vocab.length")==5,'a preview changed the bank'
 d.locator('#vb-import-go').click()
 assert P.ev("()=>[vbEntries(vocab).length,vbOccs(vocab).length]")==[4,3] and P.ev("()=>vbEntries(vocab).find(e=>e.headword==='wolf').band")=='B'
 assert [r['status'] for r in P.ev(BANK) if r['kind']=='occ' and r['pack']=='2027_01_W02_Synthetic']==['unknown']
 p.locator('#vb-file').set_input_files({'name':'x.json','mimeType':'application/json','buffer':b'{"format":"something else"}'})
 d.locator('#vb-import').wait_for();assert 'not a vocabulary bank file' in d.locator('#vb-import').inner_text()
 # Storage refuses: the bank in memory is as before.
 P.ev(REFUSE,'mc_vocab');word(p,'tail','the part at the back of an animal')
 assert P.ev("()=>vocab.length")==7 and 'Saved' not in d.locator('#vb-status').inner_text();P.ev(ALLOW)
 d.get_by_role('button',name='Close',exact=True).click()
 # The bank survives a reload, and is part of a backup file.
 P.load();assert P.ev("()=>[vbEntries(vocab).length,vbOccs(vocab).length]")==[4,3]
 kept=P.ev("()=>localStorage.mc_vocab")
 with p.expect_download() as dl:P.ev("exportBackup()")
 backup=json.loads(Path(dl.value.path()).read_text(encoding='utf-8'));assert json.loads(backup['data']['mc_vocab'])==json.loads(kept)
 # A backup from before the bank existed says nothing about the bank: restoring it keeps the bank of this browser.
 # The file is checked and shown first (D01); nothing changes until the button in that window is pressed.
 def restore(name,data,confirm=False):
  p.locator('#backup-file-inp').set_input_files({'name':name,'mimeType':'application/json','buffer':json.dumps({'app':'classdesk','version':1,'exportedAt':backup['exportedAt'],'data':data}).encode()})
  p.locator('#mo-restore.show').wait_for()
  text=p.locator('#rs-body').inner_text()
  if confirm:p.locator('#rs-ack').check()
  with p.expect_navigation():p.locator('#rs-go').click()
  return text
 older={k:v for k,v in backup['data'].items() if k!='mc_vocab'};older['mc_students']=json.dumps(SEED['students'][:1])
 said=restore('older.json',older)
 assert 'kept as it is now' in said,said
 p.wait_for_function("typeof students!=='undefined'&&students.length===1&&document.readyState==='complete'")
 assert json.loads(P.ev("()=>localStorage.mc_vocab"))==json.loads(kept),'restoring an older backup emptied the vocabulary bank'
 # A backup that has a bank replaces it, like every other part of a backup — and an empty one is confirmed by name first.
 said=restore('newer.json',dict(backup['data'],mc_vocab='[]'),confirm=True)
 assert 'Vocabulary bank' in said,said
 p.wait_for_function("typeof students!=='undefined'&&students.length===4&&document.readyState==='complete'")
 assert P.ev("()=>vocab.length")==0
 P.close()

def sheet(pw):
 # v227: the curriculum has a column for each A–F level. What stood under A·B, C and D·E is under A, D and F, untouched.
 row=dict(id='w1',year=2026,month='DEC',week='5',topic='Synthetic Week',wAB='Two sentences',wC='Retell the story',wDE='Explain why',
          sAB='Same for everyone',gAB='Shared by A·B and C',gDE='Only D·E',mh=dict(sAB=3,gAB=2))
 P=Page(pw,dict(SEED,curriculum=[row]));p=P.p
 stored=P.ev("()=>localStorage.mc_curriculum")
 P.ev("showPage('curriculum')");p.locator('#curr-body td').first.wait_for()
 assert p.locator('#curr-table thead .cs-sub').all_inner_texts()==list('ABCDEF')*3
 col="c=>CS_COLS.indexOf(c)"
 def cell(c):return p.locator('#curr-body td[data-c="%d"]'%P.ev(col,c))
 for c,text in (('wAB','Two sentences'),('wfB',''),('wfC',''),('wC','Retell the story'),('wfE',''),('wDE','Explain why'),('gfE',''),('gDE','Only D·E')):
  assert cell(c).inner_text().strip()==text,(c,cell(c).inner_text())
 assert cell('sAB').inner_text().strip()=='Same for everyone' and cell('sAB').get_attribute('colspan')=='6'      # every level is still every level
 assert cell('gAB').get_attribute('colspan')=='4' and cell('gfB').count()==0 and cell('gC').count()==0            # A·B with C: A to D
 # the week's card says a text once for the levels that share it
 card=[' '.join(x.split()) for x in p.locator('#curr-now .curr-now-row div div').all_inner_texts()]
 assert 'A–F Same for everyone' in card and 'A–D Shared by A·B and C' in card and 'F Only D·E' in card and 'A Two sentences' in card and 'D Retell the story' in card,card
 # nothing the row held was changed; only the counts for six columns were put beside the old ones
 now=P.ev("()=>{const r={...curriculum[0]};const six=r.mh6;delete r.mh6;delete r._u;delete r._a;return [r,six];}")
 assert now[0]==row and now[1]==dict(sAB=6,gAB=4),now
 kept=json.loads(P.ev("()=>localStorage.mc_curriculum"))[0]
 assert {k:kept[k] for k in row}==row,'a stored field of the row changed'
 # the buttons are the six levels; each keeps its own column of every skill
 assert p.locator('#curr-who .cw-chip').evaluate_all("b=>b.map(x=>x.dataset.who).filter(v=>v&&!v.startsWith('s:'))")==list('ABCDEF')
 shown="()=>CURR_LV_FIELDS.filter(f=>!currHiddenNow().has(f))"
 for L,cols in (('A',['wAB','sAB','gAB']),('B',['wfB','sfB','gfB']),('C',['wfC','sfC','gfC']),('D',['wC','sC','gC']),('E',['wfE','sfE','gfE']),('F',['wDE','sDE','gDE'])):
  P.ev("L=>currPick(L)",L);assert P.ev(shown)==cols,(L,P.ev(shown))
 # a student: the A–F level where one is set (by skill), else the column of the older level — never a guess
 chips=lambda:dict(p.locator('#curr-who .cw-chip[data-who^="s:"]').evaluate_all("b=>b.map(x=>[x.dataset.who.slice(2),x.querySelector('.cw-lv')?.textContent||''])"))
 assert chips()==dict(s1='A*',s2='F*',s3=''),chips()
 P.ev("()=>currPick('s:s2')");assert P.ev(shown)==['wDE','sDE','gDE']
 P.ev("()=>currPick('s:s3')");assert len(P.ev(shown))==18
 note="([id,lang])=>currNoteText(students.find(s=>s.id===id),'2026-12',lang)"
 before=P.ev(note,['s1','en']);assert 'Two sentences' in before and 'Same for everyone' in before and 'Retell' not in before,before
 P.ev("()=>{students.find(s=>s.id==='s1').af={scheme:LS_AF,lv:{overall:{l:'B',at:'2026-12-29T03:00:00.000Z'},writing:{l:'D',at:'2026-12-29T03:00:00.000Z'}},log:[]};saveKey('students');renderCurriculum();}")
 assert chips()['s1']=='B'
 P.ev("()=>currPick('s:s1')");assert P.ev(shown)==['wC','sfB','gfB'],P.ev(shown)
 after=P.ev(note,['s1','en']);assert 'Retell the story' in after and 'Two sentences' not in after and 'Same for everyone' in after,after
 assert P.ev("()=>[currGroupFor(students.find(s=>s.id==='s1'),'writing'),currGroupFor(students.find(s=>s.id==='s1'),'grammar'),currGroupFor(students.find(s=>s.id==='s2'),'speaking'),currGroupFor(students.find(s=>s.id==='s3'),'writing')]")==['C','fB','DE','']
 P.ev("()=>currPick('')")
 # the topic window has six boxes a skill; a new level is written to its own field and the older three stay
 P.ev("()=>openCurrModal('w1')");p.locator('#cm-wfB').wait_for()
 assert [p.locator('#cm-'+f).input_value() for f in ('wAB','wfB','wfC','wC','wfE','wDE')]==['Two sentences','','','Retell the story','','Explain why']
 assert all(p.locator('#cm-'+f).input_value()=='Same for everyone' for f in ('sAB','sfB','sfC','sC','sfE','sDE'))
 p.locator('#cm-wfB').fill('A step beyond A');P.ev("()=>saveCurr()")
 rec=P.ev("()=>curriculum[0]")
 assert [rec.get(f,'') for f in ('wAB','wfB','wfC','wC','wfE','wDE')]==['Two sentences','A step beyond A','','Retell the story','','Explain why'],rec
 assert rec['mh']==row['mh'] and rec['mh6']==dict(sAB=6,gAB=4),rec      # the wide cells are as they were
 assert cell('wfB').inner_text().strip()=='A step beyond A'
 # the same text in all six boxes is one cell across the six; taking it apart leaves an empty count, not none
 P.ev("()=>openCurrModal('w1')")
 for f in ('wAB','wfB','wfC','wC','wfE','wDE'):p.locator('#cm-'+f).fill('One text')
 P.ev("()=>saveCurr()");assert P.ev("()=>curriculum[0].mh6.wAB")==6 and cell('wAB').get_attribute('colspan')=='6'
 P.ev("()=>openCurrModal('w1')");p.locator('#cm-sfC').fill('Only C');P.ev("()=>saveCurr()")
 rec=P.ev("()=>curriculum[0]");assert 'sAB' not in rec['mh6'] and rec['mh']==row['mh'] and rec['sfC']=='Only C' and rec['sAB']=='Same for everyone',rec
 P.load();P.ev("showPage('curriculum')");p.locator('#curr-body td').first.wait_for()
 assert cell('sAB').get_attribute('colspan') in (None,'1') and cell('sfC').inner_text().strip()=='Only C','a cell taken apart came back together after a reload'
 # a pasted sheet: six headings, or the three there were (whose C is today's D)
 items="rows=>currRowsToItems(rows).items.map(x=>Object.fromEntries(CURR_LV_FIELDS.filter(f=>x[f]).map(f=>[f,x[f]])))"
 assert P.ev(items,[['Month','Week','Topic','Writing A·B','Writing C','Writing D·E'],['DEC','1','Older sheet','ab','c','de']])==[dict(wAB='ab',wC='c',wDE='de')]
 assert P.ev(items,[['Month','Week','Topic','Writing A','Writing B','Writing C','Writing D','Writing E','Writing F'],['DEC','1','New sheet','a','b','c','d','e','f']])==[dict(wAB='a',wfB='b',wfC='c',wC='d',wfE='e',wDE='f')]
 assert P.ev(items,[['Month','Week','Topic','Grammar C'],['DEC','1','One column','c']])==[dict(gfC='c')]
 assert P.ev(items,[['Month','Week','Topic','Speaking','',''],['','','','A·B','C','D·E'],['DEC','1','Two rows, older','ab','c','de']])==[dict(sAB='ab',sC='c',sDE='de')]
 assert P.ev(items,[['Month','Week','Topic','Speaking','','','Note'],['','','','A','B','C',''],['DEC','1','Two rows, new','a','b','c','n']])==[dict(sAB='a',sfB='b',sfC='c')]
 # a file: wide cells counted for three columns are counted again for six; counts for six are taken as they are
 merges="text=>currJsonToItems(text).items.map(x=>[x.mh||null,x.mh6||null])"
 assert P.ev(merges,json.dumps([dict(topic='T',month='DEC',week=1,year=2027,wAB='x',mh=dict(wAB=3))]))==[[dict(wAB=3),dict(wAB=6)]]
 assert P.ev(merges,json.dumps([dict(topic='T',month='DEC',week=1,year=2027,wAB='x',mh=dict(wAB=3),mh6=dict(wAB=2))]))==[[None,dict(wAB=2)]]
 assert not P.errors,P.errors
 P.shot('curriculum-six-columns');P.close()
 # a row whose only wide cell is taken apart keeps an empty count for six columns: it is not counted again from the older one
 for how in ('window','sheet'):
  one=dict(id='w1',year=2026,month='DEC',week='5',topic='Synthetic Week',sAB='Same for everyone',mh=dict(sAB=3))
  P=Page(pw,dict(SEED,curriculum=[one]));p=P.p
  P.ev("showPage('curriculum')");p.locator('#curr-body td').first.wait_for()
  at=P.ev("()=>CS_COLS.indexOf('sAB')")
  assert p.locator('#curr-body td[data-c="%d"]'%at).get_attribute('colspan')=='6'
  if how=='window':
   P.ev("()=>openCurrModal('w1')");p.locator('#cm-sfC').fill('Only C');P.ev("()=>saveCurr()")
  else:
   P.ev("()=>{const c=CS.cols.indexOf('sAB');CS.r=CS.ar=0;CS.c=CS.ac=c;csMerge('none');}")
  rec=P.ev("()=>curriculum[0]");assert rec['mh6']=={} and rec['mh']==dict(sAB=3),(how,rec)
  P.load();P.ev("showPage('curriculum')");p.locator('#curr-body td').first.wait_for()
  assert p.locator('#curr-body td[data-c="%d"]'%at).get_attribute('colspan') in (None,'1'),how+': a cell taken apart came back together after a reload'
  assert json.loads(P.ev("()=>localStorage.mc_curriculum"))[0]['mh6']=={} and not P.errors,(how,P.errors)
  P.close()

def weekly(pw):
 # Each of the first two students has an A–E level and an A–F level for vocabulary, and the two differ.
 seed=dict(SEED,students=[dict(SEED['students'][0],lv=dict(vocabulary=dict(l='B',was='')),af=dict(scheme='af-v1',lv=dict(overall=dict(l='C',at='x')),log=[])),
                          dict(SEED['students'][1],lv=dict(vocabulary=dict(l='E',was='')),af=dict(scheme='af-v1',lv=dict(overall=dict(l='F',at='x'),vocabulary=dict(l='E',at='x')),log=[])),*SEED['students'][2:]])
 P=Page(pw,seed);p=P.p
 P.ev("showPage('curriculum')");P.ev("openWeeklyPrint()");w=p.locator('#weekly-print-dialog');w.wait_for()
 who=w.locator('select').nth(1)
 assert 'A–F C · common' in who.inner_text() and 'AB · common' in who.inner_text()
 def link(pack):
  w.locator('input[type=file]').set_input_files({'name':'pack.classdesk.json','mimeType':'application/json','buffer':json.dumps(pack).encode()})
 def lines():return w.locator('ol li').all_inner_texts()
 # The window empties its list before it reads the pack again, so "no list" alone proves nothing: wait for what it says once it has looked.
 NONE="!document.querySelector('#weekly-print-dialog ol')&&document.querySelector('#weekly-print-dialog p[role=status]').textContent.includes('Select at least one page')"
 link(SIX);p.wait_for_function("document.querySelector('#weekly-print-dialog ol')||document.querySelector('#weekly-print-dialog p[role=status]').textContent")
 who.select_option('student:s1');p.wait_for_function("document.querySelectorAll('#weekly-print-dialog ol li').length>0")
 assert [x for x in lines() if 'Blank' not in x]==['C · C-study','C · C-homework'],lines()                 # by the A–F level the teacher set, not from A–E "B"
 who.select_option('student:s2');p.wait_for_function("[...document.querySelectorAll('#weekly-print-dialog ol li')].some(x=>x.textContent.startsWith('E'))")
 assert [x for x in lines() if 'Blank' not in x]==['E · E-study','E · E-homework'],lines()                 # the level of the skill, where one is set
 who.select_option('student:s3');p.wait_for_function("document.querySelector('#weekly-print-dialog p[role=status]').textContent.includes('choose a pack or Skip')")
 assert w.locator('ol').count()==0                                                                          # no A–F level: nothing is chosen for the student
 who.select_option('base:af:F');p.wait_for_function("[...document.querySelectorAll('#weekly-print-dialog ol li')].some(x=>x.textContent.startsWith('F'))")
 who.select_option('base:DE');p.wait_for_function(NONE)     # a tier of the older scale has no page in an A–F pack
 # "C" is a name in both scales. The older tier C is not the A–F level C: it gets no page of an A–F pack.
 who.select_option('base:af:C');p.wait_for_function("[...document.querySelectorAll('#weekly-print-dialog ol li')].some(x=>x.textContent.startsWith('C'))")
 who.select_option('base:C');p.wait_for_function(NONE)
 # An older pack on the same week: chosen by the A–E level, exactly as before.
 # A file linked while the choice changes is dropped on purpose, so the pack is in before another person is chosen.
 link(OLD);p.wait_for_function("document.querySelector('#weekly-print-dialog strong')?.textContent.startsWith('Synthetic older')")
 who.select_option('student:s2');p.wait_for_function("[...document.querySelectorAll('#weekly-print-dialog ol li')].some(x=>x.textContent.startsWith('DE'))")
 assert [x for x in lines() if 'Blank' not in x]==['DE · DE-study','DE · DE-homework'],lines()
 who.select_option('student:s1');p.wait_for_function("[...document.querySelectorAll('#weekly-print-dialog ol li')].some(x=>x.textContent.startsWith('AB'))")
 who.select_option('base:C');p.wait_for_function("[...document.querySelectorAll('#weekly-print-dialog ol li')].some(x=>x.textContent.startsWith('C'))")
 who.select_option('base:af:C');p.wait_for_function(NONE)     # and the A–F level C gets no page of an older pack
 link(dict(OLD,levelScheme='af-v2'));p.wait_for_function("document.querySelector('#weekly-print-dialog p[role=status]').textContent.includes('Invalid weekly pack')")
 P.close()

def main():
 failed=0
 with sync_playwright() as pw:
  for name,fn in (('A–F levels: set by the teacher, older levels untouched, taken back, storage refusal',af_levels),('Korean wording of both windows',af_korean),
                  ('vocabulary bank: entries by meaning, uses, history, import and export, backup and restore',bank),('weekly print: an A–F pack by the A–F level, an older pack as before',weekly),('curriculum: a column for each A–F level, the older three kept under A, D and F',sheet)):
   try:fn(pw);print('ok   '+name,flush=True)
   except Exception:failed+=1;print('FAIL '+name,flush=True);traceback.print_exc()
 print(('%d scenario(s) failed'%failed) if failed else 'All level scheme scenarios passed. Synthetic data only.')
 return 1 if failed else 0
if __name__=='__main__':sys.exit(main())
