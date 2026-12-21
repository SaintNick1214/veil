"""Offline public Direct Play handle for a local Plex Web MP4."""

import argparse
import hashlib
import re

from build import store_origin


def handle(machine, rating_key, part_path):
    if not (
        re.fullmatch(r"[0-9a-f]{40}", machine)
        and re.fullmatch(r"[1-9][0-9]*", rating_key)
        and re.fullmatch(r"/library/parts/[1-9][0-9]*/[1-9][0-9]*/file\.mp4", part_path)
    ):
        raise ValueError(
            "Use only the public server ID, rating key and query-free MP4 part path."
        )
    payload = "\n".join(["veil-plex-web-direct-v1", machine, rating_key, part_path])
    return hashlib.sha256(payload.encode()).hexdigest()[:32]


def binding(origin, machine, rating_key, part_path, asset, duration_ms):
    if not (
        re.fullmatch(r"[0-9a-f]{32}", asset)
        and type(duration_ms) is int
        and 0 < duration_ms <= 86400000
    ):
        raise ValueError("Check the asset and duration.")
    return {
        "origin": store_origin(origin),
        "item": handle(machine, rating_key, part_path),
        "asset": asset,
        "durationMs": duration_ms,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("machine")
    parser.add_argument("rating_key")
    parser.add_argument("part_path")
    args = parser.parse_args()
    try:
        print(handle(args.machine, args.rating_key, args.part_path))
    except ValueError as error:
        parser.error(str(error))
