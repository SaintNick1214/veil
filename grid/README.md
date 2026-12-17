# Grid H.264 carrier

Grid is a small, single-purpose C++17 H.264 writer. It reads a fixed grid of protected VEIL records from standard input and writes a standard Annex B video stream to standard output. It has no networking, key management, source media access or custom player dependency. The app uses FFmpeg to copy that video into a fast-start MP4 with explicit 30 fps timestamps. A separate clear soundtrack is added afterward if requested.

## Build and check

From the repository root, use Python 3.12, a C++17 compiler, the app dependencies, FFmpeg and ffprobe.

```sh
python3 grid/build.py
python3 tests/grid.py
```

The executable lives at `tools/odrm-grid` or `tools/odrm-grid.exe`. Rebuild after changing the source. The desktop app selects Grid when installed. An unbuilt source checkout offers Classic. The server accepts only these two encoder names and keeps the choice with the locally verified job. A failed Grid run stops before a new carrier is published. Switching to Classic requires a new local check.

## Wire format

Run `odrm-grid MAIN_WIDTH BASE_WIDTH` with decimal widths in bytes. The main width is 1–4,038, the base width is 0–438, and zero means single layer. A frame has a main row of 4,050 bytes and, for Compact, a base row of 450 bytes. Each row consists of an 8-byte header, the specified number of protected bytes, a 4-byte CRC and zero fill. The transport supplies 24 data frames and 0–10 configured repair frames per group (default 2), at 30 frames per second. ODC6/7 carry the setting in the header and bind it to the authenticated records. ODC2–5 always have six repair frames. Symbols are read most significant bit first.

* Whole movies have 240 × 135 squares of 8 × 8 samples. Zero and one use luma 72 and 180.
* Compact overlays 80 × 45 coarse squares. The four luma values are 30, 78, 174 and 222. The existing reader uses its original decision thresholds of 54, 126 and 198.
* Colors use limited-range BT.709 and neutral chroma. The stream is progressive H.264 High, level 4.0, 4:2:0, coded at 1920 × 1088 and cropped to 1920 × 1080. An IDR starts a closed group every 120 pictures. There are no B pictures or hidden payload tracks.

P pictures use weighted prediction to generate a constant 126 luma predictor. The scaling matrix and 8 × 8 DC residual select the exact symbol. Disabling deblocking keeps edges intact before the provider transcodes. For binary pictures the arithmetic coding path is constant except for coefficient signs. Grid precomputes the fixed path and applies signs using 16-bit limbs. The ordinary CABAC path remains available for comparison by compiling with `-DGRID_SCALAR`.

For a partial grid, the writer can encode the unused bottom rectangle with a second slice. It checks every skipped cell and rejects nonzero data in that region. Each IDR still encodes the entire picture. The number of used rows can reveal approximate occupancy. Encryption, error correction, the 96,892-byte single-layer capacity and the existing playback protocol are unchanged.

## What has been verified

`tests/grid.py` checks six deterministic stream digests from the research encoder, including the first picture after an IDR interval. It rejects malformed input, checks failure cleanup, compares every luma sample of an upload frame, probes the MP4, then recovers synthetic records after local 1080p and fallback transcodes. `tests/grid_browser.py` exercises an unconfigured desktop app and verifies that changing encoders cannot reuse a different upload. `tests/roundtrip.py` exercises browser encryption and authentication, a simulated private provider and the share window. Real Stream processing can change the grid enough to prevent recovery. A small private test is recommended before a longer upload.

The estimates in the planner use frame counts and sampled H.264 costs. Ciphertext changes on every run, so measured file sizes can differ. The simulation, the transfer, provider processing, delivery and full-file verification can take much longer than writing the upload. Cloudflare bills by duration. Compression of the upload alone does not reduce that duration.

## References

* [ITU-T H.264](https://www.itu.int/rec/T-REC-H.264) covers the prediction, inverse transforms and arithmetic coding used here.
* [Cisco OpenH264 2.6.0 arithmetic tables](https://github.com/cisco/openh264/blob/v2.6.0/codec/common/src/common_tables.cpp) and [encoder tables](https://github.com/cisco/openh264/blob/v2.6.0/codec/encoder/core/src/encoder_data_tables.cpp) supply the numeric tables. The two-clause BSD terms are in `tables.hpp`, `LICENSE-OpenH264.txt` and the packaged licenses directory.
* [FFmpeg setts](https://ffmpeg.org/ffmpeg-bitstream-filters.html#setts) controls timestamps during remuxing.
* [Cloudflare signed playback](https://developers.cloudflare.com/stream/viewing-videos/securing-your-stream/) describes signed HLS and the player URL.
