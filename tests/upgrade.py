"""Test both directions between an earlier trusted source checkout and VEIL.

Both checkouts must have their own Watch assets and compiled Grid helper.
Uses disposable, generated media and isolated browser profiles on loopback.
"""

from __future__ import annotations

import argparse
import errno
import hashlib
import http.client
import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import closing, contextmanager
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from byte_checks import ROOT, running
from playwright.sync_api import Error, sync_playwright

from odrm.http import Server
from odrm.profiles import decode


def clean_env():
    return {
        k: v
        for k, v in os.environ.items()
        if k not in ("cf_key", "OWNER_ORIGIN", "PORT")
        and not k.startswith(("ODRM_", "AWS_", "CF_", "MUX_", "R2_"))
    }


def cli(tree, *args, config=None):
    env = clean_env()
    if config:
        env["ODRM_QUEUE_CONFIG"] = str(config)
    result = subprocess.run(
        [sys.executable, "-B", "-m", "odrm", *args],
        cwd=tree,
        env=env,
        capture_output=True,
        check=False,
        timeout=120,
    )
    assert result.returncode == 0, f"CLI command failed: {args[0]}"
    assert all(
        k not in result.stdout + result.stderr for k in (b"ODRK2.", b"sig=", b"#odrm=")
    )
    return json.loads(result.stdout)


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def launch(tree, port, workspace):
    return subprocess.Popen(
        [
            sys.executable,
            "-B",
            "portable.py",
            "--no-browser",
            "--port",
            str(port),
            "--local-dir",
            workspace,
        ],
        cwd=tree,
        env=clean_env(),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )


@contextmanager
def owner(tree, port, workspace):
    origin = f"http://127.0.0.1:{port}"
    app = launch(tree, port, workspace)
    try:
        with httpx.Client(trust_env=False, timeout=1) as api:
            for _ in range(140):
                if app.poll() is not None:
                    _, detail = app.communicate(timeout=3)
                    raise AssertionError(
                        "Owner port occupied"
                        if b"port is in use" in detail
                        else "Owner startup failed"
                    )
                try:
                    settings = api.get(origin + "/api/config").json()
                    assert settings["admin"] and not settings["enabled"]
                    break
                except httpx.HTTPError:
                    time.sleep(0.12)
            else:
                raise TimeoutError("Owner startup")
        yield origin
    finally:
        if app.poll() is None:
            app.terminate()
        try:
            app.communicate(timeout=12)
        except subprocess.TimeoutExpired:
            app.kill()
            app.wait()
            raise


def restart(workspace):
    """An occupied port must stay exclusive, even when a quick restart is supported."""
    port = free_port()
    with closing(http.client.HTTPConnection("127.0.0.1", port, timeout=3)) as client:
        with owner(ROOT, port, workspace):
            duplicate = launch(ROOT, port, workspace)
            try:
                _, err = duplicate.communicate(timeout=10)
                assert duplicate.returncode != 0 and b"port is in use" in err
            finally:
                if duplicate.poll() is None:
                    duplicate.terminate()
                    duplicate.wait(timeout=5)
            client.request("GET", "/api/config")
            reply = client.getresponse()
            reply.read()
            assert reply.status == 200
        assert client.sock and client.sock.recv(1) == b""
    with owner(ROOT, port, workspace):
        pass
    print(
        "Duplicate listener refused. Immediate restart on the same port passed.",
        flush=True,
    )


def wait(page, expression):
    for _ in range(600):
        if page.evaluate(expression):
            return
        page.wait_for_timeout(100)
    raise AssertionError("Expected browser state was not reached")


def download(page, action, destination):
    with page.expect_download(timeout=30000) as pending:
        page.click(action)
    pending.value.save_as(destination)


@contextmanager
def desktop(pw, tree, port, folder, profile):
    with (
        owner(tree, port, folder / "playback") as origin,
        pw.chromium.launch_persistent_context(
            profile,
            executable_path=os.getenv("CHROME_BIN"),
            accept_downloads=True,
            args=["--disable-background-networking", "--use-mock-keychain"],
        ) as context,
    ):
        problems = []

        def guard(route):
            if route.request.url.startswith((origin + "/", "blob:", "data:")):
                return route.continue_()
            problems.append("external access")
            return route.abort()

        context.route("**/*", guard)
        page = context.pages[0]
        page.set_default_timeout(20000)
        page.goto(origin)
        page.wait_for_selector("#verified")
        assert not page.evaluate("api.config.enabled")
        yield page
        assert not problems


