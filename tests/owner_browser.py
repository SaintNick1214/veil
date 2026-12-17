"""Exercise the local comparison entry point, Admin, worker and clean Watch recipient.

Run on POSIX. The optional RustFS exercise uses only a new disposable container.
No account requests, real credentials, source library changes or external hooks.
"""

from __future__ import annotations

import argparse
import http.server
import json
import os
import secrets
import shlex
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import ExitStack, closing, contextmanager
from pathlib import Path
from unittest.mock import patch

import httpx
from byte_browser import fixture
from byte_checks import ROOT, cli, running
from playwright.sync_api import expect, sync_playwright

from odrm import profiles, s3
from odrm.files import Invalid
from odrm.http import Server


@contextmanager
def owner(launcher, port=None, *, local_dir=None, external=False):
    if not port:
        with closing(socket.socket()) as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
    assert port != 8765
    origin = f"http://127.0.0.1:{port}"
    cmd = (
        [str(launcher.resolve())] if launcher else [sys.executable, "-B", "portable.py"]
    )
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(("CF_", "R2_", "MUX_", "AWS_", "ODRM_"))
        and k not in ("cf_key", "OWNER_ORIGIN")
    }
    with (
        tempfile.TemporaryDirectory() as workspace,
        subprocess.Popen(
            [
                *cmd,
                "--no-browser",
                "--port",
                str(port),
                *(
                    ["--no-local-services"]
                    if external
                    else ["--local-dir", str(Path(local_dir or workspace).resolve())]
                ),
            ],
            cwd=ROOT,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        ) as app,
    ):
        try:
            with httpx.Client(trust_env=False, timeout=1) as api:
                for _ in range(180):
                    assert app.poll() is None
                    try:
                        config = api.get(origin + "/api/config").json()
                        assert config["admin"] and not config["enabled"]
                        break
                    except httpx.HTTPError:
                        time.sleep(0.2)
                else:
                    raise TimeoutError("Owner launch")
            yield origin
        finally:
            if app.poll() is None:
                app.terminate()
            app.wait(timeout=20)


class MockMedia(http.server.BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_GET(self):
        self.server.calls.append(self.path)
        if self.headers.get("Authorization") == "Bearer " + self.server.token:
            responses = {
                "/api/v1/users/me": {
                    "account": {"id": 8},
                    "videoChannels": [{"id": 7}],
                },
            }
        elif self.headers.get("X-Api-Key") == self.server.token:
            responses = {"/api/v3/system/status": {"appName": "Sonarr", "version": "4"}}
        else:
            responses = {
                "/System/Info/Public": {
                    "productName": "Jellyfin Server",
                    "version": "10",
                }
            }
        if self.path not in responses or self.server.reject:
            self.send_error(403, self.server.token)
            return
        data = json.dumps(responses[self.path]).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def local_servers(root, stack):
    original = root / "library" / "input.mp4"
    fixture(original.parent, seconds=2)
    signer = root / "signing.key"
    cli("init-signer", "--out", signer)
    objects = root / "objects"
    player = Server(
        ("127.0.0.1", 0),
        objects,
        signer.read_bytes(),
        "http://127.0.0.1",
        root / "watch",
    )
    watch = f"http://127.0.0.1:{player.server_port}"
    store = Server(("127.0.0.1", 0), objects, signer.read_bytes(), watch)
    storage = f"http://127.0.0.1:{store.server_port}"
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
        stdout=subprocess.DEVNULL,
    )
    player.watch = watch
    stack.enter_context(running(player))
    stack.enter_context(running(store))
    return original, watch, storage


def get_app(page):
    page.click("#openAdmin")
    holder = page.locator("#adminFrame")
    holder.wait_for()
    frame = holder.element_handle().content_frame()
    frame.wait_for_selector(".metrics")
    return frame


def act(frame, which):
    frame.locator('[data-action="' + which + '"]').first.click()


def select(frame, link):
    frame.locator('a[href="#' + link + '"]').first.click()


def fill(frame, fields):
    for name, value in fields.items():
        node = frame.locator(f'#profile [name="{name}"]')
        if isinstance(value, bool):
            node.set_checked(value)
        else:
            node.fill(value)


def submit(frame, pw=None):
    frame.locator('#profile button[type="submit"]').click()
    if pw:
        frame.fill("#answer [name=password]", pw)
        frame.fill("#answer [name=again]", pw)
        frame.click("#continue")
    frame.wait_for_selector(".current")
    frame.wait_for_selector("#profile", state="detached")


