"""Private object qualification. Default mode uses only an isolated local RustFS.

Hosted mode accepts only an explicit synthetic upload into a new test directory,
or a read-only check of a previously prepared test. No bucket or object listing,
configuration change, deletion or retry is performed on hosted storage.
"""

from __future__ import annotations

import argparse
import base64
import contextlib
import functools
import hashlib
import http.server
import json
import os
import secrets
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

import httpx
from botocore.exceptions import EndpointConnectionError
from byte_browser import fixture
from byte_checks import ROOT, running
from native_objects import cors
from playwright.sync_api import sync_playwright
from rustfs_local import IMAGE, Site, docker

from odrm import s3
from odrm.__main__ import parser
from odrm.format import encode, read_key, restore

BINDINGS = (
    "CF_ACCOUNT_ID",
    "R2_BUCKET",
    "R2_ACCESS_KEY_ID",
    "R2_SECRET_ACCESS_KEY",
    "R2_SESSION_TOKEN",
)
PORT = 18493


@contextlib.contextmanager
def local(tmp):
    """Redirect only our disposable synthetic credentials to local RustFS."""
    env = {
        "CF_ACCOUNT_ID": "a" * 32,
        "R2_BUCKET": "odrm-private",
        "R2_ACCESS_KEY_ID": secrets.token_hex(10).upper(),
        "R2_SECRET_ACCESS_KEY": secrets.token_hex(24),
    }
    process_env = dict(
        os.environ,
        RUSTFS_ACCESS_KEY=env["R2_ACCESS_KEY_ID"],
        RUSTFS_SECRET_KEY=env["R2_SECRET_ACCESS_KEY"],
    )
    container = docker(
        "run",
        "--detach",
        "--rm",
        "--log-driver=none",
        "--publish",
        "127.0.0.1::9000",
        "--tmpfs",
        "/data:rw,mode=1777",
        "--env",
        "RUSTFS_ACCESS_KEY",
        "--env",
        "RUSTFS_SECRET_KEY",
        "--env",
        "RUSTFS_CONSOLE_ENABLE=false",
        "--env",
        "RUSTFS_VOLUMES=/data",
        "--env",
        "RUSTFS_ADDRESS=0.0.0.0:9000",
        IMAGE,
        env=process_env,
    )
    try:
        port = docker("port", container, "9000/tcp")
        assert port.startswith("127.0.0.1:") and port[10:].isdecimal()
        endpoint = "http://" + port
        real = s3.client

        def redirect(config):
            assert (
                config["endpoint"]
                == "https://" + "a" * 32 + ".r2.cloudflarestorage.com"
            )
            assert config["access_id"] == env["R2_ACCESS_KEY_ID"]
            return real({**config, "endpoint": endpoint})

        with patch.object(s3, "client", redirect):
            yield env, tmp / "fixture", True
    finally:
        docker("stop", "-t", "3", container)


def material(folder, config, upload):
    key = folder / "owner.odrk"
    source = folder / "input.mp4"
    identity = hashlib.sha256(
        (config["endpoint"] + "/" + config["bucket"]).encode()
    ).hexdigest()
    receipt = folder / "target.sha256"
    if upload:
        folder.mkdir(mode=0o700)
        fixture(folder)
        encode(source, folder / "store", key, captions=folder / "cc.vtt")
        receipt.write_text(identity)
    if (
        folder.is_symlink()
        or folder.stat().st_mode & 0o077
        or receipt.read_text() != identity
    ):
        raise ValueError("Unrecognized private test directory")
    obj = folder / "store" / (read_key(key)[0] + ".odrb")
    return obj, key, source


def publish(watch, tmp, obj, key, bindings, upload, proxy):
    args = [
        "s3",
        str(obj),
        "--key",
        str(key),
        "--r2-env",
        "--confirm-private-r2",
        "--upload" if upload else "--existing",
        "--watch",
        watch,
        "--out",
        str(tmp / "watch.link"),
    ]
    if proxy:
        args.append("--network-env")
    request = parser().parse_args(args)
    # Run the CLI handler and capture its private output in memory.
    grants = []

    def retain(_path, body):
        grants.append(body.decode().strip())

    with patch.dict(os.environ, bindings), patch("odrm.__main__.save_private", retain):
        report = s3.publish(request)
    assert (
        report["verified"] and report["access"] == "separate-key" and len(grants) == 1
    )
    link = grants.pop()
    assert link.startswith(watch + "/#odrm=")
    fragment = link.split("#", 1)[1]
    payload = json.loads(base64.urlsafe_b64decode(fragment[5:] + "==="))
    assert set(payload) == {"v", "url", "id"} and payload["id"] == obj.stem
    return fragment, payload["url"]


