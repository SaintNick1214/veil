"""Synthetic extension integration checks with real WebDriver and isolated profiles."""
import contextlib
import shutil

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.chrome.service import Service as ChromeService
from selenium.webdriver.firefox.service import Service as FirefoxService


@contextlib.contextmanager
def browser(name, binary, build, profile, *, local_ui=False, default_media=False, downloads=None, accelerated=False):
    from smoke import browser_id
    profile.mkdir(exist_ok=True)
    if name == 'chrome':
        base = None
        if build:
            ext = build / 'chrome'
            base = 'chrome-extension://' + browser_id(ext) + '/'
        opts = webdriver.ChromeOptions()
        opts.binary_location = str(binary)
        # Hardware verification must also work off-screen. Never open a
        # foreground window on the workstation that runs the checks.
        if accelerated:
            opts.add_argument('--enable-gpu')
        for arg in ['--headless=new', '--user-data-dir=' + str(profile),
                    '--no-first-run', '--no-default-browser-check', '--disable-background-networking',
                    '--window-size=1360,940'] + ([] if default_media else ['--mute-audio']):
            opts.add_argument(arg)
        if build:
            opts.add_argument('--load-extension=' + str(ext))
            opts.add_argument('--disable-extensions-except=' + str(ext))
        prefs = {'credentials_enable_service': False, 'profile.password_manager_enabled': False}
        if downloads:
            # ChromeDriver 136+ omits tabs created by extensions by default.
            opts.add_experimental_option('enableExtensionTargets', True)
            prefs.update({'download.default_directory': str(downloads.resolve()),
                          'download.prompt_for_download': False})
        opts.add_experimental_option('prefs', prefs)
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
        if downloads:
            opts.set_preference('browser.download.folderList', 2)
            opts.set_preference('browser.download.dir', str(downloads.resolve()))
            opts.set_preference('browser.download.alwaysOpenPanel', False)
            opts.set_preference('browser.helperApps.neverAsk.saveToDisk', 'application/octet-stream,video/mp4')
        if not default_media:
            opts.set_preference('media.volume_scale', '0.0')
        service = FirefoxService(executable_path=shutil.which('geckodriver'),
                                 service_args=['--allow-system-access'] if local_ui else [])
        driver = webdriver.Firefox(options=opts, service=service)
    try:
        if build and name == 'firefox':
            assert driver.install_addon(str(next(build.glob('*.xpi'))), temporary=True) == addon_id
        print(name,driver.capabilities['browserVersion'],flush=True)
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
