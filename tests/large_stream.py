"""Offline large-carrier regression. Run python tests/large_stream.py [plaintext bytes]."""
import hashlib,math,os,sys,tempfile,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import transport as t
import numpy as np

size=int(sys.argv[1]) if len(sys.argv)>1 else 104390000
n=math.ceil(size/(24*t.CAP[0]-20))
width=math.ceil((math.ceil(size/n)+20)/24)
length=n*24*width
with tempfile.TemporaryDirectory() as folder:
    root=Path(folder)
    carrier=root/'encrypted.mp4'
    output=root/'local.mp4'
    started=time.monotonic()
    def checkpoint(stage):
        print(stage,round(time.monotonic()-started,2),flush=True)
    def progress(p):
        if round(p*n)%200==0:checkpoint(str(round(p*n))+'s')
    print('plaintext',size,'padded encrypted',length,'seconds',n,'width',width,flush=True)
    data=root/'payload'
    with data.open('wb') as f:
        for pos in range(0,length,1024**2):f.write(os.urandom(min(length-pos,1024**2)))
    cipher=np.memmap(data,dtype=np.uint8,mode='r')
    t.make_carrier(carrier,n,(width,0),cipher,progress)
    checkpoint('upload '+str(carrier.stat().st_size))
    t.local_pass(carrier,output,1920,1080)
    checkpoint('rendition '+str(output.stat().st_size))
    report,result=t.extract(output,1920,1080,n,(width,0),progress,root/'returned',repair=t.DEFAULT_REPAIR)
    assert result.stat().st_size==length and hashlib.sha256(np.memmap(result,dtype=np.uint8,mode='r')).digest()==hashlib.sha256(cipher).digest(),report
    checkpoint(str(report)+' exact')
