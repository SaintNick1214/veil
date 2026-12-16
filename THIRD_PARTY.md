# Third-party notices

VEIL 6.0.0 is source-available for personal, noncommercial use under its own license. These independent components keep their own licenses. VEIL's personal-use and commercial-license conditions do not restrict them.

## Watch

The prebuilt static site includes the following files from the pinned npm packages. The source build selects the files locally. The license texts next to the static files travel with each copy.

| Component | Distributed files | License text |
| --- | --- | --- |
| [Manrope variable 5.3.2](https://www.npmjs.com/package/@fontsource-variable/manrope/v/5.3.2) | Original Latin variable WOFF2 font, renamed manrope.woff2 | SIL OFL 1.1 in manrope-license.txt |
| [@noble/hashes 2.5.0](https://www.npmjs.com/package/@noble/hashes/v/2.5.0) | sha2.js, _md.js, _u64.js, utils.js | MIT in sha256-license.txt |
| [MP4Box.js 2.6.0](https://www.npmjs.com/package/mp4box/v/2.6.0) | mp4box.all.mjs, styp-BbiO7KT1.mjs and rolldown-runtime-CNh9ExCG.mjs | BSD 3-Clause in mp4-license.txt |

The font is by the Manrope Project Authors, the hash implementation by Paul Miller, and MP4Box.js by Telecom ParisTech/TSI/MM/GPAC and contributors. The upstream text files contain the copyright notices, conditions and disclaimers. The JavaScript hashes the restored bytes. The media parser supports older encrypted video links. Decoding is provided by the recipient's browser. Neither a codec binary nor a WebAssembly runtime is included.

## Encoder

The wheel contains the VEIL Python package and notices. Python (PSF), cryptography (Apache-2.0 or BSD-3-Clause), optional boto3 and botocore (Apache-2.0), HTTPX (BSD-3-Clause), their transitive dependencies and system libraries come from the user's environment or package manager. They are not copied into the wheel. Keep their upstream licenses if redistributing any of them independently.

Third-party service and product names identify interoperability. No affiliation, endorsement, media rights, trademark license or codec patent license is implied.