def check_watch(browser, watch, base, fragment, grant, key):
    received = []
    violations = []

    def response(r):
        if r.url.startswith(base + "/"):
            if r.request.method == "OPTIONS":
                return
            headers = r.headers
            if (
                r.url != grant
                or r.status != 206
                or "content-range" not in headers
                or headers.get("access-control-allow-origin") != watch
                or any(
                    r.request.headers.get(k)
                    for k in ("cookie", "authorization", "referer")
                )
            ):
                violations.append(True)
            received.append(int(headers.get("content-length", "0")))
        elif not r.url.startswith(watch + "/") and urlsplit(r.url).scheme not in (
            "blob",
            "data",
        ):
            violations.append(True)

    with browser.new_context() as context:
        context.on("response", response)
        page = context.new_page()
        page.goto(watch)
        page.evaluate("f=>{location.hash=f}", fragment)
        page.locator("#unlock").wait_for(state="visible")
        start = time.monotonic()
        page.set_input_files("#viewFile", key)
        page.locator("#movie").wait_for(state="visible", timeout=60000)
        first = round((time.monotonic() - start) * 1000)
        page.evaluate(
            "async()=>{movie.muted=true;movie.textTracks[0].mode='showing';await movie.play()}"
        )

        def until(condition):
            for _ in range(250):
                if page.evaluate(condition):
                    return
                page.wait_for_timeout(60)
            raise TimeoutError("playback checkpoint")

        until(
            "movie.currentTime>0.3 && movie.textTracks[0].activeCues?.[0]?.text==='First caption'"
        )
        start = time.monotonic()
        page.evaluate("movie.currentTime=19")
        until(
            "!movie.seeking && movie.currentTime>=19.25 && movie.readyState>=2 && movie.textTracks[0].activeCues?.[0]?.text==='Seek caption'"
        )
        seek = round((time.monotonic() - start) * 1000)
        assert page.evaluate(
            "!location.hash && movie.currentSrc.includes('_odrm_media') && movie.videoWidth===1280 && movie.webkitAudioDecodedByteCount>0"
        )
        assert received and min(received) > 0 and not violations
    return {
        "firstMs": first,
        "seekAndAdvanceMs": seek,
        "responses206": len(received),
        "rangeBytes": sum(received),
    }


