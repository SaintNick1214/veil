"""Native edits for the loopback app only. No movie key crosses this boundary."""
import weakref
import asyncio, json, os, re, secrets, shutil, subprocess, tempfile, threading, time
from pathlib import Path
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from transport import FF, CLEAN_ENV, Problem, THREADS

gate=asyncio.Lock()

def input_args(path):
    # Do not run a playlist demuxer on user input. MOV external references are off.
    with path.open('rb') as f: head=f.read(640)
    if head[:4]==b'\x1aE\xdf\xa3':fmt='matroska'
    elif head[4:8] in (b'ftyp',b'moov',b'free',b'wide',b'mdat',b'skip'):fmt='mov'
    elif head[:4]==b'RIFF' and head[8:12]==b'AVI ':fmt='avi'
    elif head.startswith(b'\x30\x26\xb2\x75\x8e\x66\xcf\x11'):fmt='asf'
    elif head.startswith(b'\x00\x00\x01\xba'):fmt='mpeg'
    elif any(len(head)>off+2*step and all(head[off+i*step]==0x47 for i in range(3))
             for off,step in ((0,188),(4,192),(0,204))):fmt='mpegts'
    elif head.startswith(b'OggS'):fmt='ogg'
    elif head.startswith(b'FLV\x01'):fmt='flv'
    elif head.startswith(b'\x06\x0e\x2b\x34'):fmt='mxf'
    else:raise Problem('Unknown container. Choose a standalone MKV, MOV, MP4, WebM, AVI, WMV, MPEG, TS, Ogg, FLV or MXF video.')
    return ['-protocol_whitelist','file','-f',fmt,'-i',str(path)]

def run(args,msg):
    result=subprocess.run(FF+args,env=CLEAN_ENV,stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL)
    if result.returncode:raise Problem(msg)

def inspect(path):
    inp=input_args(path)
    probe=shutil.which('ffprobe',path=CLEAN_ENV.get('PATH'))
    if probe:
        data=subprocess.check_output([probe,'-v','error','-show_entries',
            'stream=codec_type,codec_name','-of','json']+inp,env=CLEAN_ENV,
            stderr=subprocess.DEVNULL,timeout=45)
        streams=json.loads(data)['streams']
        return {k:[s.get('codec_name','') for s in streams if s['codec_type']==k]
                for k in ('audio','subtitle')}
    # The standalone distributions may ship only ffmpeg.
    result=subprocess.run(FF+['-v','info']+inp,env=CLEAN_ENV,stdout=subprocess.DEVNULL,
                          stderr=subprocess.PIPE,timeout=45)
    pairs=re.findall(r'^\s*Stream #0:\d+[^:\n]*: (Audio|Subtitle): ([\w]+)',
                     result.stderr.decode(errors='replace'),re.M)
    return {k:[name for kind,name in pairs if kind.lower()==k] for k in ('audio','subtitle')}

# A browser can request release as soon as it receives the last byte, before
# Starlette has closed the file. Windows will not unlink an open rendition.
# Acquire under the owner's lookup lock and retire the handle immediately.
# Only the final response to finish (or disconnect) releases the directory.
_retired = set()
_retired_lock = threading.Lock()


def _remove(folder):
    try:
        folder.cleanup()
    except OSError:
        # A separate transient lock must not terminate the expiry thread.
        # Retry only directories this process created, never a temp glob.
        with _retired_lock:
            _retired.add(folder)


def retry_retired():
    with _retired_lock:
        pending = tuple(_retired)
        _retired.clear()
    for folder in pending:
        _remove(folder)


class TemporaryMedia:
    def __init__(self, folder):
        self.name = folder.name
        self._folder = folder
        self._lock = threading.Lock()
        self._readers = 0
        self._retired = False

    def response(self, path, media_type):
        with self._lock:
            if self._retired:
                raise RuntimeError("Preview already released")
            response = _MediaResponse(path, media_type=media_type)
            response.release = weakref.finalize(response, self._release)
            self._readers += 1
            return response

    def _release(self):
        self._finish(reader=True)

    def cleanup(self):
        self._finish(reader=False)

    def _finish(self, *, reader):
        with self._lock:
            if reader:
                self._readers -= 1
            else:
                self._retired = True
            if not self._retired or self._readers or self._folder is None:
                return
            folder, self._folder = self._folder, None
        _remove(folder)


