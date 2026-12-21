"""End-to-end passive VEIL identification and grant checks. Loopback only."""
import argparse
import collections
import contextlib
import http.server
from pathlib import Path
import secrets
import socket
import subprocess
import tempfile
import threading
import time

import uvicorn
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

from browsers import browser, open_player, toolbar, diagnostics
from smoke import WATCH, Server, Storage, cli, key_text, running, small_fixture, watch_link
from build import build
from grants.api import Service
from grants.store import Store
from grants.policy import execute


@contextlib.contextmanager
def service(root, port=0):
    master = root / 'issuer-master'
    master.touch(mode=0o600)
    master.write_bytes(secrets.token_bytes(32))
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', port))
        issuer = 'http://127.0.0.1:' + str(sock.getsockname()[1])
        store = Store(root / 'policy', issuer, master, initialize=True)
        api = Service(store, secrets.token_bytes(32), [WATCH])
        requests = collections.Counter()

        async def app(scope, receive, send):
            if scope.get('method') == 'POST':
                requests[scope['path'].split('/')[-1]] += 1
            await api(scope, receive, send)

        config = uvicorn.Config(app, access_log=False, proxy_headers=False,
                                lifespan='off', log_level='critical')
        server = uvicorn.Server(config)
        thread = threading.Thread(target=server.run, kwargs={'sockets':[sock]}, daemon=True)
        thread.start()
        try:
            for _ in range(100):
                if server.started:
                    break
                time.sleep(.05)
            assert server.started
            yield store, requests
        finally:
            server.should_exit = True
            thread.join(5)


