"""Single-user owner preview. All keys for the movie remain in the browser."""
from contextlib import nullcontext
import numpy as np
import shutil,json,os,time,secrets,threading,tempfile,re,logging,asyncio,subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit
from fastapi import FastAPI,Request
from fastapi.responses import FileResponse,JSONResponse,Response
import uvicorn
import stream, transport as t, media, watch, owner_admin
from transport import Problem

ROOT=Path(__file__).resolve().parent
BASE=ROOT/'static'
VENDOR=ROOT/'node_modules'
files={name:BASE/name for name in ('index.html','app.css','app.js','media-command.js','encode.js','client.js','plan.js','media.js','settings.js','keys.js','vault.js','share.js','viewer-core.js','receive.js','analyze.js','meter.wasm','vmaf-license.txt','orbit.mp4','restored.mp4','example.json','example.png','example-carrier.mp4','mark.svg','veil.svg')}
CODEC=ROOT/'codec'
files.update({name:CODEC/name for name in (
    'ffmpeg-command.js','ffmpeg-cli.js','ffmpeg-cli.wasm','codecs-source.zip',
    'worker-LICENSE.txt','ffmpeg-license.txt','codec-notices.txt','codec-build.json')})
files.update({
    'sha256-license.txt':VENDOR/'hash-wasm/LICENSE',
    'manrope-license.txt':VENDOR/'@fontsource-variable/manrope/LICENSE',
    'mono-license.txt':VENDOR/'@fontsource/ibm-plex-mono/LICENSE',
    'mono.woff2':VENDOR/'@fontsource/ibm-plex-mono/files/ibm-plex-mono-latin-500-normal.woff2',
    'manrope.woff2':VENDOR/'@fontsource-variable/manrope/files/manrope-latin-wght-normal.woff2'})
for module in (VENDOR/'mp4box/dist').glob('*.mjs'):
    if module.name.startswith(('mp4box.all.','styp-','rolldown-runtime-')):
        files[module.name]=module
files['sha256.js']=VENDOR/'hash-wasm/dist/sha256.umd.min.js'
files['mp4-license.txt']=VENDOR/'mp4box/LICENSE'
for module in ('sha2.js','_md.js','_u64.js','utils.js'):
    files[module]=VENDOR/'@noble/hashes'/module
files['noble-license.txt']=VENDOR/'@noble/hashes/LICENSE'
files['VEIL-license.txt']=ROOT/'LICENSE'
files['VEIL-scope.txt']=ROOT/'COVERED.txt'
files['notices.txt']=ROOT/'THIRD_PARTY.md'
PORT=int(os.getenv('PORT','3000'))
ORIGIN=os.environ.get('OWNER_ORIGIN','').rstrip('/')
ALLOWED={f'http://localhost:{PORT}',f'http://127.0.0.1:{PORT}'}
if ORIGIN:ALLOWED.add(ORIGIN)
csrf=secrets.token_hex(24)
app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
pool=ThreadPoolExecutor(max_workers=1)
lock=threading.RLock()
jobs={}
expires=3600
class Job:
    def __init__(self,n,widths,encoder='classic',repair=t.DEFAULT_REPAIR):
        self.n=n;self.widths=widths;self.repair=repair;self.head_size=t.START.size;self.ident=secrets.token_hex(20)
        self.tmp=media.TemporaryMedia(tempfile.TemporaryDirectory(prefix='odrm-'))
        self.path=Path(self.tmp.name)
        self.carrier=self.path/'encrypted.mp4'
        self.tus_url=None;self.direct_url=None;self.result=b'';self.poster=b'';self.uid=None;self.bound_account=None
        self.touched=time.time();self.attempted=False
        self.name='odrm-test-'+secrets.token_hex(4)
        self.state=dict(name=self.name,phase='working',mode='local',options=[1080,360],height=1080,progress=0,
            encoder=encoder,stage='Building '+encoder.title()+' carrier',bytes=0,received=0,report=None,error=None)
    @property
    def seconds(self):return t.duration(self.n,self.repair)
    @property
    def frames(self):return self.n*t.frame_count(self.repair)
    def update(self,**items):
        with lock:self.state.update(items);self.touched=time.time()
    def view(self):
        with lock:return dict(self.state,id=self.ident,repairFrames=self.repair,carrierSeconds=self.seconds,attempted=self.attempted,reserved=bool(self.uid),resumable=bool(self.tus_url or self.direct_url))

