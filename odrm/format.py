"""ODRB v2. Immutable records. Each object uses a fresh random AES key."""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import struct

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .files import Invalid, output, regular, save_private

PREFIX = struct.Struct(">4sB3x16s")
TAG = 16
MANIFEST = 512
HEADER = PREFIX.size + MANIFEST + TAG
CHUNKS = (64, 128, 256, 512, 1024)  # KiB
OBJECT_ID = re.compile("[0-9a-f]{32}")
MAX_VTT = 4 * 1024 * 1024


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def key_text(ident: str, key: bytes) -> str:
    return f"ODRK2.{ident}.{b64(key)}"


def read_key(file: Path) -> tuple[str, bytes]:
    if file.stat().st_size > 256:
        raise Invalid("Invalid viewing key.")
    text = file.read_bytes().strip()
    m = re.fullmatch(rb"ODRK2\.([0-9a-f]{32})\.([a-zA-Z0-9_-]{43})", text)
    if m:
        try:
            raw = base64.urlsafe_b64decode(m[2] + b"=")
            if b64(raw).encode() == m[2]:
                return m[1].decode(), raw
        except binascii.Error:
            pass
    raise Invalid("Invalid viewing key.")


def block(cipher: AESGCM, prefix: bytes, sequence: int, data: bytes, *, decrypt=False) -> bytes:
    # No key import on encryption. A new object always has a new 256-bit key.
    suffix = sequence.to_bytes(4, "big")
    operation = cipher.decrypt if decrypt else cipher.encrypt
    return operation(bytes(8) + suffix, data, prefix + suffix)


def media_type(path: Path) -> str:
    with path.open("rb") as f:
        head = f.read(16)
    if head[4:8] == b"ftyp":
        return "video/mp4"
    if head[:4] == b"\x1aE\xdf\xa3" and path.suffix.lower() == ".webm":
        return "video/webm"
    return "application/octet-stream"


def layout(meta: dict) -> tuple[int, int]:
    if not isinstance(meta, dict) or set(meta) != {"chunk", "tracks"}:
        raise Invalid("Malformed manifest.")
    chunk, tracks = meta["chunk"], meta["tracks"]
    if type(chunk) is not int or chunk not in [c * 1024 for c in CHUNKS]:
        raise Invalid("Invalid chunk size.")
    if not isinstance(tracks, list) or not 1 <= len(tracks) <= 3:
        raise Invalid("Invalid track count.")
    total, count, seen = HEADER, 0, []
    for track in tracks:
        if not isinstance(track, dict) or set(track) != {"kind", "mime", "size", "sha256"}:
            raise Invalid("Malformed track.")
        kind, size, digest = track["kind"], track["size"], track["sha256"]
        if kind not in ("original", "play", "vtt") or kind in seen or not seen and kind != "original":
            raise Invalid("Unexpected track.")
        seen.append(kind)
        allowed = {"original": ("video/mp4", "video/webm", "application/octet-stream"),
                   "play": ("video/mp4",), "vtt": ("text/vtt",)}
        if track["mime"] not in allowed[kind] or type(size) is not int or size < 1:
            raise Invalid("Malformed track length or type.")
        if kind == "vtt" and size > MAX_VTT:
            raise Invalid("Caption file exceeds the 4 MiB browser budget.")
        if not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest):
            raise Invalid("Invalid track digest.")
        n = (size + chunk - 1) // chunk
        count += n
        total += size + TAG * n
    if count >= 2**32 or total > 2**53 - 1:
        raise Invalid("Too many records for this format. Use a larger chunk size.")
    return total, count


