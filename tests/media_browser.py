"""Run against an unconfigured localhost server. All source files are synthetic."""
import json, os, shutil, tempfile, secrets, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright
from native_media import fixture
import media
base='http://127.0.0.1:'+os.getenv('PORT','8765')
with tempfile.TemporaryDirectory() as folder, sync_playwright() as p:
    folder=Path(folder)
    source=fixture(folder,'5120x2880',1)
    captions=folder/'other.vtt'
    captions.write_text('WEBVTT\n\n00:00:00.000 --> 00:00:00.900\nRUBY-SECRET-619\n')
    b=p.chromium.launch(headless=True,executable_path=os.getenv('CHROMIUM') or shutil.which('chromium'))
    page=b.new_page(viewport={'width':1366,'height':900},accept_downloads=True)
    page.set_default_timeout(20000)
    errors=[];requests=[];sent=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.on('dialog',lambda dialog:dialog.accept())
    def observe(r):
        if not r.url.startswith((base+'/', 'blob:')) or r.url.endswith(('/send','/check','/stream')):errors.append('unexpected request')
        if r.method=='POST':requests.append(r.url.rsplit('/',1)[-1])
        if r.url.endswith('/api/prepare'):sent.append(r.post_data_buffer)
    page.on('request',observe)
    page.add_init_script('''const original=URL.createObjectURL, objects=new Map();
        URL.createObjectURL=b=>{const u=original.call(URL,b);objects.set(u,b);return u}
        window.seenMovie=v=>objects.get(v.src);
        const send=window.fetch.bind(window)
        window.fetch=async (u,opt)=>{
          if(u==='/api/prepare')window.lastPacket=new Uint8Array(await new Blob([opt.body]).arrayBuffer())
          return send(u,opt)
        }''')
    def wait(expr='!busy',seconds=45):
        try:
            for _ in range(seconds*10):
                if errors:raise AssertionError(errors)
                if page.evaluate(expr):return
                page.wait_for_timeout(100)
            raise AssertionError(expr)
        except Exception:
            print('Failure',expr,page.inner_text('#status'),page.inner_text('#keyStatus'),errors,flush=True)
            raise
        assert not errors,errors
    def pick(file):
        page.set_input_files('#file',str(file))
        wait('!busy && selected && ready')
        assert page.get_attribute('#resolutionMode','aria-pressed')=='true' and page.input_value('#resolution')=='original'
        assert page.evaluate("['audioPolicy','subPolicy'].every(n=>document.getElementById(n).value==='encrypt')")
    def preview():
        page.click('#previewPlan');wait()
        assert page.is_visible('#preflightTag'),page.inner_text('#status')
    def check():
        page.click('#local');wait()
        assert page.is_visible('#verified'),page.inner_text('#status')
        assert page.evaluate('enc.main.length===payload()')
        if sent[-1] is None:sent[-1]=bytes(page.evaluate('Array.from(lastPacket)'))
        assert sent and all(x not in sent[-1] for x in (b'INDIGO-SECRET',b'RUBY-SECRET'))
    def save(name,button='#exportLocal'):
        path=folder/name
        with page.expect_download() as event:page.click(button)
        event.value.save_as(path);wait()
        data=path.read_bytes()
        assert data[:4]==b'ODR5' and b'INDIGO-SECRET' not in data and b'RUBY-SECRET' not in data
        return path
    def reopen(path):
        page.click('#keyButton')
        page.wait_for_selector('#openMovie:enabled')
        page.set_input_files('#movieFile',str(path))
        page.wait_for_selector('#playSaved')
    def cc(button='#cc',video='right',index=1):
        page.click(button)
        wait('''() => [...document.getElementById('''+json.dumps(video)+''').textTracks].some(t=>t.mode==='showing'&&t.cues?.length>0)''',10)
        assert page.inner_text(button).startswith('CC '+str(index)+'/'),page.inner_text(button)
    page.goto(base);page.wait_for_selector('#verified')
    assert not page.evaluate('api.config.enabled')
    assert page.evaluate('LocalMedia.local()')
    assert page.evaluate('LocalMedia.dimensions(4320,7680).some(([w,h])=>w===2160&&h===3840)')
    page.click('#keyButton');page.wait_for_selector('#generateKey:enabled')
    password=secrets.token_urlsafe(24)
    for f in ['#keyPass','#keyAgain']:page.fill(f,password)
    page.click('#generateKey');wait('!!Vault.id');page.click('#preferences .close')
    pick(source)
    assert page.evaluate('left.videoWidth===5120&&left.videoHeight===2880')
    assert '3840x2160' in page.locator('#resolution option').evaluate_all('els=>els.map(e=>e.value)')
    preview()
    assert not requests,requests
    check()
    assert page.evaluate('''async()=>{const actual=new Uint8Array(await seenMovie(right).arrayBuffer()),
        expected=new Uint8Array(await selected.arrayBuffer());return actual.length===expected.length&&actual.every((v,i)=>v===expected[i])}''')
    cc()
    print('5K original exact recovery, two audio tracks and CC passed',flush=True)
    page.click('#targetMode');page.locator('#target').fill('90')
    preview()
    assert page.evaluate('analysis.meter&&right.videoWidth===5120&&right.videoHeight===2880&&profile().low>=90')
    assert 'compares both pictures' in page.inner_text('#planText')
    print('5K VMAF comparison at reduced size with full resolution output passed',flush=True)
    page.click('#resolutionMode')
    page.select_option('#resolution','1920x1080')
    page.set_input_files('#sidecar',str(captions))
    preview()
    assert page.evaluate('right.videoHeight===1080&&profile().audio===2&&profile().subs===2')
    check();cc();cc(index=2)
    assert page.evaluate("Array.from(right.textTracks).some(t=>t.mode==='showing'&&t.cues[0].text.includes('RUBY-SECRET'))")
    page.click('#cc');assert page.inner_text('#cc')=='CC'
    print('5K to 1080p, two sound tracks, embedded and external encrypted captions passed',flush=True)
    page.click('#allMode');preview()
    assert page.evaluate('analysis.hasAudio && !profile().held && right.videoHeight===1080')
    cc();cc(index=2)
    page.click('#targetMode');page.locator('#target').fill('55')
    page.select_option('#resolution','640x360')
    page.click('#audioPolicy [data-value=clear]')
    assert page.is_disabled('#local')
    preview()
    assert page.evaluate('analysis.recipe===LocalMedia.id() && profile().low>=55 && !!LocalMedia.split(mode) && right.videoHeight===360')
    check();cc()
    print('Combined quality score, resize, audio and subtitles passed',flush=True)
    page.click('#audioPolicy [data-value=encrypt]')
    assert page.is_disabled('#local') and page.is_disabled('#exportLocal')
    page.click('#resolutionMode');page.select_option('#resolution','1920x1080')
    page.click('#audioPolicy [data-value=clear]');preview()
    assert page.is_visible('#clearNotice')
    assert page.evaluate('profile().clear.size>0&&profile().audio===2')
    check()
    assert b'ftyp' in sent[-1] and page.evaluate('api.state.clearAudio')
    data=page.evaluate("""async()=>Array.from(new Uint8Array(await (await api.call('film')).arrayBuffer()))""")
    carrier=folder/'retrieved.mp4';carrier.write_bytes(bytes(data))
    actual=media.inspect(carrier)
    assert len(actual['audio'])==2 and not actual['subtitle']
    archive=save('clear.odrm','#saveMovie')
    assert b'ftyp' in archive.read_bytes()
    reopen(archive);cc('#savedCC','savedPlayback');page.click('#playSaved .close')
    print('Clear audio present in retrieved carrier and saved file, subtitle confined to ciphertext',flush=True)
    page.click('#audioPolicy [data-value=remove]');page.click('#subPolicy [data-value=remove]');preview()
    assert page.evaluate('!profile().clear&&profile().audio===0&&profile().subs===0')
    check();assert not page.evaluate('api.state.clearAudio')
    assert b'ftyp' not in sent[-1]
    print('All audio and subtitle tracks removed',flush=True)
    padded=folder/'large.mp4'
    padded.write_bytes(source.read_bytes()+bytes(25_000_000))
    pick(padded);preview()
    assert page.is_enabled('#local') and page.is_enabled('#exportLocal')
    before=len(requests)
    large=save('large.odrm')
    assert len(requests)==before
    reopen(large)
    assert page.evaluate('''async()=>{const f=seenMovie(document.getElementById('savedPlayback')),
       d=async b=>new Uint8Array(await crypto.subtle.digest('SHA-256',await b.arrayBuffer())),
       a=await d(f),b=await d(selected);return f.size===selected.size&&a.every((x,i)=>x===b[i])}''')
    page.click('#playSaved .close')
    for path in [large,archive]:
        corrupt=folder/'bad.odrm';bad=bytearray(path.read_bytes());bad[-1]^=1;corrupt.write_bytes(bad)
        page.click('#keyButton');page.wait_for_selector('#openMovie:enabled')
        page.set_input_files('#movieFile',str(corrupt));wait("document.getElementById('keyStatus').classList.contains('warn')")
        assert not page.is_visible('#playSaved');page.click('#preferences .close')
    assert not errors,errors
    print('Large archive export and SHA-256 equality',padded.stat().st_size,large.stat().st_size,'bytes. Ciphertext and clear audio tampering rejected.',flush=True)
    for w in (1366,1024,768,390,320):
        page.set_viewport_size({'width':w,'height':900})
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),(w,page.evaluate('document.body.scrollWidth'))
    print('Desktop and mobile widths passed',flush=True)
    b.close()
