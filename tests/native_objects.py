"""Extra local S3 controls using a verified RustFS binary and generated media."""

from __future__ import annotations

import argparse
import contextlib
import functools
import hashlib
import http.server
import json
import math
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time

from urllib.parse import urlsplit
from unittest.mock import patch

from playwright.sync_api import sync_playwright

from byte_checks import ROOT, cli, running
import rustfs_local as baseline
from odrm.s3 import client
from transport import CLEAN_ENV


@contextlib.contextmanager
def storage(rustfs, tmp):
    data = tmp / "data"
    data.mkdir(mode=0o700)
    with socket.socket() as srv:
        srv.bind(("127.0.0.1", 0))
        address = "127.0.0.1:" + str(srv.getsockname()[1])
    access = secrets.token_hex(10).upper()
    secret = secrets.token_hex(24)
    env = dict(
        CLEAN_ENV,
        HOME=str(tmp),
        RUSTFS_ACCESS_KEY=access,
        RUSTFS_SECRET_KEY=secret,
        RUSTFS_CONSOLE_ENABLE="false",
        RUSTFS_CONSOLE_ADDRESS="127.0.0.1:0",
        RUSTFS_LOG_LEVEL="error",
    )
    with subprocess.Popen(
        [str(rustfs.resolve()), "server", "--address", address, str(data)],
        cwd=tmp,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ) as server:
        try:
            yield "http://" + address, access, secret
        finally:
            server.terminate()
            try:
                server.wait(timeout=15)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()


def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for data in iter(lambda: f.read(1024 * 1024), b""):
            h.update(data)
    return h.digest()


def synthetic_movie(tmp, target):
    unit = tmp / "loop.mp4"
    movie = tmp / "test.mp4"
    ss = 12
    common = ["ffmpeg", "-nostdin", "-loglevel", "error"]
    subprocess.run(
        common
        + [
            "-f",
            "lavfi",
            "-i",
            f"testsrc2=s=1920x1080:r=24:d={ss}",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency=440:sample_rate=48000:duration={ss}",
            "-c:v",
            "libx264",
            "-threads",
            "4",
            "-preset",
            "veryfast",
            "-crf",
            "19",
            "-g",
            "48",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "96k",
            "-shortest",
            "-movflags",
            "+faststart",
            unit,
        ],
        check=True,
        env=CLEAN_ENV,
    )
    duration = int(target / unit.stat().st_size * ss)
    subprocess.run(
        common
        + [
            "-stream_loop",
            str(math.ceil(duration / ss)),
            "-i",
            unit,
            "-t",
            str(duration),
            "-c",
            "copy",
            "-movflags",
            "+faststart",
            movie,
        ],
        check=True,
        env=CLEAN_ENV,
    )
    meta = json.loads(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-of",
                "json",
                "-show_entries",
                "stream=codec_name,codec_type,width,height:format=duration",
                movie,
            ],
            env=CLEAN_ENV,
        )
    )
    assert len(meta["streams"]) == 2 and {x["codec_name"] for x in meta["streams"]} == {
        "h264",
        "aac",
    }
    assert meta["streams"][0]["width"] == 1920
    assert abs(movie.stat().st_size - target) < target * 0.03
    vtt = tmp / "captions.vtt"
    vtt.write_text(
        "WEBVTT\n\n00:00:00.000 --> 00:00:06.000\nOpening test\n\n"
        "00:00:12.000 --> 01:00:00.000\nFar seek test\n"
    )
    return movie, vtt, float(meta["format"]["duration"])


def new_bucket(tmp, endpoint, access, secret):
    config = dict(
        endpoint=endpoint, bucket="odrm-private", access_id=access, access_secret=secret
    )
    settings = tmp / "local.odrmcredentials"
    settings.write_text(json.dumps(config))
    settings.chmod(0o600)
    sdk, bucket, _ = client(config)
    for _ in range(50):
        try:
            sdk.create_bucket(Bucket=bucket)
            break
        except Exception:
            time.sleep(0.3)
    else:
        raise AssertionError("Could not create local test bucket")
    return settings, sdk, bucket


def cors(sdk, bucket, origin):
    sdk.put_bucket_cors(
        Bucket=bucket,
        CORSConfiguration={
            "CORSRules": [
                dict(
                    AllowedOrigins=[origin],
                    AllowedMethods=["GET", "HEAD"],
                    AllowedHeaders=["Range"],
                    ExposeHeaders=["Content-Range", "Content-Length", "Accept-Ranges"],
                )
            ]
        },
    )


