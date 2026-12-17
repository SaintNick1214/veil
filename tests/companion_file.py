"""Open a generated HTML handoff in clean Chrome contexts, from disk or loopback.

Uses the owner CLI, two loopback servers and disposable synthetic media.
No Docker, existing library, browser profile or account is required.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import secrets
import subprocess
import sys
import tempfile
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from byte_browser import fixture
from byte_checks import ROOT, cli, running
from jellyfin_local import companion_page, until
from playwright.sync_api import Error, sync_playwright

from odrm.format import key_text, read_key
from odrm.http import Handler, Server


def hosted_page(page_file):
    """Serve only the generated test page on loopback. Never log grants."""

    class OnePage(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.path != "/example.html" or self.headers.get_all("Host") != [
                f"127.0.0.1:{self.server.server_port}"
            ]:
                self.send_error(404)
                return
            data = page_file.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

    return ThreadingHTTPServer(("127.0.0.1", 0), OnePage)


def check_recipient(browser, page_file, key, mode, reads, loopback=False):
    context = browser.new_context()
    try:
        page = context.new_page()
        page.set_default_timeout(15000)
        if loopback:
            with running(hosted_page(page_file)) as handoff:
                response = page.goto(f"{handoff}/example.html")
                assert (
                    response.status == 200 and response.body() == page_file.read_bytes()
                )
                assert response.headers["cache-control"] == "no-store"
                page.get_by_role("link", name="Open in Watch").click()
        else:
            visited_file = []
            page.on(
                "framenavigated",
                lambda frame: visited_file.append(frame.url == page_file.as_uri()),
            )
            companion_page(page, page_file)
            assert any(visited_file)
        page.locator("#viewKey").wait_for(state="visible")
        assert (
            urlsplit(page.url).hostname == "127.0.0.1"
            and not urlsplit(page.url).fragment
        )
        ident, secret = read_key(key)
        wrong = key_text(ident, secrets.token_bytes(32)).encode()
        page.set_input_files(
            "#viewFile",
            {"name": "wrong.odrk", "mimeType": "text/plain", "buffer": wrong},
        )
        until(
            page,
            "document.querySelector('#status').textContent.startsWith('Authentication failed')"
            " && !document.querySelector('#unlock').hidden && movie.hidden",
        )
        before = len(reads)
        started = time.monotonic()
        if mode == "file":
            page.set_input_files("#viewFile", str(key))
        else:
            page.fill("#viewKey", key_text(ident, secret))
            page.locator("#keyForm button").click()
        page.locator("#movie").wait_for(state="visible")
        first = round(1000 * (time.monotonic() - started))
        assert page.evaluate(
            "movie.videoWidth===1280 && movie.videoHeight===720 && movie.textTracks.length===1"
            " && document.querySelector('#caption').textContent.startsWith('Authenticated playback')"
        )
        page.evaluate(
            "async()=>{movie.muted=true;movie.textTracks[0].mode='showing';await movie.play()}"
        )
        until(
            page,
            "movie.currentTime>.25 && movie.textTracks[0].activeCues?.[0]?.text==='First caption'",
        )
        started = time.monotonic()
        page.evaluate("movie.currentTime=8")
        until(
            page,
            "!movie.seeking && movie.currentTime>=8.25 && movie.readyState>=2"
            " && movie.textTracks[0].activeCues?.[0]?.text==='Seek caption'",
        )
        jump = round(1000 * (time.monotonic() - started))
        assert page.evaluate("movie.webkitAudioDecodedByteCount>0")
        count = len(reads) - before
        assert count > 0
        print(
            f"{'Loopback' if loopback else 'Direct'} HTML, {mode} key, wrong key refused. First picture {first} ms, "
            f"seek + 250 ms {jump} ms, {count} partial reads. Audio and both cues verified."
        )
    finally:
        context.close()


def exercise(root, loopback=False):
    sample = root / "sample"
    fixture(sample, seconds=12)
    source, captions = sample / "input.mp4", sample / "cc.vtt"
    captions.write_text(
        "WEBVTT\n\n00:00:00.000 --> 00:00:04.000\nFirst caption\n\n"
        "00:00:07.000 --> 00:00:11.750\nSeek caption\n",
        encoding="utf-8",
    )
    owner, store = root / "owner", root / "store"
    key, signer = owner / "view.odrk", owner / "signing.key"
    cli("encode", source, "--key-out", key, "--store", store, "--captions", captions)
    cli("init-signer", "--out", signer)
    (obj,) = store.glob("*.odrb")
    for item, args in ((source, ()), (captions, ("--track", "vtt"))):
        out = owner / ("restored" + item.suffix)
        cli("restore", obj, "--key", key, *args, "--out", out)
        assert (
            hashlib.sha256(out.read_bytes()).digest()
            == hashlib.sha256(item.read_bytes()).digest()
        )
    reads = []

    class CountRanges(Handler):
        def send_response(self, code, message=None):
            if code == 206:
                reads.append(code)
            return super().send_response(code, message)

    player = Server(
        ("127.0.0.1", 0), store, signer.read_bytes(), "http://127.0.0.1", root / "watch"
    )
    watch = f"http://127.0.0.1:{player.server_port}"
    player.watch = watch  # Match the actual origin for same-origin module and font requests.
    objects = Server(("127.0.0.1", 0), store, signer.read_bytes(), watch)
    objects.RequestHandlerClass = CountRanges
    storage = f"http://127.0.0.1:{objects.server_port}"
    page_file = root / "watch.html"
    with running(player), running(objects):
        subprocess.run(
            [
                sys.executable,
                "-B",
                ROOT / "viewer/build.py",
                root / "watch",
                "--storage-origin",
                storage,
            ],
            check=True,
        )
        result = cli(
            "library",
            source,
            "--store",
            store,
            "--key",
            key,
            "--signing-key",
            signer,
            "--watch",
            watch,
            "--storage",
            storage,
            "--ttl",
            "300",
            "--companion",
            page_file,
        )
        assert result["companion"] and result["access"] == "separate-key"
        assert b"ODRK2." not in page_file.read_bytes()
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=os.environ.get("CHROME_BIN"))
            try:
                for mode in ("file", "text"):
                    check_recipient(browser, page_file, key, mode, reads, loopback)
            finally:
                browser.close()
    print("Whole original and WebVTT restored exactly.")


if __name__ == "__main__":
    if not __debug__ or os.name != "posix" or os.getuid() == 0:
        sys.exit("Use an unprivileged POSIX account with assertions enabled.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--loopback",
        action="store_true",
        help="Use an isolated local server instead of opening a file URL",
    )
    opts = parser.parse_args()
    os.umask(0o077)
    try:
        with tempfile.TemporaryDirectory() as tmp:
            exercise(Path(tmp).resolve(), opts.loopback)
    except Error as exc:
        if "ERR_BLOCKED_BY_ADMINISTRATOR" in str(exc):
            sys.exit(
                "This browser policy blocks local HTML. Use approved private hosting."
            )
        sys.exit(
            "Browser check failed. Check CHROME_BIN, local HTML access and H.264 support."
        )