def cleanup():
    with lock:
        for k in list(jobs):
            j=jobs[k]
            if j.state['phase']!='working' and time.time()-j.touched>expires:
                del jobs[k];j.tmp.cleanup()

def cleaner():
    while True:
        time.sleep(60)
        media.retry_retired()
        cleanup()
        media.expire_previews()
threading.Thread(target=cleaner,daemon=True).start()

def work(job,action,cipher=None,height=None,clear=None):
    out=job.path/'rendition.mp4'
    try:
        if action=='prepare':
            data=np.memmap(cipher,mode='r',dtype=np.uint8,offset=job.head_size)
            # With Grid the simulated rendition takes most of the local check.
            built=6 if job.state['encoder']=='grid' else 64
            try:t.make_carrier(job.carrier,job.n,job.widths,data,lambda p:job.update(progress=int(built*p)),
                               encoder=job.state['encoder'],repair=job.repair)
            finally:del data;cipher.unlink(missing_ok=True)
            if clear:t.add_audio(job.carrier,clear,job.seconds)
            job.update(bytes=job.carrier.stat().st_size,clearAudio=bool(clear))
            height=1080
        if action=='send':
            # Keep the local rendition intact until Cloudflare accepts the reservation.
            job.update(stage='Confirming private playback',mode='stream')
            stream.publish(job)
            job.update(options=[],height=None,report=None,received=0)
        if action in ('send','check','stream'):
            w,h=stream.download(job,out,height,initial=action!='stream')
        else:
            w,h=(1920,1080) if height==1080 else (640,360)
            begin=built if action=='prepare' else 0
            job.update(stage='Simulating a video transcode',height=h,mode='local',progress=begin)
            t.local_pass(job.carrier,out,w,h,lambda frame:job.update(
                stage=f'Simulating a video transcode · {min(job.seconds,frame/30):.1f} of {job.seconds:.1f} s',
                progress=begin+min(75-begin,int((76-begin)*frame/job.frames))))
        job.update(stage='Recovering encrypted blocks',progress=76,received=out.stat().st_size)
        job.poster=t.thumbnail(out)
        report,job.result=t.extract(out,w,h,job.n,job.widths,lambda p:job.update(progress=76+int(23*p)),job.path/'verified.bin',repair=job.repair)
        job.update(report=report,height=h,phase='ready',stage='Ready for authentication',progress=100)
    except stream.AccessDenied as e:
        with lock:
            if action=='send' and not job.uid:
                # Only an explicit reservation denial allows this same
                # preparation to be confirmed again without a duplicate.
                job.attempted=False
                job.bound_account=None
                job.state.update(mode='local',phase='ready',progress=100,stage='Upload declined')
            else:
                job.state.update(phase='failed',options=[],height=None)
            job.state.update(error=str(e),deniedRevision=stream.revision)
            job.touched=time.time()
    except Problem as e:job.update(phase='failed',error=str(e))
    except OSError:job.update(phase='failed',error='Check available temporary storage and file access, then try again.')
    except Exception:job.update(phase='failed',error='This run stopped during '+job.state['stage'].lower()+'. Use the same test to check again when possible.')

def error(msg,code=400):return JSONResponse({'error':msg},status_code=code)

