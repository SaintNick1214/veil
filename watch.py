"""On-demand Safari HLS for large local Matroska files.

The browser owns the File. A scoped loopback reader lets FFmpeg seek through
that File in bounded ranges. A short memory cache is shared by both players.
There is no user-supplied path, network address or command line.
"""
import asyncio, collections, math, re, secrets, time
from fastapi.responses import Response, JSONResponse, StreamingResponse
from transport import FF, CLEAN_ENV, THREADS, Problem

STEP=6
CHUNK=1024*1024
sessions={}
readers={}
limit=asyncio.Semaphore(3)

def error(message,code=400):
    return JSONResponse({'error':message},status_code=code)

class Movie:
    def __init__(self,size,port):
        self.size=size
        self.id=secrets.token_hex(24)
        self.reader=secrets.token_hex(24)
        self.url=f'http://127.0.0.1:{port}/api/input/{self.reader}'
        self.pending=asyncio.Queue()
        self.waiters={}
        self.last=time.monotonic()
        self.closed=False
        self.cache=collections.OrderedDict()
        self.active={}
        self.duration=0
        self.tracks=[]
        self.width=0
        self.height=0
        self.count=0

    def close(self):
        self.closed=True
        sessions.pop(self.id,None)
        readers.pop(self.reader,None)
        for future in self.waiters.values():
            if not future.done():future.cancel()
        for task in tuple(self.active.values()):task.cancel()
        self.cache.clear()
        self.pending.put_nowait(None)

    async def read(self,start,end):
        name=secrets.token_hex(10)
        waiter=asyncio.get_running_loop().create_future()
        self.waiters[name]=waiter
        self.pending.put_nowait(dict(name=name,start=start,end=end))
        try:
            data=await asyncio.wait_for(waiter,20)
            if len(data)!=end-start:raise Problem('Incomplete browser file range.')
            return data
        finally:self.waiters.pop(name,None)

    async def pipe(self,offset,end):
        while not self.closed and offset<end:
            until=min(end,offset+CHUNK)
            yield await self.read(offset,until)
            offset=until

    async def ffmpeg(self,offset,args):
        # Constrain demuxing, disable proxies and use only this server's private reader.
        cmd=FF[:]
        pos=cmd.index('-protocol_whitelist')
        cmd[pos+1]='http,tcp'
        cmd+=['-v','info','-probesize','1500000','-analyzeduration','1000000',
              '-rw_timeout','20000000','-ss',str(offset),'-f','matroska','-i',self.url]+args
        async with limit:
            proc=await asyncio.create_subprocess_exec(*cmd,env=CLEAN_ENV,
                stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.PIPE)
            try:
                data,log=await asyncio.wait_for(proc.communicate(),60)
                if proc.returncode:raise Problem('Could not read this section of the MKV.')
                return data,log.decode(errors='replace')
            finally:
                if proc.returncode is None:
                    try:proc.kill()
                    except ProcessLookupError:pass
                    await proc.wait()

    async def inspect(self):
        _,log=await self.ffmpeg(0,['-map','0:V:0','-c:v','copy','-frames:v','1','-f','null','-'])
        head=log.split('Stream mapping:')[0]
        duration=re.search(r'Duration: (\d+):(\d+):([\d.]+)',head)
        dims=re.search(r'Video: [^\n]+?[ ,](\d{2,5})x(\d{2,5})(?=[, \[])',head)
        if not (duration and dims):raise Problem('This MKV does not include a readable duration or picture size.')
        h,m,s=duration.groups()
        self.duration=int(h)*3600+int(m)*60+float(s)
        if not math.isfinite(self.duration) or not 0<self.duration<=2**53-1:raise Problem('Unsupported MKV duration.')
        self.count=math.ceil(self.duration/STEP)
        self.width,self.height=map(int,dims.groups())
        self.tracks=[i for i,c in enumerate(re.findall(r'Subtitle: (\w+)',head))
            if c in ('subrip','ass','ssa','webvtt','text')]
        return dict(width=self.width,height=self.height,tracks=len(self.tracks),duration=self.duration)

    def manifest(self):
        yield '#EXTM3U\n#EXT-X-VERSION:3\n#EXT-X-TARGETDURATION:'+str(STEP)+'\n'
        yield '#EXT-X-PLAYLIST-TYPE:VOD\n#EXT-X-MEDIA-SEQUENCE:0\n#EXT-X-INDEPENDENT-SEGMENTS\n'
        for i in range(self.count):
            length=min(STEP,self.duration-i*STEP)
            yield f'#EXTINF:{length:.3f},\n{i}.ts\n'
        yield '#EXT-X-ENDLIST\n'

    async def encode(self,name,index,sub):
        offset=index*STEP
        if sub is None:
            portrait=self.height>self.width
            w,h=(1080,1920) if portrait else (1920,1080)
            scale=f"scale=w='min(iw,{w})':h='min(ih,{h})':force_original_aspect_ratio=decrease:force_divisible_by=2:flags=bicubic"
            args=['-t',str(STEP),'-map','0:V:0','-map','0:a:0?','-sn','-dn','-map_metadata','-1',
                '-vf',scale,'-c:v','libx264','-preset','veryfast','-threads',THREADS,
                '-pix_fmt','yuv420p','-crf','20','-maxrate','8M','-bufsize','8M',
                '-c:a','aac','-ac','2','-ar','48000','-b:a','160k','-muxdelay','0','-output_ts_offset',str(offset),
                '-f','mpegts','pipe:1']
        else:
            # Keep the source clock. Relative seeks clamp overlapping cues to
            # zero and can shift every subsequent caption in that section.
            args=['-copyts','-start_at_zero','-to',str(offset+STEP),'-map',f'0:s:{self.tracks[sub]}','-c:s','webvtt','-f','webvtt','pipe:1']
        try:
            data,_=await self.ffmpeg(offset,args)
            if not data:raise Problem('No data for this section.')
            self.cache[name]=data
            while len(self.cache)>8:self.cache.popitem(last=False)
            return data
        finally:self.active.pop(name,None)

    async def part(self,name,index,sub):
        if name in self.cache:
            self.cache.move_to_end(name)
            return self.cache[name]
        if name not in self.active:
            if len(self.active)>8:raise Problem('Too many simultaneous segment requests.')
            self.active[name]=asyncio.create_task(self.encode(name,index,sub))
        return await asyncio.shield(self.active[name])

