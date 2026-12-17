"""Movie key, archive, quality and backup regression. See stream_connection.py for mocked settings."""
from playwright.sync_api import sync_playwright
import tempfile,subprocess,shutil,os,time,secrets,sys,json
from pathlib import Path
url='http://127.0.0.1:'+os.getenv('PORT','3144')
with tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
    tmp=Path(tmp)
    src=tmp/'test.mp4'
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','testsrc2=size=512x288:rate=24:d=2',
        '-f','lavfi','-i','sine=frequency=350:duration=2','-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac',str(src)],check=True)
    b=p.chromium.launch(headless=True,executable_path=os.getenv('CHROMIUM') or shutil.which('chromium'))
    problems=[];bad=[];password=secrets.token_urlsafe(25)
    def fresh():
        pg=b.new_page(viewport={'width':1366,'height':960},accept_downloads=True)
        pg.on('pageerror',lambda e:problems.append(e.name))
        pg.on('request',lambda r:bad.append(True) if not r.url.startswith((url+'/', 'blob:')) or r.url.endswith(('/api/send','/api/check','/api/stream')) or password.encode() in (r.post_data_buffer or b'') else None)
        pg.goto(url);pg.wait_for_selector('#verified')
        assert not pg.evaluate('api.config.enabled'),'Only run on a local server without a Stream account'
        pg.set_default_timeout(20000)
        return pg
    def wait(expr,seconds=40):
        for _ in range(seconds*8):
            if problems:raise AssertionError(problems)
            if page.evaluate(expr):return
            page.wait_for_timeout(125)
        raise AssertionError((expr,page.inner_text('#status'),page.inner_text('#keyStatus')))
    def snap(name):
        if os.getenv('SNAP')=='1':page.screenshot(path='/tmp/odrm4-'+name+'.png',full_page=True)
    page=fresh();snap('start')
    page.click('#openSettings');page.wait_for_selector('#saveConnection:enabled')
    snap('settings')
    page.click('#keysTab');page.wait_for_selector('#generateKey:enabled');snap('keys')
    page.fill('#keyPass',password);page.fill('#keyAgain',password);page.click('#generateKey')
    wait('!!Vault.id')
    assert page.evaluate('!Vault.key.extractable') and not page.input_value('#keyPass')
    print('Settings and key generation passed',flush=True)
    backup=tmp/'backup.odrmkey'
    with page.expect_download() as event:page.click('#exportKey')
    event.value.save_as(backup)
    assert password.encode() not in backup.read_bytes() and set(json.loads(backup.read_text()))=={'format','id','salt','iv','sealed'}
    page.click('#preferences .close')
    page.set_input_files('#file',str(src))
    wait('!busy && !!selected')
    page.click('#targetMode')
    for goal in (5,51,95,100):
        page.locator('#target').fill(str(goal))
        assert page.is_disabled('#local')
        page.click('#previewPlan');wait('!busy',120)
        assert page.is_visible('#preflightTag') and page.is_visible('#sizeChange'),page.inner_text('#status')
        if goal!=100:assert page.evaluate('profile().low>=Number(mode)')
        print('Preview',goal,page.inner_text('#price'),page.inner_text('#sizeChange'),flush=True)
    snap('preview')
    page.click('#local');wait('!busy',200)
    assert page.is_visible('#verified') and page.is_visible('#saveMovie'),page.inner_text('#status')
    assert page.evaluate('enc.keyId===Vault.id')
    page.click('#showCipher');wait('filmShown && playing && !cipher.paused',30)
    page.click('#dismissCipher');wait('!playing')
    movie=tmp/'test.odrm'
    with page.expect_download() as event:page.click('#saveMovie')
    event.value.save_as(movie)
    assert movie.read_bytes()[:4]==b'ODR4' and b'ftyp' not in movie.read_bytes()[:60]
    print('Exact file encrypted, verified and archived. One-click encrypted playback passed.',flush=True)
    page.reload();page.wait_for_selector('#verified');assert page.evaluate('!Vault.id')
    page.click('#keyButton');page.wait_for_selector('#unlockKey:enabled')
    page.fill('#keyPass',secrets.token_hex(15));page.click('#unlockKey');wait("document.querySelector('#keyStatus').classList.contains('warn')")
    assert not page.evaluate('!!Vault.id')
    page.fill('#keyPass',password);page.click('#unlockKey');wait('!!Vault.id')
    page.set_input_files('#movieFile',str(movie));page.wait_for_selector('#playSaved')
    page.click('#playSaved .close')
    print('Reload, passphrase rejection, unlock and movie reopen passed.',flush=True)
    page.close();page=fresh()
    page.click('#keyButton');page.wait_for_selector('#generateKey:enabled')
    page.set_input_files('#keyFile',str(backup));page.wait_for_selector('#unlockKey:enabled')
    page.fill('#keyPass',password);page.click('#unlockKey');wait('!!Vault.id')
    tampered=tmp/'bad.odrm'
    data=bytearray(movie.read_bytes());data[-1]^=1;tampered.write_bytes(data)
    page.set_input_files('#movieFile',str(tampered))
    wait("document.querySelector('#keyStatus').classList.contains('warn')")
    assert page.is_hidden('#playSaved')
    page.set_input_files('#movieFile',str(movie));page.wait_for_selector('#playSaved')
    assert page.evaluate("document.querySelector('#savedPlayback').videoWidth===512")
    assert not problems and not bad,(problems,bad)
    print('Clean browser recovery, corruption rejection and no external calls passed.',flush=True)
    b.close()
