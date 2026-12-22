"""Two independent TLS owners, stores and stock libraries with one unconfigured package."""

import argparse
import base64
import hashlib
import json
import os
import secrets
import tempfile
import time
from collections import Counter
from contextlib import ExitStack, contextmanager
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from sharing_browser import PYTHON, ROOT, origin, port, process
from sharing_demo import listen
from sharing_deployment import clean, daemon, run, tls
from sharing_export import Owner, wait
from smoke import Server, Storage, jellyfin, running, watch_link
from standard_recipient import verify
from stock_surface import publish, synthetic_source
from publish_direct import binding, prepare

from grants.api import Service
from grants.store import Store
from odrm.files import save_private


class IssuerContainer:
    """One disposable standalone Compose issuer, bound only to loopback."""

    def __init__(self, ctx, directory, issuer, upstream):
        self.project = "veilframes" + secrets.token_hex(6)
        self.issuer = issuer
        self.upstream = upstream
        root = directory / "issuer"
        root.mkdir()
        self.events = directory / "device-events"
        self.events.touch(mode=0o600)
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
            GRANT_HOME=str(root),
            VEIL_ISSUER=issuer,
            WATCH_ORIGIN="https://watch.localhost",
            GRANT_PORT=str(upstream),
            ODRM_UID=str(os.getuid()),
            ODRM_GID=str(os.getgid()),
            COMPOSE_PROGRESS="quiet",
        )
        token_path = directory / "test-owner"
        run(
            PYTHON,
            "-m",
            "grants",
            "init",
            "--issuer",
            issuer,
            "--master",
            root / "master.key",
            "--data",
            root / "data",
        )
        run(
            PYTHON,
            "-m",
            "grants",
            "token",
            "--out",
            token_path,
            "--verifier",
            root / "owner.verifier",
        )
        self.token = token_path.read_text().strip()
        ctx.callback(self.cleanup)
        self.compose("build", "grants")
        self.start()
        print("Clean Compose issuer with private persistent state", flush=True)

    def compose(self, *args):
        return run(
            "docker",
            "compose",
            "--env-file",
            os.devnull,
            "-p",
            self.project,
            "-f",
            "compose.grants.yaml",
            *args,
            env=self.env,
        )

    def start(self):
        self.compose("up", "-d", "--no-build", "--force-recreate", "grants")
        with httpx.Client(trust_env=False, timeout=1) as cli:
            for _ in range(100):
                try:
                    r = cli.get(
                        f"http://127.0.0.1:{self.upstream}/v1/info",
                        headers={"Host": urlsplit(self.issuer).netloc},
                    )
                    if r.status_code == 200 and r.json() == {
                        "v": 1,
                        "issuer": self.issuer,
                    }:
                        return
                except httpx.TransportError:
                    pass
                time.sleep(0.15)
        raise RuntimeError("Standalone issuer did not start.")

    def stop(self):
        self.compose("stop", "--timeout", "3", "grants")

    def cleanup(self):
        try:
            logs = self.compose("logs", "--no-color")
            clean(logs)
            assert self.token.encode() not in logs
        finally:
            self.compose("down", "--rmi", "local", "--timeout", "5")

    def counts(self):
        # nginx emits only constant method labels. Unrecognized device
        # operations and unexpected credentials must fail the fixture.
        counts = Counter(self.events.read_text().splitlines())
        assert set(counts) <= {"enroll", "challenge", "issue", "libraries"}
        return counts

    config = """
      map "$request_method:$uri" $test_op {
        default "";
        "POST:/v1/device/enroll" enroll;
        "POST:/v1/device/challenge" challenge;
        "POST:/v1/device/issue" issue;
        "POST:/v1/device/libraries" libraries;
        ~^POST:/v1/device/ unexpected;
      }
      map "$http_referer$http_cookie$http_authorization" $test_private {
        default unsafe;
        "" "";
      }
      log_format labels "$test_op$test_private";
    """


