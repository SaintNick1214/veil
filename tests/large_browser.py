"""Full-size Original through local confirmation. No Cloudflare account or upload."""
import os,shutil,time
from playwright.sync_api import sync_playwright
url='http://127.0.0.1:'+os.environ['PORT']
with sync_playwright() as pw:
    b=pw.chromium.launch(headless=True,executable_path=os.getenv('CHROMIUM') or shutil.which('chromium'))
    page=b.new_page()
    blocked=[]
    def route(r):
        u=r.request.url
        if u.startswith('blob:') or u.startswith(url+'/') and not u.endswith(('/api/send','/api/check','/api/stream','/api/share')):
            return r.continue_()
        blocked.append(True)
        r.abort()
    page.route('**/*',route)
    page.goto(url);page.wait_for_selector('#verified')
    assert not page.evaluate('api.config.enabled')
    page.evaluate("""async()=>{
        api.config.enabled=true;api.config.hint='test'
        const sample=await getOriginal()
        await source(new File([sample,new Uint8Array(104390000-sample.size)],'generated.mp4',{type:'video/mp4'}))
    }""")
    assert page.is_enabled('#upload')
    print('Original ready',page.inner_text('#price'),page.inner_text('#carrierTime'),flush=True)
    started=time.monotonic()
    page.click('#upload')
    last=None
    while page.evaluate('busy'):
        page.wait_for_timeout(1500)
        stage=page.evaluate('[api.state?.stage,Math.floor((api.state?.progress||0)/10),api.state?.bytes,api.state?.received]')
        if stage!=last:print(round(time.monotonic()-started),stage,flush=True)
        last=stage
    assert page.is_visible('#confirm') and page.is_visible('#verified'),page.inner_text('#status')
    result=page.evaluate('({encoder:api.state.encoder,seconds:enc.n,source:enc.main.length,upload:api.state.bytes,received:api.state.received,report:api.state.report,attempted:api.state.attempted})')
    if page.evaluate('api.config.gridAvailable'):
        assert result['encoder']=='grid' and 158000000 < result['upload'] < 160000000
        assert abs(page.evaluate('forecast(payload())')-result['upload']) < 100000
    assert result['report']['layers']['main']['blocks']==1078 and result['attempted']==False and not blocked
    print('Validated up to confirmation, no external calls',result,flush=True)
    page.evaluate("async()=>{document.getElementById('confirm').close();await clearJob()}")
    b.close()
