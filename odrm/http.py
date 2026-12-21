"""Loopback object store. Serves only explicitly signed, read-only ciphertext ranges."""
from __future__ import annotations

import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import mimetypes
import os
from pathlib import Path
import re
import stat
import time

from .format import HEADER, PREFIX, Invalid, OBJECT_ID, b64
from .origins import origin as origin


def signing_secret(path: Path) -> bytes:
    if path.stat().st_size != 32:
        raise Invalid("A signing key must contain 32 random bytes.")
    return path.read_bytes()


def signature(key: bytes, ident: str, expires: int) -> str:
    if not OBJECT_ID.fullmatch(ident):
        raise Invalid("Invalid object ID.")
    return b64(hmac.digest(key, f"ODRB2 read\n{ident}\n{expires}".encode(), "sha256"))


def signed_url(base: str, key: bytes, ident: str, ttl: int, *, now=None) -> str:
    if ttl < 1:
        raise Invalid("Use a positive expiry in seconds.")
    expires = int(time.time() if now is None else now) + ttl
    return f"{origin(base)}/objects/{ident}.odrb?exp={expires}&sig={signature(key, ident, expires)}"


def byte_range(header: str | None, size: int) -> tuple[int, int]:
    if header is None:
        return 0, size
    match = re.fullmatch(r"bytes=(\d{0,16})-(\d{0,16})", header)
    if not match or not (match[1] or match[2]):
        raise ValueError
    if match[1]:
        start = int(match[1])
        end = min(size, int(match[2]) + 1) if match[2] else size
    else:
        start, end = max(0, size - int(match[2])), size
    if start >= end:
        raise ValueError
    return start, end


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, store: Path, signing_key: bytes, watch: str,
                 viewer: Path | None = None):
        self.store = store.resolve()
        self.key = signing_key
        self.watch = origin(watch)
        self.viewer = viewer.resolve() if viewer else None
        if self.viewer and (self.store.is_relative_to(self.viewer) or self.viewer.is_relative_to(self.store)):
            raise Invalid("Keep Watch files and encrypted objects in separate directories.")
        super().__init__(address, Handler)

    def handle_error(self, request, client_address):
        # Never include request paths or grants in diagnostics.
        return


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "VEIL"
    sys_version = ""
    timeout = 30

    def log_message(self, *_):
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "private, no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Vary", "Origin")
        if self.headers.get("Origin") == self.server.watch:
            self.send_header("Access-Control-Allow-Origin", self.server.watch)
            self.send_header("Access-Control-Expose-Headers", "Accept-Ranges, Content-Length, Content-Range")
        super().end_headers()

    def empty(self, status: int):
        self.send_response(status)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_OPTIONS(self):
        if (self.headers.get("Origin") != self.server.watch or
                self.headers.get("Access-Control-Request-Method") not in ("GET", "HEAD") or
                self.headers.get("Access-Control-Request-Headers", "").lower() not in ("", "range")):
            return self.empty(403)
        self.send_response(204)
        self.send_header("Access-Control-Allow-Methods", "GET, HEAD")
        self.send_header("Access-Control-Allow-Headers", "Range")
        self.end_headers()

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        if self.headers.get("Origin", self.server.watch) != self.server.watch:
            return self.empty(403)
        if self.path.startswith("/objects/"):
            match = re.fullmatch(
                r"/objects/([0-9a-f]{32})\.odrb\?exp=([0-9]{1,16})&sig=([A-Za-z0-9_-]{43})", self.path)
            if not match:
                return self.empty(403)
            ident, expiry, sig = match.groups()
            if int(expiry) <= time.time() or not hmac.compare_digest(
                    sig, signature(self.server.key, ident, int(expiry))):
                return self.empty(403)
            return self.file(self.server.store / (ident + ".odrb"), "application/octet-stream")
        if self.server.viewer:
            name = "index.html" if self.path == "/" else self.path[1:]
            if re.fullmatch(r"[A-Za-z0-9_.-]+\.(?:css|js|mjs|woff2|svg|html|txt)", name):
                mime = ("text/javascript" if name.endswith((".js", ".mjs"))
                        else "text/plain; charset=utf-8" if name.endswith(".txt")
                        else mimetypes.guess_type(name)[0])
                return self.file(self.server.viewer / name, mime or "application/octet-stream")
        self.empty(404)

    def file(self, path: Path, mime: str, *, carrier_id=None):
        try:
            if not stat.S_ISREG(path.lstat().st_mode):
                return self.empty(404)
            f = os.fdopen(os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)), "rb")
        except OSError:
            return self.empty(404)
        with f:
            size = os.fstat(f.fileno()).st_size
            selected = self.headers.get("Range")
            try:
                if len(self.headers.get_all("Range", [])) > 1:
                    raise ValueError
                start, end = byte_range(selected, size)
                # A long video may stay partially buffered indefinitely. Finish
                # the first preview range promptly so the browser can expose
                # its public response metadata while playback is still paused.
                if carrier_id and selected == "bytes=0-":
                    end = min(end, 256 * 1024)
            except ValueError:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.send_header("Content-Length", "0")
                return self.end_headers()
            self.send_response(206 if selected else 200)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(end - start))
            self.send_header("Accept-Ranges", "bytes")
            # Only the local export registry can declare a bound MP4 carrier.
            if mime == "video/mp4" and carrier_id and OBJECT_ID.fullmatch(carrier_id):
                self.send_header("Server-Timing", f'veil;desc="odrb2.{carrier_id}"')
            # Explicit publisher hint for a visible video. Only the signed
            # object route can reach this branch. Never include a read grant.
            if (mime == "application/octet-stream" and size > HEADER and
                    OBJECT_ID.fullmatch(path.stem) and
                    f.read(PREFIX.size) == PREFIX.pack(b"ODRB", 2, bytes.fromhex(path.stem))):
                self.send_header("Server-Timing", f'veil;desc="odrb2.{path.stem}"')
            if selected:
                self.send_header("Content-Range", f"bytes {start}-{end-1}/{size}")
            self.end_headers()
            if self.command != "HEAD":
                f.seek(start)
                while start < end:
                    piece = f.read(min(65536, end - start))
                    if not piece:
                        self.close_connection = True
                        return
                    self.wfile.write(piece)
                    start += len(piece)
