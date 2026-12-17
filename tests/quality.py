"""Local end-to-end planner, encryption and preview checks. No live upload actions."""
from pathlib import Path
from playwright.sync_api import sync_playwright
import os,sys,shutil,json,time
root=Path(__file__).resolve().parent.parent
url='http://127.0.0.1:'+os.getenv('PORT','3142')
source=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else root/'static/orbit.mp4'
forest='--forest' in sys.argv
goal='98' if forest else '95'
t0=time.monotonic()
def log(*args):print(round(time.monotonic()-t0,1),*args,flush=True)
with sync_playwright() as p:
 b=p.chromium.launch(headless=True,executable_path=os.getenv('CHROMIUM') or shutil.which('chromium'))
 page=b.new_page(viewport={'width':1366,'height':1000})
 problems=[];external=[];packets=[]
 page.on('pageerror',lambda error:problems.append(error.name))
 def check(r):
  if not r.url.startswith((url+'/', 'blob:')) or r.url.endswith(('/send','/check','/stream')):external.append(True)
  if r.url.endswith('/api/prepare'):
   packets.append(True)
 page.on('request',check)
 page.set_default_timeout(60000)
 def until(expr,limit=120):
  start=time.monotonic();next_log=0
  while time.monotonic()-start<limit:
   if problems:raise AssertionError(problems)
   if page.evaluate(expr):return
   if time.monotonic()-start>next_log:
    log(page.inner_text('#status'),page.inner_text('#pct'));next_log+=25
   page.wait_for_timeout(260)
  raise AssertionError((page.inner_text('#status'),page.inner_text('#planText')))
 def choose(value):
  if page.is_hidden('#targetMode'):page.click('#fullMode')
  page.click('#'+(value if value in ['all','compact'] else 'target')+'Mode')
  if value not in ['all','compact']:page.locator('#target').fill('100' if value=='exact' else str(value))
  if value!='compact':page.click('#previewPlan')
  until('!busy',900)
  assert page.evaluate('mode')==str(value)
 def snapshot(name):
  if os.getenv('SNAP')=='1':page.screenshot(path='/tmp/quality-'+name+'.png',full_page=True)
 # Capture only test-created Blob references. CSP intentionally disallows fetch(blob:).
 page.add_init_script("""(()=>{
   const objects=new Map(), create=URL.createObjectURL.bind(URL), revoke=URL.revokeObjectURL.bind(URL)
   URL.createObjectURL=blob=>{const u=create(blob);objects.set(u,blob);return u}
   URL.revokeObjectURL=u=>{objects.delete(u);revoke(u)}
   window.testBlob=url=>objects.get(url)
   const send=window.fetch.bind(window)
   window.fetch=async (url,opt)=>{
     if(url==='/api/prepare'){
       const body=new Blob([opt.body])
       const prefix=new Uint8Array(await body.slice(0,11).arrayBuffer())
       window.packetOK=(await body.slice(0,4).text())==='ODC6'&&prefix[8]===0&&prefix[9]===0&&prefix[10]===2&&
          !(await body.text()).includes(selected.name)
     }
     return send(url,opt)
   }
 })()""")
 page.goto(url);page.wait_for_selector('#verified')
 assert not page.evaluate('api.config.enabled'), 'Use a local staging server with no live binding.'
 snapshot('start')
 page.set_input_files('#file',str(source))
 until('ready&&!busy&&!!selected')
 choose('exact')
 assert page.evaluate('payload()===selected.size && paired && !enc')
 log('Exact',page.inner_text('#price'),page.inner_text('#carrierTime'))
 if not forest:
  page.click('#targetMode');page.locator('#target').fill('90');page.click('#previewPlan');page.click('#cancelAnalysis');until('!busy')
  assert page.evaluate('!scan && mode==="compact" && !paired')
  choose('all')
  assert page.evaluate('paired && previewing && profile().held===0')
 choose(goal)
 assert page.is_visible('#preflightTag') and page.is_hidden('#verified'),(page.inner_text('#status'),page.inner_text('#planText'))
 assert page.evaluate('paired && !enc && !api.state && analysis.frameCount>0')
 log('Profiles',page.evaluate('Object.entries(analysis.profiles).map(([m,p])=>[m,p.blob?.size,p.held,p.mean,p.low,p.worst])'))
 if forest:
  assert page.evaluate('analysis.muted && analysis.frameCount===491 && [90,95,98].every((m,i)=>profile(m).held===[115,54,16][i] && Math.abs(profile(m).mean-[90.7256,95.6776,98.7255][i])<.001)')
  assert page.inner_text('#carrierTime')=='119 s carrier'
 for target in ['90','95','all',goal]:
  choose(target)
  assert page.is_visible('#preflightTag') and not packets
  assert not page.evaluate('!!enc')
  log(target,page.inner_text('#price'),page.inner_text('#carrierTime'))
  if page.is_visible('#inspectHold'):
   page.click('#inspectHold')
   until('!left.seeking && !right.seeking')
   assert page.evaluate('Math.abs(left.currentTime-right.currentTime)<.05 && Math.abs(left.currentTime-profile().minAt)<.05')
 snapshot('preview')
 for width in [390,320,768,1366]:
  page.set_viewport_size({'width':width,'height':910})
  snapshot('width-'+str(width))
  assert page.evaluate('document.documentElement.scrollWidth<=window.innerWidth'),width
 assert not problems and not external and not packets
 if '--preview' not in sys.argv:
  page.click('#local');until('!busy',1200)
  log('Recovery',page.inner_text('#status'),page.inner_text('#blocks'),page.inner_text('#price'))
  assert page.is_visible('#verified') and page.is_hidden('#preflightTag') and packets==[True] and page.evaluate('packetOK'),page.inner_text('#status')
  assert page.evaluate('enc.single && enc.n===seconds(payload()) && paired && !previewing && enc.main.length===payload() && api.state.report.layers.main.blocks===enc.n')
  assert page.evaluate('async()=>{let a=new Uint8Array(await testBlob(right.src).arrayBuffer()),b=new Uint8Array(await profile().blob.arrayBuffer());return a.length===b.length&&a.every((x,i)=>x===b[i])}')
  log('Totals',page.evaluate('({payload:payload(),estimated:forecast(payload()),actual:api.state.bytes,delivery:api.state.received,blocks:enc.n,frames:api.state.report.frames,main:api.state.report.layers.main})'))
  snapshot('recovered')
  page.click('#showCipher');until('filmShown && playing && !cipher.paused');page.click('#toggle')
  page.evaluate('seek(duration*.46)');page.wait_for_timeout(850)
  log('Timeline',page.evaluate('[left.currentTime,right.currentTime,cipher.currentTime,filmRatio]'))
  assert page.evaluate('cipher.muted && cipher.paused && Math.abs((cipher.currentTime-filmOffset)/filmRatio-left.currentTime)<.12')
  page.click('#toggle');page.wait_for_timeout(1200)
  log('Playback',page.evaluate('[left.currentTime,right.currentTime,(cipher.currentTime-filmOffset)/filmRatio]'))
  assert page.evaluate('playing && Math.abs(right.currentTime-left.currentTime)<.3')
  page.click('#dismissCipher')
  choose('compact')
  assert page.is_visible('#clipFields') and page.evaluate('!enc && !paired && !api.id')
 assert not problems and not external
 log('PASS')
 b.close()
