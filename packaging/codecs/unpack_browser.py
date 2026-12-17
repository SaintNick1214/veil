"""Recover the browser build and pinned inputs from an already verified source kit."""

from __future__ import annotations
import argparse
import json
import shutil
import zipfile
from pathlib import Path
from inputs import selection, verify, digest
from bundle import CONFIG, WEB, check


def unpack(kit, dest):
    check(kit, "browser")
    inputs = selection("browser")
    dest.mkdir(parents=True, exist_ok=False)
    archives = dest / "archives"
    browser = dest / "browser/bin"
    archives.mkdir()
    browser.mkdir(parents=True)
    with zipfile.ZipFile(kit / "codec/codecs-source.zip") as z:
        for name in inputs:
            (archives / name).write_bytes(z.read("source/archives/" + name))
        for name in CONFIG:
            (browser / name).write_bytes(z.read("source/config/browser/" + name))
    verify(archives, target="browser")
    meta = json.loads((kit / "codec/codec-build.json").read_bytes())
    for name in WEB:
        shutil.copyfile(kit / "codec" / name, browser / name)
        if digest(browser / name) != meta["outputs"]["codec/" + name]:
            raise SystemExit("Copy verification failed")
    print(
        "Prepared browser and inputs. The Windows native build also needs the pinned MinGW inputs."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kit", type=Path, help="root of verified browser kit")
    parser.add_argument("output", type=Path, help="new build directory")
    options = parser.parse_args()
    unpack(options.kit, options.output)
