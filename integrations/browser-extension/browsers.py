"""Synthetic extension integration checks with real WebDriver and isolated profiles."""
import contextlib
import secrets
import shutil
import time

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service as ChromeService
from selenium.webdriver.firefox.service import Service as FirefoxService
from selenium.webdriver.support.ui import WebDriverWait


@contextlib.contextmanager
def browser(name, binary, build, profile, *, local_ui=True, default_media=False):
    from smoke import browser_id
    profile.mkdir(exist_ok=True)
    if name == 'chrome':
        ext = build / 'chrome'
        base = 'chrome-extension://' + browser_id(ext) + '/'
        opts = webdriver.ChromeOptions()
        opts.binary_location = str(binary)
        for arg in ['--headless=new', '--user-data-dir=' + str(profile),
                    '--load-extension=' + str(ext), '--disable-extensions-except=' + str(ext),
                    '--no-first-run', '--no-default-browser-check', '--disable-background-networking',
                    '--window-size=1360,940'] + ([] if default_media else ['--mute-audio']):
            opts.add_argument(arg)
        opts.add_experimental_option('prefs', {'credentials_enable_service': False, 'profile.password_manager_enabled':False})
        driver = webdriver.Chrome(options=opts, service=ChromeService(executable_path=shutil.which('chromedriver')))
    else:
        opts = webdriver.FirefoxOptions()
        opts.accept_insecure_certs = False
        opts.binary_location = str(binary)
        opts.add_argument('-headless')
        opts.add_argument('-profile')
        opts.add_argument(str(profile))
        addon_id = 'private-player@veil.invalid'
        base = None
        opts.set_preference('signon.rememberSignons', False)
        if not default_media:
            opts.set_preference('media.volume_scale', '0.0')
        driver = webdriver.Firefox(options=opts, service=FirefoxService(service_args=['--allow-system-access'] if local_ui else [],executable_path=shutil.which('geckodriver')))
    try:
        if name == 'firefox':
            assert driver.install_addon(str(next(build.glob('*.xpi'))), temporary=True) == addon_id
        print(name,driver.capabilities['browserVersion'],'installed',flush=True)
        driver.set_page_load_timeout(25)
        yield driver, base
    finally:
        driver.quit()



def open_player(d, base):
    if base:
        web = d.current_window_handle
        d.switch_to.new_window('tab')
        d.get(base + 'player.html')
        player = d.current_window_handle
    else:
        def welcome(d):
            for handle in d.window_handles:
                d.switch_to.window(handle)
                if d.current_url.startswith('moz-extension://') and d.current_url.endswith('/player.html'):
                    return handle
        player = WebDriverWait(d, 8).until(welcome)
        d.switch_to.new_window('tab')
        web = d.current_window_handle
        d.switch_to.window(player)
    WebDriverWait(d, 8).until(lambda _: d.find_element(By.ID, 'unlock').is_displayed())
    return web, player


def toolbar(d, web, player, name, expected):
    if name == 'chrome':
        d.switch_to.window(player)
        # Actual installed popup. Let the source tab regain focus before opening.
        d.execute_script("setTimeout(() => chrome.action.openPopup(), 700)")
        d.switch_to.window(web)
    else:
        d.switch_to.window(web)
        # Firefox needs WebDriver's privileged UI mode for its own toolbar.
        with d.context('chrome'):
            d.execute_script("document.querySelector('#unified-extensions-button').click()")
            selector = '#private-player_veil_invalid-BAP'
            WebDriverWait(d, 5).until(lambda _: d.execute_script(
                "return !!document.querySelector(arguments[0])?.getClientRects().length", selector))
            d.execute_script("document.querySelector(arguments[0]).click()", selector)
    time.sleep(1.8)
    d.switch_to.window(player)
    WebDriverWait(d, 8).until(lambda _: d.find_element(By.ID,'object').text == expected)


def jelly_details(d, jelly, ident):
    from smoke import JELLYFIN
    version, password, item = jelly
    d.get(JELLYFIN + '/web/index.html')
    def visible(selector):
        return next((el for el in d.find_elements(By.CSS_SELECTOR,selector) if el.is_displayed()), None)
    wait = WebDriverWait(d, 18)
    wait.until(lambda _: visible('input[type=text]')).send_keys('local-test')
    wait.until(lambda _: visible('input[type=password]')).send_keys(password, '\ue007')
    wait.until(lambda _: not visible('input[type=password]'))
    d.get(JELLYFIN + '/web/index.html#!/details?id=' + item)
    wait.until(lambda _: any(ident in el.text for el in d.find_elements(
        By.CSS_SELECTOR, 'h1,h2,.detailPagePrimaryContainer .itemName') if el.is_displayed()))
    print('Jellyfin Web', version, 'displayed synthetic marker', flush=True)


