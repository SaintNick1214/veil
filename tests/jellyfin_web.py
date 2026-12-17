"""Test the bundled Jellyfin Web client without exposing a Jellyfin port."""

from __future__ import annotations

import base64
import json
import os
import subprocess
from urllib.parse import urlsplit

from playwright.sync_api import Error, sync_playwright

PYTHON = (
    "python@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64"
)
# A tiny test-only transport to the server's private network namespace.
# No user credentials in argv. Responses are passed through unmodified.
RELAY = """
from http.client import HTTPConnection
import sys, json, base64
for line in sys.stdin.buffer:
    c = HTTPConnection('127.0.0.1', 8096, timeout=15)
    method,path,headers,body = json.loads(line)
    c.request(method,path,base64.b64decode(body) if body else None,headers)
    res = c.getresponse()
    print(json.dumps([res.status, dict(res.getheaders()), base64.b64encode(res.read()).decode()]),flush=True)
    c.close()
"""


def verify_web(api, root, link, watch, storage):
    site = "http://odrm-test.localhost:8096"
    transport = [
        "docker",
        "run",
        "--rm",
        "--network",
        "container:" + api.name,
        "--read-only",
        "--cap-drop",
        "ALL",
        "-i",
        PYTHON,
        "python",
        "-B",
        "-c",
        RELAY,
    ]
    with subprocess.Popen(
        transport, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
    ) as pipe:

        def bridge(route):
            req = route.request
            url = urlsplit(req.url)
            if (url.scheme + "://" + url.netloc) in (watch, storage):
                return route.continue_()
            if not req.url.startswith(site + "/"):
                return route.abort()
            path = url.path + ("?" + url.query if url.query else "")
            headers = {
                k: v
                for k, v in req.headers.items()
                if k not in ("host", "accept-encoding", "content-length", "connection")
            }
            body = base64.b64encode(req.post_data_buffer or b"").decode()
            pipe.stdin.write(json.dumps([req.method, path, headers, body]) + "\n")
            pipe.stdin.flush()
            status, resp, data = json.loads(pipe.stdout.readline())
            allow = (
                "cache-control",
                "content-type",
                "location",
                "etag",
                "last-modified",
                "content-range",
            )
            route.fulfill(
                status=status,
                headers={k: v for k, v in resp.items() if k.lower() in allow},
                body=base64.b64decode(data),
            )

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(
                executable_path=os.environ.get("CHROME_BIN")
            )
            context = browser.new_context()
            context.route("**/*", bridge)
            # Only HTTP is relayed. Keep intercepted sockets idle. Closing each
            # connection during the callback can trigger a rapid reconnect loop
            # that prevents the details page from responding on Linux.
            context.route_web_socket("**/*", lambda ws: ws.on_message(lambda _: None))
            page = context.new_page()
            page.set_default_timeout(15000)
            stage = "login"
            try:
                page.goto(site + "/web/index.html", wait_until="domcontentloaded")
                page.locator('input[type="text"]:visible').first.fill("local-test")
                stage = "password"
                page.locator('input[type="password"]:visible').first.fill(api.password)
                page.locator('input[type="password"]:visible').first.press("Enter")
                stage = "details"
                page.get_by_text("Example", exact=True).first.click()
                stage = "external link"
                anchor = page.get_by_role("link", name="Open in Watch")
                assert anchor.get_attribute("href") == link
                stage = "watch"
                with context.expect_page() as event:
                    anchor.click()
                stage = "key entry"
                recipient = event.value
                recipient.locator("#viewKey").wait_for(state="visible")
                recipient.set_input_files("#viewFile", str(root / "owner/item.odrk"))
                stage = "first frame"
                recipient.locator("#movie").wait_for(state="visible")
                assert recipient.evaluate(
                    "!location.hash && movie.videoWidth===1280 && movie.textTracks.length===1"
                )
                stage = "playback"
                assert recipient.locator("#movie").evaluate("""async el=>{
                        el.muted=true
                        await el.play()
                        return new Promise(resolve=>{
                            const done=()=>{ if(el.currentTime>.25) resolve(true) }
                            el.addEventListener('timeupdate',done)
                            setTimeout(()=>resolve(false),6000)
                            done()
                        })
                    }""")
                stage = "caption and seek"
                assert recipient.locator("#movie").evaluate("""async el=>{
                        el.textTracks[0].mode='showing'
                        el.currentTime=4
                        return new Promise(resolve=>{
                            const ready=()=>{
                                if(!el.seeking && el.currentTime>4.25 &&
                                   el.textTracks[0].activeCues?.[0]?.text==='First caption' &&
                                   el.webkitAudioDecodedByteCount>0) resolve(true)
                            }
                            el.addEventListener('timeupdate',ready)
                            setTimeout(()=>resolve(false),6000)
                            ready()
                        })
                    }""")
                print(
                    "Jellyfin Web sign-in, title, external link, Watch key import, audio, caption and seek passed.",
                    flush=True,
                )
            except (Error, AssertionError):
                # Browser diagnostics can contain grants. Only identify the failed step.
                raise RuntimeError("Jellyfin Web check failed at " + stage) from None
            finally:
                browser.close()
