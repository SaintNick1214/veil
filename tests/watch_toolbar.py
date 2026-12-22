"""Exercise the separate-key Watch form in a real action panel on a local publisher.

The page gets a gray preview and a public ID. Only the extension receives the
link and key. Use a second port with the same ID to check origin boundaries.
"""
import argparse
import os
import secrets
import subprocess
import tempfile
from pathlib import Path

from selenium.common.exceptions import TimeoutException
from selenium.webdriver.common.keys import Keys

from toolbar_browser import encrypted, wait
from browsers import browser
from extension_ui import (
    Control, close_action, create_vault, open_action, open_firefox_action, open_toolbar, select_row,
)
from rendered_local import compact_signal
from smoke import Server, Storage, WATCH, cli, running, watch_link


def publisher(root, asset):
    class Site(Storage):
        def do_GET(self):
            if self.path == "/":
                # Firefox can reuse a recently played media URL without a
                # fresh Resource Timing entry. A publisher must send the
                # public binding on this load, including for renewal.
                self.server.loads += 1
                html = (
                    '<!doctype html><title>Test</title><video controls preload="auto" '
                    f'width=640 height=360 src="/preview.mp4?v={self.server.loads}"></video>'
                ).encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.send_header("Content-Length", str(len(html)))
                self.end_headers()
                self.wfile.write(html)
            elif self.path.startswith("/preview.mp4?v="):
                self.file(root / "preview.mp4", "video/mp4", carrier_id=asset)
            elif self.path.startswith("/objects/"):
                super().do_GET()
            else:
                self.empty(404)

    server = Server(("127.0.0.1", 0), root / "objects", secrets.token_bytes(32), WATCH)
    server.RequestHandlerClass = Site
    server.reads = server.loads = 0
    server.large = server.seeking = False
    return server


def submit(d, name, web, control, origin, link, key, remember):
    # Changing tabs dismisses an action panel. Have the passive test tab
    # operate the popup while the matching publisher stays in front. Never
    # pass the private arguments to a script on the publisher's document.
    assert d.current_window_handle == control
    assert d.execute_script("return location.protocol.endsWith('-extension:')")
    d.execute_script("""
        const [origin,link,key,remember,chromeBrowser]=arguments;
        const api=globalThis.browser??chrome;
        window.outcome='';
        async function finish(outcome) {
          clearInterval(timer);
          window.outcome=outcome;
          api.extension.getViews({type:'popup'})[0]?.close();
          await api.tabs.update((await api.tabs.getCurrent()).id,{active:true});
        }
        let submitted=false;
        const timer=setInterval(()=>{
          const w=api.extension.getViews({type:'popup'})[0];
          const el=id=>w?.document.getElementById(id);
          window.phase=!w?'action not open':el('state')?.textContent!=='Unlocked'?'vault locked':
            el('source').textContent!==origin?'waiting for origin':!el('object')?.textContent?'no video ID':
            !el('stop').hidden?'playing':!submitted?'not submitted':
            el('watch-error')?.textContent?'form error':'waiting for playback';
          if (el('state')?.textContent!=='Unlocked' || el('source').textContent!==origin ||
              !el('object').textContent) return;
          if (!submitted) {
            if (!el('stop').hidden) return;
            // On renewal wait for the old signed address to be rejected.
            // An auto-open can start between detection and the next UI update.
            if (!key && remember && !el('status').textContent.startsWith('Access expired')) return;
            el('add').click();
            el('show-watch').click();
            if (el('watch-site').textContent!==origin) return finish('wrong origin');
            el('grant').value=link;
            el('key').value=key;
            el('remember').checked=remember;
            submitted=true;
            el('start').click();
          } else if (el('watch-error').textContent.startsWith('Enter the viewing key')) {
            finish('key required');
          } else if (!el('stop').hidden && el('saved').textContent.includes('Watch link') &&
                     /^(Playing|Ready in)/.test(el('status').textContent)) {
            finish('playing');
          }
        },100);
        if (chromeBrowser) setTimeout(()=>api.action.openPopup(),400);
    """, origin, link, key, remember, name == "chrome")
    d.switch_to.window(web)
    if name == "firefox":
        open_firefox_action(d)
    try:
        wait(d, lambda: d.execute_script("return document.hidden"), 15)
    except TimeoutException:
        d.switch_to.window(control)
        raise AssertionError(d.execute_script("return [window.phase,window.outcome]")) from None
    d.switch_to.window(control)
    return d.execute_script("return window.outcome")


def check(name, packages, root):
    source = compact_signal(root)
    private = root / "private" / "movie.odrk"
    asset = cli("encode", source, "--key-out", private, "--store", root / "objects")["id"]
    subprocess.run([
        "ffmpeg", "-nostdin", "-loglevel", "error", "-f", "lavfi", "-i",
        "color=gray:s=640x360:r=24:d=13.6", "-c:v", "libx264", "-pix_fmt",
        "yuv420p", "-movflags", "+faststart", str(root / "preview.mp4"),
    ], check=True)
    key = private.read_text().strip()
    password = secrets.token_urlsafe(24)
    binary = os.environ["VEIL_CHROME" if name == "chrome" else "VEIL_FF"]
    primary, peer = publisher(root, asset), publisher(root, asset)
    with (
        running(primary) as site,
        running(peer) as other,
        browser(name, binary, packages, root / "profile", local_ui=True) as (d, base),
    ):
        web, control = open_toolbar(d, name, base)
        create_vault(d, password)
        close_action(d)
        for mode in ("save", "other", "renew"):
            if mode == "renew":
                # Invalidate the old address without changing the viewing key.
                primary.key = secrets.token_bytes(32)
            host, server = (other, peer) if mode == "other" else (site, primary)
            link = watch_link(host, server.key, asset)
            d.switch_to.window(web)
            d.get(host + "/")
            d.execute_script("document.querySelector('video').focus()")
            d.switch_to.active_element.send_keys(Keys.SPACE)
            wait(d, lambda: d.execute_script("return document.querySelector('video').currentTime>1"))
            wait(d, lambda: d.execute_script("""
                return performance.getEntriesByType('resource').some(e=>
                  e.initiatorType==='video' && e.serverTiming.some(m=>m.name==='veil'))
            """))
            d.switch_to.window(control)
            outcome = submit(d, name, web, control, host, link, key if mode == "save" else "", mode != "other")
            assert outcome == ("key required" if mode == "other" else "playing")
            open_action(d, name)
            encrypted(d, key, link, password)
            if mode == "other":
                assert not peer.reads
            else:
                assert primary.reads > 1
                select_row(d, "key")
                assert site in Control(d, "scope").text
                Control(d, "back").click()
                Control(d, "stop" if mode == "save" else "lock").click()
                wait(d, lambda: not Control(d, "stop").is_displayed())
            close_action(d)
            d.switch_to.window(web)
            assert d.current_url == host + "/"
            assert not any(value in d.page_source for value in (link, key, password))
            wait(d, lambda: d.execute_script("return !document.querySelector('video + div')"))
            print(name, "PASS separate-key Watch", mode, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("browser", choices=("chrome", "firefox"))
    parser.add_argument("--packages", type=Path, required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        check(args.browser, args.packages.resolve(), Path(folder))
