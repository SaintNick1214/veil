"""One private direct upload per explicit request. No account listing or deletes."""
import base64, shutil, os, re, time, logging, secrets, math
from urllib.parse import urljoin,urlsplit
import httpx
from transport import BASIC_UPLOAD, SINGLE_LIMIT, Problem

for logger in ('httpx','httpcore'):
    logging.getLogger(logger).disabled=True
ACCOUNT=os.environ.get('CF_ACCOUNT_ID','').strip()
TIMEOUT=httpx.Timeout(60,connect=15,write=150)

# The session override is process memory only. Access is serialized with job starts
# by the server lock and configuration is frozen during a provider operation.
_override=None
revision=secrets.token_hex(12)
def configure(value):
    global _override,revision
    _override=value
    revision=secrets.token_hex(12)

def account():return _override[0] if _override else ACCOUNT
def _token():return _override[1] if _override else os.environ.get('cf_key','').strip()
def enabled():return bool(_token() and re.fullmatch('[a-f0-9]{32}',account()))
def settings():
    return dict(enabled=enabled(),source='session' if _override else 'environment' if enabled() else 'none',
                hint=account()[-4:] if enabled() else '',revision=revision)

def require_url(url,upload=False):
    u=urlsplit(url)
    host=u.hostname or ''
    ok=(host in ('upload.videodelivery.net','upload.cloudflarestream.com')) if upload else (
        host in ('videodelivery.net','cloudflarestream.com') or host.endswith(('.videodelivery.net','.cloudflarestream.com')))
    if u.scheme!='https' or u.port not in (None,443) or u.username or u.password or not ok:
        raise Problem('Unexpected Stream delivery host. The request was stopped.')

class AccessDenied(Problem):
    """An explicit rejection. A timeout or an invalid success response is ambiguous."""

def check_access(response):
    denied=response.status_code in (401,403)
    if response.status_code==400:
        # Invalid Authorization headers may be rejected before normal auth.
        try:denied=any(e.get('code') in (6003,6111,9109,10000) for e in response.json()['errors'])
        except (ValueError,KeyError,TypeError,AttributeError):pass
    if denied:
        raise AccessDenied('Cloudflare rejected this connection. Check the account ID, token and Stream read and edit permissions.')

def verify_connection(acct,token):
    # Test the candidate in isolation. Do not expose it to concurrent jobs or
    # reserve an asset to probe write access. Usage data is never retained.
    try:
        response=httpx.request('GET','https://api.cloudflare.com/client/v4/accounts/'+acct+'/stream/storage-usage',
            headers={'Authorization':'Bearer '+token},follow_redirects=False,timeout=12)
    except Exception:
        raise Problem('Could not reach Cloudflare. Check your connection and verify again.') from None
    check_access(response)
    if response.status_code==429:raise Problem('Cloudflare rate limit reached. Wait before verifying again.')
    if response.status_code!=200:
        raise Problem('Cloudflare could not verify Stream access (HTTP '+str(response.status_code)+'). Check the account ID and Stream access.')
    try:
        result=response.json()
        if result.get('success') is True and isinstance(result.get('result'),dict):return
    except (ValueError,AttributeError):pass
    raise Problem('Cloudflare did not confirm access to Stream. Check the account and token.')

def api(method,tail,body=None):
    if not enabled():raise Problem('The Stream binding is missing. You can still run local tests.')
    # Credentials are only attached to Cloudflare API requests on the fixed account.
    try:
        response=httpx.request(method,'https://api.cloudflare.com/client/v4/accounts/'+account()+'/stream/'+tail,
            headers={'Authorization':'Bearer '+_token()},json=body,follow_redirects=False,timeout=TIMEOUT)
    except Exception:
        raise Problem('Stream API connection interrupted. Check the test status before any new upload.') from None
    check_access(response)
    if response.status_code==429:raise Problem('Cloudflare rate limit reached. Wait before checking again.')
    if response.status_code not in (200,201):raise Problem('Cloudflare returned HTTP '+str(response.status_code)+'. No automatic retry was made.')
    try:
        data=response.json()
        if data['success'] is True:return data['result']
    except Exception:pass
    raise Problem('Stream did not return a usable response.')

def private(uid):
    if not re.fullmatch('[a-f0-9]{32}',uid):raise Problem('No valid test reservation.')
    info=api('GET',uid)
    if info.get('uid')!=uid or info.get('requireSignedURLs') is not True:
        raise Problem('Private playback could not be confirmed. Stopping this test.')
    return info

TUS={'Tus-Resumable':'1.0.0'}
CHUNK=16*1024**2  # a multiple of 256 KiB, within Stream's 5–200 MiB range

def seconds(job):return getattr(job,'seconds',job.n)

def reserve_seconds(job):return min(SINGLE_LIMIT,max(10,math.ceil(seconds(job))+2))