def play(browser, origin, base, link, envelope, key, duration):
    context = browser.new_context()
    responses = []
    unexpected = []

    def response(r):
        if r.url.startswith(base + "/"):
            if r.request.method == "OPTIONS":
                return
            hdr = r.headers
            if (
                r.status != 206
                or not hdr.get("content-range")
                or any(
                    r.request.headers.get(h)
                    for h in ("cookie", "authorization", "referer")
                )
            ):
                unexpected.append(True)
            responses.append(
                (
                    int(hdr["content-length"]),
                    int(hdr["content-range"].split()[1].split("-")[0]),
                )
            )
        elif not (
            r.url.startswith(origin + "/") or urlsplit(r.url).scheme in ("blob", "data")
        ):
            unexpected.append(True)

    context.on("response", response)
    page = context.new_page()
    try:
        page.goto(origin, wait_until="load")
        page.evaluate("""s=>{location.hash=s}""", "#" + link.split("#", 1)[1])
        page.locator("#unlock").wait_for(state="visible", timeout=10000)
        page.evaluate(
            """()=>{window.fs=null;window.t0=performance.now();movie.addEventListener('loadeddata',()=>{
                   window.fs=Math.round(performance.now()-window.t0)},{once:true})}"""
        )
        page.set_input_files("#viewFile", key)
        page.locator("#movie").wait_for(state="visible", timeout=50000)
        first = sum(x for x, _ in responses)
        page.evaluate("async()=>{movie.muted=true;await movie.play()}")
        for _ in range(200):
            if page.evaluate(
                "movie.currentTime>0.35 && movie.textTracks[0]?.activeCues?.[0]?.text==='Opening test'"
            ):
                break
            page.wait_for_timeout(50)
        else:
            raise AssertionError("Opening cue unavailable")
        target = int(duration * 0.92)
        page.evaluate(
            """s=>{movie.pause();window.seekingAt=performance.now();window.doneSeek=null;
              movie.onseeked=()=>window.doneSeek=Math.round(performance.now()-window.seekingAt);
              movie.currentTime=s}""",
            target,
        )
        for _ in range(350):
            if page.evaluate(
                "window.doneSeek!==null && movie.readyState>=2 && movie.textTracks[0]?.activeCues?.[0]?.text==='Far seek test'"
            ):
                break
            page.wait_for_timeout(100)
        else:
            raise AssertionError("Seek or caption failed")
        info = page.evaluate(
            """()=>({loadedMs:window.fs,seekMs:window.doneSeek,seekTime:movie.currentTime,
                   audio:movie.webkitAudioDecodedByteCount>0,hashRemoved:!location.hash,
                   virtual:movie.currentSrc.includes('_odrm_media'),width:movie.videoWidth,
                   height:movie.videoHeight})"""
        )
        spans = sorted(
            (at, at + size) for size, at in responses if at < envelope - 2048
        )
        gap = max((b[0] - a[1] for a, b in zip(spans, spans[1:])), default=0)
        info.update(
            readyBytes=first,
            seekBytes=sum(x for x, _ in responses),
            count=len(responses),
            maxGap=gap,
            unexpected=len(unexpected),
        )
        print("Playback", json.dumps(info), flush=True)
        assert (
            info["virtual"]
            and info["audio"]
            and info["hashRemoved"]
            and info["width"] == 1920
        )
        assert not unexpected and abs(info["seekTime"] - target) < 0.25
        assert info["seekBytes"] < envelope * 0.15 and info["maxGap"] > envelope * 0.60
        return info
    finally:
        context.close()


def large(tmp, endpoint, access, secret, mb):
    if shutil.disk_usage(tmp).free < mb * 5_000_000:
        raise ValueError("Insufficient disposable storage")
    settings, sdk, bucket = new_bucket(tmp, endpoint, access, secret)
    owner = tmp / "owner.odrk"
    movie, vtt, duration = synthetic_movie(tmp, mb * 1_000_000)
    source = movie.stat().st_size
    print("Generated", dict(bytes=source, duration=duration), flush=True)
    start = time.monotonic()
    result = cli(
        "encode", movie, "--store", tmp / "store", "--key-out", owner, "--captions", vtt
    )
    obj = tmp / "store" / (result["id"] + ".odrb")
    now = time.monotonic()
    copy = tmp / "original.mp4"
    cli("restore", obj, "--key", owner, "--out", copy)
    end = time.monotonic()
    assert sha256(movie) == sha256(copy)
    print(
        "Stored",
        dict(
            bytes=result["bytes"],
            records=result["records"],
            captionBytes=vtt.stat().st_size,
            encodeSeconds=round(now - start, 2),
            restoreSeconds=round(end - now, 2),
            exact=True,
        ),
        flush=True,
    )
    site = tmp / "site"
    subprocess.run(
        [
            sys.executable,
            "-B",
            ROOT / "viewer/build.py",
            site,
            "--storage-origin",
            endpoint,
        ],
        check=True,
    )
    with running(
        http.server.ThreadingHTTPServer(
            ("127.0.0.1", 0), functools.partial(baseline.Site, directory=str(site))
        )
    ) as watch:
        cors(sdk, bucket, watch)
        args = ["s3", obj, "--key", owner, "--settings", settings, "--watch", watch]
        begin = time.monotonic()
        output = cli(*args, "--upload", "--out", tmp / "separate.link")
        print(
            "S3",
            dict(
                verified=output["verified"],
                uploaded=output["uploaded"],
                elapsed=round(time.monotonic() - begin, 2),
            ),
            flush=True,
        )
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=os.environ.get("CHROME_BIN"))
            play(
                browser,
                watch,
                endpoint,
                (tmp / "separate.link").read_text().strip(),
                obj.stat().st_size,
                owner,
                duration,
            )
            browser.close()
    sdk.close()


