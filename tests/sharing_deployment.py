"""Exercise a disposable, loopback-only TLS deployment with real Compose services."""

import argparse
import contextlib
import os
import secrets
import shutil
import signal
import socket
import sqlite3
import ssl
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

import httpx
from selenium import webdriver
from selenium.webdriver.firefox.service import Service
from selenium.webdriver.chrome.service import Service as ChromeService
from sharing_browser import EXT, PYTHON, ROOT, browser, small_fixture
from sharing_export import Owner, find, second_publisher, surface_driver, wait

from grants.store import MIGRATIONS

HOST = "127.0.0.1"


def run(*args, env=None):
    result = subprocess.run(args, cwd=ROOT, env=env, check=True, stdout=subprocess.PIPE)
    return result.stdout


def clean(log):
    assert not any(
        value in log
        for value in (
            b"VEIL1 ",
            b"ODRK2.",
            b"Bearer ",
            b"veil://grant",
            b"#odrm=",
            b"&sig=",
        )
    ), "Sensitive output in service logs"


@contextlib.contextmanager
def daemon(*args, env=None):
    with subprocess.Popen(
        args,
        cwd=ROOT,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    ) as child:
        try:
            yield child
        finally:
            if child.poll() is None:
                child.send_signal(signal.SIGTERM)
            log = child.communicate(timeout=15)[1]
        clean(log)
        if child.returncode not in (0, -signal.SIGTERM):
            print("Listener startup failed with exit code", child.returncode)


def tls(root, *, local_names=()):
    ca, cert, key = root / "ca.crt", root / "loopback.crt", root / "loopback.key"

    def openssl(*args):
        subprocess.run(["openssl", *args], cwd=root, check=True, stderr=subprocess.PIPE)

    openssl(
        "req",
        "-new",
        "-x509",
        "-nodes",
        "-newkey",
        "rsa:2048",
        "-days",
        "1",
        "-subj",
        "/CN=VEIL disposable test CA",
        "-addext",
        "basicConstraints=critical,CA:TRUE",
        "-addext",
        "keyUsage=critical,keyCertSign,cRLSign",
        "-addext",
        "subjectKeyIdentifier=hash",
        "-keyout",
        "ca.key",
        "-out",
        ca,
    )
    openssl(
        "req",
        "-new",
        "-nodes",
        "-newkey",
        "rsa:2048",
        "-subj",
        "/CN=localhost",
        "-keyout",
        key,
        "-out",
        "local.csr",
    )
    (root / "ext").write_text(
        "subjectAltName=IP:127.0.0.1"
        + "".join(",DNS:" + name for name in local_names)
        + "\nbasicConstraints=critical,CA:FALSE\n"
        "keyUsage=critical,digitalSignature,keyEncipherment\nextendedKeyUsage=serverAuth\n"
        "subjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid:always\n"
    )
    openssl(
        "x509",
        "-req",
        "-in",
        "local.csr",
        "-CA",
        ca,
        "-CAkey",
        "ca.key",
        "-CAcreateserial",
        "-days",
        "1",
        "-extfile",
        "ext",
        "-out",
        cert,
    )
    (root / "ca.key").unlink()
    return ca, cert, key


def trust(profile, ca):
    profile.mkdir()
    db = "sql:" + str(profile)
    run("certutil", "-N", "--empty-password", "-d", db)
    run("certutil", "-A", "-d", db, "-n", "VEIL disposable CA", "-t", "C,,", "-i", ca)


@contextlib.contextmanager
def firefox(binary, profile, ca, *, download=None, extension=None):
    trust(profile, ca)
    opts = webdriver.FirefoxOptions()
    opts.binary_location = str(binary)
    opts.accept_insecure_certs = False
    for arg in ["-headless", "-profile", str(profile), "--width=1360", "--height=1000"]:
        opts.add_argument(arg)
    opts.set_preference("signon.rememberSignons", False)
    if download:
        opts.set_preference("browser.download.folderList", 2)
        opts.set_preference("browser.download.dir", str(download))
        opts.set_preference("browser.helperApps.neverAsk.saveToDisk", "video/mp4")
    service = Service(
        executable_path=shutil.which("geckodriver"),
        service_args=["--allow-system-access"] if extension else [],
    )
    with webdriver.Firefox(options=opts, service=service) as d:
        assert d.capabilities["acceptInsecureCerts"] is False
        d.set_page_load_timeout(25)
        if extension:
            assert (
                d.install_addon(str(next(extension.glob("*.xpi"))), temporary=True)
                == "private-player@veil.invalid"
            )
        yield d


