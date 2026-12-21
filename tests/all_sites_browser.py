"""Real desktop browser check for global discovery, offline keys and isolation.

Only two loopback hostnames are used. No issuer or clear copy of the test
movie is available to the host. Both profiles use the browser's media defaults.
"""

import argparse
import asyncio
import http.server
import os
import secrets
import sys
import tempfile
from pathlib import Path

from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "integrations/browser-extension")]
from browsers import browser, open_player
from rendered_local import compact_signal, digest
from smoke import running
from standard_recipient import ALL_SITES, hosts

from odrm.format import key_text
from odrm.http import Handler
from owner_media import carrier, encrypt


def fixture(root):
    video = compact_signal(root)
    captions = b"WEBVTT\n\n00:00:00.000 --> 00:00:10.000\nColor bars\n"

    class Upload:
        async def stream(self):
            yield video.read_bytes()
            yield captions

    asset = secrets.token_hex(16)
    payload, movie = root / "test.odrb", root / "test.mp4"
    size = video.stat().st_size + len(captions)
    key = asyncio.run(encrypt(Upload(), payload, asset, size, len(captions)))
    carrier(payload, movie, large_cells=True, playback_ms=13600)
    return movie, key, asset, digest(payload), digest(video)


def check(name, binary, packages, root):
    movie, key, asset, encrypted, clear = fixture(root)
    password = secrets.token_urlsafe(23)
    labels = []

    class Site(Handler):
        def do_GET(self):
            if self.path == "/clip.mp4":
                return self.file(movie, "video/mp4")
            if self.path == "/plain.mp4":
                return self.file(ROOT / "static/restored.mp4", "video/mp4")
            if self.path == "/favicon.ico":
                return self.empty(404)
            if self.path not in ["/watch", "/plain", "/opaque", "/custom"]:
                labels.append("unexpected request")
                return self.empty(404)
            target = "/plain.mp4" if self.path == "/plain" else "/clip.mp4"
            if self.path == "/opaque":
                target = f"http://localhost:{self.server.server_port}/clip.mp4"
            controls = "" if self.path == "/custom" else "controls"
            html = f"""<!doctype html><meta charset="utf-8">
            <style>main{{position:relative;margin:16px;width:640px;height:360px}}
            video{{display:block;width:100%;height:100%}}</style>
            <main><video {controls} playsinline preload="auto" src="{target}"></video></main>
            <button id="play">Play</button>
            <script>
            window.host=document.querySelector('video');
            document.querySelector('button').onclick=()=>host.play();
            window.deliveries=0;
            addEventListener('message',()=>deliveries++);
            </script>""".encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(html)))
            self.end_headers()
            self.wfile.write(html)

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site)
    server.watch = "https://unused.invalid"
    bounds = {}
    with running(server) as primary:
        other = primary.replace("127.0.0.1", "localhost")
        for phase in ("control", "save", "restart"):
            profile = root / ("clean" if phase == "control" else "recipient")
            with browser(name, binary, packages, profile, default_media=True) as (
                d,
                base,
            ):
                web, vault = open_player(d, base)
                js = d.execute_script
                switch = d.switch_to.window

                def el(key):
                    return d.find_element(By.ID, key)

                def wait(probe):
                    return WebDriverWait(d, 20, poll_frequency=0.08).until(
                        lambda _: probe()
                    )

                def open_video(page):
                    switch(web)
                    d.get(page)
                    wait(lambda: js("return host.readyState >= 2 && !document.hidden"))
                    box = js("""const r=host.getBoundingClientRect();
                        return [r.x,r.y,r.width,r.height]""")
                    assert bounds.setdefault(page, box) == box
                    assert not any(v in d.page_source for v in (asset, password, key))
                    el("play").click()
                    return box

                def close_video():
                    d.switch_to.default_content()
                    d.get("about:blank")
                    switch(vault)
                    wait(lambda: not el("stop").is_displayed())

                def untouched(page, label):
                    box = open_video(page)
                    wait(lambda: js("return host.currentTime>2.0"))
                    assert js(
                        """const b=host.getBoundingClientRect();
                        return !host.paused && !host.style.display && !host.style.opacity &&
                          !host.nextElementSibling && !window.deliveries &&
                          [b.x,b.y,b.width,b.height].every((x,i)=>x===arguments[0][i])""",
                        box,
                    )
                    assert d.current_url == page
                    close_video()
                    print(name, "PASS native playback", label, flush=True)

                def save(text):
                    el("deviceInvite").send_keys(text)
                    assert el("deviceJoin").text == "Save key to vault"
                    el("deviceJoin").click()
                    wait(lambda: not el("deviceInvite").get_property("value"))
                    assert "Viewing key saved" in el("deviceNote").text
                    assert hosts(d) == ALL_SITES

                def restored(page):
                    box = open_video(page)
                    wait(
                        lambda: js(
                            "return host.nextElementSibling?.getBoundingClientRect().width>0"
                        )
                    )
                    assert (
                        js("""const s=host.nextElementSibling,r=s.getBoundingClientRect();
                        let readable=false;
                        try{readable=!!frames[0].document}catch{}
                        return !readable && !s.shadowRoot && !document.querySelector('iframe') &&
                        !window.deliveries && [r.x,r.y,r.width,r.height]""")
                        == box
                    )
                    assert d.current_url == page
                    assert not any(
                        v in d.page_source for v in (asset, key, password, clear)
                    )
                    if name == "firefox":
                        d.switch_to.frame(0)
                    else:
                        wrapper = d.find_element(By.CSS_SELECTOR, "video + div")
                        d.switch_to.frame(
                            wrapper.shadow_root.find_element(By.CSS_SELECTOR, "iframe")
                        )
                    assert js("return location.protocol.endsWith('-extension:')")
                    gesture = False
                    wait(
                        lambda: js(
                            "return document.querySelector('video').readyState>=2"
                        )
                    )
                    if js("return document.querySelector('video').paused"):
                        gesture = True
                        if page.endswith("/custom"):
                            wait(lambda: el("start").is_displayed())
                            el("start").click()
                        else:
                            js("document.querySelector('video').focus()")
                            d.switch_to.active_element.send_keys(Keys.SPACE)
                    wait(
                        lambda: js("""const v=document.querySelector('video');
                          return !v.paused && !v.muted && v.currentTime>.3 &&
                            v.textTracks[0]?.activeCues?.[0]?.text==='Color bars'""")
                    )
                    if page.endswith("/custom"):
                        d.switch_to.default_content()
                        js("host.currentTime=5")
                        if name == "firefox":
                            d.switch_to.frame(0)
                        else:
                            d.switch_to.frame(
                                wrapper.shadow_root.find_element(
                                    By.CSS_SELECTOR, "iframe"
                                )
                            )
                    else:
                        js("document.querySelector('video').currentTime=5")
                    wait(
                        lambda: js(
                            "const t=document.querySelector('video').currentTime;return t>=4.8 && t<6.5"
                        )
                    )
                    d.switch_to.default_content()
                    assert d.current_url == page
                    switch(vault)
                    proof = el("frame-proof").get_property("textContent")
                    assert encrypted in proof and clear in proof
                    assert hosts(d) == ALL_SITES
                    assert js("""const api=globalThis.browser??chrome;
                        return Promise.all([api.storage.local.get(null),api.scripting.getRegisteredContentScripts()])
                          .then(([s,scripts])=>!s.enabled && !s.frameSites && !scripts.length &&
                            !JSON.stringify(s).includes("ODRK2."))""")
                    print(
                        name,
                        "PASS matched hashes, original rectangle, captions, seek",
                        box,
                        "extra Play",
                        gesture,
                        flush=True,
                    )
                    switch(web)
                    close_video()

                assert hosts(d) == ALL_SITES
                assert el("disable").text == "Pause detection on all websites"
                if phase == "control":
                    untouched(primary + "/watch", "without key")
                    assert el("object").text == asset and "Unlock" in el("status").text
                    el("pass").send_keys(password)
                    el("confirm").send_keys(password)
                    save(key_text(asset, secrets.token_bytes(32)))
                    untouched(primary + "/watch", "wrong key")
                elif phase == "save":
                    el("pass").send_keys(password)
                    el("confirm").send_keys(password)
                    save(key)
                    untouched(primary + "/plain", "ordinary")
                    untouched(primary + "/opaque", "cross-origin without CORS")
                    el("disable").click()
                    wait(lambda: el("enable").is_displayed())
                    untouched(primary + "/watch", "paused")
                    assert not el("object").text
                    el("enable").click()
                    wait(lambda: el("disable").is_displayed())
                    restored(primary + "/watch")
                    restored(other + "/watch")
                else:
                    assert not el("confirm").is_displayed()
                    untouched(primary + "/watch", "locked after restart")
                    el("pass").send_keys(password)
                    el("unlock").click()
                    wait(lambda: el("lock").is_displayed())
                    restored(other + "/custom")
                    d.find_element(By.XPATH, "//button[.='Forget']").click()
                    WebDriverWait(d, 5).until(lambda drv: drv.switch_to.alert).accept()
                    wait(lambda: not el("saved").text)
                    untouched(primary + "/watch", "forgotten")
    assert not labels


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("browser", choices=["chrome", "firefox"])
    parser.add_argument("--packages", type=Path, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    binary = Path(os.environ["VEIL_CHROME" if args.browser == "chrome" else "VEIL_FF"])
    with tempfile.TemporaryDirectory(prefix="veil-web-") as tmp:
        check(args.browser, binary, args.packages.resolve(), Path(tmp))