class RangeMeter(Storage):
    """Record only numeric offsets for the generated, signed test object."""

    def do_GET(self):
        parts = self.headers.get("Range", "").removeprefix("bytes=").split("-")
        if len(parts) == 2 and all(p.isdecimal() for p in parts):
            self.server.ranges.append(tuple(map(int, parts)))
        else:
            self.server.ranges.append(None)
        return super().do_GET()


class Deployment:
    def __init__(
        self,
        ctx,
        directory,
        label,
        ca,
        cert,
        key,
        *,
        frames=None,
        compose=False,
        large=False,
    ):
        directory.mkdir()
        self.root = directory
        self.ca = ca
        self.label = label
        self.large = large and label == "b"
        self._counts = Counter()
        self.admin_port = port()
        self.fronts = []

        def endpoint(host, upstream):
            destination = "https://" + host + ":" + str(port())
            self.fronts.append((destination, upstream))
            return destination

        api_port, storage_port, site_port = port(), port(), port()
        self.issuer = endpoint("127.0.0.1" if label == "a" else "localhost", api_port)
        self.store = endpoint("media-" + label + ".localhost", storage_port)
        self.origin = endpoint("library-" + label + ".localhost", site_port)
        if frames:
            frames.configure(self, endpoint, site_port)
        self.container = (
            IssuerContainer(ctx, directory, self.issuer, api_port) if compose else None
        )
        if self.container:
            self.token = self.container.token
        else:
            self.token = secrets.token_urlsafe(32)
            save_private(directory / "master", secrets.token_bytes(32))
            db = Store(
                directory / "db", self.issuer, directory / "master", initialize=True
            )
            api = Service(
                db,
                hashlib.sha256(self.token.encode()).digest(),
                ["https://watch.localhost"],
            )

            async def counted(scope, receive, send):
                if scope["method"] == "POST" and scope["path"].startswith(
                    "/v1/device/"
                ):
                    self.counts[scope["path"].split("/")[-1]] += 1
                    assert not any(
                        name in (b"referer", b"cookie", b"authorization")
                        for name, _ in scope["headers"]
                    )
                if (
                    frames
                    and frames.unavailable
                    and scope["path"].startswith("/v1/device/")
                ):
                    await send(
                        {"type": "http.response.start", "status": 503, "headers": []}
                    )
                    await send({"type": "http.response.body", "body": b""})
                    return
                await api(scope, receive, send)

            ctx.enter_context(listen(counted, api_port))
        if label == "b":
            presentation, self.asset, _ = publish(directory, 360 if self.large else 35)
        else:
            (directory / "objects").mkdir()
        storage = Server(
            ("127.0.0.1", storage_port),
            directory / "objects",
            secrets.token_bytes(32),
            "https://watch.localhost",
        )
        storage.ranges = []
        storage.RequestHandlerClass = RangeMeter if self.large else Storage
        storage.reads = 0
        storage.seeking = storage.large = False
        self.storage = storage
        ctx.enter_context(running(storage))
        self.proxy(ctx, cert, key)
        # Run the normal loopback Admin with an application-scoped test CA.
        env = {
            k: v
            for k, v in os.environ.items()
            if k in ("PATH", "HOME", "TMPDIR", "LANG")
        }
        save_private(directory / "signer", storage.key)
        env.update(
            PORT=str(self.admin_port),
            TEST_CA=str(ca),
            TEST_ROOT=str(directory),
            TEST_STORE=self.store,
        )
        admin = origin(self.admin_port) + "/admin"
        ctx.enter_context(
            process(
                [
                    "-c",
                    """
import os, ssl, server, owner_admin, uvicorn
from pathlib import Path
from owner_media import LocalMedia
root = Path(os.environ["TEST_ROOT"])
owner_admin.issuer_tls = ssl.create_default_context(cafile=os.environ["TEST_CA"])
server.admin_console.media = LocalMedia(
    root/"objects", (root/"signer").read_bytes(),
    {"storage": os.environ["TEST_STORE"], "watch": "https://watch.localhost"},
)
uvicorn.run(server.app, host="127.0.0.1", port=server.PORT, log_level="critical", access_log=False)
""",
                ],
                admin,
                env,
            )
        )
        self.ui = ui = Owner(directory, Path(os.environ["VEIL_CHROME"]))
        ctx.callback(ui.d.quit)
        if frames:
            frames.prepare(ctx, self, ui, admin)
            return
        if label == "a":
            token = directory / "admin.key"
            save_private(token, self.token.encode())
            video = synthetic_source(directory, 35)
            ui.prepare(
                admin,
                self.issuer,
                token,
                video,
                directory / "objects",
                False,
                publisher=self.store,
            )
            self.asset = ui.ident
            presentation = directory / "presentation.mp4"
            prepare(video, ui.download / ("VEIL-" + self.asset + ".mp4"), presentation)
            print(
                "PASS owner A timed the encrypted Admin download with identical packets",
                flush=True,
            )
        else:
            ui.d.get(admin)
            wait(ui.d, lambda: ui.el('a[href="#sharing"]').is_displayed())
            ui.el('a[href="#sharing"]').click()
            wait(ui.d, lambda: ui.el("#share-connect [name=issuer]").is_displayed())
            ui.el("#share-connect [name=issuer]").send_keys(self.issuer)
            ui.el("#share-connect [name=token]").send_keys(self.token)
            ui.submit("connect")
            ui.el("#share-asset [name=name]").send_keys("Synthetic " + label)
            ui.el("#share-asset [name=key]").send_keys(
                str(directory / "private" / "fixture.odrk")
            )
            ui.el("#share-asset [name=link]").send_keys(
                watch_link(self.store, storage.key, self.asset)
            )
            ui.submit("asset")
            print("PASS owner B imported a captioned ODRK2 asset", flush=True)
        site = directory / "library"
        site.mkdir()
        version, self.password, self.item = ctx.enter_context(
            jellyfin(
                os.environ["VEIL_JELLY"],
                site,
                None,
                carrier=presentation,
                port=site_port,
            )
        )
        print("Stock Web", version, "deployment", label, flush=True)
        ui.pair(**binding(self.origin, self.item, self.asset, presentation))
        print("PASS fresh Admin and HTTPS owner", label, flush=True)

    @property
    def counts(self):
        return self.container.counts() if self.container else self._counts

    def reset_counts(self):
        if self.container:
            self.container.events.write_text("")
        self._counts.clear()

    def proxy(self, ctx, cert, key):
        root = self.root
        (root / "logs").mkdir()
        config = """
        daemon off;
        error_log /dev/null;
        pid nginx.pid;
        events {}
        http {
        access_log off;
        client_body_temp_path body;
        proxy_temp_path proxy;
        fastcgi_temp_path fastcgi;
        uwsgi_temp_path uwsgi;
        scgi_temp_path scgi;
        map $http_upgrade $connection_upgrade { default upgrade; '' close; }
        """
        if self.container:
            config += self.container.config
        for url, upstream in self.fronts:
            meter = (
                "access_log device-events labels if=$test_op;"
                if self.container and url == self.issuer
                else ""
            )
            host = urlsplit(url)
            config += f"""
            server {{
                {meter}
                listen 127.0.0.1:{host.port} ssl;
                server_name {host.hostname};
                ssl_certificate "{cert}";
                ssl_certificate_key "{key}";
                ssl_protocols TLSv1.2 TLSv1.3;
                if ($http_host != "{host.netloc}") {{ return 403; }}
                location / {{
                    proxy_set_header Host "{host.netloc}";
                    proxy_http_version 1.1;
                    proxy_set_header Upgrade $http_upgrade;
                    proxy_set_header Connection $connection_upgrade;
                    proxy_buffering off;
                    proxy_pass http://127.0.0.1:{upstream};
                }}
            }}
            """
        conf = root / "proxy.conf"
        conf.write_text(config + "}")
        ctx.enter_context(daemon("nginx", "-p", str(root) + "/", "-c", str(conf)))
        with httpx.Client(verify=str(self.ca), trust_env=False) as cli:
            for _ in range(50):
                try:
                    assert cli.get(self.issuer + "/v1/info").json() == {
                        "v": 1,
                        "issuer": self.issuer,
                    }
                    return
                except httpx.TransportError:
                    time.sleep(0.1)
        raise RuntimeError("Private TLS issuer did not start")

    def entry(self):
        ui = self.ui
        ui.el("#share-grant [name=name]").send_keys("Recipient")
        ui.submit("grant")
        assert ui.el("#share-invite [name=standard]").is_selected()
        ui.el("#share-invite button").click()
        wait(ui.d, lambda: ui.el("#inviteCode").is_displayed())
        code = ui.el("#inviteCode").get_property("value")
        assert code.startswith("veil://grant/v2#")
        encoded = code.split("#")[1].split("!")[0]
        assert json.loads(
            base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4))
        ) == {"issuer": self.issuer, "store": self.store, "origins": [self.origin]}
        ui.el("#continue").click()
        ui.idle()
        self.reset_counts()
        self.storage.reads = 0
        return {
            "code": code,
            "issuer": self.issuer,
            "store": self.store,
            "origin": self.origin,
            "item": self.item,
            "password": self.password,
            "asset": self.asset,
            "captions": self.label == "b",
            "large": self.large,
        }