def chrome_home(profile, ca):
    # Both NSS database locations are scoped to the temporary child HOME.
    home = profile.with_suffix(".home")
    for directory in (".pki", ".local/share/pki"):
        parent = home / directory
        parent.mkdir(parents=True)
        trust(parent / "nssdb", ca)
    return home


@contextlib.contextmanager
def chrome_watch(binary, profile, ca):
    home = chrome_home(profile, ca)
    options = webdriver.ChromeOptions()
    options.binary_location = str(binary)
    options.accept_insecure_certs = False
    for flag in (
        "--headless=new",
        "--no-first-run",
        "--disable-background-networking",
        "--no-default-browser-check",
        "--user-data-dir=" + str(profile),
    ):
        options.add_argument(flag)
    options.add_experimental_option(
        "prefs",
        {
            "credentials_enable_service": False,
            "profile.password_manager_enabled": False,
        },
    )
    service = ChromeService(
        executable_path=shutil.which("chromedriver"),
        env={**os.environ, "HOME": str(home)},
    )
    with webdriver.Chrome(options=options, service=service) as d:
        assert d.capabilities["acceptInsecureCerts"] is False
        flags = d.execute_cdp_cmd("Browser.getBrowserCommandLine", {})["arguments"]
        assert not any(
            "ignore-certificate" in f
            or f in ("--disable-web-security", "--no-sandbox")
            or f.startswith("--autoplay-policy")
            for f in flags
        )
        d.set_page_load_timeout(25)
        yield d


def endpoints():
    with contextlib.ExitStack() as stack:
        sockets = [stack.enter_context(socket.socket()) for _ in range(9)]
        for sock in sockets:
            sock.bind((HOST, 0))
        return [str(sock.getsockname()[1]) for sock in sockets]


