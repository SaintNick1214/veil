"""Build the credential-free Watch player for static hosting or desktop use."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

PLAYER = (
    "index.html",
    "fragment.js",
    "watch.css",
    "watch.js",
    "bytes.js",
    "device.js",
    "playback-worker.js",
)


def storage_origin(item: str) -> str:
    value = item.lower().removesuffix("/")
    if not re.fullmatch(r"https?://[a-z0-9.-]+(?::[0-9]{1,5})?", value):
        raise ValueError("Give only a storage origin without a path or credentials.")
    url = urlsplit(value)
    if (
        url.port == 0
        or url.scheme != "https"
        and url.hostname not in ("localhost", "127.0.0.1")
    ):
        raise ValueError("Only loopback can use HTTP.")
    return value


def bundle(root: Path, origins, *, mux=False, issuers=()) -> dict[str, bytes]:
    """No directory serving. Both launch paths use exactly this allowlist."""
    stores = [storage_origin(x) for x in origins]
    trusted = [storage_origin(x) for x in issuers]
    if set(stores).intersection(trusted):
        raise ValueError("Keep the grant service separate from media storage.")
    src = root / "viewer"
    files = {name: src / name for name in PLAYER}
    if mux:
        files["mux-source.js"] = src / "mux-source.js"
    for name in ("viewer-core.js", "receive.js", "mark.svg", "veil.svg"):
        files[name] = root / "static" / name
    modules = root / "node_modules"
    for name in ("mp4box.all.mjs", "styp-BbiO7KT1.mjs", "rolldown-runtime-CNh9ExCG.mjs"):
        files[name] = modules / "mp4box/dist" / name
    hashes = modules / "@noble/hashes"
    for name in ("sha2.js", "_md.js", "_u64.js", "utils.js"):
        files[name] = hashes / name
    files["sha256-license.txt"] = hashes / "LICENSE"
    files["VEIL-license.txt"] = root / "LICENSE"
    files["VEIL-scope.txt"] = root / "COVERED.txt"
    files["notices.txt"] = root / "THIRD_PARTY.md"
    files["mp4-license.txt"] = modules / "mp4box/LICENSE"
    font = modules / "@fontsource-variable/manrope"
    files["manrope.woff2"] = font / "files/manrope-latin-wght-normal.woff2"
    files["manrope-license.txt"] = font / "LICENSE"
    if "mp4box.all.mjs" not in files or any(
        f.is_symlink() or not f.is_file() for f in files.values()
    ):
        raise ValueError("Missing or unsafe Watch assets.")
    contents = {name: f.read_bytes() for name, f in files.items()}
    contents["stores.js"] = (
        "const ODRM_STORES="
        + json.dumps(stores)
        + ";\nconst ODRM_MUX="
        + json.dumps(mux)
        + ";\nconst ODRM_ISSUERS="
        + json.dumps(trusted)
        + ";\n"
    ).encode()
    if mux:
        stores.append("https://stream.mux.com")
    html = contents["index.html"].decode("utf-8")
    policy = "connect-src 'self'"
    if html.count(policy) != 1:
        raise ValueError("Missing Watch origin policy.")
    contents["index.html"] = html.replace(
        policy, policy + " " + " ".join(stores + trusted)
    ).encode()
    return contents


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument(
        "--storage-origin",
        action="append",
        default=[],
        help="additional trusted HTTPS object origin",
    )
    parser.add_argument(
        "--mux",
        action="store_true",
        help="enable signed Mux highest MP4 in standalone Watch",
    )
    parser.add_argument("--issuer", action="append", default=[], help="trusted grant service origin")
    args = parser.parse_args()
    try:
        contents = bundle(
            Path(__file__).resolve().parents[1], args.storage_origin, mux=args.mux, issuers=args.issuer
        )
    except ValueError as exc:
        parser.error(str(exc))
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    if any(
        p.name not in contents or not p.is_file() or p.is_symlink()
        for p in out.iterdir()
    ):
        parser.error(
            "Choose a dedicated output directory without extra files or symlinks."
        )
    for name, data in contents.items():
        (out / name).write_bytes(data)
    print("Viewer files", len(contents), "bytes", sum(map(len, contents.values())))


if __name__ == "__main__":
    main()
