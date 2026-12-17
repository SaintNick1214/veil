from playwright.sync_api import sync_playwright
import os,shutil
with sync_playwright() as p:
    b=p.chromium.launch(headless=True,executable_path=os.getenv('CHROMIUM') or shutil.which('chromium'))
    for w,h in [(1366,925),(390,844),(1024,768),(768,1024),(320,700)]:
        page=b.new_page(viewport={'width':w,'height':h})
        page.on('pageerror',lambda e:print('Browser error',e.name))
        page.goto('http://127.0.0.1:'+os.getenv('PORT','3124')+'/')
        page.wait_for_selector('#verified',timeout=7000)
        page.wait_for_timeout(250)
        page.screenshot(path=f'/tmp/comparison-{w}.png',full_page=True)
        print(w,page.locator('#binding').text_content(),page.evaluate('document.body.scrollWidth'),page.evaluate('document.body.scrollHeight'),flush=True)
        page.close()
    b.close()
