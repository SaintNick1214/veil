# Components and redistribution

VEIL runs local services and serves browser assets from the extracted directory. Component licenses apply independently. No restriction in a surrounding application license narrows rights granted by the authors of the components below. The original licenses, notices and any conditions on redistribution remain in force. No warranty is provided for the included third-party components to the extent permitted by law.

## FFmpeg and its sources

**Both FFmpeg commands include x264 and are distributed under GPL version 2 or later.** See the GPL text (`licenses/ffmpeg-license.txt`), notices (`licenses/codec-notices.txt`) and build record (`licenses/codec-build.json`). The commands use ordinary file, pipe and command-line interfaces. The browser command runs in a dedicated worker with its own file adapter. The commands can be rebuilt or replaced without a service account.

The accompanying source archive is `_internal/codec/codecs-source.zip` on macOS and Linux or `app/codec/codecs-source.zip` on Windows. The owner app also offers **How it works → Software and source → Download matching codec source**. Preserve the complete archive with every copy. It contains the actual inputs for FFmpeg 8.1.4 and 5.1.11, x264, dav1d, zlib, Emscripten and, on Windows, MinGW-w64. It includes shell and Python scripts, full configure headers, checksums, copyright and license texts. Open `source/README.md` in the ZIP for build and replacement instructions. These sources apply to the accompanying builds only.

The Linux build uses the NumPy math fallback, independent of the system BLAS. See `licenses/numpy-linux.sh` for the recipe. The Windows helpers include MinGW-w64 runtime components and GCC runtime code under the applicable GCC Runtime Library Exception. Linux uses the host's GCC shared libraries. Statically included runtime code retains its applicable notices. See the documentation for the applicable platform in `licenses/`. No commercial license from VEIL is required to exercise independent rights in FFmpeg, the adapter, its build scripts or the separate GPL Jellyfin plugin. That plugin is not included in the desktop.

## Other distributed components

- CPython and its associated standard library carry the Python distribution’s license. Windows includes the embeddable CPython 3.12.10 distribution. Linux and macOS use the PyInstaller bootloader with its distribution exception. See the included runtime and package license texts.
- The platform requirements in `licenses/python-requirements.txt` include build dependencies. The installed components keep their upstream terms. See package notices in `licenses/` and, on Windows, the wheel metadata under `runtime/Lib/site-packages/`. These include NumPy and its math libraries, cryptography with OpenSSL, boto3 and botocore. Certificate data and module source are in `licenses/certifi-source/`. See the included certifi license and Mozilla Public License 2.0.
- The Grid writer implements a subset of H.264. Its arithmetic coding tables derive from Cisco OpenH264 2.6.0 under a two-clause BSD license. See Cisco’s notice (`licenses/LICENSE-OpenH264.txt`). No OpenH264 runtime is included.
- The VMAF meter uses Netflix VMAF 3.0.0 with model v0.6.1. Its BSD-2-Clause-Patent terms (`licenses/vmaf.txt`) accompany the module.
- The local browser includes hash-wasm (`licenses/hash-wasm.txt`), MP4Box.js (`licenses/mp4box.txt`), Manrope and IBM Plex Mono. The fonts carry SIL Open Font License terms. The JS and font versions and integrity digests are in `licenses/browser-packages.json`. Standalone Watch serves its own local license texts.

This software does not convey rights to third-party media. Process and share only material for which each intended use is authorized. Copyright permission for software and any separate codec patent rights are different matters.

## Release components

Saint Nick LLC licenses the original VEIL portions listed in COVERED.txt under the source-available Personal Use License. VEIL was created by Nicholas Geil. See LICENSE and COMMERCIAL.md. The file interface in static/media-command.js and the command worker are both under the MIT license at licenses/worker-LICENSE.txt. The browser command receives files, arguments and progress messages across a worker boundary. The separately replaceable programs have no access to the key store through that interface. The Watch hash modules are @noble/hashes (MIT, licenses/noble-hashes.txt).

Windows x64 uses the system Visual C++ runtime supplied by Microsoft. This archive omits vcruntime140.dll, vcruntime140_1.dll and the privately named msvcp140 DLL. Two NumPy 2.3.5 extension modules have been adjusted to import the standard system msvcp140.dll. See packaging/system_runtime.py in the source release. NumPy's upstream notice is preserved. The Python standard library and OpenSSL libraries retain their own terms.

The Apple Silicon build uses CPython and redistributable libraries. See licenses/ for OpenSSL, mpdecimal and XZ/liblzma notices. SQLite is [dedicated to the public domain](https://www.sqlite.org/copyright.html). The OS supplies its own frameworks. No Apple developer identity or notarization is claimed.