def exercise(name, binary, root, packages=None):
    small_fixture(root)
    ident = cli('encode', root/'input.mp4', '--store', root/'objects',
                '--key-out', root/'private/key.odrk', '--captions', root/'cc.vtt')['id']
    secret = secrets.token_bytes(32)
    key = (root/'private/key.odrk').read_text().strip()
    password = secrets.token_urlsafe(24)
    # The visible public video is an inert synthetic preview. It never contains
    # a key, storage locator, or any frames of the private test clip.
    preview = subprocess.check_output(['ffmpeg','-v','error','-f','lavfi','-i',
        'color=c=blue:s=320x180:r=10:d=6','-c:v','libx264','-movflags',
        'frag_keyframe+empty_moov','-f','mp4','pipe:1'])

    class Publisher(Storage):
        def do_GET(self):
            if self.path.startswith('/objects/'):
                if self.headers.get('Range','').startswith('bytes=0-'):
                    self.server.opens += 1
                return super().do_GET()
            self.path = self.path.split('?')[0]
            if self.path == '/sample.bin':
                return self.file(root/'objects'/(ident+'.odrb'), 'application/octet-stream')
            if self.path.endswith('.mp4'):
                self.send_response(200)
                self.send_header('Content-Type','video/mp4')
                if self.path != '/plain.mp4':
                    label = '0'*32 if self.path == '/second.mp4' else ident
                    self.send_header('Server-Timing', f'veil;desc="odrb2.{label}"')
                if self.path == '/allowed.mp4':
                    self.send_header('Timing-Allow-Origin', other)
                payload = preview
            else:
                video = '<video controls width="320" src="/preview.mp4"></video>'
                pages = {
                    '/ordinary': '<video controls src="/plain.mp4"></video>',
                    '/hint': f'<video controls data-veil-id="{ident}" src="/plain.mp4"></video>',
                    '/raw': '<video controls src="/sample.bin"></video>',
                    '/hidden': '<div style="opacity:0">'+video+'</div>',
                    '/ambiguous': video + '<video controls src="/second.mp4"></video>',
                    '/cross': f'<video controls src="{base}/allowed.mp4"></video>',
                    '/opaque': f'<video controls src="{base}/preview.mp4"></video>',
                }
                payload = ('<!doctype html><meta name="referrer" content="no-referrer">'
                           + pages.get(self.path,video).replace('.mp4"', '.mp4?visit='+secrets.token_hex(4)+'"')).encode()
                self.send_response(200)
                self.send_header('Content-Type','text/html')
            self.send_header('Content-Length',str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    def publisher(port=0):
        server = Server(('127.0.0.1',port),root/'objects',secret,WATCH)
        server.RequestHandlerClass = Publisher
        server.reads = server.opens = 0
        server.large = server.seeking = False
        return server

    storage = publisher(8911 if packages else 0)
    stage = 'initialize'
    profile = root/'profile'
    extension = packages or root/'extension'
    with running(storage) as base, running(publisher()) as other, service(root, 8912 if packages else 0) as (store, requests):
        link = watch_link(base,secret,ident)
        def owner(op, **kwargs):
            return execute(store,op,{'issuer':store.issuer,**kwargs})
        owner('asset', name='synthetic', key=key, link=link)
        grant = owner('grant', name='test', asset=ident)['id']
        code = owner('invite',id=grant)['invite']
        if not packages:
            build(extension,base,[store.issuer])

        def el(ident):
            return d.find_element(By.ID,ident)
        def wait(check):
            WebDriverWait(d,12,poll_frequency=.15).until(lambda _: check())
        def status(text):
            wait(lambda: text in el('status').text)
        def movie():
            wait(lambda: d.execute_script("const v=document.querySelector('video');return v.videoWidth===1280 && v.readyState>=2"))
            assert 'ready.' in el('status').text
            assert d.execute_script("return document.querySelector('video').paused")
        def go(path, origin=base):
            d.switch_to.window(web)
            d.get(origin+path+'?visit='+secrets.token_hex(4))
            if path != '/raw':
                wait(lambda: d.execute_script("return document.querySelector('video').readyState>=1"))
            time.sleep(.8)
            assert not any(s in d.page_source for s in [link,key,code,password])
            assert d.execute_script("""return !window.chrome?.storage && !window.browser?.storage &&
                !document.querySelector('iframe') && [...document.querySelectorAll('video')].every(v=>
                !v.currentSrc.startsWith('blob:') && v.paused && v.currentTime<.3)""")
        def badge(want):
            if name=='chrome':
                d.switch_to.window(player)
                result = d.execute_async_script("""
                const done=arguments[0]; chrome.tabs.query({}).then(async ts=>{
                  const tab=ts.find(t=>t.url?.startsWith('http://127.0.0.1:'));
                  done(tab ? await chrome.action.getBadgeText({tabId:tab.id}) : 'missing');
                })""")
            else:
                d.switch_to.window(web)
                with d.context('chrome'):
                    selector = '#private-player_veil_invalid-BAP'
                    d.execute_script("document.querySelector('#unified-extensions-button').click()")
                    time.sleep(.32)
                    result = d.execute_script("return document.querySelector(arguments[0])?.getAttribute('badge')||''",selector)
                    if want != result:
                        print('UI badge',d.execute_script("return Array.from(document.querySelectorAll('[id*=private-player], [id*=private-player] [badge]'),el=>[el.id,el.getAttribute('badge'),el.getAttribute('tooltiptext')])"))
                    d.execute_script("document.querySelector('#unified-extensions-button').click()")
            assert result == want, ('badge',result,want)
            d.switch_to.window(player)
        def unlock(create=False):
            el('pass').send_keys(password)
            if create:
                el('confirm').send_keys(password)
            el('unlock').click()
            wait(lambda: el('lock').is_displayed())
        def enable():
            el('enable').click()
            wait(lambda: el('disable').is_displayed())
        def no_access(path, expected='', origin=base):
            before = storage.reads, requests.copy()
            go(path,origin)
            badge(expected)
            assert (storage.reads,requests) == before and not el('movie').is_displayed()
        def automatic(path='/watch'):
            before = storage.reads
            go(path)
            wait(lambda: storage.reads > before)
            badge('VEIL')
            movie()
        def save(value):
            el('grant').send_keys(link)
            el('key').send_keys(value)
            if not el('remember').is_selected():
                el('remember').click()
            el('start').click()
        @contextlib.contextmanager
        def debug():
            try:
                yield
            except Exception as err:
                import traceback
                print(name,'stage',stage,'line numbers',[t.lineno for t in traceback.extract_tb(err.__traceback__) if t.filename==__file__],flush=True)
                if d.current_url.startswith(('http://127.0.0.1:',)):
                    print(d.execute_script("const v=document.querySelector('video');return [v.paused,v.readyState,v.currentTime,performance.getEntriesByType('resource').filter(e=>e.initiatorType==='video').map(e=>[e.responseStatus,e.workerStart,e.redirectStart,e.serverTiming?.length])]"))
                d.switch_to.window(player)
                diagnostics(d)
                raise
        try:
            with browser(name,binary,extension,profile) as (d,ext), debug():
                web,player = open_player(d,ext)
                stage = 'pre-consent'
                no_access('/watch')
                toolbar(d,web,player,name,ident)
                status('VEIL video detected')
                assert storage.reads == 0
                enable()
                stage = 'locked toolbar badge'
                no_access('/watch','VEIL')
                status('VEIL video detected')
                stage = 'badge without a player'
                player_url = d.current_url
                d.close()
                d.switch_to.window(web)
                go('/ordinary')
                go('/watch')
                assert len(d.window_handles)==1 and storage.reads==0
                d.switch_to.new_window('tab')
                player = d.current_window_handle
                d.get(player_url)
                wait(lambda: el('unlock').is_displayed())
                badge('VEIL')
                assert not el('movie').is_displayed()
                go('/watch')
                d.switch_to.window(player)
                status('VEIL video detected')
                print('PASS toolbar badge with closed player and no added tabs')
                unlock(True)
                stage = 'no eligible key'
                no_access('/watch','VEIL')
                status('No saved access')
                stage = 'wrong key'
                save(key_text(ident,secrets.token_bytes(32)))
                status('Authentication failed')
                assert not el('saved').text and not el('movie').is_displayed()
                stage = 'save manually'
                save(key)
                movie()
                el('stop').click()
                print('PASS no-marker toolbar, consent, locked/absent badge, wrong key rejected, save')
                for path in ['/ordinary','/hint','/hidden','/ambiguous']:
                    stage = path
                    no_access(path,'VEIL' if path == '/ambiguous' else '')
                    if path == '/ordinary':
                        d.switch_to.window(web)
                        d.execute_script("const v=document.querySelector('video');v.muted=true;v.play()")
                        wait(lambda:d.execute_script("return document.querySelector('video').currentTime>.2"))
                stage = 'same-page source change'
                go('/watch')
                badge('VEIL')
                movie()
                # An authenticated stream may still be buffering. A new playback
                # always requests the authenticated header starting at byte zero.
                before = storage.opens, requests.copy()
                d.switch_to.window(web)
                d.execute_script("document.querySelector('video').src='/plain.mp4?replacement'")
                wait(lambda:d.execute_script("return document.querySelector('video').readyState>=1"))
                time.sleep(.65)
                badge('')
                assert (storage.opens,requests)==before
                el('stop').click()
                stage = 'passive preview'
                automatic()
                el('stop').click()
                stage = 'actual ODRB bytes'
                automatic('/raw')
                el('stop').click()
                print('PASS ordinary playback, spoofed hint, hidden and ambiguous, playable preview + raw ODRB automatic')
                stage = 'port isolation'
                no_access('/watch',origin=other)
                toolbar(d,web,player,name,'No VEIL signal available. Ordinary playback stays unchanged.')
                enable()
                stage = 'different publisher, opaque and opt-in cross-origin'
                no_access('/watch',origin=other)
                no_access('/opaque',origin=other)
                no_access('/cross','VEIL',other)
                status('No saved access')
                print('PASS exact origin, untrusted publisher, no timing opt-in, allowed cross-origin badge only')
                stage = 'saved but locked'
                el('lock').click()
                no_access('/watch','VEIL')
                status('Unlock your vault')
            with browser(name,binary,extension,profile) as (d,ext), debug():
                web,player = open_player(d,ext)
                stage = 'restart'
                no_access('/watch','VEIL')
                status('Unlock your vault')
                no_access('/ordinary')
                before = storage.reads
                unlock()
                time.sleep(.6)
                assert storage.reads == before and not el('movie').is_displayed()
                el('lock').click()
                no_access('/watch','VEIL')
                unlock()
                movie()
                el('stop').click()
                automatic()
                el('saved').find_elements(By.TAG_NAME,'button')[-1].click()
                d.switch_to.alert.accept()
                status('forgotten')
                assert not el('saved').text
                print('PASS restart locked, unlock re-check, automatic saved access, forget')
                stage = 'enroll'
                el('deviceInvite').send_keys(code)
                el('deviceJoin').click()
                alert = WebDriverWait(d,5).until(EC.alert_is_present())
                assert store.issuer in alert.text
                alert.accept()
                wait(lambda:'Device enrolled' in el('deviceNote').text)
                stage = 'untrusted hint with valid grant'
                no_access('/hint')
                toolbar(d,web,player,name,ident)
                status('Unverified page hint')
                assert requests['challenge']==0
                stage = 'automatic device only'
                automatic()
                assert not el('saved').text and requests['issue']==1
                owner('revoke',id=grant)
                assert el('movie').is_displayed()
                el('stop').click()
                stage = 'revoked grant'
                before = storage.reads
                go('/watch')
                badge('VEIL')
                status('Access denied')
                assert storage.reads==before and not el('movie').is_displayed()
                assert requests['challenge']>=2
                el('disable').click()
                wait(lambda:el('enable').is_displayed())
                no_access('/watch')
                print('PASS enrolled grant on first open, revoke denied before reads, disabled site')
        except Exception as error:
            detail = str(error) if isinstance(error,AssertionError) and 'badge' in str(error) else ''
            raise RuntimeError(f'{name} failed at {stage} ({type(error).__name__}) {detail}') from None


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--chrome',type=Path)
    parser.add_argument('--firefox',type=Path)
    parser.add_argument('--packages', type=Path, help='Existing desktop build using store 8911 and issuer 8912')
    args = parser.parse_args()
    if not (args.chrome or args.firefox):
        parser.error('Supply a browser binary')
    packages = vars(args).pop('packages')
    if packages:
        packages = packages.resolve()
        assert (packages/'chrome/manifest.json').is_file() and len(list(packages.glob('*.xpi'))) == 1
    for name,binary in vars(args).items():
        if binary:
            with tempfile.TemporaryDirectory(prefix='veil-discovery-') as tmp:
                exercise(name,binary,Path(tmp).resolve(),packages)