@app.middleware('http')
async def guard(request,call):
    if request.url.path.startswith('/api/'):
        origin=request.headers.get('origin')
        if not ORIGIN and request.headers.get('host','') not in (f'127.0.0.1:{PORT}',f'localhost:{PORT}','testserver'):
            return error('Open the app on its loopback address.',403)
        if (origin and origin not in ALLOWED) or request.headers.get('sec-fetch-site','same-origin') not in ('same-origin','none'):
            return error('Open the owner preview directly in your browser.',403)
        if request.method=='POST' and (not origin or not secrets.compare_digest(request.headers.get('x-odrm',''),csrf)):
            return error('Reload the owner preview to refresh this session.',403)
    try:res=await call(request)
    except Exception:return error('The app could not complete this operation.',500)
    res.headers.update({'X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer',
        'Content-Security-Policy':"default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; style-src 'self' 'unsafe-inline'; worker-src 'self' blob:; img-src 'self' blob: data:; media-src 'self' blob:; connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'self' https://chatgpt.com https://*.chatgpt.com",
        'Cache-Control':'private, max-age=86400' if request.url.path.endswith(('.woff2','meter.wasm')) else 'no-store'})
    if request.url.path=='/ffmpeg-command.js':
        res.headers['Content-Security-Policy']="default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; connect-src 'self'; worker-src 'none'"
    # Only the dedicated reader worker fetches signed media from Stream.
    if request.url.path=='/receive.js':
        res.headers['Content-Security-Policy']="default-src 'none'; script-src 'self'; connect-src https://cloudflarestream.com https://*.cloudflarestream.com https://videodelivery.net https://*.videodelivery.net"
    if request.url.path=='/admin' or request.url.path.startswith('/admin/'):
        res.headers['Content-Security-Policy']="default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; media-src blob:; font-src 'self'; connect-src 'self'; base-uri 'none'; object-src 'none'; form-action 'none'; frame-ancestors 'self'"
        res.headers['X-Frame-Options']='SAMEORIGIN'
    return res

@app.get('/api/config')
async def config(req:Request):
    with lock:
        return dict(csrf=csrf,limit=t.LIMIT,singleLimit=t.SINGLE_LIMIT,defaultRepairFrames=t.DEFAULT_REPAIR,hosted=bool(ORIGIN),
                    admin=owner_admin.allowed(req,PORT,ORIGIN),gridAvailable=t.grid_available(),**stream.settings())

@app.post('/api/settings')
async def change_settings(req:Request):
    if req.headers.get('content-type','').split(';')[0]!='application/json':
        return error('Use Settings to configure Stream.',415)
    data=bytearray()
    async for chunk in req.stream():
        if len(data)+len(chunk)>2048:return error('Settings payload too large.',413)
        data.extend(chunk)
    try:params=json.loads(data)
    except (ValueError,UnicodeError,RecursionError):return error('Invalid settings format.')
    if not isinstance(params,dict):return error('Use the Settings form.')
    if params=={'reset':True}:
        value=None
    else:
        acct=params.get('account')
        token=params.get('token')
        if not isinstance(acct,str) or not re.fullmatch('[0-9A-Fa-f]{32}',acct.strip()):
            return error('Enter the 32-character Cloudflare account ID.')
        if not isinstance(token,str) or not re.fullmatch(r'[!-~]{12,512}',token.strip()):
            return error('Enter a Stream API token without spaces.')
        value=(acct.strip().lower(),token.strip())
    changed='The connection changed in another tab. Reopen Settings and try again.'
    active='Wait for the active Stream test to finish before changing the connection.'
    with lock:
        revision=stream.revision
        if req.headers.get('x-connection',revision)!=revision:return error(changed,409)
        if connection_busy():return error(active,409)
    if value:
        try:await asyncio.to_thread(stream.verify_connection,*value)
        except stream.AccessDenied as exc:return error(str(exc),403)
        except Problem as exc:return error(str(exc),502)
    # A different tab can change the session or start a transfer during verification.
    with lock:
        if revision!=stream.revision:return error(changed,409)
        if connection_busy():return error(active,409)
        stream.configure(value)
        return stream.settings()

def local_editor(req):
    return not ORIGIN and req.client and req.client.host in ('127.0.0.1','::1') and req.headers.get('origin') in ALLOWED

watch.install(app,PORT,local_editor,ORIGIN)

@app.post('/api/media')
async def media_edit(req:Request):
    if not local_editor(req):return error('Media editing requires the local app.',403)
    return await media.media_response(req)

