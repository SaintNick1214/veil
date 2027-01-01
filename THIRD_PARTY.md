# Third-party notices

VEIL 6.2.0 is source-available for personal, noncommercial use under its own license. These independent components keep their own licenses. VEIL's personal-use and commercial-license conditions do not restrict them.

## Watch

The prebuilt static site includes the following files from the pinned npm packages. The source build selects the files locally. The license texts next to the static files travel with each copy.

| Component | Distributed files | License text |
| --- | --- | --- |
| [Manrope variable 5.3.2](https://www.npmjs.com/package/@fontsource-variable/manrope/v/5.3.2) | Original Latin variable WOFF2 font, renamed manrope.woff2 | SIL OFL 1.1 in manrope-license.txt |
| [@noble/hashes 2.5.0](https://www.npmjs.com/package/@noble/hashes/v/2.5.0) | sha2.js, _md.js, _u64.js, utils.js | MIT in sha256-license.txt |
| [MP4Box.js 2.6.0](https://www.npmjs.com/package/mp4box/v/2.6.0) | mp4box.all.mjs, styp-BbiO7KT1.mjs and rolldown-runtime-CNh9ExCG.mjs | BSD 3-Clause in mp4-license.txt |

The font is by the Manrope Project Authors, the hash implementation by Paul Miller, and MP4Box.js by Telecom ParisTech/TSI/MM/GPAC and contributors. The upstream text files contain the copyright notices, conditions and disclaimers. The JavaScript hashes the restored bytes. The media parser supports older encrypted video links. Decoding is provided by the recipient's browser. Neither a codec binary nor a WebAssembly runtime is included.

## Browser Extension 0.6.0

The Chrome and Firefox packages include the Manrope font, @noble/hashes
and MP4Box.js files listed under Watch, with their respective license texts.
The builder renames _md.js and _u64.js to md.js and u64.js and adjusts the
relative imports. It includes neither the desktop codecs nor a remote library.

The JavaScript Grid writer adapts the project's grid/encoder.cpp. The
numeric H.264 tables in local-tables.mjs come from grid/tables.hpp, derived
from Cisco's [OpenH264 2.6.0 arithmetic tables](https://github.com/cisco/openh264/blob/v2.6.0/codec/common/src/common_tables.cpp)
and [encoder tables](https://github.com/cisco/openh264/blob/v2.6.0/codec/encoder/core/src/encoder_data_tables.cpp).
Cisco Systems' 2013 copyright, two-clause BSD conditions and disclaimer
accompany the tables and appear separately in LICENSE-OpenH264.txt.
The extension uses no Cisco binary module. No patent coverage is claimed.
The browser provides Web Crypto and media decoding.

VEIL-license.txt and VEIL-scope.txt identify this extension's original
portions. The desktop and Watch references here concern separate packages.
Earlier releases keep their own notices.

## Optional Panel Grid and Transcode Grid source package

The companion scripts read a local encrypted object and write a silent
AV1 carrier. They use separately installed Python, NumPy, the libaom
aomenc command and FFmpeg. Their upstream licenses and any applicable
codec rights remain separate. No executable, codec, library, font,
third-party service, original movie or viewing key is bundled with
this source package. Its VEIL-scope.txt identifies its own inputs.

## Encoder

The wheel contains the VEIL Python package and notices. Python (PSF), cryptography (Apache-2.0 or BSD-3-Clause), optional boto3 and botocore (Apache-2.0), HTTPX (BSD-3-Clause), their transitive dependencies and system libraries come from the user's environment or package manager. They are not copied into the wheel. Keep their upstream licenses if redistributing any of them independently.

Third-party service and product names identify interoperability. No affiliation, endorsement, media rights, trademark license or codec patent license is implied.

## Desktop, build tools and integration downloads

The desktop is a separate download. Each platform includes its notices, license texts and complete corresponding source for the native FFmpeg 8.1.4 and browser FFmpeg 5.1.11 commands built with x264 under GPL-2.0-or-later. Open **How it works → Software and source** or extract the included codecs-source.zip and read source/README.md. Preserve these sources and notices with the binary programs. The worker, file interface (static/media-command.js) and original codec build scripts use [MIT terms](https://github.com/SaintNick1214/veil/blob/v6.2.0/packaging/codecs/worker-LICENSE.txt). Each upstream input retains its own license.

The desktop includes an [OpenH264-derived table under BSD terms](https://github.com/SaintNick1214/veil/blob/v6.2.0/grid/LICENSE-OpenH264.txt), a [VMAF quality meter and model](https://github.com/SaintNick1214/veil/blob/v6.2.0/static/vmaf-license.txt), IBM Plex Mono, hash-wasm and runtime components. See [desktop notices](https://github.com/SaintNick1214/veil/blob/v6.2.0/packaging/NOTICES.md) and the licenses folder in the relevant archive.

The [Jellyfin plugin](https://github.com/SaintNick1214/veil/tree/v6.1.0/integrations/jellyfin) is distributed separately under GPL-3.0-only with its complete source. It retains the previous assembly and plugin identifier. No server is included. Commercial use under that independent license does not require permission from VEIL. The same principle applies to other independently licensed components. Previous releases retain their existing terms.