def make_archives(page, folder, movie, password):
    page.click("#keyButton")
    page.wait_for_selector("#generateKey:enabled")
    page.fill("#keyPass", password)
    page.fill("#keyAgain", password)
    page.click("#generateKey")
    wait(page, "!!Vault.id")
    download(page, "#exportKey", folder / "backup.odrmkey")
    page.click("#preferences .close")
    page.set_input_files("#file", movie)
    wait(page, "!!selected && ready && !busy")
    assert page.input_value("#resolution") == "original"
    page.click("#previewPlan")
    wait(page, "!busy && !document.querySelector('#preflightTag').hidden")
    download(page, "#exportLocal", folder / "direct.odrm")
    wait(page, "!busy")
    page.click("#local")
    wait(page, "!busy && !document.querySelector('#saveMovie').hidden")
    download(page, "#saveMovie", folder / "recovered.odrm")
    assert (folder / "direct.odrm").read_bytes()[:4] == b"ODR5"
    assert (folder / "recovered.odrm").read_bytes()[:4] == b"ODR4"
    # Exercise the actual connection and Admin export formats without any provider call.
    token = secrets.token_urlsafe(32)
    records = page.evaluate(
        """async ([pass,token])=>[
      await MovieCrypto.sealConnection('b'.repeat(32),token,pass),
      await MovieCrypto.sealProfile('s3',{endpoint:'https://store.example.org',region:'auto',
        bucket:'synthetic', access_id:'example',access_secret:token},pass)
    ]""",
        [password, token],
    )
    assert token not in json.dumps(records)
    assert decode(records[0], password)["token"] == token
    assert decode(records[1], password)["access_secret"] == token
    return records


def open_archives(page, folder, password, records, original, imported):
    page.click("#keyButton")
    if imported:
        page.wait_for_selector("#generateKey:enabled")
        page.set_input_files("#keyFile", folder / "backup.odrmkey")
    page.wait_for_selector("#unlockKey:enabled")
    page.fill("#keyPass", password)
    page.click("#unlockKey")
    page.wait_for_selector("#openMovie:enabled")
    assert page.evaluate(
        """async ([a,b,pass])=>{
        const x=await MovieCrypto.openConnection(a,pass), y=await MovieCrypto.openProfile('s3',b,pass)
        return x.token===y.access_secret && x.account==='b'.repeat(32) && !Vault.key.extractable
    }""",
        [*records, password],
    )
    # Inspect only the blob handed to the video element. The owner CSP forbids
    # fetching a blob URL, even in a synthetic test. Preserve that restriction.
    page.evaluate("""()=>{
        const create=URL.createObjectURL.bind(URL)
        window.movieDigests=new Map()
        URL.createObjectURL=b=>{
            const url=create(b)
            if (b instanceof Blob) movieDigests.set(url,b.arrayBuffer().then(buf=>crypto.subtle.digest('SHA-256',buf)))
            return url
        }
    }""")
    for i, basename in enumerate(("direct", "recovered")):
        if i:
            page.click("#keyButton")
            page.wait_for_selector("#openMovie:enabled")
        page.set_input_files("#movieFile", folder / (basename + ".odrm"))
        page.wait_for_selector("#playSaved")
        assert page.evaluate(
            """async expected=>{
            const v=document.getElementById('savedPlayback')
            const hash=await movieDigests.get(v.src)
            return v.videoWidth===512 && Array.from(new Uint8Array(hash),b=>b.toString(16).padStart(2,'0')).join('')===expected
        }""",
            original,
        )
        page.click("#playSaved .close")
        print(
            basename,
            "using",
            "backup" if imported else "retained key",
            "passed",
            flush=True,
        )


def wait_for_old_listener(port):
    """Older Linux launchers require the last connection's TIME_WAIT to finish."""
    if sys.platform != "linux":
        return
    started = time.monotonic()
    while True:
        with socket.socket() as probe:
            try:
                probe.bind(("127.0.0.1", port))
            except OSError as exc:
                if exc.errno != errno.EADDRINUSE or time.monotonic() - started > 80:
                    raise
            else:
                break
        time.sleep(0.5)
    print(
        "Upgrade port ready after",
        round(time.monotonic() - started, 1),
        "s",
        flush=True,
    )


def archives(pw, src, dst, folder, movie):
    port = free_port()
    password = secrets.token_urlsafe(26)
    profile = folder / "profile"
    with desktop(pw, src, port, folder, profile) as page:
        records = make_archives(page, folder, movie, password)
    signing = folder / "playback/signing.key"
    before = signing.read_bytes()
    original = hashlib.sha256(movie.read_bytes()).hexdigest()
    wait_for_old_listener(port)
    for clean in (False, True):
        with desktop(
            pw,
            dst,
            free_port() if clean else port,
            folder,
            folder / "new-profile" if clean else profile,
        ) as page:
            open_archives(page, folder, password, records, original, clean)
        assert signing.read_bytes() == before
    print(
        "ODR4 and ODR5 matched SHA-256 with persisted and imported keys. Encrypted profiles and signer passed.",
        flush=True,
    )