def download(page, frame, action, file):
    with page.expect_download() as event:
        act(frame, action)
    assert event.value.suggested_filename == file.name
    event.value.save_as(file)
    return json.loads(file.read_bytes())


def assert_clean(contents, *sensitive):
    assert not any(x and x in contents for x in sensitive), (
        "Unexpected sensitive material"
    )


def worker(root, media, frame, page, paths, secret, remote):
    select(frame, "integrations")
    fill(frame, paths)
    act(frame, "test")
    expect(frame.locator("#formNote")).to_contain_text("No settings changed")
    submit(frame)
    select(frame, "integrations/sonarr")
    fill(
        frame,
        {
            "root": str(media.parent),
            "labels": "demo",
            "endpoint": remote,
            "token": secret,
        },
    )
    submit(frame)
    select(frame, "integrations/radarr")
    fill(frame, {"root": str(media.parent), "labels": "movies, <em>literal</em>"})
    submit(frame)
    expect(frame.locator(".editor .badge.rule")).to_be_visible()
    assert frame.locator(".editor em").count() == 0
    assert "<em>literal</em>" in frame.inner_text(".editor")
    select(frame, "setup")
    config = root / "queue.json"
    doc = download(page, frame, "export", config)
    assert set(doc["sources"]) == {"manual", "sonarr", "radarr"}
    assert_clean(config.read_text(), secret, remote, "token", media.name)
    assert not (Path(paths["owner"]) / "queue.sqlite3").exists()
    duplicate = media.with_name("upgrade.mp4")
    os.link(media, duplicate)
    before = (media.stat().st_mtime_ns, media.stat().st_nlink, media.read_bytes())

    def queue(*args):
        return cli("queue", "--config", config, *args)

    queue("enqueue", media, "--dry-run")
    queue("enqueue", media)
    queue("enqueue", duplicate)
    # A missing source schedules a retry without exposing its name to Admin.
    damaged = media.with_name("private-title.mp4")
    shutil.copyfile(media, damaged)
    queue("enqueue", damaged)
    damaged.unlink()
    select(frame, "jobs")
    expect(frame.locator(".counts strong").first).to_have_text("3")
    # Let the Jobs screen update without a manual refresh.
    queue("work")
    expect(frame.locator(".joblist .badge").filter(has_text="retry")).to_have_count(
        1, timeout=12000
    )
    frame.uncheck("#automatic")
    expect(frame.locator(".joblist .badge").filter(has_text="completed")).to_have_count(
        2
    )
    expect(frame.locator(".joblist .badge").filter(has_text="retry")).to_have_count(1)
    expect(frame.locator(".joblist .badge").filter(has_text="ready")).to_have_count(1)
    assert_clean(frame.inner_text("body"), str(root), secret, "private-title")
    objects = list(Path(paths["store"]).glob("*.odrb"))
    keys = list((Path(paths["owner"]) / "keys").glob("*.odrk"))
    assert len(objects) == len(keys) == 1
    cli("restore", objects[0], "--key", keys[0], "--out", root / "restored.mp4")
    assert (root / "restored.mp4").read_bytes() == media.read_bytes()
    assert before == (
        media.stat().st_mtime_ns,
        media.stat().st_nlink,
        media.read_bytes(),
    )
    report = root / "odrm-diagnostics.json"
    data = download(page, frame, "diagnostics", report)
    assert data["queue"]["totals"] == {"completed": 2, "retry": 1}
    assert_clean(
        report.read_text(),
        str(root),
        secret,
        remote,
        "private-title",
        "odrk",
        "account",
        "token",
    )
    print(
        "Queue export, dry run, two hard links, one exact restore, retry and redacted diagnostics passed",
        flush=True,
    )


def until(page, condition, timeout=50):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if page.evaluate(condition):
            return
        page.wait_for_timeout(100)
    raise AssertionError("Expected playback or comparison state was not reached.")


