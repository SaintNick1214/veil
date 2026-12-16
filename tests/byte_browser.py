"""Repeatable two-origin Watch exercise with no real credentials or media."""
from __future__ import annotations

import argparse
import base64
import functools
import http.server
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import threading
import time
from urllib.parse import urlsplit

from byte_checks import ROOT, cli, running
from odrm.format import HEADER, key_text
from odrm.http import Handler, Server


def fixture(path, seconds=24):
    """A generated H.264 test pattern with a continuous 440 Hz tone."""
    path.mkdir(mode=0o700, exist_ok=True, parents=True)
    subprocess.run([
        "ffmpeg", "-nostdin", "-loglevel", "error", "-f", "lavfi", "-i",
        f"testsrc2=s=1280x720:r=24:d={seconds}", "-f", "lavfi", "-i",
        f"sine=frequency=440:sample_rate=48000:duration={seconds}",
        "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "veryfast",
        "-crf", "19", "-g", "48", "-threads", "4", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart",
        "-shortest", str(path/"input.mp4")], check=True)
    (path/"cc.vtt").write_text("WEBVTT\n\n00:00:00.000 --> 00:00:06.000\nFirst caption\n\n"
                               "00:00:15.000 --> 00:10:00.000\nSeek caption\n")


class State:
    """Collect only allowlisted metrics. Test secrets never enter a report."""
    def __init__(self, args):
        self.lock = threading.Lock()
        self.rate, self.delay, self.next = args.mbps, args.latency_ms/1000, 0
        self.done = threading.Event()
        self.run = 0
        self.failures = []
        self.requests = []
        self.measurements = []
        self.grant = self.case = self.mode = None
        self.leak = False

    def record(self, msg):
        if msg["run"] != self.run:
            return
        clean = {k: v for k, v in msg.items() if isinstance(v, (bool, int)) and k.isidentifier()
                 and len(k) <= 20}
        for k in ("stage", "reason", "stageReason"):
            if msg.get(k) in ("launch", "wrong-key", "first", "playing", "seek", "complete",
                              "rejected", "failed", "timeout", "open", "exception", "missing",
                              "denied", "integrity", "range", "codec", "network", "origin", "other"):
                clean[k] = msg[k]
        with self.lock:
            spans = sorted(self.requests)
        covered, through, gaps = 0, 0, 0
        for start, end in spans:
            if start > through and start < self.original:
                gaps = max(gaps, start-through)
            covered += max(0, end - max(through, start))
            through = max(through, end)
        clean.update(bodyBytes=sum(b-a for a, b in spans), requests=len(spans),
                     uniqueBytes=covered, gapBytes=gaps)
        self.measurements.append(clean)
        if clean.get("stage") in ("failed", "complete", "rejected"):
            self.done.set()