class Deployment:
    def __init__(self, root):
        self.root = root
        self.ca, self.cert, self.key = tls(root)
        self.store = root / "media"
        self.private = root / "issuer"
        self.token = root / "owner.key"
        self.project = "veiltest" + secrets.token_hex(6)
        admin, preview, watch, issuer, store, web, upstream, media, number = endpoints()
        self.second = int(number)
        self.mirror = "https://127.0.0.1:" + number
        self.admin_port, self.preview_port = admin, preview
        self.admin, self.preview, self.watch, self.issuer, self.storage = [
            "https://" + HOST + ":" + p for p in [admin, preview, watch, issuer, store]
        ]
        self.env = {
            k: v
            for k, v in os.environ.items()
            if k
            in {
                "HOME",
                "PATH",
                "USER",
                "TMPDIR",
                "LANG",
                "DOCKER_CONTEXT",
                "DOCKER_CONFIG",
            }
        }
        self.env.update(
            ODRM_HOME=str(self.store),
            GRANT_HOME=str(self.private),
            VEIL_ISSUER=self.issuer,
            WATCH_ORIGIN=self.watch,
            STORE_ORIGIN=self.storage,
            GRANT_PORT=upstream,
            WATCH_PORT=web,
            STORE_PORT=media,
            ODRM_UID=str(os.getuid()),
            ODRM_GID=str(os.getgid()),
            COMPOSE_PROGRESS="quiet",
        )
        self.nginx(issuer, upstream, [(watch, web), (store, media)])
        self.context = ssl.create_default_context(cafile=self.ca)

    def compose(self, *args):
        return run(
            "docker",
            "compose",
            "--env-file",
            os.devnull,
            "-p",
            self.project,
            "-f",
            "compose.yaml",
            "-f",
            "compose.grants.yaml",
            *args,
            env=self.env,
        )

    def cli(self, action, *args, home=None):
        base = home or self.private
        return run(
            PYTHON,
            "-m",
            "grants",
            action,
            "--issuer",
            self.issuer,
            "--master",
            base / "master.key",
            "--data",
            base / "data",
            *args,
        )

    def nginx(self, issuer, upstream, origins):
        conf = (ROOT / "deploy/grants-nginx.conf").read_text()
        conf = (
            conf.replace("listen 443 ssl;", f"listen 127.0.0.1:{issuer} ssl;")
            .replace("Host grants.example.org;", f"Host 127.0.0.1:{issuer};")
            .replace("grants.example.org", "127.0.0.1")
            .replace("/etc/tls/fullchain.pem", f'"{self.cert}"')
            .replace("/etc/tls/privkey.pem", f'"{self.key}"')
            .replace("127.0.0.1:8912", f"127.0.0.1:{upstream}")
        )
        for front, backend in origins:
            conf += f"""
            server {{
                listen 127.0.0.1:{front} ssl;
                server_name 127.0.0.1;
                ssl_certificate "{self.cert}";
                ssl_certificate_key "{self.key}";
                ssl_protocols TLSv1.2 TLSv1.3;
                if ($http_host != 127.0.0.1:{front}) {{ return 403; }}
                location / {{
                    proxy_cache off;
                    proxy_buffering off;
                    proxy_set_header Host $http_host;
                    proxy_pass http://127.0.0.1:{backend};
                }}
            }}
            """
        (self.root / "logs").mkdir()
        (self.root / "nginx.conf").write_text(
            "daemon off; master_process off; pid nginx.pid; error_log /dev/null; events {} http {\n"
            "access_log off; client_body_temp_path body; proxy_temp_path proxy;\n"
            "fastcgi_temp_path fastcgi; uwsgi_temp_path uwsgi; scgi_temp_path scgi;\n"
            + conf
            + "}\n"
        )

    def ready(self, url, status=200):
        with httpx.Client(verify=self.context, trust_env=False, timeout=1) as client:
            for _ in range(50):
                try:
                    response = client.get(url)
                    if response.status_code == status:
                        return response
                    reason = response.status_code
                except httpx.TransportError as err:
                    reason = str(err)
                time.sleep(0.15)
        print(self.compose("ps", "-a", "--format", "{{.Service}} {{.Status}}").decode())
        raise RuntimeError(f"No valid HTTPS response from {url}, {reason}")

    def check(self):
        assert self.ready(self.issuer + "/v1/info").json() == {
            "v": 1,
            "issuer": self.issuer,
        }

    def version(self, *, upgrade=False):
        with contextlib.closing(
            sqlite3.connect(self.private / "data/grants.sqlite3")
        ) as db:
            assert db.execute("PRAGMA user_version").fetchone()[0] == len(MIGRATIONS)
            if upgrade:
                # Build a previous-version fixture only in this empty test deployment.
                assert db.execute("SELECT COUNT(*) FROM assets").fetchone() == (0,)
                db.execute("ALTER TABLE invites DROP COLUMN frame_origins")
                db.execute("DROP TABLE jellyfin_items")
                db.execute("ALTER TABLE assets DROP COLUMN locator")
                db.execute("ALTER TABLE devices DROP COLUMN last_issued")
                db.execute("ALTER TABLE audit DROP COLUMN device")
                db.execute("DROP INDEX device_challenges")
                db.execute("DROP INDEX grants_by_collection")
                db.execute("PRAGMA user_version=1")
                db.commit()

    @contextlib.contextmanager
    def online(self):
        self.private.mkdir()
        for subdir in ("objects", "signing"):
            (self.store / subdir).mkdir(parents=True)
        self.cli("init")
        run(
            PYTHON,
            "-m",
            "grants",
            "token",
            "--out",
            self.token,
            "--verifier",
            self.private / "owner.verifier",
        )
        self.version(upgrade=True)
        print("Building isolated Compose project", self.project, flush=True)
        try:
            self.compose("build", "watch", "grants", "signer", "store")
            self.compose("run", "--rm", "--no-deps", "signer")
            self.compose("up", "--no-build", "-d", "watch", "grants", "store")
            with (
                daemon(
                    "nginx",
                    "-p",
                    str(self.root) + "/",
                    "-e",
                    "stderr",
                    "-c",
                    self.root / "nginx.conf",
                ),
                daemon(
                    PYTHON,
                    "-m",
                    "owner_deployment",
                    "--home",
                    self.store,
                    "--watch",
                    self.watch,
                    "--storage",
                    self.storage,
                    "--issuer",
                    self.issuer,
                    "--issuer-ca",
                    self.ca,
                    "--cert",
                    self.cert,
                    "--key",
                    self.key,
                    "--port",
                    self.admin_port,
                    "--preview-port",
                    self.preview_port,
                    env=self.env,
                ),
            ):
                self.check()
                self.version()
                self.ready(self.admin + "/admin")
                assert self.issuer in self.ready(self.watch + "/stores.js").text
                try:
                    httpx.get(self.issuer + "/v1/info", trust_env=False)
                except httpx.ConnectError as err:
                    assert "CERTIFICATE_VERIFY_FAILED" in str(err)
                else:
                    raise AssertionError("Unexpected trust outside test CA")
                assert (
                    httpx.get(
                        self.admin + "/admin",
                        headers={"X-Forwarded-For": HOST},
                        verify=self.context,
                        trust_env=False,
                    ).status_code
                    == 404
                )
                self.ready(self.storage + "/", status=404)
                print(
                    "Verified private TLS, origin isolation and schema upgrade",
                    flush=True,
                )
                yield
        finally:
            try:
                logs = self.compose("logs", "--no-color")
                clean(logs)
                assert self.token.read_bytes().strip() not in logs
                if b"Address already in use" in logs:
                    print("Upstream port still in use")
                if b"Check private paths" in logs:
                    print(
                        "Issuer rejected bind mount permissions or database configuration"
                    )
            finally:
                self.compose(
                    "--profile", "tools", "down", "--rmi", "local", "--timeout", "5"
                )

    def cycle(self, watch, owner):
        self.compose("stop", "grants")
        owner.el('[data-sharing="status"]').click()
        wait(owner.d, lambda: "unreachable" in owner.el("#notice").text)
        watch.denied("unreachable")
        print("Admin reported issuer outage and Watch denied a new session", flush=True)
        backup = self.root / "backup"
        shutil.copytree(self.private, backup)
        self.cli("check", home=backup)
        self.cli("rotate", "--new-master", self.private / "next.key")
        (self.private / "master.key").rename(self.private / "old.key")
        (self.private / "next.key").rename(self.private / "master.key")
        self.cli("check")
        self.compose("up", "-d", "--no-build", "--force-recreate", "grants")
        self.check()
        print("Verifying playback after rotation", flush=True)
        watch.play()
        self.compose("restart", "--timeout", "3", "grants", "store", "watch")
        self.check()
        self.ready(self.watch)
        print("Verifying playback after restarting all services", flush=True)
        self.ready(self.storage + "/", status=404)
        watch.play()
        print(
            "Watch fails closed offline and plays after rotation and restart",
            flush=True,
        )

    def restore(self, watch):
        self.compose("stop", "grants")
        restored = self.root / "restore"
        shutil.copytree(self.root / "backup", restored)
        self.cli("check", home=restored)
        self.cli("quarantine", home=restored)
        self.env["GRANT_HOME"] = str(restored)
        self.compose("up", "-d", "--no-build", "--force-recreate", "grants")
        self.check()
        watch.denied("Access denied")
        with contextlib.closing(
            sqlite3.connect(restored / "data/grants.sqlite3")
        ) as db:
            assert db.execute(
                "SELECT count(*) FROM assets WHERE locator IS NULL"
            ).fetchone() == (1,)
            for table in ("grants", "devices", "invites"):
                assert db.execute(
                    f"SELECT count(*) FROM {table} WHERE revoked IS NULL"
                ).fetchone() == (0,)
        print(
            "Pre-revocation backup restored offline and quarantined, old device denied",
            flush=True,
        )