def install(app,port,local_editor,hosted):
    def local(req):return not hosted and req.client and req.client.host in ('127.0.0.1','::1')
    from fastapi import Request

    @app.post('/api/watch')
    async def begin(req:Request):
        if not local_editor(req):return error('This action requires local playback.',403)
        size=req.headers.get('x-size','')
        if not re.fullmatch('[0-9]{1,16}',size) or not 0<int(size)<=2**53-1:return error('Invalid movie length.')
        for item in list(sessions.values()):
            if time.monotonic()-item.last>120:item.close()
        movie=Movie(int(size),port)
        sessions[movie.id]=movie
        readers[movie.reader]=movie
        async def expire():
            while not movie.closed:
                await asyncio.sleep(60)
                if time.monotonic()-movie.last>120:movie.close()
        asyncio.create_task(expire())
        return dict(id=movie.id)

    @app.api_route('/api/input/{reader}',methods=['GET','HEAD'])
    async def raw(reader:str,req:Request):
        if not local(req) or reader not in readers:return error('Unknown file.',404)
        movie=readers[reader]
        span=req.headers.get('range')
        start,end=0,movie.size
        if span:
            match=re.fullmatch(r'bytes=(\d{1,16})-(\d{0,16})',span)
            if not match:return Response(status_code=416)
            start=int(match[1])
            if match[2]:end=min(end,int(match[2])+1)
            if start>=end:return Response(status_code=416)
        headers={'Accept-Ranges':'bytes','Content-Length':str(end-start)}
        if span:headers['Content-Range']=f'bytes {start}-{end-1}/{movie.size}'
        if req.method=='HEAD':return Response(headers=headers)
        return StreamingResponse(movie.pipe(start,end),headers=headers,
            status_code=206 if span else 200,media_type='video/x-matroska')

    @app.post('/api/watch/{key}/{op}')
    async def operation(key:str,op:str,req:Request):
        if not local_editor(req):return error('This action requires local playback.',403)
        movie=sessions.get(key)
        if not movie:return error('The local preview expired.',404)
        movie.last=time.monotonic()
        if op=='close':
            movie.close()
            return {'closed':True}
        if op=='inspect':
            try:return await movie.inspect()
            except (Problem,TimeoutError,OSError):return error('Unable to read the MKV playback index.')
        if op=='range':
            name=req.headers.get('x-request')
            if name:
                waiter=movie.waiters.get(name)
                data=bytearray()
                async for block in req.stream():
                    data+=block
                    if len(data)>CHUNK:return error('Range too large.',413)
                if waiter and not waiter.done():waiter.set_result(bytes(data))
            while not movie.closed:
                try:part=await asyncio.wait_for(movie.pending.get(),8)
                except TimeoutError:return {}
                if not part:break
                if part['name'] in movie.waiters:return part
            return {'closed':True}
        return error('Unknown playback action.',404)

    @app.get('/api/watch/{key}/{part}')
    async def segment(key:str,part:str,req:Request):
        if not local(req) or key not in sessions:return error('Unknown preview.',404)
        movie=sessions[key]
        movie.last=time.monotonic()
        if part=='play.m3u8':
            return StreamingResponse(movie.manifest(),media_type='application/vnd.apple.mpegurl')
        m=re.fullmatch(r'(\d{1,16})(?:\.ts|-(\d{1,16})\.vtt)',part)
        if not m:return error('Unknown preview request.',404)
        index=int(m[1])
        sub=int(m[2]) if m[2] is not None else None
        if index>=movie.count or (sub is not None and sub>=len(movie.tracks)):return error('Unknown segment.',404)
        try:data=await movie.part(part,index,sub)
        except (TimeoutError,Problem,OSError):return error('Could not read this movie section.',422)
        return Response(data,media_type='video/mp2t' if sub is None else 'text/vtt')
