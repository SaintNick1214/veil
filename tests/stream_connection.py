"""Local-only Stream checks. No real credentials, account requests or assets."""
import os,sys,secrets,threading,time,tempfile,socket,shutil,hashlib,json
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import patch

for key in ('cf_key','CF_ACCOUNT_ID','OWNER_ORIGIN'):
    os.environ.pop(key,None)
sock=socket.socket()
sock.bind(('127.0.0.1',0))
port=sock.getsockname()[1]
os.environ['PORT']=str(port)
origin=f'http://127.0.0.1:{port}'
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
import uvicorn,server,stream,transport
from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright

account='a'*32
other='b'*32
uid='c'*32
read_only='mock-read-only-value'
allowed='mock-read-edit-value'
invalid='mock-invalid-value'
upload_url='https://upload.videodelivery.net/synthetic'
base='https://api.cloudflare.com/client/v4/accounts/'+account+'/stream'

def response(code,result=None,**headers):
    return SimpleNamespace(status_code=code,headers=headers,json=lambda:dict(
        success=code==200,result=result,errors=[] if code==200 else [{'message':invalid}]))

class FakeStream:
    def __init__(self):
        self.verified=self.issued=self.sent=self.attempts=0
        self.denial=None
        self.movie=None
    def request(self,method,url,headers,**kw):
        assert not kw['follow_redirects']
        auth=headers['Authorization']
        assert auth.startswith('Bearer ')
        if url==base+'/storage-usage':
            assert method=='GET' and 'json' not in kw
            self.verified+=1
            if auth in ('Bearer '+allowed,'Bearer '+read_only):
                return response(200,{'videoCount':0})
            return response(403)
        if url==base+'/direct_upload' or url==base+'?direct_user=true':
            assert method=='POST'
            self.attempts+=1
            if self.denial=='unknown':raise TimeoutError()
            if self.denial=='service':return response(503)
            if self.denial=='malformed':return response(200,{'uid':'invalid'})
            if auth=='Bearer '+read_only:return response(403 if url.endswith('direct_upload') else 401)
            assert auth=='Bearer '+allowed
            self.issued+=1
            if url==base+'?direct_user=true':
                return response(201,**{'stream-media-id':uid,'location':upload_url})
            assert kw['json']['requireSignedURLs']
            return response(200,dict(uid=uid,uploadURL=upload_url))
        if url==base+'/'+uid and method=='GET':
            if self.denial=='private':return response(403)
            return response(200,dict(uid=uid,requireSignedURLs=True,status={'state':'pendingupload'}))
        raise AssertionError('Unexpected provider route')
    def post(self,url,files,**kw):
        assert url==upload_url and 'headers' not in kw and not kw['follow_redirects']
        self.movie=files['file'][1].read()
        self.sent+=1
        if self.denial=='body':raise TimeoutError()
        return response(201)
    def download(self,job,path,requested,initial):
        assert initial and job.uid==uid
        if job.direct_url:stream.direct_send(job)
        assert self.movie==job.carrier.read_bytes()
        transport.local_pass(job.carrier,path,1920,1080)
        return 1920,1080

