"""Exercise a real, offline Jellyfin API and follow its Watch handoff in a clean browser."""

from __future__ import annotations

import argparse
import base64
import contextlib
import hashlib
import json
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import urlsplit

from byte_browser import fixture
from byte_checks import ROOT, cli, running
from playwright.sync_api import sync_playwright

from odrm.format import key_text, read_key
from odrm.http import Server

IMAGE = "jellyfin/jellyfin@sha256:6d819e9ab067efcf712993b23455cc100ee5585919bb297ea5a109ac00cb626e"
SERVERS = {
    "10.11.5": IMAGE,
    "12.4": "jellyfin/jellyfin@sha256:fea863d0cd9ec445985d9c75fc6ed64e38a1d2766cf0c250a33d553f4fc1b771",
}
DLL = "Jellyfin.Plugin.OdrmWatch.dll"


def docker(*args, **kwargs):
    return subprocess.run(["docker", *args], check=True, **kwargs)


@contextlib.contextmanager
def jellyfin(root, watch, storage, image):
    plugin = root / "config" / "plugins" / "OdrmWatch_0.1.1.0"
    plugin.mkdir(parents=True)
    (root / "cache").mkdir()
    shutil.copy(ROOT / "build/jellyfin" / DLL, plugin / DLL)
    name = "odrm-jellyfin-qa-" + secrets.token_hex(5)
    options = [
        "--name",
        name,
        "--network",
        "none",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        "--user",
        f"{os.getuid()}:{os.getgid()}",
        "-e",
        "ODRM_MAP_DIR=/maps",
        "-e",
        "ODRM_WATCH_ORIGIN=" + watch,
        "-e",
        "ODRM_STORAGE_ORIGIN=" + storage,
    ]
    for sub in ("config", "cache", "maps", "media"):
        options.extend(
            [
                "--mount",
                f"type=bind,src={root / sub},dst=/{sub}"
                + (",readonly" if sub in ("maps", "media") else ""),
            ]
        )
    docker("run", "--rm", "-d", *options, image, stdout=subprocess.DEVNULL)
    try:
        yield Api(name)
    finally:
        docker("stop", "-t", "3", name, stdout=subprocess.DEVNULL)


class Api:
    """Use curl on the container's private loopback. No account details in argv or logs."""

    def __init__(self, name):
        self.name = name
        self.auth = 'MediaBrowser Client="Local integration test", Device="Synthetic", DeviceId="odrmqa", Version="0.1.0"'

    def call(self, path, body=None, starting=False):
        config = ["header = " + json.dumps("Authorization: " + self.auth)]
        if body is not None:
            config += [
                'header = "Content-Type: application/json"',
                "data = " + json.dumps(json.dumps(body)),
            ]
        try:
            response = docker(
                "exec",
                "-i",
                self.name,
                "curl",
                "-s",
                "--max-time",
                "10",
                "--config",
                "-",
                "--write-out",
                r"\n%{http_code}",
                "http://127.0.0.1:8096" + path,
                input="\n".join(config) + "\n",
                capture_output=True,
                text=True,
            )
        except subprocess.CalledProcessError:
            if starting:
                return None
            raise RuntimeError("Jellyfin API unavailable") from None
        payload, status = response.stdout.rsplit("\n", 1)
        if starting and status != "200":
            return None
        if status not in ("200", "204"):
            raise RuntimeError(f"Jellyfin {path.split('?')[0]} returned HTTP {status}")
        return json.loads(payload) if payload else None

    def initialize(self):
        for _ in range(100):
            if self.call("/Startup/Configuration", starting=True):
                break
            time.sleep(0.35)
        else:
            raise RuntimeError("Disposable server startup timed out")
        self.call(
            "/Startup/Configuration",
            {
                "UICulture": "en-US",
                "MetadataCountryCode": "US",
                "PreferredMetadataLanguage": "en",
                "MetadataDecoderFallback": "utf-8",
            },
        )
        password = self.password = secrets.token_urlsafe(32)
        self.call("/Startup/User")
        self.call("/Startup/User", {"Name": "local-test", "Password": password})
        self.call(
            "/Startup/RemoteAccess",
            {"EnableRemoteAccess": False, "EnableAutomaticPortMapping": False},
        )
        self.call("/Startup/Complete", {})
        session = self.call(
            "/Users/AuthenticateByName", {"Username": "local-test", "Pw": password}
        )
        self.auth += ', Token="' + session["AccessToken"] + '"'
        self.user = session["User"]["Id"]
        plugins = self.call("/Plugins")
        assert any(
            p["Name"] == "VEIL Watch" and p["Status"] == "Active" for p in plugins
        ), "Watch plugin not active"
        self.call(
            "/Library/VirtualFolders?name=Synthetic&collectionType=movies&paths=%2Fmedia&refreshLibrary=true",
            {
                "LibraryOptions": {
                    "EnableRealtimeMonitor": False,
                    "EnableInternetProviders": False,
                    "TypeOptions": [
                        {"Type": "Movie", "MetadataFetchers": [], "ImageFetchers": []}
                    ],
                }
            },
        )
        for _ in range(100):
            if len(self.links()) == 2:
                return
            time.sleep(0.25)
        raise RuntimeError("Synthetic movies absent after scan")

    def links(self):
        result = self.call(
            "/Items?UserId="
            + self.user
            + "&Recursive=true&IncludeItemTypes=Movie&Fields=Path,ExternalUrls"
        )
        return {
            row["Path"]: [
                e["Url"]
                for e in row.get("ExternalUrls", [])
                if e["Name"] == "Open in Watch"
            ]
            for row in result["Items"]
        }