def server_types(state):
    class Storage(Handler):
        def do_GET(self):
            if (any(k in self.headers for k in ("Cookie", "Authorization", "Referer")) or
                    "ODRK2" in self.path or "#" in self.path or self.path != state.grant):
                state.leak = True
                return self.empty(400)
            if state.mode == "late-loss" and self.headers.get("Range","").startswith("bytes="):
                lo = int(self.headers["Range"].split("=")[1].split("-")[0])
                if state.original*0.62 < lo < state.original*0.98:
                    return self.empty(404)
            if state.mode == "expired":
                return self.empty(403)
            if state.mode == "missing" and self.headers.get("Range") != f"bytes=0-{HEADER-1}":
                return self.empty(404)
            if state.mode == "ignored-range":
                self.send_response(200)
                self.send_header("Content-Length", "0")
                return self.end_headers()
            return super().do_GET()

        def file(self, path, mime):
            pair = self.headers.get("Range","").removeprefix("bytes=").split("-")
            if len(pair) != 2 or not all(v.isdecimal() for v in pair):
                state.leak = True
                return self.empty(400)
            lo, hi = int(pair[0]), int(pair[1])+1
            # Model one bottleneck across native seeks. Delay responses, keep
            # production bytes and headers intact and count completed bodies.
            with state.lock:
                due = max(state.next, time.monotonic()+state.delay)
                state.next = due + ((hi-lo)*8/1e6/state.rate if state.rate else 0)
                delay = state.next - time.monotonic()
                run = state.run
            if delay > 0:
                time.sleep(delay)
            try:
                super().file(path, mime)
            except (BrokenPipeError, ConnectionResetError):
                return
            with state.lock:
                if run == state.run:
                    state.requests.append((lo, hi))

    class Site(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def end_headers(self):
            self.send_header("Cache-Control", "no-store")
            super().end_headers()

        def reply(self, body, mime="application/json"):
            if isinstance(body,str):
                body = body.encode()
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path.startswith("/start/"):
                # No fragment, grant, API token or decryption key in command arguments.
                return self.reply('<!doctype html><meta name="referrer" content="no-referrer">'
                                  '<title>Local test</title><script src="/bootstrap.js"></script>',
                                  "text/html")
            if self.path == "/bootstrap.js":
                return self.reply("location.replace("+json.dumps(state.test_link)+")", "text/javascript")
            if self.path == "/case":
                return self.reply(json.dumps(state.case))
            if self.path == "/":
                return self.reply((Path(self.directory)/"index.html").read_text().replace(
                    "</body>", '<script defer src="/probe.js"></script></body>'), "text/html")
            if self.path == "/probe.js":
                return self.reply((ROOT/"tests"/"byte_probe.js").read_text(), "text/javascript")
            if "?" in self.path or "#" in self.path or "ODRK2" in self.path:
                state.leak = True
            super().do_GET()

        def do_POST(self):
            size = int(self.headers.get("Content-Length", 0))
            if self.path != "/measure" or size > 1024:
                return self.send_error(403)
            msg = json.loads(self.rfile.read(size))
            self.reply("{}")
            state.record(msg)

    return Site, Storage


def open_browser(a):
    if a.simulator:
        def launch(page):
            subprocess.run([a.simctl, "openurl", a.simulator, page], check=True, timeout=30)
        return launch, lambda: None
    from playwright.sync_api import sync_playwright
    pw = sync_playwright().start()
    browser = pw.chromium.launch(executable_path=a.chrome, args=["--disable-dev-shm-usage"])
    pages = []

    def launch(url):
        if pages:
            pages.pop().context.close()
        context = browser.new_context(viewport={"width":390,"height":810},
                                      service_workers="block" if a.no_worker else "allow")
        def check(request):
            if urlsplit(request.url).hostname not in ("127.0.0.1", None):
                raise AssertionError("Unexpected network destination")
        context.on("request", check)
        page = context.new_page()
        pages.append(page)
        page.goto(url, wait_until="commit", timeout=20000)
    def close():
        browser.close()
        pw.stop()
    return launch, close


def run(a, tmp, launch):
    fixture(tmp, a.seconds)
    site_path = tmp/"site"
    site_path.mkdir()
    key = tmp/"owner"/"movie.odrk"
    signing = tmp/"owner"/"signing"
    storage = tmp/"objects"
    cli("init-signer","--out",signing)
    stats = cli("encode",tmp/"input.mp4","--key-out",key,"--captions",tmp/"cc.vtt",
                "--store",storage,"--chunk-kib",a.chunk)
    ident = stats["id"]
    obj = storage/(ident+".odrb")
    cli("restore",obj,"--key",key,"--out",tmp/"restored.mp4")
    assert (tmp/"restored.mp4").read_bytes() == (tmp/"input.mp4").read_bytes()
    state = State(a)
    state.original = stats["original"]
    site_cls, storage_cls = server_types(state)
    site = http.server.ThreadingHTTPServer(("127.0.0.1",0),functools.partial(site_cls,directory=str(site_path)))
    results = {"sourceBytes":stats["original"],"objectBytes":stats["bytes"],
               "chunkKiB":a.chunk,"seconds":a.seconds,"mbps":a.mbps,"latencyMs":a.latency_ms,
               "exactRestore":True,"runs":[]}
    with running(site) as origin:
        server = Server(("127.0.0.1",0), storage, signing.read_bytes(), origin)
        server.RequestHandlerClass = storage_cls
        with running(server) as base:
            subprocess.run([sys.executable,"-B",str(ROOT/"viewer"/"build.py"),str(site_path),
                            "--storage-origin",base],check=True,stdout=subprocess.DEVNULL)
            for mode in a.cases.split(","):
                state.run += 1
                state.done.clear()
                state.mode, state.measurements, state.requests = mode, [], []
                link = tmp/"owner"/f"link{state.run}"
                args = ["share","--key",key,"--signing-key",signing,"--watch",origin,
                        "--storage",base,"--out",link,"--ttl",str(3600+state.run)]
                cli(*args, *([] if mode=="recipient" else ["--include-key"]))
                state.test_link = link.read_text().strip()
                bundle = json.loads(base64.urlsafe_b64decode(state.test_link.split("#odrm=")[1]+"==="))
                state.grant = bundle["url"].removeprefix(base)
                state.case = {"action":"negative","run":state.run,"seek":a.seconds-5,"pressure":a.pressure}
                if mode == "recipient":
                    state.case.update(action="recipient",right=key.read_text().strip(),
                                      wrong=key_text(ident,secrets.token_bytes(32)))
                elif mode in ("included", "late-loss"):
                    state.case.update(action="included", late=mode=="late-loss")
                elif mode=="tampered":
                    with obj.open("r+b") as f:
                        f.seek(HEADER)
                        old = f.read(1)
                        f.seek(HEADER)
                        f.write(bytes([old[0]^1]))
                elif mode=="no-cors":
                    server.watch = "https://other.example"
                launch(origin+"/start/"+str(state.run))
                finished = state.done.wait(85)
                if mode=="tampered":
                    with obj.open("r+b") as f:
                        f.seek(HEADER)
                        f.write(old)
                server.watch = origin
                measured = {m["stage"]:m for m in state.measurements}
                summary = {"case":mode,"events":state.measurements}
                results["runs"].append(summary)
                expected = {"expired":"denied","missing":"missing","tampered":"integrity",
                            "ignored-range":"range","no-cors":"network"}
                if not finished or state.leak or "failed" in measured:
                    state.failures.append(mode)
                elif mode=="late-loss":
                    rejected = measured.get("rejected",{})
                    if not measured.get("first") or not rejected.get("hidden") or rejected.get("reason")!="missing":
                        state.failures.append(mode)
                elif mode in expected:
                    last = measured.get("rejected",{})
                    if last.get("reason")!=expected[mode] or not last.get("hidden"):
                        state.failures.append(mode)
                else:
                    first, seek = measured.get("first",{}), measured.get("seek",{})
                    if (not first.get("width") or first.get("overflow") or not first.get("hashRemoved")
                        or seek.get("overflow") or not seek.get("secondCue") or not measured.get("playing",{}).get("firstCue")
                        or mode=="recipient" and "wrong-key" not in measured
                        or a.require_skip and seek.get("gapBytes",0)<stats["original"]//4
                        or a.no_worker and first.get("virtual")
                        or not a.no_worker and not first.get("virtual")):
                        state.failures.append(mode)
                print(mode, "FAILED" if mode in state.failures else "ok",
                      json.dumps(measured.get("failed") or measured.get("rejected") or
                                 {k:v for k,v in measured.items() if k in ("first","seek")}),
                      "range requests",len(state.requests),flush=True)
                if not finished:
                    break
    results.update(passed=not state.failures,leak=state.leak)
    if a.report:
        a.report.write_text(json.dumps(results,indent=2)+"\n")
    if state.failures:
        raise SystemExit("Check failed for " + ", ".join(state.failures))


if __name__=="__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--simulator",help="a disposable booted iOS Simulator device ID")
    p.add_argument("--simctl",default="simctl")
    p.add_argument("--chrome",default=os.environ.get("CHROME_BIN"))
    p.add_argument("--chunk",type=int,default=128)
    p.add_argument("--cases",default="included,recipient,expired,tampered,missing,ignored-range,no-cors")
    p.add_argument("--report",type=Path)
    p.add_argument("--seconds",type=int,default=24,choices=range(24,590),metavar="24..589")
    p.add_argument("--mbps",type=float,default=0,help="aggregate synthetic link rate, 0 for uncapped")
    p.add_argument("--latency-ms",type=int,default=0)
    p.add_argument("--pressure",action="store_true",help="make browser persistence unavailable")
    p.add_argument("--require-skip",action="store_true",help="require a gap of at least 25% after seeking")
    p.add_argument("--no-worker",action="store_true")
    args = p.parse_args()
    if args.mbps < 0 or args.latency_ms < 0:
        p.error("Network parameters cannot be negative.")
    launch, close = open_browser(args)
    try:
        with tempfile.TemporaryDirectory() as folder:
            run(args,Path(folder),launch)
    finally:
        close()