def tus_reserve(job):
    def b64(value):return base64.b64encode(str(value).encode()).decode()
    expiry=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime(time.time()+6*3600))
    metadata=','.join(('requiresignedurls','maxDurationSeconds '+b64(reserve_seconds(job)),
                       'name '+b64(job.name),'expiry '+b64(expiry)))
    headers={**TUS,'Upload-Length':str(job.carrier.stat().st_size),'Upload-Metadata':metadata,
             'Authorization':'Bearer '+_token()}
    try:
        response=httpx.request('POST','https://api.cloudflare.com/client/v4/accounts/'+account()+'/stream?direct_user=true',
                               headers=headers,follow_redirects=False,timeout=TIMEOUT)
    except Exception:
        raise Problem('Stream did not confirm the reservation. No video was sent. Check your account before trying again.') from None
    if response.status_code!=201:
        if not response.headers.get('stream-media-id'):check_access(response)
        raise Problem(f'Cloudflare declined the resumable upload (HTTP {response.status_code}). Check Stream permissions and available minutes.')
    uid=response.headers.get('stream-media-id','')
    location=response.headers.get('location','')
    if not re.fullmatch('[a-f0-9]{32}',uid):raise Problem('Stream did not return a valid video ID. No video was sent.')
    require_url(location,True)
    job.uid=uid
    job.tus_url=location
    tus_send(job,True)

def tus_send(job,first=False):
    # Check privacy before every initial send and every explicit resume.
    info=private(job.uid)
    state=info['status']['state']
    if state!='pendingupload':
        if not first and state in ('queued','inprogress','ready'):
            job.tus_url=None
            return
        raise Problem('Stream did not confirm a private pending upload. No further bytes sent.')
    url=job.tus_url
    require_url(url,True)
    size=job.carrier.stat().st_size
    def request(method,headers=None,data=None):
        try:
            response=httpx.request(method,url,headers={**TUS,**(headers or {})},content=data,timeout=TIMEOUT,follow_redirects=False)
        except Exception:
            raise Problem('Resumable upload interrupted. Choose Resume upload to check the stored offset.') from None
        if response.status_code not in ((200,204) if method=='HEAD' else (204,)):
            raise Problem(f'Cloudflare returned HTTP {response.status_code} during upload. Check the connection and resume this upload.')
        value=response.headers.get('upload-offset','')
        if not value.isdecimal() or int(value)>size or response.headers.get('upload-length',str(size))!=str(size):
            raise Problem('Unexpected upload offset. No further bytes sent.')
        return int(value)
    offset=0 if first else request('HEAD')
    with job.carrier.open('rb') as f:
        f.seek(offset)
        while offset<size:
            job.update(stage=f'Uploading encrypted video · {offset/1e6:.1f} of {size/1e6:.1f} MB',progress=1+int(18*offset/size))
            chunk=f.read(min(size-offset,CHUNK))
            if not chunk:raise Problem('The encrypted carrier is incomplete.')
            end=request('PATCH',{'Upload-Offset':str(offset),'Content-Type':'application/offset+octet-stream'},chunk)
            if end!=offset+len(chunk):raise Problem('Stream returned a different offset. Resume to check the stored position.')
            offset=end
    job.tus_url=None

def publish(job):
    if job.carrier.stat().st_size>=BASIC_UPLOAD:return tus_reserve(job)
    reservation=api('POST','direct_upload',{'maxDurationSeconds':reserve_seconds(job),
        'requireSignedURLs':True,'meta':{'name':job.name}})
    uid=reservation['uid']
    if not re.fullmatch('[a-f0-9]{32}',uid):raise Problem('Unexpected reservation.')
    job.uid=uid
    require_url(reservation['uploadURL'],True)
    job.direct_url=reservation['uploadURL']
    direct_send(job)

def direct_send(job):
    # A token can fail the signed-only playback check after reservation. In
    # that case keep this one unused URL for an explicit same-asset resume.
    info=private(job.uid)
    if info['status']['state']!='pendingupload':raise Problem('Stream did not confirm an empty private reservation.')
    url=job.direct_url
    require_url(url,True)
    job.direct_url=None  # Never repeat a multipart POST after a lost reply.
    job.update(stage='Uploading the encrypted carrier',progress=12)
    try:
        with job.carrier.open('rb') as f:
            r=httpx.post(url,files={'file':(job.name+'.mp4',f,'video/mp4')},timeout=TIMEOUT,follow_redirects=False)
    except Exception:
        raise Problem('Upload outcome unknown. Check this same test again before starting another one.') from None
    if not 200<=r.status_code<300:raise Problem('Upload returned HTTP '+str(r.status_code)+'. Check this test again. No automatic retry was made.')

def wait(job):
    for i in range(max(80,math.ceil(seconds(job)))):
        info=private(job.uid)
        status=info.get('status') or {}
        if status.get('state')=='error':raise Problem('Stream reported an encoding error for this carrier.')
        pct=min(100,max(0,float(status.get('pctComplete') or 0)))
        job.update(stage='Waiting for final Stream renditions',progress=20+int(pct*.36))
        if info.get('readyToStream') and pct>=100:return info
        time.sleep(3)
    raise Problem('Stream is still processing this test. Check again to resume without uploading twice.')

