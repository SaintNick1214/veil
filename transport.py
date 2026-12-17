"""Carrier transport. Only the optional audio companion can be unencrypted."""
import io, tempfile, sys, struct, subprocess, os, zlib, pathlib, hashlib
import numpy as np
import fec
from functools import lru_cache

LIMIT=SINGLE_LIMIT=36_000  # Stream direct upload maxDurationSeconds
BASIC_UPLOAD=200_000_000  # larger carriers use tus
LAYERS=('main','base')
CAP=(4038,438)
BYTES=(4050,450)
CELLS=(8,24)
START=struct.Struct('>4sHHH')
LEGACY_REPAIR=6
DEFAULT_REPAIR=2
NEW_FORMATS=(b'ODC6',b'ODC7')
THREADS=str(min(10,max(2,(os.cpu_count() or 4)-2))) if sys.platform=='darwin' else '3'
FF=[os.environ.get('ODRM_FFMPEG','ffmpeg'),'-nostdin','-hide_banner','-v','error','-threads','3','-filter_threads','2','-protocol_whitelist','file,pipe,fd']
ENC=['-c:v','libx264','-threads',THREADS,'-profile:v','high','-pix_fmt','yuv420p','-color_range','tv','-colorspace','bt709','-color_trc','bt709','-color_primaries','bt709','-g','120','-keyint_min','120','-sc_threshold','0','-bf','2','-flags','+cgop']
# Never give ffmpeg the account binding.
CLEAN_ENV={k:os.environ[k] for k in ('PATH','LANG','LD_LIBRARY_PATH','SystemRoot','SYSTEMROOT','WINDIR','TEMP','TMP') if k in os.environ}

class Problem(Exception):pass

GRID = pathlib.Path(__file__).resolve().parent / 'tools' / ('odrm-grid.exe' if os.name=='nt' else 'odrm-grid')

def grid_available():
    return GRID.is_file() and os.access(GRID, os.X_OK)

def check_encoder(encoder):
    if encoder not in ('grid', 'classic'):
        raise Problem('Choose Grid or Classic for the carrier.')
    if encoder == 'grid' and not grid_available():
        raise Problem('Grid is unavailable. Choose Classic or reinstall the complete app.')
    return encoder

def frame_count(repair):
    if type(repair) is not int or not 0 <= repair <= fec.MAX_REPAIR:
        raise Problem('Expected 0 to 10 repair frames.')
    return fec.K + repair

def duration(n, repair):
    return n * frame_count(repair) / 30

def layout_info(header,length):
    if len(header)<START.size:raise Problem('Incomplete encrypted video.')
    magic,n,a,b=START.unpack_from(header)
    v2=magic in NEW_FORMATS
    head_size=START.size+int(v2)
    if len(header)<head_size:raise Problem('Incomplete encrypted video.')
    repair=header[START.size] if v2 else LEGACY_REPAIR
    count=frame_count(repair)
    dual=magic in (b'ODC2',b'ODC5',b'ODC7') and 1<=b<=CAP[1]
    single=magic in (b'ODC3',b'ODC4',b'ODC6') and b==0
    valid=(dual or single) and 1<=n<=LIMIT and (n<=255 or magic not in (b'ODC2',b'ODC3'))
    if not valid or n*count>30*SINGLE_LIMIT or not 1<=a<=CAP[0] or length!=head_size+n*fec.K*(a+b):
        raise Problem('Invalid encrypted layout or duration beyond Cloudflare’s 36,000-second direct upload limit.')
    return n,(a,b),repair,head_size

def layout(header,length):
    return layout_info(header,length)[:2]

def unpack(body):
    n,widths,_,head_size=layout_info(body,len(body))
    return n,widths,body[head_size:]