@app.api_route('/api/playback/{key}/{part}',methods=['GET','HEAD'])
async def local_playback(key:str,part:str,req:Request):
    if ORIGIN or not req.client or req.client.host not in ('127.0.0.1','::1'):
        return error('Playback copies stay on this computer.',403)
    if not re.fullmatch('[a-f0-9]{48}',key) or not re.fullmatch(r'play\.mp4|[0-9]+\.vtt',part):
        return error('Unknown preview.',404)
    response=media.preview_response(key,part)
    if response is None:return error('This preview expired. Choose the file again.',404)
    return response

@app.post('/api/playback/{key}/close')
async def close_playback(key:str,req:Request):
    if not local_editor(req):return error('Playback copies stay on this computer.',403)
    media.forget_preview(key)
    return {'ok':True}

# Only an explicit local request can create a shareable, short-lived playback URL.
share_lock=asyncio.Lock()

def connection_busy():
    return share_lock.locked() or any(j.state['phase']=='working' and j.attempted for j in jobs.values())

admin_console=owner_admin.Console(lock,jobs,connection_busy)
owner_admin.install(app,base=BASE,port=PORT,hosted=ORIGIN,controller=admin_console,error=error)

@app.post('/api/share')
async def issue_share(req:Request):
    if not local_editor(req) or req.headers.get('x-confirm')!='share-stream':
        return error('Create a link in the desktop app.',403)
    with lock:
        j=jobs.get(req.headers.get('x-test',''))
        if not j or not j.attempted or not j.uid or j.state['phase']!='ready' or j.state['mode']!='stream':
            return error('Open a verified Stream result first.',409)
        if not stream.enabled() or j.bound_account!=stream.account() or req.headers.get('x-connection')!=stream.revision:
            return error('Restore the original Stream connection in Settings.',409)
        uid=j.uid
    if share_lock.locked():return error('Another sharing request is in progress.',409)
    async with share_lock:
        try:return await asyncio.to_thread(stream.share_link,uid)
        except Problem as e:return error(str(e))
        except Exception:return error('Unable to create a signed link for this video.',502)

