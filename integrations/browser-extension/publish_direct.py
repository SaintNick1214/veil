"""Stage an owned, silent Grid carrier and emit its private Direct Play binding.

Offline only. Neither command contacts Jellyfin or changes a library.
"""

import argparse
import json
import math
import os
from pathlib import Path
import re
import subprocess
import tempfile

from build import store_origin


def duration(path, *, silent=False):
    if path.suffix.lower() != ".mp4" or path.is_symlink() or not path.is_file():
        raise ValueError("Choose an ordinary local MP4.")
    raw = subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-protocol_whitelist",
            "file,pipe,fd",
            "-f",
            "mov",
            "-show_entries",
            "format=duration:stream=codec_type,codec_name",
            "-of",
            "json",
            str(path.resolve()),
        ]
    )
    info = json.loads(raw)
    if silent and info["streams"] != [{"codec_name": "h264", "codec_type": "video"}]:
        raise ValueError("Only a silent, single-track H.264 carrier is eligible.")
    seconds = float(info["format"]["duration"])
    if not math.isfinite(seconds) or not 0 < seconds * 1000 < 2**53:
        raise ValueError("Unsupported movie duration.")
    return seconds


def packets(path):
    return subprocess.check_output(
        [
            "ffmpeg",
            "-v",
            "error",
            "-nostdin",
            "-protocol_whitelist",
            "file,pipe,fd",
            "-f",
            "mov",
            "-i",
            str(path.resolve()),
            "-map",
            "0:v:0",
            "-c",
            "copy",
            "-f",
            "hash",
            "-hash",
            "sha256",
            "-",
        ]
    )


def prepare(original, carrier, target):
    if target.suffix.lower() != ".mp4" or target.exists() or target.is_symlink():
        raise ValueError("Choose a new MP4 path outside your library.")
    seconds = duration(original)
    ratio = seconds / duration(carrier, silent=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        out = Path(tmp) / "presentation.mp4"
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-nostdin",
                "-n",
                "-protocol_whitelist",
                "file,pipe,fd",
                "-itsscale",
                str(ratio),
                "-f",
                "mov",
                "-i",
                str(carrier.resolve()),
                "-map",
                "0:v:0",
                "-map_metadata",
                "-1",
                "-c",
                "copy",
                "-movflags",
                "+faststart",
                str(out),
            ],
            check=True,
        )
        actual = duration(out, silent=True)
        if abs(actual - seconds) > 0.125 or packets(out) != packets(carrier):
            raise ValueError(
                "Could not preserve carrier packets and presentation timing."
            )
        out.chmod(0o600)
        os.link(out, target)
        return actual


def binding(origin, item, asset, presentation):
    if not re.fullmatch(
        r"[0-9a-fA-F]{32}|[0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}", item
    ):
        raise ValueError("Use the public library item ID.")
    if not re.fullmatch(r"[0-9a-f]{32}", asset):
        raise ValueError("Use the public asset ID.")
    return {
        "origin": store_origin(origin),
        "item": item.lower().replace("-", ""),
        "asset": asset,
        "durationMs": round(1000 * duration(presentation, silent=True)),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    retime = sub.add_parser("prepare")
    for arg in ("original", "carrier", "target"):
        retime.add_argument(arg, type=Path)
    register = sub.add_parser("bind")
    register.add_argument("origin", type=store_origin)
    register.add_argument("item")
    register.add_argument("asset")
    register.add_argument("presentation", type=Path)
    register.add_argument("output", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    if args.command == "prepare":
        print(
            "Verified presentation seconds",
            prepare(args.original, args.carrier, args.target),
        )
    else:
        row = binding(args.origin, args.item, args.asset, args.presentation)
        with args.output.open("x") as dest:
            json.dump([row], dest, indent=2)
            dest.write("\n")
        print("One private owner declaration saved.")
