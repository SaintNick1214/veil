"""Real signed ranges on an ephemeral local RustFS. No user bucket or credentials."""

import functools
import http.server
import json
import os
import secrets
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

from byte_browser import fixture
from byte_checks import ROOT, cli, running
from playwright.sync_api import sync_playwright

from odrm.s3 import client

IMAGE = "rustfs/rustfs@sha256:69bd3c4d8d79b74723bfd68c9fbd9085155d4d4b44a5a136d87502f3075cc68c"
DK = ["docker", "--host=unix:///var/run/docker.sock"]


def docker(*args, **kwargs):
    return subprocess.check_output(DK + list(args), text=True, **kwargs).strip()


class Site(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def exercise(tmp, endpoint, access, secret):
    config = {
        "endpoint": endpoint,
        "bucket": "odrm-test",
        "access_id": access,
        "access_secret": secret,
    }
    settings = tmp / "local.odrmcredentials"
    settings.write_text(json.dumps(config))
    settings.chmod(0o600)
    sdk, bucket, _ = client(config)
    for _ in range(45):
        try:
            sdk.create_bucket(Bucket=bucket)
            break
        except Exception:  # noqa: BLE001 - disposable service startup
            time.sleep(0.5)
    else:
        raise AssertionError("Disposable RustFS did not accept the test bucket")
    print("Created isolated test bucket", flush=True)
    site = tmp / "site"
    site.mkdir()
    subprocess.run(
        [
            sys.executable,
            "-B",
            str(ROOT / "viewer" / "build.py"),
            str(site),
            "--storage-origin",
            endpoint,
        ],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    with running(
        http.server.ThreadingHTTPServer(
            ("127.0.0.1", 0), functools.partial(Site, directory=str(site))
        )
    ) as watch:
        sdk.put_bucket_cors(
            Bucket=bucket,
            CORSConfiguration={
                "CORSRules": [
                    {
                        "AllowedOrigins": [watch],
                        "AllowedMethods": ["GET", "HEAD"],
                        "AllowedHeaders": ["Range"],
                        "ExposeHeaders": [
                            "Content-Range",
                            "Accept-Ranges",
                            "Content-Length",
                        ],
                    }
                ]
            },
        )
        fixture(tmp)
        key = tmp / "movie.odrk"
        info = cli(
            "encode",
            tmp / "input.mp4",
            "--store",
            tmp / "store",
            "--key-out",
            key,
            "--captions",
            tmp / "cc.vtt",
        )
        obj = tmp / "store" / (info["id"] + ".odrb")
        args = ["s3", obj, "--key", key, "--settings", settings, "--watch", watch]
        for op in ("upload", "existing"):
            result = cli(*args, "--" + op, "--include-key", "--out", tmp / op)
            assert result["verified"] and result["bytes"] == obj.stat().st_size
        print("Private object verified and re-signed", obj.stat().st_size, flush=True)
        cli(*args, "--upload", "--out", tmp / "duplicate", error=True)
        assert not (tmp / "duplicate").exists()
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.environ.get("CHROME_BIN"))
            page = browser.new_page()
            page.goto(watch)
            page.fill("#link", (tmp / "existing").read_text().strip())
            page.click("#form button")
            page.locator("#movie").wait_for(state="visible", timeout=18000)
            assert page.evaluate(
                "movie.videoWidth===1280 && movie.currentSrc.includes('_odrm_media')"
            )
            page.evaluate("movie.currentTime=19")
            for _ in range(150):
                if page.evaluate(
                    "!movie.seeking && movie.currentTime>19 && movie.readyState>=2"
                ):
                    break
                page.wait_for_timeout(100)
            else:
                raise AssertionError("Seek did not complete")
            assert page.evaluate("movie.textTracks.length===1 && !location.hash")
            browser.close()
        print(
            "Watch read signed S3 ranges and sought to 19s. Duplicate write rejected.",
            flush=True,
        )


@contextmanager
def disposable():
    """New private server and random credentials per run. No discovery or reuse."""
    env = dict(
        os.environ,
        RUSTFS_ACCESS_KEY=secrets.token_hex(10).upper(),
        RUSTFS_SECRET_KEY=secrets.token_hex(24),
    )
    name = "odrm-rust-test-" + secrets.token_hex(5)
    container = docker(
        "run",
        "--detach",
        "--rm",
        "--name",
        name,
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
        env=env,
    )
    try:
        port = docker("port", container, "9000/tcp")
        assert port.startswith("127.0.0.1:") and port[10:].isdecimal()
        yield ("http://" + port, env["RUSTFS_ACCESS_KEY"], env["RUSTFS_SECRET_KEY"])
    finally:
        subprocess.run(
            DK + ["stop", "-t", "3", container], check=False, stdout=subprocess.DEVNULL
        )


if __name__ == "__main__":
    try:
        with disposable() as details, tempfile.TemporaryDirectory() as folder:
            exercise(Path(folder), *details)
    except Exception as exc:  # noqa: BLE001 - emit a redacted failure only
        from botocore.exceptions import ClientError

        if isinstance(exc, ClientError):
            print("SDK", exc.operation_name, exc.response["Error"]["Code"])
        elif isinstance(exc, AssertionError):
            print(
                "Check",
                str(exc).splitlines()[0][:170]
                if str(exc) and "http" not in str(exc)
                else "failed",
            )
        print("Test failed", type(exc).__name__)
        raise SystemExit(1)