@contextmanager
def deployments(*, compose=False, large=False):
    os.umask(0o077)
    with (
        tempfile.TemporaryDirectory(
            prefix="veil-https-", dir=ROOT / "build" if compose else None
        ) as tmp,
        ExitStack() as ctx,
    ):
        root = Path(tmp).resolve()
        names = [
            "localhost",
            *(
                f"{role}-{letter}.localhost"
                for letter in "ab"
                for role in ("media", "library")
            ),
        ]
        ca, cert, key = tls(root, local_names=names)
        owners = [
            Deployment(
                ctx, root / label, label, ca, cert, key, compose=compose, large=large
            )
            for label in "ab"
        ]
        assert owners[0].asset != owners[1].asset and owners[0].item != owners[1].item
        yield root, ca, owners


def exercise(
    name, packages, root, ca, owners, launch=None, previous=None, late_start=False
):
    def hashes():
        return {
            p.relative_to(packages): hashlib.sha256(p.read_bytes()).digest()
            for p in packages.rglob("*")
            if p.is_file()
        }

    original = hashes()
    entries = [owner.entry() for owner in owners]
    if late_start:
        for entry in entries:
            entry["late_start"] = True

    def action(op):
        if op == "ranges":
            assert owners[1].large
            return list(owners[1].storage.ranges)
        if op == "stats":
            return [{**owner.counts, "reads": owner.storage.reads} for owner in owners]
        assert op in ("revoke0", "revoke1")
        owners[int(op[-1])].ui.revoke()
        return True

    with tempfile.TemporaryDirectory(dir=root) as profile:
        if launch:
            launch(ca, entries, action)
        else:
            binary = Path(os.environ["VEIL_CHROME" if name == "chrome" else "VEIL_FF"])
            verify(name, binary, packages, Path(profile), ca, entries, action, previous)
    assert hashes() == original
    print(
        name, "PASS unchanged packages on two independent HTTPS deployments", flush=True
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--packages", type=Path, required=True)
    parser.add_argument("browser", choices=["chrome", "firefox"])
    parser.add_argument("--compose-issuer", action="store_true")
    parser.add_argument(
        "--previous-packages",
        type=Path,
        help="Trusted 0.4.0 standard build directory for an isolated upgrade check.",
    )
    parser.add_argument(
        "--large",
        action="store_true",
        help="Test a six-minute captioned movie and seek beyond 32 MiB in the second library.",
    )
    parser.add_argument(
        "--late-start",
        action="store_true",
        help="Seek past the public header on both stock players before testing paired playback.",
    )
    args = parser.parse_args()
    with deployments(compose=args.compose_issuer, large=args.large) as fixture:
        exercise(
            args.browser,
            args.packages.resolve(),
            *fixture,
            previous=args.previous_packages,
            late_start=args.late_start,
        )
