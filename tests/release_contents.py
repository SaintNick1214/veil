"""Check a clean source tree or unpacked VEIL desktop without network access."""
from __future__ import annotations

import argparse
import hashlib
import subprocess
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SEPARATE = ("integrations/jellyfin/", "packaging/codecs/", "packaging/licenses/")
INDEPENDENT = {"static/media-command.js", "static/vmaf-license.txt",
               "grid/tables.hpp", "grid/LICENSE-OpenH264.txt", "packaging/GPL-3.0.txt"}


def sources():
    raw = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT)
    files = set(raw.decode().strip("\0").split("\0"))
    assert all((ROOT / f).is_file() and not (ROOT / f).is_symlink() for f in files)
    license_text = (ROOT / "LICENSE").read_text(encoding="utf-8")
    assert "Licensor — Saint Nick LLC" in license_text
    assert "Created by Nicholas Geil" in license_text
    schedule = (ROOT / "COVERED.txt").read_text(encoding="utf-8").split("\n\n", 1)[1]
    allowed = files - INDEPENDENT - {f for f in files if f.startswith(SEPARATE)}
    assert schedule.splitlines() == sorted(allowed)
    print("Personal license scope", len(allowed), "independent files", len(files-allowed))


def package(folder: Path):
    windows = (folder / "runtime/python.exe").is_file()
    app = folder / ("app" if windows else "_internal")
    for f in ("LICENSE", "COVERED.txt", "THIRD_PARTY.md", "COMMERCIAL.md"):
        assert (folder / f).read_bytes() == (ROOT / f).read_bytes() == (app / f).read_bytes()
    for f in ("NOTICES.md", "START.txt"):
        assert (folder / f).read_bytes() == (ROOT / "packaging" / f).read_bytes()
    for area in ("static", "viewer"):
        for f in (app / area).rglob("*"):
            if f.is_file() and f.suffix != ".pyc":
                assert f.read_bytes() == (ROOT / f.relative_to(app)).read_bytes(), f.name
    paths = [f.name.lower() for f in folder.rglob("*")]
    assert not any(f.startswith(("msvcp","vcruntime","concrt")) and f.endswith(".dll") for f in paths)
    assert not any(f.startswith(("libgcc_s.", "libquadmath.", "libstdc++.")) for f in paths)
    assert not any(f.endswith((".odrk", ".key", ".odrmkey", ".odrmcredentials", ".link", ".odrb")) for f in paths)
    if windows:
        assert (folder / "Start VEIL.cmd").read_bytes() == (folder / "Start O-DRM.cmd").read_bytes()
        matched = 0
        for f in (folder / "runtime").rglob("*.pyd"):
            b = f.read_bytes().lower()
            assert b"msvcp140-" not in b
            if f.name.startswith(("_multiarray_umath.", "_pocketfft_umath.")):
                assert b"msvcp140.dll" in b
                matched += 1
        assert matched == 2
    codec = app / "codec"
    assert (folder / "licenses/worker-LICENSE.txt").read_bytes() == (ROOT / "packaging/codecs/worker-LICENSE.txt").read_bytes()
    with zipfile.ZipFile(codec / "codecs-source.zip") as z:
        assert z.testzip() is None
        members = set(z.namelist())
        assert {"source/README.md", "source/BUILD.json", "source/ffmpeg-command.js"} <= members
        assert z.read("source/ffmpeg-command.js") == (codec / "ffmpeg-command.js").read_bytes()
        for line in z.read("source/SHA256SUMS").decode().splitlines():
            digest, rel = line.split("  ", 1)
            assert hashlib.sha256(z.read("source/" + rel)).hexdigest() == digest, rel
    print("Packaged sources, platform dependencies, notices and desktop assets checked")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions to run these checks.")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("package", type=Path, nargs="?")
    opts = p.parse_args()
    if opts.package:
        package(opts.package)
    else:
        sources()