class Watch:
    def __init__(self, d, url, code):
        self.d = d
        self.url = url + "/"
        d.get(self.url)
        assert d.execute_script("return isSecureContext")
        wait(d, lambda: find(d, "#deviceInvite").is_displayed())
        find(d, "#deviceInvite").send_keys(code)
        find(d, "#deviceJoin").click()
        wait(d, lambda: "Device enrolled" in find(d, "#deviceNote").text)
        assert code not in d.page_source and not find(d, "#deviceInvite").get_property(
            "value"
        )
        assert d.current_url == self.url
        # A second submission must not create a second device.
        find(d, "#deviceInvite").send_keys(code)
        find(d, "#deviceJoin").click()
        wait(d, lambda: "already used" in find(d, "#deviceNote").text)
        assert len(d.find_elements("css selector", "#deviceChoice option")) == 1
        self.play()
        self.seek()

    def open(self):
        d = self.d
        d.get(self.url)
        wait(d, lambda: find(d, "#deviceShared").is_displayed())
        find(d, "#deviceShared").click()

    def play(self):
        self.open()
        d = self.d
        wait(
            d,
            lambda: d.execute_script(
                "return document.querySelector('video').videoWidth === 1280 || document.querySelector('#status').textContent.length > 0"
            ),
        )
        status = find(d, "#status").text
        if status:
            clean(status.encode())
            raise AssertionError("Watch playback failed. " + status)
        assert d.current_url == self.url
        assert all(
            value not in d.page_source
            for value in ("ODRK2.", "#odrm=", "/objects/", "veil://grant")
        )
        d.execute_script("""
            const v=document.querySelector('video'), ctx=new AudioContext(), meter=ctx.createAnalyser(), zero=ctx.createGain()
            zero.gain.value=0;ctx.createMediaElementSource(v).connect(meter);meter.connect(zero);zero.connect(ctx.destination)
            window.hasSignal=()=>{const a=new Float32Array(meter.fftSize);meter.getFloatTimeDomainData(a);return a.some(x=>Math.abs(x)>.002)}
            ctx.resume();v.muted=false;v.textTracks[0].mode='showing';v.currentTime=1;v.play()
        """)
        wait(
            d,
            lambda: d.execute_script(
                """const v=document.querySelector('video');return hasSignal() && v.currentTime>1.1 &&
                   v.textTracks[0]?.activeCues?.[0]?.text==='First caption'"""
            ),
        )

    def seek(self):
        self.d.execute_script(
            "const v=document.querySelector('video');v.currentTime=4;v.play()"
        )
        wait(
            self.d,
            lambda: self.d.execute_script(
                "return hasSignal() && document.querySelector('video').currentTime>4.15"
            ),
        )

    def denied(self, message):
        self.open()
        wait(self.d, lambda: message in find(self.d, "#status").text)
        assert self.d.execute_script(
            "return !document.querySelector('video').currentSrc"
        )