def encode(source: Path, store: Path, keyfile: Path, chunk_kib: int = 128,
           captions: Path | None = None, playback: Path | None = None) -> dict:
    if chunk_kib not in CHUNKS:
        raise Invalid("Invalid chunk size.")
    if keyfile.resolve().is_relative_to(store.resolve()):
        raise Invalid("Keep the key outside the encrypted object directory.")
    ident = secrets.token_hex(16)
    secret = AESGCM.generate_key(bit_length=256)
    prefix = PREFIX.pack(b"ODRB", 2, bytes.fromhex(ident))
    cipher = AESGCM(secret)
    chunk = chunk_kib * 1024
    items = []
    regular(source)
    items.append(("original", source, media_type(source)))
    if playback:
        regular(playback)
        if media_type(playback) != "video/mp4":
            raise Invalid("The optional playback copy must be an MP4.")
        items.append(("play", playback, "video/mp4"))
    if captions:
        if regular(captions).st_size > MAX_VTT:
            raise Invalid("Caption file exceeds the 4 MiB browser budget.")
        if not captions.read_bytes().decode("utf-8-sig").startswith("WEBVTT"):
            raise Invalid("Use UTF-8 WebVTT captions.")
        items.append(("vtt", captions, "text/vtt"))
    meta = {"chunk": chunk, "tracks": []}
    seq = 1
    path = store / (ident + ".odrb")
    # The key is only committed if the ciphertext was fully written.
    # A failure to publish the final object may leave an unreferenced owner key.
    with output(path) as dst:
        dst.seek(HEADER)
        for kind, file, mime in items:
            before = regular(file)
            total = 0
            digest = hashlib.sha256()
            with file.open("rb") as src:
                opened = os.fstat(src.fileno())
                if not os.path.samestat(before, opened):
                    raise Invalid("Source changed before encryption.")
                while data := src.read(chunk):
                    if seq >= 2**32:
                        raise Invalid("Too many records. Use a larger chunk size.")
                    digest.update(data)
                    dst.write(block(cipher, prefix, seq, data))
                    total += len(data)
                    seq += 1
                after = os.fstat(src.fileno())
            if (total != before.st_size or before.st_mtime_ns != after.st_mtime_ns
                    or not os.path.samestat(before, regular(file))):
                raise Invalid("Source changed during encryption.")
            meta["tracks"].append(dict(kind=kind, size=total, mime=mime, sha256=digest.hexdigest()))
        expected, count = layout(meta)
        if dst.tell() != expected or seq != count + 1:
            raise Invalid("Incomplete encrypted object.")
        body = json.dumps(meta, separators=(",", ":")).encode("ascii")
        if len(body) > MANIFEST:
            raise Invalid("Oversized manifest.")
        dst.seek(0)
        dst.write(prefix + block(cipher, prefix, 0, body.ljust(MANIFEST)))
        dst.flush()
        os.fsync(dst.fileno())
        save_private(keyfile, (key_text(ident, secret) + "\n").encode())
    return dict(id=ident, bytes=expected, original=meta["tracks"][0]["size"], records=count)


def restore(source: Path, keyfile: Path, destination: Path, kind: str = "original") -> dict:
    """Read every requested record, then check the authenticated whole-file SHA."""
    ident, key = read_key(keyfile)
    cipher = AESGCM(key)
    with source.open("rb") as src:
        prefix = src.read(PREFIX.size)
        if prefix != PREFIX.pack(b"ODRB", 2, bytes.fromhex(ident)):
            raise Invalid("The viewing key and object do not match.")
        body = block(cipher, prefix, 0, src.read(MANIFEST + TAG), decrypt=True)
        meta = json.loads(body)
        total, _ = layout(meta)
        if os.fstat(src.fileno()).st_size != total:
            raise Invalid("Incomplete or oversized object.")
        seq, chunk = 1, meta["chunk"]
        for track in meta["tracks"]:
            size = track["size"]
            if track["kind"] != kind:
                count = (size + chunk - 1) // chunk
                seq += count
                src.seek(size + TAG * count, 1)
                continue
            digest = hashlib.sha256()
            with output(destination) as dst:
                for start in range(0, size, chunk):
                    n = min(size - start, chunk)
                    data = block(cipher, prefix, seq, src.read(n + TAG), decrypt=True)
                    dst.write(data)
                    digest.update(data)
                    seq += 1
                if not secrets.compare_digest(digest.hexdigest(), track["sha256"]):
                    raise Invalid("Whole-file SHA-256 mismatch.")
            return dict(track=kind, verified=True, bytes=size)
    raise Invalid("No such track.")