def packets(cipher,layer,width,at,s,repair=DEFAULT_REPAIR):
    count=frame_count(repair)
    data=np.frombuffer(cipher,np.uint8,fec.K*width,at+fec.K*width*s).reshape(fec.K,width)
    region=np.zeros((count,BYTES[layer]),np.uint8)
    for j,row in enumerate(np.vstack([data,fec.product(fec.generator(repair)[fec.K:],data)])):
        packet=fec.HEADER.pack(b'OD',CELLS[layer],s,j)+row.tobytes()
        packet+=fec.CRC.pack(zlib.crc32(packet))
        region[j,:len(packet)]=np.frombuffer(packet,np.uint8)
    return region

def make_carrier(path,n,widths,cipher,progress,*,encoder=None,repair=DEFAULT_REPAIR):
    if encoder is None:
        encoder = 'grid' if grid_available() else 'classic'
    check_encoder(encoder)
    a, b = widths
    if not (1 <= n <= LIMIT and n*frame_count(repair) <= 30*SINGLE_LIMIT and 1 <= a <= CAP[0] and 0 <= b <= CAP[1]
            and len(cipher) == n * 24 * (a + b)):
        raise Problem('Invalid encrypted carrier dimensions.')
    if encoder == 'grid':
        return grid_carrier(pathlib.Path(path), n, widths, cipher, progress, repair)
    return classic_carrier(path, n, widths, cipher, progress, repair)

def grid_carrier(path, n, widths, cipher, progress, repair):
    """Stream one group of protected rows at a time to the fixed H.264 writer."""
    a, b = widths
    cmd = [str(GRID), str(a), str(b)]
    # No frame reordering. Supply explicit 30 fps timestamps when remuxing
    # Annex B into MP4. Both processes see only protected rows or video bytes.
    with tempfile.TemporaryDirectory(dir=path.parent, prefix='grid-') as folder:
        out = pathlib.Path(folder) / 'carrier.mp4'
        mux = FF + ['-framerate', '30', '-f', 'h264', '-i', 'pipe:0', '-map', '0:v:0',
                    '-c:v', 'copy', '-bsf:v', 'setts=pts=N*40000:dts=N*40000:duration=40000:time_base=1/1200000',
                    '-video_track_timescale', '90000', '-map_metadata', '-1',
                    '-movflags', '+faststart', '-y', str(out)]
        pipe = subprocess.PIPE
        quiet = dict(env=CLEAN_ENV, stderr=subprocess.DEVNULL)
        try:
            with subprocess.Popen(cmd, stdin=pipe, stdout=pipe, **quiet) as enc:
                with subprocess.Popen(mux, stdin=enc.stdout, stdout=subprocess.DEVNULL, **quiet) as mp4:
                    enc.stdout.close()  # Detect a broken pipe if FFmpeg exits early.
                    try:
                        for s in range(n):
                            rows = packets(cipher, 0, a, 0, s, repair)
                            if b:
                                rows = np.hstack((rows, packets(cipher, 1, b, 24*a*n, s, repair)))
                            enc.stdin.write(memoryview(rows))
                            progress((s + 1) / n)
                        enc.stdin.close()
                        if enc.wait() or mp4.wait() or not out.stat().st_size:
                            raise Problem('Grid encoding failed. Check storage or try Classic.')
                    finally:
                        for proc in (enc, mp4):
                            if proc.poll() is None:
                                proc.terminate()
        except OSError as exc:
            raise Problem('Grid could not finish. Check disk space and the bundled tools or try Classic.') from exc
        out.replace(path)

