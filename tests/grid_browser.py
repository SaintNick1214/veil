"""Exercise both carriers and stale preflight protection on an unconfigured local app."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from playwright.sync_api import sync_playwright

url = 'http://127.0.0.1:' + os.getenv('PORT', '3142')
blocked, encoders, errors = [], [], []


def route(req):
    target = req.request.url
    if target.startswith(url + '/') and not target.endswith(('/api/send', '/api/check', '/api/stream', '/api/share')):
        if target.endswith('/api/prepare'):
            encoders.append(req.request.headers.get('x-encoder'))
        return req.continue_()
    if target.startswith('blob:'):
        return req.continue_()
    blocked.append(True)
    req.abort()


def wait_ready():
    for _ in range(1500):
        if page.evaluate('!busy'):
            return
        page.wait_for_timeout(120)
    raise AssertionError(page.inner_text('#status'))


with tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
    source = Path(tmp) / 'grid.mp4'
    subprocess.run(['ffmpeg', '-loglevel', 'error', '-f', 'lavfi', '-i', 'testsrc2=size=480x270:rate=24:duration=2',
                    '-f', 'lavfi', '-i', 'sine=frequency=400:duration=2', '-pix_fmt', 'yuv420p',
                    '-c:v', 'libx264', '-c:a', 'aac', str(source)], check=True)
    browser = p.chromium.launch(headless=True, executable_path=os.getenv('CHROMIUM') or shutil.which('chromium'))
    page = browser.new_page(viewport={'width': 1250, 'height': 875})
    page.on('pageerror', lambda e: errors.append(e.name))
    page.route('**/*', route)
    page.goto(url)
    page.wait_for_selector('#verified')
    assert page.evaluate('api.config.gridAvailable && !api.config.enabled && carrier==="grid"')
    assert page.evaluate('Math.abs(forecast(700000000)-1063793935)<10000')
    assert page.evaluate('Math.abs(forecast(104390000)-158724621)<5000')
    assert page.evaluate('forecast(100000,30)>forecast(100000)')
    assert page.is_hidden('#shareStream')
    page.set_input_files('#file', str(source))
    page.wait_for_selector('#previewPlan:enabled')
    page.click('#previewPlan')
    wait_ready()
    assert page.evaluate('previewing && !api.state')
    prediction = page.evaluate('forecast(payload())')
    assert 'Classic estimate' in page.inner_text('#carrierNote')
    page.click('#local')
    wait_ready()
    assert page.is_visible('#verified'), page.inner_text('#status')
    assert page.evaluate('api.state.encoder==="grid" && !api.state.attempted')
    grid = page.evaluate('api.state.bytes')
    assert abs(grid - prediction) < max(1500, grid * .03), (grid, prediction)
    assert 'Measured' in page.inner_text('#priceLabel')
    assert page.inner_text('#carrierDetail').startswith('Grid')
    # Simulate connection state in this isolated tab only. No account or send requests.
    page.evaluate("api.config.enabled=true;api.config.hint='test';updateButtons()")
    page.click('#upload')
    page.wait_for_selector('#confirm')
    assert 'Grid' in page.inner_text('#summary') and encoders == ['grid']
    page.click('#confirm button.secondary')
    page.click('#classicMode')
    assert page.inner_text('#priceLabel') == 'Estimated upload'
    assert 'Grid result' in page.inner_text('#carrierNote')
    page.click('#upload')
    wait_ready()
    assert page.is_visible('#confirm'), page.inner_text('#status')
    assert 'Classic' in page.inner_text('#summary') and encoders == ['grid', 'classic']
    classic = page.evaluate('api.state.bytes')
    assert grid < classic and page.evaluate('api.state.encoder==="classic" && !api.state.attempted')
    page.click('#confirm button.secondary')
    page.click('#gridMode')
    assert 'Classic result' in page.inner_text('#carrierNote')
    page.click('#classicMode')
    assert 'Measured' in page.inner_text('#priceLabel')
    print('Matched original', source.stat().st_size, 'Grid estimate', prediction, 'Grid', grid, 'Classic', classic)
    page.evaluate('async()=>{await clearJob()}')
    # Source installs without the optional C++ helper must stay usable.
    def unavailable(req):
        response = req.fetch()
        config = response.json()
        config['gridAvailable'] = False
        req.fulfill(response=response, json=config)
    page.route(url + '/api/config', unavailable)
    page.reload()
    page.wait_for_selector('#verified')
    assert page.is_disabled('#gridMode') and page.evaluate('carrier==="classic"')
    assert 'Classic only' in page.inner_text('#carrierNote')
    assert not blocked and not errors, (len(blocked), errors)
    print('Reused only matching preparation. Classic fallback available. No provider requests.')
    browser.close()
