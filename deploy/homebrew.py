"""Generate a local Homebrew tap for this host without publishing a release."""

from __future__ import annotations

import argparse
import hashlib
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def archive(staging, directory, name):
    path = directory / (name + "-6.1.0.tar.gz")
    with tarfile.open(path, mode="x:gz") as out:
        out.add(staging, arcname=name)
    return f'  url "{path.as_uri()}"\n  version "6.1.0"\n  sha256 "{hashlib.sha256(path.read_bytes()).hexdigest()}"'


def build():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path, help="new local build directory")
    parser.add_argument(
        "--python",
        type=Path,
        required=True,
        help="stable absolute path to Python 3.12 with pip",
    )
    parser.add_argument("--storage-origin", action="append", default=[])
    args = parser.parse_args()
    py, directory = args.python, args.out.resolve()
    if not py.is_absolute() or not re.fullmatch(r"[A-Za-z0-9/._@+-]+", str(py)):
        parser.error(
            "Provide an absolute interpreter path without whitespace or metacharacters."
        )
    subprocess.run(
        [py, "-I", "-c", "import sys; assert sys.version_info[:2] == (3, 12)"],
        check=True,
    )
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    formulas = directory / "tap" / "Formula"
    formulas.mkdir(parents=True)
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "src"
        (src / "odrm").mkdir(parents=True)
        for f in (ROOT / "odrm").glob("*.py"):
            if f.is_symlink():
                raise ValueError("Unexpected source symlink")
            shutil.copyfile(f, src / "odrm" / f.name)
        shutil.copyfile(ROOT / "deploy/core.txt", src / "core.txt")
        for name in ("LICENSE", "COVERED.txt", "THIRD_PARTY.md", "COMMERCIAL.md"):
            shutil.copyfile(ROOT / name, src / name)
        subprocess.run(
            [
                py,
                "-I",
                "-m",
                "pip",
                "download",
                "--disable-pip-version-check",
                "--only-binary=:all:",
                "--no-deps",
                "--dest",
                src / "wheels",
                "-r",
                src / "core.txt",
            ],
            check=True,
        )
        (formulas / "odrm-local.rb").write_text(f'''class OdrmLocal < Formula
  desc "Local VEIL encoder, exact restore and signed HTTP origin"
  homepage "https://github.com/SaintNick1214/veil"
{archive(src, directory, "odrm-local")}

  def install
    libexec.install "odrm"
    libexec.install "LICENSE", "COVERED.txt", "THIRD_PARTY.md", "COMMERCIAL.md"
    system "{py}", "-I", "-m", "pip", "install", "--disable-pip-version-check",
           "--no-index", "--no-cache-dir", "--no-compile", "--only-binary=:all:",
           "--find-links", "wheels", "--target", libexec, "-r", "core.txt"
    (bin/"odrm").write <<~PYTHON
      #!{py} -I
      import sys
      sys.dont_write_bytecode = True
      sys.path.insert(0, "#{{libexec}}")
      from odrm.__main__ import main
      raise SystemExit(main())
    PYTHON
    bin.install_symlink (bin/"odrm") => "veil-media"
  end

  test do
    system bin/"veil-media", "--version"
    system bin/"odrm", "queue", "work", "--help"
    (testpath/"source").write "Preview roundtrip"
    system bin/"odrm", "encode", "source", "--key-out", "owner/key.odrk", "--store", "objects"
    system bin/"odrm", "restore", Dir["objects/*.odrb"].fetch(0), "--key", "owner/key.odrk", "--out", "out"
    assert_equal (testpath/"source").binread, (testpath/"out").binread
  end
end
''')
        site = Path(tmp) / "site"
        flags = [
            arg for url in args.storage_origin for arg in ("--storage-origin", url)
        ]
        subprocess.run(
            [sys.executable, "-I", ROOT / "viewer/build.py", site, *flags], check=True
        )
        (formulas / "odrm-watch.rb").write_text(f"""class OdrmWatch < Formula
  desc "Self-hosted static VEIL Watch browser player"
  homepage "https://github.com/SaintNick1214/veil"
{archive(site, directory, "odrm-watch")}

  def install
    (share/"odrm-watch").install Dir["*"]
  end

  test do
    assert_path_exists share/"odrm-watch/index.html"
    assert_path_exists share/"odrm-watch/playback-worker.js"
  end
end
""")


if __name__ == "__main__":
    build()