def user_story(
    page, root, original, origin, watch, storage, service, remote, pw, rejections
):
    page.goto(origin)
    page.wait_for_selector("#verified")
    page.set_input_files("#file", str(original))
    page.click("#previewPlan:enabled")
    until(page, "previewing && !busy")
    page.click("#local:enabled")
    until(page, "api.state?.phase==='ready' && !busy", 120)
    page.wait_for_selector("#verified")
    job = page.evaluate("api.state.id")
    frame = get_app(page)
    select(frame, "destinations/local")
    act(frame, "edit")
    fill(frame, {"watch": watch, "storage": storage, "ttl": "900"})
    act(frame, "test")
    expect(frame.locator("#formNote")).to_contain_text("Range preflight passed")
    submit(frame)
    act(frame, "recheck")
    expect(frame.locator(".editor .badge.verified")).to_be_visible()
    assert not service.calls
    select(frame, "setup")
    transfer = frame.locator(".command pre").inner_text()
    lines = transfer.splitlines()
    assert (
        lines[0] == "umask 077"
        and lines[1] == "odrm encode input.mp4 --store objects --key-out movie.odrk &&"
    )
    args = shlex.split(lines[2])
    assert args == [
        "odrm",
        "share",
        "--key",
        "movie.odrk",
        "--signing-key",
        "signing.key",
        "--watch",
        watch,
        "--storage",
        storage,
        "--ttl",
        "900",
        "--out",
        "watch.link",
    ]
    # No shell. Run just the validated example with temporary absolute output paths.
    cli(
        "encode",
        original,
        "--store",
        root / "objects",
        "--key-out",
        root / "movie.odrk",
    )
    for name in ("movie.odrk", "signing.key", "watch.link"):
        args[args.index(name)] = str(root / name)
    cli(*args[1:])
    select(frame, "destinations")
    select(frame, "destinations/peertube")
    fields = {"endpoint": remote, "channel": "7", "token": service.token}
    fill(frame, fields)
    assert frame.get_attribute('[name="token"]', "type") == "password"
    act(frame, "test")
    expect(frame.locator("#formNote")).to_contain_text("No settings changed")
    assert not frame.locator(".current").count()
    assert service.calls == ["/api/v1/users/me"]
    frame.check("#remember")
    submit(frame, pw)
    act(frame, "default")
    expect(frame.locator(".editor .badge.default")).to_be_visible()
    select(frame, "setup")
    expect(frame.locator("#setupKind")).to_have_value("peertube")
    assert "--settings peertube.odrmprofile" in frame.inner_text(".guide")
    export = root / "peertube.odrmprofile"
    record = download(page, frame, "download", export)
    assert_clean(export.read_text(), service.token, pw, remote)
    with patch.object(profiles.getpass, "getpass", return_value=pw):
        assert s3.settings(export) == {"provider": "peertube", **fields}
    with patch.object(profiles.getpass, "getpass", return_value=pw + "x"):
        try:
            s3.settings(export)
        except Invalid:
            pass
        else:
            raise AssertionError("wrong passphrase accepted")
    try:
        profiles.decode({**record, "kind": "mux"}, pw)
    except Invalid:
        pass
    else:
        raise AssertionError("wrong provider accepted")
    select(frame, "destinations")
    service.reject = True
    act(frame, "recheck")
    expect(frame.locator(".editor .badge.error")).to_be_visible()
    expect(frame.locator("#notice")).to_contain_text("Access denied")
    assert_clean(frame.inner_text("body"), service.token, pw)
    service.reject = False
    act(frame, "recheck")
    expect(frame.locator(".editor .badge.verified")).to_be_visible()
    act(frame, "clear")
    frame.click("#continue")
    expect(frame.locator(".editor .badge.locked")).to_be_visible()
    count = len(service.calls)
    act(frame, "unlock")
    frame.fill("#answer [name=password]", pw + "x")
    frame.click("#continue")
    expect(frame.locator("#formNote")).to_contain_text("Could not unlock")
    assert len(service.calls) == count
    act(frame, "unlock")
    frame.fill("#answer [name=password]", pw)
    frame.click("#continue")
    expect(frame.locator(".editor .badge.verified")).to_be_visible()
    act(frame, "forget")
    frame.click("#continue")
    frame.wait_for_selector('[data-action="forget"]', state="detached")
    count = len(service.calls)
    with page.expect_file_chooser() as picker:
        act(frame, "import")
    picker.value.set_files(export)
    frame.fill("#answer [name=password]", pw)
    frame.click("#continue")
    expect(frame.locator("#notice")).to_contain_text("Review the server")
    assert len(service.calls) == count
    assert frame.input_value("#profile [name=endpoint]") == remote
    frame.check("#remember")
    submit(frame, pw)
    act(frame, "default")
    expect(frame.locator(".editor .badge.default")).to_be_visible()
    assert_clean(
        page.evaluate("JSON.stringify(localStorage)"), pw, service.token, remote
    )
    assert not rejections
    print(
        "Verified local Watch preflight, encrypted browser and CLI interchange, failure recovery and import review",
        flush=True,
    )
    paths = {key: str(root / ("queue-" + key)) for key in ("owner", "store", "inbox")}
    for path in paths.values():
        Path(path).mkdir(mode=0o700)
    paths["root"] = str(original.parent)
    worker(root, original, frame, page, paths, service.token, remote)
    page.set_viewport_size({"width": 390, "height": 844})
    select(frame, "integrations")
    frame.select_option("#mobileChoice", "jellyfin")
    fill(frame, {"endpoint": remote, "maps": str(root / "maps")})
    submit(frame)
    assert frame.evaluate("document.documentElement.scrollWidth<=innerWidth")
    page.set_viewport_size({"width": 1280, "height": 840})
    frame.click("#back")
    page.wait_for_selector("#adminPanel", state="hidden")
    assert page.evaluate("api.state.id") == job and page.is_visible("#verified")
    page.click("#openSettings")
    page.wait_for_selector("#preferences[open]")
    page.click("#preferences .close:enabled")
    page.wait_for_selector("#preferences", state="hidden")
    frame = get_app(page)
    select(frame, "setup")
    expect(frame.locator("#setupKind")).to_have_value("peertube")
    assert not rejections
    print(
        "Verified narrow screen, default, legacy Settings and the same prepared comparison",
        flush=True,
    )