def checks(name, binary, build, root, site, storage, ident, link, key, jelly):
    from odrm.format import key_text
    stage = 'launch'
    password = secrets.token_urlsafe(24)
    profile = root / (name + '-test')
    def el(id):
        return d.find_element(By.ID, id)
    def wait_for(fn, timeout=14):
        WebDriverWait(d,timeout).until(lambda _: fn())
    def status(text):
        wait_for(lambda: text in el('status').text)
    def submit(secret, grant=link):
        el('grant').send_keys(grant)
        if secret:
            el('key').send_keys(secret)
        if not el('remember').is_selected():
            el('remember').click()
        el('start').click()
    def movie():
        wait_for(lambda: d.execute_script("return document.querySelector('video').readyState>=2 && document.querySelector('video').videoWidth>0"), 28)
        assert 'ready.' in el('status').text
        assert not el('key').get_attribute('value') and not el('grant').get_attribute('value')
    def unlock(text):
        el('pass').send_keys(text)
        el('unlock').click()
    def manual_hint(web, player):
        d.switch_to.window(web)
        d.get(site+'/ordinary')
        time.sleep(.7)
        assert d.execute_script("return !document.querySelector('video').hasAttribute('src')")
        assert not d.execute_script("return !!(window.chrome?.storage || window.browser?.storage)")
        before = storage.reads
        d.get(site+'/marked')
        time.sleep(.9)
        assert storage.reads == before
        assert d.execute_script("return !document.querySelector('video').hasAttribute('src')")
        toolbar(d,web,player,name,ident)
        status('Unverified page hint')
        assert storage.reads == before
        el('saved').find_elements(By.TAG_NAME,'button')[0].click()
        movie()
    try:
        with browser(name,binary,build,profile) as (d,base):
            try:
                stage = 'first open'
                web, player = open_player(d,base)
                d.switch_to.window(web)
                d.get(site+'/marked')
                stage = 'toolbar on generic marker'
                toolbar(d,web,player,name,ident)
                assert el('source').text == site
                stage = 'opt in'
                el('enable').click()
                wait_for(lambda: el('disable').is_displayed())
                stage = 'create vault'
                el('pass').send_keys(password)
                el('confirm').send_keys(password)
                el('unlock').click()
                status('Vault unlocked.')
                stage = 'wrong viewing key'
                submit(key_text(ident, secrets.token_bytes(32)))
                status('Authentication failed')
                assert not el('movie').is_displayed() and not el('saved').text
                stage = 'authenticate and save'
                submit(key)
                movie()
                assert ident in el('saved').text
                assert link not in d.current_url and key not in d.current_url
                stage = 'seek, caption and audio'
                storage.seeking = True
                t = 10.5 if storage.large else 2
                d.execute_script("""const v=document.querySelector('video');v.muted=true;
                    v.textTracks[0].mode='showing';v.currentTime=arguments[0];v.play();""",t)
                wait_for(lambda: d.execute_script("""const v=document.querySelector('video');
                    return v.currentTime>arguments[0]+.1 && !v.seeking &&
                     v.textTracks[0].activeCues[0]?.text==='First caption'""", t))
                audible = d.execute_script("""const v=document.querySelector('video');
                    return v.webkitAudioDecodedByteCount>0 || v.mozHasAudio===true""")
                if name == 'chrome':
                    assert audible
                if storage.large:
                    if name == 'chrome':
                        assert 'Authenticated playback' in el('status').text
                        assert storage.max_seek_start > 32*1024*1024
                    else:
                        assert 'Verified movie' in el('status').text
                        print('Firefox authenticated full track before playback, in-memory seek.',flush=True)
                print('PASS toolbar, opt-in, wrong key rejected, saved, seek, active captions.',
                      'Audio indicator:', audible, 'max range start:', storage.max_seek_start, flush=True)
                el('stop').click()
                stage = 'manual hint only'
                manual_hint(web, player)
                print('PASS untouched ordinary page, a DOM hint requires explicit Play',flush=True)
                el('lock').click()
                assert not el('movie').is_displayed() and not el('saved').text
                stage = 'verify encrypted local storage'
                if name == 'chrome':
                    assert d.execute_async_script("""const [k,g,p,done]=arguments;
                    chrome.storage.local.get().then(data=>done(data.vault?.v===1 &&
                        [k,g,p].every(x=>!JSON.stringify(data).includes(x))))""",key,link,password)
            except Exception:
                diagnostics(d)
                raise
        stage = 'restart'
        with browser(name,binary,build,profile) as (d,base):
            try:
                web, player = open_player(d,base)
                assert el('unlock').text == 'Unlock vault' and not el('saved').text
                stage = 'wrong passphrase'
                unlock(secrets.token_urlsafe(20))
                status('Could not unlock')
                assert not el('saved').text
                stage = 'unlock after restart'
                unlock(password)
                status('Vault unlocked.')
                assert ident in el('saved').text
                print('PASS restart locked, wrong passphrase rejected, saved item recovered',flush=True)
                stage = 'post-restart hint only'
                if name == 'chrome':
                    print('Restored scripts:',d.execute_async_script("""const done=arguments[0];
                    chrome.scripting.getRegisteredContentScripts().then(s=>done(s.length))"""),flush=True)
                manual_hint(web,player)
                el('stop').click()
                stage = 'disable detection'
                el('disable').click()
                wait_for(lambda: el('enable').is_displayed())
                before = storage.reads
                d.switch_to.window(web)
                d.get(site+'/marked')
                time.sleep(1.1)
                assert storage.reads == before
                print('PASS disable, no new reads',flush=True)
                if jelly:
                    stage = 'stock Jellyfin Web sign in and details'
                    jelly_details(d,jelly,ident)
                    stage = 'Jellyfin toolbar and saved playback'
                    toolbar(d,web,player,name,ident)
                    from smoke import JELLYFIN
                    assert el('source').text == JELLYFIN
                    status('Unverified page hint')
                    assert storage.reads == before
                    el('saved').find_elements(By.TAG_NAME,'button')[0].click()
                    movie()
                    print('PASS stock Jellyfin details → toolbar hint → explicit Play with saved key → decoded frame',flush=True)
                    el('stop').click()
                    toolbar(d,web,player,name,ident)
                    stage = 'renew grant for Jellyfin and verify hint cannot auto-restore'
                    from smoke import watch_link
                    submit('',watch_link('http://127.0.0.1:' + str(storage.server_port),storage.key,ident))
                    movie()
                    assert 'Saved in this vault' in el('status').text
                    el('enable').click()
                    wait_for(lambda: el('disable').is_displayed())
                    el('stop').click()
                    before = storage.reads
                    d.switch_to.window(web)
                    d.refresh()
                    wait_for(lambda: any(ident in e.text for e in d.find_elements(
                        By.CSS_SELECTOR, 'h1,h2,.detailPagePrimaryContainer .itemName') if e.is_displayed()),24)
                    time.sleep(.9)
                    assert storage.reads == before
                    toolbar(d,web,player,name,ident)
                    status('Unverified page hint')
                    assert storage.reads == before
                    print('PASS Jellyfin heading alone cannot auto-restore even with saved key and site enabled',flush=True)
                    stage = 'ordinary playback in stock Jellyfin Web'
                    d.switch_to.window(web)
                    play = WebDriverWait(d,12).until(lambda _: next((b for b in d.find_elements(
                        By.CSS_SELECTOR,'.btnPlay') if b.is_displayed()),None))
                    play.click()
                    wait_for(lambda: d.execute_script("""return [...document.querySelectorAll('video')].some(
                        v=>v.videoWidth===640 && !v.paused && v.currentTime>.3)"""),24)
                    assert storage.reads == before
                    d.switch_to.window(player)
                    assert not el('movie').is_displayed()
                    print('PASS ordinary Jellyfin Web Play advances the 640px slate without a VEIL read',flush=True)
                else:
                    toolbar(d,web,player,name,ident)
                    status('Unverified page hint')
                stage = 'forget'
                el('saved').find_elements(By.TAG_NAME,'button')[-1].click()
                d.switch_to.alert.accept()
                status('forgotten')
                assert not el('saved').text and not el('movie').is_displayed()
                el('lock').click()
                unlock(password)
                status('Vault unlocked.')
                assert not el('saved').text
                print('PASS forget persisted after re-lock',flush=True)
            except Exception:
                diagnostics(d)
                raise
    except Exception as exc:
        # Exception messages and WebDriver traces can contain input values.
        raise RuntimeError(f'{name} failed at {stage} ({type(exc).__name__})') from None


def diagnostics(driver):
    try:
        if driver.current_url.startswith(('chrome-extension://','moz-extension://')):
            print('VEIL status:',driver.find_element(By.ID,'status').text,
                  'action:',driver.find_element(By.ID,'unlock').text,flush=True)
    except Exception:
        pass
