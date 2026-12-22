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
from extension_ui import (
    Control, add_access, close_action, create_vault, firefox_permission_click,
    forget, open_action, open_toolbar, popup, toolbar_switch,
)
from rendered_local import compact_signal, digest
from smoke import running
from standard_recipient import ALL_SITES, approve, hosts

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


def live_permission_change(d, packages, url, password, asset):
    # An update in a running Firefox keeps only the old host grants. A
    # temporary reinstall after restarting can mask this behavior.
    old = hosts(d)
    assert not ALL_SITES.intersection(old)
    d.install_addon(str(next(packages.glob("*.xpi"))), temporary=True)
    d.switch_to.window(d.window_handles[0])
    web, vault = open_toolbar(d, "firefox")
    el = lambda key: Control(d, key) if d.current_window_handle == vault else d.find_element(By.ID, key)
    wait = WebDriverWait(d, 16, poll_frequency=0.10)
    switch = toolbar_switch(d, "firefox", vault)
    js = d.execute_script
    assert hosts(d) == old
    wait.until(lambda _: el("website-access").is_displayed())
    assert not el("confirm").is_displayed()
    el("pass").fill(password)
    el("unlock").click()
    wait.until(lambda _: asset[:8] in el("saved").text)
    firefox_permission_click(d)
    approve(d, "firefox", allow=False)
    wait.until(lambda _: "not granted" in el("website-action").text)
    assert hosts(d) == old
    close_action(d)
    for _ in range(2):
        open_action(d, "firefox")
        assert popup(d, """
            const preview=el('website-access'), body=view.document.body.innerText;
            return preview.getClientRects().length > 0 &&
                preview.innerText.includes('Website access needed') &&
                !/no key|grant revoked/i.test(body) &&
                el('state').textContent==='Unlocked' && el('saved').innerText.includes(arguments[0])
        """, asset[:8])
        close_action(d)
    assert hosts(d) == old
    print("firefox PASS reopened toolbar reports website access needed, key intact", flush=True)
    switch(web)
    d.get(url)
    el("play").click()
    wait.until(lambda _: js("return host.currentTime > 1.8"))
    assert js("return !host.nextElementSibling && !host.paused && !host.style.opacity")
    switch(vault)
    assert not el("object").text.startswith(asset)
    firefox_permission_click(d)
    approve(d, "firefox")
    wait.until(lambda _: not el("website-access").is_displayed())
    wait.until(lambda _: "Reload open" in el("notice").text)
    assert ALL_SITES <= hosts(d) <= ALL_SITES | old
    switch(web)
    d.refresh()
    el("play").click()
    wait.until(
        lambda _: js(
            "return host.nextElementSibling?.getBoundingClientRect().width > 0"
        )
    )
    assert d.current_url == url
    d.switch_to.frame(0)
    wait.until(
        lambda _: js(
            "const v=document.querySelector('video'); return v && v.currentTime>.3 && !v.paused && !v.muted"
        )
    )
    d.switch_to.default_content()
    switch(vault)
    wait.until(lambda _: el("object").text == asset)
    assert js(
        "return browser.permissions.remove({origins:['http://*/*','https://*/*']})"
    )
    wait.until(
        lambda _: el("website-access").is_displayed() and not el("stop").is_displayed()
    )
    assert not hosts(d).intersection(ALL_SITES)
    switch(web)
    wait.until(
        lambda _: js(
            "return !host.nextElementSibling && !host.style.opacity && !host.style.display"
        )
    )
    switch(vault)
    el("settings").click()
    el("disable").click()
    wait.until(lambda _: el("enable").is_displayed())
    el("back").click()
    firefox_permission_click(d)
    approve(d, "firefox")
    wait.until(lambda _: not el("website-access").is_displayed())
    el("settings").click()
    assert el("enable").is_displayed() and asset[:8] in el("saved").text
    el("enable").click()
    wait.until(lambda _: el("disable").is_displayed())
    print(
        "firefox PASS live update, decline, grant, reload, saved key, removal and pause",
        flush=True,
    )


