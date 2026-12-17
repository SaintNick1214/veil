"""Generate and verify Grid carriers, optionally using a private provider."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import time

from cryptography.exceptions import InvalidTag

import transport
from odrm.format import Invalid, save_private
from odrm.http import origin
from odrm.s3 import settings
from .adapters import Cloudflare, Mux, PeerTube
from .grid import Proof, recover, seal

PROVIDERS = {"cloudflare": Cloudflare, "mux": Mux, "peertube": PeerTube}


def credentials(a):
    if a.mux_env:
        fields = {
            "token_id": "MUX_TOKEN_ID",
            "token_secret": "MUX_TOKEN_SECRET",
            "signing_id": "MUX_SIGNING_KEY_ID",
            "signing_pem": "MUX_SIGNING_PRIVATE_KEY",
        }
        cfg = {k: os.environ.pop(v, "").strip() for k, v in fields.items()}
        if not all(cfg.values()):
            raise Invalid("Bind the Mux API token pair and playback signing pair.")
        return dict(provider="mux", **cfg)
    if not a.stream_env:
        return settings(a.settings)
    # Match desktop Stream bindings without copying credentials to a file.
    account = os.environ.pop("CF_ACCOUNT_ID", "").strip()
    token = os.environ.pop("cf_key", "").strip()
    if not account or not token:
        raise Invalid("Bind CF_ACCOUNT_ID and cf_key in the environment.")
    return dict(provider="cloudflare", account=account, token=token)


def run(a):
    if a.action == "grid":
        result = seal(a.source,a.out,a.proof,repair=a.repair_frames)
        return {"carrierBytes":result.size,"seconds":result.seconds,"repairFrames":a.repair_frames}
    proof = Proof.read(a.proof)
    if a.action == "check":
        return recover(a.rendition, proof, a.out)
    cfg = credentials(a)
    name = cfg.get("provider")
    if name not in PROVIDERS:
        raise Invalid("Unknown transcoding provider.")
    # The receipt is tied to the configured account or instance. No access
    # tokens, keys, upload locations or playback grants belong in it.
    identity = {
        "cloudflare": cfg.get("account"),
        "mux": cfg.get("token_id"),
        "peertube": cfg.get("endpoint"),
    }[name]
    if not isinstance(identity, str) or not identity:
        raise Invalid("Missing provider account or endpoint.")
    issuer = hashlib.sha256(identity.encode()).hexdigest()
    envelope = dict(v=1, provider=name, issuer=issuer, carrier=proof.uploaded)
    if a.network_env:
        if name != "mux":
            raise Invalid("--network-env is only supported for Mux.")
        cfg["network_env"] = True
    provider = PROVIDERS[name](cfg)
    try:
        if a.action == "publish":
            if not a.confirm_private_upload:
                raise Invalid(
                    "Review this provider's storage, encoding and delivery charges before confirming."
                )
            carrier = proof.carrier(a.carrier)
            # Reserve a unique receipt before any write. A network failure
            # cannot safely be taken as proof that no remote object exists.
            with a.receipt.open("xb") as record:
                os.chmod(a.receipt, 0o600)

                def write(reference):
                    record.seek(0)
                    record.write(
                        json.dumps(dict(envelope, reference=reference)).encode()
                    )
                    record.truncate()
                    record.flush()
                    os.fsync(record.fileno())

                write(None)
                provider.publish(carrier, write)
            return {
                "provider": name,
                "uploadedBytes": carrier.size,
                "readbackRequired": True,
            }
        receipt = json.loads(a.receipt.read_bytes())
        if any(receipt.get(k) != v for k, v in envelope.items()) or not receipt.get(
            "reference"
        ):
            raise Invalid(
                "Receipt incomplete or mismatched. Check the provider before any retry."
            )
        if a.watch_link and (
            not a.watch or not a.include_key or name not in ("cloudflare", "mux")
        ):
            raise Invalid(
                "Version 1 Watch export requires Cloudflare or Mux, --watch and explicit --include-key."
            )
        if a.watch:
            origin(a.watch)
        outputs = [p for p in (a.watch_link, a.grant_out, a.out) if p]
        if len(set(p.resolve() for p in outputs)) != len(outputs) or any(
            p.exists() for p in outputs
        ):
            raise Invalid("Choose separate, new private output files.")
        seconds = proof.seconds
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "delivery.mp4"
            delivery = provider.fetch(receipt["reference"], seconds, file)
            checked = recover(file, proof, a.out)
            if a.watch_link or a.grant_out:
                if not delivery.url or delivery.expires <= time.time():
                    raise Invalid("Original verified but the access grant has expired.")
                if a.watch_link:
                    fragment = proof.watch(
                        delivery.url, delivery.expires, checked["height"]
                    )
                    save_private(
                        a.watch_link, (origin(a.watch) + "/" + fragment + "\n").encode()
                    )
                if a.grant_out:
                    save_private(a.grant_out, (delivery.url + "\n").encode())
            return dict(checked, provider=name)
    finally:
        if hasattr(provider, "close"):
            provider.close()


def repair_count(value):
    if value not in tuple(map(str,range(11))):
        raise argparse.ArgumentTypeError("expected one integer from 0 through 10")
    return int(value)


def main():
    p = argparse.ArgumentParser(prog="python -m destinations")
    subs = p.add_subparsers(dest="action", required=True)
    enc = subs.add_parser(
        "grid", help="create a Grid video and a separate private proof"
    )
    enc.add_argument("source", type=Path)
    enc.add_argument("--repair-frames",type=repair_count,action="append",metavar="0..10",
                     help=f"repair frames per 24 data frames (default: {transport.DEFAULT_REPAIR})")
    test = subs.add_parser("check", help="authenticate an existing local MP4 rendition")
    test.add_argument("rendition", type=Path)
    put = subs.add_parser(
        "publish", help="send one verified carrier to the selected provider"
    )
    put.add_argument("carrier", type=Path)
    put.add_argument("--confirm-private-upload", action="store_true")
    read = subs.add_parser("recover", help="fetch one receipt and verify the original")
    for sub in (enc, test, put, read):
        sub.add_argument("--proof", type=Path, required=True)
        if sub is not put:
            sub.add_argument("--out", type=Path, required=True)
    for sub in (put, read):
        sub.add_argument("--receipt", type=Path, required=True)
        auth = sub.add_mutually_exclusive_group(required=True)
        auth.add_argument("--settings", type=Path)
        auth.add_argument(
            "--stream-env",
            action="store_true",
            help="Use the desktop Cloudflare bindings CF_ACCOUNT_ID and cf_key.",
        )
        auth.add_argument(
            "--mux-env",
            action="store_true",
            help="Use MUX_TOKEN_ID, MUX_TOKEN_SECRET, MUX_SIGNING_KEY_ID and MUX_SIGNING_PRIVATE_KEY.",
        )
        sub.add_argument(
            "--network-env",
            action="store_true",
            help="Mux only. Honor a trusted environment's HTTPS proxy and CA settings.",
        )
    read.add_argument("--grant-out", type=Path, help="private signed carrier URL file")
    read.add_argument(
        "--watch-link", type=Path, help="Cloudflare or Mux, write a full v1 link"
    )
    read.add_argument("--watch")
    read.add_argument("--include-key", action="store_true")
    args = p.parse_args()
    if args.action=="grid":
        if args.repair_frames is None:args.repair_frames=transport.DEFAULT_REPAIR
        elif len(args.repair_frames)!=1:p.error("--repair-frames can only be supplied once")
        else:args.repair_frames=args.repair_frames[0]
    try:
        print(json.dumps(run(args)))
        return 0
    except (Invalid, transport.Problem) as exc:
        print(str(exc), file=sys.stderr)
    except InvalidTag:
        print(
            "Grid authentication failed. Check the proof and rendition.",
            file=sys.stderr,
        )
    except Exception:
        print(
            "Operation failed. Check inputs and the same receipt before attempting another upload.",
            file=sys.stderr,
        )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
