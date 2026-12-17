"""Audit a staged codec kit and the separately distributable Jellyfin plugin."""

from __future__ import annotations

import argparse
import hashlib
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packaging" / "codecs"))
from bundle import PUBLIC, TARGETS, check, native_files
from inputs import verify


def rejected(fn, reason):
    try:
        fn()
    except (SystemExit, FileNotFoundError, zipfile.BadZipFile):
        return
    raise AssertionError("Unexpected acceptance of " + reason)


def codec_tests(kit, target):
    check(kit, target)
    other = "windows" if target != "windows" else "linux"
    rejected(lambda: check(kit, other), "foreign platform")
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        staged = base / "staged"
        # Always make real copies for damage tests.
        staged.mkdir()
        for name in ["codec/" + f for f in PUBLIC] + native_files(target):
            dest = staged / name
            dest.parent.mkdir(exist_ok=True)
            shutil.copyfile(kit / name, dest)
        for f in (
            "codec/codecs-source.zip",
            "codec/ffmpeg-cli.wasm",
            "codec/ffmpeg-license.txt",
            "codec/ffmpeg-command.js",
            *native_files(target),
        ):
            file = staged / f
            with file.open("r+b") as stream:
                stream.seek(-1, 2)
                value = stream.read(1)[0]
                stream.seek(-1, 2)
                stream.write(bytes([value ^ 1]))
            rejected(lambda: check(staged, target), f)
            shutil.copyfile(kit / f, file)
        (staged / "codec/codecs-source.zip").unlink()
        rejected(lambda: check(staged, target), "missing source")
        with zipfile.ZipFile(kit / "codec/codecs-source.zip") as z:
            for f in z.namelist():
                if f.startswith("source/archives/"):
                    z.extract(f, base)
        src = base / "source" / "archives"
        verify(src, target=target)
        (src / "ffmpeg-5.1.11.tar.xz").write_bytes(b"wrong version")
        rejected(lambda: verify(src, target=target), "mismatched upstream source")
    print("Passed platform, file, license, archive and upstream substitution checks")


def plugin_tests(file):
    src = ROOT / "integrations/jellyfin"
    with zipfile.ZipFile(file) as z:
        entries = z.namelist()
        assert len(set(entries)) == len(entries)
        (dll,) = [p for p in entries if p.endswith(".dll")]
        assert dll == "OdrmWatch_0.1.1.0/Jellyfin.Plugin.OdrmWatch.dll"
        assert b"GPL-3.0-only" in z.read(dll)
        assert (
            z.read("LICENSE")
            == z.read("OdrmWatch_0.1.1.0/LICENSE")
            == (src / "LICENSE").read_bytes()
        )
        assert z.read("README.md") == (src / "README.md").read_bytes()
        assert b"GNU GENERAL PUBLIC LICENSE" in z.read("LICENSE")
        for n in (
            "Watch.cs",
            "OdrmWatch.csproj",
            "Dockerfile",
            "README.md",
            "LICENSE",
            "build.py",
        ):
            assert z.read("source/" + n) == (src / n).read_bytes()
        inventory = "".join(
            f"{hashlib.sha256(z.read(p)).hexdigest()}  {p}\n"
            for p in sorted(entries)
            if p != "SHA256SUMS.txt"
        )
        assert z.read("SHA256SUMS.txt").decode() == inventory
    print("Passed separate plugin DLL, complete sources, GPL and checksums")


if __name__ == "__main__":
    if not __debug__:
        sys.exit("Enable Python assertions for this test")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("target", choices=TARGETS)
    p.add_argument("kit", type=Path)
    p.add_argument("--plugin", type=Path)
    opts = p.parse_args()
    codec_tests(opts.kit, opts.target)
    if opts.plugin:
        plugin_tests(opts.plugin)