def saved_profile(binary, previous, folder, key, password, update=None):
    # Exercise the old prompt in a disposable Firefox profile only. The
    # 0.5.2 build offers one default origin with no site open. Starting in
    # 0.5.3 the same flow can import a key without granting site access.
    with browser("firefox", binary, previous, folder, local_ui=True, default_media=True) as (d, base):
        open_player(d, base)
        el = lambda which: d.find_element(By.ID, which)
        version = d.execute_script("return browser.runtime.getManifest().version")
        assert version in ("0.5.2", "0.5.3", "0.5.4", "0.5.5", "0.5.6")
        expected = ALL_SITES if version in ("0.5.4", "0.5.5", "0.5.6") else set()
        assert hosts(d) == expected
        el("pass").send_keys(password)
        el("confirm").send_keys(password)
        el("deviceInvite").send_keys(key)
        if version == "0.5.2":
            assert el("deviceJoin").text.startswith("Save key and enable ")
        else:
            assert el("deviceJoin").text == "Save key to vault"
        el("deviceJoin").click()
        if version == "0.5.2":
            approve(d, "firefox")
        WebDriverWait(d, 15).until(
            lambda _: "Viewing key saved" in el("deviceNote").text
        )
        if version == "0.5.2":
            assert len(hosts(d)) == 1
        else:
            assert hosts(d) == expected
        el("lock").click()
        print("firefox PASS key saved before update", version, flush=True)
        legacy = hosts(d)
        if update:
            if expected:
                # Recreate a 0.5.4 through 0.5.6 profile with website access withheld.
                assert d.execute_script(
                    "return browser.permissions.remove({origins:['http://*/*','https://*/*']})"
                )
                assert not hosts(d)
            packages, url, asset = update
            live_permission_change(d, packages, url, password, asset)
        return legacy


