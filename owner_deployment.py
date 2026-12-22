"""Run the existing owner portal against a locally mounted Compose store."""

import argparse
import os
import ssl
import stat
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

import uvicorn

from grants.store import canonical, read_private
from odrm.files import regular
from odrm.http import Handler
from owner_media import LocalMedia


def local(port):
    if not 1024 <= port <= 65535:
        raise ValueError("Choose a non-privileged port.")
    return f"https://127.0.0.1:{port}"


def private(directory):
    mode = directory.lstat().st_mode
    if not stat.S_ISDIR(mode) or (os.name == "posix" and mode & 0o077):
        raise ValueError("Use private, non-symlink directories for storage.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", required=True, type=Path)
    parser.add_argument("--watch", required=True)
    parser.add_argument("--storage", required=True)
    parser.add_argument("--issuer", required=True)
    parser.add_argument(
        "--issuer-ca", type=Path, help="Private CA bundle for this issuer only"
    )
    parser.add_argument("--cert", required=True, help="Certificate for 127.0.0.1")
    parser.add_argument("--key", required=True, help="TLS private key")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--preview-port", type=int, default=8766)
    args = parser.parse_args()
    admin, preview = local(args.port), local(args.preview_port)
    origins = {admin, preview, args.issuer, args.watch, args.storage}
    if len(origins) != 5 or not all(
        canonical(u).startswith("https://") for u in origins
    ):
        parser.error("Choose distinct HTTPS origins and ports.")
    if os.environ.get("OWNER_ORIGIN"):
        parser.error("Unset OWNER_ORIGIN. This portal must remain local.")
    os.umask(0o077)
    os.environ["PORT"] = str(args.port)
    import owner_admin
    import server

    for folder in (args.home, args.home / "objects", args.home / "signing"):
        private(folder)
    if os.name == "posix" and regular(Path(args.key)).st_mode & 0o077:
        parser.error("Use a private TLS key readable only by the owner.")
    signer = read_private(args.home / "signing/read.key", 32)
    media = LocalMedia(
        args.home / "objects",
        signer,
        {
            "watch": args.watch,
            "storage": args.storage,
            "preview": preview,
        },
    )
    server.ALLOWED = {admin}
    server.admin_console.media = media
    server.admin_console.pinned_issuer = args.issuer
    if args.issuer_ca:
        owner_admin.issuer_tls = ssl.create_default_context(cafile=args.issuer_ca)

    preview_host = preview.removeprefix("https://")

    class Preview(Handler):
        def do_GET(self):
            if self.headers.get("Host") != preview_host or not media.serve(self):
                self.empty(404)

    # Keep the publisher and owner contexts separate. Only this process's
    # explicitly exported encrypted carriers are available on the preview port.
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(args.cert, args.key)
    with ThreadingHTTPServer(("127.0.0.1", args.preview_port), Preview) as publisher:
        publisher.watch = preview
        publisher.handle_error = lambda *_: None
        publisher.socket = tls.wrap_socket(
            publisher.socket, server_side=True, do_handshake_on_connect=False
        )
        thread = threading.Thread(target=publisher.serve_forever, daemon=True)
        thread.start()
        try:
            print("Local Admin", admin + "/admin#sharing", flush=True)
            uvicorn.run(
                server.app,
                host="127.0.0.1",
                port=args.port,
                ssl_certfile=args.cert,
                ssl_keyfile=args.key,
                access_log=False,
                proxy_headers=False,
                server_header=False,
                ws="none",
                log_level="critical",
            )
        finally:
            publisher.shutdown()
            thread.join()


if __name__ == "__main__":
    main()
