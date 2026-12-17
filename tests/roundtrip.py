"""End-to-end browser test. Network calls to any real provider are disabled."""
import argparse
import os
os.environ.pop('cf_key',None)
os.environ.pop('CF_ACCOUNT_ID',None)
os.environ.pop('OWNER_ORIGIN',None)
from pathlib import Path
import shutil,sys,threading,socket,tempfile,time,subprocess
from types import SimpleNamespace
from contextlib import contextmanager
from playwright.sync_api import sync_playwright
import uvicorn
checkout = Path(__file__).resolve().parent.parent


def screenshot(subject, name, **options):
    # Generated links stay out of the source checkout in normal test runs.
    folder = os.getenv("UI_SCREENSHOTS")
    if folder:
        subject.screenshot(path=str(Path(folder) / name), **options)


arguments = argparse.ArgumentParser(description=__doc__)
arguments.add_argument("--owner-tree", type=Path, default=checkout, help="Trusted local source to run as owner")
arguments.add_argument("--watch-tree", type=Path, default=checkout, help="Trusted local source to build as recipient")
paths = arguments.parse_args()
root, watch_tree = paths.owner_tree.resolve(), paths.watch_tree.resolve()
if not (root / "server.py").is_file() or not (watch_tree / "viewer/build.py").is_file():
    arguments.error("Both trees must contain prepared source checkouts.")
sys.path.insert(0,str(root))
sock=socket.socket()
sock.bind(('127.0.0.1',0))
port=sock.getsockname()[1]
os.environ['PORT']=str(port)
import stream,server,transport
from fastapi.testclient import TestClient
uid='1'*32
calls=[]
uploads=[]
fixtures={}
loc='https://customer-test.cloudflarestream.com/'
upload='https://upload.videodelivery.net/test'
class Intercept:
    @staticmethod
    def request(method,url,**kw):
        tail=url.split('/stream/')[1]
        calls.append((method,tail))
        if tail=='direct_upload' and method=='POST':
            assert kw['json']['requireSignedURLs'] is True and kw['json']['maxDurationSeconds']<=62
            assert kw['json']['meta']['name'].startswith('odrm-test-')
            r=dict(uid=uid,uploadURL=upload)
        elif tail==uid and method=='GET':
            r=dict(uid=uid,requireSignedURLs=True,readyToStream=bool(uploads),
                status={'state':'ready' if uploads else 'pendingupload','pctComplete':100 if uploads else 0},
                playback=dict(hls=loc+uid+'/manifest/video.m3u8'))
        elif tail==uid+'/token' and method=='POST':
            ttl=kw['json']['exp']-time.time()
            assert 0<ttl<=3600
            r={'token':'fake.viewer.signature' if ttl>601 else 'mock-read-permit'}
        else:raise AssertionError('Unexpected endpoint')
        return SimpleNamespace(status_code=200,json=lambda:dict(success=True,result=r))
    @staticmethod
    def post(url,files,**kw):
        assert url==upload and not uploads and 'headers' not in kw
        assert calls==[('POST','direct_upload'),('GET',uid)]
        assert files['file'][0].startswith('odrm-test-')
        data=files['file'][1].read()
        assert b'ftyp' in data and b'soun' not in data[:1024]
        uploads.append(len(data))
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'carrier.mp4';path.write_bytes(data)
            probe=subprocess.check_output(['ffprobe','-v','error','-show_entries','stream=codec_type','-of','csv=p=0',str(path)])
            assert probe.strip()==b'video'
            master='#EXTM3U\n'
            for h,w in ((1080,1920),(360,640)):
                fp=Path(tmp)/f'{h}.mp4'
                # Force several independently decodable segments in a tiny fixture.
                from unittest.mock import patch
                settings=transport.ENC[:]
                for opt in ('-g','-keyint_min'):settings[settings.index(opt)+1]='30'
                with patch.object(transport,'ENC',settings):transport.local_pass(path,fp,w,h)
                media=fp.read_bytes()
                at=media.index(b'moof')-4
                fixtures[f'{h}/init.mp4']=media[:at]
                playlist='#EXTM3U\n#EXT-X-MAP:URI="init.mp4"\n'
                k=0
                while at<len(media):
                    nxt=media.find(b'moof',at+8)
                    end=len(media) if nxt<0 else nxt-4
                    fixtures[f'{h}/data{k}.m4s']=media[at:end]
                    playlist+=f'#EXTINF:1,\ndata{k}.m4s\n'
                    at=end;k+=1
                assert k>1
                fixtures[f'{h}/index.m3u8']=(playlist+'#EXT-X-ENDLIST\n').encode()
                master+=f'#EXT-X-STREAM-INF:BANDWIDTH=5000000,RESOLUTION={w}x{h}\n{h}/index.m3u8\n'
            fixtures['video.m3u8']=master.encode()
        return SimpleNamespace(status_code=201)
    @staticmethod
    @contextmanager
    def stream(method,url,**kw):
        prefix=loc+'mock-read-permit/manifest/'
        assert url.startswith(prefix) and 'headers' not in kw
        data=fixtures[url[len(prefix):]]
        yield SimpleNamespace(is_redirect=False,status_code=200,iter_bytes=lambda size:[data])

