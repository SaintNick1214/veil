"""Two process-owned loopback listeners. No auto-start in hosted or CLI mode."""

from __future__ import annotations

import errno
import os
import secrets
import socket
import stat
import sys
import threading
from contextlib import ExitStack, contextmanager
from http.server import ThreadingHTTPServer
from pathlib import Path

import httpx

from admin_checks import LOCAL, CheckError, check_store
from odrm.files import Invalid, save_private
from odrm.http import Handler
from viewer.build import bundle

HOST = "127.0.0.1"
TYPES = {
    ".js": "text/javascript",
    ".mjs": "text/javascript",
    ".css": "text/css",
    ".html": "text/html; charset=utf-8",
    ".svg": "image/svg+xml",
    ".woff2": "font/woff2",
    ".txt": "text/plain; charset=utf-8",
}


class Unavailable(Exception):
    """Only fixed, operator-safe startup messages."""


def location(custom: Path | None):
    # Only a human-readable template is ever sent to Admin.
    if custom is not None:
        return custom.expanduser().absolute(), "the folder selected with --local-dir"
    if sys.platform == "darwin":
        return (
            Path.home() / "Library/Application Support/O-DRM/Playback",
            "~/Library/Application Support/O-DRM/Playback",
        )
    if os.name == "nt":
        base = os.getenv("LOCALAPPDATA")
        if not base or not Path(base).is_absolute():
            raise Invalid("Missing local application data.")
        return Path(base) / "O-DRM/Playback", r"%LOCALAPPDATA%\O-DRM\Playback"
    base = Path(os.getenv("XDG_DATA_HOME", ""))
    if base.is_absolute():
        return base / "o-drm/playback", "$XDG_DATA_HOME/o-drm/playback"
    return Path.home() / ".local/share/o-drm/playback", "~/.local/share/o-drm/playback"


def require_private(info, *, directory):
    right_type = stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode)
    if (
        not right_type
        or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    ):
        raise Invalid("Expected a physical directory or regular signing key.")
    if os.name == "posix" and (info.st_uid != os.getuid() or info.st_mode & 0o077):
        raise Invalid("Private files required.")
    if not directory and (info.st_size != 32 or info.st_nlink != 1):
        raise Invalid("Invalid signing key.")


def private_store(root):
    store = root / "objects"
    key = root / "signing.key"
    # Never chmod an existing directory, rotate the signer, or silently choose
    # a new folder if the selected workspace is unusable.
    for path in (root, store):
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
        require_private(path.lstat(), directory=True)
    if not key.exists() and not key.is_symlink():
        if any(store.iterdir()):
            raise Invalid("Restore the store signing key.")
        try:
            save_private(key, secrets.token_bytes(32))
        except (FileExistsError, Invalid):
            # A concurrent launcher may have won atomic publication.
            if not key.exists():
                raise
    info = key.lstat()
    require_private(info, directory=False)
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    with os.fdopen(os.open(key, flags), "rb") as reader:
        current = os.fstat(reader.fileno())
        require_private(current, directory=False)
        if not os.path.samestat(info, current):
            raise Invalid("Signing key changed while opening.")
        secret = reader.read(33)
    if len(secret) != 32:
        raise Invalid("Invalid signing key.")
    return store, secret


class DesktopHandler(Handler):
    def parse_request(self):
        if not super().parse_request():
            return False
        expected = f"{HOST}:{self.server.server_port}"
        if self.headers.get_all("Host") != [expected]:
            self.close_connection = True
            self.empty(403)
            return False
        return True

    def do_OPTIONS(self):
        if self.server.player is not None:
            return self.empty(404)
        return super().do_OPTIONS()

    def do_GET(self):
        pages = self.server.player
        if pages is None:
            media = getattr(self.server, "media", None)
            if media and media.serve(self):
                return
            # The store uses the same signature, expiry and Range checks as
            # odrm serve. It has no fallback directory for unsigned requests.
            return super().do_GET()
        name = "index.html" if self.path == "/" else self.path[1:]
        if name not in pages:
            return self.empty(404)
        data = pages[name]
        self.send_response(200)
        self.send_header("Content-Type", TYPES[Path(name).suffix])
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)


class Listener(ThreadingHTTPServer):
    allow_reuse_address = os.name != "nt"
    allow_reuse_port = False
    viewer = None
    player = None

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    @property
    def origin(self):
        return f"http://{HOST}:{self.server_port}"

    def handle_error(self, request, client_address):
        # A closed tab must never put a signed query into a traceback.
        return


def listen(port):
    try:
        return Listener((HOST, port), DesktopHandler)
    except OSError as exc:
        if exc.errno not in (errno.EADDRINUSE, errno.EACCES):
            raise
        # Bind immediately. Never probe, reuse or stop a conflicting service.
        return Listener((HOST, 0), DesktopHandler)


@contextmanager
def services(assets, directory=None, *, console=None):
    """Start the pair or unwind both. Never contact user-configured destinations."""
    with ExitStack() as stack:
        try:
            watch = stack.enter_context(listen(8910))
            store = stack.enter_context(listen(8911))
            watch.watch = store.watch = watch.origin
            issuer = os.getenv("VEIL_ISSUER")
            watch.player = bundle(assets, [store.origin], issuers=[issuer] if issuer else [])
        except (OSError, ValueError):
            raise Unavailable(
                "Local playback could not start. Check the app files and loopback access, then reopen VEIL."
            ) from None
        try:
            root, label = location(directory)
            store.store, store.key = private_store(root)
        except (OSError, RuntimeError, ValueError):
            raise Unavailable(
                "Local storage needs a private, writable playback folder and its original signing key. Check permissions or choose a fresh folder with --local-dir."
            ) from None
        profile = dict(LOCAL, watch=watch.origin, storage=store.origin)
        try:
            for server in (store, watch):
                thread = threading.Thread(
                    target=server.serve_forever,
                    kwargs={"poll_interval": 0.1},
                    daemon=True,
                )
                thread.start()
                stack.callback(thread.join)
                stack.callback(server.shutdown)
            status, note = check_store(profile)
            if status != "verified":
                raise CheckError("The local check did not pass.")
        except (OSError, RuntimeError, ValueError, httpx.HTTPError):
            raise Unavailable(
                "Local playback did not pass its startup check. Check loopback access and reopen VEIL."
            ) from None
        if console is not None:
            from owner_media import LocalMedia

            store.media = console.media = LocalMedia(store.store, store.key, profile)
            stack.callback(setattr, console, "media", None)
        yield profile, label, note
