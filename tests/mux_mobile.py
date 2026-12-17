"""Validate the opt-in Grid reader in mobile Safari with loopback MP4 ranges.

No Mux account or external media host. The test worker remaps one synthetic
URL to a loopback-only origin at the network boundary. Launch in a disposable
simulator. No key-bearing value goes on a command line or into the report.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import subprocess
import sys
import tempfile
import time
from dataclasses import replace
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from byte_browser import State, fixture, open_browser, server_types
from byte_checks import ROOT, running

from destinations.grid import Proof, seal
from transport import CLEAN_ENV

FIXTURE = "https://stream.mux.com/local/highest.mp4?token=a.b.c"
LOCAL = ("127.0.0.1", 0)


def hosts(state, movie):
    parent, _ = server_types(state)

    class Site(parent):
        def end_headers(self):
            # Also confine the worker to loopback if the test shim fails.
            if self.path == "/receive.js":
                self.send_header(
                    "Content-Security-Policy",
                    "default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; connect-src 'self' "
                    + state.origin,
                )
            super().end_headers()

        def do_GET(self):
            if self.path == "/":
                html = (Path(self.directory) / "index.html").read_text()
                html = re.sub(
                    "connect-src [^;]+;",
                    "connect-src 'self' " + state.origin + ";",
                    html,
                )
                return self.reply(
                    html.replace(
                        "</head>", '<script src="/mux-probe.js"></script></head>'
                    ),
                    "text/html",
                )
            if self.path == "/mux-probe.js":
                return self.reply(
                    (ROOT / "tests/mux_probe.js").read_text(), "text/javascript"
                )
            if self.path == "/receive.js":
                # Preserve the production parser, URL validation, signed URL
                # fingerprint, decoder and authenticated reconstruction.
                redirect = """
                {{
                  const get=self.fetch.bind(self)
                  self.fetch=(url,options)=>{{
                    if(url!=={})throw Error('unexpected test request')
                    return get({},options)
                  }}
                }}
                """.format(
                    json.dumps(FIXTURE), json.dumps(state.origin + "/highest.mp4")
                )
                return self.reply(
                    "'use strict';\n"
                    + redirect
                    + (Path(self.directory) / "receive.js").read_text(),
                    "text/javascript",
                )
            super().do_GET()

    class Media(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def end_headers(self):
            if state.mode != "no-cors":
                self.send_header("Access-Control-Allow-Origin", state.watch)
                self.send_header("Access-Control-Allow-Methods", "GET")
                self.send_header("Access-Control-Allow-Headers", "Range")
                self.send_header(
                    "Access-Control-Expose-Headers", "Content-Range,Content-Length"
                )
            self.send_header("Cache-Control", "no-store")
            super().end_headers()

        def do_OPTIONS(self):
            self.send_response(204)
            self.end_headers()

        def do_GET(self):
            match = re.fullmatch(r"bytes=(\d+)-(\d+)", self.headers.get("Range", ""))
            if (
                not match
                or self.path != "/highest.mp4"
                or self.headers.get("Origin") != state.watch
                or any(
                    k in self.headers for k in ("Cookie", "Authorization", "Referer")
                )
            ):
                state.leak = True
                return self.send_error(400)
            start, end = map(int, match.groups())
            size = movie.stat().st_size
            finish = min(size, end + 1)
            if not start < finish or finish - start > 4 * 1024 * 1024:
                return self.send_error(416)
            with state.lock:
                state.requests.append((start, finish))
            if state.mode == "late" and start:
                return self.send_error(403)
            if state.mode == "ignored":
                self.send_response(200)
                self.send_header("Content-Length", "0")
                return self.end_headers()
            with movie.open("rb") as file:
                file.seek(start)
                body = file.read(finish - start)
            self.send_response(206)
            self.send_header("Content-Type", "video/mp4")
            self.send_header("Content-Range", f"bytes {start}-{finish - 1}/{size}")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

    return Site, Media


def run(tmp, args):
    state = State(argparse.Namespace(mbps=0, latency_ms=0))
    fixture(tmp, seconds=args.seconds)
    src = tmp / "input.mp4"
    path = tmp / "grid.mp4"
    carrier = seal(src, path, tmp / "owner.odrg")
    proof = Proof.read(tmp / "owner.odrg")
    assert carrier.size > 4194304
    state.original = carrier.size
    folder = tmp / "watch"
    subprocess.run(
        [sys.executable, "-B", ROOT / "viewer/build.py", folder, "--mux"],
        env=CLEAN_ENV,
        check=True,
    )
    site, media = hosts(state, path)
    state.failures = []
    results = {
        "seconds": args.seconds,
        "sourceBytes": src.stat().st_size,
        "gridBytes": carrier.size,
        "runs": [],
    }
    launch, close = open_browser(args)
    try:
        with (
            running(
                ThreadingHTTPServer(LOCAL, partial(site, directory=str(folder)))
            ) as watch,
            running(ThreadingHTTPServer(LOCAL, media)) as origin,
        ):
            state.watch, state.origin = watch, origin
            for mode in args.cases.split(","):
                assert mode in (
                    "good",
                    "wrong",
                    "expired",
                    "late",
                    "ignored",
                    "no-cors",
                )
                state.run += 1
                state.mode = mode
                state.done.clear()
                state.requests = []
                state.measurements = []
                owner = (
                    replace(proof, key=secrets.token_bytes(32))
                    if mode == "wrong"
                    else proof
                )
                expiry = int(time.time()) + (-20 if mode == "expired" else 600)
                state.test_link = watch + "/" + owner.watch(FIXTURE, expiry, 1080)
                state.case = {"run": state.run, "sha": proof.digest}
                launch(watch + "/start/" + str(state.run))
                complete = state.done.wait(110)
                events = {event.get("stage"): event for event in state.measurements}
                first = events.get("first", {})
                seek = events.get("seek", {})
                reject = events.get("rejected", {})
                ok = complete and not state.leak and "failed" not in events
                if mode == "good":
                    ok = (
                        ok
                        and "complete" in events
                        and first.get("match")
                        and first.get("hashRemoved")
                        and first.get("width") == 1280
                        and seek.get("target", 0) > 1
                        and first["uniqueBytes"] == carrier.size
                        and first["bodyBytes"] == carrier.size
                        and (seek.get("audioEnabled") or seek.get("audioDecoded"))
                    )
                else:
                    ok = (
                        ok
                        and reject.get("hidden")
                        and reject.get("hashRemoved")
                        and not reject.get("blobIssued")
                        and not first
                    )
                    expected = {
                        "expired": "denied",
                        "wrong": "integrity",
                        "ignored": "range",
                        "late": "denied",
                        "no-cors": "network",
                    }
                    ok = ok and reject.get("reason") == expected[mode]
                    if mode == "expired":
                        ok = ok and not state.requests
                    if mode == "late":
                        ok = ok and len(state.requests) >= 2
                if not ok:
                    state.failures.append(mode)
                summary = {
                    "case": mode,
                    "passed": bool(ok),
                    "requests": len(state.requests),
                    "firstMs": first.get("ms"),
                    "seekMs": seek.get("seekMs"),
                    "target": seek.get("target"),
                    "audioEnabled": seek.get("audioEnabled"),
                    "audioDecoded": seek.get("audioDecoded"),
                    "shaMatch": first.get("match"),
                    "reason": (reject or events.get("failed", {})).get("reason"),
                    "stage": list(events)[-1] if events else "none",
                }
                print(json.dumps(summary), flush=True)
                results["runs"].append(summary)
                if not complete:
                    break
    finally:
        close()
    results.update(passed=not state.failures, leak=state.leak)
    print(
        "Input and carrier",
        results["sourceBytes"],
        results["gridBytes"],
        "leak",
        state.leak,
    )
    if args.report:
        args.report.write_text(json.dumps(results, indent=2) + "\n")
    if state.failures:
        sys.exit("Check failed for " + ", ".join(state.failures))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--chrome", default=os.getenv("CHROME_BIN"))
    p.add_argument("--simulator")
    p.add_argument("--simctl", default="simctl")
    p.add_argument("--seconds", type=int, default=9, choices=(9, 24))
    p.add_argument("--cases", default="good,wrong,expired,late,ignored,no-cors")
    p.add_argument("--report", type=Path)
    p.set_defaults(no_worker=False)
    os.umask(0o077)
    with tempfile.TemporaryDirectory() as tmp:
        run(Path(tmp), p.parse_args())
