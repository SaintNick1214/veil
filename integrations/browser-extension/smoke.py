"""Offline playback and detection smoke; use a disposable browser profile."""

import argparse
import contextlib
import hashlib
import http.server
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
from byte_checks import cli, running
from odrm.format import b64, key_text
from odrm.http import Handler, Server, signed_url

SERVER_CONFIG = """<?xml version="1.0" encoding="utf-8"?>
<NetworkConfiguration>
  <InternalHttpPort>18096</InternalHttpPort>
  <PublicHttpPort>18096</PublicHttpPort>
  <EnableIPv4>true</EnableIPv4><EnableIPv6>false</EnableIPv6>
  <EnableRemoteAccess>false</EnableRemoteAccess><EnableUPnP>false</EnableUPnP>
  <EnableAutoDiscovery>false</EnableAutoDiscovery>
  <LocalNetworkAddresses><string>127.0.0.1</string></LocalNetworkAddresses>
</NetworkConfiguration>
"""
WATCH = "http://127.0.0.1:19388"
JELLYFIN = "http://127.0.0.1:18096"


class Storage(Handler):
    def do_GET(self):
        # Before invoking the real signer/range server, assert a clean request.
        assert not any(h in self.headers for h in ("Cookie", "Authorization", "Referer"))
        assert "ODRK2" not in self.path and "#" not in self.path
        self.server.reads += 1
        requested = self.headers.get("Range", "").removeprefix("bytes=").split("-")[0]
        if requested.isdecimal() and self.server.seeking:
            self.server.max_seek_start = max(self.server.max_seek_start, int(requested))
        if self.server.large:
            time.sleep(.02)

        return super().do_GET()


def small_fixture(path):
    subprocess.run([
        "ffmpeg", "-nostdin", "-loglevel", "error", "-f", "lavfi", "-i",
        "testsrc2=s=1280x720:r=24:d=8", "-f", "lavfi", "-i",
        "sine=frequency=440:sample_rate=48000:duration=8", "-c:v", "libx264",
        "-preset", "veryfast", "-pix_fmt", "yuv420p", "-c:a", "aac",
        "-movflags", "+faststart", "-shortest", str(path/"input.mp4")
    ], check=True)
    (path/"cc.vtt").write_text("WEBVTT\n\n00:00:00.000 --> 00:00:06.000\nFirst caption\n")


def browser_id(path):
    return hashlib.sha256(os.fsencode(path)).hexdigest()[:32].translate(
        str.maketrans("0123456789abcdef", "abcdefghijklmnop")
    )


def watch_link(base, secret, ident):
    body = json.dumps({"v": 2, "id": ident, "url": signed_url(base, secret, ident, 900)})
    return WATCH + "/#odrm=" + b64(body.encode())