def classic_carrier(path,n,widths,cipher,progress,repair):
    # Send the symbol grid over the pipe. FFmpeg replicates the cells at full
    # luma range without resampling their values or allocating a whole movie.
    args=FF+['-f','rawvideo','-pix_fmt','gray','-s','240x135','-r','30','-i','-','-vf',
        'scale=1920:1080:flags=neighbor:in_range=full:out_range=full,format=yuv420p',
        '-an','-map_metadata','-1']+ENC+['-preset','slow','-crf','20','-movflags','+faststart','-y',str(path)]
    with subprocess.Popen(args,stdin=subprocess.PIPE,stderr=subprocess.DEVNULL,env=CLEAN_ENV) as proc:
        a,b=widths
        for s in range(n):
            bits=np.unpackbits(packets(cipher,0,a,0,s,repair)).reshape(frame_count(repair),135,240)
            if not b:pattern=72+108*bits
            else:
                base=np.unpackbits(packets(cipher,1,b,24*a*n,s,repair)).reshape(frame_count(repair),45,80)
                pattern=34+144*base.repeat(3,1).repeat(3,2)+40*bits
            proc.stdin.write(pattern.tobytes())
            progress((s+1)/n)
        proc.stdin.close()
        if proc.wait():raise Problem('Could not build the encrypted video. Check available storage.')

def add_audio(path,clear,seconds):
    # The carrier is at least as long as the sound. Do not truncate the data frames.
    sound=path.with_suffix('.m4a')
    out=path.with_name('muxed.mp4')
    try:
        if isinstance(clear,pathlib.Path):sound=clear
        else:sound.write_bytes(clear)
        args=FF+['-i',str(path),'-protocol_whitelist','file','-f','mov','-i',str(sound),
            '-map','0:v:0','-map','1:a','-map_metadata','-1','-map_metadata:s','-1','-map_chapters','-1',
            '-c','copy','-t',str(seconds),'-movflags','+faststart','-y',str(out)]
        subprocess.run(args,env=CLEAN_ENV,stderr=subprocess.DEVNULL,check=True)
        out.replace(path)
    except subprocess.SubprocessError as exc:raise Problem('Could not attach the unencrypted audio.') from exc
    finally:
        sound.unlink(missing_ok=True)
        out.unlink(missing_ok=True)

def local_pass(path,output,w,h,progress=None):
    rate='7000k' if h==1080 else '750k'
    args=FF+['-i',str(path),'-map','0:v:0','-map','0:a?','-c:a','copy','-vf',f'scale={w}:{h}:flags=bicubic']+ENC+['-preset','veryfast','-b:v',rate,'-maxrate',rate,'-bufsize',rate,'-movflags','+frag_keyframe+empty_moov+default_base_moof+skip_trailer','-y',str(output)]
    with subprocess.Popen(args[:1]+['-progress','pipe:1']+args[1:],env=CLEAN_ENV,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL) as proc:
        for line in proc.stdout:
            if progress and line.startswith(b'frame='):progress(int(line.split(b'=')[1]))
        if proc.wait():raise Problem('Local transcode failed. Check available temporary storage.')

def thumbnail(path):
    return subprocess.check_output(FF+['-i',str(path),'-frames:v','1','-vf','scale=640:360','-an','-f','image2pipe','-c:v','png','-'],env=CLEAN_ENV,stderr=subprocess.DEVNULL,timeout=15)

def demodulate(frame,w,h,xs,ys,single=False):
    y=np.frombuffer(frame,np.uint8).reshape(h,w)
    v=np.zeros((135,240),np.float32)
    for yy in ys:
        for xx in xs:v+=y[yy[:,None],xx]
    v/=4
    if single:return ((v-126).reshape(-1,8),None)
    m=v.reshape(45,3,80,3).mean((1,3))
    level=np.where(m>=126,198,54).astype(np.float32)
    return ((v-level.repeat(3,0).repeat(3,1)).reshape(-1,8),(m-126).reshape(-1,8))

def parse(sample,width,idx,n,count=30):
    p=np.packbits(sample[:width+12]>=0).tobytes()
    if zlib.crc32(p[:-4])!=fec.CRC.unpack(p[-4:])[0]:return
    magic,cell,seq,j=fec.HEADER.unpack_from(p)
    if magic!=b'OD' or cell!=CELLS[idx] or seq>=n or j>=count:return
    return seq,j,np.frombuffer(p,np.uint8,width,8)

