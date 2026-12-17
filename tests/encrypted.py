"""Test explicitly enabled encrypted playback on desktop and phone layouts."""
import os,shutil
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b=p.chromium.launch(headless=True,executable_path=os.getenv('CHROMIUM') or shutil.which('chromium'))
    for w,h in [(1366,910),(390,844),(768,900),(320,700)]:
        page=b.new_page(viewport={'width':w,'height':h})
        page.goto('http://127.0.0.1:'+os.getenv('PORT','3126')+'/')
        page.wait_for_selector('#verified',timeout=15000)
        assert page.is_hidden('#cipherPane')
        page.click('#frame')
        assert page.is_visible('#viewer')
        page.click('#filmFromStill')
        page.wait_for_selector('#cipherPane',timeout=12000)
        page.wait_for_timeout(220)
        assert page.evaluate('!cipher.paused && !left.paused && !right.paused && cipher.muted && playing')
        assert page.evaluate('document.body.scrollWidth<=window.innerWidth')
        if folder := os.getenv("UI_SCREENSHOTS"):
            page.screenshot(path=os.path.join(folder,f'encrypted-{w}.png'),full_page=True)
        page.wait_for_timeout(800)
        t=page.evaluate('[left.currentTime,cipher.currentTime,right.currentTime]')
        assert min(t)>.2 and max(t)-min(t)<.2,t
        page.click('#toggle')
        page.evaluate('seek(4.6)');page.wait_for_timeout(350)
        assert page.evaluate('Math.abs(cipher.currentTime-4.6)<.12 && cipher.muted')
        page.click('#dismissCipher');assert page.is_hidden('#cipherPane')
        print(w,'passed',flush=True)
        page.close()
    b.close()
