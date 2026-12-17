"""Build the fixed-format H.264 writer for a source checkout or portable archive."""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent


def build():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--windows', action='store_true', help='build Windows x64 with MinGW-w64')
    parser.add_argument('--output', type=Path, help='destination folder for the executable')
    args = parser.parse_args()
    windows = args.windows or os.name == 'nt'
    cross = windows and os.name != 'nt'
    compiler = os.environ.get('CXX', 'x86_64-w64-mingw32-g++' if cross else 'c++')
    flags = ['-std=c++17', '-O3', '-Wall', '-Wextra', '-pedantic']
    if windows:
        flags += ['-static', '-s']
    dest = (args.output or ROOT.parent / 'tools').resolve()
    dest.mkdir(exist_ok=True, parents=True)
    name = 'odrm-grid.exe' if windows else 'odrm-grid'
    with tempfile.TemporaryDirectory(dir=dest) as tmp:
        out = Path(tmp) / name
        try:
            subprocess.run([compiler, *flags, str(ROOT / 'encoder.cpp'), '-o', str(out)], check=True)
        except FileNotFoundError:
            raise SystemExit(f'Install a C++17 compiler or set CXX. Cannot find {compiler}.')
        if not cross:
            for width, base in [(4038, 0), (3001, 318)]:
                stream = subprocess.check_output(
                    [str(out), str(width), str(base)], input=bytes(2 * (4500 if base else 4050)))
                if not stream.startswith(b'\0\0\0\1\x67') or b'\0\0\0\1\x41' not in stream:
                    raise SystemExit('Grid did not emit the expected H.264 sequence.')
        out.chmod(0o755)
        out.replace(dest / name)
    print('Built', dest / name)


if __name__ == '__main__':
    build()