def test(tmp, bindings, folder, upload, options):
    tmp.mkdir(exist_ok=True)
    with patch.dict(os.environ, bindings):
        config = s3.r2_settings()
    sdk, bucket, base = s3.client(config)
    site = tmp / "watch"
    subprocess.run(
        [
            sys.executable,
            "-B",
            ROOT / "viewer/build.py",
            site,
            "--storage-origin",
            base,
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    server = http.server.ThreadingHTTPServer(
        ("127.0.0.1", PORT), functools.partial(Site, directory=str(site))
    )
    with contextlib.closing(sdk), running(server) as watch, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=options.chrome)
        if options.local and upload:
            assert base.startswith("http://127.0.0.1:")
            for _ in range(50):
                try:
                    sdk.create_bucket(Bucket=bucket)
                    break
                except EndpointConnectionError:
                    time.sleep(0.25)
            else:
                raise TimeoutError("local bucket")
            cors(sdk, bucket, watch)
        obj, key, source = material(folder, config, upload)
        print(
            "Checking synthetic upload" if upload else "Checking existing object",
            flush=True,
        )
        fragment, grant = publish(
            watch, tmp, obj, key, bindings, upload, options.network_env
        )
        assert grant.startswith(base + "/" + bucket + "/" + obj.name + "?")
        headers = {"Range": "bytes=0-1", "Origin": watch, "Accept-Encoding": "identity"}
        with httpx.Client(
            trust_env=options.network_env, follow_redirects=False, timeout=60
        ) as client:
            denied = client.get(grant.split("?")[0], headers=headers)
            assert s3.anonymous_denied(denied, r2=not options.local)
            disallowed = client.get(
                grant, headers={**headers, "Origin": "https://different.invalid"}
            )
            assert disallowed.headers.get("access-control-allow-origin") not in (
                "*",
                "https://different.invalid",
            )
            recovered = tmp / "remote.odrb"
            with client.stream(
                "GET", grant, headers={"Accept-Encoding": "identity"}
            ) as response:
                assert (
                    response.status_code == 200
                    and int(response.headers["content-length"]) == obj.stat().st_size
                )
                with recovered.open("xb") as dst:
                    for piece in response.iter_raw():
                        dst.write(piece)
            assert (
                hashlib.sha256(recovered.read_bytes()).digest()
                == hashlib.sha256(obj.read_bytes()).digest()
            )
            for kind, original in (("original", source), ("vtt", folder / "cc.vtt")):
                out = tmp / (kind + ".restored")
                restore(recovered, key, out, kind)
                assert out.read_bytes() == original.read_bytes()
            short = sdk.generate_presigned_url(
                "get_object", Params={"Bucket": bucket, "Key": obj.name}, ExpiresIn=5
            )
            until = time.monotonic() + 6.5
            assert client.get(short, headers=headers).status_code == 206
            metrics = check_watch(browser, watch, base, fragment, grant, key)
            browser.close()
            time.sleep(max(0, until - time.monotonic()))
            expired = client.get(short, headers=headers)
            assert expired.status_code in (401, 403)
        return {
            **metrics,
            "storage": "local RustFS" if options.local else "Cloudflare R2",
            "sourceBytes": source.stat().st_size,
            "objectBytes": obj.stat().st_size,
            "anonymousStatus": denied.status_code,
            "expiredStatus": expired.status_code,
            "ciphertextSha256Match": True,
            "exactMovieAndVtt": True,
            "uploaded": upload,
        }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--chrome", default=os.getenv("CHROME_BIN"))
    p.add_argument("--confirm-private-r2", action="store_true")
    p.add_argument("--network-env", action="store_true")
    m = p.add_mutually_exclusive_group()
    m.add_argument("--confirm-synthetic-upload", type=Path, metavar="NEW_PRIVATE_DIR")
    m.add_argument("--existing", type=Path, metavar="PRIVATE_DIR")
    a = p.parse_args()
    a.local = not (a.confirm_synthetic_upload or a.existing)
    if not __debug__ or a.local == a.confirm_private_r2 or (a.local and a.network_env):
        p.error("Use default local mode or confirm one private R2 test explicitly.")
    bindings = {k: os.environ.pop(k) for k in BINDINGS if k in os.environ}
    keep = [
        "PATH",
        "LANG",
        "HOME",
        "TMP",
        "TEMP",
        "TMPDIR",
        "SystemRoot",
        "LD_LIBRARY_PATH",
        "XDG_RUNTIME_DIR",
        "SSL_CERT_FILE",
        "NODE_EXTRA_CA_CERTS",
        "DOCKER_HOST",
    ]
    if a.network_env:
        keep.extend(
            [
                "HTTPS_PROXY",
                "HTTP_PROXY",
                "NO_PROXY",
                "https_proxy",
                "http_proxy",
                "no_proxy",
                "AWS_CA_BUNDLE",
            ]
        )
    safe = {k: os.environ[k] for k in keep if k in os.environ}
    os.umask(0o077)
    with patch.dict(os.environ, safe, clear=True), tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        provider = (
            local(tmp)
            if a.local
            else contextlib.nullcontext(
                (
                    bindings,
                    a.confirm_synthetic_upload or a.existing,
                    bool(a.confirm_synthetic_upload),
                )
            )
        )
        with provider as (creds, folder, upload):
            metrics = test(tmp, creds, folder, upload, a)
            print(json.dumps(metrics))
            if a.local:
                result = test(tmp / "repeat", creds, folder, False, a)
                print(json.dumps(result))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001 - suppress SDK, grant and browser details
        lines = [
            f.lineno
            for f in traceback.extract_tb(exc.__traceback__)
            if f.filename == __file__
        ]
        raise SystemExit(
            f"Check failed ({type(exc).__name__} at {lines[-3:]}). Inspect the same test directory before any new upload."
        ) from None