@app.post('/api/{action}')
async def execute(action:str,req:Request):
    if action not in ('prepare','status','data','photo','film','send','check','stream','local','forget'):return error('Unknown action',404)
    if action=='prepare':
        # Older clients use Classic. Only a fixed, installed helper can be selected.
        try:encoder=t.check_encoder(req.headers.get('x-encoder','classic'))
        except Problem as exc:return error(str(exc))
        extra=req.headers.get('x-clear-audio','0')
        size=req.headers.get('content-length','')
        if not extra.isdecimal() or not size.isdecimal():return error('Missing or invalid request size.',411)
        extra=int(extra);size=int(size)
        if extra and not local_editor(req):return error('Separate audio needs the local app.',403)
        split=size-extra
        if not t.START.size<=split<=t.START.size+1+24*t.LIMIT*sum(t.CAP):
            return error('Invalid encrypted payload or more than 36,000 carrier seconds for one Stream upload.',413)
        cleanup()
        with lock:
            if any(j.state['phase']=='working' for j in jobs.values()):return error('A video is processing. Wait for the current job to finish.',409)
            j=Job(0,(0,0),encoder)
            jobs[j.ident]=j
        submitted=False
        try:
            if size>shutil.disk_usage(j.path).free:return error('Insufficient temporary storage for the encrypted video.',507)
            path=j.path/'payload'
            clear=j.path/'audio.m4a' if extra else None
            count=0
            with path.open('w+b') as dest, (clear.open('w+b') if clear else nullcontext()) as audio:
                async for chunk in req.stream():
                    if count+len(chunk)>size:return error('Unexpected upload length.')
                    take=max(0,split-count)
                    dest.write(chunk[:take])
                    if len(chunk)>take:audio.write(chunk[take:])
                    count+=len(chunk)
                if count!=size:return error('Incomplete encrypted upload.')
                dest.seek(0)
                j.n,j.widths,j.repair,j.head_size=t.layout_info(dest.read(t.START.size+1),split)
                if audio:
                    audio.seek(4)
                    if j.widths[1] or audio.read(4)!=b'ftyp':return error('Invalid separate audio.')
            pool.submit(work,j,action,path,None,clear)
            submitted=True
            return j.view()
        except Problem as exc:return error(str(exc))
        except OSError:return error('Cannot save the temporary upload. Check free disk space.',507)
        finally:
            if not submitted:
                with lock:jobs.pop(j.ident,None)
                j.tmp.cleanup()
    with lock:
        j=jobs.get(req.headers.get('x-test',''))
        if not j:return error('This test expired. Choose the video again to start fresh.',404)
        j.touched=time.time()
        if action=='status':return j.view()
        if j.state['phase']=='working':return error('A test is still running.',409)
        if action=='forget':
            del jobs[j.ident];j.tmp.cleanup()
            return dict(ok=True)
        if action in ('data','photo','film'):
            if j.state['phase']!='ready':return error('No rendition is ready.',409)
            if action=='film':
                # The owner requests only the current job's retrieved media. No
                # access credentials, live manifests or account URLs leave the server.
                path=j.path/'rendition.mp4'
                if not path.is_file() or path.stat().st_size!=j.state['received']:
                    return error('Please reload this rendition before watching it.',409)
                return j.tmp.response(path,'video/mp4')
            if action=='data':return j.tmp.response(j.result,'application/octet-stream')
            return Response(j.poster,media_type='image/png')
        if any(item.state['phase']=='working' for item in jobs.values()):return error('A different test is processing.',409)
        height=None
        if action in ('stream','check') and (not stream.enabled() or stream.account()!=j.bound_account):
            return error('Restore the Cloudflare account that owns this test in Settings.',409)
        if action=='send':
            if not stream.enabled():return error('Add a Stream connection in Settings or use the local test.')
            if req.headers.get('x-connection')!=stream.revision:
                return error('The Stream connection changed. Refresh the connection in Settings and review the upload again.',409)
            if j.state.get('clearAudio') and req.headers.get('x-confirm-audio')!='unencrypted':
                return error('Confirm the unencrypted sound before uploading.',409)
            if req.headers.get('x-confirm')!='private-upload' or j.attempted or j.state['phase']!='ready' or not j.state['bytes']:
                return error('This upload was already requested or has not passed preparation.',409)
            j.bound_account=stream.account();j.attempted=True
        elif action=='check':
            if not j.uid:return error('No reservation to check.')
        else:
            if action!=j.state['mode']:return error('The requested mode does not match this test.')
            try:height=int(req.headers.get('x-height','0'))
            except ValueError:return error('Unknown rendition.')
            if height not in j.state['options']:return error('Unavailable resolution.')
        j.update(phase='working',stage='Starting',progress=0,error=None,deniedRevision=None)
        if action!='send':
            j.update(report=None,received=0)
            j.result=b'';j.poster=b''
        pool.submit(work,j,action,None,height)
        return j.view()

@app.get('/')
async def home():return FileResponse(BASE/'index.html')
@app.get('/{name}')
async def asset(name:str):
    if name not in files or not files[name].is_file():return error('Unknown file.',404)
    ctype='application/javascript' if name.endswith('.mjs') else 'application/wasm' if name.endswith('.wasm') else None
    if name.endswith('.txt'):ctype='text/plain'
    return FileResponse(files[name],media_type=ctype,filename=name if name=='codecs-source.zip' else None)

if __name__=='__main__':
    if not all(p.is_file() for p in files.values() if VENDOR in p.parents):raise SystemExit('Run npm ci --ignore-scripts first.')
    if not all(p.is_file() for p in files.values() if CODEC in p.parents):raise SystemExit('Prepare the browser encoder and source bundle. See packaging/BUILD.md.')
    uvicorn.run(app,port=PORT,host='0.0.0.0' if ORIGIN else '127.0.0.1',access_log=False,log_level='critical')
