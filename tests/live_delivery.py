"""Read-only qualification of one private synthetic receipt. No uploads or listings.

Playback reads and signing calls can incur charges. The output intentionally
excludes names, URLs, grants, asset/account identifiers and all raw errors.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import logging
from pathlib import Path
import re
import sys
import tempfile
import time
from unittest.mock import patch
from urllib.parse import urljoin, urlsplit

from cryptography.exceptions import InvalidTag
import httpx
import numpy as np

from byte_checks import ROOT  # noqa: F401
from destinations.__main__ import credentials
from destinations.adapters import Cloudflare, Mux, opaque
from destinations.grid import Proof, geometry, recover
from odrm.format import Invalid
import stream
import transport


def receipt(args, config, proof):
    envelope = json.loads(args.receipt.read_bytes())
    identity = config["account"] if args.stream_env else config["token_id"]
    if (
        envelope["v"] != 1
        or envelope["provider"] != config["provider"]
        or envelope["issuer"] != hashlib.sha256(identity.encode()).hexdigest()
        or envelope["carrier"] != proof.uploaded
    ):
        raise Invalid("Mismatched receipt")
    return opaque(envelope["reference"])


def check(path, proof):
    # Capture transport statistics even on rejected full-file recovery.
    real = transport.extract
    n = geometry(proof.size)[0]
    result = {"bytes": path.stat().st_size, "expected": n, "exact": False}

    def inspect(*args, **kwargs):
        report, raw = real(*args, **kwargs)
        layer = report["layers"]["main"]
        result.update(
            frames=report["frames"],
            rows=layer["intact"],
            blocks=layer["blocks"],
            corrections=layer["corrections"],
        )
        return report, raw

    with (
        tempfile.TemporaryDirectory(dir=path.parent) as tmp,
        patch.object(transport, "extract", inspect),
    ):
        dest = Path(tmp) / "original"
        try:
            stats = recover(path, proof, dest)
            result.update(
                exact=True,
                authenticated=stats["records"],
                width=stats["width"],
                height=stats["height"],
            )
        except (Invalid, InvalidTag):
            if dest.exists() or "blocks" not in result:
                raise
            if result["blocks"] == 0:
                result["authenticated"] = 0
            # Partial raw groups do not give an authenticated record count.
    return result


def image_stats(data):
    from PIL import Image, ImageSequence

    samples = []
    with Image.open(io.BytesIO(data)) as img:
        if img.width * img.height > 4096 * 2160:
            raise Invalid("Unexpected preview")
        for frame in ImageSequence.Iterator(img):
            pix = np.asarray(frame.convert("RGB"), dtype=np.float32)
            samples.append(
                (
                    float(pix.mean(axis=2).std()),
                    float((pix.max(axis=2) - pix.min(axis=2)).mean()),
                )
            )
        return dict(
            width=img.width,
            height=img.height,
            frames=len(samples),
            minStd=round(min(a for a, _ in samples), 2),
            maxChannelSpread=round(max(b for _, b in samples), 2),
        )


ORIGIN = "http://127.0.0.1:18493"


def probe(client, kind, anon, signed):
    headers = {"Origin": ORIGIN, "Accept-Encoding": "identity"}
    if kind == "static":
        headers["Range"] = "bytes=0-1"
    with client.stream("GET", anon, headers=headers) as r:
        result = dict(anonymous=r.status_code)
        if r.status_code not in (401, 403):
            raise Invalid("Anonymous denial failed")
    with client.stream("GET", signed, headers=headers) as r:
        result.update(
            signed=r.status_code,
            cors=r.headers.get("access-control-allow-origin") in (ORIGIN, "*"),
        )
        if r.status_code != (206 if kind == "static" else 200):
            raise Invalid("Signed read failed")
        if kind == "static":
            result["range"] = (
                r.headers.get("content-range", "").startswith("bytes 0-1/")
                and len(r.read()) == 2
            )
            return result
        data = r.read()
        result["bytes"] = len(data)
        if kind in ("jpg", "gif"):
            result["image"] = image_stats(data)
        if kind == "storyboard":
            if not data.startswith(b"WEBVTT"):
                raise Invalid("Invalid storyboard")
            result["cues"] = data.count(b"-->")
            grid = next(
                x.split("#")[0].strip()
                for x in data.decode().splitlines()
                if "#xywh=" in x
            )
            url = urljoin(signed, grid)
            u = urlsplit(url)
            if (
                u.scheme != "https"
                or u.netloc != "image.mux.com"
                or not u.path.startswith(urlsplit(anon).path.rsplit("/", 1)[0] + "/")
            ):
                raise Invalid("Unexpected sprite origin")
            img = client.get(url)
            if img.status_code != 200:
                raise Invalid("Could not open sprite")
            result["sprite"] = image_stats(img.content)
    return result


def expired(client, url, expiry):
    time.sleep(max(0, expiry + 6 - time.time()))
    with client.stream("GET", url, headers={"Range": "bytes=0-1"}) as r:
        if r.status_code not in (401, 403):
            raise Invalid("Expired grant was not denied")
        return r.status_code


def cloudflare(cfg, ref, proof, privacy, folder):
    if not re.fullmatch("[a-f0-9]{32}", ref):
        raise Invalid("Invalid reference")
    adapter = Cloudflare(cfg)
    stream.configure(adapter.credentials)
    try:
        info = stream.private(ref)
        if not info.get("readyToStream"):
            raise Invalid("Not ready")
        job = adapter.Job(geometry(proof.size)[0])
        job.uid = ref
        if not privacy:
            tracks, _ = stream.renditions(job, info)
            result = {}
            for h in sorted(tracks, reverse=True):
                path = folder / f"{h}.mp4"
                w, actual = stream.download(job, path, h)
                result[h] = dict(check(path, proof), width=w, height=actual)
            return result
        master = info["playback"]["hls"]
        if not master.endswith("/" + ref + "/manifest/video.m3u8"):
            raise Invalid("Unexpected master")
        expiry = int(time.time()) + 45
        sig = stream.api("POST", ref + "/token", {"exp": expiry})["token"]
        base = master.rsplit("/manifest/", 1)[0]
        endpoints = dict(
            hls=master,
            dash=info["playback"]["dash"],
            jpg=base + "/thumbnails/thumbnail.jpg?time=1s&height=540",
            gif=base + "/thumbnails/thumbnail.gif?time=12s&height=270&duration=1s",
        )
        results = {}
        with httpx.Client(timeout=20, follow_redirects=False) as client:
            for kind, url in endpoints.items():
                stream.require_url(url)
                if "/" + ref + "/" not in url:
                    raise Invalid("Mismatched URL")
                signed = url.replace("/" + ref + "/", "/" + sig + "/")
                if kind == "hls":
                    stream.share_token(signed)
                    link = signed
                results[kind] = probe(client, kind, url, signed)
            results["expired"] = expired(client, link, expiry)
        return results
    finally:
        stream.configure(None)


def mux(cfg, ref, proof, privacy, folder):
    import jwt

    provider = Mux(cfg)
    try:
        if not privacy:
            dest = folder / "highest.mp4"
            provider.fetch(ref, geometry(proof.size)[0], dest)
            return check(dest, proof)
        upload = provider.api("GET", "uploads/" + ref)
        item = provider.api("GET", "assets/" + opaque(upload["asset_id"]))
        ids = item["playback_ids"]
        if not ids or any(e["policy"] != "signed" for e in ids):
            raise Invalid("Private playback not confirmed")
        pid = opaque(ids[0]["id"])
        video = "https://stream.mux.com/" + pid
        image = "https://image.mux.com/" + pid
        expiry = int(time.time()) + 45
        results = {}
        for kind, url, aud in (
            ("static", video + "/highest.mp4", "v"),
            ("hls", video + ".m3u8", "v"),
            ("jpg", image + "/thumbnail.jpg", "t"),
            ("storyboard", image + "/storyboard.vtt", "s"),
        ):
            token = jwt.encode(
                dict(sub=pid, aud=aud, exp=expiry, kid=provider.kid),
                provider.pem,
                algorithm="RS256",
                headers={"kid": provider.kid},
            )
            signed = url + "?token=" + token
            if kind == "static":
                link = signed
            results[kind] = probe(provider.client, kind, url, signed)
        results["expired"] = expired(provider.client, link, expiry)
        return results
    finally:
        provider.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--proof", type=Path, required=True)
    parser.add_argument("--receipt", type=Path, required=True)
    parser.add_argument(
        "--network-env",
        action="store_true",
        help="Trust proxy and CA environment on Mux",
    )
    providers = parser.add_mutually_exclusive_group(required=True)
    providers.add_argument("--stream-env", action="store_true")
    providers.add_argument("--mux-env", action="store_true")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--privacy",
        action="store_true",
        help="Read previews and test a short grant and its expiry",
    )
    mode.add_argument(
        "--renditions",
        action="store_true",
        help="Fetch and authenticate every supported rendition",
    )
    parser.add_argument("--confirm-delivery", action="store_true", required=True)
    args = parser.parse_args()
    for name in ("httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.CRITICAL)
    proof = Proof.read(args.proof)
    cfg = credentials(args)
    if args.mux_env:
        cfg["network_env"] = args.network_env
    ref = receipt(args, cfg, proof)
    with tempfile.TemporaryDirectory() as work:
        method = cloudflare if args.stream_env else mux
        print(json.dumps(method(cfg, ref, proof, args.privacy, Path(work))))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        sys.exit(
            "Private read check failed ("
            + type(exc).__name__
            + "). Check the same receipt."
        )
