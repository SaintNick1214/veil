"""Local synthetic track map and exact ciphertext transport checks."""
import tempfile, sys, subprocess, os, time, shutil, json, hashlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import media, transport as t
def run(*args):
    return subprocess.check_output(['ffmpeg','-loglevel','error','-nostdin','-y',*map(str,args)])
def fixture(root,size='640x360',seconds=2):
    srt=root/'captions.srt'
    srt.write_text('1\n00:00:00,000 --> 00:00:00,800\nINDIGO-SECRET-582\n\n')
    src=root/'original.mp4'
    run('-f','lavfi','-i',f'color=c=teal:size={size}:rate=5:d={seconds}','-f','lavfi','-i',
        f'sine=frequency=330:duration={seconds}','-f','lavfi','-i',f'sine=frequency=660:duration={seconds}',
        '-i',srt,'-map','0','-map','1','-map','2','-map','3','-c:v','libx264','-pix_fmt','yuv420p',
        '-threads','4','-preset','veryfast','-c:a','aac','-c:s','mov_text',src)
    return src
def test():
    with tempfile.TemporaryDirectory() as d:
        root=Path(d)
        src=fixture(root,'5120x2880',1)
        for mode,subs,dims in [('encrypt','encrypt',[1920,1080]),('clear','encrypt',None),('remove','remove',None)]:
            folder=root/mode
            folder.mkdir()
            shutil.copyfile(src,folder/'source')
            if mode=='encrypt':shutil.copyfile(root/'captions.srt',folder/'extra')
            files,h=media.transform(folder,dict(action='edit',audio=mode,subs=subs,dims=dims,format='srt'))
            streams=media.inspect(files[0])
            assert len(streams['audio'])==(2 if mode=='encrypt' else 0),streams
            assert len(streams['subtitle'])=={'encrypt':2,'clear':1,'remove':0}[mode]
            print(mode,h,flush=True)
            if mode=='clear':
                assert len(media.inspect(files[1])['audio'])==2
                join=root/'join'
                join.mkdir()
                shutil.copyfile(files[0],join/'source')
                shutil.copyfile(files[1],join/'extra')
                joined,_=media.transform(join,dict(action='join'))
                assert len(media.inspect(joined[0])['audio'])==2
                cc=root/'cc'
                cc.mkdir()
                shutil.copyfile(joined[0],cc/'source')
                vtt,_=media.transform(cc,dict(action='cc',index=0))
                assert 'INDIGO-SECRET' in vtt[0].read_text()
                path=root/'carrier.mp4'
                received=root/'received.mp4'
                n=3
                packet=os.urandom(n*24*4038)
                now=time.monotonic()
                t.make_carrier(path,n,(4038,0),packet,lambda p:None)
                mid=time.monotonic()
                t.add_audio(path,files[1].read_bytes(),t.duration(n,t.DEFAULT_REPAIR))
                t.local_pass(path,received,1920,1080)
                report,data=t.extract(received,1920,1080,n,(4038,0),lambda p:None,repair=t.DEFAULT_REPAIR)
                assert packet==data and len(media.inspect(received)['audio'])==2
                print('Carrier',n,'s, threads',t.THREADS,'encode',round(mid-now,2),'s, total',round(time.monotonic()-now,2),'s',report,flush=True)
if __name__=='__main__':test()
