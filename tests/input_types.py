"""Local compatibility-player checks with generated media and no Stream binding."""
import hashlib, os, secrets, shutil, subprocess, tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright

base='http://127.0.0.1:'+os.getenv('PORT','18767')
with tempfile.TemporaryDirectory() as work, sync_playwright() as p:
    work=Path(work)
    srt=work/'test.srt'
    srt.write_text('1\n00:00:00,000 --> 00:00:01,200\nLOCAL-CAPTION\n\n')
    browser=p.chromium.launch(headless=True,executable_path=os.getenv('CHROMIUM') or shutil.which('chromium'))
    page=browser.new_page(accept_downloads=True)
    bad=[]
    def check(r):
        if not r.url.startswith((base+'/', 'blob:')) or r.url.endswith(('/send','/stream','/check')):bad.append('unexpected request')
    page.on('request',check)
    page.on('pageerror',lambda e:bad.append(e.name))
    page.goto(base)
    page.wait_for_selector('#verified')
    assert not page.evaluate('api.config.enabled')
    # Model Safari delivering a decoded frame before dimensions or duration.
    assert page.evaluate("""async()=>{
        const v=new EventTarget()
        Object.assign(v,{readyState:2,videoWidth:0,videoHeight:0,duration:NaN,load(){}})
        let done=false
        const ready=loadVideo(v,'local').then(()=>{done=true})
        v.dispatchEvent(new Event('loadeddata'));await Promise.resolve()
        if(done)return false
        v.videoWidth=640;v.videoHeight=360;v.dispatchEvent(new Event('resize'));await Promise.resolve()
        if(done)return false
        v.duration=3;v.dispatchEvent(new Event('durationchange'));await ready
        return done
    }""")
    def wait(expr):
        for _ in range(600):
            assert not bad,bad
            if page.evaluate(expr):return
            page.wait_for_timeout(100)
        raise AssertionError((expr,page.inner_text('#status'),page.inner_text('#keyStatus')))
    page.click('#keyButton');page.wait_for_selector('#generateKey:enabled')
    phrase=secrets.token_urlsafe(24)
    for key in ('#keyPass','#keyAgain'):page.fill(key,phrase)
    page.click('#generateKey');wait('!!Vault.id');page.click('#preferences .close')
    for suffix,codec,acodec in [('mkv','libx264','eac3'),('avi','mpeg4','mp3'),('wmv','wmv2','wmav2'),
                                  ('mov','prores_ks','pcm_s16le'),('ts','mpeg2video','mp2')]:
        file=work/('sample.'+suffix)
        extra=['-i',str(srt),'-map','0:v','-map','1:a','-map','2:s','-c:s','srt'] if suffix=='mkv' else []
        subprocess.run(['ffmpeg','-nostdin','-hide_banner','-v','error','-f','lavfi','-i',
            'testsrc2=size=320x180:rate=25:d=1.6','-f','lavfi','-i','sine=duration=1.6:frequency=330',
            *extra,'-c:v',codec,'-threads','3','-c:a',acodec,'-ar','48000',str(file)],check=True)
        page.set_input_files('#file',str(file))
        wait('!busy && ready && selected?.name==='+repr(file.name))
        assert page.evaluate('left.videoWidth===320&&left.videoHeight===180')
        page.click('#previewPlan');wait('!busy&&paired')
        assert page.evaluate("payload()===selected.size && LocalMedia.exact(mode)")
        if suffix=='mkv':
            assert page.evaluate("left.src===right.src && left.src.includes('/api/playback/')")
            page.click('#cc')
            wait("Array.from(right.textTracks).some(t=>t.mode==='showing'&&t.cues?.length)")
            page.click('#local');wait("!busy&&paired&&!!enc")
            assert page.is_visible('#verified')
            expected=hashlib.sha256(file.read_bytes()).hexdigest()
            assert page.evaluate("Array.from(enc.main.hash,x=>x.toString(16).padStart(2,'0')).join('')")==expected
            path=work/'saved.odrm'
            with page.expect_download() as dl:page.click('#saveMovie')
            dl.value.save_as(path)
            assert b'LOCAL-CAPTION' not in path.read_bytes()
            page.click('#keyButton');page.wait_for_selector('#openMovie:enabled')
            page.set_input_files('#movieFile',str(path));page.wait_for_selector('#playSaved')
            assert page.evaluate("document.getElementById('savedPlayback').videoWidth===320")
            page.click('#playSaved .close')
            print('MKV SHA-256, carrier recovery and saved playback passed',flush=True)
        print(suffix,codec,'preview passed',flush=True)
    assert not bad,bad
    browser.close()
