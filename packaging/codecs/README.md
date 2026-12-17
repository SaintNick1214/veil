# Rebuild the FFmpeg commands

This folder contains the preferred source of the standalone commands and the adapter, including the build scripts. It needs no VEIL checkout, token or commercial license. The distributed commands use FFmpeg with x264 under **GPL-2.0-or-later**. The MIT license in [worker-LICENSE.txt](worker-LICENSE.txt) covers the file adapter and original build scripts in this directory. Each upstream component keeps its own terms. The GPL texts, copyrights and notices are in the source archives and the extracted `licenses/` directory. The build has no warranty. See [codec-notices.txt](codec-notices.txt).

## Check the files

Extract `codecs-source.zip`, enter `source/`, and read `BUILD.json` for the platform, output checksums and both configure records. The outer `codec-build.json` also hashes the ZIP. Use Python 3.12 and run these commands from that directory. Choose an unused, writable directory with no spaces for the build. Do not build as root.

```sh
python3 inputs.py archives
sha256sum -c SHA256SUMS
```

On macOS use `shasum -a 256 -c SHA256SUMS`. The full archive list and checksums are in `sources.json` and `runtime-sources.json`. URLs are provided for provenance. There is no download in the build scripts. A clean source checkout without the archives can populate them explicitly with `python3 inputs.py archives --runtime windows --fetch`. For a non-Windows-only build use the appropriate target in place of `windows`.

FFmpeg releases include the upstream detached signatures. Check the release key independently against [FFmpeg’s download page](https://ffmpeg.org/download.html) before trusting the key supplied here. The reference fingerprint is `FCF9 86EA 15E6 E293 A564 4F10 B432 2F04 D676 58D8`.

```sh
gpg --dearmor < archives/ffmpeg.asc > release-key.gpg
for f in archives/ffmpeg-*.tar.xz; do
  gpg --batch --no-options --no-default-keyring --keyring "$PWD/release-key.gpg" \
    --no-auto-key-retrieve --status-fd 1 --verify "$f.asc" "$f" \
    | grep 'VALIDSIG FCF986EA15E6E293A5644F10B4322F04D67658D8 '
done
```

## Native command

Use a C and C++ compiler, GNU Make, Bash, tar with xz and gzip, pkg-config, Meson and Ninja. Install NASM for x86-64. Reference Linux tools are Debian 13, GCC 14.2, NASM 2.16.03, Meson 1.7.0 and Ninja 1.12.1. The Windows cross build also uses Debian MinGW-w64 12.0.0-5 and the GCC 14 POSIX x86-64 cross toolchain. The Apple Silicon recipe uses the Xcode Command Line Tools and the same non-compiler prerequisites, with the macOS 12 deployment target. Build the native target on its listed host.

```sh
# Linux x86-64
JOBS=4 bash native.sh linux archives build/linux

# Windows x64 from Linux x86-64
JOBS=4 bash native.sh windows archives build/windows

# macOS arm64 from Apple Silicon
JOBS=4 bash native.sh macos archives build/macos
```

Run just the applicable command. Output is `build/TARGET/bin/ffmpeg` or `ffmpeg.exe`. The command links the enclosed zlib, x264 and dav1d sources. No third-party patch is applied. It opens local files and pipes. The test signal generator is the only enabled input device. Run the executable with `-version`, `-buildconf` and `-L` to inspect it. It can be used independently.

## Browser command

Build once on Linux x86-64. Use the same basic build tools, Node.js and **Emscripten 3.1.69** with its complete, matching sysroot. The reference toolchain uses Debian package `emscripten 3.1.69+dfsg-3`, LLVM/Clang 19 and Binaryen. A correctly installed Emscripten toolchain supplies `emcc`, `em++`, `emar`, `emranlib`, `emnm`, `emstrip` and the standard runtime libraries. The Emscripten sources and Debian runtime packaging are in `archives/`. Standard compilers and build tools must already be installed.

```sh
emcc --version
JOBS=4 bash browser.sh archives build/browser
```

This compiles the stock single-thread-capable FFmpeg 5.1.11 CLI and x264. FFmpeg 8 uses a different thread-dependent CLI. The two outputs, `ffmpeg-cli.js` and `ffmpeg-cli.wasm`, must be kept together. `ffmpeg-command.js` is the complete separate file adapter. Each invocation takes a Blob named `file` and a string array named `argv`. Use `/input/source` for the input and a simple filename for the final argument. It returns progress in microseconds, then output bytes or failure. WebAssembly SIMD and dedicated workers are required for browser transcoding.

## Assemble and install an independent rebuild

```sh
python3 bundle.py linux rebuilt --inputs archives \
  --native build/linux/bin --browser build/browser/bin
python3 bundle.py linux rebuilt --check
```

Choose the native target above. For macOS copy the browser build’s entire `bin/` directory from Linux before assembling. For just the browser command use `python3 bundle.py browser rebuilt --inputs archives --browser build/browser/bin`. Each destination must be new. The archive includes the compiler and runtime source packages used by the selected target where relevant, release signatures, license files, configure headers, scripts and a checksum inventory. Compiler and toolchain versions may affect binary hashes. Reproducing every byte requires the same environment. A checksum is an integrity check, not a signature.

To install a modified build, close the app and make a backup. Replace the corresponding `tools/ffmpeg` or `tools/ffmpeg.exe` and the `codec/` folder in the extracted desktop copy. Those directories sit under `_internal/` on Linux and macOS and `app/` on Windows. No vendor key or online activation is required. Keep the archive, notices and updated build record with redistributed copies. Reload the owner tab before testing. Use a local synthetic clip and verify preview, subtitles and exact recovery before using valuable files.

A release checkout stores the recipes under `packaging/codecs/`. The same commands work there. Input verification is pinned to the original release. If deliberately changing the source, update the input checksums and rebuild the records to describe the new work accurately. Independent GPL rights over the commands continue regardless of the surrounding software’s license.
