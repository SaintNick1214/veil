"""Verify every pinned source before extracting to a fresh build directory."""

import argparse
import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
PINS = json.loads((HERE / "sources.json").read_text(encoding="utf-8"))
RUNTIME = json.loads((HERE / "runtime-sources.json").read_text(encoding="utf-8"))


def selection(target):
    return {
        **PINS,
        **{
            k: v
            for k, v in RUNTIME.items()
            if target and (target == "windows" or not k.startswith("mingw-w64"))
        },
    }


WASM = ("ffmpeg-5.1.11.tar.xz", "x264_0.164.3108+git31e19f9.orig.tar.gz")
NATIVE = ("ffmpeg-8.1.4.tar.xz", WASM[1], "dav1d_1.5.1.orig.tar.xz", "zlib-1.4.tar.xz")


def digest(path):
    with path.open("rb") as f:
        sha = hashlib.sha256()
        for block in iter(lambda: f.read(1024 * 1024), b""):
            sha.update(block)
        return sha.hexdigest()


def verify(src, *, fetch=False, target=None):
    for name, (expected, url) in selection(target).items():
        path = src / name
        if fetch and not path.exists():
            src.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=src) as tmp:
                candidate = Path(tmp) / "archive"
                subprocess.run(
                    [
                        "curl",
                        "--proto",
                        "=https",
                        "--proto-redir",
                        "=https",
                        "--fail",
                        "--retry",
                        "2",
                        "-sSL",
                        url,
                        "-o",
                        candidate,
                    ],
                    check=True,
                )
                if digest(candidate) != expected:
                    raise SystemExit("Unexpected upstream checksum for " + name)
                os.replace(candidate, path)
        if path.is_symlink() or not path.is_file() or digest(path) != expected:
            raise SystemExit("Missing or incorrect codec source: " + name)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("sources", type=Path)
    p.add_argument("--fetch", action="store_true", help="download missing sources")
    p.add_argument(
        "--runtime",
        choices=("linux", "macos", "windows", "browser"),
        help="also verify the matching runtime source archives",
    )
    p.add_argument("--extract", choices=("native", "browser"))
    p.add_argument("--to", type=Path)
    a = p.parse_args()
    verify(a.sources, fetch=a.fetch, target=a.runtime)
    if a.extract:
        if a.to is None:
            p.error("--to must identify a new build directory")
        a.to.mkdir(parents=True, exist_ok=False)
        for name in NATIVE if a.extract == "native" else WASM:
            subprocess.run(
                ["tar", "-xf", a.sources.resolve() / name, "-C", a.to], check=True
            )


if __name__ == "__main__":
    main()
