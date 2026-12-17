"""Chromium checks for opt-in signed Mux MP4 ranges. Offline by default."""

from __future__ import annotations

import argparse
from dataclasses import replace
import functools
import http.server
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch
from urllib.parse import urlsplit

from byte_browser import fixture
from byte_checks import ROOT, running
from compare_delivery import Site
from destinations.grid import Proof, seal
from playwright.sync_api import sync_playwright
from transport import CLEAN_ENV

FAKE = "https://stream.mux.com/local/highest.mp4?token=a.b.c"


def watch(browser, origin, link, digest, case, path=None):
    context = browser.new_context()
    page = context.new_page()
    requests = []
    replies = []
    unexpected = []
    failures = []

    def failed(request):
        detail = (request.failure or "").split(" ", 1)[0]
        failures.append(
            detail if re.fullmatch("net::ERR_[A-Z_]+", detail) else "request-failed"
        )

    def before(req):
        if req.url.startswith(origin + "/") or req.url.startswith("blob:"):
            return
        if (
            urlsplit(req.url).netloc != "stream.mux.com"
            or req.method != "GET"
            or any(req.headers.get(k) for k in ("cookie", "authorization", "referer"))
        ):
            unexpected.append(True)
        requests.append(req.headers.get("range"))

    def after(r):
        if urlsplit(r.url).scheme == "https":
            replies.append((r.status, int(r.headers.get("content-length", 0))))

    def route(handler):
        req = handler.request
        if req.url.startswith(origin + "/"):
            return handler.continue_()
        if req.url != FAKE:
            unexpected.append(True)
            return handler.abort()
        match = re.fullmatch(r"bytes=(\d+)-(\d+)", req.headers.get("range", ""))
        if not match:
            unexpected.append(True)
            return handler.abort()
        lo, hi = map(int, match.groups())
        total = path.stat().st_size
        end = min(hi + 1, total)
        status = 206
        if case == "ignored":
            status = 200
        if case == "denied":
            status = 403
        if case == "late" and lo:
            status = 404
        with path.open("rb") as f:
            f.seek(lo)
            data = f.read(end - lo) if status == 206 else b""
        if case == "truncated":
            data = data[:-1]
        if case == "bad-index" and lo == 0:
            data = data[:4] + b"xxxx" + data[8:]
        headers = {
            "Access-Control-Allow-Origin": origin,
            "Access-Control-Expose-Headers": "Content-Range",
            "Content-Range": f"bytes {lo}-{end-1}/{total+(1 if case=='changed' and lo else 0)}",
            "Content-Length": str(len(data)),
            "Cache-Control": "no-store",
        }
        if case == "wrong-origin":
            headers["Access-Control-Allow-Origin"] = "https://other.invalid"
        return handler.fulfill(
            status=status, body=data, headers=headers, content_type="video/mp4"
        )

    try:
        context.on("request", before)
        context.on("response", after)
        context.on("requestfailed", failed)
        if path is not None:
            context.route("**/*", route)
        # Measure the verified Blob locally. No script sends its contents anywhere.
        page.add_init_script("""{
            const make=URL.createObjectURL
            URL.createObjectURL=function(blob){
                window.testDigest=blob.arrayBuffer().then(data=>crypto.subtle.digest('SHA-256',data))
                  .then(d=>Array.from(new Uint8Array(d),v=>v.toString(16).padStart(2,'0')).join(''))
                return make.call(URL,blob)
            }
        }""")
        page.goto(origin, wait_until="load")
        page.evaluate(
            """()=>{window.frametime=null;movie.addEventListener('loadeddata',()=>{
          window.frametime=Math.round(performance.now()-window.started)},{once:true})}"""
        )
        page.evaluate(
            """input=>{window.started=performance.now();location.hash=input.slice(input.indexOf('#'))}""",
            link,
        )
        deadline = time.monotonic() + 200
        while time.monotonic() < deadline:
            visible, error = page.evaluate(
                "()=>[!movie.hidden,document.getElementById('status').textContent]"
            )
            if visible or error:
                break
            page.wait_for_timeout(65)
        expected = case in ("live", "ok")
        category = next(
            (
                s
                for s in (
                    "range",
                    "denied",
                    "expected",
                    "expired",
                    "unavailable",
                    "signed",
                    "authentication",
                    "unsupported",
                )
                if s in error.lower()
            ),
            "other",
        )
        result = dict(
            case=case,
            visible=visible,
            requests=len(requests),
            declaredBytes=sum(n for _, n in replies),
            unsafe=len(unexpected),
            failures=sorted(set(failures)),
            cleared=page.evaluate("!location.hash"),
        )
        if visible:
            result["sha256Match"] = page.evaluate("window.testDigest") == digest
            result["firstMs"] = page.evaluate("window.frametime")
            page.evaluate("async()=>{movie.muted=true;await movie.play()}")
            for _ in range(200):
                if page.evaluate("movie.currentTime>0.35"):
                    break
                page.wait_for_timeout(50)
            assert page.evaluate("movie.currentTime>0.35")
            page.evaluate(
                """()=>{movie.pause();window.startSeek=performance.now();window.seekMs=null
               movie.onseeked=()=>window.seekMs=Math.round(performance.now()-window.startSeek)
               movie.currentTime=Math.floor(movie.duration*.8)}"""
            )
            for _ in range(200):
                if page.evaluate("window.seekMs!==null"):
                    break
                page.wait_for_timeout(50)
            result.update(
                page.evaluate(
                    """()=>({seekMs:window.seekMs,second:movie.currentTime,
                     audio:movie.webkitAudioDecodedByteCount>0,width:movie.videoWidth,height:movie.videoHeight})"""
                )
            )
        else:
            result["reason"] = category
        print(json.dumps(result), flush=True)
        assert not unexpected and result["cleared"] and visible == expected
        if expected:
            assert (
                result["sha256Match"]
                and result["firstMs"]
                and result["seekMs"] is not None
            )
            assert result["width"] == 1280 and result["audio"] and result["second"] > 1
            assert requests and all(code == 206 for code, _ in replies)
        else:
            assert error and not page.evaluate("Boolean(window.testDigest)")
            if case in ("forged", "foreign", "expired", "disabled"):
                assert not requests
            if case in ("late", "changed"):
                assert len(requests) >= 2
        return result
    finally:
        context.close()


