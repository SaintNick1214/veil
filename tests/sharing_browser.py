"""Loopback only. Drive the deployed Admin, Watch and installed private players."""

import argparse
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import ExitStack, contextmanager
from pathlib import Path
from urllib.parse import quote

import httpx
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

ROOT = Path(__file__).resolve().parents[1]
EXT = ROOT / "integrations/browser-extension"
sys.path[:0] = [str(ROOT), str(EXT)]
from browsers import browser, open_player, toolbar
from smoke import WATCH, Storage, cli, running, small_fixture, watch_link

from odrm.http import Server

PYTHON = sys.executable


def port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def origin(number):
    return "http://127.0.0.1:" + str(number)


@contextmanager
def process(args, url, env):
    proc = subprocess.Popen(
        args if args[0] == "./Start VEIL.command" else [PYTHON, *args],
        cwd=ROOT,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    try:
        with httpx.Client(trust_env=False, timeout=1) as client:
            for _ in range(120):
                assert proc.poll() is None, "Loopback service stopped before readiness"
                try:
                    if client.get(url).status_code == 200:
                        break
                except httpx.TransportError:
                    pass
                time.sleep(0.1)
            else:
                raise RuntimeError("Readiness timeout")
        yield proc
    finally:
        if proc.poll() is None:
            proc.terminate()
        proc.wait(10)
        logs = proc.stderr.read()
        assert all(
            x not in logs
            for x in (b"veil://grant", b"VEIL1 ", b"ODRK2.", b"Bearer ", b"#odrm=")
        )


def check(name, binary, root, desktop):
    admin_port, issuer_port = port(), port()
    admin, issuer = origin(admin_port), origin(issuer_port)
    env = {
        k: v for k, v in os.environ.items() if k in {"PATH", "HOME", "LANG", "TMPDIR"}
    }
    env["PORT"] = str(admin_port)

    def command(*args):
        subprocess.run([PYTHON, *args], check=True, cwd=ROOT, env=env)

    common = ["--data", root / "state", "--master", root / "master", "--issuer", issuer]
    command("-m", "grants", "init", *common)
    command(
        "-m",
        "grants",
        "token",
        "--out",
        root / "token",
        "--verifier",
        root / "verifier",
    )
    small_fixture(root)
    key = root / "private/key.odrk"
    ident = cli(
        "encode",
        root / "input.mp4",
        "--store",
        root / "objects",
        "--key-out",
        key,
        "--captions",
        root / "cc.vtt",
    )["id"]
    secret = secrets.token_bytes(32)
    pages = Server(
        ("127.0.0.1", 0), root / "empty", secrets.token_bytes(32), WATCH, root / "watch"
    )
    watch = pages.watch = origin(pages.server_port)
    storage = Server(("127.0.0.1", 0), root / "objects", secret, watch)
    storage.RequestHandlerClass = Storage
    storage.reads = storage.max_seek_start = 0
    storage.seeking = storage.large = False
    build = root / "extension"
    with ExitStack() as stack:
        base = stack.enter_context(running(storage))
        link = watch_link(base, secret, ident).replace(WATCH, watch)
        for builder, out in [
            (EXT / "build.py", build),
            ("viewer/build.py", root / "watch"),
        ]:
            command(builder, out, "--storage-origin", base, "--issuer", issuer)
        stack.enter_context(running(pages))
        stack.enter_context(
            process(
                [
                    "./Start VEIL.command",
                    "--no-browser",
                    "--no-local-services",
                    "--port",
                    str(admin_port),
                ]
                if desktop
                else [
                    "-m",
                    "uvicorn",
                    "server:app",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    str(admin_port),
                    "--no-access-log",
                    "--no-proxy-headers",
                ],
                admin + "/admin",
                env,
            )
        )

        def start():
            return stack.enter_context(
                process(
                    [
                        "-m",
                        "grants",
                        "serve",
                        *common,
                        "--owner",
                        root / "verifier",
                        "--watch",
                        watch,
                        "--port",
                        str(issuer_port),
                    ],
                    issuer + "/v1/info",
                    env,
                )
            )

        # The public site places only a visible <video> with an opaque URL.
        # Its own same-origin backend serves our synthetic ciphertext and
        # publishes VEIL's explicit response signal. No human-authored marker.
        class Publisher(Storage):
            def do_GET(self):
                if self.path == "/featured":
                    return self.file(
                        root / "objects" / (ident + ".odrb"), "application/octet-stream"
                    )
                if self.path not in ("/ordinary", "/catalog"):
                    return super().do_GET()
                src = ' src="/featured"' if self.path == "/catalog" else ""
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(
                    (
                        '<!doctype html><video controls width=320 data-issuer="https://ignored.invalid"'
                        + src
                        + "></video>"
                    ).encode()
                )

        storage.RequestHandlerClass = Publisher
        site = base
        service = start()
        d, extension = stack.enter_context(
            browser(name, binary, build, root / "profile")
        )
        web, player = open_player(d, extension)
        switch = d.switch_to.window

        def el(id):
            return d.find_element(By.ID, id)

        def wait(fn, seconds=20):
            return WebDriverWait(d, seconds, poll_frequency=0.15).until(lambda _: fn())

        def css(selector):
            return d.find_element(By.CSS_SELECTOR, selector)

        def form(op):
            return css("#share-" + op + " button")

        def submit(op):
            button = form(op)
            button.click()
            WebDriverWait(d, 12).until(EC.staleness_of(button))
            wait(lambda: not el("content").get_attribute("aria-busy"))

        def action(op):
            return css('[data-sharing="' + op + '"]')

        def admin_page():
            switch(web)
            d.get(admin)
            wait(
                lambda: el("openAdmin").is_displayed() and el("openAdmin").is_enabled()
            )
            el("openAdmin").click()
            d.switch_to.frame(el("adminFrame"))
            wait(lambda: d.find_elements(By.CSS_SELECTOR, 'a[href="#sharing"]'))
            css('a[href="#sharing"]').click()
            wait(lambda: el("title").text == "Sharing")

        def invite():
            switch(web)
            d.switch_to.frame(el("adminFrame"))
            form("invite").click()
            wait(lambda: d.find_elements(By.ID, "inviteCode"))
            code = el("inviteCode").get_property("value")
            assert code.startswith("veil://grant/v1#" + quote(issuer, safe="") + "!")
            el("continue").click()
            wait(lambda: not el("content").get_attribute("aria-busy"))
            assert code not in d.page_source and not d.find_elements(
                By.ID, "inviteCode"
            )
            return code

        def revoke(op):
            switch(web)
            d.switch_to.frame(el("adminFrame"))
            action("status").click()
            wait(lambda: not el("content").get_attribute("aria-busy"))
            action(op).click()
            wait(lambda: el("prompt").is_displayed())
            el("continue").click()
            wait(lambda: not el("content").get_attribute("aria-busy"))
            assert "Revoked" in el("content").text

        def enroll(code):
            el("deviceInvite").send_keys(code)
            el("deviceJoin").click()
            wait(lambda: "Device enrolled" in el("deviceNote").text)
            assert (
                not el("deviceInvite").get_property("value")
                and code not in d.current_url
            )
            assert code not in d.page_source

        def open_device(is_extension):
            if is_extension:
                el("grant").send_keys(link)
            else:
                d.get(link)
                wait(lambda: el("unlock").is_displayed())
            wait(lambda: el("devicePlay").is_displayed())
            el("devicePlay").click()

        def seek():
            wait(
                lambda: d.execute_script(
                    "return document.querySelector('video').videoWidth>0"
                )
            )
            # Measure a decoded synthetic tone before it reaches a muted sink.
            d.execute_script("""
              const v=document.querySelector('video'), ctx=new AudioContext()
              const src=ctx.createMediaElementSource(v), meter=ctx.createAnalyser(), sink=ctx.createGain()
              sink.gain.value=0;src.connect(meter);meter.connect(sink);sink.connect(ctx.destination)
              window.sampleTone=()=>{const a=new Float32Array(meter.fftSize);meter.getFloatTimeDomainData(a)
                return a.some(x=>Math.abs(x)>0.002)}
              ctx.resume();v.muted=false;v.textTracks[0].mode='showing';v.currentTime=2;v.play()
            """)
            wait(
                lambda: d.execute_script("""
               const v=document.querySelector('video')
               return v.currentTime>2.1 && !v.seeking && v.textTracks[0].activeCues[0]?.text==='First caption' && sampleTone()
            """),
                8,
            )
            assert storage.reads > 2

        def unlock(password, create):
            el("pass").send_keys(password)
            if create:
                el("confirm").send_keys(password)
            el("unlock").click()
            wait(lambda: el("lock").is_displayed())

        stage = "Admin setup"
        try:
            admin_page()
            css("#share-connect [name=issuer]").send_keys(issuer)
            css("#share-connect [name=token]").send_keys(
                (root / "token").read_text().strip()
            )
            submit("connect")
            css("#share-asset [name=name]").send_keys("Synthetic video")
            css("#share-asset [name=key]").send_keys(str(key))
            css("#share-asset [name=link]").send_keys(link)
            submit("asset")
            assert ident in el("content").text
            css("#share-collection [name=name]").send_keys("Season")
            submit("collection")
            submit("add")
            css("#share-grant [name=name]").send_keys("Test viewer")
            css('#shareTarget option[value^="collection:"]').click()
            assert not el("shareLive").is_selected() and el("shareLive").is_enabled()
            submit("grant")
            code = invite()
            d.switch_to.new_window("tab")
            recipient = d.current_window_handle
            d.get(watch)
            stage = "Watch enrollment"
            enroll(code)
            el("deviceInvite").send_keys(code)
            el("deviceJoin").click()
            wait(lambda: "already used" in el("deviceNote").text)
            stage = "Watch playback"
            open_device(False)
            seek()
            print(name, "Watch enrolled, sought, decoded tone and captions", flush=True)
            stage = "Watch device revocation"
            revoke("disconnect")
            switch(recipient)
            assert el("movie").is_displayed()
            el("another").click()
            before = storage.reads
            open_device(False)
            wait(lambda: "Access denied" in el("status").text)
            assert storage.reads == before
            print(name, "Watch denied new playback after device revocation", flush=True)
            stage = "Extension enrollment"
            code = invite()
            switch(player)
            password = secrets.token_urlsafe(24)
            el("pass").send_keys(password)
            el("confirm").send_keys(password)
            enroll(code)
            el("lock").click()
            d.refresh()
            wait(lambda: el("unlock").is_displayed())
            unlock(password, False)
            stage = "Offline issuer"
            service.terminate()
            service.wait(10)
            open_device(True)
            wait(lambda: "unreachable" in el("status").text)
            stage = "Service restart"
            start()
            stage = "Extension toolbar and enrollment binding"
            switch(recipient)
            d.get(site + "/ordinary")
            toolbar(
                d,
                recipient,
                player,
                name,
                "No VEIL signal available. Ordinary playback stays unchanged.",
            )
            wait(lambda: el("source").text == site)
            el("enable").click()
            wait(lambda: el("disable").is_displayed())
            stage = "Automatic first play with grant and no saved movie"

            def revisit():
                switch(recipient)
                d.get(site + "/ordinary")
                time.sleep(0.6)
                assert d.execute_script(
                    "return !document.querySelector('video').hasAttribute('src')"
                )
                d.get(site + "/catalog")
                assert d.execute_script(
                    "return document.querySelector('video').src.endsWith('/featured')"
                )
                assert code not in d.page_source and link not in d.page_source

            before = storage.reads
            revisit()
            wait(lambda: storage.reads > before)
            switch(player)
            wait(lambda: el("movie").is_displayed())
            seek()
            assert not el("saved").text
            print(
                name,
                "Extension enrolled, reloaded, handled offline, sought, decoded tone and captions after restart",
                flush=True,
            )
            stage = "Extension grant revocation"
            revoke("revoke")
            switch(player)
            assert el("movie").is_displayed()
            el("stop").click()
            before = storage.reads
            revisit()
            time.sleep(1)
            switch(player)
            wait(lambda: "Access denied" in el("status").text)
            assert storage.reads == before
            stage = "Manual replay with owner's independent key"
            el("grant").send_keys(link)
            el("key").send_keys(key.read_text().strip())
            el("start").click()
            wait(
                lambda: d.execute_script(
                    "return document.querySelector('video').videoWidth>0"
                )
            )
            print(
                name,
                "Grant revoked, new issue denied before storage read, manual key still plays",
                flush=True,
            )
        except Exception:
            # Never dump HTML, form values, screenshots, URLs or driver logs.
            print("Failed at", stage, flush=True)
            for ident in ("notice", "status", "deviceNote"):
                for node in d.find_elements(By.ID, ident):
                    print(ident, node.text[:180], flush=True)
            raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chrome", type=Path)
    parser.add_argument("--firefox", type=Path)
    parser.add_argument(
        "--desktop",
        action="store_true",
        help="Use the macOS source launcher with the matching codec kit",
    )
    args = parser.parse_args()
    desktop = vars(args).pop("desktop")
    if not (args.chrome or args.firefox):
        parser.error("Supply at least one binary")
    for name, binary in vars(args).items():
        if binary:
            with tempfile.TemporaryDirectory() as temp:
                check(name, binary.resolve(), Path(temp).resolve(), desktop)
