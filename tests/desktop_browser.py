"""Open the shipped desktop launcher, then follow Admin > Local storage > Open Watch.

Only disposable folders, a clean browser and a generated MP4 are used. The test
also checks a restart, opt-out and recovery from an unreadable workspace.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import socket
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from byte_browser import fixture
from byte_checks import cli
from owner_browser import act, fill, get_app, owner, select, submit, until
from playwright.sync_api import expect, sync_playwright


def current(origin):
    with httpx.Client(trust_env=False, timeout=5) as c:
        csrf = c.get(origin + "/api/config").json()["csrf"]
        response = c.post(
            origin + "/api/admin",
            headers={"Origin": origin, "X-ODRM": csrf},
            json={"action": "status"},
        )
        assert response.status_code == 200
        return response.json()["profiles"]["local"]


def verify_closed(*addresses):
    for address in addresses:
        with socket.socket() as probe:
            probe.settimeout(1)
            assert probe.connect_ex(("127.0.0.1", urlsplit(address).port)) != 0


def trial(browser, root, launcher):
    workspace = root / "data with spaces"
    movie = root / "input.mp4"
    signing = workspace / "signing.key"
    objects = workspace / "objects"
    key = root / "movie.odrk"
    link = root / "watch.link"
    fixture(root, seconds=8)
    with owner(launcher, local_dir=workspace) as origin:
        profile = current(origin)
        assert profile["status"] == "verified" and profile.get("desktop")
        assert str(root) not in json.dumps(profile)
        assert not any(objects.iterdir()) and signing.stat().st_size == 32
        marker = hashlib.sha256(signing.read_bytes()).digest()
        watch, storage = (profile["fields"][k] for k in ("watch", "storage"))
        assert watch != storage
        assert all(urlsplit(u).hostname == "127.0.0.1" for u in (watch, storage))
        obj = cli(
            "encode",
            movie,
            "--captions",
            root / "cc.vtt",
            "--store",
            objects,
            "--key-out",
            key,
        )
        cli(
            "share",
            "--key",
            key,
            "--signing-key",
            signing,
            "--watch",
            watch,
            "--storage",
            storage,
            "--out",
            link,
        )
        issues = []
        ranges = []

        def restrict(route):
            address = route.request.url
            if address.startswith("blob:") or any(
                address.startswith(u + "/") for u in (origin, watch, storage)
            ):
                return route.continue_()
            issues.append("unexpected request")
            return route.abort()

        def record(response):
            if (
                response.url.startswith(storage + "/objects/")
                and response.status == 206
            ):
                ranges.append(
                    response.headers.get("access-control-allow-origin") == watch
                )

        with browser.new_context(viewport={"width": 1180, "height": 850}) as ctx:
            ctx.route("**/*", restrict)
            ctx.on("response", record)
            page = ctx.new_page()
            page.goto(origin)
            page.wait_for_selector("#verified")
            frame = get_app(page)
            select(frame, "destinations/local")
            expect(frame.locator(".editor .badge.verified")).to_be_visible()
            assert watch in frame.inner_text(".editor") and storage in frame.inner_text(
                ".editor"
            )
            for width in (320, 390, 1180):
                page.set_viewport_size({"width": width, "height": 800})
                assert frame.evaluate(
                    "document.documentElement.scrollWidth <= innerWidth"
                )
            act(frame, "recheck")
            expect(frame.locator("#notice")).to_contain_text("Range preflight passed")
            with ctx.expect_page() as popup:
                frame.get_by_role("link", name="Open Watch", exact=True).click()
            player = popup.value
            player.wait_for_selector("#link")
            assert player.url == watch + "/" and player.evaluate(
                "window.opener === null"
            )
            player.fill("#link", link.read_text().strip())
            player.click("#form button")
            player.wait_for_selector("#keyForm")
            player.set_input_files("#viewFile", str(key))
            until(player, "movie.videoWidth===1280 && movie.readyState>=2", 25)
            player.evaluate(
                "() => {movie.muted=true;movie.currentTime=3.5;return movie.play()}"
            )
            until(player, "movie.currentTime>4.1 && !movie.seeking", 15)
            assert not player.evaluate("location.hash") and ranges and all(ranges)
            player.close()
            select(frame, "setup/local")
            assert watch in frame.inner_text(".guide") and storage in frame.inner_text(
                ".guide"
            )
            assert "signing.key" in frame.inner_text(".guide")
            select(frame, "destinations/local")
            act(frame, "edit")
            # A custom profile is validated locally without connecting.
            fill(
                frame,
                {
                    "watch": "https://watch.example.org",
                    "storage": "https://objects.example.org",
                },
            )
            submit(frame)
            assert not frame.get_by_role("link", name="Open Watch", exact=True).count()
            assert "desktop" not in current(origin)
            act(frame, "clear")
            frame.click("#continue")
            expect(frame.locator(".editor .badge.verified")).to_be_visible()
            assert current(origin)["fields"] == profile["fields"]
            assert not issues
        print(
            "Admin, Open Watch, signed playback, seek and reset passed.",
            len(ranges),
            "range responses.",
            flush=True,
        )
    verify_closed(origin, watch, storage)
    with owner(launcher, local_dir=workspace) as restarted:
        assert current(restarted)["status"] == "verified"
        assert hashlib.sha256(signing.read_bytes()).digest() == marker
        restored = root / "restored.mp4"
        cli("restore", objects / (obj["id"] + ".odrb"), "--key", key, "--out", restored)
        assert movie.read_bytes() == restored.read_bytes()
    with owner(launcher, external=True) as external:
        local = current(external)
        assert "desktop" not in local and local["status"] == "configured"
    broken = root / "blocked"
    broken.write_text("preserve", encoding="utf-8")
    with owner(launcher, local_dir=broken) as unavailable:
        local = current(unavailable)
        assert (
            "desktop" not in local
            and local["status"] == "error"
            and "--local-dir" in local["note"]
        )
        assert str(root) not in local["note"] and broken.read_text() == "preserve"
        with browser.new_page() as page:
            page.goto(unavailable)
            page.wait_for_selector("#verified")
            assert page.is_visible("#openAdmin")
    print(
        "Shutdown, same signer on restart, exact restore, external mode and degraded startup passed."
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--launcher", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=os.getenv("CHROME_BIN") or shutil.which("chromium"),
            args=["--disable-background-networking", "--use-mock-keychain"],
        )
        try:
            trial(browser, Path(tmp).resolve(), args.launcher)
        finally:
            browser.close()


if __name__ == "__main__":
    main()