def fetch(url,limit=None,dest=None):
    for _ in range(5):
        require_url(url)
        with httpx.stream('GET',url,follow_redirects=False,timeout=TIMEOUT) as response:
            if response.is_redirect:
                url=urljoin(url,response.headers['Location'])
                continue
            if response.status_code!=200:raise Problem('Stream readback returned HTTP '+str(response.status_code)+'. Check this same test again.')
            buf=bytearray()
            previous=b''
            remaining=shutil.disk_usage(os.path.dirname(dest.name)).free if dest else None
            received=0
            for chunk in response.iter_bytes(65536):
                received+=len(chunk)
                if dest:
                    if received>remaining:raise Problem('Not enough temporary storage for the Stream rendition.')
                    combined=previous+chunk
                    if limit in combined or b'https://' in combined:raise Problem('Unexpected HLS media contents.')
                    previous=combined[-max(len(limit),8):]
                    dest.write(chunk)
                else:
                    if received>limit:raise Problem('Invalid HLS playlist size.')
                    buf.extend(chunk)
            if not received:raise Problem('Empty Stream response.')
            return url,bytes(buf)
    raise Problem('Unexpected delivery redirects.')

def manifest(url):
    url,raw=fetch(url,8192*(SINGLE_LIMIT+4))
    if not raw.lstrip().startswith(b'#EXTM3U'):raise Problem('Stream did not return HLS for this asset.')
    return url,[s.strip() for s in raw.decode().splitlines() if s.strip()]

def attr(line,name):
    match=re.search(r'(?:^|,|:)'+name+r'=(".*?"|[^,]+)',line)
    return match[1].strip('"') if match else None

# A signed playback URL is an expiring bearer credential. Only the fixed
# Stream HLS master form can enter the recipient's local downloader.
SHARED_URL=re.compile(r'https://(?:customer-[a-z0-9-]+\.)?(?:cloudflarestream\.com|videodelivery\.net)/'
    r'([A-Za-z0-9_-]+={0,2}\.[A-Za-z0-9_-]+={0,2}\.[A-Za-z0-9_-]+={0,2})/manifest/video\.m3u8')

def share_token(url):
    match=SHARED_URL.fullmatch(url) if isinstance(url,str) and len(url)<=8192 else None
    if not match:raise Problem('Paste the signed HLS link created by Share stream.')
    return match[1]

def share_link(uid):
    info=private(uid)
    if not info.get('readyToStream'):raise Problem('The Stream video is not ready yet.')
    base=info['playback']['hls']
    require_url(base)
    if not base.endswith('/'+uid+'/manifest/video.m3u8'):
        raise Problem('The playback URL does not match this video.')
    expiry=int(time.time())+3600
    token=api('POST',uid+'/token',{'exp':expiry})['token']
    url=base.replace('/'+uid+'/','/'+token+'/')
    share_token(url)
    return dict(url=url,expires=expiry)

def renditions(job,info):
    uid=job.uid
    base=info['playback']['hls']
    require_url(base)
    if '/'+uid+'/' not in base:raise Problem('Playback URL does not match this test.')
    token=api('POST',uid+'/token',{'exp':int(time.time())+max(600,min(86_399,math.ceil(seconds(job)*2)))})['token']
    root,lines=manifest(base.replace('/'+uid+'/','/'+token+'/'))
    tracks={}
    for i,line in enumerate(lines[:-1]):
        if not line.startswith('#EXT-X-STREAM-INF:'):continue
        dims=attr(line,'RESOLUTION') or ''
        if not re.fullmatch('[0-9]{2,4}x[0-9]{2,4}',dims):continue
        w,h=map(int,dims.split('x'))
        if 200<=h<=1080 and 320<=w<=1920 and abs(w/h-16/9)<.06:tracks[h]=(w,urljoin(root,lines[i+1]))
    if not tracks:raise Problem('No supported HLS renditions available yet. Check again shortly.')
    return tracks,token

def download(job,path,requested,initial=False):
    if initial and getattr(job,'tus_url',None):tus_send(job)
    elif initial and getattr(job,'direct_url',None):direct_send(job)
    info=wait(job) if initial else private(job.uid)
    tracks,token=renditions(job,info)
    height=requested or max(tracks)
    job.update(options=sorted(tracks,reverse=True),height=height,stage='Reading private HLS segments',progress=58)
    if height not in tracks:raise Problem('That resolution is no longer offered. Try another rendition.')
    width,url=tracks[height]
    base,lines=manifest(url)
    urls=[]
    for line in lines:
        if line.startswith('#EXT-X-KEY:') and attr(line,'METHOD')!='NONE':raise Problem('Extra HLS encryption is unsupported.')
        if line.startswith('#EXT-X-BYTERANGE'):raise Problem('Byte-range HLS requires a different reader.')
        if line.startswith('#EXT-X-MAP:'):name=attr(line,'URI')
        elif line.startswith('#'):continue
        else:name=line
        if not name:raise Problem('Missing HLS segment.')
        urls.append(urljoin(base,name))
    if not 1<=len(urls)<=max(68,math.ceil(seconds(job))+4):raise Problem('Unexpected number of HLS segments.')
    with path.open('wb') as fp:
        for i,u in enumerate(urls):
            fetch(u,token.encode(),fp)
            job.update(progress=58+int(16*(i+1)/len(urls)))
    return width,height
