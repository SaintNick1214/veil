"""Offline smoke check for an unpacked VEIL desktop release.

Uses only the Python standard library. The package runs on a fresh loopback
port with its own temporary directory, no account and no browser. The
transport vectors are synthetic. Browser key and AEAD tests run separately.
"""

from __future__ import annotations

import argparse
import base64
import contextlib
import hashlib
import hmac
import io
import json
import os
import queue
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import zipfile
from http.client import HTTPConnection
from pathlib import Path
from urllib.parse import urlsplit


def runtime(folder):
    if os.name == "nt":
        # Invoke the executable and flags from Start VEIL.cmd directly so
        # the test owns one process and never hits the interactive pause.
        cmd = [folder / "runtime/python.exe", "-I", "-B", folder / "app/portable.py"]
        ff = folder / "app/tools/ffmpeg.exe"
    else:

        def launcher(name):
            return folder / (
                f"Start {name}.command" if sys.platform == "darwin" else name
            )

        current = launcher("VEIL")
        cmd = [current if current.is_file() else launcher("O-DRM")]
        ff = folder / "_internal/tools/ffmpeg"
    assert cmd[0].is_file() and ff.is_file()
    return cmd, ff


def isolated(tmp):
    env = {
        k: os.environ[k]
        for k in ("SystemRoot", "WINDIR", "COMSPEC", "LANG")
        if k in os.environ
    }
    if os.name == "nt":
        base = Path(env["SystemRoot"])
        env["PATH"] = os.pathsep.join(map(str, [base / "System32", base]))
    else:
        env["PATH"] = os.defpath
    for key in (
        "TMP",
        "TEMP",
        "TMPDIR",
        "HOME",
        "USERPROFILE",
        "APPDATA",
        "LOCALAPPDATA",
    ):
        env[key] = str(tmp)
    return env


class Session:
    def __init__(self, port):
        self.port = port
        self.origin = f"http://127.0.0.1:{port}"
        self.csrf = ""

    def request(self, path, body=None, headers=None, expect=200):
        with contextlib.closing(
            HTTPConnection("127.0.0.1", self.port, timeout=45)
        ) as con:
            common = {"Origin": self.origin, "X-ODRM": self.csrf}
            con.request(
                "GET" if body is None else "POST",
                path,
                body,
                {**common, **(headers or {})},
            )
            r = con.getresponse()
            assert r.status == expect, f"unexpected status {r.status}"
            return r.read()


def playback(profile, env, brand):
    assert profile["status"] == "verified" and profile["desktop"]["folder"]
    watch, store = (profile["fields"][k] for k in ("watch", "storage"))
    for url in (watch, store):
        parsed = urlsplit(url)
        assert parsed.hostname == "127.0.0.1" and parsed.scheme == "http"
        assert url == f"http://127.0.0.1:{parsed.port}"
    assert watch != store

    def get(url, path, code=200, headers=None):
        with contextlib.closing(
            HTTPConnection("127.0.0.1", urlsplit(url).port, timeout=5)
        ) as conn:
            conn.request("GET", path, headers=headers or {})
            reply = conn.getresponse()
            assert reply.status == code, f"unexpected playback status {reply.status}"
            return reply.read(), reply.headers

    assert brand in get(watch, "/")[0]
    if brand == b"VEIL":
        assert b"<svg" in get(watch, "/veil.svg")[0]
    assert store.encode() in get(watch, "/stores.js")[0]
    for url in (watch, store):
        get(url, "/admin", 404)
        get(url, "/api/admin", 404)
        get(url, "/signing.key", 404)
        get(url, "/", 403, {"Host": "invalid.example"})
    # The harness supplies a blank private home. Only use this new test signer.
    root = Path(env["HOME"]).resolve()
    keys = list(root.rglob("signing.key"))
    assert len(keys) == 1 and keys[0].resolve().is_relative_to(root)
    signing = keys[0].read_bytes()
    assert len(signing) == 32
    ident = os.urandom(16).hex()
    path = keys[0].parent / "objects" / (ident + ".odrb")
    assert path.parent.resolve().is_relative_to(root)
    with path.open("xb") as out:
        out.write(b"synthetic test")
    try:
        suffix = "/objects/" + path.name
        expires = int(time.time()) + 60
        digest = hmac.digest(
            signing, f"ODRB2 read\n{ident}\n{expires}".encode(), "sha256"
        )
        sig = base64.urlsafe_b64encode(digest).decode().rstrip("=")
        granted = suffix + f"?exp={expires}&sig={sig}"
        get(store, suffix, 403)
        get(watch, granted, 404)
        body, headers = get(
            store, granted, 206, {"Origin": watch, "Range": "bytes=0-3"}
        )
        assert body == b"synt" and headers["Access-Control-Allow-Origin"] == watch
        assert headers["Content-Range"] == "bytes 0-3/14"
        get(store, granted, 403, {"Origin": "https://elsewhere.example"})
    finally:
        path.unlink()
    print(
        "Auto-started Watch and signed store passed. Private signer, 206, CORS and access isolation.",
        flush=True,
    )
    return (urlsplit(watch).port, urlsplit(store).port)