def object_links(pw, src, dst, folder, movie):
    key, signer = folder / "private/movie.odrk", folder / "private/signing.key"
    store = folder / "objects"
    cc = folder / "profile.vtt"
    cc.write_text(
        "WEBVTT\n\n00:00:00.000 --> 00:00:01.200\nFirst\n\n00:00:01.300 --> 00:00:03.000\nSecond\n"
    )
    cli(src, "encode", movie, "--key-out", key, "--store", store, "--captions", cc)
    cli(src, "init-signer", "--out", signer)
    (obj,) = store.glob("*.odrb")
    for source, flags in ((movie, []), (cc, ["--track", "vtt"])):
        restored = folder / ("restored" + source.suffix)
        cli(dst, "restore", obj, "--key", key, *flags, "--out", restored)
        assert restored.read_bytes() == source.read_bytes()
    viewer = folder / "watch"
    subprocess.run(
        [sys.executable, dst / "viewer/build.py", viewer],
        check=True,
        capture_output=True,
    )
    port = free_port()
    origin = f"http://127.0.0.1:{port}"
    with running(
        Server(("127.0.0.1", port), store, signer.read_bytes(), origin, viewer)
    ):
        browser = pw.chromium.launch(executable_path=os.getenv("CHROME_BIN"))
        try:
            for mode in ("included", "separate"):
                path = folder / (mode + ".link")
                cli(
                    src,
                    "share",
                    "--watch",
                    origin,
                    "--key",
                    key,
                    "--signing-key",
                    signer,
                    "--out",
                    path,
                    *(["--include-key"] if mode == "included" else []),
                )
                with browser.new_context() as ctx:
                    page = ctx.new_page()
                    page.set_default_timeout(15000)
                    page.evaluate("(s)=>location.assign(s)", path.read_text().strip())
                    if mode == "separate":
                        page.locator("#viewKey").wait_for(state="visible")
                        page.set_input_files("#viewFile", key)
                    page.locator("#movie").wait_for(state="visible")
                    assert not urlsplit(page.url).fragment
                    page.evaluate(
                        "async()=>{movie.muted=true;movie.textTracks[0].mode='showing';await movie.play()}"
                    )
                    wait(
                        page,
                        "movie.currentTime>.1 && movie.textTracks[0].activeCues?.[0]?.text==='First'",
                    )
                    page.evaluate("movie.currentTime=1.55")
                    wait(
                        page,
                        "!movie.seeking && movie.currentTime>1.7 && movie.textTracks[0].activeCues?.[0]?.text==='Second'",
                    )
                    assert page.evaluate(
                        "movie.videoWidth===512 && movie.webkitAudioDecodedByteCount>0"
                    )
        finally:
            browser.close()
    print(
        "ODRB and WebVTT restored exactly. Both share modes, audio, seek and two cues passed.",
        flush=True,
    )


def pending(src, dst, folder, movie):
    config = folder / "queue.json"
    media = folder / "library"
    paths = {name: str(folder / name) for name in ("store", "inbox", "owner")}
    for folder_path in paths.values():
        Path(folder_path).mkdir(mode=0o700)
    media.mkdir()
    source = media / "sample.mp4"
    source.write_bytes(movie.read_bytes())
    config.write_text(
        json.dumps({**paths, "sources": {"manual": {"root": str(media)}}})
    )
    cli(src, "queue", "enqueue", source, config=config)
    assert cli(src, "queue", "status", config=config)["inbox"] == 1
    cli(dst, "queue", "work", config=config)
    index = folder / "owner/index.odrmindex"
    cli(dst, "queue", "index", "--out", index, config=config)
    (item,) = json.loads(index.read_text())["items"]
    out = folder / "verified.mp4"
    cli(
        dst,
        "restore",
        folder / "store" / item["object"],
        "--key",
        folder / "owner" / item["keyFile"],
        "--out",
        out,
    )
    assert out.read_bytes() == source.read_bytes() == movie.read_bytes()
    print("Pending inbox entry processed. Indexed object restored exactly.", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--previous",
        type=Path,
        required=True,
        help="Trusted prepared source tree for the earlier release",
    )
    earlier = parser.parse_args().previous.resolve()
    for tree in (earlier, ROOT):
        if (
            not (tree / "tools/odrm-grid").is_file()
            or not (tree / "node_modules").is_dir()
        ):
            parser.error(
                "Build the Grid helper and install npm dependencies in both trees first."
            )
    if not __debug__ or os.name != "posix" or os.getuid() == 0:
        parser.error("Use an unprivileged POSIX account with assertions enabled.")
    os.umask(0o077)
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        root = Path(tmp).resolve()
        movie = root / "synthetic.mp4"
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-loglevel",
                "error",
                "-f",
                "lavfi",
                "-i",
                "testsrc2=size=512x288:rate=24:d=3",
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=350:duration=3",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-movflags",
                "+faststart",
                movie,
            ],
            check=True,
        )
        restart(root / "restart")
        for label, source, dest in (
            ("Upgrade", earlier, ROOT),
            ("Rollback", ROOT, earlier),
        ):
            print(label, flush=True)
            folder = root / label
            folder.mkdir()
            object_links(pw, source, dest, folder, movie)
            pending(source, dest, folder, movie)
            archives(pw, source, dest, folder, movie)


if __name__ == "__main__":
    try:
        main()
    except Error as err:
        import traceback

        lines = [
            str(f.lineno)
            for f in traceback.extract_tb(err.__traceback__)
            if Path(f.filename).name == "upgrade.py"
        ]
        print(
            "Check at",
            ", ".join(lines),
            "failed with",
            type(err).__name__,
            file=sys.stderr,
        )
        # A browser diagnostic can include a bearer link. Keep it out of the report.
        sys.exit(
            "Browser playback check failed. Verify setup, codecs and local storage."
        )
