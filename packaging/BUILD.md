# Build a portable desktop

Every desktop archive includes the owner app, Admin, Watch, signed loopback storage, native FFmpeg, a browser FFmpeg command, Grid and the matching codec source. A recipient needs a current browser and the platform runtime described in [the desktop guide](../docs/wiki/Desktop.md). Building the app from source takes more tools. The CLI, worker, hooks and separately licensed Jellyfin plugin have their own installation paths.

## Prepare the codec kit

Run commands from the checkout root in a new working directory without spaces. Use Python 3.12, a C++17 compiler, Node/npm and the native and browser build prerequisites in [the command build guide](codecs/README.md). Use an isolated stock Python distribution for PyInstaller. Some customized builds need extra certificate files. Keep certificate verification enabled.

The input download is explicit. The following request includes the MinGW sources for Windows. Change the runtime to `linux` or `macos` if Windows will not be built. Preserve the entire input directory while preparing the archives. Nothing here uses a private media service.

```sh
mkdir -p build
python3 packaging/codecs/inputs.py build/archives --runtime windows --fetch
npm ci --ignore-scripts --no-audit --no-fund
```

Compile the single-thread browser command on Linux x86-64 with Emscripten 3.1.69. This output is common to every platform. To build the Mac native command separately, copy the complete `build/browser/bin/` and `build/archives/` directories to the same locations in a checkout of the identical revision on the Mac.

```sh
JOBS=4 bash packaging/codecs/browser.sh build/archives build/browser
```

### Desktop from a source checkout

Standalone Watch and the CLI do not require browser FFmpeg. The owner app does. If using a trusted matching desktop archive, copy its `_internal/codec/` (Windows `app/codec/`) to `codec/` at the root of a fresh checkout, and install the system FFmpeg as described in the project README. For an independent build without an existing desktop, stage the browser command next to the owner service as follows. On macOS this also works with the browser build produced on Linux.

```sh
python3 packaging/codecs/bundle.py browser build/web-kit \
  --inputs build/archives --browser build/browser/bin
python3 tests/codecs.py browser build/web-kit
cp -R build/web-kit/codec ./codec
```

Use a new destination for every command. The browser-only kit contains the browser command's source, plus the common native source inputs for convenience. It does not contain a system FFmpeg executable. A signed storage or Watch host should serve only the independent Watch build.

## Native steps

Use one of these sequences. They build isolated, standalone media commands and stage their verified files. The outer build rechecks the target platform, checksums, configuration headers, source archive, notices and file adapter. A failure requires a clean rebuild from trusted inputs. Do not substitute previous FFmpeg binaries or a generic source tarball.

### Linux x86-64

The standard Linux NumPy wheel bundles an additional LGPL libquadmath runtime. For this desktop build, compile the pinned NumPy release with its built-in math fallback. Install the local wheel before installing the remaining dependencies. The packager checks the frozen result and stops if a new math runtime needs a separate source review.

```sh
mkdir -p build
bash packaging/numpy-linux.sh build/np
python3.12 -m venv build/linux-env
build/linux-env/bin/python -m pip install --no-deps build/np/wheels/numpy-2.3.5-*.whl
build/linux-env/bin/python -m pip install -r packaging/linux-requirements.txt
JOBS=4 bash packaging/codecs/native.sh linux build/archives build/native-linux
python3 packaging/codecs/bundle.py linux build/linux-kit --inputs build/archives \
  --native build/native-linux/bin --browser build/browser/bin
python3 tests/codecs.py linux build/linux-kit
build/linux-env/bin/python packaging/build.py linux --codecs build/linux-kit
```

The result is `dist/VEIL-Linux-x64.tar.gz`. Use GNU tar to preserve permissions and links. Test on the oldest glibc target you intend to support.

### Windows x64

Cross-build on Linux with the MinGW-w64 POSIX x86-64 toolchain in PATH. Set `CXX` to the cross compiler for Grid only if the unqualified cross-compiler alias is unavailable. The packager reads the MinGW-w64 notices from `/usr/share/doc` unless `--mingw-docs` points to the corresponding Debian documentation directory.

```sh
python3.12 -m venv build/win-env
build/win-env/bin/python -m pip install pefile==2024.8.26
mkdir -p build/wheels
curl -fLsS https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip -o build/python-3.12.10-embed-amd64.zip
build/win-env/bin/python -m pip download --dest build/wheels --platform win_amd64 --implementation cp --python-version 3.12 --abi cp312 --only-binary=:all: --no-deps --require-hashes -r packaging/windows-requirements.txt
JOBS=4 bash packaging/codecs/native.sh windows build/archives build/native-windows
python3 packaging/codecs/bundle.py windows build/windows-kit --inputs build/archives \
  --native build/native-windows/bin --browser build/browser/bin
python3 tests/codecs.py windows build/windows-kit
build/win-env/bin/python packaging/build.py windows --codecs build/windows-kit
```

The result is `dist/VEIL-Windows-x64.zip`. The embed runtime and wheels are verified before extraction. Keep the launcher, runtime, app and notices together. The Windows builder uses pefile only on the build host. It omits the Microsoft runtime DLLs from the embedded distribution and wheel, restores the system MSVCP140.dll dependency in the two checksum-pinned NumPy modules and refreshes RECORD. The launcher checks for the [Microsoft Visual C++ v14 x64 runtime](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist) and imports NumPy before starting. It never installs or copies a system DLL. The Linux build uses the host's libstdc++.so.6 and libgcc_s.so.1.

### Apple Silicon

Use Apple’s Command Line Tools and a clean Python with a redistributable framework. Install Meson, Ninja and pkg-config. Use the browser outputs and inputs prepared above. No codec installation is required at runtime.

```sh
python3.12 -m venv build/mac-env
build/mac-env/bin/python -m pip install -r packaging/macos-requirements.txt
JOBS=4 bash packaging/codecs/native.sh macos build/archives build/native-macos
python3 packaging/codecs/bundle.py macos build/macos-kit --inputs build/archives \
  --native build/native-macos/bin --browser build/browser/bin
python3 tests/codecs.py macos build/macos-kit
build/mac-env/bin/python packaging/build.py macos --codecs build/macos-kit
```

The result is `dist/VEIL-Mac-arm64.zip`. Extract using Archive Utility. This workflow does not perform Developer ID signing or notarization. Before a public release, verify launch from a fresh download on macOS. Avoid changing system-wide security settings.

## Test an extracted build

Run the following from a separate source checkout using a clean Python. Start with a new home directory and no cloud bindings.

```sh
python3 tests/portable_smoke.py /path/to/extracted/app --require-playback --slow-discard
```

The test owns the server process and tests the source download, hashes, offline preview, caption conversion, signed storage, Admin, both carriers, cleanup and byte recovery. For a separate browser check, launch the extracted app with `--port 3150 --no-browser --local-dir /absolute/private/test-folder`. Use the system Python environment with the test dependencies and Chromium. No live upload is needed.

```sh
PORT=3150 python3 tests/quality.py
PORT=3150 python3 tests/grid_browser.py
PORT=3150 python3 tests/vault.py
PORT=3150 python3 tests/encrypted.py
```

Use [the standalone plugin build](../integrations/jellyfin/README.md) for Jellyfin. Pass its ZIP with `--plugin /path/to/VEIL-Jellyfin-0.1.1.zip` to any `tests/codecs.py` check above to verify the separate DLL, matching source, license and checksum inventory.