@contextlib.contextmanager
def start(folder, cmd, env, require_playback=False):
    ports = ()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        api = Session(sock.getsockname()[1])
    with subprocess.Popen(
        [*cmd, "--port", str(api.port), "--no-browser"],
        env=env,
        cwd=folder,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    ) as proc:
        try:
            ready = queue.Queue()

            def read():
                for line in proc.stdout:
                    for name in ("VEIL", "O-DRM"):
                        if (
                            line.strip()
                            == (name + " is ready at " + api.origin + "/").encode()
                        ):
                            ready.put(name.encode())
                ready.put(None)

            threading.Thread(target=read, daemon=True).start()
            brand = ready.get(timeout=75)
            assert brand and proc.poll() is None
            config = json.loads(api.request("/api/config"))
            assert (
                config["gridAvailable"]
                and not config["hosted"]
                and not config["enabled"]
            )
            api.csrf = config["csrf"]
            assert api.csrf and brand in api.request("/")
            assert api.request("/meter.wasm").startswith(b"\0asm")
            if brand == b"VEIL":
                assert b"<svg" in api.request("/veil.svg")
            if require_playback:
                assert config.get("admin")
            # Retain compatibility with the older published desktop packages.
            if config.get("admin"):
                assert b"Admin" in api.request("/admin")
                for asset in ("admin.css", "admin.js", "icons.svg"):
                    assert api.request("/admin/" + asset)
                headers = {"Content-Type": "application/json"}
                status = json.loads(
                    api.request("/api/admin", b'{"action":"status"}', headers)
                )
                assert status["profiles"]["stream"]["status"] == "none"
                if require_playback:
                    ports = playback(status["profiles"]["local"], env, brand)
                data = json.dumps(
                    {
                        "action": "test",
                        "kind": "sonarr",
                        "revision": status["revision"],
                        "fields": {"root": "/library", "labels": "demo"},
                    }
                ).encode()
                assert (
                    json.loads(api.request("/api/admin", data, headers))["status"]
                    == "rule"
                )
                print("Packaged admin and scoped import rule passed.", flush=True)
            api.request("/api/prepare", b"", {"X-ODRM": ""}, 403)
            print(
                "Loopback, disconnected settings, Grid, WebAssembly and session checks passed.",
                flush=True,
            )
            yield api
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
            for port in ports:
                with socket.socket() as probe:
                    probe.settimeout(0.5)
                    assert probe.connect_ex(("127.0.0.1", port)) != 0


def preview(api, tmp, ff, env):
    src = tmp / "generated.mkv"
    cue = tmp / "one.srt"
    cue.write_text("1\n00:00:00,000 --> 00:00:01,500\nLOCAL ONE\n\n", encoding="utf-8")
    subprocess.run(
        [
            ff,
            "-v",
            "error",
            "-nostdin",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=640x360:rate=24:duration=2",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=2",
            "-i",
            cue,
            "-map",
            "0:v",
            "-map",
            "1:a",
            "-map",
            "2:s",
            "-c:v",
            "libx264",
            "-threads",
            "2",
            "-preset",
            "veryfast",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-c:s",
            "srt",
            src,
        ],
        cwd=tmp,
        env=env,
        timeout=50,
        check=True,
        capture_output=True,
    )
    data = src.read_bytes()
    for force in (False, True):
        options = {"action": "playback", "size": len(data), "force": force}
        view = json.loads(
            api.request("/api/media", data, {"X-Media": json.dumps(options)})
        )
        assert view["copied"] is not force and view["tracks"] == 1
        assert (view["width"], view["height"]) == (640, 360)
        route = "/api/playback/" + view["id"] + "/"
        header = api.request(
            route + "play.mp4", headers={"Range": "bytes=0-15"}, expect=206
        )
        assert len(header) == 16 and header[4:8] == b"ftyp"
        captions = api.request(route + "0.vtt")
        assert captions.startswith(b"WEBVTT") and captions.count(b"LOCAL ONE") == 1
        assert json.loads(api.request(route + "close", b""))["ok"]
        api.request(route + "play.mp4", expect=404)
    print(
        "MKV copy and forced transcode, captions, seeking and preview release passed.",
        flush=True,
    )


