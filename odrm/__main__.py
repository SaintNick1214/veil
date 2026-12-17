"""Local owner commands. Link and key material go to private files, never stdout."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import secrets
import sys

from cryptography.exceptions import InvalidTag

from . import __version__
from .format import CHUNKS, Invalid, b64, encode, key_text, read_key, restore, save_private
from .http import Server, origin, signed_url, signing_secret


def write_share(watch: str, url: str, keyfile: Path, out: Path, include: bool) -> dict:
    ident, key = read_key(keyfile)
    msg = {"v": 2, "id": ident, "url": url}
    if include:
        msg["key"] = key_text(ident, key)
    payload = b64(json.dumps(msg, separators=(",", ":")).encode())
    if len(payload) > 16000:
        raise Invalid("Link exceeds the Watch fragment limit.")
    save_private(out, f"{origin(watch)}/#odrm={payload}\n".encode())
    return {"access": "included-key" if include else "separate-key", "id": ident}


def share(a):
    ident, _ = read_key(a.key)
    url = signed_url(a.storage or a.watch, signing_secret(a.signing_key), ident, a.ttl)
    return write_share(a.watch, url, a.key, a.out, a.include_key)


def serve(a):
    if not a.store.is_dir() or a.viewer and not (a.viewer / "index.html").is_file():
        raise Invalid("Choose an existing object directory and a built viewer, if used.")
    for root in (a.store, a.viewer):
        if root and a.signing_key.resolve().is_relative_to(root.resolve()):
            raise Invalid("Keep signing keys outside served directories.")
    watch = a.watch or f"http://127.0.0.1:{a.port}"
    if a.bind != "127.0.0.1" and not a.watch:
        raise Invalid("Set the exact Watch origin when listening beyond loopback.")
    with Server((a.bind, a.port), a.store, signing_secret(a.signing_key), watch, a.viewer) as server:
        print(json.dumps({"listening": server.server_port, "watch": bool(a.viewer)}), flush=True)
        server.serve_forever()


def make_signer(a):
    save_private(a.out, secrets.token_bytes(32))
    return {"created": True}


def parser():
    name = "veil-media" if Path(sys.argv[0]).stem == "veil-media" else "odrm"
    cli = argparse.ArgumentParser(prog=name, description="VEIL · Encrypt locally and share with Watch.")
    cli.add_argument("--version", action="version", version=f"VEIL {__version__}")
    cmd = cli.add_subparsers(dest="action", required=True)
    enc = cmd.add_parser("encode", help="preserve original bytes in an encrypted ODRB object")
    enc.add_argument("source", type=Path)
    enc.add_argument("--store", required=True, type=Path)
    enc.add_argument("--key-out", required=True, type=Path, help="new private ODRK2 key file")
    enc.add_argument("--chunk-kib", type=int, choices=CHUNKS, default=128)
    enc.add_argument("--captions", type=Path, help="encrypt UTF-8 .vtt captions")
    enc.add_argument("--playback", type=Path, help="also encrypt a browser-ready MP4 rendition")
    enc.set_defaults(run=lambda a: encode(a.source, a.store, a.key_out, a.chunk_kib,
                                          a.captions, a.playback))
    dec = cmd.add_parser("restore", help="verify all records and whole-track SHA-256")
    dec.add_argument("object", type=Path)
    dec.add_argument("--key", required=True, type=Path)
    dec.add_argument("--out", required=True, type=Path)
    dec.add_argument("--track", choices=["original", "play", "vtt"], default="original")
    dec.set_defaults(run=lambda a: restore(a.object, a.key, a.out, a.track))
    new = cmd.add_parser("init-signer", help="create a private HTTP signing secret")
    new.add_argument("--out", required=True, type=Path)
    new.set_defaults(run=make_signer)
    link = cmd.add_parser("share", help="write a private Watch link with a signed read grant")
    link.add_argument("--key", required=True, type=Path)
    link.add_argument("--signing-key", required=True, type=Path)
    link.add_argument("--watch", required=True, help="Watch origin")
    link.add_argument("--storage", help="storage origin if different")
    link.add_argument("--ttl", type=int, default=3600, help="grant lifetime in seconds")
    link.add_argument("--include-key", action="store_true",
                      help="anyone with the complete link can decrypt and retain the video")
    link.add_argument("--out", required=True, type=Path)
    link.set_defaults(run=share)
    http = cmd.add_parser("serve", help="read-only signed HTTP store with optional static player")
    http.add_argument("--bind", choices=["127.0.0.1", "0.0.0.0"], default="127.0.0.1")
    http.add_argument("--port", type=int, default=8787)
    http.add_argument("--store", required=True, type=Path)
    http.add_argument("--signing-key", required=True, type=Path)
    http.add_argument("--viewer", type=Path, help="dedicated static build directory")
    http.add_argument("--watch", help="allowed Watch origin, for CORS")
    http.set_defaults(run=serve)
    from . import library, queue, s3
    s3.register(cmd)
    library.register(cmd)
    queue.register(cmd)
    return cli


def main():
    args = parser().parse_args()
    try:
        result = args.run(args)
        if result is not None:
            print(json.dumps(result, separators=(",", ":")))
        return 0
    except Invalid as exc:
        print(str(exc), file=sys.stderr)
    except InvalidTag:
        print("Authentication failed. Check the key and encrypted object.", file=sys.stderr)
    except (OSError, ValueError, OverflowError):
        print("Operation failed. Check file formats, paths, permissions and available space.", file=sys.stderr)
    except KeyboardInterrupt:
        return 130
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