stream.httpx=Intercept
stream.enabled=lambda:True
# Dummy application binding. There is no network-capable Stream client in the test.
os.environ['cf_key']='simulation'
stream.ACCOUNT='0'*32
uv=uvicorn.Server(uvicorn.Config(server.app,log_level='critical',access_log=False))
thread=threading.Thread(target=uv.run,kwargs={'sockets':[sock]},daemon=True)
thread.start()
while not uv.started:time.sleep(.05)
url=f'http://127.0.0.1:{port}'
def test_share(browser,owner,expected,check_import=False):
    """Run only against local synthetic responses, including the viewer origin."""
    import secrets,json
    from urllib.parse import urlsplit
    owner.click('#shareStream')
    if check_import:
        # No owner key, no viewing-key export and no navigation to the signed URL.
        before=len(calls)
        owner.click('#encryptedMode')
        assert owner.is_hidden('#viewerPassFields') and len(calls)==before
        owner.evaluate("""()=>{
            window.restoreTemporary=enc.temporary
            enc.temporary=null
            window.testClipboard=[]
            Object.defineProperty(navigator,'clipboard',{configurable:true,
                value:{writeText:async s=>{window.testClipboard.push(s)}}})
        }""")
        owner.click('#issueLink')
        owner.wait_for_selector('#issuedLink',timeout=10000)
        player=loc+'fake.viewer.signature/iframe'
        manifest=loc+'fake.viewer.signature/manifest/video.m3u8'
        assert owner.input_value('#issuedLink')==player and 'Expires' in owner.inner_text('#shareExpiry')
        assert calls[before:]==[('GET',uid),('POST',uid+'/token')]
        owner.click('#copyLink')
        owner.click('#hlsOutput summary')
        assert owner.input_value('#issuedHls')==manifest
        owner.click('#copyHls')
        assert owner.evaluate('testClipboard')==[player,manifest]
        assert owner.evaluate("!JSON.stringify([localStorage,sessionStorage]).includes('fake.viewer.signature')")
        screenshot(owner.locator('#shareCard'), 'share-encrypted.png')
        owner.evaluate("""()=>{
            enc.temporary=window.restoreTemporary
            delete window.restoreTemporary
            delete navigator.clipboard
            delete window.testClipboard
        }""")
        owner.click('#watchMode')
        assert owner.is_hidden('#shareOutput') and owner.input_value('#issuedLink')==owner.input_value('#issuedHls')==''
        print('Encrypted-only signed player and HLS URLs, clipboard and key isolation passed.',flush=True)
    owner.click('#issueLink')
    owner.wait_for_selector('#issuedLink',timeout=10000)
    link=owner.input_value('#issuedLink')
    assert link.startswith('https://') and '#watch=' in link
    origin=link.split('/#')[0]
    assert 'simulation' not in link
    assert owner.evaluate("""async()=>{
        const v=await Viewer.fromLink(document.querySelector('#issuedLink').value)
        return !v.detail.key.extractable&&v.detail.key.usages.join()==='decrypt'&&v.params.height===api.state.height
    }""")
    with tempfile.TemporaryDirectory() as folder:
        site=Path(folder)/'public'
        subprocess.run([sys.executable,str(watch_tree/'viewer/build.py'),str(site)],check=True,stdout=subprocess.DEVNULL)
        context=browser.new_context(viewport={'width':1040,'height':830},accept_downloads=True)
        violations=[];media=[]
        def route(r):
            req=r.request
            if req.url.startswith(url+'/'):
                if req.url.endswith('/api/config'):
                    r.fulfill(json=dict(csrf=server.csrf,limit=transport.LIMIT,singleLimit=transport.SINGLE_LIMIT,hosted=False,
                        enabled=False,source='none',hint='',revision='local'));return
                if '/api/' in req.url:violations.append('unexpected recipient API request');r.abort();return
                r.continue_();return
            if req.url.startswith(origin+'/'):
                path=urlsplit(req.url)
                if path.query or req.method!='GET':violations.append('unexpected site request')
                name=path.path[1:] or 'index.html'
                if '/' in name or not (site/name).is_file():r.abort();return
                mime={'.mjs':'text/javascript','.js':'text/javascript','.woff2':'font/woff2'}.get(Path(name).suffix)
                r.fulfill(path=str(site/name),**({'content_type':mime} if mime else {}));return
            prefix=loc+'fake.viewer.signature/manifest/'
            if req.url.startswith(prefix) and req.url[len(prefix):] in fixtures:
                name=req.url[len(prefix):]
                if any(k in req.headers for k in ('authorization','cookie','referer')):violations.append('unexpected request headers')
                media.append(name)
                r.fulfill(body=fixtures[name],content_type='application/vnd.apple.mpegurl' if name.endswith('.m3u8') else 'video/mp4',
                    headers={'Access-Control-Allow-Origin':'*','Cache-Control':'no-store'});return
            violations.append('unrecognized request');r.abort()
        context.route('**/*',route)
        reader=context.new_page()
        def wait_ui(expr,timeout=12000):
            # No string eval in the viewer. Its content policy intentionally forbids it.
            for _ in range(timeout//100):
                if reader.evaluate(expr):return
                reader.wait_for_timeout(100)
            raise AssertionError((expr,violations,len(media),reader.locator('h1').first.inner_text()[:40]))
        reader.on('pageerror',lambda e:violations.append(e.name))
        reader.goto(link,wait_until='domcontentloaded')
        wait_ui("!document.getElementById('movie').hidden || document.getElementById('status').textContent.length>0",timeout=35000)
        assert reader.evaluate("document.getElementById('movie').videoHeight") == expected,(reader.inner_text('#status'),violations,len(media))
        assert not urlsplit(reader.url).fragment and len(media)>=4 and not violations
        wait_ui("document.getElementById('movie').currentTime>0",timeout=8000)
        print('One-click playback in an isolated, uncredentialed viewer passed',expected,flush=True)
        if check_import:
            screenshot(reader, 'watch-playing.png')
            reader.click('#another')
            screenshot(reader, 'watch-empty.png')
            reader.set_viewport_size({'width':375,'height':700})
            assert reader.evaluate("document.getElementById('entry').getBoundingClientRect().right<=innerWidth")
            screenshot(reader, 'watch-mobile.png')
            before=len(media)
            for case in ('expired','wrong'):
                bad=reader.evaluate("""([url,how])=>{
                    const x=url.split('#watch=')[1].replaceAll('-','+').replaceAll('_','/')
                    const d=Uint8Array.from(atob(x),s=>s.charCodeAt(0))
                    const h=JSON.parse(new TextDecoder().decode(d.slice(32)))
                    if(how==='expired')h.expires=1
                    else d[0]^=1
                    return location.origin+'/#watch='+Viewer.encode(Viewer.pack(d.slice(0,32),h))
                }""",[link,case])
                reader.fill('#link',bad);reader.click('#form button')
                wait_ui("document.getElementById('status').textContent.length>0",timeout=35000)
                assert reader.is_hidden('#movie')
                if case=='expired':assert len(media)==before and 'expired' in reader.inner_text('#status')
                else:assert 'authentication failed' in reader.inner_text('#status')
            owner.click('#keyMode')
            password=secrets.token_urlsafe(22)
            for field in ('#sharePass','#shareAgain'):owner.fill(field,password)
            backup=Path(folder)/'view.odrmkey'
            with owner.expect_download(timeout=10000) as take:owner.click('#issueLink')
            take.value.save_as(backup)
            signed=owner.input_value('#issuedLink')
            assert signed==loc+'fake.viewer.signature/manifest/video.m3u8'
            assert signed.encode() not in backup.read_bytes() and password.encode() not in backup.read_bytes()
            assert json.loads(backup.read_text())['format']=='odrm-stream-key-1'
            reader.set_viewport_size({'width':1200,'height':900})
            reader.goto(url)
            reader.wait_for_selector('#verified')
            assert not reader.evaluate('api.config.enabled||Vault.key||Vault.viewer')
            reader.click('#openStream')
            reader.fill('#linkInput',signed)
            reader.click('#manageViewer')
            reader.wait_for_selector('#importKey:enabled')
            reader.set_input_files('#keyFile',str(backup))
            reader.wait_for_selector('#unlockKey:visible:enabled')
            reader.fill('#keyPass','deliberately incorrect')
            reader.click('#unlockKey')
            reader.wait_for_selector('#keyStatus.warn')
            assert not reader.evaluate('Vault.viewer')
            reader.fill('#keyPass',password);reader.click('#unlockKey')
            wait_ui('!!Vault.viewer')
            assert reader.evaluate('!Vault.key && !Vault.id && !Vault.viewer.detail.key.extractable')
            reader.click('#preferences .close')
            assert reader.input_value('#linkInput')==signed
            before=len(media)
            reader.fill('#linkInput',signed.replace('fake.','wrong.'))
            reader.click('#readStream')
            reader.wait_for_selector('#openStatus.warn')
            assert len(media)==before and 'does not match' in reader.inner_text('#openStatus')
            reader.fill('#linkInput',signed);reader.click('#readStream')
            wait_ui("document.getElementById('playSaved').open||document.getElementById('openStatus').classList.contains('warn')",timeout=35000)
            assert reader.is_visible('#playSaved'),reader.inner_text('#openStatus')
            assert reader.evaluate("document.getElementById('savedPlayback').videoHeight")==expected
            reader.click('#playSaved .close')
            print('Expired link, wrong key, wrong passphrase and URL mismatch rejected. Separate-key import and playback passed.',flush=True)
        assert not violations,violations
        context.close()
    owner.click('#shareCard .close')
    owner.locator('#shareCard').wait_for(state='hidden')
    for _ in range(20):
        if not owner.input_value('#issuedLink') and not owner.input_value('#issuedHls'):break
        owner.wait_for_timeout(25)
    else:raise AssertionError('Closing the share window must clear both links.')

def exercise():
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True,executable_path=os.getenv('CHROMIUM') or shutil.which('chromium'))
        page=browser.new_page(viewport={'width':1350,'height':960})
        external=[];issues=[];packets=[]
        page.on('pageerror',lambda e:issues.append(e.name))
        def check(r):
            if not r.url.startswith((url+'/', 'blob:')):external.append(True)
        # Browser tooling omits Blob request bodies. Inspect bytes received by
        # the isolated server, after transport layout validation and before FFmpeg.
        encode=transport.make_carrier
        def capture(path,n,widths,cipher,progress,*,encoder,repair):
            assert encoder==('grid' if transport.grid_available() else 'classic')
            data=bytes(cipher)
            packets.append(len(data)==24*n*sum(widths) and b'orbit.mp4' not in data and b'ftyp' not in data[:60])
            return encode(path,n,widths,cipher,progress,encoder=encoder,repair=repair)
        transport.make_carrier=capture
        page.on('request',check)
        page.set_default_timeout(100000)
        def until(condition):
            for _ in range(800):
                if page.evaluate(condition):return
                page.wait_for_timeout(160)
            raise AssertionError(page.inner_text('#status'))
        # Capture only test-created Blob references. CSP intentionally disallows fetch(blob:).
        page.add_init_script("""(()=>{
   const objects=new Map(), create=URL.createObjectURL.bind(URL), revoke=URL.revokeObjectURL.bind(URL)
   URL.createObjectURL=blob=>{const u=create(blob);objects.set(u,blob);return u}
   URL.revokeObjectURL=u=>{objects.delete(u);revoke(u)}
   window.testBlob=url=>objects.get(url)
 })()""")
        page.goto(url)
        page.wait_for_selector('#verified')
        assert page.locator('#binding').inner_text()=='Stream configured'
        page.click('#toggle');page.wait_for_timeout(650)
        a,b=page.evaluate('[left.currentTime,right.currentTime]')
        assert a>.2 and abs(a-b)<.16
        page.click('#toggle');page.click('#frame')
        assert page.is_visible('#viewer')
        page.click('#viewer .close')
        page.select_option('#audio','right')
        assert page.evaluate('left.muted&&!right.muted')
        page.click('#restart')
        page.select_option('#speed','1.5')
        page.set_input_files('#file',str(root/'static/orbit.mp4'))
        until('!busy && !paired && ready')
        page.click('#compactMode');until('!busy')
        page.fill('#start','1.2');page.press('#start','Tab')
        page.fill('#length','3');page.press('#length','Tab')
        page.select_option('#res','720')
        print('Testing the file picker, clip selection and local preflight',flush=True)
        page.click('#upload')
        until('document.querySelector("#confirm").open || document.querySelector("#notice").classList.contains("failed")')
        assert page.is_visible('#confirm'),page.inner_text('#status')
        assert page.evaluate('api.state.encoder===carrier') and page.evaluate('carrierName(carrier)') in page.inner_text('#summary')
        assert not uploads and not calls
        page.click('#confirm button.secondary')
        assert not uploads and page.is_visible('#verified')
        page.click('#upload')
        page.click('#send')
        until('!busy && (api.state?.attempted || document.querySelector("#notice").classList.contains("failed"))')
        assert page.is_visible('#verified'),page.inner_text('#status')
        assert page.inner_text('#blocks')=='3 / 3' and page.evaluate('right.videoHeight')==720
        print('Simulated signed Stream upload and top-rendition recovery passed',flush=True)
        test_share(browser,page,720,True)
        page.click('#showCipher')
        page.wait_for_selector('#cipherPane',timeout=15000)
        until('playing && !cipher.paused && cipher.muted && cipher.videoHeight===1080')
        assert page.evaluate('cipher.src.startsWith("blob:")')
        screenshot(page, 'encrypted-playback.png', full_page=True)
        page.wait_for_timeout(630)
        assert page.evaluate('cipher.currentTime>.25 && Math.abs((left.currentTime-start)-cipher.currentTime)<.19 && Math.abs(right.currentTime-cipher.currentTime)<.19')
        page.keyboard.press('Escape')
        assert page.is_hidden('#cipherPane') and page.evaluate('!playing')
        print('Three-way synchronization, direct encrypted playback and escape passed',flush=True)
        page.select_option('#rendition','360')
        until('!busy')
        assert page.evaluate('right.videoHeight')==144 and page.is_visible('#verified')
        test_share(browser,page,144)
        page.click('#frame');page.click('#filmFromStill')
        page.wait_for_selector('#cipherPane',timeout=10000)
        until('cipher.videoHeight===360 && playing && !cipher.paused')
        page.wait_for_timeout(570)
        a,b=page.evaluate('[left.currentTime,right.currentTime]')
        assert a>1.4 and abs(a-1.2-b)<.18,(a,b)
        page.click('#toggle')
        page.evaluate("document.querySelector('#seek').value=1.6;document.querySelector('#seek').dispatchEvent(new Event('input'))")
        page.wait_for_timeout(200)
        assert abs(page.evaluate('left.currentTime-right.currentTime')-1.2)<.12
        page.click('#checkStatus')
        until('!busy')
        assert page.is_visible('#verified') and page.evaluate('right.videoHeight')==720
        assert len(uploads)==1 and packets==[True] and not external and not issues,(uploads,packets,external,issues)
        print('Fallback, seek, audio, private reload and no duplicate uploads passed',flush=True)
        page.click('#restore');until('!busy && paired && example')
        assert not server.jobs
        uploads.clear();calls.clear();packets.clear()
        with tempfile.TemporaryDirectory() as temp:
            # A saved nonextractable root must be able to issue a movie-specific watch link too.
            import secrets
            page.click('#keyButton')
            page.wait_for_selector('#generateKey:enabled')
            password=secrets.token_urlsafe(20)
            for entry in ('#keyPass','#keyAgain'):page.fill(entry,password)
            page.click('#generateKey')
            until('!!Vault.id')
            assert page.evaluate('!Vault.key.extractable')
            page.click('#preferences .close')
            source=Path(temp)/'moving.mp4'
            subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','testsrc2=size=640x360:rate=24:duration=2',
                '-f','lavfi','-i','sine=frequency=530:duration=2','-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac',str(source)],check=True)
            page.set_input_files('#file',str(source))
            until('ready && !busy && !!selected')
            page.click('#targetMode');page.locator('#target').fill('95');page.click('#previewPlan');until('!busy')
            assert page.evaluate('previewing && !analysis.muted && analysis.hasAudio && !enc'),page.inner_text('#status')
            assert not packets and not uploads and not calls
            page.click('#upload');until('!busy')
            assert page.is_visible('#confirm') and not uploads and not calls,page.inner_text('#status')
            assert page.evaluate('enc.single && !previewing && !enc.base && api.state.bytes > 0')
            assert 'no fallback' in page.inner_text('#summary')
            page.click('#send');until('!busy')
            assert page.is_visible('#verified') and len(uploads)==1 and packets==[True],page.inner_text('#status')
            assert page.evaluate('enc.main.length===payload() && api.state.report.layers.main.blocks===enc.n')
            assert page.evaluate("""async()=>{
                const raw=new Uint8Array(await (await api.call('data')).arrayBuffer()), key=await crypto.subtle.generateKey({name:'AES-GCM',length:256},false,['decrypt'])
                try{await recoverMovie(raw,{...enc.main,key},enc.n);return false}catch{}
                raw[0]^=1
                try{await recoverMovie(raw,enc.main,enc.n);return false}catch{}
                return true
            }""")
            page.click('#checkStatus');until('!busy')
            assert page.is_visible('#verified') and len(uploads)==1
            print('Scored preview, audio, signed-only single-layer simulation, tamper rejection and wrong key passed',flush=True)
            test_share(browser,page,360)
            page.click('#restore');until('!busy && paired && example')
            page.set_input_files('#file',str(source))
            until('ready && !busy && !!selected')
            page.click('#targetMode');page.locator('#target').fill('100');page.click('#previewPlan');until('!busy')
            page.click('#local');until('!busy')
            assert page.is_visible('#verified') and page.evaluate("""async()=>{
                const a=new Uint8Array(await selected.arrayBuffer()),b=new Uint8Array(await testBlob(right.src).arrayBuffer())
                return a.length===b.length && a.every((x,i)=>x===b[i])
            }"""),page.inner_text('#status')
            assert len(uploads)==1 and packets==[True,True] and not issues and not external
            print('Exact file mode recovered every original byte locally',flush=True)
        browser.close()
try:
    with TestClient(server.app) as client:
        assert client.post('/api/prepare',content=b'bad').status_code==403
        assert client.get('/api/config',headers={'Origin':'https://untrusted.invalid'}).status_code==403
        assert client.post('/api/send',headers={'Origin':url,'X-ODRM':server.csrf,'X-Test':'arbitrary'}).status_code==404
        assert client.get('/server.py').status_code==404
    exercise()
finally:
    uv.should_exit=True
    thread.join(3)
