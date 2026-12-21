"""Synthetic extension integration checks with real WebDriver and isolated profiles."""
import contextlib
import shutil

from selenium import webdriver
from selenium.webdriver.chrome.service import Service as ChromeService
from selenium.webdriver.firefox.service import Service as FirefoxService


@contextlib.contextmanager
def browser(name, binary, build, profile):
    from smoke import browser_id
    profile.mkdir(exist_ok=True)
    if name == 'chrome':
        base = None
        if build:
            ext = build / 'chrome'
            base = 'chrome-extension://' + browser_id(ext) + '/'
        opts = webdriver.ChromeOptions()
        opts.binary_location = str(binary)
        for arg in ['--headless=new', '--user-data-dir=' + str(profile),
                    '--no-first-run', '--no-default-browser-check', '--disable-background-networking',
                    '--window-size=1360,940', '--mute-audio']:
            opts.add_argument(arg)
        if build:
            opts.add_argument('--load-extension=' + str(ext))
            opts.add_argument('--disable-extensions-except=' + str(ext))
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
        opts.set_preference('media.volume_scale', '0.0')
        driver = webdriver.Firefox(options=opts, service=FirefoxService(executable_path=shutil.which('geckodriver')))
    try:
        if build and name == 'firefox':
            assert driver.install_addon(str(next(build.glob('*.xpi'))), temporary=True) == addon_id
        print(name,driver.capabilities['browserVersion'],flush=True)
        driver.set_page_load_timeout(25)
        yield driver, base
    finally:
        driver.quit()