def multipart(tmp, endpoint, access, secret):
    """Exercise the real S3 size boundary with a sparse transport test file."""
    from odrm.s3 import put_once, verify, private_bucket
    from botocore.exceptions import ClientError

    size = 5 * 1024**3 + 16384
    if shutil.disk_usage(tmp).free < size * 1.25:
        raise ValueError("Insufficient disposable space")
    _, sdk, bucket = new_bucket(tmp, endpoint, access, secret)
    private_bucket(sdk, bucket)
    origin = "http://127.0.0.1:18493"
    cors(sdk, bucket, origin)
    media = tmp / "sparse.bin"
    with media.open("xb") as out:
        out.write(b"OD" + secrets.token_bytes(4094))
        for at in range(16 * 1024**2, size, 16 * 1024**2):
            out.seek(at)
            out.write(at.to_bytes(8, "big") + secrets.token_bytes(4088))
        out.truncate(size)
    digest = sha256(media)
    target = dict(Bucket=bucket, Key="test-boundary.bin")
    count = 0

    def part(**kwargs):
        nonlocal count
        count += 1

    sdk.meta.events.register("before-call.s3.UploadPart", part)
    print("Starting local multipart", size, flush=True)
    start = time.monotonic()
    put_once(sdk, target, media, size)
    now = time.monotonic()
    assert count == 321
    assert sdk.head_object(**target)["ContentLength"] == size
    print("Parts", count, "uploadSeconds", round(now - start, 2), flush=True)
    grant = sdk.generate_presigned_url("get_object", Params=target, ExpiresIn=900)
    verify(grant, origin, size, digest)
    end = time.monotonic()
    print(
        "Verified anonymous denial, signed range and complete SHA-256 in",
        round(end - now, 2),
        "s",
        flush=True,
    )
    # Force a tiny second part through the very same multipart client. This
    # should fail the completion precondition and abort only that transaction.
    probe = tmp / "duplicate"
    probe.write_bytes(b"probe")
    denied = False
    try:
        with patch("odrm.s3.SINGLE_PUT_LIMIT", 1):
            put_once(sdk, target, probe, probe.stat().st_size)
    except ClientError as exc:
        denied = exc.response["ResponseMetadata"]["HTTPStatusCode"] in (409, 412)
    orphans = sdk.list_multipart_uploads(Bucket=bucket, Prefix=target["Key"]).get(
        "Uploads", []
    )
    print("Unfinished multipart uploads after conflict", len(orphans), flush=True)
    assert not orphans
    intact = sdk.head_object(**target)["ContentLength"] == size
    print(
        "Conditional completion refused", denied, "size preserved", intact, flush=True
    )
    sdk.close()
    assert denied and intact


def main(args):
    with tempfile.TemporaryDirectory(dir=args.tmp) as td:
        tmp = Path(td).resolve()
        with storage(args.rustfs, tmp) as (endpoint, access, secret):
            if args.multipart:
                multipart(tmp, endpoint, access, secret)
            elif args.movie_mb:
                large(tmp, endpoint, access, secret, args.movie_mb)
            else:
                baseline.exercise(tmp, endpoint, access, secret)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rustfs", type=Path, required=True)
    parser.add_argument(
        "--tmp", type=Path, help="Parent directory for disposable files"
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--movie-mb", type=int, choices=(80, 700))
    mode.add_argument("--multipart", action="store_true")
    try:
        main(parser.parse_args())
    except Exception as e:
        import traceback

        print(
            "Failed",
            type(e).__name__,
            [(f.name, f.lineno) for f in traceback.extract_tb(e.__traceback__)][-6:],
        )
        sys.exit(1)