def backend():
    fake=FakeStream()
    with patch.object(stream,'httpx',fake),TestClient(server.app,base_url=origin) as client:
        def configure(token=allowed,**extra):
            return client.post('/api/settings',headers={'origin':origin,'X-ODRM':server.csrf,**extra},
                               json={'account':account,'token':token})
        assert configure('short').status_code==400 and not fake.verified
        ok=configure()
        assert ok.json()['enabled'] and allowed not in ok.text and account not in ok.text
        initial=stream.settings()
        bad=configure(invalid)
        assert bad.status_code==403 and invalid not in bad.text
        assert stream.settings()==initial and stream._token()==allowed
        assert configure(**{'X-Connection':'stale'}).status_code==409 and fake.verified==2
        for value in (response(429),response(302),response(502),response(200,None),TimeoutError()):
            with patch.object(fake,'request',side_effect=[value]):
                assert configure(invalid).status_code==502 and stream.settings()==initial
        def race(*args,**kwargs):
            stream.configure(None)
            return response(200,{})
        with patch.object(fake,'request',race):
            assert configure().status_code==409 and not stream.enabled()
        print('Account-scoped checks, sanitization, stale updates, outage and rollback passed.',flush=True)
        def prepared():
            j=server.Job(1,(4038,0),'grid')
            j.carrier.write_bytes(b'synthetic')
            j.result=j.path/'verified.bin'
            j.result.write_bytes(b'local')
            j.update(bytes=9,phase='ready',received=11,report={'frames':30},clearAudio=True)
            server.jobs[j.ident]=j
            return j
        def post(j,what='send',**extra):
            return client.post('/api/'+what,headers={'Origin':origin,'X-ODRM':server.csrf,'X-Test':j.ident,
               'X-Connection':stream.revision,'X-Confirm':'private-upload','X-Confirm-Audio':'unencrypted',**extra})
        def wait(j):
            for i in range(300):
                if j.view()['phase']!='working':return j.view()
                time.sleep(.01)
            raise AssertionError('worker stalled')
        for cutoff in (10,1):
            with patch.object(stream,'BASIC_UPLOAD',cutoff):
                j=prepared()
                stream.configure((account,read_only))
                assert post(j).status_code==200
                old=stream.revision
                state=wait(j)
                assert state['deniedRevision']==old and not state['attempted'] and not state['reserved']
                assert state['mode']=='local' and state['phase']=='ready' and state['report']=={'frames':30}
                assert post(j,'data').content==b'local'
                assert configure().status_code==200
                assert post(j,**{'X-Connection':old}).status_code==409
                assert post(j,**{'X-Confirm-Audio':''}).status_code==409
                assert post(j,**{'X-Confirm':''}).status_code==409
                fake.denial='private'
                assert post(j).status_code==200
                state=wait(j)
                assert state['reserved'] and state['resumable'] and state['attempted'] and state['phase']=='failed'
                assert upload_url not in str(state) and post(j).status_code==409
                counts=(fake.attempts,fake.issued,fake.sent)
                for connection in (None,(other,allowed)):
                    stream.configure(connection)
                    assert post(j,'check').status_code==409
                    assert post(j,'stream').status_code==409
                    assert (fake.attempts,fake.issued,fake.sent)==counts
                    assert j.bound_account==account and j.uid==uid
                stream.configure((account,allowed))
                if cutoff==10:
                    fake.denial='body'
                    assert post(j,'check').status_code==200
                    state=wait(j)
                    assert not state['resumable'] and state['reserved'] and fake.sent==1
                    assert post(j).status_code==409
                fake.denial=None
                assert post(j,'forget').status_code==200
        assert fake.issued==2 and fake.sent==1
        for failure in ('unknown','service','malformed'):
            fake.denial=failure
            j=prepared()
            assert post(j).status_code==200
            state=wait(j)
            assert state['attempted'] and not state['reserved'] and not state['deniedRevision']
            assert post(j).status_code==409
            assert post(j,'forget').status_code==200
        assert not server.jobs
        stream.configure(None)
        print('Direct and tus denials, stale approvals, clear audio, same-account resume and duplicate prevention passed.',flush=True)

