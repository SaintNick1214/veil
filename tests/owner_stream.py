"""Share the existing Stream connection with Admin. All Cloudflare calls are fake."""

from __future__ import annotations

import json
import os
import secrets
import shutil
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import patch

import uvicorn
from owner_browser import act, download, fill, get_app, select, submit
from playwright.sync_api import expect, sync_playwright
from stream_connection import (
    FakeStream,
    account,
    allowed,
    invalid,
    origin,
    server,
    sock,
    stream,
)

from odrm import profiles, s3


def exercise(page, root, fake):
    password = secrets.token_urlsafe(25)
    issues = []

    def requests(route):
        req = route.request
        if req.url.startswith("blob:"):
            return route.continue_()
        if not req.url.startswith(origin + "/") or req.url.endswith(
            ("/api/send", "/api/share", "/api/check", "/api/stream")
        ):
            issues.append("unexpected request")
            return route.abort()
        if password.encode() in (req.post_data_buffer or b""):
            issues.append("passphrase sent")
        return route.continue_()

    page.route("**/*", requests)
    page.on("pageerror", lambda e: issues.append(e.name))
    page.set_default_timeout(10000)
    page.goto(origin)
    page.wait_for_selector("#verified")
    frame = get_app(page)
    select(frame, "destinations/stream")
    fill(frame, {"account": account, "token": invalid})
    act(frame, "test")
    expect(frame.locator("#formNote")).to_contain_text("Cloudflare declined")
    assert not stream.enabled()
    fill(frame, {"token": allowed})
    frame.check("#remember")
    submit(frame, password)
    assert fake.verified == 2 and stream.enabled()
    assert allowed not in frame.inner_text("body")
    saved = root / "stream-connection.odrmstream"
    download(page, frame, "download", saved)
    with patch.object(profiles.getpass, "getpass", return_value=password):
        cfg = s3.settings(saved)
        assert (
            cfg["provider"] == "cloudflare"
            and cfg["account"] == account
            and cfg["token"] == allowed
        )
    frame.click("#back")
    expect(page.locator("#binding")).to_have_text("Stream configured")
    page.click("#openSettings")
    page.wait_for_selector("#tokenUnlock:enabled")
    page.click("#resetConnection")
    page.wait_for_selector("#tokenUnlock:enabled")
    expect(page.locator("#binding")).to_have_text("Local mode")
    page.fill("#tokenUnlock", password)
    page.click("#saveConnection")
    expect(page.locator("#binding")).to_have_text("Stream configured")
    page.click("#preferences .close:enabled")
    assert fake.verified == 3
    frame = get_app(page)
    select(frame, "destinations/stream")
    act(frame, "clear")
    frame.click("#continue")
    expect(frame.locator(".editor .badge.locked")).to_be_visible()
    act(frame, "unlock")
    frame.fill("#answer [name=password]", password)
    frame.click("#continue")
    expect(frame.locator(".editor .badge.verified")).to_be_visible()
    assert fake.verified == 4 and fake.issued == fake.attempts == fake.sent == 0
    browser_state = page.evaluate("JSON.stringify(localStorage)")
    for secret in (allowed, account, password):
        assert secret not in browser_state and secret not in saved.read_text()
    assert json.loads(saved.read_text()) == json.loads(
        page.evaluate("localStorage.getItem('odrm-stream-connection-1')")
    )
    assert not issues
    print(
        "Admin and Settings shared one encrypted Stream backup. Four verification reads, zero reservations."
    )


def main():
    fake = FakeStream()
    with (
        patch.object(stream, "httpx", fake),
        tempfile.TemporaryDirectory() as tmp,
        sync_playwright() as p,
    ):
        uv = uvicorn.Server(
            uvicorn.Config(
                server.app, log_level="critical", access_log=False, proxy_headers=False
            )
        )
        thread = threading.Thread(
            target=uv.run, kwargs={"sockets": [sock]}, daemon=True
        )
        thread.start()
        try:
            for _ in range(180):
                if uv.started:
                    break
                time.sleep(0.05)
            else:
                raise TimeoutError("mock Stream app startup")
            browser = p.chromium.launch(
                executable_path=os.getenv("CHROME_BIN") or shutil.which("chromium"),
                args=["--use-mock-keychain"],
            )
            try:
                exercise(browser.new_page(), Path(tmp), fake)
            finally:
                browser.close()
        finally:
            uv.should_exit = True
            thread.join(5)


if __name__ == "__main__":
    main()