class _MediaResponse(FileResponse):
    async def __call__(self, scope, receive, send):
        try:
            # A path handed to a server extension may still need to be opened
            # after this coroutine returns. Keep the file lifetime here.
            if 'http.response.pathsend' in scope.get('extensions', {}):
                extensions = dict(scope['extensions'])
                extensions.pop('http.response.pathsend')
                scope = dict(scope, extensions=extensions)
            await super().__call__(scope, receive, send)
        finally:
            self.release()


# Each preview gets an unpredictable handle. Never serve a source folder, and
# never use a filename or an account token as an HTTP path. The data goes away
# on release, inactivity, or normal process exit.
previews={}
preview_lock=threading.Lock()
PREVIEW_TTL=2*3600

def expire_previews():
    with preview_lock:
        for key,(folder,last) in list(previews.items()):
            if time.monotonic()-last>PREVIEW_TTL:
                previews.pop(key)
                folder.cleanup()

def forget_preview(key):
    with preview_lock:
        item=previews.pop(key,None)
        if item:item[0].cleanup()

def preview_response(key,name):
    with preview_lock:
        if key not in previews:return None
        folder,_=previews[key]
        previews[key]=(folder,time.monotonic())
        path=Path(folder.name)/name
        if not path.is_file():return None
        mime='video/mp4' if name.endswith('mp4') else 'text/vtt'
        return folder.response(path,mime)

def probe_video(path):
    exe=shutil.which('ffprobe',path=CLEAN_ENV.get('PATH'))
    if not exe:
        summary=subprocess.run(FF+['-v','info']+input_args(path),
            stderr=subprocess.PIPE,stdout=subprocess.DEVNULL,env=CLEAN_ENV,timeout=45)
        log=summary.stderr.decode(errors='replace')
        match=re.search(r'Video: (\w+)[^\n]*?[ ,](\d{2,5})x(\d{2,5})(?=[, \[])',log)
        if not match:return {}
        codec,w,h=match.groups()
        if re.search(r'rotation of -?(90|270)\.',log):w,h=h,w
        return dict(codec_name=codec,pix_fmt='yuv420p' if 'yuv420p' in match[0] else None,
                    width=int(w),height=int(h))
    data=subprocess.check_output([exe,'-v','error','-select_streams','V:0','-show_entries',
        'stream=codec_name,pix_fmt,width,height,sample_aspect_ratio:stream_side_data=rotation',
        '-of','json']+input_args(path),env=CLEAN_ENV,stderr=subprocess.DEVNULL,timeout=45)
    streams=json.loads(data).get('streams')
    if not streams:raise Problem('No video track was found. Choose a video file with a picture.')
    v=streams[0]
    w,h=v.get('width',0),v.get('height',0)
    sar=v.get('sample_aspect_ratio','')
    if re.fullmatch(r'[1-9][0-9]*:[1-9][0-9]*',sar):
        a,b=map(int,sar.split(':'))
        if .125<=a/b<=8:w=round(w*a/b)
    if any(abs(int(tag.get('rotation',0)))%180==90 for tag in v.get('side_data_list',[])):w,h=h,w
    v.update(width=w,height=h)
    return v