def extract(path,w,h,n,widths,progress,output=None,*,repair=LEGACY_REPAIR):
    with tempfile.TemporaryFile(dir=path.parent) as spool, tempfile.TemporaryFile(dir=path.parent) as repairs:
        return _extract(path,w,h,n,widths,progress,output,spool,repairs,repair)

def _extract(path,w,h,n,widths,progress,output,spool,repairs,repair):
    count=frame_count(repair)
    gen=fec.generator(repair)
    # Sampling on normalized coordinates permits resized output.
    ys=[((np.arange(135)+v)*h/135).astype(int) for v in (.35,.65)]
    xs=[((np.arange(240)+v)*w/240).astype(int) for v in (.35,.65)]
    args=FF+['-i',str(path),'-an','-vf',f'scale={w}:{h},format=yuv420p,extractplanes=y','-fps_mode','passthrough','-frames:v',str(n*count+32),'-f','rawvideo','-']
    groups=[np.zeros((n,count),dtype=bool) for _ in widths]
    def offset(idx,s,j=0):
        return (n*count*sum(widths[:idx])+(count*s+j)*widths[idx])
    repaired=[{},{}]
    single=widths[1]==0
    active=[0] if single else ([0,1] if h>=700 else [1])
    windows=[[],[]]
    frames=0
    with subprocess.Popen(args,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,env=CLEAN_ENV) as proc:
        while True:
            buf=proc.stdout.read(w*h)
            if not buf:break
            if len(buf)!=w*h:raise Problem('The rendition ended with an incomplete frame.')
            samples=demodulate(buf,w,h,xs,ys,single)
            seq=frames//count
            for idx in active:
                width=widths[idx]
                entry=parse(samples[idx],width,idx,n,count)
                if entry:
                    s,j,data=entry
                    if not groups[idx][s,j]:
                        spool.seek(offset(idx,s,j));spool.write(data)
                        groups[idx][s,j]=True
                if seq>=n or repair!=LEGACY_REPAIR:continue
                win=windows[idx]
                win.append(samples[idx][8:8+width])
                if len(win)==count:
                    if groups[idx][seq].sum()<24:
                        # Aligned soft repair is only a candidate. The browser
                        # independently checks every GCM tag and the file digest.
                        sampleset=np.stack(win)
                        rows=np.packbits(sampleset>=0,axis=2).squeeze(2)
                        bad=int(np.count_nonzero(fec.product(fec.H,rows).any(axis=0)))
                        if (h>=700 or idx==1) and bad<min(width*.87,1150):
                            rows,count,changes=fec.decode_group(sampleset)
                            repairs.seek(offset(idx,seq));repairs.write(rows[:24].tobytes())
                            repaired[idx][seq]=changes
                    win.clear()
            frames+=1
            if frames%count==0:progress(min(frames/(n*count),1))
        if proc.wait(timeout=30):raise Problem('FFmpeg could not decode the returned rendition.')
    records={}
    with (output.open('wb') if output else io.BytesIO()) as dest:
        for idx in active:
            start=dest.tell()
            corrections=blocks=0
            width=widths[idx]
            for s,g in enumerate(groups[idx]):
                ids=np.flatnonzero(g)[:24].tolist()
                if len(ids)==24:
                    spool.seek(offset(idx,s))
                    coded=np.frombuffer(spool.read((ids[-1]+1)*width),np.uint8).reshape(-1,width)
                    data=coded if ids[-1]==23 else fec.product(fec.invert(gen[ids]),coded[ids])
                    dest.write(data.tobytes())
                elif frames==n*count and s in repaired[idx]:
                    repairs.seek(offset(idx,s))
                    dest.write(repairs.read(width*24))
                    corrections+=repaired[idx][s]
                else:continue
                blocks+=1
            if blocks!=n:dest.seek(start);dest.truncate()
            records[LAYERS[idx]]=dict(offset=start,length=dest.tell()-start,blocks=blocks,intact=int(groups[idx].sum()),corrections=corrections)
        return dict(layers=records,frames=frames),output if output else dest.getvalue()