def carrier(api, encoder, width, base, *, slow=False):
    count = 8 if slow else 2
    payload = hashlib.shake_256(b"Portable transport fixture").digest(
        24 * count * (width + base)
    )
    header = struct.pack(">4sHHH", b"ODC5" if base else b"ODC4", count, width, base)
    job = json.loads(
        api.request("/api/prepare", header + payload, {"X-Encoder": encoder})
    )
    auth = {"X-Test": job["id"]}
    end = time.monotonic() + 120
    while job["phase"] == "working" and time.monotonic() < end:
        time.sleep(0.2)
        job = json.loads(api.request("/api/status", b"", auth))
    assert (
        job["phase"] == "ready" and job["height"] == 1080 and job["encoder"] == encoder
    )
    assert not job["attempted"] and not job["reserved"]
    assert api.request("/api/data", b"", auth) == payload
    assert api.request("/api/photo", b"", auth).startswith(b"\x89PNG")
    if slow:
        # Keep a real HTTP reader open during discard. The other connection
        # must stop finding the job while the first still has a valid movie.
        with contextlib.closing(
            HTTPConnection("127.0.0.1", api.port, timeout=60)
        ) as con:
            con.connect()
            con.sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 8192)
            headers = {"Origin": api.origin, "X-ODRM": api.csrf, **auth}
            con.request("POST", "/api/film", b"", headers)
            reply = con.getresponse()
            assert reply.status == 200
            assert json.loads(api.request("/api/forget", b"", auth))["ok"]
            api.request("/api/status", b"", auth, 404)
            film = reply.read()
    else:
        film = api.request("/api/film", b"", auth)
        assert json.loads(api.request("/api/forget", b"", auth))["ok"]
        api.request("/api/status", b"", auth, 404)
    assert film[4:8] == b"ftyp" and len(film) == job["received"]
    print(
        encoder,
        "payload",
        len(payload),
        "carrier",
        job["bytes"],
        "rendition",
        len(film),
        "exact",
        flush=True,
    )


def codec_source(api, folder):
    def sha(content):
        return hashlib.sha256(content).hexdigest()

    app = folder / ("app" if os.name == "nt" else "_internal")
    metadata = json.loads(api.request("/codec-build.json"))
    target = {"linux": "linux", "darwin": "macos", "win32": "windows"}[sys.platform]
    assert metadata["platform"] == target
    assert b"/codecs-source.zip" in api.request("/")
    archive = api.request("/codecs-source.zip")
    for path, digest in metadata["files"].items():
        assert sha((app / path).read_bytes()) == digest
        if path.startswith("codec/"):
            content = (
                archive if path.endswith(".zip") else api.request("/" + Path(path).name)
            )
            assert sha(content) == digest
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        report = json.loads(z.read("source/BUILD.json"))
        assert report["outputs"] == metadata["outputs"]
        for name, digest in {
            **report["recipes"],
            **{"archives/" + n: d for n, d in report["inputs"].items()},
        }.items():
            assert sha(z.read("source/" + name)) == digest
    assert b"GNU GENERAL PUBLIC LICENSE" in api.request("/ffmpeg-license.txt")
    api.request("/ffmpeg-core.js", expect=404)
    api.request("/ffmpeg.exe", expect=404)
    assert not list(folder.rglob("Jellyfin.Plugin*.dll"))
    assert (folder / "licenses/certifi-source/cacert.pem").is_file()
    print(
        "Offline codec source, hosted download, native and browser hashes passed",
        flush=True,
    )


def main(folder, slow, require_playback=False):
    cmd, ff = runtime(folder)
    with tempfile.TemporaryDirectory(prefix="odrm-native-") as name:
        tmp = Path(name)
        env = isolated(tmp)
        with start(folder, cmd, env, require_playback) as api:
            if b"VEIL" in api.request("/"):
                codec_source(api, folder)
            preview(api, tmp, ff, env)
            carrier(api, "grid", 4038, 0)
            carrier(api, "grid", 3001, 318)
            carrier(api, "classic", 4038, 0)
            if slow:
                carrier(api, "grid", 4038, 0, slow=True)
            end = time.monotonic() + 5
            while list(tmp.glob("odrm-*")) and time.monotonic() < end:
                time.sleep(0.05)
            assert not list(tmp.glob("odrm-*"))
        print("Portable checks passed on", sys.platform)


if __name__ == "__main__":
    if not __debug__:
        sys.exit("Enable Python assertions for this test.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument(
        "--slow-discard", action="store_true", help="discard during an 8 s download"
    )
    parser.add_argument(
        "--require-playback",
        action="store_true",
        help="require desktop Watch and signed local storage (5.3+)",
    )
    args = parser.parse_args()
    try:
        main(args.folder.resolve(strict=True), args.slow_discard, args.require_playback)
    except Exception as exc:  # noqa: BLE001 - never print grants or response bodies
        print(
            "Failure",
            type(exc).__name__,
            [
                (item.name, item.lineno)
                for item in traceback.extract_tb(exc.__traceback__)
            ][-6:],
        )
        sys.exit(1)
