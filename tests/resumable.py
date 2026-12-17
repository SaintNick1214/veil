"""Simulate Stream private tus, including a lost acknowledgement. No network."""
import base64,hashlib,os,sys,tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
os.environ.pop('cf_key',None)
os.environ.pop('CF_ACCOUNT_ID',None)
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import stream,transport

root='https://api.cloudflare.com/client/v4/accounts/'+'a'*32+'/stream'
uid='c'*32
endpoint='https://upload.videodelivery.net/tus/fixture'
class Service:
    def __init__(self,size,private=True,location=endpoint):
        self.offset=self.issued=self.resumed=self.writes=0
        self.size=size;self.private=private;self.location=location
        self.sha=hashlib.sha256()
    def request(self,method,url,headers,**kwargs):
        assert not kwargs['follow_redirects']
        if url==root+'?direct_user=true':
            self.issued+=1
            assert headers['Tus-Resumable']=='1.0.0' and method=='POST'
            assert headers['Authorization']=='Bearer fixture'
            assert int(headers['Upload-Length'])==self.size
            fields=headers['Upload-Metadata'].split(',')
            assert 'requiresignedurls' in fields
            pairs={k:base64.b64decode(v).decode() for k,v in (p.split(' ',1) for p in fields if ' ' in p)}
            assert pairs['maxDurationSeconds']=='36000' and 'expiry' in pairs
            return SimpleNamespace(status_code=201,headers={'location':self.location,'stream-media-id':uid})
        if url==root+'/'+uid:
            assert method=='GET' and headers['Authorization']=='Bearer fixture'
            return SimpleNamespace(status_code=200,json=lambda:dict(success=True,result=dict(
                uid=uid,requireSignedURLs=self.private,status=dict(state='pendingupload'))))
        assert url==endpoint and 'Authorization' not in headers and headers['Tus-Resumable']=='1.0.0'
        if method=='HEAD':
            self.resumed+=1
        else:
            assert method=='PATCH' and int(headers['Upload-Offset'])==self.offset
            assert headers['Content-Type']=='application/offset+octet-stream'
            chunk=kwargs['content']
            assert 5*1024**2<=stream.CHUNK<=200*1024**2 and stream.CHUNK%(256*1024)==0
            assert len(chunk)==min(self.size-self.offset,stream.CHUNK)
            self.writes+=1;self.offset+=len(chunk);self.sha.update(chunk)
            if self.writes==2:raise ConnectionError('simulated lost response')
        return SimpleNamespace(status_code=204,headers={'upload-offset':str(self.offset),'upload-length':str(self.size)})

def expect_error(f):
    try:f()
    except transport.Problem:return
    raise AssertionError('Expected rejection')

def main():
    stream.configure(('a'*32,'fixture'))
    with tempfile.TemporaryDirectory() as directory:
        path=Path(directory)/'carrier.mp4'
        size=347_320_000
        with path.open('wb') as f:
            for pos in range(0,size,stream.CHUNK):
                f.seek(pos);f.write(str(pos).encode())
            f.truncate(size)
        def job():return SimpleNamespace(uid=None,n=36000,carrier=path,name='odrm-test-fixture',update=lambda **k:None)
        for service in (Service(size,False),Service(size,location='https://bad.invalid/')):
            with patch.object(stream,'httpx',service):
                expect_error(lambda:stream.publish(job()))
                assert service.writes==0
        service=Service(size);j=job()
        with patch.object(stream,'httpx',service):
            expect_error(lambda:stream.publish(j))
            assert j.uid==uid and j.tus_url==endpoint and service.offset==2*stream.CHUNK
            stream.tus_send(j)
            assert j.tus_url is None and service.offset==size and service.issued==service.resumed==1
            with path.open('rb') as f:
                sha=hashlib.sha256()
                while part:=f.read(1024**2):sha.update(part)
            assert sha.digest()==service.sha.digest()
        print('Private tus, byte offsets, lost reply, HEAD resume, one reservation, host and privacy checks passed.',size,service.writes)
    for n,magic,b in [(240,b'ODC3',0),(255,b'ODC2',438),(256,b'ODC4',0),(1078,b'ODC4',0),(36000,b'ODC5',438)]:
        data=transport.START.pack(magic,n,4038,b)
        assert transport.layout(data,10+n*24*(4038+b))==(n,(4038,b))
    for n,magic in [(36001,b'ODC4'),(256,b'ODC3'),(0,b'ODC4')]:
        expect_error(lambda:transport.layout(transport.START.pack(magic,n,4038,0),10+n*24*4038))
    print('Legacy and extended headers and the provider duration boundary passed.')
if __name__=='__main__':main()
