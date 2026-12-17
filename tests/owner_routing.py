"""Prove that a new Setup default never implicitly retargets the queue.

Use two disposable local stores, a read-only PeerTube stand-in, a fresh browser
profile and a separate CLI process per operation. This never sends a video.
"""

from __future__ import annotations

import argparse
import http.server
import os
import secrets
import shutil
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from byte_browser import fixture
from byte_checks import cli, running
from owner_browser import (
    MockMedia,
    act,
    download,
    fill,
    get_app,
    owner,
    select,
    submit,
)
from playwright.sync_api import expect, sync_playwright


class Destination(MockMedia):
    def unexpected_write(self):
        self.server.calls.append("unexpected write")
        self.send_error(405)

    do_POST = do_PATCH = do_PUT = do_DELETE = unexpected_write


def exercise(root, launcher, browser, service, remote):
    library = root / "library"
    media = []
    for length in (1, 2, 3):
        folder = library / str(length)
        fixture(folder, seconds=length)
        media.append(folder / "input.mp4")
    settings = root / "queue.json"
    store = root / "objects-A"
    other = root / "objects-B"
    other.mkdir()
    private = root / "private"
    fields = {
        "root": str(library),
        "store": str(store),
        "inbox": str(root / "inbox"),
        "owner": str(private),
        "attempts": "4",
        "delay": "3600",
    }

    def queue(*args, **kwargs):
        # Restart the worker process and reread its actual exported file every time.
        return cli("queue", "--config", settings, *args, **kwargs)

    page = browser.new_page(accept_downloads=True)
    page.set_default_timeout(10000)
    issues = []

    def audit(route):
        url = route.request.url
        if url.startswith("blob:") or (
            url.startswith(origin + "/")
            and not url.endswith(
                ("/api/send", "/api/share", "/api/check", "/api/stream")
            )
        ):
            return route.continue_()
        issues.append("unexpected browser request")
        return route.abort()

    def enter():
        page.goto(origin)
        page.wait_for_selector("#verified")
        return get_app(page)

    page.route("**/*", audit)
    page.on("pageerror", lambda e: issues.append(e.name))
    with owner(launcher) as origin:
        port = urlsplit(origin).port
        frame = enter()
        select(frame, "integrations")
        fill(frame, fields)
        submit(frame)
        select(frame, "setup")
        expect(frame.locator("#setupKind")).to_have_value("local")
        assert download(page, frame, "export", settings)["store"] == str(store)
        before = settings.read_bytes()
        first = queue("enqueue", media[0])["job"]
        away = root / "offline"
        media[0].parent.rename(away)
        assert queue("work")["retry"] == 1
        away.rename(media[0].parent)
        pending = queue("enqueue", media[1])["job"]
        snapshot = queue("status")
        assert snapshot["inbox"] == 1
        assert snapshot["jobs"][0]["state"] == "retry"

        select(frame, "destinations")
        select(frame, "destinations/peertube")
        fill(frame, {"endpoint": remote, "channel": "7", "token": service.token})
        frame.check("#remember")
        submit(frame, secrets.token_urlsafe(25))
        act(frame, "default")
        expect(frame.locator(".editor .badge.default")).to_be_visible()
        select(frame, "setup")
        expect(frame.locator("#setupKind")).to_have_value("peertube")
        assert "--settings peertube.odrmprofile" in frame.inner_text(".guide")
        changed = root / "after" / "queue.json"
        changed.parent.mkdir()
        download(page, frame, "export", changed)
        assert before == changed.read_bytes() == settings.read_bytes()
        assert queue("status") == snapshot

    # Same port and browser, new app process. The default remains selected.
    # A locked profile may not produce a usable upload command.
    with owner(launcher, port) as restarted:
        assert restarted == origin
        frame = enter()
        select(frame, "setup")
        expect(frame.locator("#setupKind")).to_have_value("peertube")
        assert "--settings" not in frame.inner_text(".guide")
        assert queue("retry", first)["requeued"]
        snapshot = queue("status")
        assert snapshot["jobs"][0]["state"] == "pending"
        assert snapshot["inbox"] == 1
        # Simulate a broken mount and an attempted symlink redirect. Neither
        # may consume an event or produce an object in an alternate location.
        store.rename(away)
        store.touch()
        queue("work", error=True)
        store.unlink()
        store.symlink_to(other, target_is_directory=True)
        assert "physical directories" in queue("work", error=True)
        store.unlink()
        away.rename(store)
        assert queue("status") == snapshot
        assert not any(other.iterdir()) and not any(store.iterdir())
        assert queue("work")["created"] == 2
        new = queue("enqueue", media[2])["job"]
        assert queue("work")["created"] == 1
        jobs = {j["job"]: j for j in queue("status")["jobs"]}
        assert set(jobs) == {first, pending, new}
        for n, job in enumerate((first, pending, new)):
            assert jobs[job]["state"] == "completed"
            (output,) = jobs[job]["outputs"]
            result = root / f"restore-{n}.mp4"
            cli(
                "restore",
                store / (output["id"] + ".odrb"),
                "--key",
                private / output["keyFile"],
                "--out",
                result,
            )
            assert result.read_bytes() == media[n].read_bytes()
        assert settings.read_bytes() == before
        assert len(list(store.glob("*.odrb"))) == 3 and not any(other.iterdir())
        assert service.calls == ["/api/v1/users/me"] and not issues
        print("Setup default and restart passed. Three exact restores in A, zero in B.")
        print(
            "Unavailable and redirected A both rejected. One profile read, no uploads."
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--launcher", type=Path)
    args = parser.parse_args()
    if os.name != "posix":
        raise SystemExit("Requires a POSIX queue worker.")
    service = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Destination)
    service.calls = []
    service.token = secrets.token_hex(22)
    service.reject = False
    with (
        running(service) as remote,
        tempfile.TemporaryDirectory() as tmp,
        sync_playwright() as p,
    ):
        browser = p.chromium.launch(
            executable_path=os.getenv("CHROME_BIN") or shutil.which("chromium"),
            args=["--disable-background-networking", "--use-mock-keychain"],
        )
        try:
            exercise(Path(tmp).resolve(), args.launcher, browser, service, remote)
        finally:
            browser.close()


if __name__ == "__main__":
    main()