def browser():
    fake=FakeStream()
    with patch.object(stream,'httpx',fake),patch.object(stream,'download',fake.download),\
         tempfile.TemporaryDirectory() as tmp,sync_playwright() as p:
        uv=uvicorn.Server(uvicorn.Config(server.app,log_level='critical',access_log=False))
        thread=threading.Thread(target=uv.run,kwargs={'sockets':[sock]},daemon=True)
        thread.start()
        while not uv.started:time.sleep(.05)
        b=p.chromium.launch(headless=True,executable_path=os.getenv('CHROMIUM') or shutil.which('chromium'))
        page=b.new_page(viewport={'width':1280,'height':860},accept_downloads=True)
        problems=[];requests=[]
        password=secrets.token_urlsafe(25)
        page.on('pageerror',lambda error:problems.append(error.name))
        def guard(r):
            req=r.request
            if req.url.startswith('blob:'):return r.continue_()
            if not req.url.startswith(origin+'/'):
                problems.append('external request')
                return r.abort()
            if password.encode() in (req.post_data_buffer or b''):problems.append('passphrase on wire')
            requests.append(req.url.removeprefix(origin))
            return r.continue_()
        page.route('**/*',guard)
        page.set_default_timeout(12000)
        def wait(expr):
            for _ in range(900):
                if problems:raise AssertionError(problems)
                if page.evaluate(expr):return
                page.wait_for_timeout(90)
            raise AssertionError((expr,page.inner_text('#connectionStatus'),page.inner_text('#status')))
        def credentials(value,save=False):
            page.fill('#accountId',account)
            page.fill('#streamToken',value)
            page.set_checked('#rememberConnection',save)
            if save:
                page.fill('#tokenPass',password)
                page.fill('#tokenAgain',password)
            page.click('#saveConnection')
            wait("!$('saveConnection').disabled")
            assert page.input_value('#streamToken')=='' and page.input_value('#tokenPass')==''
        def screenshot(label):
            if os.getenv('SNAP')=='1':
                (root/'build/stream-check').mkdir(parents=True,exist_ok=True)
                page.locator('#preferences').screenshot(path=str(root/'build/stream-check'/f'{label}.png'))
        page.goto(origin)
        page.wait_for_selector('#verified')
        page.click('#openSettings');page.wait_for_selector('#saveConnection:enabled')
        screenshot('new')
        credentials(invalid,True)
        assert page.is_visible('#connectionStatus.warn') and not stream.enabled()
        assert page.evaluate('localStorage.length===0')
        credentials(read_only)
        assert stream.enabled() and not page.evaluate('localStorage.length')
        assert 'verified' in page.inner_text('#connectionStatus')
        page.click('#preferences .close')
        # Enter through the real upload button. Preserve the exact prepared
        # bytes and the original nonextractable temporary key across a denial.
        page.set_input_files('#file',str(root/'static/restored.mp4'))
        wait('ready&&!busy&&!example')
        page.click('#upload')
        wait("$('confirm').open")
        job=next(iter(server.jobs.values()))
        original=hashlib.sha256(job.carrier.read_bytes()).digest()
        page.evaluate('window.firstKey=enc.temporary')
        page.click('#send')
        wait('!busy&&!!api.state?.deniedRevision')
        assert page.is_visible('#verified') and page.is_visible('#upload')
        assert 'Fix connection' in page.inner_text('#upload') and 'No video reserved' in page.inner_text('#context')
        assert fake.issued==fake.sent==0 and requests.count('/api/prepare')==1
        page.click('#upload')
        page.wait_for_selector('#saveConnection:enabled')
        credentials(allowed,True)
        assert fake.attempts==1 and fake.issued==0
        assert page.is_hidden('#savedConnection') and 'Review upload' in page.inner_text('#saveConnection')
        screenshot('saved')
        page.click('#saveConnection');page.wait_for_selector('#confirm')
        assert 'Retry upload' in page.inner_text('#upload')
        assert page.evaluate('paired&&enc.temporary===firstKey')
        page.click('#confirm button.secondary')
        page.click('#upload');page.wait_for_selector('#confirm')
        assert fake.attempts==1 and fake.issued==0
        page.click('#send')
        wait('!busy&&api.state?.attempted')
        assert page.is_visible('#verified') and page.is_hidden('#upload'),page.inner_text('#status')
        assert page.evaluate('api.state.mode==="stream"&&enc.temporary===firstKey')
        assert requests.count('/api/prepare')==1 and requests.count('/api/send')==2
        assert fake.attempts==2 and fake.issued==fake.sent==1 and hashlib.sha256(fake.movie).digest()==original
        print('Browser corrected a declined upload with one encode, two confirmations, one simulated asset and exact recovery.',flush=True)
        page.click('#restore');wait('!busy&&example')
        page.click('#openSettings');page.wait_for_selector('#saveConnection:enabled')
        stored=page.evaluate("localStorage.getItem('odrm-stream-connection-1')")
        for value in (allowed,read_only,invalid,password,account):
            assert value not in stored and value not in page.evaluate('JSON.stringify([api.config,sessionStorage,localStorage])')
        with page.expect_download() as file:page.click('#backupConnection')
        backup=Path(tmp)/'copy.odrmstream'
        file.value.save_as(backup)
        assert backup.read_text()==stored
        page.click('#switchConnection')
        page.once('dialog',lambda dialog:dialog.accept())
        credentials(invalid,True)
        assert page.is_visible('#connectionStatus.warn') and stream._token()==allowed
        assert page.evaluate("localStorage.getItem('odrm-stream-connection-1')")==stored
        page.click('#resetConnection');wait('!api.config.enabled')
        page.reload();page.wait_for_selector('#verified')
        assert not stream.enabled()
        page.click('#openSettings');page.wait_for_selector('#tokenUnlock:enabled')
        before=fake.verified
        page.fill('#tokenUnlock','wrong-passphrase')
        page.click('#saveConnection');wait("!$('saveConnection').disabled")
        assert not page.input_value('#tokenUnlock') and page.is_visible('#connectionStatus.warn')
        assert fake.verified==before and not stream.enabled()
        page.fill('#tokenUnlock',password)
        page.click('#saveConnection');wait("api.config.enabled&&!$('saveConnection').disabled")
        assert fake.verified==before+1 and stream._token()==allowed
        page.once('dialog',lambda dialog:dialog.accept())
        page.click('#forgetConnection')
        assert stream.enabled() and not page.evaluate('localStorage.length')
        page.click('#resetConnection');wait('!api.config.enabled')
        page.set_viewport_size({'width':375,'height':710})
        page.check('#rememberConnection')
        assert page.evaluate("$('preferences').scrollWidth<=$('preferences').clientWidth")
        screenshot('mobile')
        # The file is encrypted and authenticated. A changed byte must fail
        # before any credential is sent to the local service or provider.
        altered=json.loads(stored)
        altered['sealed']=('0' if altered['sealed'][0]!='0' else '1')+altered['sealed'][1:]
        tampered=Path(tmp)/'altered.odrmstream'
        tampered.write_text(json.dumps(altered))
        before=fake.verified
        page.set_input_files('#connectionFile',str(tampered))
        page.wait_for_selector('#tokenUnlock:enabled')
        page.fill('#tokenUnlock',password)
        page.click('#saveConnection');wait("!$('saveConnection').disabled")
        assert fake.verified==before and page.is_visible('#connectionStatus.warn')
        assert not stream.enabled() and not page.evaluate('localStorage.length')
        page.set_input_files('#connectionFile',str(backup))
        wait("!$('connectionStatus').textContent")
        page.fill('#tokenUnlock',password)
        page.click('#saveConnection');wait("api.config.enabled&&!$('saveConnection').disabled")
        assert page.evaluate("localStorage.getItem('odrm-stream-connection-1')")==stored
        assert page.evaluate("$('preferences').scrollWidth<=$('preferences').clientWidth")
        assert not problems
        print('Session-only, encrypted save, rejected replacement, restart, wrong password, forget, tamper check, import and mobile passed.',flush=True)
        b.close()
        uv.should_exit=True
        thread.join(3)

if __name__=='__main__':
    backend()
    browser()