def execute(root, binary, chrome):
    small_fixture(root)
    deployment = Deployment(root)
    build = root / "extensions"
    run(
        PYTHON,
        EXT / "build.py",
        build,
        "--storage-origin",
        deployment.storage,
        "--issuer",
        deployment.issuer,
        "--surface",
        deployment.preview,
        deployment.preview,
        "--surface",
        deployment.mirror,
        deployment.mirror,
    )
    download = root / "downloads"
    download.mkdir()

    @contextlib.contextmanager
    def launch(name, exe, extension, profile, *, default_media):
        if name == "chrome":
            # Chromium reads the Linux NSS database under HOME. Give each
            # launch a new one, scoped only to the child browser and driver.
            home = chrome_home(profile, deployment.ca)
            with (
                patch.dict(os.environ, {"HOME": str(home)}),
                browser(name, exe, extension, profile, default_media=default_media) as (
                    d,
                    base,
                ),
            ):
                assert d.capabilities["acceptInsecureCerts"] is False
                yield d, base
            return
        assert name == "firefox" and default_media
        with firefox(exe, profile, deployment.ca, extension=extension) as d:
            yield d, None

    with (
        deployment.online(),
        firefox(
            binary, root / "owner", deployment.ca, download=download
        ) as owner_driver,
        (
            chrome_watch(chrome, root / "watch", deployment.ca)
            if chrome
            else firefox(binary, root / "watch", deployment.ca)
        ) as client,
    ):
        print(
            "Trusted Watch client",
            client.capabilities["browserName"],
            client.capabilities["browserVersion"],
            flush=True,
        )
        owner = Owner(root, None, driver=owner_driver)
        owner.prepare(
            deployment.admin + "/admin",
            deployment.issuer,
            deployment.token,
            root / "input.mp4",
            deployment.store / "objects",
            True,
            publisher=deployment.preview,
            captions=root / "cc.vtt",
        )
        owner.check_pairs()
        watch = Watch(client, deployment.watch, owner.invite())
        print(
            "Watch single invite, device persistence, seek, decoded audio and captions",
            flush=True,
        )
        deployment.cycle(watch, owner)
        with second_publisher(
            owner, deployment.second, (deployment.cert, deployment.key)
        ) as other:
            surface_driver(
                "chrome" if chrome else "firefox",
                chrome or binary,
                build,
                root,
                owner,
                launch=launch,
                other=other,
                on_ready=watch.play,
            )
        watch.seek()
        watch.denied("Access denied")
        print("Active Watch continued after revoke, new playback denied", flush=True)
        deployment.restore(watch)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--firefox", required=True, type=Path)
    parser.add_argument(
        "--chrome",
        type=Path,
        help="Use Chrome for Testing for Watch and the extension recipient",
    )
    args = parser.parse_args()
    if args.chrome and not sys.platform.startswith("linux"):
        parser.error(
            "Chrome certificate isolation requires Linux NSS. Use Firefox on macOS."
        )
    os.umask(0o077)
    (ROOT / "build").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix="deployment-", dir=ROOT / "build"
    ) as folder:
        execute(Path(folder), args.firefox, args.chrome)


if __name__ == "__main__":
    main()
