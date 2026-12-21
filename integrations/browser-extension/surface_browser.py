"""Loopback-only same-URL test with the Admin writer and a private issuer."""

import argparse
import asyncio
import hashlib
from contextlib import contextmanager
import ssl
import os
from pathlib import Path
import secrets
import subprocess
import tempfile
import time
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from urllib.parse import quote
from discovery_browser import service, Storage, Server, WATCH, running, build, execute
from browsers import browser, open_player, toolbar
import owner_media
from odrm.format import encode, key_text
from smoke import watch_link


def temporary_tls(root):
    # Generate an offline, one-day test CA and a leaf for this loopback
    # address only. No browser bypass switches or system trust changes.
    def openssl(*args):
        subprocess.run(["openssl", *args], cwd=root, check=True, capture_output=True)

    openssl(
        "req",
        "-x509",
        "-newkey",
        "rsa:2048",
        "-nodes",
        "-days",
        "1",
        "-subj",
        "/CN=Temporary VEIL fixture",
        "-addext",
        "basicConstraints=critical,CA:TRUE",
        "-addext",
        "keyUsage=critical,keyCertSign,cRLSign",
        "-keyout",
        "root.key",
        "-out",
        "root.crt",
    )
    openssl(
        "req",
        "-new",
        "-newkey",
        "rsa:2048",
        "-nodes",
        "-subj",
        "/CN=127.0.0.1",
        "-keyout",
        "web.key",
        "-out",
        "web.csr",
    )
    (root / "tls.txt").write_text(
        "basicConstraints=CA:FALSE\nsubjectAltName=IP:127.0.0.1\nextendedKeyUsage=serverAuth\n"
    )
    openssl(
        "x509",
        "-req",
        "-in",
        "web.csr",
        "-CA",
        "root.crt",
        "-CAkey",
        "root.key",
        "-CAcreateserial",
        "-days",
        "1",
        "-extfile",
        "tls.txt",
        "-out",
        "web.crt",
    )
    for name in ("recipient-False", "recipient-True", "manual"):
        profile = root / name
        profile.mkdir()
        db = "sql:" + str(profile)
        subprocess.run(
            ["certutil", "-N", "-d", db, "--empty-password"],
            check=True,
            capture_output=True,
        )
        subprocess.run(
            [
                "certutil",
                "-A",
                "-d",
                db,
                "-t",
                "C,,",
                "-n",
                "Local synthetic fixture",
                "-i",
                str(root / "root.crt"),
            ],
            check=True,
            capture_output=True,
        )
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(root / "web.crt", root / "web.key")
    return context


