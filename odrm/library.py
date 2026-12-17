"""Build separate-key handoffs for media libraries without exporting owner secrets."""

from __future__ import annotations

import hashlib
import html
import json
import os
import tempfile
import time
from pathlib import Path, PurePosixPath

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .format import (
    MANIFEST,
    PREFIX,
    TAG,
    Invalid,
    b64,
    block,
    layout,
    read_key,
    regular,
    save_private,
)
from .http import origin, signature, signing_secret


def original_info(store: Path, keyfile: Path):
    """Check the authenticated index and object size. Full verification is 'restore'."""
    ident, secret = read_key(keyfile)
    path = store / (ident + ".odrb")
    size = regular(path).st_size
    with path.open("rb") as obj:
        prefix = obj.read(PREFIX.size)
        if prefix != PREFIX.pack(b"ODRB", 2, bytes.fromhex(ident)):
            raise Invalid("Object and key do not match.")
        meta = json.loads(
            block(AESGCM(secret), prefix, 0, obj.read(MANIFEST + TAG), decrypt=True)
        )
        if size != layout(meta)[0]:
            raise Invalid("Object size differs from its authenticated index.")
        return ident, meta["tracks"][0]


def fingerprint(path: Path):
    st = regular(path)
    digest = hashlib.sha256()
    with path.open("rb") as src:
        if not os.path.samestat(st, os.fstat(src.fileno())):
            raise Invalid("Source changed before hashing.")
        while data := src.read(1024 * 1024):
            digest.update(data)
    end = regular(path)
    if (
        not os.path.samestat(st, end)
        or end.st_mtime_ns != st.st_mtime_ns
        or end.st_size != st.st_size
    ):
        raise Invalid("Source changed during hashing.")
    return st, digest.hexdigest()


def publish_map(folder: Path, path: str, data: dict, refresh: bool):
    if (
        not path.startswith("/")
        or path.startswith("//")
        or ".." in PurePosixPath(path).parts
        or str(PurePosixPath(path)) != path
        or "\\" in path
        or "\x00" in path
    ):
        raise Invalid("Use the exact absolute POSIX item path as seen by Jellyfin.")
    name = hashlib.sha256(path.encode("utf-8")).hexdigest() + ".json"
    target = folder / name
    body = json.dumps(data, separators=(",", ":")).encode()
    if not refresh or not target.exists():
        save_private(target, body)
    else:
        if regular(target).st_size > 4096:
            raise Invalid("Existing map is invalid.")
        previous = json.loads(target.read_bytes())
        if (
            not isinstance(previous, dict)
            or previous.keys() != data.keys()
            or previous["v"] != 1
        ):
            raise Invalid("Refusing to replace an unrecognized file.")
        fd, tmp = tempfile.mkstemp(dir=folder, prefix=".odrm-map-")
        try:
            with os.fdopen(fd, "wb") as out:
                out.write(body)
                out.flush()
                os.fsync(out.fileno())
            os.replace(tmp, target)
        finally:
            Path(tmp).unlink(missing_ok=True)
    return name


def handoff(a):
    if not a.maps and not a.companion:
        raise Invalid("Choose --maps, --companion or both.")
    if (a.as_path or a.refresh) and not a.maps:
        raise Invalid("Use --as-path and --refresh with --maps.")
    expires = int(time.time()) + a.ttl
    if a.ttl < 1 or expires >= 10**16:
        raise Invalid(
            "Supply a positive lifetime in seconds within the signed URL format."
        )
    if a.maps and any(
        p.resolve().is_relative_to(a.maps.resolve())
        for p in (a.key, a.signing_key, a.source, a.store)
    ):
        raise Invalid(
            "Use a dedicated maps directory without media, objects or owner secrets."
        )
    for dest in (a.maps, a.companion):
        if dest and (
            dest.resolve().is_relative_to(a.store.resolve())
            or dest.resolve().is_relative_to(a.source.resolve().parent)
        ):
            raise Invalid("Keep handoffs outside the media and object directories.")
    if a.companion and (a.companion.exists() or a.companion.is_symlink()):
        raise Invalid("Choose a new private HTML file.")
    ident, original = original_info(a.store, a.key)
    st, sha = fingerprint(a.source)
    if st.st_size != original["size"] or sha != original["sha256"]:
        raise Invalid(
            "Item is not the original for this key. Re-encode after an upgrade."
        )
    watch, storage = origin(a.watch), origin(a.storage or a.watch)
    sig = signature(signing_secret(a.signing_key), ident, expires)
    result = {"id": ident, "expires": expires, "access": "separate-key"}
    if a.maps:
        data = {
            "v": 1,
            "size": st.st_size,
            "mtimeMs": st.st_mtime_ns // 1_000_000,
            "id": ident,
            "exp": expires,
            "sig": sig,
        }
        result["map"] = publish_map(
            a.maps, a.as_path or str(a.source.resolve()), data, a.refresh
        )
    if a.companion:
        url = f"{storage}/objects/{ident}.odrb?exp={expires}&sig={sig}"
        fragment = b64(
            json.dumps(
                {"v": 2, "id": ident, "url": url}, separators=(",", ":")
            ).encode()
        )
        link = html.escape(f"{watch}/#odrm={fragment}", quote=True)
        try:
            stamp = time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(expires))
        except (OverflowError, OSError, ValueError):
            stamp = f"at Unix time {expires}"
        page = f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; base-uri 'none'; form-action 'none'">
<title>VEIL Watch</title><main><h1>Private video</h1>
<p><a href="{link}" rel="noreferrer noopener">Open in Watch</a></p>
<p>Choose the separate viewing key in Watch. The link expires {stamp}.</p></main></html>"""
        save_private(a.companion, page.encode())
        result["companion"] = True
    return result


def register(cmd):
    parser = cmd.add_parser(
        "library", help="issue a separate-key Jellyfin entry or private HTML handoff"
    )
    parser.add_argument(
        "source", type=Path, help="same original bytes that were encrypted"
    )
    parser.add_argument("--store", type=Path, required=True)
    parser.add_argument("--key", type=Path, required=True)
    parser.add_argument("--signing-key", type=Path, required=True)
    parser.add_argument("--watch", required=True)
    parser.add_argument("--storage")
    parser.add_argument("--ttl", type=int, default=3600)
    parser.add_argument(
        "--maps", type=Path, help="dedicated private directory Jellyfin can read"
    )
    parser.add_argument("--as-path", help="absolute path to the item inside Jellyfin")
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="replace an existing entry for that exact path",
    )
    parser.add_argument(
        "--companion", type=Path, help="new private HTML file for a standalone handoff"
    )
    parser.set_defaults(run=handoff)