def playback(root,force=False):
    source=root/'source'
    out=root/'play.mp4'
    v=probe_video(source)
    tracks=inspect(source)
    w,h=v.get('width',0),v.get('height',0)
    # Keep AVC frames intact when only the container or sound blocks playback.
    copy=not force and v.get('codec_name')=='h264' and v.get('pix_fmt') in ('yuv420p','yuvj420p')
    args=input_args(source)+['-map','0:V:0','-map','0:a:0?','-map_metadata','-1','-map_chapters','-1']
    if copy:args+=['-c:v','copy','-tag:v','avc1']
    else:
        width,height=(1080,1920) if h>w else (1920,1080)
        args+=['-vf',f"scale=w='min(iw,{width})':h='min(ih,{height})':force_original_aspect_ratio=decrease:force_divisible_by=2:flags=bicubic",
               '-c:v','libx264','-threads',THREADS,'-preset','veryfast','-crf','19','-pix_fmt','yuv420p']
    if tracks['audio']:
        if tracks['audio'][0]=='aac' and not force:args+=['-c:a','copy']
        else:args+=['-c:a','aac','-b:a','160k','-ar','48000','-ac','2']
    args+=['-movflags','+faststart','-y',str(out)]
    text=[i for i,c in enumerate(tracks['subtitle']) if c in
          ('mov_text','subrip','srt','ass','ssa','webvtt','text','microdvd')]
    # Extract captions during the same read, without embedding them into the player MP4.
    cc=[]
    for j,i in enumerate(text):
        cc+=['-map',f'0:s:{i}','-c:s','webvtt','-f','webvtt',str(root/f'{j}.vtt')]
    message='The local decoder could not prepare this video. Check that it is complete and there is space for a playback copy.'
    try:run(args+cc,message)
    except Problem:
        if copy:return playback(root,True)
        if not cc:raise
        run(args,message)
        text=[]
    if not out.exists() or out.stat().st_size<128:raise Problem(message)
    return dict(width=w,height=h,copied=copy,tracks=len(text))

async def make_playback(tmp,opt):
    root=Path(tmp.name)
    details=await asyncio.to_thread(playback,root,opt.get('force') is True)
    (root/'source').unlink()
    key=secrets.token_hex(24)
    with preview_lock:
        previews[key]=(TemporaryMedia(tmp),time.monotonic())
    return JSONResponse(dict(id=key,**details))

def transform(root,opt):
    source=root/'source'
    extra=root/'extra'
    movie=root/'movie.mp4'
    clear=root/'audio.m4a'
    inp=input_args(source)
    action=opt.get('action')
    tracks=inspect(source)
    audio=tracks['audio']
    subs=tracks['subtitle']
    target=['-map_metadata','-1','-map_chapters','-1','-movflags','+faststart',str(movie)]
    if action=='cc':
        if extra.exists():raise Problem('Choose an embedded text track.')
        index=opt.get('index',0)
        if type(index) is not int or not 0<=index<len(subs):raise Problem('No more embedded text tracks.')
        path=root/'captions.vtt'
        run(inp+['-map',f'0:s:{index}','-c:s','webvtt','-f','webvtt',str(path)],
            'This subtitle format cannot be displayed. Try a text subtitle.')
        return [path],{'X-Tracks':str(len(subs))}
    if action=='join':
        if not extra.exists() or audio:raise Problem('Missing or invalid separate audio.')
        run(inp+input_args(extra)+['-map','0:v:0','-map','1:a','-map','0:s?','-c','copy']+target,
            'Could not join the unencrypted audio for playback.')
    elif action=='edit':
        mode=opt.get('audio')
        text=opt.get('subs')
        dims=opt.get('dims')
        if mode not in ('encrypt','remove','clear') or text not in ('encrypt','remove'):
            raise Problem('Choose how to handle audio and subtitles.')
        if extra.exists():
            fmt=opt.get('format')
            if fmt not in ('srt','webvtt') or text!='encrypt':raise Problem('Use an SRT or WebVTT file.')
            inp+=['-protocol_whitelist','file','-f',fmt,'-i',str(extra)]
        args=inp+['-map','0:v:0']
        if dims is None:args+=['-c:v','copy']
        else:
            if type(dims) is not list or len(dims)!=2 or any(type(x) is not int or x%2 or not 2<=x<=65534 for x in dims):
                raise Problem('Choose an available resolution.')
            w,h=dims
            args+=['-vf',f'scale={w}:{h}:flags=lanczos,setsar=1','-c:v','libx264',
                   '-threads',THREADS,'-preset','veryfast','-crf','18','-pix_fmt','yuv420p']
        if audio and mode=='encrypt':
            args+=['-map','0:a','-c:a','copy']
            for i,codec in enumerate(audio):
                if codec not in ('aac','alac','mp3','ac3','eac3','opus'):
                    args+=['-c:a:'+str(i),'aac','-b:a:'+str(i),'192k']
        if text=='encrypt':
            args+=['-map','0:s?']
            if extra.exists():args+=['-map','1:s:0']
            args+=['-c:s','mov_text']
        run(args+target,'These tracks could not be written to MP4. Try Original without edits or remove bitmap subtitles.')
        if audio and mode=='clear':
            # Explicit audio only. Do not copy video, subtitles, cover art or descriptive tags.
            args=inp+['-map','0:a','-vn','-sn','-dn','-c:a','aac','-b:a','192k',
                      '-map_metadata','-1','-map_metadata:s','-1','-map_chapters','-1']
            for i,codec in enumerate(audio):
                if codec=='aac':args+=['-c:a:'+str(i),'copy']
            run(args+['-movflags','+faststart',str(clear)],'Could not prepare the separate audio tracks.')
            separated=inspect(clear)
            if len(separated['audio'])!=len(audio) or separated['subtitle']:
                raise Problem('Could not verify the separate audio tracks.')
    else:raise Problem('Unknown media action.')
    check=inspect(movie)
    if action=='edit':
        expect_a=len(audio) if mode=='encrypt' else 0
        expect_s=len(subs)+int(extra.exists()) if text=='encrypt' else 0
        if len(check['audio'])!=expect_a or len(check['subtitle'])!=expect_s:
            raise Problem('The edited movie lost tracks. Choose Original or a different track setting.')
    return [movie]+([clear] if clear.exists() else []),{
        'X-Movie-Bytes':str(movie.stat().st_size),'X-Audio-Tracks':str(len(audio) if clear.exists() else len(check['audio'])),
        'X-Subtitle-Tracks':str(len(check['subtitle']))}