def companion_page(page, path, http_companion=False):
    """Load the generated HTML alone. Some managed browsers disallow file: URLs."""
    if http_companion:
        url = "http://companion.localhost/example.html"
        page.route(
            url,
            lambda route: route.fulfill(
                body=path.read_bytes(),
                content_type="text/html; charset=utf-8",
                headers={"Cache-Control": "no-store"},
            ),
        )
        page.goto(url)
    else:
        page.goto(path.as_uri())
    page.get_by_role("link", name="Open in Watch").click()


def until(page, predicate):
    # Playwright's wait_for_function string evaluation conflicts with Watch CSP.
    for _ in range(200):
        if page.evaluate(predicate):
            return
        page.wait_for_timeout(60)
    raise AssertionError("Expected recipient playback state was not reached.")


def verify_browser(root, url, watch, storage, http_companion=False):
    assert url.startswith(watch + "/#odrm=")
    fragment = url.split("#odrm=")[1]
    body = json.loads(base64.urlsafe_b64decode(fragment + "==="))
    assert set(body) == {"v", "id", "url"} and body["v"] == 2
    assert body["url"].startswith(storage + "/objects/") and "sig=" in body["url"]
    assert all(b"ODRK2." not in item.read_bytes() for item in (root / "maps").iterdir())
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("CHROME_BIN"))
        for companion in (False, True):
            page = browser.new_page()
            if companion:
                companion_page(page, root / "hand-off.html", http_companion)
            else:
                # Real ExternalUrls result. Avoid printing bearer fragments in navigation diagnostics.
                page.evaluate("(link)=>{location.assign(link)}", url)
            page.locator("#viewKey").wait_for(state="visible", timeout=10000)
            assert not urlsplit(page.url).fragment
            key = root / "owner/item.odrk"
            if companion:
                ident, _ = read_key(key)
                wrong = key_text(ident, secrets.token_bytes(32)).encode()
                page.set_input_files(
                    "#viewFile",
                    {"name": "wrong.odrk", "mimeType": "text/plain", "buffer": wrong},
                )
                until(
                    page,
                    "document.querySelector('#status').textContent.length>0"
                    " && !document.querySelector('#unlock').hidden",
                )
                assert page.locator("#movie").is_hidden()
            page.set_input_files("#viewFile", str(key))
            page.locator("#movie").wait_for(state="visible", timeout=15000)
            assert page.evaluate(
                "movie.videoWidth===1280 && movie.textTracks.length===1"
            )
            page.evaluate(
                "async()=>{movie.muted=true;movie.textTracks[0].mode='showing';await movie.play()}"
            )
            until(
                page,
                "movie.currentTime>.25 && movie.textTracks[0].activeCues?.[0]?.text==='First caption'",
            )
            page.evaluate("movie.currentTime=4")
            until(
                page, "!movie.seeking && movie.currentTime>=4.25 && movie.readyState>=2"
            )
            assert page.evaluate("movie.webkitAudioDecodedByteCount>0")
            page.close()
        browser.close()
    print(
        "Separate-key playback and seek passed. Companion rejected a wrong key.",
        flush=True,
    )


