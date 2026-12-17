"""Disposable HTTPS Watch and signed storage behind a loopback-only Caddy.

Uses a one-run CA installed only in a temporary Linux Chromium profile.
No system certificates, public DNS, production account or inbound LAN port.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import datetime as dt
import ipaddress
import json
import os
from pathlib import Path
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import traceback
from unittest.mock import patch

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID
import httpx
from playwright.async_api import async_playwright

from byte_checks import ROOT, cli
from odrm.http import signed_url
from transport import CLEAN_ENV


def certs(tmp):
    now = dt.datetime.now(dt.timezone.utc)
    pem = serialization.Encoding.PEM
    root = ec.generate_private_key(ec.SECP256R1())
    server = ec.generate_private_key(ec.SECP256R1())

    def make(subject, k, issuer, ca=False):
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, subject)])
        cert = (
            x509.CertificateBuilder()
            .subject_name(name)
            .issuer_name(issuer or name)
            .public_key(k.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - dt.timedelta(minutes=1))
            .not_valid_after(now + dt.timedelta(hours=1))
            .add_extension(
                x509.BasicConstraints(ca=ca, path_length=0 if ca else None),
                critical=True,
            )
        )
        if not ca:
            cert = cert.add_extension(
                x509.SubjectAlternativeName(
                    [x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]
                ),
                critical=False,
            )
        return cert.sign(root, hashes.SHA256())

    issuer = make("Isolated ODRM test root", root, None, True)
    leaf = make("127.0.0.1", server, issuer.subject)
    (tmp / "ca.pem").write_bytes(issuer.public_bytes(pem))
    (tmp / "tls.pem").write_bytes(leaf.public_bytes(pem))
    (tmp / "tls.key").write_bytes(
        server.private_bytes(
            pem, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
        )
    )
    for d in (".pki/nssdb", ".local/share/pki/nssdb"):
        db = tmp / d
        db.mkdir(parents=True)
        for args in (
            ["-N", "--empty-password"],
            ["-A", "-n", "local-test", "-t", "C,,", "-i", tmp / "ca.pem"],
        ):
            subprocess.run(
                ["certutil", "-d", "sql:" + str(db), *args], check=True, env=CLEAN_ENV
            )
    return ssl.create_default_context(cafile=str(tmp / "ca.pem"))


def media(tmp):
    movie = tmp / "play.mp4"
    mkv = tmp / "original.mkv"
    cue = tmp / "cc.vtt"
    cue.write_text(
        "WEBVTT\n\n00:00:03.000 --> 00:00:03.600\nSignal\n\n00:00:15.000 --> 00:00:21.000\nSeek confirmed\n"
    )
    ff = ["ffmpeg", "-nostdin", "-v", "error"]
    subprocess.run(
        [
            *ff,
            "-f",
            "lavfi",
            "-i",
            "testsrc2=s=1280x720:r=30:d=22,drawbox=x=0:y=0:w=120:h=120:color=black:t=fill,drawbox=x=0:y=0:w=120:h=120:color=white:t=fill:enable='between(t,3,3.5)'",
            "-f",
            "lavfi",
            "-i",
            "aevalsrc='if(between(t,3,3.5),0.6*sin(2*PI*880*t),0)':s=48000:d=22",
            "-c:v",
            "libx264",
            "-threads",
            "4",
            "-preset",
            "veryfast",
            "-crf",
            "20",
            "-pix_fmt",
            "yuv420p",
            "-g",
            "60",
            "-c:a",
            "aac",
            "-movflags",
            "+faststart",
            "-shortest",
            movie,
        ],
        check=True,
        env=CLEAN_ENV,
    )
    subprocess.run(
        [
            *ff,
            "-i",
            movie,
            "-i",
            cue,
            "-map",
            "0",
            "-map",
            "1",
            "-c:v",
            "copy",
            "-c:a",
            "copy",
            "-c:s",
            "srt",
            mkv,
        ],
        check=True,
        env=CLEAN_ENV,
    )
    obj = cli(
        "encode",
        mkv,
        "--store",
        tmp / "objects",
        "--key-out",
        tmp / "viewer.odrk",
        "--captions",
        cue,
        "--playback",
        movie,
    )
    file = tmp / "objects" / (obj["id"] + ".odrb")
    for track, original in (("original", mkv), ("play", movie), ("vtt", cue)):
        dest = tmp / track
        cli(
            "restore",
            file,
            "--key",
            tmp / "viewer.odrk",
            "--out",
            dest,
            "--track",
            track,
        )
        assert dest.read_bytes() == original.read_bytes()
    print("Verified all tracks", obj["bytes"], obj["records"], flush=True)
    return obj, file


@contextlib.contextmanager
def launch(cmd, tmp, *, checkout=False):
    env = dict(
        CLEAN_ENV,
        HOME=str(tmp),
        XDG_CONFIG_HOME=str(tmp / "config"),
        XDG_DATA_HOME=str(tmp / "data"),
    )
    if checkout:
        env["PYTHONPATH"] = str(ROOT)
    with subprocess.Popen(
        cmd,
        cwd=tmp,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ) as proc:
        try:
            yield proc
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


def check_http(tls, origin, storage, ident, file, signer):
    url = signed_url(storage, signer, ident, 600)
    with httpx.Client(trust_env=False, verify=tls, http2=True, timeout=10) as h:
        assert h.get(origin + "/").status_code == 200
        assert h.get(origin + "/tls.key").status_code == 404
        assert h.get(origin + "/viewer.odrk").status_code == 404
        assert h.head(url).status_code == 200
        headers = {
            "Origin": origin,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "Range",
        }
        assert h.options(url, headers=headers).status_code == 204
        assert h.get(url.split("?")[0]).status_code == 403
        assert (
            h.get(
                signed_url(storage, signer, ident, 1, now=int(time.time()) - 100)
            ).status_code
            == 403
        )
        assert (
            h.get(
                url, headers={"Range": "bytes=0-7", "Origin": "https://invalid.example"}
            ).status_code
            == 403
        )
        assert h.get(url, headers={"Range": "bytes=0-1,8-9"}).status_code == 416
        r = h.get(url, headers={"Range": "bytes=505-3456", "Origin": origin})
        assert r.status_code == 206 and r.http_version == "HTTP/2"
        assert r.headers["Content-Range"] == "bytes 505-3456/" + str(
            file.stat().st_size
        )
        assert r.headers["Access-Control-Allow-Origin"] == origin
        assert "no-store" in r.headers["Cache-Control"]
        assert "Content-Encoding" not in r.headers
        with file.open("rb") as f:
            f.seek(505)
            assert r.content == f.read(3457 - 505)
    print("HTTPS/2 proxy and origin checks passed", flush=True)
    return url


async def viewer(browser, origin, storage, key, link, idx, timing=False):
    ctx = await browser.new_context()
    page = await ctx.new_page()
    unexpected = []
    reads = []
    storage_requests = []

    def response(r):
        if r.url.startswith(storage + "/"):
            if r.request.method == "OPTIONS":
                return
            storage_requests.append(r.request)
            if r.status != 206:
                unexpected.append(True)
            reads.append(int(r.headers["content-length"]))
        elif not r.url.startswith((origin + "/", "blob:", "data:")):
            unexpected.append(True)

    ctx.on("response", response)
    try:
        await page.goto(origin)
        await page.evaluate(
            """hash=>{window.begin=performance.now();window.shown=null;movie.addEventListener('loadeddata',()=>{
                window.shown=performance.now()-window.begin},{once:true});location.hash=hash}""",
            "#" + link.split("#", 1)[1],
        )
        if key:
            await page.locator("#unlock").wait_for(state="visible", timeout=10000)
            await page.set_input_files("#viewFile", key)
        await page.locator("#movie").wait_for(state="visible", timeout=35000)
        result = await page.evaluate(
            """()=>({loadedMs:Math.round(window.shown),hashGone:!location.hash,
            width:movie.videoWidth,virtual:movie.currentSrc.includes('_odrm_media'),
            copy:document.getElementById('caption').textContent.includes('Playback copy')})"""
        )
        assert (
            result["width"] == 1280
            and result["hashGone"]
            and result["virtual"]
            and result["copy"]
        )
        result.update(atReady=sum(reads), reader=idx, separateKey=bool(key))
        if timing:
            marks = await page.evaluate((ROOT / "tests" / "av_signal.js").read_text())
            print("Presentation markers", json.dumps(marks), flush=True)
            assert all(
                type(marks.get(k)) in (int, float) and 2750 <= marks[k] <= 3250
                for k in ("picture", "tone", "cue")
            )
        else:
            await page.evaluate("async()=>{movie.muted=true;await movie.play()}")
            for _ in range(250):
                if await page.evaluate("movie.currentTime>.2"):
                    break
                await page.wait_for_timeout(40)
            else:
                raise AssertionError("No playback")
        await page.evaluate(
            """()=>{movie.pause();window.start=performance.now();window.done=null
             movie.onseeked=()=>window.done=Math.round(performance.now()-window.start);movie.currentTime=18}"""
        )
        for _ in range(250):
            if await page.evaluate(
                "window.done!==null && movie.readyState>=2 && movie.textTracks[0]?.activeCues?.[0]?.text==='Seek confirmed'"
            ):
                break
            await page.wait_for_timeout(60)
        else:
            raise AssertionError("Seek failed")
        result.update(
            seekMs=await page.evaluate("window.done"),
            requests=len(reads),
            delivered=sum(reads),
        )
        # Playwright's short headers property omits security-sensitive fields.
        for req in tuple(storage_requests):
            headers = await req.all_headers()
            assert not any(
                headers.get(x) for x in ("authorization", "cookie", "referer")
            )
        assert not unexpected and reads and result["loadedMs"] > 0
        return result
    finally:
        await ctx.close()


async def run_recipient(tmp, args, origin, storage):
    links = []
    for i in range(2):
        path = tmp / f"{i}.link"
        cli(
            "share",
            "--key",
            tmp / "viewer.odrk",
            "--signing-key",
            tmp / "signer",
            "--storage",
            storage,
            "--watch",
            origin,
            "--out",
            path,
            *([] if i else ["--include-key"]),
        )
        links.append(path.read_text().strip())
    with patch.dict(os.environ, dict(CLEAN_ENV, HOME=str(tmp)), clear=True):
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(executable_path=args.chrome)
            print(
                "Single",
                await viewer(browser, origin, storage, None, links[0], 0, True),
                flush=True,
            )
            results = await asyncio.gather(
                *(
                    viewer(
                        browser,
                        origin,
                        storage,
                        tmp / "viewer.odrk" if i % 2 else None,
                        links[i % 2],
                        i,
                    )
                    for i in range(args.clients)
                )
            )
            for k in ("loadedMs", "seekMs", "requests", "delivered"):
                print(k, sorted(d[k] for d in results), flush=True)
            await browser.close()


def main(tmp, args):
    tls = certs(tmp)
    obj, file = media(tmp)
    cli("init-signer", "--out", tmp / "signer")
    with contextlib.ExitStack() as stack:
        ports = []
        for _ in range(3):
            sock = stack.enter_context(socket.socket())
            sock.bind(("127.0.0.1", 0))
            ports.append(sock.getsockname()[1])
    watchport, storageport, private = ports
    origin = f"https://127.0.0.1:{watchport}"
    storage = f"https://127.0.0.1:{storageport}"
    subprocess.run(
        [
            sys.executable,
            "-B",
            ROOT / "viewer/build.py",
            tmp / "site",
            "--storage-origin",
            storage,
        ],
        check=True,
        env=CLEAN_ENV,
    )
    caddy = tmp / "Caddyfile"
    caddy.write_text(f"""{{
    admin off
    auto_https off
    persist_config off
    log default {{
        output discard
    }}
}}
{origin} {{
    bind 127.0.0.1
    tls tls.pem tls.key
    root * site
    header Referrer-Policy no-referrer
    header Cache-Control no-store
    file_server
}}
{storage} {{
    bind 127.0.0.1
    tls tls.pem tls.key
    reverse_proxy 127.0.0.1:{private}
}}
""")
    # An absolute import path for the source checkout. Never serve that path.
    cmd = [
        sys.executable,
        "-B",
        "-m",
        "odrm",
        "serve",
        "--store",
        "objects",
        "--watch",
        origin,
        "--port",
        str(private),
        "--signing-key",
        "signer",
    ]
    with (
        launch(cmd, tmp, checkout=True) as backend,
        launch([args.caddy.resolve(), "run", "--config", caddy], tmp) as proxy,
    ):
        for _ in range(80):
            if backend.poll() is not None or proxy.poll() is not None:
                raise AssertionError("server failed")
            try:
                with socket.create_connection(("127.0.0.1", watchport), timeout=0.25):
                    break
            except OSError:
                time.sleep(0.1)
        else:
            raise AssertionError("proxy timeout")
        check_http(tls, origin, storage, obj["id"], file, (tmp / "signer").read_bytes())
        asyncio.run(run_recipient(tmp, args, origin, storage))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--caddy", type=Path, required=True)
    p.add_argument("--clients", type=int, default=4, choices=range(1, 17))
    p.add_argument("--chrome", default=os.environ.get("CHROME_BIN"))
    os.umask(0o077)
    try:
        with tempfile.TemporaryDirectory() as tmp:
            main(Path(tmp), p.parse_args())
    except Exception as exc:
        print(
            "Failure",
            type(exc).__name__,
            [(f.name, f.lineno) for f in traceback.extract_tb(exc.__traceback__)][:10],
        )
        sys.exit(1)
