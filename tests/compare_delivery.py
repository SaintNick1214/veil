"""Exactly the same generated clip over signed local HTTP and a simulated Stream delivery."""

from __future__ import annotations

import argparse
import functools
import http.server
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlsplit

from byte_browser import fixture
from byte_checks import ROOT, cli, running
from destinations.grid import Proof, checksum, recover, seal
from odrm.http import Handler, Server
from playwright.sync_api import sync_playwright
import transport


def hls(movie):
    """Split fMP4 using ISO box sizes rather than looking for bytes inside frames."""
    data = movie.read_bytes()
    start = 0
    starts = []
    while start < len(data):
        size = int.from_bytes(data[start : start + 4], "big")
        assert 8 <= size <= len(data) - start
        if data[start + 4 : start + 8] == b"moof":
            starts.append(start)
        start += size
    assert starts
    parts = {"init.mp4": data[: starts[0]]}
    playlist = '#EXTM3U\n#EXT-X-MAP:URI="init.mp4"\n'
    for i, pos in enumerate(starts):
        end = starts[i + 1] if i + 1 < len(starts) else len(data)
        parts[f"s{i}.m4s"] = data[pos:end]
        playlist += f"#EXTINF:4,\ns{i}.m4s\n"
    parts["index.m3u8"] = (playlist + "#EXT-X-ENDLIST\n").encode()
    parts["video.m3u8"] = (
        b"#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=7000000,RESOLUTION=1920x1080\nindex.m3u8\n"
    )
    return parts


class Site(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def watch(browser, link, count, fixtures=None):
    context = browser.new_context()
    sent = []
    unexpected = []

    def intercept(route):
        req = route.request
        u = urlsplit(req.url)
        if u.hostname == "127.0.0.1":
            route.continue_()
            return
        name = u.path.rsplit("/", 1)[-1]
        if (
            fixtures
            and u.hostname == "customer-local.cloudflarestream.com"
            and name in fixtures
            and req.method == "GET"
            and not any(
                k in req.headers for k in ("authorization", "cookie", "referer")
            )
        ):
            data = fixtures[name]
            route.fulfill(
                body=data,
                content_type="application/vnd.apple.mpegurl"
                if name.endswith("m3u8")
                else "video/mp4",
                headers={
                    "Access-Control-Allow-Origin": "*",
                    "Cache-Control": "no-store",
                },
            )
            sent.append(len(data))
        else:
            unexpected.append(True)
            route.abort()

    context.route("**/*", intercept)
    page = context.new_page()
    try:
        # Pass sensitive fragments through script memory. No URL logging or trace.
        page.goto(link.split("#")[0], wait_until="load")
        page.evaluate("""()=>{window.frameSeen=null;movie.addEventListener('loadeddata',()=>{
          window.frameSeen=performance.now()},{once:true})}""")
        page.evaluate(
            """link=>{window.t0=performance.now();location.hash=link.slice(link.indexOf('#'))}""",
            link,
        )
        deadline = time.monotonic() + 200
        while time.monotonic() < deadline:
            opened = page.evaluate(
                "()=>[!movie.hidden,movie.videoWidth,document.getElementById('status').textContent.length]"
            )
            if opened[0] or opened[2]:
                break
            page.wait_for_timeout(40)
        if not opened[0] or opened[1] != 1280:
            raise AssertionError("Watch did not authenticate the local test media")
        first = round(page.evaluate("window.frameSeen-window.t0"))
        before = sum(sent) if fixtures else sum(count)
        page.evaluate(
            "()=>{window.seekStart=performance.now();window.ms=null;movie.onseeked=()=>window.ms=performance.now()-window.seekStart;movie.currentTime=19}"
        )
        for _ in range(300):
            value = page.evaluate("window.ms")
            if value is not None:
                break
            page.wait_for_timeout(50)
        assert value is not None and page.evaluate("movie.currentTime") >= 19
        assert not unexpected and page.evaluate("location.hash.length===0")
        return {
            "loadedDataMs": first,
            "seekMs": round(value),
            "atReady": before,
            "atSeek": sum(sent) if fixtures else sum(count),
        }
    finally:
        context.close()


def main(tmp, a):
    fixture(tmp)
    source = tmp / "input.mp4"
    result = dict(source=source.stat().st_size, sha256=checksum(source), seconds=24)
    print("Source", result["source"], flush=True)
    site_path = tmp / "watch"
    key, signing = tmp / "key", tmp / "signer"
    cli("init-signer", "--out", signing)
    obj = cli("encode", source, "--store", tmp / "objects", "--key-out", key)
    cli(
        "restore",
        tmp / "objects" / (obj["id"] + ".odrb"),
        "--key",
        key,
        "--out",
        tmp / "copy",
    )
    assert checksum(tmp / "copy") == result["sha256"]
    result["http"] = dict(upload=obj["bytes"], exact=True)
    grid = seal(source, tmp / "carrier.mp4", tmp / "proof")
    print("Grid", grid.size, grid.seconds, "carrier seconds", flush=True)
    proof = Proof.read(tmp / "proof")
    assert proof.carrier(grid.path) == grid
    rendition = tmp / "rendition.mp4"
    transport.local_pass(grid.path, rendition, 1920, 1080)
    result["grid"] = recover(rendition, proof, tmp / "original")
    assert checksum(tmp / "original") == result["sha256"]
    result["grid"].update(upload=grid.size, seconds=grid.seconds)
    print("Verified local transcode", result["grid"], flush=True)
    requests = []

    class Storage(Handler):
        def file(self, path, mime):
            lo, hi = map(int, self.headers["Range"][6:].split("-"))
            super().file(path, mime)
            requests.append(hi - lo + 1)

    site = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), functools.partial(Site, directory=str(site_path))
    )
    with running(site) as origin:
        store = Server(("127.0.0.1", 0), tmp / "objects", signing.read_bytes(), origin)
        store.RequestHandlerClass = Storage
        with running(store) as base, sync_playwright() as pw:
            subprocess.run(
                [
                    sys.executable,
                    "-B",
                    str(ROOT / "viewer" / "build.py"),
                    str(site_path),
                    "--storage-origin",
                    base,
                ],
                check=True,
                stdout=subprocess.DEVNULL,
            )
            cli(
                "share",
                "--key",
                key,
                "--out",
                tmp / "link",
                "--include-key",
                "--signing-key",
                signing,
                "--storage",
                base,
                "--watch",
                origin,
            )
            browser = pw.chromium.launch(executable_path=a.chrome)
            result["http"].update(
                watch(browser, (tmp / "link").read_text().strip(), requests)
            )
            # Playwright intercepts the synthetic hostname. No real URL, export or account.
            mock = "https://customer-local.cloudflarestream.com/fake.viewer.signature/manifest/video.m3u8"
            link = origin + "/" + proof.watch(mock, int(time.time() + 3600), 1080)
            result["grid"].update(watch(browser, link, [], hls(rendition)))
            browser.close()
    print(json.dumps(result), flush=True)
    if a.report:
        a.report.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--chrome", default=os.environ.get("CHROME_BIN"))
    parser.add_argument("--report", type=Path)
    with tempfile.TemporaryDirectory() as folder:
        main(Path(folder), parser.parse_args())