def site(folder):
    return http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), functools.partial(Site, directory=str(folder))
    )


def offline(tmp, args):
    with patch.dict(os.environ, CLEAN_ENV, clear=True):
        fixture(tmp, seconds=9)
        carrier = seal(tmp / "input.mp4", tmp / "grid.mp4", tmp / "owner.odrg")
        for name, flags in (("watch", ["--mux"]), ("bare", [])):
            subprocess.run(
                [sys.executable, "-B", ROOT / "viewer/build.py", tmp / name, *flags],
                check=True,
            )
    proof = Proof.read(tmp / "owner.odrg")
    assert carrier.size > 4194304
    with (
        running(site(tmp / "watch")) as origin,
        running(site(tmp / "bare")) as bare,
        sync_playwright() as pw,
    ):
        browser = pw.chromium.launch(executable_path=args.chrome)
        for case in (
            "ok",
            "disabled",
            "foreign",
            "forged",
            "expired",
            "ignored",
            "denied",
            "late",
            "truncated",
            "changed",
            "wrong-origin",
            "bad-index",
            "wrong",
        ):
            base = bare if case == "disabled" else origin
            src = FAKE
            if case == "foreign":
                src = FAKE.replace("mux.com", "mux.com.invalid")
            if case == "forged":
                src = FAKE + "&redirect=other"
            expiry = int(time.time()) + (-10 if case == "expired" else 900)
            owner = (
                replace(proof, key=secrets.token_bytes(32))
                if case == "wrong"
                else proof
            )
            link = base + "/" + owner.watch(src, expiry, 1080)
            watch(browser, base, link, proof.digest, case, carrier.path)
        browser.close()


def live(tmp, args):
    """Recover, then consume the exported included-key fragment without writing it."""
    import destinations.__main__ as dest
    from destinations.grid import checksum

    owner = Proof.read(args.proof)
    with patch.dict(os.environ, CLEAN_ENV, clear=True):
        subprocess.run(
            [sys.executable, "-B", ROOT / "viewer/build.py", tmp / "watch", "--mux"],
            check=True,
        )
    with running(site(tmp / "watch")) as origin:

        def keep(out, data):
            if out != tmp / "watch.link":
                raise ValueError
            links.append(data.strip().decode())

        links = []
        options = argparse.Namespace(
            action="recover",
            proof=args.proof,
            mux_env=True,
            stream_env=False,
            network_env=args.network_env,
            receipt=args.receipt,
            watch=origin,
            include_key=True,
            grant_out=None,
            watch_link=tmp / "watch.link",
            out=tmp / "checked.mp4",
        )
        with patch.object(dest, "save_private", keep):
            dest.run(options)
        assert len(links) == 1 and checksum(options.out) == owner.digest
        # Do not forward any account bindings to the browser or its driver.
        env = dict(CLEAN_ENV)
        for key in (
            "HOME",
            "TMPDIR",
            "XDG_RUNTIME_DIR",
            "SSL_CERT_FILE",
            "NODE_EXTRA_CA_CERTS",
        ):
            if key in os.environ:
                env[key] = os.environ[key]
        if args.network_env:
            for key in (
                "HTTPS_PROXY",
                "HTTP_PROXY",
                "NO_PROXY",
                "https_proxy",
                "http_proxy",
                "no_proxy",
            ):
                if key in os.environ:
                    env[key] = os.environ[key]
        with patch.dict(os.environ, env, clear=True), sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=args.chrome)
            watch(browser, origin, links.pop(), owner.digest, "live")
            browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chrome", default=os.environ.get("CHROME_BIN"))
    parser.add_argument("--proof", type=Path)
    parser.add_argument("--receipt", type=Path)
    parser.add_argument("--network-env", action="store_true")
    parser.add_argument(
        "--confirm-delivery",
        action="store_true",
        help="Fetch a private 24 s synthetic receipt twice, once through the CLI and once in Chromium.",
    )
    args = parser.parse_args()
    if any(
        (args.proof, args.receipt, args.confirm_delivery, args.network_env)
    ) and not all((args.proof, args.receipt, args.confirm_delivery)):
        parser.error("Live checks require --proof, --receipt and --confirm-delivery.")
    try:
        with tempfile.TemporaryDirectory() as root:
            (live if args.confirm_delivery else offline)(Path(root), args)
    except Exception as exc:
        sys.exit("Mux recipient check failed (" + type(exc).__name__ + ").")
