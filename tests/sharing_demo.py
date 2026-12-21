"""Disposable local walkthrough for the packaged players. Synthetic media only."""

from __future__ import annotations

import argparse
import errno
import hashlib
import os
import secrets
import socket
import sys
import tempfile
import threading
import time
from contextlib import ExitStack, contextmanager
from pathlib import Path

import httpx
import uvicorn

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "integrations/browser-extension"))
from smoke import running, small_fixture

from grants.api import Service
from grants.store import Store
from odrm.__main__ import write_share
from odrm.files import save_private
from odrm.format import encode
from odrm.http import Handler, Server, signed_url
from viewer.build import bundle

HOST = "127.0.0.1"


@contextmanager
def listen(app, port):
    with socket.socket() as sock:
        # A recently closed demo may still have TCP connections in TIME_WAIT.
        if os.name == "posix":
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((HOST, port))
        except OSError:
            raise SystemExit(
                f"Cannot bind loopback port {port}. Check for a running service."
            ) from None
        config = uvicorn.Config(
            app,
            ws="none",
            lifespan="off",
            access_log=False,
            proxy_headers=False,
            log_level="critical",
        )
        service = uvicorn.Server(config)
        thread = threading.Thread(
            target=service.run, kwargs={"sockets": [sock]}, daemon=True
        )
        thread.start()
        try:
            for _ in range(100):
                if service.started:
                    break
                time.sleep(0.05)
            else:
                raise SystemExit("Could not start local walkthrough.")
            yield
        finally:
            service.should_exit = True
            thread.join(8)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Check listeners and exit")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--isolated",
        action="store_true",
        help="Use the private package on 28765 and 28910–28912",
    )
    mode.add_argument(
        "--ports",
        type=int,
        nargs=4,
        metavar=("ADMIN", "WATCH", "STORE", "ISSUER"),
        default=[8765, 8910, 8911, 8912],
    )
    args = parser.parse_args()
    if args.isolated:
        args.ports = [28765, 28910, 28911, 28912]
    if len(set(args.ports)) != 4 or any(not 1024 <= p <= 65535 for p in args.ports):
        parser.error("Use four distinct non-privileged ports.")
    admin_port, watch_port, media_port, issuer_port = args.ports
    admin, WATCH, MEDIA, ISSUER = [f"http://{HOST}:{p}" for p in args.ports]
    os.umask(0o077)
    for name in ("OWNER_ORIGIN", "CF_ACCOUNT_ID", "cf_key"):
        os.environ.pop(name, None)
    os.environ["PORT"] = str(admin_port)
    import server

    with tempfile.TemporaryDirectory(prefix="veil-demo-") as temp, ExitStack() as stack:
        root = Path(temp).resolve()
        private = root / "owner"
        key = private / "video.odrk"
        small_fixture(root)
        ident = encode(
            root / "input.mp4", root / "objects", key, captions=root / "cc.vtt"
        )["id"]
        signer = secrets.token_bytes(32)
        write_share(
            WATCH,
            signed_url(MEDIA, signer, ident, 7200),
            key,
            private / "video.link",
            False,
        )
        token = secrets.token_urlsafe(32).encode()
        save_private(private / "admin.key", token + b"\n")
        save_private(root / "master", secrets.token_bytes(32))
        store = Store(root / "state", ISSUER, root / "master", initialize=True)
        app = Service(store, hashlib.sha256(token).digest(), [WATCH])
        watch = root / "watch"
        watch.mkdir()
        for name, data in bundle(ROOT, [MEDIA], issuers=[ISSUER]).items():
            (watch / name).write_bytes(data)

        class Demo(Handler):
            def do_GET(self):
                if self.headers.get("Host") != f"{HOST}:{media_port}":
                    return self.empty(403)
                if server.admin_console.media.serve(self):
                    return
                if self.path == "/demo":
                    page = b'<!doctype html><meta name="referrer" content="no-referrer"><title>VEIL demo</title><h1>Encrypted sample</h1><video width="480" controls src="/sample"></video><p>The browser cannot play ciphertext directly. Enable VEIL on this page and open the private player.</p>'
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html")
                    self.send_header("Content-Length", str(len(page)))
                    self.end_headers()
                    self.wfile.write(page)
                    return
                if self.path == "/sample":
                    # Only the generated ciphertext is public in this test.
                    return self.file(
                        root / "objects" / (ident + ".odrb"), "application/octet-stream"
                    )
                return super().do_GET()

        from owner_media import LocalMedia

        server.admin_console.media = LocalMedia(
            root / "objects", signer, {"storage": MEDIA, "watch": WATCH}
        )
        media = Server((HOST, media_port), root / "objects", signer, WATCH)
        media.RequestHandlerClass = Demo
        stack.enter_context(running(media))
        stack.enter_context(
            running(
                Server(
                    (HOST, watch_port),
                    root / "empty",
                    secrets.token_bytes(32),
                    WATCH,
                    watch,
                )
            )
        )
        stack.enter_context(listen(app, issuer_port))
        stack.enter_context(listen(server.app, admin_port))
        with httpx.Client(trust_env=False) as client:
            for url in (
                admin + "/admin",
                WATCH,
                ISSUER + "/v1/info",
                MEDIA + "/demo",
            ):
                client.get(url).raise_for_status()
            response = client.get(MEDIA + "/sample", headers={"Range": "bytes=0-23"})
            if response.status_code != 206 or ident not in response.headers.get(
                "Server-Timing", ""
            ):
                raise SystemExit("Missing VEIL response metadata.")
        if args.check:
            print("Local walkthrough check passed.")
            return
        print("Synthetic video", root / "input.mp4")
        print("Owner files", private)
        print("Admin", admin + "/admin#sharing")
        print("Issuer", ISSUER, "Watch", WATCH)
        print(
            "Encrypt and register the MP4 in Admin, then choose Open encrypted carrier."
        )
        print(
            "Use a disposable profile. Press Control+C to close and discard this demo.",
            flush=True,
        )
        try:
            while True:
                time.sleep(10)
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    try:
        main()
    except OSError as exc:
        if exc.errno == errno.EADDRINUSE:
            raise SystemExit(
                "Walkthrough needs four free loopback ports. "
                "Close any earlier walkthrough you started before retrying."
            ) from None
        raise