def passphrase_cli(args, password):
    """Pass only to a real interactive getpass prompt. Never echo to test output."""
    import pty
    import select as io_wait
    import termios

    master, slave = pty.openpty()
    try:
        with subprocess.Popen(
            [sys.executable, "-B", "-m", "odrm", *map(str, args)],
            cwd=ROOT,
            start_new_session=True,
            stdin=slave,
            stderr=slave,
            stdout=subprocess.PIPE,
        ) as child:
            try:
                assert io_wait.select([master], [], [], 15)[0]
                prompt = os.read(master, 256)
                assert prompt.endswith(b"Provider passphrase: ")
                assert not termios.tcgetattr(slave)[3] & termios.ECHO
                os.write(master, password.encode() + b"\n")
                result, _ = child.communicate(timeout=60)
                assert child.returncode == 0
                assert_clean(result.decode(), password, "sig=", "#odrm")
                return json.loads(result)
            finally:
                if child.poll() is None:
                    child.kill()
    finally:
        os.close(slave)
        os.close(master)


def check_rustfs(page, root, browser, pw):
    from rustfs_local import disposable

    root = root / "bucket"
    root.mkdir()
    with ExitStack() as stack:
        endpoint, access, secret = stack.enter_context(disposable())
        player = Server(
            ("127.0.0.1", 0),
            root / "none",
            secrets.token_bytes(32),
            "http://127.0.0.1",
            root / "watch",
        )
        watch = f"http://127.0.0.1:{player.server_port}"
        player.watch = watch
        subprocess.run(
            [
                sys.executable,
                "-B",
                ROOT / "viewer/build.py",
                root / "watch",
                "--storage-origin",
                endpoint,
            ],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        stack.enter_context(running(player))
        cfg = {
            "endpoint": endpoint,
            "access_id": access,
            "access_secret": secret,
            "region": "us-east-1",
            "bucket": "private",
            "watch": watch,
        }
        sdk, bucket, _ = s3.client(cfg)
        stack.callback(sdk.close)
        for _ in range(50):
            try:
                sdk.create_bucket(Bucket=bucket)
                break
            except Exception:  # noqa: BLE001 - disposable service still starting
                time.sleep(0.5)
        else:
            raise AssertionError("RustFS startup")
        frame = page.locator("#adminFrame").element_handle().content_frame()
        select(frame, "destinations")
        select(frame, "destinations/s3")
        fill(frame, cfg)
        act(frame, "test")
        expect(frame.locator("#formNote.problem")).to_contain_text("CORS")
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
        act(frame, "test")
        expect(frame.locator("#formNote")).to_contain_text("CORS verified")
        frame.check("#remember")
        submit(frame, pw)
        act(frame, "default")
        expect(frame.locator(".editor .badge.default")).to_be_visible()
        select(frame, "setup")
        expect(frame.locator("#setupKind")).to_have_value("s3")
        export = root / "s3.odrmprofile"
        download(page, frame, "download", export)
        assert_clean(
            export.read_text()
            + page.evaluate("JSON.stringify(localStorage)")
            + frame.inner_text("body"),
            access,
            secret,
            pw,
        )
        assert sdk.list_objects_v2(Bucket=bucket)["KeyCount"] == 0
        movie = root / "movie.odrk"
        info = cli(
            "encode",
            root.parent / "library" / "input.mp4",
            "--store",
            root / "objects",
            "--key-out",
            movie,
        )
        obj = root / "objects" / (info["id"] + ".odrb")
        args = shlex.split(frame.locator(".command pre").last.inner_text())
        assert args == [
            "odrm",
            "s3",
            "objects/OBJECT_ID.odrb",
            "--settings",
            export.name,
            "--key",
            movie.name,
            "--watch",
            watch,
            "--upload",
            "--out",
            "watch.link",
        ]
        for x in (export, movie, root / "watch.link"):
            args[args.index(x.name)] = x
        args[2] = obj
        result = passphrase_cli(args[1:], pw)
        assert (
            result["verified"]
            and result["bytes"] == obj.stat().st_size
            and result["access"] == "separate-key"
        )
        assert sdk.list_objects_v2(Bucket=bucket)["KeyCount"] == 1
        clean_watch(browser, root, watch)
        print(
            "Disposable RustFS CORS denial, read-only checks, encrypted profile, signed range and verified delivery passed",
            flush=True,
        )


def clean_watch(browser, root, watch):
    context = browser.new_context()
    try:
        page = context.new_page()
        page.goto(watch)
        page.fill("#link", (root / "watch.link").read_text().strip())
        page.click("#form button")
        page.wait_for_selector("#keyForm")
        page.set_input_files("#viewFile", str(root / "movie.odrk"))
        until(page, "movie.videoWidth===1280 && movie.readyState>=2", 25)
        assert not page.evaluate("location.hash")
        print(
            "Clean Watch recipient opened the Setup link with a separate key",
            flush=True,
        )
    finally:
        context.close()


def exercise(root, launcher, rustfs):
    with ExitStack() as stack:
        service = http.server.ThreadingHTTPServer(("127.0.0.1", 0), MockMedia)
        service.calls = []
        service.token = secrets.token_hex(22)
        service.reject = False
        pw = secrets.token_urlsafe(25)
        remote = stack.enter_context(running(service))
        media, watch, storage = local_servers(root, stack)
        origin = stack.enter_context(owner(launcher))
        playwright = stack.enter_context(sync_playwright())
        browser = playwright.chromium.launch(
            executable_path=os.getenv("CHROME_BIN") or shutil.which("chromium"),
            args=["--disable-background-networking", "--use-mock-keychain"],
        )
        stack.callback(browser.close)
        page = browser.new_page(
            viewport={"width": 1280, "height": 840},
            accept_downloads=True,
            reduced_motion="reduce",
        )
        page.set_default_timeout(10000)
        problems = []

        def audit(route):
            r = route.request
            if r.url.startswith("blob:"):
                return route.continue_()
            if not r.url.startswith(origin + "/") or r.url.endswith(
                ("/api/send", "/api/stream", "/api/check", "/api/share")
            ):
                problems.append("unexpected browser request")
                return route.abort()
            if pw.encode() in (r.post_data_buffer or b"") or service.token in r.url:
                problems.append("secret on wire")
            return route.continue_()

        page.route("**/*", audit)
        page.on("pageerror", lambda err: problems.append(err.name))
        page.on(
            "console",
            lambda message: (
                problems.append("console")
                if service.token in message.text or pw in message.text
                else None
            ),
        )
        user_story(
            page, root, media, origin, watch, storage, service, remote, pw, problems
        )
        clean_watch(browser, root, watch)
        if rustfs:
            check_rustfs(page, root, browser, pw)
        assert not problems


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--launcher", type=Path)
    parser.add_argument("--rustfs", action="store_true")
    args = parser.parse_args()
    if os.name != "posix":
        raise SystemExit("Requires a POSIX queue worker.")
    with tempfile.TemporaryDirectory() as tmp:
        exercise(Path(tmp).resolve(), args.launcher, args.rustfs)


if __name__ == "__main__":
    main()
