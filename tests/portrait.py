"""Test a silent vertical input with a fractional duration using only local mode."""
from playwright.sync_api import sync_playwright
import shutil,os,tempfile,subprocess
from pathlib import Path
with tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
    file=Path(tmp)/'portrait.mp4'
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','testsrc2=size=360x640:rate=30:duration=2.75','-c:v','libx264','-pix_fmt','yuv420p','-an',str(file)],check=True)
    browser=p.chromium.launch(headless=True,executable_path=os.getenv('CHROMIUM') or shutil.which('chromium'))
    page=browser.new_page()
    page.goto('http://127.0.0.1:'+os.getenv('PORT','3124')+'/')
    page.wait_for_selector('#verified')
    page.set_input_files('#file',str(file))
    page.wait_for_selector('#placeholder')
    page.click('#compactMode');page.select_option('#res','1080')
    page.click('#local')
    page.wait_for_selector('#verified,#notice.failed',timeout=100000)
    assert page.is_visible('#verified'),page.inner_text('#status')
    print(page.evaluate('[left.videoWidth,left.videoHeight,left.duration,right.videoWidth,right.videoHeight,right.duration]'),page.inner_text('#blocks'))
    assert page.evaluate('Math.abs(left.duration-right.duration)<.12 && right.videoHeight===1080')
    page.click('#toggle')
    page.wait_for_timeout(3500)
    assert page.evaluate('!playing && left.paused && right.paused')
    browser.close()