@contextlib.contextmanager
def jellyfin(executable, root, ident, *, carrier=None, subtitle=None, port=18096, ordinary=None):
    # Fail before sending setup requests if the loopback port is in use.
    with socket.socket() as probe:
        probe.bind(('127.0.0.1', port))
    data, config, media = (root / n for n in ("jelly-data", "jelly-config", "jelly-media"))
    for path in (data, config, media):
        path.mkdir()
    (config / "network.xml").write_text(SERVER_CONFIG.replace("18096",str(port)))
    temp = root/"jelly-temp"
    temp.mkdir()
    if carrier is not None:
        name = "Synthetic Movie"
        marked = media / "Synthetic Movie (2026)"
        marked.mkdir()
        shutil.copyfile(carrier, marked / "Synthetic Movie (2026).mp4")
        if subtitle is not None:
            shutil.copyfile(subtitle, marked / "Synthetic Movie (2026).en.forced.vtt")
    else:
        name = "VEIL Synthetic [" + "VEIL:" + ident + "]"
        marked = media / "VEIL Placeholder (2026)"
        marked.mkdir()
        placeholder = marked / "VEIL Placeholder (2026).mp4"
        # Jellyfin catalogs a separate inert slate, never the recovered test film.
        subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-f", "lavfi",
                        "-i", "color=black:s=640x360:r=24", "-t", "12", "-c:v", "libx264",
                        "-pix_fmt", "yuv420p", str(placeholder)], check=True)
        placeholder.with_suffix(".nfo").write_text(
            '<?xml version="1.0" encoding="UTF-8"?><movie><title>' + name + '</title></movie>'
        )
    if ordinary is not None:
        assert carrier is not None
        second = media / "Independent Footage (2025)"
        second.mkdir()
        shutil.copyfile(ordinary[0], second / "Independent Footage (2025).mp4")
        shutil.copyfile(ordinary[1], second / "Independent Footage (2025).en.forced.vtt")
    auth = 'MediaBrowser Client="VEIL smoke", Device="Synthetic", DeviceId="veil-test", Version="0.1.0"'
    def call(path, body=None):
        headers = {"Authorization": auth}
        payload = None
        if body is not None:
            headers["Content-Type"] = "application/json"
            payload = json.dumps(body).encode()
        with urllib.request.urlopen(
            urllib.request.Request('http://127.0.0.1:' + str(port) + path, data=payload, headers=headers), timeout=3
        ) as r:
            content = r.read()
            return json.loads(content) if content else None

    with (root / "jelly.log").open("wb") as logfile:
        p = subprocess.Popen([
            executable, "--datadir", str(data), "--configdir", str(config),
            "--cachedir", str(root/"cache"), "--logdir", str(root/"logs"),
            "--ffmpeg", shutil.which("ffmpeg"), "--nonetchange"
        ], stdout=logfile, stderr=subprocess.STDOUT, cwd=str(Path(executable).parent),
           env={**os.environ, "TMPDIR":str(temp)})
        try:
            for _ in range(400):
                if p.poll() is not None:
                    raise RuntimeError("Official Jellyfin exited during startup.")
                try:
                    # 12.4 briefly opens its setup listener before migrations,
                    # then restarts Kestrel. Do not post into that transient gap.
                    if "Core startup complete" not in (root/"jelly.log").read_text(errors="replace"):
                        time.sleep(.25)
                        continue
                    details = call("/System/Info/Public")
                    break
                except (OSError, ValueError):
                    time.sleep(.35)
            else:
                raise RuntimeError("Official Jellyfin did not open the loopback listener.")
            call("/Startup/Configuration", {"UICulture": "en-US", "MetadataCountryCode":"US", "PreferredMetadataLanguage":"en"})
            password = secrets.token_urlsafe(20)
            call("/Startup/User")
            call("/Startup/User", {"Name":"local-test", "Password":password})
            call("/Startup/RemoteAccess", {"EnableRemoteAccess":False,"EnableAutomaticPortMapping":False})
            call("/Startup/Complete", {})
            session = call("/Users/AuthenticateByName", {"Username":"local-test", "Pw":password})
            auth += ', Token="' + session["AccessToken"] + '"'
            user = session["User"]["Id"]
            from urllib.parse import quote
            call("/Library/VirtualFolders?name=Test&collectionType=movies&paths=" + quote(str(media), safe="") + "&refreshLibrary=true", {
                "LibraryOptions": {"EnableRealtimeMonitor":False,"EnableInternetProviders":False,
                                   "TypeOptions":[{"Type":"Movie","MetadataFetchers":[],"ImageFetchers":[]}]}
            })
            for attempt in range(160):
                if attempt in (15, 75):
                    call("/Library/Refresh", {})
                fields = "&Fields=Path" if ordinary is not None else ""
                rows = call("/Items?UserId="+user+"&Recursive=true&IncludeItemTypes=Movie"+fields)["Items"]
                if ordinary is not None:
                    if len(rows) == 2:
                        by_name = {Path(row["Path"]).name: row for row in rows}
                        item = by_name["Synthetic Movie (2026).mp4"]
                        plain = by_name["Independent Footage (2025).mp4"]
                        break
                elif rows:
                    item = rows[0]
                    if carrier is None and item['Name'] != name:
                        call("/Items/" + item["Id"], {**call("/Items/"+item["Id"]), "Name":name})
                    break
                time.sleep(.4)
            else:
                raise RuntimeError("Official Jellyfin did not index the synthetic library item.")
            if ordinary is not None:
                yield details["Version"], password, item["Id"], plain["Id"]
            else:
                yield details["Version"], password, item["Id"]
        finally:
            p.terminate()
            try:
                p.wait(8)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jellyfin", type=Path)
    parser.add_argument("--chromium", type=Path)
    parser.add_argument("--firefox", type=Path)
    parser.add_argument("--packages", type=Path, help="Use an existing loopback build (8787 or desktop 8911)")
    parser.add_argument("--node-only", action="store_true")
    parser.add_argument("--large", action="store_true", help="verify a seek beyond 32 MiB")
    args = parser.parse_args()

    with tempfile.TemporaryDirectory(prefix="veil-extension-smoke-") as tmp:
        root = Path(tmp).resolve()
        if args.large:
            subprocess.run([
                "ffmpeg", "-nostdin", "-loglevel", "error", "-f", "lavfi", "-i",
                "testsrc2=s=1280x720:r=24:d=12", "-f", "lavfi", "-i",
                "sine=frequency=440:sample_rate=48000:duration=12", "-c:v", "libx264",
                "-preset", "ultrafast", "-g", "24", "-pix_fmt", "yuv420p",
                "-b:v", "32M", "-minrate", "32M", "-maxrate", "32M", "-bufsize", "32M",
                "-x264-params", "nal-hrd=cbr:force-cfr=1", "-c:a", "aac", "-movflags",
                "+faststart", "-shortest", str(root/"input.mp4")
            ], check=True)
            assert (root/"input.mp4").stat().st_size > 40*1024*1024
            (root/"cc.vtt").write_text("WEBVTT\n\n00:00:00.000 --> 00:00:12.000\nFirst caption\n")
        else:
            small_fixture(root)
        print("Synthetic MP4 bytes:", (root/"input.mp4").stat().st_size, flush=True)
        stats = cli("encode", root/"input.mp4", "--store", root/"storage",
                    "--key-out", root/"private/media.odrk", "--captions", root/"cc.vtt")
        ident = stats["id"]
        key = (root/"private/media.odrk").read_text().strip()
        secret = secrets.token_bytes(32)
        port = 0
        if args.packages:
            origins = (args.packages / 'chrome/origins.js').read_text()
            port = 8911 if '["http://127.0.0.1:8911"]' in origins else 8787
        storage = Server(("127.0.0.1",port), root/"storage", secret, WATCH)
        storage.RequestHandlerClass = Storage
        storage.reads = storage.max_seek_start = 0
        storage.large, storage.seeking = args.large, False

        class Site(http.server.BaseHTTPRequestHandler):
            def log_message(self, *_): pass
            def do_GET(self):
                marker = ' data-veil-id="' + ident + '"' if self.path == "/marked" else ""
                payload = ('<!doctype html><video controls width=300' + marker + '></video>').encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

        with running(storage) as base, running(http.server.ThreadingHTTPServer(("127.0.0.1",0), Site)) as site:
            link = watch_link(base, secret, ident)
            if args.packages:
                extension = args.packages.resolve()
            else:
                extension = root/"extension"
                subprocess.run([sys.executable, str(HERE/"build.py"), str(extension),
                                "--storage-origin", base], check=True)
            if args.node_only:
                bad_body = json.dumps({"v":2,"id":ident,"url":"http://127.0.0.1:9/"+ident+".odrb"})
                subprocess.run(["node", str(HERE/"smoke-node.mjs")], input=json.dumps({
                    "build": str(extension/"chrome"), "id": ident, "storage": base,
                    "link": link, "badOrigin": WATCH + "/#odrm=" + b64(bad_body.encode()),
                    "wrong": key_text(ident, secrets.token_bytes(32)), "key": key,
                    "sha": hashlib.sha256((root/"input.mp4").read_bytes()).hexdigest(),
                }), check=True, text=True)
                assert storage.reads > 2
                return
            from browsers import checks
            if not (args.chromium or args.firefox):
                parser.error("Choose --node-only, --chromium or --firefox.")
            with contextlib.ExitStack() as stack:
                jelly = stack.enter_context(jellyfin(str(args.jellyfin.resolve()), root, ident)) if args.jellyfin else None
                for name, binary in (("chrome", args.chromium), ("firefox", args.firefox)):
                    if binary:
                        storage.seeking = False
                        storage.max_seek_start = 0
                        checks(name, binary.resolve(), extension, root, site, storage, ident, link, key, jelly)


if __name__ == "__main__":
    main()
