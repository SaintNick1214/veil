"""Browser regression test: real AES/GCM, signed URL fixture interception, actual Play and seek."""
import argparse
from dataclasses import replace
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import time
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright
from byte_checks import ROOT,running
from compare_delivery import hls
from mux_watch import FAKE,site,watch
from repair_cadence import fixture
import transport as transport

def main(chrome):
    # Never use a live Stream/Mux binding; every recipe uses synthetic test media.
    os.environ.pop('OWNER_ORIGIN',None)
    with tempfile.TemporaryDirectory() as x, sync_playwright() as pw:
        x=Path(x)
        src=x/'test.mp4'
        subprocess.run(transport.FF+['-f','lavfi','-i','testsrc2=size=1280x720:rate=24:duration=4',
                        '-f','lavfi','-i','sine=frequency=400:duration=4','-pix_fmt','yuv420p',
                        '-c:v','libx264','-threads','2','-preset','veryfast','-crf','37','-c:a','aac',
                        '-movflags','+faststart',str(src)],check=True)
        subprocess.run([sys.executable,ROOT/'viewer/build.py',x/'site','--mux'],check=True)
        browser=pw.chromium.launch(executable_path=chrome,args=['--disable-dev-shm-usage'])
        with running(site(x/'site')) as origin:
            for r,legacy in ((6,True),(0,False),(2,False),(6,False),(10,False)):
                folder=x/f'{r}-{int(legacy)}';folder.mkdir()
                carrier,proof=fixture(folder,r,src.read_bytes(),legacy)
                view=origin+'/'+proof.watch(FAKE,int(time.time())+900,1080)
                got=watch(browser,origin,view,proof.digest,'ok',carrier)
                assert got['sha256Match'] and got['seekMs'] is not None
                if r==2:
                    # In-scope negative: the cadence change still parses but the
                    # authenticated record data must reject the altered metadata.
                    corrupt=replace(proof,repair=0)
                    wrong=origin+'/'+corrupt.watch(FAKE,int(time.time())+900,1080)
                    assert not watch(browser,origin,wrong,proof.digest,'wrong',carrier)['visible']
                    stream=x/'simulate.mp4'
                    transport.local_pass(carrier,stream,1920,1080)
                    hls_test(browser,origin,proof,stream)
                if r==10:
                    # Actually drop 10 data frames in the first group. The browser
                    # must use the parity rows numbered 24 through 33.
                    dropped=x/'dropped.mp4'
                    subprocess.run(transport.FF+['-i',str(carrier),'-vf',
                        "select='not(between(n,4,13))',setpts=N/(30*TB)",'-an',
                        '-c:v','libx264','-threads','2','-preset','veryfast','-crf','12','-g','60',
                        '-movflags','+frag_keyframe+empty_moov+default_base_moof+skip_trailer',
                        str(dropped)],check=True)
                    hls_test(browser,origin,proof,dropped)
                    print('Browser recovered ten dropped data frames',flush=True)
                print('codec/range/seek verified',r,'legacy' if legacy else 'versioned',flush=True)
        owner_test(browser,src)
        browser.close()

def hls_test(browser,origin,proof,video):
    context=browser.new_context()
    fixtures=hls(video)
    base='https://customer-test.cloudflarestream.com/'
    signed=base+'a.b.c/manifest/video.m3u8'
    requests=[]
    def route(route):
        u=route.request.url
        if u.startswith(origin+'/'):return route.continue_()
        assert u.startswith(base+'a.b.c/manifest/') and route.request.method=='GET'
        assert not any(route.request.headers.get(k) for k in ('authorization','referer','cookie'))
        name=u.rsplit('/',1)[-1];requests.append(name)
        return route.fulfill(status=200,body=fixtures[name],headers={'Access-Control-Allow-Origin':origin},
                             content_type='application/vnd.apple.mpegurl' if name.endswith('m3u8') else 'video/mp4')
    context.route('**/*',route)
    page=context.new_page()
    page.goto(origin+'/'+proof.watch(signed,int(time.time())+900,1080))
    page.wait_for_selector('#movie:visible',timeout=45000)
    assert page.evaluate('movie.videoWidth===1280 && movie.readyState>=2')
    page.evaluate('()=>{movie.pause();movie.currentTime=2}')
    page.wait_for_function('()=>!movie.seeking && movie.currentTime===2')
    assert 'video.m3u8' in requests and 'init.mp4' in requests and any(n.endswith('.m4s') for n in requests)
    assert page.evaluate('!location.hash')
    context.close()
    print('HLS signed-only fixture authenticated and sought',flush=True)

def owner_test(browser,src):
    import uvicorn
    sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    os.environ['PORT']=str(port)
    import server
    uv=uvicorn.Server(uvicorn.Config(server.app,log_level='critical',access_log=False))
    thread=threading.Thread(target=uv.run,kwargs={'sockets':[sock]},daemon=True)
    thread.start()
    while not uv.started:time.sleep(.05)
    origin=f'http://127.0.0.1:{port}'
    context=browser.new_context()
    def route(route):
        assert route.request.url.startswith((origin+'/','blob:'))
        assert not route.request.url.endswith(('/api/send','/api/share'))
        route.continue_()
    context.route('**/*',route)
    page=context.new_page()
    try:
        page.goto(origin)
        page.wait_for_selector('#verified')
        assert page.input_value('#repairFrames')=='2'
        assert page.evaluate('api.config.defaultRepairFrames===2')
        page.set_input_files('#file',str(src))
        page.wait_for_function('()=>ready&&!busy')
        page.click('#previewPlan')
        page.wait_for_function('()=>!busy')
        page.click('#local')
        page.wait_for_function('()=>!busy && !!api.state?.report',timeout=60000)
        assert page.is_visible('#verified'),page.inner_text('#status')
        assert page.evaluate('enc.repair===2 && api.state.repairFrames===2 && api.state.report.frames===enc.n*26')
        page.select_option('#repairFrames','0')
        assert page.evaluate('!canReuseUpload()')
        page.click('#classicMode')
        page.click('#local')
        page.wait_for_function('()=>!busy && !!api.state?.report',timeout=60000)
        assert page.is_visible('#verified'),page.inner_text('#status')
        assert page.evaluate('enc.repair===0 && api.state.repairFrames===0 && api.state.encoder==="classic" && api.state.report.frames===enc.n*24')
        print('Owner defaults to +2, explicit +0 with Classic, no provider network',flush=True)
    finally:
        context.close();uv.should_exit=True;thread.join(timeout=5);sock.close()

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--chrome',default=os.getenv('CHROMIUM'));a=p.parse_args();main(a.chrome)
