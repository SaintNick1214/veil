"""Local UI acceptance. Encrypted MP4, one link, same-location playback and revocation."""

from __future__ import annotations

import argparse
import contextlib
import os
import secrets
import shutil
import signal
import ssl
import subprocess
import tempfile
import threading
import time
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, urlsplit

from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait
from sharing_browser import (
    EXT,
    PYTHON,
    ROOT,
    browser,
    open_player,
    origin,
    port,
    process,
    small_fixture,
    toolbar,
)

import transport
from odrm.format import PREFIX
from odrm.http import Handler
from owner_media import (
    ENVELOPE,
    GROUP,
    LARGE_GROUP,
    LARGE_REPAIR,
    LARGE_WIDTH,
    MAGIC,
    REPAIR,
    WIDTH,
)

MEDIA = origin(8911)
WATCH = origin(8910)


def verify_mp4(path, encrypted, transcode, *, large_cells=False):
    original = encrypted.read_bytes()
    ident = encrypted.stem
    assert original.startswith(PREFIX.pack(b"ODRB", 2, bytes.fromhex(ident)))
    group = LARGE_GROUP if large_cells else GROUP
    widths = (WIDTH, LARGE_WIDTH) if large_cells else (WIDTH, 0)
    repair = LARGE_REPAIR if large_cells else REPAIR
    groups = (len(original) + ENVELOPE.size + group - 1) // group
    paths = [path]
    if transcode:
        paths.append(path.with_name("rendition.mp4"))
        transport.local_pass(path, paths[1], 1920, 1080)
    for video in paths:
        report, data = transport.extract(
            video, 1920, 1080, groups, widths, lambda _: None, repair=repair
        )
        layers = ["base"] if large_cells else []
        if not large_cells or video == path:
            layers.append("main")
        for label in layers:
            item = report["layers"][label]
            assert item["blocks"] == groups
            start = item["offset"]
            body = data[start : start + item["length"]]
            assert ENVELOPE.unpack_from(body) == (MAGIC, len(original))
            assert body[ENVELOPE.size : ENVELOPE.size + len(original)] == original
            assert not any(body[ENVELOPE.size + len(original) :])
        print(
            "Exact ODRB object and ID recovered from",
            "local 1080p pass" if video != path else "downloaded MP4",
            flush=True,
        )