def exercise(root, server_version="10.11.5", http_companion=False):
    fixture(root / "media", seconds=6)
    source = root / "media" / "Example (2025).mp4"
    unmapped = root / "media" / "Unmapped (2024).mp4"
    (root / "media/input.mp4").rename(source)
    os.link(source, unmapped)
    key, signer, store = (
        root / "owner/item.odrk",
        root / "owner/http.key",
        root / "objects",
    )
    cli(
        "encode",
        source,
        "--key-out",
        key,
        "--store",
        store,
        "--captions",
        root / "media/cc.vtt",
    )
    (obj,) = store.glob("*.odrb")
    restored = root / "owner/restored.mp4"
    cli("restore", obj, "--key", key, "--out", restored)
    assert restored.read_bytes() == source.read_bytes()
    cli("init-signer", "--out", signer)
    player = Server(
        ("127.0.0.1", 0), store, signer.read_bytes(), "http://127.0.0.1", root / "watch"
    )
    watch = "http://127.0.0.1:" + str(player.server_port)
    player.watch = watch  # Match the actual origin for same-origin module and font requests.
    origin = Server(("127.0.0.1", 0), store, signer.read_bytes(), watch)
    storage = "http://127.0.0.1:" + str(origin.server_port)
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
    path = "/media/" + source.name

    def publish(*additional, error=False):
        return cli(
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
            "--maps",
            root / "maps",
            "--as-path",
            path,
            *additional,
            error=error,
        )

    assert "dedicated" in publish("--maps", root / "owner", error=True)
    assert "POSIX" in publish("--as-path", "/media/../bad", error=True)
    record = publish("--companion", root / "hand-off.html")
    mapping = root / "maps" / record["map"]
    assert mapping.stat().st_mode & 0o077 == 0
    assert (
        b"Example" not in mapping.read_bytes()
        and b"Example" not in (root / "hand-off.html").read_bytes()
    )
    assert "exists" in publish(error=True)
    with (
        running(player),
        running(origin),
        jellyfin(root, watch, storage, SERVERS[server_version]) as api,
    ):
        api.initialize()
        expected = {"10.11.5": "10.11.5", "12.4": "12.4.0"}[server_version]
        assert api.call("/System/Info/Public")["Version"] == expected
        print("Jellyfin", expected, "initialized", flush=True)
        links = api.links()
        assert links["/media/" + unmapped.name] == []
        (link,) = links[path]
        verify_browser(root, link, watch, storage, http_companion)
        from jellyfin_web import verify_web

        verify_web(api, root, link, watch, storage)
        print(
            "Jellyfin API returned the separate-key link only for the mapped item. Watch and companion played.",
            flush=True,
        )
        saved = mapping.read_bytes()
        withdrawn = root / "withdrawn.json"
        mapping.rename(withdrawn)
        assert api.links()[path] == []
        withdrawn.rename(mapping)
        assert api.links()[path] == [link]
        mapping.write_bytes(b"{}")
        assert api.links()[path] == []
        mapping.write_bytes(saved)
        publish("--refresh", "--ttl", "1")
        time.sleep(1.15)
        assert api.links()[path] == []
        publish("--refresh")
        assert len(api.links()[path]) == 1
        # Size and mtime are intentionally a fast filter, not a digest. Exercise
        # the operator's safe upgrade sequence with an equal-size replacement.
        stamp = source.stat()
        alternate = root / "alternate.mp4"
        original = source.read_bytes()
        alternate.write_bytes(original[:-1] + bytes([original[-1] ^ 1]))
        os.utime(alternate, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
        alternate.replace(source)
        assert source.stat().st_size == stamp.st_size
        assert source.stat().st_mtime_ns // 1_000_000 == stamp.st_mtime_ns // 1_000_000
        assert "original" in publish("--refresh", error=True)
        for _ in range(50):
            observed = docker(
                "exec", api.name, "sha256sum", path, capture_output=True, text=True
            ).stdout.split()[0]
            if observed == hashlib.sha256(source.read_bytes()).hexdigest():
                break
            time.sleep(0.1)
        else:
            raise AssertionError("The server did not see the replacement bytes.")
        retained = bool(api.links()[path])
        mapping.rename(withdrawn)
        assert api.links()[path] == []
        assert unmapped.read_bytes() == original
        withdrawn.rename(mapping)
        print(
            "Equal size and time retained the old link:",
            retained,
            "Owner hash rejected refresh and withdrawal hid it.",
            flush=True,
        )
        replacement = root / "new.mp4"
        replacement.write_bytes(original + b"!")
        replacement.replace(source)
        # Docker Desktop may observe an atomic host rename after the host returns.
        # Demand an immediate rejection once the server namespace sees the new bytes.
        started = time.monotonic()
        stale = 0
        for _ in range(50):
            size = int(
                docker(
                    "exec",
                    api.name,
                    "stat",
                    "-c",
                    "%s",
                    path,
                    capture_output=True,
                    text=True,
                ).stdout
            )
            if size == source.stat().st_size:
                break
            stale += 1
            time.sleep(0.1)
        else:
            raise AssertionError(
                "Changed media did not propagate to the read-only test mount"
            )
        print(
            "Server media stat after replacement",
            stale,
            "stale probes,",
            round(1000 * (time.monotonic() - started)),
            "ms including docker exec",
        )
        assert api.links()[path] == []
        assert "original" in publish("--refresh", error=True)
        assert unmapped.stat().st_size + 1 == source.stat().st_size
        print(
            "Malformed, expired and replaced entries hidden. Renewal and original hash checks passed."
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server-version", choices=SERVERS, default="10.11.5")
    parser.add_argument(
        "--http-companion",
        action="store_true",
        help="Serve the generated HTML through a single in-memory browser route instead of file:.",
    )
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as t:
        exercise(Path(t).resolve(), args.server_version, args.http_companion)
