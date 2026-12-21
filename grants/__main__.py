"""Self-hosted VEIL grant service and offline maintenance."""

import argparse
import hashlib
import os
import secrets
from pathlib import Path

import uvicorn

from odrm.files import save_private

from .api import Service
from .store import Store, read_private


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    token = modes.add_parser("token", help="Write a new token and a separate verifier")
    token.add_argument("--out", type=Path, required=True)
    token.add_argument("--verifier", type=Path, required=True)
    for name in ("init", "check", "rotate", "quarantine", "serve"):
        command = modes.add_parser(name)
        command.add_argument("--master", type=Path, required=True)
        command.add_argument("--data", type=Path, required=True)
        command.add_argument("--issuer", required=True)
        if name == "rotate":
            command.add_argument("--new-master", type=Path, required=True)
        if name == "serve":
            command.add_argument(
                "--owner", type=Path, required=True, help="Owner verifier file"
            )
            command.add_argument(
                "--reader", type=Path, help="Optional read-only verifier file"
            )
            command.add_argument("--watch", action="append", default=[])
            command.add_argument(
                "--bind", choices=["127.0.0.1", "0.0.0.0"], default="127.0.0.1"
            )
            command.add_argument("--port", type=int, default=8912)
    args = parser.parse_args()
    if args.mode == "token":
        raw = secrets.token_urlsafe(32).encode()
        save_private(args.out, raw + b"\n")
        save_private(args.verifier, hashlib.sha256(raw).digest())
        return
    if args.mode == "init":
        save_private(args.master, secrets.token_bytes(32))
    store = Store(args.data, args.issuer, args.master, initialize=args.mode == "init")
    if args.mode == "serve":
        service = Service(
            store,
            read_private(args.owner, 32),
            args.watch,
            read_private(args.reader, 32) if args.reader else None,
        )
        uvicorn.run(
            service,
            host=args.bind,
            port=args.port,
            proxy_headers=False,
            access_log=False,
            log_level="critical",
            server_header=False,
            ws="none",
            lifespan="off",
            timeout_keep_alive=5,
            limit_concurrency=64,
        )
    else:
        store.maintain(getattr(args, "new_master", None))
        if args.mode == "quarantine":
            store.quarantine()
        print("Database and asset verification succeeded.")


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001 - suppress potentially sensitive diagnostics
        raise SystemExit(
            "Check private paths, permissions, issuer, database version and matching keys."
        ) from None
