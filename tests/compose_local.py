"""Compose quickstart with synthetic data and unique ports. No production volumes."""

from __future__ import annotations

import os
import secrets
import socket
import subprocess
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import httpx
from byte_browser import fixture
from byte_checks import ROOT, running
from playwright.sync_api import sync_playwright


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return str(s.getsockname()[1])


def ios_capture(link: Path, destination: Path):
    """Open the stock nginx site. No probe, playback key or grant in command arguments."""
    simctl = os.environ["ODRM_SIMCTL"]
    device = os.environ["ODRM_SIMULATOR"]
    if destination.exists() or destination.is_symlink():
        raise RuntimeError("Use a new synthetic screenshot path.")
    nonce = "/" + secrets.token_hex(24)
    redirected = threading.Event()

    class Once(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_GET(self):
            if self.path != nonce or redirected.is_set():
                return self.send_error(404)
            self.send_response(302)
            self.send_header("Location", link.read_text().strip())
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Length", "0")
            self.end_headers()
            redirected.set()

    with running(HTTPServer(("127.0.0.1", 0), Once)) as launch:
        subprocess.run(
            [simctl, "openurl", device, launch + nonce], check=True, timeout=30
        )
        assert redirected.wait(25)
        # Give the stock app time to decode before manual visual inspection.
        time.sleep(5)
        subprocess.run(
            [simctl, "io", device, "screenshot", destination],
            check=True,
            timeout=30,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        print("Captured unmodified Safari screen for manual verification.")


def exercise(home):
    for directory in ("owner", "input", "objects", "signing"):
        (home / directory).mkdir(mode=0o700)
    capture = os.environ.get("ODRM_QA_SCREENSHOT")
    fixture(home / "input", seconds=24 if capture else 5)
    site_port, store_port = free_port(), free_port()
    assert site_port != store_port
    watch = "http://127.0.0.1:" + site_port
    store = "http://127.0.0.1:" + store_port
    env = dict(
        os.environ,
        ODRM_HOME=str(home),
        ODRM_UID=str(os.getuid()),
        ODRM_GID=str(os.getgid()),
        WATCH_ORIGIN=watch,
        STORE_ORIGIN=store,
        WATCH_PORT=site_port,
        STORE_PORT=store_port,
    )
    name = "odrm-check-" + secrets.token_hex(4)

    def compose(*args, check=True):
        subprocess.run(
            [
                "docker",
                "compose",
                "-p",
                name,
                "-f",
                str(ROOT / "compose.yaml"),
                "--profile",
                "tools",
                *args,
            ],
            check=check,
            env=env,
            cwd=ROOT,
        )

    try:
        compose("build")
        compose("run", "--rm", "signer")

        def encode(*args):
            compose("run", "--rm", "encoder", *args)

        encode(
            "encode",
            "/input/input.mp4",
            "--store",
            "/objects",
            "--key-out",
            "/owner/key.odrk",
            "--captions",
            "/input/cc.vtt",
        )
        (obj,) = (home / "objects").glob("*.odrb")
        encode(
            "restore",
            "/objects/" + obj.name,
            "--key",
            "/owner/key.odrk",
            "--out",
            "/owner/restored.mp4",
        )
        assert (home / "owner" / "restored.mp4").read_bytes() == (
            home / "input" / "input.mp4"
        ).read_bytes()
        encode(
            "share",
            "--key",
            "/owner/key.odrk",
            "--signing-key",
            "/signing/read.key",
            "--watch",
            watch,
            "--storage",
            store,
            "--out",
            "/owner/demo.link",
        )
        compose("up", "-d", "--no-build", "watch", "store")
        with httpx.Client(trust_env=False, timeout=3) as http:
            for _ in range(80):
                try:
                    page = http.get(watch)
                    if (
                        page.status_code == 200
                        and http.get(store + "/").status_code == 404
                    ):
                        break
                except httpx.HTTPError:
                    pass
                time.sleep(0.25)
            else:
                raise AssertionError("Containers did not become ready")
            assert "frame-ancestors" in page.headers["content-security-policy"]
            for resource in (
                "/api/config",
                "/owner/demo.link",
                "/signing/read.key",
                "/objects/" + obj.name,
            ):
                assert http.get(watch + resource).status_code == 404
                assert http.get(store + resource).status_code in (403, 404)
            assert (
                http.get(watch + "/playback-worker.js")
                .headers["content-type"]
                .startswith("text/javascript")
            )
        if capture:
            encode(
                "share",
                "--key",
                "/owner/key.odrk",
                "--signing-key",
                "/signing/read.key",
                "--watch",
                watch,
                "--storage",
                store,
                "--out",
                "/owner/mobile.link",
                "--include-key",
                "--ttl",
                "120",
            )
            ios_capture(home / "owner" / "mobile.link", Path(capture))
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.environ.get("CHROME_BIN"))
            page = browser.new_page()
            page.goto(watch)
            page.fill("#link", (home / "owner" / "demo.link").read_text().strip())
            page.click("#form button")
            page.locator("#viewKey").wait_for(state="visible")
            page.set_input_files("#viewFile", str(home / "owner" / "key.odrk"))
            page.locator("#movie").wait_for(state="visible", timeout=18000)
            assert page.evaluate(
                "movie.videoWidth===1280 && movie.currentSrc.includes('_odrm_media')"
            )
            assert page.evaluate("movie.textTracks.length===1 && !location.hash")
            browser.close()
        print(
            "Compose separate-key playback, encrypted captions and independent restore passed."
        )
    finally:
        compose("down", "--volumes", "--rmi", "local", check=False)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as t:
        exercise(Path(t))
