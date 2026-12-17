# Portable comparator checks

These checks target the earlier O-DRM desktop comparator, separate from the experimental CLI and Watch services. All three archives were SHA-256 matched against the published v5.2.1 checksums. The tests started disposable copies on fresh loopback ports with their own temporary directories. No account, real movie or saved key was used.

## Native transport checks

The input contains exactly two seconds of deterministic synthetic transport data. The single-layer fixture supplies 193,824 bytes and the dual-layer fixture supplies 159,312 bytes. The test compares the entire recovered payload after the local 1080p transcode. It also generates a Matroska clip with picture, tone and text, requests a stream copy and a forced transcode, checks MP4 ranges and a WebVTT cue, closes the previews and verifies that the handles no longer resolve.

| Native platform, 16 December 2026 | Grid single, B | Grid dual, B | Classic single, B | Result |
| --- | ---: | ---: | ---: | --- |
| Linux x86-64, packaged binary | 297,977 | 407,408 | 659,330 | Exact on all three |
| macOS 26.7.2 arm64, packaged launcher | 297,976 | 407,407 | 659,369 | Exact on all three, slow discard also passed |
| Windows x64, bundled Python and app with reader fix | 297,976 | 407,407 | 659,343 | Exact on all three, slow discard also passed |

**Windows release issue.** The stock package recovered the data but sometimes returned HTTP 500 on immediate discard. A second connection discarding the job during a slow download reproduced the issue. The handle had gone and two files remained despite completion of the reader. With only `media.py` and `server.py` from PR #18 changed in a separate copy, discard returned 200. A new lookup returned 404. The reader finished all 3,362,788 bytes and the files were then gone. Seven additional Grid and Classic trials passed. The optional slow test also checks that download bytes and job cleanup agree. The specific TCP overlap depends on operating system buffers. The deterministic file lifetime suite is in PR #18. None of these tests replaced an installed copy.

## Browser checks on Windows

Chrome for Testing 159.0.8154.107 ran in a clean temporary profile against the test copy with the reader fix. The harness used the bundled FFmpeg for generated media. The repository tests ran with screenshot capture omitted, UTF-8 output and the isolated port. System Chrome and Edge did not launch consistently under the isolated profile. These results cover Chrome for Testing.

- `tests/grid_browser.py` matched 132,830 bytes of original media to a 208,993-byte Grid estimate and 209,000-byte measurement. Classic produced 458,683 bytes. Changing encoder invalidated stale preparation. No provider requests were sent.
- `tests/input_types.py` checked MKV, AVI, WMV, ProRes MOV and MPEG transport streams. The MKV verified its original SHA-256, caption, saved archive and reopened playback.
- `tests/encrypted.py` checked synchronized original, encrypted and recovered playback, pause and seek at widths 320, 390, 768 and 1366.
- `tests/vault.py` checked key generation, export, wrong passphrase, reload, archive, reopening, clean browser import, corruption rejection and no external requests. Quality previews at 5, 51, 95 and 100 ran with synthetic media.

## Reproduce

Check the archive checksum, extract it into a new private directory and point this test at the **folder containing the launcher**. No installation or browser is necessary for the standard-library test. The Windows test uses the same embedded interpreter and flags as the launcher to avoid the batch file's interactive error pause.

```sh
python3 -I -B tests/portable_smoke.py /path/to/O-DRM-Linux-x64
python3 -I -B tests/portable_smoke.py /path/to/O-DRM-Mac-arm64 --slow-discard
```

```powershell
& .\O-DRM-Windows-x64\runtime\python.exe -I -B tests\portable_smoke.py .\O-DRM-Windows-x64 --slow-discard
```

The desktop smoke test exercises the carrier and the native preview helper. Its deterministic bytes do not exercise AES-GCM. The separate browser checks exercise the key, decryption and original integrity paths. The test does not certify code signing, OS launch prompts or physical mobile devices.
