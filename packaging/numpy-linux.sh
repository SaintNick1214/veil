#!/usr/bin/env bash
# Build the stock NumPy release with its built-in math fallback, in a new venv.
# Usage: bash packaging/numpy-linux.sh build/np
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
out=$1
mkdir "$out"
cd "$out"
[[ "$(uname -sm)" == "Linux x86_64" && "$PWD" != *[[:space:]]* ]] || {
    echo "Use Linux x86-64 and a path without spaces." >&2
    exit 2
}
archive=numpy-2.3.5.tar.gz
curl --proto '=https' --proto-redir '=https' --retry 2 -fsSL \
    "https://files.pythonhosted.org/packages/76/65/21b3bc86aac7b8f2862db1e808f1ea22b028e30a225a34a5ede9bf8678f2/$archive" -o "$archive"
echo "784db1dcdab56bf0517743e746dfb0f885fc68d948aba86eeec2cba234bdf1c0  $archive" | sha256sum -c -
python3.12 -m venv tools
tools/bin/python -m pip install -r "$here/numpy-build-tools.txt"
export PATH="$PWD/tools/bin:$PATH"
export SOURCE_DATE_EPOCH=1797379200
export CFLAGS="-O2 -ffile-prefix-map=$PWD=/source" CXXFLAGS="-O2 -ffile-prefix-map=$PWD=/source"
python -m pip wheel --no-build-isolation --no-deps --no-index --wheel-dir wheels \
    -Csetup-args=-Dallow-noblas=true -Csetup-args=-Dblas=none -Csetup-args=-Dlapack=none \
    -Ccompile-args=-j2 "$archive"
sha256sum wheels/*.whl