def test(
    name,
    root,
    packages=None,
    manual_only=False,
    continuous=False,
    long_play=False,
    https=False,
    native_hls=False,
):
    seconds = 360 if long_play else 85 if continuous else 4
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-nostdin",
            "-f",
            "lavfi",
            "-i",
            f"testsrc2=size=640x360:rate=24:duration={seconds}",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency=440:duration={seconds}",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            *(
                [
                    "-preset",
                    "ultrafast",
                    "-g",
                    "24",
                    "-b:v",
                    "1050k" if long_play else "4M",
                    "-maxrate",
                    "1050k" if long_play else "4M",
                    "-minrate",
                    "1050k" if long_play else "4M",
                    "-bufsize",
                    "2100k" if long_play else "8M",
                    "-x264-params",
                    "nal-hrd=cbr",
                ]
                if continuous
                else ["-crf", "22"]
            ),
            "-c:a",
            "aac",
            "-movflags",
            "+faststart",
            "-shortest",
            str(root / "source.mp4"),
        ],
        check=True,
    )
    sample = (root / "source.mp4").read_bytes()
    (root / "objects").mkdir(exist_ok=True)
    if continuous:
        assert len(sample) > 40 * 1024**2
    secret = secrets.token_bytes(32)

    class Request:
        headers = {
            "content-type": "video/mp4",
            "content-length": str(len(sample)),
            "x-veil-label": "Synthetic",
            "x-veil-days": "1",
            "x-veil-carrier": "1",
        }

        async def stream(self):
            for i in range(0, len(sample), 65536):
                yield sample[i : i + 65536]

    class Host(Storage):
        def end_headers(self):
            if self.path in (
                "/carrier.mp4",
                "/permitted.mp4",
                "/opaque.mp4",
                "/movie.m3u8",
            ):
                self.send_header("Server-Timing", f'veil;desc="odrb2.{ident}"')
            if self.path == "/permitted.mp4":
                self.send_header("Timing-Allow-Origin", base)
            return super().end_headers()

        def do_GET(self):
            if media.serve(self):
                return
            if self.path.startswith("/objects/"):
                return super().do_GET()
            if native_hls and self.path == "/movie.m3u8":
                return self.file(root / "movie.m3u8", "application/vnd.apple.mpegurl")
            if native_hls and self.path in segments:
                return self.file(segments[self.path], "video/mp2t")
            if self.path == "/ordinary.mp4":
                return self.file(root / "source.mp4", "video/mp4")
            if self.path in ("/carrier.mp4", "/permitted.mp4", "/opaque.mp4"):
                return self.file(carrier, "video/mp4")
            url = {
                "/hls": "/movie.m3u8" if native_hls else None,
                "/watch": "/carrier.mp4",
                "/ordinary": "/ordinary.mp4",
                "/cdn": cdn + "/permitted.mp4",
                "/opaque": cdn + "/opaque.mp4",
            }.get(self.path)
            if not url:
                return self.empty(404)
            markup = (
                "<!doctype html><title>Owned movie</title><p>Original location</p>"
                f'<video style="display:block" width="480" height="270" controls preload="auto" src="{url}"></video>'
                "<p>Below the movie</p>"
            ).encode()
            if self.path == "/hls":
                markup = markup.replace(
                    b'src="/movie.m3u8">',
                    b'><source type="application/vnd.apple.mpegurl" src="/movie.m3u8">',
                )
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(markup)))
            self.end_headers()
            self.wfile.write(markup)

    def server(port=0):
        s = Server(("127.0.0.1", port), root / "objects", secret, WATCH)
        s.RequestHandlerClass = Host
        s.reads = 0
        s.large = s.seeking = False
        return s

    context = temporary_tls(root) if https else None

    @contextmanager
    def serve(site):
        if context:
            site.socket = context.wrap_socket(site.socket, server_side=True)
        with running(site) as url:
            yield url.replace("http://", "https://") if context else url

    storage, other = server(8911 if packages else 0), server()
    with (
        serve(storage) as base,
        serve(other) as cdn,
        service(root, 8912 if packages else 0) as (store, requests),
    ):

        def owner(op, **kwargs):
            return execute(store, op, {"issuer": store.issuer, **kwargs})

        async def register(issuer, token, op, parameters):
            assert issuer == store.issuer and op == "asset"
            return owner(op, **parameters)

        media = owner_media.LocalMedia(
            root / "objects", secret, {"storage": base, "watch": WATCH}
        )
        ident = asyncio.run(
            media.register(Request(), (store.issuer, None), lambda: True, register)
        )["id"]
        carrier = root / ("VEIL-" + ident + ".mp4")
        hls_ready = False
        if native_hls:
            subprocess.run(
                [
                    "ffmpeg",
                    "-nostdin",
                    "-v",
                    "error",
                    "-i",
                    str(carrier),
                    "-c",
                    "copy",
                    "-f",
                    "hls",
                    "-hls_time",
                    "1",
                    "-hls_list_size",
                    "0",
                    "-hls_segment_filename",
                    "part%d.ts",
                    "movie.m3u8",
                ],
                cwd=root,
                check=True,
            )
            segments = {"/" + p.name: p for p in root.glob("part*.ts")}
            assert segments and (root / "movie.m3u8").read_bytes().startswith(
                b"#EXTM3U"
            )
        digest = hashlib.sha256(carrier.read_bytes()).hexdigest()
        print(
            "Synthetic Admin export", len(sample), "bytes, MP4 carrier SHA-256", digest
        )
        grant = owner("grant", name="test", asset=ident)["id"]
        code = owner("invite", id=grant)["invite"]
        _, issuer, token = code.split(" ")
        code = "veil://grant/v1#" + quote(issuer, safe="") + "!" + token
        watch = media.available(store.issuer)[ident].removeprefix(base)
        ext = packages or root / "extension"
        if not packages:
            build(
                ext,
                base,
                [store.issuer],
                [(base, base), (base, cdn)],
                issuer_pairings=https or native_hls,
            )
        else:
            assert (packages / "chrome/manifest.json").is_file()
            assert len(list(packages.glob("*.xpi"))) == 1
        binary = Path(os.environ["VEIL_CHROME" if name == "chrome" else "VEIL_FF"])
        ref = None

        def wait(check):
            WebDriverWait(d, 15, poll_frequency=0.12).until(lambda _: check())

        def el(key):
            return d.find_element(By.ID, key)

        def visit(path):
            d.switch_to.window(web)
            d.get(base + path)
            wait(lambda: js('return document.querySelector("video").readyState>=2'))
            assert d.current_url == base + path
            if https:
                assert d.capabilities["acceptInsecureCerts"] is False
                assert js("return isSecureContext && location.protocol==='https:'")

        def slot():
            return js(
                """const v=document.querySelector('video');
                return !v.getClientRects().length && v.nextElementSibling.tagName==='DIV'"""
            )

        def rectangle():
            return js(
                """const v=document.querySelector('video'),
                b=(v.getClientRects().length?v:v.nextElementSibling).getBoundingClientRect();
                return [b.x,b.y,b.width,b.height,document.querySelector('p:last-child').getBoundingClientRect().y]"""
            )

        def start():
            v = d.find_element(By.TAG_NAME, "video")
            js("arguments[0].focus()", v)
            d.switch_to.active_element.send_keys(Keys.SPACE)
            wait(lambda: js("return document.querySelector('video').currentTime>.15"))

        def untouched(width=1920, restored=False):
            assert not slot()
            assert js(
                """const v=document.querySelector('video');return v.videoWidth===arguments[0] &&
                v.controls && (arguments[1] ? v.style.length===0 && getComputedStyle(v).display==='block'
                    : ['display:block',null].includes(v.getAttribute('style'))) && !v.nextElementSibling.matches('div') &&
                window.frames.length===0 && !v.currentSrc.startsWith('blob:')""",
                width,
                restored,
            )
            start()

        def enter_frame():
            if name == "chrome":
                wrapper = d.find_element(By.CSS_SELECTOR, "video + div")
                frame = wrapper.shadow_root.find_element(By.CSS_SELECTOR, "iframe")
                d.switch_to.frame(frame)
            else:
                d.switch_to.frame(0)
            assert js("return location.protocol.endsWith('-extension:')")
            wait(lambda: js("return document.querySelector('video')?.videoWidth===640"))

        def authorized(path):
            old = requests["issue"]
            visit(path)
            wait(slot)
            assert (
                requests["issue"] == old + 1
                and d.current_url == base + path
                and set(d.window_handles) == handles
            )
            assert rectangle() == (ref if path == watch else regular)
            assert js(
                """const v=document.querySelector('video'); let readable=false;
                try {readable=!!window.frames[0].document;} catch {}
                return !readable && !v.nextElementSibling.shadowRoot && !document.querySelector('iframe') &&
                    v.paused && !window.chrome?.storage && !window.browser?.storage &&
                    !v.currentSrc.startsWith('blob:') && !document.documentElement.outerHTML.includes('blob:')"""
            )
            assert all(x not in d.page_source for x in (password, code, ident))
            enter_frame()
            time.sleep(0.45)
            state = js(
                """const v=document.querySelector('video'),b=v.getBoundingClientRect();
                return [v.paused,v.muted,v.volume,v.currentTime,b.x,b.y,b.width,b.height,v.controls]"""
            )
            assert state[1:3] == [False, 1] and state[4:] == [
                0,
                0,
                *(ref if path == watch else regular)[2:4],
                True,
            ], state
            print(
                "Admin URL" if path == watch else path,
                "in place",
                (ref if path == watch else regular)[:4],
                "ready, Play required" if state[0] else "started unmuted",
                state[3],
            )
            if state[0]:
                start()
            wait(
                lambda: js(
                    "return !document.querySelector('video').paused && document.querySelector('video').currentTime>.15"
                )
            )
            if continuous and path == watch:
                assert storage.reads < 100
                print(
                    "Streaming at",
                    round(state[3], 2),
                    "seconds after",
                    storage.reads,
                    "private range requests",
                )
            js(
                """const v=document.querySelector('video'), context=new AudioContext(), meter=context.createAnalyser();
              context.createMediaElementSource(v).connect(meter);
              meter.connect(context.destination);
              window.hasSignal=()=>{const a=new Float32Array(meter.fftSize);meter.getFloatTimeDomainData(a);
                return a.some(x=>Math.abs(x)>.002)};
              context.resume();if (!arguments[0]) v.currentTime=2.2""",
                continuous,
            )
            wait(
                lambda: js(
                    "const v=document.querySelector('video');return !v.seeking && v.currentTime>2.25 && hasSignal()"
                )
            )
            if continuous and path == watch:
                stageStart = time.monotonic()
                for through in [*range(24, seconds - 3, 24), seconds - 2]:
                    WebDriverWait(d, 38, poll_frequency=0.35).until(
                        lambda _: js(
                            """const v=document.querySelector('video');
                        return !v.paused && v.currentTime>arguments[0] && hasSignal() &&
                            v.buffered.length && v.buffered.start(0)>0""",
                            through,
                        )
                    )
                    sampleWindow = js(
                        """const v=document.querySelector('video');
                        return [v.currentTime,v.buffered.start(0),v.buffered.end(v.buffered.length-1)]"""
                    )
                    assert sampleWindow[2] - sampleWindow[1] < 26
                    print(name, "continuous play and eviction", sampleWindow)
                wait(lambda: js("return document.querySelector('video').ended"))
                assert seconds - 10 < time.monotonic() - stageStart < seconds + 12
                print(
                    name,
                    f"PASS {seconds}-second uninterrupted playback through ended with decoded audio",
                )
            d.switch_to.default_content()
            assert d.current_url == base + path and rectangle() == (
                ref if path == watch else regular
            )
            d.switch_to.window(player)
            assert not el("movie").is_displayed()
            d.switch_to.window(web)

        for authorized_profile in (() if manual_only else (False, True)):
            password = secrets.token_urlsafe(21)
            with browser(
                name,
                binary,
                ext,
                root / ("recipient-" + str(authorized_profile)),
                default_media=True,
            ) as (d, extension):
                js = d.execute_script
                try:
                    stage = "initial toolbar"
                    web, player = open_player(d, extension)
                    stage = "select publisher"
                    visit(watch)
                    if ref is None:
                        ref = rectangle()
                    assert rectangle() == ref and not slot()
                    time.sleep(0.6)
                    toolbar(d, web, player, name, ident)
                    handles = set(d.window_handles)
                    stage = "enable"
                    el("enable").click()
                    wait(lambda: el("disable").is_displayed())
                    el("pass").send_keys(password)
                    el("confirm").send_keys(password)
                    if not authorized_profile:
                        el("unlock").click()
                        wait(lambda: el("lock").is_displayed())
                        if native_hls:
                            stage = "native HLS capability"
                            d.switch_to.window(web)
                            d.get(base + "/hls")
                            wait(
                                lambda: js(
                                    "const v=document.querySelector('video');return v.readyState>=2||v.networkState===3"
                                )
                            )
                            state = js(
                                """const v=document.querySelector('video');return [v.canPlayType('application/vnd.apple.mpegurl'),v.networkState,v.readyState,v.videoWidth]"""
                            )
                            hls_ready = state[2] >= 2 and state[3] == 1920
                            assert (
                                not slot()
                                and not storage.reads
                                and not requests["challenge"]
                            )
                            if hls_ready:
                                untouched()
                                print(name, "native HLS carrier playable", state)
                            else:
                                print(
                                    name,
                                    "UNSUPPORTED native HLS on synthetic playlist, MIME support / network / ready state / width",
                                    state,
                                )
                        stage = "no access"
                        visit(watch)
                        time.sleep(1.3)
                        untouched()
                        assert not storage.reads and not requests["challenge"]
                        d.switch_to.window(player)
                        assert (
                            ident == el("object").text
                            and "No saved access" in el("status").text
                        )
                        print(
                            "PASS A: no key, same Admin view URL, native carrier plays, VEIL detected, zero grant/storage reads"
                        )
                        continue
                    stage = "enrollment"
                    el("deviceInvite").send_keys(code)
                    wait(lambda: el("deviceJoin").is_enabled())
                    el("deviceJoin").click()
                    wait(lambda: el("lock").is_displayed())
                    wait(lambda: "Device enrolled" in el("deviceNote").text)
                    stage = "automatic"
                    authorized(watch)
                    print(
                        "PASS B: same URL and carrier, one issue, authenticated original, exact slot, seek, audio signal, isolated DOM"
                    )
                    stage = "ordinary"
                    before = storage.reads, requests.copy()
                    visit("/ordinary")
                    time.sleep(1)
                    regular = rectangle()
                    untouched(640)
                    assert before == (storage.reads, requests)
                    print("PASS ordinary media unchanged")
                    stage = "opaque"
                    visit("/opaque")
                    time.sleep(1)
                    untouched()
                    assert before == (storage.reads, requests)
                    print("PASS opaque cross-origin carrier untouched")
                    if not packages and not continuous:
                        stage = "approved CDN"
                        authorized("/cdn")
                        print("PASS timing-permitted CDN")
                        if hls_ready:
                            stage = "native HLS"
                            authorized("/hls")
                            print(name, "PASS native HLS same-slot restoration")
                    if continuous and not long_play:
                        stage = "late authenticated record failure"
                        # This is the private synthetic object generated above. Damage
                        # just the fixture's 104th data record, after the initial window.
                        obj = root / "objects" / (ident + ".odrb")
                        from odrm.format import HEADER, TAG

                        offset = HEADER + 104 * (owner_media.CHUNK + TAG) + 20
                        with obj.open("r+b") as only_test:
                            only_test.seek(offset)
                            original_byte = only_test.read(1)
                            assert len(original_byte) == 1
                            only_test.seek(offset)
                            only_test.write(bytes([original_byte[0] ^ 1]))
                        try:
                            visit(watch)
                            wait(slot)
                            enter_frame()
                            js("document.querySelector('video').currentTime=24.5")
                            d.switch_to.default_content()
                            wait(lambda: not slot())
                            assert rectangle() == ref and d.current_url == base + watch
                            # Removing the last inline property leaves style="".
                            # Test the restored CSS and all original controls here.
                            untouched(restored=True)
                            d.switch_to.window(player)
                            assert (
                                "session closed" in el("status").text
                                and not el("movie").is_displayed()
                            )
                            print(
                                name,
                                "PASS corrupt later record stops delivery, carrier controls restored",
                            )
                        finally:
                            with obj.open("r+b") as only_test:
                                only_test.seek(offset)
                                only_test.write(original_byte)
                    stage = "revoke"
                    owner("revoke", id=grant)
                    visit("/ordinary")
                    time.sleep(0.6)
                    before = storage.reads, requests["challenge"]
                    visit(watch)
                    wait(lambda: requests["challenge"] > before[1])
                    time.sleep(0.7)
                    untouched()
                    assert storage.reads == before[0] and not other.reads
                    d.switch_to.window(player)
                    assert "Access denied" in el("status").text
                    assert hashlib.sha256(carrier.read_bytes()).hexdigest() == digest
                    print(
                        "PASS revocation denies next open before storage, original controls and carrier intact"
                    )
                except Exception as err:
                    import traceback

                    print(
                        "FAIL",
                        stage,
                        type(err).__name__,
                        "line",
                        [f.lineno for f in traceback.extract_tb(err.__traceback__)],
                        "storage reads",
                        storage.reads,
                        "requests",
                        dict(requests),
                    )
                    try:
                        if stage == "automatic":
                            print(
                                "Media end state",
                                js(
                                    "const v=document.querySelector('video');return [v?.currentTime,v?.duration,v?.paused,v?.ended,v?.readyState]"
                                ),
                            )
                        d.switch_to.window(web)
                        print(
                            "Host",
                            js(
                                "const v=document.querySelector('video');return [v?.videoWidth,v?.getClientRects().length,frames.length,v?.nextElementSibling?.tagName]"
                            ),
                        )
                        d.switch_to.window(player)
                        print("Extension", el("status").text[:120])
                    except Exception:
                        pass
                    raise RuntimeError(stage) from None

        if continuous:
            return
        # An additional captioned ODRB fixture exercises manual, durable access.
        # Production Admin's MP4 picker does not import external captions.
        caption = root / "test.vtt"
        caption.write_text("WEBVTT\n\n00:00:00.000 --> 00:00:04.000\nSynthetic cue\n")
        keyfile = root / "private" / "test.odrk"
        manual_id = encode(
            root / "source.mp4", root / "objects", keyfile, captions=caption
        )["id"]
        manual_link = watch_link(base, secret, manual_id)
        key = keyfile.read_text().strip()
        manual_mp4 = root / "captioned.mp4"
        owner_media.carrier(root / "objects" / (manual_id + ".odrb"), manual_mp4)
        route = secrets.token_hex(16)
        media.previews[route] = (manual_id, manual_mp4, manual_mp4.lstat())
        manual = "/view/" + route
        profile = root / "manual"
        password = secrets.token_urlsafe(24)
        initial = requests.copy()
        for restart in (False, True):
            with browser(name, binary, ext, profile, default_media=True) as (
                d,
                extension,
            ):
                js = d.execute_script
                try:
                    stage = "locked"
                    web, player = open_player(d, extension)
                    before = storage.reads
                    visit(manual)
                    time.sleep(0.8)
                    original = rectangle()
                    assert not slot() and storage.reads == before
                    toolbar(d, web, player, name, manual_id)
                    if not restart:
                        el("enable").click()
                        wait(lambda: el("disable").is_displayed())
                        el("confirm").send_keys(password)
                    else:
                        assert not el("confirm").is_displayed()
                        assert el("disable").is_displayed()
                        assert "Unlock" in el("status").text
                    stage = "unlock"
                    el("pass").send_keys(password)
                    el("unlock").click()
                    wait(lambda: el("lock").is_displayed())
                    if not restart:
                        stage = "wrong key"

                        def submit(value):
                            el("grant").send_keys(manual_link)
                            el("key").send_keys(value)
                            if not el("remember").is_selected():
                                el("remember").click()
                            el("start").click()

                        submit(key_text(manual_id, secrets.token_bytes(32)))
                        wait(lambda: "Authentication failed" in el("status").text)
                        assert not el("saved").text and not el("movie").is_displayed()
                        d.switch_to.window(web)
                        untouched()
                        assert rectangle() == original
                        d.switch_to.window(player)
                        print("PASS wrong key leaves carrier intact, nothing saved")
                        stage = "save"
                        submit(key)
                    else:
                        stage = "automatic after restart"
                    d.switch_to.window(web)
                    wait(slot)
                    assert rectangle() == original and d.current_url == base + manual
                    assert all(
                        x not in d.page_source
                        for x in (password, key, manual_link, manual_id, "blob:")
                    )
                    enter_frame()
                    wait(
                        lambda: js(
                            "return document.querySelector('video').textTracks[0]?.activeCues?.[0]?.text==='Synthetic cue'"
                        )
                    )
                    d.switch_to.default_content()
                    d.switch_to.window(player)
                    wait(lambda: manual_id in el("saved").text)
                    assert not el("movie").is_displayed() and requests == initial
                    assert js(
                        """const api=globalThis.browser??chrome;
                        return api.storage.local.get(null).then(data=>!Array.from(arguments).some(x=>JSON.stringify(data).includes(x)))""",
                        key,
                        manual_link,
                        password,
                    )
                    stage = "teardown"
                    el("lock").click()
                    d.switch_to.window(web)
                    wait(lambda: not slot())
                    assert rectangle() == original
                    if restart:
                        print(
                            "PASS locked restart, unlock, automatic same-position manual key, active caption and lock teardown"
                        )
                        d.switch_to.window(player)
                        el("pass").send_keys(password)
                        el("unlock").click()
                        wait(lambda: el("lock").is_displayed())
                        el("saved").find_elements(By.TAG_NAME, "button")[-1].click()
                        WebDriverWait(d, 8).until(EC.alert_is_present()).accept()
                        wait(lambda: "forgotten" in el("status").text)
                        before = storage.reads
                        visit(manual)
                        time.sleep(1)
                        assert not slot() and storage.reads == before
                        print("PASS Forget, zero reads on reopen")
                    else:
                        print(
                            "PASS verified manual key, encrypted-only storage, active caption and lock teardown"
                        )
                except Exception as err:
                    import traceback

                    print(
                        "FAIL",
                        stage,
                        type(err).__name__,
                        [f.lineno for f in traceback.extract_tb(err.__traceback__)],
                    )
                    try:
                        d.switch_to.window(player)
                        print("Extension", el("status").text[:120])
                    except Exception:
                        pass
                    raise RuntimeError(stage) from None


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("browser", choices=["chrome", "firefox"])
    parser.add_argument(
        "--packages",
        type=Path,
        help="Local Admin test build, store 8911 and issuer 8912",
    )
    parser.add_argument("--manual-only", action="store_true")
    parser.add_argument(
        "--continuous",
        action="store_true",
        help="85 seconds of real-time in-place playback with bounded buffering",
    )
    parser.add_argument(
        "--long",
        action="store_true",
        help="Six minutes of continuous authenticated playback",
    )
    parser.add_argument(
        "--https",
        action="store_true",
        help="Firefox test-only NSS database, HTTPS publisher and media origin",
    )
    parser.add_argument(
        "--native-hls",
        action="store_true",
        help="Offer a synthetic HLS playlist via the native HTML video element",
    )
    args = parser.parse_args()
    if args.native_hls and (
        args.continuous or args.long or args.packages or args.manual_only
    ):
        parser.error("Use --native-hls with a fresh generic fixture")
    if args.https and (args.browser != "firefox" or args.packages):
        parser.error("Use a temporary Firefox build for the local TLS fixture")
    if args.https:
        print(
            "HTTPS publisher and separate HTTPS media origin, ephemeral Firefox profile trust only"
        )
    if args.long:
        args.continuous = True
    if args.continuous and args.manual_only:
        parser.error("Choose one scenario")
    with tempfile.TemporaryDirectory() as tmp:
        test(
            args.browser,
            Path(tmp).resolve(),
            args.packages.resolve() if args.packages else None,
            args.manual_only,
            args.continuous,
            args.long,
            args.https,
            args.native_hls,
        )
