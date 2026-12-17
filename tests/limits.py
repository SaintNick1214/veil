"""Preview and error-state regressions on a local server without any account binding."""
from pathlib import Path
from playwright.sync_api import sync_playwright
import shutil,os,tempfile,subprocess
root=Path(__file__).resolve().parent.parent
url='http://127.0.0.1:'+os.getenv('PORT','3142')
with sync_playwright() as p, tempfile.TemporaryDirectory() as tmp:
    b=p.chromium.launch(headless=True,executable_path=os.getenv('CHROMIUM') or shutil.which('chromium'))
    page=b.new_page()
    posts=[];errors=[]
    page.on('pageerror',lambda e:errors.append(e.name))
    page.on('request',lambda r:posts.append(True) if r.method=='POST' else None)
    page.goto(url);page.wait_for_selector('#verified')
    assert not page.evaluate('api.config.enabled')
    def pick(mode):
        page.click('#'+(mode if mode in ['compact','all'] else 'target')+'Mode')
        if mode not in ['compact','all']:page.locator('#target').fill('100' if mode=='exact' else mode)
        if mode!='compact' and page.is_enabled('#previewPlan'):page.click('#previewPlan')
        for _ in range(900):
            if page.evaluate('!busy'):break
            page.wait_for_timeout(200)
        assert not page.evaluate('busy')
    pick('98')
    assert page.is_disabled('#local') and page.evaluate('profile().unavailable && analysis.hasAudio && !analysis.muted')
    assert 'All frames' in page.inner_text('#planText')
    pick('all')
    assert page.is_visible('#preflightTag') and not page.is_disabled('#local')
    assert page.evaluate('previewing && !enc && profile().held===0')
    print('Identical-reference score below 98 explained. All frames available.',flush=True)
    page.evaluate("""async()=>{const sample=await getOriginal()
        await source(new File([sample,new Uint8Array(104390000-sample.size)],'padded.mp4',{type:'video/mp4'}))}""")
    assert page.evaluate('ready&&!analysis&&!enc&&seconds(payload(requestMode()))===1078')
    assert page.is_enabled('#upload') and 'Connect' in page.inner_text('#upload')
    page.evaluate('api.config.enabled=true;updateButtons()')
    assert page.is_enabled('#upload') and 'Upload' in page.inner_text('#upload')
    # Exercise the exact worker, authenticated record header, verification and
    # saved-key archive path. Deliberately stop before any provider operation.
    report=page.evaluate("""async()=>{
      const {active:key}=await MovieCrypto.generate('offline validation only')
      const enc=await encodeFile({file:selected,single:true,master:key.key})
      const cipher=enc.packet.slice(11)
      const head=new Uint8Array(await enc.packet.slice(0,11).arrayBuffer())
      if(head[3]!==54||head[10]!==2||new DataView(head.buffer).getUint16(4)!==1078)throw Error('bad header')
      const file=await recoverMovie(cipher,enc.main,enc.n)
      const digest=async b=>Viewer.hex(new Uint8Array(await crypto.subtle.digest('SHA-256',await b.arrayBuffer())))
      if(await digest(file)!==await digest(selected))throw Error('round trip')
      const view=await Viewer.unpack(Viewer.pack(new Uint8Array(32),{v:1,a:enc.main.width,b:0,height:1080,
        expires:Math.floor(Date.now()/1000)+1200,mime:'video/mp4',clear:false,link:'a'.repeat(64),
        meta:Viewer.hex(enc.main.meta),hash:Viewer.hex(enc.main.hash)}))
      if(view.params.n!==1078)throw Error('watch header')
      const archive=await MovieCrypto.pack(key,{...enc.main,cipher,id:key.id,mime:'video/mp4'})
      const opened=await MovieCrypto.open(key,archive)
      if(await digest(opened)!==await digest(selected))throw Error('archive')
      const corrupt=new Blob([cipher.slice(0,-1),new Uint8Array([(new Uint8Array(await cipher.slice(-1).arrayBuffer()))[0]^1])])
      try{await recoverMovie(corrupt,enc.main,enc.n);throw Error('tampering accepted')}catch(e){if(e.message==='tampering accepted')throw e}
      return [file.size,enc.n,enc.packet.size]
    }""")
    assert report==[104390000,1078,104419403],report
    print('Large Original enabled. Exact GCM/SHA, watch header, saved archive and late tamper rejection',report,flush=True)
    pick('exact')
    assert page.is_enabled('#local') and page.is_enabled('#upload')
    assert page.evaluate('seconds(36000*perBlock)===cap()&&seconds(36000*perBlock+1)>cap()')
    page.evaluate('api.config.enabled=false;updateButtons()')
    pick('compact')
    assert not page.is_disabled('#local') and page.is_visible('#clipFields')
    unsupported=Path(tmp)/'short.webm'
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','testsrc2=s=320x180:r=15:d=1','-c:v','libvpx','-an',str(unsupported)],check=True)
    page.set_input_files('#file',str(unsupported))
    page.wait_for_selector('#fullMode:enabled')
    pick('95')
    assert page.is_disabled('#local') and 'Exact file' in page.inner_text('#status')
    pick('exact')
    assert not page.is_disabled('#local') and page.is_hidden('#notice')
    assert not posts and not errors,(posts,errors)
    print('Unsupported scoring format offers exact file. No POST during planning.',flush=True)
    b.close()