def check(name, binary, packages, root, previous=None, running_update=False):
    movie, key, asset, encrypted, clear = fixture(root)
    password = secrets.token_urlsafe(23)
    labels = []
    opted_in = []

    class Site(Handler):
        def do_GET(self):
            if self.path == "/clip.mp4":
                if self.headers.get("Origin") == self.server.watch:
                    opted_in.append(True)
                return self.file(movie, "video/mp4")
            if self.path == "/plain.mp4":
                return self.file(ROOT / "static/restored.mp4", "video/mp4")
            if self.path == "/favicon.ico":
                return self.empty(404)
            if self.path not in [
                "/watch",
                "/plain",
                "/opaque",
                "/custom",
                "/permitted",
            ]:
                labels.append("unexpected request")
                return self.empty(404)
            target = "/plain.mp4" if self.path == "/plain" else "/clip.mp4"
            if self.path in ("/opaque", "/permitted"):
                target = f"http://localhost:{self.server.server_port}/clip.mp4"
            controls = "" if self.path in ("/custom", "/permitted") else "controls"
            cors = 'crossorigin="anonymous"' if self.path == "/permitted" else ""
            html = f"""<!doctype html><meta charset="utf-8">
            <style>main{{position:relative;margin:16px;width:640px;height:360px}}
            video{{display:block;width:100%;height:100%}}</style>
            <main><video {controls} {cors} playsinline preload="auto" src="{target}"></video></main>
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
    bounds = {}
    with running(server) as primary:
        # The handler grants CORS only when the browser supplies this exact
        # Origin. Both pages play the same bytes from the other hostname.
        server.watch = primary
        other = primary.replace("127.0.0.1", "localhost")
        phases = ["control", "save", "restart"]
        legacy = set()
        if previous:
            update = (packages, primary + "/watch", asset) if running_update else None
            legacy = saved_profile(
                binary, previous, root / "upgrade", key, password, update
            )
            phases.append("upgrade")
        for phase in phases:
            profile = root / ("recipient" if phase in ("save", "restart") else phase)
            with browser(name, binary, packages, profile, local_ui=True, default_media=True) as (
                d,
                base,
            ):
                web, vault = open_toolbar(d, name, base)
                js = d.execute_script
                switch = toolbar_switch(d, name, vault)

                def el(key):
                    return Control(d, key) if d.current_window_handle == vault else d.find_element(By.ID, key)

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
                    add_access(d)
                    el("deviceInvite").fill(text)
                    assert el("deviceJoin").text == "Save key to vault"
                    el("deviceJoin").click()
                    wait(lambda: not el("deviceInvite").get_property("value"))
                    wait(lambda: "Viewing key saved" in el("notice").text)
                    assert hosts(d) == ALL_SITES

                def restored(page):
                    custom = page.endswith(("/custom", "/permitted"))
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

                    def surface():
                        if name == "firefox":
                            d.switch_to.frame(0)
                        else:
                            wrapper = d.find_element(By.CSS_SELECTOR, "video + div")
                            d.switch_to.frame(
                                wrapper.shadow_root.find_element(
                                    By.CSS_SELECTOR, "iframe"
                                )
                            )

                    surface()
                    assert js("return location.protocol.endsWith('-extension:')")
                    gesture = False
                    wait(
                        lambda: js(
                            "return document.querySelector('video').readyState>=2"
                        )
                    )
                    if js("return document.querySelector('video').paused"):
                        gesture = True
                        if custom:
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
                    if custom:
                        d.switch_to.default_content()
                        js("host.currentTime=5")
                        surface()
                    else:
                        js("document.querySelector('video').currentTime=5")
                    wait(
                        lambda: js(
                            "const t=document.querySelector('video').currentTime;return t>=4.8 && t<6.5"
                        )
                    )
                    if custom:
                        js("""const v=document.querySelector('video'),ctx=new AudioContext(),m=ctx.createAnalyser();
                            ctx.createMediaElementSource(v).connect(m);m.connect(ctx.destination);ctx.resume();
                            window.tone=()=>{const a=new Float32Array(m.fftSize);m.getFloatTimeDomainData(a);
                              return a.some(x=>Math.abs(x)>.002)}""")
                        wait(lambda: js("return tone()"))
                        d.switch_to.default_content()
                        js("host.currentTime=1.5")
                        surface()
                        wait(
                            lambda: js("""const v=document.querySelector('video');
                            return v.currentTime>=1.3 && v.currentTime<3.2 && !v.paused && tone()""")
                        )
                        d.switch_to.default_content()
                        js(
                            "Object.assign(host.style,{width:'512px',height:'288px',marginLeft:'38px'})"
                        )
                        wait(
                            lambda: (
                                js("""const r=host.getBoundingClientRect(),s=host.nextElementSibling?.getBoundingClientRect();
                            return s && s.width===512 && ['x','y','width','height'].every(k=>Math.abs(s[k]-r[k])<=.5)""")
                            )
                        )
                    d.switch_to.default_content()
                    assert d.current_url == page
                    switch(vault)
                    proof = el("frame-proof").get_property("textContent")
                    assert encrypted in proof and clear in proof
                    assert hosts(d) == permissions
                    assert js("""const api=globalThis.browser??chrome;
                        return Promise.all([api.storage.local.get(null),api.scripting.getRegisteredContentScripts()])
                          .then(([s,scripts])=>!s.enabled && !s.frameSites && !scripts.length &&
                            !JSON.stringify(s).includes("ODRK2."))""")
                    print(
                        name,
                        "PASS matched hashes, original rectangle, captions, seek",
                        phase,
                        page.rsplit("/", 1)[1],
                        box,
                        "extra Play",
                        gesture,
                        flush=True,
                    )
                    switch(web)
                    close_video()

                permissions = hosts(d)
                retained = legacy if phase == "upgrade" else set()
                assert ALL_SITES <= permissions <= ALL_SITES | retained
                assert not el("website-access").is_displayed()
                assert el("disable").text == "Pause detection on all websites"
                if phase == "control":
                    untouched(primary + "/watch", "without key")
                    assert el("object").text == asset and "Unlock" in el("status").text
                    untouched(primary + "/permitted", "CORS without key")
                    assert el("object").text == asset
                    create_vault(d, password)
                    save(key_text(asset, secrets.token_bytes(32)))
                    untouched(primary + "/watch", "wrong key")
                elif phase == "save":
                    create_vault(d, password)
                    save(key)
                    untouched(primary + "/plain", "ordinary")
                    untouched(primary + "/opaque", "cross-origin without CORS")
                    el("settings").click()
                    el("disable").click()
                    wait(lambda: el("enable").is_displayed())
                    untouched(primary + "/watch", "paused")
                    assert not el("object").text
                    el("settings").click()
                    el("enable").click()
                    wait(lambda: el("disable").is_displayed())
                    restored(primary + "/watch")
                    restored(other + "/watch")
                else:
                    assert not el("confirm").is_displayed()
                    untouched(primary + "/watch", "locked after restart")
                    el("pass").fill(password)
                    el("unlock").click()
                    wait(lambda: el("lock").is_displayed())
                    restored(primary + "/permitted")
                    if phase == "restart":
                        restored(other + "/custom")
                    forget(d, "key")
                    wait(lambda: not el("saved").text)
                    untouched(primary + "/watch", "forgotten")
    assert not labels and opted_in


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("browser", choices=["chrome", "firefox"])
    parser.add_argument("--packages", type=Path, required=True)
    parser.add_argument(
        "--previous-packages",
        type=Path,
        help="Optional trusted Firefox 0.5.2 through 0.5.6 package directory for offline key migration",
    )
    parser.add_argument(
        "--running-update",
        action="store_true",
        help="Update Firefox without restarting and exercise the real permissions dialog",
    )
    args = parser.parse_args()
    if args.running_update and not args.previous_packages:
        parser.error("--running-update requires --previous-packages.")
    if args.previous_packages and args.browser != "firefox":
        parser.error("The earlier permission dialog test uses the Firefox toolbar.")
    os.umask(0o077)
    binary = Path(os.environ["VEIL_CHROME" if args.browser == "chrome" else "VEIL_FF"])
    with tempfile.TemporaryDirectory(prefix="veil-web-") as tmp:
        check(
            args.browser,
            binary,
            args.packages.resolve(),
            Path(tmp),
            args.previous_packages.resolve() if args.previous_packages else None,
            args.running_update,
        )