async def media_response(req):
    if gate.locked():return JSONResponse({'error':'Wait for the current media operation.'},status_code=409)
    async with gate:
        tmp=tempfile.TemporaryDirectory(prefix='odrm-edit-')
        root=Path(tmp.name)
        try:
            opt=json.loads(req.headers.get('x-media','{}'))
            if not isinstance(opt,dict):raise ValueError()
            size=opt.get('size')
            total=int(req.headers.get('content-length','0'))
            if type(size) is not int or not 0<size<=total:
                raise Problem('Invalid local video length.')
            reserve=128*1024**2+2*total
            if shutil.disk_usage(root).free<reserve:
                raise Problem(f'Free about {reserve/1e9:.1f} GB for this local conversion. Your original is unchanged.')
            count=0
            with (root/'source').open('wb') as source:
                async for chunk in req.stream():
                    if count+len(chunk)>total:raise ValueError()
                    left=max(0,size-count)
                    source.write(chunk[:left])
                    if len(chunk)>left:
                        with (root/'extra').open('ab') as dest:dest.write(chunk[left:])
                    count+=len(chunk)
            if count!=total:raise ValueError()
            if opt.get('action')=='playback':
                if count!=size:raise Problem('Unexpected extra playback data.')
                return await make_playback(tmp,opt)
            paths,headers=await asyncio.to_thread(transform,root,opt)
        except (Problem,ValueError,OSError,KeyError,subprocess.SubprocessError,RecursionError) as exc:
            tmp.cleanup()
            msg=str(exc) if isinstance(exc,Problem) else 'Could not read these tracks with the local FFmpeg installation.'
            return JSONResponse({'error':msg},status_code=400)
        def stream():
            try:
                for path in paths:
                    with path.open('rb') as f:
                        while block:=f.read(1024*1024):yield block
            finally:tmp.cleanup()
        headers['Content-Length']=str(sum(p.stat().st_size for p in paths))
        return StreamingResponse(stream(),headers=headers,media_type='application/octet-stream')