@contextlib.contextmanager
def services(root, desktop, ports):
    if not desktop:
        proc = subprocess.Popen(
            [PYTHON, "-u", "tests/sharing_demo.py", "--ports", *map(str, ports)],
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            for line in proc.stdout:
                if line.startswith("Synthetic video "):
                    video = Path(line.strip().removeprefix("Synthetic video "))
                    yield (
                        origin(ports[0]),
                        origin(ports[3]),
                        video.parent / "owner/admin.key",
                        video,
                        video.parent / "objects",
                    )
                    return
            raise RuntimeError(
                "Walkthrough unavailable. Check the selected loopback ports."
            )
        finally:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
            _, log = proc.communicate(timeout=15)
            assert not any(
                secret in log
                for secret in ("veil://grant", "ODRK2.", "Bearer ", "#odrm=")
            )
        return
    number, edge = port(), port()
    issuer, admin = origin(edge), origin(number)
    small_fixture(root)
    common = ["--issuer", issuer, "--data", root / "state", "--master", root / "master"]
    token = root / "token"
    env = {
        k: v for k, v in os.environ.items() if k in {"PATH", "HOME", "TMPDIR", "LANG"}
    }
    env["VEIL_ISSUER"] = issuer
    for args in [
        ["init", *common],
        ["token", "--out", token, "--verifier", root / "owner.verifier"],
    ]:
        subprocess.run([PYTHON, "-m", "grants", *args], cwd=ROOT, env=env, check=True)
    with (
        process(
            [
                "-m",
                "grants",
                "serve",
                *common,
                "--port",
                str(edge),
                "--watch",
                WATCH,
                "--owner",
                root / "owner.verifier",
            ],
            issuer + "/v1/info",
            env,
        ),
        process(
            [
                "./Start VEIL.command",
                "--no-browser",
                "--local-dir",
                root / "desk",
                "--port",
                str(number),
            ],
            admin + "/admin",
            env,
        ),
    ):
        yield admin, issuer, token, root / "input.mp4", root / "desk/objects"


def find(driver, selector):
    return driver.find_element(By.CSS_SELECTOR, selector)


def wait(driver, check, timeout=20):
    return WebDriverWait(driver, timeout, poll_frequency=0.15).until(lambda _: check())


class Owner:
    def __init__(self, root, binary, *, driver=None):
        self.download = root / "downloads"
        self.download.mkdir(exist_ok=driver is not None)
        if driver is not None:
            self.d = driver
            return
        opts = webdriver.ChromeOptions()
        opts.binary_location = str(binary)
        for arg in [
            "--headless=new",
            "--no-first-run",
            "--disable-background-networking",
            "--window-size=1360,1000",
            "--user-data-dir=" + str(root / "owner-profile"),
        ]:
            opts.add_argument(arg)
        opts.add_experimental_option(
            "prefs",
            {
                "download.default_directory": str(self.download),
                "download.prompt_for_download": False,
                "credentials_enable_service": False,
                "profile.password_manager_enabled": False,
            },
        )
        self.d = webdriver.Chrome(
            options=opts, service=Service(executable_path=shutil.which("chromedriver"))
        )

    def el(self, selector):
        return find(self.d, selector)

    def idle(self):
        wait(self.d, lambda: not self.el("#content").get_attribute("aria-busy"))

    def submit(self, op):
        btn = self.el("#share-" + op + " button")
        btn.click()
        WebDriverWait(self.d, 100).until(EC.staleness_of(btn))
        self.idle()

    def prepare(
        self,
        admin,
        issuer,
        token,
        video,
        objects,
        transcode,
        *,
        publisher=MEDIA,
        large_cells=False,
        resume=False,
        captions=None,
        match_duration=False,
    ):
        d = self.d
        d.get(admin)
        if urlsplit(admin).path != "/admin":
            wait(d, lambda: self.el("#openAdmin").is_enabled())
            self.el("#openAdmin").click()
            d.switch_to.frame(self.el("#adminFrame"))
        wait(d, lambda: self.el('a[href="#sharing"]').is_displayed())
        self.el('a[href="#sharing"]').click()
        wait(d, lambda: self.el("#title").text == "Sharing")
        wait(d, lambda: self.el("#share-connect [name=issuer]").is_displayed())
        self.el("#share-connect [name=issuer]").send_keys(issuer)
        self.el("#share-connect [name=token]").send_keys(token.read_text().strip())
        self.submit("connect")
        if not resume:
            self.el("#share-media [name=name]").send_keys("Synthetic video")
            self.el("#share-media [name=video]").send_keys(str(video))
            if captions:
                self.el("#share-media [name=captions]").send_keys(str(captions))
            if large_cells:
                self.el("#share-media [name=largeCells]").click()
            if match_duration:
                self.el("#share-media [name=matchDuration]").click()
            self.submit("media")
        url = self.el('a[href*="/view/"]').get_attribute("href")
        assert url.startswith(publisher + "/view/")
        self.url = url
        link = self.el("a[download]")
        ident = Path(urlsplit(link.get_attribute("href")).path).stem
        assert (
            ident not in url
            and self.el("#shareTarget").get_attribute("value") == "asset:" + ident
        )
        self.ident = ident
        link.click()
        path = self.download / ("VEIL-" + ident + ".mp4")
        published = objects.parent / path.name
        wait(
            d,
            lambda: path.exists() and path.stat().st_size == published.stat().st_size,
            45,
        )
        assert path.read_bytes() == published.read_bytes()
        obj = objects / (ident + ".odrb")
        assert not list(objects.rglob("*.odrk"))
        verify_mp4(path, obj, transcode, large_cells=large_cells)
        self.el('[data-sharing="renew-local"]').click()
        wait(d, lambda: self.el("#prompt").is_displayed())
        self.el("#continue").click()
        self.idle()
        self.el("#share-grant [name=name]").send_keys("Recipient")
        self.submit("grant")
        self.issuer = issuer
        print("Admin picker, encrypted download and grant ready", flush=True)

    def pair(self, origin, item, durationMs, *, asset=None):
        if asset is not None:
            assert self.el("#share-pair [name=asset]").get_property("value") == asset
        for field, value in (
            ("origin", origin),
            ("item", item),
            ("durationMs", str(durationMs)),
        ):
            self.el(f"#share-pair [name={field}]").send_keys(value)
        self.submit("pair")
        assert item in self.el("#content").text and origin in self.el("#content").text
        return self.el('[data-sharing="unpair"]').get_attribute("data-id")

    def unpair(self, row):
        d = self.d
        btn = self.el(f'[data-sharing="unpair"][data-id="{row}"]')
        btn.click()
        wait(d, lambda: self.el("#prompt").is_displayed())
        self.el("#continue").click()
        WebDriverWait(d, 15).until(EC.staleness_of(btn))
        self.idle()
        assert not d.find_elements(
            By.CSS_SELECTOR, f'[data-sharing="unpair"][data-id="{row}"]'
        )

    def check_pairs(self):
        ids = [
            self.pair(origin, secrets.token_hex(16), 35001)
            for origin in (
                "https://library-a.example",
                "https://library-b.example:8443",
            )
        ]
        for row in ids:
            self.unpair(row)
        assert not self.d.find_elements(By.CSS_SELECTOR, '[data-sharing="unpair"]')
        print("PASS Admin owner paired and removed two library items", flush=True)

    def invite(self):
        self.el("#share-invite button").click()
        wait(self.d, lambda: self.el("#inviteCode").is_displayed())
        code = self.el("#inviteCode").get_property("value")
        assert code.startswith("veil://grant/v1#" + quote(self.issuer, safe="") + "!")
        assert self.ident not in code and "ODRK2." not in code and "#odrm" not in code
        self.el("#continue").click()
        self.idle()
        return code

    def revoke(self):
        self.el('[data-sharing="status"]').click()
        self.idle()
        self.el('[data-sharing="revoke"]').click()
        wait(self.d, lambda: self.el("#prompt").is_displayed())
        self.el("#continue").click()
        self.idle()
        assert "Revoked" in self.el("#content").text


def host(driver, url):
    driver.get(url)
    wait(
        driver,
        lambda: driver.execute_script(
            "return document.querySelector('video').videoWidth===1920"
        ),
    )
    assert (
        driver.current_url == url
        and len(driver.find_elements(By.TAG_NAME, "video")) == 1
    )
    assert not driver.execute_script("return window.frames.length")
    wait(
        driver,
        lambda: driver.execute_script("""
        const src=document.querySelector('video').currentSrc
        return performance.getEntriesByName(src,'resource').some(e =>
          e.initiatorType==='video' && e.serverTiming?.some(x => x.name==='veil'))
    """),
        10,
    )
    return driver.execute_script(
        "const {x,y,width,height}=document.querySelector('video').getBoundingClientRect();return [x,y,width,height]"
    )


def normal(driver):
    driver.execute_script(
        "const v=document.querySelector('video');v.muted=true;v.play()"
    )
    wait(
        driver,
        lambda: driver.execute_script(
            "return document.querySelector('video').currentTime>.2"
        ),
    )
    assert driver.execute_script(
        "return !frames.length && document.querySelector('video').getClientRects().length===1"
    )


@contextlib.contextmanager
def second_publisher(owner, number, tls=None):
    """Serve the downloaded carrier on another approved origin, with its own layout."""
    origin = ("https" if tls else "http") + f"://127.0.0.1:{number}"
    route = "/film/" + secrets.token_hex(10)
    page = (
        b'<!doctype html><meta name="referrer" content="no-referrer">'
        b"<title>Second publisher</title><h1>Film</h1>"
        b'<video controls preload="auto" width="560" height="315" style="display:block;margin-left:40px"'
        b' src="/movie.mp4?visit=VISIT"></video>'
    )
    file = owner.download / ("VEIL-" + owner.ident + ".mp4")
    bad = []

    class Publisher(Handler):
        def do_GET(self):
            if self.headers.get("Host") != urlsplit(origin).netloc:
                return self.empty(403)
            if any(h in self.headers for h in ("Authorization", "Cookie", "Referer")):
                bad.append(True)
            if self.path.startswith("/movie.mp4?visit="):
                return self.file(file, "video/mp4", carrier_id=owner.ident)
            if self.path != route:
                return self.empty(404)
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(page)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(
                    page.replace(b"VISIT", secrets.token_hex(3).encode()[:5])
                )

    with ThreadingHTTPServer(("127.0.0.1", number), Publisher) as http:
        http.watch = origin
        if tls:
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.load_cert_chain(*tls)
            http.socket = ctx.wrap_socket(
                http.socket, server_side=True, do_handshake_on_connect=False
            )
        thread = threading.Thread(target=http.serve_forever, daemon=True)
        thread.start()
        try:
            yield origin + route
        finally:
            http.shutdown()
            thread.join()
    assert not bad


def permit(d, web, player, name, ident, url):
    d.switch_to.window(web)
    rect = host(d, url)
    assert ident not in d.page_source
    toolbar(d, web, player, name, ident)
    wait(
        d,
        lambda: (
            find(d, "#source").text
            == urlsplit(url).scheme + "://" + urlsplit(url).netloc
        ),
    )
    wait(d, lambda: find(d, "#enable").is_displayed())
    find(d, "#enable").click()
    wait(d, lambda: find(d, "#disable").is_displayed())
    return rect


def surface_driver(
    name,
    binary,
    extension,
    root,
    owner,
    *,
    launch=browser,
    on_ready=None,
    other=None,
    single=False,
    observations=None,
    restart=False,
):
    urls = [owner.url, other] if other else [owner.url]
    rects = {}
    with launch(name, binary, extension, root / "clean", default_media=True) as (
        d,
        base,
    ):
        web, player = open_player(d, base)
        for url in urls:
            print(name, "Checking publisher", len(rects) + 1, flush=True)
            rects[url] = permit(d, web, player, name, owner.ident, url)
            d.switch_to.window(web)
            assert host(d, url) == rects[url]
            normal(d)
        print(name, "Clean profile plays encrypted carrier untouched", flush=True)
    code = owner.invite()
    with contextlib.ExitStack() as sessions:

        def recipient():
            driver, base = sessions.enter_context(
                launch(name, binary, extension, root / "recipient", default_media=True)
            )
            return driver, *open_player(driver, base)

        d, web, player = recipient()
        switch = d.switch_to.window
        if not single:
            for url in urls:
                assert permit(d, web, player, name, owner.ident, url) == rects[url]
        password = secrets.token_urlsafe(24)
        for field in ("#pass", "#confirm"):
            find(d, field).send_keys(password)
        find(d, "#deviceInvite").send_keys(code)
        wait(
            d,
            lambda: (
                find(d, "#deviceJoin").is_enabled()
                and owner.issuer in find(d, "#deviceJoin").text
            ),
        )
        if single:
            assert urlsplit(owner.url).netloc in find(d, "#deviceNote").text
        find(d, "#deviceJoin").click()
        wait(d, lambda: "Grant saved" in find(d, "#deviceNote").text)
        assert code not in d.page_source and not find(d, "#deviceInvite").get_property(
            "value"
        )
        find(d, "#lock").click()
        if restart:
            sessions.close()
            d, web, player = recipient()
            switch = d.switch_to.window
            print(name, "New browser process, unlocking saved grant", flush=True)
        else:
            d.refresh()
        wait(d, lambda: find(d, "#unlock").is_displayed())
        if restart:
            assert not find(d, "#confirm").is_displayed()
        find(d, "#pass").send_keys(password)
        find(d, "#unlock").click()
        wait(d, lambda: find(d, "#lock").is_displayed())
        wait(d, lambda: find(d, "#deviceChoice").is_enabled())
        switch(web)
        for url in urls:
            original = rects[url]
            d.get(url)
            try:
                wait(
                    d,
                    lambda: d.execute_script(
                        "const v=document.querySelector('video'); return !v.getClientRects().length && v.nextElementSibling.matches('div')"
                    ),
                )
            except Exception:
                print(
                    "Carrier state",
                    d.execute_script("""
                  const v=document.querySelector('video')
                  return [frames.length,v?.getClientRects().length,
                    performance.getEntriesByName(v.currentSrc,'resource').map(e=>[e.initiatorType,e.responseStatus,e.serverTiming?.length])]
                """),
                )
                switch(player)
                print(
                    "Private player",
                    find(d, "#status").text,
                    find(d, "#object").text == owner.ident,
                )
                raise
            assert d.current_url == url
            assert d.execute_script("""
                const v=document.querySelector('video')
                if (!v.paused || v.nextElementSibling.shadowRoot || document.querySelector('iframe')) return false
                if (!frames.length) return true
                try { void frames[0].document; return false } catch(e) { return e.name==='SecurityError' }
            """)
            assert all(
                x not in d.page_source
                for x in (code, "ODRK2.", "#odrm=", "blob:", "/objects/", owner.ident)
            )
            actual = d.execute_script(
                "const {x,y,width,height}=document.querySelector('video').nextElementSibling.getBoundingClientRect(); return [x,y,width,height]"
            )
            assert max(abs(a - b) for a, b in zip(original, actual)) <= 0.5, (
                original,
                actual,
            )
            # Browser automation can select a closed shadow host. Page scripts cannot.
            if name == "firefox":
                d.switch_to.frame(0)
            else:
                host_element = find(d, "video + div")
                frame = host_element.shadow_root.find_element(By.CSS_SELECTOR, "iframe")
                d.switch_to.frame(frame)
            wait(
                d,
                lambda: d.execute_script(
                    "return document.querySelector('video').videoWidth===1280"
                ),
            )
            assert d.execute_script("return location.protocol").endswith("-extension:")
            movie = find(d, "video")
            assert d.execute_script(
                """
              const v=arguments[0], b=v.getBoundingClientRect()
              return v.controls && !v.muted && v.volume===1 && b.x===0 && b.y===0 &&
                Math.abs(b.width-arguments[1])<=.5 && Math.abs(b.height-arguments[2])<=.5
            """,
                movie,
                original[2],
                original[3],
            )
            if observations is not None:
                # Observe the extension frame before automation supplies any input.
                time.sleep(0.5)
                paused, muted, volume, elapsed = d.execute_script(
                    "const v=arguments[0];return [v.paused,v.muted,v.volume,v.currentTime]",
                    movie,
                )
                observations.append(
                    {
                        "browser": name,
                        "version": d.capabilities["browserVersion"],
                        "carrierRect": original,
                        "restoredRect": actual,
                        "pausedBeforeInput": paused,
                        "mutedBeforeInput": muted,
                        "volumeBeforeInput": volume,
                        "timeBeforeInput": elapsed,
                    }
                )
                print(name, "Before input", paused, muted, volume, elapsed, flush=True)
            if d.execute_script("return arguments[0].paused", movie):
                d.execute_script("arguments[0].focus()", movie)
                d.switch_to.active_element.send_keys(Keys.SPACE)
            d.execute_script("""
                const v=document.querySelector('video'), ctx=new AudioContext(), meter=ctx.createAnalyser(), zero=ctx.createGain()
                zero.gain.value=0;ctx.createMediaElementSource(v).connect(meter);meter.connect(zero);zero.connect(ctx.destination)
                window.hasSignal=()=>{const a=new Float32Array(meter.fftSize);meter.getFloatTimeDomainData(a);return a.some(x=>Math.abs(x)>.002)}
                ctx.resume();v.currentTime=1;v.play()
            """)
            wait(
                d,
                lambda: d.execute_script(
                    "return hasSignal() && document.querySelector('video').currentTime>1.1"
                ),
            )
            if url != urls[-1]:
                d.switch_to.default_content()
                print(
                    name,
                    "First origin restored at the exact location with audio",
                    flush=True,
                )
                d.get("about:blank")
                switch(player)
                wait(d, lambda: find(d, "#stop").get_property("hidden"))
                switch(web)
            else:
                print(
                    name,
                    "One enrollment restored",
                    len(urls),
                    "permitted origin(s)",
                    flush=True,
                )
        if on_ready:
            on_ready()
        owner.revoke()
        d.execute_script(
            "const v=document.querySelector('video');v.currentTime=4;v.play()"
        )
        wait(
            d,
            lambda: d.execute_script(
                "return hasSignal() && document.querySelector('video').currentTime>4.15"
            ),
        )
        d.switch_to.default_content()
        assert d.current_url == url
        print(
            name,
            "Single link saved, same URL and rectangle, seek and audio after revoke",
            flush=True,
        )
        for url in reversed(urls):
            d.get(url)
            wait(
                d,
                lambda: d.execute_script(
                    "return document.querySelector('video').videoWidth===1920"
                ),
            )
            time.sleep(2)
            switch(player)
            wait(d, lambda: "Access denied" in find(d, "#status").text)
            switch(web)
            assert d.current_url == url
            normal(d)
        print(
            name, "Fresh session denied and original carrier still playable", flush=True
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--desktop", action="store_true")
    parser.add_argument("--chrome", type=Path, required=True)
    parser.add_argument("--firefox", type=Path)
    parser.add_argument("--transcode", action="store_true")
    parser.add_argument("--owner-only", action="store_true")
    parser.add_argument("--two-origins", action="store_true")
    parser.add_argument("--packages", type=Path)
    parser.add_argument(
        "--issuer-pairings",
        action="store_true",
        help="Test owner pair/unpair and accept the preview with no site setup",
    )
    parser.add_argument(
        "--isolated",
        action="store_true",
        help="Use the dedicated local 0.3.4 walkthrough",
    )
    args = parser.parse_args()
    if args.isolated and args.desktop:
        parser.error("Use isolated ports with the local walkthrough only.")
    if args.two_origins and (args.issuer_pairings or args.packages):
        parser.error("Use paired_stock.py to test two issuer-managed library origins.")
    for name, binary in [("chrome", args.chrome), ("firefox", args.firefox)]:
        if not binary:
            continue
        with tempfile.TemporaryDirectory(prefix="veil-export-") as temp:
            root = Path(temp).resolve()
            ports = (
                (8765, 8910, 8911, 8912)
                if args.desktop or args.packages
                else tuple(port() for _ in range(4))
            )
            if args.isolated:
                ports = (28765, 28910, 28911, 28912)
            media_origin = origin(ports[2])
            with services(root, args.desktop, ports) as (
                admin,
                issuer,
                token,
                video,
                objects,
            ):
                owner = Owner(root, args.chrome)
                try:
                    owner.prepare(
                        admin,
                        issuer,
                        token,
                        video,
                        objects,
                        args.transcode,
                        publisher=media_origin,
                    )
                    if args.issuer_pairings:
                        owner.check_pairs()
                    if args.owner_only:
                        owner.invite()
                        owner.revoke()
                        continue
                    extension = (
                        args.packages.resolve()
                        if args.packages
                        else root / "extensions"
                    )
                    second = port() if args.two_origins else None
                    if not args.packages:
                        subprocess.run(
                            [
                                PYTHON,
                                EXT / "build.py",
                                extension,
                                *(
                                    ["--issuer-pairings"]
                                    if args.issuer_pairings
                                    else []
                                ),
                                "--storage-origin",
                                media_origin,
                                "--issuer",
                                issuer,
                                "--surface",
                                media_origin,
                                media_origin,
                                *(
                                    ["--surface", origin(second), origin(second)]
                                    if second
                                    else []
                                ),
                            ],
                            check=True,
                        )
                    with (
                        second_publisher(owner, second)
                        if second
                        else contextlib.nullcontext() as other
                    ):
                        surface_driver(
                            name,
                            binary,
                            extension,
                            root,
                            owner,
                            other=other,
                            single=args.issuer_pairings,
                        )
                finally:
                    owner.d.quit()


if __name__ == "__main__":
    main()
